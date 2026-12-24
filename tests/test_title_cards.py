"""v1.9.24: MediUX episode title cards. Collected from the season assets the set
list already reads; imported to each server's episodes and followed one row per
episode (season * 1000 + episode); the follow check re-sends changed cards and
adds new ones; Batch/boxset imports take "title_card" as a piece."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode
from backend import mediux_follow as mf, title_cards as tc
from backend.api import mediux_follow as api

SENT = []
EPS = {}


def card(i):
    return {"url": f"https://img.mediux.io/{i}.jpg", "thumb": f"t{i}", "image_id": i}


def show_set(cards, sid="9"):
    return {"set_id": sid, "creator": "bob", "poster": None, "backdrop": None, "logo": None,
            "square_art": None, "thumb": None, "season_posters": {}, "title_cards": cards}


def setup(types=None):
    SENT.clear()
    types = types or {"plex-1": "plex", "jellyfin-1": "jellyfin", "silo-1": "silo"}
    with db.get_db() as c:
        for sid in types:
            c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                      "VALUES (?,?,?,?,?,?,?)", (f"tv-{sid}", sid, "2", "Show", 2020, 1399, 121361))
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: "group-tv-2"
    custom_posters.group_members = lambda s, l, m: ("group-tv-2", [(x, "2") for x in types])
    custom_posters.download = lambda url, force=False: url.encode()
    mf._server_type = lambda sid: types.get(sid, "")
    tc.episodes = lambda sid, key, refresh=False: EPS.get(sid, [])
    tc._send = lambda typ, sid, item, data, origin=None: SENT.append((sid, item, data.decode()))
    mf.schedule_check = lambda: True


def test_build_sets_collects_title_cards():
    raw = lambda i, s: {"id": f"0000000{i}-0000-0000-0000-000000000000", "extension": "jpg",
                        "set": {"kind": "showSet", "id": s}, "creator": {"username": "bob"}}
    eps = {1: [{"episodeNumber": 1, "titlecards": [raw(1, 5), raw(2, 6)]},
               {"episodeNumber": 2, "titlecards": [raw(3, 5)]}]}
    sets = mediux_client._build_sets({}, {}, {}, eps)
    by = {s["set_id"]: s for s in sets}
    assert sorted(by) == ["5", "6"], by.keys()          # sets with only title cards are kept
    assert sorted(by["5"]["title_cards"][1]) == [1, 2] and list(by["6"]["title_cards"][1]) == [1]
    assert by["5"]["title_cards"][1][2]["image_id"].startswith("00000003")


def test_old_cache_without_title_cards_is_refetched():
    mediux_client._write_cache("show", 1399, [{"set_id": "1", "logo": None, "poster": {"image_id": "x"},
                                              "season_posters": {}}])
    assert mediux_client._read_cache("show", 1399) is None
    mediux_client._write_cache("show", 1399, [{"set_id": "1", "logo": None, "poster": {"image_id": "x"},
                                              "season_posters": {}, "title_cards": {"1": {"2": card("a")}}}])
    got = mediux_client._read_cache("show", 1399)
    assert got[0]["title_cards"] == {1: {2: card("a")}}, got


def test_import_sends_to_plex_and_jellyfin_and_follows():
    setup()
    EPS.update({"plex-1": [{"key": "p11", "season": 1, "episode": 1}, {"key": "p12", "season": 1, "episode": 2}],
                "jellyfin-1": [{"key": "j11", "season": 1, "episode": 1}]})
    s = show_set({1: {1: card("a"), 2: card("b"), 3: card("c")}})
    out = tc.import_cards("plex-1", "2", 1399, None, "9", set_entry=s)
    assert out["sent"] == 2 and out["missing"] == 1 and out["total"] == 3, out
    assert sorted(SENT) == [("jellyfin-1", "j11", "https://img.mediux.io/a.jpg"),
                            ("plex-1", "p11", "https://img.mediux.io/a.jpg"),
                            ("plex-1", "p12", "https://img.mediux.io/b.jpg")], SENT
    rows = [r for r in mf.list_for_item("group-tv-2", "tv", "tmdb:1399") if r["piece"] == "title_card"]
    assert sorted((r["season_index"], r["image_id"]) for r in rows) == [(1001, "a"), (1002, "b")], rows
    # only: one episode
    SENT.clear()
    out = tc.import_cards("plex-1", "2", 1399, None, "9", only={(1, 2)}, set_entry=s)
    assert out["sent"] == 1 and SENT == [("plex-1", "p12", "https://img.mediux.io/b.jpg")]


def test_no_supported_server():
    # v1.9.29: Silo takes cards only when it reports episode stills; this one has no client
    setup({"silo-1": "silo"})
    out = tc.import_cards("silo-1", "2", 1399, None, "9", set_entry=show_set({1: {1: card("a")}}))
    assert out["sent"] == 0 and "Silo (with episode stills)" in out["errors"][0], out


def test_check_resends_changed_and_adds_new_cards():
    setup({"plex-1": "plex"})
    EPS.update({"plex-1": [{"key": "p11", "season": 1, "episode": 1}, {"key": "p12", "season": 1, "episode": 2},
                           {"key": "p13", "season": 1, "episode": 3}]})
    mf.follow("group-tv-2", "tv", "tmdb:1399", "title_card", 1001, "9", "bob", "a", False, "Show")
    mf.follow("group-tv-2", "tv", "tmdb:1399", "title_card", 1002, "9", "bob", "b", False, "Show")
    mf.follow("group-tv-2", "tv", "tmdb:1399", "title_card", 1004, "9", "bob", "d", False, "Show")
    s = show_set({1: {1: card("a"), 2: card("b2"), 3: card("c")}})   # 2 changed, 3 new, 4 gone
    rows = [r for r in mf.list_for_item("group-tv-2", "tv", "tmdb:1399")]
    result = {"updated": [], "gone": [], "errors": []}
    mf._check_title("group-tv-2", "tv", "tmdb:1399", rows, [s], result)
    assert sorted(x[1] for x in SENT) == ["p12", "p13"], SENT
    assert result["updated"] == ["Show: title card S01E03 added; title card S01E02 updated in the set by bob"] and result["gone"] == ["Show"], result
    st = {r["season_index"]: (r["status"], r["image_id"]) for r in mf.list_for_item("group-tv-2", "tv", "tmdb:1399")}
    assert st[1002] == ("following", "b2") and st[1003] == ("following", "c") and st[1004][0] == "gone", st


def test_import_set_piece_and_pick():
    setup({"plex-1": "plex"})
    EPS.update({"plex-1": [{"key": "p11", "season": 1, "episode": 1}]})
    s = show_set({1: {1: card("a")}})
    mf._find_set = lambda mt, tmdb, sid: s
    out = mf.import_set("plex-1", "2", "tv", 1399, None, "9", ["title_card"], False)
    assert out["sent"] == ["title_card"] and SENT == [("plex-1", "p11", "https://img.mediux.io/a.jpg")], out
    out = mf.import_set("plex-1", "2", "movie", 603, None, "9", ["title_card"], False)
    assert out["sent"] == [], out
    plain = {**show_set({}, sid="8"), "popularity": 99, "poster": {"image_id": "p"}}
    with_cards = {**s, "popularity": 1}
    assert mf.pick_set([plain, with_cards], "", ["title_card"])["set_id"] == "9"
    # The title window's piece list leaves title card rows out.
    t = api.api_title("plex-1", "2", "tv", 1399, None)
    assert all(r["piece"] != "title_card" for r in t["pieces"]), t["pieces"]


def test_follow_index_round_trip():
    assert tc.follow_index(3, 12) == 3012 and tc.split_index(3012) == (3, 12) and tc.split_index(12) == (0, 12)


if __name__ == "__main__":
    _harness.run([test_build_sets_collects_title_cards, test_old_cache_without_title_cards_is_refetched,
                  test_import_sends_to_plex_and_jellyfin_and_follows, test_no_supported_server,
                  test_check_resends_changed_and_adds_new_cards, test_import_set_piece_and_pick,
                  test_follow_index_round_trip])
