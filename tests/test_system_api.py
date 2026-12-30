"""System pages: GET /api/system/health, /tasks and /storage."""
import _harness
from _harness import db
from backend.api import system as s
from backend import custom_posters, shared_files


def _group(**extra):
    g = {"id": "g1", "name": "TV Shows 4K", "mediaType": "tv",
         "members": [{"serverId": "jellyfin-1", "libraryId": "abc", "libraryName": "TV 4K"}]}
    g.update(extra)
    return g


def _save(**settings):
    data = dict(db.get_ui_settings() or {})
    data.update(settings)
    db.save_ui_settings(data)


def _quiet():
    s._servers.fn = lambda: []
    s._servers.at, s._servers.have, s._servers.value = 0.0, False, []
    s._log_cache.fn = lambda: []
    s._log_cache.at, s._log_cache.have, s._log_cache.value = 0.0, False, []
    custom_posters._tables_ready = False  # each test has a fresh database
    shared_files._LINKS.clear()


def test_health_empty():
    _quiet()
    assert s.api_system_health() == {"items": []}


def test_health_server_down_failed_send_and_links():
    _quiet()
    s._servers.fn = lambda: [{"id": "plex-1", "name": "Plex"}]
    db.record_poster_history("1", "1", "Heat", 1995, "t", "p", "failed", status="failed", error_message="no")
    shared_files._LINKS["x"] = False
    items = s.api_system_health()["items"]
    ids = [i["id"] for i in items]
    assert ids[0] == "server:plex-1" and items[0]["level"] == "error"
    assert "failed-sends" in ids and "hard-links" in ids
    assert all(i["to"].startswith("/") for i in items)
    # A later good send clears it.
    db.record_poster_history("1", "1", "Heat", 1995, "t", "p", "sent_to_plex")
    assert "failed-sends" not in [i["id"] for i in s.api_system_health()["items"]]
    shared_files._LINKS.clear()


def test_tasks_one_overlay_row_per_library():
    _quiet()
    cfg = {"enabled": True, "scheduleCron": "0 */6 * * *", "plexLabel": "Overlay",
           "lastRunAt": "2026-01-02T03:04:05", "lastRunStats": {"checked": 23, "updated": 1, "failed": 0}}
    _save(libraryGroups=[_group(overlayRefresh=cfg), _group(id="g2", name="TV Shows")],
          mediaServers=[{"id": "jellyfin-1", "type": "jellyfin", "enabled": True}])
    out = s.api_system_tasks()
    assert not out["failed"], out["failed"]
    rows = {r["id"]: r for r in out["tasks"]}
    one = rows["overlay:g1"]
    assert one["library"] == {"id": "g1", "name": "TV Shows 4K"}
    assert one["enabled"] and one["schedule"]["cron"] == "0 */6 * * *"
    assert one["data"]["plexLabel"] == "Overlay" and one["last_run"].startswith("2026-01-02T03:04:05")
    assert one["result"]["text"] == "23 posters checked, 1 sent"
    assert not rows["overlay:g2"]["enabled"] and rows["overlay:g2"]["last_run"] is None
    assert rows["sync"]["data"]["calls"][0]["server_id"] == "jellyfin-1"
    assert "cleanup" in rows and "retry" in rows


def test_tasks_without_a_server():
    _quiet()
    ids = [r["id"] for r in s.api_system_tasks()["tasks"]]
    assert ids == ["cleanup", "updates", "tidy"], ids


def test_storage_counts_a_hard_link_once():
    import os
    from backend.config import settings
    folder = os.path.join(settings.CONFIG_DIR, "cache", "sizetest")
    os.makedirs(folder, exist_ok=True)
    a = os.path.join(folder, "a")
    with open(a, "wb") as f:
        f.write(b"x" * 100)
    if not os.path.exists(a + "2"):
        os.link(a, a + "2")
    out = s.api_system_storage(refresh=True)
    assert out["ready"]
    row = [f for f in out["folders"] if f["folder"] == "cache/sizetest"][0]
    assert row["files"] == 2 and row["bytes"] == 100, row


if __name__ == "__main__":
    _harness.run([test_health_empty, test_health_server_down_failed_send_and_links,
                  test_tasks_one_overlay_row_per_library, test_tasks_without_a_server,
                  test_storage_counts_a_hard_link_once])
