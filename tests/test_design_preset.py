"""v1.9.89: one webhook per Radarr/Sonarr. A title is drawn with a matching
"Simposter design" rule's preset, else (v1.9.139) the preset in the webhook
URL when it still exists, else its library's design preset (set even with
auto-generate off)."""
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client, design_preset, poster_mode, overlay_only

G = "gm"
RADARR = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://radarr", "apiKey": "k"}


def setup(lib_preset="libp", rules=None, enabled=False):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "Movies", "mediaType": "movie",
                            "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
                            "autoGenerateEnabled": enabled, "autoGenerateTemplateId": "uniformlogo",
                            "autoGeneratePresetId": lib_preset, "posterModeRules": rules or []}]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "rulep", "urlp")


def test_url_preset_beats_library_and_library_works_with_auto_generate_off():
    setup()
    assert design_preset.library_preset("jellyfin-1", "L1", "movie") == {"template_id": "uniformlogo", "preset_id": "libp"}
    # v1.9.139: an old one-preset webhook keeps its preset.
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "uniformlogo", "urlp") == ("uniformlogo", "urlp")
    # The all-libraries webhook (no preset in the URL) uses the library's.
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "", "") == ("uniformlogo", "libp")
    # A URL preset that was deleted: the library's.
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "uniformlogo", "gonep") == ("uniformlogo", "libp")
    # MediUX fallbacks still need "make posters for new titles" on (unchanged).
    assert overlay_only._group_auto_generate("jellyfin-1", "L1", "movie") is None
    setup(enabled=True)
    assert overlay_only._group_auto_generate("jellyfin-1", "L1", "movie")["preset_id"] == "libp"


def test_url_preset_when_library_has_none():
    setup(lib_preset=None)
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "uniformlogo", "urlp") == ("uniformlogo", "urlp")
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "", "") == (None, None)
    # A preset that was deleted counts as none.
    setup(lib_preset="gone")
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "uniformlogo", "urlp") == ("uniformlogo", "urlp")


def test_rule_preset_wins():
    rules = [{"source": "arr_tag", "value": "anime", "mode": "full", "presetId": "rulep"},
             {"source": "arr_tag", "value": "kids", "mode": "full"}]
    setup(rules=rules)
    assert poster_mode.rules_for(G)[0]["preset_id"] == "rulep" and "preset_id" not in poster_mode.rules_for(G)[1]
    poster_mode._resolve = lambda *a, **k: (G, "movie", ("tmdb", "1"))
    poster_mode.effective_for_item = lambda *a, **k: ("full", 'radarr tag "anime"')
    assert design_preset.for_title("jellyfin-1", "9", "L1", False)["source"] == "rule"
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "uniformlogo", "urlp") == ("uniformlogo", "rulep")
    # A rule without a preset: the library's.
    poster_mode.effective_for_item = lambda *a, **k: ("full", 'radarr tag "kids"')
    assert design_preset.resolve("jellyfin-1", "9", "L1", False, "", "") == ("uniformlogo", "libp")


def test_full_rule_loses_to_other_rules_and_isnt_a_default():
    assert poster_mode._RULE_RANK["full"] < poster_mode._RULE_RANK["mediux"] < poster_mode._RULE_RANK["leave_alone"]
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "Movies", "mediaType": "movie", "members": [], "posterModeDefault": "full"}]
    db.save_ui_settings(ui)
    assert poster_mode.default_for(G) is None


def test_hook_recognition_and_url():
    assert arr_client.is_simposter_hook("http://s:8003/api/webhook/radarr?secret=x", "radarr")
    assert arr_client.is_simposter_hook("http://s:8003/api/webhook/radarr/uniformlogo/p?group_id=g", "radarr")
    assert not arr_client.is_simposter_hook("http://s:8003/api/webhook/sonarr", "radarr")
    assert not arr_client.is_simposter_hook("http://x/hook", "radarr")
    assert arr_client.build_webhook_url("radarr", "http://s:8003/", "", "", "k") == "http://s:8003/api/webhook/radarr?secret=k"
    assert arr_client.build_webhook_url("sonarr", "http://s", None, None, "") == "http://s/api/webhook/sonarr?include_seasons=true"


def test_one_webhook_per_library():
    """v1.9.140: one webhook per library group, no all-libraries one; older
    hooks without a library are listed for removal."""
    notes, calls = [], []
    older = {"id": 3, "name": "Simposter", "implementation": "Webhook",
             "fields": [{"name": "url", "value": "http://simposter:8003/api/webhook/radarr?secret=s3"}, {"name": "method", "value": 1}]}
    notes.append(older)
    ui = db.get_ui_settings() or {}
    member = {"serverId": "plex", "libraryId": "1", "libraryName": "Movies"}
    ui.update(arrInstances=[RADARR], automation={"webhookSecret": "s3"}, libraryGroups=[
        {"id": "gA", "name": "Movies A", "mediaType": "movie", "members": [member]},
        {"id": "gB", "name": "Movies B", "mediaType": "movie", "members": [dict(member, libraryId="2")], "arrInstanceId": "gone"},
        {"id": "gC", "name": "Other Radarr", "mediaType": "movie", "members": [dict(member, libraryId="3")], "arrInstanceId": "r2"},
        {"id": "gT", "name": "TV", "mediaType": "tv", "members": [dict(member, libraryId="4")]},
    ])
    ui["arrInstances"] = [RADARR, dict(RADARR, id="r2")]
    db.save_ui_settings(ui)
    arr_client.get_instance = lambda i: RADARR if i == "r1" else None

    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in notes]
        return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]

    def send(method, url, key, path, body=None, timeout=30):
        calls.append(body)
        notes.append({**body, "id": 10 + len(notes)})
        return 201, body
    arr_client._get, arr_client._send = get, send
    from backend.main import app
    c = TestClient(app)
    st = c.get("/api/arr/r1/webhook").json()
    assert st["status"] != "exists", st
    assert [o["id"] for o in st["older"]] == [3], st
    # No library: refused, no all-libraries webhook.
    r = c.post("/api/arr/r1/webhooks", json={"simposter_url": "http://simposter:8003"})
    assert r.status_code == 400, r.text
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003"}).json()
    assert r["status"] == "created", r
    names = sorted(b["name"] for b in calls)
    assert names == ["Simposter (Movies A)", "Simposter (Movies B)"], names
    urls = sorted(next(f["value"] for f in b["fields"] if f["name"] == "url") for b in calls)
    assert urls == ["http://simposter:8003/api/webhook/radarr?group_id=gA&secret=s3",
                    "http://simposter:8003/api/webhook/radarr?group_id=gB&secret=s3"], urls
    st = c.get("/api/arr/r1/webhook").json()
    assert st["status"] == "exists" and [o["id"] for o in st["older"]] == [3], st
    assert c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003"}).json()["status"] == "exists"


def test_preset_free_routes():
    from backend.main import app
    c = TestClient(app)
    for kind in ("radarr", "sonarr"):
        r = c.post(f"/api/webhook/{kind}?test=true", json={"eventType": "Test"})
        assert r.status_code == 200, (kind, r.status_code, r.text[:200])


if __name__ == "__main__":
    _harness.run([test_url_preset_beats_library_and_library_works_with_auto_generate_off, test_url_preset_when_library_has_none,
                  test_rule_preset_wins, test_full_rule_loses_to_other_rules_and_isnt_a_default,
                  test_hook_recognition_and_url, test_one_webhook_per_library, test_preset_free_routes])
