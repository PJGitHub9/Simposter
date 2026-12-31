"""v2.2.0-beta.7: tests from the independent audit of the login and proxy code."""
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path

import _harness
from _harness import db
from fastapi.testclient import TestClient
from PIL import Image

from backend import auth, config
from backend.api import auth as api_auth
from backend.config import settings
from backend.main import app
from backend.middleware.auth_guard import AuthGuardMiddleware, _cookies

PW = "correct horse battery"
ORIGIN = {"Origin": "http://testserver"}


def _reset():
    for f in auth._settings_dir().glob("auth.*"):
        f.unlink()
    auth._config_cache = None
    for d in (auth._fail_by_ip, auth._locked_until, auth._name_failures, auth._session_memo):
        d.clear()
    os.environ.pop("SIMPOSTER_AUTH", None)


def _on(**extra):
    _reset()
    c = TestClient(app)
    r = c.post("/api/auth/settings", json={"enabled": True, "username": "pj", "new_password": PW, **extra})
    assert r.status_code == 200, r.text
    return c


def _off(c):
    r = c.post("/api/auth/settings", json={"enabled": False, "username": "pj", "current_password": PW}, headers=ORIGIN)
    assert r.status_code == 200, r.text


def _login(c, **kw):
    return c.post("/api/auth/login", json={"username": "pj", "password": PW}, **kw)


class _Logs(logging.Handler):
    def __enter__(self):
        self.lines = []
        self.setFormatter(config.RedactingFormatter("%(message)s"))
        logging.getLogger("simposter").addHandler(self)
        return self

    def __exit__(self, *a):
        logging.getLogger("simposter").removeHandler(self)

    def emit(self, record):
        self.lines.append(self.format(record))


def test_every_route_needs_the_login():
    _on()
    old = settings.WEBHOOK_SECRET
    object.__setattr__(settings, "WEBHOOK_SECRET", "a-webhook-secret")
    try:
        c = TestClient(app)
        # Reachable on purpose; the Poster API answers 404 while it is off.
        public = {("get", "/api/auth/status"), ("post", "/api/auth/logout"), ("get", "/login"), ("get", "/poster"),
                  ("get", "/api/poster"), ("get", "/api/poster/{media_type}/{tmdb_id}"), ("get", "/api/webhook/test")}
        reached, n = set(), 0
        for path, methods in app.openapi()["paths"].items():
            for m in methods:
                n += 1
                kw = {} if m == "get" else {"json": {}}
                r = c.request(m.upper(), re.sub(r"\{[^}]+\}", "1", path), follow_redirects=False, **kw)
                if r.status_code not in (401, 303):
                    reached.add((m, path))
        assert n > 300 and reached == public, reached ^ public
        for p in ("/docs", "/redoc", "/openapi.json", "/", "/index.html", "/settings", "/API/ui-settings",
                  "//api/ui-settings", "/api/webhook/../ui-settings", "/assets/../api/ui-settings"):
            assert c.get(p, follow_redirects=False).status_code in (303, 401), p
        for m in ("HEAD", "OPTIONS", "PROPFIND"):
            assert c.request(m, "/api/ui-settings").status_code == 401, m
    finally:
        object.__setattr__(settings, "WEBHOOK_SECRET", old)
        _reset()


