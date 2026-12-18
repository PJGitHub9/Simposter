"""v1.9.141: per-library Radarr/Sonarr webhooks next to older ones.

- An older webhook with no library and a per-library one never both draw a title.
- A library group named by ?group=<name> (the Automation URL maker's older
  form) or by a Plex library id gets that group's cooldown scope.
- A per-library webhook for a title another library already holds stops at once.
- Unlinked libraries belong to the first Radarr/Sonarr of their kind, and to
  any that nothing is linked to.
- The wizard's prune_moved removes a webhook for a library now linked to
  another Radarr, and a ?group=<name> webhook counts as that library's.
"""
import _harness
from _harness import db
from fastapi.testclient import TestClient
from backend import arr_client
from backend.api import webhook_helpers as wh
from backend.api import arr as arr_api

R1 = {"id": "r1", "type": "radarr", "name": "Radarr", "url": "http://radarr", "apiKey": "k"}
R2 = {"id": "r2", "type": "radarr", "name": "Radarr 4K", "url": "http://radarr4k", "apiKey": "k"}
R3 = {"id": "r3", "type": "radarr", "name": "Radarr 3", "url": "http://radarr3", "apiKey": "k"}


def setup():
    ui = db.get_ui_settings() or {}
    ui["arrInstances"] = [R1, R2, R3]
    ui["automation"] = {"webhookSecret": "s3"}
    ui["libraryGroups"] = [
        {"id": "gA", "name": "Movies A", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}]},
        {"id": "gB", "name": "Movies B", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L2"}], "arrInstanceId": "r2"},
        {"id": "gC", "name": "Movies C", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "7"}], "arrInstanceId": "r1"},
        {"id": "gT", "name": "TV", "mediaType": "tv", "members": [{"serverId": "jellyfin-1", "libraryId": "L9"}]},
    ]
    db.save_ui_settings(ui)
    wh._webhook_cooldowns.clear()


def test_older_and_per_library_hooks_never_both_draw():
    setup()
    # Per-library first: the older webhook is skipped (and waits, v1.9.142).
    assert wh._check_scoped_cooldown("radarr", "gA", "5", "movie") == ""
    assert wh._check_scoped_cooldown("radarr", "", "5", "movie") == "library"
    # Another library still gets its own.
    assert wh._check_scoped_cooldown("radarr", "gB", "5", "movie") == ""
    assert wh._check_scoped_cooldown("radarr", "gA", "5", "movie") == "self"
    # Older webhook first: every library's is skipped.
    assert wh._check_scoped_cooldown("radarr", "", "6", "movie") == ""
    assert wh._check_scoped_cooldown("radarr", "gA", "6", "movie") == "self"
    assert wh._check_scoped_cooldown("radarr", "gB", "6", "movie") == "self"
    assert wh._check_scoped_cooldown("radarr", "", "6", "movie") == "self"
    # Sonarr keys keep their seasons.
    assert wh._check_scoped_cooldown("sonarr", "gT", "9:1", "tv") == ""
    assert wh._check_scoped_cooldown("sonarr", "gT", "9:2", "tv") == ""
    assert wh._check_scoped_cooldown("sonarr", "", "9:1", "tv") == "library"


