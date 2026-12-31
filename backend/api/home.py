"""GET /api/home: what the Home page shows.

Read only, from the local database and the settings; no media server is asked
and nothing is sent. The cache folder's size is walked in the background and
kept for a while, so a request never waits for it.
"""
import json
import os
import sqlite3
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query

from .. import database as db
from ..config import logger, settings

router = APIRouter()

RECENT_LIMIT = 24          # one title can be there more than once; Home shows it once
ADDED_LIMIT = 16           # "New in your libraries"
LIBRARY_POSTERS = 4        # pictures on a library's card
CARD_LIMIT = 10            # title card pictures on the shelf
CARDS_PER_SEND = 3         # ... from one show's send, so one show doesn't fill it
RECENT_SCAN = 400          # history rows read to find the recent sends
EVENT_SCAN = 5000          # history rows read for "since your last visit"
COLLAPSE_OVER = 4          # more titles than this with the same event: one line
EVENT_LINES = 12
LINE_THUMBS = 5            # pictures beside a line for many titles
MERGE_SECONDS = 5 * 60     # the same poster to several servers is one send (as History)
SIZE_TTL = 10 * 60

SENT_KINDS = {
    "sent_to_plex": "sent", "sent_to_media_server": "sent",
    "resent_to_plex": "resent", "resent_to_media_server": "resent",
    "overlay_refresh": "overlay_refresh", "overlay_removed": "overlay_removed",
    "overlay_only_sent": "overlay_only_sent", "title_cards_sent": "title_cards_sent",
}


def kind_is_wide(kind: str) -> bool:
    return kind == "title_cards_sent"


def _safe(what: str, fn, fallback):
    """One broken part never hides the rest of the page."""
    try:
        return fn()
    except Exception as e:
        logger.warning("[HOME] Couldn't read %s: %s", what, e)
        return fallback


def _rows(sql: str, args: tuple = ()) -> List[Any]:
    """[] when the table isn't there yet."""
    try:
        with db.get_db() as conn:
            try:
                return conn.execute(sql, args).fetchall()
            except sqlite3.OperationalError as e:
                # Caught in here: get_db logs what leaves its block as an error.
                if "no such table" not in str(e):
                    raise
                return []
    except Exception as e:
        logger.warning("[HOME] Read failed: %s", e)
        return []


# --- Libraries ----------------------------------------------------------------

def _titles(media_type: str, members: List[tuple], preferred: Optional[str], merge: bool) -> List[Dict[str, Any]]:
    """The titles the library page shows for these linked libraries, by the same
    rules (database._dedupe_by_tmdb_id): a title on several servers counts once,
    as the preferred server's copy, else the last updated one. With merging off,
    every copy counts, or only the preferred server's."""
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    where = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(members))
    rows = _rows("SELECT server_id, library_id, rating_key, title, year, tmdb_id, added_at, poster_url, art_url "
                 f"FROM {table} WHERE {where} ORDER BY COALESCE(updated_at, added_at) DESC",
                 tuple(v for m in members for v in m))
    if len(members) < 2:
        return rows
    if not merge:
        return [r for r in rows if r["server_id"] == preferred] if preferred else rows
    kept: Dict[Any, Any] = {}
    for i, r in enumerate(rows):
        who = r["tmdb_id"] or f"no id {i}"
        if who not in kept or (r["server_id"] == (preferred or "plex-1") != kept[who]["server_id"]):
            kept[who] = r
    return list(kept.values())


