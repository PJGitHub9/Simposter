"""v1.9.63: the title window tells "MediUX didn't answer" apart from "no sets"."""
import _harness
from backend import mediux_client
from backend.api import mediux_follow as api

SET = {"set_id": "1", "creator": "bob", "poster": {"url": "u", "image_id": "p"}, "logo": None, "backdrop": None,
       "square_art": None, "thumb": None, "season_posters": {}, "title_cards": {}}


def _setup(fetch_ok, cached=None, fresh=False):
    mediux_client.is_enabled = lambda: True
    mediux_client._failed_titles.clear()
    calls = []

    def fetch(mt, tmdb):
        calls.append(mt)
        if fetch_ok is None:
            raise mediux_client._Failed("Read timed out")
        return fetch_ok
    mediux_client._fetch = fetch
    if cached is not None:
        mediux_client._write_cache("show", 106379, cached)
        if not fresh:
            from backend import database as db
            with db.get_db() as c:
                c.execute("UPDATE mediux_sets SET fetched_at=0")
                c.commit()
    return calls


def test_timeout_is_unavailable_not_empty():
    _setup(None)
    out = api.api_sets("tv", 106379)
    assert out["sets"] == [] and out["unavailable"] and not out["stale"], out


def test_timeout_shows_last_sets_as_stale():
    _setup(None, cached=[SET])
    out = api.api_sets("tv", 106379)
    assert [s["set_id"] for s in out["sets"]] == ["1"] and out["unavailable"] and out["stale"], out


def test_really_no_sets():
    _setup([])
    out = api.api_sets("tv", 106379)
    assert out["sets"] == [] and not out["unavailable"], out


def test_try_again_asks_now_despite_recent_failure():
    calls = _setup(None)
    api.api_sets("tv", 106379)
    n = len(calls)
    api.api_sets("tv", 106379)          # within the few minutes: not asked again
    assert len(calls) == n
    mediux_client._fetch = lambda mt, tmdb: [SET]
    out = api.api_sets("tv", 106379, retry=True)
    assert [s["set_id"] for s in out["sets"]] == ["1"] and not out["unavailable"], out


def test_try_again_respects_slow_down():
    _setup([SET])
    mediux_client.held_seconds = lambda: 10_000
    try:
        out = api.api_sets("tv", 106379, retry=True)
    finally:
        mediux_client.held_seconds = lambda: 0
    assert out["unavailable"] and out["sets"] == [], out


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
