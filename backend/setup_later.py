"""Setup's "Try it" sends that a server missed (v2.3.0-beta.12).

A new install sends its first titles while the libraries are still being read,
so a server read last doesn't know the title yet. What was sent, and to whom it
still has to go, is kept; when that server's library has been read, it gets the
same poster. Only the titles picked and confirmed in the setup are in here."""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Dict, List

from . import database as db
from .config import logger

# "app.": saving Settings keeps it (database._KEPT_SETTINGS_PREFIXES).
_KEY = "app.setup_send_later"
_KEEP_SECONDS = 3 * 86400  # a title that server doesn't have at all
_lock = threading.Lock()   # the stored list
_run = threading.Lock()    # one run at a time


def _load() -> List[Dict[str, Any]]:
    try:
        return [e for e in json.loads(db.get_setting(_KEY) or "[]") if isinstance(e, dict)]
    except Exception:
        return []


def _save(rows: List[Dict[str, Any]]) -> None:
    db.set_setting(_KEY, json.dumps(rows))


def add(entry: Dict[str, Any]) -> List[str]:
    """Keep a send for the servers of the title's group it didn't go to
    (`sent_to` are the ones it did). Returns their ids."""
    from . import custom_posters
    _gid, members = custom_posters.group_members(entry["server_id"], str(entry["library_id"]), entry["media_type"])
    sent = set(entry.pop("sent_to", None) or []) | {entry["server_id"]}
    waiting = [s for s in dict.fromkeys(str(m[0]) for m in members) if s not in sent]
    if not waiting:
        return []
    entry["mode"] = _mode(entry)
    with _lock:
        same = lambda e: all(e.get(k) == entry.get(k) for k in ("media_type", "library_id", "tmdb_id", "tvdb_id"))
        _save([e for e in _load() if not same(e)] + [{**entry, "waiting": waiting, "at": time.time()}])
    check_async()
    return waiting


def _mode(e: Dict[str, Any]) -> str:
    """The title's poster plan now; '' when unknown."""
    try:
        from . import poster_mode
        return poster_mode.effective_for_item(e["server_id"], str(e.get("rating_key") or ""), e["library_id"],
                                              e["media_type"] == "tv", tmdb_id=e.get("tmdb_id"), tvdb_id=e.get("tvdb_id"))[0]
    except Exception:
        return ""


def _send(e: Dict[str, Any], copy: Dict[str, Any]) -> str:
    """Send one kept title to one copy. '' when it went, else why not."""
    is_tv = e["media_type"] == "tv"
    sid, key = copy["server_id"], copy["rating_key"]
    if e["how"] == "mediux":
        from . import mediux_follow
        choice = ({"template_id": "uniformlogo", "preset_id": e["preset_id"]}
                  if e.get("with_overlays") and e.get("preset_id") else None)
        out = mediux_follow.import_set(e["server_id"], e["library_id"], e["media_type"], e.get("tmdb_id"),
                                       e.get("tvdb_id"), e["set_id"], ["poster"], bool(e.get("with_overlays")),
                                       overlay_preset=choice, only_servers=[sid])
        return "" if out.get("sent") else "; ".join(out.get("errors") or []) or "nothing was sent"
    if e["how"] == "overlay":
        from . import overlay_only
        r = overlay_only.apply_for_item(sid, key, str(copy["library_id"]), is_tv, "uniformlogo", e["preset_id"],
                                        "manual", None, None, True)
        return "" if r.get("status") == "ok" else r.get("reason") or str(r.get("status"))
    from .api.batch import api_batch_movies, api_batch_tv_shows
    from .schemas import MovieBatchRequest, TVShowBatchRequest
    body = dict(rating_keys=[key], template_id="uniformlogo", preset_id=e["preset_id"], options={},
                send_to_plex=sid == "plex-1", library_id=str(copy["library_id"]), source_server_id=sid,
                targets=[] if sid == "plex-1" else [sid], include_leave_alone=True,
                send_logos_to_plex=bool(e.get("logos")))
    out = (api_batch_tv_shows(TVShowBatchRequest(**body, include_seasons=False)) if is_tv
           else api_batch_movies(MovieBatchRequest(**body)))
    if out.get("still_running"):
        return "busy"
    r = (out.get("results") or [{}])[0]
    return "" if r.get("status") not in ("error", "no_poster_available", None) else r.get("error") or r.get("reason") or "it failed"


def check() -> int:
    """Send what a server can take by now. Returns how many posters went out."""
    from .mediux_follow import _copies
    from .media_server.registry import get_server_label
    if not _load():
        return 0
    n = 0
    with _run:
        for e in _load():
            try:
                _gid, copies = _copies(e["server_id"], e["library_id"], e["media_type"], e.get("tmdb_id"), e.get("tvdb_id"))
            except Exception as err:
                logger.warning("[SETUP] Couldn't look up %s: %s", e.get("title"), err)
                continue
            left = list(e.get("waiting") or [])
            for sid in list(left):
                copy = next((c for c in copies if c["server_id"] == sid), None)
                if not copy:
                    continue
                # Changed since the setup, or this copy got a poster already: that wins.
                if db.poster_already_sent(sid, copy["rating_key"]) or _mode(e) != e.get("mode"):
                    left.remove(sid)
                    continue
                try:
                    why = _send(e, copy)
                except Exception as err:
                    why = str(err)
                if why == "busy":  # another batch: the next scan or start tries again
                    continue
                left.remove(sid)
                if why:
                    logger.warning("[SETUP] %s wasn't sent to %s after its scan: %s", e.get("title"), get_server_label(sid), why)
                else:
                    n += 1
                    logger.info("[SETUP] %s, picked in the setup, was sent to %s now that its library is read",
                                e.get("title"), get_server_label(sid))
            with _lock:
                rows = []
                for x in _load():
                    if x.get("at") == e.get("at") and x.get("tmdb_id") == e.get("tmdb_id") and x.get("tvdb_id") == e.get("tvdb_id"):
                        if not left or time.time() - float(e.get("at") or 0) > _KEEP_SECONDS:
                            continue
                        x = {**x, "waiting": left}
                    rows.append(x)
                _save(rows)
    return n


def check_async() -> None:
    """After a library was read. Never raises, and costs nothing when nothing waits."""
    try:
        if _load():
            threading.Thread(target=check, daemon=True, name="setup-later").start()
    except Exception as e:
        logger.debug("[SETUP] %s", e)
