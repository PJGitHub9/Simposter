"""v1.9.64: a Sonarr webhook pasted into Radarr (or the reverse) is spotted:
the setup check says so, and the events are ignored with a clear log line."""
import _harness
from backend import arr_client as ac
from backend.api import webhooks


def hooks(entries):
    return lambda url, key, path, timeout=15: entries


def no_send(*a, **k):
    raise AssertionError("must not write")


def wh(url, on=True, name="Simposter"):
    return {"implementation": "Webhook", "name": name, "onDownload": on, "fields": [{"name": "url", "value": url}]}

SONARR = {"type": "sonarr", "url": "http://sonarr:8989", "apiKey": "k", "name": "Sonarr"}


def test_sonarr_with_radarr_address_is_wrong_app():
    ac._get = hooks([wh("http://s:8003/api/webhook/radarr/uniformlogo/pj?group=Movies%20(4k)", name="Simposter")])
    ac._send = no_send
    out = ac.webhook_status(SONARR)
    assert out == {"status": "wrong_app", "name": "Simposter", "on_import": False, "error": ""}, out


def test_right_address_still_exists():
    ac._get = hooks([wh("http://s:8003/api/webhook/sonarr/uniformlogo/pj")])
    assert ac.webhook_status(SONARR)["status"] == "exists"


def test_nothing_is_missing():
    ac._get = hooks([])
    assert ac.webhook_status(SONARR)["status"] == "missing"


def _call(fn, payload):
    webhooks._resolve_webhook_target = lambda *a: ("plex", None, None, [])
    return fn("uniformlogo", "pj", None, payload=payload, test=False, library_id=None, server_id=None,
              group_id=None, group=None)


def test_sonarr_event_on_radarr_address_ignored():
    out = _call(webhooks.radarr_webhook, {"eventType": "Download", "series": {"title": "Dig", "tvdbId": 463422},
                                          "episodes": [{"seasonNumber": 1}]})
    assert out["status"] == "ignored" and "Sonarr event" in out["reason"], out


def test_radarr_event_on_sonarr_address_ignored():
    out = _call(webhooks.sonarr_webhook, {"eventType": "Download", "movie": {"title": "The Matrix", "tmdbId": 603}})
    assert out["status"] == "ignored" and "Radarr event" in out["reason"], out


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
