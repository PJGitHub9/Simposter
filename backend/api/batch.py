from fastapi import APIRouter, HTTPException
from ..schemas import BatchRequest, MovieBatchRequest, TVShowBatchRequest
from ..config import settings, plex_remove_label, plex_add_label, get_label_to_add, logger, get_movie_tmdb_id, get_movie_folder_name, get_media_folder_name, save_render_cache_by_tmdb, load_render_cache_by_tmdb, load_render_cache_info_by_tmdb, get_reuse_cached_poster_days
from ..config import load_presets
from .notifications import send_batch_notification, send_apprise_notification, start_batch_progress_notification, update_batch_progress_notification, complete_batch_progress_notification
import time
from ..tmdb_client import get_images_for_movie, get_movie_details, get_tv_show_details, get_tv_external_ids
from ..rendering import render_poster_image, render_with_overlay_cache, fetch_logo_for_upload
from io import BytesIO
import requests
from backend.assets.selection import map_logo_mode_to_preference
from ..tmdb_render import (
    fetch_tv_series_images, series_set_id_for_seasons,
    NoPosterAvailableError, PresetContext, load_preset_context, select_movie_assets,
    select_tv_series_assets, select_tv_season_assets,
)
from dataclasses import replace as _dc_replace
from .movies import fetch_and_cache_poster
from .tv_shows import plex_session, plex_headers, extract_tmdb_id_from_metadata, extract_tvdb_id_from_metadata
from .save import embed_library_metadata
from ..save_paths import SaveContext, resolve_save_path, resolve_library_label, save_or_cache_render, save_to_asset_folder_on_send_enabled
from datetime import datetime, timezone
from PIL import Image, PngImagePlugin
from .. import database as db
from .. import mediux_ranking, retry_queue, batch_runs
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel
from .batch_shared import (  # noqa: F401  (moved out of batch.py; re-exported so old imports keep working)
    batch_status,
    batch_status_lock,
    _update_batch_status,
    _is_batch_cancel_requested,
    _server_type_label,
    _requested_servers,
    _report_unreported,
    _after_synced_logos,
    _report_logo,
    _retry_reason,
    _cached_render_info,
    _log_reuse_retry,
    _MANUAL_SOURCES,
    reused_poster_retry,
    _record_overlay_send,
    _per_server_poster,
)
from .batch_render import (  # noqa: F401  (moved out of batch.py; re-exported so old imports keep working)
    _resend_cached_bytes_for_tv,
    _render_and_save_poster,
)
from .batch_tv import (  # noqa: F401  (moved out of batch.py; re-exported so old imports keep working)
    _process_single_tv_show,
    _ReqPosterFallbacks,
    _render_tv_series_poster,
    _list_show_seasons,
    _render_all_tv_seasons,
)
from .batch_movie import (  # noqa: F401  (moved out of batch.py; re-exported so old imports keep working)
    _resend_cached_bytes_for_movie,
    _process_single_movie,
)

router = APIRouter()


@router.post("/batch-cancel")
def api_batch_cancel():
    """Requests a graceful stop of the currently-running batch. Can't
    interrupt whatever item(s) are already mid-render/mid-upload -- Python
    threads can't be forcibly killed -- but every item that hasn't started
    real work yet bails out immediately via the cancel-request check at the
    very top of _process_single_movie()/_process_single_tv_show(), so a
    large batch winds down quickly (within roughly one in-flight item's
    remaining render time) rather than working through its whole queue.
    Only one batch runs globally at a time (batch_status is one shared dict,
    not per-run), so there's nothing to identify beyond "the current one"."""
    with batch_status_lock:
        if batch_status.get("state") != "running":
            raise HTTPException(400, "No batch is currently running")
        batch_status["cancel_requested"] = True
    logger.info("[BATCH] Stop requested -- finishing in-flight item(s), skipping the rest")
    return {"status": "cancel_requested"}


class BatchThumbPreviewRequest(BaseModel):
    rating_key: Optional[str] = None
    template_id: str
    preset_id: Optional[str] = None
    is_tv: bool = False
    options: dict = {}
    thumb_preset_id: Optional[str] = None
    tmdb_id: Optional[int] = None  # Template Manager's TMDb-sourced preview item (no rating key)
    title: Optional[str] = None
    year: Optional[str] = None


@router.post("/batch-thumb-preview")
def api_batch_thumb_preview(req: BatchThumbPreviewRequest):
    """Batch Edit's thumb art preview (v1.9.76): what Send thumb art would render for one title."""
    from .. import batch_art
    try:
        out = batch_art.preview_thumb(req.rating_key, req.template_id, req.preset_id, req.is_tv, req.options,
                                      thumb_preset_id=req.thumb_preset_id, tmdb_id=req.tmdb_id,
                                      title=req.title, year=req.year)
    except Exception as e:
        logger.warning("[BATCH] Thumb art preview for %s failed: %s", req.rating_key, e)
        raise HTTPException(status_code=500, detail="Thumb art preview failed")
    if out.get("error"):
        raise HTTPException(status_code=404, detail=out["error"])
    return out


