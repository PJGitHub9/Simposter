"""MediUX boxsets (Simposter v2 Phase 3).

A MediUX boxset is a creator's bundle of sets spanning many titles (e.g. a
"Marvel Cinematic Universe" boxset: collection sets, movie sets and show sets).
MediUX's public API has no boxset search, so boxsets are found from a link:
a boxset link (mediux.io/boxsets/<id>), or a collection link
(mediux.io/collections/<tmdb id>), whose sets say which boxset they belong to.

Applying a boxset to a library imports each member title's set through
mediux_follow.import_set (the same path as the title window), so those titles
follow their set and update like any other followed title. This module only
adds: reading boxsets, remembering which boxsets a library group applied, and
the per-title status list.

Response shape read from the live API (2026-12-08, boxset 1199):
  /boxsets/{id} -> {kind, id, title, description, creator{username}, sets[]}
  each set: {kind: collectionSet|movieSet|showSet, id, title, ...,
             collection{id(tmdb), title, poster, backdrop, logo, squareArt, movies[]}
             | movie{id(tmdb), title, year, poster, backdrop, logo, squareArt, thumb}
             | show{id(tmdb), title, year, poster, ..., seasons[]}}
  /collections/{tmdb id}/sets -> [{id, title, creator}], and
  /collection-set/{id} -> {..., group: {kind: "boxset", id}}.
"""
import re
import threading
import time
from typing import Any, Dict, List, Optional

import logging

logger = logging.getLogger("simposter")


def _conn():
    # Imported here: database.init_database() imports this module (circular otherwise).
    from . import database
    return database.get_db()

_CREATE = (
    "CREATE TABLE IF NOT EXISTS mediux_boxsets ("
    " group_id TEXT NOT NULL, media_type TEXT NOT NULL, boxset_id TEXT NOT NULL,"
    " title TEXT, creator TEXT, pieces TEXT, with_overlays INTEGER DEFAULT 0,"
    " applied_at TEXT, PRIMARY KEY (group_id, media_type, boxset_id))"
)
_CREATE_SETS = (
    "CREATE TABLE IF NOT EXISTS mediux_boxset_sets ("
    " boxset_id TEXT NOT NULL, set_id TEXT NOT NULL, PRIMARY KEY (boxset_id, set_id))"
)

_CACHE_SECONDS = 3600
_cache: Dict[str, Any] = {}
_cache_lock = threading.Lock()
_MAX_COLLECTION_SETS = 15

PIECE_FIELDS = (("poster", "poster"), ("backdrop", "backdrop"), ("logo", "logo"),
                ("square_art", "squareArt"), ("thumb", "thumb"))


_CREATE_SET_GROUPS = (
    "CREATE TABLE IF NOT EXISTS mediux_set_groups ("
    " kind TEXT NOT NULL, set_id TEXT NOT NULL, boxset_id TEXT NOT NULL DEFAULT '',"
    " checked_at REAL NOT NULL, PRIMARY KEY (kind, set_id))"
)
_CREATE_TITLE_BOXSETS = (
    "CREATE TABLE IF NOT EXISTS mediux_title_boxsets ("
    " media_type TEXT NOT NULL, tmdb_id INTEGER NOT NULL, boxset_ids TEXT NOT NULL DEFAULT '',"
    " scanned_at REAL NOT NULL, PRIMARY KEY (media_type, tmdb_id))"
)
_CREATE_INFO = (
    "CREATE TABLE IF NOT EXISTS mediux_boxset_info ("
    " boxset_id TEXT PRIMARY KEY, title TEXT, creator TEXT, poster TEXT,"
    " movie_count INTEGER DEFAULT 0, tv_count INTEGER DEFAULT 0, fetched_at REAL NOT NULL)"
)


def init_table(cursor) -> None:
    cursor.execute(_CREATE)
    cursor.execute(_CREATE_SETS)
    cursor.execute(_CREATE_SET_GROUPS)
    cursor.execute(_CREATE_TITLE_BOXSETS)
    cursor.execute(_CREATE_INFO)


def ensure_tables() -> None:
    with _conn() as conn:
        init_table(conn.cursor())
        conn.commit()


# --- Links -----------------------------------------------------------------

