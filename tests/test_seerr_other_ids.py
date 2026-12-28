"""v2.1.16: a Jellyfin movie with only an IMDb id (no TMDb id, no TMDb key) got
its poster and Maintainerr overlay, but not its Seerr requester picture:
Simposter matched Seerr requests by TMDb id only. Seerr keeps the title's item
id on the media server (Jellyseerr's jellyfinMediaId, Overseerr's ratingKey)
and its IMDb id, so those match too, and Seerr's TMDb id is saved for the
title (no TMDb key needed)."""
import _harness

from backend import database as db, item_ids, overlay_engine, seerr_client, seerr_data
from backend.config import settings
from backend.media_server.base import MediaItemMetadata

JF = "jellyfin-934b0b87"
RK = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"
REQUEST = {
    "status": 2, "type": "movie", "createdAt": "2026-12-20T10:00:00.000Z",
    "requestedBy": {"displayName": "Sam", "avatar": "/avatarproxy/sam"},
    "media": {"mediaType": "movie", "tmdbId": 1311031, "imdbId": "tt31314751", "status": 5,
              "jellyfinMediaId": "a1b2c3d4-e5f6-a1b2-c3d4-e5f6a1b2c3d4", "ratingKey": "4242"},
}


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


def _seerr(p):
    p.set(seerr_client, "is_configured", lambda: True)
    p.set(seerr_client, "fetch_requests", lambda *a, **k: [REQUEST])
    assert seerr_data.sync(force=True)


def _jellyfin_movie():
    db.upsert_media_server_movies(JF, "lib1", [
        {"rating_key": RK, "title": "Remain Calm", "year": 2026, "added_at": None, "tmdb_id": None, "tvdb_id": None},
    ])
    item_ids.forget_misses()


def test_rows_keep_imdb_and_tagged_item_ids():
    row = seerr_data._rows_from([REQUEST])[0]
    assert row[-2] == "tt31314751", row
    assert row[-1] == f",jf:{RK},plex:4242,", row


def test_jellyfin_item_matches_by_its_own_id():
    p = _Patch()
    try:
        _seerr(p)
        _jellyfin_movie()
        match = seerr_data.lookup(None, None, "movie", item_id=RK)
        assert seerr_data.tmdb_for("movie", item_id=RK) == 1311031
    finally:
        p.undo()
    assert match and match["first"] == "Sam" and match["avatar"] == "/avatarproxy/sam", match


def test_plex_key_never_matches_an_emby_id():
    p = _Patch()
    try:
        _seerr(p)
        # Plex item 4242 matches Seerr's ratingKey; an Emby/Jellyfin item "4242" doesn't.
        db.upsert_media_server_movies("emby-1", "lib2", [
            {"rating_key": "4242", "title": "Other", "year": 2020, "added_at": None, "tmdb_id": None, "tvdb_id": None},
        ])
        assert seerr_data.lookup(None, None, "movie", item_id="4242") is None
    finally:
        p.undo()


def test_imdb_id_matches_too():
    p = _Patch()
    try:
        _seerr(p)
        assert seerr_data.lookup(None, None, "movie", imdb_id="TT31314751")["first"] == "Sam"
        assert seerr_data.lookup(None, None, "show", imdb_id="tt31314751") is None
    finally:
        p.undo()


def test_overlay_context_gets_the_requester_without_a_tmdb_id():
    p = _Patch()
    try:
        _seerr(p)
        _jellyfin_movie()
        ctx = {"rating_key": RK, "media_type": "movie"}
        notes = {}
        overlay_engine._fill_seerr(ctx, notes)
    finally:
        p.undo()
    assert ctx.get("requested_by") == ["Sam"], (ctx, notes)
    assert ctx.get("_requester_avatar") == "/avatarproxy/sam"


def test_tmdb_id_comes_from_seerr_without_a_tmdb_key():
    p = _Patch()
    try:
        _seerr(p)
        _jellyfin_movie()
        from backend import media_server

        class _C:
            def get_item_metadata(self, item_id):
                return MediaItemMetadata(imdb_id="tt31314751")
        p.set(media_server, "get_client", lambda sid: _C())
        p.set(settings, "TMDB_API_KEY", "")
        assert item_ids.resolve_movie_tmdb_id(RK) == "1311031"
    finally:
        p.undo()
    assert db.get_ids_for_rating_key(RK)[0] == 1311031


def test_scan_rows_get_seerr_tmdb_id_without_a_key():
    p = _Patch()
    try:
        _seerr(p)
        _jellyfin_movie()
        p.set(settings, "TMDB_API_KEY", "")
        rows = [{"rating_key": RK, "tmdb_id": None, "imdb_id": "tt31314751"},
                {"rating_key": "zz", "tmdb_id": None, "imdb_id": "tt0000001"}]
        assert item_ids.fill_movie_tmdb_from_imdb(rows) == 1
    finally:
        p.undo()
    assert [r["tmdb_id"] for r in rows] == ["1311031", None]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