class LogoPickRequest(BaseModel):
    tmdb_id: int
    is_tv: bool = False
    options: dict = {}
    poster: bool = False  # the poster's logo (editors), not a title card's or thumb art's
    template_id: Optional[str] = None
    preset_id: Optional[str] = None


@router.post("/logo-pick")
def api_logo_pick(req: LogoPickRequest):
    """The logo a preset's logo choice picks for a title (pr-116 edits): the
    Thumb art and title card designers start on it, as batch sends and
    title cards use it. {"url": str | None}."""
    from .. import batch_art
    try:
        if req.poster:
            return {"url": batch_art.poster_logo_url(req.tmdb_id, req.is_tv, req.options, req.template_id, req.preset_id)}
        return {"url": batch_art.pick_logo_url(batch_art._images(req.tmdb_id, req.is_tv), req.options)}
    except HTTPException as e:  # no TMDb API key, or TMDb has no such title: no logo to pick
        logger.info("[BATCH] Logo pick for tmdb %s: TMDb unavailable (%s)", req.tmdb_id, e.detail)
        return {"url": None}
    except Exception as e:
        logger.warning("[BATCH] Logo pick for tmdb %s failed: %s", req.tmdb_id, e)
        raise HTTPException(status_code=500, detail="Logo pick failed")


@router.get("/batch-runs")
def api_batch_runs(media_type: str = "movie", library_id: Optional[str] = None, server_id: Optional[str] = None):
    """Recent Batch Edit runs for one library, newest first (no item list)."""
    if media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    return {"runs": batch_runs.list_runs(media_type, library_id or None, server_id or "plex-1")}


@router.get("/batch-runs/{run_id}")
def api_batch_run(run_id: int):
    """One Batch Edit run with its per-item summary."""
    run = batch_runs.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.get("/batch-progress")
def api_batch_progress():
    """Return current batch operation progress."""
    with batch_status_lock:
        return dict(batch_status)


def _save_overlay_only_local(req, image_bytes: bytes, rating_key: str, library_id, title: str, year,
                             is_tv: bool, season_index) -> Optional[str]:
    """Save an overlay-only poster to disk through the same SaveContext/format
    settings a full render uses. Returns the path, or None on failure."""
    try:
        import io, json as _json
        from .save import get_output_format_settings
        fmt = get_output_format_settings()
        library_label = resolve_library_label(library_id) if library_id else ""
        ctx = SaveContext(media_type="tv-show" if is_tv else "movie", title=title or rating_key,
                          year=int(year) if year else None, rating_key=rating_key, library_label=library_label,
                          season=season_index if is_tv else None, folder_name=None)
        path = resolve_save_path(ctx, fmt["ext"], batch_subfolder=getattr(req, "batch_subfolder", None))
        path.parent.mkdir(parents=True, exist_ok=True)
        img = embed_library_metadata(Image.open(io.BytesIO(image_bytes)), library_id, library_label, title or "",
                                     str(year) if year else None)
        meta = {"simposter_library_id": str(library_id or ""), "simposter_library_name": str(library_label or ""),
                "simposter_movie_title": str(title or ""), "simposter_movie_year": str(year or ""),
                "simposter_rating_key": str(rating_key or ""), "simposter_is_tv": "1" if is_tv else "0"}
        if fmt["pil_format"] == "PNG":
            info = PngImagePlugin.PngInfo()
            for k, v in meta.items():
                info.add_text(k, v)
            img.save(str(path), "PNG", pnginfo=info, compress_level=fmt["quality"])
        elif fmt["pil_format"] == "WEBP":
            img.convert("RGB").save(str(path), "WEBP", quality=fmt["quality"])
        else:
            rgb = img.convert("RGB")
            exif = rgb.getexif()
            exif[0x9286] = _json.dumps(meta).encode("utf-8")
            rgb.save(str(path), "JPEG", quality=fmt["quality"], exif=exif.tobytes(), subsampling=0)
        logger.info("[BATCH] Saved locally (overlay-only): %s", path)
        return str(path)
    except Exception as e:
        logger.warning("[BATCH] Saving overlay-only poster for %s failed: %s", rating_key, e)
        return None


def _batch_poster_mode_item(idx, rating_key, req, is_tv_batch, fn, *args):
    """The poster (below), then the backdrop and Thumb Art when ticked (v1.9.71)."""
    result = _batch_poster_mode_item_poster(idx, rating_key, req, is_tv_batch, fn, *args)
    try:
        from .. import batch_art
        if batch_art.wanted(req) and isinstance(result, dict) and result.get("status") in (
                "ok", "skipped_overlay_only") and not _is_batch_cancel_requested():
            base_options = args[3] if len(args) > 3 and isinstance(args[3], dict) else {}
            result["extras"] = batch_art.send_extras(rating_key, req, is_tv_batch, base_options)
    except Exception as e:
        logger.warning("[BATCH] Backdrop/thumb art step failed for %s: %s", rating_key, e)
    return result


