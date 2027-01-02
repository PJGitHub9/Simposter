"""Following MediUX sets (Simposter v2).

One row per title per piece, shared by every copy in a library group: which
MediUX set and image the piece came from, and whether we still follow it.
status: following (send the creator's changes), dropped (changed by hand),
gone (the creator removed the piece; the last image stays).
"""
import contextvars
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from . import database as db

logger = logging.getLogger("simposter")

PIECES: tuple = ("poster", "logo", "backdrop", "square_art", "thumb")
# Episode title cards (v1.9.24, backend/title_cards.py): TV only, one follow
# row per episode. Kept out of PIECES, which the title window lists as tiles.
TITLE_CARD = "title_card"
ALL_PIECES: tuple = PIECES + (TITLE_CARD,)

# What a Batch Edit import is doing right now, for its progress line (v1.9.133).
# apply_to_titles sets a reporter for each title; import_set and the steps
# around it call _step with a plain sentence. Nothing happens without one.
_step_cb: "contextvars.ContextVar[Any]" = contextvars.ContextVar("mediux_follow_step", default=None)
STEP_NAMES = {"poster": "poster", "logo": "logo", "backdrop": "backdrop", "square_art": "square art",
              "thumb": "thumb art", TITLE_CARD: "title cards"}


def _step(text: str) -> None:
    cb = _step_cb.get()
    if cb:
        try:
            cb(text)
        except Exception:
            pass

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


# v1.9.61: pieces you ticked that the set doesn't have yet. The follow check
# sends each one when the creator adds it, then follows it like the rest.
_CREATE_WANTED = """
    CREATE TABLE IF NOT EXISTS mediux_follow_wanted (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        piece TEXT NOT NULL,
        set_id TEXT NOT NULL,
        creator TEXT,
        server_id TEXT NOT NULL,
        library_id TEXT NOT NULL,
        tvdb_id INTEGER,
        with_overlays INTEGER DEFAULT 0,
        overlay_template_id TEXT,
        overlay_preset_id TEXT,
        title TEXT,
        created_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key, piece)
    )"""


def init_table(cursor) -> None:
    """Create the table on an init_database() cursor."""
    cursor.execute(_CREATE)
    cursor.execute(_CREATE_WANTED)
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


# A following row's status_reason when the user picked that set themselves in
# the title window (v1.9.63): MediUX first then leaves those pieces alone.
BY_HAND = "Picked by hand"


def follow(group_id: str, media_type: str, item_key: str, piece: str, season_index: int,
           set_id: str, creator: str, image_id: str, with_overlays: bool, title: str,
           by_hand: bool = False) -> None:
    """Start (or restart) following one piece of a title. A piece picked by
    hand stays marked so while it follows the same set."""
    if piece not in ALL_PIECES:
        raise ValueError("Unknown piece: %s" % piece)
    ensure_tables()
    if piece == "poster" and int(season_index) == -1:
        from . import kept  # the set's poster is on it now: "Keep mine" is over
        kept.forget(group_id, media_type, [tuple(str(item_key).split(":", 1))] if ":" in str(item_key) else [])
    with db.get_db() as conn:
        reason = BY_HAND if by_hand else None
        if not by_hand:
            old = conn.execute(
                "SELECT set_id, status, status_reason FROM mediux_follows WHERE group_id=? AND media_type=? "
                "AND item_key=? AND piece=? AND season_index=?",
                (group_id, media_type, item_key, piece, int(season_index))).fetchone()
            if old and str(old[0]) == str(set_id) and old[1] == "following" and old[2] == BY_HAND:
                reason = BY_HAND
        conn.execute(
            "INSERT OR REPLACE INTO mediux_follows (%s) VALUES (?,?,?,?,?,?,?,?,?,'following',?,?,?)"
            % ", ".join(_COLUMNS),
            (group_id, media_type, item_key, piece, int(season_index), str(set_id), creator,
             image_id, 1 if with_overlays else 0, reason, title, _now()))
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
        if season_index is None or int(season_index) == -1 or piece == TITLE_CARD:
            # Waiting for the set to add it: stop waiting too.
            w = conn.execute("DELETE FROM mediux_follow_wanted WHERE group_id=? AND media_type=? AND item_key=? "
                             "AND piece=?", (group_id, media_type, item_key, piece)).rowcount
            if w:
                logger.info("[MEDIUX_FOLLOW] Stopped waiting for %s of %s (%s)", piece, item_key, reason)
            n += w
        conn.commit()
    if n:
        logger.info("[MEDIUX_FOLLOW] Stopped following %s %s of %s (%s)", n, piece, item_key, reason)
    return n


def wanted_for_item(group_id: str, media_type: str, item_key: str) -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT piece, set_id, creator, created_at FROM mediux_follow_wanted "
            "WHERE group_id=? AND media_type=? AND item_key=?", (group_id, media_type, item_key)).fetchall()]


def _wanted_rows() -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM mediux_follow_wanted").fetchall()]


def _set_wanted(group_id: str, media_type: str, item_key: str, piece: str, set_id: str, creator: str,
                server_id: str, library_id: str, tvdb_id, with_overlays: bool,
                overlay_preset: Optional[Dict[str, str]], title: str) -> None:
    with db.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO mediux_follow_wanted (group_id, media_type, item_key, piece, set_id, creator,"
            " server_id, library_id, tvdb_id, with_overlays, overlay_template_id, overlay_preset_id, title,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (group_id, media_type, item_key, piece, str(set_id), creator, server_id, str(library_id),
             int(tvdb_id) if tvdb_id else None, 1 if with_overlays else 0,
             (overlay_preset or {}).get("template_id"), (overlay_preset or {}).get("preset_id"), title, _now()))
        conn.commit()


def _clear_wanted(group_id: str, media_type: str, item_key: str, piece: str) -> None:
    with db.get_db() as conn:
        conn.execute("DELETE FROM mediux_follow_wanted WHERE group_id=? AND media_type=? AND item_key=? AND piece=?",
                     (group_id, media_type, item_key, piece))
        conn.commit()


def list_for_item(group_id: str, media_type: str, item_key: str) -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return _rows(conn.execute(
            "SELECT %s FROM mediux_follows WHERE group_id=? AND media_type=? AND item_key=? "
            "ORDER BY piece, season_index" % ", ".join(_COLUMNS), (group_id, media_type, item_key)))


def is_followed(group_id: str, media_type: str, item_key: str, piece: str = "poster") -> bool:
    """True when this piece's show/movie row (season -1) is following."""
    ensure_tables()
    with db.get_db() as conn:
        return conn.execute(
            "SELECT 1 FROM mediux_follows WHERE group_id=? AND media_type=? AND item_key=? AND piece=? "
            "AND season_index=-1 AND status='following'", (group_id, media_type, item_key, piece)).fetchone() is not None


def follows_with_overlays(group_id: str, media_type: str, item_key: str) -> bool:
    ensure_tables()
    with db.get_db() as conn:
        r = conn.execute(
            "SELECT with_overlays FROM mediux_follows WHERE group_id=? AND media_type=? AND item_key=? "
            "AND piece='poster' AND season_index=-1 AND status='following'", (group_id, media_type, item_key)).fetchone()
    return bool(r and r[0])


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
    """plex, jellyfin, emby, silo, or "" for a server that isn't configured."""
    from . import media_server
    from .media_server.jellyfin_client import JellyfinClient
    from .media_server.plex_client import PlexClient
    from .media_server.silo_client import SiloClient
    client = media_server.get_client(server_id)
    if isinstance(client, PlexClient):
        return "plex"
    if isinstance(client, JellyfinClient):
        return "emby" if getattr(client, "is_emby", False) else "jellyfin"
    if isinstance(client, SiloClient):
        return "silo"
    return ""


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


