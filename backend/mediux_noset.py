"""Titles Batch Edit filled while no MediUX set fit them (pr-116 edits).

Batch Edit's Import from MediUX with "Fill when there's no set yet" ticked:
a title with no set from the chosen source gets the Fill gaps choice for each
ticked piece now (mediux_gaps.fill with an empty set), and is kept here. The
follow check looks again for each title (the same source: your creator
order, one creator, or the most popular set); the first set found is
imported and followed in place of the fillers, and the title leaves this
list. A title also leaves it when a set is imported for it another way, or
when its poster is changed by hand. MediUX first titles are left to MediUX
first. Never raises.
"""
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import database as db

logger = logging.getLogger(__name__)

_TABLE = """
    CREATE TABLE IF NOT EXISTS mediux_follow_noset (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        server_id TEXT NOT NULL,
        library_id TEXT NOT NULL,
        tmdb_id INTEGER NOT NULL,
        tvdb_id INTEGER,
        title TEXT,
        pieces TEXT NOT NULL,
        source TEXT NOT NULL,
        creator TEXT,
        fallback_popular INTEGER DEFAULT 1,
        with_overlays INTEGER DEFAULT 0,
        overlay_template_id TEXT,
        overlay_preset_id TEXT,
        card_overlays TEXT,
        card_overlays_set INTEGER DEFAULT 0,
        created_at TEXT,
        checked_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key)
    )"""

# Which titles are looked at (MediUX asks apps to sync from its feeds, not
# to check every title): a title is read from MediUX only when the
# changed-sets feed since its last look has a set for it (by its MediUX id;
# by name when MediUX didn't know the title), when its MediUX id isn't known
# yet, when the feed can't tell (a day missing or truncated, or the last look
# was over 13 days ago), or when its cached sets already have a set it would
# take (the creator ranking changed). The weekly full check also tries again
# the titles MediUX didn't know. At most _DAILY_LIMIT titles a daily run
# (oldest look first; the rest stay due), every due title on the weekly
# run, one title a second.
_DAILY_LIMIT = 100
_GAP = 1.0

RESULT_LINE = "No set yet: filled with presets, waiting for a creator"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure(conn) -> None:
    conn.execute(_TABLE)


def any_waiting() -> bool:
    try:
        with db.get_db() as conn:
            _ensure(conn)
            return conn.execute("SELECT 1 FROM mediux_follow_noset LIMIT 1").fetchone() is not None
    except Exception:
        return False


def is_waiting(group_id: str, media_type: str, item_key: str) -> bool:
    with db.get_db() as conn:
        _ensure(conn)
        return conn.execute("SELECT 1 FROM mediux_follow_noset WHERE group_id=? AND media_type=? AND item_key=?",
                            (group_id, media_type, item_key)).fetchone() is not None


def rows() -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        return [dict(r) for r in conn.execute(
            "SELECT * FROM mediux_follow_noset ORDER BY COALESCE(checked_at, '') ASC, created_at ASC").fetchall()]


def add(group_id: str, media_type: str, item_key: str, server_id: str, library_id: str, tmdb_id: int, tvdb_id,
        title: str, pieces: List[str], source: str, creator: str, fallback_popular: bool, with_overlays: bool,
        overlay_preset: Optional[Dict[str, str]], card_overlays: Any) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute(
            "INSERT OR REPLACE INTO mediux_follow_noset (group_id, media_type, item_key, server_id, library_id, "
            "tmdb_id, tvdb_id, title, pieces, source, creator, fallback_popular, with_overlays, "
            "overlay_template_id, overlay_preset_id, card_overlays, card_overlays_set, created_at, checked_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (group_id, media_type, item_key, server_id, str(library_id), int(tmdb_id),
             int(tvdb_id) if tvdb_id else None, title, json.dumps(list(pieces)), source, creator or "",
             1 if fallback_popular else 0, 1 if with_overlays else 0, (overlay_preset or {}).get("template_id"),
             (overlay_preset or {}).get("preset_id"), card_overlays if card_overlays is not None else None,
             0 if card_overlays is None else 1, _now(), _now()))
        conn.commit()


def remove(group_id: str, media_type: str, item_key: str) -> int:
    try:
        with db.get_db() as conn:
            _ensure(conn)
            n = conn.execute("DELETE FROM mediux_follow_noset WHERE group_id=? AND media_type=? AND item_key=?",
                             (group_id, media_type, item_key)).rowcount
            conn.commit()
            return n
    except Exception as e:
        logger.debug("[MEDIUX_NOSET] remove failed: %s", e)
        return 0


