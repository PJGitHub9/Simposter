"""v1.9.64: title card History lines, MediUX first stops when the plan changes
mid-run, and a Radarr event with no movie id is ignored (not an error)."""
import _harness
from backend import database as db, mediux_follow as mf, mediux_first as mx, poster_mode
from backend.api import webhooks
from test_mediux_first import setup, show_set, entry, EPISODES, CARDS, SENT, refresh, GID


def _history():
    with db.get_db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM poster_history WHERE action='title_cards_sent'")]


def test_history_line_new_and_replaced():
    from backend import title_cards as tc
    copies = [{"server_id": "plex-1", "rating_key": "tv-p", "library_id": "2", "title": "Dig", "year": 2026}]
    tc._history(copies, copies, {"plex-1": 10}, "Dig", "tallinex", {"new": 6, "updated": 0, "replaced": 4},
                ["willtong93"], "manual")
    rows = _history()
    assert len(rows) == 1 and rows[0]["detail"] == "10 title cards from tallinex (6 new, 4 replaced willtong93's)", rows
    assert rows[0]["source"] == "manual" and rows[0]["server_id"] == "plex-1"


def test_history_line_doesnt_stop_following():
    mf.follow(GID, "tv", "tmdb:1399", mf.TITLE_CARD, 1001, "t", "tallinex", "x", False, "Ted Lasso")
    mf.on_history("tv-p", "plex-1", "title_cards_sent", "manual", mf.TITLE_CARD, title="Ted Lasso", library_id="2")
    r = next(r for r in mf.list_for_item(GID, "tv", "tmdb:1399") if r["season_index"] == 1001)
    assert r["status"] == "following"


def test_mediux_first_stops_when_plan_changes_mid_run():
    w = show_set("w", "willtong93", cards={1: {1: entry("w11")}})
    setup([w], seasons=())
    EPISODES.extend([{"key": "e1", "season": 1, "episode": 1}])
    real = mf._import_posters
    def switch_then_send(*a, **k):
        real(*a, **k)   # the poster goes out, then the user picks a set by hand
        poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "leave_alone")
    mf._import_posters = switch_then_send
    out = refresh()
    assert SENT and CARDS == [], (SENT, CARDS)       # no title cards over the user's choice
    assert out["skipped"] == "plan changed while sending", out


def test_radarr_event_without_movie_is_ignored():
    webhooks._resolve_webhook_target = lambda *a: ("plex", None, None, [])
    out = webhooks.radarr_webhook("uniformlogo", "pj", None, payload={"eventType": "Download", "movie": {}},
                                  test=False, library_id=None, server_id=None, group_id=None, group=None)
    assert out["status"] == "ignored", out


def test_radarr_id_from_remote_movie():
    seen = {}
    webhooks._resolve_webhook_target = lambda *a: ("plex", None, None, [])
    webhooks.find_plex_movie_by_tmdb_id = lambda tmdb, lib: seen.setdefault("tmdb", tmdb) and None
    out = webhooks.radarr_webhook("uniformlogo", "pj", None,
                                  payload={"eventType": "Download", "movie": {}, "remoteMovie": {"tmdbId": 603, "title": "The Matrix"}},
                                  test=True, library_id=None, server_id=None, group_id=None, group=None)
    assert seen.get("tmdb") == 603, (seen, out)


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
