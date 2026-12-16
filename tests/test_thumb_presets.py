"""Thumb art presets (v1.9.77): template "thumbart", drawn by the uniformlogo renderer
on the 16:9 Thumb canvas with the preset's own values. A preset made from a poster
preset starts out drawing exactly what the poster preset fitted to 16:9 drew."""
import sys
import _harness
from _harness import db
from PIL import Image, ImageChops
from fastapi.testclient import TestClient

POSTER = {"poster_zoom": 1, "poster_shift_y": -0.04, "matte_height_ratio": 0.22, "fade_height_ratio": 0.21,
          "vignette_strength": 0.03, "grain_amount": 0, "uniform_logo_max_w": 1282, "uniform_logo_max_h": 352,
          "uniform_logo_offset_x": 0.5, "uniform_logo_offset_y": 0.83, "text_overlay_enabled": True,
          "custom_text": "Some Long Title For Wrapping", "font_family": "Arimo", "font_size": 120,
          "overlay_config_ids": ["x"], "letter_spacing": 0}


def _bg():
    im = Image.new("RGB", (1920, 1080))
    for y in range(0, 1080, 4):
        for x in range(0, 1920, 64):
            im.putpixel((x, y), (x % 255, y % 255, 90))
    return im


def _logo():
    im = Image.new("RGBA", (800, 400), (255, 255, 255, 255))
    return im


def _client():
    from backend.main import app
    return TestClient(app)


def test_presets_list_hides_thumb_presets_unless_asked():
    db.save_preset("uniformlogo", "main", "main", dict(POSTER))
    db.save_preset("thumbart", "wide", "wide", {"canvas_mode": "thumb"})
    c = _client()
    assert "thumbart" not in c.get("/api/presets").json()
    assert "wide" in [p["id"] for p in c.get("/api/presets?include_thumb=1").json()["thumbart"]["presets"]]


def test_save_forces_thumb_canvas():
    c = _client()
    r = c.post("/api/presets/save", json={"template_id": "thumbart", "preset_id": "t1", "options": {"font_size": 90}})
    assert r.status_code == 200, r.text
    o = db.get_preset("thumbart", "t1")["options"]
    assert o["canvas_mode"] == "thumb" and o["canvas_native"] is True and o["font_size"] == 90


def test_from_poster_draws_what_the_fitted_poster_preset_drew():
    from backend.templates import get_renderer
    from backend import batch_art
    db.save_preset("uniformlogo", "main", "main", dict(POSTER))
    r = _client().post("/api/presets/thumb-from-poster",
                       json={"name": "Main thumb", "from_template_id": "uniformlogo", "from_preset_id": "main"})
    assert r.status_code == 200, r.text
    tid = r.json()["preset_id"]
    thumb = db.get_preset("thumbart", tid)["options"]
    assert "overlay_config_ids" not in thumb and thumb["canvas_native"] is True
    # The old way: poster preset, canvas thumb, logo box x1.5 (batch_art.render_thumb)
    fitted = dict(POSTER, canvas_mode="thumb")
    for k in ("uniform_logo_max_w", "uniform_logo_max_h"):
        fitted[k] = fitted[k] * batch_art.THUMB_LOGO_SCALE
    fitted.pop("overlay_config_ids")
    a = get_renderer("uniformlogo")(_bg(), _logo(), fitted).convert("RGB")
    b = get_renderer("thumbart")(_bg(), _logo(), dict(thumb)).convert("RGB")
    assert a.size == b.size == (2000, 1125), (a.size, b.size)
    diff = ImageChops.difference(a, b).getbbox()
    assert diff is None, diff


def test_thumb_values_are_not_rescaled():
    from backend.templates.canvas import scale_options_for_canvas, for_template
    o = for_template("thumbart", {"uniform_logo_max_h": 300})
    assert scale_options_for_canvas(o)["uniform_logo_max_h"] == 300
    assert scale_options_for_canvas({"canvas_mode": "thumb", "uniform_logo_max_h": 300})["uniform_logo_max_h"] == 112.5
    assert for_template("uniformlogo", {"a": 1}) == {"a": 1}


def test_batch_uses_the_thumb_preset_when_picked():
    from backend import batch_art
    db.save_preset("thumbart", "wide", "wide", {"canvas_mode": "thumb", "canvas_native": True, "uniform_logo_max_w": 700})
    tpl, opts = batch_art.thumb_render_setup("uniformlogo", "wide", {"uniform_logo_max_w": 1000})
    assert tpl == "thumbart" and opts["uniform_logo_max_w"] == 700
    tpl2, opts2 = batch_art.thumb_render_setup("uniformlogo", None, {"uniform_logo_max_w": 1000})
    assert tpl2 == "uniformlogo" and opts2["uniform_logo_max_w"] == 1000


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
