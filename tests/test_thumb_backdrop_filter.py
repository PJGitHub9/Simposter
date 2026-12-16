"""v1.9.102: a thumb art preset picks textless, with-text or any backdrop, with
poster-style fallbacks (use the first / skip / another thumb art preset).
Unset behaves as before: textless first, else the first backdrop."""
import _harness
from backend import batch_art as ba

TEXT = {"url": "t1", "has_text": True}
TEXT2 = {"url": "t2", "has_text": True}
CLEAN = {"url": "c1", "has_text": False}
T = ba.THUMB_TEMPLATE


def url(items, opts, tpl=T):
    return ba.pick_thumb_backdrop(items, tpl, opts)


def test_default_is_old_behaviour():
    assert url([TEXT, CLEAN], {})["url"] == "c1"
    r = url([TEXT, TEXT2], {})
    assert r["url"] == "t1" and r["fallback"] == "continue"
    # a poster preset fitted to 16:9 keeps the old pick whatever it says
    assert url([TEXT, CLEAN], {"backdrop_filter": "text"}, "uniformlogo")["url"] == "c1"


def test_text_and_any():
    assert url([CLEAN, TEXT], {"backdrop_filter": "text"})["url"] == "t1"
    assert url([CLEAN, TEXT], {"backdrop_filter": "all"})["url"] == "c1"
    r = url([CLEAN], {"backdrop_filter": "text"})
    assert r["url"] == "c1" and r["fallback"] == "continue"


def test_skip():
    r = url([CLEAN], {"backdrop_filter": "text", "fallbackBackdropAction": "skip"})
    assert r["skip"] and r["url"] is None
    assert url([], {"fallbackBackdropAction": "skip"})["skip"] is False  # no backdrops at all: nothing to skip


def test_fallback_preset():
    import backend.tmdb_render as tr

    class Ctx:
        def __init__(self, o): self.options = o
    tr.load_preset_context = lambda t, pid, o, log_label="": Ctx({"backdrop_filter": "textless", "marker": pid})
    r = url([TEXT, CLEAN], {"backdrop_filter": "text", "fallbackBackdropAction": "template", "fallbackBackdropPreset": "clean-thumb",
                             "movie_title": "X"})
    assert r["url"] == "t1" and r["fallback"] is None  # a text one exists: no fallback
    r = url([CLEAN], {"backdrop_filter": "text", "fallbackBackdropAction": "template", "fallbackBackdropPreset": "clean-thumb",
                       "movie_title": "X"})
    assert r["fallback"] == "template" and r["preset_id"] == "clean-thumb" and r["url"] == "c1"
    assert r["options"]["marker"] == "clean-thumb" and r["options"]["movie_title"] == "X"
    # the fallback preset's own choice, then the first: never another hop
    tr.load_preset_context = lambda t, pid, o, log_label="": Ctx({"backdrop_filter": "text", "fallbackBackdropAction": "skip"})
    r = url([CLEAN], {"backdrop_filter": "text", "fallbackBackdropAction": "template", "fallbackBackdropPreset": "p2"})
    assert r["url"] == "c1" and not r["skip"]


if __name__ == "__main__":
    _harness.run([test_default_is_old_behaviour, test_text_and_any, test_skip, test_fallback_preset])
