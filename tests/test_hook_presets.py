"""v1.9.165: a library that gets its own webhook keeps the preset the older
webhook had in its address, when it has no design preset of its own."""
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import art_plan, arr_client, design_preset, hook_presets

OLD = "http://s:8003/api/webhook/{}/uniformlogo/{}?secret=x"
NOTES = {}


def hook(nid, url):
    return {"id": nid, "name": f"hook {nid}", "implementation": "Webhook", "onDownload": True,
            "fields": [{"name": "url", "value": url}]}


def setup(notes, **group):
    """Radarr r1 serves Movies (Plex) and Kids (Jellyfin); r2 serves none."""
    NOTES.clear()
    NOTES.update({"http://r1": list(notes), "http://r2": []})
    db.save_preset("uniformlogo", "look", "My Look", {"font_size": 9})
    db.save_preset("uniformlogo", "own", "Own", {"font_size": 9})
    db.save_ui_settings({
        "plex": {"url": "", "token": "", "libraryMappings": [{"id": "1", "title": "Movies", "displayName": "Movies"}]},
        "arrInstances": [{"id": "r1", "type": "radarr", "name": "R1", "url": "http://r1", "apiKey": "k"},
                         {"id": "r2", "type": "radarr", "name": "R2", "url": "http://r2", "apiKey": "k"}],
        "libraryGroups": [
            {"id": "gm", "name": "Movies", "mediaType": "movie", "arrInstanceId": "r1",
             "members": [{"serverId": "plex-1", "libraryId": "1"}]},
            {"id": "gk", "name": "Kids", "mediaType": "movie", "arrInstanceId": "r1",
             "members": [{"serverId": "jf-1", "libraryId": "k"}], **group}]})

    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in NOTES[url]]
        return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 1}]}]

    def send(method, url, key, path, body=None, timeout=30):
        if method == "POST":
            NOTES[url].append({**body, "id": 100 + len(NOTES[url])})
            return 201, body
        nid = int(path.rsplit("/", 1)[1])
        NOTES[url][:] = [n for n in NOTES[url] if n["id"] != nid]
        return 200, None
    arr_client._get, arr_client._send = get, send
    from backend.main import app
    return TestClient(app)


