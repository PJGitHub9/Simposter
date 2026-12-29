"""v2.2.0 release 1 (quiet gaps): cases where overlays or a poster were
dropped with no message.

- An unset MediUX "If missing" falls back to the library's design preset
  whether scans make posters or not. Library-wide sweeps (the daily MediUX
  check, the pass after a scan) keep the older rule, so titles skipped before
  wait for their own trigger instead of all being sent at once."""
import time

import _harness
from _harness import db
from backend import art_plan, design_preset
from backend import mediux_first as mx
import test_mediux_first as tmx

REAL = {"queue": mx.queue, "refresh": mx.refresh, "mediux_fallback": design_preset.mediux_fallback,
        "nudge": mx.nudge}


def setup(**group):
    ui = db.get_ui_settings() or {}
    g = {"id": "gm", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "libp", "autoGenerateEnabled": False}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "fbp", "ovp")
    return g


def test_unset_fallback_uses_design_preset():
    g = setup()
    lib = {"template_id": "uniformlogo", "preset_id": "libp"}
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie") == lib
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) is None
    p = art_plan.from_legacy(dict(g, posterModeDefault="mediux"), {})
    assert p["poster"]["waiting"] == "design" and p["poster"]["waitingPresetId"] == "libp", p["poster"]
    # Saved in the plan box as "Keep the server's": never the design preset.
    setup(mediuxFallbackPresetId="none")
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie") is None
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) is None
    # Scans on: both rules give the design preset.
    setup(autoGenerateEnabled=True)
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "movie", legacy_unset=True) == lib


def test_queue_merge_prefers_targeted():
    runs = []
    mx.refresh = lambda *a, **k: runs.append(k.get("sweep")) or {}
    try:
        REAL["queue"]("g", "tv", 1, None, delay=0.2, sweep=True)
        REAL["queue"]("g", "tv", 1, None, delay=0.2)            # a webhook for the same title meanwhile
        REAL["queue"]("g", "tv", 2, None, delay=0.2, sweep=True)
        for _ in range(30):
            if len(runs) >= 2:
                break
            time.sleep(0.1)
        assert sorted(runs, key=str) == [False, True], runs
    finally:
        mx.refresh = REAL["refresh"]


def test_sweep_keeps_old_fallback():
    tmx.setup([tmx.show_set("w", "willtong93", seasons=(1,))], seasons=(1, 2))
    seen = []
    design_preset.mediux_fallback = lambda *a, **k: seen.append(k.get("legacy_unset")) or None
    try:
        mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True, sweep=True)
        assert seen and all(seen), seen
        seen.clear()
        mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)
        assert seen and not any(seen), seen
    finally:
        design_preset.mediux_fallback = REAL["mediux_fallback"]


def test_sweeps_are_marked():
    """The daily check and the pass after a scan are sweeps; other callers aren't."""
    calls = []
    mx.refresh = lambda *a, **k: calls.append(("refresh", k.get("sweep"))) or {"sent": [], "skipped": ""}
    mx.queue = lambda *a, **k: calls.append(("queue", k.get("sweep")))
    mx.titles = lambda: [("g", "movie", "tmdb", "5")]
    mx.card_titles = lambda: []
    mx.backdrop_titles = lambda: []
    mx.thumb_titles = lambda: []
    mx._ask = lambda *a, **k: False
    from backend import mediux_client
    mediux_client.changes_since = lambda since, until=None: {"sets": set(), "entities": set(), "names": set(),
                                                             "incomplete": True}
    mx._feed_changes = lambda full: ({}, None)
    try:
        mx.check_all()
        mx.after_scan()
        assert calls == [("refresh", True), ("queue", True)], calls
    finally:
        mx.refresh, mx.queue = REAL["refresh"], REAL["queue"]


def _mediux_overlay_title(sets, seasons=()):
    mx._ov_tried.clear()
    tmx.setup(sets, seasons=seasons, mode="mediux_overlay")


def _overlays_missing_run(sweep):
    _mediux_overlay_title([tmx.show_set("w", "willtong93")])
    real = mx.overlay_preset
    mx.overlay_preset = lambda *a, **k: None
    try:
        return mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True, sweep=sweep)
    finally:
        mx.overlay_preset = real


def test_overlays_missing_still_sends_mediux():
    out = _overlays_missing_run(sweep=False)
    assert tmx.SENT == [("willtong93", [-1], False)], tmx.SENT
    assert any("sent without overlays" in e for e in out["errors"]), out


def test_overlays_missing_sweep_sends_nothing():
    out = _overlays_missing_run(sweep=True)
    assert tmx.SENT == [], tmx.SENT
    assert any("no overlays to draw" in e for e in out["errors"]), out


