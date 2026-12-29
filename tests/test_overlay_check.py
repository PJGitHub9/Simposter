"""v2.2.0 release 2: a title that should have overlays but doesn't is flagged
with a reason, a Fix and a "This is fine". Hand-set plans note who set them
(set_by), so an old MediUX import that switched overlays off is flagged but a
choice made in the editor is not. A title's own "If missing" beats the rule
and the library."""
import _harness
from _harness import db
from backend import design_preset, overlay_check, poster_mode

GID = "gt"


def ids(n):
    return [{"tmdb_id": n, "tvdb_id": n * 10}]


def test_set_by_is_stored_and_cleared():
    poster_mode.set_manual(GID, "tv", ids(1), "leave_alone", set_by="import")
    with db.get_db() as c:
        r = c.execute("SELECT manual_mode, set_by FROM poster_modes WHERE item_id='10'").fetchone()
    assert tuple(r) == ("leave_alone", "import"), tuple(r)
    poster_mode.set_manual(GID, "tv", ids(1), None)
    with db.get_db() as c:
        r = c.execute("SELECT set_by FROM poster_modes WHERE item_id='10'").fetchone()
    assert r is None or r[0] is None


def _status(**kw):
    base = dict(mode="mediux_overlay", reason="library default", set_by=None, rule_plan=("mediux_overlay", "library default"),
                follow=None, src="mediux", poster_ov=None, mx_piece="mediux")
    base.update(kw)
    return overlay_check.status(**base)


def test_hand_set_no_overlays_not_flagged():
    assert _status(mode="leave_alone", reason="manual", set_by="editor", src="server") is None
    assert _status(mode="leave_alone", reason="manual", set_by=None, src="server") is None
    assert _status(mode="mediux", reason="manual", set_by="list") is None
    # MediUX with no overlays is a normal choice.
    assert _status(mode="mediux", reason="library default", rule_plan=("mediux", "library default")) is None


def test_old_import_flagged_new_import_not():
    follow = {"creator": "willtong93", "overlays": False}
    s = _status(mode="leave_alone", reason="manual", set_by="import_legacy", follow=follow, src="mediux_set")
    assert s and s["code"] == "imported", s
    assert _status(mode="leave_alone", reason="manual", set_by="import", follow=follow, src="mediux_set") is None


def test_reasons():
    assert _status()["code"] == "no_overlays"
    assert _status(src="server", mx_piece=None)["code"] == "mediux_waiting"
    s = _status(mode="overlay_only", rule_plan=("overlay_only", "plex label X"), src="server", mx_piece=None)
    assert s["code"] == "not_drawn", s
    # Overlays on record, a design or a hand send: nothing to flag.
    assert _status(poster_ov="pj") is None
    assert _status(src="design") is None and _status(src="by_hand") is None


def test_dismiss_until_plan_changes():
    key = "tmdb:1"
    overlay_check.dismiss(GID, "tv", [key], {key: ("mediux_overlay", "library default")})
    assert overlay_check.dismissed(GID, "tv")[key] == ("mediux_overlay", "library default")
    assert overlay_check.is_dismissed(overlay_check.dismissed(GID, "tv"), key, "mediux_overlay", "library default")
    assert not overlay_check.is_dismissed(overlay_check.dismissed(GID, "tv"), key, "overlay_only", "plex label X")


def test_title_if_missing_wins():
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": "gm", "name": "Movies", "mediaType": "movie",
                            "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
                            "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "libp",
                            "mediuxFallbackPresetId": "fbp"}]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "fbp", "own")
    fb = lambda: design_preset.mediux_fallback("jellyfin-1", "L1", "movie", group_id="gm", item_key="tmdb:7")  # noqa: E731
    assert fb()["preset_id"] == "fbp"
    overlay_check.set_if_missing("gm", "movie", ["tmdb:7"], "preset:uniformlogo:own")
    assert fb()["preset_id"] == "own"
    overlay_check.set_if_missing("gm", "movie", ["tmdb:7"], "server")
    assert fb() is None
    overlay_check.set_if_missing("gm", "movie", ["tmdb:7"], None)
    assert fb()["preset_id"] == "fbp"
    assert overlay_check.if_missing("gm", "movie", "tmdb:7") is None


