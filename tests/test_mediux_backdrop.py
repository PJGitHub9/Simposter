"""v1.9.94: MediUX backdrops (picked by rank, followed, upgraded) and "Keep
pieces from one creator when possible"."""
import _harness
from _harness import db
import test_mediux_first as base
from backend import mediux_first as mx, mediux_follow as mf, custom_posters, auto_extras, batch_art, poster_mode
from backend import art_plan, title_cards as tc

GID = base.GID
ART = []  # (piece, image url)


def group(**kw):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [dict({"id": GID, "name": "TV", "mediaType": "tv",
                                 "members": [{"serverId": "plex-1", "libraryId": "2"}]}, **kw)]
    db.save_ui_settings(ui)


def sset(sid, creator, poster=False, backdrop=False, cards=None):
    s = base.show_set(sid, creator, poster=poster, cards=cards)
    s["backdrop"] = base.entry(f"{creator}-b") if backdrop else None
    return s


def setup(sets, ranking=("willtong93", "pejamas", "tallinex"), mode="mediux", **kw):
    ART.clear()
    with db.get_db() as c:
        c.execute("DELETE FROM tv_cache"); c.commit()
    base.setup(sets, seasons=(), ranking=ranking, mode=mode)
    group(**kw)
    custom_posters.download = lambda url: url.encode()
    mf._send_art = lambda copy, piece, data: ART.append((piece, data.decode()))
    mf._server_type = lambda sid: "plex"


def follow_of(piece):
    rows = [r for r in mf.list_for_item(GID, "tv", "tmdb:1399") if r["piece"] == piece and r["status"] == "following"]
    return {r["season_index"]: r["creator"] for r in rows}


def test_backdrop_by_rank_then_upgrade():
    sets = [sset("w", "willtong93", poster=True), sset("p", "pejamas", backdrop=True), sset("t", "tallinex", backdrop=True)]
    setup(sets, backdropSource="mediux", mediuxSendBackdrop=True)
    out = base.refresh()
    assert ART == [("backdrop", "https://img.mediux.io/pejamas-b.jpg")], ART
    assert follow_of("backdrop") == {-1: "pejamas"} and "backdrop from pejamas (#2)" in out["sent"]
    ART.clear()
    base.refresh()
    assert not ART  # kept
    sets[0]["backdrop"] = base.entry("willtong93-b")
    base.mediux_client._write_cache("show", 1399, sets)
    base.refresh()
    assert ART == [("backdrop", "https://img.mediux.io/willtong93-b.jpg")] and follow_of("backdrop") == {-1: "willtong93"}


def test_off_unless_the_plan_says_mediux():
    sets = [sset("p", "pejamas", poster=True, backdrop=True)]
    setup(sets, mediuxSendBackdrop=True)  # backdrop source TMDb: as before
    base.refresh()
    assert not ART and not follow_of("backdrop")
    setup(sets, backdropSource="mediux")  # automatic backdrop off
    base.refresh()
    assert not ART


def test_hand_change_is_kept():
    sets = [sset("p", "pejamas", backdrop=True)]
    setup(sets, backdropSource="mediux", mediuxSendBackdrop=True)
    base.refresh()
    mf.drop(GID, "tv", "tmdb:1399", "backdrop", -1, reason="Changed by hand")
    ART.clear()
    base.refresh()
    assert not ART


def _example(one):
    base.EPISODES.extend([{"season": 1, "episode": 1}, {"season": 1, "episode": 2}])
    cards = {1: {1: base.entry("c1"), 2: base.entry("c2")}}
    return [sset("w", "willtong93", cards=cards), sset("p", "pejamas", poster=True),
            sset("t", "tallinex", poster=True, backdrop=True)]


