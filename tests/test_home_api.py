"""v2.3: GET /api/home (the Home page): libraries, recent sends, events, needs you."""
import json
import time
from datetime import datetime, timedelta, timezone

import _harness
from _harness import db
from backend.api import home

UI = {
    "plex": {"libraryMappings": [{"id": "1", "title": "Movies", "displayName": "Movies"},
                                 {"id": "9", "title": "Spare", "displayName": "Spare"}],
             "tvShowLibraryMappings": [{"id": "2", "title": "TV", "displayName": "TV Shows"}]},
    "libraryGroups": [{"id": "g", "name": "Films", "mediaType": "movie", "members": [
        {"serverId": "jellyfin-1", "libraryId": "abc"}, {"serverId": "plex-1", "libraryId": "1"}]}],
}


def movies(n, server="plex-1", library="1"):
    with db.get_db() as conn:
        conn.executemany("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES (?,?,?,?,?)",
                         [(f"{server}-{i}", f"Movie {i}", i + 1, library, server) for i in range(n)])


def send(key, title, action="sent_to_plex", server="plex-1", source="manual", **kw):
    db.record_poster_history(key, "1", title, 2020, "uniformlogo", "p", action, source=source,
                             server_id=server, **kw)


def ago(days=1):
    return datetime.now(timezone.utc) - timedelta(days=days)


def test_empty_install():
    r = home.api_home(since=None)
    assert r["recent"] == [] and r["events"] is None and r["stats"]["libraries"] == []
    assert r["needs_you"] == {"should_have_overlays": [], "failed_sends": 0, "changed_on_server": 0,
                              "missing_season_posters": 0}


def test_missing_table_is_not_an_error_in_the_log(caplog=None):
    # get_db logs what leaves its block as an ERROR, which System then lists.
    import logging
    seen = []
    h = logging.Handler(level=logging.WARNING)
    h.emit = lambda r: seen.append(r.getMessage())
    from backend.config import logger
    logger.addHandler(h)
    try:
        assert home._rows("SELECT * FROM a_table_nobody_made") == []
    finally:
        logger.removeHandler(h)
    assert not seen, seen


def test_one_row_per_group_and_ungrouped_library():
    db.save_ui_settings(UI)
    movies(3)
    libs = home.api_home(since=None)["stats"]["libraries"]
    assert [(x["name"], x["server_id"], x["library_id"], x["titles"]) for x in libs] == [
        ("Films", "plex-1", "1", 3), ("Spare", "plex-1", "9", 0), ("TV Shows", "plex-1", "2", 0)]


def _three_servers(**group):
    """Plex has titles 1-3, Jellyfin 2-5 and one without an id, Silo only 1."""
    db.save_ui_settings({"libraryGroups": [{"id": "g", "name": "Shows", "mediaType": "tv", "preferredServerId": "silo-1",
        "members": [{"serverId": "plex-1", "libraryId": "2"}, {"serverId": "jellyfin-1", "libraryId": "t"},
                    {"serverId": "silo-1", "libraryId": "s"}], **group}]})
    rows = [("plex-1", "2", i) for i in (1, 2, 3)] + [("jellyfin-1", "t", i) for i in (2, 3, 4, 5, None)] + [("silo-1", "s", 1)]
    with db.get_db() as conn:
        conn.executemany("INSERT INTO tv_cache (rating_key, title, tmdb_id, library_id, server_id, added_at, poster_url) "
                         "VALUES (?,?,?,?,?,?,?)",
                         [(f"{s}-{i}", f"Show {i}", i, lib, s, 1000 + (i or 0), f"/api/{s}/{i}") for s, lib, i in rows])


def test_titles_count_once_across_servers_like_the_library_page():
    from backend.api.tv_shows import api_tv_shows
    for group, want in (({}, 6), ({"preferredServerId": None}, 6), ({"mergeItems": False}, 1),
                        ({"mergeItems": False, "preferredServerId": None}, 9)):
        db.clear_tv_cache()
        _three_servers(**group)
        lib = home.api_home(since=None)["stats"]["libraries"][0]
        page = api_tv_shows(library_id=lib["library_id"], server_id=lib["server_id"])
        assert lib["titles"] == want == len(page), (group, lib["titles"], len(page))
        assert "_rows" not in lib and "members" not in lib


