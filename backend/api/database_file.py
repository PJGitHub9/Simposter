"""Full database backup and restore (v1.9.58): the whole simposter.db file.

The JSON backup (api/database.py) holds settings, presets and overlays only.
This one is the SQLite file itself: settings plus caches, history, follows,
poster plans and so on. Image files on disk (poster cache, saved posters,
overlay assets, fonts) are not in the database, so a restore never removes
them.

Saved copies are the simposter_*.db.bak files next to the database: one is
made before each upgrade, and one before every restore here, so a restore can
always be undone.
"""
import re
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import database as db
from ..config import logger

router = APIRouter()

_NAME_RE = re.compile(r"^simposter_[A-Za-z0-9._-]+\.db\.bak(\.\d+)?$")
_restore_lock = threading.Lock()


def _dir() -> Path:
    return Path(db.DB_PATH).parent


def _version_key(v: str):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(v or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def _inspect(path: Path) -> Dict[str, Any]:
    """Check a database file: {ok, error, version}. Opens it read only."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    except sqlite3.Error as e:
        return {"ok": False, "error": f"Can't open it as a database: {e}", "version": ""}
    try:
        if (conn.execute("PRAGMA quick_check").fetchone() or [""])[0] != "ok":
            return {"ok": False, "error": "The file is damaged (SQLite quick check failed)", "version": ""}
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"settings", "presets"} <= tables:
            return {"ok": False, "error": "This isn't a Simposter database (no settings or presets)", "version": ""}
        row = conn.execute("SELECT value FROM settings WHERE key = 'app.version'").fetchone()
        return {"ok": True, "error": "", "version": str(row[0]) if row and row[0] else ""}
    except sqlite3.Error as e:
        return {"ok": False, "error": f"Can't read it: {e}", "version": ""}
    finally:
        conn.close()


def _saved_copies() -> List[Dict[str, Any]]:
    out = []
    for p in _dir().glob("simposter_*.db.bak*"):
        if not p.is_file() or not _NAME_RE.match(p.name):
            continue
        st = p.stat()
        out.append({"name": p.name, "size": st.st_size,
                    "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()})
    out.sort(key=lambda x: x["modified"], reverse=True)
    return out


def _saved_path(name: str) -> Path:
    if not _NAME_RE.match(str(name or "")):
        raise HTTPException(status_code=400, detail="Unknown backup name")
    p = _dir() / name
    if not p.is_file():
        raise HTTPException(status_code=404, detail="That backup isn't there any more")
    return p


def _busy() -> Optional[str]:
    """The label of a running background job, if any (a restore waits for it)."""
    try:
        from .activity import _jobs
        for j in _jobs():
            if j.get("state") == "running":
                return j.get("label") or "a background job"
    except Exception:
        pass
    return None


@router.get("/database/files")
def api_database_files():
    """The current database's size and the saved copies next to it."""
    cur = Path(db.DB_PATH)
    return {
        "current": {"size": cur.stat().st_size if cur.exists() else 0, "version": db.get_app_version()},
        "saved": _saved_copies(),
    }


@router.get("/database/download")
def api_database_download(name: Optional[str] = None):
    """Download the current database (a consistent copy) or a saved copy.

    The file holds the API keys and server tokens unmasked, because it's a full
    backup that /database/restore-upload must be able to put back as it was.
    What keeps other websites from reading it is the CORS policy in main.py
    (no wildcard origin), so don't widen that.
    """
    no_store = {"Cache-Control": "no-store"}
    if name:
        p = _saved_path(name)
        return FileResponse(str(p), media_type="application/octet-stream", filename=p.name, headers=no_store)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = Path(tempfile.mkdtemp(prefix="simposter-dl-")) / f"simposter-{stamp}.db"
    src = sqlite3.connect(str(db.DB_PATH), timeout=30)
    try:
        dst = sqlite3.connect(str(tmp))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    from starlette.background import BackgroundTask
    return FileResponse(str(tmp), media_type="application/octet-stream", filename=tmp.name, headers=no_store,
                        background=BackgroundTask(shutil.rmtree, str(tmp.parent), True))


def _restore(path: Path) -> Dict[str, Any]:
    info = _inspect(path)
    if not info["ok"]:
        raise HTTPException(status_code=400, detail=info["error"])
    running = db.get_app_version()
    newer = _version_key(info["version"]), _version_key(running)
    if newer[0] and newer[1] and newer[0] > newer[1]:
        raise HTTPException(status_code=400, detail=(
            f"This backup is from Simposter {info['version']}, newer than this one ({running}). "
            "Update Simposter first, then restore it."))
    busy = _busy()
    if busy:
        raise HTTPException(status_code=409, detail=f"Wait for {busy} to finish, then restore.")
    if not _restore_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A restore is already running")
    try:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        before = db._backup_database(f"before-restore-{stamp}")
        if not before:
            raise HTTPException(status_code=500, detail="Couldn't back up the current database first; nothing was changed")
        src = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            dst = sqlite3.connect(str(db.DB_PATH), timeout=30)
            try:
                src.backup(dst)  # page by page into the live file; safe with WAL
            finally:
                dst.close()
        finally:
            src.close()
        # An older backup gets this version's tables and migrations. The stored
        # version only decides the pre-upgrade backup, already made above.
        if running != "unknown":
            db.set_db_version(running)
        db.init_database()
        _reset_table_flags()
        try:
            from .ui_settings import _read_settings
            _read_settings()
        except Exception as e:
            logger.warning("[DB RESTORE] Restored, but applying settings failed: %s", e)
        try:
            from ..scheduler import shutdown_scheduler, init_scheduler
            shutdown_scheduler()
            init_scheduler()
        except Exception as e:
            logger.warning("[DB RESTORE] Restored, but restarting the scheduler failed: %s", e)
        logger.info("[DB RESTORE] Restored the database from %s (made by %s); the previous one is saved as %s",
                    path.name, info["version"] or "an unknown version", before.name)
        return {"status": "success", "version": info["version"], "saved_as": before.name}
    finally:
        _restore_lock.release()


def _reset_table_flags() -> None:
    """Modules that create their tables once per run remember it; an older
    database may not have those tables, so they're made again now."""
    from .. import custom_posters, remote_files
    custom_posters._tables_ready = False
    remote_files._table_ready = False
    for fn in (custom_posters.ensure_tables, remote_files._ensure_table):
        try:
            fn()
        except Exception as e:
            logger.warning("[DB RESTORE] Couldn't create tables (%s): %s", getattr(fn, "__module__", fn), e)


class RestoreSaved(BaseModel):
    name: str


@router.post("/database/restore-saved")
def api_database_restore_saved(req: RestoreSaved):
    return _restore(_saved_path(req.name))


@router.post("/database/restore-upload")
def api_database_restore_upload(file: UploadFile = File(...)):
    tmpdir = Path(tempfile.mkdtemp(prefix="simposter-restore-", dir=str(_dir())))
    try:
        tmp = tmpdir / "upload.db"
        with tmp.open("wb") as fh:
            shutil.copyfileobj(file.file, fh, 1024 * 1024)
        return _restore(tmp)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
