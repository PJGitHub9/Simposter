"""Names for the log lines that say an image was sent (v2.2.0-beta.32).

The media server clients name what they sent by looking the item up in the scan
cache. Episodes aren't in that cache, so every title card was logged as
"untitled item" (1,200 of those a day on one server). The code that sends a
title card says which episode it is with `with log_labels.item("Show S01E02"):`
and the client's log line uses that name.
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Iterator, Optional

_local = threading.local()


@contextmanager
def item(label: Optional[str]) -> Iterator[None]:
    previous = getattr(_local, "label", None)
    _local.label = label or previous
    try:
        yield
    finally:
        _local.label = previous


def current() -> Optional[str]:
    return getattr(_local, "label", None)


def name_for(item_id) -> str:
    """The name to log for an item: the label set by the caller, else its title
    from the scan cache, else "item <id>"."""
    label = current()
    if label:
        return label
    try:
        from . import database as db
        title, year = db.get_title_for_rating_key(str(item_id))
        if title:
            title = str(title)
            if year and not title.rstrip().endswith(f"({year})"):
                title = f"{title} ({year})"
            return title
    except Exception:
        pass
    return f"item {item_id}"


def took(started: float) -> str:
    """'0.4 s' since `started` (time.monotonic())."""
    return f"{max(0.0, time.monotonic() - started):.1f} s"
