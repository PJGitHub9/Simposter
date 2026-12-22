"""v1.9.166: a restart during the setup's artwork backup or existing-titles run.
The copy is marked as stopped early (so it can be deleted) and the user is told
once what wasn't done."""
import json
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _harness
from _harness import db
from backend import first_run, full_copy

SRC = Path(__file__).resolve().parents[1] / "frontend/src"


def copy(cid, state="running", kind="setup"):
    d = full_copy.copy_dir(cid)
    d.mkdir(parents=True, exist_ok=True)
    full_copy._write_json(d / "copy.json", {"id": cid, "kind": kind, "state": state, "libraries": [], "files": 0})


def clean():
    for c in full_copy.list_copies():
        full_copy.delete_copy(c["id"])
    db.set_setting(first_run._PENDING, "")
    first_run.notice_seen()


def pending(*groups):
    first_run._status["groups"] = [{"name": n, "state": s} for n, s in groups]
    first_run._remember()


def test_copy_is_marked_and_can_be_deleted():
    clean()
    copy("a"); copy("b", "done"); copy("c", kind="manual")
    first_run.recover()
    states = {c["id"]: c["state"] for c in full_copy.list_copies()}
    assert states == {"a": "error", "b": "done", "c": "error"}, states
    assert "restarted" in full_copy.get_copy("a")["error"]
    assert full_copy.delete_copy("a")
    # Its libraries don't count as backed up.
    assert full_copy.failed_titles("c", [("jf-1", "m1")]) is None


def test_message_names_the_libraries_and_shows_once():
    from fastapi.testclient import TestClient
    from backend.main import app
    clean()
    copy("a")
    pending(("Movies", "waiting"), ("Kids", "queued"), ("TV", "done"))
    first_run.recover()
    c = TestClient(app)
    n = c.get("/api/first-run/status").json()["notice"]
    assert "Movies and Kids: nothing was changed" in n and "TV" not in n and "Backup & Restore" in n, n
    first_run.recover()  # restarted again before anyone saw it
    assert c.get("/api/first-run/status").json()["notice"] == n
    c.post("/api/first-run/notice-seen")
    first_run.recover()
    assert c.get("/api/first-run/status").json()["notice"] == ""


def test_library_that_was_being_processed():
    clean()
    pending(("Movies", "running"), ("Kids", "queued"))
    first_run.recover()
    n = first_run.get_status()["notice"]
    assert "Movies: only some titles may have been processed" in n and "Kids: nothing was changed" in n, n
    assert "backup" not in n.lower(), n


def test_setup_backup_alone_and_manual_copy():
    clean()
    copy("a")
    first_run.recover()
    assert "none of your existing titles were changed" in first_run.get_status()["notice"]
    clean()
    copy("m", kind="manual")
    first_run.recover()
    assert first_run.get_status()["notice"] == ""  # Backup & Restore shows it


def test_nothing_to_tell_after_a_normal_run():
    clean()
    group = {"id": "g", "name": "Movies", "mediaType": "movie", "members": []}
    seen = []
    first_run._status["groups"] = [{"name": "Movies", "state": "queued"}]
    with ExitStack() as st:
        st.enter_context(mock.patch.object(first_run, "_find_group", return_value=group))
        st.enter_context(mock.patch.object(first_run, "_titles", return_value=[{"rating_key": "1"}]))
        st.enter_context(mock.patch.object(first_run, "_template_of", return_value="uniformlogo"))
        st.enter_context(mock.patch.object(first_run, "_wait_idle", return_value=True))
        st.enter_context(mock.patch.object(first_run, "_build_request", return_value=(SimpleNamespace(), False)))
        st.enter_context(mock.patch("backend.api.batch._execute_batch",
                                    side_effect=lambda *a: seen.append(json.loads(db.get_setting(first_run._PENDING)))))
        first_run._run([{"group_id": "g", "mode": "full", "preset_id": "p"}])
    assert seen == [{"groups": [{"name": "Movies", "started": True}]}], seen
    first_run.recover()
    assert first_run.get_status()["notice"] == ""


def test_app_shows_it():
    app = (SRC / "App.vue").read_text()
    assert "else showFirstRunNotice(data)" in app and "first-run/notice-seen" in app


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
