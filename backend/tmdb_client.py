# backend/tmdb_client.py
from typing import Dict, Any, List, Optional
import re
import time
import threading

import requests

from .config import logger, settings, redact_secrets, api_user_agent
from . import database as db

TMDB_API_BASE = "https://api.themoviedb.org/3"
TMDB_IMG_BASE = "https://image.tmdb.org/t/p"


class TMDBError(Exception):
    pass


# One pooled session so parallel batch workers reuse open connections
# instead of each doing a new DNS lookup + TLS handshake per request.
_session = requests.Session()
_session.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=16))
_RETRY_DELAYS = (2, 5)  # seconds before the 2nd and 3rd attempt


# ---------------------------------------------------------------------------
# Short-TTL response cache
# ---------------------------------------------------------------------------
# During live editing the manual editor fires a fresh /api/preview on every
# slider debounce (every ~400ms), and every one of those re-fetched movie
# details + images from TMDb from scratch, even though nothing about the
# movie itself changed -- just a slider value. That redundant call volume
# was also enough to trip _apply_rate_limit()'s sliding-window limiter,
# which sleeps synchronously (see below) when the window fills up -- so a
# burst of slider changes could turn into several seconds of blocked
# rendering with no image ever actually changing. Caching responses for a
# few minutes eliminates both the redundant network round-trips and the
# self-inflicted rate-limit stalls, with no risk of meaningfully stale data
# (nobody expects a movie's TMDb art to change minute-to-minute).
_response_cache_lock = threading.Lock()
_response_cache: Dict[tuple, tuple] = {}  # (path, frozenset(params)) -> (expires_at, data or _NotFound)
_RESPONSE_CACHE_TTL = 300  # seconds


# ---------------------------------------------------------------------------
# Longer cache in the database (v2.2.0-beta.33)
# ---------------------------------------------------------------------------
# The 5-minute memory cache above only kept successful answers. pj's log showed
# 3,616 requests a day for 49 seasons TMDb doesn't have (one asked 1,200 times:
# every title card in the season asked again), and 3,310 show-detail lookups
# for 259 shows, because a TV run lasts longer than 5 minutes and each show's
# copies on three servers are reached minutes apart. So show details
# (/tv/{id}) and seasons (/tv/{id}/season/{n}) are also kept in the tmdb_cache
# table, and so is "not found" (404). 429/5xx and connection errors are never
# kept. The first lookup after an update still asks TMDb, as before.
_DAY = 86400
_ON_AIR_TTL = 6 * 3600       # a show still airing: its details, or a season TMDb doesn't have yet
_SETTLED_DAYS = 14           # a season whose last episode aired this long ago is kept a day
_ENDED = ("Ended", "Canceled")
_TV_SHOW_RE = re.compile(r"^/tv/(\d+)$")
_TV_SEASON_RE = re.compile(r"^/tv/(\d+)/season/(\d+)$")


class _NotFound:
    """A remembered 404 in the memory cache."""
    __slots__ = ("path",)

    def __init__(self, path: str):
        self.path = path


def _not_found_error(path: str) -> "TMDBError":
    """The TMDBError a 404 raises, for a remembered one: status_code 404 and a
    requests.HTTPError with a 404 response as its cause (tmdb_render checks it),
    like _tmdb_get's own."""
    resp = requests.Response()
    resp.status_code = 404
    resp.url = f"{TMDB_API_BASE}{path}"
    cause = requests.HTTPError(f"404 Client Error: Not Found for url: {TMDB_API_BASE}{path}", response=resp)
    err = TMDBError(f"TMDb request failed: {cause}")
    err.status_code = 404
    err.__cause__ = cause
    return err


def _db_cacheable(path: str, params: Dict[str, Any]) -> bool:
    """Only show details and seasons, asked without extra parameters."""
    return not params and bool(_TV_SHOW_RE.match(path) or _TV_SEASON_RE.match(path))


def _local_midnight(day: str) -> Optional[float]:
    """Epoch seconds of 00:00 local time on a YYYY-MM-DD date, or None."""
    import datetime as _dt
    try:
        d = _dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return None
    return _dt.datetime(d.year, d.month, d.day).timestamp()


def _season_settled(data: Dict[str, Any]) -> bool:
    """True when every episode of the season has an air date and the last one
    aired _SETTLED_DAYS ago or more: its episodes, names and stills won't change
    within a day. A season on air isn't kept (a new episode's title card needs
    TMDb's newest still and name), as before."""
    import datetime as _dt
    eps = [e for e in data.get("episodes") or [] if isinstance(e, dict)]
    if not eps:
        return False
    try:
        last = max(_dt.date.fromisoformat(str(e.get("air_date") or "")[:10]) for e in eps)
    except ValueError:
        return False  # an episode without an air date: not settled
    return (_dt.date.today() - last).days >= _SETTLED_DAYS