def _batch_poster_mode_item_poster(idx, rating_key, req, is_tv_batch, fn, *args):
    """Run one Batch Edit item through the poster mode gate: Leave alone titles
    are skipped (unless req.include_leave_alone), Overlay only titles get the
    preset's overlays on their clean copy (to the servers the batch sends to),
    everything else takes the normal full render `fn(*args)`."""
    try:
        from .. import poster_mode, overlay_only
        server_id = db.get_server_id_for_rating_key(rating_key) or "plex-1"
        # The item's own library (a merged title can be shown under another
        # server's copy than the batch's library belongs to).
        own_lib = db.get_library_id_for_rating_key(rating_key) or req.library_id
        mode = poster_mode.gate(server_id, rating_key, None, is_tv_batch)
    except Exception as e:
        logger.warning("[BATCH] Poster mode lookup failed for %s, treating it as Full: %s", rating_key, e)
        mode = "full"
    if mode == "full":
        return fn(*args)
    title = ""
    try:
        title = db.get_title_for_rating_key(rating_key)[0] or ""
    except Exception:
        pass
    if mode == "leave_alone":
        if getattr(req, "include_leave_alone", False):
            return fn(*args)
        return {"status": "skipped_leave_alone", "rating_key": rating_key, "title": title, "show_title": title}
    # overlay_only. The full render checks for Stop itself; this path has to
    # check too, or a stopped batch keeps sending overlay-only posters.
    if _is_batch_cancel_requested():  # Batch Edit only: webhooks never reach this function
        return {"status": "cancelled", "rating_key": rating_key, "title": title, "show_title": title}
    servers = (["plex-1"] if req.send_to_plex else []) + [t for t in (getattr(req, "targets", None) or []) if t != "plex-1"]
    save_local = bool(getattr(req, "save_locally", False))
    if not servers and not save_local:
        return {"status": "skipped_overlay_only", "rating_key": rating_key, "title": title, "show_title": title,
                "reason": "no server selected to send to"}
    res = overlay_only.apply_for_title(
        server_id, rating_key, own_lib, is_tv_batch, req.template_id, req.preset_id, "batch",
        include_series=getattr(req, "include_series", True),
        include_seasons=bool(is_tv_batch and getattr(req, "include_seasons", False)),
        servers=servers, render_unsent_own=save_local)
    if save_local:
        year = None
        try:
            year = db.get_title_for_rating_key(rating_key)[1]
        except Exception:
            pass
        for r in res["results"]:
            if r.get("status") == "ok" and r.get("image_bytes") and r.get("server_id") == server_id:
                _save_overlay_only_local(req, r["image_bytes"], str(r.get("rating_key") or rating_key), own_lib,
                                         title, year, is_tv_batch, r.get("season_index"))
    status = {"ok": "ok", "skipped": "skipped_overlay_only"}.get(res["status"], "error")
    out = {"status": status, "rating_key": rating_key, "title": title, "show_title": title, "poster_mode": "overlay_only"}
    try:
        out.update(_overlay_only_servers(res.get("results") or []))
    except Exception as e:
        logger.debug("[BATCH] Couldn't summarise overlay-only results for %s: %s", rating_key, e)
    if status != "ok":
        reasons = [r.get("reason") for r in res["results"] if r.get("reason")]
        out["error" if status == "error" else "reason"] = "; ".join(dict.fromkeys(reasons)) or res["status"]
    return out


def _overlay_only_servers(results: List[Dict]) -> Dict[str, Any]:
    """overlay_only.apply_for_title() results as the Batch Edit run summary's
    per-server entries: {"servers": [...], "results": [per-season sub-results]}.
    "Unchanged" counts as sent; a copy only rendered for a local save is left out."""
    by_season: Dict[Any, List[Dict]] = {}
    for r in results:
        sid = r.get("server_id")
        if not sid:
            continue
        st = r.get("status")
        if st == "ok" and r.get("uploaded") is False:
            continue
        if st == "ok":
            res = ("sent", "unchanged" if r.get("unchanged") else None)
        elif st == "skipped":
            res = ("not_sent", r.get("reason") or "skipped")
        else:
            res = ("failed", r.get("reason") or "failed")
        batch_runs.add_report(by_season.setdefault(r.get("season_index"), []), sid, res)
    out: Dict[str, Any] = {"servers": by_season.pop(None, [])}
    if by_season:
        out["results"] = [{"season": f"Season {idx}" if idx else "Specials", "season_index": idx,
                           "status": "ok", "servers": rep}
                          for idx, rep in sorted(by_season.items(), key=lambda kv: kv[0] or 0)]
    return out


def _retry_allowed(rating_key, is_tv_batch, library_id) -> bool:
    """False for a title whose poster mode isn't Full: it never joins the retry queue."""
    try:
        from .. import poster_mode
        sid = db.get_server_id_for_rating_key(rating_key) or "plex-1"
        return poster_mode.effective_for_item(sid, rating_key, None, is_tv_batch)[0] == "full"
    except Exception:
        return True


