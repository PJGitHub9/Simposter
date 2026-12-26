"""v2.1.7: studio, network and streaming badges in "TMDb logo" mode (the
`asset` badge mode) use TMDb's own logos, not simposter-assets' logos/ folder:
the title's own logo_path first, then a company by id, then the slug looked up
on TMDb (streaming service, TV network, company)."""
import _harness
from backend import simposter_assets as sa
from backend import tmdb_client, tmdb_logos

T = "https://image.tmdb.org/t/p/w500"
CALLS = []


def _get(path, params):
    CALLS.append(path)
    if path == "/company/41077":
        return {"id": 41077, "name": "A24", "logo_path": "/a24.png"}
    if path.startswith("/watch/providers/"):
        return {"results": [{"provider_id": 9, "provider_name": "Amazon Prime Video", "logo_path": "/prime.jpg"},
                            {"provider_id": 337, "provider_name": "Disney Plus", "logo_path": "/disney.jpg"}]}
    if path == "/network/49":
        return {"id": 49, "name": "HBO", "logo_path": "/hbo.svg"}
    if path == "/search/company":
        q = params.get("query")
        return {"results": [{"id": 3, "name": "Pixar", "logo_path": "/pixar.png"}]} if q == "pixar" else {"results": []}
    return {}


def _patch():
    real = (tmdb_client._cached_tmdb_get, tmdb_logos.network_ids)
    tmdb_client._cached_tmdb_get = _get
    tmdb_logos.network_ids = lambda: {"hbo": 49}
    tmdb_logos._slug_cache.clear()
    return real


def _unpatch(real):
    tmdb_client._cached_tmdb_get, tmdb_logos.network_ids = real


def test_resolution_order():
    real = _patch()
    try:
        assert sa.get_asset_url("whatever", logo_path="/own.png") == T + "/own.png", "the title's own logo first"
        assert sa.get_asset_url("a24", company_id=41077) == T + "/a24.png"
        assert sa.get_asset_url("prime-video") == T + "/prime.jpg", "provider slug map (Amazon Prime Video)"
        assert sa.get_asset_url("disney-plus") == T + "/disney.jpg"
        assert sa.get_asset_url("hbo") == T + "/hbo.png", "network, SVG as PNG"
        assert sa.get_asset_url("pixar") == T + "/pixar.png", "company search"
        assert sa.get_asset_url("nobody-studios") is None
        assert sa.get_asset_url("") is None
        assert not any("raw.githubusercontent" in str(c) for c in CALLS)
        assert sa.get_full_map() == {}
        # Looked up once per slug.
        n = len(CALLS)
        sa.get_asset_url("pixar")
        assert len(CALLS) == n
    finally:
        _unpatch(real)


def test_studio_cache_keeps_logo_path():
    real = (tmdb_client._tmdb_get,)
    tmdb_client._tmdb_get = lambda path, params: {"production_companies": [{"id": 41077, "name": "A24", "logo_path": "/a24.png"}]}
    try:
        assert tmdb_client.get_studio_name(1, "movie") == "a24"
        assert tmdb_client.get_studio_logo_path(1, "movie") == "/a24.png"
        assert tmdb_client.get_studio_company_id(1, "movie") == 41077
    finally:
        tmdb_client._tmdb_get = real[0]


def test_asset_image_endpoint_accepts_logo_path():
    from fastapi import HTTPException
    from PIL import Image
    from backend.api import overlay_config as oc
    from backend.templates import universal as u
    real = (u._fetch_url_badge_image,)
    seen = []
    u._fetch_url_badge_image = lambda url: (seen.append(url), Image.new("RGBA", (10, 10)))[1]
    try:
        r = oc.api_asset_image(slug="x", logo_path="/own.png")
        assert r.media_type == "image/png" and seen == [T + "/own.png"]
        try:
            oc.api_asset_image()
            assert False
        except HTTPException as e:
            assert e.status_code == 400
    finally:
        u._fetch_url_badge_image = real[0]


if __name__ == "__main__":
    _harness.run([test_resolution_order, test_studio_cache_keeps_logo_path, test_asset_image_endpoint_accepts_logo_path])