def _keep_server_run(sweep, times=1):
    from backend import overlay_only
    _mediux_overlay_title([tmx.show_set("w", "willtong93", poster=False)])
    drawn = []
    real = (mx.overlay_preset, overlay_only.apply_for_title)
    mx.overlay_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "ovp", "preset_name": "ovp",
                                         "source": "library"}
    overlay_only.apply_for_title = lambda *a, **k: drawn.append((a[4], a[5], k.get("include_series"),
                                                                 k.get("include_seasons"))) or {
        "status": "ok", "results": [{"status": "ok", "season_index": None}]}
    design_preset.mediux_fallback = lambda *a, **k: None   # "Keep the server's"
    outs = []
    try:
        for _ in range(times):
            outs.append(mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True, sweep=sweep))
    finally:
        mx.overlay_preset, overlay_only.apply_for_title = real
        design_preset.mediux_fallback = REAL["mediux_fallback"]
    return drawn, outs


def test_keep_server_with_overlays_draws_once():
    drawn, outs = _keep_server_run(sweep=False, times=2)
    assert drawn == [("uniformlogo", "ovp", True, False)], drawn
    assert mx._pieces(tmx.GID, "tv", "tmdb:1399")[-1] == mx.SERVER_OV
    assert outs[0]["template"] == ["poster (overlays on the server's poster)"], outs[0]
    # The plan card says what happened.
    from backend import poster_plan
    now = poster_plan._now({"mode": "mediux_overlay"}, "tv-p", tmx.GID, "tv", "tmdb:1399")
    assert now and "server's poster was kept" in now["text"], now


def test_keep_server_with_overlays_sweep_draws_nothing():
    drawn, outs = _keep_server_run(sweep=True)
    assert drawn == [], drawn


def _webhook_overlay(rule_preset=None, preset_id="pj"):
    from backend import overlay_only, piece_plan
    from backend.api import webhook_helpers as wh
    got = []
    real = (overlay_only.apply_for_title, piece_plan.title_rule, db.get_last_plex_send_preset,
            mx.library_overlay, overlay_only.overlay_design_preset)
    overlay_only.apply_for_title = lambda *a, **k: got.append((a[4], a[5])) or {"status": "ok", "results": [{}]}
    piece_plan.title_rule = lambda *a, **k: ({"mode": "overlay_only", "overlayPresetId": rule_preset}
                                             if rule_preset else None)
    db.get_last_plex_send_preset = lambda *a, **k: None
    mx.library_overlay = lambda *a, **k: None
    overlay_only.overlay_design_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "libdesign"}
    try:
        stop = wh._handle_poster_mode("overlay_only", "plex-1", "77", "2", False, "uniformlogo", preset_id, True,
                                      tmdb_id=5)
    finally:
        (overlay_only.apply_for_title, piece_plan.title_rule, db.get_last_plex_send_preset,
         mx.library_overlay, overlay_only.overlay_design_preset) = real
    assert stop is True
    return got


def test_webhook_overlay_uses_rule_overlay_first():
    """The same overlays as the first draw and drift: the rule's overlay preset beats the design preset."""
    assert _webhook_overlay(rule_preset="ovp") == [("uniformlogo", "ovp")]


def test_webhook_overlay_uses_url_preset_last():
    """Nothing else known: the preset the webhook came with (an old per-preset address, or the design preset)."""
    assert _webhook_overlay() == [("uniformlogo", "pj")]
    # No preset with the webhook either: the library's design preset, as the first draw does.
    assert _webhook_overlay(preset_id=None) == [("uniformlogo", "libdesign")]


def test_new_jellyfin_item_uses_rule_overlay():
    from backend import auto_generate, overlay_only, piece_plan
    got = []
    real = (overlay_only.apply_for_title, piece_plan.title_rule, db.poster_already_sent, mx.library_overlay)
    overlay_only.apply_for_title = lambda *a, **k: got.append(a[5]) or {"status": "ok", "results": []}
    piece_plan.title_rule = lambda *a, **k: {"mode": "overlay_only", "overlayPresetId": "ovp"}
    db.poster_already_sent = lambda *a, **k: False
    results = {"processed": 0, "skipped": 0, "failed": 0}
    try:
        auto_generate._overlay_only_new_item("jellyfin-1", "L1", "movie", {"rating_key": "j1", "title": "X", "tmdb_id": 5},
                                             {"template_id": "uniformlogo", "preset_id": "cfgp"}, results)
        assert got == ["ovp"], got
        piece_plan.title_rule = lambda *a, **k: None
        mx.library_overlay = lambda *a, **k: None
        auto_generate._overlay_only_new_item("jellyfin-1", "L1", "movie", {"rating_key": "j2", "title": "Y", "tmdb_id": 6},
                                             {"template_id": "uniformlogo", "preset_id": "cfgp"}, results)
        assert got == ["ovp", "cfgp"], got
    finally:
        overlay_only.apply_for_title, piece_plan.title_rule, db.poster_already_sent, mx.library_overlay = real


def test_ui_setting_read():
    import os
    from backend.api import webhook_helpers as wh
    os.environ.pop("WEBHOOK_AUTO_SEND", None)
    ui = db.get_ui_settings() or {}
    ui["automation"] = {"webhookAutoSend": False}
    db.save_ui_settings(ui)
    assert wh.webhook_auto_send() is False
    ui["automation"] = {}
    db.save_ui_settings(ui)
    assert wh.webhook_auto_send() is True


