"""v2.2.0-beta.18: title cards have their own upload format, apart from posters.
Settings -> Files and Kometa -> "Title card uploads": JPEG (default) at its own quality
(85 by default) or PNG. Posters keep serverUploadFormat (PNG by default)."""
import io
import _harness
from _harness import db
from fastapi.testclient import TestClient
from PIL import Image


def _set(**iq):
    db.save_ui_settings({**(db.get_ui_settings() or {}), "imageQuality": iq})


def _card(fmt="JPEG", quality=92, size=(1920, 1080)):
    """A photo-like card: gradients and fine detail, like a real still."""
    import numpy as np
    w, h = size
    x = np.linspace(0, 255, w, dtype=np.float32)[None, :]
    y = np.linspace(0, 255, h, dtype=np.float32)[:, None]
    rng = np.random.default_rng(7)
    a = np.stack([x + 0 * y, y + 0 * x, (x + y) / 2], axis=-1)
    a = np.clip(a + rng.normal(0, 4, (h, w, 1)), 0, 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, fmt, **({"quality": quality, "subsampling": 0} if fmt == "JPEG" else {}))
    return buf.getvalue()


def test_defaults_title_cards_jpeg_posters_png():
    from backend.api.save import title_card_upload_settings, encode_poster_for_plex, encode_title_card_for_upload
    _set()  # an install from before the setting: nothing saved for title cards
    assert title_card_upload_settings() == ("jpeg", 85)
    data, ctype = encode_title_card_for_upload(_card("PNG"))
    assert ctype == "image/jpeg" and data[:3] == b"\xff\xd8\xff"
    poster, pctype = encode_poster_for_plex(Image.new("RGB", (200, 300), (10, 20, 30)))
    assert pctype == "image/png" and poster.startswith(b"\x89PNG")
    c = TestClient(app_())
    iq = c.get("/api/ui-settings").json()["imageQuality"]
    assert iq["serverUploadFormat"] == "png" and iq["titleCardUploadFormat"] == "jpeg" and iq["titleCardJpgQuality"] == 85


def test_format_is_chosen_per_piece():
    from backend.api.save import encode_poster_for_plex, encode_title_card_for_upload
    poster = Image.new("RGB", (200, 300), (10, 20, 30))
    # Posters JPEG, title cards PNG: each follows its own setting.
    _set(serverUploadFormat="jpeg", jpgQuality=95, titleCardUploadFormat="png")
    assert encode_poster_for_plex(poster)[1] == "image/jpeg"
    data, ctype = encode_title_card_for_upload(_card())
    assert ctype == "image/png" and data.startswith(b"\x89PNG")
    # Posters PNG, title cards JPEG.
    _set(serverUploadFormat="png", titleCardUploadFormat="jpeg", titleCardJpgQuality=85)
    assert encode_poster_for_plex(poster)[1] == "image/png"
    assert encode_title_card_for_upload(_card())[1] == "image/jpeg"


def test_jpeg_quality_and_size():
    from backend.api.save import encode_title_card_for_upload
    src = _card("PNG")
    _set(titleCardUploadFormat="png")
    png, _ = encode_title_card_for_upload(src)
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=85)
    j85, _ = encode_title_card_for_upload(src)
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=70)
    j70, _ = encode_title_card_for_upload(src)
    assert len(j70) < len(j85) < len(png) / 3, (len(j70), len(j85), len(png))
    assert Image.open(io.BytesIO(j85)).size == (1920, 1080)
    # Out-of-range values are kept in range.
    from backend.api.save import title_card_upload_settings
    _set(titleCardUploadFormat="nonsense", titleCardJpgQuality=5)
    assert title_card_upload_settings() == ("jpeg", 50)
    _set(titleCardUploadFormat="PNG", titleCardJpgQuality="x")
    assert title_card_upload_settings() == ("png", 85)


def test_a_smaller_jpeg_goes_as_it_is():
    from backend.api.save import encode_title_card_for_upload
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=85)
    # A JPEG card (e.g. from MediUX) never grows: the smaller of the card as it
    # is and the card at 85 goes.
    for q in (50, 70, 85, 92, 100):
        src = _card("JPEG", quality=q)
        out, ctype = encode_title_card_for_upload(src)
        assert ctype == "image/jpeg" and len(out) <= len(src), (q, len(out), len(src))
    # Re-encoding at the same settings can't make it smaller: it goes as it is.
    once, _ = encode_title_card_for_upload(_card("PNG"))
    assert encode_title_card_for_upload(once) == (once, "image/jpeg")
    big = _card("JPEG", quality=100)
    out, ctype = encode_title_card_for_upload(big)
    assert ctype == "image/jpeg" and len(out) < len(big)
    # The server's own card put back (keep_original) is never re-encoded.
    assert encode_title_card_for_upload(big, keep_original=True) == (big, "image/jpeg")


def test_plex_size_limit_steps_quality_down():
    from backend.api import save
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=95)
    src = _card("PNG")
    full, _ = save.encode_title_card_for_upload(src)
    old = save._PLEX_UPLOAD_SIZE_LIMIT
    try:
        save._PLEX_UPLOAD_SIZE_LIMIT = len(full) - 1
        out, ctype = save.encode_title_card_for_upload(src)
        assert ctype == "image/jpeg" and len(out) <= save._PLEX_UPLOAD_SIZE_LIMIT
        # PNG over the limit still falls back to JPEG.
        _set(titleCardUploadFormat="png")
        save._PLEX_UPLOAD_SIZE_LIMIT = 1000
        out, ctype = save.encode_title_card_for_upload(src)
        assert ctype == "image/jpeg"
    finally:
        save._PLEX_UPLOAD_SIZE_LIMIT = old


def test_cache_key_has_the_title_card_settings():
    from backend import title_cards as tc
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=85, serverUploadFormat="png")
    a = tc._upload_format()
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=85, serverUploadFormat="jpeg")
    assert tc._upload_format() == a  # posters' setting doesn't change a title card's file
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=70)
    b = tc._upload_format()
    _set(titleCardUploadFormat="png", titleCardJpgQuality=70)
    c = tc._upload_format()
    assert len({a, b, c}) == 3, (a, b, c)


def test_upload_sends_the_title_card_format():
    """title_cards.upload (every title card send: Batch Edit, MediUX, by hand,
    webhooks) sends the title card file; keep_original sends a JPEG as it is."""
    from backend import title_cards as tc
    _set(titleCardUploadFormat="jpeg", titleCardJpgQuality=85)
    tc._encode_memo.clear()
    sent = []

    class Fake:
        def upload_image(self, item_id, image_type, payload, ctype):
            sent.append((payload, ctype))

        def upload_episode_still(self, item_id, payload, ctype):
            sent.append((payload, ctype))
    tc._client = lambda sid: Fake()
    tc._forget_thumb = lambda sid, key: None
    png = _card("PNG")
    tc.upload("plex", "plex-1", "1", png)
    tc.upload("jellyfin", "jellyfin-1", "2", png)
    assert [c for _p, c in sent] == ["image/jpeg", "image/jpeg"] and sent[0][0] == sent[1][0]
    big = _card("JPEG", quality=100)
    tc.upload("plex", "plex-1", "3", big)
    tc.upload("plex", "plex-1", "4", big, keep_original=True)
    assert len(sent[2][0]) < len(big) and sent[3][0] == big
    _set(titleCardUploadFormat="png")
    tc.upload("silo", "silo-1", "5", big)
    assert sent[4][1] == "image/png"


def app_():
    from backend.main import app
    return app


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
