"""v1.9.18: a media info cache row with only the edition (what the library scan
stores) isn't a hit: Plex is asked for the rest, so overlays drawn after a
MediUX import or boxset apply get 4K/codec/audio badges. A full row is a hit."""
import _harness
from backend import config, database as db

LIVE = {"n": 0, "info": {"video_resolution": "4k", "video_codec": "hevc", "audio_codec": "eac3", "audio_channels": "6"}}


def _fetch(rk):
    LIVE["n"] += 1
    return dict(LIVE["info"])


config._fetch_plex_media_info = _fetch


def _row(rk, **media):
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) VALUES (?,?,?,?,?,?)",
                  (rk, "plex-1", "1", "LOTR", 2001, 120))
        for k, v in media.items():
            c.execute(f"UPDATE movie_cache SET {k}=? WHERE rating_key=?", (v, rk))
        c.commit()


def test_edition_only_row_fetches_the_rest():
    LIVE["n"] = 0
    _row("65928", edition="Extended")
    got = config.get_plex_media_info("65928")
    assert LIVE["n"] == 1 and got["video_resolution"] == "4k" and got["edition"] == "Extended", got


def test_full_row_is_a_hit():
    LIVE["n"] = 0
    _row("65927", edition="Extended", video_resolution="4k", audio_codec="eac3")
    got = config.get_plex_media_info("65927")
    assert LIVE["n"] == 0 and got["video_resolution"] == "4k", got


def test_live_fetch_fails_keeps_the_edition():
    LIVE["n"] = 0
    saved = LIVE["info"]; LIVE["info"] = {}
    try:
        _row("65929", edition="Extended")
        assert config.get_plex_media_info("65929") == {"edition": "Extended"}
    finally:
        LIVE["info"] = saved


if __name__ == "__main__":
    _harness.run([test_edition_only_row_fetches_the_rest, test_full_row_is_a_hit, test_live_fetch_fails_keeps_the_edition])