def title_targets(server_id: str, library_id: str, media_type: str, tmdb_id, tvdb_id) -> Dict[str, Any]:
    """For the title window: the group id, every copy of the title (with its
    server type), which servers can take each piece, and why not when none
    can."""
    gid, copies = _copies(server_id, library_id, media_type, tmdb_id, tvdb_id)
    for c in copies:
        c["type"] = _server_type(c["server_id"])
    can_take = {p: [c["server_id"] for c in copies if c["type"] in _PIECE_SERVERS[p]] for p in PIECES}
    reasons = {p: _ONLY_REASON.get(p, "No server here can take it")
               for p in PIECES if copies and not can_take[p]}
    return {"group_id": gid, "copies": copies, "can_take": can_take, "reasons": reasons}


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
               seasons: bool = True, overlay_preset: Optional[Dict[str, str]] = None,
               wait_missing: bool = False, card_overlays: Any = None,
               fill_gaps: Optional[Dict[str, str]] = None, replace_unranked: bool = False,
               fill_new_only: bool = False, skip_seasons: Optional[Set[int]] = None,
               skip_cards: Optional[Set[Tuple[int, int]]] = None, reset: bool = False,
               keep_stopped: bool = False, others: Optional[List[Dict[str, Any]]] = None,
               only_servers: Optional[List[str]] = None) -> Dict[str, Any]:
    """Send the chosen pieces of a MediUX set to every copy of a title in the
    library group, then follow them. Pieces missing from the set, or that no
    copy can take, are skipped with a reason. `fill_gaps` (pr-116 edits,
    Batch Edit): what the set's gaps get, per piece (mediux_gaps.fill); None
    leaves them as before. `replace_unranked`: gaps that follow a creator not
    in the ranking get the fill too (mediux_gaps). `fill_new_only`: only gaps
    not filled before get it (a set found for a title Batch Edit filled while it
    had none). `skip_seasons` (-1 the show poster) and `skip_cards` ((season,
    episode)) are left as they are: a switch to a better-ranked creator
    (mediux_upgrade) keeps what was stopped or picked by hand. `reset`
    (Batch Edit's "Start over with these choices"): gaps that follow another
    set and cards Simposter sent before get the fill too (mediux_gaps), and
    title cards picked by hand are left as they are. `keep_stopped` (pr-116
    edits, Batch Edit without a start over): pieces you stopped or replaced
    by hand (mediux_gaps.stopped_by_hand) are left as they are. `others`
    (pr-116 edits): other ranked creators' sets, best first; pieces this set
    lacks come from the first of them that has each, before any fill.
    `only_servers` (setup_later): only the copies on these servers.
    Never raises."""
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
    if only_servers is not None:
        copies = [c for c in copies if c["server_id"] in only_servers]
    if not copies:
        return {"status": "error", "sent": [], "skipped": [], "errors": ["Title not found in this library group"]}
    item_key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    title, year = copies[0].get("title") or "", copies[0].get("year")
    creator = s.get("creator") or ""
    hand: Set[Tuple[int, int]] = set()
    if reset and is_tv and TITLE_CARD in pieces and item_key:
        from . import title_cards as _tc
        hand = {_tc.split_index(r["season_index"]) for r in list_for_item(gid, media_type, item_key)
                if r["piece"] == TITLE_CARD and r["status"] == "following"
                and (r.get("status_reason") or "") == BY_HAND}
        if hand:
            skip_cards = set(skip_cards or ()) | hand
    stopped_art: Set[str] = set()
    n_stopped = 0
    if keep_stopped and not reset and item_key:
        from . import mediux_gaps as _mg
        from . import title_cards as _tc
        rows = [r for r in list_for_item(gid, media_type, item_key) if _mg.stopped_by_hand(r)]
        st_seasons = {int(r["season_index"]) for r in rows if r["piece"] == "poster"}
        st_cards = {_tc.split_index(int(r["season_index"])) for r in rows if r["piece"] == TITLE_CARD}
        stopped_art = {r["piece"] for r in rows if r["piece"] not in ("poster", TITLE_CARD)}
        in_set = ({-1} if s.get("poster") else set()) | {int(n) for n in (s.get("season_posters") or {})}
        set_cards = {(int(n), int(e)) for n, eps in (s.get("title_cards") or {}).items() for e in (eps or {})}
        n_stopped = (len(st_seasons & in_set) + len(st_cards & set_cards)
                     + len({p for p in stopped_art if s.get(p)}))
        if st_seasons:
            skip_seasons = set(skip_seasons or ()) | st_seasons
        if st_cards:
            skip_cards = set(skip_cards or ()) | st_cards

    for piece in dict.fromkeys(pieces):
        if piece == TITLE_CARD:
            if not is_tv:
                skipped.append({"piece": piece, "reason": "Title cards are for shows"})
                continue
            if not s.get("title_cards"):
                skipped.append({"piece": piece, "reason": "Not in this set"})
                continue
            from . import title_cards
            # card_overlays (pr-116 edits): a title card preset's overlays on the
            # creator's cards, "" for none, None for the show's own choice.
            only = None
            if skip_cards:
                only = {(int(n), int(e)) for n, eps in (s.get("title_cards") or {}).items()
                        for e in (eps or {})} - set(skip_cards)
            n_cards = len(only) if only is not None else sum(len(eps or {}) for eps in (s.get("title_cards") or {}).values())
            _step(f"Sending {n_cards} title card{'s' if n_cards != 1 else ''}")
            tc = title_cards.import_cards(server_id, library_id, int(tmdb_id), tvdb_id, set_id, set_entry=s,
                                          **({"only": only} if only is not None else {}),
                                          **({"card_overlays": card_overlays} if card_overlays is not None else {}))
            if tc["sent"]:
                sent.append(TITLE_CARD)
            elif not tc["errors"]:
                skipped.append({"piece": piece, "reason": "None of the set's episodes are on your servers"})
            errors.extend(f"title cards: {e}" for e in tc["errors"][:5])
            continue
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
            had = bool(entries)
            for i in skip_seasons or ():
                entries.pop(int(i), None)
            if had and not entries:
                skipped.append({"piece": piece, "reason": "Left as it is"})
                continue
            if not entries:
                skipped.append({"piece": piece, "reason": "Not in this set"})
                continue
            n_seasons = sum(1 for k in entries if k != -1)
            _step(("Sending the poster" if -1 in entries else "Sending")
                  + (f"{' and ' if -1 in entries else ' '}{n_seasons} season poster{'s' if n_seasons != 1 else ''}"
                     if n_seasons else ""))
            _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator,
                            with_overlays, title, year, sent, errors, overlay_preset=overlay_preset)
            continue
        entry = s.get(piece)
        if not entry:
            skipped.append({"piece": piece, "reason": "Not in this set"})
            continue
        if piece in stopped_art:
            skipped.append({"piece": piece, "reason": "Left as it is (you stopped it by hand)"})
            continue
        _step(f"Sending the {STEP_NAMES.get(piece, piece)}")
        _import_art(gid, media_type, item_key, copies, piece, entry, set_id, creator, title,
                    sent, skipped, errors)

    from_others: List[str] = []
    filled_set = s
    if others:
        _step("Looking at your other creators' sets for missing pieces")
        filled_set = _from_others(server_id, library_id, media_type, tmdb_id, tvdb_id, gid, item_key, copies, s,
                                  others, pieces, seasons, with_overlays, overlay_preset, card_overlays, title, year,
                                  sent, skipped, errors, skip_seasons, skip_cards, stopped_art, reset,
                                  replace_unranked, from_others)

    gaps: Dict[str, List[str]] = {"filled": [], "kept": [], "replaced": [], "reset": []}
    if fill_gaps is not None:
        _step("Filling pieces the set doesn't have")
        from . import mediux_gaps
        g = mediux_gaps.fill(server_id, library_id, media_type, int(tmdb_id), tvdb_id, filled_set, list(pieces),
                             fill_gaps,
                             seasons=seasons, wait=wait_missing, replace_unranked=replace_unranked,
                             new_only=fill_new_only, reset=reset)
        gaps = {"filled": g["filled"], "kept": g["kept"], "replaced": g.get("replaced") or [],
                "reset": g.get("reset") or []}
        errors.extend(g["errors"])
    if hand:
        gaps["kept"].append(f"{len(hand)} title card{'s' if len(hand) != 1 else ''}: kept (picked by hand)")
    if n_stopped:
        from . import mediux_gaps as _mg2
        gaps["kept"].append(f"{n_stopped} piece{'s' if n_stopped != 1 else ''} from this set: {_mg2.STOPPED_LINE}")

    # A piece now sent from a set replaces any wait for it.
    for piece in sent:
        _clear_wanted(gid, media_type, item_key, piece)
    if sent and item_key:
        from . import mediux_noset
        mediux_noset.remove(gid, media_type, item_key)  # no longer waiting for a set
    waiting: List[str] = []
    if wait_missing and item_key:
        for x in list(skipped):
            if x["reason"] == "Not in this set" and (x["piece"] in PIECES or (x["piece"] == TITLE_CARD and is_tv)):
                _set_wanted(gid, media_type, item_key, x["piece"], set_id, creator, server_id, library_id,
                            tvdb_id, with_overlays, overlay_preset, title)
                waiting.append(x["piece"])
                skipped.remove(x)
    status = "error" if not sent and not waiting and not gaps["filled"] else ("partial" if errors else "ok")
    if sent or waiting:
        schedule_check()
    if waiting:
        logger.info("[MEDIUX_FOLLOW] Waiting for %s from %s's set %s for %s", waiting, creator or "?", set_id,
                    title or item_key)
    logger.info("[MEDIUX_FOLLOW] Imported set %s by %s for %s: sent %s, skipped %s, %d error(s)",
                set_id, creator or "?", title or item_key, sent or "nothing",
                [x["piece"] for x in skipped] or "nothing", len(errors))
    # v1.9.150: say what went wrong, not just how many (Widow's Bay: "3 error(s)").
    # v2.2.0-beta.15: the reason first and the show last, so the Logs page's
    # Problems list groups the same reason on different shows as one kind.
    for err in errors[:5]:
        logger.warning("[MEDIUX_FOLLOW] Import problem: %s (for %s)", str(err)[:300], title or item_key)
    if len(errors) > 5:
        logger.info("[MEDIUX_FOLLOW] Import problems: %d more for %s", len(errors) - 5, title or item_key)
    return {"status": status, "sent": sent, "skipped": skipped, "errors": errors, "waiting": waiting,
            "filled": gaps["filled"], "kept": gaps["kept"], "replaced": gaps["replaced"], "reset": gaps["reset"],
            "others": from_others}


