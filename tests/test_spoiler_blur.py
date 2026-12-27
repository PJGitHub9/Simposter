"""v2.1.0-beta.3: spoiler blur on title cards. "Watched by" follows the one
person a rule names (backend/watched_state.py), an unknown watched state never
blurs, and a Tautulli watched webhook only counts for that person."""
import json
from pathlib import Path

import _harness
from _harness import db
from backend import overlay_engine, watched_state


def _cond(op="ne", value="Sam"):
    return {"field": "watched_by", "op": op, "value": value}


def test_unknown_never_blurs():
    ctx = overlay_engine.build_context({"media_type": "tv", "poster_level": "episode"},
                                       elements=[{"type": "blur", "conditions": [_cond()]}])
    assert ctx.get("watched_by") is None and "title cards" in ctx["_notes"]["watched_by"]
    assert not overlay_engine.check_condition(_cond("ne"), ctx)
    assert not overlay_engine.check_condition(_cond("eq"), ctx)


def test_watched_by_follows_the_named_person():
    real = watched_state.watched_episodes
    calls = []

    def fake(server, name, show):
        calls.append((server, name, show))
        return {"e2"} if name.lower() == "sam" else {"e1", "e2"}

    watched_state.watched_episodes = fake
    try:
        els = [{"type": "blur", "conditions": [_cond()]}]
        base = {"media_type": "tv", "media_server": "plex-1", "show_rating_key": "s1"}
        ctx1 = overlay_engine.build_context({**base, "episode_rating_key": "e1"}, elements=els)
        ctx2 = overlay_engine.build_context({**base, "episode_rating_key": "e2"}, elements=els)
        assert ctx1["watched_by"] == [] and ctx2["watched_by"] == ["Sam"]
        assert overlay_engine.select_elements(els, ctx1), "Sam hasn't watched e1: blurred"
        assert not overlay_engine.select_elements(els, ctx2), "Sam watched e2: sharp"
        assert all(c[1] == "Sam" for c in calls), "only the named person is asked about"
        assert "watched by" in overlay_engine.data_summary(ctx2, els)
    finally:
        watched_state.watched_episodes = real


def test_lookup_failure_leaves_it_unknown():
    real = watched_state.watched_episodes
    watched_state.watched_episodes = lambda *a: (_ for _ in ()).throw(ValueError("no user called Sam on this server"))
    try:
        els = [{"type": "blur", "conditions": [_cond()]}]
        ctx = overlay_engine.build_context({"media_type": "tv", "media_server": "plex-1", "show_rating_key": "s1",
                                            "episode_rating_key": "e1"}, elements=els)
        assert ctx.get("watched_by") is None and "no user called Sam" in ctx["_notes"]["watched_by"]
        assert not overlay_engine.select_elements(els, ctx)
    finally:
        watched_state.watched_episodes = real


def test_plex_owner_and_other_users():
    real_get, real_kind = watched_state._plex_get, watched_state._kind
    watched_state._kind = lambda sid: "plex"

    def fake_get(path, params=None, json_=True):
        if path == "/accounts":
            return {"MediaContainer": {"Account": [{"id": 0, "name": ""}, {"id": 1, "name": "pj"}, {"id": 7, "name": "Sam"}]}}
        if path.endswith("/allLeaves"):
            return {"MediaContainer": {"Metadata": [{"ratingKey": "e1", "viewCount": 1}, {"ratingKey": "e2"}]}}
        if path == "/status/sessions/history/all":
            if params["accountID"] == "1":   # the owner's plays the token's marks don't show (beta.11)
                return {"MediaContainer": {"Metadata": [
                    {"type": "episode", "ratingKey": "e3", "grandparentKey": "/library/metadata/s1"}]}}
            assert params["accountID"] == "7"
            return {"MediaContainer": {"Metadata": [
                {"type": "episode", "ratingKey": "e2", "grandparentKey": "/library/metadata/s1"},
                {"type": "episode", "ratingKey": "x9", "grandparentKey": "/library/metadata/other"},
                {"type": "movie", "ratingKey": "m1"}]}}
        raise AssertionError(path)

    watched_state._plex_get = fake_get
    watched_state.forget()
    watched_state._users_cache.clear()
    try:
        assert [u["name"] for u in watched_state.list_users("plex-1")] == ["pj", "Sam"]
        assert watched_state.watched_episodes("plex-1", "PJ", "s1") == {"e1", "e3"}, "owner: viewCount and plays, any case"
        assert watched_state.watched_episodes("plex-1", "sam", "s1") == {"e2"}, "others: their history for this show"
        try:
            watched_state.watched_episodes("plex-1", "Nobody", "s1")
            raise AssertionError("an unknown name must raise")
        except ValueError:
            pass
    finally:
        watched_state._plex_get, watched_state._kind = real_get, real_kind
        watched_state._users_cache.clear()


