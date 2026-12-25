"""Task 6: scheduled follow check."""
import _harness
from datetime import date
from backend import database as db, mediux_client, custom_posters, poster_mode, media_server
from backend import mediux_follow as mf
from backend.api import media_server_send, notifications

G = "group-movie-1"
calls = {}


def set_(poster="p2", logo="l1", seasons=None, sid="9"):
    return {"set_id": sid, "creator": "bob",
            "poster": {"url": f"https://img.mediux.io/{poster}.png", "image_id": poster} if poster else None,
            "logo": {"url": f"https://img.mediux.io/{logo}.png", "image_id": logo} if logo else None,
            "backdrop": None, "square_art": None, "thumb": None,
            "season_posters": {n: {"url": f"https://img.mediux.io/{i}.png", "image_id": i}
                               for n, i in (seasons or {}).items()}}


def setup(sets, feed=None, types=None):
    """sets: {(media_type, tmdb): [set] or None (outage)}; feed: set ids or None (outage)."""
    calls.clear()
    types = types or {"plex-1": "plex"}
    with db.get_db() as c:
        for sid in types:
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (f"rk-{sid}", sid, "1", "The Matrix", 1999, 603))
            c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                      "VALUES (?,?,?,?,?,?,?)", (f"tv-{sid}", sid, "2", "Show", 2020, 1399, 121361))
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: f"group-{m}-{1 if m == 'movie' else 2}"
    mediux_client.fetch_sets_now = lambda mt, tmdb: sets.get((mt, tmdb), [])
    mediux_client.changed_set_ids = lambda since, until=None: (
        calls.setdefault("feed_since", []).append(since) or (None if feed is None else set(feed)))
    custom_posters.download = lambda url, force=False: url.encode()
    custom_posters.group_members = lambda s, l, m: (poster_mode.group_id_for(s, l, m), [(x, l) for x in types])
    custom_posters._season_keys = lambda c: {1: c["rating_key"] + "-s1", 2: c["rating_key"] + "-s2"}
    mf._server_type = lambda sid: types.get(sid, "")
    custom_posters._upload_as_is = lambda c, is_tv, si, data, title, year, is_collection=False, source="x": \
        calls.setdefault("poster", []).append((c["server_id"], c["rating_key"], si, data.decode(), source))
    poster_mode.set_manual = lambda *a: calls.setdefault("mode", []).append(a[-1])

    class FakeClient:
        def upload_image(self, item_id, itype, data, ctype, is_collection=False):
            calls.setdefault("art", []).append((item_id, itype.value, data.decode()))
    media_server.get_client = lambda sid: FakeClient()
    media_server_send.refresh_local_art_cache = lambda *a, **k: None
    import backend.api.save as save
    save.normalize_logo_for_plex = lambda b, ct="image/png": (b, "image/png")
    notifications.send_mediux_follow_notification = lambda u, g, e, full=False: calls.setdefault("notify", []).append((u, g))


def movie_follow(poster="p1", logo="l1"):
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", poster, False, "The Matrix")
    mf.follow(G, "movie", "tmdb:603", "logo", -1, "9", "bob", logo, False, "The Matrix")


def rows(mt="movie", key="tmdb:603", gid=G):
    return {(r["piece"], r["season_index"]): r for r in mf.list_for_item(gid, mt, key)}


def test_changed_image_is_sent_and_recorded():
    setup({("movie", 603): [set_(poster="p2")]}, feed={"9"})
    movie_follow()
    res = mf.run_check()
    assert res["updated"] == ["The Matrix: poster updated in the set by bob"] and res["errors"] == [], res
    assert calls["poster"] == [("plex-1", "rk-plex-1", None, "https://img.mediux.io/p2.png", "mediux_follow")]
    assert "art" not in calls and "mode" not in calls  # logo unchanged; mode left alone
    r = rows()
    assert r[("poster", -1)]["image_id"] == "p2" and r[("poster", -1)]["status"] == "following"
    assert calls["notify"] == [(["The Matrix: poster updated in the set by bob"], [])], calls["notify"]
    assert mf._get_state("last_feed_date") == mediux_client._utc_today().isoformat()


def test_changed_logo_is_sent():
    setup({("movie", 603): [set_(poster="p1", logo="l2")]}, feed={"9"})
    movie_follow()
    res = mf.run_check()
    assert calls["art"] == [("rk-plex-1", "logo", "https://img.mediux.io/l2.png")], calls
    assert rows()[("logo", -1)]["image_id"] == "l2" and [u.split(":")[0] for u in res["updated"]] == ["The Matrix"] and "logo updated" in res["updated"][0]


def test_unchanged_does_nothing():
    setup({("movie", 603): [set_(poster="p1")]}, feed={"9"})
    movie_follow()
    res = mf.run_check()
    assert res["checked"] == 1 and res["updated"] == [] and "poster" not in calls and "notify" not in calls


def test_set_not_in_feed_not_read():
    setup({("movie", 603): [set_(poster="p2")]}, feed={"12345"})
    movie_follow()
    res = mf.run_check()
    assert res["checked"] == 0 and "poster" not in calls


def test_incomplete_feed_reads_every_followed_set():
    setup({("movie", 603): [set_(poster="p2")]}, feed={mediux_client.FEED_INCOMPLETE})
    movie_follow()
    assert [u.split(":")[0] for u in mf.run_check()["updated"]] == ["The Matrix"]


