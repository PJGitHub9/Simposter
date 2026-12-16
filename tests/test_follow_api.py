"""Task 7: follow API (route functions called directly; no TestClient)."""
import _harness
import time
from fastapi import HTTPException
from backend import custom_posters, poster_mode
from backend import mediux_follow as mf
from backend.api import mediux_follow as api
from backend.middleware.rate_limit import RateLimitMiddleware


def setup():
    custom_posters.group_members = lambda s, l, m: (f"group-{m}-{l}", [(s, l)])


def raises(fn, code=400):
    try:
        fn()
    except HTTPException as e:
        assert e.status_code == code, e.status_code
        return e.detail
    raise AssertionError("expected HTTPException")


def test_item_lists_pieces():
    setup()
    mf.follow("group-movie-1", "movie", "tmdb:603", "poster", -1, "9", "bob", "p1", False, "The Matrix")
    out = api.api_item(server_id="plex-1", library_id="1", media_type="movie", tmdb_id=603)
    assert [p["piece"] for p in out["pieces"]] == ["poster"] and out["pieces"][0]["creator"] == "bob"
    assert api.api_item(library_id="1", media_type="movie", tmdb_id=604)["pieces"] == []


def test_item_validation():
    setup()
    raises(lambda: api.api_item(library_id="", tmdb_id=1))
    raises(lambda: api.api_item(library_id="1", media_type="music", tmdb_id=1))
    raises(lambda: api.api_item(library_id="1", media_type="movie"))


def test_import_passes_through():
    setup()
    seen = {}
    mf.import_set = lambda *a: seen.setdefault("args", a) and {"status": "ok", "sent": ["poster"], "skipped": [], "errors": []}
    res = api.api_import(api.ImportRequest(library_id="1", tmdb_id=603, set_id="9"))
    assert res["status"] == "ok"
    assert seen["args"] == ("plex-1", "1", "movie", 603, None, "9", ["poster", "logo", "backdrop"], False)


def test_import_validation():
    setup()
    raises(lambda: api.api_import(api.ImportRequest(library_id="1", tmdb_id=603, set_id="9", pieces=["banner"])))
    raises(lambda: api.api_import(api.ImportRequest(library_id="1", media_type="tv", tvdb_id=5, set_id="9")))


def test_drop_stops_one_piece_and_all_seasons():
    setup()
    for s in (-1, 1, 2):
        mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", s, "7", "bob", "i", False, "Show")
    mf.follow("group-tv-2", "tv", "tmdb:1399", "logo", -1, "7", "bob", "i", False, "Show")
    assert api.api_drop(api.DropRequest(library_id="2", media_type="tv", tmdb_id=1399, piece="poster", season_index=1))["dropped"] == 1
    assert api.api_drop(api.DropRequest(library_id="2", media_type="tv", tmdb_id=1399, piece="poster"))["dropped"] == 2
    st = {(r["piece"], r["season_index"]): (r["status"], r["status_reason"]) for r in mf.list_for_item("group-tv-2", "tv", "tmdb:1399")}
    assert st[("poster", -1)] == ("dropped", "Stopped by you") and st[("logo", -1)][0] == "following"
    raises(lambda: api.api_drop(api.DropRequest(library_id="2", media_type="tv", tmdb_id=1399, piece="banner")))


def test_check_runs_once_at_a_time():
    started = []
    mf.run_check = lambda full=False: (started.append(full), time.sleep(0.3))
    api.mediux_client.is_enabled = lambda: True
    assert api.api_check() == {"started": True}
    assert api.api_check(full=True) == {"started": False, "reason": "running"}
    time.sleep(0.5)
    assert started == [False]
    assert api.api_check(full=True) == {"started": True}
    time.sleep(0.5)
    assert started == [False, True]


def test_rate_limit_bucket():
    m = RateLimitMiddleware.__new__(RateLimitMiddleware)
    RateLimitMiddleware.__init__(m, app=None)
    assert m._get_limit_for_endpoint("/api/mediux-follow/item") == 300
    assert m._get_limit_for_endpoint("/api/mediux/sets") == 1500


def test_routes_registered():
    from backend.main import app
    paths = set(app.openapi()["paths"])
    for p in ("/api/mediux-follow/item", "/api/mediux-follow/import", "/api/mediux-follow/drop", "/api/mediux-follow/check"):
        assert p in paths, p


if __name__ == "__main__":
    _harness.run([test_item_lists_pieces, test_item_validation, test_import_passes_through, test_import_validation,
                  test_drop_stops_one_piece_and_all_seasons, test_check_runs_once_at_a_time,
                  test_rate_limit_bucket, test_routes_registered])