def test_env_wins_over_ui():
    import os
    from backend.api import webhook_helpers as wh
    from backend.config import settings
    ui = db.get_ui_settings() or {}
    ui["automation"] = {"webhookAutoSend": True}
    db.save_ui_settings(ui)
    real = settings.WEBHOOK_AUTO_SEND
    os.environ["WEBHOOK_AUTO_SEND"] = "false"
    settings.WEBHOOK_AUTO_SEND = False
    try:
        assert wh.webhook_auto_send() is False
    finally:
        os.environ.pop("WEBHOOK_AUTO_SEND", None)
        settings.WEBHOOK_AUTO_SEND = real


def test_gate_nudges_are_sweeps_unless_targeted():
    """Overlay Refresh, drift, the retry queue and batches reach MediUX titles
    through gate(); those are sweeps. A webhook or a new item is targeted."""
    from backend import poster_mode
    tmx.setup([tmx.show_set("w", "willtong93")], seasons=())
    queued = []
    mx.queue = lambda *a, **k: queued.append(k.get("sweep"))
    mx.nudge = REAL["nudge"]
    try:
        poster_mode.gate("plex-1", "tv-p", "2", True)
        poster_mode.gate("plex-1", "tv-p", "2", True, targeted=True)
        assert queued == [True, False], queued
    finally:
        mx.queue = REAL["queue"]


def test_saving_the_plan_box_keeps_unset_fallback_unset():
    """Shown as the design preset, but saved back as unset, so sweeps keep the older rule."""
    g = {"id": "g", "mediaType": "tv", "members": [], "posterModeDefault": "mediux_overlay",
         "autoGenerateEnabled": False, "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj",
         "mediuxFallbackPresetId": None}
    plan = art_plan.from_legacy(g, {})
    art_plan.apply(g, {}, plan)
    assert g["mediuxFallbackPresetId"] is None, g
    # Picking another preset (or Keep the server's) is stored.
    plan["poster"]["waitingPresetId"] = "other"
    art_plan.apply(g, {}, plan)
    assert g["mediuxFallbackPresetId"] == "other"
    plan["poster"]["waiting"] = "server"
    art_plan.apply(g, {}, plan)
    assert g["mediuxFallbackPresetId"] == "none"


def test_failed_server_overlay_draw_is_not_marked():
    from backend import overlay_only
    _mediux_overlay_title([tmx.show_set("w", "willtong93", poster=False)])
    calls = []
    real = (mx.overlay_preset, overlay_only.apply_for_title)
    mx.overlay_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "ovp"}
    overlay_only.apply_for_title = lambda *a, **k: calls.append(1) or {
        "status": "error", "results": [{"status": "error", "season_index": None}]}
    design_preset.mediux_fallback = lambda *a, **k: None
    try:
        out = mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)
        assert -1 not in mx._pieces(tmx.GID, "tv", "tmdb:1399"), mx._pieces(tmx.GID, "tv", "tmdb:1399")
        assert not out["template"] and out["errors"], out
        mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)
        assert len(calls) == 2   # tried again on the next targeted run
    finally:
        mx.overlay_preset, overlay_only.apply_for_title = real
        design_preset.mediux_fallback = REAL["mediux_fallback"]


def test_add_overlays_resend_tried_once_per_preset():
    """A piece sent without overlays is sent again with them once; a failed try isn't repeated for the same preset."""
    _mediux_overlay_title([tmx.show_set("w", "willtong93")])
    real = mx.overlay_preset
    mx.overlay_preset = lambda *a, **k: None
    mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)          # sent bare
    tmx.SENT.clear()
    import backend.mediux_follow as mf
    real_import = mf._import_posters
    mf._import_posters = lambda *a, **k: tmx.SENT.append("try")       # fails: follows nothing new
    mx.overlay_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "ovp"}
    try:
        mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)
        mx.refresh(tmx.GID, "tv", 1399, 383203, ask_mediux=True)
        assert tmx.SENT == ["try"], tmx.SENT
    finally:
        mx.overlay_preset, mf._import_posters = real, real_import


TESTS = [test_unset_fallback_uses_design_preset, test_queue_merge_prefers_targeted, test_sweep_keeps_old_fallback,
         test_overlays_missing_still_sends_mediux, test_overlays_missing_sweep_sends_nothing,
         test_keep_server_with_overlays_draws_once, test_keep_server_with_overlays_sweep_draws_nothing,
         test_webhook_overlay_uses_rule_overlay_first, test_webhook_overlay_uses_url_preset_last,
         test_new_jellyfin_item_uses_rule_overlay, test_ui_setting_read, test_env_wins_over_ui,
         test_gate_nudges_are_sweeps_unless_targeted, test_saving_the_plan_box_keeps_unset_fallback_unset,
         test_failed_server_overlay_draw_is_not_marked, test_add_overlays_resend_tried_once_per_preset,
         test_sweeps_are_marked]

if __name__ == "__main__":
    _harness.run(TESTS)
