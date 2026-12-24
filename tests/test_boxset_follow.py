"""v1.9.41: Follow boxset. Titles of a followed boxset that reach the library
later get its pieces (same overlays) and follow their set; an automatic render
of such a title waits for the boxset instead of drawing a template first."""
import json, os, time
import _harness
from backend import database as db, custom_posters, mediux_client, poster_mode
from backend import mediux_follow as mf, mediux_boxset as mb
from backend.api import mediux_follow as api

RAW = json.load(open(os.path.join(os.path.dirname(__file__), "fixture_boxset_1199.json")))["data"]
CALLS = []
FAIL = set()


def add_movie(rk, tmdb):
    with db.get_db() as c:
        c.execute("INSERT OR REPLACE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES (?,?,?,?,?,?)", (rk, "plex-1", "lib-1", "x", 2012, tmdb))
        c.commit()


def setup(fail=()):
    FAIL.clear(); FAIL.update(fail)
    mb.ensure_tables()
    with db.get_db() as c:
        for t in ("movie_cache", "mediux_boxsets", "mediux_boxset_members"):
            c.execute(f"DELETE FROM {t}")
        c.execute("DROP TABLE IF EXISTS mediux_follow")    # follow() recreates it
        c.commit()
    add_movie("rk-av", 24428)
    custom_posters.group_members = lambda s, l, m: ("grp-1", [("plex-1", "lib-1")])
    poster_mode.group_id_for = lambda s, l, m: "grp-1"
    mediux_client.is_enabled = lambda: True
    mb._cache.clear()
    mediux_client._json = lambda path: RAW if path == "/boxsets/1199" else None
    CALLS.clear()

    def fake_import(sid, lib, mt, tmdb, tvdb, set_id, pieces, ov, overlay_preset=None):
        CALLS.append((tmdb, set_id, tuple(pieces), ov, (overlay_preset or {}).get("preset_id")))
        if tmdb in FAIL:
            return {"status": "error", "sent": [], "skipped": [], "errors": ["MediUX is temporarily unavailable"]}
        mf.follow("grp-1", mt, f"tmdb:{tmdb}", "poster", -1, set_id, "RandalPink87", "img", ov, "x")
        return {"status": "success", "sent": ["poster"], "skipped": [], "errors": []}
    mf.import_set = fake_import
    mf.schedule_check = lambda: None
    api._overlay_choice = lambda t, p: {"template_id": t or "uniformlogo", "preset_id": p} if p else None


def wait_batch():
    for _ in range(200):
        if not api.api_batch_status()["running"]:
            return
        time.sleep(0.02)


def apply(**kw):
    r = api.api_boxset_apply("1199", api.BoxsetApplyRequest(library_id="lib-1", pieces=["poster"], **kw))
    assert r["started"]
    wait_batch()


def test_new_title_gets_the_boxset_with_overlays():
    setup()
    apply(with_overlays=True, overlay_template_id="uniformlogo", overlay_preset_id="simposter-main", follow_boxset=True)
    assert [c[0] for c in CALLS] == [24428]
    assert api.api_boxset("1199", server_id="plex-1", library_id="lib-1", media_type="movie")["applied"]["follow_new"]
    CALLS.clear()
    add_movie("rk-end", 299534)                                         # Endgame arrives
    mb.queue_apply_new = lambda **k: None
    assert poster_mode.gate("plex-1", "rk-end", "lib-1", False) == "leave_alone"   # no template render first
    out = mb.apply_new()
    want_set = next(i["set_id"] for i in mb.normalize(RAW)["items"] if i["tmdb_id"] == 299534)
    assert CALLS == [(299534, want_set, ("poster",), True, "simposter-main")], CALLS
    assert len(out["applied"]) == 1 and "Marvel Cinematic Universe Boxset" in out["applied"][0]
    CALLS.clear()
    assert mb.apply_new()["applied"] == [] and CALLS == []               # handled once
    assert mb.claims("grp-1", "movie", 299534) is None


def test_titles_left_out_or_changed_are_not_touched():
    setup()
    add_movie("rk-end", 299534)
    apply(only_tmdb_ids=[24428], follow_boxset=True)                   # Endgame was in the library, not picked
    CALLS.clear()
    assert mb.apply_new()["applied"] == [] and CALLS == []
    assert poster_mode.gate("plex-1", "rk-end", "lib-1", False) == "full"   # renders as normal


def test_without_follow_nothing_happens_and_toggle_works():
    setup()
    apply()
    CALLS.clear()
    add_movie("rk-end", 299534)
    assert mb.apply_new()["applied"] == [] and CALLS == []
    # Switch it on later: only titles added after that are applied.
    api.api_boxset_follow("1199", api.BoxsetFollowRequest(library_id="lib-1", enabled=True))
    assert mb.apply_new()["applied"] == []
    add_movie("rk-iw", 299536)                                          # Infinity War arrives
    mb.apply_new()
    assert [c[0] for c in CALLS] == [299536], CALLS
    api.api_boxset_follow("1199", api.BoxsetFollowRequest(library_id="lib-1", enabled=False))
    assert not mb.any_followed()


def test_failed_apply_is_tried_again_and_stop_forgets():
    setup(fail=(299534,))
    apply(follow_boxset=True)
    add_movie("rk-end", 299534)
    assert mb.apply_new()["applied"] == []
    assert mb.claims("grp-1", "movie", 299534)                         # still waiting for the boxset
    FAIL.clear()                                                        # MediUX is back
    CALLS.clear()
    mb.apply_new()
    assert [c[0] for c in CALLS] == [299534], CALLS                     # tried again, sent
    api.api_boxset_stop("1199", api.BoxsetStopRequest(library_id="lib-1"))
    assert not mb.any_followed() and mb.claims("grp-1", "movie", 299534) is None


if __name__ == "__main__":
    _harness.run([test_new_title_gets_the_boxset_with_overlays, test_titles_left_out_or_changed_are_not_touched,
                  test_without_follow_nothing_happens_and_toggle_works,
                  test_failed_apply_is_tried_again_and_stop_forgets])
