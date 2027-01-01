# backend/database.py
"""SQLite database for storing application settings and presets."""
import json
import logging
import re
import sqlite3
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from contextlib import contextmanager

from . import run_cache as _run_cache  # v2.2.0-beta.33: lookups memoized during an Overlay Refresh run


def _invalidates_run_cache(fn):
    """v2.2.0-beta.33: a write to settings, presets or overlays; a running
    Overlay Refresh reads them again (backend/run_cache.py)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        finally:
            _run_cache.invalidate()
    return wrapper

# Get logger without importing from config to avoid circular imports
logger = logging.getLogger("simposter")

# Determine DB path without importing settings
def _get_db_path():
    """Get database path without circular import."""
    settings_dir = os.environ.get("SETTINGS_DIR")
    if not settings_dir:
        # Get the repo root (parent of backend/)
        backend_dir = Path(__file__).parent
        repo_root = backend_dir.parent

        config_dir = os.environ.get("CONFIG_DIR")
        if config_dir:
            config_path = Path(config_dir)
            # Make absolute if relative
            if not config_path.is_absolute():
                config_path = repo_root / config_path
        else:
            config_path = repo_root / "config"

        settings_dir = str(config_path / "settings")

    return Path(settings_dir) / "simposter.db"

DB_PATH = _get_db_path()


# v2.2.0-beta.33: how long a connection waits for another one's lock. Used as
# sqlite3.connect(timeout=...), which sets SQLite's busy handler as the file is
# opened, so even the first statement waits this long (it was 10 s, and the log's
# "database is locked" failures came exactly 10 s apart).
DB_TIMEOUT_SECONDS = 30.0


def _configure_conn(conn: sqlite3.Connection):
    """Set safe defaults for concurrency on SQLite."""
    # v2.2.0-beta.33: busy_timeout first, so nothing below runs without it.
    # journal_mode=WAL is no longer set here: it is stored in the database file
    # itself, so init_database() sets it once (_enable_wal). Running it on every
    # connection needed the file's lock and could fail with "database is locked".
    conn.execute("PRAGMA busy_timeout=30000;")  # 30s wait if locked
    conn.execute("PRAGMA synchronous=NORMAL;")
    # v2.2.0: the -wal file shrinks back to at most 64 MB after a checkpoint, instead
    # of staying at its biggest size after a large scan or refresh.
    conn.execute("PRAGMA journal_size_limit=67108864;")
    conn.row_factory = sqlite3.Row


def connect_other(path: Any, timeout: float = DB_TIMEOUT_SECONDS, **kwargs) -> sqlite3.Connection:
    """v2.2.0-beta.33: sqlite3.connect() for the modules that open their own
    connection (list_sources, config, auth, cleanup): the same 30 s wait as
    get_db(), set before their first statement."""
    conn = sqlite3.connect(str(path), timeout=timeout, **kwargs)
    conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)};")
    return conn


def _enable_wal(conn: sqlite3.Connection) -> None:
    """v2.2.0-beta.33: WAL is a setting of the database file and stays on once
    set, so it is set here once at startup (and after a restore) instead of on
    every connection."""
    try:
        mode = conn.execute("PRAGMA journal_mode=WAL;").fetchone()
        if mode and str(mode[0]).lower() != "wal":
            logger.warning("[DB] Couldn't switch the database to WAL mode (it is %s)", mode[0])
    except sqlite3.Error as e:
        logger.warning("[DB] Couldn't switch the database to WAL mode: %s", e)


# v2.2.0-beta.33: one idle connection kept open for the life of the process. Queries
# still open their own connection each time (no connection reuse); this one only
# keeps the WAL open. Without it, every time the last connection closed SQLite
# checkpointed and reset the WAL, and the next connection had to rebuild the
# shared index under an exclusive lock, which collided with other threads.
_wal_keeper: Optional[sqlite3.Connection] = None
_wal_keeper_lock = threading.Lock()


def _close_wal_keeper() -> None:
    global _wal_keeper
    with _wal_keeper_lock:
        if _wal_keeper is not None:
            try:
                _wal_keeper.close()
            except sqlite3.Error:
                pass
            _wal_keeper = None


def _open_wal_keeper() -> None:
    """Open (or reopen, for the current DB_PATH) the idle connection. It runs
    one read so the WAL is open, then sits idle in autocommit mode: it holds no
    lock and never blocks a checkpoint."""
    global _wal_keeper
    _close_wal_keeper()
    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=DB_TIMEOUT_SECONDS, check_same_thread=False,
                               isolation_level=None)
        conn.execute("PRAGMA busy_timeout=30000;")
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.Error as e:
        logger.debug("[DB] Couldn't keep an idle connection open: %s", e)
        return
    with _wal_keeper_lock:
        _wal_keeper = conn


# v2.2.0-beta.33: a get_db() block that keeps a write transaction open longer
# than this logs a WARNING naming its caller. While it is open every other write
# waits; at 30 s they fail with "database is locked" (seen at 11:05 in pj's log,
# with nothing saying which code held it).
SLOW_WRITE_SECONDS = 2.0


def _caller_summary(limit: int = 3) -> str:
    """'file.py:123 func < file.py:45 func' for the code that holds the
    connection: this module's connection plumbing and contextlib are skipped.
    Only called when a write was slow, so its cost doesn't matter."""
    import sys
    plumbing = {"get_db", "commit", "rollback", "close", "_note_write", "_end_write", "execute",
                "executemany", "executescript", "__exit__", "__enter__"}
    out = []
    f = sys._getframe(1)
    while f is not None and len(out) < limit:
        name = f.f_code.co_filename
        if not (name.endswith("contextlib.py")
                or (name == __file__ and f.f_code.co_name in plumbing)):
            out.append(f"{Path(name).name}:{f.f_lineno} {f.f_code.co_name}")
        f = f.f_back
    return " < ".join(out) or "unknown"


class _TimedCursor(sqlite3.Cursor):
    """A cursor that tells its connection when a statement started a write."""

    def execute(self, *args, **kwargs):
        cur = super().execute(*args, **kwargs)
        self.connection._note_write()
        return cur

    def executemany(self, *args, **kwargs):
        cur = super().executemany(*args, **kwargs)
        self.connection._note_write()
        return cur

    def executescript(self, *args, **kwargs):
        cur = super().executescript(*args, **kwargs)
        self.connection._note_write()
        return cur


class _TimedConnection(sqlite3.Connection):
    """get_db()'s connection (v2.2.0-beta.33). Works exactly like a normal one;
    it also notes when a write transaction starts (Python's sqlite3 begins one
    before the first INSERT/UPDATE/DELETE) and, when the transaction ends, logs
    a WARNING if it was open longer than SLOW_WRITE_SECONDS."""

    _write_started: Optional[float] = None

    def cursor(self, factory=_TimedCursor):
        return super().cursor(factory)

    def execute(self, *args, **kwargs):
        return self.cursor().execute(*args, **kwargs)

    def executemany(self, *args, **kwargs):
        return self.cursor().executemany(*args, **kwargs)

    def executescript(self, *args, **kwargs):
        return self.cursor().executescript(*args, **kwargs)

    def _note_write(self) -> None:
        if self.in_transaction:
            if self._write_started is None:
                self._write_started = time.monotonic()
        elif self._write_started is not None:
            self._end_write()  # ended by a COMMIT/ROLLBACK statement

    def _end_write(self) -> None:
        started, self._write_started = self._write_started, None
        if started is None:
            return
        held = time.monotonic() - started
        if held > SLOW_WRITE_SECONDS:
            logger.warning("[DB] A write transaction was held open for %.1fs, blocking other writes: %s",
                           held, _caller_summary())

    def commit(self):
        try:
            super().commit()
        finally:
            self._end_write()

    def rollback(self):
        try:
            super().rollback()
        finally:
            self._end_write()


def get_performance_int(key: str, default: int) -> int:
    """A positive int from the saved performance settings (e.g. tmdbRateLimit).

    Reads the settings table only. The API clients call this before every request;
    `_read_settings()` would also re-apply runtime settings, which re-resolves the
    Plex library names with a request to Plex each time.
    """
    try:
        value = int(((get_ui_settings() or {}).get("performance") or {}).get(key, default))
        return value if value > 0 else default
    except Exception:
        return default


def get_db_version() -> Optional[str]:
    """Get the current database version."""
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = 'app.version'")
            row = cursor.fetchone()
            if row:
                return row["value"]
    except sqlite3.Error as e:
        # Table might not exist yet during initial setup
        logger.debug("Could not read app version from database: %s", e)
    return None


def _backup_database(db_version: str) -> Optional[Path]:
    """
    Create a versioned backup of the current database before migrations.
    Output file example: simposter_v1.4.3.db.bak
    Uses SQLite's backup API rather than a file copy: the database runs in WAL
    mode, so a plain copy of the main file can miss writes still in -wal.
    Returns the backup path, or None if nothing was written.
    """
    db_file = Path(DB_PATH)
    if not db_file.exists():
        logger.info("[DB] Skip backup: database file does not exist yet")
        return None

    safe_version = (db_version or "unknown").replace(" ", "_")
    backup_name = f"simposter_{safe_version}.db.bak"
    backup_path = db_file.parent / backup_name

    # Avoid overwriting an existing backup: append numeric suffix if needed
    if backup_path.exists():
        idx = 1
        while True:
            candidate = db_file.parent / f"{backup_name}.{idx}"
            if not candidate.exists():
                backup_path = candidate
                break
            idx += 1

    try:
        src = sqlite3.connect(str(db_file), timeout=30.0)
        try:
            dst = sqlite3.connect(str(backup_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        logger.info("[DB] Backed up database to %s", backup_path)
        return backup_path
    except Exception as e:
        logger.warning("[DB] SQLite backup failed (%s), copying the file instead", e)
    try:
        shutil.copy2(db_file, backup_path)
        logger.info("[DB] Backed up database (file copy) to %s", backup_path)
        return backup_path
    except Exception as e:
        logger.warning("[DB] Failed to back up database before migration: %s", e)
        return None


def set_db_version(version: str) -> None:
    """Set the database version."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO settings (key, value, category, updated_at)
            VALUES ('app.version', ?, 'app', CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
        """, (version,))
    logger.info(f"[DB] Set database version to {version}")


def _detect_app_version() -> Optional[str]:
    """The running app's version: frontend/src/version.ts in a source
    checkout, else build-info.json written into the Docker image at build time
    (the image only has the built frontend, not version.ts). None if neither
    is found."""
    root = Path(__file__).parent.parent
    try:
        version_file = root / "frontend" / "src" / "version.ts"
        if version_file.exists():
            # Parse: export const APP_VERSION = 'v1.4.4'
            m = re.search(r"APP_VERSION\s*=\s*['\"]([^'\"]+)['\"]", version_file.read_text(encoding="utf-8"))
            if m:
                return m.group(1)
    except Exception as e:
        logger.warning(f"[DB] Could not read app version from version.ts: {e}")
    try:
        build_info = root / "build-info.json"
        if build_info.exists():
            version = (json.loads(build_info.read_text(encoding="utf-8")) or {}).get("app_version")
            if version and version != "unknown":
                return str(version)
    except Exception as e:
        logger.warning(f"[DB] Could not read app version from build-info.json: {e}")
    return None


def get_app_version() -> str:
    """The running app's version, or "unknown" if it can't be found."""
    return _detect_app_version() or "unknown"


def _backup_before_upgrade() -> None:
    """Back up the database when the app version changed since the last
    start, BEFORE init_database() runs any migration, so the backup is the
    real pre-upgrade copy. Reads the stored version with a plain connection
    (the settings table may not exist yet on a very old database).

    Docker images before v1.8.25 always stored "v1.0.0" (get_app_version()
    only read version.ts, which the image doesn't contain), so the first
    upgrade from such an image is backed up as simposter_v1.0.0.db.bak."""
    current = _detect_app_version()
    db_file = Path(DB_PATH)
    if not current or not db_file.exists():
        return
    stored = None
    try:
        conn = sqlite3.connect(str(db_file), timeout=30.0)
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'app.version'").fetchone()
            stored = row[0] if row else None
        finally:
            conn.close()
    except sqlite3.Error:
        stored = None  # no settings table yet: a pre-settings database
    if stored == current:
        return
    logger.info("[DB] Upgrading from %s to %s, backing up the database first", stored or "an unknown version", current)
    if _backup_database(stored or "pre-upgrade"):
        prune_upgrade_backups()


UPGRADE_BACKUPS_KEPT = 5


def prune_upgrade_backups(keep: int = UPGRADE_BACKUPS_KEPT) -> List[Path]:
    """v2.2.0: keep the newest `keep` copies made before an upgrade and delete the
    older ones (each is a full, uncompressed copy of the database, and a test build
    upgrades several times a day). Copies made before a restore
    (simposter_before-restore-*.db.bak) are never deleted here. Returns what was deleted."""
    import re as _re
    folder = Path(DB_PATH).parent
    pat = _re.compile(r"^simposter_[A-Za-z0-9._-]+\.db\.bak(\.\d+)?$")
    copies = []
    for f in folder.glob("simposter_*.db.bak*"):
        if not pat.match(f.name) or f.name.startswith("simposter_before-restore-"):
            continue
        try:
            copies.append((f.stat().st_mtime, f))
        except OSError:
            continue
    copies.sort(key=lambda t: t[0], reverse=True)
    removed = []
    for _, f in copies[max(0, keep):]:
        try:
            size = f.stat().st_size
            f.unlink()
            removed.append(f)
            logger.info("[DB] Deleted an old upgrade backup %s (%.0f MB); the newest %d are kept",
                        f.name, size / 1e6, keep)
        except OSError as e:
            logger.warning("[DB] Couldn't delete old upgrade backup %s: %s", f.name, e)
    return removed


def check_and_update_version() -> None:
    """
    Check the database version against the current app version.
    Log version changes and update the database version.
    This allows future migration logic based on version differences.
    """
    current_app_version = _detect_app_version()
    if not current_app_version:
        logger.warning("[DB] Could not determine the app version; the database version wasn't updated")
        return
    db_version = get_db_version()

    if db_version is None:
        logger.info(f"[DB] New database - setting initial version to {current_app_version}")
        set_db_version(current_app_version)
    elif db_version != current_app_version:
        # The backup was taken by _backup_before_upgrade() before migrations ran.
        logger.info(f"[DB] Version change detected: {db_version} -> {current_app_version}")
        set_db_version(current_app_version)
    else:
        logger.debug(f"[DB] Database version {db_version} matches app version")


def _name_plex_libraries(cursor) -> int:
    """Plex libraries saved without a name (by an artwork plan, before
    v2.3.0-beta.13) get their library group's. Returns how many."""
    def _load(key):
        row = cursor.execute("SELECT value FROM settings WHERE key = ? LIMIT 1", (key,)).fetchone()
        try:
            val = json.loads(row[0]) if row and row[0] else []
        except (json.JSONDecodeError, TypeError):
            val = []
        return val if isinstance(val, list) else []

    named = 0
    groups = [g for g in _load("libraryGroups") if isinstance(g, dict)]
    for key, media_type in (("plex.libraryMappings", "movie"), ("plex.tvShowLibraryMappings", "tv")):
        mappings = _load(key)
        before = named
        for m in mappings:
            if not isinstance(m, dict) or not m.get("id") or m.get("displayName") or m.get("title"):
                continue
            for g in groups:
                mem = next((x for x in g.get("members") or [] if isinstance(x, dict) and x.get("serverId") == "plex-1"
                            and str(x.get("libraryId")) == str(m["id"])), None)
                if g.get("mediaType") == media_type and mem and (g.get("name") or mem.get("libraryName")):
                    m["title"] = mem.get("libraryName") or g["name"]
                    m["displayName"] = g.get("name") or mem["libraryName"]
                    named += 1
                    break
        if named > before:
            cursor.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(mappings), key))
    return named


