"""MediUX creator ranking (stage 2, Quirk #250).

The user ranks up to 5 MediUX creators. Their sets come first among MediUX's
candidates, and an automated poster from a lower-ranked creator stays in the
retry queue until a better-ranked creator's set exists. Settings are read fresh
from the DB on every call (never ``_read_settings()``, Quirk #220).
"""
from typing import Any, Dict, List, Optional

from . import database as db

UNRANKED = 5
MAX_CREATORS = 5


def _mediux_settings() -> Dict[str, Any]:
    try:
        return ((db.get_ui_settings() or {}).get("mediux") or {})
    except Exception:
        return {}


def ranking() -> List[str]:
    raw = _mediux_settings().get("creatorRanking") or []
    out: List[str] = []
    if not isinstance(raw, list):
        return out
    for name in raw:
        name = str(name or "").strip().lower()
        if name and name not in out:
            out.append(name)
        if len(out) >= MAX_CREATORS:
            break
    return out


def retry_unranked() -> bool:
    return bool(_mediux_settings().get("retryUnranked", False))


def retry_unranked_days() -> int:
    try:
        days = int(_mediux_settings().get("retryUnrankedDays", 90))
    except (TypeError, ValueError):
        days = 90
    return max(1, min(365, days))


def rank_of(creator: Optional[str], rk: Optional[List[str]] = None) -> int:
    rk = ranking() if rk is None else rk
    name = str(creator or "").strip().lower()
    return rk.index(name) if name and name in rk else UNRANKED


def creator_label(creator: Optional[str], rk: Optional[List[str]] = None) -> str:
    """A creator's name for notifications with their place in the user's
    ranking (Settings -> Artwork sources): "Koltom (#3)". Just the name when the
    creator isn't ranked; "" when there's no name."""
    name = str(creator or "").strip()
    if not name:
        return ""
    r = rank_of(name, rk)
    return f"{name} (#{r + 1})" if r < UNRANKED else name


def order_sets(sets: Optional[List[dict]], rk: Optional[List[str]] = None) -> List[dict]:
    """Ranked creators' sets first, in rank order; Python's sort is stable, so the
    existing popularity/date order is kept inside each rank."""
    rk = ranking() if rk is None else rk
    sets = list(sets or [])
    if not rk:
        return sets
    return sorted(sets, key=lambda s: rank_of(s.get("creator"), rk))


def auto_pick_sets(sets: Optional[List[dict]], rk: Optional[List[str]] = None) -> List[dict]:
    """The sets MediUX (auto pick) may take pieces from: your ranked creators'
    sets in rank order. With no creators ranked (v1.9.139), the title's most
    popular set only, so a library set to MediUX still gets MediUX artwork
    before you rank anyone."""
    rk = ranking() if rk is None else rk
    sets = list(sets or [])
    if not rk:
        return sets[:1]
    return [s for s in order_sets(sets, rk) if rank_of(s.get("creator"), rk) < UNRANKED]


def auto_pick_card_sets(sets: Optional[List[dict]], rk: Optional[List[str]] = None) -> List[dict]:
    """Like auto_pick_sets, for title cards (v1.9.140): with no creators ranked,
    the most popular set that has title cards (sets come most popular first)."""
    rk = ranking() if rk is None else rk
    if rk:
        return auto_pick_sets(sets, rk)
    with_cards = [s for s in (sets or []) if s.get("title_cards")]
    return with_cards[:1]


def ranked_entries(sets: Optional[List[dict]], key: str, details: dict,
                   language_pref: str) -> List[dict]:
    """The ``key`` entries ("poster"/"backdrop") of ``sets`` in rank order, with the
    language-first rule applied inside each rank group, not across ranks."""
    from .poster_sources import _language_first
    rk = ranking()
    groups: Dict[int, List[dict]] = {}
    for s in order_sets(sets, rk):
        entry = s.get(key)
        if entry:
            groups.setdefault(rank_of(s.get("creator"), rk), []).append(entry)
    out: List[dict] = []
    for r in sorted(groups):
        out += _language_first(groups[r], details or {}, language_pref)
    return out


def rank_entries(entries: List[dict], details: dict, language_pref: str) -> List[dict]:
    """Same as ranked_entries for a flat list of poster entries (season posters)."""
    from .poster_sources import _language_first
    rk = ranking()
    groups: Dict[int, List[dict]] = {}
    for e in entries or []:
        groups.setdefault(rank_of(e.get("mediux_creator"), rk), []).append(e)
    out: List[dict] = []
    for r in sorted(groups):
        out += _language_first(groups[r], details or {}, language_pref)
    return out


