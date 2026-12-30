"""Turn a batch render result into retry-queue rows (Quirk #250).

Every automated enqueue site (batch, webhooks, auto-generate, the retry job) calls
``apply_result`` so they can't drift apart: it reads the ordinary ``needs_retry``
reason and the MediUX creator wait from one result and keeps both on one row.
"""
from typing import Any, Dict, Optional, Tuple

from . import database as db
from .config import logger


def _creator_part(result: Dict[str, Any], media_type: str) -> Optional[Dict[str, Any]]:
    """The result dict holding the MediUX creator keys: the movie result, or a TV
    show's series sub-result (a series-only TV render has them at the top level).
    None when the result carries no creator keys at all (cached resend/reuse)."""
    if media_type == "tv" and result.get("results"):
        part = next((r for r in result["results"] if r.get("is_series")), None)
    else:
        part = result
    if not part or "mediux_wait" not in part:
        return None
    return part


def _needs_retry_part(result: Dict[str, Any], media_type: str) -> Optional[Dict[str, Any]]:
    if media_type == "tv" and result.get("results"):
        return next((r for r in result["results"] if r.get("needs_retry")), None)
    return result if result.get("needs_retry") else None


def apply_result(result: Dict[str, Any], *, media_type: str, rating_key: str, library_id,
                 template_id: str, preset_id: str, title: Optional[str], log_tag: str) -> str:
    """Queue, update or remove ``rating_key`` from what ``result`` says. Returns
    "queued", "removed" or "unchanged"."""
    if not isinstance(result, dict) or not rating_key:
        return "unchanged"
    nr = _needs_retry_part(result, media_type)
    cp = _creator_part(result, media_type)
    reason = (nr.get("retry_reason") or "unknown") if nr else None
    wait = bool(cp.get("mediux_wait")) if cp else None
    sent = bool(cp and cp.get("mediux_sent"))
    existing = _existing(rating_key)

    if reason is None and not wait:
        if cp is None and existing and existing.get("creator_wait"):
            # Nothing in this result about the creator; the old wait stands.
            if existing.get("reason") == db.RETRY_REASON_MEDIUX_CREATOR:
                return "unchanged"
            # The ordinary reason cleared; keep the wait on its own.
            _upsert(rating_key, media_type, library_id, template_id, preset_id, title,
                    "", None, cp, sent)
            return "queued"
        if cp is None and not existing:
            return "unchanged"
        if existing:
            db.remove_from_retry_queue(rating_key)
            logger.info("%s Removed %s from the retry queue (nothing left to wait for)", log_tag, title or rating_key)
            return "removed"
        return "unchanged"

    _upsert(rating_key, media_type, library_id, template_id, preset_id, title,
            reason, wait, cp, sent)
    logger.info("%s Queued %s for retry (reason=%s%s)", log_tag, title or rating_key, reason or "-",
                f", waiting for a better MediUX creator than {cp.get('mediux_creator') or cp.get('mediux_source') or 'none'}"
                if wait else "")
    return "queued"


# Results that can change the retry queue. "no_poster_available" (no art on
# TMDb/Fanart yet) queues with reason "no_poster"; errors are left alone.
QUEUE_STATUSES = ("ok", "no_poster_available")


def nothing_to_draw(result: Any) -> bool:
    """No poster was made because the art isn't there (yet): none at all, or the
    design's fallback is "Leave the current poster". Not a failure."""
    return isinstance(result, dict) and (
        result.get("status") == "no_poster_available"
        or str(result.get("status") or "").startswith("skipped") and bool(result.get("needs_retry")))


def updates_queue(result: Any) -> bool:
    """True when ``result`` should go through ``apply_result``."""
    return isinstance(result, dict) and (result.get("status") in QUEUE_STATUSES or nothing_to_draw(result))