def test_users_example_mixed_and_one_creator():
    setup([], backdropSource="mediux", mediuxSendBackdrop=True)
    sets = _example(False)
    base.mediux_client._write_cache("show", 1399, sets)
    base.refresh()
    assert base.SENT == [("pejamas", [-1], False)], base.SENT
    assert follow_of("backdrop") == {-1: "tallinex"}
    assert base.CARDS == [("willtong93", [(1, 1), (1, 2)])], base.CARDS
    # One creator when possible: tallinex has the most pieces (poster and
    # backdrop), so its poster wins; willtong93's title cards still fill the rest.
    setup([], backdropSource="mediux", mediuxSendBackdrop=True, mediuxOneCreator=True)
    with db.get_db() as c:
        c.execute("DELETE FROM mediux_follows"); c.commit()
    sets = _example(True)
    base.mediux_client._write_cache("show", 1399, sets)
    base.refresh()
    assert base.SENT == [("tallinex", [-1], False)], base.SENT
    assert follow_of("backdrop") == {-1: "tallinex"}
    assert base.CARDS == [("willtong93", [(1, 1), (1, 2)])], base.CARDS
    # And it switches a piece that follows another creator over to the preferred set.
    mf.follow(GID, "tv", "tmdb:1399", "poster", -1, "w", "willtong93", "x", False, "Ted Lasso")
    base.SENT.clear()
    base.refresh()
    assert base.SENT == [("tallinex", [-1], False)], base.SENT


def test_waiting_sends_tmdb_backdrop_or_nothing():
    calls = []
    batch_art.send_extras = lambda rk, req, is_tv, opts: calls.append(req.send_backdrops) or {"backdrop": {"sent": 1}}
    poster_mode.effective_for_item = lambda *a, **k: ("mediux", "")
    group(backdropSource="mediux", mediuxSendBackdrop=True)
    auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source=mx.SOURCE, mediux_backdrop="none")
    assert calls == [True]
    with db.get_db() as c:
        c.execute("DELETE FROM auto_extras_sent"); c.commit()
    group(backdropSource="mediux", backdropWaiting="server", mediuxSendBackdrop=True)
    r = auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source=mx.SOURCE, mediux_backdrop="none")
    assert calls == [True] and r.get("mediux_backdrop") == "none", r
    group(backdropSource="mediux", mediuxSendBackdrop=True)
    auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source=mx.SOURCE, mediux_backdrop="sent")
    assert calls == [True]


def test_design_titles_get_mediux_backdrops_and_upgrades():
    sets = [sset("w", "willtong93"), sset("t", "tallinex", backdrop=True)]
    setup(sets, mode="full", backdropSource="mediux", autoSendBackdrop=True)
    mx.is_on = lambda *a, **k: False
    mx.time.sleep = lambda s: None
    poster_mode.effective_for_item = lambda *a, **k: ("full", "")
    batch_art.send_extras = lambda *a: (_ for _ in ()).throw(AssertionError("no TMDb backdrop"))
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO tv_cache (rating_key, server_id, library_id, title, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Ted Lasso',1399,383203)"); c.commit()
    custom_posters.group_members = lambda s, l, m: (GID, [])
    r = auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source="webhook")
    assert r.get("mediux_backdrop") == "sent", r
    assert follow_of("backdrop") == {-1: "tallinex"} and len(mx.backdrop_titles()) == 1
    sets[0]["backdrop"] = base.entry("willtong93-b")
    base.mediux_client._write_cache("show", 1399, sets)
    mx.check_all()
    assert follow_of("backdrop") == {-1: "willtong93"}, follow_of("backdrop")
    # Turned off in the plan: the daily check forgets the title.
    group(autoSendBackdrop=True)
    mx.check_all()
    assert not mx.backdrop_titles()


