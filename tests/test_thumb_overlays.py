"""v1.9.137: a library (or a rule) can keep the server's own thumb art and draw
a thumb art preset's overlays on it (backend/thumb_overlays.py). Overlay
Refresh keeps them up to date: drawn on the kept clean copy (never on top of
the old overlays), a new image on the server becomes the new clean copy,
Simposter's own thumb art is left alone, and turning the overlays off puts the
server's own image back."""
import io
import _harness
from _harness import db
from PIL import Image
from backend import art_plan, batch_art, mediux_follow as mf, overlay_refresh, piece_plan, poster_mode
from backend import thumb_overlays as tov
from backend.media_server import registry

GROUP = {"id": "g-mov", "name": "Movies", "mediaType": "movie",
         "members": [{"serverId": "jellyfin-1", "libraryId": "7"}], "thumbOverlayPresetId": "thp"}
ON_SERVER = {}   # item -> thumb art bytes on the server
UPLOADS = []     # (item, bytes)
META = {"movie_title": "Heat"}
REAL_EXTRAS = piece_plan.extras

BADGE = {"type": "text_label", "text": "HDR", "position_x": 0.08, "position_y": 0.1,
         "font_size": 60, "text_color": "#ffffff", "background_color": "#ff0000", "background_opacity": 1.0,
         "padding": 30}


