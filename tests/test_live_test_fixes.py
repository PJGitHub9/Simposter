"""Fixes from the live test on real servers: a poster one server refused is not
reported as sent, schedules follow the Timezone setting (and cron weekdays
count from Sunday), MediUX switched off says so, Check now says when a check
is already running, cleanup keeps live collections' cached posters, and the
small items (Discord error, backup counts, unknown library folder, doubled
year, one name for the MediUX overlay preset)."""
import _harness
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from backend import database as db

ROOT = Path(__file__).resolve().parents[1]


def _set(**kw):
    s = db.get_ui_settings() or {}
    s.update(kw)
    db.save_ui_settings(s)


# --- 1: a refused poster is named, not counted as sent ------------------------

def test_tv_and_movie_editors_name_the_server_that_refused():
    tv = (ROOT / "frontend/src/components/editor/TvShowEditorPane.vue").read_text(encoding="utf-8")
    assert "Not sent everywhere" in tv
    assert "if (r.ok && !r.refused.length) succeeded.push(r.title)" in tv
    movie = (ROOT / "frontend/src/components/editor/EditorPane.vue").read_text(encoding="utf-8")
    assert "Not sent to ${refused}" in movie
    assert "`Sent to ${okCount}/${targets.length} server(s)`)" not in movie.split("const doSend = async")[1][:1500]


def test_unexpected_error_gives_a_sentence_not_internal_server_error():
    from fastapi.testclient import TestClient
    from backend.main import app

    def boom():
        raise RuntimeError("token=abc123 exploded")
    app.add_api_route("/api/_test_boom", boom, methods=["GET"])
    app.router.routes.insert(0, app.router.routes.pop())  # ahead of the page's catch-all
    try:
        r = TestClient(app, raise_server_exceptions=False).get("/api/_test_boom")
    finally:
        app.router.routes = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/api/_test_boom"]
    assert r.status_code == 500
    assert "Something went wrong" in r.json()["detail"], r.text


# --- 3: schedules ---------------------------------------------------------------

def _next(trigger, start):
    return trigger.get_next_fire_time(None, start)


def test_cron_uses_the_timezone_setting():
    from backend import scheduler
    _set(timezone="Europe/Paris")
    t = scheduler._build_cron_trigger("15 4 * * 2")
    assert str(t.timezone) == "Europe/Paris", t.timezone
    nxt = _next(t, datetime(2026, 12, 16, tzinfo=ZoneInfo("UTC")))
    assert (nxt.strftime("%A"), nxt.hour, nxt.minute) == ("Tuesday", 4, 15), nxt
    assert nxt.utcoffset().total_seconds() == 3600


def test_utc_setting_keeps_the_container_zone():
    import tzlocal
    from backend import scheduler
    _set(timezone="UTC")
    assert str(scheduler.schedule_timezone()) == str(tzlocal.get_localzone())
    _set(timezone="Not/AZone")
    assert str(scheduler.schedule_timezone()) == str(tzlocal.get_localzone())


def test_cron_weekdays_count_from_sunday():
    from backend import scheduler
    _set(timezone="Europe/Paris")
    start = datetime(2026, 12, 16, tzinfo=ZoneInfo("UTC"))  # a Wednesday
    assert _next(scheduler._build_cron_trigger("0 3 * * 0"), start).strftime("%A") == "Sunday"
    assert _next(scheduler._build_cron_trigger("0 3 * * 6"), start).strftime("%A") == "Saturday"
    assert scheduler._cron_weekdays("1-5") == "mon,tue,wed,thu,fri"
    assert scheduler._cron_weekdays("0-6") == "*"
    assert scheduler._cron_weekdays("*/2") == "tue,thu,sat,sun"
    assert scheduler._cron_weekdays("0,3") == "wed,sun"


def test_mediux_check_follows_the_timezone():
    from backend import scheduler
    from apscheduler.schedulers.background import BackgroundScheduler
    _set(timezone="Europe/Paris")
    sch = BackgroundScheduler()
    sch.start(paused=True)
    try:
        with mock.patch.object(scheduler, "_scheduler", sch), \
             mock.patch("backend.mediux_follow.any_following", return_value=True):
            assert scheduler.schedule_mediux_follow()
            assert str(sch.get_job(scheduler.MEDIUX_FOLLOW_DAILY_JOB).trigger.timezone) == "Europe/Paris"
    finally:
        sch.shutdown(wait=False)


