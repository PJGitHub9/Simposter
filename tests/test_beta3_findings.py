"""v2.3.0-beta.3: what the four-server test round found (runs cut off by a
restart, failed uploads, Silo's shared poster, first scans, the overlay queue)."""
import json
import time
from types import SimpleNamespace

import _harness
from backend import batch_runs, database as db, overlay_only
from backend.api import activity, media_server as ms, title_facts


def _req(**k):
    base = dict(library_id="1", source_server_id="jellyfin-1", template_id="uniformlogo", preset_id="p",
                rating_keys=["a", "b", "c"], send_to_plex=False, targets=["jellyfin-1"], save_locally=False)
    return SimpleNamespace(**{**base, **k})


def _result(key, outcome):
    return {"rating_key": key, "title": key, "status": "ok",
            "servers": [{"server_id": "jellyfin-1", "poster": {"outcome": outcome, "reason": None}, "logo": None}]}


def test_a_run_cut_off_keeps_its_titles():
    rid = batch_runs.start_run(_req(), False)
    batch_runs.save_progress(rid, [_result("a", "sent"), _result("b", "sent")], False)
    with db.get_db() as conn:
        batch_runs.init_table(conn.cursor())  # what a restart does
    run = batch_runs.get_run(rid)
    assert run["state"] == "interrupted" and run["ok"] == 2 and len(run["items"]) == 2, run
    batch_runs.interrupt_run(rid)
    assert batch_runs.get_run(rid)["ok"] == 2


def test_a_title_sent_nowhere_is_not_done():
    rid = batch_runs.start_run(_req(), False)
    batch_runs.finish_run(rid, "done", [_result("a", "sent"), _result("b", "failed")], False)
    run = batch_runs.get_run(rid)
    assert (run["ok"], run["not_sent"]) == (1, 1), run
    rid = batch_runs.start_run(_req(save_locally=True), False)
    batch_runs.finish_run(rid, "done", [_result("b", "failed")], False)
    assert batch_runs.get_run(rid)["ok"] == 1  # saved to disk


def test_failed_uploads_are_in_history():
    batch_runs.record_upload_failures([{"server_id": "jellyfin-1", "poster": {"outcome": "failed", "reason": "HTTP 500"}},
                                       {"server_id": "plex-1", "poster": {"outcome": "sent"}}],
                                      "a", "1", "A film", "2001", "uniformlogo", "p", "batch")
    with db.get_db() as conn:
        rows = [tuple(r) for r in conn.execute("SELECT server_id, status, error_message FROM poster_history")]
    assert rows == [("jellyfin-1", "failed", "HTTP 500")], rows


def test_silo_says_which_libraries_share_the_poster():
    with db.get_db() as conn:
        for lib in ("1", "3"):
            conn.execute("INSERT INTO movie_cache (rating_key, title, library_id, server_id) VALUES (?, 'A', ?, 'silo-x')",
                         (f"movie-9@silo-{lib}", f"silo-{lib}"))
    db.save_ui_settings({**(db.get_ui_settings() or {}), "libraryGroups": [
        {"id": f"g{n}", "name": n, "mediaType": "movie",
         "members": [{"serverId": "silo-x", "libraryId": lib, "libraryName": n}]}
        for n, lib in (("Movies", "silo-1"), ("4k movies", "silo-3"))]})
    db.record_poster_history("movie-9@silo-1", "silo-1", "A", None, "uniformlogo", "p", "sent_to_media_server",
                             server_id="silo-x")
    copies = title_facts.api_title_facts(["silo-x:movie-9@silo-1", "silo-x:movie-9@silo-3"])["copies"]
    assert copies[0]["shares_with"] == ["4k movies"] and copies[0]["sent_via"] is None, copies[0]
    assert copies[1]["sent"] and copies[1]["sent_via"] == "Movies", copies[1]
    assert db.get_silo_shared_libraries("plex-1", "123") == []


def test_first_scans_go_on_after_a_restart():
    calls = []
    ms.api_scan_media_server = lambda sid, library_id=None, media_type=None, library_name=None: calls.append(library_id)
    db.set_setting(ms._INITIAL_SCANS_KEY, json.dumps({"plex": False, "libraries": [
        {"server_id": "jellyfin-1", "library_id": "t1", "media_type": "tv"}]}))
    ms.resume_initial_scans()
    end = time.time() + 5
    while ms._initial_scans_running and time.time() < end:
        time.sleep(0.02)
    assert calls == ["t1"] and not db.get_setting(ms._INITIAL_SCANS_KEY)
    ms.resume_initial_scans()
    assert calls == ["t1"]