def test_login_file_is_out_of_reach_while_login_is_off():
    """Setting the save location to /config made Local Assets read and delete
    settings/auth.json, and with it the saved password: anyone could then set their own."""
    owner = _on()
    _off(owner)
    c = TestClient(app)
    ui = c.get("/api/ui-settings").json()
    ui["movieSaveLocation"] = ui["tvShowSaveLocation"] = "/config/{title}.jpg"
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    img = Path(settings.CONFIG_DIR) / "ok.png"
    Image.new("RGB", (4, 4)).save(img)
    assert c.get("/api/local-assets/ok.png").status_code == 200
    for name in ("auth.json", "auth.db", "simposter.db"):
        (auth._settings_dir() / name).touch()
        assert c.get(f"/api/local-assets/settings/{name}").status_code == 404
        assert c.delete(f"/api/local-assets/settings/{name}").status_code == 404
        c.post("/api/local-assets/delete-bulk", json={"paths": [f"settings/{name}"]})
        assert c.post("/api/local-assets/rename", json={"path": f"settings/{name}", "new_name": "x.png"}).status_code == 404
        assert (auth._settings_dir() / name).exists()

    # The same through paths in the database, which a restored database can hold.
    db.save_overlay_asset("evil", "evil", "settings/auth.json", "png", 1, 1)
    assert c.get("/api/overlay-assets/evil/file").status_code == 404
    c.delete("/api/overlay-assets/evil")
    assert auth._config_path().exists()
    from backend import poster_api_store as store
    db.poster_api_cache_put("movie", 5, -1, "", "pinned", str(auth._config_path()), "x", "")
    assert store.get_entry(store.CacheKey("movie", 5, None, "", ""), "pinned") is None
    link = Path(settings.CONFIG_DIR) / "innocent.png"
    link.symlink_to(auth._config_path())
    assert auth.is_login_file(link) and c.get("/api/local-assets/innocent.png").status_code == 404
    assert auth.settings_view()["has_password"]
    _reset()


def test_unreadable_config_does_not_turn_the_login_off():
    _on()
    real = Path.stat

    def broken(exc):
        def stat(self, *a, **k):
            if self.name == "auth.json":
                raise exc
            return real(self, *a, **k)
        return stat
    try:
        Path.stat = broken(PermissionError("no"))
        assert auth.load_config(force=True)["enabled"]  # running
        auth._config_cache = None
        assert auth.load_config(force=True)["enabled"] and not auth.load_config()["password_hash"]  # just started
    finally:
        Path.stat = real
    # The config folder went away (a network mount) while running.
    assert auth.load_config(force=True)["enabled"]
    orig = auth._settings_dir
    auth._settings_dir = lambda: Path("/nowhere/at/all")
    try:
        assert auth.load_config(force=True)["enabled"]
    finally:
        auth._settings_dir = orig
    # Deleting the file on purpose still turns it off.
    auth._config_path().unlink()
    assert not auth.load_config(force=True)["enabled"]
    _reset()


def test_session_rotation_logout_and_expiry():
    c = _on()
    first = c.cookies[auth.COOKIE_NAME]
    assert auth.session_user(first) == "pj"
    assert _login(c).status_code == 200
    second = c.cookies[auth.COOKIE_NAME]
    assert second != first and auth.session_user(first) is None and auth.session_user(second) == "pj"
    # A token a visitor brings is never adopted.
    f = TestClient(app, cookies={auth.COOKIE_NAME: "chosen-by-attacker"})
    r = _login(f)
    assert "chosen-by-attacker" not in r.headers["set-cookie"] and auth.session_user("chosen-by-attacker") is None
    # Only the hash is stored.
    with sqlite3.connect(auth._db_path()) as con:
        assert second not in str(con.execute("SELECT * FROM sessions").fetchall())
    # A shorter "stay logged in" counts for sessions made before it.
    with auth._conn() as con:
        con.execute("UPDATE sessions SET created = created - 3*86400")
    auth._forget_sessions()
    assert auth.session_user(second) == "pj"
    auth.save_config({**auth.load_config(), "session_days": 2})
    auth._forget_sessions()
    assert auth.session_user(second) is None
    # Logout ends the session on the server.
    assert _login(c).status_code == 200
    third = c.cookies[auth.COOKIE_NAME]
    c.post("/api/auth/logout")
    assert auth.session_user(third) is None
    _reset()


def test_ended_session_is_not_remembered_by_a_check_in_progress():
    c = _on()
    token = c.cookies[auth.COOKIE_NAME]
    auth._forget_sessions()
    real = auth._conn

    def conn_then_logout():
        con = real()

        class Slow:
            def __enter__(self):
                con.__enter__()
                return self

            def __exit__(self, *a):
                return con.__exit__(*a)

            def execute(self, q, *a):
                out = con.execute(q, *a)
                if q.startswith("SELECT"):
                    row = out.fetchone()
                    auth._conn = real
                    auth.end_session(token)  # logs out right after the row was read

                    class R:
                        def fetchone(self):
                            return row
                    auth._last_seen_written[auth._token_hash(token)] = time.time()
                    return R()
                return out
        return Slow()
    auth._conn = conn_then_logout
    try:
        auth.session_user(token)
    finally:
        auth._conn = real
    assert auth.session_user(token) is None
    _reset()