def poster_rank(poster: Optional[dict], rk: Optional[List[str]] = None) -> int:
    if not poster or poster.get("source") != "mediux":
        return UNRANKED
    return rank_of(poster.get("mediux_creator"), rk)


def could_win(source: Optional[str], order: Optional[List[str]] = None) -> bool:
    """MediUX comes at or before ``source`` in the effective source order, so a
    better MediUX set could replace a poster from ``source``."""
    if order is None:
        from .poster_sources import source_order
        order = source_order()
    if not source or "mediux" not in order or source not in order:
        return False
    return order.index("mediux") <= order.index(source)


def wait_for(poster: Optional[dict], order: Optional[List[str]] = None,
             rk: Optional[List[str]] = None, unranked: Optional[bool] = None) -> bool:
    """Should an automated render that sent ``poster`` stay in the retry queue for a
    better-ranked creator? Needs a ranking, and MediUX at or before the poster's
    source in the order (the order rules: a ranked creator never beats an earlier
    source)."""
    rk = ranking() if rk is None else rk
    if not rk or not poster:
        return False
    if poster.get("has_text") is False:
        # MediUX posters always count as having text, so a textless pick (a textless
        # preset) can never be replaced by one.
        return False
    if not could_win(poster.get("source"), order):
        return False
    r = poster_rank(poster, rk)
    if r == 0:
        return False
    if r < UNRANKED:
        return True
    return retry_unranked() if unranked is None else bool(unranked)


def is_upgrade(poster: Optional[dict], sent_creator: Optional[str],
               rk: Optional[List[str]] = None) -> bool:
    """``poster`` is strictly better ranked than the creator that was sent."""
    rk = ranking() if rk is None else rk
    return poster_rank(poster, rk) < rank_of(sent_creator, rk)


def guard_blocks(req: Any, poster: Optional[dict]) -> bool:
    """A retry render must not upload ``poster``: ``mediux_guard`` (creator-only
    rows) needs a strictly better-ranked creator; ``mediux_no_downgrade`` (rows
    with another reason too) only refuses a lower-ranked one."""
    sent = getattr(req, "mediux_sent_creator", None)
    if getattr(req, "mediux_guard", False):
        return not is_upgrade(poster, sent)
    if getattr(req, "mediux_no_downgrade", False):
        return poster_rank(poster) > rank_of(sent)
    return False


def result_fields(poster: Optional[dict], sent: bool) -> Dict[str, Any]:
    """The creator keys a batch result carries (Task 3's retry_queue reads them)."""
    is_mdx = bool(poster) and poster.get("source") == "mediux"
    return {
        "mediux_wait": wait_for(poster),
        "mediux_creator": (poster.get("mediux_creator") or None) if is_mdx else None,
        "mediux_source": (poster or {}).get("source"),
        "mediux_sent": bool(sent),
    }


# ---------------------------------------------------------------------------
# Retry queue: the cheap check before rendering a creator-wait row
# ---------------------------------------------------------------------------

def _is_creator_only(item: Dict[str, Any]) -> bool:
    return bool(item.get("creator_wait")) and item.get("reason") == db.RETRY_REASON_MEDIUX_CREATOR


def _queued_days(item: Dict[str, Any]) -> float:
    from datetime import datetime, timezone
    raw = str(item.get("first_queued_at") or "")
    try:
        when = datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return 0.0
    return (datetime.now(timezone.utc) - when).total_seconds() / 86400


