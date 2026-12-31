"""v2.2.0-beta.33: a smaller database (backend/db_compact.py).

MediUX answers and sets are stored compressed, fingerprints as raw bytes, the
overlay looks of tracked posters once in overlay_designs, and old overlay
refresh History lines and refresh-log lines are dropped after 30 days. Rows
stored before keep reading the same, the one-time move can run again safely,
and an unchanged card or poster still compares equal after the move (so the
first refresh after updating sends nothing new)."""
import base64
import io
import json
import shutil
import sqlite3
from pathlib import Path

from PIL import Image

import _harness
from _harness import db
from backend import db_compact as dc


def _img(color, size=(320, 480)) -> bytes:
    im = Image.new("RGB", size, color)
    for x in range(0, size[0], 16):
        im.putpixel((x, x % size[1]), (x % 255, 255 - x % 255, 90))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=90)
    return b.getvalue()


def _typeof(table: str, column: str, where: str = "1=1") -> set:
    with db.get_db() as conn:
        return {r[0] for r in conn.execute(f"SELECT typeof({column}) FROM {table} WHERE {where}")}


LOOKS = {"bb12": {"size": 40, "color": "#fff"}, "aa34": {"size": 12, "shadow": True}}


def _options(n: int) -> dict:
    # "_designs" in the middle, so the test also checks the key keeps its place.
    return {"preset_id": "p1", "overlay_config_ids": ["c1"], "_designs": dict(LOOKS),
            "_facts": {"rating": n}, "_base_metadata": {"title": f"T{n}"}}


def _state(server_id: str, key: str, options: dict) -> dict:
    return {"server_id": server_id, "rating_key": key, "season_index": None, "media_type": "movie",
            "library_id": "1", "tmdb_id": 10, "title": "T", "year": 2020, "template_id": "universal",
            "preset_id": "p1", "options": options, "summary": [{"design": "bb12"}], "signature": "sig"}


def _seed_legacy() -> dict:
    """Rows as Simposter stored them before v2.2.0-beta.33 (text everywhere)."""
    from backend import poster_drift, title_cards as tc, title_card_overlays as tco, mediux_client
    fps = {k: poster_drift.fingerprint(_img(c)) for k, c in (("a", (200, 20, 20)), ("b", (20, 200, 20)),
                                                               ("c", (20, 20, 200)))}
    with db.get_db() as conn:
        tc._ensure_sent_table(conn)
        tco._ensure(conn)
        mediux_client._etag_table(conn)
        conn.execute("CREATE TABLE IF NOT EXISTS mediux_sets (media_type TEXT, tmdb_id INTEGER, "
                     "sets_json TEXT, fetched_at REAL, PRIMARY KEY(media_type, tmdb_id))")
        conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint) VALUES ('plex-1', 'e1', ?)",
                     (fps["a"],))
        conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint) VALUES ('jellyfin-1', 'e1', ?)",
                     (fps["a"],))
        conn.execute("INSERT INTO title_card_sent (server_id, item_id, fingerprint) VALUES ('plex-1', 'e2', NULL)")
        conn.execute("INSERT INTO title_card_overlays (server_id, item_id, show_key, fingerprint) "
                     "VALUES ('plex-1', 'e3', 's1', ?)", (fps["b"],))
        conn.execute("INSERT INTO poster_fingerprints (server_id, rating_key, asset_type, fingerprint) "
                     "VALUES ('plex-1', '100', 'poster', ?)", (fps["c"],))
        conn.execute("INSERT INTO mediux_etags VALUES ('/movies/1', 'W/\"e1\"', ?, strftime('%s','now'))",
                     (json.dumps({"id": 1, "title": "Ünïcode"}),))
        conn.execute("INSERT INTO mediux_sets VALUES ('movie', 5, ?, strftime('%s','now'))",
                     (json.dumps([{"set_id": 9}]),))
    db.upsert_overlay_state(_state("plex-1", "100", _options(1)))
    # A row stored before: the looks inside the options text itself.
    with db.get_db() as conn:
        conn.execute("UPDATE overlay_state SET options_json = ? WHERE rating_key = '100'", (json.dumps(_options(1)),))
    return fps


