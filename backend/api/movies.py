import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional
from pathlib import Path
import os
import sqlite3
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Body, Query
from fastapi.responses import Response, FileResponse, JSONResponse
from pydantic import BaseModel
from PIL import Image

import requests
from ..config import settings, plex_headers, logger, get_plex_movies, get_movie_tmdb_id, plex_session, POSTER_CACHE_DIR, LOGO_CACHE_DIR, ART_CACHE_DIR, SQUARE_ART_CACHE_DIR, THUMB_ART_CACHE_DIR, get_reuse_cached_poster_days, purge_stale_render_cache_by_tmdb, get_library_group_members, get_library_group_preferred_server, get_library_group_merge_enabled, extract_tmdb_id_from_metadata, extract_media_paths_from_metadata, extract_tvdb_id_from_metadata, normalize_collection_title
from .. import cache, database as db, poster_drift, scan_progress
from .art_cache import make_art_cache
from ..schemas import Movie, MovieTMDbResponse, LabelsResponse, LabelsRemoveRequest
from ..tmdb_client import get_images_for_movie, get_movie_details, get_movie_external_ids, search_collection, get_collection_images, TMDBError
from ..fanart_client import get_images_for_movie as get_fanart_images, get_logos_for_movie as get_fanart_logos
from .. import tvdb_client
from .tv_shows import _get_plex_tv_shows, api_tv_show_labels
from ..middleware.validation import (
    validate_rating_key,
    validate_tmdb_id,
    validate_library_id,
    validate_labels
)
from ..save_paths import resolve_save_root

router = APIRouter()

scan_status = {
    "state": "idle",
    "total": 0,
    "processed": 0,
    "current": "",
    "started_at": None,
    "finished_at": None,
    "error": None,
}


# Local Assets can hold thousands of saved posters, and every listing/resend request
# used to re-open and re-parse every single file from scratch — on network-backed
# storage (NFS/SMB volumes, common for these self-hosted setups) that made "Refresh"
# visibly slow. Cache metadata per file, keyed by (mtime, size) so it's invalidated
# automatically the moment a file actually changes, without needing a TTL or an
# explicit cache-clear button. Lives for the life of the backend process.
_image_metadata_cache: dict = {}  # path_str -> (mtime, size, metadata)


def _read_image_metadata(file_path: Path, stat_result: Optional[os.stat_result] = None) -> dict:
    """
    Read library metadata from image file (cached — see _image_metadata_cache above).

    Args:
        file_path: path to the saved poster
        stat_result: pass this in if the caller already has a fresh os.stat() for the
            file (e.g. from an os.walk loop) to avoid a second stat() call.
    """
    path_str = str(file_path)
    try:
        stat_result = stat_result or file_path.stat()
    except OSError:
        stat_result = None

    if stat_result is not None:
        cached = _image_metadata_cache.get(path_str)
        if cached and cached[0] == stat_result.st_mtime and cached[1] == stat_result.st_size:
            return cached[2]

    metadata = _read_image_metadata_uncached(file_path)

    if stat_result is not None:
        _image_metadata_cache[path_str] = (stat_result.st_mtime, stat_result.st_size, metadata)
    return metadata


def _read_image_metadata_uncached(file_path: Path) -> dict:
    """
    Actually read library metadata from an image file's embedded PNG/EXIF data.
    Returns dict with library_id, library_name, movie_title, movie_year, rating_key,
    and is_tv if found. Called through _read_image_metadata()'s cache, not directly.
    """
    try:
        img = Image.open(file_path)

        # Try to extract from PNG metadata first
        if hasattr(img, 'text'):
            library_id = img.text.get('simposter_library_id')
            library_name = img.text.get('simposter_library_name')
            movie_title = img.text.get('simposter_movie_title')
            movie_year = img.text.get('simposter_movie_year')
            rating_key = img.text.get('simposter_rating_key')
            is_tv = img.text.get('simposter_is_tv')
            if library_id or movie_title:
                result = {}
                if library_id:
                    result['library_id'] = library_id
                    result['library_name'] = library_name or library_id
                if movie_title:
                    result['movie_title'] = movie_title
                if movie_year:
                    result['movie_year'] = movie_year
                if rating_key:
                    result['rating_key'] = rating_key
                    result['is_tv'] = is_tv == '1'
                return result

        # Try from EXIF data (for JPEG files)
        try:
            exif = img.getexif()
            if exif and 0x9286 in exif:  # UserComment field
                import json
                user_comment = exif[0x9286]
                # Handle both bytes and string
                if isinstance(user_comment, bytes):
                    user_comment = user_comment.decode('utf-8', errors='ignore')
                try:
                    metadata = json.loads(user_comment)
                    library_id = metadata.get('simposter_library_id')
                    library_name = metadata.get('simposter_library_name')
                    movie_title = metadata.get('simposter_movie_title')
                    movie_year = metadata.get('simposter_movie_year')
                    rating_key = metadata.get('simposter_rating_key')
                    is_tv = metadata.get('simposter_is_tv')
                    if library_id or movie_title:
                        result = {}
                        if library_id:
                            result['library_id'] = library_id
                            result['library_name'] = library_name or library_id
                        if movie_title:
                            result['movie_title'] = movie_title
                        if movie_year:
                            result['movie_year'] = movie_year
                        if rating_key:
                            result['rating_key'] = rating_key
                            result['is_tv'] = is_tv == '1'
                        return result
                except (json.JSONDecodeError, TypeError):
                    pass
        except (AttributeError, UnicodeDecodeError) as e:
            logger.debug("Failed to extract poster metadata: %s", e)

        # Try from img.info dict (fallback)
        if hasattr(img, 'info'):
            library_id = img.info.get('simposter_library_id')
            library_name = img.info.get('simposter_library_name')
            movie_title = img.info.get('simposter_movie_title')
            movie_year = img.info.get('simposter_movie_year')
            rating_key = img.info.get('simposter_rating_key')
            is_tv = img.info.get('simposter_is_tv')
            if library_id or movie_title:
                result = {}
                if library_id:
                    result['library_id'] = library_id
                    result['library_name'] = library_name or library_id
                if movie_title:
                    result['movie_title'] = movie_title
                if movie_year:
                    result['movie_year'] = movie_year
                if rating_key:
                    result['rating_key'] = rating_key
                    result['is_tv'] = is_tv == '1'
                return result

        return {}
    except Exception as e:
        logger.debug(f"[METADATA] Failed to read metadata from {file_path}: {e}")
        return {}


def _poster_cache_path(rating_key: str) -> Optional[Path]:
    cache_dir = Path(POSTER_CACHE_DIR)
    for ext in ("jpg", "jpeg", "png", "webp"):
        candidate = cache_dir / f"{rating_key}.{ext}"
        if candidate.exists():
            return candidate
    return None


def _poster_cache_url(rating_key: str, cached: Path) -> str:
    ts = int(cached.stat().st_mtime)
    return f"/api/movie/{rating_key}/poster?raw=1&v={ts}"


def _save_poster_cache(rating_key: str, content: bytes, content_type: str) -> Optional[Path]:
    """Cached for display only, so stored 1000px tall (cache_images.py)."""
    from ..cache_images import write_display
    return write_display(Path(POSTER_CACHE_DIR), str(rating_key), content, "poster")


def poster_thumbnail(source: Path, max_height: int = 600, quality: int = 82) -> Optional[Path]:
    """Small JPEG copy of a cached poster for grid tiles. A poster Simposter
    sent is a 2000x3000 render of several MB, and Plex/Jellyfin return it at
    that size, so a page of tiles used to download hundreds of MB. Stored in
    the cache folder's thumbs/ subfolder, named after the source file, and
    regenerated when the source is newer. Returns None on failure (callers then
    serve the full file)."""
    thumb_path = source.parent / "thumbs" / f"{source.stem}.jpg"
    try:
        if thumb_path.exists() and thumb_path.stat().st_mtime >= source.stat().st_mtime:
            return thumb_path
        from PIL import Image
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as img:
            img = img.convert("RGB")
            if img.height > max_height:
                img = img.resize((max(1, round(img.width * max_height / img.height)), max_height), Image.LANCZOS)
            tmp = thumb_path.with_suffix(".tmp")
            img.save(tmp, "JPEG", quality=quality, optimize=True)
            tmp.replace(thumb_path)
        return thumb_path
    except Exception as e:
        logger.debug("[CACHE] Could not make a poster thumbnail for %s: %s", source.name, e)
        return None


def _remove_poster_cache(rating_key: str):
    cache_dir = Path(POSTER_CACHE_DIR)
    removed = False
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = cache_dir / f"{rating_key}.{ext}"
        if p.exists():
            try:
                p.unlink()
                removed = True
            except OSError as e:
                logger.warning("Failed to remove cached poster %s: %s", p, e)
    return removed


_LOGO_CACHE_DIR = Path(LOGO_CACHE_DIR)

# Logo and backdrop ("art") are both single-image-per-item Plex assets synced via
# the same metadata Image[] array shape -- see art_cache.py's make_art_cache().
_logo_cache_path, _logo_cache_url, _save_logo_cache, fetch_and_cache_logo, _logo_thumbnail = make_art_cache(
    LOGO_CACHE_DIR, "logo", "clearLogo"
)
_art_cache_path, _art_cache_url, _save_art_cache, fetch_and_cache_backdrop, _art_thumbnail = make_art_cache(
    ART_CACHE_DIR, "backdrop", "art", direct_endpoint="art"
)
# type="backgroundSquare" confirmed against python-plexapi's SquareArtUrlMixin source
# (self.images filtered by that type) -- direct_endpoint="squareArt" is tried first,
# matching the pattern that already proved necessary for backdrops (the Image[]
# lookup alone wasn't reliable there).
_square_art_cache_path, _square_art_cache_url, _save_square_art_cache, fetch_and_cache_square_art, _square_art_thumbnail = make_art_cache(
    SQUARE_ART_CACHE_DIR, "square-art", "backgroundSquare", direct_endpoint="squareArt"
)
# Thumb Art: Jellyfin/Emby's 16:9 "Thumb" image. Plex has no such slot, so the
# cache never queries Plex for it (plex_supported=False). Not stored in
# movie_cache/tv_cache or fetched by scans -- the Thumb Art page loads each tile
# on demand through api_thumb_art() below, which caches it on disk.
_thumb_art_cache_path, _thumb_art_cache_url, _save_thumb_art_cache, fetch_and_cache_thumb_art, _thumb_art_thumbnail = make_art_cache(
    THUMB_ART_CACHE_DIR, "thumb-art", "jellyfinThumb", plex_supported=False
)


def _fetch_and_cache_poster_from_media_server(rating_key: str, server_id: str) -> Optional[Path]:
    """Poster fetch for a non-Plex item (Jellyfin/Emby) -- routes through
    MediaServerClient.download_image() instead of the Plex-only logic below.
    See art_cache.py's near-identical branch for Logo/Backdrop/Square Art;
    posters have their own separate cache/fetch functions (predating
    art_cache.py's factory) so this can't just reuse that one."""
    try:
        from ..media_server import get_client, ImageType
        client = get_client(server_id)
        if not client:
            return None
        data = client.download_image(rating_key, ImageType.POSTER)
        if not data:
            return None
        saved = _save_poster_cache(rating_key, data, "image/jpeg")
        if saved:
            proxy_url = _poster_cache_url(rating_key, saved)
            try:
                cache.update_poster(rating_key, proxy_url)
            except (sqlite3.Error, AttributeError) as e:
                logger.debug("[CACHE] update_poster failed for %s: %s", rating_key, e, exc_info=True)
        return saved
    except Exception as e:
        logger.debug("Non-Plex poster fetch failed for %s (server=%s): %s", rating_key, server_id, e)
        return None


def _prewarm_streaming_providers_async(items: List[dict], media_type: str) -> None:
    """Warm the streaming-provider cache for newly scanned items, off the scan's
    own thread.

    This used to run inline, one TMDb call per new item, before the scan could
    move on to collections -- with TMDb's client-side rate limit (40 req/10s,
    a blocking sleep) a library whose items all counted as "new" (e.g. just
    re-added) stalled the scan silently for minutes with the progress bar
    frozen. It also ran even when no overlay used a streaming-platform badge,
    i.e. pure wasted calls. Now it's skipped entirely unless a badge needs it,
    and otherwise runs in a daemon thread -- a render that needs a provider
    before this finishes simply fetches it on demand as before.
    """
    try:
        overlay_region = None
        for cfg in db.get_all_overlay_configs():
            if any(e.get("type") == "streaming_platform_badge" for e in cfg.get("elements", [])):
                overlay_region = cfg.get("streaming_region") or "US"
                break
    except Exception:
        return
    if not overlay_region:
        return
    tmdb_ids = [int(i["tmdb_id"]) for i in items if i.get("tmdb_id")]
    if not tmdb_ids:
        return

    def _run():
        from ..tmdb_client import get_watch_providers
        for tmdb_id in tmdb_ids:
            try:
                get_watch_providers(tmdb_id, media_type, overlay_region)
            except Exception:
                pass  # best-effort only
        logger.info("[SCAN] Pre-warmed streaming providers for %d %s item(s)", len(tmdb_ids), media_type)

    import threading
    threading.Thread(target=_run, name=f"streaming-prewarm-{media_type}", daemon=True).start()


_ASSET_VERSION_FILES = {
    "poster": (POSTER_CACHE_DIR, "thumbver"),
    "logo": (LOGO_CACHE_DIR, "logover"),
    "backdrop": (ART_CACHE_DIR, "artver"),
}


def _asset_version_file(kind: str, rating_key: str) -> Path:
    folder, ext = _ASSET_VERSION_FILES[kind]
    return Path(folder) / f"{rating_key}.{ext}"


