"""v2.2.0 security work.

- An overlay asset from a shared file is only kept when it is a real PNG,
  JPEG or WebP, and is served with a type from its own extension (an
  "svg+xml" file used to run a script as Simposter's own page).
- The SSRF exception for Simposter's own paths can't be reached with %2e%2e.
- The Host check refuses names that aren't home-network names, so a DNS
  rebinding page can't read the API.
- The optional login: off by default; once on, every API call and page needs a
  session, an API key or the proxy header from a listed proxy; webhooks and
  the Poster API still work; changes made with the cookie need an Origin;
  SIMPOSTER_AUTH=off turns it off; failed logins lock the address.
- Text responses are gzipped, images aren't, and every response has nosniff.
"""
import base64
import io
import os

import _harness
from _harness import db
from fastapi.testclient import TestClient
from PIL import Image

from backend import auth, overlay_bundle
from backend.main import app
from backend.middleware import host_guard
from backend.middleware.validation import check_ssrf_safe


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (8, 6), (255, 0, 0, 255)).save(buf, "PNG")
    return buf.getvalue()


def _reset_auth():
    for name in ("auth.json", "auth.db"):
        p = auth._settings_dir() / name
        if p.exists():
            p.unlink()
    auth._config_cache = None
    auth._fail_by_ip.clear()
    auth._locked_until.clear()
    auth._name_failures.clear()
    os.environ.pop("SIMPOSTER_AUTH", None)


def test_asset_bundle_needs_a_real_image():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    counts = overlay_bundle.restore_assets([
        {"id": "evil-1", "name": "x", "file_type": "svg+xml", "file_name": "x.svg", "data": base64.b64encode(svg).decode()},
        {"id": "good-1", "name": "ok", "file_type": "svg+xml", "file_name": "ok.svg", "data": base64.b64encode(_png()).decode()},
    ])
    assert counts["saved"] == 1 and counts["missing"] == 1, counts
    assert db.get_overlay_asset("evil-1") is None
    good = db.get_overlay_asset("good-1")
    assert good["file_type"] == "png" and good["file_path"].endswith(".png"), good
    assert (good["width"], good["height"]) == (8, 6)
    c = TestClient(app)
    r = c.get("/api/overlay-assets/good-1/file")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png", r.headers
    assert r.headers.get("x-content-type-options") == "nosniff"
    # An old row that says svg+xml is not served as SVG any more.
    db.save_overlay_asset("old-1", "old", good["file_path"], "svg+xml", 8, 6)
    r = c.get("/api/overlay-assets/old-1/file")
    assert r.headers["content-type"] == "image/png"


def test_ssrf_own_path_exception_ignores_encoded_dots():
    assert check_ssrf_safe("http://127.0.0.1:9/api/movie/%2e%2e/%2e%2e/admin/secret") is not None
    assert check_ssrf_safe("http://127.0.0.1:9/api/movie/%252e%252e/x") is not None
    assert check_ssrf_safe("http://127.0.0.1:9/api/movie/..%5c..%5cx") is not None


def test_host_check():
    allowed = host_guard.host_is_allowed
    for h in ("192.168.1.5", "::1", "localhost", "unraid", "simposter", "nas.local", "box.lan",
              "media.home.arpa", "app.internal", "tower.tail1234.ts.net"):
        assert allowed(h, set()), h
    for h in ("evil.example", "simposter.example.com", "attacker.io"):
        assert not allowed(h, set()), h
    assert allowed("simposter.example.com", {"simposter.example.com"})
    assert allowed("a.example.com", {"*.example.com"})
    c = TestClient(app)
    r = c.get("/api/auth/status", headers={"Host": "rebind.attacker.example:8003"})
    assert r.status_code == 403 and "ALLOWED_HOSTS" in r.json()["detail"]
    # Webhooks and the Poster API are called by other servers under any name.
    r = c.get("/api/webhook/test", headers={"Host": "rebind.attacker.example"})
    assert r.status_code != 403
    assert c.get("/api/auth/status", headers={"Host": "192.168.1.9:8003"}).status_code == 200


def test_login_off_by_default():
    _reset_auth()
    c = TestClient(app)
    assert c.get("/api/auth/status").json()["enabled"] is False
    assert c.get("/api/auth/settings").status_code == 200
    assert c.get("/api/ui-settings").status_code == 200


def _turn_on(c, password="correct horse battery"):
    r = c.post("/api/auth/settings", json={"enabled": True, "method": "form", "username": "pj",
                                           "new_password": password})
    assert r.status_code == 200, r.text
    assert auth.COOKIE_NAME in r.cookies or auth.COOKIE_NAME in c.cookies
    return r


