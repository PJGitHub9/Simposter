"""v1.9.59: link a boxset's collection to a collection on your servers by hand
(its name there is different), so its collection poster goes there."""
import _harness
from fastapi import HTTPException
from backend import database as db, mediux_boxset as mb, custom_posters
from backend.api import mediux_follow as api

BOX = {"id": "77", "title": "Box", "creator": "c", "set_ids": ["1"],
       "collections": [{"tmdb_id": 119, "title": "The Lord of the Rings Collection", "set_id": "1",
                        "pieces": {"poster": {"image_id": "p", "url": "http://x/p.jpg", "thumb": "t"}}}]}
LOTR = BOX["collections"][0]


def colls(rows):
    with db.get_db() as c:
        for rk, sid, title in rows:
            c.execute("INSERT INTO collection_cache (rating_key, title, library_id, server_id) VALUES (?,?,?,?)",
                      (rk, title, "lib-1", sid))
        c.commit()
    mb.ensure_tables()


def keys(rows):
    return sorted(r["rating_key"] for r in rows)


def test_no_match_until_linked_then_unlink():
    colls([("c1", "plex-1", "Middle-earth Saga"), ("c2", "plex-1", "Star Wars")])
    assert mb.collection_targets("plex-1", "lib-1", "movie", LOTR) == []
    api.api_boxset_collection_link(api.CollectionLinkRequest(library_id="lib-1", tmdb_collection_id=119,
                                                              target_server_id="plex-1", target_rating_key="c1"))
    assert keys(mb.collection_targets("plex-1", "lib-1", "movie", LOTR)) == ["c1"]
    st = mb.collections_status("plex-1", "lib-1", "movie", BOX)
    assert st[0]["linked"] is True and st[0]["names"] == ["Middle-earth Saga"], st
    api.api_boxset_collection_link(api.CollectionLinkRequest(library_id="lib-1", tmdb_collection_id=119))
    assert mb.collection_targets("plex-1", "lib-1", "movie", LOTR) == []


def test_link_wins_over_name_match():
    colls([("c1", "plex-1", "The Lord of the Rings"), ("c9", "plex-1", "LOTR Extended")])
    assert keys(mb.collection_targets("plex-1", "lib-1", "movie", LOTR)) == ["c1"]
    mb.set_collection_link("plex-1", "lib-1", "movie", 119, "plex-1", "c9")
    assert keys(mb.collection_targets("plex-1", "lib-1", "movie", LOTR)) == ["c9"]


def test_link_to_a_gone_collection_falls_back_to_name():
    colls([("c1", "plex-1", "The Lord of the Rings")])
    mb.set_collection_link("plex-1", "lib-1", "movie", 119, "plex-1", "deleted")
    assert keys(mb.collection_targets("plex-1", "lib-1", "movie", LOTR)) == ["c1"]
    assert mb.collections_status("plex-1", "lib-1", "movie", BOX)[0]["linked"] is False


def test_unknown_target_refused():
    colls([("c1", "plex-1", "Something")])
    try:
        api.api_boxset_collection_link(api.CollectionLinkRequest(library_id="lib-1", tmdb_collection_id=119,
                                                                  target_server_id="plex-1", target_rating_key="nope"))
        raise AssertionError("accepted an unknown collection")
    except HTTPException as e:
        assert e.status_code == 400


def test_choices_and_send_uses_link():
    colls([("c1", "plex-1", "Middle-earth Saga"), ("c2", "plex-1", "Alien")])
    ch = api.api_boxset_collection_choices("plex-1", "lib-1", "movie")["collections"]
    assert [c["title"] for c in ch] == ["Alien", "Middle-earth Saga"], ch
    mb.set_collection_link("plex-1", "lib-1", "movie", 119, "plex-1", "c1")
    sent = []
    orig_d, orig_u = custom_posters.download, custom_posters._upload_as_is
    custom_posters.download = lambda url: b"img"
    custom_posters._upload_as_is = lambda copy, *a, **k: sent.append(copy["rating_key"])
    try:
        r = mb.send_collection_posters("plex-1", "lib-1", "movie", BOX)
    finally:
        custom_posters.download, custom_posters._upload_as_is = orig_d, orig_u
    assert sent == ["c1"] and r["sent"] == ["The Lord of the Rings Collection"], (sent, r)


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
