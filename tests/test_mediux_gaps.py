"""pr-116 edits: Batch Edit's Import from MediUX fills a set's gaps (the show
poster, season posters, the backdrop, title cards) with what the user picks,
keeps them waiting so the creator's piece replaces the filler, and says per
show what was filled, what waits and what went wrong. Servers are faked."""
import _harness
from backend import database as db, mediux_client, custom_posters, poster_mode
from backend import mediux_follow as mf, mediux_gaps, set_fallbacks, design_preset, piece_plan
from backend import title_cards as tc

G, KEY = "group-tv-7", "tmdb:1399"
COPY = {"server_id": "plex-1", "rating_key": "tv-p", "library_id": "2", "title": "Show", "year": 2020}
RENDERS = []
UP = []
SEASONS = {}


def entry(i):
    return {"url": f"https://img.mediux.io/{i}.jpg", "image_id": i}


def _fake(season_keys=(1, 2, 3)):
    RENDERS.clear(); UP.clear(); SEASONS.clear()
    SEASONS.update({i: f"k{i}" for i in season_keys})
    mf._copies = lambda *a: (G, [dict(COPY)])
    custom_posters._season_keys = lambda c: dict(SEASONS)
    poster_mode.group_id_for = lambda s, l, m: G
    from backend.api import webhooks
    webhooks._process_webhook_poster_generation = lambda **k: RENDERS.append(k)
    design_preset._exists = lambda t, p: p != "gone"
    piece_plan._rule_for_key = lambda *a: None


def _set(**kw):
    s = {"set_id": "9", "creator": "willtong93", "poster": entry("p"), "backdrop": None, "logo": None,
         "square_art": None, "thumb": None, "season_posters": {1: entry("s1")}, "title_cards": {}}
    s.update(kw)
    return s


def test_poster_gaps_filled_with_a_preset_and_marked():
    _fake()
    mf.ensure_tables()
    mf.follow(G, "tv", KEY, "poster", 3, "77", "bob", "x", False, "Show")  # season 3 follows another set
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(poster=None), ["poster"],
                           {"poster": "preset:uniformlogo:mine"})
    assert out["errors"] == [], out
    assert out["filled"] == ["show poster and season poster 2 made with mine"], out
    assert out["kept"] == ["season poster 3: still follows bob"], out
    assert [(r["include_seasons"], r.get("affected_seasons"), r["preset_id"], r["source"]) for r in RENDERS] == \
        [(False, None, "mine", "mediux_follow"), (True, [2], "mine", "mediux_follow")], RENDERS
    assert set_fallbacks._made(G, KEY, set_fallbacks.SEASON) == {-1, 2}


def test_keep_the_servers_still_waits_for_the_creator():
    _fake()
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(), ["poster"], {"poster": "server"})
    assert out["filled"] == [] and out["kept"] == ["season posters 2, 3: kept the server's"], out
    assert not RENDERS
    assert set_fallbacks._made(G, KEY, set_fallbacks.SEASON) == {2, 3}
    # Without waiting (the title window), nothing is marked.
    _harness.fresh_db("keep2")
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(), ["poster"], {}, wait=False)
    assert out["kept"] == ["season posters 2, 3: kept the server's"] and not set_fallbacks._made(G, KEY, "season_poster")


def test_library_choice_uses_the_fallback_and_season_choice():
    _fake()
    design_preset.mediux_fallback = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "lib"}
    piece_plan.season_for_key = lambda *a, **k: {"source": "server"}
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(poster=None), ["poster"], {"poster": "library"})
    assert out["filled"] == ["show poster made with lib"], out
    assert out["kept"] == ["season posters 2, 3: kept the server's (the library keeps the server's)"], out
    piece_plan.season_for_key = lambda *a, **k: {"source": "design", "template_id": "uniformlogo", "preset_id": "sea"}
    RENDERS.clear()
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(), ["poster"], {"poster": "library"})
    assert out["filled"] == ["season posters 2, 3 made with sea"] and out["kept"] == [], out


def test_backdrop_from_tmdb_or_kept():
    _fake()
    from backend import batch_art, auto_extras
    calls = []
    batch_art.send_extras = lambda rk, req, is_tv, base: calls.append(req) or {"backdrop": {"sent": ["plex-1"]}}
    out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["backdrop"], {"backdrop": "tmdb"})
    assert out["filled"] == ["backdrop from TMDb"] and calls[0].send_backdrops and calls[0].send_to_plex, (out, calls)
    # The set has one: nothing to fill.
    calls.clear()
    out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(backdrop=entry("b")), ["backdrop"],
                           {"backdrop": "tmdb"})
    assert out == {"filled": [], "kept": [], "replaced": [], "reset": [], "errors": []} and not calls
    # Library: automatic backdrops off -> the server's.
    auto_extras.config_for = lambda *a: {"backdrop": False, "backdrop_source": "tmdb", "backdrop_waiting": "server",
                                         "mediux_backdrop": False, "servers": []}
    piece_plan.extras_for_key = lambda *a: {}
    out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["backdrop"], {"backdrop": "library"})
    assert out["kept"] == ["backdrop: kept the server's (the library keeps the server's)"] and not calls
    batch_art.send_extras = lambda *a: {"backdrop": {"sent": [], "errors": ["no textless backdrop"]}}
    out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["backdrop"], {"backdrop": "tmdb"})
    assert out["errors"] == ["backdrop from TMDb: no textless backdrop"], out


