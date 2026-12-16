"""v1.9.54: the setup wizard's first scans run in a server-side queue, so
closing the browser tab doesn't stop the later ones."""
import time
import _harness
from fastapi import HTTPException
from backend.api import media_server as ms

CALLS = []


def fake(busy_first=0):
    state = {"busy": busy_first}

    def scan(server_id, library_id=None, media_type=None, library_name=None):
        if state["busy"] > 0:
            state["busy"] -= 1
            raise HTTPException(409, "A scan is already in progress")
        CALLS.append((library_id, media_type, library_name))
    return scan


def wait_done(timeout=5):
    end = time.time() + timeout
    while ms._initial_scans_running and time.time() < end:
        time.sleep(0.02)
    assert not ms._initial_scans_running


def req(*libs):
    return ms.InitialScansRequest(libraries=[{"server_id": "jellyfin-1", "library_id": l, "media_type": t,
                                              "library_name": n} for l, t, n in libs])


def test_runs_in_order_and_waits_out_a_running_scan():
    CALLS.clear()
    ms._INITIAL_SCAN_WAIT_SECONDS = 0
    ms.api_scan_media_server = fake(busy_first=3)
    out = ms.api_initial_scans(req(("m1", "movie", "Movies"), ("t1", "tv", "Shows")))
    assert out == {"status": "queued", "count": 2}, out
    wait_done()
    assert CALLS == [("m1", "movie", "Movies"), ("t1", "tv", "Shows")], CALLS


def test_second_call_while_running_is_ignored():
    CALLS.clear()
    ms._INITIAL_SCAN_WAIT_SECONDS = 0.05
    ms.api_scan_media_server = fake(busy_first=10)
    assert ms.api_initial_scans(req(("m1", "movie", "Movies")))["status"] == "queued"
    assert ms.api_initial_scans(req(("x", "movie", "X")))["status"] == "already_running"
    wait_done()
    assert CALLS == [("m1", "movie", "Movies")]


def test_a_failing_library_does_not_stop_the_rest():
    CALLS.clear()
    ms._INITIAL_SCAN_WAIT_SECONDS = 0

    def scan(server_id, library_id=None, media_type=None, library_name=None):
        if library_id == "bad":
            raise HTTPException(404, "gone")
        CALLS.append((library_id, media_type, library_name))
    ms.api_scan_media_server = scan
    ms.api_initial_scans(req(("bad", "movie", "Bad"), ("t1", "tv", "Shows")))
    wait_done()
    assert CALLS == [("t1", "tv", "Shows")]


def test_nothing_to_scan():
    assert ms.api_initial_scans(ms.InitialScansRequest())["status"] == "nothing_to_scan"


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
