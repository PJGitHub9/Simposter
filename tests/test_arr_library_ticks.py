"""v1.9.156: a library's Radarr/Sonarr is ticked on the Radarr/Sonarr card.

- Unticked on every card, a library's arrInstanceId is "none": it uses no
  Radarr/Sonarr (no webhook, no tags), and saving keeps it that way instead of
  filling in the first enabled one.
- The Settings/wizard sync's prune pass removes the webhook of a library that
  now uses none, and the one-library add refuses it.
- Saved links carry over: a library with a link (or none set) keeps resolving
  as before.
- The card has library checkboxes, the webhook dropdowns are gone, and the
  library page shows its Radarr as text with an Edit link.
"""
import _harness
from pathlib import Path
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client

ROOT = Path(__file__).resolve().parents[1]
R1 = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://radarr", "apiKey": "k"}
R2 = {"id": "r2", "type": "radarr", "name": "Radarr 4K", "url": "http://radarr4k", "apiKey": "k"}


def setup(link_a=None, link_b="r2"):
    ui = db.get_ui_settings() or {}
    ui["arrInstances"] = [R1, R2]
    ui["automation"] = {"webhookSecret": "s3"}
    ga = {"id": "gA", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}]}
    if link_a is not None:
        ga["arrInstanceId"] = link_a
    ui["libraryGroups"] = [
        ga,
        {"id": "gB", "name": "Movies (4k)", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L2"}], "arrInstanceId": link_b},
    ]
    db.save_ui_settings(ui)


def _fake_arr(notes):
    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in notes]
        return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]

    def send(method, url, key, path, body=None, timeout=30):
        if method == "DELETE":
            nid = int(path.rsplit("/", 1)[1])
            notes[:] = [n for n in notes if n["id"] != nid]
            return 200, {}
        notes.append({**body, "id": 10 + len(notes)})
        return 201, body
    arr_client.get_instance = lambda i: {"r1": R1, "r2": R2}.get(i)
    arr_client._get, arr_client._send = get, send


def _hook(i, name, query):
    return {"id": i, "name": name, "implementation": "Webhook",
            "fields": [{"name": "url", "value": f"http://simposter:8003/api/webhook/radarr?{query}&secret=s3"}]}


def test_none_means_no_radarr():
    lib = arr_client.library_arr_id
    insts = [R1, R2]
    assert arr_client.ARR_NONE == "none"
    assert lib({"mediaType": "movie", "arrInstanceId": "none"}, insts) == ""
    # Saved links carry over unchanged.
    assert lib({"mediaType": "movie", "arrInstanceId": "r2"}, insts) == "r2"
    assert lib({"mediaType": "movie"}, insts) == "r1"
    assert lib({"mediaType": "movie", "arrInstanceId": None}, insts) == "r1"


def test_save_keeps_none_and_fills_the_rest():
    setup(link_a="none")
    from backend.main import app
    c = TestClient(app)
    ui = c.get("/api/ui-settings").json()
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    saved = {g["id"]: g.get("arrInstanceId") for g in db.get_ui_settings()["libraryGroups"]}
    assert saved == {"gA": "none", "gB": "r2"}, saved
    # A link to a Radarr that's gone still falls back to the first enabled one.
    setup(link_a="gone")
    ui = c.get("/api/ui-settings").json()
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    saved = {g["id"]: g.get("arrInstanceId") for g in db.get_ui_settings()["libraryGroups"]}
    assert saved == {"gA": "r1", "gB": "r2"}, saved


def test_unticked_library_loses_its_webhook():
    setup(link_a="none")
    notes = [_hook(1, "Simposter (Movies)", "group_id=gA")]
    _fake_arr(notes)
    from backend.main import app
    c = TestClient(app)
    # r1 serves nothing now: the sync's first pass answers "none" ...
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003", "sync_only": True, "group_ids": ["gA"]}).json()
    assert r["status"] == "none" and r["created"] == [], r
    # ... and the prune pass takes the unticked library's webhook off.
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003", "sync_only": True,
                                            "prune_moved": True, "group_ids": ["gA"]}).json()
    assert r["moved"] == ["Simposter (Movies)"], r
    assert notes == []
    # The one-library add refuses a library that uses none.
    res = c.post("/api/arr/r1/webhooks", json={"simposter_url": "http://simposter:8003", "group_id": "gA"})
    assert res.status_code == 400 and "uses no Radarr" in res.json()["detail"], res.text


def test_ticked_library_moves_and_keeps_others():
    # Movies ticked on Radarr 4K: r2 adds its webhook, r1's goes in the prune pass.
    setup(link_a="r2")
    notes = [_hook(1, "Simposter (Movies)", "group_id=gA")]
    _fake_arr(notes)
    from backend.main import app
    c = TestClient(app)
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003", "prune_moved": True}).json()
    assert r["moved"] == ["Simposter (Movies)"], r
    notes[:] = []
    r = c.post("/api/arr/r2/webhook", json={"simposter_url": "http://simposter:8003"}).json()
    assert sorted(r["created"]) == ["Simposter (Movies (4k))", "Simposter (Movies)"], r


def test_settings_card_and_library_page():
    card = (ROOT / "frontend/src/components/settings/ArrInstancesSection.vue").read_text()
    assert "arrLibraryRows(" in card and 'type="checkbox" :checked="row.on"' in card
    assert "setLibrary(" in card and "arr-card-" in card
    hooks = (ROOT / "frontend/src/components/settings/ArrWebhooks.vue").read_text()
    assert "<select" not in hooks and "Each {{ type" not in hooks and "__each__" not in hooks
    page = (ROOT / "frontend/src/components/settings/LibraryGroupCard.vue").read_text()
    # v2.3.0-beta.6: the group picks its Radarr/Sonarr too, through the same link.
    arr = page[page.index(':title="`2. ${arrLabel}`"'):]
    arr = arr[:arr.index("</SettingsCard>")]
    assert "setArr(" in arr and "ARR_NONE" in arr and "editArr" in arr
    svc = (ROOT / "frontend/src/services/arrWebhook.ts").read_text()
    assert "export const ARR_NONE = 'none'" in svc and "if (group.arrInstanceId === ARR_NONE) return ''" in svc
    wiz = (ROOT / "frontend/src/components/onboarding/GroupRulesStep.vue").read_text()
    assert "<select v-model=\"local[g.id]!.link\"" not in wiz
    step = (ROOT / "frontend/src/components/onboarding/ArrStep.vue").read_text()
    assert "rowsFor(inst)" in step and "links," in step


if __name__ == "__main__":
    _harness.run([test_none_means_no_radarr, test_save_keeps_none_and_fills_the_rest,
                  test_unticked_library_loses_its_webhook, test_ticked_library_moves_and_keeps_others,
                  test_settings_card_and_library_page])