def test_saving_a_new_timezone_moves_scheduled_jobs():
    from backend import scheduler
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    _set(timezone="UTC")
    sch = BackgroundScheduler()
    sch.start(paused=True)
    try:
        sch.add_job(print, trigger=CronTrigger(hour=4, minute=15, day_of_week="tue", timezone=ZoneInfo("UTC")), id="j")
        with mock.patch.object(scheduler, "_scheduler", sch):
            _set(timezone="Europe/Paris")
            assert scheduler.apply_schedule_timezone() == 1
        trig = sch.get_job("j").trigger
        assert str(trig.timezone) == "Europe/Paris"
        assert {f.name: str(f) for f in trig.fields if not f.is_default} == {"day_of_week": "tue", "hour": "4", "minute": "15"}
    finally:
        sch.shutdown(wait=False)
    src = (ROOT / "backend/api/ui_settings.py").read_text(encoding="utf-8")
    assert "apply_schedule_timezone()" in src


# --- 4: MediUX off ------------------------------------------------------------------

def test_mediux_off_is_said_not_unreachable():
    from backend import mediux_first, mediux_client
    with mock.patch.object(mediux_client, "is_enabled", return_value=False), \
         mock.patch.object(mediux_first, "_sets") as sets:
        assert mediux_first.best_poster("movie", 603, -1) == {"status": "off"}
        out = {"sent": [], "template": [], "errors": [], "skipped": ""}
        with mock.patch.object(mediux_first, "mode_of", return_value=next(iter(mediux_first.MODES))), \
             mock.patch.object(mediux_first, "is_pending", return_value=False), \
             mock.patch("backend.mediux_follow._member_for_group", return_value=("plex-1", "1")), \
             mock.patch("backend.mediux_follow._copies", return_value=("g", [{"title": "The Matrix"}])):
            mediux_first._refresh("g", "movie", 603, None, True, out)
        assert out["skipped"] == mediux_first.MEDIUX_OFF
        assert not sets.called
    banner = (ROOT / "frontend/src/components/editor/MediuxFirstBanner.vue").read_text(encoding="utf-8")
    assert "MediUX is off in Settings → Artwork sources" in banner


# --- 5: Check now -------------------------------------------------------------------

def test_check_now_says_off_or_already_running():
    from backend.api import mediux_follow as api
    with mock.patch.object(api.mediux_client, "is_enabled", return_value=False):
        assert api.api_check() == {"started": False, "reason": "off"}
    with mock.patch.object(api.mediux_client, "is_enabled", return_value=True), api.mf._run_lock:
        assert api.api_check() == {"started": False, "reason": "running"}
    tab = (ROOT / "frontend/src/views/settings/GeneralTab.vue").read_text(encoding="utf-8")
    assert "/api/mediux-follow/check" in tab and "already running" in tab


# --- 6: cleanup keeps collections ------------------------------------------------

def test_cleanup_keeps_cached_posters_of_live_collections():
    from backend.api import cleanup
    from backend.config import POSTER_CACHE_DIR
    with db.get_db() as conn:
        conn.execute("INSERT INTO collection_cache (rating_key, title, library_id) VALUES ('77001', 'The Lord of the Rings Collection', '1')")
        conn.commit()
    d = Path(POSTER_CACHE_DIR)
    d.mkdir(parents=True, exist_ok=True)
    live, gone = d / "77001.jpg", d / "99999.jpg"
    live.write_bytes(b"x")
    gone.write_bytes(b"x")
    try:
        cleanup.api_cleanup_scan(history_days=180)
        found = set(cleanup._last_scan["poster_cache"])
        assert str(live) not in found, found
        assert str(gone) in found
    finally:
        live.unlink()
        gone.unlink()


# --- 7: small items ---------------------------------------------------------------

