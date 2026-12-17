"""pr-116 edits, new-user review fixes: Batch Edit can leave MediUX (auto pick)
titles alone, fill a set's gaps from your other ranked creators first, and
keeps pieces you stopped or replaced by hand; the Poster plan says when other
pieces follow a set. MediUX and servers are faked."""
import time

import _harness
from backend import database as db, custom_posters, mediux_ranking, mediux_gaps, mediux_upgrade, poster_plan
from backend import mediux_follow as mf
from backend import title_cards as tc

G, KEY = "g-rf", "tmdb:77"
COPY = {"server_id": "plex-1", "rating_key": "rk", "library_id": "2", "title": "Show", "year": 2024}
ORIG = {n: getattr(mf, n) for n in ("import_set", "_find_set", "_copies", "_import_posters", "_import_art")}
SENT = []


def _fake(main, seasons=(1, 2)):
    for n, f in ORIG.items():
        setattr(mf, n, f)
    SENT.clear()
    mf.ensure_tables()
    mf._find_set = lambda mt, t, sid: dict(main) if str(sid) == str(main["set_id"]) else None
    mf._copies = lambda *a: (G, [dict(COPY)])
    custom_posters._item_key = lambda mt, t, tv: KEY
    custom_posters._season_keys = lambda c: {i: f"k{i}" for i in seasons}

    def posters(gid, mt, tmdb, tvdb, ikey, copies, entries, set_id, creator, wo, title, year, sent, errors,
                set_mode=True, overlay_preset=None, done_out=None):
        for i in entries:
            mf.follow(gid, mt, ikey, "poster", i, set_id, creator, "img", wo, title)
            SENT.append(("poster", i, set_id))
        if done_out is not None:
            done_out |= set(entries)
        if entries and "poster" not in sent:
            sent.append("poster")
    mf._import_posters = posters

    def art(gid, mt, ikey, copies, piece, entry, set_id, creator, title, sent, skipped, errors):
        mf.follow(gid, mt, ikey, piece, -1, set_id, creator, "img", False, title)
        SENT.append((piece, -1, set_id))
        sent.append(piece)
        return True
    mf._import_art = art

    def cards(server_id, library_id, tmdb, tvdb, set_id, set_entry=None, only=None, **k):
        have = {(int(n), int(e)) for n, eps in (set_entry.get("title_cards") or {}).items() for e in eps}
        pairs = sorted(have if only is None else have & set(only))
        for s, e in pairs:
            mf.follow(G, "tv", KEY, mf.TITLE_CARD, tc.follow_index(s, e), set_id, set_entry.get("creator"), "c",
                      False, "Show")
            SENT.append(("card", (s, e), set_id))
        return {"sent": bool(pairs), "pairs": pairs, "errors": []}
    tc.import_cards = cards


MAIN = {"set_id": "1", "creator": "Bob", "poster": {"url": "p"}, "season_posters": {1: {"url": "s1"}},
        "title_cards": {1: {1: {"url": "c11"}}}}
OTHER = {"set_id": "2", "creator": "Ann", "poster": {"url": "p2"}, "season_posters": {2: {"url": "s2"}},
         "backdrop": {"url": "b2"}, "title_cards": {1: {1: {"url": "x"}, 2: {"url": "c12"}}}}


def _following():
    return {(r["piece"], int(r["season_index"])): r["set_id"]
            for r in mf.list_for_item(G, "tv", KEY) if r["status"] == "following"}


def test_other_ranked_order():
    sets = [{"set_id": "1", "creator": "Bob"}, {"set_id": "2", "creator": "Ann", "popularity": 1},
            {"set_id": "3", "creator": "Ann", "popularity": 9}, {"set_id": "4", "creator": "Zed"},
            {"set_id": "5", "creator": "Cat"}]
    got = [s["set_id"] for s in mf.other_ranked(sets, ["cat", "bob", "ann"], "1")]
    assert got == ["5", "3", "2"], got  # ranked only, best first, then most popular


