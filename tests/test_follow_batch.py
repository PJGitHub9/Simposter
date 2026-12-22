"""Phase 5b: Batch Edit applies sets."""
import time
import _harness
from fastapi import HTTPException
from backend import mediux_follow as mf, mediux_client
from backend.api import mediux_follow as api

SETS = [
    {"set_id": "1", "creator": "Bob", "popularity": 5, "poster": {"url": "u"}, "logo": None},
    {"set_id": "2", "creator": "amy", "popularity": 9, "poster": None, "logo": {"url": "l"}},
    {"set_id": "3", "creator": "bob", "popularity": 7, "poster": None, "logo": {"url": "l"}},
]


def test_pick_set():
    assert mf.pick_set(SETS)["set_id"] == "2"
    assert mf.pick_set(SETS, "BOB")["set_id"] == "3"
    assert mf.pick_set(SETS, "bob", ["poster"])["set_id"] == "1"   # only Bob set with a poster
    assert mf.pick_set(SETS, "nobody") is None
    assert mf.pick_set([]) is None


def test_apply_to_titles_per_title_results():
    mediux_client.get_movie_sets = lambda t: SETS if t == 603 else []
    calls = []
    def fake_import(sid, lib, mt, tmdb, tvdb, set_id, pieces, ov, **kw):
        calls.append((tmdb, set_id, tuple(pieces), ov))
        if tmdb == 13:
            raise RuntimeError("boom")
        return {"status": "success", "sent": ["logo"], "skipped": [], "errors": []}
    mf.import_set = fake_import
    seen = []
    out = mf.apply_to_titles("plex-1", "1", "movie",
                             [{"tmdb_id": 603, "title": "Matrix"}, {"tmdb_id": 999}, {"title": "No id"}, {"tmdb_id": 13}],
                             ["logo"], "bob", True, progress=lambda d, t, r: seen.append(d))
    mediux_client.get_movie_sets = lambda t: SETS
    r = out["results"]
    assert r[0]["status"] == "success" and r[0]["set_id"] == "3" and r[0]["creator"] == "bob"
    assert r[1]["status"] == "skipped" and r[1]["detail"] == "No set by bob"
    assert r[2]["detail"] == "No TMDb id"
    assert out["applied"] == 1 and out["skipped"] == 3 and seen == [1, 2, 3, 4]
    assert calls[0] == (603, "3", ("logo",), True)


def test_batch_endpoint_validates_and_runs():
    mediux_client.is_enabled = lambda: True
    mf.apply_to_titles = lambda *a, **k: (k["progress"](1, 1, {"title": "x", "sent": ["poster"]}),
                                          {"results": [], "applied": 1, "skipped": 0})[1]
    mf.schedule_check = lambda: None
    for bad in (dict(pieces=["nope"]), dict(titles=[]), dict(media_type="music")):
        req = dict(library_id="1", titles=[{"tmdb_id": 1}], pieces=["poster"]); req.update(bad)
        try:
            api.api_batch(api.BatchRequest(**req))
            raise AssertionError("expected 400")
        except HTTPException as e:
            assert e.status_code == 400
    assert api.api_batch(api.BatchRequest(library_id="1", titles=[{"tmdb_id": 1}], pieces=["poster"]))["started"]
    for _ in range(50):
        st = api.api_batch_status()
        if not st["running"]:
            break
        time.sleep(0.02)
    assert st["summary"] == {"applied": 1, "skipped": 0} and st["done"] == 1


def test_batch_needs_mediux_on():
    mediux_client.is_enabled = lambda: False
    try:
        api.api_batch(api.BatchRequest(library_id="1", titles=[{"tmdb_id": 1}], pieces=["poster"]))
        raise AssertionError("expected 400")
    except HTTPException as e:
        assert e.status_code == 400


if __name__ == "__main__":
    _harness.run([test_pick_set, test_apply_to_titles_per_title_results,
                  test_batch_endpoint_validates_and_runs, test_batch_needs_mediux_on])
