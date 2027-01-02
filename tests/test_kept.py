"""v2.3.0-beta.23: "Keep mine" on a Simposter design keeps the poster you sent
by hand, and only the poster: automatic sends skip it, its overlays still
update, a show's seasons go on, and the plan stays what it was."""
from unittest import mock
import _harness
from _harness import db
from backend import auto_generate, kept, library_list, mediux_first, mediux_follow as mf, overlay_refresh as orf, \
    poster_mode, poster_plan
from backend.api import batch, send_preview, webhooks

LIBS = {"movie": ("g", "1"), "tv": ("gt", "2")}


def setup(rules=None):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [
        {"id": gid, "name": mt, "mediaType": mt, "members": [{"serverId": "plex-1", "libraryId": lib},
                                                             {"serverId": "jellyfin-1", "libraryId": "j" + lib}],
         "posterModeRules": rules or [], "autoGenerateEnabled": True, "autoGenerateTemplateId": "uniformlogo",
         "autoGeneratePresetId": "pj"} for mt, (gid, lib) in LIBS.items()]
    ui["plex"] = {"libraryMappings": [{"id": "1", "autoGenerateEnabled": True, "autoGenerateTemplateId": "uniformlogo",
                                            "autoGeneratePresetId": "pj"}],
                  "tvShowLibraryMappings": [{"id": "2", "autoGenerateEnabled": True, "autoGenerateTemplateId": "uniformlogo",
                                             "autoGeneratePresetId": "pj"}]}
    db.save_ui_settings(ui)
    for p in ("pj", "mine"):
        db.save_preset("uniformlogo", p, p, {"overlay_config_ids": ["o1"]})
    with db.get_db() as c:
        for sid, pre in (("plex-1", ""), ("jellyfin-1", "j")):
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id, labels_json) "
                      "VALUES (?,?,?,?,?,?,'[]')", (pre + "100", sid, pre + "1", "Film", 2020, 7))
            c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id, labels_json) "
                      "VALUES (?,?,?,?,?,?,?,'[]')", (pre + "200", sid, pre + "2", "Show", 2020, 8, 88))
        c.commit()


def sent(rk, mt):
    db.record_poster_history(rk, LIBS[mt][1], "T", 2020, "uniformlogo", "mine", "sent_to_plex", source="manual",
                             server_id="plex-1")


def item(mt):
    return {"key": "100", "tmdb_id": 7} if mt == "movie" else {"key": "200", "tmdb_id": 8, "tvdb_id": 88}


def row(mt):
    it = item(mt)
    return library_list.rows_for("plex-1", LIBS[mt][1], mt, [it])["rows"][it["key"]]


def keep(mt):
    sent(item(mt)["key"], mt)
    assert row(mt)["conflict"]["kind"] == "can" and not row(mt)["kept_by_hand"]
    assert library_list.keep_mine("plex-1", LIBS[mt][1], mt, [item(mt)]) == {"kept": 1, "plan_set": 0, "skipped": 0}


def webhook(rk, mt, server="plex-1", lib=None, source="webhook", **kw):
    """Which posters an automatic send draws: [(include_series, include_seasons)]."""
    drawn = []

    def fake(**k):
        drawn.append((getattr(k["req"], "include_series", True), getattr(k["req"], "include_seasons", False)))
        return {"status": "ok", "results": []}
    with mock.patch.object(batch, "_process_single_movie", fake), \
            mock.patch.object(batch, "_process_single_tv_show", fake):
        webhooks._process_webhook_poster_generation(rk, "uniformlogo", "pj", True, [], lib or LIBS[mt][1], is_tv=mt == "tv",
                                                    server_id=server, source=source, mode_checked=True, **kw)
    return drawn


def test_movie_is_kept_from_automatic_sends_only():
    setup()
    assert len(webhook("100", "movie")) == 1
    for rk in ("100", "j100"):
        db.add_to_retry_queue(rk, "movie", "1", "uniformlogo", "pj", "Film", "logo_fallback")
    keep("movie")
    r = row("movie")
    assert r["kept_by_hand"] and r["conflict"] is None
    assert r["plan"]["mode"] == "full" and r["plan"]["manual"] is False  # the plan is as it was
    assert db.get_retry_queue() == []
    # Every server's copy, from a download, an upgrade or a scan.
    assert webhook("100", "movie") == [] and webhook("j100", "movie", "jellyfin-1", "j1", "auto_generate") == []
    # Asked for by you: sent as before.
    assert len(webhook("100", "movie", source="manual")) == 1


def test_show_keeps_its_poster_and_gets_its_seasons():
    setup()
    keep("tv")
    assert webhook("200", "tv", include_seasons=True) == [(False, True)]
    assert webhook("200", "tv", include_seasons=False) == []
    # Known by either id (a copy without a TVDb id).
    assert kept.is_kept("gt", "tv", ("tmdb", "8")) and kept.is_kept("gt", "tv", ("tvdb", "88"))


def test_overlays_still_update():
    setup()
    keep("movie")
    # Overlay Refresh drops only "Don't touch" titles; a kept one is refreshed like any design.
    st = {"server_id": "plex-1", "rating_key": "100", "library_id": "1", "media_type": "movie", "tmdb_id": 7}
    assert poster_mode.gate("plex-1", "100", "1", False) == "full"
    poster_mode.set_manual("g", "movie", [item("movie")], "leave_alone")
    assert poster_mode.gate("plex-1", "100", "1", False) == "leave_alone" and not orf.keeps_fallback(st)


