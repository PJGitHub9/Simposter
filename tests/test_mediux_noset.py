"""pr-116 edits: Batch Edit's "Fill titles when no set is found yet". A title
no set fits gets the Fill gaps choice for each ticked piece and is watched;
the follow check imports the first set found in place of the fillers.
MediUX and servers are faked."""
import _harness
from backend import mediux_client, custom_posters, mediux_follow as mf, mediux_noset, mediux_gaps

G, KEY = "g-ns", "tmdb:55"
COPY = {"server_id": "plex-1", "rating_key": "rk", "library_id": "2", "title": "The Show", "year": 2024}


def _fake():
    import importlib
    importlib.reload(mf)
    mf._copies = lambda *a: (G, [dict(COPY)])
    mf.schedule_check = lambda: True
    fills = []
    mediux_gaps.fill = lambda *a, **k: fills.append((a, k)) or {"filled": ["show poster made with mine"], "kept": [],
                                                                  "errors": []}
    return fills


def test_no_set_is_filled_and_watched():
    fills = _fake()
    mediux_client.get_show_sets = lambda t: []
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55, "title": "The Show"}], ["poster", "title_card"],
                             source="ranking", fill_no_set={"poster": "preset:uniformlogo:mine"}, wait_missing=True,
                             skip_following=True)
    r = out["results"][0]
    assert r["no_set"] and r["status"] == "ok" and r["waiting"] == ["poster", "title_card"], r
    assert r["filled"] == ["show poster made with mine"], r
    assert "No set yet: filled with presets, waiting for a creator" in r["detail"], r
    assert out["no_set"] == 1 and out["skipped"] == 0, out
    a, k = fills[0]
    assert a[5] == {} and a[7] == {"poster": "preset:uniformlogo:mine"} and k["wait"] is True, fills
    assert mediux_noset.is_waiting(G, "tv", KEY)
    # Run again: left alone, not filled twice.
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55}], ["poster"], source="ranking",
                             fill_no_set={"poster": "server"}, skip_following=True)
    assert out["results"][0]["status"] == "skipped" and "waiting for a creator" in out["results"][0]["detail"]
    assert len(fills) == 1
    # Without the tick box: skipped as before.
    _harness.fresh_db("noset2")
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55}], ["poster"], source="popular")
    assert out["results"][0] == {"title": "55", "tmdb_id": 55, "status": "skipped", "detail": "No MediUX sets"}


def test_check_imports_the_first_set_found():
    _fake()
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 55, None, "The Show", ["poster", "backdrop"], "creator", "bob",
                     True, False, None, "")
    mediux_noset._GAP = 0
    sets = []
    mediux_client.fetch_sets_now = lambda mt, t: list(sets)
    got = []
    mf.import_set = lambda *a, **k: got.append((a, k)) or {"sent": ["poster"], "waiting": ["backdrop"], "errors": []}
    res = mediux_noset.check()
    assert res["checked"] == 1 and not got and mediux_noset.is_waiting(G, "tv", KEY), res
    sets.append({"set_id": "1", "creator": "alice", "poster": {"url": "x"}})  # not the chosen creator
    mediux_noset.check()
    assert not got
    sets.append({"set_id": "2", "creator": "bob", "poster": {"url": "y"}})
    res = mediux_noset.check()
    a, k = got[0]
    assert a[5] == "2" and a[6] == ["poster", "backdrop"], got
    assert k["wait_missing"] and k["fill_gaps"] == {"poster": "server", "backdrop": "server"}, k
    assert k["card_overlays"] == "", k
    assert not mediux_noset.is_waiting(G, "tv", KEY)
    assert res["updated"] == ["The Show: bob has a set now, poster sent in place of the fillers"], res


def test_outage_leaves_it_waiting():
    _fake()
    mediux_noset.add(G, "movie", "tmdb:9", "plex-1", "2", 9, None, "M", ["poster"], "popular", "", True, False,
                     None, None)
    mediux_client.fetch_sets_now = lambda mt, t: None
    res = mediux_noset.check()
    assert res["skipped_outage"] and mediux_noset.is_waiting(G, "movie", "tmdb:9")


def test_a_set_imported_another_way_ends_the_wait():
    _fake()
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 55, None, "The Show", ["poster"], "popular", "", True, False,
                     None, None)
    mf._find_set = lambda mt, tmdb, sid: {"set_id": "3", "creator": "c", "poster": {"url": "u"}}
    mf._import_posters = lambda *a, **k: a[12].append("poster")
    mf.import_set("plex-1", "2", "tv", 55, None, "3", ["poster"], False)
    assert not mediux_noset.is_waiting(G, "tv", KEY)


def test_api_tick_boxes():
    import importlib
    importlib.reload(mf)
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.api import mediux_follow as api
    c = TestClient(app)
    mediux_client.is_enabled = lambda: True
    got = {}
    mf.apply_to_titles = lambda *a, **k: got.update(k) or {"results": [], "applied": 0, "skipped": 0, "no_set": 0}
    body = {"library_id": "2", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster"]}
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_no_set": True}).status_code == 400
    import time
    r = c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": {"poster": "library"}, "fill_found": False,
                                                 "fill_no_set": True})
    assert r.status_code == 200, r.text
    for _ in range(50):
        if not api._batch_state["running"]:
            break
        time.sleep(0.05)
    assert got.get("fill_no_set") == {"poster": "library"} and "fill_gaps" not in got and got["wait_missing"], got


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
