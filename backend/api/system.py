"""System pages: what needs attention, what runs when, what is on disk.

Read-only. Everything comes from the local database, the scheduler, the status
stores other modules already keep and the files in the config folder. The one
exception is server reachability: there is no saved status, so the two status
functions the top bar already uses run in the background and their answer is
reused for a minute; a request never waits for a slow server.
"""
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from ..config import settings, logger
from .. import database as db

router = APIRouter(prefix="/system", tags=["system"])


class _Background:
    """fn() computed in a thread and reused for ttl seconds. get() waits at most
    `wait` seconds, and only when there is no answer yet."""

    def __init__(self, fn: Callable[[], Any], ttl: float, default: Any):
        self.fn, self.ttl, self.value = fn, ttl, default
        self.at = 0.0
        self.have = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _run(self) -> None:
        try:
            self.value = self.fn()
            self.have = True
        except Exception as e:
            logger.debug("[SYSTEM] Background check failed: %s", e)
        self.at = time.time()

    def get(self, wait: float = 0.1) -> Any:
        with self._lock:
            if time.time() - self.at >= self.ttl and not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._run, daemon=True, name="system-check")
                self._thread.start()
            thread = self._thread
        if not self.have and thread:
            thread.join(wait)
        return self.value


def _down_servers() -> List[Dict[str, str]]:
    """Configured servers that don't answer now."""
    from ..media_server import get_server_label
    from .media_server import api_media_server_status
    from .movies import api_plex_status
    down = []
    if api_plex_status().get("status") == "down":
        down.append({"id": "plex-1", "name": get_server_label("plex-1")})
    for s in api_media_server_status().get("servers") or []:
        if s.get("status") == "down":
            down.append({"id": s["server_id"], "name": get_server_label(s["server_id"])})
    return down


_servers = _Background(_down_servers, 60, [])


def _log_errors() -> List[Dict[str, Any]]:
    """Kinds of error in today's log, newest day only (backend/log_problems.py)."""
    from ..log_problems import summarize
    path = Path(settings.LOG_FILE)
    if not path.exists():
        return []
    cutoff = datetime.fromtimestamp(time.time() - 86400).strftime("%Y-%m-%d %H:%M:%S")
    return [g for g in summarize(path)["groups"]
            if g["level"] == "error" and g["last"] >= cutoff
            # Unreachable servers have their own item, with today's state.
            and g["key"] not in ("plex_down", "server_down")]


_log_cache = _Background(_log_errors, 300, [])


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _groups() -> List[Dict[str, Any]]:
    return [g for g in (db.get_ui_settings() or {}).get("libraryGroups") or []
            if isinstance(g, dict) and g.get("id")]


def _group_name(group: Dict[str, Any]) -> str:
    from ..notify_lines import library_name
    return library_name(str(group.get("id"))) or "Unnamed library"


def _failed_sends() -> Dict[str, int]:
    """Titles whose newest History entry of the last day is a failure, and how
    many of those are in the retry queue."""
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT p.rating_key, EXISTS(SELECT 1 FROM poster_retry_queue r WHERE r.rating_key = p.rating_key "
            "AND r.status = 'pending') FROM poster_history p WHERE p.status = 'failed' "
            "AND p.created_at >= datetime('now', '-1 day') AND p.id = (SELECT MAX(q.id) FROM poster_history q "
            "WHERE q.rating_key = p.rating_key)").fetchall()
    return {"failed": len(rows), "queued": sum(1 for r in rows if r[1])}


