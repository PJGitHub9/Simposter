"""v2.2.0-beta.33 Overlay Refresh speed-ups: lookups read once per run
(backend/run_cache.py), a title's poster plan decided once per run, the sent
title card rows read once per server, one render for a title's copies on all
servers, no forced Maintainerr/Seerr sync, and progress lines."""
import _harness
import json
import logging
import threading

from PIL import Image

from backend import config, database as db, overlay_refresh as orf, poster_mode, run_cache
from backend import title_cards as tc


def _count_connections():
    """Patch db.get_db to count connections; returns (counter, restore)."""
    real = db.get_db
    n = {"opens": 0}

    def counting():
        n["opens"] += 1
        return real()

    db.get_db = counting
    return n, lambda: setattr(db, "get_db", real)


def _preset(name="Blue", color="#0000ff"):
    db.save_preset("uniformlogo", "p1", name, {"text_color": color, "overlay_config_ids": ["o1"]})


# --- the memo -------------------------------------------------------------

def test_lookups_are_fresh_outside_a_run_and_read_once_inside():
    _preset()
    n, restore = _count_connections()
    try:
        db.get_preset("uniformlogo", "p1")
        db.get_preset("uniformlogo", "p1")
        assert n["opens"] == 2  # no run: every call reads the database
        n["opens"] = 0
        with run_cache.active():
            a = db.get_preset("uniformlogo", "p1")
            a["options"]["text_color"] = "changed by a caller"
            b = db.get_preset("uniformlogo", "p1")
        assert n["opens"] == 1, n
        assert b["options"]["text_color"] == "#0000ff"  # each call gets its own copy
        db.get_preset("uniformlogo", "p1")
        assert n["opens"] == 2  # the run is over: fresh again
    finally:
        restore()


def test_a_write_during_a_run_is_seen_by_the_run():
    _preset()
    with run_cache.active():
        assert db.get_preset("uniformlogo", "p1")["name"] == "Blue"
        _preset("Red", "#ff0000")  # same thread
        assert db.get_preset("uniformlogo", "p1")["name"] == "Red"
        t = threading.Thread(target=lambda: _preset("Green", "#00ff00"))  # the UI, another thread
        t.start()
        t.join()
        assert db.get_preset("uniformlogo", "p1")["name"] == "Green"
        db.set_setting("posterApi.movieGroup", "abc", "posterApi")
        assert (db.get_ui_settings() or {})["posterApi"]["movieGroup"] == "abc"
        db.set_setting("posterApi.movieGroup", "def", "posterApi")
        assert (db.get_ui_settings() or {})["posterApi"]["movieGroup"] == "def"


def test_other_threads_never_see_a_runs_memo():
    _preset()
    seen = {}
    with run_cache.active():
        db.get_preset("uniformlogo", "p1")
        n, restore = _count_connections()
        try:
            t = threading.Thread(target=lambda: seen.setdefault("p", db.get_preset("uniformlogo", "p1")))
            t.start()
            t.join()
        finally:
            restore()
    assert n["opens"] == 1 and seen["p"]["name"] == "Blue"


def test_overlay_config_read_once_per_run_and_fresh_after_save():
    db.save_overlay_config("o1", "Rating", [{"type": "text_label", "text": "A"}])
    n, restore = _count_connections()
    try:
        with run_cache.active():
            a = db.get_overlay_config("o1")
            a["elements"].append({"type": "junk"})
            b = db.get_overlay_config("o1")
            assert n["opens"] == 1 and len(b["elements"]) == 1
            db.save_overlay_config("o1", "Rating", [{"type": "text_label", "text": "B"}])
            assert db.get_overlay_config("o1")["elements"][0]["text"] == "B"
    finally:
        restore()


