"""v1.9.104: season posters apart from the show poster (Library default and
rules), and a rule's other pieces (backdrop, thumb art, title cards)."""
import _harness
from _harness import db
from backend import piece_plan, poster_mode, design_preset, art_plan, auto_extras
from backend.api import webhooks
import backend.api.batch as batch

EXTRAS = piece_plan.extras  # test_send_after_rule_override replaces it

G = "gtv"


def setup(season=None, season_preset=None, rules=None, lib_preset="libp"):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "TV", "mediaType": "tv",
                            "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
                            "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": lib_preset,
                            "seasonSource": season, "seasonPresetId": season_preset,
                            "seasonTemplateId": "uniformlogo" if season_preset else None,
                            "posterModeRules": rules or []}]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: p in ("libp", "seasonp", "rulep")
    piece_plan._preset_ok = lambda t, p: p in ("libp", "seasonp", "rulep")
    poster_mode._resolve = lambda *a, **k: (G, "tv", ("tvdb", "5"))


def set_rule_reason(reason, mode="leave_alone"):
    with db.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS poster_modes (group_id TEXT, media_type TEXT, id_type TEXT, item_id TEXT, "
                     "manual_mode TEXT, rule_mode TEXT, rule_reason TEXT, tag_mode TEXT, tag_reason TEXT, updated_at TEXT, "
                     "PRIMARY KEY (group_id, media_type, id_type, item_id))")
        conn.execute("DELETE FROM poster_modes")
        conn.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, rule_mode, rule_reason) "
                     "VALUES (?, 'tv', 'tvdb', '5', ?, ?)", (G, mode, reason))
        conn.commit()


def test_season_choice_library_and_rule():
    setup()
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["source"] == "series"
    setup(season="server")
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["source"] == "server"
    setup(season="design", season_preset="seasonp")
    s = piece_plan.season("jellyfin-1", "9", "L1", True)
    assert (s["source"], s["preset_id"]) == ("design", "seasonp")
    # No season preset: the design preset; none at all: like the show poster.
    setup(season="design")
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["preset_id"] == "libp"
    setup(season="design", lib_preset=None)
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["source"] == "series"
    # A rule overrides the library; a rule without pieces doesn't.
    rules = [{"source": "plex_label", "value": "kids", "mode": "leave_alone",
              "pieces": {"season": {"source": "design", "presetId": "rulep"}}},
             {"source": "plex_label", "value": "plain", "mode": "overlay_only"}]
    setup(season="server", rules=rules)
    set_rule_reason('plex label "kids"')
    s = piece_plan.season("jellyfin-1", "9", "L1", True)
    assert (s["source"], s["preset_id"], s["from"]) == ("design", "rulep", "rule")
    set_rule_reason('plex label "plain"', "overlay_only")
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["source"] == "server"
    set_rule_reason(poster_mode.DEFAULT_REASON)
    assert piece_plan.season("jellyfin-1", "9", "L1", True)["source"] == "server"


def test_rule_extras():
    rules = [{"source": "arr_tag", "value": "anime", "mode": "full",
              "pieces": {"backdrop": {"send": False}, "thumb": {"send": True, "presetId": "th"},
                         "titlecard": {"send": True, "presetId": "tc"}}}]
    setup(rules=rules)
    set_rule_reason('sonarr tag "anime"', "full")
    ov = piece_plan.extras("jellyfin-1", "9", "L1", True)
    assert ov == {"backdrop": False, "thumb": True, "thumb_preset_id": "th", "thumb_overlay_preset_id": None, "cards": True, "card_preset_id": "tc",
                  "card_overlay_preset_id": None, "backdrop_source": None, "thumb_source": None,
                  "card_source": None, "card_mediux_overlay_preset_id": None}
    assert piece_plan.extras_for_key(G, "tv", ("tvdb", "5"))["cards"] is True
    set_rule_reason(None, None)
    assert piece_plan.extras("jellyfin-1", "9", "L1", True)["backdrop"] is None


def test_art_plan_round_trip():
    g = {"id": G, "mediaType": "tv", "members": [], "seasonSource": "design", "seasonPresetId": "seasonp",
         "seasonTemplateId": "uniformlogo"}
    plan = art_plan.normalize(art_plan.from_legacy(g, {}))
    assert plan["season"] == {"source": "design", "templateId": "uniformlogo", "presetId": "seasonp",
                              "waiting": "server", "overlays": False}
    grp, _auto = art_plan.to_legacy(plan)
    assert (grp["seasonSource"], grp["seasonPresetId"]) == ("design", "seasonp")
    plan["season"] = {"source": "series", "presetId": "seasonp"}
    grp, _auto = art_plan.to_legacy(plan)
    assert grp["seasonSource"] is None and grp["seasonPresetId"] is None
    # Unset stays unset (existing libraries unchanged).
    assert art_plan.from_legacy({"id": G, "members": []}, {})["season"]["source"] == "series"


def _capture(mode, pick):
    calls = []

    def fake_tv(idx, rating_key, req, **k):
        calls.append({"preset": req.preset_id, "series": req.include_series, "seasons": req.include_seasons,
                      "affected": k.get("affected_seasons")})
        return {"status": "ok"}
    batch._process_single_tv_show = fake_tv
    webhooks.load_presets = lambda: {"uniformlogo": {"presets": [{"id": "libp", "options": {}},
                                                                 {"id": "seasonp", "options": {}}]}}
    webhooks._webhook_poster_mode = lambda *a, **k: mode
    piece_plan.season = lambda *a, **k: dict(pick)
    piece_plan.seasons_drawn_for_server_poster = lambda *a, **k: True
    return calls