def _from_others(server_id, library_id, media_type, tmdb_id, tvdb_id, gid, item_key, copies, s, others, pieces,
                 seasons, with_overlays, overlay_preset, card_overlays, title, year, sent, skipped, errors,
                 skip_seasons, skip_cards, stopped_art, reset, replace_unranked, lines) -> Dict[str, Any]:
    """Pieces the set `s` lacks, from your other ranked creators' sets (best
    first), each followed to the set it came from (pr-116 edits). Only gaps
    the fill would also take: not following another set (unless a start over
    or the replace option frees it), not stopped by hand. Returns `s` with
    what was sent added, so the fill that follows sees no gap there."""
    from . import mediux_gaps, title_cards
    is_tv = media_type == "tv"
    merged: Dict[str, Any] = dict(s)
    merged["season_posters"] = dict(s.get("season_posters") or {})
    merged["title_cards"] = {k: dict(v or {}) for k, v in (s.get("title_cards") or {}).items()}
    following = {(r["piece"], int(r["season_index"])): r for r in list_for_item(gid, media_type, item_key)
                 if r["status"] == "following"}
    if reset:
        free = mediux_gaps.resettable(following, s.get("set_id"))
    else:
        free = mediux_gaps.replaceable(following, s.get("set_id")) if replace_unranked else {}
    taken = {k for k in following if k not in free}

    def label(creator: str) -> str:
        return creator or "a creator"

    if "poster" in pieces:
        gaps = [i for i in mediux_gaps._poster_gaps(s, is_tv and seasons, copies, {"errors": errors})
                if i not in set(skip_seasons or ()) and ("poster", i) not in taken]
        for o in others:
            if not gaps:
                break
            entries: Dict[int, Dict[str, Any]] = {}
            keys: Dict[int, Any] = {}
            sp = o.get("season_posters") or {}
            for i in gaps:
                if i < 0 and o.get("poster"):
                    entries[i] = o["poster"]
                elif i >= 0:
                    k = next((k for k in sp if str(k) == str(i) and sp[k]), None)
                    if k is not None:
                        entries[i], keys[i] = sp[k], k
            if not entries:
                continue
            done: Set[int] = set()
            _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, str(o.get("set_id")),
                            o.get("creator") or "", with_overlays, title, year, sent, errors,
                            set_mode="poster" not in sent, overlay_preset=overlay_preset, done_out=done)
            for i in done:
                if i < 0:
                    merged["poster"] = entries[i]
                else:
                    merged["season_posters"][keys[i]] = entries[i]
            if done:
                lines.append(f"{mediux_gaps._labels(sorted(done))} from {label(o.get('creator') or '')}")
                gaps = [i for i in gaps if i not in done]
        if "poster" in sent:
            skipped[:] = [x for x in skipped if not (x["piece"] == "poster" and x["reason"] == "Not in this set")]

    for piece in [p for p in dict.fromkeys(pieces) if p in PIECES and p != "poster"]:
        if s.get(piece) or piece in stopped_art or (piece, -1) in taken:
            continue
        for o in others:
            entry = o.get(piece)
            if not entry:
                continue
            got: List[Dict[str, str]] = []
            if _import_art(gid, media_type, item_key, copies, piece, entry, str(o.get("set_id")),
                           o.get("creator") or "", title, sent, got, errors):
                merged[piece] = entry
                lines.append(f"{piece.replace('_', ' ')} from {label(o.get('creator') or '')}")
                skipped[:] = [x for x in skipped if not (x["piece"] == piece and x["reason"] == "Not in this set")]
                break

    if is_tv and TITLE_CARD in pieces:
        have = {(int(n), int(e)) for n, eps in (s.get("title_cards") or {}).items() for e in (eps or {})}
        held = {title_cards.split_index(i) for (p, i) in taken if p == TITLE_CARD}
        skip = have | set(skip_cards or ()) | held
        for o in others:
            cards = {(int(n), int(e)): (n, e, c) for n, eps in (o.get("title_cards") or {}).items()
                     for e, c in (eps or {}).items()}
            only = set(cards) - skip
            if not only:
                continue
            tc = title_cards.import_cards(server_id, library_id, int(tmdb_id), tvdb_id, str(o.get("set_id")),
                                          set_entry=o, only=only,
                                          **({"card_overlays": card_overlays} if card_overlays is not None else {}))
            errors.extend(f"title cards: {e}" for e in (tc.get("errors") or [])[:5])
            got = {(int(a), int(b)) for a, b in tc.get("pairs") or []}
            for p in got:
                n, e, c = cards[p]
                merged["title_cards"].setdefault(n, {})[e] = c
            if got:
                skip |= got
                if TITLE_CARD not in sent:
                    sent.append(TITLE_CARD)
                lines.append(f"{len(got)} title card{'s' if len(got) != 1 else ''} from "
                             f"{label(o.get('creator') or '')}")
        if TITLE_CARD in sent:
            skipped[:] = [x for x in skipped if not (x["piece"] == TITLE_CARD and x["reason"] in
                                                     ("Not in this set",
                                                      "None of the set's episodes are on your servers"))]
    return merged


def refollow(server_id: str, library_id: str, media_type: str, tmdb_id: Optional[int],
             tvdb_id: Optional[int], piece: str, season_index: int = -1) -> Dict[str, Any]:
    """Follow one stopped piece again (v1.9.120): a season poster, the
    show/movie poster or a logo/backdrop/square art/thumb. Sends that one
    piece from the set it followed before and follows it again; nothing else
    of the title is sent. Returns {status: ok|error, sent, errors}. Never raises."""
    from . import custom_posters
    out: Dict[str, Any] = {"status": "error", "sent": [], "errors": []}
    try:
        if piece not in PIECES:
            out["errors"].append("Only posters, logos, backdrops, square art and thumbs can be followed again here")
            return out
        season_index = int(season_index if season_index is not None else -1)
        if piece != "poster" and season_index != -1:
            out["errors"].append("Only posters have seasons")
            return out
        gid, copies = _copies(server_id, library_id, media_type, tmdb_id, tvdb_id)
        if not copies:
            out["errors"].append("Title not found in this library group")
            return out
        item_key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        row = next((r for r in list_for_item(gid, media_type, item_key)
                    if r["piece"] == piece and int(r["season_index"]) == season_index), None)
        what = "this poster" if piece == "poster" and season_index < 0 else (
            ("specials" if season_index == 0 else f"season {season_index}") if piece == "poster"
            else piece.replace("_", " "))
        if not row or not row.get("set_id"):
            out["errors"].append(f"Nothing to follow again: {what} never came from a MediUX set")
            return out
        if row["status"] == "following":
            out["status"] = "ok"
            return out
        try:
            s = _find_set(media_type, tmdb_id, row["set_id"])
        except Exception as e:
            out["errors"].append(f"MediUX: {e}")
            return out
        if not s:
            out["errors"].append(f"{row.get('creator') or 'The creator'}'s set isn't on MediUX any more")
            return out
        creator = s.get("creator") or row.get("creator") or ""
        title, year = copies[0].get("title") or "", copies[0].get("year")
        sent: List[str] = []
        errors: List[str] = []
        if piece == "poster":
            if season_index < 0:
                entry = s.get("poster")
            else:
                sp = s.get("season_posters") or {}
                entry = sp.get(season_index) or sp.get(str(season_index))
            if not entry:
                out["errors"].append(f"{creator or 'The creator'}'s set no longer has {what}")
                return out
            # set_mode False: the title's poster mode stays as it is (the set's
            # other pieces already follow under it), and with overlays the
            # preset last drawn on the title is used, as on a follow update.
            _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, {season_index: entry},
                            str(row["set_id"]), creator, bool(row.get("with_overlays")), title, year,
                            sent, errors, set_mode=False)
        else:
            entry = s.get(piece)
            if not entry:
                out["errors"].append(f"{creator or 'The creator'}'s set no longer has a {what}")
                return out
            skipped: List[Dict[str, str]] = []
            _import_art(gid, media_type, item_key, copies, piece, entry, str(row["set_id"]), creator, title,
                        sent, skipped, errors)
            errors.extend(x["reason"] for x in skipped)
        out["sent"], out["errors"] = sent, errors
        out["status"] = "ok" if sent else "error"
        if sent:
            schedule_check()
            logger.info("[MEDIUX_FOLLOW] Following %s of %s again (%s's set %s)", what, title or item_key,
                        creator or "?", row["set_id"])
        elif not errors:
            out["errors"].append(f"Couldn't send {what} to any server")
    except Exception as e:
        logger.warning("[MEDIUX_FOLLOW] Follow again failed: %s", e)
        out["errors"].append(str(e))
    return out


def add_overlays(server_id: str, library_id: str, media_type: str, tmdb_id: Optional[int],
                 tvdb_id: Optional[int]) -> Dict[str, Any]:
    """The List view's Fix (v2.2.0) for a set imported without overlays: send
    the followed posters (show/movie and seasons) again from their sets with
    the library's overlays, and keep following them, now with overlays. The
    plan becomes "Server's poster + overlays", set by "fix". Returns
    {status: ok|error, sent, errors}. Never raises."""
    from . import custom_posters
    out: Dict[str, Any] = {"status": "error", "sent": [], "errors": []}
    try:
        gid, copies = _copies(server_id, library_id, media_type, tmdb_id, tvdb_id)
        if not copies:
            out["errors"].append("Title not found in this library group")
            return out
        item_key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        rows = [r for r in list_for_item(gid, media_type, item_key)
                if r["piece"] == "poster" and r["status"] == "following" and not r.get("with_overlays")
                and r.get("set_id")]
        if not rows:
            out["errors"].append("No followed poster without overlays")
            return out
        title, year = copies[0].get("title") or "", copies[0].get("year")
        by_set: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            by_set.setdefault(str(r["set_id"]), []).append(r)
        for set_id, set_rows in by_set.items():
            try:
                s = _find_set(media_type, tmdb_id, set_id)
            except Exception as e:
                out["errors"].append(f"MediUX: {e}")
                continue
            if not s:
                out["errors"].append(f"{set_rows[0].get('creator') or 'The creator'}'s set isn't on MediUX any more")
                continue
            entries: Dict[int, Dict[str, Any]] = {}
            for r in set_rows:
                idx = int(r["season_index"])
                if idx < 0:
                    e = s.get("poster")
                else:
                    sp = s.get("season_posters") or {}
                    e = sp.get(idx) or sp.get(str(idx))
                if e:
                    entries[idx] = e
            if not entries:
                continue
            from . import overlay_only
            from .mediux_first import library_overlay
            c0 = copies[0]
            ov = (library_overlay(c0["server_id"], c0.get("library_id"), media_type)
                  or overlay_only.overlay_design_preset(c0["server_id"], c0.get("library_id"), media_type))
            # set_mode False: the plan changes only once the overlays are on (below).
            _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id,
                            s.get("creator") or set_rows[0].get("creator") or "", True, title, year,
                            out["sent"], out["errors"], set_mode=False, overlay_preset=ov)
        if follows_with_overlays(gid, media_type, item_key):
            from . import poster_mode
            poster_mode.set_manual(gid, media_type, [{"tmdb_id": tmdb_id, "tvdb_id": tvdb_id}], "overlay_only",
                                   set_by="fix")
        out["status"] = "ok" if out["sent"] else "error"
        if out["sent"]:
            logger.info("[MEDIUX_FOLLOW] %s: overlays added to its followed set's posters", title or item_key)
    except Exception as e:
        logger.warning("[MEDIUX_FOLLOW] Adding overlays failed: %s", e)
        out["errors"].append(str(e))
    return out


