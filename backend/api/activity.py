"""What Simposter is doing in the background, in one list (v1.9.32).

The app's activity tray polls GET /api/activity on every page, so a MediUX
import, a Kometa YML import or a Batch Edit started on one page stays visible
on any other. Each job's own status store is read as it is; nothing here
starts or stops anything.

A job is listed while it runs, and for a short while after it ends (DONE_KEEP
seconds) so the tray can show how it went. Status stores that keep no finish
time get one here, when this endpoint first sees them stopped after running.
"""
import threading
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter

router = APIRouter()

DONE_KEEP = 30.0
_seen_running: Dict[str, float] = {}   # job id -> last time seen running
_finished: Dict[str, float] = {}       # job id -> when it was first seen stopped
_lock = threading.Lock()


def _job(job_id: str, kind: str, label: str, running: bool, done: int = 0, total: int = 0,
         current: str = "", summary: str = "", error: str = "") -> Optional[Dict[str, Any]]:
    """One entry, or None when the job is neither running nor recently ended."""
    now = time.time()
    with _lock:
        if running:
            _seen_running[job_id] = now
            _finished.pop(job_id, None)
        elif job_id in _seen_running:
            _finished.setdefault(job_id, now)
            if now - _finished[job_id] > DONE_KEEP:
                _seen_running.pop(job_id, None)
                _finished.pop(job_id, None)
                return None
        else:
            return None
    state = "running" if running else ("error" if error else "done")
    return {"id": job_id, "kind": kind, "label": label, "state": state, "done": int(done or 0),
            "total": int(total or 0), "current": current or "", "summary": summary or "", "error": error or ""}


def _server_label(server_id: str) -> str:
    try:
        from ..media_server import get_server_label
        return get_server_label(server_id)
    except Exception:
        return server_id


