"""v1.9.120: the title window marks where each episode's card came from:
followed from a set, made in Simposter, a set card no longer followed, or
the server's own image."""
import _harness
from backend import database as db, custom_posters, poster_mode
from backend import mediux_follow as mf, title_cards as tc
from backend.api import mediux_follow as api

EPS = {"plex-1": [{"season": 6, "episode": e, "key": f"ep{e}", "title": f"E{e}"} for e in range(1, 6)]}


def setup():
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES (?,?,?,?,?,?)", ("tv-plex-1", "plex-1", "2", "Only Murders in the Building", 2021, 107113))
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: "group-tv-2"
    custom_posters.group_members = lambda s, l, m: ("group-tv-2", [("plex-1", "2")])
    mf._server_type = lambda sid: "plex"
    tc.episodes = lambda sid, key, refresh=False: EPS.get(sid, [])
    tc._forget_thumb = lambda sid, item: None
    from backend import mediux_first
    mediux_first.is_on = lambda g, m, t, tv=None: False

    class Client:
        def upload_image(self, *a, **k):
            pass
    tc._client = lambda sid: Client()
    import backend.api.save as save
    save.normalize_backdrop_for_plex = lambda b, ct="image/jpeg", for_plex=True: (b, "image/jpeg")


def _sources():
    out = api.api_title_cards_server(server_id="plex-1", library_id="2", tmdb_id=107113)
    return {ep["episode"]: ep["source"] for s in out["seasons"] for ep in s["episodes"]}


def test_each_card_names_its_source():
    setup()
    key = "tmdb:107113"
    # E1: followed from willtong93's set. E2: a set card, then made in Simposter.
    # E3: made in Simposter. E4: a set card no longer followed. E5: the server's own.
    tc._send("plex", "plex-1", "ep1", b"set-1", "set")
    mf.follow("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 1), "23094", "willtong93", "c1", False, "OMITB")
    mf.follow("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 2), "23094", "willtong93", "c2", False, "OMITB")
    tc._send("plex", "plex-1", "ep2", b"made-2", "made")
    mf.drop("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 2), reason="Replaced by a Simposter title card")
    tc._send("plex", "plex-1", "ep3", b"made-3", "made")
    tc._send("plex", "plex-1", "ep4", b"set-4", "set")
    mf.follow("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 4), "23094", "willtong93", "c4", False, "OMITB")
    mf.drop("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 4), reason="Stopped by you")
    # E3: willtong93 still follows E1, so their card replaces E3 once they add one.
    assert _sources() == {1: "set", 2: "made", 3: "made_pending", 4: "unfollowed", 5: "server"}, _sources()


def test_card_sent_before_origin_was_kept():
    """A card sent before v1.9.120 has no origin; with no follow row it was made here."""
    setup()
    tc._remember_sent("plex-1", "ep3", b"old")
    with db.get_db() as c:
        c.execute("UPDATE title_card_sent SET origin = NULL")
        c.commit()
    assert _sources()[3] == "made"
    assert _sources()[1] == "server"


def test_made_card_pending_set_upgrade():
    """pj's case: willtong93's cards are followed for the show, Season 6 cards
    were made in Simposter and the set has none for them yet. The new-episode
    check sends the set's card to an episode with no follow row, so those
    made cards read as pending a set upgrade."""
    setup()
    from backend import mediux_first
    mediux_first.is_on = lambda g, m, t, tv=None: False
    key = "tmdb:107113"
    mf.follow("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(1, 1), "23094", "willtong93", "c", False, "OMITB")
    tc._send("plex", "plex-1", "ep1", b"made-1", "made")   # no follow row: the set will replace it
    tc._send("plex", "plex-1", "ep2", b"made-2", "made")   # replaced a followed card: stays made
    mf.follow("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 2), "23094", "willtong93", "c2", False, "OMITB")
    mf.drop("group-tv-2", "tv", key, mf.TITLE_CARD, tc.follow_index(6, 2), reason="Replaced by a Simposter title card")
    out = api.api_title_cards_server(server_id="plex-1", library_id="2", tmdb_id=107113)
    assert out["upgrade_from"] == "willtong93"
    got = {ep["episode"]: ep["source"] for s in out["seasons"] for ep in s["episodes"]}
    assert got[1] == "made_pending" and got[2] == "made", got
    # MediUX first picks new cards by rank instead: no pending upgrade.
    mediux_first.is_on = lambda g, m, t, tv=None: True
    out = api.api_title_cards_server(server_id="plex-1", library_id="2", tmdb_id=107113)
    assert out["upgrade_from"] is None and out["seasons"][0]["episodes"][0]["source"] == "made"
    # Card follows stopped for the show: plain "made".
    mediux_first.is_on = lambda g, m, t, tv=None: False
    mf.drop("group-tv-2", "tv", key, mf.TITLE_CARD, None, reason="Stopped by you")
    out = api.api_title_cards_server(server_id="plex-1", library_id="2", tmdb_id=107113)
    assert out["upgrade_from"] is None and out["seasons"][0]["episodes"][0]["source"] == "made"


def test_card_source_rules():
    assert tc.card_source({"changed_on": ["Plex"]}, {"status": "following"}) == "changed"
    assert tc.card_source({"sent": True}, {"status": "following"}) == "set"
    assert tc.card_source({}, {"status": "gone"}) == "gone"
    assert tc.card_source({}, {"status": "dropped", "reason": "Replaced by a Simposter title card"}) == "server"
    assert tc.card_source({}, None) == "server"
    assert tc.card_source({"made": True, "sent": True}, None, set_pending=True) == "made_pending"
    assert tc.card_source({"sent": True}, None, set_pending=True) == "made_pending"
    assert tc.card_source({"sent": True}, {"status": "dropped", "reason": "Stopped by you"}, set_pending=True) == "unfollowed"


if __name__ == "__main__":
    _harness.run([test_each_card_names_its_source, test_card_sent_before_origin_was_kept,
                  test_made_card_pending_set_upgrade, test_card_source_rules])
