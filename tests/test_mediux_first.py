"""v1.9.30: MediUX first poster mode. Each piece from the best-ranked creator
that has it, else the template; upgraded when a better-ranked creator posts."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode, overlay_only, design_preset
from backend import mediux_follow as mf, mediux_ranking as mr, mediux_first as mx, title_cards as tc

GID = "group-tv-2"
SENT = []      # (creator, sorted season indexes, with_overlays)
RENDERED = []  # season indexes rendered with the template
CARDS = []     # (creator, sorted (s, e))
QUEUED = []
SEASONS = {}
EPISODES = []


def entry(name):
    return {"url": f"https://img.mediux.io/{name}.jpg", "image_id": name}


def show_set(sid, creator, poster=True, seasons=(), cards=None):
    return {"set_id": sid, "creator": creator, "poster": entry(f"{creator}-p") if poster else None,
            "backdrop": None, "logo": None, "square_art": None, "thumb": None,
            "season_posters": {n: entry(f"{creator}-s{n}") for n in seasons}, "title_cards": cards or {}}


def fake_import(gid, media_type, tmdb_id, tvdb_id, item_key, copies, entries, set_id, creator, with_overlays,
                title, year, sent, errors, set_mode=True, overlay_preset=None):
    SENT.append((creator, sorted(entries), with_overlays))
    for idx in entries:
        mf.follow(gid, media_type, item_key, "poster", idx, set_id, creator, entries[idx]["image_id"],
                  with_overlays, title)
    sent.append("poster")


def fake_cards(server_id, library_id, tmdb_id, tvdb_id, set_id, only=None, set_entry=None, log_empty=True, **kw):
    CARDS.append((set_entry["creator"], sorted(only)))
    for sn, en in only:
        mf.follow(GID, "tv", "tmdb:1399", tc.TITLE_CARD, tc.follow_index(sn, en), set_id, set_entry["creator"],
                  "", False, "Ted Lasso")
    return {"sent": len(only), "missing": 0, "total": len(only), "errors": []}


def setup(sets, seasons=(1, 2, 3, 4, 5), ranking=("willtong93", "pejamas"), mode="mediux"):
    for lst in (SENT, RENDERED, CARDS, QUEUED, EPISODES):
        lst.clear()
    SEASONS.clear()
    SEASONS.update({n: f"s{n}" for n in seasons})
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Ted Lasso',2020,1399,383203)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: GID
    mf._member_for_group = lambda g, m, t: ("plex-1", "2")
    mf._copies = lambda s, l, m, t, v: (GID, [{"server_id": "plex-1", "rating_key": "tv-p", "library_id": "2",
                                              "title": "Ted Lasso", "year": 2020}])
    mf._import_posters = fake_import
    mf.schedule_check = lambda: True
    custom_posters._season_keys = lambda c: dict(SEASONS)
    mr.ranking = lambda: list(ranking)
    overlay_only._group_auto_generate = lambda s, l, m: {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    # v2.2.0: an unset "If missing" is the library's design preset, scans on or off.
    design_preset.library_preset = lambda s, l, m: {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    mx._render_template = lambda copy, mt, preset, idxs: RENDERED.extend(sorted(idxs))
    mx.queue = lambda *a, **k: QUEUED.append(a)
    tc._able_copies = lambda *a: (GID, [], [{"server_id": "plex-1", "rating_key": "tv-p", "type": "plex"}])
    tc.episodes = lambda sid, key, refresh=False: list(EPISODES)
    tc.import_cards = fake_cards
    mediux_client._write_cache("show", 1399, sets)
    mediux_client._get_sets = lambda kind, tmdb, force=False, strict=False: mediux_client._read_cache(kind, tmdb, any_age=True)
    mediux_client.is_enabled = lambda: True  # MediUX first does nothing while MediUX is off
    # The daily check's changed-sets feed (never asked for real in tests): "can't tell", so titles are read.
    mediux_client.changes_since = lambda since, until=None: {"sets": set(), "entities": set(), "names": set(),
                                                             "incomplete": True}
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], mode)


def refresh():
    return mx.refresh(GID, "tv", 1399, 383203, ask_mediux=True)


def test_fill_from_ranked_creators_then_template():
    setup([show_set("w", "willtong93", seasons=(1, 2, 3)), show_set("p", "pejamas", seasons=(1, 2, 3, 4)),
           show_set("o", "someone", seasons=(5,))])
    assert QUEUED, "setting the mode starts it"
    out = refresh()
    assert sorted(SENT) == [("pejamas", [4], False), ("willtong93", [-1, 1, 2, 3], False)], SENT
    assert RENDERED == [5], RENDERED          # unranked "someone" is never used
    assert out["template"] == ["season 5"]
    # Nothing new: nothing sent or rendered again
    SENT.clear(); RENDERED.clear()
    refresh()
    assert not SENT and not RENDERED


def test_upgrade_when_better_creator_posts():
    sets = [show_set("w", "willtong93", seasons=(1,)), show_set("p", "pejamas", seasons=(1, 2))]
    setup(sets, seasons=(1, 2, 3))
    refresh()
    assert sorted(SENT) == [("pejamas", [2], False), ("willtong93", [-1, 1], False)] and RENDERED == [3]
    SENT.clear(); RENDERED.clear()
    sets[0]["season_posters"].update({2: entry("w-s2"), 3: entry("w-s3")})   # willtong posts S2 and S3
    mediux_client._write_cache("show", 1399, sets)
    refresh()
    assert SENT == [("willtong93", [2, 3], False)] and not RENDERED, (SENT, RENDERED)
    assert mx._pieces(GID, "tv", "tmdb:1399")[3] == mx.MEDIUX
    # Pejamas posting S3 later changes nothing: willtong is ranked higher
    SENT.clear()
    sets[1]["season_posters"][3] = entry("p-s3")
    mediux_client._write_cache("show", 1399, sets)
    refresh()
    assert not SENT


def test_outage_never_falls_back_to_template():
    setup([show_set("w", "willtong93")])
    real = mediux_client._read_cache
    mediux_client._get_sets = lambda *a, **k: None
    mediux_client._read_cache = lambda *a, **k: None
    try:
        out = refresh()
    finally:
        mediux_client._read_cache = real
    assert out["skipped"] == "MediUX can't be read" and not SENT and not RENDERED


def test_hand_change_is_kept():
    sets = [show_set("w", "willtong93", seasons=(1,))]
    setup(sets, seasons=(1, 2))
    refresh()
    assert RENDERED == [2]
    mx.on_manual(GID, "tv", "tmdb:1399", 2)                     # user sent S2 by hand
    mf.drop(GID, "tv", "tmdb:1399", "poster", 1)                 # and S1 (follow dropped: "Changed by hand")
    SENT.clear(); RENDERED.clear()
    sets[0]["season_posters"][2] = entry("w-s2")
    mediux_client._write_cache("show", 1399, sets)
    refresh()
    assert not SENT and not RENDERED, (SENT, RENDERED)
    # Setting the mode again takes the title back
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "full")
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "mediux")
    refresh()
    assert sorted(SENT) == [("willtong93", [-1, 1, 2], False)], SENT


def test_leaving_the_mode_stops_following_what_it_sent():
    setup([show_set("w", "willtong93", seasons=(1,))], seasons=(1,))
    refresh()
    assert mf.is_followed(GID, "tv", "tmdb:1399", "poster")
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "full")
    assert not mf.is_followed(GID, "tv", "tmdb:1399", "poster")
    assert mx._pieces(GID, "tv", "tmdb:1399") == {}
    assert mx.refresh(GID, "tv", 1399, 383203)["skipped"] == "not MediUX first"


def test_overlays_mode_and_gate():
    setup([show_set("w", "willtong93")], seasons=(), mode="mediux_overlay")
    real = overlay_only._overlay_lists
    # The preset has no overlays: v2.2.0 sends the MediUX poster without them and
    # says why (v1.9.33 sent nothing); the daily sweep still sends nothing.
    overlay_only._overlay_lists = lambda t, p, si, o: ([], [])
    overlay_only._legacy_overlay = lambda t, p: None
    out = mx.refresh(GID, "tv", 1399, 383203, ask_mediux=True, sweep=True)
    assert SENT == [] and any("no overlays to draw" in e for e in out["errors"]), out
    out = refresh()
    assert SENT == [("willtong93", [-1], False)] and any("sent without overlays" in e for e in out["errors"]), out
    SENT.clear()
    # Once a preset with overlays is there, the next run sends it again with them.
    overlay_only._overlay_lists = lambda t, p, si, o: (["ov1"], [])
    try:
        refresh()
        refresh()   # and only once
    finally:
        overlay_only._overlay_lists = real
    assert SENT == [("willtong93", [-1], True)], SENT
    nudged = []
    mx.nudge = lambda *a, **k: nudged.append(a)
    # Followed with overlays: automatic renders treat it as Overlay only
    assert poster_mode.gate("plex-1", "tv-p", "2", True) == "overlay_only" and nudged
    mf.mark_gone(GID, "tv", "tmdb:1399", "poster", -1)   # nothing followed any more
    assert poster_mode.gate("plex-1", "tv-p", "2", True) == "leave_alone"


def test_title_cards_by_rank_per_episode():
    w = show_set("w", "willtong93", cards={1: {1: entry("w11")}})
    p = show_set("p", "pejamas", cards={1: {1: entry("p11"), 2: entry("p12")}})
    setup([w, p], seasons=())
    EPISODES.extend([{"key": "e1", "season": 1, "episode": 1}, {"key": "e2", "season": 1, "episode": 2},
                     {"key": "e3", "season": 1, "episode": 3}])
    refresh()
    assert sorted(CARDS) == [("pejamas", [(1, 2)]), ("willtong93", [(1, 1)])], CARDS
    CARDS.clear()
    w["title_cards"][1][2] = entry("w12")
    mediux_client._write_cache("show", 1399, [w, p])
    refresh()
    assert CARDS == [("willtong93", [(1, 2)])], CARDS


def test_rules_accept_the_new_modes():
    assert poster_mode._RULE_RANK["mediux"] < poster_mode._RULE_RANK["leave_alone"]
    assert "mediux_overlay" in poster_mode.MODES


def test_mediux_title_cards_for_a_simposter_design_show():
    """The library's Title cards From MediUX, with a Simposter design poster:
    cards by rank, nothing while Auto-send is off, and a show whose poster
    isn't Simposter design (or whose rule picks its cards) is left alone."""
    from backend import piece_plan
    w = show_set("w", "willtong93", cards={1: {1: entry("w11")}})
    p = show_set("p", "pejamas", cards={1: {1: entry("p11"), 2: entry("p12")}})
    setup([w, p], seasons=())
    EPISODES.extend([{"key": "e1", "season": 1, "episode": 1}, {"key": "e2", "season": 1, "episode": 2}])
    keep = (mx.cards_plan, poster_mode.effective_for_item, piece_plan.extras)
    state = {"auto": True, "mode": "full", "cards": None}
    try:
        mx.cards_plan = lambda s, l: {"on": True, "auto": state["auto"]}
        poster_mode.effective_for_item = lambda *a, **k: (state["mode"], "")
        piece_plan.extras = lambda *a, **k: {"cards": state["cards"], "card_preset_id": None}
        r = mx.refresh_cards(GID, 1399, 383203, ask_mediux=True)
        assert r["state"] == "done", r
        assert sorted(CARDS) == [("pejamas", [(1, 2)]), ("willtong93", [(1, 1)])], CARDS
        assert [t[:3] for t in mx.card_titles()] == [(GID, "tmdb:1399", 1399)]
        CARDS.clear()
        state["mode"] = "mediux"
        assert mx.refresh_cards(GID, 1399, 383203)["state"] == "not_design"
        state.update(mode="full", cards=True)
        assert mx.refresh_cards(GID, 1399, 383203)["state"] == "not_design"
        state.update(cards=None, auto=False)
        assert mx.refresh_cards(GID, 1399, 383203)["state"] == "off"
        assert CARDS == [] and mx.card_titles() == []
    finally:
        mx.cards_plan, poster_mode.effective_for_item, piece_plan.extras = keep


