"""v2.1.1-beta.8: title logo layers. A Kometa-placed layer can draw the
title's network logo, its streaming service's logo, or both side by side,
from simposter-assets' logos; "+" names get their own logo."""
from PIL import Image

import _harness  # noqa: F401  (sets up the app)
from backend import overlay_engine as oe
from backend import simposter_assets as sa
from backend.templates import universal as u

LOGOS = {
    "netflix": "https://x/logos/netflix.png", "hbo": "https://x/logos/HBO.png", "max": "https://x/logos/Max.png",
    "paramount": "https://x/logos/paramount.png", "paramount-plus": "https://x/logos/Paramount%2B.png",
}


def _fake(url):
    colour = {"netflix": (229, 9, 20), "HBO": (40, 100, 190), "Max": (0, 40, 230)}
    name = url.rsplit("/", 1)[-1].split(".")[0]
    img = Image.new("RGBA", (161, 109), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (120, 40), (*colour.get(name, (240, 240, 240)), 255)), (20, 35))
    return img


def _patch():
    real = (sa.get_asset_url, u._fetch_url_badge_image)
    sa.get_asset_url = lambda slug, company_id=None: LOGOS.get(slug)
    u._fetch_url_badge_image = _fake
    return real


def _unpatch(real):
    sa.get_asset_url, u._fetch_url_badge_image = real


def test_sources_and_needs():
    needs = oe.needed_data([{"type": "custom_image", "placement": "kometa", "image_source": "streaming_network_logos",
                             "streaming_region": "gb"}])
    assert needs["network"] and needs["streaming"] == ["GB"]
    needs = oe.needed_data([{"type": "custom_image", "placement": "kometa", "image_source": "network_logo"}])
    assert needs["network"] and not needs["streaming"]


def test_logos_side_by_side_once_each():
    real = _patch()
    try:
        el = {"image_source": "streaming_network_logos", "logo_width": 190, "logo_height": 64, "logo_gap": 40}
        ctx = {"network": ["HBO"], "streaming@US": ["1899", "Max"]}
        assert oe.title_logo_urls(el, ctx) == [LOGOS["max"], LOGOS["hbo"]], "streaming first, then the network"
        img = oe.title_logo_image(el, ctx)
        assert abs(img.height - 64) <= 1 and img.width > 2 * 150, img.size
        # A Netflix original streams on its own network: one logo
        ctx = {"network": ["Netflix"], "streaming@US": ["8", "Netflix"]}
        assert oe.title_logo_urls(el, ctx) == [LOGOS["netflix"]]
        # A movie has no network: just where it streams
        assert oe.title_logo_urls(el, {"streaming@US": ["8", "Netflix"]}) == [LOGOS["netflix"]]
        # Nothing known, no logo in simposter-assets: no layer
        assert oe.title_logo_image(el, {}) is None
        assert oe.title_logo_image({"image_source": "network_logo"}, {"network": ["Unknown TV"]}) is None
        # A layer draws it, cropped and fitted, and a dark logo gets the light box
        canvas = Image.new("RGBA", (1000, 1500), (20, 20, 20, 255))
        out = oe.render_kometa_element(canvas, {"type": "custom_image", "placement": "kometa", "image_source": "network_logo",
                                                "back_color": "auto", "back_padding": 10, "horizontal_align": "left",
                                                "vertical_align": "top", "horizontal_offset": 30, "vertical_offset": 30},
                                       {"network": ["HBO"]})
        assert out.getpixel((35, 35))[0] > 200, "light box behind the dark HBO logo"
    finally:
        _unpatch(real)


def test_plus_names_have_their_own_slug():
    from backend.tmdb_client import normalize_studio_name
    assert sa._name_to_slug("Paramount+.png") == "paramount-plus"
    assert sa._name_to_slug("paramount.png") == "paramount"
    assert sa._name_to_slug("apple tv+.png") == "apple-tv-plus"
    assert sa._name_to_slug("AMC+.png") == "amc-plus"
    assert normalize_studio_name("Paramount+") == "paramount-plus"
    assert normalize_studio_name("AMC+") == "amc-plus"
    assert normalize_studio_name("A&E") == "ae"


def test_preview_endpoint():
    from fastapi import HTTPException
    from backend.api.overlay_config import api_title_logo
    real = _patch()
    try:
        r = api_title_logo(source="streaming_network_logos", network="HBO", streaming="Max")
        assert r.media_type == "image/png" and r.body[:4] == b"\x89PNG"
        for bad in ({"source": "nope"}, {"source": "network_logo", "network": "Unknown TV"}):
            try:
                api_title_logo(**bad)
                assert False, bad
            except HTTPException as e:
                assert e.status_code in (400, 404)
    finally:
        _unpatch(real)


if __name__ == "__main__":
    _harness.run([test_sources_and_needs, test_logos_side_by_side_once_each, test_plus_names_have_their_own_slug,
                  test_preview_endpoint])
