"""Real, permanent media-server endpoints backing the Settings UI's Media
Servers section (Jellyfin-integration plan Phase 5 -- CLAUDE.md Quirk #60).
"""
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import SECRET_MASK
from ..media_server.base import ListingFailed

router = APIRouter(prefix="/media-server", tags=["media-server"])


@router.delete("/{server_id}/cache")
def api_purge_media_server_cache(server_id: str):
    """Purge everything cached for a media server that's been removed in
    Settings → Connections: its movie/TV/collection DB cache rows, label
    cache, retry-queue entries, Media Mirror sync state, and the on-disk
    poster/logo/backdrop/square-art files (plus thumbnails and the resend
    render cache) for each of its items.

    Called by the frontend only AFTER the settings save that removes the
    server has succeeded, mirroring DELETE /api/library/{id}. Deliberately
    leaves poster_history and the user's saved output files untouched.
    """
    from pathlib import Path
    from .. import database as db
    from ..config import (
        logger, settings, POSTER_CACHE_DIR, LOGO_CACHE_DIR, ART_CACHE_DIR, SQUARE_ART_CACHE_DIR, THUMB_ART_CACHE_DIR,
    )

    if not server_id or "/" in server_id or "\\" in server_id:
        raise HTTPException(status_code=400, detail="Invalid server id")

    # Refuse to purge a server that's still configured -- this endpoint is only
    # for cleaning up after a removal has actually been saved.
    from ..media_server.registry import _load_media_servers
    still_configured = any(
        isinstance(s, dict) and s.get("id") == server_id
        and (server_id != "plex-1" or bool(settings.PLEX_URL and settings.PLEX_TOKEN))
        for s in _load_media_servers()
    )
    if still_configured:
        raise HTTPException(status_code=409, detail=f"Server {server_id} is still configured -- remove it and save first")

    try:
        result = db.purge_server_cache(server_id)
    except Exception as e:
        logger.error("[MEDIA_SERVER] Failed to purge DB cache for %s: %s", server_id, e, exc_info=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't clear the server's cache. The log has the details.")

    cache_dirs = [Path(d) for d in (POSTER_CACHE_DIR, LOGO_CACHE_DIR, ART_CACHE_DIR, SQUARE_ART_CACHE_DIR, THUMB_ART_CACHE_DIR)]
    from ..kept_files import finished_dirs
    render_dirs = finished_dirs("poster_renders")
    removed_files = 0
    for rk in result["rating_keys"]:
        candidates = [d / f"{rk}.jpg" for d in render_dirs]
        for d in cache_dirs:
            candidates.append(d / "thumbs" / f"{rk}.jpg")
            for ext in ("jpg", "jpeg", "png", "webp"):
                candidates.append(d / f"{rk}.{ext}")
                candidates.append(d / f"tv_{rk}.{ext}")
        for p in candidates:
            try:
                if p.is_file():
                    p.unlink()
                    removed_files += 1
            except OSError as e:
                logger.warning("[MEDIA_SERVER] Couldn't remove cached file %s: %s", p, e)

    logger.info(
        "[MEDIA_SERVER] Removed server %s: %d items, %d cache files deleted",
        server_id, len(result["rating_keys"]), removed_files,
    )
    return {
        "status": "ok",
        "server_id": server_id,
        "items_removed": len(result["rating_keys"]),
        "cache_files_removed": removed_files,
        "rows_removed": result["counts"],
    }


class MediaServerTestRequest(BaseModel):
    type: str  # "plex" | "jellyfin" | "emby" | "silo"
    url: str
    token: Optional[str] = None    # Plex
    apiKey: Optional[str] = None   # Jellyfin/Emby
    pin: Optional[str] = None      # Silo main profile PIN
    # The id of the already-saved mediaServers entry being (re-)tested, if any --
    # needed so a masked credential (see below) can be resolved back to its real
    # stored value. Omitted/blank for a brand-new, not-yet-saved server.
    server_id: Optional[str] = None


@router.post("/test-connection")
def api_test_media_server_connection(payload: MediaServerTestRequest):
    """Tests a server BEFORE it's saved -- takes url/credentials directly in
    the body rather than reading a configured mediaServers entry, mirroring
    how test_plex_connection() already lets Settings validate a URL/token the
    user is still typing.

    Credential resolution: GET /api/ui-settings never returns a real
    Jellyfin/Emby apiKey -- it comes back as the literal SECRET_MASK
    placeholder ("********", see ui_settings.py's _mask_media_server_secrets).
    Testing an ALREADY-SAVED server (e.g. right after a page reload/backend
    restart, before the user has re-typed anything) would otherwise send that
    literal placeholder string as the real API key and always fail to
    connect -- a real bug reported directly by the user ("it could connect
    before restart"). test_plex_connection() already resolves this correctly
    for Plex by falling back to settings.PLEX_TOKEN; this mirrors that same
    pattern for Jellyfin/Emby by resolving the mask back to the real stored
    credential for `server_id`, when one is given."""
    token = payload.token
    api_key = payload.apiKey
    pin = payload.pin
    if payload.server_id and SECRET_MASK in (token, api_key, pin):
        from .. import database as db
        stored = next(
            (s for s in (db.get_ui_settings() or {}).get("mediaServers") or []
             if isinstance(s, dict) and s.get("id") == payload.server_id),
            None,
        )
        if stored:
            # The stored credential only goes to the stored address.
            from ..config import same_origin
            has_stored = bool(stored.get("token") or stored.get("apiKey") or stored.get("pin"))
            if has_stored and not same_origin(payload.url, stored.get("url")):
                return {"connected": False, "sections": [],
                        "error": "The address changed, so enter the API key again"}
            if token == SECRET_MASK:
                token = stored.get("token") or ""
            if api_key == SECRET_MASK:
                api_key = stored.get("apiKey") or ""
            if pin == SECRET_MASK:
                pin = stored.get("pin") or ""

    if payload.type == "plex":
        # PlexClient.test_connection() reads the global settings.PLEX_URL/
        # PLEX_TOKEN, not the url/token passed to its constructor (a known,
        # documented Phase 2 limitation -- CLAUDE.md Quirk #58) -- so testing
        # a not-yet-saved Plex URL has to go through the endpoint already
        # built for exactly this pre-save-test case instead.
        from .movies import test_plex_connection
        result = test_plex_connection(plex_url=payload.url, plex_token=token)
        # test_plex_connection() already returns a "sections" list on success --
        # passed straight through so this endpoint's response shape (used for
        # any additional Plex entry beyond the primary connection) matches the
        # Jellyfin/Emby branch below exactly, letting the frontend build the
        # same "✓ Connected! Found N movie libraries: ..." message either way.
        return {"connected": result.get("status") == "ok", "sections": result.get("sections") or []}

    if payload.type in ("jellyfin", "emby"):
        from ..media_server import JellyfinClient
        client = JellyfinClient(
            "test", url=payload.url,
            api_key=api_key or token or "",
            is_emby=(payload.type == "emby"),
        )
        connected = client.test_connection()
        # Same "sections" shape test_plex_connection() already returns (a
        # plain title/key/type list), so the frontend can build the identical
        # "✓ Connected! Found N movie libraries: ..." message for Jellyfin/
        # Emby instead of a bare boolean -- previously this endpoint only
        # ever returned {"connected": true/false}, giving no confirmation of
        # what was actually found, unlike Plex's test button. Best-effort:
        # a listing failure doesn't turn a genuinely successful connection
        # test into a failure, it just omits the library detail.
        sections = []
        if connected:
            try:
                sections = [
                    {"title": lib.name, "key": lib.id, "type": "movie" if lib.media_type == "movie" else "show"}
                    for lib in client.list_libraries()
                ]
            except Exception:
                sections = []
        return {"connected": connected, "sections": sections}

    if payload.type == "silo":
        from ..media_server.silo_client import SiloClient
        client = SiloClient("test", url=payload.url, api_key=api_key or token or "", pin=pin or None)
        connected = client.test_connection()
        sections = []
        if connected:
            try:
                sections = [{"title": lib.name, "key": lib.id, "type": "movie" if lib.media_type == "movie" else "show"}
                            for lib in client.list_libraries()]
            except Exception:
                sections = []
        result = {"connected": connected, "sections": sections}
        if connected and getattr(client, "profile_name", None):
            result["profile"] = client.profile_name
        if client.last_error:
            result["error"] = client.last_error
        return result

    raise HTTPException(400, f"Unknown server type: {payload.type}")


@router.get("/libraries")
def api_list_all_libraries():
    """Every library across every enabled, connected media server -- backs the
    Library Groups UI's 'pick libraries for this group' picker (Settings ->
    Library Groups), so the user never has to hand-type a server id/library id
    pair. Best-effort per server: one server being unreachable doesn't fail
    the whole listing, it just contributes zero libraries for that server_id
    (reported in `errors`) so the picker can still show every other server's
    libraries.
    """
    from ..media_server import get_enabled_clients

    libraries = []
    errors = []
    for client in get_enabled_clients():
        try:
            for lib in client.list_libraries():
                libraries.append({
                    "serverId": client.server_id,
                    "serverType": type(client).__name__.replace("Client", "").lower(),
                    "libraryId": lib.id,
                    "libraryName": lib.name,
                    "mediaType": lib.media_type,
                })
        except Exception as e:
            errors.append({"serverId": client.server_id, "error": str(e)})

    return {"libraries": libraries, "errors": errors}


def _update_scan_status(message: str) -> None:
    """Best-effort write into the SAME shared scan_status dict movies.py's own
    Plex scan already writes "current" into -- lets a Jellyfin/Emby linked-
    library scan (which runs synchronously right after the Plex scan, inside
    the same /api/scan-library request, see api_scan_library()'s own call to
    scan_all_linked_plex_libraries()) show up in the one scan-progress overlay
    the frontend already polls, instead of that phase running completely
    invisibly. A plain dict mutation (matching movies.py's own `scan_status.update(...)`
    pattern -- no lock there either), imported lazily to avoid a module-load-time
    circular import between movies.py and media_server.py. Never raises --
    a status-display failure must never be allowed to fail the actual scan."""
    try:
        from .movies import scan_status
        scan_status.update({"current": message})
    except Exception:
        pass


def _not_scanned(server_id: str, library_name: str, e: Exception) -> str:
    """Log a library that couldn't be read, and say what that means."""
    from ..config import logger
    from ..media_server import get_server_label
    logger.warning("[MEDIA_SERVER_SCAN] %s: %s wasn't scanned, and what Simposter has for it stays as it was: %s",
                   get_server_label(server_id), library_name or "a library", e)
    return f"{get_server_label(server_id)} didn't answer. Nothing was changed."


def _scan_one_library(client, server_id: str, library_id: str, media_type: str, library_name: str = "",
                      progress=None) -> dict:
    """Scan exactly one library on one non-Plex server and upsert its items.
    The shared building block for both the per-library scan (the normal UI
    path, per CLAUDE.md's Quirk about not scanning a whole server
    unconditionally) and scan-linked's per-member loop below."""
    from .. import database as db

    # Snapshot what this library already had cached, so genuinely new items
    # can be handed to auto-generate below (the non-Plex counterpart of the
    # Plex scan's own pre_scan_keys diff).
    pre_scan_rows = [
        r for r in (db.get_cached_movies(library_id=library_id) if media_type == "movie" else db.get_cached_tv_shows(library_id=library_id))
        if r.get("server_id") == server_id
    ]
    pre_scan_keys = {r.get("rating_key") or r.get("key") for r in pre_scan_rows}

    items = client.list_items(library_id, media_type)
    rows = [
        {"rating_key": i.id, "title": i.title, "year": i.year, "added_at": i.added_at, "tmdb_id": i.tmdb_id, "tvdb_id": i.tvdb_id,
         "imdb_id": getattr(i, "imdb_id", None)}
        for i in items
    ]
    if media_type == "movie":
        # v2.1.15: a movie with only an IMDb id gets its TMDb id from TMDb.
        from ..item_ids import fill_movie_tmdb_from_imdb
        fill_movie_tmdb_from_imdb(rows, f"[MEDIA_SERVER_SCAN:{server_id}]")
        for _item, _row in zip(items, rows):
            if not _item.tmdb_id and _row.get("tmdb_id"):
                _item.tmdb_id = _row["tmdb_id"]
        counts = db.upsert_media_server_movies(server_id, library_id, rows)
    else:
        # v2.1.13: a show with only a TVDB id gets its TMDb id from TMDb.
        from ..tvdb_match import fill_tmdb_from_tvdb
        fill_tmdb_from_tvdb(rows, f"[MEDIA_SERVER_SCAN:{server_id}]")
        counts = db.upsert_media_server_tv_shows(server_id, library_id, rows)

    # Media file path (a show's folder for TV), for overlay file-name conditions.
    try:
        db.set_file_paths(
            {i.id: ([i.file_path] if i.file_path else []) for i in items},
            is_tv=(media_type != "movie"),
        )
    except Exception as e:
        from ..config import logger
        logger.debug("[MEDIA_SERVER_SCAN] Failed to store file paths for %s: %s", library_id, e)

    # The server's own ratings, for overlay audience/critic rating rules.
    from .. import server_ratings
    server_ratings.store(
        server_id, server_ratings.kind_for_client(client),  # Plex has its own scan
        "movie" if media_type == "movie" else "tv",
        [(i.id, i.tmdb_id, getattr(i, "audience_rating", None), getattr(i, "critic_rating", None)) for i in items],
    )

    # Fetch poster/logo/backdrop art + video/audio media info for every
    # scanned item -- deliberately a SECOND pass, after the identity rows
    # above already exist (fetch_and_cache_poster()/etc route to the right
    # server via db.get_server_id_for_rating_key(), which needs the row
    # upserted first). Closes the gap Quirk #61's own docstring explicitly
    # deferred ("No poster/logo/backdrop/square_art fetching here -- that's
    # separate, later work") -- user-reported directly, after checking the DB
    # by hand and finding poster_url/logo_url/art_url/video_resolution/
    # audio_codec/audio_channels/video_codec/audio_language all null for
    # every Jellyfin-scanned row. Square art and labels are deliberately
    # skipped here, per the user's own confirmation: Jellyfin has no
    # square-art concept at all (Quirk #59), and this app's label-based
    # dedup/removal mechanism doesn't apply to non-Plex items either
    # (Quirk #59's remove_label()/add_label() no-ops).
    if progress is not None:
        progress.resize(len(items))  # the real size, now that the library is listed
    if items:
        _fetch_art_and_media_info_for_scan(items, media_type, client, progress)

    # Poster mode rules apply to the whole library group; re-apply them now
    # that this member's rows are current. Never fails the scan.
    try:
        from .. import poster_mode
        poster_mode.evaluate_group(poster_mode.group_id_for(server_id, str(library_id), media_type))
    except Exception as e:
        from ..config import logger as _log
        _log.warning("[MEDIA_SERVER_SCAN] Poster mode rules failed for %s library %s: %s", server_id, library_id, e)

    # Auto-generate posters for newly discovered items (background thread --
    # see process_new_media_server_content()). Skipped on a library's very
    # first scan (nothing cached beforehand): that's an initial import of
    # existing content, not new arrivals, and treating it as "new" would try
    # to re-render every poster in a freshly linked library at once.
    new_items = [r for r in rows if r["rating_key"] not in pre_scan_keys] if pre_scan_keys else []
    # v1.9.159: and none while a new install's setup wizard is still open.
    from ..first_run import setup_finished
    if new_items and not setup_finished():
        from ..config import logger as _log
        _log.info("[MEDIA_SERVER_SCAN] Setup isn't finished yet, so no posters are made for the %d new title(s) in %s library %s",
                  len(new_items), server_id, library_id)
        new_items = []
    # A "new" item whose TMDb/TVDB id belonged to an item that just left this
    # library is the same title re-imported under a new id (e.g. after an
    # upgrade): say so, rather than it looking like a second, unrelated send.
    if new_items:
        current_keys = {r["rating_key"] for r in rows}
        gone_ids: Dict[tuple, str] = {}  # (id kind, id) -> the key that left
        for r in pre_scan_rows:
            old_key = r.get("rating_key") or r.get("key")
            if old_key in current_keys:
                continue
            for k, v in (("tmdb", r.get("tmdb_id")), ("tvdb", r.get("tvdb_id"))):
                if v:
                    gone_ids[(k, str(v))] = str(old_key)
        from ..config import logger as _log
        from ..media_server import get_server_label
        for item in new_items:
            ids = [(k, str(v)) for k, v in (("tmdb", item.get("tmdb_id")), ("tvdb", item.get("tvdb_id"))) if v]
            old_key = next((gone_ids[i] for i in ids if i in gone_ids), None)
            if old_key:
                item["reimported"] = True
                item["reimported_from"] = old_key
                _log.info("[MEDIA_SERVER_SCAN] %s%s was re-imported on %s (new item id %s); its poster is sent again",
                          item.get("title") or item["rating_key"], f" ({item['year']})" if item.get("year") else "",
                          get_server_label(server_id), item["rating_key"])
    if new_items:
        try:
            from ..auto_generate import process_new_media_server_content_async
            process_new_media_server_content_async(server_id, library_id, media_type, new_items)
        except Exception as e:
            from ..config import logger as _log
            _log.warning("[MEDIA_SERVER_SCAN] Couldn't start auto-generation for %s library %s: %s", server_id, library_id, e)

    from .. import setup_later
    setup_later.check_async()  # the setup's sends this server missed

    return {
        "library_id": library_id,
        "library_name": library_name,
        "media_type": media_type,
        "item_count": len(items),
        "new_count": len(new_items),
        **counts,
    }


def _cache_collection_posters(server_id: str, items: list, label: str) -> None:
    """Download (or re-check) each collection's poster during the scan, so the
    Collections page loads from disk and a poster changed on the server is
    picked up (Quirk #248). Sets item["poster"] to the cached URL; items the
    server says have no poster are skipped. Never raises."""
    from concurrent.futures import ThreadPoolExecutor
    from ..config import logger
    from ..media_server import get_server_label
    from .movies import cache_collection_poster
    todo = [i for i in items if i.get("key") and i.get("has_poster") is not False]
    if not todo:
        return
    stats = {"downloaded": 0}
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            urls = list(pool.map(
                lambda i: cache_collection_poster(i["key"], server_id, i.get("image_version"), stats), todo))
    except Exception as e:
        logger.warning("[SCAN] %s: collection posters not cached: %s", label, e)
        return
    failed = 0
    for item, url in zip(todo, urls):
        if url:
            item["poster"] = url
        else:
            failed += 1
    if stats["downloaded"] or failed:
        logger.info("[SCAN] %s %s: %d collection poster(s) downloaded%s", get_server_label(server_id), label,
                    stats["downloaded"], f", {failed} couldn't be fetched" if failed else "")


def _scan_one_collection_library(client, server_id: str, library_id: str, library_name: str = "",
                                 progress=None) -> dict:
    """Collections mirror of _scan_one_library() above -- a genuinely separate
    function rather than a media_type="collection" branch inside it, since
    list_items()/upsert_media_server_movies()/_tv_shows() all have no concept
    of a collection at all (Collections is a movie-only Plex concept, Quirk
    #21/#128 -- JellyfinClient.list_collections() is its own method, not a
    list_items() filter). Was missing entirely until now: Quirk #128 built
    Jellyfin collection listing + a real upsert_media_server_collections()
    writer, but only ever wired them into the on-demand /api/collections
    endpoint (fired when a user actually visits the Collections page) -- this
    is the scan path itself, called from api_scan_linked_libraries()/
    scan_all_linked_plex_libraries() so a group's "Scan" click populates
    collection_cache the same way it already populates movie_cache/tv_cache,
    instead of only ever getting collections on first page visit.
    User-reported directly: "it did not scan jellyfins collections when i
    scanned a group." Each collection's poster is cached here too, and
    re-downloaded when the server reports a new version (Quirk #248)."""
    if not hasattr(client, "list_collections"):
        return {"library_id": library_id, "library_name": library_name, "media_type": "collection", "item_count": 0}
    from .. import database as db

    items = client.list_collections(library_id)
    _cache_collection_posters(server_id, items, library_name or library_id)
    rows = [
        {
            "rating_key": i["key"], "title": i.get("title") or "", "year": i.get("year"),
            "added_at": i.get("addedAt"),
            # "" overwrites a stored URL for a collection with no poster (None keeps it).
            "poster_url": "" if i.get("has_poster") is False else i.get("poster"),
        }
        for i in items
    ]
    counts = db.upsert_media_server_collections(server_id, library_id, rows)
    if progress is not None:
        progress.resize(len(items))
        progress.finish()
    return {
        "library_id": library_id,
        "library_name": library_name,
        "media_type": "collection",
        "item_count": len(items),
        **counts,
    }


def _fetch_art_and_media_info_for_scan(items, media_type: str, client, progress=None) -> None:
    """Concurrently fetches poster/logo/backdrop + video/audio media info for
    a just-upserted batch of Jellyfin/Emby items, mirroring the exact
    concurrent-fetch pattern movies.py's Plex scan already uses (same
    ThreadPoolExecutor shape) -- just wiring the ALREADY server-aware fetch
    functions (Quirk #65) into the one scan path that never called them.
    Poster/logo/backdrop use the same disk-cache functions the live serve
    endpoints use (no new "download this asset" logic); media info comes
    from MediaServerClient.get_item_metadata(), already built in Phase 3
    (CLAUDE.md Quirk #59).

    This is usually the single slowest part of a Jellyfin/Emby/Silo scan (up
    to 4 requests per item, and on a rate-limited server like Silo -- Quirk
    #240 -- that can genuinely take minutes for a large library) -- but
    nothing in here ever reported progress, so the shared scan-progress
    overlay just kept showing whatever processed/total a PRIOR phase (often
    the Plex scan that ran right before a linked-library scan, or this
    endpoint's own coarse step counter) had left behind for the entire
    duration. User-reported directly: a Silo scan looked "stuck" at
    "1187/1187 (100%)" the whole time it was actually still fetching art --
    that 1187/1187 was the just-finished Plex scan's own final numbers,
    never touched again once the Silo linked-library phase (which only ever
    updated the "current" text, see _update_scan_status()) took over.
    Resets and owns processed/total for the duration of this one phase; the
    caller's own coarse counter (if any) picks back up once this returns."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from .. import database as db
    from ..config import logger
    from .movies import (
        fetch_and_cache_poster, fetch_and_cache_logo, fetch_and_cache_backdrop,
        _poster_cache_url as _movie_poster_cache_url, _logo_cache_url, _art_cache_url,
        poster_changed_on_server, record_poster_version, asset_changed_on_server, record_asset_version,
        scan_status,
    )

    progress_total = len(items)
    progress_done = 0

    def _report_progress() -> None:
        # Called once per completed future, from the single thread driving
        # as_completed() below -- never from a worker thread -- so the plain
        # nonlocal counter needs no lock. Best-effort, matches
        # _update_scan_status()'s own "never allowed to fail the scan" rule.
        nonlocal progress_done
        progress_done += 1
        if progress is not None:
            try:
                progress.advance(1, f"{progress.label} ({progress_done}/{progress_total})" if progress.label else None)
            except Exception:
                pass

    is_tv = media_type != "movie"
    if is_tv:
        from .tv_shows import fetch_and_cache_tv_poster, _poster_cache_url as _tv_poster_cache_url
        update_poster = db.update_tv_poster
        update_logo = db.update_tv_logo_url
        update_art = db.update_tv_art_url
        update_media_info = db.update_tv_media_info
    else:
        update_poster = db.update_movie_poster
        update_logo = db.update_movie_logo_url
        update_art = db.update_movie_art_url
        update_media_info = db.update_movie_media_info

    # Skip the per-item metadata/logo/backdrop requests for items the server
    # hasn't saved since the last scan that fetched them (same Etag). The
    # poster check below needs no request when nothing changed, so it still
    # runs for every item.
    server_id = getattr(client, "server_id", None)
    try:
        known_etags = db.get_media_server_etags(server_id) if server_id else {}
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SCAN] Could not read stored item etags: %s", e)
        known_etags = {}
    skipped = 0

    def _one(item) -> None:
        nonlocal skipped
        rating_key = item.id
        etag = getattr(item, "etag", None)
        unchanged = bool(etag) and known_etags.get(rating_key) == etag
        try:
            # Re-download only when the server's poster version changed
            # (ImageTags.Primary) -- Quirk #152.
            version = getattr(item, "image_version", None)
            refresh = poster_changed_on_server(rating_key, version)
            if refresh:
                logger.info("[MEDIA_SERVER_SCAN] Poster changed on server for %s — refreshing", rating_key)
            if is_tv:
                poster_path = fetch_and_cache_tv_poster(rating_key, force_refresh=refresh)
                if poster_path:
                    update_poster(rating_key, _tv_poster_cache_url(rating_key, poster_path), item.library_id or "default")
            else:
                poster_path = fetch_and_cache_poster(rating_key, force_refresh=refresh)
                if poster_path:
                    update_poster(rating_key, _movie_poster_cache_url(rating_key, poster_path), item.library_id or "default")
            if refresh and poster_path:
                record_poster_version(rating_key, version)
                from .. import poster_drift
                poster_drift.check_after_download(getattr(client, "server_id", None), rating_key, poster_path)
        except Exception as e:
            logger.debug("[MEDIA_SERVER_SCAN] Poster fetch failed for %s: %s", rating_key, e)
        if is_tv and hasattr(client, "list_episode_media"):
            # A series has no streams of its own: it gets its best episode's
            # quality, and each season its own best episode's. Read every scan,
            # since an upgraded episode needn't change the series' Etag.
            try:
                from ..config import best_media_info
                episodes = client.list_episode_media(rating_key)
                if episodes:
                    info = best_media_info([i for _, i in episodes])
                    by_season: dict = {}
                    for season_id, ep_info in episodes:
                        if season_id:
                            by_season.setdefault(str(season_id), []).append(ep_info)
                    update_media_info(
                        rating_key,
                        video_resolution=info.get("video_resolution"),
                        audio_codec=info.get("audio_codec"),
                        audio_channels=info.get("audio_channels"),
                        video_codec=info.get("video_codec"),
                        audio_language=info.get("audio_language"),
                    )
                    db.set_season_media_info(server_id, rating_key, {k: best_media_info(v) for k, v in by_season.items()})
            except Exception as e:
                logger.debug("[MEDIA_SERVER_SCAN] Episode quality failed for %s: %s", rating_key, e)
        if unchanged:
            skipped += 1
            return
        # Logo/backdrop: re-download only when the server's image tag changed.
        def _art_refresh(kind: str, version):
            refresh = asset_changed_on_server(kind, rating_key, version)
            if refresh:
                logger.info("[MEDIA_SERVER_SCAN] %s changed on server for %s — refreshing", kind.capitalize(), rating_key)
            return refresh

        def _after_refresh(kind: str, version, path) -> None:
            record_asset_version(kind, rating_key, version)
            from .. import poster_drift
            poster_drift.check_after_download(server_id, rating_key, path, kind)

        try:
            logo_version = getattr(item, "logo_version", None)
            logo_refresh = _art_refresh("logo", logo_version)
            logo_path = fetch_and_cache_logo(rating_key, force_refresh=logo_refresh)
            if not logo_path and logo_refresh:
                # No image on the server: still record the version, or an item without one is re-checked every scan.
                record_asset_version("logo", rating_key, logo_version)
            if logo_path:
                if logo_refresh:
                    _after_refresh("logo", logo_version, logo_path)
                update_logo(rating_key, _logo_cache_url(rating_key, logo_path))
        except Exception as e:
            logger.debug("[MEDIA_SERVER_SCAN] Logo fetch failed for %s: %s", rating_key, e)
        try:
            art_version = getattr(item, "backdrop_version", None)
            art_refresh = _art_refresh("backdrop", art_version)
            art_path = fetch_and_cache_backdrop(rating_key, force_refresh=art_refresh)
            if not art_path and art_refresh:
                record_asset_version("backdrop", rating_key, art_version)  # none on the server: checked
            if art_path:
                if art_refresh:
                    _after_refresh("backdrop", art_version, art_path)
                update_art(rating_key, _art_cache_url(rating_key, art_path))
        except Exception as e:
            logger.debug("[MEDIA_SERVER_SCAN] Backdrop fetch failed for %s: %s", rating_key, e)
        if is_tv:
            # Quality came from the episodes above; the series item has none.
            if server_id and etag:
                db.set_media_server_etag(server_id, rating_key, etag)
            return
        try:
            meta = client.get_item_metadata(rating_key)
            update_media_info(
                rating_key,
                video_resolution=meta.video_resolution,
                audio_codec=meta.audio_codec,
                audio_channels=meta.audio_channels,
                video_codec=meta.video_codec,
                audio_language=meta.audio_language,
                edition=meta.edition,
            )
            # Only after the details were fetched, so a failed fetch is retried
            # next scan.
            if server_id and etag:
                db.set_media_server_etag(server_id, rating_key, etag)
        except Exception as e:
            logger.debug("[MEDIA_SERVER_SCAN] Media-info fetch failed for %s: %s", rating_key, e)

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(_one, item) for item in items]
        for _ in as_completed(futures):
            if progress_total:
                _report_progress()

    if skipped:
        logger.info("[MEDIA_SERVER_SCAN] Fetched art + media info for %d %s item(s); %d unchanged since the last scan were skipped",
                    len(items) - skipped, media_type, skipped)
    else:
        logger.info("[MEDIA_SERVER_SCAN] Fetched art + media info for %d %s item(s)", len(items), media_type)


@router.post("/{server_id}/scan")
def api_scan_media_server(server_id: str, library_id: Optional[str] = None, media_type: Optional[str] = None, library_name: Optional[str] = None):
    """Pull item data into movie_cache/tv_cache, tagged with this server's own
    server_id -- via upsert_media_server_movies()/_tv_shows() (database.py),
    deliberately separate from the existing Plex scan path
    (bulk_refresh_cache()/bulk_refresh_tv_cache(), used by /api/scan-library)
    so this can never risk mislabeling or orphaning real Plex data.

    Deliberately scoped to ONE library when `library_id`+`media_type` are
    given -- the real, always-used UI path is now the "Scan" button on a
    Plex library's row in Settings -> Library groups, which only ever scans
    libraries the user has actually linked (see scan-linked below and
    CLAUDE.md's Quirk on this). Scanning a whole server unconditionally
    (every library it has, whether tracked or not) would silently import and
    cache content the user never asked to track -- a real "clogs the DB with
    things I don't want" complaint raised directly by the user, which is why
    this is no longer the default/only mode. The whole-server mode is kept
    (no `library_id` given) purely for the temporary debug tooling / a
    deliberate manual re-sync -- it is NOT wired to any button in the real UI
    anymore.

    Plex is intentionally rejected here -- it already has its own scan flow
    (Settings -> Library groups -> Scan, /api/scan-library) which this does not
    replace or duplicate.

    `library_name` (optional): a display name for the shared scan-progress
    overlay (_update_scan_status()) -- the frontend already has this (the
    group member's own LibraryGroupMember.libraryName) and passing it through
    avoids a second, redundant client.list_libraries() call here just to look
    one up. Falls back to the bare library_id when omitted, which is still
    informative, just less friendly.
    """
    from ..media_server import get_client, PlexClient, get_server_label

    client = get_client(server_id)
    if not client:
        raise HTTPException(404, f"No mediaServers entry with id='{server_id}', or its type isn't supported yet")
    if isinstance(client, PlexClient):
        raise HTTPException(400, "Plex libraries already scan via Settings -> Library groups -- this endpoint is for Jellyfin/Emby only")

    if library_id:
        if not media_type:
            raise HTTPException(400, "media_type is required when library_id is given")
        display_name = library_name or library_id
        server_label = get_server_label(server_id)
        # Drives the SAME shared scan-progress overlay the Plex scan uses
        # (previously this standalone/Plex-less path had no connection to it
        # at all -- a Jellyfin/Emby-only group's "Scan" click showed nothing
        # globally, only LibraryGroupCard.vue's own local busy state). Guarded
        # against a concurrent Plex scan the same way movies.py's own
        # api_scan_library() guards against a concurrent run of itself.
        from .movies import scan_status
        from .. import database as db, scan_progress
        if scan_status.get("state") == "running":
            raise HTTPException(409, "A scan is already in progress")
        # One bar for the whole scan (Quirk #244): the library's items and, for a
        # movie library, its collections; sized from the last scan, then corrected.
        item_label = f"Scanning {server_label}: {display_name} ({'TV shows' if media_type == 'tv' else 'movies'})"
        est_items = db.count_cached_items(server_id, library_id, media_type, include_collections=False)
        est_colls = db.count_cached_items(server_id, library_id, media_type) - est_items
        scan_progress.start(est_items + est_colls, item_label)
        try:
            result = _scan_one_library(client, server_id, library_id, media_type, display_name,
                                       progress=scan_progress.phase(est_items, item_label))
            results = [result]
            # Collections have no media_type of their own in this app's model
            # (Quirk #21) -- scan them alongside a movie library, same as
            # api_scan_linked_libraries() does for a Plex-anchored group. Was
            # missing entirely here too, the same "on-demand endpoint built,
            # scan path never wired up" gap -- user-reported directly for a
            # Plex-less (standalone) movie group specifically.
            if True:  # TV libraries have collections too
                coll_label = f"Scanning {server_label}: {display_name} (collections)"
                results.append(_scan_one_collection_library(client, server_id, library_id, display_name,
                                                            progress=scan_progress.phase(est_colls, coll_label)))
            from .. import poster_drift, title_cards
            poster_drift.flush_notifications()
            if media_type == "tv":
                title_cards.after_scan()
            from .. import mediux_first
            mediux_first.after_scan()
            from .. import mediux_boxset
            mediux_boxset.queue_apply_new()
            from .. import arr_tags
            arr_tags.sync_after_scan(media_type)  # Simposter's tags in Radarr/Sonarr (v1.9.70)
            scan_progress.finish_scan("done")
        except ListingFailed as e:
            text = _not_scanned(server_id, display_name, e)
            scan_progress.finish_scan("error", text)
            raise HTTPException(503, text)
        except Exception as e:
            scan_progress.finish_scan("error", str(e))
            raise
        return {
            "server_id": server_id,
            "libraries": results,
            "total_movies_found": result["item_count"] if media_type == "movie" else 0,
            "total_shows_found": result["item_count"] if media_type == "tv" else 0,
        }

    libraries = client.list_libraries()
    library_results = []
    total_movies = 0
    total_shows = 0

    for lib in libraries:
        result = _scan_one_library(client, server_id, lib.id, lib.media_type, lib.name)
        library_results.append(result)
        if lib.media_type == "movie":
            total_movies += result["item_count"]
            library_results.append(_scan_one_collection_library(client, server_id, lib.id, lib.name))
        else:
            total_shows += result["item_count"]
            library_results.append(_scan_one_collection_library(client, server_id, lib.id, lib.name))

    return {
        "server_id": server_id,
        "libraries": library_results,
        "total_movies_found": total_movies,
        "total_shows_found": total_shows,
    }


@router.get("/status")
def api_media_server_status():
    """Lightweight, per-server reachability check for a TopNav status badge --
    mirrors /api/plex-status's own design (movies.py: cheap, polled
    periodically, never raises, "down" on any failure) but for every
    configured Jellyfin/Emby server. Plex is deliberately excluded here --
    it already has its own dedicated badge/endpoint; this is additive, not a
    replacement, and stays empty (so the frontend renders nothing extra) for
    any install with no non-Plex server configured.
    """
    from ..media_server import get_enabled_clients, PlexClient
    from .. import database as db

    # Name lookup for the badge label (Quirk on naming servers to disambiguate
    # e.g. two Jellyfin instances) -- fetched once, not per-client.
    settings_row = db.get_ui_settings() or {}
    names = {s.get("id"): s.get("name") for s in (settings_row.get("mediaServers") or [])}
    # Emby servers run on the Jellyfin client class, so the class name can't
    # tell them apart; the saved server type can.
    types = {s.get("id"): s.get("type") for s in (settings_row.get("mediaServers") or [])}

    results = []
    for client in get_enabled_clients():
        if isinstance(client, PlexClient):
            continue
        try:
            up = client.test_connection()
        except Exception:
            up = False
        results.append({
            "server_id": client.server_id,
            "type": (types.get(client.server_id)
                     or type(client).__name__.replace("Client", "")).lower(),
            "name": names.get(client.server_id),
            "status": "up" if up else "down",
        })
    return {"servers": results}


# --- First-run scans (v1.9.54) -------------------------------------------------
# The setup wizard used to start each picked library's scan from the browser,
# one after another (each waits out a running scan with 409s), so closing the
# tab during the first scan left the rest unscanned until the scheduled scan.
# The queue now runs here, in one background thread, whatever the browser does.

class InitialScanLibrary(BaseModel):
    server_id: str
    library_id: str
    media_type: str
    library_name: Optional[str] = None


class InitialScansRequest(BaseModel):
    plex: bool = False
    libraries: list[InitialScanLibrary] = []


_initial_scans_running = False
_INITIAL_SCAN_WAIT_SECONDS = 5
_INITIAL_SCAN_MAX_WAITS = 720  # an hour of waiting for one running scan


def _run_initial_scans(req: InitialScansRequest) -> None:
    global _initial_scans_running
    import json
    import time
    from .. import database as db
    import logging
    log = logging.getLogger("simposter")
    jobs = []
    if req.plex:
        def plex_scan():
            from .movies import api_scan_library
            api_scan_library(library_id=None, force_poster_refresh=False)
        jobs.append(("Plex libraries", plex_scan))
    for lib in req.libraries:
        def one(lib=lib):
            api_scan_media_server(lib.server_id, library_id=lib.library_id, media_type=lib.media_type,
                                  library_name=lib.library_name or lib.library_id)
        jobs.append((lib.library_name or lib.library_id, one))
    # What's left is kept, so a restart in the middle picks it up again
    # (resume_initial_scans); a half-read list never counts as new titles.
    left = req.model_dump()

    def keep(value):
        try:
            db.set_setting(_INITIAL_SCANS_KEY, value)
        except Exception as e:
            log.debug("[SCAN] Couldn't keep the list of first scans: %s", e)

    try:
        for n, (name, job) in enumerate(jobs):
            done = n - (1 if req.plex else 0)
            keep(json.dumps({"plex": req.plex and n == 0, "libraries": left["libraries"][max(0, done):]}))
            for _ in range(_INITIAL_SCAN_MAX_WAITS):
                try:
                    job()
                    break
                except HTTPException as e:
                    if e.status_code != 409:
                        log.warning("[SCAN] First-run scan of %s failed: %s", name, e.detail)
                        break
                    time.sleep(_INITIAL_SCAN_WAIT_SECONDS)
                except Exception as e:
                    log.warning("[SCAN] First-run scan of %s failed: %s", name, e)
                    break
    finally:
        keep("")
        _initial_scans_running = False


# "app.": pressing Finish saves Settings, which must keep it (database._KEPT_SETTINGS_PREFIXES).
_INITIAL_SCANS_KEY = "app.initial_scans_left"


def resume_initial_scans() -> None:
    """At startup: the first scans a restart cut off run again. Never raises."""
    import json
    from .. import database as db
    try:
        raw = db.get_setting(_INITIAL_SCANS_KEY)
        if not raw:
            return
        out = api_initial_scans(InitialScansRequest(**json.loads(raw)))
        from ..config import logger as _log
        _log.info("[SCAN] Simposter restarted before the first library scans were done; scanning the %d left", out.get("count") or 0)
    except Exception as e:
        from ..config import logger as _log
        _log.warning("[SCAN] Couldn't pick up the first library scans again: %s", e)


@router.post("/initial-scans")
def api_initial_scans(req: InitialScansRequest):
    """Scan the libraries picked in the setup wizard, one after another, in
    the background. A second call while a queue is running is ignored."""
    global _initial_scans_running
    import threading
    if _initial_scans_running:
        return {"status": "already_running"}
    if not req.plex and not req.libraries:
        return {"status": "nothing_to_scan"}
    _initial_scans_running = True
    threading.Thread(target=_run_initial_scans, args=(req,), daemon=True, name="initial-scans").start()
    return {"status": "queued", "count": len(req.libraries) + (1 if req.plex else 0)}


@router.post("/scan-linked")
def api_scan_linked_libraries(server_id: str, library_id: str):
    """The real scan trigger for the merged-grid feature (Quirk #65): given a
    Plex library that was just scanned normally (the existing /api/scan-library
    flow), find its LibraryGroup (if any -- Quirk #62/#64) and scan every OTHER
    member (Jellyfin/Emby) too, so a single "Scan" click on a linked Plex
    library's row covers all its linked servers. A library with no group, or
    a group with no other members, is a silent no-op -- most libraries have
    neither, so this must never surface as an error for the common case.

    Deliberately does not scan the `server_id`/`library_id` pair passed in --
    that's assumed to be the Plex side, already scanned by the caller via the
    existing /api/scan-library flow, immediately before this is called.

    Updates the same shared scan_status dict movies.py's own Plex scan writes
    to, with the member's own library name (from the group's stored
    LibraryGroupMember.libraryName snapshot -- Quirk #62) and server label
    (get_server_label(), honors a custom Settings name) plus which content
    type is currently being fetched -- previously this whole phase ran
    completely silently, so the scan overlay looked frozen/finished the
    instant the Plex portion ended even though a real, sometimes lengthy
    Jellyfin/Emby scan was still running in the background. User-reported
    directly: "it did not scan jellyfins collections when i scanned a group
    (seemed to only scan plex's library)" -- partly a real gap (collections
    genuinely weren't scanned, fixed above) and partly this exact invisibility
    making a real, working Jellyfin movie/TV scan look like it never ran."""
    from ..config import get_library_group_for
    from ..media_server import get_client, get_server_label
    from .. import database as db, scan_progress

    scanned = []
    errors = []
    for media_type in ("movie", "tv"):
        group = get_library_group_for(server_id, library_id, media_type)
        members = group.get("members") if group else None
        if not members or len(members) <= 1:
            continue
        for member in members:
            member_server_id = member.get("serverId")
            member_library_id = member.get("libraryId")
            member_library_name = member.get("libraryName") or member_library_id
            if member_server_id == server_id and member_library_id == library_id:
                continue
            client = get_client(member_server_id)
            if not client:
                errors.append({"server_id": member_server_id, "library_id": member_library_id, "error": "server not configured or unsupported"})
                continue
            server_label = get_server_label(member_server_id)
            # This library's share of the scan's progress bar (Quirk #244),
            # added to the total up front by linked_scan_budget().
            est_items = db.count_cached_items(member_server_id, member_library_id, media_type, include_collections=False)
            # Sized before scanning, the same way linked_scan_budget() sized them.
            est_colls = db.count_cached_items(member_server_id, member_library_id, media_type) - est_items
            item_label = f"Scanning {server_label}: {member_library_name} ({'TV shows' if media_type == 'tv' else 'movies'})"
            item_phase = scan_progress.phase(est_items, item_label)
            try:
                result = _scan_one_library(client, member_server_id, member_library_id, media_type, member_library_name,
                                           progress=item_phase)
                scanned.append({"server_id": member_server_id, **result})
            except Exception as e:
                _not_scanned(member_server_id, member_library_name, e)
                errors.append({"server_id": member_server_id, "library_id": member_library_id, "error": str(e)})
            item_phase.finish()
            # Collections are a movie-only Plex concept (Quirk #21) with no
            # media_type of their own in the Library Group model -- scan them
            # alongside a linked member's movie library, not as a separate
            # loop iteration. See _scan_one_collection_library()'s own
            # docstring for why this was missing entirely until now.
            if True:  # TV libraries have collections too
                coll_phase = scan_progress.phase(est_colls, f"Scanning {server_label}: {member_library_name} (collections)")
                try:
                    coll_result = _scan_one_collection_library(client, member_server_id, member_library_id,
                                                               member_library_name, progress=coll_phase)
                    scanned.append({"server_id": member_server_id, **coll_result})
                except Exception as e:
                    errors.append({"server_id": member_server_id, "library_id": member_library_id, "media_type": "collection", "error": str(e)})
                coll_phase.finish()
        # A Plex library_id only ever belongs to one media type's groups (movie
        # libraries and TV libraries are tracked in separate lists) -- once a
        # match is found, the other media_type has nothing left to check.
        break

    if any(e.get("media_type") == "tv" for e in scanned):
        from .. import title_cards
        title_cards.after_scan()
    if scanned:
        from .. import mediux_first
        mediux_first.after_scan()
        from .. import mediux_boxset
        mediux_boxset.queue_apply_new()
    return {"scanned": scanned, "errors": errors}


def _linked_members(library_id: Optional[str]) -> list:
    """[(plex library id, media type, member)] for every non-Plex member linked
    to a Plex library (all of them, or one `library_id`), in the order
    scan_all_linked_plex_libraries() scans them."""
    from .. import database as db
    from ..config import get_library_group_for
    groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    plex_ids = []
    for group in groups:
        for member in group.get("members") or []:
            if member.get("serverId") == "plex-1" and member.get("libraryId"):
                lid = str(member["libraryId"])
                if (library_id is None or lid == str(library_id)) and lid not in plex_ids:
                    plex_ids.append(lid)
    out = []
    for lid in plex_ids:
        for media_type in ("movie", "tv"):
            group = get_library_group_for("plex-1", lid, media_type)
            members = (group or {}).get("members") or []
            if len(members) <= 1:
                continue
            for m in members:
                if m.get("serverId") == "plex-1" and str(m.get("libraryId")) == lid:
                    continue
                out.append((lid, media_type, m))
            break
    return out


def linked_scan_budget(library_id: Optional[str] = None) -> int:
    """Progress units for the linked libraries a Plex scan also scans: each
    one's item count from the last scan (scan_progress, Quirk #244)."""
    from .. import database as db
    return sum(db.count_cached_items(m.get("serverId"), m.get("libraryId"), media_type)
               for _lid, media_type, m in _linked_members(library_id))


def scan_all_linked_plex_libraries(library_id: Optional[str] = None) -> dict:
    """Runs api_scan_linked_libraries() for every Plex library that has a
    LibraryGroup, or just ONE specific library_id when given. The single
    source of truth for "also scan whatever's linked" -- used by:
    (1) api_scan_library() (movies.py) after ANY Plex scan, single-library OR
        "Scan All Libraries" -- previously only the single-library UI path
        (SettingsView.vue's scanLibrary(), via its own frontend-side
        scan-linked fetch, gated on `if (libraryId)`) ever triggered this;
        "Scan All Libraries" scanned every Plex library but never called
        scan-linked for ANY of them, so a linked Jellyfin/Emby library never
        got refreshed at all when a user scanned that way -- a real,
        reported gap ("its also only scanning plex?").
    (2) the scheduled scan, indirectly -- it runs api_scan_library(), which
        calls this, so linked libraries are scanned once per scheduled run.
    Reads `libraryGroups` fresh from the DB, the same way every other
    settings-reading helper in this app does. A no-op (empty result) for an
    install with no groups at all, or none linking a Jellyfin/Emby library --
    the common case, so this must never be treated as an error."""
    from .. import database as db

    ui_settings = db.get_ui_settings() or {}
    groups = ui_settings.get("libraryGroups") or []
    plex_library_ids = set()
    for group in groups:
        for member in group.get("members") or []:
            if member.get("serverId") == "plex-1" and member.get("libraryId"):
                if library_id is None or str(member["libraryId"]) == str(library_id):
                    plex_library_ids.add(str(member["libraryId"]))

    all_scanned = []
    all_errors = []
    for lib_id in plex_library_ids:
        try:
            result = api_scan_linked_libraries(server_id="plex-1", library_id=lib_id)
            all_scanned.extend(result.get("scanned") or [])
            all_errors.extend(result.get("errors") or [])
        except Exception as e:
            all_errors.append({"server_id": "plex-1", "library_id": lib_id, "error": str(e)})

    return {"scanned": all_scanned, "errors": all_errors}


def _collection_matching_state(group: dict) -> dict:
    """Everything the Collections page's "Collection matching" window needs:
    each server's collections, and one row per collection on the anchor
    server (Plex when it's in the group, else the first member) showing which
    collection on every other server currently counts as the same one --
    automatic title match or a manual override."""
    from .. import database as db
    from ..media_server import get_server_label

    pairs = [(m.get("serverId"), m.get("libraryId")) for m in group.get("members") or [] if m.get("serverId") and m.get("libraryId")]
    server_ids: list = []
    for sid, _ in pairs:
        if sid not in server_ids:
            server_ids.append(sid)
    anchor = "plex-1" if "plex-1" in server_ids else (server_ids[0] if server_ids else None)
    overrides = group.get("collectionMatchOverrides") or {}

    items = db.get_cached_collections_multi(pairs, merge_items=False) if pairs else []
    by_server = {sid: [] for sid in server_ids}
    keyed = []
    for it in items:
        sid = it.get("server_id") or "plex-1"
        if sid not in by_server:
            continue
        by_server[sid].append({"rating_key": it.get("rating_key"), "title": it.get("title") or ""})
        keyed.append((sid, it.get("rating_key"), db.collection_match_key(it, overrides)))
    for sid in by_server:
        by_server[sid].sort(key=lambda c: c["title"].lower())

    rows = []
    for c in by_server.get(anchor, []):
        key = next(k for s, rk, k in keyed if s == anchor and rk == c["rating_key"])
        partners = {}
        overridden = f"{anchor}:{c['rating_key']}" in overrides
        for sid in server_ids:
            if sid == anchor:
                continue
            match = next((rk for s, rk, k in keyed if s == sid and k == key), None)
            partners[sid] = match
            if match and f"{sid}:{match}" in overrides:
                overridden = True
        rows.append({"rating_key": c["rating_key"], "title": c["title"], "partners": partners, "manual": overridden})

    return {
        "group": {"id": group.get("id"), "name": group.get("name")},
        "anchor_server_id": anchor,
        "servers": [{"server_id": sid, "label": get_server_label(sid)} for sid in server_ids],
        "collections": by_server,
        "rows": rows,
    }


@router.get("/collection-matching")
def api_get_collection_matching(server_id: str, library_id: str, media_type: str = "movie"):
    """Collection matching for the Library Group (movie or TV) that (server_id,
    library_id) belongs to. Returns {"group": None} when it's in no group."""
    from ..config import get_library_group_for
    group = get_library_group_for(server_id, library_id, "tv" if media_type == "tv" else "movie")
    if not group:
        return {"group": None}
    return _collection_matching_state(group)


class CollectionMatchUpdate(BaseModel):
    group_id: str
    anchor_rating_key: str
    # server_id -> the chosen collection's rating_key on that server, or None
    # for "no matching collection on this server". Ignored when reset=True.
    partners: dict = {}
    reset: bool = False


@router.post("/collection-matching")
def api_set_collection_matching(payload: CollectionMatchUpdate):
    """Set (or reset to automatic) one row of the matching window. All of a
    row's choices share one manual key, so they merge with each other and
    with nothing else; servers set to "none" are split off. Saved
    immediately, like the grid's other live controls."""
    from .. import database as db

    groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    group = next((g for g in groups if g.get("id") == payload.group_id), None)
    if not group:
        raise HTTPException(404, "Library group not found")
    state_anchor = "plex-1" if any(m.get("serverId") == "plex-1" for m in group.get("members") or []) else \
        next((m.get("serverId") for m in group.get("members") or [] if m.get("serverId")), None)
    if not state_anchor:
        raise HTTPException(400, "Library group has no members")

    overrides = dict(group.get("collectionMatchOverrides") or {})
    anchor_entry = f"{state_anchor}:{payload.anchor_rating_key}"
    row_key = f"row:{anchor_entry}"
    # Clear this row's previous choices before applying the new ones.
    overrides = {k: v for k, v in overrides.items() if v != row_key and k != anchor_entry}
    if not payload.reset:
        overrides[anchor_entry] = row_key
        member_servers = {m.get("serverId") for m in group.get("members") or []}
        for sid, rk in (payload.partners or {}).items():
            if rk and sid in member_servers and sid != state_anchor:
                overrides[f"{sid}:{rk}"] = row_key

    updated = db.set_library_group_collection_overrides(payload.group_id, overrides)
    if not updated:
        raise HTTPException(404, "Library group not found")
    return _collection_matching_state(updated)


@router.get("/library-group")
def api_get_library_group(server_id: str, library_id: str, media_type: str):
    """Backs the Movies/TV grid toolbar's live "prefer" dropdown (Quirk #85) --
    returns the whole Library Group a (server_id, library_id) pair belongs to
    (members + its current preferredServerId), or {"group": null} when it's
    in no group at all, in which case the toolbar shows nothing."""
    from ..config import get_library_group_for
    return {"group": get_library_group_for(server_id, library_id, media_type)}


class PreferredServerUpdate(BaseModel):
    server_id: str
    library_id: str
    media_type: str
    preferred_server_id: str


@router.post("/library-group/preferred-server")
def api_set_library_group_preferred_server(payload: PreferredServerUpdate):
    """The write side of the toolbar dropdown above -- persists immediately
    on every change (like the grid's other toolbar controls), not gated
    behind Settings -> Library groups' own Save button, since this is edited from
    a different page now (Quirk #85 moved it out of Settings entirely)."""
    from .. import database as db
    updated = db.set_library_group_preferred_server(
        payload.server_id, payload.library_id, payload.media_type, payload.preferred_server_id
    )
    if updated is None:
        raise HTTPException(404, "No Library Group found for this library")
    return {"group": updated}


class MergeItemsUpdate(BaseModel):
    server_id: str
    library_id: str
    media_type: str
    merge_items: bool


@router.post("/library-group/merge-items")
def api_set_library_group_merge_items(payload: MergeItemsUpdate):
    """The write side of the Merge Items checkbox (Settings -> Library groups) --
    persists immediately on every change instead of waiting for Settings'
    own page-wide Save button, matching the preferred-server endpoint above.
    Added specifically to remove any dependency on remembering to click Save
    (or on correctly navigating the "unsaved changes" confirm dialog) before
    the toggle can take effect for the Movies/TV grid's own merge-aware
    fetch."""
    from .. import database as db
    updated = db.set_library_group_merge_items(
        payload.server_id, payload.library_id, payload.media_type, payload.merge_items
    )
    if updated is None:
        raise HTTPException(404, "No Library Group found for this library")
    return {"group": updated}


@router.get("/library-groups/status")
def api_library_groups_status():
    """Media Mirror and Overlay Refresh status per library group, for the
    summary line on each group card in Settings → Library groups. Both are set on
    their own pages and saved straight to the DB, so they're read fresh here."""
    from .. import database as db
    from .. import scheduler as scheduler_module
    out = {}
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        gid = group.get("id")
        if not gid:
            continue
        media_type = group.get("mediaType") or "movie"
        mirror = group.get("mirror") or {}
        mirror_next = None
        if mirror.get("enabled") and mirror.get("scheduleEnabled"):
            # The job is keyed by whichever member the schedule was saved from.
            for m in group.get("members") or []:
                sched = scheduler_module.get_media_mirror_schedule(m.get("serverId"), m.get("libraryId"), media_type)
                if sched and sched.get("next_run_time"):
                    mirror_next = sched["next_run_time"]
                    break
        refresh_cfg = group.get("overlayRefresh") or {}
        out[gid] = {
            "mirror": {
                "enabled": bool(mirror.get("enabled")),
                "sourceServerId": mirror.get("sourceServerId"),
                "targetServerIds": mirror.get("targetServerIds") or [],
                "scheduleEnabled": bool(mirror.get("scheduleEnabled")),
                "lastRunAt": mirror.get("lastRunAt"),
                "nextRun": mirror_next,
            },
            "overlayRefresh": {
                "enabled": bool(refresh_cfg.get("enabled")),
                "scheduleCron": refresh_cfg.get("scheduleCron") or "",
                "lastRunAt": refresh_cfg.get("lastRunAt"),
                "nextRun": (scheduler_module.get_overlay_refresh_schedule(gid) or {}).get("next_run_time"),
            },
        }
    return {"groups": out}
