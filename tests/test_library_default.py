"""v1.9.43: a library's default poster plan, and the plan card's "now" line."""
import _harness
from backend import database as db, poster_mode, poster_plan, mediux_first
from backend import mediux_follow as mf

G = "group-movie-1"


def setup(default=None, rules=None):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "Movies", "mediaType": "movie",
                            "members": [{"serverId": "plex-1", "libraryId": "1"}],
                            "posterModeRules": rules or [], "posterModeDefault": default}]
    db.save_ui_settings(ui)
    mediux_first.queue = lambda *a, **k: None
    mediux_first.nudge = lambda *a, **k: None
    mf.schedule_check = lambda: True
    with db.get_db() as c:
        for rk, title, tmdb, labels in (("100", "The Matrix", 603, '["keep"]'), ("101", "Heat", 949, "[]")):
            c.execute("INSERT OR REPLACE INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id, "
                      "labels_json) VALUES (?,?,?,?,?,?,?)", (rk, "plex-1", "1", title, 1999, tmdb, labels))
        c.commit()


def eff(rk, tmdb=None):
    return poster_mode.effective_for_item("plex-1", rk, "1", False, tmdb_id=tmdb)


def test_default_applies_and_rules_win():
    setup("mediux", [{"source": "plex_label", "value": "keep", "mode": "leave_alone"}])
    assert db.get_ui_settings()["libraryGroups"][0]["posterModeDefault"] == "mediux"
    poster_mode.evaluate_group(G)
    assert eff("100") == ("leave_alone", 'plex label "keep"')
    assert eff("101") == ("mediux", poster_mode.DEFAULT_REASON)
    # mediux_first sees the title (it lists rule modes).
    assert ("group-movie-1", "movie", "tmdb", "949") in mediux_first.titles()
    # A hand-set plan wins.
    poster_mode.set_manual(G, "movie", [{"tmdb_id": 949}], "full")
    assert eff("101") == ("full", "manual")
    poster_mode.set_manual(G, "movie", [{"tmdb_id": 949}], None)
    assert eff("101") == ("mediux", poster_mode.DEFAULT_REASON)


def test_removing_the_default_is_silent():
    setup("mediux")
    poster_mode.evaluate_group(G)
    assert eff("101")[0] == "mediux"
    setup(None)
    poster_mode.evaluate_group(G)
    assert eff("101") == ("full", "")
    items = [{"tmdb_id": 949}]
    poster_mode.annotate(items, "plex-1", "1", "movie")
    assert items[0]["poster_mode"] == "full" and not items[0]["poster_mode_warning"]
    # No default anywhere: nothing written (as before v1.9.43).
    with db.get_db() as c:
        assert c.execute("SELECT COUNT(*) FROM poster_modes").fetchone()[0] == 0


def test_new_title_gets_the_default_before_a_scan():
    setup("leave_alone")
    # Not cached and not evaluated yet (a new webhook item).
    assert eff("999", tmdb=12345) == ("leave_alone", poster_mode.DEFAULT_REASON)
    assert poster_mode.gate("plex-1", "999", "1", False, tmdb_id=12345) == "leave_alone"
    items = [{"tmdb_id": 12345}]
    poster_mode.annotate(items, "plex-1", "1", "movie")
    assert items[0]["poster_mode"] == "leave_alone" and items[0]["poster_mode_reason"] == poster_mode.DEFAULT_REASON
    setup(None)
    assert eff("999", tmdb=12345) == ("full", "")


def test_now_line_for_a_design_fallback():
    setup(None)
    db.add_to_retry_queue(rating_key="101", media_type="movie", library_id="1", template_id="uniformlogo",
                          preset_id="simposter-main", title="Heat", reason="poster_fallback",
                          creator_wait=True, sent_creator="bob")
    p = poster_plan.plan_for("plex-1", "101", "1", False, with_presets=False)
    assert p["poster"] == "design" and p["now"]["kind"] == "design_fallback", p.get("now")
    t = p["now"]["text"]
    assert "can't be made yet" in t and "bob" in t and "better MediUX creator" in t, t
    db.remove_from_retry_queue("101")
    assert poster_plan.plan_for("plex-1", "101", "1", False, with_presets=False)["now"] is None


def test_now_line_for_mediux_fallback_and_lower_creator():
    setup("mediux")
    poster_mode.evaluate_group(G)
    with db.get_db() as c:
        c.execute(mediux_first._TABLE)
        c.execute("INSERT OR REPLACE INTO mediux_first_pieces (group_id, media_type, item_key, season_index, source) "
                  "VALUES (?,?,?,?,?)", (G, "movie", "tmdb:949", -1, "template"))
        c.commit()
    p = poster_plan.plan_for("plex-1", "101", "1", False, with_presets=False)
    assert p["origin"] == "rule" and p["now"]["kind"] == "mediux_fallback", p
    # Now a creator below #1 sent it.
    ui = db.get_ui_settings(); ui.setdefault("mediux", {})["creatorRanking"] = ["alice", "bob"]; db.save_ui_settings(ui)
    with db.get_db() as c:
        c.execute("UPDATE mediux_first_pieces SET source='mediux'"); c.commit()
    mf.follow(G, "movie", "tmdb:949", "poster", -1, "7", "bob", "i", False, "Heat")
    p = poster_plan.plan_for("plex-1", "101", "1", False, with_presets=False)
    assert p["now"]["kind"] == "creator_wait" and "#2" in p["now"]["text"], p["now"]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
