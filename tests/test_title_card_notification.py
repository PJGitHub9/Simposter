"""v1.9.68: title cards sent on their own get their own notification,
"Title card for Dig (2026) S01E09 sent", with the card as a small picture."""
import _harness
from backend.api import notifications as n
from backend import title_cards as tc
import test_title_cards_new_episodes as ne
from test_title_cards_new_episodes import SENT, EPS, card

POSTS = []
CALLS = []


class R:
    status_code = 204


def setup_post():
    POSTS.clear()
    n._get_notification_settings = lambda: {"discordWebhookUrl": "https://discord.test/x", "appriseUrls": []}
    n._should_notify = lambda source, library_id=None: True
    n._should_notify_apprise = lambda source, library_id=None: False

    def post(url, json=None, data=None, files=None, timeout=None, **k):
        if json is None and data:
            import json as _j
            json = _j.loads(data["payload_json"])
            json["_file"] = files["file"][1] if files else None
        POSTS.append(json)
        return R()
    n.requests.post = post


def test_one_card_layout():
    setup_post()
    n.send_title_card_notification("Dig (2026)", ["S01E09"], ["plex-1"], "again", b"img", "tallinex")
    e = POSTS[0]["embeds"][0]
    assert e["title"] == "Title card for Dig (2026) S01E09 sent", e
    assert "Sonarr replaced the file" in e["description"]
    assert e["thumbnail"]["url"] == "attachment://poster.jpg" and "image" not in e
    assert POSTS[0]["_file"] == b"img"
    assert any(f["name"] == "Creator" and f["value"] == "tallinex" for f in e["fields"])


def test_several_cards_title():
    setup_post()
    n.send_title_card_notification("Dig (2026)", ["S01E09", "S01E10"], [], "new_episode", None)
    e = POSTS[0]["embeds"][0]
    assert e["title"] == "Title cards for Dig (2026) S01E09, S01E10 sent" and "New episodes" in e["description"], e
    assert "thumbnail" not in e


def test_new_episode_sends_card_notification():
    real = n.send_title_card_notification
    CALLS.clear()
    n.send_title_card_notification = lambda *a, **k: CALLS.append(a)
    try:
        ne.setup({1: {1: card("a"), 2: card("b")}})
        EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1}]
        tc.import_cards("plex-1", "2", 1399, None, "9")
        EPS["plex-1"].append({"key": "p12", "season": 1, "episode": 2})
        follow_summaries = []
        n.send_mediux_follow_notification = lambda *a, **k: follow_summaries.append(a)
        assert tc.send_new_episodes()["sent"] == 1
    finally:
        n.send_title_card_notification = real
    assert len(CALLS) == 1, CALLS
    show, eps, servers, reason, preview, creator = CALLS[0]
    assert (show, eps, servers, reason, creator) == ("Show", ["S01E02"], ["plex-1"], "new_episode", "bob"), CALLS
    assert preview == b"https://img.mediux.io/b.jpg"
    assert not follow_summaries   # no second, text-only summary for the same card


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
