"""v1.9.150: one title tracked on several servers is drawn once per refresh."""
import _harness
from PIL import Image

from backend import overlay_refresh as orf


import backend.rendering as _rendering
import backend.overlay_engine as _engine


def _patch(media_server_rule=False):
    calls = []

    def fake_render(template_id, bg, logo, opts):
        calls.append(dict(opts.get("metadata") or {}).get("media_server"))
        return Image.new("RGB", (20, 30), "red")

    _rendering.render_poster_image = fake_render
    elements = [{"conditions": [{"field": "media_server", "value": "plex-1"}]}] if media_server_rule else [{}]
    _engine.overlay_elements_for_options = lambda o, t: elements
    orf._RENDER_MEMO.clear()
    return calls


def _opts(server):
    return {"metadata": {"resolution": "1080p", "media_server": server}}


STATE = {"template_id": "t", "background_url": "http://x/bg.jpg", "logo_url": None, "options": {}}


def test_same_title_on_three_servers_renders_once():
    calls = _patch()
    a = orf._render_shared(STATE, _opts("plex-1"), True)
    b = orf._render_shared(STATE, _opts("jellyfin-1"), False)
    c = orf._render_shared(STATE, _opts("silo-1"), False)
    assert len(calls) == 1
    assert b == c and a[1] in ("image/png", "image/jpeg")


def test_media_server_rule_renders_per_server():
    calls = _patch(media_server_rule=True)
    orf._render_shared(STATE, _opts("plex-1"), True)
    orf._render_shared(STATE, _opts("jellyfin-1"), False)
    assert calls == ["plex-1", "jellyfin-1"]


def test_different_data_renders_again():
    calls = _patch()
    orf._render_shared(STATE, _opts("plex-1"), True)
    orf._render_shared(STATE, {"metadata": {"resolution": "4k", "media_server": "jellyfin-1"}}, False)
    assert len(calls) == 2


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
