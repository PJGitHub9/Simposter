"""v1.9.162: collection posters never get overlays (pj: "collections shouldn't
have overlays"), and Overlay Refresh never tracks or redraws them."""
import inspect

import _harness
from _harness import db
from PIL import Image
from backend import overlay_engine, overlay_refresh
from backend.api import media_server_send, plexsend, preview, save
from backend.api import presets as presets_api
from backend.templates.uniformlogo import render_uniform_logo


def _state(key, is_collection):
    return {"server_id": "plex-1", "rating_key": key, "season_index": None, "media_type": "movie",
            "library_id": "1", "template_id": "uniformlogo", "preset_id": None,
            "options": {"overlay_config_ids": ["ov1"]}, "summary": [], "signature": "s",
            "is_collection": is_collection}


def test_without_overlays_clears_every_list():
    out = overlay_engine.without_overlays({"overlay_config_ids": ["a"], "overlay_config_ids_below": ["a"],
                                           "overlay_config_id": "b", "fade_height_ratio": 0.2})
    assert out["overlay_config_ids"] == [] and out["overlay_config_ids_below"] == []
    assert "overlay_config_id" not in out and out["no_overlays"] is True and out["fade_height_ratio"] == 0.2


def test_renderer_skips_a_linked_overlay():
    calls = []
    import backend.templates.universal as universal
    real = universal.apply_overlay_config
    universal.apply_overlay_config = lambda canvas, *a, **k: (calls.append(a) or canvas)
    try:
        bg = Image.new("RGB", (1000, 1500), (40, 40, 40))
        render_uniform_logo(bg, None, overlay_engine.without_overlays({"preset_id": "p", "overlay_config_ids": ["x"]}))
        assert calls == [], calls
        render_uniform_logo(bg, None, {"preset_id": "p"})
        assert calls, "a poster still looks up its preset's overlays"
    finally:
        universal.apply_overlay_config = real


def test_record_send_never_tracks_a_collection():
    db.upsert_overlay_state(_state("c1", True))
    overlay_refresh.record_send("plex-1", "c1", template_id="uniformlogo",
                                options={"overlay_config_ids": ["ov1"]}, background_url="https://x/p.jpg",
                                logo_url=None, is_collection=True)
    assert not [s for s in db.get_all_overlay_states() if s["rating_key"] == "c1"]


def test_tracked_collections_are_dropped():
    db.upsert_overlay_state(_state("c2", True))
    db.upsert_overlay_state(_state("m1", False))
    overlay_refresh.prune_without_overlays()
    keys = {s["rating_key"] for s in db.get_all_overlay_states()}
    assert "c2" not in keys and "m1" in keys, keys
    assert "_is_collection_state(st)" in inspect.getsource(overlay_refresh)


def test_send_paths_strip_collection_overlays():
    assert "without_overlays(options)" in inspect.getsource(plexsend.api_plex_send)
    assert "without_overlays(render_options)" in inspect.getsource(preview)
    assert "without_overlays(render_options)" in inspect.getsource(save.api_save)
    assert "collection posters have no overlays" in inspect.getsource(media_server_send._editor_render_for_server)


def test_collection_presets_carry_no_overlays():
    db.save_preset("uniformlogo", "pp", "Poster", {"overlay_config_ids": ["ov1"], "overlay_config_ids_below": ["ov1"]}, None)
    out = presets_api.api_collection_preset_new(presets_api.CollectionPresetCreateRequest(
        name="Sets", from_template_id="uniformlogo", from_preset_id="pp"))
    opts = db.get_preset("collection", out["preset_id"])["options"]
    assert opts["overlay_config_ids"] == [] and opts["overlay_config_ids_below"] == []


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
