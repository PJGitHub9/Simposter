"""v2.3.0-beta.22: a poster sent by hand to Plex, for a server that got the
title later.

The editor can only send to the copies Simposter knows. A new title is often on
Plex first: the webhook's own poster then reaches the other server, the person
makes a better one and sends it (to Plex, the only copy listed), and the other
server kept the automatic one. The server's first scan of the title, or the
webhook's follow-up, now gives it the poster sent by hand."""
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from . import database as db
from .config import logger

# Without an older Simposter poster on the copy, only a recent send counts: a
# library linked much later isn't given last year's poster.
RECENT_SECONDS = 24 * 3600


def _kind(media_type: str) -> str:
    return "tv-show" if media_type in ("tv", "tv-show", "show") else "movie"


def made_with(media_type: str, tmdb_id, season_index: Optional[int], template_id, preset_id) -> Tuple[Any, Any]:
    """The design the saved poster was really drawn with: a design without the
    art it needs falls back to another one, and History should say so."""
    from .config import load_render_cache_info_by_tmdb
    info = load_render_cache_info_by_tmdb(_kind(media_type), tmdb_id, season_index) or {}
    if info.get("template_id") and info.get("preset_id"):
        return info["template_id"], info["preset_id"]
    return template_id, preset_id


def newer_than(media_type: str, tmdb_id, since: float) -> Optional[Tuple[bytes, Dict[str, Any]]]:
    """(picture, design) of the title's poster when it was sent by hand after `since`."""
    from .config import _render_cache_path_by_tmdb, load_render_cache_info_by_tmdb
    if not tmdb_id:
        return None
    try:
        info = load_render_cache_info_by_tmdb(_kind(media_type), tmdb_id) or {}
        path = _render_cache_path_by_tmdb(_kind(media_type), tmdb_id)
        if info.get("source") == "manual" and path.exists() and path.stat().st_mtime > since:
            return path.read_bytes(), info
    except Exception as e:
        logger.debug("[HAND_SENT] Couldn't read the saved poster of tmdb %s: %s", tmdb_id, e)
    return None


def _last_sent(server_id: str, rating_key: str) -> Optional[float]:
    keys = [str(rating_key)]
    if "@silo-" in keys[0]:
        keys += db.get_silo_sibling_keys(server_id, keys[0])
    times = [r["created_at"] for r in (db.get_last_poster_send(server_id, k) for k in keys) if r and r.get("created_at")]
    if not times:
        return None
    return datetime.fromisoformat(max(str(t) for t in times)).replace(tzinfo=timezone.utc).timestamp()


def deliver(server_id: str, library_id: str, media_type: str, item: Dict[str, Any]) -> bool:
    """Send a newly found copy the poster sent to Plex by hand, when that is
    newer than what the copy has. True when it was sent."""
    from .api.media_server_send import _cache_poster_after_upload, _upload_poster_and_verify
    from .media_server import get_client, get_server_label
    from .overlay_refresh import render_for_server, track_synced_copy
    rating_key, tmdb_id = item.get("rating_key"), item.get("tmdb_id")
    # Back under a new id: the old copy's poster is handled by the scan itself.
    if not rating_key or not tmdb_id or item.get("reimported"):
        return False
    last = _last_sent(server_id, rating_key)
    found = newer_than(media_type, tmdb_id, last if last is not None else time.time() - RECENT_SECONDS)
    client = get_client(server_id) if found else None
    if not found or client is None:
        return False
    data, info = found
    try:
        alt = render_for_server("plex-1", None, None, server_id, tmdb_id=tmdb_id, media_type=media_type)
        payload, ct = alt if alt else (data, "image/png" if data[1:4] == b"PNG" else "image/jpeg")
        _upload_poster_and_verify(client, server_id, rating_key, payload, ct)
        _cache_poster_after_upload(rating_key, payload, ct, is_tv=(media_type == "tv"))
        track_synced_copy("plex-1", None, None, server_id, rating_key, tmdb_id=tmdb_id, media_type=media_type,
                          library_id=str(library_id))
        db.record_poster_history(
            rating_key=rating_key, library_id=str(library_id), title=item.get("title") or rating_key,
            year=item.get("year"), template_id=info.get("template_id"), preset_id=info.get("preset_id"),
            action="sent_to_media_server", source="manual", poster_data=payload, server_id=server_id)
    except Exception as e:
        logger.warning("[HAND_SENT] Couldn't send %s's poster to %s: %s", item.get("title"), get_server_label(server_id), e)
        return False
    logger.info("[HAND_SENT] %s is on %s now; sent it the poster you sent to Plex by hand",
                item.get("title"), get_server_label(server_id))
    return True
