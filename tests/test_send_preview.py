"""v2.3 library pages: POST /api/send-preview says what a bulk action would do,
from the database only. Nothing is sent, rendered or changed."""
import _harness
from _harness import db
from backend import poster_mode
from backend.api import send_preview as sp

G = "gmv"
RULES = [{"source": "plex_label", "value": "AURA", "mode": "leave_alone"},
         {"source": "plex_label", "value": "mx", "mode": "mediux_overlay"},
         {"source": "plex_label", "value": "ov", "mode": "overlay_only"}]
MOVIES = [("1", 101, '["AURA"]'), ("2", 102, '["mx"]'), ("3", 103, '["ov"]'), ("4", 104, '[]')]


def setup(design=False):
    ui = db.get_ui_settings() or {}
    group = {"id": G, "name": "Movies", "mediaType": "movie",
             "members": [{"serverId": "plex-1", "libraryId": "1"}], "posterModeRules": RULES}
    if design:
        # A group with a Plex library keeps its design preset on that library's mapping.
        plex = ui.setdefault("plex", {})
        plex["libraryMappings"] = [{"id": "1", "title": "Movies", "autoGenerateEnabled": True,
                                    "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj"}]
    ui["libraryGroups"] = [group]
    db.save_ui_settings(ui)
    db.save_preset("uniformlogo", "pj", "PJ design", {})
    with db.get_db() as c:
        for rk, tmdb, labels in MOVIES:
            c.execute("INSERT INTO movie_cache (rating_key, library_id, title, year, tmdb_id, labels_json) "
                      "VALUES (?,?,?,?,?,?)", (rk, "1", f"Movie {rk}", 2020, tmdb, labels))
        c.commit()
    poster_mode.evaluate_group(G)


def preview(action, mode=None):
    res = sp.api_send_preview(sp.SendPreviewRequest(
        library_id="1", action=action, mode=mode,
        items=[{"key": rk, "tmdb_id": t, "title": f"Movie {rk}"} for rk, t, _ in MOVIES]))
    res["by"] = {i["key"]: i for i in res["items"]}
    return res


def snapshot():
    with db.get_db() as c:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {n: [tuple(r) for r in c.execute(f"SELECT * FROM {n}")]
                for n in ("poster_modes", "overlay_state", "poster_history") if n in names}


def test_send_without_a_design_preset():
    setup()
    r = preview("send")
    assert r["by"]["1"]["group"] == "skip" and "AURA" in r["by"]["1"]["reason"]
    assert r["by"]["2"]["group"] == "check"
    assert r["by"]["3"]["group"] == "skip"  # no overlay preset known
    assert r["by"]["4"]["group"] == "skip" and "design preset" in r["by"]["4"]["reason"]
    assert [c["rating_key"] for c in r["calls"]] == ["2"]
    assert [s["id"] for s in r["servers"]] == ["plex-1"]


def test_send_with_a_design_preset():
    setup(design=True)
    r = preview("send")
    assert r["by"]["4"]["group"] == "change" and "PJ design" in r["by"]["4"]["reason"]
    assert "4" in [c["rating_key"] for c in r["calls"]] and "1" not in [c["rating_key"] for c in r["calls"]]


def test_set_plan_says_what_sends():
    setup()
    r = preview("set-plan", "leave_alone")
    assert r["by"]["4"]["group"] == "change" and not r["by"]["4"]["sends"]
    assert not r["sends"] and not r["servers"]
    r = preview("set-plan", "mediux")
    assert r["by"]["4"]["group"] == "check" and r["by"]["4"]["sends"]
    r = preview("set-plan", None)
    assert all(i["group"] == "same" for i in r["items"])


def test_recheck_and_fix_take_only_what_has_something_to_do():
    setup()
    db.upsert_overlay_state({"server_id": "plex-1", "rating_key": "3", "season_index": -1, "media_type": "movie",
                             "library_id": "1", "tmdb_id": 103, "template_id": "uniformlogo", "preset_id": "pj",
                             "options": {"overlay_config_ids": ["o1"]}, "summary": [], "signature": "s"})
    r = preview("recheck")
    assert r["by"]["3"]["group"] == "check" and len(r["keys"]) == 1
    assert r["by"]["4"]["group"] == "skip" and r["by"]["1"]["group"] == "skip"
    r = preview("fix-overlays")
    assert r["by"]["1"]["group"] == "skip" and r["by"]["4"]["group"] == "skip"


def test_preview_changes_nothing():
    setup(design=True)
    before = snapshot()
    for action, mode in (("send", None), ("fix-overlays", None), ("recheck", None), ("set-plan", "overlay_only")):
        preview(action, mode)
    assert snapshot() == before


if __name__ == "__main__":
    _harness.run([test_send_without_a_design_preset, test_send_with_a_design_preset, test_set_plan_says_what_sends,
                  test_recheck_and_fix_take_only_what_has_something_to_do, test_preview_changes_nothing])
