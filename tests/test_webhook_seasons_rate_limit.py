"""Review H8: the Sonarr and media-server webhooks give season posters overlays
only when the library's season choice is "same as the show", and draw
design-season posters apart, like the scans do. H10: X-Forwarded-For is
believed only from a trusted proxy, so a client can't fake 127.0.0.1 to skip
the rate limiter."""
import _harness
from types import SimpleNamespace
from unittest import mock

from backend.api import webhooks
from backend import piece_plan, overlay_only, design_preset


def _run_sonarr(season_source):
    calls = {}
    with mock.patch.object(webhooks, "find_plex_item_with_retry", return_value=("55", "2")), \
         mock.patch.object(design_preset, "resolve", return_value=("t", "p")), \
         mock.patch.object(webhooks, "_webhook_poster_mode", return_value="overlay_only"), \
         mock.patch.object(piece_plan, "season", return_value={"source": season_source, "template_id": "t2", "preset_id": "p2"}), \
         mock.patch.object(overlay_only, "apply_for_title",
                           side_effect=lambda *a, **k: (calls.setdefault("apply", k), {"status": "ok", "results": []})[1]), \
         mock.patch.object(piece_plan, "draw_seasons_for_server_poster",
                           side_effect=lambda *a, **k: (calls.setdefault("draw", a), False)[1]):
        webhooks.process_sonarr_webhook_with_retry(1, "Show", 2020, "t", "p", True, [], True, None)
    return calls


def test_h8_sonarr_overlay_seasons_follow_season_choice():
    c = _run_sonarr("series")
    assert c["apply"]["include_seasons"] is True, c
    assert c["draw"][0] == "overlay_only"
    c = _run_sonarr("design")
    assert c["apply"]["include_seasons"] is False, c
    assert "draw" in c
    c = _run_sonarr("server")
    assert c["apply"]["include_seasons"] is False, c


def _mw(trusted):
    from backend.middleware.rate_limit import RateLimitMiddleware
    import ipaddress, time
    m = RateLimitMiddleware(app=lambda *a: None)
    m._trusted_networks = [ipaddress.ip_network(n) for n in trusted]
    m._trusted_checked_at = time.time() + 3600
    return m


def _req(peer, xff=None, real=None):
    h = {}
    if xff:
        h["X-Forwarded-For"] = xff
    if real:
        h["X-Real-IP"] = real
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=h)


def test_h10_forwarded_for_only_from_trusted_proxy():
    m = _mw(["127.0.0.0/8", "172.16.0.0/12"])
    # Direct client faking a local address: its real address is used.
    assert m._get_client_ip(_req("203.0.113.9", xff="127.0.0.1")) == "203.0.113.9"
    assert m._get_client_ip(_req("203.0.113.9", real="127.0.0.1")) == "203.0.113.9"
    # Behind a trusted proxy: the right-most untrusted hop, not the spoofable left-most.
    assert m._get_client_ip(_req("172.18.0.2", xff="127.0.0.1, 198.51.100.7")) == "198.51.100.7"
    assert m._get_client_ip(_req("172.18.0.2", xff="198.51.100.7")) == "198.51.100.7"
    assert m._get_client_ip(_req("172.18.0.2", real="198.51.100.8")) == "198.51.100.8"
    assert m._get_client_ip(_req("172.18.0.2")) == "172.18.0.2"


if __name__ == "__main__":
    _harness.run([test_h8_sonarr_overlay_seasons_follow_season_choice, test_h10_forwarded_for_only_from_trusted_proxy])
