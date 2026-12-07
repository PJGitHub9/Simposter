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


# --------------------------------------------------------------------------
# Importing a set for one title
# --------------------------------------------------------------------------

SOURCE = "mediux_follow"

# Which server types can take each piece (Quirk #240: Silo has poster,
# backdrop and logo only; square art is Plex only; thumb is Jellyfin/Emby only).
_PIECE_SERVERS = {
    "poster": ("plex", "jellyfin", "emby", "silo"),
    "logo": ("plex", "jellyfin", "emby", "silo"),
    "backdrop": ("plex", "jellyfin", "emby", "silo"),
    "square_art": ("plex",),
    "thumb": ("jellyfin", "emby"),
}
_ONLY_REASON = {"square_art": "Square art is Plex only", "thumb": "Thumb art is Jellyfin and Emby only"}


def _server_type(server_id: str) -> str:
    from .media_server.registry import _load_media_servers
    for e in _load_media_servers():
        if e.get("id") == server_id:
            return str(e.get("type") or "")
    return "plex" if server_id == "plex-1" else ""


def _copies(server_id: str, library_id: str, media_type: str, tmdb_id, tvdb_id):
    """(group id, every copy of the title in the group as
    {server_id, rating_key, library_id, title, year})."""
    from . import custom_posters
    gid, members = custom_posters.group_members(server_id, str(library_id), media_type)
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    where = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(members))
    params: list = []
    for s, l in members:
        params += [s, l]
    id_sql, id_args = [], []
    if tmdb_id:
        id_sql.append("tmdb_id = ?"); id_args.append(int(tmdb_id))
    if media_type == "tv" and tvdb_id:
        id_sql.append("tvdb_id = ?"); id_args.append(int(tvdb_id))
    if not id_sql:
        return gid, []
    with db.get_db() as conn:
        rows = conn.execute(
            f"SELECT rating_key, server_id, library_id, title, year FROM {table} "
            f"WHERE ({where}) AND ({' OR '.join(id_sql)})", params + id_args).fetchall()
    return gid, [{"server_id": r["server_id"] or "plex-1", "rating_key": str(r["rating_key"]),
                  "library_id": r["library_id"], "title": r["title"], "year": r["year"]} for r in rows]


def _find_set(media_type: str, tmdb_id, set_id: str) -> Optional[Dict[str, Any]]:
    from . import mediux_client
    if not tmdb_id:
        return None
    sets = (mediux_client.get_show_sets if media_type == "tv" else mediux_client.get_movie_sets)(int(tmdb_id))
    return next((s for s in sets or [] if str(s.get("set_id")) == str(set_id)), None)


def _send_art(copy: Dict[str, Any], piece: str, data: bytes) -> None:
    """Send a logo, backdrop, square art or thumb to one copy."""
    from . import media_server
    from .media_server.base import ImageType
    from .api.save import normalize_backdrop_for_plex, normalize_logo_for_plex
    from .api.media_server_send import refresh_local_art_cache, upload_with_stale_retry
    sid, rk = copy["server_id"], copy["rating_key"]
    client = media_server.get_client(sid)
    if client is None:
        raise ValueError(f"server {sid} isn't configured")
    is_plex = _server_type(sid) == "plex"
    if piece == "logo":
        payload, ctype = normalize_logo_for_plex(data)
    else:
        payload, ctype = normalize_backdrop_for_plex(data, for_plex=is_plex)
    itype = {"logo": ImageType.LOGO, "backdrop": ImageType.BACKDROP,
             "square_art": ImageType.SQUARE_ART, "thumb": ImageType.THUMB_ART}[piece]
    if is_plex:
        client.upload_image(rk, itype, payload, ctype)
        item_id = rk
    else:
        item_id, _cur = upload_with_stale_retry(sid, client, rk, None,
                                                lambda iid: client.upload_image(iid, itype, payload, ctype))
    if piece in ("logo", "backdrop"):
        refresh_local_art_cache(str(item_id), piece, payload, ctype)


