"""v1.9.87: a boxset's own poster can go to a collection on your servers
(for example "Wizarding World"), linked by hand or matched by name."""
import _harness
from backend import database as db, mediux_boxset as mb, custom_posters
from backend.api import mediux_follow as api

HP = {"tmdb_id": 1241, "title": "Harry Potter Collection", "set_id": "1",
      "pieces": {"poster": {"image_id": "hp", "url": "http://x/hp.jpg", "thumb": "t1"}}}
BOX = {"id": "55", "title": "Wizarding World (of Harry Potter) Collection Boxset", "creator": "c", "set_ids": ["1"],
       "poster": {"image_id": "ww", "url": "http://x/ww.jpg", "thumb": "tw"},
       "collections": [HP], "items": []}


def colls(rows):
    with db.get_db() as c:
        for rk, sid, title in rows:
            c.execute("INSERT INTO collection_cache (rating_key, title, library_id, server_id) VALUES (?,?,?,?)",
                      (rk, title, "lib-1", sid))
        c.commit()
    mb.ensure_tables()


def send(box):
    sent = []
    orig_d, orig_u = custom_posters.download, custom_posters._upload_as_is
    custom_posters.download = lambda url: url.encode()
    custom_posters._upload_as_is = lambda copy, _o, _p, data, *a, **k: sent.append((copy["rating_key"], data.decode()))
    try:
        r = mb.send_collection_posters("plex-1", "lib-1", "movie", box)
    finally:
        custom_posters.download, custom_posters._upload_as_is = orig_d, orig_u
    return sent, r


def test_listed_first_and_optional_until_linked():
    colls([("c1", "plex-1", "Harry Potter"), ("c2", "plex-1", "Hogwarts Films")])
    st = mb.collections_status("plex-1", "lib-1", "movie", BOX)
    assert [(c["tmdb_id"], c["boxset"], c["servers"]) for c in st] == [(-55, True, []), (1241, False, ["plex-1"])], st
    sent, r = send(BOX)
    assert sent == [("c1", "http://x/hp.jpg")] and r["missing"] == [], (sent, r)
    api.api_boxset_collection_link(api.CollectionLinkRequest(library_id="lib-1", tmdb_collection_id=-55,
                                                              target_server_id="plex-1", target_rating_key="c2"))
    st = mb.collections_status("plex-1", "lib-1", "movie", BOX)
    assert st[0]["linked"] and st[0]["names"] == ["Hogwarts Films"], st
    sent, r = send(BOX)
    assert sorted(sent) == [("c1", "http://x/hp.jpg"), ("c2", "http://x/ww.jpg")], sent


def test_name_match_drops_boxset_word_but_never_takes_a_set_collection():
    colls([("c2", "plex-1", "Wizarding World (of Harry Potter)")])
    assert mb.collections_status("plex-1", "lib-1", "movie", BOX)[0]["servers"] == ["plex-1"]
    # A boxset named like its only collection: the collection set keeps it.
    same = {**BOX, "title": "Harry Potter Collection"}
    colls([("c1", "plex-1", "Harry Potter")])
    st = mb.collections_status("plex-1", "lib-1", "movie", same)
    assert st[0]["boxset"] and st[0]["servers"] == [] and st[1]["servers"] == ["plex-1"], st


def test_name_without_the_brackets_matches():
    colls([("c3", "plex-1", "Wizarding World")])
    st = mb.collections_status("plex-1", "lib-1", "movie", BOX)
    assert st[0]["servers"] == ["plex-1"] and st[0]["names"] == ["Wizarding World"], st


def test_borrowed_poster_is_not_offered():
    box = {**BOX, "poster": HP["pieces"]["poster"]}
    assert [c["tmdb_id"] for c in mb.collections_status("plex-1", "lib-1", "movie", box)] == [1241]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
