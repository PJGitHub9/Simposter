"""v1.9.121: label and tag rules stack piece by piece.

Every rule a title matches counts. For each piece the more hands-off choice
wins (keep the server's / don't send), then the higher rule. A rule whose
poster plan is "Same as library" only sets its other pieces."""
import _harness
from backend import database as db, poster_mode, piece_plan, design_preset, auto_extras, arr_client

G = "gtv"


def rule(value, mode="library", source="plex_label", **pieces):
    r = {"source": source, "value": value, "mode": mode}
    if pieces:
        r["pieces"] = pieces
    return r


# pj's Aura setup, in the order the help suggests (any order gives the same result).
AURA = [
    rule("Aura-poster", "overlay_only"),
    rule("Aura-season-poster", season={"source": "server"}),
    rule("Aura-titlecard", titlecard={"send": False}),
    rule("Aura-backdrop", backdrop={"send": False}),
]


def setup(rules, shows, default=None, arr=None, extra=None):
    ui = db.get_ui_settings() or {}
    g = {"id": G, "name": "TV Shows", "mediaType": "tv",
         "members": [{"serverId": "plex-1", "libraryId": "2"}],
         "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj",
         "seasonSource": "design", "seasonPresetId": None,
         "autoSendBackdrop": True, "autoSendTitleCards": True, "cardFallbackPresetId": "stock-titlecard",
         "posterModeRules": rules, "posterModeDefault": default}
    if arr:
        g["arrInstanceId"] = arr
    g.update(extra or {})
    ui["libraryGroups"] = [g]
    ui.setdefault("plex", {})["tvShowLibraryMappings"] = [
        {"id": "2", "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": "pj"}]
    db.save_ui_settings(ui)
    design_preset._exists = lambda t, p: True
    piece_plan._preset_ok = lambda t, p: True
    with db.get_db() as c:
        c.execute("DELETE FROM tv_cache")
        for rk, tvdb, labels in shows:
            c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id, "
                      "labels_json) VALUES (?,?,?,?,?,?,?,?)",
                      (rk, "plex-1", "2", f"Show {rk}", 2020, int(rk) + 1000, tvdb, labels))
        c.commit()


def season(rk):
    return piece_plan.season("plex-1", rk, "2", True)["source"]


def extras(rk):
    return piece_plan.extras("plex-1", rk, "2", True)


def mode(rk):
    return poster_mode.effective_for_item("plex-1", rk, "2", True)


def test_aura_poster_and_titlecard_stack():
    setup(AURA, [("10", 510, '["AURA", "Aura-poster", "Aura-titlecard"]')])
    poster_mode.evaluate_group(G)
    assert mode("10") == ("overlay_only", 'plex label "Aura-poster"')
    assert season("10") == "design"            # no rule set it: the library's design
    ov = extras("10")
    assert ov["cards"] is False and ov["backdrop"] is None   # backdrop stays the library's


def test_every_aura_label():
    setup(AURA, [("11", 511, '["AURA", "Aura-poster", "Aura-season-poster", "Aura-titlecard", "Aura-backdrop"]')])
    poster_mode.evaluate_group(G)
    assert mode("11")[0] == "overlay_only"
    assert season("11") == "server"
    ov = extras("11")
    assert ov["cards"] is False and ov["backdrop"] is False


def test_only_type_labels_keep_the_library_poster():
    # Aura did only the seasons: the show poster is still the library's design.
    setup(AURA, [("12", 512, '["AURA", "Aura-season-poster"]')])
    res = poster_mode.evaluate_group(G)
    assert mode("12") == ("full", "")
    assert season("12") == "server"
    assert res["per_rule"][1] == 1   # the "Same as library" rule still counts its match
    # With a library default, that default is the poster plan.
    setup(AURA, [("12", 512, '["Aura-season-poster"]')], default="mediux")
    poster_mode.evaluate_group(G)
    assert mode("12") == ("mediux", poster_mode.DEFAULT_REASON)
    assert season("12") == "server"


