"""v2.3.0-beta.11: Home's new rows, the menu split, no Library tools menu, plain errors."""
import re
from pathlib import Path

import requests
import _harness
from _harness import db
from backend import arr_client
from backend.api import home

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
UI = {"libraryGroups": [
    {"id": "a", "name": "Films", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "1"}]},
    {"id": "b", "name": "Films 4K", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "2"}]},
    {"id": "c", "name": "Empty", "mediaType": "tv", "members": [{"serverId": "plex-1", "libraryId": "3"}]}]}


def read(p):
    return (SRC / p).read_text()


def add(key, lib, tmdb, at):
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id, added_at, poster_url, art_url) "
                     "VALUES (?,?,?,?,?,?,?,?)", (key, f"T{tmdb}", tmdb, lib, "plex-1", at,
                                                  f"/api/movie/{key}/poster?raw=1&v=1", f"/api/backdrop/{key}?v=1"))


def test_new_titles_newest_first_and_once():
    db.save_ui_settings(UI)
    for i in range(6):
        add(f"m{i}", "1", i + 1, 100 + i)
    add("k1", "2", 1, 500)      # the 4K copy of T1, added later
    add("old", "1", 99, None)   # no date: not "new"
    r = home.api_home(since=None)
    assert [a["title"] for a in r["added"]] == ["T1", "T6", "T5", "T4", "T3", "T2"]
    assert r["added"][0]["library"] == "Films 4K" and r["added"][0]["poster"].endswith("&thumb=1")
    libs = {x["name"]: x for x in r["stats"]["libraries"]}
    assert len(libs["Films"]["posters"]) == home.LIBRARY_POSTERS and libs["Empty"]["posters"] == []


def test_a_send_brings_its_backdrop():
    add("b1", "1", 7, 1)
    db.record_poster_history("b1", "1", "T7", 2020, "uniformlogo", "p", "sent_to_plex", source="manual", server_id="plex-1")
    assert home.api_home(since=None)["recent"][0]["backdrop"] == "/api/backdrop/b1?v=1"


def test_unreachable_arr_is_plain():
    raw = requests.ConnectionError("HTTPConnectionPool(host='x', port=1): Max retries exceeded")
    msg = arr_client._why_unreachable("http://radarr:7878", raw)
    assert "Is it running" in msg and "Pool" not in msg
    assert "in time" in arr_client._why_unreachable("http://radarr:7878", requests.ConnectTimeout("x"))


def test_every_library_page_is_a_tab():
    app = read("App.vue")
    for route in ("boxsets", "overlay-refresh", "media-mirror", "poster-import", "local-assets"):
        assert f"lt(`${{p}}{route}`" in app, route
    assert "'Batch Edit')" in app and "tab('backup'" in app
    assert "openMore?.label" in read("components/layout/SectionTabs.vue")   # beta.14: rarer ones under More, which names the open one


def test_menu_and_old_addresses():
    app, router = read("App.vue"), read("router.ts")
    for label in ("'Designs'", "'Overlays'", "'History'"):
        assert f"label: {label}, icon" in app
    for old in ("/designs/designs", "/designs/overlays", "/activity", "/templates", "/presets"):
        assert f"'{old}'" in router, old
    assert "to.query.kind" in router


def test_things_that_move_can_be_stopped():
    assert "uiAnimations" in read("composables/useMotion.ts") and "prefers-reduced-motion" in read("composables/useMotion.ts")
    assert "Stop sliding" in read("views/HomeView.vue")
    for f in ("components/home/SlideRow.vue", "components/home/HomeSpotlight.vue"):
        assert "moving" in read(f) and "focusin" in read(f), f


def test_media_mirror_copies_what_is_on_the_screen():
    m = read("views/MediaMirrorView.vue")
    run = m[m.index("async function runNow"):]
    assert run.index("await saveConfig()") < run.index("/api/media-mirror/run")
    card = read("components/settings/LibraryGroupCard.vue")
    assert card.index("group-status-name\">Media Mirror") < card.index("data-setting=\"Library advanced settings\"")


def test_storage_ends_with_the_sizes():
    s = read("views/system/SystemStorageView.vue")
    assert s.index("<CleanupTab class") < s.index("What takes up space")



def test_the_apps_own_pages_are_at_the_bottom_of_the_menu():
    app = read("App.vue")
    for key in ("settings", "system", "logs", "help"):
        line = next(x for x in app.splitlines() if f"key: '{key}', label:" in x)
        assert "bottom: true" in line, key
    assert "margin-top: auto" in read("components/layout/Sidebar.vue")


def test_settings_say_what_is_set_up_and_groups_hide_nothing():
    page, table = read("views/SettingsView.vue"), read("components/settings/LibraryGroupsTable.vue")
    assert "Add a TMDb key" in page and '<SettingsSection id="security"' in page
    # What isn't sent still has a button on the card.
    assert 'v-for="a in unset(g)"' in table and "+ Tag rule" in table


def test_batch_edit_says_it_is_one_time():
    for f in ("views/BatchEditView.vue", "views/TvBatchEditView.vue"):
        assert "One time:" in read(f) and "<b>Set plan</b>" in read(f), f


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
