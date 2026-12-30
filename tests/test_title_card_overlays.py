"""v1.9.128: a TV library (or a rule) can keep the server's own title cards
and draw a title card preset's overlays on them (backend/title_card_overlays.py). Overlay
Refresh keeps them up to date: drawn on the kept clean copy (never on a card
that already has them), the server's image only downloaded when its stamp
moved, a new image on the server becomes the new clean copy, and turning the
overlays off puts the server's own image back."""
import io
import _harness
from _harness import db
from PIL import Image
from backend import art_plan, mediux_follow as mf, overlay_refresh, piece_plan, poster_mode
from backend import title_card_overlays as tco, title_cards as tc
from backend.media_server import registry

GROUP = {"id": "g-tv", "name": "TV", "mediaType": "tv", "members": [{"serverId": "jellyfin-1", "libraryId": "5"}],
         "titleCardOverlayPresetId": "cardp"}
EPS = {}          # server -> [episode]
ON_SERVER = {}    # episode key -> image bytes on the server
UPLOADS = []      # (key, bytes)
KEPT = []         # keys sent with keep_original (v2.2.0-beta.18: the server's own card, as it is)
DOWNLOADS = []    # keys


def img(color, size=(1920, 1080)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG", quality=95)
    return b.getvalue()


def img_reencoded(data):
    b = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").resize((1280, 720)).save(b, "JPEG", quality=70)
    return b.getvalue()


def pixel(data, xy):
    return Image.open(io.BytesIO(data)).convert("RGB").getpixel(xy)


BADGE = {"type": "text_label", "text": "{episode_code}", "position_x": 0.08, "position_y": 0.1,
         "font_size": 60, "text_color": "#ffffff", "background_color": "#ff0000", "background_opacity": 1.0,
         "padding": 30}


def save_overlay(elements):
    db.save_overlay_config("ov1", "Episode code", elements)


def setup(group=None, eps=None):
    EPS.clear(); ON_SERVER.clear(); UPLOADS.clear(); DOWNLOADS.clear(); KEPT.clear()
    tco._timers.clear()
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [dict(group or GROUP)]
    db.save_ui_settings(ui)
    with db.get_db() as c:
        c.execute("INSERT OR REPLACE INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('show-1', 'jellyfin-1', '5', 'The Blacklist', 2013, 46952, 266189)")
        c.commit()
    save_overlay([BADGE])
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": ["ov1"], "overlay_config_ids_below": []})
    mf._server_type = lambda sid: "jellyfin"
    registry.get_server_label = lambda sid: "Jellyfin"
    poster_mode.effective_for_item = lambda *a, **k: ("full", "")
    piece_plan.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                         "cards": None, "card_preset_id": None}
    EPS["jellyfin-1"] = eps or [
        {"key": "e11", "season": 1, "episode": 1, "title": "Pilot", "stamp": "a1", "season_key": "s1"},
        {"key": "e12", "season": 1, "episode": 2, "title": "The Freelancer", "stamp": "a2", "season_key": "s1"},
    ]
    ON_SERVER["e11"] = img((20, 60, 120))
    ON_SERVER["e12"] = img((20, 120, 60))

    tc.episodes = lambda sid, key, refresh=False: [dict(e) for e in EPS.get(sid, [])]

    def download(typ, sid, key):
        DOWNLOADS.append(key)
        return ON_SERVER.get(key)

    def upload(typ, sid, key, data, keep_original=False):
        UPLOADS.append((key, data))
        if keep_original:
            KEPT.append(key)
        ON_SERVER[key] = data
        for e in EPS[sid]:   # the server's stamp moves on every upload
            if e["key"] == key:
                e["stamp"] = e["stamp"] + "+"
    tc.download = download
    tc.upload = upload


def run(mode="apply", force=False):
    items = []
    counts = tco.run_for_group(db.get_ui_settings()["libraryGroups"][0], mode, force=force, report=items.append)
    return counts, items


def test_first_run_draws_on_every_episode_and_keeps_the_originals():
    setup()
    original = dict(ON_SERVER)
    counts, items = run()
    assert counts["updated"] == 2 and counts["failed"] == 0, (counts, items)
    assert [k for k, _ in UPLOADS] == ["e11", "e12"]
    card = ON_SERVER["e11"]
    assert Image.open(io.BytesIO(card)).size == tco.CANVAS     # 16:9
    assert pixel(card, (165, 115)) != pixel(original["e11"], (100, 100))   # the badge is drawn
    assert tco._read_clean("jellyfin-1", "e11") == original["e11"]     # the server's own image is kept
    rows = tco._rows("jellyfin-1")
    assert rows["e11"]["stamp"] == "a1+" and rows["e11"]["fingerprint"]   # stamp of our upload
    assert [e["label"] for e in rows["e12"]["summary"]] and "S01E02" in str(rows["e12"]["summary"])
    assert {i["title"] for i in items} == {"The Blacklist S01E01", "The Blacklist S01E02"}
    assert all(i["key"].startswith("card:jellyfin-1:") for i in items)
    assert tco.count("g-tv") == 2


def test_unchanged_run_downloads_and_uploads_nothing():
    setup()
    run()
    UPLOADS.clear(); DOWNLOADS.clear()
    counts, items = run()
    assert counts["unchanged"] == 2 and not UPLOADS and not DOWNLOADS and not items, counts


def test_changed_overlay_is_drawn_on_the_clean_copy_not_on_top():
    setup()
    original = ON_SERVER["e11"]
    run()
    UPLOADS.clear()
    save_overlay([dict(BADGE, position_x=0.5, position_y=0.8)])   # moved
    counts, items = run()
    assert counts["updated"] == 2, counts
    card = ON_SERVER["e11"]
    # the old badge isn't there any more: drawn on the server's own image
    assert pixel(card, (165, 115)) == pixel(tco.render(original, {"overlay_config_ids": [], "preset_id": None,
                                                                  "metadata": {}}, "uniformlogo"), (165, 115))
    assert items[0]["reason"] and items[0]["status"] == "updated"