def test_new_id_found_by_the_scan():
    setup()
    keep("movie")
    keep("tv")
    drawn = []
    with mock.patch.object(auto_generate, "process_single_movie_poster", lambda **k: drawn.append("m") or {"status": "ok"}), \
            mock.patch.object(auto_generate, "process_single_tv_show_poster", lambda **k: drawn.append("t") or {"status": "ok"}), \
            mock.patch.object(batch, "_process_single_tv_show",
                              lambda **k: drawn.append(("seasons", k["req"].include_series)) or {"status": "ok", "results": []}), \
            mock.patch.object(auto_generate.auto_extras, "send_after", lambda *a, **k: drawn.append("extras")):
        auto_generate.process_new_content_for_library("1", [{"rating_key": "100", "title": "Film", "year": 2020}], [])
        assert drawn == ["extras"], drawn
        drawn.clear()
        auto_generate.process_new_content_for_library("2", [], [{"rating_key": "200", "title": "Show", "year": 2020}])
        assert drawn == [("seasons", False), "extras"], drawn


def test_retry_queue():
    setup()
    keep("movie")
    row_ = {"rating_key": "100", "library_id": "1", "media_type": "movie", "reason": "logo_fallback"}
    assert kept.skips_retry(row_, "plex-1")
    # "Use a textless poster when there is one" was asked for by hand.
    assert not kept.skips_retry(dict(row_, reason=db.RETRY_REASON_MANUAL_TEXTLESS), "plex-1")
    from backend.api import history
    db.add_to_retry_queue("100", "movie", "1", "uniformlogo", "pj", "Film", "logo_fallback")
    fn = history.api_retry_now
    with mock.patch("backend.api.batch.process_single_movie_poster", side_effect=AssertionError("drawn over it")):
        assert fn("100")["status"] == "skipped"
    assert db.get_retry_queue() == []


def test_title_page_and_resume():
    setup()
    keep("movie")
    plan = poster_plan.plan_for("plex-1", "100", "1", False)
    assert plan["paused"] == {"kind": "kept", "pieces": ["poster"]} and plan["poster"] == "design"
    done = []
    with mock.patch.object(poster_plan, "reconcile", lambda *a, **k: done.append(a)):
        assert poster_plan.resume("plex-1", "100", "1", False)["status"] == "queued"
        for _ in range(50):
            if done:
                break
            import time
            time.sleep(0.02)
    assert done and poster_plan.plan_for("plex-1", "100", "1", False)["paused"] is None
    assert row("movie")["conflict"]["kind"] == "can"


def test_preview_and_send_leaves_it():
    setup()
    keep("movie")
    run = mock.Mock(copies=lambda it: [("plex-1", "100", 7, "1")], rules=[], is_tv=False)
    with mock.patch.object(send_preview, "_origin", lambda *a: "library default"):
        assert send_preview._send(run, item("movie"), row("movie"))[0] == "same"


def test_what_ends_it():
    setup()
    keep("movie")
    poster_mode.set_manual("g", "movie", [item("movie")], "full")       # a plan picked by hand
    assert not kept.keys_for("g", "movie")
    kept.keep("g", "movie", [item("movie")])
    poster_mode.set_manual("g", "movie", [item("movie")], None)         # Back to rules
    assert not kept.keys_for("g", "movie")
    kept.keep("gt", "tv", [item("tv")])
    mf.follow("gt", "tv", "tmdb:8", "title_card", 1, "s", "c", "i", False, "Show")
    assert kept.keys_for("gt", "tv")
    mf.follow("gt", "tv", "tmdb:8", "poster", -1, "s", "c", "i", False, "Show")  # a set's poster is on it now
    assert not kept.keys_for("gt", "tv")


def test_rule_that_moves_it_to_mediux_keeps_it():
    setup([{"source": "plex_label", "value": "mx", "mode": "mediux"}])
    keep("movie")
    with db.get_db() as c:
        c.execute("UPDATE movie_cache SET labels_json='[\"mx\"]' WHERE rating_key='100'")
        c.commit()
    with mock.patch.object(mediux_first, "queue", lambda *a, **k: None):
        poster_mode.evaluate_group("g")
    r = row("movie")
    assert r["plan"]["mode"] == "mediux" and r["kept_by_hand"] and r["conflict"] is None, r
    with mock.patch.object(mediux_first, "queue", lambda *a, **k: None):
        assert poster_plan.resume("plex-1", "100", "1", False)["status"] == "queued"
    assert not row("movie")["kept_by_hand"] and not kept.keys_for("g", "movie")


def test_stopped_set_then_keep_mine():
    setup()
    sent("100", "movie")
    mf.follow("g", "movie", "tmdb:7", "poster", -1, "s", "c", "i", False, "Film")
    mf.drop("g", "movie", "tmdb:7", "poster", -1)
    assert poster_plan.plan_for("plex-1", "100", "1", False)["paused"]["kind"] == "set"
    assert poster_plan.keep_mine("plex-1", "100", "1", False)["status"] == "done"
    # One press is enough: the library's design doesn't replace it either.
    assert row("movie")["conflict"] is None and row("movie")["kept_by_hand"]


if __name__ == "__main__":
    _harness.run([test_movie_is_kept_from_automatic_sends_only, test_show_keeps_its_poster_and_gets_its_seasons,
                  test_overlays_still_update, test_new_id_found_by_the_scan, test_retry_queue, test_title_page_and_resume,
                  test_preview_and_send_leaves_it, test_what_ends_it, test_rule_that_moves_it_to_mediux_keeps_it,
                  test_stopped_set_then_keep_mine])