def _execute_batch(req: Union[BatchRequest, MovieBatchRequest, TVShowBatchRequest], is_tv_batch: bool):
    """One Batch Edit run: refuses a second run while one is going (409), records
    the run in batch_runs (Quirk #253) and returns {"results": [...], "run_id": id}."""
    with batch_status_lock:
        if batch_status.get("state") == "running":
            raise HTTPException(409, "A batch is already running")
        batch_status.update({
            "state": "running", "total": len(req.rating_keys), "processed": 0,
            "current_movie": "", "current_step": "", "error": None, "cancel_requested": False,
            "started_at": datetime.now(timezone.utc).isoformat(), "finished_at": None, "run_id": None,
        })
    run_id = batch_runs.start_run(req, is_tv_batch)
    _update_batch_status({"run_id": run_id})
    try:
        out = _run_batch(req, is_tv_batch)
    except BaseException as e:
        logger.error("[BATCH] Batch stopped by an unexpected error: %s", e)
        _update_batch_status({"state": "error", "error": str(e),
                              "finished_at": datetime.now(timezone.utc).isoformat(),
                              "current_step": "Failed", "cancel_requested": False})
        batch_runs.interrupt_run(run_id)
        raise
    state = out.pop("_state", "done")
    batch_runs.finish_run(run_id, state, out.get("results") or [], is_tv_batch)
    out["run_id"] = run_id
    return out


