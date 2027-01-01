"""v2.2.0 release 2: "Should have overlays" -- a title whose plan wants overlays
on its poster but has none on record, with a reason, a Fix and a "This is fine".

Which plan counts: the title's own, except a plan set by an old MediUX import
or the setup wizard (poster_modes.set_by "import_legacy" / "wizard"); for those
the tag rule or library default the title would have counts, because nobody
chose "no overlays" for it. A plan set by hand in the editor or the list, an
import made since this release (its Overlays box starts on the library's
choice) and a Poster Import "as is" are choices, and never flagged.

Also a title's own MediUX "If missing" (poster_plan_if_missing), which
design_preset.mediux_fallback reads before the rule's and the library's."""
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import database as db
from .config import logger

OVERLAY_MODES = ("overlay_only", "mediux_overlay")
# Hand-set plans nobody chose with overlays in mind (the setup wizard sets
# "Server's poster + overlays", so its titles are checked against that).
NOT_CHOSEN = ("import_legacy",)

TEXTS = {
    "imported": "Imported from MediUX without overlays",
    "mediux_waiting": "MediUX has no poster yet, waiting",
    "no_overlays": "Sent without overlays: no design with overlays",
    "not_drawn": "Overlays not drawn yet",
    "not_sent": "Its poster with overlays hasn't been sent to this server yet",
    "not_kept": "Its overlays aren't kept up to date. Fix sends the poster again",
}

_FINE = ("CREATE TABLE IF NOT EXISTS overlay_fine (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
         "item_key TEXT NOT NULL, mode TEXT, reason TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, "
         "PRIMARY KEY (group_id, media_type, item_key))")
_IF_MISSING = ("CREATE TABLE IF NOT EXISTS poster_plan_if_missing (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
               "item_key TEXT NOT NULL, value TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, "
               "PRIMARY KEY (group_id, media_type, item_key))")


def status(mode: str, reason: str, set_by: Optional[str], rule_plan: Tuple[str, str],
           follow: Optional[Dict[str, Any]], src: str, poster_ov: Optional[str],
           mx_piece: Optional[str], sent: bool = True,
           design_overlays: bool = False) -> Optional[Dict[str, str]]:
    """{code, text} when the title should have overlays and has none on
    record, else None. `follow`: the poster's MediUX follow ({overlays}) when
    it follows a set outside a MediUX plan; `src`: library_list's poster
    source; `mx_piece`: mediux_first_pieces source of the poster; `sent`: this copy
    has a send on record (a title added again under a new id has none);
    `design_overlays`: the "If missing" design has overlays."""
    if src == "fallback" and mode == "mediux_overlay" and design_overlays and not poster_ov:
        code = "not_kept" if sent else "not_sent"
        return {"code": code, "text": TEXTS[code]}
    if poster_ov or src in ("by_hand", "design", "fallback"):
        return None
    not_chosen = reason == "manual" and set_by in NOT_CHOSEN
    check = rule_plan[0] if not_chosen else mode
    if follow is not None and not not_chosen:
        check = "overlay_only" if follow.get("overlays") else "leave_alone"
    if check not in OVERLAY_MODES:
        return None
    if not_chosen and follow is not None and not follow.get("overlays"):
        code = "imported"
    elif check == "mediux_overlay" and mode == "mediux_overlay":
        code = "no_overlays" if mx_piece == "mediux" or src in ("mediux", "mediux_set") else "mediux_waiting"
    else:
        code = "not_drawn"
    if not sent and code in ("no_overlays", "not_drawn") and src in ("mediux", "mediux_set"):
        code = "not_sent"
    return {"code": code, "text": TEXTS[code]}


_BACKFILL = "v2.2.0_set_by_2"
_backfilled = False


def _ensure(conn) -> None:
    conn.execute(_FINE)
    conn.execute(_IF_MISSING)