@router.get("/health")
def api_system_health():
    """{items: [{id, level: error|warning, title, text, to}]}"""
    items: List[Dict[str, Any]] = []

    def item(item_id: str, level: str, title: str, text: str, to: str) -> None:
        items.append({"id": item_id, "level": level, "title": title, "text": text, "to": to})

    def servers():
        for s in _servers.get():
            item(f"server:{s['id']}", "error", f"{s['name']} can't be reached",
                 "Check that the server is running, and its address and key.", "/settings?tab=media-servers")

    def tmdb_key():
        from .. import tmdb_client
        if _groups() and not tmdb_client.has_key():
            item("tmdb-key", "warning", "No TMDb key is set",
                 "Without it Simposter can't get clean art, so it draws your design on the poster the server has now, "
                 "title and all. Add a free key in Settings, Artwork sources.", "/settings?tab=sources")

    def failed():
        n = _failed_sends()
        if not n["failed"]:
            return
        queued = f" {n['queued']:,} of them will be tried again." if n["queued"] else ""
        item("failed-sends", "warning", f"{_plural(n['failed'], 'title')} failed in the last day",
             "Open Activity to see why." + queued,
             "/activity?tab=retry-queue" if n["queued"] == n["failed"] else "/activity?tab=history")

    def jobs():
        from .. import overlay_refresh
        from .movies import scan_status
        for g in _groups():
            status = overlay_refresh.get_status(g["id"])
            if status.get("state") == "error":
                item(f"overlay:{g['id']}", "error", f"Overlay check failed: {_group_name(g)}",
                     str(status.get("error") or "The log has the details."), "/system/tasks")
        if scan_status.get("state") == "error":
            item("scan", "error", "The last library scan failed",
                 str(scan_status.get("error") or "The log has the details."), "/system/logs")

    def files():
        from .. import custom_posters
        for f in db.get_live_kometa_files():
            if f.get("enabled") and f.get("last_status") == "error":
                item(f"kometa:{f['id']}", "warning", f"Live Kometa file not read: {f.get('name') or f.get('path')}",
                     str(f.get("last_message") or ""), "/system/tasks")
        for f in custom_posters.get_files():
            if f.get("enabled") and f.get("last_status") == "error":
                item(f"import:{f['id']}", "warning", f"Poster import file not read: {f.get('name') or f.get('path')}",
                     str(f.get("last_message") or ""), "/system/tasks")

    def log():
        # An error with advice is something to act on; the raw log lines share one row.
        groups = _log_cache.get()
        for g in [g for g in groups if g["help"]][:3]:
            item(f"log:{g['key']}"[:120], "warning", g["title"],
                 f"{_plural(g['count'], 'time')} in today's log, last at {g['last'][11:16]}. {g['help']}".strip(),
                 "/system/logs")
        raw = [g for g in groups if not g["help"]]
        if raw:
            item("log:other", "info", f"{_plural(len(raw), 'other kind')} of error in today's log",
                 "The log lists them under Problems.", "/system/logs")

    def links():
        from .. import shared_files
        if any(ok is False for ok in shared_files._LINKS.values()):
            item("hard-links", "warning", "Hard links don't work on this disk",
                 "Identical images are stored as separate files, so they take more space. Nothing is lost.",
                 "/system/storage")

    for check in (servers, tmdb_key, failed, jobs, files, log, links):
        try:
            check()
        except Exception as e:
            logger.debug("[SYSTEM] Health check %s failed: %s", check.__name__, e)
    items.sort(key=lambda i: i["level"] != "error")
    return {"items": items}


# --- Tasks -------------------------------------------------------------------

