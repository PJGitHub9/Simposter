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
# Longest 429 hold a request waits out; a longer one fails the request at once
# (these requests sit in front of the editor's poster list, so a struggling
# MediUX must not hold it up; a missed result is tried again later).
_RETRY_AFTER_CAP = 3
_TIMEOUT = 10
# A title whose MediUX requests failed (5xx, rate limit, unreachable) is skipped
# for _TITLE_RETRY_SECONDS. When _PAUSE_AFTER different titles fail in a row,
# MediUX is skipped for every title for _PAUSE_SECONDS. MediUX's edge cache can
# still answer for popular titles while its API is down, so one failure alone
# doesn't pause everything; any success resets the count.
_TITLE_RETRY_SECONDS = 600
_PAUSE_AFTER = 3
_PAUSE_SECONDS = 300
_paused_until = 0.0
_pause_reason = ""
_failed_titles: Dict[Tuple[str, int], float] = {}
_fail_streak = 0
_MAX_SEASONS = 60
_WORKERS = 6  # parallel requests per title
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
    """The original file. Every type MediUX uses (png, jpg, webp, avif, svg) is
    readable by the renderer (Pillow 12+ reads AVIF; SVG goes through cairosvg);
    MediUX's JPG copy isn't used, since logos and SVGs have none."""
    ext = str(extension or "").lower()
    if not re.match(r"^[a-z0-9]{2,5}$", ext):
        return "%s/assets/jpg/%s.jpg" % (IMG, image_id)
    return "%s/assets/original/%s.%s" % (IMG, image_id, ext)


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
    entry = {"url": image_url(iid, raw.get("extension")), "thumb": thumb_url(iid), "image_id": iid, "source": "mediux",
             "has_text": True, "language": lang, "mediux_set_id": set_id, "mediux_creator": creator}
    for k in ("width", "height"):
        if isinstance(raw.get(k), int):
            entry[k] = raw[k]
    return entry


class _Failed(Exception):
    pass


class _RateLimited(_Failed):
    """MediUX asked us to slow down (429); nothing is sent until the hold ends."""


class _Resp:
    """What callers read from a MediUX answer: status, headers, JSON body.
    Kept so the same answer can be reused (memo, ETag) without a request."""

    def __init__(self, status_code: int, headers: Dict[str, str], text: str):
        self.status_code = status_code
        self.headers = headers
        self.text = text

    def json(self) -> Any:
        return json.loads(self.text)


# MediUX asks clients to fetch each thing once per sync, to use ETags, and to
# wait the Retry-After a 429 gives (it slows down a client that asks for the
# same thing more than 5 times in 10 seconds). So:
# - an identical GET within _MEMO_SECONDS reuses the answer, and identical GETs
#   running at the same time share one request;
# - the last 200 for each path is stored with its ETag (mediux_etags) and sent
#   back as If-None-Match; a 304 reuses it;
# - a 429 holds every request until its Retry-After has passed. A caller that
#   would wait at most _RETRY_AFTER_CAP seconds waits; others fail at once
#   (_RateLimited) and are tried again later, as for any failure.
_MEMO_SECONDS = 300
_memo: Dict[str, Tuple[float, _Resp]] = {}
_memo_locks: Dict[str, threading.Lock] = {}
_memo_guard = threading.Lock()
_hold_until = 0.0
_RETRY_AFTER_DEFAULT = 30.0
_RETRY_AFTER_MAX = 600.0
_ETAG_KEEP_SECONDS = 30 * 86400


def held_seconds() -> float:
    """Seconds left on a 429 hold (0 when MediUX hasn't asked us to wait)."""
    return max(0.0, _hold_until - time.time())


