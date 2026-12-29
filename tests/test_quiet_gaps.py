"""v2.2.0 release 1 (quiet gaps): cases where overlays or a poster were
dropped with no message.

- An unset MediUX "If missing" falls back to the library's design preset
  whether scans make posters or not. Library-wide sweeps (the daily MediUX
  check, the pass after a scan) keep the older rule, so titles skipped before
  wait for their own trigger instead of all being sent at once."""
import _harness
from _harness import db
from backend import art_plan, design_preset


def setup(**group):
    ui = db.get_ui_settings() or {}
    g = {"id": "gm", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "libp", "autoGenerateEnabled": False}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "fbp", "ovp")
    return g


def test_unset_fallback_uses_design_preset():
    g = setup()
    lib = {"template_id": "uniformlogo", "preset_id": "libp"}
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie") == lib
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) is None
    p = art_plan.from_legacy(dict(g, posterModeDefault="mediux"), {})
    assert p["poster"]["waiting"] == "design" and p["poster"]["waitingPresetId"] == "libp", p["poster"]
    # Saved in the plan box as "Keep the server's": never the design preset.
    setup(mediuxFallbackPresetId="none")
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie") is None
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) is None
    # Scans on: both rules give the design preset.
    setup(autoGenerateEnabled=True)
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) == lib


TESTS = [test_unset_fallback_uses_design_preset]

if __name__ == "__main__":
    _harness.run(TESTS)