def _migrate_ignore_labels_to_modes(cursor) -> List[str]:
    """Move webhookIgnoreLabels from each Plex library mapping into Leave alone
    rules on its LibraryGroup. Returns the ids of the groups that changed."""
    def _load(key, default):
        row = cursor.execute("SELECT value FROM settings WHERE key = ? LIMIT 1", (key,)).fetchone()
        if not row or not row[0]:
            return default
        try:
            val = json.loads(row[0])
        except (json.JSONDecodeError, TypeError):
            return default
        return val if isinstance(val, type(default)) else default

    groups = _load("libraryGroups", [])
    touched: List[str] = []
    changed_keys: Dict[str, list] = {}
    groups_changed = False

    for setting_key, media_type in (("plex.libraryMappings", "movie"), ("plex.tvShowLibraryMappings", "tv")):
        mappings = _load(setting_key, [])
        mappings_changed = False
        for m in mappings:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            labels = [str(l).strip() for l in (m.get("webhookIgnoreLabels") or []) if str(l).strip()]
            if not labels:
                continue
            lib_id = str(m["id"])
            group = next((g for g in groups if isinstance(g, dict) and g.get("mediaType") == media_type and any(
                isinstance(mem, dict) and mem.get("serverId") == "plex-1" and str(mem.get("libraryId")) == lib_id
                for mem in (g.get("members") or []))), None)
            if group is None:
                name = m.get("displayName") or m.get("title") or lib_id
                group = {
                    "id": f"group-{media_type}-{lib_id}",
                    "name": name,
                    "mediaType": media_type,
                    "members": [{"serverId": "plex-1", "libraryId": lib_id, "libraryName": name}],
                    "autoGenerateEnabled": bool(m.get("autoGenerateEnabled", False)),
                    "autoGeneratePresetId": m.get("autoGeneratePresetId"),
                    "autoGenerateTemplateId": m.get("autoGenerateTemplateId"),
                    "labelsToRemove": [],
                }
                groups.append(group)
            rules = group.get("posterModeRules")
            if not isinstance(rules, list):
                rules = []
            for label in labels:
                if not any(isinstance(r, dict) and r.get("source") == "plex_label"
                           and str(r.get("value", "")).lower() == label.lower() for r in rules):
                    rules.append({"source": "plex_label", "value": label, "mode": "leave_alone"})
            group["posterModeRules"] = rules
            groups_changed = True
            if group["id"] not in touched:
                touched.append(group["id"])
            m["webhookIgnoreLabels"] = []
            mappings_changed = True
        if mappings_changed:
            changed_keys[setting_key] = mappings

    if groups_changed:
        cursor.execute("""
            INSERT INTO settings (key, value, category) VALUES ('libraryGroups', ?, NULL)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (json.dumps(groups),))
    for key, mappings in changed_keys.items():
        cursor.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(mappings), key))
    if touched:
        logger.info("[DB] Moved Plex ignore labels into poster-mode rules for %d group(s)", len(touched))
    return touched


def _evaluate_groups_async(group_ids: List[str]) -> None:
    """Evaluate poster-mode rules for these groups in a background thread."""
    def _run():
        try:
            from . import poster_mode  # lazy: poster_mode imports this module
            for gid in group_ids:
                try:
                    poster_mode.evaluate_group(gid)
                except Exception as e:
                    logger.warning("[DB] Poster-mode evaluation failed for %s: %s", gid, e)
        except Exception as e:
            logger.warning("[DB] Poster-mode evaluation could not start: %s", e)
    threading.Thread(target=_run, daemon=True, name="poster-mode-migration").start()


def init_database():
    """Initialize the database with required tables."""
    import time
    
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Back up before any migration below touches an older database.
    _backup_before_upgrade()

    # Retry logic for database lock
    max_retries = 5
    retry_delay = 1.0
    
    for attempt in range(max_retries):
        try:
            # v2.2.0-beta.33: the old idle connection (an earlier call, or a
            # restore) is closed first so the WAL switch below has the file to itself.
            _close_wal_keeper()
            conn = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
            _configure_conn(conn)
            _enable_wal(conn)
            cursor = conn.cursor()
            break
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                logger.warning(f"[DB] Database locked, retrying in {retry_delay}s (attempt {attempt + 1}/{max_retries})...")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                raise

    try:
        # Check if old ui_settings table exists (needs migration)
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ui_settings'")
        has_old_table = cursor.fetchone() is not None

        # Check if new settings table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='settings'")
        has_new_table = cursor.fetchone() is not None

        if has_old_table and not has_new_table:
            logger.info("[DB] Migrating from old ui_settings table to normalized settings table...")
            # Get old settings
            cursor.execute("SELECT settings_json FROM ui_settings WHERE id = 1")
            row = cursor.fetchone()
            if row:
                settings_data = json.loads(row["settings_json"])

                # Create new settings table
                cursor.execute("""
                    CREATE TABLE settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL,
                        category TEXT,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Migrate data
                for key, value in settings_data.items():
                    if isinstance(value, dict):
                        category = key
                        for sub_key, sub_value in value.items():
                            full_key = f"{category}.{sub_key}"
                            if isinstance(sub_value, (dict, list)):
                                str_value = json.dumps(sub_value)
                            elif isinstance(sub_value, bool):
                                str_value = 'true' if sub_value else 'false'
                            else:
                                str_value = str(sub_value)
                            cursor.execute("""
                                INSERT INTO settings (key, value, category, updated_at)
                                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                            """, (full_key, str_value, category))
                    else:
                        if isinstance(value, (dict, list)):
                            str_value = json.dumps(value)
                        elif isinstance(value, bool):
                            str_value = 'true' if value else 'false'
                        else:
                            str_value = str(value)
                        cursor.execute("""
                            INSERT INTO settings (key, value, category, updated_at)
                            VALUES (?, ?, NULL, CURRENT_TIMESTAMP)
                        """, (key, str_value))

                # Drop old table
                cursor.execute("DROP TABLE ui_settings")
                logger.info("[DB] Migration complete - dropped old ui_settings table")

        # Settings table - normalized key-value storage
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                category TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create index on category for faster lookups
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_settings_category
            ON settings(category)
        """)

        # Presets table - stores preset configurations per template
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS presets (
                id TEXT PRIMARY KEY,
                template_id TEXT NOT NULL,
                name TEXT NOT NULL,
                options_json TEXT NOT NULL,
                season_options_json TEXT NOT NULL DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(template_id, id)
            )
        """)

        # Ensure season_options_json exists for older databases
        cursor.execute("PRAGMA table_info(presets)")
        cols = [row[1] for row in cursor.fetchall()]
        if "season_options_json" not in cols:
            cursor.execute("ALTER TABLE presets ADD COLUMN season_options_json TEXT NOT NULL DEFAULT '{}' ")

        # Backfill/normalize season_options_json:
        # - Empty (newly created column, or a preset with no season customization yet) →
        #   seed it with the standard season-default overrides, stored as a sparse diff
        #   against options_json (not a full clone) — see resolve_season_options()/
        #   diff_season_options() above, which every consumer merges through.
        # - Already populated → normalize to a diff against options_json. This is a one-time
        #   bloat cleanup for presets saved before v1.6.32, which stored a full duplicate of
        #   every field (~45 keys) instead of just the ~8 that actually differ. Diffing an
        #   already-sparse value is a no-op, so this is safe to run on every startup.
        cursor.execute("""
            SELECT id, options_json, season_options_json
            FROM presets
        """)
        rows = cursor.fetchall()
        for row in rows:
            try:
                season_raw = row["season_options_json"] if "season_options_json" in row.keys() else None
                base_opts = json.loads(row["options_json"]) if row["options_json"] else {}

                is_empty = not season_raw or season_raw.strip() in ("", "{}", "null", "NULL")

                if is_empty:
                    season_defaults = {
                        "logo_mode": "none",
                        "poster_filter": "textless",
                        "text_overlay_enabled": True,
                        "custom_text": "{season}",
                        "font_family": "Arial",
                        "font_size": 150,
                        "shadow_enabled": False,
                        "shadow_blur": 0,
                        "letter_spacing": 1,
                        "position_y": 0.85,
                        **SEASON_DEFAULT_TEXT_BOX,
                    }
                    season_diff = diff_season_options(base_opts, season_defaults)
                    cursor.execute(
                        "UPDATE presets SET season_options_json = ? WHERE id = ?",
                        (json.dumps(season_diff), row["id"]),
                    )
                else:
                    # User has custom season options — normalize storage to a diff against the
                    # base options without changing effective behavior (resolve_season_options()
                    # reconstructs the same values from a diff or a full copy identically).
                    season_opts = json.loads(season_raw)
                    season_diff = diff_season_options(base_opts, season_opts)
                    if season_diff != season_opts:
                        cursor.execute(
                            "UPDATE presets SET season_options_json = ? WHERE id = ?",
                            (json.dumps(season_diff), row["id"]),
                        )
            except Exception as backfill_err:
                logger.warning("[DB] Failed to backfill season_options_json for design %s: %s", row["id"], backfill_err)

        # One-time migrations that must never re-run. Not stored in the settings
        # table: every settings save rebuilds that table from UISettings (Quirk #60).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS applied_migrations (
                name TEXT PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for mig_name, mig_fn in (
            ("text_box_split", split_text_box_options),
            ("text_box_always", always_text_box_options),
        ):
            if cursor.execute(
                "SELECT 1 FROM applied_migrations WHERE name = ?", (mig_name,)
            ).fetchone():
                continue
            migrated = 0
            for row in cursor.execute(
                "SELECT id, options_json, season_options_json FROM presets WHERE template_id = 'uniformlogo'"
            ).fetchall():
                try:
                    base = json.loads(row["options_json"] or "{}")
                    season = json.loads(row["season_options_json"] or "{}")
                    new_base, new_season = mig_fn(base, season)
                    if new_base != base or new_season != season:
                        cursor.execute(
                            "UPDATE presets SET options_json = ?, season_options_json = ? WHERE id = ?",
                            (json.dumps(new_base), json.dumps(new_season), row["id"]),
                        )
                        migrated += 1
                except Exception as mig_err:
                    logger.warning("[DB] %s failed for design %s: %s", mig_name, row["id"], mig_err)
            cursor.execute("INSERT INTO applied_migrations (name) VALUES (?)", (mig_name,))
            logger.info("[DB] Migration %s updated %d preset(s)", mig_name, migrated)

        # Overlay rating sources default to the media server now (Quirk #210).
        # The old defaults (MDBList's IMDb / Rotten Tomatoes) were saved on every
        # Settings save, so they can't be told apart from a real choice; switch
        # them only where there's no MDBList key, where MDBList was never used.
        if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'rating_source_server'").fetchone():
            key_row = cursor.execute("SELECT value FROM settings WHERE key = 'mdblist.apiKey'").fetchone()
            if not (key_row and str(key_row[0] or "").strip()):
                for skey, old in (("mdblist.audienceRatingSource", "imdb"), ("mdblist.criticRatingSource", "tomatoes")):
                    cursor.execute("UPDATE settings SET value = 'server' WHERE key = ? AND value = ?", (skey, old))
            cursor.execute("INSERT INTO applied_migrations (name) VALUES ('rating_source_server')")

        # MediUX joins the image source order. Untouched/absent order -> the new
        # default; any other stored order keeps its order with "mediux" appended.
        if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'api_order_mediux'").fetchone():
            row = cursor.execute("SELECT value FROM settings WHERE key = 'apiOrder'").fetchone()
            order = None
            if row and row[0]:
                try:
                    order = json.loads(row[0])
                except (ValueError, TypeError):
                    order = None
            if not isinstance(order, list) or order == ["tmdb", "fanart", "tvdb"]:
                result = ["tmdb", "tvdb", "fanart", "mediux"]
            else:
                result = order + ([] if "mediux" in order else ["mediux"])
            cursor.execute(
                "INSERT OR REPLACE INTO settings (key, value, category) VALUES ('apiOrder', ?, NULL)",
                (json.dumps(result),),
            )
            cursor.execute("INSERT INTO applied_migrations (name) VALUES ('api_order_mediux')")

        # v2.1.21: a "keep the server's poster, add overlays" rule can now pick
        # its own overlay preset. Before, that rule had no overlay picker, so an
        # overlay preset left on it from an earlier MediUX choice did nothing.
        # Clear those so no title draws differently after the update.
        if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'overlay_only_rule_preset_v1'").fetchone():
            cleared = 0
            row = cursor.execute("SELECT value FROM settings WHERE key = 'libraryGroups'").fetchone()
            try:
                groups = json.loads(row[0]) if row and row[0] else []
            except (ValueError, TypeError):
                groups = []
            if isinstance(groups, list):
                for g in groups:
                    for r in (g.get("posterModeRules") or []) if isinstance(g, dict) else []:
                        if isinstance(r, dict) and r.get("mode") == "overlay_only" and (r.get("overlayPresetId") or r.get("overlayTemplateId")):
                            r["overlayPresetId"] = None
                            r["overlayTemplateId"] = None
                            cleared += 1
                if cleared:
                    cursor.execute("UPDATE settings SET value = ? WHERE key = 'libraryGroups'", (json.dumps(groups),))
                    logger.info("[DB] Cleared an unused overlay design on %d server-poster rule(s)", cleared)
            cursor.execute("INSERT INTO applied_migrations (name) VALUES ('overlay_only_rule_preset_v1')")

        # Create indexes for better query performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_presets_template
            ON presets(template_id)
        """)

        # Cache table for Plex movies (metadata + labels/poster/tmdb)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS movie_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                poster_url TEXT,
                logo_url TEXT,
                art_url TEXT,
                square_art_url TEXT,
                labels_json TEXT DEFAULT '[]',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            )
        """)
        # Migration: ensure library_id column exists before creating indexes that depend on it
        cursor.execute("PRAGMA table_info(movie_cache)")
        cols = [row["name"] for row in cursor.fetchall()]
        if "library_id" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN library_id TEXT DEFAULT 'default'")
        if "tvdb_id" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN tvdb_id INTEGER")
        if "video_resolution" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN video_resolution TEXT")
        if "audio_codec" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN audio_codec TEXT")
        if "audio_channels" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN audio_channels TEXT")
        if "video_codec" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN video_codec TEXT")
        if "audio_language" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN audio_language TEXT")
        if "edition" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN edition TEXT")
        if "logo_url" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN logo_url TEXT")
            logger.info("[DB] Added 'logo_url' column to movie_cache")
        if "art_url" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN art_url TEXT")
            logger.info("[DB] Added 'art_url' column to movie_cache")
        if "square_art_url" not in cols:
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN square_art_url TEXT")
            logger.info("[DB] Added 'square_art_url' column to movie_cache")
        if "file_paths_json" not in cols:
            # Media file path(s), filled by scans; used by overlay file-name conditions.
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN file_paths_json TEXT")
            logger.info("[DB] Added 'file_paths_json' column to movie_cache")
        if "server_id" not in cols:
            # Which configured media server (see the mediaServers setting) this
            # cached row came from -- 'plex-1' for every existing row, since this
            # app was Plex-only before this column existed. Not yet a composite
            # PK with rating_key: a real collision between a Plex rating_key and
            # a Jellyfin/Emby item GUID is not realistic (completely different ID
            # formats), so this stays a plain indexed column rather than forcing
            # a destructive SQLite table-rebuild migration for a risk that isn't
            # real. See CLAUDE.md Quirk #57.
            cursor.execute("ALTER TABLE movie_cache ADD COLUMN server_id TEXT NOT NULL DEFAULT 'plex-1'")
            logger.info("[DB] Added 'server_id' column to movie_cache")

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_updated
            ON movie_cache(updated_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_title
            ON movie_cache(title)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_library
            ON movie_cache(library_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_tmdb
            ON movie_cache(tmdb_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_composite
            ON movie_cache(library_id, rating_key)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_movie_cache_server
            ON movie_cache(server_id, rating_key)
        """)

        # Cache table for Plex TV shows (metadata + labels/poster/tmdb + seasons)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tv_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                poster_url TEXT,
                logo_url TEXT,
                art_url TEXT,
                square_art_url TEXT,
                labels_json TEXT DEFAULT '[]',
                seasons_json TEXT DEFAULT '[]',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            )
        """)
        cursor.execute("PRAGMA table_info(tv_cache)")
        tv_cols = [row["name"] for row in cursor.fetchall()]
        if "library_id" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN library_id TEXT DEFAULT 'default'")
        if "seasons_json" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN seasons_json TEXT DEFAULT '[]'")
        if "tvdb_id" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN tvdb_id INTEGER")
        if "video_resolution" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN video_resolution TEXT")
        if "audio_codec" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN audio_codec TEXT")
        if "audio_channels" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN audio_channels TEXT")
        if "video_codec" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN video_codec TEXT")
        if "audio_language" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN audio_language TEXT")
        if "edition" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN edition TEXT")
        if "logo_url" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN logo_url TEXT")
            logger.info("[DB] Added 'logo_url' column to tv_cache")
        if "art_url" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN art_url TEXT")
            logger.info("[DB] Added 'art_url' column to tv_cache")
        if "square_art_url" not in tv_cols:
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN square_art_url TEXT")
            logger.info("[DB] Added 'square_art_url' column to tv_cache")
        if "file_paths_json" not in tv_cols:
            # Show folder path(s), filled by scans; used by overlay file-name conditions.
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN file_paths_json TEXT")
            logger.info("[DB] Added 'file_paths_json' column to tv_cache")
        if "server_id" not in tv_cols:
            # See the matching movie_cache 'server_id' migration comment above --
            # same reasoning, same default, same non-PK design (CLAUDE.md Quirk #57).
            cursor.execute("ALTER TABLE tv_cache ADD COLUMN server_id TEXT NOT NULL DEFAULT 'plex-1'")
            logger.info("[DB] Added 'server_id' column to tv_cache")

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_updated
            ON tv_cache(updated_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_title
            ON tv_cache(title)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_library
            ON tv_cache(library_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_tmdb
            ON tv_cache(tmdb_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_tvdb
            ON tv_cache(tvdb_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_composite
            ON tv_cache(library_id, rating_key)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tv_cache_server
            ON tv_cache(server_id, rating_key)
        """)

        # Cache table for Plex collections
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS collection_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                poster_url TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            )
        """)
        cursor.execute("PRAGMA table_info(collection_cache)")
        coll_cols = [row["name"] for row in cursor.fetchall()]
        if "library_id" not in coll_cols:
            cursor.execute("ALTER TABLE collection_cache ADD COLUMN library_id TEXT DEFAULT 'default'")
        if "tmdb_collection_id" not in coll_cols:
            # Resolved once via a title search against TMDb's /search/collection
            # (Plex collections carry no TMDb ID of their own) and cached here so
            # opening the Simposter Creator for the same collection again doesn't
            # repeat that search — see get_collection_tmdb_id()/set_collection_tmdb_id().
            cursor.execute("ALTER TABLE collection_cache ADD COLUMN tmdb_collection_id INTEGER")
        if "server_id" not in coll_cols:
            # See the matching movie_cache 'server_id' migration comment (CLAUDE.md Quirk #57).
            cursor.execute("ALTER TABLE collection_cache ADD COLUMN server_id TEXT NOT NULL DEFAULT 'plex-1'")
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_collection_cache_updated
            ON collection_cache(updated_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_collection_cache_title
            ON collection_cache(title)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_collection_cache_library
            ON collection_cache(library_id)
        """)

        # Label cache tables for Plex labels
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS label_cache (
                rating_key TEXT PRIMARY KEY,
                labels TEXT, -- JSON array of label names
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tv_label_cache (
                rating_key TEXT PRIMARY KEY,
                labels TEXT, -- JSON array of label names
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Poster history table - track poster actions (local save / send to Plex)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rating_key TEXT NOT NULL,
                library_id TEXT,
                title TEXT,
                year INTEGER,
                template_id TEXT,
                preset_id TEXT,
                action TEXT NOT NULL, -- saved_local | sent_to_plex
                save_path TEXT,
                source TEXT DEFAULT 'manual', -- manual | batch | auto
                poster_fallback_used INTEGER DEFAULT 0, -- 0/1 boolean
                poster_fallback_template TEXT,
                poster_fallback_preset TEXT,
                logo_fallback_used INTEGER DEFAULT 0, -- 0/1 boolean
                logo_fallback_template TEXT,
                logo_fallback_preset TEXT,
                thumbnail_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_poster_history_rating
            ON poster_history(rating_key)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_poster_history_library
            ON poster_history(library_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_poster_history_created
            ON poster_history(created_at DESC)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_poster_history_template_preset
            ON poster_history(template_id, preset_id)
        """)

        # Migration: add source column to poster_history if it doesn't exist
        cursor.execute("PRAGMA table_info(poster_history)")
        history_cols = [row["name"] for row in cursor.fetchall()]
        if "source" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN source TEXT DEFAULT 'manual'")
            logger.info("[DB] Added 'source' column to poster_history table")

        # Migration: add fallback tracking columns if they don't exist
        if "poster_fallback_used" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN poster_fallback_used INTEGER DEFAULT 0")
            logger.info("[DB] Added 'poster_fallback_used' column to poster_history table")
        if "poster_fallback_template" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN poster_fallback_template TEXT")
            logger.info("[DB] Added 'poster_fallback_template' column to poster_history table")
        if "poster_fallback_preset" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN poster_fallback_preset TEXT")
            logger.info("[DB] Added 'poster_fallback_preset' column to poster_history table")
        if "logo_fallback_used" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN logo_fallback_used INTEGER DEFAULT 0")
            logger.info("[DB] Added 'logo_fallback_used' column to poster_history table")
        if "logo_fallback_template" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN logo_fallback_template TEXT")
            logger.info("[DB] Added 'logo_fallback_template' column to poster_history table")
        if "logo_fallback_preset" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN logo_fallback_preset TEXT")
            logger.info("[DB] Added 'logo_fallback_preset' column to poster_history table")
        if "thumbnail_path" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN thumbnail_path TEXT")
            logger.info("[DB] Added 'thumbnail_path' column to poster_history table")
        if "card_previews" not in history_cols:
            # v2.2.0-beta.28: {"total": N, "cards": [{"code": "S01E01", "file": "card_….jpg"}]}
            cursor.execute("ALTER TABLE poster_history ADD COLUMN card_previews TEXT")
            logger.info("[DB] Added 'card_previews' column to poster_history table")
        if "status" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN status TEXT DEFAULT 'success'")
            logger.info("[DB] Added 'status' column to poster_history table")
        if "error_message" not in history_cols:
            cursor.execute("ALTER TABLE poster_history ADD COLUMN error_message TEXT")
            logger.info("[DB] Added 'error_message' column to poster_history table")
        if "server_id" not in history_cols:
            # See the matching movie_cache 'server_id' migration comment (CLAUDE.md Quirk #57).
            cursor.execute("ALTER TABLE poster_history ADD COLUMN server_id TEXT NOT NULL DEFAULT 'plex-1'")
            logger.info("[DB] Added 'server_id' column to poster_history table")
        if "detail" not in history_cols:
            # v1.9.64: a line of detail, e.g. "10 title cards from tallinex".
            cursor.execute("ALTER TABLE poster_history ADD COLUMN detail TEXT")
            logger.info("[DB] Added 'detail' column to poster_history table")

        # Migration: Consolidate 'default' and 'universal' templates into 'uniformlogo'
        # Convert logo_scale/logo_offset to bounding box zones
        try:
            # Check if any presets use 'default' or 'universal' template_id
            cursor.execute("""
                SELECT COUNT(*) as count FROM presets
                WHERE template_id IN ('default', 'universal')
            """)
            presets_to_migrate = cursor.fetchone()["count"]

            if presets_to_migrate > 0:
                logger.info(f"[DB] Migrating {presets_to_migrate} designs from 'default'/'universal' to 'uniformlogo'")

                # Get all presets that need migration
                cursor.execute("""
                    SELECT id, template_id, options_json, season_options_json FROM presets
                    WHERE template_id IN ('default', 'universal')
                """)
                presets = cursor.fetchall()

                for preset in presets:
                    preset_id = preset["id"]
                    old_template_id = preset["template_id"]
                    options = json.loads(preset["options_json"])
                    season_options_raw = preset["season_options_json"] if "season_options_json" in preset.keys() else "{}"
                    season_options = json.loads(season_options_raw) if season_options_raw else {}

                    # Convert logo_scale/logo_offset to uniform_logo bounding box if they exist
                    # Canvas width is 2000px for the standard poster
                    if "logo_scale" in options and "uniform_logo_max_w" not in options:
                        logo_scale = float(options.get("logo_scale", 0.45))
                        options["uniform_logo_max_w"] = int(logo_scale * 2000)
                        logger.debug(f"[DB] Converted logo_scale {logo_scale} -> uniform_logo_max_w {options['uniform_logo_max_w']} for design {preset_id}")

                    if "logo_offset" in options and "uniform_logo_offset_y" not in options:
                        options["uniform_logo_offset_y"] = float(options.get("logo_offset", 0.78))
                        logger.debug(f"[DB] Converted logo_offset -> uniform_logo_offset_y for design {preset_id}")

                    # Set defaults for uniform_logo if not present
                    if "uniform_logo_max_h" not in options:
                        options["uniform_logo_max_h"] = 300  # Default height
                    if "uniform_logo_offset_x" not in options:
                        options["uniform_logo_offset_x"] = 0.5  # Centered

                    # Do the same for season_options if it has logo positioning
                    if season_options:
                        if "logo_scale" in season_options and "uniform_logo_max_w" not in season_options:
                            logo_scale = float(season_options.get("logo_scale", 0.45))
                            season_options["uniform_logo_max_w"] = int(logo_scale * 2000)

                        if "logo_offset" in season_options and "uniform_logo_offset_y" not in season_options:
                            season_options["uniform_logo_offset_y"] = float(season_options.get("logo_offset", 0.78))

                        if "uniform_logo_max_h" not in season_options:
                            season_options["uniform_logo_max_h"] = 300
                        if "uniform_logo_offset_x" not in season_options:
                            season_options["uniform_logo_offset_x"] = 0.5

                    # Update preset with new template_id and converted options
                    cursor.execute("""
                        UPDATE presets
                        SET template_id = 'uniformlogo',
                            options_json = ?,
                            season_options_json = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (json.dumps(options), json.dumps(season_options), preset_id))

                    logger.debug(f"[DB] Migrated design '{preset_id}' from '{old_template_id}' to 'uniformlogo'")

                logger.info(f"[DB] Successfully migrated {presets_to_migrate} designs to 'uniformlogo'")

            # Migrate poster_history template references
            cursor.execute("""
                SELECT COUNT(*) as count FROM poster_history
                WHERE template_id IN ('default', 'universal')
                   OR poster_fallback_template IN ('default', 'universal')
                   OR logo_fallback_template IN ('default', 'universal')
            """)
            history_to_migrate = cursor.fetchone()["count"]

            if history_to_migrate > 0:
                logger.info(f"[DB] Migrating {history_to_migrate} poster_history entries to use 'uniformlogo'")

                # Update main template_id
                cursor.execute("""
                    UPDATE poster_history
                    SET template_id = 'uniformlogo'
                    WHERE template_id IN ('default', 'universal')
                """)

                # Update fallback template references
                cursor.execute("""
                    UPDATE poster_history
                    SET poster_fallback_template = 'uniformlogo'
                    WHERE poster_fallback_template IN ('default', 'universal')
                """)

                cursor.execute("""
                    UPDATE poster_history
                    SET logo_fallback_template = 'uniformlogo'
                    WHERE logo_fallback_template IN ('default', 'universal')
                """)

                logger.info(f"[DB] Successfully migrated {history_to_migrate} poster_history entries")

            # Migrate fallback template references inside ALL preset options_json / season_options_json
            # A preset with template_id='uniformlogo' can still have fallbackPosterTemplate='default' in its options
            cursor.execute("SELECT id, options_json, season_options_json FROM presets")
            all_presets = cursor.fetchall()
            fallback_keys = ["fallbackPosterTemplate", "fallbackLogoTemplate"]
            migrated_fallback_count = 0

            for preset in all_presets:
                preset_id = preset["id"]
                changed = False

                opts = json.loads(preset["options_json"])
                for key in fallback_keys:
                    if opts.get(key) in ("default", "universal"):
                        opts[key] = "uniformlogo"
                        changed = True

                season_raw = preset["season_options_json"] if "season_options_json" in preset.keys() else "{}"
                season_opts = json.loads(season_raw) if season_raw else {}
                for key in fallback_keys:
                    if season_opts.get(key) in ("default", "universal"):
                        season_opts[key] = "uniformlogo"
                        changed = True

                if changed:
                    cursor.execute("""
                        UPDATE presets SET options_json = ?, season_options_json = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (json.dumps(opts), json.dumps(season_opts), preset_id))
                    migrated_fallback_count += 1

            if migrated_fallback_count > 0:
                logger.info(f"[DB] Migrated fallback template references in {migrated_fallback_count} designs")

        except Exception as migration_err:
            logger.warning(f"[DB] Template consolidation migration failed (non-critical): {migration_err}")

        # Overlay configuration tables
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_configs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                elements_json TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_assets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_type TEXT,
                width INTEGER,
                height INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Migration: add overlay_config_id column to presets if it doesn't exist
        cursor.execute("PRAGMA table_info(presets)")
        preset_cols = [row["name"] for row in cursor.fetchall()]
        if "overlay_config_id" not in preset_cols:
            cursor.execute("ALTER TABLE presets ADD COLUMN overlay_config_id TEXT")
            logger.info("[DB] Added 'overlay_config_id' column to designs table")

        # Migration: add streaming_region column to overlay_configs if it doesn't exist
        cursor.execute("PRAGMA table_info(overlay_configs)")
        overlay_cols = [row["name"] for row in cursor.fetchall()]
        if "streaming_region" not in overlay_cols:
            cursor.execute("ALTER TABLE overlay_configs ADD COLUMN streaming_region TEXT DEFAULT 'US'")
            logger.info("[DB] Added 'streaming_region' column to overlay_configs table")
        # Conditions for the whole overlay (all must pass for any of its layers to draw).
        if "conditions_json" not in overlay_cols:
            cursor.execute("ALTER TABLE overlay_configs ADD COLUMN conditions_json TEXT")
            logger.info("[DB] Added 'conditions_json' column to overlay_configs table")
        # Free-text notes / credits for the overlay (e.g. who made the original).
        if "notes" not in overlay_cols:
            cursor.execute("ALTER TABLE overlay_configs ADD COLUMN notes TEXT")
            logger.info("[DB] Added 'notes' column to overlay_configs table")
        # v1.9.128: what the overlay is made for ("card": a 16:9 title card; NULL: a poster).
        # Only the editor's preview shape; rendering doesn't read it.
        if "shape" not in overlay_cols:
            cursor.execute("ALTER TABLE overlay_configs ADD COLUMN shape TEXT")
            logger.info("[DB] Added 'shape' column to overlay_configs table")

        # Live Kometa files: overlay YAMLs on disk that are re-imported when they change.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS live_kometa_files (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                name TEXT,
                library_type TEXT NOT NULL DEFAULT 'movie',
                config_id TEXT,
                interval_hours REAL NOT NULL DEFAULT 6,
                enabled INTEGER NOT NULL DEFAULT 1,
                refresh_posters INTEGER NOT NULL DEFAULT 1,
                last_hash TEXT,
                last_checked_at TEXT,
                last_changed_at TEXT,
                last_status TEXT,
                last_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        lk_cols = {r[1] for r in cursor.execute("PRAGMA table_info(live_kometa_files)").fetchall()}
        if "require_approval" not in lk_cols:
            # Ask before applying a changed file (mainly for files from a link someone else edits).
            cursor.execute("ALTER TABLE live_kometa_files ADD COLUMN require_approval INTEGER NOT NULL DEFAULT 0")
        if "pending_hash" not in lk_cols:
            cursor.execute("ALTER TABLE live_kometa_files ADD COLUMN pending_hash TEXT")

        # Streaming provider cache — stores TMDb watch/providers results per item
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS streaming_provider_cache (
                tmdb_id     TEXT NOT NULL,
                media_type  TEXT NOT NULL,
                region      TEXT NOT NULL DEFAULT 'US',
                providers_json TEXT DEFAULT '[]',
                fetched_at  INTEGER,
                PRIMARY KEY (tmdb_id, media_type, region)
            )
        """)

        # Create indexes for overlay tables
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_overlay_configs_name
            ON overlay_configs(name)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_overlay_assets_name
            ON overlay_assets(name)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_presets_overlay_config
            ON presets(overlay_config_id)
        """)

        # Poster retry queue — tracks items that didn't meet ideal template conditions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_retry_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rating_key TEXT NOT NULL UNIQUE,
                media_type TEXT NOT NULL DEFAULT 'movie',
                library_id TEXT,
                template_id TEXT NOT NULL,
                preset_id TEXT NOT NULL,
                title TEXT,
                reason TEXT,
                first_queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_attempted_at TIMESTAMP,
                retry_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending'
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_retry_queue_status
            ON poster_retry_queue(status)
        """)
        cursor.execute("PRAGMA table_info(poster_retry_queue)")
        retry_cols = [row["name"] for row in cursor.fetchall()]
        if "server_id" not in retry_cols:
            # See the matching movie_cache 'server_id' migration comment (CLAUDE.md Quirk #57).
            cursor.execute("ALTER TABLE poster_retry_queue ADD COLUMN server_id TEXT NOT NULL DEFAULT 'plex-1'")
            logger.info("[DB] Added 'server_id' column to poster_retry_queue")
        # MediUX creator ranking (Quirk #250): the creator wait and what was last sent.
        if "from_plan" not in retry_cols:
            # v2.3.0-beta.4: 1 when queued with the design of its own plan (follows a later change of it).
            cursor.execute("ALTER TABLE poster_retry_queue ADD COLUMN from_plan INTEGER NOT NULL DEFAULT 0")
        if "creator_wait" not in retry_cols:
            cursor.execute("ALTER TABLE poster_retry_queue ADD COLUMN creator_wait INTEGER NOT NULL DEFAULT 0")
        if "sent_creator" not in retry_cols:
            cursor.execute("ALTER TABLE poster_retry_queue ADD COLUMN sent_creator TEXT")
        if "sent_source" not in retry_cols:
            cursor.execute("ALTER TABLE poster_retry_queue ADD COLUMN sent_source TEXT")

        # One-time cleanup for DBs created before "abandoned" retry items were deleted
        # outright instead of just marked -- see scheduler.py's _run_poster_retry(). A
        # stale abandoned row's title commonly reappears under a brand-new rating_key
        # (delete-then-re-add in Plex, see CLAUDE.md Quirk #41), which made the History
        # → Retry Queue view show what looked like the same item twice. Idempotent (a
        # no-op once these rows are gone), safe to run every startup.
        cursor.execute("DELETE FROM poster_retry_queue WHERE status = 'abandoned'")

        # Batch Edit run summaries (backend/batch_runs.py, Quirk #253). Also turns
        # runs a restart cut short into 'interrupted'.
        from . import batch_runs as _batch_runs
        _batch_runs.init_table(cursor)

        # MediUX following (backend/mediux_follow.py, Simposter v2). Rows are
        # group-wide, so purge_server_cache() leaves them alone.
        from . import mediux_follow as _mediux_follow
        _mediux_follow.init_table(cursor)
        from . import mediux_boxset as _mediux_boxset
        _mediux_boxset.init_table(cursor)

        # Tracks the last time each TMDb ID was confirmed present in the Plex library,
        # independent of Plex's own rating_key (which changes on a Radarr/Sonarr re-grab
        # or similar). Upserted on every scan for every currently-present item with a
        # known tmdb_id -- deliberately NOT touched when a poster is sent (that's a
        # separate concern, see save_render_cache_by_tmdb() in config.py). This is what
        # lets the "reuseCachedPosterDays" grace period mean "days since this title
        # actually disappeared from the library," not "days since we last rendered its
        # poster" -- a movie that's sat untouched for a year shouldn't lose its reuse
        # eligibility just because nobody's regenerated its poster recently.
        # season_index defaults to -1 (not NULL) for a movie or a TV series-level poster --
        # SQLite's PRIMARY KEY/UNIQUE constraints treat every NULL as distinct from every
        # other NULL, so a nullable PK column here would silently let duplicate "no season"
        # rows pile up per tmdb_id instead of the upsert correctly updating one row.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tmdb_last_seen (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (media_type, tmdb_id, season_index)
            )
        """)

        # Poster API cache index (backend/poster_api_store.py owns the files in
        # config/cache/poster_api/). source: rendered | pinned | library. season_index
        # is -1 for "no season" (NOT NULL so the composite PK upserts correctly).
        # Timestamps are CURRENT_TIMESTAMP (UTC), like the other tables.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_api_cache (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                preset_key TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL,
                file_path TEXT NOT NULL,
                title TEXT,
                preset_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_served_at TIMESTAMP,
                hits INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (media_type, tmdb_id, season_index, preset_key, source)
            )
        """)
        # Served-from-library requests used to get a row here; they now only go
        # into poster_api_requests (the file belongs to the library, not the API).
        cursor.execute("DELETE FROM poster_api_cache WHERE source = 'library'")

        # Poster API request history (Poster API page -> Recent requests). result:
        # library | pinned | rendered (cached render) | generated (rendered for this
        # request) | redirect (sent to the TMDb poster) | not_found | bad_key.
        # Trimmed to the newest POSTER_API_REQUESTS_KEEP rows on insert.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_api_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                media_type TEXT,
                tmdb_id INTEGER,
                season_index INTEGER,
                preset TEXT,
                group_id TEXT,
                result TEXT NOT NULL,
                title TEXT,
                duration_ms INTEGER
            )
        """)

        # Media Mirror change detection: a sha256 of the RAW source image bytes
        # last successfully copied to each target item, per asset type. A run
        # compares the freshly-downloaded source bytes' hash against this and
        # skips the (expensive) re-encode + upload when nothing changed. Keyed
        # by target_rating_key too, so a target item that gets re-created under
        # a new id is always copied again.
        # Overlay only (backend/overlay_only.py): hash of the poster last sent
        # to each server copy, so an identical re-render isn't uploaded again.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_only_hashes (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mirror_sync_state (
                source_server_id TEXT NOT NULL,
                source_rating_key TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                target_server_id TEXT NOT NULL,
                target_rating_key TEXT NOT NULL,
                source_hash TEXT NOT NULL,
                synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (source_server_id, source_rating_key, asset_type, target_server_id)
            )
        """)

        # Overlay refresh (Quirk #166): what was rendered for each sent poster
        # that had overlays, so a scheduled check can tell when an item's
        # overlay would now come out differently (new resolution, rating,
        # list membership, edited overlay config) and re-render it from the
        # same source art. season_index -1 = not a season.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_state (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                media_type TEXT NOT NULL,
                library_id TEXT,
                tmdb_id INTEGER,
                title TEXT,
                year INTEGER,
                meta_rating_key TEXT,
                template_id TEXT NOT NULL,
                preset_id TEXT,
                background_url TEXT,
                logo_url TEXT,
                options_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                signature TEXT NOT NULL,
                is_collection INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key, season_index)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_overlay_state_library ON overlay_state(server_id, library_id)")
        # A tracked poster whose item disappeared (404) is parked here instead
        # of being forgotten, so it can be re-attached when the title comes
        # back under a new id (Plex rating key / Jellyfin item id). See
        # overlay_refresh.restore_parked().
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_state_parked (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                library_id TEXT,
                row_json TEXT NOT NULL,
                parked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key, season_index)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS overlay_refresh_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                group_id TEXT,
                server_id TEXT,
                rating_key TEXT,
                season_index INTEGER,
                title TEXT,
                status TEXT NOT NULL,
                detail TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_overlay_refresh_log_group ON overlay_refresh_log(group_id, created_at)")

        # A collection poster sent to Jellyfin/Emby from the editor used to be
        # tracked as a movie with the collection's TMDb id, so every Overlay
        # Refresh asked TMDb for /movie/<collection id> and got a 404. Mark
        # such rows as collections and drop the id. Cheap; a no-op once fixed.
        try:
            cursor.execute("""
                UPDATE overlay_state SET is_collection = 1, tmdb_id = NULL
                WHERE (tmdb_id IS NOT NULL OR is_collection = 0)
                  AND (rating_key IN (SELECT rating_key FROM collection_cache)
                       OR meta_rating_key IN (SELECT rating_key FROM collection_cache))
            """)
        except Exception as e:
            logger.debug("[DB] overlay_state collection fix-up skipped: %s", e)

        # Poster drift detection: a small fingerprint of the last poster
        # Simposter sent to each item, compared when a scan re-downloads a
        # poster that changed on the server (backend/poster_drift.py).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_fingerprints (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                asset_type TEXT NOT NULL DEFAULT 'poster',
                fingerprint TEXT NOT NULL,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                drift_detected_at TIMESTAMP,
                drift_score REAL,
                drift_action TEXT,
                PRIMARY KEY (server_id, rating_key, asset_type)
            )
        """)
        # v1.8.13: logos and backdrops are tracked too. A table from v1.8.11/12
        # has no asset_type and a (server_id, rating_key) key, so rebuild it once.
        cursor.execute("PRAGMA table_info(poster_fingerprints)")
        if "asset_type" not in [r[1] for r in cursor.fetchall()]:
            cursor.execute("ALTER TABLE poster_fingerprints RENAME TO poster_fingerprints_old")
            cursor.execute("""
                CREATE TABLE poster_fingerprints (
                    server_id TEXT NOT NULL,
                    rating_key TEXT NOT NULL,
                    asset_type TEXT NOT NULL DEFAULT 'poster',
                    fingerprint TEXT NOT NULL,
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    drift_detected_at TIMESTAMP,
                    drift_score REAL,
                    drift_action TEXT,
                    PRIMARY KEY (server_id, rating_key, asset_type)
                )
            """)
            cursor.execute("""
                INSERT INTO poster_fingerprints (server_id, rating_key, asset_type, fingerprint, sent_at,
                                                 drift_detected_at, drift_score, drift_action)
                SELECT server_id, rating_key, 'poster', fingerprint, sent_at, drift_detected_at, drift_score, drift_action
                FROM poster_fingerprints_old
            """)
            cursor.execute("DROP TABLE poster_fingerprints_old")
            logger.info("[DB] poster_fingerprints now tracks logos and backdrops too")

        # Jellyfin/Emby scans: the item's Etag (an MD5 of its DateLastSaved)
        # from the last scan that fetched its details, so an unchanged item's
        # metadata/logo/backdrop aren't requested again (api/media_server.py).
        # Season-level media info (best episode per season), for overlays on
        # season posters; a season has no file of its own. Keyed by the
        # season's own id on its server; show_rating_key lets a re-scan replace
        # a show's seasons.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS season_media_info (
                rating_key TEXT PRIMARY KEY,
                server_id TEXT NOT NULL DEFAULT 'plex-1',
                show_rating_key TEXT,
                video_resolution TEXT,
                video_codec TEXT,
                audio_codec TEXT,
                audio_channels TEXT,
                audio_language TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Poster modes (backend/poster_mode.py): per library group + title, whether
        # Simposter makes the poster (full), only adds overlays to a clean copy
        # (overlay_only) or leaves it alone (leave_alone). manual_mode is set by
        # the user, rule_mode/rule_reason by rules; manual wins.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_modes (
                group_id TEXT NOT NULL,
                media_type TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                manual_mode TEXT,
                rule_mode TEXT,
                rule_reason TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (group_id, media_type, id_type, item_id)
            )
        """)
        # "Lost its rule" heads-up (poster_mode.warning_text()).
        cursor.execute("PRAGMA table_info(poster_modes)")
        _pm_cols = {r[1] for r in cursor.fetchall()}
        # set_by (v2.2.0): who set a hand-set plan (editor, list, import, wizard, poster_import, fix).
        for _col in ("lost_mode", "lost_reason", "lost_at", "tag_mode", "tag_reason", "set_by"):
            if _col not in _pm_cols:
                cursor.execute(f"ALTER TABLE poster_modes ADD COLUMN {_col} TEXT")
        # v1.9.121: every rule a title matches, so their pieces stack (poster_mode.py).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS poster_rule_hits (
                group_id TEXT NOT NULL,
                media_type TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                hits TEXT NOT NULL,
                PRIMARY KEY (group_id, media_type, id_type, item_id)
            )
        """)
        # Radarr/Sonarr tags (backend/arr_client.py), read for poster mode rules.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS arr_tags (
                instance_id TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                PRIMARY KEY (instance_id, id_type, item_id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS arr_tag_sync (
                instance_id TEXT PRIMARY KEY,
                synced_at REAL,
                attempted_at REAL,
                error TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS arr_id_map (
                tmdb_id TEXT PRIMARY KEY,
                tvdb_id TEXT,
                checked_at REAL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS media_server_item_etags (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                etag TEXT NOT NULL,
                PRIMARY KEY (server_id, rating_key)
            )
        """)
        # Ratings the media servers have (Plex audienceRating/rating, Jellyfin
        # CommunityRating/CriticRating), 0-10, filled by scans (server_ratings.py).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS server_ratings (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                server_type TEXT NOT NULL,
                media_type TEXT NOT NULL,
                tmdb_id INTEGER,
                audience_rating REAL,
                critic_rating REAL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_server_ratings_tmdb ON server_ratings(media_type, tmdb_id)")

        # MDBList caches (overlay ratings and list membership). item_ratings is
        # keyed by "movie:tmdb:603"-style keys; data_json holds the normalized
        # ratings, or {} when MDBList had nothing (so misses aren't refetched
        # every render). list_cache holds the tmdb ids on an MDBList list.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS item_ratings (
                cache_key TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                fetched_at REAL NOT NULL
            )
        """)
        # v2.2.0-beta.33: TMDb answers kept across runs and restarts (tmdb_client):
        # show details and settled seasons for up to a day, and "TMDb has no such
        # season/show" (status 404, body NULL) so it isn't asked again on every
        # card. body is zlib-compressed JSON. See tmdb_client._db_ttl.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tmdb_cache (
                path TEXT PRIMARY KEY,
                status INTEGER NOT NULL,
                body BLOB,
                fetched_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS list_cache (
                list_url TEXT PRIMARY KEY,
                title TEXT,
                movie_ids_json TEXT NOT NULL,
                show_ids_json TEXT NOT NULL,
                fetched_at REAL NOT NULL
            )
        """)

        # Maintainerr snapshot (backend/maintainerr_data.py): one row per item per
        # collection, replaced as a whole on every successful sync.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS maintainerr_items (
                media_type TEXT NOT NULL,
                media_server_id TEXT NOT NULL,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                collection_id INTEGER,
                collection_name TEXT,
                arr_action INTEGER,
                deletion_date TEXT NOT NULL,
                media_server_type TEXT
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_maintainerr_items_key ON maintainerr_items(media_server_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_maintainerr_items_tmdb ON maintainerr_items(tmdb_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_maintainerr_items_tvdb ON maintainerr_items(tvdb_id)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS maintainerr_sync (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fetched_at REAL,
                last_error TEXT,
                last_attempt_at REAL
            )
        """)
        for _tbl, _col, _type in (("maintainerr_items", "media_server_type", "TEXT"),
                                  ("maintainerr_sync", "last_attempt_at", "REAL")):
            if _col not in [r[1] for r in cursor.execute(f"PRAGMA table_info({_tbl})").fetchall()]:
                cursor.execute(f"ALTER TABLE {_tbl} ADD COLUMN {_col} {_type}")

        # Seerr snapshot (backend/seerr_data.py): one row per request, replaced
        # as a whole on every successful sync.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seerr_requests (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                requested_by TEXT NOT NULL,
                requested_at TEXT,
                request_status INTEGER,
                is_4k INTEGER,
                media_status INTEGER,
                approved_by TEXT,
                avatar TEXT,
                seasons TEXT,
                season_status TEXT
            )
        """)
        # v1.9.115: requested seasons ("1,2,3") and each season's Seerr status ({"1": 5}).
        _srr_cols = {r[1] for r in cursor.execute("PRAGMA table_info(seerr_requests)").fetchall()}
        # v2.1.16: the title's IMDb id and its item ids on the media servers
        # (",<id>,<id>,"), to match a title the library knows by no TMDb id.
        for _col in ("seasons", "season_status", "imdb_id", "item_ids"):
            if _col not in _srr_cols:
                cursor.execute(f"ALTER TABLE seerr_requests ADD COLUMN {_col} TEXT")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_seerr_requests_tmdb ON seerr_requests(tmdb_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_seerr_requests_tvdb ON seerr_requests(tvdb_id)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seerr_sync (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fetched_at REAL,
                last_error TEXT,
                last_attempt_at REAL
            )
        """)

        # Sign-in tokens for list sources (WeTrakr, SIMKL). Kept out of the
        # settings table, which every Settings save rebuilds from the page's
        # copy, so a stale page can never wipe a token the server just stored.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS list_source_auth (
                provider TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
        """)

        conn.commit()
        logger.info(f"[DB] Initialized database at {DB_PATH}")

        # Clean up any invalid TV cache entries (NULL or empty rating_key)
        try:
            cursor.execute("DELETE FROM tv_cache WHERE rating_key IS NULL OR rating_key = ''")
            deleted_count = cursor.rowcount
            if deleted_count > 0:
                logger.info(f"[DB] Cleaned up {deleted_count} invalid TV cache entries")
                conn.commit()
        except Exception as cleanup_err:
            logger.warning(f"[DB] Failed to clean up TV cache: {cleanup_err}")

        # Seed onboarding_completed flag if it has never been set.
        # Existing users who already have Plex configured get true (skip onboarding).
        # Fresh installs get false (show onboarding).
        try:
            existing = cursor.execute(
                "SELECT value FROM settings WHERE key = 'onboarding_completed' LIMIT 1"
            ).fetchone()
            if existing is None:
                plex_url_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.url' OR key = 'url' AND category = 'plex' LIMIT 1"
                ).fetchone()
                already_configured = bool(plex_url_row and plex_url_row["value"] and plex_url_row["value"].strip())
                flag_value = "true" if already_configured else "false"
                cursor.execute("""
                    INSERT INTO settings (key, value, category)
                    VALUES ('onboarding_completed', ?, NULL)
                """, (flag_value,))
                conn.commit()
                logger.info(f"[DB] Seeded onboarding_completed={flag_value}")
        except Exception as onboard_err:
            logger.warning(f"[DB] Could not seed onboarding_completed: {onboard_err}")

        # Default scheduled cleanup ON for existing installs upgrading into this
        # feature, OFF for genuinely fresh installs -- every other automation
        # setting in this app defaults off (see CLAUDE.md's "no auth gate" and
        # retry/reuse-cache quirks), but an existing user's cache has already had
        # time to accumulate real orphaned bloat by the time they upgrade, while a
        # fresh install has nothing to clean yet. Runs at most once per DB (the
        # key's mere presence, regardless of value, means this already ran or the
        # user has already touched this setting themselves -- either way, never
        # overwrite it). Reuses the exact same "already configured" signal the
        # onboarding_completed seed above already established as the right way to
        # distinguish an existing install from a fresh one in this codebase.
        try:
            existing_cleanup_setting = cursor.execute(
                "SELECT value FROM settings WHERE key = 'scheduler.cleanupEnabled' LIMIT 1"
            ).fetchone()
            if existing_cleanup_setting is None:
                plex_url_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.url' OR key = 'url' AND category = 'plex' LIMIT 1"
                ).fetchone()
                already_configured = bool(plex_url_row and plex_url_row["value"] and plex_url_row["value"].strip())
                if already_configured:
                    for key, value in (
                        ("scheduler.cleanupEnabled", "true"),
                        ("scheduler.cleanupCronExpression", "0 3 * * 0"),
                        ("scheduler.cleanupCategories", json.dumps([
                            "poster_cache", "logo_cache", "backdrop_cache", "square_art_cache",
                            "overlay_effect_cache", "uploaded_files", "overlay_assets", "poster_history", "poster_api_renders", "clean_base",
                            "title_card_base",
                            "poster_renders", "drift_sent", "history_thumbnails",
                        ])),
                        ("scheduler.cleanupHistoryDays", "180"),
                    ):
                        cursor.execute("""
                            INSERT INTO settings (key, value, category)
                            VALUES (?, ?, 'scheduler')
                            ON CONFLICT(key) DO NOTHING
                        """, (key, value))
                    conn.commit()
                    logger.info("[DB] Existing install detected -- defaulted scheduled cleanup to enabled (weekly)")
        except Exception as cleanup_default_err:
            logger.warning(f"[DB] Could not default scheduled cleanup for existing install: {cleanup_default_err}")

        # Seed the mediaServers list (the multi-server model -- see
        # ai_repo/simposter/jellyfin-upgrade-plan.md, CLAUDE.md Quirk #57) for an
        # existing install: its single Plex config becomes exactly one
        # auto-migrated entry with id 'plex-1', matching the server_id default
        # every cached row above already carries -- so nothing changes
        # behaviorally, existing installs just now have a mediaServers[] list
        # of one, ready for a Jellyfin/Emby entry to be added alongside it
        # later. Reuses the exact same "already configured" signal and
        # once-only insert pattern as onboarding_completed/cleanupEnabled above
        # -- a fresh install (no plex.url yet) gets nothing here; it'll be
        # seeded once the user actually configures a server through onboarding
        # or Settings (future phase, not yet wired up as of this seed).
        try:
            existing_media_servers = cursor.execute(
                "SELECT value FROM settings WHERE key = 'mediaServers' LIMIT 1"
            ).fetchone()
            if existing_media_servers is None:
                plex_url_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.url' OR key = 'url' AND category = 'plex' LIMIT 1"
                ).fetchone()
                plex_token_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.token' OR key = 'token' AND category = 'plex' LIMIT 1"
                ).fetchone()
                already_configured = bool(plex_url_row and plex_url_row["value"] and plex_url_row["value"].strip())
                if already_configured:
                    servers = [{
                        "id": "plex-1",
                        "type": "plex",
                        "url": plex_url_row["value"],
                        "token": (plex_token_row["value"] if plex_token_row else "") or "",
                        "enabled": True,
                    }]
                    cursor.execute("""
                        INSERT INTO settings (key, value, category)
                        VALUES ('mediaServers', ?, NULL)
                        ON CONFLICT(key) DO NOTHING
                    """, (json.dumps(servers),))
                    conn.commit()
                    logger.info("[DB] Seeded mediaServers with one auto-migrated Plex entry (id=plex-1)")
        except Exception as media_servers_err:
            logger.warning(f"[DB] Could not seed mediaServers: {media_servers_err}")

        # Scrub the plex-1 mediaServers entry's url/token fields -- confirmed dead
        # data (verified directly by reading PlexClient/registry.py, not assumed):
        # the migration seed above writes a real url/token into that entry once, but
        # nothing anywhere ever reads them back out again -- PlexClient's every real
        # method always uses settings.PLEX_URL/PLEX_TOKEN directly (Quirk #58's own
        # documented limitation), never self.url/self.token, and the Settings UI's
        # primary Plex card writes edits straight into settings.plex, never back into
        # this entry (Quirk #79). Left in place, these fields are actively
        # misleading -- they look like a live value but silently go stale the moment
        # a user edits their real Plex URL/token anywhere else, forever, since
        # nothing ever refreshes them. Idempotent (a no-op once already cleaned) --
        # matches the retry-queue abandoned-row DELETE precedent (Quirk #24), no
        # separate has-run flag needed.
        try:
            row = cursor.execute("SELECT value FROM settings WHERE key = 'mediaServers' LIMIT 1").fetchone()
            if row and row["value"]:
                servers = json.loads(row["value"])
                changed = False
                for entry in servers:
                    if entry.get("id") == "plex-1" and entry.get("type") == "plex":
                        if entry.get("url"):
                            entry["url"] = ""
                            changed = True
                        if "token" in entry:
                            del entry["token"]
                            changed = True
                if changed:
                    cursor.execute(
                        "UPDATE settings SET value = ? WHERE key = 'mediaServers'",
                        (json.dumps(servers),)
                    )
                    conn.commit()
                    logger.info("[DB] Cleared unused url/token from the plex-1 mediaServers entry (dead data, never read -- see CLAUDE.md)")
        except Exception as scrub_err:
            logger.warning(f"[DB] Could not scrub plex-1 mediaServers entry: {scrub_err}")

        # Seed libraryGroups by converting each existing Plex libraryMappings /
        # tvShowLibraryMappings entry into a single-member LibraryGroup (server_id
        # 'plex-1', matching the mediaServers seed above) -- purely additive: the
        # original plex.libraryMappings/tvShowLibraryMappings settings are left
        # completely untouched by this migration, since existing consumer code
        # (auto-generate, webhooks, the Libraries settings tab) still reads those
        # directly and isn't being rewired to libraryGroups in this pass. This
        # only gives every existing single-server install a ready-made group per
        # library, so adding a second server's library to the same logical group
        # later is just editing that group's members, not starting from scratch.
        # Same once-only, never-overwrite pattern as onboarding_completed/
        # cleanupEnabled/mediaServers above.
        try:
            existing_library_groups = cursor.execute(
                "SELECT value FROM settings WHERE key = 'libraryGroups' LIMIT 1"
            ).fetchone()
            if existing_library_groups is None:
                movie_mappings_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.libraryMappings' LIMIT 1"
                ).fetchone()
                tv_mappings_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'plex.tvShowLibraryMappings' LIMIT 1"
                ).fetchone()
                labels_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'defaultLabelsToRemove' LIMIT 1"
                ).fetchone()
                tv_labels_row = cursor.execute(
                    "SELECT value FROM settings WHERE key = 'defaultTvLabelsToRemove' LIMIT 1"
                ).fetchone()

                def _labels_for(raw_value, lib_id):
                    if not raw_value:
                        return []
                    try:
                        parsed = json.loads(raw_value)
                    except (json.JSONDecodeError, TypeError):
                        return []
                    if isinstance(parsed, dict):
                        return parsed.get(str(lib_id)) or []
                    if isinstance(parsed, list):
                        return parsed
                    return []

                def _groups_from_mappings(raw_value, media_type, labels_raw):
                    groups = []
                    if not raw_value:
                        return groups
                    try:
                        mappings = json.loads(raw_value)
                    except (json.JSONDecodeError, TypeError):
                        return groups
                    if not isinstance(mappings, list):
                        return groups
                    for m in mappings:
                        if not isinstance(m, dict) or not m.get("id"):
                            continue
                        lib_id = str(m["id"])
                        lib_name = m.get("displayName") or m.get("title") or lib_id
                        groups.append({
                            "id": f"group-{media_type}-{lib_id}",
                            "name": lib_name,
                            "mediaType": media_type,
                            "members": [{
                                "serverId": "plex-1",
                                "libraryId": lib_id,
                                "libraryName": lib_name,
                            }],
                            "autoGenerateEnabled": bool(m.get("autoGenerateEnabled", False)),
                            "autoGeneratePresetId": m.get("autoGeneratePresetId"),
                            "autoGenerateTemplateId": m.get("autoGenerateTemplateId"),
                            "labelsToRemove": _labels_for(labels_raw, lib_id),
                        })
                    return groups

                all_groups = (
                    _groups_from_mappings(movie_mappings_row["value"] if movie_mappings_row else None, "movie", labels_row["value"] if labels_row else None)
                    + _groups_from_mappings(tv_mappings_row["value"] if tv_mappings_row else None, "tv", tv_labels_row["value"] if tv_labels_row else None)
                )
                cursor.execute("""
                    INSERT INTO settings (key, value, category)
                    VALUES ('libraryGroups', ?, NULL)
                    ON CONFLICT(key) DO NOTHING
                """, (json.dumps(all_groups),))
                conn.commit()
                logger.info(f"[DB] Seeded libraryGroups with {len(all_groups)} auto-migrated single-member group(s) from existing Plex library mappings")
        except Exception as library_groups_err:
            logger.warning(f"[DB] Could not seed libraryGroups: {library_groups_err}")

        # Silo items got an audio language in v1.8.92; scans skip items whose
        # Etag hasn't changed, so forget Silo's once and the next scan fetches
        # every item's details again.
        try:
            if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'silo_audio_language_v1'").fetchone():
                cursor.execute("DELETE FROM media_server_item_etags WHERE server_id LIKE 'silo-%'")
                cursor.execute("INSERT INTO applied_migrations (name) VALUES ('silo_audio_language_v1')")
                conn.commit()
        except Exception as silo_etag_err:
            logger.warning(f"[DB] silo_audio_language_v1 migration failed: {silo_etag_err}")

        # MediUX moved to a public REST API with no key (v1.8.110): MediUX is now
        # switched on with mediux.enabled, on for installs that had saved a key;
        # cached results use the old image URLs, so they're dropped once.
        try:
            if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'mediux_rest_api_v1'").fetchone():
                if cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mediux_sets'").fetchone():
                    cursor.execute("DELETE FROM mediux_sets")
                had_key = cursor.execute("SELECT value FROM settings WHERE key = 'mediux.apiKey'").fetchone()
                has_flag = cursor.execute("SELECT 1 FROM settings WHERE key = 'mediux.enabled'").fetchone()
                if not has_flag:
                    on = bool(had_key and str(had_key[0] or "").strip().strip('"'))
                    cursor.execute("INSERT INTO settings (key, value, category) VALUES ('mediux.enabled', ?, 'mediux')",
                                   ("true" if on else "false",))
                cursor.execute("INSERT INTO applied_migrations (name) VALUES ('mediux_rest_api_v1')")
                conn.commit()
        except Exception as mdx_err:
            logger.warning(f"[DB] mediux_rest_api_v1 migration failed: {mdx_err}")

        # MediUX is on by default (v2.3.0-beta.10): a new install, or one whose
        # setup was never finished. An install in use keeps its own choice.
        try:
            if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'mediux_on_by_default_v1'").fetchone():
                done = cursor.execute("SELECT value FROM settings WHERE key = 'onboarding_completed'").fetchone()
                if done and str(done[0]) == "false":
                    cursor.execute("UPDATE settings SET value = 'true' WHERE key = 'mediux.enabled'")
                cursor.execute("INSERT INTO applied_migrations (name) VALUES ('mediux_on_by_default_v1')")
                conn.commit()
        except Exception as mdx_err:
            logger.warning(f"[DB] mediux_on_by_default_v1 migration failed: {mdx_err}")

        # Plex libraries an artwork plan saved without a name (v2.3.0-beta.13).
        try:
            if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'name_plex_libraries'").fetchone():
                named = _name_plex_libraries(cursor)
                cursor.execute("INSERT INTO applied_migrations (name) VALUES ('name_plex_libraries')")
                conn.commit()
                if named:
                    logger.info("[DB] Named %d Plex libraries after their library groups", named)
        except Exception as name_err:
            logger.warning(f"[DB] name_plex_libraries migration failed: {name_err}")

        # Plex "webhook ignore labels" become Leave alone poster-mode rules on
        # the library's group (created here for an ungrouped Plex library).
        try:
            if not cursor.execute("SELECT 1 FROM applied_migrations WHERE name = 'ignore_labels_to_modes'").fetchone():
                touched = _migrate_ignore_labels_to_modes(cursor)
                cursor.execute("INSERT INTO applied_migrations (name) VALUES ('ignore_labels_to_modes')")
                conn.commit()
                if touched:
                    _evaluate_groups_async(touched)
        except Exception as ignore_mig_err:
            logger.warning(f"[DB] ignore_labels_to_modes migration failed: {ignore_mig_err}")

        # Default Trusted Proxies to every private/local IP range, for every
        # install (fresh and existing alike -- unlike cleanupEnabled/mediaServers
        # above, there's no "existing vs. fresh" distinction here: this app's own
        # whole security model is a trusted local network with no auth gate
        # (CLAUDE.md Quirk #11), so defaulting to "trust every private address"
        # matches that model from the start rather than leaving a fresh install
        # with nothing trusted and the internal API rate limiter tripping on
        # perfectly normal LAN traffic (e.g. the Logs page's own auto-refresh,
        # user-reported directly). Same once-only, never-overwrite-a-value-the-
        # user-already-set pattern as every other settings seed above -- the
        # key's mere presence means this already ran (or the user has already
        # edited the field themselves, even to an empty string), either way
        # never touched again.
        try:
            existing_trusted_proxies = cursor.execute(
                "SELECT value FROM settings WHERE key = 'performance.trustedProxies' LIMIT 1"
            ).fetchone()
            if existing_trusted_proxies is None:
                cursor.execute("""
                    INSERT INTO settings (key, value, category)
                    VALUES ('performance.trustedProxies', ?, 'performance')
                    ON CONFLICT(key) DO NOTHING
                """, ("10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128",))
                conn.commit()
                logger.info("[DB] Seeded performance.trustedProxies with the default private/local IP ranges")
        except Exception as trusted_proxies_err:
            logger.warning(f"[DB] Could not seed performance.trustedProxies: {trusted_proxies_err}")
    except Exception as e:
        logger.error(f"[DB] Initialization/migration failed: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()

    # Check and update database version
    check_and_update_version()
    _add_lookup_indexes()
    _open_wal_keeper()  # v2.2.0-beta.33


# v2.2.0: indexes for lookups that read a whole table (found with EXPLAIN QUERY PLAN).
# Some of these tables are made the first time they are used, so a table that isn't
# there yet gets its index at the next start.
_LOOKUP_INDEXES = [
    ("season_media_info", "idx_smi_show", ["show_rating_key"]),
    ("overlay_state", "idx_overlay_state_tmdb", ["media_type", "tmdb_id", "season_index"]),
    ("overlay_state", "idx_overlay_state_rk", ["rating_key"]),
    ("title_card_sent", "idx_title_card_sent_tmdb", ["tmdb_id"]),
    ("title_card_overlays", "idx_title_card_overlays_tmdb", ["tmdb_id"]),
    # v2.2.0-beta.33: a title card run reads each show copy's rows by (server_id, show_key).
    ("title_card_overlays", "idx_title_card_overlays_show", ["server_id", "show_key"]),
    ("poster_api_cache", "idx_poster_api_cache_path", ["file_path"]),
    ("poster_retry_queue", "idx_poster_retry_library", ["library_id"]),
    ("mediux_follows", "idx_mediux_follows_item", ["media_type", "piece", "item_key"]),
]


def _add_lookup_indexes() -> None:
    try:
        with get_db() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table, name, cols in _LOOKUP_INDEXES:
                if table not in tables:
                    continue
                have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
                if not all(c in have for c in cols):
                    continue
                conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table}({', '.join(cols)})")
    except Exception as e:
        logger.warning("[DB] Couldn't add lookup indexes: %s", e)


@contextmanager
def get_db():
    """Context manager for database connections.

    v2.2.0-beta.33: waits up to 30 s for a lock (was 10 s), and the connection
    logs a WARNING naming the caller when it holds a write open over 2 s
    (_TimedConnection). Each call still opens its own connection."""
    conn = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False,
                           factory=_TimedConnection)
    _configure_conn(conn)
    try:
        yield conn
        conn.commit()
    except (sqlite3.Error, Exception) as e:
        conn.rollback()
        logger.error("Database transaction failed, rolling back: %s", e)
        raise
    finally:
        conn.close()


# ============================================
#  Settings Operations
# ============================================

def get_setting(key: str) -> Optional[str]:
    """Get a single setting value by key."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row:
            return row["value"]
        return None