def _etag_table(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS mediux_etags (path TEXT PRIMARY KEY, etag TEXT, body TEXT, "
                 "fetched_at REAL)")


def _etag_get(path: str) -> Optional[Tuple[str, str]]:
    try:
        with db.get_db() as conn:
            _etag_table(conn)
            row = conn.execute("SELECT etag, body FROM mediux_etags WHERE path=?", (path,)).fetchone()
        return (str(row[0]), str(row[1])) if row and row[0] else None
    except Exception:
        return None


def _etag_put(path: str, etag: str, body: str) -> None:
    try:
        now = time.time()
        with db.get_db() as conn:
            _etag_table(conn)
            conn.execute("INSERT OR REPLACE INTO mediux_etags VALUES (?,?,?,?)", (path, etag, body, now))
            if int(now) % 50 == 0:
                conn.execute("DELETE FROM mediux_etags WHERE fetched_at < ?", (now - _ETAG_KEEP_SECONDS,))
            conn.commit()
    except Exception as e:
        logger.debug("[MEDIUX] etag store failed: %s", e)


def _retry_after(r) -> float:
    try:
        v = float((r.headers or {}).get("Retry-After"))
        return min(max(v, 1.0), _RETRY_AFTER_MAX)
    except (TypeError, ValueError):
        return _RETRY_AFTER_DEFAULT


def _request(path: str) -> _Resp:
    """One GET to MediUX, honouring a 429 hold and the stored ETag."""
    global _hold_until
    while True:
        wait = held_seconds()
        if wait > 0:
            if wait > _RETRY_AFTER_CAP:
                raise _RateLimited("MediUX rate limit (asked to wait %d s)" % round(wait))
            time.sleep(wait)
        headers = _headers()
        stored = _etag_get(path)
        if stored:
            headers["If-None-Match"] = stored[0]
        try:
            r = _session.get(API + path, headers=headers, timeout=_TIMEOUT, allow_redirects=False)
        except requests.RequestException as e:
            raise _Failed(config.redact_secrets(str(e)))
        if r.status_code == 304 and stored:
            return _Resp(200, {"ETag": stored[0]}, stored[1])
        if r.status_code == 503:
            # MediUX's API is down (its Retry-After is ~30 s): don't wait for it.
            raise _Failed("MediUX is temporarily unavailable")
        if r.status_code == 429:
            _hold_until = max(_hold_until, time.time() + _retry_after(r))
            logger.info("[MEDIUX] MediUX asked us to slow down; waiting %d s before the next request",
                        round(held_seconds()))
            continue  # waits (short hold) or raises (long hold) at the top
        hdrs = {k: v for k, v in r.headers.items() if k.lower() in ("location", "etag")}
        if r.status_code == 200 and r.headers.get("ETag"):
            _etag_put(path, r.headers["ETag"], r.text)
        return _Resp(r.status_code, hdrs, r.text)


def _get(path: str, *, follow: bool = False, fresh: bool = False) -> _Resp:
    """GET api.mediux.io<path>. 404 is returned, other errors raise _Failed
    (_RateLimited for a 429). Redirects are never followed (lookups read
    Location). An identical GET in the last _MEMO_SECONDS is answered from
    memory unless `fresh`."""
    now = time.time()
    with _memo_guard:
        hit = _memo.get(path)
        lock = _memo_locks.setdefault(path, threading.Lock())
    if hit and not fresh and now - hit[0] < _MEMO_SECONDS:
        r = hit[1]
    else:
        with lock:  # identical requests running at once share one
            with _memo_guard:
                hit = _memo.get(path)
            if hit and not fresh and time.time() - hit[0] < _MEMO_SECONDS:
                r = hit[1]
            else:
                r = _request(path)
                with _memo_guard:
                    _memo[path] = (time.time(), r)
                    if len(_memo) > 4000:
                        cut = time.time() - _MEMO_SECONDS
                        for k in [k for k, (t, _) in _memo.items() if t < cut]:
                            _memo.pop(k, None)
                            _memo_locks.pop(k, None)
    if r.status_code == 404 or (r.status_code in (301, 302, 307, 308) and not follow):
        return r
    if r.status_code >= 300:
        raise _Failed("MediUX returned HTTP %d" % r.status_code)
    return r


def _json(path: str, fresh: bool = False) -> Any:
    r = _get(path, fresh=fresh)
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
                info: Dict[str, Dict[str, Any]],
                season_episodes: Optional[Dict[int, List[dict]]] = None) -> List[Dict[str, Any]]:
    """Group a title's assets by the set they belong to: one poster and backdrop
    per set (the first of each), season posters by season number, and (shows,
    v1.9.24) episode title cards as {season: {episode: entry}}."""
    sets: Dict[str, Dict[str, Any]] = {}

    def slot(raw: dict) -> Optional[Dict[str, Any]]:
        sid = str(((raw or {}).get("set") or {}).get("id") or "")
        if not sid:
            # Uploaded on its own, not in a set (common for logos): its own entry.
            iid = str((raw or {}).get("id") or "")
            if not iid:
                return None
            sid = "asset-" + iid
        if sid not in sets:
            creator = str(((raw.get("creator") or {}).get("username")) or "")
            meta = info.get(sid, {})
            sets[sid] = {"set_id": sid, "title": meta.get("title", ""), "creator": creator,
                         "popularity": meta.get("popularity", 0.0),
                         "date_updated": meta.get("date_updated") or str(raw.get("updatedAt") or ""),
                         "poster": None, "backdrop": None, "logo": None, "square_art": None,
                         "thumb": None, "season_posters": {}, "title_cards": {}}
        return sets[sid]

    for key, field in (("posters", "poster"), ("backdrops", "backdrop"), ("logos", "logo"),
                       ("squareArts", "square_art"), ("thumbs", "thumb")):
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
    # /seasons/{id}/assets lists each episode's title cards with their set.
    for n, eps in (season_episodes or {}).items():
        for ep in eps or []:
            try:
                e_no = int((ep or {}).get("episodeNumber"))
            except (TypeError, ValueError):
                continue
            for raw in (ep or {}).get("titlecards") or []:
                s = slot(raw)
                if s is not None:
                    cards = s["title_cards"].setdefault(n, {})
                    if e_no not in cards:
                        e = _entry(raw, s["set_id"], s["creator"])
                        if e:
                            cards[e_no] = e
    out = [s for s in sets.values()
           if s["poster"] or s["backdrop"] or s["logo"] or s["square_art"] or s["thumb"] or s["season_posters"]
           or s["title_cards"]]
    out.sort(key=lambda x: x["date_updated"], reverse=True)
    out.sort(key=lambda x: x["popularity"], reverse=True)
    return out