def test_older_webhook_runs_only_when_every_library_misses():
    setup()
    wh._deferred_older.clear(); wh._scoped_runs.clear()
    ran = []
    # Two library webhooks took the title, then the older one was held.
    wh.scoped_started("radarr::5"); wh.scoped_started("radarr::5")
    assert wh.defer_older("radarr", "5", lambda **kw: ran.append(kw), {"tmdb_id": 5}) == "held"
    wh.scoped_finished("radarr::5", False)
    assert ran == []                                   # one still running
    wh.scoped_finished("radarr::5", False)
    assert ran == [{"tmdb_id": 5}]                     # both missed: runs, once
    wh.scoped_finished("radarr::5", False)
    assert len(ran) == 1
    # One finds it: the held one is dropped (no second drawing).
    wh.scoped_started("radarr::6"); wh.scoped_started("radarr::6")
    wh.defer_older("radarr", "6", lambda **kw: ran.append(kw), {"tmdb_id": 6})
    wh.scoped_finished("radarr::6", False)
    wh.scoped_finished("radarr::6", True)
    assert len(ran) == 1
    # The older one arrives after they're all done.
    assert wh.defer_older("radarr", "6", lambda **kw: ran.append(kw), {}) == "drop"
    wh.scoped_started("radarr::7"); wh.scoped_finished("radarr::7", False)
    assert wh.defer_older("radarr", "7", lambda **kw: ran.append(kw), {}) == "run"
    # run_tracked: a quiet miss inside counts as a miss, anything else as found.
    wh.scoped_started("radarr::8")
    wh.defer_older("radarr", "8", lambda **kw: ran.append("older8"), {})
    wh.run_tracked(lambda: wh.note_quiet_miss("radarr::8"), "radarr::8", {})
    assert ran[-1] == "older8"
    wh.scoped_started("radarr::9")
    wh.defer_older("radarr", "9", lambda **kw: ran.append("older9"), {})
    wh.run_tracked(lambda: None, "radarr::9", {})
    assert "older9" not in ran


def test_library_in_no_group():
    setup()
    assert wh._library_in_no_group("movie", "99") is True
    assert wh._library_in_no_group("movie", "7") is False
    assert wh._library_in_no_group("movie", "") is False


def test_cooldown_scope_by_name_and_library_id():
    setup()
    assert wh._cooldown_scope("movie", "gA") == "gA"
    assert wh._cooldown_scope("movie", None, "movies b") == "gB"
    assert wh._cooldown_scope("movie", None, None, "7") == "gC"
    assert wh._cooldown_scope("movie", None, "Nope") == ""  # renamed/removed: as an older webhook
    assert wh._cooldown_scope("movie") == ""


def test_title_held_by_another_library_stops_at_once():
    setup()
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES ('a', 'X', 5, 'L2', 'jellyfin-1')")
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES ('b', 'Y', 8, 'L1', 'jellyfin-1')")
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES ('c', 'Y', 8, 'L2', 'jellyfin-1')")
    assert wh._held_by_other_library("movie", "gA", 5) == "Movies B"
    assert wh._held_by_other_library("movie", "gB", 5) is None
    assert wh._held_by_other_library("movie", "gA", 8) is None  # in both
    assert wh._held_by_other_library("movie", "gA", 6) is None  # a new import
    assert wh._held_by_other_library("movie", "", 5) is None    # older webhook
    assert wh._other_library_groups("movie", "gA") == 2
    assert wh._other_library_groups("movie", "") == 0


def test_target_groups():
    setup()
    ui = db.get_ui_settings()
    ids = lambda inst: sorted(str(g["id"]) for g in arr_api._target_groups(inst, ui, None))
    assert ids(R1) == ["gA", "gC"]   # first Radarr: its own + the unlinked one
    assert ids(R2) == ["gB"]
    assert ids(R3) == []             # not the first Radarr: unlinked ones aren't its (v1.9.142)
    assert ids({"id": "s1", "type": "sonarr"}) == []   # no Sonarr in Settings: no library uses it


def _fake_arr(notes, calls):
    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in notes]
        return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]

    def send(method, url, key, path, body=None, timeout=30):
        calls.append((method, path, body))
        if method == "DELETE":
            nid = int(path.rsplit("/", 1)[1])
            notes[:] = [n for n in notes if n["id"] != nid]
            return 200, {}
        notes.append({**body, "id": 10 + len(notes)})
        return 201, body
    arr_client.get_instance = lambda i: {"r1": R1, "r2": R2, "r3": R3}.get(i)
    arr_client._get, arr_client._send = get, send


def _hook(i, name, query):
    return {"id": i, "name": name, "implementation": "Webhook",
            "fields": [{"name": "url", "value": f"http://simposter:8003/api/webhook/radarr?{query}&secret=s3"}]}


