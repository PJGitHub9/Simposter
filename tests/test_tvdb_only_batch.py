"""v2.1.12: a show its media server knows only by TVDB id (Harry Potter (2026)
on Jellyfin) failed Batch Edit with "No TMDB ID found for TV show", while the
preview worked from TVDB. Batch now asks TMDb which show the TVDB id is, and
when TMDb has none it makes the posters from TVDB/Fanart art only. The
select-poster endpoint does the same instead of a 404, and a TVDB-only show
still syncs to linked servers (they match shows by TVDB id)."""
import _harness
from backend import database as db, tmdb_client, tvdb_client, mediux_client
from backend.config import settings
from backend.api import batch_tv, tv_shows, media_server_send
from backend.schemas import TVShowBatchRequest

RK = "d29da206e72952d5cdc056a0f43c8de6"
TVDB = 433637
POSTER = {"url": "https://artworks.thetvdb.com/p1.jpg", "has_text": False, "language": None}
LOGO = {"url": "https://artworks.thetvdb.com/logo.png", "language": "en", "has_text": True}
SEASON_POSTER = {"url": "https://artworks.thetvdb.com/s1.jpg", "has_text": False, "language": None}


class _Patch:
    """Set attributes for one test and put them back afterwards."""

    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


def _no_tmdb(*a, **k):
    raise AssertionError("TMDb/MediUX must not be asked for a show with no TMDb id")


def _jellyfin_show_with_tvdb_only(p: _Patch, tmdb_match=None):
    p.set(db, "get_server_id_for_rating_key", lambda rk: "jellyfin-934b0b87")
    p.set(db, "get_ids_for_rating_key", lambda rk: (None, TVDB))
    p.set(db, "get_title_for_rating_key", lambda rk: ("Harry Potter", 2026))
    p.set(tmdb_client, "find_tmdb_tv_id_by_tvdb", lambda tvdb_id: tmdb_match)
    p.set(settings, "TVDB_API_KEY", "x")
    p.set(settings, "FANART_API_KEY", "")
    p.set(tvdb_client, "get_series_images", lambda tvdb_id: {"posters": [POSTER], "logos": [LOGO]})
    p.set(tvdb_client, "get_season_images", lambda tvdb_id, s: {"posters": [SEASON_POSTER]})


def _req(include_seasons=False):
    return TVShowBatchRequest(rating_keys=[RK], template_id="uniformlogo", preset_id="seasons",
                              options={}, send_to_plex=True, library_id="4514ec850e5ad0c47b58444e17b6346c",
                              include_seasons=include_seasons, targets=["jellyfin-934b0b87"])


def _run(req, season_filter="all"):
    return batch_tv._process_single_tv_show(0, RK, req, {}, "all", "first", "first", "", "en", {},
                                            season_poster_filter=season_filter)


def test_tvdb_id_is_matched_to_tmdb_first():
    p = _Patch()
    seen = {}
    try:
        _jellyfin_show_with_tvdb_only(p, tmdb_match=224372)
        p.set(batch_tv, "get_tv_show_details", lambda tmdb_id: {"name": "Harry Potter", "first_air_date": "2026-12-25"})

        def fake_series(rating_key, tmdb_id, tvdb_id, show_details, *a, **k):
            seen.update(tmdb_id=tmdb_id, tvdb_id=tvdb_id, name=show_details["name"])
            return {"rating_key": rating_key, "status": "ok"}
        p.set(batch_tv, "_render_tv_series_poster", fake_series)
        r = _run(_req())
    finally:
        p.undo()
    assert r["status"] == "ok", r
    assert seen == {"tmdb_id": 224372, "tvdb_id": TVDB, "name": "Harry Potter"}, seen


def test_no_tmdb_match_uses_tvdb_art_for_the_show_poster():
    p = _Patch()
    sent = {}
    try:
        _jellyfin_show_with_tvdb_only(p, tmdb_match=None)
        p.set(batch_tv, "get_tv_show_details", _no_tmdb)
        from backend import tmdb_render
        p.set(tmdb_render, "get_images_for_tv_show", _no_tmdb)
        p.set(tmdb_client, "get_images_for_tv_show", _no_tmdb)
        p.set(mediux_client, "get_show_sets", _no_tmdb)

        def fake_render(rating_key, poster_url, logo_url, opts, tpl, preset, title, year, req, **k):
            sent.update(poster=poster_url, logo=logo_url, title=title, year=year,
                        tmdb_id=k.get("tmdb_id"), tvdb_id=k.get("tvdb_id"))
            return {"rating_key": rating_key, "status": "ok"}
        p.set(batch_tv, "_render_and_save_poster", fake_render)
        r = _run(_req())
    finally:
        p.undo()
    assert r["status"] == "ok", r
    assert sent["poster"] == POSTER["url"] and sent["logo"] == LOGO["url"], sent
    assert sent["title"] == "Harry Potter" and sent["year"] == "2026", sent
    assert sent["tmdb_id"] is None and sent["tvdb_id"] == TVDB, sent