def _each_copy(copies, fn) -> List[Any]:
    """fn(copy) for every copy, one server at a time per server but the
    servers side by side (v1.9.42: a set's 9 MB backdrop to three servers
    took 17 s one after another). Copies on the same server stay in order."""
    by_server: Dict[str, List[Dict[str, Any]]] = {}
    for c in copies:
        by_server.setdefault(str(c.get("server_id")), []).append(c)
    if len(by_server) < 2:
        return [fn(c) for c in copies]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(4, len(by_server))) as ex:
        groups = list(ex.map(lambda cs: [fn(c) for c in cs], by_server.values()))
    return [r for g in groups for r in g]


def _import_art(gid, media_type, item_key, copies, piece, entry, set_id, creator, title,
                sent, skipped, errors) -> bool:
    """Send a logo/backdrop/square art/thumb to every copy that can take it,
    then follow it. True when at least one copy got it."""
    from . import custom_posters
    able = [c for c in copies if _server_type(c["server_id"]) in _PIECE_SERVERS[piece]]
    if not able:
        skipped.append({"piece": piece, "reason": _ONLY_REASON.get(piece, "No server here can take it")})
        return False
    try:
        data = (custom_posters.download if piece == "logo" else custom_posters.mediux_send)(entry["url"])
    except Exception as e:
        errors.append(f"{piece}: {e}")
        return False
    def one(c):
        try:
            _send_art(c, piece, data)
            return True
        except Exception as e:
            errors.append(f"{piece} on {c['server_id']}: {getattr(e, 'detail', e)}")
            return False
    ok = any(_each_copy(able, one))
    if ok:
        follow(gid, media_type, item_key, piece, -1, set_id, creator, entry.get("image_id"), False, title)
        sent.append(piece)
    return ok


def _send_bare(copies, bare, images, is_tv, title, year, errors) -> bool:
    """v2.2.0-beta.15: a poster the overlay preset draws nothing on (often the
    season posters, when the preset only has show overlays) goes out as the
    set made it. Before, it was skipped and logged as an error ("preset has
    no overlays") on every server, so those posters never arrived.
    Returns True when at least one went out; real failures go to `errors`."""
    from . import custom_posters
    want: Dict[Tuple[str, str], List[int]] = {}
    for r in bare:
        idx = -1 if r.get("season_index") is None else int(r["season_index"])
        if idx in images:
            want.setdefault((str(r.get("server_id")), str(r.get("copy_rating_key") or "")), []).append(idx)
    known = {(str(c.get("server_id")), str(c.get("rating_key"))) for c in copies}
    for sid, rk in want:
        if (sid, rk) not in known:
            errors.append(f"poster on {sid}: couldn't send it without overlays (not one of this title's copies)")
    n_sent = 0
    lock = threading.Lock()

    def one(c):
        nonlocal n_sent
        sid = str(c.get("server_id"))
        idxs = want.get((sid, str(c.get("rating_key")))) or []
        if not idxs:
            return
        season_keys: Dict[int, str] = {}
        if any(i >= 0 for i in idxs):
            try:
                season_keys = custom_posters._season_keys(c)
            except Exception as ex:
                errors.append(f"seasons on {sid}: {ex}")
        for idx in idxs:
            try:
                if idx < 0:
                    custom_posters._upload_as_is(c, is_tv, None, images[idx], title, year, source=SOURCE)
                elif idx in season_keys:
                    custom_posters._upload_as_is({**c, "rating_key": season_keys[idx]}, True, idx, images[idx],
                                                 title, year, source=SOURCE)
                else:
                    continue
                with lock:
                    n_sent += 1
            except Exception as ex:
                errors.append(f"{'poster' if idx < 0 else f'season {idx}'} on {sid}: {getattr(ex, 'detail', ex)}")

    _each_copy(copies, one)
    if n_sent:
        logger.info("[MEDIUX_FOLLOW] %s: the overlay design has nothing to draw on %d poster(s), "
                    "so they went out as the set made them", title or "?", n_sent)
    return n_sent > 0


def _import_posters(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator,
                    with_overlays, title, year, sent, errors, set_mode: bool = True,
                    overlay_preset: Optional[Dict[str, str]] = None, done_out: Optional[Set[int]] = None,
                    set_by: str = "import") -> None:
    """Send the show/movie poster (-1) and season posters in `entries`, then
    follow each one that went out. `set_mode` False (the follow job) leaves
    the title's poster mode as the user has it.

    With overlays, the preset is (v1.9.14): `overlay_preset` when the user
    picked one ({template_id, preset_id}); on a follow update, the preset last
    drawn on the title (overlay_only.resolve_preset, so an import's choice
    sticks); otherwise the library's auto-generate preset, as before."""
    from . import custom_posters, poster_mode
    is_tv = media_type == "tv"
    images: Dict[int, bytes] = {}
    for idx, e in entries.items():
        try:
            images[idx] = (custom_posters.download if with_overlays else custom_posters.mediux_send)(e["url"])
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
        if set_mode:
            poster_mode.set_manual(gid, media_type, ids, "overlay_only", set_by=set_by)
        c0 = copies[0]
        if overlay_preset and overlay_preset.get("preset_id"):
            cfg = dict(overlay_preset)
        elif not set_mode:
            state = db.get_overlay_state(c0["server_id"], c0["rating_key"], None) or {}
            cfg = overlay_only.resolve_preset(state, media_type, tmdb_id, c0["server_id"], c0.get("library_id")) or {}
        else:
            from .mediux_first import library_overlay
            cfg = (library_overlay(c0["server_id"], c0.get("library_id"), media_type)
                   or overlay_only.overlay_design_preset(c0["server_id"], c0.get("library_id"), media_type) or {})
        res = overlay_only.apply_for_title(
            c0["server_id"], c0["rating_key"], c0.get("library_id"), is_tv,
            cfg.get("template_id") or "uniformlogo", cfg.get("preset_id"), SOURCE,
            include_series=-1 in images, include_seasons=any(k >= 0 for k in images),
            affected_seasons=[k for k in images if k >= 0] or None,
            tmdb_id=tmdb_id, tvdb_id=tvdb_id, title_hint=title, year_hint=year)
        ok = False
        bare: List[Dict[str, Any]] = []
        for r in res.get("results", []):
            if r.get("status") == "ok":
                ok = True
            elif r.get("reason") == overlay_only.NO_OVERLAYS:
                bare.append(r)
            elif r.get("reason"):
                errors.append(f"poster on {r.get('server_id')}: {r.get('reason')}")
        if bare:  # nothing is drawn on these, so the smaller copy will do (when Settings asks for it)
            wanted = {-1 if r.get("season_index") is None else int(r["season_index"]) for r in bare}
            images = {i: (custom_posters.optimized(entries[i]["url"]) or d) if i in wanted else d
                      for i, d in images.items()}
        if bare and _send_bare(copies, bare, images, is_tv, title, year, errors):
            ok = True
        if ok:
            done = set(images)
    else:
        if set_mode:
            poster_mode.set_manual(gid, media_type, ids, "leave_alone", set_by=set_by)
        def one(c):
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
        _each_copy(copies, one)
    for idx in sorted(done):
        follow(gid, media_type, item_key, "poster", idx, set_id, creator, entries[idx].get("image_id"),
               with_overlays, title)
    if done_out is not None:
        done_out |= set(done)
    if done and "poster" not in sent:
        sent.append("poster")


def change_reason(sent: List[str], poster_idx, art_pieces: List[str], card_pairs, added_keys,
                  creator: str) -> str:
    """Why a followed title got new art (v1.9.81), for the notification:
    "Season 2 poster added; poster updated in jdoe's set"."""
    added: List[str] = []
    updated: List[str] = []
    if "poster" in sent:
        for i in sorted(poster_idx):
            label = "poster" if i < 0 else f"Season {i} poster"
            (added if ("poster", i) in added_keys else updated).append(label)
    for piece in art_pieces:
        if piece in sent:
            updated.append(piece.replace("_", " "))
    if TITLE_CARD in sent and card_pairs:
        new = sorted(p for p in card_pairs if (TITLE_CARD, p[0], p[1]) in added_keys)
        old = sorted(p for p in card_pairs if (TITLE_CARD, p[0], p[1]) not in added_keys)
        def cards(ps):
            shown = ", ".join(f"S{a:02d}E{b:02d}" for a, b in ps[:4]) + (f" and {len(ps) - 4} more" if len(ps) > 4 else "")
            return f"title card{'s' if len(ps) != 1 else ''} {shown}"
        if new:
            added.append(cards(new))
        if old:
            updated.append(cards(old))
    parts = ([f"{', '.join(added)} added"] if added else []) + ([f"{', '.join(updated)} updated"] if updated else [])
    if creator:
        from .mediux_ranking import creator_label
        where = f" in the set by {creator_label(creator) or creator}"
    else:
        where = " in the set"
    return ("; ".join(parts) or "new art") + where


# --------------------------------------------------------------------------
# Manual changes stop following
# --------------------------------------------------------------------------

# History sources that mean the user changed the piece by hand.
MANUAL_SOURCES = frozenset({"manual", "batch", "poster_import"})
# Automatic sources: never stop following. Anything else is treated the same
# way and logged once, so a new source can be sorted into one of these lists.
AUTOMATIC_SOURCES = frozenset({
    "webhook", "auto_generate", "overlay_refresh", "media_mirror", "resend", "drift_putback",
    "first_run", SOURCE, "rendered", "library", "pinned", "scheduled", "mediux_first",
})
# Actions that didn't change the image on the server.
# title_cards_sent: one History line per import (v1.9.64); the cards follow
# (or not) by how they were sent, never by this line.
_NO_CHANGE_ACTIONS = frozenset({"saved_local", "failed", "title_cards_sent"})
_logged_unknown: set = set()


def _season_from_title(title: Optional[str]) -> Optional[int]:
    """The season number from a History title's " - Season N" / " - Specials"
    suffix (the convention every season send uses), else None."""
    import re
    t = str(title or "")
    if t.endswith(" - Specials"):
        return 0
    m = re.search(r" - Season (\d+)$", t)
    return int(m.group(1)) if m else None