def test_reencoded_card_is_ours_and_a_new_image_is_the_new_base():
    setup()
    run()
    UPLOADS.clear()
    # Jellyfin re-encoded our card: new stamp, same picture
    ON_SERVER["e11"] = img_reencoded(ON_SERVER["e11"])
    EPS["jellyfin-1"][0]["stamp"] = "x1"
    counts, _ = run()
    assert not UPLOADS and counts["unchanged"] == 2, counts
    assert tco._rows("jellyfin-1")["e11"]["stamp"] == "x1"
    # Jellyfin fetched a new image for the episode
    new = img((200, 200, 20))
    ON_SERVER["e11"] = new
    EPS["jellyfin-1"][0]["stamp"] = "x2"
    counts, items = run()
    assert [k for k, _ in UPLOADS] == ["e11"], UPLOADS
    assert tco._read_clean("jellyfin-1", "e11") == new
    assert items[0]["reason"] == "new image on the server"
    assert pixel(ON_SERVER["e11"], (1000, 600))[0] > 150       # drawn on the new image


def test_simposters_own_cards_are_left_alone():
    setup()
    tc._remember_sent("jellyfin-1", "e12", img((1, 2, 3)))   # a MediUX or preset card
    counts, _ = run()
    assert [k for k, _ in UPLOADS] == ["e11"], UPLOADS
    # a card of its own sent later drops the overlay record
    tc._remember_sent("jellyfin-1", "e11", img((1, 2, 3)))
    assert "e11" not in tco._rows("jellyfin-1") and tco.clean_path("jellyfin-1", "e11") is None


def test_leave_alone_and_mediux_shows_are_skipped():
    for mode in ("leave_alone", "mediux"):
        setup()
        poster_mode.effective_for_item = lambda *a, **k: (mode, "")
        counts, _ = run()
        assert not UPLOADS and counts["checked"] == 0, (mode, counts)


def test_check_reports_without_sending():
    setup()
    counts, items = run("check")
    assert counts["changed"] == 2 and not UPLOADS and not DOWNLOADS
    assert {i["reason"] for i in items} == {"new episode"} and not tco._rows("jellyfin-1")


def test_remove_puts_the_server_image_back():
    setup()
    original = dict(ON_SERVER)
    run()
    UPLOADS.clear()
    counts, _ = run("remove")
    assert counts["removed"] == 2 and dict(UPLOADS) == {"e11": original["e11"], "e12": original["e12"]}
    assert sorted(KEPT) == ["e11", "e12"], KEPT  # put back as it is, never re-encoded
    assert not tco._rows("jellyfin-1")


def test_turning_it_off_puts_the_server_image_back_on_the_next_run():
    setup()
    original = dict(ON_SERVER)
    run()
    UPLOADS.clear()
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["titleCardOverlayPresetId"] = None
    db.save_ui_settings(ui)
    counts, _ = run()
    assert counts["removed"] == 2 and dict(UPLOADS) == {"e11": original["e11"], "e12": original["e12"]}, counts
    assert tco.count("g-tv") == 0


def test_no_overlay_that_applies_leaves_the_card_alone():
    setup()
    save_overlay([dict(BADGE, conditions=[{"field": "poster_level", "op": "eq", "value": "series"}])])
    counts, _ = run()
    assert not UPLOADS and counts["unchanged"] == 2, counts
    # A layer for episodes does show
    save_overlay([dict(BADGE, conditions=[{"field": "poster_level", "op": "eq", "value": "episode"}])])
    counts, _ = run()
    assert len(UPLOADS) == 2, counts


def test_maintainerr_leaving_date_of_the_show_is_on_its_cards():
    from backend import maintainerr_client as mc, maintainerr_data as md
    setup()
    mc.is_configured = lambda: True
    md.ensure_fresh = lambda background=True: None
    with db.get_db() as c:
        c.execute("INSERT INTO maintainerr_items (media_type, media_server_id, tmdb_id, tvdb_id, collection_name, "
                  "deletion_date, media_server_type) VALUES ('show', '05214492a989f24f9f9edde9e0c8ba7c', 46952, "
                  "266189, 'Delete Series 30 days after last watch', '2027-01-12T10:00:00.000Z', 'jellyfin')")
        c.commit()
    save_overlay([dict(BADGE, text="Leaving {leaving_date}")])
    counts, items = run()
    assert counts["updated"] == 2, counts
    assert "Leaving Jan 12" in " ".join(items[0]["overlay"]), items[0]
    # Not in Maintainerr any more: the layer has no value, so the card is drawn
    # again from the server's own image without it
    with db.get_db() as c:
        c.execute("DELETE FROM maintainerr_items")
        c.commit()
    UPLOADS.clear()
    counts, items = run()
    assert counts["updated"] == 2 and "Leaving Jan 12 →" in items[0]["reason"], items
    assert pixel(ON_SERVER["e11"], (165, 115)) == pixel(ON_SERVER["e11"], (1000, 600))   # no badge left


def test_a_leaving_show_is_found_by_its_own_id_when_the_other_ids_differ():
    from backend import maintainerr_data as md
    setup()
    with db.get_db() as c:
        key = c.execute("SELECT rating_key FROM tv_cache WHERE server_id = 'jellyfin-1'").fetchone()[0]
        c.execute("DELETE FROM season_media_info")
        c.commit()
    # Maintainerr has other TMDb/TVDB ids (or none) for the show
    _maintainerr([("show", key, 1, None, "Delete Series", "2027-01-12T10:00:00.000Z")])
    save_overlay([dict(BADGE, text="Leaving {leaving_date}")])
    counts, items = run()
    assert counts["updated"] == 2, counts
    assert "Leaving Jan 12" in " ".join(items[0]["overlay"]), items[0]
    # A season poster: its show comes from the last scan
    assert md.lookup("season-x", 46952, 266189, "tv") is None
    db.set_season_media_info("jellyfin-1", key, {"season-x": {"video_resolution": "1080"}})
    assert md.lookup("season-x", 46952, 266189, "tv")["collections"] == ["Delete Series"]
    # A season's own row is matched on Jellyfin too, and wins
    _maintainerr([("show", key, 1, None, "Delete Series", "2027-01-12T10:00:00.000Z"),
                  ("season", "season-x", 1, None, "Delete Season", "2027-01-05T10:00:00.000Z")])
    assert md.lookup("season-x", 46952, 266189, "tv")["collections"] == ["Delete Season"]
    assert md.lookup(key, 46952, 266189, "tv")["collections"] == ["Delete Series"]


