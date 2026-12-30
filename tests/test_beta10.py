"""v2.3.0-beta.10: a plan, its overlay design and If missing are picked first
and sent once, on one title and on several."""
import os
import sys
import time
from pathlib import Path
from unittest import mock

import _harness
from _harness import db
from backend import mediux_first, overlay_check, overlay_only, plan_change, poster_mode
from backend import mediux_follow as mf
from backend.api import poster_modes as api, send_preview as sp

ROOT = Path(__file__).resolve().parents[1]
G = "gmv"
OV = {"template_id": "uniformlogo", "preset_id": "badges"}
QUEUED, DRAWS = [], []


def setup():
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "Movies", "mediaType": "movie", "members": [
        {"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "9"}]}]
    db.save_ui_settings(ui)
    with db.get_db() as c:
        for rk, sid, lib, tmdb in (("1", "plex-1", "1", 101), ("j1", "jellyfin-1", "9", 101), ("2", "plex-1", "1", 102)):
            c.execute("INSERT OR REPLACE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (rk, sid, lib, f"Movie {tmdb}", 2020, tmdb))
        for t in ("poster_modes", "overlay_state"):
            c.execute(f"DELETE FROM {t}")
        for t in ("mediux_first_overlay", "mediux_first_pieces", "mediux_first_pending", "poster_plan_if_missing"):
            c.execute(f"DROP TABLE IF EXISTS {t}")
        c.commit()
    QUEUED.clear()
    DRAWS.clear()
    mf.schedule_check = lambda: True
    # What the send would find at that moment: the picks must already be stored.
    mediux_first.queue = lambda g, m, tmdb, tvdb=None, **k: QUEUED.append(
        (tmdb, mediux_first._chosen_overlay(g, m, f"tmdb:{tmdb}"), overlay_check.if_missing(g, m, f"tmdb:{tmdb}"), k))


def put(mode, items=(101,), **k):
    return api.api_set_poster_modes(api.PosterModeSetRequest(group_id=G, items=[{"tmdb_id": t} for t in items], mode=mode, **k))


def pick(o=OV):
    return {"overlay_template_id": o["template_id"], "overlay_preset_id": o["preset_id"]}


def test_mediux_is_queued_once_with_the_picked_overlays():
    setup()
    r = put("mediux_overlay", resend=True, if_missing="server", **pick())
    assert r["updated"] == 1 and len(QUEUED) == 1, (r, QUEUED)
    tmdb, overlay, missing, k = QUEUED[0]
    assert (tmdb, overlay, missing) == (101, OV, "server") and k["resend"] and k["applied"]
    assert poster_mode.effective(G, "movie", 101, None)[0] == "mediux_overlay"
    # Another overlay design on the same plan: once more. The same picks again: nothing.
    other = dict(OV, preset_id="other")
    put("mediux_overlay", **pick(other))
    assert len(QUEUED) == 2 and QUEUED[1][1] == other and QUEUED[1][2] == "server"  # If missing wasn't sent: kept
    assert put("mediux_overlay", **pick(other))["updated"] == 0 and len(QUEUED) == 2
    # The button on the title page sends it anyway.
    put("mediux_overlay", resend=True, **pick(other))
    assert len(QUEUED) == 3


def test_a_new_choice_reaches_hand_sent_and_stand_in_pieces():
    setup()
    put("mediux_overlay", resend=True, **pick())
    for idx, src in ((-1, mediux_first.TEMPLATE), (1, mediux_first.MANUAL), (2, mediux_first.MEDIUX)):
        mediux_first._mark(G, "movie", "tmdb:101", idx, src)
    put("mediux_overlay", if_missing="preset:uniformlogo:x")
    assert mediux_first._pieces(G, "movie", "tmdb:101") == {2: mediux_first.MEDIUX}


def wait_for_draws():
    for _ in range(80):
        if not overlay_only._first_seen:
            return
        time.sleep(0.1)
    raise AssertionError("still drawing")


def test_server_poster_is_drawn_once_per_copy_with_the_picked_design():
    setup()

    def draw(sid, rk, lib, is_tv, t, p, source, **k):
        DRAWS.append((sid, rk, p, k["other_copies"]))
        return {"status": "ok"}
    real = overlay_only.queue_first_draw
    fast = lambda copies, delay=0, design=None: real(copies, delay=0, design=design)
    with mock.patch.object(overlay_only, "apply_for_title", draw), mock.patch.object(overlay_only, "queue_first_draw", fast), \
            mock.patch.object(overlay_only, "has_drawn", lambda *a: True), \
            mock.patch.object(overlay_only, "on_external_poster", lambda *a, **k: 1 / 0):
        put("overlay_only", resend=True, **pick())
        wait_for_draws()
    assert sorted(DRAWS) == [("jellyfin-1", "j1", "badges", False), ("plex-1", "1", "badges", False)], DRAWS
    assert not overlay_only._first_design and not QUEUED


def test_dont_touch_and_old_calls_are_as_before():
    setup()
    put("mediux_overlay")  # no picks: the old way, the title's rule or library decides
    assert len(QUEUED) == 1 and QUEUED[0][1] is None and "resend" not in QUEUED[0][3]
    QUEUED.clear()
    put("leave_alone", resend=False, **pick())
    assert not QUEUED and poster_mode.effective(G, "movie", 101, None)[0] == "leave_alone"
    try:
        put("mediux", if_missing="nonsense")
    except Exception as e:
        assert getattr(e, "status_code", None) == 400
    else:
        raise AssertionError("a bad If missing was taken")
    assert poster_mode.effective(G, "movie", 101, None)[0] == "leave_alone"  # nothing half saved


def preview(mode, **k):
    return {i["key"]: i for i in sp.api_send_preview(sp.SendPreviewRequest(
        library_id="1", action="set-plan", mode=mode, items=[{"key": "1", "tmdb_id": 101}, {"key": "2", "tmdb_id": 102}], **k))["items"]}


def test_bulk_preview_knows_the_picks():
    setup()
    put("mediux_overlay", items=(101, 102), **pick())
    QUEUED.clear()
    assert {i["group"] for i in preview("mediux_overlay", **pick()).values()} == {"same"}
    changed = preview("mediux_overlay", **pick(dict(OV, preset_id="other")))
    assert all(i["group"] == "check" and i["sends"] for i in changed.values()), changed
    assert all(i["sends"] for i in preview("mediux", if_missing="server").values())
    drawn = preview("overlay_only", **pick())
    assert all(i["sends"] and "badges" in i["reason"] for i in drawn.values()), drawn
    assert not QUEUED  # looking sends nothing
    put("mediux_overlay", items=(101, 102), **pick(dict(OV, preset_id="other")))
    assert sorted(q[0] for q in QUEUED) == [101, 102]


def test_pages_pick_first():
    def src(p):
        return (ROOT / "frontend/src" / p).read_text(encoding="utf-8")
    page = src("components/title/TitlePoster.vue")
    assert ':value="p.shown"' in page and '@change="p.editPlan"' in page and "'Change and send'" in page and ">Cancel<" in page
    card = src("components/editor/PosterModeLine.vue")
    assert "applyDraft" in card and "'Change and send'" in card
    assert "<PlanBox" in src("components/library/SendPreviewDialog.vue")
    assert '@change="apply"' not in src("components/PosterModeMenu.vue")
    assert "b.ask('set-plan', [it], mode)" in src("components/common/LibraryList.vue")


def test_mediux_is_on_unless_switched_off():
    from backend import mediux_client, schemas
    assert schemas.MediuxSettings().enabled is True
    for saved, want in (({}, True), ({"mediux": None}, True), ({"mediux": {"enabled": False}}, False)):
        with mock.patch.object(mediux_client.db, "get_ui_settings", lambda s=saved: s):
            assert mediux_client.is_enabled() is want, saved


def test_mediux_default_leaves_installs_in_use_alone():
    import subprocess, tempfile
    look = ("import json\nfrom backend import database as db\nwith db.get_db() as c:\n"
            " print(json.dumps([r[0] for r in c.execute(\"SELECT value FROM settings WHERE key='mediux.enabled'\")]))")
    old = ("from backend import database as db\nwith db.get_db() as c:\n"
           " c.execute(\"UPDATE settings SET value='false' WHERE key='mediux.enabled'\")\n"
           " c.execute(\"UPDATE settings SET value='true' WHERE key='onboarding_completed'\")\n"
           " c.execute(\"DELETE FROM applied_migrations WHERE name='mediux_on_by_default_v1'\")\n c.commit()")
    with tempfile.TemporaryDirectory() as d:
        def run(code):
            r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "CONFIG_DIR": d}, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[-800:]
            return (r.stdout.strip().splitlines() or [""])[-1]
        assert run(look) == '["true"]'   # a new install
        run(old)                         # one in use, with MediUX off, before this version
        assert run(look) == '["false"]'  # stays off


def test_if_missing_is_known_before_mediux_is_saved():
    setup()
    put("leave_alone")
    before = api.api_poster_plan("plex-1", "1", "1", "movie", 101)
    assert "if_missing_inherited" in before and "if_missing_title" in before
    put("mediux", if_missing="server")
    put("leave_alone")
    assert api.api_poster_plan("plex-1", "1", "1", "movie", 101)["if_missing_title"] == "server"


def test_a_send_that_changes_nothing_says_why():
    setup()
    put("mediux")
    from backend import mediux_client
    n = (mediux_first.last_run(G, "movie", 101) or {"n": 0})["n"]
    with mock.patch.object(mediux_client, "is_enabled", lambda: False):
        mediux_first.refresh(G, "movie", 101, applied=True)
    got = mediux_first.last_run(G, "movie", 101)
    assert got["n"] == n + 1 and got["text"].startswith("MediUX is off"), got
    assert api.api_poster_plan("plex-1", "1", "1", "movie", 101)["mediux_checked"] == got


def test_new_user_fixes_in_the_pages():
    def src(p):
        return (ROOT / "frontend/src" / p).read_text(encoding="utf-8")
    assert "overlayText(p)" in src("components/common/PlanBox.vue") and "Edit overlays" in src("components/common/PlanBox.vue")
    assert '"overlays": names' in (ROOT / "backend/api/mediux_follow.py").read_text(encoding="utf-8")
    assert "followSend(before)" in src("components/title/usePosterPlan.ts") and "Queued to send" not in src("components/title/usePosterPlan.ts")
    assert "MediUX has none yet" in src("components/title/TitlePoster.vue")
    for page in ("components/title/usePosterPlan.ts", "components/editor/PosterModeLine.vue"):
        assert src(page).index("return 'set'") < src(page).index("return 'leave'"), page
    assert "Not finished:" in src("components/settings/ArrInstancesSection.vue")
    assert "Add your TMDb key first" in src("components/OnboardingModal.vue")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