def test_library_id_hooks_and_filtered_status():
    setup()
    notes = [_hook(1, "Simposter lib7", "library_id=7"), _hook(2, "Simposter (Movies A)", "group_id=gA"),
             _hook(3, "Simposter gone", "library_id=99")]
    _fake_arr(notes, [])
    from backend.main import app
    c = TestClient(app)
    st = c.get("/api/arr/r1/webhook").json()
    assert st["status"] == "exists", st                      # ?library_id=7 is Movies C's
    assert [o["id"] for o in st["older"]] == [3], st         # no library holds 99
    st = c.get("/api/arr/r1/webhook?group_ids=gA").json()
    assert [o["id"] for o in st["older"]] == [3], st         # Movies C's isn't older here either
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003"}).json()
    assert r["created"] == [] and sorted(r["exists"]) == ["Simposter (Movies A)", "Simposter lib7"], r


def test_prune_on_a_radarr_left_with_no_library():
    setup()
    from backend import database as db
    ui = db.get_ui_settings()
    for g in ui["libraryGroups"]:
        if g["id"] == "gB":
            g["arrInstanceId"] = "r1"
    db.save_ui_settings(ui)
    notes = [_hook(1, "Simposter (Movies B)", "group_id=gB")]
    _fake_arr(notes, [])
    from backend.main import app
    c = TestClient(app)
    assert c.post("/api/arr/r2/webhook", json={"simposter_url": "http://simposter:8003"}).status_code == 400
    r = c.post("/api/arr/r2/webhook", json={"simposter_url": "http://simposter:8003", "prune_moved": True}).json()
    assert r["status"] == "none" and r["moved"] == ["Simposter (Movies B)"], r
    assert notes == []


def test_not_linked_again_and_sync_only():
    setup()
    # gA isn't linked: the first Radarr (r1) serves it, so r2's old gA hook goes.
    notes = [_hook(1, "Simposter (Movies A)", "group_id=gA"), _hook(2, "Simposter (Movies B)", "group_id=gB")]
    _fake_arr(notes, [])
    from backend.main import app
    c = TestClient(app)
    r = c.post("/api/arr/r2/webhook", json={"simposter_url": "http://simposter:8003", "prune_moved": True}).json()
    assert r["moved"] == ["Simposter (Movies A)"], r
    # r3 serves nothing: sync_only answers "none", a plain add explains why.
    assert c.post("/api/arr/r3/webhook", json={"simposter_url": "http://s:8003", "sync_only": True}).json()["status"] == "none"
    d = c.post("/api/arr/r3/webhook", json={"simposter_url": "http://s:8003"}).json()["detail"]
    assert "No movie library uses this Radarr" in d, d


def test_disabled_first_radarr():
    setup()
    from backend import database as db
    ui = db.get_ui_settings()
    ui["arrInstances"] = [{**R1, "enabled": False}, R2, R3]
    ids = lambda inst: sorted(str(g["id"]) for g in arr_api._target_groups(inst, ui, None))
    assert ids(R2) == ["gA", "gB"]   # first enabled Radarr takes the unlinked gA


