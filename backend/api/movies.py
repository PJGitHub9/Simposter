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
from .asset_cache import (  # noqa: F401  (moved out of movies.py; re-exported so old imports keep working)
    _image_metadata_cache,
    _read_image_metadata,
    _read_image_metadata_uncached,
    _poster_cache_path,
    _poster_cache_url,
    _save_poster_cache,
    poster_thumbnail,
    _remove_poster_cache,
    _LOGO_CACHE_DIR,
    _logo_cache_path,
    _logo_cache_url,
    _save_logo_cache,
    fetch_and_cache_logo,
    _logo_thumbnail,
    _art_cache_path,
    _art_cache_url,
    _save_art_cache,
    fetch_and_cache_backdrop,
    _art_thumbnail,
    _square_art_cache_path,
    _square_art_cache_url,
    _save_square_art_cache,
    fetch_and_cache_square_art,
    _square_art_thumbnail,
    _thumb_art_cache_path,
    _thumb_art_cache_url,
    _save_thumb_art_cache,
    fetch_and_cache_thumb_art,
    _thumb_art_thumbnail,
    _fetch_and_cache_poster_from_media_server,
    _prewarm_streaming_providers_async,
    _ASSET_VERSION_FILES,
    _asset_version_file,
    asset_changed_on_server,
    record_asset_version,
    _ABSENT_DIRS,
    fetch_unless_absent,
    poster_changed_on_server,
    record_poster_version,
    _collection_stats_lock,
    cache_collection_poster,
    fetch_and_cache_poster,
)
from . import library_scan, local_assets
from .library_scan import (  # noqa: F401  (moved out of movies.py; re-exported so old imports keep working)
    scan_status,
    _get_plex_collections,
    _log_changed_in_plex,
    _evaluate_poster_modes,
    api_scan_library,
)
from .local_assets import (  # noqa: F401  (moved out of movies.py; re-exported so old imports keep working)
    _get_unique_asset_roots,
    _find_asset_under_roots,
    api_local_assets,
    api_local_asset_file,
    _delete_local_asset_file,
    api_delete_local_asset,
    LocalAssetBulkDeleteRequest,
    api_local_assets_delete_bulk,
    LocalAssetRenameRequest,
    api_local_asset_rename,
)

router = APIRouter()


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
        logger.info(f"[TEST] SSL Error: {e}")
        return {
            "status": "error",
            "error": "SSL Certificate Error",
            "message": f"SSL verification failed. Try setting PLEX_VERIFY_TLS=false in your .env file. Error: {str(e)}",
            "plex_url": test_url,
            "verify_tls": settings.PLEX_VERIFY_TLS
        }
    except requests.exceptions.ConnectionError as e:
        logger.info(f"[TEST] Connection Error: {e}")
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
        logger.info(f"[TEST] Plex connection test failed: {e}")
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
    # (Quirk #62/#64 -- Settings -> Library groups -> "Linked Libraries"), union in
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
                    try:
                        member_items = member_client.list_collections(member_library_id)
                    except Exception as e:  # off right now: the saved ones still show
                        logger.warning("[COLLECTIONS] Couldn't list %s library %s: %s", member_server_id, member_library_id, e)
                        member_items = []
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
    try:
        items = client.list_collections(library_id)
    except Exception as e:
        logger.warning("[COLLECTIONS] Couldn't list %s library %s: %s", server_id, library_id, e)
        items = []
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
        # v2.2.0-beta.33: and the TMDb answers kept for up to a day.
        from ..tmdb_client import forget_cached
        forget_cached()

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
        from ..api.ui_settings import api_order as _api_order
        api_order = _api_order() or ["tmdb", "fanart", "tvdb"]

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
    """Get labels for multiple movies (or shows: the TV page uses it too) at
    once. Labels are read from Plex, like /movie/{key}/labels: a Jellyfin,
    Emby or Silo item has none here (v2.1.17: it was sent to Plex anyway, and
    on a setup with no Plex every item failed with "Invalid URL"). With no
    Plex set up, the labels the last scan stored are returned."""
    from .. import database as db
    from ..config import plex_is_set_up
    try:
        results = {}
        plex_ok = plex_is_set_up()

        # Batch process the labels to avoid individual API calls
        for movie_key in movie_keys:
            try:
                if db.get_server_id_for_rating_key(movie_key) != "plex-1":
                    results[movie_key] = []
                    continue
                if not plex_ok:
                    results[movie_key] = db.get_movie_labels(movie_key) or db.get_tv_labels(movie_key)
                    continue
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


# Routes split out of this file. Included last so they keep their old place
# at the end of this router's route list.
router.include_router(library_scan.router)
router.include_router(local_assets.router)
