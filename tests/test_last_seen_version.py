"""v1.9.139: the last seen version lives on the server, never moves backwards,
and a full settings save leaves it alone."""
import _harness
from _harness import db
from fastapi.testclient import TestClient


def test_last_seen_version_round_trip():
    from backend.main import app
    c = TestClient(app)
    assert c.post("/api/ui-settings/last-seen-version", json={"version": "v1.9.139"}).json()["last_seen_version"] == "v1.9.139"
    # Never backwards.
    assert c.post("/api/ui-settings/last-seen-version", json={"version": "v1.8.111"}).json()["last_seen_version"] == "v1.9.139"
    assert c.post("/api/ui-settings/last-seen-version", json={"version": "nope"}).status_code == 400
    got = c.get("/api/ui-settings").json()
    assert got["last_seen_version"] == "v1.9.139"
    # A full save (which never sends it) keeps it.
    got["last_seen_version"] = None
    assert c.post("/api/ui-settings", json=got).status_code == 200
    assert c.get("/api/ui-settings").json()["last_seen_version"] == "v1.9.139"
    assert (db.get_ui_settings() or {}).get("last_seen_version") == "v1.9.139"


if __name__ == "__main__":
    _harness.run([test_last_seen_version_round_trip])