def test_prune_moved_and_group_name_hook():
    setup()
    notes = [
        {"id": 1, "name": "Simposter (Movies B)", "implementation": "Webhook",
         "fields": [{"name": "url", "value": "http://simposter:8003/api/webhook/radarr?group_id=gB&secret=s3"}]},
        {"id": 2, "name": "Simposter A by name", "implementation": "Webhook",
         "fields": [{"name": "url", "value": "http://simposter:8003/api/webhook/radarr?group=Movies%20A&secret=s3"}]},
        {"id": 3, "name": "Simposter", "implementation": "Webhook",
         "fields": [{"name": "url", "value": "http://simposter:8003/api/webhook/radarr/uniformlogo/old?secret=s3"}]},
    ]
    calls = []
    arr_client.get_instance = lambda i: {"r1": R1, "r2": R2, "r3": R3}.get(i)

    def get(url, key, path, timeout):
        if path == "/api/v3/notification":
            return [dict(n) for n in notes]
        return [{"implementation": "Webhook", "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 2}]}]

    def send(method, url, key, path, body=None, timeout=30):
        calls.append((method, path, body))
        if method == "DELETE":
            nid = int(path.rsplit("/", 1)[1])
            notes[:] = [n for n in notes if n["id"] != nid]
            return 200, {}
        notes.append({**body, "id": 10 + len(notes)})
        return 201, body
    arr_client._get, arr_client._send = get, send
    from backend.main import app
    c = TestClient(app)
    st = c.get("/api/arr/r1/webhook").json()
    libs = {x["id"]: x["has_hook"] for x in st["libraries"]}
    assert libs == {"gA": True, "gC": False}, st
    assert sorted(o["id"] for o in st["older"]) == [1, 3], st  # gB is Radarr 4K's now; 3 has no library
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://simposter:8003", "prune_moved": True}).json()
    assert r["created"] == ["Simposter (Movies C)"] and r["exists"] == ["Simposter A by name"], r
    assert r["moved"] == ["Simposter (Movies B)"], r
    assert [o["id"] for o in r["older"]] == [3], r
    assert not any(n["id"] == 1 for n in notes)
    assert c.get("/api/arr/r1/webhook").json()["status"] == "exists"


def test_new_event_and_late_library_webhook():
    """v1.9.144: an earlier event's find doesn't drop a later older webhook,
    and a library webhook arriving after the older one ran is skipped."""
    setup()
    wh._deferred_older.clear(); wh._scoped_runs.clear()
    ran = []
    wh.scoped_started("radarr::11"); wh.scoped_finished("radarr::11", True)
    # Later event: every library webhook misses, the older one still runs.
    wh.scoped_started("radarr::11")
    wh.defer_older("radarr", "11", lambda **kw: ran.append("older11"), {})
    wh.scoped_finished("radarr::11", False)
    assert ran == ["older11"]
    # The older one ran: a library webhook arriving now is skipped.
    assert wh._check_scoped_cooldown("radarr", "gB", "11", "movie") == "self"
    # Older one queued after every library missed: same.
    wh.scoped_started("radarr::12"); wh.scoped_finished("radarr::12", False)
    assert wh.defer_older("radarr", "12", lambda **kw: None, {}) == "run"
    assert wh._check_scoped_cooldown("radarr", "gB", "12", "movie") == "self"


def test_older_webhook_also_searches_jellyfin_libraries():
    """v1.9.144: with Plex set up, a webhook with no library searches Plex
    first, then the library groups' Jellyfin/Emby libraries."""
    setup()
    from backend.api import webhook_lookup as wl
    from backend.config import settings
    old = (settings.PLEX_URL, settings.PLEX_TOKEN)
    settings.PLEX_URL, settings.PLEX_TOKEN = "http://plex", "t"
    try:
        kind, sid, lid, cands = wl._resolve_webhook_target(None, None, "movie")
        assert (kind, sid, lid) == ("plex", "plex-1", None), (kind, sid, lid)
        assert ("jellyfin-1", "L1") in (cands or []) and ("jellyfin-1", "L2") in cands, cands
        # A Plex library id still searches that library only.
        assert wl._resolve_webhook_target(None, "7", "movie")[3] is None
    finally:
        settings.PLEX_URL, settings.PLEX_TOKEN = old


def test_one_arr_per_library():
    """v1.9.145: a library uses exactly one Radarr/Sonarr: its link, else the
    first enabled one, and saving settings writes that link in."""
    setup()
    lib = arr_client.library_arr_id
    insts = [dict(R1, enabled=False), R2, R3]
    assert lib({"mediaType": "movie"}, insts) == "r2"                       # first enabled
    assert lib({"mediaType": "movie", "arrInstanceId": "r1"}, insts) == "r1"  # its link, even switched off
    assert lib({"mediaType": "movie", "arrInstanceId": "gone"}, insts) == "r2"
    assert lib({"mediaType": "tv"}, insts) == ""
    from backend.main import app
    c = TestClient(app)
    ui = c.get("/api/ui-settings").json()
    assert c.post("/api/ui-settings", json=ui).status_code == 200
    saved = {g["id"]: g.get("arrInstanceId") for g in db.get_ui_settings()["libraryGroups"]}
    assert saved == {"gA": "r1", "gB": "r2", "gC": "r1", "gT": None}, saved
    # v1.9.146: a library's webhook can only go in the one it uses.
    r = c.post("/api/arr/r3/webhooks", json={"simposter_url": "http://simposter:8003", "group_id": "gB"})
    assert r.status_code == 400 and "uses Radarr 4K" in r.json()["detail"], r.text


def test_sync_never_beside_older_and_moves_address():
    """v1.9.148: a sync adds no library webhook beside an older one for every
    library unless that one is being replaced; group_ids only touches
    libraries that use this Radarr; update_address repoints library webhooks."""
    setup()
    notes = [_hook(1, "Simposter", "x=1"), _hook(2, "Simposter (Movies A)", "group_id=gA")]
    calls = []
    _fake_arr(notes, calls)
    base_send = arr_client._send

    def send(method, url, key, path, body=None, timeout=30):
        if method == "PUT":
            nid = int(path.rsplit("/", 1)[1])
            notes[:] = [dict(body, id=nid) if n["id"] == nid else n for n in notes]
            calls.append((method, path, body))
            return 202, body
        return base_send(method, url, key, path, body, timeout)
    arr_client._send = send
    from backend.main import app
    c = TestClient(app)
    url = "http://simposter:8003"
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": url, "sync_only": True, "replacing_ids": []}).json()
    assert r["status"] == "covered" and r["covered_by"] == ["Simposter"] and r["created"] == [], r
    assert len(notes) == 2
    # Being replaced (ticked in the wizard): the library webhooks go in.
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": url, "sync_only": True, "replacing_ids": [1]}).json()
    assert r["created"] == ["Simposter (Movies C)"] and r["covered_by"] == [], r
    # group_ids: only libraries this Radarr serves (gB uses Radarr 4K).
    notes[:] = [n for n in notes if n["id"] != 1]
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": url, "sync_only": True, "group_ids": ["gB"], "replacing_ids": []}).json()
    assert r["status"] == "none" and r["created"] == [], r
    # update_address: the library webhooks point at the new address, secret kept.
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://new:9000/", "sync_only": True,
                                             "replacing_ids": [], "update_address": True}).json()
    assert sorted(r["updated"]) == ["Simposter (Movies A)", "Simposter (Movies C)"], r
    hooks = arr_client.list_webhooks(R1)["webhooks"]
    assert {h["address"] for h in hooks} == {"http://new:9000"}, hooks
    assert all("secret=s3" in n["fields"][0]["value"] for n in notes), notes
    r = c.post("/api/arr/r1/webhook", json={"simposter_url": "http://new:9000", "sync_only": True, "update_address": True}).json()
    assert r["updated"] == [], r


if __name__ == "__main__":
    _harness.run([test_older_and_per_library_hooks_never_both_draw, test_cooldown_scope_by_name_and_library_id,
                  test_title_held_by_another_library_stops_at_once, test_target_groups,
                  test_older_webhook_runs_only_when_every_library_misses, test_library_in_no_group,
                  test_not_linked_again_and_sync_only, test_disabled_first_radarr, test_library_id_hooks_and_filtered_status,
                  test_prune_on_a_radarr_left_with_no_library,
                  test_prune_moved_and_group_name_hook, test_new_event_and_late_library_webhook,
                  test_older_webhook_also_searches_jellyfin_libraries, test_one_arr_per_library,
                  test_sync_never_beside_older_and_moves_address])