def test_login_on():
    _reset_auth()
    owner = TestClient(app)
    # Needs a name and a strong enough password.
    r = owner.post("/api/auth/settings", json={"enabled": True, "username": "pj", "new_password": "short"})
    assert r.status_code == 400
    _turn_on(owner)
    cfg = auth.load_config(force=True)
    assert cfg["password_hash"].startswith("scrypt$") and "correct horse" not in (auth._config_path().read_text())
    assert oct(auth._config_path().stat().st_mode & 0o777) == "0o600"
    # The browser that turned it on stays in.
    assert owner.get("/api/auth/settings").status_code == 200

    stranger = TestClient(app)
    r = stranger.get("/api/ui-settings")
    assert r.status_code == 401 and r.json().get("auth_required") is True
    r = stranger.get("/movies", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=%2Fmovies")
    assert stranger.get("/login").status_code == 200
    # Webhooks keep working (their own secret) and the Poster API isn't behind the login.
    assert stranger.get("/api/webhook/test").status_code != 401
    assert stranger.get("/poster").status_code != 401

    r = stranger.post("/api/auth/login", json={"username": "pj", "password": "wrong password!"})
    assert r.status_code == 401
    r = stranger.post("/api/auth/login", json={"username": "PJ", "password": "correct horse battery"})
    assert r.status_code == 200
    cookie = r.headers.get("set-cookie", "")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie.replace("Lax", "lax")
    assert stranger.get("/api/ui-settings").status_code == 200

    # A change with the cookie but no Origin (a forged form from another site) is refused.
    r = stranger.post("/api/auth/sessions/end-others")
    assert r.status_code == 403
    r = stranger.post("/api/auth/sessions/end-others", headers={"Origin": "http://testserver"})
    assert r.status_code == 200 and r.json()["ended"] >= 1
    # That ended the owner's session too.
    assert owner.get("/api/auth/settings").status_code == 401
    assert owner.post("/api/auth/login", json={"username": "pj", "password": "correct horse battery"}).status_code == 200

    # Changing the settings asks for the current password.
    r = owner.post("/api/auth/settings", json={"enabled": False, "username": "pj"},
                   headers={"Origin": "http://testserver"})
    assert r.status_code == 403
    # API key for scripts.
    assert owner.post("/api/auth/api-key", headers={"Origin": "http://testserver"}).status_code == 403
    key = owner.post("/api/auth/api-key", headers={"Origin": "http://testserver"},
                     json={"current_password": "correct horse battery"}).json()["api_key"]
    assert "api_key" not in auth._config_path().read_text().replace("api_key_hash", "").replace("api_key_hint", "")
    assert key not in auth._config_path().read_text()
    script = TestClient(app)
    assert script.get("/api/ui-settings", headers={"X-Api-Key": key}).status_code == 200
    assert script.get("/api/ui-settings", headers={"X-Api-Key": key + "x"}).status_code == 401

    # Logout ends the session.
    stranger.post("/api/auth/logout")
    assert stranger.get("/api/ui-settings").status_code == 401

    # The recovery switch.
    os.environ["SIMPOSTER_AUTH"] = "off"
    try:
        assert TestClient(app).get("/api/ui-settings").status_code == 200
    finally:
        os.environ.pop("SIMPOSTER_AUTH", None)

    # Turning it off with the password.
    r = owner.post("/api/auth/settings", json={"enabled": False, "username": "pj",
                                               "current_password": "correct horse battery"},
                   headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    assert TestClient(app).get("/api/ui-settings").status_code == 200
    _reset_auth()


def test_failed_logins_lock_the_address():
    _reset_auth()
    owner = TestClient(app)
    _turn_on(owner)
    auth._name_failures.clear()
    c = TestClient(app)
    for _ in range(auth.FAIL_LIMIT):
        c.post("/api/auth/login", json={"username": "pj", "password": "x" * 12})
    r = c.post("/api/auth/login", json={"username": "pj", "password": "correct horse battery"})
    assert r.status_code == 429 and "Too many" in r.json()["detail"]
    # Guesses at other names from the same address count towards a larger limit.
    auth._name_failures.clear()
    for i in range(auth.IP_FAIL_LIMIT):
        auth.check_login(f"name{i}", "x" * 12, "testclient")
    assert "Too many" in auth.check_login("someone", "x" * 12, "testclient")[1]
    _reset_auth()


def test_proxy_header_only_from_listed_proxy():
    _reset_auth()
    owner = TestClient(app)
    _turn_on(owner)
    cfg = dict(auth.load_config())
    cfg.update({"method": "proxy", "trusted_proxies": ["10.9.9.9/32"]})
    auth.save_config(cfg)
    h = {"remote-user": "pj"}
    assert auth.request_identity("10.9.9.9", h, {}) == "pj"
    assert auth.request_identity("192.168.1.20", h, {}) is None
    # Local network pass: never for a request a proxy passed on, unless that proxy is listed.
    cfg["local_bypass"] = True
    auth.save_config(cfg)
    assert auth.request_identity("192.168.1.20", {}, {}) == "local-network"
    assert auth.request_identity("8.8.4.4", {}, {}) is None
    # Never through a proxy, listed or not, whatever it says about the client.
    assert auth.request_identity("192.168.1.20", {"x-forwarded-for": "8.8.8.8"}, {}) is None
    assert auth.request_identity("10.9.9.9", {"x-forwarded-for": "8.8.8.8"}, {}) is None
    assert auth.request_identity("10.9.9.9", {"x-forwarded-for": "192.168.1.30"}, {}) is None
    assert auth.request_identity("10.9.9.9", {}, {}) is None
    assert not auth.blocks_rebinding()
    # The client address through a listed proxy is never the proxy's own.
    assert auth.client_ip("10.9.9.9", {})[0] is None
    assert auth.client_ip("10.9.9.9", {"x-forwarded-for": "1.2.3.4"})[0] == "1.2.3.4"
    _reset_auth()


def test_no_takeover_while_login_is_off():
    """A password saved but the login off: someone else on the network can't make an
    API key, turn the login on or change anything without that password, and
    whatever was handed out while it was off stops working when it goes on."""
    _reset_auth()
    owner = TestClient(app)
    _turn_on(owner)
    owner.post("/api/auth/settings", json={"enabled": False, "username": "pj", "current_password": "correct horse battery"},
               headers={"Origin": "http://testserver"})
    stranger = TestClient(app)
    assert stranger.post("/api/auth/api-key").status_code in (400, 403)
    assert stranger.post("/api/auth/settings", json={"enabled": True, "username": "pj"}).status_code == 403
    assert stranger.post("/api/auth/settings", json={"enabled": False, "username": "pj", "session_days": 365}).status_code == 403
    # No API key while the login is off, even with the password (beta.5).
    assert owner.post("/api/auth/api-key", json={"current_password": "correct horse battery"}).status_code == 400
    # With the login off only the switch changes: no new password, user name or proxy settings.
    r = owner.post("/api/auth/settings", json={"enabled": False, "username": "other", "new_password": "another long password",
                                               "current_password": "correct horse battery"})
    assert r.status_code == 400
    r = owner.post("/api/auth/settings", json={"enabled": False, "username": "other", "method": "proxy",
                                               "trusted_proxies": ["10.1.1.1"], "local_bypass": True,
                                               "current_password": "correct horse battery"})
    assert r.status_code == 200
    v = auth.settings_view()
    assert v["username"] == "pj" and v["method"] == "form" and v["trusted_proxies"] == [] and not v["local_bypass"]
    r = owner.post("/api/auth/settings", json={"enabled": True, "username": "pj", "current_password": "correct horse battery"})
    assert r.status_code == 200
    assert owner.get("/api/ui-settings").status_code == 200
    _reset_auth()


def test_parallel_guesses_are_counted():
    _reset_auth()
    owner = TestClient(app)
    _turn_on(owner)
    auth._name_failures.clear()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda i: auth.check_login("pj", f"guess number {i}", "203.0.113.9")[1], range(20)))
    assert sum(1 for m in results if m and "Too many" in m) >= 14, results
    _reset_auth()