@_invalidates_run_cache
def set_setting(key: str, value: str, category: Optional[str] = None) -> None:
    """Set a single setting value."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO settings (key, value, category, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                category = excluded.category,
                updated_at = CURRENT_TIMESTAMP
        """, (key, value, category))
    logger.debug(f"[DB] Set setting {key}")


def get_settings_by_category(category: str) -> Dict[str, str]:
    """Get all settings in a category."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings WHERE category = ?", (category,))
        rows = cursor.fetchall()
        return {row["key"]: row["value"] for row in rows}


def get_all_settings() -> Dict[str, str]:
    """Get all settings as a flat key-value dict."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        return {row["key"]: row["value"] for row in rows}


# Dotted "category.field" keys that must always be read back as a raw string, even if
# their value happens to look like a number or "true"/"false" (e.g. a webhook secret of
# "123", or an API key that happens to be all-digits). Without this, the generic
# type-guessing below would coerce them to int/bool and fail UISettings validation
# (automation.webhookSecret expects str, not int) — every settings read (including
# unrelated endpoints like the scheduler) fails until the value changes.
_STRING_ONLY_SETTINGS_KEYS = {
    "plex.token",
    "tmdb.apiKey",
    "tvdb.apiKey",
    "fanart.apiKey",
    "mdblist.apiKey",
    "wetrakr.clientId",
    "simkl.clientId",
    "floppy.url",
    "floppy.token",
    "maintainerr.url",
    "maintainerr.apiKey",
    "seerr.url",
    "seerr.apiKey",
    "mediux.apiKey",
    "automation.webhookSecret",
    "posterApi.key",
    "posterApi.defaultMoviePreset",
    "posterApi.defaultTvPreset",
    "posterApi.movieGroup",
    "posterApi.tvGroup",
    "automation.webhookAutoLabels",
    "automation.labelToAdd",
    "notifications.discordWebhookUrl",
}


def _ui_settings_for_write() -> Dict[str, Any]:
    """get_ui_settings() read fresh, never from a run's memo (v2.2.0-beta.33):
    for read-change-save, which writes every setting back."""
    with _run_cache.fresh():
        return get_ui_settings() or {}


def get_ui_settings() -> Optional[Dict[str, Any]]:
    """
    Get UI settings organized in the legacy JSON structure.
    This maintains compatibility with existing code.
    """
    def _load() -> List[tuple]:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT key, value, category FROM settings")
            return [(r["key"], r["value"], r["category"]) for r in cursor.fetchall()]

    # v2.2.0-beta.33: read once per Overlay Refresh run (run_cache); the rows
    # are kept, so every call still builds its own dict.
    rows = _run_cache.get_or_load(("settings",), _load)

    if not rows:
        return None

    # Build nested structure
    result: Dict[str, Any] = {}

    for key, value, category in rows:

        if key in _STRING_ONLY_SETTINGS_KEYS:
            parsed_value = value
        else:
            # Parse JSON values if they look like JSON
            try:
                if value and (value.startswith('{') or value.startswith('[')):
                    parsed_value = json.loads(value)
                elif value and value.isdigit():
                    parsed_value = int(value)
                elif value in ('true', 'false'):
                    parsed_value = value == 'true'
                else:
                    parsed_value = value
            except (json.JSONDecodeError, ValueError):
                parsed_value = value

        if category:
            # Nested setting (e.g., category="plex", key="url")
            if category not in result:
                result[category] = {}
            # Remove category prefix from key if present
            setting_key = key.replace(f"{category}.", "", 1) if key.startswith(f"{category}.") else key
            result[category][setting_key] = parsed_value
        else:
            # Top-level setting
            result[key] = parsed_value

    return result


# Settings written on their own with set_setting()/set_db_version() and not
# part of the UISettings model, so the full-settings save below must not erase
# them: the app version (upgrade backups), and the template fallback options
# (Templates page: fallback filters, logo mode, language and logo source),
# and the log settings (Settings > Logs saves them on their own).
# and an existing-titles run a restart cut off (first_run.py).
_KEPT_SETTINGS_PREFIXES = ("app.", "fallback.", "pref.", "logs.", "first_run_")


def _flat_setting_keys(settings_data: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for key, value in settings_data.items():
        if isinstance(value, dict):
            out += [f"{key}.{sub}" for sub in value]
        else:
            out.append(key)
    return out


@_invalidates_run_cache
def save_ui_settings(settings_data: Dict[str, Any]) -> None:
    """
    Save UI settings from the legacy JSON structure.
    Converts nested structure to flat key-value pairs.
    """
    with get_db() as conn:
        cursor = conn.cursor()

        # Clear existing settings, except the ones the settings form never
        # carries (see _KEPT_SETTINGS_PREFIXES); without this, every Settings
        # save erased the template fallback options and the stored app version.
        cursor.execute("DELETE FROM settings WHERE " +
                       " AND ".join(["key NOT LIKE ?"] * len(_KEPT_SETTINGS_PREFIXES)),
                       [p + "%" for p in _KEPT_SETTINGS_PREFIXES])
        # A kept key the payload carries too (a raw get_ui_settings() round
        # trip) is written again below from the payload.
        for key in set(_flat_setting_keys(settings_data)):
            if key.startswith(_KEPT_SETTINGS_PREFIXES):
                cursor.execute("DELETE FROM settings WHERE key = ?", (key,))

        # Flatten and save
        for key, value in settings_data.items():
            if isinstance(value, dict):
                # Nested object - store each sub-key with category
                category = key
                for sub_key, sub_value in value.items():
                    full_key = f"{category}.{sub_key}"
                    if isinstance(sub_value, (dict, list)):
                        str_value = json.dumps(sub_value)
                    elif isinstance(sub_value, bool):
                        str_value = 'true' if sub_value else 'false'
                    else:
                        str_value = str(sub_value)

                    cursor.execute("""
                        INSERT INTO settings (key, value, category, updated_at)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    """, (full_key, str_value, category))
            else:
                # Top-level value
                if isinstance(value, (dict, list)):
                    str_value = json.dumps(value)
                elif isinstance(value, bool):
                    str_value = 'true' if value else 'false'
                else:
                    str_value = str(value)

                cursor.execute("""
                    INSERT INTO settings (key, value, category, updated_at)
                    VALUES (?, ?, NULL, CURRENT_TIMESTAMP)
                """, (key, str_value))

    logger.debug("[DB] Saved UI settings")


def get_log_config() -> Optional[Dict[str, Any]]:
    """Get log configuration stored in the database."""
    rows = get_settings_by_category("logs")
    if not rows:
        return None

    def _parse_int(value: Optional[str], default: int) -> int:
        try:
            return int(value) if value is not None else default
        except (TypeError, ValueError):
            return default

    # Keys may be stored with or without the logs. prefix depending on legacy data
    level = rows.get("logs.level") or rows.get("level")
    max_size = rows.get("logs.maxSize") or rows.get("maxSize")
    max_backups = rows.get("logs.maxBackups") or rows.get("maxBackups")

    return {
        "level": level or "INFO",
        "maxSize": _parse_int(max_size, 20),
        "maxBackups": _parse_int(max_backups, 7),
    }


@_invalidates_run_cache
def save_log_config(config: Dict[str, Any]) -> None:
    """Persist log configuration in the database."""
    normalized = {
        "logs.level": str(config.get("level", "INFO")),
        "logs.maxSize": str(config.get("maxSize", 20)),
        "logs.maxBackups": str(config.get("maxBackups", 7)),
    }

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM settings WHERE category = ?", ("logs",))

        for key, value in normalized.items():
            cursor.execute(
                """
                INSERT INTO settings (key, value, category, updated_at)
                VALUES (?, ?, 'logs', CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, value),
            )

    logger.debug("[DB] Saved log configuration to database")


# ============================================
#  Presets Operations
# ============================================

def resolve_season_options(options: Dict[str, Any], season_options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge season-specific overrides on top of the base preset options.

    season_options_json may hold either a sparse diff (only the fields that differ from
    options — the format used since v1.6.32) or a full legacy copy of every field — both
    resolve identically here, since a value equal to the base is a harmless no-op overwrite.
    Every consumer that needs the effective season option set must go through this function
    rather than treating season_options as already-complete on its own.
    """
    return {**(options or {}), **(season_options or {})}


# Marks a season config the user actually saved. A season identical to the series diffs to
# {}, which used to look exactly like "never configured", so the editor and the startup
# backfill both re-applied the season defaults (No Logo, {season} text) on top of it.
SEASON_SAVED_KEY = "season_saved"


def mark_season_saved(season_diff: Dict[str, Any]) -> Dict[str, Any]:
    return {**(season_diff or {}), SEASON_SAVED_KEY: True}


_TEXT_BOX_FIELDS = (
    ("max_w", 600), ("max_h", 240), ("offset_x", 0.5), ("offset_y", 0.78),
    ("h_align", "center"), ("v_align", "center"),
)


def split_text_box_options(base: Dict[str, Any], season: Dict[str, Any]):
    """Give Custom Text its own bounding box in a preset saved when text shared the logo's.

    Before the split, "Restrict Custom Text to this box" fitted the text into the logo box
    (uniform_logo_*). Wherever that was on (base options, or the season config), copy the
    logo box that config actually used into text_box_*, so the preset renders the same.
    Run once per database (the applied_migrations 'text_box_split' row), never again: a
    later season edit can legitimately leave the season with a logo-box override and no
    text_box_* keys of its own.
    """
    base = dict(base or {})
    season = dict(season or {})
    base.pop("text_bbox_separate", None)
    season.pop("text_bbox_separate", None)

    def has_text_box(d):
        return any(f"text_box_{n}" in d for n, _ in _TEXT_BOX_FIELDS)

    def copy_logo_box(src):
        return {f"text_box_{n}": src.get(f"uniform_logo_{n}", default) for n, default in _TEXT_BOX_FIELDS}

    if base.get("text_bbox_enabled") and not has_text_box(base):
        base.update(copy_logo_box(base))

    resolved = {**base, **season}
    if resolved.get("text_bbox_enabled") and not has_text_box(season):
        season_moves_logo_box = any(f"uniform_logo_{n}" in season for n, _ in _TEXT_BOX_FIELDS)
        if season_moves_logo_box or not has_text_box(base):
            season.update(copy_logo_box(resolved))

    return base, diff_season_options(base, season)


# Text box that reproduces the old full-width text layout (no box): wrapped to the
# canvas width minus the 100px margins, centred at position_y, never shrunk.
def _full_width_text_box(position_y: float) -> Dict[str, Any]:
    return {
        "text_box_max_w": 1800, "text_box_max_h": 2800,
        "text_box_offset_x": 0.5, "text_box_offset_y": position_y,
        "text_box_h_align": "center", "text_box_v_align": "center",
    }


SEASON_DEFAULT_TEXT_BOX = {"text_bbox_enabled": True, **_full_width_text_box(0.85), "text_box_max_h": 600}


def always_text_box_options(base: Dict[str, Any], season: Dict[str, Any]):
    """Give every config of a Uniform Logo preset an explicit text box (text_box_*).

    Custom Text now always fits a box. For each config, write the box that reproduces how it
    rendered before: the box it already fitted into (its text_box_* or, failing that, the
    logo box) when text_bbox_enabled was on, otherwise a full-width box at position_y.
    Run once per database (applied_migrations 'text_box_always').
    """
    base = dict(base or {})
    season = dict(season or {})

    def rendered_box(d):
        if d.get("text_bbox_enabled"):
            return {
                f"text_box_{n}": d.get(f"text_box_{n}", d.get(f"uniform_logo_{n}", default))
                for n, default in _TEXT_BOX_FIELDS
            }
        return _full_width_text_box(float(d.get("position_y", 0.75)))

    resolved = {**base, **season}
    new_base = {**base, **rendered_box(base), "text_bbox_enabled": True}
    new_season = {**season, **rendered_box(resolved), "text_bbox_enabled": True}
    return new_base, diff_season_options(new_base, new_season)


def diff_season_options(options: Dict[str, Any], season_options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Reduce season_options to only the fields that actually differ from options.

    This is what keeps season_options_json small instead of duplicating the ~45-field base
    preset. Idempotent — diffing an already-sparse dict returns it unchanged — so it's safe
    to run on both new saves and legacy full-copy data (the startup migration in
    init_database() uses this to shrink existing presets in place).
    """
    options = options or {}
    season_options = season_options or {}
    return {k: v for k, v in season_options.items() if k not in options or options[k] != v}


def get_all_presets() -> Dict[str, Dict[str, Any]]:
    """
    Get all presets organized by template_id.

    Returns:
        {
            "template_id": {
                "presets": [
                    {"id": "preset1", "name": "Preset 1", "options": {...}},
                    ...
                ]
            }
        }
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, template_id, name, options_json, season_options_json FROM presets")
        rows = cursor.fetchall()

    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        template_id = row["template_id"]
        if template_id not in result:
            result[template_id] = {"presets": []}

        # Gracefully handle missing season_options_json column (older DBs) by defaulting to {}
        row_keys = row.keys()
        season_payload = row["season_options_json"] if "season_options_json" in row_keys else "{}"

        result[template_id]["presets"].append({
            "id": row["id"],
            "name": row["name"],
            "options": json.loads(row["options_json"]),
            "season_options": json.loads(season_payload)
        })

    return result


def get_preset(template_id: str, preset_id: str) -> Optional[Dict[str, Any]]:
    """Get a specific preset by template_id and preset_id."""
    def _load() -> Optional[Dict[str, Any]]:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, name, options_json, season_options_json FROM presets
                WHERE template_id = ? AND id = ?
            """, (template_id, preset_id))
            r = cursor.fetchone()
        return {k: r[k] for k in r.keys()} if r else None

    # v2.2.0-beta.33: the row is read once per Overlay Refresh run (run_cache);
    # each call still parses its own copy, so callers can change what they get.
    row = _run_cache.get_or_load(("preset", template_id, preset_id), _load)

    if row:
        row_keys = row.keys()
        season_payload = row["season_options_json"] if "season_options_json" in row_keys else "{}"
        return {
            "id": row["id"],
            "name": row["name"],
            "options": json.loads(row["options_json"]),
            "season_options": json.loads(season_payload)
        }
    return None


def get_preset_template_for_id(preset_id: str) -> Optional[str]:
    """The template that owns a preset id, or None. Preset ids are the table's
    primary key, so one id can belong to only one template."""
    with get_db() as conn:
        row = conn.execute("SELECT template_id FROM presets WHERE id = ?", (preset_id,)).fetchone()
    return row[0] if row else None


def get_all_preset_ids() -> set:
    """Every preset id in use, across all templates."""
    with get_db() as conn:
        return {r[0] for r in conn.execute("SELECT id FROM presets").fetchall()}


@_invalidates_run_cache
def save_preset(template_id: str, preset_id: str, name: str, options: Dict[str, Any], season_options: Optional[Dict[str, Any]] = None) -> bool:
    """Save or update a preset. Returns False, and changes nothing, when the id
    already belongs to a preset of another template.

    When season_options is None (not explicitly provided), the existing
    season_options_json is preserved so that saving a series preset from the
    editor never clobbers the user's saved season configuration.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        options_json = json.dumps(options)

        if season_options is not None:
            # Caller explicitly provided season_options — store only what differs from
            # options, regardless of whether the caller sent a full copy or a diff already.
            season_json = json.dumps(mark_season_saved(diff_season_options(options, season_options)))
            cursor.execute("""
                INSERT INTO presets (id, template_id, name, options_json, season_options_json, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    options_json = excluded.options_json,
                    season_options_json = excluded.season_options_json,
                    updated_at = CURRENT_TIMESTAMP
                WHERE presets.template_id = excluded.template_id
            """, (preset_id, template_id, name, options_json, season_json))
        else:
            # season_options not provided — preserve whatever is already stored.
            cursor.execute("""
                INSERT INTO presets (id, template_id, name, options_json, season_options_json, updated_at)
                VALUES (?, ?, ?, ?, '{}', CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    options_json = excluded.options_json,
                    updated_at = CURRENT_TIMESTAMP
                WHERE presets.template_id = excluded.template_id
            """, (preset_id, template_id, name, options_json))
        saved = cursor.rowcount > 0

    if not saved:
        logger.warning(f"[DB] Did not save design {preset_id} for template {template_id}: "
                       f"that id belongs to a design of another template")
        return False
    logger.debug(f"[DB] Saved design {preset_id} for template {template_id}")
    return True


@_invalidates_run_cache
def delete_preset(template_id: str, preset_id: str) -> bool:
    """Delete a preset. Returns True if deleted, False if not found."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM presets WHERE template_id = ? AND id = ?
        """, (template_id, preset_id))
        deleted = cursor.rowcount > 0

    if deleted:
        logger.info(f"[DB] Deleted design {preset_id} from template {template_id}")
    return deleted


# ═══════════════════════════════════════════════════════════════════════════
# Overlay Configuration Functions
# ═══════════════════════════════════════════════════════════════════════════

def _overlay_conditions(raw: Optional[str]) -> List[Dict[str, Any]]:
    try:
        value = json.loads(raw) if raw else []
    except (TypeError, ValueError):
        return []
    return [c for c in value if isinstance(c, dict)] if isinstance(value, list) else []


_LIVE_KOMETA_COLUMNS = (
    "id", "path", "name", "library_type", "config_id", "interval_hours", "enabled", "refresh_posters",
    "last_hash", "last_checked_at", "last_changed_at", "last_status", "last_message", "created_at",
    "require_approval", "pending_hash",
)


def _live_kometa_row(row) -> Dict[str, Any]:
    d = {k: row[k] for k in _LIVE_KOMETA_COLUMNS}
    d["enabled"] = bool(d["enabled"])
    d["refresh_posters"] = bool(d["refresh_posters"])
    d["require_approval"] = bool(d["require_approval"])
    return d


def get_live_kometa_files() -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(f"SELECT {', '.join(_LIVE_KOMETA_COLUMNS)} FROM live_kometa_files ORDER BY created_at").fetchall()
    return [_live_kometa_row(r) for r in rows]


def get_live_kometa_file(file_id: str) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(f"SELECT {', '.join(_LIVE_KOMETA_COLUMNS)} FROM live_kometa_files WHERE id = ?", (file_id,)).fetchone()
    return _live_kometa_row(row) if row else None


def save_live_kometa_file(file_id: str, path: str, name: str, library_type: str, interval_hours: float,
                          enabled: bool, refresh_posters: bool, require_approval: bool = False) -> None:
    """Create or update the user-editable part of a live Kometa file."""
    with get_db() as conn:
        conn.execute("""
            INSERT INTO live_kometa_files (id, path, name, library_type, interval_hours, enabled, refresh_posters,
                                           require_approval)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                path = excluded.path, name = excluded.name, library_type = excluded.library_type,
                interval_hours = excluded.interval_hours, enabled = excluded.enabled,
                refresh_posters = excluded.refresh_posters, require_approval = excluded.require_approval,
                last_hash = CASE WHEN live_kometa_files.path = excluded.path
                                  AND live_kometa_files.library_type = excluded.library_type
                                 THEN live_kometa_files.last_hash ELSE NULL END
        """, (file_id, path, name, library_type, interval_hours, int(enabled), int(refresh_posters),
              int(require_approval)))


def update_live_kometa_status(file_id: str, **fields: Any) -> None:
    """Set sync results (config_id, last_hash, last_checked_at, last_changed_at, last_status, last_message)."""
    allowed = {"config_id", "last_hash", "last_checked_at", "last_changed_at", "last_status", "last_message",
               "pending_hash"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return
    with get_db() as conn:
        conn.execute(f"UPDATE live_kometa_files SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                     (*sets.values(), file_id))


def delete_live_kometa_file(file_id: str) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM live_kometa_files WHERE id = ?", (file_id,))
        return cur.rowcount > 0


def get_all_overlay_configs() -> List[Dict[str, Any]]:
    """Get all overlay configurations."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, elements_json, streaming_region, conditions_json, notes, shape, created_at, updated_at
            FROM overlay_configs
            ORDER BY created_at DESC
        """)
        rows = cursor.fetchall()

    return [
        {
            "id": row["id"],
            "name": row["name"],
            "elements": json.loads(row["elements_json"]),
            "streaming_region": row["streaming_region"] or "US",
            "conditions": _overlay_conditions(row["conditions_json"]),
            "notes": row["notes"] or "",
            "shape": overlay_shape(row["shape"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"]
        }
        for row in rows
    ]


# v2.1.5: overlays that aren't saved (a starter tried on one of your titles, a
# preview), visible to get_overlay_config() in this thread only while
# overlay_config_overrides() is active.
import contextlib as _contextlib
import contextvars as _contextvars
_CONFIG_OVERRIDES: "_contextvars.ContextVar[Optional[Dict[str, Dict[str, Any]]]]" = _contextvars.ContextVar(
    "overlay_config_overrides", default=None)


@_contextlib.contextmanager
def overlay_config_overrides(configs: Dict[str, Dict[str, Any]]):
    """get_overlay_config(id) returns configs[id] inside the block."""
    token = _CONFIG_OVERRIDES.set({**(_CONFIG_OVERRIDES.get() or {}), **configs})
    try:
        yield
    finally:
        _CONFIG_OVERRIDES.reset(token)


def get_overlay_config(config_id: str) -> Optional[Dict[str, Any]]:
    """Get a specific overlay configuration by ID."""
    overrides = _CONFIG_OVERRIDES.get()
    if overrides and config_id in overrides:
        return overrides[config_id]

    def _load() -> Optional[Dict[str, Any]]:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, name, elements_json, streaming_region, conditions_json, notes, shape, created_at, updated_at
                FROM overlay_configs
                WHERE id = ?
            """, (config_id,))
            r = cursor.fetchone()
        return {k: r[k] for k in r.keys()} if r else None

    # v2.2.0-beta.33: the row is read once per Overlay Refresh run (run_cache);
    # each call still parses its own copy (same objects as before: fresh ones).
    row = _run_cache.get_or_load(("overlay_config", config_id), _load)

    if row:
        return {
            "id": row["id"],
            "name": row["name"],
            "elements": json.loads(row["elements_json"]),
            "streaming_region": row["streaming_region"] or "US",
            "conditions": _overlay_conditions(row["conditions_json"]),
            "notes": row["notes"] or "",
            "shape": overlay_shape(row["shape"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"]
        }
    return None


def overlay_shape(value: Any) -> str:
    """An overlay's shape: "card" (made for a 16:9 title card), "thumb" (made
    for 16:9 thumb art, v1.9.136) or "poster"."""
    return value if value in ("card", "thumb") else "poster"


@_invalidates_run_cache
def save_overlay_config(config_id: str, name: str, elements: List[Dict[str, Any]], streaming_region: str = "US",
                        conditions: Optional[List[Dict[str, Any]]] = None, notes: Optional[str] = None,
                        shape: Optional[str] = None) -> None:
    """Save or update an overlay configuration. conditions=None / notes=None /
    shape=None keep the stored whole-overlay conditions / notes / shape (callers
    that don't know about them, e.g. a Kometa re-import or a live file sync)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO overlay_configs (id, name, elements_json, streaming_region, conditions_json, notes, shape,
                                         created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                elements_json = excluded.elements_json,
                streaming_region = excluded.streaming_region,
                conditions_json = COALESCE(excluded.conditions_json, overlay_configs.conditions_json),
                notes = COALESCE(excluded.notes, overlay_configs.notes),
                shape = COALESCE(excluded.shape, overlay_configs.shape),
                updated_at = CURRENT_TIMESTAMP
        """, (config_id, name, json.dumps(elements), streaming_region,
              None if conditions is None else json.dumps(conditions),
              None if notes is None else str(notes)[:4000],
              None if shape is None else overlay_shape(shape)))
    logger.info(f"[DB] Saved overlay config {config_id} ({name})")


@_invalidates_run_cache
def delete_overlay_config(config_id: str) -> bool:
    """Delete an overlay configuration. Returns True if deleted, False if not found."""
    with get_db() as conn:
        cursor = conn.cursor()

        # Unlink the legacy singular column (kept for old data; no live write path today)
        cursor.execute("""
            UPDATE presets
            SET overlay_config_id = NULL
            WHERE overlay_config_id = ?
        """, (config_id,))

        # Strip this id out of every preset's live overlay_config_ids / overlay_config_ids_below
        # arrays — without this, a deleted config's id lingers forever inside options_json
        # (harmless at render time, since _apply_overlay_element already skips missing configs,
        # but confusing/stale saved state otherwise).
        cursor.execute("SELECT id, template_id, options_json FROM presets")
        for row in cursor.fetchall():
            opts = json.loads(row["options_json"])
            changed = False
            for key in ("overlay_config_ids", "overlay_config_ids_below"):
                ids = opts.get(key)
                if ids and config_id in ids:
                    opts[key] = [cid for cid in ids if cid != config_id]
                    changed = True
            if changed:
                cursor.execute(
                    "UPDATE presets SET options_json = ?, updated_at = CURRENT_TIMESTAMP WHERE template_id = ? AND id = ?",
                    (json.dumps(opts), row["template_id"], row["id"])
                )

        # Then delete the config
        cursor.execute("""
            DELETE FROM overlay_configs WHERE id = ?
        """, (config_id,))
        deleted = cursor.rowcount > 0

    if deleted:
        logger.info(f"[DB] Deleted overlay config {config_id}")
    return deleted


def get_presets_using_overlay_config(config_id: str) -> List[Dict[str, str]]:
    """Find every preset whose saved options reference this overlay config, via the
    live overlay_config_ids / overlay_config_ids_below arrays (the only mechanism
    actually reachable from the UI today — the legacy singular presets.overlay_config_id
    column has no live write path, checked separately below for completeness on older data).
    Used to warn the user, by preset name, before they delete a config that's in use."""
    results = []
    all_presets = get_all_presets()
    for template_id, template_data in all_presets.items():
        for preset in template_data.get("presets", []):
            opts = preset.get("options") or {}
            ids = set(opts.get("overlay_config_ids") or []) | set(opts.get("overlay_config_ids_below") or [])
            if config_id in ids:
                results.append({"template_id": template_id, "preset_id": preset["id"], "name": preset.get("name") or preset["id"]})

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT template_id, id, name FROM presets WHERE overlay_config_id = ?", (config_id,))
        for row in cursor.fetchall():
            if not any(r["template_id"] == row["template_id"] and r["preset_id"] == row["id"] for r in results):
                results.append({"template_id": row["template_id"], "preset_id": row["id"], "name": row["name"] or row["id"]})

    return results


def get_all_overlay_assets() -> List[Dict[str, Any]]:
    """Get all overlay assets."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, file_path, file_type, width, height, created_at
            FROM overlay_assets
            ORDER BY created_at DESC
        """)
        rows = cursor.fetchall()

    return [
        {
            "id": row["id"],
            "name": row["name"],
            "file_path": row["file_path"],
            "file_type": row["file_type"],
            "width": row["width"],
            "height": row["height"],
            "created_at": row["created_at"]
        }
        for row in rows
    ]


def get_overlay_asset(asset_id: str) -> Optional[Dict[str, Any]]:
    """Get a specific overlay asset by ID."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, file_path, file_type, width, height, created_at
            FROM overlay_assets
            WHERE id = ?
        """, (asset_id,))
        row = cursor.fetchone()

    if row:
        return {
            "id": row["id"],
            "name": row["name"],
            "file_path": row["file_path"],
            "file_type": row["file_type"],
            "width": row["width"],
            "height": row["height"],
            "created_at": row["created_at"]
        }
    return None


def save_overlay_asset(asset_id: str, name: str, file_path: str, file_type: str, width: int, height: int) -> None:
    """Save a new overlay asset."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO overlay_assets (id, name, file_path, file_type, width, height, created_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                file_path = excluded.file_path,
                file_type = excluded.file_type,
                width = excluded.width,
                height = excluded.height
        """, (asset_id, name, file_path, file_type, width, height))
    logger.info(f"[DB] Saved overlay asset {asset_id} ({name})")


def delete_overlay_asset(asset_id: str) -> bool:
    """Delete an overlay asset. Returns True if deleted, False if not found."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM overlay_assets WHERE id = ?
        """, (asset_id,))
        deleted = cursor.rowcount > 0

    if deleted:
        logger.info(f"[DB] Deleted overlay asset {asset_id}")
    return deleted


@_invalidates_run_cache
def replace_all_presets(preset_data: Dict[str, Dict[str, Any]]) -> None:
    """
    Replace all presets in the database with the provided structure.
    Expected shape: { template_id: { presets: [ {id,name,options}, ... ] } }
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM presets")

        for template_id, tpl_data in (preset_data or {}).items():
            presets_list = tpl_data.get("presets", []) if isinstance(tpl_data, dict) else []
            for preset in presets_list:
                pid = preset.get("id")
                name = preset.get("name") or pid
                options = preset.get("options") or {}
                if not pid:
                    continue
                options_json = json.dumps(options)
                season_options_json = json.dumps(diff_season_options(options, preset.get("season_options") or {}))
                cursor.execute("""
                    INSERT INTO presets (id, template_id, name, options_json, season_options_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """, (pid, template_id, name, options_json, season_options_json))
    logger.info("[DB] Replaced all designs from import")


def _slugify(text: str) -> str:
    """Convert a display name to a safe preset ID slug."""
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_') or 'preset'


@_invalidates_run_cache
def merge_presets(preset_data: Dict[str, Dict[str, Any]], keep_existing: bool = False) -> None:
    """
    Merge imported presets with existing presets.
    Expected shape: { template_id: { presets: [ {name,options} OR {id,name,options} ] } }

    When 'id' is present: update existing preset with that ID (same-machine backup restore).
    When 'id' is absent (shared compact format): generate a fresh unique ID from the name
    so there can never be a conflict with existing presets.
    """
    with get_db() as conn:
        cursor = conn.cursor()

        for template_id, tpl_data in (preset_data or {}).items():
            presets_list = tpl_data.get("presets", []) if isinstance(tpl_data, dict) else []
            for preset in presets_list:
                name = preset.get("name") or "Imported Design"
                options = preset.get("options") or {}
                pid = preset.get("id")

                if not pid:
                    # Shared/compact import — generate a fresh ID that won't collide
                    base = _slugify(name)
                    pid = base
                    suffix = int(time.time())
                    while cursor.execute("SELECT 1 FROM presets WHERE id = ?", (pid,)).fetchone():
                        pid = f"{base}_{suffix}"
                        suffix += 1

                if keep_existing and cursor.execute("SELECT 1 FROM presets WHERE id = ?", (pid,)).fetchone():
                    continue
                options_json = json.dumps(options)
                season_options_json = json.dumps(diff_season_options(options, preset.get("season_options") or {}))
                cursor.execute("""
                    INSERT INTO presets (id, template_id, name, options_json, season_options_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ON CONFLICT(id) DO UPDATE SET
                        template_id = excluded.template_id,
                        name = excluded.name,
                        options_json = excluded.options_json,
                        season_options_json = excluded.season_options_json,
                        updated_at = CURRENT_TIMESTAMP
                """, (pid, template_id, name, options_json, season_options_json))
    logger.info("[DB] Merged imported designs with existing designs")


def get_presets_for_template(template_id: str) -> List[Dict[str, Any]]:
    """Get all presets for a specific template."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, options_json FROM presets
            WHERE template_id = ?
            ORDER BY created_at ASC
        """, (template_id,))
        rows = cursor.fetchall()

    return [
        {
            "id": row["id"],
            "name": row["name"],
            "options": json.loads(row["options_json"])
        }
        for row in rows
    ]


# ============================================
#  Movie Cache Operations
# ============================================

def upsert_movie_cache(
    rating_key: str,
    title: str,
    year: Optional[int],
    added_at: Optional[int],
    tmdb_id: Optional[int] = None,
    poster_url: Optional[str] = None,
    labels: Optional[List[str]] = None,
    library_id: str = "default",
    edition: Optional[str] = None,
    logo_url: Optional[str] = None,
    art_url: Optional[str] = None,
    square_art_url: Optional[str] = None,
) -> None:
    """Insert or update cached movie metadata."""
    labels_json = json.dumps(labels or [])
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO movie_cache (rating_key, title, year, added_at, tmdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, updated_at, library_id, edition)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                title = excluded.title,
                year = excluded.year,
                added_at = excluded.added_at,
                tmdb_id = COALESCE(excluded.tmdb_id, movie_cache.tmdb_id),
                poster_url = COALESCE(excluded.poster_url, movie_cache.poster_url),
                logo_url = COALESCE(excluded.logo_url, movie_cache.logo_url),
                art_url = COALESCE(excluded.art_url, movie_cache.art_url),
                square_art_url = COALESCE(excluded.square_art_url, movie_cache.square_art_url),
                labels_json = CASE
                    WHEN excluded.labels_json IS NOT NULL THEN excluded.labels_json
                    ELSE movie_cache.labels_json
                END,
                library_id = COALESCE(excluded.library_id, movie_cache.library_id),
                edition = COALESCE(excluded.edition, movie_cache.edition),
                updated_at = CURRENT_TIMESTAMP
        """, (rating_key, title, year, added_at, tmdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, library_id, edition))


def get_movie_labels(rating_key: str) -> List[str]:
    """Return current cached labels for a movie (empty list if not found)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT labels_json FROM movie_cache WHERE rating_key = ?", (rating_key,))
        row = cursor.fetchone()
        if row and row["labels_json"]:
            return json.loads(row["labels_json"])
        return []


def get_tv_labels(rating_key: str) -> List[str]:
    """Return current cached labels for a TV show (empty list if not found)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT labels_json FROM tv_cache WHERE rating_key = ?", (rating_key,))
        row = cursor.fetchone()
        if row and row["labels_json"]:
            return json.loads(row["labels_json"])
        return []


def update_movie_labels(rating_key: str, labels: List[str], library_id: str = "default") -> None:
    """Update labels for a cached movie."""
    labels_json = json.dumps(labels)
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE movie_cache
            SET labels_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (labels_json, rating_key, library_id))


def update_movie_tmdb(rating_key: str, tmdb_id: Optional[int], library_id: str = "default") -> None:
    """Update TMDB id for a cached movie."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE movie_cache
            SET tmdb_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (tmdb_id, rating_key, library_id))


def update_movie_poster(rating_key: str, poster_url: Optional[str], library_id: str = "default") -> None:
    """Update poster url for a cached movie."""
    with get_db() as conn:
        cursor = conn.cursor()
        # v2.3.0-beta.22: every picture shown came through here, so an
        # unchanged address is only read, not written.
        row = cursor.execute("SELECT poster_url FROM movie_cache WHERE rating_key = ?", (rating_key,)).fetchone()
        if row is None or row["poster_url"] == poster_url:
            return
        cursor.execute("""
            UPDATE movie_cache
            SET poster_url = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (poster_url, rating_key, library_id))


