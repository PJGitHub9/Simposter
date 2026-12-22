"""v1.9.14: pick the poster preset whose overlays a MediUX import draws.
Kometa Creator presets (collection art) are left out of the list; a preset
without overlays can't be picked; a follow update keeps the picked preset
(the one last drawn on the title)."""
import _harness
from backend import database as db, overlay_only, custom_posters, poster_mode
from backend import mediux_follow as mf
from backend.api import mediux_follow as api

CALLS = []
overlay_only.apply_for_title = lambda *a, **k: CALLS.append(a) or {"results": [{"status": "ok"}]}
custom_posters.download = lambda url: b"img"
custom_posters.store = lambda *a, **k: None
poster_mode.set_manual = lambda *a, **k: None
AUTO = {}
overlay_only._group_auto_generate = lambda sid, lib, mt: AUTO.get((sid, lib, mt))
STATE = {}
db.get_overlay_state = lambda sid, rk, season=None: STATE.get((sid, rk, season))
db.get_last_plex_send_preset = lambda mt, tmdb: None


def _setup(name):
    _harness.fresh_db(name); db.init_database()
    db.save_preset("uniformlogo", "simposter-main", "simposter-main", {"overlay_config_ids": ["ratings"]})
    db.save_preset("uniformlogo", "stock-poster", "stock-poster", {})
    db.save_preset("kometa", "plex-requests", "Plex-Requests", {"overlay_config_ids": ["x"]})
    CALLS.clear(); AUTO.clear(); STATE.clear()


def _import(**kw):
    sent, errors = [], []
    copies = [{"server_id": "plex-1", "rating_key": "55", "library_id": "1"}]
    mf._import_posters("g1", "movie", 603, None, "tmdb:603", copies, {-1: {"url": "u", "image_id": "i"}},
                       "set1", "creator", True, "The Matrix", 1999, sent, errors, **kw)
    return sent, errors


def test_list_leaves_out_kometa_and_flags_overlays():
    _setup("opp1")
    got = {p["preset_id"]: p["has_overlays"] for p in api.poster_presets()}
    assert got == {"simposter-main": True, "stock-poster": False}
    assert api.poster_presets()[0]["preset_id"] == "simposter-main"


def test_choice_validation():
    _setup("opp2")
    assert api._overlay_choice(None, None) is None
    assert api._overlay_choice("uniformlogo", "simposter-main") == {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    for tid, pid in (("kometa", "plex-requests"), ("uniformlogo", "stock-poster"), ("uniformlogo", "nope")):
        try:
            api._overlay_choice(tid, pid)
        except Exception as e:
            assert getattr(e, "status_code", None) == 400, (tid, pid)
        else:
            raise AssertionError((tid, pid))


def test_import_draws_picked_preset_else_auto_generate():
    _setup("opp3")
    AUTO[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "auto"}
    _import(overlay_preset={"template_id": "uniformlogo", "preset_id": "simposter-main"})
    assert CALLS[-1][4:6] == ("uniformlogo", "simposter-main")
    _import()
    assert CALLS[-1][4:6] == ("uniformlogo", "auto")


def test_follow_update_keeps_last_drawn_preset():
    _setup("opp4")
    AUTO[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "auto"}
    STATE[("plex-1", "55", None)] = {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    _import(set_mode=False)
    assert CALLS[-1][4:6] == ("uniformlogo", "simposter-main")
    STATE.clear()
    _import(set_mode=False)
    assert CALLS[-1][4:6] == ("uniformlogo", "auto")


if __name__ == "__main__":
    _harness.run([test_list_leaves_out_kometa_and_flags_overlays, test_choice_validation,
                  test_import_draws_picked_preset_else_auto_generate, test_follow_update_keeps_last_drawn_preset])
