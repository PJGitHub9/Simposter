"""v1.9.32: nicer Discord embeds (single title layout, colours, footer, username)."""
import _harness
from backend.api import notifications as n

POSTS = []


class R:
    status_code = 204


def setup():
    POSTS.clear()
    n._get_notification_settings = lambda: {
        "discordEnabled": True, "discordWebhookUrl": "https://discord.test/x",
        "discordNotifyManual": True, "discordNotifyWebhook": True, "discordNotifyAutoGenerate": True,
        "discordNotifyBatch": True, "discordNotifyMediuxFollow": True, "appriseEnabled": False}
    n._should_notify = lambda source, library_id=None: True
    n._get_library_name = lambda lid: "Movies"
    n._get_preset_label = lambda t, p: "Main"

    def post(url, json=None, data=None, files=None, timeout=None, **k):
        if json is None and data:
            import json as _j
            json = _j.loads(data["payload_json"])
            json["_file"] = bool(files)
        POSTS.append(json)
        return R()
    n.requests.post = post


def test_single_title_layout():
    setup()
    ok = n._send_discord_single(title="Heat", year=1995, template_id="default", preset_id="p",
                                library_id="1", source="manual", action="sent_to_plex", poster_data=b"jpg")
    assert ok
    body = POSTS[0]
    assert body["username"] == "Simposter" and body["_file"]
    e = body["embeds"][0]
    assert e["title"] == "Heat (1995)"
    assert "Manual Send" in e["author"]["name"]
    assert e["description"].startswith("Poster sent to ")
    # v1.9.68: a small picture beside the text, not the large image
    assert e["thumbnail"]["url"] == "attachment://poster.jpg" and "image" not in e
    assert [f["name"] for f in e["fields"]] == ["Library", "Preset"]
    assert e["color"] == n._SOURCE_COLORS["manual"]
    assert e["footer"]["text"].startswith("Simposter v")


def test_colours_by_outcome():
    assert n._status_color("webhook") == n._SOURCE_COLORS["webhook"]
    assert n._status_color("webhook", 3, 1) == n._WARN
    assert n._status_color("webhook", 0, 2) == n._FAIL
    assert n._status_color("something_new") == n._OK


def test_action_sentence_and_assets():
    n._get_servers_label = lambda a, s, x: "Plex"
    assert n._action_sentence("resent_to_plex", "poster", None, None) == "Poster re-sent to Plex"
    assert n._action_sentence("sent_to_plex", "poster+logo", None, None) == "Poster and Logo sent to Plex"
    assert n._action_sentence("overlay_only_sent", "poster", None, None) == "Overlays applied on Plex"
    assert n._action_sentence("saved_local", "poster", None, None) == "Poster saved in Simposter"


def test_summary_uses_bullets_and_no_dashes():
    setup()
    n.send_mediux_follow_notification(["A", "B"], [], ["x"])
    e = POSTS[0]["embeds"][0]
    assert POSTS[0]["username"] == "Simposter"
    assert e["fields"][0]["value"] == "• A\n• B"
    assert e["color"] == n._WARN
    for f in e["fields"]:
        assert "—" not in f["value"]


def test_patch_has_no_username():
    import inspect
    src = inspect.getsource(n.update_batch_progress_notification) + inspect.getsource(n.complete_batch_progress_notification)
    assert "_payload(" not in src


if __name__ == "__main__":
    _harness.run([test_single_title_layout, test_colours_by_outcome, test_action_sentence_and_assets,
                  test_summary_uses_bullets_and_no_dashes, test_patch_has_no_username])