def update_movie_logo_url(rating_key: str, logo_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE movie_cache SET logo_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (logo_url, rating_key)
        )


def update_movie_art_url(rating_key: str, art_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE movie_cache SET art_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (art_url, rating_key)
        )


def update_movie_square_art_url(rating_key: str, square_art_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE movie_cache SET square_art_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (square_art_url, rating_key)
        )


def get_mirror_sync_hashes(source_server_id: str, source_rating_key: str, asset_type: str) -> Dict[str, tuple]:
    """{target_server_id: (target_rating_key, source_hash)} for one source item + asset type."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT target_server_id, target_rating_key, source_hash FROM mirror_sync_state "
            "WHERE source_server_id = ? AND source_rating_key = ? AND asset_type = ?",
            (source_server_id, str(source_rating_key), asset_type),
        ).fetchall()
    return {r[0]: (r[1], r[2]) for r in rows}


def record_mirror_sync(source_server_id: str, source_rating_key: str, asset_type: str,
                       target_server_id: str, target_rating_key: str, source_hash: str) -> None:
    """Remember that this source image (by hash) was copied to this target item."""
    with get_db() as conn:
        conn.execute("""
            INSERT INTO mirror_sync_state
                (source_server_id, source_rating_key, asset_type, target_server_id, target_rating_key, source_hash, synced_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(source_server_id, source_rating_key, asset_type, target_server_id) DO UPDATE SET
                target_rating_key = excluded.target_rating_key,
                source_hash = excluded.source_hash,
                synced_at = CURRENT_TIMESTAMP
        """, (source_server_id, str(source_rating_key), asset_type, target_server_id, str(target_rating_key), source_hash))


# ---------------------------------------------------------------------------
# Overlay refresh state (Quirk #166)
# ---------------------------------------------------------------------------

def _season_db(season_index: Optional[int]) -> int:
    return -1 if season_index is None else int(season_index)


# v2.2.0-beta.33: the layer looks ("_designs") a tracked poster was drawn with
# are stored once in overlay_designs; the row's options keep "ref:<hash>" in
# their place (pj's 2,743 rows held about 60 different looks, 4.8 MB of copies).
# overlay_designs_in() puts the very same dict back in the same place, so every
# reader sees what it saw before. The hash is of the JSON text itself, so a
# look stored once is never changed afterwards.
_DESIGNS_REF = "ref:"
_designs_cache: Dict[str, Any] = {}
_designs_ready: set = set()


def _ensure_designs_table(conn) -> None:
    where = str(DB_PATH)
    if where in _designs_ready:
        return
    conn.execute("CREATE TABLE IF NOT EXISTS overlay_designs (ref TEXT PRIMARY KEY, look_json TEXT NOT NULL, "
                 "created_at REAL)")
    _designs_ready.add(where)


def overlay_designs_out(conn, options: Dict[str, Any]) -> Dict[str, Any]:
    """`options` to store: a non-empty "_designs" dict is saved in
    overlay_designs (in the caller's transaction) and replaced by its
    reference. The caller's dict isn't changed."""
    looks = options.get("_designs") if isinstance(options, dict) else None
    if not isinstance(looks, dict) or not looks:
        return options
    import hashlib
    text = json.dumps(looks)
    ref = _DESIGNS_REF + hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
    _ensure_designs_table(conn)
    conn.execute("INSERT OR IGNORE INTO overlay_designs (ref, look_json, created_at) VALUES (?, ?, ?)",
                 (ref, text, time.time()))
    if len(_designs_cache) > 5000:
        _designs_cache.clear()
    _designs_cache.setdefault(ref, text)
    return {k: (ref if k == "_designs" else v) for k, v in options.items()}


def overlay_designs_in(options: Any, conn=None) -> Any:
    """Stored options with a "_designs" reference replaced by the looks it
    stands for (rows stored before v2.2.0-beta.33 hold the looks themselves).
    A reference whose looks are missing reads as {} (only the wording of a
    change reason uses them)."""
    if not isinstance(options, dict):
        return options
    ref = options.get("_designs")
    if not isinstance(ref, str) or not ref.startswith(_DESIGNS_REF):
        return options
    text = _designs_cache.get(ref)
    if text is None:
        try:
            if conn is not None:
                row = conn.execute("SELECT look_json FROM overlay_designs WHERE ref = ?", (ref,)).fetchone()
            else:
                with get_db() as c:
                    row = c.execute("SELECT look_json FROM overlay_designs WHERE ref = ?", (ref,)).fetchone()
        except sqlite3.Error:
            row = None
        if row:
            text = row[0]
            if len(_designs_cache) > 5000:
                _designs_cache.clear()
            _designs_cache[ref] = text
    try:
        looks = json.loads(text) if text else {}
    except ValueError:
        looks = {}
    options["_designs"] = looks  # same key, same place in the dict
    return options


def prune_overlay_designs(min_age_seconds: float = 86400) -> int:
    """Drop stored looks no tracked poster refers to any more. Looks stored in
    the last day are kept, and the check and delete are one write transaction,
    so a poster saved at the same time can't lose its looks."""
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='overlay_designs'").fetchone():
            return 0
        conn.execute("BEGIN IMMEDIATE")
        used = set()
        for (raw,) in conn.execute("SELECT options_json FROM overlay_state WHERE options_json LIKE '%\"_designs\": \"ref:%'"):
            try:
                ref = (json.loads(raw) or {}).get("_designs")
            except (ValueError, AttributeError):
                continue
            if isinstance(ref, str):
                used.add(ref)
        old = [r[0] for r in conn.execute("SELECT ref FROM overlay_designs WHERE COALESCE(created_at, 0) < ?",
                                          (time.time() - min_age_seconds,))]
        gone = [r for r in old if r not in used]
        for i in range(0, len(gone), 500):
            part = gone[i:i + 500]
            conn.execute(f"DELETE FROM overlay_designs WHERE ref IN ({','.join('?' * len(part))})", part)
    for r in gone:
        _designs_cache.pop(r, None)
    return len(gone)


def upsert_overlay_state(row: Dict[str, Any]) -> None:
    """Insert/replace one sent poster's overlay inputs. `row` keys match the
    overlay_state columns; options/summary are passed as Python objects."""
    with get_db() as conn:
        conn.execute("""
            INSERT INTO overlay_state
                (server_id, rating_key, season_index, media_type, library_id, tmdb_id, title, year,
                 meta_rating_key, template_id, preset_id, background_url, logo_url,
                 options_json, summary_json, signature, is_collection, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(server_id, rating_key, season_index) DO UPDATE SET
                media_type = excluded.media_type, library_id = excluded.library_id,
                tmdb_id = excluded.tmdb_id, title = excluded.title, year = excluded.year,
                meta_rating_key = excluded.meta_rating_key, template_id = excluded.template_id,
                preset_id = excluded.preset_id, background_url = excluded.background_url,
                logo_url = excluded.logo_url, options_json = excluded.options_json,
                summary_json = excluded.summary_json, signature = excluded.signature,
                is_collection = excluded.is_collection, updated_at = CURRENT_TIMESTAMP
        """, (
            row["server_id"], str(row["rating_key"]), _season_db(row.get("season_index")),
            row.get("media_type") or "movie", str(row["library_id"]) if row.get("library_id") is not None else None,
            row.get("tmdb_id"), row.get("title"), row.get("year"),
            str(row.get("meta_rating_key") or row["rating_key"]), row["template_id"], row.get("preset_id"),
            row.get("background_url"), row.get("logo_url"),
            json.dumps(overlay_designs_out(conn, row.get("options") or {})), json.dumps(row.get("summary") or []),
            row["signature"], 1 if row.get("is_collection") else 0,
        ))


def set_overlay_state_overlay_lists(server_id: str, rating_key: str, season_index: Optional[int],
                                    ids: List[str], below: List[str]) -> None:
    """Replace one tracked poster's overlay lists in its options snapshot,
    leaving every other option and column as it is. Used when a preset's
    overlays change and the poster should follow them on its next refresh."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT options_json FROM overlay_state WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (server_id, str(rating_key), _season_db(season_index)),
        ).fetchone()
        if not row:
            return
        try:
            options = json.loads(row["options_json"] or "{}")
        except Exception:
            options = {}
        options["overlay_config_ids"] = list(ids)
        options["overlay_config_ids_below"] = list(below)
        conn.execute(
            "UPDATE overlay_state SET options_json = ? WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (json.dumps(options), server_id, str(rating_key), _season_db(season_index)),
        )


def get_overlay_state(server_id: str, rating_key: str, season_index: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """One tracked poster's overlay record, or None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM overlay_state WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (server_id, str(rating_key), _season_db(season_index)),
        ).fetchone()
    return _overlay_state_row(row) if row else None


def delete_overlay_state(server_id: str, rating_key: str, season_index: Optional[int] = None) -> None:
    with get_db() as conn:
        conn.execute(
            "DELETE FROM overlay_state WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (server_id, str(rating_key), _season_db(season_index)),
        )


def _overlay_state_row(r) -> Dict[str, Any]:
    d = dict(r)
    d["season_index"] = None if d.get("season_index") in (None, -1) else d["season_index"]
    try:
        d["options"] = overlay_designs_in(json.loads(d.pop("options_json") or "{}"))
    except Exception:
        d["options"] = {}
    try:
        d["summary"] = json.loads(d.pop("summary_json") or "[]")
    except Exception:
        d["summary"] = []
    d["is_collection"] = bool(d.get("is_collection"))
    return d


def get_overlay_state_by_tmdb(server_id: str, media_type: str, tmdb_id, season_index: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """The most recently sent tracked poster for a TMDb id on a server, or None."""
    if not tmdb_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT server_id, rating_key, season_index FROM overlay_state WHERE server_id = ? AND media_type = ? "
            "AND tmdb_id = ? AND season_index = ? AND is_collection = 0 ORDER BY updated_at DESC LIMIT 1",
            (server_id, media_type, int(tmdb_id), _season_db(season_index)),
        ).fetchone()
    if not row:
        return None
    return get_overlay_state(row["server_id"], row["rating_key"], season_index)


def get_overlay_states(pairs: List[tuple]) -> List[Dict[str, Any]]:
    """Every tracked poster in the given (server_id, library_id) pairs."""
    if not pairs:
        return []
    clause = " OR ".join("(server_id = ? AND library_id = ?)" for _ in pairs)
    params: List[Any] = []
    for sid, lid in pairs:
        params += [sid, str(lid)]
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT * FROM overlay_state WHERE {clause} ORDER BY title COLLATE NOCASE, season_index",
            params,
        ).fetchall()
    return [_overlay_state_row(r) for r in rows]


def get_all_overlay_states() -> List[Dict[str, Any]]:
    """Every tracked poster, on every server."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM overlay_state").fetchall()
    return [_overlay_state_row(r) for r in rows]


def count_overlay_states(pairs: List[tuple]) -> int:
    if not pairs:
        return 0
    clause = " OR ".join("(server_id = ? AND library_id = ?)" for _ in pairs)
    params: List[Any] = []
    for sid, lid in pairs:
        params += [sid, str(lid)]
    with get_db() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM overlay_state WHERE {clause}", params).fetchone()[0]


def park_overlay_state(server_id: str, rating_key: str, season_index: Optional[int] = None) -> bool:
    """Move a tracked poster whose item is gone into overlay_state_parked,
    so it can be re-attached if the title comes back under a new id."""
    row = get_overlay_state(server_id, rating_key, season_index)
    if not row:
        return False
    with get_db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO overlay_state_parked (server_id, rating_key, season_index, library_id, row_json, parked_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (server_id, str(rating_key), _season_db(season_index),
              str(row["library_id"]) if row.get("library_id") is not None else None,
              json.dumps(row, default=str)))
        conn.execute(
            "DELETE FROM overlay_state WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (server_id, str(rating_key), _season_db(season_index)),
        )
    return True


def get_parked_overlay_states(pairs: List[tuple]) -> List[Dict[str, Any]]:
    """Parked tracked posters in the given (server_id, library_id) pairs.
    Each dict is the original overlay_state row plus parked_at."""
    if not pairs:
        return []
    clause = " OR ".join("(server_id = ? AND library_id = ?)" for _ in pairs)
    params: List[Any] = []
    for sid, lid in pairs:
        params += [sid, str(lid)]
    with get_db() as conn:
        try:
            rows = conn.execute(f"SELECT row_json, parked_at FROM overlay_state_parked WHERE {clause}", params).fetchall()
        except sqlite3.OperationalError:
            return []
    out = []
    for r in rows:
        try:
            d = json.loads(r["row_json"])
        except Exception:
            continue
        d["parked_at"] = r["parked_at"]
        out.append(d)
    return out


def delete_parked_overlay_state(server_id: str, rating_key: str, season_index: Optional[int] = None) -> None:
    with get_db() as conn:
        conn.execute(
            "DELETE FROM overlay_state_parked WHERE server_id = ? AND rating_key = ? AND season_index = ?",
            (server_id, str(rating_key), _season_db(season_index)),
        )


def cached_item_ids(pairs: List[tuple]) -> set:
    """{(server_id, item id)} of every movie and show the scan cache has in the
    given (server_id, library_id) pairs."""
    out: set = set()
    with get_db() as conn:
        for sid, lib in pairs:
            for table in ("movie_cache", "tv_cache"):
                out.update((sid, str(r[0])) for r in conn.execute(
                    f"SELECT rating_key FROM {table} WHERE server_id = ? AND library_id = ?", (sid, str(lib))))
    return out


def find_cached_key_by_tmdb(server_id: str, library_id: Optional[str], media_type: str, tmdb_id: int) -> Optional[str]:
    """The current cached item id for a TMDb id on one server/library (the
    scan cache), or None."""
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    sql = f"SELECT rating_key FROM {table} WHERE server_id = ? AND tmdb_id = ?"
    params: List[Any] = [server_id, int(tmdb_id)]
    if library_id is not None:
        sql += " AND library_id = ?"
        params.append(str(library_id))
    with get_db() as conn:
        row = conn.execute(sql + " LIMIT 1", params).fetchone()
    return str(row["rating_key"]) if row else None


def add_overlay_refresh_log(run_id: str, group_id: Optional[str], entries: List[Dict[str, Any]]) -> None:
    if not entries:
        return
    with get_db() as conn:
        conn.executemany("""
            INSERT INTO overlay_refresh_log (run_id, group_id, server_id, rating_key, season_index, title, status, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [(run_id, group_id, e.get("server_id"), e.get("rating_key"), e.get("season_index"),
               e.get("title"), e.get("status"), e.get("detail")) for e in entries])
        # Keep the log bounded: the last 2000 lines per group.
        conn.execute("""
            DELETE FROM overlay_refresh_log WHERE group_id IS ? AND id NOT IN (
                SELECT id FROM overlay_refresh_log WHERE group_id IS ? ORDER BY id DESC LIMIT 2000
            )
        """, (group_id, group_id))


def get_overlay_refresh_log(group_id: Optional[str], limit: int = 300) -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM overlay_refresh_log WHERE group_id IS ? ORDER BY id DESC LIMIT ?",
            (group_id, int(limit)),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("season_index") == -1:
            d["season_index"] = None
        out.append(d)
    return out