def test_gaps_come_from_other_creators_before_the_fill():
    _fake(MAIN)
    seen = {}
    real_fill = mediux_gaps.fill
    mediux_gaps.fill = lambda *a, **k: seen.update(s=a[5]) or {"filled": [], "kept": [], "replaced": [],
                                                              "reset": [], "errors": []}
    try:
        out = mf.import_set("plex-1", "2", "tv", 77, None, "1", ["poster", "backdrop", mf.TITLE_CARD], False,
                            fill_gaps={"poster": "server"}, others=[OTHER])
    finally:
        mediux_gaps.fill = real_fill
    f = _following()
    assert f[("poster", -1)] == "1" and f[("poster", 1)] == "1" and f[("poster", 2)] == "2", f
    assert f[("backdrop", -1)] == "2", f
    assert f[(mf.TITLE_CARD, 1001)] == "1" and f[(mf.TITLE_CARD, 1002)] == "2", f
    assert out["others"] == ["season poster 2 from Ann", "backdrop from Ann", "1 title card from Ann"], out
    assert not [x for x in out["skipped"] if x["reason"] == "Not in this set"], out
    # The fill sees the merged set, so it finds no gap there.
    s = seen["s"]
    assert s["backdrop"] and 2 in s["season_posters"] and 2 in s["title_cards"][1], s


def test_other_creators_leave_taken_and_stopped_gaps():
    _fake(MAIN)
    mf.follow(G, "tv", KEY, "poster", 2, "9", "Kim", "k", False, "Show")      # follows another set
    mf.follow(G, "tv", KEY, "backdrop", -1, "1", "Bob", "b", False, "Show")
    mf.drop(G, "tv", KEY, "backdrop", -1, reason="Stopped by you")             # stopped by hand
    out = mf.import_set("plex-1", "2", "tv", 77, None, "1", ["poster", "backdrop"], False,
                        keep_stopped=True, others=[OTHER])
    f = _following()
    assert f[("poster", 2)] == "9" and ("backdrop", -1) not in f, f
    assert out["others"] == [], out
    assert {"piece": "backdrop", "reason": "Not in this set"} in out["skipped"], out


def test_keep_stopped_leaves_hand_stopped_pieces():
    _fake(MAIN)
    mf.follow(G, "tv", KEY, "poster", 1, "1", "Bob", "s", False, "Show")
    mf.drop(G, "tv", KEY, "poster", 1, reason="Changed by hand")
    mf.follow(G, "tv", KEY, mf.TITLE_CARD, 1001, "1", "Bob", "c", False, "Show")
    mf.drop(G, "tv", KEY, mf.TITLE_CARD, 1001, reason="Replaced by a Simposter title card")
    out = mf.import_set("plex-1", "2", "tv", 77, None, "1", ["poster", mf.TITLE_CARD], False, keep_stopped=True)
    assert ("poster", 1, "1") not in SENT and ("poster", -1, "1") in SENT, SENT
    assert not [x for x in SENT if x[0] == "card"], SENT
    assert out["kept"] == [f"2 pieces from this set: {mediux_gaps.STOPPED_LINE}"], out
    # A start over sends them again.
    SENT.clear()
    mf.import_set("plex-1", "2", "tv", 77, None, "1", ["poster", mf.TITLE_CARD], False, reset=True)
    assert ("poster", 1, "1") in SENT and ("card", (1, 1), "1") in SENT, SENT


def test_fill_keeps_hand_stopped_gaps():
    _fake(MAIN, seasons=(1, 2, 3))
    from backend import poster_mode, design_preset, piece_plan
    from backend.api import webhooks
    renders = []
    poster_mode.group_id_for = lambda s, l, m: G
    webhooks._process_webhook_poster_generation = lambda **k: renders.append(k)
    design_preset._exists = lambda t, p: True
    piece_plan._rule_for_key = lambda *a: None
    mf.follow(G, "tv", KEY, "poster", 3, "9", "Kim", "k", False, "Show")
    mf.drop(G, "tv", KEY, "poster", 3, reason="Stopped by you")
    s = {"set_id": "1", "creator": "Bob", "poster": {"url": "p"}, "season_posters": {1: {"url": "u"}}}
    out = mediux_gaps.fill("plex-1", "2", "tv", 77, None, s, ["poster"], {"poster": "preset:uniformlogo:mine"})
    assert out["kept"] == [f"season poster 3: {mediux_gaps.STOPPED_LINE}"], out
    assert out["filled"] == ["season poster 2 made with mine"], out
    out = mediux_gaps.fill("plex-1", "2", "tv", 77, None, s, ["poster"], {"poster": "preset:uniformlogo:mine"},
                           reset=True)
    assert "season posters 2, 3 made with mine" in out["filled"], out


