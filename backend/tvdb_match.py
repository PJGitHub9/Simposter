"""v2.1.13: shows a media server knows only by TVDB id get their TMDb id from
TMDb when a library scan or webhook stores them.

Jellyfin often has only a TVDB id for a new show, and Plex is dropping TheTVDB
(Dec 3, 2026). Title cards, MediUX (import, follow, MediUX first) and copying
a sent poster to another server's copy all look a show up by its TMDb id, so
a show stored without one was skipped by all of them. Filling the id in when
the show is stored fixes them all at once; the cache keeps a stored id
(COALESCE) when a later scan again reports none."""
from typing import Any, Dict, Iterable

from .config import settings, logger


def fill_tmdb_from_tvdb(rows: Iterable[Dict[str, Any]], log_label: str = "[SCAN]") -> int:
    """For each show dict with a ``tvdb_id`` and no ``tmdb_id``, ask TMDb which
    show that TVDB id is and set ``tmdb_id`` in place. Returns how many it
    filled. Does nothing without a TMDb API key; a failed or empty lookup
    leaves the row as it was."""
    if not settings.TMDB_API_KEY:
        return 0
    from . import tmdb_client
    filled = 0
    for row in rows:
        if not row or row.get("tmdb_id") or not row.get("tvdb_id"):
            continue
        try:
            found = tmdb_client.find_tmdb_tv_id_by_tvdb(row["tvdb_id"])
        except Exception as e:  # find_tmdb_tv_id_by_tvdb already catches; belt and braces
            logger.debug("%s TVDB %s -> TMDb lookup failed: %s", log_label, row.get("tvdb_id"), e)
            found = None
        if found:
            row["tmdb_id"] = int(found)
            filled += 1
            logger.info("%s %s has no TMDb id on the media server; TMDb matches TVDB %s to TMDb %s",
                        log_label, row.get("title") or row.get("rating_key") or "A show", row["tvdb_id"], found)
    return filled
