"""v1.9.81: notifications say why art went out. Webhooks: what Radarr / Sonarr /
Tautulli reported (plus the TV posters made); MediUX Following: what changed in
the set (added vs updated, which pieces)."""
import contextvars
import _harness
from backend import notify_reason as nr
from backend.mediux_follow import change_reason, TITLE_CARD


def test_radarr_sonarr_tautulli_reasons():
    assert nr.radarr({}, "download") == "Radarr: movie imported"
    assert "upgraded" in nr.radarr({"isUpgrade": True}, "download")
    assert nr.radarr({}, "grab") == "Radarr: movie grabbed"
    eps = [{"seasonNumber": 2, "episodeNumber": 3}]
    assert nr.sonarr({"episodes": eps}, "download") == "Sonarr: new episode S02E03"
    assert nr.sonarr({"episodes": eps, "isUpgrade": True}, "download") == \
        "Sonarr: episode file replaced by a newer file (S02E03)"
    many = [{"seasonNumber": 1, "episodeNumber": i} for i in range(1, 7)]
    assert nr.sonarr({"episodes": many}, "download").endswith("S01E04 and 2 more")
    assert nr.sonarr({}, "seriesimport") == "Sonarr: show imported"
    assert nr.tautulli("added", "created") == "Tautulli: recently added"


def test_tv_posters_made_and_context():
    from backend.api.webhooks import _notify_reason
    subs = [{"status": "ok"}, {"status": "ok", "season_index": 2}, {"status": "skipped", "season_index": 1}]

    def run():
        nr.set_reason("Sonarr: new episode S02E01")
        return _notify_reason(subs)
    assert contextvars.copy_context().run(run) == "Sonarr: new episode S02E01. Made: series poster, Season 2 poster"
    assert nr.get_reason() is None  # never leaks out of the task's context
    assert _notify_reason() is None


def test_embed_shows_why():
    from backend.api import notifications as n
    e = n._build_notification_embed("The Take", 2027, "uniformlogo", None, "webhook", "sent_to_plex", 1, 1, 0,
                                    preset_id="pj", reason="Radarr: movie file upgraded (replaced by a newer file)")
    assert "**Why:** Radarr: movie file upgraded" in e["description"]
    e = n._build_notification_embed("The Take", 2027, "uniformlogo", None, "webhook", "sent_to_plex", 1, 1, 0)
    assert "Why" not in e["description"]


def test_mediux_change_reason():
    r = change_reason(["poster"], {-1, 2}, [], set(), {("poster", 2)}, "jdoe")
    assert r == "Season 2 poster added; poster updated in the set by jdoe", r
    r = change_reason(["backdrop", TITLE_CARD], set(), ["backdrop"], {(1, 1), (1, 2)}, {(TITLE_CARD, 1, 2)}, "")
    assert r == "title card S01E02 added; backdrop, title card S01E01 updated in the set", r


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