_LINK_RE = re.compile(r"(boxsets?|collections?)/(\d+)", re.I)


def parse_link(text: str) -> Optional[Dict[str, Any]]:
    """{"kind": "boxset"|"collection", "id": int} from a MediUX link, or a bare
    number (taken as a boxset id). None when it isn't one."""
    t = (text or "").strip()
    if re.fullmatch(r"\d+", t):
        return {"kind": "boxset", "id": int(t)}
    m = _LINK_RE.search(t)
    if not m:
        return None
    kind = "boxset" if m.group(1).lower().startswith("box") else "collection"
    return {"kind": kind, "id": int(m.group(2))}


# --- Reading boxsets ---------------------------------------------------------

def _img(raw: Any) -> Optional[Dict[str, str]]:
    from . import mediux_client
    if not isinstance(raw, dict) or not raw.get("id"):
        return None
    iid = str(raw["id"])
    return {"image_id": iid, "url": mediux_client.image_url(iid, raw.get("extension") or ""),
            "thumb": mediux_client.thumb_url(iid)}


def _pieces(obj: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
    out = {}
    for piece, field in PIECE_FIELDS:
        e = _img((obj or {}).get(field))
        if e:
            out[piece] = e
    return out


def _item(media_type: str, obj: Dict[str, Any], set_id: str, set_kind: str) -> Optional[Dict[str, Any]]:
    try:
        tmdb = int(obj.get("id"))
    except (TypeError, ValueError):
        return None
    seasons = 0
    if media_type == "tv":
        seasons = sum(1 for s in obj.get("seasons") or [] if isinstance(s, dict) and s.get("poster"))
    return {"media_type": media_type, "tmdb_id": tmdb, "title": obj.get("title") or "",
            "year": obj.get("year"), "set_id": set_id, "set_kind": set_kind,
            "pieces": _pieces(obj), "seasons": seasons}


def normalize(data: Dict[str, Any]) -> Dict[str, Any]:
    """The boxset as Simposter uses it: one item per title (the first set that
    has the title wins) and the collections it covers."""
    items: List[Dict[str, Any]] = []
    seen = set()
    collections: List[Dict[str, Any]] = []
    set_ids: List[str] = []

    def add(it):
        if it and (it["media_type"], it["tmdb_id"]) not in seen:
            seen.add((it["media_type"], it["tmdb_id"]))
            items.append(it)

    for s in data.get("sets") or []:
        if not isinstance(s, dict):
            continue
        kind, sid = s.get("kind"), str(s.get("id") or "")
        if not sid:
            continue
        set_ids.append(sid)
        if kind == "collectionSet":
            c = s.get("collection") or {}
            collections.append({"tmdb_id": c.get("id"), "title": c.get("title") or "",
                                "set_id": sid, "pieces": _pieces(c),
                                "movies": len(c.get("movies") or [])})
            for m in c.get("movies") or []:
                add(_item("movie", m, sid, kind))
        elif kind == "movieSet":
            add(_item("movie", s.get("movie") or {}, sid, kind))
        elif kind == "showSet":
            add(_item("tv", s.get("show") or {}, sid, kind))
    items.sort(key=lambda i: (i["media_type"], str(i.get("year") or ""), i["title"]))
    creator = (data.get("creator") or {}).get("username") or ""
    poster = _img(data.get("poster"))
    if not poster:  # no boxset poster: the first collection's or title's poster
        for x in collections + items:
            if x["pieces"].get("poster"):
                poster = x["pieces"]["poster"]
                break
    return {"id": str(data.get("id") or ""), "title": data.get("title") or "",
            "description": data.get("description") or "", "creator": creator,
            "poster": poster, "items": items, "collections": collections, "set_ids": set_ids,
            "counts": {"movie": sum(1 for i in items if i["media_type"] == "movie"),
                       "tv": sum(1 for i in items if i["media_type"] == "tv")}}


def _cached(key: str, fetch, force: bool = False):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and not force and now - hit[0] < _CACHE_SECONDS:
            return hit[1]
    value = fetch()
    with _cache_lock:
        _cache[key] = (now, value)
    return value


def get_boxset(boxset_id: int, force: bool = False) -> Optional[Dict[str, Any]]:
    """The boxset, or None if MediUX has no such boxset. Raises on an outage
    (mediux_client._Failed), so a failure is never shown as "not found"."""
    from . import mediux_client

    def fetch():
        data = mediux_client._json("/boxsets/%d" % int(boxset_id))
        return normalize(data) if isinstance(data, dict) else None
    return _cached("boxset:%d" % int(boxset_id), fetch, force)


def collection_sets(collection_tmdb_id: int) -> Optional[Dict[str, Any]]:
    """A collection's sets and the boxset each belongs to (if any), for
    finding boxsets from a collection link. None if no such collection."""
    from . import mediux_client

    def fetch():
        info = mediux_client._json("/collections/%d" % int(collection_tmdb_id))
        if not isinstance(info, dict):
            return None
        sets = mediux_client._json("/collections/%d/sets" % int(collection_tmdb_id)) or []
        out = []
        for s in sets[:_MAX_COLLECTION_SETS]:
            sid = s.get("id")
            if sid is None:
                continue
            detail = mediux_client._json("/collection-set/%d" % int(sid)) or {}
            group = detail.get("group") or {}
            boxset = None
            if group.get("kind") == "boxset" and group.get("id") is not None:
                boxset = {"id": str(group["id"])}
            out.append({"set_id": str(sid), "title": s.get("title") or "",
                        "creator": (s.get("creator") or {}).get("username") or "",
                        "popularity": s.get("downloadCount") or 0, "boxset": boxset})
        # Name each boxset once.
        names: Dict[str, str] = {}
        for x in out:
            b = x["boxset"]
            if b and b["id"] not in names:
                try:
                    full = get_boxset(int(b["id"]))
                    names[b["id"]] = (full or {}).get("title") or ""
                except Exception as e:  # a name is nice to have, not needed
                    logger.debug("[MEDIUX_BOXSET] Boxset %s name: %s", b["id"], e)
                    names[b["id"]] = ""
            if b:
                b["title"] = names.get(b["id"], "")
        out.sort(key=lambda x: (x["boxset"] is None, -float(x["popularity"] or 0)))
        return {"collection": {"tmdb_id": int(collection_tmdb_id), "title": info.get("title") or ""},
                "sets": out}
    return _cached("collection:%d" % int(collection_tmdb_id), fetch)


# --- Status in a library -----------------------------------------------------

def item_status(server_id: str, library_id: str, item: Dict[str, Any]) -> Dict[str, Any]:
    """Whether a boxset title is in this library group, and its follow state
    for the boxset's set: following, following another set, changed by hand,
    or not applied."""
    from . import custom_posters
    from . import mediux_follow as mf
    mt, tmdb = item["media_type"], item["tmdb_id"]
    gid, copies = mf._copies(server_id, library_id, mt, tmdb, None)
    if not copies:
        return {"in_library": False, "status": "missing", "text": "Not in your library"}
    rows = mf.list_for_item(gid, mt, custom_posters._item_key(mt, tmdb, None))
    mine = [r for r in rows if str(r.get("set_id")) == str(item["set_id"])]
    following = [r for r in mine if r.get("status") == "following"]
    out = {"in_library": True, "rating_key": copies[0]["rating_key"], "server_id": copies[0]["server_id"],
           "following_pieces": sorted({r["piece"] for r in following})}
    if following:
        return {**out, "status": "following", "text": "Following"}
    if any(r.get("status") == "following" for r in rows):
        other = next(r for r in rows if r.get("status") == "following")
        return {**out, "status": "other", "text": f"Following {other.get('creator') or 'another'} set"}
    if any(r.get("status") == "gone" for r in mine):
        return {**out, "status": "gone", "text": "Removed by the creator"}
    if mine:
        return {**out, "status": "dropped", "text": "Changed by hand"}
    return {**out, "status": "not_applied", "text": "Not applied"}


def status_for(server_id: str, library_id: str, media_type: str, boxset: Dict[str, Any]) -> Dict[str, Any]:
    """The boxset's titles of this library's kind, each with its status, and a summary."""
    items = []
    for it in boxset.get("items") or []:
        if it["media_type"] != media_type:
            continue
        items.append({**it, **item_status(server_id, library_id, it)})
    summary = {"in_library": sum(1 for i in items if i["in_library"]),
               "following": sum(1 for i in items if i["status"] == "following"),
               "missing": sum(1 for i in items if not i["in_library"]),
               "total": len(items)}
    other = "tv" if media_type == "movie" else "movie"
    return {"items": items, "summary": summary,
            "other_kind_count": boxset.get("counts", {}).get(other, 0)}


# --- Remembering applied boxsets ---------------------------------------------

def remember(group_id: str, media_type: str, boxset: Dict[str, Any], pieces: List[str],
             with_overlays: bool) -> None:
    from datetime import datetime, timezone
    ensure_tables()
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO mediux_boxsets (group_id, media_type, boxset_id, title, creator, pieces,"
            " with_overlays, applied_at) VALUES (?,?,?,?,?,?,?,?)",
            (group_id, media_type, str(boxset["id"]), boxset.get("title") or "", boxset.get("creator") or "",
             ",".join(pieces), 1 if with_overlays else 0, datetime.now(timezone.utc).isoformat()))
        for sid in boxset.get("set_ids") or []:
            conn.execute("INSERT OR IGNORE INTO mediux_boxset_sets (boxset_id, set_id) VALUES (?,?)",
                         (str(boxset["id"]), str(sid)))
        conn.commit()


def forget(group_id: str, media_type: str, boxset_id: str) -> None:
    ensure_tables()
    with _conn() as conn:
        conn.execute("DELETE FROM mediux_boxsets WHERE group_id=? AND media_type=? AND boxset_id=?",
                     (group_id, media_type, str(boxset_id)))
        conn.commit()


def applied(group_id: str, media_type: str) -> List[Dict[str, Any]]:
    ensure_tables()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT boxset_id, title, creator, pieces, with_overlays, applied_at FROM mediux_boxsets"
            " WHERE group_id=? AND media_type=? ORDER BY applied_at DESC", (group_id, media_type)).fetchall()
    return [{"id": r["boxset_id"], "title": r["title"], "creator": r["creator"],
             "pieces": [p for p in (r["pieces"] or "").split(",") if p],
             "with_overlays": bool(r["with_overlays"]), "applied_at": r["applied_at"]} for r in rows]


