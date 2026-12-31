"""A smaller database (v2.2.0-beta.33).

pj's database had grown to about 200 MB, mostly from data kept in a bulky form:

  * mediux_etags.body and mediux_sets.sets_json: MediUX answers kept as plain
    JSON text. They are now stored zlib-compressed (a BLOB); old text rows
    still read as before.
  * fingerprints (title_card_sent, poster_fingerprints, title_card_overlays):
    a 16x24 thumbnail kept as base64 text (1,536 characters). The database now
    keeps the raw 1,152 bytes. Code outside the database still sees the same
    base64 text: fp_from_db() turns the stored bytes back into exactly the
    text that was stored before, so every comparison gives the same answer.
  * overlay_state: the layer looks ("_designs") are kept once in
    overlay_designs (see database.upsert_overlay_state).
  * History lines of overlay refreshes and the refresh log are kept 30 days.

The rows already stored are moved to the new forms once, in the background
after start-up (each step marked done in applied_migrations, in small batches,
so a restart part-way through just carries on). Then the file is compacted
once with VACUUM. housekeeping() runs once a day for the time limits.

No imports from config here (the tests use this module on its own).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import sqlite3
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import database as db

logger = logging.getLogger("simposter")

# How long a stored MediUX answer is kept for ETag reuse (was in mediux_client).
ETAG_KEEP_SECONDS = 30 * 86400
# History lines of overlay refreshes: kept this many days, and always the newest
# HISTORY_KEEP_NEWEST per title and server.
REFRESH_HISTORY_DAYS = 30
HISTORY_KEEP_NEWEST = 3
# The overlay refresh log (the per-run list on the Overlay Refresh page).
REFRESH_LOG_DAYS = 30

_MARK_ETAGS = "db_compact_mediux_etags_v1"
_MARK_SETS = "db_compact_mediux_sets_v1"
_MARK_FPS = "db_compact_fingerprints_v1"
_MARK_DESIGNS = "db_compact_overlay_designs_v1"
_MARK_VACUUM = "db_compact_vacuum_v1"

# Tables whose `fingerprint` column holds a drift fingerprint (thumb_overlays,
# 219 rows on pj's server, keeps text).
FINGERPRINT_TABLES = ("title_card_sent", "poster_fingerprints", "title_card_overlays")


# --------------------------------------------------------------------------
# Compressed text
# --------------------------------------------------------------------------

def pack_text(text: Optional[str]) -> Optional[bytes]:
    """Text to store compressed (a BLOB)."""
    if text is None:
        return None
    return zlib.compress(text.encode("utf-8"), 6)


def unpack_text(value: Any) -> Optional[str]:
    """A stored value back to text: text rows (stored before v2.2.0-beta.33) as
    they are, compressed rows unpacked. None when it can't be read."""
    if value is None or isinstance(value, str):
        return value
    try:
        return zlib.decompress(bytes(value)).decode("utf-8")
    except (zlib.error, UnicodeDecodeError, TypeError, ValueError):
        return None


# --------------------------------------------------------------------------
# Fingerprints
# --------------------------------------------------------------------------

def fp_to_db(fp: Any) -> Any:
    """A fingerprint (base64 text from poster_drift.fingerprint()) as stored:
    its raw bytes. Only text that is exactly base64.b64encode() of its bytes is
    turned into bytes, so fp_from_db() always gives back the very same text;
    anything else (None, "", text that isn't such base64) is stored unchanged."""
    if fp is None or isinstance(fp, (bytes, bytearray, memoryview)):
        return bytes(fp) if fp is not None else None
    if not isinstance(fp, str) or not fp:
        return fp
    try:
        raw = base64.b64decode(fp, validate=True)
    except (ValueError, TypeError):
        return fp
    return raw if raw and base64.b64encode(raw).decode("ascii") == fp else fp


def fp_from_db(value: Any) -> Any:
    """A stored fingerprint as the base64 text the rest of Simposter uses:
    raw bytes (v2.2.0-beta.33) are encoded, text (older rows) is returned as is."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return base64.b64encode(bytes(value)).decode("ascii")
    return value


def fp_raw(value: Any) -> bytes:
    """The fingerprint's bytes, from either stored form (for comparing)."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    return base64.b64decode(value)


# --------------------------------------------------------------------------
# One-time moves to the new forms
# --------------------------------------------------------------------------

def _done(marker: str) -> bool:
    try:
        with db.get_db() as conn:
            return bool(conn.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (marker,)).fetchone())
    except Exception:
        return False


def _mark(marker: str) -> None:
    with db.get_db() as conn:
        conn.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (marker,))


def _has_column(table: str, column: str) -> bool:
    with db.get_db() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone():
            return False
        return column in {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}


