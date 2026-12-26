"""v2.1.1-beta.17: Where used on overlay cards (api_overlay_configs_where_used)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CONFIG_DIR", tempfile.mkdtemp())


def test_preset_places_libraries_and_rules():
    from backend.api.overlay_config import _preset_places
    groups = [{"id": "g1", "name": "Movies", "autoGeneratePresetId": "main",
               "posterModeRules": [{"source": "plex_label", "value": "AURA", "mode": "overlay_only", "overlayPresetId": "aura"},
                                   {"source": "arr_tag", "value": "kids", "mode": "full", "presetId": "main",
                                    "pieces": {"titlecard": {"send": False, "overlayPresetId": "cards"}}}]},
              {"id": "g2", "name": "TV", "titleCardOverlayPresetId": "cards"}]
    out = _preset_places(groups)
    assert ("library", "Movies", "Movies") in out["main"]
    assert ("rule", "tag kids", "Movies") in out["main"]
    assert out["aura"] == {("rule", "label AURA", "Movies")}
    assert ("rule", "tag kids", "Movies") in out["cards"] and ("library", "TV", "TV") in out["cards"]


def test_where_used_endpoint():
    from backend import database as db
    from backend.api import overlay_config as oc
    db.get_all_presets = lambda: {"uniformlogo": {"presets": [{"id": "main", "name": "Main", "options": {"overlay_config_ids": ["o1"]}}]}}
    db.get_ui_settings = lambda: {"libraryGroups": [{"id": "g1", "name": "Movies", "autoGeneratePresetId": "main"}]}
    out = oc.api_overlay_configs_where_used()["overlays"]
    assert out["o1"]["presets"][0]["name"] == "Main"
    assert out["o1"]["libraries"] == [{"name": "Movies", "library": "Movies"}]


if __name__ == "__main__":
    test_preset_places_libraries_and_rules()
    test_where_used_endpoint()
    print("2/2 passed")
