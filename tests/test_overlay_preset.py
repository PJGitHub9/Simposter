"""v1.9.09: which template/preset "import with overlays" draws, shown in the UI."""
import _harness
from backend import database as db, overlay_only
from backend.api import mediux_follow as api

CFG = {}
overlay_only._group_auto_generate = lambda sid, lib, mt: CFG.get((sid, lib, mt))


def test_named_preset():
    _harness.fresh_db("op1"); db.init_database()
    db.save_preset("uniformlogo", "plex-requests", "Plex-Requests", {})
    CFG.clear(); CFG[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "plex-requests"}
    assert api.api_overlay_preset(server_id="plex-1", library_id="1", media_type="movie") == {"preset": {
        "template_id": "uniformlogo", "preset_id": "plex-requests", "preset_name": "Plex-Requests"}}


def test_compound_id_and_unknown_preset_fall_back_to_id():
    _harness.fresh_db("op2"); db.init_database()
    db.save_preset("uniformlogo", "main", "Main look", {})
    CFG.clear(); CFG[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "uniformlogo:main"}
    assert api.overlay_preset_for("plex-1", "1", "movie")["preset_name"] == "Main look"
    CFG[("plex-1", "1", "movie")] = {"template_id": "uniformlogo", "preset_id": "gone"}
    assert api.overlay_preset_for("plex-1", "1", "movie")["preset_name"] == "gone"


def test_no_auto_generate_preset_is_none():
    CFG.clear()
    assert api.api_overlay_preset(server_id="plex-1", library_id="1", media_type="tv") == {"preset": None}


def test_title_carries_it_and_survives_lookup_failure():
    _harness.fresh_db("op3"); db.init_database()
    CFG.clear()
    out = api.api_title(server_id="plex-1", library_id="1", media_type="movie", tmdb_id=603)
    assert out["overlay_preset"] is None
    orig = api.overlay_preset_for
    api.overlay_preset_for = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        assert api.api_title(server_id="plex-1", library_id="1", media_type="movie", tmdb_id=603)["overlay_preset"] is None
    finally:
        api.overlay_preset_for = orig


if __name__ == "__main__":
    _harness.run([test_named_preset, test_compound_id_and_unknown_preset_fall_back_to_id,
                  test_no_auto_generate_preset_is_none, test_title_carries_it_and_survives_lookup_failure])
