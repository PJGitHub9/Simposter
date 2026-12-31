"""v2.2.0-beta.17: Download logs button. The day being viewed as a .log, every
kept day as a .zip, secrets hidden, behind the login, only Simposter's own files."""
import io
import os
import zipfile
from pathlib import Path

import _harness
from _harness import db
from fastapi.testclient import TestClient

from backend import auth
from backend.config import settings
from backend.main import app

PW = "correct horse battery"

SECRET_LINES = [
    "GET http://plex:32400/library?X-Plex-Token=plexTOKEN12345 200\n",
    "TMDb params={'api_key': 'tmdbKEY987654', 'page': 1}\n",
    'payload {"password": "hunter2hunter2", "user": "pj"}\n',
    "headers X-Plex-Token: hdrTOKEN55555\n",
    "Authorization: Basic dXNlcjpwYXNzd29yZA==\n",
    "url http://plex:32400/x%3FX-Plex-Token%3DencTOKEN7777 done\n",
    "cookie simposter_session=sessVALUE424242; path=/\n",
    "sonarr http://sonarr:8989/api/v3?apikey=sonarrKEY1111\n",
    "webhook secret=whSECRET2222 ok\n",
    "jellyfin MediaBrowser Token=\"jfTOKEN3333\"\n",
]
SECRETS = ["plexTOKEN12345", "tmdbKEY987654", "hunter2hunter2", "hdrTOKEN55555", "dXNlcjpwYXNzd29yZA==",
           "encTOKEN7777", "sessVALUE424242", "sonarrKEY1111", "whSECRET2222", "jfTOKEN3333"]


def _setup_logs():
    log_dir = Path(_harness.TMP) / "logs"
    log_dir.mkdir(exist_ok=True)
    for f in log_dir.iterdir():
        f.unlink()
    settings.LOG_DIR = str(log_dir)
    settings.LOG_FILE = str(log_dir / "simposter.log")
    (log_dir / "simposter.log").write_text("today line\n" + "".join(SECRET_LINES), encoding="utf-8")
    (log_dir / "simposter-20261227.log").write_text("yesterday line\n", encoding="utf-8")
    (log_dir / "other.log").write_text("not ours\n", encoding="utf-8")
    (Path(_harness.TMP) / "outside.log").write_text("outside the folder\n", encoding="utf-8")
    return log_dir


def _reset_auth():
    for f in auth._settings_dir().glob("auth.*"):
        f.unlink()
    auth._config_cache = None
    for d in (auth._fail_by_ip, auth._locked_until, auth._name_failures, auth._session_memo):
        d.clear()
    os.environ.pop("SIMPOSTER_AUTH", None)


def test_download_today_hides_secrets():
    _reset_auth()
    _setup_logs()
    r = TestClient(app).get("/api/logs/download")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/plain")
    cd = r.headers["content-disposition"]
    assert cd.startswith("attachment;") and 'filename="simposter-' in cd and cd.endswith('.log"'), cd
    assert "today line" in r.text
    for s in SECRETS:
        assert s not in r.text, (s, r.text)
    assert "user\": \"pj\"" in r.text  # ordinary text stays


def test_download_one_day():
    _reset_auth()
    _setup_logs()
    c = TestClient(app)
    r = c.get("/api/logs/download?date=20261227")
    assert r.status_code == 200 and r.text == "yesterday line\n"
    assert 'filename="simposter-2026-12-27.log"' in r.headers["content-disposition"]
    assert c.get("/api/logs/download?date=20200101").status_code == 404


def test_no_path_traversal():
    _reset_auth()
    _setup_logs()
    c = TestClient(app)
    for bad in ("../outside", "..%2Foutside", "..\\outside", "other", "/etc/passwd", "2026122", "202612270"):
        r = c.get("/api/logs/download", params={"date": bad})
        assert r.status_code == 404, (bad, r.status_code)
        assert "outside the folder" not in r.text and "not ours" not in r.text


def test_download_all_as_zip():
    _reset_auth()
    _setup_logs()
    r = TestClient(app).get("/api/logs/download?all=true")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert 'filename="simposter-logs-' in r.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "simposter-2026-12-27.log" in names and len(names) == 2, names
    body = "".join(zf.read(n).decode() for n in names)
    assert "today line" in body and "yesterday line" in body
    assert "not ours" not in body and "outside the folder" not in body
    for s in SECRETS:
        assert s not in body, s


def test_login_required_when_on():
    _reset_auth()
    _setup_logs()
    owner = TestClient(app)
    r = owner.post("/api/auth/settings", json={"enabled": True, "username": "pj", "new_password": PW})
    assert r.status_code == 200, r.text
    stranger = TestClient(app)
    for addr in ("/api/logs/download", "/api/logs/download?all=true", "/api/logs/download?date=20261227"):
        r = stranger.get(addr, follow_redirects=False)
        assert r.status_code == 401, (addr, r.status_code)
    assert owner.get("/api/logs/download").status_code == 200
    _reset_auth()


def test_key_saved_later_is_hidden():
    """A key saved after the line was written is hidden at download time."""
    _reset_auth()
    log_dir = _setup_logs()
    (log_dir / "simposter.log").write_text("fanart said no for key LATEkey556677\n", encoding="utf-8")
    from backend import config
    old = settings.FANART_API_KEY
    settings.FANART_API_KEY = "LATEkey556677"
    config._known_secrets_cache.update(at=0.0, values=())
    try:
        r = TestClient(app).get("/api/logs/download")
        assert "LATEkey556677" not in r.text, r.text
    finally:
        settings.FANART_API_KEY = old
        config._known_secrets_cache.update(at=0.0, values=())


if __name__ == "__main__":
    _harness.run([test_download_today_hides_secrets, test_download_one_day, test_no_path_traversal,
                  test_download_all_as_zip, test_login_required_when_on, test_key_saved_later_is_hidden])