def _libraries(ui: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One entry per linked library as the user knows it: a library group, or a
    Plex library that is in no group. `server_id`/`library_id` are the copy the
    links use (preferred server, then Plex, then any with titles); `titles`
    counts all its servers together."""
    out: List[Dict[str, Any]] = []
    grouped = set()

    def add(name: str, media_type: str, members: List[tuple], preferred: Optional[str], merge: bool = True) -> None:
        members = sorted(members, key=lambda m: (m[0] != preferred, m[0] != "plex-1"))
        rows = _titles(media_type, members, preferred, merge)
        filled = {(r["server_id"], str(r["library_id"])) for r in rows}
        home = next((m for m in members if m in filled), members[0])
        out.append({"name": name, "media_type": media_type, "server_id": home[0], "library_id": home[1],
                    "titles": len(rows), "members": members, "_rows": rows})

    for g in ui.get("libraryGroups") or []:
        if not isinstance(g, dict):
            continue
        members = [(str(m.get("serverId") or "plex-1"), str(m.get("libraryId")))
                   for m in g.get("members") or [] if m.get("libraryId") not in (None, "")]
        if not members:
            continue
        media_type = "tv" if g.get("mediaType") == "tv" else "movie"
        grouped.update((media_type,) + m for m in members)
        add(g.get("name") or members[0][1], media_type, members, g.get("preferredServerId"),
            g.get("mergeItems", True) is not False)

    plex = ui.get("plex") or {}
    for key, media_type in (("libraryMappings", "movie"), ("tvShowLibraryMappings", "tv")):
        for m in plex.get(key) or []:
            if not isinstance(m, dict) or m.get("id") in (None, ""):
                continue
            member = ("plex-1", str(m["id"]))
            if (media_type,) + member in grouped:
                continue
            add(m.get("displayName") or m.get("title") or member[1], media_type, [member], None)
    out.sort(key=lambda lib: lib["media_type"] != "movie")
    return out


def _newest(libraries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The titles added last, from every library together (a title in two
    libraries once). Also gives each library its few newest posters."""
    out: List[Dict[str, Any]] = []
    for lib in libraries:
        rows = sorted((r for r in lib["_rows"] if r["poster_url"]), key=lambda r: r["added_at"] or 0,
                      reverse=True)[:ADDED_LIMIT]
        lib["posters"] = [_small(r["poster_url"]) for r in rows[:LIBRARY_POSTERS]]
        out += [{"rating_key": r["rating_key"], "library_id": str(r["library_id"]), "server_id": r["server_id"],
                 "library": lib["name"], "media_type": lib["media_type"], "title": r["title"], "year": r["year"],
                 "poster": _small(r["poster_url"]), "backdrop": r["art_url"] or None,
                 "_at": r["added_at"] or 0, "_who": (lib["media_type"], r["tmdb_id"] or r["rating_key"])} for r in rows]
    out.sort(key=lambda r: r["_at"], reverse=True)
    seen: set = set()
    kept = []
    for r in out:
        who = r.pop("_who")
        at = r.pop("_at")
        if who in seen or not at:
            continue
        seen.add(who)
        kept.append(r)
    return kept[:ADDED_LIMIT]


def _small(url: str) -> str:
    """The grid-sized copy of a cached poster."""
    return f"{url}{'&' if '?' in url else '?'}thumb=1" if url.startswith("/api/") else url


def _backdrop(rating_key: str, media_type: str) -> Optional[str]:
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    rows = _rows(f"SELECT art_url FROM {table} WHERE rating_key = ?", (rating_key,))
    return (rows[0]["art_url"] or None) if rows else None


def _media_types(libraries: List[Dict[str, Any]]) -> Dict[str, str]:
    return {m[1]: lib["media_type"] for lib in libraries for m in lib["members"]}


# --- Stats and "needs you" ----------------------------------------------------

def _with_overlays() -> int:
    """Titles whose poster Simposter last rendered with overlays."""
    from ..library_list import _overlay_ids
    seen = set()
    for r in _rows("SELECT media_type, tmdb_id, rating_key, options_json FROM overlay_state "
                   "WHERE season_index = -1 AND is_collection = 0"):
        if _overlay_ids(r["options_json"]):
            seen.add((r["media_type"], r["tmdb_id"] or r["rating_key"]))
    return len(seen)


def _should_have_overlays(libraries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Per library, the same check as the library's List view."""
    from .. import library_list, overlay_only
    out = []
    drawing = overlay_only.first_draw_status()["left"]  # being drawn right now, any library
    for lib in libraries:
        table = "tv_cache" if lib["media_type"] == "tv" else "movie_cache"
        items = [{"key": r["rating_key"], "tmdb_id": r["tmdb_id"], "tvdb_id": r["tvdb_id"]}
                 for r in _rows(f"SELECT rating_key, tmdb_id, tvdb_id FROM {table} "
                                "WHERE server_id = ? AND library_id = ?", (lib["server_id"], lib["library_id"]))]
        if not items:
            continue
        res = library_list.rows_for(lib["server_id"], lib["library_id"], lib["media_type"], items)
        n = sum(1 for row in res["rows"].values() if row["overlays"]["missing"])
        if n:
            out.append({"name": lib["name"], "media_type": lib["media_type"], "server_id": lib["server_id"],
                        "library_id": lib["library_id"], "count": n, "drawing": drawing})
    return out


def _changed_on_server() -> int:
    """The same rows as Activity's "Changed on server" tab."""
    n = 0
    for sql in ("SELECT COUNT(*) AS n FROM poster_fingerprints WHERE drift_detected_at IS NOT NULL",
                "SELECT COUNT(*) AS n FROM title_card_sent WHERE changed_at IS NOT NULL AND label IS NOT NULL"):
        rows = _rows(sql)
        n += rows[0]["n"] if rows else 0
    return n


def _shows_missing_season_posters() -> int:
    """Shows that got a season poster made because their MediUX set had none
    (set_fallbacks' record)."""
    rows = _rows("SELECT COUNT(*) AS n FROM (SELECT DISTINCT group_id, item_key FROM mediux_fallbacks "
                 "WHERE piece = 'season_poster')")
    return rows[0]["n"] if rows else 0


_size_lock = threading.Lock()
_size = {"bytes": None, "at": 0.0, "running": False}


def _walk_size(root: str) -> int:
    total, seen, stack = 0, set(), [root]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for e in entries:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                            continue
                        st = e.stat(follow_symlinks=False)
                        # Hard-linked copies take space once.
                        if st.st_nlink > 1:
                            if (st.st_dev, st.st_ino) in seen:
                                continue
                            seen.add((st.st_dev, st.st_ino))
                        total += st.st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def _refresh_cache_size(root: str) -> None:
    try:
        n = _walk_size(root)
        with _size_lock:
            _size.update(bytes=n, at=time.time())
    finally:
        with _size_lock:
            _size["running"] = False


def cache_size() -> Optional[int]:
    """The last known size (None until the first walk ends). Never blocks."""
    with _size_lock:
        if not _size["running"] and time.time() - _size["at"] > SIZE_TTL:
            _size["running"] = True
            threading.Thread(target=_refresh_cache_size, args=(str(Path(settings.CONFIG_DIR) / "cache"),),
                             name="home-cache-size", daemon=True).start()
        return _size["bytes"]


def _storage_bytes() -> Optional[int]:
    """The whole config folder, as System -> Storage measures it (None until then)."""
    from .system import _sizes
    return (_sizes.get() or {}).get("total_bytes")


def _database_size() -> int:
    total = 0
    for suffix in ("", "-wal"):
        try:
            total += os.path.getsize(str(db.DB_PATH) + suffix)
        except OSError:
            pass
    return total


# --- History: recent sends and events -----------------------------------------

def _when(created_at: str) -> float:
    try:
        d = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return 0.0


def _iso(created_at: str) -> str:
    t = _when(created_at)
    return datetime.fromtimestamp(t, timezone.utc).isoformat() if t else str(created_at)


def _title_key(title: Optional[str]) -> str:
    # "Dig (2026)" on one server and "DIG" on another are one show.
    return re.sub(r"\s*\(\d{4}\)\s*", " ", (title or "").lower()).strip()


def _media_type(row, types: Dict[str, str]) -> str:
    mt = types.get(str(row["library_id"]))
    if mt:
        return mt
    if row["action"] == "title_cards_sent":
        return "tv"
    return "tv" if _rows("SELECT 1 FROM tv_cache WHERE rating_key = ? LIMIT 1", (row["rating_key"],)) else "movie"


def _thumb(row) -> Optional[Dict[str, Any]]:
    """An image the app already serves for this History row, if its file is there."""
    if row["card_previews"] and row["action"] == "title_cards_sent":
        return {"url": f"/api/poster-history/{row['id']}/card/0", "wide": True}
    for p in (row["thumbnail_path"], row["save_path"]):
        if p and os.path.exists(p):
            return {"url": f"/api/poster-history/{row['id']}/preview", "wide": False}
    return None


_HISTORY_COLS = ("SELECT id, rating_key, library_id, title, year, action, source, status, server_id, "
                 "thumbnail_path, save_path, card_previews, created_at FROM poster_history ")


def recent_sends(types: Dict[str, str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    open_rows: Dict[tuple, Dict[str, Any]] = {}
    for r in _rows(_HISTORY_COLS + "ORDER BY id DESC LIMIT ?", (RECENT_SCAN,)):
        kind = SENT_KINDS.get(r["action"])
        if not kind or kind == "title_cards_sent" or (r["status"] or "success") != "success":
            continue
        server = r["server_id"] or "plex-1"
        key = (_title_key(r["title"]), r["year"], kind, r["source"])
        t = _when(r["created_at"])
        hit = open_rows.get(key)
        if hit and server not in hit["servers"] and abs(hit["_t"] - t) <= MERGE_SECONDS:
            hit["servers"].append(server)
            if server == "plex-1":
                # The Plex copy for the image and the link, as History does.
                hit.update(rating_key=r["rating_key"], library_id=r["library_id"],
                           thumb=_thumb(r) or hit["thumb"])
            continue
        if len(out) >= RECENT_LIMIT:
            continue
        item = {"id": r["id"], "rating_key": r["rating_key"], "library_id": r["library_id"],
                "title": r["title"], "year": r["year"], "media_type": _media_type(r, types),
                "kind": kind, "reason": r["source"] or "manual", "servers": [server],
                "time": _iso(r["created_at"]), "thumb": _thumb(r), "_t": t}
        out.append(item)
        open_rows[key] = item
    for item in out:
        item.pop("_t")
        item["backdrop"] = _backdrop(item["rating_key"], item["media_type"])
        item["servers"].sort(key=lambda s: s != "plex-1")
    return out


def recent_cards() -> List[Dict[str, Any]]:
    """The newest title cards themselves: a few per send, each with its picture."""
    sends: List[tuple] = []
    seen: set = set()
    for r in _rows(_HISTORY_COLS + "WHERE action = 'title_cards_sent' AND card_previews IS NOT NULL "
                   "ORDER BY id DESC LIMIT 100"):
        if (r["status"] or "success") != "success":
            continue
        try:
            data = json.loads(r["card_previews"])
            cards, total = data.get("cards") or [], int(data.get("total") or 0)
        except (ValueError, TypeError, AttributeError):
            continue
        # The same episodes sent to a second server are the same cards.
        who = (_title_key(r["title"]), r["year"])
        fresh = [(i, str(c.get("code") or "")) for i, c in enumerate(cards)
                 if isinstance(c, dict) and (who, c.get("code")) not in seen]
        seen.update((who, code) for _, code in fresh)
        if fresh:
            sends.append((r, fresh, max(total, len(cards)) - (len(cards) - len(fresh))))
        if len(sends) >= CARD_LIMIT:
            break
    each = max(CARDS_PER_SEND, CARD_LIMIT // max(1, len(sends)))
    out = [{"id": f"{r['id']}-{i}", "title": r["title"], "code": code, "rating_key": r["rating_key"],
            "library_id": r["library_id"], "media_type": "tv", "time": _iso(r["created_at"]),
            "url": f"/api/poster-history/{r['id']}/card/{i}",
            "more": total - each if n == each - 1 and total > each else 0}
           for r, fresh, total in sends for n, (i, code) in enumerate(fresh[:each])]
    return out[:CARD_LIMIT]


def events_since(since: datetime, types: Dict[str, str]) -> Dict[str, Any]:
    """What History recorded since `since`, one line per title and kind of
    event; many titles with the same event and reason become one line."""
    stamp = since.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    groups: Dict[tuple, Dict[str, Any]] = {}
    for r in _rows(_HISTORY_COLS + "WHERE created_at > ? ORDER BY id DESC LIMIT ?", (stamp, EVENT_SCAN)):
        failed = r["action"] == "failed" or (r["status"] or "success") != "success"
        kind = "failed" if failed else SENT_KINDS.get(r["action"]) or (
            "saved_local" if r["action"] == "saved_local" else None)
        if not kind:
            continue
        key = (_title_key(r["title"]), r["year"], kind, r["source"] or "manual")
        g = groups.get(key)
        if not g:
            g = groups[key] = {"title": r["title"], "kind": kind, "reason": r["source"] or "manual",
                               "rating_key": r["rating_key"], "library_id": r["library_id"],
                               "media_type": _media_type(r, types), "time": _iso(r["created_at"]),
                               "servers": set(), "cards": {}, "_row": r}
        server = r["server_id"] or "plex-1"
        g["servers"].add(server)
        if kind == "title_cards_sent":
            n = 1
            if r["card_previews"]:
                m = re.search(r'"total"\s*:\s*(\d+)', r["card_previews"])
                n = int(m.group(1)) if m else 1
            g["cards"][server] = g["cards"].get(server, 0) + n

    totals = {"posters": 0, "cards": 0, "failed": 0}
    buckets: Dict[tuple, List[Dict[str, Any]]] = {}
    for (_, _, kind, reason), g in groups.items():
        buckets.setdefault((kind, reason), []).append(g)
    lines: List[Dict[str, Any]] = []
    for (kind, reason), items in buckets.items():
        for g in items:
            g["cards"] = max(g["cards"].values(), default=0)
            totals["failed" if kind == "failed" else "cards" if kind == "title_cards_sent" else "posters"] += (
                g["cards"] if kind == "title_cards_sent" else 1)
        if len(items) <= COLLAPSE_OVER:
            lines += [dict(g, titles=1, _rows=[g["_row"]]) for g in items]
            continue
        newest = max(items, key=lambda g: g["time"])
        lines.append({"title": None, "names": list(dict.fromkeys(g["title"] for g in items))[:3], "kind": kind, "reason": reason,
                      "titles": len(items), "cards": sum(g["cards"] for g in items),
                      "servers": set().union(*(g["servers"] for g in items)), "time": newest["time"],
                      "_rows": [g["_row"] for g in items[:LINE_THUMBS]]})
    lines.sort(key=lambda g: g["time"], reverse=True)
    hidden = max(0, len(lines) - EVENT_LINES)
    lines = lines[:EVENT_LINES]
    for g in lines:
        g["servers"] = sorted(g["servers"], key=lambda s: (s != "plex-1", s))
        g.pop("_row", None)
        rows = g.pop("_rows")
        g["thumbs"] = [t["url"] for t in map(_thumb, rows) if t]
        g["wide"] = kind_is_wide(g["kind"])
    return {"lines": lines, "more": hidden, "totals": totals}


@router.get("/home")
def api_home(since: Optional[datetime] = Query(default=None)):
    """`since` (ISO time): also list what happened after it."""
    ui = _safe("settings", db.get_ui_settings, None) or {}
    libraries = _safe("libraries", lambda: _libraries(ui), [])
    types = _media_types(libraries)
    added = _safe("new titles", lambda: _newest(libraries), [])
    events = None
    if since:
        if not since.tzinfo:
            since = since.replace(tzinfo=timezone.utc)
        events = _safe("events", lambda: events_since(since, types), None)
    return {
        "recent": _safe("recent sends", lambda: recent_sends(types), []),
        "added": added,
        "cards": _safe("recent title cards", recent_cards, []),
        "stats": {
            "libraries": [{k: v for k, v in lib.items() if k not in ("members", "_rows")} for lib in libraries],
            "with_overlays": _safe("overlays", _with_overlays, None),
            "failed_waiting": _safe("retry queue", db.get_retry_queue_count, None),
            "database_bytes": _database_size(),
            "cache_bytes": cache_size(),
            "storage_bytes": _safe("storage", _storage_bytes, None),
        },
        "needs_you": {
            "should_have_overlays": _safe("missing overlays", lambda: _should_have_overlays(libraries), []),
            "failed_sends": _safe("retry queue", db.get_retry_queue_count, 0),
            "changed_on_server": _safe("changed on server", _changed_on_server, 0),
            "missing_season_posters": _safe("season fallbacks", _shows_missing_season_posters, 0),
        },
        "events": events,
    }
