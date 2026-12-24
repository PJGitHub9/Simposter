"""v1.9.86: title card presets (template "titlecard") and title cards made with them.
Drawn like thumb art on the 16:9 canvas; text can use {episode_title}, {episode},
{episode_code} and {season number}. Servers and TMDb are faked here."""
import base64
import io
import _harness
from _harness import db
from PIL import Image, ImageChops
from fastapi.testclient import TestClient


def _bg():
    im = Image.new("RGB", (1920, 1080), (40, 60, 90))
    for y in range(0, 1080, 6):
        for x in range(0, 1920, 48):
            im.putpixel((x, y), (x % 255, y % 255, 90))
    return im


def _logo():
    return Image.new("RGBA", (800, 400), (255, 255, 255, 255))


def _fake_download(url):
    return _logo() if "logo" in url else _bg()


def _c():
    from backend import rendering
    rendering._download_image = _fake_download
    from backend.main import app
    return TestClient(app)


def _jpeg(b):
    return Image.open(io.BytesIO(b)).convert("RGB")


def test_new_preset_from_defaults_and_hidden_from_poster_lists():
    c = _c()
    r = c.post("/api/presets/titlecard-new", json={"name": "Clean cards"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["preset_id"] == "clean-cards" and d["options"]["canvas_native"] is True
    assert "{episode_title}" in d["options"]["custom_text"]
    assert c.post("/api/presets/titlecard-new", json={"name": "Clean cards"}).json()["preset_id"] == "clean-cards-2"
    assert "titlecard" not in c.get("/api/presets").json()
    ids = [p["id"] for p in c.get("/api/presets?include_thumb=1").json()["titlecard"]["presets"]]
    assert ids == ["clean-cards", "clean-cards-2"] or sorted(ids) == ["clean-cards", "clean-cards-2"]
    # Copy of a thumb art preset keeps its values
    db.save_preset("thumbart", "wide", "wide", {"canvas_mode": "thumb", "uniform_logo_max_w": 777, "overlay_config_ids": ["x"]})
    o = c.post("/api/presets/titlecard-new", json={"name": "From wide", "from_template_id": "thumbart",
                                                   "from_preset_id": "wide"}).json()["options"]
    assert o["uniform_logo_max_w"] == 777 and "overlay_config_ids" not in o and o["canvas_native"] is True
    assert c.post("/api/presets/titlecard-new", json={"name": " "}).status_code == 400


def test_save_keeps_the_16_9_canvas():
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc"})
    r = c.post("/api/presets/save", json={"template_id": "titlecard", "preset_id": "tc", "name": "tc",
                                          "options": {"font_size": 99, "canvas_mode": "default"}})
    assert r.status_code == 200, r.text
    o = db.get_preset("titlecard", "tc")["options"]
    assert o["canvas_mode"] == "thumb" and o["canvas_native"] is True and o["font_size"] == 99


def test_episode_values_in_the_text():
    from backend import title_cards
    _c()
    opts = {"canvas_mode": "thumb", "canvas_native": True, "logo_mode": "none", "text_overlay_enabled": True,
            "font_family": "Arimo", "font_size": 90, "grain_amount": 0, "vignette_strength": 0,
            "matte_height_ratio": 0, "fade_height_ratio": 0}
    a = title_cards.design_card(dict(opts, custom_text="{episode_code} {episode} {episode_title} {season number}"),
                                "https://x/bg.jpg", None, "Show", 2020, 2, 5, "The Name")
    b = title_cards.design_card(dict(opts, custom_text="S02E05 5 The Name 2"), "https://x/bg.jpg", None, "Show", 2020, 2, 5, "Other")
    ia, ib = _jpeg(a), _jpeg(b)
    assert ia.size == (2000, 1125)
    assert ImageChops.difference(ia, ib).getbbox() is None


def test_preview_draws_a_title_card_preset():
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc"})
    body = {"template_id": "titlecard", "preset_id": "tc", "background_url": "https://image.tmdb.org/t/p/original/bg.jpg",
            "logo_url": "https://image.tmdb.org/t/p/original/logo.png", "movie_title": "Show",
            "options": {"episode_title": "Pilot", "episode_code": "S01E01", "grain_amount": 0},
            "skip_fallback": True, "disableOverlayCache": True}
    r = c.post("/api/preview", json=body)
    assert r.status_code == 200, r.text
    im = _jpeg(base64.b64decode(r.json()["image_base64"]))
    assert im.size == (2000, 1125)


def test_render_cards_sends_each_episode_and_stops_mediux_follow():
    from backend import title_cards, batch_art, mediux_follow as mf
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc"})
    copies = [{"server_id": "jf", "rating_key": "show1", "library_id": "L", "title": "Show", "year": 2020, "type": "jellyfin"},
              {"server_id": "plex-1", "rating_key": "p1", "library_id": "P", "title": "Show", "year": 2020, "type": "plex"}]
    title_cards._able_copies = lambda *a: ("g1", copies, copies)
    eps = {"jf": [{"key": "j101", "season": 1, "episode": 1, "title": "Pilot"},
                  {"key": "j102", "season": 1, "episode": 2, "title": ""}],
           "plex-1": [{"key": "p101", "season": 1, "episode": 1, "title": "Pilot"}]}
    title_cards.episodes = lambda sid, key, refresh=False: eps[sid]
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}], "logos": [{"url": "https://x/logo.png"}]}
    title_cards._season_episodes = lambda tmdb, s: {1: {"episode": 1, "name": "Pilot", "still": "https://x/still1.jpg"}}
    sent = []
    title_cards._send = lambda t, sid, key, data, origin=None: sent.append((sid, key, _jpeg(data).size))
    title_cards._record_stamps = lambda copies: None
    mf.ensure_tables()
    mf.follow("g1", "tv", "tmdb:77", title_cards.TITLE_CARD, title_cards.follow_index(1, 1), "9", "bob", "i", False, "Show")
    res = title_cards.render_cards("jf", "L", 77, None, "tc")
    assert res["sent"] == 2 and res["total"] == 2 and not res["errors"], res
    assert sorted(sent) == [("jf", "j101", (2000, 1125)), ("jf", "j102", (2000, 1125)), ("plex-1", "p101", (2000, 1125))]
    rows = [r for r in mf.list_for_item("g1", "tv", "tmdb:77") if r["piece"] == title_cards.TITLE_CARD]
    assert rows and rows[0]["status"] == "dropped", rows
    # only some episodes
    sent.clear()
    res = title_cards.render_cards("jf", "L", 77, None, "tc", only={(1, 2), (3, 1)})
    assert res["sent"] == 1 and res["missing"] == 1 and sent == [("jf", "j102", (2000, 1125))]
    # unknown preset
    assert title_cards.render_cards("jf", "L", 77, None, "nope")["errors"]
    # pr-116 edits: the preset's logo choice picks the logo, as for posters
    from backend.assets import selection
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}],
                                          "logos": [{"url": "https://x/color.png"}, {"url": "https://x/white.png"}]}
    db.save_preset("titlecard", "tcw", "tcw", {"canvas_mode": "thumb", "canvas_native": True, "logo_preference": "white"})
    logos_used = []
    keep_pick, keep_design = selection.pick_logo, title_cards.design_card
    try:
        selection.pick_logo = lambda ls, pref, fb, lang: ls[1] if pref == "white" else ls[0]
        title_cards.design_card = lambda opts, bg, logo, *a, **k: logos_used.append(logo) or keep_design(opts, bg, logo, *a, **k)
        title_cards.render_cards("jf", "L", 77, None, "tcw", only={(1, 1)})
        assert logos_used and set(logos_used) == {"https://x/white.png"}, logos_used
    finally:
        selection.pick_logo, title_cards.design_card = keep_pick, keep_design


