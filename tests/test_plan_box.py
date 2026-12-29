"""v2.1.21: one poster plan box (From, Overlays, If missing) in the library,
in tag rules and in a title's editor.

- A "Server's poster" tag rule can name its own overlay preset, used before
  the preset last sent and the library's.
- An overlay preset left on such a rule from before (it did nothing then) is
  cleared once, so no title draws differently after the update.
- When two rules want different poster plans, the Why line says which won.
- The three places use the same box."""
import json
from pathlib import Path

import _harness
from _harness import db
from backend import design_preset, overlay_only, piece_plan, poster_mode, poster_plan

ROOT = Path(__file__).resolve().parents[1]


def setup_group(rules=None, **group):
    ui = db.get_ui_settings() or {}
    g = {"id": "gt", "name": "TV", "mediaType": "tv", "members": [{"serverId": "plex-1", "libraryId": "2"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj", "autoGenerateEnabled": False,
         "posterModeRules": rules or []}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: True


def test_rule_overlay_preset_for_server_poster():
    setup_group()
    real = (piece_plan.title_rule, db.get_last_plex_send_preset)
    db.get_last_plex_send_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "old"}
    try:
        piece_plan.title_rule = lambda *a, **k: {"mode": "overlay_only", "overlayTemplateId": "uniformlogo",
                                                 "overlayPresetId": "pj2"}
        got = overlay_only.resolve_preset({}, "tv", 1, "plex-1", "2", rating_key="10")
        assert got and got["preset_id"] == "pj2" and got["source"] == "rule", got
        # The preset last drawn on the poster still wins (a pick in the editor).
        got = overlay_only.resolve_preset({"template_id": "uniformlogo", "preset_id": "mine"}, "tv", 1, "plex-1", "2",
                                          rating_key="10")
        assert got["preset_id"] == "mine", got
        # A rule with no preset of its own: as before.
        piece_plan.title_rule = lambda *a, **k: {"mode": "overlay_only"}
        assert overlay_only.resolve_preset({}, "tv", 1, "plex-1", "2", rating_key="10")["preset_id"] == "old"
        # No rating key (old callers): the rule isn't looked up.
        piece_plan.title_rule = lambda *a, **k: {"mode": "overlay_only", "overlayPresetId": "pj2"}
        assert overlay_only.resolve_preset({}, "tv", 1, "plex-1", "2")["preset_id"] == "old"
    finally:
        piece_plan.title_rule, db.get_last_plex_send_preset = real


def test_upgrade_clears_unused_rule_overlay_presets():
    rules = [
        {"source": "plex_label", "value": "a", "mode": "overlay_only", "overlayTemplateId": "uniformlogo",
         "overlayPresetId": "stale"},
        {"source": "plex_label", "value": "b", "mode": "mediux_overlay", "overlayTemplateId": "uniformlogo",
         "overlayPresetId": "keep"},
        {"source": "plex_label", "value": "c", "mode": "overlay_only"},
    ]
    setup_group(rules)
    with db.get_db() as conn:
        conn.execute("DELETE FROM applied_migrations WHERE name='overlay_only_rule_preset_v1'")
        conn.commit()
    db.init_database()
    groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    got = {r["value"]: r for r in groups[0]["posterModeRules"]}
    assert not got["a"].get("overlayPresetId") and not got["a"].get("overlayTemplateId"), got["a"]
    assert got["b"]["overlayPresetId"] == "keep", got["b"]
    assert got["c"]["mode"] == "overlay_only"
    # Runs once: a preset picked after the update stays.
    got["a"]["overlayPresetId"] = "picked"
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["posterModeRules"] = list(got.values())
    db.save_ui_settings(ui)
    db.init_database()
    again = {r["value"]: r for r in (db.get_ui_settings() or {})["libraryGroups"][0]["posterModeRules"]}
    assert again["a"]["overlayPresetId"] == "picked", again["a"]


def test_why_line_names_the_winning_rule():
    rules = [
        {"source": "plex_label", "value": "Aura-poster", "mode": "overlay_only"},
        {"source": "plex_label", "value": "kids", "mode": "mediux_overlay"},
        {"source": "plex_label", "value": "keep", "mode": "leave_alone"},
        {"source": "plex_label", "value": "only-cards", "mode": "library"},
    ]
    setup_group(rules)
    key = ("tvdb", "55")
    poster_mode.replace_group_hits("gt", "tv", {key: ["plex_label:aura-poster", "plex_label:kids", "plex_label:only-cards"]})
    text = poster_plan.rule_contest("gt", "tv", key, "overlay_only", 'plex label "Aura-poster"')
    assert 'plex label "kids"' in text and "MediUX, with overlays" in text, text
    assert "higher in the rule list" in text, text
    # Hands-off wins.
    poster_mode.replace_group_hits("gt", "tv", {key: ["plex_label:kids", "plex_label:keep"]})
    text = poster_plan.rule_contest("gt", "tv", key, "leave_alone", 'plex label "keep"')
    assert "more hands-off plan wins" in text and 'plex label "keep" wins' in text, text
    # One rule, set by hand, or the library default: nothing to say.
    poster_mode.replace_group_hits("gt", "tv", {key: ["plex_label:kids", "plex_label:only-cards"]})
    assert poster_plan.rule_contest("gt", "tv", key, "mediux_overlay", 'plex label "kids"') == ""
    assert poster_plan.rule_contest("gt", "tv", key, "leave_alone", "manual") == ""
    assert poster_plan.rule_contest("gt", "tv", key, "mediux_overlay", "library default") == ""


def test_one_plan_box_everywhere():
    box = (ROOT / "frontend/src/components/common/PlanBox.vue").read_text(encoding="utf-8")
    for word in (">From<", ">Overlays<", ">If missing<", "Don't touch", "Server's poster", "Simposter design"):
        assert word in box, word
    # v2.1.22: Overlays grows to fit preset names (no two equal columns) and wraps when narrow.
    assert "minmax(0, 1fr) auto minmax(0, 1fr)" not in box
    assert "field-sizing: content" in box and "flex-wrap: wrap" in box and "pb-grow" in box
    for f in ("settings/ArtPlanEditor.vue", "settings/PosterModeRules.vue"):
        assert "<PlanBox" in (ROOT / "frontend/src/components" / f).read_text(encoding="utf-8"), f
    line = (ROOT / "frontend/src/components/editor/PosterModeLine.vue").read_text(encoding="utf-8")
    # v2.2.0: If missing is a row of its own here too, set per title.
    for word in (">From<", ">Overlays<", ">If missing<", "/api/poster-plan/if-missing", "Don't touch", "Back to rules"):
        assert word in line, word
    assert "until you click Apply" not in line
    lst = (ROOT / "frontend/src/components/common/LibraryList.vue").read_text(encoding="utf-8")
    assert ':title="whyTitle(r)"' in lst
    menu = (ROOT / "frontend/src/components/PosterModeMenu.vue").read_text(encoding="utf-8")
    assert "runSends" in menu
    for v in ("BatchEditView.vue", "TvBatchEditView.vue"):
        assert "run-sends" in (ROOT / "frontend/src/views" / v).read_text(encoding="utf-8"), v


if __name__ == "__main__":
    _harness.run([test_rule_overlay_preset_for_server_poster, test_upgrade_clears_unused_rule_overlay_presets,
                  test_why_line_names_the_winning_rule, test_one_plan_box_everywhere])
