"""v2.1.15: a Jellyfin-only setup with no TMDb key failed Batch Edit on a movie
Jellyfin knows only by IMDb id ("No TMDb ID found."), and logged "TMDb request
failed" as an ERROR on every preview. Now:
- ProviderIds are read without regard to case, and the IMDb id is kept;
- with no cached TMDb id the item's own server is asked again, and an IMDb-only
  movie is matched on TMDb when a key is set (scan and batch);
- with no TMDb id or no key, batch draws on the media server's own poster;
- no key is said once at info level, not an ERROR per lookup."""
import io
import logging

import _harness
from PIL import Image

from backend import database as db, item_ids, tmdb_client
from backend.config import settings
from backend.media_server import jellyfin_client
from backend.media_server.base import MediaItemMetadata

SERVER = "jellyfin-934b0b87"
RK = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


class _Client:
    def __init__(self, meta):
        self.meta = meta
        self.calls = 0

    def get_item_metadata(self, item_id):
        self.calls += 1
        return self.meta


def _cache_movie(tmdb_id=None):
    db.upsert_media_server_movies(SERVER, "lib1", [
        {"rating_key": RK, "title": "Remain Calm", "year": 2026, "added_at": None, "tmdb_id": tmdb_id, "tvdb_id": None},
    ])
    item_ids.forget_misses()


def _png(color):
    buf = io.BytesIO()
    Image.new("RGB", (20, 30), color).save(buf, "PNG")
    return buf.getvalue()


def test_provider_ids_ignore_case_and_blanks():
    ids = {"tmdb": "603", "IMDB": "tt0133093", "Tvdb": ""}
    assert jellyfin_client.provider_id(ids, "Tmdb") == "603"
    assert jellyfin_client.provider_id(ids, "Imdb") == "tt0133093"
    assert jellyfin_client.provider_id(ids, "Tvdb") is None
    assert jellyfin_client.provider_id(None, "Tmdb") is None


def test_jellyfin_metadata_keeps_the_imdb_id():
    c = jellyfin_client.JellyfinClient(SERVER, "http://jf:8096", "k")
    c._fetch_items_by_ids = lambda ids, fields=None: [{"Id": RK, "ProviderIds": {"Imdb": "tt31314751"}}]
    meta = c.get_item_metadata(RK)
    assert meta.tmdb_id is None and meta.imdb_id == "tt31314751", meta


def test_cached_id_is_used_without_asking_the_server():
    p = _Patch()
    client = _Client(MediaItemMetadata(tmdb_id="999"))
    try:
        _cache_movie(tmdb_id=603)
        from backend import media_server
        p.set(media_server, "get_client", lambda sid: client)
        assert item_ids.resolve_movie_tmdb_id(RK) == "603"
    finally:
        p.undo()
    assert client.calls == 0


def test_server_is_asked_again_and_the_id_saved():
    p = _Patch()
    client = _Client(MediaItemMetadata(tmdb_id="1234"))
    try:
        _cache_movie()
        from backend import media_server
        p.set(media_server, "get_client", lambda sid: client)
        assert item_ids.resolve_movie_tmdb_id(RK) == "1234"
    finally:
        p.undo()
    assert db.get_ids_for_rating_key(RK)[0] == 1234


def test_imdb_only_without_a_key_says_why():
    p = _Patch()
    client = _Client(MediaItemMetadata(imdb_id="tt31314751"))
    try:
        _cache_movie()
        from backend import media_server
        p.set(media_server, "get_client", lambda sid: client)
        p.set(settings, "TMDB_API_KEY", "")
        p.set(item_ids, "movie_ids_for_imdb", lambda i: (_ for _ in ()).throw(AssertionError("no key: no TMDb call")))
        assert item_ids.resolve_movie_tmdb_id(RK) is None
        why = item_ids.why_no_tmdb_id(RK)
        # A second look within a few minutes doesn't ask the server again.
        assert item_ids.resolve_movie_tmdb_id(RK) is None
    finally:
        p.undo()
    assert why.startswith("no TMDb id in") and "only IMDb id tt31314751" in why and "no TMDb key is set" in why, why
    assert client.calls == 1


def test_imdb_only_with_a_key_is_matched_on_tmdb():
    p = _Patch()
    client = _Client(MediaItemMetadata(imdb_id="tt31314751"))
    try:
        _cache_movie()
        from backend import media_server
        p.set(media_server, "get_client", lambda sid: client)
        p.set(settings, "TMDB_API_KEY", "x")
        p.set(item_ids, "movie_ids_for_imdb", lambda i: [777] if i == "tt31314751" else [])
        assert item_ids.resolve_movie_tmdb_id(RK) == "777"
    finally:
        p.undo()
    assert db.get_ids_for_rating_key(RK)[0] == 777


