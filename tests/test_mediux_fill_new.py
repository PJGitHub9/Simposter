"""pr-116 edits: Batch Edit keeps each show's Fill with choice, and new seasons
and episodes get it right after a Sonarr webhook or a scan. A show with no
set yet is checked on MediUX at that moment. MediUX and servers are faked."""
import json

import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode, mediux_first, notify_lines
from backend import mediux_follow as mf, mediux_gaps, mediux_noset, set_fallbacks, design_preset, piece_plan
from backend import title_cards as tc

G, KEY = "group-fn", "tmdb:77"
COPY = {"server_id": "plex-1", "rating_key": "rk", "library_id": "2", "title": "The Show", "year": 2024}
RENDERS = []
SEASONS = {}
ORIG = {"fill": mediux_gaps.fill, "import_set": mf.import_set}


def _fake(season_keys=(1, 2)):
    RENDERS.clear(); SEASONS.clear()
    SEASONS.update({i: f"k{i}" for i in season_keys})
    mediux_gaps.fill = ORIG["fill"]
    mf.import_set = ORIG["import_set"]
    mf._copies = lambda *a: (G, [dict(COPY)])
    mf.schedule_check = lambda: True
    custom_posters._season_keys = lambda c: dict(SEASONS)
    poster_mode.group_id_for = lambda s, l, m: G
    from backend.api import webhooks
    webhooks._process_webhook_poster_generation = lambda **k: RENDERS.append(k)
    design_preset._exists = lambda t, p: True
    piece_plan._rule_for_key = lambda *a: None
    mediux_first.is_on = lambda *a: False
    notify_lines.library_name = lambda **k: "TV"
    tc._able_copies = lambda *a: (G, [dict(COPY)], [dict(COPY)])
    set_fallbacks._episodes = lambda able, out: {"plex-1": []}
    set_fallbacks._carded_before = lambda able, e: set()


def _keep(choices, pieces=("poster", "title_card")):
    return mediux_gaps.remember("plex-1", "2", "tv", 77, None, "The Show", list(pieces), choices)


def _spy_fill():
    got = []
    mediux_gaps.fill = lambda *a, **k: got.append((a, k)) or {"filled": ["season poster 3 made with mine"],
                                                                "kept": [], "errors": []}
    return got


def test_remember_keeps_only_real_fills():
    _fake()
    assert _keep({"poster": "preset:uniformlogo:mine", "title_card": "server", "backdrop": "tmdb"})
    assert mediux_gaps.choices_for(G, "tv", KEY) == {"poster": "preset:uniformlogo:mine"}
    r = mediux_gaps.kept_rows()[0]
    assert json.loads(r["pieces"]) == ["poster"] and r["title"] == "The Show", r
    # A run that keeps the server's, or has no fill, forgets it.
    assert not _keep({"poster": "server"})
    assert mediux_gaps.choices_for(G, "tv", KEY) == {} and not mediux_gaps.any_kept()
    assert _keep({"title_card": "library"})
    assert not _keep(None) and not mediux_gaps.any_kept()
    # Movies have no new episodes.
    assert not mediux_gaps.remember("plex-1", "2", "movie", 5, None, "M", ["poster"], {"poster": "library"})


def test_batch_keeps_the_choice_for_found_and_no_set_titles():
    import importlib
    importlib.reload(mf)
    _fake()
    mf.import_set = lambda *a, **k: {"status": "ok", "sent": ["poster"], "waiting": [], "errors": []}
    mediux_client.get_show_sets = lambda t: [{"set_id": "5", "creator": "bob", "poster": {"url": "u"}}]
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 77, "title": "The Show"}], ["poster", "title_card"],
                       source="popular", fill_gaps={"title_card": "preset:cards"}, wait_missing=True)
    assert mediux_gaps.choices_for(G, "tv", KEY) == {"title_card": "preset:cards"}
    # Run again with no fill: forgotten.
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 77}], ["poster"], source="popular")
    assert mediux_gaps.choices_for(G, "tv", KEY) == {}
    # No set: the no-set fill is kept.
    mediux_client.get_show_sets = lambda t: []
    mediux_gaps.fill = lambda *a, **k: {"filled": [], "kept": [], "errors": []}
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 77}], ["poster"], source="popular",
                       fill_no_set={"poster": "library"})
    assert mediux_gaps.choices_for(G, "tv", KEY) == {"poster": "library"}


def test_new_only_fills_just_the_new_season():
    _fake(season_keys=(1, 2, 3))
    out = mediux_gaps.fill("plex-1", "2", "tv", 77, None, {}, ["poster"], {"poster": "preset:uniformlogo:mine"})
    assert set_fallbacks._made(G, KEY, set_fallbacks.SEASON) == {-1, 1, 2, 3}, out
    RENDERS.clear()
    SEASONS[4] = "k4"
    out = mediux_gaps.fill("plex-1", "2", "tv", 77, None, {}, ["poster", "backdrop"],
                           {"poster": "preset:uniformlogo:mine", "backdrop": "tmdb"}, new_only=True)
    assert out["filled"] == ["season poster 4 made with mine"], out
    assert [(r["include_seasons"], r.get("affected_seasons")) for r in RENDERS] == [(True, [4])], RENDERS
    # Nothing new: nothing drawn again.
    RENDERS.clear()
    out = mediux_gaps.fill("plex-1", "2", "tv", 77, None, {}, ["poster"], {"poster": "preset:uniformlogo:mine"},
                           new_only=True)
    assert not RENDERS and out["filled"] == [], out


