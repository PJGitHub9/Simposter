"""v2.2.0-beta.34: since v2.2.0-beta.32 every Jellyfin/Emby image upload crashed
(a name used before a local import of it). Each client's upload is called for
real here with the network replaced, and the mistake is searched for in all code."""
import ast
from pathlib import Path

import _harness
from backend.media_server import jellyfin_client
from backend.media_server.base import ImageType


class _Ok:
    status_code = 204
    def raise_for_status(self): pass


def _client():
    c = jellyfin_client.JellyfinClient.__new__(jellyfin_client.JellyfinClient)
    c.url, c.server_id = "http://jf.test", "jellyfin-1"
    c._headers, c.is_emby = (lambda: {}), False
    return c


def test_jellyfin_upload_posts_each_kind():
    sent = []
    real = jellyfin_client.requests
    class R:
        exceptions = real.exceptions
        post = staticmethod(lambda url, **k: sent.append(url) or _Ok())
        delete = staticmethod(lambda url, **k: _Ok())
        get = staticmethod(lambda url, **k: _Ok())
    jellyfin_client.requests = R
    try:
        for t in (ImageType.POSTER, ImageType.LOGO, ImageType.BACKDROP, ImageType.THUMB_ART):
            _client().upload_image("5", t, b"x" * 100, "image/png")
    finally:
        jellyfin_client.requests = real
    assert [u.rstrip("/").split("/")[-1] for u in sent] == ["Primary", "Logo", "Backdrop", "Thumb"], sent


def test_jellyfin_upload_retries_once():
    tries = []
    real, sleep = jellyfin_client.requests, jellyfin_client.time.sleep
    def post(url, **k):
        tries.append(url)
        if len(tries) == 1:
            raise real.exceptions.Timeout("slow")
        return _Ok()
    class R:
        exceptions = real.exceptions
    R.post = staticmethod(post)
    jellyfin_client.requests, jellyfin_client.time.sleep = R, lambda s: None
    try:
        _client().upload_image("5", ImageType.POSTER, b"x", "image/png")
    finally:
        jellyfin_client.requests, jellyfin_client.time.sleep = real, sleep
    assert len(tries) == 2


def test_no_name_is_used_before_its_local_import():
    bad = []
    for f in (Path(__file__).resolve().parents[1] / "backend").rglob("*.py"):
        for fn in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            first, used, todo = {}, [], list(fn.body)
            while todo:
                n = todo.pop()
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                    continue
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        k = a.asname or a.name.split(".")[0]
                        first[k] = min(first.get(k, n.lineno), n.lineno)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                    used.append((n.id, n.lineno))
                todo += ast.iter_child_nodes(n)
            bad += [f"{f.name}:{line} {k}" for k, line in used if k in first and line < first[k]]
    assert not bad, bad


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
