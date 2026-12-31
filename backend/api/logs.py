import datetime
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Optional, List, Dict, Iterator, Tuple

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import database as db
from ..config import settings, logger, redact_secrets

router = APIRouter()

class LogConfig(BaseModel):
    level: str = "INFO"
    maxSize: int = 20  # MB
    maxBackups: int = 7

_log_config_file = Path(settings.SETTINGS_DIR) / "log_config.json"
_legacy_log_config_file = Path(settings.CONFIG_DIR) / "log_config.json"


def _default_log_config() -> LogConfig:
    """Default log configuration."""
    return LogConfig()


def _load_legacy_log_config() -> Optional[LogConfig]:
    """Load log config from legacy JSON files (settings/ or config/), migrating if found."""
    if not _log_config_file.exists() and _legacy_log_config_file.exists():
        try:
            _log_config_file.parent.mkdir(parents=True, exist_ok=True)
            _legacy_log_config_file.replace(_log_config_file)
        except OSError:
            _log_config_file.write_text(_legacy_log_config_file.read_text(encoding="utf-8"), encoding="utf-8")

    if not _log_config_file.exists():
        return None

    data = json.loads(_log_config_file.read_text(encoding="utf-8"))
    return LogConfig(**data)


def _read_log_config() -> LogConfig:
    """Read log configuration from database, migrating legacy files if needed."""
    try:
        # Prefer database
        db_config = db.get_log_config()
        if db_config:
            return LogConfig(**db_config)

        # Migrate from legacy file, if present
        legacy = _load_legacy_log_config()
        if legacy:
            db.save_log_config(legacy.model_dump())
            try:
                backup_path = _log_config_file.with_suffix(".json.migrated")
                _log_config_file.rename(backup_path)
                logger.info(f"[LOGS] Migrated log_config.json to database, backed up as {backup_path.name}")
            except Exception as rename_err:
                logger.warning(f"[LOGS] Saved legacy log_config.json to DB but could not rename file: {rename_err}")
            return legacy

        # Nothing stored - seed defaults into DB
        defaults = _default_log_config()
        db.save_log_config(defaults.model_dump())
        return defaults
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.exception("Failed to read log config")
        raise HTTPException(status_code=500, detail="Couldn't read the log settings.")

def _list_log_files() -> List[Dict[str, str]]:
    log_dir = Path(settings.LOG_DIR)
    files = []
    if log_dir.exists():
        for f in sorted(log_dir.glob("*.log"), reverse=True):
            try:
                stat = f.stat()
                files.append({
                    "name": f.name,
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                    "current": str(f.resolve()) == str(Path(settings.LOG_FILE).resolve()),
                })
            except OSError:
                continue
    
    # Respect maxBackups setting: only show current log + maxBackups archived logs
    try:
        config = _read_log_config()
        max_backups = config.maxBackups
        # Separate current from archived
        current = [f for f in files if f.get("current")]
        archived = [f for f in files if not f.get("current")]
        # Limit archived logs to maxBackups
        files = current + archived[:max_backups]
    except Exception:
        pass  # If config read fails, show all files
    
    return files


def _resolve_log_path(date: Optional[str]) -> Path:
    """
    Resolve a log file path by date string YYYYMMDD.
    If date is None, return current log file.
    """
    if not date:
        return Path(settings.LOG_FILE)
    # Only YYYYMMDD (v2.2.0): on Windows "..\\x" in the date reached files outside the log folder.
    import re
    if not re.fullmatch(r"\d{8}", str(date)):
        raise FileNotFoundError(f"Log file for {date} not found")
    log_dir = Path(settings.LOG_DIR)
    candidate = log_dir / f"{Path(settings.LOG_FILE).stem}-{date}.log"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Log file for {date} not found")


# ---------------------------------------------------------------------------
# Download (v2.2.0-beta.17): the day being viewed as a .log file, or every kept
# day as one .zip, so a log can be sent from a phone without opening the folder.
# Each line goes through redact_secrets plus a few extra patterns that the log
# writer doesn't catch (keys in JSON/dict text, header lines, URL-encoded
# tokens, the login cookie), and through redact_secrets again at download time
# so a key saved after the line was written is hidden too.
# ---------------------------------------------------------------------------

