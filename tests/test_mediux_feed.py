"""Task 6: the changed-sets feed reader, strict set reads and the scheduler jobs.
Feed shape copied from a real api.mediux.io response (2026-12-08)."""
import _harness
from datetime import date
from backend import mediux_client as mc


class R:
    def __init__(self, code, body=None):
        self.status_code, self._body = code, body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def day(ids, truncated=False, d="2026-12-07"):
    return {"data": [{"kind": "showSet", "id": i, "title": f"Set #{i}", "creator": {"username": "x"},
                      "updatedAt": d + "T06:10:25.000Z", "entity": {"kind": "show", "id": 1}} for i in ids],
            "meta": {"date": d, "totalItems": len(ids), "truncated": truncated, "previous": None, "next": None}}


def fake_get(pages, calls=None):
    mc._feed_days.clear()

    def _get(path, follow=False):
        if calls is not None:
            calls.append(path)
        d = path.rsplit("/", 1)[1]
        v = pages.get(d, R(200, day([])))
        if isinstance(v, Exception):
            raise v
        return v
    return _get


def test_feed_collects_ids_over_days():
    mc._get = fake_get({"2026-12-06": R(200, day([1, 2])), "2026-12-07": R(200, day([64777]))})
    assert mc.changed_set_ids(date(2026, 12, 6), date(2026, 12, 7)) == {"1", "2", "64777"}


def test_truncated_day_marks_incomplete():
    mc._get = fake_get({"2026-12-07": R(200, day([5], truncated=True))})
    assert mc.changed_set_ids(date(2026, 12, 7), date(2026, 12, 7)) == {"5", mc.FEED_INCOMPLETE}


def test_missing_day_marks_incomplete():
    mc._get = fake_get({"2026-12-07": R(404)})
    assert mc.changed_set_ids(date(2026, 12, 7), date(2026, 12, 7)) == {mc.FEED_INCOMPLETE}


def test_outage_returns_none():
    mc._get = fake_get({"2026-12-07": mc._Failed("MediUX is temporarily unavailable")})
    assert mc.changed_set_ids(date(2026, 12, 6), date(2026, 12, 7)) is None


def entry(i, kind, eid, title):
    return {"kind": kind + "Set", "id": i, "title": f"Set #{i}", "creator": {"username": "x"},
            "updatedAt": "2026-12-24T06:10:25.000Z", "entity": {"kind": kind, "id": eid, "title": title, "year": 2025}}


def test_feed_names_the_titles_and_each_day_is_read_once():
    """v2.1.1-beta.3: the feed's entities (MediUX ids, names) say which titles
    changed; a day that has ended is read once however many checks ask."""
    calls = []
    body = {"data": [entry(1, "show", 10, "9-1-1: Nashville"), entry(2, "movie", 20, "The Cat in the Hat"),
                     entry(3, "collection", 30, "Some Collection")],
            "meta": {"date": "2026-12-24", "totalItems": 3, "truncated": False}}
    mc._get = fake_get({"2026-12-24": R(200, body)}, calls)
    ch = mc.changes_since(date(2026, 12, 24), date(2026, 12, 24))
    assert ch["sets"] == {"1", "2", "3"} and not ch["incomplete"], ch
    assert ch["entities"] == {("show", 10), ("movie", 20), ("collection", 30)}, ch
    assert ("show", "911nashville") in ch["names"], ch
    mc.changes_since(date(2026, 12, 24), date(2026, 12, 24))
    mc.changed_set_ids(date(2026, 12, 24), date(2026, 12, 24))
    assert calls == ["/feeds/media-sets/2026-12-24"], calls
    # since after until (a stored local date ahead of UTC) still reads until's day
    assert mc.changes_since(date(2026, 12, 26), date(2026, 12, 24))["sets"] == {"1", "2", "3"}


def test_title_changed():
    full = {"sets": set(), "entities": {("show", 10), ("collection", 30)}, "names": {("movie", "newfilm")},
            "incomplete": False}
    assert mc.title_changed("tv", 1, full)                          # id never learnt: read it
    mc._remember_id("shows", 1, 10, None)
    mc._remember_id("shows", 2, 11, None)
    mc._remember_id("movies", 3, 40, 30)
    mc._remember_id("movies", 4, None, None)
    assert mc.known_id("tv", 1)["mediux_id"] == 10 and mc.known_id("show", 1)["mediux_id"] == 10
    assert mc.title_changed("tv", 1, full) and not mc.title_changed("tv", 2, full)
    assert mc.title_changed("movie", 3, full)                       # its collection's set changed
    assert not mc.title_changed("movie", 4, full, "Old Film")
    assert mc.title_changed("movie", 4, full, "New Film!")          # MediUX didn't know it: by name
    assert mc.title_changed("tv", 2, dict(full, incomplete=True))
    with mc.db.get_db() as c:
        c.execute("UPDATE mediux_ids SET checked_at=0 WHERE tmdb_id=2"); c.commit()
    assert mc.title_changed("tv", 2, full)                          # id learnt over a month ago


def test_changes_after():
    calls = []
    mc._get = fake_get({}, calls)
    assert mc.changes_after(None)["incomplete"] and mc.changes_after("2020-01-01T00:00:00+00:00")["incomplete"]
    assert calls == []                                              # no request for those
    today = mc._utc_today()
    ch = mc.changes_after(today.isoformat() + "T01:00:00+00:00")
    assert not ch["incomplete"] and calls == ["/feeds/media-sets/" + today.isoformat()], calls


