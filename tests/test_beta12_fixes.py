"""v2.2.0-beta.12: the bugs found by running the app on four set-ups (Plex +
Jellyfin + Silo, Jellyfin only, Plex only, Silo only)."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _harness
from _harness import db

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"

SHOW_XML = '<MediaContainer><Directory ratingKey="77"><Guid id="tvdb://433637"/></Directory></MediaContainer>'
TWO_IDS = ('<MediaContainer><Video ratingKey="5"><Guid id="imdb://tt0000005"/>'
           '<Guid id="tmdb://111"/><Guid id="tmdb://222"/></Video></MediaContainer>')


def _show(tmdb=None):
    with db.get_db() as conn:
        conn.execute("INSERT INTO tv_cache (rating_key, title, library_id, tmdb_id, tvdb_id, server_id) "
                     "VALUES ('77', 'A Show', '2', ?, 433637, 'plex-1')", (tmdb,))


def test_opening_a_tvdb_only_plex_show_keeps_its_tmdb_id():
    from backend.api import tv_shows
    _show(224377)
    reply = SimpleNamespace(text=SHOW_XML, status_code=200, raise_for_status=lambda: None)
    with mock.patch.object(tv_shows.plex_session, "get", return_value=reply):
        assert tv_shows.api_tv_show_tmdb("77") == {"tmdb_id": 224377, "tvdb_id": 433637}
    assert db.get_ids_for_rating_key("77")[0] == 224377
    with mock.patch.object(tv_shows.plex_session, "get", side_effect=RuntimeError("Plex is off")):
        assert tv_shows.api_tv_show_tmdb("77")["tmdb_id"] == 224377


def test_opening_a_tvdb_only_plex_show_asks_tmdb_when_nothing_is_stored():
    from backend import tmdb_client
    from backend.api import tv_shows
    _show(None)
    reply = SimpleNamespace(text=SHOW_XML, status_code=200, raise_for_status=lambda: None)
    with mock.patch.object(tv_shows.plex_session, "get", return_value=reply), \
            mock.patch.object(tmdb_client, "find_tmdb_tv_id_by_tvdb", return_value=224377):
        assert tv_shows.api_tv_show_tmdb("77")["tmdb_id"] == 224377
    assert db.get_ids_for_rating_key("77")[0] == 224377


def test_a_tmdb_id_guessed_without_tmdb_is_checked_again():
    from backend import config, tmdb_client
    config._TMDB_PICKS.clear()
    find = mock.Mock(return_value=[222])
    with mock.patch.object(tmdb_client, "find_tmdb_ids_by_imdb", find):
        with mock.patch.object(config.settings, "TMDB_API_KEY", ""):
            assert config.extract_tmdb_id_from_metadata(TWO_IDS) == 111
        assert not find.called
        with mock.patch.object(config.settings, "TMDB_API_KEY", "k"):
            find.side_effect = RuntimeError("TMDb unreachable")
            assert config.extract_tmdb_id_from_metadata(TWO_IDS) == 111
            find.side_effect = None
            assert config.extract_tmdb_id_from_metadata(TWO_IDS) == 222
            calls = find.call_count
            assert config.extract_tmdb_id_from_metadata(TWO_IDS) == 222
            assert find.call_count == calls, "a checked pick is remembered"
    config._TMDB_PICKS.clear()


def _seasons_run(outcomes):
    """_render_all_tv_seasons with one season per outcome ("ok" or an error)."""
    from backend.api import batch_tv
    choice = SimpleNamespace(poster={"url": "p"}, poster_url="p", logo_url=None, options={}, template_id="t",
                             preset_id="x", poster_fallback_action="continue", poster_fallback_template=None,
                             poster_fallback_preset=None, logo_mode="none", logo_fallback_used=False,
                             logo_fallback_template=None, logo_fallback_preset=None, skip_status=None)

    def render(key, *a, **k):
        if outcomes[int(key)] != "ok":
            raise RuntimeError(outcomes[int(key)])
        return {"rating_key": key, "status": "ok"}

    req = SimpleNamespace(library_id="2", white_logo_fallback=None, skip_existing_seasons=False,
                          template_id="t", preset_id="x", send_to_plex=False, targets=[], save_locally=True)
    seasons = [{"key": str(i), "title": f"Season {i}", "index": i} for i in range(len(outcomes))]
    with mock.patch.object(batch_tv, "_list_show_seasons", return_value=seasons), \
            mock.patch.object(batch_tv, "fetch_tv_series_images", return_value={}), \
            mock.patch.object(batch_tv, "select_tv_season_assets", return_value=choice), \
            mock.patch.object(batch_tv, "_render_and_save_poster", side_effect=render):
        return batch_tv._render_all_tv_seasons(
            "77", 1, 2, {"name": "A Show"}, "t", "x", {}, "all", "first", "none", "use_next", "en", req,
            "all", None, include_series=False)


def test_a_show_whose_posters_all_failed_is_a_failure():
    out = _seasons_run(["no disk", "no disk"])
    assert out["status"] == "error" and out["error"] == "no disk" and out["seasons_failed"] == 2
    out = _seasons_run(["ok", "no disk"])
    assert out["status"] == "ok" and out["seasons_failed"] == 1
    out = _seasons_run(["ok", "ok"])
    assert out["status"] == "ok" and "seasons_failed" not in out


def test_saving_without_a_library_uses_the_titles_own():
    from PIL import Image
    from backend.api import save
    from backend.schemas import SaveRequest
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, library_id, server_id) "
                     "VALUES ('m1', 'A Movie', 'lib9', 'silo-1')")
    out = Path(_harness.TMP) / "saved" / "poster.jpg"
    seen = []
    req = SaveRequest(template_id="uniformlogo", background_url="http://x/bg.jpg", options={},
                      movie_title="A Movie", movie_year=2020, rating_key="m1")
    with mock.patch.object(save, "render_poster_image", return_value=Image.new("RGB", (20, 30))), \
            mock.patch.object(save, "get_media_folder_name", return_value=None), \
            mock.patch.object(save, "resolve_library_label", side_effect=lambda i: seen.append(i) or "Movies"), \
            mock.patch.object(save, "resolve_save_path", return_value=out):
        save.api_save(req)
    assert seen == ["lib9"]
    with db.get_db() as conn:
        row = conn.execute("SELECT action, library_id, server_id, title FROM poster_history").fetchone()
    assert tuple(row) == ("saved_local", "lib9", "silo-1", "A Movie")


def _node(script: str):
    node = shutil.which("node")
    if not node:
        return None
    ver = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")
    if (int(ver[0]), int(ver[1])) < (22, 6):
        return None
    r = subprocess.run([node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_run_message_and_ticks_count_failed_seasons():
    mod = json.dumps((SRC / "services/batchEdit.ts").as_uri())
    out = _node(f"""
