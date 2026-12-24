"""v1.9.97: POST /api/thumb-art/status, for the Thumb Art page's Missing filter."""
import _harness
from _harness import db
from backend.api import movies
from backend import media_server


class FakeClient:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def _fetch_items_by_ids(self, ids, fields="x"):
        self.calls.append((list(ids), fields))
        if self.fail:
            return []
        return [{"Id": i, "ImageTags": {"Primary": "p", "Thumb": "t"} if i.endswith("a") else {"Primary": "p"}}
                for i in ids]


def test_status_by_server_in_chunks():
    client = FakeClient()
    servers = {"plexkey": "plex-1"}
    db.get_server_id_for_rating_key = lambda rk: servers.get(rk, "jellyfin-1")
    media_server.get_client = lambda sid: client
    ids = [f"k{n}{'a' if n % 2 else 'b'}" for n in range(150)] + ["plexkey"]
    out = movies.api_thumb_art_status(ids)["has"]
    assert len(out) == 150 and "plexkey" not in out
    assert out["k1a"] is True and out["k0b"] is False
    assert [len(c[0]) for c in client.calls] == [100, 50] and client.calls[0][1] == ""


def test_failed_request_is_unknown_not_missing():
    db.get_server_id_for_rating_key = lambda rk: "jellyfin-1"
    media_server.get_client = lambda sid: FakeClient(fail=True)
    assert movies.api_thumb_art_status(["a", "b"]) == {"has": {}}
    media_server.get_client = lambda sid: object()  # a server type without the bulk call
    assert movies.api_thumb_art_status(["a"]) == {"has": {}}


if __name__ == "__main__":
    _harness.run([test_status_by_server_in_chunks, test_failed_request_is_unknown_not_missing])
