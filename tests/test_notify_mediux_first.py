"""v1.9.31: MediUX first and title card notifications."""
import _harness
from backend.api import notifications as n
from backend import mediux_first as mx

POSTS = []


class R:
    status_code = 204


def setup(on=True):
    POSTS.clear()
    n._get_notification_settings = lambda: {"discordEnabled": True, "discordWebhookUrl": "https://discord.test/x",
                                             "discordNotifyMediuxFollow": on, "appriseEnabled": False}
    n.requests.post = lambda url, json=None, timeout=None, **k: POSTS.append(json) or R()


def test_summary_lists_mediux_and_template_pieces():
    setup()
    mx._note("Ted Lasso", {"sent": ["season 4 from pejamas"], "template": ["season 5"], "errors": []})
    mx.flush_notifications()
    assert len(POSTS) == 1
    e = POSTS[0]["embeds"][0]
    assert e["title"].endswith("MediUX (auto pick)") and e["description"] == "1 from MediUX, 1 with your preset"
    assert "Ted Lasso season 4 from pejamas" in e["fields"][0]["value"]
    assert "Ted Lasso season 5" in e["fields"][1]["value"]
    mx.flush_notifications()   # nothing left
    assert len(POSTS) == 1


def test_toggle_off_and_per_render_suppressed():
    setup(on=False)
    n.send_mediux_first_notification(["x"], [], [])
    assert not POSTS
    setup()
    assert n.send_discord_notification(source="mediux_first", title="T", action="sent_to_plex") is False
    assert not POSTS


def test_drift_text_has_title_cards_and_no_dashes():
    setup()
    n.send_poster_drift_notification([{"server_id": "plex-1", "rating_key": "1", "asset_type": "title card",
                                       "title": "Show S01E01", "resent": True}])
    e = POSTS[0]["embeds"][0]
    assert "—" not in e["fields"][0]["value"] and "re-sent" in e["fields"][0]["value"]
    assert "title cards" in e["footer"]["text"].lower()


if __name__ == "__main__":
    _harness.run([test_summary_lists_mediux_and_template_pieces, test_toggle_off_and_per_render_suppressed,
                  test_drift_text_has_title_cards_and_no_dashes])
