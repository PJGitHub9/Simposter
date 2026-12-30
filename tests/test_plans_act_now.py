"""v2.1.19: poster plans act as soon as they apply.

- Overlays fall back to the library's design preset even with "Make posters
  for new titles found by scans" off (before, the lookup found nothing).
- A title that becomes "keep the server's poster, add overlays" gets them drawn
  on its current poster (by hand or a tag rule), once after the upgrade for
  every such title with none, but never on Simposter's own poster and never by
  an import that draws them itself.
- MediUX plans no longer wait for the editor's Apply; old waits are sent.
- The plan card says why the poster looks the way it does."""
import time

import _harness
from _harness import db
from backend import design_preset, mediux_first, overlay_only, poster_mode, poster_plan


def setup_group(**group):
    ui = db.get_ui_settings() or {}
    g = {"id": "gt", "name": "TV", "mediaType": "tv", "members": [{"serverId": "jellyfin-1", "libraryId": "L2"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj", "autoGenerateEnabled": False}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("pj", "ovp")


def test_overlays_use_design_preset_with_scans_off():
    setup_group()
    db.get_last_plex_send_preset = lambda *a, **k: None
    assert overlay_only._group_auto_generate("jellyfin-1", "L2", "tv") is None  # scans still need it on
    found = overlay_only.resolve_preset({}, "tv", 1, "jellyfin-1", "L2")
    assert found and found["preset_id"] == "pj" and found["source"] == "auto_generate", found
    assert overlay_only.overlay_design_preset("jellyfin-1", "L2", "tv")["preset_id"] == "pj"
    # The library's overlay preset still comes first.
    setup_group(mediuxOverlayPresetId="ovp")
    assert overlay_only.resolve_preset({}, "tv", 1, "jellyfin-1", "L2")["preset_id"] == "ovp"
    # No design preset: still nothing.
    setup_group(autoGeneratePresetId=None)
    assert overlay_only.resolve_preset({}, "tv", 1, "jellyfin-1", "L2") is None


def test_first_draw_queue_skips_drawn_and_changed_titles():
    calls = []
    real = (overlay_only.on_external_poster, overlay_only.has_drawn, poster_mode.effective_for_item, overlay_only._is_tv)
    drawn = {("plex-1", "2")}
    overlay_only.on_external_poster = lambda sid, rk, si, notify=True, skip_if_ours=False: (
        calls.append((sid, rk, notify, skip_if_ours)) or {"status": "ok"})
    overlay_only.has_drawn = lambda sid, rk: (sid, rk) in drawn
    poster_mode.effective_for_item = lambda sid, rk, lib, is_tv, **k: ("leave_alone" if rk == "3" else "overlay_only", "")
    overlay_only._is_tv = lambda rk: True
    try:
        n = overlay_only.queue_first_draw([("plex-1", "1"), ("plex-1", "2"), ("plex-1", "3"), ("plex-1", "1")], delay=0)
        assert n == 3, n
        for _ in range(50):
            if not overlay_only._first_seen:
                break
            time.sleep(0.1)
        assert calls == [("plex-1", "1", True, True)], calls
    finally:
        (overlay_only.on_external_poster, overlay_only.has_drawn, poster_mode.effective_for_item,
         overlay_only._is_tv) = real


def test_hand_set_plan_draws_but_imports_do_not():
    setup_group()
    queued = []
    real = (overlay_only.queue_first_draw, poster_mode._member_copies, mediux_first.on_mode_change)
    overlay_only.queue_first_draw = lambda copies, delay=60.0: queued.append(list(copies)) or len(copies)
    poster_mode._member_copies = lambda g, mt, it, iid: [("jellyfin-1", "k" + iid, 1, "L2")]
    mediux_first.on_mode_change = lambda *a, **k: None
    try:
        poster_mode.set_manual("gt", "tv", [{"tmdb_id": 1, "tvdb_id": 11}], "overlay_only")
        assert queued == [], queued  # an import draws its own overlays
        poster_mode.set_manual("gt", "tv", [{"tmdb_id": 2, "tvdb_id": 22}], "overlay_only", draw_overlays=True)
        assert queued == [[("jellyfin-1", "k22")]], queued
    finally:
        overlay_only.queue_first_draw, poster_mode._member_copies, mediux_first.on_mode_change = real


def test_first_draw_pass_finds_overlay_only_titles_without_overlays():
    setup_group()
    with db.get_db() as conn:
        conn.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, rule_mode, rule_reason) "
                     "VALUES ('gt','tv','tvdb','5','overlay_only','plex label \"Aura-poster\"')")
        conn.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, rule_mode, rule_reason) "
                     "VALUES ('gt','tv','tvdb','6','mediux_overlay','library default')")
        conn.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, manual_mode) "
                     "VALUES ('gt','tv','tvdb','7','overlay_only')")
        conn.commit()
    queued = []
    real = (overlay_only.queue_first_draw, poster_mode._member_copies, overlay_only.has_drawn)
    overlay_only.queue_first_draw = lambda copies, delay=60.0: queued.extend(copies) or len(copies)
    poster_mode._member_copies = lambda g, mt, it, iid: [("plex-1", "r" + iid, 1, "2")]
    overlay_only.has_drawn = lambda sid, rk: rk == "r7"
    try:
        assert overlay_only.first_draw_pass() == 1
        assert queued == [("plex-1", "r5")], queued
    finally:
        overlay_only.queue_first_draw, poster_mode._member_copies, overlay_only.has_drawn = real


