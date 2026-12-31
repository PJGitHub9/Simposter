"""v2.1.13: a show its media server knows only by TVDB id gets its TMDb id from
TMDb when a library scan (Jellyfin/Emby or Plex), a media server webhook or a
batch/preview/poster pick stores or reads it. Title cards, MediUX (import,
follow, MediUX first) and copying a sent poster to another server's copy all
look a show up by its TMDb id from the cache, so they now find it."""
import _harness
from backend import database as db, tmdb_client, cache, tvdb_match
from backend.config import settings
from backend.media_server.base import MediaItem

TVDB = 433637
TMDB = 224372


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


def _tmdb_knows(p, mapping):
    asked = []

    def find(tvdb_id):
        asked.append(int(tvdb_id))
        return mapping.get(int(tvdb_id))
    p.set(settings, "TMDB_API_KEY", "k")
    p.set(tmdb_client, "find_tmdb_tv_id_by_tvdb", find)
    return asked


def test_fill_only_rows_missing_a_tmdb_id():
    p = _Patch()
    try:
        asked = _tmdb_knows(p, {TVDB: TMDB})
        rows = [{"title": "Harry Potter", "tvdb_id": TVDB},
                {"title": "Has both", "tvdb_id": 1, "tmdb_id": 9},
                {"title": "No ids"},
                {"title": "Unknown to TMDb", "tvdb_id": 5}]
        assert tvdb_match.fill_tmdb_from_tvdb(rows) == 1
    finally:
        p.undo()
    assert rows[0]["tmdb_id"] == TMDB and rows[1]["tmdb_id"] == 9
    assert "tmdb_id" not in rows[2] and not rows[3].get("tmdb_id")
    assert asked == [TVDB, 5], asked


def test_no_tmdb_key_asks_nothing():
    p = _Patch()
    try:
        asked = _tmdb_knows(p, {TVDB: TMDB})
        p.set(settings, "TMDB_API_KEY", "")
        rows = [{"title": "Harry Potter", "tvdb_id": TVDB}]
        assert tvdb_match.fill_tmdb_from_tvdb(rows) == 0
    finally:
        p.undo()
    assert asked == [] and not rows[0].get("tmdb_id")


class _FakeJellyfin:
    server_id = "jellyfin-1"

    def list_items(self, library_id, media_type):
        return [MediaItem(id="hp", title="Harry Potter", year=2026, tvdb_id=str(TVDB), library_id=library_id)]


def test_jellyfin_scan_stores_the_tmdb_id():
    from backend.api import media_server
    from backend import poster_mode
    p = _Patch()
    try:
        _tmdb_knows(p, {TVDB: TMDB})
        p.set(media_server, "_fetch_art_and_media_info_for_scan", lambda *a, **k: None)
        p.set(poster_mode, "evaluate_group", lambda *a, **k: None)
        media_server._scan_one_library(_FakeJellyfin(), "jellyfin-1", "lib", "tv")
        ids = db.get_ids_for_rating_key("hp")
    finally:
        p.undo()
    assert ids[0] == TMDB and int(ids[1]) == TVDB, ids


def test_a_later_scan_with_no_tmdb_id_keeps_the_stored_one():
    p = _Patch()
    try:
        _tmdb_knows(p, {})  # TMDb lookup unavailable this time
        db.upsert_media_server_tv_show_single("jellyfin-1", "lib", {"rating_key": "hp", "title": "Harry Potter",
                                                                     "tmdb_id": TMDB, "tvdb_id": TVDB})
        rows = [{"rating_key": "hp", "title": "Harry Potter", "year": 2026, "tvdb_id": TVDB}]
        tvdb_match.fill_tmdb_from_tvdb(rows)
        db.upsert_media_server_tv_shows("jellyfin-1", "lib", rows)
        ids = db.get_ids_for_rating_key("hp")
    finally:
        p.undo()
    assert ids[0] == TMDB, ids


def test_plex_scan_stores_the_tmdb_id():
    p = _Patch()
    try:
        _tmdb_knows(p, {TVDB: TMDB})
        cache.refresh_tv_from_list([{"rating_key": "77", "title": "Harry Potter", "year": 2026,
                                     "tvdb_id": TVDB, "library_id": "2"}])
        ids = db.get_ids_for_rating_key("77")
    finally:
        p.undo()
    assert ids[0] == TMDB, ids


def test_batch_lookup_keeps_the_tmdb_id_for_later():
    from backend.api import tv_shows
    p = _Patch()
    try:
        _tmdb_knows(p, {TVDB: TMDB})
        db.upsert_media_server_tv_show_single("jellyfin-1", "lib", {"rating_key": "hp", "title": "Harry Potter",
                                                                     "tvdb_id": TVDB})
        assert db.get_ids_for_rating_key("hp")[0] is None
        assert tv_shows.tmdb_id_from_tvdb(None, TVDB, "[T]", rating_key="hp") == TMDB
        ids = db.get_ids_for_rating_key("hp")
    finally:
        p.undo()
    assert ids[0] == TMDB, ids


if __name__ == "__main__":
    _harness.run([
        test_fill_only_rows_missing_a_tmdb_id,
        test_no_tmdb_key_asks_nothing,
        test_jellyfin_scan_stores_the_tmdb_id,
        test_a_later_scan_with_no_tmdb_id_keeps_the_stored_one,
        test_plex_scan_stores_the_tmdb_id,
        test_batch_lookup_keeps_the_tmdb_id_for_later,
    ])
