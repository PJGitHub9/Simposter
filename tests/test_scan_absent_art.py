"""v1.9.59: a Plex scan stops asking for logos/backdrops/square art an item
doesn't have, until the item changes (backend/api/movies.py fetch_unless_absent)."""
import _harness
from backend.api import art_cache, movies

REQS = []


class R:
    def __init__(self, status, body=None, content=b""):
        self.status_code, self._body, self.content, self.headers = status, body, content, {"content-type": "image/png"}

    def json(self):
        return self._body


PLEX = {"mode": "none"}


def fake_get(url, headers=None, timeout=None):
    REQS.append(url)
    if PLEX["mode"] == "down":
        raise ConnectionError("Plex is down")
    if url.endswith("/squareArt") or "/squareArt?" in url or url.endswith("/art") or "/art?" in url:
        return R(404)
    if PLEX["mode"] == "has":
        if "/library/metadata/7/" in url and "clearLogo" in url:
            import io
            from PIL import Image
            b = io.BytesIO(); Image.new("RGBA", (20, 10)).save(b, "PNG")
            return R(200, content=b.getvalue())
        return R(200, {"MediaContainer": {"Metadata": [{"Image": [{"type": "clearLogo", "url": "/library/metadata/7/clearLogo/1"}]}]}})
    return R(200, {"MediaContainer": {"Metadata": [{"Image": []}]}})


def setup():
    REQS.clear()
    PLEX["mode"] = "none"
    art_cache.plex_session.get = fake_get


def test_missing_logo_asked_once_until_item_changes():
    setup()
    for _ in range(3):
        assert movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "7", "/library/metadata/7/thumb/100", False) is None
    assert len(REQS) == 1, REQS
    # The item changed in Plex (its poster path carries the update time): asked again.
    movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "7", "/library/metadata/7/thumb/200", False)
    assert len(REQS) == 2, REQS


def test_square_art_needs_both_answers():
    setup()
    for _ in range(3):
        movies.fetch_unless_absent("square_art", movies.fetch_and_cache_square_art, "8", "/t/300", False)
    assert len(REQS) == 2, REQS  # squareArt 404 + metadata, once


def test_force_refresh_always_asks():
    setup()
    movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "9", "/t/1", False)
    movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "9", "/t/1", True)
    assert len(REQS) == 2, REQS


def test_errors_are_not_remembered_as_missing():
    setup()
    PLEX["mode"] = "down"
    for _ in range(3):
        movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "10", "/t/5", False)
    assert len(REQS) == 3, REQS


def test_no_stamp_keeps_old_behaviour():
    setup()
    for _ in range(2):
        movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "11", None, False)
    assert len(REQS) == 2, REQS


def test_found_later_after_change():
    setup()
    movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "7", "/t/a", False)
    PLEX["mode"] = "has"
    p = movies.fetch_unless_absent("logo", movies.fetch_and_cache_logo, "7", "/t/b", False)
    assert p is not None
    from pathlib import Path
    assert not (Path(movies.LOGO_CACHE_DIR) / "7.none").exists()


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