def test_without_the_clean_copy_our_card_is_never_drawn_on_again():
    setup()
    run()
    UPLOADS.clear()
    tco.clean_path("jellyfin-1", "e11").unlink()
    EPS["jellyfin-1"][0]["stamp"] = "x1"     # makes the run download it
    save_overlay([dict(BADGE, position_x=0.5)])
    counts, items = run()
    assert "e11" not in [k for k, _ in UPLOADS], UPLOADS
    assert any(i["rating_key"] == "e11" and i["status"] == "failed" for i in items), items


def test_show_gone_from_the_library_drops_its_records():
    setup()
    run()
    with db.get_db() as c:
        c.execute("DELETE FROM tv_cache")
        c.commit()
    # The library cache is empty but the server still has the episodes with
    # our cards: the records and clean copies stay, so the overlays are never
    # drawn on top of themselves when the show is listed again
    run()
    assert set(tco._rows("jellyfin-1")) == {"e11", "e12"} and tco.clean_path("jellyfin-1", "e11") is not None
    # Gone from the server too: forgotten
    EPS["jellyfin-1"] = []
    run()
    assert not tco._rows("jellyfin-1") and tco.clean_path("jellyfin-1", "e11") is None


def test_a_show_listed_again_doesnt_get_its_overlays_twice():
    setup()
    original = dict(ON_SERVER)
    run()
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET library_id = '9'")   # briefly in another library
        c.commit()
    run()
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET library_id = '5'")
        c.commit()
    EPS["jellyfin-1"][0]["stamp"] += "x"                    # makes the run download it
    UPLOADS.clear()
    counts, _ = run("apply", force=True)
    assert tco._read_clean("jellyfin-1", "e11") == original["e11"], counts   # still the server's own image


def test_episode_gone_drops_its_record():
    setup()
    run()
    EPS["jellyfin-1"].pop()
    run()
    assert set(tco._rows("jellyfin-1")) == {"e11"} and tco.clean_path("jellyfin-1", "e12") is None


def test_overlay_refresh_run_does_the_title_cards():
    setup()
    stats = overlay_refresh.run_group("g-tv", apply=True)
    assert stats["cards"]["updated"] == 2, stats
    status = overlay_refresh.get_status("g-tv")
    assert status["cards"]["updated"] == 2
    assert {i["title"] for i in status["items"]} == {"The Blacklist S01E01", "The Blacklist S01E02"}
    # A run for a few posters only (Re-send) leaves the cards alone
    UPLOADS.clear()
    stats = overlay_refresh.run_group("g-tv", apply=True, only_keys=["x"], force=True)
    assert "cards" not in stats and not UPLOADS
    # Picked title cards are done on their own (the others aren't touched)
    stats = overlay_refresh.run_group("g-tv", apply=True, only_keys=["card:jellyfin-1:show-1:e12"], force=True)
    assert stats["cards"]["updated"] == 1 and [k for k, _ in UPLOADS] == ["e12"], (stats, UPLOADS)


def test_new_episode_webhook_draws_on_its_card():
    setup()
    run()
    UPLOADS.clear()
    EPS["jellyfin-1"].append({"key": "e13", "season": 1, "episode": 3, "title": "Wujing", "stamp": "a3",
                              "season_key": "s1"})
    ON_SERVER["e13"] = img((90, 90, 90))
    started = []
    tco._schedule = lambda tmdb_id, delay, retry: started.append((tmdb_id, delay, retry))
    tc.on_new_show_episodes(tvdb_id=266189)
    assert started == [(46952, 120.0, True)], started
    tco.run_for_shows({46952})
    assert [k for k, _ in UPLOADS] == ["e13"], UPLOADS


def test_artwork_plan_round_trip():
    g = dict(GROUP)
    plan = art_plan.from_legacy(g, {})
    tcard = plan["titlecard"]
    assert tcard["source"] == "server" and tcard["overlays"] and tcard["overlayPresetId"] == "cardp"
    after = {"id": "g-tv", "mediaType": "tv", "members": []}
    art_plan.apply(after, {}, plan)
    assert after["titleCardOverlayPresetId"] == "cardp"
    assert tco.group_setting(after) == ["cardp"]
    plan["titlecard"]["overlays"] = False
    art_plan.apply(after, {}, plan)
    assert after["titleCardOverlayPresetId"] is None and tco.group_setting(after) is None
    # No preset picked is off too
    plan["titlecard"].update(overlays=True, overlayPresetId=None)
    art_plan.apply(after, {}, plan)
    assert after["titleCardOverlayPresetId"] is None
    # With MediUX posters, title cards come from MediUX: no overlays on them,
    # and the stored choice is kept for a switch back
    plan = art_plan.from_legacy(dict(GROUP, posterModeDefault="mediux"), {})
    after = {"id": "g-tv", "mediaType": "tv", "members": [], "titleCardOverlayPresetId": "cardp"}
    art_plan.apply(after, {}, plan)
    assert after["titleCardOverlayPresetId"] == "cardp" and tco.group_setting(after) is None
    after["posterModeDefault"] = "overlay_only"
    assert tco.group_setting(after) == ["cardp"]


def test_preset_overlays_change_the_cards():
    setup()
    run()
    UPLOADS.clear()
    db.save_overlay_config("ov2", "Second", [dict(BADGE, position_x=0.6, position_y=0.6)])
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": ["ov1", "ov2"], "overlay_config_ids_below": []})
    counts, _ = run()
    assert counts["updated"] == 2, counts
    assert tco._rows("jellyfin-1")["e11"]["preset_id"] == "cardp"
    # The preset's overlays taken off: the server's own images go back
    original = {k: tco._read_clean("jellyfin-1", k) for k in ("e11", "e12")}
    UPLOADS.clear()
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": [], "overlay_config_ids_below": []})
    counts, _ = run()
    assert dict(UPLOADS) == original, counts


