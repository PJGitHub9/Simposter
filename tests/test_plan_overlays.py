"""v1.9.44: the Poster plan card's overlay preset picker."""
import threading
import _harness
from backend import database as db, poster_mode, poster_plan, mediux_first, overlay_only
from backend import mediux_follow as mf

G = "group-movie-1"
ITEM = [{"tmdb_id": 603}]
CALLS = []


def setup():
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('100','plex-1','1','The Matrix',1999,603)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    mediux_first.queue = lambda *a, **k: None
    mediux_first.nudge = lambda *a, **k: None
    mf.schedule_check = lambda: True
    CALLS.clear()
    overlay_only.apply_for_title = lambda *a, **k: CALLS.append(("apply", a, k)) or {"results": [{"status": "ok"}]}
    mediux_first.choose_overlay_preset = lambda *a, **k: CALLS.append(("mediux", a, k)) or True
    # Run the background thread inline.
    threading.Thread = lambda target=None, daemon=None: type("T", (), {"start": lambda self: target()})()


def choose():
    return poster_plan.choose_overlays("plex-1", "100", "1", False, "uniformlogo", "stock-poster")


def test_design_has_nothing_to_pick():
    setup()
    assert choose()["status"] == "error" and not CALLS


def test_server_poster_with_overlays_redraws():
    setup()
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    assert choose()["status"] == "queued"
    kind, a, k = CALLS[0]
    assert kind == "apply" and a[4:7] == ("uniformlogo", "stock-poster", "overlay_refresh"), a
    # Without overlays there's nothing to pick.
    poster_mode.set_manual(G, "movie", ITEM, "leave_alone")
    CALLS.clear()
    assert choose()["status"] == "error" and not CALLS


def test_followed_set_keeps_following():
    setup()
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", True, "The Matrix")
    assert choose()["status"] == "queued"
    assert CALLS[0][1][6] == mf.SOURCE              # not a hand change: the follow stays
    assert mf.is_followed(G, "movie", "tmdb:603", "poster")


def test_mediux_overlay_remembers_the_preset():
    setup()
    poster_mode.set_manual(G, "movie", ITEM, "mediux_overlay")
    assert choose()["status"] == "queued"
    kind, a, _k = CALLS[0]
    assert kind == "mediux" and a[3] == 603 and a[5:] == ("uniformlogo", "stock-poster"), a


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