def _jobs() -> List[Dict[str, Any]]:
    out: List[Optional[Dict[str, Any]]] = []

    def add(fn):
        try:
            r = fn()
            if isinstance(r, list):
                out.extend(r)
            else:
                out.append(r)
        except Exception:
            pass  # one broken status store never hides the rest

    def batch_edit():
        from .batch import batch_status, batch_status_lock
        with batch_status_lock:
            s = dict(batch_status)
        running = s.get("state") == "running"
        return _job("batch", "batch", "Batch Edit", running, s.get("processed"), s.get("total"),
                    s.get("current_movie") or "",
                    "Stopped" if s.get("state") == "cancelled" else (s.get("summary") or ""),
                    s.get("error") or ("" if s.get("state") != "error" else "failed"))

    def mediux_batch():
        from .mediux_follow import _batch_state, batch_finish_line, batch_now_line
        s = dict(_batch_state)
        summary = s.get("summary") or {}
        return _job("mediux-batch", "mediux", s.get("label") or "MediUX import", bool(s.get("running")),
                    s.get("done"), s.get("total"), batch_now_line(s, position=False) if s.get("running") else "",
                    batch_finish_line(s), summary.get("error") or "")

    def title_cards():
        from .. import title_cards as tc
        s = tc.job_status()
        res = s.get("result") or {}
        text = f"{res.get('sent', 0)} sent" if res else ""
        err = "; ".join(res.get("errors") or [])[:200] if res and not res.get("sent") else ""
        waiting = len(s.get("queued") or [])
        label = (s.get("label") or "Title cards") + (f" (+{waiting} queued)" if waiting else "")
        return _job("title-cards", "mediux", label, bool(s.get("running")),
                    s.get("done"), s.get("total"), "", text, err)

    def poster_import():
        from .. import custom_posters as cp
        s = cp.get_status()
        running = s.get("state") == "running"
        label = s.get("label") or "Import"
        return _job("poster-import", "import", f"Poster Import: {label}" if label != "Import" else "Poster Import",
                    running, s.get("processed"), s.get("total"), s.get("current") or "", s.get("summary") or "",
                    s.get("error") or "")

    def overlay_refresh():
        from ..overlay_refresh import run_status, run_status_lock, find_group
        with run_status_lock:
            items = {k: dict(v) for k, v in run_status.items()}
        jobs = []
        for gid, s in items.items():
            if s.get("state") not in ("running", "done", "error"):
                continue
            name = (find_group(gid) or {}).get("name") or gid
            verb = {"check": "checking", "remove": "removing overlays"}.get(s.get("mode") or "", "")
            summary = ", ".join(f"{s[k]} {k}" for k in ("updated", "changed", "removed", "failed") if s.get(k))
            jobs.append(_job(f"overlay-refresh:{gid}", "overlay", f"Overlay Refresh: {name}" + (f" ({verb})" if verb else ""),
                             s.get("state") == "running", s.get("processed"), s.get("total"), s.get("current") or "",
                             summary, s.get("error") or ""))
        return jobs

    def mirror():
        from .media_mirror import mirror_status, mirror_status_lock
        with mirror_status_lock:
            items = {k: dict(v) for k, v in mirror_status.items()}
        jobs = []
        for key, s in items.items():
            if s.get("state") not in ("running", "done", "error"):
                continue
            server_id = key.split(":", 1)[0]
            jobs.append(_job(f"mirror:{key}", "mirror", f"Media Mirror from {_server_label(server_id)}",
                             s.get("state") == "running", s.get("processed"), s.get("total"),
                             s.get("current") or "", "", s.get("error") or ""))
        return jobs

    def boxset_scan():
        from .. import mediux_boxset
        s = mediux_boxset.scan_status()
        return _job("boxset-scan", "mediux", "Looking for MediUX boxsets", bool(s.get("running")),
                    s.get("done"), s.get("total"), "",
                    f"{s.get('found', 0)} found" if not s.get("running") else "", s.get("error") or "")

    def follow_check():
        from .. import mediux_follow as mf
        return _job("follow-check", "mediux", "MediUX follow check", bool(getattr(mf, "check_running", False)))

    def mediux_first():
        from .. import mediux_first as mx
        title = getattr(mx, "current_title", "")
        return _job("mediux-first", "mediux", "MediUX", bool(title), current=title or "")

    def overlay_first_draw():
        from .. import overlay_only
        s = overlay_only.first_draw_status()
        return _job("overlay-first-draw", "overlay", "Drawing overlays on your posters", s["running"],
                    s["done"], s["total"], s["current"], f"{s['done']} done")

    def library_scan():
        # The library scan (Plex and Jellyfin/Emby share one status, movies.scan_status).
        from .movies import scan_status
        st = dict(scan_status)
        running = st.get("state") == "running"
        if not running and st.get("finished_at"):
            # A short scan can end between two polls: still show it as just finished.
            try:
                from datetime import datetime
                ended = datetime.fromisoformat(str(st["finished_at"])).timestamp()
                if time.time() - ended < DONE_KEEP:
                    with _lock:
                        if "library-scan" not in _seen_running:
                            _seen_running["library-scan"] = ended
                            _finished["library-scan"] = ended
            except (TypeError, ValueError):
                pass
        return _job("library-scan", "scan", "Library scan", running, st.get("processed"), st.get("total"),
                    st.get("current") or "", "Done" if st.get("state") == "done" else "",
                    str(st.get("error") or "") if st.get("state") == "error" else "")

    for fn in (library_scan, batch_edit, mediux_batch, title_cards, poster_import, overlay_refresh, mirror, boxset_scan,
               follow_check, mediux_first, overlay_first_draw):
        add(fn)
    return [j for j in out if j]


@router.post("/activity/overlay-first-draw/stop")
def api_stop_first_draw():
    """Stop drawing overlays on the posters still waiting; they stay as they are."""
    from .. import overlay_only
    return {"stopped": overlay_only.stop_first_draw()}


@router.get("/activity")
def api_activity():
    """{jobs: [{id, kind, label, state: running|done|error, done, total, current, summary, error}]}"""
    jobs = _jobs()
    return {"jobs": jobs, "running": sum(1 for j in jobs if j["state"] == "running")}
