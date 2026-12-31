"""v2.2.0-beta.31: an overlay or title card preset edit only re-checks the title
cards it can change. Each card's record keeps the overlays that drew on it and
the values their rules checked (outside the signature), an unchanged card is
settled without reading its clean copy, and a redraw that comes out byte for
byte the same isn't sent again."""
import _harness
from _harness import db
import test_title_card_overlays as base
from backend import overlay_refresh, title_card_overlays as tco

EP1_ONLY = {"type": "text_label", "text": "FIRST", "position_x": 0.5, "position_y": 0.9, "font_size": 50,
            "text_color": "#ffffff", "conditions": [{"field": "episode", "op": "eq", "value": 1}]}
EVERY = dict(base.BADGE)


def setup_two():
    """Preset with two overlays: "ov1" (every episode) and "ov2" (episode 1 only)."""
    base.setup()
    db.save_overlay_config("ov1", "Episode code", [EVERY])
    db.save_overlay_config("ov2", "First episode", [dict(EP1_ONLY)])
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": ["ov1", "ov2"],
                                                           "overlay_config_ids_below": []})
    counts, _ = base.run()
    assert counts["updated"] == 2, counts


def keys(found):
    return sorted(k.rsplit(":", 1)[1] for g in found for k in g["keys"])


def test_records_keep_drawn_overlays_and_checked_values():
    setup_two()
    rows = tco._rows("jellyfin-1")
    assert rows["e11"]["drawn"] == ["ov1", "ov2"] and rows["e12"]["drawn"] == ["ov1"], rows
    assert rows["e11"]["facts"].get("episode") == ["1"] and rows["e12"]["facts"].get("episode") == ["2"]
    assert rows["e11"]["sent_hash"] and rows["e12"]["sent_hash"]


def test_unchanged_run_reads_no_clean_copy():
    setup_two()
    reads = []
    keep = tco._read_clean
    tco._read_clean = lambda sid, key: reads.append(key) or keep(sid, key)
    try:
        base.UPLOADS.clear(); base.DOWNLOADS.clear()
        counts, items = base.run()
    finally:
        tco._read_clean = keep
    assert counts["unchanged"] == 2 and not base.UPLOADS and not base.DOWNLOADS and not reads, (counts, reads)


def test_overlay_edit_lists_only_cards_it_can_change():
    setup_two()
    # ov2 only drew on episode 1; a restyle can't change episode 2's card.
    found = tco.by_overlay("ov2")
    assert keys(found) == ["e11"], found
    assert found[0]["skipped"] == 0  # same show: still listed for its other episode
    # Its rule now matches episode 2 instead: both cards can change (1 stops, 2 starts).
    db.save_overlay_config("ov2", "First episode", [{**EP1_ONLY, "conditions": [
        {"field": "episode", "op": "eq", "value": 2}]}])
    assert keys(tco.by_overlay("ov2")) == ["e11", "e12"]
    # ov1 draws everywhere: every card.
    assert keys(tco.by_overlay("ov1")) == ["e11", "e12"]


def test_overlay_that_matches_nothing_lists_no_show():
    setup_two()
    db.save_overlay_config("ov3", "Never", [{**EP1_ONLY, "conditions": [{"field": "episode", "op": "eq", "value": 9}]}])
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": ["ov1", "ov2", "ov3"],
                                                           "overlay_config_ids_below": []})
    base.run()
    db.save_overlay_config("ov3", "Never", [{**EP1_ONLY, "text": "NINE",
                                             "conditions": [{"field": "episode", "op": "eq", "value": 9}]}])
    assert tco.by_overlay("ov3") == []


def test_unknown_value_or_old_record_is_always_checked():
    setup_two()
    # A rule on a value the cards' records don't have: can't tell, so checked.
    db.save_overlay_config("ov2", "First episode", [{**EP1_ONLY, "conditions": [
        {"field": "video_codec", "op": "eq", "value": "hevc"}]}])
    assert keys(tco.by_overlay("ov2")) == ["e11", "e12"]
    # Records from before beta.30 (no drawn/facts): checked as before.
    with db.get_db() as c:
        c.execute("UPDATE title_card_overlays SET drawn = NULL, facts = NULL")
        c.commit()
    db.save_overlay_config("ov2", "First episode", [dict(EP1_ONLY)])
    assert keys(tco.by_overlay("ov2")) == ["e11", "e12"]


def test_group_or_suppress_overlay_checks_every_card():
    setup_two()
    db.save_overlay_config("ov2", "First episode", [{**EP1_ONLY, "group": "g", "weight": 1}])
    assert keys(tco.by_overlay("ov2")) == ["e11", "e12"]


def test_edit_refresh_redraws_only_the_listed_card():
    setup_two()
    db.save_overlay_config("ov2", "First episode", [{**EP1_ONLY, "position_y": 0.5}])  # moved
    found = tco.by_overlay("ov2")
    base.UPLOADS.clear()
    group = db.get_ui_settings()["libraryGroups"][0]
    counts = tco.run_for_group(group, "apply", only=tco.parse_keys(found[0]["keys"]))
    assert [k for k, _ in base.UPLOADS] == ["e11"] and counts["updated"] == 1, (counts, base.UPLOADS)


def test_same_bytes_are_not_sent_again():
    setup_two()
    # A signature change that draws exactly the same picture (record says otherwise).
    with db.get_db() as c:
        c.execute("UPDATE title_card_overlays SET signature = 'old' WHERE item_id = 'e11'")
        c.commit()
    base.UPLOADS.clear()
    counts, _ = base.run()
    assert not base.UPLOADS and counts["unchanged"] == 2, (counts, base.UPLOADS)
    assert tco._rows("jellyfin-1")["e11"]["signature"] != "old"


def test_preset_change_lists_only_affected_cards():
    setup_two()
    old = {"ids": ["ov1", "ov2"], "below": []}
    # Nothing changed in the list: nothing to refresh.
    assert tco.by_preset("cardp", old) == []
    # ov2 taken out: only the card it drew on.
    db.save_preset("titlecard", "cardp", "Card overlays", {"overlay_config_ids": ["ov1"], "overlay_config_ids_below": []})
    assert keys(tco.by_preset("cardp", old)) == ["e11"]
    # Without the old list (older app): every card, as before.
    assert keys(tco.by_preset("cardp")) == ["e11", "e12"]


def test_card_only_run_skips_poster_housekeeping():
    setup_two()
    calls = []
    keep = overlay_refresh.adopt_group_copies, overlay_refresh.restore_parked
    overlay_refresh.adopt_group_copies = lambda g: calls.append("adopt") or 0
    overlay_refresh.restore_parked = lambda pairs: calls.append("restore") or {}
    try:
        overlay_refresh.run_group("g-tv", True, only_keys=[tco.item_key("jellyfin-1", "show-1", "e11")])
    finally:
        overlay_refresh.adopt_group_copies, overlay_refresh.restore_parked = keep
    assert calls == [], calls


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
