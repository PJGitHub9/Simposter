import os
import uuid
import time
from pathlib import Path
from urllib.parse import quote
import requests
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse

from ..config import settings, logger
from .. import kometa_assets

router = APIRouter()

_UPLOAD_PREFIXES = {"background": "bg", "logo": "logo"}

_UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
_MAX_UPLOAD_BYTES = 30 * 1024 * 1024


@router.post("/upload/background")
async def api_upload_background(file: UploadFile = File(...), kind: str = Form("background")):
    prefix = _UPLOAD_PREFIXES.get(kind, "bg")
    # Only image types are kept: the file is served back from this site, so an
    # uploaded .html or .svg would run as a page of Simposter.
    ext = os.path.splitext(file.filename or "")[1].lower() or ".jpg"
    if ext not in _UPLOAD_EXTENSIONS:
        raise HTTPException(400, "Upload a JPG, PNG or WebP image")
    content = await file.read(_MAX_UPLOAD_BYTES + 1)
    if len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The image is larger than 30 MB")
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
    except Exception:
        raise HTTPException(400, "Upload a JPG, PNG or WebP image")
    # Two uploads in the same millisecond used to get the same name.
    fname = f"{prefix}_{int(time.time()*1000)}_{uuid.uuid4().hex[:8]}{ext}"
    path = os.path.join(settings.UPLOAD_DIR, fname)

    with open(path, "wb") as f:
        f.write(content)

    return {"url": f"/api/uploaded/{fname}"}

@router.get("/uploaded/{filename}")
def api_uploaded(filename: str):
    if filename != os.path.basename(filename) or filename in ("", ".", ".."):
        raise HTTPException(404)
    path = os.path.join(settings.UPLOAD_DIR, filename)
    if not os.path.isfile(path):
        raise HTTPException(404)
    return FileResponse(path)


# ---------------------------------------------------------------------------
# Kometa Creator background textures — referenced live from
# Kometa-Team/Defaults-Image-Creation (create_defaults/@base/, MIT licensed)
# rather than vendored, so upstream additions show up without a re-vendor pass.
# The frontend uses the returned raw.githubusercontent.com URL directly as the
# logo URL — the existing render pipeline already fetches arbitrary image URLs
# (rendering.py's _download_image(), with its own LRU cache/retry/SSRF check),
# so no separate serving/proxy endpoint is needed here.
#
# The directory listing itself is cached (a few hours, in memory and on disk
# via kometa_assets.py) because it
# comes from GitHub's Contents API, which is rate-limited to 60 requests/hour
# per IP unauthenticated — the actual texture images are served straight from
# raw.githubusercontent.com (a CDN, not that rate-limited API) and aren't
# affected by this. A hardcoded fallback (the set known at integration time)
# is used if the live listing fetch fails, so a transient GitHub hiccup or a
# hit rate limit degrades to "slightly stale list" rather than an empty one.
# ---------------------------------------------------------------------------
_KOMETA_TEXTURES_API_URL = (
    "https://api.github.com/repos/Kometa-Team/Defaults-Image-Creation/"
    "contents/create_defaults/%40base"
)
_KOMETA_TEXTURES_RAW_BASE = (
    "https://raw.githubusercontent.com/Kometa-Team/Defaults-Image-Creation/"
    "main/create_defaults/%40base/"
)
_KOMETA_TEXTURES_FALLBACK_NAMES = [
    "amethyst", "aqua", "blue", "forest", "fuchsia", "gold", "gray", "green",
    "navy", "ocean", "olive", "orchid", "orig", "pink", "plum", "purple",
    "red", "rust", "salmon", "sand", "stb", "tan",
]
_kometa_textures_cache: dict = {}


def _fetch_kometa_texture_names() -> list[str]:
    resp = requests.get(_KOMETA_TEXTURES_API_URL, timeout=10, headers={"Accept": "application/vnd.github+json"})
    resp.raise_for_status()
    data = resp.json()
    return sorted(
        Path(item["name"]).stem
        for item in data
        if item.get("type") == "file" and item.get("name", "").lower().endswith(".png")
    )


@router.get("/kometa-textures")
def api_list_kometa_textures():
    """List available Kometa Creator background textures as {name, url} pairs,
    refreshing the live GitHub listing at most every few hours (kept on disk
    across restarts, kometa_assets.py)."""
    names = kometa_assets.cached_listing(
        "textures", _kometa_textures_cache, _fetch_kometa_texture_names, _KOMETA_TEXTURES_FALLBACK_NAMES
    ) or _KOMETA_TEXTURES_FALLBACK_NAMES
    return {"textures": [{"name": n, "url": f"{_KOMETA_TEXTURES_RAW_BASE}{n}.png"} for n in names]}


# ---------------------------------------------------------------------------
# Kometa Creator logo library — same live-reference pattern as the textures
# above, against the same repo's categorized logos_* directories
# (create_defaults/logos_chart/, logos_genre/, etc., MIT licensed). One cache
# entry per category, fetched lazily (only once a category is actually
# selected in the UI) rather than eagerly listing all ~15 directories.
# ---------------------------------------------------------------------------
_KOMETA_LOGO_CATEGORIES = [
    "aspect", "award", "chart", "content_rating", "country", "franchise",
    "genre", "network", "playlist", "resolution", "seasonal", "streaming",
    "studio", "universe", "video_format",
]
_KOMETA_LOGOS_API_URL_TMPL = (
    "https://api.github.com/repos/Kometa-Team/Defaults-Image-Creation/"
    "contents/create_defaults/logos_{category}"
)
_KOMETA_LOGOS_RAW_BASE_TMPL = (
    "https://raw.githubusercontent.com/Kometa-Team/Defaults-Image-Creation/"
    "main/create_defaults/logos_{category}/"
)
_kometa_logos_cache: dict = {}


@router.get("/kometa-logo-categories")
def api_list_kometa_logo_categories():
    return {"categories": _KOMETA_LOGO_CATEGORIES}


def _fetch_kometa_logo_items(category: str) -> list[dict]:
    url = _KOMETA_LOGOS_API_URL_TMPL.format(category=category)
    resp = requests.get(url, timeout=10, headers={"Accept": "application/vnd.github+json"})
    resp.raise_for_status()
    data = resp.json()
    raw_base = _KOMETA_LOGOS_RAW_BASE_TMPL.format(category=category)
    files = sorted(
        (item["name"] for item in data if item.get("type") == "file" and item.get("name", "").lower().endswith((".png", ".webp"))),
        key=str.lower,
    )
    return [{"name": Path(f).stem, "url": f"{raw_base}{quote(f)}"} for f in files]


@router.get("/kometa-logos/{category}")
def api_list_kometa_logos(category: str):
    """List logos in one Kometa default logo category as {name, url} pairs,
    refreshing the live GitHub listing at most every few hours per category."""
    if category not in _KOMETA_LOGO_CATEGORIES:
        raise HTTPException(404, "Unknown logo category")

    items = kometa_assets.cached_listing(
        f"logos_{category}", _kometa_logos_cache, lambda: _fetch_kometa_logo_items(category), []
    )
    return {"logos": items}
