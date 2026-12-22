"""Task 2: mediux_follows table and store functions."""
import _harness
from backend import mediux_follow as mf

G, MT, K = "grp-1", "movie", "tmdb:603"


def _f(piece, season=-1, set_id="9", image="img1", item=K, mt=MT):
    mf.follow(G, mt, item, piece, season, set_id, "bob", image, False, "The Matrix")


def test_follow_then_list():
    _f("poster")
    rows = mf.list_for_item(G, MT, K)
    assert len(rows) == 1 and rows[0]["status"] == "following" and rows[0]["creator"] == "bob", rows
    assert mf.followed_set_ids() == {"9"}
    assert len(mf.rows_for_set("9")) == 1


def test_drop_one_piece():  # Review Focus 4
    _f("poster"); _f("logo")
    assert mf.drop(G, MT, K, "logo") == 1
    st = {r["piece"]: r for r in mf.list_for_item(G, MT, K)}
    assert st["poster"]["status"] == "following"
    assert st["logo"]["status"] == "dropped" and st["logo"]["status_reason"] == "Changed by hand"


def test_drop_all_seasons():
    for s in (-1, 1, 2):
        _f("poster", s, item="tvdb:1", mt="tv")
    assert mf.drop(G, "tv", "tvdb:1", "poster", None) == 3
    assert mf.drop(G, "tv", "tvdb:1", "poster", None) == 0  # already dropped
    for s in (-1, 1, 2):
        _f("poster", s, item="tvdb:2", mt="tv")
    assert mf.drop(G, "tv", "tvdb:2", "poster", 1) == 1
    left = [r for r in mf.list_for_item(G, "tv", "tvdb:2") if r["status"] == "following"]
    assert sorted(r["season_index"] for r in left) == [-1, 2]


def test_refollow_resets_status():
    _f("poster")
    mf.drop(G, MT, K, "poster")
    assert mf.followed_set_ids() == set()
    _f("poster", set_id="10", image="img2")
    r = mf.list_for_item(G, MT, K)[0]
    assert r["status"] == "following" and r["status_reason"] is None and r["set_id"] == "10" and r["image_id"] == "img2"
    assert mf.followed_set_ids() == {"10"} and mf.rows_for_set("9") == []


def test_bad_piece_rejected():
    try:
        _f("banner")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    _harness.run([test_follow_then_list, test_drop_one_piece, test_drop_all_seasons,
                  test_refollow_resets_status, test_bad_piece_rejected])
