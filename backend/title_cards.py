"""Episode title cards from MediUX (Simposter v2, v1.9.24).

A MediUX show set can carry one title card (16:9) per episode. On Plex a
title card is the episode's thumb (uploaded like a poster); on Jellyfin and
Emby it is the episode's Primary image; on Silo it is the episode's "still"
(Silo versions that report episode_stills).

Imported cards are followed like the other pieces: one mediux_follows row per
episode, piece "title_card", season_index = season * 1000 + episode (the
table has no episode column; episodes stay under 1000). The daily follow
check re-sends a card the creator changed and adds cards the creator added.

No History rows: a show can have hundreds of episodes, and History is one
row per poster. Each import writes one log line.
"""
from __future__ import annotations

import hashlib
from base64 import b64encode as _b64encode
import io
import logging
import sqlite3
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("simposter")

TITLE_CARD = "title_card"
SERVER_TYPES = ("plex", "jellyfin", "emby", "silo")
_EP_CACHE_SECONDS = 600
_ep_cache: Dict[Tuple[str, str], Tuple[float, List[dict]]] = {}
_ep_lock = threading.Lock()


def follow_index(season: int, episode: int) -> int:
    return int(season) * 1000 + int(episode)


def split_index(index: int) -> Tuple[int, int]:
    return divmod(int(index), 1000)


# --- Episodes on the servers --------------------------------------------------

def _client(server_id: str):
    from . import media_server
    return media_server.get_client(server_id)


def episodes(server_id: str, show_key: str, refresh: bool = False) -> List[dict]:
    """[{key, season, episode, title}] for a show on one server (10 minute
    cache). Raises when the server can't list them."""
    k = (server_id, str(show_key))
    now = time.time()
    with _ep_lock:
        hit = _ep_cache.get(k)
        if hit and not refresh and now - hit[0] < _EP_CACHE_SECONDS:
            return hit[1]
    client = _client(server_id)
    if client is None or not hasattr(client, "list_episodes"):
        raise ValueError("this server can't list episodes")
    eps = client.list_episodes(str(show_key))
    with _ep_lock:
        _ep_cache[k] = (now, eps)
    return eps


_silo_ok: Dict[str, Tuple[float, bool]] = {}


def _silo_takes_stills(server_id: str) -> bool:
    """Does this Silo server take episode stills? (Asked once an hour.)"""
    hit = _silo_ok.get(server_id)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    client = _client(server_id)
    ok = bool(client is not None and hasattr(client, "supports_episode_stills") and client.supports_episode_stills())
    _silo_ok[server_id] = (time.time(), ok)
    if not ok:
        logger.info("[TITLE_CARDS] %s doesn't take episode images (Silo needs a version with episode stills)", server_id)
    return ok


def _able_copies(server_id: str, library_id: str, tmdb_id, tvdb_id):
    from . import mediux_follow as mf
    gid, copies = mf._copies(server_id, str(library_id), "tv", tmdb_id, tvdb_id)
    for c in copies:
        c["type"] = mf._server_type(c["server_id"])
    able = [c for c in copies if c["type"] in SERVER_TYPES
            and (c["type"] != "silo" or _silo_takes_stills(c["server_id"]))]
    return gid, copies, able


def server_cards(server_id: str, library_id: str, tmdb_id, tvdb_id) -> Dict[str, Any]:
    """The show's episodes on the library group's servers, by season, with
    each server's episode key (for the current card's thumbnail)."""
    from .media_server.registry import get_server_label
    gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
    seasons: Dict[int, Dict[int, Dict[str, Any]]] = {}
    servers = []
    errors = []
    for c in able:
        try:
            eps = episodes(c["server_id"], c["rating_key"])
        except Exception as e:
            errors.append(f"{get_server_label(c['server_id'])}: {e}")
            continue
        servers.append({"server_id": c["server_id"], "label": get_server_label(c["server_id"])})
        changed = changed_cards(c["server_id"])
        try:
            sent = _sent_rows(c["server_id"])
        except Exception:
            sent = {}
        for ep in eps:
            row = seasons.setdefault(ep["season"], {}).setdefault(
                ep["episode"], {"episode": ep["episode"], "title": ep.get("title") or "", "keys": {},
                                "changed_on": [], "sent": False, "made": False})
            row["keys"][c["server_id"]] = ep["key"]
            if str(ep["key"]) in changed:
                row["changed_on"].append(get_server_label(c["server_id"]))
            elif str(ep["key"]) in sent:
                # Simposter's card is on this server (v1.9.120); "made" when
                # it was made in Simposter, not taken from a MediUX set.
                row["sent"] = True
                if sent[str(ep["key"])].get("origin") == "made":
                    row["made"] = True
            if not row["title"]:
                row["title"] = ep.get("title") or ""
    others = [c["server_id"] for c in copies if c not in able]
    card_preset = None
    if copies:
        _g, card_preset = _set_card_preset(copies[0]["server_id"], copies[0].get("library_id"),
                                           copies[0]["rating_key"], tmdb_id, tvdb_id)
    return {"servers": servers, "not_supported": others, "errors": errors,
            # pr-116 edits: the preset whose overlays go on this show's MediUX title cards now
            "card_overlay_preset_id": card_preset,
            "card_overlay_presets": _card_overlay_presets(),
            "seasons": [{"season": n, "episodes": [eps[e] for e in sorted(eps)]} for n, eps in sorted(seasons.items())]}


def _card_overlay_presets() -> List[Dict[str, str]]:
    """Title card presets that have overlays, for the MediUX import's
    "Title card overlays" choice (pr-116 edits)."""
    from . import database as db, title_card_overlays as tco
    try:
        block = (db.get_all_presets() or {}).get(tco.CARD_TEMPLATE) or {}
    except Exception:
        return []
    out = []
    for p in block.get("presets") or []:
        pid = str(p.get("id") or "")
        if pid and tco.preset_lists(pid)[0]:
            out.append({"id": pid, "name": str(p.get("name") or pid)})
    return out


def card_source(ep: Dict[str, Any], follow: Optional[Dict[str, Any]], set_pending: bool = False) -> str:
    """Where an episode's card on the servers came from, for the title
    window's mark (v1.9.120): "set" (followed from a MediUX set), "made"
    (made in Simposter), "made_pending" (made in Simposter, and the followed
    card set will replace it when the creator adds this episode's card:
    `set_pending`, see pending_set_upgrade()), "unfollowed" (a set's card no
    longer followed), "gone" (the creator removed it), "changed" (changed
    outside Simposter) or "server" (the server's own image)."""
    status = (follow or {}).get("status")
    if ep.get("changed_on"):
        return "changed"
    if status == "following":
        return "set"
    if ep.get("made") or (ep.get("sent") and not follow):
        # The new-episode check sends a followed set's card only to episodes
        # with no follow row at all (_pending_cards).
        return "made_pending" if set_pending and not follow else "made"
    if (follow or {}).get("reason") == "Replaced by a Simposter title card":
        return "made" if ep.get("sent") else "server"
    if status == "gone":
        return "gone"
    if ep.get("sent"):
        # Imports always leave a follow row; a card Simposter sent with none
        # was made here (sent before v1.9.120 kept no origin) and is handled above.
        return "unfollowed"
    return "server"


def pending_set_upgrade(group_id: str, tmdb_id: Optional[int], follows: Dict[str, Dict[str, Any]]) -> Optional[str]:
    """The creator whose followed title cards will replace a card made in
    Simposter once they add one for that episode, else None: the show follows
    a card set and MediUX first doesn't manage it (same rule as _pending_cards)."""
    creators = [f.get("creator") or "" for f in follows.values() if f.get("status") == "following"]
    if not creators or not tmdb_id:
        return None
    try:
        from . import mediux_first
        if mediux_first.is_on(group_id, "tv", int(tmdb_id)):
            return None
    except Exception:
        pass
    return creators[0] or "the creator"


# --- The card on the server now (small thumbnail) ---------------------------

def _thumb_dir() -> Path:
    from .config import settings
    d = Path(settings.CONFIG_DIR) / "cache" / "title_cards"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _thumb_path(server_id: str, item_id: str) -> Path:
    import re
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{server_id}_{item_id}")
    return _thumb_dir() / f"{safe}.jpg"


def current_thumb(server_id: str, item_id: str, refresh: bool = False) -> Optional[bytes]:
    """A 480px-wide JPEG of the episode's title card on the server (kept on
    disk until a card is sent to it), or None when it has none."""
    from PIL import Image
    from .media_server.base import ImageType
    p = _thumb_path(server_id, item_id)
    if p.exists() and not refresh:
        return p.read_bytes()
    client = _client(server_id)
    if client is None:
        return None
    if hasattr(client, "download_episode_still"):  # Silo: the episode's still
        data = client.download_episode_still(str(item_id))
    else:
        data = client.download_image(str(item_id), ImageType.POSTER)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = im.convert("RGB")
            im.thumbnail((480, 480))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            out = buf.getvalue()
    except Exception:
        return None
    try:
        p.write_bytes(out)
    except OSError:
        pass
    return out


def _forget_thumb(server_id: str, item_id: str) -> None:
    try:
        _thumb_path(server_id, item_id).unlink()
    except OSError:
        pass


# --- What was sent, for noticing a card changed on the server ------------------
#
# Each card sent is remembered per (server, episode): a fingerprint of the
# image and the server's change stamp for the episode's image (Plex: the thumb
# path, which ends in a timestamp; Jellyfin/Emby: ImageTags.Primary; Silo:
# still_thumbhash). After each TV scan, followed shows' episodes are listed
# once per server: an unchanged stamp costs nothing more; a changed one is
# downloaded once and compared with the fingerprint, so a server that only
# re-encoded isn't reported. What happens then follows the "Changed outside
# Simposter" setting (poster_drift.get_action()).

# v2.2.0-beta.33: every write to title_card_sent moves this on, so an Overlay
# Refresh run can keep one copy of a server's rows (~8,000 on pj's Plex, read
# once per show copy before) and still never use one older than the table.
_sent_version = 0
_sent_version_lock = threading.Lock()


def _sent_changed() -> None:
    global _sent_version
    with _sent_version_lock:
        _sent_version += 1


def _writes_sent(fn):
    """Marks a function that writes title_card_sent (see _sent_version)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        finally:
            _sent_changed()
    return wrapper


def sent_rows_for_run(server_id: str) -> Dict[str, Dict[str, Any]]:
    """_sent_rows(server_id), read once per Overlay Refresh run while nothing
    writes the table (backend/run_cache.py); a fresh read outside a run. The
    dict is shared: read it, don't change it."""
    from . import run_cache
    return run_cache.get_or_load(("title_card_sent", server_id), lambda: _sent_rows(server_id),
                                 version=_sent_version)


_SENT_TABLE = ("CREATE TABLE IF NOT EXISTS title_card_sent (server_id TEXT NOT NULL, item_id TEXT NOT NULL, "
               "fingerprint TEXT, stamp TEXT, changed_at TIMESTAMP, PRIMARY KEY (server_id, item_id))")


@_writes_sent
def _remember_sent(server_id: str, item_id: str, data: bytes, origin: Optional[str] = None,
                   keep_overlays: bool = False) -> None:
    """origin (v1.9.120): "set" for a MediUX set's card, "made" for one made
    in Simposter, so the title window can tell them apart. keep_overlays: a
    designed card redrawn with its overlays keeps its overlay record."""
    from . import database as db, poster_drift
    # A card Simposter made replaces the server's image: no overlays on it any
    # more (a designed card's own overlays are recorded again after the send).
    if not keep_overlays:
        try:
            from . import title_card_overlays
            title_card_overlays.forget(server_id, item_id)
        except Exception as e:
            logger.debug("[TITLE_CARDS] Couldn't drop the overlay record of %s %s: %s", server_id, item_id, e)
    try:
        fp = poster_drift.fingerprint(data)
        with db.get_db() as conn:
            _ensure_sent_table(conn)
            # v2.2.0-beta.33: the fingerprint is stored as raw bytes (fp_to_db).
            conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint, stamp, changed_at, origin) "
                         "VALUES (?, ?, ?, NULL, NULL, ?) ON CONFLICT(server_id, item_id) DO UPDATE SET "
                         "fingerprint = excluded.fingerprint, stamp = NULL, changed_at = NULL, "
                         "origin = excluded.origin",
                         (server_id, str(item_id), poster_drift.fp_to_db(fp), origin))
    except Exception as e:
        logger.debug("[TITLE_CARDS] Couldn't remember the card sent to %s %s: %s", server_id, item_id, e)


