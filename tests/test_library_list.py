"""pr-116 edits: the library List view (backend/library_list.py). One row per
title from what Simposter already records: where the poster came from and its
overlays, the poster plan and the rules matched, the MediUX follows and, for
TV, the title cards. Read only."""
import json
import _harness
from _harness import db
from backend import library_list, mediux_follow as mf, poster_mode, title_cards as tc

G = "gtv"


def rule(value, mode="library", **pieces):
    r = {"source": "plex_label", "value": value, "mode": mode}
    if pieces:
        r["pieces"] = pieces
    return r


RULES = [rule("Aura-poster", "overlay_only"), rule("Aura-titlecard", titlecard={"send": False}),
         rule("mx", "mediux_overlay")]

# rating key, tmdb, labels
SHOWS = [("1", 101, '["Aura-poster", "Aura-titlecard"]'),   # server poster + overlays
         ("2", 102, '[]'),                                  # followed MediUX set (whole set)
         ("3", 103, '["mx"]'),                              # MediUX first
         ("4", 104, '[]'),                                  # sent by hand
         ("5", 105, '[]'),                                  # automatic design, designed title cards
         ("6", 106, '[]')]                                  # nothing: the server's own


def setup(media_type="tv"):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "TV", "mediaType": media_type,
                            "members": [{"serverId": "plex-1", "libraryId": "2"}],
                            "posterModeRules": RULES}]
    db.save_ui_settings(ui)
    db.save_preset("uniformlogo", "pj", "PJ design", {})
    db.save_preset("uniformlogo", "ovp", "Ratings overlays", {"overlay_config_ids": ["o1"]})
    db.save_preset("titlecard", "cardp", "Card badge", {})
    db.save_preset("titlecard", "cardd", "Card design", {})
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    with db.get_db() as c:
        for rk, tmdb, labels in SHOWS:
            if media_type == "tv":
                c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, labels_json) "
                          "VALUES (?,?,?,?,?,?,?)", (rk, "plex-1", "2", f"Show {rk}", 2020, tmdb, labels))
            else:
                c.execute(f"INSERT INTO {table} (rating_key, library_id, title, year, tmdb_id, labels_json) "
                          "VALUES (?,?,?,?,?,?)", (rk, "2", f"Movie {rk}", 2020, tmdb, labels))
        c.commit()
    poster_mode.evaluate_group(G)


def items():
    return [{"key": rk, "tmdb_id": tmdb} for rk, tmdb, _ in SHOWS]


def history(rk, source, action="sent_to_plex", preset="pj", status="success"):
    db.record_poster_history(rk, "2", f"Show {rk}", 2020, "uniformlogo", preset, action, source=source,
                             status=status)


def overlay_state(rk, ids):
    db.upsert_overlay_state({"server_id": "plex-1", "rating_key": rk, "season_index": -1, "media_type": "tv",
                             "library_id": "2", "tmdb_id": 100 + int(rk), "template_id": "uniformlogo",
                             "preset_id": "ovp", "options": {"overlay_config_ids": ids}, "summary": [],
                             "signature": "s"})


def card_sent(tmdb, season, episode, origin, item):
    with db.get_db() as c:
        tc._ensure_sent_table(c)
        c.execute("INSERT INTO title_card_sent (server_id, item_id, tmdb_id, season, episode, origin) "
                  "VALUES ('plex-1', ?, ?, ?, ?, ?)", (item, tmdb, season, episode, origin))
        c.commit()