def _read_all() -> dict:
    from backend import overlay_refresh, title_cards as tc, title_card_overlays as tco, mediux_client
    with db.get_db() as conn:
        sets = conn.execute("SELECT sets_json FROM mediux_sets").fetchone()[0]
    return {
        "sent": {s: tc._sent_rows(s) for s in ("plex-1", "jellyfin-1")},
        "overlays": tco._rows("plex-1"),
        "poster": overlay_refresh._poster_fingerprint("plex-1", "100"),
        "etag": mediux_client._etag_get("/movies/1"),
        "sets": dc.unpack_text(sets),
        "state": db.get_overlay_state("plex-1", "100"),
    }


def test_compressed_text_reads_old_and_new():
    text = json.dumps({"a": "Ünïcode " * 200})
    packed = dc.pack_text(text)
    assert isinstance(packed, bytes) and len(packed) < len(text)
    assert dc.unpack_text(packed) == text
    assert dc.unpack_text(text) == text  # a row stored before stays text
    assert dc.unpack_text(None) is None and dc.pack_text(None) is None
    assert dc.unpack_text(b"not zlib") is None


def test_fingerprint_forms_compare_the_same():
    from backend import poster_drift
    a = poster_drift.fingerprint(_img((120, 40, 40)))
    a2 = poster_drift.fingerprint(_img((120, 40, 40), size=(300, 450)))  # resized copy: same poster
    b = poster_drift.fingerprint(_img((40, 40, 160)))
    raw = dc.fp_to_db(a)
    assert isinstance(raw, bytes) and len(raw) == 16 * 24 * 3
    assert dc.fp_from_db(raw) == a and dc.fp_from_db(a) == a
    for x, y in ((a, a), (a, a2), (a, b), (b, a2)):
        want = poster_drift.compare(x, y)
        assert poster_drift.compare(dc.fp_to_db(x), y) == want
        assert poster_drift.compare(x, dc.fp_to_db(y)) == want
        assert poster_drift.compare(dc.fp_to_db(x), dc.fp_to_db(y)) == want
    assert not poster_drift.compare(dc.fp_to_db(a), a2)["drift"] and poster_drift.compare(dc.fp_to_db(a), b)["drift"]
    # Only exact base64 becomes bytes; anything else is stored as it was.
    for odd in (None, "", "not base64!", "YWJj\n"):
        assert dc.fp_to_db(odd) == odd and dc.fp_from_db(dc.fp_to_db(odd)) == odd


def test_one_time_move_keeps_every_read_the_same():
    fps = _seed_legacy()
    before = _read_all()
    assert before["sent"]["plex-1"]["e1"]["fingerprint"] == fps["a"]
    out = dc.migrate_once()
    assert out == {"mediux_etags": 1, "mediux_sets": 1, "fingerprints": 4, "overlay_designs": 1}, out
    assert _typeof("title_card_sent", "fingerprint") == {"blob", "null"}
    assert _typeof("title_card_overlays", "fingerprint") == {"blob"}
    assert _typeof("poster_fingerprints", "fingerprint") == {"blob"}
    assert _typeof("mediux_etags", "body") == {"blob"} and _typeof("mediux_sets", "sets_json") == {"blob"}
    with db.get_db() as conn:
        raw = conn.execute("SELECT options_json FROM overlay_state").fetchone()[0]
        assert '"_designs": "ref:' in raw and conn.execute("SELECT COUNT(*) FROM overlay_designs").fetchone()[0] == 1
    after = _read_all()
    assert after == before
    assert list(after["state"]["options"]) == list(before["state"]["options"])  # same key order
    # Unchanged cards and posters still match what was sent.
    from backend import poster_drift, title_card_overlays as tco
    assert poster_drift.matches_sent("plex-1", "100", _img((20, 20, 200))) is True
    assert poster_drift.matches_sent("plex-1", "100", _img((200, 200, 20))) is False
    assert not tco._drifted(after["sent"]["plex-1"]["e1"]["fingerprint"], _img((200, 20, 20)))
    # Done once; and if cut off and run again, nothing is moved twice.
    assert dc.migrate_once() == {}
    with db.get_db() as conn:
        conn.execute("DELETE FROM applied_migrations WHERE name LIKE 'db_compact_%'")
    assert dc.migrate_once() == {"mediux_etags": 0, "mediux_sets": 0, "fingerprints": 0, "overlay_designs": 0}
    assert _read_all() == before