def test_discord_test_gives_a_plain_message():
    import requests
    from backend.api import notifications
    hook = "https://discord.com/api/webhooks/123456789/SECRETtoken"
    err = requests.exceptions.ConnectionError(f"HTTPSConnectionPool(host='discord.com'): Max retries exceeded ({hook})")
    with mock.patch.object(notifications.requests, "post", side_effect=err):
        out = notifications.test_discord_webhook(notifications.TestWebhookRequest(webhook_url=hook))
    assert out["error"].startswith("Couldn't reach Discord"), out
    assert "HTTPSConnectionPool" not in out["error"] and "SECRETtoken" not in out["error"]


def test_backup_skips_art_the_server_lacks_and_gets_its_season_posters():
    from backend.api import backup
    items = [{"rating_key": "jf-show", "title": "Severance", "year": 2022}]
    with mock.patch.object(backup.db, "get_server_id_for_rating_key", return_value="jf-1"), \
         mock.patch("backend.mediux_follow._server_type", return_value="jellyfin"), \
         mock.patch.object(backup, "_FETCH_AND_CACHE", {"square_art": mock.Mock(return_value=None)}), \
         mock.patch.object(backup, "resolve_library_label", return_value="Shows"):
        ok, failed, skipped = backup._backup_art_library("lib", items, "square_art")
    assert (ok, failed, skipped) == (0, 0, 1)

    calls = []

    def fake_download(key, path, server_id=None):
        calls.append((key, server_id))
        path.write_bytes(b"x")
        return True
    with mock.patch.object(backup.db, "get_server_id_for_rating_key", return_value="jf-1"), \
         mock.patch.object(backup, "_get_show_seasons", return_value=[{"key": "jf-s1", "title": "Season 1", "index": 1}]), \
         mock.patch.object(backup, "_download_poster", side_effect=fake_download), \
         mock.patch.object(backup, "resolve_library_label", return_value="Shows"):
        ok, failed = backup._backup_library("lib2", items, True, True)
    assert (ok, failed) == (2, 0)
    assert ("jf-s1", "jf-1") in calls, calls


def test_unknown_library_is_not_a_bare_id_folder():
    from backend import save_paths
    with mock.patch.object(save_paths, "_server_library_name", return_value=None):
        assert save_paths.resolve_library_label("1") == "Unknown library"
        assert save_paths.resolve_library_label("1", keep_raw_id=True) == "1"
    with mock.patch.object(save_paths, "_server_library_name", return_value="4K Movies"):
        assert save_paths.resolve_library_label("1") == "4K Movies"


def test_year_already_in_the_title_is_not_doubled():
    from backend.save_paths import apply_save_location_variables, SaveContext
    out = apply_save_location_variables("/o/{library}/{title} ({year}).jpg",
                                        SaveContext(media_type="movie", title="Dig (2026)", year=2026, library_label="Movies"))
    assert out == "/o/Movies/Dig (2026).jpg", out


def test_one_name_for_the_mediux_overlay_preset():
    modes = (ROOT / "frontend/src/services/posterModes.ts").read_text(encoding="utf-8")
    assert "library's overlay design" not in modes
    assert "library: \"this library's MediUX overlay design\"" in modes
    assert "else its design" in modes


if __name__ == "__main__":
    _harness.run([
        test_tv_and_movie_editors_name_the_server_that_refused,
        test_unexpected_error_gives_a_sentence_not_internal_server_error,
        test_cron_uses_the_timezone_setting,
        test_utc_setting_keeps_the_container_zone,
        test_cron_weekdays_count_from_sunday,
        test_mediux_check_follows_the_timezone,
        test_saving_a_new_timezone_moves_scheduled_jobs,
        test_mediux_off_is_said_not_unreachable,
        test_check_now_says_off_or_already_running,
        test_cleanup_keeps_cached_posters_of_live_collections,
        test_discord_test_gives_a_plain_message,
        test_backup_skips_art_the_server_lacks_and_gets_its_season_posters,
        test_unknown_library_is_not_a_bare_id_folder,
        test_year_already_in_the_title_is_not_doubled,
        test_one_name_for_the_mediux_overlay_preset,
    ])
