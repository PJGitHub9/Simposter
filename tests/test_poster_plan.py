"""v1.9.36: poster plans describe the stored modes, and agree with gate() and drift."""
import _harness
from backend import database as db, poster_mode, poster_plan, poster_drift, mediux_first
from backend import mediux_follow as mf

G = "group-movie-1"
ITEM = [{"tmdb_id": 603}]


def setup():
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES ('100','plex-1','1','The Matrix',1999,603)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    mediux_first.queue = lambda *a, **k: None          # setting a MediUX first mode starts nothing here
    mediux_first.nudge = lambda *a, **k: None
    mf.schedule_check = lambda: True
    with db.get_db() as c:
        c.execute("DELETE FROM poster_modes")
        c.commit()
    mf.ensure_tables()
    with db.get_db() as c:
        c.execute("DELETE FROM mediux_follows")
        c.commit()


def plan():
    return poster_plan.plan_for("plex-1", "100", "1", False, with_presets=False)


def gate():
    return poster_mode.gate("plex-1", "100", "1", False)


EXPECT = {
    # mode, follow (None / plain / with overlays) -> poster, overlays, automatic
    ("full", None): ("design", None, "full"),
    ("full", False): ("mediux", False, "leave_alone"),
    ("full", True): ("mediux", True, "overlay_only"),
    ("overlay_only", None): ("server", True, "overlay_only"),
    ("leave_alone", None): ("server", False, "leave_alone"),
    ("mediux", None): ("mediux", False, "leave_alone"),
    ("mediux_overlay", None): ("mediux", True, "leave_alone"),
    ("mediux_overlay", True): ("mediux", True, "overlay_only"),
}


def test_every_mode_matches_gate():
    for (mode, follow), (poster, overlays, automatic) in EXPECT.items():
        setup()
        if mode != "full":
            poster_mode.set_manual(G, "movie", ITEM, mode)
        if follow is not None:
            mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", follow, "The Matrix")
        p = plan()
        g = gate()
        assert p["automatic"] == g == automatic, (mode, follow, p["automatic"], g)
        assert (p["poster"], p["overlays"]) == (poster, overlays), (mode, follow, p)
        if mode == "full" and follow is not None:
            assert p["mediux"] == {"pick": "set", "set_id": "9", "creator": "bob"} and p["origin"] == "following"
        if mode in ("mediux", "mediux_overlay"):
            assert p["mediux"]["pick"] == "ranked" and p["fallback"] == "design"


def test_on_change_matches_drift():
    for action, expected in (("off", "ignore"), ("list", "list"), ("notify", "notify"), ("resend", "put_back")):
        setup()
        poster_drift.set_action(action)
        assert plan()["on_change"] == expected
        poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
        assert plan()["on_change"] == "redraw"      # drift redraws overlays whatever the setting
        poster_mode.set_manual(G, "movie", ITEM, "leave_alone")
        assert plan()["on_change"] == "ignore"      # drift never looks at Leave alone
    poster_drift.set_action("list")


def test_origin_and_to_mode():
    setup()
    assert plan()["origin"] == "default"
    poster_mode.set_manual(G, "movie", ITEM, "leave_alone")
    assert plan()["origin"] == "manual"
    for (mode, follow), (poster, overlays, _a) in EXPECT.items():
        pick = "set" if (mode == "full" and follow is not None) else "ranked"
        back, needs_follow = poster_plan.to_mode(poster, bool(overlays), pick)
        if mode == "full" and follow is not None:
            assert back == "full" and needs_follow
        else:
            assert back == mode and not needs_follow, (mode, back)


def test_api_and_describe():
    setup()
    from backend.api import poster_modes as api
    poster_mode.set_manual(G, "movie", ITEM, "mediux_overlay")
    r = api.api_poster_plan(server_id="plex-1", rating_key="100", library_id="1", media_type="movie")
    assert r["poster"] == "mediux" and r["overlays"] is True and "design_preset" in r
    assert r["summary"].startswith("MediUX (top creator, else the design) + overlays")


def test_reconcile_routes():
    setup()
    calls = []
    mediux_first.apply_now = lambda *a, **k: calls.append(("mediux", a)) or True
    from backend import overlay_only
    overlay_only.on_external_poster = lambda *a, **k: calls.append(("overlays", a)) or {"status": "ok"}
    poster_mode.set_manual(G, "movie", ITEM, "mediux")
    assert poster_plan.reconcile("plex-1", "100", "1", False)["status"] == "queued"
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    assert poster_plan.reconcile("plex-1", "100", "1", False)["action"] == "overlays"
    poster_mode.set_manual(G, "movie", ITEM, "leave_alone")
    assert poster_plan.reconcile("plex-1", "100", "1", False)["status"] == "skipped"
    assert [c[0] for c in calls] == ["mediux", "overlays"]


