"""Task 1: MediUX set entries carry their image id; old cache rows are stale."""
import _harness
from backend import mediux_client as mc


def test_entry_has_image_id():
    sets = mc._build_sets({"posters": [{"id": "abc123", "extension": "png", "set": {"id": 9},
                                        "creator": {"username": "bob"}}]}, {}, {})
    assert sets[0]["poster"]["image_id"] == "abc123", sets
    assert sets[0]["set_id"] == "9"


def test_season_entry_has_image_id():
    sets = mc._build_sets({}, {2: [{"id": "s2img", "set": {"id": 4}, "creator": {"username": "x"}}]}, {})
    assert sets[0]["season_posters"][2]["image_id"] == "s2img"


def test_old_cache_is_stale():
    old = [{"set_id": "9", "creator": "bob", "poster": {"url": "u", "thumb": "t"}, "backdrop": None,
            "logo": None, "square_art": None, "thumb": None, "season_posters": {}}]
    mc._write_cache("movie", 603, old)
    assert mc._read_cache("movie", 603) is None


def test_old_season_cache_is_stale():
    old = [{"set_id": "9", "creator": "bob", "poster": None, "backdrop": None, "logo": None,
            "square_art": None, "thumb": None, "season_posters": {"1": {"url": "u"}}}]
    mc._write_cache("tv", 1399, old)
    assert mc._read_cache("tv", 1399) is None


def test_new_cache_is_read():
    sets = mc._build_sets({"posters": [{"id": "abc123", "set": {"id": 9}, "creator": {"username": "bob"}}]}, {}, {})
    mc._write_cache("movie", 604, sets)
    got = mc._read_cache("movie", 604)
    assert got and got[0]["poster"]["image_id"] == "abc123"


if __name__ == "__main__":
    _harness.run([test_entry_has_image_id, test_season_entry_has_image_id, test_old_cache_is_stale,
                  test_old_season_cache_is_stale, test_new_cache_is_read])