@_writes_sent
def forget_sent(server_id: str, item_id: str) -> None:
    """The episode shows the server's own image again, not a card Simposter sent."""
    from . import database as db
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        conn.execute("DELETE FROM title_card_sent WHERE server_id = ? AND item_id = ?", (server_id, str(item_id)))
        conn.commit()


def _sent_rows(server_id: str) -> Dict[str, Dict[str, Any]]:
    from . import database as db
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        rows = conn.execute(
            "SELECT item_id, fingerprint, stamp, changed_at, label, origin, still FROM title_card_sent WHERE server_id = ?",
            (server_id,)).fetchall()
    return {r["item_id"]: _sent_dict(r) for r in rows}


def _sent_dict(r) -> Dict[str, Any]:
    """A title_card_sent row with its fingerprint as base64 text, whichever way
    it's stored (raw bytes since v2.2.0-beta.33)."""
    d = dict(r)
    fp = d.get("fingerprint")
    if isinstance(fp, bytes):
        d["fingerprint"] = _b64encode(fp).decode("ascii")  # = db_compact.fp_from_db
    return d


# v1.9.69: what a changed card is, so History's Changed Outside Simposter tab
# can list it (episode label, show, season/episode, the show's key there).
_SENT_META = (("label", "TEXT"), ("tmdb_id", "INTEGER"), ("season", "INTEGER"), ("episode", "INTEGER"),
              ("show_key", "TEXT"), ("library_id", "TEXT"), ("origin", "TEXT"),
              # The server's own picture the card was drawn on (a render-source
              # path), to draw on again when the card is made again.
              ("still", "TEXT"))


def _ensure_sent_table(conn) -> None:
    conn.execute(_SENT_TABLE)
    have = {r[1] for r in conn.execute("PRAGMA table_info(title_card_sent)")}
    for name, typ in _SENT_META:
        if name not in have:
            try:
                conn.execute(f"ALTER TABLE title_card_sent ADD COLUMN {name} {typ}")
            except sqlite3.OperationalError as e:
                # Another thread added it since the check above (v1.9.165).
                if "duplicate column" not in str(e).lower():
                    raise


@_writes_sent
def _set_meta(server_id: str, item_id: str, label: str, tmdb_id: int, season: int, episode: int,
              show_key: str, library_id: Optional[str]) -> None:
    from . import database as db
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        conn.execute("UPDATE title_card_sent SET label = ?, tmdb_id = ?, season = ?, episode = ?, show_key = ?, "
                     "library_id = ? WHERE server_id = ? AND item_id = ?",
                     (label, int(tmdb_id), int(season), int(episode), str(show_key),
                      str(library_id) if library_id else None, server_id, str(item_id)))


def changed_list() -> List[Dict[str, Any]]:
    """Title cards changed outside Simposter, in the shape of
    poster_drift.list_drifted() (asset_type "title_card"). Never raises."""
    from . import database as db
    try:
        with db.get_db() as conn:
            _ensure_sent_table(conn)
            rows = [dict(r) for r in conn.execute(
                "SELECT server_id, item_id, changed_at, label, library_id FROM title_card_sent "
                "WHERE changed_at IS NOT NULL AND label IS NOT NULL ORDER BY changed_at DESC")]
    except Exception as e:
        logger.debug("[TITLE_CARDS] Changed list failed: %s", e)
        return []
    return [{"server_id": r["server_id"], "rating_key": str(r["item_id"]), "asset_type": "title_card",
             "sent_at": None, "drift_detected_at": r["changed_at"], "drift_score": None, "drift_action": None,
             "title": r["label"], "is_tv": True, "library_id": r["library_id"]} for r in rows]


def _changed_row(server_id: str, item_id: str) -> Optional[Dict[str, Any]]:
    from . import database as db
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        r = conn.execute("SELECT * FROM title_card_sent WHERE server_id = ? AND item_id = ?",
                         (server_id, str(item_id))).fetchone()
    return _sent_dict(r) if r else None