def test_rule_from_mediux_title_cards_with_any_poster():
    """pr-116 edits: a rule's Title cards: From MediUX gives a show the
    ranked creators' cards whatever its poster (but MediUX first), with the
    library off; the library's choice (none here) for the rest."""
    from backend import piece_plan, set_fallbacks
    w = show_set("w", "willtong93", cards={1: {1: entry("w11")}})
    setup([w], seasons=())
    EPISODES.extend([{"key": "e1", "season": 1, "episode": 1}, {"key": "e2", "season": 1, "episode": 2}])
    keep = (mx.cards_plan, poster_mode.effective_for_item, piece_plan.extras, piece_plan.extras_for_key,
            set_fallbacks.make_cards)
    state = {"mode": "leave_alone", "src": "mediux"}
    made = []
    try:
        mx.cards_plan = lambda s, l: {"on": False, "auto": False}
        poster_mode.effective_for_item = lambda *a, **k: (state["mode"], "")
        ov = lambda *a, **k: {"cards": True if state["src"] else None, "card_preset_id": None,
                              "card_source": state["src"]}
        piece_plan.extras = ov
        piece_plan.extras_for_key = ov
        set_fallbacks.make_cards = lambda *a, **k: made.append(a)
        r = mx.refresh_cards(GID, 1399, 383203, ask_mediux=True)
        assert r["state"] == "done", r
        assert CARDS == [("willtong93", [(1, 1)])], CARDS
        assert made == []  # the library sends no title cards for this show: the server keeps E2's
        assert [t[:3] for t in mx.card_titles()] == [(GID, "tmdb:1399", 1399)]
        state["mode"] = "mediux"
        assert mx.refresh_cards(GID, 1399, 383203)["state"] == "not_design"
        state.update(mode="full", src=None)
        assert mx.refresh_cards(GID, 1399, 383203)["state"] == "off" and mx.card_titles() == []
        # The library's choice for a design show: its design preset.
        import backend.config as cfg
        keep_g = cfg.get_library_group_for
        cfg.get_library_group_for = lambda *a: {"autoSendTitleCards": True, "cardFallbackPresetId": "tc1"}
        try:
            assert mx._library_card_choice("plex-1", "2", "full") == "tc1"
            assert mx._library_card_choice("plex-1", "2", "overlay_only") is None
        finally:
            cfg.get_library_group_for = keep_g
    finally:
        (mx.cards_plan, poster_mode.effective_for_item, piece_plan.extras, piece_plan.extras_for_key,
         set_fallbacks.make_cards) = keep