def test_a_rule_picks_its_own_title_card_preset():
    setup(group=dict(GROUP, titleCardOverlayPresetId=None,
                     posterModeRules=[{"source": "plex_label", "value": "cards", "mode": "library",
                                       "pieces": {"titlecard": {"send": False, "overlayPresetId": "rulep"}}}]))
    db.save_overlay_config("ov2", "Rule badge", [dict(BADGE, text="Rule {episode_code}")])
    db.save_preset("titlecard", "rulep", "Rule overlays", {"overlay_config_ids": ["ov2"], "overlay_config_ids_below": []})
    assert tco.group_setting(db.get_ui_settings()["libraryGroups"][0]) == ["rulep"]
    piece_plan.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                         "cards": False, "card_preset_id": None, "card_overlay_preset_id": "rulep"}
    counts, items = run()
    assert counts["updated"] == 2 and tco._rows("jellyfin-1")["e11"]["preset_id"] == "rulep", counts
    assert "Rule S01E01" in " ".join(items[0]["overlay"]), items[0]   # the rule preset's overlay
    # A rule that turns title cards off (no overlay preset): the overlays come off
    piece_plan.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                         "cards": False, "card_preset_id": None, "card_overlay_preset_id": None}
    UPLOADS.clear()
    counts, _ = run()
    assert len(UPLOADS) == 2 and not tco._rows("jellyfin-1")["e11"]["fingerprint"], counts
    # A rule that sends Simposter's own title cards: no overlays either
    piece_plan.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                         "cards": True, "card_preset_id": "x"}
    assert tco.show_preset({"server_id": "jellyfin-1", "rating_key": "show-1", "library_id": "5"},
                           db.get_ui_settings()["libraryGroups"][0]) is None


def test_a_plan_that_cant_be_read_leaves_the_show_alone():
    setup()
    run()
    UPLOADS.clear()
    save_overlay([dict(BADGE, position_x=0.5)])

    def broken(*a, **k):
        raise RuntimeError("rules unreadable")
    piece_plan.extras = broken
    counts, items = run()
    assert not UPLOADS and counts["failed"] == 1, counts
    assert "left as they are" in items[0]["reason"], items


def test_refresh_offers_after_an_overlay_or_preset_save():
    from backend.api import overlay_refresh as api
    setup()
    run()
    found = api.api_overlay_refresh_by_overlay("ov1")
    assert found["total_cards"] == 1 and len(found["groups"][0]["keys"]) == 2, found
    g = found["groups"][0]
    assert g["items"][0]["title"] == "The Blacklist" and g["items"][0]["kind"] == "card", g
    assert g["card_presets"] == ["Card overlays"] and g["group_name"] == "TV", g
    assert api.api_overlay_refresh_by_overlay("nope")["total"] == 0
    req = api.PresetRefreshRequest(template_id="titlecard", preset_id="cardp", old={})
    got = api.api_overlay_refresh_by_preset(req)
    assert got["total_matching"] == 1 and len(got["groups"][0]["matching"]["keys"]) == 2, got
    # Saving the overlay and refreshing redraws the cards
    UPLOADS.clear()
    save_overlay([dict(BADGE, position_x=0.5)])
    overlay_refresh.run_group("g-tv", apply=True, only_keys=found["groups"][0]["keys"])
    assert sorted(k for k, _ in UPLOADS) == ["e11", "e12"], UPLOADS


def test_refresh_offer_never_shows_a_groups_internal_id():
    from backend.api import overlay_refresh as api
    setup(dict(GROUP, name="", members=[{"serverId": "jellyfin-1", "libraryId": "5", "libraryName": "TV Shows"}]))
    run()
    assert api.api_overlay_refresh_by_overlay("ov1")["groups"][0]["group_name"] == "TV Shows"
    setup(dict(GROUP, name=""))
    run()
    assert api.api_overlay_refresh_by_overlay("ov1")["groups"][0]["group_name"] != "g-tv"


def test_a_run_can_do_posters_or_title_cards_only():
    setup()
    run()
    UPLOADS.clear()
    stats = overlay_refresh.run_group("g-tv", apply=True, force=True, scope="posters")
    assert not UPLOADS and "cards" not in stats and stats["scope"] == "posters", stats
    stats = overlay_refresh.run_group("g-tv", apply=True, force=True, scope="cards")
    assert sorted(k for k, _ in UPLOADS) == ["e11", "e12"] and stats["checked"] == 0, (UPLOADS, stats)
    assert stats["cards"]["updated"] == 2 and stats["scope"] == "cards", stats


def test_card_keys_are_read_back():
    assert tco.parse_keys(["card:jellyfin-1:show-1:e11", "jellyfin-1:5:", "card:bad"]) == {("jellyfin-1", "show-1"): {"e11"}}


def test_overlay_shape_is_kept_for_the_editor():
    from backend.api import overlay_config, overlay_share
    from backend.schemas import OverlayConfigSaveRequest
    overlay_config.api_save_overlay_config(OverlayConfigSaveRequest(id="c1", name="Card", elements=[BADGE], shape="card"))
    assert db.get_overlay_config("c1")["shape"] == "card"
    # Saving without a shape (a Kometa re-import, a live file) keeps it
    db.save_overlay_config("c1", "Card", [BADGE])
    assert db.get_overlay_config("c1")["shape"] == "card"
    assert [c["shape"] for c in db.get_all_overlay_configs() if c["id"] == "c1"] == ["card"]
    db.save_overlay_config("c2", "Poster", [BADGE])
    assert db.get_overlay_config("c2")["shape"] == "poster"
    overlay_config.api_save_overlay_config(OverlayConfigSaveRequest(id="c1", name="Card", elements=[BADGE], shape="poster"))
    assert db.get_overlay_config("c1")["shape"] == "poster"
    # A shared file carries it
    got = overlay_share._normalize_overlays({"overlays": [{"id": "c3", "name": "x", "elements": [], "shape": "card"}]})
    assert got[0]["shape"] == "card"