def boxsets_for_sets(group_id: str, media_type: str, set_ids: List[str]) -> List[Dict[str, str]]:
    """Applied boxsets in this group that contain any of these sets (for the
    title window's "Part of boxset" note)."""
    ids = [str(s) for s in set_ids if s]
    if not ids:
        return []
    ensure_tables()
    q = ",".join("?" * len(ids))
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT b.boxset_id, b.title FROM mediux_boxsets b JOIN mediux_boxset_sets s"
            f" ON s.boxset_id = b.boxset_id WHERE b.group_id=? AND b.media_type=? AND s.set_id IN ({q})",
            [group_id, media_type] + ids).fetchall()
    return [{"id": r["boxset_id"], "title": r["title"]} for r in rows]


def stop_following(server_id: str, library_id: str, media_type: str, boxset: Dict[str, Any]) -> int:
    """Stop following every piece that follows this boxset's sets in this
    group, and forget the boxset. The art stays as it is."""
    from . import custom_posters
    from . import mediux_follow as mf
    n = 0
    gid = None
    for it in boxset.get("items") or []:
        if it["media_type"] != media_type:
            continue
        g, copies = mf._copies(server_id, library_id, media_type, it["tmdb_id"], None)
        gid = gid or g
        if not copies:
            continue
        key = custom_posters._item_key(media_type, it["tmdb_id"], None)
        for r in mf.list_for_item(g, media_type, key):
            if str(r.get("set_id")) == str(it["set_id"]) and r.get("status") == "following":
                n += mf.drop(g, media_type, key, r["piece"], r.get("season_index"), reason="Stopped by you")
    if gid is None:
        gid, _ = custom_posters.group_members(server_id, str(library_id), media_type)
    forget(gid, media_type, boxset["id"])
    return n