def _convert_column(table: str, column: str, convert: Callable[[Any, Any], Any], batch: int = 500,
                    only_text: bool = True) -> int:
    """Rewrite `column` of every row (text cells only, unless only_text=False)
    with convert(conn, old), in rowid order and one transaction per batch.
    A row changed by Simposter since the batch read it is left alone (the
    UPDATE checks the old value), and a row whose value is already in the new
    form is skipped by convert() returning it unchanged (or None)."""
    if not _has_column(table, column):
        return 0
    where = f' AND typeof("{column}") = \'text\'' if only_text else ""
    last, changed = -1 << 62, 0
    while True:
        with db.get_db() as conn:
            rows = conn.execute(
                f'SELECT rowid, "{column}" FROM "{table}" WHERE rowid > ?{where} ORDER BY rowid LIMIT ?',
                (last, batch)).fetchall()
            if not rows:
                break
            updates = []
            for rowid, old in rows:
                new = convert(conn, old)
                if new is not None and new != old:
                    updates.append((new, rowid, old))
            if updates:
                conn.executemany(f'UPDATE "{table}" SET "{column}" = ? WHERE rowid = ? AND "{column}" = ?', updates)
                changed += len(updates)
        last = rows[-1][0]
        time.sleep(0)  # let other threads in between batches
    return changed


def _compress_cell(_conn, old: Any) -> Any:
    if not isinstance(old, str):
        return None
    return pack_text(old)


def _fingerprint_cell(_conn, old: Any) -> Any:
    if not isinstance(old, str) or not old:
        return None
    new = fp_to_db(old)
    return new if isinstance(new, bytes) else None


def _designs_cell(conn, old: Any) -> Any:
    if not isinstance(old, str) or '"_designs"' not in old:
        return None
    try:
        opts = json.loads(old)
    except ValueError:
        return None
    if not isinstance(opts, dict) or not isinstance(opts.get("_designs"), dict) or not opts["_designs"]:
        return None
    new = json.dumps(db.overlay_designs_out(conn, opts))
    # Reading the new form must give back exactly what the old one held.
    if db.overlay_designs_in(json.loads(new), conn) != opts:
        return None
    return new


def migrate_once() -> Dict[str, int]:
    """Move rows stored before v2.2.0-beta.33 to the smaller forms. Each step
    runs until done once per database; a step cut off by a restart carries on
    at the next start (rows already moved are skipped)."""
    out: Dict[str, int] = {}
    steps = [
        (_MARK_ETAGS, "mediux_etags", [("mediux_etags", "body", _compress_cell, 50)]),
        (_MARK_SETS, "mediux_sets", [("mediux_sets", "sets_json", _compress_cell, 50)]),
        (_MARK_FPS, "fingerprints", [(t, "fingerprint", _fingerprint_cell, 1000) for t in FINGERPRINT_TABLES]),
        (_MARK_DESIGNS, "overlay_designs", [("overlay_state", "options_json", _designs_cell, 200)]),
    ]
    for marker, name, parts in steps:
        if _done(marker):
            continue
        try:
            started = time.time()
            n = 0
            for table, column, convert, batch in parts:
                n += _convert_column(table, column, convert, batch)
            _mark(marker)
            out[name] = n
            if n:
                logger.info("[DB] Stored %d %s rows in the smaller form (%.1f s)", n, name, time.time() - started)
        except Exception as e:
            logger.warning("[DB] Couldn't move %s rows to the smaller form (tried again at the next start): %s",
                           name, e)
    return out


# --------------------------------------------------------------------------
# Daily time limits
# --------------------------------------------------------------------------

def _history_dir() -> Optional[Path]:
    try:
        from .config import HISTORY_THUMBNAIL_DIR
        return Path(HISTORY_THUMBNAIL_DIR)
    except Exception:
        return None


def prune_refresh_history(days: int = REFRESH_HISTORY_DAYS, keep_newest: int = HISTORY_KEEP_NEWEST) -> int:
    """Delete History lines of overlay refreshes (action 'overlay_refresh')
    older than `days`, keeping the newest `keep_newest` per title and server,
    and their thumbnails when no other line uses them. Other History is kept."""
    with db.get_db() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='poster_history'").fetchone():
            return 0
        rows = conn.execute(
            "SELECT id, thumbnail_path, card_previews FROM ("
            "  SELECT id, thumbnail_path, card_previews, created_at, ROW_NUMBER() OVER ("
            "    PARTITION BY COALESCE(server_id, 'plex-1'), rating_key ORDER BY created_at DESC, id DESC) AS n"
            "  FROM poster_history WHERE action = 'overlay_refresh')"
            " WHERE n > ? AND created_at < datetime('now', ?)",
            (int(keep_newest), f"-{int(days)} days")).fetchall()
    if not rows:
        return 0
    files = set()
    for _id, thumb, cards in rows:
        if thumb:
            files.add(Path(str(thumb)).name)
        files.update(db.card_preview_files(cards))
    ids = [r[0] for r in rows]
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        with db.get_db() as conn:
            conn.execute(f"DELETE FROM poster_history WHERE id IN ({','.join('?' * len(part))})", part)
    folder = _history_dir()
    if folder is not None and files:
        still = db.get_referenced_history_thumbnails()
        for name in files - still:
            try:
                (folder / name).unlink(missing_ok=True)
            except OSError:
                pass
    return len(ids)


