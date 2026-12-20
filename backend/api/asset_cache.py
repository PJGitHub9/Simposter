"""On-disk caches for posters, logos, backdrops, square art and thumb art: paths,
URLs, thumbnails, image metadata, the 'changed on the server' version stamps and
fetch_and_cache_poster. Split out of movies.py; movies.py re-exports these names."""
import xml.etree.ElementTree as ET
from typing import List, Optional
from pathlib import Path
import os
import sqlite3
import threading

from PIL import Image

from ..config import settings, plex_headers, logger, plex_session, POSTER_CACHE_DIR, LOGO_CACHE_DIR, ART_CACHE_DIR, SQUARE_ART_CACHE_DIR, THUMB_ART_CACHE_DIR
from .. import cache, database as db
from .art_cache import make_art_cache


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
        if cached:
            # v1.9.155: a collection poster that changed on the server is
            # reported by drift detection (never put back: they're made by hand).
            try:
                from .. import poster_drift
                poster_drift.check_after_download(server_id, rating_key, path, is_collection=True)
            except Exception as e:
                logger.debug("[SCAN] Drift check for collection %s failed: %s", rating_key, e)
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