def asset_changed_on_server(kind: str, rating_key: str, version: Optional[str]) -> bool:
    """True when the server's current version of an item's poster/logo/backdrop
    differs from the one recorded when we last cached it. Plex: the image path,
    which ends in the item's update timestamp. Jellyfin/Emby: the image tag.
    Lets a normal scan re-download only art changed outside Simposter (Kometa
    overlays, manual edits) without a full force refresh (Quirk #152).
    The first time a version is seen it's just recorded, not treated as a
    change, so upgrading doesn't trigger a one-off full re-download."""
    if not version:
        return False
    f = _asset_version_file(kind, rating_key)
    try:
        old = f.read_text().strip()
    except OSError:
        record_asset_version(kind, rating_key, version)
        return False
    return old != version


def record_asset_version(kind: str, rating_key: str, version: Optional[str]) -> None:
    if not version:
        return
    try:
        _asset_version_file(kind, rating_key).write_text(version)
    except OSError:
        pass


_ABSENT_DIRS = {"logo": LOGO_CACHE_DIR, "backdrop": ART_CACHE_DIR, "square_art": SQUARE_ART_CACHE_DIR}


def fetch_unless_absent(kind: str, fetch, rating_key: str, stamp: Optional[str], force_refresh: bool) -> Optional[Path]:
    """Scan-time fetch of a Plex logo/backdrop/square art that skips items Plex
    already said have none, until the item changes. `stamp` is the item's
    poster path, which ends in its update time (Plex bumps it when any of its
    art changes, Quirk #152). Before v1.9.59 every scan asked Plex again for
    every item without the image: one or two requests per item per kind."""
    marker = Path(_ABSENT_DIRS[kind]) / f"{rating_key}.none"
    if not force_refresh and stamp:
        try:
            if marker.read_text().strip() == stamp:
                return None
        except OSError:
            pass
    path = fetch(rating_key, force_refresh=force_refresh)
    try:
        if path:
            marker.unlink(missing_ok=True)
        elif stamp and getattr(fetch, "was_absent", lambda: False)():
            marker.write_text(stamp)
    except OSError:
        pass
    return path


def poster_changed_on_server(rating_key: str, version: Optional[str]) -> bool:
    return asset_changed_on_server("poster", rating_key, version)


def record_poster_version(rating_key: str, version: Optional[str]) -> None:
    record_asset_version("poster", rating_key, version)


_collection_stats_lock = threading.Lock()


def cache_collection_poster(rating_key: str, server_id: str, version: Optional[str],
                            stats: Optional[dict] = None) -> Optional[str]:
    """Scan-time poster cache for one collection (Quirk #248): keeps the cached
    copy while the server reports the same poster version, otherwise downloads
    it. Returns the cached poster's URL, or None when nothing could be fetched
    (the caller keeps its fetch-on-view URL). Never raises."""
    try:
        cached = _poster_cache_path(rating_key)
        if cached and not poster_changed_on_server(rating_key, version):
            return _poster_cache_url(rating_key, cached)
        path = fetch_and_cache_poster(rating_key, force_refresh=bool(cached), server_id_hint=server_id)
        if not path:
            return None
        record_poster_version(rating_key, version)
        if stats is not None:
            with _collection_stats_lock:
                stats["downloaded"] = stats.get("downloaded", 0) + 1
        return _poster_cache_url(rating_key, path)
    except Exception as e:
        logger.debug("[SCAN] Collection poster %s (%s) failed: %s", rating_key, server_id, e)
        return None


def fetch_and_cache_poster(rating_key: str, force_refresh: bool = False, server_id_hint: Optional[str] = None) -> Optional[Path]:
    """
    Fetch poster from cache or Plex and store it. Returns cached file path or None.

    server_id_hint: an explicit server_id to use instead of looking one up via
    db.get_server_id_for_rating_key(). Needed for a TV season's own rating_key --
    only the SERIES-level item ever gets scanned into a row with a server_id;
    a season's item id has no row of its own, so the DB lookup silently falls
    back to its 'plex-1' default and a Jellyfin season's poster fetch would
    wrongly target Plex (404) instead of the real server. The caller (the
    manual editor) already knows which server it's viewing and can pass it
    straight through instead of relying on a lookup that can't succeed for
    this rating_key shape.
    """
    if force_refresh:
        _remove_poster_cache(rating_key)
    else:
        # Only use cached version if not forcing refresh
        cached = _poster_cache_path(rating_key)
        if cached:
            return cached

    server_id = server_id_hint or db.get_server_id_for_rating_key(rating_key)
    if server_id != "plex-1":
        return _fetch_and_cache_poster_from_media_server(rating_key, server_id)

    # Add cache-busting parameter when force refreshing to bypass Plex's cache
    import time
    cache_buster = f"?t={int(time.time())}" if force_refresh else ""
    direct = f"{settings.PLEX_URL}/library/metadata/{rating_key}/thumb{cache_buster}"

    # Try direct poster URL
    try:
        r = plex_session.get(direct, headers=plex_headers(), timeout=5)
        if r.status_code == 200:
            content_type = r.headers.get('content-type', 'image/jpeg')
            saved = _save_poster_cache(rating_key, r.content, content_type)
            if saved:
                # Store the Simposter proxy URL in cache, not the direct Plex URL
                proxy_url = _poster_cache_url(rating_key, saved)
                try:
                    cache.update_poster(rating_key, proxy_url)
                except (sqlite3.Error, AttributeError) as e:
                    logger.debug("[CACHE] update_poster failed for %s: %s", rating_key, e, exc_info=True)
            return saved
    except Exception as e:
        logger.debug(f"Failed to fetch poster directly for {rating_key}: {e}")

    # Fallback: parse metadata for thumb path
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)
        for video in root.findall(".//Video"):
            thumb = video.get("thumb")
            if thumb:
                thumb_url = f"{settings.PLEX_URL}{thumb}"
                poster_r = plex_session.get(thumb_url, headers=plex_headers(), timeout=5)
                if poster_r.status_code == 200:
                    content_type = poster_r.headers.get('content-type', 'image/jpeg')
                    saved = _save_poster_cache(rating_key, poster_r.content, content_type)
                    if saved:
                        # Store the Simposter proxy URL in cache, not the direct Plex URL
                        proxy_url = _poster_cache_url(rating_key, saved)
                        try:
                            cache.update_poster(rating_key, proxy_url)
                        except (sqlite3.Error, AttributeError) as e:
                            logger.debug("[CACHE] update_poster failed for %s: %s", rating_key, e, exc_info=True)
                    return saved
    except Exception as e:
        logger.debug(f"Failed to fetch poster via metadata for {rating_key}: {e}")

    return None


@router.get("/test-plex-connection")
def test_plex_connection(plex_url: str = None, plex_token: str = None):
    """Test Plex server connection and return diagnostics."""
    from ..config import SECRET_MASK

    # Use provided parameters or fall back to settings. If the caller echoed back the
    # masked placeholder (Settings UI never sees the real saved token), treat that the
    # same as "not provided" so we test the actual stored token instead of the literal
    # placeholder string.
    #
    # Strip a trailing slash the same way _apply_runtime_settings() does for the saved
    # value (settings.PLEX_URL) -- this endpoint additionally accepts a raw `plex_url`
    # query param straight from whatever's currently typed in the URL field (Settings'
    # "Test Connection" button and the onboarding wizard both call it this way, before
    # the value is ever saved/normalized), so it needs the same normalization applied
    # here too. Without it, a URL typed/pasted with a trailing "/" builds a double-slash
    # path below (".../32400//library/sections") that 404s -- this is exactly why a
    # freshly-typed URL can connect fine once (e.g. during initial setup, if it happened
    # not to have a trailing slash that time) but fail on a later re-test that does.
    test_url = (plex_url or settings.PLEX_URL or "").rstrip("/")
    typed_token = plex_token if (plex_token and plex_token != SECRET_MASK) else ""
    test_token = typed_token
    if not typed_token:
        # The saved token is only ever sent to the saved Plex address. This is a
        # GET, so any web page could otherwise make Simposter send it elsewhere.
        from ..config import same_origin
        if test_url and settings.PLEX_TOKEN and not same_origin(test_url, settings.PLEX_URL):
            return {"status": "error", "error": "Address changed",
                    "message": "enter the Plex token again to test a different address",
                    "plex_url": test_url, "has_token": False, "sections": []}
        test_token = settings.PLEX_TOKEN

    if not test_url:
        # A Jellyfin/Emby-only install: nothing to test, not an error.
        return {"status": "not_configured", "error": "Not configured", "message": "Enter a Plex server address first",
                "plex_url": "",
                "has_token": bool(test_token), "sections": []}

    try:
        url = f"{test_url}/library/sections"
        logger.info(f"[TEST] Testing Plex connection to {test_url}")
        logger.info(f"[TEST] PLEX_VERIFY_TLS = {settings.PLEX_VERIFY_TLS}")

        headers = {"X-Plex-Token": test_token} if test_token else {}
        r = plex_session.get(url, headers=headers, timeout=10)
        r.raise_for_status()

        root = ET.fromstring(r.text)
        sections = []
        for directory in root.findall(".//Directory"):
            sections.append({
                "title": directory.get("title"),
                "key": directory.get("key"),
                "type": directory.get("type")
            })

        return {
            "status": "ok",
            "plex_url": test_url,
            "has_token": bool(test_token),
            "verify_tls": settings.PLEX_VERIFY_TLS,
            "sections": sections
        }
    except requests.exceptions.SSLError as e:
        logger.error(f"[TEST] SSL Error: {e}")
        return {
            "status": "error",
            "error": "SSL Certificate Error",
            "message": f"SSL verification failed. Try setting PLEX_VERIFY_TLS=false in your .env file. Error: {str(e)}",
            "plex_url": test_url,
            "verify_tls": settings.PLEX_VERIFY_TLS
        }
    except requests.exceptions.ConnectionError as e:
        logger.error(f"[TEST] Connection Error: {e}")
        hint = ""
        url_lower = test_url.lower()
        if "localhost" in url_lower or "127.0.0.1" in url_lower:
            hint = " (inside Docker containers localhost points to the container; use the host IP or host networking)"
        return {
            "status": "error",
            "error": "Connection Error",
            "message": f"Could not connect to Plex server. Check PLEX_URL and network connectivity{hint}. Error: {str(e)}",
            "plex_url": test_url
        }
    except Exception as e:
        logger.error(f"[TEST] Plex connection test failed: {e}")
        return {
            "status": "error",
            "error": str(type(e).__name__),
            "message": str(e),
            "plex_url": test_url
        }


@router.get("/plex-status")
def api_plex_status():
    """
    Lightweight Plex reachability check for the header status indicator — polled
    periodically by the frontend, so this deliberately hits the cheap, usually-
    unauthenticated `/identity` endpoint rather than `/library/sections` (what
    test_plex_connection above uses), and never raises: any failure just means "down".
    """
    if not settings.PLEX_URL:
        return {"status": "unconfigured"}

    try:
        r = plex_session.get(f"{settings.PLEX_URL}/identity", headers=plex_headers(), timeout=5)
        r.raise_for_status()
        return {"status": "up"}
    except Exception as e:
        logger.debug(f"[PLEX_STATUS] Plex unreachable: {e}")
        return {"status": "down", "message": str(e)}


def _cache_fresh(max_age_seconds: int, library_id: Optional[str] = None) -> bool:
    stats = db.get_movie_cache_stats(library_id=library_id)
    if not stats.get("count"):
        return False
    ts = stats.get("max_updated")
    if not ts:
        return False
    try:
        last = datetime.fromisoformat(ts)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError) as e:
        logger.debug("Invalid timestamp format: %s", e)
        return False
    age = (datetime.now(timezone.utc) - last).total_seconds()
    return age <= max_age_seconds


def _collections_cache_fresh(max_age_seconds: int, library_id: Optional[str] = None) -> bool:
    stats = cache.get_collection_cache_stats(library_id=library_id)
    if not stats.get("count"):
        return False
    ts = stats.get("max_updated")
    if not ts:
        return False
    try:
        last = datetime.fromisoformat(ts)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError) as e:
        logger.debug("Invalid timestamp format: %s", e)
        return False
    age = (datetime.now(timezone.utc) - last).total_seconds()
    return age <= max_age_seconds


# --- Plex Collections ---
def _get_plex_collections(lib_ids: Optional[List[str]] = None) -> List[dict]:
    """Fetch collections from Plex libraries."""
    if lib_ids is None:
        lib_ids = list(getattr(settings, "PLEX_MOVIE_LIB_IDS", []) or [settings.PLEX_MOVIE_LIBRARY_NAME])
        # TV libraries have collections too.
        lib_ids += [str(i) for i in (getattr(settings, "PLEX_TV_SHOW_LIB_IDS", []) or []) if str(i) not in lib_ids]

    items: List[dict] = []
    for lib_id in lib_ids:
        try:
            url = f"{settings.PLEX_URL}/library/sections/{lib_id}/all?type=18"
            r = plex_session.get(url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.text)

            for directory in root.findall(".//Directory"):
                key = directory.get("ratingKey")
                title = directory.get("title")
                thumb = directory.get("thumb")
                added_at = directory.get("addedAt")

                if not key or not title:
                    continue

                # Prefer cached poster if we already have it; otherwise fall back to proxy endpoint for caching
                cached = _poster_cache_path(key)
                poster_url = _poster_cache_url(key, cached) if cached else f"/api/movie/{key}/poster"

                items.append(
                    {
                        "key": key,
                        "title": title,
                        "year": None,
                        "addedAt": int(added_at) if added_at else None,
                        "poster": poster_url,
                        "library_id": lib_id,
                        # Ends in the collection's update timestamp, so it
                        # changes when its poster does (Quirk #248).
                        "image_version": thumb,
                    }
                )
        except Exception as e:
            logger.warning("[PLEX] Failed to fetch collections for library %s: %s", lib_id, e)

    logger.debug("[PLEX] Loaded %d collections from %d libraries (%s)", len(items), len(lib_ids), ",".join(lib_ids))
    return items


