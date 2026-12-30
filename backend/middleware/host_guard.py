"""
Host header check against DNS rebinding (v2.2.0).

With no login, the only thing that stops a web page on the internet from using
Simposter's API is the browser's same-origin rule. A DNS rebinding attack gets
around it: the attacker's own name (say ``evil.example``) first points at the
attacker's server and then at Simposter's LAN address, so the browser treats
Simposter as ``evil.example`` and lets the page read every reply, the database
download included. The one thing that gives it away is the ``Host`` header,
which is then ``evil.example``.

So requests are only answered when ``Host`` is a name a home network uses:

- an IP address, ``localhost`` or a ``*.localhost`` name,
- a name with no dot (``unraid``, ``simposter``, a Docker service name),
- a name under a private-use suffix: ``.local``, ``.lan``, ``.home``,
  ``.home.arpa``, ``.internal``, ``.intranet``, ``.localdomain``, ``.corp``,
  ``.private``, ``.test`` or Tailscale's ``.ts.net``,
- a host listed in ``ALLOWED_HOSTS`` (comma separated; ``*.example.com``
  allows every name under it) or in ``ALLOWED_ORIGINS``,
- while the login is on, a Public address saved in Settings -> General and security
  (v2.2.0-beta.8), so nobody has to edit the container for it.

Not checked:

- when the login is on (Settings -> General and security): the page on ``evil.example``
  has no session cookie, so it gets nothing,
- webhook and Poster API addresses, which other servers call by any name and
  which have their own secret or key,
- ``SIMPOSTER_HOST_CHECK=off`` turns the check off.

Pure ASGI middleware.
"""

import ipaddress
import logging
import os
from typing import Optional, Set
from urllib.parse import urlsplit

from starlette.responses import JSONResponse, HTMLResponse

logger = logging.getLogger("simposter")

_PRIVATE_SUFFIXES = (
    ".local", ".lan", ".home", ".home.arpa", ".internal", ".intranet", ".localdomain",
    ".corp", ".private", ".test", ".localhost", ".ts.net",
)

# Called by other servers by whatever name they know Simposter by; each has its own secret.
_EXEMPT_PREFIXES = ("/api/webhook/", "/api/poster/", "/api/poster-api/thumb/")
_EXEMPT_EXACT = {"/poster", "/api/poster", "/api/webhook/test"}


def _split_env(name: str) -> Set[str]:
    return {h.strip().lower().rstrip(".") for h in (os.environ.get(name) or "").split(",") if h.strip()}


def allowed_hosts_from_env() -> Set[str]:
    hosts = set()
    for h in _split_env("ALLOWED_HOSTS"):
        # "https://simposter.example.com:443" or "simposter.example.com:8003" are fine too.
        if "://" in h:
            h = urlsplit(h).hostname or ""
        elif ":" in h and not h.startswith("["):
            h = h.rsplit(":", 1)[0] if h.count(":") == 1 else h
        if h:
            hosts.add(h.strip("[]"))
    for o in _split_env("ALLOWED_ORIGINS"):
        try:
            hn = urlsplit(o).hostname
        except ValueError:
            hn = None
        if hn:
            hosts.add(hn)
    return hosts


def host_name(host_header: Optional[str]) -> Optional[str]:
    if not host_header:
        return None
    try:
        hn = urlsplit("//" + host_header.strip().lower()).hostname
    except ValueError:
        return None
    return hn.rstrip(".") if hn else None


def host_is_allowed(hostname: Optional[str], extra: Set[str]) -> bool:
    if not hostname:
        # HTTP/1.0 clients without Host: not a browser, nothing to rebind.
        return True
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        pass
    if hostname == "localhost" or "." not in hostname:
        return True
    if hostname.endswith(_PRIVATE_SUFFIXES):
        return True
    if hostname in extra:
        return True
    for entry in extra:
        if entry.startswith("*.") and hostname.endswith(entry[1:]):
            return True
    return False


def _public_hosts() -> Set[str]:
    try:
        from .. import auth
        return auth.active_public_hosts()
    except Exception:
        return set()


def _login_on() -> bool:
    try:
        from .. import auth
        return auth.blocks_rebinding()
    except Exception:
        return False


class HostGuardMiddleware:
    def __init__(self, app):
        self.app = app
        self.disabled = (os.environ.get("SIMPOSTER_HOST_CHECK") or "").strip().lower() in ("off", "0", "false", "no")
        self.extra = allowed_hosts_from_env()
        self._warned: Set[str] = set()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.disabled:
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or "/"
        if path in _EXEMPT_EXACT or path.startswith(_EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return
        host = None
        for k, v in scope.get("headers") or []:
            if k == b"host":
                host = v.decode("latin-1")
                break
        hostname = host_name(host)
        if host_is_allowed(hostname, self.extra) or _login_on() or (hostname and hostname in _public_hosts()):
            await self.app(scope, receive, send)
            return
        if hostname not in self._warned and len(self._warned) < 50:
            self._warned.add(hostname or "")
            logger.warning(
                "[SECURITY] Refused a request for host %r. If that is your own address for Simposter, "
                "add it to the ALLOWED_HOSTS environment variable, or turn on the login in "
                "Settings -> General and security and enter it as the Public address.", hostname)
        msg = ("Simposter doesn't answer to the address %s. If this is your own address for it, "
               "add it to the ALLOWED_HOSTS environment variable (for example ALLOWED_HOSTS=%s) "
               "and restart, or turn on the login in Settings -> General and security and enter it as the "
               "Public address there." % (hostname, hostname))
        if path.startswith("/api/"):
            response = JSONResponse({"detail": msg}, status_code=403)
        else:
            import html
            response = HTMLResponse(
                "<!doctype html><meta charset=utf-8><title>Simposter</title>"
                "<body style='font-family:sans-serif;max-width:40em;margin:4em auto;line-height:1.5'>"
                f"<h1>Address not allowed</h1><p>{html.escape(msg)}</p></body>", status_code=403)
        await response(scope, receive, send)