def _followed_entry(row: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(the follow row, the set's card entry) for a changed card, or Nones."""
    from . import mediux_client, mediux_follow as mf, poster_mode
    if not row or row.get("tmdb_id") is None or row.get("season") is None:
        return None, None
    tmdb_id, sn, en = int(row["tmdb_id"]), int(row["season"]), int(row["episode"])
    gid = poster_mode.group_id_for(row["server_id"], str(row.get("library_id") or ""), "tv")
    follow = next((r for r in mf.list_for_item(gid, "tv", f"tmdb:{tmdb_id}")
                   if r["piece"] == TITLE_CARD and int(r["season_index"]) == follow_index(sn, en)
                   and r["status"] == "following"), None)
    if not follow:
        return None, None
    sets = mediux_client.cached_show_sets(tmdb_id) or mediux_client.get_show_sets(tmdb_id) or []
    s = next((x for x in sets if str(x.get("set_id")) == str(follow["set_id"])), None)
    eps = ((s or {}).get("title_cards") or {})
    season = eps.get(sn) or eps.get(str(sn)) or {}
    return follow, (season.get(en) or season.get(str(en)))


def sent_image(server_id: str, item_id: str) -> Optional[bytes]:
    """The followed card Simposter sent to this episode (from MediUX), or None."""
    from . import custom_posters
    try:
        _follow, entry = _followed_entry(_changed_row(server_id, item_id) or {})
        return custom_posters.download(entry["url"]) if entry else None
    except Exception as e:
        logger.debug("[TITLE_CARDS] Sent card for %s on %s: %s", item_id, server_id, e)
        return None


def resend_changed(server_id: str, item_id: str) -> bool:
    """Put the followed card back (History's Put Simposter's back)."""
    from . import mediux_follow as mf
    row = _changed_row(server_id, item_id)
    follow, entry = _followed_entry(row or {})
    if not row or not follow or not entry:
        logger.info("[TITLE_CARDS] Can't put %s back on %s: it no longer follows a set with this card",
                    (row or {}).get("label") or item_id, server_id)
        return False
    copy = {"server_id": server_id, "type": mf._server_type(server_id), "rating_key": row.get("show_key")}
    ep = {"key": str(item_id), "season": int(row["season"]), "episode": int(row["episode"])}
    ok = _resend_followed(copy, ep, follow, int(row["tmdb_id"]))
    if ok:
        logger.info("[TITLE_CARDS] Put %s's card back on %s", row.get("label"), server_id)
    return ok


@_writes_sent
def dismiss_changed(server_id: str, item_id: str) -> None:
    """Keep the server's card: adopt it as the baseline and stop reporting it."""
    from . import database as db, poster_drift
    fp = None
    try:
        now = current_thumb(server_id, item_id, refresh=True)
        fp = poster_drift.fingerprint(now) if now else None
    except Exception:
        pass
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        if fp:
            conn.execute("UPDATE title_card_sent SET fingerprint = ?, changed_at = NULL WHERE server_id = ? AND item_id = ?",
                         (poster_drift.fp_to_db(fp), server_id, str(item_id)))
        else:
            conn.execute("UPDATE title_card_sent SET changed_at = NULL WHERE server_id = ? AND item_id = ?",
                         (server_id, str(item_id)))


@_writes_sent
def _set_stamp(server_id: str, item_id: str, stamp: Optional[str], changed: Optional[bool] = None) -> None:
    from . import database as db
    sql = "UPDATE title_card_sent SET stamp = ?"
    if changed is True:
        sql += ", changed_at = COALESCE(changed_at, CURRENT_TIMESTAMP)"
    elif changed is False:
        sql += ", changed_at = NULL"
    with db.get_db() as conn:
        conn.execute(sql + " WHERE server_id = ? AND item_id = ?", (stamp, server_id, str(item_id)))


def _record_stamps(copies: List[Dict[str, Any]]) -> None:
    """Just after sending: the stamps the servers now report are ours."""
    for c in copies:
        try:
            sent = _sent_rows(c["server_id"])
            for ep in episodes(c["server_id"], c["rating_key"], refresh=True):
                row = sent.get(str(ep["key"]))
                if row is not None and row["stamp"] is None and ep.get("stamp"):
                    _set_stamp(c["server_id"], ep["key"], ep["stamp"])
        except Exception as e:
            logger.debug("[TITLE_CARDS] Couldn't read stamps on %s: %s", c.get("server_id"), e)


def changed_cards(server_id: str) -> Set[str]:
    """Episode keys on this server whose card was changed outside Simposter."""
    try:
        return {k for k, r in _sent_rows(server_id).items() if r["changed_at"]}
    except Exception:
        return set()


def check_changed(tmdb_ids: Optional[Set[int]] = None) -> Dict[str, Any]:
    """Followed title cards changed on a server since Simposter sent them.
    Never raises. Returns {changed: [labels], resent: n}."""
    from . import mediux_follow as mf, poster_drift
    from .media_server.registry import get_server_label
    out: Dict[str, Any] = {"changed": [], "resent": 0}
    action = poster_drift.get_action()
    if action == "off":
        return out
    try:
        follows: Dict[Tuple[str, int], Dict[int, Dict[str, Any]]] = {}
        for r in mf._following_rows():
            if r["piece"] == TITLE_CARD and r["media_type"] == "tv" and str(r["item_key"]).startswith("tmdb:"):
                tmdb_id = int(str(r["item_key"]).split(":", 1)[1])
                if tmdb_ids is None or tmdb_id in tmdb_ids:
                    follows.setdefault((r["group_id"], tmdb_id), {})[int(r["season_index"])] = r
    except Exception as e:
        logger.debug("[TITLE_CARDS] Change check skipped: %s", e)
        return out
    for (gid, tmdb_id), rows in follows.items():
        try:
            member = mf._member_for_group(gid, "tv", tmdb_id)
            if not member:
                continue
            _gid, copies, able = _able_copies(member[0], member[1], tmdb_id, None)
            title = (copies[0].get("title") if copies else "") or f"tmdb {tmdb_id}"
            for c in able:
                sent = _sent_rows(c["server_id"])
                if not sent:
                    continue
                for ep in episodes(c["server_id"], c["rating_key"], refresh=True):
                    row = sent.get(str(ep["key"]))
                    stamp = ep.get("stamp")
                    if row is not None and row.get("changed_at") and not row.get("label"):
                        # Changed before v1.9.69: name it for History's tab.
                        _set_meta(c["server_id"], ep["key"], f"{title} S{int(ep['season']):02d}E{int(ep['episode']):02d}",
                                  tmdb_id, int(ep["season"]), int(ep["episode"]), c["rating_key"], c.get("library_id"))
                    if row is None or not stamp or stamp == row["stamp"]:
                        continue
                    if row["stamp"] is None:  # first look since the send
                        _set_stamp(c["server_id"], ep["key"], stamp)
                        continue
                    now = current_thumb(c["server_id"], ep["key"], refresh=True)
                    fp = poster_drift.fingerprint(now) if now else None
                    label = f"{title} S{int(ep['season']):02d}E{int(ep['episode']):02d}"
                    cmp = poster_drift.compare(row["fingerprint"], fp) if fp and row["fingerprint"] else None
                    if not cmp or not cmp["drift"]:
                        logger.debug("[TITLE_CARDS] %s on %s: new image stamp, same card (re-encoded)", label,
                                     c["server_id"])
                        _set_stamp(c["server_id"], ep["key"], stamp)  # same card, re-encoded
                        continue
                    already = bool(row["changed_at"])
                    _set_stamp(c["server_id"], ep["key"], stamp, changed=True)
                    _set_meta(c["server_id"], ep["key"], label, tmdb_id, int(ep["season"]), int(ep["episode"]),
                              c["rating_key"], c.get("library_id"))
                    logger.info("[TITLE_CARDS] %s on %s changed outside Simposter (difference %.1f); setting: %s",
                                label, get_server_label(c["server_id"]), cmp.get("score", 0), action)
                    where = get_server_label(c["server_id"])
                    out["changed"].append(f"{label} ({where})")
                    info: Dict[str, Any] = {"server_id": c["server_id"], "rating_key": str(ep["key"]),
                                            "asset_type": "title card", "title": label}
                    follow = rows.get(follow_index(int(ep["season"]), int(ep["episode"])))
                    if action == "resend" and follow:
                        info["resent"] = _resend_followed(c, ep, follow, tmdb_id)
                        out["resent"] += 1 if info["resent"] else 0
                    with poster_drift._pending_lock:
                        poster_drift._scan_found.append(f"{label} ({where}, title card)")
                        if action in ("notify", "resend") and not already:
                            poster_drift._pending.append(info)
        except Exception as e:
            logger.debug("[TITLE_CARDS] Change check failed for tmdb %s: %s", tmdb_id, e)
    if out["changed"]:
        logger.info("[TITLE_CARDS] %d title card(s) changed outside Simposter: %s", len(out["changed"]),
                    ", ".join(out["changed"][:10]))
    return out


def _resend_followed(copy: Dict[str, Any], ep: Dict[str, Any], follow: Dict[str, Any], tmdb_id: int) -> bool:
    """Put the followed card back on one server's episode."""
    from . import custom_posters, mediux_client
    try:
        sets = mediux_client.cached_show_sets(tmdb_id) or []
        s = next((x for x in sets if str(x.get("set_id")) == str(follow["set_id"])), None)
        eps = ((s or {}).get("title_cards") or {})
        season = eps.get(int(ep["season"])) or eps.get(str(ep["season"])) or {}
        entry = season.get(int(ep["episode"])) or season.get(str(ep["episode"]))
        if not entry:
            return False
        gid, preset = _set_card_preset(copy["server_id"], copy.get("library_id"), copy["rating_key"], tmdb_id, None)
        data = _set_card(entry["url"], preset)
        _send_set(copy, ep, data, preset, gid, tmdb_id, None, {})
        _record_stamps([copy])
        return True
    except Exception as e:
        logger.warning("[TITLE_CARDS] Couldn't put the card back on %s %s: %s", copy["server_id"], ep["key"], e)
        return False


# --- Import --------------------------------------------------------------------

def _send(copy_type: str, server_id: str, item_id: str, data: bytes, origin: Optional[str] = None) -> None:
    upload(copy_type, server_id, item_id, data)
    _remember_sent(server_id, item_id, data, origin)


def _send_designed(c: Dict[str, Any], ep: Dict[str, Any], base: bytes, options: Dict[str, Any],
                   preset_id: Optional[str], gid: Optional[str], tmdb_id, tvdb_id,
                   seasons: Dict[Any, Dict[str, Any]],
                   saved_lists: Optional[Tuple[List[str], List[str]]] = None) -> bytes:
    """Send a designed card to one copy's episode, with the preset's
    overlays drawn for that episode (pr-116 edits). Raises like _send.
    saved_lists (v2.2.0-beta.14): the preset's saved overlay lists, read once
    per run by render_cards instead of once per card and server."""
    from . import title_card_overlays as tco
    ids, below = tco.option_lists(options)
    saved = saved_lists if saved_lists is not None else (tco.preset_lists(preset_id) if preset_id else ([], []))
    if preset_id and (ids, below) != tuple(saved):
        # Sent with overlays the preset doesn't have saved (the designer's
        # unsaved edits): kept as sent, not redrawn from the preset later.
        preset_id = None
    payload, record = base, None
    if ids:
        show = {"server_id": c["server_id"], "rating_key": str(c["rating_key"]), "title": c.get("title"),
                "year": c.get("year"), "tmdb_id": tmdb_id, "tvdb_id": tvdb_id}
        try:
            payload, record = tco.designed_card(show, ep, base, ids, below, preset_id, gid, seasons)
        except Exception as e:
            logger.warning("[TITLE_CARDS] Overlays on S%02dE%02d failed, sent without them: %s",
                           int(ep["season"]), int(ep["episode"]), e)
    _send(c["type"], c["server_id"], ep["key"], payload, "made")
    tco.keep_designed(record, base)
    return payload


def _set_card_preset(server_id: str, library_id: Optional[str], rating_key: str, tmdb_id, tvdb_id,
                     strict: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """(group id, title card preset whose overlays go on this show's MediUX
    cards or None). Never raises unless strict."""
    from . import title_card_overlays as tco
    from .config import get_library_group_for
    try:
        group = get_library_group_for(server_id, str(library_id), "tv") if library_id else None
        return (str((group or {}).get("id") or "") or None,
                tco.mediux_card_preset(group, server_id, str(rating_key), library_id, tmdb_id, tvdb_id, strict=strict))
    except Exception as e:
        if strict:
            raise
        logger.debug("[TITLE_CARDS] MediUX card overlays of %s: %s", rating_key, e)
        return None, None


def _set_card(url: str, preset_id: Optional[str]) -> bytes:
    """A MediUX set's card to send: the original when overlays go on it."""
    from . import custom_posters, title_card_overlays as tco
    drawn = preset_id and tco.preset_lists(preset_id)[0]
    return custom_posters.download(url) if drawn else custom_posters.mediux_send(url)


def _send_set(c: Dict[str, Any], ep: Dict[str, Any], base: bytes, preset_id: Optional[str], gid: Optional[str],
              tmdb_id, tvdb_id, seasons: Dict[Any, Dict[str, Any]]) -> bytes:
    """Send a MediUX set's card to one copy's episode, with the overlays of
    title card preset `preset_id` drawn on it when given (pr-116 edits; kept
    current by Overlay Refresh like a designed card). Raises like _send."""
    from . import title_card_overlays as tco
    ids, below = tco.preset_lists(preset_id)
    payload, record = base, None
    if ids:
        show = {"server_id": c["server_id"], "rating_key": str(c["rating_key"]), "title": c.get("title"),
                "year": c.get("year"), "tmdb_id": tmdb_id, "tvdb_id": tvdb_id, "library_id": c.get("library_id")}
        try:
            payload, record = tco.designed_card(show, ep, base, ids, below, preset_id, gid, seasons)
        except Exception as e:
            logger.warning("[TITLE_CARDS] Overlays on S%02dE%02d failed, sent without them: %s",
                           int(ep["season"]), int(ep["episode"]), e)
    _send(c["type"], c["server_id"], ep["key"], payload, "set")
    tco.keep_designed(record, base)
    return payload


# --- Sending one card to every server at once (v2.2.0-beta.14) -----------------
#
# A show's cards used to be made and sent one by one: draw the card, make the
# upload file (then PNG) for Plex, send it, make the same file again for
# Jellyfin, send it, then the next card. render_cards now keeps a few cards in
# flight: the next ones are drawn while earlier ones upload, each card goes to
# every server at the same time, and the upload file is made once per card.
# Counts, errors and History come out in episode order, as before.

_CARDS_IN_FLIGHT = 3    # episodes being drawn or sent at the same time (one show)
_DRAWS_AT_ONCE = 2      # of those, cards being drawn at the same time (CPU)
_SENDS_PER_SERVER = 2   # uploads to one server at the same time (every run together)
_send_slots: Dict[str, threading.BoundedSemaphore] = {}
_send_slots_lock = threading.Lock()

_ENCODE_KEEP = 6        # upload files kept for the other servers of the same card
_ENCODE_SECONDS = 120.0
_encode_memo: "OrderedDict[Tuple[bytes, str], list]" = OrderedDict()
_encode_lock = threading.Lock()


def _server_slot(server_id: str) -> threading.BoundedSemaphore:
    with _send_slots_lock:
        slot = _send_slots.get(server_id)
        if slot is None:
            slot = _send_slots[server_id] = threading.BoundedSemaphore(_SENDS_PER_SERVER)
        return slot


def _upload_format() -> str:
    """The Settings that change the upload file, so a file made before they
    changed is never reused: the title card upload format and its JPEG quality
    (v2.2.0-beta.18, apart from posters' serverUploadFormat), and jpgQuality,
    which PNG's over-the-size-limit JPEG fallback uses."""
    from . import database as db
    from .api.save import title_card_upload_settings
    try:
        fmt, quality = title_card_upload_settings()
        q = (db.get_ui_settings() or {}).get("imageQuality") or {}
        return f"tc-{fmt}:{quality}:{q.get('jpgQuality', 95)}"
    except Exception:
        return "?"


def _encoded(data: bytes, for_plex: bool, encode, tag: str = "") -> Tuple[bytes, str]:
    """encode(data, for_plex=...) once for the same card bytes: the Plex and
    Jellyfin copies of a card get the same upload file (the bytes don't depend
    on the server, see api/save.encode_poster_for_plex), so the second server
    reuses the first one's instead of making the PNG again. Servers sending
    the same card at the same moment wait for one encode."""
    key = (hashlib.sha1(data).digest(), _upload_format() + tag)
    now = time.monotonic()
    with _encode_lock:
        entry = _encode_memo.get(key)
        if entry is not None and (entry[1].is_set() and entry[2] is None or now - entry[0] > _ENCODE_SECONDS):
            _encode_memo.pop(key, None)
            entry = None
        mine = entry is None
        if mine:
            entry = [now, threading.Event(), None]
            _encode_memo[key] = entry
            while len(_encode_memo) > _ENCODE_KEEP:
                _encode_memo.popitem(last=False)
        else:
            _encode_memo.move_to_end(key)
    if mine:
        try:
            entry[2] = encode(data, for_plex=for_plex)
        finally:
            entry[1].set()
        return entry[2]
    entry[1].wait(60)
    return entry[2] if entry[2] is not None else encode(data, for_plex=for_plex)


def _send_to_all(targets: List[Tuple[Dict[str, Any], Dict[str, Any]]], send, label: str) -> Tuple[List[str], List[str]]:
    """send(copy, episode) for every target at the same time, at most
    _SENDS_PER_SERVER uploads per server. One server failing doesn't stop the
    others. Returns (server ids it went to, errors), both in targets' order."""
    def one(c, ep):
        with _server_slot(c["server_id"]):
            send(c, ep)

    results: List[Optional[BaseException]] = []
    if len(targets) <= 1:
        for c, ep in targets:
            try:
                one(c, ep)
                results.append(None)
            except Exception as e:
                results.append(e)
    else:
        with ThreadPoolExecutor(max_workers=len(targets), thread_name_prefix="title-card-send") as pool:
            futures = [pool.submit(one, c, ep) for c, ep in targets]
            for f in futures:
                try:
                    f.result()
                    results.append(None)
                except Exception as e:
                    results.append(e)
    sent, errors = [], []
    for (c, _ep), err in zip(targets, results):
        if err is None:
            sent.append(c["server_id"])
        else:
            errors.append(f"{label} on {c['server_id']}: {getattr(err, 'detail', err)}")
    return sent, errors


_DONE = object()


def _in_order(items: List[Any], work, keep, in_flight: int) -> None:
    """work(item) for every item, up to `in_flight` at the same time, and
    keep(result) on this thread in the items' order (so counts, errors and the
    first card sent come out as if they ran one by one). work must not raise."""
    if in_flight <= 1 or len(items) <= 1:
        for item in items:
            keep(work(item))
        return
    queued = iter(items)
    window: deque = deque()
    with ThreadPoolExecutor(max_workers=in_flight, thread_name_prefix="title-card") as pool:
        def top_up():
            # Two more than the workers: one starts the moment a worker frees up.
            while len(window) < in_flight + 2:
                item = next(queued, _DONE)
                if item is _DONE:
                    return
                window.append(pool.submit(work, item))
        top_up()
        while window:
            result = window.popleft().result()
            top_up()
            keep(result)


def upload(copy_type: str, server_id: str, item_id: str, data: bytes, keep_original: bool = False) -> None:
    """Put `data` on the episode as its title card, without remembering it as
    a card Simposter made (title_card_overlays.py uploads the server's own
    image with overlays this way). Sent in the title card upload format
    (v2.2.0-beta.18: JPEG by default, posters keep their own setting).
    keep_original: a JPEG goes as it is (the server's own card put back, a
    card copied from another server)."""
    from functools import partial
    from .media_server.base import ImageType
    from .api.save import encode_title_card_for_upload
    client = _client(server_id)
    if client is None:
        raise ValueError(f"server {server_id} isn't configured")
    encode = partial(encode_title_card_for_upload, keep_original=keep_original)
    payload, ctype = _encoded(data, copy_type == "plex", encode, ":keep" if keep_original else "")
    from . import log_labels
    with log_labels.item(log_labels.current() or _episode_label(server_id, item_id)):
        if copy_type == "silo":
            client.upload_episode_still(str(item_id), payload, ctype)
        else:
            client.upload_image(str(item_id), ImageType.POSTER, payload, ctype)
    _forget_thumb(server_id, item_id)


def _episode_label(server_id: str, item_id: str) -> Optional[str]:
    """'Show S01E02' for the log line (v2.2.0-beta.32), from what the title card
    records keep; "a title card" when the episode isn't in them yet."""
    from . import database as db
    try:
        with db.get_db() as conn:
            for table in ("title_card_overlays", "title_card_sent"):
                try:
                    row = conn.execute(f"SELECT label FROM {table} WHERE server_id = ? AND item_id = ? "
                                       "AND label IS NOT NULL AND label != '' LIMIT 1",
                                       (str(server_id), str(item_id))).fetchone()
                except Exception:
                    continue
                if row and row[0]:
                    return f"title card for {row[0]}"
    except Exception:
        pass
    return "a title card"


def download(copy_type: str, server_id: str, item_id: str, strict: bool = False) -> Optional[bytes]:
    """The episode's title card on the server at full size, or None. strict
    (backups, v1.9.165): raise when it couldn't be read, None only when it has none."""
    from .media_server.base import ImageType
    client = _client(server_id)
    if client is None:
        if strict:
            raise RuntimeError(f"server {server_id} isn't set up")
        return None
    if strict and copy_type != "silo" and hasattr(client, "read_image"):
        return client.read_image(str(item_id), ImageType.POSTER)
    if copy_type == "silo":
        return client.download_episode_still(str(item_id), **({"strict": True} if strict else {}))
    return client.download_image(str(item_id), ImageType.POSTER)


def import_cards(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], set_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None, set_entry: Optional[Dict[str, Any]] = None,
                 progress=None, log_empty: bool = True, by_hand: bool = False,
                 source: Optional[str] = None, reason: Optional[str] = None,
                 card_overlays: Any = None) -> Dict[str, Any]:
    """Send a show set's title cards to every copy of the show that can take
    them (only the (season, episode) pairs in `only`, when given) and follow
    each card sent. Returns {sent, missing, total, errors}. Never raises.
    One History line per server says what went (v1.9.64); `source` is its
    Source (manual for the title window, mediux_first, else the follow).
    `reason` (v1.9.66): "new_episode" or "again" (Sonarr replaced the file)
    names the episodes in that line. card_overlays (pr-116 edits): the title
    card preset picked in the title window for overlays on these cards ("" =
    none picked); None = the show's choice (title_card_overlays.mediux_card_preset)."""
    from . import custom_posters, mediux_follow as mf
    out: Dict[str, Any] = {"sent": 0, "missing": 0, "total": 0, "errors": [], "pairs": [], "servers": [],
                           "preview": None, "creator": ""}
    try:
        s = set_entry or mf._find_set("tv", tmdb_id, set_id)
    except Exception as e:
        out["errors"].append(f"MediUX: {e}")
        return out
    if not s:
        out["errors"].append("Set not found on MediUX for this show")
        return out
    cards = {(int(n), int(e)): c for n, eps in (s.get("title_cards") or {}).items() for e, c in (eps or {}).items()}
    if only is not None:
        cards = {k: v for k, v in cards.items() if k in only}
    out["total"] = len(cards)
    if not cards:
        return out
    gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not copies:
        out["errors"].append("Show not found in this library group")
        return out
    if not able:
        out["errors"].append("Title cards go to Plex, Jellyfin, Emby and Silo (with episode stills); none of them has this show")
        return out
    item_key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
    title = copies[0].get("title") or ""
    creator = s.get("creator") or ""
    keys: List[Tuple[Dict[str, Any], Dict[Tuple[int, int], Dict[str, Any]]]] = []
    for c in able:
        try:
            keys.append((c, {(e["season"], e["episode"]): e
                             for e in episodes(c["server_id"], c["rating_key"], refresh=True)}))
        except Exception as e:
            out["errors"].append(f"episodes on {c['server_id']}: {e}")
    # The overlays drawn on these MediUX cards (a title card preset's), if any.
    from . import title_card_overlays as tco
    from .config import get_library_group_for
    first = copies[0]
    group = None
    try:
        group = get_library_group_for(first["server_id"], str(first.get("library_id") or library_id), "tv")
    except Exception as e:
        logger.debug("[TITLE_CARDS] Library group of %s: %s", title, e)
    card_preset: Optional[str] = None
    if card_overlays is not None:
        card_preset = str(card_overlays) or None
        if group and item_key:
            try:
                tco.set_mediux_choice(group, item_key, card_preset, first["server_id"], first["rating_key"],
                                      first.get("library_id"), tmdb_id, tvdb_id)
            except Exception as e:
                logger.debug("[TITLE_CARDS] Couldn't keep the card overlay choice of %s: %s", title, e)
        if card_preset and not tco.preset_lists(card_preset)[0]:
            card_preset = None
    else:
        try:
            card_preset = tco.mediux_card_preset(group, first["server_id"], first["rating_key"],
                                                 first.get("library_id"), tmdb_id, tvdb_id)
        except Exception as e:
            logger.debug("[TITLE_CARDS] MediUX card overlays of %s: %s", title, e)
    out["overlay_preset_id"] = card_preset
    season_meta: Dict[str, Dict[Any, Dict[str, Any]]] = {}
    # What each card followed before: says whether this is new, an update
    # from the same set, or replaces another creator's card (History).
    before = {int(r["season_index"]): r for r in mf.list_for_item(gid, "tv", item_key)
              if r["piece"] == TITLE_CARD and r["status"] == "following"}
    kinds = {"new": 0, "updated": 0, "replaced": 0}
    replaced_from: List[str] = []
    per_server: Dict[str, int] = {}
    sent_pairs: List[Tuple[int, int]] = []
    from . import history_cards
    previews = history_cards.Collector()  # History's pop-out (v2.2.0-beta.28)
    done = 0
    for (sn, en), entry in sorted(cards.items()):
        targets = [(c, k[(sn, en)]) for c, k in keys if (sn, en) in k]
        label = f"S{sn:02d}E{en:02d}"
        if not targets:
            out["missing"] += 1
        else:
            try:
                data = _set_card(entry["url"], card_preset)
            except Exception as e:
                out["errors"].append(f"{label}: {e}")
                data = None
            ok = False
            if data:
                sent_cards: Dict[str, bytes] = {}

                def send(c, ep):
                    sent_cards[c["server_id"]] = _send_set(c, ep, data, card_preset, gid, tmdb_id, tvdb_id,
                                                           season_meta.setdefault(c["server_id"], {}))

                # Every server at the same time (v2.2.0-beta.14).
                went, errs = _send_to_all(targets, send, label)
                out["errors"].extend(errs)
                for sid in went:
                    per_server[sid] = per_server.get(sid, 0) + 1
                ok = bool(went)
                if went:
                    previews.add(label, sent_cards.get(went[0]) or data)
            if ok:
                out["sent"] += 1
                sent_pairs.append((sn, en))
                if out["preview"] is None:
                    out["preview"] = data   # the notification's small picture
                prev = before.get(follow_index(sn, en))
                if not prev:
                    kinds["new"] += 1
                elif str(prev.get("set_id")) == str(set_id):
                    kinds["updated"] += 1
                else:
                    kinds["replaced"] += 1
                    who = prev.get("creator") or "another creator"
                    if who not in replaced_from:
                        replaced_from.append(who)
                mf.follow(gid, "tv", item_key, TITLE_CARD, follow_index(sn, en), str(set_id), creator,
                          entry.get("image_id") or "", False, title, by_hand=by_hand)
        done += 1
        if progress:
            progress(done, len(cards))
    out["pairs"], out["servers"], out["creator"] = sent_pairs, list(per_server), creator
    if out["sent"]:
        _record_stamps([c for c, _k in keys])
    if out["sent"] or log_empty:
        logger.info("[TITLE_CARDS] %s: sent %d of %d title cards from %s's set %s (%d not on your servers, %d error(s))",
                    title or item_key, out["sent"], out["total"], creator or "?", set_id, out["missing"],
                    len(out["errors"]))
    if out["sent"]:
        _history(copies, able, per_server, title, creator, kinds, replaced_from,
                 source or ("manual" if by_hand else mf.SOURCE), sent_pairs, reason,
                 previews.previews(out["sent"]))
        mf.schedule_check()
    return out


def _history(copies, able, per_server: Dict[str, int], title: str, creator: str,
             kinds: Dict[str, int], replaced_from: List[str], source: str,
             pairs: Optional[List[Tuple[int, int]]] = None, reason: Optional[str] = None,
             card_previews: Optional[Dict[str, Any]] = None) -> None:
    """One History line per server the cards went to, e.g. "10 title cards
    from tallinex (4 replaced willtong93's)", with up to ten of the cards
    (history_cards). Never raises."""
    from . import database as db
    text = history_text(creator, kinds, replaced_from, pairs, reason)
    year = copies[0].get("year") if copies else None
    for c in able:
        if not per_server.get(c["server_id"]):
            continue
        try:
            db.record_poster_history(str(c["rating_key"]), str(c.get("library_id") or "") or None, title, year,
                                     None, None, "title_cards_sent", source=source, server_id=c["server_id"],
                                     piece=TITLE_CARD, detail=text, card_previews=card_previews)
        except Exception as e:
            logger.debug("[TITLE_CARDS] History line for %s on %s: %s", title, c["server_id"], e)


_EPISODES_NAMED = 4


def history_text(creator: str, kinds: Dict[str, int], replaced_from: List[str],
                 pairs: Optional[List[Tuple[int, int]]] = None, reason: Optional[str] = None) -> str:
    """The History line's detail. A few episodes sent for a new episode or a
    replaced file are named: "S01E09 title card sent again (Sonarr replaced
    the file)", "S01E06 title card from tallinex (new episode)"."""
    pairs = sorted(pairs or [])
    if reason in ("new_episode", "again") and pairs and len(pairs) <= _EPISODES_NAMED:
        eps = ", ".join(f"S{a:02d}E{b:02d}" for a, b in pairs)
        many = len(pairs) != 1
        if reason == "again":
            return (f"{eps} title card{'s' if many else ''} sent again "
                    f"(Sonarr replaced the file{'s' if many else ''})")
        return f"{eps} title card{'s' if many else ''} from {creator or 'MediUX'} (new episode{'s' if many else ''})"
    n = sum(kinds.values())
    text = f"{n} title card{'s' if n != 1 else ''} from {creator or 'MediUX'}"
    parts = []
    if kinds["replaced"]:
        parts.append(f"{kinds['replaced']} replaced {', '.join(replaced_from)}'s")
    if kinds["updated"]:
        parts.append(f"{kinds['updated']} updated")
    if kinds["new"] and parts:
        parts.insert(0, f"{kinds['new']} new")
    if reason == "again":
        parts.append("sent again, Sonarr replaced the files")
    elif reason == "new_episode":
        parts.append("new episodes")
    if parts:
        text += f" ({', '.join(parts)})"
    return text


# --- Title cards made with a preset (v1.9.86) ------------------------------------

TITLECARD_TEMPLATE = "titlecard"


def episode_text(season: int, episode: int, title: str, season_name: str = "") -> Dict[str, str]:
    """The {episode...} values a title card preset's text can use."""
    return {"episode_title": title or "", "episode_number": str(episode),
            "episode_code": f"S{int(season):02d}E{int(episode):02d}",
            "season_number": str(season), "season_text": "Specials" if int(season) == 0 else f"Season {season}",
            "season_name": season_name or ""}


def season_name_of(tmdb_id: int, season: int) -> str:
    """TMDb's name for a season ({season name}); "" when it can't be read."""
    from .tmdb_client import get_tv_seasons
    try:
        return next((s["name"] for s in get_tv_seasons(int(tmdb_id)) if s["index"] == int(season)), "")
    except Exception as e:
        logger.debug("[TITLE_CARDS] TMDb season names of %s: %s", tmdb_id, e)
        return ""


def _season_episodes(tmdb_id: int, season: int) -> Dict[int, Dict[str, Any]]:
    from .tmdb_client import get_tv_season_episodes
    try:
        return {e["episode"]: e for e in get_tv_season_episodes(int(tmdb_id), int(season))}
    except Exception as e:
        logger.debug("[TITLE_CARDS] TMDb season %s of %s: %s", season, tmdb_id, e)
        return {}


def _own_picture(c: Dict[str, Any], ep: Dict[str, Any], sent: Optional[Dict[str, Any]]) -> Optional[bytes]:
    """The episode image on the server when it's the server's own, without
    Simposter's overlays; None when it's a card Simposter sent, or there is none."""
    from . import title_card_overlays as tco
    server_id, key = c["server_id"], str(ep["key"])
    data = download(c["type"], server_id, key)
    if not data:
        return None
    if sent:
        ours = not sent.get("fingerprint") or not tco._drifted(sent["fingerprint"], data)
        return None if ours else data
    row = tco._rows(server_id).get(key)
    if row and row.get("fingerprint") and not tco._drifted(row["fingerprint"], data):
        # Overlays on the server's image: its clean copy (a design's is the design).
        return None if row.get("template_id") == tco.DESIGNED else tco._read_clean(server_id, key)
    return data


def server_still(targets: List[Tuple[Dict[str, Any], Dict[str, Any]]],
                 sent: Dict[str, Dict[str, Dict[str, Any]]]) -> Tuple[Optional[str], str]:
    """(picture the renderer reads, where it came from) for an episode TMDb
    gives no still for: the image its server has, else the one the last card
    was drawn on, else the one the server finds online (Jellyfin and Emby look
    it up themselves, with no TMDb key here). Never a card Simposter made.
    `sent`: _sent_rows() per server id. (None, "") when there is none."""
    from .rendering import _read_own_cached_poster, store_render_source

    def row(c, ep):
        return (sent.get(c["server_id"]) or {}).get(str(ep["key"])) or {}

    def on_server(c, ep):
        data = _own_picture(c, ep, row(c, ep))
        return store_render_source(data) if data else None

    def kept(c, ep):
        url = row(c, ep).get("still")
        return url if url and _read_own_cached_poster(url) else None

    def online(c, ep):
        client = _client(c["server_id"])
        urls = client.remote_image_urls(str(ep["key"])) if hasattr(client, "remote_image_urls") else []
        return urls[0] if urls else None

    for find, source in ((on_server, "the server's image"), (kept, "the server's earlier image"),
                         (online, "the server's online search")):
        for c, ep in targets:
            try:
                url = find(c, ep)
            except Exception as e:
                logger.debug("[TITLE_CARDS] Still of %s on %s from %s: %s", ep.get("key"), c["server_id"], source, e)
                continue
            if url:
                return url, source
    return None, ""


@_writes_sent
def _keep_still(server_id: str, item_id: str, url: Optional[str]) -> None:
    """Remember the server's own picture a sent card was drawn on."""
    if not str(url or "").startswith("/api/render-source/"):
        return
    from . import database as db
    with db.get_db() as conn:
        _ensure_sent_table(conn)
        conn.execute("UPDATE title_card_sent SET still = ? WHERE server_id = ? AND item_id = ?",
                     (url, server_id, str(item_id)))


def design_card(preset_options: Dict[str, Any], background: str, logo: Optional[str], show_title: str,
                year, season: int, episode: int, episode_title: str, season_name: str = "") -> bytes:
    """One title card as JPEG bytes: the title card preset over `background`
    (the episode's still) with the show's logo. Overlays are left off here:
    _send_designed draws them per episode copy, with that episode's values."""
    from .rendering import render_poster_image
    opts = dict(preset_options or {})
    for k in ("overlay_config_ids", "overlay_config_ids_below", "overlay_config_id"):
        opts.pop(k, None)
    opts.update(episode_text(season, episode, episode_title, season_name),
                movie_title=show_title or "", movie_year=str(year) if year else "")
    use_logo = None if str(opts.get("logo_mode") or "").lower() == "none" else logo
    img = render_poster_image(TITLECARD_TEMPLATE, background, use_logo, opts)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92, subsampling=0)  # full colour, like every other poster
    return buf.getvalue()


def send_one(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], season: int, episode: int,
             options: Dict[str, Any], background: str, logo: Optional[str], preset_id: str = "",
             episode_title: str = "") -> Dict[str, Any]:
    """One title card made by hand in the designer (v1.9.88): `options` as the
    designer has them now (saved or not), over the picked background and logo,
    sent to every copy of the show that has this episode. A followed MediUX
    card for the episode stops being followed. Returns {sent, servers, errors}."""
    from . import custom_posters, database as db, mediux_follow as mf
    out: Dict[str, Any] = {"sent": 0, "servers": [], "errors": []}
    label = f"S{int(season):02d}E{int(episode):02d}"
    gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not copies:
        out["errors"].append("Show not found in this library group")
        return out
    if not able:
        out["errors"].append("Title cards go to Plex, Jellyfin, Emby and Silo (with episode stills); none of them has this show")
        return out
    targets = []
    for c in able:
        try:
            ep = next((e for e in episodes(c["server_id"], c["rating_key"], refresh=True)
                       if e["season"] == int(season) and e["episode"] == int(episode)), None)
        except Exception as e:
            out["errors"].append(f"episodes on {c['server_id']}: {e}")
            continue
        if ep:
            targets.append((c, ep))
    if not targets:
        out["errors"].append(f"{label} isn't on your servers")
        return out
    title = copies[0].get("title") or ""
    year = copies[0].get("year")
    ep_title = episode_title or next((e.get("title") for _c, e in targets if e.get("title")), "") or f"Episode {episode}"
    try:
        data = design_card(options, background, logo, title, year, int(season), int(episode), ep_title,
                           season_name_of(tmdb_id, season))
    except Exception as e:
        out["errors"].append(f"{label}: {e}")
        return out
    seasons: Dict[str, Dict[Any, Dict[str, Any]]] = {}  # per server: overlay values per season
    sent_cards: Dict[str, bytes] = {}

    def send(c, ep):
        sent_cards[c["server_id"]] = _send_designed(c, ep, data, options, preset_id or None, gid, tmdb_id, tvdb_id,
                                                    seasons.setdefault(c["server_id"], {}))

    went, errs = _send_to_all(targets, send, label)
    out["servers"].extend(went)
    out["errors"].extend(errs)
    if not out["servers"]:
        return out
    out["sent"] = 1
    item_key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
    try:
        mf.drop(gid, "tv", item_key, TITLE_CARD, follow_index(int(season), int(episode)),
                reason="Replaced by a Simposter title card")
    except Exception as e:
        logger.debug("[TITLE_CARDS] Follow drop for %s: %s", label, e)
    _record_stamps([c for c, _e in targets])
    name = ""
    if preset_id:
        try:
            name = (db.get_preset(TITLECARD_TEMPLATE, preset_id) or {}).get("name") or preset_id
        except Exception:
            name = preset_id
    text = f"{label} title card made by hand" + (f" from {name}" if name else "")
    from . import history_cards
    shown = history_cards.Collector()  # History's pop-out (v2.2.0-beta.28)
    shown.add(label, sent_cards.get(out["servers"][0]) if out["servers"] else data)
    previews = shown.previews(1)
    for c, _e in targets:
        if c["server_id"] not in out["servers"]:
            continue
        try:
            db.record_poster_history(str(c["rating_key"]), str(c.get("library_id") or "") or None, title, year,
                                     TITLECARD_TEMPLATE, preset_id or None, "title_cards_sent", source="manual",
                                     server_id=c["server_id"], piece=TITLE_CARD, detail=text,
                                     card_previews=previews)
        except Exception as e:
            logger.debug("[TITLE_CARDS] History line for %s on %s: %s", title, c["server_id"], e)
    logger.info("[TITLE_CARDS] %s %s: sent a hand-made title card to %s", title, label, ", ".join(out["servers"]))
    return out


