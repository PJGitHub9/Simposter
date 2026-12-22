"""Task 5: followed posters skip automatic template renders."""
import _harness
from backend import database as db, poster_mode
from backend import mediux_follow as mf

G = "group-movie-1"


def setup():
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('100','plex-1','1','The Matrix',1999,603)")
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('200','plex-1','2','Show',2020,1399,121361)")
        c.execute("INSERT INTO season_media_info (rating_key, server_id, show_rating_key) VALUES ('201','plex-1','200')")
        c.commit()


def gate(rk="100", lib="1", is_tv=False, **kw):
    return poster_mode.gate("plex-1", rk, lib, is_tv, **kw)


def test_gate_full_without_follow():
    setup()
    assert gate() == "full"


def test_gate_blocks_followed_title():
    setup()
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", False, "The Matrix")
    assert gate() == "leave_alone"


def test_gate_keeps_overlays_for_followed_with_overlays():
    setup()
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", True, "The Matrix")
    assert gate() == "overlay_only"


def test_gate_allows_follow_job():
    setup()
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", False, "The Matrix")
    assert gate(allow_followed=True) == "full"


def test_gate_unchanged_when_dropped():
    setup()
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", False, "The Matrix")
    mf.drop(G, "movie", "tmdb:603", "poster")
    assert gate() == "full"


def test_logo_follow_does_not_block_poster():
    setup()
    mf.follow(G, "movie", "tmdb:603", "logo", -1, "9", "bob", "i", False, "The Matrix")
    assert gate() == "full"


def test_season_of_followed_show_blocked():
    setup()
    mf.follow("group-tv-2", "tv", "tmdb:1399", "poster", -1, "7", "bob", "i", False, "Show")
    assert gate("201", "2", True) == "leave_alone"
    assert gate("200", "2", True) == "leave_alone"


def test_leave_alone_mode_wins():
    setup()
    poster_mode.set_manual(G, "movie", [{"tmdb_id": 603}], "leave_alone")
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", True, "The Matrix")
    assert gate() == "leave_alone"


if __name__ == "__main__":
    _harness.run([test_gate_full_without_follow, test_gate_blocks_followed_title,
                  test_gate_keeps_overlays_for_followed_with_overlays, test_gate_allows_follow_job,
                  test_gate_unchanged_when_dropped, test_logo_follow_does_not_block_poster,
                  test_season_of_followed_show_blocked, test_leave_alone_mode_wins])
