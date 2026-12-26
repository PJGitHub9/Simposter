"""pr-116 edits: Batch Edit's "Fill titles when no set is found yet". A title
no set fits gets the Fill gaps choice for each ticked piece and is watched;
the follow check imports the first set found in place of the fillers.
MediUX and servers are faked."""
import _harness
from backend import mediux_client, custom_posters, mediux_follow as mf, mediux_noset, mediux_gaps

G, KEY = "g-ns", "tmdb:55"
COPY = {"server_id": "plex-1", "rating_key": "rk", "library_id": "2", "title": "The Show", "year": 2024}
INCOMPLETE = {"sets": set(), "entities": set(), "names": set(), "incomplete": True}


def full_set(sid, creator):
    e = {"url": "u", "image_id": "i" + sid}
    return {"set_id": sid, "creator": creator, "poster": e, "backdrop": None, "logo": None, "square_art": None,
            "thumb": None, "season_posters": {}, "title_cards": {}}


def feed(entities=(), names=()):
    return lambda stamp: {"sets": set(), "entities": set(entities), "names": set(names), "incomplete": False}


def _fake():
    import importlib
    importlib.reload(mf)
    mf._copies = lambda *a: (G, [dict(COPY)])
    mf.schedule_check = lambda: True
    mediux_client.changes_after = lambda stamp: dict(INCOMPLETE)  # the feed: "can't tell"
    fills = []
    mediux_gaps.fill = lambda *a, **k: fills.append((a, k)) or {"filled": ["show poster made with mine"], "kept": [],
                                                                  "errors": []}
    return fills


def test_no_set_is_filled_and_watched():
    fills = _fake()
    mediux_client.get_show_sets = lambda t: []
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55, "title": "The Show"}], ["poster", "title_card"],
                             source="ranking", fill_no_set={"poster": "preset:uniformlogo:mine"}, wait_missing=True,
                             skip_following=True)
    r = out["results"][0]
    assert r["no_set"] and r["status"] == "ok" and r["waiting"] == ["poster", "title_card"], r
    assert r["filled"] == ["show poster made with mine"], r
    assert "No set yet: filled with presets, waiting for a creator" in r["detail"], r
    assert out["no_set"] == 1 and out["skipped"] == 0, out
    a, k = fills[0]
    assert a[5] == {} and a[7] == {"poster": "preset:uniformlogo:mine"} and k["wait"] is True, fills
    assert mediux_noset.is_waiting(G, "tv", KEY)
    # Run again: left alone, not filled twice.
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55}], ["poster"], source="ranking",
                             fill_no_set={"poster": "server"}, skip_following=True)
    assert out["results"][0]["status"] == "skipped" and "waiting for a creator" in out["results"][0]["detail"]
    assert len(fills) == 1
    # Without the tick box: skipped as before.
    _harness.fresh_db("noset2")
    out = mf.apply_to_titles("plex-1", "2", "tv", [{"tmdb_id": 55}], ["poster"], source="popular")
    assert out["results"][0] == {"title": "55", "tmdb_id": 55, "status": "skipped", "detail": "No MediUX sets"}


def test_check_imports_the_first_set_found():
    _fake()
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 55, None, "The Show", ["poster", "backdrop"], "creator", "bob",
                     True, False, None, "")
    mediux_noset._GAP = 0
    sets = []
    mediux_client.fetch_sets_now = lambda mt, t: list(sets)
    got = []
    mf.import_set = lambda *a, **k: got.append((a, k)) or {"sent": ["poster"], "waiting": ["backdrop"], "errors": []}
    res = mediux_noset.check()
    assert res["checked"] == 1 and not got and mediux_noset.is_waiting(G, "tv", KEY), res
    sets.append({"set_id": "1", "creator": "alice", "poster": {"url": "x"}})  # not the chosen creator
    mediux_noset.check()
    assert not got
    sets.append({"set_id": "2", "creator": "bob", "poster": {"url": "y"}})
    res = mediux_noset.check()
    a, k = got[0]
    assert a[5] == "2" and a[6] == ["poster", "backdrop"], got
    assert k["wait_missing"] and k["fill_gaps"] == {"poster": "server", "backdrop": "server"}, k
    assert k["card_overlays"] == "", k
    assert not mediux_noset.is_waiting(G, "tv", KEY)
    assert res["updated"] == ["The Show: bob has a set now, poster sent in place of the fillers"], res


def test_outage_leaves_it_waiting():
    _fake()
    mediux_noset.add(G, "movie", "tmdb:9", "plex-1", "2", 9, None, "M", ["poster"], "popular", "", True, False,
                     None, None)
    mediux_client.fetch_sets_now = lambda mt, t: None
    res = mediux_noset.check()
    assert res["skipped_outage"] and mediux_noset.is_waiting(G, "movie", "tmdb:9")


def _two_waiting():
    _fake()
    mediux_noset._GAP = 0
    mediux_noset.add(G, "tv", "tmdb:1", "plex-1", "2", 1, None, "Show One", ["poster"], "popular", "", True, False,
                     None, None)
    mediux_noset.add(G, "tv", "tmdb:2", "plex-1", "2", 2, None, "Show Two", ["poster"], "popular", "", True, False,
                     None, None)
    mediux_client._remember_id("shows", 1, 100, None)
    mediux_client._remember_id("shows", 2, 200, None)
    reads = []
    mediux_client.fetch_sets_now = lambda mt, t: reads.append(t) or []
    return reads