def _run(affected=None):
    webhooks._process_webhook_poster_generation("9", "uniformlogo", "libp", True, [], "L1", is_tv=True,
                                                include_seasons=True, affected_seasons=affected,
                                                server_id="jellyfin-1")


def test_webhook_keeps_server_seasons():
    calls = _capture("full", {"source": "server", "template_id": None, "preset_id": None})
    _run()
    assert calls == [{"preset": "libp", "series": True, "seasons": False, "affected": None}]
    calls.clear()
    _run(affected=[3])  # a new season: nothing at all
    assert calls == []


def test_webhook_design_seasons():
    pick = {"source": "design", "template_id": "uniformlogo", "preset_id": "seasonp"}
    calls = _capture("full", pick)
    _run()
    assert {"preset": "seasonp", "series": False, "seasons": True, "affected": None} in calls
    assert {"preset": "libp", "series": True, "seasons": False, "affected": None} in calls and len(calls) == 2
    calls.clear()
    _run(affected=[2])
    assert calls == [{"preset": "seasonp", "series": False, "seasons": True, "affected": [2]}]
    # Keep server poster: the show is left alone, its seasons are drawn.
    calls = _capture("leave_alone", pick)
    _run()
    assert calls == [{"preset": "seasonp", "series": False, "seasons": True, "affected": None}]
    # Same preset as the show: one normal render, as before.
    calls = _capture("full", dict(pick, preset_id="libp"))
    _run()
    assert calls == [{"preset": "libp", "series": True, "seasons": True, "affected": None}]


def test_send_after_rule_override():
    setup()
    sent = []
    auto_extras.config_for = lambda *a: {"poster": True, "backdrop": False, "thumb": False, "thumb_preset_id": None,
                                         "cards": False, "card_preset_id": None, "mediux_backdrop": False,
                                         "mediux_thumb": False, "backdrop_source": "tmdb", "backdrop_waiting": "tmdb",
                                         "servers": ["jellyfin-1"]}
    poster_mode.effective_for_item = lambda *a, **k: ("leave_alone", 'plex label "x"')
    import backend.piece_plan as pp
    pp.extras = lambda *a, **k: {"backdrop": True, "thumb": None, "thumb_preset_id": None,
                                 "cards": None, "card_preset_id": None}
    import backend.batch_art as ba
    ba.send_extras = lambda rk, req, is_tv, opts: sent.append((req.send_backdrops, req.send_thumb_art)) or {}
    auto_extras.already_sent = lambda *a: False
    auto_extras.send_after("jellyfin-1", "9", "L1", True, "uniformlogo", "libp")
    assert sent == [(True, False)]
    # Without the rule a Keep server poster title gets nothing (as before).
    pp.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                 "cards": None, "card_preset_id": None}
    sent.clear()
    auto_extras.send_after("jellyfin-1", "9", "L1", True, "uniformlogo", "libp")
    assert sent == []


def test_mediux_rule_until_then():
    setup(lib_preset="libp")
    ui = db.get_ui_settings(); ui["libraryGroups"][0]["autoGenerateEnabled"] = False; db.save_ui_settings(ui)
    # Library choice, unset: the design preset even with scans off (v2.2.0);
    # the older rule (none with scans off) only for library-wide sweeps.
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "tv")["preset_id"] == "libp"
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "tv", legacy_unset=True) is None
    rule = {"mode": "mediux", "pieces": {"poster": {"waiting": "design"}}}
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "tv", rule)["preset_id"] == "libp"
    rule["pieces"]["poster"] = {"waiting": "design", "templateId": "uniformlogo", "presetId": "rulep"}
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "tv", rule)["preset_id"] == "rulep"
    rule["pieces"]["poster"] = {"waiting": "server"}
    ui = db.get_ui_settings(); ui["libraryGroups"][0]["mediuxFallbackPresetId"] = "libp"; db.save_ui_settings(ui)
    assert design_preset.mediux_fallback("jellyfin-1", "L1", "tv", rule) is None


def test_rule_from_mediux_pieces():
    """pr-116 edits: From MediUX pieces, and stacking: Don't send still wins."""
    rule = {"pieces": {"backdrop": {"send": True, "source": "mediux"},
                       "thumb": {"send": True, "source": "mediux", "presetId": "old"},
                       "titlecard": {"send": True, "source": "mediux", "mediuxOverlayPresetId": "ov"}}}
    ov = EXTRAS(None, "", None, True, rule=rule)
    assert (ov["backdrop"], ov["backdrop_source"], ov["thumb"], ov["thumb_source"], ov["thumb_preset_id"]) == \
        (True, "mediux", True, "mediux", None)
    assert (ov["cards"], ov["card_source"], ov["card_mediux_overlay_preset_id"], ov["card_preset_id"]) == \
        (True, "mediux", "ov", None)
    a = {"source": "plex_label", "value": "a", "pieces": {"backdrop": {"send": True, "source": "mediux"}}}
    b = {"source": "plex_label", "value": "b", "pieces": {"backdrop": {"send": False}}}
    c = {"source": "plex_label", "value": "c", "pieces": {"backdrop": {"send": True}}}
    assert piece_plan.stack([a, b], None)["pieces"]["backdrop"] == {"send": False}
    assert piece_plan.stack([a, c], None)["pieces"]["backdrop"]["source"] == "mediux"
    assert piece_plan.stack([c, a], None)["pieces"]["backdrop"] == {"send": True}


if __name__ == "__main__":
    _harness.run([test_season_choice_library_and_rule, test_rule_extras, test_art_plan_round_trip,
                  test_webhook_keeps_server_seasons, test_webhook_design_seasons, test_send_after_rule_override,
                  test_mediux_rule_until_then, test_rule_from_mediux_pieces])
