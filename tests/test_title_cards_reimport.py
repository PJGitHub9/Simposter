"""v1.9.65: when Sonarr imports a new file for an episode that already has a
followed title card, the card is sent again (a new file can make the server
drop the custom image). Twice: about 2 minutes after, and once more 15
minutes later."""
import time
import _harness
from backend import database as db, mediux_first, mediux_follow as mf, title_cards as tc
import test_title_cards_new_episodes as ne
from test_title_cards_new_episodes import SENT, EPS, card


def start():
    tc._reimported.clear()
    for t in list(tc._timers.values()):
        t.cancel()
    tc._timers.clear()
    ne.setup({1: {1: card("a"), 2: card("b")}})
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}, {"key": "p12", "season": 1, "episode": 2}]
    tc.import_cards("plex-1", "2", 1399, None, "9")
    SENT.clear()


def test_reimported_episode_card_sent_again_twice():
    start()
    tc.on_new_show_episodes(tvdb_id=121361, episodes={(1, 2)})
    assert tc.send_new_episodes({1399})["sent"] == 1 and SENT == [("p12", "https://img.mediux.io/b.jpg")], SENT
    assert tc._has_reimported({1399})          # the 15-minute pass is still to come
    SENT.clear()
    assert tc.send_new_episodes({1399})["sent"] == 1 and len(SENT) == 1
    assert not tc._has_reimported({1399})
    SENT.clear()
    assert tc.send_new_episodes({1399})["sent"] == 0 and not SENT


def test_without_episodes_nothing_is_resent():
    start()
    tc.on_new_show_episodes(tvdb_id=121361)
    assert tc.send_new_episodes({1399})["sent"] == 0 and not SENT


def test_dropped_card_is_not_resent():
    start()
    mf.drop("group-tv-2", "tv", "tmdb:1399", tc.TITLE_CARD, 1002)   # E02 changed by hand
    tc.on_new_show_episodes(tvdb_id=121361, episodes={(1, 2)})
    assert tc.send_new_episodes({1399})["sent"] == 0 and not SENT


def test_mediux_first_show_card_is_resent():
    start()
    mediux_first.any_titles = lambda: True
    mediux_first.titles = lambda: [("group-tv-2", "tv", "tmdb", "1399")]
    mediux_first._tmdb_for = lambda m, t, i: 1399
    mediux_first.queue = lambda *a, **k: None
    tc.on_new_show_episodes(tvdb_id=121361, episodes={(1, 1)})
    assert tc.send_new_episodes({1399})["sent"] == 1 and SENT == [("p11", "https://img.mediux.io/a.jpg")], SENT


def test_old_marks_expire():
    start()
    tc._mark_reimported({1399}, {(1, 2)})
    tc._reimported[1399][(1, 2)] = (2, time.time() - tc._REIMPORT_MAX_AGE - 5)
    assert tc.send_new_episodes({1399})["sent"] == 0 and not tc._has_reimported({1399})


def test_retry_runs_for_reimported_episode():
    start()
    tc._NEW_EP_RETRY_SECONDS_REAL = tc._NEW_EP_RETRY_SECONDS
    tc._NEW_EP_RETRY_SECONDS = 0.2
    try:
        tc._mark_reimported({1399}, {(1, 2)})
        tc.queue_new_episodes({1399}, delay=0.1, retry=True)
        time.sleep(0.8)
    finally:
        tc._NEW_EP_RETRY_SECONDS = tc._NEW_EP_RETRY_SECONDS_REAL
    assert len(SENT) == 2 and not tc._has_reimported({1399}), SENT


def test_sonarr_webhook_passes_episodes():
    from backend.api import webhooks
    got = []
    real = tc.on_new_show_episodes
    tc.on_new_show_episodes = lambda **k: got.append(k)
    try:
        webhooks._resolve_webhook_target = lambda *a: ("plex", None, None, [])
        webhooks.sonarr_webhook("uniformlogo", "pj", None, payload={
            "eventType": "Download", "series": {"title": "Show", "tvdbId": 121361, "tmdbId": 1399},
            "episodes": [{"seasonNumber": 1, "episodeNumber": 9}, {"seasonNumber": None}]},
            test=False, library_id=None, server_id=None, group_id=None, group=None)
    except Exception:
        pass
    finally:
        tc.on_new_show_episodes = real
    assert got and got[-1]["episodes"] == {(1, 9)}, got


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