def _run_batch(req: Union[BatchRequest, MovieBatchRequest, TVShowBatchRequest], is_tv_batch: bool):
    """
    Shared batch processing logic for both movies and TV shows.

    Args:
        req: The batch request containing all parameters
        is_tv_batch: True for TV shows (process seasons), False for movies
    """
    # Get concurrent renders setting and retry config
    retry_enabled = False
    save_batch_in_subfolder = False
    try:
        from .ui_settings import _read_settings
        ui_settings = _read_settings(include_env=False)
        max_workers = ui_settings.performance.concurrentRenders if ui_settings.performance else 2
        retry_enabled = ui_settings.automation.retryUntilTemplateMet if ui_settings.automation else False
        save_batch_in_subfolder = bool(ui_settings.saveBatchInSubfolder)
    except Exception:
        max_workers = 2  # Default to 2 concurrent renders

    # One timestamp for the whole run so every item (movies and TV alike) lands in the
    # same batch-<timestamp> folder, instead of a new folder per item.
    if req.save_locally and save_batch_in_subfolder:
        from ..save_paths import make_batch_subfolder_name
        req.batch_subfolder = make_batch_subfolder_name()

    results = []

    # Initialize batch status -- cancel_requested reset explicitly here too,
    # in case a prior run somehow left it set (it's also reset at the end of
    # every run below, this is defense-in-depth, not the only reset).
    _update_batch_status({
        "state": "running",
        "total": len(req.rating_keys),
        "processed": 0,
        "current_movie": "",
        "current_step": "",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": None,
        "error": None,
        "cancel_requested": False,
    })

    # Load preset options if provided (backend/tmdb_render.py -- shared derivation)
    _preset_ctx = load_preset_context(req.template_id, req.preset_id, req.options)
    presets_data = _preset_ctx.presets_data
    base_options = _preset_ctx.options
    base_poster_filter = _preset_ctx.poster_filter
    base_logo_mode = _preset_ctx.logo_mode
    base_logo_preference = _preset_ctx.logo_preference
    season_poster_filter = _preset_ctx.season_poster_filter
    season_options = _preset_ctx.season_options
    white_logo_fallback = _preset_ctx.white_logo_fallback
    language_pref = _preset_ctx.language_pref

    item_type = "TV shows" if is_tv_batch else "movies"
    total_count = len(req.rating_keys)
    logger.info("[BATCH] Processing %d %s with %d concurrent workers", total_count, item_type, max_workers)

    # Start Discord progress notification (returns message_id for updates)
    discord_message_id = None
    try:
        discord_message_id = start_batch_progress_notification(
            library_id=req.library_id,
            template_id=req.template_id,
            total_count=total_count,
            source="batch",
            preset_id=req.preset_id,
        )
    except Exception as notif_err:
        logger.debug("[BATCH] Failed to start Discord progress: %s", notif_err)

    last_discord_update = time.time()
    discord_update_interval = 15  # seconds
    last_title = ""
    success_count = 0
    failed_count = 0
    cancelled_count = 0
    poster_fallback_count = 0
    logo_fallback_count = 0
    # Union of every non-Plex server actually synced to across the WHOLE run
    # (populated below from each item's own "synced_server_ids", Quirk #110/#112),
    # fed into the final completion notification's "Also synced to" field --
    # previously the end-of-run notification had zero visibility into
    # multi-server sync at all.
    batch_synced_server_ids: List[str] = []

    # Ratings the preset's overlays need: fetch the uncached ones 100 at a
    # time now, instead of one MDBList request per item during the renders.
    from ..overlay_engine import prefetch_ratings_for_render
    prefetch_ratings_for_render(req.template_id, req.preset_id, list(req.rating_keys), is_tv_batch)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_idx = {}
        for idx, rating_key in enumerate(req.rating_keys, start=1):
            if is_tv_batch:
                future = executor.submit(
                    _batch_poster_mode_item, idx, rating_key, req, is_tv_batch,
                    _process_single_tv_show,
                    idx,
                    rating_key,
                    req,
                    base_options,
                    base_poster_filter,
                    base_logo_preference,
                    base_logo_mode,
                    white_logo_fallback,
                    language_pref,
                    presets_data,
                    season_poster_filter,
                    season_options,
                )
            else:
                future = executor.submit(
                    _batch_poster_mode_item, idx, rating_key, req, is_tv_batch,
                    _process_single_movie,
                    idx,
                    rating_key,
                    req,
                    base_options,
                    base_poster_filter,
                    base_logo_preference,
                    base_logo_mode,
                    white_logo_fallback,
                    language_pref,
                    presets_data,
                )
            future_to_idx[future] = idx

        # Collect results as they complete
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            try:
                result = future.result()
                results.append(result)
                # Track success/failure/cancelled -- a "cancelled" item (only
                # ever produced when the batch was stopped, see
                # _is_batch_cancel_requested()) is neither a success nor a
                # real failure, so it's counted separately rather than
                # inflating failed_count for something the user asked for.
                if result.get("status") == "ok" and not result.get("seasons_failed"):
                    success_count += 1
                elif result.get("status") == "cancelled":
                    cancelled_count += 1
                elif result.get("status") in ("skipped_leave_alone", "skipped_overlay_only"):
                    pass  # poster modes: skipped on purpose, not a failure
                else:
                    failed_count += 1
                # Movie items carry synced_server_ids at the top level; TV items
                # nest a list of per-season/series sub-results under "results"
                # (_process_single_tv_show()'s own shape), each with its own
                # synced_server_ids -- check both so a TV batch's sync isn't
                # silently invisible to this aggregation.
                for _sid in result.get("synced_server_ids") or []:
                    if _sid not in batch_synced_server_ids:
                        batch_synced_server_ids.append(_sid)
                for _sub in result.get("results") or []:
                    for _sid in _sub.get("synced_server_ids") or []:
                        if _sid not in batch_synced_server_ids:
                            batch_synced_server_ids.append(_sid)
                # Enqueue for retry if ideal template conditions weren't met
                if retry_enabled and _retry_allowed(result.get("rating_key", ""), is_tv_batch, req.library_id):
                    # One helper for the ordinary retry reason and the MediUX creator wait
                    # (Quirk #250). An ok result, or one with no poster art yet, queues;
                    # errors are left alone.
                    if retry_queue.updates_queue(result) and retry_queue.batch_updates_queue(req):
                        try:
                            retry_queue.apply_result(
                                result, media_type="tv" if is_tv_batch else "movie",
                                rating_key=result.get("rating_key", ""),
                                library_id=str(req.library_id or ""), template_id=req.template_id,
                                preset_id=req.preset_id or "",
                                title=result.get("show_title" if is_tv_batch else "title", ""),
                                log_tag="[BATCH]")
                        except Exception as queue_err:
                            logger.debug("[BATCH] Failed to update the retry queue for %s: %s", result.get("rating_key"), queue_err)
                # Track fallback usage (direct flags for movies, nested results for TV shows)
                if result.get("poster_fallback"):
                    poster_fallback_count += 1
                if result.get("logo_fallback"):
                    logo_fallback_count += 1
                # For TV shows with season results, aggregate from sub-results
                for sub in result.get("results", []):
                    if sub.get("poster_fallback"):
                        poster_fallback_count += 1
                    if sub.get("logo_fallback"):
                        logo_fallback_count += 1
                # Track title for Discord updates
                last_title = result.get("title") or result.get("show_title") or ""
                # Update processed count
                with batch_status_lock:
                    batch_status["processed"] = len(results)
            except Exception as e:
                logger.error(f"[BATCH] Unexpected error in future for movie {idx}: {e}")
                results.append({
                    "rating_key": req.rating_keys[idx-1],
                    "title": "",
                    "status": "error",
                    "error": str(e),
                })
                failed_count += 1
                with batch_status_lock:
                    batch_status["processed"] = len(results)
            batch_runs.save_progress(batch_status.get("run_id"), results, is_tv_batch)

            # Update Discord progress every N seconds
            if discord_message_id and (time.time() - last_discord_update) >= discord_update_interval:
                try:
                    update_batch_progress_notification(
                        message_id=discord_message_id,
                        library_id=req.library_id,
                        template_id=req.template_id,
                        current_index=len(results),
                        total_count=total_count,
                        current_title=last_title,
                        success_count=success_count,
                        failed_count=failed_count,
                        source="batch",
                        poster_fallback_count=poster_fallback_count,
                        logo_fallback_count=logo_fallback_count,
                        preset_id=req.preset_id,
                    )
                    last_discord_update = time.time()
                except Exception as update_err:
                    logger.debug("[BATCH] Failed to update Discord progress: %s", update_err)

    # Mark batch as complete -- "cancelled" is a distinct final state from
    # "done" (checked before resetting the flag) so the frontend can show a
    # genuinely different message ("Batch stopped" vs. "Batch complete")
    # rather than looking identical to a normal finish.
    was_cancelled = _is_batch_cancel_requested()
    if was_cancelled:
        logger.info("[BATCH] Stopped by user -- %d completed, %d skipped, %d failed",
                    success_count, cancelled_count, failed_count)
    _update_batch_status({
        "state": "cancelled" if was_cancelled else "done",
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "current_step": "Stopped" if was_cancelled else "Finished",
        "summary": f"{success_count} done, {failed_count} failed" if failed_count else "",
        # Nothing worked: the activity tray shows it as failed, not done.
        "error": f"{failed_count} failed. See Batch Results." if failed_count and not success_count and not was_cancelled else None,
        "cancel_requested": False,
    })

    # Was previously ALWAYS "sent_to_plex" below, regardless of whether this
    # run actually targeted Plex at all -- a real, misleading bug for a
    # Jellyfin/Emby-only batch (req.send_to_plex False, targets=[...] only),
    # which would still have claimed "Sent to Plex" in every completion
    # notification despite never touching Plex. `batch_synced_server_ids`
    # (accumulated above from every item's own synced_server_ids) covers the
    # non-Plex side independently via the "Also synced to" field, regardless
    # of which action this resolves to.
    # A run that only reached Jellyfin/Emby (send_to_plex off, targets only)
    # is still a send, not "Saved locally"; the Servers field lists them.
    if req.send_to_plex:
        batch_notif_action = "sent_to_plex"
    elif batch_synced_server_ids:
        batch_notif_action = "sent_to_media_server"
    else:
        batch_notif_action = "saved"

    # Send Discord completion notification
    if discord_message_id:
        try:
            complete_batch_progress_notification(
                message_id=discord_message_id,
                library_id=req.library_id,
                template_id=req.template_id,
                total_count=total_count,
                success_count=success_count,
                failed_count=failed_count,
                source="batch",
                poster_fallback_count=poster_fallback_count,
                logo_fallback_count=logo_fallback_count,
                synced_server_ids=batch_synced_server_ids,
                preset_id=req.preset_id,
                action=batch_notif_action,
            )
        except Exception as notif_err:
            logger.debug("[BATCH] Failed to complete Discord progress: %s", notif_err)
    else:
        # Fallback to simple Discord notification if progress tracking wasn't started
        try:
            send_batch_notification(
                library_id=req.library_id,
                template_id=req.template_id,
                preset_id=req.preset_id or "",
                success_count=success_count,
                failed_count=failed_count,
                source="batch",
                action=batch_notif_action,
                synced_server_ids=batch_synced_server_ids,
            )
        except Exception as notif_err:
            logger.debug("[BATCH] Failed to send Discord notification: %s", notif_err)

    # Send Apprise completion notification (always fires independently of Discord)
    try:
        send_apprise_notification(
            title=f"{total_count} posters processed",
            template_id=req.template_id,
            preset_id=req.preset_id or "",
            library_id=req.library_id,
            source="batch",
            action=batch_notif_action,
            count=total_count,
            success_count=success_count,
            failed_count=failed_count,
            synced_server_ids=batch_synced_server_ids,
        )
    except Exception as notif_err:
        logger.debug("[BATCH] Failed to send Apprise notification: %s", notif_err)

    return {"results": results, "_state": "cancelled" if was_cancelled else "done"}


