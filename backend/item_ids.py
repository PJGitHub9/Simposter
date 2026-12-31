"""A movie's TMDb id when the library cache has none (v2.1.15).

The library cache keeps the TMDb id the last scan saw. A movie added to
Jellyfin/Emby is often scanned before the server has identified it, so the
cache holds no id until the next scan, and Batch Edit and the preview failed
("No TMDb ID found.") even though the server now knows the id. When the cache
has none, the item's own server is asked again, and the id is saved to the
cache. A movie the server knows only by IMDb id is matched on TMDb when a
TMDb key is set.
"""
from __future__ import annotations

import threading
import time
from typing import Dict, Optional, Tuple

from . import database as db
from .config import logger

# Items the server had no TMDb id for are not asked again for a while, so a
# preview opened many times doesn't call the server every time.
_MISS_TTL = 600
_misses: Dict[str, float] = {}
# What the server had instead, for the log line (rating_key -> imdb id or "").
_miss_imdb: Dict[str, str] = {}
_lock = threading.Lock()


def _recent_miss(rating_key: str) -> bool:
    with _lock:
        at = _misses.get(rating_key)
        if at is None:
            return False
        if time.time() - at >= _MISS_TTL:
            _misses.pop(rating_key, None)
            return False
        return True


def _note_miss(rating_key: str, imdb_id: Optional[str]) -> None:
    with _lock:
        now = time.time()
        for k in [k for k, v in _misses.items() if now - v >= _MISS_TTL]:
            _misses.pop(k, None)
            _miss_imdb.pop(k, None)
        _misses[rating_key] = now
        _miss_imdb[rating_key] = imdb_id or ""


def forget_misses() -> None:
    with _lock:
        _misses.clear()
        _miss_imdb.clear()


def why_no_tmdb_id(rating_key: str) -> str:
    """Plain words for the log on why a movie has no TMDb id, e.g. "no TMDb id in
    Jellyfin, only IMDb id tt123, and no TMDb key is set to look it
    up". Call after resolve_movie_tmdb_id() returned None."""
    from . import tmdb_client
    server_id = db.get_server_id_for_rating_key(rating_key) or "plex-1"
    try:
        from .media_server.registry import get_server_label
        server = get_server_label(server_id) or server_id
    except Exception:
        server = server_id
    with _lock:
        imdb = _miss_imdb.get(rating_key, "")
    if imdb:
        if tmdb_client.has_key():
            return f"no TMDb id in {server}, only IMDb id {imdb}, and TMDb has no movie for that IMDb id"
        return f"no TMDb id in {server}, only IMDb id {imdb}, and no TMDb key is set to look it up"
    return f"no TMDb id in {server}" + ("" if tmdb_client.has_key() else ", and no TMDb key is set")


def _from_media_server(server_id: str, rating_key: str, log_prefix: str) -> Tuple[Optional[str], Optional[str]]:
    """(tmdb id, imdb id) the item's own server has now."""
    from . import media_server
    client = media_server.get_client(server_id)
    if client is None:
        return None, None
    try:
        meta = client.get_item_metadata(rating_key)
    except Exception as e:
        logger.debug("%s Couldn't read the ids of %s from %s: %s", log_prefix, rating_key, server_id, e)
        return None, None
    tmdb = getattr(meta, "tmdb_id", None)
    imdb = getattr(meta, "imdb_id", None)
    return (str(tmdb).strip() if tmdb not in (None, "") else None), (str(imdb).strip() if imdb else None)


def movie_ids_for_imdb(imdb_id: str) -> list:
    """TMDb movie ids for an IMDb id (shows left out). Needs a TMDb key."""
    from . import tmdb_client
    data = tmdb_client._cached_tmdb_get(f"/find/{imdb_id}", {"external_source": "imdb_id"})
    return [int(r["id"]) for r in (data.get("movie_results") or []) if r.get("id")]


def fill_movie_tmdb_from_imdb(rows, log_label: str = "[SCAN]") -> int:
    """Scan rows ({"tmdb_id", "imdb_id", "title"}) of movies the server knows
    only by IMDb id get their TMDb id from TMDb (v2.1.15). Needs a TMDb key;
    without one they're left as they are, and said once. Returns how many
    were filled."""
    from . import tmdb_client
    todo = [r for r in rows if not r.get("tmdb_id") and r.get("imdb_id")]
    if not todo:
        return 0
    # v2.1.16: a title someone requested in Seerr gets Seerr's TMDb id, key or not.
    from_seerr = 0
    for r in todo:
        found = _from_seerr(str(r.get("rating_key") or ""), r.get("imdb_id"), log_label)
        if found:
            r["tmdb_id"] = found
            from_seerr += 1
    if from_seerr:
        logger.info("%s Got the TMDb id of %d movie(s) with only an IMDb id from Seerr", log_label, from_seerr)
    todo = [r for r in todo if not r.get("tmdb_id")]
    if not todo:
        return from_seerr
    if not tmdb_client.has_key():
        logger.info("%s %d movie(s) have only an IMDb id and no TMDb id on the server, and no TMDb key is set "
                    "to look them up; they use the server's own poster", log_label, len(todo))
        return from_seerr
    filled = 0
    for r in todo:
        try:
            ids = movie_ids_for_imdb(str(r["imdb_id"]))
        except Exception as e:
            logger.debug("%s TMDb match for IMDb id %s failed: %s", log_label, r.get("imdb_id"), e)
            continue
        if ids:
            r["tmdb_id"] = str(ids[0])
            filled += 1
    if filled:
        logger.info("%s Matched %d movie(s) with only an IMDb id to their TMDb id", log_label, filled)
    return from_seerr + filled


