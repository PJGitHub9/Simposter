"""pr-116 edits: Batch Edit's Title cards mode. Many shows' title cards made
with a title card preset (followed MediUX cards left alone unless asked), the
overlay check on the server's own cards for picked shows, and a title card
overlay preset for the MediUX batch import. Servers and TMDb are faked."""
import io
import _harness
from _harness import db
from PIL import Image
from fastapi.testclient import TestClient


def _c():
    from backend import rendering
    rendering._download_image = lambda url: Image.new("RGB", (1920, 1080), (40, 60, 90))
    from backend.main import app
    return TestClient(app)


def _fake_show(title_cards, batch_art, sent):
    copies = [{"server_id": "jf", "rating_key": "show1", "library_id": "L", "title": "Show", "year": 2020, "type": "jellyfin"}]
    title_cards._able_copies = lambda *a: ("g1", copies, copies)
    eps = [{"key": "j101", "season": 1, "episode": 1, "title": "Pilot"},
           {"key": "j102", "season": 1, "episode": 2, "title": "Two"}]
    title_cards.episodes = lambda sid, key, refresh=False: eps
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}], "logos": []}
    title_cards._season_episodes = lambda tmdb, s: {}
    title_cards._send = lambda t, sid, key, data, origin=None: sent.append(key)
    title_cards._record_stamps = lambda copies: None


def test_render_cards_can_leave_followed_cards_alone():
    from backend import title_cards, batch_art, mediux_follow as mf
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc"})
    sent = []
    _fake_show(title_cards, batch_art, sent)
    mf.ensure_tables()
    mf.follow("g1", "tv", "tmdb:88", title_cards.TITLE_CARD, title_cards.follow_index(1, 1), "9", "bob", "i", False, "Show")
    res = title_cards.render_cards("jf", "L", 88, None, "tc", skip_followed=True)
    assert res["sent"] == 1 and res["followed"] == 1 and sent == ["j102"], res
    rows = [r for r in mf.list_for_item("g1", "tv", "tmdb:88") if r["piece"] == title_cards.TITLE_CARD]
    assert rows[0]["status"] == "following", rows
    # Unticked: the followed card is replaced and stops following.
    sent.clear()
    res = title_cards.render_cards("jf", "L", 88, None, "tc")
    assert res["sent"] == 2 and res["followed"] == 0 and sorted(sent) == ["j101", "j102"], res
    rows = [r for r in mf.list_for_item("g1", "tv", "tmdb:88") if r["piece"] == title_cards.TITLE_CARD]
    assert rows[0]["status"] == "dropped", rows


def test_batch_design_queues_each_show():
    from backend import title_cards
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc2"})
    pid = next(p["id"] for p in c.get("/api/title-cards/batch-presets").json()["presets"] if p["name"] == "tc2")
    calls = []
    keep = title_cards.start_design
    title_cards.start_design = lambda *a, **k: calls.append((a, k)) or 0
    try:
        r = c.post("/api/title-cards/batch", json={"library_id": "L", "action": "design", "preset_id": pid,
                                                   "shows": [{"tmdb_id": 1, "title": "A"}, {"tmdb_id": 2, "tvdb_id": 5},
                                                             {"title": "No id"}]})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["queued"] == 2 and body["skipped"] == [{"title": "No id", "reason": "No TMDb id"}], body
        assert [a[2] for a, _k in calls] == [1, 2] and calls[1][0][3] == 5
        assert all(k == {"skip_followed": True, "source": "batch"} for _a, k in calls), calls
        r = c.post("/api/title-cards/batch", json={"library_id": "L", "action": "design", "preset_id": pid,
                                                   "skip_followed": False, "shows": [{"tmdb_id": 3}]})
        assert calls[-1][1]["skip_followed"] is False
        # bad input
        assert c.post("/api/title-cards/batch", json={"library_id": "L", "action": "design", "preset_id": "nope",
                                                      "shows": [{"tmdb_id": 1}]}).status_code == 404
        assert c.post("/api/title-cards/batch", json={"library_id": "L", "action": "design", "preset_id": pid,
                                                      "shows": [{"title": "x"}]}).status_code == 400
        assert c.post("/api/title-cards/batch", json={"library_id": "L", "action": "zap",
                                                      "shows": [{"tmdb_id": 1}]}).status_code == 400
    finally:
        title_cards.start_design = keep


