"""v1.9.32: GET /api/activity aggregates background jobs for the activity tray."""
import _harness
from backend.api import activity as a
from backend.api import batch as b
from backend.api import mediux_follow as mfa


def reset():
    a._seen_running.clear()
    a._finished.clear()


def test_idle_lists_nothing():
    reset()
    with b.batch_status_lock:
        b.batch_status["state"] = "idle"
    mfa._batch_state.update(running=False)
    r = a.api_activity()
    assert r["running"] == 0
    assert not [j for j in r["jobs"] if j["id"] in ("batch", "mediux-batch")]


def test_running_then_done_then_expires():
    reset()
    with b.batch_status_lock:
        b.batch_status.update(state="running", processed=2, total=5, current_movie="Heat")
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "batch"][0]
    assert j["state"] == "running" and j["done"] == 2 and j["total"] == 5 and j["current"] == "Heat"
    with b.batch_status_lock:
        b.batch_status.update(state="completed", processed=5)
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "batch"][0]
    assert j["state"] == "done"
    a._finished["batch"] -= a.DONE_KEEP + 1
    assert not [j for j in a.api_activity()["jobs"] if j["id"] == "batch"]


def test_mediux_label_and_error():
    reset()
    mfa._batch_state.update(running=True, done=1, total=3, label="Importing MediUX sets (3 titles)", results=[],
                            summary={})
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "mediux-batch"][0]
    assert j["label"] == "Importing MediUX sets (3 titles)" and j["state"] == "running"
    mfa._batch_state.update(running=False, summary={"error": "MediUX is busy"})
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "mediux-batch"][0]
    assert j["state"] == "error" and j["error"] == "MediUX is busy"


def test_broken_store_does_not_hide_others():
    reset()
    import backend.mediux_first as mx
    mx.current_title = "Ted Lasso"
    real = mfa._batch_state
    mfa._batch_state = None   # mediux_batch() raises
    try:
        ids = [j["id"] for j in a.api_activity()["jobs"]]
    finally:
        mfa._batch_state = real
        mx.current_title = ""
    assert "mediux-first" in ids


if __name__ == "__main__":
    _harness.run([test_idle_lists_nothing, test_running_then_done_then_expires, test_mediux_label_and_error,
                  test_broken_store_does_not_hide_others])
