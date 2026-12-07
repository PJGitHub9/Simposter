# backend/mediux_client.py
"""MediUX (mediux.io community poster sets) client.

Uses MediUX's public REST API (https://api.mediux.io, docs at
https://docs.mediux.io/api; the old images.mediux.io GraphQL API is gone).
Reading public artwork needs no key: plain GET requests with no query string.
Images are built on https://img.mediux.io from the ids the API returns.

Per title: a lookup by TMDb id, the title's assets and its sets (download
counts for ranking; for a film also its collection's sets); for a show also the
show (its season ids) and each
season's assets. The result is cached 24 h in `mediux_sets`.

MediUX is only used when it's switched on (Settings -> Ratings & Lists,
`mediux.enabled`) and in the source order.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from . import config
from . import database as db

logger = logging.getLogger("simposter")

API = "https://api.mediux.io"
IMG = "https://img.mediux.io"
BASE = IMG  # kept for older callers
CACHE_SECONDS = 24 * 3600
_RETRY_WAITS = (2, 5)
_RETRY_AFTER_CAP = 15
_TIMEOUT = 20
_MAX_SEASONS = 60
# Originals a renderer can read as-is; anything else (e.g. avif) uses MediUX's JPG copy.
_RENDERABLE = {"png", "jpg", "jpeg", "webp"}
_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")
_LOC_RE = re.compile(r"/(movies|shows)/(\d+)/?$")

_locks: Dict[Tuple[str, int], threading.Lock] = {}
_locks_guard = threading.Lock()
_session = requests.Session()


def is_enabled() -> bool:
    try:
        s = db.get_ui_settings() or {}
        return bool((s.get("mediux") or {}).get("enabled"))
    except Exception:
        return False


def get_mediux_key() -> str:
    """Kept for older callers: a non-empty value means MediUX is switched on."""
    return "on" if is_enabled() else ""


def _headers() -> Dict[str, str]:
    return {"Accept": "application/json", "User-Agent": config.api_user_agent()}


def is_mediux_image_url(url: str) -> bool:
    """True only for https URLs on MediUX's image hosts."""
    from urllib.parse import urlparse
    try:
        u = urlparse(url)
        return u.scheme == "https" and (u.hostname or "").lower() in ("img.mediux.io", "images.mediux.io")
    except ValueError:
        return False


def auth_headers_for(url: str) -> Dict[str, str]:
    """MediUX images are public now; no header is needed."""
    return {}


_LEGACY_RE = re.compile(r"^https://images\.mediux\.io/assets/([A-Za-z0-9-]+)")
_legacy_cache: Dict[str, str] = {}


def translate_legacy(url: str) -> str:
    """An old images.mediux.io asset URL (saved in presets, History, Overlay
    Refresh records) as its img.mediux.io address; the image ids carried over.
    The original's type isn't in the old URL, so try PNG, then JPG, then fall
    back to MediUX's JPG copy. Any other URL is returned unchanged."""
    m = _LEGACY_RE.match(url or "")
    if not m:
        return url
    iid = m.group(1)
    if iid in _legacy_cache:
        return _legacy_cache[iid]
    found = None
    for ext in ("png", "jpg", "webp"):
        cand = "%s/assets/original/%s.%s" % (IMG, iid, ext)
        try:
            r = _session.head(cand, headers=_headers(), timeout=_TIMEOUT, allow_redirects=False)
        except requests.RequestException:
            break
        if r.status_code == 200:
            found = cand
            break
    result = found or "%s/assets/jpg/%s.jpg" % (IMG, iid)
    if found or len(_legacy_cache) < 5000:
        _legacy_cache[iid] = result
    return result


def image_url(image_id: str, extension: str) -> str:
    ext = str(extension or "").lower()
    if ext in _RENDERABLE:
        return "%s/assets/original/%s.%s" % (IMG, image_id, ext)
    return "%s/assets/jpg/%s.jpg" % (IMG, image_id)


def thumb_url(image_id: str) -> str:
    return "%s/assets/w300/%s.avif" % (IMG, image_id)