def set_library_group_overlay_refresh(group_id: str, config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Replace one Library Group's `overlayRefresh` config (by group id) and
    save immediately, like set_library_group_mirror_config()."""
    settings_row = _ui_settings_for_write()
    groups = settings_row.get("libraryGroups") or []
    for group in groups:
        if group.get("id") == group_id:
            group["overlayRefresh"] = config
            settings_row["libraryGroups"] = groups
            save_ui_settings(settings_row)
            return group
    return None


def touch_tmdb_last_seen(media_type: str, tmdb_id: Optional[int], season_index: Optional[int] = None) -> None:
    """Mark a TMDb-identified title as confirmed present in the library right now.

    Called during a scan for every currently-present item that has a resolved tmdb_id.
    Deliberately separate from anything poster-render/send related -- this is purely
    "is this title still here," which is what the reuseCachedPosterDays grace period
    actually needs to measure. See tmdb_last_seen's table comment in init_database().
    """
    if not tmdb_id:
        return
    season_key = season_index if season_index is not None else -1
    with get_db() as conn:
        conn.execute("""
            INSERT INTO tmdb_last_seen (media_type, tmdb_id, season_index, last_seen_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(media_type, tmdb_id, season_index) DO UPDATE SET
                last_seen_at = CURRENT_TIMESTAMP
        """, (media_type, tmdb_id, season_key))


def touch_tmdb_last_seen_many(media_type: str, tmdb_ids) -> None:
    """touch_tmdb_last_seen() for many series-level titles in one transaction (v2.2.0:
    a scan used to open one connection per title, about 0.5 ms each)."""
    ids = []
    seen = set()
    for t in tmdb_ids or []:
        if t and t not in seen:
            seen.add(t)
            ids.append(t)
    rows = [(media_type, t, -1) for t in ids]
    if not rows:
        return
    with get_db() as conn:
        conn.executemany("""
            INSERT INTO tmdb_last_seen (media_type, tmdb_id, season_index, last_seen_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(media_type, tmdb_id, season_index) DO UPDATE SET
                last_seen_at = CURRENT_TIMESTAMP
        """, rows)


def get_tmdb_days_since_last_seen(media_type: str, tmdb_id: Optional[int], season_index: Optional[int] = None) -> Optional[float]:
    """Days since a TMDb-identified title was last confirmed present in the library.

    Returns None if we have no record at all (e.g. it was cached before this table
    existed, or has never been seen) -- callers should treat None as "unknown, don't
    trust the cache" rather than "just seen."
    """
    if not tmdb_id:
        return None
    season_key = season_index if season_index is not None else -1
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT (julianday('now') - julianday(last_seen_at)) AS days_since
            FROM tmdb_last_seen
            WHERE media_type = ? AND tmdb_id = ? AND season_index = ?
        """, (media_type, tmdb_id, season_key))
        row = cursor.fetchone()
        if not row or row[0] is None:
            return None
        return float(row[0])


def purge_stale_tmdb_last_seen(max_age_days: float) -> List[Dict[str, Any]]:
    """Delete tmdb_last_seen rows that have been absent longer than max_age_days.

    Returns the deleted rows (media_type/tmdb_id/season_index) so the caller can also
    remove the matching on-disk cached-poster file for each -- this function only owns
    the DB row, not the file (that lives under CONFIG_DIR, config.py's job).
    """
    if max_age_days <= 0:
        return []
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT media_type, tmdb_id, season_index FROM tmdb_last_seen
            WHERE (julianday('now') - julianday(last_seen_at)) > ?
        """, (max_age_days,))
        rows = [{"media_type": r[0], "tmdb_id": r[1], "season_index": (r[2] if r[2] != -1 else None)} for r in cursor.fetchall()]
        if rows:
            cursor.execute("""
                DELETE FROM tmdb_last_seen
                WHERE (julianday('now') - julianday(last_seen_at)) > ?
            """, (max_age_days,))
        return rows


def update_movie_media_info(rating_key: str, video_resolution: Optional[str] = None,
                            audio_codec: Optional[str] = None, audio_channels: Optional[str] = None,
                            video_codec: Optional[str] = None, audio_language: Optional[str] = None,
                            edition: Optional[str] = None) -> None:
    """Update media stream info for a cached movie."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE movie_cache
            SET video_resolution = ?, audio_codec = ?, audio_channels = ?,
                video_codec = ?, audio_language = ?, edition = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ?
        """, (video_resolution, audio_codec, audio_channels, video_codec, audio_language, edition, rating_key))


def get_cached_media_info(rating_key: str) -> Optional[Dict[str, str]]:
    """Get cached media info for a movie or TV show. Returns None if not cached."""
    fields = "video_resolution, audio_codec, audio_channels, video_codec, audio_language, edition"
    with get_db() as conn:
        cursor = conn.cursor()
        # Try movie_cache first
        cursor.execute(
            f"SELECT {fields} FROM movie_cache WHERE rating_key = ?",
            (rating_key,)
        )
        row = cursor.fetchone()
        if not row:
            # Try tv_cache
            cursor.execute(
                f"SELECT {fields} FROM tv_cache WHERE rating_key = ?",
                (rating_key,)
            )
            row = cursor.fetchone()
        if not row:
            # A season: best-episode values stored by the TV scan
            try:
                cursor.execute(
                    "SELECT video_resolution, audio_codec, audio_channels, video_codec, audio_language, "
                    "NULL AS edition FROM season_media_info WHERE rating_key = ?",
                    (rating_key,)
                )
                row = cursor.fetchone()
            except sqlite3.OperationalError:
                row = None
        if not row:
            return None
        # Only return if at least one field is populated
        info: Dict[str, str] = {}
        for field in ("video_resolution", "audio_codec", "audio_channels", "video_codec", "audio_language", "edition"):
            if row[field]:
                info[field] = row[field]
        return info if info else None


def set_season_media_info(server_id: str, show_rating_key: Optional[str], seasons: Dict[str, Dict[str, Any]]) -> None:
    """Store best-episode media info per season ({season_key: info}). With a
    show_rating_key, that show's other stored seasons are removed (they no
    longer exist)."""
    with get_db() as conn:
        if show_rating_key:
            keys = [str(k) for k in seasons]
            placeholders = ",".join("?" * len(keys))
            conn.execute(
                f"DELETE FROM season_media_info WHERE server_id = ? AND show_rating_key = ?"
                + (f" AND rating_key NOT IN ({placeholders})" if keys else ""),
                [server_id, str(show_rating_key), *keys],
            )
        for key, info in seasons.items():
            info = info or {}
            conn.execute("""
                INSERT INTO season_media_info (rating_key, server_id, show_rating_key, video_resolution,
                    video_codec, audio_codec, audio_channels, audio_language, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(rating_key) DO UPDATE SET
                    server_id = excluded.server_id,
                    show_rating_key = COALESCE(excluded.show_rating_key, season_media_info.show_rating_key),
                    video_resolution = excluded.video_resolution, video_codec = excluded.video_codec,
                    audio_codec = excluded.audio_codec, audio_channels = excluded.audio_channels,
                    audio_language = excluded.audio_language, updated_at = CURRENT_TIMESTAMP
            """, (str(key), server_id, str(show_rating_key) if show_rating_key else None,
                  info.get("video_resolution"), info.get("video_codec"), info.get("audio_codec"),
                  info.get("audio_channels"), info.get("audio_language")))


def _cleanup_orphaned_posters(rating_keys: List[str]) -> None:
    """Remove poster files for deleted items."""
    try:
        # Import here to avoid circular dependency
        from . import config
        poster_dir = Path(config.POSTER_CACHE_DIR)
        if not poster_dir.exists():
            return

        removed_count = 0
        for rating_key in rating_keys:
            for ext in ("jpg", "jpeg", "png", "webp"):
                poster_file = poster_dir / f"{rating_key}.{ext}"
                if poster_file.exists():
                    try:
                        poster_file.unlink()
                        removed_count += 1
                        logger.debug("[DB] Deleted orphaned poster: %s", poster_file.name)
                    except OSError as e:
                        logger.warning("[DB] Failed to delete poster %s: %s", poster_file, e)

        if removed_count > 0:
            logger.info("[DB] Removed %d orphaned poster files", removed_count)
    except Exception as e:
        logger.warning("[DB] Failed to clean up orphaned posters: %s", e)


def bulk_refresh_cache(movies: List[Dict[str, Any]], library_id: str = "default") -> None:
    """
    Replace cache entries to match the provided movies list.
    Each movie dict should include rating_key, title, year, added_at, tmdb_id?, poster_url?, labels?.
    Also removes orphaned poster files and label cache entries.

    Plex-only -- see upsert_media_server_movies() for the equivalent used by
    Jellyfin/Emby. Orphan detection/deletion is scoped to server_id='plex-1'
    explicitly (not just library_id) so this can never delete a non-Plex
    row that happens to share the same library_id string as a Plex library
    -- confirmed as a real, reproducible bug during Jellyfin-integration
    testing before this scoping was added, not a theoretical concern. See
    CLAUDE.md Quirk #61.
    """
    keys = [m["rating_key"] for m in movies]
    with get_db() as conn:
        cursor = conn.cursor()

        # Get rating_keys that will be deleted (orphaned entries)
        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM movie_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]
        else:
            cursor.execute("SELECT rating_key FROM movie_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]

        for m in movies:
            labels_json = json.dumps(m.get("labels") or [])
            cursor.execute("""
                INSERT INTO movie_cache (rating_key, title, year, added_at, tmdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, updated_at, library_id, edition)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    tmdb_id = COALESCE(excluded.tmdb_id, movie_cache.tmdb_id),
                    poster_url = COALESCE(excluded.poster_url, movie_cache.poster_url),
                    logo_url = COALESCE(excluded.logo_url, movie_cache.logo_url),
                    art_url = COALESCE(excluded.art_url, movie_cache.art_url),
                    square_art_url = COALESCE(excluded.square_art_url, movie_cache.square_art_url),
                    labels_json = CASE
                        WHEN excluded.labels_json IS NOT NULL THEN excluded.labels_json
                        ELSE movie_cache.labels_json
                    END,
                    library_id = COALESCE(excluded.library_id, movie_cache.library_id),
                    edition = COALESCE(excluded.edition, movie_cache.edition),
                    updated_at = CURRENT_TIMESTAMP
            """, (
                m["rating_key"],
                m["title"],
                m.get("year"),
                m.get("added_at"),
                m.get("tmdb_id"),
                m.get("poster_url"),
                m.get("logo_url"),
                m.get("art_url"),
                m.get("square_art_url"),
                labels_json,
                library_id,
                m.get("edition"),
            ))

        # Drop database entries that are no longer present
        if keys:
            cursor.execute(f"""
                DELETE FROM movie_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])

        # Also delete from label_cache (Plex labels cache)
        if orphaned_keys:
            cursor.execute(f"""
                DELETE FROM label_cache
                WHERE rating_key IN ({",".join("?" for _ in orphaned_keys)})
            """, orphaned_keys)

    # Clean up orphaned poster files on disk
    if orphaned_keys:
        _cleanup_orphaned_posters(orphaned_keys)
        logger.info("[DB] Cleaned up %d orphaned movie entries and posters for library %s", len(orphaned_keys), library_id)


def _coerce_added_at(value) -> Optional[int]:
    """`movie_cache`/`tv_cache.added_at` is meant to always hold Unix epoch
    seconds (Plex's own `addedAt` XML attribute convention -- see
    Movie.addedAt: Optional[int] in schemas.py). Jellyfin's `DateCreated` is
    an ISO 8601 string with .NET-style variable-precision fractional seconds
    (e.g. "2026-06-29T22:27:37.1150226Z") -- JellyfinClient.list_items() now
    converts this to epoch seconds before it's ever written, but this
    defensive read-side coercion also protects any row written before that
    fix, and any future server type that isn't as careful. Never raises --
    an unparseable value returns None rather than letting a bad addedAt
    crash the whole /api/movies or /api/tv-shows response (Pydantic's
    Optional[int] response-model validation has no tolerance for a string
    it can't parse as an int)."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        if value.lstrip("-").isdigit():
            return int(value)
        try:
            from datetime import datetime, timezone
            s = value.rstrip("Z")
            if "." in s:
                main, frac = s.split(".", 1)
                s = f"{main}.{(frac + '000000')[:6]}"
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int(dt.timestamp())
        except (ValueError, TypeError):
            return None
    return None


_MOVIE_CACHE_SELECT_COLUMNS = "rating_key, title, year, added_at, tmdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, updated_at, library_id, edition, server_id"


def _movie_row_to_dict(row) -> Dict[str, Any]:
    try:
        labels = json.loads(row["labels_json"]) if row["labels_json"] else []
    except json.JSONDecodeError:
        labels = []
    return {
        "rating_key": row["rating_key"],
        "title": row["title"],
        "year": row["year"],
        "addedAt": _coerce_added_at(row["added_at"]),
        "tmdb_id": row["tmdb_id"],
        "poster_url": row["poster_url"],
        "logo_url": row["logo_url"] if "logo_url" in row.keys() else None,
        "art_url": row["art_url"] if "art_url" in row.keys() else None,
        "square_art_url": row["square_art_url"] if "square_art_url" in row.keys() else None,
        "labels": labels,
        "updated_at": row["updated_at"],
        "library_id": row["library_id"] if "library_id" in row.keys() else None,
        "edition": row["edition"] if "edition" in row.keys() else None,
        "server_id": row["server_id"] if "server_id" in row.keys() else None,
    }


def get_cached_movies(library_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return cached movies with labels/poster/tmdb if known. Optionally filter by library.

    Deliberately does NOT filter by server_id -- every existing caller assumes
    Plex, and a real Plex/Jellyfin library_id collision is not realistic (Plex
    ids are short digits, Jellyfin's are GUIDs) -- see Quirk #57/#61/#64. For a
    Library Group spanning multiple (server_id, library_id) pairs, use
    get_cached_movies_multi() instead."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute(f"""
                SELECT {_MOVIE_CACHE_SELECT_COLUMNS}
                FROM movie_cache
                WHERE library_id = ?
                ORDER BY COALESCE(updated_at, added_at) DESC
            """, (library_id,))
        else:
            cursor.execute(f"""
                SELECT {_MOVIE_CACHE_SELECT_COLUMNS}
                FROM movie_cache
                ORDER BY COALESCE(updated_at, added_at) DESC
            """)
        rows = cursor.fetchall()

    return [_movie_row_to_dict(row) for row in rows]


def _dedupe_by_tmdb_id(items: List[Dict[str, Any]], preferred_server_id: str = "plex-1") -> List[Dict[str, Any]]:
    """When a Library Group union (get_cached_movies_multi()/_tv_shows_multi())
    returns the same title present on more than one linked server, this
    collapses each tmdb_id group down to a single displayed item instead of
    showing one card per server -- the real fix for the "duplicate cards"
    artifact linking two servers with overlapping libraries would otherwise
    produce. **Rule**: prefer the row matching `preferred_server_id` when one
    exists in the group, otherwise keep whichever row sorts first (already
    most-recently-updated, per the caller's own ORDER BY). `preferred_server_id`
    defaults to `'plex-1'` -- matching this function's original hardcoded
    behavior exactly, so any caller that doesn't pass a real per-group
    `preferredServerId` (config.py's get_library_group_preferred_server(),
    e.g. a future direct call, or a test) still gets today's sensible
    default, not an undefined one. The
    dropped duplicates' server_ids are preserved on the kept row as
    `also_on`, so a per-item badge can still show "also available on
    Jellyfin" even though only one card renders. **Also preserved**: a
    richer `other_servers` list (`[{server_id, rating_key}, ...]`) for the
    same dropped duplicates -- `also_on` alone (just server_id strings) is
    enough for a badge, but the manual editor's per-server "Current
    Poster/Logo" preview toggle and multi-server send picker need each other
    server's own rating_key too, to actually fetch/send against it (see
    CLAUDE.md's Phase 4b editor-parity Quirk). Items with no tmdb_id (can't
    be matched to anything) are never touched -- kept exactly as-is, one card
    each, matching pre-dedup behavior."""
    by_tmdb: Dict[Any, List[Dict[str, Any]]] = {}
    no_tmdb: List[Dict[str, Any]] = []
    order: List[Any] = []
    for item in items:
        tmdb_id = item.get("tmdb_id")
        if not tmdb_id:
            item["also_on"] = []
            item["other_servers"] = []
            no_tmdb.append(item)
            continue
        if tmdb_id not in by_tmdb:
            by_tmdb[tmdb_id] = []
            order.append(tmdb_id)
        by_tmdb[tmdb_id].append(item)

    deduped: List[Dict[str, Any]] = []
    for tmdb_id in order:
        group = by_tmdb[tmdb_id]
        if len(group) == 1:
            group[0]["also_on"] = []
            group[0]["other_servers"] = []
            deduped.append(group[0])
            continue
        winner = next((g for g in group if g.get("server_id") == preferred_server_id), group[0])
        others = [g for g in group if g is not winner and g.get("server_id")]
        winner["also_on"] = [g["server_id"] for g in others]
        winner["other_servers"] = [
            {"server_id": g["server_id"], "rating_key": g.get("rating_key")}
            for g in others if g.get("rating_key")
        ]
        deduped.append(winner)

    return no_tmdb + deduped


def get_cached_movies_multi(pairs: List[tuple], preferred_server_id: Optional[str] = None, merge_items: bool = True) -> List[Dict[str, Any]]:
    """Like get_cached_movies(), but for a Library Group spanning several
    (server_id, library_id) pairs (Quirk #62/#64) -- unions every pair's rows
    into one list, then (when `merge_items` is True, the default) de-duplicates
    by tmdb_id (_dedupe_by_tmdb_id()) so the same movie present on more than
    one linked server shows as one card, not several. `preferred_server_id` is
    the caller's already-resolved choice for THIS specific group (config.py's
    get_library_group_preferred_server(), or None when the group has no
    override set) -- this function itself has no settings lookup of its own
    anymore; a single global preference used to live here (Quirk #74's
    automation.preferredPosterServer) but was replaced by a per-group one
    (schemas.py's LibraryGroup.preferredServerId), since one global choice
    wasn't granular enough once an install has more than one linked group at
    once.

    `preferred_server_id` has TWO different meanings depending on
    `merge_items`, matching the same one stored field's dual role in the
    frontend's "Show posters from" dropdown (Quirk #121):
      - merge_items=True (the default): the merge-WINNER. Falls back to
        'plex-1' when unset, matching this function's original hardcoded
        behavior -- see _dedupe_by_tmdb_id().
      - merge_items=False (LibraryGroup.mergeItems, Quirk #120): a FILTER.
        None/empty means "all" (every linked server's copy shows as its own
        card, unfiltered -- the original no-merge behavior). A real
        server_id means "only this server's items" -- every other linked
        server's copy of that same union is dropped entirely before
        returning, with no also_on/other_servers populated either way
        (there's nothing to cross-reference once nothing was ever unioned
        for display)."""
    if not pairs:
        return []
    with get_db() as conn:
        cursor = conn.cursor()
        where_clause = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(pairs))
        params: List[Any] = []
        for server_id, library_id in pairs:
            params.extend([server_id, library_id])
        cursor.execute(f"""
            SELECT {_MOVIE_CACHE_SELECT_COLUMNS}
            FROM movie_cache
            WHERE {where_clause}
            ORDER BY COALESCE(updated_at, added_at) DESC
        """, params)
        rows = cursor.fetchall()

    items = [_movie_row_to_dict(row) for row in rows]
    if not merge_items:
        if preferred_server_id:
            items = [item for item in items if item.get("server_id") == preferred_server_id]
        return items
    return _dedupe_by_tmdb_id(items, preferred_server_id or "plex-1")


def get_movie_cache_stats(library_id: Optional[str] = None) -> Dict[str, Any]:
    """Return count and last updated timestamp for movie_cache."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM movie_cache WHERE library_id = ?", (library_id,))
        else:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM movie_cache")
        row = cursor.fetchone()
    return {"count": row["cnt"] if row else 0, "max_updated": row["max_updated"] if row else None}


def clear_movie_cache(library_id: Optional[str] = None) -> None:
    """Delete rows from movie_cache. If library_id provided, only clear that
    library -- currently only ever called for a Plex library ("remove this
    library" flow, Quirk #33), so scoped to server_id='plex-1' whenever a
    library_id is given, for the same cross-server library_id-collision
    reason as bulk_refresh_cache() (Quirk #61). No library_id (the full
    "clear all cache" admin action) deliberately still clears every server's
    rows -- that's a genuine full reset, not a single-library operation."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("DELETE FROM movie_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            logger.info("[DB] Cleared movie_cache for library %s", library_id)
        else:
            cursor.execute("DELETE FROM movie_cache")
            logger.info("[DB] Cleared movie_cache")


# ============================================
#  TV Cache Operations
# ============================================

def upsert_tv_cache(
    rating_key: str,
    title: str,
    year: Optional[int],
    added_at: Optional[int],
    tmdb_id: Optional[int] = None,
    tvdb_id: Optional[int] = None,
    poster_url: Optional[str] = None,
    labels: Optional[List[str]] = None,
    seasons: Optional[List[Dict[str, Any]]] = None,
    library_id: str = "default",
    edition: Optional[str] = None,
    logo_url: Optional[str] = None,
    art_url: Optional[str] = None,
    square_art_url: Optional[str] = None,
) -> None:
    """Insert or update cached TV show metadata."""
    labels_json = json.dumps(labels or [])
    seasons_json = json.dumps(seasons or [])
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO tv_cache (rating_key, title, year, added_at, tmdb_id, tvdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, seasons_json, updated_at, library_id, edition)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                title = excluded.title,
                year = excluded.year,
                added_at = excluded.added_at,
                tmdb_id = COALESCE(excluded.tmdb_id, tv_cache.tmdb_id),
                tvdb_id = COALESCE(excluded.tvdb_id, tv_cache.tvdb_id),
                poster_url = COALESCE(excluded.poster_url, tv_cache.poster_url),
                logo_url = COALESCE(excluded.logo_url, tv_cache.logo_url),
                art_url = COALESCE(excluded.art_url, tv_cache.art_url),
                square_art_url = COALESCE(excluded.square_art_url, tv_cache.square_art_url),
                labels_json = CASE
                    WHEN excluded.labels_json IS NOT NULL THEN excluded.labels_json
                    ELSE tv_cache.labels_json
                END,
                seasons_json = CASE
                    WHEN excluded.seasons_json IS NOT NULL THEN excluded.seasons_json
                    ELSE tv_cache.seasons_json
                END,
                library_id = COALESCE(excluded.library_id, tv_cache.library_id),
                edition = COALESCE(excluded.edition, tv_cache.edition),
                updated_at = CURRENT_TIMESTAMP
        """, (rating_key, title, year, added_at, tmdb_id, tvdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, seasons_json, library_id, edition))


def update_tv_labels(rating_key: str, labels: List[str], library_id: str = "default") -> None:
    labels_json = json.dumps(labels)
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE tv_cache
            SET labels_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (labels_json, rating_key, library_id))


def update_tv_tmdb(rating_key: str, tmdb_id: Optional[int], library_id: str = "default") -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE tv_cache
            SET tmdb_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (tmdb_id, rating_key, library_id))


def update_tv_tvdb(rating_key: str, tvdb_id: Optional[int], library_id: str = "default") -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE tv_cache
            SET tvdb_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (tvdb_id, rating_key, library_id))


def update_tv_poster(rating_key: str, poster_url: Optional[str], library_id: str = "default") -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        # v2.3.0-beta.22: every picture shown came through here, so an
        # unchanged address is only read, not written.
        row = cursor.execute("SELECT poster_url FROM tv_cache WHERE rating_key = ?", (rating_key,)).fetchone()
        if row is None or row["poster_url"] == poster_url:
            return
        cursor.execute("""
            UPDATE tv_cache
            SET poster_url = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (poster_url, rating_key, library_id))


def update_tv_logo_url(rating_key: str, logo_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE tv_cache SET logo_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (logo_url, rating_key)
        )


def update_tv_art_url(rating_key: str, art_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE tv_cache SET art_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (art_url, rating_key)
        )


def update_tv_square_art_url(rating_key: str, square_art_url: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE tv_cache SET square_art_url = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ?",
            (square_art_url, rating_key)
        )


def update_tv_seasons(rating_key: str, seasons: List[Dict[str, Any]], library_id: str = "default") -> None:
    seasons_json = json.dumps(seasons or [])
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE tv_cache
            SET seasons_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ? AND library_id = COALESCE(library_id, ?)
        """, (seasons_json, rating_key, library_id))


def update_tv_media_info(rating_key: str, video_resolution: Optional[str] = None,
                         audio_codec: Optional[str] = None, audio_channels: Optional[str] = None,
                         video_codec: Optional[str] = None, audio_language: Optional[str] = None,
                         edition: Optional[str] = None) -> None:
    """Update media stream info for a cached TV show."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE tv_cache
            SET video_resolution = ?, audio_codec = ?, audio_channels = ?,
                video_codec = ?, audio_language = ?, edition = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE rating_key = ?
        """, (video_resolution, audio_codec, audio_channels, video_codec, audio_language, edition, rating_key))


def bulk_refresh_tv_cache(shows: List[Dict[str, Any]], library_id: str = "default") -> None:
    """
    Replace cache entries to match the provided TV shows list.
    Also removes orphaned poster files and label cache entries.

    Plex-only -- see upsert_media_server_tv_shows() for Jellyfin/Emby. Same
    server_id='plex-1' orphan-scoping fix as bulk_refresh_cache() above, for
    the same reason -- see CLAUDE.md Quirk #61.
    """
    keys = [m["rating_key"] for m in shows]
    with get_db() as conn:
        cursor = conn.cursor()

        # Get rating_keys that will be deleted (orphaned entries)
        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM tv_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]
        else:
            cursor.execute("SELECT rating_key FROM tv_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]

        for m in shows:
            labels_json = json.dumps(m.get("labels") or [])
            seasons_json = json.dumps(m.get("seasons") or [])
            cursor.execute("""
                INSERT INTO tv_cache (rating_key, title, year, added_at, tmdb_id, tvdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, seasons_json, updated_at, library_id, edition)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    tmdb_id = COALESCE(excluded.tmdb_id, tv_cache.tmdb_id),
                    tvdb_id = COALESCE(excluded.tvdb_id, tv_cache.tvdb_id),
                    poster_url = COALESCE(excluded.poster_url, tv_cache.poster_url),
                    logo_url = COALESCE(excluded.logo_url, tv_cache.logo_url),
                    art_url = COALESCE(excluded.art_url, tv_cache.art_url),
                    square_art_url = COALESCE(excluded.square_art_url, tv_cache.square_art_url),
                    labels_json = CASE
                        WHEN excluded.labels_json IS NOT NULL THEN excluded.labels_json
                        ELSE tv_cache.labels_json
                    END,
                    seasons_json = CASE
                        WHEN excluded.seasons_json IS NOT NULL THEN excluded.seasons_json
                        ELSE tv_cache.seasons_json
                    END,
                    library_id = COALESCE(excluded.library_id, tv_cache.library_id),
                    edition = COALESCE(excluded.edition, tv_cache.edition),
                    updated_at = CURRENT_TIMESTAMP
            """, (
                m["rating_key"],
                m["title"],
                m.get("year"),
                m.get("added_at"),
                m.get("tmdb_id"),
                m.get("tvdb_id"),
                m.get("poster_url"),
                m.get("logo_url"),
                m.get("art_url"),
                m.get("square_art_url"),
                labels_json,
                seasons_json,
                library_id,
                m.get("edition"),
            ))

        # Drop database entries that are no longer present
        if keys:
            cursor.execute(f"""
                DELETE FROM tv_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])

        # Also delete from tv_label_cache (Plex labels cache for TV shows)
        if orphaned_keys:
            cursor.execute(f"""
                DELETE FROM tv_label_cache
                WHERE rating_key IN ({",".join("?" for _ in orphaned_keys)})
            """, orphaned_keys)

    # Clean up orphaned poster files on disk
    if orphaned_keys:
        _cleanup_orphaned_posters(orphaned_keys)
        logger.info("[DB] Cleaned up %d orphaned TV show entries and posters for library %s", len(orphaned_keys), library_id)


def upsert_media_server_movies(server_id: str, library_id: str, movies: List[Dict[str, Any]]) -> Dict[str, int]:
    """Like bulk_refresh_cache() above, but for a non-Plex server (Jellyfin/
    Emby) -- deliberately a SEPARATE function, not a shared one, so scanning
    a new server type can never risk the existing, working Plex scan path
    (bulk_refresh_cache() has no server_id parameter at all; every row it
    writes silently gets the 'plex-1' column default -- calling it for
    Jellyfin data would mislabel it). Explicit about server_id on every
    write, and orphan cleanup is scoped to (server_id, library_id) so it can
    never touch another server's or another library's rows. See CLAUDE.md
    Quirk #61.

    No poster/logo/backdrop/square_art fetching here -- that's separate,
    later work (mirroring fetch_and_cache_poster()'s pattern via
    JellyfinClient.download_image()). This just establishes the library
    membership itself. No on-disk cache-file cleanup either (nothing this
    function writes creates cache files yet)."""
    keys = [m["rating_key"] for m in movies]
    with get_db() as conn:
        cursor = conn.cursor()

        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM movie_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])
        else:
            cursor.execute(
                "SELECT rating_key FROM movie_cache WHERE server_id = ? AND library_id = ?",
                (server_id, library_id),
            )
        # An empty list deletes nothing (below), so nothing counts as removed.
        orphaned_keys = [row["rating_key"] for row in cursor.fetchall()] if keys else []

        inserted = 0
        updated = 0
        for m in movies:
            cursor.execute("SELECT 1 FROM movie_cache WHERE rating_key = ?", (m["rating_key"],))
            existed = cursor.fetchone() is not None
            cursor.execute("""
                INSERT INTO movie_cache (rating_key, server_id, title, year, added_at, tmdb_id, tvdb_id, labels_json, updated_at, library_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    server_id = excluded.server_id,
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    tmdb_id = COALESCE(excluded.tmdb_id, movie_cache.tmdb_id),
                    tvdb_id = COALESCE(excluded.tvdb_id, movie_cache.tvdb_id),
                    library_id = excluded.library_id,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                m["rating_key"], server_id, m["title"], m.get("year"), m.get("added_at"),
                m.get("tmdb_id"), m.get("tvdb_id"), json.dumps(m.get("labels") or []), library_id,
            ))
            updated += 1 if existed else 0
            inserted += 0 if existed else 1

        if keys:
            cursor.execute(f"""
                DELETE FROM movie_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])

    logger.info("[DB] Media server '%s' library '%s': %d movies upserted (%d new, %d updated), %d removed",
                server_id, library_id, len(movies), inserted, updated, len(orphaned_keys))
    return {"inserted": inserted, "updated": updated, "removed": len(orphaned_keys)}


def upsert_media_server_collections(server_id: str, library_id: str, collections: List[Dict[str, Any]]) -> Dict[str, int]:
    """Collection mirror of upsert_media_server_movies() above -- same
    reasoning, same deliberate separation from bulk_refresh_collection_cache()
    (which stays hardcoded to server_id='plex-1' per its own docstring and
    Quirk #61's precedent, so a Jellyfin BoxSet row is never at risk from a
    routine Plex collection scan sharing the same library_id string). Each
    item dict: {rating_key, title, year, added_at, poster_url}."""
    keys = [c["rating_key"] for c in collections]
    with get_db() as conn:
        cursor = conn.cursor()

        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM collection_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])
        else:
            cursor.execute(
                "SELECT rating_key FROM collection_cache WHERE server_id = ? AND library_id = ?",
                (server_id, library_id),
            )
        # An empty list deletes nothing (below), so nothing counts as removed.
        orphaned_keys = [row["rating_key"] for row in cursor.fetchall()] if keys else []

        inserted = 0
        updated = 0
        for c in collections:
            cursor.execute("SELECT 1 FROM collection_cache WHERE rating_key = ?", (c["rating_key"],))
            existed = cursor.fetchone() is not None
            cursor.execute("""
                INSERT INTO collection_cache (rating_key, server_id, title, year, added_at, poster_url, updated_at, library_id)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    server_id = excluded.server_id,
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    poster_url = COALESCE(excluded.poster_url, collection_cache.poster_url),
                    library_id = excluded.library_id,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                c["rating_key"], server_id, c["title"], c.get("year"), c.get("added_at"),
                c.get("poster_url"), library_id,
            ))
            updated += 1 if existed else 0
            inserted += 0 if existed else 1

        if keys:
            cursor.execute(f"""
                DELETE FROM collection_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])

    logger.info("[DB] Media server '%s' library '%s': %d collections upserted (%d new, %d updated), %d removed",
                server_id, library_id, len(collections), inserted, updated, len(orphaned_keys))
    return {"inserted": inserted, "updated": updated, "removed": len(orphaned_keys)}


def upsert_media_server_tv_shows(server_id: str, library_id: str, shows: List[Dict[str, Any]]) -> Dict[str, int]:
    """TV-show mirror of upsert_media_server_movies() above -- same reasoning,
    same deliberate separation from bulk_refresh_tv_cache()."""
    keys = [m["rating_key"] for m in shows]
    with get_db() as conn:
        cursor = conn.cursor()

        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM tv_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])
        else:
            cursor.execute(
                "SELECT rating_key FROM tv_cache WHERE server_id = ? AND library_id = ?",
                (server_id, library_id),
            )
        # An empty list deletes nothing (below), so nothing counts as removed.
        orphaned_keys = [row["rating_key"] for row in cursor.fetchall()] if keys else []

        inserted = 0
        updated = 0
        for m in shows:
            cursor.execute("SELECT 1 FROM tv_cache WHERE rating_key = ?", (m["rating_key"],))
            existed = cursor.fetchone() is not None
            cursor.execute("""
                INSERT INTO tv_cache (rating_key, server_id, title, year, added_at, tmdb_id, tvdb_id, labels_json, updated_at, library_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    server_id = excluded.server_id,
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    tmdb_id = COALESCE(excluded.tmdb_id, tv_cache.tmdb_id),
                    tvdb_id = COALESCE(excluded.tvdb_id, tv_cache.tvdb_id),
                    library_id = excluded.library_id,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                m["rating_key"], server_id, m["title"], m.get("year"), m.get("added_at"),
                m.get("tmdb_id"), m.get("tvdb_id"), json.dumps(m.get("labels") or []), library_id,
            ))
            updated += 1 if existed else 0
            inserted += 0 if existed else 1

        if keys:
            cursor.execute(f"""
                DELETE FROM tv_cache
                WHERE rating_key NOT IN ({",".join("?" for _ in keys)}) AND server_id = ? AND library_id = ?
            """, keys + [server_id, library_id])

    logger.info("[DB] Media server '%s' library '%s': %d TV shows upserted (%d new, %d updated), %d removed",
                server_id, library_id, len(shows), inserted, updated, len(orphaned_keys))
    return {"inserted": inserted, "updated": updated, "removed": len(orphaned_keys)}


def upsert_media_server_movie_single(server_id: str, library_id: str, movie: Dict[str, Any]) -> None:
    """Single-item, NON-destructive counterpart to upsert_media_server_movies()
    above -- a genuine INSERT...ON CONFLICT upsert with NO orphan-cleanup
    DELETE at all. Calling the bulk function with just one item would treat
    every OTHER already-cached row in that (server_id, library_id) pair as
    orphaned and delete it -- it's built for a full-library scan, not a
    single-item write. Built for Phase 8b's webhook pipeline: a Radarr/
    Sonarr-equivalent webhook resolving a brand-new Jellyfin/Emby item needs
    a real cache row (so db.get_server_id_for_rating_key() resolves it
    correctly for the render that follows, and so it shows up in the
    library grid) without touching anything else already cached for that
    library. `movie`: {rating_key, title, year, added_at, tmdb_id, tvdb_id}
    -- title/year/tmdb_id/tvdb_id are typically already known from the
    webhook payload itself (Radarr always includes them), so this almost
    never needs a live metadata fetch just to populate the row."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO movie_cache (rating_key, server_id, title, year, added_at, tmdb_id, tvdb_id, labels_json, updated_at, library_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                server_id = excluded.server_id,
                title = excluded.title,
                year = excluded.year,
                added_at = COALESCE(excluded.added_at, movie_cache.added_at),
                tmdb_id = COALESCE(excluded.tmdb_id, movie_cache.tmdb_id),
                tvdb_id = COALESCE(excluded.tvdb_id, movie_cache.tvdb_id),
                library_id = excluded.library_id,
                updated_at = CURRENT_TIMESTAMP
        """, (
            movie["rating_key"], server_id, movie["title"], movie.get("year"), movie.get("added_at"),
            movie.get("tmdb_id"), movie.get("tvdb_id"), json.dumps(movie.get("labels") or []), library_id,
        ))
    logger.info("[DB] Media server '%s' library '%s': single movie upserted (rating_key=%s)", server_id, library_id, movie["rating_key"])


def upsert_media_server_tv_show_single(server_id: str, library_id: str, show: Dict[str, Any]) -> None:
    """TV-show mirror of upsert_media_server_movie_single() above -- same
    reasoning, same deliberate separation from upsert_media_server_tv_shows()'s
    destructive orphan-cleanup. `show`: {rating_key, title, year, added_at,
    tmdb_id, tvdb_id}."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO tv_cache (rating_key, server_id, title, year, added_at, tmdb_id, tvdb_id, labels_json, updated_at, library_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                server_id = excluded.server_id,
                title = excluded.title,
                year = excluded.year,
                added_at = COALESCE(excluded.added_at, tv_cache.added_at),
                tmdb_id = COALESCE(excluded.tmdb_id, tv_cache.tmdb_id),
                tvdb_id = COALESCE(excluded.tvdb_id, tv_cache.tvdb_id),
                library_id = excluded.library_id,
                updated_at = CURRENT_TIMESTAMP
        """, (
            show["rating_key"], server_id, show["title"], show.get("year"), show.get("added_at"),
            show.get("tmdb_id"), show.get("tvdb_id"), json.dumps(show.get("labels") or []), library_id,
        ))
    logger.info("[DB] Media server '%s' library '%s': single TV show upserted (rating_key=%s)", server_id, library_id, show["rating_key"])


_TV_CACHE_SELECT_COLUMNS = "rating_key, title, year, added_at, tmdb_id, tvdb_id, poster_url, logo_url, art_url, square_art_url, labels_json, seasons_json, updated_at, library_id, edition, server_id"