def test_library_group_lookup_is_a_copy_and_saving_reads_fresh():
    groups = [{"id": "g1", "name": "Movies", "mediaType": "movie",
               "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "j1"}]}]
    db.set_setting("libraryGroups", json.dumps(groups))
    with run_cache.active():
        g = config.get_library_group_for("jellyfin-1", "j1", "movie")
        g["name"] = "changed by a caller"
        assert config.get_library_group_for("jellyfin-1", "j1", "movie")["name"] == "Movies"
        # A read-change-save (the run's last-run stats) never starts from the memo.
        with db.get_db() as conn:  # a write that doesn't go through the settings functions
            conn.execute("INSERT INTO settings (key, value, category) VALUES ('extra.key', 'x', 'extra')")
        assert "extra" in db._ui_settings_for_write()
        db.set_library_group_overlay_refresh("g1", {"lastRunAt": "now"})
        assert config.get_library_group_for("plex-1", "1", "movie")["overlayRefresh"] == {"lastRunAt": "now"}
    assert (db.get_ui_settings() or {}).get("extra") == {"key": "x"}


def test_collection_keys_read_once_per_run():
    with db.get_db() as c:
        c.execute("INSERT INTO collection_cache (rating_key, title) VALUES ('c1', 'Matrix Collection')")
    n, restore = _count_connections()
    try:
        with run_cache.active():
            assert db.is_collection_key("c1") and not db.is_collection_key("100") and db.is_collection_key(1) is False
            assert db.is_collection_key("c1")
        assert n["opens"] == 1, n
        assert db.is_collection_key("c1") and not db.is_collection_key("100")
    finally:
        restore()


# --- poster plans ---------------------------------------------------------

def _three_copies():
    groups = [{"id": "g1", "name": "Movies", "mediaType": "movie",
               "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "j1"},
                           {"serverId": "silo-1", "libraryId": "s1"}]}]
    db.set_setting("libraryGroups", json.dumps(groups))
    with db.get_db() as c:
        for rk, sid, lib in (("100", "plex-1", "1"), ("jf100", "jellyfin-1", "j1"), ("si100", "silo-1", "s1")):
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,'The Matrix',1999,603)", (rk, sid, lib))
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('101','plex-1','1','Heat',1995,949)")


def _count_decisions():
    real = poster_mode._gate_decide
    calls = []

    def counting(*a, **k):
        calls.append(a[1])
        return real(*a, **k)

    poster_mode._gate_decide = counting
    return calls, lambda: setattr(poster_mode, "_gate_decide", real)


def test_poster_plan_decided_once_per_title_per_run():
    _three_copies()
    poster_mode.set_manual("g1", "movie", [{"tmdb_id": 603}], "overlay_only")
    calls, restore = _count_decisions()
    try:
        with run_cache.active():
            modes = [poster_mode.gate(s, rk, lib, False)
                     for s, rk, lib in (("plex-1", "100", "1"), ("jellyfin-1", "jf100", "j1"), ("silo-1", "si100", "s1"))]
            assert modes == ["overlay_only"] * 3
            assert poster_mode.gate("plex-1", "101", "1", False) == "full"
        assert len(calls) == 2, calls  # The Matrix once, Heat once
        calls.clear()
        poster_mode.gate("plex-1", "100", "1", False)
        poster_mode.gate("jellyfin-1", "jf100", "j1", False)
        assert len(calls) == 2  # outside a run: every call decides
    finally:
        restore()


def test_a_plan_changed_during_a_run_is_seen():
    _three_copies()
    with run_cache.active():
        assert poster_mode.gate("plex-1", "100", "1", False) == "full"
        poster_mode.set_manual("g1", "movie", [{"tmdb_id": 603}], "leave_alone")
        assert poster_mode.gate("jellyfin-1", "jf100", "j1", False) == "leave_alone"


def test_webhook_gate_with_labels_is_never_memoized():
    _three_copies()
    calls, restore = _count_decisions()
    try:
        with run_cache.active():
            poster_mode.gate("plex-1", "100", "1", False, labels=[])
            poster_mode.gate("plex-1", "100", "1", False, labels=[])
        assert len(calls) == 2
    finally:
        restore()


# --- title cards ----------------------------------------------------------

