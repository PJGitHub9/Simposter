"""v2.3.0-beta.8: title cards and days on Home, the artwork sources list, library
group cards, clearer tag rules, art picked and sent from the title page."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import _harness
from backend import database as db
from backend.api import home

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def src(name):
    return (SRC / name).read_text(encoding="utf-8")


def cards(key, title, codes, total=None, server="plex-1"):
    db.record_poster_history(key, "2", title, 2020, "titlecard", "p", "title_cards_sent", source="webhook", server_id=server)
    record = {"total": total or len(codes), "cards": [{"code": c, "file": f"card_{c}.jpg"} for c in codes]}
    with db.get_db() as conn:
        conn.execute("UPDATE poster_history SET card_previews = ? WHERE id = (SELECT MAX(id) FROM poster_history)", (json.dumps(record),))


def test_home_shows_title_cards_on_their_own():
    db.record_poster_history("1", "1", "Heat", 1995, "uniformlogo", "p", "sent_to_plex", source="manual", server_id="plex-1")
    cards("a", "Severance", [f"S01E{n:02d}" for n in range(1, 10)], total=30)
    r = home.api_home(since=None)
    assert [x["title"] for x in r["recent"]] == ["Heat"]
    assert [c["code"] for c in r["cards"]] == [f"S01E{n:02d}" for n in range(1, 10)]
    assert re.fullmatch(r"/api/poster-history/\d+/card/0", r["cards"][0]["url"])


def test_one_show_does_not_fill_the_shelf():
    for n in range(4):
        cards(f"k{n}", f"Show {n}", [f"S01E{i:02d}" for i in range(1, 9)], total=8)
    got = home.api_home(since=None)["cards"]
    assert len(got) == home.CARD_LIMIT
    assert [c["title"] for c in got[:4]] == ["Show 3"] * 3 + ["Show 2"]
    assert [c["more"] for c in got[:3]] == [0, 0, 5]


def test_the_same_cards_on_two_servers_show_once():
    cards("p", "Dark", ["S01E01", "S01E02"])
    cards("j", "Dark", ["S01E01", "S01E02"], server="jellyfin-1")
    assert [c["code"] for c in home.api_home(since=None)["cards"]] == ["S01E01", "S01E02"]


def test_broken_card_records_are_skipped():
    cards("a", "Fine", ["S01E01"])
    with db.get_db() as conn:
        for bad in ("not json", "[]", '{"cards": null}', '{"cards": ["x"], "total": "?"}'):
            conn.execute("INSERT INTO poster_history (rating_key, title, action, status, card_previews) VALUES ('b','Bad','title_cards_sent','success',?)", (bad,))
    assert [c["title"] for c in home.api_home(since=None)["cards"]] == ["Fine"]


def test_since_your_last_visit_has_totals_and_no_repeated_names():
    for i, title in enumerate(["Dune", "Dune", "Heat", "Jaws", "Alien", "Up"]):
        db.record_poster_history(str(i), "1", title, 2000 + i, "uniformlogo", "p", "sent_to_plex", source="batch", server_id="plex-1")
    cards("a", "Severance", ["S01E01", "S01E02"])
    db.record_poster_history("9", "1", "Broken", 2001, "uniformlogo", "p", "failed", source="manual", server_id="plex-1", status="failed")
    ev = home.api_home(since=datetime.now(timezone.utc) - timedelta(days=1))["events"]
    assert ev["totals"] == {"posters": 6, "cards": 2, "failed": 1}, ev["totals"]
    line = next(x for x in ev["lines"] if x["titles"] == 6)
    assert len(line["names"]) == 3 and len(set(line["names"])) == 3
    assert json.dumps(ev)  # nothing internal (database rows) is left in the lines
    assert next(x for x in ev["lines"] if x["kind"] == "title_cards_sent")["wide"] is True


def test_a_broken_section_cannot_stop_the_others():
    page = src("views/SettingsView.vue")
    assert page.count("<SettingsSection ") == 9 and "onErrorCaptured" in page and "sectionError" in page
    assert "flush: 'sync'" in src("components/settings/SettingsSection.vue")


def test_sources_are_one_list_in_the_order_they_are_tried():
    s = src("components/settings/ArtworkSources.vue")
    assert "emit('update:order', next)" in s and "'onUpdate:apiOrder'" in src("views/SettingsView.vue")
    assert "apiOrder" not in src("views/settings/AdvancedTab.vue")


def test_group_cards_open_at_the_step_you_click():
    table, tab = src("components/settings/LibraryGroupsTable.vue"), src("views/settings/LibrariesTab.vue")
    assert "emit('select', g.id" in table and ":step=" in tab
    # Labels to remove are on the group's page, not in one box for all.
    assert "<PlexLabelsCard" in tab and "Plex labels to remove" not in src("components/settings/WhenSendingCard.vue")


def test_tag_rules_say_what_they_do_and_offer_what_the_group_takes():
    plan, rules = src("components/common/PlanBox.vue"), src("components/settings/PosterModeRules.vue")
    assert "FROM_HINT" in plan and "p.id !== props.inheritDesignId || p.id === v.value.design" in plan
    assert "Group default" in rules and "Same as library" not in rules
    # Thumb art only where a server takes it, or a rule already sets it.
    assert "p !== 'thumb' || !props.noThumb || props.rules.some(r => r.pieces?.thumb)" in rules
    assert ':no-thumb="!hasThumb"' in src("components/settings/LibraryGroupCard.vue")


def test_art_is_picked_and_sent_on_the_title_page():
    assert "<TitleArt" in src("components/title/TitleWindow.vue")
    art = src("components/title/TitleArt.vue")
    # Picking never sends: only the button does.
    assert len(re.findall(r'@click="send\b', art)) == 1


def test_send_poster_now_is_the_poster_alone():
    from backend import auto_extras, poster_plan
    from backend.api import webhooks
    saved = (poster_plan.plan_for, webhooks._process_webhook_poster_generation, auto_extras.poster_on, auto_extras.send_after)
    poster_plan.plan_for = lambda *a, **k: {"poster": "design", "media_type": "movie",
                                            "design_preset": {"template_id": "uniformlogo", "preset_id": "p"}}
    made, extras = [], []
    webhooks._process_webhook_poster_generation = lambda *a, **k: made.append(k.get("rating_key") or a[0])
    auto_extras.poster_on = lambda *a: False  # the group's Auto-send is off
    auto_extras.send_after = lambda *a, **k: extras.append(a)
    try:
        poster_plan.reconcile("plex-1", "1", "1", False, poster_only=True)
        assert made == ["1"] and not extras, (made, extras)
        poster_plan.reconcile("plex-1", "2", "1", False)  # the library page's bulk send keeps to the setting
        assert made == ["1"] and extras
    finally:
        poster_plan.plan_for, webhooks._process_webhook_poster_generation, auto_extras.poster_on, auto_extras.send_after = saved
    window = src("components/title/TitleWindow.vue")
    assert "<template v-if=\"tab === 'poster'\" #actions>" in window
    assert "poster_only: true" in src("components/title/usePosterPlan.ts")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
