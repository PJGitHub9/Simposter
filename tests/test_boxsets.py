"""Phase 3: MediUX boxsets. Uses the real /boxsets/1199 response (fixture)."""
import json, os, time
import _harness
from fastapi import HTTPException
from backend import database as db, custom_posters, mediux_client
from backend import mediux_follow as mf, mediux_boxset as mb
from backend.api import mediux_follow as api

RAW = json.load(open(os.path.join(os.path.dirname(__file__), "fixture_boxset_1199.json")))["data"]


def test_parse_link():
    assert mb.parse_link("https://mediux.io/boxsets/1199") == {"kind": "boxset", "id": 1199}
    assert mb.parse_link("https://mediux.io/collections/86311-the-avengers-collection") == {"kind": "collection", "id": 86311}
    assert mb.parse_link(" 1199 ") == {"kind": "boxset", "id": 1199}
    assert mb.parse_link("https://mediux.io/user/bob") is None and mb.parse_link("") is None


def test_normalize_real_boxset():
    b = mb.normalize(RAW)
    assert b["id"] == "1199" and b["title"] == "Marvel Cinematic Universe Boxset" and b["creator"] == "RandalPink87"
    assert len(b["set_ids"]) == 35
    avengers = next(i for i in b["items"] if i["tmdb_id"] == 24428)
    assert avengers["media_type"] == "movie" and avengers["set_id"] == "30256" and avengers["set_kind"] == "collectionSet"
    assert avengers["pieces"]["poster"]["image_id"] == "3a9e5eb0-47c2-47ed-be51-3aaa31bd4b0f"
    keys = [(i["media_type"], i["tmdb_id"]) for i in b["items"]]
    assert len(keys) == len(set(keys))                      # one entry per title
    assert b["counts"]["tv"] == 15 and b["counts"]["movie"] > 10
    show = next(i for i in b["items"] if i["tmdb_id"] == 213375)
    assert show["media_type"] == "tv" and show["seasons"] >= 1
    assert any(c["tmdb_id"] == 86311 for c in b["collections"])
    assert b["poster"]                                      # falls back to a member poster


def _setup_library():
    with db.get_db() as c:
        for rk, tmdb in (("rk-av", 24428), ("rk-end", 299534)):
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (rk, "plex-1", "lib-1", "x", 2012, tmdb))
        c.commit()
    custom_posters.group_members = lambda s, l, m: ("grp-1", [("plex-1", "lib-1")])
    mediux_client.is_enabled = lambda: True
    mb._cache.clear()
    mediux_client._json = lambda path: RAW if path == "/boxsets/1199" else None


def test_status_and_apply_and_stop():
    _setup_library()
    out = api.api_boxset("1199", server_id="plex-1", library_id="lib-1", media_type="movie")
    items = {i["tmdb_id"]: i for i in out["items"]}
    assert items[24428]["status"] == "not_applied" and items[24428]["in_library"]
    assert items[24428]["pieces"]["poster"]["image_id"]       # artwork survives the status merge
    assert items[1003596]["status"] == "missing" and items[1003596]["text"] == "Not in your library"
    assert out["summary"]["in_library"] == 2 and out["other_kind_count"] == 15
    assert out["applied"] is None

    calls = []
    def fake_import(sid, lib, mt, tmdb, tvdb, set_id, pieces, ov):
        calls.append((tmdb, set_id))
        mf.follow("grp-1", mt, f"tmdb:{tmdb}", "poster", -1, set_id, "RandalPink87", "img", ov, "x")
        return {"status": "success", "sent": ["poster"], "skipped": [], "errors": []}
    mf.import_set = fake_import
    mf.schedule_check = lambda: None
    r = api.api_boxset_apply("1199", api.BoxsetApplyRequest(library_id="lib-1", pieces=["poster"]))
    assert r["started"] and r["total"] == 2
    for _ in range(100):
        if not api.api_batch_status()["running"]:
            break
        time.sleep(0.02)
    want = {24428: "30256"}
    assert sorted(calls)[0] == (24428, "30256") and all(t in (24428, 299534) for t, _s in calls)
    out = api.api_boxset("1199", server_id="plex-1", library_id="lib-1", media_type="movie")
    assert {i["tmdb_id"]: i["status"] for i in out["items"] if i["in_library"]} == {24428: "following", 299534: "following"}
    assert out["applied"]["id"] == "1199" and out["applied"]["pieces"] == ["poster"]
    assert api.api_boxsets_applied(server_id="plex-1", library_id="lib-1", media_type="movie")["boxsets"][0]["title"] \
        == "Marvel Cinematic Universe Boxset"
    # The title window names the boxset.
    assert mb.boxsets_for_sets("grp-1", "movie", ["30256"]) == [{"id": "1199", "title": "Marvel Cinematic Universe Boxset"}]

    n = api.api_boxset_stop("1199", api.BoxsetStopRequest(library_id="lib-1"))["dropped"]
    assert n == 2
    out = api.api_boxset("1199", server_id="plex-1", library_id="lib-1", media_type="movie")
    assert {i["status"] for i in out["items"] if i["in_library"]} == {"dropped"}
    assert out["applied"] is None


def test_errors():
    _setup_library()
    for bad in ("nope", "2"):
        try:
            api.api_boxset(bad, server_id="plex-1", library_id="lib-1", media_type="movie")
            raise AssertionError("expected error")
        except HTTPException as e:
            assert e.status_code in (400, 404)
    def down(path):
        raise mediux_client._Failed("MediUX is temporarily unavailable")
    mb._cache.clear()
    mediux_client._json = down
    try:
        api.api_boxset("1199", server_id="plex-1", library_id="lib-1", media_type="movie")
        raise AssertionError("expected 503")
    except HTTPException as e:
        assert e.status_code == 503                         # an outage is never "not found"
    try:
        api.api_boxset_find(link="https://mediux.io/user/x")
        raise AssertionError("expected 400")
    except HTTPException as e:
        assert e.status_code == 400


def test_find_from_collection_link():
    mb._cache.clear()
    mediux_client.is_enabled = lambda: True
    def j(path):
        return {"/collections/86311": {"title": "The Avengers Collection"},
                "/collections/86311/sets": [{"id": 30256, "title": "Set #30256", "creator": {"username": "RandalPink87"},
                                             "downloadCount": 249},
                                            {"id": 47260, "title": "Set #47260", "creator": {"username": "jfred90"}}],
                "/collection-set/30256": {"group": {"kind": "boxset", "id": 1199}},
                "/collection-set/47260": {"group": None},
                "/boxsets/1199": RAW}.get(path)
    mediux_client._json = j
    out = api.api_boxset_find(link="https://mediux.io/collections/86311-the-avengers-collection")
    assert out["kind"] == "collection" and out["collection"]["title"] == "The Avengers Collection"
    assert out["sets"][0]["boxset"] == {"id": "1199", "title": "Marvel Cinematic Universe Boxset"}
    assert out["sets"][1]["boxset"] is None
    out = api.api_boxset_find(link="https://mediux.io/boxsets/1199")
    assert out["kind"] == "boxset" and out["boxset"]["counts"]["tv"] == 15


if __name__ == "__main__":
    _harness.run([test_parse_link, test_normalize_real_boxset, test_status_and_apply_and_stop,
                  test_errors, test_find_from_collection_link])