def test_waiting_for_apply_is_sent():
    with db.get_db() as conn:
        conn.execute(mediux_first._PENDING)
        conn.execute("INSERT INTO mediux_first_pending VALUES ('gt','tv','tmdb:334653',CURRENT_TIMESTAMP)")
        conn.commit()
    sent = []
    real = mediux_first.queue
    mediux_first.queue = lambda gid, mt, tmdb, tvdb=None, **k: sent.append((gid, mt, tmdb, k.get("applied")))
    try:
        assert mediux_first.release_pending() == 1
        assert sent == [("gt", "tv", 334653, True)], sent
    finally:
        mediux_first.queue = real


def test_send_now_makes_only_design_posters():
    setup_group()
    poster_mode.set_manual("gt", "tv", [{"tmdb_id": 1, "tvdb_id": 11}], "full")
    poster_mode.set_manual("gt", "tv", [{"tmdb_id": 2, "tvdb_id": 22}], "leave_alone")
    done = []
    real = (poster_mode._member_copies, poster_plan.reconcile)
    poster_mode._member_copies = lambda g, mt, it, iid: [("plex-1", "r" + iid, 1, "2")]
    poster_plan.reconcile = lambda sid, rk, lib, is_tv: done.append(rk) or {"status": "done"}
    try:
        n = poster_mode.send_now("gt", "tv", [{"tmdb_id": 1, "tvdb_id": 11}, {"tmdb_id": 2, "tvdb_id": 22}])
        assert n == 1
        for _ in range(30):
            if done:
                break
            time.sleep(0.1)
        assert done == ["r11"], done
    finally:
        poster_mode._member_copies, poster_plan.reconcile = real


def test_why_line():
    plan = {"poster": "server", "overlays": True, "reason": 'plex label "Aura-poster"', "origin": "rule",
            "overlay_preset": {"preset_name": "pj"}}
    real = overlay_only.has_drawn
    overlay_only.has_drawn = lambda sid, rk: False
    try:
        line = poster_plan.why(plan, "plex-1", "9")
    finally:
        overlay_only.has_drawn = real
    assert line.startswith('Tag rule (plex label "Aura-poster"): keeps the server\'s poster'), line
    assert "adds overlays from pj" in line and "aren't drawn on it yet" in line, line
    plan = {"poster": "mediux", "overlays": True, "reason": "library default", "origin": "rule",
            "mediux": {"pick": "ranked"}, "overlay_preset": {"preset_name": "pj"},
            "design_preset": {"preset_name": "pj"}, "now": None}
    from backend import mediux_client
    real_on = mediux_client.is_enabled
    mediux_client.is_enabled = lambda: True
    try:
        line = poster_plan.why(plan, "plex-1", "9")
        assert line.startswith("Library default: the poster comes from your highest-ranked MediUX creator"), line
        assert "else pj, with overlays from pj." in line, line
        # v2.2.0: no backup design: the server's poster is kept; MediUX off says so.
        line = poster_plan.why(dict(plan, design_preset=None), "plex-1", "9")
        assert "else the server's poster is kept" in line, line
        mediux_client.is_enabled = lambda: False
        line = poster_plan.why(plan, "plex-1", "9")
        assert "MediUX is off in Settings, Artwork sources" in line, line
    finally:
        mediux_client.is_enabled = real_on
    assert poster_plan.why({"poster": "design", "reason": "manual", "design_preset": {"preset_name": "pj"}},
                           "plex-1", "9") == "Set by hand: Simposter design with pj."


if __name__ == "__main__":
    _harness.run([test_overlays_use_design_preset_with_scans_off, test_first_draw_queue_skips_drawn_and_changed_titles,
                  test_hand_set_plan_draws_but_imports_do_not, test_first_draw_pass_finds_overlay_only_titles_without_overlays,
                  test_waiting_for_apply_is_sent, test_send_now_makes_only_design_posters, test_why_line])