def _tv_row_to_dict(row) -> Dict[str, Any]:
    try:
        labels = json.loads(row["labels_json"]) if row["labels_json"] else []
    except json.JSONDecodeError:
        labels = []
    try:
        seasons = json.loads(row["seasons_json"]) if row["seasons_json"] else []
    except json.JSONDecodeError:
        seasons = []
    return {
        "rating_key": row["rating_key"],
        "title": row["title"],
        "year": row["year"],
        "addedAt": _coerce_added_at(row["added_at"]),
        "tmdb_id": row["tmdb_id"],
        "tvdb_id": row["tvdb_id"] if "tvdb_id" in row.keys() else None,
        "poster_url": row["poster_url"],
        "logo_url": row["logo_url"] if "logo_url" in row.keys() else None,
        "art_url": row["art_url"] if "art_url" in row.keys() else None,
        "square_art_url": row["square_art_url"] if "square_art_url" in row.keys() else None,
        "labels": labels,
        "seasons": seasons,
        "updated_at": row["updated_at"],
        "library_id": row["library_id"] if "library_id" in row.keys() else None,
        "edition": row["edition"] if "edition" in row.keys() else None,
        "server_id": row["server_id"] if "server_id" in row.keys() else None,
    }


def get_cached_tv_shows(library_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """See get_cached_movies()'s docstring -- identical server_id-agnostic
    single-library behavior; use get_cached_tv_shows_multi() for a Library
    Group spanning several (server_id, library_id) pairs."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute(f"""
                SELECT {_TV_CACHE_SELECT_COLUMNS}
                FROM tv_cache
                WHERE library_id = ?
                ORDER BY COALESCE(updated_at, added_at) DESC
            """, (library_id,))
        else:
            cursor.execute(f"""
                SELECT {_TV_CACHE_SELECT_COLUMNS}
                FROM tv_cache
                ORDER BY COALESCE(updated_at, added_at) DESC
            """)
        rows = cursor.fetchall()

    return [_tv_row_to_dict(row) for row in rows]


def set_library_group_collection_overrides(group_id: str, overrides: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Replaces one Library Group's collectionMatchOverrides and saves
    immediately (the Collections page's matching window saves on its own,
    like the grid's other live controls). Returns the updated group, or None
    if no group has that id."""
    settings_row = _ui_settings_for_write()
    groups = settings_row.get("libraryGroups") or []
    for group in groups:
        if group.get("id") == group_id:
            group["collectionMatchOverrides"] = {k: v for k, v in overrides.items() if k and v}
            settings_row["libraryGroups"] = groups
            save_ui_settings(settings_row)
            return group
    return None


def set_library_group_preferred_server(server_id: str, library_id: str, media_type: str, preferred_server_id: str) -> Optional[Dict[str, Any]]:
    """Updates just one Library Group's `preferredServerId` in place and saves
    immediately -- backs the Movies/TV grid toolbar's live "prefer" dropdown
    (Quirk #85), which persists on every change like the page's other
    controls, unlike every other Library Group field (name, auto-generate,
    labels), which is only edited via Settings -> Library groups and saved on that
    page's own Save button. Returns the updated group dict, or None if no
    group matches the given (server_id, library_id, media_type)."""
    settings_row = _ui_settings_for_write()
    groups = settings_row.get("libraryGroups") or []
    updated_group = None
    for group in groups:
        if group.get("mediaType") != media_type:
            continue
        members = group.get("members") or []
        if any(m.get("serverId") == server_id and m.get("libraryId") == str(library_id) for m in members):
            group["preferredServerId"] = preferred_server_id
            updated_group = group
            break
    if updated_group is None:
        return None
    settings_row["libraryGroups"] = groups
    save_ui_settings(settings_row)
    return updated_group


def set_library_group_merge_items(server_id: str, library_id: str, media_type: str, merge_items: bool) -> Optional[Dict[str, Any]]:
    """Updates just one Library Group's `mergeItems` in place and saves
    immediately -- same "identify the group, mutate one field, save now"
    pattern as set_library_group_preferred_server() above, applied to the
    Merge Items checkbox (Quirk #120/#121) instead of gating it behind
    Settings' own Save button. Added specifically so toggling it can never be
    lost by navigating away without clicking Save, or by the confirm-leave
    dialog being dismissed the wrong way -- the checkbox now behaves exactly
    like its sibling "Show posters from" control. Returns the updated group
    dict, or None if no group matches the given (server_id, library_id,
    media_type)."""
    settings_row = _ui_settings_for_write()
    groups = settings_row.get("libraryGroups") or []
    updated_group = None
    for group in groups:
        if group.get("mediaType") != media_type:
            continue
        members = group.get("members") or []
        if any(m.get("serverId") == server_id and m.get("libraryId") == str(library_id) for m in members):
            group["mergeItems"] = merge_items
            updated_group = group
            break
    if updated_group is None:
        return None
    settings_row["libraryGroups"] = groups
    save_ui_settings(settings_row)
    return updated_group


def set_library_group_mirror_config(server_id: str, library_id: str, media_type: str, mirror_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Updates just one Library Group's `mirror` config in place and saves
    immediately (Quirk #123's Media Mirror feature) -- same "identify the
    group via a (server_id, library_id, media_type) triple, mutate one
    field, save now" pattern as set_library_group_preferred_server() above,
    since Media Mirror is edited from its own dedicated view (routed the
    same way Logos/Backdrops/Square Art already are), not gated behind
    Settings' own Save button. `mirror_config` replaces the group's whole
    `mirror` dict wholesale (the frontend always sends the complete object,
    matching this project's established settings-save convention -- Quirk
    #84's own round-trip test caught a bare-partial-payload bug from
    assuming otherwise). Returns the updated group dict, or None if no group
    matches."""
    settings_row = _ui_settings_for_write()
    groups = settings_row.get("libraryGroups") or []
    updated_group = None
    for group in groups:
        if group.get("mediaType") != media_type:
            continue
        members = group.get("members") or []
        if any(m.get("serverId") == server_id and m.get("libraryId") == str(library_id) for m in members):
            group["mirror"] = mirror_config
            updated_group = group
            break
    if updated_group is None:
        return None
    settings_row["libraryGroups"] = groups
    save_ui_settings(settings_row)
    return updated_group


def get_cached_tv_shows_multi(pairs: List[tuple], preferred_server_id: Optional[str] = None, merge_items: bool = True) -> List[Dict[str, Any]]:
    """TV mirror of get_cached_movies_multi() -- see its docstring and
    _dedupe_by_tmdb_id()'s for the Library Group union + de-duplication
    behavior, the `preferred_server_id` parameter's own docstring for the
    dual merge-winner/filter meaning it has depending on `merge_items`
    (Quirk #121), and `merge_items` for the per-group opt-out of the dedup
    step entirely."""
    if not pairs:
        return []
    with get_db() as conn:
        cursor = conn.cursor()
        where_clause = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(pairs))
        params: List[Any] = []
        for server_id, library_id in pairs:
            params.extend([server_id, library_id])
        cursor.execute(f"""
            SELECT {_TV_CACHE_SELECT_COLUMNS}
            FROM tv_cache
            WHERE {where_clause}
            ORDER BY COALESCE(updated_at, added_at) DESC
        """, params)
        rows = cursor.fetchall()

    items = [_tv_row_to_dict(row) for row in rows]
    if not merge_items:
        if preferred_server_id:
            items = [item for item in items if item.get("server_id") == preferred_server_id]
        return items
    return _dedupe_by_tmdb_id(items, preferred_server_id or "plex-1")


def _build_mirror_mapping(items: List[Dict[str, Any]], source_server_id: str, target_server_ids: List[str]) -> List[Dict[str, Any]]:
    """Groups a Library Group's raw (unmerged, cached) items by tmdb_id and
    resolves, for each item present on the mirror's source server, which
    rating_key (if any) represents the same title on each configured target
    server -- the "confirm mappings" data Media Mirror's UI shows directly
    (Quirk #123). Only items actually present on `source_server_id` are
    included; a title that exists on a target but not the source isn't this
    mirror's concern (nothing to copy FROM). An item with no tmdb_id at all
    can never resolve to anything on another server (matching this app's
    other tmdb_id-matching features, Quirk #67/#120) and is still reported,
    with every target left unmapped, so it's visible as needing attention
    rather than silently dropped from the mapping view entirely."""
    by_tmdb: Dict[Any, List[Dict[str, Any]]] = {}
    no_tmdb_from_source: List[Dict[str, Any]] = []
    for item in items:
        tmdb_id = item.get("tmdb_id")
        if not tmdb_id:
            if item.get("server_id") == source_server_id:
                no_tmdb_from_source.append(item)
            continue
        by_tmdb.setdefault(tmdb_id, []).append(item)

    mapping: List[Dict[str, Any]] = []
    for tmdb_id, group in by_tmdb.items():
        source_item = next((g for g in group if g.get("server_id") == source_server_id), None)
        if not source_item:
            continue
        targets: Dict[str, Optional[str]] = {}
        for target_id in target_server_ids:
            match = next((g for g in group if g.get("server_id") == target_id), None)
            targets[target_id] = match.get("rating_key") if match else None
        mapping.append({
            "tmdb_id": tmdb_id,
            "source_rating_key": source_item.get("rating_key"),
            "title": source_item.get("title"),
            "year": source_item.get("year"),
            "targets": targets,
        })

    for item in no_tmdb_from_source:
        mapping.append({
            "tmdb_id": None,
            "source_rating_key": item.get("rating_key"),
            "title": item.get("title"),
            "year": item.get("year"),
            "targets": {t: None for t in target_server_ids},
        })
    return mapping


def get_movie_mirror_mapping(pairs: List[tuple], source_server_id: str, target_server_ids: List[str]) -> List[Dict[str, Any]]:
    """Media Mirror's movie mapping (Quirk #123) -- see _build_mirror_mapping()."""
    return _build_mirror_mapping(get_cached_movies_multi(pairs, merge_items=False), source_server_id, target_server_ids)


def get_tv_mirror_mapping(pairs: List[tuple], source_server_id: str, target_server_ids: List[str]) -> List[Dict[str, Any]]:
    """Media Mirror's TV mapping (Quirk #123) -- see _build_mirror_mapping()."""
    return _build_mirror_mapping(get_cached_tv_shows_multi(pairs, merge_items=False), source_server_id, target_server_ids)


def collection_match_key(item: Dict[str, Any], overrides: Optional[Dict[str, str]] = None) -> str:
    """The key two collections must share to count as the same collection
    across a Library Group's servers: a manual override for this exact
    collection ("serverId:ratingKey" in LibraryGroup.collectionMatchOverrides)
    when one is set, otherwise the normalized title. Manual keys are prefixed
    so they can never collide with a title key."""
    from .config import normalize_collection_title
    if overrides:
        manual = overrides.get(f"{item.get('server_id') or 'plex-1'}:{item.get('rating_key')}")
        if manual:
            return f"~manual~{manual}"
    return normalize_collection_title(item.get("title") or "")


def _build_collection_mirror_mapping(items: List[Dict[str, Any]], source_server_id: str, target_server_ids: List[str], overrides: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Collections' own version of _build_mirror_mapping() above -- groups by
    NORMALIZED TITLE instead of tmdb_id, since a collection only gets a real
    cross-server identity (tmdb_collection_id) lazily, on first editor-open,
    not at scan time (same reasoning as _dedupe_collections_by_title(), which
    this mirrors). User directly asked for collections to be added to Media
    Mirror right after the title-matching fix shipped. Collections ride on
    the owning "movie" LibraryGroup (api_collections() resolves them that
    way, not a separate media_type), so this is called with the same
    (server_id, library_id) pairs a movie mirror mapping already uses."""
    by_title: Dict[str, List[Dict[str, Any]]] = {}
    for item in items:
        key = collection_match_key(item, overrides)
        by_title.setdefault(key, []).append(item)

    mapping: List[Dict[str, Any]] = []
    for group in by_title.values():
        source_item = next((g for g in group if g.get("server_id") == source_server_id), None)
        if not source_item:
            continue
        targets: Dict[str, Optional[str]] = {}
        for target_id in target_server_ids:
            match = next((g for g in group if g.get("server_id") == target_id), None)
            targets[target_id] = match.get("rating_key") if match else None
        mapping.append({
            "tmdb_id": None,
            "source_rating_key": source_item.get("rating_key"),
            "title": source_item.get("title"),
            "year": source_item.get("year"),
            "targets": targets,
        })
    return mapping


def get_collection_mirror_mapping(pairs: List[tuple], source_server_id: str, target_server_ids: List[str], overrides: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Media Mirror's Collections mapping (Quirk #123's follow-up) -- see
    _build_collection_mirror_mapping(). `overrides`: the group's
    collectionMatchOverrides."""
    return _build_collection_mirror_mapping(get_cached_collections_multi(pairs, merge_items=False), source_server_id, target_server_ids, overrides)


def get_cached_tv_show(rating_key: str) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT rating_key, title, year, added_at, tmdb_id, tvdb_id, poster_url, logo_url, labels_json, seasons_json, updated_at, library_id
            FROM tv_cache
            WHERE rating_key = ?
        """, (rating_key,))
        row = cursor.fetchone()
    if not row:
        return None
    try:
        labels = json.loads(row["labels_json"]) if row["labels_json"] else []
    except json.JSONDecodeError:
        labels = []
    try:
        seasons = json.loads(row["seasons_json"]) if row["seasons_json"] else []
    except json.JSONDecodeError:
        seasons = []
    return {
        "rating_key": row["rating_key"],
        "title": row["title"],
        "year": row["year"],
        "addedAt": _coerce_added_at(row["added_at"]),
        "tmdb_id": row["tmdb_id"],
        "tvdb_id": row["tvdb_id"] if "tvdb_id" in row.keys() else None,
        "poster_url": row["poster_url"],
        "logo_url": row["logo_url"] if "logo_url" in row.keys() else None,
        "labels": labels,
        "seasons": seasons,
        "updated_at": row["updated_at"],
        "library_id": row["library_id"] if "library_id" in row.keys() else None,
    }


def get_tv_cache_stats(library_id: Optional[str] = None) -> Dict[str, Any]:
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM tv_cache WHERE library_id = ?", (library_id,))
        else:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM tv_cache")
        row = cursor.fetchone()
    return {"count": row["cnt"] if row else 0, "max_updated": row["max_updated"] if row else None}


def clear_tv_cache(library_id: Optional[str] = None) -> None:
    """See clear_movie_cache() above for the server_id='plex-1' scoping
    rationale when library_id is given (Quirk #61)."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("DELETE FROM tv_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            logger.info("[DB] Cleared tv_cache for library %s", library_id)
        else:
            cursor.execute("DELETE FROM tv_cache")
            logger.info("[DB] Cleared tv_cache")


# ============================================
#  Collection Cache Operations
# ============================================

def upsert_collection_cache(
    rating_key: str,
    title: str,
    year: Optional[int],
    added_at: Optional[int],
    poster_url: Optional[str] = None,
    library_id: str = "default",
) -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO collection_cache (rating_key, title, year, added_at, poster_url, updated_at, library_id)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                title = excluded.title,
                year = excluded.year,
                added_at = excluded.added_at,
                poster_url = COALESCE(excluded.poster_url, collection_cache.poster_url),
                library_id = COALESCE(excluded.library_id, collection_cache.library_id),
                updated_at = CURRENT_TIMESTAMP
        """, (rating_key, title, year, added_at, poster_url, library_id))


def bulk_refresh_collection_cache(collections: List[Dict[str, Any]], library_id: str = "default") -> None:
    """
    Replace cache entries to match the provided collections list.
    Also removes orphaned poster files.

    Plex-only -- orphan detection/deletion scoped to server_id='plex-1' for
    the same reason as bulk_refresh_cache()/bulk_refresh_tv_cache() above
    (a Jellyfin/Emby BoxSet collection row, if that's ever built, must never
    be at risk from a Plex collection scan sharing the same library_id
    string). See CLAUDE.md Quirk #61.
    """
    # Defensively skip any entry with no rating_key — a prior bug (fixed) briefly
    # let a shape-mismatched caller write rows with rating_key=NULL here. Since
    # SQL's `NULL NOT IN (...)` is neither true nor false, the orphan-cleanup
    # query below silently could never match/delete those rows once written —
    # they'd sit as permanent duplicate "blank poster" entries. Guarding the
    # insert here stops new ones; the `IS NULL OR` below cleans up existing ones.
    collections = [c for c in collections if c.get("rating_key")]
    keys = [c["rating_key"] for c in collections]
    with get_db() as conn:
        cursor = conn.cursor()

        # Get rating_keys that will be deleted (orphaned entries) — `rating_key IS
        # NULL OR rating_key NOT IN (...)` so any already-corrupted NULL-keyed
        # rows are finally caught too (plain `NOT IN` never matches NULL).
        if keys:
            cursor.execute(f"""
                SELECT rating_key FROM collection_cache
                WHERE (rating_key IS NULL OR rating_key NOT IN ({",".join("?" for _ in keys)})) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]
        else:
            cursor.execute("SELECT rating_key FROM collection_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            orphaned_keys = [row["rating_key"] for row in cursor.fetchall()]

        for c in collections:
            cursor.execute("""
                INSERT INTO collection_cache (rating_key, title, year, added_at, poster_url, updated_at, library_id)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(rating_key) DO UPDATE SET
                    title = excluded.title,
                    year = excluded.year,
                    added_at = excluded.added_at,
                    poster_url = COALESCE(excluded.poster_url, collection_cache.poster_url),
                    library_id = COALESCE(excluded.library_id, collection_cache.library_id),
                    updated_at = CURRENT_TIMESTAMP
            """, (
                c["rating_key"],
                c["title"],
                c.get("year"),
                c.get("added_at"),
                c.get("poster_url"),
                library_id,
            ))

        # Drop database entries that are no longer present (including any
        # NULL-keyed rows — see the IS NULL note above). Deliberately left as
        # the original `if keys:` guard — an empty incoming list intentionally
        # leaves existing rows alone rather than wiping the cache, in case
        # that's a transient/failed fetch rather than a genuinely empty library.
        if keys:
            cursor.execute(f"""
                DELETE FROM collection_cache
                WHERE (rating_key IS NULL OR rating_key NOT IN ({",".join("?" for _ in keys)})) AND server_id = 'plex-1' AND library_id = ?
            """, keys + [library_id])

    # Clean up orphaned poster files on disk
    if orphaned_keys:
        _cleanup_orphaned_posters(orphaned_keys)
        logger.info("[DB] Cleaned up %d orphaned collection entries and posters for library %s", len(orphaned_keys), library_id)


def get_cached_collections(library_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("""
                SELECT rating_key, title, year, added_at, poster_url, updated_at, library_id, server_id
                FROM collection_cache
                WHERE library_id = ?
                ORDER BY COALESCE(updated_at, added_at) DESC
            """, (library_id,))
        else:
            cursor.execute("""
                SELECT rating_key, title, year, added_at, poster_url, updated_at, library_id, server_id
                FROM collection_cache
                ORDER BY COALESCE(updated_at, added_at) DESC
            """)
        rows = cursor.fetchall()

    out: List[Dict[str, Any]] = []
    for row in rows:
        out.append({
            "rating_key": row["rating_key"],
            "title": row["title"],
            "year": row["year"],
            "addedAt": _coerce_added_at(row["added_at"]),
            "poster_url": row["poster_url"],
            "updated_at": row["updated_at"],
            "library_id": row["library_id"],
            # Present since Quirk #57's schema migration, but never previously
            # selected/returned here -- added so a Jellyfin-sourced collection
            # row (new, this pass) can be told apart from a Plex one by any
            # caller, matching every other cached-item type's own output shape.
            "server_id": row["server_id"] if "server_id" in row.keys() else "plex-1",
        })
    return out


def _dedupe_collections_by_title(collections: List[Dict[str, Any]], preferred_server_id: str = "plex-1", overrides: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Merges collections across linked servers by NORMALIZED title, since a
    collection only gets a real cross-server identity (tmdb_collection_id) on
    first editor-open, not at scan time -- unlike movies/TV, which already
    have tmdb_id from the scan itself. User-reported directly, confirming
    exactly the naming mismatch this needs to handle: "i think jellyfin adds
    'collection' to the end of the collection name whereas plex doesnt" --
    e.g. Plex's "Marvel Cinematic Universe" vs. Jellyfin's "Marvel Cinematic
    Universe Collection" for the same real-world collection. Uses
    config.normalize_collection_title() (shared with movies.py's
    _best_collection_match(), built for the identical TMDb-suffix pattern).

    `preferred_server_id` mirrors _dedupe_by_tmdb_id()'s own parameter
    (Quirk #74/#84/#121) -- prefer the row matching it when one exists in the
    group, falling back to whichever row sorts first (already
    most-recently-updated per the caller's own ORDER BY) when the preferred
    server isn't in this particular group. Defaults to "plex-1", matching
    this function's original hardcoded behavior exactly, so a caller that
    doesn't resolve a real per-group preference still gets today's sensible
    default. Dropped duplicates' server_ids are recorded on the winner's
    `also_on` field (display-only, matching movies/TV's own `also_on`), AND
    on a richer `other_servers` list (`[{server_id, rating_key}, ...]`) --
    `also_on` alone is enough for a badge, but the manual editor's per-server
    "Current Poster" preview toggle and multi-server send picker (the same
    generic EditorPane.vue logic movies/collections already share, Quirk #75/
    #128 -- it reads `other_servers` with no mediaType special-casing at all)
    need each other server's own rating_key too, to actually send against it.
    Was missing entirely until now, despite movies/TV's own
    _dedupe_by_tmdb_id() having built the identical field from the start --
    user-reported directly: a collection on both Plex and Jellyfin had no way
    to pick which server to send its poster to."""
    # `overrides` (LibraryGroup.collectionMatchOverrides): manual matches set
    # in the Collections page's "Collection matching" window -- see
    # collection_match_key().
    groups: Dict[str, List[Dict[str, Any]]] = {}
    order: List[str] = []
    for c in collections:
        key = collection_match_key(c, overrides)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(c)

    out: List[Dict[str, Any]] = []
    for key in order:
        group = groups[key]
        if len(group) == 1:
            single = dict(group[0])
            single["also_on"] = []
            single["other_servers"] = []
            out.append(single)
            continue
        winner = next((c for c in group if c.get("server_id") == preferred_server_id), group[0])
        others = [c for c in group if c is not winner and c.get("server_id")]
        merged = dict(winner)
        merged["also_on"] = [c.get("server_id") for c in others]
        merged["other_servers"] = [
            {"server_id": c["server_id"], "rating_key": c.get("rating_key")}
            for c in others if c.get("rating_key")
        ]
        out.append(merged)
    return out


def get_cached_collections_multi(pairs: List[tuple], preferred_server_id: Optional[str] = None, merge_items: bool = True, overrides: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Like get_cached_collections(), but for a Library Group spanning several
    (server_id, library_id) pairs (Quirk #62/#64) -- unions every pair's rows
    into one list, then (when `merge_items` is True, the default -- mirrors
    get_cached_movies_multi()'s own `merge_items` convention, Quirk #120/#121,
    resolved the identical way via get_library_group_merge_enabled()) merges
    same-collection rows across servers by normalized title via
    _dedupe_collections_by_title(). Was missing entirely until now:
    api_collections() (movies.py) only ever queried ONE server at a time
    (defaulting to Plex), so a Plex-anchored group's Collections page never
    showed a linked Jellyfin member's collections even after Quirk #130's
    scan fix correctly populated them -- the scan worked, the display never
    looked at what it wrote. User-reported directly: "i ran a scan on my
    'movies' group. jellyfin collections didnt show up." Title-based (not
    tmdb_id-based like movies/TV) specifically because a collection only gets
    a tmdb_collection_id resolved lazily, one-time, on first editor-open
    (api_collection_tmdb()), so most rows have none at scan time -- see
    _dedupe_collections_by_title()'s own docstring for the full reasoning.

    `preferred_server_id` mirrors get_cached_movies_multi()'s own parameter
    and its dual merge-winner/filter meaning (Quirk #121), resolved by the
    caller via config.get_library_group_preferred_server() -- same "Show
    collections from" dropdown the Movies/TV grids already have, now wired
    up for Collections too."""
    if not pairs:
        return []
    with get_db() as conn:
        cursor = conn.cursor()
        placeholders = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(pairs))
        params: List[Any] = [v for pair in pairs for v in pair]
        cursor.execute(f"""
            SELECT rating_key, title, year, added_at, poster_url, updated_at, library_id, server_id
            FROM collection_cache
            WHERE {placeholders}
            ORDER BY COALESCE(updated_at, added_at) DESC
        """, params)
        rows = cursor.fetchall()

    out: List[Dict[str, Any]] = []
    for row in rows:
        out.append({
            "rating_key": row["rating_key"],
            "title": row["title"],
            "year": row["year"],
            "addedAt": _coerce_added_at(row["added_at"]),
            "poster_url": row["poster_url"],
            "updated_at": row["updated_at"],
            "library_id": row["library_id"],
            "server_id": row["server_id"] if "server_id" in row.keys() else "plex-1",
        })
    if not merge_items:
        if preferred_server_id:
            out = [item for item in out if item.get("server_id") == preferred_server_id]
        return out
    return _dedupe_collections_by_title(out, preferred_server_id or "plex-1", overrides)


def get_collection_tmdb_id(rating_key: str) -> Optional[int]:
    """Previously-resolved TMDb collection ID for a Plex collection, if any.
    None means "never looked up yet" — distinct from a stored 0/negative
    sentinel, which callers may use for "looked up, no match found"."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT tmdb_collection_id FROM collection_cache WHERE rating_key = ?", (rating_key,))
        row = cursor.fetchone()
    if row is None or row["tmdb_collection_id"] is None:
        return None
    return int(row["tmdb_collection_id"])


def is_collection_key(rating_key: Any) -> bool:
    """True when `rating_key` is a cached collection (any server)."""
    if rating_key in (None, ""):
        return False
    if _run_cache.is_active():
        # v2.2.0-beta.33: an Overlay Refresh run asks this 3 times per poster
        # copy; it reads the (small) list of collection keys once instead.
        try:
            def _keys() -> frozenset:
                with get_db() as conn:
                    return frozenset(str(r[0]) for r in conn.execute("SELECT rating_key FROM collection_cache"))
            return str(rating_key) in _run_cache.get_or_load(("collection_keys",), _keys)
        except Exception:
            return False
    try:
        with get_db() as conn:
            row = conn.execute("SELECT 1 FROM collection_cache WHERE rating_key = ? LIMIT 1", (str(rating_key),)).fetchone()
        return row is not None
    except Exception:
        return False


def set_collection_tmdb_id(rating_key: str, tmdb_collection_id: Optional[int]) -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE collection_cache SET tmdb_collection_id = ? WHERE rating_key = ?",
            (tmdb_collection_id, rating_key),
        )


def get_collection_cache_stats(library_id: Optional[str] = None) -> Dict[str, Any]:
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM collection_cache WHERE library_id = ?", (library_id,))
        else:
            cursor.execute("SELECT COUNT(*) as cnt, MAX(updated_at) as max_updated FROM collection_cache")
        row = cursor.fetchone()
    return {"count": row["cnt"] if row else 0, "max_updated": row["max_updated"] if row else None}


def clear_collection_cache(library_id: Optional[str] = None) -> None:
    """See clear_movie_cache() above for the server_id='plex-1' scoping
    rationale when library_id is given (Quirk #61)."""
    with get_db() as conn:
        cursor = conn.cursor()
        if library_id:
            cursor.execute("DELETE FROM collection_cache WHERE server_id = 'plex-1' AND library_id = ?", (library_id,))
            logger.info("[DB] Cleared collection_cache for library %s", library_id)
        else:
            cursor.execute("DELETE FROM collection_cache")
            logger.info("[DB] Cleared collection_cache")


@_invalidates_run_cache
def copy_env_to_ui_settings():
    """
    Copy environment variables to UI settings in the database on container startup.
    This allows ENV vars to be the initial values that users can then modify via the UI.
    
    Only copies ENV vars on first run or when settings are still at default values.
    If admins want to force ENV values, they will still override via the normal ENV override mechanism.
    """
    import os
    
    # Check if we should skip ENV copying (e.g., if settings already exist and are non-default)
    existing_settings = get_ui_settings()
    
    if existing_settings:
        # Check if this looks like a fresh container by seeing if critical settings are still defaults
        plex_data = existing_settings.get("plex", {})
        existing_url = plex_data.get("url", "")
        existing_token = plex_data.get("token", "")
        
        # If URL and token are already set to non-default values, skip ENV copying
        # This prevents overwriting user-configured settings on container restart
        if (existing_url and existing_url != "http://localhost:32400" and 
            existing_token and existing_token != ""):
            logger.debug("[DB] UI settings already configured, skipping ENV copy")
            return
        
        # Also check if we have any non-default TMDB key
        tmdb_data = existing_settings.get("tmdb", {})
        if tmdb_data.get("apiKey"):
            logger.debug("[DB] TMDB API key already configured, skipping ENV copy")
            return
    
    # Plex removed in the UI (PlexSettings.ignoreEnvCredentials) -- never copy
    # PLEX_URL/PLEX_TOKEN back in, or the removed Plex returns on restart.
    _ignore_raw = ((existing_settings or {}).get("plex") or {}).get("ignoreEnvCredentials")
    plex_env_ignored = _ignore_raw is True or str(_ignore_raw).strip().lower() in ("true", "1")
    plex_env_mappings = [] if plex_env_ignored else [
        ("PLEX_URL", "plex.url"),
        ("PLEX_TOKEN", "plex.token"),
    ]
    env_mappings = plex_env_mappings + [
        ("PLEX_MOVIE_LIBRARY_NAME", "plex.movieLibraryName"),
        ("PLEX_MOVIE_LIBRARY_NAMES", "plex.movieLibraryNames"),
        ("TMDB_API_KEY", "tmdb.apiKey"),
    ]
    
    updates_made = []
    conn = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
    _configure_conn(conn)
    cursor = conn.cursor()
    
    try:
        for env_var, setting_key in env_mappings:
            env_value = os.getenv(env_var)
            if env_value:
                # Special handling for comma-separated library names
                if env_var == "PLEX_MOVIE_LIBRARY_NAMES":
                    env_value = json.dumps([s.strip() for s in env_value.split(",") if s.strip()])
                elif env_var in ("PLEX_URL", "PLEX_TOKEN", "PLEX_MOVIE_LIBRARY_NAME", "TMDB_API_KEY"):
                    env_value = str(env_value)
                
                category = setting_key.split(".")[0]
                
                # Insert or update setting (upsert)
                cursor.execute("""
                    INSERT INTO settings (key, value, category, updated_at) 
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = CURRENT_TIMESTAMP
                """, (setting_key, env_value, category))
                updates_made.append(f"{env_var} -> {setting_key}")
        
        conn.commit()
        
        if updates_made:
            logger.info(f"[DB] Copied ENV variables to UI settings: {', '.join(updates_made)}")
        else:
            logger.debug("[DB] No ENV variables to copy to UI settings")
            
    except Exception as e:
        logger.error(f"[DB] Failed to copy ENV variables to UI settings: {e}")
        conn.rollback()
    finally:
        conn.close()


# ============================================
#  Poster History Operations
# ============================================

def get_title_for_rating_key(rating_key: str) -> tuple:
    """Return (title, year) for a rating_key from movie_cache or poster_history. Falls back to (None, None)."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT title, year FROM movie_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT title, year FROM tv_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
            ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT title, year FROM poster_history WHERE rating_key = ? ORDER BY created_at DESC LIMIT 1",
                (rating_key,)
            ).fetchone()
    if row:
        return row["title"], row["year"]
    return None, None


def get_last_poster_send(server_id: str, rating_key: str) -> Optional[Dict[str, Any]]:
    """The most recent successful poster send to this item on this server
    (source, template_id, preset_id, created_at), or None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT source, template_id, preset_id, created_at FROM poster_history "
            "WHERE server_id = ? AND rating_key = ? AND COALESCE(status, 'success') = 'success' "
            "AND action IN ('sent_to_plex', 'resent_to_plex', 'sent_to_media_server', 'resent_to_media_server', 'overlay_refresh', "
            "'overlay_only_sent') "
            "ORDER BY created_at DESC LIMIT 1",
            (server_id, str(rating_key)),
        ).fetchone()
    return dict(row) if row else None


def get_library_id_for_rating_key(rating_key: str) -> Optional[str]:
    """Return the cached library_id for a rating_key from movie_cache or
    tv_cache. Mirrors get_title_for_rating_key()'s exact lookup shape as a
    separate function rather than widening that one's return signature --
    it already has 14 existing callers all unpacking exactly (title, year),
    and this app's own established convention (Quirk #60) is a small,
    narrowly-scoped addition over a risky shared-signature change. Used by
    media_server_send.py's manual Send-to-Jellyfin/Emby notification (which
    otherwise has no library_id at all to pass to _should_notify()'s
    per-library filter) -- falls back to None (no filter applied) if not
    cached, which is a safe default."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT library_id FROM movie_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT library_id FROM tv_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
            ).fetchone()
        if not row:
            # A season isn't in tv_cache itself; scans record which show it
            # belongs to in season_media_info, so use the show's library.
            try:
                row = conn.execute(
                    "SELECT t.library_id FROM season_media_info s JOIN tv_cache t "
                    "ON t.rating_key = s.show_rating_key WHERE s.rating_key = ? LIMIT 1", (rating_key,)
                ).fetchone()
            except sqlite3.Error:
                row = None
    return row["library_id"] if row and row["library_id"] else None


def set_file_paths(paths_by_key: Dict[str, Optional[List[str]]], is_tv: bool = False) -> int:
    """Store each item's media file path(s) (movie_cache, or tv_cache when is_tv).

    A None value means "couldn't fetch this time" and leaves the stored paths
    alone; an empty list is stored as-is. Kept separate from the scan upserts
    so those don't each need another column. Returns the number of rows sent."""
    table = "tv_cache" if is_tv else "movie_cache"
    rows = [(json.dumps(v), str(k)) for k, v in paths_by_key.items() if k and v is not None]
    if not rows:
        return 0
    with get_db() as conn:
        conn.cursor().executemany(f"UPDATE {table} SET file_paths_json = ? WHERE rating_key = ?", rows)
    return len(rows)


def get_file_paths(rating_key: str) -> List[str]:
    """Media file path(s) a scan recorded for this item, or [] if none yet."""
    with get_db() as conn:
        cursor = conn.cursor()
        for table in ("movie_cache", "tv_cache"):
            cursor.execute(f"SELECT file_paths_json FROM {table} WHERE rating_key = ?", (str(rating_key),))
            row = cursor.fetchone()
            if row and row["file_paths_json"]:
                try:
                    value = json.loads(row["file_paths_json"])
                except (ValueError, TypeError):
                    return []
                return [str(p) for p in value] if isinstance(value, list) else []
    return []


def get_server_id_for_rating_key(rating_key: str) -> str:
    """Which configured media server (Quirk #57's `mediaServers` model) a
    rating_key/item id belongs to -- checked against movie_cache/tv_cache/
    collection_cache in that order. Defaults to 'plex-1' when not found
    (matches every pre-multi-server assumption already baked into this app --
    a rating_key that isn't cached anywhere yet is far more likely to be a
    Plex item mid-scan than anything else, and 'plex-1' is always a safe
    fallback since every existing single-server install has exactly that
    server_id on every real row). Used by fetch_and_cache_poster()/
    art_cache.py's fetch_and_cache() to route an asset fetch to the right
    MediaServerClient instead of always assuming Plex."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT server_id FROM movie_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT server_id FROM tv_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
            ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT server_id FROM collection_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
            ).fetchone()
    if row and row["server_id"]:
        return row["server_id"]
    return "plex-1"


def get_added_at_for_rating_key(rating_key: str) -> Optional[int]:
    """When an item was added to its library (epoch seconds), from movie_cache /
    tv_cache, or None. Used by overlay rules on days since added."""
    with get_db() as conn:
        row = conn.execute("SELECT added_at FROM movie_cache WHERE rating_key = ? LIMIT 1", (rating_key,)).fetchone()
        if not row:
            row = conn.execute("SELECT added_at FROM tv_cache WHERE rating_key = ? LIMIT 1", (rating_key,)).fetchone()
    return _coerce_added_at(row["added_at"]) if row else None


def get_ids_for_rating_key(rating_key: str) -> tuple:
    """Return (tmdb_id, tvdb_id) for a rating_key from movie_cache/tv_cache,
    whichever known cache columns exist (movie_cache has no tvdb_id column
    read here needed by its own endpoint, but sharing one function for both
    is simpler than two near-identical ones). (None, None) if not cached.

    Used by api_movie_tmdb()/api_tv_show_tmdb() as the non-Plex fallback --
    those two endpoints are otherwise Plex-only (a direct
    /library/metadata/{rating_key} fetch), which always fails for a
    Jellyfin/Emby item id, silently starving the manual editor of any
    poster/logo candidates to show (EditorPane.vue bails out entirely once
    tmdb_id comes back null). The tmdb_id/tvdb_id are already known from
    whatever scan/merge cached this row in the first place -- no live fetch
    needed for a non-Plex item."""
    def _load() -> tuple:
        with get_db() as conn:
            row = conn.execute(
                "SELECT tmdb_id, NULL as tvdb_id FROM movie_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT tmdb_id, tvdb_id FROM tv_cache WHERE rating_key = ? LIMIT 1", (rating_key,)
                ).fetchone()
        if row:
            return row["tmdb_id"], row["tvdb_id"]
        return None, None

    # v2.2.0-beta.33: an Overlay Refresh run looks a copy's ids up 3-4 times
    # (its plan, MediUX follow, boxset); read once per run (run_cache).
    return _run_cache.get_or_load(("ids_for_rating_key", rating_key), _load)


def find_rating_key_by_tmdb_id(media_type: str, tmdb_id: int,
                               members: Optional[List[Any]] = None) -> Optional[str]:
    """A library rating_key for this TMDb id from movie_cache ("movie") or
    tv_cache ("tv"/"tv-show"), or None if the title isn't in any scanned library.
    Prefers the Plex copy when the same title exists on several servers (its
    media info can be fetched live); otherwise the most recently updated row.
    Used by the poster API to add library badges to a TMDb-id render.
    ``members`` ((server_id, library_id) pairs) limits it to those libraries."""
    if not tmdb_id:
        return None
    table = "tv_cache" if media_type in ("tv", "tv-show") else "movie_cache"
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT rating_key, server_id, library_id FROM {table}
                WHERE tmdb_id = ? AND rating_key IS NOT NULL
                ORDER BY (server_id = 'plex-1') DESC, updated_at DESC""",
            (int(tmdb_id),),
        ).fetchall()
    allowed = {(str(s), str(l)) for s, l in members} if members is not None else None
    for row in rows:
        if allowed is None or (str(row["server_id"]), str(row["library_id"])) in allowed:
            return str(row["rating_key"])
    return None


def get_cached_item_identity(rating_key: str) -> Optional[Dict[str, Any]]:
    """What Simposter knows about a cached movie/show: which table, server,
    library and external ids. Used to find the item again on its server
    after Jellyfin/Emby re-imported it under a new id. None if not cached."""
    with get_db() as conn:
        for table, media_type in (("movie_cache", "movie"), ("tv_cache", "tv")):
            row = conn.execute(
                f"SELECT server_id, library_id, tmdb_id, tvdb_id, title FROM {table} WHERE rating_key = ? LIMIT 1",
                (str(rating_key),),
            ).fetchone()
            if row:
                return {
                    "table": table, "media_type": media_type, "server_id": row["server_id"],
                    "library_id": row["library_id"], "tmdb_id": row["tmdb_id"],
                    "tvdb_id": row["tvdb_id"], "title": row["title"],
                }
    return None


def get_silo_sibling_keys(server_id: str, rating_key: str) -> List[str]:
    """Silo keeps one title (and one poster) per content id, shown in several
    libraries; Simposter stores one row per library, keyed
    `<content_id>@silo-<library>` (Quirk #240). Returns the other libraries'
    keys for the same title on this server. A season key
    (`season-<series part>-<n>@silo-<lib>`) has no cache row of its own, so its
    siblings are the same season under each other library its series row is in."""
    key = str(rating_key or "")
    if "@" not in key:
        return []
    content_id, lib = key.rsplit("@", 1)
    out: List[str] = []
    try:
        with get_db() as conn:
            if content_id.startswith("season-"):
                m = re.match(r"^season-(.+)-(\d+)$", content_id)
                if not m:
                    return []
                series_id = f"series-{m.group(1)}"
                rows = conn.execute(
                    "SELECT rating_key FROM tv_cache WHERE server_id = ? AND rating_key LIKE ? ESCAPE '\\'",
                    (server_id, _like_prefix(series_id + "@"))).fetchall()
                for (rk,) in rows:
                    other = rk.rsplit("@", 1)[1]
                    if other != lib:
                        out.append(f"{content_id}@{other}")
            else:
                for table in ("movie_cache", "tv_cache"):
                    rows = conn.execute(
                        f"SELECT rating_key FROM {table} WHERE server_id = ? AND rating_key LIKE ? ESCAPE '\\'",
                        (server_id, _like_prefix(content_id + "@"))).fetchall()
                    out.extend(rk for (rk,) in rows if rk != key)
    except sqlite3.Error as e:
        logger.debug("[DB] get_silo_sibling_keys(%s) failed: %s", key, e)
        return []
    return sorted(set(out))


def get_silo_shared_libraries(server_id: str, rating_key: str) -> List[Dict[str, str]]:
    """The other Silo libraries that show this title's one set of art:
    [{rating_key, name}]. A send to this copy replaces it there too."""
    if not str(server_id or "").startswith("silo") or "@" not in str(rating_key or ""):
        return []
    from .config import get_library_group_for
    out = []
    for key in get_silo_sibling_keys(server_id, rating_key):
        lib = key.rsplit("@", 1)[1]
        name = None
        for mt in ("movie", "tv"):
            g = get_library_group_for(server_id, lib, mt)
            if g:
                m = next((m for m in g.get("members") or [] if str(m.get("libraryId")) == lib), {})
                name = m.get("libraryName") or g.get("name")
                break
        out.append({"rating_key": key, "name": name or lib})
    return out


def _like_prefix(prefix: str) -> str:
    return prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def rekey_media_server_item(server_id: str, old_key: str, new_key: str) -> bool:
    """Move a Jellyfin/Emby item's cached rows from its old item id to a new
    one (the server re-imported the file under a new id). Covers the cache
    row and the per-item tracking tables that are keyed by the item id
    (overlay refresh, poster drift). If a row for the new id already exists
    (a scan got there first), the old row is just dropped. Returns True if
    anything changed. Never touches Plex rows."""
    old_key, new_key = str(old_key), str(new_key)
    if not old_key or not new_key or old_key == new_key or server_id == "plex-1":
        return False
    changed = False
    with get_db() as conn:
        cursor = conn.cursor()
        for table in ("movie_cache", "tv_cache"):
            cursor.execute(f"SELECT 1 FROM {table} WHERE rating_key = ? AND server_id = ?", (old_key, server_id))
            if not cursor.fetchone():
                continue
            cursor.execute(f"SELECT 1 FROM {table} WHERE rating_key = ?", (new_key,))
            if cursor.fetchone():
                cursor.execute(f"DELETE FROM {table} WHERE rating_key = ? AND server_id = ?", (old_key, server_id))
            else:
                cursor.execute(f"UPDATE {table} SET rating_key = ?, updated_at = CURRENT_TIMESTAMP WHERE rating_key = ? AND server_id = ?",
                               (new_key, old_key, server_id))
            changed = True
        for table in ("overlay_state", "poster_fingerprints", "media_server_item_etags", "server_ratings"):
            try:
                cursor.execute(f"UPDATE OR IGNORE {table} SET rating_key = ? WHERE server_id = ? AND rating_key = ?",
                               (new_key, server_id, old_key))
                cursor.execute(f"DELETE FROM {table} WHERE server_id = ? AND rating_key = ?", (server_id, old_key))
            except sqlite3.Error as e:
                logger.debug("[DB] rekey %s %s -> %s failed: %s", table, old_key, new_key, e)
    try:
        # Overlay-only clean copies (backend/overlay_only.py) are files keyed by the item id.
        from . import overlay_only
        overlay_only.rekey_clean_base(server_id, old_key, new_key)
    except Exception as e:
        logger.debug("[DB] rekey clean copy %s -> %s failed: %s", old_key, new_key, e)
    if changed:
        logger.info("[DB] '%s': item id %s is now %s (re-imported on the server)", server_id, old_key, new_key)
    return changed


def get_media_server_etags(server_id: str) -> Dict[str, str]:
    """{rating_key: etag} recorded by earlier Jellyfin/Emby scans of this server."""
    with get_db() as conn:
        rows = conn.execute("SELECT rating_key, etag FROM media_server_item_etags WHERE server_id = ?",
                            (server_id,)).fetchall()
    return {r["rating_key"]: r["etag"] for r in rows}


def set_media_server_etag(server_id: str, rating_key: str, etag: Optional[str]) -> None:
    """Record (or, with no etag, forget) an item's Etag after a scan fetched its details."""
    with get_db() as conn:
        if etag:
            conn.execute(
                "INSERT INTO media_server_item_etags (server_id, rating_key, etag) VALUES (?, ?, ?) "
                "ON CONFLICT(server_id, rating_key) DO UPDATE SET etag = excluded.etag",
                (server_id, str(rating_key), str(etag)),
            )
        else:
            conn.execute("DELETE FROM media_server_item_etags WHERE server_id = ? AND rating_key = ?",
                         (server_id, str(rating_key)))


# History thumbnails (v2.2.0-beta.28: 300px wide, quality 75; was 400px, 80).
HISTORY_THUMB_WIDTH = 300
HISTORY_THUMB_QUALITY = 75


def record_poster_history(
    rating_key: str,
    library_id: Optional[str],
    title: Optional[str],
    year: Optional[int],
    template_id: Optional[str],
    preset_id: Optional[str],
    action: str,
    save_path: Optional[str] = None,
    source: str = 'manual',
    poster_fallback_used: bool = False,
    poster_fallback_template: Optional[str] = None,
    poster_fallback_preset: Optional[str] = None,
    logo_fallback_used: bool = False,
    logo_fallback_template: Optional[str] = None,
    logo_fallback_preset: Optional[str] = None,
    poster_data: Optional[bytes] = None,
    status: str = 'success',
    error_message: Optional[str] = None,
    server_id: str = 'plex-1',
    piece: str = 'poster',
    detail: Optional[str] = None,
    card_previews: Optional[Dict[str, Any]] = None,
) -> None:
    """Record a poster-related action for tracking, including fallback information.
    `piece` (poster, logo, backdrop, square_art, thumb) says what was sent, so
    a manual send stops MediUX following only for that piece."""
    from .config import HISTORY_THUMBNAIL_DIR
    from PIL import Image
    from io import BytesIO
    import uuid

    thumbnail_path = None

    # Save a thumbnail copy if poster_data is provided
    if poster_data:
        try:
            # Generate unique filename
            thumb_filename = f"{rating_key}_{uuid.uuid4().hex[:8]}.jpg"
            thumb_path = Path(HISTORY_THUMBNAIL_DIR) / thumb_filename

            # A small thumbnail (300px wide, quality 75 since v2.2.0-beta.28; was 400px, 80)
            img = Image.open(BytesIO(poster_data))
            max_width = HISTORY_THUMB_WIDTH
            if img.width > max_width:
                ratio = max_width / img.width
                new_size = (max_width, int(img.height * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)
            img.convert("RGB").save(str(thumb_path), "JPEG", quality=HISTORY_THUMB_QUALITY)
            thumbnail_path = str(thumb_path)
            logger.debug(f"[HISTORY] Saved thumbnail: {thumbnail_path}")
        except Exception as e:
            logger.warning(f"[HISTORY] Failed to save thumbnail for {rating_key}: {e}")

    # Title card previews (v2.2.0-beta.28): up to ten small cards for the row's pop-out.
    card_json = None
    if card_previews and card_previews.get("cards"):
        try:
            from . import history_cards
            saved = history_cards.save(card_previews["cards"])
            if saved:
                card_json = json.dumps({"total": int(card_previews.get("total") or len(saved)), "cards": saved})
                if not thumbnail_path:
                    thumbnail_path = str(Path(HISTORY_THUMBNAIL_DIR) / saved[0]["file"])
        except Exception as e:
            logger.warning(f"[HISTORY] Failed to save title card previews for {rating_key}: {e}")

    # Remember what was sent, for poster drift detection (backend/poster_drift.py).
    if poster_data and status == 'success' and action in (
        "sent_to_plex", "resent_to_plex", "sent_to_media_server", "resent_to_media_server", "overlay_refresh", "overlay_removed",
        "overlay_only_sent",
    ):
        from . import poster_drift
        poster_drift.record_sent(server_id, rating_key, poster_data)

    # A full poster went out: a "lost its rule" heads-up on the title is now moot.
    if status == 'success' and action in ("sent_to_plex", "resent_to_plex", "sent_to_media_server", "resent_to_media_server"):
        from . import poster_mode
        poster_mode.clear_lost_for_item(server_id, rating_key)

    with get_db() as conn:
        cursor = conn.cursor()

        # Insert new history record (keep all records for full history)
        cursor.execute(
            """
            INSERT INTO poster_history
            (rating_key, library_id, title, year, template_id, preset_id, action, save_path, source,
             poster_fallback_used, poster_fallback_template, poster_fallback_preset,
             logo_fallback_used, logo_fallback_template, logo_fallback_preset, thumbnail_path,
             status, error_message, server_id, detail, card_previews, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                rating_key,
                library_id,
                title,
                year if year is not None else None,
                template_id,
                preset_id,
                action,
                save_path,
                source,
                1 if poster_fallback_used else 0,
                poster_fallback_template,
                poster_fallback_preset,
                1 if logo_fallback_used else 0,
                logo_fallback_template,
                logo_fallback_preset,
                thumbnail_path,
                status,
                error_message,
                server_id,
                detail,
                card_json,
            ),
        )

    # A manual change stops MediUX following for that piece (backend/mediux_follow.py).
    try:
        from . import mediux_follow
        mediux_follow.on_history(rating_key, server_id, action, source, piece,
                                 title=title, library_id=library_id, status=status)
    except Exception as e:
        logger.debug(f"[HISTORY] MediUX follow check failed for {rating_key}: {e}")


def get_poster_history(
    library_id: Optional[str] = None,
    template_id: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 500,
) -> List[Dict[str, Any]]:
    """Fetch poster history records with optional filters."""
    query = "SELECT * FROM poster_history"
    clauses = []
    params: List[Any] = []

    if library_id:
        # A comma-separated list = every library of a library group (History's
        # group filter). Library ids never contain commas.
        ids = [i.strip() for i in str(library_id).split(",") if i.strip()]
        if len(ids) > 1:
            clauses.append(f"library_id IN ({','.join('?' * len(ids))})")
            params.extend(ids)
        elif ids:
            clauses.append("library_id = ?")
            params.append(ids[0])
    if template_id:
        clauses.append("template_id = ?")
        params.append(template_id)
    if action:
        clauses.append("action = ?")
        params.append(action)

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

    out: List[Dict[str, Any]] = []
    for row in rows:
        row_keys = row.keys()
        out.append({
            "id": row["id"],
            "rating_key": row["rating_key"],
            "library_id": row["library_id"],
            "title": row["title"],
            "year": row["year"],
            "template_id": row["template_id"],
            "preset_id": row["preset_id"],
            "action": row["action"],
            "save_path": row["save_path"],
            "source": row["source"] if "source" in row_keys else "manual",
            "poster_fallback_used": bool(row["poster_fallback_used"]) if "poster_fallback_used" in row_keys else False,
            "poster_fallback_template": row["poster_fallback_template"] if "poster_fallback_template" in row_keys else None,
            "poster_fallback_preset": row["poster_fallback_preset"] if "poster_fallback_preset" in row_keys else None,
            "logo_fallback_used": bool(row["logo_fallback_used"]) if "logo_fallback_used" in row_keys else False,
            "logo_fallback_template": row["logo_fallback_template"] if "logo_fallback_template" in row_keys else None,
            "logo_fallback_preset": row["logo_fallback_preset"] if "logo_fallback_preset" in row_keys else None,
            # These three are genuine columns (status/error_message have existed
            # since early on; server_id since Quirk #57) that were written by
            # record_poster_history() but never actually read back here -- the
            # frontend's HistoryRecord interface/template already expected
            # status/error_message (a failed row's error text never showed up
            # in the list, only if fetched by id individually), and server_id
            # is needed to tell a Plex-history row apart from a Jellyfin/Emby
            # one now that multi-server sync can write either (Quirk #96/#110's
            # "History not showing it" gap).
            "status": row["status"] if "status" in row_keys else "success",
            "error_message": row["error_message"] if "error_message" in row_keys else None,
            "server_id": row["server_id"] if "server_id" in row_keys else "plex-1",
            # v1.9.66: written since v1.9.64 but never read back, so History said "sent".
            "detail": row["detail"] if "detail" in row_keys else None,
            "card_previews": _card_previews_out(row["card_previews"] if "card_previews" in row_keys else None),
            "created_at": row["created_at"],
        })
    return out


def _card_previews_out(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    """{"total": N, "codes": ["S01E01", …]} for History (the files stay server-side)."""
    try:
        data = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    if not data or not data.get("cards"):
        return None
    return {"total": int(data.get("total") or 0), "codes": [str(c.get("code") or "") for c in data["cards"]]}


def get_poster_history_by_id(history_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a single poster history record by ID."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM poster_history WHERE id = ?", (history_id,))
        row = cursor.fetchone()

    if not row:
        return None

    row_keys = row.keys()
    return {
        "id": row["id"],
        "rating_key": row["rating_key"],
        "library_id": row["library_id"],
        "title": row["title"],
        "year": row["year"],
        "template_id": row["template_id"],
        "preset_id": row["preset_id"],
        "action": row["action"],
        "save_path": row["save_path"],
        "source": row["source"] if "source" in row_keys else "manual",
        "poster_fallback_used": bool(row["poster_fallback_used"]) if "poster_fallback_used" in row_keys else False,
        "poster_fallback_template": row["poster_fallback_template"] if "poster_fallback_template" in row_keys else None,
        "poster_fallback_preset": row["poster_fallback_preset"] if "poster_fallback_preset" in row_keys else None,
        "logo_fallback_used": bool(row["logo_fallback_used"]) if "logo_fallback_used" in row_keys else False,
        "logo_fallback_template": row["logo_fallback_template"] if "logo_fallback_template" in row_keys else None,
        "logo_fallback_preset": row["logo_fallback_preset"] if "logo_fallback_preset" in row_keys else None,
        "thumbnail_path": row["thumbnail_path"] if "thumbnail_path" in row_keys else None,
        "status": row["status"] if "status" in row_keys else "success",
        "error_message": row["error_message"] if "error_message" in row_keys else None,
        "server_id": row["server_id"] if "server_id" in row_keys else "plex-1",
        "card_previews_raw": row["card_previews"] if "card_previews" in row_keys else None,
        "created_at": row["created_at"],
    }


def count_cached_items(server_id: str, library_id: str, media_type: str,
                       include_collections: bool = True) -> int:
    """How many items the last scan cached for one server library (movies plus
    collections for a movie library, shows for a TV library). Used to estimate
    a linked library's share of the scan progress bar before it's listed."""
    try:
        with get_db() as conn:
            if media_type == "movie":
                n = conn.execute("SELECT COUNT(*) FROM movie_cache WHERE server_id = ? AND library_id = ?",
                                 (server_id, str(library_id))).fetchone()[0]
                if not include_collections:
                    return int(n)
                n += conn.execute("SELECT COUNT(*) FROM collection_cache WHERE server_id = ? AND library_id = ?",
                                  (server_id, str(library_id))).fetchone()[0]
                return int(n)
            n = conn.execute("SELECT COUNT(*) FROM tv_cache WHERE server_id = ? AND library_id = ?",
                             (server_id, str(library_id))).fetchone()[0]
            if not include_collections:
                return int(n)
            # TV libraries have collections too (cached under the TV library id).
            n += conn.execute("SELECT COUNT(*) FROM collection_cache WHERE server_id = ? AND library_id = ?",
                              (server_id, str(library_id))).fetchone()[0]
            return int(n)
    except Exception:
        return 0


def get_overlay_only_hash(server_id: str, rating_key: str) -> Optional[str]:
    """sha256 of the overlay-only poster last uploaded to this server copy."""
    try:
        with get_db() as conn:
            row = conn.execute("SELECT sha256 FROM overlay_only_hashes WHERE server_id = ? AND rating_key = ?",
                               (server_id, str(rating_key))).fetchone()
        return row[0] if row else None
    except Exception:
        return None


def set_overlay_only_hash(server_id: str, rating_key: str, sha256: str) -> None:
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO overlay_only_hashes (server_id, rating_key, sha256, sent_at) "
                "VALUES (?, ?, ?, CURRENT_TIMESTAMP) ON CONFLICT(server_id, rating_key) "
                "DO UPDATE SET sha256 = excluded.sha256, sent_at = excluded.sent_at",
                (server_id, str(rating_key), sha256))
    except Exception as e:
        logger.debug(f"[DB] Couldn't store the overlay-only hash for {rating_key}: {e}")


def poster_already_sent(server_id: str, rating_key: str) -> bool:
    """True if History has a successful poster send to this item on this server.

    Used by the Jellyfin/Emby scan's auto-generate so an item a webhook (or a
    cross-server sync) already gave a poster isn't regenerated just because
    the scan sees it for the first time."""
    if not server_id or not rating_key:
        return False
    # Silo has one poster per title, shared by every library copy (Quirk #240):
    # a send to any copy counts for all of them.
    keys = [str(rating_key)]
    if "@silo-" in keys[0]:
        keys += get_silo_sibling_keys(server_id, keys[0])
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""SELECT 1 FROM poster_history
                   WHERE server_id = ? AND rating_key IN ({",".join("?" * len(keys))})
                     AND action IN ('sent_to_plex', 'resent_to_plex', 'sent_to_media_server', 'resent_to_media_server', 'overlay_refresh',
                                    'overlay_only_sent')
                     AND COALESCE(status, 'success') = 'success'
                   LIMIT 1""",
                (server_id, *keys),
            )
            return cursor.fetchone() is not None
    except Exception:
        return False


def get_last_render_info_for_tmdb(media_type: str, tmdb_id, season_index: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """What the last real render of this TMDb id (any server, any item id it has
    had) was made with, from History: {template_id, preset_id, source,
    needs_retry, retry_reason}, or None. Used when a by-tmdb cached poster has
    no stored info (cached before v1.8.93). Matches by the cached title too,
    since an item that came back under a new id has lost its old cache row.
    Resends are skipped (they only re-upload an older image)."""
    if not tmdb_id:
        return None
    table = "tv_cache" if media_type in ("tv", "tv-show", "show") else "movie_cache"
    try:
        with get_db() as conn:
            rows = conn.execute(f"SELECT rating_key, title, year FROM {table} WHERE tmdb_id = ?", (tmdb_id,)).fetchall()
            keys = [r["rating_key"] for r in rows if r["rating_key"]]
            titles = sorted({r["title"] for r in rows if r["title"]})
            if season_index is not None:
                label = "Specials" if season_index == 0 else f"Season {season_index}"
                titles = [f"{t} - {label}" for t in titles]
                keys = []  # a season's own id isn't in the cache; match by title
            if not keys and not titles:
                return None
            where, params = [], []
            if keys:
                where.append(f"rating_key IN ({','.join('?' * len(keys))})")
                params += keys
            if titles:
                where.append(f"title IN ({','.join('?' * len(titles))})")
                params += titles
            row = conn.execute(
                f"""SELECT template_id, preset_id, source, COALESCE(poster_fallback_used, 0) AS pfb,
                           COALESCE(logo_fallback_used, 0) AS lfb
                    FROM poster_history
                    WHERE ({' OR '.join(where)})
                      AND action IN ('sent_to_plex', 'sent_to_media_server', 'overlay_refresh', 'overlay_only_sent')
                      AND COALESCE(status, 'success') = 'success'
                      AND (template_id IS NOT NULL OR preset_id IS NOT NULL)
                    ORDER BY datetime(created_at) DESC LIMIT 1""",
                params,
            ).fetchone()
            if not row:
                return None
            pfb, lfb = bool(row["pfb"]), bool(row["lfb"])
            return {
                "template_id": row["template_id"], "preset_id": row["preset_id"], "source": row["source"],
                "needs_retry": pfb or lfb,
                "retry_reason": "poster_fallback" if pfb else "logo_fallback" if lfb else None,
            }
    except Exception:
        return None


def get_last_plex_send_preset(media_type: str, tmdb_id: Optional[int]) -> Optional[Dict[str, Any]]:
    """The template/preset of the most recent poster sent to the Plex copy of
    this TMDb id (movie or TV series), or None. Lets a cached Plex render that's
    later delivered to Jellyfin/Emby record which preset it actually came from
    (Quirk #151) instead of an empty Template/Preset in History."""
    if not tmdb_id:
        return None
    table = "tv_cache" if media_type in ("tv", "tv-show") else "movie_cache"
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"SELECT rating_key FROM {table} WHERE tmdb_id = ? AND server_id = 'plex-1'",
                (tmdb_id,),
            )
            keys = [r["rating_key"] for r in cursor.fetchall() if r["rating_key"]]
            if not keys:
                return None
            placeholders = ",".join(["?"] * len(keys))
            cursor.execute(
                f"""SELECT template_id, preset_id FROM poster_history
                    WHERE rating_key IN ({placeholders})
                      AND action IN ('sent_to_plex', 'resent_to_plex')
                      AND (template_id IS NOT NULL OR preset_id IS NOT NULL)
                    ORDER BY datetime(created_at) DESC LIMIT 1""",
                keys,
            )
            row = cursor.fetchone()
            return {"template_id": row["template_id"], "preset_id": row["preset_id"]} if row else None
    except Exception:
        return None


def get_poster_status(
    library_id: Optional[str] = None,
    rating_keys: Optional[List[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Return latest sent/saved status per rating_key."""
    clauses = []
    params: List[Any] = []

    if library_id:
        clauses.append("library_id = ?")
        params.append(library_id)

    if rating_keys:
        placeholders = ",".join(["?"] * len(rating_keys))
        clauses.append(f"rating_key IN ({placeholders})")
        params.extend(rating_keys)

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    query = f"""
        SELECT rating_key, action, template_id, preset_id, created_at, server_id
        FROM poster_history
        {where_clause}
        ORDER BY created_at DESC
    """

    result: Dict[str, Dict[str, Any]] = {}
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

    row_keys = rows[0].keys() if rows else []
    for row in rows:
        rating_key = row["rating_key"]
        action = row["action"]
        created_at = row["created_at"]
        template_id = row["template_id"]
        preset_id = row["preset_id"]
        server_id = row["server_id"] if "server_id" in row_keys else "plex-1"

        if rating_key not in result:
            result[rating_key] = {
                "sent": None,
                "saved": None,
            }

        # Record the first (latest) occurrence for each action.
        # 'resent_to_plex' and 'sent_to_media_server' (Quirk #114) both
        # genuinely mean "this item's poster was sent somewhere" just as much
        # as 'sent_to_plex' does -- excluding either left the Batch Edit
        # grid's "Sent"/"Not sent" pill permanently blind to any item
        # resent from Local Assets, or delivered via the multi-server sync
        # path (which 'sent_to_media_server' covers unconditionally,
        # including a Plex delivery that went through sync rather than the
        # direct upload, Quirk #110 -- exactly the case that made "Fallout"/
        # "The Grand Tour" show "Not sent" despite a real, successful,
        # verified send moments earlier).
        if action in ("sent_to_plex", "resent_to_plex", "sent_to_media_server", "resent_to_media_server",
                      "overlay_only_sent") and result[rating_key]["sent"] is None:
            result[rating_key]["sent"] = {
                "template_id": template_id,
                "preset_id": preset_id,
                "created_at": created_at,
                "server_id": server_id,
            }
        elif action == "saved_local" and result[rating_key]["saved"] is None:
            result[rating_key]["saved"] = {
                "template_id": template_id,
                "preset_id": preset_id,
                "created_at": created_at,
            }

    return result


# ============================================
#  Poster Retry Queue Operations
# ============================================

# Reason used when a user manually queues an item from the editor because the
# poster they picked right now isn't textless yet -- distinct from the reasons
# batch.py generates automatically (no_logo, poster_fallback, etc.). Checked by
# batch.py/scheduler.py/history.py to require a genuinely textless poster before
# resolving the item, since the ordinary needs_retry check alone doesn't catch
# this case when fallbackPosterAction is "continue" (the default) -- see
# require_textless_poster in schemas.py.
RETRY_REASON_MANUAL_TEXTLESS = "manual_textless_pending"


# A retry row that only waits for a better-ranked MediUX creator (Quirk #250). The
# creator wait itself lives in the creator_wait column, so a row can also carry any
# other reason; this value is only used when there's no other reason.
RETRY_REASON_MEDIUX_CREATOR = "mediux_creator"

# TMDb/Fanart had no poster art at all for the title yet (NoPosterAvailableError):
# nothing was rendered or sent, and the retry job tries again until art exists.
RETRY_REASON_NO_POSTER = "no_poster"
_KEEP = object()


def add_to_retry_queue(
    rating_key: str,
    media_type: str,
    library_id: Optional[str],
    template_id: str,
    preset_id: str,
    title: Optional[str],
    reason: Optional[str],
    creator_wait: Optional[bool] = None,
    sent_creator: Any = _KEEP,
    sent_source: Any = _KEEP,
    from_plan: bool = False,
) -> None:
    """Add or update an item in the poster retry queue.

    ``reason`` None keeps an existing row's reason; ``""`` (or the creator placeholder)
    clears the ordinary reason. ``creator_wait`` None keeps the
    existing MediUX creator wait; True/False sets it. ``sent_creator``/``sent_source``
    are only written when given. A row left with no reason and no creator wait is
    deleted."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT reason, creator_wait, sent_creator, sent_source FROM poster_retry_queue "
                       "WHERE rating_key = ?", (rating_key,))
        old = cursor.fetchone()
        old_reason = old["reason"] if old else None
        if old_reason == RETRY_REASON_MEDIUX_CREATOR:
            old_reason = None
        wait = bool(old["creator_wait"]) if (old and creator_wait is None) else bool(creator_wait)
        if reason == RETRY_REASON_MEDIUX_CREATOR:
            reason = ""
        new_reason = reason if reason is not None else old_reason
        if not new_reason and wait:
            new_reason = RETRY_REASON_MEDIUX_CREATOR
        if not new_reason:
            cursor.execute("DELETE FROM poster_retry_queue WHERE rating_key = ?", (rating_key,))
            logger.debug("[RETRY] Removed %s (nothing left to wait for)", rating_key)
            return
        creator = (old["sent_creator"] if old else None) if sent_creator is _KEEP else sent_creator
        src = (old["sent_source"] if old else None) if sent_source is _KEEP else sent_source
        cursor.execute("""
            INSERT INTO poster_retry_queue
                (rating_key, media_type, library_id, template_id, preset_id, title, reason,
                 first_queued_at, last_attempted_at, retry_count, status,
                 creator_wait, sent_creator, sent_source, from_plan)
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0, 'pending', ?, ?, ?, ?)
            ON CONFLICT(rating_key) DO UPDATE SET
                template_id = excluded.template_id,
                preset_id = excluded.preset_id,
                reason = excluded.reason,
                status = 'pending',
                last_attempted_at = CURRENT_TIMESTAMP,
                creator_wait = excluded.creator_wait,
                sent_creator = excluded.sent_creator,
                sent_source = excluded.sent_source,
                from_plan = excluded.from_plan
        """, (rating_key, media_type, library_id, template_id, preset_id, title, new_reason,
              1 if wait else 0, creator, src, 1 if from_plan else 0))
    logger.debug("[RETRY] Queued %s (%s) reason=%s creator_wait=%s", rating_key, media_type, new_reason, wait)


def set_creator_sent(rating_key: str, creator: Optional[str], source: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute("UPDATE poster_retry_queue SET sent_creator = ?, sent_source = ? WHERE rating_key = ?",
                     (creator, source, rating_key))


def update_retry_attempt(rating_key: str) -> None:
    """Increment retry_count and update last_attempted_at for an item."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE poster_retry_queue
            SET retry_count = retry_count + 1,
                last_attempted_at = CURRENT_TIMESTAMP
            WHERE rating_key = ?
        """, (rating_key,))


def resolve_retry_queue_item(rating_key: str, status: str = "resolved") -> None:
    """Mark an item as resolved or manually overridden."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE poster_retry_queue SET status = ? WHERE rating_key = ?
        """, (status, rating_key))
    logger.debug("[RETRY] Resolved %s as %s", rating_key, status)


def remove_from_retry_queue(rating_key: str) -> None:
    """Remove an item from the retry queue (used on manual send)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM poster_retry_queue WHERE rating_key = ?", (rating_key,))
    logger.debug("[RETRY] Removed %s from retry queue (manual override)", rating_key)


def clear_retry_queue_for_library(library_id: str) -> int:
    """Remove every retry queue entry for a library (used when a library is removed
    from Settings — there's no point retrying posters for a library Simposter no
    longer tracks). Returns the number of rows removed."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM poster_retry_queue WHERE library_id = ?", (library_id,))
        removed = cursor.rowcount
    logger.info("[RETRY] Cleared %d retry queue entries for library %s", removed, library_id)
    return removed


def purge_server_cache(server_id: str) -> Dict[str, Any]:
    """Delete every cache-layer DB row belonging to one media server -- used when
    a server is removed in Settings → Connections. Covers movie/TV/collection
    cache rows, their label-cache rows, the server's pending retry-queue entries
    and any Media Mirror sync state where it was the source or a target.

    Deliberately does NOT touch poster_history (History is kept as a record of
    past activity, matching how removing a single library already works).

    Returns {"rating_keys": [...], "counts": {...}} -- the rating keys are handed
    back so the caller can delete the matching on-disk cache files. A key that is
    still cached under a DIFFERENT server is excluded from that list, so a purge
    can never delete another server's files (not a realistic collision -- Plex
    keys are short digits, Jellyfin/Emby's are GUIDs -- but cheap to rule out).
    """
    counts: Dict[str, int] = {}
    with get_db() as conn:
        cursor = conn.cursor()
        keys: set = set()
        for table in ("movie_cache", "tv_cache", "collection_cache"):
            cursor.execute(f"SELECT rating_key FROM {table} WHERE server_id = ?", (server_id,))
            keys.update(r[0] for r in cursor.fetchall() if r[0])

        shared: set = set()
        if keys:
            placeholders = ",".join("?" * len(keys))
            for table in ("movie_cache", "tv_cache", "collection_cache"):
                cursor.execute(
                    f"SELECT rating_key FROM {table} WHERE server_id != ? AND rating_key IN ({placeholders})",
                    (server_id, *keys),
                )
                shared.update(r[0] for r in cursor.fetchall())
        own_keys = sorted(keys - shared)

        for table in ("movie_cache", "tv_cache", "collection_cache", "poster_retry_queue", "poster_fingerprints",
                      "media_server_item_etags", "season_media_info", "server_ratings"):
            cursor.execute(f"DELETE FROM {table} WHERE server_id = ?", (server_id,))
            counts[table] = cursor.rowcount

        if own_keys:
            placeholders = ",".join("?" * len(own_keys))
            for table in ("label_cache", "tv_label_cache"):
                cursor.execute(f"DELETE FROM {table} WHERE rating_key IN ({placeholders})", own_keys)
                counts[table] = cursor.rowcount
            # Retry rows aren't always tagged with their real server_id (the
            # column defaults to 'plex-1'), so also match them by rating key.
            cursor.execute(f"DELETE FROM poster_retry_queue WHERE rating_key IN ({placeholders})", own_keys)
            counts["poster_retry_queue"] += cursor.rowcount

        cursor.execute(
            "DELETE FROM mirror_sync_state WHERE source_server_id = ? OR target_server_id = ?",
            (server_id, server_id),
        )
        counts["mirror_sync_state"] = cursor.rowcount

        cursor.execute("DELETE FROM overlay_state WHERE server_id = ?", (server_id,))
        counts["overlay_state"] = cursor.rowcount
        cursor.execute("DELETE FROM overlay_state_parked WHERE server_id = ?", (server_id,))
        cursor.execute("DELETE FROM overlay_only_hashes WHERE server_id = ?", (server_id,))

    logger.info("[MEDIA_SERVER] Purged DB cache for removed server %s: %s", server_id, counts)
    try:
        from . import poster_drift
        poster_drift.remove_sent_copies(server_id)
    except Exception:
        pass
    try:
        from . import overlay_only
        counts["clean_base"] = overlay_only.remove_server_clean_bases(server_id)
    except Exception:
        pass
    try:
        from . import title_card_overlays
        counts["title_card_overlays"] = title_card_overlays.remove_server(server_id)
    except Exception:
        pass
    try:
        from . import thumb_overlays
        counts["thumb_overlays"] = thumb_overlays.remove_server(server_id)
    except Exception:
        pass
    return {"rating_keys": own_keys, "counts": counts}


def get_pending_retry_items(max_attempts: int = 0) -> List[Dict[str, Any]]:
    """
    Return all pending retry items. max_attempts is accepted for older callers
    but no longer filters: the retry job removes rows at the cap itself, and a
    row filtered out here was never seen by the job, so it sat in the queue
    as pending forever.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM poster_retry_queue
            WHERE status = 'pending'
            ORDER BY last_attempted_at ASC
        """)
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def get_retry_queue(include_resolved: bool = False) -> List[Dict[str, Any]]:
    """Return retry queue items for UI display."""
    with get_db() as conn:
        cursor = conn.cursor()
        if include_resolved:
            cursor.execute("""
                SELECT * FROM poster_retry_queue ORDER BY first_queued_at DESC LIMIT 500
            """)
        else:
            # "abandoned" items are deleted outright when detected (see scheduler.py) rather
            # than kept and filtered here -- an abandoned item's title commonly reappears
            # under a brand-new rating_key (delete-then-re-add, see Quirk #41), and leaving
            # the old abandoned row around made that look like a duplicate queue entry for
            # the same title. This clause only still matters for a legacy DB with rows from
            # before that change (also swept once on startup, see init_database()).
            cursor.execute("""
                SELECT * FROM poster_retry_queue
                WHERE status = 'pending'
                ORDER BY first_queued_at DESC LIMIT 500
            """)
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def get_retry_queue_count() -> int:
    """Return count of pending retry items."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM poster_retry_queue WHERE status = 'pending'")
        return cursor.fetchone()[0]


def has_poster_been_sent(rating_key: str) -> bool:
    """Check if a poster has already been sent to Plex for this rating_key."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM poster_history WHERE rating_key = ? AND action = 'sent_to_plex' LIMIT 1",
            (rating_key,),
        )
        return cursor.fetchone() is not None


_STREAMING_PROVIDER_TTL = 604800  # 7 days


def get_cached_providers(tmdb_id, media_type: str, region: str):
    """Return cached flatrate provider list for (tmdb_id, media_type, region), or None if missing/stale."""
    import json as _json
    import time as _time
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT providers_json, fetched_at FROM streaming_provider_cache WHERE tmdb_id=? AND media_type=? AND region=?",
            (str(tmdb_id), media_type, region),
        )
        row = cursor.fetchone()
        if row and row["fetched_at"] and (_time.time() - row["fetched_at"]) < _STREAMING_PROVIDER_TTL:
            try:
                return _json.loads(row["providers_json"] or "[]")
            except Exception:
                return None
    return None


def upsert_cached_providers(tmdb_id, media_type: str, region: str, providers: list) -> None:
    """Insert or replace streaming provider cache entry."""
    import json as _json
    import time as _time
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO streaming_provider_cache (tmdb_id, media_type, region, providers_json, fetched_at) VALUES (?,?,?,?,?)",
            (str(tmdb_id), media_type, region, _json.dumps(providers), int(_time.time())),
        )


# ---------------------------------------------------------------------------
# Cleanup tool (backend/api/cleanup.py) -- reference-set lookups used to decide
# whether a cached file/row is still "known good" (referenced by something
# real) or an orphan candidate. See CLAUDE.md's Cleanup Tool quirk.
# ---------------------------------------------------------------------------

def get_all_known_rating_keys() -> set:
    """Every rating_key Simposter currently has a movie_cache/tv_cache row for --
    the reference set disk-cache orphan detection is diffed against. Reflects
    the state as of the last successful library scan, not a live Plex check."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT rating_key FROM movie_cache")
        keys = {row["rating_key"] for row in cursor.fetchall()}
        cursor.execute("SELECT rating_key FROM tv_cache")
        keys.update(row["rating_key"] for row in cursor.fetchall())
    return keys


def get_all_item_keys() -> set:
    """Every item id any cache table knows: movies, shows, collections, seasons
    and tracked overlay posters. The reference set for the resend cache and the
    kept sent copies, which are keyed by item id and (unlike the display caches)
    also hold seasons and collections."""
    keys = set(get_all_known_rating_keys())
    try:
        with get_db() as conn:
            for table in ("collection_cache", "season_media_info", "overlay_state"):
                try:
                    keys.update(r[0] for r in conn.execute(f"SELECT rating_key FROM {table}").fetchall() if r[0])
                except Exception:
                    pass
    except Exception:
        pass
    return keys


# v2.3: tables that remember what was sent to a title, and the column that says
# which title a row is about. A row whose title left every library is only
# weight: nothing reads it again (a re-imported title gets a new id).
_SENT_RECORD_TABLES = (
    ("poster_fingerprints", "rating_key", "sent_at"),
    ("overlay_only_hashes", "rating_key", "sent_at"),
    ("thumb_overlays", "item_id", "updated_at"),
    ("title_card_overlays", "show_key", "updated_at"),
    ("title_card_sent", "show_key", "changed_at"),
)
GONE_RECORD_DAYS = 30


def get_gone_title_records(days: int = GONE_RECORD_DAYS) -> List[Dict[str, Any]]:
    """[{table, rowid, row}] for titles no library has any more, sent more than
    ``days`` ago. A server with no scanned title at all is left out: that means
    "not scanned", not "everything is gone"."""
    known = {str(k) for k in get_all_item_keys()}
    out: List[Dict[str, Any]] = []
    if not known:
        return out
    with get_db() as conn:
        servers = set()
        for table in ("movie_cache", "tv_cache"):
            servers.update(str(r[0] or "plex-1") for r in conn.execute(f"SELECT DISTINCT server_id FROM {table}").fetchall())
        for table, key, when in _SENT_RECORD_TABLES:
            try:
                rows = conn.execute(
                    f"SELECT rowid AS _rowid, * FROM {table} WHERE {key} IS NOT NULL AND {key} != '' "
                    f"AND ({when} IS NULL OR datetime({when}) IS NULL OR datetime({when}) < datetime('now', ?))",
                    (f"-{int(days)} days",)).fetchall()
            except sqlite3.Error:
                continue   # made on first use, so it may not be there yet
            for r in rows:
                row = dict(r)
                rowid = row.pop("_rowid")
                if str(row[key]) in known or str(row.get("server_id") or "plex-1") not in servers:
                    continue
                out.append({"table": table, "rowid": rowid, "row": row})
    return out


def delete_gone_title_records(records: List[Dict[str, Any]]) -> int:
    with get_db() as conn:
        for r in records:
            conn.execute(f"DELETE FROM {_sent_record_table(r['table'])} WHERE rowid = ?", (r["rowid"],))
    return len(records)


def restore_gone_title_records(records: List[Dict[str, Any]]) -> int:
    """Puts trashed records back; one made since then wins."""
    with get_db() as conn:
        for r in records:
            table = _sent_record_table(r["table"])
            have = {c[1] for c in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            cols = [c for c in r["row"] if c in have]
            conn.execute(f"INSERT OR IGNORE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                         [r["row"][c] for c in cols])
    return len(records)


def _sent_record_table(name: str) -> str:
    if name not in {t[0] for t in _SENT_RECORD_TABLES}:
        raise ValueError(f"not a sent-records table: {name}")
    return name


def get_referenced_history_thumbnails() -> set:
    """File names of the History thumbnails some row still points at."""
    names = set()
    with get_db() as conn:
        for (p,) in conn.execute("SELECT thumbnail_path FROM poster_history WHERE thumbnail_path IS NOT NULL AND thumbnail_path != ''").fetchall():
            names.add(Path(p).name)
        try:  # title card previews (v2.2.0-beta.28)
            for (raw,) in conn.execute("SELECT card_previews FROM poster_history WHERE card_previews IS NOT NULL").fetchall():
                names.update(card_preview_files(raw))
        except Exception:
            pass
    return names


def card_preview_files(raw: Any) -> List[str]:
    """File names of a History row's title card previews (its card_previews column)."""
    try:
        data = json.loads(raw) if isinstance(raw, str) and raw else (raw or {})
        return [Path(str(c["file"])).name for c in data.get("cards") or [] if c.get("file")]
    except Exception:
        return []


def get_all_preset_reference_blob() -> str:
    """Every preset's options_json + season_options_json, concatenated into one
    string. Used for a cheap `needle in blob` substring check (e.g. "is this
    uploaded file's URL referenced by any saved preset") instead of one query
    per candidate file -- fine here since presets are small and few, and this
    only needs to answer "does this string appear anywhere," not parse JSON."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT options_json, season_options_json FROM presets")
        rows = cursor.fetchall()
    return "\n".join(f"{r['options_json']}\n{r['season_options_json']}" for r in rows)


def get_all_overlay_elements_blob() -> str:
    """Every overlay_configs.elements_json, concatenated -- same substring-check
    approach as get_all_preset_reference_blob(), used to find overlay_assets
    rows no longer referenced by any overlay config's badge/image elements."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT elements_json FROM overlay_configs")
        rows = cursor.fetchall()
    return "\n".join(r["elements_json"] or "" for r in rows)


def get_all_preset_template_pairs() -> set:
    """Every (template_id, preset_id) pair with a saved preset -- the reference
    set the overlay effect cache (config/overlays/{template_id}/{preset_id}.png)
    is diffed against. A file whose pair isn't in this set means the preset it
    was rendered for has since been deleted or renamed."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT template_id, id FROM presets")
        return {(row["template_id"], row["id"]) for row in cursor.fetchall()}


def get_poster_history_count_older_than(days: int) -> int:
    """Row count for the 'old History entries' cleanup category preview -- kept
    separate from the export+delete function below so the scan/report step
    never mutates anything."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) as c FROM poster_history WHERE created_at < datetime('now', ?)",
            (f"-{int(days)} days",),
        )
        row = cursor.fetchone()
        return int(row["c"]) if row else 0


def export_and_delete_poster_history_older_than(days: int) -> list:
    """Used only by the actual 'Clean Selected' step (never by the dry-run scan)
    -- selects every poster_history row older than `days`, returns them as plain
    dicts (the caller writes these to the trash batch's JSON snapshot before
    this function deletes the rows), all inside one transaction so a crash
    between select and delete can't lose or duplicate rows."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM poster_history WHERE created_at < datetime('now', ?)",
            (f"-{int(days)} days",),
        )
        rows = [dict(row) for row in cursor.fetchall()]
        if rows:
            ids = [r["id"] for r in rows]
            placeholders = ",".join("?" * len(ids))
            cursor.execute(f"DELETE FROM poster_history WHERE id IN ({placeholders})", ids)
    logger.info("[CLEANUP] Exported and deleted %d old poster_history rows (older than %d days)", len(rows), days)
    return rows


def restore_poster_history_rows(rows: list) -> None:
    """Re-inserts poster_history rows previously removed by
    export_and_delete_poster_history_older_than() -- used by the trash
    'Restore' action. Uses INSERT OR IGNORE on the original id so restoring
    the same batch twice is a harmless no-op rather than a duplicate/error."""
    if not rows:
        return
    with get_db() as conn:
        cursor = conn.cursor()
        for r in rows:
            cols = list(r.keys())
            placeholders = ",".join("?" * len(cols))
            cursor.execute(
                f"INSERT OR IGNORE INTO poster_history ({','.join(cols)}) VALUES ({placeholders})",
                [r[c] for c in cols],
            )
    logger.info("[CLEANUP] Restored %d poster_history rows", len(rows))


def _media_server_id(server_type: str, url: str) -> str:
    """Same id as frontend/src/services/mediaServerId.ts (FNV-1a of the
    normalized URL), so a server added from an env var and the same server
    added in Settings get one id."""
    text = url.strip().lower().rstrip("/")
    h = 0x811C9DC5
    units = text.encode("utf-16-le")  # JS charCodeAt works on UTF-16 code units
    for i in range(0, len(units), 2):
        h ^= units[i] | (units[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{server_type}-{h:x}"


@_invalidates_run_cache
def seed_jellyfin_from_env():
    """JELLYFIN_URL + JELLYFIN_API_KEY (e.g. from an Unraid template) add a
    Jellyfin server to Settings > Connections, once. After that the server
    is the user's: edits and removal in the UI stick (a removed server isn't
    added back on restart), and changing JELLYFIN_URL adds the new server."""
    import os
    url = (os.getenv("JELLYFIN_URL") or "").strip().rstrip("/")
    api_key = (os.getenv("JELLYFIN_API_KEY") or "").strip()
    if not url or not api_key:
        return
    server_id = _media_server_id("jellyfin", url)
    marker = f"env_jellyfin:{server_id}"
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            if cursor.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (marker,)).fetchone():
                return
            row = cursor.execute("SELECT value FROM settings WHERE key = 'mediaServers' LIMIT 1").fetchone()
            try:
                servers = json.loads(row["value"]) if row and row["value"] else []
            except ValueError:
                servers = []
            if not isinstance(servers, list):
                servers = []
            if not any(isinstance(s, dict) and s.get("id") == server_id for s in servers):
                servers.append({"id": server_id, "type": "jellyfin", "name": "Jellyfin", "url": url,
                                "apiKey": api_key, "enabled": True})
                cursor.execute(
                    "INSERT INTO settings (key, value, category) VALUES ('mediaServers', ?, NULL) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (json.dumps(servers),),
                )
                logger.info("[DB] Added Jellyfin server from JELLYFIN_URL (%s)", server_id)
            cursor.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (marker,))
            conn.commit()
    except Exception as e:
        logger.warning("[DB] Could not add Jellyfin server from env: %s", e)


# Initialize database on module import
init_database()
# Copy environment variables to UI settings on startup
copy_env_to_ui_settings()
seed_jellyfin_from_env()


# ---------------------------------------------------------------------------
# MDBList caches (backend/mdblist_client.py)
# ---------------------------------------------------------------------------

def get_item_ratings(cache_key: str) -> Optional[Tuple[Dict[str, Any], float]]:
    """(ratings dict, fetched_at epoch) or None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT data_json, fetched_at FROM item_ratings WHERE cache_key = ?", (cache_key,)
        ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["data_json"] or "{}"), float(row["fetched_at"])
    except (TypeError, ValueError):
        return None


def save_item_ratings(cache_key: str, data: Dict[str, Any], fetched_at: float) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO item_ratings (cache_key, data_json, fetched_at) VALUES (?, ?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET data_json = excluded.data_json, fetched_at = excluded.fetched_at",
            (cache_key, json.dumps(data), fetched_at),
        )
        conn.commit()


def save_item_ratings_many(rows) -> None:
    """save_item_ratings() for many (cache_key, data, fetched_at) rows in one transaction (v2.2.0)."""
    rows = [(k, json.dumps(d), t) for k, d, t in rows]
    if not rows:
        return
    with get_db() as conn:
        conn.executemany(
            "INSERT INTO item_ratings (cache_key, data_json, fetched_at) VALUES (?, ?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET data_json = excluded.data_json, fetched_at = excluded.fetched_at",
            rows,
        )


# --------------------------------------------------------------------------
# TMDb answers (v2.2.0-beta.33, tmdb_client._cached_tmdb_get)
# --------------------------------------------------------------------------

def tmdb_cache_get(path: str) -> Optional[Tuple[int, Optional[Any], float]]:
    """(status, decoded JSON body or None, expires_at) for a stored TMDb answer
    that hasn't expired, else None."""
    import zlib
    with get_db() as conn:
        row = conn.execute("SELECT status, body, expires_at FROM tmdb_cache WHERE path = ? AND expires_at > ?",
                           (path, time.time())).fetchone()
    if not row:
        return None
    body = None
    if row["body"] is not None:
        try:
            body = json.loads(zlib.decompress(row["body"]).decode("utf-8"))
        except (zlib.error, ValueError, UnicodeDecodeError):
            return None
    return int(row["status"]), body, float(row["expires_at"])


_tmdb_cache_pruned_at = 0.0


def tmdb_cache_put(path: str, status: int, body: Optional[Any], expires_at: float) -> None:
    """Store a TMDb answer (body None for a 404). Expired rows are deleted at
    most once an hour, on a write."""
    global _tmdb_cache_pruned_at
    import zlib
    now = time.time()
    blob = None if body is None else zlib.compress(json.dumps(body, separators=(",", ":")).encode("utf-8"), 6)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO tmdb_cache (path, status, body, fetched_at, expires_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET status = excluded.status, body = excluded.body, "
            "fetched_at = excluded.fetched_at, expires_at = excluded.expires_at",
            (path, int(status), blob, now, float(expires_at)))
        if now - _tmdb_cache_pruned_at > 3600:
            _tmdb_cache_pruned_at = now
            conn.execute("DELETE FROM tmdb_cache WHERE expires_at <= ?", (now,))


def tmdb_cache_forget(paths: Optional[List[str]] = None) -> int:
    """Delete the stored answers for these paths, or every one (paths None)."""
    with get_db() as conn:
        if paths is None:
            return max(conn.execute("DELETE FROM tmdb_cache").rowcount, 0)
        if not paths:
            return 0
        cur = conn.executemany("DELETE FROM tmdb_cache WHERE path = ?", [(p,) for p in paths])
        return max(cur.rowcount, 0)


def get_list_cache(list_url: str) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT title, movie_ids_json, show_ids_json, fetched_at FROM list_cache WHERE list_url = ?", (list_url,)
        ).fetchone()
    if not row:
        return None
    try:
        return {
            "title": row["title"],
            "movie_ids": json.loads(row["movie_ids_json"] or "[]"),
            "show_ids": json.loads(row["show_ids_json"] or "[]"),
            "fetched_at": float(row["fetched_at"]),
        }
    except (TypeError, ValueError):
        return None


def save_list_cache(list_url: str, title: Optional[str], movie_ids: List[int], show_ids: List[int], fetched_at: float) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO list_cache (list_url, title, movie_ids_json, show_ids_json, fetched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(list_url) DO UPDATE SET title = excluded.title, movie_ids_json = excluded.movie_ids_json, "
            "show_ids_json = excluded.show_ids_json, fetched_at = excluded.fetched_at",
            (list_url, title, json.dumps(movie_ids), json.dumps(show_ids), fetched_at),
        )
        conn.commit()


def get_all_list_cache() -> List[Dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT list_url, title, movie_ids_json, show_ids_json, fetched_at FROM list_cache ORDER BY list_url"
        ).fetchall()
    out = []
    for row in rows:
        try:
            out.append({
                "url": row["list_url"],
                "title": row["title"],
                "movies": len(json.loads(row["movie_ids_json"] or "[]")),
                "shows": len(json.loads(row["show_ids_json"] or "[]")),
                "fetched_at": float(row["fetched_at"]),
            })
        except (TypeError, ValueError):
            continue
    return out


# List-source sign-ins (backend/list_sources.py)

def get_list_source_auth(provider: str) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT data_json FROM list_source_auth WHERE provider = ?", (provider,)).fetchone()
    if not row:
        return {}
    try:
        data = json.loads(row["data_json"] or "{}")
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def save_list_source_auth(provider: str, data: Dict[str, Any]) -> None:
    import time as _time
    with get_db() as conn:
        conn.execute(
            "INSERT INTO list_source_auth (provider, data_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(provider) DO UPDATE SET data_json = excluded.data_json, updated_at = excluded.updated_at",
            (provider, json.dumps(data), _time.time()),
        )
        conn.commit()


def delete_list_source_auth(provider: str) -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM list_source_auth WHERE provider = ?", (provider,))
        conn.commit()


# ---------------------------------------------------------------- Poster API cache
_PAC_COLS = ("rowid AS id, media_type, tmdb_id, season_index, preset_key, source, file_path, "
             "title, preset_hash, created_at, last_served_at, hits")


def poster_api_cache_get(media_type: str, tmdb_id: int, season_index: int, preset_key: str, source: str) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(
            f"SELECT {_PAC_COLS} FROM poster_api_cache WHERE media_type=? AND tmdb_id=? "
            "AND season_index=? AND preset_key=? AND source=?",
            (media_type, tmdb_id, season_index, preset_key, source)).fetchone()
    return dict(row) if row else None


def poster_api_cache_put(media_type: str, tmdb_id: int, season_index: int, preset_key: str, source: str,
                         file_path: str, title: Optional[str], preset_hash: Optional[str]) -> None:
    """Upsert a row. Existing hits/last_served_at are kept; created_at is refreshed."""
    with get_db() as conn:
        conn.execute("""
            INSERT INTO poster_api_cache (media_type, tmdb_id, season_index, preset_key, source,
                                          file_path, title, preset_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(media_type, tmdb_id, season_index, preset_key, source) DO UPDATE SET
                file_path = excluded.file_path, title = excluded.title,
                preset_hash = excluded.preset_hash, created_at = CURRENT_TIMESTAMP
        """, (media_type, tmdb_id, season_index, preset_key, source, file_path, title, preset_hash))


def poster_api_cache_delete(media_type: str, tmdb_id: int, season_index: int, preset_key: str, source: str) -> int:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM poster_api_cache WHERE media_type=? AND tmdb_id=? AND season_index=? "
            "AND preset_key=? AND source=?", (media_type, tmdb_id, season_index, preset_key, source))
        return cur.rowcount


def poster_api_cache_touch(media_type: str, tmdb_id: int, season_index: int, preset_key: str, source: str) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE poster_api_cache SET last_served_at=CURRENT_TIMESTAMP, hits=hits+1 "
            "WHERE media_type=? AND tmdb_id=? AND season_index=? AND preset_key=? AND source=?",
            (media_type, tmdb_id, season_index, preset_key, source))


def poster_api_cache_rows_for_key(media_type: str, tmdb_id: int, season_index: int, preset_key: str,
                                  source: Optional[str] = None) -> List[Dict[str, Any]]:
    sql = (f"SELECT {_PAC_COLS} FROM poster_api_cache WHERE media_type=? AND tmdb_id=? "
           "AND season_index=? AND preset_key=?")
    params: list = [media_type, tmdb_id, season_index, preset_key]
    if source:
        sql += " AND source=?"
        params.append(source)
    with get_db() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def poster_api_cache_list(search: str, media_type: Optional[str], source: Optional[str],
                          offset: int, limit: int) -> Tuple[List[Dict[str, Any]], int]:
    poster_api_flush_pending()
    where, params = [], []
    search = (search or "").strip()
    if search:
        if search.isdigit() and len(search) <= 18:  # longer won't fit SQLite's 64-bit ints
            where.append("(title LIKE ? COLLATE NOCASE OR tmdb_id = ?)")
            params += [f"%{search}%", int(search)]
        else:
            where.append("title LIKE ? COLLATE NOCASE")
            params.append(f"%{search}%")
    if media_type:
        where.append("media_type = ?")
        params.append(media_type)
    if source:
        where.append("source = ?")
        params.append(source)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM poster_api_cache{clause}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT {_PAC_COLS} FROM poster_api_cache{clause} "
            "ORDER BY last_served_at IS NULL, last_served_at DESC, created_at DESC, rowid DESC LIMIT ? OFFSET ?",
            params + [limit, offset]).fetchall()
    return [dict(r) for r in rows], total


def poster_api_cache_stale_rendered(days: int) -> List[Dict[str, Any]]:
    """Rendered rows whose last_served_at (or created_at, if never served) is older than `days`."""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT {_PAC_COLS} FROM poster_api_cache WHERE source='rendered' "
            "AND COALESCE(last_served_at, created_at) < datetime('now', ?)",
            (f"-{int(days)} days",)).fetchall()
    return [dict(r) for r in rows]