def img(color, size=(1920, 1080)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG", quality=95)
    return b.getvalue()


def drawn(data):
    """Whether the badge's white text is on the image (the bases are dark)."""
    im = Image.open(io.BytesIO(data)).convert("L")
    return sum(1 for v in im.getdata() if v > 200) > 300


EXTRAS = {"backdrop": None, "thumb": None, "thumb_preset_id": None, "thumb_overlay_preset_id": None,
          "cards": None, "card_preset_id": None}


def setup(group=None, extras=None, mode=("full", "")):
    ON_SERVER.clear(); UPLOADS.clear()
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [dict(group or GROUP)]
    db.save_ui_settings(ui)
    with db.get_db() as c:
        c.execute("DELETE FROM thumb_overlays") if c.execute(
            "SELECT name FROM sqlite_master WHERE name = 'thumb_overlays'").fetchone() else None
        for key, title, year in (("m1", "Heat", 1995), ("m2", "Ronin", 1998)):
            c.execute("INSERT OR REPLACE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?, 'jellyfin-1', '7', ?, ?, ?)", (key, title, year, 949 if key == "m1" else 8195))
        c.commit()
    db.save_overlay_config("thov", "HDR badge", [BADGE], shape="thumb")
    db.save_preset("thumbart", "thp", "Thumb overlays", {"overlay_config_ids": ["thov"]})
    tov._thumb_server = lambda sid: True
    mf._server_type = lambda sid: "jellyfin"
    registry.get_server_label = lambda sid: "Jellyfin"
    poster_mode.effective_for_item = lambda *a, **k: mode
    piece_plan.extras = lambda *a, **k: dict(EXTRAS, **(extras or {}))
    batch_art.thumb_overlay_metadata = lambda *a, **k: dict(META)
    ON_SERVER["m1"] = img((20, 30, 60))
    ON_SERVER["m2"] = img((60, 20, 30))

    def upload(sid, key, data):
        UPLOADS.append((key, data))
        ON_SERVER[key] = data
    tov.download = lambda sid, key: ON_SERVER.get(key)
    tov.upload = upload


def run(mode="apply", force=False, only=None):
    items = []
    counts = tov.run_for_group(db.get_ui_settings()["libraryGroups"][0], mode, force=force,
                               report=items.append, only=only)
    return counts, items


def test_first_run_draws_on_the_servers_thumb_art_and_keeps_it():
    setup()
    original = dict(ON_SERVER)
    counts, items = run()
    assert counts["updated"] == 2 and counts["failed"] == 0, (counts, items)
    assert sorted(k for k, _ in UPLOADS) == ["m1", "m2"]
    assert drawn(ON_SERVER["m1"]) and not drawn(original["m1"])
    assert Image.open(io.BytesIO(ON_SERVER["m1"])).size == batch_art.THUMB_CANVAS
    assert tov._read_clean("jellyfin-1", "m1") == original["m1"]
    assert {i["title"] for i in items} == {"Heat (1995)", "Ronin (1998)"}
    assert all(i["key"].startswith("thumb:jellyfin-1:") for i in items)
    assert tov.count("g-mov") == 2


def test_unchanged_run_uploads_nothing_and_a_change_redraws_on_the_clean_copy():
    setup()
    run()
    UPLOADS.clear()
    counts, items = run()
    assert counts["unchanged"] == 2 and not UPLOADS and not items, counts
    db.save_overlay_config("thov", "HDR badge", [dict(BADGE, position_x=0.6, position_y=0.7)], shape="thumb")
    counts, items = run()
    assert counts["updated"] == 2, counts
    # The old badge isn't there: the top-left corner matches the server's own image
    corner = Image.open(io.BytesIO(ON_SERVER["m1"])).convert("RGB").crop((60, 60, 400, 220))
    assert max(max(px) for px in corner.getdata()) < 120


def test_a_new_image_on_the_server_becomes_the_clean_copy():
    setup()
    run()
    ON_SERVER["m1"] = img((10, 80, 10))   # someone picked new thumb art in Jellyfin
    new = ON_SERVER["m1"]
    counts, items = run("check")
    assert counts["changed"] == 1 and items[0]["reason"] == "the image on the server changed", items
    counts, items = run()
    assert counts["updated"] == 1 and tov._read_clean("jellyfin-1", "m1") == new, counts
    assert drawn(ON_SERVER["m1"])


def test_check_reports_without_sending():
    setup()
    counts, items = run("check")
    assert counts["changed"] == 2 and not UPLOADS and items[0]["status"] == "changed", (counts, items)


def test_simposters_own_thumb_art_is_left_alone():
    setup()
    own = img((30, 30, 30))
    ON_SERVER["m1"] = own
    tov.on_sent("jellyfin-1", "m1", own)
    counts, items = run()
    assert [k for k, _ in UPLOADS] == ["m2"] and ON_SERVER["m1"] == own, UPLOADS
    # Replaced on the server later: that image is the server's own and gets them
    ON_SERVER["m1"] = img((90, 10, 10))
    UPLOADS.clear()
    run()
    assert [k for k, _ in UPLOADS] == ["m1"] and drawn(ON_SERVER["m1"])


def test_this_modules_own_uploads_arent_taken_for_simposters_thumb_art():
    setup()
    tov._quiet.on = True
    try:
        tov.on_sent("jellyfin-1", "m1", img((1, 1, 1)))
    finally:
        tov._quiet.on = False
    assert tov._row("jellyfin-1", "m1") is None


def test_turning_it_off_puts_the_server_image_back():
    setup()
    original = dict(ON_SERVER)
    run()
    ui = db.get_ui_settings()
    ui["libraryGroups"] = [dict(GROUP, thumbOverlayPresetId=None)]
    db.save_ui_settings(ui)
    counts, items = run("check")
    assert counts["changed"] == 2 and ON_SERVER != original, counts
    counts, items = run()
    assert counts["removed"] == 2 and ON_SERVER == original, (counts, items)
    assert tov.count("g-mov") == 0


def test_remove_mode_puts_the_server_image_back():
    setup()
    original = dict(ON_SERVER)
    run()
    counts, items = run("remove")
    assert counts["removed"] == 2 and ON_SERVER == original, counts


def test_no_overlay_that_applies_leaves_it_alone():
    setup()
    db.save_overlay_config("thov", "HDR badge", [dict(BADGE, conditions=[
        {"field": "video_resolution", "operator": "equals", "value": "8k"}])], shape="thumb")
    db.save_preset("thumbart", "thp", "Thumb overlays", {"overlay_config_ids": ["thov"]})
    counts, items = run()
    assert not UPLOADS and counts["updated"] == 0, (counts, items)


def test_rules_and_leave_alone():
    # A rule's own thumb art overlays
    setup(dict(GROUP, thumbOverlayPresetId=None, posterModeRules=[
        {"pieces": {"thumb": {"send": False, "overlayPresetId": "thp"}}}]),
        extras={"thumb": False, "thumb_overlay_preset_id": "thp"})
    assert tov.group_setting(db.get_ui_settings()["libraryGroups"][0]) == ["thp"]
    counts, _ = run()
    assert counts["updated"] == 2, counts
    # A rule that sends Simposter's own thumb art: nothing drawn on the server's
    setup(extras={"thumb": True})
    counts, _ = run()
    assert not UPLOADS, counts
    # Leave alone set by a rule or by hand: never touched
    setup(mode=("leave_alone", "rule: tag"))
    run()
    assert not UPLOADS
    # The library's own "Keep the server's poster" doesn't stop the thumb art overlays
    setup(mode=("leave_alone", poster_mode.DEFAULT_REASON))
    run()
    assert len(UPLOADS) == 2


def test_a_plan_that_cant_be_read_leaves_the_title_alone():
    setup()

    def boom(*a, **k):
        raise RuntimeError("db locked")
    piece_plan.extras = boom
    counts, items = run()
    assert counts["failed"] == 2 and not UPLOADS, counts


def test_overlay_refresh_runs_thumb_art_on_its_own_or_with_the_rest():
    setup()
    stats = overlay_refresh.run_group("g-mov", apply=True)
    assert stats["thumbs"]["updated"] == 2, stats
    assert overlay_refresh.get_status("g-mov")["thumbs"]["updated"] == 2
    UPLOADS.clear()
    stats = overlay_refresh.run_group("g-mov", apply=True, force=True, scope="posters")
    assert not UPLOADS and "thumbs" not in stats, stats
    stats = overlay_refresh.run_group("g-mov", apply=True, force=True, scope="thumbs")
    assert sorted(k for k, _ in UPLOADS) == ["m1", "m2"] and stats["scope"] == "thumbs", stats
    UPLOADS.clear()
    stats = overlay_refresh.run_group("g-mov", apply=True, force=True, only_keys=["thumb:jellyfin-1:m2"])
    assert [k for k, _ in UPLOADS] == ["m2"] and stats["thumbs"]["updated"] == 1, (UPLOADS, stats)


def test_refresh_offers_after_an_overlay_or_preset_save():
    from backend.api import overlay_refresh as api
    setup()
    run()
    found = api.api_overlay_refresh_by_overlay("thov")
    assert found["total_thumbs"] == 2 and len(found["groups"][0]["keys"]) == 2, found
    g = found["groups"][0]
    assert {i["kind"] for i in g["items"]} == {"thumb"} and g["thumb_presets"] == ["Thumb overlays"], g
    got = api.api_overlay_refresh_by_preset(api.PresetRefreshRequest(template_id="thumbart", preset_id="thp", old={}))
    assert got["total_matching"] == 2 and len(got["groups"][0]["matching"]["keys"]) == 2, got
    info = api.api_overlay_refresh_group("jellyfin-1", "7", "movie")
    assert info["trackedThumbs"] == 2 and info["thumbOverlays"] is True, info


def test_artwork_plan_round_trip():
    plan = art_plan.from_legacy(dict(GROUP), {})
    assert plan["thumb"]["source"] == "server" and plan["thumb"]["overlayPresetId"] == "thp", plan["thumb"]
    grp, _ = art_plan.to_legacy(plan)
    assert grp["thumbOverlayPresetId"] == "thp" and grp["autoSendThumbArt"] is False
    plan["thumb"] = {"source": "design", "auto": True, "presetId": None}
    grp, _ = art_plan.to_legacy(plan)
    assert grp["thumbOverlayPresetId"] is None and grp["autoSendThumbArt"] is True
    plan["thumb"] = {"source": "server", "overlays": False}
    assert art_plan.to_legacy(plan)[0]["thumbOverlayPresetId"] is None


def test_thumb_keys_are_read_back():
    assert tov.parse_keys(["thumb:jellyfin-1:m1", "card:jellyfin-1:s:e", "thumb:bad"]) == {("jellyfin-1", "m1")}


def test_a_rule_piece_reads_its_overlay_preset():
    rule = {"pieces": {"thumb": {"send": False, "overlayPresetId": "thp"}}}
    got = REAL_EXTRAS(None, "", None, False, rule=rule)
    assert got["thumb"] is False and got["thumb_overlay_preset_id"] == "thp", got


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