def test_cookie_marks():
    _on()
    r = _login(TestClient(app), headers=ORIGIN)
    ck = r.headers["set-cookie"].lower()
    assert "httponly" in ck and "samesite=lax" in ck and "path=/" in ck and "max-age=" in ck and "secure" not in ck
    # Behind an https proxy that isn't listed, and on https itself.
    for kw in ({"headers": {"X-Forwarded-Proto": "https"}}, {"headers": {"Origin": "https://testserver"}}):
        assert "secure" in _login(TestClient(app), **kw).headers["set-cookie"].lower()
    s = TestClient(app, base_url="https://testserver")
    assert "secure" in _login(s).headers["set-cookie"].lower()
    # Another app's odd cookie on the same host name doesn't hide the session.
    jar = _cookies({"cookie": 'other={"a": [1, 2]}; simposter_session=abc'})
    assert jar[auth.COOKIE_NAME] == "abc"
    _reset()


def test_csrf():
    c = _on()
    url = "/api/auth/sessions/end-others"
    assert c.post(url, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post(url, headers={"Origin": "null"}).status_code == 403
    assert c.post(url, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post(url, headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert c.post(url).status_code == 403
    # Also for a session while the proxy method is on.
    auth.save_config({**auth.load_config(), "method": "proxy", "trusted_proxies": ["10.9.9.9/32"]})
    assert c.post(url).status_code == 403
    assert c.post(url, headers=ORIGIN).status_code == 200
    # Login CSRF: another site can't log this browser in.
    assert _login(TestClient(app), headers={"Origin": "https://evil.example"}).status_code == 403
    _reset()


def test_lockout_cannot_be_dodged():
    _on()
    auth.save_config({**auth.load_config(), "trusted_proxies": ["10.9.9.9/32"]})
    c = TestClient(app)
    codes = []
    for i in range(7):
        auth._name_failures.clear()
        codes.append(c.post("/api/auth/login", json={"username": ["pj", "PJ", " pj "][i % 3], "password": "wrong wrong"},
                            headers={"X-Forwarded-For": f"203.0.113.{i}", "X-Real-IP": f"203.0.113.{i}"}).status_code)
    assert codes == [401] * 5 + [429] * 2, codes  # forged addresses from a peer that isn't a listed proxy
    # Through a listed proxy: the address the proxy added, not the ones in front of it.
    assert auth.client_ip("10.9.9.9", {"x-forwarded-for": "1.1.1.1, 198.51.100.7"})[0] == "198.51.100.7"
    h = auth.header_map([(b"X-Forwarded-For", b"1.1.1.1"), (b"X-Forwarded-For", b"198.51.100.7")])
    assert auth.client_ip("10.9.9.9", h)[0] == "198.51.100.7"
    assert auth._ip_key("2001:db8::1") == auth._ip_key("2001:db8::ffff:2")
    # Good logins don't use up the address's tries.
    _on()
    for _ in range(auth.IP_FAIL_LIMIT + 3):
        assert auth.check_login("pj", PW, "192.0.2.1")[0]
    # The delay for a name ends with the window.
    auth._name_failures["pj"] = (9, time.time())
    assert auth.begin_login("pj", "192.0.2.2")[0] == 5.0
    auth._name_failures["pj"] = (9, time.time() - auth.FAIL_WINDOW - 1)
    assert auth.begin_login("pj", "192.0.2.3")[0] == 0
    _reset()


def test_password_hash():
    _on()
    h = auth.load_config()["password_hash"]
    assert h.startswith("scrypt$16384$8$5$") and auth.hash_password(PW) != auth.hash_password(PW)
    assert auth._config_path().stat().st_mode & 0o777 == 0o600 and auth._db_path().stat().st_mode & 0o777 == 0o600
    # A beta.1-6 hash still works and is made again at the next login.
    p = auth._SCRYPT_P
    auth._SCRYPT_P = 1
    old = auth.hash_password(PW)
    auth._SCRYPT_P = p
    auth.save_config({**auth.load_config(), "password_hash": old})
    assert not auth.check_login("pj", "wrong password", "192.0.2.9")[0] and auth.load_config()["password_hash"] == old
    assert auth.check_login("pj", PW, "192.0.2.9")[0]
    new = auth.load_config()["password_hash"]
    assert not auth.needs_rehash(new) and auth.verify_password(PW, new)
    # A wrong name costs one full password check too.
    seen, real = [], auth.verify_password
    auth.verify_password = lambda pw, st: seen.append(st) or real(pw, st)
    try:
        auth.finish_login("nobody", PW, "192.0.2.10")
    finally:
        auth.verify_password = real
    assert seen == [new]
    for bad in ("", "x", "scrypt$1$2", "md5$1$1$1$aa$aa"):
        assert not auth.verify_password(PW, bad)
    _reset()


def test_proxy_header_rules():
    c = _on()
    for h in ("Host", "User-Agent", "X-Forwarded-For", "Accept", "Sec-Fetch-Site", "Cookie", "bad name", "a:b"):
        r = c.post("/api/auth/settings", headers=ORIGIN, json={
            "enabled": True, "username": "pj", "method": "proxy", "proxy_header": h,
            "trusted_proxies": ["10.9.9.9"], "current_password": PW})
        assert r.status_code == 400, h
    for h in ("Remote-User", "X-authentik-username", "Tailscale-User-Login", "X-Forwarded-User",
              "Cf-Access-Authenticated-User-Email", "X-Auth-Request-Email"):
        assert auth.proxy_header_problem(h) is None, h
    for wide in ("0.0.0.0/0", "::/0"):
        r = c.post("/api/auth/settings", headers=ORIGIN, json={
            "enabled": True, "username": "pj", "method": "proxy", "trusted_proxies": [wide], "current_password": PW})
        assert r.status_code == 400
    cfg = {**auth.load_config(), "method": "proxy", "trusted_proxies": ["10.9.9.9/32"]}
    # One saved by an older build is ignored.
    auth.save_config({**cfg, "proxy_header": "User-Agent"})
    assert auth.identify("10.9.9.9", {"user-agent": "x"}, {}) == (None, "")
    auth.save_config({**cfg, "proxy_header": "Remote-User"})
    one = auth.header_map([(b"Remote-User", b"pj")])
    two = auth.header_map([(b"Remote-User", b"admin"), (b"remote-user", b"pj")])
    assert auth.identify("10.9.9.9", one, {}) == ("pj", "proxy")
    assert auth.identify("::ffff:10.9.9.9", one, {}) == ("pj", "proxy")
    assert auth.identify("10.9.9.9", two, {}) == (None, "")
    for peer in ("10.9.9.10", "127.0.0.1", None, "testclient"):
        assert auth.identify(peer, one, {}) == (None, ""), peer
    # Over HTTP, from an address that isn't listed, whatever it claims.
    assert TestClient(app).get("/api/ui-settings", headers={
        "Remote-User": "pj", "X-Forwarded-For": "10.9.9.9", "X-Real-IP": "10.9.9.9"}).status_code == 401
    _reset()


def test_local_bypass():
    _on(local_bypass=True)
    ok = auth.local_bypass_applies
    for peer in ("192.168.1.2", "10.0.0.2", "127.0.0.1", "::1", "fd00::2", "::ffff:192.168.1.2"):
        assert ok(peer, {}), peer
    for peer in ("8.8.8.8", "2606:4700::1", "::ffff:8.8.8.8", "100.64.0.1", None, "testclient"):
        assert not ok(peer, {}), peer
    for h in ("x-forwarded-for", "x-real-ip", "forwarded", "via", "cf-connecting-ip", "x-forwarded-host"):
        assert not ok("192.168.1.2", {h: "192.168.1.3"}) and not ok("192.168.1.2", {h: ""}), h
    # The Host check stays on, so a rebinding page can't use it, and settings still need the password.
    lan = TestClient(app, client=("192.168.1.2", 5))
    assert lan.get("/api/ui-settings").status_code == 200
    assert lan.get("/api/ui-settings", headers={"Host": "evil.example"}).status_code == 403
    assert lan.post("/api/auth/settings", json={"enabled": False}, headers=ORIGIN).status_code == 403
    assert TestClient(app, client=("8.8.8.8", 5)).get("/api/ui-settings").status_code == 401
    _reset()


def test_login_details_stay_put_while_login_is_off():
    c = TestClient(app)
    _reset()
    # Nothing saved yet: nothing can be prepared while it's off.
    assert c.post("/api/auth/settings", json={"enabled": False, "username": "x", "new_password": PW}).status_code == 400
    c.post("/api/auth/settings", json={"enabled": False, "username": "x", "method": "proxy", "local_bypass": True,
                                       "trusted_proxies": ["10.0.0.0/8"]})
    v = auth.settings_view()
    assert not v["username"] and not v["has_password"] and not v["local_bypass"] and not v["trusted_proxies"]
    owner = _on()
    _login(owner)
    os.environ["SIMPOSTER_AUTH"] = "off"  # the recovery switch
    try:
        s = TestClient(app)
        assert s.get("/api/auth/sessions").json() == {"sessions": []}
        assert s.post("/api/auth/sessions/end-others").status_code == 409
        assert s.post("/api/auth/settings", json={"enabled": True, "username": "pj", "new_password": "another one 123"}).status_code == 403
    finally:
        os.environ.pop("SIMPOSTER_AUTH")
    assert owner.get("/api/ui-settings").status_code == 200
    _reset()


def test_no_secrets_in_logs():
    _on()
    with _Logs() as logs:
        c = TestClient(app)
        c.post("/api/auth/login", json={"username": "my real password", "password": "typed-password"})
        c.post("/api/auth/login", json={"username": "pj", "password": "typed-password"})
        assert _login(c).status_code == 200
        for _ in range(8):
            auth._name_failures.clear()
            c.post("/api/auth/login", json={"username": "my real password", "password": "typed-password"})
        c.post("/api/webhook/radarr?secret=wrong-hook-secret", json={})
    text = "\n".join(logs.lines)
    assert "[AUTH]" in text and "Too many failed" in text
    for s in ("typed-password", "my real password", PW, c.cookies[auth.COOKIE_NAME], "scrypt$", "wrong-hook-secret"):
        assert s not in text, s
    r = config.redact_secrets
    assert "hunter2" not in r("GET http://bob:hunter2@192.168.1.5:32400/x failed")
    assert r("http://192.168.1.5:32400/x@y") == "http://192.168.1.5:32400/x@y"
    assert "abcd" not in r("/api/v2/pins/1?code=abcd")
    assert "abcd" not in r('"POST /api/webhook/radarr?library=1&secret=abcd HTTP/1.1"')
    assert "abcd" not in r("/poster?tmdb_id=1&key=abcd")
    _reset()


def test_private_cache_and_websocket():
    import asyncio
    c = _on()

    async def inner(scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.accept"})
            return
        h = [(b"cache-control", scope["cc"])] if scope.get("cc") else []
        await send({"type": "http.response.start", "status": 200, "headers": h})
        await send({"type": "http.response.body", "body": b""})

    def call(type_, headers=(), cc=None):
        out = []

        async def send(m):
            out.append(m)

        async def go():
            await AuthGuardMiddleware(inner)({"type": type_, "path": "/api/x", "method": "GET", "cc": cc,
                                              "client": ("192.0.2.1", 1), "headers": list(headers)}, None, send)
        asyncio.run(go())
        return out[0]
    ck = (b"cookie", f"{auth.COOKIE_NAME}={c.cookies[auth.COOKIE_NAME]}".encode())
    cc = lambda v: dict(call("http", [ck], v)["headers"])[b"cache-control"]
    assert cc(b"public, max-age=31536000, immutable") == b"private, max-age=31536000, immutable"
    assert cc(b"no-store") == b"no-store" and cc(None) == b"private"
    assert call("websocket")["type"] == "websocket.close"
    host = (b"host", b"simposter.lan")
    assert call("websocket", [ck, host, (b"origin", b"https://evil.example")])["type"] == "websocket.close"
    assert call("websocket", [ck, host, (b"origin", b"http://simposter.lan")])["type"] == "websocket.accept"
    _reset()


def test_login_page_next_stays_here():
    from backend.login_page import LOGIN_HTML
    assert "return u.href;" in LOGIN_HTML and "u.pathname + u.search" not in LOGIN_HTML


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