def test_batch_preview_is_the_first_episodes_card_and_sends_nothing():
    """v1.9.136: Batch Edit's Title cards preview shows the card the batch
    would make (not the show's poster)."""
    from backend import title_cards, batch_art
    c = _c()
    c.post("/api/presets/titlecard-new", json={"name": "tc"})
    copies = [{"server_id": "jf", "rating_key": "show1", "library_id": "L", "title": "Show", "year": 2020, "type": "jellyfin"}]
    title_cards._able_copies = lambda *a: ("g1", copies, copies)
    title_cards.episodes = lambda sid, key, refresh=False: [
        {"key": "j002", "season": 0, "episode": 1, "title": "Special"},
        {"key": "j102", "season": 1, "episode": 2, "title": ""},
        {"key": "j101", "season": 1, "episode": 1, "title": "Pilot"}]
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}], "logos": [{"url": "https://x/logo.png"}]}
    title_cards._season_episodes = lambda tmdb, s: {1: {"episode": 1, "name": "Pilot", "still": "https://x/still1.jpg"}}
    sent = []
    title_cards._send = lambda *a, **k: sent.append(a)
    r = c.post("/api/title-cards/batch-preview", json={"server_id": "jf", "library_id": "L", "tmdb_id": 77, "preset_id": "tc"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["label"] == "S01E01 · Pilot", d
    assert _jpeg(base64.b64decode(d["image_base64"])).size == (2000, 1125)
    assert sent == []
    d = c.post("/api/title-cards/batch-preview", json={"server_id": "jf", "library_id": "L", "tmdb_id": 77, "preset_id": "nope"}).json()
    assert d == {"error": "Title card preset not found"}
    title_cards._able_copies = lambda *a: ("g1", copies, [])
    assert "none of them has this show" in c.post("/api/title-cards/batch-preview", json={
        "server_id": "jf", "library_id": "L", "tmdb_id": 77, "preset_id": "tc"}).json()["error"]


def test_design_api_checks_the_preset():
    c = _c()
    assert c.post("/api/title-cards/design", json={"library_id": "L", "tmdb_id": 1, "preset_id": "nope"}).status_code == 404


def test_title_card_text_shows_with_its_shadow():
    """The text renderer drew the fill on a layer it then threw away whenever a
    shadow was on (only the shadow showed). Title cards opt in to the fix;
    other templates keep their pixels (Quirk #17)."""
    from backend.api.presets import TITLECARD_DEFAULTS
    from backend.templates import TEMPLATES
    from backend.templates.canvas import for_template
    from backend.templates.universal import _render_text_overlay
    o = for_template("titlecard", {**TITLECARD_DEFAULTS, "fade_height_ratio": 0, "vignette_strength": 0,
                                   "episode_code": "S01E01", "episode_title": "Pilot"})
    assert o["shadow_enabled"] and o["text_shadow_keeps_fill"]
    img = TEMPLATES["titlecard"](Image.new("RGB", (2000, 1125), (40, 60, 200)), None, o).convert("L")
    assert max(img.crop((300, 780, 1700, 1100)).getdata()) > 240
    assert "text_shadow_keeps_fill" not in for_template("thumbart", {})
    assert "text_shadow_keeps_fill" not in for_template("uniformlogo", {})
    # A poster with a text shadow is drawn exactly as before.
    base = {"text_overlay_enabled": True, "custom_text": "HELLO", "shadow_enabled": True, "shadow_blur": 10,
            "text_color": "#ffffff", "font_size": 120}
    a = _render_text_overlay(Image.new("RGB", (2000, 3000), (40, 60, 200)), "HELLO", base).convert("L")
    assert max(a.getdata()) < 200


def test_preview_ignores_season_options_for_title_cards():
    """Every preset gets default season options at startup ({season} text, no
    logo). A title card preview with a season_text must not switch to them."""
    import json
    import backend.api.preview as pv
    c = _c()
    pid = c.post("/api/presets/titlecard-new", json={"name": "Seasonless"}).json()["preset_id"]
    with db.get_db() as conn:
        conn.execute("UPDATE presets SET season_options_json = ? WHERE id = ?",
                     (json.dumps({"custom_text": "{season}", "logo_mode": "none"}), pid))
        conn.commit()
    seen = {}

    def spy(*a, **k):
        opts = a[-1] if isinstance(a[-1], dict) else k.get("options") or k.get("render_options") or {}
        for x in a:
            if isinstance(x, dict):
                opts = x
        seen.update(opts)
        return Image.new("RGB", (2000, 1125))
    old = (pv.render_with_overlay_cache, pv.render_poster_image)
    pv.render_with_overlay_cache = spy
    pv.render_poster_image = spy
    try:
        r = c.post("/api/preview", json={"template_id": "titlecard", "preset_id": pid,
                                         "background_url": "https://image.tmdb.org/t/p/original/bg.jpg",
                                         "skip_fallback": True,
                                         "options": {"season_text": "Season 1", "episode_title": "Pilot"}})
        assert r.status_code == 200, r.text
    finally:
        pv.render_with_overlay_cache, pv.render_poster_image = old
    assert seen.get("custom_text") == "{episode_code}\n{episode_title}", seen.get("custom_text")
    assert seen.get("logo_mode") != "none"

if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
