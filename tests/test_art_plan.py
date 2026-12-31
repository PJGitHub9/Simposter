"""v1.9.93 step 1: the artwork plan is a view of a library's settings. Built
from them on read, written back into them on save; an unchanged plan changes
nothing, and every existing combination survives a read-then-save."""
import itertools
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import art_plan

KEYS = ("posterModeDefault", "autoSendPoster", "mediuxOverlayTemplateId", "mediuxOverlayPresetId",
        "mediuxFallbackTemplateId", "mediuxFallbackPresetId", "autoSendThumbArt", "autoSendBackdrop",
        "mediuxSendThumbArt", "mediuxSendBackdrop", "autoThumbPresetId", "cardFallbackPresetId",
        "autoSendTitleCards", "followFallbacks", "autoGenerateEnabled", "autoGenerateTemplateId", "autoGeneratePresetId")


def _behaviour(g):
    """What the settings do, for comparing before and after a round trip."""
    mode = g.get("posterModeDefault")
    mediux = mode in ("mediux", "mediux_overlay")
    fb = g.get("mediuxFallbackPresetId")
    if fb is None:  # v2.2.0: unset is the design preset, scans on or off
        fb = g.get("autoGeneratePresetId") or "none"
    return {
        "mode": mode, "poster": g.get("autoSendPoster", True) is not False,
        "scan": bool(g.get("autoGenerateEnabled")), "design": g.get("autoGeneratePresetId"),
        "overlay": g.get("mediuxOverlayPresetId"),
        "fallback": (fb or "none") if mediux else None,
        "thumb": bool(g.get("mediuxSendThumbArt") if mediux else g.get("autoSendThumbArt")),
        "backdrop": bool(g.get("mediuxSendBackdrop") if mediux else g.get("autoSendBackdrop")),
        "thumb_preset": g.get("autoThumbPresetId"), "card": g.get("cardFallbackPresetId"),
        "cards": None if mediux else bool(g.get("autoSendTitleCards")), "gaps": bool(g.get("followFallbacks")),
    }


def test_every_combination_round_trips():
    modes = (None, "mediux", "mediux_overlay", "leave_alone", "overlay_only")
    n = 0
    for mode, scan, fb, thumb, back, cards, card in itertools.product(
            modes, (False, True), (None, "none", "fbp"), (False, True), (False, True), (False, True), (None, "tcp")):
        g = {"id": "g", "name": "TV", "mediaType": "tv", "members": [], "posterModeDefault": mode,
             "autoGenerateEnabled": scan, "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj",
             "mediuxFallbackPresetId": fb, "autoSendThumbArt": thumb, "mediuxSendThumbArt": not thumb,
             "autoSendBackdrop": back, "mediuxSendBackdrop": back, "autoSendTitleCards": cards,
             "cardFallbackPresetId": card, "mediuxOverlayPresetId": "ov", "autoThumbPresetId": "st"}
        plan = art_plan.from_legacy(g, {})
        after = dict(g)
        art_plan.apply(after, {}, plan)
        assert _behaviour(after) == _behaviour(g), (g, plan, after)
        assert art_plan.same(art_plan.from_legacy(after, {}), plan)
        n += 1
    assert n == 5 * 2 * 3 * 2 * 2 * 2 * 2


def test_plex_group_keeps_preset_on_the_mapping():
    ui = {"plex": {"tvShowLibraryMappings": [{"id": "2", "autoGenerateEnabled": True,
                                              "autoGeneratePresetId": "uniformlogo:pj"}]}}
    g = {"id": "g", "mediaType": "tv", "members": [{"serverId": "plex-1", "libraryId": "2"}]}
    plan = art_plan.from_legacy(g, ui)
    assert plan["poster"]["presetId"] == "pj" and plan["scan"]
    plan["poster"]["presetId"] = "other"
    art_plan.apply(g, ui, plan)
    m = ui["plex"]["tvShowLibraryMappings"][0]
    assert m["autoGeneratePresetId"] == "other" and "autoGeneratePresetId" not in g


def test_examples():
    g = {"id": "g", "mediaType": "tv", "members": [], "posterModeDefault": "mediux_overlay",
         "mediuxFallbackPresetId": "none", "cardFallbackPresetId": "tcp", "mediuxSendThumbArt": True}
    p = art_plan.normalize(art_plan.from_legacy(g, {}))
    assert p["poster"]["source"] == "mediux" and p["poster"]["overlays"] and p["poster"]["waiting"] == "server"
    assert p["titlecard"] == {"auto": True, "source": "mediux", "presetId": "tcp", "waiting": "design", "overlays": False,
                            "mediuxOverlayPresetId": None}
    assert p["thumb"]["auto"] and not p["backdrop"]["auto"]
    # Switch the poster to keep server + overlays.
    p["poster"].update(source="server", overlays=True)
    art_plan.apply(g, {}, p)
    assert g["posterModeDefault"] == "overlay_only"


def _client():
    from backend.main import app
    return TestClient(app)


def test_settings_api():
    c = _client()
    ui = c.get("/api/ui-settings").json()
    ui["libraryGroups"] = [{"id": "g1", "name": "TV", "mediaType": "tv", "members": [],
                            "posterModeDefault": "mediux", "autoGenerateEnabled": True,
                            "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj"}]
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    got = c.get("/api/ui-settings").json()
    g = got["libraryGroups"][0]
    assert g["artPlan"]["poster"]["source"] == "mediux" and g["artPlan"]["poster"]["waitingPresetId"] == "pj"
    assert "artPlan" not in (db.get_ui_settings()["libraryGroups"][0])  # never stored
    # Unchanged plan + a field changed elsewhere (setup guide): the field wins.
    g["posterModeDefault"] = "leave_alone"
    assert c.post("/api/ui-settings", json=got).status_code == 200
    assert db.get_ui_settings()["libraryGroups"][0]["posterModeDefault"] == "leave_alone"
    # Edited plan: written into the fields.
    got = c.get("/api/ui-settings").json()
    plan = got["libraryGroups"][0]["artPlan"]
    plan["poster"]["source"] = "design"
    plan["titlecard"].update(auto=True, source="design", presetId="tcp")
    assert c.post("/api/ui-settings", json=got).status_code == 200
    s = db.get_ui_settings()["libraryGroups"][0]
    assert s["posterModeDefault"] is None and s["autoSendTitleCards"] and s["cardFallbackPresetId"] == "tcp"


if __name__ == "__main__":
    _harness.run([test_every_combination_round_trips, test_plex_group_keeps_preset_on_the_mapping, test_examples,
                  test_settings_api])