def preview_card(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int],
                 preset_id: str) -> Dict[str, Any]:
    """Batch Edit's Title cards preview (v1.9.136): the show's first episode's
    card as render_cards would make it, overlays included (drawn with that
    episode's values on the first copy that takes title cards). Sends nothing.
    Returns {"image": bytes, "label": "S01E01 · Pilot"} or {"error": text}."""
    from . import batch_art, database as db
    from .tmdb_render import load_preset_context
    if not db.get_preset(TITLECARD_TEMPLATE, preset_id):
        return {"error": "Title card design not found"}
    preset_opts = dict(load_preset_context(TITLECARD_TEMPLATE, preset_id, {}, log_label="[TITLE_CARDS]").options)
    gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not copies:
        return {"error": "Show not found in this library"}
    if not able:
        return {"error": "Title cards go to Plex, Jellyfin, Emby and Silo (with episode stills); none of them has this show"}
    c = able[0]
    try:
        eps = episodes(c["server_id"], c["rating_key"])
    except Exception as e:
        return {"error": f"Couldn't list the episodes: {e}"}
    if not eps:
        return {"error": "No episodes on your server yet"}
    ep = sorted(eps, key=lambda e: (int(e["season"]) == 0, int(e["season"]), int(e["episode"])))[0]
    sn, en = int(ep["season"]), int(ep["episode"])
    info = _season_episodes(int(tmdb_id), sn).get(en) or {}
    title = copies[0].get("title") or ""
    images = batch_art.title_images(str(copies[0].get("rating_key") or ""), int(tmdb_id), True)
    fallback_bg = batch_art._pick(images.get("backdrops") or [])
    bg = info.get("still")
    from_server = False
    if not bg:
        # Every copy, as render_cards does: the still may be on another server.
        targets = [(c, ep)]
        for other in able[1:]:
            try:
                match = next((e for e in episodes(other["server_id"], other["rating_key"])
                              if int(e["season"]) == sn and int(e["episode"]) == en), None)
            except Exception as e:
                logger.debug("[TITLE_CARDS] Episodes of %s on %s: %s", title, other["server_id"], e)
                match = None
            if match:
                targets.append((other, match))
        bg = server_still(targets, {t["server_id"]: _sent_rows(t["server_id"]) for t, _e in targets})[0]
        from_server = bool(bg)
    bg = bg or fallback_bg
    if not bg:
        return {"error": "No episode still on TMDb or your media server and no backdrop on TMDb or your media server"}
    ep_title = info.get("name") or ep.get("title") or f"Episode {en}"
    logo_url = batch_art.pick_logo_url(images, preset_opts)
    s_name = season_name_of(tmdb_id, sn)
    try:
        data = design_card(preset_opts, bg, logo_url, title, copies[0].get("year"), sn, en, ep_title, s_name)
    except Exception as e:
        if not (from_server and fallback_bg):
            raise
        # The server's picture couldn't be read (say a dead online link): the backdrop.
        logger.info("[TITLE_CARDS] Preview of %s: the server's picture failed (%s), using the backdrop", title, e)
        data = design_card(preset_opts, fallback_bg, logo_url, title, copies[0].get("year"), sn, en, ep_title, s_name)
    from . import title_card_overlays as tco
    ids, below = tco.option_lists(preset_opts)
    if ids:
        show = {"server_id": c["server_id"], "rating_key": str(c["rating_key"]), "title": c.get("title"),
                "year": c.get("year"), "tmdb_id": tmdb_id, "tvdb_id": tvdb_id}
        try:
            data, _record = tco.designed_card(show, ep, data, ids, below, preset_id, gid, {})
        except Exception as e:
            logger.debug("[TITLE_CARDS] Preview overlays for %s: %s", title, e)
    return {"image": data, "label": f"S{sn:02d}E{en:02d} · {ep_title}"}


