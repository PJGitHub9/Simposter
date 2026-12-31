"""A title page's "What your overlays see" (backend/overlay_data.py): the values
the rules get, what each overlay draws, and why not. Nothing is sent."""
import json

import _harness
from _harness import db
from backend import config, item_facts, overlay_data
from backend.api import title_facts

item_facts.server_facts = lambda *a, **k: ({"runtime": 152, "hdr": "dolby_vision", "hdr_text": "Dolby Vision",
                                            "rt_critic": 90, "imdb_rating": 7.8}, "")
item_facts._tmdb_extra = lambda *a, **k: ({}, "")
INFO = {"video_resolution": "4k", "audio_codec": "truehd", "audio_channels": "8", "edition": "IMAX"}
config.get_plex_media_info = lambda key: dict(INFO)


def rule(field, op, value):
    return {"field": field, "op": op, "value": value}


def layer(name, *conditions, **kw):
    return {"type": "text_label", "name": name, "text": "x", "conditions": list(conditions), **kw}


def setup(*layers):
    db.save_overlay_config("o1", "Quality", [dict(e) for e in layers])
    db.save_preset("uniformlogo", "p", "P", {"overlay_config_ids": ["o1"]})
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id, labels_json) "
                     "VALUES ('10','Arrival',1,'1','plex-1',?)", (json.dumps(["Mine"]),))


def look():
    return title_facts.api_title_overlay_data("plex-1", "10", False, "uniformlogo", "p")


def by(d):
    return {v["field"]: v for v in d["values"]}


def test_values_read_well_and_say_if_used():
    setup(layer("4K", rule("resolution", "eq", "4k")))
    v = by(look())
    assert v["resolution"]["value"] == "4K" and v["resolution"]["used"]
    assert v["audio_channels"]["value"] == "7.1" and not v["audio_channels"]["used"]
    assert v["edition"]["value"] == "IMAX" and v["runtime"]["value"] == "2h 32m"
    assert v["hdr"]["value"] == "Dolby Vision" and v["hdr"]["raw"] == "dolby_vision"
    assert v["rt_critic"]["value"] == "90%"


def test_drawn_and_why_not():
    setup(layer("4K", rule("resolution", "eq", "4k")), layer("HD", rule("resolution", "eq", "1080p")),
          layer("Status {show_status}", text="{show_status}"))
    d = look()
    assert d["planned"] and d["change"] == ""
    o = d["overlays"][0]
    assert o["name"] == "Quality" and o["layers"] == 3
    assert [x["label"] for x in o["drawn"]] == ["4K"]
    why = {x["label"]: x["why"] for x in o["skipped"]}
    assert "Resolution is 4k" in why["HD"] and why["Status {show_status}"].startswith("no value for")


def test_a_movie_has_no_show_status_and_used_missing_values_say_so():
    setup(layer("A", rule("show_status", "eq", "ended")), layer("B", rule("critic_rating", "gte", 9)))
    v = by(look())
    assert "show_status" not in v
    assert v["critic_rating"]["value"] == "" and v["critic_rating"]["used"]


def test_labels_are_shown_with_a_warning_when_a_rule_uses_them():
    setup(layer("A", rule("label", "eq", "Mine")))
    d = look()
    assert by(d)["label"]["value"] == "Mine" and by(d)["label"]["warn"]
    assert not d["overlays"][0]["drawn"]


def test_no_design_still_shows_values():
    setup(layer("A"))
    d = title_facts.api_title_overlay_data("plex-1", "10")
    assert d["overlays"] == [] and by(d)["resolution"]["value"] == "4K"


def test_nothing_is_recorded():
    setup(layer("A"))
    look()
    with db.get_db() as conn:
        assert not conn.execute("SELECT COUNT(*) FROM overlay_state").fetchone()[0]
        assert not conn.execute("SELECT COUNT(*) FROM poster_history").fetchone()[0]


def test_a_list_address_reads_as_its_name():
    assert overlay_data._plain("needs: is https://mdblist.com/lists/x/new-years") == 'needs: is "new-years"'


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
