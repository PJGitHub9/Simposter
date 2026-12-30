"""The five bugs a stand-in test of security-fixes-test found, plus small fixes:
1. the dev server at 127.0.0.1:5173 can save, and a blocked save says why;
2. cleanup history of 0 or less days can't be saved;
3. a failed Discord test doesn't show the webhook token;
4. Plex and Jellyfin libraries in one group get their own backup folders;
5. an Emby server's status says Emby;
plus unique upload names, one message for a broken Kometa font, and a plain
Plex send error."""
import _harness
from pathlib import Path
from unittest import mock

from backend import database as db

TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-tok"
HOOK = f"https://discord.com/api/webhooks/123456789/{TOKEN}"


def _client():
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


def test_bug1_local_dev_origins_pass_the_guard():
    from backend.middleware.origin_guard import is_cross_site
    for origin in ("http://127.0.0.1:5173", "http://localhost:5173", "http://[::1]:5173"):
        h = {"host": "localhost:8003", "origin": origin, "sec-fetch-site": "cross-site"}
        assert not is_cross_site("POST", h, set()), origin
    # Another site is still blocked, with or without Sec-Fetch-Site.
    assert is_cross_site("POST", {"host": "localhost:8003", "origin": "https://evil.example",
                                  "sec-fetch-site": "cross-site"}, set())
    assert is_cross_site("POST", {"host": "localhost:8003", "origin": "http://127.0.0.1.evil.example:5173",
                                  "sec-fetch-site": "cross-site"}, set())


def test_bug1_blocked_save_names_allowed_origins():
    r = _client().post("/api/ui-settings", json={}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403, r.status_code
    assert "ALLOWED_ORIGINS" in r.json()["detail"], r.text


def test_bug2_history_days_below_one_refused():
    c = _client()
    for days in (0, -5):
        r = c.post("/api/ui-settings", json={"scheduler": {"cleanupHistoryDays": days}})
        assert r.status_code == 400, (days, r.status_code, r.text)
        assert "at least 1 day" in r.json()["detail"]


def test_bug3_failed_discord_test_hides_token():
    import requests
    from backend.api import notifications
    from backend.config import redact_secrets
    err = requests.exceptions.ConnectionError(
        f"HTTPSConnectionPool(host='discord.com', port=443): Max retries exceeded with url: "
        f"/api/webhooks/123456789/{TOKEN} (Caused by NewConnectionError) for {HOOK}")
    with mock.patch.object(notifications.requests, "post", side_effect=err):
        out = notifications.test_discord_webhook(notifications.TestWebhookRequest(webhook_url=HOOK))
    assert out["success"] is False
    assert TOKEN not in out["error"], out
    # The log formatter uses the same redaction.
    assert TOKEN not in redact_secrets(str(err))
    assert TOKEN not in redact_secrets(f"discord://123456789/{TOKEN}")


def _group_settings(jf_name="", jf_type="jellyfin", plex_movies=True):
    s = db.get_ui_settings() or {}
    s["plex"] = {**(s.get("plex") or {}),
                 "libraryMappings": [{"id": "1", "title": "Movies", "displayName": "Movies"}] if plex_movies else []}
    s["mediaServers"] = [{"id": "plex-1", "type": "plex", "url": "http://plex"},
                         {"id": "jf-1", "type": jf_type, "name": jf_name, "url": "http://jf"}]
    members = [{"serverId": "jf-1", "libraryId": "f0e1d2c3b4a5", "libraryName": "Movies"}]
    if plex_movies:
        members.insert(0, {"serverId": "plex-1", "libraryId": "1", "libraryName": "Movies"})
    s["libraryGroups"] = [{"id": "g1", "name": "Movies", "mediaType": "movie", "members": members}]
    db.save_ui_settings(s)


def test_bug4_plex_and_jellyfin_backups_get_own_folders():
    from backend.api import backup
    _group_settings()
    plex_dir = backup._get_backup_dir("1")
    jf_dir = backup._get_backup_dir("f0e1d2c3b4a5")
    assert plex_dir != jf_dir, (plex_dir, jf_dir)
    assert plex_dir.name == "Movies", plex_dir          # Plex keeps its old folder
    assert jf_dir.name == "Movies (Jellyfin)", jf_dir
    # A shared old folder stays with Plex: nothing of Plex's is moved.
    (plex_dir).mkdir(parents=True, exist_ok=True)
    (plex_dir / "A (2001).jpg").write_bytes(b"x")
    assert backup._get_backup_dir("f0e1d2c3b4a5").name == "Movies (Jellyfin)"
    assert (plex_dir / "A (2001).jpg").exists()


def test_bug4_jellyfin_only_install_keeps_its_backups():
    from backend.api import backup
    _group_settings(jf_name="jf-main", plex_movies=False)
    root = backup._get_backup_root()
    old = root / "Movies"
    old.mkdir(parents=True, exist_ok=True)
    (old / "B (2002).jpg").write_bytes(b"y")
    d = backup._get_backup_dir("f0e1d2c3b4a5")
    assert d.name == "Movies (jf-main)", d
    assert (d / "B (2002).jpg").exists() and not old.exists()


def test_bug5_emby_status_says_emby():
    from backend.api import media_server as ms
    _group_settings(jf_type="emby", jf_name="")
    fake = mock.Mock(server_id="jf-1")
    fake.test_connection.return_value = True
    type(fake).__name__ = "JellyfinClient"
    with mock.patch("backend.media_server.get_enabled_clients", return_value=[fake]):
        out = ms.api_media_server_status()
    rows = out if isinstance(out, list) else out.get("servers", out)
    row = rows[0] if isinstance(rows, list) else next(iter(rows.values()))
    assert row["type"] == "emby", out


def test_upload_names_unique_in_one_millisecond():
    import io
    from PIL import Image
    from backend.api import uploads
    buf = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buf, "PNG")
    c = _client()
    with mock.patch.object(uploads.time, "time", return_value=1700000000.0):
        a = c.post("/api/upload/background", files={"file": ("a.png", buf.getvalue(), "image/png")})
        b = c.post("/api/upload/background", files={"file": ("b.png", buf.getvalue(), "image/png")})
    assert a.status_code == 200 and b.status_code == 200, (a.text, b.text)
    assert a.json() != b.json(), (a.json(), b.json())


def test_plex_send_failure_is_a_plain_error():
    src = (Path(__file__).resolve().parents[1] / "backend/api/plexsend.py").read_text()
    i = src.index('logger.error("[PLEX] Upload failed rating_key')
    block = src[i:src.index("\n@router", i)][:1400]
    assert "HTTPException(502" in block and "\n        raise\n" not in block


def test_overlay_only_reasons_do_not_carry_raw_errors():
    src = (Path(__file__).resolve().parents[1] / "backend/overlay_only.py").read_text()
    for bad in ('f"render failed: {e}"', 'f"season list failed: {e}"', '"reason": str(e)'):
        assert bad not in src, bad


if __name__ == "__main__":
    _harness.run([
        test_bug1_local_dev_origins_pass_the_guard,
        test_bug1_blocked_save_names_allowed_origins,
        test_bug2_history_days_below_one_refused,
        test_bug3_failed_discord_test_hides_token,
        test_bug4_plex_and_jellyfin_backups_get_own_folders,
        test_bug4_jellyfin_only_install_keeps_its_backups,
        test_bug5_emby_status_says_emby,
        test_upload_names_unique_in_one_millisecond,
        test_plex_send_failure_is_a_plain_error,
        test_overlay_only_reasons_do_not_carry_raw_errors,
    ])