def test_own_uploads_are_read_from_disk():
    """With the login on, an uploaded poster's full address (as the editor sends it)
    is read from the upload folder, not fetched over HTTP without a session."""
    from backend import rendering
    from backend.config import settings
    Path = __import__("pathlib").Path
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    (Path(settings.UPLOAD_DIR) / "bg_1_abc.png").write_bytes(_png())
    assert rendering._read_own_cached_poster("http://simposter.lan:8003/api/uploaded/bg_1_abc.png") == _png()
    assert rendering._read_own_cached_poster("/api/uploaded/bg_1_abc.png") == _png()
    assert rendering._read_own_cached_poster("http://x/api/uploaded/..%2fsecret") is None
    assert rendering._read_own_cached_poster("http://x/api/uploaded/missing.png") is None


def test_webhooks_need_a_secret_while_login_is_on():
    _reset_auth()
    from backend.api import webhooks
    from backend.config import settings
    from fastapi import HTTPException
    from starlette.requests import Request

    def req():
        return Request({"type": "http", "method": "POST", "path": "/api/webhook/radarr", "query_string": b"",
                        "headers": [], "server": ("testserver", 80), "scheme": "http", "root_path": ""})
    old = settings.WEBHOOK_SECRET
    try:
        object.__setattr__(settings, "WEBHOOK_SECRET", "")
        webhooks.verify_webhook_secret(req())  # login off, no secret: accepted as before
        owner = TestClient(app)
        _turn_on(owner)
        try:
            webhooks.verify_webhook_secret(req())
            raise AssertionError("accepted a webhook with no secret while the login is on")
        except HTTPException as e:
            assert e.status_code == 401 and "webhook secret" in e.detail
        object.__setattr__(settings, "WEBHOOK_SECRET", "s3cret")
        r = TestClient(app).post("/api/webhook/radarr?secret=wrong", json={})
        assert r.status_code == 401
    finally:
        object.__setattr__(settings, "WEBHOOK_SECRET", old)
        _reset_auth()