def test_poster_sources_overlays_and_rules():
    setup()
    # 1: Aura-poster -> server poster + overlays drawn
    history("1", "auto_generate", action="overlay_only_sent", preset="ovp")
    overlay_state("1", ["o1"])
    # 2: whole set followed
    for piece, idx in (("poster", -1), ("poster", 1), ("title_card", 101), ("title_card", 102)):
        mf.follow(G, "tv", "tmdb:102", piece, idx, "set9", "willtong93", None, False, "Show 2")
    # 3: MediUX first sent a ranked creator's poster
    from backend import mediux_first
    mediux_first._mark(G, "tv", "tmdb:103", -1, mediux_first.MEDIUX)
    mf.follow(G, "tv", "tmdb:103", "poster", -1, "set3", "Koltom", None, True, "Show 3")
    mf.drop(G, "tv", "tmdb:103", "poster", reason="Upgraded")
    # 4: auto design, then by hand (newest wins); a failed send doesn't count
    history("4", "auto_generate")
    history("4", "manual", preset="ovp")
    history("4", "auto_generate", status="error")
    # 5: automatic design, no overlays recorded
    history("5", "webhook")
    overlay_state("5", [])
    res = library_list.rows_for("plex-1", "2", "tv", items())
    rows = res["rows"]
    assert [r["n"] for r in res["rules"]] == [1, 2, 3]
    r1 = rows["1"]
    assert r1["poster"]["source"] == "server" and r1["poster"]["overlays"] == "Ratings overlays"
    assert r1["plan"]["mode"] == "overlay_only" and r1["plan"]["rule"] == 1
    assert r1["rules"] == [1, 2]
    r2 = rows["2"]
    assert r2["poster"]["source"] == "mediux_set" and r2["poster"]["creator"] == "willtong93"
    assert r2["following"]["kind"] == "whole" and r2["following"]["creators"] == ["willtong93"]
    assert r2["following"]["episodes"] == 2 and r2["following"]["seasons"] == 1
    # The follow keeps the poster current; the stored plan applies only if it stops.
    assert r2["plan"]["follows"] == {"creator": "willtong93", "overlays": False}
    assert rows["1"]["plan"]["follows"] is None
    r3 = rows["3"]
    assert r3["plan"]["mode"] == "mediux_overlay" and r3["plan"]["rule"] == 3
    assert r3["poster"]["source"] == "mediux" and r3["poster"]["creator"] == "Koltom"
    assert r3["following"] is None              # the dropped row doesn't count as following
    assert r3["plan"]["follows"] is None
    r4 = rows["4"]
    assert r4["poster"]["source"] == "by_hand" and r4["poster"]["preset"] == "Ratings overlays"
    assert r4["plan"]["library_default"] is True and r4["rules"] == [] and r4["plan"]["follows"] is None
    r5 = rows["5"]
    assert r5["poster"]["source"] == "design" and r5["poster"]["preset"] == "PJ design"
    assert r5["poster"]["overlays"] is None      # an empty overlay list is no overlays
    assert rows["6"]["poster"]["source"] == "server" and rows["6"]["poster"]["overlays"] is None


def test_imported_set_with_keep_server_poster():
    # An import stores Keep server poster by hand and follows the set (Ted Lasso).
    setup()
    poster_mode.set_manual(G, "tv", [{"tmdb_id": 102}], "leave_alone")
    mf.follow(G, "tv", "tmdb:102", "poster", -1, "set9", "willtong93", None, False, "Show 2")
    r = library_list.rows_for("plex-1", "2", "tv", items())["rows"]["2"]
    assert r["plan"]["mode"] == "leave_alone" and r["plan"]["manual"] is True
    assert r["plan"]["follows"] == {"creator": "willtong93", "overlays": False}
    assert r["following"]["kind"] == "posters" and r["poster"]["source"] == "mediux_set"
    # Once the follow stops, the stored plan is the plan.
    mf.drop(G, "tv", "tmdb:102", "poster")
    r = library_list.rows_for("plex-1", "2", "tv", items())["rows"]["2"]
    assert r["plan"]["follows"] is None and r["following"] is None


