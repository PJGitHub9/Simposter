"""Render, save and send one poster (a movie, a TV series or one season) for a
batch or webhook run: _render_and_save_poster and its cached-bytes resend for TV.
Split out of batch.py; batch.py re-exports these names."""
from ..schemas import BatchRequest, MovieBatchRequest, TVShowBatchRequest
from ..config import settings, plex_remove_label, plex_add_label, get_label_to_add, logger, get_media_folder_name, save_render_cache_by_tmdb, load_render_cache_by_tmdb, load_render_cache_info_by_tmdb, get_reuse_cached_poster_days
import time
from ..rendering import render_with_overlay_cache, fetch_logo_for_upload
from .tv_shows import plex_session
from .save import embed_library_metadata
from ..save_paths import SaveContext, resolve_save_path, resolve_library_label, save_or_cache_render, save_to_asset_folder_on_send_enabled
from PIL import PngImagePlugin
from .. import database as db
from .. import mediux_ranking, batch_runs
from typing import Optional, List, Dict, Union
from .batch_shared import _after_synced_logos, _cached_render_info, _log_reuse_retry, _per_server_poster, _record_overlay_send, _report_logo, _report_unreported, _requested_servers, _retry_reason, _server_type_label, _update_batch_status, reused_poster_retry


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
                    server_id=item_server_id or "plex-1",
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
    # The title's stored logo is the one on its server: only a logo actually
    # uploaded this run changes it, not the one drawn on the poster (v2.2.0-beta.12).
    logo_url_for_cache = None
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
                           "held back until the render meets the design")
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
        if not logo_url_for_cache:
            pass
        elif is_tv:
            db.update_tv_logo_url(rating_key, logo_url_for_cache)
        else:
            db.update_movie_logo_url(rating_key, logo_url_for_cache)
    except Exception as logo_cache_err:
        logger.debug("[BATCH] Failed to cache logo_url for %s [%s]: %s", rating_key, display_title, logo_cache_err)

    batch_runs.record_upload_failures(server_report, rating_key, req.library_id, display_title, year,
                                      template_id, preset_id, source)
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
