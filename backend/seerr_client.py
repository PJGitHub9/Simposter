# backend/seerr_client.py
"""Seerr (https://github.com/seerr-team/seerr; also Overseerr / Jellyseerr):
who requested a movie or show.

  GET {url}/api/v1/request?take=100&skip=N&filter=all&sort=added
returns the requests a page at a time, each with media.tmdbId/tvdbId/mediaType,
status, createdAt and requestedBy (with displayName). The API key goes in
X-Api-Key (Seerr: Settings → General → API Key).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

from .config import SECRET_MASK, redact_secrets

REQUEST_PATH = "/api/v1/request"
PAGE_SIZE = 100
# A safety stop: 500 pages is 50,000 requests.
MAX_PAGES = 500


class SeerrError(Exception):
    pass


def _settings() -> Dict[str, Any]:
    try:
        from . import database as db
        return (db.get_ui_settings() or {}).get("seerr") or {}
    except Exception:
        return {}


def _base(override: Optional[str] = None) -> str:
    return str(override if override is not None else (_settings().get("url") or "")).strip().rstrip("/")


def _origin(url: str):
    p = urlparse(str(url or "").strip())
    return (p.scheme.lower(), p.netloc.lower())


def _blocked_host(url: str) -> bool:
    """Seerr runs on your LAN, so private addresses are fine; never
    link-local / cloud metadata addresses."""
    try:
        from .middleware.validation import _host_is_always_blocked
        return _host_is_always_blocked(urlparse(url).hostname or "")
    except Exception:
        return False


def is_configured() -> bool:
    s = _settings()
    return bool(_base()) and bool(str(s.get("apiKey") or ""))


def _user_agent() -> str:
    try:
        from .config import api_user_agent
        return api_user_agent()
    except Exception:
        return "Simposter"


def _get_page(base: str, key: str, skip: int) -> Dict[str, Any]:
    headers = {"User-Agent": _user_agent(), "Accept": "application/json", "X-Api-Key": key}
    params = {"take": PAGE_SIZE, "skip": skip, "filter": "all", "sort": "added"}
    try:
        r = requests.get(f"{base}{REQUEST_PATH}", params=params, headers=headers,
                         timeout=20, allow_redirects=False)
    except requests.Timeout:
        raise SeerrError(f"Seerr at {base} didn't answer in time")
    except requests.ConnectionError:
        raise SeerrError(f"Couldn't connect to Seerr at {base} (is it running, and is the address right?)")
    except requests.RequestException as e:
        raise SeerrError(f"Couldn't reach Seerr: {redact_secrets(e)}")
    if r.status_code in (401, 403):
        raise SeerrError("Seerr refused the request; check the API key")
    if r.status_code == 404:
        raise SeerrError("Seerr didn't recognise the request (check the address)")
    if 300 <= r.status_code < 400:
        raise SeerrError("Seerr answered with a redirect; use the address it redirects to")
    if not 200 <= r.status_code < 300:
        raise SeerrError(f"Seerr returned HTTP {r.status_code}")
    try:
        data = r.json()
    except ValueError:
        raise SeerrError("Seerr didn't answer with JSON (check the address)")
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise SeerrError("Seerr returned something unexpected (check the address)")
    return data


def fetch_requests(url: Optional[str] = None, api_key: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every request, all pages. Raises SeerrError with a log-safe message on
    any failure."""
    base = _base(url)
    key = str(_settings().get("apiKey") or "") if api_key is None else str(api_key or "")
    if not base:
        raise SeerrError("Seerr isn't set up")
    if not key.isascii():
        raise SeerrError("The API key has characters an API key can't have (check for a typo)")
    if not key:
        raise SeerrError("Enter Seerr's API key (Seerr: Settings → General → API Key)")
    if not base.lower().startswith(("http://", "https://")):
        raise SeerrError("The address must start with http:// or https://")
    if _blocked_host(base):
        raise SeerrError("That address isn't allowed (link-local / cloud metadata)")
    out: List[Dict[str, Any]] = []
    skip = 0
    for _ in range(MAX_PAGES):
        data = _get_page(base, key, skip)
        results = [r for r in data["results"] if isinstance(r, dict)]
        out.extend(results)
        info = data.get("pageInfo") or {}
        total = info.get("results")
        skip += PAGE_SIZE
        if not results or len(results) < PAGE_SIZE or (isinstance(total, int) and skip >= total):
            break
    return out


def test(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Settings → Test. The masked key means "the saved key", which is only
    ever sent to the saved server."""
    saved = _base()
    base = str(payload.get("url") or "").strip().rstrip("/") or saved
    raw_key = str(payload.get("apiKey") or "")
    if raw_key == SECRET_MASK:
        key = str(_settings().get("apiKey") or "") if _origin(base) == _origin(saved) else ""
    else:
        key = raw_key
    if not base:
        return {"ok": False, "message": "Enter Seerr's address", "requests": 0}
    try:
        found = fetch_requests(url=base, api_key=key)
    except SeerrError as e:
        return {"ok": False, "message": str(e), "requests": 0}
    return {"ok": True, "message": f"Connected: {len(found)} requests", "requests": len(found)}
