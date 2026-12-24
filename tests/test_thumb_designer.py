"""Thumb art designer (v1.9.78): the live preview sends template "thumbart", the
preset id and the unsaved options; request options must win over the saved preset
so slider changes show before saving. Save then stores them on the preset."""
import base64
import io
import _harness
from _harness import db
from PIL import Image, ImageChops
from fastapi.testclient import TestClient


def _bg():
    im = Image.new("RGB", (1920, 1080), (30, 60, 90))
    for x in range(0, 1920, 40):
        for y in range(0, 1080, 6):
            im.putpixel((x, y), (200, 120, 40))
    return im


def _logo():
    return Image.new("RGBA", (800, 400), (255, 255, 255, 255))


BASE = {"canvas_mode": "thumb", "uniform_logo_max_w": 600, "uniform_logo_max_h": 150,
        "uniform_logo_offset_x": 0.5, "uniform_logo_offset_y": 0.5, "grain_amount": 0,
        "matte_height_ratio": 0, "fade_height_ratio": 0, "vignette_strength": 0}


def _fake_download(url):
    return _logo() if "logo" in url else _bg()


def _preview(c, options=None):
    from backend import rendering
    rendering._download_image = _fake_download
    body = {"template_id": "thumbart", "preset_id": "wide", "background_url": "https://image.tmdb.org/t/p/original/bg.jpg",
            "logo_url": "https://image.tmdb.org/t/p/original/logo.png", "movie_title": "Test", "options": options or {},
            "skip_fallback": True, "disableOverlayCache": True}
    r = c.post("/api/preview", json=body)
    assert r.status_code == 200, r.text
    return Image.open(io.BytesIO(base64.b64decode(r.json()["image_base64"]))).convert("RGB")


def test_preview_uses_unsaved_options_over_the_preset():
    db.save_preset("thumbart", "wide", "Wide", dict(BASE))
    from backend.main import app
    c = TestClient(app)
    saved = _preview(c)
    w, h = saved.size
    assert abs(w / h - 16 / 9) < 0.01, saved.size
    same = _preview(c, dict(BASE))
    assert ImageChops.difference(saved, same).getbbox() is None
    bigger = _preview(c, dict(BASE, uniform_logo_max_w=1800, uniform_logo_max_h=900))
    assert ImageChops.difference(saved, bigger).getbbox() is not None


def test_save_keeps_thumb_canvas_and_other_keys():
    db.save_preset("thumbart", "wide", "Wide", dict(BASE, custom_text="{title}"))
    from backend.main import app
    c = TestClient(app)
    edited = dict(db.get_preset("thumbart", "wide")["options"], uniform_logo_max_h=420)
    r = c.post("/api/presets/save", json={"template_id": "thumbart", "preset_id": "wide", "name": "Wide", "options": edited})
    assert r.status_code == 200, r.text
    o = db.get_preset("thumbart", "wide")["options"]
    assert o["uniform_logo_max_h"] == 420 and o["custom_text"] == "{title}"
    assert o["canvas_mode"] == "thumb" and o["canvas_native"] is True
    r = c.post("/api/presets/save", json={"template_id": "thumbart", "preset_id": "wide-copy", "name": "Wide copy", "options": edited})
    assert r.status_code == 200, r.text
    ids = [p["id"] for p in c.get("/api/presets?include_thumb=1").json()["thumbart"]["presets"]]
    assert {"wide", "wide-copy"} <= set(ids)


POSTER = {"uniform_logo_max_w": 1282, "uniform_logo_max_h": 352, "uniform_logo_offset_y": 0.83,
          "overlay_config_ids": ["x"], "fallbackLogoAction": "skip", "font_size": 120}


def test_thumb_fit_matches_thumb_from_poster_and_saves_nothing():
    db.save_preset("uniformlogo", "main", "main", dict(POSTER))
    from backend.main import app
    c = TestClient(app)
    r = c.get("/api/presets/thumb-fit?template_id=uniformlogo&preset_id=main&logo_scale=1.5")
    assert r.status_code == 200, r.text
    fit = r.json()["options"]
    assert db.get_preset("uniformlogo", "main")["options"] == POSTER
    assert not (db.get_all_presets().get("thumbart") or {}).get("presets")
    made = c.post("/api/presets/thumb-from-poster", json={"name": "M", "from_template_id": "uniformlogo", "from_preset_id": "main"}).json()
    assert made["options"] == fit
    assert "overlay_config_ids" not in fit and "fallbackLogoAction" not in fit and fit["canvas_native"] is True


def test_thumb_fit_unknown_preset_is_404():
    from backend.main import app
    r = TestClient(app).get("/api/presets/thumb-fit?template_id=uniformlogo&preset_id=nope")
    assert r.status_code == 404, r.text


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
