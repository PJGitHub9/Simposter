"""v1.9.20: Batch Edit's "Import from MediUX" mode can follow the user's creator
order (Settings → Artwork sources), fall back to the most popular set or skip, and
leave titles that already follow a set alone. The old creator/popular
behaviour is unchanged."""
import _harness
from fastapi import HTTPException
from backend import mediux_client, mediux_ranking
from backend import mediux_follow as mf
from backend.api import mediux_follow as api

SETS = [
    {"set_id": "a", "creator": "Popular", "popularity": 90, "poster": {"u": 1}},
    {"set_id": "b", "creator": "willtong93", "popularity": 10, "poster": {"u": 1}},
    {"set_id": "c", "creator": "Tallinex", "popularity": 5, "backdrop": {"u": 1}},   # no poster
    {"set_id": "d", "creator": "tallinex", "popularity": 3, "poster": {"u": 1}},
]


def test_pick_ranked_order_pieces_and_fallback():
    assert mf.pick_ranked(SETS, ["tallinex", "willtong93"], ["poster"])["set_id"] == "d"
    assert mf.pick_ranked(SETS, ["tallinex", "willtong93"], ["backdrop"])["set_id"] == "c"
    assert mf.pick_ranked(SETS, ["nobody", "willtong93"], ["poster"])["set_id"] == "b"
    assert mf.pick_ranked(SETS, ["nobody"], ["poster"])["set_id"] == "a"
    assert mf.pick_ranked(SETS, ["nobody"], ["poster"], fallback_popular=False) is None


IMPORTS = []
mf.import_set = lambda sid, lid, mt, tmdb, tvdb, set_id, pieces, wo, **k: (
    IMPORTS.append((tmdb, set_id)) or {"status": "ok", "sent": pieces})
mediux_client.get_movie_sets = lambda tmdb: SETS
mediux_ranking.ranking = lambda: ["tallinex"]
FOLLOWING = {}
mf._following_creator = lambda sid, lid, mt, tmdb: FOLLOWING.get(tmdb)


def test_apply_with_ranking_skip_and_default():
    IMPORTS.clear(); FOLLOWING.clear(); FOLLOWING[2] = "someone"
    titles = [{"tmdb_id": 1, "title": "One"}, {"tmdb_id": 2, "title": "Two"}]
    out = mf.apply_to_titles("plex-1", "1", "movie", titles, ["poster"], source="ranking", skip_following=True)
    assert IMPORTS == [(1, "d")], IMPORTS
    assert out["results"][1]["detail"] == "Already following someone" and out["applied"] == 1
    # No fallback and no ranked creator's set: skipped with a plain reason.
    mediux_ranking.ranking = lambda: ["nobody"]
    IMPORTS.clear()
    out = mf.apply_to_titles("plex-1", "1", "movie", titles[:1], ["poster"], source="ranking", fallback_popular=False)
    assert IMPORTS == [] and out["results"][0]["detail"] == "None of your creators has a set"
    mediux_ranking.ranking = lambda: ["tallinex"]
    # Old call shape: creator, then most popular; followed titles are not skipped.
    IMPORTS.clear()
    mf.apply_to_titles("plex-1", "1", "movie", titles, ["poster"], "willtong93")
    assert IMPORTS == [(1, "b"), (2, "b")]
    IMPORTS.clear()
    mf.apply_to_titles("plex-1", "1", "movie", titles[:1], ["poster"], source="popular")
    assert IMPORTS == [(1, "a")]


def test_api_rejects_unknown_source():
    mediux_client.is_enabled = lambda: True
    req = api.BatchRequest(library_id="1", titles=[{"tmdb_id": 1}], pieces=["poster"], source="random")
    try:
        api.api_batch(req)
        raise AssertionError("accepted")
    except HTTPException as e:
        assert e.status_code == 400


if __name__ == "__main__":
    _harness.run([test_pick_ranked_order_pieces_and_fallback, test_apply_with_ranking_skip_and_default,
                  test_api_rejects_unknown_source])