def render_cards(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], preset_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None, progress=None,
                 source: str = "manual", skip_followed: bool = False) -> Dict[str, Any]:
    """Make title cards with a title card preset and send them to every copy of
    the show that takes title cards (only the (season, episode) pairs in `only`,
    when given). Background: the episode's TMDb still, else the media server's
    own (server_still), else the show's first textless backdrop. A MediUX card followed for one of these episodes stops
    being followed (it would be put back otherwise). Never raises.
    skip_followed (Batch Edit, pr-116 edits): leave episodes whose card follows
    a MediUX set alone (counted in "followed").
    Returns {sent, missing, total, followed, errors, pairs, servers, preview}."""
    from . import custom_posters, database as db, mediux_follow as mf, batch_art
    from .tmdb_render import load_preset_context
    out: Dict[str, Any] = {"sent": 0, "missing": 0, "total": 0, "followed": 0, "errors": [], "pairs": [],
                           "servers": [], "preview": None, "creator": "", "preset_id": preset_id}
    try:
        preset_opts = dict(load_preset_context(TITLECARD_TEMPLATE, preset_id, {}, log_label="[TITLE_CARDS]").options)
    except Exception as e:
        out["errors"].append(f"Design: {e}")
        return out
    if not db.get_preset(TITLECARD_TEMPLATE, preset_id):
        out["errors"].append("Title card design not found")
        return out
    gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not copies:
        out["errors"].append("Show not found in this library group")
        return out
    if not able:
        out["errors"].append("Title cards go to Plex, Jellyfin, Emby and Silo (with episode stills); none of them has this show")
        return out
    keys: List[Tuple[Dict[str, Any], Dict[Tuple[int, int], Dict[str, Any]]]] = []
    for c in able:
        try:
            keys.append((c, {(e["season"], e["episode"]): e for e in episodes(c["server_id"], c["rating_key"], refresh=True)}))
        except Exception as e:
            out["errors"].append(f"episodes on {c['server_id']}: {e}")
    pairs = sorted({p for _c, k in keys for p in k})
    if only is not None:
        out["missing"] = len([p for p in only if p not in set(pairs)])
        pairs = [p for p in pairs if p in only]
    if skip_followed:
        try:
            followed = {split_index(int(r["season_index"])) for r in
                        mf.list_for_item(gid, "tv", custom_posters._item_key("tv", tmdb_id, tvdb_id))
                        if r["piece"] == TITLE_CARD and r["status"] == "following"}
        except Exception as e:
            out["errors"].append(f"Followed cards: {e}")
            return out
        out["followed"] = len([p for p in pairs if p in followed])
        pairs = [p for p in pairs if p not in followed]
    out["total"] = len(pairs)
    if not pairs:
        return out
    title = copies[0].get("title") or ""
    year = copies[0].get("year")
    # TMDb's show backdrop and logo, or the media server's own when TMDb has
    # none (no TMDb API key, no match).
    images = batch_art.title_images(str(copies[0].get("rating_key") or ""), int(tmdb_id), True)
    fallback_bg = batch_art._pick(images.get("backdrops") or [])
    logo = batch_art.pick_logo_url(images, preset_opts)  # the preset's logo choice, like posters
    item_key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
    # Once per season and once per run (v2.2.0-beta.14), not once per card.
    seasons_used = sorted({sn for sn, _en in pairs})
    tmdb_eps = {sn: _season_episodes(int(tmdb_id), sn) for sn in seasons_used}
    season_names = {sn: season_name_of(tmdb_id, sn) for sn in seasons_used}
    from . import title_card_overlays as tco
    saved_lists = tco.preset_lists(preset_id)
    season_meta: Dict[str, Dict[Any, Dict[str, Any]]] = {c["server_id"]: {} for c, _k in keys}  # overlay values per season
    sent_rows = {c["server_id"]: _sent_rows(c["server_id"]) for c, _k in keys}  # read once, before the workers
    drawn_on: Dict[str, int] = {}
    per_server: Dict[str, int] = {}
    draw_slots = threading.BoundedSemaphore(_DRAWS_AT_ONCE)
    from . import history_cards
    previews = history_cards.Collector()  # History's pop-out (v2.2.0-beta.28)
    done = 0

    def make(pair: Tuple[int, int]) -> Dict[str, Any]:
        """Draw one episode's card and send it to every server (a worker
        thread). Never raises: problems go in "errors"."""
        sn, en = pair
        label = f"S{sn:02d}E{en:02d}"
        r: Dict[str, Any] = {"pair": pair, "label": label, "data": None, "servers": [], "errors": [], "bg_from": ""}
        try:
            info = tmdb_eps.get(sn, {}).get(en) or {}
            targets = [(c, k[(sn, en)]) for c, k in keys if (sn, en) in k]
            ep_title = info.get("name") or next((e.get("title") for _c, e in targets if e.get("title")), "") or f"Episode {en}"
            bg, bg_from = info.get("still"), "TMDb"
            if not bg:
                bg, bg_from = server_still(targets, sent_rows)
            if not bg:
                bg, bg_from = fallback_bg, "the show's backdrop"
            if not bg:
                r["errors"].append(f"{label}: no episode still on TMDb or your media server and no backdrop on TMDb or your media server")
                return r
            try:
                with draw_slots:
                    data = design_card(preset_opts, bg, logo, title, year, sn, en, ep_title,
                                       season_names.get(sn, ""))
            except Exception as e:
                if bg_from in ("TMDb", "the show's backdrop") or not fallback_bg:
                    r["errors"].append(f"{label}: {e}")
                    return r
                # The server's picture couldn't be read (say a dead online
                # link from Jellyfin's lookup): the backdrop, as before.
                logger.info("[TITLE_CARDS] %s %s: %s failed (%s), using the show's backdrop",
                            title or item_key, label, bg_from, e)
                bg, bg_from = fallback_bg, "the show's backdrop"
                try:
                    with draw_slots:
                        data = design_card(preset_opts, bg, logo, title, year, sn, en, ep_title,
                                           season_names.get(sn, ""))
                except Exception as e2:
                    r["errors"].append(f"{label}: {e2}")
                    return r
            r["data"] = data
            r["bg_from"] = bg_from
            sent_cards: Dict[str, bytes] = {}

            def send(c, ep):
                sent_cards[c["server_id"]] = _send_designed(c, ep, data, preset_opts, preset_id, gid, tmdb_id,
                                                            tvdb_id, season_meta.setdefault(c["server_id"], {}),
                                                            saved_lists=saved_lists)
                try:
                    _keep_still(c["server_id"], ep["key"], bg)
                except Exception as e:  # the card went; only the note of its picture failed
                    logger.debug("[TITLE_CARDS] Keeping the still of %s on %s: %s", label, c["server_id"], e)

            r["servers"], errs = _send_to_all(targets, send, label)
            if r["servers"]:
                r["sent_card"] = sent_cards.get(r["servers"][0])
            r["errors"].extend(errs)
        except Exception as e:  # belt and braces: one card never stops the show
            r["errors"].append(f"{label}: {e}")
        return r

    def keep(r: Dict[str, Any]) -> None:
        nonlocal done
        out["errors"].extend(r["errors"])
        for sid in r["servers"]:
            per_server[sid] = per_server.get(sid, 0) + 1
        if r["servers"]:
            sn, en = r["pair"]
            drawn_on[r["bg_from"]] = drawn_on.get(r["bg_from"], 0) + 1
            out["sent"] += 1
            out["pairs"].append((sn, en))
            if out["preview"] is None:
                out["preview"] = r["data"]
            previews.add(r["label"], r.get("sent_card") or r["data"])
            try:
                mf.drop(gid, "tv", item_key, TITLE_CARD, follow_index(sn, en), reason="Replaced by a Simposter title card")
            except Exception as e:
                logger.debug("[TITLE_CARDS] Follow drop for %s: %s", r["label"], e)
        done += 1
        if progress:
            progress(done, len(pairs))

    started = time.monotonic()
    _in_order(pairs, make, keep, _CARDS_IN_FLIGHT)
    if len(pairs) > 1:
        logger.info("[TITLE_CARDS] %s: %d cards drawn and sent in %.0fs (%.1fs per card, up to %d at a time)",
                    title or item_key, len(pairs), time.monotonic() - started,
                    (time.monotonic() - started) / len(pairs), _CARDS_IN_FLIGHT)
    out["servers"] = list(per_server)
    if out["sent"]:
        _record_stamps([c for c, _k in keys])
        remember_show(gid, int(tmdb_id), preset_id, source)
        name = preset_id
        try:
            name = (db.get_preset(TITLECARD_TEMPLATE, preset_id) or {}).get("name") or preset_id
        except Exception:
            pass
        text = f"{out['sent']} title card{'s' if out['sent'] != 1 else ''} made with {name}"
        for c in able:
            if not per_server.get(c["server_id"]):
                continue
            try:
                db.record_poster_history(str(c["rating_key"]), str(c.get("library_id") or "") or None, title, year,
                                         TITLECARD_TEMPLATE, preset_id, "title_cards_sent", source=source,
                                         server_id=c["server_id"], piece=TITLE_CARD, detail=text,
                                         card_previews=previews.previews(out["sent"]))
            except Exception as e:
                logger.debug("[TITLE_CARDS] History line for %s on %s: %s", title, c["server_id"], e)
    logger.info("[TITLE_CARDS] %s: made %d of %d title cards with design %s (%d error(s))",
                title or item_key, out["sent"], out["total"], preset_id, len(out["errors"]))
    if drawn_on:
        logger.info("[TITLE_CARDS] %s: drawn on %s", title or item_key,
                    ", ".join(f"{k} ({n})" for k, n in drawn_on.items()))
    return out


