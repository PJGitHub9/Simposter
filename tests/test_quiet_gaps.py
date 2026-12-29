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

REAL = {"queue": mx.queue, "refresh": mx.refresh, "mediux_fallback": design_preset.mediux_fallback}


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


TESTS = [test_unset_fallback_uses_design_preset, test_queue_merge_prefers_targeted, test_sweep_keeps_old_fallback,
         test_sweeps_are_marked]

if __name__ == "__main__":
    _harness.run(TESTS)
