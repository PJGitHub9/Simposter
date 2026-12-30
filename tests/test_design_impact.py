"""Designs > "Before you save": what an overlay edit changes, from the database."""
from _harness import db, run

from backend.api import design_impact as di
from backend.schemas import OverlayConfigSaveRequest
from backend.templates.universal import overlay_summary

RATING = {"type": "text_label", "name": "Audience rating", "text": "Top",
          "conditions": [{"field": "audience_rating", "op": "gte", "value": "7"}]}


def layer(**kw):
    el = OverlayConfigSaveRequest(id="o1", name="x", elements=[{**RATING, **kw}]).elements[0]
    return el.model_dump()


def setup(ratings=("7.2", "8.0", "6.0", None)):
    db.save_ui_settings({"libraryGroups": [{"id": "g1", "name": "Movies", "mediaType": "movie",
                                            "members": [{"serverId": "plex-1", "libraryId": "1"}]}]})
    db.save_overlay_config("o1", "Ratings", [layer()], conditions=[])
    for i, rating in enumerate(ratings):
        opts = {"overlay_config_ids": ["o1"], "metadata": {} if rating is None else {"audience_rating": float(rating)}}
        summary = overlay_summary(dict(opts), "uniformlogo")
        db.upsert_overlay_state({
            "server_id": "plex-1", "rating_key": str(i), "season_index": None, "media_type": "movie",
            "library_id": "1", "title": f"Film {i}", "year": 2000, "meta_rating_key": str(i),
            "template_id": "uniformlogo", "preset_id": None, "tmdb_id": None, "background_url": None, "logo_url": None,
            # The last title has no record of the values its rules checked.
            "options": {"overlay_config_ids": ["o1"], **({} if rating is None else
                                                        {"_facts": {"audience_rating": [rating]}})},
            "summary": summary, "signature": "s", "is_collection": False,
        })


def ask(*elements, **kw):
    return di.impact(OverlayConfigSaveRequest(id="o1", name="Ratings", elements=list(elements), **kw))


def test_threshold_change_counts_adds_removes_and_unknown():
    setup()
    out = ask(layer(conditions=[{"field": "audience_rating", "op": "gte", "value": "7.5"}]))
    assert (out["in_use"], out["total"], out["change"], out["same"], out["unknown"]) == (True, 4, 1, 2, 1)
    assert out["titles"] == [{"title": "Film 0 (2000)", "kind": "poster", "words": ["removes Audience rating"]}]
    assert out["groups"][0]["scheduled"] is False and out["servers"]


def test_look_change_needs_no_values():
    setup()
    out = ask(layer(font_color="#ff0000"))
    assert (out["change"], out["same"], out["unknown"]) == (2, 2, 0)
    assert out["titles"][0]["words"] == ["changes Audience rating"]


def test_rule_on_a_value_nothing_recorded_is_unknown():
    setup(("8.0",))
    out = ask(layer(), layer(name="Critic", conditions=[{"field": "critic_rating", "op": "gte", "value": "5"}]))
    assert (out["change"], out["unknown"]) == (0, 1)


def test_added_layer_and_no_change():
    setup(("8.0",))
    assert ask(layer(), layer(name="New", conditions=None))["titles"][0]["words"] == ["adds New"]
    assert ask(layer())["same"] == 1


def test_overlay_wide_rule_and_unused_overlay():
    setup(("8.0",))
    out = ask(layer(), conditions=[{"field": "audience_rating", "op": "lt", "value": "5"}])
    assert out["titles"][0]["words"] == ["removes Audience rating"]
    assert di.impact(OverlayConfigSaveRequest(id="new", name="n", elements=[]))["in_use"] is False


def test_saving_nothing_is_written():
    setup(("8.0",))
    before = db.get_overlay_config("o1")
    ask(layer(text="Other"))
    assert db.get_overlay_config("o1") == before


if __name__ == "__main__":
    run([test_threshold_change_counts_adds_removes_and_unknown, test_look_change_needs_no_values,
         test_rule_on_a_value_nothing_recorded_is_unknown, test_added_layer_and_no_change,
         test_overlay_wide_rule_and_unused_overlay, test_saving_nothing_is_written])