def start_design(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], preset_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None, skip_followed: bool = False,
                 source: str = "manual") -> int:
    """render_cards in the background, in the same queue as imports. Returns 0
    when it starts now, else its place in the queue."""
    entry = {"args": (server_id, library_id, tmdb_id, tvdb_id, preset_id, only), "kind": "design",
             "kwargs": {"skip_followed": skip_followed, "source": source},
             "title_key": f"tv:{tmdb_id}", "label": f"Title cards: {_show_title(tmdb_id)}"}
    with _job_lock:
        if _job["running"]:
            _queue.append(entry)
            return len(_queue)
        _begin(entry)
    threading.Thread(target=_worker, args=(entry,), daemon=True, name="title-cards-design").start()
    return 0


# --- One card's refresh button (pr-116 edits) --------------------------------------

def refresh_one(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], season: int,
                episode: int) -> Dict[str, Any]:
    """The title window's refresh button on one episode's card: bring in the
    newest card where Simposter can, and read the servers' card again.

    - A card followed from a MediUX set: MediUX is read now, and the creator's
      card is sent again when it changed (or the server's card was changed
      outside Simposter), with the show's title card overlays when it has some.
    - A card made in Simposter with a title card preset: made again with that
      preset (the episode's newest TMDb still and name).
    - The server's own image: read again from the server; when the show's
      plan draws overlays on the server's cards, they are checked and drawn.

    Returns {action, text}; action: sent | made | same | reread | none. Never raises."""
    from . import custom_posters, mediux_client, mediux_follow as mf
    sn, en = int(season), int(episode)
    out: Dict[str, Any] = {"action": "none", "text": ""}
    try:
        gid, copies, able = _able_copies(server_id, library_id, tmdb_id, tvdb_id)
        targets: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
        for c in able:
            try:
                ep = next((e for e in episodes(c["server_id"], c["rating_key"], refresh=True)
                           if int(e["season"]) == sn and int(e["episode"]) == en), None)
            except Exception as e:
                logger.debug("[TITLE_CARDS] Refresh: episodes on %s: %s", c["server_id"], e)
                ep = None
            if ep:
                targets.append((c, ep))
        if not targets:
            out["text"] = "None of your servers has this episode."
            return out
        for c, ep in targets:
            _forget_thumb(c["server_id"], ep["key"])
        item_key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
        follow = next((r for r in mf.list_for_item(gid, "tv", item_key) if r["piece"] == TITLE_CARD
                       and int(r["season_index"]) == follow_index(sn, en) and r["status"] == "following"), None)
        sent = {c["server_id"]: _sent_rows(c["server_id"]).get(str(ep["key"])) for c, ep in targets}
        changed = any((row or {}).get("changed_at") for row in sent.values())

        if follow:
            creator = follow.get("creator") or "the creator"
            sets = mediux_client.fetch_sets_now("show", int(tmdb_id)) if tmdb_id else None
            if sets is None:
                out.update(action="reread", text="MediUX couldn't be read just now, so I only read the card on "
                                                 "your server again.")
                return out
            s = next((x for x in sets if str(x.get("set_id")) == str(follow["set_id"])), None)
            cards = (s or {}).get("title_cards") or {}
            entry = ((cards.get(sn) or cards.get(str(sn)) or {}).get(en)
                     or (cards.get(sn) or cards.get(str(sn)) or {}).get(str(en)))
            if not entry:
                out.update(action="same", text=f"{creator}'s set has no card for this episode any more, "
                                               "so the card on your server stayed as it is.")
                return out
            if str(entry.get("image_id") or "") == str(follow.get("image_id") or "") and not changed and \
                    all(sent.values()):
                out.update(action="same", text=f"This is already {creator}'s newest card.")
                _refresh_overlays(gid, server_id, library_id, targets)
                return out
            res = import_cards(server_id, library_id, tmdb_id, tvdb_id, str(follow["set_id"]), only={(sn, en)},
                               set_entry=s, by_hand=follow.get("status_reason") == mf.BY_HAND, source="manual")
            if res["sent"]:
                out.update(action="sent", text=f"Sent {creator}'s newest card"
                           + (" with your overlays." if res.get("overlay_preset_id") else "."))
            else:
                out["text"] = "; ".join(res["errors"][:2]) or "Nothing was sent."
            return out

        made = [row for row in sent.values() if row and row.get("origin") == "made"]
        if made:
            preset = _made_preset(gid, tmdb_id, targets)
            if not preset:
                out.update(action="reread", text="This card was made in the designer without a saved design, "
                                                 "so I only read it again.")
                return out
            # v2.2.0-beta.33: "the episode's newest picture and name": TMDb is asked
            # again, not the show details and season kept for up to a day.
            from .tmdb_client import forget_cached
            if str(tmdb_id or "").isdigit():
                forget_cached([f"/tv/{tmdb_id}", f"/tv/{tmdb_id}/season/{sn}"])
            res = render_cards(server_id, library_id, tmdb_id, tvdb_id, preset, only={(sn, en)})
            if res["sent"]:
                out.update(action="made", text="Made this card again with your design and the episode's newest "
                                               "picture and name.")
            else:
                out["text"] = "; ".join(res["errors"][:2]) or "Nothing was sent."
            return out

        # The server's own image (or a MediUX card no longer followed).
        for c, ep in targets:
            current_thumb(c["server_id"], ep["key"], refresh=True)
        drew = _refresh_overlays(gid, server_id, library_id, targets)
        out.update(action="reread", text="Read the card on your server again"
                   + (", and checked its overlays." if drew else "."))
        return out
    except Exception as e:
        logger.warning("[TITLE_CARDS] Refresh of S%02dE%02d failed: %s", sn, en, e)
        out["text"] = f"The refresh didn't work: {e}"
        return out


