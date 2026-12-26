"""v2.1.1-beta.15: an episode's own values for title cards (item_facts.episode_facts)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CONFIG_DIR", tempfile.mkdtemp())


def test_episode_flag():
    from backend.item_facts import episode_flag
    assert episode_flag(1, 1, "standard") == "Series premiere"
    assert episode_flag(3, 1, "standard") == "Season premiere"
    assert episode_flag(2, 5, "mid_season", last_episode=10) == "Mid-season finale"
    assert episode_flag(2, 10, "finale", last_episode=10, last_season=3) == "Season finale"
    assert episode_flag(4, 10, "finale", last_episode=10, last_season=4, show_ended=True) == "Series finale"
    assert episode_flag(2, 4, "standard", last_episode=10) == ""


def test_episode_flag_edges():
    """v2.1.2: specials, odd season numbers and seasons TMDb hasn't typed."""
    from backend.item_facts import episode_flag
    # Specials never get a flag (was "Season premiere" for S00E01).
    assert episode_flag(0, 1, "standard") == ""
    assert episode_flag(0, 5, "finale", last_episode=5, show_ended=True) == ""
    # A show whose first season is 2019 (year-numbered seasons): its first episode is the series premiere.
    assert episode_flag(2019, 1, "standard", first_season=2019, last_season=2024) == "Series premiere"
    assert episode_flag(2020, 1, "standard", first_season=2019, last_season=2024) == "Season premiere"
    # A season that starts at episode 0 or 2 on TMDb: its first listed episode is the premiere.
    assert episode_flag(2, 2, "standard", first_episode=2, last_episode=9) == "Season premiere"
    # The first episode wins over a finale mark (a one-episode season, or a new season with one episode listed).
    assert episode_flag(1, 1, "finale", last_episode=1, last_season=1) == "Series premiere"
    # Last listed episode of the season still airing (TMDb not marked): not a finale, more may be added.
    assert episode_flag(5, 3, "standard", last_episode=3, last_season=5) == ""
    # ...but once a later season exists, the season is over: its last episode was the finale.
    assert episode_flag(4, 13, "standard", last_episode=13, last_season=5) == "Season finale"
    # An ended show's last episode with no type is its series finale; an older season's is a season finale.
    assert episode_flag(6, 10, "standard", last_episode=10, last_season=6, show_ended=True) == "Series finale"
    assert episode_flag(5, 10, None, last_episode=10, last_season=6, show_ended=True) == "Season finale"
    # TMDb's finale mark on an ended show's earlier season is a season finale.
    assert episode_flag(3, 9, "finale", last_episode=9, last_season=6, show_ended=True) == "Season finale"
    # A mid-season finale is never called a premiere or a season finale.
    assert episode_flag(5, 8, "mid_season", last_episode=16, last_season=5, show_ended=True) == "Mid-season finale"


def _season(eps, status="Returning Series", first=1, last=1):
    return {"episodes": [{"n": n, "air_date": a, "type": t, "vote": None, "votes": 0} for n, a, t in eps],
            "status": status, "seasons": last, "first_season": first, "last_season": last}


def test_episode_facts_shows():
    """Seasons shaped like TMDb's answers for real shows."""
    from backend import item_facts as f
    shows = {
        # A new show, first season on air: three episodes listed, none marked.
        (1, 1): _season([(1, "2026-12-25", "standard"), (2, "2027-01-01", "standard"), (3, "2027-01-08", "standard")]),
        # Breaking Bad-like: ended, last season split in two halves.
        (2, 5): _season([(n, "2013-08-11", "mid_season" if n == 8 else "finale" if n == 16 else "standard")
                         for n in range(1, 17)], status="Ended", last=5),
        (2, 3): _season([(n, "2010-06-13", "finale" if n == 13 else "standard") for n in range(1, 14)], status="Ended", last=5),
        # A long-running show, old season with no types and a newer season after it.
        (3, 7): _season([(n, "2016-05-01", "standard") for n in range(1, 23)], last=9),
        # Specials.
        (3, 0): _season([(n, "2016-12-24", "standard") for n in range(1, 4)], last=9),
    }
    f._tmdb_season = lambda tmdb_id, season: (shows[(tmdb_id, season)], "")
    flag = lambda tmdb, s, e: f.episode_facts({"season_number": s, "episode": e}, tmdb, {})[0].get("episode_flag", "")
    assert flag(1, 1, 1) == "Series premiere"
    assert flag(1, 1, 2) == ""
    assert flag(1, 1, 3) == "", "a season still on air has no finale yet"
    assert flag(2, 5, 1) == "Season premiere"
    assert flag(2, 5, 8) == "Mid-season finale"
    assert flag(2, 5, 16) == "Series finale"
    assert flag(2, 3, 13) == "Season finale"
    assert flag(3, 7, 1) == "Season premiere"
    assert flag(3, 7, 22) == "Season finale", "a later season exists, so this season is over"
    assert flag(3, 7, 10) == ""
    assert flag(3, 0, 1) == "", "specials get no flag"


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
    tests = (test_episode_flag, test_episode_flag_edges, test_episode_facts_shows,
             test_episode_facts_server_first_then_tmdb, test_episode_keys_are_facts)
    for t in tests:
        t()
    print(f"{len(tests)}/{len(tests)} passed")
