"""pr-116 edits: Batch Edit's "Replace pieces from creators not in your
ranking". Gaps that follow a creator not in the ranking (say a most popular
set pick) stop following it and get the fill, then wait for a ranked creator.
Ranked creators' pieces, the set just imported and title cards picked by hand
are kept. Servers are faked."""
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


def test_unranked_posters_replaced_ranked_kept():
    _fake()
    mf.follow(G, "tv", KEY, "poster", -1, "50", "DRK29", "p", False, "Show")
    mf.follow(G, "tv", KEY, "poster", 1, "50", "DRK29", "s1", False, "Show")
    mf.follow(G, "tv", KEY, "poster", 3, "77", "Bob", "s3", False, "Show")
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, {}, ["poster"], {"poster": "preset:uniformlogo:mine"},
                           replace_unranked=True)
    assert out["errors"] == [], out
    assert out["replaced"] == ["show poster and season poster 1: was DRK29"], out
    assert out["kept"] == ["season poster 3: still follows Bob"], out
    assert out["filled"] == ["show poster and season posters 1, 2 made with mine"], out
    assert set(_following()) == {("poster", 3)}, _following()
    with db.get_db() as c:
        reasons = {r[0] for r in c.execute("SELECT status_reason FROM mediux_follows WHERE creator='DRK29'")}
    assert reasons == {mediux_gaps.REPLACED_REASON}, reasons
    assert set_fallbacks._made(G, KEY, set_fallbacks.SEASON) == {-1, 1, 2}


def test_off_keeps_every_follow():
    _fake()
    mf.follow(G, "tv", KEY, "poster", -1, "50", "DRK29", "p", False, "Show")
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, {}, ["poster"], {"poster": "server"})
    assert out["replaced"] == [] and out["kept"][0] == "show poster: still follows DRK29", out
    assert ("poster", -1) in _following()


def test_the_imported_set_and_hand_picks_are_kept():
    _fake()
    rows = {("poster", 1): {"creator": "DRK29", "set_id": "50", "status_reason": None},
            ("poster", 2): {"creator": "DRK29", "set_id": "60", "status_reason": None},
            (mf.TITLE_CARD, 1001): {"creator": "DRK29", "set_id": "60", "status_reason": mf.BY_HAND},
            ("poster", 3): {"creator": "", "set_id": "70", "status_reason": None},
            ("poster", 4): {"creator": "WILLTONG93", "set_id": "80", "status_reason": None}}
    assert set(mediux_gaps.replaceable(rows, "50")) == {("poster", 2)}


def test_unranked_title_cards_replaced_even_though_simposter_carded_them():
    _fake()
    eps = [{"key": f"e{s}{e}", "season": s, "episode": e} for s, e in ((1, 1), (1, 2))]
    tc._able_copies = lambda *a: (G, [dict(COPY)], [dict(COPY)])
    set_fallbacks._episodes = lambda able, out: {"plex-1": eps}
    set_fallbacks.card_preset = lambda s, l, o=None: o
    set_fallbacks._carded_before = lambda able, e: {(1, 1), (1, 2)}
    rendered = []
    tc.render_cards = lambda *a, only=None, **k: rendered.append(sorted(only)) or {"pairs": sorted(only)}
    keep = db.get_preset
    db.get_preset = lambda t, p: {"id": p, "name": "Cards " + p}
    try:
        mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 1), "50", "DRK29", "c", False, "Show")
        out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, {}, ["title_card"], {"title_card": "preset:abc"},
                               replace_unranked=True)
    finally:
        db.get_preset = keep
    assert out["replaced"] == ["1 title card: was DRK29"], out
    # S1E1 is made though Simposter carded it; S1E2 (carded, not replaced) is not.
    assert rendered == [[(1, 1)]], rendered
    assert out["filled"] == ["1 title card made with Cards abc"], out


def test_batch_skips_only_ranked_follows_and_passes_the_option():
    import importlib
    importlib.reload(mf)
    _fake()
    got = []
    mf.import_set = lambda *a, **k: got.append(k) or {"status": "ok", "sent": ["poster"], "skipped": [],
                                                      "errors": [], "waiting": [], "filled": [], "kept": [],
                                                      "replaced": ["show poster: was DRK29"]}
    mf.pick_ranked = lambda sets, rk, pieces, fb: {"set_id": "9", "creator": "bob"}
    from backend import mediux_client
    mediux_client.get_show_sets = lambda t: [{"set_id": "9"}]
    mf.follow(G, "tv", KEY, "poster", -1, "50", "DRK29", "p", False, "Show")
    kw = dict(source="ranking", fallback_popular=False, skip_following=True, fill_gaps={"poster": "server"},
              wait_missing=True)
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399, "title": "Show"}], ["poster"],
                             replace_unranked=True, **kw)
    r = out["results"][0]
    assert got and got[0].get("replace_unranked") is True, got
    assert r["replaced"] == ["show poster: was DRK29"], r
    # Without the option, a title following DRK29 is skipped as before.
    got.clear()
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399, "title": "Show"}], ["poster"], **kw)
    assert not got and out["results"][0]["detail"] == "Already following DRK29", out
    # A ranked creator's follow still skips it.
    mf.follow(G, "tv", KEY, "poster", 2, "77", "bob", "s2", False, "Show")
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399, "title": "Show"}], ["poster"],
                             replace_unranked=True, **kw)
    assert not got and out["results"][0]["detail"] == "Already following bob", out
    # Ignored with another source.
    kw2 = dict(kw, source="popular", skip_following=False)
    mf.pick_set = lambda sets, creator, pieces: {"set_id": "9", "creator": "bob"}
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1399}], ["poster"], replace_unranked=True, **kw2)
    assert "replace_unranked" not in got[-1], got


def test_api_checks_the_option():
    import importlib
    importlib.reload(mf)
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend import mediux_client
    from backend.api import mediux_follow as api
    c = TestClient(app)
    mediux_client.is_enabled = lambda: True
    seen = {}
    api._start_batch = lambda req, *a, **k: seen.update(r=req.replace_unranked) or {"started": True, "total": 1}
    body = {"library_id": "2", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster"],
            "source": "ranking", "fallback_popular": False, "fill_gaps": {"poster": "server"},
            "replace_unranked": True}
    assert c.post("/api/mediux-follow/batch", json=body).status_code == 200 and seen["r"] is True
    assert c.post("/api/mediux-follow/batch", json={**body, "source": "popular"}).status_code == 400
    assert c.post("/api/mediux-follow/batch", json={**body, "fallback_popular": True}).status_code == 400
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": None}).status_code == 400
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_found": False}).status_code == 400


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