def _made_preset(gid: Optional[str], tmdb_id, targets) -> Optional[str]:
    """The title card preset a card made in Simposter was made with."""
    from . import title_card_overlays as tco
    for c, ep in targets:
        row = tco._rows(c["server_id"], str(c["rating_key"])).get(str(ep["key"]))
        if row and row.get("template_id") == tco.DESIGNED and row.get("preset_id"):
            return str(row["preset_id"])
    try:
        for r in card_shows({int(tmdb_id)}):
            if not gid or r["group_id"] == gid:
                if r.get("preset_id"):
                    return str(r["preset_id"])
    except Exception:
        pass
    return None


def _refresh_overlays(gid: Optional[str], server_id: str, library_id: str, targets) -> bool:
    """Check (and draw) the overlays of this episode's cards. True when the
    show's plan has overlays on title cards."""
    from . import title_card_overlays as tco
    from .config import get_library_group_for
    group = get_library_group_for(server_id, str(library_id), "tv")
    if not group or not tco.group_setting(group):
        return False
    only = {}
    for c, ep in targets:
        only.setdefault((c["server_id"], str(c["rating_key"])), set()).add(str(ep["key"]))
    counts = tco.run_for_group(group, "apply", only=only)
    return bool(counts.get("checked"))


# --- Background job (the title window) ------------------------------------------

_job: Dict[str, Any] = {"running": False, "done": 0, "total": 0, "result": None, "title_key": None}
_job_lock = threading.Lock()
# v1.9.63: imports started while one runs wait here and run in order.
_queue: List[Dict[str, Any]] = []
# The last result per show, so a window waiting in the queue can show its own.
_results: Dict[str, Dict[str, Any]] = {}
_RESULTS_KEEP = 20


def job_status() -> Dict[str, Any]:
    with _job_lock:
        out = dict(_job)
        out["queued"] = [{"title_key": q["title_key"], "label": q["label"]} for q in _queue]
        out["results"] = dict(_results)
        return out


def start_import(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], set_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None, card_overlays: Optional[str] = None) -> int:
    """Run import_cards in the background, picked by hand (the title window).
    card_overlays: see import_cards. Returns 0 when it starts now, else its
    place in the queue (1 = next)."""
    entry = {"args": (server_id, library_id, tmdb_id, tvdb_id, set_id, only),
             "kwargs": {"card_overlays": card_overlays},
             "title_key": f"tv:{tmdb_id}", "label": f"Title cards: {_show_title(tmdb_id)}"}
    with _job_lock:
        if _job["running"]:
            _queue.append(entry)
            logger.info("[TITLE_CARDS] %s queued (%d waiting)", entry["label"], len(_queue))
            return len(_queue)
        _begin(entry)
    threading.Thread(target=_worker, args=(entry,), daemon=True, name="title-cards-import").start()
    return 0


def _begin(entry: Dict[str, Any]) -> None:
    """Make `entry` the running job. Hold _job_lock."""
    _job.update(running=True, done=0, total=0, result=None, title_key=entry["title_key"], label=entry["label"])


def _worker(entry: Dict[str, Any]) -> None:
    while entry:
        def prog(done, total):
            with _job_lock:
                _job.update(done=done, total=total)
        try:
            if entry.get("kind") == "design":
                res = render_cards(*entry["args"], progress=prog, **(entry.get("kwargs") or {}))
            else:
                res = import_cards(*entry["args"], progress=prog, by_hand=True, **(entry.get("kwargs") or {}))
        except Exception as e:  # import_cards doesn't raise; belt and braces
            res = {"sent": 0, "missing": 0, "total": 0, "errors": [str(e)]}
        # The page reads this as JSON: leave out the card image and the pairs' tuples.
        res = {k: v for k, v in res.items() if k != "preview"}
        with _job_lock:
            _results.pop(entry["title_key"], None)
            _results[entry["title_key"]] = res
            while len(_results) > _RESULTS_KEEP:
                _results.pop(next(iter(_results)))
            if _queue:
                entry = _queue.pop(0)
                _begin(entry)
            else:
                entry = None
                _job.update(running=False, result=res)


# --- New episodes (after a scan, a Sonarr import or a Tautulli "added") ---------
#
# A followed set's cards for episodes the servers didn't have yet are sent as
# soon as the episodes arrive, instead of waiting for the next follow check.
# Only shows with followed title cards are looked at, and only cards nobody
# has sent (or dropped) yet; a show with nothing pending costs one database
# read and no server or MediUX request.

_NEW_EP_RETRY_SECONDS = 15 * 60
_timers: Dict[str, threading.Timer] = {}
_timers_lock = threading.Lock()
_run_lock = threading.Lock()  # one new-episode run at a time (no double sends)


def _pending_cards(tmdb_ids: Optional[Set[int]], ask_mediux: bool) -> List[Dict[str, Any]]:
    """[{group_id, tmdb_id, set_id, set, pairs}] for followed title-card sets
    that have cards not yet sent. `ask_mediux` False reads the local set
    cache only (however old); True may ask MediUX once per show (24 h cache)."""
    from . import database as db, mediux_client, mediux_follow as mf
    mf.ensure_tables()
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT group_id, item_key, set_id, season_index, status FROM mediux_follows "
            "WHERE media_type='tv' AND piece=?", (TITLE_CARD,)).fetchall()
    have: Dict[Tuple[str, str], Set[int]] = {}
    sets_followed: Dict[Tuple[str, str], Set[str]] = {}
    for r in rows:
        k = (r["group_id"], r["item_key"])
        have.setdefault(k, set()).add(int(r["season_index"]))
        if r["status"] == "following" and r["set_id"]:
            sets_followed.setdefault(k, set()).add(str(r["set_id"]))
    out: List[Dict[str, Any]] = []
    for (gid, item_key), set_ids in sets_followed.items():
        if not item_key.startswith("tmdb:"):
            continue
        tmdb_id = int(item_key.split(":", 1)[1])
        if tmdb_ids is not None and tmdb_id not in tmdb_ids:
            continue
        from . import mediux_first
        if mediux_first.is_on(gid, "tv", tmdb_id):
            continue  # MediUX first picks each new episode's card by creator rank
        sets = mediux_client.get_show_sets(tmdb_id) if ask_mediux else mediux_client.cached_show_sets(tmdb_id)
        by_id = {str(x.get("set_id")): x for x in sets or []}
        for set_id in set_ids:
            s = by_id.get(set_id)
            if not s:
                continue
            pairs = {(int(n), int(e)) for n, eps in (s.get("title_cards") or {}).items() for e in (eps or {})
                     if follow_index(n, e) not in have[(gid, item_key)]}
            if pairs:
                out.append({"group_id": gid, "tmdb_id": tmdb_id, "set_id": set_id, "set": s, "pairs": pairs})
    return out


# Episodes Sonarr just imported a file for (v1.9.65), whose followed card is
# sent again: once about 2 minutes after the import, then once more 15 minutes
# later (a server can take a while to pick the new file up and reset its image).
# {tmdb_id: {(season, episode): (passes left, marked at)}}; in memory only.
_reimported: Dict[int, Dict[Tuple[int, int], Tuple[int, float]]] = {}
_reimported_lock = threading.Lock()
_REIMPORT_PASSES = 2
_REIMPORT_MAX_AGE = 2 * 3600


def _log_import_plan(tmdb_ids: Set[int], episodes: Set[Tuple[int, int]]) -> None:
    """One line per show saying what happens to each imported episode's card (v1.9.69)."""
    from . import database as db, mediux_follow as mf
    try:
        mf.ensure_tables()
        for t in tmdb_ids:
            with db.get_db() as conn:
                rows = conn.execute("SELECT season_index, status, creator FROM mediux_follows WHERE media_type='tv' "
                                    "AND piece=? AND item_key=?", (TITLE_CARD, f"tmdb:{int(t)}")).fetchall()
            if not rows:
                continue  # no title cards followed for this show
            by = {int(r["season_index"]): r for r in rows}
            parts = []
            for sn, en in sorted(episodes):
                r = by.get(follow_index(sn, en))
                lab = f"S{sn:02d}E{en:02d}"
                if r is None:
                    parts.append(f"{lab}: no card sent yet (sent if a followed set has one)")
                elif r["status"] == "following":
                    parts.append(f"{lab}: {r['creator'] or 'followed'}'s card goes out again")
                else:
                    parts.append(f"{lab}: card not followed ({r['status']}), left alone")
            if parts:
                logger.info("[TITLE_CARDS] %s, Sonarr import: %s. Check in about 2 minutes.",
                            _show_title(t), "; ".join(parts))
    except Exception as e:
        logger.debug("[TITLE_CARDS] Import plan log failed: %s", e)


def _mark_reimported(tmdb_ids: Set[int], episodes: Set[Tuple[int, int]]) -> None:
    now = time.time()
    with _reimported_lock:
        for t in tmdb_ids:
            d = _reimported.setdefault(int(t), {})
            for pair in episodes:
                d[(int(pair[0]), int(pair[1]))] = (_REIMPORT_PASSES, now)


def _take_reimported(tmdb_ids: Optional[Set[int]]) -> Dict[int, Set[Tuple[int, int]]]:
    """The re-imported episodes to resend now; each is kept for its next pass."""
    now = time.time()
    out: Dict[int, Set[Tuple[int, int]]] = {}
    with _reimported_lock:
        for t in list(_reimported):
            if tmdb_ids is not None and t not in tmdb_ids:
                continue
            d = _reimported[t]
            for pair, (left, at) in list(d.items()):
                if now - at > _REIMPORT_MAX_AGE or left <= 0:
                    d.pop(pair, None)
                    continue
                out.setdefault(t, set()).add(pair)
                if left - 1 <= 0:
                    d.pop(pair, None)
                else:
                    d[pair] = (left - 1, at)
            if not d:
                _reimported.pop(t, None)
    return out


def _resend_reimported(tmdb_ids: Optional[Set[int]], ask_mediux: bool, total: Dict[str, Any],
                       updated: List[str]) -> None:
    """Send again the followed cards of episodes that just got a new file.
    Whatever set a card follows (picked by hand, followed, or MediUX first's
    choice) is what goes back. Never raises."""
    from . import database as db, mediux_client, mediux_follow as mf
    todo = _take_reimported(tmdb_ids)
    if not todo:
        return
    for tmdb_id, pairs in todo.items():
        try:
            with db.get_db() as conn:
                rows = conn.execute(
                    "SELECT group_id, set_id, season_index FROM mediux_follows WHERE media_type='tv' AND piece=? "
                    "AND item_key=? AND status='following'", (TITLE_CARD, f"tmdb:{int(tmdb_id)}")).fetchall()
            by: Dict[Tuple[str, str], Set[Tuple[int, int]]] = {}
            for r in rows:
                pair = split_index(int(r["season_index"]))
                if pair in pairs and r["set_id"]:
                    by.setdefault((r["group_id"], str(r["set_id"])), set()).add(pair)
            if not by:
                continue
            sets = mediux_client.get_show_sets(tmdb_id) if ask_mediux else mediux_client.cached_show_sets(tmdb_id)
            by_id = {str(x.get("set_id")): x for x in sets or []}
            for (gid, set_id), want in by.items():
                s = by_id.get(set_id)
                member = mf._member_for_group(gid, "tv", tmdb_id) if s else None
                if not member:
                    continue
                res = import_cards(member[0], member[1], tmdb_id, None, set_id, only=want, set_entry=s,
                                   log_empty=False, reason="again")
                if not res["sent"]:
                    logger.info("[TITLE_CARDS] %s: card(s) for %s not sent again yet (%s)", _show_title(tmdb_id),
                                ", ".join(f"S{a:02d}E{b:02d}" for a, b in sorted(want)),
                                "episode not on the servers yet" if res["missing"] else
                                (res["errors"][0] if res["errors"] else "set has no card for it"))
                total["sent"] += res["sent"]
                total["errors"].extend(res["errors"][:3])
                if res["sent"]:
                    logger.info("[TITLE_CARDS] %s: sent %d title card(s) again after Sonarr imported a new file (%s)",
                                _show_title(tmdb_id), res["sent"],
                                ", ".join(f"S{a:02d}E{b:02d}" for a, b in sorted(want)))
                    _notify(tmdb_id, res, "again", gid, member)
        except Exception as e:
            total["errors"].append(f"tmdb {tmdb_id}: {e}")