def add(c, inst="r1", **kw):
    r = c.post(f"/api/arr/{inst}/webhook", json={"simposter_url": "http://s:8003", "sync_only": True, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def preset(server, lib):
    p = design_preset.library_preset(server, lib, "movie")
    return p and p["preset_id"]


def plan(gid):
    ui = db.get_ui_settings()
    return art_plan.normalize(art_plan.from_legacy(next(g for g in ui["libraryGroups"] if g["id"] == gid), ui))


def test_switching_copies_the_preset_without_turning_scans_on():
    c = setup([hook(1, OLD.format("radarr", "look"))])
    before = {g: plan(g) for g in ("gm", "gk")}
    d = add(c, replacing_ids=[1])
    assert [x["name"] for x in d["presets_copied"]] == ["Movies", "Kids"] and d["no_preset"] == [], d
    assert d["presets_copied"][0]["preset_name"] == "My Look"
    assert preset("plex-1", "1") == "look" and preset("jf-1", "k") == "look"
    for g in ("gm", "gk"):
        after = plan(g)
        assert after["scan"] is False
        after["poster"].update(templateId=before[g]["poster"]["templateId"], presetId=before[g]["poster"]["presetId"])
        # v2.2.0: an unset MediUX "If missing" follows the design preset too.
        assert after["poster"]["waiting"] == "design" and after["poster"]["waitingPresetId"] == "look"
        after["poster"].update({k: before[g]["poster"][k] for k in ("waiting", "waitingTemplateId", "waitingPresetId")})
        assert after == before[g], g  # nothing else moved


def test_a_library_with_its_own_preset_keeps_it():
    c = setup([hook(1, OLD.format("radarr", "look"))], autoGeneratePresetId="own", autoGenerateTemplateId="uniformlogo")
    assert [x["group_id"] for x in add(c, replacing_ids=[1])["presets_copied"]] == ["gm"]
    assert preset("jf-1", "k") == "own"


def test_kept_older_webhook_changes_nothing():
    c = setup([hook(1, OLD.format("radarr", "look"))])
    d = add(c, replacing_ids=[])
    assert d["covered_by"] and d["presets_copied"] == [] and d["no_preset"] == [], d
    assert preset("jf-1", "k") is None


def test_no_preset_to_copy_is_reported():
    c = setup([hook(1, OLD.format("radarr", "deleted"))])
    d = add(c, replacing_ids=[1])
    assert d["presets_copied"] == [] and d["no_preset"] == ["Movies", "Kids"], d


def test_server_and_mediux_libraries_are_not_reported():
    c = setup([], posterModeDefault="leave_alone")
    assert add(c)["no_preset"] == ["Movies"]


def test_mediux_library_that_makes_posters_from_scans_is_left_as_it_is():
    c = setup([hook(1, OLD.format("radarr", "look"))], posterModeDefault="mediux", autoGenerateEnabled=True)
    assert [x["group_id"] for x in add(c, replacing_ids=[1])["presets_copied"]] == ["gm"]


def test_removing_the_older_webhook_later_copies_too():
    c = setup([hook(1, OLD.format("radarr", "look")),
               hook(2, "http://s:8003/api/webhook/radarr?group_id=gm"), hook(3, "http://s:8003/api/webhook/radarr?group_id=gk")])
    d = c.delete("/api/arr/r1/webhooks/1").json()
    assert d["status"] == "removed" and {x["group_id"] for x in d["presets_copied"]} == {"gm", "gk"}, d
    # Removing a library's own webhook copies nothing.
    assert c.delete("/api/arr/r1/webhooks/2").json()["presets_copied"] == []


def test_removing_the_older_webhook_first_keeps_the_preset():
    c = setup([hook(1, OLD.format("radarr", "look"))])
    d = c.delete("/api/arr/r1/webhooks/1").json()
    assert {x["group_id"] for x in d["presets_copied"]} == {"gm", "gk"}, d
    assert plan("gm")["scan"] is False and plan("gk")["scan"] is False
    d = add(c)
    assert d["no_preset"] == [] and d["presets_copied"] == [], d


def test_another_older_webhook_still_draws_them():
    c = setup([hook(1, OLD.format("radarr", "look")), hook(2, OLD.format("radarr", "own"))])
    assert c.delete("/api/arr/r1/webhooks/1").json()["presets_copied"] == []
    d = c.delete("/api/arr/r1/webhooks/2").json()
    assert {x["preset_id"] for x in d["presets_copied"]} == {"own"} and len(d["presets_copied"]) == 2, d


def test_removing_a_librarys_own_webhook_with_a_preset():
    c = setup([hook(1, OLD.format("radarr", "look") + "&group_id=gk")])
    assert [x["group_id"] for x in c.delete("/api/arr/r1/webhooks/1").json()["presets_copied"]] == ["gk"]
    assert preset("plex-1", "1") is None


def test_removing_the_only_webhook_of_another_radarr_copies_nothing():
    c = setup([])
    NOTES["http://r2"] = [hook(1, OLD.format("radarr", "look"))]
    assert c.delete("/api/arr/r2/webhooks/1").json()["presets_copied"] == []


def test_moved_library_keeps_the_preset_in_its_old_webhook():
    c = setup([hook(1, OLD.format("radarr", "look") + "&group_id=gk")])
    ui = db.get_ui_settings()
    next(g for g in ui["libraryGroups"] if g["id"] == "gk")["arrInstanceId"] = "r2"
    db.save_ui_settings(ui)
    add(c, "r2")
    d = add(c, "r1", prune_moved=True)
    assert d["moved"] and [x["group_id"] for x in d["presets_copied"]] == ["gk"], d
    assert preset("jf-1", "k") == "look"


def test_copy_never_raises():
    orig = db.get_ui_settings
    db.get_ui_settings = lambda: 1 / 0
    try:
        db.save_preset("uniformlogo", "look", "My Look", {})
        assert hook_presets.copy_to(["gm"], [{"preset_id": "look"}]) == []
    finally:
        db.get_ui_settings = orig


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
