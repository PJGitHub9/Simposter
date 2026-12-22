"""Regression tests for the six security fixes on security-fixes-test.

Plain script, same style as the ai_repo v2-tests (no pytest or httpx needed):
    python tests/test_security_fixes.py
Runs against a throwaway CONFIG_DIR, so it never touches a real install.
"""
import logging
import os
import sys
import tempfile
import traceback
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="simposter-sec-test-")
os.environ["CONFIG_DIR"] = TMP
os.environ["DISABLE_UPDATE_CHECK"] = "1"
os.environ.pop("ALLOWED_ORIGINS", None)
for _k in ("PLEX_URL", "PLEX_TOKEN", "JELLYFIN_URL", "JELLYFIN_API_KEY"):
    os.environ.pop(_k, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException  # noqa: E402

from backend import database as db  # noqa: E402
from backend.config import settings  # noqa: E402

for _lg in [logging.getLogger()] + [logging.getLogger(n) for n in logging.root.manager.loggerDict]:
    for _h in list(getattr(_lg, "handlers", [])):
        if isinstance(_h, logging.FileHandler):
            _lg.removeHandler(_h)


def _raises_400(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except HTTPException as e:
        assert e.status_code == 400, e.status_code
        return
    raise AssertionError("expected HTTP 400")


# S1: backup library_id path traversal --------------------------------------

def test_backup_rejects_traversal_ids():
    from backend.api import backup
    root = Path(settings.CONFIG_DIR) / "backups"
    root.mkdir(parents=True, exist_ok=True)
    for bad in ("..", ".", "../settings", "a/b", "a\\b", "/tmp", ""):
        _raises_400(backup._get_backup_dir, bad, "poster")


def test_backup_delete_dotdot_keeps_config():
    from backend.api import backup
    root = Path(settings.CONFIG_DIR) / "backups"
    root.mkdir(parents=True, exist_ok=True)
    marker = Path(settings.CONFIG_DIR) / "keep-me.txt"
    marker.write_text("x")
    _raises_400(backup.api_backup_delete, "..")
    assert marker.exists(), "config folder was touched"


def test_backup_normal_ids_still_work():
    from backend.api import backup
    root = Path(settings.CONFIG_DIR) / "backups"
    for good in ("1", "12", "a1b2c3d4e5f60718293a4b5c6d7e8f90", "Movies 4K"):
        d = backup._get_backup_dir(good, "poster")
        assert d.resolve().is_relative_to(root.resolve()), d


def test_backup_restore_rename_cannot_move_outside():
    from backend.api import backup
    victim = Path(TMP).parent / (Path(TMP).name + "-victim")
    victim.mkdir(exist_ok=True)
    _raises_400(backup._get_backup_dir, str(victim), "poster")
    assert victim.exists(), "folder outside backups was moved"


# S2: trash batch_id path traversal -------------------------------------------

def test_trash_rejects_traversal_ids():
    from backend.api import cleanup
    for bad in ("..", "../x", "/tmp", "a/b", "a\\b", ".", ""):
        _raises_400(cleanup._batch_dir, bad)


def test_trash_empty_cannot_delete_outside():
    from backend.api import cleanup
    victim = Path(TMP) / "victim"
    victim.mkdir(exist_ok=True)
    (victim / "f.txt").write_text("x")
    _raises_400(cleanup.api_cleanup_empty_batch, cleanup.TrashActionRequest(batch_id=str(victim)))
    assert (victim / "f.txt").exists(), "folder outside trash was deleted"


def test_trash_real_ids_still_work():
    from backend.api import cleanup
    d = cleanup._batch_dir("1765862400-0a1b2c3d")
    assert d.parent == cleanup.TRASH_DIR


# S3: cross-site guard --------------------------------------------------------

def test_guard_blocks_other_sites():
    from backend.middleware.origin_guard import is_cross_site
    h = {"host": "192.168.1.5:8003", "origin": "https://evil.example"}
    assert is_cross_site("POST", h, set())
    assert is_cross_site("DELETE", h, set())
    assert is_cross_site("POST", {"host": "x:8003", "origin": "null"}, set())
    assert is_cross_site("POST", {"host": "simposter.lan", "sec-fetch-site": "cross-site",
                                  "origin": "https://evil.example"}, set())


def test_guard_allows_own_ui_scripts_and_webhooks():
    from backend.middleware.origin_guard import is_cross_site
    assert not is_cross_site("POST", {"host": "192.168.1.5:8003", "origin": "http://192.168.1.5:8003"}, set())
    # reverse proxy that rewrites Host but forwards X-Forwarded-Host
    assert not is_cross_site("POST", {"host": "10.0.0.2:8003", "x-forwarded-host": "simposter.example.com",
                                      "origin": "https://simposter.example.com"}, set())
    # Vite dev server
    assert not is_cross_site("POST", {"host": "localhost:8003", "origin": "http://localhost:5173"}, set())
    # no Origin: curl, Sonarr/Radarr/Plex webhooks
    assert not is_cross_site("POST", {"host": "x:8003"}, set())
    # GET is never blocked
    assert not is_cross_site("GET", {"host": "x", "origin": "https://evil.example"}, set())
    # user allow list
    assert not is_cross_site("POST", {"host": "x", "origin": "https://dash.example.com"},
                             {"https://dash.example.com"})


def test_cors_no_longer_wildcard():
    from backend import main
    cors = [m for m in main.app.user_middleware if m.cls.__name__ == "CORSMiddleware"][0]
    kw = getattr(cors, "kwargs", None) or getattr(cors, "options", {})
    assert "*" not in (kw.get("allow_origins") or []), kw


# S5: SSRF endpoint removed ---------------------------------------------------

def test_upload_season_poster_removed():
    from backend import main
    main.app.openapi_schema = None
    paths = set(main.app.openapi()["paths"])
    assert "/api/presets/save" in paths  # the API router is mounted
    assert "/api/plex/upload-season-poster" not in paths


# S6: preset ids can't overwrite another template's preset --------------------

def test_save_preset_refuses_other_templates_id():
    db.save_preset("uniformlogo", "my-main", "My Main", {"logo_scale": 1.0})
    ok = db.save_preset("titlecard", "my-main", "My Main", {"canvas_mode": "thumb"})
    assert ok is False
    p = db.get_preset("uniformlogo", "my-main")
    assert p["options"].get("canvas_mode") is None, p["options"]
    assert db.save_preset("uniformlogo", "my-main", "My Main", {"logo_scale": 2.0}) is True


def test_titlecard_new_gets_unique_id():
    from backend.api import presets
    db.save_preset("uniformlogo", "my-main", "My Main", {"logo_scale": 1.0})
    out = presets.api_titlecard_preset_new(presets.TitleCardPresetCreateRequest(name="My Main"))
    assert out["preset_id"] != "my-main", out
    assert db.get_preset("titlecard", out["preset_id"]) is not None
    assert db.get_preset("uniformlogo", "my-main")["options"].get("canvas_mode") is None


def test_save_endpoint_returns_409_on_clash():
    from backend.api import presets
    db.save_preset("uniformlogo", "my-main", "My Main", {"logo_scale": 1.0})
    try:
        presets.api_save_preset(presets.PresetSaveRequest(template_id="titlecard", preset_id="my-main", options={}))
    except HTTPException as e:
        assert e.status_code == 409, e.status_code
        return
    raise AssertionError("expected HTTP 409")


TESTS = [
    test_backup_rejects_traversal_ids, test_backup_delete_dotdot_keeps_config,
    test_backup_normal_ids_still_work, test_backup_restore_rename_cannot_move_outside,
    test_trash_rejects_traversal_ids, test_trash_empty_cannot_delete_outside, test_trash_real_ids_still_work,
    test_guard_blocks_other_sites, test_guard_allows_own_ui_scripts_and_webhooks, test_cors_no_longer_wildcard,
    test_upload_season_poster_removed,
    test_save_preset_refuses_other_templates_id, test_titlecard_new_gets_unique_id,
    test_save_endpoint_returns_409_on_clash,
]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            db.DB_PATH = Path(TMP) / f"{t.__name__}.db"
            db.init_database()
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{len(TESTS) - failed}/{len(TESTS)} passed")
    sys.exit(1 if failed else 0)