def _fetch(media_type: str, tmdb_id: int) -> List[Dict[str, Any]]:
    """After the lookup, the title's assets, its sets and its details are
    fetched at the same time, then (shows) every season's posters at the same
    time, at most _WORKERS requests at once. A failed request fails the title."""
    from concurrent.futures import ThreadPoolExecutor
    family = "movies" if media_type == "movie" else "shows"
    mid = _lookup(family, tmdb_id)
    if mid is None:
        return []
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        f_assets = pool.submit(_json, "/%s/%d/assets" % (family, mid))
        f_info = pool.submit(_set_info, family, mid)
        f_detail = pool.submit(_json, "/%s/%d" % (family, mid))
        assets = f_assets.result() or {}
        info = f_info.result()
        detail = f_detail.result() or {}
        season_assets: Dict[int, List[dict]] = {}
        season_episodes: Dict[int, List[dict]] = {}
        if family == "movies":
            # A film's posters from its collection's sets: their download counts
            # are on the collection, so read those too (ranking by popularity).
            cid = (detail.get("collection") or {}).get("id")
            if isinstance(cid, int):
                for k, v in _set_info("collections", cid).items():
                    info.setdefault(k, v)
        else:
            jobs = {}
            for season in (detail.get("seasons") or [])[:_MAX_SEASONS]:
                try:
                    n, sid = int(season.get("seasonNumber")), int(season.get("id"))
                except (TypeError, ValueError, AttributeError):
                    continue
                jobs[n] = pool.submit(_json, "/seasons/%d/assets" % sid)
            for n, f in jobs.items():
                res = f.result() or {}
                season_assets[n] = res.get("posters") or []
                season_episodes[n] = res.get("episodes") or []
    return _build_sets(assets, season_assets, info, season_episodes)


