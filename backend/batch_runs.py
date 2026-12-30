"""Batch Edit run summaries kept on the server (CLAUDE.md Quirk #253).

Each Batch Edit run gets a row in ``batch_runs``: written as 'running' when the
run starts and updated once when it ends, with a per-item summary of what each
target server got. Recording is best-effort: every write is wrapped so a
failure here never fails or slows the batch.

Per-server entries look like::

    {"server_id": "jellyfin-1",
     "poster": {"outcome": "sent"|"not_sent"|"not_on_server"|"failed", "reason": str|None},
     "logo": {...} | None}

``not_on_server`` (the ticked server has no copy of the title) is shown quietly
and not counted as "not sent"; every other non-sent outcome is.
"""
from __future__ import annotations

import json
import time
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import database as db

logger = logging.getLogger("simposter")

KEEP_PER_LIBRARY = 10

CREATE_SQL = """
    CREATE TABLE IF NOT EXISTS batch_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        media_type TEXT NOT NULL,
        library_id TEXT,
        server_id TEXT,
        template_id TEXT,
        preset_id TEXT,
        state TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        total INTEGER DEFAULT 0,
        ok INTEGER DEFAULT 0,
        failed INTEGER DEFAULT 0,
        cancelled INTEGER DEFAULT 0,
        skipped INTEGER DEFAULT 0,
        not_sent INTEGER DEFAULT 0,
        poster_fallback INTEGER DEFAULT 0,
        logo_fallback INTEGER DEFAULT 0,
        targets TEXT,
        items_json TEXT
    )
"""

_COLUMNS = ("id", "media_type", "library_id", "server_id", "template_id", "preset_id", "state",
            "started_at", "finished_at", "total", "ok", "failed", "cancelled", "skipped",
            "not_sent", "poster_fallback", "logo_fallback", "targets")

FLAGGED = ("not_sent", "failed")


def init_table(cursor) -> None:
    """Called from init_database(): create the table and mark runs a restart cut short."""
    cursor.execute(CREATE_SQL)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_batch_runs_lib ON batch_runs (media_type, library_id, server_id, id)")
    cursor.execute("UPDATE batch_runs SET state = 'interrupted' WHERE state = 'running'")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Per-server outcome entries (built by batch.py / media_server_send.py)
# ---------------------------------------------------------------------------

def server_entry(server_id: str, poster: Optional[tuple], logo: Optional[tuple] = None) -> Dict[str, Any]:
    """`poster`/`logo` are (outcome, reason) tuples or None when that asset wasn't sent."""
    def asset(v):
        if not v:
            return None
        return {"outcome": v[0], "reason": v[1] if len(v) > 1 else None}
    return {"server_id": server_id, "poster": asset(poster), "logo": asset(logo)}


def add_report(report: Optional[List[Dict]], server_id: str, poster: Optional[tuple],
               logo: Optional[tuple] = None) -> None:
    """Append an entry to a report list, merging with an existing entry for that server."""
    if report is None:
        return
    new = server_entry(server_id, poster, logo)
    for e in report:
        if e.get("server_id") == server_id:
            for k in ("poster", "logo"):
                if new[k] is not None:
                    e[k] = new[k]
            return
    report.append(new)


def _entry_flagged(entry: Dict) -> bool:
    for k in ("poster", "logo"):
        a = entry.get(k) or {}
        if a.get("outcome") in FLAGGED:
            return True
    return False


# ---------------------------------------------------------------------------
# Building items_json from the batch results
# ---------------------------------------------------------------------------

def _servers(r: Dict) -> List[Dict]:
    return [s for s in (r.get("servers") or []) if isinstance(s, dict) and s.get("server_id")]


def _season_entry(sub: Dict) -> Dict[str, Any]:
    return {
        "season_index": sub.get("season_index"),
        "title": sub.get("season") or ("Series" if sub.get("is_series") else ""),
        "is_series": bool(sub.get("is_series")),
        "status": sub.get("status") or "ok",
        "error": sub.get("error") or sub.get("reason"),
        "poster_fallback": bool(sub.get("poster_fallback")),
        "logo_fallback": bool(sub.get("logo_fallback")),
        "servers": _servers(sub),
    }


