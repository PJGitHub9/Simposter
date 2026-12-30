# backend/send_outcome.py
"""What a "Send by plan now" reached. The poster pipeline runs for webhooks and
scans too, where nobody waits for an answer, so it returns nothing; a caller
that does wait collects each server's result here instead of saying "Sent." """

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

_current: "contextvars.ContextVar[Optional[List[Dict[str, Any]]]]" = contextvars.ContextVar("send_outcome", default=None)


@contextmanager
def collect() -> Iterator[List[Dict[str, Any]]]:
    out: List[Dict[str, Any]] = []
    token = _current.set(out)
    try:
        yield out
    finally:
        _current.reset(token)


def add(server_id: str, ok: bool, reason: Any = None) -> None:
    out = _current.get()
    if out is not None:
        out.append({"server_id": server_id, "ok": ok, "reason": str(reason or "")[:240]})


def add_result(server_id: str, result: Dict[str, Any]) -> None:
    """From a batch render's result (a movie, or a show with its seasons)."""
    if _current.get() is None:
        return
    subs = [r for r in result.get("results") or [] if isinstance(r, dict)] or [result]
    for r in subs:
        posters = [(e.get("server_id"), e.get("poster") or {}) for e in r.get("servers") or [] if isinstance(e, dict)]
        posters = [(sid, p) for sid, p in posters if sid and p.get("outcome")]
        for sid, p in posters:
            add(sid, p["outcome"] == "sent", p.get("reason"))
        if not posters:
            ok = (r.get("status") or result.get("status")) == "ok"
            add(server_id, ok, None if ok else r.get("error") or r.get("reason") or result.get("error"))


def summary(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """{status: done|partial|failed|skipped, reason, servers}: a server counts as
    reached when something arrived there and nothing failed."""
    from .media_server import get_server_label
    sent, failed = [], {}
    for e in entries:
        if not e["ok"]:
            failed.setdefault(e["server_id"], e["reason"] or "the log has the details")
        elif e["server_id"] not in sent:
            sent.append(e["server_id"])
    sent = [s for s in sent if s not in failed]
    names = lambda ids: [get_server_label(s) for s in ids]
    status = "skipped" if not entries else "done" if not failed else "partial" if sent else "failed"
    why = "; ".join(f"{get_server_label(s)}: {r}" for s, r in failed.items())
    return {"status": status, "reason": why or ("" if entries else "no poster was made"),
            "sent": names(sent), "failed": names(failed)}