def test_sent_card_rows_read_once_per_server_per_run():
    with db.get_db() as conn:
        tc._ensure_sent_table(conn)
        conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint, origin) VALUES ('plex-1','e1','fp','made')")
        conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint, origin) VALUES ('plex-1','e2','fp','made')")
    real = tc._sent_rows
    reads = []
    tc._sent_rows = lambda sid: reads.append(sid) or real(sid)
    try:
        with run_cache.active():
            assert set(tc.sent_rows_for_run("plex-1")) == {"e1", "e2"}
            assert set(tc.sent_rows_for_run("plex-1")) == {"e1", "e2"}
            tc.sent_rows_for_run("jellyfin-1")
            assert reads == ["plex-1", "jellyfin-1"]
            tc.forget_sent("plex-1", "e1")  # a write: the next show reads them again
            assert set(tc.sent_rows_for_run("plex-1")) == {"e2"}
            assert reads == ["plex-1", "jellyfin-1", "plex-1"]
        tc.sent_rows_for_run("plex-1")
        tc.sent_rows_for_run("plex-1")
        assert len(reads) == 5  # outside a run: every call reads
    finally:
        tc._sent_rows = real


def test_title_card_rows_have_a_show_index():
    from backend import title_card_overlays as tco
    with db.get_db() as conn:
        tco._ensure(conn)
    db._add_lookup_indexes()
    with db.get_db() as conn:
        plan = " ".join(str(r[-1]) for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM title_card_overlays WHERE server_id = ? AND show_key = ?", ("plex-1", "5")))
    assert "idx_title_card_overlays_show" in plan, plan


# --- one render for all servers -------------------------------------------

def _patch_render():
    import backend.rendering as rendering
    import backend.overlay_engine as engine
    from backend.api import save
    calls = {"render": 0, "encode": 0}
    real = (rendering.render_poster_image, engine.overlay_elements_for_options, save.encode_poster_for_plex)

    def fake_render(template_id, bg, logo, opts):
        calls["render"] += 1
        return Image.new("RGB", (20, 30), "red")

    def fake_encode(img, for_plex=True, upload_format=None):
        calls["encode"] += 1
        return b"png-bytes", "image/png"

    rendering.render_poster_image = fake_render
    engine.overlay_elements_for_options = lambda o, t: [{}]
    save.encode_poster_for_plex = fake_encode
    orf._RENDER_MEMO.clear()

    def restore():
        rendering.render_poster_image, engine.overlay_elements_for_options, save.encode_poster_for_plex = real
        orf._RENDER_MEMO.clear()
    return calls, restore


STATE = {"template_id": "uniformlogo", "preset_id": "p1", "background_url": "http://x/bg.jpg", "logo_url": None,
         "options": {}}


def _copy(server, rating_key, language):
    return {"preset_id": "p1", "metadata": {"rating_key": rating_key, "media_server": server, "tmdb_id": 603,
                                            "video_resolution": "1080", "audio_language": language,
                                            "file_paths": [f"/{server}/matrix.mkv"]}}


def test_copies_with_the_same_signature_share_one_render_and_encode():
    calls, restore = _patch_render()
    try:
        a = orf._render_shared(STATE, _copy("plex-1", "100", "en-us"), True, "sig-1")
        b = orf._render_shared(STATE, _copy("jellyfin-1", "jf100", "en"), False, "sig-1")
        c = orf._render_shared(STATE, _copy("silo-1", "si100", "en"), False, "sig-1")
        assert calls == {"render": 1, "encode": 1}, calls
        assert a == b == c
    finally:
        restore()


def test_a_different_signature_renders_again():
    calls, restore = _patch_render()
    try:
        orf._render_shared(STATE, _copy("plex-1", "100", "en"), True, "sig-1")
        # e.g. a language badge that shows "en-us" on Plex and "en" on Silo: another signature
        orf._render_shared(STATE, _copy("silo-1", "si100", "en"), False, "sig-2")
        assert calls["render"] == 2
    finally:
        restore()


def test_without_a_signature_per_server_data_still_renders_separately():
    calls, restore = _patch_render()
    try:
        orf._render_shared(STATE, _copy("plex-1", "100", "en"), True)
        orf._render_shared(STATE, _copy("jellyfin-1", "jf100", "en"), False)
        assert calls["render"] == 2
    finally:
        restore()


def test_other_template_options_still_render_separately():
    calls, restore = _patch_render()
    try:
        orf._render_shared(STATE, _copy("plex-1", "100", "en"), True, "sig-1")
        other = _copy("jellyfin-1", "jf100", "en")
        other["text_color"] = "#ff0000"
        orf._render_shared(STATE, other, False, "sig-1")
        assert calls["render"] == 2
    finally:
        restore()


# --- Maintainerr and Seerr -------------------------------------------------

def test_prepare_data_uses_the_normal_staleness_unless_forced():
    from backend import maintainerr_client, maintainerr_data, overlay_engine, seerr_client, seerr_data
    db.save_overlay_config("o1", "Leaving", [{"type": "text_label", "text": "{leaving}"}])
    forced = []
    saved = (maintainerr_client.is_configured, maintainerr_data.sync, maintainerr_data.status,
             seerr_client.is_configured, seerr_data.sync, seerr_data.status, seerr_client.refresh_avatars,
             overlay_engine.needed_data)
    maintainerr_client.is_configured = seerr_client.is_configured = lambda: True
    maintainerr_data.sync = lambda force=False: forced.append(("maintainerr", force)) or True
    seerr_data.sync = lambda force=False: forced.append(("seerr", force)) or True
    maintainerr_data.status = seerr_data.status = lambda: {"fetched_at": 1.0}
    seerr_client.refresh_avatars = lambda: None
    overlay_engine.needed_data = lambda els: {"maintainerr": True, "seerr": True, "lists": [], "ratings": False}
    try:
        states = [{"server_id": "plex-1", "rating_key": "100", "options": {"overlay_config_ids": ["o1"]}}]
        orf.prepare_data(states)
        assert forced == [("maintainerr", False), ("seerr", False)], forced
        forced.clear()
        orf.prepare_data(states, force_sync=True)  # a run started with Force
        assert forced == [("maintainerr", True), ("seerr", True)], forced
    finally:
        (maintainerr_client.is_configured, maintainerr_data.sync, maintainerr_data.status,
         seerr_client.is_configured, seerr_data.sync, seerr_data.status, seerr_client.refresh_avatars,
         overlay_engine.needed_data) = saved


# --- a whole run ------------------------------------------------------------

def test_a_check_run_decides_the_same_with_the_memo():
    groups = [{"id": "g1", "name": "Movies", "mediaType": "movie",
               "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "j1"}]}]
    db.set_setting("libraryGroups", json.dumps(groups))
    db.save_overlay_config("o1", "Resolution", [{"type": "text_label", "text": "{video_resolution}"}])
    with db.get_db() as c:
        for rk, sid, lib in (("100", "plex-1", "1"), ("jf100", "jellyfin-1", "j1")):
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id, video_resolution) "
                      "VALUES (?,?,?,'The Matrix',1999,603,'1080')", (rk, sid, lib))
    for rk, sid, lib in (("100", "plex-1", "1"), ("jf100", "jellyfin-1", "j1")):
        orf.record_send(sid, rk, template_id="uniformlogo", library_id=lib, tmdb_id=603, title="The Matrix",
                        options={"overlay_config_ids": ["o1"], "metadata": {"video_resolution": "1080"}},
                        background_url="http://x/bg.jpg", logo_url=None, add_label=False)
    states = db.get_overlay_states([("plex-1", "1"), ("jellyfin-1", "j1")])
    plain = [orf.check_state(s)["signature"] for s in states]
    with run_cache.active():
        assert [orf.check_state(s)["signature"] for s in states] == plain
    stats = orf.run_group("g1", apply=False)
    assert stats["checked"] == 2 and stats["unchanged"] == 2 and stats["changed"] == 0, stats
    assert not run_cache.is_active()
    # A new resolution is still a change inside a run.
    with db.get_db() as c:
        c.execute("UPDATE movie_cache SET video_resolution = '4k'")
    stats = orf.run_group("g1", apply=False)
    assert stats["changed"] == 2, stats


# --- progress lines --------------------------------------------------------

class _Lines(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def test_progress_lines_every_ten_percent_and_none_for_small_runs():
    h = _Lines()
    orf.logger.addHandler(h)
    try:
        p = orf.RunProgress("Movies", 1921)
        for i in range(1921):
            p.step(i, 0)
        assert len(h.lines) == 9, h.lines
        assert h.lines[0] == "[OVERLAY_REFRESH] Movies: 193 of 1,921 checked, 0 changed", h.lines[0]
        h.lines.clear()
        small = orf.RunProgress("Movies 4K", 9)
        for i in range(9):
            small.step(i, 0)
        assert h.lines == []
    finally:
        orf.logger.removeHandler(h)


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