@router.get("/movies", response_model=List[Movie])
def api_movies(force_refresh: bool = False, max_age: int = 900, library_id: str = None, server_id: str = "plex-1", deduplicate: bool = False):
    """
    Return movies from cache. Always returns from cache - use /scan-library to refresh.
    The force_refresh parameter is deprecated but kept for backwards compatibility.

    Args:
        deduplicate: If True, removes duplicate movies with the same TMDb ID (keeps most recently added)
        server_id: which server `library_id` belongs to (Phase 8a) -- defaults to
            "plex-1" so every existing caller/URL is byte-identical to before this
            param existed. Only matters when `library_id` is itself a member of a
            Library Group; a standalone library_id with no group already resolves
            correctly via the plain-filter fallback below regardless of server.
    """
    # Normalize library_id: treat "default" or empty string as None (fetch all libraries)
    if library_id in ("default", ""):
        library_id = None

    # If this library is linked to another server's library via a Library Group
    # (Quirk #62/#64 -- Settings -> Libraries -> "Linked Libraries"), union in
    # every linked member's items instead of just this one library's rows. A
    # library with no links returns None here and falls through to the normal,
    # unmodified single-library path -- zero behavior change for every install
    # that's never linked anything.
    group_members = get_library_group_members(server_id, library_id, "movie") if library_id else None
    if group_members:
        # Not coalesced to 'plex-1' here -- get_cached_movies_multi() needs the raw
        # None to tell "no merge-winner preference set" apart from "filter to only
        # plex-1's items" when mergeItems is off (Quirk #121). It still resolves
        # None to 'plex-1' itself for the merge-winner case internally.
        preferred_server = get_library_group_preferred_server(server_id, library_id, "movie")
        merge_enabled = get_library_group_merge_enabled(server_id, library_id, "movie")
        cached = db.get_cached_movies_multi(group_members, preferred_server, merge_enabled)
    else:
        # Always return from cache (which includes labels populated by scans)
        cached = cache.get_cached_movies(library_id=library_id)

    movies = [
        {
            "key": m["rating_key"],
            "title": m["title"],
            "year": m["year"],
            "addedAt": m["addedAt"],
            "poster": m.get("poster_url"),
            "logo_url": m.get("logo_url"),
            "art_url": m.get("art_url"),
            "square_art_url": m.get("square_art_url"),
            "tmdb_id": m.get("tmdb_id"),
            "labels": m.get("labels") or [],
            "updated_at": m.get("updated_at"),
            "library_id": m.get("library_id"),
            "edition": m.get("edition"),
            "server_id": m.get("server_id"),
            "also_on": m.get("also_on"),
            "other_servers": m.get("other_servers"),
        }
        for m in cached
    ]
    from .. import poster_mode
    poster_mode.annotate(movies, server_id, library_id, "movie")

    # Deduplicate by TMDb ID if requested (keep most recently added)
    if deduplicate:
        seen_tmdb = {}
        deduped = []

        for movie in movies:
            tmdb_id = movie.get("tmdb_id")

            # If no TMDb ID, always include (can't deduplicate)
            if not tmdb_id:
                deduped.append(movie)
                continue

            # If we haven't seen this TMDb ID, add it
            if tmdb_id not in seen_tmdb:
                seen_tmdb[tmdb_id] = movie
                deduped.append(movie)
            else:
                # If this version is more recent, replace the older one
                existing = seen_tmdb[tmdb_id]
                current_added = movie.get("addedAt", 0) or 0
                existing_added = existing.get("addedAt", 0) or 0

                if current_added > existing_added:
                    # Remove old version and add new one
                    deduped.remove(existing)
                    seen_tmdb[tmdb_id] = movie
                    deduped.append(movie)
                    logger.debug(f"[DEDUPE] Replaced {existing['title']} (key={existing['key']}) with newer edition (key={movie['key']})")

        logger.info(f"[DEDUPE] Deduplication reduced {len(movies)} movies to {len(deduped)} unique movies")
        return deduped

    return movies


@router.get("/movies/labels/all")
def api_all_movie_labels(library_id: str = None):
    """Get all unique labels for a movie library (or all libraries if not specified)."""
    if library_id in ("default", ""):
        library_id = None
    
    cached = cache.get_cached_movies(library_id=library_id)
    labels_set = set()
    
    for movie in cached:
        if movie.get("labels") and isinstance(movie.get("labels"), list):
            labels_set.update(movie.get("labels"))
    
    return {"labels": sorted(list(labels_set))}


@router.get("/collections")
def api_collections(force_refresh: bool = False, library_id: str = None, server_id: str = "plex-1", media_type: str = "movie"):
    """Return collections for the specified library (or all movie libraries by
    default).

    server_id (default "plex-1", so every existing caller/URL is byte-identical
    to before this param existed -- Phase 8a's own established convention,
    Quirk #116/#120): when non-Plex, fetches Jellyfin/Emby BoxSets instead of
    Plex collections. Collections were the one media type this multi-server
    effort hadn't reached yet -- everything downstream (api_collection_tmdb(),
    the TMDb/Fanart image lookups) already works for a non-Plex collection row
    with zero changes, since those resolve purely from the cached title, not a
    live Plex fetch.

    If `library_id` belongs to a Library Group with other linked members
    (Quirk #62/#64), ALL members' collections are unioned in (via
    db.get_cached_collections_multi(), no dedup -- see its own docstring) --
    was missing entirely until now: unlike /api/movies//api/tv-shows, this
    endpoint only ever queried the single `server_id` given, so a Plex-anchored
    group's Collections page never showed a linked Jellyfin member's
    collections even after they'd been correctly scanned (Quirk #130).
    User-reported directly: "i ran a scan on my 'movies' group. jellyfin
    collections didnt show up." -- the scan worked, this read path never
    looked at what it wrote for anything beyond the one `server_id` queried."""
    if library_id in ("default", ""):
        library_id = None
    # "tv" for a TV library's own Collections page: only decides which Library
    # Group (movie or TV) the library belongs to; the cache is keyed by library id.
    media_type = "tv" if media_type == "tv" else "movie"

    lib_ids = [library_id] if library_id else None
    is_plex = server_id == "plex-1"

    def _resolve_non_plex_collection_poster(rating_key: str) -> str:
        """Mirrors _get_plex_collections()'s own poster-resolution exactly
        (prefer an already-disk-cached file, else fall back to the generic
        /api/movie/{key}/poster proxy -- collections have no dedicated poster
        endpoint of their own, see CLAUDE.md's Collections Quirk) -- but for
        a non-Plex collection, since JellyfinClient.list_collections() always
        returns poster=None (no per-item image fetch is made during listing,
        by design). Without this, a Jellyfin collection's `poster` field was
        left as a bare None/null, which the frontend's normalizePoster(null)
        turns into no src at all -- the browser never even requests the
        generic poster proxy, so fetch_and_cache_poster() (which WOULD
        correctly route to Jellyfin via db.get_server_id_for_rating_key(),
        Quirk #65) never gets a chance to run. User-reported directly, right
        after the merge fix above: "it loaded but the posters didnt load for
        collections." Plex collections never hit this gap because
        _get_plex_collections() already had this exact fallback built in from
        the start."""
        cached = _poster_cache_path(rating_key)
        return _poster_cache_url(rating_key, cached) if cached else f"/api/movie/{rating_key}/poster"

    def _collection_poster(i: dict):
        """"" for a collection the server says has no poster (Silo), so the
        grid shows a placeholder instead of requesting one that 404s. Not
        None: the cache write keeps the stored URL when given None."""
        if i.get("has_poster") is False:
            return ""
        return i.get("poster") or _resolve_non_plex_collection_poster(i["key"])

    group_members = get_library_group_members(server_id, library_id, media_type) if library_id else None
    # Same per-group toggle movies/TV already use (Quirk #120/#121) -- "merge
    # items" now also controls whether a collection present on more than one
    # linked server (matched by normalized title, _dedupe_collections_by_title())
    # collapses into one card or shows each server's own copy separately.
    merge_enabled = get_library_group_merge_enabled(server_id, library_id, media_type) if group_members else True
    # Same "Show posters from" dropdown Movies/TV already have (Quirk #85/#121),
    # now wired up for Collections too -- the merge-winner when merge_enabled,
    # or a genuine per-server filter when it isn't.
    preferred_server_id = get_library_group_preferred_server(server_id, library_id, media_type) if group_members else None
    # Manual cross-server matches from the Collections page's "Collection
    # matching" window (LibraryGroup.collectionMatchOverrides).
    match_overrides = {}
    if group_members:
        from ..config import get_library_group_for
        match_overrides = (get_library_group_for(server_id, library_id, media_type) or {}).get("collectionMatchOverrides") or {}

    if not force_refresh and _collections_cache_fresh(max_age_seconds=900, library_id=library_id):
        cached = db.get_cached_collections_multi(group_members, preferred_server_id, merge_enabled, match_overrides) if group_members else cache.get_cached_collections(library_id=library_id)
        if cached:
            return [
                {
                    "key": c.get("rating_key"),
                    "title": c.get("title"),
                    "year": c.get("year"),
                    "addedAt": c.get("addedAt"),
                    "poster": c.get("poster_url"),
                    "library_id": c.get("library_id"),
                    "server_id": c.get("server_id", "plex-1"),
                    "also_on": c.get("also_on"),
                    "other_servers": c.get("other_servers"),
                }
                for c in cached
            ]

    # A linked group needs every member actually scanned, not just the one
    # `server_id` this request happened to be made with -- fetch/persist the
    # Plex side AND every linked non-Plex member before reading the merged
    # result back, so a freshly-scanned OR freshly-fetched group always shows
    # everything regardless of which member's server_id this specific request used.
    if group_members:
        for member_server_id, member_library_id in group_members:
            if member_server_id == "plex-1":
                plex_items = _get_plex_collections([member_library_id])
                if plex_items:
                    cache.refresh_collections_from_list(plex_items)
            else:
                from ..media_server import get_client as _get_client
                member_client = _get_client(member_server_id)
                if member_client and hasattr(member_client, "list_collections"):
                    member_items = member_client.list_collections(member_library_id)
                    if member_items:
                        db.upsert_media_server_collections(member_server_id, member_library_id, [
                            {
                                "rating_key": i["key"], "title": i.get("title") or "", "year": i.get("year"),
                                "added_at": i.get("addedAt"),
                                "poster_url": _collection_poster(i),
                            }
                            for i in member_items
                        ])
        merged = db.get_cached_collections_multi(group_members, preferred_server_id, merge_enabled, match_overrides)
        return [
            {
                "key": c.get("rating_key"), "title": c.get("title"), "year": c.get("year"),
                "addedAt": c.get("addedAt"), "poster": c.get("poster_url"),
                "library_id": c.get("library_id"), "server_id": c.get("server_id", "plex-1"),
                "also_on": c.get("also_on"),
                "other_servers": c.get("other_servers"),
            }
            for c in merged
        ]

    if is_plex:
        items = _get_plex_collections(lib_ids)
        if items:
            cache.refresh_collections_from_list(items)
        for item in items:
            item["server_id"] = "plex-1"
        return items

    from ..media_server import get_client
    client = get_client(server_id)
    if not client or not hasattr(client, "list_collections"):
        return []
    items = client.list_collections(library_id)
    if items:
        # list_collections() returns the same {key, title, year, addedAt,
        # poster, library_id} API-response shape _get_plex_collections() does
        # -- upsert_media_server_collections() (like bulk_refresh_collection_cache()
        # before it) expects the DB-row shape instead (rating_key/added_at/
        # poster_url), matching upsert_media_server_movies()'s own convention.
        db.upsert_media_server_collections(server_id, library_id or "", [
            {
                "rating_key": i["key"],
                "title": i.get("title") or "",
                "year": i.get("year"),
                "added_at": i.get("addedAt"),
                "poster_url": _collection_poster(i),
            }
            for i in items
        ])
    for item in items:
        item["server_id"] = server_id
        # list_collections() itself always returns poster=None (no per-item
        # image fetch during listing) -- without this fallback the frontend's
        # normalizePoster(null) gives the <img> no src at all, so the browser
        # never even requests /api/movie/{key}/poster, meaning
        # fetch_and_cache_poster() (which WOULD correctly route to this
        # server) never runs. See _resolve_non_plex_collection_poster()'s own
        # docstring for the full story.
        item["poster"] = _collection_poster(item)
    return items


@router.delete("/cache")
def api_clear_cache():
    """Clear backend cache: DB movie_cache and on-disk poster cache."""
    try:
        # Clear DB cache
        db.clear_movie_cache()
        db.clear_tv_cache()
        db.clear_collection_cache()

        # Clear poster cache on disk
        poster_dir = Path(POSTER_CACHE_DIR)
        removed_files = 0
        if poster_dir.exists():
            for child in poster_dir.iterdir():
                if child.is_file():
                    try:
                        child.unlink()
                        removed_files += 1
                    except OSError as e:
                        logger.warning("Failed to remove cached poster file %s: %s", child, e)
        logger.info("[CACHE] Cleared movie_cache/tv_cache tables and removed %d poster files", removed_files)
        return {"status": "ok", "removed_posters": removed_files}
    except Exception as e:
        logger.error(f"[CACHE] Failed to clear cache: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't clear the cache. The log has the details.")


