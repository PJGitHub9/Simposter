# backend/fanart_client.py
import threading
import time
from collections import OrderedDict
from typing import Dict, Any, List, Optional, Tuple

import requests

from .config import logger, settings, api_user_agent

FANART_MOVIE_API_BASE = "https://webservice.fanart.tv/v3/movies"
FANART_TV_API_BASE = "https://webservice.fanart.tv/v3/tv"


class FanartError(Exception):
    pass


# Short-TTL response cache -- see the identical rationale in tmdb_client.py's
# _cached_tmdb_get(): live preview re-fetches on every slider debounce, and
# Fanart.tv's own latency (observed spiking to several seconds per call in
# production) makes redundant calls here an even bigger contributor to slow
# renders than the equivalent TMDb calls.
_response_cache_lock = threading.Lock()
# Bounded (v2.2.0): entries were never removed, so a long batch over a big library
# kept every response (about 50 KB each) until restart.
_response_cache: "OrderedDict[Tuple[str, int], Tuple[float, Dict[str, Any]]]" = OrderedDict()
_RESPONSE_CACHE_TTL = 300  # seconds
_RESPONSE_CACHE_MAX = 300


def _cache_put(key: Tuple[str, int], value: Tuple[float, Dict[str, Any]]) -> None:
    """Store under the lock; drop expired entries, then the oldest past the cap."""
    _response_cache[key] = value
    _response_cache.move_to_end(key)
    now = time.time()
    for k in [k for k, v in _response_cache.items() if v[0] <= now]:
        del _response_cache[k]
    while len(_response_cache) > _RESPONSE_CACHE_MAX:
        _response_cache.popitem(last=False)


def _fanart_get(base_url: str, lookup_id: int) -> Dict[str, Any]:
    """
    Fetch media data from Fanart.tv API.
    Returns raw API response with all artwork types.
    """
    if not settings.FANART_API_KEY:
        logger.warning("[FANART] FANART_API_KEY not set - please save your API key in Settings")
        return {}

    cache_key = (base_url, lookup_id)
    now = time.time()
    with _response_cache_lock:
        cached = _response_cache.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]

    url = f"{base_url}/{lookup_id}"
    params = {"api_key": settings.FANART_API_KEY}

    try:
        logger.info("[FANART] Fetching artwork for id=%s", lookup_id)
        r = requests.get(url, params=params, timeout=15, headers={"User-Agent": api_user_agent()})
        r.raise_for_status()
        data = r.json()

        # Log what we got back
        hdmovielogo_count = len(data.get("hdmovielogo", []))
        movielogo_count = len(data.get("movielogo", []))
        clearlogo_count = len(data.get("clearlogo", []))
        total_logos = hdmovielogo_count + movielogo_count + clearlogo_count

        logger.info("[FANART] id=%s: Found %d logos (HD: %d, Standard: %d, Clear: %d)",
                   lookup_id, total_logos, hdmovielogo_count, movielogo_count, clearlogo_count)

        if total_logos > 0:
            # Log first logo URL for debugging
            first_logo = None
            if hdmovielogo_count > 0:
                first_logo = data["hdmovielogo"][0].get("url")
                logger.debug("[FANART] First HD logo: %s", first_logo)
            elif movielogo_count > 0:
                first_logo = data["movielogo"][0].get("url")
                logger.debug("[FANART] First standard logo: %s", first_logo)
            elif clearlogo_count > 0:
                first_logo = data["clearlogo"][0].get("url")
                logger.debug("[FANART] First clear logo: %s", first_logo)

        with _response_cache_lock:
            _cache_put(cache_key, (now + _RESPONSE_CACHE_TTL, data))
        return data
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            logger.info("[FANART] No artwork found for id=%s (404)", lookup_id)
            # A genuine "this item has no artwork" is worth caching too -- it's
            # one of the most common outcomes and otherwise gets re-fetched on
            # every slider debounce just like a hit would.
            with _response_cache_lock:
                _cache_put(cache_key, (now + _RESPONSE_CACHE_TTL, {}))
            return {}
        logger.warning("[FANART] HTTP %s error for id=%s: %s", e.response.status_code, lookup_id, e)
        return {}
    except Exception as e:
        # Transient failures (timeout, connection error, etc.) are deliberately
        # NOT cached, so the next request gets a real retry instead of being
        # locked into an empty result for the TTL window.
        logger.warning("[FANART] Request failed for id=%s: %s", lookup_id, e)
        return {}