def retry_with(item: Dict[str, Any]) -> Tuple[str, str, bool]:
    """(template_id, preset_id, include_seasons) for a waiting title. A title that
    was queued with its own design (its plan's) follows that plan when the library's
    design has changed since; one queued with another design keeps it. Season
    posters go along only when the library takes them from this design."""
    template_id, preset_id = item["template_id"], item["preset_id"]
    key, lib = item["rating_key"], item.get("library_id") or None
    is_tv = item.get("media_type") == "tv"
    server_id = db.get_server_id_for_rating_key(key) or "plex-1"
    if item.get("from_plan") and item.get("reason") != db.RETRY_REASON_MANUAL_TEXTLESS:
        from . import design_preset
        now = design_preset.for_title(server_id, key, lib, is_tv)
        if now and (now["template_id"], now["preset_id"]) != (template_id, preset_id):
            logger.info("[RETRY] %s: its design is now %s (was %s)", item.get("title") or key, now["preset_id"], preset_id)
            template_id, preset_id = now["template_id"], now["preset_id"]
    seasons = is_tv
    if is_tv:
        from . import piece_plan
        pick = piece_plan.season(server_id, key, lib, True)
        seasons = pick["source"] == "series" or (
            pick["source"] == "design" and (pick["template_id"], pick["preset_id"]) == (template_id, preset_id))
    return template_id, preset_id, seasons


def queue_no_poster(result: Dict[str, Any], *, enabled: bool, media_type: str, rating_key: str,
                    library_id, template_id: str, preset_id: str, title: Optional[str],
                    log_tag: str) -> str:
    """A title with no poster art on TMDb/Fanart yet: queue it (reason "no_poster")
    when "Retry until template met" is on, so the retry job tries again. Otherwise
    say plainly that nothing will retry it. Returns what ``apply_result`` returns."""
    name = title or rating_key
    if not enabled:
        logger.info("%s %s has no poster art yet; the retry queue is off, so it won't be tried again "
                    "automatically (turn on Retry until template met)", log_tag, name)
        return "unchanged"
    try:
        return apply_result(result, media_type=media_type, rating_key=rating_key, library_id=library_id,
                            template_id=template_id, preset_id=preset_id, title=title, log_tag=log_tag)
    except Exception as e:  # never let the queue break the caller
        logger.debug("%s Failed to queue %s for retry: %s", log_tag, name, e)
        return "unchanged"


def batch_updates_queue(req: Any) -> bool:
    """A Batch Edit only changes the retry queue when it can upload something; a
    save-only run leaves the server's poster (and so the queue) as it was."""
    return bool(getattr(req, "send_to_plex", False) or (getattr(req, "targets", None) or []))


def _existing(rating_key: str) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        r = conn.execute("SELECT * FROM poster_retry_queue WHERE rating_key = ?", (rating_key,)).fetchone()
    return dict(r) if r else None


def _upsert(rating_key, media_type, library_id, template_id, preset_id, title,
            reason, wait, cp, sent) -> None:
    kw: Dict[str, Any] = {}
    if sent and cp is not None:
        kw = {"sent_creator": cp.get("mediux_creator"), "sent_source": cp.get("mediux_source")}
    try:
        from . import design_preset
        plan = design_preset.for_title(db.get_server_id_for_rating_key(rating_key), rating_key, library_id or None,
                                       media_type == "tv")
        kw["from_plan"] = bool(plan and plan["template_id"] == (template_id or "uniformlogo") and plan["preset_id"] == preset_id)
    except Exception as e:
        logger.debug("[RETRY] Design lookup failed for %s: %s", rating_key, e)
    title = title or db.get_title_for_rating_key(rating_key)[0]
    # None here means the result had no ordinary reason: clear it ("").
    if reason is None:
        reason = ""
    db.add_to_retry_queue(
        rating_key=rating_key, media_type=media_type, library_id=str(library_id or ""),
        template_id=template_id, preset_id=preset_id or "", title=title, reason=reason,
        creator_wait=wait, **kw)
