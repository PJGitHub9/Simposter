"""
Cross-site request guard.

Simposter has no login, so the browser's same-origin rules are what keep a
random web page from driving the API. CORS alone doesn't do that: a page on
another site can still send a "simple" request (a form post, multipart upload,
or text/plain body) without any preflight, and the server acts on it even
though the page can't read the reply.

This middleware refuses POST, PUT, PATCH and DELETE requests that a browser
marks as coming from another site:

- ``Sec-Fetch-Site: cross-site`` (sent by modern browsers over HTTPS and to
  localhost), or
- an ``Origin`` header whose host doesn't match the host the request was sent
  to (``Host`` or ``X-Forwarded-Host``), isn't localhost, and isn't listed in
  the ``ALLOWED_ORIGINS`` environment variable.

Requests with no ``Origin`` header (curl, scripts, Sonarr/Radarr/Plex
webhooks, the Poster API from other servers) are not affected.
"""

import logging
import os
from typing import Iterable, Optional, Set
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

logger = logging.getLogger("simposter")

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def allowed_origins_from_env() -> Set[str]:
    """Extra origins the user allows, e.g. ALLOWED_ORIGINS=https://dash.example.com"""
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    return {o.strip().rstrip("/").lower() for o in raw.split(",") if o.strip()}


def _hostname(host_header: Optional[str]) -> Optional[str]:
    """Hostname without port from a Host-style header ("[::1]:8003" -> "::1")."""
    if not host_header:
        return None
    host = host_header.split(",")[0].strip().lower()
    try:
        return urlsplit("//" + host).hostname
    except ValueError:
        return None


def is_cross_site(method: str, headers, allowed: Iterable[str], allowed_hosts: Iterable[str] = ()) -> bool:
    """allowed: full origins (ALLOWED_ORIGINS). allowed_hosts: Simposter's own public
    names (Settings -> General and security -> Public address), accepted on any scheme or port."""
    if method.upper() not in _UNSAFE_METHODS:
        return False
    allowed_hosts = set(allowed_hosts or ())
    if (headers.get("sec-fetch-site") or "").lower() == "cross-site":
        origin = (headers.get("origin") or "").rstrip("/").lower()
        if origin in allowed:
            return False
        # localhost and 127.0.0.1 are different "sites" to a browser, so the
        # dev server opened as 127.0.0.1:5173 calling the API on localhost
        # is marked cross-site. A page on this machine is trusted the same
        # way the Origin check below trusts it.
        try:
            origin_host = urlsplit(origin).hostname if origin else None
        except ValueError:
            origin_host = None
        return origin_host not in _LOCAL_HOSTS and origin_host not in allowed_hosts
    origin = headers.get("origin")
    if not origin:
        return False
    origin = origin.rstrip("/").lower()
    if origin in allowed:
        return False
    if origin == "null":
        return True
    try:
        origin_host = urlsplit(origin).hostname
    except ValueError:
        return True
    if not origin_host:
        return True
    if origin_host in _LOCAL_HOSTS or origin_host in allowed_hosts:
        return False
    request_hosts = {_hostname(headers.get("host")), _hostname(headers.get("x-forwarded-host"))}
    request_hosts.discard(None)
    return origin_host not in request_hosts


def _public_hosts() -> Set[str]:
    """Public addresses from Settings -> General and security (only while the login is on)."""
    try:
        from .. import auth
        return auth.active_public_hosts()
    except Exception:
        return set()


class OriginGuardMiddleware:
    """Pure ASGI middleware so streaming responses are untouched."""

    def __init__(self, app, allowed_origins: Optional[Iterable[str]] = None):
        self.app = app
        self.allowed = set(allowed_origins) if allowed_origins is not None else allowed_origins_from_env()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            method = scope.get("method", "GET")
            own = _public_hosts() if method.upper() in _UNSAFE_METHODS else ()
            if is_cross_site(method, headers, self.allowed, own):
                logger.warning(
                    "[SECURITY] Blocked cross-site %s %s from origin %s. "
                    "If this is your own dashboard or proxy, add it to ALLOWED_ORIGINS.",
                    scope.get("method"), scope.get("path"), headers.get("origin") or "(none)",
                )
                response = JSONResponse(
                    {"detail": ("Simposter refused this change because it came from another address. "
                               "Open Simposter at its own address, or add this address to ALLOWED_ORIGINS.")},
                    status_code=403,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
