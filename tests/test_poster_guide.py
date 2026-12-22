"""v1.9.47: the poster setup guide's library preset for overlays on MediUX posters."""
import _harness
from backend import database as db, overlay_only, mediux_first

overlay_only._overlay_lists = lambda tpl, pid, a, b: (["badge"], [])
overlay_only._group_auto_generate = lambda sid, lib, mt: {"template_id": "uniformlogo", "preset_id": "auto"}


def setup(ov=None):
    ui = db.get_ui_settings() or {}
    g = {"id": "g1", "name": "Movies", "mediaType": "movie",
         "members": [{"serverId": "plex-1", "libraryId": "1"}], "posterModeDefault": "mediux_overlay"}
    if ov:
        g["mediuxOverlayTemplateId"], g["mediuxOverlayPresetId"] = ov
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)


def pick():
    return mediux_first.overlay_preset("g1", "movie", "tmdb:603", "plex-1", "1", None, 603)


def test_library_preset_comes_before_auto_generate():
    setup(("uniformlogo", "badges"))
    assert mediux_first.library_overlay("plex-1", "1", "movie") == {"template_id": "uniformlogo", "preset_id": "badges"}
    p = pick()
    assert (p["preset_id"], p["source"]) == ("badges", "library")


def test_no_library_preset_falls_to_auto_generate():
    setup()
    assert mediux_first.library_overlay("plex-1", "1", "movie") is None
    assert mediux_first.library_overlay("plex-1", None, "movie") is None
    assert pick()["source"] == "auto_generate"


def test_title_choice_still_wins():
    setup(("uniformlogo", "badges"))
    mediux_first.set_overlay_preset("g1", "movie", "tmdb:603", "uniformlogo", "mine")
    p = pick()
    assert (p["preset_id"], p["source"]) == ("mine", "chosen")


def test_settings_keep_fields():
    setup(("uniformlogo", "badges"))
    from backend.schemas import LibraryGroup
    g = LibraryGroup(**db.get_ui_settings()["libraryGroups"][0])
    assert g.mediuxOverlayPresetId == "badges"


def test_a_mediux_overlay_rule_has_its_own_preset():
    # pr-116 edits: a MediUX + overlays rule's poster overlay preset comes
    # before the library's; a title's own pick still wins.
    from backend import piece_plan
    setup(("uniformlogo", "badges"))
    old = piece_plan.title_rule
    try:
        piece_plan.title_rule = lambda *a, **k: {"mode": "mediux_overlay", "overlayTemplateId": "uniformlogo",
                                                 "overlayPresetId": "rulebadges"}
        p = pick()
        assert (p["preset_id"], p["source"]) == ("rulebadges", "rule"), p
        piece_plan.title_rule = lambda *a, **k: {"mode": "mediux", "overlayPresetId": "rulebadges"}
        assert pick()["source"] == "library"                       # only MediUX + overlays rules
        piece_plan.title_rule = lambda *a, **k: {"mode": "mediux_overlay", "overlayPresetId": "rulebadges"}
        mediux_first.set_overlay_preset("g1", "movie", "tmdb:603", "uniformlogo", "mine")
        assert pick()["source"] == "chosen"
    finally:
        piece_plan.title_rule = old


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
