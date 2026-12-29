"""Title cards made with no TMDb key are drawn on each episode's own picture
from the media server, not on the show's backdrop. The server is faked."""
import io
import _harness
from _harness import db
from PIL import Image

RED, BLUE, GREEN, YELLOW = (200, 30, 30), (30, 30, 200), (30, 160, 30), (210, 200, 30)
SERVER, REMOTE, URLS = {}, {}, {}


def _img(color):
    buf = io.BytesIO()
    Image.new("RGB", (1280, 720), color).save(buf, "PNG")
    return buf.getvalue()


class Client:
    def download_image(self, key, kind):
        return SERVER.get(key)

    def upload_image(self, key, kind, data, ctype, **k):
        SERVER[key] = data

    def remote_image_urls(self, key):
        if key not in REMOTE:
            raise RuntimeError("the server answered 500")
        return REMOTE[key]


def _setup():
    from backend import title_cards as tc, batch_art, rendering, title_card_overlays as tco
    SERVER.clear(), REMOTE.clear()
    own = rendering._read_own_cached_poster
    URLS.update({"https://x/backdrop.jpg": BLUE, "https://x/remote.jpg": GREEN, "https://x/tmdb.jpg": YELLOW})

    def fetch(url):
        data = own(url)
        return Image.open(io.BytesIO(data)).convert("RGBA") if data else Image.new("RGBA", (1280, 720), URLS[url])
    rendering._download_image = fetch
    copies = [{"server_id": "jf", "rating_key": "show1", "library_id": "L", "title": "Show", "year": 2020,
               "type": "jellyfin"}]
    tc._able_copies = lambda *a: ("g1", copies, copies)
    tc._client = lambda sid: Client()
    tc.episodes = lambda sid, key, refresh=False: [
        {"key": "e1", "season": 1, "episode": 1, "title": "One"}, {"key": "e2", "season": 1, "episode": 2, "title": "Two"}]
    tc._season_episodes = lambda tmdb, s: {}
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}], "logos": []}
    db.save_preset("titlecard", "tc", "tc", {"canvas_mode": "thumb", "canvas_native": True})
    for k in ("e1", "e2"):
        tc.forget_sent("jf", k)
        tco.forget("jf", k)
    return tc


def _near(data, color):
    px = Image.open(io.BytesIO(data)).convert("RGB").resize((9, 9)).getpixel((4, 1))
    return px.index(max(px)) == color.index(max(color)) and abs(max(px) - max(color)) < 90


def _make(tc):
    res = tc.render_cards("jf", "L", 77, None, "tc", source="batch")
    assert res["sent"] == 2 and not res["errors"], res


def test_uses_the_servers_own_picture_each_time():
    tc = _setup()
    SERVER.update(e1=_img(RED), e2=_img(GREEN))
    out = tc.preview_card("jf", "L", 77, None, "tc")
    assert _near(out["image"], RED), out.get("error")
    _make(tc)
    assert _near(SERVER["e1"], RED) and _near(SERVER["e2"], GREEN)
    first, drew = dict(SERVER), []
    keep, tc.design_card = tc.design_card, lambda o, bg, *a, **k: drew.append(bg) or keep(o, bg, *a, **k)
    try:
        _make(tc)     # now the server has our cards: the kept picture, not the card itself
    finally:
        tc.design_card = keep
    assert SERVER == first and all(u.startswith("/api/render-source/") for u in drew), drew


def test_a_new_picture_on_the_server_wins_over_the_kept_one():
    tc = _setup()
    SERVER.update(e1=_img(RED), e2=_img(RED))
    _make(tc)
    SERVER["e1"] = _img(GREEN)   # a metadata refresh
    _make(tc)
    assert _near(SERVER["e1"], GREEN) and _near(SERVER["e2"], RED)


def test_a_card_already_on_the_backdrop_gets_its_still_back():
    tc = _setup()
    _make(tc)     # no picture anywhere: the backdrop, as before
    assert _near(SERVER["e1"], BLUE)
    REMOTE["e1"] = ["https://x/remote.jpg"]
    assert _near(tc.preview_card("jf", "L", 77, None, "tc")["image"], GREEN)
    _make(tc)     # e2's lookup fails: still the backdrop
    assert _near(SERVER["e1"], GREEN) and _near(SERVER["e2"], BLUE)


def test_overlays_on_the_servers_image_are_not_drawn_on_again():
    from backend import title_card_overlays as tco, poster_drift
    tc = _setup()
    with_overlays = _img(BLUE)
    SERVER.update(e1=with_overlays, e2=_img(RED))
    tco._save_clean("jf", "e1", _img(GREEN))
    tco._save({"server_id": "jf", "item_id": "e1", "group_id": "g1", "show_key": "show1", "tmdb_id": 77, "season": 1,
               "episode": 1, "label": "x", "template_id": tco.CARD_TEMPLATE, "preset_id": "tc", "summary": [],
               "signature": "s", "fingerprint": poster_drift.fingerprint(with_overlays), "stamp": None})
    _make(tc)
    assert _near(SERVER["e1"], GREEN)


def test_tmdb_still_comes_first():
    tc = _setup()
    SERVER.update(e1=_img(RED), e2=_img(RED))
    tc._season_episodes = lambda tmdb, s: {1: {"episode": 1, "name": "One", "still": "https://x/tmdb.jpg"}}
    _make(tc)
    assert _near(SERVER["e1"], YELLOW) and _near(SERVER["e2"], RED)


def test_jellyfin_lookup_prefers_pictures_without_text():
    from backend.media_server import jellyfin_client as jc

    class R:
        def raise_for_status(self): pass
        def json(self): return {"Images": [{"Url": "https://x/en.jpg", "Language": "en"}, {"Url": None},
                                           {"Url": "https://x/none.jpg", "Language": None}]}
    got, keep = [], jc.requests.get
    jc.requests.get = lambda url, **k: got.append((url, k["params"])) or R()
    try:
        urls = jc.JellyfinClient("jf", "http://jf:8096", "k").remote_image_urls("e1")
    finally:
        jc.requests.get = keep
    assert urls == ["https://x/none.jpg", "https://x/en.jpg"]
    assert got[0][0].endswith("/Items/e1/RemoteImages") and got[0][1]["type"] == "Primary"


def test_a_dead_online_picture_falls_back_to_the_backdrop():
    from backend import rendering
    tc = _setup()
    REMOTE.update(e1=["https://x/gone.jpg"], e2=["https://x/gone.jpg"])
    fetch = rendering._download_image

    def dead(url):
        if url == "https://x/gone.jpg":
            raise RuntimeError("404")
        return fetch(url)
    rendering._download_image = dead
    try:
        assert _near(tc.preview_card("jf", "L", 77, None, "tc")["image"], BLUE)
        _make(tc)
    finally:
        rendering._download_image = fetch
    assert _near(SERVER["e1"], BLUE) and _near(SERVER["e2"], BLUE)


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
