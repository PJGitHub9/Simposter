"""v1.9.90: the Library default's second box follows the plan. MediUX titles
no ranked creator has get the chosen fallback preset (unset: the design
preset, v2.2.0; before, only with auto-generate on; "none": the server poster).
Server poster + overlays uses the library's overlay preset."""
import _harness
from _harness import db
from backend import design_preset, overlay_only, poster_plan
from backend.schemas import LibraryGroup


def setup(**group):
    ui = db.get_ui_settings() or {}
    g = {"id": "gm", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "libp"}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "fbp", "ovp")


def fb():
    return design_preset.mediux_fallback("jellyfin-1", "L1", "movie")


def test_fallback_unset_keeps_older_rule():
    # v2.2.0 release 1: unset means the design preset, scans on or off; the
    # older rule (scans on only) is kept for library-wide sweeps.
    setup(autoGenerateEnabled=False)
    assert fb() == {"template_id": "uniformlogo", "preset_id": "libp"}
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) is None
    setup(autoGenerateEnabled=True)
    assert fb() == {"template_id": "uniformlogo", "preset_id": "libp"}


def test_fallback_chosen_or_none():
    setup(autoGenerateEnabled=False, mediuxFallbackPresetId="fbp")
    assert fb() == {"template_id": "uniformlogo", "preset_id": "fbp"}
    setup(autoGenerateEnabled=True, mediuxFallbackPresetId="none")
    assert fb() is None
    setup(mediuxFallbackPresetId="deleted")
    assert fb() is None


def test_schema_keeps_fields():
    g = LibraryGroup(id="x", name="x", mediaType="movie", members=[], mediuxFallbackPresetId="none").model_dump()
    assert g["mediuxFallbackPresetId"] == "none" and g["mediuxFallbackTemplateId"] is None


def test_server_poster_overlays_use_library_overlay():
    setup(autoGenerateEnabled=True, mediuxOverlayPresetId="ovp")
    db.get_last_plex_send_preset = lambda *a, **k: None
    found = overlay_only.resolve_preset({}, "movie", 1, "jellyfin-1", "L1")
    assert found["preset_id"] == "ovp" and found["source"] == "library"
    # The preset last drawn on the title still wins.
    assert overlay_only.resolve_preset({"preset_id": "x", "template_id": "uniformlogo"}, "movie", 1,
                                       "jellyfin-1", "L1")["source"] == "last_drawn"
    setup(autoGenerateEnabled=True)
    assert overlay_only.resolve_preset({}, "movie", 1, "jellyfin-1", "L1")["source"] == "auto_generate"


def test_plan_card_shows_mediux_fallback():
    setup(autoGenerateEnabled=True, mediuxFallbackPresetId="fbp")
    plan = {"mode": "mediux", "overlays": False}
    poster_plan._presets(plan, "jellyfin-1", "L1", "movie", "gm", None, None, None)
    assert plan["design_preset"]["preset_id"] == "fbp"
    plan = {"mode": "full", "overlays": False}
    poster_plan._presets(plan, "jellyfin-1", "L1", "movie", "gm", None, None, None)
    assert plan["design_preset"]["preset_id"] == "libp"


if __name__ == "__main__":
    _harness.run([test_fallback_unset_keeps_older_rule, test_fallback_chosen_or_none, test_schema_keeps_fields,
                  test_server_poster_overlays_use_library_overlay, test_plan_card_shows_mediux_fallback])
