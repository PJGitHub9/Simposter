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


def test_older_webhook_runs_when_the_library_misses():
    setup()
    ran = []
    wh.defer_older("radarr", "5", lambda **kw: ran.append(kw), {"tmdb_id": 5})
    assert wh.run_deferred_older("radarr::6") is False and not ran
    assert wh.run_deferred_older("radarr::5") is True and ran == [{"tmdb_id": 5}]
    assert wh.run_deferred_older("radarr::5") is False  # only once
    assert wh.run_deferred_older("") is False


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
    assert ids({"id": "s1", "type": "sonarr"}) == ["gT"]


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


if __name__ == "__main__":
    _harness.run([test_older_and_per_library_hooks_never_both_draw, test_cooldown_scope_by_name_and_library_id,
                  test_title_held_by_another_library_stops_at_once, test_target_groups,
                  test_older_webhook_runs_when_the_library_misses, test_library_id_hooks_and_filtered_status,
                  test_prune_on_a_radarr_left_with_no_library,
                  test_prune_moved_and_group_name_hook])
