"""v2.1.15: Overlay Refresh kept drawing a requester's old Seerr picture. The
picture was kept for a week by its link, Seerr gives a local or Jellyfin user
the same link after the picture changes, and the poster's record only had the
link, so a refresh saw no change. And a second refresh of the same title
reused the first render. Now each run downloads the pictures again, the record
holds a hash of the picture, and the render reuse checks the overlay record."""
import io

import _harness
from PIL import Image

from backend import overlay_refresh, seerr_client
from backend.templates import universal

LINK = "https://seerr.local/avatarproxy/abc"


def _png(color):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, "PNG")
    return buf.getvalue()


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


def _serve(p, pictures):
    """Seerr answers with pictures[0] (a list, so a test can change it)."""
    calls = []

    def download(url):
        calls.append(url)
        return pictures[0]
    p.set(seerr_client, "_avatar_url", lambda a: a)
    p.set(seerr_client, "_download_avatar", download)
    return calls


def test_picture_is_kept_until_a_refresh_run():
    p = _Patch()
    pictures = [_png("red")]
    try:
        calls = _serve(p, pictures)
        first = seerr_client.avatar_digest(LINK)
        pictures[0] = _png("blue")  # the user changes their picture; the link stays
        assert seerr_client.avatar_digest(LINK) == first  # kept between runs
        assert len(calls) == 1
        seerr_client.refresh_avatars()  # an Overlay Refresh run starts
        second = seerr_client.avatar_digest(LINK)
        assert seerr_client.avatar_digest(LINK) == second  # once per run
    finally:
        p.undo()
    assert first and second and first != second
    assert len(calls) == 2


def test_failed_download_keeps_the_old_picture():
    p = _Patch()
    pictures = [_png("red")]
    link = LINK + "-down"
    try:
        calls = _serve(p, pictures)
        before = seerr_client.avatar_digest(link)
        pictures[0] = None  # Seerr unreachable
        seerr_client.refresh_avatars()
        assert seerr_client.avatar_digest(link) == before
        assert seerr_client.load_avatar(link) is not None
        n = len(calls)
        seerr_client.avatar_digest(link)  # not tried again straight away
        assert len(calls) == n
    finally:
        p.undo()


def test_new_picture_behind_the_same_link_changes_the_overlay_record():
    p = _Patch()
    pictures = [_png("red")]
    el = {"type": "custom_image", "image_source": "seerr_avatar"}
    link = LINK + "-record"
    try:
        _serve(p, pictures)
        seerr_client.refresh_avatars()
        before = universal._element_value(el, {}, {"_requester_avatar": link})
        pictures[0] = _png("blue")
        seerr_client.refresh_avatars()
        after = universal._element_value(el, {}, {"_requester_avatar": link})
    finally:
        p.undo()
    assert before.startswith(f"avatar:{link}#") and after.startswith(f"avatar:{link}#")
    assert before != after
    words = overlay_refresh._describe_change([{"label": "Requester", "value": before}],
                                             [{"label": "Requester", "value": after}])
    assert words == "Requester: new requester picture", words


def test_refresh_run_downloads_pictures_again():
    p = _Patch()
    called = []
    try:
        p.set(seerr_client, "refresh_avatars", lambda: called.append(1))
        p.set(seerr_client, "is_configured", lambda: False)
        p.set(overlay_refresh, "state_overlay_ids", lambda st: ["c1"])
        p.set(overlay_refresh.db, "get_overlay_config",
              lambda cid: {"elements": [{"type": "custom_image", "image_source": "seerr_avatar"}]})
        overlay_refresh.prepare_data([{"server_id": "plex-1", "rating_key": "1"}])
    finally:
        p.undo()
    assert called == [1]


def test_render_reuse_checks_the_overlay_record():
    p = _Patch()
    renders = []
    from backend import rendering
    try:
        def fake_render(template_id, bg, logo, opts):
            renders.append(1)
            return Image.new("RGB", (4, 6), "black")
        p.set(rendering, "render_poster_image", fake_render)
        overlay_refresh._RENDER_MEMO.clear()
        state = {"template_id": "uniformlogo", "background_url": "https://x/p.jpg", "logo_url": None,
                 "options": {}}
        overlay_refresh._render_shared(state, {"metadata": {}}, True, "sig-a")
        overlay_refresh._render_shared(state, {"metadata": {}}, True, "sig-a")
        assert len(renders) == 1  # same title, same overlays: reused
        overlay_refresh._render_shared(state, {"metadata": {}}, True, "sig-b")
    finally:
        overlay_refresh._RENDER_MEMO.clear()
        p.undo()
    assert len(renders) == 2  # new requester picture: drawn again


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
