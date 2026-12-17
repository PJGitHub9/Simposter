"""pr-116 edits: Batch Edit's "Start over with these choices". What was sent
before is ignored: gaps that follow any other set stop following it and get
the fill, and title cards Simposter made or sent before are made again with
this run's preset. Title cards picked by hand are kept. Servers are faked."""
import time

import _harness
from backend import database as db, custom_posters, poster_mode, mediux_ranking
from backend import mediux_follow as mf, mediux_gaps, set_fallbacks, design_preset, piece_plan
from backend import title_cards as tc

G, KEY = "group-tv-7", "tmdb:1399"
COPY = {"server_id": "plex-1", "rating_key": "tv-p", "library_id": "2", "title": "Show", "year": 2020}
RENDERS = []


def _fake(seasons=(1, 2, 3)):
    RENDERS.clear()
    mf.ensure_tables()
    mf._copies = lambda *a: (G, [dict(COPY)])
    custom_posters._season_keys = lambda c: {i: f"k{i}" for i in seasons}
    poster_mode.group_id_for = lambda s, l, m: G
    from backend.api import webhooks
    webhooks._process_webhook_poster_generation = lambda **k: RENDERS.append(k)
    design_preset._exists = lambda t, p: True
    piece_plan._rule_for_key = lambda *a: None
    mediux_ranking.ranking = lambda: ["bob", "willtong93"]


def _following():
    return {(r["piece"], r["season_index"]): r for r in mf.list_for_item(G, "tv", KEY) if r["status"] == "following"}


def test_every_other_set_is_released_and_filled():
    _fake()
    mf.follow(G, "tv", KEY, "poster", -1, "50", "DRK29", "p", False, "Show")
    mf.follow(G, "tv", KEY, "poster", 3, "77", "Bob", "s3", False, "Show")  # a ranked creator
    mf.follow(G, "tv", KEY, "poster", 1, "9", "willtong93", "s1", False, "Show")  # the set imported now
    s = {"set_id": "9", "creator": "willtong93", "poster": None, "season_posters": {1: {"url": "u"}},
         "title_cards": {}}
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, s, ["poster"], {"poster": "preset:uniformlogo:mine"},
                           reset=True)
    assert out["errors"] == [] and out["replaced"] == [], out
    assert out["reset"] == ["show poster and season poster 3: stopped following Bob, DRK29"], out
    assert out["filled"] == ["show poster and season posters 2, 3 made with mine"], out
    assert set(_following()) == {("poster", 1)}, _following()
    with db.get_db() as c:
        reasons = {r[0] for r in c.execute("SELECT status_reason FROM mediux_follows WHERE status='dropped'")}
    assert reasons == {mediux_gaps.RESET_REASON}, reasons


def _cards_setup():
    eps = [{"key": f"e{s}{e}", "season": s, "episode": e} for s, e in ((1, 1), (1, 2), (2, 1), (2, 2))]
    tc._able_copies = lambda *a: (G, [dict(COPY)], [dict(COPY)])
    set_fallbacks._episodes = lambda able, out: {"plex-1": eps}
    set_fallbacks.card_preset = lambda s, l, o=None: o
    set_fallbacks._carded_before = lambda able, e: {(1, 1), (1, 2)}
    rendered = []
    tc.render_cards = lambda *a, only=None, **k: rendered.append(sorted(only)) or {"pairs": sorted(only)}
    return rendered


def test_cards_simposter_sent_are_made_again_hand_picks_kept():
    _fake()
    rendered = _cards_setup()
    keep = db.get_preset
    db.get_preset = lambda t, p: {"id": p, "name": "Cards " + p}
    try:
        set_fallbacks._mark(G, KEY, set_fallbacks.CARD, [tc.follow_index(2, 1)], "old")  # an earlier filler
        mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 2), "60", "DRK29", "c", False, "Show",
                  by_hand=True)
        mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(2, 2), "77", "Bob", "c", False, "Show")
        # Without a start over: carded and filled episodes are left alone.
        out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, {}, ["title_card"], {"title_card": "preset:new"})
        assert rendered == [] and out["filled"] == [], (rendered, out)
        out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, {}, ["title_card"], {"title_card": "preset:new"},
                               reset=True)
    finally:
        db.get_preset = keep
    assert rendered == [[(1, 1), (2, 1), (2, 2)]], rendered
    assert out["filled"] == ["3 title cards made with Cards new"], out
    assert out["reset"] == ["1 title card: stopped following Bob",
                            "2 title cards: replaced what Simposter sent before"], out
    assert out["kept"] == [], out  # the hand pick is counted by import_set
    assert (tc.TITLE_CARD, tc.follow_index(1, 2)) in _following()
    marks = {tc.split_index(i) for i in set_fallbacks._made(G, KEY, set_fallbacks.CARD)}
    assert marks == {(1, 1), (2, 1), (2, 2)}, marks


