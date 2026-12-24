"""v1.9.22: an applied boxset remembers its overlay preset; a boxset's collection
posters go to the matching collections; the weekly rescan only runs when switched
on and due; the title window's set list carries season poster thumbs."""
import time
import _harness
from backend import database as db, mediux_client, mediux_boxset as mb, custom_posters
from backend.api import mediux_follow as api

mediux_client.is_enabled = lambda: True
BOX = {"id": "77", "title": "Box", "creator": "c", "set_ids": ["1"],
       "collections": [{"tmdb_id": 119, "title": "The Lord of the Rings Collection", "set_id": "1",
                        "pieces": {"poster": {"image_id": "p", "url": "http://x/p.jpg", "thumb": "http://x/t.jpg"}}},
                       {"tmdb_id": 555, "title": "Nowhere Collection", "set_id": "2",
                        "pieces": {"poster": {"image_id": "q", "url": "http://x/q.jpg", "thumb": "t"}}},
                       {"tmdb_id": 9, "title": "No Poster", "set_id": "3", "pieces": {}}]}


def _colls(rows):
    with db.get_db() as c:
        for rk, sid, title, tid in rows:
            c.execute("INSERT INTO collection_cache (rating_key, title, library_id, server_id, tmdb_collection_id)"
                      " VALUES (?,?,?,?,?)", (rk, title, "lib-1", sid, tid))
        c.commit()


def test_remember_keeps_overlay_preset():
    mb.remember("g", "movie", BOX, ["poster"], True, "uniformlogo", "stock-poster")
    a = mb.applied("g", "movie")[0]
    assert (a["overlay_template_id"], a["overlay_preset_id"]) == ("uniformlogo", "stock-poster"), a
    mb.remember("g", "movie", BOX, ["poster"], False)
    a = mb.applied("g", "movie")[0]
    assert a["overlay_template_id"] is None and a["overlay_preset_id"] is None


def test_old_table_gets_the_column():
    with db.get_db() as c:
        c.execute("DROP TABLE mediux_boxsets")
        c.execute("CREATE TABLE mediux_boxsets (group_id TEXT NOT NULL, media_type TEXT NOT NULL, boxset_id TEXT NOT NULL,"
                  " title TEXT, creator TEXT, pieces TEXT, with_overlays INTEGER DEFAULT 0, applied_at TEXT,"
                  " PRIMARY KEY (group_id, media_type, boxset_id))")
        c.execute("INSERT INTO mediux_boxsets VALUES ('g','movie','5','Old','c','poster',0,'2026-01-01')")
        c.commit()
    mb.ensure_tables()
    a = mb.applied("g", "movie")[0]
    assert a["id"] == "5" and a["overlay_preset_id"] is None


def test_collection_targets_by_name_and_id():
    _colls([("c1", "plex-1", "The Lord of the Rings", None),
            ("c2", "plex-1", "Something Else", 119),      # TMDb id wins over the name
            ("c3", "plex-1", "Lord Rings Misnamed", 77)])  # wrong id: no
    got = sorted(r["rating_key"] for r in mb.collection_targets("plex-1", "lib-1", "movie", BOX["collections"][0]))
    assert got == ["c1", "c2"], got
    assert mb.collection_targets("plex-1", "lib-1", "movie", BOX["collections"][1]) == []


def test_send_collection_posters():
    _colls([("c1", "plex-1", "The Lord of the Rings", None)])
    sent = []
    orig_d, orig_u = custom_posters.download, custom_posters._upload_as_is
    custom_posters.download = lambda url: b"img:" + url.encode()
    custom_posters._upload_as_is = lambda copy, is_tv, season, data, title, year, is_collection=False, source="": \
        sent.append((copy["rating_key"], data, is_collection, is_tv))
    try:
        r = mb.send_collection_posters("plex-1", "lib-1", "movie", BOX)
    finally:
        custom_posters.download, custom_posters._upload_as_is = orig_d, orig_u
    assert sent == [("c1", b"img:http://x/p.jpg", True, False)], sent
    assert r["sent"] == ["The Lord of the Rings Collection"] and r["missing"] == ["Nowhere Collection"], r
    assert mb.send_collection_posters("plex-1", "lib-1", "tv", BOX)["sent"] == []
    st = mb.collections_status("plex-1", "lib-1", "movie", BOX)
    assert [(c["title"], c["servers"]) for c in st] == [("The Lord of the Rings Collection", ["plex-1"]),
                                                         ("Nowhere Collection", [])], st


def test_weekly_rescan_only_when_on_and_due():
    ran = []
    orig = mb.run_scan
    mb.run_scan = lambda s, l, m, force=False: (ran.append((s, l, m)), mb._scan.update(running=False, error=""))
    try:
        mb._scan.update(running=False, error="")
        mb._mark_scanned("plex-1", "lib-1", "movie")          # scanned, switch off
        assert mb.run_due_scans() == 0
        mb.set_auto_scan("plex-1", "lib-1", "movie", True)    # on, but scanned just now
        assert mb.run_due_scans() == 0 and mb.auto_scan_enabled("plex-1", "lib-1", "movie")
        with db.get_db() as c:
            c.execute("UPDATE mediux_boxset_autoscan SET last_run=?", (time.time() - 8 * 86400,))
            c.commit()
        assert mb.run_due_scans() == 1 and ran == [("plex-1", "lib-1", "movie")]
        assert mb.run_due_scans() == 1 - 1  # last_run moved on
        mb.set_auto_scan("plex-1", "lib-1", "movie", False)
        assert not mb.auto_scan_enabled("plex-1", "lib-1", "movie")
        assert mb.available("plex-1", "lib-1", "movie")["auto_scan"] is False
    finally:
        mb.run_scan = orig


def test_sets_carry_season_posters():
    orig = mediux_client.get_show_sets
    mediux_client.get_show_sets = lambda t: [{"set_id": 5, "title": "S", "creator": "c", "popularity": 1,
                                             "poster": {"thumb": "pt"},
                                             "season_posters": {2: {"thumb": "s2"}, 1: {"url": "s1"}, 0: {}}}]
    try:
        out = api.api_sets("tv", 7)["sets"][0]
    finally:
        mediux_client.get_show_sets = orig
    assert out["season_posters"] == [{"season": 1, "thumb": "s1"}, {"season": 2, "thumb": "s2"}], out
    assert out["seasons"] == 3


if __name__ == "__main__":
    _harness.run([test_remember_keeps_overlay_preset, test_old_table_gets_the_column, test_collection_targets_by_name_and_id,
                  test_send_collection_posters, test_weekly_rescan_only_when_on_and_due, test_sets_carry_season_posters])