@router.delete("/library/{library_id}")
def api_remove_library(library_id: str):
    """
    Purge everything cache-layer for a library that's being removed in Settings
    (LibrariesTab.vue's Remove button). Deliberately scoped to what actually goes
    stale/orphaned once a library is no longer tracked: DB cache rows (movie/TV/
    collection), on-disk poster+logo cache files, and pending retry-queue entries.

    Deliberately does NOT touch poster_history (History is a record of past
    activity, kept intentionally even after the library's gone) or on-disk saved
    output files (those are the user's actual exported posters, a different and
    much more destructive thing to delete than "cache"). Settings persistence
    (actually removing the library from libraryMappings) happens separately via
    the normal POST /api/ui-settings save -- this endpoint is purely the cache
    cleanup half of "remove a library".
    """
    try:
        from .tv_shows import _remove_poster_cache as _remove_tv_poster_cache

        movies = db.get_cached_movies(library_id=library_id)
        tv_shows = db.get_cached_tv_shows(library_id=library_id)

        removed_files = 0
        for item, is_tv in [(m, False) for m in movies] + [(s, True) for s in tv_shows]:
            rating_key = item.get("rating_key")
            if not rating_key:
                continue
            removed = _remove_tv_poster_cache(rating_key, "tv") if is_tv else _remove_poster_cache(rating_key)
            if removed:
                removed_files += 1
            logo_path = _logo_cache_path(rating_key)
            if logo_path:
                try:
                    logo_path.unlink()
                    removed_files += 1
                except OSError as e:
                    logger.warning("[LIBRARY] Failed to remove cached logo %s: %s", logo_path, e)

        db.clear_movie_cache(library_id)
        db.clear_tv_cache(library_id)
        db.clear_collection_cache(library_id)
        retry_removed = db.clear_retry_queue_for_library(library_id)

        logger.info(
            "[LIBRARY] Removed library %s: %d movies, %d TV shows, %d cache files, %d retry queue entries",
            library_id, len(movies), len(tv_shows), removed_files, retry_removed
        )
        return {
            "status": "ok",
            "movies_removed": len(movies),
            "tv_shows_removed": len(tv_shows),
            "cache_files_removed": removed_files,
            "retry_queue_removed": retry_removed,
        }
    except Exception as e:
        logger.error("[LIBRARY] Failed to remove library %s: %s", library_id, e, exc_info=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't remove the library's cache. The log has the details.")


@router.get("/scan-progress")
def api_scan_progress():
    """Return last known scan progress."""
    return scan_status


@router.get("/movie/{rating_key}/tmdb", response_model=MovieTMDbResponse)
def api_movie_tmdb(rating_key: str):
    rating_key = validate_rating_key(rating_key)
    from .. import database as db
    # get_movie_tmdb_id() below is Plex-only (a direct /library/metadata/{rating_key}
    # fetch against settings.PLEX_URL) -- for a Jellyfin/Emby item id it always fails,
    # silently starving the manual editor of poster/logo candidates (EditorPane.vue
    # bails out entirely once tmdb_id comes back null). Already-known from whatever
    # scan/merge cached this row -- no live fetch needed for a non-Plex item.
    if db.get_server_id_for_rating_key(rating_key) != "plex-1":
        tmdb_id, _ = db.get_ids_for_rating_key(rating_key)
        return MovieTMDbResponse(tmdb_id=tmdb_id)
    tmdb_id = get_movie_tmdb_id(rating_key)
    return MovieTMDbResponse(tmdb_id=tmdb_id)


def _best_collection_match(title: str, results: List[dict]) -> Optional[dict]:
    """Pick the right TMDb collection out of /search/collection's results for a
    plain title like Plex's ("The Lord of the Rings"). Naive exact-string-or-
    first-result matching picks the wrong thing here: TMDb's own results for
    that exact query are, in order, 'The Making of The Lord of the Rings
    Collection' (a documentary), 'The Lord of the Rings Collection' (the
    actual trilogy), and 'The Lord of the Rings (Animated) Collection' — i.e.
    TMDb's relevance ranking is not "the main franchise first", and TMDb's own
    naming convention (an appended "Collection", sometimes with a qualifier
    prefix/suffix) means a plain title never exactly matches any real entry
    either. Normalizing away the "Collection" suffix and preferring the
    shortest name that starts with (or at minimum contains) the target title
    reliably picks the main collection over "Making of"/spin-off variants,
    which are always longer, qualified names."""
    if not results:
        return None

    normalize = normalize_collection_title
    target = normalize(title)

    exact = [r for r in results if normalize(r.get("name") or "") == target]
    if exact:
        return exact[0]

    starts_with = [r for r in results if normalize(r.get("name") or "").startswith(target)]
    if starts_with:
        return min(starts_with, key=lambda r: len(r.get("name") or ""))

    contains = [r for r in results if target in normalize(r.get("name") or "")]
    if contains:
        return min(contains, key=lambda r: len(r.get("name") or ""))

    return results[0]


@router.get("/collection/{rating_key}/tmdb", response_model=MovieTMDbResponse)
def api_collection_tmdb(rating_key: str):
    """Resolve a Plex collection to a TMDb collection ID, for the Simposter
    Creator's poster browsing. Plex collections carry no TMDb ID of their own,
    so this is a one-time title search against TMDb's /search/collection,
    cached afterward in collection_cache.tmdb_collection_id (0 = looked up,
    no match found — distinct from None/never looked up) so repeat editor
    opens for the same collection don't repeat the search."""
    rating_key = validate_rating_key(rating_key)

    cached = db.get_collection_tmdb_id(rating_key)
    if cached is not None:
        return MovieTMDbResponse(tmdb_id=cached or None)

    title = None
    with db.get_db() as conn:
        row = conn.execute("SELECT title FROM collection_cache WHERE rating_key = ?", (rating_key,)).fetchone()
        if row:
            title = row["title"]

    tmdb_collection_id = None
    if title:
        try:
            results = search_collection(title)
            best = _best_collection_match(title, results)
            if best:
                tmdb_collection_id = best.get("id")
        except TMDBError as e:
            logger.warning("[TMDB] Collection search failed for '%s': %s", title, e)

    try:
        db.set_collection_tmdb_id(rating_key, tmdb_collection_id or 0)
    except Exception as e:
        logger.debug("[DB] Failed to cache tmdb_collection_id for %s: %s", rating_key, e)

    return MovieTMDbResponse(tmdb_id=tmdb_collection_id)


@router.get("/tmdb/collection/{collection_id}/images")
def api_tmdb_collection_images(collection_id: int):
    """Poster/backdrop candidates for a TMDb collection — TMDb only (no
    Fanart/TVDB equivalent for collections), unlike the movie/TV image merge."""
    collection_id = validate_tmdb_id(collection_id)
    try:
        imgs = get_collection_images(collection_id)
    except TMDBError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "posters": imgs.get("posters") or [],
        "backdrops": imgs.get("backdrops") or [],
        "logos": [],
    }


@router.get("/tmdb/collection/{collection_id}/fanart-logos")
def api_tmdb_collection_fanart_logos(collection_id: int):
    """Franchise-wide logo/clearart candidates for a TMDb collection.

    Fanart.tv has no dedicated "collection" resource in its v3 API, but its
    contributor community tags collection-wide art (hdmovielogo, clearart,
    etc.) under the collection's own TMDb ID in the same /v3/movies/{id}
    namespace used for individual films — the endpoint is agnostic to what
    kind of TMDb ID it's given. Verified live against the LOTR collection
    (id 119): returns 12 hdmovielogo + 3 hdmovieclearart entries, none of
    which belong to any single film. `get_logos_for_movie()` already handles
    this shape unmodified — no new Fanart client code needed."""
    collection_id = validate_tmdb_id(collection_id)
    try:
        logos = get_fanart_logos(collection_id)
    except Exception as e:
        logger.warning("[FANART] Collection logo fetch failed for tmdb_collection_id=%s: %s", collection_id, e)
        logos = []
    return {"logos": logos}


def _tag_member_types(members: List[dict]) -> List[dict]:
    """Mark each member of a non-Plex collection as a movie or a show (a show is
    one the scan cached in tv_cache), so the editors know which images to load."""
    out = []
    for m in members or []:
        m = dict(m)
        m.setdefault("media_type", "tv" if db.get_cached_tv_show(str(m.get("key"))) else "movie")
        out.append(m)
    return out


@router.get("/collection/{rating_key}/movies")
def api_collection_movies(rating_key: str):
    """List the movies belonging to a Plex collection — same Plex '/children'
    pattern used for TV show seasons (api_tv_show_seasons), just returning
    <Video> (leaf/movie) elements instead of <Directory> (season) ones. Used
    by the Simposter Creator's Logo section: TMDb/Fanart have no logo image
    type for a collection itself (see get_collection_images — posters/
    backdrops only), but franchise logos on an individual member movie (e.g.
    a "THE LORD OF THE RINGS" clearlogo on the first film) often represent the
    whole series well enough to reuse as the collection's own logo. Won't be
    meaningful for a studio/genre/etc. collection with unrelated movies —
    that's a per-collection judgment call for whoever's using it, not
    something this endpoint can determine."""
    rating_key = validate_rating_key(rating_key)

    # A Jellyfin/Emby BoxSet's id isn't a real Plex rating_key -- the direct
    # XML fetch below would either 404 or time out against settings.PLEX_URL,
    # surfacing as a confusing 502 (the same class of gap already fixed for
    # api_movie_labels() just below this function). Route through the
    # already-confirmed /Items?ParentId=... pattern instead (Quirk #126/#127's
    # collections work).
    from .. import database as db
    server_id = db.get_server_id_for_rating_key(rating_key)
    if server_id != "plex-1":
        from ..media_server import get_client
        client = get_client(server_id)
        if not client or not hasattr(client, "list_collection_members"):
            return {"movies": []}
        return {"movies": _tag_member_types(client.list_collection_members(rating_key))}

    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/children"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        logger.warning("[PLEX] Failed to fetch movies for collection %s: %s", rating_key, e)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=502, detail="Couldn't load the collection's movies. The log has the details.")

    movies = []
    # Movies are <Video>; a collection in a TV library holds shows (<Directory>).
    for el in root.findall(".//Video") + root.findall(".//Directory"):
        key = el.get("ratingKey")
        title = el.get("title") or ""
        year = el.get("year")
        if key and title:
            movies.append({"key": key, "title": title, "year": int(year) if year and year.isdigit() else None,
                           "media_type": "movie" if el.tag == "Video" else "tv"})

    return {"movies": movies}


@router.get("/movie/{rating_key}/labels", response_model=LabelsResponse)
def api_movie_labels(rating_key: str):
    rating_key = validate_rating_key(rating_key)
    # Labels are a Plex-only concept in this app (Quirk #59/#93 -- Jellyfin/
    # Emby have no equivalent, remove_label()/add_label() are deliberate
    # no-ops for them). This endpoint was unconditionally Plex-only with no
    # server_id check at all -- already degraded gracefully (returns []
    # rather than crashing), but for a Jellyfin item it always wasted a real
    # Plex round-trip/timeout first, every time the grid fetched labels for
    # it. Skip straight to the empty result instead.
    from .. import database as db
    if db.get_server_id_for_rating_key(rating_key) != "plex-1":
        return LabelsResponse(labels=[])
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
    except Exception as e:
        logger.warning("[PLEX] Failed to fetch labels for %s: %s", rating_key, e)
        return LabelsResponse(labels=[])

    try:
        root = ET.fromstring(r.text)
    except ET.ParseError as e:
        logger.debug("Failed to parse labels XML for %s: %s", rating_key, e)
        return LabelsResponse(labels=[])

    labels = set()

    # Modern Plex: <Tag tagType="label">
    for tag in root.findall(".//Tag"):
        tag_type = (tag.get("tagType") or tag.get("type") or "").lower()
        if tag_type == "label":
            name = tag.get("tag")
            if name:
                labels.add(name)

    # Some versions: <Label tag="...">
    for tag in root.findall(".//Label"):
        name = tag.get("tag")
        if name:
            labels.add(name)

    labels_list = sorted(labels)
    try:
        cache.update_labels(rating_key, labels_list)
    except (sqlite3.Error, AttributeError) as e:
        logger.debug("[CACHE] update_labels failed for %s: %s", rating_key, e, exc_info=True)

    # Piggyback: cache media info from the same response
    try:
        from ..config import extract_media_info_from_metadata
        media_info = extract_media_info_from_metadata(r.text)
        if media_info:
            from .. import database as db
            db.update_movie_media_info(
                rating_key,
                media_info.get("video_resolution"),
                media_info.get("audio_codec"),
                media_info.get("audio_channels"),
                video_codec=media_info.get("video_codec"),
                audio_language=media_info.get("audio_language"),
                edition=media_info.get("edition"),
            )
    except Exception:
        pass  # Non-critical

    return LabelsResponse(labels=labels_list)


@router.post("/movie/{rating_key}/labels/remove")
def api_movie_labels_remove(rating_key: str, req: LabelsRemoveRequest):
    from ..config import plex_remove_label

    for label in req.labels:
        plex_remove_label(rating_key, label)
    return {"status": "ok", "removed": req.labels}