# --- Library scan: boxsets your titles are in ----------------------------------
# MediUX can't list boxsets, but every set's detail names its boxset (`group`).
# The scan reads, per title: the MediUX lookup, its set list and each set's
# detail (movies also their collection's sets). Set answers are kept in the
# database (a set in a boxset for 30 days, one in none for 7), each title's
# result for 7 days, so a later scan only reads new or stale titles.

_TITLE_TTL = 7 * 86400
_SET_TTL_HIT = 30 * 86400
_SET_TTL_NONE = 7 * 86400
_INFO_TTL = 7 * 86400
_SCAN_FAIL_LIMIT = 3  # titles failing in a row before the scan stops
_SET_DETAIL = {"movie": "/movie-set/%s", "tv": "/show-set/%s", "collection": "/collection-set/%s"}

_scan_lock = threading.Lock()
_scan: Dict[str, Any] = {"running": False, "done": 0, "total": 0, "skipped": 0, "found": 0,
                         "media_type": "", "library_id": "", "server_id": "", "error": "",
                         "finished_at": None}


def _set_group(kind: str, set_id: str, now: float) -> str:
    """The boxset id a set belongs to ('' for none), from the database when fresh."""
    from . import mediux_client
    with _conn() as conn:
        row = conn.execute("SELECT boxset_id, checked_at FROM mediux_set_groups WHERE kind=? AND set_id=?",
                           (kind, str(set_id))).fetchone()
    if row:
        ttl = _SET_TTL_HIT if row["boxset_id"] else _SET_TTL_NONE
        if now - float(row["checked_at"]) < ttl:
            return row["boxset_id"]
    detail = mediux_client._json(_SET_DETAIL[kind] % int(set_id)) or {}
    group = detail.get("group") or {}
    bid = str(group["id"]) if group.get("kind") == "boxset" and group.get("id") is not None else ""
    with _conn() as conn:
        conn.execute("INSERT OR REPLACE INTO mediux_set_groups (kind, set_id, boxset_id, checked_at) VALUES (?,?,?,?)",
                     (kind, str(set_id), bid, now))
        conn.commit()
    return bid


