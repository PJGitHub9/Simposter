"""The full library scan (POST /scan-library) with its progress status, and the
Plex collections fetch it shares with /collections. Split out of movies.py;
movies.py re-exports these names and includes this router."""
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from ..config import settings, plex_headers, logger, get_plex_movies, plex_session, get_reuse_cached_poster_days, purge_stale_render_cache_by_tmdb, extract_tmdb_id_from_metadata, extract_media_paths_from_metadata, extract_tvdb_id_from_metadata
from .. import cache, database as db, poster_drift, scan_progress
from .tv_shows import _get_plex_tv_shows, api_tv_show_labels
from .asset_cache import _art_cache_url, _art_thumbnail, _logo_cache_url, _poster_cache_path, _poster_cache_url, _prewarm_streaming_providers_async, _square_art_cache_url, _square_art_thumbnail, asset_changed_on_server, cache_collection_poster, fetch_and_cache_backdrop, fetch_and_cache_logo, fetch_and_cache_poster, fetch_and_cache_square_art, fetch_unless_absent, poster_changed_on_server, record_asset_version, record_poster_version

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


# --- Plex Collections ---
def _get_plex_collections(lib_ids: Optional[List[str]] = None) -> List[dict]:
    """Fetch collections from Plex libraries."""
    if lib_ids is None:
        lib_ids = list(getattr(settings, "PLEX_MOVIE_LIB_IDS", []) or [settings.PLEX_MOVIE_LIBRARY_NAME])
        # TV libraries have collections too.
        lib_ids += [str(i) for i in (getattr(settings, "PLEX_TV_SHOW_LIB_IDS", []) or []) if str(i) not in lib_ids]

    items: List[dict] = []
    for lib_id in lib_ids:
        if not lib_id:
            continue  # no Plex library picked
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


def _new_for_auto_generate(cached: List[Dict[str, Any]], pre_scan_keys: set, lib_id, kind: str) -> List[Dict[str, Any]]:
    """The titles of one library this scan should make posters for.

    A title is new when its rating key wasn't cached before the scan. A
    library whose titles were ALL unknown before is being scanned for the
    first time (a new install, or a library just added): those titles were
    already there, so this scan only sets the starting point and makes no
    posters (v1.9.158). Before, a fresh install's first scan treated every
    title as new and made a poster for each once auto-generate was on, even
    with "New titles only" picked in the setup wizard. The Jellyfin/Emby/Silo
    scan already skipped a library's first scan the same way (media_server.py).
    """
    new = [x for x in cached if x.get("rating_key") not in pre_scan_keys]
    from ..first_run import setup_finished
    if new and not setup_finished():
        logger.info("[SCAN] Setup isn't finished yet, so no posters are made for the %d new title(s) in %s library %s",
                    len(new), kind, lib_id)
        return []
    if new and len(new) == len(cached):
        logger.info("[SCAN] First scan of %s library %s: its %d title(s) are the starting point, "
                    "not new arrivals, so no posters are made for them", kind, lib_id, len(new))
        return []
    return new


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
    explicitly (the "Force Refresh All Art" action, Settings -> Library groups) to
    get the old always-refetch behavior when actually wanted (e.g. after
    bulk-changing posters directly in Plex)."""
    # Prevent multiple simultaneous scans (outside the try: the error handler
    # below would otherwise mark the scan that IS running as failed).
    if scan_status.get("state") == "running":
        logger.warning("[SCAN] Scan already in progress, rejecting new scan request")
        raise HTTPException(status_code=409, detail="Scan already in progress")
    # Running from the start, so the popup's first poll doesn't see the
    # previous scan's "done" while Plex is still listing (scan_progress, Quirk #244).
    scan_progress.start(0, "Reading the library list")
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
                db.touch_tmdb_last_seen_many("movie", [m.get("tmdb_id") for m in db.get_cached_movies(lib_id)])
            except Exception as e:
                logger.debug(f"[SCAN] Failed to update tmdb_last_seen for library {lib_id}: {e}")

            # Trigger auto-generation for new movies
            auto_movies = _new_for_auto_generate(cached_movies, pre_scan_movie_keys, lib_id, "movie")
            if auto_movies:
                try:
                    results = auto_generate.process_new_content_for_library(
                        library_id=lib_id,
                        new_movies=auto_movies,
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
                db.touch_tmdb_last_seen_many("tv-show", [s.get("tmdb_id") for s in db.get_cached_tv_shows(lib_id)])
            except Exception as e:
                logger.debug(f"[SCAN] Failed to update tmdb_last_seen for TV library {lib_id}: {e}")

            # Trigger auto-generation for new TV shows
            auto_shows = _new_for_auto_generate(cached_shows, pre_scan_tv_keys, lib_id, "TV")
            if auto_shows:
                try:
                    results = auto_generate.process_new_content_for_library(
                        library_id=lib_id,
                        new_movies=[],
                        new_tv_shows=auto_shows,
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
        from .. import setup_later
        setup_later.check_async()  # the setup's sends a server missed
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
