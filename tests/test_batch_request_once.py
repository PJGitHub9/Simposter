"""v2.1.14: a batch press runs once.

A user's Make posters run of 183 movies ran four times: the browser slept
through the run, never got the answer, and sent the same request again each
time it woke. Simposter only refused a second batch while one was running, so
every late resend started the whole run again. Each press now sends a one-time
request_id; a repeat gets the first run's answer (or "still running") instead.
Covers Make posters (movies, TV, legacy /batch), MediUX import and Title cards.
"""
import json
import shutil
import subprocess
import threading
from pathlib import Path

import _harness

from fastapi import HTTPException

from backend import request_once
from backend.api import batch as batch_api
from backend.api import mediux_follow as mf_api
from backend.schemas import BatchRequest, MovieBatchRequest, TVShowBatchRequest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def _movie_req(rid=None):
    return MovieBatchRequest(rating_keys=["1", "2"], template_id="uniformlogo", preset_id="p", options={}, request_id=rid)


def _patch_execute(calls):
    orig = batch_api._execute_batch

    def fake(req, is_tv_batch):
        calls.append((list(req.rating_keys), is_tv_batch))
        return {"results": [{"rating_key": k, "status": "ok"} for k in req.rating_keys], "run_id": len(calls)}

    batch_api._execute_batch = fake
    return orig


def test_same_press_runs_once_after_it_finished():
    request_once.reset()
    calls = []
    orig = _patch_execute(calls)
    try:
        first = batch_api.api_batch_movies(_movie_req("abc"))
        again = batch_api.api_batch_movies(_movie_req("abc"))
        third = batch_api.api_batch_movies(_movie_req("abc"))
    finally:
        batch_api._execute_batch = orig
    assert len(calls) == 1, calls
    assert first["run_id"] == 1 and "repeat" not in first, first
    assert again["repeat"] is True and again["run_id"] == 1 and again["results"] == first["results"], again
    assert third["repeat"] is True and third["run_id"] == 1, third


def test_new_press_and_no_id_still_run():
    request_once.reset()
    calls = []
    orig = _patch_execute(calls)
    try:
        batch_api.api_batch_movies(_movie_req("one"))
        batch_api.api_batch_movies(_movie_req("two"))
        batch_api.api_batch_movies(_movie_req(None))  # older pages and scripts send no id
        batch_api.api_batch_movies(_movie_req(None))
        batch_api.api_batch_movies(_movie_req(""))
    finally:
        batch_api._execute_batch = orig
    assert len(calls) == 5, calls


def test_tv_and_legacy_endpoints_guarded():
    request_once.reset()
    calls = []
    orig = _patch_execute(calls)
    try:
        tv = TVShowBatchRequest(rating_keys=["9"], template_id="uniformlogo", options={}, request_id="tv1")
        batch_api.api_batch_tv_shows(tv)
        batch_api.api_batch_tv_shows(tv)
        legacy = BatchRequest(rating_keys=["5"], template_id="uniformlogo", options={}, request_id="leg1")
        batch_api.api_batch(legacy)
        batch_api.api_batch(legacy)
    finally:
        batch_api._execute_batch = orig
    assert calls == [(["9"], True), (["5"], False)], calls


def test_repeat_while_running_starts_nothing():
    request_once.reset()
    started, release = threading.Event(), threading.Event()
    calls = []
    orig = batch_api._execute_batch

    def slow(req, is_tv_batch):
        calls.append(1)
        started.set()
        release.wait(10)
        return {"results": [{"rating_key": "1", "status": "ok"}], "run_id": 7}

    batch_api._execute_batch = slow
    out = {}
    try:
        t = threading.Thread(target=lambda: out.setdefault("first", batch_api.api_batch_movies(_movie_req("slow"))))
        t.start()
        assert started.wait(10)
        batch_api.batch_status["run_id"] = 7
        during = batch_api.api_batch_movies(_movie_req("slow"))
        release.set()
        t.join(10)
        after = batch_api.api_batch_movies(_movie_req("slow"))
    finally:
        release.set()
        batch_api._execute_batch = orig
        batch_api.batch_status["run_id"] = None
    assert len(calls) == 1, calls
    assert during == {"results": [], "run_id": 7, "still_running": True, "repeat": True}, during
    assert out["first"]["run_id"] == 7 and after["repeat"] is True and after["run_id"] == 7, (out, after)


def test_refusal_is_repeated_not_rerun():
    request_once.reset()
    calls = []
    orig = batch_api._execute_batch

    def busy(req, is_tv_batch):
        calls.append(1)
        raise HTTPException(409, "A batch is already running")

    batch_api._execute_batch = busy
    codes = []
    try:
        for _ in range(2):
            try:
                batch_api.api_batch_movies(_movie_req("busy"))
            except HTTPException as e:
                codes.append((e.status_code, e.detail))
    finally:
        batch_api._execute_batch = orig
    assert len(calls) == 1, calls
    assert codes == [(409, "A batch is already running")] * 2, codes