class _Shared:
    """What one scan's workers share: each collection's boxsets (read once)
    and the boxsets already read (their sets are known without a request)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.coll_locks: Dict[int, threading.Lock] = {}
        self.collections: Dict[int, List[str]] = {}
        self.boxsets_read: set = set()


_KIND_OF_SET = {"collectionSet": "collection", "movieSet": "movie", "showSet": "tv"}


def _harvest(bid: str, shared: Optional["_Shared"], force: bool = False) -> None:
    """Read a newly found boxset once: keep its name for the list and record
    every set in it, so the scan needn't ask MediUX about those sets again."""
    from . import mediux_client
    if shared is not None:
        with shared.lock:
            if bid in shared.boxsets_read:
                return
            shared.boxsets_read.add(bid)
    if not force:
        with _conn() as conn:
            row = conn.execute("SELECT fetched_at FROM mediux_boxset_info WHERE boxset_id=?", (bid,)).fetchone()
        if row and time.time() - float(row["fetched_at"]) < _INFO_TTL:
            return
    try:
        raw = mediux_client._json("/boxsets/%d" % int(bid))
    except mediux_client._Failed as e:
        logger.warning("[MEDIUX_BOXSET] Boxset %s: %s", bid, e)
        return
    if not isinstance(raw, dict):
        return
    b = normalize(raw)
    with _cache_lock:
        _cache["boxset:%d" % int(bid)] = (time.time(), b)
    _save_info(b)
    now = time.time()
    with _conn() as conn:
        for st in raw.get("sets") or []:
            kind = _KIND_OF_SET.get((st or {}).get("kind"))
            if kind and st.get("id") is not None:
                conn.execute("INSERT OR REPLACE INTO mediux_set_groups (kind, set_id, boxset_id, checked_at)"
                             " VALUES (?,?,?,?)", (kind, str(st["id"]), str(bid), now))
        conn.commit()