def test_title_cards():
    setup()
    # 2: cards followed from a set, 2 episodes sent
    mf.follow(G, "tv", "tmdb:102", "title_card", 101, "set9", "willtong93", None, False, "Show 2")
    card_sent(102, 1, 1, "set", "e21")
    card_sent(102, 1, 2, "set", "e22")
    # 5: designed cards for 3 episodes (one sent to two servers counts once), overlays on 2
    tc.remember_show(G, 105, "cardd", "auto")
    for ep in (1, 2, 3):
        card_sent(105, 1, ep, "made", f"e5{ep}")
    with db.get_db() as c:
        c.execute("INSERT INTO title_card_sent (server_id, item_id, tmdb_id, season, episode, origin) "
                  "VALUES ('jellyfin-1', 'j51', 105, 1, 1, 'made')")
        from backend import title_card_overlays as tco
        c.execute(tco._TABLE)
        for ep in (1, 2):
            c.execute("INSERT INTO title_card_overlays (server_id, item_id, tmdb_id, season, episode, preset_id) "
                      "VALUES ('plex-1', ?, 105, 1, ?, 'cardp')", (f"e5{ep}", ep))
        c.commit()
    # 6: server's cards with overlays drawn
    with db.get_db() as c:
        c.execute("INSERT INTO title_card_overlays (server_id, item_id, tmdb_id, season, episode, preset_id) "
                  "VALUES ('plex-1', 'e61', 106, 1, 1, 'cardp')")
        c.commit()
    rows = library_list.rows_for("plex-1", "2", "tv", items())["rows"]
    c2 = rows["2"]["cards"]
    assert c2["source"] == "mediux_set" and c2["creators"] == ["willtong93"] and c2["episodes"] == 2
    assert rows["2"]["following"]["kind"] == "cards"
    c5 = rows["5"]["cards"]
    assert c5["source"] == "design" and c5["preset"] == "Card design"
    assert c5["episodes"] == 3 and c5["overlaid"] == 2 and c5["overlays"] == "Card badge"
    c6 = rows["6"]["cards"]
    assert c6["source"] == "server" and c6["episodes"] == 0 and c6["overlaid"] == 1
    assert rows["1"]["cards"]["source"] == "server" and rows["1"]["cards"]["overlays"] is None


def test_movies_and_missing_tables():
    setup("movie")
    rows = library_list.rows_for("plex-1", "2", "movie", items())["rows"]
    assert set(rows) == {"1", "2", "3", "4", "5", "6"}
    assert "cards" not in rows["1"]
    assert all(r["poster"]["source"] == "server" for r in rows.values())
    # No library, junk items: still an answer.
    out = library_list.rows_for("plex-1", None, "movie", [{"key": "9"}, {"tmdb_id": 5}])
    assert list(out["rows"]) == ["9"] and out["rules"] == []


def test_endpoint():
    setup()
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    body = {"server_id": "plex-1", "library_id": "2", "media_type": "tv", "items": items()}
    r = client.post("/api/library-list", json=body)
    assert r.status_code == 200, r.text
    assert set(r.json()["rows"]) == {"1", "2", "3", "4", "5", "6"}
    assert client.post("/api/library-list", json=dict(body, media_type="music")).status_code == 400


def auto_generate(preset="pj"):
    ui = db.get_ui_settings()
    ui.setdefault("plex", {})["tvShowLibraryMappings"] = [
        {"id": "2", "autoGenerateEnabled": True, "autoGenerateTemplateId": "uniformlogo", "autoGeneratePresetId": preset}]
    db.save_ui_settings(ui)


def test_conflicts_and_keep_mine():
    # v2.2.0-beta.16: a poster sent by hand that the plan replaces.
    setup()
    auto_generate("pj")                # the library's design preset
    history("4", "manual", preset="ovp")   # library default: Simposter design
    history("3", "manual")             # already MediUX: the hand send is kept (mediux_first MANUAL)
    history("1", "manual")             # rule 1: Keep server poster + overlays keeps it
    history("5", "manual")             # sent by hand, then a label moves it into MediUX
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET labels_json=? WHERE rating_key='5'", ('["mx"]',))
        c.commit()
    poster_mode.evaluate_group(G)
    res = library_list.rows_for("plex-1", "2", "tv", items())
    assert res["group_id"] == G
    rows = res["rows"]
    assert rows["4"]["conflict"]["kind"] == "can" and rows["4"]["conflict"]["label"] == "Can be replaced"
    assert rows["3"]["kept_by_hand"] is True and rows["3"]["conflict"] is None
    assert rows["5"]["plan"]["mode"] == "mediux_overlay" and rows["5"]["kept_by_hand"] is False
    assert rows["5"]["conflict"]["kind"] == "will" and rows["5"]["conflict"]["label"] == "Will be replaced"
    assert rows["1"]["conflict"] is None and rows["6"]["conflict"] is None
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    body = {"server_id": "plex-1", "library_id": "2", "media_type": "tv",
            "items": [it for it in items() if it["key"] in ("1", "4", "5")]}
    r = client.post("/api/library-list/keep-mine", json=body)
    assert r.status_code == 200, r.text
    assert r.json() == {"kept": 2, "plan_set": 0, "skipped": 1}
    rows = library_list.rows_for("plex-1", "2", "tv", items())["rows"]
    # MediUX keeps the plan and holds the hand-sent poster back.
    assert rows["5"]["plan"]["mode"] == "mediux_overlay" and rows["5"]["kept_by_hand"] is True
    assert rows["5"]["conflict"] is None and rows["5"]["poster"]["source"] == "by_hand"
    # Simposter design: the plan stays, the poster is kept (v2.3.0-beta.23; tests/test_kept.py).
    assert rows["4"]["plan"]["mode"] == "full" and rows["4"]["plan"]["manual"] is False
    assert rows["4"]["conflict"] is None and rows["4"]["kept_by_hand"] is True
    # Back to rules brings the conflict back.
    poster_mode.set_manual(G, "tv", [{"tmdb_id": 104}], None)
    assert library_list.rows_for("plex-1", "2", "tv", items())["rows"]["4"]["conflict"]["kind"] == "can"
    assert client.post("/api/library-list/keep-mine", json=dict(body, media_type="x")).status_code == 400