def test_import_set_leaves_hand_picked_cards():
    import importlib
    importlib.reload(mf)
    _fake()
    mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 2), "60", "DRK29", "c", False, "Show", by_hand=True)
    s = {"set_id": "9", "creator": "willtong93", "poster": None, "season_posters": {},
         "title_cards": {1: {1: {"url": "a"}, 2: {"url": "b"}}}}
    mf._find_set = lambda *a: s
    got, gaps = {}, {}
    tc.import_cards = lambda *a, only=None, **k: got.update(only=only) or {"sent": [(1, 1)], "errors": []}
    mediux_gaps.fill = lambda *a, **k: gaps.update(k) or {"filled": [], "kept": [], "replaced": [], "reset": [],
                                                          "errors": []}
    out = mf.import_set("plex-1", "2", "tv", 1399, None, "9", [mf.TITLE_CARD], False, fill_gaps={"title_card": "server"},
                        reset=True)
    assert got["only"] == {(1, 1)}, got
    assert gaps.get("reset") is True, gaps
    assert out["kept"] == ["1 title card: kept (picked by hand)"], out
    got.clear()
    out = mf.import_set("plex-1", "2", "tv", 1399, None, "9", [mf.TITLE_CARD], False, fill_gaps={"title_card": "server"})
    assert got["only"] is None and out["kept"] == [], (got, out)


def test_batch_start_over_ignores_skip_and_replace():
    import importlib
    importlib.reload(mf)
    _fake()
    got = []
    mf.import_set = lambda *a, **k: got.append(k) or {"status": "ok", "sent": ["poster"], "skipped": [],
                                                      "errors": [], "waiting": [], "filled": [], "kept": [],
                                                      "replaced": [], "reset": ["show poster: stopped following Bob"]}
    mf.pick_ranked = lambda sets, rk, pieces, fb: {"set_id": "9", "creator": "willtong93"}
    from backend import mediux_client
    mediux_client.get_show_sets = lambda t: [{"set_id": "9"}]
    mf.follow(G, "tv", KEY, "poster", -1, "77", "bob", "p", False, "Show")
    kw = dict(source="ranking", fallback_popular=False, skip_following=True, fill_gaps={"poster": "server"},
              wait_missing=True, replace_unranked=True)
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399, "title": "Show"}], ["poster"], reset=True, **kw)
    r = out["results"][0]
    assert got and got[0].get("reset") is True and "replace_unranked" not in got[0], got
    assert r["reset"] == ["show poster: stopped following Bob"], r
    # Without it, the title following bob is skipped as before.
    got.clear()
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399, "title": "Show"}], ["poster"], **kw)
    assert not got and out["results"][0]["detail"] == "Already following bob", out
    # With no fill, a start over does nothing.
    kw2 = dict(kw, fill_gaps=None)
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399}], ["poster"], reset=True, **kw2)
    assert not got, got


def test_api_checks_and_passes_start_over():
    import importlib
    importlib.reload(mf)
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend import mediux_client
    from backend.api import mediux_follow as api
    c = TestClient(app)
    mediux_client.is_enabled = lambda: True
    seen = []
    api.mf.apply_to_titles = lambda *a, **k: seen.append(k) or {"results": [], "applied": 0, "skipped": 0}
    api.mf.schedule_check = lambda: None
    body = {"library_id": "2", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster"],
            "source": "ranking", "fallback_popular": True, "skip_following": True, "replace_unranked": True,
            "fill_gaps": {"poster": "server"}, "reset": True}
    # The replace option's own checks don't apply: a start over covers it.
    assert c.post("/api/mediux-follow/batch", json=body).status_code == 200
    for _ in range(100):
        if not api._batch_state["running"]:
            break
        time.sleep(0.05)
    assert seen and seen[0].get("reset") is True and seen[0].get("skip_following") is False, seen
    assert "replace_unranked" not in seen[0], seen
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": None}).status_code == 400
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_found": False}).status_code == 400


def test_switch_to_ranked_counts_a_start_over_as_not_stopped():
    from backend import mediux_upgrade
    assert not mediux_upgrade._stopped({"status": "dropped", "status_reason": mediux_gaps.RESET_REASON})
    assert mediux_upgrade._stopped({"status": "dropped", "status_reason": "Changed by hand"})


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