def import_set(server_id: str, library_id: str, media_type: str, tmdb_id: Optional[int],
               tvdb_id: Optional[int], set_id: str, pieces: List[str], with_overlays: bool,
               seasons: bool = True) -> Dict[str, Any]:
    """Send the chosen pieces of a MediUX set to every copy of a title in the
    library group, then follow them. Pieces missing from the set, or that no
    copy can take, are skipped with a reason. Never raises."""
    from . import custom_posters, poster_mode
    sent: List[str] = []
    skipped: List[Dict[str, str]] = []
    errors: List[str] = []
    is_tv = media_type == "tv"
    try:
        s = _find_set(media_type, tmdb_id, set_id)
    except Exception as e:
        return {"status": "error", "sent": [], "skipped": [], "errors": [f"MediUX: {e}"]}
    if not s:
        return {"status": "error", "sent": [], "skipped": [], "errors": ["Set not found on MediUX for this title"]}
    gid, copies = _copies(server_id, library_id, media_type, tmdb_id, tvdb_id)
    if not copies:
        return {"status": "error", "sent": [], "skipped": [], "errors": ["Title not found in this library group"]}
    item_key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    title, year = copies[0].get("title") or "", copies[0].get("year")
    creator = s.get("creator") or ""

    for piece in dict.fromkeys(pieces):
        if piece not in PIECES:
            skipped.append({"piece": piece, "reason": "Unknown piece"})
            continue
        if piece == "poster":
            entries: Dict[int, Dict[str, Any]] = {}
            if s.get("poster"):
                entries[-1] = s["poster"]
            if is_tv and seasons:
                for n, e in (s.get("season_posters") or {}).items():
                    entries[int(n)] = e
            if not entries:
                skipped.append({"piece": piece, "reason": "Not in this set"})
                continue
            _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator,
                            with_overlays, title, year, sent, errors)
            continue
        entry = s.get(piece)
        if not entry:
            skipped.append({"piece": piece, "reason": "Not in this set"})
            continue
        able = [c for c in copies if _server_type(c["server_id"]) in _PIECE_SERVERS[piece]]
        if not able:
            skipped.append({"piece": piece, "reason": _ONLY_REASON.get(piece, "No server here can take it")})
            continue
        try:
            data = custom_posters.download(entry["url"])
        except Exception as e:
            errors.append(f"{piece}: {e}")
            continue
        ok = False
        for c in able:
            try:
                _send_art(c, piece, data)
                ok = True
            except Exception as e:
                errors.append(f"{piece} on {c['server_id']}: {getattr(e, 'detail', e)}")
        if ok:
            follow(gid, media_type, item_key, piece, -1, set_id, creator, entry.get("image_id"), False, title)
            sent.append(piece)

    status = "error" if not sent else ("partial" if errors else "ok")
    logger.info("[MEDIUX_FOLLOW] Imported set %s by %s for %s: sent %s, skipped %s, %d error(s)",
                set_id, creator or "?", title or item_key, sent or "nothing",
                [x["piece"] for x in skipped] or "nothing", len(errors))
    return {"status": status, "sent": sent, "skipped": skipped, "errors": errors}


def _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator,
                    with_overlays, title, year, sent, errors) -> None:
    from . import custom_posters, poster_mode
    is_tv = media_type == "tv"
    images: Dict[int, bytes] = {}
    for idx, e in entries.items():
        try:
            images[idx] = custom_posters.download(e["url"])
        except Exception as ex:
            errors.append(f"{'poster' if idx < 0 else f'season {idx}'}: {ex}")
    if not images:
        return
    ids = [{"tmdb_id": tmdb_id, "tvdb_id": tvdb_id}]
    done: set = set()
    if with_overlays:
        from . import overlay_only
        for idx in images:
            custom_posters.store(media_type, tmdb_id, tvdb_id, None if idx < 0 else idx,
                                 entries[idx]["url"], title, SOURCE)
        poster_mode.set_manual(gid, media_type, ids, "overlay_only")
        c0 = copies[0]
        cfg = overlay_only._group_auto_generate(c0["server_id"], c0.get("library_id"), media_type) or {}
        res = overlay_only.apply_for_title(
            c0["server_id"], c0["rating_key"], c0.get("library_id"), is_tv,
            cfg.get("template_id") or "uniformlogo", cfg.get("preset_id"), SOURCE,
            include_series=-1 in images, include_seasons=any(k >= 0 for k in images),
            affected_seasons=[k for k in images if k >= 0] or None,
            tmdb_id=tmdb_id, tvdb_id=tvdb_id, title_hint=title, year_hint=year)
        ok = False
        for r in res.get("results", []):
            if r.get("status") == "ok":
                ok = True
            elif r.get("reason"):
                errors.append(f"poster on {r.get('server_id')}: {r.get('reason')}")
        if ok:
            done = set(images)
    else:
        poster_mode.set_manual(gid, media_type, ids, "leave_alone")
        for c in copies:
            season_keys: Dict[int, str] = {}
            if any(k >= 0 for k in images):
                try:
                    season_keys = custom_posters._season_keys(c)
                except Exception as ex:
                    errors.append(f"seasons on {c['server_id']}: {ex}")
            for idx, data in images.items():
                try:
                    if idx < 0:
                        custom_posters._upload_as_is(c, is_tv, None, data, title, year, source=SOURCE)
                    elif idx in season_keys:
                        custom_posters._upload_as_is({**c, "rating_key": season_keys[idx]}, True, idx, data,
                                                     title, year, source=SOURCE)
                    else:
                        continue
                    done.add(idx)
                except Exception as ex:
                    errors.append(f"{'poster' if idx < 0 else f'season {idx}'} on {c['server_id']}: "
                                  f"{getattr(ex, 'detail', ex)}")
    for idx in sorted(done):
        follow(gid, media_type, item_key, "poster", idx, set_id, creator, entries[idx].get("image_id"),
               with_overlays, title)
    if done:
        sent.append("poster")