def test_batch_skips_auto_pick_and_marks_one_creator():
    _fake(MAIN)
    from backend import mediux_client, mediux_first
    calls, marks = [], []
    mf.import_set = lambda *a, **k: calls.append(k) or {"status": "ok", "sent": ["poster"], "skipped": [],
                                                        "errors": [], "waiting": []}
    mediux_upgrade.mark_picked = lambda *a, by_hand: marks.append(by_hand)
    mediux_client.get_show_sets = lambda t: [MAIN, OTHER]
    mediux_first.is_on = lambda *a: True
    titles = [{"tmdb_id": 77, "title": "Show"}]
    out = mf.apply_to_titles("plex-1", "2", "tv", titles, ["poster"], creator="Bob", include_auto_pick=False)
    assert out["results"][0]["detail"] == mf.AUTO_PICK_LEFT and not calls, out
    # A boxset names its set, so auto pick doesn't hold it back.
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 77, "set_id": "1"}], ["poster"], include_auto_pick=False)
    assert len(calls) == 1 and "keep_stopped" not in calls[0], calls
    mediux_first.is_on = lambda *a: False
    calls.clear()
    mf.apply_to_titles("plex-1", "2", "tv", titles, ["poster"], creator="Bob", include_auto_pick=False)
    assert calls and calls[0].get("keep_stopped") is True and "others" not in calls[0], calls
    assert marks[-1] is True, marks   # One creator counts as picked by hand
    mediux_ranking.ranking = lambda: ["bob", "ann"]
    calls.clear()
    mf.apply_to_titles("plex-1", "2", "tv", titles, ["poster"], source="ranking", fill_others=True)
    assert [o["set_id"] for o in calls[0]["others"]] == ["2"], calls
    assert marks[-1] is False, marks


def test_poster_plan_names_other_follows():
    mf.ensure_tables()
    assert poster_plan.other_follows(G, "tv", KEY) is None
    mf.follow(G, "tv", KEY, mf.TITLE_CARD, 1001, "1", "Bob", "c", False, "Show")
    mf.follow(G, "tv", KEY, "poster", 2, "1", "Bob", "s", False, "Show")
    got = poster_plan.other_follows(G, "tv", KEY)
    assert got["creators"] == ["Bob"] and sorted(got["pieces"]) == ["season posters", "title cards"], got
    mf.follow(G, "tv", KEY, "poster", -1, "1", "Bob", "p", False, "Show")
    assert poster_plan.other_follows(G, "tv", KEY) is None


def test_api_needs_ranking_for_other_creators():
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
            "source": "popular", "fill_others": True}
    r = c.post("/api/mediux-follow/batch", json=body)
    assert r.status_code == 400 and "creator order" in r.json()["detail"], r.text
    body.update(source="ranking", fallback_popular=True)
    assert c.post("/api/mediux-follow/batch", json=body).status_code == 200
    for _ in range(100):
        if not api._batch_state["running"]:
            break
        time.sleep(0.05)
    assert seen and seen[0].get("fill_others") is True and seen[0].get("include_auto_pick") is False, seen
    importlib.reload(mf)


if __name__ == "__main__":
    _harness.run([test_other_ranked_order, test_gaps_come_from_other_creators_before_the_fill,
                  test_other_creators_leave_taken_and_stopped_gaps, test_keep_stopped_leaves_hand_stopped_pieces,
                  test_fill_keeps_hand_stopped_gaps, test_batch_skips_auto_pick_and_marks_one_creator,
                  test_poster_plan_names_other_follows, test_api_needs_ranking_for_other_creators])
