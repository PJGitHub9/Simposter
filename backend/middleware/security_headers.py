"""
Security headers on every response (v2.2.0).

- ``X-Content-Type-Options: nosniff`` so a browser never guesses a file's type
  (an uploaded or imported file is only ever what its Content-Type says).
- ``Referrer-Policy: same-origin`` so Simposter's own addresses (which can carry
  a library or title id) aren't sent to TMDb, MediUX or other sites.
- Files under /assets/ (hashed names) may be kept by the browser for a year.
- An SVG response gets a sandboxing Content-Security-Policy, so a script inside
  an SVG can never run as a page of Simposter.
- ``FRAME_ANCESTORS`` (environment variable, optional): who may show Simposter in
  a frame, e.g. ``FRAME_ANCESTORS='self' https://homarr.lan``. Unset keeps
  today's behaviour (any page may frame it, which dashboards like Homarr and
  Organizr rely on).

Pure ASGI middleware so streaming responses are untouched.
"""

import os


def _frame_ancestors() -> str:
    return (os.environ.get("FRAME_ANCESTORS") or "").strip()


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app
        self.frame_ancestors = _frame_ancestors()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                names = {k.lower() for k, _ in headers}
                if b"x-content-type-options" not in names:
                    headers.append((b"x-content-type-options", b"nosniff"))
                if b"referrer-policy" not in names:
                    headers.append((b"referrer-policy", b"same-origin"))
                ctype = b""
                for k, v in headers:
                    if k.lower() == b"content-type":
                        ctype = v.lower()
                        break
                csp_parts = []
                if ctype.startswith(b"image/svg"):
                    csp_parts.append("default-src 'none'; style-src 'unsafe-inline'; sandbox")
                if self.frame_ancestors and ctype.startswith(b"text/html"):
                    csp_parts.append(f"frame-ancestors {self.frame_ancestors}")
                # The built app's files under /assets/ have a content hash in their
                # names, so a browser can keep them; a new build has new names.
                if (scope.get("path") or "").startswith("/assets/") and message.get("status") == 200 \
                        and b"cache-control" not in names:
                    headers.append((b"cache-control", b"public, max-age=31536000, immutable"))
                if csp_parts and b"content-security-policy" not in names:
                    headers.append((b"content-security-policy", "; ".join(csp_parts).encode("latin-1")))
                message = dict(message)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