def housekeeping() -> Dict[str, int]:
    """Once a day: the time limits above, old MediUX answers, layer looks no
    tracked poster uses any more, and free pages given back to the disk."""
    out: Dict[str, int] = {}
    try:
        out["history"] = prune_refresh_history()
    except Exception as e:
        logger.warning("[DB] Couldn't trim old overlay refresh History lines: %s", e)
    try:
        with db.get_db() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "overlay_refresh_log" in tables:
                out["refresh_log"] = conn.execute("DELETE FROM overlay_refresh_log WHERE created_at < datetime('now', ?)",
                                                  (f"-{REFRESH_LOG_DAYS} days",)).rowcount
            if "mediux_etags" in tables:
                # v2.2.0-beta.33: here once a day, instead of on about 2% of MediUX answers.
                out["mediux_answers"] = conn.execute("DELETE FROM mediux_etags WHERE fetched_at < ?",
                                                     (time.time() - ETAG_KEEP_SECONDS,)).rowcount
    except Exception as e:
        logger.warning("[DB] Couldn't trim the refresh log or old MediUX answers: %s", e)
    try:
        out["looks"] = db.prune_overlay_designs()
    except Exception as e:
        logger.warning("[DB] Couldn't drop unused overlay looks: %s", e)
    removed = {k: v for k, v in out.items() if v}
    if removed:
        logger.info("[DB] Daily tidy: removed %s", ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in removed.items()))
    try:
        with db.get_db() as conn:
            if int(conn.execute("PRAGMA auto_vacuum").fetchone()[0]) == 2:
                conn.execute("PRAGMA incremental_vacuum")
    except Exception as e:
        logger.debug("[DB] incremental_vacuum failed: %s", e)
    return out


# --------------------------------------------------------------------------
# Compacting the file once
# --------------------------------------------------------------------------

def _file_size() -> int:
    total = 0
    for suffix in ("", "-wal"):
        try:
            total += os.path.getsize(str(db.DB_PATH) + suffix)
        except OSError:
            pass
    return total


def vacuum_once(force: bool = False) -> Optional[Dict[str, Any]]:
    """Compact the database file once after the moves above (VACUUM), and switch
    it to incremental auto-vacuum so the daily tidy can give free pages back
    without another full VACUUM. Not marked done if it fails (e.g. the database
    was busy for too long), so it's tried again at the next start."""
    if not force and _done(_MARK_VACUUM):
        return None
    before = _file_size()
    started = time.time()
    logger.info("[DB] Compacting the database once (%.1f MB); this can take a minute", before / 1e6)
    try:
        # Its own connection with autocommit: VACUUM can't run inside a transaction.
        conn = sqlite3.connect(str(db.DB_PATH), timeout=60.0, isolation_level=None)
        try:
            conn.execute("PRAGMA busy_timeout=60000")
            conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
    except Exception as e:
        logger.warning("[DB] Couldn't compact the database (tried again at the next start): %s", e)
        return None
    _mark(_MARK_VACUUM)
    after = _file_size()
    logger.info("[DB] Database compacted: %.1f MB -> %.1f MB in %.1f s", before / 1e6, after / 1e6,
                time.time() - started)
    return {"before": before, "after": after, "seconds": round(time.time() - started, 1)}


# --------------------------------------------------------------------------
# Start-up
# --------------------------------------------------------------------------

def run_startup() -> None:
    try:
        migrate_once()
        if not _done(_MARK_VACUUM):
            # Trim first, so the one VACUUM also drops what the limits remove.
            housekeeping()
        if all(_done(m) for m in (_MARK_ETAGS, _MARK_SETS, _MARK_FPS, _MARK_DESIGNS)):
            vacuum_once()
    except Exception as e:
        logger.warning("[DB] Database tidy at start-up stopped: %s", e)


def start() -> None:
    """In the background at start-up: the one-time moves, then one VACUUM."""
    threading.Thread(target=run_startup, daemon=True, name="db-compact").start()