def _build_entry(item: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """
    Build standardized entry from Fanart.tv data.
    kind: "logo" | "clearart" | "poster" | "backdrop"
    """
    url = item.get("url")
    if not url:
        return {}

    lang = item.get("lang", "")
    # Fanart.tv uses "00" to indicate textless/unknown language
    if lang == "00":
        normalized_lang = "00"
    elif lang:
        normalized_lang = lang
    else:
        normalized_lang = None

    has_text_val = None
    if kind in ("logo", "clearart"):
        # Logos/clearart are typically textless; mark true textless for empty/00 language
        if lang in ("", None, "00"):
            has_text_val = False
    elif kind == "poster":
        # Treat language-neutral ("" or "00") as textless; others as having text
        has_text_val = False if lang in ("", None, "00") else True

    return {
        "url": url,
        "thumb": url,  # Fanart.tv doesn't provide thumbnails, use full URL
        "width": item.get("width"),
        "height": item.get("height"),
        "language": normalized_lang,
        "has_text": has_text_val,
        "source": "fanart",
        "type": kind,
    }


def get_logos_for_movie(tmdb_id: int) -> List[Dict[str, Any]]:
    """
    Fetch logos (and clearart) from Fanart.tv for a movie.

    Returns list of logo dictionaries matching TMDB format:
    {
        "url": str,
        "thumb": str,
        "width": int | None,
        "height": int | None,
        "language": str | None,
        "has_text": bool,
        "source": "fanart"
    }
    """
    logger.debug("[FANART] Fetching logos for tmdb_id=%s", tmdb_id)
    data = _fanart_get(FANART_MOVIE_API_BASE, tmdb_id)

    if not data:
        return []

    logos: List[Dict[str, Any]] = []

    # Priority order: HD logos first, then regular logos
    # hdmovielogo: High-definition movie logos (PNG with transparency)
    for logo in data.get("hdmovielogo", []):
        entry = _build_entry(logo, "logo")
        if entry:
            logos.append(entry)

    # movielogo: Standard movie logos
    for logo in data.get("movielogo", []):
        entry = _build_entry(logo, "logo")
        if entry:
            logos.append(entry)

    # clearlogo: Additional clearlogos
    for logo in data.get("clearlogo", []):
        entry = _build_entry(logo, "logo")
        if entry:
            logos.append(entry)

    # hdmovieclearart / movieart: treat as clearart but surface with type for UI
    for art in data.get("hdmovieclearart", []):
        entry = _build_entry(art, "clearart")
        if entry:
            logos.append(entry)
    for art in data.get("movieart", []):
        entry = _build_entry(art, "clearart")
        if entry:
            logos.append(entry)

    if logos:
        logger.info("[FANART] Final logo list for tmdb_id=%s: %d items", tmdb_id, len(logos))
    else:
        logger.info("[FANART] No logos returned for tmdb_id=%s", tmdb_id)
    logger.debug("[FANART] tmdb_id=%s logos=%d", tmdb_id, len(logos))

    return logos


def get_images_for_movie(tmdb_id: int) -> Dict[str, List[Dict[str, Any]]]:
    """
    Fetch all images from Fanart.tv for a movie.
    Currently returns logos + clearart (merged into logos) and movie posters to match editor expectations.

    Returns:
    {
        "posters": [],
        "backdrops": [],
        "logos": [...]
    }
    """
    data = _fanart_get(FANART_MOVIE_API_BASE, tmdb_id)
    logos = get_logos_for_movie(tmdb_id)

    posters: List[Dict[str, Any]] = []
    if data:
        for poster in (data.get("movieposter") or []):
            entry = _build_entry(poster, "poster")
            if entry:
                posters.append(entry)

    # Backdrops if needed later: moviebackground
    backdrops: List[Dict[str, Any]] = []
    if data:
        for bg in (data.get("moviebackground") or []):
            entry = _build_entry(bg, "backdrop")
            if entry:
                backdrops.append(entry)

    return {
        "posters": posters,
        "backdrops": backdrops,
        "logos": logos,
    }


def get_images_for_tv_show(tvdb_id: int) -> Dict[str, List[Dict[str, Any]]]:
    """
    Fetch all images from Fanart.tv for a TV show (requires TVDB ID).
    Returns logos + clearart (merged into logos), posters, and backdrops.
    """
    data = _fanart_get(FANART_TV_API_BASE, tvdb_id)

    logos: List[Dict[str, Any]] = []
    if data:
        for logo in (data.get("hdtvlogo") or []):
            entry = _build_entry(logo, "logo")
            if entry:
                logos.append(entry)
        for logo in (data.get("clearlogo") or []):
            entry = _build_entry(logo, "logo")
            if entry:
                logos.append(entry)
        for art in (data.get("tvclearart") or []):
            entry = _build_entry(art, "clearart")
            if entry:
                logos.append(entry)

    posters: List[Dict[str, Any]] = []
    if data:
        for poster in (data.get("tvposter") or []):
            entry = _build_entry(poster, "poster")
            if entry:
                posters.append(entry)

    backdrops: List[Dict[str, Any]] = []
    if data:
        for bg in (data.get("showbackground") or []):
            entry = _build_entry(bg, "backdrop")
            if entry:
                backdrops.append(entry)

    return {
        "posters": posters,
        "backdrops": backdrops,
        "logos": logos,
    }