def test_title_card_gaps_made_with_a_preset():
    _fake()
    mf.ensure_tables()
    eps = [{"key": f"e{s}{e}", "season": s, "episode": e} for s, e in ((1, 1), (1, 2), (2, 1), (2, 2))]
    tc._able_copies = lambda *a: (G, [dict(COPY)], [dict(COPY)])
    set_fallbacks._episodes = lambda able, out: {"plex-1": eps}
    set_fallbacks.card_preset = lambda s, l, o=None: o if o != "gone" else None
    keep = db.get_preset
    db.get_preset = lambda t, p: {"id": p, "name": "Cards " + p}
    try:
        _cards_body()
    finally:
        db.get_preset = keep


def _cards_body():
    made = []

    def mk(gid, sid, lib, tmdb, tvdb, ikey, preset, pairs, able, e, out, why, source, **kw):
        made.append((preset, sorted(pairs), source))
        return len(pairs) - 1  # one already had Simposter's card
    set_fallbacks.make_cards = mk
    mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(2, 2), "77", "bob", "x", False, "Show")
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(title_cards={1: {1: {}}}), ["title_card"],
                           {"title_card": "preset:abc"})
    assert made == [("abc", [(1, 2), (2, 1)], "mediux_follow")], made
    assert out["filled"] == ["1 title card made with Cards abc"], out
    assert out["kept"] == ["1 title card: still follow another set",
                           "1 title card: kept (Simposter sent a card there before, or it couldn't be made)"], out
    out = mediux_gaps.fill("plex-1", "2", "tv", 1399, None, _set(), ["title_card"], {"title_card": "preset:gone"})
    assert out["kept"] == ["1 title card: still follow another set",
                           "3 title cards: kept the server's (the preset no longer exists)"], out


def test_thumb_art_gap_made_with_a_preset_or_the_librarys_choice():
    """v1.9.138: a set with no thumb art gets one made for Jellyfin and Emby."""
    _fake()
    from backend import batch_art, auto_extras
    jf = {"server_id": "jellyfin-1", "rating_key": "jf-1", "library_id": "7", "title": "Show", "year": 2020}
    mf._copies = lambda *a: (G, [dict(COPY), dict(jf)])
    calls = []
    batch_art.send_extras = lambda rk, req, is_tv, base: calls.append((rk, req)) or {"thumb_art": {"sent": ["jellyfin-1"]}}
    keep = db.get_preset
    db.get_preset = lambda t, p: {"id": p, "name": "Wide " + p}
    try:
        out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "preset:w1"})
        rk, req = calls[0]
        assert out["filled"] == ["thumb art made with Wide w1"], out
        assert rk == "jf-1" and req.send_thumb_art and not req.send_backdrops and req.thumb_preset_id == "w1"
        assert req.targets == ["jellyfin-1"] and not req.send_to_plex
        # The set has thumb art: nothing to fill.
        calls.clear()
        out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(thumb=entry("t")), ["thumb"], {"thumb": "preset:w1"})
        assert not calls and not out["filled"]
        # Library: thumb art isn't sent there -> the server's is kept.
        auto_extras.config_for = lambda *a: {"thumb": False, "mediux_thumb": False, "thumb_preset_id": None}
        piece_plan.extras_for_key = lambda *a: {}
        out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "library"})
        assert out["kept"] == ["thumb art: kept the server's (the library keeps the server's)"] and not calls
        # Library sends thumb art with its preset; a rule's own preset wins.
        auto_extras.config_for = lambda *a: {"thumb": True, "mediux_thumb": False, "thumb_preset_id": "lib"}
        mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "library"})
        piece_plan.extras_for_key = lambda *a: {"thumb": True, "thumb_preset_id": "rule"}
        mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "library"})
        piece_plan.extras_for_key = lambda *a: {"thumb": False}
        out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "library"})
        assert [r.thumb_preset_id for _k, r in calls] == ["lib", "rule"] and out["kept"], (calls, out)
        # No Jellyfin or Emby copy: nothing to make.
        calls.clear()
        mf._copies = lambda *a: (G, [dict(COPY)])
        out = mediux_gaps.fill("plex-1", "2", "movie", 603, None, _set(), ["thumb"], {"thumb": "preset:w1"})
        assert out["kept"] == ["thumb art: no Jellyfin or Emby copy"] and not calls
    finally:
        db.get_preset = keep


def test_valid_choices():
    ok = [("poster", "server"), ("poster", "library"), ("poster", "preset:uniformlogo:x"), ("backdrop", "tmdb"),
          ("title_card", "preset:abc"), ("title_card", "library"),
          ("thumb", "preset:w1"), ("thumb", "library"), ("thumb", "server")]
    bad = [("poster", "tmdb"), ("poster", "preset:x"), ("backdrop", "preset:a:b"), ("title_card", "preset:"), ("thumb", "tmdb"),
           ("logo", "server")]
    assert all(mediux_gaps.valid_choice(p, v) for p, v in ok)
    assert not any(mediux_gaps.valid_choice(p, v) for p, v in bad)


