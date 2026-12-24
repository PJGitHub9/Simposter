"""v1.9.169: title card presets can draw a second text box (text2_*), e.g. the
episode name big and the episode code small. Off by default, so existing
presets draw exactly as before. Servers and TMDb are faked here."""
import io
import _harness
from PIL import Image, ImageChops


def _bg():
    return Image.new("RGB", (1920, 1080), (30, 40, 120))


def _fake_download(url):
    return _bg()


def _setup():
    from backend import rendering
    rendering._download_image = _fake_download
    from backend.main import app  # noqa: F401  (loads settings and the database)


def _jpeg(b):
    return Image.open(io.BytesIO(b)).convert("RGB")


BASE = {
    "canvas_mode": "thumb", "canvas_native": True, "logo_mode": "none", "grain_amount": 0,
    "vignette_strength": 0, "matte_height_ratio": 0, "fade_height_ratio": 0,
    "text_overlay_enabled": True, "custom_text": "{episode_title}", "font_family": "Arimo",
    "font_size": 90, "text_color": "#ffffff", "shadow_enabled": False,
    "text_box_max_w": 1500, "text_box_max_h": 160, "text_box_offset_x": 0.5, "text_box_offset_y": 0.85,
}


def _card(opts, title="The Name"):
    from backend import title_cards
    return _jpeg(title_cards.design_card(opts, "https://x/bg.jpg", None, "Show", 2020, 2, 5, title))


def _red_pixels(img, box):
    return sum(1 for r, g, b in img.crop(box).getdata() if r > 180 and g < 90 and b < 90)


def test_off_by_default_and_pixel_identical():
    from backend.api.presets import TITLECARD_DEFAULTS
    _setup()
    assert TITLECARD_DEFAULTS["text2_enabled"] is False
    plain = _card(BASE)
    # The second box's settings without text2_enabled change nothing.
    same = _card(dict(BASE, text2_custom_text="{episode_code}", text2_font_size=40, text2_box_offset_y=0.2))
    assert ImageChops.difference(plain, same).getbbox() is None
    # Turned on, it draws.
    on = _card(dict(BASE, text2_enabled=True))
    assert ImageChops.difference(plain, on).getbbox() is not None


def test_new_preset_defaults_draw_as_before():
    """A new title card preset carries the text2_* defaults but leaves the box
    off, so it draws the same card as the defaults without them."""
    from backend.api.presets import TITLECARD_DEFAULTS
    _setup()
    without = {k: v for k, v in TITLECARD_DEFAULTS.items() if not k.startswith("text2_")}
    a = _card(dict(TITLECARD_DEFAULTS, grain_amount=0))
    b = _card(dict(without, grain_amount=0))
    assert ImageChops.difference(a, b).getbbox() is None


def test_second_box_has_its_own_style_and_place():
    _setup()
    opts = dict(BASE, text2_enabled=True, text2_custom_text="{episode_code}", text2_text_color="#ff0000",
                text2_font_size=60, text2_box_max_w=800, text2_box_max_h=90,
                text2_box_offset_x=0.5, text2_box_offset_y=0.2)
    img = _card(opts)
    top = (500, 160, 1500, 290)      # the second box (y 0.2 of 1125 = 225)
    bottom = (200, 880, 1800, 1040)  # the first box (y 0.85)
    assert _red_pixels(img, top) > 200, "the episode code is drawn in red in its own box"
    assert _red_pixels(img, bottom) == 0, "the first box keeps its own colour"
    assert max(img.convert("L").crop(bottom).getdata()) > 240, "the first box is still drawn"


def test_second_box_uses_the_episode_values():
    _setup()
    on = dict(BASE, text2_enabled=True, text2_text_color="#ff0000")
    a = _card(dict(on, text2_custom_text="{episode_code} · {episode} · {season number}"))
    b = _card(dict(on, text2_custom_text="S02E05 · 5 · 2"))
    assert ImageChops.difference(a, b).getbbox() is None


def test_style_follows_the_first_box_unless_set():
    from backend.templates.universal import second_text_options
    o = second_text_options(dict(BASE, text2_enabled=True, font_family="Oswald", text_transform="none",
                                 text2_font_weight="300"))
    assert o["font_family"] == "Oswald" and o["text_transform"] == "none" and o["font_weight"] == "300"
    assert o["custom_text"] == "{episode_code}" and o["font_size"] == 48
    assert o["text_box_offset_y"] == 0.70 and o["text_box_max_h"] == 100 and o["text_bbox_enabled"] is True
    # Empty values (a cleared field) fall back too.
    o = second_text_options(dict(BASE, text2_enabled=True, text2_font_size="", text2_box_max_w=""))
    assert o["font_size"] == 48 and o["text_box_max_w"] == 1500
    # Off, with custom text off, or with nothing to write: no second box.
    assert second_text_options(dict(BASE)) is None
    assert second_text_options(dict(BASE, text2_enabled=True, text_overlay_enabled=False)) is None
    assert second_text_options(dict(BASE, text2_enabled=True, text2_custom_text="   ")) is None


def test_cached_render_draws_the_second_box_too():
    """The overlay-cache fast path draws the text itself; it must draw the
    second box as well (manual sends and previews go through it)."""
    _setup()
    from backend import rendering
    from backend.database import save_preset
    opts = dict(BASE, text2_enabled=True, text2_custom_text="S01E01", text2_text_color="#ff0000",
                text2_box_offset_y=0.2, text2_box_max_w=800)
    save_preset("titlecard", "tc2", "tc2", opts)
    first = rendering.render_with_overlay_cache("titlecard", "tc2", "https://x/bg.jpg", None, dict(opts), use_cache=True)
    second = rendering.render_with_overlay_cache("titlecard", "tc2", "https://x/bg.jpg", None, dict(opts), use_cache=True)
    for img in (first, second):
        assert _red_pixels(img.convert("RGB"), (500, 160, 1500, 290)) > 100


def test_designer_preview_draws_the_second_box():
    """The title card designer previews its unsaved values through /api/preview."""
    _setup()
    import base64
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.database import save_preset
    save_preset("titlecard", "tcp", "tcp", dict(BASE))
    c = TestClient(app)
    opts = dict(BASE, episode_title="Pilot", episode_code="S01E01", text2_enabled=True,
                text2_custom_text="{episode_code}", text2_text_color="#ff0000",
                text2_box_offset_y=0.2, text2_box_max_w=800)
    r = c.post("/api/preview", json={"template_id": "titlecard", "preset_id": "tcp",
                                     "background_url": "https://image.tmdb.org/t/p/original/bg.jpg",
                                     "skip_fallback": True, "options": opts})
    assert r.status_code == 200, r.text
    img = _jpeg(base64.b64decode(r.json()["image_base64"]))
    assert _red_pixels(img, (500, 160, 1500, 290)) > 100


def test_canvas_scaling_covers_the_second_box():
    from backend.templates.canvas import scale_options_for_canvas
    o = scale_options_for_canvas({"canvas_mode": "thumb", "text_box_max_h": 300, "text2_box_max_h": 300})
    assert o["text2_box_max_h"] == o["text_box_max_h"] == 300 * 1125 / 3000


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