def scan_title(media_type: str, tmdb_id: int, shared: Optional["_Shared"] = None) -> List[str]:
    """The boxset ids this title's MediUX sets belong to. Raises
    mediux_client._Failed when MediUX can't be read."""
    from . import mediux_client
    family = "movies" if media_type == "movie" else "shows"
    now = time.time()
    found: List[str] = []

    def add(bid):
        if bid and bid not in found:
            found.append(bid)
            if shared is not None:
                _harvest(bid, shared)

    mid = mediux_client._lookup(family, int(tmdb_id))
    if mid is not None:
        for st in mediux_client._json("/%s/%d/sets" % (family, mid)) or []:
            if isinstance(st, dict) and st.get("id") is not None:
                add(_set_group(media_type, st["id"], now))
        if media_type == "movie":
            cid = ((mediux_client._json("/movies/%d" % mid) or {}).get("collection") or {}).get("id")
            if isinstance(cid, int):
                sh = shared or _Shared()
                with sh.lock:
                    clock = sh.coll_locks.setdefault(cid, threading.Lock())
                with clock:  # a collection's sets are read once per scan
                    if cid not in sh.collections:
                        ids: List[str] = []
                        for st in mediux_client._json("/collections/%d/sets" % cid) or []:
                            if isinstance(st, dict) and st.get("id") is not None:
                                bid = _set_group("collection", st["id"], now)
                                if bid and bid not in ids:
                                    ids.append(bid)
                                    if shared is not None:
                                        _harvest(bid, shared)
                        sh.collections[cid] = ids
                for bid in sh.collections[cid]:
                    add(bid)
    with _conn() as conn:
        conn.execute("INSERT OR REPLACE INTO mediux_title_boxsets (media_type, tmdb_id, boxset_ids, scanned_at)"
                     " VALUES (?,?,?,?)", (media_type, int(tmdb_id), ",".join(found), now))
        conn.commit()
    return found


def _save_info(b: Dict[str, Any]) -> None:
    import json
    with _conn() as conn:
        conn.execute("INSERT OR REPLACE INTO mediux_boxset_info (boxset_id, title, creator, poster, movie_count,"
                     " tv_count, fetched_at) VALUES (?,?,?,?,?,?,?)",
                     (str(b["id"]), b.get("title") or "", b.get("creator") or "",
                      json.dumps(b.get("poster")) if b.get("poster") else "",
                      int(b.get("counts", {}).get("movie", 0)), int(b.get("counts", {}).get("tv", 0)), time.time()))
        conn.commit()


def _library_tmdb_ids(server_id: str, library_id: str, media_type: str) -> List[int]:
    from . import custom_posters
    ids: List[int] = []
    for r in custom_posters._library_rows(server_id, str(library_id), media_type):
        try:
            t = int(r.get("tmdb_id") or 0)
        except (TypeError, ValueError):
            continue
        if t and t not in ids:
            ids.append(t)
    return ids


def scan_status() -> Dict[str, Any]:
    with _scan_lock:
        return dict(_scan)


_SCAN_WORKERS = 6        # titles read at once (the title window also uses 6)
_RATE_LIMIT_PAUSE = 20   # seconds to wait before retrying a rate-limited title


def run_scan(server_id: str, library_id: str, media_type: str, force: bool = False) -> None:
    """Scan every title of the library group (the caller has marked the scan
    running), a few titles at a time. Stops early when MediUX keeps failing;
    what was read is kept."""
    from concurrent.futures import ThreadPoolExecutor
    from . import mediux_client
    shared = _Shared()
    found: set = set()
    state = {"fails": 0, "error": ""}
    try:
        ensure_tables()
        ids = _library_tmdb_ids(server_id, library_id, media_type)
        now = time.time()
        with _conn() as conn:
            fresh = {int(r["tmdb_id"]): r["boxset_ids"] for r in conn.execute(
                "SELECT tmdb_id, boxset_ids, scanned_at FROM mediux_title_boxsets WHERE media_type=?",
                (media_type,)).fetchall() if now - float(r["scanned_at"]) < _TITLE_TTL}
        todo = []
        for t in ids:
            if not force and t in fresh:
                found.update(b for b in fresh[t].split(",") if b)
            else:
                todo.append(t)
        with _scan_lock:
            _scan.update(total=len(ids), done=len(ids) - len(todo), skipped=len(ids) - len(todo), found=len(found))

        def one(t: int) -> None:
            if state["error"]:
                return
            if time.time() < mediux_client._paused_until or not mediux_client.is_enabled():
                state["error"] = "MediUX can't be reached right now. What was read so far is kept; scan again later."
                return
            got = None
            for attempt in (1, 2):
                try:
                    got = scan_title(media_type, t, shared)
                    break
                except mediux_client._Failed as e:
                    if attempt == 1 and "rate limit" in str(e).lower():
                        time.sleep(_RATE_LIMIT_PAUSE)  # MediUX asked us to slow down
                        continue
                    logger.warning("[MEDIUX_BOXSET] Scan %s %s: %s", media_type, t, e)
                    with _scan_lock:
                        state["fails"] += 1
                        if state["fails"] >= _SCAN_FAIL_LIMIT and not state["error"]:
                            state["error"] = f"MediUX stopped answering ({e}). What was read so far is kept; scan again later."
                    break
            with _scan_lock:
                if got is not None:
                    state["fails"] = 0
                    found.update(got)
                _scan["done"] += 1
                _scan["found"] = len(found)

        with ThreadPoolExecutor(max_workers=_SCAN_WORKERS) as pool:
            list(pool.map(one, todo))
        # Name boxsets found from fresh titles (new ones were read as found).
        if not state["error"]:
            for bid in sorted(found):
                _harvest(bid, shared, force)
    except Exception as e:  # never leave the scan marked running
        logger.exception("[MEDIUX_BOXSET] Scan failed")
        state["error"] = f"The scan failed: {e}"
    from datetime import datetime, timezone
    with _scan_lock:
        _scan.update(running=False, error=state["error"], found=len(found),
                     finished_at=datetime.now(timezone.utc).isoformat())