def test_old_upgrade_backups_are_pruned():
    import time as _t
    folder = db.DB_PATH.parent
    for f in folder.glob("simposter_*.db.bak*"):
        f.unlink()
    names = [f"simposter_v2.1.{i}.db.bak" for i in range(8)] + ["simposter_v2.1.7.db.bak.1",
                                                                "simposter_before-restore-20261227-010000.db.bak"]
    for i, n in enumerate(names):
        f = folder / n
        f.write_bytes(b"x")
        os.utime(f, (_t.time() - 1000 + i, _t.time() - 1000 + i))
    removed = db.prune_upgrade_backups(5)
    left = sorted(f.name for f in folder.glob("simposter_*.db.bak*"))
    assert "simposter_before-restore-20261227-010000.db.bak" in left
    upgrade_left = [n for n in left if "before-restore" not in n]
    assert len(upgrade_left) == 5 and len(removed) == 4, (left, removed)
    assert "simposter_v2.1.7.db.bak.1" in upgrade_left and "simposter_v2.1.0.db.bak" not in left


def test_jpeg_uploads_option():
    """v2.2.0-beta.4: posters go to media servers as PNG unless Settings -> Output's
    "Send posters to media servers as JPEG" is on."""
    from backend.api.save import encode_poster_for_plex
    img = Image.new("RGB", (200, 300), (120, 30, 200))
    data, ctype = encode_poster_for_plex(img)
    assert ctype == "image/png" and data.startswith(b"\x89PNG")
    c = TestClient(app)
    ui = c.get("/api/ui-settings").json()
    assert ui["imageQuality"]["serverUploadFormat"] == "png"
    ui["imageQuality"]["serverUploadFormat"] = "jpeg"
    ui["imageQuality"]["jpgQuality"] = 40
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    assert c.get("/api/ui-settings").json()["imageQuality"]["serverUploadFormat"] == "jpeg"
    data, ctype = encode_poster_for_plex(img)
    assert ctype == "image/jpeg" and data[:2] == b"\xff\xd8"
    from PIL import Image as _I
    import io as _io
    back = _I.open(_io.BytesIO(data))
    assert back.size == (200, 300)


def test_gzip_and_headers():
    c = TestClient(app)
    r = c.get("/api/auth/settings")
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("referrer-policy") == "same-origin"
    from backend.middleware.gzip_json import GZipTextMiddleware
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route
    big = {"rows": [{"title": f"Movie {i}", "year": 2000 + i % 25} for i in range(2000)]}
    inner = Starlette(routes=[
        Route("/j", lambda req: JSONResponse(big)),
        Route("/i", lambda req: Response(b"\x89PNG" + b"0" * 5000, media_type="image/png")),
    ])
    t = TestClient(GZipTextMiddleware(inner))
    r = t.get("/j", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip" and r.json() == big
    r = t.get("/i", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in r.headers
    r = t.get("/j", headers={"Accept-Encoding": "gzip", "Range": "bytes=0-10"})
    assert "content-encoding" not in r.headers


if __name__ == "__main__":
    _harness.run([test_asset_bundle_needs_a_real_image, test_ssrf_own_path_exception_ignores_encoded_dots,
                  test_host_check, test_login_off_by_default, test_login_on,
                  test_failed_logins_lock_the_address, test_proxy_header_only_from_listed_proxy,
                  test_no_takeover_while_login_is_off, test_parallel_guesses_are_counted, test_own_uploads_are_read_from_disk,
                  test_webhooks_need_a_secret_while_login_is_on, test_old_upgrade_backups_are_pruned, test_jpeg_uploads_option,
                  test_gzip_and_headers])