def test_rule_from_mediux_backdrop_and_thumb_art():
    """pr-116 edits: a rule's Backdrop / Thumb art: From MediUX, for a design
    title in a library whose backdrops are TMDb; the library's choice goes
    out while no ranked creator has the piece."""
    from backend import piece_plan
    sets = [sset("t", "tallinex", backdrop=True)]
    sets[0]["thumb"] = base.entry("tallinex-th")
    setup(sets, mode="full", autoSendBackdrop=True, autoSendThumbArt=True)
    mf._server_type = lambda sid: "jellyfin"
    mx.is_on = lambda *a, **k: False
    mx.time.sleep = lambda s: None
    poster_mode.effective_for_item = lambda *a, **k: ("full", "")
    calls = []
    batch_art.send_extras = lambda rk, req, is_tv, opts: calls.append((req.send_backdrops, req.send_thumb_art)) or {}
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO tv_cache (rating_key, server_id, library_id, title, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Ted Lasso',1399,383203)"); c.commit()
    custom_posters.group_members = lambda s, l, m: (GID, [])
    rule = {"on": True}
    def ov(*a, **k):
        out = {k2: None for k2 in ("backdrop", "thumb", "thumb_preset_id", "cards", "card_preset_id",
                                   "card_overlay_preset_id", "backdrop_source", "thumb_source", "card_source")}
        if rule["on"]:
            out.update(backdrop=True, thumb=True, backdrop_source="mediux", thumb_source="mediux")
        return out
    keep = (piece_plan.extras, piece_plan.extras_for_key)
    piece_plan.extras = piece_plan.extras_for_key = ov
    try:
        r = auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source="webhook")
        assert r.get("mediux_backdrop") == "sent" and r.get("mediux_thumb") == "sent", r
        assert sorted(ART) == [("backdrop", "https://img.mediux.io/tallinex-b.jpg"),
                               ("thumb", "https://img.mediux.io/tallinex-th.jpg")], ART
        assert calls == [] and follow_of("thumb") == {-1: "tallinex"}
        assert len(mx.backdrop_titles()) == 1 and len(mx.thumb_titles()) == 1
        # No ranked creator has them: the library's TMDb backdrop and its thumb art.
        with db.get_db() as c:
            auto_extras._ensure_table(c)
            c.execute("DELETE FROM mediux_follows"); c.execute("DELETE FROM auto_extras_sent"); c.commit()
        base.mediux_client._write_cache("show", 1399, [sset("w", "willtong93")])
        ART.clear()
        r = auto_extras.send_after("plex-1", "tv-p", "2", True, None, None, source="webhook")
        assert r.get("mediux_backdrop") == "none" and r.get("mediux_thumb") == "none", r
        assert calls == [(True, True)] and ART == [], (calls, ART)
        # The rule is gone: the daily check forgets both titles.
        rule["on"] = False
        mx.check_all()
        assert not mx.backdrop_titles() and not mx.thumb_titles()
    finally:
        piece_plan.extras, piece_plan.extras_for_key = keep


def test_plan_round_trip():
    g = {"members": [], "mediaType": "tv", "posterModeDefault": "mediux", "mediuxSendBackdrop": True,
         "backdropSource": "mediux", "backdropWaiting": "server", "mediuxOneCreator": True}
    p = art_plan.from_legacy(g, {})
    assert p["backdrop"] == {"auto": True, "source": "mediux", "waiting": "server"} and p["oneCreator"]
    grp, _ = art_plan.to_legacy(p)
    assert grp["backdropSource"] == "mediux" and grp["backdropWaiting"] == "server" and grp["mediuxOneCreator"]
    assert grp["mediuxSendBackdrop"] is True
    p["backdrop"]["source"] = "tmdb"; p["backdrop"]["waiting"] = "tmdb"
    grp, _ = art_plan.to_legacy(p)
    assert grp["backdropSource"] is None and grp["backdropWaiting"] is None and grp["mediuxSendBackdrop"] is True
    p["backdrop"]["source"] = "server"
    grp, _ = art_plan.to_legacy(p)
    assert grp["mediuxSendBackdrop"] is False
    assert art_plan.from_legacy(dict(g, **grp), {})["backdrop"]["source"] == "server"


if __name__ == "__main__":
    _harness.run([test_backdrop_by_rank_then_upgrade, test_off_unless_the_plan_says_mediux, test_hand_change_is_kept,
                  test_users_example_mixed_and_one_creator, test_waiting_sends_tmdb_backdrop_or_nothing,
                  test_design_titles_get_mediux_backdrops_and_upgrades, test_rule_from_mediux_backdrop_and_thumb_art,
                  test_plan_round_trip])
