"""v1.9.71: Batch Edit can also send a backdrop and Thumb Art per title."""
import types
import _harness
from PIL import Image
from backend import database as db, batch_art
from backend import mediux_follow as mf
from backend.api import plexsend, media_server_send, movies as movies_api, batch as batch_api
import backend.rendering as rendering

SENT = []


def req(**k):
    base = dict(send_backdrops=False, send_thumb_art=False, send_to_plex=True, targets=["jf"], library_id="1",
                template_id="uniformlogo")
    base.update(k)
    return types.SimpleNamespace(**base)


def setup(backdrops=None, server=None):
    SENT.clear()
    batch_art._server_images = lambda rk: dict({"backdrops": [], "logos": [], "source": "server"}, **(server or {}))
    db.get_title_for_rating_key = lambda rk: ("Heat", 1995)
    db.get_ids_for_rating_key = lambda rk: (949, None)
    db.get_server_id_for_rating_key = lambda rk: "plex-1"
    db.get_library_id_for_rating_key = lambda rk: "1"
    mf._copies = lambda s, l, m, t, v: ("g", [{"server_id": "plex-1", "rating_key": "p1", "library_id": "1"},
                                            {"server_id": "jf", "rating_key": "j1", "library_id": "9"},
                                            {"server_id": "silo", "rating_key": "s1", "library_id": "5"}])
    mf._server_type = lambda sid: {"plex-1": "plex", "jf": "jellyfin", "silo": "silo"}[sid]
    movies_api.api_tmdb_images = lambda t: {
        "backdrops": backdrops if backdrops is not None else
        [{"url": "https://x/text.jpg", "has_text": True}, {"url": "https://x/clean.jpg", "has_text": False}],
        "logos": [{"url": "https://x/logo.png"}]}
    plexsend.api_plex_send_backdrop = lambda r: SENT.append(("plex-backdrop", r.rating_key, r.art_url))
    media_server_send.api_send_backdrop = lambda r: SENT.append(("ms-backdrop", r.server_id, r.rating_key, r.image_url))
    media_server_send.api_send_thumb_art = lambda r: SENT.append(("thumb", r.server_id, r.rating_key,
                                                                    r.image_data[:22]))
    rendering.render_poster_image = lambda t, bg, logo, opts: (SENT.append(("render", bg, logo, opts.get("canvas_mode"),
                                                                             "overlay_config_ids" in opts))
                                                              or Image.new("RGB", (64, 36)))


def test_backdrop_textless_to_chosen_servers():
    setup()
    out = batch_art.send_extras("p1", req(send_backdrops=True), False)
    assert SENT == [("plex-backdrop", "p1", "https://x/clean.jpg"), ("ms-backdrop", "jf", "j1", "https://x/clean.jpg")], SENT
    assert out["backdrop"]["sent"] == ["plex-1", "jf"] and "thumb_art" not in out


def test_thumb_art_renders_16x9_and_goes_to_jellyfin_only():
    setup()
    out = batch_art.send_extras("p1", req(send_thumb_art=True), False,
                                {"overlay_config_ids": ["a"], "logo_mode": "first"})
    assert ("render", "https://x/clean.jpg", "https://x/logo.png", "thumb", False) in SENT, SENT
    assert [s for s in SENT if s[0] == "thumb"] == [("thumb", "jf", "j1", "data:image/jpeg;base64")], SENT
    assert out["thumb_art"]["sent"] == ["jf"]


def test_thumb_art_uses_the_editor_defaults():
    """Live check (Fallout, Jellyfin 4k-tv): the batch thumb matched the Thumb Art editor
    only once its starting sliders were applied: logo 150%; the backdrop position starts at
    the preset's own poster_shift_y (ThumbArtModal's watch on the preset)."""
    setup()
    seen = []
    rendering.render_poster_image = lambda t, bg, logo, opts: seen.append(dict(opts)) or Image.new("RGB", (64, 36))
    batch_art.send_extras("p1", req(send_thumb_art=True), False,
                          {"uniform_logo_max_w": 1000, "uniform_logo_max_h": 200, "poster_shift_y": -0.04})
    o = seen[0]
    assert o["uniform_logo_max_w"] == 1500 and o["uniform_logo_max_h"] == 300 and o["poster_shift_y"] == -0.04, o


def test_preview_renders_what_the_batch_sends():
    """Batch Edit's thumb art preview (v1.9.76) renders with the same backdrop, logo,
    options and title as the send, and the send now carries the title for {title} text."""
    setup()
    import backend.tmdb_render as tr
    from types import SimpleNamespace
    tr.load_preset_context = lambda t, p, o, log_label="": SimpleNamespace(options={"uniform_logo_max_w": 1000, "custom_text": "{title}"})
    seen = []
    rendering.render_poster_image = lambda t, bg, logo, opts: seen.append((bg, logo, dict(opts))) or Image.new("RGB", (64, 36))
    out = batch_art.preview_thumb("p1", "uniformlogo", "main", False)
    assert out.get("image_base64"), out
    batch_art.send_extras("p1", req(send_thumb_art=True), False, {"uniform_logo_max_w": 1000, "custom_text": "{title}"})
    (pbg, plogo, po), (sbg, slogo, so) = seen
    assert (pbg, plogo) == (sbg, slogo) == ("https://x/clean.jpg", "https://x/logo.png")
    assert po == so and po["movie_title"] == "Heat" and po["movie_year"] == "1995" and po["uniform_logo_max_w"] == 1500, (po, so)


