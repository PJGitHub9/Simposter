from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import FileResponse
from typing import Optional, List
from pydantic import BaseModel
from pathlib import Path
import os
import time

from .. import database as db
from ..config import settings, logger

router = APIRouter()


class PosterStatusRequest(BaseModel):
    rating_keys: Optional[List[str]] = None
    library_id: Optional[str] = None


@router.get("/poster-history")
def api_poster_history(
    library_id: Optional[str] = Query(default=None),
    template_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
):
    """
    Return poster history records (local saves / Plex sends).
    Supports filtering by library, template, action, and limit.
    """
    records = db.get_poster_history(
        library_id=library_id,
        template_id=template_id,
        action=action,
        limit=limit,
    )
    return {"records": records}


@router.post("/poster-status")
def api_poster_status(payload: PosterStatusRequest):
    """Return latest sent/saved status per rating key (optionally filtered by library)."""
    status = db.get_poster_status(
        library_id=payload.library_id,
        rating_keys=payload.rating_keys,
    )
    return {"status": status}


@router.get("/poster-history/{history_id}/preview")
def api_poster_history_preview(history_id: int):
    """
    Serve the saved poster file for a history record.
    Priority: 1) saved thumbnail, 2) save_path file, 3) 404
    """
    record = db.get_poster_history_by_id(history_id)

    if not record:
        raise HTTPException(status_code=404, detail="History record not found")

    # First try thumbnail_path (historical snapshot)
    thumbnail_path = record.get("thumbnail_path")
    save_path = record.get("save_path")

    # Determine which file to serve (prefer thumbnail)
    file_to_serve = None
    if thumbnail_path:
        thumb = Path(thumbnail_path)
        if thumb.exists():
            file_to_serve = thumb
    if not file_to_serve and save_path:
        saved = Path(save_path)
        if saved.exists():
            file_to_serve = saved

    if not file_to_serve:
        raise HTTPException(status_code=404, detail="No saved file for this record")

    # Security: Ensure the file is within allowed directories
    allowed_roots = [
        Path(settings.CONFIG_DIR).resolve(),
        Path(settings.OUTPUT_ROOT).resolve() if hasattr(settings, 'OUTPUT_ROOT') else None,
        Path(settings.SETTINGS_DIR).resolve(),
    ]
    allowed_roots = [r for r in allowed_roots if r is not None]

    try:
        resolved_path = file_to_serve.resolve()
        is_allowed = any(
            resolved_path.is_relative_to(root)
            for root in allowed_roots
        ) and resolved_path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        if not is_allowed:
            logger.warning(f"[HISTORY] Attempted to access file outside allowed directories: {file_to_serve}")
            raise HTTPException(status_code=403, detail="Access denied")
    except Exception as e:
        logger.error(f"[HISTORY] Error resolving path {file_to_serve}: {e}")
        raise HTTPException(status_code=400, detail="Invalid file path")

    # Determine media type
    suffix = file_to_serve.suffix.lower()
    media_type = "image/jpeg"
    if suffix == ".png":
        media_type = "image/png"
    elif suffix == ".webp":
        media_type = "image/webp"

    return FileResponse(
        path=str(file_to_serve),
        media_type=media_type,
        filename=file_to_serve.name
    )


@router.get("/poster-history/{history_id}/card/{index}")
def api_poster_history_card(history_id: int, index: int):
    """One of a title card History line's previews (v2.2.0-beta.28), 0 = first."""
    from .. import history_cards
    record = db.get_poster_history_by_id(history_id)
    if not record:
        raise HTTPException(status_code=404, detail="History record not found")
    path = history_cards.card_path(record.get("card_previews_raw"), index)
    if path is None:
        raise HTTPException(status_code=404, detail="No preview for this card")
    return FileResponse(path=str(path), media_type="image/jpeg", filename=path.name)


# ============================================================================
# Poster Retry Queue endpoints
# ============================================================================