def on_history(rating_key: str, server_id: str, action: str, source: str, piece: str = "poster",
               title: Optional[str] = None, library_id: Optional[str] = None,
               status: str = "success", season_index: Optional[int] = None) -> None:
    """Called by record_poster_history(): a successful manual send of a piece
    stops following that piece (that season only, for a season poster).
    `season_index`, when known, wins over reading it from the title.
    Never raises."""
    try:
        if source not in MANUAL_SOURCES:
            if source not in AUTOMATIC_SOURCES and source not in _logged_unknown:
                _logged_unknown.add(source)
                logger.info("[MEDIUX_FOLLOW] History source %r is not known; treating it as automatic "
                            "(following is kept)", source)
            return
        if status != "success" or action in _NO_CHANGE_ACTIONS:
            return
        ensure_tables()
        from . import mediux_first
        with db.get_db() as conn:
            if not conn.execute("SELECT 1 FROM mediux_follows WHERE status='following' LIMIT 1").fetchone() \
                    and not mediux_first.any_titles():
                return
            season_row = conn.execute("SELECT show_rating_key FROM season_media_info WHERE rating_key=?",
                                      (str(rating_key),)).fetchone()
        key, season = str(rating_key), -1
        if season_row and season_row[0]:
            key = str(season_row[0])
            season = _season_from_title(title)
        if season_index is not None:
            season = int(season_index)
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(key)
        if not tmdb_id and not tvdb_id:
            return
        with db.get_db() as conn:
            is_tv = conn.execute("SELECT 1 FROM tv_cache WHERE rating_key=?", (key,)).fetchone() is not None
        media_type = "tv" if is_tv else "movie"
        from . import custom_posters, poster_mode
        item_key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        lib = (db.get_library_id_for_rating_key(key) if season_row else None) or library_id \
            or db.get_library_id_for_rating_key(key)
        if not item_key or not lib:
            return
        gid = poster_mode.group_id_for(server_id or "plex-1", str(lib), media_type)
        if piece == "poster" and season is not None:
            mediux_first.on_manual(gid, media_type, item_key, season)  # a template-filled poster too
        if piece == "poster" and season == -1:
            from . import mediux_noset
            mediux_noset.remove(gid, media_type, item_key)  # changed by hand: stop looking for a set
        if season is None:
            # A season we couldn't place: stop following every season (never
            # the show poster), rather than overwrite the user's change later.
            for r in list_for_item(gid, media_type, item_key):
                if r["piece"] == piece and r["season_index"] >= 0:
                    drop(gid, media_type, item_key, piece, r["season_index"])
            return
        drop(gid, media_type, item_key, piece, season)
    except Exception as e:
        logger.debug("[MEDIUX_FOLLOW] on_history failed for %s: %s", rating_key, e)


def on_manual_send(rating_key: str, server_id: Optional[str], piece: str,
                   library_id: Optional[str] = None, season_index: Optional[int] = None,
                   source: str = "manual") -> None:
    """For send paths that write no History (logo, backdrop, square art and
    thumb sends): the user changed this piece by hand. Never raises."""
    on_history(str(rating_key), server_id or "plex-1", "sent", source, piece,
               library_id=library_id, season_index=season_index)


# --------------------------------------------------------------------------
# Scheduled check
# --------------------------------------------------------------------------

_MAX_FEED_DAYS = 14
_FULL_CHECK_GAP = 1.0  # seconds between titles on a full check
_MAX_HOLD_WAIT = 300  # longest 429 Retry-After the check waits out before stopping for the night


