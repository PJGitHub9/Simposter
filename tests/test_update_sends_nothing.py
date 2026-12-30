"""Updating from v2.2.0-beta.33 sends nothing: a database written by that
version (tests/data/v2.2.0-beta.33.sql, made with its own code: three movies
with overlays, each on Plex, Jellyfin and Silo) goes through this version's
start-up and a full overlay check, and every poster counts as unchanged."""
import _harness
import sqlite3
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter

from backend import database as db, overlay_refresh as orf

DUMP = Path(__file__).parent / "data" / "v2.2.0-beta.33.sql"


def _old_install(name):
    db.DB_PATH = Path(_harness.TMP) / f"{name}.db"
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.executescript(DUMP.read_text())
    db.init_database()


def _run():
    """A whole-library check that may send, with every send counted instead."""
    sent, writes = [], []
    real_refresh, real_send = orf.refresh_state, HTTPAdapter.send

    def refresh(state, *a, **k):
        sent.append(state["rating_key"])
        return {"status": "updated", "detail": ""}

    def send(self, req, *a, **k):
        if req.method not in ("GET", "HEAD"):
            writes.append((req.method, req.url))
        raise requests.ConnectionError("offline")

    orf.refresh_state, HTTPAdapter.send = refresh, send
    try:
        return orf.run_group("g1", apply=True), sent, writes
    finally:
        orf.refresh_state, HTTPAdapter.send = real_refresh, real_send


def test_first_check_after_updating_sends_nothing():
    _old_install("first_check")
    stats, sent, writes = _run()
    assert stats["checked"] == 9 and stats["unchanged"] == 9, stats
    assert sent == [] and writes == [], (sent, writes)


def test_the_check_would_notice_a_real_change():
    """Guards the test above: with an edited overlay the same run does send."""
    _old_install("real_change")
    db.save_overlay_config("o1", "Badges", [{"type": "text_label", "text": "CHANGED", "position_x": 0.5, "position_y": 0.5}])
    stats, sent, _ = _run()
    assert stats["changed"] == 9 and len(sent) == 9, (stats, sent)


def test_saved_overlays_and_presets_survive_the_update():
    _old_install("survive")
    assert len(db.get_overlay_config("o1")["elements"]) == 3
    assert db.get_preset("uniformlogo", "p1")["options"]["overlay_config_ids"] == ["o1"]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
