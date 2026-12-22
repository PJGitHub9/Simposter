"""v1.9.165: a new title whose poster a followed boxset sends still gets its
library's own backdrop and thumb art, unless the boxset has that piece."""
from unittest import mock

import _harness
from backend import database as db, auto_extras, batch_art, poster_mode
from backend import mediux_boxset as mb
from backend.api import webhook_helpers

SENT = []


def setup(pieces="poster", mode="full", **group):
    SENT.clear()
    g = {"id": "grp-1", "name": "Movies", "mediaType": "movie", "autoSendBackdrop": True,
         "autoBackdropPresetId": "wide", "members": [{"serverId": "plex-1", "libraryId": "lib-1"}], **group}
    db.get_ui_settings = lambda: {"libraryGroups": [g]}
    mb.ensure_tables()
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('rk','plex-1','lib-1','Reloaded',2003,604)")
        c.execute("INSERT INTO mediux_boxsets (group_id, media_type, boxset_id, title, pieces, follow_new, server_id, library_id) "
                  "VALUES ('grp-1','movie','7','The Matrix Boxset',?,1,'plex-1','lib-1')", (pieces,))
        c.execute("INSERT INTO mediux_boxset_members (group_id, media_type, boxset_id, tmdb_id, seen) VALUES ('grp-1','movie','7',604,0)")
        c.commit()
    mb.queue_apply_new = lambda **k: None
    poster_mode.effective_for_item = lambda *a, **k: (mode, "")
    batch_art.send_extras = lambda rk, req, is_tv, opts: SENT.append(req) or {"backdrop": {"sent": ["plex-1"]}}


def handle(auto_send=True):
    m = poster_mode.gate("plex-1", "rk", "lib-1", False)
    assert webhook_helpers._handle_poster_mode(m, "plex-1", "rk", "lib-1", False, "uniformlogo", "main", auto_send, title="Reloaded")
    return m


def test_webhook_sends_the_library_backdrop_once():
    setup()
    assert handle() == "leave_alone"
    assert len(SENT) == 1 and SENT[0].send_backdrops and SENT[0].backdrop_preset_id == "wide", SENT
    handle()
    assert len(SENT) == 1


def test_scan_sends_it_too():
    setup()
    from backend import auto_generate
    assert auto_generate._poster_mode_gate("rk", "lib-1", False, "uniformlogo", "main", True) == "leave_alone"
    assert len(SENT) == 1


def test_boxset_that_has_the_backdrop_keeps_it():
    setup(pieces="poster,backdrop", autoSendThumbArt=True)
    handle()
    assert len(SENT) == 1 and SENT[0].send_thumb_art and not SENT[0].send_backdrops


def test_nothing_when_sending_is_off_or_the_library_sends_none():
    setup()
    handle(auto_send=False)
    assert SENT == []
    with mock.patch.object(db, "get_ui_settings", return_value={"libraryGroups": []}):
        assert auto_extras.send_for_boxset_title("plex-1", "rk", "lib-1", False, None, None, True) == {}
    assert SENT == []


def test_titles_left_alone_for_another_reason_get_nothing():
    setup(mode="leave_alone")
    assert poster_mode.boxset_pieces("plex-1", "rk", "lib-1", False) is None
    handle()
    assert SENT == []


def test_boxset_name_isnt_doubled():
    n = poster_mode._boxset_name
    assert n("The Matrix Boxset") == "The Matrix Boxset" and n("Marvel") == "the Marvel boxset"
    assert n("Marvel Boxset") == "the Marvel Boxset"


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