def test_nothing_when_not_ticked_or_no_server():
    setup()
    assert batch_art.send_extras("p1", req(), False) == {} and not SENT
    out = batch_art.send_extras("p1", req(send_backdrops=True, send_to_plex=False, targets=[]), False)
    assert "error" in out and not SENT


def test_no_backdrop_reported():
    setup(backdrops=[])
    out = batch_art.send_extras("p1", req(send_backdrops=True), False)
    assert out == {"error": "no backdrop found on TMDb or your media server for this title"} and not SENT


def test_no_tmdb_key_uses_the_servers_backdrop_for_thumb_art():
    """v1.9.135: a Jellyfin user with no TMDb key still gets thumb art, drawn on
    the server's own backdrop and logo; the backdrop itself isn't sent back."""
    setup(server={"backdrops": [{"url": "/api/backdrop/p1?raw=1&v=1", "has_text": False}],
                  "logos": [{"url": "/api/logo/p1?raw=1&v=1"}]})

    def no_key(t):
        raise RuntimeError("TMDB_API_KEY not set")
    movies_api.api_tmdb_images = no_key
    out = batch_art.send_extras("p1", req(send_backdrops=True, send_thumb_art=True), False, {"logo_mode": "first"})
    assert ("render", "/api/backdrop/p1?raw=1&v=1", "/api/logo/p1?raw=1&v=1", "thumb", False) in SENT, SENT
    assert not [s for s in SENT if "backdrop" in s[0]], SENT
    assert out["backdrop"]["sent"] == [] and out["thumb_art"]["sent"] == ["jf"], out


def test_batch_item_runs_extras_after_poster():
    setup()
    import backend.poster_mode as pm
    pm.gate = lambda *a, **k: "full"
    batch_api._is_batch_cancel_requested = lambda: False
    r = req(send_backdrops=True)
    res = batch_api._batch_poster_mode_item(1, "p1", r, False, lambda *a: {"status": "ok", "rating_key": "p1"},
                                            1, "p1", r, {})
    assert res["extras"]["backdrop"]["sent"] == ["plex-1", "jf"], res
    SENT.clear()
    res = batch_api._batch_poster_mode_item(1, "p1", r, False, lambda *a: {"status": "error", "rating_key": "p1"},
                                            1, "p1", r, {})
    assert "extras" not in res and not SENT


def test_thumb_art_and_title_cards_use_the_presets_logo_choice():
    """pr-116 edits: thumb art and title cards pick their logo like posters do
    (the preset's Logo style or Logo mode, the White logo fallback setting),
    not always TMDb's first logo."""
    from backend.assets import selection
    from fastapi.testclient import TestClient
    from backend.main import app
    logos = {"logos": [{"url": "https://x/color.png"}, {"url": "https://x/white.png"}]}
    asked = []

    def fake_pick(ls, pref, fallback, lang):
        asked.append((pref, fallback))
        if pref == "white":
            return ls[1]
        return ls[0]
    keep = selection.pick_logo
    try:
        selection.pick_logo = fake_pick
        assert batch_art.pick_logo_url(logos, {}) == "https://x/color.png"
        assert batch_art.pick_logo_url(logos, {"logo_mode": "first"}) == "https://x/color.png"
        assert asked == []  # First logo: no analysis
        assert batch_art.pick_logo_url(logos, {"logo_preference": "white"}) == "https://x/white.png"
        assert batch_art.pick_logo_url(logos, {"logo_mode": "original"}) == "https://x/white.png"  # as posters
        assert batch_art.pick_logo_url(logos, {"logo_mode": "none", "logo_preference": "white"}) is None
        assert batch_art.pick_logo_url({"logos": []}, {"logo_preference": "white"}) is None
        selection.pick_logo = lambda ls, pref, fb, lang: None  # no white logo, fallback Skip
        assert batch_art.pick_logo_url(logos, {"logo_preference": "white"}) is None
        selection.pick_logo = fake_pick
        # The batch's thumb art and its preview use it.
        setup()
        movies_api.api_tmdb_images = lambda t: {"backdrops": [{"url": "https://x/clean.jpg", "has_text": False}],
                                               **logos}
        batch_art.send_extras("p1", req(send_thumb_art=True), False, {"logo_preference": "white"})
        assert ("render", "https://x/clean.jpg", "https://x/white.png", "thumb", False) in SENT, SENT
        SENT.clear()
        import backend.tmdb_render as tr
        from types import SimpleNamespace
        tr.load_preset_context = lambda t, p, o, log_label="": SimpleNamespace(options=dict(o))
        batch_art.preview_thumb("p1", "uniformlogo", None, False, {"logo_preference": "white"})
        assert SENT and SENT[0][2] == "https://x/white.png", (SENT, asked)
        # The designers' starting logo.
        r = TestClient(app).post("/api/logo-pick", json={"tmdb_id": 949, "is_tv": False,
                                                         "options": {"logo_preference": "white"}})
        assert r.status_code == 200 and r.json() == {"url": "https://x/white.png"}, r.text
    finally:
        selection.pick_logo = keep


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