def test_fetch_learns_the_mediux_id():
    keep = (mc._lookup, mc._json, mc._set_info)
    try:
        mc._lookup = lambda family, t: 77 if t == 5 else None
        mc._set_info = lambda family, mid: {}
        mc._json = lambda path: {"collection": {"id": 9}} if path == "/movies/77" else {}
        mc._fetch("movie", 5)
        assert mc.known_id("movie", 5)["mediux_id"] == 77 and mc.known_id("movie", 5)["collection_id"] == 9
        assert mc._fetch("movie", 6) == [] and mc.known_id("movie", 6)["mediux_id"] is None
        mc._json = lambda path: {"seasons": []} if path == "/shows/77" else {}
        mc._lookup = lambda family, t: 77
        mc._fetch("tv", 5)
        assert mc.known_id("tv", 5)["mediux_id"] == 77
    finally:
        mc._lookup, mc._json, mc._set_info = keep


def test_unavailable_and_rate_limit_waits():
    """503: nothing is sent until its Retry-After; 429 with no Retry-After:
    at least 10 minutes (MediUX's guide)."""
    import time
    keep_get, keep_session = mc._get, mc._session

    class Resp:
        def __init__(self, code, headers=None):
            self.status_code, self.headers, self.text = code, headers or {}, ""

    class S:
        def __init__(self, r):
            self.r, self.n = r, 0

        def get(self, *a, **k):
            self.n += 1
            return self.r
    try:
        mc._hold_until = 0.0
        mc._session = S(Resp(503, {"Retry-After": "40"}))
        for _ in range(2):
            try:
                mc._request("/movies/1"); assert False
            except mc._Failed:
                pass
        assert mc._session.n == 1 and 30 < mc.held_seconds() <= 40, mc.held_seconds()
        mc._hold_until = 0.0
        mc._session = S(Resp(429))
        try:
            mc._request("/movies/2"); assert False
        except mc._RateLimited:
            pass
        assert mc.held_seconds() > 590, mc.held_seconds()
    finally:
        mc._hold_until = 0.0
        mc._get, mc._session = keep_get, keep_session


def test_strict_sets_none_when_disabled_or_failing():
    mc.is_enabled = lambda: False
    assert mc.fetch_sets_now("movie", 603) is None and mc.get_movie_sets(603) == []
    mc.is_enabled = lambda: True

    def boom(mt, tmdb):
        raise mc._Failed("MediUX returned HTTP 500")
    mc._fetch = boom
    assert mc.fetch_sets_now("movie", 604) is None
    assert mc.get_movie_sets(605) == []


def test_strict_sets_skip_cache():
    mc.is_enabled = lambda: True
    mc._paused_until = 0
    mc._fail_streak = 0
    mc._write_cache("movie", 606, [{"set_id": "1", "poster": None, "backdrop": None, "logo": None,
                                    "square_art": None, "thumb": None, "season_posters": {}}])
    mc._fetch = lambda mt, tmdb: [{"set_id": "fresh", "poster": None, "backdrop": None, "logo": None,
                                   "square_art": None, "thumb": None, "season_posters": {}}]
    assert mc.get_movie_sets(606)[0]["set_id"] == "1"
    assert mc.fetch_sets_now("movie", 606)[0]["set_id"] == "fresh"
    assert mc.get_movie_sets(606)[0]["set_id"] == "fresh"  # cache refreshed


def test_scheduler_jobs_follow_rows():
    from backend import scheduler, mediux_follow as mf
    from apscheduler.schedulers.background import BackgroundScheduler
    scheduler._scheduler = BackgroundScheduler()
    try:
        assert scheduler.schedule_mediux_follow() is False
        assert scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_DAILY_JOB) is None
        mf.follow("g", "movie", "tmdb:1", "poster", -1, "9", "bob", "i", False, "T")
        assert scheduler.schedule_mediux_follow() is True
        daily = scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_DAILY_JOB)
        full = scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_FULL_JOB)
        assert daily.kwargs == {"full": False} and full.kwargs == {"full": True}
        m = mf.schedule_minute()
        assert 1 <= m <= 59 and m % 15 and mf.schedule_minute() == m      # random once, then kept
        assert "hour='4'" in str(daily.trigger) and f"minute='{m}'" in str(daily.trigger), str(daily.trigger)
        assert "day_of_week='sun'" in str(full.trigger) and "hour='5'" in str(full.trigger), str(full.trigger)
        assert f"minute='{m}'" in str(full.trigger), str(full.trigger)
        mf.drop("g", "movie", "tmdb:1", "poster")
        assert scheduler.schedule_mediux_follow() is False
        assert scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_FULL_JOB) is None
    finally:
        scheduler._scheduler = None


if __name__ == "__main__":
    _harness.run([test_feed_collects_ids_over_days, test_truncated_day_marks_incomplete,
                  test_missing_day_marks_incomplete, test_outage_returns_none,
                  test_feed_names_the_titles_and_each_day_is_read_once, test_title_changed, test_changes_after,
                  test_fetch_learns_the_mediux_id, test_unavailable_and_rate_limit_waits,
                  test_strict_sets_none_when_disabled_or_failing, test_strict_sets_skip_cache,
                  test_scheduler_jobs_follow_rows])