def _execute_once(req, is_tv_batch: bool, log_line: Optional[tuple] = None):
    """v2.1.14: a Make posters press runs once. A browser that slept through the
    run can send the same request again when it wakes; with the press's
    request_id that repeat gets the first run's answer (or, while it still runs,
    "still_running") instead of a whole new run. See backend/request_once.py."""
    from .. import request_once

    def run():
        if log_line:
            logger.info(*log_line)
        return _execute_batch(req, is_tv_batch)

    def running():
        return {"results": [], "run_id": batch_status.get("run_id"), "still_running": True, "repeat": True}

    return request_once.run_once("batch-tv" if is_tv_batch else "batch-movies", getattr(req, "request_id", None),
                                 run, running, label="Make posters")


@router.post("/batch-movies")
def api_batch_movies(req: MovieBatchRequest):
    """
    Batch process multiple movies with the same template and preset.
    This endpoint is specifically for movies only.
    """
    return _execute_once(req, is_tv_batch=False, log_line=("[BATCH MOVIES] Processing %d movies", len(req.rating_keys)))


@router.post("/batch-tv-shows")
def api_batch_tv_shows(req: TVShowBatchRequest):
    """
    Batch process multiple TV shows with the same template and preset.
    This endpoint handles TV shows and their seasons.
    """
    return _execute_once(req, is_tv_batch=True, log_line=("[BATCH TV SHOWS] Processing %d TV shows", len(req.rating_keys)))


