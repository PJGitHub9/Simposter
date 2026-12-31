# backend/maintainerr_data.py
"""Snapshot of Maintainerr's collections and "when does this item leave".

One fetch per media type (movie, show, season, episode) replaces the whole snapshot in
`maintainerr_items`. It's used for an hour; a stale snapshot is still used
while a background sync runs, and Overlay Refresh forces a sync before it
checks posters. An item's removal date is the earliest
addDate + deleteAfterDays of the collections it's in, as in Maintainerr.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any, Dict, List, Optional

from . import database as db

logger = logging.getLogger("simposter")

STALE_SECONDS = 3600
# After a failed fetch, renders and Overlay Refresh runs wait this long before
# trying again (v2.2.0-beta.33: a run no longer forces a sync unless started
# with Force; Overlays > Scheduler > "Refresh now" still does).
RETRY_AFTER_FAILURE_SECONDS = 300
# Episodes (pr-116 edits): a title card is checked against its episode's own
# collections first.
TYPES = ("movie", "show", "season", "episode")

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

_sync_lock = threading.Lock()
_bg_running = threading.Event()


def _parse_add_date(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _to_int(value: Any) -> Optional[int]:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _rows_from(type_id: str, collections: List[Dict[str, Any]]) -> List[tuple]:
    rows = []
    for c in collections:
        if c.get("isActive") is False:
            continue
        days = c.get("deleteAfterDays")
        for m in c.get("media") or []:
            added = _parse_add_date(m.get("addDate"))
            sid = m.get("mediaServerId")
            if added is None or sid in (None, ""):
                continue
            deletion = added + timedelta(milliseconds=float(days) * 86_400_000) if days not in (None, "") else added
            rows.append((type_id, str(sid), _to_int(m.get("tmdbId")), _to_int(m.get("tvdbId")),
                         _to_int(c.get("id")), str(c.get("title") or ""), _to_int(c.get("arrAction")),
                         deletion.astimezone(timezone.utc).isoformat(),
                         str(c.get("mediaServerType") or "").lower() or None))
    return rows


def status() -> Dict[str, Any]:
    with db.get_db() as conn:
        row = conn.execute("SELECT fetched_at, last_error, last_attempt_at FROM maintainerr_sync WHERE id = 1").fetchone()
        items = conn.execute("SELECT COUNT(*) FROM maintainerr_items").fetchone()[0]
    return {"fetched_at": row[0] if row else None, "last_error": row[1] if row else None,
            "last_attempt_at": row[2] if row else None, "items": items}


def clear() -> None:
    with db.get_db() as conn:
        conn.execute("DELETE FROM maintainerr_items")
        conn.execute("DELETE FROM maintainerr_sync")


def sync(force: bool = False) -> bool:
    """Fetch every type and replace the snapshot. Only a complete fetch replaces
    it; on failure the old rows stay and the error is recorded. Without force,
    a fresh snapshot or a failed attempt in the last 5 minutes means no fetch
    (threads waiting on the lock reuse the fetch that just finished)."""
    from . import maintainerr_client as mc
    if not mc.is_configured():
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
            rows: List[tuple] = []
            for type_id in TYPES:
                try:
                    rows.extend(_rows_from(type_id, mc.fetch_overlay_data(type_id)))
                except mc.MaintainerrError as e:
                    # An older Maintainerr may not take episodes, or the request
                    # failed this time: keep the episode rows we have, so title
                    # cards don't lose (and later regain) their leaving badges.
                    if type_id != "episode":
                        raise
                    logger.info("[MAINTAINERR] Couldn't read the episode collections, keeping the last ones: %s", e)
                    with db.get_db() as conn:
                        rows.extend(tuple(r) for r in conn.execute(
                            "SELECT media_type, media_server_id, tmdb_id, tvdb_id, collection_id, collection_name, "
                            "arr_action, deletion_date, media_server_type FROM maintainerr_items "
                            "WHERE media_type = 'episode'").fetchall())
        except mc.MaintainerrError as e:
            with db.get_db() as conn:
                conn.execute("INSERT INTO maintainerr_sync (id, fetched_at, last_error, last_attempt_at) VALUES (1, "
                             "(SELECT fetched_at FROM maintainerr_sync WHERE id = 1), ?, ?) "
                             "ON CONFLICT(id) DO UPDATE SET last_error = excluded.last_error, "
                             "last_attempt_at = excluded.last_attempt_at", (str(e), attempt_at))
            logger.info("[MAINTAINERR] Couldn't update the removal dates: %s", e)
            return False
        with db.get_db() as conn:
            conn.execute("DELETE FROM maintainerr_items")
            conn.executemany("INSERT INTO maintainerr_items (media_type, media_server_id, tmdb_id, tvdb_id, "
                             "collection_id, collection_name, arr_action, deletion_date, media_server_type) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
            now = time.time()
            conn.execute("INSERT INTO maintainerr_sync (id, fetched_at, last_error, last_attempt_at) "
                         "VALUES (1, ?, NULL, ?) ON CONFLICT(id) DO UPDATE SET fetched_at = excluded.fetched_at, "
                         "last_error = NULL, last_attempt_at = excluded.last_attempt_at", (now, now))
        logger.info("[MAINTAINERR] Updated removal dates: %d item(s) in Maintainerr collections", len(rows))
        return True


def _background_sync() -> None:
    try:
        sync()
    except Exception as e:
        logger.info("[MAINTAINERR] Background update failed: %s", e)
    finally:
        _bg_running.clear()


def ensure_fresh(background: bool = True) -> None:
    """Never fetched: fetch now. Stale: use it and update in the background
    (one at a time). Fresh: nothing."""
    from . import maintainerr_client as mc
    if not mc.is_configured():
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
    threading.Thread(target=_background_sync, name="maintainerr-sync", daemon=True).start()


def _server_type_of(rating_key: str) -> str:
    try:
        return str(db.get_server_id_for_rating_key(str(rating_key)) or "plex-1").split("-")[0].lower()
    except Exception:
        return "plex"


def _season_owner(key: str) -> Optional[tuple]:
    """(server type, show's id) of a season id from the last scan, or None.
    Seasons aren't in the title caches, so _server_type_of() takes a
    Jellyfin/Emby season for a Plex one."""
    try:
        with db.get_db() as conn:
            row = conn.execute("SELECT server_id, show_rating_key FROM season_media_info WHERE rating_key = ?",
                               (str(key),)).fetchone()
    except Exception:
        return None
    return (str(row[0] or "plex-1").split("-")[0].lower(), row[1]) if row else None


def _own_id_rows(key: str, kinds: tuple, item_type: str) -> list:
    # Maintainerr's ids belong to the one server it manages; an Emby id can
    # equal an unrelated Plex rating key, so ids are only compared within the
    # same server type (an item not in the scan cache counts as Plex).
    with db.get_db() as conn:
        return conn.execute("SELECT collection_name, deletion_date FROM maintainerr_items WHERE media_type IN (%s) "
                            "AND media_server_id = ? AND (media_server_type IS NULL OR media_server_type = ?)"
                            % ",".join("?" * len(kinds)), (*kinds, str(key), item_type)).fetchall()


def lookup_episode(episode_key: Optional[str], server_type: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """An episode's own removal date and collections (Maintainerr's episode
    collections), or None. Matched by the episode's id on its server only: an
    episode's TMDb/TVDB ids are its show's."""
    if episode_key in (None, ""):
        return None
    typ = (server_type or "plex").split("-")[0].lower()
    with db.get_db() as conn:
        rows = conn.execute("SELECT collection_name, deletion_date FROM maintainerr_items WHERE media_type = 'episode' "
                            "AND media_server_id = ? AND (media_server_type IS NULL OR media_server_type = ?)",
                            (str(episode_key), typ)).fetchall()
    return _match(rows)


def _match(rows) -> Optional[Dict[str, Any]]:
    if not rows:
        return None
    dates = [d for d in (_parse_add_date(r[1]) for r in rows) if d]
    if not dates:
        return None
    names: List[str] = []
    for r in rows:
        if r[0] and r[0] not in names:
            names.append(r[0])
    return {"deletion": min(dates), "collections": names}


def lookup(rating_key: Optional[str], tmdb_id: Any, tvdb_id: Any, media_type: str,
           show_key: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The item's removal date (earliest of its collections) and collection
    names, or None. Matches the item's own id first, then TMDb/TVDB ids, so
    every server's copy of a title gets the same date. For TV the own id is
    checked against show and season rows (a season render carries the
    season's id and the show's TMDb/TVDB ids), and the id fallback only uses
    show rows: a season of a leaving show gets the show's date, a show never
    gets one of its seasons' dates. Before the TMDb/TVDB ids, the show's own id
    is tried (`show_key`, given for a title card, else the season's show from
    the last scan): the server and Maintainerr can disagree on those ids."""
    kind = "show" if str(media_type).lower() in ("show", "tv", "tv-show") else "movie"
    kinds = ("show", "season") if kind == "show" else ("movie",)
    tmdb, tvdb = _to_int(tmdb_id), _to_int(tvdb_id)
    rows = []
    if rating_key not in (None, ""):
        season = _season_owner(str(rating_key)) if kind == "show" else None
        if season:
            item_type = season[0]
            show_key = show_key or season[1]
        else:
            # A title card's season may not be scanned yet: it's on its show's server.
            item_type = _server_type_of(str(show_key or rating_key))
        rows = _own_id_rows(str(rating_key), kinds, item_type)
    if not rows and kind == "show" and show_key not in (None, ""):
        rows = _own_id_rows(str(show_key), ("show",), _server_type_of(str(show_key)))
    with db.get_db() as conn:
        if not rows and kind == "movie" and tmdb:
            rows = conn.execute("SELECT collection_name, deletion_date FROM maintainerr_items "
                                "WHERE media_type = 'movie' AND tmdb_id = ?", (tmdb,)).fetchall()
        if not rows and kind == "show" and tvdb:
            rows = conn.execute("SELECT collection_name, deletion_date FROM maintainerr_items "
                                "WHERE media_type = 'show' AND tvdb_id = ?", (tvdb,)).fetchall()
        if not rows and kind == "show" and tmdb:
            rows = conn.execute("SELECT collection_name, deletion_date FROM maintainerr_items "
                                "WHERE media_type = 'show' AND tmdb_id = ?", (tmdb,)).fetchall()
    return _match(rows)


def local_date(deletion: datetime, tz: Optional[tzinfo] = None) -> date:
    """The calendar day of a removal instant in the server's time zone (or tz)."""
    return deletion.astimezone(tz).date()


def format_leaving(removal: date, today: date) -> Dict[str, Any]:
    days = max(0, (removal - today).days)
    short = f"{_MONTHS[removal.month - 1]} {removal.day}"
    weekday = _DAYS[removal.weekday()]
    if days == 0:
        leaving = "today"
    elif days == 1:
        leaving = "tomorrow"
    elif days <= 6:
        leaving = weekday
    else:
        leaving = short
    return {"removal_date": removal.isoformat(), "days_until_removal": days, "leaving": leaving,
            "leaving_date": short, "leaving_day": weekday, "leaving_days": str(days)}


def collection_names() -> List[str]:
    with db.get_db() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT collection_name FROM maintainerr_items "
                                           "WHERE collection_name != '' ORDER BY collection_name").fetchall()]