def _entry(raw: Any, set_id: str, creator: str) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    iid = str(raw.get("id") or "")
    if not _ID_RE.match(iid):
        return None
    lang = raw.get("language")
    lang = None if not lang or lang == "xx" else str(lang)
    entry = {"url": image_url(iid, raw.get("extension")), "thumb": thumb_url(iid), "source": "mediux",
             "has_text": True, "language": lang, "mediux_set_id": set_id, "mediux_creator": creator}
    for k in ("width", "height"):
        if isinstance(raw.get(k), int):
            entry[k] = raw[k]
    return entry


class _Failed(Exception):
    pass


def _get(path: str, *, follow: bool = False) -> requests.Response:
    """GET api.mediux.io<path> with 429/503 retries. 404 is returned, other
    errors raise _Failed. Redirects are never followed (lookups read Location)."""
    waits = list(_RETRY_WAITS)
    while True:
        try:
            r = _session.get(API + path, headers=_headers(), timeout=_TIMEOUT, allow_redirects=False)
        except requests.RequestException as e:
            raise _Failed(config.redact_secrets(str(e)))
        if r.status_code in (429, 503):
            if not waits:
                raise _Failed("MediUX rate limit" if r.status_code == 429 else "MediUX is temporarily unavailable")
            wait = waits.pop(0)
            try:
                wait = min(float(r.headers.get("Retry-After")), _RETRY_AFTER_CAP)
            except (TypeError, ValueError):
                pass
            time.sleep(wait)
            continue
        if r.status_code == 404 or (r.status_code in (301, 302, 307, 308) and not follow):
            return r
        if r.status_code >= 300:
            raise _Failed("MediUX returned HTTP %d" % r.status_code)
        return r


def _json(path: str) -> Any:
    r = _get(path)
    if r.status_code == 404:
        return None
    try:
        body = r.json()
    except ValueError:
        raise _Failed("MediUX returned an unreadable response")
    return body.get("data") if isinstance(body, dict) else None


def _lookup(family: str, tmdb_id: int) -> Optional[int]:
    """MediUX's id for a TMDb id (a 302 to /{family}/{id}), or None."""
    r = _get("/%s/tmdb/%d" % (family, tmdb_id))
    if r.status_code == 404:
        return None
    m = _LOC_RE.search(str(r.headers.get("Location") or ""))
    if not m or m.group(1) != family:
        raise _Failed("MediUX lookup returned no title")
    return int(m.group(2))


def _set_info(family: str, mid: int) -> Dict[str, Dict[str, Any]]:
    """{set id: {title, popularity, date_updated}} from /{family}/{id}/sets."""
    out: Dict[str, Dict[str, Any]] = {}
    for s in _json("/%s/%d/sets" % (family, mid)) or []:
        if isinstance(s, dict) and s.get("id") is not None:
            out[str(s["id"])] = {"title": str(s.get("title") or ""),
                                 "popularity": float(s.get("downloadCount") or 0),
                                 "date_updated": str(s.get("updatedAt") or "")}
    return out


