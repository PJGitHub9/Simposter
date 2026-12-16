"""v1.9.84: after the webhook secret changes, Settings offers to put it into the
Simposter webhooks already in Radarr/Sonarr. Radarr is faked here."""
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client

RADARR = {"id": "r1", "type": "radarr", "name": "Radarr4k", "url": "http://radarr", "apiKey": "k"}
OFF = {"id": "r2", "type": "radarr", "name": "Off", "url": "http://off", "apiKey": "k", "enabled": False}
NOTES, CALLS = [], []
UI = {}


def _hook(nid, url):
    return {"id": nid, "name": f"Simposter {nid}", "implementation": "Webhook", "onDownload": True,
            "fields": [{"name": "url", "value": url}, {"name": "method", "value": 1}]}


def setup(secret="new"):
    NOTES.clear(); CALLS.clear()
    NOTES.extend([
        {"id": 1, "name": "Discord", "implementation": "Discord", "fields": []},
        _hook(2, "http://other/hook?secret=old"),                                              # not Simposter
        _hook(3, "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=gm&secret=old"),
        _hook(4, "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=g2"),       # no secret
        _hook(5, "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=g3&secret=new"),  # current
    ])
    UI.clear()
    UI.update({"arrInstances": [RADARR, OFF], "automation": {"webhookSecret": secret}})
    db.get_ui_settings = lambda: UI

    def get(url, key, path, timeout):
        assert url == "http://radarr", url          # the disabled instance is never asked
        assert path == "/api/v3/notification", path
        return [dict(n, fields=[dict(f) for f in n["fields"]]) for n in NOTES]

    def send(method, url, key, path, body=None, timeout=30):
        CALLS.append((method, path, body))
        assert method == "PUT", method
        nid = int(path.rsplit("/", 1)[1])
        for i, n in enumerate(NOTES):
            if n["id"] == nid:
                NOTES[i] = body
        return 202, body
    arr_client._get = get
    arr_client._send = send


def _c():
    from backend.main import app
    return TestClient(app)


def _url(nid):
    n = next(n for n in NOTES if n["id"] == nid)
    return next(f["value"] for f in n["fields"] if f["name"] == "url")


def test_status_counts_stale_hooks_without_the_secret():
    setup()
    r = _c().get("/api/arr-webhooks/secret-status").json()
    assert r["stale"] == 2 and r["instances"][0]["name"] == "Radarr4k", r
    assert "new" not in str(r) and "old" not in str(r).replace("Simposter", "")


def test_update_puts_the_secret_in_only_simposter_hooks():
    setup()
    r = _c().post("/api/arr-webhooks/update-secret").json()
    assert r["updated"] == 2 and r["failed"] == 0, r
    assert [c[1] for c in CALLS] == ["/api/v3/notification/3", "/api/v3/notification/4"]
    assert _url(3) == "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=gm&secret=new"
    assert _url(4) == "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=g2&secret=new"
    assert _url(2) == "http://other/hook?secret=old"
    body = CALLS[0][2]
    assert body["onDownload"] is True and body["name"] == "Simposter 3"     # the rest is kept
    assert _c().get("/api/arr-webhooks/secret-status").json()["stale"] == 0


def test_removing_the_secret_drops_it_from_the_url():
    setup(secret="")
    assert _c().post("/api/arr-webhooks/update-secret").json()["updated"] == 2   # 3 and 5
    assert _url(3) == "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=gm"
    assert _url(4) == "http://simposter:8003/api/webhook/radarr/uniformlogo/pj?group_id=g2"


def test_unreachable_is_reported():
    setup()
    def bad(*a, **k):
        raise arr_client.ArrError("Couldn't reach http://radarr")
    arr_client._get = bad
    r = _c().get("/api/arr-webhooks/secret-status").json()
    assert r["stale"] == 0 and r["instances"][0]["error"], r


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
