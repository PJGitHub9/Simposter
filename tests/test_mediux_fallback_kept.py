"""v2.3.0-beta.21: a MediUX title that got the "If missing" design. A copy added
again under a new id gets the poster too, Fix sends it again, Overlay Refresh
keeps its overlays up to date, and the show poster reaches every server."""
import time
import _harness
from _harness import db
import test_mediux_first as t
from backend import mediux_first as mx, overlay_check, overlay_refresh as orf, poster_mode

DAY = 86400


def _added(when):
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET added_at=?", (int(when),)); c.commit()


def _sent(key):
    db.record_poster_history(rating_key=key, library_id="2", title="Ted Lasso", year=2020, template_id="uniformlogo",
                             preset_id="pj", action="sent_to_plex", source="mediux_first", server_id="plex-1")


def _start(seasons=()):
    t.setup([], seasons=seasons, mode="mediux_overlay")
    mx.overlay_preset = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "pj", "source": "library"}
    _added(time.time() - 9 * DAY)
    t.refresh()
    assert t.RENDERED == [-1, *seasons], t.RENDERED
    t.RENDERED.clear()


def test_fix_sends_the_design_again():
    _start()
    t.refresh()
    assert t.RENDERED == [], "a normal look sends nothing again"
    mx.refresh(t.GID, "tv", 1399, 383203, resend=True)
    assert t.RENDERED == [-1], t.RENDERED


def test_a_copy_added_again_gets_it_once():
    _start(seasons=(1,))
    _sent("tv-p")
    _added(time.time() + DAY)
    mx.refresh(t.GID, "tv", 1399, 383203, sweep=True)
    assert t.RENDERED == [], "this copy has its poster"
    with db.get_db() as c:
        c.execute("UPDATE tv_cache SET rating_key='tv-new'"); c.commit()
    copies = [{"server_id": "plex-1", "rating_key": "tv-new", "library_id": "2", "title": "Ted Lasso", "year": 2020}]
    t.mf._copies = lambda *a: (t.GID, copies)
    mx.refresh(t.GID, "tv", 1399, 383203, sweep=True)
    assert t.RENDERED == [-1, 1], t.RENDERED
    t.RENDERED.clear()
    _sent("tv-new")
    mx.refresh(t.GID, "tv", 1399, 383203, sweep=True)
    assert t.RENDERED == []


def test_a_copy_that_was_there_all_along_waits_for_fix():
    _start()
    mx.refresh(t.GID, "tv", 1399, 383203, sweep=True)
    assert t.RENDERED == [], "an update sends nothing to older copies"


def test_overlay_refresh_keeps_the_fallback_design():
    _start()
    st = {"server_id": "plex-1", "rating_key": "tv-p", "season_index": None, "media_type": "tv", "library_id": "2", "tmdb_id": 1399}
    assert poster_mode.gate("plex-1", "tv-p", "2", True) == "leave_alone"
    assert orf.keeps_fallback(st)
    mx._mark(t.GID, "tv", "tmdb:1399", -1, mx.MEDIUX)
    assert not orf.keeps_fallback(st)
    mx._mark(t.GID, "tv", "tmdb:1399", -1, mx.TEMPLATE)
    poster_mode.set_manual(t.GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "leave_alone")
    assert not orf.keeps_fallback(st)


def test_list_flags_a_copy_without_it():
    base = dict(mode="mediux_overlay", reason="library default", set_by=None,
                rule_plan=("mediux_overlay", "library default"), follow=None, src="fallback", poster_ov=None, mx_piece="template")
    assert overlay_check.status(**base) is None
    assert overlay_check.status(**base, sent=False, design_overlays=True)["code"] == "not_sent"
    assert overlay_check.status(**base, sent=True, design_overlays=True)["code"] == "not_kept"
    assert overlay_check.status(**base, sent=False, design_overlays=False) is None
    assert overlay_check.status(**{**base, "poster_ov": "pj"}, design_overlays=True) is None


def test_series_only_render_reaches_the_other_servers():
    from backend.api import webhooks as wh, batch
    SYNC, TOLD = [], []
    wh.send_discord_notification = lambda *a, **k: TOLD.append(1)
    keep = (batch._process_single_tv_show, wh._sync_poster_to_other_servers, wh.load_presets)
    batch._process_single_tv_show = lambda **k: {"rating_key": "tv-p", "show_title": "Ted Lasso", "status": "ok"}
    wh._sync_poster_to_other_servers = lambda *a, **k: SYNC.append((k.get("season_index"), k.get("source_rating_key"))) or []
    wh.load_presets = lambda: {"uniformlogo": {"presets": [{"id": "pj", "options": {}}]}}
    try:
        t.setup([], seasons=())
        wh._update_tv_cache = lambda *a, **k: None
        wh.process_webhook_poster_generation("tv-p", "uniformlogo", "pj", True, [], "2", is_tv=True,
                                             source="mediux_first", mode_checked=True, preset_resolved=True)
    finally:
        batch._process_single_tv_show, wh._sync_poster_to_other_servers, wh.load_presets = keep
    assert SYNC == [(None, "tv-p")], SYNC
    assert not TOLD, "MediUX first sends one summary for all its titles"


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