@router.get("/tmdb/{tmdb_id}/images")
def api_tmdb_images(tmdb_id: int):
    tmdb_id = validate_tmdb_id(tmdb_id)
    try:
        details = get_movie_details(tmdb_id)
        # The lookups below don't depend on each other: start them together
        # (TMDb images, Fanart, external ids and MediUX), so opening a title
        # waits for the slowest one rather than all of them in turn.
        from concurrent.futures import ThreadPoolExecutor
        from .. import poster_sources
        language_pref = db.get_setting("pref.language") or "en"
        _pool = ThreadPoolExecutor(max_workers=4)
        f_tmdb = _pool.submit(get_images_for_movie, tmdb_id, details.get("original_language"))
        f_fanart = _pool.submit(get_fanart_images, tmdb_id)
        f_ext = _pool.submit(get_movie_external_ids, tmdb_id)
        f_mdx = _pool.submit(poster_sources.mediux_art, "movie", tmdb_id, details, language_pref=language_pref)
        _pool.shutdown(wait=False)
        tmdb_imgs = f_tmdb.result()
        fanart_imgs = f_fanart.result()
        tvdb_imgs = {"posters": [], "backdrops": [], "logos": []}
        tvdb_id: Optional[int] = None

        logger.info("[TVDB] Starting TVDB lookup for movie tmdb_id=%s", tmdb_id)
        # Try to get TVDB ID from TMDB external IDs
        try:
            external_ids = f_ext.result()
            logger.info("[TVDB] Movie external IDs for tmdb_id=%s: %s", tmdb_id, external_ids)
            # For movies, TVDB might not always have an entry, so we check imdb_id first
            # TVDB movie IDs might be stored differently than TV show IDs
            tvdb_id = external_ids.get("tvdb_id")
            logger.info("[TVDB] Extracted TVDB ID: %s", tvdb_id)
        except Exception as e:
            logger.info("[TVDB] Failed to get external IDs for tmdb_id=%s: %s", tmdb_id, e)
            tvdb_id = None

        # Only call TVDB if key is set and we have an id
        if tvdb_id and settings.TVDB_API_KEY:
            try:
                logger.debug("[TVDB] Fetching movie images for tvdb_id=%s", tvdb_id)
                tvdb_imgs = tvdb_client.get_movie_images(int(tvdb_id))
                logger.debug("[TVDB] Movie images result: %d posters, %d logos, %d backdrops",
                            len(tvdb_imgs.get("posters", [])),
                            len(tvdb_imgs.get("logos", [])),
                            len(tvdb_imgs.get("backdrops", [])))
            except Exception as tvdb_err:
                logger.warning("[TVDB] Failed to fetch movie images for tvdb_id=%s: %s", tvdb_id, tvdb_err)
        else:
            if not tvdb_id:
                logger.debug("[TVDB] No TVDB ID found for tmdb_id=%s", tmdb_id)
            if not settings.TVDB_API_KEY:
                logger.debug("[TVDB] TVDB_API_KEY not configured")

        # Get API order from settings
        from ..api.ui_settings import _read_settings
        try:
            ui_settings = _read_settings(include_env=False)
            api_order = ui_settings.apiOrder or ["tmdb", "fanart", "tvdb"]
        except (AttributeError, ImportError, sqlite3.Error) as e:
            logger.debug("Failed to load API order from settings: %s", e)
            api_order = ["tmdb", "fanart", "tvdb"]

        # Build image sources dictionary
        image_sources = {
            "tmdb": {"logos": tmdb_imgs.get("logos") or [], "posters": tmdb_imgs.get("posters") or [], "backdrops": tmdb_imgs.get("backdrops") or []},
            "fanart": {"logos": fanart_imgs.get("logos") or [], "posters": fanart_imgs.get("posters") or [], "backdrops": fanart_imgs.get("backdrops") or []},
            "tvdb": {"logos": tvdb_imgs.get("logos") or [], "posters": tvdb_imgs.get("posters") or [], "backdrops": tvdb_imgs.get("backdrops") or []}
        }

        # Merge images based on API order
        merged_logos = []
        merged_backdrops = []
        mdx_art = f_mdx.result()
        mediux_backdrops = mdx_art["backdrops"]

        for source in api_order:
            if source in image_sources:
                merged_logos.extend(image_sources[source]["logos"])
                merged_backdrops.extend(image_sources[source]["backdrops"])
            elif source == "mediux":
                merged_backdrops.extend(mediux_backdrops)
                merged_logos.extend(mdx_art["logos"])
        if "mediux" not in api_order:
            merged_backdrops.extend(mediux_backdrops)
            merged_logos.extend(mdx_art["logos"])

        # Posters: the same ordered list batch/webhook renders pick from (all sources).
        merged_posters = poster_sources.movie_posters(
            tmdb_id, details, tmdb_imgs, language_pref=language_pref,
            prefetched={"tvdb": tvdb_imgs, "fanart": fanart_imgs or {}},
        )

        logger.info(
            "[IMAGES] Movie tmdb_id=%s posters=%d backdrops=%d logos=%d",
            tmdb_id,
            len(merged_posters),
            len(merged_backdrops),
            len(merged_logos),
        )

        return {
            "posters": merged_posters,
            "backdrops": merged_backdrops,
            "logos": merged_logos,
            # Finished MediUX artwork, offered as-is on the Square Art / Thumb Art pages.
            "mediux_square_art": mdx_art["square_art"],
            "mediux_thumbs": mdx_art["thumbs"],
        }
    except TMDBError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/movie/{rating_key}/poster")
def api_movie_poster(rating_key: str, request: Request, meta: bool = False, raw: bool = False, force_refresh: bool = False, server_id: Optional[str] = None, thumb: bool = False):
    """
    Return Plex poster, cached on disk. If `meta=1` (or Accept: application/json),
    returns {"url": "<cached endpoint>"} instead of bytes so the UI can show without re-download.
    If force_refresh is true, it will re-fetch from Plex and overwrite cache.

    server_id: optional explicit hint, passed straight to fetch_and_cache_poster()'s
    server_id_hint -- see that function's docstring for why a caller (e.g. the TV
    editor previewing a season's own poster) may need to supply this rather than
    relying on the rating_key-based DB lookup, which can't resolve a season item id.
    """

    def _cached_url(candidate: Path) -> str:
        ts = int(candidate.stat().st_mtime)
        return f"/api/movie/{rating_key}/poster?raw=1&v={ts}"

    def _return_file(candidate: Path, cache_header: str):
        resp = FileResponse(candidate)
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        resp.headers["X-Poster-Cache"] = cache_header
        return resp

    wants_json = meta or "application/json" in (request.headers.get("accept") or "").lower()
    cached = fetch_and_cache_poster(rating_key, force_refresh=force_refresh, server_id_hint=server_id)
    cache_header = "miss" if force_refresh else ("hit" if cached else "miss")

    if cached and thumb and not wants_json:
        # Grid tiles: a small copy instead of the full-size poster.
        return _return_file(poster_thumbnail(cached) or cached, cache_header)
    if cached:
        if raw and not wants_json:
            return _return_file(cached, cache_header)
        if wants_json:
            return JSONResponse({"url": _cached_url(cached)})
        return _return_file(cached, cache_header)

    # If still nothing, 404
    raise HTTPException(status_code=404, detail="Poster not found")


@router.get("/logo/{rating_key}")
def api_logo(rating_key: str, force_refresh: bool = False, meta: bool = False, is_tv: Optional[bool] = None):
    """Serve cached clearlogo file. Pass force_refresh=1 to re-fetch from the
    item's server first; that also updates the saved logo_url (its v= stamp),
    as api_backdrop() does, so the Logos grid shows the new file. meta=1
    returns {"url": ...} instead of the bytes (a single card refreshing itself)."""
    new_url = None
    if force_refresh:
        logo_path = fetch_and_cache_logo(rating_key, force_refresh=True)
        if logo_path:
            new_url = _logo_cache_url(rating_key, logo_path)
            try:
                from .. import database as db_mod
                if is_tv is None:
                    with db_mod.get_db() as conn:
                        is_tv = conn.execute("SELECT 1 FROM tv_cache WHERE rating_key = ?", (rating_key,)).fetchone() is not None
                (db_mod.update_tv_logo_url if is_tv else db_mod.update_movie_logo_url)(rating_key, new_url)
            except Exception as e:
                logger.debug("[LOGO] Failed to update cache after refresh for %s: %s", rating_key, e)
    cached = _logo_cache_path(rating_key)
    if cached:
        if meta:
            return JSONResponse({"url": new_url or _logo_cache_url(rating_key, cached)})
        resp = FileResponse(cached)
        # Safe to cache forever, same as posters (_return_file() above): every
        # caller builds this URL via _logo_cache_url()/etc with a `v=<mtime>`
        # cache-buster, so content changing always means a new URL -- this exact
        # URL's bytes genuinely never change. `no-cache` (forced revalidation on
        # every single load) was the real reason this page felt slower than
        # Movies/TV Shows even for images already seen this session -- see
        # CLAUDE.md Quirk #49's follow-up.
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    raise HTTPException(status_code=404, detail="Logo not found")


@router.get("/backdrop/{rating_key}")
def api_backdrop(rating_key: str, meta: bool = False, thumb: bool = False, force_refresh: bool = False, is_tv: bool = False):
    """Serve cached backdrop ("art") file. Pass force_refresh=1 to re-fetch from Plex first.
    If `meta=1`, returns {"url": ...} instead of bytes -- lets a single grid card refresh
    itself (mirrors /api/movie/{id}/poster's meta mode) without downloading the image just
    to discard it. If `thumb=1`, serves a small downscaled JPEG derivative instead of the
    full-resolution cached file -- see get_or_create_thumbnail()'s docstring in art_cache.py
    for why this exists (backdrops have no Plex-side pre-downscaled equivalent of posters'
    /thumb, so every grid tile was otherwise downloading the full original).

    A successful force_refresh also updates movie_cache/tv_cache.art_url -- without this, a
    per-item refresh would re-cache the file locally but the Backdrops browsing grid (which
    reads art_url from the DB via GET /api/movies|tv-shows) would never find out, the same
    gap already fixed for Square Art's equivalent endpoint (see CLAUDE.md Quirk #44)."""
    new_url = None
    if force_refresh:
        art_path = fetch_and_cache_backdrop(rating_key, force_refresh=True)
        if art_path:
            new_url = _art_cache_url(rating_key, art_path)
            try:
                from .. import database as db_mod
                if is_tv:
                    db_mod.update_tv_art_url(rating_key, new_url)
                else:
                    db_mod.update_movie_art_url(rating_key, new_url)
            except Exception as e:
                logger.debug("[BACKDROP] Failed to update cache after refresh for %s: %s", rating_key, e)
    cached = _art_cache_path(rating_key)
    if cached:
        if meta:
            return JSONResponse({"url": new_url or _art_cache_url(rating_key, cached)})
        if thumb:
            thumb_path = _art_thumbnail(rating_key, cached)
            if thumb_path:
                resp = FileResponse(thumb_path)
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return resp
        resp = FileResponse(cached)
        # Same reasoning as api_logo() above -- the URL is already mtime-versioned,
        # so it's safe (and, per real testing, meaningfully faster) to let the
        # browser cache this forever instead of revalidating on every single load.
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    raise HTTPException(status_code=404, detail="Backdrop not found")


@router.get("/square-art/{rating_key}")
def api_square_art(rating_key: str, thumb: bool = False, force_refresh: bool = False, is_tv: bool = False):
    """Serve cached square art ("backgroundSquare") file. Pass force_refresh=1 to
    re-fetch from Plex first -- lets the manual editor show what's genuinely
    currently active in Plex's squareArts slot instead of a stale/never-fetched
    local copy. If `thumb=1`, serves a small downscaled JPEG derivative instead of
    the full-resolution cached file -- particularly important here since, once an
    item has been sent, the cached file is the full 2000x2000 Simposter render
    itself (see get_or_create_thumbnail() in art_cache.py).

    A successful force_refresh also updates movie_cache/tv_cache.square_art_url --
    without this, a check here would locally cache the file but never make it
    into the Square Art browsing grid (which reads from the DB via GET
    /api/movies|tv-shows), so "refresh shows it in the modal but not in the grid"
    would recur every time, not just on the first scan after this was added."""
    if force_refresh:
        sq_path = fetch_and_cache_square_art(rating_key, force_refresh=True)
        if sq_path:
            try:
                from .. import database as db_mod
                new_url = _square_art_cache_url(rating_key, sq_path)
                if is_tv:
                    db_mod.update_tv_square_art_url(rating_key, new_url)
                else:
                    db_mod.update_movie_square_art_url(rating_key, new_url)
            except Exception as e:
                logger.debug("[SQUARE_ART] Failed to update cache after refresh for %s: %s", rating_key, e)
    cached = _square_art_cache_path(rating_key)
    if cached:
        if thumb:
            thumb_path = _square_art_thumbnail(rating_key, cached)
            if thumb_path:
                resp = FileResponse(thumb_path)
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return resp
        resp = FileResponse(cached)
        # Same reasoning as api_logo()/api_backdrop() above.
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    raise HTTPException(status_code=404, detail="Square art not found")


@router.get("/thumb-art/{rating_key}")
def api_thumb_art(rating_key: str, thumb: bool = False, force_refresh: bool = False, v: Optional[str] = None):
    """Serve a Jellyfin/Emby item's Thumb Art (16:9 "Thumb" image), fetching and
    caching it from the server the first time it's asked for (or on
    force_refresh=1). `rating_key` must be the item's Jellyfin/Emby id; a Plex
    item always 404s. `thumb=1` serves a small grid thumbnail.

    The grid requests this without a version (`v`), so those responses are
    revalidated rather than cached forever -- otherwise a newly sent Thumb Art
    would never show up in the grid (the Quirk #114 trap). Only versioned URLs
    (returned by a send) are marked immutable."""
    cached = fetch_and_cache_thumb_art(rating_key, force_refresh=force_refresh)
    if not cached:
        raise HTTPException(status_code=404, detail="Thumb art not found")
    cache_control = "public, max-age=31536000, immutable" if v else "no-cache"
    if thumb:
        thumb_path = _thumb_art_thumbnail(rating_key, cached)
        if thumb_path:
            resp = FileResponse(thumb_path)
            resp.headers["Cache-Control"] = cache_control
            return resp
    resp = FileResponse(cached)
    resp.headers["Cache-Control"] = cache_control
    return resp


@router.post("/thumb-art/status")
def api_thumb_art_status(ids: List[str] = Body(..., embed=True)):
    """Which of these Jellyfin/Emby item ids have Thumb Art (v1.9.97, the
    Thumb Art page's Missing filter). One bulk /Items request per server per
    100 ids; ImageTags.Thumb is there when the item has one.
    {"has": {id: true|false}}; ids that can't be checked are left out."""
    from ..media_server import get_client
    by_server: Dict[str, List[str]] = {}
    for rk in dict.fromkeys(str(i) for i in (ids or [])[:5000]):
        sid = db.get_server_id_for_rating_key(rk)
        if sid and sid != "plex-1":
            by_server.setdefault(sid, []).append(rk)
    has: Dict[str, bool] = {}
    for sid, keys in by_server.items():
        try:
            client = get_client(sid)
        except Exception:
            client = None
        fetch = getattr(client, "_fetch_items_by_ids", None)
        if not fetch:
            continue
        for i in range(0, len(keys), 100):
            chunk = keys[i:i + 100]
            items = fetch(chunk, fields="")
            if not items:
                continue  # the request failed: unknown, not missing
            seen = {str(it.get("Id")): bool((it.get("ImageTags") or {}).get("Thumb")) for it in items}
            for k in chunk:
                if k in seen:
                    has[k] = seen[k]
    return {"has": has}


