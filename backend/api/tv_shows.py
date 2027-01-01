import xml.etree.ElementTree as ET
from typing import List, Optional
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from ..config import settings, plex_headers, logger, plex_session, POSTER_CACHE_DIR, extract_tmdb_id_from_metadata, extract_tvdb_id_from_metadata, get_library_group_members, get_library_group_preferred_server, get_library_group_merge_enabled
from ..schemas import LabelsResponse
from ..tmdb_client import get_images_for_tv_show, get_tv_show_details, get_tv_season_images, TMDBError, get_tv_external_ids
from ..fanart_client import get_images_for_movie as get_fanart_images, get_images_for_tv_show as get_fanart_tv_images
from .. import cache, database as db, tvdb_client

router = APIRouter()


def tmdb_id_from_tvdb(tmdb_id, tvdb_id, log_label: str = "", title: str = "", rating_key: str = ""):
    """v2.1.12: a show whose media server knows only its TVDB id (common on
    Jellyfin for a brand-new show) used to fail Batch Edit with "No TMDB ID
    found for TV show". Ask TMDb which show it links to that TVDB id and use
    that. Returns ``tmdb_id`` unchanged when it's already known or there is no
    TVDB id; None when TMDb has no match (or no key)."""
    if tmdb_id or not tvdb_id:
        return tmdb_id
    from .. import tmdb_client
    found = tmdb_client.find_tmdb_tv_id_by_tvdb(tvdb_id)
    if found:
        logger.info("%s No TMDb id stored for %s; TMDb matches TVDB %s to TMDb %s",
                    log_label, title or "this show", tvdb_id, found)
        # v2.1.13: keep it, so title cards, MediUX and server copies find the show
        # before the next scan stores it too.
        if rating_key:
            try:
                db.update_tv_tmdb(rating_key, int(found))
            except Exception as e:
                logger.debug("%s Couldn't store TMDb %s for %s: %s", log_label, found, rating_key, e)
    return found


def tvdb_only_show_details(rating_key: str, title_hint: str = "") -> dict:
    """Show details for a show TMDb doesn't know (TVDB id only): the title and
    year from the last library scan, in the fields the batch render reads from
    TMDb's details (name, first_air_date, original_language)."""
    title, year = None, None
    try:
        title, year = db.get_title_for_rating_key(rating_key)
    except Exception:
        pass
    name = title or (title_hint if title_hint and title_hint != rating_key else "")
    return {
        "name": name,
        "first_air_date": f"{year}-01-01" if year else "",
        "original_language": None,
        "tvdb_only": True,
    }


def _get_plex_tv_shows(lib_ids: Optional[List[str]] = None) -> List[dict]:
    """Fetch TV shows from Plex server."""
    # Use TV show library IDs from settings if not specified
    if lib_ids is None:
        lib_ids = []
        tvLibMappings = getattr(settings, "PLEX_TV_LIBRARY_MAPPINGS", [])
        if tvLibMappings:
            lib_ids = [str(lib.get("id")) for lib in tvLibMappings if lib.get("id")]
        if not lib_ids:
            # Fallback to PLEX_TV_SHOW_LIB_IDS if it exists
            lib_ids = getattr(settings, "PLEX_TV_SHOW_LIB_IDS", [])

    shows = []
    for lib_id in lib_ids:
        try:
            url = f"{settings.PLEX_URL}/library/sections/{lib_id}/all"
            r = plex_session.get(url, headers=plex_headers(), timeout=30)
            r.raise_for_status()
            root = ET.fromstring(r.text)

            for directory in root.findall(".//Directory"):
                key = directory.get("ratingKey")
                title = directory.get("title")
                year = directory.get("year")
                added_at = directory.get("addedAt")

                if key and title:
                    shows.append({
                        "key": key,
                        "title": title,
                        "year": int(year) if year else None,
                        "addedAt": int(added_at) if added_at else None,
                        "library_id": lib_id,
                        # Poster version (ends in an update timestamp) -- lets the
                        # scan re-download only changed posters (Quirk #152).
                        "thumb": directory.get("thumb"),
                        # Backdrop version, same idea.
                        "art": directory.get("art"),
                    })
        except Exception as e:
            logger.error(f"Failed to fetch TV shows from library {lib_id}: {e}")

    return shows


def _tv_cache_fresh(max_age_seconds: int, library_id: Optional[str] = None) -> bool:
    stats = db.get_tv_cache_stats(library_id=library_id)
    if not stats.get("count"):
        return False
    ts = stats.get("max_updated")
    if not ts:
        return False
    try:
        last = datetime.fromisoformat(ts)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
    except Exception:
        return False
    age = (datetime.now(timezone.utc) - last).total_seconds()
    return age <= max_age_seconds


