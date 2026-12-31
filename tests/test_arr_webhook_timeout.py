"""Adding a Radarr/Sonarr webhook when Radarr is slow to answer. Radarr calls
the Simposter address with a test event before it saves, so an address it
can't reach makes the save hang: Simposter waits longer, checks whether the
webhook was saved anyway, and otherwise says the test call never arrived."""
import _harness
import time
from pathlib import Path
from unittest import mock

import requests

ROOT = Path(__file__).resolve().parents[1]
INST = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://10.0.0.3:7878", "apiKey": "k" * 32}
SCHEMA = [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 1}],
           "onDownload": False, "onUpgrade": False}]
HOOK = "http://10.0.0.3:8003/api/webhook/radarr?group_id=g1&secret=topsecretvalue"


def _get(saved):
    def get(url, key, path, timeout):
        if path.endswith("/schema"):
            return [dict(SCHEMA[0], fields=[dict(f) for f in SCHEMA[0]["fields"]])]
        return saved
    return get


def test_send_raises_timeout_on_read_timeout():
    from backend import arr_client
    with mock.patch.object(arr_client.requests, "request", side_effect=requests.exceptions.ReadTimeout("Read timed out.")):
        try:
            arr_client._send("POST", "http://10.0.0.3:7878", "k", "/api/v3/notification", {})
        except arr_client.ArrTimeout as e:
            assert "didn't answer in time" in str(e)
        else:
            raise AssertionError("no ArrTimeout")


def test_save_waits_longer_than_thirty_seconds():
    from backend import arr_client
    seen = {}
    def send(method, url, key, path, json_body=None, timeout=30):
        seen["timeout"] = timeout
        return 201, {"id": 4}
    with mock.patch.object(arr_client, "_get", side_effect=_get([])), mock.patch.object(arr_client, "_send", send):
        out = arr_client.create_webhook(INST, HOOK, allow_more=True)
    assert out["status"] == "created", out
    assert seen["timeout"] == arr_client.ADD_TIMEOUT and arr_client.ADD_TIMEOUT >= 100, seen


def test_timeout_but_saved_counts_as_added():
    from backend import arr_client
    saved = [{"id": 7, "name": "Simposter (Movies)", "implementation": "Webhook", "fields": [{"name": "url", "value": HOOK}]}]
    calls = {"n": 0}
    def get(url, key, path, timeout):
        calls["n"] += 1
        return _get(saved if calls["n"] > 1 else [])(url, key, path, timeout)
    with mock.patch.object(arr_client, "_get", side_effect=get), \
         mock.patch.object(arr_client, "_send", side_effect=arr_client.ArrTimeout("Read timed out")):
        out = arr_client.create_webhook(INST, HOOK, name="Simposter (Movies)", allow_more=True)
    assert out == {"status": "created", "name": "Simposter (Movies)", "error": ""}, out


def test_timeout_names_the_simposter_address_when_the_test_call_never_came():
    from backend import arr_client
    arr_client._INCOMING.clear()
    with mock.patch.object(arr_client, "_get", side_effect=_get([])), \
         mock.patch.object(arr_client, "_send", side_effect=arr_client.ArrTimeout("Read timed out")), \
         mock.patch.object(arr_client.logger, "warning") as warn:
        out = arr_client.create_webhook(INST, HOOK, allow_more=True)
    err = out["error"]
    assert out["status"] == "error"
    assert "http://10.0.0.3:8003" in err and "never arrived" in err and "curl" in err, err
    assert "7878" not in err and "topsecretvalue" not in err, err
    assert warn.called and "never arrived" in str(warn.call_args)
    assert "topsecretvalue" not in str(warn.call_args)


def test_timeout_after_the_test_call_arrived_says_so():
    from backend import arr_client
    def send(*a, **k):
        arr_client.note_incoming_call("radarr")
        raise arr_client.ArrTimeout("Read timed out")
    with mock.patch.object(arr_client, "_get", side_effect=_get([])), mock.patch.object(arr_client, "_send", send):
        out = arr_client.create_webhook(INST, HOOK, allow_more=True)
    assert "reached Simposter" in out["error"] and "never arrived" not in out["error"], out


def test_radarr_reported_timeout_gets_the_address_check():
    from backend import arr_client
    answer = [{"errorMessage": "Unable to send test message: The operation has timed out."}]
    with mock.patch.object(arr_client, "_get", side_effect=_get([])), \
         mock.patch.object(arr_client, "_send", return_value=(400, answer)):
        out = arr_client.create_webhook(INST, HOOK, allow_more=True)
    assert "http://10.0.0.3:8003" in out["error"] and "curl" in out["error"], out


def test_incoming_webhook_call_is_noted_even_when_refused():
    from fastapi.testclient import TestClient
    from backend import arr_client
    from backend.config import settings
    from backend.main import app
    arr_client._INCOMING.clear()
    before = time.time()
    with mock.patch.object(settings, "WEBHOOK_SECRET", "right-secret"):
        r = TestClient(app).post("/api/webhook/sonarr?secret=wrong", json={"eventType": "Test"})
    assert r.status_code == 401, r.status_code
    assert arr_client.last_incoming_call("sonarr") >= before
    assert arr_client.last_incoming_call("radarr") == 0.0


def test_settings_says_it_is_waiting_while_adding():
    src = (ROOT / "frontend/src/components/settings/ArrWebhooks.vue").read_text()
    assert '<p v-if="adding"' in src and "two minutes" in src
    add = src[src.index("async function add()"):src.index("async function remove(")]
    assert "adding.value = true" in add and "adding.value = false" in add


if __name__ == "__main__":
    _harness.run([test_send_raises_timeout_on_read_timeout, test_save_waits_longer_than_thirty_seconds,
                  test_timeout_but_saved_counts_as_added,
                  test_timeout_names_the_simposter_address_when_the_test_call_never_came,
                  test_timeout_after_the_test_call_arrived_says_so, test_radarr_reported_timeout_gets_the_address_check,
                  test_incoming_webhook_call_is_noted_even_when_refused, test_settings_says_it_is_waiting_while_adding])
