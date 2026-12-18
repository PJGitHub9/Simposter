"""v1.9.139: MediUX (auto pick) with no creators ranked takes each title's most
popular set; with a ranking, only ranked creators' sets, best first."""
import _harness
from backend import mediux_ranking as mr

SETS = [{"id": "1", "creator": "popular"}, {"id": "2", "creator": "bob"}, {"id": "3", "creator": "amy"}]


def test_no_ranking_takes_most_popular():
    assert [s["id"] for s in mr.auto_pick_sets(SETS, [])] == ["1"]
    assert mr.auto_pick_sets([], []) == []


def test_ranking_filters_and_orders():
    assert [s["id"] for s in mr.auto_pick_sets(SETS, ["amy", "bob"])] == ["3", "2"]
    assert mr.auto_pick_sets(SETS, ["zed"]) == []


def test_cards_no_ranking_takes_most_popular_with_cards():
    """v1.9.140: title cards with no ranking: the most popular set that has cards."""
    sets = [{"id": "1", "creator": "a"}, {"id": "2", "creator": "b", "title_cards": [{"x": 1}]},
            {"id": "3", "creator": "c", "title_cards": [{"x": 2}]}]
    assert [s["id"] for s in mr.auto_pick_card_sets(sets, [])] == ["2"]
    assert mr.auto_pick_card_sets([{"id": "1"}], []) == []
    assert [s["id"] for s in mr.auto_pick_card_sets(sets, ["c"])] == ["3"]


if __name__ == "__main__":
    _harness.run([test_no_ranking_takes_most_popular, test_ranking_filters_and_orders,
                  test_cards_no_ranking_takes_most_popular_with_cards])