def test_the_editor_previews_on_a_real_episode():
    from fastapi import HTTPException
    from backend.api import overlay_config
    setup(eps=[
        {"key": "e00", "season": 0, "episode": 1, "title": "Special", "stamp": "z", "season_key": "s0"},
        {"key": "e12", "season": 1, "episode": 2, "title": "The Freelancer", "stamp": "a2", "season_key": "s1"},
        {"key": "e11", "season": 1, "episode": 1, "title": "Pilot", "stamp": "a1", "season_key": "s1"},
    ])
    ON_SERVER["e11"] = img((20, 60, 120))
    eps = overlay_config.api_overlay_preview_episodes("jellyfin-1", "show-1")["episodes"]
    # In order, specials last, with what the picker shows
    assert [(e["season"], e["episode"], e["title"]) for e in eps] == [(1, 1, "Pilot"), (1, 2, "The Freelancer"), (0, 1, "Special")]
    original = ON_SERVER["e11"]
    res = overlay_config.api_overlay_preview_episode_image("jellyfin-1", "e11")
    assert res.body == original and res.media_type == "image/jpeg"
    # Once Simposter has drawn on it, the preview starts from the server's own image, not ours
    run()
    assert ON_SERVER["e11"] != original
    assert overlay_config.api_overlay_preview_episode_image("jellyfin-1", "e11").body == original
    try:
        overlay_config.api_overlay_preview_episode_image("jellyfin-1", "nope")
        raise AssertionError("expected a 404")
    except HTTPException as e:
        assert e.status_code == 404
    # A server that takes no title cards lists nothing
    mf._server_type = lambda sid: "kometa"
    try:
        overlay_config.api_overlay_preview_episodes("jellyfin-1", "show-1")
        raise AssertionError("expected a 502")
    except HTTPException as e:
        assert e.status_code == 502


