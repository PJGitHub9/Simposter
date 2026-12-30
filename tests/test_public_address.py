"""v2.2.0-beta.8: the Public address in Settings -> General and security feeds the address check."""
import os

import _harness  # noqa: F401  (sets up the test config folder)
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.middleware import host_guard, origin_guard

PW = "correct horse battery"
ORIGIN = {"Origin": "http://testserver"}
HOST = "simposter.mydomain.com"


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


def _save(c, **kw):
    body = {"enabled": True, "username": "pj", "current_password": PW}
    body.update(kw)
    return c.post("/api/auth/settings", json=body, headers=ORIGIN)


def test_cleaning():
    ok = {
        HOST: HOST,
        "https://Simposter.MyDomain.com/": HOST,
        "http://simposter.mydomain.com:8443": HOST,
        "simposter.mydomain.com.": HOST,
        "xn--bcher-kva.example": "xn--bcher-kva.example",
    }
    for raw, want in ok.items():
        assert auth.clean_public_host(raw) == want, raw
    bad = ["", "unraid", "1.2.3.4", "::1", "[::1]", "https://x.com/path", "https://x.com//", "javascript://x.com",
           "ftp://x.com", "user@x.com", "http://x.com:80@evil.com", "x.com\\@evil.com", "*.x.com", "x.com?a",
           "x.com#f", "x..com", "-x.com", "x_y.com", "x.com:abc", "x.com:0", "x.com:99999", "a.123",
           "évil.com", "x.com/..", "x .com", "x.com%2f", "a" * 64 + ".com"]
    for raw in bad:
        try:
            auth.clean_public_host(raw)
        except ValueError:
            continue
        raise AssertionError(f"accepted {raw!r}")


def test_saved_and_used_while_login_is_on():
    c = _on()
    # Not checked while the login is on and local-network access is off: any name works.
    assert c.get("/api/auth/status", headers={"Host": HOST}).status_code == 200
    # With "Don't ask on my local network", unknown names are refused again...
    assert _save(c, local_bypass=True).status_code == 200
    stranger = TestClient(app)
    r = stranger.get("/api/auth/status", headers={"Host": HOST})
    assert r.status_code == 403 and "Public address" in r.json()["detail"]
    # ...until the name is saved as the Public address.
    r = _save(c, local_bypass=True, public_hosts=["https://Simposter.MyDomain.com/"])
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["public_hosts"] == [HOST]
    assert auth.active_public_hosts() == {HOST}
    assert stranger.get("/api/auth/status", headers={"Host": HOST}).status_code == 200
    assert stranger.get("/api/auth/status", headers={"Host": HOST + ":443"}).status_code == 200
    # Only that name: a look-alike or a name under it is still refused.
    for other in ("evil.mydomain.com", "simposter.mydomain.com.evil.example", "xsimposter.mydomain.com"):
        assert stranger.get("/api/auth/status", headers={"Host": other}).status_code == 403, other
    # Bad input is refused and nothing is saved.
    for bad in (["https://x.com/path"], ["*.mydomain.com"], ["1.2.3.4"], ["a.com", "b.com", "c.com", "d.com", "e.com", "f.com"]):
        r = _save(c, local_bypass=True, public_hosts=bad)
        assert r.status_code == 400, (bad, r.text)
    assert auth.public_hosts() == {HOST}
    # A cleared field removes it.
    assert _save(c, local_bypass=True, public_hosts=[]).status_code == 200
    assert auth.active_public_hosts() == set()
    _reset()


def test_cross_site_check_accepts_the_public_address():
    hdr = {"origin": "https://" + HOST, "host": "simposter:8003"}
    assert origin_guard.is_cross_site("POST", hdr, set())
    assert not origin_guard.is_cross_site("POST", hdr, set(), {HOST})
    assert origin_guard.is_cross_site("POST", {"origin": "https://evil.example", "host": "simposter:8003"}, set(), {HOST})
    assert not origin_guard.is_cross_site("POST", {"origin": "https://" + HOST, "sec-fetch-site": "cross-site"}, set(), {HOST})
    c = _on(public_hosts=[HOST])
    # The proxy rewrote Host to the container name: a change from the public page still goes through.
    r = c.post("/api/auth/sessions/end-others", headers={"Origin": "https://" + HOST, "Host": "simposter:8003"})
    assert r.status_code == 200, r.text
    _reset()


def test_ignored_while_login_is_off():
    c = _on(public_hosts=[HOST], local_bypass=True)
    assert auth.active_public_hosts() == {HOST}
    r = c.post("/api/auth/settings", json={"enabled": False, "username": "pj", "current_password": PW,
                                           "public_hosts": ["other.example.com"]}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    # Kept for next time, but not used without the login (ALLOWED_HOSTS covers that), and
    # it can't be changed while the login is off.
    assert auth.public_hosts() == {HOST}
    assert auth.active_public_hosts() == set()
    assert TestClient(app).get("/api/auth/status", headers={"Host": HOST}).status_code == 403
    _reset()


def test_hand_edited_file_is_rechecked():
    _reset()
    import json
    p = auth._config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"enabled": True, "username": "pj", "public_hosts": [HOST, "*.evil.com", 5, "a/b.com"]}))
    auth._config_cache = None
    assert auth.public_hosts() == {HOST}
    p.write_text(json.dumps({"enabled": True, "username": "pj", "public_hosts": "evil.com"}))
    auth._config_cache = None
    assert auth.public_hosts() == set()
    _reset()


def test_allowed_hosts_still_works():
    os.environ["ALLOWED_HOSTS"] = "simposter.example.org"
    try:
        assert "simposter.example.org" in host_guard.allowed_hosts_from_env()
    finally:
        os.environ.pop("ALLOWED_HOSTS", None)


if __name__ == "__main__":
    _harness.run([test_cleaning, test_saved_and_used_while_login_is_on, test_cross_site_check_accepts_the_public_address,
                  test_ignored_while_login_is_off, test_hand_edited_file_is_rechecked, test_allowed_hosts_still_works])