def test_daily_check_reads_only_titles_the_feed_points_to():
    """v2.1.1-beta.3: MediUX's "sync from feeds" rule. The daily check reads a
    title's sets only when the changed-sets feed has a set for it; otherwise
    it works from the cached sets. The weekly full check reads every title."""
    setup([show_set("w", "willtong93", seasons=(1,))], seasons=(1,))
    reads, asks = [], []
    mediux_client.fetch_sets_now = lambda kind, t: reads.append((kind, t)) or mediux_client._read_cache(
        kind, t, any_age=True)
    real = mx.refresh
    mx.refresh = lambda *a, **k: asks.append(k.get("ask_mediux")) or real(*a, **k)

    def feed(*ids):
        return lambda since, until=None: {"sets": set(), "entities": {("show", i) for i in ids}, "names": set(),
                                          "incomplete": False}
    try:
        mediux_client._remember_id("shows", 1399, 50, None)
        mediux_client.changes_since = feed(51)
        mx.check_all()
        assert reads == [] and asks == [False], (reads, asks)      # unchanged: the cache only
        assert mf._get_state("first_feed_date") == mediux_client._utc_today().isoformat()
        asks.clear()
        mediux_client.changes_since = feed(50)
        mx.check_all()
        assert reads == [("show", 1399)] and asks == [False], (reads, asks)  # read fresh once, then the cache
        reads.clear(); asks.clear()
        mediux_client.changes_since = lambda since, until=None: None   # feed down: nothing done
        mx.check_all()
        assert not reads and not asks, (reads, asks)
        mx.check_all(full=True)
        assert asks == [True], asks                                     # weekly: every title, as before
    finally:
        mx.refresh = real


if __name__ == "__main__":
    _harness.run([test_fill_from_ranked_creators_then_template, test_upgrade_when_better_creator_posts,
                  test_outage_never_falls_back_to_template, test_hand_change_is_kept,
                  test_leaving_the_mode_stops_following_what_it_sent, test_overlays_mode_and_gate,
                  test_title_cards_by_rank_per_episode, test_rules_accept_the_new_modes,
                  test_mediux_title_cards_for_a_simposter_design_show,
                  test_rule_from_mediux_title_cards_with_any_poster,
                  test_daily_check_reads_only_titles_the_feed_points_to])