def _poster_cache_path(rating_key: str, prefix: str = "tv") -> Optional[Path]:
    cache_dir = Path(POSTER_CACHE_DIR)
    for ext in ("jpg", "jpeg", "png", "webp"):
        candidate = cache_dir / f"{prefix}_{rating_key}.{ext}"
        if candidate.exists():
            return candidate
    return None


def _poster_cache_url(rating_key: str, cached: Path) -> str:
    ts = int(cached.stat().st_mtime)
    return f"/api/tv-show/{rating_key}/poster?raw=1&v={ts}"


def _save_poster_cache(rating_key: str, content: bytes, content_type: str, prefix: str = "tv") -> Optional[Path]:
    """Cached for display only, so stored 1000px tall (cache_images.py)."""
    from ..cache_images import write_display
    _drop_plain_copy(rating_key)
    return write_display(Path(POSTER_CACHE_DIR), f"{prefix}_{rating_key}", content, "poster")


def _drop_plain_copy(rating_key: str) -> None:
    """A season's picture is shown through /api/movie/<id>/poster, which keeps
    its own file. Whoever replaces or drops the TV one drops that too, or the
    page shows the old poster after a send (v2.3.0-beta.22)."""
    from .asset_cache import _remove_poster_cache as _remove_plain
    _remove_plain(rating_key)


def _remove_poster_cache(rating_key: str, prefix: str = "tv"):
    _drop_plain_copy(rating_key)
    cache_dir = Path(POSTER_CACHE_DIR)
    removed = False
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = cache_dir / f"{prefix}_{rating_key}.{ext}"
        if p.exists():
            try:
                p.unlink()
                removed = True
            except Exception:
                pass
    return removed


def _fetch_and_cache_tv_poster_from_media_server(rating_key: str, server_id: str) -> Optional[Path]:
    """TV-show mirror of movies.py's `_fetch_and_cache_poster_from_media_server()`
    -- routes a non-Plex rating_key's poster fetch through
    MediaServerClient.download_image() instead of the Plex-only logic below.
    Deliberately NOT reused from movies.py: TV show posters use their own
    tv_-prefixed cache filename and cache.update_tv_poster() (a different DB
    table, tv_cache not movie_cache) -- reusing the movie version here would
    have silently written a Jellyfin TV show's poster into movie_cache."""
    try:
        from ..media_server import get_client, ImageType
        client = get_client(server_id)
        if not client:
            return None
        data = client.download_image(rating_key, ImageType.POSTER)
        if not data:
            return None
        saved = _save_poster_cache(rating_key, data, "image/jpeg", "tv")
        if saved:
            proxy_url = _poster_cache_url(rating_key, saved)
            try:
                cache.update_tv_poster(rating_key, proxy_url)
            except Exception as e:
                logger.debug("[CACHE] update_tv_poster failed for %s: %s", rating_key, e, exc_info=True)
        return saved
    except Exception as e:
        logger.debug("Non-Plex TV poster fetch failed for %s (server=%s): %s", rating_key, server_id, e)
        return None


def fetch_and_cache_tv_poster(rating_key: str, force_refresh: bool = False) -> Optional[Path]:
    """
    Fetch poster from cache or Plex and store it. Returns cached file path or None.
    """
    if force_refresh:
        _remove_poster_cache(rating_key, "tv")
    else:
        # Only use cached version if not forcing refresh
        cached = _poster_cache_path(rating_key, "tv")
        if cached:
            return cached

    # Non-Plex (Jellyfin/Emby) item -- this whole function below is otherwise
    # Plex-only, exactly the same gap movies.py's fetch_and_cache_poster()
    # already had fixed (Quirk #65) but this TV-show sibling never got.
    server_id = db.get_server_id_for_rating_key(rating_key)
    if server_id != "plex-1":
        return _fetch_and_cache_tv_poster_from_media_server(rating_key, server_id)

    # Add cache-busting parameter when force refreshing to bypass Plex's cache
    import time
    cache_buster = f"?t={int(time.time())}" if force_refresh else ""
    direct = f"{settings.PLEX_URL}/library/metadata/{rating_key}/thumb{cache_buster}"

    # Try direct poster URL
    try:
        r = plex_session.get(direct, headers=plex_headers(), timeout=5)
        if r.status_code == 200:
            content_type = r.headers.get('content-type', 'image/jpeg')
            saved = _save_poster_cache(rating_key, r.content, content_type, "tv")
            if saved:
                # Store the Simposter proxy URL in cache, not the direct Plex URL
                proxy_url = _poster_cache_url(rating_key, saved)
                try:
                    cache.update_tv_poster(rating_key, proxy_url)
                except Exception as e:
                    logger.debug("[CACHE] update_tv_poster failed for %s: %s", rating_key, e, exc_info=True)
            return saved
    except Exception as e:
        logger.debug(f"Failed to fetch TV show poster directly for {rating_key}: {e}")

    # Fallback: parse metadata for thumb path
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)
        for directory in root.findall(".//Directory"):
            thumb = directory.get("thumb")
            if thumb:
                thumb_url = f"{settings.PLEX_URL}{thumb}"
                poster_r = plex_session.get(thumb_url, headers=plex_headers(), timeout=5)
                if poster_r.status_code == 200:
                    content_type = poster_r.headers.get('content-type', 'image/jpeg')
                    saved = _save_poster_cache(rating_key, poster_r.content, content_type, "tv")
                    if saved:
                        # Store the Simposter proxy URL in cache, not the direct Plex URL
                        proxy_url = _poster_cache_url(rating_key, saved)
                        try:
                            cache.update_tv_poster(rating_key, proxy_url)
                        except Exception as e:
                            logger.debug("[CACHE] update_tv_poster failed for %s: %s", rating_key, e, exc_info=True)
                    return saved
    except Exception as e:
        logger.debug(f"Failed to fetch TV show poster via metadata for {rating_key}: {e}")

    return None