def test_batch_overlays_runs_for_the_picked_shows():
    import time
    from backend import title_card_overlays as tco
    c = _c()
    keep = (tco.any_configured, tco.run_for_shows)
    seen = []
    try:
        tco.any_configured = lambda: False
        assert c.post("/api/title-cards/batch", json={"library_id": "L", "action": "overlays",
                                                      "shows": [{"tmdb_id": 1}]}).status_code == 400
        tco.any_configured = lambda: True
        tco.run_for_shows = lambda ids: seen.append(ids) or {"checked": 3, "changed": 2, "updated": 0, "unchanged": 1,
                                                             "failed": 0, "removed": 0}
        r = c.post("/api/title-cards/batch", json={"library_id": "L", "action": "overlays",
                                                   "shows": [{"tmdb_id": 1}, {"tmdb_id": 2}, {"tmdb_id": 1}]})
        assert r.status_code == 200 and r.json()["total"] == 2, r.text
        for _ in range(50):
            st = c.get("/api/title-cards/batch").json()
            if not st["running"]:
                break
            time.sleep(0.05)
        assert seen == [{1, 2}] and st["counts"]["changed"] == 2 and not st["error"], st
    finally:
        tco.any_configured, tco.run_for_shows = keep


def test_batch_presets_say_which_have_overlays():
    from backend import title_card_overlays as tco
    c = _c()
    db.save_preset("titlecard", "ov", "With overlays", {"canvas_mode": "thumb", "overlay_config_ids": ["x"]})
    db.save_preset("titlecard", "plain", "Plain", {"canvas_mode": "thumb"})
    keep = tco.preset_lists
    tco.preset_lists = lambda pid: (["x"], []) if pid == "ov" else ([], [])
    try:
        presets = {p["id"]: p for p in c.get("/api/title-cards/batch-presets").json()["presets"]}
        assert presets["ov"]["overlays"] is True and presets["ov"]["name"] == "With overlays"
        assert presets["plain"]["overlays"] is False
    finally:
        tco.preset_lists = keep


def test_mediux_batch_passes_card_overlays():
    from backend import mediux_follow as mf, mediux_client, title_card_overlays as tco
    c = _c()
    keep = (mf.apply_to_titles, mediux_client.is_enabled, tco.preset_lists)
    got = []
    try:
        mediux_client.is_enabled = lambda: True
        tco.preset_lists = lambda pid: (["x"], []) if pid == "ov" else ([], [])
        mf.apply_to_titles = lambda *a, **k: got.append(k) or {"results": [], "applied": 0, "skipped": 0}
        body = {"library_id": "L", "media_type": "tv", "titles": [{"tmdb_id": 1}], "pieces": ["poster", "title_card"],
                "source": "popular"}
        assert c.post("/api/mediux-follow/batch", json={**body, "card_overlay_preset_id": "empty"}).status_code == 400
        for want in ("ov", "", None):
            extra = {} if want is None else {"card_overlay_preset_id": want}
            r = c.post("/api/mediux-follow/batch", json={**body, **extra})
            assert r.status_code == 200, r.text
            for _ in range(50):
                if not c.get("/api/mediux-follow/batch").json()["running"]:
                    break
                import time
                time.sleep(0.05)
            if want is None:
                assert "card_overlays" not in got[-1], got[-1]
            else:
                assert got[-1]["card_overlays"] == want, got[-1]
        # Without the title card piece the choice isn't passed.
        c.post("/api/mediux-follow/batch", json={**body, "pieces": ["poster"], "card_overlay_preset_id": "ov"})
        for _ in range(50):
            if not c.get("/api/mediux-follow/batch").json()["running"]:
                break
            import time
            time.sleep(0.05)
        assert "card_overlays" not in got[-1]
    finally:
        mf.apply_to_titles, mediux_client.is_enabled, tco.preset_lists = keep


def test_import_set_passes_card_overlays_to_title_cards():
    from backend import mediux_follow as mf, title_cards
    keep = (mf._find_set, mf._copies, title_cards.import_cards)
    got = []
    try:
        mf._find_set = lambda mt, tmdb, sid: {"set_id": "9", "creator": "bob", "title_cards": {1: {1: {}}}}
        mf._copies = lambda *a: ("g1", [{"server_id": "jf", "rating_key": "s1", "title": "Show", "year": 2020}])
        title_cards.import_cards = lambda *a, **k: got.append(k) or {"sent": 1, "errors": []}
        mf.import_set("jf", "L", "tv", 5, None, "9", ["title_card"], False, card_overlays="ov")
        assert got[-1].get("card_overlays") == "ov"
        mf.import_set("jf", "L", "tv", 5, None, "9", ["title_card"], False)
        assert "card_overlays" not in got[-1]
    finally:
        mf._find_set, mf._copies, title_cards.import_cards = keep


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
