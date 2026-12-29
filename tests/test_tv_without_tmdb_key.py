"""A Jellyfin-only setup with no TMDb key: Batch Edit on a show failed with
"TMDB_API_KEY not set" (select-poster, preview and render), where a movie uses
its server's own poster. A show and its seasons now do too."""
import io

import _harness
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from backend import custom_posters, database as db, media_server, overlay_only, rendering, server_art, tmdb_client
from backend.api import batch_tv, preview, tv_shows
from backend.config import settings
from backend.media_server import ImageType
from backend.schemas import TVShowBatchRequest

SERVER = "jellyfin-1"
RK = "623498bb85c922445fb75f69076a7cb6"


def _img(color):
    buf = io.BytesIO()
    Image.new("RGB", (200, 300), color).save(buf, "PNG")
    return buf.getvalue()


POSTERS = {RK: _img("red"), "s1": _img("blue")}   # season 2 has no poster of its own


class _Client:
    def download_image(self, key, image_type):
        return POSTERS.get(key) if image_type == ImageType.POSTER else None

    def list_seasons(self, key):
        return [{"key": "s1", "index": 1, "title": "Season 1"}, {"key": "s2", "index": 2, "title": "Season 2"}]


class _Setup:
    def __enter__(self):
        self.old = []
        custom_posters._tables_ready = False   # each test has a new database
        custom_posters.ensure_tables()
        db.upsert_media_server_tv_shows(SERVER, "tv1", [
            {"rating_key": RK, "title": "Example Show", "year": 2026, "added_at": None, "tmdb_id": 5, "tvdb_id": 6}])
        self.set(media_server, "get_client", lambda sid: _Client())
        for k in ("TMDB_API_KEY", "TVDB_API_KEY", "FANART_API_KEY"):
            self.set(settings, k, "")
        return self

    def set(self, obj, name, value):
        self.old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def __exit__(self, *a):
        for obj, name, value in reversed(self.old):
            setattr(obj, name, value)


def _bytes(url):
    return rendering._read_own_cached_poster(url)


def test_select_poster_gives_the_servers_own():
    app = FastAPI()
    app.include_router(tv_shows.router, prefix="/api")
    with _Setup():
        c = TestClient(app)
        r = c.get(f"/api/tv-show/{RK}/select-poster?poster_filter=textless")
        s1 = c.get(f"/api/tv-show/{RK}/select-poster?poster_filter=textless&season_index=1")
        s2 = c.get(f"/api/tv-show/{RK}/select-poster?poster_filter=textless&season_index=2")
    assert r.status_code == 200 and _bytes(r.json()["url"]) == POSTERS[RK], r.text
    assert _bytes(s1.json()["url"]) == POSTERS["s1"], s1.text
    assert _bytes(s2.json()["url"]) == POSTERS[RK], s2.text       # the show's


def _batch(st, seasons):
    drawn = []

    def fake(rating_key, poster_url, logo_url, opts, *a, **k):
        drawn.append((rating_key, _bytes(poster_url), logo_url, k.get("logo_was_expected"), a[2]))
        return {"rating_key": rating_key, "status": "ok"}
    st.set(batch_tv, "_render_and_save_poster", fake)
    req = TVShowBatchRequest(rating_keys=[RK], template_id="uniformlogo", preset_id="p", options={},
                             send_to_plex=False, library_id="tv1", include_seasons=seasons, targets=[SERVER])
    r = batch_tv._process_single_tv_show(0, RK, req, {}, "textless", "first", "first", "", "en", {})
    return r, drawn


def test_batch_draws_the_show_and_every_season_on_the_servers_posters():
    with _Setup() as st:
        r, drawn = _batch(st, False)
        assert r["status"] == "ok", r
        assert drawn == [(RK, POSTERS[RK], None, False, "Example Show")], drawn
        r, drawn = _batch(st, True)
    assert r["status"] == "ok", r
    assert [(d[0], d[1]) for d in drawn] == [(RK, POSTERS[RK]), ("s1", POSTERS["s1"]), ("s2", POSTERS[RK])], r


def test_a_season_with_no_usable_poster_doesnt_stop_the_others():
    with _Setup() as st:
        st.set(overlay_only, "resolve_base", lambda sid, key, season, is_tv, **k:
               (POSTERS["s1"], "x") if key == "s1" else (None, "waiting"))
        r, drawn = _batch(st, True)
    assert [d[0] for d in drawn] == ["s1"], r
    assert [x["status"] for x in r["results"]] == ["error", "ok", "error"], r


def test_preview_uses_the_seasons_own_poster():
    app = FastAPI()
    app.include_router(preview.router, prefix="/api")
    used = []
    with _Setup() as st:
        st.set(preview, "_media_server_poster_fallback", lambda *a, **k: None)
        real = server_art.show_poster

        def spy(*a):
            out = real(*a)
            used.append(_bytes(out[0]))
            return out
        st.set(server_art, "show_poster", spy)
        c = TestClient(app)
        for bg, season in ((None, None), (f"/api/tv-show/{RK}/poster", None), ("/api/tv-show/s1/poster", 1), (None, 1)):
            r = c.post("/api/preview", json={"template_id": "uniformlogo", "background_url": bg, "logo_url": None,
                                             "options": {"poster_filter": "all"}, "tv_show_rating_key": RK,
                                             "season_index": season})
            assert r.status_code == 200, r.text
    assert used == [POSTERS[RK], POSTERS[RK], POSTERS["s1"], POSTERS["s1"]], len(used)


def test_when_the_servers_poster_is_used():
    with _Setup() as st:
        assert server_art.why_for_show(5, 6) == "no TMDb key set"
        assert server_art.why_for_show(None, 6) == "no TMDb key set"
        assert "scan the library" in server_art.why_for_show(None, None)
        st.set(settings, "TVDB_API_KEY", "x")
        assert server_art.why_for_show(None, 6) is None        # TVDB art, as before
        st.set(settings, "TMDB_API_KEY", "x")
        assert tmdb_client.has_key() and server_art.why_for_show(5, 6) is None


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
