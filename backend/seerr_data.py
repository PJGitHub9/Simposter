# backend/seerr_data.py
"""Snapshot of Seerr's requests: who requested which movie or show.

One fetch of every request replaces the whole snapshot in `seerr_requests`.
It's used for an hour; a stale snapshot is still used while a background sync
runs, and Overlay Refresh forces a sync before it checks posters. Declined
requests are left out. Titles are matched by TMDb ID (Seerr's own key), then
by TVDB ID for shows.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import database as db

logger = logging.getLogger("simposter")

STALE_SECONDS = 3600
RETRY_AFTER_FAILURE_SECONDS = 300
# Seerr MediaRequestStatus: 1 pending, 2 approved, 3 declined, 4 failed, 5 completed.
DECLINED = 3

_sync_lock = threading.Lock()
_bg_running = threading.Event()


def _to_int(value: Any) -> Optional[int]:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _requester_name(user: Any) -> str:
    if not isinstance(user, dict):
        return ""
    for key in ("displayName", "username", "plexUsername", "jellyfinUsername", "email"):
        value = str(user.get(key) or "").strip()
        if value:
            return value
    return ""


def _rows_from(requests_: List[Dict[str, Any]]) -> List[tuple]:
    rows = []
    for r in requests_:
        if _to_int(r.get("status")) == DECLINED:
            continue
        media = r.get("media") or {}
        kind = str(media.get("mediaType") or r.get("type") or "").lower()
        media_type = "show" if kind in ("tv", "show") else "movie" if kind == "movie" else None
        name = _requester_name(r.get("requestedBy"))
        tmdb, tvdb = _to_int(media.get("tmdbId")), _to_int(media.get("tvdbId"))
        if not media_type or not name or (tmdb is None and tvdb is None):
            continue
        rows.append((media_type, tmdb, tvdb, name, str(r.get("createdAt") or "")))
    return rows


def status() -> Dict[str, Any]:
    with db.get_db() as conn:
        row = conn.execute("SELECT fetched_at, last_error, last_attempt_at FROM seerr_sync WHERE id = 1").fetchone()
        items = conn.execute("SELECT COUNT(*) FROM seerr_requests").fetchone()[0]
    return {"fetched_at": row[0] if row else None, "last_error": row[1] if row else None,
            "last_attempt_at": row[2] if row else None, "items": items}


def clear() -> None:
    with db.get_db() as conn:
        conn.execute("DELETE FROM seerr_requests")
        conn.execute("DELETE FROM seerr_sync")


def sync(force: bool = False) -> bool:
    """Fetch every request and replace the snapshot. Only a complete fetch
    replaces it; on failure the old rows stay and the error is recorded."""
    from . import seerr_client as sc
    if not sc.is_configured():
        return False
    with _sync_lock:
        if not force:
            st = status()
            fetched, attempted = st["fetched_at"], st["last_attempt_at"]
            if fetched and time.time() - fetched < STALE_SECONDS:
                return True
            last_failed = bool(attempted) and (not fetched or fetched < attempted)
            if last_failed and time.time() - attempted < RETRY_AFTER_FAILURE_SECONDS:
                return False
        attempt_at = time.time()
        try:
            rows = _rows_from(sc.fetch_requests())
        except sc.SeerrError as e:
            with db.get_db() as conn:
                conn.execute("INSERT INTO seerr_sync (id, fetched_at, last_error, last_attempt_at) VALUES (1, "
                             "(SELECT fetched_at FROM seerr_sync WHERE id = 1), ?, ?) "
                             "ON CONFLICT(id) DO UPDATE SET last_error = excluded.last_error, "
                             "last_attempt_at = excluded.last_attempt_at", (str(e), attempt_at))
            logger.info("[SEERR] Couldn't update the requests: %s", e)
            return False
        with db.get_db() as conn:
            conn.execute("DELETE FROM seerr_requests")
            conn.executemany("INSERT INTO seerr_requests (media_type, tmdb_id, tvdb_id, requested_by, requested_at) "
                             "VALUES (?, ?, ?, ?, ?)", rows)
            now = time.time()
            conn.execute("INSERT INTO seerr_sync (id, fetched_at, last_error, last_attempt_at) "
                         "VALUES (1, ?, NULL, ?) ON CONFLICT(id) DO UPDATE SET fetched_at = excluded.fetched_at, "
                         "last_error = NULL, last_attempt_at = excluded.last_attempt_at", (now, now))
        logger.info("[SEERR] Updated requests: %d request(s)", len(rows))
        return True


def _background_sync() -> None:
    try:
        sync()
    except Exception as e:
        logger.info("[SEERR] Background update failed: %s", e)
    finally:
        _bg_running.clear()


def ensure_fresh(background: bool = True) -> None:
    """Never fetched: fetch now. Stale: use it and update in the background
    (one at a time). Fresh: nothing."""
    from . import seerr_client as sc
    if not sc.is_configured():
        return
    fetched = status()["fetched_at"]
    if not fetched:
        sync()
        return
    if time.time() - fetched < STALE_SECONDS:
        return
    if not background:
        sync()
        return
    if _bg_running.is_set():
        return
    _bg_running.set()
    threading.Thread(target=_background_sync, name="seerr-sync", daemon=True).start()


def _parse(value: Any) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def lookup(tmdb_id: Any, tvdb_id: Any, media_type: str) -> Optional[Dict[str, Any]]:
    """Who requested the item: {"first": earliest requester, "all": every
    requester (earliest first), "date": the first request's date (YYYY-MM-DD)},
    or None. A season uses its show's ids, so it gets the show's requesters."""
    kind = "show" if str(media_type).lower() in ("show", "tv", "tv-show", "season") else "movie"
    tmdb, tvdb = _to_int(tmdb_id), _to_int(tvdb_id)
    rows: List[tuple] = []
    with db.get_db() as conn:
        if tmdb is not None:
            rows = conn.execute("SELECT requested_by, requested_at FROM seerr_requests "
                                "WHERE media_type = ? AND tmdb_id = ?", (kind, tmdb)).fetchall()
        if not rows and kind == "show" and tvdb is not None:
            rows = conn.execute("SELECT requested_by, requested_at FROM seerr_requests "
                                "WHERE media_type = 'show' AND tvdb_id = ?", (tvdb,)).fetchall()
    if not rows:
        return None
    far = datetime.max.replace(tzinfo=timezone.utc)
    rows = sorted(rows, key=lambda r: _parse(r[1]) or far)
    names: List[str] = []
    for name, _at in rows:
        if name and name not in names:
            names.append(name)
    first_at = _parse(rows[0][1])
    return {"first": names[0], "all": names, "date": first_at.date().isoformat() if first_at else None}


def requester_names() -> List[str]:
    """Everyone with a request, for the "Requested by" rule's suggestions."""
    with db.get_db() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT requested_by FROM seerr_requests "
                                           "WHERE requested_by != '' ORDER BY requested_by COLLATE NOCASE").fetchall()]