def _from_seerr(rating_key: str, imdb_id: Optional[str], log_prefix: str) -> Optional[str]:
    try:
        from . import seerr_client, seerr_data
        if not seerr_client.is_configured():
            return None
        seerr_data.ensure_fresh()
        found = seerr_data.tmdb_for("movie", imdb_id=imdb_id, item_id=rating_key)
    except Exception as e:
        logger.debug("%s Seerr lookup of the TMDb id of %s failed: %s", log_prefix, rating_key, e)
        return None
    return str(found) if found else None


def resolve_movie_tmdb_id(rating_key: str, log_prefix: str = "") -> Optional[str]:
    """The movie's TMDb id: the library cache's, else Plex's live answer (a
    Plex item), else what the item's Jellyfin/Emby server says now, else a
    TMDb match for its IMDb id (needs a TMDb key). A found id is saved to the
    cache. None when nothing knows one."""
    cached, _ = db.get_ids_for_rating_key(rating_key)
    if cached:
        return str(cached)
    server_id = db.get_server_id_for_rating_key(rating_key)
    if server_id == "plex-1":
        from .config import get_movie_tmdb_id
        try:
            found = get_movie_tmdb_id(rating_key)
        except Exception as e:
            logger.debug("%s Plex lookup of the TMDb id of %s failed: %s", log_prefix, rating_key, e)
            found = None
        return str(found) if found else None
    if _recent_miss(rating_key):
        return None
    tmdb_id, imdb_id = _from_media_server(server_id, rating_key, log_prefix)
    how = "the media server has it now"
    if not tmdb_id:
        # v2.1.16: Seerr keys every request by TMDb id, so a requested title's
        # id is known there even with no TMDb key (matched by the item's id on
        # its server, which Jellyseerr/Overseerr keep, or its IMDb id).
        found = _from_seerr(rating_key, imdb_id, log_prefix)
        if found:
            tmdb_id = found
            how = "Seerr has it"
    if not tmdb_id and imdb_id:
        from . import tmdb_client
        if tmdb_client.has_key():
            try:
                matches = movie_ids_for_imdb(imdb_id)
            except Exception as e:
                logger.debug("%s TMDb match for IMDb id %s failed: %s", log_prefix, imdb_id, e)
                matches = []
            if matches:
                tmdb_id = str(matches[0])
                how = f"matched on TMDb from its IMDb id {imdb_id}"
    if not tmdb_id:
        _note_miss(rating_key, imdb_id)
        return None
    try:
        db.update_movie_tmdb(rating_key, int(tmdb_id))
    except (TypeError, ValueError):
        pass
    except Exception as e:
        logger.debug("%s Couldn't save the TMDb id of %s: %s", log_prefix, rating_key, e)
    logger.info("%s Found TMDb id %s for %s, which the library cache didn't have (%s)",
                log_prefix, tmdb_id, rating_key, how)
    return tmdb_id


def find_ids(rating_key: str, is_tv: bool) -> Dict[str, Optional[int]]:
    """A title's TMDb and TVDB id now (v2.3.0-beta.12): the library cache's,
    else what its own server says, saved to the cache. The first library scan
    reads ids title by title, so a title opened before its turn has none yet."""
    tmdb, tvdb = db.get_ids_for_rating_key(rating_key)
    if not tmdb and not is_tv:
        found = resolve_movie_tmdb_id(rating_key, "[TITLE]")
        if found:
            tmdb = int(found)
            db.update_movie_tmdb(rating_key, tmdb)
    elif not tmdb:
        from . import media_server
        client = media_server.get_client(db.get_server_id_for_rating_key(rating_key) or "plex-1")
        try:
            meta = client.get_item_metadata(rating_key) if client else None
        except Exception as e:
            logger.debug("[TITLE] Couldn't read the ids of %s: %s", rating_key, e)
            meta = None
        if getattr(meta, "tmdb_id", None):
            tmdb = int(meta.tmdb_id)
            db.update_tv_tmdb(rating_key, tmdb)
        if getattr(meta, "tvdb_id", None) and not tvdb:
            tvdb = int(meta.tvdb_id)
            db.update_tv_tvdb(rating_key, tvdb)
    return {"tmdb_id": int(tmdb) if tmdb else None, "tvdb_id": int(tvdb) if tvdb else None}
