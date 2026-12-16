"""v1.9.88: send one title card made by hand in the designer."""
import io
import _harness
from _harness import db
from PIL import Image
from fastapi.testclient import TestClient


def _fake_download(url):
    if "logo" in url:
        return Image.new("RGBA", (800, 400), (255, 255, 255, 255))
    return Image.new("RGB", (1920, 1080), (30, 90, 160) if "still" in url else (200, 30, 30))


def _setup():
    from backend import rendering, title_cards, mediux_follow as mf
    rendering._download_image = _fake_download
    copies = [{"server_id": "jf", "rating_key": "show1", "library_id": "L", "title": "Show", "year": 2020, "type": "jellyfin"},
              {"server_id": "plex-1", "rating_key": "p1", "library_id": "P", "title": "Show", "year": 2020, "type": "plex"}]
    title_cards._able_copies = lambda *a: ("g1", copies, copies)
    eps = {"jf": [{"key": "j101", "season": 1, "episode": 1, "title": "Pilot"},
                  {"key": "j102", "season": 1, "episode": 2, "title": "Two"}],
           "plex-1": [{"key": "p101", "season": 1, "episode": 1, "title": "Pilot"}]}
    title_cards.episodes = lambda sid, key, refresh=False: eps[sid]
    sent = []
    title_cards._send = lambda t, sid, key, data, origin=None: sent.append((sid, key, Image.open(io.BytesIO(data)).convert("RGB")))
    title_cards._record_stamps = lambda copies: None
    mf.ensure_tables()
    from backend.main import app
    return TestClient(app), sent


def test_sends_the_card_as_designed_to_each_copy():
    from backend import title_cards, mediux_follow as mf
    from backend.api.presets import TITLECARD_DEFAULTS
    c, sent = _setup()
    mf.follow("g1", "tv", "tmdb:77", title_cards.TITLE_CARD, title_cards.follow_index(1, 1), "9", "bob", "i", False, "Show")
    opts = {**TITLECARD_DEFAULTS, "text_overlay_enabled": False, "fade_height_ratio": 0, "vignette_strength": 0,
            "logo_mode": "none", "grain_amount": 0}
    r = c.post("/api/title-cards/send-one", json={"server_id": "jf", "library_id": "L", "tmdb_id": 77, "season": 1, "episode": 1,
                                                  "options": opts, "background_url": "https://image.tmdb.org/t/p/original/still.jpg"})
    assert r.status_code == 200, r.text
    assert sorted((s, k) for s, k, _i in sent) == [("jf", "j101"), ("plex-1", "p101")], sent
    img = sent[0][2]
    assert img.size == (2000, 1125)
    px = img.getpixel((1000, 560))
    assert abs(px[0] - 30) < 20 and abs(px[2] - 160) < 20, px  # the picked still, not another image
    rows = [x for x in mf.list_for_item("g1", "tv", "tmdb:77") if x["piece"] == title_cards.TITLE_CARD]
    assert rows and rows[0]["status"] == "dropped", rows
    hist = db.get_poster_history(limit=10) if hasattr(db, "get_poster_history") else None
    if isinstance(hist, dict):
        hist = hist.get("items") or hist.get("history")
    if hist:
        assert any("S01E01 title card made by hand" in str(h) for h in hist), hist


def test_only_the_servers_that_have_the_episode():
    c, sent = _setup()
    r = c.post("/api/title-cards/send-one", json={"server_id": "jf", "library_id": "L", "tmdb_id": 77, "season": 1, "episode": 2,
                                                  "options": {}, "background_url": "https://image.tmdb.org/t/p/original/still.jpg"})
    assert r.status_code == 200 and [(s, k) for s, k, _i in sent] == [("jf", "j102")], (r.text, sent)


def test_missing_episode_and_bad_url_refused():
    c, sent = _setup()
    r = c.post("/api/title-cards/send-one", json={"library_id": "L", "tmdb_id": 77, "season": 4, "episode": 9,
                                                  "background_url": "https://image.tmdb.org/t/p/original/still.jpg"})
    assert r.status_code == 400 and "isn't on your servers" in r.json()["detail"], r.text
    r = c.post("/api/title-cards/send-one", json={"library_id": "L", "tmdb_id": 77, "season": 1, "episode": 1,
                                                  "background_url": "file:///etc/passwd"})
    assert r.status_code == 400, r.text
    assert sent == []


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
