"""v1.9.56: library scans show in the Activity tray (GET /api/activity)."""
import _harness
from backend.api import activity, movies


def scan_job():
    return next((j for j in activity._jobs() if j["id"] == "library-scan"), None)


def test_idle_scan_not_listed():
    movies.scan_status.update({"state": "done", "processed": 10, "total": 10, "current": "",
                               "finished_at": "2026-01-01T00:00:00+00:00"})
    activity._seen_running.clear(); activity._finished.clear()
    assert scan_job() is None


def test_running_then_done():
    activity._seen_running.clear(); activity._finished.clear()
    movies.scan_status.update({"state": "running", "processed": 64, "total": 2572,
                               "current": "Fetching posters/logos/backdrops/square art (64/2572)", "error": None})
    j = scan_job()
    assert j and j["state"] == "running" and j["done"] == 64 and j["total"] == 2572, j
    assert j["label"] == "Library scan" and "64/2572" in j["current"], j
    movies.scan_status.update({"state": "done", "processed": 2572})
    j = scan_job()
    assert j and j["state"] == "done" and j["summary"] == "Done", j


def test_short_scan_between_polls_still_shows():
    from datetime import datetime, timezone
    activity._seen_running.clear(); activity._finished.clear()
    movies.scan_status.update({"state": "done", "processed": 4, "total": 4, "error": None,
                               "finished_at": datetime.now(timezone.utc).isoformat()})
    j = scan_job()
    assert j and j["state"] == "done", j


def test_error_shows_reason():
    activity._seen_running.clear(); activity._finished.clear()
    movies.scan_status.update({"state": "running", "error": None})
    scan_job()
    movies.scan_status.update({"state": "error", "error": "Plex didn't answer"})
    j = scan_job()
    assert j and j["state"] == "error" and j["error"] == "Plex didn't answer", j


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
