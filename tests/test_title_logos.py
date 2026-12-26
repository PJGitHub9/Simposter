"""v2.1.1-beta.8: title logo layers. A Kometa-placed layer can draw the
title's network logo, its streaming service's logo, or both side by side.
v2.1.6: the logos are TMDb's own (through the title, or by name with no title)."""
from PIL import Image

import _harness  # noqa: F401  (sets up the app)
from backend import overlay_engine as oe
from backend import simposter_assets as sa
from backend import tmdb_client, tmdb_logos
from backend.templates import universal as u

T = "https://image.tmdb.org/t/p/w500"
PROVIDERS = {"US": [{"provider_id": 1899, "provider_name": "Max", "logo_path": "/max.jpg"}],
             "GB": [{"provider_id": 8, "provider_name": "Netflix", "logo_path": "/netflix.jpg"}]}
SHOWS = {1399: {"networks": [{"id": 49, "name": "HBO", "logo_path": "/hbo.svg"}]},
         66732: {"networks": [{"id": 213, "name": "Netflix", "logo_path": "/netflix.jpg"}]}}
LOGOS = {"max": T + "/max.jpg", "hbo": T + "/hbo.png", "netflix": T + "/netflix.jpg"}


def _fake(url):
    colour = {"netflix": (229, 9, 20), "hbo": (40, 100, 190), "max": (0, 40, 230)}
    name = url.rsplit("/", 1)[-1].split(".")[0]
    img = Image.new("RGBA", (161, 109), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (120, 40), (*colour.get(name, (240, 240, 240)), 255)), (20, 35))
    return img


def _get(path, params):
    if path.startswith("/tv/"):
        return SHOWS.get(int(path.split("/")[2]), {})
    if path == "/network/49":
        return {"id": 49, "name": "HBO", "logo_path": "/hbo.svg"}
    if path.startswith("/watch/providers/"):
        return {"results": PROVIDERS.get(params.get("watch_region"), [])}
    return {}


def _patch():
    real = (tmdb_client._cached_tmdb_get, tmdb_client.get_watch_providers, u._fetch_url_badge_image, tmdb_logos.network_ids)
    tmdb_client._cached_tmdb_get = _get
    tmdb_client.get_watch_providers = lambda tid, kind, region: PROVIDERS.get(region, []) if tid in (603, 1399, 66732) else []
    u._fetch_url_badge_image = _fake
    tmdb_logos.network_ids = lambda: {"hbo": 49}
    return real


def _unpatch(real):
    tmdb_client._cached_tmdb_get, tmdb_client.get_watch_providers, u._fetch_url_badge_image, tmdb_logos.network_ids = real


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
        ctx = {"tmdb_id": 1399, "media_type": "tv", "network": ["HBO"], "streaming@US": ["1899", "Max"]}
        assert oe.title_logo_urls(el, ctx) == [LOGOS["max"], LOGOS["hbo"]], "streaming first, then the network (SVG as PNG)"
        img = oe.title_logo_image(el, ctx)
        assert abs(img.height - 64) <= 1 and img.width > 2 * 150, img.size
        # A Netflix original streams on its own network: one logo
        gb = {**el, "streaming_region": "GB"}
        ctx = {"tmdb_id": 66732, "media_type": "tv", "network": ["Netflix"], "streaming@GB": ["8", "Netflix"]}
        assert oe.title_logo_urls(gb, ctx) == [LOGOS["netflix"]]
        # A movie has no network: just where it streams
        assert oe.title_logo_urls(el, {"tmdb_id": 603, "streaming@US": ["1899", "Max"]}) == [LOGOS["max"]]
        # No title (the editor's example values): by name
        assert oe.title_logo_urls(el, {"network": ["HBO"], "streaming@US": ["Max"]}) == [LOGOS["max"], LOGOS["hbo"]]
        # Nothing known, nothing TMDb has a logo for: no layer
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


def test_tmdb_logo_url_is_safe():
    assert oe.tmdb_logo_url("/a.svg") == T + "/a.png"
    assert oe.tmdb_logo_url("/a.png") == T + "/a.png"
    for bad in ("", None, "a.png", "/x/../y.png", "https://evil/x.png", "//evil/x.png"):
        assert oe.tmdb_logo_url(bad) == "", bad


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


def test_network_export_by_name():
    """TMDb's daily network export: names to ids, the lowest id for a repeated name."""
    import gzip, json
    import requests
    rows = [{"id": 49, "name": "HBO"}, {"id": 3186, "name": "HBO"}, {"id": 2552, "name": "Apple TV+"}]
    body = gzip.compress("\n".join(json.dumps(r) for r in rows).encode())

    class R:
        status_code, content = 200, body
    real = requests.get
    requests.get = lambda url, **k: R()
    try:
        ids = tmdb_logos._download_export()
    finally:
        requests.get = real
    assert ids == {"hbo": 49, "apple tv plus": 2552}, ids


if __name__ == "__main__":
    _harness.run([test_sources_and_needs, test_logos_side_by_side_once_each, test_plus_names_have_their_own_slug,
                  test_preview_endpoint, test_tmdb_logo_url_is_safe, test_network_export_by_name])
