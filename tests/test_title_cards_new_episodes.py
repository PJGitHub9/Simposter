"""v1.9.25: cards of a followed title-card set are sent when their episode
arrives (after a scan, a Sonarr import or a Tautulli "added"), from the cached
set list, without waiting for the follow check."""
import time
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode
from backend import mediux_follow as mf, title_cards as tc

SENT = []
EPS = {}
ASKED = []


def card(i):
    return {"url": f"https://img.mediux.io/{i}.jpg", "thumb": f"t{i}", "image_id": i}


def show_set(cards, sid="9"):
    return {"set_id": sid, "creator": "bob", "poster": None, "backdrop": None, "logo": None,
            "square_art": None, "thumb": None, "season_posters": {}, "title_cards": cards}


def setup(cards):
    SENT.clear(); EPS.clear(); ASKED.clear()
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Show',2020,1399,121361)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: "group-tv-2"
    custom_posters.group_members = lambda s, l, m: ("group-tv-2", [("plex-1", "2")])
    custom_posters.download = lambda url, force=False: url.encode()
    mf._server_type = lambda sid: "plex"
    tc.episodes = lambda sid, key, refresh=False: EPS.get(sid, [])
    tc._send = lambda typ, sid, item, data, origin=None: SENT.append((item, data.decode()))
    mf.schedule_check = lambda: True
    mediux_client._write_cache("show", 1399, [show_set(cards)])
    mediux_client.get_show_sets = lambda t: ASKED.append(t) or mediux_client.cached_show_sets(t)


def test_new_episode_card_is_sent_once():
    setup({1: {1: card("a"), 2: card("b")}})
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}]
    tc.import_cards("plex-1", "2", 1399, None, "9")
    assert SENT == [("p11", "https://img.mediux.io/a.jpg")]
    SENT.clear(); ASKED.clear()
    # Nothing new on the server: nothing sent, E02 still pending
    out = tc.send_new_episodes()
    assert out["sent"] == 0 and out["missing"] == 1 and not SENT and not ASKED, out
    # E02 arrives
    EPS["plex-1"].append({"key": "p12", "season": 1, "episode": 2})
    out = tc.send_new_episodes()
    assert out["sent"] == 1 and SENT == [("p12", "https://img.mediux.io/b.jpg")], (out, SENT)
    SENT.clear()
    out = tc.send_new_episodes()   # now followed: nothing pending, no server call
    assert out == {"sent": 0, "missing": 0, "shows": 0, "errors": []} and not SENT, out


def test_dropped_card_and_unfollowed_show_are_left_alone():
    setup({1: {1: card("a"), 2: card("b")}})
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}]
    tc.import_cards("plex-1", "2", 1399, None, "9")
    mf.drop("group-tv-2", "tv", "tmdb:1399", tc.TITLE_CARD)   # Stop following title cards
    EPS["plex-1"].append({"key": "p12", "season": 1, "episode": 2})
    SENT.clear()
    assert tc.send_new_episodes()["sent"] == 0 and not SENT
    assert not tc.has_followed_cards()


def test_card_changed_by_hand_is_not_resent():
    setup({1: {1: card("a"), 2: card("b")}})
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}, {"key": "p12", "season": 1, "episode": 2}]
    tc.import_cards("plex-1", "2", 1399, None, "9")
    mf.drop("group-tv-2", "tv", "tmdb:1399", tc.TITLE_CARD, 1002)   # E02 changed by hand
    SENT.clear()
    assert tc.send_new_episodes()["shows"] == 0 and not SENT


def test_webhook_finds_show_and_merges_calls():
    setup({1: {1: card("a"), 2: card("b")}})
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}]
    tc.import_cards("plex-1", "2", 1399, None, "9")
    assert tc.tmdb_ids_for_show(tvdb_id=121361) == {1399}
    assert tc.tmdb_ids_for_show(tvdb_id=5, rating_key="tv-p", server_id="plex-1") == {1399}
    EPS["plex-1"].append({"key": "p12", "season": 1, "episode": 2})
    SENT.clear()
    runs = []
    real = tc.send_new_episodes
    tc.send_new_episodes = lambda ids=None, ask_mediux=False: runs.append((ids, ask_mediux)) or real(ids, ask_mediux)
    try:
        tc.queue_new_episodes({1399}, delay=0.2)
        tc.queue_new_episodes({1399}, delay=0.2)      # merged with the first
        time.sleep(0.6)
    finally:
        tc.send_new_episodes = real
    assert runs == [({1399}, True)], runs
    assert SENT == [("p12", "https://img.mediux.io/b.jpg")], SENT


def test_after_scan_is_quiet_without_follows():
    setup({1: {1: card("a")}})
    called = []
    real = tc.queue_new_episodes
    tc.queue_new_episodes = lambda *a, **k: called.append(a)
    try:
        tc.after_scan()
        tc.on_new_show_episodes(tvdb_id=121361)
    finally:
        tc.queue_new_episodes = real
    assert called == []


if __name__ == "__main__":
    _harness.run([test_new_episode_card_is_sent_once, test_dropped_card_and_unfollowed_show_are_left_alone,
                  test_card_changed_by_hand_is_not_resent, test_webhook_finds_show_and_merges_calls,
                  test_after_scan_is_quiet_without_follows])