def test_webhook_only_counts_the_named_person():
    db.save_overlay_config("spoil", "Spoil", [{"type": "blur"}], conditions=[_cond("ne", "Sam")], shape="card")
    assert watched_state.users_in_rules() == {"sam"}
    queued = []
    import threading
    real_timer = threading.Timer
    threading.Timer = lambda delay, fn: type("T", (), {"daemon": True, "start": lambda self: queued.append(delay)})()
    try:
        assert watched_state.on_watched(["Alex"], tmdb_id=1399) is False, "someone else watching changes nothing"
        assert watched_state.on_watched(["sam"], tmdb_id=1399) is True and queued
    finally:
        threading.Timer = real_timer


def test_spoiler_starters():
    from backend.api import overlay_starters
    data = json.loads((Path(overlay_starters._STARTER_DIR) / "spoiler_blur.json").read_text(encoding="utf-8"))
    ids = {o["id"] for o in data["overlays"]}
    assert ids == {"starter-spoiler-blur-user", "starter-spoiler-blur-label"}
    # The starters that ship with Simposter, not the live copies in simposter-assets (v2.1.10).
    real = overlay_starters._remote_starters
    overlay_starters._remote_starters = lambda refresh=False: []
    try:
        out = overlay_starters.api_install_starter("starter-spoiler-blur-user")
    finally:
        overlay_starters._remote_starters = real
    cfg = db.get_overlay_config("starter-spoiler-blur-user")
    assert cfg.get("shape") == "card", cfg.get("shape")
    assert cfg["conditions"][0]["field"] == "watched_by" and cfg["elements"][0]["type"] == "blur"
    # Until a real person is picked, nothing is blurred.
    ctx = overlay_engine.build_context({"media_type": "tv"}, elements=cfg["elements"] + [{"conditions": cfg["conditions"]}])
    assert not overlay_engine.check_condition(cfg["conditions"][0], ctx)
    assert out["status"] == "ok"


def test_jellyfin_webhook():
    """v2.1.0-beta.9: Jellyfin's Webhook plugin. Only a finished or hand-marked
    episode of the named person queues a redraw; the series id may come with
    dashes."""
    from backend.api import webhooks
    db.save_overlay_config("spoil", "Spoil", [{"type": "blur"}], conditions=[_cond("ne", "Sam")], shape="card")
    calls = []
    real_show, real_on = watched_state._jellyfin_show, watched_state.on_watched
    watched_state._jellyfin_show = lambda sid: (calls.append(("show", sid)) or ("jellyfin-1", 1399))
    watched_state.on_watched = lambda names, **kw: calls.append(("redraw", names, kw)) or True
    base = {"ItemType": "Episode", "NotificationUsername": "sam", "SeriesId": "AB12-cd34"}
    try:
        ev = lambda **kw: webhooks.jellyfin_webhook(test=False, payload={**base, **kw})
        assert ev(NotificationType="PlaybackStop", PlayedToCompletion=False)["status"] == "ignored"
        assert ev(NotificationType="UserDataSaved", Played=False, SaveReason="PlaybackProgress")["status"] == "ignored"
        assert ev(NotificationType="ItemAdded")["status"] == "ignored"
        assert ev(NotificationType="PlaybackStop", PlayedToCompletion=True, NotificationUsername="Alex")["status"] == "ignored"
        assert ev(NotificationType="PlaybackStop", PlayedToCompletion=True, ItemType="Movie")["status"] == "ignored"
        assert not calls, "nothing above may look anything up or redraw"
        assert ev(NotificationType="PlaybackStop", PlayedToCompletion="True")["status"] == "ok"
        assert calls[-1] == ("redraw", ["sam"], {"tmdb_id": 1399, "show_key": "ab12cd34", "server_id": "jellyfin-1", "delay": 20.0}), calls
        assert ev(NotificationType="UserDataSaved", Played=False, SaveReason="TogglePlayed")["status"] == "ok", "marked unwatched blurs again"
        assert ev(NotificationType="UserDataSaved", Played=True)["status"] == "ok"
        n = len(calls)
        out = webhooks.jellyfin_webhook(test=True, payload={**base, "NotificationType": "PlaybackStop", "PlayedToCompletion": True})
        assert out["test"] and out["tmdb_id"] == 1399 and calls[-1][0] == "show" and len(calls) == n + 1
    finally:
        watched_state._jellyfin_show, watched_state.on_watched = real_show, real_on