@router.post("/batch")
def api_batch(req: BatchRequest):
    """
    Legacy batch endpoint — DEPRECATED.
    Use /batch-movies or /batch-tv-shows instead.
    This endpoint uses include_seasons to guess media type, which can cause
    TV show TMDB IDs to be looked up as movies (returning wrong posters).
    """
    is_tv_batch = getattr(req, 'include_seasons', False)
    logger.warning("[BATCH LEGACY] Deprecated /batch endpoint called with %d items (TV: %s). "
                   "Use /batch-movies or /batch-tv-shows instead.", len(req.rating_keys), is_tv_batch)
    return _execute_once(req, is_tv_batch=is_tv_batch)


# ==============================================================================
# Public wrapper functions for programmatic use (auto_generate, webhooks, etc.)
# ==============================================================================

def _route_to_item_servers(req, rating_key: str, library_id: str, media_type: str) -> None:
    """Retry-queue and auto-generate helpers build a request with only
    send_to_plex. For an item that lives on Jellyfin/Emby that sent nothing
    (it isn't a Plex item, and no other target was named), so a Jellyfin-only
    install's retries rendered a poster and delivered it nowhere. Target the
    item's own server plus the rest of its library group instead. Plex items
    are left exactly as they were."""
    try:
        server_id = db.get_server_id_for_rating_key(rating_key) or "plex-1"
        if server_id == "plex-1":
            return
        from ..config import get_library_group_members
        members = get_library_group_members(server_id, str(library_id or ""), media_type) or []
        targets = [server_id] + [sid for sid, _lid in members if sid != server_id]
        req.targets = list(dict.fromkeys(targets))
        req.source_server_id = server_id
        logger.info("[BATCH] %s lives on %s; sending to %s", rating_key, server_id, ", ".join(req.targets))
    except Exception as e:
        logger.debug("[BATCH] Couldn't resolve servers for %s: %s", rating_key, e)


def process_single_movie_poster(
    rating_key: str,
    template_id: str,
    preset_id: str,
    send_to_plex: bool = False,
    library_id: str = "",
    labels: list = None,
    source: str = "webhook",
    send_logos_to_plex: bool = False,
    send_only_if_ideal: bool = False,
    require_textless_poster: bool = False,
    targets: list = None,
    mediux_guard: bool = False,
    mediux_no_downgrade: bool = False,
    mediux_sent_creator: str = None,
    source_server_id: str = None,
) -> bool:
    """
    Process a single movie poster programmatically.
    Used by auto_generate and webhook handlers.

    Args:
        rating_key: Plex rating key
        template_id: Template to use
        preset_id: Preset to use
        send_to_plex: Whether to upload to Plex
        library_id: Library ID for history tracking
        labels: Labels to apply if sending to Plex
        source: Source identifier for history ('webhook', 'auto_generate', etc.)
        send_only_if_ideal: If True, skip the Plex upload when the render still needs_retry
            (i.e. no logo found / a fallback was used). Used by the retry queue so it doesn't
            keep re-sending the same fallback poster on every retry pass.
        require_textless_poster: If True, needs_retry stays True until the selected poster is
            genuinely textless, regardless of fallbackPosterAction. Pass True when resolving a
            RETRY_REASON_MANUAL_TEXTLESS retry-queue item (database.py).

    Returns:
        True if successful, False otherwise
    """
    try:
        # Create a minimal request object
        req = MovieBatchRequest(
            rating_keys=[rating_key],
            template_id=template_id,
            preset_id=preset_id,
            options={},
            send_to_plex=send_to_plex,
            labels=labels or [],
            library_id=library_id,
            send_logos_to_plex=send_logos_to_plex,
            send_only_if_ideal=send_only_if_ideal,
            require_textless_poster=require_textless_poster,
            mediux_guard=mediux_guard,
            mediux_no_downgrade=mediux_no_downgrade,
            mediux_sent_creator=mediux_sent_creator,
        )
        _route_to_item_servers(req, rating_key, library_id, "movie")
        if targets is not None:
            # The caller already knows every server that should get it (poster import).
            req.targets = list(targets)
            req.source_server_id = source_server_id or "plex-1"

        # Load presets for options
        presets_data = load_presets()
        template_presets = presets_data.get(template_id, {}).get("presets", [])
        preset = next((p for p in template_presets if p.get("id") == preset_id), None)

        if not preset:
            logger.error(f"[{source.upper()}] Design {preset_id} not found for template {template_id}")
            return False

        base_options = preset.get("options", {})
        # Read settings from options (where they're stored), not from preset root
        base_poster_filter = base_options.get("poster_filter", "any")
        base_logo_preference = base_options.get("logo_preference", "white")
        base_logo_mode = base_options.get("logo_mode", "stock")
        # Read white_logo_fallback from global DB setting (same as _execute_batch), fall back to preset option
        white_logo_fallback = db.get_setting("fallback.white_logo_fallback") or base_options.get("white_logo_fallback", "use_next")
        language_pref = db.get_setting("pref.language") or base_options.get("language", "en")
        logger.debug("[%s] Fallback settings for %s: logo_action=%s white_fallback=%s",
                     source.upper(), preset_id,
                     base_options.get("fallbackLogoAction", "continue"),
                     white_logo_fallback)

        # Process the movie with proper source tracking
        result = _process_single_movie(
            idx=0,
            rating_key=rating_key,
            req=req,
            base_options=base_options,
            base_poster_filter=base_poster_filter,
            base_logo_preference=base_logo_preference,
            base_logo_mode=base_logo_mode,
            white_logo_fallback=white_logo_fallback,
            language_pref=language_pref,
            presets_data=presets_data,
            source=source  # Pass source for history tracking
        )

        return result

    except Exception as e:
        logger.error(f"[{source.upper()}] Error processing movie poster: {e}", exc_info=True)
        return {}


