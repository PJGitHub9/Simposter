"""v1.9.98: thumb art to Silo's backdrop, when "Send thumb art as the backdrop"
is on for the Silo server. Off (the default): Silo gets no thumb art, as before."""
import _harness
from _harness import db
from fastapi import HTTPException
from backend.api import media_server_send as mss
from backend import batch_art, mediux_follow as mf
from backend.media_server import silo_client


def servers(flag):
    ui = db.get_ui_settings() or {}
    ui["mediaServers"] = [{"id": "jellyfin-1", "type": "jellyfin", "url": "http://j", "enabled": True},
                          {"id": "silo-1", "type": "silo", "url": "http://s", "enabled": True, "thumbArtAsBackdrop": flag}]
    db.save_ui_settings(ui)
    mf._server_type = lambda sid: sid.split("-")[0]


def test_flag_lookup():
    servers(True)
    assert silo_client.thumb_as_backdrop("silo-1") and not silo_client.thumb_as_backdrop("jellyfin-1")
    servers(False)
    assert not silo_client.thumb_as_backdrop("silo-1") and not silo_client.thumb_as_backdrop("plex-1")


def test_send_goes_to_backdrop_or_is_refused():
    calls = []
    mss._resolve_non_plex_client = lambda rk, sid=None: (sid, object())
    mss.api_send_backdrop = lambda req: calls.append(req.server_id) or {"status": "ok"}
    servers(True)
    req = mss.MediaServerSendRequest(rating_key="k@silo-1", image_data="data:image/jpeg;base64,AA", server_id="silo-1")
    assert mss.api_send_thumb_art(req) == {"status": "ok"} and calls == ["silo-1"]
    servers(False)
    try:
        mss.api_send_thumb_art(req)
        raise AssertionError("should refuse")
    except HTTPException as e:
        assert e.status_code == 400 and "Send thumb art as the backdrop" in e.detail
    assert calls == ["silo-1"]


def test_batch_includes_silo_only_when_on():
    sent = []
    mss.api_send_thumb_art = lambda req: sent.append(req.server_id)
    batch_art.render_thumb = lambda *a, **k: b"jpg"
    copies = [{"server_id": "jellyfin-1", "rating_key": "j"}, {"server_id": "silo-1", "rating_key": "s"},
              {"server_id": "plex-1", "rating_key": "p"}]
    servers(False)
    r = batch_art._send_thumb(copies, "b", None, "uniformlogo", {}, False, "T")
    assert sent == ["jellyfin-1"] and r["sent"] == ["jellyfin-1"]
    sent.clear()
    servers(True)
    r = batch_art._send_thumb(copies, "b", None, "uniformlogo", {}, False, "T")
    assert sent == ["jellyfin-1", "silo-1"], sent


if __name__ == "__main__":
    _harness.run([test_flag_lookup, test_send_goes_to_backdrop_or_is_refused, test_batch_includes_silo_only_when_on])