def _touch(r: Dict[str, Any], when: Optional[str] = None) -> None:
    with db.get_db() as conn:
        conn.execute("UPDATE mediux_follow_noset SET checked_at=? WHERE group_id=? AND media_type=? AND item_key=?",
                     (when or _now(), r["group_id"], r["media_type"], r["item_key"]))
        conn.commit()


def _pick(r: Dict[str, Any], sets: List[Dict[str, Any]], rk: Optional[List[str]]) -> Optional[Dict[str, Any]]:
    from . import mediux_follow as mf
    pieces = json.loads(r["pieces"] or "[]")
    if r["source"] == "ranking":
        return mf.pick_ranked(sets or [], rk or [], pieces, bool(r["fallback_popular"]))
    return mf.pick_set(sets or [], "" if r["source"] == "popular" else (r["creator"] or ""), pieces)


def _due(r: Dict[str, Any], full: bool, rk: Optional[List[str]]) -> Optional[bool]:
    """Should this waiting title be read from MediUX now? None when the feed
    can't be read (MediUX down)."""
    from . import mediux_client
    mt, tmdb_id = r["media_type"], int(r["tmdb_id"])
    ch = mediux_client.changes_after(r.get("checked_at"))
    if ch is None:
        return None
    if mediux_client.title_changed(mt, tmdb_id, ch, r.get("title")):
        return True
    known = mediux_client.known_id(mt, tmdb_id)
    if full and known and known["mediux_id"] is None:
        return True  # MediUX didn't know the title: ask again once a week
    cached = (mediux_client._read_cache(mt, tmdb_id, any_age=True)
              or mediux_client._read_cache("movie" if mt == "movie" else "show", tmdb_id, any_age=True))
    return bool(cached) and _pick(r, cached, rk) is not None


def fill(server_id: str, library_id: str, media_type: str, tmdb_id: int, tvdb_id, title: str,
         pieces: List[str], choices: Dict[str, str], source: str, creator: str, fallback_popular: bool,
         with_overlays: bool, overlay_preset: Optional[Dict[str, str]], card_overlays: Any,
         replace_unranked: bool = False, reset: bool = False) -> Dict[str, Any]:
    """Fill every ticked piece of a title no set fits, and watch it for a set.
    `replace_unranked`: pieces following a creator not in the ranking are
    filled too; `reset`: pieces following any set, and cards Simposter sent
    before, are (Batch Edit's start over). Returns {filled, kept, replaced,
    reset, errors, waiting}."""
    from . import custom_posters, mediux_follow as mf, mediux_gaps
    out = mediux_gaps.fill(server_id, library_id, media_type, int(tmdb_id), tvdb_id, {}, list(pieces), choices,
                           seasons=True, wait=True, replace_unranked=replace_unranked, reset=reset)
    try:
        gid, copies = mf._copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        if copies and ikey:
            add(gid, media_type, ikey, server_id, library_id, int(tmdb_id), tvdb_id,
                copies[0].get("title") or title, pieces, source, creator, fallback_popular, with_overlays,
                overlay_preset, card_overlays)
            out["waiting"] = list(pieces)
            mf.schedule_check()
        else:
            out["errors"].append("Title not found in this library group")
            out["waiting"] = []
    except Exception as e:
        out["errors"].append(f"watch: {e}")
        out["waiting"] = []
    return out


def row(group_id: str, media_type: str, item_key: str) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        r = conn.execute("SELECT * FROM mediux_follow_noset WHERE group_id=? AND media_type=? AND item_key=?",
                         (group_id, media_type, item_key)).fetchone()
        return dict(r) if r else None