@router.get("/tv-shows")
def api_tv_shows(force_refresh: bool = False, max_age: int = 900, library_id: str = None, server_id: str = "plex-1"):
    """
    Return TV shows from cache. Always returns from cache - use /scan-library to refresh.
    The force_refresh parameter is deprecated but kept for backwards compatibility.

    server_id: which server `library_id` belongs to (Phase 8a) -- see api_movies()'s
    identical parameter for the full reasoning. Defaults to "plex-1" for byte-identical
    behavior on every existing caller/URL.
    """
    try:
        # Normalize library_id: treat "default" or empty string as None (fetch all libraries)
        if library_id in ("default", ""):
            library_id = None

        # See api_movies()'s identical comment -- unions in a linked server's items
        # (Quirk #62/#64) only when this library actually has one; otherwise falls
        # through to the normal, unmodified single-library path.
        group_members = get_library_group_members(server_id, library_id, "tv") if library_id else None
        if group_members:
            # Not coalesced to 'plex-1' here -- get_cached_tv_shows_multi() needs the
            # raw None to tell "no merge-winner preference set" apart from "filter to
            # only plex-1's items" when mergeItems is off (Quirk #121). It still
            # resolves None to 'plex-1' itself for the merge-winner case internally.
            preferred_server = get_library_group_preferred_server(server_id, library_id, "tv")
            merge_enabled = get_library_group_merge_enabled(server_id, library_id, "tv")
            cached = db.get_cached_tv_shows_multi(group_members, preferred_server, merge_enabled)
        else:
            # Always return from cache (which includes labels populated by scans)
            cached = cache.get_cached_tv_shows(library_id=library_id)
        shows = [
            {
                "key": s["rating_key"],
                "title": s["title"],
                "year": s["year"],
                "addedAt": s["addedAt"],
                "poster": s.get("poster_url"),
                "logo_url": s.get("logo_url"),
                "art_url": s.get("art_url"),
                "square_art_url": s.get("square_art_url"),
                "tmdb_id": s.get("tmdb_id"),
                "tvdb_id": s.get("tvdb_id"),
                "labels": s.get("labels") or [],
                "seasons": s.get("seasons") or [],
                "updated_at": s.get("updated_at"),
                "library_id": s.get("library_id"),
                "edition": s.get("edition"),
                "server_id": s.get("server_id"),
                "also_on": s.get("also_on"),
                "other_servers": s.get("other_servers"),
            }
            for s in cached
        ]
        from .. import poster_mode
        return poster_mode.annotate(shows, server_id, library_id, "tv")
    except Exception as e:
        logger.error(f"Failed to fetch TV shows: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't load the TV shows. The log has the details.")


@router.get("/tv-shows/labels/all")
def api_all_tv_labels(library_id: str = None):
    """Get all unique labels for TV shows (or all libraries if not specified)."""
    if library_id in ("default", ""):
        library_id = None
    
    cached = cache.get_cached_tv_shows(library_id=library_id)
    labels_set = set()
    
    for show in cached:
        if show.get("labels") and isinstance(show.get("labels"), list):
            labels_set.update(show.get("labels"))
    
    return {"labels": sorted(list(labels_set))}


