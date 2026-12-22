"""Task 4: manual sends stop following (record_poster_history -> on_history)."""
import _harness
from backend import database as db, poster_mode
from backend import mediux_follow as mf

G = "grp-1"


def setup():
    poster_mode.group_id_for = lambda s, l, m: G
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('100','plex-1','1','The Matrix',1999,603)")
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('200','plex-1','2','Show',2020,1399,121361)")
        c.execute("INSERT INTO season_media_info (rating_key, server_id, show_rating_key) VALUES ('201','plex-1','200')")
        c.commit()
    for piece in ("poster", "logo"):
        mf.follow(G, "movie", "tmdb:603", piece, -1, "9", "bob", "i", False, "The Matrix")
    for s in (-1, 1, 2):
        mf.follow(G, "tv", "tmdb:1399", "poster", s, "7", "bob", "i", False, "Show")


def status(mt, key):
    return {(r["piece"], r["season_index"]): r["status"] for r in mf.list_for_item(G, mt, key)}


def hist(rk, source, action="sent_to_plex", title="The Matrix", lib="1", st="success"):
    db.record_poster_history(rating_key=rk, library_id=lib, title=title, year=None, template_id=None,
                             preset_id=None, action=action, source=source, status=st)


def test_manual_send_drops_poster_only():
    setup()
    hist("100", "manual")
    assert status("movie", "tmdb:603") == {("poster", -1): "dropped", ("logo", -1): "following"}


def test_batch_and_poster_import_drop():
    setup()
    hist("100", "batch")
    assert status("movie", "tmdb:603")[("poster", -1)] == "dropped"
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", False, "x")
    hist("100", "poster_import")
    assert status("movie", "tmdb:603")[("poster", -1)] == "dropped"


def test_overlay_refresh_keeps_following():
    setup()
    hist("100", "overlay_refresh", action="overlay_refresh")
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_webhook_keeps_following():
    setup()
    for src in ("webhook", "auto_generate", "mediux_follow", "scheduled", "rendered"):
        hist("100", src)
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_unknown_source_keeps_following():
    setup()
    hist("100", "something_new")
    hist("100", "something_new")
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_failed_or_local_save_keeps_following():
    setup()
    hist("100", "manual", st="failed")
    hist("100", "manual", action="saved_local")
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_manual_season_send_drops_that_season():
    setup()
    hist("201", "manual", title="Show - Season 1", lib="2")
    assert status("tv", "tmdb:1399") == {("poster", -1): "following", ("poster", 1): "dropped",
                                           ("poster", 2): "following"}


def test_manual_show_send_drops_show_poster_only():
    setup()
    hist("200", "manual", title="Show", lib="2")
    assert status("tv", "tmdb:1399") == {("poster", -1): "dropped", ("poster", 1): "following",
                                           ("poster", 2): "following"}


def test_unknown_item_never_raises():
    setup()
    hist("999", "manual")
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_piece_argument_drops_that_piece():
    setup()
    db.record_poster_history(rating_key="100", library_id="1", title="The Matrix", year=None, template_id=None,
                             preset_id=None, action="sent_to_plex", source="manual", piece="logo")
    assert status("movie", "tmdb:603") == {("poster", -1): "following", ("logo", -1): "dropped"}


def test_manual_logo_send_drops_logo():
    setup()
    mf.on_manual_send("100", "plex-1", "logo", library_id="1")
    assert status("movie", "tmdb:603") == {("poster", -1): "following", ("logo", -1): "dropped"}


def test_batch_logo_keeps_when_automatic():
    setup()
    mf.on_manual_send("100", "plex-1", "logo", library_id="1", source="auto_generate")
    assert set(status("movie", "tmdb:603").values()) == {"following"}


def test_explicit_season_index_on_show_key():
    setup()
    mf.follow(G, "tv", "tmdb:1399", "logo", 2, "7", "bob", "i", False, "Show")
    mf.follow(G, "tv", "tmdb:1399", "logo", -1, "7", "bob", "i", False, "Show")
    mf.on_manual_send("200", "plex-1", "logo", season_index=2)
    st = status("tv", "tmdb:1399")
    assert st[("logo", 2)] == "dropped" and st[("logo", -1)] == "following" and st[("poster", 2)] == "following"


if __name__ == "__main__":
    _harness.run([test_manual_send_drops_poster_only, test_batch_and_poster_import_drop,
                  test_overlay_refresh_keeps_following, test_webhook_keeps_following,
                  test_unknown_source_keeps_following, test_failed_or_local_save_keeps_following,
                  test_manual_season_send_drops_that_season, test_manual_show_send_drops_show_poster_only,
                  test_unknown_item_never_raises, test_piece_argument_drops_that_piece,
                  test_manual_logo_send_drops_logo, test_batch_logo_keeps_when_automatic,
                  test_explicit_season_index_on_show_key])
