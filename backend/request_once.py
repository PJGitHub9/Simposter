"""One-time ids for long batch requests (v2.1.14).

A Make posters / Import / Title cards press sends a one-time `request_id`
with its request. A browser that went to sleep while a batch ran never gets
the answer, and when it wakes it can send the same request again on its own
(seen in a user's log: one 183-movie Batch Edit ran four times, each resend
arriving minutes after the last run had ended). Simposter only refused a
second batch while one was still running, so each late resend started the
whole run again.

Now a request whose id was already seen doesn't run again:
  - still running: the caller's `running` answer (no new run)
  - finished:      the first run's answer, marked "repeat": True
  - refused/error: the same refusal again

Requests with no id (older pages, scripts) work as before. The ids live in
memory for a day (at most _MAX of them), so a restart forgets them.
"""
import copy
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

from fastapi import HTTPException

from .config import logger

_TTL_SECONDS = 24 * 3600
_MAX = 50

_lock = threading.Lock()
_seen: Dict[Tuple[str, str], Dict[str, Any]] = {}


def _prune(now: float) -> None:
    """Drop ids older than a day, and the oldest so one more fits under _MAX."""
    for key in [k for k, e in _seen.items() if now - e["at"] > _TTL_SECONDS]:
        _seen.pop(key, None)
    while len(_seen) >= _MAX:
        oldest = min(_seen, key=lambda k: _seen[k]["at"])
        _seen.pop(oldest, None)


def _claim(kind: str, request_id: str) -> Optional[Dict[str, Any]]:
    """None when the id is new (and now taken); else a copy of its entry."""
    now = time.time()
    with _lock:
        _prune(now)
        entry = _seen.get((kind, request_id))
        if entry is not None:
            return {**entry, "answer": copy.deepcopy(entry.get("answer"))}
        _seen[(kind, request_id)] = {"at": now, "state": "running", "answer": None, "error": None}
    return None


def _settle(kind: str, request_id: str, answer: Any = None, error: Optional[Tuple[int, Any]] = None) -> None:
    with _lock:
        entry = _seen.get((kind, request_id))
        if entry is None:  # pruned while running: keep it now
            entry = _seen[(kind, request_id)] = {"at": time.time()}
        entry.update(state="done", answer=copy.deepcopy(answer), error=error)


def run_once(kind: str, request_id: Optional[str], fn: Callable[[], Any],
             running: Callable[[], Any], label: str = "batch") -> Any:
    """Run fn() once per request_id. See the module docstring."""
    rid = (request_id or "").strip()
    if not rid:
        return fn()
    prior = _claim(kind, rid)
    if prior is not None:
        if prior["state"] == "running":
            logger.warning("[BATCH] The same %s request arrived again while it was still running (the browser "
                           "sent it again); it wasn't started a second time", label)
            return running()
        if prior.get("error"):
            status, detail = prior["error"]
            logger.warning("[BATCH] The same %s request arrived again; it was refused the first time, so it is "
                           "refused again (%s)", label, detail)
            raise HTTPException(status, detail)
        logger.warning("[BATCH] The same %s request arrived again after it had finished (the browser sent it "
                       "again); sent back the first run's result instead of running it again", label)
        answer = prior.get("answer")
        if isinstance(answer, dict):
            answer = {**answer, "repeat": True}
        return answer
    try:
        out = fn()
    except HTTPException as e:
        _settle(kind, rid, error=(e.status_code, e.detail))
        raise
    except BaseException:
        _settle(kind, rid, error=(500, "The batch stopped with an error. Check the log."))
        raise
    _settle(kind, rid, answer=out)
    return out


def reset() -> None:
    """Tests only."""
    with _lock:
        _seen.clear()