def precheck(item: Dict[str, Any]) -> str:
    """For a row waiting on a better MediUX creator: "clear" (the wait no longer
    applies, or the sent creator is now #1), "expire" (unranked wait past its day
    limit), "render" (MediUX's cached sets have a better-ranked poster that passes the
    preset's filter) or "skip" (nothing better yet). Reads only MediUX's 24 h cache;
    no TMDb calls and no render."""
    from .poster_sources import source_order
    rk = ranking()
    if not rk or "mediux" not in source_order():
        return "clear"
    sent_rank = rank_of(item.get("sent_creator"), rk)
    if not could_win(item.get("sent_source")):
        return "clear"
    if sent_rank == 0:
        return "clear"
    if sent_rank == UNRANKED:
        if not retry_unranked():
            return "clear"
        if _queued_days(item) > retry_unranked_days():
            return "expire"
    try:
        from . import mediux_client
        from .assets.selection import pick_poster
        from .tmdb_render import load_preset_context
        tmdb_id = (db.get_ids_for_rating_key(item["rating_key"]) or (None, None))[0]
        if not tmdb_id:
            return "skip"
        fetch = mediux_client.get_show_sets if item.get("media_type") == "tv" else mediux_client.get_movie_sets
        sets = fetch(int(tmdb_id)) or []
        better = [s["poster"] for s in order_sets(sets, rk)
                  if s.get("poster") and rank_of(s.get("creator"), rk) < sent_rank]
        flt = load_preset_context(item.get("template_id") or "", item.get("preset_id") or None,
                                  log_label="[RETRY]").poster_filter
        return "render" if pick_poster(better, flt) else "skip"
    except Exception as e:
        from .config import logger
        logger.debug("[RETRY] MediUX creator check failed for %s: %s", item.get("rating_key"), e)
        return "skip"


def before_retry(item: Dict[str, Any]) -> Optional[str]:
    """Run the check for a creator-only row and act on clear/expire. Returns the
    outcome when the caller should NOT render ("clear", "expire", "skip"), or None
    to render (also for rows with another reason, which render as before)."""
    if not _is_creator_only(item):
        return None
    outcome = precheck(item)
    if outcome == "render":
        return None
    from .config import logger
    key, title = item["rating_key"], item.get("title") or item["rating_key"]
    if outcome in ("clear", "expire"):
        db.remove_from_retry_queue(key)
        logger.info("[RETRY] %s: %s", title,
                    "waited the full time for a ranked MediUX creator; removed from the retry queue"
                    if outcome == "expire" else
                    "no longer waiting for a better MediUX creator; removed from the retry queue")
    return outcome


def retry_kwargs(item: Dict[str, Any]) -> Dict[str, Any]:
    """Extra arguments for the batch render of a retry row."""
    creator_only = _is_creator_only(item)
    return {"mediux_guard": creator_only,
            "mediux_no_downgrade": bool(item.get("creator_wait")) and not creator_only,
            "mediux_sent_creator": item.get("sent_creator")}


def after_retry(item: Dict[str, Any], result: Any, still_needs_retry: bool) -> bool:
    """Update the row from a retry render. ``still_needs_retry`` is the caller's
    existing ordinary-reason decision. Returns True when the row is resolved."""
    from . import retry_queue
    media_type = item.get("media_type", "movie")
    cp = retry_queue._creator_part(result, media_type) if isinstance(result, dict) else None
    wait = bool(cp.get("mediux_wait")) if cp is not None else bool(item.get("creator_wait"))
    if cp is not None and not cp.get("mediux_sent") and _is_creator_only(item):
        # Nothing better was uploaded. Keep waiting only while MediUX can still beat
        # the source the render picked (a source ahead of MediUX now wins: stop).
        wait = could_win(cp.get("mediux_source")) and could_win(item.get("sent_source"))
    if not still_needs_retry and not wait:
        db.resolve_retry_queue_item(item["rating_key"], "resolved")
        return True
    kw: Dict[str, Any] = {}
    if cp is not None and cp.get("mediux_sent"):
        kw = {"sent_creator": cp.get("mediux_creator"), "sent_source": cp.get("mediux_source")}
    nr = retry_queue._needs_retry_part(result, media_type) if isinstance(result, dict) else None
    if not still_needs_retry:
        reason: Optional[str] = ""  # the ordinary reason is done
    elif nr and nr.get("retry_reason") and item.get("reason") in (
            db.RETRY_REASON_MEDIUX_CREATOR, db.RETRY_REASON_NO_POSTER):
        # A creator-only row gained a real reason, or a no-poster row now has art
        # but still waits for something else (a logo, a textless poster).
        reason = nr.get("retry_reason")
    else:
        reason = None  # keep the stored reason (e.g. manual "waiting for textless")
    db.add_to_retry_queue(
        rating_key=item["rating_key"], media_type=media_type, library_id=item.get("library_id"),
        template_id=item["template_id"], preset_id=item.get("preset_id") or "",
        title=item.get("title"), reason=reason, creator_wait=wait, **kw)
    return False