def _new_season_setup():
    UP.clear(); SEASONS.clear()
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Show',2020,1399,121361)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: G
    custom_posters.group_members = lambda s, l, m: (G, [("plex-1", "2")])
    custom_posters.download = lambda url, force=False: url.encode()
    custom_posters._season_keys = lambda c: dict(SEASONS)
    custom_posters._upload_as_is = lambda c, is_tv, idx, data, *a, **k: UP.append((c["rating_key"], idx, data.decode()))
    mf._server_type = lambda sid: "plex"
    mf.schedule_check = lambda: True
    import importlib
    importlib.reload(mf)  # the real _copies (an earlier test faked it)
    mf._server_type = lambda sid: "plex"
    mf.schedule_check = lambda: True
    mediux_client.get_show_sets = lambda t: mediux_client.cached_show_sets(t)


def test_creator_adds_the_show_poster_and_a_gap_season():
    _new_season_setup()
    # Imported in Batch Edit when the set had only season 1: the show poster
    # and season 2 were filled (marked), season 1 follows the set.
    mf.follow(G, "tv", KEY, "poster", 1, "9", "willtong93", "s1", False, "Show")
    set_fallbacks._mark(G, KEY, set_fallbacks.SEASON, [-1, 2], "mine")
    SEASONS.update({1: "k1", 2: "k2"})
    mediux_client._write_cache("show", 1399, [_set(poster=None)])
    assert mf.send_new_seasons()["sent"] == 0 and not UP
    # The creator adds both.
    mediux_client._write_cache("show", 1399, [_set(season_posters={1: entry("s1"), 2: entry("s2")})])
    out = mf.send_new_seasons()
    assert out["sent"] == 2, out
    assert sorted(u for _k, _i, u in UP) == ["https://img.mediux.io/p.jpg", "https://img.mediux.io/s2.jpg"], UP
    assert out["updated"] == ["Show: Poster, Season 2 poster sent, just added to the set by willtong93"], out
    following = {r["season_index"] for r in mf.list_for_item(G, "tv", KEY) if r["status"] == "following"}
    assert following == {-1, 1, 2}, following


def test_season_rows_alone_with_no_marks_are_left_alone():
    _new_season_setup()
    mf.follow(G, "tv", KEY, "poster", 1, "9", "willtong93", "s1", False, "Show")
    SEASONS.update({1: "k1", 2: "k2"})
    mediux_client._write_cache("show", 1399, [_set(season_posters={1: entry("s1"), 2: entry("s2")})])
    assert mf.send_new_seasons()["sent"] == 0 and not UP


def test_batch_results_name_filled_waiting_and_errors():
    import importlib
    importlib.reload(mf)
    got = []
    mf.import_set = lambda *a, **k: got.append(k) or {
        "status": "partial", "sent": ["poster"], "skipped": [{"piece": "logo", "reason": "No copy can take it"}],
        "errors": ["season 2: timed out"], "waiting": ["backdrop"], "filled": ["season poster 3 made with mine"],
        "kept": []}
    mf.pick_set = lambda sets, creator, pieces: {"set_id": "9", "creator": "bob"}
    mediux_client.get_show_sets = lambda t: [{"set_id": "9"}]
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1, "title": "A"}], ["poster", "backdrop"],
                             fill_gaps={"poster": "server"}, wait_missing=True)
    r = out["results"][0]
    assert got[0]["fill_gaps"] == {"poster": "server"} and got[0]["wait_missing"] is True, got
    assert r["filled"] == ["season poster 3 made with mine"] and r["waiting"] == ["backdrop"], r
    assert r["detail"] == "season 2: timed out; logo: No copy can take it", r
    # No fill: import_set gets neither.
    mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 1}], ["poster"])
    assert "fill_gaps" not in got[-1] and "wait_missing" not in got[-1]


def test_api_checks_fill_gaps_and_waits():
    import importlib
    importlib.reload(mf)
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.api import mediux_follow as api
    c = TestClient(app)
    mediux_client.is_enabled = lambda: True
    seen = {}
    api._start_batch = lambda req, *a, **k: seen.update(fill=req.fill_gaps) or {"started": True, "total": 1}
    body = {"library_id": "2", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster"]}
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": {"poster": "tmdb"}}).status_code == 400
    assert c.post("/api/mediux-follow/batch",
                  json={**body, "fill_gaps": {"poster": "preset:uniformlogo:gone"}}).status_code == 400
    assert c.post("/api/mediux-follow/batch",
                  json={**body, "fill_gaps": {"title_card": "preset:nope"}}).status_code == 400
    r = c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": {"poster": "library", "backdrop": "tmdb"}})
    assert r.status_code == 200 and seen["fill"] == {"poster": "library", "backdrop": "tmdb"}, r.text


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
