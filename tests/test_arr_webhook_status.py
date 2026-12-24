"""v1.9.55: the poster guide and setup wizard check whether Radarr/Sonarr
already has a Simposter webhook (read only), so they don't offer to make one."""
import _harness
from backend import arr_client as ac

SENT = []


def hooks(entries):
    def get(url, key, path, timeout=15):
        assert path == "/api/v3/notification", path
        return entries
    return get


def no_send(*a, **k):
    SENT.append(a)
    raise AssertionError("must not write")


INST = {"type": "radarr", "url": "http://radarr:7878", "apiKey": "k", "name": "Radarr"}


def wh(url, on=True, name="Simposter"):
    return {"implementation": "Webhook", "name": name, "onDownload": on, "fields": [{"name": "url", "value": url}]}


def test_found_with_on_import():
    ac._get = hooks([{"implementation": "Discord"}, wh("http://s:8003/api/webhook/radarr/uniformlogo/main", name="Posters")])
    ac._send = no_send
    out = ac.webhook_status(INST)
    assert out == {"status": "exists", "name": "Posters", "on_import": True, "error": ""}, out


def test_found_but_on_import_off():
    ac._get = hooks([wh("http://s:8003/api/webhook/radarr/uniformlogo/main?secret=x", on=False)])
    out = ac.webhook_status(INST)
    assert out["status"] == "exists" and out["on_import"] is False, out


def test_other_webhook_is_missing():
    ac._get = hooks([wh("http://other/hook")])
    assert ac.webhook_status(INST)["status"] == "missing"
    # v1.9.64: the Sonarr address in Radarr is reported as such (test_webhook_wrong_app.py)
    ac._get = hooks([wh("http://s:8003/api/webhook/sonarr/uniformlogo/main"), wh("http://other/hook")])
    assert ac.webhook_status(INST)["status"] == "wrong_app"


def test_unreachable_is_error():
    def boom(*a, **k):
        raise ac.ArrError("Radarr didn't answer")
    ac._get = boom
    out = ac.webhook_status(INST)
    assert out["status"] == "error" and "didn't answer" in out["error"], out


def test_create_still_leaves_existing_alone():
    ac._get = hooks([wh("http://s:8003/api/webhook/radarr/uniformlogo/main")])
    ac._send = no_send
    out = ac.create_webhook(INST, "http://s:8003/api/webhook/radarr/uniformlogo/main")
    assert out["status"] == "exists" and not SENT, out


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
