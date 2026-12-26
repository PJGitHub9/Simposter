"""pr-116 edits: with "Switch followed sets to a higher-ranked creator" on, the
daily check moves a followed title to a better-ranked creator's set, keeping
stopped pieces and hand-picked title cards. MediUX and servers are faked."""
import _harness
from backend import mediux_client, mediux_first, mediux_ranking, notify_lines, mediux_gaps
from backend import mediux_follow as mf, mediux_upgrade
from backend import title_cards as tc

G, KEY = "g-up", "tmdb:31"
COPY = {"server_id": "plex-1", "rating_key": "rk", "library_id": "2", "title": "Good Cop", "year": 2024}
SETTINGS = {}
ORIG_IMPORT = mf.import_set
INCOMPLETE = {"sets": set(), "entities": set(), "names": set(), "incomplete": True}


def _fake(**settings):
    SETTINGS.clear()
    SETTINGS.update({"creatorRanking": ["willtong93", "koltom"], "switchToRanked": True})
    SETTINGS.update(settings)
    mediux_ranking._mediux_settings = lambda: dict(SETTINGS)
    mf.import_set = ORIG_IMPORT
    mf._copies = lambda *a: (G, [dict(COPY)])
    mf._member_for_group = lambda g, mt, t: ("plex-1", "2")
    mf.schedule_check = lambda: True
    mediux_first.is_on = lambda *a: False
    notify_lines.library_name = lambda **k: "TV"
    mf.ensure_tables()
    mediux_upgrade._GAP = 0
    # Reads go through get_*_sets, which each test fakes; the feed is "can't tell".
    mediux_client.fetch_sets_now = lambda mt, t: (mediux_client.get_show_sets(t) if mt == "tv"
                                                  else mediux_client.get_movie_sets(t))
    mediux_client.changes_after = lambda stamp: dict(INCOMPLETE)
    got = []
    mf.import_set = lambda *a, **k: got.append((a, k)) or {"sent": ["poster"], "waiting": [], "errors": []}
    return got


def _follow_pejamas():
    mf.follow(G, "tv", KEY, "poster", -1, "41625", "Pejamas", "a", True, "Good Cop")
    mf.follow(G, "tv", KEY, "poster", 1, "41625", "Pejamas", "b", True, "Good Cop")
    mf.follow(G, "tv", KEY, "poster", 2, "41625", "Pejamas", "c", True, "Good Cop")


def _sets(*more):
    base = [{"set_id": "41625", "creator": "Pejamas", "poster": {"url": "p"}}]
    return base + list(more)


def test_switches_to_a_ranked_creator():
    got = _fake()
    _follow_pejamas()
    mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 1), "41625", "Pejamas", "t", False, "Good Cop")
    mf.follow(G, "tv", KEY, tc.TITLE_CARD, tc.follow_index(1, 2), "99", "koltom", "h", False, "Good Cop",
              by_hand=True)
    mf.drop(G, "tv", KEY, "poster", 2)  # changed by hand
    mf.mark_gone(G, "tv", KEY, "poster", 1)  # the creator removed it: the new set may send it
    sets = _sets()
    mediux_client.get_show_sets = lambda t: list(sets)
    res = mediux_upgrade.check()
    assert res["checked"] == 1 and not got, res  # no ranked creator yet
    sets.append({"set_id": "777", "creator": "willtong93", "poster": {"url": "w"}, "title_cards": {1: {1: {}}}})
    res = mediux_upgrade.check()
    a, k = got[0]
    assert a[5] == "777" and a[6] == ["poster", "title_card"] and a[7] is True, got
    assert k["wait_missing"] and k["skip_cards"] == {(1, 2)}, k  # the hand-picked card stays
    assert k["skip_seasons"] == {2}, k  # stopped season 2 stays
    assert "fill_gaps" not in k, k
    assert res["updated"] == ["Good Cop: switched to willtong93 (#1)'s set from Pejamas, poster sent"], res


def test_off_or_no_better_creator_leaves_it():
    got = _fake(switchToRanked=False)
    _follow_pejamas()
    mediux_client.get_show_sets = lambda t: _sets({"set_id": "777", "creator": "willtong93", "poster": {"u": 1}})
    assert mediux_upgrade.check()["checked"] == 0 and not got
    # On, following #2: an unranked creator or #2 again never wins; #1 does.
    _fake()
    mf.follow(G, "movie", "tmdb:8", "poster", -1, "5", "koltom", "a", False, "Film")
    mediux_client.get_movie_sets = lambda t: [{"set_id": "5", "creator": "koltom", "poster": {"u": 1}},
                                              {"set_id": "6", "creator": "Pejamas", "poster": {"u": 2}},
                                              {"set_id": "7", "creator": "koltom", "poster": {"u": 3}}]
    mediux_client.get_show_sets = lambda t: []
    got = _fake()
    mediux_upgrade.check()
    assert not got, got