def _show_status_known(tmdb_id: str) -> Optional[str]:
    """The show's TMDb status from what is already kept (memory, then the
    database), without asking TMDb. None when not known."""
    path = f"/tv/{tmdb_id}"
    with _response_cache_lock:
        cached = _response_cache.get((path, frozenset()))
    data = cached[1] if cached and not isinstance(cached[1], _NotFound) else None
    if data is None:
        try:
            row = db.tmdb_cache_get(path)
        except Exception:
            row = None
        data = row[1] if row and row[0] == 200 else None
    return str((data or {}).get("status") or "") or None


def _db_ttl(path: str, status: int, data: Optional[Dict[str, Any]], now: float) -> float:
    """When a stored answer expires (epoch seconds); <= now means don't store it."""
    show, season = _TV_SHOW_RE.match(path), _TV_SEASON_RE.match(path)
    if status == 404:
        if season and _show_status_known(season.group(1)) not in _ENDED + (None,):
            return now + _ON_AIR_TTL  # a new season of a show on air may appear sooner
        return now + _DAY
    if season:
        return now + _DAY if _season_settled(data or {}) else 0.0
    if show:
        if str((data or {}).get("status") or "") in _ENDED:
            return now + _DAY
        # On air: 6 hours, and never past the next episode's air date (the
        # "next episode" and "new season" values move then).
        expires = now + _ON_AIR_TTL
        nxt = _local_midnight(((data or {}).get("next_episode_to_air") or {}).get("air_date") or "")
        if nxt is not None:
            expires = min(expires, nxt)
        return expires
    return 0.0