def backfill() -> None:
    """Once: hand-set plans from before set_by existed. "Keep the server's"
    (with or without overlays) on a title whose poster follows a MediUX set
    came from an import; nobody chose no overlays for it ("import_legacy").
    poster_modes keys a show by its TVDB id, follows by its TMDb id (both are
    tried). Never raises."""
    global _backfilled
    if _backfilled:
        return
    try:
        from . import mediux_follow
        from .mediux_first import _tmdb_for
        mediux_follow.ensure_tables()
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS applied_migrations (name TEXT PRIMARY KEY, "
                         "applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            if not conn.execute("SELECT 1 FROM applied_migrations WHERE name=?", (_BACKFILL,)).fetchone():
                follows = {(r[0], r[1], r[2]) for r in conn.execute(
                    "SELECT group_id, media_type, item_key FROM mediux_follows WHERE piece='poster' "
                    "AND season_index=-1 AND status='following'").fetchall()}
                rows = conn.execute("SELECT group_id, media_type, id_type, item_id FROM poster_modes "
                                    "WHERE set_by IS NULL AND manual_mode IN ('leave_alone','overlay_only')").fetchall()
                hits = []
                for gid, mt, id_type, item_id in rows:
                    keys = {f"{id_type}:{item_id}"}
                    if id_type != "tmdb":
                        try:
                            tmdb = _tmdb_for(mt, id_type, item_id)
                        except Exception:
                            tmdb = None
                        if tmdb:
                            keys.add(f"tmdb:{tmdb}")
                    if any((gid, mt, k) in follows for k in keys):
                        hits.append((gid, mt, id_type, item_id))
                # Written after every lookup, so no lookup waits on this write.
                for h in hits:
                    conn.execute("UPDATE poster_modes SET set_by='import_legacy' WHERE group_id=? AND media_type=? "
                                 "AND id_type=? AND item_id=?", h)
                n = len(hits)
                conn.execute("INSERT INTO applied_migrations (name) VALUES (?)", (_BACKFILL,))
                conn.commit()
                if n:
                    logger.info("[OVERLAY_CHECK] %d plan(s) set by an older MediUX import noted", n)
        _backfilled = True
    except Exception as e:
        logger.debug("[OVERLAY_CHECK] set_by backfill failed: %s", e)


def plan_key(mode: str, reason: str, set_by: Optional[str], rule_plan: Tuple[str, str]) -> Tuple[str, str]:
    """What a dismissal is tied to: the plan, and for a plan nobody chose, the
    rule plan that is checked (so a new rule or library default flags it again)."""
    if reason == "manual" and set_by in NOT_CHOSEN:
        return (mode or "", f"{reason}|{rule_plan[0]}|{rule_plan[1]}")
    return (mode or "", reason or "")


def forget(group_id: str, media_type: str, item_keys: Iterable[str]) -> None:
    """A title's plan changed: its "This is fine" no longer holds. Never raises."""
    try:
        with db.get_db() as conn:
            _ensure(conn)
            for k in item_keys:
                conn.execute("DELETE FROM overlay_fine WHERE group_id=? AND media_type=? AND item_key=?",
                             (group_id, media_type, k))
            conn.commit()
    except Exception as e:
        logger.debug("[OVERLAY_CHECK] Couldn't clear dismissals: %s", e)


def dismiss(group_id: str, media_type: str, item_keys: Iterable[str],
            plans: Dict[str, Tuple[str, str]]) -> int:
    """"This is fine": stop flagging these titles while their plan stays (mode, reason)."""
    n = 0
    with db.get_db() as conn:
        _ensure(conn)
        for k in item_keys:
            if not k or k not in plans:
                continue
            mode, reason = plans[k]
            conn.execute("INSERT OR REPLACE INTO overlay_fine (group_id, media_type, item_key, mode, reason) "
                         "VALUES (?,?,?,?,?)", (group_id, media_type, k, mode, reason))
            n += 1
        conn.commit()
    return n


def dismissed(group_id: str, media_type: str) -> Dict[str, Tuple[str, str]]:
    try:
        with db.get_db() as conn:
            _ensure(conn)
            return {r[0]: (r[1] or "", r[2] or "") for r in conn.execute(
                "SELECT item_key, mode, reason FROM overlay_fine WHERE group_id=? AND media_type=?",
                (group_id, media_type)).fetchall()}
    except Exception as e:
        logger.debug("[OVERLAY_CHECK] Dismissals unavailable: %s", e)
        return {}


def is_dismissed(fine: Dict[str, Tuple[str, str]], item_key: Optional[str], mode: str, reason: str) -> bool:
    """A dismissal holds only while the plan is the one it was given for."""
    return bool(item_key) and fine.get(item_key or "") == (mode or "", reason or "")


def set_if_missing(group_id: str, media_type: str, item_keys: Iterable[str], value: Optional[str]) -> int:
    """A title's own MediUX "If missing": "server" (keep the server's poster),
    "preset:<template>:<preset>", or None (back to the rule's or library's)."""
    if value is not None and value != "server" and not str(value).startswith("preset:"):
        raise ValueError(f"Invalid If missing value: {value!r}")
    n = 0
    with db.get_db() as conn:
        _ensure(conn)
        for k in item_keys:
            if not k:
                continue
            if value is None:
                conn.execute("DELETE FROM poster_plan_if_missing WHERE group_id=? AND media_type=? AND item_key=?",
                             (group_id, media_type, k))
            else:
                conn.execute("INSERT OR REPLACE INTO poster_plan_if_missing (group_id, media_type, item_key, value) "
                             "VALUES (?,?,?,?)", (group_id, media_type, k, value))
            n += 1
        conn.commit()
    return n


def if_missing(group_id: Optional[str], media_type: str, item_key: Optional[str]) -> Optional[str]:
    if not group_id or not item_key:
        return None
    try:
        with db.get_db() as conn:
            _ensure(conn)
            r = conn.execute("SELECT value FROM poster_plan_if_missing WHERE group_id=? AND media_type=? "
                             "AND item_key=?", (group_id, media_type, item_key)).fetchone()
        return r[0] if r else None
    except Exception as e:
        logger.debug("[OVERLAY_CHECK] If missing lookup failed: %s", e)
        return None
