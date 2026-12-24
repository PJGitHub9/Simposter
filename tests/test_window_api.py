"""Phase 2 Task 1: title window data endpoints."""
import _harness
from fastapi import HTTPException
from backend import database as db, custom_posters, mediux_client
from backend import mediux_follow as mf
from backend.api import mediux_follow as api

TYPES = {}


def setup(types):
    TYPES.clear(); TYPES.update(types)
    with db.get_db() as c:
        for sid in types:
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (f"rk-{sid}", sid, "lib-" + sid, "The Matrix", 1999, 603))
        c.commit()
    custom_posters.group_members = lambda s, l, m: ("grp-1", [(x, "lib-" + x) for x in types])
    mf._server_type = lambda sid: TYPES.get(sid, "")


def test_title_lists_copies_and_targets():
    setup({"plex-1": "plex", "jf-1": "jellyfin"})
    mf.follow("grp-1", "movie", "tmdb:603", "logo", -1, "9", "bob", "l1", False, "The Matrix")
    out = api.api_title(server_id="plex-1", library_id="lib-plex-1", media_type="movie", tmdb_id=603)
    assert sorted((c["server_id"], c["rating_key"], c["type"]) for c in out["copies"]) == \
        [("jf-1", "rk-jf-1", "jellyfin"), ("plex-1", "rk-plex-1", "plex")]
    assert sorted(out["can_take"]["poster"]) == ["jf-1", "plex-1"]
    assert out["can_take"]["square_art"] == ["plex-1"] and out["can_take"]["thumb"] == ["jf-1"]
    assert out["reasons"] == {}
    assert [p["piece"] for p in out["pieces"]] == ["logo"]


def test_title_reasons_when_no_server_can_take():
    setup({"jf-1": "jellyfin"})
    out = api.api_title(server_id="jf-1", library_id="lib-jf-1", media_type="movie", tmdb_id=603)
    assert out["can_take"]["square_art"] == [] and out["reasons"]["square_art"] == "Square art is Plex only"
    assert "thumb" not in out["reasons"]


def test_title_validation():
    setup({"plex-1": "plex"})
    try:
        api.api_title(server_id="plex-1", library_id="", media_type="movie", tmdb_id=603)
    except HTTPException as e:
        assert e.status_code == 400
        return
    raise AssertionError("expected 400")


SETS = [{"set_id": "9", "title": "Matrix set", "creator": "bob", "popularity": 12.0, "date_updated": "x",
         "poster": {"url": "u", "thumb": "t-p", "image_id": "p1"},
         "logo": {"url": "u2", "thumb": "t-l", "image_id": "l1"},
         "backdrop": None, "square_art": None, "thumb": None, "season_posters": {1: {"thumb": "s"}}}]


def test_sets_lean_shape():
    mediux_client.is_enabled = lambda: True
    mediux_client.get_movie_sets = lambda tmdb: SETS if tmdb == 603 else []
    out = api.api_sets(media_type="movie", tmdb_id=603)
    assert out["enabled"] is True
    s = out["sets"][0]
    assert s["set_id"] == "9" and s["creator"] == "bob" and s["title"] == "Matrix set" and s["seasons"] == 1
    assert s["pieces"] == {"poster": {"thumb": "t-p", "image_id": "p1"}, "logo": {"thumb": "t-l", "image_id": "l1"}}


def test_sets_disabled_makes_no_request():
    mediux_client.is_enabled = lambda: False
    def boom(t):
        raise AssertionError("no request when MediUX is off")
    mediux_client.get_movie_sets = boom
    assert api.api_sets(media_type="movie", tmdb_id=603) == {"enabled": False, "sets": []}


def test_title_tv_show_and_seasons():
    """Phase 4: a TV show's copies come from tv_cache (by tmdb or tvdb) and
    its season poster rows are listed alongside the series ones."""
    TYPES.clear(); TYPES.update({"plex-1": "plex", "jf-1": "jellyfin"})
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','lib-plex-1','Severance',2022,95396,371980)")
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tvdb_id) "
                  "VALUES ('tv-j','jf-1','lib-jf-1','Severance',2022,371980)")
        c.commit()
    custom_posters.group_members = lambda s, l, m: ("grp-tv", [("plex-1", "lib-plex-1"), ("jf-1", "lib-jf-1")])
    mf._server_type = lambda sid: TYPES.get(sid, "")
    for k in (-1, 1, 2):
        mf.follow("grp-tv", "tv", "tmdb:95396", "poster", k, "7", "amy", f"i{k}", False, "Severance")
    out = api.api_title(server_id="plex-1", library_id="lib-plex-1", media_type="tv", tmdb_id=95396, tvdb_id=371980)
    assert sorted(c["rating_key"] for c in out["copies"]) == ["tv-j", "tv-p"]
    assert sorted(r["season_index"] for r in out["pieces"]) == [-1, 1, 2]
    api.api_drop(api.DropRequest(server_id="plex-1", library_id="lib-plex-1", media_type="tv",
                                 tmdb_id=95396, tvdb_id=371980, piece="poster", season_index=2))
    rows = {r["season_index"]: r["status"] for r in mf.list_for_item("grp-tv", "tv", "tmdb:95396")}
    assert rows == {-1: "following", 1: "following", 2: "dropped"}


def test_sets_tv_uses_show_sets():
    mediux_client.is_enabled = lambda: True
    mediux_client.get_show_sets = lambda tmdb: SETS if tmdb == 95396 else []
    out = api.api_sets(media_type="tv", tmdb_id=95396)
    assert out["sets"][0]["seasons"] == 1


if __name__ == "__main__":
    _harness.run([test_title_lists_copies_and_targets, test_title_reasons_when_no_server_can_take,
                  test_title_validation, test_sets_lean_shape, test_sets_disabled_makes_no_request,
                  test_title_tv_show_and_seasons, test_sets_tv_uses_show_sets])
