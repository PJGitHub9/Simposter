"""v1.9.23: a Batch Edit logo that reached a linked server (Jellyfin/Emby/Silo)
records drift and stops following a MediUX logo there, as the Plex send does;
servers where the logo failed or wasn't sent are left alone."""
import _harness
from backend import poster_drift, mediux_follow
from backend.api import batch

DRIFT, MANUAL = [], []
poster_drift.record_sent = lambda sid, rk, img, kind="poster": DRIFT.append((sid, rk, kind))
mediux_follow.on_manual_send = lambda rk, sid, piece, library_id=None, season_index=None, source="manual": \
    MANUAL.append((rk, sid, piece, library_id, season_index, source))


def test_only_servers_that_took_the_logo():
    DRIFT.clear(); MANUAL.clear()
    report = [{"server_id": "jellyfin-1", "poster": {"outcome": "sent"}, "logo": {"outcome": "sent"}},
              {"server_id": "emby-1", "poster": {"outcome": "sent"}, "logo": {"outcome": "failed", "reason": "x"}}]
    synced = [{"server_id": "jellyfin-1", "item_id": "j1"}, {"server_id": "emby-1", "item_id": "e1"}]
    batch._after_synced_logos(report, synced, b"logo", "lib", "batch")
    assert DRIFT == [("jellyfin-1", "j1", "logo")], DRIFT
    assert MANUAL == [("j1", "jellyfin-1", "logo", "lib", None, "batch")], MANUAL


def test_no_logo_bytes_does_nothing():
    DRIFT.clear(); MANUAL.clear()
    batch._after_synced_logos([{"server_id": "jellyfin-1", "logo": {"outcome": "sent"}}],
                              [{"server_id": "jellyfin-1", "item_id": "j1"}], None, "lib", "batch")
    assert DRIFT == [] and MANUAL == []


def test_season_items_send_no_logo():
    """v1.9.29: a TV batch sent the show's logo to every season too. Both logo
    sends in _render_and_save_poster (Plex and the linked-server sync) are now
    for the show only (season_index None); movies are unchanged."""
    import inspect
    src = inspect.getsource(batch._render_and_save_poster)
    checks = [l.strip() for l in src.splitlines() if l.strip().startswith("if getattr(req, 'send_logos_to_plex'")]
    assert len(checks) == 2, checks
    assert all(c.endswith("and logo_url and season_index is None:") for c in checks), checks


if __name__ == "__main__":
    _harness.run([test_only_servers_that_took_the_logo, test_no_logo_bytes_does_nothing,
                  test_season_items_send_no_logo])
