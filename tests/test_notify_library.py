"""v1.9.119: notification lists name each item's library (a bold heading per
library in Discord, "Library:" lines in plain Apprise), and MediUX creators
show their place in the user's ranking: "Koltom (#3)"."""
import _harness
from backend import database
from backend.api import notifications as n
from backend import mediux_first as mx, mediux_follow as mf, mediux_ranking as mr
from backend.notify_lines import Line, library_name

UI = {
    "mediux": {"creatorRanking": ["willtong93", "pejamas", "Koltom"]},
    "libraryGroups": [
        {"id": "g1", "name": "Movies", "mediaType": "movie",
         "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "jf-movies"}]},
        {"id": "g2", "name": "TV Shows", "mediaType": "tv", "members": [{"serverId": "plex-1", "libraryId": "2"}]},
    ],
}
POSTS = []
TEXT = []


class R:
    status_code = 204


def setup():
    POSTS.clear()
    TEXT.clear()
    database.get_ui_settings = lambda: UI
    n._get_notification_settings = lambda: {"discordEnabled": True, "discordWebhookUrl": "https://discord.test/x",
                                             "appriseUrls": []}
    n._should_notify = lambda source, library_id=None: True
    n._should_notify_apprise = lambda source, library_id=None: False
    n.requests.post = lambda url, json=None, timeout=None, **k: POSTS.append(json) or R()


def test_creator_label_uses_ranking():
    setup()
    assert mr.creator_label("Koltom") == "Koltom (#3)"
    assert mr.creator_label("pejamas") == "pejamas (#2)"
    assert mr.creator_label("koltom") == "koltom (#3)"   # ranking ignores case
    assert mr.creator_label("someone") == "someone"       # not ranked: name alone
    assert mr.creator_label("") == "" and mr.creator_label(None) == ""
    assert mf.change_reason(["poster"], {-1}, [], set(), set(), "Koltom") == "poster updated in the set by Koltom (#3)"


def test_library_name_prefers_group_never_raw_id():
    setup()
    assert library_name(group_id="g2") == "TV Shows"
    assert library_name(library_id="jf-movies") == "Movies"
    assert library_name(library_id="1", server_id="plex-1") == "Movies"
    assert library_name(library_id="1", server_id="plex-2") is None   # another server's "1"
    assert library_name(library_id="999") is None
    assert library_name() is None
    line = Line("Dune", "Movies")
    assert line == "Dune" and line.library == "Movies" and Line("x").library is None


def test_mediux_first_groups_by_library():
    setup()
    mx._note("Dune: Part Three", {"sent": ["backdrop from Koltom (#3)"], "template": [], "errors": []}, "Movies")
    mx._note("Ted Lasso", {"sent": ["season 4 from pejamas (#2)"], "template": ["season 5"], "errors": []}, "TV Shows")
    mx.flush_notifications()
    e = POSTS[0]["embeds"][0]
    assert e["fields"][0]["value"] == ("**Movies**\n• Dune: Part Three backdrop from Koltom (#3)\n"
                                       "**TV Shows**\n• Ted Lasso season 4 from pejamas (#2)"), e["fields"][0]
    assert e["fields"][1]["value"] == "**TV Shows**\n• Ted Lasso season 5"


def test_drift_lists_library_per_item():
    setup()
    n.send_poster_drift_notification([
        {"server_id": "jellyfin-1", "rating_key": "10", "asset_type": "poster", "title": "Dune: Part Three (2026)",
         "library_id": "jf-movies"},
        {"server_id": "plex-1", "rating_key": "20", "asset_type": "poster", "title": "Survivor (2000)", "library_id": "2"},
        {"server_id": "jellyfin-1", "rating_key": "11", "asset_type": "logo", "title": "Dune: Part Three (2026)",
         "library_id": "jf-movies"},
    ])
    v = POSTS[0]["embeds"][0]["fields"][0]["value"].split("\n")
    assert v[0] == "**Movies**" and v[1].startswith("• Dune: Part Three (2026) (") and v[2].endswith("· logo"), v
    assert v[3] == "**TV Shows**" and v[4].startswith("• Survivor (2000) ("), v


def test_auto_summary_groups_by_library():
    setup()
    entries = [
        {"title": "Dune: Part Three", "year": 2026, "library_id": "1", "_servers": ["plex-1"], "_actions": ["sent_to_plex"]},
        {"title": "Survivor", "year": 2000, "library_id": "2", "_servers": ["plex-1"], "_actions": ["sent_to_plex"]},
        {"title": "I Play Rocky", "year": 2026, "library_id": "1", "_servers": ["plex-1"], "_actions": ["sent_to_plex"]},
    ]
    embed, body, title = n._auto_summary(entries)
    d = embed["description"].split("\n")
    assert title == embed["title"] == "3 titles updated" and d[0] == "**Movies**", d
    assert d[1].startswith("• Dune: Part Three (2026): ") and d[2].startswith("• I Play Rocky (2026): "), d
    assert d[3] == "**TV Shows**" and d[4].startswith("• Survivor (2000): "), d
    assert "Library" not in [f["name"] for f in embed["fields"]]   # the headings say it
    assert "Movies:\n- Dune: Part Three (2026)" in body and "TV Shows:\n- Survivor (2000)" in body, body


def test_long_lists_cut_at_whole_lines():
    setup()
    items = [Line(f"Some fairly long title number {i} poster from somebody (#1)", "Movies" if i % 2 else "TV")
             for i in range(40)]
    text = n._lib_bullets(items)
    lines = text.split("\n")
    assert len(text) <= 1024 and lines[-1].startswith("...and "), lines[-1]
    shown = sum(1 for ln in lines if ln.startswith("• "))
    assert shown + int(lines[-1].split()[1]) == 40
    assert lines[-2].startswith("• ")   # no heading left without items
    assert all(ln.startswith(("• ", "**", "...")) for ln in lines)
    # Lines without a library: plain bullets as before
    assert n._lib_bullets(["a", "b"]) == "• a\n• b"


def test_plain_text_for_apprise():
    setup()
    assert n._lib_text(["a", "b"]) == ("a, b", False)
    items = [Line("a", "Movies"), Line("c", "TV Shows"), Line("b", "Movies"), Line("d")]
    assert n._lib_text(items) == ("Movies: a, b\nTV Shows: c\nOther: d", True)
    assert n._lib_text(items, one_per_line=True)[0] == "Movies:\n- a\n- b\nTV Shows:\n- c\nOther:\n- d"


def test_title_card_names_library_and_rank():
    setup()
    n.send_title_card_notification("Dig (2026)", ["S01E09"], [], "again", None, "Koltom", library="TV Shows")
    fields = {f["name"]: f["value"] for f in POSTS[0]["embeds"][0]["fields"]}
    assert fields == {"Library": "TV Shows", "Creator": "Koltom (#3)"}, fields


if __name__ == "__main__":
    _harness.run([test_creator_label_uses_ranking, test_library_name_prefers_group_never_raw_id,
                  test_mediux_first_groups_by_library, test_drift_lists_library_per_item,
                  test_auto_summary_groups_by_library, test_long_lists_cut_at_whole_lines,
                  test_plain_text_for_apprise, test_title_card_names_library_and_rank])