def _entries_have_ids(sets: List[Dict[str, Any]]) -> bool:
    """False if any cached entry predates "image_id" (following needs it)."""
    for x in sets:
        entries = [x.get(k) for k in ("poster", "backdrop", "logo", "square_art", "thumb")]
        entries += list((x.get("season_posters") or {}).values())
        if any(isinstance(e, dict) and "image_id" not in e for e in entries):
            return False
    return True


def _read_cache(media_type: str, tmdb_id: int, any_age: bool = False) -> Optional[List[Dict[str, Any]]]:
    try:
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS mediux_sets (media_type TEXT, tmdb_id INTEGER, "
                         "sets_json TEXT, fetched_at REAL, PRIMARY KEY(media_type, tmdb_id))")
            row = conn.execute("SELECT sets_json, fetched_at FROM mediux_sets WHERE media_type=? AND tmdb_id=?",
                               (media_type, tmdb_id)).fetchone()
        if row and (any_age or time.time() - float(row[1]) < CACHE_SECONDS):
            sets = json.loads(row[0])
            if sets and any("logo" not in x for x in sets):
                return None  # cached before logos/square art/thumbs were kept
            if sets and not _entries_have_ids(sets):
                return None  # cached before entries carried their image id
            if media_type in ("tv", "show") and sets and any("title_cards" not in x for x in sets):
                return None  # cached before title cards were kept (v1.9.24)
            # JSON turns int season keys into strings
            for s in sets:
                s["season_posters"] = {int(k): v for k, v in (s.get("season_posters") or {}).items()}
                s["title_cards"] = {int(k): {int(e): c for e, c in (v or {}).items()}
                                    for k, v in (s.get("title_cards") or {}).items()}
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


def _record_failure(key: Tuple[str, int], reason: str) -> bool:
    """Remember a failed title; True when this pauses MediUX for every title."""
    global _paused_until, _pause_reason, _fail_streak
    now = time.time()
    _failed_titles[key] = now
    if len(_failed_titles) > 2000:
        for k in [k for k, t in _failed_titles.items() if now - t > _TITLE_RETRY_SECONDS]:
            _failed_titles.pop(k, None)
    _fail_streak += 1
    if _fail_streak >= _PAUSE_AFTER:
        _paused_until = now + _PAUSE_SECONDS
        _pause_reason = reason
        _fail_streak = 0
        return True
    return False


def _record_success(key: Tuple[str, int]) -> None:
    global _fail_streak
    _fail_streak = 0
    _failed_titles.pop(key, None)


