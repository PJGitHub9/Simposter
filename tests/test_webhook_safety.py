"""v2.3.0-beta.12: ids a webhook sends are checked before they become part of an
address, errors keep their reason in the log, and a Radarr/Sonarr with one
library gets a webhook called plain "Simposter"."""
from unittest import mock

import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client, auth
from backend.api import webhook_helpers, webhooks

BAD = ["1/../../status/sessions", "../../identity", "12?x=1", "12#a", "1\n2", "%2e%2e", "{rating_key}", True, [1], "１２"]


def client():
    from backend.main import app
    return TestClient(app)


def test_only_ids_get_through():
    for v in BAD:
        out = webhook_helpers.clean_ids({"rating_key": v, "title": "T", "movie": {"tmdbId": v, "title": "M"}}, "T")
        assert "rating_key" not in out and out["movie"] == {"title": "M"}, v
    good = {"rating_key": "123", "tmdb_id": 45, "imdb_id": "tt0111161", "grandparent_rating_key": " 9 ",
            "SeriesId": "0a1b-22", "series": {"tvdbId": 7, "tmdbId": 0, "imdbId": "tt12"}, "tvdb_id": ""}
    out = webhook_helpers.clean_ids(good, "T")
    assert out == {**good, "grandparent_rating_key": "9"}, out


def test_a_crafted_key_never_reaches_plex():
    c = client()
    asked = []
    with mock.patch.object(webhooks.plex_session, "get", side_effect=lambda url, **k: asked.append(url) or 1 / 0):
        r = c.post("/api/webhook/tautulli?event_types=added", json={
            "event": "library.new", "media_type": "movie", "title": "T", "rating_key": "1/../../status/sessions"})
        assert r.status_code == 400 and "rating_key" in r.json()["detail"], r.text
        assert asked == [], asked
        for app in ("radarr", "sonarr", "tautulli"):
            r = c.post(f"/api/webhook/{app}?library_id=1/../../x", json={})
            assert r.status_code == 400, (app, r.text)
    assert asked == [], asked


def test_errors_stay_in_the_log():
    c = client()
    with mock.patch.object(webhooks, "clean_ids", side_effect=RuntimeError("http://10.0.0.5:32400 token abc")), \
            mock.patch.object(webhooks, "_resolve_webhook_target", return_value=("plex", None, None, [])):
        for app, body in (("radarr", {"eventType": "Download", "movie": {"tmdbId": 5, "title": "T"}}),
                          ("sonarr", {"eventType": "Download", "series": {"tvdbId": 5, "title": "T"}}),
                          ("tautulli", {"event": "library.new", "media_type": "movie", "rating_key": 5})):
            r = c.post(f"/api/webhook/{app}", json=body)
            assert r.status_code == 500 and "10.0.0.5" not in r.text and "log" in r.json()["detail"], (app, r.text)
    # A missing id is the sender's mistake, and says so.
    with mock.patch.object(webhooks, "_resolve_webhook_target", return_value=("plex", None, None, [])):
        r = c.post("/api/webhook/sonarr", json={"eventType": "Download", "series": {"title": "T"}})
    assert r.status_code == 400 and "tvdbId" in r.json()["detail"], r.text


def _arr(groups, notes):
    inst = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://radarr", "apiKey": "k"}
    db.get_ui_settings = lambda: {"arrInstances": [inst], "libraryGroups": [
        {"id": g, "name": n, "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": g}]} for g, n in groups]}
    arr_client.get_instance = lambda i: inst

    def get(url, key, path, timeout):
        if path.endswith("schema"):
            return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]
        return [dict(n) for n in notes]

    def send(method, url, key, path, body=None, timeout=30):
        assert body["name"].lower() not in [n["name"].lower() for n in notes], "Should be unique"
        notes.append({**body, "id": 10 + len(notes)})
        return 201, body
    arr_client._get, arr_client._send = get, send


def test_webhook_names():
    url = {"simposter_url": "http://simposter:8003"}
    one, two = [("a", "Movies")], [("a", "Movies"), ("b", "4K Movies")]
    c, notes = client(), []
    _arr(one, notes)
    assert c.post("/api/arr/r1/webhook", json=url).json()["created"] == ["Simposter"]
    # A second library later: it gets its own name, the first keeps "Simposter".
    _arr(two, notes)
    r = c.post("/api/arr/r1/webhook", json=url).json()
    assert r["created"] == ["Simposter (4K Movies)"] and r["exists"] == ["Simposter"], r
    # Two at once: both say which they are for, also when added one by one.
    _arr(two, [])
    assert c.post("/api/arr/r1/webhook", json=url).json()["created"] == ["Simposter (Movies)", "Simposter (4K Movies)"]
    _arr(two, [])
    assert c.post("/api/arr/r1/webhook", json={**url, "group_ids": ["a"]}).json()["created"] == ["Simposter (Movies)"]
    # The name is taken, by an older webhook or anything else.
    for kind in ("Webhook", "Discord"):
        _arr(one, [{"id": 1, "name": "simposter", "implementation": kind, "fields": []}])
        assert c.post("/api/arr/r1/webhook", json=url).json()["created"] == ["Simposter (Movies)"], kind
    # Settings -> Connections adds one library's webhook
    _arr(one, [])
    assert c.post("/api/arr/r1/webhooks", json={**url, "group_id": "a"}).json()["name"] == "Simposter"


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
