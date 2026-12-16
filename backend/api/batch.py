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

router = APIRouter()


batch_status = {
    "state": "idle",
    "total": 0,
    "processed": 0,
    "current_movie": "",
    "current_step": "",
    "started_at": None,
    "finished_at": None,
    "error": None,
    "cancel_requested": False,
}
batch_status_lock = threading.Lock()


def _update_batch_status(updates: dict):
    """Thread-safe batch status update."""
    with batch_status_lock:
        batch_status.update(updates)


def _is_batch_cancel_requested() -> bool:
    with batch_status_lock:
        return bool(batch_status.get("cancel_requested"))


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


def _server_type_label(server_id: str) -> str:
    """Best-effort display label for a batch-progress step string (e.g.
    "Sending to Jellyfin") -- derives the type straight from the server_id's
    own "{type}-{...}" shape, the same convention MovieCard.vue's
    serverTypeFor() already uses for its grid badges, rather than a DB lookup
    for a custom name. This is purely cosmetic progress text shown in the
    global-operation-overlay popup, not something that needs to honor a
    user-set server name -- generic "Jellyfin"/"Emby" is enough context for
    "what's currently happening," and avoids a settings read per batch item."""
    server_type = (server_id or "").split("-")[0]
    return {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby", "silo": "Silo"}.get(server_type, server_type.capitalize() or "linked server")


def _requested_servers(req) -> List[str]:
    """Servers this batch was asked to send to (Plex when ticked, then targets)."""
    out = ["plex-1"] if getattr(req, "send_to_plex", False) else []
    for t in getattr(req, "targets", None) or []:
        if t and t not in out:
            out.append(t)
    return out


def _report_unreported(report: List[Dict], server_ids, outcome: str, reason: Optional[str]) -> None:
    """Record `outcome` for each server that has no entry yet (Batch Edit run summary)."""
    have = {e.get("server_id") for e in report}
    for sid in server_ids or []:
        if sid and sid not in have:
            batch_runs.add_report(report, sid, (outcome, reason))


def _after_synced_logos(report: List[Dict], synced: List[Dict], logo_bytes: Optional[bytes],
                        library_id: Any, source: str, season_index: Optional[int] = None) -> None:
    """For each linked server that took the logo (v1.9.23): remember what was
    sent for drift detection and stop following a MediUX logo, as the direct
    Plex logo send does. Never raises."""
    if not logo_bytes:
        return
    took = {e.get("server_id") for e in report or [] if (e.get("logo") or {}).get("outcome") == "sent"}
    for s in synced or []:
        sid, iid = s.get("server_id"), s.get("item_id")
        if sid not in took or not iid:
            continue
        try:
            from .. import poster_drift
            poster_drift.record_sent(sid, str(iid), logo_bytes, "logo")
        except Exception:
            pass
        try:
            from .. import mediux_follow
            mediux_follow.on_manual_send(str(iid), sid, "logo", library_id=str(library_id or "") or None,
                                         season_index=season_index, source=source)
        except Exception:
            pass


def _report_logo(report: List[Dict], server_id: str, res: tuple) -> None:
    for e in report:
        if e.get("server_id") == server_id:
            e["logo"] = {"outcome": res[0], "reason": res[1]}
            return
    report.append(batch_runs.server_entry(server_id, None, res))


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


def _retry_reason(logo_missing: bool, poster_fallback: bool, logo_fallback: bool) -> Optional[str]:
    if logo_missing and poster_fallback:
        return "no_logo_and_poster_fallback"
    if logo_missing:
        return "no_logo"
    if poster_fallback:
        return "poster_fallback"
    if logo_fallback:
        return "logo_fallback"
    return None


def _cached_render_info(template_id, preset_id, source, needs_retry: bool, retry_reason: Optional[str]) -> dict:
    """Stored next to the by-tmdb cached poster (config.save_render_cache_by_tmdb)."""
    return {"template_id": template_id, "preset_id": preset_id, "source": source,
            "needs_retry": bool(needs_retry), "retry_reason": retry_reason if needs_retry else None}


def _log_reuse_retry(title: str, reuse: tuple, wanted_preset: Optional[str]) -> None:
    needs, reason, made_with = reuse
    if needs:
        logger.info("[BATCH] %s: the reused poster was made with preset '%s' (%s), not '%s' as asked; "
                    "it still needs a retry", title, made_with[1] or "unknown", reason, wanted_preset)


# A poster sent by hand (the editor) is what the user chose: reusing it for a
# re-added item never puts the item in the retry queue.
_MANUAL_SOURCES = ("manual",)


def reused_poster_retry(info: Optional[dict], template_id: Optional[str], preset_id: Optional[str],
                        media_type: str, tmdb_id, season_index: Optional[int] = None) -> tuple:
    """(needs_retry, retry_reason, made_with) for a by-tmdb cached poster about
    to be reused for a re-added item. needs_retry when it was a fallback render
    or was made with another template/preset than the one asked for, unless it
    was a manual send. made_with = (template_id, preset_id) it was rendered with,
    or (None, None) when unknown."""
    if info is None:
        info = db.get_last_render_info_for_tmdb(media_type, tmdb_id, season_index)
    if not info:
        # Nothing says what the image is: treat it like a fallback so the retry
        # queue gets another look rather than silently accepting it.
        return True, "unknown_cached_poster", (None, None)
    made_with = (info.get("template_id"), info.get("preset_id"))
    if info.get("source") in _MANUAL_SOURCES:
        return False, None, made_with
    if info.get("needs_retry"):
        return True, info.get("retry_reason") or "poster_fallback", made_with
    if template_id and preset_id and made_with != (template_id, preset_id):
        return True, "cached_other_preset", made_with
    return False, None, made_with


def _resend_cached_bytes_for_movie(rating_key: str, title_hint: str, cached_bytes: bytes, req, source: str,
                                   reuse: tuple = (False, None, (None, None))) -> dict:
    """Upload previously-rendered poster bytes to a movie's (possibly brand-new)
    rating_key instead of rendering fresh — the "reuseCachedPosterDays" path, see the
    call site in _process_single_movie(). Deliberately mirrors the shape of the
    existing resend-fast-paths in auto_generate.py/webhooks.py (upload, cache,
    labels, history) rather than routing through the full render pipeline, since
    there's nothing to render — the bytes already exist."""
    try:
        content_type = "image/png" if cached_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        plex_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
        headers = {"X-Plex-Token": settings.PLEX_TOKEN, "Content-Type": content_type}
        r = plex_session.post(plex_url, headers=headers, data=cached_bytes, timeout=20)
        r.raise_for_status()

        try:
            cache_ctx = SaveContext(media_type="movie", title=title_hint, rating_key=rating_key,
                                     library_label=resolve_library_label(req.library_id))
        except Exception:
            cache_ctx = None
        save_or_cache_render(rating_key, cached_bytes, cache_ctx)

        if req.labels:
            removed_labels = []
            for label in req.labels:
                try:
                    plex_remove_label(rating_key, label, content_type="1")
                    removed_labels.append(label.lower())
                except Exception as label_err:
                    logger.warning("[BATCH] Label removal failed for %s [%s]: %s", rating_key, title_hint, label_err)
            if removed_labels:
                current = db.get_movie_labels(rating_key)
                db.update_movie_labels(rating_key, [l for l in current if l.lower() not in removed_labels])

        label_to_add = get_label_to_add()
        if label_to_add:
            try:
                plex_add_label(rating_key, label_to_add, content_type="1")
                current = db.get_movie_labels(rating_key)
                if label_to_add.lower() not in [l.lower() for l in current]:
                    db.update_movie_labels(rating_key, current + [label_to_add])
            except Exception as label_err:
                logger.warning("[BATCH] Label add failed for %s [%s]: %s", rating_key, title_hint, label_err)

        try:
            db.record_poster_history(
                rating_key=rating_key, library_id=str(req.library_id or ""), title=title_hint,
                year=None, template_id=reuse[2][0] or req.template_id, preset_id=reuse[2][1] or req.preset_id,
                action="resent_to_plex", source=source, poster_data=cached_bytes,
            )
        except Exception as history_err:
            logger.debug("[BATCH] Failed to record history for cached-poster reuse: %s", history_err)

        try:
            fetch_and_cache_poster(rating_key, force_refresh=True)
        except Exception:
            pass

        logger.info("[BATCH] Reused cached poster sent to Plex for %s [%s]", rating_key, title_hint)
        _log_reuse_retry(title_hint, reuse, req.preset_id)
        result = {
            "rating_key": rating_key, "title": title_hint, "status": "ok",
            "poster_fallback": False, "logo_fallback": False, "needs_retry": reuse[0], "retry_reason": reuse[1],
        }
        if source in ("webhook", "auto_generate"):
            result["poster_data"] = cached_bytes
        return result
    except Exception as e:
        logger.error("[BATCH] Reused-cached-poster send failed for %s [%s]: %s", rating_key, title_hint, e)
        return {
            "rating_key": rating_key, "title": title_hint, "status": "error", "error": str(e),
            "poster_fallback": False, "logo_fallback": False,
        }


def _record_overlay_send(server_id, item_id, req, template_id, render_options, background_url, logo_url,
                         media_type="movie", tmdb_id=None, title=None, year=None, season_index=None):
    """Remember a sent poster's render inputs for overlay refresh (Quirk #166).
    The item's library on `server_id` is looked up in the batch library's group."""
    try:
        from ..overlay_refresh import record_send, library_in_group
        source_server = getattr(req, "source_server_id", None) or "plex-1"
        library_id = library_in_group(source_server, getattr(req, "library_id", None), media_type, server_id)
        record_send(
            server_id, item_id, template_id=template_id, options=render_options,
            background_url=background_url, logo_url=logo_url, media_type=media_type,
            library_id=library_id, season_index=season_index, tmdb_id=tmdb_id,
            title=title, year=year,
        )
    except Exception as e:
        logger.debug("[BATCH] overlay refresh record failed for %s: %s", item_id, e)


def _per_server_poster(template_id, preset_id, poster_url, logo_url, render_options, use_cache,
                       own_server, payload, content_type):
    """For overlays with a "Media server" rule: a function giving the poster to
    send to a given server, rendering again only when the rule comes out
    differently for that server (renders are reused per outcome). None when no
    overlay uses the rule, so the shared render goes everywhere as before."""
    from ..overlay_engine import overlay_elements_for_options, media_server_outcome
    from .save import encode_poster_for_plex
    elements = overlay_elements_for_options(render_options, template_id)
    if not any(str(c.get("field") or "").lower() == "media_server"
               for e in elements for c in (e.get("conditions") or []) if isinstance(c, dict)):
        return None
    cache = {media_server_outcome(elements, own_server): (payload, content_type)}

    def poster_for(server_id):
        outcome = media_server_outcome(elements, server_id)
        if outcome not in cache:
            opts = dict(render_options)
            opts["metadata"] = dict(render_options.get("metadata") or {}, media_server=server_id)
            try:
                img = render_with_overlay_cache(template_id, preset_id, poster_url, logo_url, opts, use_cache=use_cache)
                cache[outcome] = encode_poster_for_plex(img, for_plex=str(server_id).startswith("plex"))
                logger.info("[BATCH] Rendered a separate poster for %s (its overlays use a Media server rule)", server_id)
            except Exception as e:
                logger.warning("[BATCH] Separate render for %s failed, sending the shared poster: %s", server_id, e)
                cache[outcome] = (payload, content_type)
        return cache[outcome]

    return poster_for


def _process_single_movie(
    idx: int,
    rating_key: str,
    req: Union[BatchRequest, MovieBatchRequest],
    base_options: dict,
    base_poster_filter: str,
    base_logo_preference: str,
    base_logo_mode: str,
    white_logo_fallback: str,
    language_pref: str,
    presets_data: dict,
    source: str = "batch",
):
    """Process a single movie in the batch. Returns result dict."""
    _item_start = time.time()
    # Best-effort display title, upgraded to the real TMDb title below once fetched —
    # a cheap local DB cache lookup (movie_cache, from the last library scan) so even
    # the very first "Start" log line can show a name instead of just a rating_key.
    title_hint = rating_key
    try:
        _cached_title, _ = db.get_title_for_rating_key(rating_key)
        if _cached_title:
            title_hint = _cached_title
    except Exception:
        pass

    if source == "batch" and _is_batch_cancel_requested():
        logger.info("[BATCH] Skipping rating_key=%s [%s] -- batch was stopped", rating_key, title_hint)
        return {"rating_key": rating_key, "title": title_hint, "status": "cancelled"}

    # Lazy, memoized {folder} lookup -- a single-element list dodges the need for
    # `nonlocal` while still letting both the save_locally and send_to_plex blocks
    # below share one Plex metadata fetch instead of firing it twice per movie.
    _folder_name_cache: list = []

    def _get_movie_folder_name_once() -> Optional[str]:
        if not _folder_name_cache:
            # Server-aware: get_movie_folder_name() is Plex-only (a live Plex
            # metadata fetch, up to its own 6s timeout) -- calling it for a
            # Jellyfin/Emby-sourced item is always doomed anyway (falls back
            # to {title}), so skip straight to that fallback instead of
            # paying for the wasted fetch. is_plex_item is assigned later in
            # this function, before either real call site (save_locally/
            # send_to_plex below) invokes this closure -- Python resolves
            # free variables at call time, so this is safe.
            _folder_name_cache.append(get_movie_folder_name(rating_key) if is_plex_item else None)
        return _folder_name_cache[0]

    # Per-server outcomes for the Batch Edit run summary (batch_runs.py, Quirk #253).
    server_report: List[Dict] = []

    try:
        template_id = req.template_id
        preset_id = req.preset_id

        if title_hint != rating_key:
            logger.info("[BATCH] Start %s (rating_key=%s) template=%s", title_hint, rating_key, template_id)
        else:  # not cached yet (e.g. a webhook's first sight of it): the title comes with TMDb below
            logger.info("[BATCH] Start rating_key=%s template=%s", rating_key, template_id)

        # ---------------------------
        # TMDb Fetch
        # ---------------------------
        _update_batch_status({
            "current_movie": rating_key,
            "current_step": "Fetching TMDb data",
        })

        # Server-aware: get_movie_tmdb_id() is Plex-only (a direct
        # /library/metadata/{rating_key} fetch), which always 404s for a
        # Jellyfin/Emby item id. Same fix as Quirk #90/#97 -- reuse the
        # tmdb_id already cached from the last scan for a non-Plex item
        # instead of a doomed live Plex fetch. This is the batch RENDER
        # pipeline itself (not just the /tmdb lookup endpoint or /api/preview),
        # so missing this meant every batch render of a Jellyfin-sourced item
        # failed outright with "No TMDb ID found." rather than degrading to a
        # wrong-but-working fallback the way preview.py's did before its own fix.
        #
        # For a genuine Plex item, ALSO prefer the cached tmdb_id over a live
        # fetch when one's already known -- the scan itself resolves and
        # caches tmdb_id for Plex movies now too (Quirk #120's own fix), so
        # get_movie_tmdb_id()'s live re-fetch here is usually redundant. Real
        # bug this closes: a batch run only sending to Jellyfin (not Plex at
        # all) would still fail every Plex-sourced item outright whenever
        # Plex itself happened to be unreachable (different network, VPN off,
        # server down) -- there was never any reason to require Plex to be
        # UP just to learn an ID this app already has cached. Only falls
        # through to the live fetch when nothing's cached yet (e.g. a title
        # added since the last scan).
        if db.get_server_id_for_rating_key(rating_key) != "plex-1":
            tmdb_id, _ = db.get_ids_for_rating_key(rating_key)
        else:
            cached_tmdb_id, _ = db.get_ids_for_rating_key(rating_key)
            tmdb_id = cached_tmdb_id or get_movie_tmdb_id(rating_key)
        if not tmdb_id:
            raise Exception("No TMDb ID found.")
        logger.debug("[BATCH] rating_key=%s [%s] tmdb_id=%s", rating_key, title_hint, tmdb_id)

        # Reuse a recently-sent poster for this TMDb ID instead of regenerating, if
        # configured. Scoped to source in (webhook, auto_generate) deliberately -- these
        # are the two paths that discover items passively (a scheduled scan noticing a
        # "new" rating_key, or a Radarr/Sonarr import webhook) rather than a user
        # explicitly choosing to (re)generate something via manual batch/save/send, which
        # should always produce a fresh render regardless of this setting. The scenario
        # this protects against: a tool like Radarr/UMTK re-grabs or replaces a file,
        # Plex re-matches the item under a brand-new rating_key, and Simposter's own
        # rating_key-keyed cache has never seen that new key before -- indistinguishable
        # from a genuinely new library addition without this check.
        # Never for the retry queue / Retry Now (send_only_if_ideal): they exist to
        # check whether a better poster can be made now, and the cached poster is
        # usually the fallback one they were queued for. (The retry job runs with
        # source="auto_generate", so the source check alone let it through.)
        if source in ("webhook", "auto_generate") and req.send_to_plex and not getattr(req, "send_only_if_ideal", False):
            reuse_days = get_reuse_cached_poster_days()
            if reuse_days > 0:
                from ..resend_policy import reuse_check
                _reuse_ok, _reuse_why = reuse_check(template_id, preset_id)
                if not _reuse_ok:
                    logger.info("[BATCH] Not reusing the cached poster for tmdb_id=%s [%s]: %s; rendering fresh",
                                tmdb_id, title_hint, _reuse_why)
                    reuse_days = 0
            if reuse_days > 0:
                cached_bytes = load_render_cache_by_tmdb("movie", tmdb_id, reuse_days)
                if cached_bytes:
                    logger.info(
                        "[BATCH] Reusing cached poster for tmdb_id=%s instead of regenerating "
                        "(rating_key=%s [%s] looked new, but a poster for this TMDb ID was sent "
                        "within the last %.0f day(s))",
                        tmdb_id, rating_key, title_hint, reuse_days,
                    )
                    if title_hint == rating_key:
                        try:
                            title_hint = get_movie_details(tmdb_id).get("title") or title_hint
                        except Exception:
                            pass
                    reuse = reused_poster_retry(load_render_cache_info_by_tmdb("movie", tmdb_id),
                                                template_id, preset_id, "movie", tmdb_id)
                    return _resend_cached_bytes_for_movie(rating_key, title_hint, cached_bytes, req, source, reuse)

        # Fetch movie details for template variables
        movie_details = get_movie_details(tmdb_id)
        title_hint = movie_details.get("title") or title_hint
        # Fetch images honoring preferred languages (fallback to movie original language)
        imgs = get_images_for_movie(tmdb_id, movie_details.get("original_language"))
        logger.debug("[BATCH] Movie details: title='%s' year=%s", movie_details.get("title"), movie_details.get("year"))

        _update_batch_status({
            "current_movie": movie_details.get("title", rating_key),
            "current_step": "Selecting assets",
        })

        # ---------------------------
        # Auto-select assets (backend/tmdb_render.py)
        # ---------------------------
        choice = select_movie_assets(
            tmdb_id,
            movie_details,
            imgs,
            PresetContext(
                template_id=template_id,
                preset_id=preset_id,
                options=base_options,
                poster_filter=base_poster_filter,
                logo_mode=base_logo_mode,
                logo_preference=base_logo_preference,
                season_options={},
                season_poster_filter=base_poster_filter,
                white_logo_fallback=white_logo_fallback,
                language_pref=language_pref,
                presets_data=presets_data,
            ),
            "[BATCH]",
            rating_key=rating_key,
            title_hint=title_hint,
        )
        if choice.skip_status:
            return {
                "rating_key": rating_key,
                "title": movie_details.get("title", ""),
                "status": choice.skip_status,
                "poster_fallback": False,
                "logo_fallback": False,
            }
        poster = choice.poster
        poster_url = choice.poster_url
        logo_url = choice.logo_url
        template_id = choice.template_id
        preset_id = choice.preset_id
        render_options_base = choice.options
        logo_mode = choice.logo_mode
        poster_fallback_action_used = choice.poster_fallback_action
        poster_fallback_template_used = choice.poster_fallback_template
        poster_fallback_preset_used = choice.poster_fallback_preset
        logo_fallback_used = choice.logo_fallback_used
        logo_fallback_template_used = choice.logo_fallback_template
        logo_fallback_preset_used = choice.logo_fallback_preset

        # Determine whether the ideal template conditions were met.
        # logo_was_expected uses the original logo_mode (before fallback may have overwritten it
        # with "none") — but logo_fallback_used captures the case where the fallback fires and
        # logo_mode becomes "none", which would otherwise make logo_was_expected False.
        logo_was_expected = str(logo_mode).lower() != "none"
        needs_retry = (logo_was_expected and logo_url is None) or (poster_fallback_action_used == "template") or logo_fallback_used
        # A manually-queued "waiting for a textless poster" retry item (see
        # RETRY_REASON_MANUAL_TEXTLESS in database.py) needs a stronger check than the above --
        # the ordinary needs_retry logic only flags a missing textless poster when
        # fallbackPosterAction is "template", so it silently misses the far more common
        # "continue" case (the default). require_textless_poster forces needs_retry True until
        # the poster actually selected is genuinely textless, independent of fallback config.
        if getattr(req, 'require_textless_poster', False) and not (poster and not poster.get("has_text")):
            needs_retry = True
        # Retry-queue runs only want to upload once the render actually meets the template spec
        skip_send_not_ideal = getattr(req, 'send_only_if_ideal', False) and needs_retry
        # A creator-wait retry (Quirk #250) never uploads a pick that isn't better ranked
        # than the MediUX creator already on the server.
        _creator_blocked = mediux_ranking.guard_blocks(req, poster)
        if _creator_blocked:
            logger.info("[BATCH] Not uploading %s: no better-ranked MediUX creator than %s",
                        title_hint, getattr(req, 'mediux_sent_creator', None) or "the current poster")
            skip_send_not_ideal = True

        # Whether this rating_key is genuinely a Plex item -- req.send_to_plex being
        # checked doesn't mean it's *applicable* to this specific batch item. A batch
        # selection can mix Plex- and Jellyfin/Emby-sourced items (or be entirely
        # Jellyfin-sourced) when a linked library's "Show posters from" preference
        # isn't Plex; blindly POSTing a Jellyfin/Emby item id to Plex's own
        # /library/metadata/{id}/posters produces a real, confusing failure (a
        # malformed-request connection drop, not a clean 404) that used to abort
        # the whole batch item. See CLAUDE.md Quirk #106.
        item_source_server_id = db.get_server_id_for_rating_key(rating_key)
        is_plex_item = item_source_server_id == "plex-1"

        # A second checkpoint, not just the one at the very top of this
        # function -- an item whose worker thread picked it up BEFORE Stop
        # was clicked has already passed that first check, but the metadata
        # fetch above (TMDb/Fanart, real network calls) can take real time.
        # Bailing out here means it doesn't also pay for the render+upload,
        # the most expensive remaining part, once cancellation is known.
        if source == "batch" and _is_batch_cancel_requested():
            logger.info("[BATCH] Stopping rating_key=%s [%s] mid-item -- batch was stopped", rating_key, title_hint)
            return {"rating_key": rating_key, "title": title_hint, "status": "cancelled"}

        # ---------------------------
        # Render
        # ---------------------------
        _update_batch_status({
            "current_step": "Rendering poster",
        })

        # Add movie details to options for template variable substitution
        render_options = dict(render_options_base)
        render_options["movie_title"] = movie_details.get("title", "")
        render_options["movie_year"] = movie_details.get("year", "")

        # Inject Plex media metadata (resolution/codec/audio/edition) plus
        # tmdb_id/media_type for studio/streaming-platform badges
        from ..config import inject_plex_media_metadata
        inject_plex_media_metadata(
            render_options, rating_key,
            tmdb_id=tmdb_id, is_tv=False,
            log_prefix="[BATCH] ",
        )

        # Pass preset_id so the template renderer can look up linked overlay configs
        if preset_id:
            render_options["preset_id"] = preset_id

        # Check if overlay caching is enabled
        ui_settings = db.get_ui_settings()
        use_overlay_cache = ui_settings.get("performance", {}).get("useOverlayCache", True)

        # "Media server" overlay rule: this render is for the item's own server.
        render_options["metadata"] = dict(render_options.get("metadata") or {}, media_server=item_source_server_id or "plex-1")
        img = render_with_overlay_cache(
            template_id,
            preset_id,
            poster_url,
            logo_url if logo_mode != "none" else None,
            render_options,
            use_cache=use_overlay_cache
        )

        # ---------------------------
        # Save locally (if requested)
        # ---------------------------
        save_path = None
        if req.save_locally:
            _update_batch_status({
                "current_step": "Saving locally",
            })

            library_label = resolve_library_label(req.library_id)
            from .save import get_output_format_settings
            fmt_settings = get_output_format_settings()

            movie_year = movie_details.get("year")
            ctx = SaveContext(
                media_type="movie",
                title=movie_details.get("title", rating_key),
                year=int(movie_year) if movie_year else None,
                rating_key=rating_key,
                library_label=library_label,
                folder_name=_get_movie_folder_name_once(),
            )
            save_path = resolve_save_path(ctx, fmt_settings["ext"], batch_subfolder=req.batch_subfolder)
            save_path.parent.mkdir(parents=True, exist_ok=True)

            # Embed library metadata into the image
            img = embed_library_metadata(
                img,
                req.library_id,
                library_label,
                movie_details.get("title", ""),
                str(movie_details.get("year", "")) if movie_details.get("year") else None,
            )

            # Save in user's preferred format using fmt_settings
            pil_format = fmt_settings["pil_format"]

            if pil_format == "PNG":
                # For PNG, properly embed metadata in PNG chunks
                pnginfo = PngImagePlugin.PngInfo()
                pnginfo.add_text("simposter_library_id", str(req.library_id or ""))
                pnginfo.add_text("simposter_library_name", str(library_label or ""))
                pnginfo.add_text("simposter_movie_title", str(movie_details.get("title", "")))
                pnginfo.add_text("simposter_movie_year", str(movie_details.get("year", "")))
                pnginfo.add_text("simposter_rating_key", str(rating_key or ""))
                pnginfo.add_text("simposter_is_tv", "0")
                img.save(save_path, "PNG", pnginfo=pnginfo, compress_level=fmt_settings["quality"])
            elif pil_format == "WEBP":
                img.convert("RGB").save(save_path, "WEBP", quality=fmt_settings["quality"])
            else:
                # For JPEG, embed metadata in EXIF UserComment field
                img_rgb = img.convert("RGB")

                # Create EXIF data with library metadata
                exif = img_rgb.getexif()
                if exif is None:
                    from PIL.Image import Exif
                    exif = Exif()

                # EXIF UserComment tag (0x9286) - store as JSON for easy parsing
                import json
                metadata_json = json.dumps({
                    "simposter_library_id": str(req.library_id or ""),
                    "simposter_library_name": str(library_label or ""),
                    "simposter_movie_title": str(movie_details.get("title", "")),
                    "simposter_movie_year": str(movie_details.get("year", "")),
                    "simposter_rating_key": str(rating_key or ""),
                    "simposter_is_tv": "0",
                })
                exif[0x9286] = metadata_json.encode('utf-8')  # UserComment field
                exif_bytes = exif.tobytes()
                img_rgb.save(save_path, "JPEG", quality=fmt_settings["quality"], exif=exif_bytes, subsampling=0)

            logger.info(f"[BATCH] Saved locally: {save_path} (library: {library_label})")
            # Record history entry for local save
            try:
                db.record_poster_history(
                    rating_key=rating_key,
                    library_id=str(req.library_id or ""),
                    title=movie_details.get("title"),
                    year=movie_details.get("year"),
                    template_id=template_id,
                    preset_id=preset_id,
                    action="saved_local",
                    save_path=str(save_path),
                    source=source,
                    poster_fallback_used=poster_fallback_action_used == "template",
                    poster_fallback_template=poster_fallback_template_used,
                    poster_fallback_preset=poster_fallback_preset_used,
                    logo_fallback_used=logo_fallback_used,
                    logo_fallback_template=logo_fallback_template_used,
                    logo_fallback_preset=logo_fallback_preset_used,
                )
            except Exception as history_err:
                logger.debug(f"[BATCH] Failed to record history for local save: {history_err}")

        # ---------------------------
        # Upload to Plex (if requested)
        # ---------------------------
        payload = None
        # Defaults to the raw source URL (today's existing behavior for the DB's cached
        # logo_url); upgraded to a locally-cached URL further below if a logo actually
        # gets uploaded to Plex this run. Must be set unconditionally here since it's
        # read unconditionally at the bottom of this function, regardless of whether
        # a Plex send even happens this run.
        logo_url_for_cache = logo_url
        # Non-Plex targets this batch item should ALSO sync to, on top of (or
        # instead of) send_to_plex -- purely additive, see schemas.py's
        # MovieBatchRequest.targets docstring for the full design. An explicit
        # 'plex-1' target is dropped for a genuine Plex item (the direct upload
        # below already covers it), but kept for a non-Plex item -- that's how
        # a Jellyfin/Emby-origin webhook/auto-generate reaches the Plex member
        # of its Library Group (resolved by tmdb_id in the sync below).
        other_targets = [t for t in (getattr(req, 'targets', None) or []) if t and (t != "plex-1" or not is_plex_item)]
        # A merged item currently displayed under a non-Plex identity (e.g.
        # "Show posters from: Jellyfin" for a title that also exists on Plex)
        # has a rating_key that ISN'T Plex's own -- the direct-upload block
        # below can never reach Plex for it, no matter how "Send to: Plex" was
        # checked. Route that case through the SAME tmdb_id-based resolution
        # sync_render_to_linked_servers() already uses for Jellyfin/Emby
        # targets, just with 'plex-1' included -- it resolves the item's real
        # Plex-side identity via the Library Group and uploads there directly,
        # rather than silently giving up (Quirk #110). Harmless/no-op when
        # there's no actual Plex member linked (the same "requested but not
        # actually linked -> silently skipped" safety net every other target
        # already gets, Quirk #95/#96).
        sync_targets = list(other_targets)
        if req.send_to_plex and not is_plex_item and "plex-1" not in sync_targets:
            sync_targets.append("plex-1")
        do_multiserver_send = bool(sync_targets)
        if skip_send_not_ideal:
            _report_unreported(server_report, _requested_servers(req), "not_sent",
                               "held back until the render meets the preset")
            if not _creator_blocked:
                logger.info("[BATCH] Skipping Plex upload for %s [%s] — still needs_retry and send_only_if_ideal is set", rating_key, title_hint)
        elif req.send_to_plex or do_multiserver_send:
            # PNG when the user's output format is PNG (lossless, matches a manual
            # Plex upload of the saved file), otherwise a high-quality JPEG. Computed
            # once here regardless of which target(s) triggered this branch, so a
            # Jellyfin-only batch send (send_to_plex=False, targets=[...]) doesn't
            # need Plex configured just to encode the bytes it's about to upload
            # elsewhere.
            from .save import encode_poster_for_plex
            payload, content_type = encode_poster_for_plex(img)

        # Populated below if the multi-server sync block actually runs --
        # read unconditionally into the result dict further down, so it must
        # exist regardless of whether do_multiserver_send is true this item.
        synced: List[Dict[str, str]] = []
        if do_multiserver_send and not skip_send_not_ideal:
            _update_batch_status({
                "current_step": f"Sending to {', '.join(_server_type_label(t) for t in sync_targets)}",
            })
            try:
                logo_bytes_for_sync = None
                logo_ct_for_sync = None
                if getattr(req, 'send_logos_to_plex', False) and logo_url:
                    try:
                        logo_bytes_for_sync, logo_ct_for_sync = fetch_logo_for_upload(logo_url)
                    except Exception as _logo_fetch_err:
                        logger.warning("[BATCH] Logo fetch for multi-server sync failed for %s [%s]: %s", rating_key, title_hint, _logo_fetch_err)
                from .media_server_send import sync_render_to_linked_servers
                synced = sync_render_to_linked_servers(
                    tmdb_id=tmdb_id, media_type="movie", library_id=req.library_id,
                    target_ids=sync_targets,
                    poster_bytes=payload, poster_content_type=content_type,
                    logo_bytes=logo_bytes_for_sync, logo_content_type=logo_ct_for_sync,
                    title_hint=title_hint,
                    source_server_id=getattr(req, 'source_server_id', None) or "plex-1",
                    known_item_ids={item_source_server_id: rating_key} if not is_plex_item and item_source_server_id else None,
                    poster_for_server=_per_server_poster(
                        template_id, preset_id, poster_url, logo_url if logo_mode != "none" else None,
                        render_options, use_overlay_cache, item_source_server_id or "plex-1", payload, content_type),
                    report=server_report,
                )
                _after_synced_logos(server_report, synced, logo_bytes_for_sync, req.library_id, source)
                if synced:
                    logger.info("[BATCH] Synced to linked server(s) %s for %s [%s]", [s["server_id"] for s in synced], rating_key, title_hint)
                    # Quirk #112: neither this sync path nor its webhook
                    # equivalent ever wrote a poster_history row before this --
                    # only the direct is_plex_item upload branch further down
                    # does. Each synced target gets its own row, keyed by that
                    # server's OWN item_id (not the batch's original
                    # rating_key, which may belong to a different server
                    # entirely for a merged item -- Quirk #110), with
                    # server_id so History can tell a Plex-via-sync send apart
                    # from a genuine direct send (fewer side effects: no
                    # label add/remove, no retry-queue resolution -- see
                    # Quirk #110's own documented asymmetry).
                    for _s in synced:
                        if not _s.get("poster_bytes"):
                            # Only the logo reached this server (the poster upload
                            # failed or wasn't sent): no poster History row and no
                            # overlay state, or both would claim a poster it never got.
                            continue
                        try:
                            db.record_poster_history(
                                rating_key=_s["item_id"],
                                library_id=str(req.library_id or ""),
                                title=movie_details.get("title"),
                                year=movie_details.get("year"),
                                template_id=template_id,
                                preset_id=preset_id,
                                action="sent_to_media_server",
                                source=source,
                                poster_data=_s["poster_bytes"],
                                server_id=_s["server_id"],
                            )
                        except Exception as sync_history_err:
                            logger.debug("[BATCH] Failed to record history for sync to %s: %s", _s.get("server_id"), sync_history_err)
                        _record_overlay_send(
                            _s["server_id"], _s["item_id"], req, template_id, render_options,
                            poster_url, logo_url if logo_mode != "none" else None,
                            media_type="movie", tmdb_id=tmdb_id,
                            title=movie_details.get("title"), year=movie_details.get("year"),
                        )
            except Exception as sync_err:
                logger.warning("[BATCH] Multi-server sync failed for %s [%s]: %s", rating_key, title_hint, sync_err)
                _report_unreported(server_report, sync_targets, "failed", str(sync_err))

        if req.send_to_plex and not is_plex_item:
            logger.info("[BATCH] Direct Plex upload not applicable for %s [%s] (server_id=%s) — attempted via linked-group resolution instead (see the preceding 'Synced to linked server(s)' line, if any)",
                        rating_key, title_hint, db.get_server_id_for_rating_key(rating_key))

        if not skip_send_not_ideal and req.send_to_plex and is_plex_item:
            _update_batch_status({
                "current_step": "Sending to Plex",
            })
            plex_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
            headers = {
                "X-Plex-Token": settings.PLEX_TOKEN,
                "Content-Type": content_type,
            }

            try:
                r = plex_session.post(plex_url, headers=headers, data=payload, timeout=20)
                r.raise_for_status()
            except Exception as plex_err:
                batch_runs.add_report(server_report, "plex-1", ("failed", str(plex_err)))
                raise
            batch_runs.add_report(server_report, "plex-1", ("sent", None))
            try:
                cache_ctx = SaveContext(
                    media_type="movie",
                    title=movie_details.get("title", rating_key),
                    year=int(movie_details["year"]) if movie_details.get("year") else None,
                    rating_key=rating_key,
                    library_label=resolve_library_label(req.library_id),
                    folder_name=_get_movie_folder_name_once() if save_to_asset_folder_on_send_enabled() else None,
                )
            except Exception:
                cache_ctx = None
            save_or_cache_render(rating_key, payload, cache_ctx)
            # Also save under the TMDb ID (not just rating_key) so a future rating_key
            # rotation for this same movie (Radarr re-grab, etc.) can still find and
            # reuse this poster — see reuseCachedPosterDays / config.py's by-tmdb cache.
            # Populated on every successful send, not just auto-generate ones, so a
            # manually-tuned poster is exactly as reusable as an auto-generated one.
            save_render_cache_by_tmdb("movie", tmdb_id, payload, info=_cached_render_info(
                template_id, preset_id, source, bool(needs_retry),
                _retry_reason(logo_was_expected and logo_url is None,
                              poster_fallback_action_used == "template", logo_fallback_used)))

            # Manual batch send resolves any pending retry for this item
            if source == "batch":
                try:
                    db.remove_from_retry_queue(rating_key)
                except Exception:
                    pass

            # Label removal
            if req.labels:
                logger.info("[BATCH] Removing labels %s from %s [%s]", req.labels, rating_key, title_hint)
                removed_labels = []
                try:
                    for label in req.labels:
                        # This function is movie-only — content_type is always "1", so
                        # skip plex_remove_label()'s own metadata fetch to determine it.
                        plex_remove_label(rating_key, label, content_type="1")
                        logger.info("[BATCH] Removed label '%s' from %s [%s]", label, rating_key, title_hint)
                        removed_labels.append(label.lower())
                except Exception as label_err:
                    logger.warning("[BATCH] Label removal failed for %s [%s]: %s", rating_key, title_hint, label_err)
                # Sync label cache — strip removed labels so the filter doesn't show stale results
                if removed_labels:
                    current = db.get_movie_labels(rating_key)
                    updated = [l for l in current if l.lower() not in removed_labels]
                    db.update_movie_labels(rating_key, updated)

            # Add tracking label if configured (opposite direction from the removal above —
            # see get_label_to_add()'s docstring)
            label_to_add = get_label_to_add()
            if label_to_add:
                try:
                    plex_add_label(rating_key, label_to_add, content_type="1")
                    logger.info("[BATCH] Added label '%s' to %s [%s]", label_to_add, rating_key, title_hint)
                    current = db.get_movie_labels(rating_key)
                    if label_to_add.lower() not in [l.lower() for l in current]:
                        db.update_movie_labels(rating_key, current + [label_to_add])
                except Exception as label_err:
                    logger.warning("[BATCH] Label add failed for %s [%s]: %s", rating_key, title_hint, label_err)

            logger.info("[BATCH] Uploaded to Plex: %s [%s]", rating_key, title_hint)

            # Send logo to Plex if requested and a logo was used
            logger.info("[BATCH] Logo upload check: send_logos_to_plex=%s logo_url=%s rating_key=%s [%s]",
                        getattr(req, 'send_logos_to_plex', False), bool(logo_url), rating_key, title_hint)
            if getattr(req, 'send_logos_to_plex', False) and logo_url:
                try:
                    logo_bytes, ct = fetch_logo_for_upload(logo_url)
                    if logo_bytes:
                        plex_logo_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/clearLogos"
                        logo_hdrs = {"X-Plex-Token": settings.PLEX_TOKEN, "Content-Type": ct}
                        _logo_resp = plex_session.post(plex_logo_url, headers=logo_hdrs, data=logo_bytes, timeout=20)
                        _logo_resp.raise_for_status()
                        _report_logo(server_report, "plex-1", ("sent", None))
                        from .. import poster_drift
                        poster_drift.record_sent("plex-1", rating_key, logo_bytes, "logo")
                        try:
                            from .. import mediux_follow
                            mediux_follow.on_manual_send(rating_key, "plex-1", "logo",
                                                         library_id=str(req.library_id or "") or None, source=source)
                        except Exception:
                            pass
                        logger.info("[BATCH] Uploaded logo to Plex for %s [%s]", rating_key, title_hint)
                        # Cache the just-uploaded bytes locally and point the DB's cached
                        # logo_url at that copy (served via /api/logo/{rating_key}) instead of
                        # the raw external TMDb/Fanart source below -- matches the safe pattern
                        # plexsend.py's dedicated send-logo endpoint already uses. Re-fetching
                        # from Plex right now would be unsafe (Plex may not have processed the
                        # upload yet), so this reuses the bytes already in hand. Without this,
                        # the Logos tab (LogosView.vue) depends on the external host staying
                        # reachable indefinitely for every batch-sent logo — see CLAUDE.md
                        # Quirk #29 for the class of failure ("tile shows up blank") this invites.
                        from .movies import _save_logo_cache, _logo_cache_url
                        cached_logo_path = _save_logo_cache(rating_key, logo_bytes, ct)
                        if cached_logo_path:
                            logo_url_for_cache = _logo_cache_url(rating_key, cached_logo_path)
                except Exception as logo_err:
                    logger.warning("[BATCH] Logo send to Plex failed for %s [%s]: %s", rating_key, title_hint, logo_err)
                    _report_logo(server_report, "plex-1", ("failed", str(logo_err)))

            try:
                db.record_poster_history(
                    rating_key=rating_key,
                    library_id=str(req.library_id or ""),
                    title=movie_details.get("title"),
                    year=movie_details.get("year"),
                    template_id=template_id,
                    preset_id=preset_id,
                    action="sent_to_plex",
                    save_path=str(save_path) if save_path else None,
                    source=source,
                    poster_fallback_used=poster_fallback_action_used == "template",
                    poster_fallback_template=poster_fallback_template_used,
                    poster_fallback_preset=poster_fallback_preset_used,
                    logo_fallback_used=logo_fallback_used,
                    logo_fallback_template=logo_fallback_template_used,
                    logo_fallback_preset=logo_fallback_preset_used,
                    poster_data=payload,  # Save thumbnail for history preview
                )
            except Exception as history_err:
                logger.debug(f"[BATCH] Failed to record history for plex send: {history_err}")

            _record_overlay_send(
                "plex-1", rating_key, req, template_id, render_options,
                poster_url, logo_url if logo_mode != "none" else None,
                media_type="movie", tmdb_id=tmdb_id,
                title=movie_details.get("title"), year=movie_details.get("year"),
            )

        # Refresh cached poster from Plex so UI sees the new image
        try:
            fetch_and_cache_poster(rating_key, force_refresh=True)
        except Exception as cache_err:
            logger.debug("[BATCH] Failed to refresh poster cache for %s [%s]: %s", rating_key, title_hint, cache_err)

        try:
            db.update_movie_logo_url(rating_key, logo_url_for_cache)
        except Exception as logo_cache_err:
            logger.debug("[BATCH] Failed to cache logo_url for %s [%s]: %s", rating_key, title_hint, logo_cache_err)

        logger.info("[BATCH] '%s' done in %.1fs (rating_key=%s)", title_hint, time.time() - _item_start, rating_key)

        result = {
            "rating_key": rating_key,
            "title": movie_details.get("title", ""),
            "poster_used": poster_url,
            "logo_used": logo_url,
            "status": "ok",
            "poster_fallback": poster_fallback_action_used == "template",
            "logo_fallback": logo_fallback_used,
            "needs_retry": needs_retry,
            "retry_reason": (
                "no_logo_and_poster_fallback" if (logo_was_expected and logo_url is None and poster_fallback_action_used == "template")
                else "no_logo" if (logo_was_expected and logo_url is None)
                else "poster_fallback" if poster_fallback_action_used == "template"
                else "logo_fallback" if logo_fallback_used
                else None
            ),
            # Every non-Plex (and Quirk #110's merged-item Plex-via-sync) server
            # this item was actually synced to -- read by the batch aggregator at
            # the bottom of api_batch_movies()/api_batch_tv_shows() to build the
            # final run summary's "Also synced to" notification field, which
            # previously had no visibility into cross-server sync at all.
            "synced_server_ids": [s["server_id"] for s in synced],
            "servers": server_report,
            # MediUX creator ranking (Quirk #250): which creator this poster came from,
            # whether it should wait for a better one, and whether a poster was uploaded.
            **mediux_ranking.result_fields(
                poster, (not skip_send_not_ideal) and ((req.send_to_plex and is_plex_item) or bool(synced))),
        }

        if save_path:
            result["save_path"] = str(save_path)
        # Include poster bytes for single-item notifications (webhook, auto_generate)
        if source in ("webhook", "auto_generate") and (req.send_to_plex or do_multiserver_send) and payload:
            result["poster_data"] = payload

        _update_batch_status({
            "current_step": "Complete",
        })

        return result

    except NoPosterAvailableError as e:
        # Not a failure -- TMDb/Fanart simply have no poster art yet for this item
        # (e.g. an unreleased movie TMDb has a page for but no key art uploaded for).
        # No History "failed" entry; just a plain log line, and this stays pending
        # for the retry queue's next pass in case art shows up before then.
        display_title = title_hint
        if display_title == rating_key:
            cached_title, _ = db.get_title_for_rating_key(rating_key)
            display_title = cached_title or rating_key
        logger.info("[BATCH] No poster found for %s (%s) — will retry at next interval", display_title, rating_key)
        return {
            "rating_key": rating_key,
            "title": display_title if display_title != rating_key else "",
            "status": "no_poster_available",
            "poster_fallback": False,
            "logo_fallback": False,
        }

    except Exception as e:
        logger.error("[BATCH] Error for %s (%s): %s", title_hint, rating_key, e)
        # A failure this early (e.g. "No TMDb ID found") means title_hint never
        # advanced past the raw rating_key. That's usually recoverable — the last
        # library scan's movie_cache already has Plex's own title/year for this
        # item, independent of any TMDb match, so History can show a real title
        # instead of an opaque "(rating key N)" the user has to look up by hand.
        display_title = title_hint
        if display_title == rating_key:
            cached_title, _ = db.get_title_for_rating_key(rating_key)
            display_title = cached_title or f"(rating key {rating_key})"
        try:
            db.record_poster_history(
                rating_key=rating_key,
                library_id=str(req.library_id or ""),
                title=display_title,
                year=None,
                template_id=req.template_id,
                preset_id=req.preset_id,
                action="failed",
                source=source,
                status="failed",
                error_message=str(e),
            )
        except Exception:
            pass
        return {
            "rating_key": rating_key,
            "title": display_title if display_title != f"(rating key {rating_key})" else "",
            "status": "error",
            "error": str(e),
            "poster_fallback": False,
            "logo_fallback": False,
            "servers": server_report,
        }


def _process_single_tv_show(
    idx: int,
    rating_key: str,
    req: Union[BatchRequest, TVShowBatchRequest],
    base_options: dict,
    base_poster_filter: str,
    base_logo_preference: str,
    base_logo_mode: str,
    white_logo_fallback: str,
    language_pref: str,
    presets_data: dict,
    season_poster_filter: Optional[str] = None,
    season_options: Optional[dict] = None,
    source: str = "batch",
    affected_seasons: Optional[List[int]] = None,
):
    """Process a single TV show in the batch. Returns result dict.

    Args:
        affected_seasons: If provided, only process these specific season numbers.
                         Used by webhooks to only generate posters for newly added seasons.
                         If None or empty, process all seasons.
    """
    # Best-effort display title, upgraded to the real TMDb show name below once
    # fetched — a cheap local DB cache lookup (tv_cache, from the last library scan)
    # so even the very first "Start" log line can show a name instead of just a
    # rating_key.
    title_hint = rating_key
    try:
        _cached_title, _ = db.get_title_for_rating_key(rating_key)
        if _cached_title:
            title_hint = _cached_title
    except Exception:
        pass

    if source == "batch" and _is_batch_cancel_requested():
        logger.info("[BATCH TV] Skipping rating_key=%s [%s] -- batch was stopped", rating_key, title_hint)
        return {"rating_key": rating_key, "show_title": title_hint, "status": "cancelled", "results": []}

    try:
        template_id = req.template_id
        preset_id = req.preset_id
        render_options_base = dict(base_options)
        poster_filter = base_poster_filter
        logo_preference = render_options_base.get("logo_preference") or render_options_base.get("logo_mode") or base_logo_preference
        logo_preference = map_logo_mode_to_preference(logo_preference)
        logo_mode = base_logo_mode

        # For TV show season rendering, use season-specific options if available, merged on
        # top of the series options so a sparse season-preset diff resolves to a complete set.
        season_poster_filter_final = season_poster_filter or base_poster_filter
        season_options_final = db.resolve_season_options(base_options, season_options)

        logger.info("[BATCH TV] Start %s template=%s include_seasons=%s season_poster_filter=%s",
                    f"{title_hint} (rating_key={rating_key})" if title_hint != rating_key else f"rating_key={rating_key}",
                    template_id, req.include_seasons, season_poster_filter_final)

        # Fetch TV show TMDB/TVDB IDs from Plex
        _update_batch_status({
            "current_movie": rating_key,
            "current_step": "Fetching TV show metadata",
        })

        # Server-aware: the direct Plex XML fetch below always 404s for a
        # Jellyfin/Emby item id. Same fix as Quirk #90/#97 (and the movie
        # branch just above) -- reuse the tmdb_id/tvdb_id already cached from
        # the last scan for a non-Plex item instead. No Plex XML response to
        # piggyback the media-info cache-update from in that case either, but
        # that's not needed -- the Jellyfin/Emby scan already populates
        # get_cached_media_info() directly (Quirk #91), unlike the Plex path
        # which relies on this piggyback as its main update mechanism outside
        # a full library scan.
        #
        # For a genuine Plex show, ALSO prefer the cached tmdb_id/tvdb_id over
        # a live fetch when they're already known -- the TV scan resolves and
        # caches both for Plex shows now too (Quirk #120's own fix). Without
        # this, a batch run only sending to Jellyfin (not Plex at all) would
        # still fail every Plex-sourced show outright whenever Plex happened
        # to be unreachable, purely to re-learn an ID already cached. Only
        # falls through to the live fetch when nothing's cached yet, in which
        # case the piggyback media-info caching below still runs exactly as
        # before -- inject_plex_media_metadata()'s own cache-first
        # get_plex_media_info() call later in the render already covers media
        # info independently either way, so skipping this piggyback when
        # reading from cache isn't a loss.
        is_plex_show = db.get_server_id_for_rating_key(rating_key) == "plex-1"
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(rating_key)
        if is_plex_show and not tmdb_id:
            url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
            try:
                r = plex_session.get(url, headers=plex_headers(), timeout=6)
                r.raise_for_status()
            except Exception as e:
                raise Exception(f"Failed to fetch TV show metadata: {e}")

            tmdb_id = extract_tmdb_id_from_metadata(r.text)
            tvdb_id = extract_tvdb_id_from_metadata(r.text)

            # Piggyback: cache media info from the same response
            try:
                from ..config import extract_media_info_from_metadata
                media_info = extract_media_info_from_metadata(r.text)
                if media_info:
                    db.update_tv_media_info(
                        rating_key,
                        media_info.get("video_resolution"),
                        media_info.get("audio_codec"),
                        media_info.get("audio_channels"),
                        video_codec=media_info.get("video_codec"),
                        audio_language=media_info.get("audio_language"),
                        edition=media_info.get("edition"),
                    )
            except Exception:
                pass  # Non-critical

        if tmdb_id and not tvdb_id:
            try:
                external_ids = get_tv_external_ids(tmdb_id)
                tvdb_id = external_ids.get("tvdb_id")
            except Exception:
                pass

        if not tmdb_id:
            raise Exception("No TMDB ID found for TV show")

        logger.debug("[BATCH TV] rating_key=%s [%s] tmdb_id=%s tvdb_id=%s", rating_key, title_hint, tmdb_id, tvdb_id)

        # Fetch TV show details
        show_details = get_tv_show_details(tmdb_id)
        show_title = show_details.get("name") or title_hint
        title_hint = show_title

        include_series = getattr(req, 'include_series', True)

        # Neither type selected — nothing to do
        if not req.include_seasons and not include_series:
            return {
                "rating_key": rating_key,
                "show_title": show_details.get("name", ""),
                "status": "skipped",
                "reason": "No poster types selected (include_series=False, include_seasons=False)",
                "poster_fallback": False,
                "logo_fallback": False,
            }

        if not req.include_seasons:
            # Series poster only
            return _render_tv_series_poster(
                rating_key, tmdb_id, tvdb_id, show_details, template_id, preset_id,
                render_options_base, poster_filter, logo_preference, logo_mode,
                white_logo_fallback, language_pref, req,
                source=source
            )
        else:
            # Season posters (and optionally series poster)
            return _render_all_tv_seasons(
                rating_key, tmdb_id, tvdb_id, show_details, template_id, preset_id,
                render_options_base, poster_filter, logo_preference, logo_mode,
                white_logo_fallback, language_pref, req,
                season_poster_filter_final, season_options_final,
                source=source,
                affected_seasons=affected_seasons,
                include_series=include_series,
            )

    except NoPosterAvailableError as e:
        # Not a failure -- see the matching comment in _process_single_movie's
        # equivalent except clause. Stays pending for the retry queue's next pass.
        display_title = title_hint
        if display_title == rating_key:
            cached_title, _ = db.get_title_for_rating_key(rating_key)
            display_title = cached_title or rating_key
        logger.info("[BATCH TV] No poster found for %s (%s) — will retry at next interval", display_title, rating_key)
        return {
            "rating_key": rating_key,
            "show_title": display_title if display_title != rating_key else "",
            "status": "no_poster_available",
            "poster_fallback": False,
            "logo_fallback": False,
        }

    except Exception as e:
        logger.error("[BATCH TV] Error for %s (%s): %s", title_hint, rating_key, e)
        # See the matching comment in _process_single_movie's except block: fall
        # back to tv_cache's own Plex title (from the last scan) before the
        # opaque "(rating key N)" placeholder.
        display_title = title_hint
        if display_title == rating_key:
            cached_title, _ = db.get_title_for_rating_key(rating_key)
            display_title = cached_title or f"(rating key {rating_key})"
        try:
            db.record_poster_history(
                rating_key=rating_key,
                library_id=str(req.library_id or ""),
                title=display_title,
                year=None,
                template_id=req.template_id,
                preset_id=req.preset_id,
                action="failed",
                source=source,
                status="failed",
                error_message=str(e),
            )
        except Exception:
            pass
        return {
            "rating_key": rating_key,
            "show_title": display_title if display_title != f"(rating key {rating_key})" else "",
            "status": "error",
            "error": str(e),
            "poster_fallback": False,
            "logo_fallback": False,
            "servers": getattr(e, "batch_servers", []),
        }


class _ReqPosterFallbacks:
    """``req_fallbacks`` for select_tv_series_assets/select_tv_season_assets that
    reads ``req.fallbackPoster{Action,Template,Preset}`` lazily -- only when the
    moved selection code reaches that operand of its ``render_options.get(...) or
    req.fallbackPoster...`` chain, exactly as the inline code did before. A plain
    BatchRequest has no such fields, so reading them eagerly would change when
    (and whether) that AttributeError surfaces."""

    def __init__(self, req):
        self._req = req

    def get(self, key, default=None):
        return getattr(self._req, key)


def _render_tv_series_poster(
    rating_key: str,
    tmdb_id: int,
    tvdb_id: Optional[int],
    show_details: dict,
    template_id: str,
    preset_id: Optional[str],
    render_options: dict,
    poster_filter: str,
    logo_preference: str,
    logo_mode: str,
    white_logo_fallback: str,
    language_pref: str,
    req: Union[BatchRequest, TVShowBatchRequest],
    source: str = "batch",
):
    """Render series-level poster for a TV show."""
    _update_batch_status({
        "current_movie": show_details.get("name", rating_key),
        "current_step": "Fetching series images",
    })

    # Get series-level images, merged with TVDB/Fanart if available
    show_imgs = fetch_tv_series_images(tmdb_id, tvdb_id, show_details, log_label="[BATCH TV]",
                                       language_pref=language_pref, stop_when=poster_filter)
    posters = show_imgs.get("posters", [])
    logos = show_imgs.get("logos", [])

    logger.debug("[BATCH TV] Series posters=%d logos=%d filter=%s", len(posters), len(logos), poster_filter)

    _update_batch_status({
        "current_step": "Selecting assets",
    })

    # Select poster (template fallback logic matching preview.py) + logo.
    # Raises NoPosterAvailableError("No poster found for series") when none.
    choice = select_tv_series_assets(
        tmdb_id, show_details, {"posters": posters, "logos": logos},
        PresetContext(
            template_id=template_id,
            preset_id=preset_id,
            options=render_options,
            poster_filter=poster_filter,
            logo_mode=logo_mode,
            logo_preference=logo_preference,
            season_options={},
            season_poster_filter=poster_filter,
            white_logo_fallback=white_logo_fallback,
            language_pref=language_pref,
        ),
        _ReqPosterFallbacks(req), "[BATCH TV]",
    )
    if choice.skip_status:
        return {
            "rating_key": rating_key,
            "status": "skipped",
            "reason": "No poster found with filter, fallback action is skip",
            "poster_fallback": False,
            "logo_fallback": False,
        }

    poster = choice.poster
    poster_url = choice.poster_url
    logo_url = choice.logo_url
    render_options = choice.options
    template_id = choice.template_id
    preset_id = choice.preset_id
    poster_fallback_used = choice.poster_fallback_action == "template"
    poster_fallback_template_used = choice.poster_fallback_template
    poster_fallback_preset_used = choice.poster_fallback_preset

    # Render the poster
    return _render_and_save_poster(
        rating_key, poster_url, logo_url, render_options, template_id, preset_id,
        show_details.get("name"), show_details.get("first_air_date", "")[:4] if show_details.get("first_air_date") else None,
        req, is_tv=True,
        poster_fallback_used=poster_fallback_used,
        poster_fallback_template=poster_fallback_template_used,
        poster_fallback_preset=poster_fallback_preset_used,
        logo_fallback_used=choice.logo_fallback_used,
        logo_fallback_template=choice.logo_fallback_template,
        logo_fallback_preset=choice.logo_fallback_preset,
        poster_is_textless=bool(poster and not poster.get("has_text")),
        source=source,
        tmdb_id=tmdb_id,
        tvdb_id=tvdb_id,
        logo_was_expected=str(logo_mode).lower() != "none",
        series_poster=poster,
    )


def _list_show_seasons(rating_key: str, server_id: str) -> List[Dict[str, Any]]:
    """A show's seasons as [{"index", "key", "title"}], sorted by index: Plex
    via /children, Jellyfin/Emby via list_seasons(). Raises on failure. Shared
    by the full render (_render_all_tv_seasons()) and overlay-only titles."""
    seasons = []
    if server_id != "plex-1":
        from ..media_server import get_client
        client = get_client(server_id)
        if not client or not hasattr(client, "list_seasons"):
            raise Exception(
                f"No configured/enabled media server for server_id={server_id}, "
                "or it doesn't support season listing."
            )
        for s in client.list_seasons(rating_key):
            if s.get("index") is not None and s.get("key"):
                seasons.append({
                    "index": int(s["index"]),
                    "key": s["key"],
                    "title": s.get("title") or f"Season {s['index']}",
                })
        seasons.sort(key=lambda s: s["index"])
    else:
        # Fetch seasons from Plex
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/children"
        try:
            r = plex_session.get(url, headers=plex_headers(), timeout=6)
            r.raise_for_status()
        except Exception as e:
            raise Exception(f"Failed to fetch seasons: {e}")

        import xml.etree.ElementTree as ET
        root = ET.fromstring(r.text)
        for directory in root.findall(".//Directory"):
            season_index = int(directory.get("index", -1))
            season_key = directory.get("ratingKey", "")
            season_title = directory.get("title", f"Season {season_index}")
            if season_index >= 0:
                seasons.append({
                    "index": season_index,
                    "key": season_key,
                    "title": season_title
                })

        seasons.sort(key=lambda s: s["index"])
    return seasons


def _render_all_tv_seasons(
    rating_key: str,
    tmdb_id: int,
    tvdb_id: Optional[int],
    show_details: dict,
    template_id: str,
    preset_id: Optional[str],
    render_options: dict,
    poster_filter: str,
    logo_preference: str,
    logo_mode: str,
    white_logo_fallback: str,
    language_pref: str,
    req: Union[BatchRequest, TVShowBatchRequest],
    season_poster_filter: str = "all",
    season_options: Optional[dict] = None,
    source: str = "batch",
    affected_seasons: Optional[List[int]] = None,
    include_series: bool = True,
):
    """Render all seasons for a TV show.

    Args:
        affected_seasons: If provided, only process these specific season numbers.
                         Used by webhooks to only generate posters for newly added seasons.
                         If None or empty, process all seasons (batch mode).
    """
    _seasons_start = time.time()
    show_title = show_details.get("name", "Unknown")

    # Season enumeration used to be a hard Plex-only guard here (raising rather than
    # ever reaching Plex's own /children endpoint with a Jellyfin id). That guard
    # predated Quirk #100's real season-level Jellyfin/Emby resolution
    # (MediaServerClient.list_seasons()/find_season_by_index(), confirmed live
    # against a real Jellyfin server) -- season enumeration for a non-Plex show is
    # genuinely supported now, via the exact same client method
    # api_tv_show_seasons() (tv_shows.py) already uses for the season-list endpoint.
    server_id = db.get_server_id_for_rating_key(rating_key)
    seasons = _list_show_seasons(rating_key, server_id)
    logger.info("[BATCH TV] Found %d seasons for %s", len(seasons), show_title)

    # Filter seasons if affected_seasons is provided (webhook mode)
    # This prevents re-rendering all seasons when only one season has new episodes
    if affected_seasons:
        original_count = len(seasons)
        seasons = [s for s in seasons if s["index"] in affected_seasons]
        logger.info("[BATCH TV] Filtered to %d affected seasons from %d total: %s",
                    len(seasons), original_count, affected_seasons)

    # Get series-level logos (reused for all seasons), merged with TVDB/Fanart.
    # log_label=None: this caller has always swallowed TVDB/Fanart failures silently.
    # stop_when=None: the season picks fall back to these series posters with the
    # season filter, so they need every source's posters, not just the first match.
    show_imgs = fetch_tv_series_images(tmdb_id, tvdb_id, show_details, log_label=None,
                                       language_pref=language_pref)
    series_logos = show_imgs.get("logos", [])
    series_posters = show_imgs.get("posters", [])

    # Selection context shared by the series block and every season. Season options
    # are resolved (select_tv_season_assets -> db.resolve_season_options) on top of the
    # series options, so a season preset stored as a sparse diff (v1.6.32+) still
    # resolves to a complete option set.
    tv_ctx = PresetContext(
        template_id=template_id,
        preset_id=preset_id,
        options=render_options,
        poster_filter=poster_filter,
        logo_mode=logo_mode,
        logo_preference=logo_preference,
        season_options=season_options or {},
        season_poster_filter=season_poster_filter,
        white_logo_fallback=white_logo_fallback,
        language_pref=language_pref,
    )
    req_fallbacks = _ReqPosterFallbacks(req)

    results = []

    # Render series poster only when:
    # - include_series is True (user opted in), AND
    # - not in webhook mode with affected_seasons (webhooks with affected_seasons target specific seasons only)
    should_render_series = include_series and not affected_seasons

    # The MediUX set every season follows: the series render's own pick, or (no
    # series render this run) the set the series pick would choose.
    series_set_id = None
    if not should_render_series:
        series_set_id = series_set_id_for_seasons(tmdb_id, series_posters, poster_filter)

    if should_render_series:
        # Render series poster first before processing seasons
        logger.info("[BATCH TV] Rendering series poster for %s before seasons", show_title)
        _update_batch_status({
            "current_movie": f"{show_title} - Series Poster",
            "current_step": "Rendering series poster",
        })

        try:
            # Select series poster with template fallback logic (matching _render_tv_series_poster).
            # Here a skip / no poster is not an error: both just log "No series poster found".
            try:
                series_choice = select_tv_series_assets(
                    tmdb_id, show_details, {"posters": series_posters, "logos": series_logos},
                    _dc_replace(tv_ctx, options=dict(render_options)), req_fallbacks, "[BATCH TV]",
                    fallback_log_context=" for series",
                )
            except NoPosterAvailableError:
                series_choice = None
            series_poster = series_choice.poster if series_choice else None
            series_set_id = series_choice.mediux_set_id if series_choice else None

            if series_poster:
                series_poster_url = series_choice.poster_url
                series_logo_url = series_choice.logo_url
                series_render_options = series_choice.options
                series_template_id = series_choice.template_id
                series_preset_id = series_choice.preset_id
                series_poster_fallback_used = series_choice.poster_fallback_action == "template"
                series_poster_fallback_template = series_choice.poster_fallback_template
                series_poster_fallback_preset = series_choice.poster_fallback_preset

                # Render series poster with potentially updated template/preset from fallback
                series_result = _render_and_save_poster(
                    rating_key, series_poster_url, series_logo_url, series_render_options, series_template_id, series_preset_id,
                    show_title, show_details.get("first_air_date", "")[:4] if show_details.get("first_air_date") else None,
                    req, is_tv=True,
                    poster_fallback_used=series_poster_fallback_used,
                    poster_fallback_template=series_poster_fallback_template,
                    poster_fallback_preset=series_poster_fallback_preset,
                    logo_fallback_used=series_choice.logo_fallback_used,
                    logo_fallback_template=series_choice.logo_fallback_template,
                    logo_fallback_preset=series_choice.logo_fallback_preset,
                    poster_is_textless=bool(series_poster and not series_poster.get("has_text")),
                    source=source,
                    tmdb_id=tmdb_id,
                    tvdb_id=tvdb_id,
                    logo_was_expected=str(logo_mode).lower() != "none",
                    series_poster=series_choice.poster,
                )
                results.append({
                    **series_result,
                    "season": "Series",
                    "is_series": True
                })
                logger.info("[BATCH TV] Series poster rendered successfully for %s", show_title)
            else:
                logger.warning("[BATCH TV] No series poster found for %s", show_title)
        except Exception as e:
            logger.error("[BATCH TV] Failed to render series poster for %s: %s", show_title, e)
            if series_set_id is None:
                # No series pick to follow: the seasons use the set the series pick would choose.
                try:
                    series_set_id = series_set_id_for_seasons(tmdb_id, series_posters, poster_filter)
                except Exception:
                    series_set_id = None
            results.append({
                "rating_key": rating_key,
                "season": "Series",
                "is_series": True,
                "status": "error",
                "error": str(e),
                "poster_fallback": False,
                "logo_fallback": False,
                "servers": getattr(e, "batch_servers", []),
            })
    else:
        # Webhook mode with affected_seasons - skip series poster
        logger.info("[BATCH TV] Skipping series poster for %s (webhook mode, affected_seasons=%s)", show_title, affected_seasons)
    
    # For webhook mode, check if we should skip seasons that already have posters
    skip_existing_seasons = False
    if source == "webhook":
        try:
            ui_settings = db.get_ui_settings()
            always_regen = (ui_settings or {}).get("automation", {}).get("webhookAlwaysRegenerateSeason", False)
            skip_existing_seasons = not always_regen
        except Exception:
            skip_existing_seasons = True  # Default: skip existing

    # Now process individual seasons
    for season in seasons:
        # A show with many seasons can take a while to work through -- check
        # between seasons (not just once at the very top of
        # _process_single_tv_show(), before this whole function was even
        # called) so stopping a batch doesn't mean waiting out every
        # remaining season of an already-in-flight show.
        if source == "batch" and _is_batch_cancel_requested():
            logger.info("[BATCH TV] Stopping %s mid-show -- batch was stopped", show_title)
            break

        season_index = season["index"]
        season_key = season["key"]
        season_title = season["title"]

        # Skip season if poster already sent (webhook mode only)
        if skip_existing_seasons and db.has_poster_been_sent(season_key):
            logger.info("[BATCH TV] Season poster already sent for %s - %s (season_key=%s), skipping", show_title, season_title, season_key)
            results.append({
                "rating_key": season_key,
                "season": season_title,
                "season_index": season_index,
                "status": "skipped_existing",
                "poster_fallback": False,
                "logo_fallback": False,
            })
            continue

        logger.info("[BATCH TV] Processing %s - %s", show_title, season_title)

        _update_batch_status({
            "current_movie": f"{show_title} - {season_title}",
            "current_step": "Fetching season images",
        })

        # Fetch season images (TMDb + TVDB) and select poster (template fallback logic
        # matching preview.py) + logo with the season's own logo mode.
        season_choice = select_tv_season_assets(
            tmdb_id, season_index, show_details, series_posters, series_logos,
            tv_ctx, req_fallbacks, "[BATCH TV]",
            tvdb_id=tvdb_id, season_title=season_title,
            series_set_id=series_set_id,
        )
        poster = season_choice.poster

        if not poster:
            logger.warning("[BATCH TV] No poster found for %s - %s, skipping", show_title, season_title)
            results.append({
                "rating_key": season_key,
                "season": season_title,
                "season_index": season_index,
                "status": season_choice.skip_status or "skipped_no_poster",
                "poster_fallback": False,
                "logo_fallback": False,
            })
            continue

        season_render_options = season_choice.options
        season_template_id = season_choice.template_id
        season_preset_id = season_choice.preset_id
        season_poster_fallback_used = season_choice.poster_fallback_action == "template"
        season_poster_fallback_template = season_choice.poster_fallback_template
        season_poster_fallback_preset = season_choice.poster_fallback_preset
        season_logo_mode = season_choice.logo_mode
        poster_url = season_choice.poster_url
        logo_url = season_choice.logo_url

        # Add season_text/season_number to season-specific options
        season_render_options["season_text"] = season_title
        season_render_options["season_number"] = str(season_index) if season_index is not None else ""

        # Render the poster with potentially updated template/preset from fallback.
        # Wrapped in try/except (matching the series-poster block above) so one
        # season's failure (e.g. an upload error) doesn't abort every other
        # season/the whole show's batch item -- previously an unhandled exception
        # here propagated all the way out of this function, marking the entire
        # show FAILED even when earlier seasons had already rendered/saved fine.
        try:
            result = _render_and_save_poster(
                season_key, poster_url, logo_url, season_render_options, season_template_id, season_preset_id,
                show_title, show_details.get("first_air_date", "")[:4] if show_details.get("first_air_date") else None,
                req, is_tv=True, season_title=season_title, season_index=season_index,
                poster_fallback_used=season_poster_fallback_used,
                poster_fallback_template=season_poster_fallback_template,
                poster_fallback_preset=season_poster_fallback_preset,
                logo_fallback_used=season_choice.logo_fallback_used,
                logo_fallback_template=season_choice.logo_fallback_template,
                logo_fallback_preset=season_choice.logo_fallback_preset,
                poster_is_textless=bool(poster and not poster.get("has_text")),
                source=source,
                tmdb_id=tmdb_id,
                tvdb_id=tvdb_id,
                logo_was_expected=str(season_logo_mode).lower() != "none",
                server_id_hint=server_id,
            )
            results.append(result)
        except Exception as season_err:
            logger.error("[BATCH TV] Failed to render %s - %s: %s", show_title, season_title, season_err)
            results.append({
                "rating_key": season_key,
                "season": season_title,
                "season_index": season_index,
                "status": "error",
                "error": str(season_err),
                "poster_fallback": False,
                "logo_fallback": False,
                "servers": getattr(season_err, "batch_servers", []),
            })

    logger.info("[BATCH TV] '%s' done in %.1fs (rating_key=%s, %d season(s))",
                show_title, time.time() - _seasons_start, rating_key, len(results))

    return {
        "rating_key": rating_key,
        "show_title": show_title,
        "status": "ok",
        "seasons_processed": len(results),
        "results": results
    }


def _resend_cached_bytes_for_tv(rating_key: str, display_title: str, title: str, cached_bytes: bytes, req, source: str, is_tv: bool, season_index: Optional[int],
                                reuse: tuple = (False, None, (None, None))) -> dict:
    """TV/season counterpart to _resend_cached_bytes_for_movie() — see that function's
    docstring for the rationale. Uploads previously-rendered bytes to a (possibly
    brand-new) rating_key instead of rendering fresh."""
    try:
        content_type = "image/png" if cached_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        upload_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
        headers = {"X-Plex-Token": settings.PLEX_TOKEN, "Content-Type": content_type}
        r = plex_session.post(upload_url, headers=headers, data=cached_bytes, timeout=20)
        r.raise_for_status()

        try:
            cache_ctx = SaveContext(media_type="tv-show" if is_tv else "movie", title=title, rating_key=rating_key,
                                     library_label=resolve_library_label(req.library_id) if req.library_id else "",
                                     season=season_index if is_tv else None)
        except Exception:
            cache_ctx = None
        save_or_cache_render(rating_key, cached_bytes, cache_ctx)

        if req.labels:
            removed_labels = []
            for label in req.labels:
                try:
                    plex_remove_label(rating_key, label)
                    removed_labels.append(label.lower())
                except Exception as label_err:
                    logger.warning("[BATCH] Label removal failed for %s [%s]: %s", rating_key, display_title, label_err)
            if removed_labels:
                current = db.get_tv_labels(rating_key)
                db.update_tv_labels(rating_key, [l for l in current if l.lower() not in removed_labels], library_id=req.library_id or "default")

        label_to_add = get_label_to_add()
        if label_to_add:
            try:
                plex_add_label(rating_key, label_to_add)
                current = db.get_tv_labels(rating_key)
                if label_to_add.lower() not in [l.lower() for l in current]:
                    db.update_tv_labels(rating_key, current + [label_to_add], library_id=req.library_id or "default")
            except Exception as label_err:
                logger.warning("[BATCH] Label add failed for %s [%s]: %s", rating_key, display_title, label_err)

        try:
            db.record_poster_history(
                rating_key=rating_key, library_id=str(req.library_id or ""), title=display_title,
                year=None, template_id=reuse[2][0] or req.template_id, preset_id=reuse[2][1] or req.preset_id,
                action="resent_to_plex", source=source, poster_data=cached_bytes,
            )
        except Exception as history_err:
            logger.debug("[BATCH] Failed to record history for cached-poster reuse: %s", history_err)

        try:
            if is_tv:
                from .tv_shows import _remove_poster_cache as _remove_tv_poster_cache
                _remove_tv_poster_cache(rating_key, "tv")
            else:
                from .movies import _remove_poster_cache as _remove_movie_poster_cache
                _remove_movie_poster_cache(rating_key)
        except Exception:
            pass

        logger.info("[BATCH] Reused cached poster sent to Plex for %s [%s]", rating_key, display_title)
        _log_reuse_retry(display_title, reuse, req.preset_id)
        return {
            "rating_key": rating_key, "season": title if season_index is None else f"Season {season_index}",
            "title": display_title, "status": "ok",
            "poster_fallback": False, "logo_fallback": False, "needs_retry": reuse[0], "retry_reason": reuse[1],
        }
    except Exception as e:
        logger.error("[BATCH] Reused-cached-poster send failed for %s [%s]: %s", rating_key, display_title, e)
        return {
            "rating_key": rating_key, "title": display_title, "status": "error", "error": str(e),
            "poster_fallback": False, "logo_fallback": False,
        }


def _render_and_save_poster(
    rating_key: str,
    poster_url: str,
    logo_url: Optional[str],
    render_options: dict,
    template_id: str,
    preset_id: Optional[str],
    title: str,
    year: Optional[str],
    req: Union[BatchRequest, MovieBatchRequest, TVShowBatchRequest],
    is_tv: bool = False,
    season_title: Optional[str] = None,
    season_index: Optional[int] = None,
    poster_fallback_used: bool = False,
    poster_fallback_template: Optional[str] = None,
    poster_fallback_preset: Optional[str] = None,
    logo_fallback_used: bool = False,
    logo_fallback_template: Optional[str] = None,
    logo_fallback_preset: Optional[str] = None,
    source: str = "batch",
    tmdb_id: Optional[int] = None,
    logo_was_expected: bool = True,
    poster_is_textless: Optional[bool] = None,
    server_id_hint: Optional[str] = None,
    tvdb_id: Optional[int] = None,
    series_poster: Optional[dict] = None,
):
    """Common rendering and saving logic for both movies and TV shows.

    ``series_poster`` (the chosen poster dict) is passed by the two series call
    sites only, for the MediUX creator ranking (Quirk #250)."""
    _render_start = time.time()
    # Whether rating_key is genuinely a Plex item -- see the identical is_plex_item
    # comment in _process_single_movie() (Quirk #106) for the full rationale. A
    # season's own rating_key is never itself cached in tv_cache (only series-level
    # rows are), so a live db.get_server_id_for_rating_key() lookup for a season
    # would silently default to 'plex-1' even for a Jellyfin-sourced season --
    # callers that already know the real server (season calls from
    # _render_all_tv_seasons()) pass server_id_hint explicitly instead of relying
    # on that lookup, matching the established server_id_hint pattern already used
    # by fetch_and_cache_poster()/_resolve_non_plex_client() (Quirk #90).
    item_server_id = server_id_hint or db.get_server_id_for_rating_key(rating_key)
    is_plex_item = item_server_id == "plex-1"
    # Per-server outcomes for the Batch Edit run summary (batch_runs.py, Quirk #253).
    server_report: List[Dict] = []
    # Create a combined display title for history (e.g., "Show Name - Season 1" for TV seasons)
    display_title = f"{title} - {season_title}" if season_title else title

    # Lazy, memoized {folder} lookup -- shares one Plex metadata fetch between the
    # save_locally and send_to_plex blocks below instead of firing it twice per item.
    # TV: show-level only (season_title is None) -- a show's folder is fetched by
    # walking up from an episode's file path, so resolving it once per show is
    # enough; per-season resolution would mean N redundant Plex fetches per show
    # (episodes always live under the same one show folder either way). Season
    # posters keep falling back to {title}, matching the existing documented
    # behavior (see OutputTab.vue's "{folder} ... show-level only, not individual
    # seasons" copy).
    _folder_name_cache: list = []

    def _get_movie_folder_name_once() -> Optional[str]:
        if is_tv and season_title is not None:
            return None
        if not _folder_name_cache:
            # Server-aware: get_media_folder_name() forwards to a Plex-only
            # live metadata fetch either way (movie or show) -- skip it
            # entirely for a Jellyfin/Emby-sourced item rather than paying
            # for a doomed fetch before falling back to {title} anyway.
            _folder_name_cache.append(get_media_folder_name(rating_key, is_tv) if is_plex_item else None)
        return _folder_name_cache[0]

    needs_retry = (logo_was_expected and logo_url is None) or poster_fallback_used or logo_fallback_used
    # See the matching movie-path comment in _process_single_movie for why this check exists
    # independent of the ordinary needs_retry logic (RETRY_REASON_MANUAL_TEXTLESS, database.py).
    if getattr(req, 'require_textless_poster', False) and not poster_is_textless:
        needs_retry = True
    # Retry-queue runs only want to upload once the render actually meets the template spec
    skip_send_not_ideal = getattr(req, 'send_only_if_ideal', False) and needs_retry
    # Creator-wait retry (Quirk #250): series renders only (seasons follow the series set).
    _creator_blocked = season_index is None and mediux_ranking.guard_blocks(req, series_poster)
    if _creator_blocked:
        logger.info("[BATCH] Not uploading %s: no better-ranked MediUX creator than %s",
                    title, getattr(req, 'mediux_sent_creator', None) or "the current poster")
        skip_send_not_ideal = True

    # Reuse a recently-sent poster for this TMDb ID (+season) instead of rendering fresh,
    # if configured — same rationale/scoping as the equivalent check in
    # _process_single_movie(): only for passively-discovered items (webhook/auto_generate),
    # never for an explicit manual batch/save/send. Note this only skips the render+upload
    # below, not the TMDb/Fanart fetch — that already happened in the caller
    # (_render_tv_series_poster()/_render_all_tv_seasons()) before this function was
    # invoked, so the savings here are the CPU-heavy render + the Plex upload, not the
    # network calls.
    # Not for the retry queue / Retry Now either (see _process_single_movie()).
    if (source in ("webhook", "auto_generate") and req.send_to_plex and not skip_send_not_ideal
            and not getattr(req, "send_only_if_ideal", False)):
        reuse_days = get_reuse_cached_poster_days()
        if reuse_days > 0:
            from ..resend_policy import reuse_check
            _reuse_ok, _reuse_why = reuse_check(template_id, preset_id)
            if not _reuse_ok:
                logger.info("[BATCH] Not reusing the cached poster for tmdb_id=%s [%s]: %s; rendering fresh",
                            tmdb_id, display_title, _reuse_why)
                reuse_days = 0
        if reuse_days > 0:
            cached_bytes = load_render_cache_by_tmdb("tv-show" if is_tv else "movie", tmdb_id, reuse_days, season_index if is_tv else None)
            if cached_bytes:
                logger.info(
                    "[BATCH] Reusing cached poster for tmdb_id=%s%s instead of regenerating "
                    "(rating_key=%s [%s] looked new, but a poster was sent within the last %.0f day(s))",
                    tmdb_id, f" season={season_index}" if season_index is not None else "", rating_key, display_title, reuse_days,
                )
                _media = "tv-show" if is_tv else "movie"
                reuse = reused_poster_retry(load_render_cache_info_by_tmdb(_media, tmdb_id, season_index if is_tv else None),
                                            template_id, preset_id, _media, tmdb_id, season_index if is_tv else None)
                return _resend_cached_bytes_for_tv(rating_key, display_title, title, cached_bytes, req, source, is_tv, season_index, reuse)

    # Inject Plex media metadata (resolution/codec/audio/edition) plus
    # tmdb_id/media_type for studio/streaming-platform badges
    from ..config import inject_plex_media_metadata
    inject_plex_media_metadata(
        render_options, rating_key,
        tmdb_id=tmdb_id, is_tv=is_tv,
        log_prefix="[BATCH TV] ",
    )

    # Pass preset_id so the template renderer can look up linked overlay configs
    if preset_id:
        render_options["preset_id"] = preset_id

    # {title}/{year} Custom Text substitution (universal.py's _render_text_overlay())
    # reads options["movie_title"]/["movie_year"] -- the movie path
    # (_process_single_movie) has always set these, but this shared TV series/
    # season render function never did, on either code path that reaches it
    # (series poster or season poster -- season_text/season_number, the
    # SEPARATE {season}/{season number} template vars, are already set by the
    # caller before this function runs, which is what made this gap easy to
    # miss). Every TV batch/webhook/auto-generate/retry render of a preset
    # using {title}/{year} in Custom Text has therefore always substituted an
    # empty string, silently -- {title}.replace("{title}", "") -- since
    # `if custom_text:` only checks the raw, pre-substitution template string
    # (still truthy), not the post-substitution result. `title`/`year` here
    # are this function's own params -- the plain show name/year, same value
    # for both the series call and every season call (season-specific
    # decoration is season_title/season_index, kept separate on purpose).
    render_options["movie_title"] = title or ""
    render_options["movie_year"] = str(year) if year else ""

    _update_batch_status({
        "current_step": "Rendering poster",
    })

    # Check if overlay caching is enabled
    ui_settings = db.get_ui_settings()
    use_overlay_cache = ui_settings.get("performance", {}).get("useOverlayCache", True)

    # "Media server" overlay rule: this render is for the item's own server.
    render_options["metadata"] = dict(render_options.get("metadata") or {}, media_server=item_server_id or "plex-1")
    # Use overlay cache rendering (takes URLs directly)
    rendered = render_with_overlay_cache(
        template_id,
        preset_id,
        poster_url,
        logo_url,
        render_options,
        use_cache=use_overlay_cache
    )

    # Save locally if requested
    save_path = None
    if req.save_locally:
        _update_batch_status({
            "current_step": "Saving to disk",
        })

        try:
            media_type = "tv-show" if is_tv else "movie"
            library_label = resolve_library_label(req.library_id) if req.library_id else ""
            from .save import get_output_format_settings
            fmt_settings = get_output_format_settings()

            ctx = SaveContext(
                media_type=media_type,
                title=title,
                year=int(year) if year else None,
                rating_key=rating_key,
                library_label=library_label,
                season=season_index if is_tv else None,
                folder_name=_get_movie_folder_name_once(),
            )
            save_path = resolve_save_path(ctx, fmt_settings["ext"], batch_subfolder=req.batch_subfolder)
            save_path.parent.mkdir(parents=True, exist_ok=True)

            # Embed library metadata into the image
            rendered = embed_library_metadata(
                rendered,
                req.library_id,
                library_label,
                title,
                str(year) if year else None
            )

            # Save in the user's preferred format
            pil_format = fmt_settings["pil_format"]

            if pil_format == "PNG":
                pnginfo = PngImagePlugin.PngInfo()
                pnginfo.add_text("simposter_library_id", str(req.library_id or ""))
                pnginfo.add_text("simposter_library_name", library_label or "")
                if title:
                    pnginfo.add_text("simposter_movie_title", title)
                if year:
                    pnginfo.add_text("simposter_movie_year", str(year))
                if template_id:
                    pnginfo.add_text("simposter_template_id", template_id)
                if preset_id:
                    pnginfo.add_text("simposter_preset_id", preset_id)
                pnginfo.add_text("simposter_rating_key", str(rating_key or ""))
                pnginfo.add_text("simposter_is_tv", "1" if is_tv else "0")
                rendered.save(str(save_path), "PNG", pnginfo=pnginfo, optimize=False, compress_level=fmt_settings["quality"])
            elif pil_format == "WEBP":
                rendered.convert("RGB").save(str(save_path), "WEBP", quality=fmt_settings["quality"])
            else:
                # For JPEG, embed metadata in EXIF UserComment field (matching the PNG
                # branch above — this was previously missing, so JPEG-format TV/season
                # local assets had no embedded metadata at all: no library, title, or
                # rating_key, which also broke Local Assets library-filtering for them).
                import json
                rendered_rgb = rendered.convert("RGB")
                exif = rendered_rgb.getexif()
                if exif is None:
                    from PIL.Image import Exif
                    exif = Exif()
                metadata_json = json.dumps({
                    "simposter_library_id": str(req.library_id or ""),
                    "simposter_library_name": library_label or "",
                    "simposter_movie_title": title or "",
                    "simposter_movie_year": str(year) if year else "",
                    "simposter_rating_key": str(rating_key or ""),
                    "simposter_is_tv": "1" if is_tv else "0",
                })
                exif[0x9286] = metadata_json.encode('utf-8')
                rendered_rgb.save(str(save_path), "JPEG", quality=fmt_settings["quality"], exif=exif.tobytes(), subsampling=0)
            logger.info("[BATCH] Saved %s to: %s", title, save_path)

            # Record history
            try:
                db.record_poster_history(
                    rating_key=rating_key,
                    library_id=str(req.library_id or ""),
                    title=display_title,
                    year=year,
                    template_id=template_id,
                    preset_id=preset_id,
                    action="saved_local",
                    save_path=str(save_path),
                    source=source,
                    poster_fallback_used=poster_fallback_used,
                    poster_fallback_template=poster_fallback_template,
                    poster_fallback_preset=poster_fallback_preset,
                    logo_fallback_used=logo_fallback_used,
                    logo_fallback_template=logo_fallback_template,
                    logo_fallback_preset=logo_fallback_preset,
                )
            except Exception:
                pass
        except Exception as save_err:
            logger.error("[BATCH] Save error for %s: %s", display_title, save_err)

    # Send to Plex if requested
    payload = None
    # Defaults to the raw source URL (today's existing behavior for the DB's cached
    # logo_url); upgraded to a locally-cached URL further below if a logo actually
    # gets uploaded to Plex this run. Must be set unconditionally here since it's
    # read unconditionally at the bottom of this function, regardless of whether
    # a Plex send even happens this run.
    logo_url_for_cache = logo_url
    # Non-Plex targets this poster should ALSO sync to (Quirk #95's follow-up,
    # see MovieBatchRequest/TVShowBatchRequest.targets in schemas.py). Season
    # sync is genuinely supported now (Quirk #100) -- sync_render_to_linked_servers()
    # resolves the season on each linked server itself via find_season_by_index().
    other_targets = [t for t in (getattr(req, 'targets', None) or []) if t and (t != "plex-1" or not is_plex_item)]
    # A merged item currently displayed under a non-Plex identity has a
    # rating_key that isn't Plex's own -- the direct-upload block below can
    # never reach Plex for it. Route that case through the same tmdb_id-based
    # resolution used for Jellyfin/Emby targets, with 'plex-1' included --
    # PlexClient fully implements find_item_by_external_id()/upload_image()/
    # find_season_by_index() (Quirk #58/#100), so this works identically for
    # the series and season cases. See the identical, fuller comment in
    # _process_single_movie() (Quirk #110) for the complete rationale.
    sync_targets = list(other_targets)
    if req.send_to_plex and not is_plex_item and "plex-1" not in sync_targets:
        sync_targets.append("plex-1")
    do_multiserver_send = bool(sync_targets)
    # Populated below if the sync block actually runs -- read unconditionally
    # into the result dict further down (see the matching movie-path comment
    # in _process_single_movie()).
    synced: List[Dict[str, str]] = []
    if skip_send_not_ideal:
        _report_unreported(server_report, _requested_servers(req), "not_sent",
                           "held back until the render meets the preset")
    if skip_send_not_ideal and not _creator_blocked:
        logger.info("[BATCH] Skipping Plex upload for %s — still needs_retry and send_only_if_ideal is set", display_title)
    elif req.send_to_plex or do_multiserver_send:
        # PNG when the user's output format is PNG (lossless, matches a manual Plex
        # upload of the saved file), otherwise a high-quality JPEG. Computed once
        # regardless of which target(s) triggered this branch (see the identical
        # movie-path comment in _process_single_movie()).
        from .save import encode_poster_for_plex
        payload, content_type = encode_poster_for_plex(rendered)

    if do_multiserver_send and not skip_send_not_ideal:
        _update_batch_status({
            "current_step": f"Sending to {', '.join(_server_type_label(t) for t in sync_targets)}",
        })
        try:
            logo_bytes_for_sync = None
            logo_ct_for_sync = None
            # The show's logo goes on the show only: seasons have no logo of
            # their own (Plex doesn't show one), so a season item sends none.
            if getattr(req, 'send_logos_to_plex', False) and logo_url and season_index is None:
                try:
                    logo_bytes_for_sync, logo_ct_for_sync = fetch_logo_for_upload(logo_url)
                except Exception as _logo_fetch_err:
                    logger.warning("[BATCH] Logo fetch for multi-server sync failed for %s: %s", display_title, _logo_fetch_err)
            from .media_server_send import sync_render_to_linked_servers
            synced = sync_render_to_linked_servers(
                tmdb_id=tmdb_id, media_type="tv", library_id=req.library_id,
                target_ids=sync_targets,
                poster_bytes=payload, poster_content_type=content_type,
                logo_bytes=logo_bytes_for_sync, logo_content_type=logo_ct_for_sync,
                title_hint=display_title,
                season_index=season_index,
                tvdb_id=tvdb_id,
                source_server_id=getattr(req, 'source_server_id', None) or "plex-1",
                known_item_ids={item_server_id: rating_key} if not is_plex_item and item_server_id else None,
                poster_for_server=_per_server_poster(
                    template_id, preset_id, poster_url, logo_url, render_options, use_overlay_cache,
                    item_server_id or "plex-1", payload, content_type),
                report=server_report,
            )
            _after_synced_logos(server_report, synced, logo_bytes_for_sync, req.library_id, source, season_index)
            if synced:
                logger.info("[BATCH] Synced to linked server(s) %s for %s", [s["server_id"] for s in synced], display_title)
                # See the identical, fuller comment on the movie-path call site
                # in _process_single_movie() (Quirk #112) -- same reasoning,
                # same shape, just TV's own title/year/season variables.
                for _s in synced:
                    if not _s.get("poster_bytes"):
                        # Only the logo reached this server (the poster upload
                        # failed or wasn't sent): no poster History row and no
                        # overlay state, or both would claim a poster it never got.
                        continue
                    try:
                        db.record_poster_history(
                            rating_key=_s["item_id"],
                            library_id=str(req.library_id or ""),
                            title=display_title,
                            year=year,
                            template_id=template_id,
                            preset_id=preset_id,
                            action="sent_to_media_server",
                            source=source,
                            poster_data=_s["poster_bytes"],
                            server_id=_s["server_id"],
                        )
                    except Exception as sync_history_err:
                        logger.debug("[BATCH] Failed to record history for sync to %s: %s", _s.get("server_id"), sync_history_err)
                    _record_overlay_send(
                        _s["server_id"], _s["item_id"], req, template_id, render_options,
                        poster_url, logo_url, media_type="tv", tmdb_id=tmdb_id,
                        title=title, year=year, season_index=season_index,
                    )
        except Exception as sync_err:
            logger.warning("[BATCH] Multi-server sync failed for %s: %s", display_title, sync_err)
            _report_unreported(server_report, sync_targets, "failed", str(sync_err))

    if req.send_to_plex and not is_plex_item:
        # Deliberately not re-querying db.get_server_id_for_rating_key(rating_key)
        # here -- for a season, rating_key is never itself DB-cached (only
        # series-level rows are), so a fresh lookup would silently default back
        # to 'plex-1' and print a wrong/misleading server_id, the exact bug
        # server_id_hint (Quirk #106) exists to avoid. is_plex_item already
        # reflects the correct, hint-aware answer.
        logger.info("[BATCH] Direct Plex upload not applicable for %s — attempted via linked-group resolution instead (see the preceding 'Synced to linked server(s)' line, if any)",
                    display_title)

    if not skip_send_not_ideal and req.send_to_plex and is_plex_item:
        _update_batch_status({
            "current_step": "Uploading to Plex",
        })

        try:
            upload_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
            headers = {
                "X-Plex-Token": settings.PLEX_TOKEN,
                "Content-Type": content_type,
            }
            upload_resp = plex_session.post(upload_url, headers=headers, data=payload, timeout=20)
            upload_resp.raise_for_status()
            batch_runs.add_report(server_report, "plex-1", ("sent", None))
            logger.info("[BATCH] Uploaded poster to Plex for %s", title)
            try:
                cache_ctx = SaveContext(
                    media_type="tv-show" if is_tv else "movie",
                    title=title,
                    year=int(year) if year else None,
                    rating_key=rating_key,
                    library_label=resolve_library_label(req.library_id) if req.library_id else "",
                    season=season_index if is_tv else None,
                    folder_name=_get_movie_folder_name_once() if save_to_asset_folder_on_send_enabled() else None,
                )
            except Exception:
                cache_ctx = None
            save_or_cache_render(rating_key, payload, cache_ctx)
            # Also save under the TMDb ID (+ season, for a season poster) so a future
            # rating_key rotation for this same title (Radarr/Sonarr re-grab, etc.) can
            # still find and reuse this poster — see reuseCachedPosterDays / config.py's
            # by-tmdb cache. Populated on every successful send, not just auto-generate
            # ones, so a manually-tuned poster is exactly as reusable as an auto-generated one.
            save_render_cache_by_tmdb("tv-show" if is_tv else "movie", tmdb_id, payload, season_index if is_tv else None,
                                      info=_cached_render_info(
                                          template_id, preset_id, source, bool(needs_retry),
                                          _retry_reason(logo_was_expected and logo_url is None,
                                                        poster_fallback_used, logo_fallback_used)))

            # Manual batch send resolves any pending retry for this item
            if source == "batch":
                try:
                    db.remove_from_retry_queue(rating_key)
                except Exception:
                    pass

            # Send logo to Plex if requested and a logo was used
            logger.info("[BATCH] Logo upload check: send_logos_to_plex=%s logo_url=%s rating_key=%s [%s]",
                        getattr(req, 'send_logos_to_plex', False), bool(logo_url), rating_key, display_title)
            if getattr(req, 'send_logos_to_plex', False) and logo_url and season_index is None:
                try:
                    logo_bytes, ct = fetch_logo_for_upload(logo_url)
                    if logo_bytes:
                        plex_logo_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/clearLogos"
                        logo_hdrs = {"X-Plex-Token": settings.PLEX_TOKEN, "Content-Type": ct}
                        _logo_resp = plex_session.post(plex_logo_url, headers=logo_hdrs, data=logo_bytes, timeout=20)
                        _logo_resp.raise_for_status()
                        _report_logo(server_report, "plex-1", ("sent", None))
                        from .. import poster_drift
                        poster_drift.record_sent("plex-1", rating_key, logo_bytes, "logo")
                        logger.info("[BATCH] Uploaded logo to Plex for %s [%s]", rating_key, display_title)
                        # Cache the just-uploaded bytes locally instead of caching the raw
                        # external TMDb/Fanart URL below -- see the matching comment in
                        # _process_single_movie() and CLAUDE.md Quirk #29 for why. The logo
                        # disk cache is shared and media-type-agnostic (keyed by rating_key,
                        # which is unique across the whole Plex server), so this always comes
                        # from movies.py even for TV/season items -- tv_shows.py has no logo
                        # cache functions of its own (the scan path for TV shows already
                        # reuses movies.py's fetch_and_cache_logo() the same way).
                        from .movies import _save_logo_cache, _logo_cache_url
                        cached_logo_path = _save_logo_cache(rating_key, logo_bytes, ct)
                        if cached_logo_path:
                            logo_url_for_cache = _logo_cache_url(rating_key, cached_logo_path)
                except Exception as logo_err:
                    logger.warning("[BATCH] Logo send to Plex failed for %s [%s]: %s", rating_key, display_title, logo_err)
                    _report_logo(server_report, "plex-1", ("failed", str(logo_err)))

            # Invalidate poster cache so UI shows updated poster
            if is_tv:
                from .tv_shows import _remove_poster_cache as _remove_tv_poster_cache
                _remove_tv_poster_cache(rating_key, "tv")
                logger.info("[BATCH] Invalidated TV poster cache for %s [%s]", rating_key, display_title)
            else:
                from .movies import _remove_poster_cache as _remove_movie_poster_cache
                _remove_movie_poster_cache(rating_key)
                logger.info("[BATCH] Invalidated movie poster cache for %s [%s]", rating_key, display_title)

            # Remove labels if specified
            if req.labels:
                logger.info("[BATCH] Removing labels %s from %s (%s)", req.labels, rating_key, display_title)
                removed_labels = []
                try:
                    for label_name in req.labels:
                        plex_remove_label(rating_key, label_name)
                        logger.info("[BATCH] Removed label '%s' from %s [%s]", label_name, rating_key, display_title)
                        removed_labels.append(label_name.lower())
                except Exception as label_err:
                    logger.warning("[BATCH] Label removal failed for %s [%s]: %s", rating_key, display_title, label_err)
                # Sync label cache — strip removed labels so the filter doesn't show stale results
                if removed_labels:
                    current = db.get_tv_labels(rating_key)
                    updated = [l for l in current if l.lower() not in removed_labels]
                    db.update_tv_labels(rating_key, updated, library_id=req.library_id or "default")

            # Add tracking label if configured (opposite direction from the removal above —
            # see get_label_to_add()'s docstring)
            label_to_add = get_label_to_add()
            if label_to_add:
                try:
                    plex_add_label(rating_key, label_to_add)
                    logger.info("[BATCH] Added label '%s' to %s [%s]", label_to_add, rating_key, display_title)
                    current = db.get_tv_labels(rating_key)
                    if label_to_add.lower() not in [l.lower() for l in current]:
                        db.update_tv_labels(rating_key, current + [label_to_add], library_id=req.library_id or "default")
                except Exception as label_err:
                    logger.warning("[BATCH] Label add failed for %s [%s]: %s", rating_key, display_title, label_err)

            # Record history
            try:
                db.record_poster_history(
                    rating_key=rating_key,
                    library_id=str(req.library_id or ""),
                    title=display_title,
                    year=year,
                    template_id=template_id,
                    preset_id=preset_id,
                    action="sent_to_plex",
                    save_path=str(save_path) if save_path else None,
                    source=source,
                    poster_fallback_used=poster_fallback_used,
                    poster_fallback_template=poster_fallback_template,
                    poster_fallback_preset=poster_fallback_preset,
                    logo_fallback_used=logo_fallback_used,
                    logo_fallback_template=logo_fallback_template,
                    logo_fallback_preset=logo_fallback_preset,
                    poster_data=payload,  # Save thumbnail for history preview
                )
            except Exception:
                pass

            _record_overlay_send(
                "plex-1", rating_key, req, template_id, render_options,
                poster_url, logo_url, media_type="tv", tmdb_id=tmdb_id,
                title=title, year=year, season_index=season_index,
            )

        except Exception as upload_err:
            logger.error("[BATCH] Plex upload failed for %s: %s", display_title, upload_err)
            if not any(e.get("server_id") == "plex-1" and (e.get("poster") or {}).get("outcome") == "sent"
                       for e in server_report):
                batch_runs.add_report(server_report, "plex-1", ("failed", str(upload_err)))
            # The season/series caller records this as the sub-result's error; keep
            # what each server got with it.
            try:
                upload_err.batch_servers = server_report
            except Exception:
                pass
            raise

    try:
        if is_tv:
            db.update_tv_logo_url(rating_key, logo_url_for_cache)
        else:
            db.update_movie_logo_url(rating_key, logo_url_for_cache)
    except Exception as logo_cache_err:
        logger.debug("[BATCH] Failed to cache logo_url for %s [%s]: %s", rating_key, display_title, logo_cache_err)

    logger.info("[BATCH] '%s' done in %.1fs (rating_key=%s)", display_title, time.time() - _render_start, rating_key)

    result = {
        "rating_key": rating_key,
        "poster_used": poster_url,
        "logo_used": logo_url,
        "status": "ok",
        "poster_fallback": poster_fallback_used,
        "logo_fallback": logo_fallback_used,
        "needs_retry": needs_retry,
        "retry_reason": (
            "no_logo_and_poster_fallback" if (logo_was_expected and logo_url is None and poster_fallback_used)
            else "no_logo" if (logo_was_expected and logo_url is None)
            else "poster_fallback" if poster_fallback_used
            else "logo_fallback" if logo_fallback_used
            else None
        ),
    }
    # See the matching movie-path comment in _process_single_movie() -- read by
    # the batch aggregator to build the final run summary's "Also synced to"
    # notification field.
    result["synced_server_ids"] = [s["server_id"] for s in synced]
    result["servers"] = server_report
    # MediUX creator ranking (Quirk #250): decided on the series poster only.
    result.update(mediux_ranking.result_fields(
        series_poster if season_index is None else None,
        (not skip_send_not_ideal) and ((req.send_to_plex and is_plex_item) or bool(synced))))
    if season_title:
        result["season"] = season_title
    # Needed by webhooks.py's cross-server sync (Phase 6c season-level follow-up)
    # to know which season (if any) this specific sub-result is for, so it can
    # resolve/sync the right item on a linked non-Plex server -- None here means
    # "this is the series-level result", matching every other season_index
    # convention already used throughout this codebase (0 = Specials).
    if season_index is not None:
        result["season_index"] = season_index
    if save_path:
        result["save_path"] = str(save_path)
    # Include poster bytes for single-item notifications (webhook, auto_generate)
    if source in ("webhook", "auto_generate") and (req.send_to_plex or do_multiserver_send) and payload:
        result["poster_data"] = payload

    return result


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
        batch_runs.finish_run(run_id, "interrupted", [], is_tv_batch)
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
                if result.get("status") == "ok":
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
                    # (Quirk #250). Only an ok result queues; errors are left alone.
                    if result.get("status") == "ok" and retry_queue.batch_updates_queue(req):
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


@router.post("/batch-movies")
def api_batch_movies(req: MovieBatchRequest):
    """
    Batch process multiple movies with the same template and preset.
    This endpoint is specifically for movies only.
    """
    logger.info("[BATCH MOVIES] Processing %d movies", len(req.rating_keys))
    return _execute_batch(req, is_tv_batch=False)


@router.post("/batch-tv-shows")
def api_batch_tv_shows(req: TVShowBatchRequest):
    """
    Batch process multiple TV shows with the same template and preset.
    This endpoint handles TV shows and their seasons.
    """
    logger.info("[BATCH TV SHOWS] Processing %d TV shows", len(req.rating_keys))
    return _execute_batch(req, is_tv_batch=True)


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
    return _execute_batch(req, is_tv_batch=is_tv_batch)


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
            logger.error(f"[{source.upper()}] Preset {preset_id} not found for template {template_id}")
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
            logger.error(f"[{source.upper()}] Preset {preset_id} not found for template {template_id}")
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