def test_hand_send_with_the_design_preset_is_no_conflict():
    setup()
    history("4", "batch", preset="ovp")
    # No design preset for the library: nothing automatic sends a design.
    assert library_list.rows_for("plex-1", "2", "tv", items())["rows"]["4"]["conflict"] is None
    auto_generate("pj")
    history("5", "batch", preset="pj")     # the very preset the library sends
    rows = library_list.rows_for("plex-1", "2", "tv", items())["rows"]
    assert rows["4"]["conflict"]["kind"] == "can"
    assert rows["5"]["conflict"] is None
    assert library_list._same_preset(("uniformlogo", "uniformlogo:pj"), ("uniformlogo", "pj"))
    assert not library_list._same_preset(("uniformlogo", "pj"), None)


def test_rule_that_decides_and_overlays_per_piece():
    setup()
    # A fourth rule on show 1 that loses its piece to rule 2 (not sending wins).
    ui = db.get_ui_settings()
    ui["libraryGroups"][0]["posterModeRules"] = RULES + [rule("Aura-extra", titlecard={"send": True})]
    db.save_ui_settings(ui)
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET labels_json=? WHERE rating_key='1'",
                  ('["Aura-poster", "Aura-titlecard", "Aura-extra"]',))
        c.commit()
    poster_mode.evaluate_group(G)
    # Season overlays on show 1 (two seasons, own rating keys), an empty list on a third.
    for idx, rk, ids in ((1, "1s1", ["o1"]), (2, "1s2", ["o1"]), (3, "1s3", [])):
        db.upsert_overlay_state({"server_id": "plex-1", "rating_key": rk, "season_index": idx, "media_type": "tv",
                                 "library_id": "2", "tmdb_id": 101, "template_id": "uniformlogo",
                                 "preset_id": "ovp", "options": {"overlay_config_ids": ids}, "summary": [],
                                 "signature": "s"})
    rows = library_list.rows_for("plex-1", "2", "tv", items())["rows"]
    r1 = rows["1"]
    assert r1["rules"] == [1, 2, 4]
    assert [(d["piece"], d["rule"]) for d in r1["decides"]] == [("plan", 1), ("titlecard", 2)]
    assert r1["idle"] == [4]
    ov = r1["overlays"]
    assert ov["seasons"] == {"names": ["Ratings overlays"], "count": 2}
    # Keep server poster + overlays with nothing drawn on the poster yet.
    assert ov["expected"] is True and ov["poster"] is None and ov["missing"] is True
    overlay_state("1", ["o1"])
    ov = library_list.rows_for("plex-1", "2", "tv", items())["rows"]["1"]["overlays"]
    assert ov["poster"] == "Ratings overlays" and ov["missing"] is False
    # No rules at all: nothing decides.
    assert rows["6"]["decides"] == [] and rows["6"]["idle"] == [] and rows["6"]["overlays"]["seasons"] is None
    assert rows["6"]["overlays"]["missing"] is False and rows["6"]["overlays"]["cards"] is None


if __name__ == "__main__":
    _harness.run([test_poster_sources_overlays_and_rules, test_imported_set_with_keep_server_poster, test_title_cards, test_movies_and_missing_tables,
                  test_endpoint, test_conflicts_and_keep_mine, test_hand_send_with_the_design_preset_is_no_conflict, test_rule_that_decides_and_overlays_per_piece])