def test_no_set_show_with_a_new_season_looks_for_a_set_then_fills():
    _fake(season_keys=(1,))
    _keep({"poster": "preset:uniformlogo:mine"}, ["poster"])
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 77, None, "The Show", ["poster"], "popular", "", True, False,
                     None, None)
    set_fallbacks._mark(G, KEY, set_fallbacks.SEASON, [-1, 1], "mine")
    looked = []
    mediux_client.fetch_sets_now = lambda mt, t: looked.append(t) or []
    got = _spy_fill()
    # Nothing new: no MediUX look, no fill.
    res = mediux_gaps.fill_new({77})
    assert not looked and not got and res["updated"] == [], res
    # Season 2 arrives, still no set: looked for now, then filled as a show with no set.
    SEASONS[2] = "k2"
    res = mediux_gaps.fill_new({77}, ask_mediux=True)
    assert looked == [77], looked
    a, k = got[0]
    assert a[5] == {} and a[6] == ["poster"] and a[7] == {"poster": "preset:uniformlogo:mine"} and k["new_only"], got
    assert res["updated"] == ["The Show: season poster 3 made with mine, until a creator has them"], res
    assert mediux_noset.is_waiting(G, "tv", KEY)


def test_no_set_show_gets_a_set_found_right_then():
    _fake(season_keys=(1, 2))
    _keep({"poster": "preset:uniformlogo:mine"}, ["poster"])
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 77, None, "The Show", ["poster", "backdrop"], "popular", "", True,
                     False, None, None)
    set_fallbacks._mark(G, KEY, set_fallbacks.SEASON, [-1, 1], "mine")
    mediux_client.fetch_sets_now = lambda mt, t: [{"set_id": "8", "creator": "alice", "poster": {"url": "p"}}]
    imported = []
    mf.import_set = lambda *a, **k: imported.append((a, k)) or {"sent": ["poster"], "waiting": [], "errors": []}
    got = _spy_fill()
    res = mediux_gaps.fill_new(None)  # a scan
    a, k = imported[0]
    assert a[5] == "8" and k["fill_new_only"] and k["wait_missing"], imported
    assert k["fill_gaps"] == {"poster": "preset:uniformlogo:mine", "backdrop": "server"}, k
    assert not got, got  # the import filled the new season
    assert not mediux_noset.is_waiting(G, "tv", KEY)
    assert res["updated"] == ["The Show: alice has a set now, poster sent in place of the fillers"], res


def test_followed_show_new_episode_gets_the_kept_card_choice():
    _fake(season_keys=())
    _keep({"title_card": "preset:cards"}, ["title_card"])
    mf.ensure_tables()
    mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 1), "5", "bob", "c", False, "The Show")
    s = {"set_id": "5", "creator": "bob", "title_cards": {1: {1: {"url": "c"}}}}
    mediux_client.cached_show_sets = lambda t: [s]
    eps = [{"key": "e1", "season": 1, "episode": 1}]
    set_fallbacks._episodes = lambda able, out: {"plex-1": list(eps)}
    got = _spy_fill()
    mediux_gaps.fill_new({77})
    assert not got  # every episode is in the set
    eps.append({"key": "e2", "season": 1, "episode": 2})
    mediux_gaps.fill_new({77})
    a, k = got[0]
    assert a[5] is s and a[7] == {"title_card": "preset:cards"} and k["new_only"], got
    # The set isn't cached: can't tell what it has, so nothing is made.
    got.clear()
    mediux_client.cached_show_sets = lambda t: None
    mediux_gaps.fill_new({77})
    assert not got


def test_show_that_left_the_plan_is_forgotten():
    _fake()
    _keep({"poster": "library"})
    got = _spy_fill()
    mediux_gaps.fill_new(None)
    assert not got and not mediux_gaps.any_kept()


def test_new_episode_check_runs_it_before_the_library_fallbacks():
    _fake()
    _keep({"poster": "library"})
    assert tc._has_followed()
    order = []
    tc._pending_cards = lambda *a: []
    tc._resend_reimported = lambda *a: None
    mf.send_new_seasons = lambda *a: {"missing": 0, "errors": [], "updated": []}
    mediux_gaps.fill_new = lambda ids, ask: order.append(("fill", ids, ask)) or {"updated": [], "errors": []}
    set_fallbacks.run_followed = lambda ids, ask: order.append(("library",)) or {"updated": [], "errors": []}
    set_fallbacks.run_design_cards = lambda ids: {"sent": 0, "errors": []}
    tc.send_new_episodes({77}, ask_mediux=True)
    assert order == [("fill", {77}, True), ("library",)], order


if __name__ == "__main__":
    _harness.run([test_remember_keeps_only_real_fills, test_batch_keeps_the_choice_for_found_and_no_set_titles,
                  test_new_only_fills_just_the_new_season, test_no_set_show_with_a_new_season_looks_for_a_set_then_fills,
                  test_no_set_show_gets_a_set_found_right_then,
                  test_followed_show_new_episode_gets_the_kept_card_choice, test_show_that_left_the_plan_is_forgotten,
                  test_new_episode_check_runs_it_before_the_library_fallbacks])