def _rows(code, mode="mediux_overlay", reason="library default"):
    return {"rules": [], "group_id": GID, "rows": {"k1": {
        "plan": {"mode": mode, "reason": reason},
        "overlays": {"missing": True, "reason": {"code": code, "text": overlay_check.TEXTS[code]}}}}}


def _fix(code, **kw):
    from backend import library_list, mediux_first, mediux_follow, overlay_only
    calls = []
    real = (library_list.rows_for, mediux_first.queue, mediux_follow.add_overlays, overlay_only.queue_first_draw,
            poster_mode.group_id_for, poster_mode._member_copies)
    library_list.rows_for = lambda *a, **k: _rows(code, **kw)
    mediux_first.queue = lambda *a, **k: calls.append(("mediux", k.get("resend"), k.get("sweep", False)))
    mediux_follow.add_overlays = lambda *a, **k: calls.append(("follow",)) or {"status": "ok", "errors": []}
    overlay_only.queue_first_draw = lambda copies, delay=0: calls.append(("draw", tuple(copies))) or len(copies)
    poster_mode.group_id_for = lambda s, l, m: GID
    poster_mode._member_copies = lambda g, mt, it, iid: [("plex-1", "r1", 1, "2")]
    try:
        out = library_list.fix_overlays("plex-1", "2", "tv", [{"key": "k1", "tmdb_id": 1, "tvdb_id": 10}])
    finally:
        (library_list.rows_for, mediux_first.queue, mediux_follow.add_overlays, overlay_only.queue_first_draw,
         poster_mode.group_id_for, poster_mode._member_copies) = real
    return out, calls


def test_fix_imported_turns_overlays_on():
    out, calls = _fix("imported", mode="leave_alone", reason="manual")
    assert calls == [("follow",)] and out["fixed"] == 1, (out, calls)


def test_fix_mediux_resends_targeted():
    out, calls = _fix("no_overlays")
    assert calls == [("mediux", True, False)] and out["fixed"] == 1, (out, calls)


def test_fix_not_drawn_draws():
    out, calls = _fix("not_drawn", mode="overlay_only", reason="plex label X")
    assert calls == [("draw", (("plex-1", "r1"),))] and out["fixed"] == 1, (out, calls)


def test_fine_dismisses_flagged_rows():
    from backend import library_list
    real = (library_list.rows_for, poster_mode.group_id_for)
    library_list.rows_for = lambda *a, **k: _rows("not_drawn", mode="overlay_only", reason="plex label X")
    poster_mode.group_id_for = lambda s, l, m: GID
    try:
        out = library_list.overlays_fine("plex-1", "2", "tv", [{"key": "k1", "tmdb_id": 1, "tvdb_id": 10}])
    finally:
        library_list.rows_for, poster_mode.group_id_for = real
    assert out == {"dismissed": 1}
    assert overlay_check.dismissed(GID, "tv")["tmdb:1"] == ("overlay_only", "plex label X")


def test_if_missing_api():
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend import mediux_first
    real = (mediux_first.is_on, mediux_first.queue)
    queued = []
    mediux_first.is_on = lambda *a, **k: True
    mediux_first.queue = lambda *a, **k: queued.append(a[2])
    try:
        c = TestClient(app)
        r = c.post("/api/poster-plan/if-missing", json={"group_id": "gm", "media_type": "movie",
                                                         "items": [{"tmdb_id": 7}], "value": "server"})
        assert r.status_code == 200 and r.json()["updated"] == 1, r.text
        assert overlay_check.if_missing("gm", "movie", "tmdb:7") == "server" and queued == [7]
        r = c.post("/api/poster-plan/if-missing", json={"group_id": "gm", "media_type": "movie",
                                                         "items": [{"tmdb_id": 7}], "value": "bogus"})
        assert r.status_code == 400
    finally:
        mediux_first.is_on, mediux_first.queue = real


TESTS = [test_set_by_is_stored_and_cleared, test_hand_set_no_overlays_not_flagged, test_old_import_flagged_new_import_not,
         test_reasons, test_dismiss_until_plan_changes, test_title_if_missing_wins,
         test_fix_imported_turns_overlays_on, test_fix_mediux_resends_targeted, test_fix_not_drawn_draws,
         test_fine_dismisses_flagged_rows, test_if_missing_api]

if __name__ == "__main__":
    _harness.run(TESTS)
