"""v2.1.1-beta.15: an episode's own values for title cards (item_facts.episode_facts)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CONFIG_DIR", tempfile.mkdtemp())


def test_episode_flag():
    from backend.item_facts import episode_flag
    assert episode_flag(1, 1, "standard", False, False, False) == "Series premiere"
    assert episode_flag(3, 1, "standard", False, False, False) == "Season premiere"
    assert episode_flag(2, 5, "mid_season", False, False, False) == "Mid-season finale"
    assert episode_flag(2, 10, "finale", True, False, False) == "Season finale"
    assert episode_flag(4, 10, "finale", True, True, True) == "Series finale"
    assert episode_flag(2, 4, "standard", False, False, False) == ""


def test_episode_facts_server_first_then_tmdb():
    from backend import item_facts as f
    import datetime as dt
    aired = (dt.date.today() - dt.timedelta(days=3)).isoformat()
    f._tmdb_season = lambda tmdb_id, season: ({"episodes": [
        {"n": 1, "air_date": "2026-01-01", "type": "standard", "vote": 7.0, "votes": 10},
        {"n": 8, "air_date": aired, "type": "finale", "vote": 8.6, "votes": 40}], "status": "Returning Series", "seasons": 2}, "")
    out, why = f.episode_facts({"season_number": 2, "episode": 8}, 123, {})
    assert why == ""
    assert out["episode_rating"] == 8.6 and out["episode_rating_source"] == "TMDb"
    assert out["air_date"] == aired and out["days_since_air"] == 3
    assert out["episode_flag"] == "Season finale"
    out, _ = f.episode_facts({"season_number": 2, "episode": 8}, 123, {"imdb_rating": 9.04})
    assert out["episode_rating"] == 9.0 and out["episode_rating_source"] == "IMDb", "the server's score wins"
    out, why = f.episode_facts({}, 123, {})
    assert why == "not an episode"


def test_episode_keys_are_facts():
    from backend.item_facts import ALL_KEYS
    assert {"episode_rating", "days_since_air", "episode_flag", "air_date"} <= ALL_KEYS


if __name__ == "__main__":
    for t in (test_episode_flag, test_episode_facts_server_first_then_tmdb, test_episode_keys_are_facts):
        t()
    print("3/3 passed")
