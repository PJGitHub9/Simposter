"""v1.9.120: follow a stopped piece again (a season poster, or the backdrop)
without sending the rest of the set."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode, media_server
from backend import mediux_follow as mf
from backend.api import media_server_send


def entry(i):
    return {"url": f"https://img.mediux.io/{i}.png", "image_id": i}


SET = {"set_id": "23094", "creator": "willtong93", "poster": entry("p"), "logo": None,
       "backdrop": entry("b"), "square_art": None, "thumb": None,
       "season_posters": {n: entry(f"s{n}") for n in range(1, 7)}, "title_cards": {}}
calls = {}


class FakeClient:
    def __init__(self, sid):
        self.sid = sid

    def upload_image(self, item_id, itype, data, ctype, is_collection=False):
        calls.setdefault("art", []).append((self.sid, item_id, itype.value))


def setup():
    calls.clear()
    with db.get_db() as c:
        for sid in ("plex-1", "jf-1"):
            c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (f"rk-{sid}", sid, "lib-" + sid, "Only Murders in the Building", 2021, 107113))
        c.commit()
    mediux_client.get_show_sets = lambda tmdb: [SET] if tmdb == 107113 else []
    custom_posters.download = lambda url, force=False: b"img:" + url.encode()
    custom_posters.group_members = lambda s, l, m: ("grp-1", [("plex-1", "lib-plex-1"), ("jf-1", "lib-jf-1")])
    custom_posters._season_keys = lambda c: {n: f"{c['server_id']}-season-{n}" for n in range(1, 7)}
    mf._server_type = lambda sid: {"plex-1": "plex", "jf-1": "jellyfin"}.get(sid, "")
    custom_posters._upload_as_is = lambda c, is_tv, si, data, title, year, is_collection=False, source="x": \
        calls.setdefault("poster", []).append((c["server_id"], si, data.decode(), source))
    media_server.get_client = lambda sid: FakeClient(sid)
    media_server_send.refresh_local_art_cache = lambda *a, **k: None
    media_server_send.upload_with_stale_retry = lambda sid, client, rk, si, up: (up(rk), (rk, rk))[1]
    poster_mode.set_manual = lambda gid, mt, items, mode, **k: calls.setdefault("mode", []).append(mode) or 1
    import backend.api.save as save
    save.normalize_backdrop_for_plex = lambda b, ct="image/jpeg", for_plex=True: (b, "image/jpeg")
    mf.schedule_check = lambda: True
    for n in range(-1, 7):
        mf.follow("grp-1", "tv", "tmdb:107113", "poster", n, "23094", "willtong93", f"s{n}", False, "OMITB")
    mf.follow("grp-1", "tv", "tmdb:107113", "backdrop", -1, "23094", "willtong93", "b", False, "OMITB")


def _rows():
    return {(r["piece"], r["season_index"]): r for r in mf.list_for_item("grp-1", "tv", "tmdb:107113")}


def test_season_6_follows_again_and_sends_only_season_6():
    setup()
    mf.drop("grp-1", "tv", "tmdb:107113", "poster", 6, reason="Stopped by you")
    assert _rows()[("poster", 6)]["status"] == "dropped"
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "poster", 6)
    assert res["status"] == "ok" and res["sent"] == ["poster"], res
    # Season 6 only, to both servers, as a follow update (not a hand change).
    assert sorted(calls["poster"]) == [("jf-1", 6, "img:https://img.mediux.io/s6.png", "mediux_follow"),
                                       ("plex-1", 6, "img:https://img.mediux.io/s6.png", "mediux_follow")], calls
    assert "mode" not in calls  # the poster mode is left as it is
    r = _rows()[("poster", 6)]
    assert r["status"] == "following" and r["creator"] == "willtong93" and r["image_id"] == "s6"
    assert all(_rows()[("poster", n)]["status"] == "following" for n in range(-1, 7))


def test_already_following_sends_nothing():
    setup()
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "poster", 3)
    assert res["status"] == "ok" and res["sent"] == [] and "poster" not in calls


def test_never_followed_is_an_error():
    setup()
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "poster", 9)
    assert res["status"] == "error" and "never came from a MediUX set" in res["errors"][0], res


def test_season_missing_from_set_is_an_error():
    setup()
    mf.follow("grp-1", "tv", "tmdb:107113", "poster", 7, "23094", "willtong93", "s7", False, "OMITB")
    mf.drop("grp-1", "tv", "tmdb:107113", "poster", 7, reason="Stopped by you")
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "poster", 7)
    assert res["status"] == "error" and "no longer has season 7" in res["errors"][0], res
    assert _rows()[("poster", 7)]["status"] == "dropped"


def test_backdrop_follows_again():
    setup()
    mf.drop("grp-1", "tv", "tmdb:107113", "backdrop", -1, reason="Changed by hand")
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "backdrop", -1)
    assert res["status"] == "ok" and res["sent"] == ["backdrop"], res
    assert sorted(a[0] for a in calls["art"]) == ["jf-1", "plex-1"]
    assert "poster" not in calls
    assert _rows()[("backdrop", -1)]["status"] == "following"


def test_failed_send_stays_stopped():
    setup()
    mf.drop("grp-1", "tv", "tmdb:107113", "poster", 6, reason="Stopped by you")

    def boom(*a, **k):
        raise RuntimeError("Plex said no")
    custom_posters._upload_as_is = boom
    res = mf.refollow("plex-1", "lib-plex-1", "tv", 107113, None, "poster", 6)
    assert res["status"] == "error" and res["errors"], res
    assert _rows()[("poster", 6)]["status"] == "dropped"


def test_api_refollow():
    setup()
    mf.drop("grp-1", "tv", "tmdb:107113", "poster", 6, reason="Stopped by you")
    from fastapi import HTTPException
    from backend.api import mediux_follow as api
    res = api.api_refollow(api.RefollowRequest(server_id="plex-1", library_id="lib-plex-1", media_type="tv",
                                               tmdb_id=107113, piece="poster", season_index=6))
    assert res["status"] == "ok"
    try:
        api.api_refollow(api.RefollowRequest(server_id="plex-1", library_id="lib-plex-1", media_type="tv",
                                             tmdb_id=107113, piece="title_card", season_index=6001))
        assert False, "title cards are refused here"
    except HTTPException as e:
        assert e.status_code == 400


def test_add_overlays_keeps_following_with_overlays():
    """v2.2.0 Fix: a set imported without overlays is sent again with them and still followed."""
    from backend import overlay_only
    setup()
    seen = []
    real = (overlay_only.apply_for_title, custom_posters.store)
    overlay_only.apply_for_title = lambda *a, **k: seen.append((k.get("include_series"), k.get("affected_seasons"))) or {
        "status": "ok", "results": [{"status": "ok", "season_index": None}]}
    custom_posters.store = lambda *a, **k: None
    try:
        out = mf.add_overlays("plex-1", "lib-plex-1", "tv", 107113, None)
    finally:
        overlay_only.apply_for_title, custom_posters.store = real
    assert out["status"] == "ok", out
    assert calls["mode"] == ["overlay_only"] and seen and seen[0][0] is True, (calls, seen)
    rows = _rows()
    assert rows[("poster", -1)]["status"] == "following" and rows[("poster", -1)]["with_overlays"], rows[("poster", -1)]


def test_add_overlays_failed_send_keeps_plan():
    """A Fix whose send fails changes nothing: the title stays flagged."""
    from backend import overlay_only
    setup()
    real = (overlay_only.apply_for_title, custom_posters.store)
    overlay_only.apply_for_title = lambda *a, **k: {"status": "error", "results": [], "error": "boom"}
    custom_posters.store = lambda *a, **k: None
    try:
        mf.add_overlays("plex-1", "lib-plex-1", "tv", 107113, None)
    finally:
        overlay_only.apply_for_title, custom_posters.store = real
    assert not calls.get("mode"), calls
    assert not _rows()[("poster", -1)]["with_overlays"]


if __name__ == "__main__":
    _harness.run([test_season_6_follows_again_and_sends_only_season_6, test_already_following_sends_nothing,
                  test_never_followed_is_an_error, test_season_missing_from_set_is_an_error,
                  test_backdrop_follows_again, test_failed_send_stays_stopped, test_api_refollow,
                  test_add_overlays_keeps_following_with_overlays,
                  test_add_overlays_failed_send_keeps_plan])
