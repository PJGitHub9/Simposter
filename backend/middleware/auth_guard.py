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
from http.cookies import SimpleCookie
from typing import Dict
from urllib.parse import quote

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
    c = SimpleCookie()
    try:
        c.load(raw)
    except Exception:
        return {}
    return {k: m.value for k, m in c.items()}


class AuthGuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not auth.is_enabled():
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or "/"
        if is_public_path(path):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        peer = (scope.get("client") or (None, None))[0]
        cookies = _cookies(headers)
        from starlette.concurrency import run_in_threadpool
        who = await run_in_threadpool(auth.request_identity, peer, headers, cookies)
        if who:
            method = scope.get("method", "GET").upper()
            via_cookie = who not in ("api-key", "local-network") and auth.COOKIE_NAME in cookies \
                and auth.load_config().get("method") != "proxy"
            if via_cookie and method in _UNSAFE:
                site = (headers.get("sec-fetch-site") or "").lower()
                if not headers.get("origin") and site not in ("same-origin", "none"):
                    response = JSONResponse({"detail": "This change has to come from Simposter's own page."},
                                            status_code=403)
                    await response(scope, receive, send)
                    return
            scope.setdefault("state", {})
            scope["state"]["auth_user"] = who
            await self.app(scope, receive, send)
            return
        if path.startswith("/api/"):
            response = JSONResponse({"detail": "Log in to Simposter first.", "auth_required": True},
                                    status_code=401, headers={"X-Simposter-Auth": "required"})
        else:
            qs = scope.get("query_string", b"").decode("latin-1")
            target = path + ("?" + qs if qs else "")
            response = RedirectResponse("/login?next=" + quote(target, safe=""), status_code=303)
        await response(scope, receive, send)