def test_overlays_being_drawn_show_and_stop():
    assert overlay_only.queue_first_draw([("jellyfin-1", str(i)) for i in range(5)], delay=60) == 5
    s = overlay_only.first_draw_status()
    assert (s["running"], s["left"], s["total"], s["done"]) == (True, 5, 5, 0), s
    job = next(j for j in activity.api_activity()["jobs"] if j["id"] == "overlay-first-draw")
    assert job["state"] == "running" and job["total"] == 5
    assert activity.api_stop_first_draw() == {"stopped": 5}
    assert not overlay_only.first_draw_status()["running"]
    assert overlay_only.queue_first_draw([("jellyfin-1", "9")], delay=60) == 1
    assert overlay_only.first_draw_status()["total"] == 1
    overlay_only.stop_first_draw()


def test_library_sync_runs_on_the_server():
    from fastapi import HTTPException
    from backend import scheduler
    from backend.api import system
    ran = []
    scheduler._run_library_scan = lambda ids: (time.sleep(0.2), ran.append(ids))
    assert system.api_run_library_sync() == {"status": "started"}
    try:
        system.api_run_library_sync()
        assert False, "a second one started"
    except HTTPException as e:
        assert e.status_code == 409
    time.sleep(0.5)
    assert ran == [[]], ran


def test_a_missing_tmdb_key_is_said():
    from backend.api import system
    from backend.config import settings
    ids = lambda: [i["id"] for i in system.api_system_health()["items"]]
    db.save_ui_settings({**(db.get_ui_settings() or {}), "libraryGroups": [
        {"id": "g", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "1"}]}]})
    settings.TMDB_API_KEY = ""
    assert "tmdb-key" in ids()
    settings.TMDB_API_KEY = "x"
    assert "tmdb-key" not in ids()



def test_send_by_plan_says_where_it_went():
    from backend import poster_plan, send_outcome
    from backend.api import webhooks
    saved = poster_plan.plan_for, webhooks.process_webhook_poster_generation
    poster_plan.plan_for = lambda *a, **k: {"poster": "design", "media_type": "movie", "overlays": True,
                                            "design_preset": {"template_id": "uniformlogo", "preset_id": "p"}}
    results = [
        ([{"status": "error", "error": "Plex said no"}], [], "failed", "Plex said no"),
        ([{"status": "ok"}], [("jellyfin-1", False, "HTTP 500")], "partial", "HTTP 500"),
        ([{"status": "ok"}], [("jellyfin-1", True, None)], "done", ""),
        ([{"status": "ok", "servers": [{"server_id": "plex-1", "poster": {"outcome": "failed", "reason": "offline"}}]}], [], "failed", "offline"),
        ([{"status": "ok", "results": [{"status": "ok"}, {"status": "error", "error": "season 2"}]}], [], "failed", "season 2"),
        ([], [], "skipped", "no poster was made"),
    ]
    try:
        for made, synced, status, why in results:
            def pipeline(**k):
                for m in made:
                    send_outcome.add_result("plex-1", m)
                for s in synced:
                    send_outcome.add(*s)
            webhooks.process_webhook_poster_generation = pipeline
            out = poster_plan.reconcile("plex-1", "1", "1", False)
            assert out["status"] == status and why in out["reason"], (status, out)
    finally:
        poster_plan.plan_for, webhooks.process_webhook_poster_generation = saved
    send_outcome.add("plex-1", True)  # nobody collecting: nothing kept


def test_plex_failing_does_not_stop_the_other_servers():
    from backend import poster_mode, poster_plan, send_outcome
    from backend.api import webhooks
    saved = (poster_plan.plan_for, webhooks.process_webhook_poster_generation,
             webhooks._process_webhook_poster_generation, poster_mode._member_copies)
    poster_plan.plan_for = lambda *a, **k: {"poster": "design", "media_type": "movie", "group_id": "g", "item_key": "tmdb:7",
                                            "design_preset": {"template_id": "uniformlogo", "preset_id": "p"}}
    poster_mode._member_copies = lambda *a: [("plex-1", "1", 7, "1"), ("jellyfin-1", "abc", 7, "m")]
    webhooks.process_webhook_poster_generation = lambda **k: send_outcome.add("plex-1", False, "offline")
    tried = []

    def other(rk, *a, **k):
        tried.append((k["server_id"], rk))
        send_outcome.add(k["server_id"], True)
    webhooks._process_webhook_poster_generation = other
    try:
        out = poster_plan.reconcile("plex-1", "1", "1", False)
        assert tried == [("jellyfin-1", "abc")] and out["status"] == "partial" and "offline" in out["reason"], (tried, out)
    finally:
        (poster_plan.plan_for, webhooks.process_webhook_poster_generation,
         webhooks._process_webhook_poster_generation, poster_mode._member_copies) = saved


def test_used_by_names_plex_libraries():
    from backend.api.overlay_config import _design_places
    db.save_ui_settings({**(db.get_ui_settings() or {}), "plex": {"libraryMappings": [
        {"id": "1", "title": "Movies", "displayName": "Films", "autoGeneratePresetId": "p"}]}})
    assert ("library", "Films", "Films") in _design_places().get("p", set()), _design_places()


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
