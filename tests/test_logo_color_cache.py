"""v1.9.152: a logo's colour is measured once, and with the same numbers as before."""
import colorsys
from io import BytesIO

import _harness
import numpy as np
from PIL import Image

from backend.assets import selection


class _Resp:
    def __init__(self, data):
        self.content = data
        self.headers = {"content-type": "image/png"}

    def raise_for_status(self):
        pass


def _png():
    img = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
    for x in range(40):
        for y in range(20):
            img.putpixel((x, y), (200 + x, 180, 30 + y * 5, 255))
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), img


def test_measured_once_and_matches_colorsys():
    data, img = _png()
    calls = []
    real = selection.requests.get
    selection.requests.get = lambda url, timeout=8: calls.append(url) or _Resp(data)
    selection._LOGO_COLOR_CACHE.clear()
    try:
        a = selection.analyze_logo_color("https://image.tmdb.org/t/p/original/a.png")
        b = selection.analyze_logo_color("https://image.tmdb.org/t/p/original/a.png")
    finally:
        selection.requests.get = real
    assert len(calls) == 1 and a == b and a["valid"]
    px = np.array(img)[..., :3].reshape(-1, 3) / 255.0
    hsv = np.array([colorsys.rgb_to_hsv(*p) for p in px])
    assert abs(a["saturation"] - hsv[:, 1].mean()) < 1e-9
    assert abs(a["brightness"] - hsv[:, 2].mean() * 255) < 1e-6


def test_failed_download_is_tried_again():
    calls = []

    def boom(url, timeout=8):
        calls.append(url)
        raise OSError("offline")

    real = selection.requests.get
    selection.requests.get = boom
    selection._LOGO_COLOR_CACHE.clear()
    try:
        assert not selection.analyze_logo_color("https://x.invalid/b.png")["valid"]
        selection.analyze_logo_color("https://x.invalid/b.png")
    finally:
        selection.requests.get = real
    assert len(calls) == 2


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
