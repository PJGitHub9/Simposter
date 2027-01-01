"""v2.3.0-beta.22: the page shows what was just sent, a server that's off keeps
its titles and isn't drawn for, and a poster sent to Plex by hand reaches a
server that gets the title later."""
import os
import time

import _harness
from _harness import db
from PIL import Image
import io

from backend import auto_generate, hand_sent, overlay_refresh as orf
from backend.api import asset_cache, media_server as ms, media_server_send as mss, title_facts as tf, tv_shows, webhook_sync as ws
from backend.config import save_render_cache_by_tmdb
import backend.media_server as servers
from backend.media_server import ListingFailed
from backend.media_server.jellyfin_client import JellyfinClient


def pic(color):
    b = io.BytesIO(); Image.new("RGB", (200, 300), color).save(b, "JPEG"); return b.getvalue()


class Fake:
    server_id = "silo-x"
    def __init__(self, on=True): self.on, self.sent, self.asked = on, [], 0
    def test_connection(self): self.asked += 1; return self.on
    def find_item_by_external_id(self, *a, **k): return "m1"


SENT = []
def setup(client):
    SENT.clear()
    servers.get_client = lambda sid: client
    mss._upload_poster_and_verify = lambda c, sid, rk, payload, ct, **k: SENT.append((sid, rk, payload))
    orf.render_for_server = lambda *a, **k: None
    with db.get_db() as c:
        c.execute("DELETE FROM poster_history"); c.execute("DELETE FROM movie_cache"); c.commit()


def _history(key, source, ago, server="silo-x"):
    db.record_poster_history(rating_key=key, library_id="1", title="T", year=2026, template_id="uniformlogo", preset_id="pj",
                             action="sent_to_media_server", source=source, server_id=server)
    with db.get_db() as c:
        c.execute("UPDATE poster_history SET created_at = datetime('now', ?) WHERE rating_key = ?", (f"-{ago} seconds", key)); c.commit()


def _saved(tmdb, source, ago, color="red", preset="pj"):
    save_render_cache_by_tmdb("movie", tmdb, pic(color), None, info={"template_id": "uniformlogo", "preset_id": preset, "source": source})
    from backend.config import _render_cache_path_by_tmdb
    p = _render_cache_path_by_tmdb("movie", tmdb); os.utime(p, (time.time() - ago,) * 2)


def test_hand_sent_poster_reaches_the_later_server_once():
    setup(Fake())
    _history("m1", "webhook", 120); _saved(77, "manual", 30)
    item = {"rating_key": "m1", "tmdb_id": 77, "title": "T", "year": 2026}
    assert hand_sent.deliver("silo-x", "1", "movie", item) is True
    assert [s[:2] for s in SENT] == [("silo-x", "m1")]
    assert db.get_last_poster_send("silo-x", "m1")["source"] == "manual"
    assert hand_sent.deliver("silo-x", "1", "movie", item) is False, "only once"


def test_other_posters_are_not_resent():
    setup(Fake())
    item = {"rating_key": "m1", "tmdb_id": 78, "title": "T"}
    _history("m1", "webhook", 30); _saved(78, "manual", 120)
    assert not hand_sent.deliver("silo-x", "1", "movie", item), "the copy's poster is newer"
    _saved(78, "webhook", 5)
    assert not hand_sent.deliver("silo-x", "1", "movie", item), "not sent by hand"
    _saved(79, "manual", 3 * 86400)
    old = {"rating_key": "m9", "tmdb_id": 79, "title": "T"}
    assert not hand_sent.deliver("silo-x", "1", "movie", old), "an old one doesn't go to a new copy"
    _saved(79, "manual", 60)
    assert not hand_sent.deliver("silo-x", "1", "movie", {**old, "reimported": True})
    assert hand_sent.deliver("silo-x", "1", "movie", old)


def test_waiting_webhook_poster_gives_way_to_the_one_sent_by_hand():
    c = Fake(); setup(c); up = []
    c.upload_image = lambda item, kind, data, ct: up.append(data)
    _saved(80, "manual", 10, "blue", "mine")
    entry = {"server_id": "silo-x", "media_type": "movie", "tmdb_id": 80, "title": "T", "year": 2026, "plex_library_id": "1",
             "member_library_id": "1", "template_id": "uniformlogo", "preset_id": "pj", "history_action": "sent_to_media_server",
             "queued_at": time.time() - 60, "posters": {None: (pic("red"), None)}}
    ws._deliver_pending_posters(c, entry, "m2")
    last = db.get_last_poster_send("silo-x", "m2")
    assert up and up[0] != pic("red") and (last["source"], last["preset_id"]) == ("manual", "mine"), last


def test_history_names_the_design_that_was_used():
    _saved(81, "webhook", 1, preset="stock-poster")
    assert hand_sent.made_with("movie", 81, None, "uniformlogo", "pj") == ("uniformlogo", "stock-poster")
    assert hand_sent.made_with("movie", 999, None, "uniformlogo", "pj") == ("uniformlogo", "pj")


def test_a_sent_season_picture_replaces_the_shown_one():
    asset_cache._save_poster_cache("s4", pic("red"), "image/jpeg")
    os.utime(asset_cache._poster_cache_path("s4"), (1000, 1000))
    with db.get_db() as c:
        c.execute("INSERT OR REPLACE INTO tv_cache (rating_key, server_id, library_id, title) VALUES ('show1','silo-x','2','S')"); c.commit()
    from backend import cache
    cache.update_tv_seasons("show1", [{"key": "s4", "index": 4, "title": "Season 4"}])
    assert tv_shows.api_tv_show_seasons("show1")["seasons"][0]["v"] == 1000
    mss._cache_poster_after_upload("s4", pic("blue"), "image/jpeg", is_tv=True)
    assert asset_cache._poster_cache_path("s4") is None, "the old picture isn't shown again"
    asset_cache._save_poster_cache("s4", pic("blue"), "image/jpeg")
    assert tv_shows.api_tv_show_seasons("show1")["seasons"][0]["v"] > 1000


def test_a_server_that_is_off_keeps_its_titles():
    c = JellyfinClient.__new__(JellyfinClient)
    c.server_id, c.url, c.token, c.is_emby = "jf", "http://127.0.0.1:9", "x", False
    c._headers = lambda *a, **k: {}
    for call in (lambda: c.list_items("lib", "movie"), lambda: c.list_collections("lib")):
        try: call(); raise AssertionError("an unreachable server isn't an empty one")
        except ListingFailed: pass
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO movie_cache (rating_key, server_id, library_id, title) VALUES ('j1','jf','lib','J')"); conn.commit()
    assert db.upsert_media_server_movies("jf", "lib", [])["removed"] == 0
    assert db.get_server_id_for_rating_key("j1") == "jf"


def test_off_server_is_asked_once_and_refresh_leaves_its_pictures():
    c = Fake(on=False); setup(c); known = {}
    assert [orf._server_answers("silo-x", known) for _ in range(3)] == [False] * 3 and c.asked == 1
    asset_cache._save_poster_cache("m5", pic("red"), "image/jpeg")
    out = tf.api_title_refresh(tf.RefreshTitle(copies=[tf.RefreshCopy(server_id="silo-x", rating_key="m5")]))
    assert out["copies"][0]["ok"] is False and asset_cache._poster_cache_path("m5")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