def test_a_full_size_frame_covers_the_whole_card():
    from pathlib import Path
    from backend.config import settings
    setup()
    frame = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    for box in ((0, 0, 1920, 20), (0, 1060, 1920, 1080), (0, 0, 20, 1080), (1900, 0, 1920, 1080)):
        frame.paste((240, 0, 0, 255), box)
    folder = Path(settings.CONFIG_DIR) / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    frame.save(folder / "frame.png")
    db.save_overlay_asset("frame", "Frame", "assets/frame.png", "png", 1920, 1080)
    save_overlay([{"type": "full_cover_image", "asset_id": "frame"}])
    card = tco.render(img((20, 60, 120)), {"overlay_config_ids": ["ov1"], "overlay_config_ids_below": [], "metadata": {}},
                      tco.TEMPLATE)
    w, h = Image.open(io.BytesIO(card)).size
    for xy in ((2, 2), (w - 3, h - 3), (w // 2, 3), (3, h // 2), (w - 3, h // 2), (w // 2, h - 3)):
        r, g, b = pixel(card, xy)
        assert r > 200 and g < 40 and b < 40, (xy, (r, g, b))   # the frame reaches every edge
    assert pixel(card, (w // 2, h // 2))[2] > 100                 # the middle stays see-through



# --- pr-116 edits: Maintainerr episode collections, designed cards ---------

def _maintainerr(rows):
    from backend import maintainerr_client as mc, maintainerr_data as md
    mc.is_configured = lambda: True
    md.ensure_fresh = lambda background=True: None
    with db.get_db() as c:
        c.execute("DELETE FROM maintainerr_items")
        c.executemany("INSERT INTO maintainerr_items (media_type, media_server_id, tmdb_id, tvdb_id, collection_name, "
                      "deletion_date, media_server_type) VALUES (?, ?, ?, ?, ?, ?, 'jellyfin')", rows)
        c.commit()


LEAVING = dict(BADGE, text="Leaving {leaving_date}",
               conditions=[{"field": "maintainerr_collection", "op": "contains", "value": "Episodes Leaving"}])


def test_an_episode_in_a_maintainerr_episode_collection_gets_its_own_date():
    from backend import maintainerr_data as md
    assert "episode" in md.TYPES
    setup()
    _maintainerr([("episode", "e12", 46952, 266189, "Episodes Leaving Plex", "2027-01-20T10:00:00.000Z")])
    save_overlay([LEAVING])
    counts, items = run()
    assert [k for k, _ in UPLOADS] == ["e12"], (UPLOADS, counts)   # only the episode in the collection
    assert "Leaving Jan 20" in " ".join(items[0]["overlay"]), items
    # An episode id is never matched as a show or season
    assert md.lookup("e12", 46952, 266189, "tv") is None
    assert md.lookup_episode("e12", "plex") is None                # another server type's id


def _designed(ep_key="e11", preset="cardp"):
    ep = next(e for e in EPS["jellyfin-1"] if e["key"] == ep_key)
    c = {"type": "jellyfin", "server_id": "jellyfin-1", "rating_key": "show-1", "title": "The Blacklist", "year": 2013}
    base = img((200, 200, 200))
    opts = (db.get_preset("titlecard", preset) or {}).get("options") or {}
    tc._send_designed(c, ep, base, opts, preset, "g-tv", 46952, 266189, {})
    return base


def test_a_designed_card_gets_its_presets_overlays():
    setup(dict(GROUP, titleCardOverlayPresetId=None))
    base = _designed()
    sent = ON_SERVER["e11"]
    assert pixel(sent, (165, 115)) != pixel(base, (165, 115))     # the badge is drawn
    assert tco._read_clean("jellyfin-1", "e11") == base             # the card as designed is kept
    row = tco._rows("jellyfin-1")["e11"]
    assert row["template_id"] == tco.DESIGNED and row["preset_id"] == "cardp" and "S01E01" in str(row["summary"])
    assert "e11" in tc._sent_rows("jellyfin-1")                     # still Simposter's own card
    # Another card of its own drops the overlay record
    tc._send("jellyfin", "jellyfin-1", "e11", img((1, 2, 3)), "made")
    assert "e11" not in tco._rows("jellyfin-1")


def test_a_designed_card_follows_its_episodes_maintainerr_collection():
    setup(dict(GROUP, titleCardOverlayPresetId=None))
    save_overlay([LEAVING])
    _maintainerr([])
    base = _designed()
    assert ON_SERVER["e11"] == base                                 # nothing applies yet
    UPLOADS.clear()
    counts, _ = run()
    assert not UPLOADS and counts["unchanged"] == 1, counts          # e12 (the server's card) is left alone
    # The episode joins "Episodes Leaving Plex": the next run draws on the card as designed
    _maintainerr([("episode", "e11", 46952, 266189, "Episodes Leaving Plex", "2027-01-20T10:00:00.000Z")])
    counts, items = run()
    assert counts["updated"] == 1 and [k for k, _ in UPLOADS] == ["e11"], (counts, items)
    assert "Leaving Jan 20" in " ".join(items[0]["overlay"])
    assert tco._read_clean("jellyfin-1", "e11") == base
    assert tco._rows("jellyfin-1")["e11"]["template_id"] == tco.DESIGNED
    # It leaves the collection: the card goes back to the design
    _maintainerr([])
    UPLOADS.clear()
    counts, _ = run()
    assert counts["updated"] == 1 and ON_SERVER["e11"] == base, counts
    assert any(p["group_id"] == "g-tv" for p in tco.by_preset("cardp"))   # offered on a preset save


def _replace_on_server(key, data):
    """Another image on the server, as after a metadata refresh."""
    ON_SERVER[key] = data
    for e in EPS["jellyfin-1"]:
        if e["key"] == key:
            e["stamp"] += "new"


def test_a_designed_card_replaced_on_the_server_is_the_servers_again():
    setup()
    _designed()
    still = img((200, 200, 40))
    _replace_on_server("e11", still)
    UPLOADS.clear()
    counts, items = run("check")
    assert not UPLOADS and "e11" in tc._sent_rows("jellyfin-1"), counts      # a check changes nothing
    assert {i["title"][-6:]: i["reason"] for i in items}["S01E01"] == "the image on the server changed"
    counts, items = run()
    assert "e11" in [k for k, _ in UPLOADS] and counts["failed"] == 0, (counts, items)
    assert tco._read_clean("jellyfin-1", "e11") == still                     # drawn on the new image
    assert pixel(ON_SERVER["e11"], (1500, 900))[2] < 100        # the still, not the design
    assert tco._rows("jellyfin-1")["e11"]["template_id"] != tco.DESIGNED
    assert "e11" not in tc._sent_rows("jellyfin-1")
    UPLOADS.clear()
    counts, _ = run()
    assert not UPLOADS and counts["unchanged"] == 2, counts
    counts, _ = run(force=True)                                              # from now on that's the still too
    assert tco._read_clean("jellyfin-1", "e11") == still and pixel(ON_SERVER["e11"], (1500, 900))[2] < 100


def test_a_card_made_without_overlays_and_replaced_gets_them():
    setup()
    made = img((1, 2, 3))
    tc._send("jellyfin", "jellyfin-1", "e11", made, "made")
    counts, _ = run()
    assert ON_SERVER["e11"] == made                                          # still Simposter's card: left alone
    still = img((200, 200, 40))
    _replace_on_server("e11", still)
    run()
    assert tco._read_clean("jellyfin-1", "e11") == still and ON_SERVER["e11"] != still


def test_resend_all_sends_the_designed_card_again():
    setup()
    base = _designed()
    _replace_on_server("e11", img((200, 200, 40)))
    counts, _ = run(force=True)
    assert tco._read_clean("jellyfin-1", "e11") == base and "e11" in tc._sent_rows("jellyfin-1"), counts
    assert pixel(ON_SERVER["e11"], (1500, 900))[2] > 150        # the design again


def test_a_reencoded_designed_card_is_still_simposters():
    setup()
    base = _designed()
    _replace_on_server("e11", img_reencoded(ON_SERVER["e11"]))
    run()
    assert tco._read_clean("jellyfin-1", "e11") == base and "e11" in tc._sent_rows("jellyfin-1")
    DOWNLOADS.clear()
    run()
    assert "e11" not in DOWNLOADS                                            # looked at once


def test_a_replaced_designed_card_stays_as_it_is_without_server_card_overlays():
    setup(dict(GROUP, titleCardOverlayPresetId=None))
    _designed()
    still = img((200, 200, 40))
    _replace_on_server("e11", still)
    run()
    assert ON_SERVER["e11"] == still and "e11" in tc._sent_rows("jellyfin-1")


def test_turning_server_card_overlays_off_keeps_designed_cards():
    setup()
    run()                                    # e11 and e12: the server's cards with overlays
    base = _designed("e11")                  # then e11 gets a designed card
    designed = ON_SERVER["e11"]
    UPLOADS.clear()
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["titleCardOverlayPresetId"] = None
    db.save_ui_settings(ui)
    counts, _ = run()
    assert [k for k, _ in UPLOADS] == ["e12"], (UPLOADS, counts)   # only the server's card is put back
    assert ON_SERVER["e11"] == designed and tco._rows("jellyfin-1")["e11"]["template_id"] == tco.DESIGNED
    assert tco._read_clean("jellyfin-1", "e11") == base


def test_the_designer_preview_uses_the_episodes_values():
    setup()
    _maintainerr([("episode", "e12", 46952, 266189, "Episodes Leaving Plex", "2027-01-20T10:00:00.000Z")])
    meta = tco.design_metadata(46952, 1, 2, "jellyfin-1")
    assert meta["episode_rating_key"] == "e12" and meta["episode_code"] == "S01E02", meta
    assert tco.design_metadata(46952, 9, 9) == {}



# --- overnight review fixes -------------------------------------------------

def test_a_failed_episode_fetch_keeps_maintainerrs_episode_collections():
    from backend import maintainerr_client as mc, maintainerr_data as md
    setup()
    _maintainerr([("episode", "e12", 46952, 266189, "Episodes Leaving Plex", "2027-01-20T10:00:00.000Z")])

    def fetch(type_id, *a, **k):
        if type_id == "episode":
            raise mc.MaintainerrError("timed out")
        return []
    mc.fetch_overlay_data = fetch
    assert md.sync(force=True)
    assert md.lookup_episode("e12", "jellyfin"), "the last episode rows are kept"


def test_a_show_whose_mode_cant_be_read_is_left_alone():
    from backend import poster_mode as pm
    setup()

    def broken(*a, strict=False, **k):
        if strict:
            raise RuntimeError("database locked")
        return ("full", "")
    pm.effective_for_item = broken
    counts, items = run()
    assert not UPLOADS and counts["failed"] == 1, counts
    assert "artwork plan" in items[0]["reason"]


def test_a_card_sent_with_unsaved_overlays_is_kept_as_sent():
    setup(dict(GROUP, titleCardOverlayPresetId=None))
    db.save_overlay_config("ov2", "Other", [dict(BADGE, position_x=0.5)])
    ep = EPS["jellyfin-1"][0]
    c = {"type": "jellyfin", "server_id": "jellyfin-1", "rating_key": "show-1", "title": "The Blacklist", "year": 2013}
    tc._send_designed(c, ep, img((200, 200, 200)), {"overlay_config_ids": ["ov2"]}, "cardp", "g-tv",
                      46952, 266189, {})
    assert tco._rows("jellyfin-1")["e11"]["preset_id"] is None     # not the preset's saved list
    sent = ON_SERVER["e11"]
    UPLOADS.clear()
    counts, _ = run()
    assert not UPLOADS and ON_SERVER["e11"] == sent, counts       # a refresh doesn't swap its overlays


def test_a_mediux_group_keeps_its_stored_title_card_overlay_choice():
    g = dict(GROUP, posterModeDefault="mediux")
    assert tco.library_preset(g) is None and tco.group_setting(g) is None
    grp, _ = art_plan.to_legacy(art_plan.from_legacy(g, {}))
    assert "titleCardOverlayPresetId" not in grp


# --- MediUX title cards with overlays (pr-116 edits) -------------------------

MX_GROUP = dict(GROUP, titleCardOverlayPresetId=None, posterModeDefault="mediux", mediuxCardOverlayPresetId="cardp")
SHOW = ("jellyfin-1", "show-1", "5", 46952, 266189)


def _mx_setup(group=None):
    setup(dict(group or MX_GROUP))
    poster_mode.effective_for_item = lambda *a, **k: ("mediux", "")
    piece_plan.title_rule = lambda *a, **k: None
    db.save_overlay_config("ov2", "Rule badge", [dict(BADGE, text="Rule {episode_code}", position_x=0.6, position_y=0.6)])
    db.save_preset("titlecard", "rulep", "Rule overlays", {"overlay_config_ids": ["ov2"], "overlay_config_ids_below": []})
    return db.get_ui_settings()["libraryGroups"][0]


def _set_card(preset, ep_key="e11"):
    ep = next(e for e in EPS["jellyfin-1"] if e["key"] == ep_key)
    c = {"type": "jellyfin", "server_id": "jellyfin-1", "rating_key": "show-1", "title": "The Blacklist", "year": 2013}
    base = img((200, 200, 200))
    tc._send_set(c, ep, base, preset, "g-tv", 46952, 266189, {})
    return base


def test_mediux_card_overlays_come_from_the_pick_then_the_rule_then_the_library():
    g = _mx_setup()
    assert tco.mediux_card_preset(g, *SHOW) == "cardp"                       # the library's
    assert "cardp" in (tco.group_setting(g) or [])
    assert tco.mediux_card_preset(dict(g, posterModeDefault="full"), *SHOW) is None   # not a MediUX library
    piece_plan.title_rule = lambda *a, **k: {"mode": "mediux_overlay", "cardOverlayPresetId": "rulep"}
    assert tco.mediux_card_preset(g, *SHOW) == "rulep"                       # a MediUX rule's own
    piece_plan.title_rule = lambda *a, **k: {"mode": "library", "cardOverlayPresetId": "rulep"}
    assert tco.mediux_card_preset(g, *SHOW) == "cardp"                       # only MediUX rules count
    piece_plan.title_rule = lambda *a, **k: None
    tco.set_mediux_choice(g, "tmdb:46952", None, *SHOW)                       # picked "none" in the title window
    assert tco.mediux_choice("g-tv", "tmdb:46952") == (True, None)
    assert tco.mediux_card_preset(g, *SHOW) is None
    tco.set_mediux_choice(g, "tmdb:46952", "cardp", *SHOW)                    # the same as the library: not kept
    assert tco.mediux_choice("g-tv", "tmdb:46952") == (False, None)
    db.save_preset("titlecard", "bare", "No overlays", {"overlay_config_ids": [], "overlay_config_ids_below": []})
    assert tco.mediux_card_preset(dict(g, mediuxCardOverlayPresetId="bare"), *SHOW) is None


def test_a_mediux_card_with_overlays_is_kept_current_and_can_be_turned_off():
    g = _mx_setup()
    base = _set_card("cardp")
    sent = ON_SERVER["e11"]
    assert pixel(sent, (165, 115)) != pixel(base, (165, 115))                 # the badge is drawn
    row = tco._rows("jellyfin-1")["e11"]
    assert row["template_id"] == tco.DESIGNED and row["preset_id"] == "cardp"
    assert tc._sent_rows("jellyfin-1")["e11"]["origin"] == "set"            # still the creator's card
    UPLOADS.clear()
    counts, _ = run()
    assert not [k for k, _ in UPLOADS if k == "e11"], (UPLOADS, counts)      # nothing changed
    # The library picks another preset: the card is drawn again on the creator's card
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["mediuxCardOverlayPresetId"] = "rulep"
    db.save_ui_settings(ui)
    counts, items = run()
    assert [k for k, _ in UPLOADS] == ["e11"] and tco._rows("jellyfin-1")["e11"]["preset_id"] == "rulep", counts
    assert "Rule S01E01" in " ".join(items[0]["overlay"]) and items[0]["reason"] == "another overlay design"
    assert tco._read_clean("jellyfin-1", "e11") == base
    # Overlays turned off: the creator's card goes back, still followed
    ui["libraryGroups"][0]["mediuxCardOverlayPresetId"] = None
    db.save_ui_settings(ui)
    UPLOADS.clear()
    counts, _ = run()
    assert ON_SERVER["e11"] == base and "e11" not in tco._rows("jellyfin-1"), counts
    assert tc._sent_rows("jellyfin-1")["e11"]["origin"] == "set"


def test_a_mediux_card_sent_before_gets_the_overlays_on_the_next_run():
    g = _mx_setup(dict(MX_GROUP, mediuxCardOverlayPresetId=None))
    base = _set_card(None)
    assert ON_SERVER["e11"] == base and "e11" not in tco._rows("jellyfin-1")
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["mediuxCardOverlayPresetId"] = "cardp"
    db.save_ui_settings(ui)
    counts, items = run("check")
    assert counts["changed"] == 1 and not UPLOADS[1:], counts               # check sends nothing
    UPLOADS.clear()
    counts, _ = run()
    assert [k for k, _ in UPLOADS] == ["e11"] and tco._rows("jellyfin-1")["e11"]["template_id"] == tco.DESIGNED
    assert tco._read_clean("jellyfin-1", "e11") == base
    assert pixel(ON_SERVER["e11"], (165, 115)) != pixel(base, (165, 115))
    # e12 is the server's own card in a MediUX library: left alone
    assert "e12" not in tco._rows("jellyfin-1")


def test_a_mediux_card_changed_on_the_server_isnt_adopted():
    _mx_setup(dict(MX_GROUP, mediuxCardOverlayPresetId=None))
    _set_card(None)
    ON_SERVER["e11"] = img((5, 5, 5))                                         # someone else's image now
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["mediuxCardOverlayPresetId"] = "cardp"
    db.save_ui_settings(ui)
    UPLOADS.clear()
    run()
    assert not UPLOADS and "e11" not in tco._rows("jellyfin-1"), UPLOADS


def test_mediux_card_overlays_in_the_artwork_plan_and_rules():
    from backend.schemas import LibraryGroup, PosterModeRule
    plan = art_plan.from_legacy(dict(MX_GROUP), {})
    assert plan["titlecard"]["source"] == "mediux" and plan["titlecard"]["mediuxOverlayPresetId"] == "cardp"
    grp, _ = art_plan.to_legacy(plan)
    assert grp.get("mediuxCardOverlayPresetId") == "cardp"
    plan["titlecard"]["mediuxOverlayPresetId"] = None
    grp, _ = art_plan.to_legacy(plan)
    assert grp.get("mediuxCardOverlayPresetId") is None
    r = PosterModeRule(source="plex_label", value="x", mode="mediux_overlay", overlayTemplateId="uniformlogo",
                       overlayPresetId="p1", cardOverlayPresetId="cardp")
    assert r.cardOverlayPresetId == "cardp" and r.overlayPresetId == "p1"
    assert "mediuxCardOverlayPresetId" in LibraryGroup.model_fields


def test_the_refresh_button_on_the_servers_own_card():
    setup()
    read = []
    tc.current_thumb = lambda sid, key, refresh=False: read.append((sid, key, refresh))
    r = tc.refresh_one("jellyfin-1", "5", 46952, 266189, 1, 1)
    assert r["action"] == "reread" and "checked its overlays" in r["text"], r
    assert read == [("jellyfin-1", "e11", True)]
    assert [k for k, _ in UPLOADS] == ["e11"], UPLOADS                       # only this episode's overlays drawn
    r = tc.refresh_one("jellyfin-1", "5", 46952, 266189, 9, 9)
    assert r["action"] == "none" and "None of your servers" in r["text"], r
    # Without overlays on the library's title cards: only read again
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["titleCardOverlayPresetId"] = None
    db.save_ui_settings(ui)
    r = tc.refresh_one("jellyfin-1", "5", 46952, 266189, 1, 2)
    assert r["action"] == "reread" and r["text"] == "Read the card on your server again.", r


def test_mediux_title_cards_with_a_simposter_design_poster():
    """Title cards From MediUX with any poster choice: the plan keeps it, and
    its overlay preset is the library's MediUX card overlay preset."""
    g = dict(GROUP, titleCardOverlayPresetId=None, posterModeDefault=None, autoSendTitleCards=False)
    plan = art_plan.from_legacy(dict(g), {})
    assert plan["titlecard"]["source"] != "mediux"
    plan["titlecard"].update(source="mediux", auto=True, waiting="design", presetId="cardp",
                             mediuxOverlayPresetId="cardp")
    grp, _ = art_plan.to_legacy(plan)
    assert grp["titleCardSource"] == "mediux" and grp["autoSendTitleCards"] is True
    assert grp["cardFallbackPresetId"] == "cardp" and grp["mediuxCardOverlayPresetId"] == "cardp"
    assert grp["posterModeDefault"] in (None, "full")
    after = dict(g, **grp)
    back = art_plan.from_legacy(after, {})
    assert back["poster"]["source"] == "design"
    assert back["titlecard"]["source"] == "mediux" and back["titlecard"]["auto"] is True
    assert back["titlecard"]["waiting"] == "design" and back["titlecard"]["mediuxOverlayPresetId"] == "cardp"
    assert tco.mediux_library_preset(after) == "cardp"
    # Back to Simposter design title cards: the MediUX choice goes.
    back["titlecard"].update(source="design")
    grp, _ = art_plan.to_legacy(back)
    assert grp["titleCardSource"] is None
    assert tco.mediux_library_preset(dict(after, **grp)) is None


def test_rule_from_mediux_title_cards_pick_their_overlays():
    """pr-116 edits: a rule's Title cards: From MediUX names the overlays for
    the show's MediUX cards ("none" for none; unset: the library's)."""
    keep = piece_plan.title_rule
    g = {"id": "g", "mediaType": "tv", "posterModeDefault": "full", "titleCardSource": "mediux",
         "mediuxCardOverlayPresetId": "lib",
         "posterModeRules": [{"value": "x", "mode": "library",
                              "pieces": {"titlecard": {"send": True, "source": "mediux",
                                                       "mediuxOverlayPresetId": "rp"}}}]}
    piece = {"send": True, "source": "mediux", "mediuxOverlayPresetId": "rp"}
    try:
        piece_plan.title_rule = lambda *a, **k: {"mode": "library", "pieces": {"titlecard": piece}}
        assert tco._rule_or_library(g, "plex-1", "1", "2") == "rp"
        piece["mediuxOverlayPresetId"] = "none"
        assert tco._rule_or_library(g, "plex-1", "1", "2") is None
        piece.pop("mediuxOverlayPresetId")
        assert tco._rule_or_library(g, "plex-1", "1", "2") == "lib"
        assert "rp" in tco.mediux_presets(g)
    finally:
        piece_plan.title_rule = keep


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
