"""Review group "cleanup": M7 one MediUX follow check at a time, M8 retry rows at
the cap are removed, M9 overlay-only batch items stop, M11 a re-run backup keeps
the manifest, M13 notification URLs are masked, M14 the SSRF check sees IPv6 and
unresolved hosts, M16 a slash in a title stays in the file name, and Low items:
bad colours, upload types, history_days=0, one clean at a time, rate-limit memory."""
import _harness
import json
import socket
import tempfile
import threading
from pathlib import Path
from unittest import mock

from backend import database as db


def test_m7_follow_check_runs_once_at_a_time():
    from backend import mediux_follow as mf
    started, release = threading.Event(), threading.Event()
    calls = []

    def slow(full):
        calls.append(full)
        started.set()
        release.wait(5)
        return {"skipped_outage": True}

    with mock.patch.object(mf, "_run_follow_check", side_effect=slow):
        t = threading.Thread(target=mf.run_check, kwargs={"full": False})
        t.start()
        assert started.wait(5)
        second = mf.run_check(full=True)
        release.set()
        t.join(5)
    assert second == {"skipped_running": True}, second
    assert calls == [False], calls


def test_m8_rows_at_the_cap_are_returned_for_removal():
    key = "m8-capped-1"
    with db.get_db() as conn:
        conn.execute("DELETE FROM poster_retry_queue WHERE rating_key = ?", (key,))
    db.add_to_retry_queue(key, "movie", "lib", "tpl", "pre", "Capped", reason="missing")
    for _ in range(3):
        db.update_retry_attempt(key)
    rows = [r for r in db.get_pending_retry_items(max_attempts=3) if r["rating_key"] == key]
    assert rows and rows[0]["retry_count"] >= 3, rows
    db.remove_from_retry_queue(key)


def test_m9_overlay_only_item_stops():
    from backend.api import batch
    req = mock.MagicMock(send_to_plex=True, targets=[], save_locally=False)
    with batch.batch_status_lock:
        batch.batch_status["cancel_requested"] = True
    try:
        with mock.patch("backend.poster_mode.gate", return_value="overlay_only"), \
             mock.patch("backend.overlay_only.apply_for_title") as apply:
            r = batch._batch_poster_mode_item_poster(0, "1", req, False, lambda: None)
        assert r["status"] == "cancelled", r
        apply.assert_not_called()
    finally:
        with batch.batch_status_lock:
            batch.batch_status["cancel_requested"] = False


def test_m11_rerun_keeps_manifest_entries():
    from backend.api import backup
    d = Path(tempfile.mkdtemp())
    backup._save_manifest(d, {"Old (2001).jpg": {"rating_key": "1", "title": "Old", "year": 2001, "type": "movie"}})
    (d / "Old (2001).jpg").write_bytes(b"x")
    with mock.patch.object(backup, "_get_backup_dir", return_value=d), \
         mock.patch.object(backup, "resolve_library_label", return_value="Movies"), \
         mock.patch.object(backup, "_download_poster", side_effect=lambda k, p: k == "2" and (p.write_bytes(b"y") or True)):
        ok, failed = backup._backup_library("lib", [
            {"rating_key": "1", "title": "Old", "year": 2001},
            {"rating_key": "2", "title": "New", "year": 2002},
        ], False, False)
    m = backup._load_manifest(d)
    assert (ok, failed) == (1, 1)
    assert set(m) == {"Old (2001).jpg", "New (2002).jpg"}, m


def test_m11_renamed_title_replaces_its_old_entry():
    from backend.api import backup
    m = {"Old.jpg": {"rating_key": "1", "type": "movie"}, "Other.jpg": {"rating_key": "2", "type": "movie"}}
    backup._manifest_put(m, "Renamed.jpg", {"rating_key": "1", "type": "movie"})
    assert set(m) == {"Renamed.jpg", "Other.jpg"}, m


def test_m13_notification_urls_masked_and_restored():
    from backend.api.ui_settings import _mask_secrets, _restore_unchanged_secrets
    from backend.config import SECRET_MASK
    stored = {"notifications": {"discordWebhookUrl": "https://discord.com/api/webhooks/1/abc",
                                "appriseUrls": ["ntfy://secret@host/a", "tgram://tok/123"]}}
    masked = _mask_secrets(json.loads(json.dumps(stored)))
    n = masked["notifications"]
    assert n["discordWebhookUrl"] == SECRET_MASK
    assert all(u.startswith(SECRET_MASK) for u in n["appriseUrls"]) and "secret" not in json.dumps(n)
    # The page drops the first Apprise URL, keeps the second masked, and adds one.
    incoming = {"notifications": {"discordWebhookUrl": SECRET_MASK,
                                  "appriseUrls": [n["appriseUrls"][1], "mailto://new"]}}
    out = _restore_unchanged_secrets(incoming, stored)["notifications"]
    assert out["discordWebhookUrl"] == "https://discord.com/api/webhooks/1/abc"
    assert out["appriseUrls"] == ["tgram://tok/123", "mailto://new"], out