def test_new_writes_are_stored_small():
    from backend import poster_drift, title_cards as tc, title_card_overlays as tco, mediux_client
    card = _img((10, 120, 200), size=(400, 225))
    tc._remember_sent("plex-1", "e9", card, origin="made")
    assert _typeof("title_card_sent", "fingerprint", "item_id = 'e9'") == {"blob"}
    assert tc._sent_rows("plex-1")["e9"]["fingerprint"] == poster_drift.fingerprint(card)
    assert tc._changed_row("plex-1", "e9")["fingerprint"] == poster_drift.fingerprint(card)
    poster = _img((90, 30, 160))
    poster_drift.record_sent("plex-1", "200", poster)
    assert _typeof("poster_fingerprints", "fingerprint", "rating_key = '200'") == {"blob"}
    assert poster_drift.matches_sent("plex-1", "200", poster) is True
    fp = poster_drift.fingerprint(card)
    tco._save({"server_id": "plex-1", "item_id": "e10", "show_key": "s1", "group_id": "g1", "fingerprint": fp})
    assert _typeof("title_card_overlays", "fingerprint", "item_id = 'e10'") == {"blob"}
    assert tco._rows("plex-1")["e10"]["fingerprint"] == fp and tco.group_rows("g1")[0]["fingerprint"] == fp
    mediux_client._etag_put("/shows/7", 'W/"x"', '{"id": 7}')
    assert _typeof("mediux_etags", "body") == {"blob"}
    assert mediux_client._etag_get("/shows/7") == ('W/"x"', '{"id": 7}')
    sets = [{"set_id": 3, "poster": {"url": "u", "image_id": "i"}, "logo": None, "backdrop": None,
             "square_art": None, "thumb": None, "season_posters": {}, "title_cards": {}}]
    mediux_client._write_cache("movie", 77, sets)
    assert _typeof("mediux_sets", "sets_json") == {"blob"}
    assert mediux_client._read_cache("movie", 77) == sets


def test_overlay_looks_are_kept_once():
    db.upsert_overlay_state(_state("plex-1", "1", _options(1)))
    db.upsert_overlay_state(_state("jellyfin-1", "1", _options(2)))
    with db.get_db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM overlay_designs").fetchone()[0] == 1
    for sid, n in (("plex-1", 1), ("jellyfin-1", 2)):
        got = db.get_overlay_state(sid, "1")["options"]
        assert got == _options(n) and list(got) == list(_options(n))
    assert all(s["options"]["_designs"] == LOOKS for s in db.get_all_overlay_states())
    # A raw options edit keeps the reference; reads still get the looks.
    db.set_overlay_state_overlay_lists("plex-1", "1", None, ["c2"], [])
    got = db.get_overlay_state("plex-1", "1")["options"]
    assert got["_designs"] == LOOKS and got["overlay_config_ids"] == ["c2"]
    # Looks still used stay; unused ones go.
    assert db.prune_overlay_designs(min_age_seconds=0) == 0
    db.delete_overlay_state("plex-1", "1")
    db.delete_overlay_state("jellyfin-1", "1")
    assert db.prune_overlay_designs(min_age_seconds=3600) == 0  # stored just now: kept a day
    assert db.prune_overlay_designs(min_age_seconds=0) == 1
    # A record without looks is stored as before.
    db.upsert_overlay_state(_state("plex-1", "2", {"preset_id": "p1", "_designs": {}}))
    assert db.get_overlay_state("plex-1", "2")["options"] == {"preset_id": "p1", "_designs": {}}