def test_scan_rows_get_tmdb_from_imdb_only_with_a_key():
    p = _Patch()
    try:
        p.set(item_ids, "movie_ids_for_imdb", lambda i: [777])
        rows = [{"tmdb_id": None, "imdb_id": "tt1"}, {"tmdb_id": "5", "imdb_id": "tt2"}, {"tmdb_id": None}]
        p.set(settings, "TMDB_API_KEY", "")
        assert item_ids.fill_movie_tmdb_from_imdb(rows) == 0 and rows[0]["tmdb_id"] is None
        p.set(settings, "TMDB_API_KEY", "x")
        assert item_ids.fill_movie_tmdb_from_imdb(rows) == 1
    finally:
        p.undo()
    assert [r["tmdb_id"] for r in rows] == ["777", "5", None]


def test_no_key_is_said_once_and_not_as_an_error():
    p = _Patch()
    seen = []

    class _H(logging.Handler):
        def emit(self, record):
            seen.append((record.levelno, record.getMessage()))
    h = _H(level=logging.DEBUG)
    lg = logging.getLogger("simposter")
    old_level = lg.level
    lg.addHandler(h)
    lg.setLevel(logging.DEBUG)
    try:
        p.set(settings, "TMDB_API_KEY", "")
        p.set(tmdb_client, "_no_key_logged", False)
        for _ in range(3):
            try:
                tmdb_client._tmdb_get("/movie/1", {})
            except tmdb_client.TMDBError:
                pass
    finally:
        lg.removeHandler(h)
        lg.setLevel(old_level)
        p.undo()
    tmdb_lines = [s for s in seen if "[TMDB]" in s[1]]
    assert not [s for s in tmdb_lines if s[0] >= logging.WARNING], tmdb_lines
    assert sum(1 for s in tmdb_lines if s[0] == logging.INFO and "No TMDb key set" in s[1]) == 1, tmdb_lines


def test_batch_uses_the_server_poster_without_tmdb():
    from backend import overlay_only, rendering
    from backend.api import batch_movie, media_server_send
    from backend.schemas import MovieBatchRequest
    p = _Patch()
    client = _Client(MediaItemMetadata(imdb_id="tt31314751"))
    drawn = {}
    synced = {}
    base = _png("red")
    try:
        _cache_movie()
        from backend import media_server
        p.set(media_server, "get_client", lambda sid: client)
        p.set(settings, "TMDB_API_KEY", "")
        p.set(batch_movie, "get_movie_details", lambda t: (_ for _ in ()).throw(AssertionError("no TMDb call")))
        p.set(overlay_only, "resolve_base", lambda sid, rk, season, is_tv, **k: (base, "the server's poster"))

        def fake_render(template_id, preset_id, poster_url, logo_url, options, use_cache=True):
            drawn.update(poster_url=poster_url, logo_url=logo_url, title=options.get("movie_title"))
            return rendering._download_image(poster_url)
        p.set(batch_movie, "render_with_overlay_cache", fake_render)

        def fake_sync(**k):
            synced.update(k)
            return [{"server_id": SERVER, "item_id": RK}]
        p.set(media_server_send, "sync_render_to_linked_servers", fake_sync)
        req = MovieBatchRequest(rating_keys=[RK], template_id="uniformlogo", preset_id="p", options={},
                                send_to_plex=False, library_id="lib1", targets=[SERVER])
        r = batch_movie._process_single_movie(0, RK, req, {}, "all", "first", "first", "", "en", {})
    finally:
        p.undo()
    assert r["status"] != "error", r
    assert drawn["poster_url"].startswith("/api/render-source/") and drawn["logo_url"] is None, drawn
    assert drawn["title"] == "Remain Calm", drawn
    assert rendering._read_own_cached_poster(drawn["poster_url"]) == base
    assert rendering.is_own_image_path(drawn["poster_url"])
    assert synced.get("known_item_ids") == {SERVER: RK}, synced


def test_render_source_is_kept_by_content():
    from backend import rendering
    a = rendering.store_render_source(_png("blue"))
    b = rendering.store_render_source(_png("blue"))
    c = rendering.store_render_source(_png("green"))
    assert a == b != c
    assert rendering._read_own_cached_poster("/api/render-source/../../etc.jpg") is None


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