def test_m13_export_without_secrets_leaves_out_notification_urls():
    from backend.api import database as dbapi
    assert "notifications.discordWebhookUrl" in dbapi._SECRET_DB_KEYS
    assert "notifications.appriseUrls" in dbapi._SECRET_DB_KEYS


def test_m14_ipv6_and_unresolved_hosts():
    from backend.middleware import validation as v
    fake = [(socket.AF_INET, 0, 0, "", ("93.184.216.34", 0)), (socket.AF_INET6, 0, 0, "", ("fd00::5", 0, 0, 0))]
    with mock.patch.object(v.socket, "getaddrinfo", return_value=fake):
        assert v.check_ssrf_safe("http://dual.example/x.jpg", strict=True)
    with mock.patch.object(v.socket, "getaddrinfo", side_effect=socket.gaierror("nope")):
        assert v.check_ssrf_safe("http://nowhere.invalid/x.jpg", strict=True)
    meta = [(socket.AF_INET, 0, 0, "", ("169.254.169.254", 0))]
    with mock.patch.object(v.socket, "getaddrinfo", return_value=meta):
        assert v.check_ssrf_safe("http://own.host/api/movie/1/poster", strict=False)


def test_m16_slash_in_title_stays_in_the_file_name():
    from backend.save_paths import apply_save_location_variables, SaveContext
    out = apply_save_location_variables("/config/output/{library}/{title} ({year}).jpg",
                                        SaveContext("movie", "Face/Off", 1997, library_label="Movies"))
    assert out == "/config/output/Movies/Face-Off (1997).jpg", out
    out = apply_save_location_variables("/config/output/{library}/{title}.jpg",
                                        SaveContext("movie", "..", None, library_label="Movies"))
    assert "/../" not in out and not out.endswith("/...jpg"), out


def test_m16_default_movie_path_has_year():
    from backend.save_paths import DEFAULT_MOVIE_SAVE_LOCATION
    from backend.schemas import UISettings
    assert "{year}" in DEFAULT_MOVIE_SAVE_LOCATION and "{year}" in UISettings().movieSaveLocation


def test_low_bad_hex_colour_does_not_raise():
    from backend.templates.universal import _hex_to_rgb
    assert _hex_to_rgb("#zzzzzz") == (255, 255, 255)
    assert _hex_to_rgb("#abc") == (0xaa, 0xbb, 0xcc)
    assert _hex_to_rgb("#11223344") == (0x11, 0x22, 0x33)


def test_low_upload_takes_images_only():
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    r = c.post("/api/upload/background", files={"file": ("x.html", b"<script>alert(1)</script>", "text/html")})
    assert r.status_code == 400, r.text
    r = c.post("/api/upload/background", files={"file": ("x.png", b"not an image", "image/png")})
    assert r.status_code == 400, r.text
    from fastapi import HTTPException
    from backend.api.uploads import api_uploaded
    for bad in ("..", "../app.db", ""):
        try:
            api_uploaded(bad)
            raise AssertionError(bad)
        except HTTPException as e:
            assert e.status_code == 404


def test_low_history_days_zero_refused():
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.api.cleanup import CleanRequest
    assert TestClient(app).get("/api/cleanup/scan?history_days=0").status_code == 422
    try:
        CleanRequest(categories=[], history_days=0)
        raise AssertionError("history_days=0 accepted")
    except ValueError:
        pass


def test_low_one_clean_at_a_time():
    from fastapi import HTTPException
    from backend.api import cleanup
    with cleanup._clean_lock:
        try:
            cleanup.api_cleanup_clean(cleanup.CleanRequest(categories=[]))
            raise AssertionError("second clean started")
        except HTTPException as e:
            assert e.status_code == 409


def test_low_rate_limit_forgets_idle_clients():
    from backend.middleware.rate_limit import RateLimitMiddleware
    rl = RateLimitMiddleware(app=None, window_seconds=60)
    rl.request_history[("1.2.3.4", "/api/x")].append(0.0)
    rl.request_history[("5.6.7.8", "/api/x")].append(1000.0)
    rl._last_prune = 0
    rl._prune_idle(1000.0)
    assert list(rl.request_history) == [("5.6.7.8", "/api/x")]


if __name__ == "__main__":
    _harness.run([
        test_m7_follow_check_runs_once_at_a_time,
        test_m8_rows_at_the_cap_are_returned_for_removal,
        test_m9_overlay_only_item_stops,
        test_m11_rerun_keeps_manifest_entries,
        test_m11_renamed_title_replaces_its_old_entry,
        test_m13_notification_urls_masked_and_restored,
        test_m13_export_without_secrets_leaves_out_notification_urls,
        test_m14_ipv6_and_unresolved_hosts,
        test_m16_slash_in_title_stays_in_the_file_name,
        test_m16_default_movie_path_has_year,
        test_low_bad_hex_colour_does_not_raise,
        test_low_upload_takes_images_only,
        test_low_history_days_zero_refused,
        test_low_one_clean_at_a_time,
        test_low_rate_limit_forgets_idle_clients,
    ])