def _img(color):
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (200, 300), color).save(b, "JPEG")
    return b.getvalue()


def test_on_change_per_title():
    """v1.9.38: a title's own "If it changes" wins while its plan allows it."""
    setup()
    poster_drift.set_action("list")
    with db.get_db() as c:
        c.execute("DELETE FROM poster_plan_on_change") if c.execute(
            "SELECT name FROM sqlite_master WHERE name='poster_plan_on_change'").fetchone() else None
        c.commit()
    p = plan()
    assert p["on_change"] == "list" and p["on_change_options"] == ["put_back", "notify", "list", "ignore"]
    poster_plan.set_on_change(G, "movie", ITEM, "notify")
    p = plan()
    assert p["on_change"] == "notify" and p["on_change_custom"] and p["on_change_default"] == "list"
    # Keep server poster offers nothing else: the stored choice is kept but not used
    poster_mode.set_manual(G, "movie", ITEM, "leave_alone")
    p = plan()
    assert p["on_change_options"] == ["ignore"] and p["on_change"] == "ignore" and not p["on_change_custom"]
    # MediUX + overlays: put back, redraw, ...
    poster_mode.set_manual(G, "movie", ITEM, "mediux_overlay")
    assert plan()["on_change_options"] == ["put_back", "redraw", "notify", "list", "ignore"]
    poster_plan.set_on_change(G, "movie", ITEM, None)
    assert not plan()["on_change_custom"]


def test_drift_uses_the_titles_choice():
    setup()
    poster_drift.set_action("list")
    poster_mode.set_manual(G, "movie", ITEM, "mediux")        # normally never compared
    poster_drift.record_sent("plex-1", "100", _img("red"))
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "p.jpg")
    open(path, "wb").write(_img("blue"))
    assert poster_drift.check_after_download("plex-1", "100", path) is None
    poster_plan.set_on_change(G, "movie", ITEM, "list")
    info = poster_drift.check_after_download("plex-1", "100", path)
    assert info and info["drift"], info
    sent = []
    poster_plan.put_back = lambda s, r, p: sent.append((s, r, p["poster"])) or True
    poster_plan.set_on_change(G, "movie", ITEM, "put_back")
    info = poster_drift.check_after_download("plex-1", "100", path)
    assert info["resent"] is True and sent == [("plex-1", "100", "mediux")]
    poster_plan.set_on_change(G, "movie", ITEM, "ignore")
    poster_mode.set_manual(G, "movie", ITEM, "full")
    assert poster_drift.check_after_download("plex-1", "100", path) is None   # design + ignore
    poster_plan.set_on_change(G, "movie", ITEM, None)


def test_paused_mediux_and_resume():
    setup()
    queued = []
    mediux_first.queue = lambda *a, **k: queued.append(k)
    poster_mode.set_manual(G, "movie", ITEM, "mediux")
    mediux_first.on_manual(G, "movie", "tmdb:603", -1)
    p = plan()
    assert p["paused"] == {"kind": "mediux", "pieces": ["poster"]}
    r = poster_plan.resume("plex-1", "100", "1", False)
    assert r["status"] == "queued" and queued[-1]["applied"] is True
    assert plan()["paused"] is None


def test_paused_set_resume_and_keep_mine():
    setup()
    mf.follow(G, "movie", "tmdb:603", "poster", -1, "9", "bob", "i", False, "The Matrix")
    mf.on_history("100", "plex-1", "sent_to_plex", "manual")      # a hand send drops the follow
    p = plan()
    assert p["poster"] == "design" and p["paused"]["kind"] == "set" and p["paused"]["creator"] == "bob", p
    calls = []
    mf.import_set = lambda *a, **k: calls.append(a) or {"sent": ["poster"]}
    assert poster_plan.resume("plex-1", "100", "1", False)["status"] == "queued"
    import time
    time.sleep(0.3)
    assert calls and calls[0][5] == "9" and calls[0][6] == ["poster"]
    assert poster_plan.keep_mine("plex-1", "100", "1", False)["status"] == "done"
    assert plan()["paused"]["kind"] == "kept"  # v2.3.0-beta.23: the library's design leaves it alone too


if __name__ == "__main__":
    _harness.run([test_every_mode_matches_gate, test_on_change_matches_drift, test_origin_and_to_mode,
                  test_api_and_describe, test_reconcile_routes,
                  test_on_change_per_title, test_drift_uses_the_titles_choice, test_paused_mediux_and_resume,
                  test_paused_set_resume_and_keep_mine])
