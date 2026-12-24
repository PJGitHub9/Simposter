"""v1.9.13: which preset an Overlay only title's overlays come from, named in the UI.
Order (overlay_only.resolve_preset, also used by on_external_poster): the preset
last drawn on the title, else the one it was last sent with, else the library's
auto-generate preset."""
import _harness
from backend import database as db, overlay_only
from backend.api import overlay_only as api

AUTO = {}
LAST = {}
STATE = {}
overlay_only._group_auto_generate = lambda sid, lib, mt: AUTO.get((sid, lib, mt))
db.get_last_plex_send_preset = lambda mt, tmdb: LAST.get((mt, tmdb))
db.get_overlay_state = lambda sid, rk, season=None: STATE.get((sid, rk, season))


def _reset():
    AUTO.clear(); LAST.clear(); STATE.clear()


def test_order_last_drawn_then_last_sent_then_auto():
    _harness.fresh_db("oop1"); db.init_database(); _reset()
    AUTO[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "auto"}
    assert overlay_only.resolve_preset({}, "movie", 603, "plex-1", "1")["source"] == "auto_generate"
    LAST[("movie", 603)] = {"template_id": "uniformlogo", "preset_id": "sent"}
    got = overlay_only.resolve_preset({}, "movie", 603, "plex-1", "1")
    assert (got["preset_id"], got["source"]) == ("sent", "last_sent")
    got = overlay_only.resolve_preset({"template_id": "uniformlogo", "preset_id": "drawn"}, "movie", 603, "plex-1", "1")
    assert (got["preset_id"], got["source"]) == ("drawn", "last_drawn")


def test_none_known():
    _reset()
    assert overlay_only.resolve_preset({}, "tv", 1, "plex-1", "2") is None
    assert api.api_overlay_only_preset(server_id="plex-1", rating_key="9", library_id="2", media_type="tv", tmdb_id=1) == {"preset": None}


def test_endpoint_names_the_preset_from_stored_state():
    _harness.fresh_db("oop2"); db.init_database(); _reset()
    db.save_preset("uniformlogo", "plex-requests", "Plex-Requests", {})
    STATE[("plex-1", "55", None)] = {"template_id": "uniformlogo", "preset_id": "plex-requests", "tmdb_id": 603, "library_id": "1"}
    assert api.api_overlay_only_preset(server_id="plex-1", rating_key="55", library_id="1", media_type="movie") == {"preset": {
        "template_id": "uniformlogo", "preset_id": "plex-requests", "preset_name": "Plex-Requests", "source": "last_drawn"}}


def test_endpoint_rejects_bad_media_type():
    try:
        api.api_overlay_only_preset(media_type="music")
    except Exception as e:
        assert getattr(e, "status_code", None) == 400
    else:
        raise AssertionError("expected 400")


if __name__ == "__main__":
    _harness.run([test_order_last_drawn_then_last_sent_then_auto, test_none_known,
                  test_endpoint_names_the_preset_from_stored_state, test_endpoint_rejects_bad_media_type])