@router.post("/movies/labels/bulk")
def api_movie_labels_bulk(movie_keys: List[str] = Body(...)):
    """Get labels for multiple movies at once."""
    try:
        results = {}
        
        # Batch process the labels to avoid individual API calls
        for movie_key in movie_keys:
            try:
                # Direct label fetching without going through the API endpoint
                url = f"{settings.PLEX_URL}/library/metadata/{movie_key}"
                r = plex_session.get(url, headers=plex_headers(), timeout=10)
                r.raise_for_status()
                
                root = ET.fromstring(r.text)
                labels_list = []
                for label in root.findall(".//Label"):
                    tag = label.get('tag', '').strip()
                    if tag:
                        labels_list.append(tag)
                
                results[movie_key] = labels_list
            except Exception as e:
                logger.debug(f"[BULK LABELS] Failed to fetch labels for {movie_key}: {e}")
                results[movie_key] = []
                
        logger.debug(f"[BULK LABELS] Successfully fetched labels for {len(results)} movies")
        return {"labels": results}
    except Exception as e:
        logger.error(f"[BULK LABELS] Failed to fetch bulk labels: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't load the labels. The log has the details.")


def _log_changed_in_plex(changed: Dict[str, List[str]]) -> None:
    """One line per scan for the art that changed in Plex since the last scan,
    e.g. "Re-downloaded art changed in Plex: 3 posters (Dune, Heat, Up), 2 logos"."""
    names = {"poster": "poster", "logo": "logo", "art": "backdrop", "backdrop": "backdrop"}
    parts = []
    for kind, keys in changed.items():
        keys = list(dict.fromkeys(keys))
        if not keys:
            continue
        titles = []
        for k in keys[:5]:
            try:
                t, _y = db.get_title_for_rating_key(str(k))
            except Exception:
                t = None
            titles.append(t or str(k))
        more = f" +{len(keys) - 5} more" if len(keys) > 5 else ""
        noun = names.get(kind, kind) + ("s" if len(keys) != 1 else "")
        parts.append(f"{len(keys)} {noun} ({', '.join(titles)}{more})")
    if parts:
        logger.info("[SCAN] Re-downloaded art changed in Plex: %s", "; ".join(parts))


def _evaluate_poster_modes(server_id: str, library_id, media_type: str) -> None:
    """Re-apply the library group's poster mode rules after its cache refresh.
    A rule failure must never fail a scan."""
    try:
        from .. import poster_mode
        poster_mode.evaluate_group(poster_mode.group_id_for(server_id, str(library_id), media_type))
    except Exception as e:
        logger.warning(f"[SCAN] Poster mode rules failed for library {library_id}: {e}")


