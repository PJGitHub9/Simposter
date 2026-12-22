"""Adding a Radarr/Sonarr webhook: the secret from the WEBHOOK_SECRET env var
goes into the address, a failure is written to the log with Radarr's reason,
and the Settings message stays up. Also the log page's "Today" tab sits in line."""
import _harness
import os
from pathlib import Path
from unittest import mock

from backend import database as db

ROOT = Path(__file__).resolve().parents[1]
INST = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://radarr:7878", "apiKey": "k" * 32}
SCHEMA = [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 1}],
           "onDownload": False, "onUpgrade": False}]


def test_env_secret_goes_into_the_webhook_address():
    from backend.api import arr
    with mock.patch.dict(os.environ, {"WEBHOOK_SECRET": "envsecret123"}):
        assert arr._current_secret() == "envsecret123"
    s = db.get_ui_settings() or {}
    s["automation"] = {**(s.get("automation") or {}), "webhookSecret": "saved456"}
    db.save_ui_settings(s)
    with mock.patch.dict(os.environ, {"WEBHOOK_SECRET": "envsecret123"}):
        assert arr._current_secret() == "saved456"


def test_refused_add_is_logged_with_the_reason_and_a_hint():
    from backend import arr_client
    hook = "http://192.168.1.5:8003/api/webhook/radarr?secret=topsecretvalue"
    answer = [{"propertyName": "Url", "errorMessage": "Unable to send test message: Unauthorized (401)"}]
    with mock.patch.object(arr_client, "_get", return_value=[dict(SCHEMA[0], fields=[dict(f) for f in SCHEMA[0]["fields"]])]), \
         mock.patch.object(arr_client, "_send", return_value=(400, answer)), \
         mock.patch.object(arr_client.logger, "warning") as warn:
        out = arr_client.create_webhook(INST, hook, allow_more=True)
    assert out["status"] == "error"
    assert "Unauthorized" in out["error"] and "webhook secret" in out["error"], out
    assert "topsecretvalue" not in out["error"]
    assert warn.called and "Unauthorized" in str(warn.call_args), warn.call_args
    assert "topsecretvalue" not in str(warn.call_args)


def test_unreachable_address_gets_a_hint_and_is_logged():
    from backend import arr_client
    answer = [{"errorMessage": "Unable to send test message: Connection refused (localhost:8003)"}]
    with mock.patch.object(arr_client, "_get", return_value=[dict(SCHEMA[0], fields=[dict(f) for f in SCHEMA[0]["fields"]])]), \
         mock.patch.object(arr_client, "_send", return_value=(400, answer)), \
         mock.patch.object(arr_client.logger, "warning") as warn:
        out = arr_client.create_webhook(INST, "http://localhost:8003/api/webhook/radarr", allow_more=True)
    assert "not localhost" in out["error"], out
    assert warn.called


def test_connection_error_is_logged():
    from backend import arr_client
    with mock.patch.object(arr_client, "_get", side_effect=arr_client.ArrError("The API key was rejected")), \
         mock.patch.object(arr_client.logger, "warning") as warn:
        out = arr_client.create_webhook(INST, "http://x:8003/api/webhook/radarr", allow_more=True)
    assert out["error"] == "The API key was rejected"
    assert warn.called


def test_settings_message_survives_the_list_reload():
    src = (ROOT / "frontend/src/components/settings/ArrWebhooks.vue").read_text()
    add = src[src.index("async function add()"):src.index("async function remove(")]
    assert "await load(true)" in add and "await load()" not in add
    assert "else if (!keepMessage) message.value = null" in src
    assert 'aria-label="Close message"' in src


def test_log_today_tab_has_no_bottom_margin():
    src = (ROOT / "frontend/src/views/LogsView.vue").read_text()
    block = src[src.index(".log-tabs {"):]
    block = block[:block.index("}")]
    assert "margin-bottom: 20px" not in block and "margin-bottom: 0" in block


if __name__ == "__main__":
    _harness.run([
        test_env_secret_goes_into_the_webhook_address,
        test_refused_add_is_logged_with_the_reason_and_a_hint,
        test_unreachable_address_gets_a_hint_and_is_logged,
        test_connection_error_is_logged,
        test_settings_message_survives_the_list_reload,
        test_log_today_tab_has_no_bottom_margin,
    ])