def test_new_titles_come_from_every_server():
    db.clear_tv_cache()
    _three_servers()
    added = home.api_home(since=None)["added"]
    assert [a["title"] for a in added] == ["Show 5", "Show 4", "Show 3", "Show 2", "Show 1", "Show None"]
    assert added[0]["server_id"] == "jellyfin-1" and added[0]["library_id"] == "t"
    assert next(a for a in added if a["title"] == "Show 1")["server_id"] == "silo-1"


def test_one_send_to_two_servers_is_one_recent_send():
    send("1", "Heat (1995)")
    send("j1", "HEAT", action="sent_to_media_server", server="jellyfin-1")
    send("2", "Saved", action="saved_local")
    recent = home.api_home(since=None)["recent"]
    assert len(recent) == 1
    assert recent[0]["servers"] == ["plex-1", "jellyfin-1"] and recent[0]["rating_key"] == "1"
    assert recent[0]["thumb"] is None and recent[0]["time"].endswith("+00:00")


def test_recent_is_capped():
    for i in range(home.RECENT_LIMIT + 6):
        send(str(i), f"T{i}")
    r = home.api_home(since=None)["recent"]
    assert len(r) == home.RECENT_LIMIT and r[0]["title"] == f"T{home.RECENT_LIMIT + 5}"


def test_events_group_many_titles_into_one_line():
    for i in range(30):
        send(str(i), f"Batch {i}", source="batch")
    send("x", "By hand")
    ev = home.api_home(since=ago())["events"]
    assert len(ev["lines"]) == 2 and ev["more"] == 0
    batch = next(x for x in ev["lines"] if x["reason"] == "batch")
    assert batch["titles"] == 30 and batch["title"] is None
    assert home.api_home(since=datetime.now(timezone.utc) + timedelta(days=1))["events"]["lines"] == []


def test_two_hundred_title_cards_are_one_line():
    for i in range(200):
        send("show", "Lord of Mysteries", action="title_cards_sent", source="webhook")
    lines = home.api_home(since=ago())["events"]["lines"]
    assert len(lines) == 1 and lines[0]["cards"] == 200 and lines[0]["media_type"] == "tv"


def test_needs_you_counts_what_is_stored():
    db.add_to_retry_queue(rating_key="1", media_type="movie", library_id="1", template_id="uniformlogo",
                          preset_id="p", title="Heat", reason="no_logo")
    with db.get_db() as conn:
        conn.execute("INSERT INTO poster_fingerprints (server_id, rating_key, asset_type, fingerprint, "
                     "drift_detected_at) VALUES ('plex-1', '1', 'poster', 'x', CURRENT_TIMESTAMP)")
        from backend import set_fallbacks
        conn.execute(set_fallbacks._TABLE)
        for idx in (1, 2):
            conn.execute("INSERT INTO mediux_fallbacks VALUES ('g', 'tmdb:5', 'season_poster', ?, 'p', '')", (idx,))
    n = home.api_home(since=None)["needs_you"]
    assert n["failed_sends"] == 1 and n["changed_on_server"] == 1 and n["missing_season_posters"] == 1


def test_fast_with_a_thousand_titles():
    db.save_ui_settings(UI)
    movies(1000)
    for i in range(500):
        send(f"plex-1-{i}", f"Movie {i}", source="batch")
    home.api_home(since=ago())   # first call loads modules
    t = time.time()
    home.api_home(since=ago())
    took = time.time() - t
    assert took < 0.3, f"{took:.3f}s"


def test_cache_size_never_blocks_and_fills_in():
    d = _harness.Path(_harness.TMP) / "cache" / "x"
    d.mkdir(parents=True, exist_ok=True)
    (d / "a.bin").write_bytes(b"0" * 1000)
    home._size.update(bytes=None, at=0.0, running=False)
    assert home.cache_size() in (None, 1000) or home.cache_size() >= 1000
    for _ in range(50):
        if home.cache_size() is not None:
            break
        time.sleep(0.05)
    assert home.cache_size() >= 1000


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