def test_error_is_not_rerun():
    request_once.reset()
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("render failed")

    for _ in range(2):
        try:
            request_once.run_once("t", "e1", boom, lambda: None)
        except RuntimeError:
            pass
        except HTTPException as e:
            assert e.status_code == 500
    assert len(calls) == 1, calls


def test_mediux_import_and_title_cards_guarded():
    request_once.reset()
    calls = []
    orig_mx, orig_tc = mf_api._api_batch, mf_api._title_card_batch
    mf_api._api_batch = lambda req: calls.append("mx") or {"started": True}
    mf_api._title_card_batch = lambda req: calls.append("tc") or {"started": True, "queued": 1, "skipped": []}
    try:
        mx = mf_api.BatchRequest(library_id="L", titles=[{"tmdb_id": 1}], pieces=["poster"], request_id="m1")
        a = mf_api.api_batch(mx)
        b = mf_api.api_batch(mx)
        tc = mf_api.TitleCardBatchRequest(library_id="L", shows=[{"tmdb_id": 2}], action="design",
                                          preset_id="x", request_id="t1")
        c = mf_api.api_title_card_batch(tc)
        d = mf_api.api_title_card_batch(tc)
        mx2 = mf_api.BatchRequest(library_id="L", titles=[{"tmdb_id": 1}], pieces=["poster"])
        mf_api.api_batch(mx2)
    finally:
        mf_api._api_batch, mf_api._title_card_batch = orig_mx, orig_tc
    assert calls == ["mx", "tc", "mx"], calls
    assert a == {"started": True} and b == {"started": True, "repeat": True}, (a, b)
    assert c["queued"] == 1 and d["repeat"] is True and d["queued"] == 1, (c, d)


def test_ids_are_forgotten_after_a_day():
    request_once.reset()
    calls = []
    request_once.run_once("t", "old", lambda: calls.append(1) or {"ok": 1}, lambda: None)
    with request_once._lock:
        request_once._seen[("t", "old")]["at"] -= request_once._TTL_SECONDS + 1
    request_once.run_once("t", "old", lambda: calls.append(1) or {"ok": 1}, lambda: None)
    assert len(calls) == 2, calls
    for i in range(request_once._MAX + 10):
        request_once.run_once("t", f"n{i}", lambda: {"ok": 1}, lambda: None)
    assert len(request_once._seen) <= request_once._MAX


def test_every_batch_press_sends_an_id():
    pages = {
        "views/BatchEditView.vue": "/api/batch-movies",
        "views/TvBatchEditView.vue": "/api/batch-tv-shows",
        "components/BatchEditModal.vue": "/api/batch-movies",
        "components/batch/MediuxBatchApply.vue": "/api/mediux-follow/batch",
        "components/batch/TitleCardBatch.vue": "/api/title-cards/batch",
    }
    for path, endpoint in pages.items():
        src = (SRC / path).read_text()
        assert endpoint in src, path
        assert "request_id: newRequestId()" in src, path
        assert "newRequestId } from" in src or "newRequestId, " in src, path
    for v in ("views/BatchEditView.vue", "views/TvBatchEditView.vue"):
        src = (SRC / v).read_text()
        assert "repeatState(data) === 'still_running'" in src, v


def _node_ok() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    major, minor = (int(x) for x in out.split(".")[:2])
    return (major, minor) >= (22, 6)


def test_request_ids_and_repeat_state():
    if not _node_ok():
        print("  (skipped the logic check: needs Node 22.6+)")
        return
    mod = (SRC / "services" / "batchEdit.ts").as_uri()
    script = f"""
import {{ newRequestId, repeatState }} from {json.dumps(mod)}
const ids = Array.from({{length: 200}}, () => newRequestId())
console.log(JSON.stringify({{
  ok: ids.every(i => /^[0-9a-f]{{32}}$/.test(i)),
  unique: new Set(ids).size,
  states: [repeatState(null), repeatState({{}}), repeatState({{repeat: true}}),
           repeatState({{repeat: true, still_running: true}})],
}}))
"""
    r = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"] and out["unique"] == 200, out
    assert out["states"] == ["new", "new", "repeat_done", "still_running"], out


if __name__ == "__main__":
    _harness.run([test_same_press_runs_once_after_it_finished, test_new_press_and_no_id_still_run,
                  test_tv_and_legacy_endpoints_guarded, test_repeat_while_running_starts_nothing,
                  test_refusal_is_repeated_not_rerun, test_error_is_not_rerun,
                  test_mediux_import_and_title_cards_guarded, test_ids_are_forgotten_after_a_day,
                  test_every_batch_press_sends_an_id, test_request_ids_and_repeat_state])
