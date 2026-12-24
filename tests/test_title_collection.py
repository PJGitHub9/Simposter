"""v1.9.15: the title window names the collection a movie belongs to and links
it on MediUX (same id as TMDb). TMDb's belongs_to_collection first; when TMDb
can't be read, MediUX's own movie page; neither gives null."""
import _harness
from backend import tmdb_render, mediux_client
from backend.api import mediux_follow as api

RAW = {}
MED = {"enabled": True, "lookup": None, "movie": {}}


def _raw(mt, tid):
    v = RAW.get(tid)
    if isinstance(v, Exception):
        raise v
    return v


tmdb_render._tmdb_raw = _raw
mediux_client.is_enabled = lambda: MED["enabled"]
mediux_client._lookup = lambda fam, tid: MED["lookup"]
mediux_client._json = lambda path: MED["movie"]


def test_tmdb_collection():
    RAW[1726] = {"belongs_to_collection": {"id": 131292, "name": "Iron Man Collection"}}
    got = api.api_title_collection(1726)["collection"]
    assert got == {"tmdb_id": 131292, "title": "Iron Man Collection",
                   "url": "https://mediux.io/collections/131292-iron-man-collection"}, got


def test_no_collection():
    RAW[550] = {"belongs_to_collection": None}
    assert api.api_title_collection(550) == {"collection": None}


def test_mediux_fallback_when_tmdb_fails():
    RAW[603] = RuntimeError("no key")
    MED.update(enabled=True, lookup=77, movie={"collection": {"id": 2344, "title": "The Matrix Collection"}})
    got = api.api_title_collection(603)["collection"]
    assert got["tmdb_id"] == 2344 and got["url"].endswith("/2344-the-matrix-collection"), got


def test_fallback_off_when_mediux_disabled():
    RAW[604] = RuntimeError("no key")
    MED.update(enabled=False, lookup=77, movie={"collection": {"id": 1}})
    assert api.api_title_collection(604) == {"collection": None}


def test_fallback_movie_not_on_mediux():
    RAW[605] = RuntimeError("no key")
    MED.update(enabled=True, lookup=None, movie={"collection": {"id": 1}})
    assert api.api_title_collection(605) == {"collection": None}


if __name__ == "__main__":
    _harness.run([test_tmdb_collection, test_no_collection, test_mediux_fallback_when_tmdb_fails,
                  test_fallback_off_when_mediux_disabled, test_fallback_movie_not_on_mediux])