def _iso(value: Any) -> Optional[str]:
    """A saved time with its offset (times saved without one are the server's)."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value).astimezone().isoformat(timespec="seconds")
        when = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return None


def _next_run(job_id: str) -> Optional[str]:
    from .. import scheduler
    sch = scheduler.get_scheduler()
    job = sch.get_job(job_id) if sch else None
    return job.next_run_time.isoformat() if job and job.next_run_time else None


def _result(text: str, level: str = "ok") -> Dict[str, str]:
    return {"text": text, "level": level}


def _row(row_id: str, kind: str, task: str, **extra: Any) -> Dict[str, Any]:
    row = {"id": row_id, "kind": kind, "task": task, "detail": None, "library": None, "enabled": False,
           "schedule": {"type": "none", "cron": None, "hours": None, "text": None}, "editable": False,
           "last_run": None, "took_seconds": None, "result": None, "next_run": None, "running": False,
           "progress": None, "can_run": False, "sends": False, "link": None, "data": {}}
    row.update(extra)
    return row


def _cron(expression: str) -> Dict[str, Any]:
    return {"type": "cron", "cron": expression, "hours": None, "text": None}


def _hours(hours: float) -> Dict[str, Any]:
    return {"type": "hours", "cron": None, "hours": hours, "text": None}


def _fixed(text: str) -> Dict[str, Any]:
    return {"type": "fixed", "cron": None, "hours": None, "text": text}


def _progress(done: Any, total: Any) -> Optional[Dict[str, int]]:
    return {"done": int(done or 0), "total": int(total)} if total else None


def _auto_posters_on(ui: Dict[str, Any], groups: List[Dict[str, Any]]) -> bool:
    plex = ui.get("plex") or {}
    maps = (plex.get("libraryMappings") or []) + (plex.get("tvShowLibraryMappings") or [])
    return any(x.get("autoGenerateEnabled") for x in maps + groups if isinstance(x, dict))


def _has_server(ui: Dict[str, Any]) -> bool:
    return bool(settings.PLEX_URL) or any(
        s.get("enabled", True) and s.get("type") != "plex" for s in ui.get("mediaServers") or [])


def _sync_task(ui: Dict[str, Any], groups: List[Dict[str, Any]]) -> Dict[str, Any]:
    from ..scheduler import scan_library_ids
    from .movies import scan_status
    sch = ui.get("scheduler") or {}
    ids = scan_library_ids(sch)
    group_ids = {str(x)[6:] for x in ids if str(x).startswith("group:")}
    plex_ids = [x for x in ids if not str(x).startswith("group:")]
    # The same scope the scheduled scan uses (scheduler._run_library_scan).
    if group_ids:
        scope = [g for g in groups if g["id"] in group_ids]
        plex_ids = [m.get("libraryId") for g in scope for m in g.get("members") or []
                    if m.get("serverId") == "plex-1" and m.get("libraryId")]
        scan_all_plex = False
    else:
        scope, scan_all_plex = groups, not plex_ids
    plex = bool(settings.PLEX_URL and settings.PLEX_TOKEN)
    calls: List[Dict[str, Any]] = []
    if plex:
        for lib in ([None] if scan_all_plex else plex_ids):
            calls.append({"server_id": "plex-1", "library_id": lib})
    for g in scope:
        members = g.get("members") or []
        if plex and any(m.get("serverId") == "plex-1" for m in members):
            continue
        for m in members:
            if m.get("serverId") and m.get("libraryId") and m.get("serverId") != "plex-1":
                calls.append({"server_id": m["serverId"], "library_id": m["libraryId"],
                              "media_type": "movie" if g.get("mediaType") == "movie" else "tv",
                              "library_name": m.get("libraryName") or m["libraryId"]})

    running = scan_status.get("state") == "running"
    started, finished = _iso(scan_status.get("started_at")), _iso(scan_status.get("finished_at"))
    took = None
    if started and finished and not running:
        took = max(0, int((datetime.fromisoformat(finished) - datetime.fromisoformat(started)).total_seconds()))
    result = None
    if scan_status.get("state") == "error":
        result = _result(str(scan_status.get("error") or "Failed"), "error")
    elif finished and not running:
        result = _result("Done")
    names = [_group_name(g) for g in groups if g["id"] in group_ids]
    if not ids:
        detail = "All libraries"
    else:
        detail = ", ".join(names) if names else _plural(len(ids), "library", "libraries")
    return _row("sync", "sync", "Library sync", detail=detail, enabled=bool(sch.get("enabled")),
                schedule=_cron(sch.get("cronExpression") or "0 1 * * *"), editable=True,
                last_run=None if running else finished, took_seconds=took, result=result,
                next_run=_next_run("library_scan_job"), running=running,
                progress=_progress(scan_status.get("processed"), scan_status.get("total")) if running else None,
                can_run=bool(calls), sends=_auto_posters_on(ui, groups),
                data={"library_ids": ids, "calls": calls,
                      "libraries": [{"id": g["id"], "name": _group_name(g)} for g in groups]})


def _overlay_task(group: Dict[str, Any]) -> Dict[str, Any]:
    from .. import overlay_refresh, scheduler, title_card_overlays, thumb_overlays
    cfg = group.get("overlayRefresh") or {}
    gid = group["id"]
    status = overlay_refresh.get_status(gid)
    running = status.get("state") == "running"
    posters = db.count_overlay_states(overlay_refresh.group_pairs(group))
    cards, thumbs = title_card_overlays.count(gid), thumb_overlays.count(gid)
    card_on = bool(title_card_overlays.group_setting(group))
    thumb_on = bool(thumb_overlays.group_setting(group))
    covers = [_plural(posters, "poster")] if posters else []
    if card_on or cards:
        covers.append(_plural(cards, "title card"))
    if thumb_on or thumbs:
        covers.append(f"{thumbs:,} thumb art")

    stats = cfg.get("lastRunStats") or {}
    result = None
    if status.get("state") == "error":
        result = _result(str(status.get("error") or "Failed"), "error")
    elif stats:
        parts, failed = [], 0
        for block, noun in ((stats, "poster"), (stats.get("cards"), "title card"), (stats.get("thumbs"), "thumb art")):
            if not block or (noun == "poster" and stats.get("scope") in ("cards", "thumbs")):
                continue
            n = block.get("checked", 0) or 0
            label = f"{n:,} thumb art" if noun == "thumb art" else _plural(n, noun)
            parts.append(f"{label} checked, {block.get('updated', 0) or 0:,} sent")
            failed += block.get("failed", 0) or 0
        if failed:
            parts.append(f"{failed:,} failed")
        result = _result(" · ".join(parts), "warning" if failed else "ok")

    return _row(f"overlay:{gid}", "overlay", "Overlay check", library={"id": gid, "name": _group_name(group)},
                detail=" · ".join(covers) or "Nothing sent with overlays yet", enabled=bool(cfg.get("enabled") and cfg.get("scheduleCron")),
                schedule=_cron(cfg.get("scheduleCron") or "0 4 * * *"), editable=True,
                last_run=_iso(cfg.get("lastRunAt")), result=result,
                next_run=(scheduler.get_overlay_refresh_schedule(gid) or {}).get("next_run_time"),
                running=running, progress=_progress(status.get("processed"), status.get("total")) if running else None,
                can_run=bool(posters or cards or thumbs or card_on or thumb_on), sends=True,
                data={"group_id": gid, "media_type": group.get("mediaType"),
                      "plexLabel": cfg.get("plexLabel"), "posters": posters, "cards": cards, "thumbs": thumbs,
                      "cardOverlays": card_on, "thumbOverlays": thumb_on, "members": group.get("members") or []})


def _data_task() -> Dict[str, Any]:
    from .. import list_sources, overlay_refresh
    cfg = list_sources.get_refresh_settings()
    st = overlay_refresh.data_refresh_status
    running = st.get("state") == "running"
    result = None
    if st.get("state") == "error":
        result = _result(str(st.get("error") or "Failed"), "error")
    elif st.get("state") == "done":
        result = _result(f"{_plural(st.get('lists') or 0, 'list')}, {_plural(st.get('ratings') or 0, 'rating')} fetched")
    return _row("data", "data", "Ratings and lists for overlays", enabled=True,
                detail="Fetched by overlay checks when older than this",
                schedule=_fixed(f"Lists after {cfg['listsHours']:g} h, ratings after {cfg['ratingsDays']:g} days"),
                editable=True, last_run=_iso(st.get("finished_at")), result=result, running=running, can_run=True,
                data={"ratingsDays": cfg["ratingsDays"], "listsHours": cfg["listsHours"]})


def _mediux_tasks(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .. import mediux_boxset, mediux_client, mediux_follow, scheduler
    if not mediux_client.is_enabled():
        return []
    daily = _next_run(scheduler.MEDIUX_FOLLOW_DAILY_JOB)
    minute = mediux_follow.schedule_minute()
    rows = [_row("mediux", "mediux", "MediUX check", enabled=bool(daily),
                 detail=None if daily else "Starts once something is followed",
                 schedule=_fixed(f"Daily 04:{minute:02d}, full check Sundays 05:{minute:02d}"),
                 next_run=daily, running=bool(mediux_follow.check_running), can_run=True, sends=True)]

    mediux_boxset.ensure_tables()
    with db.get_db() as conn:
        saved = {(r[0], str(r[1]), r[2]): (bool(r[3]), r[4]) for r in conn.execute(
            "SELECT server_id, library_id, media_type, enabled, last_run FROM mediux_boxset_autoscan").fetchall()}
    scan = mediux_boxset.scan_status()
    for g in groups:
        media = "tv" if g.get("mediaType") == "tv" else "movie"
        keys = [(m.get("serverId"), str(m.get("libraryId")), media) for m in g.get("members") or []
                if m.get("serverId") and m.get("libraryId") is not None]
        if not keys:
            continue
        # The library the Boxsets page saved it under, else the first one.
        key = next((k for k in keys if saved.get(k, (False, 0))[0]), None) \
            or next((k for k in keys if k in saved), keys[0])
        enabled, last = saved.get(key, (False, 0))
        running = bool(scan.get("running")) and (scan.get("server_id"), str(scan.get("library_id")),
                                                 scan.get("media_type")) == key
        rows.append(_row(f"boxsets:{g['id']}", "boxsets", "MediUX boxset rescan",
                         library={"id": g["id"], "name": _group_name(g)}, enabled=enabled,
                         schedule=_fixed("Weekly"), editable=True, last_run=_iso(last), running=running,
                         progress=_progress(scan.get("done"), scan.get("total")) if running else None,
                         can_run=True, data={"server_id": key[0], "library_id": key[1], "media_type": media}))
    return rows


def _mirror_tasks(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .. import scheduler
    from ..media_server import get_server_label
    from .media_mirror import mirror_status, mirror_status_lock
    rows = []
    for g in groups:
        mirror = g.get("mirror") or {}
        members = [m for m in g.get("members") or [] if m.get("serverId") and m.get("libraryId") is not None]
        if not mirror.get("enabled") or not members:
            continue
        media = g.get("mediaType") or "movie"
        member, schedule, status = members[0], None, {}
        for m in members:
            found = scheduler.get_media_mirror_schedule(m["serverId"], m["libraryId"], media)
            if found:
                member, schedule = m, found
                break
        with mirror_status_lock:
            for m in members:
                st = mirror_status.get(f"{m['serverId']}:{m['libraryId']}:{media}")
                if st and (st.get("state") == "running" or not status):
                    status = dict(st)
        running = status.get("state") == "running"
        stats = mirror.get("lastRunStats") or {}
        result = None
        if status.get("state") == "error":
            result = _result(str(status.get("error") or "Failed"), "error")
        elif stats:
            failed = stats.get("failed", 0) or 0
            text = f"{stats.get('checked', 0):,} checked, {stats.get('updated', 0):,} copied"
            result = _result(text + (f", {failed:,} failed" if failed else ""), "warning" if failed else "ok")
        targets = ", ".join(get_server_label(t) for t in mirror.get("targetServerIds") or [])
        source = mirror.get("sourceServerId")
        rows.append(_row(f"mirror:{g['id']}", "mirror", "Media Mirror",
                         library={"id": g["id"], "name": _group_name(g)},
                         detail=f"{get_server_label(source)} to {targets}" if source and targets else None,
                         enabled=bool(mirror.get("scheduleEnabled") and mirror.get("scheduleCron")),
                         schedule=_cron(mirror.get("scheduleCron") or "0 3 * * 0"), editable=True,
                         last_run=_iso(mirror.get("lastRunAt")), result=result,
                         next_run=(schedule or {}).get("next_run_time"), running=running,
                         progress=_progress(status.get("processed"), status.get("total")) if running else None,
                         can_run=True, sends=True,
                         data={"server_id": member["serverId"], "library_id": member["libraryId"],
                               "media_type": media, "mirror": mirror}))
    return rows


def _file_result(f: Dict[str, Any]) -> Optional[Dict[str, str]]:
    if not f.get("last_message"):
        return None
    level = {"error": "error", "pending": "warning", "busy": "warning"}.get(f.get("last_status"), "ok")
    return _result(str(f["last_message"]), level)


def _file_tasks(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .. import custom_posters, scheduler
    rows = []
    for f in db.get_live_kometa_files():
        data = {k: f.get(k) for k in ("id", "path", "name", "library_type", "interval_hours", "enabled",
                                      "refresh_posters", "require_approval")}
        for k in ("enabled", "refresh_posters", "require_approval"):
            data[k] = bool(data[k])
        rows.append(_row(f"kometa:{f['id']}", "kometa", "Live Kometa file",
                         detail=f.get("name") or f.get("path"), enabled=data["enabled"],
                         schedule=_hours(f.get("interval_hours") or 6), editable=True,
                         last_run=_iso(f.get("last_checked_at")), result=_file_result(f),
                         next_run=scheduler.get_live_kometa_next_run(f["id"]), can_run=True,
                         sends=data["refresh_posters"], data=data))
    for f in custom_posters.get_files():
        group = next((g for g in groups for m in g.get("members") or []
                      if m.get("serverId") == f["server_id"] and str(m.get("libraryId")) == str(f["library_id"])), None)
        data = {k: f.get(k) for k in ("id", "path", "name", "server_id", "library_id", "media_type", "mode",
                                      "template_id", "preset_id", "interval_hours", "enabled", "require_approval")}
        rows.append(_row(f"import:{f['id']}", "import", "Poster import file",
                         detail=f.get("name") or f.get("path"),
                         library={"id": group["id"], "name": _group_name(group)} if group else None,
                         enabled=bool(f.get("enabled")), schedule=_hours(f.get("interval_hours") or 6), editable=True,
                         last_run=_iso(f.get("last_checked_at")), result=_file_result(f),
                         next_run=scheduler.get_poster_import_next_run(f["id"]), can_run=True, sends=True, data=data))
    return rows


def _retry_task(ui: Dict[str, Any]) -> Dict[str, Any]:
    auto = ui.get("automation") or {}
    waiting = db.get_retry_queue_count()
    hours = auto.get("retryIntervalHours", 24)
    return _row("retry", "retry", "Retry waiting titles", enabled=bool(auto.get("retryUntilTemplateMet")),
                schedule=_hours(float(hours or 24)), editable=True,
                result=_result(f"{_plural(waiting, 'title')} waiting", "warning" if waiting else "ok"),
                next_run=_next_run("poster_retry_job"), sends=True, link="/activity?tab=retry-queue")


def _cleanup_task(ui: Dict[str, Any]) -> Dict[str, Any]:
    sch = ui.get("scheduler") or {}
    return _row("cleanup", "cleanup", "Clean-up", detail="Moves unused files to the trash",
                enabled=bool(sch.get("cleanupEnabled")),
                schedule=_cron(sch.get("cleanupCronExpression") or "0 3 * * 0"), editable=True,
                next_run=_next_run("cleanup_job"), link="/system/storage")


_sync_running = threading.Lock()


@router.post("/tasks/library-sync/run")
def api_run_library_sync():
    """Run now: the scheduled library sync with its own libraries, one after
    another in the background, so closing the page doesn't stop it."""
    from ..scheduler import _run_library_scan, scan_library_ids
    if scan_status_running() or not _sync_running.acquire(blocking=False):
        raise HTTPException(409, "A library scan is already running")
    ids = scan_library_ids((db.get_ui_settings() or {}).get("scheduler"))

    def run():
        try:
            _run_library_scan(ids)
        finally:
            _sync_running.release()
    threading.Thread(target=run, daemon=True, name="library-sync").start()
    return {"status": "started"}


