"""v1.9.151: previews don't wait for out-of-date MDBList lists, and identical
preview requests in flight share one render."""
import threading
import time

import _harness
from backend import database as db, list_sources, mdblist_client
from backend.api import preview
from backend.schemas import PreviewRequest

URL = "https://mdblist.com/lists/someone/christmas-movies"


def _stale_list():
    key = list_sources.normalize_list_key(URL)
    db.save_list_cache(key, "Christmas", [1, 2], [], time.time() - 10 * 86400)
    return key


def test_stale_mdblist_list_is_used_and_refreshed_in_background():
    key = _stale_list()
    fetched = []
    gate = threading.Event()
    real_get, real_has_key = mdblist_client.get_list, mdblist_client.has_key

    def slow_get(url, fetch=True, force=False):
        gate.wait(5)
        fetched.append((url, force))
        return None

    mdblist_client.get_list = slow_get
    mdblist_client.has_key = lambda: True
    try:
        t = time.time()
        data = list_sources.get_list(key)
        assert time.time() - t < 0.5, "waited for the download"
        assert data and data["movie_ids"] == [1, 2]
        gate.set()
        for _ in range(50):
            if fetched:
                break
            time.sleep(0.05)
        assert fetched and fetched[0][1] is True
    finally:
        gate.set()
        mdblist_client.get_list, mdblist_client.has_key = real_get, real_has_key


def test_overlay_refresh_still_waits_for_mdblist():
    key = _stale_list()
    calls = []
    real_get, real_has_key = mdblist_client.get_list, mdblist_client.has_key
    mdblist_client.get_list = lambda url, fetch=True, force=False: calls.append(url) or None
    mdblist_client.has_key = lambda: True
    try:
        list_sources.get_list(key, wait=True)
        assert calls == [key]
    finally:
        mdblist_client.get_list, mdblist_client.has_key = real_get, real_has_key


def test_identical_previews_share_one_render():
    runs = []
    real = preview._render_preview

    def fake(req):
        runs.append(1)
        time.sleep(0.3)
        return {"image_base64": "x"}

    preview._render_preview = fake
    try:
        req = lambda: PreviewRequest(template_id="uniformlogo", background_url="/api/movie/1/poster")
        out = []
        threads = [threading.Thread(target=lambda: out.append(preview.api_preview(req()))) for _ in range(5)]
        for t in threads:
            t.start()
            time.sleep(0.02)
        for t in threads:
            t.join()
        assert len(runs) == 1 and len(out) == 5 and all(o == {"image_base64": "x"} for o in out)
        preview.api_preview(req())  # finished renders aren't reused: a later request renders again
        assert len(runs) == 2
    finally:
        preview._render_preview = real


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