def send_new_episodes(tmdb_ids: Optional[Set[int]] = None, ask_mediux: bool = False) -> Dict[str, Any]:
    """Send followed sets' cards for episodes that are on the servers now and
    weren't before. Returns {sent, missing, shows, errors}. Never raises."""
    from . import mediux_follow as mf
    total: Dict[str, Any] = {"sent": 0, "missing": 0, "shows": 0, "errors": []}
    updated: List[str] = []
    try:
        pending = _pending_cards(tmdb_ids, ask_mediux)
    except Exception as e:
        logger.warning("[TITLE_CARDS] New-episode check failed: %s", e)
        total["errors"].append(str(e))
        return total
    for p in pending:
        try:
            member = mf._member_for_group(p["group_id"], "tv", p["tmdb_id"])
            if not member:
                continue
            res = import_cards(member[0], member[1], p["tmdb_id"], None, p["set_id"], only=p["pairs"],
                               set_entry=p["set"], log_empty=False, reason="new_episode")
        except Exception as e:
            total["errors"].append(f"tmdb {p['tmdb_id']}: {e}")
            continue
        total["shows"] += 1
        total["sent"] += res["sent"]
        total["missing"] += res["missing"]
        if res["missing"]:
            logger.info("[TITLE_CARDS] %s: %d new card(s) from %s's set wait for their episode on your servers",
                        _show_title(p["tmdb_id"]), res["missing"], res.get("creator") or "the creator")
        total["errors"].extend(res["errors"][:3])
        if res["sent"]:
            _notify(p["tmdb_id"], res, "new_episode", p["group_id"], member)
    _resend_reimported(tmdb_ids, ask_mediux, total, updated)
    # Season posters a followed show set already has, for seasons that just arrived (v1.9.52).
    try:
        ns = mf.send_new_seasons(tmdb_ids, ask_mediux)
        total["missing"] += ns["missing"]
        total["errors"].extend(ns["errors"])
        updated.extend(ns["updated"])
    except Exception as e:
        total["errors"].append(f"new seasons: {e}")
    # Batch Edit's fill for new seasons and episodes, per show (pr-116 edits).
    # Before the library's fallbacks, so the show's own choice wins.
    try:
        from . import mediux_gaps
        fn = mediux_gaps.fill_new(tmdb_ids, ask_mediux)
        total["errors"].extend(fn["errors"])
        updated.extend(fn["updated"])
    except Exception as e:
        total["errors"].append(f"batch fill: {e}")
    # Fallback season posters and title cards for followed sets (v1.9.91, opt-in).
    try:
        from . import set_fallbacks
        fb = set_fallbacks.run_followed(tmdb_ids, ask_mediux)
        total["errors"].extend(fb["errors"])
        updated.extend(fb["updated"])
        dc = set_fallbacks.run_design_cards(tmdb_ids)
        total["errors"].extend(dc["errors"])
        total["sent"] += dc["sent"]
    except Exception as e:
        total["errors"].append(f"fallbacks: {e}")
    if total["errors"]:
        logger.info("[TITLE_CARDS] New-episode check: %d error(s), first: %s", len(total["errors"]),
                    total["errors"][0])
    if updated:
        try:
            from .api.notifications import send_mediux_follow_notification
            send_mediux_follow_notification(updated, [], total["errors"])
        except Exception as e:
            logger.debug("[TITLE_CARDS] Notification failed: %s", e)
    return total


def _notify(tmdb_id: int, res: Dict[str, Any], reason: str, group_id: Optional[str] = None,
            member: Optional[tuple] = None) -> None:
    """One notification per show with its card as a small picture (v1.9.68):
    "Title card for Dig (2026) S01E09 sent", with the show's library. Never raises."""
    try:
        from .api.notifications import send_title_card_notification
        from .notify_lines import library_name
        library = library_name(group_id=group_id, library_id=member[1] if member else None,
                               server_id=member[0] if member else None)
        send_title_card_notification(_show_title(tmdb_id), [f"S{a:02d}E{b:02d}" for a, b in sorted(res.get("pairs") or [])],
                                     res.get("servers") or [], reason, res.get("preview"), res.get("creator") or "",
                                     library=library)
    except Exception as e:
        logger.debug("[TITLE_CARDS] Notification failed: %s", e)


def _show_title(tmdb_id: int) -> str:
    from . import database as db
    try:
        with db.get_db() as conn:
            r = conn.execute("SELECT title FROM tv_cache WHERE tmdb_id=? LIMIT 1", (int(tmdb_id),)).fetchone()
        return (r[0] if r else None) or f"tmdb {tmdb_id}"
    except Exception:
        return f"tmdb {tmdb_id}"


def queue_new_episodes(tmdb_ids: Optional[Set[int]] = None, delay: float = 5.0, retry: bool = False) -> None:
    """Run send_new_episodes in the background after `delay` seconds. Calls for
    the same show (or for every show) while one is waiting are merged, so a
    season pack's dozen Sonarr imports make one check. `retry` runs it once
    more 15 minutes later when cards are still waiting for their episode (the
    server can take a while to pick a new file up)."""
    keys = ["*"] if tmdb_ids is None else [str(int(t)) for t in tmdb_ids]
    due = time.time() + delay
    with _timers_lock:
        # v1.9.66: a waiting run that is later than this one (the 15-minute
        # retry) is brought forward, so a Sonarr import while a retry waits
        # isn't held up until the retry.
        for k in list(keys):
            old = _timers.get(k)
            if old is not None and getattr(old, "due", 0) > due + 1 and set(getattr(old, "keys", [k])) <= set(keys):
                old.cancel()
                retry = retry or bool(getattr(old, "retry", False))
                for ok in getattr(old, "keys", [k]):
                    _timers.pop(ok, None)
        keys = [k for k in keys if k not in _timers]
        if not keys:
            return
        ids = None if keys == ["*"] else {int(k) for k in keys}

        def run():
            with _timers_lock:
                for k in keys:
                    _timers.pop(k, None)
            with _run_lock:
                res = send_new_episodes(ids, ask_mediux=ids is not None)
                if ids is None:  # after a scan: also look for cards changed on the servers
                    if check_changed()["changed"]:
                        from . import poster_drift
                        poster_drift.flush_notifications()
            if retry and (res["missing"] or _has_reimported(ids)):
                queue_new_episodes(ids, delay=_NEW_EP_RETRY_SECONDS, retry=False)

        t = threading.Timer(delay, run)
        t.daemon = True
        t.due, t.keys, t.retry = due, list(keys), retry
        for k in keys:
            _timers[k] = t
    t.start()


def _has_reimported(tmdb_ids: Optional[Set[int]]) -> bool:
    with _reimported_lock:
        return any(tmdb_ids is None or t in tmdb_ids for t in _reimported)


def tmdb_ids_for_show(tvdb_id=None, rating_key=None, server_id: Optional[str] = None) -> Set[int]:
    """TMDB ids of a show in the cache, by TVDB id or by its key on a server."""
    from . import database as db
    out: Set[int] = set()
    try:
        with db.get_db() as conn:
            if tvdb_id:
                out |= {int(r[0]) for r in conn.execute(
                    "SELECT DISTINCT tmdb_id FROM tv_cache WHERE tvdb_id=? AND tmdb_id IS NOT NULL", (int(tvdb_id),))}
            if not out and rating_key:
                sql = "SELECT DISTINCT tmdb_id FROM tv_cache WHERE rating_key=? AND tmdb_id IS NOT NULL"
                args: list = [str(rating_key)]
                if server_id:
                    sql += " AND COALESCE(server_id, 'plex-1')=?"
                    args.append(server_id)
                out |= {int(r[0]) for r in conn.execute(sql, args)}
    except Exception:
        pass
    return out


def _has_followed() -> bool:
    """Title cards or a show poster followed, or shows with Simposter's own
    cards (v1.9.92), or shows Batch Edit filled (pr-116 edits): new episodes
    may need something."""
    from . import mediux_follow as mf, mediux_gaps
    return has_followed_cards() or mf.has_followed_shows() or has_card_shows() or mediux_gaps.any_kept()


# v1.9.92: shows Simposter made title cards for with a preset, so their new
# episodes can get one too (Automatic sends, Title cards).
_SHOWS_TABLE = ("CREATE TABLE IF NOT EXISTS title_card_shows (group_id TEXT NOT NULL, tmdb_id INTEGER NOT NULL, "
                "preset_id TEXT, source TEXT, updated_at TEXT, PRIMARY KEY (group_id, tmdb_id))")


def remember_show(group_id: str, tmdb_id: int, preset_id: str, source: str) -> None:
    from . import database as db
    try:
        with db.get_db() as conn:
            conn.execute(_SHOWS_TABLE)
            conn.execute("INSERT OR REPLACE INTO title_card_shows (group_id, tmdb_id, preset_id, source, updated_at) "
                         "VALUES (?, ?, ?, ?, datetime('now'))", (group_id, int(tmdb_id), preset_id, source))
            conn.commit()
    except Exception as e:
        logger.debug("[TITLE_CARDS] Couldn't remember the show %s: %s", tmdb_id, e)


def card_shows(tmdb_ids: Optional[Set[int]] = None) -> List[Dict[str, Any]]:
    from . import database as db
    with db.get_db() as conn:
        conn.execute(_SHOWS_TABLE)
        rows = [dict(zip(("group_id", "tmdb_id", "preset_id", "source"), r)) for r in conn.execute(
            "SELECT group_id, tmdb_id, preset_id, source FROM title_card_shows").fetchall()]
    return [r for r in rows if tmdb_ids is None or int(r["tmdb_id"]) in tmdb_ids]


def has_card_shows() -> bool:
    try:
        return bool(card_shows())
    except Exception:
        return False


def has_followed_cards() -> bool:
    from . import database as db, mediux_follow as mf
    try:
        mf.ensure_tables()
        with db.get_db() as conn:
            return conn.execute("SELECT 1 FROM mediux_follows WHERE media_type='tv' AND piece=? "
                                "AND status='following' LIMIT 1", (TITLE_CARD,)).fetchone() is not None
    except Exception:
        return False


def on_new_show_episodes(tvdb_id=None, rating_key=None, server_id: Optional[str] = None,
                         episodes: Optional[Set[Tuple[int, int]]] = None) -> None:
    """A webhook said a show got new episodes. Cheap when nothing follows.
    `episodes` (Sonarr's import): those episodes got a new file, which can
    drop a card Simposter sent, so their followed cards are sent again."""
    from . import mediux_first, title_card_overlays
    managed = mediux_first.any_titles()
    overlays = title_card_overlays.any_configured()
    if not _has_followed() and not managed and not overlays:
        return
    ids = tmdb_ids_for_show(tvdb_id, rating_key, server_id)
    if not ids:
        logger.info("[TITLE_CARDS] No title card check: show not found in Simposter's TV cache (tvdb %s, key %s)",
                    tvdb_id, rating_key)
        return
    if overlays:
        # v1.9.128: overlays on the server's own cards of the new episodes.
        title_card_overlays.on_new_episodes(ids)
    if episodes and has_followed_cards():
        _mark_reimported(ids, episodes)
        _log_import_plan(ids, episodes)
    if ids and _has_followed():
        queue_new_episodes(ids, delay=120.0, retry=True)
    if ids and managed:
        for group_id, media_type, id_type, item_id in mediux_first.titles():
            tmdb = mediux_first._tmdb_for(media_type, id_type, item_id)
            if media_type == "tv" and tmdb in ids:
                mediux_first.queue(group_id, "tv", tmdb, int(item_id) if id_type == "tvdb" else None,
                                   delay=120.0, retry=True)


def after_scan() -> None:
    """End of a TV scan: send cards for episodes the scan may have found, and
    look for followed cards changed on the servers."""
    if _has_followed():
        queue_new_episodes(None, delay=5.0)