def process_single_tv_show_poster(
    rating_key: str,
    template_id: str,
    preset_id: str,
    send_to_plex: bool = False,
    library_id: str = "",
    labels: list = None,
    include_seasons: bool = True,
    source: str = "webhook",
    send_logos_to_plex: bool = False,
    send_only_if_ideal: bool = False,
    require_textless_poster: bool = False,
    targets: list = None,
    mediux_guard: bool = False,
    mediux_no_downgrade: bool = False,
    mediux_sent_creator: str = None,
    source_server_id: str = None,
    include_series: bool = True,
) -> bool:
    """
    Process a single TV show poster programmatically.
    Used by auto_generate and webhook handlers.

    Args:
        rating_key: Plex rating key
        template_id: Template to use
        preset_id: Preset to use
        send_to_plex: Whether to upload to Plex
        library_id: Library ID for history tracking
        labels: Labels to apply if sending to Plex
        include_seasons: Whether to generate season posters
        source: Source identifier for history ('webhook', 'auto_generate', etc.)
        send_only_if_ideal: If True, skip the Plex upload for any series/season poster that
            still needs_retry. Used by the retry queue so it doesn't keep re-sending the same
            fallback poster on every retry pass.
        require_textless_poster: See process_single_movie_poster's parameter of the same name.

    Returns:
        True if successful, False otherwise
    """
    try:
        # Create a minimal request object
        req = TVShowBatchRequest(
            rating_keys=[rating_key],
            template_id=template_id,
            preset_id=preset_id,
            options={},
            send_to_plex=send_to_plex,
            labels=labels or [],
            include_seasons=include_seasons,
            include_series=include_series,
            library_id=library_id,
            send_logos_to_plex=send_logos_to_plex,
            send_only_if_ideal=send_only_if_ideal,
            require_textless_poster=require_textless_poster,
            mediux_guard=mediux_guard,
            mediux_no_downgrade=mediux_no_downgrade,
            mediux_sent_creator=mediux_sent_creator,
        )
        _route_to_item_servers(req, rating_key, library_id, "tv")
        if targets is not None:
            # The caller already knows every server that should get it (poster import).
            req.targets = list(targets)
            req.source_server_id = source_server_id or "plex-1"

        # Load presets for options
        presets_data = load_presets()
        template_presets = presets_data.get(template_id, {}).get("presets", [])
        preset = next((p for p in template_presets if p.get("id") == preset_id), None)

        if not preset:
            logger.error(f"[{source.upper()}] Design {preset_id} not found for template {template_id}")
            return False

        base_options = preset.get("options", {})
        # Read settings from options (where they're stored), not from preset root
        base_poster_filter = base_options.get("poster_filter", "any")
        base_logo_preference = base_options.get("logo_preference", "white")
        base_logo_mode = base_options.get("logo_mode", "stock")
        # Read white_logo_fallback from global DB setting (same as _execute_batch), fall back to preset option
        white_logo_fallback = db.get_setting("fallback.white_logo_fallback") or base_options.get("white_logo_fallback", "use_next")
        language_pref = db.get_setting("pref.language") or base_options.get("language", "en")
        logger.debug("[%s] Fallback settings for %s: logo_action=%s white_fallback=%s",
                     source.upper(), preset_id,
                     base_options.get("fallbackLogoAction", "continue"),
                     white_logo_fallback)

        # Process the TV show with proper source tracking
        result = _process_single_tv_show(
            idx=0,
            rating_key=rating_key,
            req=req,
            base_options=base_options,
            base_poster_filter=base_poster_filter,
            base_logo_preference=base_logo_preference,
            base_logo_mode=base_logo_mode,
            white_logo_fallback=white_logo_fallback,
            language_pref=language_pref,
            presets_data=presets_data,
            # The preset's season settings (season text etc.) -- without these the
            # seasons rendered with the series options and lost their "Season #" label.
            season_poster_filter=(preset.get("season_options") or {}).get("poster_filter"),
            season_options=preset.get("season_options") or {},
            source=source  # Pass source for history tracking
        )

        return result

    except Exception as e:
        logger.error(f"[{source.upper()}] Error processing TV show poster: {e}", exc_info=True)
        return {}