def poster_api_cache_restore_row(row: Dict[str, Any]) -> None:
    """Re-insert a row exactly as exported (incl. hits and timestamps); replaces any row with the same key."""
    with get_db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO poster_api_cache (media_type, tmdb_id, season_index, preset_key, source,
                file_path, title, preset_hash, created_at, last_served_at, hits)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (row["media_type"], row["tmdb_id"], row["season_index"], row["preset_key"], row["source"],
              row["file_path"], row.get("title"), row.get("preset_hash"), row.get("created_at"),
              row.get("last_served_at"), row.get("hits") or 0))


def poster_api_cache_get_by_id(row_id: int) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(f"SELECT {_PAC_COLS} FROM poster_api_cache WHERE rowid=?", (int(row_id),)).fetchone()
    return dict(row) if row else None


def poster_api_cache_counts() -> Dict[str, int]:
    poster_api_flush_pending()
    with get_db() as conn:
        rows = conn.execute("SELECT source, COUNT(*) AS n FROM poster_api_cache GROUP BY source").fetchall()
    return {r["source"]: r["n"] for r in rows}


POSTER_API_REQUESTS_KEEP = 2000


def poster_api_request_log(media_type: Optional[str], tmdb_id: Optional[int], season: Optional[int],
                           preset: str, group_id: str, result: str, title: Optional[str],
                           duration_ms: int) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO poster_api_requests (media_type, tmdb_id, season_index, preset, group_id, result, title, duration_ms) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (media_type, tmdb_id, season, preset or "", group_id or "", result, title, int(duration_ms)))
        conn.execute(
            "DELETE FROM poster_api_requests WHERE id <= "
            "(SELECT id FROM poster_api_requests ORDER BY id DESC LIMIT 1 OFFSET ?)",
            (POSTER_API_REQUESTS_KEEP,))