def test_hands_off_wins_whatever_the_order():
    rules = [rule("Aura-poster", "overlay_only", season={"source": "design"}, titlecard={"send": True}),
             rule("Aura-season-poster", season={"source": "server"}),
             rule("Aura-titlecard", titlecard={"send": False})]
    shows = [("13", 513, '["Aura-poster", "Aura-season-poster", "Aura-titlecard"]'),
             ("14", 514, '["Aura-poster"]')]
    setup(rules, shows)
    poster_mode.evaluate_group(G)
    assert season("13") == "server" and extras("13")["cards"] is False
    assert season("14") == "design" and extras("14")["cards"] is True
    # A tie goes to the higher rule (its preset).
    rules = [rule("a", thumb={"send": True, "presetId": "one"}), rule("b", thumb={"send": True, "presetId": "two"})]
    setup(rules, [("15", 515, '["a", "b"]')])
    poster_mode.evaluate_group(G)
    assert extras("15")["thumb_preset_id"] == "one"


def test_aura_rule_with_type_labels():
    # An AURA catch-all with its own pieces, plus a type label.
    rules = [rule("Aura-season-poster", season={"source": "server"}),
             rule("AURA", "overlay_only", backdrop={"send": False})]
    setup(rules, [("16", 516, '["AURA", "Aura-season-poster"]'), ("17", 517, '["AURA"]')])
    poster_mode.evaluate_group(G)
    assert mode("16") == ("overlay_only", 'plex label "AURA"')
    assert season("16") == "server" and extras("16")["backdrop"] is False
    assert season("17") == "design" and extras("17")["backdrop"] is False


def test_poster_plan_still_strongest_rule():
    # Unchanged: Keep server poster beats overlays whatever the order.
    rules = [rule("x", "overlay_only", backdrop={"send": True}), rule("y", "leave_alone")]
    setup(rules, [("18", 518, '["x", "y"]'), ("19", 519, '["x"]')])
    poster_mode.evaluate_group(G)
    assert mode("18") == ("leave_alone", 'plex label "y"')
    assert extras("18")["backdrop"] is True      # x's backdrop still stacks on
    assert mode("19") == ("overlay_only", 'plex label "x"')


def test_one_rule_titles_work_as_before():
    rules = [rule("kids", "leave_alone", season={"source": "design", "presetId": "rulep"}),
             rule("plain", "overlay_only")]
    setup(rules, [("20", 520, '["kids"]'), ("21", 521, '["plain"]'), ("22", 522, "[]")])
    poster_mode.evaluate_group(G)
    s = piece_plan.season("plex-1", "20", "2", True)
    assert (s["source"], s["preset_id"], s["from"]) == ("design", "rulep", "rule")
    assert season("21") == "design" and piece_plan.season("plex-1", "21", "2", True)["from"] == "library"
    assert extras("22") == {"backdrop": None, "thumb": None, "thumb_preset_id": None, "thumb_overlay_preset_id": None, "cards": None,
                            "card_preset_id": None, "card_overlay_preset_id": None, "backdrop_source": None,
                            "thumb_source": None, "card_source": None, "card_mediux_overlay_preset_id": None}


def test_not_evaluated_yet_uses_the_poster_rule():
    rules = [rule("kids", "leave_alone", backdrop={"send": True}), rule("b", backdrop={"send": False})]
    setup(rules, [("23", 523, '["kids", "b"]')])
    with db.get_db() as c:
        c.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, rule_mode, rule_reason) "
                  "VALUES (?, 'tv', 'tvdb', '523', 'leave_alone', 'plex label \"kids\"')", (G,))
        c.commit()
    assert extras("23")["backdrop"] is True      # before its first evaluation: the one rule
    poster_mode.evaluate_group(G)
    assert extras("23")["backdrop"] is False     # after: stacked, hands-off wins


