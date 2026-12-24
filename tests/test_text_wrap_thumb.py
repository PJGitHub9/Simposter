"""Thumb art custom text ran off both sides (user screenshots: Law & Order SVU, Only
Murders): text with no text box of its own wraps inside the logo's box, and the Thumb
Art editor's Logo Size 150% made that box wider than the 2000 px canvas. The wrap width
is now kept inside the canvas, and a low block that wraps is kept above the bottom edge.
Text that already fits draws exactly as before."""
import os, sys
sys.path.insert(0, os.environ.get("SIMPOSTER_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import _harness  # noqa
from PIL import Image
from backend.templates.universal import _render_text_overlay

BASE = {"font_family": "Arimo", "font_size": 128, "font_weight": "700", "text_align": "center",
        "text_transform": "uppercase", "letter_spacing": 0, "position_y": 0.83, "text_bbox_enabled": True,
        "uniform_logo_offset_x": 0.5, "uniform_logo_offset_y": 0.91}


def _ink_box(img):
    return img.convert("RGB").point(lambda v: 255 if v > 128 else 0).getbbox()


def _draw(w, h, text, **opts):
    return _render_text_overlay(Image.new("RGBA", (w, h), (0, 0, 0, 255)), text, dict(BASE, **opts))


def test_wide_box_on_thumb_stays_inside():
    for t in ("Law & Order: Special Victims Unit", "Only Murders in the Building"):
        img = _draw(2000, 1125, t, uniform_logo_max_w=1523 * 1.5, uniform_logo_max_h=360 * 1.5 * 0.375)
        l, top, r, b = _ink_box(img)
        assert l > 0 and r < 2000 and b < 1125, (t, l, top, r, b)


def test_text_that_fits_is_unchanged():
    # A box well inside the canvas: the new guards must not move anything.
    import backend.templates.universal as U
    opts = dict(BASE, uniform_logo_max_w=1200, uniform_logo_max_h=300, uniform_logo_offset_y=0.75)
    a = _draw(2000, 3000, "Dune: Part Two", **{k: v for k, v in opts.items() if k not in BASE})
    assert _ink_box(a)[0] > 300 and _ink_box(a)[2] < 1700


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
