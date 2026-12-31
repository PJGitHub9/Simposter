"""v2.2.0-beta.33: a memo for lookups that an Overlay Refresh run repeats.

A scheduled run checks ~1,900 movie copies and ~20,000 title cards, and each
check read the same presets, overlays and settings again, each time with a new
SQLite connection (pj's log: ~190 ms per unchanged movie, most of it that).

Inside `active()` (one run, in the run's own thread) the lookups wired to this
module are read once and then served from memory. Outside a run nothing is
kept, so the UI, webhooks and every other path read fresh values as before.

A write to what is memoized (a preset, an overlay, the settings) calls
`invalidate()`, which drops every run's memo, so a run never keeps using a
value someone changed while it ran. Entries also expire after TTL_SECONDS as a
safety net for writes that don't go through those functions.

Values handed out are the cached objects themselves; callers that could
change them store something they can rebuild (database rows) or copy on read
(see `get_or_load(copy=...)`)."""
import contextlib
import contextvars
import copy as _copy
import threading
import time
from typing import Any, Callable, Dict, Hashable, Optional, Tuple

TTL_SECONDS = 300.0

_generation = 0
_generation_lock = threading.Lock()


class _Memo:
    __slots__ = ("data", "generation", "lock", "hits", "misses")

    def __init__(self) -> None:
        self.data: Dict[Hashable, Tuple[float, Any, Any]] = {}
        self.generation = _generation
        self.lock = threading.Lock()
        self.hits = 0
        self.misses = 0


_ACTIVE: "contextvars.ContextVar[Optional[_Memo]]" = contextvars.ContextVar("simposter_run_cache", default=None)


@contextlib.contextmanager
def active():
    """Memoize the wired lookups for the rest of this block (one run). Nested
    blocks share the outer run's memo."""
    if _ACTIVE.get() is not None:
        yield _ACTIVE.get()
        return
    memo = _Memo()
    token = _ACTIVE.set(memo)
    try:
        yield memo
    finally:
        _ACTIVE.reset(token)


@contextlib.contextmanager
def fresh():
    """No memo inside this block, even in a run: for a read that is changed
    and saved back (a stale read would undo someone's newer write)."""
    token = _ACTIVE.set(None)
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def is_active() -> bool:
    return _ACTIVE.get() is not None


def invalidate() -> None:
    """Something memoized was written: every run reads it again."""
    global _generation
    with _generation_lock:
        _generation += 1


def get_or_load(key: Hashable, loader: Callable[[], Any], copy: bool = False, version: Any = None) -> Any:
    """loader() outside a run. Inside one, the value loaded the first time for
    `key` (None included; an exception is not kept). `copy`: hand out a deep
    copy each time, for values callers may change. `version`: a value kept
    with the entry; a different one loads again and replaces it (one entry per
    key, so a big value is never kept twice)."""
    memo = _ACTIVE.get()
    if memo is None:
        return loader()
    now = time.monotonic()
    with memo.lock:
        if memo.generation != _generation:
            memo.data.clear()
            memo.generation = _generation
        hit = memo.data.get(key)
        if hit is not None and hit[2] == version and now - hit[0] < TTL_SECONDS:
            memo.hits += 1
            return _copy.deepcopy(hit[1]) if copy else hit[1]
        memo.misses += 1
        loaded_at_generation = memo.generation
    value = loader()
    with memo.lock:
        # A write while loading: don't keep what may already be old.
        if memo.generation == loaded_at_generation == _generation:
            memo.data[key] = (now, value, version)
    return _copy.deepcopy(value) if copy else value
