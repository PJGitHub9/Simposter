"""Episode title cards from MediUX (Simposter v2, v1.9.24).

A MediUX show set can carry one title card (16:9) per episode. On Plex a
title card is the episode's thumb (uploaded like a poster); on Jellyfin and
Emby it is the episode's Primary image. Silo isn't supported (episode images
unverified there).

Imported cards are followed like the other pieces: one mediux_follows row per
episode, piece "title_card", season_index = season * 1000 + episode (the
table has no episode column; episodes stay under 1000). The daily follow
check re-sends a card the creator changed and adds cards the creator added.

No History rows: a show can have hundreds of episodes, and History is one
row per poster. Each import writes one log line.
"""
from __future__ import annotations

import io
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("simposter")

TITLE_CARD = "title_card"
SERVER_TYPES = ("plex", "jellyfin", "emby")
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


def _able_copies(server_id: str, library_id: str, tmdb_id, tvdb_id):
    from . import mediux_follow as mf
    gid, copies = mf._copies(server_id, str(library_id), "tv", tmdb_id, tvdb_id)
    for c in copies:
        c["type"] = mf._server_type(c["server_id"])
    return gid, copies, [c for c in copies if c["type"] in SERVER_TYPES]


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
        for ep in eps:
            row = seasons.setdefault(ep["season"], {}).setdefault(
                ep["episode"], {"episode": ep["episode"], "title": ep.get("title") or "", "keys": {}})
            row["keys"][c["server_id"]] = ep["key"]
            if not row["title"]:
                row["title"] = ep.get("title") or ""
    others = [c["server_id"] for c in copies if c not in able]
    return {"servers": servers, "not_supported": others, "errors": errors,
            "seasons": [{"season": n, "episodes": [eps[e] for e in sorted(eps)]} for n, eps in sorted(seasons.items())]}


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


# --- Import --------------------------------------------------------------------

def _send(copy_type: str, server_id: str, item_id: str, data: bytes) -> None:
    from .media_server.base import ImageType
    from .api.save import normalize_backdrop_for_plex
    client = _client(server_id)
    if client is None:
        raise ValueError(f"server {server_id} isn't configured")
    payload, ctype = normalize_backdrop_for_plex(data, for_plex=copy_type == "plex")
    client.upload_image(str(item_id), ImageType.POSTER, payload, ctype)
    _forget_thumb(server_id, item_id)


def import_cards(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], set_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None, set_entry: Optional[Dict[str, Any]] = None,
                 progress=None) -> Dict[str, Any]:
    """Send a show set's title cards to every copy of the show that can take
    them (only the (season, episode) pairs in `only`, when given) and follow
    each card sent. Returns {sent, missing, total, errors}. Never raises."""
    from . import custom_posters, mediux_follow as mf
    out: Dict[str, Any] = {"sent": 0, "missing": 0, "total": 0, "errors": []}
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
        out["errors"].append("Title cards go to Plex, Jellyfin and Emby; none of them has this show")
        return out
    item_key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
    title = copies[0].get("title") or ""
    creator = s.get("creator") or ""
    keys: List[Tuple[Dict[str, Any], Dict[Tuple[int, int], str]]] = []
    for c in able:
        try:
            keys.append((c, {(e["season"], e["episode"]): e["key"]
                             for e in episodes(c["server_id"], c["rating_key"], refresh=True)}))
        except Exception as e:
            out["errors"].append(f"episodes on {c['server_id']}: {e}")
    done = 0
    for (sn, en), entry in sorted(cards.items()):
        targets = [(c, k[(sn, en)]) for c, k in keys if (sn, en) in k]
        label = f"S{sn:02d}E{en:02d}"
        if not targets:
            out["missing"] += 1
        else:
            try:
                data = custom_posters.download(entry["url"])
            except Exception as e:
                out["errors"].append(f"{label}: {e}")
                data = None
            ok = False
            for c, ep_key in targets if data else []:
                try:
                    _send(c["type"], c["server_id"], ep_key, data)
                    ok = True
                except Exception as e:
                    out["errors"].append(f"{label} on {c['server_id']}: {getattr(e, 'detail', e)}")
            if ok:
                out["sent"] += 1
                mf.follow(gid, "tv", item_key, TITLE_CARD, follow_index(sn, en), str(set_id), creator,
                          entry.get("image_id") or "", False, title)
        done += 1
        if progress:
            progress(done, len(cards))
    logger.info("[TITLE_CARDS] %s: sent %d of %d title cards from %s's set %s (%d not on your servers, %d error(s))",
                title or item_key, out["sent"], out["total"], creator or "?", set_id, out["missing"], len(out["errors"]))
    if out["sent"]:
        mf.schedule_check()
    return out


# --- Background job (the title window) ------------------------------------------

_job: Dict[str, Any] = {"running": False, "done": 0, "total": 0, "result": None, "title_key": None}
_job_lock = threading.Lock()


def job_status() -> Dict[str, Any]:
    with _job_lock:
        return dict(_job)


def start_import(server_id: str, library_id: str, tmdb_id: int, tvdb_id: Optional[int], set_id: str,
                 only: Optional[Set[Tuple[int, int]]] = None) -> bool:
    """Run import_cards in the background. False if an import is running."""
    with _job_lock:
        if _job["running"]:
            return False
        _job.update(running=True, done=0, total=0, result=None, title_key=f"tv:{tmdb_id}")

    def prog(done, total):
        with _job_lock:
            _job.update(done=done, total=total)

    def run():
        try:
            res = import_cards(server_id, library_id, tmdb_id, tvdb_id, set_id, only=only, progress=prog)
        except Exception as e:  # import_cards doesn't raise; belt and braces
            res = {"sent": 0, "missing": 0, "total": 0, "errors": [str(e)]}
        with _job_lock:
            _job.update(running=False, result=res)

    threading.Thread(target=run, daemon=True, name="title-cards-import").start()
    return True