@router.get("/tv-show/{rating_key}/poster")
def api_tv_show_poster(rating_key: str, request: Request, meta: bool = False, raw: bool = False, force_refresh: bool = False, thumb: bool = False):
    """
    Return Plex TV show poster, cached on disk. If `meta=1` (or Accept: application/json),
    returns {"url": "<cached endpoint>"} instead of bytes so the UI can show without re-download.
    If force_refresh is true, it will re-fetch from Plex and overwrite cache.
    """

    def _cached_url(candidate: Path) -> str:
        ts = int(candidate.stat().st_mtime)
        return f"/api/tv-show/{rating_key}/poster?raw=1&v={ts}"

    def _return_file(candidate: Path, cache_header: str):
        resp = FileResponse(candidate)
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        resp.headers["X-Poster-Cache"] = cache_header
        return resp

    wants_json = meta or "application/json" in (request.headers.get("accept") or "").lower()
    cached = fetch_and_cache_tv_poster(rating_key, force_refresh=force_refresh)
    cache_header = "miss" if force_refresh else ("hit" if cached else "miss")

    if cached:
        try:
            cache.update_tv_poster(rating_key, _cached_url(cached))
        except Exception:
            pass
        if thumb and not wants_json:
            # Grid tiles: a small copy instead of the full-size poster.
            from .movies import poster_thumbnail
            return _return_file(poster_thumbnail(cached) or cached, cache_header)
        if raw and not wants_json:
            return _return_file(cached, cache_header)
        if wants_json:
            return JSONResponse({"url": _cached_url(cached)})
        return _return_file(cached, cache_header)

    # If still nothing, 404
    raise HTTPException(status_code=404, detail="Poster not found")


@router.get("/tv-show/{rating_key}/select-poster")
def api_tv_show_select_poster(
    rating_key: str,
    poster_filter: str = "all",
    season_index: Optional[int] = None,
    series_poster_filter: Optional[str] = None,
):
    """
    Select a poster for a TV show or season based on poster_filter (textless, text, all).
    Returns {"url": str, "has_text": bool} for the selected poster.
    """
    from ..assets.selection import pick_poster

    # Get TMDB/TVDB IDs for the show. Prefer whatever's already cached (works
    # for both Plex and Jellyfin/Emby items) before ever attempting a live
    # Plex-only fetch -- a Jellyfin item has no Plex metadata to fetch at all,
    # and used to hard-crash this endpoint with a 500 (see CLAUDE.md Quirk
    # audit -- same class of bug as api_tv_show_tmdb()/preview.py, just never
    # fixed here since this route wasn't touched by those earlier passes).
    cached_tmdb_id, cached_tvdb_id = db.get_ids_for_rating_key(rating_key)
    is_plex_show = db.get_server_id_for_rating_key(rating_key) == "plex-1"

    tmdb_id = cached_tmdb_id
    tvdb_id = cached_tvdb_id

    if is_plex_show and not (tmdb_id or tvdb_id):
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        try:
            r = plex_session.get(url, headers=plex_headers(), timeout=6)
            r.raise_for_status()
        except Exception as e:
            if isinstance(e, HTTPException):
                raise
            logger.exception("Failed to fetch TV show metadata")
            raise HTTPException(status_code=500, detail="Couldn't load the show's details. The log has the details.")
        tmdb_id = extract_tmdb_id_from_metadata(r.text)
        tvdb_id = extract_tvdb_id_from_metadata(r.text)

    if tmdb_id and not tvdb_id:
        try:
            external_ids = get_tv_external_ids(tmdb_id)
            tvdb_id = external_ids.get("tvdb_id")
        except Exception:
            pass

    # v2.1.12: only a TVDB id -- ask TMDb for the show, else use TVDB/Fanart art
    # only, the same as a batch render, instead of a 404 the preview can't use.
    tmdb_id = tmdb_id_from_tvdb(tmdb_id, tvdb_id, "[SELECT POSTER]", rating_key=rating_key)
    # No TMDb key (or no ids): the media server's own poster, as a batch render uses.
    from .. import server_art
    why = server_art.why_for_show(tmdb_id, tvdb_id)
    if why:
        server_url, base_from = server_art.show_poster(rating_key, season_index)
        if server_url:
            logger.info("[SELECT POSTER] %s: %s, so using %s", rating_key, why, base_from)
            return {"url": server_url, "has_text": True}
        raise HTTPException(status_code=404, detail=f"The media server's poster can't be used ({base_from}); {why}")
    if not tmdb_id and not tvdb_id:
        raise HTTPException(status_code=404, detail="No TMDb or TVDB id for this show")

    # Get show details
    show_details = get_tv_show_details(tmdb_id) if tmdb_id else tvdb_only_show_details(rating_key)

    # Same candidate lists and picks as a batch render (backend/tmdb_render.py):
    # every source in the user's order, later sources only when earlier ones have
    # no match. No match returns 404 so the frontend can apply the preset's fallback.
    from .. import poster_sources
    from ..tmdb_render import series_set_id_for_seasons, custom_poster_override
    language_pref = db.get_setting("pref.language") or "en"
    custom = custom_poster_override("tv", tmdb_id, tvdb_id if season_index is not None else None, season_index)
    if custom:
        poster = custom  # Poster Import wins, as in a batch render
    elif season_index is not None:
        # The season follows the MediUX set the series pick would choose (the
        # preset's series filter), then falls back to the series posters.
        set_filter = series_poster_filter or poster_filter
        series_list = poster_sources.series_posters(
            tmdb_id, tvdb_id, show_details, language_pref=language_pref)
        all_posters = poster_sources.season_posters(
            tmdb_id, tvdb_id, season_index, show_details, series_list,
            series_set_id=series_set_id_for_seasons(tmdb_id, series_list, set_filter),
            language_pref=language_pref, stop_when=poster_filter)
        poster = pick_poster(all_posters, poster_filter)
    else:
        posters = poster_sources.series_posters(
            tmdb_id, tvdb_id, show_details, language_pref=language_pref, stop_when=poster_filter)
        poster = pick_poster(posters, poster_filter)

    if not poster:
        raise HTTPException(status_code=404, detail="No poster found")

    return {
        "url": poster.get("url"),
        "has_text": poster.get("has_text", None)
    }


