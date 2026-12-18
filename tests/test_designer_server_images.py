"""v1.9.135: with no TMDb API key (a Jellyfin/Emby user, say), the thumb art and
title card designers and Batch Edit's thumb art use the media server's own
backdrop and logo, which Simposter caches and reads from disk by its own
/api/backdrop|logo/<key> path. No other relative or outside path is trusted."""
import base64
import io
from pathlib import Path
import _harness
from _harness import db, TMP
from PIL import Image
from fastapi.testclient import TestClient


def _files():
    d = Path(TMP) / "own-art"
    d.mkdir(exist_ok=True)
    bg, logo = d / "k1.jpg", d / "k1.png"
    Image.new("RGB", (1280, 720), (30, 60, 90)).save(bg)
    Image.new("RGBA", (400, 200), (255, 255, 255, 255)).save(logo)
    return bg, logo


def _patch_cache():
    from backend.api import asset_cache as ac
    bg, logo = _files()
    ac._art_cache_path = lambda key: bg if key == "k1" else None
    ac._logo_cache_path = lambda key: logo if key == "k1" else None
    ac.fetch_and_cache_backdrop = lambda key, force_refresh=False: bg if key == "k1" else None
    ac.fetch_and_cache_logo = lambda key, force_refresh=False: logo if key == "k1" else None
    return ac


def test_own_image_paths():
    from backend.rendering import is_own_image_path
    for ok in ("/api/backdrop/k1?raw=1&v=1", "/api/logo/k1", "/api/movie/12/poster", "/api/tv-show/12/poster"):
        assert is_own_image_path(ok), ok
    for bad in ("https://x/api/backdrop/k1", "/api/backdrop/../etc", "/api/backdrop/k1/x", "/api/settings",
                "//evil/api/logo/k1", "", None, "/api/logo/k1#x", "/api/backdropx/k1"):
        assert not is_own_image_path(bad), bad


def test_own_art_read_from_cache():
    _patch_cache()
    from backend import rendering
    assert rendering._read_own_cached_poster("/api/backdrop/k1?raw=1&v=9")
    assert rendering._read_own_cached_poster("/api/logo/k1")
    assert rendering._read_own_cached_poster("/api/backdrop/other") is None
    img = rendering._download_image("/api/backdrop/k1?raw=1&v=9")
    assert img.size == (1280, 720)


def test_preview_with_server_images_and_no_tmdb_key():
    _patch_cache()
    from backend.config import settings
    settings.TMDB_API_KEY = ""
    db.save_preset("thumbart", "wide", "Wide", {"canvas_mode": "thumb", "grain_amount": 0})
    from backend.main import app
    c = TestClient(app)
    r = c.post("/api/preview", json={"template_id": "thumbart", "preset_id": "wide",
                                     "background_url": "/api/backdrop/k1?raw=1&v=1",
                                     "logo_url": "/api/logo/k1?raw=1&v=1", "movie_title": "Test",
                                     "options": {}, "skip_fallback": True, "disableOverlayCache": True})
    assert r.status_code == 200, r.text
    im = Image.open(io.BytesIO(base64.b64decode(r.json()["image_base64"])))
    assert abs(im.size[0] / im.size[1] - 16 / 9) < 0.01


def test_batch_images_fall_back_to_the_server():
    _patch_cache()
    from backend import batch_art

    def no_key(tmdb_id, is_tv):
        raise RuntimeError("TMDB_API_KEY not set")
    batch_art._images = no_key
    got = batch_art.title_images("k1", 123, False)
    assert got["source"] == "server"
    assert got["backdrops"][0]["url"].startswith("/api/backdrop/k1?raw=1")
    assert got["logos"][0]["url"].startswith("/api/logo/k1?raw=1")
    got = batch_art.title_images("k1", None, True)  # no TMDb id at all
    assert got["backdrops"]
    assert batch_art.title_images("nothing", None, False).get("backdrops") in (None, [])


def test_batch_images_prefer_tmdb():
    _patch_cache()
    from backend import batch_art
    batch_art._images = lambda tmdb_id, is_tv: {"backdrops": [{"url": "https://image.tmdb.org/t/p/original/a.jpg", "has_text": False}], "logos": []}
    got = batch_art.title_images("k1", 5, False)
    assert got["backdrops"][0]["url"].startswith("https://image.tmdb.org")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
