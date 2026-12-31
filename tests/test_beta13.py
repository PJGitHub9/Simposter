"""v2.3.0-beta.13: Plex libraries always have a name, and setup offers title card
overlays apart from poster ones."""
import json
from pathlib import Path

import _harness
from _harness import db
from backend import art_plan

ROOT = Path(__file__).resolve().parent.parent
GROUPS = [
    {"id": "g1", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "1", "libraryName": "Films"}]},
    {"id": "g2", "name": "Movies 4K", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "9", "libraryName": "UHD"}]},
    {"id": "g3", "name": "Shows", "mediaType": "tv", "members": [{"serverId": "jf", "libraryId": "2"}, {"serverId": "plex-1", "libraryId": "2"}]},
]


def test_a_plan_names_the_library_it_adds():
    ui = {"plex": {"libraryMappings": [{"id": "1", "title": "Films", "displayName": "Films"}]}, "libraryGroups": GROUPS}
    g = json.loads(json.dumps(GROUPS[1]))
    art_plan.apply(g, ui, art_plan.from_legacy(g, ui))
    new = ui["plex"]["libraryMappings"][1]
    assert (new["id"], new["title"], new["displayName"]) == ("9", "UHD", "Movies 4K"), new


def test_nameless_libraries_are_named_once_and_others_left_alone():
    movies = [{"id": "1", "title": "Films", "displayName": "My films"}, {"id": "9", "autoGeneratePresetId": "x"}, {"id": "77"}]
    with db.get_db() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM settings WHERE key IN ('libraryGroups','plex.libraryMappings','plex.tvShowLibraryMappings')")
        for k, v in (("libraryGroups", GROUPS), ("plex.libraryMappings", movies), ("plex.tvShowLibraryMappings", [{"id": 2, "displayName": ""}])):
            cur.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (k, json.dumps(v)))
        assert db._name_plex_libraries(cur) == 2
        read = lambda k: json.loads(cur.execute("SELECT value FROM settings WHERE key = ?", (k,)).fetchone()[0])
        got = read("plex.libraryMappings")
        assert got[0] == movies[0] and got[2] == movies[2]
        assert got[1] == {"id": "9", "autoGeneratePresetId": "x", "title": "UHD", "displayName": "Movies 4K"}
        assert read("plex.tvShowLibraryMappings") == [{"id": 2, "title": "Shows", "displayName": "Shows"}]
        assert db._name_plex_libraries(cur) == 0
        conn.commit()


def test_title_card_designs_get_overlays_without_season_settings():
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    assert c.post("/api/presets/save", json={"template_id": "titlecard", "preset_id": "tc13", "name": "T", "options": {"overlay_config_ids": ["a"]}}).status_code == 200
    r = c.post("/api/presets/add-overlays", json={"template_id": "titlecard", "preset_id": "tc13", "config_ids": ["a", "b"]})
    assert r.status_code == 200 and r.json() == {"status": "ok", "overlay_config_ids": ["a", "b"], "season_cleared": False}, r.text
    from backend import title_card_overlays
    assert title_card_overlays.preset_lists("tc13")[0] == ["a", "b"]


def test_menus_and_setup_use_them():
    app = (ROOT / "frontend/src/App.vue").read_text()
    assert "plexLibraryName(lib, 'movie'" in app and "plexLibraryName(lib, 'tv'" in app
    step = (ROOT / "frontend/src/components/onboarding/PlanStep.vue").read_text()
    model = (ROOT / "frontend/src/components/onboarding/planModel.ts").read_text()
    # Without include_thumb the list has no title card designs, and a re-run would replace the user's.
    assert "api/presets?include_thumb=1`)).json())?.titlecard" in model
    assert "On posters" in step and "On title cards" in step


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
