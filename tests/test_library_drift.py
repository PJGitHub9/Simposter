"""v1.9.83: each library can choose what a change on the server does (onServerChange)."""
import os, tempfile
import _harness
from backend import database as db, poster_mode, poster_plan, poster_drift, mediux_first, config
from backend import mediux_follow as mf
from backend.schemas import LibraryGroup
from test_poster_plan import setup, plan, _img, G, ITEM


def _group(action):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "Movies", "mediaType": "movie",
                            "members": [{"serverId": "plex-1", "libraryId": "1"}],
                            **({"onServerChange": action} if action is not None else {})}]
    db.save_ui_settings(ui)


def test_schema_default_is_history():
    assert LibraryGroup(id="g", name="x", mediaType="movie").onServerChange is None


def test_plan_uses_the_library():
    setup()
    poster_drift.set_action("list")
    _group(None)
    p = plan()
    assert p["on_change"] == "list" and p["on_change_from"] == "history"
    _group("notify")
    p = plan()
    assert p["on_change"] == "notify" and p["on_change_default"] == "notify" and p["on_change_from"] == "library"
    _group("resend")
    assert plan()["on_change"] == "put_back"
    _group("off")
    assert plan()["on_change"] == "ignore"
    _group("bogus")
    assert plan()["on_change_from"] == "history"
    # A title's own choice still wins
    _group("notify")
    poster_plan.set_on_change(G, "movie", ITEM, "list")
    p = plan()
    assert p["on_change"] == "list" and p["on_change_custom"] and p["on_change_default"] == "notify"
    poster_plan.set_on_change(G, "movie", ITEM, None)
    # Overlay only still redraws
    poster_mode.set_manual(G, "movie", ITEM, "overlay_only")
    assert plan()["on_change"] == "redraw"


def test_drift_check_uses_the_library():
    setup()
    poster_drift.set_action("list")
    poster_drift.record_sent("plex-1", "100", _img("red"))
    path = os.path.join(tempfile.mkdtemp(), "p.jpg")
    open(path, "wb").write(_img("blue"))
    assert poster_drift.action_for("plex-1", "100") == "list"
    _group("off")
    assert poster_drift.action_for("plex-1", "100") == "off"
    assert poster_drift.check_after_download("plex-1", "100", path) is None
    _group("notify")
    assert poster_drift.action_for("plex-1", "100") == "notify"
    info = poster_drift.check_after_download("plex-1", "100", path)
    assert info and info["drift"], info
    sent = []
    poster_drift.resend = lambda s, r, a="poster": sent.append((s, r)) or True
    _group("resend")
    poster_drift._clear_mark("plex-1", "100")
    info = poster_drift.check_after_download("plex-1", "100", path)
    assert info.get("resent") is True and sent == [("plex-1", "100")], (info, sent)
    _group(None)


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
