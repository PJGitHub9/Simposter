"""v2.1.0-beta.2: poster looks (duotone, halftone, retro film) on the background
before the logo, and the 3D logo next to the drop shadow (backend/poster_looks.py)."""
import time

import _harness
import numpy as np
from PIL import Image, ImageDraw
from backend import poster_looks
from backend.templates.uniformlogo import render_uniform_logo


def _bg(w=1000, h=1500):
    yy, xx = np.mgrid[0:h, 0:w]
    a = np.zeros((h, w, 3), np.uint8)
    a[..., 0] = (xx / w * 220).astype(np.uint8)
    a[..., 1] = (yy / h * 200).astype(np.uint8)
    a[..., 2] = 90
    img = Image.fromarray(a)
    ImageDraw.Draw(img).ellipse([w * .3, h * .2, w * .7, h * .5], fill=(240, 210, 170))
    return img


def _logo():
    logo = Image.new("RGBA", (400, 120), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle([20, 20, 380, 100], fill=(250, 220, 120, 255))
    return logo


def test_none_is_untouched():
    bg = _bg()
    assert poster_looks.apply_look(bg, {}) is bg
    assert poster_looks.apply_look(bg, {"look_type": "bogus"}) is bg
    assert poster_looks.apply_look(bg, {"look_type": "duotone", "look_strength": 0}) is bg


def test_each_look_changes_the_background_and_is_repeatable():
    bg = _bg()
    for opts in ({"look_type": "duotone"}, {"look_type": "duotone", "look_from_poster": True},
                 {"look_type": "halftone"}, {"look_type": "halftone", "look_halftone_mode": "color"},
                 {"look_type": "retro"}):
        t = time.time()
        a = poster_looks.apply_look(bg, opts)
        took = time.time() - t
        b = poster_looks.apply_look(bg, opts)
        assert a.size == bg.size and a.mode == bg.mode, opts
        assert a.tobytes() == b.tobytes(), f"{opts} isn't deterministic"
        assert a.tobytes() != bg.tobytes(), f"{opts} changed nothing"
        assert took < 5, (opts, took)
    rgba = poster_looks.apply_look(bg.convert("RGBA"), {"look_type": "duotone"})
    assert rgba.mode == "RGBA"


def test_duotone_maps_dark_and_light():
    img = Image.new("RGB", (10, 2))
    img.paste((0, 0, 0), (0, 0, 10, 1))
    img.paste((255, 255, 255), (0, 1, 10, 2))
    out = poster_looks.apply_look(img, {"look_type": "duotone", "look_dark": "#102030", "look_light": "#F0E0D0"})
    assert out.getpixel((0, 0)) == (16, 32, 48) and out.getpixel((0, 1)) == (240, 224, 208)
    half = poster_looks.apply_look(img, {"look_type": "duotone", "look_dark": "#ff0000", "look_light": "#ff0000",
                                         "look_strength": 0.5})
    assert half.getpixel((0, 0))[0] in (127, 128)


def test_extruded_logo_and_shadow():
    logo = _logo()
    img, pad = poster_looks.extrude_logo(logo, {"uniform_logo_extrude_depth": 10, "uniform_logo_extrude_angle": -45})
    assert pad == 14 and img.size == (logo.width + 28, logo.height + 28)
    face = img.getpixel((pad + 200, pad + 60))
    assert face[:3] == (250, 220, 120) or face[0] > 240, face
    side_px = img.getpixel((pad + 385, pad + 105))  # beyond the face, where the side shows (down-right of -45 light)
    alt_px = img.getpixel((pad + 15, pad + 15))
    assert side_px[3] > 0 or alt_px[3] > 0, "the side is drawn"
    both, pad2 = poster_looks.logo_with_effects(logo, {"uniform_logo_extrude_enabled": True, "uniform_logo_shadow_enabled": True})
    assert pad2 > pad and both.width > img.width


def test_render_uses_both():
    bg, logo = _bg(), _logo()
    plain = render_uniform_logo(bg, logo, {})
    looked = render_uniform_logo(bg, logo, {"look_type": "halftone"})
    assert plain.tobytes() != looked.tobytes()
    flat = render_uniform_logo(bg, logo, {"uniform_logo_offset_y": 0.5})
    deep = render_uniform_logo(bg, logo, {"uniform_logo_offset_y": 0.5, "uniform_logo_extrude_enabled": True,
                                          "uniform_logo_extrude_depth": 20})
    assert flat.tobytes() != deep.tobytes()


if __name__ == "__main__":
    _harness.run([test_none_is_untouched, test_each_look_changes_the_background_and_is_repeatable,
                  test_duotone_maps_dark_and_light, test_extruded_logo_and_shadow, test_render_uses_both])
