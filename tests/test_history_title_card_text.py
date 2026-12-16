"""v1.9.66: History shows title card lines (the detail was never read back),
names the episodes for new episodes and re-sent cards, and a Sonarr import
while a 15-minute retry waits runs in about 2 minutes, not at the retry."""
import time
import _harness
from backend import database as db, title_cards as tc


def test_history_returns_detail():
    db.record_poster_history("e1", "2", "Dig (2026)", 2026, None, None, "title_cards_sent",
                             source="mediux_follow", server_id="plex-1", piece="title_card",
                             detail="S01E09 title card sent again (Sonarr replaced the file)")
    rows = db.get_poster_history()
    assert rows[0]["detail"] == "S01E09 title card sent again (Sonarr replaced the file)", rows[0]


def test_text_names_episodes():
    k = {"new": 0, "updated": 1, "replaced": 0}
    assert tc.history_text("tallinex", k, [], [(1, 9)], "again") == \
        "S01E09 title card sent again (Sonarr replaced the file)"
    assert tc.history_text("tallinex", {"new": 2, "updated": 0, "replaced": 0}, [], [(1, 10), (1, 9)], "again") == \
        "S01E09, S01E10 title cards sent again (Sonarr replaced the files)"
    assert tc.history_text("tallinex", {"new": 1, "updated": 0, "replaced": 0}, [], [(1, 6)], "new_episode") == \
        "S01E06 title card from tallinex (new episode)"


def test_text_many_and_import():
    many = [(1, e) for e in range(1, 7)]
    assert tc.history_text("tallinex", {"new": 6, "updated": 0, "replaced": 0}, [], many, "new_episode") == \
        "6 title cards from tallinex (new episodes)"
    assert tc.history_text("tallinex", {"new": 6, "updated": 0, "replaced": 4}, ["willtong93"], many) == \
        "10 title cards from tallinex (6 new, 4 replaced willtong93's)"


def test_sooner_run_replaces_waiting_retry():
    for t in list(tc._timers.values()):
        t.cancel()
    tc._timers.clear()
    runs = []
    real = tc.send_new_episodes
    tc.send_new_episodes = lambda ids=None, ask_mediux=False: runs.append(ids) or {"sent": 0, "missing": 0, "shows": 0, "errors": []}
    try:
        tc.queue_new_episodes({290826}, delay=900, retry=False)    # the 15-minute retry
        tc.queue_new_episodes({290826}, delay=0.2, retry=True)     # a Sonarr import
        time.sleep(0.6)
        assert runs == [{290826}], runs
        assert "290826" not in tc._timers
        # A later call doesn't push a sooner run back
        tc.queue_new_episodes({290826}, delay=0.2)
        tc.queue_new_episodes({290826}, delay=900)
        time.sleep(0.6)
        assert runs == [{290826}, {290826}], runs
    finally:
        tc.send_new_episodes = real
        for t in list(tc._timers.values()):
            t.cancel()
        tc._timers.clear()


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