def _trim(path: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """A season's answer without each episode's crew and guest stars (most of
    its size; nothing reads them). Both readers (get_tv_season_episodes and
    item_facts._tmdb_season) use only the episode number, name, still, air
    date, type and votes. Add a key back here if a new reader needs it."""
    if not _TV_SEASON_RE.match(path) or not isinstance(data, dict):
        return data
    eps = data.get("episodes")
    if not isinstance(eps, list):
        return data
    out = dict(data)
    out["episodes"] = [{k: v for k, v in e.items() if k not in ("crew", "guest_stars")} if isinstance(e, dict) else e
                       for e in eps]
    return out


def _remember(key: tuple, value: Any, expires_at: float) -> None:
    now = time.time()
    with _response_cache_lock:
        _response_cache[key] = (expires_at, value)
        # Opportunistic cleanup so this doesn't grow unbounded over a long-running process
        if len(_response_cache) > 500:
            expired = [k for k, v in _response_cache.items() if v[0] <= now]
            for k in expired:
                del _response_cache[k]


def _cached_tmdb_get(path: str, params: Dict[str, Any], force: bool = False) -> Dict[str, Any]:
    """_tmdb_get() with the caches above. force=True asks TMDb whatever is kept
    (and keeps the new answer)."""
    key = (path, frozenset((k, v) for k, v in params.items() if k != "api_key"))
    now = time.time()
    if not settings.TMDB_API_KEY:
        return _tmdb_get(path, params)  # raises, as before
    in_db = _db_cacheable(path, params)
    if not force:
        with _response_cache_lock:
            cached = _response_cache.get(key)
        if cached and cached[0] > now:
            if isinstance(cached[1], _NotFound):
                raise _not_found_error(path)
            return cached[1]
        if in_db:
            try:
                row = db.tmdb_cache_get(path)
            except Exception as e:
                logger.debug("[TMDB] Couldn't read the stored answer for %s: %s", path, e)
                row = None
            if row:
                status, body, expires_at = row
                if status == 404:
                    _remember(key, _NotFound(path), expires_at)
                    raise _not_found_error(path)
                if isinstance(body, dict):
                    _remember(key, body, min(now + _RESPONSE_CACHE_TTL, expires_at))
                    return body
    try:
        data = _tmdb_get(path, params)
    except TMDBError as e:
        if getattr(e, "status_code", None) != 404:
            raise  # 429/5xx/connection errors and the like: never kept
        expires_at = _db_ttl(path, 404, None, now) if in_db else now + _RESPONSE_CACHE_TTL
        _remember(key, _NotFound(path), expires_at)
        if in_db:
            try:
                db.tmdb_cache_put(path, 404, None, expires_at)
            except Exception as err:
                logger.debug("[TMDB] Couldn't store the 404 for %s: %s", path, err)
        raise
    data = _trim(path, data)
    expires_at = _db_ttl(path, 200, data, now) if in_db and isinstance(data, dict) else 0.0
    _remember(key, data, min(now + _RESPONSE_CACHE_TTL, expires_at) if expires_at > now else now + _RESPONSE_CACHE_TTL)
    if expires_at > now:
        try:
            db.tmdb_cache_put(path, 200, data, expires_at)
        except Exception as err:
            logger.debug("[TMDB] Couldn't store the answer for %s: %s", path, err)
    return data


def forget_cached(paths: Optional[List[str]] = None) -> int:
    """Drop kept TMDb answers for these paths (every one when None), so the
    next lookup asks TMDb: for "Refresh now" and "Clear cache"."""
    with _response_cache_lock:
        if paths is None:
            _response_cache.clear()
        else:
            wanted = set(paths)
            for k in [k for k in _response_cache if k[0] in wanted]:
                del _response_cache[k]
    try:
        return db.tmdb_cache_forget(None if paths is None else list(paths))
    except Exception as e:
        logger.debug("[TMDB] Couldn't drop the stored answers: %s", e)
        return 0


# Rate limiting: Track requests in a sliding window
_rate_limit_lock = threading.Lock()
_rate_limit_requests = []  # List of (timestamp,) tuples


def _apply_rate_limit():
    """Apply rate limiting based on UI settings (requests per 10 seconds)."""
    rate_limit = db.get_performance_int("tmdbRateLimit", 40)

    with _rate_limit_lock:
        now = time.time()
        window_start = now - 10.0  # 10 second window

        # Remove requests outside the window
        global _rate_limit_requests
        _rate_limit_requests = [ts for ts in _rate_limit_requests if ts > window_start]

        # Check if we're at the limit
        if len(_rate_limit_requests) >= rate_limit:
            # Calculate how long to wait
            oldest_request = _rate_limit_requests[0]
            wait_time = 10.0 - (now - oldest_request) + 0.1  # Add small buffer
            if wait_time > 0:
                logger.debug("[TMDB] Rate limit reached (%d/%d), waiting %.2fs", len(_rate_limit_requests), rate_limit, wait_time)
                time.sleep(wait_time)
                # Recalculate after sleep
                now = time.time()
                window_start = now - 10.0
                _rate_limit_requests = [ts for ts in _rate_limit_requests if ts > window_start]

        # Record this request
        _rate_limit_requests.append(now)


def find_tmdb_ids_by_imdb(imdb_id: str) -> List[int]:
    """TMDb ids (movies, then shows) that TMDb links to this IMDb id."""
    data = _cached_tmdb_get(f"/find/{imdb_id}", {"external_source": "imdb_id"})
    return [int(r["id"]) for key in ("movie_results", "tv_results") for r in (data.get(key) or []) if r.get("id")]


def find_tmdb_tv_id_by_tvdb(tvdb_id: Any) -> Optional[int]:
    """TMDb's show id for a TVDB id, or None. Plex is dropping TheTVDB
    (Dec 3, 2026), so shows Plex matches from then on may carry only
    tmdb:// and imdb:// ids; lookups that start from a TVDB id (Sonarr) use
    this to match them by TMDb id instead."""
    if tvdb_id in (None, "", 0):
        return None
    try:
        data = _cached_tmdb_get(f"/find/{tvdb_id}", {"external_source": "tvdb_id"})
    except Exception as e:
        logger.debug("[TMDB] TVDB %s -> TMDb lookup failed: %s", tvdb_id, e)
        return None
    for r in data.get("tv_results") or []:
        if r.get("id"):
            return int(r["id"])
    return None


def has_key() -> bool:
    """Is a TMDb API key set? Without one every TMDb lookup is skipped."""
    return bool(settings.TMDB_API_KEY)


_no_key_logged = False


def _tmdb_get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.TMDB_API_KEY:
        # v2.1.15: no key is a setup choice (a Jellyfin-only server can work
        # without one), not a failed request, so it's said once at info level
        # instead of an ERROR on every lookup (the Logs page's Problems list
        # showed it as "TMDb request failed").
        global _no_key_logged
        if not _no_key_logged:
            _no_key_logged = True
            logger.info("[TMDB] No TMDb key set: TMDb lookups are skipped and the media server's own "
                        "poster is used. Add a key in Settings for TMDb art and logos.")
        else:
            logger.debug("[TMDB] No TMDb key set: skipped %s", path)
        raise TMDBError("TMDB_API_KEY not set")

    # Apply rate limiting
    _apply_rate_limit()

    url = f"{TMDB_API_BASE}{path}"
    params = dict(params)
    params["api_key"] = settings.TMDB_API_KEY

    try:
        r = None
        for attempt in range(len(_RETRY_DELAYS) + 1):
            try:
                r = _session.get(url, params=params, timeout=15, headers={"User-Agent": api_user_agent()})
            except (requests.ConnectionError, requests.Timeout) as e:
                # DNS hiccups and dropped connections: a batch with several
                # workers can hit one; the same lookup works seconds later.
                if attempt == len(_RETRY_DELAYS):
                    raise
                logger.info("[TMDB] %s failed (%s), retrying in %ss", path, type(e).__name__, _RETRY_DELAYS[attempt])
                time.sleep(_RETRY_DELAYS[attempt])
                continue
            if r.status_code in (429, 502, 503, 504) and attempt < len(_RETRY_DELAYS):
                logger.info("[TMDB] %s returned %s, retrying in %ss", path, r.status_code, _RETRY_DELAYS[attempt])
                time.sleep(_RETRY_DELAYS[attempt])
                continue
            break
        r.raise_for_status()
        # Mask API key in debug logging
        debug_params = {k: ("***" + v[-4:] if k == "api_key" and v else v) for k, v in params.items()}
        logger.debug("[TMDB] GET %s params=%s", url, debug_params)
        return r.json()
    except Exception as e:
        text = ""
        if hasattr(e, "response") and e.response is not None:
            text = str(e.response.text)[:200]
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status == 404 and "/season/" in path:
            # v2.2.0-beta.15: TMDb doesn't have this season (or episode) yet. That's
            # expected for new seasons and specials, and the callers handle it, so
            # it isn't a problem for the Logs page (224 of these in one import).
            # v2.2.0-beta.32: DEBUG (about 900 lines a day on a large TV library).
            logger.debug("[TMDB] TMDb has no %s (404)", path)
        else:
            logger.warning("[TMDB] Request failed url=%s status=%s err=%s body=%s", url, getattr(e, "response", None), e, text)
        err = TMDBError(f"TMDb request failed: {redact_secrets(e)}")
        # Lets callers tell "TMDb has no such item" (404) from a failed request.
        err.status_code = getattr(getattr(e, "response", None), "status_code", None)
        raise err from e


def get_tv_external_ids(tmdb_id: int) -> Dict[str, Any]:
    """Get external IDs (including TVDB) for a TV show."""
    return _cached_tmdb_get(f"/tv/{tmdb_id}/external_ids", {})


def get_movie_external_ids(tmdb_id: int) -> Dict[str, Any]:
    """Get external IDs (including IMDB) for a movie."""
    return _cached_tmdb_get(f"/movie/{tmdb_id}/external_ids", {})


def _make_img_url(file_path: str, size: str = "original") -> str:
    return f"{TMDB_IMG_BASE}/{size}{file_path}"


def _build_image_entry(p: Dict[str, Any], kind: str) -> Dict[str, Any]:
    path = p.get("file_path")
    if not path:
        return {}
    
    # Skip SVG files for posters and backdrops (PIL can't handle them)
    # But allow SVG logos - they'll be handled by cairosvg if available, or skipped during render
    if path.lower().endswith('.svg') and kind != "logo":
        return {}

    lang = p.get("iso_639_1")
    width = p.get("width")
    height = p.get("height")

    if kind == "logo":
        thumb_size = "w300"
    elif kind == "backdrop":
        thumb_size = "w780"
    else:
        thumb_size = "w342"

    entry = {
        "url": _make_img_url(path, "original"),
        "thumb": _make_img_url(path, thumb_size),
        "width": width,
        "height": height,
        "language": lang,
        "has_text": bool(lang),
    }
    if kind == "logo":
        entry["source"] = "tmdb"
        entry["type"] = "logo"
    return entry


def _build_lang_param(language_preference: Optional[str], original_language: Optional[str]) -> str:
    """Build TMDB include_image_language parameter honoring prefs + null."""
    langs = []
    if language_preference:
        langs.append(language_preference)
    if original_language and original_language not in langs:
        langs.append(original_language)
    if "en" not in langs:
        langs.append("en")
    if "null" not in langs:
        langs.append("null")
    # Deduplicate preserving order
    seen = set()
    ordered = []
    for lang in langs:
        if lang in seen:
            continue
        seen.add(lang)
        ordered.append(lang)
    return ",".join(ordered)


def get_images_for_movie(tmdb_id: int, original_language: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    logger.debug("[TMDB] Fetching images tmdb_id=%s", tmdb_id)
    language_pref = db.get_setting("pref.language") or "en"
    include_lang = _build_lang_param(language_pref, original_language)
    data = _cached_tmdb_get(
        f"/movie/{tmdb_id}/images",
        {
            "include_image_language": include_lang,
        },
    )

    posters: List[Dict[str, Any]] = []
    for p in data.get("posters", []):
        entry = _build_image_entry(p, "poster")
        if entry:
            posters.append(entry)

    backdrops: List[Dict[str, Any]] = []
    for b in data.get("backdrops", []):
        entry = _build_image_entry(b, "backdrop")
        if entry:
            backdrops.append(entry)

    logos: List[Dict[str, Any]] = []
    for l in data.get("logos", []):
        entry = _build_image_entry(l, "logo")
        if entry:
            logos.append(entry)

    logger.debug(
        "[TMDB] tmdb_id=%s posters=%d backdrops=%d logos=%d",
        tmdb_id,
        len(posters),
        len(backdrops),
        len(logos),
    )

    return {
        "posters": posters,
        "backdrops": backdrops,
        "logos": logos,
    }


def search_collection(query: str) -> List[Dict[str, Any]]:
    """Search TMDb for a collection (franchise) by name — GET /search/collection.
    Returns raw TMDb result dicts (id, name, poster_path, backdrop_path), most
    relevant first (TMDb's own ordering). Plex collections carry no TMDb ID of
    their own, so this title search is the only way to resolve one."""
    logger.info("[TMDB] Searching collections for query='%s'", query)
    data = _tmdb_get("/search/collection", {"query": query})
    results = data.get("results", []) or []
    logger.debug("[TMDB] Collection search '%s' -> %d result(s)", query, len(results))
    return results


def get_collection_images(collection_id: int) -> Dict[str, List[Dict[str, Any]]]:
    """Fetch collection-level images from TMDb — GET /collection/{id}/images.
    Posters and backdrops only; TMDb collections have no logo images."""
    logger.info("[TMDB] Fetching collection images tmdb_collection_id=%s", collection_id)
    data = _tmdb_get(f"/collection/{collection_id}/images", {})

    posters: List[Dict[str, Any]] = []
    for p in data.get("posters", []):
        entry = _build_image_entry(p, "poster")
        if entry:
            posters.append(entry)

    backdrops: List[Dict[str, Any]] = []
    for b in data.get("backdrops", []):
        entry = _build_image_entry(b, "backdrop")
        if entry:
            backdrops.append(entry)

    logger.debug(
        "[TMDB] collection_id=%s posters=%d backdrops=%d",
        collection_id, len(posters), len(backdrops),
    )
    return {"posters": posters, "backdrops": backdrops, "logos": []}


def get_movie_details(tmdb_id: int) -> Dict[str, Any]:
    """
    Fetch movie details from TMDb (title, year, etc.)
    """
    logger.debug("[TMDB] Fetching movie details tmdb_id=%s", tmdb_id)
    data = _cached_tmdb_get(f"/movie/{tmdb_id}", {})

    title = data.get("title", "")
    original_title = data.get("original_title", "")
    original_language = data.get("original_language", "")
    release_date = data.get("release_date", "")  # Format: YYYY-MM-DD
    year = release_date.split("-")[0] if release_date else ""

    logger.debug("[TMDB] tmdb_id=%s title='%s' year=%s", tmdb_id, title, year)

    return {
        "title": title,
        "original_title": original_title,
        "original_language": original_language,
        "year": year,
        "release_date": release_date,
        # TMDb's own user score (0-10) -- the "tmdb" overlay rating source.
        "vote_average": data.get("vote_average"),
        "vote_count": data.get("vote_count"),
    }


def get_images_for_tv_show(tmdb_id: int, original_language: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Fetch images for a TV show from TMDb."""
    logger.info("[TMDB] Fetching TV show images tmdb_id=%s", tmdb_id)
    language_pref = db.get_setting("pref.language") or "en"
    include_lang = _build_lang_param(language_pref, original_language)
    data = _cached_tmdb_get(
        f"/tv/{tmdb_id}/images",
        {
            "include_image_language": include_lang,
        },
    )

    posters: List[Dict[str, Any]] = []
    for p in data.get("posters", []):
        entry = _build_image_entry(p, "poster")
        if entry:
            posters.append(entry)

    backdrops: List[Dict[str, Any]] = []
    for b in data.get("backdrops", []):
        entry = _build_image_entry(b, "backdrop")
        if entry:
            backdrops.append(entry)

    logos: List[Dict[str, Any]] = []
    for l in data.get("logos", []):
        entry = _build_image_entry(l, "logo")
        if entry:
            logos.append(entry)

    logger.debug(
        "[TMDB] TV show tmdb_id=%s posters=%d backdrops=%d logos=%d",
        tmdb_id,
        len(posters),
        len(backdrops),
        len(logos),
    )

    return {
        "posters": posters,
        "backdrops": backdrops,
        "logos": logos,
    }


def get_tv_show_details(tmdb_id: int) -> Dict[str, Any]:
    """Fetch TV show details from TMDb."""
    logger.debug("[TMDB] Fetching TV show details tmdb_id=%s", tmdb_id)
    data = _cached_tmdb_get(f"/tv/{tmdb_id}", {})

    name = data.get("name", "")
    original_name = data.get("original_name", "")
    original_language = data.get("original_language", "")
    first_air_date = data.get("first_air_date", "")
    year = first_air_date.split("-")[0] if first_air_date else ""
    number_of_seasons = data.get("number_of_seasons", 0)

    logger.debug("[TMDB] TV show tmdb_id=%s name='%s' year=%s seasons=%d", tmdb_id, name, year, number_of_seasons)

    return {
        "name": name,
        "original_name": original_name,
        "original_language": original_language,
        "year": year,
        "first_air_date": first_air_date,
        "number_of_seasons": number_of_seasons,
        "status": data.get("status", ""),
        # v2.1.1-beta.17: the next episode's air date ("" when none is announced).
        "next_episode_air_date": ((data.get("next_episode_to_air") or {}).get("air_date") or ""),
        # TMDb's own user score (0-10) -- the "tmdb" overlay rating source.
        "vote_average": data.get("vote_average"),
        "vote_count": data.get("vote_count"),
    }


def get_tv_seasons(tmdb_id: int) -> List[Dict[str, Any]]:
    """Season list for a TV show from TMDb: [{index, name, poster_path}], in TMDb order.

    Same cached `/tv/{id}` response get_tv_show_details() uses, so no extra request
    once details are cached. Includes season 0 (Specials) when TMDb lists it.
    """
    data = _cached_tmdb_get(f"/tv/{tmdb_id}", {})
    out: List[Dict[str, Any]] = []
    for s in data.get("seasons") or []:
        n = s.get("season_number")
        if not isinstance(n, int):
            continue
        out.append({
            "index": n,
            "name": s.get("name") or f"Season {n}",
            "poster_path": s.get("poster_path") or None,
        })
    return out


def get_tv_season_episodes(tmdb_id: int, season_number: int) -> List[Dict[str, Any]]:
    """A season's episodes from TMDb (v1.9.86, title cards): [{episode, name, still}],
    still = the episode's still image URL (original size) or None."""
    data = _cached_tmdb_get(f"/tv/{tmdb_id}/season/{season_number}", {})
    out: List[Dict[str, Any]] = []
    for e in data.get("episodes") or []:
        n = e.get("episode_number")
        if not isinstance(n, int):
            continue
        sp = e.get("still_path")
        out.append({"episode": n, "name": e.get("name") or f"Episode {n}",
                    "still": _make_img_url(sp) if sp else None})
    return out


def get_tv_season_images(tmdb_id: int, season_number: int, original_language: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Fetch images for a specific TV show season from TMDb."""
    logger.info("[TMDB] Fetching TV season images tmdb_id=%s season=%d", tmdb_id, season_number)
    language_pref = db.get_setting("pref.language") or "en"
    include_lang = _build_lang_param(language_pref, original_language)
    data = _cached_tmdb_get(
        f"/tv/{tmdb_id}/season/{season_number}/images",
        {
            "include_image_language": include_lang,
        },
    )

    posters: List[Dict[str, Any]] = []
    for p in data.get("posters", []):
        entry = _build_image_entry(p, "poster")
        if entry:
            posters.append(entry)

    logger.debug(
        "[TMDB] TV season tmdb_id=%s season=%d posters=%d",
        tmdb_id,
        season_number,
        len(posters),
    )

    return {
        "posters": posters,
        "backdrops": [],
        "logos": [],
    }


# ---------------------------------------------------------------------------
# Watch Providers (streaming platform detection)
# ---------------------------------------------------------------------------

import re as _re

_PROVIDER_SLUG_MAP = {
    "Netflix": "netflix",
    "Amazon Prime Video": "prime-video",
    "Apple TV+": "apple-tv-plus",
    "Apple TV": "apple-tv-plus",
    "Disney Plus": "disney-plus",
    "Disney+": "disney-plus",
    "Max": "max",
    "HBO Max": "max",
    "Hulu": "hulu",
    "Paramount Plus": "paramount-plus",
    "Paramount+": "paramount-plus",
    "Peacock": "peacock",
    "Peacock Premium": "peacock",
    "Tubi TV": "tubi",
    "Crunchyroll": "crunchyroll",
    "Shudder": "shudder",
    "MUBI": "mubi",
    "BritBox": "britbox",
    "Acorn TV": "acorn-tv",
    "AMC+": "amc-plus",
    "AMC Plus": "amc-plus",
    "Starz": "starz",
    "Showtime": "showtime",
    "Epix": "epix",
}


def normalize_provider_name(name: str) -> str:
    """Normalize a TMDb provider name to a lowercase slug."""
    if name in _PROVIDER_SLUG_MAP:
        return _PROVIDER_SLUG_MAP[name]
    return _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


_STUDIO_SLUG_MAP = {
    # Major film studios
    "A24": "a24",
    "Netflix": "netflix",
    "Netflix Studios": "netflix",
    "Netflix Animation": "netflix",
    "Netflix Productions": "netflix",
    "Amazon MGM Studios": "amazon-mgm",
    "Amazon Studios": "amazon-mgm",
    "MGM": "amazon-mgm",
    "Apple Original Films": "apple-original",
    "Walt Disney Pictures": "disney",
    "Walt Disney Animation Studios": "disney",
    "Disney": "disney",
    "Marvel Studios": "marvel-studios",
    "Pixar": "pixar",
    "Pixar Animation Studios": "pixar",
    "Warner Bros.": "warner-bros",
    "Warner Bros. Pictures": "warner-bros",
    "Warner Bros. Television": "warner-bros",
    "Universal Pictures": "universal",
    "Universal Television": "universal",
    "Paramount Pictures": "paramount",
    "Paramount Network Television": "paramount",
    "Sony Pictures": "sony-pictures",
    "Columbia Pictures": "sony-pictures",
    "TriStar Pictures": "sony-pictures",
    "20th Century Studios": "20th-century",
    "20th Century Fox": "20th-century",
    "20th Century Fox Television": "20th-century",
    "Lionsgate": "lionsgate",
    "Lionsgate Films": "lionsgate",
    "Lionsgate Television": "lionsgate",
    "Blumhouse Productions": "blumhouse",
    "Blumhouse Television": "blumhouse",
    "Focus Features": "focus-features",
    "DreamWorks Animation": "dreamworks",
    "DreamWorks Pictures": "dreamworks",
    "Amblin Entertainment": "amblin",
    "Legendary Entertainment": "legendary",
    "Bad Robot": "bad-robot",
    # TV Networks
    "HBO": "hbo",
    "HBO Max": "hbo",
    "FX": "fx",
    "FX Networks": "fx",
    "FX Productions": "fx",
    "AMC": "amc",
    "AMC Networks": "amc",
    # v2.1.1-beta.8: networks with a "+" have their own logo
    "AMC+": "amc-plus",
    "Paramount+": "paramount-plus",
    "Paramount+ with Showtime": "paramount-plus",
    "A&E": "ae",
    "Showtime": "showtime",
    "Starz": "starz",
    "CBS": "cbs",
    "NBC": "nbc",
    "ABC": "abc",
    "FOX": "fox",
    "Fox Broadcasting Company": "fox",
    "Hulu": "hulu",
    "Peacock": "peacock",
    "Apple TV+": "apple-tv-plus",
    "Disney+": "disney-plus",
}

_STUDIO_CACHE_KEY = "__studio__"


def normalize_studio_name(name: str) -> str:
    """Normalize a TMDb studio/network name to a lowercase slug."""
    if name in _STUDIO_SLUG_MAP:
        return _STUDIO_SLUG_MAP[name]
    return _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def get_studio_name(tmdb_id: int, media_type: str = "movie") -> str:
    """
    Return the primary studio slug for a movie (production_companies[0]) or
    TV show (networks[0]). Uses the streaming_provider_cache table with a
    pseudo-region '__studio__' so no extra DB table is needed.

    Returns "" on any error so badge rendering is never blocked.
    """
    # 1. Check DB cache (reuses streaming_provider_cache, region='__studio__')
    try:
        cached = db.get_cached_providers(tmdb_id, media_type, _STUDIO_CACHE_KEY)
        if cached is not None:
            if cached:
                # If provider_id is missing the cache pre-dates company ID tracking — re-fetch
                if cached[0].get("provider_id") is not None:
                    return normalize_studio_name(cached[0].get("provider_name", ""))
            elif cached == []:
                return ""  # Previously cached "no studio" result
    except Exception:
        pass

    # 2. Fetch from TMDb
    studio_name = ""
    company_id: Optional[int] = None
    try:
        data = _tmdb_get(f"/{media_type}/{tmdb_id}", {})
        if media_type == "tv":
            companies = data.get("networks") or data.get("production_companies") or []
        else:
            companies = data.get("production_companies") or []
        if companies:
            studio_name = companies[0].get("name", "")
            company_id = companies[0].get("id")
        logger.debug("[TMDB] Studio for %s/%s: '%s' (company_id=%s)", media_type, tmdb_id, studio_name, company_id)
    except Exception as e:
        logger.debug("[TMDB] Studio fetch failed for %s/%s: %s", media_type, tmdb_id, e)

    # 3. Cache result — store company_id alongside name so callers can use it for asset lookup
    entry = [{"provider_name": studio_name, "provider_id": company_id}] if studio_name else []
    try:
        db.upsert_cached_providers(tmdb_id, media_type, _STUDIO_CACHE_KEY, entry)
    except Exception:
        pass

    return normalize_studio_name(studio_name) if studio_name else ""


def get_studio_company_id(tmdb_id: int, media_type: str = "movie") -> Optional[int]:
    """Return the TMDb company ID for the primary studio/network of an item.

    Reads from the same DB cache as get_studio_name() — no extra network call.
    Returns None if not cached or not available.
    """
    try:
        cached = db.get_cached_providers(tmdb_id, media_type, _STUDIO_CACHE_KEY)
        if cached:
            val = cached[0].get("provider_id")
            return int(val) if val is not None else None
    except Exception:
        pass
    return None


def get_watch_providers(tmdb_id: int, media_type: str = "movie", region: str = "US") -> list:
    """
    Return the flatrate (subscription) streaming providers for an item, sorted by display_priority.

    Checks the database cache first (7-day TTL). Falls back to the TMDb API and
    stores the result. Returns [] on any error so badge rendering is never blocked.
    """
    # 1. Check DB cache
    try:
        cached = db.get_cached_providers(tmdb_id, media_type, region)
        if cached is not None:
            return cached
    except Exception:
        pass

    # 2. Fetch from TMDb
    try:
        data = _tmdb_get(f"/{media_type}/{tmdb_id}/watch/providers", {})
        region_data = data.get("results", {}).get(region, {})
        flatrate = region_data.get("flatrate", [])
        providers = sorted(flatrate, key=lambda p: p.get("display_priority", 999))
        logger.debug("[TMDB] Watch providers for %s/%s (%s): %d provider(s)",
                     media_type, tmdb_id, region, len(providers))
    except Exception as e:
        logger.debug("[TMDB] Watch provider fetch failed for %s/%s: %s", media_type, tmdb_id, e)
        providers = []

    # 3. Store in DB cache regardless (even empty list)
    try:
        db.upsert_cached_providers(tmdb_id, media_type, region, providers)
    except Exception:
        pass

    return providers


def _title_rows(data: Dict[str, Any], media_type: str) -> List[Dict[str, Any]]:
    out = []
    for r in (data.get("results") or []):
        if media_type == "tv":
            title, date = r.get("name") or r.get("original_name") or "", r.get("first_air_date") or ""
        else:
            title, date = r.get("title") or r.get("original_title") or "", r.get("release_date") or ""
        if r.get("id") is None:
            continue
        out.append({"tmdb_id": r["id"], "title": title, "year": date[:4], "poster_path": r.get("poster_path") or None})
    return out


def search_titles(query: str, media_type: str) -> List[Dict[str, Any]]:
    """Title search for the Poster API page. media_type is "movie" or "tv"."""
    query = (query or "").strip()
    if not query:
        return []
    path = "/search/tv" if media_type == "tv" else "/search/movie"
    return _title_rows(_cached_tmdb_get(path, {"query": query}), media_type)


def get_trending(media_type: str) -> List[Dict[str, Any]]:
    """This week's trending titles ("movie" or "tv")."""
    path = "/trending/tv/week" if media_type == "tv" else "/trending/movie/week"
    return _title_rows(_cached_tmdb_get(path, {}), media_type)