def test_feed_decides_which_titles_are_read():
    """v2.1.1-beta.3: MediUX asks apps to sync from its feeds, not check every
    title. Only a title whose MediUX id is in the changed-sets feed is read;
    the others are marked looked at without a request."""
    reads = _two_waiting()
    mediux_noset._touch(mediux_noset.row(G, "tv", "tmdb:2"), "2026-01-01T00:00:00+00:00")
    mediux_client.changes_after = feed(entities={("show", 100), ("movie", 200)})  # a film with id 200: not ours
    res = mediux_noset.check()
    assert reads == [1] and res["checked"] == 1 and res["feed_skipped"] == 1, (reads, res)
    assert mediux_noset.row(G, "tv", "tmdb:2")["checked_at"] > "2026-01-01", "unchanged title marked looked at"
    # A feed that can't tell (day missing or truncated) reads both.
    reads.clear()
    mediux_client.changes_after = lambda stamp: dict(INCOMPLETE)
    mediux_noset.check()
    assert sorted(reads) == [1, 2], reads
    # The feed is down: nothing read, nothing marked.
    reads.clear()
    mediux_client.changes_after = lambda stamp: None
    res = mediux_noset.check()
    assert res["skipped_outage"] and not reads, res


def test_title_mediux_didnt_know():
    """No MediUX id (its lookup was a 404): read when a feed entry has its
    name, and on the weekly full check; never learnt yet: read."""
    reads = _two_waiting()
    mediux_client._remember_id("shows", 1, None, None)
    mediux_client.changes_after = feed()
    mediux_noset.check()
    assert reads == [], reads
    mediux_client.changes_after = feed(names={("show", "showone")})
    mediux_noset.check()
    assert reads == [1], reads
    reads.clear()
    mediux_client.changes_after = feed()
    mediux_noset.check(full=True)
    assert reads == [1], reads  # the weekly full check asks again; title 2 is known and unchanged
    reads.clear()
    with mediux_noset.db.get_db() as c:
        mediux_client._ids_table(c)
        c.execute("DELETE FROM mediux_ids WHERE tmdb_id=2"); c.commit()
    mediux_noset.check()
    assert reads == [2], reads  # id never learnt


def test_cached_set_it_would_take_is_read():
    """A ranking change: the cached sets already have a set the title would
    take, so it's read fresh (and imported) though the feed shows nothing."""
    reads = _two_waiting()
    mediux_client.changes_after = feed()
    mediux_client._write_cache("tv", 2, [full_set("4", "c")])
    mediux_noset.check()
    assert reads == [2], reads


def test_daily_limit_leaves_the_rest_due():
    reads = _two_waiting()
    mediux_noset._DAILY_LIMIT = 1
    mediux_noset._touch(mediux_noset.row(G, "tv", "tmdb:1"), "2026-01-02T00:00:00+00:00")
    mediux_noset._touch(mediux_noset.row(G, "tv", "tmdb:2"), "2026-01-01T00:00:00+00:00")
    try:
        mediux_client.changes_after = feed(entities={("show", 100), ("show", 200)})
        mediux_noset.check()
        assert reads == [2], reads                       # oldest look first
        mediux_noset.check()
        assert reads == [2, 1], reads                    # the other one stayed due
    finally:
        mediux_noset._DAILY_LIMIT = 100


def test_a_set_imported_another_way_ends_the_wait():
    _fake()
    mediux_noset.add(G, "tv", KEY, "plex-1", "2", 55, None, "The Show", ["poster"], "popular", "", True, False,
                     None, None)
    mf._find_set = lambda mt, tmdb, sid: {"set_id": "3", "creator": "c", "poster": {"url": "u"}}
    mf._import_posters = lambda *a, **k: a[12].append("poster")
    mf.import_set("plex-1", "2", "tv", 55, None, "3", ["poster"], False)
    assert not mediux_noset.is_waiting(G, "tv", KEY)


def test_api_tick_boxes():
    import importlib
    importlib.reload(mf)
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.api import mediux_follow as api
    c = TestClient(app)
    mediux_client.is_enabled = lambda: True
    got = {}
    mf.apply_to_titles = lambda *a, **k: got.update(k) or {"results": [], "applied": 0, "skipped": 0, "no_set": 0}
    body = {"library_id": "2", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster"]}
    assert c.post("/api/mediux-follow/batch", json={**body, "fill_no_set": True}).status_code == 400
    import time
    r = c.post("/api/mediux-follow/batch", json={**body, "fill_gaps": {"poster": "library"}, "fill_found": False,
                                                 "fill_no_set": True})
    assert r.status_code == 200, r.text
    for _ in range(50):
        if not api._batch_state["running"]:
            break
        time.sleep(0.05)
    assert got.get("fill_no_set") == {"poster": "library"} and "fill_gaps" not in got and got["wait_missing"], got


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