def _get_sets(media_type: str, tmdb_id: int, force: bool = False,
              strict: bool = False) -> Optional[List[Dict[str, Any]]]:
    """A title's sets (cached 24 h). `force` skips the cache (the follow job).
    `strict` returns None, not [], when MediUX couldn't be read (disabled,
    paused, or the request failed), so a caller can tell "no sets" from
    "don't know"."""
    fail: Optional[List[Dict[str, Any]]] = None if strict else []
    if not is_enabled():
        return fail
    try:
        tmdb_id = int(tmdb_id)
    except (TypeError, ValueError):
        return fail
    if not force:
        cached = _read_cache(media_type, tmdb_id)
        if cached is not None:
            return cached
    with _locks_guard:
        lock = _locks.setdefault((media_type, tmdb_id), threading.Lock())
    with lock:
        if not force:
            cached = _read_cache(media_type, tmdb_id)
            if cached is not None:
                return cached
        key = (media_type, tmdb_id)
        now = time.time()
        if held_seconds() > _RETRY_AFTER_CAP:
            logger.debug("[MEDIUX] %s %s: skipped, MediUX asked us to wait", media_type, tmdb_id)
            return fail
        if now < _paused_until:
            logger.debug("[MEDIUX] %s %s: skipped, MediUX keeps failing (%s)", media_type, tmdb_id, _pause_reason)
            return fail
        if not force and now - _failed_titles.get(key, 0) < _TITLE_RETRY_SECONDS:
            logger.debug("[MEDIUX] %s %s: skipped, it failed a few minutes ago", media_type, tmdb_id)
            return fail
        try:
            sets = _fetch(media_type, tmdb_id)
        except _RateLimited as e:
            logger.info("[MEDIUX] %s %s: %s; trying again later", media_type, tmdb_id, e)
            return fail
        except _Failed as e:
            if _record_failure(key, str(e)):
                logger.warning("[MEDIUX] %s %s: %s; several titles failed in a row, skipping MediUX for %d minutes",
                               media_type, tmdb_id, e, _PAUSE_SECONDS // 60)
            else:
                logger.warning("[MEDIUX] %s %s: %s; trying this title again in %d minutes",
                               media_type, tmdb_id, e, _TITLE_RETRY_SECONDS // 60)
            return fail
        _record_success(key)
        _write_cache(media_type, tmdb_id, sets)
        return sets


def fetch_sets_now(media_type: str, tmdb_id: int) -> Optional[List[Dict[str, Any]]]:
    """A title's sets read from MediUX now (the cache is refreshed), or None
    when MediUX couldn't be read. Used by the follow job."""
    return _get_sets(media_type, tmdb_id, force=True, strict=True)


# Feed of sets changed on a day. Only recent days are kept (older days 404)
# and a busy day can be cut short ("truncated").
FEED_INCOMPLETE = "*"


def changed_set_ids(since, until=None) -> Optional[set]:
    """Ids (as strings) of sets created or changed from `since` to `until`
    (dates, inclusive; until defaults to today), from /feeds/media-sets/{day}.
    None when MediUX is unavailable. If a day is missing (404) or truncated,
    the result also holds FEED_INCOMPLETE: the caller should re-read every
    followed set instead of trusting the list."""
    from datetime import date, timedelta
    until = until or date.today()
    out: set = set()
    day = since
    try:
        while day <= until:
            r = _get("/feeds/media-sets/%s" % day.isoformat())
            if r.status_code == 404:
                out.add(FEED_INCOMPLETE)
            else:
                try:
                    body = r.json()
                except ValueError:
                    raise _Failed("MediUX returned an unreadable feed")
                for x in (body.get("data") if isinstance(body, dict) else None) or []:
                    if isinstance(x, dict) and x.get("id") is not None:
                        out.add(str(x["id"]))
                if ((body.get("meta") or {}) if isinstance(body, dict) else {}).get("truncated"):
                    out.add(FEED_INCOMPLETE)
            day += timedelta(days=1)
    except _Failed as e:
        logger.info("[MEDIUX] Changed-sets feed unavailable (%s); trying again next run", e)
        return None
    return out


def get_movie_sets(tmdb_id: int) -> List[Dict[str, Any]]:
    return _get_sets("movie", tmdb_id)


def get_show_sets(tmdb_id: int) -> List[Dict[str, Any]]:
    return _get_sets("show", tmdb_id)


def cached_show_sets(tmdb_id: int) -> Optional[List[Dict[str, Any]]]:
    """A show's sets from the local cache, however old, without asking
    MediUX (None when not cached). For checks that run after every scan."""
    try:
        return _read_cache("show", int(tmdb_id), any_age=True)
    except (TypeError, ValueError):
        return None


def check_connection() -> Tuple[bool, str]:
    """Settings' Test button: can Simposter read MediUX? (No key involved.)"""
    try:
        data = _json("/movies/603", fresh=True)
    except _Failed as e:
        return False, str(e)
    if not isinstance(data, dict):
        return False, "MediUX answered, but not as expected"
    global _paused_until, _fail_streak
    _paused_until = 0.0
    _fail_streak = 0
    _failed_titles.clear()
    return True, "Connected to MediUX"


def check_key(key: str = "") -> Tuple[bool, str]:
    """Kept for older callers; MediUX needs no key now."""
    return check_connection()
