"""v2.2.0-beta.10: while the login is on, the Poster API needs its key."""
import os

import _harness
from _harness import db
from fastapi.testclient import TestClient

from backend import auth, poster_api_store as store
from backend.main import app

PW = "correct horse battery"
ORIGIN = {"Origin": "http://testserver"}
ADDRESSES = ("/poster?tmdb_id=603&type=movie", "/api/poster?tmdb_id=603&type=movie", "/api/poster/movie/603")


def _reset():
    for f in auth._settings_dir().glob("auth.*"):
        f.unlink()
    auth._config_cache = None
    for d in (auth._fail_by_ip, auth._locked_until, auth._name_failures, auth._session_memo):
        d.clear()
    os.environ.pop("SIMPOSTER_AUTH", None)


def _poster_api(enabled: bool, key: str = ""):
    db.set_setting("posterApi.enabled", "true" if enabled else "false", "posterApi")
    db.set_setting("posterApi.key", key, "posterApi")
    assert store.get_settings().enabled is enabled and store.get_settings().key == key


def _login_on():
    c = TestClient(app)
    r = c.post("/api/auth/settings", json={"enabled": True, "username": "pj", "new_password": PW})
    assert r.status_code == 200, r.text
    return c


def _refused_for_no_key(r) -> bool:
    return r.status_code == 401 and "needs a key" in r.json().get("detail", "")


def test_open_poster_api_works_without_login():
    _reset()
    _poster_api(True, "")
    stranger = TestClient(app)
    for addr in ADDRESSES:
        r = stranger.get(addr, follow_redirects=False)
        assert not _refused_for_no_key(r) and r.status_code != 401, (addr, r.status_code)
    _poster_api(False)


def test_already_on_then_login_turned_on():
    _reset()
    _poster_api(True, "")
    owner = _login_on()
    stranger = TestClient(app)
    for addr in ADDRESSES:
        r = stranger.get(addr, follow_redirects=False)
        assert _refused_for_no_key(r), (addr, r.status_code, r.text)
    # A logged-in browser gets the same answer: the key is what counts, not the session.
    assert _refused_for_no_key(owner.get(ADDRESSES[0], follow_redirects=False))
    # Settings say so.
    st = owner.get("/api/poster-api/status").json()
    assert st["login_requires_key"] is True and st["key_set"] is False
    assert owner.get("/api/auth/settings").json()["poster_api_open"] is True
    # With a key: the wrong one or none is refused, the right one gets through the key check.
    _poster_api(True, "s3cret-key-value")
    assert stranger.get(ADDRESSES[0], follow_redirects=False).status_code == 401
    assert stranger.get(ADDRESSES[0] + "&key=wrong", follow_redirects=False).status_code == 401
    r = stranger.get(ADDRESSES[0] + "&key=s3cret-key-value", follow_redirects=False)
    assert r.status_code != 401, r.text
    assert owner.get("/api/auth/settings").json()["poster_api_open"] is False
    _poster_api(False)
    _reset()


def test_turned_on_while_login_is_on():
    _reset()
    _poster_api(False)
    owner = _login_on()
    stranger = TestClient(app)
    # Off: not found, as before.
    assert stranger.get(ADDRESSES[0], follow_redirects=False).status_code == 404
    # Turned on later through the Poster API page with no key: still refused.
    body = store.get_settings().model_dump()
    body.update({"enabled": True, "key": ""})
    r = owner.put("/api/poster-api/settings", json=body, headers=ORIGIN)
    assert r.status_code == 200, r.text
    for addr in ADDRESSES:
        assert _refused_for_no_key(stranger.get(addr, follow_redirects=False)), addr
    _poster_api(False)
    _reset()


def test_login_off_again_reopens():
    _reset()
    _poster_api(True, "")
    owner = _login_on()
    assert _refused_for_no_key(TestClient(app).get(ADDRESSES[0], follow_redirects=False))
    r = owner.post("/api/auth/settings", json={"enabled": False, "username": "pj", "current_password": PW},
                   headers=ORIGIN)
    assert r.status_code == 200, r.text
    assert not _refused_for_no_key(TestClient(app).get(ADDRESSES[0], follow_redirects=False))
    # SIMPOSTER_AUTH=off counts as the login being off.
    _reset()
    _login_on()
    os.environ["SIMPOSTER_AUTH"] = "off"
    try:
        assert not _refused_for_no_key(TestClient(app).get(ADDRESSES[0], follow_redirects=False))
    finally:
        os.environ.pop("SIMPOSTER_AUTH", None)
    _poster_api(False)
    _reset()


if __name__ == "__main__":
    _harness.run([test_open_poster_api_works_without_login, test_already_on_then_login_turned_on,
                  test_turned_on_while_login_is_on, test_login_off_again_reopens])
