"""v1.9.100: a batch sent from one server (say Silo) whose overlays use the
"Media server" rule renders a separate poster for each linked server. Each
server's History row and drift fingerprint must be its OWN render: before, the
shared render was fingerprinted for every server, so the next scan reported
Simposter's own poster as "changed outside Simposter"."""
import io
import _harness
from _harness import db
from PIL import Image
from backend.api import media_server_send as mss
from backend import poster_drift


def jpg(color):
    b = io.BytesIO()
    Image.new("RGB", (200, 300), color).save(b, "JPEG")
    return b.getvalue()


SHARED, PLEX_OWN = jpg((200, 30, 30)), jpg((30, 30, 200))


class Client:
    def upload_image(self, *a, **k):
        pass


def setup():
    mss.get_client = lambda sid: Client()
    mss._upload_poster_and_verify = lambda *a, **k: None
    mss._cache_poster_after_upload = lambda *a, **k: None
    import backend.config as cfg
    cfg.get_library_group_members = lambda sid, lid, mt: [("silo-1", "L1"), ("plex-1", "P1"), ("jellyfin-1", "J1")]


def test_synced_entries_carry_their_own_poster():
    setup()
    out = mss.sync_render_to_linked_servers(
        tmdb_id=1, media_type="movie", library_id="L1", target_ids=["plex-1", "jellyfin-1"],
        poster_bytes=SHARED, poster_content_type="image/jpeg", source_server_id="silo-1",
        known_item_ids={"plex-1": "100", "jellyfin-1": "abc"},
        poster_for_server=lambda sid: (PLEX_OWN, "image/jpeg") if sid == "plex-1" else None)
    got = {s["server_id"]: s["poster_bytes"] for s in out}
    assert got["plex-1"] == PLEX_OWN and got["jellyfin-1"] == SHARED


def test_history_fingerprint_matches_what_the_server_got():
    setup()
    out = mss.sync_render_to_linked_servers(
        tmdb_id=1, media_type="movie", library_id="L1", target_ids=["plex-1"],
        poster_bytes=SHARED, poster_content_type="image/jpeg", source_server_id="silo-1",
        known_item_ids={"plex-1": "100"},
        poster_for_server=lambda sid: (PLEX_OWN, "image/jpeg"))
    s = out[0]
    # What batch.py records for a synced server.
    db.record_poster_history(rating_key=s["item_id"], library_id="P1", title="T", year=2024, template_id="uniformlogo",
                             preset_id="p", action="sent_to_media_server", poster_data=s.get("poster_bytes") or SHARED,
                             server_id=s["server_id"])
    assert poster_drift.matches_sent("plex-1", "100", PLEX_OWN) is True
    assert poster_drift.matches_sent("plex-1", "100", SHARED) is False


if __name__ == "__main__":
    _harness.run([test_synced_entries_carry_their_own_poster, test_history_fingerprint_matches_what_the_server_got])