# Poster API bookkeeping (request history + hit counters) is queued and written by
# one background thread, so serving a cached poster never waits for a commit.
# Each commit costs ~100 ms on slow disks, and SQLite takes one writer at a time,
# so writing in the request made concurrent cache hits queue behind each other.
import threading as _pa_threading

_PA_FLUSH_SECONDS = 1.0
_pa_lock = _pa_threading.Lock()
_pa_requests: List[tuple] = []
_pa_touches: List[tuple] = []
_pa_thread: Optional[_pa_threading.Thread] = None


def _pa_start_writer() -> None:
    global _pa_thread
    if _pa_thread is not None and _pa_thread.is_alive():
        return
    _pa_thread = _pa_threading.Thread(target=_pa_writer_loop, name="poster-api-writer", daemon=True)
    _pa_thread.start()


def _pa_writer_loop() -> None:
    while True:
        time.sleep(_PA_FLUSH_SECONDS)
        try:
            poster_api_flush_pending()
        except Exception:
            logger.debug("[POSTER API] Could not write request history", exc_info=True)


def poster_api_queue_request(media_type: Optional[str], tmdb_id: Optional[int], season: Optional[int],
                             preset: str, group_id: str, result: str, title: Optional[str],
                             duration_ms: int) -> None:
    """Queue a request-history row; written within about a second."""
    with _pa_lock:
        _pa_requests.append((media_type, tmdb_id, season, preset or "", group_id or "", result, title,
                             int(duration_ms)))
        _pa_start_writer()


def poster_api_queue_touch(media_type: str, tmdb_id: int, season_index: int, preset_key: str,
                           source: str) -> None:
    """Queue a hit (last_served_at + hits) on a poster_api_cache row."""
    with _pa_lock:
        _pa_touches.append((media_type, tmdb_id, season_index, preset_key, source))
        _pa_start_writer()


def poster_api_flush_pending() -> None:
    """Write everything queued so far in one transaction. Readers of the history and
    the tiles call this first so the page never shows a stale count."""
    with _pa_lock:
        reqs, touches = list(_pa_requests), list(_pa_touches)
        _pa_requests.clear()
        _pa_touches.clear()
    if not reqs and not touches:
        return
    try:
        with get_db() as conn:
            if reqs:
                conn.executemany(
                    "INSERT INTO poster_api_requests (media_type, tmdb_id, season_index, preset, group_id, "
                    "result, title, duration_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", reqs)
                conn.execute(
                    "DELETE FROM poster_api_requests WHERE id <= "
                    "(SELECT id FROM poster_api_requests ORDER BY id DESC LIMIT 1 OFFSET ?)",
                    (POSTER_API_REQUESTS_KEEP,))
            if touches:
                conn.executemany(
                    "UPDATE poster_api_cache SET last_served_at=CURRENT_TIMESTAMP, hits=hits+1 "
                    "WHERE media_type=? AND tmdb_id=? AND season_index=? AND preset_key=? AND source=?",
                    touches)
    except Exception:
        # put them back so the next flush retries (bounded, so a broken DB can't grow it forever)
        with _pa_lock:
            _pa_requests[:0] = reqs[-POSTER_API_REQUESTS_KEEP:]
            _pa_touches[:0] = touches[-5000:]
        raise


def _pa_flush_at_exit() -> None:
    try:
        poster_api_flush_pending()
    except Exception:
        pass


import atexit as _pa_atexit
_pa_atexit.register(_pa_flush_at_exit)


def poster_api_requests_list(result: Optional[str], search: str, offset: int,
                             limit: int) -> Tuple[List[Dict[str, Any]], int, Dict[str, int]]:
    """Newest first. Also returns the count per result over the whole history."""
    poster_api_flush_pending()
    where, params = [], []
    if result:
        where.append("result = ?")
        params.append(result)
    search = (search or "").strip()
    if search:
        if search.isdigit() and len(search) <= 18:  # longer won't fit SQLite's 64-bit ints
            where.append("(title LIKE ? COLLATE NOCASE OR tmdb_id = ?)")
            params += [f"%{search}%", int(search)]
        else:
            where.append("title LIKE ? COLLATE NOCASE")
            params.append(f"%{search}%")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM poster_api_requests{clause}", params).fetchone()[0]
        rows = conn.execute(f"SELECT * FROM poster_api_requests{clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                            params + [limit, offset]).fetchall()
        counts = {r["result"]: r["n"] for r in conn.execute(
            "SELECT result, COUNT(*) AS n FROM poster_api_requests GROUP BY result").fetchall()}
    return [dict(r) for r in rows], total, counts


def poster_api_requests_clear() -> int:
    poster_api_flush_pending()
    with get_db() as conn:
        return conn.execute("DELETE FROM poster_api_requests").rowcount


def get_title_for_tmdb_id(media_type: str, tmdb_id: int) -> Optional[str]:
    """Cached library title for a TMDb id (movie_cache / tv_cache), or None."""
    table = "tv_cache" if media_type in ("tv", "tv-show") else "movie_cache"
    with get_db() as conn:
        row = conn.execute(
            f"SELECT title FROM {table} WHERE tmdb_id = ? AND title IS NOT NULL ORDER BY updated_at DESC LIMIT 1",
            (int(tmdb_id),)).fetchone()
    return row["title"] if row else None
