"""v1.9.155: collection posters are made by hand. When one changes on the
server, drift detection only reports it (listed, and notified unless the
action is "list"); it is never sent back or redrawn, whatever the action."""
import io
import os
import tempfile

from PIL import Image

import _harness
from backend import database as db, poster_drift

COLL = "coll-42"
MOVIE = "movie-7"


def _img(color):
    buf = io.BytesIO()
    Image.new("RGB", (200, 300), color).save(buf, "JPEG")
    return buf.getvalue()


def _path(color):
    path = os.path.join(tempfile.mkdtemp(), "p.jpg")
    open(path, "wb").write(_img(color))
    return path


def _collection():
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO collection_cache (rating_key, title, library_id) VALUES (?, ?, ?)",
                     (COLL, "Middle-earth Collection", "1"))


def _no_resend():
    sent = []
    real_resend, real_redraw = poster_drift.resend, poster_drift._rerender_and_send
    poster_drift.resend = lambda s, r, a="poster": sent.append(("resend", s, r)) or True
    poster_drift._rerender_and_send = lambda s, r: sent.append(("redraw", s, r)) or True
    return sent, lambda: (setattr(poster_drift, "resend", real_resend),
                          setattr(poster_drift, "_rerender_and_send", real_redraw))


def test_changed_collection_is_reported_not_put_back():
    _collection()
    poster_drift.set_action("resend")
    poster_drift.record_sent("plex-1", COLL, _img("red"))
    sent, restore = _no_resend()
    poster_drift._pending.clear()
    try:
        info = poster_drift.check_after_download("plex-1", COLL, _path("blue"), is_collection=True)
    finally:
        restore()
    assert info and info["drift"], info
    assert "resent" not in info and sent == [], (info, sent)
    with db.get_db() as conn:
        action = conn.execute("SELECT drift_action FROM poster_fingerprints WHERE rating_key = ?", (COLL,)).fetchone()[0]
    assert action == "notify", action
    assert [p["rating_key"] for p in poster_drift._pending] == [COLL]
    assert "Middle-earth Collection" in poster_drift._title(COLL)
    poster_drift._pending.clear()


def test_collection_found_without_the_flag():
    _collection()
    poster_drift.set_action("resend")
    poster_drift.record_sent("plex-1", COLL, _img("red"))
    sent, restore = _no_resend()
    try:
        info = poster_drift.check_after_download("plex-1", COLL, _path("blue"))
    finally:
        restore()
    assert info and info["drift"] and sent == [], (info, sent)


def test_list_action_lists_without_notifying():
    _collection()
    poster_drift.set_action("list")
    poster_drift.record_sent("plex-1", COLL, _img("red"))
    poster_drift._pending.clear()
    info = poster_drift.check_after_download("plex-1", COLL, _path("blue"), is_collection=True)
    assert info and info["drift"]
    assert poster_drift._pending == []


def test_off_checks_nothing():
    _collection()
    poster_drift.set_action("off")
    poster_drift.record_sent("plex-1", COLL, _img("red"))
    assert poster_drift.check_after_download("plex-1", COLL, _path("blue"), is_collection=True) is None


def test_collection_simposter_never_sent_is_left_alone():
    _collection()
    poster_drift.set_action("notify")
    assert poster_drift.check_after_download("plex-1", COLL, _path("blue"), is_collection=True) is None


def test_movie_still_put_back():
    poster_drift.set_action("resend")
    poster_drift.record_sent("plex-1", MOVIE, _img("red"))
    sent, restore = _no_resend()
    try:
        info = poster_drift.check_after_download("plex-1", MOVIE, _path("blue"))
    finally:
        restore()
    assert info.get("resent") is True and sent == [("resend", "plex-1", MOVIE)], (info, sent)


def test_collection_is_never_redrawn():
    _collection()
    real = db.get_overlay_state
    db.get_overlay_state = lambda s, r: {"template_id": "uniformlogo", "background_url": "http://x/bg.jpg",
                                         "options": {}, "is_collection": False}
    try:
        assert poster_drift._rerender_and_send("jellyfin-1", COLL) is False
    finally:
        db.get_overlay_state = real


def test_collection_scan_checks_a_changed_poster():
    from backend.api import asset_cache
    calls = []
    saved = {k: getattr(asset_cache, k) for k in ("_poster_cache_path", "poster_changed_on_server",
                                                   "fetch_and_cache_poster", "record_poster_version", "_poster_cache_url")}
    real_check = poster_drift.check_after_download
    asset_cache._poster_cache_path = lambda k: "/tmp/old.jpg"
    asset_cache.poster_changed_on_server = lambda k, v: True
    asset_cache.fetch_and_cache_poster = lambda k, force_refresh=False, server_id_hint=None: "/tmp/new.jpg"
    asset_cache.record_poster_version = lambda k, v: None
    asset_cache._poster_cache_url = lambda k, p: f"/api/collection/{k}/poster"
    poster_drift.check_after_download = lambda *a, **kw: calls.append((a, kw))
    try:
        url = asset_cache.cache_collection_poster(COLL, "jellyfin-1", "v2")
        assert url and calls == [(("jellyfin-1", COLL, "/tmp/new.jpg"), {"is_collection": True})], calls
        # First download (nothing cached before): nothing to compare.
        calls.clear()
        asset_cache._poster_cache_path = lambda k: None
        asset_cache.cache_collection_poster(COLL, "jellyfin-1", "v2")
        assert calls == []
    finally:
        for k, v in saved.items():
            setattr(asset_cache, k, v)
        poster_drift.check_after_download = real_check


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