def build_items(results: List[Dict], is_tv: bool) -> List[Dict[str, Any]]:
    items = []
    for r in results or []:
        if not isinstance(r, dict):
            continue
        rk = str(r.get("rating_key") or "")
        title = r.get("show_title") if is_tv else r.get("title")
        title = title or r.get("title") or r.get("show_title") or ""
        year = None
        try:
            cached_title, year = db.get_title_for_rating_key(rk) if rk else (None, None)
            title = title or cached_title or ""
        except Exception:
            pass
        item: Dict[str, Any] = {
            "rating_key": rk,
            "title": title,
            "year": year,
            "status": r.get("status") or "ok",
            "error": r.get("error") or r.get("reason"),
            "poster_fallback": bool(r.get("poster_fallback")),
            "logo_fallback": bool(r.get("logo_fallback")),
            "servers": _servers(r),
        }
        if r.get("poster_mode"):
            item["poster_mode"] = r["poster_mode"]
        if is_tv and r.get("results"):
            item["seasons"] = [_season_entry(s) for s in r["results"] if isinstance(s, dict)]
        items.append(item)
    items.sort(key=lambda i: (i.get("title") or "").lower())
    return items


def _item_flags(item: Dict) -> Dict[str, bool]:
    subs = item.get("seasons") or []
    failed = item["status"] == "error" or any(s.get("status") == "error" for s in subs)
    not_sent = any(_entry_flagged(e) for e in item.get("servers") or []) or \
        any(_entry_flagged(e) for s in subs for e in s.get("servers") or [])
    pf = item.get("poster_fallback") or any(s.get("poster_fallback") for s in subs)
    lf = item.get("logo_fallback") or any(s.get("logo_fallback") for s in subs)
    return {"failed": failed, "not_sent": not_sent, "poster_fallback": bool(pf), "logo_fallback": bool(lf)}


def _reached_somewhere(item: Dict, saved: bool) -> bool:
    """False when every server this title was meant for got nothing (and it
    wasn't saved to disk either): that title isn't done."""
    entries = list(item.get("servers") or []) + [e for s in item.get("seasons") or [] for e in s.get("servers") or []]
    return saved or not any(_entry_flagged(e) for e in entries) or any(
        (e.get(k) or {}).get("outcome") == "sent" for e in entries for k in ("poster", "logo"))


def record_upload_failures(report: List[Dict], rating_key: str, library_id: Optional[str], title: Optional[str],
                           year, template_id: Optional[str], preset_id: Optional[str], source: str) -> None:
    """A History row for each server whose poster upload failed while the title
    itself went on (v2.3.0-beta.3: these were only in the run's own summary)."""
    for e in report or []:
        p = e.get("poster") or {}
        if p.get("outcome") != "failed":
            continue
        try:
            db.record_poster_history(
                rating_key=rating_key, library_id=str(library_id or ""), title=title, year=year,
                template_id=template_id, preset_id=preset_id, action="failed", source=source,
                status="failed", error_message=str(p.get("reason") or "The upload failed"),
                server_id=e.get("server_id") or "plex-1")
        except Exception as err:
            logger.debug("[BATCH] Couldn't record a failed upload: %s", err)


def counts(items: List[Dict], saved: bool = False) -> Dict[str, int]:
    c = {"ok": 0, "failed": 0, "cancelled": 0, "skipped": 0, "not_sent": 0,
         "poster_fallback": 0, "logo_fallback": 0}
    for it in items:
        st = it.get("status") or "ok"
        f = _item_flags(it)
        if st == "cancelled":
            c["cancelled"] += 1
        elif st.startswith("skipped") or st == "no_poster_available":
            c["skipped"] += 1
        elif f["failed"]:
            c["failed"] += 1
        elif _reached_somewhere(it, saved):
            c["ok"] += 1
        if f["not_sent"]:
            c["not_sent"] += 1
        if f["poster_fallback"]:
            c["poster_fallback"] += 1
        if f["logo_fallback"]:
            c["logo_fallback"] += 1
    return c


