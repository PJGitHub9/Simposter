"""v1.9.80: per library, what webhooks and auto-generate send for a new title:
the poster (default on, as before), a backdrop and thumb art (default off).
Extras go once per title, never for Keep server poster / MediUX titles."""
import _harness
from _harness import db
from backend import auto_extras, poster_mode, batch_art
from backend.schemas import LibraryGroup

SENT = []
MODE = {"m": "full"}
SEND_AFTER = auto_extras.send_after  # test_webhook_wrapper replaces it


def setup(**group_fields):
    SENT.clear()
    MODE["m"] = "full"
    g = {"id": "gm", "name": "Movies", "mediaType": "movie",
         "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jelly-1", "libraryId": "j1"}]}
    g.update(group_fields)
    ui = {"libraryGroups": [g]}
    db.get_ui_settings = lambda: ui
    poster_mode.effective_for_item = lambda *a, **k: (MODE["m"], "")
    batch_art.send_extras = lambda rk, req, is_tv, opts: SENT.append((rk, vars(req).copy(), is_tv, dict(opts))) or \
        {"backdrop": {"sent": ["plex-1"]} if req.send_backdrops else None,
         "thumb_art": {"sent": ["jelly-1"]} if req.send_thumb_art else None}


def test_defaults_keep_old_behaviour():
    setup()
    cfg = auto_extras.config_for("plex-1", "1", False)
    assert cfg["poster"] is True and cfg["backdrop"] is False and cfg["thumb"] is False
    assert auto_extras.config_for("plex-1", "nope", False)["poster"] is True
    assert auto_extras.send_after("plex-1", "10", "1", False, "uniformlogo", "main") == {}
    assert SENT == []
    g = LibraryGroup(id="x", name="x", mediaType="movie")
    assert g.autoSendPoster is True and g.autoSendBackdrop is False and g.autoSendThumbArt is False


def test_sends_once_to_group_servers():
    setup(autoSendBackdrop=True, autoSendThumbArt=True, autoThumbPresetId="wide")
    db.save_preset("uniformlogo", "main", "main", {"font_size": 99})
    auto_extras.send_after("plex-1", "10", "1", False, "uniformlogo", "main", "webhook")
    assert len(SENT) == 1
    rk, req, is_tv, opts = SENT[0]
    assert rk == "10" and req["send_backdrops"] and req["send_thumb_art"] and req["thumb_preset_id"] == "wide"
    assert req["send_to_plex"] is True and req["targets"] == ["jelly-1"] and opts["font_size"] == 99
    assert auto_extras.send_after("plex-1", "10", "1", False, "uniformlogo", "main")["skipped"] == "already_sent"
    assert len(SENT) == 1


def test_not_marked_when_nothing_sent():
    setup(autoSendBackdrop=True)
    batch_art.send_extras = lambda *a: SENT.append(a) or {"error": "no TMDb id"}
    auto_extras.send_after("plex-1", "11", "1", False, None, None)
    auto_extras.send_after("plex-1", "11", "1", False, None, None)
    assert len(SENT) == 2


def test_skips_leave_alone_and_mediux():
    for m in ("leave_alone", "mediux", "mediux_overlay"):
        setup(autoSendBackdrop=True)
        MODE["m"] = m
        assert auto_extras.send_after("plex-1", "12", "1", False, None, None) == {"skipped": m}
        assert SENT == []


def test_webhook_wrapper():
    from backend.api import webhooks
    calls = []
    webhooks._process_webhook_poster_generation = lambda *a, **k: calls.append("poster")
    auto_extras.send_after = lambda *a, **k: calls.append("extras")
    run = lambda **k: webhooks.process_webhook_poster_generation("10", "uniformlogo", "main", k.pop("auto_send", True), [], "1", **k)
    setup(autoSendBackdrop=True)
    run(); assert calls == ["poster", "extras"]; calls.clear()
    run(is_tv=True, include_seasons=True, affected_seasons=[2]); assert calls == ["poster"]; calls.clear()
    run(auto_send=False); assert calls == ["poster"]; calls.clear()
    setup(autoSendPoster=False, autoSendBackdrop=True)
    run(); assert calls == ["extras"]


def test_mediux_title_cards_for_a_new_design_show():
    """Title cards From MediUX: a new Simposter design show gets the ranked
    creators' cards; a show whose rule picks its own cards gets those."""
    from backend import mediux_first, piece_plan
    setup(mediaType="tv", autoSendTitleCards=True, titleCardSource="mediux", cardFallbackPresetId="tcp")
    asked = []
    keep = (mediux_first.cards_for_new, auto_extras._send_cards, piece_plan.extras)
    rule = {"cards": None}
    auto_extras.send_after = SEND_AFTER
    try:
        mediux_first.cards_for_new = lambda s, rk, lib: asked.append(("mediux", rk)) or {"state": "done"}
        auto_extras._send_cards = lambda *a, **k: asked.append(("design", a[1])) or {"sent": 1}
        piece_plan.extras = lambda *a, **k: {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                                             "cards": rule["cards"], "card_preset_id": None}
        r = auto_extras.send_after("plex-1", "20", "1", True, "uniformlogo", "main")
        assert r.get("title_cards") == {"state": "done"} and asked == [("mediux", "20")], (r, asked)
        asked.clear()
        rule["cards"] = True
        auto_extras.send_after("plex-1", "21", "1", True, "uniformlogo", "main")
        assert asked == [("design", "21")], asked
        asked.clear()
        rule["cards"] = None
        MODE["m"] = "leave_alone"
        auto_extras.send_after("plex-1", "22", "1", True, "uniformlogo", "main")
        assert asked == [], asked
    finally:
        mediux_first.cards_for_new, auto_extras._send_cards, piece_plan.extras = keep


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