@router.get("/tv-show/{rating_key}/labels", response_model=LabelsResponse)
def api_tv_show_labels(rating_key: str):
    # Labels are a Plex-only concept (Quirk #59/#93) -- same fix as the
    # movie-side api_movie_labels(): skip the doomed live fetch entirely for
    # a Jellyfin/Emby item instead of wasting a real Plex round-trip/timeout
    # on every grid label fetch for it.
    if db.get_server_id_for_rating_key(rating_key) != "plex-1":
        return LabelsResponse(labels=[])
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
    except Exception as e:
        logger.warning("[PLEX] Failed to fetch labels for TV show %s: %s", rating_key, e)
        return LabelsResponse(labels=[])

    try:
        root = ET.fromstring(r.text)
    except Exception:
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

    labels_sorted = sorted(labels)
    cache.update_tv_labels(rating_key, labels_sorted)

    # Piggyback: cache media info from the same response
    try:
        from ..config import extract_media_info_from_metadata
        media_info = extract_media_info_from_metadata(r.text)
        if media_info:
            db.update_tv_media_info(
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

    return LabelsResponse(labels=labels_sorted)


@router.get("/tv-show/{rating_key}/tmdb")
def api_tv_show_tmdb(rating_key: str):
    """Get TMDB ID for a TV show."""
    # This endpoint is otherwise Plex-only (a direct /library/metadata/{rating_key}
    # fetch below) -- for a Jellyfin/Emby item id it always fails, silently
    # starving the manual editor of poster/logo candidates (EditorPane.vue bails
    # out entirely once tmdb_id comes back null). Already known from whatever
    # scan/merge cached this row -- no live fetch needed for a non-Plex item.
    if db.get_server_id_for_rating_key(rating_key) != "plex-1":
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(rating_key)
        return {"tmdb_id": tmdb_id, "tvdb_id": tvdb_id}

    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"

    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
        logger.debug("[PLEX] GET %s -> %s", url, r.status_code)
    except Exception as e:
        logger.warning("[PLEX] Failed to fetch metadata for TV show %s: %s", rating_key, e)
        # The ids from the last scan are better than none.
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(rating_key)
        return {"tmdb_id": tmdb_id, "tvdb_id": tvdb_id}

    tmdb_id = extract_tmdb_id_from_metadata(r.text)
    tvdb_id = extract_tvdb_id_from_metadata(r.text)

    # v2.2.0-beta.12: Plex knows some shows only by TVDB id. Keep the TMDb id a
    # scan already found (this used to overwrite it with nothing, so the editor
    # had no artwork and MediUX/title cards lost the show), else ask TMDb.
    if not tmdb_id:
        stored_tmdb, stored_tvdb = db.get_ids_for_rating_key(rating_key)
        tvdb_id = tvdb_id or stored_tvdb
        tmdb_id = stored_tmdb or tmdb_id_from_tvdb(None, tvdb_id, "[TV]", "", rating_key)

    if tmdb_id and not tvdb_id:
        try:
            external_ids = get_tv_external_ids(tmdb_id)
            tvdb_id = external_ids.get("tvdb_id")
        except Exception:
            tvdb_id = tvdb_id

    if tmdb_id:
        cache.update_tv_tmdb(rating_key, tmdb_id)
    if tvdb_id:
        cache.update_tv_tvdb(rating_key, tvdb_id)

    # Piggyback: cache media info from the same response
    try:
        from ..config import extract_media_info_from_metadata
        media_info = extract_media_info_from_metadata(r.text)
        if media_info:
            db.update_tv_media_info(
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

    return {"tmdb_id": tmdb_id, "tvdb_id": tvdb_id}


@router.get("/tv-show/{rating_key}/seasons")
def api_tv_show_seasons(rating_key: str, force_refresh: bool = False):
    """The seasons, each with `v`: the version of its saved picture (0 = none
    saved yet), so a page asks for it again only when it changed."""
    from .asset_cache import _poster_cache_path as _plain_path
    out = []
    for s in _seasons_of(rating_key, force_refresh)["seasons"] or []:
        saved = _plain_path(str(s.get("key") or ""))
        try:
            v = int(saved.stat().st_mtime) if saved else 0
        except OSError:
            v = 0
        out.append({**s, "v": v})
    return {"seasons": out}


def _seasons_of(rating_key: str, force_refresh: bool = False):
    """Get seasons for a TV show from Plex (cached if available)."""
    if not force_refresh:
        cached = db.get_cached_tv_show(rating_key)
        if cached and cached.get("seasons"):
            return {"seasons": cached["seasons"]}

    # Real bug, same class as Quirk #90/#97: this endpoint was unconditionally
    # Plex-only, with no server_id check at all -- a Jellyfin-sourced show's
    # rating_key was never a real Plex id, so this always 500'd
    # ("Failed to fetch seasons"). Season enumeration for Jellyfin wasn't even
    # buildable until Quirk #100 confirmed it's possible; wired up here the
    # same session that capability landed.
    server_id = db.get_server_id_for_rating_key(rating_key)
    if server_id != "plex-1":
        from ..media_server import get_client
        client = get_client(server_id)
        if not client:
            raise HTTPException(404, f"No configured/enabled media server for server_id={server_id}")
        seasons = client.list_seasons(rating_key) if hasattr(client, "list_seasons") else []
        cache.update_tv_seasons(rating_key, seasons)
        return {"seasons": seasons}

    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/children"

    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)

        seasons = []
        for directory in root.findall(".//Directory"):
            season_key = directory.get("ratingKey")
            season_title = directory.get("title", "")
            season_index = directory.get("index")
            thumb = directory.get("thumb")

            if season_key and season_index is not None:
                seasons.append({
                    "key": season_key,
                    "title": season_title,
                    "index": int(season_index),
                    "thumb": thumb
                })

        # Sort by season index
        seasons.sort(key=lambda s: s["index"])

        cache.update_tv_seasons(rating_key, seasons)
        logger.debug("[PLEX] TV show %s has %d seasons", rating_key, len(seasons))
        return {"seasons": seasons}
    except Exception as e:
        logger.error(f"Failed to fetch seasons for TV show {rating_key}: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't load the seasons. The log has the details.")


@router.get("/tmdb/tv/{tmdb_id}/images")
def api_tmdb_tv_images(tmdb_id: int, season: Optional[int] = None, tvdb_id: Optional[int] = None):
    """Get images for a TV show or specific season from TMDB."""
    try:
        if season is not None:
            # Get season-specific images
            details = get_tv_show_details(tmdb_id)
            season_imgs = get_tv_season_images(tmdb_id, season, details.get("original_language"))
            tv_imgs = get_images_for_tv_show(tmdb_id, details.get("original_language"))

            # TVDB images (season-specific if available)
            tvdb_imgs = {"posters": [], "backdrops": [], "logos": []}
            fanart_imgs = {"posters": [], "backdrops": [], "logos": []}
            provided_tvdb_id = tvdb_id
            try:
                external_ids = get_tv_external_ids(tmdb_id)
                tvdb_id = provided_tvdb_id or external_ids.get("tvdb_id")
            except Exception:
                tvdb_id = provided_tvdb_id or None

            logger.debug(
                "[TVDB] Series external ids -> tvdb_id=%s api_key_present=%s",
                tvdb_id,
                bool(getattr(settings, "TVDB_API_KEY", "")),
            )

            logger.debug(
                "[TVDB] Season %s external ids -> tvdb_id=%s api_key_present=%s",
                season,
                tvdb_id,
                bool(getattr(settings, "TVDB_API_KEY", "")),
            )
            if tvdb_id and settings.TVDB_API_KEY:
                try:
                    logger.info("[TVDB] Fetching season %d images for tvdb_id=%s", season, tvdb_id)
                    # Fetch season-specific images from TVDB
                    tvdb_imgs = tvdb_client.get_season_images(int(tvdb_id), season)
                    logger.debug("[TVDB] Season %d result: %d posters, %d logos, %d backdrops",
                                season,
                                len(tvdb_imgs.get("posters", [])),
                                len(tvdb_imgs.get("logos", [])),
                                len(tvdb_imgs.get("backdrops", [])))
                except Exception as tvdb_err:
                    logger.warning("[TVDB] Failed to fetch season %d images for tvdb_id=%s: %s", season, tvdb_id, tvdb_err)
            else:
                if not tvdb_id:
                    logger.debug("[TVDB] No TVDB ID found for tmdb_id=%s", tmdb_id)
                if not settings.TVDB_API_KEY:
                    logger.debug("[TVDB] TVDB_API_KEY not configured")
                if tvdb_id and not settings.TVDB_API_KEY:
                    logger.info("[TVDB] TVDB ID present (%s) but TVDB_API_KEY is missing; skipping TVDB assets for season", tvdb_id)
                logger.debug("[TVDB] Skipping TVDB season fetch (tvdb_id=%s key_present=%s)", tvdb_id, bool(getattr(settings, "TVDB_API_KEY", "")))
                logger.debug("[TVDB] Skipping TVDB series fetch (tvdb_id=%s key_present=%s)", tvdb_id, bool(getattr(settings, "TVDB_API_KEY", "")))

            if tvdb_id and settings.FANART_API_KEY:
                try:
                    fanart_imgs = get_fanart_tv_images(int(tvdb_id))
                    logger.debug("[FANART] Season %d fanart result: posters=%d logos=%d backdrops=%d",
                                season,
                                len(fanart_imgs.get("posters", [])),
                                len(fanart_imgs.get("logos", [])),
                                len(fanart_imgs.get("backdrops", [])))
                except Exception as fanart_err:
                    logger.warning("[FANART] Failed to fetch season %d fanart for tvdb_id=%s: %s", season, tvdb_id, fanart_err)

            # Get API order from settings
            from ..api.ui_settings import api_order as _api_order
            api_order = _api_order() or ["tmdb", "fanart", "tvdb"]

            image_sources = {
                "tmdb": {"logos": tv_imgs.get("logos") or [], "posters": season_imgs.get("posters") or [], "backdrops": tv_imgs.get("backdrops") or []},
                "fanart": fanart_imgs,
                "tvdb": tvdb_imgs,
            }

            merged_logos: List[dict] = []
            merged_backdrops: List[dict] = []
            from .. import poster_sources
            language_pref = db.get_setting("pref.language") or "en"
            mdx_art = poster_sources.mediux_art(
                "tv", tmdb_id, details, language_pref=language_pref)
            mediux_backdrops = mdx_art["backdrops"]
            for source in api_order:
                if source in image_sources:
                    merged_logos.extend(image_sources[source].get("logos") or [])
                    merged_backdrops.extend(image_sources[source].get("backdrops") or [])
                elif source == "mediux":
                    merged_backdrops.extend(mediux_backdrops)
                    merged_logos.extend(mdx_art["logos"])
            if "mediux" not in api_order:
                merged_backdrops.extend(mediux_backdrops)
                merged_logos.extend(mdx_art["logos"])

            # Posters: the same ordered season list batch/webhook renders pick from
            # (season posters from every source). Fanart has no season posters; its
            # show posters stay at the end as before.
            fanart_show = (fanart_imgs.get("posters") or []) if "fanart" in poster_sources.source_order() else []
            merged_posters = poster_sources.season_posters(
                tmdb_id, tvdb_id, season, details, fanart_show,
                language_pref=language_pref,
                prefetched={"tmdb": season_imgs, "tvdb": tvdb_imgs},
            )

            return {
                "posters": merged_posters,
                "backdrops": merged_backdrops,
                "logos": merged_logos,
                # Finished MediUX artwork, offered as-is on the Square Art / Thumb Art pages.
                "mediux_square_art": mdx_art["square_art"],
                "mediux_thumbs": mdx_art["thumbs"],
            }
        else:
            # Get show-level images. TMDb images, external ids and MediUX don't
            # depend on each other, so they start together; TVDB and Fanart need
            # the TVDB id, so they start together once it's known.
            from concurrent.futures import ThreadPoolExecutor
            from .. import poster_sources
            details = get_tv_show_details(tmdb_id)
            language_pref = db.get_setting("pref.language") or "en"
            tvdb_imgs = {"posters": [], "backdrops": [], "logos": []}
            fanart_imgs = {"posters": [], "backdrops": [], "logos": []}
            provided_tvdb_id = tvdb_id
            _pool = ThreadPoolExecutor(max_workers=4)
            f_tmdb = _pool.submit(get_images_for_tv_show, tmdb_id, details.get("original_language"))
            f_ext = _pool.submit(get_tv_external_ids, tmdb_id)
            f_mdx = _pool.submit(poster_sources.mediux_art, "tv", tmdb_id, details, language_pref=language_pref)

            try:
                external_ids = f_ext.result()
                tvdb_id = provided_tvdb_id or external_ids.get("tvdb_id")
            except Exception:
                tvdb_id = provided_tvdb_id or None

            def _tvdb_series():
                logger.info("[TVDB] Fetching series images for tvdb_id=%s", tvdb_id)
                imgs = tvdb_client.get_series_images(int(tvdb_id))
                logger.info("[TVDB] Series images result: %d posters, %d logos, %d backdrops",
                            len(imgs.get("posters", [])), len(imgs.get("logos", [])), len(imgs.get("backdrops", [])))
                return imgs

            f_tvdb = _pool.submit(_tvdb_series) if (tvdb_id and settings.TVDB_API_KEY) else None
            f_fanart = _pool.submit(get_fanart_tv_images, int(tvdb_id)) if (tvdb_id and settings.FANART_API_KEY) else None
            _pool.shutdown(wait=False)

            if f_tvdb is not None:
                try:
                    tvdb_imgs = f_tvdb.result()
                except Exception as tvdb_err:
                    logger.warning("[TVDB] Failed to fetch images for tvdb_id=%s: %s", tvdb_id, tvdb_err)
            else:
                if not tvdb_id:
                    logger.debug("[TVDB] No TVDB ID found for tmdb_id=%s", tmdb_id)
                if not settings.TVDB_API_KEY:
                    logger.debug("[TVDB] TVDB_API_KEY not configured")
                if tvdb_id and not settings.TVDB_API_KEY:
                    logger.info("[TVDB] TVDB ID present (%s) but TVDB_API_KEY is missing; skipping TVDB assets for series", tvdb_id)

            if f_fanart is not None:
                try:
                    fanart_imgs = f_fanart.result()
                    logger.debug("[FANART] Series fanart result: posters=%d logos=%d backdrops=%d",
                                len(fanart_imgs.get("posters", [])),
                                len(fanart_imgs.get("logos", [])),
                                len(fanart_imgs.get("backdrops", [])))
                except Exception as fanart_err:
                    logger.warning("[FANART] Failed to fetch fanart for tvdb_id=%s: %s", tvdb_id, fanart_err)
            else:
                if not tvdb_id:
                    logger.debug("[FANART] No TVDB ID available for Fanart.tv lookup (tmdb_id=%s)", tmdb_id)
                if not settings.FANART_API_KEY:
                    logger.debug("[FANART] FANART_API_KEY not configured")
            tv_imgs = f_tmdb.result()

            # Get API order from settings
            from ..api.ui_settings import api_order as _api_order
            api_order = _api_order() or ["tmdb", "fanart", "tvdb"]

            # Build image sources dictionary
            image_sources = {
                "tmdb": {"logos": tv_imgs.get("logos") or [], "posters": tv_imgs.get("posters") or [], "backdrops": tv_imgs.get("backdrops") or []},
                "fanart": fanart_imgs,
                "tvdb": tvdb_imgs,
            }

            # Merge images based on API order
            merged_logos = []
            merged_backdrops = []
            mdx_art = f_mdx.result()
            mediux_backdrops = mdx_art["backdrops"]

            for source in api_order:
                if source in image_sources:
                    merged_logos.extend(image_sources[source].get("logos") or [])
                    merged_backdrops.extend(image_sources[source].get("backdrops") or [])
                elif source == "mediux":
                    merged_backdrops.extend(mediux_backdrops)
                    merged_logos.extend(mdx_art["logos"])
            if "mediux" not in api_order:
                merged_backdrops.extend(mediux_backdrops)
                merged_logos.extend(mdx_art["logos"])

            # Posters: the same ordered list batch/webhook renders pick from (all sources).
            merged_posters = poster_sources.series_posters(
                tmdb_id, tvdb_id, details, tv_imgs, language_pref=language_pref,
                prefetched={"tvdb": tvdb_imgs, "fanart": fanart_imgs},
            )

            logger.info(
                "[IMAGES] TV show tmdb_id=%s posters=%d backdrops=%d logos=%d",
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


@router.get("/tmdb/tv/{tmdb_id}/details")
def api_tmdb_tv_details(tmdb_id: int):
    """Get details for a TV show from TMDB."""
    try:
        details = get_tv_show_details(tmdb_id)
        return details
    except TMDBError as e:
        raise HTTPException(status_code=400, detail=str(e))
