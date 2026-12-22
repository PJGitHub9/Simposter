"""v1.9.82: add / list / remove Simposter webhooks in Radarr/Sonarr from
Settings -> Media Servers, one per library group. Only Simposter webhooks are
ever removed. Radarr/Sonarr are faked here."""
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client

RADARR = {"id": "r1", "type": "radarr", "name": "Radarr4k", "url": "http://radarr", "apiKey": "k"}
NOTES = []
CALLS = []


def setup():
    NOTES.clear(); CALLS.clear()
    NOTES.extend([
        {"id": 1, "name": "Discord", "implementation": "Discord", "fields": []},
        {"id": 2, "name": "Other hook", "implementation": "Webhook", "fields": [{"name": "url", "value": "http://x/hook"}]},
    ])
    ui = {"arrInstances": [RADARR], "automation": {"webhookSecret": "s3cret"},
          "libraryGroups": [{"id": "gm", "name": "4k-Movies", "mediaType": "movie", "members": []},
                            {"id": "gt", "name": "4k-tv", "mediaType": "tv", "members": []}]}
    db.get_ui_settings = lambda: ui
    arr_client.get_instance = lambda i: RADARR if i == "r1" else None

    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in NOTES]
        if path == "/api/v3/notification/schema":
            return [{"implementation": "Webhook", "onGrab": True, "onDownload": False,
                     "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]
        raise AssertionError(path)

    def send(method, url, key, path, body=None, timeout=30):
        CALLS.append((method, path, body))
        if method == "POST":
            NOTES.append({**body, "id": 10 + len(NOTES)})
            return 201, body
        if method == "DELETE":
            nid = int(path.rsplit("/", 1)[1])
            NOTES[:] = [n for n in NOTES if n["id"] != nid]
            return 200, None
        raise AssertionError(method)
    arr_client._get = get
    arr_client._send = send


def _c():
    from backend.main import app
    return TestClient(app)


def test_add_list_remove():
    setup()
    c = _c()
    assert c.get("/api/arr/r1/webhooks").json() == {"webhooks": [], "error": ""}
    r = c.post("/api/arr/r1/webhooks", json={"simposter_url": "http://simposter:8003", "preset_id": "pj", "group_id": "gm"})
    assert r.json()["status"] == "created" and r.json()["name"] == "Simposter (4k-Movies)", r.json()
    body = CALLS[-1][2]
    url = next(f["value"] for f in body["fields"] if f["name"] == "url")
    assert url == "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=gm&secret=s3cret"
    assert body["onDownload"] and body["onUpgrade"] and not body["onGrab"]
    hooks = c.get("/api/arr/r1/webhooks").json()["webhooks"]
    assert len(hooks) == 1 and hooks[0]["group_id"] == "gm" and hooks[0]["preset_id"] == "pj"
    assert "secret" not in str(hooks)
    # Same library again: left as it is
    assert c.post("/api/arr/r1/webhooks", json={"simposter_url": "http://simposter:8003", "preset_id": "x",
                                                 "group_id": "gm"}).json()["status"] == "exists"
    assert len([n for n in NOTES if n["implementation"] == "Webhook"]) == 2
    nid = hooks[0]["id"]
    assert c.delete(f"/api/arr/r1/webhooks/{nid}").json()["status"] == "removed"
    assert [n["id"] for n in NOTES] == [1, 2]


def test_never_removes_other_connections():
    setup()
    c = _c()
    assert c.delete("/api/arr/r1/webhooks/2").json()["status"] == "error"
    assert c.delete("/api/arr/r1/webhooks/1").json()["status"] == "error"
    assert not [x for x in CALLS if x[0] == "DELETE"] and len(NOTES) == 2


def test_wrong_library_type_and_bad_address():
    setup()
    c = _c()
    r = c.post("/api/arr/r1/webhooks", json={"simposter_url": "http://s", "preset_id": "pj", "group_id": "gt"})
    assert r.status_code == 400 and "movie library" in r.json()["detail"]
    r = c.post("/api/arr/r1/webhooks", json={"simposter_url": "simposter:8003", "preset_id": "pj", "group_id": "gm"})
    assert r.status_code == 400
    r = c.post("/api/arr/zz/webhooks", json={"simposter_url": "http://s", "preset_id": "pj", "group_id": "gm"})
    assert r.status_code == 404
    assert not CALLS


def test_wizard_single_webhook_unchanged():
    setup()
    res = arr_client.create_webhook(RADARR, "http://s/api/webhook/radarr/uniformlogo/pj")
    assert res["status"] == "created" and res["name"] == "Simposter"
    assert arr_client.create_webhook(RADARR, "http://s/api/webhook/radarr/uniformlogo/pj")["status"] == "exists"


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