def start_scan(server_id: str, library_id: str, media_type: str, force: bool = False) -> bool:
    """Start a scan in the background. False if one is already running."""
    with _scan_lock:
        if _scan["running"]:
            return False
        _scan.update(running=True, done=0, total=0, skipped=0, found=0, error="", finished_at=None,
                     server_id=server_id, library_id=str(library_id), media_type=media_type)
    threading.Thread(target=run_scan, args=(server_id, library_id, media_type, force),
                     name="mediux-boxset-scan", daemon=True).start()
    return True


def available(server_id: str, library_id: str, media_type: str) -> Dict[str, Any]:
    """Boxsets that titles of this library group are in (from past scans), most
    of your titles first, with which titles and whether it's applied here."""
    import json
    from . import custom_posters
    ensure_tables()
    rows = custom_posters._library_rows(server_id, str(library_id), media_type)
    names: Dict[int, str] = {}
    for r in rows:
        try:
            names.setdefault(int(r.get("tmdb_id") or 0), str(r.get("title") or ""))
        except (TypeError, ValueError):
            pass
    names.pop(0, None)
    with _conn() as conn:
        scanned = conn.execute("SELECT tmdb_id, boxset_ids, scanned_at FROM mediux_title_boxsets WHERE media_type=?",
                               (media_type,)).fetchall()
        info = {r["boxset_id"]: r for r in conn.execute("SELECT * FROM mediux_boxset_info").fetchall()}
    by_box: Dict[str, List[int]] = {}
    n_scanned = 0
    last = 0.0
    for r in scanned:
        t = int(r["tmdb_id"])
        if t not in names:
            continue
        n_scanned += 1
        last = max(last, float(r["scanned_at"]))
        for b in (r["boxset_ids"] or "").split(","):
            if b:
                by_box.setdefault(b, []).append(t)
    gid, _m = custom_posters.group_members(server_id, str(library_id), media_type)
    applied_ids = {a["id"] for a in applied(gid, media_type)}
    out = []
    for bid, tids in by_box.items():
        i = info.get(bid)
        poster = None
        if i is not None and i["poster"]:
            try:
                poster = json.loads(i["poster"])
            except ValueError:
                poster = None
        titles = sorted(names[t] for t in tids)
        out.append({"id": bid, "title": (i["title"] if i is not None else "") or "",
                    "creator": (i["creator"] if i is not None else "") or "", "poster": poster,
                    "counts": {"movie": i["movie_count"] if i is not None else 0,
                               "tv": i["tv_count"] if i is not None else 0},
                    "in_library": len(tids), "titles": titles, "applied": bid in applied_ids})
    out.sort(key=lambda x: (-x["in_library"], x["title"].lower()))
    from datetime import datetime, timezone
    return {"boxsets": out, "scanned": n_scanned, "library_total": len(names),
            "last_scan": datetime.fromtimestamp(last, timezone.utc).isoformat() if last else None}