def test_fresh_labels_and_removed_rules():
    setup(AURA, [("24", 524, "[]")])
    poster_mode.evaluate_group(G)
    assert extras("24")["cards"] is None
    # A webhook's fresh labels count at once.
    poster_mode.evaluate_item("plex-1", "24", "2", True, labels=["Aura-titlecard"])
    assert extras("24")["cards"] is False
    # Rules removed: nothing stacks any more.
    setup([], [("24", 524, '["Aura-titlecard"]')])
    poster_mode.evaluate_group(G)
    assert extras("24")["cards"] is None


def test_tag_rules_stack_and_survive_an_outage():
    rules = [rule("aura-titlecards", source="arr_tag", titlecard={"send": False}),
             rule("Aura-season-poster", season={"source": "server"})]
    setup(rules, [("25", 525, '["Aura-season-poster"]')], arr="s1")
    ui = db.get_ui_settings()
    ui["arrInstances"] = [{"id": "s1", "type": "sonarr", "name": "Sonarr", "url": "http://x", "apiKey": "k"}]
    db.save_ui_settings(ui)
    state = {"ok": True}
    arr_client.refresh = lambda iid, max_age=60: state["ok"]
    with db.get_db() as c:
        c.execute("INSERT INTO arr_tags (instance_id, id_type, item_id, tags_json) VALUES ('s1','tvdb','525',?)",
                  ('["aura-titlecards"]',))
        c.commit()
    poster_mode.evaluate_group(G)
    assert season("25") == "server" and extras("25")["cards"] is False
    state["ok"] = False  # Sonarr can't be read: the tag match is kept
    poster_mode.evaluate_group(G)
    assert season("25") == "server" and extras("25")["cards"] is False


def test_plan_list_names_each_rule():
    setup(AURA, [("26", 526, '["AURA", "Aura-poster", "Aura-titlecard"]')])
    poster_mode.evaluate_group(G)
    plan = {"mode": "overlay_only", "reason": 'plex label "Aura-poster"', "origin": "rule"}
    out = piece_plan.title_pieces("plex-1", "26", "2", True, plan)
    assert out["rules"] == ['Plex label "Aura-poster"', 'Plex label "Aura-titlecard"']
    by = {p["piece"]: p for p in out["pieces"]}
    assert by["poster"]["from"] == 'Plex label "Aura-poster"' and by["poster"]["text"] == "Server's poster + overlays"
    assert by["season"]["from"] == "Library" and by["season"]["text"].startswith("Simposter design")
    assert by["backdrop"]["from"] == "Library" and by["backdrop"]["text"].startswith("Sent")
    assert (by["titlecard"]["text"], by["titlecard"]["from"]) == ("Not sent", 'Plex label "Aura-titlecard"')


def test_plan_list_explains_library_title_cards_for_a_server_poster():
    setup(AURA, [("27", 527, '["Aura-poster"]')])
    poster_mode.evaluate_group(G)
    plan = {"mode": "overlay_only", "reason": 'plex label "Aura-poster"', "origin": "rule"}
    by = {p["piece"]: p for p in piece_plan.title_pieces("plex-1", "27", "2", True, plan)["pieces"]}
    assert by["titlecard"]["text"] == "Not sent" and "Make them with a preset" in by["titlecard"]["note"]
    # auto_extras agrees: no cards for a server poster unless a rule says so.
    assert auto_extras.SKIP_MODES == ("leave_alone", "mediux", "mediux_overlay")


if __name__ == "__main__":
    _harness.run([test_aura_poster_and_titlecard_stack, test_every_aura_label,
                  test_only_type_labels_keep_the_library_poster, test_hands_off_wins_whatever_the_order,
                  test_aura_rule_with_type_labels, test_poster_plan_still_strongest_rule,
                  test_one_rule_titles_work_as_before, test_not_evaluated_yet_uses_the_poster_rule,
                  test_fresh_labels_and_removed_rules, test_tag_rules_stack_and_survive_an_outage,
                  test_plan_list_names_each_rule, test_plan_list_explains_library_title_cards_for_a_server_poster])