@router.post("/scan-library")
def api_scan_library(library_id: Optional[str] = Query(None), force_poster_refresh: bool = Query(False)):
    """Comprehensive full-library sync: fetch movies, TV shows, and collections.
    If library_id provided, scan only that library.

    force_poster_refresh (default: False, changed from True): when False, a
    routine scan skips the network fetch + re-encode entirely for any item
    whose poster/logo/backdrop/square_art is already cached on disk (the
    existing fetch_and_cache_poster()/art_cache.py short-circuit, previously
    never actually reachable from a real scan since this always defaulted to
    True with no UI control to turn it off). For a 2000-movie library this is
    the difference between ~8000 real image downloads + Pillow re-encodes
    every single scan vs. only the handful that are actually new. User-
    reported as a real CPU spike + 5+ minute scan time for 2k movies -- see
    CLAUDE.md's scan-performance Quirk. Pass force_poster_refresh=true
    explicitly (the "Force Refresh All Art" action, Settings -> Libraries) to
    get the old always-refetch behavior when actually wanted (e.g. after
    bulk-changing posters directly in Plex)."""
    # Prevent multiple simultaneous scans (outside the try: the error handler
    # below would otherwise mark the scan that IS running as failed).
    if scan_status.get("state") == "running":
        logger.warning("[SCAN] Scan already in progress, rejecting new scan request")
        raise HTTPException(status_code=409, detail="Scan already in progress")
    # Running from the start, so the popup's first poll doesn't see the
    # previous scan's "done" while Plex is still listing (scan_progress, Quirk #244).
    scan_progress.start(0, "Reading the library list from Plex")
    try:
        # Normalize library_id
        if library_id in ("default", ""):
            library_id = None
        
        logger.info(f"[SCAN] Scan request for library_id={library_id}")
        # Items whose art changed in Plex since the last scan (re-downloaded);
        # logged as one line at the end instead of one per item.
        changed_in_plex: Dict[str, List[str]] = {"poster": [], "logo": [], "backdrop": []}

        # Snapshot cache keys BEFORE fetching from Plex.
        # get_plex_movies() eagerly calls cache.refresh_from_list() as a side effect,
        # so if we read the cache after calling it, new items appear already-cached
        # and are never detected as "new" — breaking auto-generate.
        pre_scan_movie_keys = {item.get("rating_key") for item in cache.get_cached_movies()}
        pre_scan_tv_keys = {item.get("rating_key") for item in cache.get_cached_tv_shows()}
        logger.debug("[SCAN] Pre-scan cache: %d movies, %d TV shows", len(pre_scan_movie_keys), len(pre_scan_tv_keys))

        # Fetch all content types
        lib_ids = [library_id] if library_id else None
        movies = get_plex_movies(library_ids=lib_ids)
        tv_shows = _get_plex_tv_shows(lib_ids=lib_ids)
        collections_list = _get_plex_collections(lib_ids=lib_ids)
        
        total_items = len(movies) + len(tv_shows) + len(collections_list)
        logger.info(f"[SCAN] Starting full library sync: {len(movies)} movies, {len(tv_shows)} TV shows, {len(collections_list)} collections")
        # One bar for the whole scan (Quirk #244): a movie is 5 units (labels +
        # four images), a show or collection 1, plus the linked Jellyfin/Emby/Silo
        # libraries scanned afterwards (their last scan's item counts).
        try:
            from .media_server import linked_scan_budget
            linked_units = linked_scan_budget(library_id)
        except Exception:
            linked_units = 0
        scan_progress.add_budget(5 * len(movies) + len(tv_shows) + len(collections_list) + linked_units)
        label_phase = scan_progress.phase(len(movies))
        art_phase = scan_progress.phase(4 * len(movies))
        tv_phase = scan_progress.phase(len(tv_shows))
        coll_phase = scan_progress.phase(len(collections_list))

        result = {
            "status": "ok",
            "movies_count": len(movies),
            "tv_shows_count": len(tv_shows),
            "collections_count": len(collections_list),
            "total_count": total_items,
        }

        # Process movies per library
        processed = 0
        movie_cache_by_lib = {}

        # Bulk fetch labels for all movies to avoid N+1 queries. Also extracts tmdb_id
        # from the same metadata response (no extra network call) -- previously this
        # scan never resolved tmdb_id at all, leaving it NULL on every movie_cache row
        # until a user happened to open that specific movie in the manual editor
        # (get_movie_tmdb_id()'s own cache.update_tmdb() side effect was the only
        # writer). That silently broke anything keyed on tmdb_id for a never-opened
        # item -- the reuseCachedPosterDays grace period (Quirk #41) and, once a
        # second server is linked, cross-server merge/dedup (Quirk #67/#120) both
        # depend on it. See CLAUDE.md Quirk #120's follow-up for the real report.
        movie_keys = [movie.key for movie in movies]
        bulk_labels = {}
        bulk_tmdb_ids = {}
        bulk_thumb_versions = {}
        bulk_ratings = {}  # rating_key -> (audience, critic) from Plex
        bulk_art_versions = {}
        bulk_file_paths = {}
        # Parallelized (was a fully sequential one-request-at-a-time loop) --
        # this is a lightweight XML metadata fetch, the same /library/metadata/{key}
        # request the poster-fetch phase below already makes concurrently at
        # max_workers=10, so there's no new risk profile here, just the same
        # concurrency this function already trusts for a heavier (image) fetch.
        # For a 2000-movie library, a sequential loop here was easily the single
        # biggest contributor to a 5+ minute scan -- 2000 one-at-a-time round
        # trips before the already-parallel image-fetch phase even starts.
        from concurrent.futures import ThreadPoolExecutor, as_completed

        def _fetch_label_for_movie(movie_key: str):
            try:
                url = f"{settings.PLEX_URL}/library/metadata/{movie_key}"
                r = plex_session.get(url, headers=plex_headers(), timeout=10)
                r.raise_for_status()
                root = ET.fromstring(r.text)
                labels_list = []
                for label in root.findall(".//Label"):
                    tag = label.get('tag', '').strip()
                    if tag:
                        labels_list.append(tag)
                video = root.find(".//Video")
                thumb_version = video.get("thumb") if video is not None else None
                # Logo/backdrop versions: their image paths end in an update
                # timestamp, like the poster's (Quirk #152).
                art_versions = {"backdrop": video.get("art") if video is not None else None, "logo": None}
                for image in root.findall(".//Image"):
                    if image.get("type") == "clearLogo":
                        art_versions["logo"] = image.get("url")
                from ..server_ratings import from_plex_element
                return movie_key, labels_list, extract_tmdb_id_from_metadata(r.text), thumb_version, extract_media_paths_from_metadata(r.text), art_versions, from_plex_element(video)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch labels for {movie_key}: {e}")
                return movie_key, [], None, None, None, {}, (None, None)

        if movie_keys:
            try:
                logger.debug(f"[SCAN] Bulk fetching labels for {len(movie_keys)} movies (parallel)")
                with ThreadPoolExecutor(max_workers=10) as executor:
                    label_futures = {executor.submit(_fetch_label_for_movie, key): key for key in movie_keys}
                    label_done = 0
                    for future in as_completed(label_futures):
                        movie_key, labels_list, tmdb_id, thumb_version, file_paths, art_versions, ratings = future.result()
                        bulk_ratings[movie_key] = ratings
                        bulk_art_versions[movie_key] = art_versions
                        bulk_file_paths[movie_key] = file_paths
                        bulk_labels[movie_key] = labels_list
                        bulk_tmdb_ids[movie_key] = tmdb_id
                        bulk_thumb_versions[movie_key] = thumb_version
                        label_done += 1
                        # Without this, scan_status stayed unchanged (looking stalled)
                        # for the entire label-fetch phase.
                        label_phase.advance(1, f"Fetching labels ({label_done}/{len(movie_keys)})")
                logger.debug(f"[SCAN] Successfully fetched labels for {len(bulk_labels)} movies")
            except Exception as e:
                logger.warning(f"[SCAN] Bulk label fetch failed, will skip labels: {e}")

        # Parallelize poster + logo + backdrop + square art fetching using ThreadPoolExecutor
        poster_results = {}
        logo_results = {}
        art_results = {}
        square_art_results = {}

        def fetch_poster_for_movie(movie_key):
            try:
                version = bulk_thumb_versions.get(movie_key)
                refresh = force_poster_refresh or poster_changed_on_server(movie_key, version)
                if refresh and not force_poster_refresh:
                    changed_in_plex["poster"].append(movie_key)
                poster_path = fetch_and_cache_poster(movie_key, force_refresh=refresh)
                if poster_path:
                    if refresh:
                        record_poster_version(movie_key, version)
                        poster_drift.check_after_download("plex-1", movie_key, poster_path)
                    return movie_key, _poster_cache_url(movie_key, poster_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch poster for movie {movie_key}: {e}")
            return movie_key, None

        def _art_refresh(kind: str, movie_key: str):
            version = (bulk_art_versions.get(movie_key) or {}).get(kind)
            refresh = force_poster_refresh or asset_changed_on_server(kind, movie_key, version)
            if refresh and not force_poster_refresh:
                changed_in_plex.setdefault(kind, []).append(movie_key)
            return refresh, version

        def _after_art_refresh(kind: str, movie_key: str, version, path) -> None:
            record_asset_version(kind, movie_key, version)
            poster_drift.check_after_download("plex-1", movie_key, path, kind)

        def fetch_logo_for_movie(movie_key):
            try:
                refresh, version = _art_refresh("logo", movie_key)
                logo_path = fetch_unless_absent("logo", fetch_and_cache_logo, movie_key,
                                                bulk_thumb_versions.get(movie_key), refresh)
                if logo_path:
                    if refresh:
                        _after_art_refresh("logo", movie_key, version, logo_path)
                    return movie_key, _logo_cache_url(movie_key, logo_path)
                if refresh:
                    # No image on the server: still record the version, or an item without one is re-checked every scan.
                    record_asset_version("logo", movie_key, version)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch logo for movie {movie_key}: {e}")
            return movie_key, None

        def fetch_backdrop_for_movie(movie_key):
            try:
                refresh, version = _art_refresh("backdrop", movie_key)
                art_path = fetch_unless_absent("backdrop", fetch_and_cache_backdrop, movie_key,
                                               bulk_thumb_versions.get(movie_key), refresh)
                if not art_path and refresh:
                    record_asset_version("backdrop", movie_key, version)  # none on the server: checked
                if art_path:
                    if refresh:
                        _after_art_refresh("backdrop", movie_key, version, art_path)
                    # Pre-warm the grid thumbnail here too, not just lazily on first
                    # view -- the network round-trip above is the expensive part, so
                    # generating it now (from bytes already on disk, no extra fetch)
                    # is nearly free, and means Backdrops never has posters' one
                    # advantage that this page previously lacked: a genuinely
                    # zero-cold-start first view. See CLAUDE.md Quirk #49.
                    _art_thumbnail(movie_key, art_path)
                    return movie_key, _art_cache_url(movie_key, art_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch backdrop for movie {movie_key}: {e}")
            return movie_key, None

        def fetch_square_art_for_movie(movie_key):
            try:
                sq_path = fetch_unless_absent("square_art", fetch_and_cache_square_art, movie_key,
                                              bulk_thumb_versions.get(movie_key), force_poster_refresh)
                if sq_path:
                    _square_art_thumbnail(movie_key, sq_path)
                    return movie_key, _square_art_cache_url(movie_key, sq_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch square art for movie {movie_key}: {e}")
            return movie_key, None

        if movie_keys:
            logger.debug(f"[SCAN] Parallel fetching posters + logos + backdrops + square art for {len(movie_keys)} movies")
            # This is typically the slowest phase of a scan (an image download per movie,
            # 4x'd for logos/backdrops/square art, especially with force_poster_refresh —
            # the default). Track completions as they land so scan_status.processed climbs
            # smoothly through it instead of sitting at 0 for the whole phase and then
            # jumping at the very end.
            poster_logo_done = 0
            poster_logo_total = len(movie_keys) * 4
            with ThreadPoolExecutor(max_workers=10) as executor:
                poster_futures = {executor.submit(fetch_poster_for_movie, key): key for key in movie_keys}
                logo_futures = {executor.submit(fetch_logo_for_movie, key): key for key in movie_keys}
                art_futures = {executor.submit(fetch_backdrop_for_movie, key): key for key in movie_keys}
                square_art_futures = {executor.submit(fetch_square_art_for_movie, key): key for key in movie_keys}
                for future in as_completed(poster_futures):
                    movie_key, poster_url = future.result()
                    poster_results[movie_key] = poster_url
                    poster_logo_done += 1
                    art_phase.advance(1, f"Fetching posters/logos/backdrops/square art ({poster_logo_done}/{poster_logo_total})")
                for future in as_completed(logo_futures):
                    movie_key, logo_url_result = future.result()
                    logo_results[movie_key] = logo_url_result
                    poster_logo_done += 1
                    art_phase.advance(1, f"Fetching posters/logos/backdrops/square art ({poster_logo_done}/{poster_logo_total})")
                for future in as_completed(art_futures):
                    movie_key, art_url_result = future.result()
                    art_results[movie_key] = art_url_result
                    poster_logo_done += 1
                    art_phase.advance(1, f"Fetching posters/logos/backdrops/square art ({poster_logo_done}/{poster_logo_total})")
                for future in as_completed(square_art_futures):
                    movie_key, square_art_url_result = future.result()
                    square_art_results[movie_key] = square_art_url_result
                    poster_logo_done += 1
                    art_phase.advance(1, f"Fetching posters/logos/backdrops/square art ({poster_logo_done}/{poster_logo_total})")
            logo_count = sum(1 for v in logo_results.values() if v)
            art_count = sum(1 for v in art_results.values() if v)
            square_art_count = sum(1 for v in square_art_results.values() if v)
            logger.info(f"[SCAN] Completed poster + logo + backdrop + square art fetching for {len(poster_results)} movies ({logo_count} logos, {art_count} backdrops, {square_art_count} square art found)")

        # Now assemble the movie cache using pre-fetched data. This loop is fast (no I/O —
        # posters/logos/labels were already fetched above), so it doesn't report progress
        # per-item; scan_status.processed is set to its final value once at the end instead.
        for movie in movies:
            lib_id = getattr(movie, "library_id", None) or "default"
            if lib_id not in movie_cache_by_lib:
                movie_cache_by_lib[lib_id] = []

            movie_cache_by_lib[lib_id].append({
                "rating_key": movie.key,
                "title": movie.title,
                "year": movie.year,
                "added_at": movie.addedAt,
                "tmdb_id": bulk_tmdb_ids.get(movie.key),
                "poster_url": poster_results.get(movie.key),
                "logo_url": logo_results.get(movie.key),
                "art_url": art_results.get(movie.key),
                "square_art_url": square_art_results.get(movie.key),
                "labels": bulk_labels.get(movie.key, []),
                "library_id": lib_id,
                "edition": getattr(movie, "edition", None),
            })

            processed += 1

        logger.debug("[SCAN] Movies progress %d/%d", processed, len(movies))
        label_phase.finish()
        art_phase.finish()
        scan_progress.set_current("")

        # Bulk refresh movie cache per library and detect new content
        from .. import auto_generate
        for lib_id, cached_movies in movie_cache_by_lib.items():
            # Use pre-scan snapshot so new items added since last scan are detected correctly.
            # Cannot use cache.get_cached_movies() here — get_plex_movies() already refreshed it.
            new_movies = [m for m in cached_movies if m.get("rating_key") not in pre_scan_movie_keys]

            # Refresh cache
            cache.refresh_from_list(cached_movies)
            try:
                db.set_file_paths({m["rating_key"]: bulk_file_paths.get(m["rating_key"]) for m in cached_movies})
            except Exception as e:
                logger.debug(f"[SCAN] Failed to store file paths for library {lib_id}: {e}")
            from .. import server_ratings
            server_ratings.store("plex-1", "plex", "movie", [
                (m["rating_key"], bulk_tmdb_ids.get(m["rating_key"]), *bulk_ratings[m["rating_key"]])
                for m in cached_movies if m["rating_key"] in bulk_ratings
            ])
            logger.info(f"[SCAN] Cached {len(cached_movies)} movies for library {lib_id} ({len(new_movies)} new)")
            _evaluate_poster_modes("plex-1", lib_id, "movie")

            # Mark every currently-present movie with a known tmdb_id as "still here" --
            # this is what reuseCachedPosterDays' grace period actually measures (see
            # config.py's Poster Render Cache — keyed by TMDb ID section). Read back from
            # the DB rather than cached_movies directly since tmdb_id may have been
            # resolved/preserved via COALESCE during the refresh above, not necessarily
            # present on the dicts we built during this scan.
            try:
                for m in db.get_cached_movies(lib_id):
                    if m.get("tmdb_id"):
                        db.touch_tmdb_last_seen("movie", m["tmdb_id"])
            except Exception as e:
                logger.debug(f"[SCAN] Failed to update tmdb_last_seen for library {lib_id}: {e}")

            # Trigger auto-generation for new movies
            if new_movies:
                try:
                    results = auto_generate.process_new_content_for_library(
                        library_id=lib_id,
                        new_movies=new_movies,
                        new_tv_shows=[],
                        auto_send=True
                    )
                    logger.info(f"[SCAN] Auto-generation complete for library {lib_id}: {results}")
                except Exception as e:
                    logger.error(f"[SCAN] Auto-generation failed for library {lib_id}: {e}")

            # Pre-populate streaming provider cache for new movies (best-effort, background)
            if new_movies:
                _prewarm_streaming_providers_async(new_movies, "movie")

        # Process TV shows per library. Parallelized across shows (was a fully
        # sequential one-show-at-a-time loop with up to 6 Plex requests per
        # show -- poster, logo, backdrop, square art, labels, tmdb/tvdb -- and
        # zero concurrency at all, unlike the movie path above). For a
        # TV-heavy library this was an even bigger scan-time contributor than
        # the movie label-fetch loop fixed above. Kept at per-show granularity
        # (each of the 10 concurrent workers still does its own 6 calls
        # sequentially) rather than splitting every sub-fetch into its own
        # pool the way movies' poster/logo/backdrop/square-art fetches are --
        # simpler to keep correct, and still a ~10x reduction in wall-clock
        # time for this phase.
        tv_cache_by_lib = {}

        def _fetch_tv_show_data(show: dict) -> dict:
            key = show.get("key")
            lib_id = show.get("library_id") or "default"

            poster_url = None
            try:
                version = show.get("thumb")
                refresh = force_poster_refresh or poster_changed_on_server(key, version)
                if refresh and not force_poster_refresh:
                    changed_in_plex["poster"].append(key)
                poster_path = fetch_and_cache_poster(key, force_refresh=refresh)
                if poster_path:
                    if refresh:
                        record_poster_version(key, version)
                        poster_drift.check_after_download("plex-1", key, poster_path)
                    poster_url = _poster_cache_url(key, poster_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch poster for TV show {key}: {e}")

            # The listing has no logo path; Plex stamps every image path of an
            # item with the same update time, so the poster path stands in for it.
            def _tv_art_refresh(kind: str, version):
                refresh = force_poster_refresh or asset_changed_on_server(kind, key, version)
                if refresh and not force_poster_refresh:
                    changed_in_plex.setdefault(kind, []).append(key)
                return refresh

            logo_url = None
            try:
                logo_version = show.get("thumb")
                logo_refresh = _tv_art_refresh("logo", logo_version)
                logo_path = fetch_unless_absent("logo", fetch_and_cache_logo, key, show.get("thumb"), logo_refresh)
                if not logo_path and logo_refresh:
                    # No image on the server: still record the version, or an item without one is re-checked every scan.
                    record_asset_version("logo", key, logo_version)
                if logo_path:
                    if logo_refresh:
                        record_asset_version("logo", key, logo_version)
                        poster_drift.check_after_download("plex-1", key, logo_path, "logo")
                    logo_url = _logo_cache_url(key, logo_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch logo for TV show {key}: {e}")

            art_url = None
            try:
                art_version = show.get("art")
                art_refresh = _tv_art_refresh("backdrop", art_version)
                art_path = fetch_unless_absent("backdrop", fetch_and_cache_backdrop, key, show.get("thumb"), art_refresh)
                if not art_path and art_refresh:
                    record_asset_version("backdrop", key, art_version)  # none on the server: checked
                if art_path:
                    if art_refresh:
                        record_asset_version("backdrop", key, art_version)
                        poster_drift.check_after_download("plex-1", key, art_path, "backdrop")
                    # Pre-warm the grid thumbnail now, from bytes already on disk --
                    # see the matching movie-scan comment above / CLAUDE.md Quirk #49.
                    _art_thumbnail(key, art_path)
                    art_url = _art_cache_url(key, art_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch backdrop for TV show {key}: {e}")

            square_art_url = None
            try:
                sq_path = fetch_unless_absent("square_art", fetch_and_cache_square_art, key, show.get("thumb"),
                                              force_poster_refresh)
                if sq_path:
                    _square_art_thumbnail(key, sq_path)
                    square_art_url = _square_art_cache_url(key, sq_path)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch square art for TV show {key}: {e}")

            labels = []
            try:
                labels_data = api_tv_show_labels(key)
                labels = labels_data.labels
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch labels for TV show {key}: {e}")

            # Resolve tmdb_id/tvdb_id from Plex's own GUID metadata -- previously the
            # TV scan never populated either, only the manual editor's own per-item
            # api_tv_show_tmdb() lookup did, so a show never opened in the editor had
            # tmdb_id=NULL forever, silently breaking reuseCachedPosterDays and
            # cross-server merge/dedup for it (see the matching movie-scan comment
            # above, and CLAUDE.md Quirk #120). Deliberately skips the TVDb-external-id
            # fallback api_tv_show_tmdb() does when tvdb_id isn't directly in the Plex
            # GUIDs -- that's a real TMDb API call per show, too heavy for every item
            # in a bulk scan; opening the show once in the editor still fills it in.
            tmdb_id = None
            tvdb_id = None
            file_paths = None
            show_ratings = (None, None)
            try:
                url = f"{settings.PLEX_URL}/library/metadata/{key}"
                r = plex_session.get(url, headers=plex_headers(), timeout=10)
                r.raise_for_status()
                tmdb_id = extract_tmdb_id_from_metadata(r.text)
                tvdb_id = extract_tvdb_id_from_metadata(r.text)
                file_paths = extract_media_paths_from_metadata(r.text)
                from ..server_ratings import from_plex_xml
                show_ratings = from_plex_xml(r.text)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to fetch tmdb/tvdb id for TV show {key}: {e}")

            # Quality for overlays: a show has no file of its own, so it gets
            # its best episode's (and each season its own best episode's).
            episode_media = None
            try:
                from ..config import plex_show_media_info
                episode_media = plex_show_media_info(key)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to read episode quality for TV show {key}: {e}")

            return {
                "rating_key": key,
                "title": show.get("title"),
                "year": show.get("year"),
                "added_at": show.get("addedAt"),
                "tmdb_id": tmdb_id,
                "tvdb_id": tvdb_id,
                "poster_url": poster_url,
                "logo_url": logo_url,
                "art_url": art_url,
                "square_art_url": square_art_url,
                "labels": labels,
                "library_id": lib_id,
                "file_paths": file_paths,
                "episode_media": episode_media,
                "ratings": show_ratings,
            }

        if tv_shows:
            logger.debug(f"[SCAN] Fetching art/labels/ids for {len(tv_shows)} TV shows (parallel)")
            with ThreadPoolExecutor(max_workers=10) as executor:
                show_futures = {executor.submit(_fetch_tv_show_data, show): show for show in tv_shows}
                for future in as_completed(show_futures):
                    show_result = future.result()
                    lib_id = show_result["library_id"]
                    tv_cache_by_lib.setdefault(lib_id, []).append(show_result)

                    processed += 1
                    if processed % 50 == 0 or processed == total_items:
                        logger.debug("[SCAN] Overall progress %d/%d", processed, total_items)
                    tv_phase.advance(1, show_result.get("title") or "")
        
        # Bulk refresh TV cache per library and detect new content
        for lib_id, cached_shows in tv_cache_by_lib.items():
            # Use pre-scan snapshot for the same reason as movies above.
            new_shows = [s for s in cached_shows if s.get("rating_key") not in pre_scan_tv_keys]

            # Refresh cache
            cache.refresh_tv_from_list(cached_shows)
            _evaluate_poster_modes("plex-1", lib_id, "tv")
            try:
                db.set_file_paths({s["rating_key"]: s.get("file_paths") for s in cached_shows}, is_tv=True)
            except Exception as e:
                logger.debug(f"[SCAN] Failed to store file paths for TV library {lib_id}: {e}")
            from .. import server_ratings
            server_ratings.store("plex-1", "plex", "tv", [
                (s["rating_key"], s.get("tmdb_id"), *(s.get("ratings") or (None, None))) for s in cached_shows
            ])
            for s in cached_shows:
                em = s.get("episode_media")
                if not em:
                    continue
                try:
                    info = em.get("show") or {}
                    if info:
                        db.update_tv_media_info(s["rating_key"], info.get("video_resolution"), info.get("audio_codec"),
                                                info.get("audio_channels"), video_codec=info.get("video_codec"),
                                                audio_language=info.get("audio_language"))
                    db.set_season_media_info("plex-1", s["rating_key"], em.get("seasons") or {})
                except Exception as e:
                    logger.debug(f"[SCAN] Failed to store episode quality for TV show {s.get('rating_key')}: {e}")
            logger.info(f"[SCAN] Cached {len(cached_shows)} TV shows for library {lib_id} ({len(new_shows)} new)")

            # Mark every currently-present show as "still here" (series-level only --
            # see the comment on the movie equivalent above for why). Season-level reuse
            # falls back to a fresh render if we've never recorded that specific season
            # as seen, which is the safe default (see load_render_cache_by_tmdb).
            try:
                for s in db.get_cached_tv_shows(lib_id):
                    if s.get("tmdb_id"):
                        db.touch_tmdb_last_seen("tv-show", s["tmdb_id"])
            except Exception as e:
                logger.debug(f"[SCAN] Failed to update tmdb_last_seen for TV library {lib_id}: {e}")

            # Trigger auto-generation for new TV shows
            if new_shows:
                try:
                    results = auto_generate.process_new_content_for_library(
                        library_id=lib_id,
                        new_movies=[],
                        new_tv_shows=new_shows,
                        auto_send=True
                    )
                    logger.info(f"[SCAN] Auto-generation complete for library {lib_id}: {results}")
                except Exception as e:
                    logger.error(f"[SCAN] Auto-generation failed for library {lib_id}: {e}")

            # Pre-populate streaming provider cache for new TV shows (best-effort, background)
            if new_shows:
                _prewarm_streaming_providers_async(new_shows, "tv")

        # Process collections per library
        coll_cache_by_lib = {}
        for coll in collections_list:
            lib_id = coll.get("library_id") or "default"
            if lib_id not in coll_cache_by_lib:
                coll_cache_by_lib[lib_id] = []
            
            # Fetch poster; re-downloaded when Plex reports a new version.
            poster_url = cache_collection_poster(coll.get("key"), "plex-1", coll.get("image_version"))
            
            coll_cache_by_lib[lib_id].append({
                "rating_key": coll.get("key"),
                "title": coll.get("title"),
                "year": coll.get("year"),
                "added_at": coll.get("addedAt"),
                "poster_url": poster_url or coll.get("poster"),
                "library_id": lib_id,
            })
            
            processed += 1
            if processed % 50 == 0 or processed == total_items:
                logger.debug("[SCAN] Overall progress %d/%d", processed, total_items)
            coll_phase.advance(1, coll.get("title") or "")
        
        # Bulk refresh collection cache per library. cache.refresh_collections_from_list()
        # expects the *raw* _get_plex_collections() shape (a "key" field, etc.) and
        # translates it into the rating_key-shaped rows the DB layer wants — but
        # coll_cache_by_lib entries above are already built directly in that
        # rating_key shape, so going through that translator a second time read a
        # nonexistent "key" field as None on every item, silently overwriting every
        # scanned collection's cached rating_key with NULL. Call the DB layer
        # directly instead, since the shape here already matches what it expects.
        for lib_id, cached_colls in coll_cache_by_lib.items():
            db.bulk_refresh_collection_cache(cached_colls, library_id=lib_id)
            logger.info(f"[SCAN] Cached {len(cached_colls)} collections for library {lib_id}")

        # Sweep out any by-tmdb cached poster whose title has been absent longer than the
        # configured grace period -- "obviously that item has been removed for good." Runs
        # once per scan, after everything currently present has just been re-touched above.
        try:
            purge_stale_render_cache_by_tmdb(get_reuse_cached_poster_days())
        except Exception as e:
            logger.debug(f"[SCAN] Failed to purge stale by-tmdb render cache: {e}")

        # Also scan any Jellyfin/Emby library linked to whatever was just
        # scanned (scoped to library_id when one was given, or every linked
        # Plex library when this was a "Scan All Libraries" run) -- a real,
        # confirmed gap this closes: "Scan All Libraries" (library_id=None)
        # previously never triggered this at all, since the only place that
        # ever called scan-linked was the frontend's own single-library
        # scanLibrary(libraryId), gated on `if (libraryId)`. Centralizing it
        # here means it's covered regardless of how the scan was triggered
        # (single-library click, "Scan All", or the scheduled job -- see
        # scan_all_linked_plex_libraries()'s own docstring). Best-effort --
        # a failure here must never fail the Plex scan that already succeeded.
        linked_result: Dict[str, Any] = {}
        try:
            from .media_server import scan_all_linked_plex_libraries
            linked_result = scan_all_linked_plex_libraries(library_id)
            if linked_result.get("scanned"):
                from ..media_server import get_server_label
                for entry in linked_result["scanned"]:
                    kind = {"movie": "movies", "tv": "TV shows", "collection": "collections"}.get(entry.get("media_type"), "items")
                    extra = []
                    if entry.get("new_count"):
                        extra.append(f"{entry['new_count']} new")
                    if entry.get("removed"):
                        extra.append(f"{entry['removed']} removed")
                    logger.info("[SCAN] %s %s: %d %s%s", get_server_label(entry.get("server_id") or ""),
                                entry.get("library_name") or entry.get("library_id"), entry.get("item_count") or 0,
                                kind, f" ({', '.join(extra)})" if extra else "")
            if linked_result.get("errors"):
                result["linked_errors"] = linked_result["errors"]
                logger.warning(f"[SCAN] Linked library scan errors: {linked_result['errors']}")
        except Exception as e:
            logger.error(f"[SCAN] Failed to scan linked libraries: {e}")

        _log_changed_in_plex(changed_in_plex)
        logger.info(f"[SCAN] Completed full library sync")
        poster_drift.flush_notifications()
        # Title cards only change with TV: skip the check after a movie-only scan.
        scanned_tv = bool(tv_shows) or any(e.get("media_type") == "tv"
                                           for e in linked_result.get("scanned") or [])
        if scanned_tv:
            from .. import title_cards
            title_cards.after_scan()
        from .. import mediux_first
        mediux_first.after_scan()  # new seasons/episodes of MediUX first titles
        from .. import mediux_boxset
        mediux_boxset.queue_apply_new()  # new titles of followed boxsets
        from .. import arr_tags
        arr_tags.sync_after_scan()  # Simposter's tags in Radarr/Sonarr (v1.9.70)
        scan_progress.finish_scan("done")
        return result
    except HTTPException as e:
        scan_progress.finish_scan("error", str(e.detail))
        raise
    except Exception as e:
        logger.error(f"[SCAN] Failed to scan library: {e}")
        scan_progress.finish_scan("error", str(e))
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't scan the library. The log has the details.")


def _get_unique_asset_roots() -> List[Path]:
    """Browsable output roots across both the movie and TV save-location templates.
    Most installs have both templates resolve to the same root (the default templates
    both start with "/config/output/{library}/..."), but a user can point them at
    different locations, so Local Assets needs to cover both rather than only the
    legacy single "saveLocation" field it used to read."""
    candidates: List[Path] = []
    for media_type in ("movie", "tv-show"):
        root = resolve_save_root(media_type)
        if root not in candidates:
            candidates.append(root)
    # Drop any root nested inside another candidate — walking the parent already covers it.
    return [r for r in candidates if not any(r != other and r.is_relative_to(other) for other in candidates)]


def _find_asset_under_roots(path: str) -> Path:
    """Resolve a relative asset path against each candidate output root, returning
    the first that both stays within its root (blocks traversal) and exists on disk.
    Raises 403 if `path` escapes every candidate root, or 404 if it's contained but
    doesn't exist anywhere."""
    roots = _get_unique_asset_roots()
    any_contained = False
    for root in roots:
        candidate = (root / path).resolve()
        if candidate.is_relative_to(root):
            any_contained = True
            if candidate.exists() and candidate.is_file():
                return candidate
    if not any_contained:
        raise HTTPException(status_code=403, detail="Access denied")
    raise HTTPException(status_code=404, detail="File not found")


@router.get("/local-assets")
def api_local_assets():
    """List all saved poster assets from the movie/TV output folders defined in UI settings."""
    try:
        output_roots = _get_unique_asset_roots()

        assets = []
        # Supported image extensions
        image_extensions = {'.jpg', '.jpeg', '.png', '.webp'}

        for output_root in output_roots:
            if not output_root.exists():
                continue
            for root, dirs, files in os.walk(output_root):
                for file in files:
                    file_path = Path(root) / file
                    if file_path.suffix.lower() in image_extensions:
                        try:
                            stat = file_path.stat()
                            rel_path = file_path.relative_to(output_root)

                            # Read library metadata from the image (cached — see
                            # _read_image_metadata — so unchanged files are instant
                            # on repeat "Refresh" clicks instead of re-opening every file)
                            metadata = _read_image_metadata(file_path, stat_result=stat)

                            asset = {
                                "filename": file,
                                "path": str(rel_path),
                                "full_path": str(file_path),
                                "size": stat.st_size,
                                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                                "folder": str(rel_path.parent) if rel_path.parent != Path('.') else ""
                            }

                            # Add library metadata if available
                            if metadata:
                                asset["library_id"] = metadata.get("library_id")
                                asset["library_name"] = metadata.get("library_name")
                                asset["movie_title"] = metadata.get("movie_title")
                                asset["movie_year"] = metadata.get("movie_year")
                                if metadata.get("rating_key"):
                                    asset["rating_key"] = metadata.get("rating_key")
                                    asset["is_tv"] = metadata.get("is_tv", False)

                            assets.append(asset)
                        except Exception as e:
                            logger.debug(f"[LOCAL_ASSETS] Failed to stat {file_path}: {e}")

        # Sort by modified time (newest first)
        assets.sort(key=lambda x: x['modified'], reverse=True)

        logger.info(f"[LOCAL_ASSETS] Found {len(assets)} assets in {[str(r) for r in output_roots]}")
        return {
            "assets": assets,
            "count": len(assets),
            "output_path": str(output_roots[0]) if output_roots else "",
            "output_paths": [str(r) for r in output_roots],
        }
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to list assets: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't list the local assets. The log has the details.")


@router.get("/local-assets/{path:path}")
def api_local_asset_file(path: str):
    """Serve a local asset file."""
    try:
        file_path = _find_asset_under_roots(path)
        return FileResponse(file_path)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to serve file {path}: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't open the file. The log has the details.")


def _delete_local_asset_file(path: str) -> dict:
    """Delete a single local asset file and clean up any empty parent folders left
    behind. Shared by the single-file DELETE endpoint and the bulk-delete endpoint."""
    file_path = _find_asset_under_roots(path)
    output_root = next(r for r in _get_unique_asset_roots() if file_path.is_relative_to(r))

    file_path.unlink()
    logger.info(f"[LOCAL_ASSETS] Deleted file: {file_path}")

    # Clean up empty parent folders
    deleted_folders = []
    parent_dir = file_path.parent
    while parent_dir != output_root and parent_dir > output_root:
        try:
            # Check if directory is empty
            if not any(parent_dir.iterdir()):
                parent_dir.rmdir()
                deleted_folders.append(str(parent_dir.relative_to(output_root)))
                logger.info(f"[LOCAL_ASSETS] Deleted empty folder: {parent_dir}")
                parent_dir = parent_dir.parent
            else:
                # Directory not empty, stop cleanup
                break
        except Exception as e:
            logger.debug(f"[LOCAL_ASSETS] Could not delete folder {parent_dir}: {e}")
            break

    result = {"success": True, "message": f"Deleted {path}"}
    if deleted_folders:
        result["deleted_folders"] = deleted_folders
    return result


@router.delete("/local-assets/{path:path}")
def api_delete_local_asset(path: str):
    """Delete a local asset file."""
    try:
        return _delete_local_asset_file(path)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to delete file {path}: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't delete the file. The log has the details.")


class LocalAssetBulkDeleteRequest(BaseModel):
    paths: List[str]  # relative asset paths, as returned by GET /local-assets


@router.post("/local-assets/delete-bulk")
def api_local_assets_delete_bulk(req: LocalAssetBulkDeleteRequest):
    """Bulk-delete one or more saved local asset files."""
    results = []
    for rel_path in req.paths:
        entry: dict = {"path": rel_path}
        try:
            _delete_local_asset_file(rel_path)
            entry["status"] = "ok"
        except HTTPException as e:
            entry.update(status="error", reason=str(e.detail))
        except Exception as e:
            logger.error(f"[LOCAL_ASSETS] Failed to delete file {rel_path}: {e}")
            entry.update(status="error", reason=str(e))
        results.append(entry)

    succeeded = sum(1 for r in results if r["status"] == "ok")
    return {"status": "ok", "succeeded": succeeded, "total": len(results), "results": results}


class LocalAssetRenameRequest(BaseModel):
    path: str      # relative asset path, as returned by GET /local-assets
    new_name: str  # new file name only (no folders); the extension is kept if omitted


@router.post("/local-assets/rename")
def api_local_asset_rename(req: LocalAssetRenameRequest):
    """Rename a saved asset file within its own folder. The image (and its
    embedded library/rating-key metadata) is untouched, so it can still be
    resent afterwards."""
    file_path = _find_asset_under_roots(req.path)
    output_root = next(r for r in _get_unique_asset_roots() if file_path.is_relative_to(r))

    new_name = (req.new_name or "").strip()
    if not new_name or new_name in (".", "..") or any(c in new_name for c in '/\\<>:"|?*\0'):
        raise HTTPException(400, 'Enter a file name without folders or any of / \\ < > : " | ? *')
    if any(ord(c) < 32 for c in new_name):
        raise HTTPException(400, "File name contains invalid characters")
    # Keep the original extension unless the user typed an image extension of their own.
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}
    if Path(new_name).suffix.lower() not in image_exts:
        new_name = f"{new_name}{file_path.suffix}"

    target = file_path.with_name(new_name)
    if target.resolve() == file_path.resolve():
        return {"status": "ok", "path": req.path, "filename": file_path.name}
    if target.exists():
        raise HTTPException(409, f'A file named "{new_name}" already exists in this folder')

    file_path.rename(target)
    _image_metadata_cache.pop(str(file_path), None)
    logger.info(f"[LOCAL_ASSETS] Renamed {file_path} -> {target.name}")
    rel = target.relative_to(output_root)
    return {
        "status": "ok",
        "path": str(rel),  # same form GET /local-assets returns
        "filename": target.name,
        "full_path": str(target),
    }
