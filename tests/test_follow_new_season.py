"""v1.9.52: a followed show set's season poster goes out when that season
arrives on the server (with the new-episode check), not only at the weekly
full follow check."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode
from backend import mediux_follow as mf, title_cards as tc

UP = []
SEASONS = {}
G, KEY = "group-tv-2", "tmdb:1399"


def entry(i):
    return {"url": f"https://img.mediux.io/{i}.jpg", "image_id": i}


def setup(season_rows=(1,)):
    UP.clear(); SEASONS.clear()
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Show',2020,1399,121361)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    custom_posters.group_members = lambda s, l, m: (G, [("plex-1", "2")])
    custom_posters.download = lambda url, force=False: url.encode()
    custom_posters._season_keys = lambda c: dict(SEASONS)
    custom_posters._upload_as_is = lambda c, is_tv, idx, data, *a, **k: UP.append((c["rating_key"], idx, data.decode()))
    mf._server_type = lambda sid: "plex"
    mf.schedule_check = lambda: True
    s = {"set_id": "9", "creator": "willtong93", "poster": entry("p"), "backdrop": None, "logo": None,
         "square_art": None, "thumb": None, "season_posters": {1: entry("s1"), 2: entry("s2")}, "title_cards": {}}
    mediux_client._write_cache("show", 1399, [s])
    mediux_client.get_show_sets = lambda t: mediux_client.cached_show_sets(t)
    mf.follow(G, "tv", KEY, "poster", -1, "9", "willtong93", "p", False, "Show")
    for n in season_rows:
        mf.follow(G, "tv", KEY, "poster", n, "9", "willtong93", f"s{n}", False, "Show")


def test_new_season_is_sent_when_it_arrives():
    setup()
    SEASONS[1] = "k1"
    out = mf.send_new_seasons()
    assert out["sent"] == 0 and out["missing"] == 1 and not UP, out
    SEASONS[2] = "k2"
    out = mf.send_new_seasons()
    assert out["sent"] == 1 and UP == [("k2", 2, "https://img.mediux.io/s2.jpg")], (out, UP)
    assert out["updated"] == ["Show: Season 2 poster sent, season added on your server"]
    assert any(r["season_index"] == 2 and r["status"] == "following" for r in mf.list_for_item(G, "tv", KEY))
    UP.clear()
    out = mf.send_new_seasons()
    assert out == {"sent": 0, "missing": 0, "updated": [], "errors": []} and not UP, out


def test_runs_with_the_new_episode_check():
    setup()
    SEASONS.update({1: "k1", 2: "k2"})
    assert tc._has_followed()
    out = tc.send_new_episodes({1399})
    assert UP == [("k2", 2, "https://img.mediux.io/s2.jpg")], (out, UP)


def test_imported_without_seasons_is_left_alone():
    setup(season_rows=())
    SEASONS.update({1: "k1", 2: "k2"})
    out = mf.send_new_seasons()
    assert out["sent"] == 0 and out["missing"] == 0 and not UP, out


def test_season_changed_by_hand_is_left_alone():
    setup(season_rows=(1, 2))
    mf.drop(G, "tv", KEY, "poster", 2)
    SEASONS.update({1: "k1", 2: "k2"})
    assert mf.send_new_seasons()["sent"] == 0 and not UP


def test_unfollowed_show_is_left_alone():
    setup()
    mf.drop(G, "tv", KEY, "poster", -1)
    SEASONS.update({1: "k1", 2: "k2"})
    assert not mf.has_followed_shows()
    assert mf.send_new_seasons()["sent"] == 0 and not UP


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