import {{ batchOutcome, failedKeysToKeep }} from {mod}
const ok = {{rating_key: 'a', status: 'ok'}}, bad = {{rating_key: 'b', status: 'error'}}
const part = {{rating_key: 'c', status: 'ok', results: [{{status: 'ok'}}, {{status: 'error'}}]}}
console.log(JSON.stringify({{
  kinds: [[ok], [ok, bad], [bad], [part], [ok, part], []].map(r => batchOutcome(r).kind),
  keep: failedKeysToKeep([ok, bad, part], ['a', 'b', 'c']),
}}))""")
    if out is None:
        print("  (skipped the logic check: needs Node 22.6+)")
        return
    assert out == {"kinds": ["success", "info", "error", "error", "info", "info"], "keep": ["b", "c"]}, out


def test_extra_art_follows_the_servers():
    mod = json.dumps((SRC / "services/thumbTargets.ts").as_uri())
    out = _node(f"""
import {{ extraArtFor, libraryServerIds }} from {mod}
const servers = [{{id: 'jellyfin-1', type: 'jellyfin'}}, {{id: 'silo-1', type: 'silo'}}, {{id: 'silo-2', type: 'silo', thumbArtAsBackdrop: true}}]
const groups = [{{members: [{{serverId: 'plex-1', libraryId: '1'}}, {{serverId: 'jellyfin-1', libraryId: 'x'}}]}}]
console.log(JSON.stringify({{
  art: [['plex-1'], ['jellyfin-1'], ['silo-1'], ['silo-2'], ['plex-1', 'jellyfin-1']].map(i => Object.values(extraArtFor(i, servers))),
  ids: [libraryServerIds(groups, 'jellyfin-1', 'x'), libraryServerIds(groups, 'silo-1', '3')],
}}))""")
    if out is None:
        print("  (skipped the logic check: needs Node 22.6+)")
        return
    assert out["art"] == [[True, False], [False, True], [False, False], [False, True], [True, True]], out
    assert out["ids"] == [["plex-1", "jellyfin-1"], ["silo-1"]], out


def test_editors_name_the_server_library_and_batch_logo():
    movie = (SRC / "components/editor/EditorPane.vue").read_text()
    tv = (SRC / "components/editor/TvShowEditorPane.vue").read_text()
    assert "selectedPreset.value, libraryId)" in movie, "Save to disk names the library"
    i = tv.index("const posterUrlForRatingKey")
    assert "&server_id=" in tv[i:i + 700], "season thumbnails name their server"
    for src in (movie, tv):
        assert "await pickLogo(" in src, "the logo Batch Edit picks"
        assert "s.server_id === 'plex-1')\" class=\"pinned-labels\"" in src, "labels are for Plex titles"
    window = (SRC / "components/title/TitleWindow.vue").read_text()
    i = window.index("const artItem")
    assert "logo_url:" in window[i:i + 700] and "art_url:" in window[i:i + 700]


def test_wizard_scans_once_the_tmdb_key_is_saved():
    src = (SRC / "components/OnboardingModal.vue").read_text()
    i = src.index("// A re-run writes nothing until the end.\n      if (!isRerun)")
    step = src[i:i + 700]
    assert step.index("s.applyKeys()") < step.index("await saveStore()") < step.index("startInitialScans()")
    skip = src[src.index("const skip = async"):]
    assert "startInitialScans()" in skip[:skip.index("\n}\n")], "Skip setup after picking libraries still scans them"


def test_failed_show_and_season_posters_are_in_history():
    _seasons_run(["ok", "no disk"])
    with db.get_db() as conn:
        rows = conn.execute("SELECT title, status, error_message FROM poster_history").fetchall()
    assert [tuple(r) for r in rows] == [("A Show - Season 1", "failed", "no disk")]


def test_square_art_does_not_replace_the_saved_poster():
    from backend.save_paths import SaveContext, resolve_save_path
    names = {}
    with mock.patch("backend.save_paths.get_save_template", return_value="/output/{library}/{title} ({year}).jpg"):
        for f in ("poster.jpg", None, "square-art.jpg", "thumb.jpg"):
            ctx = SaveContext(media_type="movie", title="A Movie", year=2020, library_label="Movies", filename_override=f)
            names[f] = resolve_save_path(ctx, ".jpg").name
    assert names == {"poster.jpg": "A Movie (2020).jpg", None: "A Movie (2020).jpg",
                     "square-art.jpg": "A Movie (2020)-square-art.jpg", "thumb.jpg": "A Movie (2020)-thumb.jpg"}, names


def test_the_editors_logo_pick_uses_the_posters_sources():
    from fastapi.testclient import TestClient
    from backend import batch_art, logo_sources, tmdb_client, tmdb_render
    from backend.main import app
    tmdb = [{"url": "tmdb.png", "language": "en"}]
    with mock.patch.object(tmdb_client, "get_movie_details", return_value={"original_language": "en"}), \
            mock.patch.object(tmdb_client, "get_tv_show_details", return_value={"name": "S"}), \
            mock.patch.object(tmdb_client, "get_tv_external_ids", return_value={"tvdb_id": 5}), \
            mock.patch.object(logo_sources, "get_logos_merged", return_value=tmdb), \
            mock.patch.object(tmdb_render, "fetch_tv_series_images", return_value={"logos": tmdb}), \
            mock.patch.object(batch_art, "_images", return_value={"logos": [{"url": "mediux.png"}] + tmdb}):
        c = TestClient(app)
        for tv in (False, True):
            body = {"tmdb_id": 1, "is_tv": tv, "options": {"logo_mode": "first"}}
            assert c.post("/api/logo-pick", json={**body, "poster": True}).json() == {"url": "tmdb.png"}
            assert c.post("/api/logo-pick", json=body).json() == {"url": "mediux.png"}, "title cards keep theirs"
            body["options"]["logo_mode"] = "none"
            assert c.post("/api/logo-pick", json={**body, "poster": True}).json() == {"url": None}


def test_the_white_logo_pick_does_not_change_between_calls():
    import time
    from backend.assets import selection
    logos = [{"url": f"{n}.png", "language": "en", "width": 500} for n in "abc"]
    for slow in "abc":  # whichever finishes last, equal scores keep the list's order
        def look(url):
            time.sleep(0.03 if url[0] == slow else 0)
            return {"valid": True, "saturation": 0.0, "brightness": 250.0}
        with mock.patch.object(selection, "analyze_logo_color", side_effect=look):
            assert selection.pick_logo(logos, "white")["url"] == "a.png", slow


def test_a_batch_only_changes_the_stored_logo_when_it_sends_one():
    for f in ("batch_movie.py", "batch_render.py"):
        src = (ROOT / "backend" / "api" / f).read_text()
        assert "logo_url_for_cache = logo_url\n" not in src and "logo_url_for_cache = None\n" in src, f


def test_saving_with_a_picture_that_is_gone_says_so():
    from fastapi import HTTPException
    from backend.api import save
    from backend.schemas import SaveRequest
    req = SaveRequest(template_id="uniformlogo", background_url="http://x/gone.jpg", options={}, movie_title="A Show")
    with mock.patch.object(save, "render_poster_image", side_effect=ValueError("Failed to download image: http://x/gone.jpg")):
        try:
            save.api_save(req)
        except HTTPException as e:
            assert e.status_code == 422 and "Pick another" in e.detail
        else:
            raise AssertionError("no error")


if __name__ == "__main__":
    _harness.run([
        test_opening_a_tvdb_only_plex_show_keeps_its_tmdb_id,
        test_opening_a_tvdb_only_plex_show_asks_tmdb_when_nothing_is_stored,
        test_a_tmdb_id_guessed_without_tmdb_is_checked_again,
        test_a_show_whose_posters_all_failed_is_a_failure,
        test_saving_without_a_library_uses_the_titles_own,
        test_run_message_and_ticks_count_failed_seasons,
        test_extra_art_follows_the_servers,
        test_editors_name_the_server_library_and_batch_logo,
        test_wizard_scans_once_the_tmdb_key_is_saved,
        test_failed_show_and_season_posters_are_in_history,
        test_square_art_does_not_replace_the_saved_poster,
        test_the_editors_logo_pick_uses_the_posters_sources,
        test_the_white_logo_pick_does_not_change_between_calls,
        test_a_batch_only_changes_the_stored_logo_when_it_sends_one,
        test_saving_with_a_picture_that_is_gone_says_so,
    ])