def _ensure_state(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS mediux_follow_state (key TEXT PRIMARY KEY, value TEXT)")


def _get_state(key: str) -> Optional[str]:
    with db.get_db() as conn:
        _ensure_state(conn)
        r = conn.execute("SELECT value FROM mediux_follow_state WHERE key=?", (key,)).fetchone()
    return r[0] if r else None


def _set_state(key: str, value: str) -> None:
    with db.get_db() as conn:
        _ensure_state(conn)
        conn.execute("INSERT OR REPLACE INTO mediux_follow_state (key, value) VALUES (?,?)", (key, value))
        conn.commit()



def schedule_minute() -> int:
    """The minute past the hour the checks start (daily 04:MM, Sundays
    05:MM). Picked at random once per install and kept, never 0, 15, 30 or 45:
    MediUX asked tools not to all sync at the same moment."""
    try:
        v = int(_get_state("schedule_minute") or -1)
        if 1 <= v <= 59 and v % 15:
            return v
    except (TypeError, ValueError):
        pass
    import random
    v = random.choice([m for m in range(1, 60) if m % 15])
    try:
        _set_state("schedule_minute", str(v))
    except Exception:
        pass
    return v

def mark_gone(group_id: str, media_type: str, item_key: str, piece: str, season_index: int,
              reason: str = "Removed by the creator") -> None:
    """The creator removed this piece: stop following it, keep the last image."""
    ensure_tables()
    with db.get_db() as conn:
        conn.execute("UPDATE mediux_follows SET status='gone', status_reason=?, updated_at=? "
                     "WHERE group_id=? AND media_type=? AND item_key=? AND piece=? AND season_index=?",
                     (reason, _now(), group_id, media_type, item_key, piece, int(season_index)))
        conn.commit()


def any_following() -> bool:
    ensure_tables()
    with db.get_db() as conn:
        return conn.execute("SELECT 1 FROM mediux_follows WHERE status='following' LIMIT 1").fetchone() is not None \
            or conn.execute("SELECT 1 FROM mediux_follow_wanted LIMIT 1").fetchone() is not None


def _following_rows() -> List[Dict[str, Any]]:
    ensure_tables()
    with db.get_db() as conn:
        return _rows(conn.execute("SELECT %s FROM mediux_follows WHERE status='following' "
                                  "ORDER BY group_id, media_type, item_key" % ", ".join(_COLUMNS)))


def _member_for_group(group_id: str, media_type: str, tmdb_id: int):
    """A (server_id, library_id) in this group that has the title, or None."""
    from . import poster_mode
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    with db.get_db() as conn:
        rows = conn.execute(f"SELECT DISTINCT server_id, library_id FROM {table} WHERE tmdb_id=?",
                            (int(tmdb_id),)).fetchall()
    for r in rows:
        sid, lib = r["server_id"] or "plex-1", str(r["library_id"])
        if poster_mode.group_id_for(sid, lib, media_type) == group_id:
            return sid, lib
    return None


def _check_title(group_id: str, media_type: str, item_key: str, rows: List[Dict[str, Any]],
                 sets: List[Dict[str, Any]], result: Dict[str, Any]) -> None:
    """Compare one title's followed rows with its sets now on MediUX and send
    what changed. Never raises."""
    title = rows[0].get("title") or item_key
    try:
        tmdb_id = int(item_key.split(":", 1)[1])
        by_id = {str(x.get("set_id")): x for x in sets}
        changed_posters: Dict[str, Dict[int, Dict[str, Any]]] = {}
        changed_art: List[tuple] = []
        gone = False
        all_rows = {(r["piece"], r["season_index"]) for r in list_for_item(group_id, media_type, item_key)}
        changed_cards: Dict[str, set] = {}
        added_keys: set = set()  # pieces new to the set (not changed ones), for the notification's reason
        for r in rows:
            s = by_id.get(str(r["set_id"]))
            if r["piece"] == TITLE_CARD:
                sn, en = divmod(int(r["season_index"]), 1000)
                entry = (((s or {}).get("title_cards") or {}).get(sn) or {}).get(en)
                if not entry:
                    mark_gone(group_id, media_type, item_key, r["piece"], r["season_index"])
                    gone = True
                elif entry.get("image_id") != r["image_id"]:
                    changed_cards.setdefault(str(r["set_id"]), set()).add((sn, en))
                continue
            if r["piece"] == "poster" and r["season_index"] >= 0:
                entry = ((s or {}).get("season_posters") or {}).get(r["season_index"])
            else:
                entry = (s or {}).get(r["piece"])
            if not entry:
                mark_gone(group_id, media_type, item_key, r["piece"], r["season_index"])
                gone = True
                continue
            if entry.get("image_id") == r["image_id"]:
                continue
            if r["piece"] == "poster":
                changed_posters.setdefault(str(r["set_id"]), {})[r["season_index"]] = entry
            else:
                changed_art.append((r, entry))
        # MediUX first picks new seasons and episodes by creator rank itself
        # (mediux_first.refresh after this check), so it isn't done here too.
        from . import mediux_first
        managed = mediux_first.is_on(group_id, media_type, tmdb_id)
        # A season poster the creator added to a followed show set.
        if media_type == "tv" and not managed:
            for r in rows:
                if r["piece"] == "poster" and r["season_index"] == -1:
                    s = by_id.get(str(r["set_id"])) or {}
                    for n, e in (s.get("season_posters") or {}).items():
                        if ("poster", int(n)) not in all_rows:
                            changed_posters.setdefault(str(r["set_id"]), {})[int(n)] = e
                            added_keys.add(("poster", int(n)))
        # Title cards the creator added to a followed set (new episodes).
        if media_type == "tv" and not managed:
            for set_id in {str(r["set_id"]) for r in rows if r["piece"] == TITLE_CARD}:
                for sn, eps in ((by_id.get(set_id) or {}).get("title_cards") or {}).items():
                    for en in (eps or {}):
                        if (TITLE_CARD, int(sn) * 1000 + int(en)) not in all_rows:
                            changed_cards.setdefault(set_id, set()).add((int(sn), int(en)))
                            added_keys.add((TITLE_CARD, int(sn), int(en)))
        if gone:
            from .notify_lines import Line, library_name
            result["gone"].append(Line(title, library_name(group_id=group_id)))
        if not changed_posters and not changed_art and not changed_cards:
            return
        member = _member_for_group(group_id, media_type, tmdb_id)
        if not member:
            result["errors"].append(f"{title}: not in the library any more")
            return
        _gid, copies = _copies(member[0], member[1], media_type, tmdb_id, None)
        if not copies:
            result["errors"].append(f"{title}: not in the library any more")
            return
        sent: List[str] = []
        errors: List[str] = []
        skipped: List[Dict[str, str]] = []
        poster_row = next((r for r in rows if r["piece"] == "poster" and r["season_index"] == -1), None)
        with_overlays = bool(poster_row and poster_row["with_overlays"])
        for set_id, entries in changed_posters.items():
            creator = (by_id.get(set_id) or {}).get("creator") or ""
            tvdb_id = None
            if media_type == "tv":
                with db.get_db() as conn:
                    t = conn.execute("SELECT tvdb_id FROM tv_cache WHERE tmdb_id=? AND tvdb_id IS NOT NULL LIMIT 1",
                                     (tmdb_id,)).fetchone()
                tvdb_id = t[0] if t else None
            _import_posters(group_id, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator,
                            with_overlays, title, copies[0].get("year"), sent, errors, set_mode=False)
        for r, entry in changed_art:
            creator = (by_id.get(str(r["set_id"])) or {}).get("creator") or r.get("creator") or ""
            _import_art(group_id, media_type, item_key, copies, r["piece"], entry, r["set_id"], creator,
                        title, sent, skipped, errors)
        if changed_cards:
            from . import title_cards
            for set_id, pairs in changed_cards.items():
                tc = title_cards.import_cards(member[0], member[1], tmdb_id, None, set_id, only=pairs,
                                              set_entry=by_id.get(set_id))
                if tc["sent"]:
                    sent.append(TITLE_CARD)
                errors.extend(f"title cards: {e}" for e in tc["errors"][:5])
        if sent:
            creators = [(by_id.get(sid) or {}).get("creator") or "" for sid in
                        list(changed_posters) + [str(r["set_id"]) for r, _e in changed_art] + list(changed_cards)]
            from .notify_lines import Line, library_name
            result["updated"].append(Line(f"{title}: " + change_reason(
                sent, {i for e in changed_posters.values() for i in e},
                [r["piece"] for r, _e in changed_art],
                {p for ps in changed_cards.values() for p in ps}, added_keys,
                next((c for c in creators if c), "")),
                library_name(group_id=group_id, library_id=member[1], server_id=member[0])))
        result["errors"].extend(f"{title}: {e}" for e in errors)
    except Exception as e:
        logger.warning("[MEDIUX_FOLLOW] Check failed for %s: %s", title, e)
        result["errors"].append(f"{title}: {e}")


# --- New seasons of a followed show (v1.9.52) -----------------------------------

def has_followed_shows() -> bool:
    """True when a show poster is followed (its set's season posters go out
    as the seasons arrive)."""
    try:
        ensure_tables()
        with db.get_db() as conn:
            return conn.execute("SELECT 1 FROM mediux_follows WHERE media_type='tv' AND piece='poster' "
                                "AND season_index=-1 AND status='following' LIMIT 1").fetchone() is not None
    except Exception:
        return False


def _pending_seasons(tmdb_ids, ask_mediux: bool) -> List[Dict[str, Any]]:
    """[{group_id, tmdb_id, item_key, set_id, set, seasons, gaps, with_overlays, title}]
    for followed show posters whose set has season posters with no follow row
    yet (any status: a season changed by hand is left alone). `ask_mediux`
    False reads the local set cache only; True may ask MediUX (24 h cache).
    pr-116 edits: a show whose set had no show poster (only season rows
    follow it) counts too, and Batch Edit's filled or kept gaps (marked in
    set_fallbacks) take the set's poster once the creator adds it, the show
    poster included; `gaps` lists those indexes."""
    from . import mediux_client, mediux_first, set_fallbacks
    ensure_tables()
    with db.get_db() as conn:
        rows = _rows(conn.execute("SELECT %s FROM mediux_follows WHERE media_type='tv' AND piece='poster'"
                                  % ", ".join(_COLUMNS)))
    have: Dict[tuple, Set[int]] = {}
    shows: Dict[tuple, Dict[str, Any]] = {}
    stand_in: Dict[tuple, Dict[str, Any]] = {}
    for r in rows:
        k = (r["group_id"], r["item_key"])
        have.setdefault(k, set()).add(int(r["season_index"]))
        if r["status"] == "following" and r["set_id"]:
            if int(r["season_index"]) == -1:
                shows[k] = r
            else:
                stand_in.setdefault(k, r)
    for k, r in stand_in.items():
        if k not in shows and -1 not in have[k]:
            shows[k] = r  # the set had no show poster: its seasons stand for the show
    out: List[Dict[str, Any]] = []
    for (gid, item_key), r in shows.items():
        if not item_key.startswith("tmdb:"):
            continue
        tmdb_id = int(item_key.split(":", 1)[1])
        if tmdb_ids is not None and tmdb_id not in tmdb_ids:
            continue
        try:
            marked = set_fallbacks._made(gid, item_key, set_fallbacks.SEASON)
        except Exception:
            marked = set()
        if not any(i >= 0 for i in have[(gid, item_key)]) and not marked:
            continue  # imported without season posters: leave the seasons alone
        if int(r["season_index"]) != -1 and not marked:
            continue  # only season posters followed by hand: leave the rest alone
        if mediux_first.is_on(gid, "tv", tmdb_id):
            continue  # MediUX first picks each new season by creator rank
        sets = mediux_client.get_show_sets(tmdb_id) if ask_mediux else mediux_client.cached_show_sets(tmdb_id)
        s = next((x for x in sets or [] if str(x.get("set_id")) == str(r["set_id"])), None)
        if not s:
            continue
        seasons = {int(n): e for n, e in (s.get("season_posters") or {}).items()
                   if e and int(n) not in have[(gid, item_key)]}
        if s.get("poster") and -1 in marked and -1 not in have[(gid, item_key)]:
            seasons[-1] = s["poster"]
        if seasons:
            out.append({"group_id": gid, "tmdb_id": tmdb_id, "item_key": item_key, "set_id": str(r["set_id"]),
                        "set": s, "seasons": seasons, "gaps": sorted(i for i in seasons if i in marked),
                        "with_overlays": bool(r["with_overlays"]), "title": r.get("title") or item_key})
    return out


def send_new_seasons(tmdb_ids=None, ask_mediux: bool = False) -> Dict[str, Any]:
    """Send a followed show set's season posters for seasons that are on the
    servers now and weren't followed before (a new season arrived after the
    set had its poster). Seasons not on any server yet are counted in
    `missing` and tried again next time. Returns {sent, missing, updated,
    errors}. Never raises."""
    from . import custom_posters
    total: Dict[str, Any] = {"sent": 0, "missing": 0, "updated": [], "errors": []}
    try:
        pending = _pending_seasons(tmdb_ids, ask_mediux)
    except Exception as e:
        logger.warning("[MEDIUX_FOLLOW] New-season check failed: %s", e)
        total["errors"].append(str(e))
        return total
    for p in pending:
        try:
            member = _member_for_group(p["group_id"], "tv", p["tmdb_id"])
            if not member:
                continue
            _gid, copies = _copies(member[0], member[1], "tv", p["tmdb_id"], None)
            if not copies:
                continue
            on_server: Set[int] = set()
            for c in copies:
                try:
                    on_server |= set(custom_posters._season_keys(c))
                except Exception as ex:
                    total["errors"].append(f"{p['title']}: seasons on {c['server_id']}: {ex}")
            present = {i: e for i, e in p["seasons"].items() if i < 0 or i in on_server}
            total["missing"] += len(p["seasons"]) - len(present)
            if not present:
                continue
            with db.get_db() as conn:
                t = conn.execute("SELECT tvdb_id FROM tv_cache WHERE tmdb_id=? AND tvdb_id IS NOT NULL LIMIT 1",
                                 (p["tmdb_id"],)).fetchone()
            sent: List[str] = []
            errors: List[str] = []
            _import_posters(p["group_id"], "tv", p["tmdb_id"], t[0] if t else None, p["item_key"], copies, present,
                            p["set_id"], p["set"].get("creator") or "", p["with_overlays"], p["title"],
                            copies[0].get("year"), sent, errors, set_mode=False)
            now = {int(r["season_index"]) for r in list_for_item(p["group_id"], "tv", p["item_key"])
                   if r["piece"] == "poster" and r["status"] == "following"}
            done = sorted(i for i in present if i in now)
            total["sent"] += len(done)
            total["errors"].extend(f"{p['title']}: {e}" for e in errors[:3])
            if done:
                from .notify_lines import Line, library_name
                from .mediux_ranking import creator_label
                lib = library_name(group_id=p["group_id"], library_id=member[1], server_id=member[0])
                gaps = [i for i in done if i in (p.get("gaps") or [])]
                new = [i for i in done if i not in gaps]

                def _names(idxs):
                    return ", ".join("Poster" if i < 0 else "Specials" if i == 0 else f"Season {i}" for i in idxs)
                if new:
                    total["updated"].append(Line(f"{p['title']}: {_names(new)} poster sent, season added on your "
                                                 "server", lib))
                if gaps:
                    who = creator_label(p["set"].get("creator")) or "the creator"
                    total["updated"].append(Line(f"{p['title']}: {_names(gaps)} poster sent, just added to the "
                                                 f"set by {who}", lib))
                names = _names(done)
                logger.info("[MEDIUX_FOLLOW] %s: sent the set's %s poster(s) for the new season(s)", p["title"], names)
        except Exception as e:
            total["errors"].append(f"tmdb {p['tmdb_id']}: {e}")
    return total


check_running = False  # the activity tray shows it


# One check at a time: the daily job, the weekly full job and the Check now
# button each start run_check, and two at once would send the same changes twice.
_run_lock = threading.Lock()


def run_check(full: bool = False) -> Dict[str, Any]:
    """The follow check, then MediUX first's look for better-ranked creators
    (skipped when MediUX was down). Never raises. Returns at once with
    skipped_running when another check is already running."""
    if not _run_lock.acquire(blocking=False):
        logger.info("[MEDIUX_FOLLOW] A check is already running; skipping this one")
        return {"skipped_running": True}
    try:
        return _run_check_locked(full)
    finally:
        _run_lock.release()


def _run_check_locked(full: bool) -> Dict[str, Any]:
    global check_running
    check_running = True
    try:
        result = _run_follow_check(full)
    finally:
        check_running = False
    if not result.get("skipped_outage"):
        try:
            from . import mediux_first
            mediux_first.check_all(full)
        except Exception as e:
            logger.warning("[MEDIUX_FIRST] Daily check failed: %s", e)
        try:
            from . import mediux_noset
            if mediux_noset.any_waiting():
                ns = mediux_noset.check(full)
                if ns["updated"]:
                    from .api.notifications import send_mediux_follow_notification
                    send_mediux_follow_notification(ns["updated"], [], ns["errors"], full=full)
        except Exception as e:
            logger.warning("[MEDIUX_NOSET] Check failed: %s", e)
        try:
            from . import mediux_upgrade
            if mediux_upgrade.is_on():
                up = mediux_upgrade.check(full)
                if up["updated"]:
                    from .api.notifications import send_mediux_follow_notification
                    send_mediux_follow_notification(up["updated"], [], up["errors"], full=full)
        except Exception as e:
            logger.warning("[MEDIUX_UPGRADE] Check failed: %s", e)
        try:
            from . import mediux_boxset
            if mediux_boxset.any_followed():
                mediux_boxset.apply_new(refresh=True)  # sets the creator added, titles added since
        except Exception as e:
            logger.warning("[MEDIUX_BOXSET] Daily boxset check failed: %s", e)
    return result


def _run_follow_check(full: bool = False) -> Dict[str, Any]:
    """Send the changes MediUX creators made to followed sets.

    Daily: read the changed-sets feed from the last day read (at most 14
    days) and re-read only the followed sets in it. Full: re-read every
    followed set, at most one title a second. MediUX being down skips the
    run quietly: nothing is dropped, marked gone or announced. Never raises."""
    from datetime import date, timedelta
    from . import mediux_client
    result: Dict[str, Any] = {"checked": 0, "updated": [], "gone": [], "errors": [], "skipped_outage": False}
    try:
        rows = _following_rows()
        wanted = _wanted_rows()
        if not rows and not wanted:
            return result
        today = mediux_client._utc_today()  # the feed's days are UTC days
        followed = {str(r["set_id"]) for r in rows} | {str(w["set_id"]) for w in wanted}
        if full:
            targets = followed
        else:
            last = _get_state("last_feed_date")
            try:
                since = date.fromisoformat(last) if last else today - timedelta(days=1)
            except ValueError:
                since = today - timedelta(days=1)
            since = max(since, today - timedelta(days=_MAX_FEED_DAYS - 1))
            changed = mediux_client.changed_set_ids(since, today)
            if changed is None:
                result["skipped_outage"] = True
                return result
            targets = followed if mediux_client.FEED_INCOMPLETE in changed else followed & changed
        titles: Dict[tuple, List[Dict[str, Any]]] = {}
        for r in rows:
            if str(r["set_id"]) in targets and str(r["item_key"]).startswith("tmdb:"):
                titles.setdefault((r["group_id"], r["media_type"], r["item_key"]), []).append(r)
        fetched: Dict[tuple, List[Dict[str, Any]]] = {}
        for n, ((gid, mt, key), trows) in enumerate(titles.items()):
            tmdb_id = int(key.split(":", 1)[1])
            if (mt, tmdb_id) not in fetched:
                if full and fetched:
                    import time
                    time.sleep(_FULL_CHECK_GAP)
                sets = mediux_client.fetch_sets_now(mt, tmdb_id)
                if sets is None and 0 < mediux_client.held_seconds() <= _MAX_HOLD_WAIT:
                    # MediUX asked us to slow down: wait what it asked, then carry on
                    import time
                    time.sleep(mediux_client.held_seconds() + 0.5)
                    sets = mediux_client.fetch_sets_now(mt, tmdb_id)
                if sets is None:
                    # MediUX is down or paused: leave everything for next run.
                    result["skipped_outage"] = True
                    break
                fetched[(mt, tmdb_id)] = sets
            result["checked"] += 1
            _check_title(gid, mt, key, trows, fetched[(mt, tmdb_id)], result)
        if not result["skipped_outage"]:
            _check_wanted([w for w in wanted if str(w["set_id"]) in targets], fetched, full, result)
        if not result["skipped_outage"]:
            _set_state("last_feed_date", today.isoformat())
        logger.info("[MEDIUX_FOLLOW] %s check: %d title(s) checked, %d updated, %d gone, %d error(s)%s",
                    "Full" if full else "Daily", result["checked"], len(result["updated"]), len(result["gone"]),
                    len(result["errors"]), "; MediUX unavailable, trying again next run" if result["skipped_outage"] else "")
        if result["updated"] or result["gone"]:
            try:
                from .api.notifications import send_mediux_follow_notification
                send_mediux_follow_notification(result["updated"], result["gone"], result["errors"], full=full)
            except Exception as e:
                logger.debug("[MEDIUX_FOLLOW] Notification failed: %s", e)
    except Exception as e:
        logger.warning("[MEDIUX_FOLLOW] Check failed: %s", e)
        result["errors"].append(str(e))
    return result


def _check_wanted(wanted: List[Dict[str, Any]], fetched: Dict[tuple, Any], full: bool,
                  result: Dict[str, Any]) -> None:
    """Send each waited-for piece the creator has now added to the set; it is
    followed from then on. Never raises."""
    from . import mediux_client, mediux_first
    for w in wanted:
        try:
            key = str(w["item_key"])
            if not key.startswith("tmdb:"):
                continue
            mt, tmdb_id = w["media_type"], int(key.split(":", 1)[1])
            if mediux_first.is_on(w["group_id"], mt, tmdb_id):
                continue  # MediUX first picks pieces by creator rank itself
            if (mt, tmdb_id) not in fetched:
                if full and fetched:
                    import time
                    time.sleep(_FULL_CHECK_GAP)
                sets = mediux_client.fetch_sets_now(mt, tmdb_id)
                if sets is None:
                    result["skipped_outage"] = True
                    return
                fetched[(mt, tmdb_id)] = sets
            s = next((x for x in fetched[(mt, tmdb_id)] if str(x.get("set_id")) == str(w["set_id"])), None)
            title = w.get("title") or key
            from .notify_lines import Line, library_name
            lib = library_name(group_id=w["group_id"], library_id=w.get("library_id"), server_id=w.get("server_id"))
            if s is None:
                _clear_wanted(w["group_id"], mt, key, w["piece"])
                result["gone"].append(Line(title, lib))
                continue
            if not _has_piece(s, w["piece"]):
                continue
            ov = ({"template_id": w["overlay_template_id"], "preset_id": w["overlay_preset_id"]}
                  if w.get("overlay_template_id") and w.get("overlay_preset_id") else None)
            out = import_set(w["server_id"], w["library_id"], mt, tmdb_id, w.get("tvdb_id"), str(w["set_id"]),
                             [w["piece"]], bool(w.get("with_overlays")), **({"overlay_preset": ov} if ov else {}))
            if w["piece"] in out.get("sent", []):
                label = "title cards" if w["piece"] == TITLE_CARD else w["piece"].replace("_", " ")
                from .mediux_ranking import creator_label
                who = f"the set by {creator_label(w['creator'])}" if w.get("creator") else "the set"
                result["updated"].append(Line(f"{title}: {label}, just added to {who}", lib))
            result["errors"].extend(f"{title}: {e}" for e in out.get("errors", [])[:3])
        except Exception as e:
            result["errors"].append(f"{w.get('title') or w.get('item_key')}: {e}")


def schedule_check() -> bool:
    """(Re)register the daily and weekly follow checks when anything is
    followed, remove them when nothing is. Never raises."""
    try:
        from . import scheduler
        return scheduler.schedule_mediux_follow()
    except Exception as e:
        logger.debug("[MEDIUX_FOLLOW] Could not schedule the check: %s", e)
        return False


# --- Batch apply (Simposter v2 Phase 5b) -------------------------------------

def _has_piece(s: Dict[str, Any], p: str) -> bool:
    if p == TITLE_CARD:
        return bool(s.get("title_cards"))
    return bool(s.get(p) or (p == "poster" and s.get("season_posters")))


def pick_set(sets: List[Dict[str, Any]], creator: str = "", pieces: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """The set to apply for one title: the named creator's (case-insensitive),
    or with no creator the most popular set. With several sets by that
    creator, the most popular one that has a ticked piece wins."""
    want = (creator or "").strip().lower()
    pool = [s for s in sets if not want or (s.get("creator") or "").lower() == want]
    if pieces:
        has = [s for s in pool if any(_has_piece(s, p) for p in pieces)]
        pool = has or pool
    if not pool:
        return None
    return max(pool, key=lambda s: float(s.get("popularity") or 0))


def pick_ranked(sets: List[Dict[str, Any]], ranking: List[str], pieces: Optional[List[str]] = None,
                fallback_popular: bool = True) -> Optional[Dict[str, Any]]:
    """The set from the best-ranked creator (Settings → Artwork sources) that has a
    ticked piece; else, if allowed, the most popular set."""
    def has(s):
        return not pieces or any(_has_piece(s, p) for p in pieces)
    for name in ranking:
        mine = [x for x in sets if (x.get("creator") or "").strip().lower() == name and has(x)]
        if mine:
            return max(mine, key=lambda x: float(x.get("popularity") or 0))
    return pick_set(sets, "", pieces) if fallback_popular else None


def _following_creator(server_id: str, library_id: str, media_type: str, tmdb_id,
                       ranked_only: bool = False) -> Optional[str]:
    """The creator a title's poster (or any piece) follows now, or None.
    `ranked_only`: follows Batch Edit's replace option would replace (a
    creator not in the ranking) don't count."""
    from . import custom_posters, mediux_gaps
    gid, copies = _copies(server_id, library_id, media_type, tmdb_id, None)
    if not copies:
        return None
    rows = {(r["piece"], int(r["season_index"])): r
            for r in list_for_item(gid, media_type, custom_posters._item_key(media_type, tmdb_id, None))
            if r.get("status") == "following"}
    if ranked_only:
        gone = mediux_gaps.replaceable(rows, None)
        rows = {k: r for k, r in rows.items() if k not in gone}
    for r in rows.values():
        return r.get("creator") or "a creator"
    return None


def _noset_waiting(server_id: str, library_id: str, media_type: str, tmdb_id, tvdb_id) -> bool:
    """Batch Edit filled this title while no set fit it, and still looks for one."""
    from . import custom_posters, mediux_noset
    gid, copies = _copies(server_id, library_id, media_type, tmdb_id, tvdb_id)
    key = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    return bool(copies and key and mediux_noset.is_waiting(gid, media_type, key))


def _remember_fill(server_id, library_id, media_type, tmdb_id, tvdb_id, title, pieces, choices) -> None:
    """Keep the title's Batch Edit fill choice for its new episodes and seasons
    (mediux_gaps.fill_new); no fill forgets it. Never raises."""
    try:
        from . import mediux_gaps
        mediux_gaps.remember(server_id, library_id, media_type, tmdb_id, tvdb_id, title, pieces, choices)
    except Exception as e:
        logger.debug("[MEDIUX_FOLLOW] Couldn't keep the fill choice for tmdb %s: %s", tmdb_id, e)


AUTO_PICK_LEFT = "Uses MediUX; left as is"


def _auto_pick(server_id: str, library_id: str, media_type: str, tmdb_id: int, tvdb_id) -> bool:
    """Is this title's poster plan MediUX (auto pick) (by hand, a rule or the
    library default)? Never raises."""
    try:
        from . import mediux_first
        gid, copies = _copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
        return bool(copies) and mediux_first.is_on(gid, media_type, tmdb_id, tvdb_id)
    except Exception:
        return False


def other_ranked(sets: List[Dict[str, Any]], ranking: List[str], skip_id: str) -> List[Dict[str, Any]]:
    """Sets by ranked creators other than `skip_id`, best-ranked first (then
    the most popular of one creator's sets)."""
    from . import mediux_ranking
    out = [s for s in sets if str(s.get("set_id")) != str(skip_id)
           and mediux_ranking.rank_of(s.get("creator") or "", ranking) != mediux_ranking.UNRANKED]
    return sorted(out, key=lambda s: (mediux_ranking.rank_of(s.get("creator") or "", ranking),
                                      -float(s.get("popularity") or 0)))


def apply_to_titles(server_id: str, library_id: str, media_type: str, titles: List[Dict[str, Any]],
                    pieces: List[str], creator: str = "", with_overlays: bool = False,
                    progress=None, overlay_preset: Optional[Dict[str, str]] = None,
                    source: str = "creator", fallback_popular: bool = True,
                    skip_following: bool = False, card_overlays: Any = None,
                    fill_gaps: Optional[Dict[str, str]] = None, wait_missing: bool = False,
                    fill_no_set: Optional[Dict[str, str]] = None,
                    replace_unranked: bool = False, reset: bool = False,
                    include_auto_pick: bool = True, fill_others: bool = False,
                    on_step=None) -> Dict[str, Any]:
    """Apply a set to each title and follow it. `fill_gaps` / `wait_missing`
    (pr-116 edits): see import_set; each result then also lists what was
    filled, what waits for the creator and what kept the server's. `source`: "creator" (the named
    creator's set, or the most popular with no name: the original behaviour),
    "ranking" (the user's creator order, then the most popular if
    `fallback_popular`), "popular". `skip_following` leaves titles that already
    follow a set alone. `replace_unranked` (pr-116 edits, with the ranking
    and a fill): gaps that follow a creator not in the ranking get the fill
    too, and `skip_following` only counts follows of ranked creators.
    `reset` (pr-116 edits, "Start over with these choices", with a fill):
    every title gets this run's choices whatever was sent before; titles
    that follow a set aren't skipped, and the replace option is part of it.
    `include_auto_pick` (pr-116 edits): False leaves titles whose poster plan
    is MediUX (auto pick) alone, since auto pick already sends each piece from
    the best-ranked creator. `fill_others` (pr-116 edits, ranking source):
    pieces the picked set lacks come from your other ranked creators' sets
    first, best first; only what none of them has gets the fill. A set from
    "One creator" counts as picked by hand for the higher-rank switch.
    `titles` items: {tmdb_id, tvdb_id?, title?}. `on_step(index, title, text)`
    (v1.9.133) hears what each title is going through, for the progress line.
    Never raises; one result per title."""
    reset = bool(reset and (fill_gaps is not None or fill_no_set is not None))
    if reset:
        skip_following = False
    replace_unranked = bool(replace_unranked and not reset and source == "ranking"
                            and (fill_gaps is not None or fill_no_set is not None))
    from . import mediux_client, mediux_ranking
    fetch = mediux_client.get_show_sets if media_type == "tv" else mediux_client.get_movie_sets
    rk = mediux_ranking.ranking() if source == "ranking" else []
    fill_others = bool(fill_others and source == "ranking" and rk)
    one_creator = bool(source == "creator" and creator)
    results: List[Dict[str, Any]] = []
    for i, t in enumerate(titles):
        name = t.get("title") or str(t.get("tmdb_id") or "")
        tmdb = t.get("tmdb_id")
        r: Dict[str, Any] = {"title": name, "tmdb_id": tmdb}
        tok = _step_cb.set((lambda text, _i=i, _n=name: on_step(_i, _n, text)) if on_step else None)
        try:
            _step("Starting")
            following = (_following_creator(server_id, library_id, media_type, int(tmdb),
                                            **({"ranked_only": True} if replace_unranked else {}))
                         if tmdb and skip_following and not t.get("set_id") else None)
            if not tmdb:
                r.update(status="skipped", detail="No TMDb id")
            elif not include_auto_pick and not t.get("set_id") and _auto_pick(server_id, library_id, media_type,
                                                                              int(tmdb), t.get("tvdb_id")):
                r.update(status="skipped", detail=AUTO_PICK_LEFT)
            elif following:
                r.update(status="skipped", detail=f"Already following {following}")
            else:
                # A boxset names the set for each title; otherwise pick one.
                others: List[Dict[str, Any]] = []
                if t.get("set_id"):
                    s = {"set_id": t["set_id"], "creator": t.get("creator") or ""}
                elif source == "ranking":
                    _step("Looking for a set from your creators")
                    all_sets = fetch(int(tmdb)) or []
                    s = pick_ranked(all_sets, rk, pieces, fallback_popular)
                    if s and fill_others:
                        others = other_ranked(all_sets, rk, str(s.get("set_id")))
                else:
                    _step(f"Looking for {creator}'s set" if creator and source == "creator" else "Looking for the most popular set")
                    s = pick_set(fetch(int(tmdb)) or [], "" if source == "popular" else creator, pieces)
                if not s:
                    if source == "ranking":
                        detail = "None of your creators has a set" if rk else "No MediUX sets"
                    else:
                        detail = f"No set by {creator}" if creator and source == "creator" else "No MediUX sets"
                    if (fill_no_set is not None and skip_following
                            and _noset_waiting(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"))):
                        r.update(status="skipped", detail=f"{detail}. Already filled, waiting for a creator")
                    elif fill_no_set is not None and not t.get("set_id"):
                        from . import mediux_noset
                        _step("No set found: filling it for now")
                        f = mediux_noset.fill(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"), name,
                                              pieces, fill_no_set, source, creator, fallback_popular, with_overlays,
                                              overlay_preset, card_overlays, replace_unranked=replace_unranked,
                                              reset=reset)
                        errs = list(f["errors"])
                        if f.get("waiting"):
                            _remember_fill(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"), name,
                                           pieces, fill_no_set)
                        r.update(status=("partial" if errs else "ok") if f.get("waiting") else "error",
                                 no_set=True, creator="", sent=[], filled=f["filled"], waiting=f.get("waiting") or [],
                                 kept=f["kept"], replaced=f.get("replaced") or [], reset=f.get("reset") or [],
                                 errors=errs, skipped=[],
                                 detail="; ".join([f"{detail}. {mediux_noset.RESULT_LINE}"] + errs))
                    else:
                        r.update(status="skipped", detail=detail)
                else:
                    _step(f"Using {s.get('creator')}'s set" if s.get("creator") else "Using the set")
                    out = import_set(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"),
                                     str(s.get("set_id")), pieces, with_overlays,
                                     **({"overlay_preset": overlay_preset} if overlay_preset else {}),
                                     **({"card_overlays": card_overlays} if card_overlays is not None else {}),
                                     **({"fill_gaps": fill_gaps} if fill_gaps is not None else {}),
                                     **({"wait_missing": True} if wait_missing else {}),
                                     **({"replace_unranked": True} if replace_unranked else {}),
                                     **({"reset": True} if reset else {} if t.get("set_id") else {"keep_stopped": True}),
                                     **({"others": others} if others else {}))
                    skipped = [f"{x['piece']}: {x['reason']}" for x in out.get("skipped") or []]
                    errs = list(out.get("errors") or [])
                    if out.get("sent") or out.get("waiting"):
                        # New seasons and episodes get the same fill (or none, with no fill).
                        _remember_fill(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"), name,
                                       pieces, fill_gaps)
                        from . import mediux_upgrade
                        mediux_upgrade.mark_picked(server_id, library_id, media_type, int(tmdb), t.get("tvdb_id"),
                                                   by_hand=one_creator)
                    r.update(status=out.get("status"), creator=s.get("creator") or "", set_id=str(s.get("set_id")),
                             sent=out.get("sent", []), filled=out.get("filled") or [],
                             waiting=out.get("waiting") or [], kept=out.get("kept") or [],
                             replaced=out.get("replaced") or [], reset=out.get("reset") or [],
                             others=out.get("others") or [], errors=errs,
                             skipped=skipped, detail="; ".join(errs + skipped))
        except Exception as e:  # one title never stops the batch
            r.update(status="error", detail=str(e))
        finally:
            _step_cb.reset(tok)
        results.append(r)
        if progress:
            progress(i + 1, len(titles), r)
    no_set = sum(1 for r in results if r.get("no_set") and r.get("waiting"))
    return {"results": results,
            "applied": sum(1 for r in results if r.get("sent")),
            "skipped": sum(1 for r in results if not r.get("sent")) - no_set,
            "no_set": no_set}
