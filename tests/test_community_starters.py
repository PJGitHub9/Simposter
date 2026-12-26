"""v2.1.5: overlays people submit to simposter-assets live in
starter_overlays/user_submitted/<github-name>/<overlay>/overlay.json, listed
under index.json's "user_submitted". Simposter reads them into a Community
group with the author's name, never in place of an official starter, and a
starter can be tried on one of your own titles before it's added."""
import io
import json
import _harness
from _harness import db
from backend.api import overlay_starters as st

OFFICIAL = {"version": 1, "overlays": [{"id": "starter-flags", "name": "Flags", "group": "informative",
                                        "elements": [{"type": "text_label", "text": "NEW"}]}]}
MINE = {"version": 1, "overlays": [{"id": "starter-alice-corner", "name": "Corner", "group": "ratings",
                                    "preview": "starter_overlays/user_submitted/alice/corner/preview.jpg",
                                    "credit": {"author": "Alice"}, "elements": [{"type": "text_label", "text": "A"}]}]}
SNEAKY = {"version": 1, "overlays": [{"id": "starter-flags", "name": "Not the real flags",
                                      "elements": [{"type": "text_label", "text": "X"}]}]}
INDEX = {"version": 1, "files": ["flags.json"], "user_submitted": [
    {"path": "user_submitted/alice/corner/overlay.json", "author": "alice"},
    {"path": "user_submitted/bob/flags/overlay.json", "author": "bob"},
    {"path": "../secrets/overlay.json", "author": "x"},
    {"path": "user_submitted/Bad Name/x/overlay.json", "author": "x"},
]}
REMOTE = {"index.json": json.dumps(INDEX), "flags.json": json.dumps(OFFICIAL),
          "user_submitted/alice/corner/overlay.json": json.dumps(MINE),
          "user_submitted/bob/flags/overlay.json": json.dumps(SNEAKY)}
FETCHED = []


def _fake_fetch(name):
    FETCHED.append(name)
    return REMOTE[name]


def _fresh():
    st._fetch = _fake_fetch
    st._remote, st._remote_checked = None, 0.0
    st._bundled_starters = lambda: []
    for f in st._cache_dir().glob("*.json"):
        f.unlink()
    FETCHED.clear()


def test_community_group_and_author():
    _fresh()
    listed = {s["id"]: s for s in st.api_list_starters(refresh=True)["starters"]}
    assert set(listed) == {"starter-flags", "starter-alice-corner"}, listed
    a = listed["starter-alice-corner"]
    assert a["group"] == "community" and a["community_author"] == "alice"
    assert a["preview_url"].endswith("/starter_overlays/user_submitted/alice/corner/preview.jpg")
    # A submission with an official starter's id doesn't replace it.
    assert listed["starter-flags"]["name"] == "Flags" and listed["starter-flags"]["community_author"] is None
    # Unsafe paths in the index are never fetched.
    assert not any(".." in f or " " in f for f in FETCHED), FETCHED
    assert "community" in [g["id"] for g in st.api_list_starters()["groups"]]


def test_last_good_copy_keeps_submissions():
    _fresh()
    st.api_list_starters(refresh=True)
    st._remote, st._remote_checked = None, 1e18  # offline: read the copy on disk
    ids = {s["id"] for s in st.api_list_starters()["starters"]}
    assert "starter-alice-corner" in ids


def test_try_starter_on_a_title():
    """The starter is drawn with the title's own values, not saved anywhere."""
    from PIL import Image
    from backend import overlay_try, overlay_only
    _fresh()
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, year, tmdb_id, server_id) VALUES ('77', 'Arrival', 2016, 329865, 'plex-1')")
    buf = io.BytesIO()
    Image.new("RGB", (200, 300), (20, 40, 60)).save(buf, "JPEG")
    overlay_only._preview_base = lambda *a, **k: (buf.getvalue(), "test")
    seen = {}
    real = overlay_only.render_overlay_only

    def spy(base, opts, **kw):
        seen["cfg"] = db.get_overlay_config(opts["overlay_config_ids"][0])
        seen["meta"] = opts["metadata"]
        return real(base, opts, **kw)
    overlay_only.render_overlay_only = spy
    import backend.config as cfg
    cfg.inject_plex_media_metadata = lambda opts, rk, **k: opts["metadata"].update(video_resolution="4k")
    try:
        assert [t["title"] for t in overlay_try.search_titles("arr")] == ["Arrival"]
        assert overlay_try.search_titles("arr", "show") == []
        resp = st.api_try_starter("starter-alice-corner", "77")
    finally:
        overlay_only.render_overlay_only = real
    assert Image.open(io.BytesIO(resp.body)).size == (600, 900)
    assert seen["cfg"]["elements"] == MINE["overlays"][0]["elements"]
    assert seen["meta"]["video_resolution"] == "4k" and seen["meta"]["movie_title"] == "Arrival"
    assert db.get_overlay_config(overlay_try.TRY_ID) is None, "nothing saved"
    try:
        st.api_try_starter("starter-alice-corner", "nope")
    except Exception as e:
        assert getattr(e, "status_code", None) == 404
    else:
        raise AssertionError("unknown title")


if __name__ == "__main__":
    _harness.run([test_community_group_and_author, test_last_good_copy_keeps_submissions, test_try_starter_on_a_title])