def test_removed_piece_marked_gone():  # Review Focus 1
    setup({("movie", 603): [set_(poster="p1", logo=None)]}, feed={"9"})
    movie_follow()
    res = mf.run_check()
    r = rows()
    assert r[("logo", -1)]["status"] == "gone" and r[("logo", -1)]["status_reason"] == "Removed by the creator"
    assert r[("poster", -1)]["status"] == "following"
    assert "art" not in calls and "poster" not in calls  # nothing blank sent
    assert res["gone"] == ["The Matrix"] and calls["notify"] == [([], ["The Matrix"])]


def test_whole_set_removed_marked_gone():  # Review Focus 1
    setup({("movie", 603): [set_(sid="other")]}, feed={"9"})
    movie_follow()
    mf.run_check()
    assert {r["status"] for r in rows().values()} == {"gone"} and "poster" not in calls


def test_outage_skips_without_dropping():  # Review Focus 2
    setup({}, feed=None)
    movie_follow()
    res = mf.run_check()
    assert res["skipped_outage"] is True and "notify" not in calls
    assert {r["status"] for r in rows().values()} == {"following"}
    assert mf._get_state("last_feed_date") is None


def test_sets_outage_mid_run_skips_without_marking_gone():  # Review Focus 2
    setup({("movie", 603): None}, feed={"9"})
    movie_follow()
    res = mf.run_check(full=True)
    assert res["skipped_outage"] is True and "notify" not in calls
    assert {r["status"] for r in rows().values()} == {"following"}


def test_feed_window_capped_and_resumes():
    setup({("movie", 603): [set_(poster="p1")]}, feed={"9"})
    movie_follow()
    mf._set_state("last_feed_date", "2020-01-01")
    mf.run_check()
    since = calls["feed_since"][0]
    assert (mediux_client._utc_today() - since).days == 13, since
    mf.run_check()
    assert calls["feed_since"][1] == mediux_client._utc_today()


def test_new_season_poster_followed():
    setup({("tv", 1399): [set_(poster="p1", logo=None, seasons={1: "s1a", 2: "s2a"}, sid="7")]}, feed={"7"})
    mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", -1, "7", "bob", "p1", False, "Show")
    mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", 1, "7", "bob", "s1a", False, "Show")
    res = mf.run_check()
    assert calls["poster"] == [("plex-1", "tv-plex-1-s2", 2, "https://img.mediux.io/s2a.png", "mediux_follow")], calls
    r = rows("tv", "tmdb:1399", "group-tv-2")
    assert r[("poster", 2)]["status"] == "following" and r[("poster", 2)]["image_id"] == "s2a"
    assert [u.split(":")[0] for u in res["updated"]] == ["Show"], res


def test_dropped_season_not_refollowed():
    setup({("tv", 1399): [set_(poster="p1", logo=None, seasons={1: "s1b"}, sid="7")]}, feed={"7"})
    mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", -1, "7", "bob", "p1", False, "Show")
    mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", 1, "7", "bob", "s1a", False, "Show")
    mf.drop("group-tv-2", "tv", "tmdb:1399", "poster", 1)
    mf.run_check()
    assert "poster" not in calls
    assert rows("tv", "tmdb:1399", "group-tv-2")[("poster", 1)]["status"] == "dropped"


def test_stale_jellyfin_id_retried():  # Review Focus 3
    setup({("movie", 603): [set_(poster="p1", logo="l2")]}, feed={"9"}, types={"jf-1": "jellyfin"})
    movie_follow()
    seen = []

    def stale_retry(sid, client, rk, si, up):
        seen.append(rk)
        up("new-id")  # the real helper re-finds the item by TMDb id after a 404
        return "new-id", "new-id"
    media_server_send.upload_with_stale_retry = stale_retry
    res = mf.run_check()
    assert seen == ["rk-jf-1"] and calls["art"] == [("new-id", "logo", "https://img.mediux.io/l2.png")]
    assert rows()[("logo", -1)]["status"] == "following" and res["errors"] == []


def test_failed_send_keeps_old_image_for_retry():
    setup({("movie", 603): [set_(poster="p2")]}, feed={"9"})
    movie_follow()

    def boom(*a, **k):
        raise RuntimeError("Plex is down")
    custom_posters._upload_as_is = boom
    res = mf.run_check()
    r = rows()[("poster", -1)]
    assert r["status"] == "following" and r["image_id"] == "p1" and res["errors"], res


def test_nothing_followed_is_quick():
    setup({}, feed={"9"})
    res = mf.run_check()
    assert res["checked"] == 0 and "feed_since" not in calls


if __name__ == "__main__":
    _harness.run([test_changed_image_is_sent_and_recorded, test_changed_logo_is_sent, test_unchanged_does_nothing,
                  test_set_not_in_feed_not_read, test_incomplete_feed_reads_every_followed_set,
                  test_removed_piece_marked_gone, test_whole_set_removed_marked_gone,
                  test_outage_skips_without_dropping, test_sets_outage_mid_run_skips_without_marking_gone,
                  test_feed_window_capped_and_resumes, test_new_season_poster_followed,
                  test_dropped_season_not_refollowed, test_stale_jellyfin_id_retried,
                  test_failed_send_keeps_old_image_for_retry, test_nothing_followed_is_quick])