def _build_sets(assets: Dict[str, Any], season_assets: Dict[int, List[dict]],
                info: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group a title's assets by the set they belong to: one poster and backdrop
    per set (the first of each), season posters by season number."""
    sets: Dict[str, Dict[str, Any]] = {}

    def slot(raw: dict) -> Optional[Dict[str, Any]]:
        sid = str(((raw or {}).get("set") or {}).get("id") or "")
        if not sid:
            return None
        if sid not in sets:
            creator = str(((raw.get("creator") or {}).get("username")) or "")
            meta = info.get(sid, {})
            sets[sid] = {"set_id": sid, "title": meta.get("title", ""), "creator": creator,
                         "popularity": meta.get("popularity", 0.0),
                         "date_updated": meta.get("date_updated") or str(raw.get("updatedAt") or ""),
                         "poster": None, "backdrop": None, "season_posters": {}}
        return sets[sid]

    for key, field in (("posters", "poster"), ("backdrops", "backdrop")):
        for raw in (assets or {}).get(key) or []:
            s = slot(raw)
            if s is not None and s[field] is None:
                s[field] = _entry(raw, s["set_id"], s["creator"])
    for n, raws in season_assets.items():
        for raw in raws or []:
            s = slot(raw)
            if s is not None and n not in s["season_posters"]:
                e = _entry(raw, s["set_id"], s["creator"])
                if e:
                    s["season_posters"][n] = e
    out = [s for s in sets.values() if s["poster"] or s["backdrop"] or s["season_posters"]]
    out.sort(key=lambda x: x["date_updated"], reverse=True)
    out.sort(key=lambda x: x["popularity"], reverse=True)
    return out


def _fetch(media_type: str, tmdb_id: int) -> List[Dict[str, Any]]:
    family = "movies" if media_type == "movie" else "shows"
    mid = _lookup(family, tmdb_id)
    if mid is None:
        return []
    assets = _json("/%s/%d/assets" % (family, mid)) or {}
    info = _set_info(family, mid)
    season_assets: Dict[int, List[dict]] = {}
    if family == "movies":
        # A film's posters from its collection's sets: their download counts are
        # on the collection, so read those too (ranking by popularity).
        movie = _json("/movies/%d" % mid) or {}
        cid = (movie.get("collection") or {}).get("id")
        if isinstance(cid, int):
            for k, v in _set_info("collections", cid).items():
                info.setdefault(k, v)
    if family == "shows":
        show = _json("/shows/%d" % mid) or {}
        for season in (show.get("seasons") or [])[:_MAX_SEASONS]:
            try:
                n, sid = int(season.get("seasonNumber")), int(season.get("id"))
            except (TypeError, ValueError, AttributeError):
                continue
            season_assets[n] = (_json("/seasons/%d/assets" % sid) or {}).get("posters") or []
    return _build_sets(assets, season_assets, info)


def _read_cache(media_type: str, tmdb_id: int) -> Optional[List[Dict[str, Any]]]:
    try:
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS mediux_sets (media_type TEXT, tmdb_id INTEGER, "
                         "sets_json TEXT, fetched_at REAL, PRIMARY KEY(media_type, tmdb_id))")
            row = conn.execute("SELECT sets_json, fetched_at FROM mediux_sets WHERE media_type=? AND tmdb_id=?",
                               (media_type, tmdb_id)).fetchone()
        if row and time.time() - float(row[1]) < CACHE_SECONDS:
            sets = json.loads(row[0])
            # JSON turns int season keys into strings
            for s in sets:
                s["season_posters"] = {int(k): v for k, v in (s.get("season_posters") or {}).items()}
            return sets
    except Exception as e:
        logger.debug("[MEDIUX] cache read failed: %s", config.redact_secrets(str(e)))
    return None


def _write_cache(media_type: str, tmdb_id: int, sets: List[Dict[str, Any]]) -> None:
    try:
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS mediux_sets (media_type TEXT, tmdb_id INTEGER, "
                         "sets_json TEXT, fetched_at REAL, PRIMARY KEY(media_type, tmdb_id))")
            conn.execute("INSERT OR REPLACE INTO mediux_sets VALUES (?,?,?,?)",
                         (media_type, tmdb_id, json.dumps(sets), time.time()))
    except Exception as e:
        logger.debug("[MEDIUX] cache write failed: %s", config.redact_secrets(str(e)))


def _get_sets(media_type: str, tmdb_id: int) -> List[Dict[str, Any]]:
    if not is_enabled():
        return []
    try:
        tmdb_id = int(tmdb_id)
    except (TypeError, ValueError):
        return []
    cached = _read_cache(media_type, tmdb_id)
    if cached is not None:
        return cached
    with _locks_guard:
        lock = _locks.setdefault((media_type, tmdb_id), threading.Lock())
    with lock:
        cached = _read_cache(media_type, tmdb_id)
        if cached is not None:
            return cached
        try:
            sets = _fetch(media_type, tmdb_id)
        except _Failed as e:
            logger.warning("[MEDIUX] %s %s: %s; skipping MediUX for this title", media_type, tmdb_id, e)
            return []
        _write_cache(media_type, tmdb_id, sets)
        return sets


def get_movie_sets(tmdb_id: int) -> List[Dict[str, Any]]:
    return _get_sets("movie", tmdb_id)


def get_show_sets(tmdb_id: int) -> List[Dict[str, Any]]:
    return _get_sets("show", tmdb_id)


def check_connection() -> Tuple[bool, str]:
    """Settings' Test button: can Simposter read MediUX? (No key involved.)"""
    try:
        data = _json("/movies/603")
    except _Failed as e:
        return False, str(e)
    if not isinstance(data, dict):
        return False, "MediUX answered, but not as expected"
    return True, "Connected to MediUX"


def check_key(key: str = "") -> Tuple[bool, str]:
    """Kept for older callers; MediUX needs no key now."""
    return check_connection()