@router.get("/retry-queue")
def api_get_retry_queue(include_resolved: bool = Query(default=False)):
    """Return the poster retry queue for UI display."""
    items = db.get_retry_queue(include_resolved=include_resolved)
    for i in items:  # rows from before v2.3.0-beta.4 can have no title
        i["title"] = i.get("title") or db.get_title_for_rating_key(str(i["rating_key"]))[0] or ""
    count = db.get_retry_queue_count()
    # When the retry job runs next (None when retrying is off), shown above the table.
    next_run = None
    try:
        from .. import scheduler as sched
        retry_on = bool(((db.get_ui_settings() or {}).get("automation") or {}).get("retryUntilTemplateMet"))
        job = sched._scheduler.get_job(sched._retry_job_id) if (retry_on and sched._scheduler) else None
        if job and job.next_run_time:
            next_run = job.next_run_time.isoformat()
    except Exception:
        pass
    return {"items": items, "pending_count": count, "next_run": next_run}


@router.delete("/retry-queue/{rating_key}")
def api_remove_retry_item(rating_key: str):
    """Manually remove an item from the retry queue (dismiss)."""
    db.remove_from_retry_queue(rating_key)
    return {"status": "ok"}


class AddRetryQueueRequest(BaseModel):
    rating_key: str
    media_type: str = "movie"  # "movie" | "tv"
    library_id: Optional[str] = None
    template_id: str
    preset_id: str
    title: Optional[str] = None
    reason: str = db.RETRY_REASON_MANUAL_TEXTLESS


@router.post("/retry-queue")
def api_add_retry_item(payload: AddRetryQueueRequest):
    """Manually queue an item for retry (e.g. from the manual editor, when no textless
    poster exists yet) — reuses the same upsert every automatic path uses. `reason` stays
    open rather than hardcoded so a future manual trigger can reuse this endpoint without
    a schema change; only the manual-textless case is wired to a real resolution check
    today (see require_textless_poster in schemas.py)."""
    db.add_to_retry_queue(
        rating_key=payload.rating_key,
        media_type=payload.media_type,
        library_id=payload.library_id,
        template_id=payload.template_id,
        preset_id=payload.preset_id,
        title=payload.title,
        reason=payload.reason,
    )
    return {"status": "ok"}


