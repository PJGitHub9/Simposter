"""Finding the item a webhook is about: Plex lookups by TMDb or TVDb id with
retries, the Jellyfin/Emby counterparts and which server and library a webhook
targets. Split out of webhooks.py; webhooks.py re-exports these names."""
from typing import Optional, List, Callable
import xml.etree.ElementTree as ET
import time

from ..config import logger, settings, plex_headers, plex_session
from .. import database as db
from ..media_server import get_client


def find_plex_movie_by_tmdb_id(tmdb_id: int, library_id: Optional[str] = None) -> Optional[tuple]:
    """
    Find a Plex movie's rating_key by its TMDb ID.

    Args:
        tmdb_id: The TMDb ID to search for
        library_id: Optional library ID to search in (defaults to all movie libraries)

    Returns:
        Tuple of (rating_key, library_id) if found, None otherwise
    """
    try:
        # Get Plex library to search
        if library_id:
            libraries = [{"key": library_id}]
        else:
            # Get all movie libraries from settings
            lib_url = f"{settings.PLEX_URL}/library/sections"
            r = plex_session.get(lib_url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            libraries = [
                {"key": sec.get("key")}
                for sec in root.findall(".//Directory[@type='movie']")
            ]

        # Search each library for the TMDb ID
        for lib in libraries:
            lib_key = lib["key"]
            # includeGuids=1 is required to get external IDs (TMDb, IMDB, etc.) in the response
            url = f"{settings.PLEX_URL}/library/sections/{lib_key}/all?includeGuids=1"
            r = plex_session.get(url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.content)

            for video in root.findall(".//Video"):
                rating_key = video.get("ratingKey")
                # Check GUID for TMDb match. Must be an exact match -- "tmdb://58" is a
                # literal substring of "tmdb://5825", so a naive `in` check here would
                # match the wrong movie whenever one TMDb ID is a numeric prefix of another.
                for guid in video.findall("Guid"):
                    guid_id = guid.get("id", "")
                    if guid_id == f"tmdb://{tmdb_id}":
                        logger.info("[WEBHOOK] Found movie rating_key=%s [%s] in library=%s for TMDb ID %s", rating_key, video.get("title", "?"), lib_key, tmdb_id)
                        return (rating_key, lib_key)

        logger.warning(f"[WEBHOOK] Could not find Plex movie with TMDb ID {tmdb_id}")
        return None

    except Exception as e:
        logger.error(f"[WEBHOOK] Error searching for movie with TMDb ID {tmdb_id}: {e}")
        return None


def find_plex_show_by_tvdb_id(tvdb_id: int, library_id: Optional[str] = None, tmdb_id: Optional[int] = None) -> Optional[tuple]:
    """
    Find a Plex TV show's rating_key by its TVDb ID, or by the show's TMDb ID
    (given, or looked up from the TVDB id). Plex stops using TheTVDB on
    December 3, 2026, so shows it matches after that may have no tvdb:// id.

    Args:
        tvdb_id: The TVDb ID to search for
        library_id: Optional library ID to search in (defaults to all TV libraries)

    Returns:
        Tuple of (rating_key, library_id) if found, None otherwise
    """
    if not tmdb_id:
        try:
            from ..tmdb_client import find_tmdb_tv_id_by_tvdb
            tmdb_id = find_tmdb_tv_id_by_tvdb(tvdb_id)
        except Exception:
            tmdb_id = None
    wanted = {f"tvdb://{tvdb_id}"}
    if tmdb_id:
        wanted.add(f"tmdb://{tmdb_id}")
    try:
        # Get Plex library to search
        if library_id:
            libraries = [{"key": library_id}]
        else:
            # Get all TV show libraries from settings
            lib_url = f"{settings.PLEX_URL}/library/sections"
            r = plex_session.get(lib_url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            libraries = [
                {"key": sec.get("key")}
                for sec in root.findall(".//Directory[@type='show']")
            ]

        # Search each library for the TVDb ID
        for lib in libraries:
            lib_key = lib["key"]
            # includeGuids=1 is required to get external IDs (TVDb, IMDB, etc.) in the response
            url = f"{settings.PLEX_URL}/library/sections/{lib_key}/all?includeGuids=1"
            r = plex_session.get(url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.content)

            for video in root.findall(".//Directory[@type='show']"):
                rating_key = video.get("ratingKey")
                # Check GUID for TVDb match. Must be an exact match -- see the identical
                # fix/comment in find_plex_movie_by_tmdb_id() above.
                for guid in video.findall("Guid"):
                    guid_id = guid.get("id", "")
                    if guid_id in wanted:
                        logger.info("[WEBHOOK] Found TV show rating_key=%s [%s] in library=%s for TVDb ID %s (matched %s)", rating_key, video.get("title", "?"), lib_key, tvdb_id, guid_id)
                        return (rating_key, lib_key)

        logger.warning(f"[WEBHOOK] Could not find Plex TV show with TVDb ID {tvdb_id}")
        return None

    except Exception as e:
        logger.error(f"[WEBHOOK] Error searching for TV show with TVDb ID {tvdb_id}: {e}")
        return None


def find_plex_item_with_retry(
    find_func: Callable,
    external_id: int,
    item_type: str,
    library_id: Optional[str] = None,
    initial_delay: int = 30,
    max_retries: int = 5,
    retry_delay: int = 15,
    delays: Optional[List[int]] = None,
) -> Optional[tuple]:
    """
    Find a Plex item with retry logic to handle cases where Plex hasn't
    imported the file yet when the webhook fires.

    Args:
        find_func: The function to call (find_plex_movie_by_tmdb_id or find_plex_show_by_tvdb_id)
        external_id: The external ID (TMDb or TVDb)
        item_type: Type for logging ("movie" or "TV show")
        library_id: Optional library ID to search in
        initial_delay: Seconds to wait before first lookup attempt (default 30)
        max_retries: Maximum number of retry attempts (default 5)
        retry_delay: Seconds between retries (default 15)
        delays: Seconds before each retry, in order (v2.1.23); replaces
            max_retries/retry_delay when given, for a longer, growing wait

    Returns:
        Tuple of (rating_key, library_id) if found, None if not found after all retries
    """
    # Initial delay to give the media server (Plex, or Jellyfin/Emby per
    # Phase 8b -- item_type carries "(server=...)" for those) time to import
    # the file
    logger.info(f"[WEBHOOK] Waiting {initial_delay}s for the media server to import {item_type} (ID: {external_id})")
    time.sleep(initial_delay)

    waits = list(delays) if delays else [retry_delay] * max_retries
    max_retries = len(waits)
    for attempt in range(max_retries + 1):
        result = find_func(external_id, library_id)
        if result:
            if attempt > 0:
                logger.info(f"[WEBHOOK] Found {item_type} on retry {attempt} (ID: {external_id})")
            return result

        if attempt < max_retries:
            logger.info(f"[WEBHOOK] {item_type} not found (ID: {external_id}), retry {attempt + 1}/{max_retries} in {waits[attempt]}s")
            time.sleep(waits[attempt])

    logger.warning(f"[WEBHOOK] {item_type} not found after {max_retries} retries (ID: {external_id})")
    return None


def find_media_server_item_by_external_id(
    server_id: str,
    tmdb_id: Optional[int],
    tvdb_id: Optional[int],
    media_type: str,  # "movie" | "tv"
    library_id: str,
    imdb_id: Optional[str] = None,
    title: Optional[str] = None,
    year: Optional[int] = None,
) -> Optional[tuple]:
    """Non-Plex counterpart to find_plex_movie_by_tmdb_id()/
    find_plex_show_by_tvdb_id() above, for Phase 8b (webhook automation
    without Plex). Resolves an item on a SPECIFIC Jellyfin/Emby server via
    the already-built, already-verified MediaServerClient.
    find_item_by_external_id() (Quirk #58/#98), instead of Plex's own raw-XML
    GUID search -- there's no reason to reimplement matching logic here.

    `library_id` is REQUIRED (not optional, unlike the two Plex resolvers'
    whole-server search) -- MediaServerClient has no "search every library on
    this server" equivalent, and Quirk #98 already established that an
    unscoped lookup can resolve to the WRONG same-tmdb_id item when more than
    one library on the server happens to have a title with that id (a
    duplicate/4K library, or an untracked library sharing the server). The
    webhook URL for a non-Plex server must always specify a library.

    Returns (item_id, library_id) -- the same shape find_plex_movie_by_tmdb_id()/
    find_plex_show_by_tvdb_id() return, so it composes with the existing
    find_plex_item_with_retry() loop unmodified via a thin local closure
    (see process_media_server_webhook_with_retry() below) rather than this
    function needing find_plex_item_with_retry()'s exact (external_id,
    library_id) 2-arg calling shape itself."""
    if not library_id:
        logger.warning("[WEBHOOK] Non-Plex webhook lookup requires a library_id (server=%s, media_type=%s) -- refusing to search unscoped", server_id, media_type)
        return None
    try:
        client = get_client(server_id)
        if not client:
            logger.warning("[WEBHOOK] No enabled MediaServerClient for server_id=%s -- is it still configured in Settings -> Media Servers?", server_id)
            return None
        # v2.1.23: Jellyfin/Emby also match by IMDb id, then by name and year
        # (a new show its server knows by no TVDB id: Jellyfin 10.9+ has no
        # TheTVDB without its plugin).
        import inspect
        try:
            takes_hints = "title" in inspect.signature(client.find_item_by_external_id).parameters
        except (TypeError, ValueError):
            takes_hints = False
        if takes_hints:
            item_id = client.find_item_by_external_id(tmdb_id, tvdb_id, media_type, library_id,
                                                      imdb_id=imdb_id, title=title, year=year)
        else:
            item_id = client.find_item_by_external_id(tmdb_id, tvdb_id, media_type, library_id)
        if item_id:
            logger.info("[WEBHOOK] Found %s item_id=%s on server=%s library=%s (tmdb=%s tvdb=%s)", media_type, item_id, server_id, library_id, tmdb_id, tvdb_id)
            return (item_id, library_id)
        logger.info("[WEBHOOK] Not on server=%s library=%s yet (tmdb=%s tvdb=%s imdb=%s)",
                    server_id, library_id, tmdb_id, tvdb_id, imdb_id)
        return None
    except Exception as e:
        logger.error("[WEBHOOK] Error searching for %s on server=%s: %s", media_type, server_id, e)
        return None


def _nonplex_group_members(media_type: str) -> List[tuple]:
    """Every (server_id, library_id) Jellyfin/Emby member of the user's Library
    Groups for this media type, in group order, de-duplicated."""
    out: List[tuple] = []
    try:
        groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    except Exception as e:
        logger.warning("[WEBHOOK] Couldn't read library groups: %s", e)
        return out
    if not isinstance(groups, list):
        logger.warning("[WEBHOOK] libraryGroups setting has unexpected type %s -- ignoring", type(groups).__name__)
        return out
    for g in groups:
        if (g.get("mediaType") or "movie") != media_type:
            continue
        for m in g.get("members") or []:
            pair = (m.get("serverId"), m.get("libraryId"))
            if pair[0] and pair[1] and pair[0] != "plex-1" and pair not in out:
                out.append(pair)
    return out


def _nonplex_server_libraries(media_type: str) -> List[tuple]:
    """Fallback when no Library Group holds a Jellyfin/Emby library: ask every
    enabled Jellyfin/Emby server for its libraries of this media type. Lets a
    webhook find its item without any groups configured at all."""
    out: List[tuple] = []
    try:
        from ..media_server import get_enabled_clients, PlexClient
        clients = [c for c in get_enabled_clients() if not isinstance(c, PlexClient)]
    except Exception as e:
        logger.warning("[WEBHOOK] Couldn't load configured media servers: %s", e)
        return out
    for client in clients:
        try:
            for lib in client.list_libraries():
                if lib.media_type == media_type and (client.server_id, lib.id) not in out:
                    out.append((client.server_id, lib.id))
        except Exception as e:
            logger.warning("[WEBHOOK] Couldn't list libraries on %s: %s", client.server_id, e)
    return out


def _resolve_webhook_target(server_id: Optional[str], library_id: Optional[str], media_type: str, group_id: Optional[str] = None) -> tuple:
    """Decide where a Radarr/Sonarr webhook's item should be looked up when the
    URL doesn't name a non-Plex server explicitly.

    Returns (kind, server_id, library_id, candidates):
      - ("plex", "plex-1", library_id, None) -- the original Plex path.
      - ("media_server", sid, lid, None) -- one specific Jellyfin/Emby library.
      - ("media_server", None, None, [(sid, lid), ...]) -- search these in order.
      - ("none", None, None, None) -- nothing configured that could hold it.

    Webhook URLs created before Plex was removed (or that never named a
    server) still work: a library_id belonging to a Jellyfin/Emby group
    member is mapped to that member's server, and with no Plex configured at
    all, every Jellyfin/Emby library in the user's Library Groups is
    searched instead of an empty Plex URL.
    """
    if group_id:
        # The Webhook URL Generator's normal mode: the URL names a Library
        # Group. Plex member present (and Plex configured) -> the Plex path,
        # which syncs to the group's other members, with the group's
        # Jellyfin/Emby libraries as the fallback for a title Plex doesn't
        # have (returned as `candidates`). Otherwise search the group's
        # Jellyfin/Emby libraries directly; the render then reaches every
        # member of the group. An unknown group_id (deleted since the URL
        # was made) falls through to the default behavior below.
        try:
            groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
        except Exception:
            groups = []
        # Accept either the group's id or its name (case-insensitive, within
        # this media type) -- the Webhook URL Generator uses the readable
        # name whenever it's unique, so URLs look like ?group=4k-Movies.
        group = next((g for g in groups if g.get("id") == group_id), None)
        if group is None:
            wanted = str(group_id).strip().lower()
            named = [g for g in groups
                     if (g.get("mediaType") or "movie") == media_type and str(g.get("name") or "").strip().lower() == wanted]
            if len(named) == 1:
                group = named[0]
            elif len(named) > 1:
                logger.warning("[WEBHOOK] More than one %s library group is named '%s' -- use the group id instead", media_type, group_id)
        if group:
            members = [(m.get("serverId"), m.get("libraryId")) for m in group.get("members") or [] if m.get("serverId") and m.get("libraryId")]
            plex_member = next((lid for sid, lid in members if sid == "plex-1"), None)
            others = [(sid, lid) for sid, lid in members if sid != "plex-1"]
            if plex_member and settings.PLEX_URL and settings.PLEX_TOKEN:
                return ("plex", "plex-1", plex_member, others or None)
            if others:
                return ("media_server", None, None, others)
            return ("none", None, None, None)
        logger.warning("[WEBHOOK] Library group %s from the webhook URL no longer exists -- using default lookup", group_id)
    if server_id and server_id != "plex-1":
        return ("media_server", server_id, library_id, None)
    members = _nonplex_group_members(media_type)
    if library_id:
        owner = next((sid for sid, lid in members if str(lid) == str(library_id)), None)
        if owner:
            return ("media_server", owner, library_id, None)
    if settings.PLEX_URL and settings.PLEX_TOKEN:
        # A webhook with no library (the older kind) searches Plex first, then
        # the Jellyfin/Emby libraries in the library groups, so a title in a
        # Jellyfin-only library still gets its poster (v1.9.144).
        return ("plex", "plex-1", library_id, (members or None) if not library_id else None)
    if members:
        return ("media_server", None, None, members)
    server_libs = _nonplex_server_libraries(media_type)
    if server_libs:
        logger.info("[WEBHOOK] No %s library group found -- searching all %d %s librar%s on your Jellyfin/Emby server(s)",
                    media_type, len(server_libs), media_type, "y" if len(server_libs) == 1 else "ies")
        return ("media_server", None, None, server_libs)
    try:
        _ui = db.get_ui_settings() or {}
        _groups = _ui.get("libraryGroups") or []
        _servers = _ui.get("mediaServers") or []
    except Exception:
        _groups, _servers = [], []
    logger.warning(
        "[WEBHOOK] Nowhere to look this %s up: Plex isn't configured, %d library group(s) exist but none "
        "has a %s Jellyfin/Emby library, and no enabled Jellyfin/Emby server returned a %s library "
        "(media servers configured: %s)",
        media_type, len(_groups) if isinstance(_groups, list) else 0, media_type, media_type,
        ", ".join(f"{s.get('id')}({'on' if s.get('enabled', True) else 'off'})" for s in _servers if isinstance(s, dict)) or "none",
    )
    return ("none", None, None, None)


def _find_on_candidates(candidates: List[tuple], tmdb_id, tvdb_id, media_type: str, **hints) -> Optional[tuple]:
    """Search several (server_id, library_id) pairs in order; returns
    (item_id, library_id, server_id) for the first match. `hints`: imdb_id,
    title, year (v2.1.23)."""
    for sid, lid in candidates:
        found = find_media_server_item_by_external_id(sid, tmdb_id, tvdb_id, media_type, lid, **hints)
        if found:
            return (found[0], found[1], sid)
    return None
