"""v1.9.136: thumb art presets carry thumb art overlays (shape "thumb" in the
Overlays page). They're drawn, with the title's own values, on every thumb art
Simposter makes with the preset; a poster preset fitted to 16:9 draws none."""
import io
import types
import _harness
from _harness import db
from PIL import Image
from backend import batch_art
from backend import mediux_follow as mf
from backend.api import media_server_send, movies as movies_api

BADGE = {"type": "text_label", "text": "HDR", "position_x": 0.08, "position_y": 0.1,
         "font_size": 60, "text_color": "#ffffff", "background_color": "#ff0000", "background_opacity": 1.0,
         "padding": 30}


def img(color, size=(1920, 1080)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG", quality=95)
    return b.getvalue()


def drawn(data):
    """Whether the badge's white text is on the image (the base is flat dark grey)."""
    im = Image.open(io.BytesIO(data)).convert("L")
    return sum(1 for v in im.getdata() if v > 200) > 300


def test_shape_thumb_is_kept():
    from backend.api import overlay_config, overlay_share
    from backend.schemas import OverlayConfigSaveRequest
    overlay_config.api_save_overlay_config(OverlayConfigSaveRequest(id="t1", name="Thumb", elements=[BADGE], shape="thumb"))
    assert db.get_overlay_config("t1")["shape"] == "thumb"
    db.save_overlay_config("t1", "Thumb", [BADGE])  # saved again without a shape keeps it
    assert db.get_overlay_config("t1")["shape"] == "thumb"
    assert db.overlay_shape("thumb") == "thumb" and db.overlay_shape("odd") == "poster"
    got = overlay_share._normalize_overlays({"overlays": [{"id": "t3", "name": "x", "elements": [], "shape": "thumb"}]})
    assert got[0]["shape"] == "thumb"


def save_thumb(cid, elements=None):
    db.save_overlay_config(cid, cid, elements or [BADGE], shape="thumb")


def test_only_thumb_art_presets_draw_thumb_overlays():
    save_thumb("a")
    save_thumb("b")
    db.save_overlay_config("poster-ov", "Poster", [BADGE])
    assert batch_art.thumb_overlay_lists("thumbart", {"overlay_config_ids": ["a", "", "poster-ov", "gone", "b"]}) == ["a", "b"]
    assert batch_art.thumb_overlay_lists("uniformlogo", {"overlay_config_ids": ["a"]}) == []
    assert batch_art.thumb_overlay_lists("thumbart", {}) == []


def test_draw_thumb_overlays_puts_the_badge_on_the_16x9_image():
    db.save_overlay_config("t-hdr", "HDR", [BADGE])
    base = img((20, 20, 20), (2000, 1125))
    out = batch_art.draw_thumb_overlays(base, ["t-hdr"], {"media_type": "movie"})
    im = Image.open(io.BytesIO(out))
    assert im.size == (2000, 1125)
    assert drawn(out), "the badge should be drawn"
    assert not drawn(base)
    assert batch_art.draw_thumb_overlays(base, [], {}) is base


def _stub_render(calls):
    import backend.rendering as rendering
    rendering.render_poster_image = lambda t, bg, logo, opts: (
        calls.append((t, "overlay_config_ids" in opts)) or Image.new("RGB", (2000, 1125), (20, 20, 20)))


def test_render_thumb_draws_a_thumb_presets_overlays_after_the_design():
    save_thumb("t-hdr")
    calls = []
    _stub_render(calls)
    with_ov = batch_art.render_thumb("thumbart", "https://x/b.jpg", None, {"overlay_config_ids": ["t-hdr"]}, {"media_type": "movie"})
    assert calls == [("thumbart", False)], "the design itself renders without the overlay keys"
    assert drawn(with_ov)
    poster = batch_art.render_thumb("uniformlogo", "https://x/b.jpg", None, {"overlay_config_ids": ["t-hdr"]})
    assert not drawn(poster), "a poster preset fitted to 16:9 draws no overlays"


def test_send_renders_once_per_server_copy_with_that_copys_values():
    save_thumb("t-hdr")
    calls, sent, metas = [], [], []
    _stub_render(calls)
    batch_art._server_images = lambda rk: {"backdrops": [], "logos": [], "source": "server"}
    db.get_title_for_rating_key = lambda rk: ("Heat", 1995)
    db.get_ids_for_rating_key = lambda rk: (949, None)
    db.get_server_id_for_rating_key = lambda rk: "plex-1"
    db.get_library_id_for_rating_key = lambda rk: "1"
    mf._copies = lambda s, l, m, t, v: ("g", [{"server_id": "plex-1", "rating_key": "p1", "library_id": "1"},
                                            {"server_id": "jf", "rating_key": "j1", "library_id": "9"},
                                            {"server_id": "emby", "rating_key": "e1", "library_id": "3"}])
    mf._server_type = lambda sid: {"plex-1": "plex", "jf": "jellyfin", "emby": "emby"}[sid]
    movies_api.api_tmdb_images = lambda t: {"backdrops": [{"url": "https://x/clean.jpg", "has_text": False}],
                                            "logos": [{"url": "https://x/logo.png"}]}
    media_server_send.api_send_thumb_art = lambda r: sent.append((r.server_id, r.rating_key))
    real_meta = batch_art.thumb_overlay_metadata
    batch_art.thumb_overlay_metadata = lambda rk, sid, is_tv, *a, **k: metas.append((rk, sid)) or {"media_type": "movie"}
    try:
        req = types.SimpleNamespace(send_backdrops=False, send_thumb_art=True, send_to_plex=True, targets=["jf", "emby"],
                                    library_id="1", template_id="thumbart")
        out = batch_art.send_extras("p1", req, False, {"overlay_config_ids": ["t-hdr"]})
    finally:
        batch_art.thumb_overlay_metadata = real_meta
    assert sent == [("jf", "j1"), ("emby", "e1")], sent
    assert metas == [("j1", "jf"), ("e1", "emby")], metas
    assert len(calls) == 2 and out["thumb_art"]["sent"] == ["jf", "emby"]


def test_overlay_values_carry_the_server_and_title():
    import backend.config as config
    real = config.inject_plex_media_metadata
    config.inject_plex_media_metadata = lambda opts, rk, **k: opts["metadata"].update({"video_resolution": "4k"})
    try:
        meta = batch_art.thumb_overlay_metadata("j1", "jf", True, tmdb_id=1396, title="Breaking Bad", year=2008)
    finally:
        config.inject_plex_media_metadata = real
    assert meta["video_resolution"] == "4k" and meta["media_server"] == "jf" and meta["media_type"] == "tv"
    assert meta["tmdb_id"] == 1396 and meta["movie_title"] == "Breaking Bad" and meta["movie_year"] == "2008"


def test_preview_leaves_poster_overlays_off_thumb_art():
    from fastapi.testclient import TestClient
    from backend.main import app
    import backend.api.preview as preview
    save_thumb("t-hdr")
    db.save_overlay_config("poster-ov", "Poster", [BADGE])
    seen = []
    preview.render_poster_image = lambda t, bg, logo, opts: (seen.append(list(opts.get("overlay_config_ids") or []))
                                                            or Image.new("RGB", (2000, 1125)))
    preview.render_with_overlay_cache = lambda t, pid, bg, logo, opts, use_cache=True: (
        seen.append(list(opts.get("overlay_config_ids") or [])) or Image.new("RGB", (2000, 1125)))
    r = TestClient(app).post("/api/preview", json={"template_id": "thumbart", "background_url": "https://image.tmdb.org/t/p/original/b.jpg",
                                                  "options": {"overlay_config_ids": ["poster-ov", "t-hdr"]}})
    assert r.status_code == 200, r.text
    assert seen == [["t-hdr"]], seen


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
