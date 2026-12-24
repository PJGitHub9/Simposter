"""Thumb Art 'Backdrop Position' did nothing: a 16:9 backdrop on the 16:9 thumb canvas
has no vertical slack, so moving the crop window had nowhere to go. With no slack the
shift is now a pixel offset (as on the poster canvas). Square art is unchanged."""
import os, sys
sys.path.insert(0, os.environ.get("SIMPOSTER_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import _harness  # noqa
from PIL import Image
from backend.templates.universal import place_on_short_canvas, _resize_cover


def _stripes(w, h):
    im = Image.new("RGB", (w, h))
    for y in range(h):
        for x in range(0, w, 50):
            im.putpixel((x, y), (y % 256, 0, 0))
    return im


def test_thumb_16x9_backdrop_moves():
    bd = _stripes(1600, 900)
    img, y = place_on_short_canvas(bd, 2000, 1125, shift_y=-0.04, thumb=True)
    assert y == int(-0.04 * 1125) and img.size == (2000, 1125), y
    img0, y0 = place_on_short_canvas(bd, 2000, 1125, shift_y=0, thumb=True)
    assert y0 == 0


def test_thumb_with_slack_keeps_crop_window():
    tall = _stripes(1200, 1200)  # 1:1 source on 16:9: lots of vertical slack
    img, y = place_on_short_canvas(tall, 2000, 1125, shift_y=0.2, thumb=True)
    assert y == 0
    assert list(img.getdata()) == list(_resize_cover(tall, 2000, 1125, shift_y=0.2).getdata())


def test_square_unchanged():
    poster = _stripes(1000, 1500)
    img, y = place_on_short_canvas(poster, 2000, 2000, shift_y=0.3, thumb=False)
    assert y == 0
    wide = _stripes(2000, 2000)
    _, y2 = place_on_short_canvas(wide, 2000, 2000, shift_y=0.3, thumb=False)
    assert y2 == 0


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
