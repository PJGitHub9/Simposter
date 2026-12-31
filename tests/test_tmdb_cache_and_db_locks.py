"""v2.2.0-beta.33: TMDb answers kept longer (a 404 is remembered, show details and
settled seasons are kept in the tmdb_cache table; 429/5xx never), and the
"database is locked" fixes in get_db() (30 s wait, WAL set once, one idle
connection, a WARNING naming the caller of a write held over 2 s)."""
import _harness
import datetime as dt
import json
import logging
import sqlite3
import time

import requests

from backend import database as db
from backend import item_facts, tmdb_client


class _Resp:
    def __init__(self, code, body=None):
        self.status_code = code
        self._body = body or {}
        self.text = json.dumps(self._body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Client Error", response=self)

    def json(self):
        return self._body


_answers = {}
_calls = []


def _fake_tmdb():
    """TMDb answers from _answers; every real request is counted in _calls."""
    tmdb_client.settings.TMDB_API_KEY = "k"
    tmdb_client._apply_rate_limit = lambda: None
    tmdb_client._RETRY_DELAYS = ()

    def get(url, params=None, **kwargs):
        path = url[len(tmdb_client.TMDB_API_BASE):]
        _calls.append(path)
        return _answers[path]
    tmdb_client._session.get = get
    tmdb_client._response_cache.clear()
    _answers.clear()
    _calls.clear()


def _raises_404(path):
    try:
        tmdb_client._cached_tmdb_get(path, {})
    except tmdb_client.TMDBError as e:
        assert e.status_code == 404, e
        # tmdb_render._is_tmdb_not_found reads the cause's response.
        assert getattr(getattr(e.__cause__, "response", None), "status_code", None) == 404
        return
    raise AssertionError(f"{path} didn't raise")


def test_cached_404_raises_without_a_second_request():
    _fake_tmdb()
    _answers["/tv/5/season/9"] = _Resp(404)
    for _ in range(3):
        _raises_404("/tv/5/season/9")
    assert _calls == ["/tv/5/season/9"], _calls
    # Kept in the database too: a restart (empty memory) doesn't ask again.
    tmdb_client._response_cache.clear()
    _raises_404("/tv/5/season/9")
    assert _calls == ["/tv/5/season/9"], _calls
    row = db.tmdb_cache_get("/tv/5/season/9")
    assert row and row[0] == 404 and row[1] is None


def test_cached_404_expires():
    _fake_tmdb()
    _answers["/tv/5/season/9"] = _Resp(404)
    _raises_404("/tv/5/season/9")
    with db.get_db() as conn:
        conn.execute("UPDATE tmdb_cache SET expires_at = ?", (time.time() - 1,))
    tmdb_client._response_cache.clear()
    _raises_404("/tv/5/season/9")
    assert _calls.count("/tv/5/season/9") == 2, _calls


def test_server_errors_are_not_kept():
    _fake_tmdb()
    for code in (429, 500, 503):
        path = f"/tv/{code}"
        _answers[path] = _Resp(code)
        for _ in range(2):
            try:
                tmdb_client._cached_tmdb_get(path, {})
            except tmdb_client.TMDBError as e:
                assert e.status_code == code
        assert _calls.count(path) == 2, _calls
        assert db.tmdb_cache_get(path) is None


def test_show_details_and_settled_seasons_are_kept():
    _fake_tmdb()
    _answers["/tv/7"] = _Resp(200, {"status": "Ended", "name": "Done"})
    assert tmdb_client.get_tv_show_details(7)["name"] == "Done"
    tmdb_client._response_cache.clear()
    assert tmdb_client.get_tv_show_details(7)["name"] == "Done"
    assert _calls.count("/tv/7") == 1
    left = db.tmdb_cache_get("/tv/7")[2] - time.time()
    assert 23 * 3600 < left <= 24 * 3600, left
    # A show on air: at most 6 h, and not past the next episode's day.
    today = dt.date.today()
    _answers["/tv/8"] = _Resp(200, {"status": "Returning Series",
                                    "next_episode_to_air": {"air_date": (today + dt.timedelta(days=3)).isoformat()}})
    tmdb_client._cached_tmdb_get("/tv/8", {})
    assert db.tmdb_cache_get("/tv/8")[2] - time.time() <= 6 * 3600 + 1
    _answers["/tv/9"] = _Resp(200, {"status": "Returning Series", "next_episode_to_air": {"air_date": today.isoformat()}})
    tmdb_client._cached_tmdb_get("/tv/9", {})
    assert db.tmdb_cache_get("/tv/9") is None  # airs today: memory only, as before
    # A season that ended a month ago is kept (without crew/guest stars); one on air isn't.
    old = (today - dt.timedelta(days=30)).isoformat()
    _answers["/tv/7/season/1"] = _Resp(200, {"episodes": [
        {"episode_number": 1, "name": "Pilot", "air_date": old, "still_path": "/a.jpg", "crew": [{"x": 1}], "guest_stars": []}]})
    eps = tmdb_client.get_tv_season_episodes(7, 1)
    assert eps[0]["name"] == "Pilot" and eps[0]["still"].endswith("/a.jpg")
    assert db.tmdb_cache_get("/tv/7/season/1")[1]["episodes"][0].get("crew") is None
    _answers["/tv/8/season/2"] = _Resp(200, {"episodes": [{"episode_number": 1, "air_date": today.isoformat()}]})
    tmdb_client._cached_tmdb_get("/tv/8/season/2", {})
    assert db.tmdb_cache_get("/tv/8/season/2") is None
    # A season TMDb doesn't have, of a show on air: asked again after 6 h, not 24.
    _answers["/tv/8/season/3"] = _Resp(404)
    _raises_404("/tv/8/season/3")
    assert db.tmdb_cache_get("/tv/8/season/3")[2] - time.time() <= 6 * 3600 + 1
    # Refresh: forget_cached and force=True ask TMDb again.
    assert tmdb_client.forget_cached(["/tv/7"]) == 1
    tmdb_client.get_tv_show_details(7)
    tmdb_client._cached_tmdb_get("/tv/7", {}, force=True)
    assert _calls.count("/tv/7") == 3, _calls


def test_tmdb_season_remembers_404():
    _fake_tmdb()
    _answers["/tv/11/season/4"] = _Resp(404)
    data, why = item_facts._tmdb_season(11, 4)
    assert data == {} and "TMDb lookup failed" in why
    tmdb_client.forget_cached()  # only item_facts' own record is left
    assert item_facts._tmdb_season(11, 4) == ({}, why)
    assert _calls.count("/tv/11/season/4") == 1, _calls
    # A failed request (not a 404) is asked again next time.
    _answers["/tv/12/season/1"] = _Resp(500)
    item_facts._tmdb_season(12, 1)
    item_facts._tmdb_season(12, 1)
    assert _calls.count("/tv/12/season/1") == 2, _calls


def test_get_db_sets_busy_timeout_and_wal():
    with db.get_db() as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        assert str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() == "wal"
        assert isinstance(conn.execute("SELECT 1 AS a").fetchone(), sqlite3.Row)
    assert db._wal_keeper is not None  # the idle connection that keeps the WAL open
    other = db.connect_other(db.DB_PATH)
    try:
        assert other.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
    finally:
        other.close()


def test_slow_write_logs_a_warning_with_the_caller():
    seen = []

    class H(logging.Handler):
        def emit(self, rec):
            seen.append((rec.levelno, rec.getMessage()))
    h = H()
    db.logger.addHandler(h)
    old = db.SLOW_WRITE_SECONDS
    db.SLOW_WRITE_SECONDS = 0.05
    try:
        def slow_writer():
            with db.get_db() as conn:
                conn.execute("INSERT INTO item_ratings (cache_key, data_json, fetched_at) VALUES ('slow', '{}', 0)")
                time.sleep(0.2)

        def slow_reader():
            with db.get_db() as conn:
                conn.execute("SELECT * FROM item_ratings").fetchall()
                time.sleep(0.2)
        slow_reader()
        assert not [m for lvl, m in seen if lvl == logging.WARNING], seen
        slow_writer()
    finally:
        db.SLOW_WRITE_SECONDS = old
        db.logger.removeHandler(h)
    warnings = [m for lvl, m in seen if lvl == logging.WARNING]
    assert len(warnings) == 1 and "slow_writer" in warnings[0], seen


if __name__ == "__main__":
    _harness.run([test_cached_404_raises_without_a_second_request, test_cached_404_expires,
                  test_server_errors_are_not_kept, test_show_details_and_settled_seasons_are_kept,
                  test_tmdb_season_remembers_404, test_get_db_sets_busy_timeout_and_wal,
                  test_slow_write_logs_a_warning_with_the_caller])
