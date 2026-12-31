"""
Login check for every request while the optional login is on (v2.2.0).
See backend/auth.py for how a request is let in.

Always reachable without a login:
- the login page and /api/auth/login, /api/auth/logout, /api/auth/status,
- the built app's static files (/assets/*, favicon): they are the public
  open-source build and hold nothing of yours,
- webhook addresses (/api/webhook/*), which check their own secret,
- the Poster API's serving addresses (/poster, /api/poster, /api/poster/...),
  which check the Poster API key when one is set.

A change (POST, PUT, PATCH, DELETE) made with the session cookie must also carry
an Origin or Sec-Fetch-Site header from this site, on top of the cookie's
SameSite=Lax and the cross-site guard. Browsers always send one; a forged form
from another site can't fake it.

Pure ASGI middleware.
"""

import logging
from typing import Dict
from urllib.parse import quote

from starlette.requests import cookie_parser
from starlette.responses import JSONResponse, RedirectResponse

from .. import auth

logger = logging.getLogger("simposter")

_PUBLIC_EXACT = {
    "/login", "/api/auth/login", "/api/auth/logout", "/api/auth/status",
    "/favicon.ico", "/favicon.svg", "/poster", "/api/poster", "/api/webhook/test",
}
_PUBLIC_PREFIXES = ("/assets/", "/api/webhook/", "/api/poster/")
_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def is_public_path(path: str) -> bool:
    return path in _PUBLIC_EXACT or path.startswith(_PUBLIC_PREFIXES)


def _cookies(headers: Dict[str, str]) -> Dict[str, str]:
    raw = headers.get("cookie")
    if not raw:
        return {}
    # Not http.cookies: that gives up at the first odd cookie of another app on the same
    # host name, and then nobody could stay logged in.
    return cookie_parser(raw)


def _private_only(send):
    """Pages and images that needed a login may be kept by that browser, never by a
    shared cache in between (a proxy or CDN), which would hand them to anyone."""
    async def wrapped(message):
        if message["type"] == "http.response.start":
            headers, seen = [], False
            for k, v in message.get("headers") or []:
                if k.lower() == b"cache-control":
                    seen = True
                    parts = [p.strip() for p in v.decode("latin-1").split(",")]
                    parts = [p for p in parts if p.lower() != "public" and not p.lower().startswith("s-maxage")]
                    if not {"private", "no-store"} & {p.lower() for p in parts}:
                        parts.insert(0, "private")
                    v = ", ".join(parts).encode("latin-1")
                headers.append((k, v))
            if not seen:
                headers.append((b"cache-control", b"private"))
            message = {**message, "headers": headers}
        await send(message)
    return wrapped


class AuthGuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not auth.is_enabled():
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or "/"
        if scope["type"] == "http" and is_public_path(path):
            await self.app(scope, receive, send)
            return
        headers = auth.header_map(scope.get("headers"))
        peer = (scope.get("client") or (None, None))[0]
        cookies = _cookies(headers)
        from starlette.concurrency import run_in_threadpool
        who, via = await run_in_threadpool(auth.identify, peer, headers, cookies)
        if scope["type"] == "websocket":
            # Simposter has no websockets today; one added later is behind the login too.
            # Browsers don't apply the same-origin rule to them, so the cookie isn't enough.
            from .origin_guard import is_cross_site
            if who and not is_cross_site("POST", headers, ()):
                await self.app(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return
        if who:
            method = scope.get("method", "GET").upper()
            if via == "session" and method in _UNSAFE:
                site = (headers.get("sec-fetch-site") or "").lower()
                if not headers.get("origin") and site not in ("same-origin", "none"):
                    response = JSONResponse({"detail": "This change has to come from Simposter's own page."},
                                            status_code=403)
                    await response(scope, receive, send)
                    return
            scope.setdefault("state", {})
            scope["state"]["auth_user"] = who
            await self.app(scope, receive, _private_only(send))
            return
        if path.startswith("/api/"):
            response = JSONResponse({"detail": "Log in to Simposter first.", "auth_required": True},
                                    status_code=401, headers={"X-Simposter-Auth": "required"})
        else:
            qs = scope.get("query_string", b"").decode("latin-1")
            target = path + ("?" + qs if qs else "")
            response = RedirectResponse("/login?next=" + quote(target, safe=""), status_code=303)
        await response(scope, receive, send)
