# backend/seerr_data.py
"""Snapshot of Seerr's requests: who requested which movie or show.

One fetch of every request replaces the whole snapshot in `seerr_requests`.
It's used for an hour; a stale snapshot is still used while a background sync
runs, and Overlay Refresh forces a sync before it checks posters. Declined
requests are left out. Titles are matched by TMDb ID (Seerr's own key), then
by TVDB ID for shows.
"""

from __future__ import annotations

import json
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
APPROVED_STATES = (2, 4, 5)
# Seerr MediaStatus -> the "Seerr status" rule value and its {seerr_status} text.
# 1 is unknown; 6 (blocklisted) isn't something a poster shows.
MEDIA_STATUS = {2: "pending", 3: "processing", 4: "partially_available", 5: "available", 7: "deleted"}
STATUS_LABELS = {"pending": "Pending", "processing": "Processing", "partially_available": "Partially available",
                 "available": "Available", "deleted": "Deleted"}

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
        status = _to_int(r.get("status"))
        is_4k = 1 if r.get("is4k") else 0
        media_status = _to_int(media.get("status4k" if is_4k else "status"))
        approved_by = _requester_name(r.get("modifiedBy")) if status in APPROVED_STATES else ""
        avatar = str((r.get("requestedBy") or {}).get("avatar") or "").strip()
        # Shows: the seasons this request asked for (a declined season is left
        # out), and every season's own status on the title.
        seasons: List[int] = []
        season_status: Dict[str, int] = {}
        if media_type == "show":
            for s in r.get("seasons") or []:
                n = _to_int((s or {}).get("seasonNumber"))
                if n is not None and _to_int(s.get("status")) != DECLINED and n not in seasons:
                    seasons.append(n)
            for s in media.get("seasons") or []:
                n = _to_int((s or {}).get("seasonNumber"))
                st = _to_int(s.get("status4k" if is_4k else "status"))
                if n is not None and st is not None:
                    season_status[str(n)] = st
        rows.append((media_type, tmdb, tvdb, name, str(r.get("createdAt") or ""),
                     status, is_4k, media_status, approved_by, avatar,
                     ",".join(str(n) for n in sorted(seasons)), json.dumps(season_status) if season_status else ""))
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
            conn.executemany("INSERT INTO seerr_requests (media_type, tmdb_id, tvdb_id, requested_by, requested_at, "
                             "request_status, is_4k, media_status, approved_by, avatar, seasons, season_status) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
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


_COLUMNS = ("requested_by, requested_at, request_status, is_4k, media_status, approved_by, avatar, "
            "seasons, season_status")


def _seasons_of(row: tuple) -> List[int]:
    return [n for n in (_to_int(x) for x in str(row[7] or "").split(",")) if n is not None]


def _season_status_of(row: tuple) -> Dict[int, int]:
    try:
        raw = json.loads(row[8]) if row[8] else {}
    except (TypeError, ValueError):
        return {}
    return {int(k): int(v) for k, v in raw.items() if _to_int(k) is not None and _to_int(v) is not None}


def format_seasons(numbers: List[int]) -> str:
    """[1, 2, 3, 5] -> "S1-S3, S5"; [0] -> "Specials"."""
    nums = sorted(set(numbers))
    parts: List[str] = []
    if 0 in nums:
        parts.append("Specials")
        nums.remove(0)
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(f"S{nums[i]}" if i == j else f"S{nums[i]}\u2013S{nums[j]}")
        i = j + 1
    return ", ".join(parts)


def lookup(tmdb_id: Any, tvdb_id: Any, media_type: str, season: Any = None) -> Optional[Dict[str, Any]]:
    """What Seerr knows about the item, or None:
      first / all     the earliest requester, every requester (earliest first)
      date            the first request's date (YYYY-MM-DD)
      count           how many people requested it
      approved_by     who approved the first approved request ("" if none yet)
      status          Seerr's status of the title (a MEDIA_STATUS value, or None)
      is_4k           any request was for 4K
      avatar          the first requester's avatar link (may be relative to Seerr)
      seasons         shows: every season anyone requested (sorted numbers)
      season_requested  season posters: this season was requested (bool)
    With `season` (a season poster), only the requests that asked for that
    season count, and the status is that season's own; a season nobody
    requested gives None, like an unrequested title."""
    kind = "show" if str(media_type).lower() in ("show", "tv", "tv-show", "season") else "movie"
    tmdb, tvdb = _to_int(tmdb_id), _to_int(tvdb_id)
    rows: List[tuple] = []
    with db.get_db() as conn:
        if tmdb is not None:
            rows = conn.execute(f"SELECT {_COLUMNS} FROM seerr_requests "
                                "WHERE media_type = ? AND tmdb_id = ?", (kind, tmdb)).fetchall()
        if not rows and kind == "show" and tvdb is not None:
            rows = conn.execute(f"SELECT {_COLUMNS} FROM seerr_requests "
                                "WHERE media_type = 'show' AND tvdb_id = ?", (tvdb,)).fetchall()
    if not rows:
        return None
    all_seasons = sorted({n for r in rows for n in _seasons_of(r)})
    season_n = _to_int(season) if kind == "show" else None
    if season_n is not None:
        rows = [r for r in rows if season_n in _seasons_of(r)]
        if not rows:
            return None
    far = datetime.max.replace(tzinfo=timezone.utc)
    rows = sorted(rows, key=lambda r: _parse(r[1]) or far)
    names: List[str] = []
    for r in rows:
        if r[0] and r[0] not in names:
            names.append(r[0])
    first_at = _parse(rows[0][1])
    # The title's status: the regular (non-4K) request's media status wins; a
    # title only requested in 4K uses that one. Pending requests count as pending.
    status = None
    for want_4k in (0, 1):
        for r in rows:
            st = _season_status_of(r).get(season_n) if season_n is not None else _to_int(r[4])
            if (r[3] or 0) == want_4k and st in MEDIA_STATUS:
                status = MEDIA_STATUS[st]
                break
        if status:
            break
    if status is None and any(_to_int(r[2]) == 1 for r in rows):
        status = "pending"
    return {
        "first": names[0], "all": names, "count": len(names),
        "date": first_at.date().isoformat() if first_at else None,
        "approved_by": next((r[5] for r in rows if r[5]), ""),
        "status": status,
        "is_4k": any(r[3] for r in rows),
        "avatar": next((r[6] for r in rows if r[0] == names[0] and r[6]), ""),
        "seasons": all_seasons,
        "season_requested": season_n is not None,
    }


def avatar_for(name: str) -> str:
    """A requester's avatar link, by display name ("" if unknown)."""
    with db.get_db() as conn:
        row = conn.execute("SELECT avatar FROM seerr_requests WHERE requested_by = ? AND avatar != '' "
                           "ORDER BY requested_at DESC LIMIT 1", (str(name or ""),)).fetchone()
    return row[0] if row else ""


def requester_names() -> List[str]:
    """Everyone with a request, for the "Requested by" rule's suggestions."""
    with db.get_db() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT requested_by FROM seerr_requests "
                                           "WHERE requested_by != '' ORDER BY requested_by COLLATE NOCASE").fetchall()]