def scan_status_running() -> bool:
    from .movies import scan_status
    return scan_status.get("state") == "running"


@router.get("/tasks")
def api_system_tasks():
    """One row per scheduled or runnable task, per library where the task has one."""
    from ..scheduler import schedule_timezone
    ui = db.get_ui_settings() or {}
    groups = _groups()
    has_server = _has_server(ui)
    rows: List[Dict[str, Any]] = []
    errors: List[str] = []

    def add(label: str, fn: Callable[[], Any]) -> None:
        try:
            found = fn()
            rows.extend(found if isinstance(found, list) else [found])
        except Exception as e:
            logger.warning("[SYSTEM] Couldn't read the %s task: %s", label, e)
            errors.append(label)

    if has_server:
        add("library sync", lambda: _sync_task(ui, groups))
        for g in groups:
            add("overlay check", lambda g=g: _overlay_task(g))
        add("ratings and lists", _data_task)
        add("MediUX", lambda: _mediux_tasks(groups))
        add("Media Mirror", lambda: _mirror_tasks(groups))
        add("retry", lambda: _retry_task(ui))
    add("live file", lambda: _file_tasks(groups))
    add("clean-up", lambda: _cleanup_task(ui))
    add("update check", lambda: _row("updates", "fixed", "Check for a new version", enabled=True,
                                     schedule=_fixed("Every few hours"), next_run=_next_run("app_update_check")))
    add("database tidy", lambda: _row("tidy", "fixed", "Database tidy", enabled=True, schedule=_fixed("Daily"),
                                      next_run=_next_run("db_housekeeping")))
    try:
        zone = str(schedule_timezone())
    except Exception:
        zone = ""
    return {"tasks": rows, "timezone": zone, "failed": errors}