def requested_targets(req) -> Dict[str, Any]:
    servers: List[str] = ["plex-1"] if getattr(req, "send_to_plex", False) else []
    for t in getattr(req, "targets", None) or []:
        if t and t not in servers:
            servers.append(t)
    return {"servers": servers, "save_locally": bool(getattr(req, "save_locally", False)),
            "send_logos": bool(getattr(req, "send_logos_to_plex", False))}


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def start_run(req, is_tv: bool) -> Optional[int]:
    try:
        lib = str(req.library_id) if getattr(req, "library_id", None) else None
        server = getattr(req, "source_server_id", None) or "plex-1"
        with db.get_db() as conn:
            cur = conn.execute(
                "INSERT INTO batch_runs (media_type, library_id, server_id, template_id, preset_id, state, "
                "started_at, total, targets) VALUES (?, ?, ?, ?, ?, 'running', ?, ?, ?)",
                ("tv" if is_tv else "movie", lib, server, req.template_id, req.preset_id or "",
                 _now(), len(req.rating_keys or []), json.dumps(requested_targets(req))))
            run_id = cur.lastrowid
            # Keep the newest KEEP_PER_LIBRARY for this library (NULL-safe compare).
            conn.execute(
                "DELETE FROM batch_runs WHERE media_type = ? AND library_id IS ? AND server_id IS ? "
                "AND id NOT IN (SELECT id FROM batch_runs WHERE media_type = ? AND library_id IS ? "
                "AND server_id IS ? ORDER BY id DESC LIMIT ?)",
                ("tv" if is_tv else "movie", lib, server, "tv" if is_tv else "movie", lib, server,
                 KEEP_PER_LIBRARY))
            return run_id
    except Exception as e:
        logger.warning("[BATCH] Couldn't record the batch run start: %s", e)
        return None


def interrupt_run(run_id: Optional[int]) -> None:
    """The run hit an error: what save_progress() kept stays."""
    if not run_id:
        return
    try:
        with db.get_db() as conn:
            conn.execute("UPDATE batch_runs SET state = 'interrupted', finished_at = ? WHERE id = ?", (_now(), run_id))
    except Exception as e:
        logger.warning("[BATCH] Couldn't mark the batch run as interrupted: %s", e)


# A run that a restart cuts off keeps the titles done so far.
SAVE_EVERY = 5.0
_last_saved: Dict[int, float] = {}


def save_progress(run_id: Optional[int], results: List[Dict], is_tv: bool) -> None:
    """Store the results so far, at most every SAVE_EVERY seconds."""
    if not run_id or time.monotonic() - _last_saved.get(run_id, 0.0) < SAVE_EVERY:
        return
    finish_run(run_id, "running", results, is_tv)
    _last_saved.clear()
    _last_saved[run_id] = time.monotonic()


def finish_run(run_id: Optional[int], state: str, results: List[Dict], is_tv: bool) -> None:
    if not run_id:
        return
    try:
        items = build_items(results, is_tv)
        with db.get_db() as conn:
            row = conn.execute("SELECT targets FROM batch_runs WHERE id = ?", (run_id,)).fetchone()
            c = counts(items, bool(json.loads((row and row["targets"]) or "{}").get("save_locally")))
            conn.execute(
                "UPDATE batch_runs SET state = ?, finished_at = ?, ok = ?, failed = ?, cancelled = ?, "
                "skipped = ?, not_sent = ?, poster_fallback = ?, logo_fallback = ?, items_json = ? WHERE id = ?",
                (state, None if state == "running" else _now(), c["ok"], c["failed"], c["cancelled"], c["skipped"], c["not_sent"],
                 c["poster_fallback"], c["logo_fallback"], json.dumps(items), run_id))
    except Exception as e:
        logger.warning("[BATCH] Couldn't record the batch run summary: %s", e)


def _row(row, with_items: bool) -> Dict[str, Any]:
    d = {k: row[k] for k in _COLUMNS}
    try:
        d["targets"] = json.loads(row["targets"] or "{}")
    except Exception:
        d["targets"] = {}
    if with_items:
        try:
            d["items"] = json.loads(row["items_json"] or "[]")
        except Exception:
            d["items"] = []
    return d


def list_runs(media_type: str, library_id: Optional[str], server_id: Optional[str]) -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM batch_runs WHERE media_type = ? AND library_id IS ? AND server_id IS ? "
            "ORDER BY id DESC LIMIT ?",
            (media_type, library_id, server_id or "plex-1", KEEP_PER_LIBRARY)).fetchall()
    return [_row(r, False) for r in rows]


def get_run(run_id: int) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM batch_runs WHERE id = ?", (run_id,)).fetchone()
    return _row(row, True) if row else None
