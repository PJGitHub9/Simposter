"""v1.9.42: an imported (followed) MediUX set shows as that set everywhere,
and an import sends to the servers side by side."""
import threading
import time
import _harness
from backend import database as db, poster_mode, poster_plan, mediux_first
from backend import mediux_follow as mf

G = "group-movie-1"
ITEM = [{"tmdb_id": 603}]


def setup():
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('100','plex-1','1','The Matrix',1999,603)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    mediux_first.queue = lambda *a, **k: None
    mediux_first.nudge = lambda *a, **k: None
    mf.schedule_check = lambda: True
    mf.ensure_tables()


def plan():
    return poster_plan.plan_for("plex-1", "100", "1", False, with_presets=False)


def test_import_modes_show_the_set():
    # An import stores Overlay only (with overlays) or Leave alone (without).
    for mode, overlays in (("overlay_only", True), ("leave_alone", False)):
        setup()
        poster_mode.set_manual(G, "movie", ITEM, mode)
        mf.follow(G, "movie", "tmdb:603", "poster", -1, "48475", "willtong93", "i", overlays, "The Matrix")
        p = plan()
        assert p["poster"] == "mediux" and p["origin"] == "following", p
        assert p["mediux"] == {"pick": "set", "set_id": "48475", "creator": "willtong93"}
        assert p["overlays"] is overlays
        # Behaviour is unchanged: the automatic paths still do what the stored mode says.
        assert p["automatic"] == mode == poster_mode.gate("plex-1", "100", "1", False)
        # Stop following: the poster stays put, shown as the server's own.
        mf.drop(G, "movie", "tmdb:603", "poster", -1, reason="Stopped by you")
        p = plan()
        assert p["poster"] == "server" and p["overlays"] is overlays and p["origin"] == "manual", p
        with db.get_db() as c:
            c.execute("DELETE FROM mediux_follows"); c.execute("DELETE FROM poster_modes"); c.commit()


def test_hand_send_pauses_an_imported_set():
    setup()
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "48475", "willtong93", "i", True, "The Matrix")
    mf.drop(G, "movie", "tmdb:603", "poster", -1, reason="Changed by hand")
    p = plan()
    assert p["poster"] == "server" and p["paused"] and p["paused"]["kind"] == "set", p


def test_grid_marks_followed_posters():
    setup()
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "48475", "willtong93", "i", True, "The Matrix")
    items = [{"tmdb_id": 603}, {"tmdb_id": 604}]
    poster_mode.annotate(items, "plex-1", "1", "movie")
    assert items[0]["poster_mode"] == "overlay_only"
    assert items[0]["poster_following"] == {"creator": "willtong93", "overlays": True}
    assert items[1]["poster_following"] is None
    # MediUX first keeps its own label even with a follow.
    poster_mode.set_manual(G, "movie", ITEM, "mediux")
    items = [{"tmdb_id": 603}]
    poster_mode.annotate(items, "plex-1", "1", "movie")
    assert items[0]["poster_following"] is None


def test_each_copy_runs_servers_side_by_side():
    copies = [{"server_id": "plex-1", "n": 1}, {"server_id": "jelly", "n": 2},
              {"server_id": "silo", "n": 3}, {"server_id": "plex-1", "n": 4}]
    live, peak, order = [0], [0], []
    lock = threading.Lock()

    def fn(c):
        with lock:
            live[0] += 1; peak[0] = max(peak[0], live[0])
        time.sleep(0.2)
        with lock:
            live[0] -= 1; order.append(c["n"])
        return c["n"]
    t = time.time()
    res = mf._each_copy(copies, fn)
    assert sorted(res) == [1, 2, 3, 4]
    assert peak[0] == 3 and time.time() - t < 0.6      # three servers at once
    assert order.index(1) < order.index(4)              # same server stays in order
    # One server: plain loop.
    assert mf._each_copy([{"server_id": "a"}, {"server_id": "a"}], lambda c: 1) == [1, 1]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