def test_no_tmdb_match_makes_textless_season_posters_from_tvdb():
    p = _Patch()
    sent = []
    try:
        _jellyfin_show_with_tvdb_only(p, tmdb_match=None)
        p.set(batch_tv, "get_tv_show_details", _no_tmdb)
        from backend import tmdb_render
        p.set(tmdb_render, "get_images_for_tv_show", _no_tmdb)
        p.set(tmdb_client, "get_images_for_tv_show", _no_tmdb)
        p.set(tmdb_client, "get_tv_season_images", _no_tmdb)
        p.set(mediux_client, "get_show_sets", _no_tmdb)
        p.set(batch_tv, "_list_show_seasons",
              lambda rk, sid: [{"index": 1, "key": "season-1", "title": "Season 1"}])

        def fake_render(rating_key, poster_url, logo_url, *a, **k):
            sent.append((rating_key, poster_url, k.get("season_index")))
            return {"rating_key": rating_key, "status": "ok"}
        p.set(batch_tv, "_render_and_save_poster", fake_render)
        r = _run(_req(include_seasons=True), season_filter="textless")
    finally:
        p.undo()
    assert r["status"] == "ok", r
    assert (RK, POSTER["url"], None) in sent, sent
    assert ("season-1", SEASON_POSTER["url"], 1) in sent, sent
    assert not [x for x in r["results"] if x.get("status") == "error"], r


def test_no_ids_at_all_says_what_to_do():
    p = _Patch()
    try:
        p.set(db, "get_server_id_for_rating_key", lambda rk: "jellyfin-934b0b87")
        p.set(db, "get_ids_for_rating_key", lambda rk: (None, None))
        r = _run(_req())
    finally:
        p.undo()
    assert r["status"] == "error", r
    assert "No TMDb or TVDB id" in r["error"] and "scan the library" in r["error"], r


def test_select_poster_uses_tvdb_instead_of_404():
    p = _Patch()
    try:
        _jellyfin_show_with_tvdb_only(p, tmdb_match=None)
        p.set(tv_shows, "get_tv_show_details", _no_tmdb)
        p.set(tmdb_client, "get_images_for_tv_show", _no_tmdb)
        p.set(mediux_client, "get_show_sets", _no_tmdb)
        r = tv_shows.api_tv_show_select_poster(RK, poster_filter="textless")
    finally:
        p.undo()
    assert r["url"] == POSTER["url"], r


def test_tvdb_only_show_still_syncs_to_a_linked_server():
    p = _Patch()
    asked = []

    class FakeClient:
        def find_item_by_external_id(self, tmdb_id, tvdb_id, media_type, library_id=None):
            asked.append((tmdb_id, tvdb_id, media_type))
            return None
    try:
        p.set(media_server_send, "get_client", lambda sid: FakeClient())
        report = []
        out = media_server_send.sync_render_to_linked_servers(
            tmdb_id=None, media_type="tv", library_id="7", target_ids=["plex-1"],
            poster_bytes=b"x", poster_content_type="image/jpeg", title_hint="Harry Potter",
            tvdb_id=TVDB, source_server_id="plex-1", report=report)
    finally:
        p.undo()
    assert out == [] and asked == [(None, TVDB, "tv")], (out, asked)
    assert "no TMDb id" not in str(report), report


if __name__ == "__main__":
    _harness.run([
        test_tvdb_id_is_matched_to_tmdb_first,
        test_no_tmdb_match_uses_tvdb_art_for_the_show_poster,
        test_no_tmdb_match_makes_textless_season_posters_from_tvdb,
        test_no_ids_at_all_says_what_to_do,
        test_select_poster_uses_tvdb_instead_of_404,
        test_tvdb_only_show_still_syncs_to_a_linked_server,
    ])
