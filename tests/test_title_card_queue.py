"""v1.9.63: title card imports queue instead of refusing, and cards picked by
hand in the title window aren't replaced by MediUX first."""
import threading
import time
import _harness
from backend import title_cards as tc, mediux_follow as mf, poster_mode, mediux_first as mx
from test_mediux_first import setup, show_set, entry, EPISODES, CARDS, refresh, GID

KEY = "tmdb:1399"


def _fake_jobs():
    gate = threading.Event()
    ran = []

    def fake(server_id, library_id, tmdb_id, tvdb_id, set_id, only=None, progress=None, by_hand=False, **kw):
        ran.append((tmdb_id, set_id, by_hand))
        if tmdb_id == 1:
            gate.wait(5)
        return {"sent": tmdb_id, "missing": 0, "total": tmdb_id, "errors": []}
    tc.import_cards = fake
    tc._show_title = lambda t: f"Show {t}"
    return gate, ran


def _wait_idle():
    for _ in range(200):
        if not tc.job_status()["running"]:
            return
        time.sleep(0.02)
    raise AssertionError("job never finished")


def test_second_import_is_queued_and_runs_after():
    gate, ran = _fake_jobs()
    assert tc.start_import("plex-1", "2", 1, None, "a") == 0
    assert tc.start_import("plex-1", "2", 2, None, "b") == 1
    assert tc.start_import("plex-1", "2", 3, None, "c") == 2
    st = tc.job_status()
    assert st["running"] and st["title_key"] == "tv:1"
    assert [q["title_key"] for q in st["queued"]] == ["tv:2", "tv:3"], st["queued"]
    gate.set()
    _wait_idle()
    assert ran == [(1, "a", True), (2, "b", True), (3, "c", True)], ran
    st = tc.job_status()
    assert st["queued"] == [] and st["results"]["tv:2"]["sent"] == 2 and st["result"]["sent"] == 3


def test_api_reports_place_not_409():
    from backend.api import mediux_follow as api
    from backend import mediux_client
    gate, _ran = _fake_jobs()
    mediux_client.is_enabled = lambda: True
    req = api.TitleCardImportRequest
    tc.start_import("plex-1", "2", 1, None, "a")
    try:
        out = api.api_title_cards_import(req(server_id="plex-1", library_id="2", tmdb_id=2, set_id="b"))
        assert out == {"started": True, "queued": 1}, out
    finally:
        gate.set()
        _wait_idle()


def test_hand_pick_kept_while_same_set():
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "x", False, "Ted", by_hand=True)
    row = lambda: next(r for r in mf.list_for_item(GID, "tv", KEY) if r["season_index"] == 1001)
    assert row()["status_reason"] == mf.BY_HAND
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "y", False, "Ted")  # creator update
    assert row()["status_reason"] == mf.BY_HAND
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "w", "willtong93", "z", False, "Ted")  # another set
    assert row()["status_reason"] is None


def _cards_setup():
    w = show_set("w", "willtong93", cards={1: {1: entry("w11"), 2: entry("w12")}})
    t = show_set("t", "tallinex", cards={1: {1: entry("t11")}})
    setup([w, t], seasons=())
    EPISODES.extend([{"key": "e1", "season": 1, "episode": 1}, {"key": "e2", "season": 1, "episode": 2}])


def test_mediux_first_leaves_hand_picked_cards():
    _cards_setup()
    CARDS.clear()
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "t11", False, "Ted Lasso", by_hand=True)
    refresh()
    assert CARDS == [], CARDS   # tallinex stays; willtong93 isn't sent over it


def test_mediux_first_still_upgrades_cards_it_sent():
    _cards_setup()
    CARDS.clear()
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "t11", False, "Ted Lasso")  # not by hand
    refresh()
    assert ("willtong93", [(1, 1), (1, 2)]) in CARDS, CARDS


def test_leaving_mediux_first_keeps_hand_picked_cards():
    _cards_setup()
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "t11", False, "Ted Lasso", by_hand=True)
    refresh()   # MediUX first sends the poster; the hand-picked cards hold the cards back
    assert mf.is_followed(GID, "tv", KEY, "poster")
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1002, "w", "willtong93", "w12", False, "Ted Lasso")
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "full")
    st = {r["season_index"]: r["status"] for r in mf.list_for_item(GID, "tv", KEY)}
    assert st[1001] == "following" and st[1002] == "dropped", st


def test_choosing_mediux_first_again_releases_them():
    _cards_setup()
    mf.follow(GID, "tv", KEY, mf.TITLE_CARD, 1001, "t", "tallinex", "t11", False, "Ted Lasso", by_hand=True)
    mx._unpause(GID, "tv", KEY)
    r = next(r for r in mf.list_for_item(GID, "tv", KEY) if r["season_index"] == 1001)
    assert r["status_reason"] is None


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
