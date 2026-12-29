"""v1.9.61: follow pieces a set doesn't have yet ("Follow when added")."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode, media_server, mediux_first
from backend import mediux_follow as mf
from backend.api import media_server_send, notifications

G = "group-movie-1"
calls = {}
SETS = {}


def set_(poster="p1", logo=None, backdrop=None, sid="9"):
    e = lambda i: {"url": f"https://img.mediux.io/{i}.png", "image_id": i} if i else None
    return {"set_id": sid, "creator": "bob", "poster": e(poster), "logo": e(logo), "backdrop": e(backdrop),
            "square_art": None, "thumb": None, "season_posters": {}, "title_cards": {}}


def setup(sets):
    calls.clear()
    SETS.clear()
    SETS.update(sets)
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('rk-plex-1','plex-1','1','The Matrix',1999,603)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    mediux_client.fetch_sets_now = lambda mt, tmdb: SETS.get((mt, tmdb), [])
    mediux_client.get_movie_sets = lambda tmdb: SETS.get(("movie", tmdb), [])
    mediux_client.changed_set_ids = lambda since, until=None: {"9"}
    custom_posters.download = lambda url, force=False: url.encode()
    custom_posters.group_members = lambda s, l, m: (G, [("plex-1", l)])
    mf._server_type = lambda sid: "plex"
    mf.schedule_check = lambda: True
    custom_posters._upload_as_is = lambda c, is_tv, si, data, title, year, is_collection=False, source="x": \
        calls.setdefault("poster", []).append(data.decode())
    poster_mode.set_manual = lambda *a, **k: None

    class FakeClient:
        def upload_image(self, item_id, itype, data, ctype, is_collection=False):
            calls.setdefault("art", []).append((itype.value, data.decode()))
    media_server.get_client = lambda sid: FakeClient()
    media_server_send.refresh_local_art_cache = lambda *a, **k: None
    import backend.api.save as save
    save.normalize_logo_for_plex = lambda b, ct="image/png": (b, "image/png")
    save.normalize_backdrop_for_plex = lambda b, ct="image/jpeg": (b, "image/jpeg")
    notifications.send_mediux_follow_notification = lambda u, g, e, full=False: calls.setdefault("notify", []).append(u)


def imp(pieces, wait=True):
    return mf.import_set("plex-1", "1", "movie", 603, None, "9", pieces, False, wait_missing=wait)


def waiting():
    return [w["piece"] for w in mf.wanted_for_item(G, "movie", "tmdb:603")]


def test_missing_piece_waits_when_asked():
    setup({("movie", 603): [set_()]})
    out = imp(["poster", "logo"])
    assert out["sent"] == ["poster"] and out["waiting"] == ["logo"] and out["skipped"] == [], out
    assert waiting() == ["logo"] and mf.any_following()


def test_missing_piece_skipped_without_wait():
    setup({("movie", 603): [set_()]})
    out = imp(["poster", "logo"], wait=False)
    assert out["waiting"] == [] and out["skipped"][0]["piece"] == "logo" and waiting() == []


def test_only_waiting_is_ok_and_counts_as_following():
    setup({("movie", 603): [set_()]})
    out = imp(["logo"])
    assert out["status"] == "ok" and out["sent"] == [] and out["waiting"] == ["logo"], out
    assert mf.any_following()


def test_check_sends_piece_once_added_and_follows_it():
    setup({("movie", 603): [set_()]})
    imp(["logo"])
    assert mf.run_check()["updated"] == []  # not there yet
    assert waiting() == ["logo"] and "art" not in calls
    SETS[("movie", 603)] = [set_(logo="l1")]
    res = mf.run_check(full=True)
    assert calls["art"] == [("logo", "https://img.mediux.io/l1.png")], calls
    assert res["updated"] == ["The Matrix: logo, just added to the set by bob"], res
    assert waiting() == []
    r = {x["piece"]: x for x in mf.list_for_item(G, "movie", "tmdb:603")}
    assert r["logo"]["status"] == "following" and r["logo"]["image_id"] == "l1"


def test_stop_clears_wait():
    setup({("movie", 603): [set_()]})
    imp(["logo"])
    assert mf.drop(G, "movie", "tmdb:603", "logo") == 1 and waiting() == []


def test_set_gone_clears_wait():
    setup({("movie", 603): [set_()]})
    imp(["logo"])
    SETS[("movie", 603)] = [set_(sid="other")]
    res = mf.run_check(full=True)
    assert res["gone"] == ["The Matrix"] and waiting() == []


def test_mediux_first_title_skipped():
    setup({("movie", 603): [set_()]})
    imp(["logo"])
    SETS[("movie", 603)] = [set_(logo="l1")]
    orig = mediux_first.is_on
    mediux_first.is_on = lambda *a, **k: True
    try:
        mf.run_check(full=True)
    finally:
        mediux_first.is_on = orig
    assert "art" not in calls and waiting() == ["logo"]


def test_outage_keeps_wait():
    setup({("movie", 603): [set_()]})
    imp(["logo"])
    mediux_client.fetch_sets_now = lambda mt, tmdb: None
    res = mf.run_check(full=True)
    assert res["skipped_outage"] and waiting() == ["logo"]


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
