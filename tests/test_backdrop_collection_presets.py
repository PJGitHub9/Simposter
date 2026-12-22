"""v1.9.161: Backdrop presets (a title's backdrop drawn on the 16:9 canvas and
sent to every server) and Collection presets (saved looks for Simposter-type
collection posters, kept apart from the poster presets)."""
import inspect

import _harness
from _harness import db
from PIL import Image
from backend import art_plan, auto_extras, batch_art
from backend.api import presets as presets_api
from backend.templates import TEMPLATES, get_renderer, list_templates
from backend.templates.canvas import for_template, resolve_canvas_size


def test_templates_are_registered():
    assert "backdrop" in TEMPLATES and "collection" in TEMPLATES
    names = [t["id"] for g in list_templates()["groups"] for t in g["templates"]]
    assert "collection" in names


def test_backdrop_renders_on_the_16x9_canvas():
    opts = for_template("backdrop", {"poster_zoom": 1.0})
    assert opts["canvas_mode"] == "thumb" and opts["canvas_native"] is True
    assert resolve_canvas_size(opts) == (2000, 1125)
    img = get_renderer("backdrop")(Image.new("RGB", (1920, 1080), (20, 40, 60)), None, dict(presets_api.BACKDROP_DEFAULTS))
    assert img.size == (2000, 1125), img.size


def test_collection_renders_like_a_poster():
    img = get_renderer("collection")(Image.new("RGB", (1000, 1500), (60, 40, 20)), None, {"poster_zoom": 1.0})
    assert img.size == (2000, 3000), img.size


def test_poster_pickers_leave_them_out():
    db.save_preset("uniformlogo", "p1", "Poster one", {"logo_mode": "first"}, None)
    db.save_preset("backdrop", "b1", "Dark", dict(presets_api.BACKDROP_DEFAULTS), None)
    db.save_preset("collection", "c1", "Coll", {"logo_mode": "first"}, None)
    plain = presets_api.api_presets()
    assert "uniformlogo" in plain and "backdrop" not in plain and "collection" not in plain
    full = presets_api.api_presets(include_thumb=True)
    assert "backdrop" in full and "collection" in full


def test_new_backdrop_preset_is_the_plain_backdrop():
    out = presets_api.api_backdrop_preset_new(presets_api.BackdropPresetCreateRequest(name="Plain"))
    assert out["template_id"] == "backdrop"
    saved = db.get_preset("backdrop", out["preset_id"])
    assert saved["options"]["logo_mode"] == "none" and saved["options"]["canvas_native"] is True


def test_new_collection_preset_copies_a_poster_preset():
    db.save_preset("uniformlogo", "pp", "Poster", {"logo_mode": "first", "fade_height_ratio": 0.3,
                                                    "fallbackPosterAction": "skip"}, {"custom_text": "{season}"})
    out = presets_api.api_collection_preset_new(presets_api.CollectionPresetCreateRequest(
        name="Franchises", from_template_id="uniformlogo", from_preset_id="pp"))
    saved = db.get_preset("collection", out["preset_id"])
    assert saved["options"]["fade_height_ratio"] == 0.3
    assert "fallbackPosterAction" not in saved["options"]
    assert not saved.get("season_options")
    # The poster preset is left as it was.
    assert db.get_preset("uniformlogo", "pp")["options"]["fallbackPosterAction"] == "skip"


def test_art_plan_keeps_the_backdrop_preset():
    group = {"id": "g", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "1"}],
             "autoSendBackdrop": True, "autoBackdropPresetId": "b1"}
    plan = art_plan.normalize(art_plan.from_legacy(group, {}))
    # v1.9.163: shown like thumb art, as Simposter design with its preset.
    assert plan["backdrop"]["source"] == "design" and plan["backdrop"]["presetId"] == "b1"
    grp, _auto = art_plan.to_legacy(plan)
    assert grp["autoBackdropPresetId"] == "b1" and grp["backdropSource"] is None and grp["autoSendBackdrop"] is True
    plan["backdrop"]["source"] = "tmdb"
    assert art_plan.to_legacy(plan)[0]["autoBackdropPresetId"] is None


def test_mediux_backdrop_can_wait_with_a_design():
    group = {"id": "g", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "1"}],
             "posterModeDefault": None, "autoSendBackdrop": True, "backdropSource": "mediux", "autoBackdropPresetId": "b1"}
    plan = art_plan.normalize(art_plan.from_legacy(group, {}))
    assert plan["backdrop"]["source"] == "mediux" and plan["backdrop"]["waiting"] == "design"
    grp = art_plan.to_legacy(plan)[0]
    assert grp["backdropSource"] == "mediux" and grp["backdropWaiting"] is None and grp["autoBackdropPresetId"] == "b1"
    plan["backdrop"]["waiting"] = "server"
    grp = art_plan.to_legacy(plan)[0]
    assert grp["backdropWaiting"] == "server" and grp["autoBackdropPresetId"] is None


def test_backdrop_preset_picks_its_kind_of_backdrop():
    items = [{"url": "https://x/a.jpg", "has_text": True}, {"url": "https://x/b.jpg", "has_text": False}]
    assert batch_art.pick_thumb_backdrop(items, "backdrop", {"backdrop_filter": "text"})["url"] == "https://x/a.jpg"
    assert batch_art.pick_thumb_backdrop(items, "backdrop", {})["url"] == "https://x/b.jpg"
    skip = batch_art.pick_thumb_backdrop(items[:1], "backdrop", {"fallbackBackdropAction": "skip"})
    assert skip["skip"] is True


def test_designed_backdrop_goes_to_every_copy():
    db.save_preset("backdrop", "b2", "Dark", dict(presets_api.BACKDROP_DEFAULTS), None)
    sent = []
    real_render, real_send = batch_art.render_thumb, batch_art._send_backdrop
    batch_art.render_thumb = lambda tpl, url, logo, opts, meta=None: (sent.append(("render", tpl, url, logo)) or b"JPEG")
    batch_art._send_backdrop = lambda copies, url, is_tv, title, quiet=False: (
        sent.append(("send", copies[0]["server_id"], url[:22])) or {"sent": [copies[0]["server_id"]], "errors": []})
    try:
        images = {"backdrops": [{"url": "https://x/b.jpg", "has_text": False}],
                  "logos": [{"url": "https://x/logo.png"}]}
        copies = [{"server_id": "plex-1", "rating_key": "1"}, {"server_id": "jellyfin-1", "rating_key": "j1"}]
        res = batch_art.send_designed_backdrop(copies, images, "b2", False, "Heat", 1995)
    finally:
        batch_art.render_thumb, batch_art._send_backdrop = real_render, real_send
    assert res["sent"] == ["plex-1", "jellyfin-1"], res
    # Rendered once (no overlays), with no logo (the plain backdrop's logo is off).
    assert sent[0] == ("render", "backdrop", "https://x/b.jpg", None)
    assert sent[1] == ("send", "plex-1", "data:image/jpeg;base64") and sent[2][1] == "jellyfin-1"


def test_send_extras_uses_the_backdrop_preset():
    src = inspect.getsource(batch_art.send_extras)
    assert 'getattr(req, "backdrop_preset_id", None)' in src and "send_designed_backdrop(" in src
    assert 'backdrop_preset_id=cfg.get("backdrop_preset_id")' in inspect.getsource(auto_extras.send_after)


def test_plain_backdrop_send_takes_data_urls():
    src = inspect.getsource(batch_art._send_backdrop)
    assert "art_data=url if is_data else None" in src and "image_data=url if is_data else None" in src


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
