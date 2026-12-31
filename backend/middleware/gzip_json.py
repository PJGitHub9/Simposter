"""
gzip for text responses only (v2.2.0): JSON, HTML, JS, CSS, SVG and plain text.

/api/movies for a 10,000-title library is about 5 MB of JSON and about 0.2 MB
gzipped. Starlette's own GZipMiddleware would also re-compress every JPEG and
PNG (no gain, only CPU), so this one looks at the Content-Type first.
Streaming responses (event streams) and anything already encoded pass through.

Pure ASGI middleware.
"""

import zlib

_COMPRESSIBLE = (b"application/json", b"text/html", b"text/plain", b"text/css", b"text/javascript",
                 b"application/javascript", b"image/svg+xml", b"application/xml", b"text/xml",
                 b"text/csv", b"application/x-yaml", b"text/yaml")
_MIN_SIZE = 1024


class GZipTextMiddleware:
    def __init__(self, app, level: int = 5):
        self.app = app
        self.level = level

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        accepts = False
        for k, v in scope.get("headers") or []:
            if k == b"accept-encoding" and b"gzip" in v.lower():
                accepts = True
                break
        ranged = any(k == b"range" for k, _ in scope.get("headers") or [])
        if not accepts or ranged or scope.get("method") == "HEAD":
            await self.app(scope, receive, send)
            return

        state = {"start": None, "compress": None, "first": True}

        async def wrapped_send(message):
            t = message["type"]
            if t == "http.response.start":
                headers = message.get("headers") or []
                ctype, encoded, length = b"", False, None
                for k, v in headers:
                    lk = k.lower()
                    if lk == b"content-type":
                        ctype = v.lower()
                    elif lk == b"content-encoding":
                        encoded = True
                    elif lk == b"content-length":
                        try:
                            length = int(v)
                        except ValueError:
                            pass
                ok = (not encoded and ctype.startswith(_COMPRESSIBLE)
                      and not ctype.startswith(b"text/event-stream")
                      and (length is None or length >= _MIN_SIZE)
                      and message.get("status", 200) not in (204, 206, 304))
                if not ok:
                    state["compress"] = False
                    await send(message)
                    return
                state["start"] = message
                return
            if t == "http.response.body" and state["start"] is not None:
                body = message.get("body", b"")
                more = message.get("more_body", False)
                if state["first"]:
                    state["first"] = False
                    if not more and len(body) < _MIN_SIZE:
                        # Small after all: send as is.
                        start = state["start"]
                        state["start"] = None
                        await send(start)
                        await send(message)
                        return
                    start = dict(state["start"])
                    # A compressed body is a different set of bytes: no length, no ranges,
                    # and a weak ETag so it isn't taken for the plain one.
                    headers = []
                    for k, v in (start.get("headers") or []):
                        lk = k.lower()
                        if lk in (b"content-length", b"accept-ranges"):
                            continue
                        if lk == b"etag" and not v.startswith(b"W/"):
                            v = b"W/" + v
                        headers.append((k, v))
                    headers.append((b"content-encoding", b"gzip"))
                    vary = [i for i, (k, _) in enumerate(headers) if k.lower() == b"vary"]
                    if vary:
                        k, v = headers[vary[0]]
                        if b"accept-encoding" not in v.lower():
                            headers[vary[0]] = (k, v + b", Accept-Encoding")
                    else:
                        headers.append((b"vary", b"Accept-Encoding"))
                    start["headers"] = headers
                    state["compress"] = zlib.compressobj(self.level, zlib.DEFLATED, 31)
                    await send(start)
                c = state["compress"]
                data = c.compress(body)
                if not more:
                    data += c.flush()
                elif data:
                    data += c.flush(zlib.Z_SYNC_FLUSH)
                await send({"type": "http.response.body", "body": data, "more_body": more})
                return
            await send(message)

        await self.app(scope, receive, wrapped_send)