_SECRET_WORDS = (
    r"x-plex-token|x-emby-token|x-mediabrowser-token|x-api-key|api[_-]?key|apikey|"
    r"access[_-]?token|refresh[_-]?token|client[_-]?secret|webhook[_-]?secret|"
    r"secret|password|passwd|token"
)
# "api_key": "abc", 'token': 'abc' (JSON and Python dict text)
_DL_QUOTED_RE = re.compile(
    rf"(?i)([\"']?\b(?:{_SECRET_WORDS})[\"']?\s*[:=]\s*)([\"'])(?!\*\*\*)[^\"'\r\n]+(\2)"
)
# X-Plex-Token: abc / Authorization: Basic abc (header lines)
_DL_HEADER_RE = re.compile(
    r"(?i)(\b(?:x-plex-token|x-emby-token|x-mediabrowser-token|x-api-key|api-key)\s*:\s*)(?![\"']|\*\*\*)[^\s,;}\]]+"
)
_DL_AUTH_RE = re.compile(r"(?i)(\bauthorization\s*[:=]\s*[\"']?(?:basic|bearer|token|mediabrowser)?\s*)(?!\*\*\*)[^\s\"',;}\]]{6,}")
# X-Plex-Token%3Dabc (a token inside an encoded address)
_DL_ENCODED_RE = re.compile(rf"(?i)((?:{_SECRET_WORDS})%3D)[^&%\s\"'<>]+")
# The login cookie
_DL_COOKIE_RE = re.compile(r"(?i)(simposter_session=)[^;\s\"'<>,]+")


def _redact_for_download(text: str) -> str:
    """Hide secrets in log text before it leaves Simposter as a download."""
    s = redact_secrets(text)
    s = _DL_QUOTED_RE.sub(r"\1\2***\3", s)
    s = _DL_HEADER_RE.sub(r"\1***", s)
    s = _DL_AUTH_RE.sub(r"\1***", s)
    s = _DL_ENCODED_RE.sub(r"\1***", s)
    s = _DL_COOKIE_RE.sub(r"\1***", s)
    return s


def _own_log_files() -> List[Tuple[Path, str]]:
    """Simposter's own log files only: the current one and its dated copies
    (simposter-YYYYMMDD.log) in the log folder, newest first, as (path, YYYYMMDD).
    Respects Max Backups like the day tabs do."""
    current = Path(settings.LOG_FILE).resolve()
    log_dir = Path(settings.LOG_DIR).resolve()
    pat = re.compile(rf"^{re.escape(current.stem)}-(\d{{8}})\.log$")
    out: List[Tuple[Path, str]] = []
    if current.is_file():
        out.append((current, datetime.date.today().strftime("%Y%m%d")))
    dated = []
    if log_dir.is_dir():
        for f in log_dir.iterdir():
            m = pat.match(f.name)
            if m and f.is_file() and not f.is_symlink() and f.resolve().parent == log_dir:
                dated.append((f.resolve(), m.group(1)))
    dated.sort(key=lambda t: t[1], reverse=True)
    try:
        dated = dated[:max(0, int(_read_log_config().maxBackups))]
    except Exception:
        pass
    return out + dated


def _pretty_date(yyyymmdd: str) -> str:
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"


def _redacted_chunks(path: Path, lines_per_chunk: int = 2000) -> Iterator[str]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        batch: List[str] = []
        for line in f:
            batch.append(line)
            if len(batch) >= lines_per_chunk:
                yield _redact_for_download("".join(batch))
                batch = []
        if batch:
            yield _redact_for_download("".join(batch))


def _attachment(filename: str) -> Dict[str, str]:
    return {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }


@router.get("/logs/download")
def download_logs(
    date: Optional[str] = Query(default=None, description="Log date YYYYMMDD; empty for today"),
    all: bool = Query(default=False, description="Every kept day as one .zip"),
):
    """Download a log with secrets hidden. Behind the same login as the rest of /api."""
    files = _own_log_files()
    today = datetime.date.today().strftime("%Y%m%d")

    if all:
        if not files:
            raise HTTPException(status_code=404, detail="There are no log files yet.")
        spool = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
        try:
            with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for path, day in files:
                    name = f"simposter-{_pretty_date(day)}.log"
                    with zf.open(name, "w") as out:
                        for chunk in _redacted_chunks(path):
                            out.write(chunk.encode("utf-8"))
        except Exception:
            spool.close()
            logger.exception("[LOGS] Couldn't build the log download")
            raise HTTPException(status_code=500, detail="Couldn't build the log download.")
        size = spool.tell()
        spool.seek(0)

        def _stream() -> Iterator[bytes]:
            try:
                while True:
                    block = spool.read(64 * 1024)
                    if not block:
                        break
                    yield block
            finally:
                spool.close()

        headers = _attachment(f"simposter-logs-{_pretty_date(today)}.zip")
        headers["Content-Length"] = str(size)
        logger.info("[LOGS] Downloaded %d log file(s) as a zip", len(files))
        return StreamingResponse(_stream(), media_type="application/zip", headers=headers)

    if date and not re.fullmatch(r"\d{8}", str(date)):
        raise HTTPException(status_code=404, detail="No log for that day.")
    if date:
        match = [(p, d) for p, d in files if d == date and p != Path(settings.LOG_FILE).resolve()]
        if not match and date == today:
            match = files[:1] if files and files[0][1] == today else []
    else:
        match = files[:1] if files and files[0][0] == Path(settings.LOG_FILE).resolve() else []
    if not match:
        raise HTTPException(status_code=404, detail="No log for that day.")
    path, day = match[0]
    logger.info("[LOGS] Downloaded the log for %s", _pretty_date(day))
    return StreamingResponse(_redacted_chunks(path), media_type="text/plain; charset=utf-8",
                             headers=_attachment(f"simposter-{_pretty_date(day)}.log"))