def look(r: Optional[Dict[str, Any]], rk: Optional[List[str]] = None) -> Dict[str, Any]:
    """Look for a set for one waiting title now, and import the first one
    found. Seasons and episodes the set lacks that weren't filled before get
    the title's kept fill choice (mediux_gaps). Returns {checked, found,
    outage, line, errors}. Never raises."""
    from . import mediux_client, mediux_follow as mf, mediux_gaps, mediux_ranking
    res: Dict[str, Any] = {"checked": False, "found": False, "outage": False, "line": None, "errors": []}
    if not r:
        return res
    title = r.get("title") or r["item_key"]
    try:
        mt, tmdb_id = r["media_type"], int(r["tmdb_id"])
        sets = mediux_client.fetch_sets_now(mt, tmdb_id)
        if sets is None:
            res["outage"] = True
            return res
        res["checked"] = True
        _touch(r)
        pieces = json.loads(r["pieces"] or "[]")
        s = _pick(r, sets, (mediux_ranking.ranking() if rk is None else rk) if r["source"] == "ranking" else None)
        if not s:
            return res
        ov = ({"template_id": r["overlay_template_id"], "preset_id": r["overlay_preset_id"]}
              if r.get("overlay_template_id") and r.get("overlay_preset_id") else None)
        extra: Dict[str, Any] = {}
        if ov:
            extra["overlay_preset"] = ov
        if r.get("card_overlays_set"):
            extra["card_overlays"] = r.get("card_overlays") or ""
        # The fillers stay marked as gaps, so pieces this set lacks still
        # come from the creator when added; nothing filled before is drawn
        # again. Seasons and episodes that came since get the kept choice.
        kept = mediux_gaps.choices_for(r["group_id"], mt, r["item_key"])
        gaps = {p: kept.get(p) or "server" for p in ("poster", "backdrop", "title_card") if p in pieces}
        out = mf.import_set(r["server_id"], r["library_id"], mt, tmdb_id, r.get("tvdb_id"), str(s.get("set_id")),
                            pieces, bool(r["with_overlays"]), wait_missing=True, fill_gaps=gaps, fill_new_only=True,
                            **extra)
        if out.get("sent") or out.get("waiting"):
            remove(r["group_id"], mt, r["item_key"])
            res["found"] = True
            from . import mediux_upgrade
            mediux_upgrade.mark_picked(r["server_id"], r["library_id"], mt, tmdb_id, r.get("tvdb_id"), by_hand=False)
            from .notify_lines import Line, library_name
            lib = library_name(group_id=r["group_id"], library_id=r["library_id"], server_id=r["server_id"])
            who = mediux_ranking.creator_label(s.get("creator")) or "a creator"
            names = ", ".join(("title cards" if p == mf.TITLE_CARD else p.replace("_", " "))
                              for p in out.get("sent") or [])
            res["line"] = Line(f"{title}: {who} has a set now"
                               + (f", {names} sent in place of the fillers" if names else ""), lib)
        res["errors"].extend(f"{title}: {e}" for e in (out.get("errors") or [])[:3])
    except Exception as e:
        res["errors"].append(f"{title}: {e}")
    return res


def check(full: bool = False) -> Dict[str, Any]:
    """Look for a set for each waiting title the changed-sets feed points to
    (see _DAILY_LIMIT); import the first one found. Titles the feed shows
    unchanged are marked as looked at without asking MediUX. Returns
    {checked, updated, errors, skipped_outage, feed_skipped}. Never raises."""
    import time
    from . import mediux_first, mediux_ranking
    result: Dict[str, Any] = {"checked": 0, "updated": [], "errors": [], "skipped_outage": False,
                              "feed_skipped": 0}
    try:
        todo = rows()
    except Exception as e:
        result["errors"].append(str(e))
        return result
    rk = None
    due: List[Dict[str, Any]] = []
    for r in todo:
        try:
            if mediux_first.is_on(r["group_id"], r["media_type"], int(r["tmdb_id"])):
                continue  # MediUX first looks for sets itself
            if rk is None and r["source"] == "ranking":
                rk = mediux_ranking.ranking()
            started = _now()
            d = _due(r, full, rk)
            if d is None:
                result["skipped_outage"] = True
                break
            if d:
                due.append(r)
            else:
                _touch(r, started)  # the feed says nothing new for it up to now
                result["feed_skipped"] += 1
        except Exception as e:
            result["errors"].append(f"{r.get('title') or r.get('item_key')}: {e}")
    if result["skipped_outage"]:
        logger.info("[MEDIUX_NOSET] MediUX's changed-sets feed is unavailable; trying again next run")
        return result
    limit = len(due) if full else _DAILY_LIMIT
    asked = 0
    for r in due[:limit]:
        try:
            if asked:
                time.sleep(_GAP)
            asked += 1
            res = look(r, rk)
            if res["outage"]:
                result["skipped_outage"] = True
                break
            result["checked"] += int(res["checked"])
            if res["line"]:
                result["updated"].append(res["line"])
            result["errors"].extend(res["errors"])
        except Exception as e:
            result["errors"].append(f"{r.get('title') or r.get('item_key')}: {e}")
    if result["checked"] or result["updated"] or len(due) > limit:
        logger.info("[MEDIUX_NOSET] Looked for sets for %d title(s) the feed pointed to (%d found, %d left for "
                    "the next check); %d unchanged", result["checked"], len(result["updated"]),
                    max(0, len(due) - limit), result["feed_skipped"])
    return result
