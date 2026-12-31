"""Task 3: import a MediUX set for one title and follow it."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode, overlay_only, media_server
from backend import mediux_follow as mf
from backend.api import media_server_send

SET = {"set_id": "9", "creator": "bob",
       "poster": {"url": "https://img.mediux.io/p.png", "image_id": "p1"},
       "logo": {"url": "https://img.mediux.io/l.png", "image_id": "l1"},
       "backdrop": None,
       "square_art": {"url": "https://img.mediux.io/s.png", "image_id": "s1"},
       "thumb": None, "season_posters": {}}
calls = {}


class FakeClient:
    def __init__(self, sid):
        self.sid = sid

    def upload_image(self, item_id, itype, data, ctype, is_collection=False):
        calls.setdefault("art", []).append((self.sid, item_id, itype.value))


def setup(types):
    """types: {server_id: type}; one copy of tmdb 603 per server."""
    calls.clear()
    with db.get_db() as c:
        for sid in types:
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (f"rk-{sid}", sid, "lib-" + sid, "The Matrix", 1999, 603))
        c.commit()
    mediux_client.get_movie_sets = lambda tmdb: [SET] if tmdb == 603 else []
    custom_posters.download = lambda url, force=False: b"img:" + url.encode()
    custom_posters.group_members = lambda s, l, m: ("grp-1", [(sid, "lib-" + sid) for sid in types])
    mf._server_type = lambda sid: types.get(sid, "")
    custom_posters._upload_as_is = lambda c, is_tv, si, data, title, year, is_collection=False, source="x": \
        calls.setdefault("poster", []).append((c["server_id"], c["rating_key"], source))
    media_server.get_client = lambda sid: FakeClient(sid)
    media_server_send.refresh_local_art_cache = lambda *a, **k: None
    media_server_send.upload_with_stale_retry = lambda sid, client, rk, si, up: (up(rk), (rk, rk))[1]
    poster_mode.set_manual = lambda gid, mt, items, mode, **k: calls.setdefault("mode", []).append(mode) or 1
    import backend.api.save as save
    save.normalize_logo_for_plex = lambda b, ct="image/png": (b, "image/png")
    save.normalize_backdrop_for_plex = lambda b, ct="image/jpeg", for_plex=True: (b, "image/jpeg")


def _follows():
    return {(r["piece"], r["season_index"]): r for r in mf.list_for_item("grp-1", "movie", "tmdb:603")}


def test_import_poster_and_logo_follows_both():
    setup({"plex-1": "plex", "jf-1": "jellyfin"})
    res = mf.import_set("plex-1", "lib-plex-1", "movie", 603, None, "9", ["poster", "logo", "backdrop"], False)
    assert res["status"] == "ok", res
    assert res["sent"] == ["poster", "logo"], res
    assert {"piece": "backdrop", "reason": "Not in this set"} in res["skipped"]
    assert sorted(calls["poster"]) == [("jf-1", "rk-jf-1", "mediux_follow"), ("plex-1", "rk-plex-1", "mediux_follow")]
    assert sorted(a[0] for a in calls["art"]) == ["jf-1", "plex-1"]
    assert calls["mode"] == ["leave_alone"]
    f = _follows()
    assert f[("poster", -1)]["image_id"] == "p1" and f[("logo", -1)]["image_id"] == "l1"
    assert f[("poster", -1)]["status"] == "following" and f[("poster", -1)]["creator"] == "bob"


def test_square_art_skipped_without_plex():  # Review Focus 5
    setup({"jf-1": "jellyfin"})
    res = mf.import_set("jf-1", "lib-jf-1", "movie", 603, None, "9", ["square_art"], False)
    assert res["errors"] == [] and res["sent"] == []
    assert res["skipped"] == [{"piece": "square_art", "reason": "Square art is Plex only"}], res
    assert "art" not in calls and _follows() == {}


def test_square_art_sent_to_plex_only():
    setup({"plex-1": "plex", "jf-1": "jellyfin"})
    res = mf.import_set("plex-1", "lib-plex-1", "movie", 603, None, "9", ["square_art"], False)
    assert res["status"] == "ok" and calls["art"] == [("plex-1", "rk-plex-1", "square_art")], (res, calls)


def test_with_overlays_sets_overlay_only_and_stores_clean_copy():
    setup({"plex-1": "plex"})
    seen = {}
    overlay_only._group_auto_generate = lambda *a: {"template_id": "uniformlogo", "preset_id": "p"}

    def fake_apply(sid, rk, lib, is_tv, tpl, preset, source, **kw):
        seen.update(sid=sid, rk=rk, preset=preset, source=source)
        return {"status": "ok", "results": [{"status": "ok", "server_id": sid}]}
    overlay_only.apply_for_title = fake_apply
    res = mf.import_set("plex-1", "lib-plex-1", "movie", 603, None, "9", ["poster"], True)
    assert res["status"] == "ok", res
    assert calls["mode"] == ["overlay_only"] and "poster" not in calls
    assert seen == {"sid": "plex-1", "rk": "rk-plex-1", "preset": "p", "source": "mediux_follow"}
    with db.get_db() as c:
        row = c.execute("SELECT url, source FROM custom_posters WHERE item_key='tmdb:603'").fetchone()
    assert row["url"] == SET["poster"]["url"] and row["source"] == "mediux_follow"
    assert _follows()[("poster", -1)]["with_overlays"] is True


def test_unknown_set_is_error():
    setup({"plex-1": "plex"})
    res = mf.import_set("plex-1", "lib-plex-1", "movie", 603, None, "nope", ["poster"], False)
    assert res["status"] == "error" and res["sent"] == [] and _follows() == {}, res


def test_failed_send_not_followed():
    setup({"plex-1": "plex"})
    def boom(*a, **k):
        raise RuntimeError("Plex said no")
    custom_posters._upload_as_is = boom
    res = mf.import_set("plex-1", "lib-plex-1", "movie", 603, None, "9", ["poster", "logo"], False)
    assert res["status"] == "partial" and res["sent"] == ["logo"], res
    assert ("poster", -1) not in _follows()


if __name__ == "__main__":
    _harness.run([test_import_poster_and_logo_follows_both, test_square_art_skipped_without_plex,
                  test_square_art_sent_to_plex_only, test_with_overlays_sets_overlay_only_and_stores_clean_copy,
                  test_unknown_set_is_error, test_failed_send_not_followed])
