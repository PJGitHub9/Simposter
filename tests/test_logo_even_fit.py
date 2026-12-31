"""v2.1.11: "Same size for every logo" (logo_fit "even") gives a long wordmark and
a square logo the same area inside the logo box, and a streaming service sold
as another service's channel ("HBO Max Amazon Channel") shows its own logo."""
import _harness  # noqa: F401  (sets up the app's config for the tests)
from PIL import Image
from backend import overlay_engine


def _logo(w, h):
    return Image.new("RGBA", (w, h), (255, 255, 255, 255))


def test_box_fit_is_unchanged():
    el = {"logo_width": 300, "logo_height": 120}
    assert overlay_engine._fit_logo(_logo(370, 100), el).size == (300, 81)
    assert overlay_engine._fit_logo(_logo(100, 100), el).size == (120, 120)


def test_even_fit_gives_every_shape_the_same_area():
    el = {"logo_width": 300, "logo_height": 120, "logo_fit": "even"}
    wide = overlay_engine._fit_logo(_logo(370, 100), el)
    square = overlay_engine._fit_logo(_logo(100, 100), el)
    medium = overlay_engine._fit_logo(_logo(200, 100), el)
    target = 300 * 120 * overlay_engine.LOGO_EVEN_SHARE
    for img in (wide, medium):
        assert abs(img.width * img.height - target) / target < 0.03, img.size
        assert img.width <= 300 and img.height <= 120
    # a square logo would need more height than the box has, so the box limits it
    assert square.size == (120, 120)
    assert wide.width < 300   # a long wordmark no longer fills the whole width


def test_channel_logo_uses_the_service_itself():
    from backend import simposter_assets
    real = simposter_assets.get_asset_url
    asked = []
    simposter_assets.get_asset_url = lambda slug, company_id=None: asked.append(slug) or f"https://example.test/{slug}.png"
    try:
        urls = overlay_engine.title_logo_urls({"image_source": "streaming_logo", "streaming_region": "US"},
                                              {"streaming@US": ["HBO Max Amazon Channel"]})
        overlay_engine.title_logo_urls({"image_source": "streaming_logo"}, {"streaming@US": ["AMC+ Roku Premium Channel"]})
        overlay_engine.title_logo_urls({"image_source": "streaming_logo"}, {"streaming@US": ["Netflix"]})
    finally:
        simposter_assets.get_asset_url = real
    assert urls and "amazon" not in urls[0], urls
    assert not any("channel" in s for s in asked), asked
    assert len(asked) == 3


if __name__ == "__main__":
    _harness.run([test_box_fit_is_unchanged, test_even_fit_gives_every_shape_the_same_area,
                  test_channel_logo_uses_the_service_itself])