def test_old_refresh_history_and_log_lines_go():
    def add(key, action, days_ago, server="plex-1"):
        with db.get_db() as conn:
            conn.execute("INSERT INTO poster_history (rating_key, action, server_id, created_at) "
                         "VALUES (?, ?, ?, datetime('now', ?))", (key, action, server, f"-{days_ago} days"))
    for d in (40, 50, 60, 70, 80):
        add("1", "overlay_refresh", d)
    add("1", "overlay_refresh", 45, server="jellyfin-1")
    add("2", "overlay_refresh", 5)
    add("2", "overlay_refresh", 6)
    for d in (1, 2, 3, 4):
        add("2", "overlay_refresh", 40 + d)
    add("1", "sent_to_plex", 400)
    add("1", "overlay_only_sent", 400)
    with db.get_db() as conn:
        for d in (1, 40):
            conn.execute("INSERT INTO overlay_refresh_log (run_id, group_id, title, status, created_at) "
                         "VALUES ('r', 'g', 't', 'ok', datetime('now', ?))", (f"-{d} days",))
    out = dc.housekeeping()
    assert out["history"] == 2 + 3 and out["refresh_log"] == 1, out
    with db.get_db() as conn:
        rows = conn.execute("SELECT rating_key, server_id, action, CAST(julianday('now') - julianday(created_at) AS INT) "
                            "FROM poster_history ORDER BY rating_key, server_id, action, created_at DESC").fetchall()
    rows = [tuple(r) for r in rows]
    # Title 1 on Plex: the newest three; on Jellyfin its only line; other History stays.
    assert [r[3] for r in rows if r[:3] == ("1", "plex-1", "overlay_refresh")] == [40, 50, 60]
    assert [r[3] for r in rows if r[:3] == ("1", "jellyfin-1", "overlay_refresh")] == [45]
    assert {r[2] for r in rows if r[0] == "1" and r[3] == 400} == {"sent_to_plex", "overlay_only_sent"}
    # Title 2: both recent lines and the newest older one.
    assert [r[3] for r in rows if r[0] == "2"] == [5, 6, 41]
    assert dc.housekeeping()["history"] == 0


def test_compacted_once():
    with db.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS bulk (x TEXT)")
        conn.executemany("INSERT INTO bulk VALUES (?)", [("x" * 4000,) for _ in range(500)])
    with db.get_db() as conn:
        conn.execute("DELETE FROM bulk")
    out = dc.vacuum_once()
    assert out and out["after"] < out["before"], out
    with db.get_db() as conn:
        assert int(conn.execute("PRAGMA auto_vacuum").fetchone()[0]) == 2
    assert dc.vacuum_once() is None  # once


def test_debug_package_unpacks_compressed_sets():
    from backend import debug_package as dp
    host = "media.example-home.net"
    with db.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS mediux_sets (media_type TEXT, tmdb_id INTEGER, "
                     "sets_json TEXT, fetched_at REAL, PRIMARY KEY(media_type, tmdb_id))")
        conn.execute("INSERT INTO mediux_sets VALUES ('movie', 1, ?, 0)",
                     (dc.pack_text(json.dumps([{"note": f"from http://{host}/x", "set_id": 4}])),))
    copy = Path(_harness.TMP) / "debug_copy.db"
    with db.get_db() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    shutil.copy(str(db.DB_PATH), str(copy))
    cleaner = dp.Cleaner(secrets=[], hosts=[host], names=[])
    dp.clean_database(copy, cleaner)
    conn = sqlite3.connect(str(copy))
    kind, text = conn.execute("SELECT typeof(sets_json), sets_json FROM mediux_sets").fetchone()
    conn.close()
    assert kind == "text" and host not in text and '"set_id": 4' in text
    assert dp.leak_check(copy, cleaner) == []


if __name__ == "__main__":
    _harness.run([
        test_compressed_text_reads_old_and_new,
        test_fingerprint_forms_compare_the_same,
        test_one_time_move_keeps_every_read_the_same,
        test_new_writes_are_stored_small,
        test_overlay_looks_are_kept_once,
        test_old_refresh_history_and_log_lines_go,
        test_compacted_once,
        test_debug_package_unpacks_compressed_sets,
    ])
