"""Review group "wrong results": H5 scheduler keeps cleanup settings, H6 TV posters
not flagged as orphans, H7 logo-only syncs record no poster History, H9 a batch
stop doesn't cancel webhook items, M5 log settings survive a Settings save,
M6 config.py imports sqlite3, M1 MediUX-first passes its chosen preset on."""
import _harness
import inspect
import tempfile
from pathlib import Path
from unittest import mock

from backend import database as db
from backend.api.ui_settings import _read_settings


def _save_cleanup_settings():
    data = _read_settings(include_env=False).model_dump(exclude_none=False)
    sch = data.get("scheduler") or {}
    sch.update(cleanupEnabled=True, cleanupCronExpression="0 4 * * 1", cleanupHistoryDays=42)
    data["scheduler"] = sch
    db.save_ui_settings(data)


def test_h5_schedule_and_cancel_keep_cleanup_settings():
    from backend.api import scheduler as sched_api
    _save_cleanup_settings()
    with mock.patch.object(sched_api, "schedule_library_scan", return_value=True), \
         mock.patch.object(sched_api, "get_scan_schedule", return_value=None):
        sched_api.api_schedule_library_scan(sched_api.ScheduleRequest(cron_expression="0 2 * * *"))
    s = _read_settings(include_env=False).scheduler
    assert s.enabled is True and s.cronExpression == "0 2 * * *"
    assert s.cleanupEnabled is True and s.cleanupCronExpression == "0 4 * * 1" and s.cleanupHistoryDays == 42
    with mock.patch.object(sched_api, "cancel_library_scan", return_value=True):
        sched_api.api_cancel_library_scan()
    s = _read_settings(include_env=False).scheduler
    assert s.enabled is False and s.cronExpression == "0 2 * * *"
    assert s.cleanupEnabled is True and s.cleanupHistoryDays == 42


def test_h6_tv_poster_cache_not_orphaned():
    from backend.api.cleanup import _scan_dir_orphans
    d = Path(tempfile.mkdtemp())
    for name in ("123.jpg", "tv_456.jpg", "tv_999.jpg", "777.jpg"):
        (d / name).write_bytes(b"x")
    orphans = sorted(p.name for p in _scan_dir_orphans(d, {"123", "456"}))
    assert orphans == ["777.jpg", "tv_999.jpg"], orphans


def _batch_source() -> str:
    """batch.py was split into batch_shared/render/tv/movie; read all of them."""
    import importlib
    return "".join(inspect.getsource(importlib.import_module(f"backend.api.{m}"))
                   for m in ("batch", "batch_shared", "batch_render", "batch_tv", "batch_movie"))


def test_h7_logo_only_sync_records_no_poster_history():
    src = _batch_source()
    assert src.count('if not _s.get("poster_bytes"):') == 2
    assert '_s.get("poster_bytes") or payload' not in src


def test_h9_batch_stop_only_cancels_batch_items():
    from backend.api import batch
    src = _batch_source()
    plain = [l.strip() for l in src.splitlines() if l.strip() == "if _is_batch_cancel_requested():"]
    assert plain == [], plain
    with batch.batch_status_lock:
        batch.batch_status["cancel_requested"] = True
    try:
        # A webhook item gets past the cancel check (and then fails on the fake request).
        req = mock.MagicMock()
        try:
            r = batch._process_single_movie(0, "1", req, {}, "any", "white", "stock", "none", "en", {}, source="webhook")
        except Exception:
            r = None
        assert not (isinstance(r, dict) and r.get("status") == "cancelled"), r
        r = batch._process_single_movie(0, "1", req, {}, "any", "white", "stock", "none", "en", {}, source="batch")
        assert r.get("status") == "cancelled", r
    finally:
        with batch.batch_status_lock:
            batch.batch_status["cancel_requested"] = False


def test_m5_settings_save_keeps_log_settings():
    db.save_log_config({"level": "DEBUG", "maxSize": 55, "maxBackups": 3})
    data = _read_settings(include_env=False).model_dump(exclude_none=False)
    db.save_ui_settings(data)
    cfg = db.get_log_config()
    assert cfg and str(cfg.get("level")) == "DEBUG" and int(cfg.get("maxSize")) == 55, cfg


def test_m6_config_imports_sqlite3():
    from backend import config
    assert getattr(config, "sqlite3", None) is not None


def test_m1_mediux_first_passes_preset_resolved():
    from backend import mediux_first
    calls = []
    with mock.patch("backend.api.webhooks.process_webhook_poster_generation",
                    side_effect=lambda **kw: calls.append(kw)):
        mediux_first._render_template({"rating_key": "5", "server_id": "plex-1", "library_id": "1"}, "movie",
                                      {"template_id": "t", "preset_id": "p"}, [-1])
    assert calls and calls[0].get("preset_resolved") is True and calls[0]["preset_id"] == "p", calls


if __name__ == "__main__":
    _harness.run([
        test_h5_schedule_and_cancel_keep_cleanup_settings,
        test_h6_tv_poster_cache_not_orphaned,
        test_h7_logo_only_sync_records_no_poster_history,
        test_h9_batch_stop_only_cancels_batch_items,
        test_m5_settings_save_keeps_log_settings,
        test_m6_config_imports_sqlite3,
        test_m1_mediux_first_passes_preset_resolved,
    ])
