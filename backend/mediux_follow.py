"""Following MediUX sets (Simposter v2).

One row per title per piece, shared by every copy in a library group: which
MediUX set and image the piece came from, and whether we still follow it.
status: following (send the creator's changes), dropped (changed by hand),
gone (the creator removed the piece; the last image stays).
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from . import database as db

logger = logging.getLogger("simposter")

PIECES: tuple = ("poster", "logo", "backdrop", "square_art", "thumb")

_COLUMNS = ("group_id", "media_type", "item_key", "piece", "season_index", "set_id", "creator",
            "image_id", "with_overlays", "status", "status_reason", "title", "updated_at")

_CREATE = """
    CREATE TABLE IF NOT EXISTS mediux_follows (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        piece TEXT NOT NULL,
        season_index INTEGER NOT NULL DEFAULT -1,
        set_id TEXT,
        creator TEXT,
        image_id TEXT,
        with_overlays INTEGER DEFAULT 0,
        status TEXT DEFAULT 'following',
        status_reason TEXT,
        title TEXT,
        updated_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key, piece, season_index)
    )"""


def init_table(cursor) -> None:
    """Create the table on an init_database() cursor."""
    cursor.execute(_CREATE)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_mediux_follows_set ON mediux_follows (set_id, status)")


def ensure_tables() -> None:
    with db.get_db() as conn:
        init_table(conn.cursor())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _rows(cur) -> List[Dict[str, Any]]:
    out = []
    for r in cur.fetchall():
        d = dict(zip(_COLUMNS, r))
        d["with_overlays"] = bool(d["with_overlays"])
        out.append(d)
    return out


def follow(group_id: str, media_type: str, item_key: str, piece: str, season_index: int,
           set_id: str, creator: str, image_id: str, with_overlays: bool, title: str) -> None:
    """Start (or restart) following one piece of a title."""
    if piece not in PIECES:
        raise ValueError("Unknown piece: %s" % piece)
    ensure_tables()
    with db.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO mediux_follows (%s) VALUES (?,?,?,?,?,?,?,?,?,'following',NULL,?,?)"
            % ", ".join(_COLUMNS),
            (group_id, media_type, item_key, piece, int(season_index), str(set_id), creator,
             image_id, 1 if with_overlays else 0, title, _now()))
        conn.commit()


def drop(group_id: str, media_type: str, item_key: str, piece: str,
         season_index: Optional[int] = None, reason: str = "Changed by hand") -> int:
    """Stop following a piece (season_index None = every season of it).
    Returns how many followed rows changed."""
    ensure_tables()
    sql = ("UPDATE mediux_follows SET status='dropped', status_reason=?, updated_at=? "
           "WHERE group_id=? AND media_type=? AND item_key=? AND piece=? AND status='following'")
    args: list = [reason, _now(), group_id, media_type, item_key, piece]
    if season_index is not None:
        sql += " AND season_index=?"
        args.append(int(season_index))
    with db.get_db() as conn:
        n = conn.execute(sql, args).rowcount
        conn.commit()
    if n:
        logger.info("[MEDIUX_FOLLOW] Stopped following %s %s of %s (%s)", n, piece, item_key, reason)
    return n


def list_for_item(group_id: str, media_type: str, item_key: str) -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return _rows(conn.execute(
            "SELECT %s FROM mediux_follows WHERE group_id=? AND media_type=? AND item_key=? "
            "ORDER BY piece, season_index" % ", ".join(_COLUMNS), (group_id, media_type, item_key)))


def followed_set_ids() -> Set[str]:
    ensure_tables()
    with db.get_db() as conn:
        return {r[0] for r in conn.execute(
            "SELECT DISTINCT set_id FROM mediux_follows WHERE status='following' AND set_id IS NOT NULL")}


def rows_for_set(set_id: str) -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return _rows(conn.execute(
            "SELECT %s FROM mediux_follows WHERE set_id=? ORDER BY group_id, item_key, piece, season_index"
            % ", ".join(_COLUMNS), (str(set_id),)))
