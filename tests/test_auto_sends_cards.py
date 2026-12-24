"""v1.9.92: Automatic sends by plan. Simposter design TV libraries can send
title cards (a new show: every episode; later, new episodes of shows Simposter
carded). MediUX titles get backdrop / thumb art only from their own switches."""
import _harness
from _harness import db
from backend import auto_extras, poster_mode, batch_art, set_fallbacks as sf, mediux_follow as mf
from backend import title_cards as tc

G = "gt"
CARDS, EXTRAS = [], []


def setup(**group):
    CARDS.clear(); EXTRAS.clear()
    ui = db.get_ui_settings() or {}
    g = {"id": G, "name": "TV", "mediaType": "tv", "members": [{"serverId": "jellyfin-1", "libraryId": "L"}],
         "cardFallbackPresetId": "tcp"}
    g.update(group)
    ui["libraryGroups"] = [g]
    db.save_ui_settings(ui)
    db.get_preset = lambda t, p: {"id": p, "options": {}} if p in ("tcp", "libp") else None
    poster_mode.gate = lambda *a, **k: "full"
    poster_mode.effective_for_item = lambda *a, **k: ("full", "")
    tc.tmdb_ids_for_show = lambda **k: {106379}
    mf._copies = lambda *a, **k: (G, [{"server_id": "jellyfin-1", "rating_key": "show1", "library_id": "L"}])
    mf._member_for_group = lambda gid, mt, tmdb: ("jellyfin-1", "L")
    able = [{"server_id": "jellyfin-1", "rating_key": "show1", "type": "jellyfin", "library_id": "L"}]
    tc._able_copies = lambda *a, **k: (G, able, able)

    def render(server_id, library_id, tmdb_id, tvdb_id, preset_id, only=None, progress=None, source="manual"):
        CARDS.append((preset_id, None if only is None else set(only)))
        tc.remember_show(G, tmdb_id, preset_id, source)
        return {"sent": 3, "total": 3, "pairs": sorted(only or []), "errors": []}
    tc.render_cards = render
    batch_art.send_extras = lambda rk, req, is_tv, base: EXTRAS.append((req.send_backdrops, req.send_thumb_art)) or \
        {"backdrop": {"sent": req.send_backdrops}, "thumb_art": {"sent": req.send_thumb_art}}


def test_new_design_show_gets_cards_once():
    setup(autoSendTitleCards=True)
    out = auto_extras.send_after("jellyfin-1", "show1", "L", True, "uniformlogo", "libp", "webhook")
    assert CARDS == [("tcp", None)] and out["title_cards"]["sent"] == 3, out
    out = auto_extras.send_after("jellyfin-1", "show1", "L", True, "uniformlogo", "libp", "webhook")
    assert len(CARDS) == 1 and out["title_cards"]["skipped"] == "cards made before"
    # Off, or a movie: no cards.
    setup(autoSendTitleCards=False)
    auto_extras.send_after("jellyfin-1", "show2", "L", True, "uniformlogo", "libp")
    assert not CARDS


def test_no_cards_unless_design():
    setup(autoSendTitleCards=True)
    poster_mode.gate = lambda *a, **k: "leave_alone"
    auto_extras.send_after("jellyfin-1", "show1", "L", True, "uniformlogo", "libp")
    assert not CARDS


def test_mediux_titles_use_their_own_switches():
    setup(autoSendBackdrop=True, autoSendThumbArt=True)
    poster_mode.effective_for_item = lambda *a, **k: ("mediux", "library default")
    auto_extras.send_after("jellyfin-1", "m1", "L", True, None, None)
    assert not EXTRAS  # as before: the design switches don't apply to MediUX titles
    setup(mediuxSendBackdrop=True)
    poster_mode.effective_for_item = lambda *a, **k: ("mediux", "library default")
    auto_extras.send_after("jellyfin-1", "m2", "L", True, None, None)
    assert EXTRAS == [(True, False)]
    auto_extras.send_after("jellyfin-1", "m2", "L", True, None, None)
    assert len(EXTRAS) == 1  # once


def test_new_episodes_of_carded_shows():
    setup(autoSendTitleCards=True)
    tc.remember_show(G, 106379, "tcp", "manual")
    tc.episodes = lambda sid, key, refresh=False: [
        {"season": s, "episode": e, "key": f"ep{s}{e}"} for s, e in ((1, 1), (1, 2), (2, 1), (2, 2), (2, 3))]
    tc._sent_rows = lambda sid: {"ep21": {}, "ep22": {}}  # Simposter carded season 2 up to E2
    res = sf.run_design_cards()
    assert CARDS == [("tcp", {(2, 3)})], CARDS  # season 1 (left out) untouched
    assert res["sent"] == 1
    CARDS.clear()
    sf.run_design_cards()
    assert not CARDS
    setup(autoSendTitleCards=False)
    sf.run_design_cards()
    assert not CARDS


if __name__ == "__main__":
    _harness.run([test_new_design_show_gets_cards_once, test_no_cards_unless_design,
                  test_mediux_titles_use_their_own_switches, test_new_episodes_of_carded_shows])