@router.post("/retry-queue/{rating_key}/retry-now")
def api_retry_now(rating_key: str):
    """Immediately retry a single queued item."""
    from ..api.batch import process_single_movie_poster, process_single_tv_show_poster
    from ..scheduler import _run_poster_retry

    items = db.get_retry_queue()
    item = next((i for i in items if i["rating_key"] == rating_key), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found in retry queue")

    ui = db.get_ui_settings() or {}
    send_logos = bool(ui.get("plex", {}).get("sendLogosToPlex", False))
    media_type = item.get("media_type", "movie")
    title = item.get("title", rating_key)

    from .. import poster_mode
    mode = poster_mode.gate(db.get_server_id_for_rating_key(rating_key) or "plex-1", rating_key,
                            item.get("library_id") or None, media_type == "tv")
    if mode != "full":
        db.remove_from_retry_queue(rating_key)
        logger.info("[RETRY] Removed %s from the retry queue (poster mode: %s)", title, mode)
        return {"status": "skipped", "reason": f"poster mode: {mode}", "resolved": True}

    from .. import mediux_ranking
    _pre = mediux_ranking.before_retry(item)
    if _pre is not None:
        if _pre == "skip":
            return {"status": "skipped", "resolved": False,
                    "reason": "No set from a better MediUX creator yet"}
        return {"status": "skipped", "resolved": True,
                "reason": "No longer waiting for a better MediUX creator"}

    from .. import kept, retry_queue
    template_id, preset_id, include_seasons = retry_queue.retry_with(item)
    _keep = kept.skips_retry(item, db.get_server_id_for_rating_key(rating_key) or "plex-1")
    if _keep and not (media_type == "tv" and include_seasons):
        db.remove_from_retry_queue(rating_key)
        return {"status": "skipped", "reason": "You kept the poster you sent", "resolved": True}
    db.update_retry_attempt(rating_key)
    _retry_start = time.time()
    require_textless_poster = item.get("reason") == db.RETRY_REASON_MANUAL_TEXTLESS
    logger.info("[RETRY] Manual retry-now for %s [%s] (%s)", rating_key, title, media_type)
    try:
        if media_type == "tv":
            result = process_single_tv_show_poster(
                rating_key=rating_key,
                template_id=template_id,
                preset_id=preset_id,
                send_to_plex=True,
                library_id=item.get("library_id", ""),
                labels=[],
                include_seasons=include_seasons,
                source="auto_generate",
                send_logos_to_plex=send_logos,
                send_only_if_ideal=True,
                require_textless_poster=require_textless_poster,
                include_series=not _keep,
                **mediux_ranking.retry_kwargs(item),
            )
            # A dict without a populated "results" list means the render errored out
            # before producing per-season results (e.g. no poster art available at
            # all yet, or a transient failure) -- treat that as "still needs retry,"
            # matching scheduler.py's automatic retry job. Without this fallback,
            # any(...) over an empty list is False, which would incorrectly mark a
            # show that never even got to season-level processing as "resolved."
            if isinstance(result, dict) and result.get("results"):
                still_needs_retry = any(r.get("needs_retry", True) for r in result["results"])
            else:
                still_needs_retry = True
        else:
            result = process_single_movie_poster(
                rating_key=rating_key,
                template_id=template_id,
                preset_id=preset_id,
                send_to_plex=True,
                library_id=item.get("library_id", ""),
                labels=[],
                source="auto_generate",
                send_logos_to_plex=send_logos,
                send_only_if_ideal=True,
                require_textless_poster=require_textless_poster,
                **mediux_ranking.retry_kwargs(item),
            )
            still_needs_retry = result.get("needs_retry", True) if isinstance(result, dict) else True

        if mediux_ranking.after_retry(item, result, still_needs_retry):
            still_needs_retry = False
        else:
            still_needs_retry = True

        _elapsed = time.time() - _retry_start
        logger.info(
            "[RETRY] Manual retry-now for %s [%s] done in %.1fs — %s",
            rating_key, title, _elapsed, "resolved" if not still_needs_retry else "still pending"
        )
        return {"status": "ok", "resolved": not still_needs_retry}
    except Exception as e:
        logger.warning("[RETRY] Manual retry-now for %s [%s] failed after %.1fs: %s", rating_key, title, time.time() - _retry_start, e)
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Posters changed outside Simposter (backend/poster_drift.py)
# ============================================================================

class PosterDriftConfigRequest(BaseModel):
    action: str


def _current_poster_path(server_id: str, rating_key: str, is_tv: bool):
    """The poster the last scan downloaded for this item (no server call)."""
    try:
        if is_tv and server_id != "plex-1":
            from .tv_shows import fetch_and_cache_tv_poster
            path = fetch_and_cache_tv_poster(rating_key)
            if path:
                return path
        from .movies import fetch_and_cache_poster
        return fetch_and_cache_poster(rating_key)
    except Exception:
        return None


@router.get("/poster-drift")
def api_get_poster_drift():
    from .. import poster_drift
    return {
        "action": poster_drift.get_action(),
        "actions": list(poster_drift.ACTIONS),
        "tracked": poster_drift.tracked_count(),
        # v1.9.69: title cards changed outside Simposter are listed too.
        "items": poster_drift.list_drifted() + _title_card_changes(),
    }


def _title_card_changes():
    try:
        from .. import title_cards
        return title_cards.changed_list()
    except Exception:
        return []


@router.post("/poster-drift/config")
def api_set_poster_drift_config(req: PosterDriftConfigRequest):
    from .. import poster_drift
    try:
        return {"action": poster_drift.set_action(req.action)}
    except ValueError as e:
        raise HTTPException(400, str(e))


def _drift_asset(asset: Optional[str]) -> str:
    from .. import poster_drift
    asset = (asset or "poster").lower()
    if asset not in poster_drift.ASSET_TYPES:
        raise HTTPException(400, f"asset must be one of {', '.join(poster_drift.ASSET_TYPES)}")
    return asset


def _current_art_path(asset: str, server_id: str, rating_key: str, is_tv: bool):
    """The poster/logo/backdrop the last scan downloaded (no server call)."""
    if asset == "poster":
        return _current_poster_path(server_id, rating_key, is_tv)
    try:
        from .movies import _logo_cache_path, _art_cache_path
        return (_logo_cache_path if asset == "logo" else _art_cache_path)(rating_key)
    except Exception:
        return None


@router.get("/poster-drift/keys")
def api_poster_drift_keys():
    """Items currently marked as changed outside Simposter, for grid badges."""
    from .. import poster_drift
    return {"items": poster_drift.drifted_keys()}


@router.get("/poster-drift/{server_id}/{rating_key}/sent")
def api_poster_drift_sent_copy(server_id: str, rating_key: str, asset: str = "logo"):
    """The logo/backdrop Simposter last sent to this item (posters: use the
    resend cache preview instead)."""
    from .. import poster_drift
    if asset == "title_card":
        from fastapi import Response
        from .. import title_cards
        data = title_cards.sent_image(server_id, rating_key)
        if not data:
            raise HTTPException(404, "This card no longer follows a set")
        return Response(content=data, media_type="image/png" if data[1:4] == b"PNG" else "image/jpeg",
                        headers={"Cache-Control": "private, max-age=300"})
    asset = _drift_asset(asset)
    if asset == "poster":
        raise HTTPException(400, "Posters use /api/render-cache/{rating_key}/preview")
    path = poster_drift.sent_copy_path(server_id, rating_key, asset)
    if not path.exists():
        raise HTTPException(404, "No saved copy")
    data = path.read_bytes()
    media_type = "image/png" if data[1:4] == b"PNG" else "image/jpeg"
    return FileResponse(str(path), media_type=media_type, headers={"Cache-Control": "no-cache"})


@router.post("/poster-drift/{server_id}/{rating_key}/resend")
def api_poster_drift_resend(server_id: str, rating_key: str, asset: str = "poster"):
    """Put Simposter's last poster/logo/backdrop back on the server."""
    from .. import poster_drift
    if asset == "title_card":
        from .. import title_cards
        if not title_cards.resend_changed(server_id, rating_key):
            raise HTTPException(502, "Couldn't put the card back: it no longer follows a set with this card, "
                                     "or the upload failed (see the log).")
        return {"status": "ok"}
    asset = _drift_asset(asset)
    if asset == "poster":
        mode, season_index = poster_drift.poster_mode_for(server_id, rating_key)
        if mode == "leave_alone":
            raise HTTPException(409, "This title is set to Don't touch, so Simposter doesn't put its poster back.")
        if mode == "overlay_only":
            # Overlay-only: the server's poster is the other app's; keep it as
            # the clean copy and draw the overlays on it again.
            from .. import overlay_only
            res = overlay_only.on_external_poster(server_id, rating_key, season_index)
            if res.get("status") != "ok":
                raise HTTPException(502, f"Couldn't put the overlays back: {res.get('reason') or 'see the log'}")
            return {"status": "ok"}
    if not poster_drift.resend(server_id, rating_key, asset):
        raise HTTPException(502, f"Couldn't re-send: no saved {asset} for this item, or the upload failed (see the log).")
    return {"status": "ok"}


@router.post("/poster-drift/{server_id}/{rating_key}/dismiss")
def api_poster_drift_dismiss(server_id: str, rating_key: str, asset: str = "poster"):
    """Keep the server's version and stop reporting it."""
    from .. import poster_drift
    if asset == "title_card":
        from .. import title_cards
        title_cards.dismiss_changed(server_id, rating_key)
        return {"status": "ok"}
    asset = _drift_asset(asset)
    path = _current_art_path(asset, server_id, rating_key, poster_drift._is_tv(rating_key))
    poster_drift.dismiss(server_id, rating_key, path, asset)
    return {"status": "ok"}