def test_one_person_with_a_name_per_server():
    """v2.1.0-beta.11: "EnglandPJ, PJ97" is one person: EnglandPJ on Plex, PJ97
    on Silo. A name the server doesn't have is skipped, not an error; none of
    them on the server leaves it unknown (never blurred)."""
    users = {"plex-1": {"englandpj": {"ep8"}}, "silo-1": {"pj97": {"ep8"}}}

    def fake(server, name, show):
        seen = users[server].get(watched_state._norm(name))
        if seen is None:
            raise watched_state.NoSuchUser(f"no user called {name} on this server")
        return seen

    real = watched_state.watched_episodes
    watched_state.watched_episodes = fake
    cond = _cond("ne", "EnglandPJ, PJ97")
    try:
        assert watched_state.rule_names("EnglandPJ, PJ97") == ["EnglandPJ", "PJ97"]
        assert watched_state.rule_names(["a", "b, A"]) == ["a", "b"]
        for server in ("plex-1", "silo-1"):
            for ep, blurred in (("ep8", False), ("ep9", True)):
                ctx = {"episode_rating_key": ep, "show_rating_key": "s", "media_server": [server, "x"]}
                notes = {}
                watched_state.fill(ctx, ["EnglandPJ", "PJ97"], notes)
                assert ctx.get("watched_by") is not None, (server, notes)
                assert overlay_engine.check_condition(cond, ctx) is blurred, (server, ep, ctx)
        ctx = {"episode_rating_key": "ep8", "show_rating_key": "s", "media_server": ["plex-1", "plex"]}
        notes = {}
        watched_state.fill(ctx, ["Nobody"], notes)
        assert ctx.get("watched_by") is None and "no user called Nobody" in notes["watched_by"]
        assert overlay_engine.check_condition(_cond("ne", "Nobody"), ctx) is False
        db.save_overlay_config("spoil2", "Spoil", [{"type": "blur"}], conditions=[cond], shape="card")
        assert {"englandpj", "pj97"} <= watched_state.users_in_rules()
    finally:
        watched_state.watched_episodes = real


def test_preview_says_who_watched_or_why_not():
    """v2.1.0-beta.11: the preview reads the names the editor sends, and when the
    server can't tell it says why (watched_note) instead of leaving it out,
    which made the editor fall back to the "Not yet" test value."""
    from backend import config
    from backend.api import overlay_config as oc
    real_info, real_eps = config.get_plex_media_info, watched_state.watched_episodes
    config.get_plex_media_info = lambda rk: {"video_resolution": "1080"}
    try:
        def eps(server, name, show):
            if name == "PJ97":
                raise watched_state.NoSuchUser(f"no user called {name} on this server")
            return {"ep8"}
        watched_state.watched_episodes = eps
        m = oc.api_overlay_preview_metadata(rating_key="123", media_type="tv", episode_key="ep8",
                                            watched_names="EnglandPJ, PJ97")["metadata"]
        assert m["watched_by"] == ["EnglandPJ"] and "watched_note" not in m, m

        def broken(server, name, show):
            raise RuntimeError("Plex said 401")
        watched_state.watched_episodes = broken
        m = oc.api_overlay_preview_metadata(rating_key="123", media_type="tv", episode_key="ep8",
                                            watched_names="EnglandPJ")["metadata"]
        assert "watched_by" not in m and "Plex said 401" in m["watched_note"], m
    finally:
        config.get_plex_media_info, watched_state.watched_episodes = real_info, real_eps


if __name__ == "__main__":
    _harness.run([test_unknown_never_blurs, test_watched_by_follows_the_named_person, test_lookup_failure_leaves_it_unknown,
                  test_plex_owner_and_other_users, test_webhook_only_counts_the_named_person, test_spoiler_starters,
                  test_jellyfin_webhook, test_one_person_with_a_name_per_server,
                  test_preview_says_who_watched_or_why_not])
