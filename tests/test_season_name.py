"""v2.2.0-beta.13: {season} is "Season 1" on every poster, and {season name} is
the season's own name. Servers and TMDb are faked."""
import _harness  # noqa: F401  (must be first)

from pathlib import Path
from unittest import mock

from PIL import Image

from backend.templates import universal


def _drawn(text, **options):
    """The text the renderer ends up drawing."""
    seen = []
    with mock.patch.object(universal.logger, "debug", side_effect=lambda msg, *a: seen.append(a[0]) if msg.startswith("[TEXT] Rendering") else None):
        universal._render_text_overlay(Image.new("RGBA", (400, 600)), text, {
            "text_overlay_enabled": True, "text_transform": "none", **options})
    return seen[0]


def test_season_name_is_its_own_variable():
    opts = {"season_text": "Season 1", "season_number": "1", "season_name": "Murder House"}
    assert _drawn("{season}", **opts) == "Season 1"
    assert _drawn("{season name}", **opts) == "Murder House"
    assert _drawn("{season_name}", **opts) == "Murder House"
    assert _drawn("{season number}: {season name}", **opts) == "1: Murder House"


def test_a_season_without_a_name_is_season_1():
    assert _drawn("{season name}", season_text="Season 1", season_number="1") == "Season 1"
    assert _drawn("{season name}", season_text="Season 1", season_number="1", season_name="") == "Season 1"


def test_tmdbs_name_is_used_when_the_server_only_has_a_number():
    from backend import tmdb_client
    opts = {"season_text": "Season 1", "season_number": "1", "season_show_tmdb_id": 5}
    with mock.patch.object(tmdb_client, "get_tv_seasons", return_value=[{"index": 1, "name": "Murder House"}]):
        for plain in ("Season 1", "Series 1", ""):
            assert _drawn("{season name}", season_name=plain, **opts) == "Murder House", plain
        assert _drawn("{season name}", season_name="Part I", **opts) == "Part I"
        assert _drawn("{season}", season_name="Part I", **opts) == "Season 1"
    with mock.patch.object(tmdb_client, "get_tv_seasons", return_value=[{"index": 1, "name": "Season 1"}]):
        assert _drawn("{season name}", season_name="Season 1", **opts) == "Season 1"
    with mock.patch.object(tmdb_client, "get_tv_seasons", side_effect=RuntimeError("down")):
        assert _drawn("{season name}", season_name="Season 1", **opts) == "Season 1"


def test_batch_draws_season_1_and_passes_the_name():
    from backend.api import batch_tv
    from backend.tmdb_render import season_label
    assert [season_label(n) for n in (0, 1, 12)] == ["Specials", "Season 1", "Season 12"]
    src = (Path(__file__).resolve().parents[1] / "backend" / "api" / "batch_tv.py").read_text(encoding="utf-8")
    assert 'season_render_options["season_text"] = season_label(season_index)' in src
    assert 'season_render_options["season_name"] = season_title' in src
    assert batch_tv.season_label is season_label


def test_title_cards_know_the_season_name():
    from backend import title_cards, tmdb_client
    assert title_cards.episode_text(1, 2, "Home Invasion", "Murder House")["season_name"] == "Murder House"
    with mock.patch.object(tmdb_client, "get_tv_seasons", return_value=[{"index": 1, "name": "Murder House"}]):
        assert title_cards.season_name_of(5, 1) == "Murder House" and title_cards.season_name_of(5, 2) == ""
    with mock.patch.object(tmdb_client, "get_tv_seasons", side_effect=RuntimeError("down")):
        assert title_cards.season_name_of(5, 1) == ""


if __name__ == "__main__":
    _harness.run([
        test_season_name_is_its_own_variable,
        test_a_season_without_a_name_is_season_1,
        test_tmdbs_name_is_used_when_the_server_only_has_a_number,
        test_batch_draws_season_1_and_passes_the_name,
        test_title_cards_know_the_season_name,
    ])
