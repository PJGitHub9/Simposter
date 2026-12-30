"""Per-movie batch processing: _process_single_movie and its cached-bytes resend.
Split out of batch.py; batch.py re-exports these names."""
from ..schemas import BatchRequest, MovieBatchRequest
from ..config import settings, plex_remove_label, plex_add_label, get_label_to_add, logger, get_movie_tmdb_id, get_movie_folder_name, save_render_cache_by_tmdb, load_render_cache_by_tmdb, load_render_cache_info_by_tmdb, get_reuse_cached_poster_days
import time
from ..tmdb_client import get_images_for_movie, get_movie_details
from ..rendering import render_with_overlay_cache, fetch_logo_for_upload
from ..tmdb_render import (
    AssetChoice, NoPosterAvailableError, PresetContext, select_movie_assets,
)
from .movies import fetch_and_cache_poster
from .tv_shows import plex_session
from .save import embed_library_metadata
from ..save_paths import SaveContext, resolve_save_path, resolve_library_label, save_or_cache_render, save_to_asset_folder_on_send_enabled
from PIL import PngImagePlugin
from .. import database as db
from .. import mediux_ranking, batch_runs
from typing import Optional, List, Dict, Union
from .batch_shared import _after_synced_logos, _cached_render_info, _is_batch_cancel_requested, _log_reuse_retry, _per_server_poster, _record_overlay_send, _report_logo, _report_unreported, _requested_servers, _retry_reason, _server_type_label, _update_batch_status, reused_poster_retry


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


def _server_art_choice(rating_key: str, why: str, title_hint: str, template_id: str,
                       preset_id: Optional[str], base_options: dict) -> AssetChoice:
    """v2.1.15: the poster to draw on when there's no TMDb art (no TMDb id, or
    no TMDb key): the media server's own poster, as the preview uses. Never a
    poster Simposter sent with overlays (they would be drawn twice): then the
    clean copy, or the art Simposter last drew on (overlay_only.resolve_base()).
    No logo is added: the server's poster already shows the title. Designs
    that build the poster from TMDb art (a textless poster with a logo, a
    backdrop, TMDb details in text) get the server's poster as it is, with the
    preset's overlays and effects on it."""
    from .. import overlay_only
    from ..rendering import store_render_source
    server_id = db.get_server_id_for_rating_key(rating_key) or "plex-1"
    base, base_from = overlay_only.resolve_base(server_id, rating_key, None, is_tv=False)
    if base is None:
        raise Exception(f"{why}, and the media server's poster can't be used ({base_from})")
    url = store_render_source(base)
    logger.info("[BATCH] %s: %s, so using %s instead of TMDb art", title_hint, why, base_from)
    return AssetChoice(
        poster={"url": url, "source": "media_server"}, poster_url=url, logo_url=None,
        template_id=template_id, preset_id=preset_id, options=dict(base_options), logo_mode="none",
        poster_fallback_action=None, poster_fallback_template=None, poster_fallback_preset=None,
        logo_fallback_used=False, logo_fallback_template=None, logo_fallback_preset=None, skip_status=None,
    )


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

        # The TMDb id: the one cached by the last scan (Quirk #90/#97/#120: no
        # live Plex fetch for a non-Plex item, and none for a Plex item that
        # already has one), else a live lookup.
        # v2.1.15: with nothing cached (a movie scanned before its server had
        # identified it), the item's own server is asked again, and an IMDb-only
        # match is looked up on TMDb (backend/item_ids.py).
        from ..item_ids import resolve_movie_tmdb_id
        from .. import tmdb_client as _tmdb_client
        tmdb_id = resolve_movie_tmdb_id(rating_key, "[BATCH]")
        # v2.1.15: with no TMDb id, or no TMDb key, draw on the media server's
        # own poster (as the preview does) instead of failing the title.
        server_art_why = None
        if not tmdb_id:
            from ..item_ids import why_no_tmdb_id
            server_art_why = why_no_tmdb_id(rating_key)
        elif not _tmdb_client.has_key():
            server_art_why = "no TMDb key set"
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
        if tmdb_id and source in ("webhook", "auto_generate") and req.send_to_plex and not getattr(req, "send_only_if_ideal", False):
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

        if server_art_why:
            choice = _server_art_choice(rating_key, server_art_why, title_hint, template_id, preset_id, base_options)
            _cached_title, _cached_year = db.get_title_for_rating_key(rating_key)
            movie_details = {"title": _cached_title or title_hint, "year": _cached_year}
        else:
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
                # "Leave the current poster": tried again like the other fallbacks.
                "needs_retry": True,
                "retry_reason": db.RETRY_REASON_NO_POSTER if choice.skip_status == "skipped_no_poster" else "no_logo",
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
                    server_id=item_source_server_id or "plex-1",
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
        # The title's stored logo is the one on its server: only a logo actually
        # uploaded this run changes it, not the one drawn on the poster (v2.2.0-beta.12).
        logo_url_for_cache = None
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
                               "held back until the render meets the design")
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
            if logo_url_for_cache:
                db.update_movie_logo_url(rating_key, logo_url_for_cache)
        except Exception as logo_cache_err:
            logger.debug("[BATCH] Failed to cache logo_url for %s [%s]: %s", rating_key, title_hint, logo_cache_err)

        batch_runs.record_upload_failures(server_report, rating_key, req.library_id, movie_details.get("title") or title_hint,
                                          movie_details.get("year"), template_id, preset_id, source)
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
        logger.info("[BATCH] No poster art yet for %s (%s)", display_title, rating_key)
        return {
            "rating_key": rating_key,
            "title": display_title if display_title != rating_key else "",
            "status": "no_poster_available",
            "poster_fallback": False,
            "logo_fallback": False,
            # Read by retry_queue.apply_result(): without these the title was never
            # queued, so the "will retry" above never happened (v2.1.4).
            "needs_retry": True,
            "retry_reason": db.RETRY_REASON_NO_POSTER,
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
                server_id=db.get_server_id_for_rating_key(rating_key) or "plex-1",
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
