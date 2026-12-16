"""v1.9.91: fallback season posters and title cards. MediUX first makes a card
no ranked creator has with the library's title card fallback preset; a
followed set (opt-in, followFallbacks) gets new seasons and episodes it
doesn't have made with the design preset / card preset. Each made once, and
never over a card Simposter already sent."""
import _harness
from _harness import db
from backend import set_fallbacks as sf, mediux_follow as mf, mediux_first, mediux_client, custom_posters
from backend import title_cards as tc, design_preset

G = "gt"
KEY = "tmdb:106379"
RENDERS, CARDS = [], []


def setup(follow=True, card="tcp"):
    RENDERS.clear(); CARDS.clear()
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": G, "name": "TV", "mediaType": "tv", "members": [{"serverId": "jellyfin-1", "libraryId": "L"}],
                            "followFallbacks": follow, "cardFallbackPresetId": card}]
    db.save_ui_settings(ui)
    db.get_preset = lambda t, p: {"id": p} if p in ("tcp", "libp") else None
    mf._member_for_group = lambda gid, mt, tmdb: ("jellyfin-1", "L")
    mf._copies = lambda *a, **k: (G, [{"server_id": "jellyfin-1", "rating_key": "show1", "library_id": "L", "title": "Fallout"}])
    custom_posters._season_keys = lambda c: [1, 2, 3]
    mediux_first.is_on = lambda *a, **k: False
    mediux_first._render_template = lambda copy, mt, preset, idxs: RENDERS.append((preset["preset_id"], list(idxs)))
    design_preset.library_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "libp"}
    able = [{"server_id": "jellyfin-1", "rating_key": "show1", "type": "jellyfin", "library_id": "L"}]
    tc._able_copies = lambda *a, **k: (G, able, able)
    tc.episodes = lambda sid, key, refresh=False: [
        {"season": s, "episode": e, "key": f"ep{s}{e}"} for s, e in ((1, 1), (1, 2), (1, 3), (1, 4), (2, 1))]
    tc._sent_rows = lambda sid: {}

    def render(server_id, library_id, tmdb_id, tvdb_id, preset_id, only=None, progress=None, source="manual"):
        CARDS.append((preset_id, set(only), source))
        return {"pairs": sorted(only), "errors": []}
    tc.render_cards = render
    mediux_client.cached_show_sets = lambda tmdb: [{"set_id": "S", "creator": "bob",
                                                     "season_posters": {"1": {"id": "a"}, "2": {"id": "b"}},
                                                     "title_cards": {"1": {"1": {}, "2": {}, "3": {}}}}]
    mf.ensure_tables()
    with db.get_db() as c:
        c.execute("DELETE FROM mediux_follows")
        rows = [("poster", -1), ("poster", 1), ("poster", 2)] + [(tc.TITLE_CARD, tc.follow_index(1, e)) for e in (1, 2, 3)]
        for piece, idx in rows:
            c.execute("INSERT INTO mediux_follows (group_id, media_type, item_key, piece, season_index, set_id, creator, "
                      "status, title) VALUES (?, 'tv', ?, ?, ?, 'S', 'bob', 'following', 'Fallout')", (G, KEY, piece, idx))
        c.commit()


def test_followed_set_new_season_and_episodes():
    setup()
    res = sf.run_followed()
    assert RENDERS == [("libp", [3])], RENDERS
    assert CARDS == [("tcp", {(1, 4), (2, 1)}, mf.SOURCE)], CARDS
    assert any("Season 3" in u for u in res["updated"]) and any("2 title cards" in u for u in res["updated"]), res
    # Made once.
    RENDERS.clear(); CARDS.clear()
    sf.run_followed()
    assert not RENDERS and not CARDS
    # No follow rows were added, so the set's own pieces still get sent later.
    assert len(mf.list_for_item(G, "tv", KEY)) == 6


def test_off_by_default_and_no_card_preset():
    setup(follow=False)
    sf.run_followed()
    assert not RENDERS and not CARDS
    setup(card=None)
    sf.run_followed()
    assert RENDERS == [("libp", [3])] and not CARDS


def test_never_over_a_card_simposter_sent():
    setup()
    tc._sent_rows = lambda sid: {"ep14": {}}
    sf.run_followed()
    assert CARDS == [("tcp", {(2, 1)}, mf.SOURCE)], CARDS


def test_mediux_first_card_fallback():
    setup(follow=False)
    calls = []
    tc.import_cards = lambda *a, **k: calls.append(k.get("only")) or {"sent": len(k.get("only") or []), "errors": []}
    ranked = [{"set_id": "S", "creator": "bob", "title_cards": {"1": {"1": {"id": "c1"}, "2": {"id": "c2"}}}}]
    out = {"sent": [], "errors": []}
    mediux_first._fill_cards(G, ("jellyfin-1", "L"), 106379, 416744, ranked, {}, {}, out)
    assert calls == [{(1, 1), (1, 2)}], calls
    assert CARDS == [("tcp", {(1, 3), (1, 4), (2, 1)}, mediux_first.SOURCE)], CARDS
    # Without a card preset: the server keeps its images, as before.
    setup(follow=False, card=None)
    calls.clear()
    mediux_first._fill_cards(G, ("jellyfin-1", "L"), 106379, 416744, ranked, {}, {}, {"sent": [], "errors": []})
    assert calls == [{(1, 1), (1, 2)}] and not CARDS


if __name__ == "__main__":
    _harness.run([test_followed_set_new_season_and_episodes, test_off_by_default_and_no_card_preset,
                  test_never_over_a_card_simposter_sent, test_mediux_first_card_fallback])