# --- Storage -----------------------------------------------------------------

def _measure() -> Dict[str, Any]:
    """Bytes and files of each folder in the config folder. A hard-linked image
    is counted once (in the first folder it's found in)."""
    root = Path(settings.CONFIG_DIR)
    seen: set = set()

    def walk(top: str) -> Dict[str, int]:
        total = files = 0
        stack = [top]
        while stack:
            try:
                with os.scandir(stack.pop()) as entries:
                    for e in entries:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                stack.append(e.path)
                            elif e.is_file(follow_symlinks=False):
                                files += 1
                                st = os.stat(e.path, follow_symlinks=False)
                                if st.st_nlink > 1:
                                    if (st.st_dev, st.st_ino) in seen:
                                        continue
                                    seen.add((st.st_dev, st.st_ino))
                                total += st.st_size
                        except OSError:
                            continue
            except OSError:
                continue
        return {"bytes": total, "files": files}

    folders = []
    cache = root / "cache"
    from .. import kept_files
    mapped = kept_files.posters_folder()["path"]
    tops = []
    for parent in (cache, root):
        if parent.is_dir():
            tops += sorted(p for p in parent.iterdir() if p.is_dir() and not p.is_symlink() and p != cache
                           and p.name != "originals" and str(p) != mapped)
    if (root / "originals").is_dir():
        tops += sorted(p for p in (root / "originals").iterdir() if p.is_dir())
    for top in tops:
        found = walk(str(top))
        if found["files"]:
            folders.append({"folder": top.relative_to(root).as_posix(), **found})
    # Finished posters on their own share: not in the config folder's total.
    for sub in kept_files.FINISHED if mapped else ():
        found = walk(str(Path(mapped) / sub))
        if found["files"]:
            folders.append({"folder": f"posters:{sub}", "elsewhere": True, **found})
    folders.sort(key=lambda f: -f["bytes"])
    return {"folders": folders, "total_bytes": sum(f["bytes"] for f in folders if not f.get("elsewhere")), "measured_at": time.time()}


_sizes = _Background(_measure, 300, None)


@router.get("/posters-folder")
def api_posters_folder():
    """Where finished posters are kept: {path, ok, error, waiting}. path is null
    when no share is mapped to config/posters (they're in config/cache then)."""
    from .. import kept_files
    return {**kept_files.posters_folder(fresh=True), "waiting": kept_files.waiting()}


@router.get("/storage")
def api_system_storage(refresh: bool = False):
    """{ready, folders: [{folder, bytes, files}], total_bytes}. ready is False
    while a big folder is still being measured: ask again in a moment."""
    if refresh:
        _sizes.at = 0.0
        _sizes.have = False
    data = _sizes.get(wait=1.0)
    if data is None or not _sizes.have:
        return {"ready": False, "folders": [], "total_bytes": 0}
    return {"ready": True, **data}
