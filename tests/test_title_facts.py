"""Title page facts (backend/api/title_facts.py): per server copy, what was
last sent, failures, changes noticed by a scan and overlays. Read only."""
import _harness
from _harness import db
from backend.api import title_facts


def send(rk="10", server="plex-1", action="sent_to_plex", source="manual", status="success",
         template="uniformlogo", **kw):
    db.record_poster_history(rk, "2", "Arrival", 2016, template, "pj", action, source=source,
                             status=status, server_id=server, **kw)


def one(rk="10", server="plex-1"):
    return title_facts.api_title_facts(copy=[f"{server}:{rk}"])["copies"][0]


def test_nothing_recorded():
    f = one()
    assert f["sent"] is None and f["failed"] is None and f["changed_at"] is None
    assert not f["tracked"] and not f["retry"] and f["overlays"] is None and not f["refreshable"]


def test_last_send_and_failure_per_server():
    send(source="mediux_follow")
    send(server="jellyfin-1", rk="abc", action="sent_to_media_server", status="failed", error_message="boom")
    assert one()["sent"]["source"] == "mediux_follow"
    assert one()["failed"] is None
    other = one("abc", "jellyfin-1")
    assert other["sent"] is None and other["failed"]["error"] == "boom"
    send(server="jellyfin-1", rk="abc", action="sent_to_media_server")
    assert one("abc", "jellyfin-1")["failed"] is None


def test_title_cards_are_not_the_poster():
    send(template="titlecard")
    send(detail="3 title cards")
    assert one()["sent"] is None


def test_drift_mark():
    with db.get_db() as c:
        c.execute("INSERT INTO poster_fingerprints (server_id, rating_key, asset_type, fingerprint, drift_detected_at) "
                  "VALUES ('plex-1','10','poster','x','2026-01-02 03:04:05')")
        c.commit()
    f = one()
    assert f["tracked"] and f["changed_at"] == "2026-01-02 03:04:05"


def test_overlays_and_bad_input():
    db.upsert_overlay_state({"server_id": "plex-1", "rating_key": "10", "season_index": None, "media_type": "movie",
                             "library_id": "2", "template_id": "uniformlogo", "preset_id": "pj",
                             "options": {"overlay_config_ids": ["o1"]}, "summary": [], "signature": "s"})
    f = one()
    assert f["overlays"] and f["refreshable"]
    assert title_facts.api_title_facts(copy=["nope", ""])["copies"] == []


if __name__ == "__main__":
    _harness.run([test_nothing_recorded, test_last_send_and_failure_per_server, test_title_cards_are_not_the_poster,
                  test_drift_mark, test_overlays_and_bad_input])