def test_hand_imports_stay_unless_allowed_and_kept_fill_is_used():
    got = _fake()
    _follow_pejamas()
    mediux_upgrade.mark_picked("plex-1", "2", "tv", 31, None, by_hand=True)
    mediux_client.get_show_sets = lambda t: _sets({"set_id": "777", "creator": "willtong93", "poster": {"u": 1}})
    mediux_upgrade.check()
    assert not got
    _fake(switchHandPicked=True)
    mediux_gaps.remember("plex-1", "2", "tv", 31, None, "Good Cop", ["poster"], {"poster": "preset:uniformlogo:mine"})
    got = _fake(switchHandPicked=True)
    mediux_upgrade.check()
    a, k = got[0]
    assert k["fill_gaps"] == {"poster": "preset:uniformlogo:mine"}, k
    # Batch Edit clears the hand mark.
    mediux_upgrade.mark_picked("plex-1", "2", "tv", 31, None, by_hand=False)
    assert not mediux_upgrade.picked_by_hand(G, "tv", KEY)


def test_mediux_first_titles_are_left_alone():
    got = _fake()
    _follow_pejamas()
    mediux_first.is_on = lambda *a: True
    mediux_client.get_show_sets = lambda t: _sets({"set_id": "777", "creator": "willtong93", "poster": {"u": 1}})
    mediux_upgrade.check()
    assert not got


def _cached(*sets):
    """Sets as the cache keeps them (every piece key, image ids)."""
    out = []
    for x in sets:
        e = {"url": "u", "image_id": "i" + x["set_id"]}
        out.append({"set_id": x["set_id"], "creator": x["creator"], "poster": e, "backdrop": None, "logo": None,
                    "square_art": None, "thumb": None, "season_posters": {}, "title_cards": {}})
    return out


def test_reads_only_titles_the_feed_points_to():
    """v2.1.1-beta.3: MediUX's "sync from feeds" rule. A title whose MediUX id
    isn't in the changed-sets feed is worked out from its cached sets; one in
    the feed is read fresh. The daily limit counts reads only."""
    got = _fake()
    _follow_pejamas()
    mediux_client._remember_id("shows", 31, 500, None)
    reads = []
    mediux_client.fetch_sets_now = lambda mt, t: reads.append(t) or _sets(
        {"set_id": "777", "creator": "willtong93", "poster": {"u": 1}})
    mediux_client.changes_after = lambda stamp: {"sets": set(), "entities": {("show", 999)}, "names": set(),
                                                 "incomplete": False}
    mediux_client._write_cache("tv", 31, _cached(*_sets()))
    res = mediux_upgrade.check()
    assert res["checked"] == 1 and res["asked"] == 0 and not reads and not got, res  # unchanged: cache only
    # A ranking change works from the cache, with no read.
    mediux_client._write_cache("tv", 31, _cached(*_sets({"set_id": "8", "creator": "koltom"})))
    mediux_upgrade.check()
    assert not reads and got and got[-1][0][5] == "8", got
    # The show's set changed on MediUX: read fresh.
    got.clear()
    mediux_client.changes_after = lambda stamp: {"sets": set(), "entities": {("show", 500)}, "names": set(),
                                                 "incomplete": False}
    mediux_upgrade.check()
    assert reads == [31] and got[-1][0][5] == "777", (reads, got)
    # The feed is down: nothing read, nothing switched.
    got.clear(); reads.clear()
    mediux_client.changes_after = lambda stamp: None
    res = mediux_upgrade.check()
    assert res["skipped_outage"] and not reads and not got, res


def test_import_set_leaves_skipped_seasons():
    _fake()
    mf.import_set = ORIG_IMPORT
    s = {"set_id": "777", "creator": "w", "poster": {"url": "p"}, "season_posters": {1: {"url": "s1"}, 2: {"url": "s2"}}}
    mf._find_set = lambda mt, t, sid: s
    sent = []
    mf._import_posters = lambda gid, mt, t, tv, ik, copies, entries, *a, **k: sent.append(sorted(entries))
    mf.import_set("plex-1", "2", "tv", 31, None, "777", ["poster"], False, skip_seasons={2})
    assert sent == [[-1, 1]], sent
    out = mf.import_set("plex-1", "2", "tv", 31, None, "777", ["poster"], False, skip_seasons={-1, 1, 2},
                        wait_missing=True)
    assert out["skipped"] == [{"piece": "poster", "reason": "Left as it is"}] and not out["waiting"], out


def test_hand_import_api_marks_it():
    import importlib
    importlib.reload(mf)
    _fake()
    from fastapi.testclient import TestClient
    from backend.main import app
    mf.import_set = lambda *a, **k: {"status": "ok", "sent": ["poster"], "waiting": [], "errors": []}
    mf._copies = lambda *a: (G, [dict(COPY)])
    c = TestClient(app)
    r = c.post("/api/mediux-follow/import", json={"server_id": "plex-1", "library_id": "2", "media_type": "tv",
                                                  "tmdb_id": 31, "set_id": "41625", "pieces": ["poster"],
                                                  "with_overlays": False})
    assert r.status_code == 200, r.text
    assert mediux_upgrade.picked_by_hand(G, "tv", KEY)


if __name__ == "__main__":
    _harness.run([test_switches_to_a_ranked_creator, test_off_or_no_better_creator_leaves_it,
                  test_hand_imports_stay_unless_allowed_and_kept_fill_is_used, test_mediux_first_titles_are_left_alone,
                  test_reads_only_titles_the_feed_points_to, test_import_set_leaves_skipped_seasons, test_hand_import_api_marks_it])