@router.get("/log-files")
def list_log_files():
    return {"files": _list_log_files()}


@router.get("/logs/problems")
def get_log_problems(date: Optional[str] = Query(default=None, description="Log date YYYYMMDD")):
    """Warnings and errors in one log file, grouped by kind (backend/log_problems.py)."""
    from ..log_problems import resolve_date, summarize
    try:
        path = _resolve_log_path(resolve_date(date))
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    if not path.exists():
        return {"total": 0, "groups": [], "date": date or "current"}
    try:
        return {**summarize(path), "date": date or "current"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.exception("Failed to read log")
        raise HTTPException(status_code=500, detail="Couldn't read the log.")


@router.get("/logs")
def get_logs(date: Optional[str] = Query(default=None, description="Log date YYYYMMDD"), tail: int = 500):
    try:
        # Build list of candidate files (requested date first, then newest others)
        candidates: List[Path] = []
        try:
            candidates.append(_resolve_log_path(date))
        except FileNotFoundError:
            pass

        if date is None:
            # Add other logs (newest first) to fall back if current is empty
            for entry in _list_log_files():
                p = Path(settings.LOG_DIR) / entry["name"]
                if candidates and p.resolve() == candidates[0].resolve():
                    continue
                candidates.append(p)

        lines: List[str] = []
        used_path: Optional[Path] = None
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                used_path = candidate
                if lines:
                    break
            except Exception:
                continue

        if used_path is None:
            return {"text": "", "date": date or "current"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.exception("Failed to read log")
        raise HTTPException(status_code=500, detail="Couldn't read the log.")

    return {
        "text": "".join(lines[-tail:]),
        "date": date or "current",
        "path": str(used_path),
        "lines": len(lines),
    }


@router.post("/logs/clear")
def clear_logs():
    try:
        # Empty the current log file by truncating it
        current_log = Path(settings.LOG_FILE)
        if current_log.exists():
            current_log.write_text("", encoding="utf-8")

        # Remove rotated/backup log files (not the current one)
        removed = 0
        for entry in _list_log_files():
            if not entry.get("current", False):
                fpath = Path(settings.LOG_DIR) / entry["name"]
                try:
                    fpath.unlink()
                    removed += 1
                except OSError:
                    pass

        logger.info("[LOGS] Cleared current log and removed %d backup files", removed)
        return {"status": "ok", "removed": removed, "cleared_current": True}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't clear the logs.")

@router.get("/log-config")
def get_log_config():
    config = _read_log_config()
    return config.model_dump()

@router.post("/log-config")
def save_log_config(payload: LogConfig):
    try:
        db.save_log_config(payload.model_dump())
        # v2.2.0-beta.32: the Level takes effect at once (it used to be saved only).
        from ..config import apply_log_level
        if not os.environ.get("LOG_LEVEL"):
            applied = apply_log_level(payload.level)
            logger.info("[LOGS] Log level is now %s", applied)
        return payload.model_dump()
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.exception("Failed to save log config")
        raise HTTPException(status_code=500, detail="Couldn't save the log settings.")


# ---------------------------------------------------------------------------
# Debug package (v2.2.0-beta.32): a cleaned copy of the database plus the
# newest logs in one .zip (backend/debug_package.py). Made in the background;
# the Logs page polls the state and then downloads it.
# ---------------------------------------------------------------------------

@router.post("/logs/debug-package")
def start_debug_package():
    from .. import debug_package
    return debug_package.start()


@router.get("/logs/debug-package")
def debug_package_status():
    from .. import debug_package
    return debug_package.status()


@router.get("/logs/debug-package/download")
def download_debug_package():
    from fastapi.responses import FileResponse
    from .. import debug_package
    path = debug_package.ready_file()
    if path is None:
        raise HTTPException(status_code=404, detail="Make the debug package first.")
    logger.info("[LOGS] Downloaded the debug package %s", path.name)
    return FileResponse(str(path), media_type="application/zip", filename=path.name,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
