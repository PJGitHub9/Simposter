"""v2.1.17: on a Jellyfin-only setup the library page's label lookup
(/api/movies/labels/bulk) sent every movie to Plex, and each failed with
"Invalid URL '/library/metadata/...': No scheme supplied". Jellyfin/Emby items
now get no Plex call, Plex items use the stored labels when no Plex is set up,
and any other Plex call with no Plex address fails with "Plex isn't set up".
The overlay log's Data line now says what Seerr matched."""
import _harness

from backend import database as db, overlay_engine
from backend.config import settings, plex_session, PlexNotSetUpError
from backend.api import movies

JF = "jellyfin-facca569"


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


def test_plex_call_without_plex_says_so():
    try:
        plex_session.get("/library/metadata/1", timeout=1)
    except PlexNotSetUpError as e:
        assert "Plex isn't set up" in str(e)
    else:
        raise AssertionError("expected PlexNotSetUpError")


def test_bulk_labels_never_ask_plex_for_jellyfin_items():
    p = _Patch()
    try:
        p.set(settings, "PLEX_URL", "")
        db.upsert_media_server_movies(JF, "lib1", [
            {"rating_key": "aa" * 16, "title": "Remain Calm", "year": 2026, "added_at": None, "tmdb_id": None,
             "tvdb_id": None},
        ])
        db.bulk_refresh_cache([
            {"rating_key": "101", "title": "Plex movie", "year": 2020, "added_at": None, "labels": ["Overlay"]},
        ], library_id="plexlib")

        def no_plex(*a, **k):
            raise AssertionError("no Plex call expected")
        p.set(movies.plex_session, "get", no_plex)
        out = movies.api_movie_labels_bulk(["aa" * 16, "101"])
    finally:
        p.undo()
    assert out == {"labels": {"aa" * 16: [], "101": ["Overlay"]}}, out


def test_data_line_says_what_seerr_matched():
    el = [{"type": "custom_image", "image_source": "seerr_avatar"}]
    hit = overlay_engine.data_summary({"requested_by": ["Sam"], "_requester_avatar": "/a"}, el)
    no_pic = overlay_engine.data_summary({"requested_by": ["Sam"]}, el)
    miss = overlay_engine.data_summary({"_notes": {"requested_by": "no Seerr request for this title (looked up by TMDb 1)"}}, el)
    assert "Seerr: requested by Sam" in hit and "no picture" not in hit, hit
    assert "(no picture in Seerr)" in no_pic, no_pic
    assert "Seerr: no Seerr request for this title (looked up by TMDb 1)" in miss, miss


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
