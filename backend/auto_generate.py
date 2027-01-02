"""
Automatic poster generation for new content detected during library scans.
"""
import logging
from typing import List, Dict, Any, Optional
from . import database as db
from . import retry_queue
from . import auto_extras
from . import kept
from .api.batch import process_single_movie_poster, process_single_tv_show_poster
from .api.webhooks import _get_item_labels, _get_default_remove_labels, _webhook_cooldowns, _webhook_cooldown_lock, WEBHOOK_COOLDOWN_SECONDS
from .api.notifications import send_apprise_notification, send_discord_notification
from .config import settings, plex_session, plex_headers, load_render_cache, plex_remove_label, plex_add_label, get_label_to_add

# Use the shared logger so logs appear in the main log
logger = logging.getLogger("simposter")


def _recently_handled_by_webhook(rating_key: str, tmdb_id: Optional[Any] = None, tvdb_id: Optional[Any] = None) -> bool:
    """Return True if a webhook processed this item within the cooldown window.

    Cooldown keys are colon-separated (webhooks.py): Radarr keys on the TMDb
    id (`radarr:{tmdb_id}:{template}:{preset}`), Sonarr on the TVDB id
    (`sonarr:{tvdb_id}:...`), Tautulli on the rating key
    (`tautulli:{movie|tv}:{rating_key}:...`). Each id is compared EXACTLY
    against its own segment. The old version looked Radarr/Sonarr keys up by
    rating key (so it never matched a real webhook) and then fell back to a
    substring check (`rating_key in key`), which could match an unrelated
    item -- rating key "58" matched "radarr:5825:..." -- the same class of
    bug as CLAUDE.md Quirk #25.
    """
    import time as _time
    rk = str(rating_key) if rating_key else None
    tmdb = str(tmdb_id) if tmdb_id else None
    tvdb = str(tvdb_id) if tvdb_id else None
    now = _time.time()
    with _webhook_cooldown_lock:
        for key, last in _webhook_cooldowns.items():
            if not last or (now - last) >= WEBHOOK_COOLDOWN_SECONDS:
                continue
            parts = str(key).split(":")
            kind = parts[0] if parts else ""
            if kind == "radarr" and tmdb and len(parts) > 1 and parts[1] == tmdb:
                return True
            if kind == "sonarr" and tvdb and len(parts) > 1 and parts[1] == tvdb:
                return True
            if kind == "tautulli" and rk and len(parts) > 2 and parts[2] == rk:
                return True
    return False


def _rule_preset(rating_key: str, library_id: str, is_tv: bool, template_id: str, preset_id: str):
    """A "Simposter design" rule's preset for this title (v1.9.89), else the
    library's own (template_id, preset_id)."""
    try:
        from . import design_preset
        found = design_preset.for_title("plex-1", rating_key, library_id, is_tv)
        if found and found.get("source") == "rule":
            logger.info("[AUTO_GEN] %s: using the rule's design %s", rating_key, found["preset_id"])
            return found["template_id"], found["preset_id"]
    except Exception as e:
        logger.debug("[AUTO_GEN] Rule design lookup failed for %s: %s", rating_key, e)
    return template_id, preset_id


def _poster_mode_gate(rating_key: str, library_id: str, is_tv: bool, template_id: str,
                      preset_id: Optional[str], auto_send: bool) -> Optional[str]:
    """Poster mode for a new Plex item. None: full, render as usual.
    "leave_alone": skip it. Overlay-only: overlays applied to this title's
    copies in its library group (a show: its show and season posters), and
    the outcome "ok"/"skipped"/"error" is returned."""
    from . import poster_mode
    mode = poster_mode.gate("plex-1", rating_key, library_id, is_tv, fresh_tags=True, targeted=True)
    if mode == "full":
        return None
    from . import piece_plan
    if auto_send and mode in ("leave_alone", "overlay_only"):
        # v1.9.104: a rule that turns on backdrop / thumb art / title cards for
        # a title that keeps its server poster.
        ov = piece_plan.extras("plex-1", rating_key, library_id, is_tv)
        if any(ov[k] is True for k in ("backdrop", "thumb", "cards")):
            from . import auto_extras
            auto_extras.send_after("plex-1", rating_key, library_id, is_tv, template_id, preset_id, "auto_generate")
    if mode == "leave_alone":
        from . import auto_extras
        auto_extras.send_for_boxset_title("plex-1", rating_key, library_id, is_tv, template_id, preset_id,
                                          auto_send, "auto_generate")
        if is_tv:  # v1.9.104: season posters drawn apart from the show poster
            piece_plan.draw_seasons_for_server_poster(mode, "plex-1", rating_key, library_id, auto_send, "auto_generate")
        return "leave_alone"
    if not auto_send:
        logger.info("[AUTO_GEN] %s is overlay-only and sending is off; nothing sent", rating_key)
        return "skipped"
    from . import overlay_only
    seasons = bool(is_tv and piece_plan.overlay_seasons("plex-1", rating_key, library_id))
    res = overlay_only.apply_for_title("plex-1", rating_key, library_id, is_tv, template_id, preset_id,
                                       "auto_generate", include_series=True, include_seasons=seasons)
    if is_tv:
        piece_plan.draw_seasons_for_server_poster(mode, "plex-1", rating_key, library_id, auto_send, "auto_generate")
    return res["status"]


def _keep_poster(rating_key: str, library_id: str, is_tv: bool, template_id: str,
                 preset_id: Optional[str], auto_send: bool) -> None:
    """A title with "Keep mine" the scan found as new (it got a new id): its
    season posters, title cards and art still go out, its poster doesn't."""
    from . import auto_extras
    from .api.webhooks import _process_webhook_poster_generation
    _process_webhook_poster_generation(rating_key, template_id, preset_id, auto_send, [], library_id, is_tv=is_tv,
                                       include_seasons=is_tv, source="auto_generate", mode_checked=True)
    if auto_send:
        auto_extras.send_after("plex-1", rating_key, library_id, is_tv, template_id, preset_id, "auto_generate")


def process_new_content_for_library(
    library_id: str,
    new_movies: List[Dict[str, Any]],
    new_tv_shows: List[Dict[str, Any]],
    auto_send: bool = True
) -> Dict[str, Any]:
    """
    Process new movies and TV shows for automatic poster generation.

    Args:
        library_id: The library ID to check automation settings for
        new_movies: List of new movie objects with keys: rating_key, title, year
        new_tv_shows: List of new TV show objects with keys: rating_key, title, year
        auto_send: Whether to automatically send generated posters to Plex

    Returns:
        Dictionary with success/failure counts
    """
    results = {
        "movies_processed": 0,
        "movies_succeeded": 0,
        "movies_failed": 0,
        "movies_skipped": 0,
        "tv_shows_processed": 0,
        "tv_shows_succeeded": 0,
        "tv_shows_failed": 0,
        "tv_shows_skipped": 0,
    }

    # Get UI settings to check library automation config
    try:
        ui_settings = db.get_ui_settings()
        if not ui_settings:
            logger.debug("[AUTO_GEN] No UI settings found, skipping auto-generation")
            return results

        plex_settings = ui_settings.get("plex", {})
        send_logos = bool(plex_settings.get("sendLogosToPlex", False))
        logger.info("[AUTO_GEN] sendLogosToPlex=%s", send_logos)

        retry_settings = ui_settings.get("automation", {})
        retry_enabled = bool(retry_settings.get("retryUntilTemplateMet", False))

        # Get automation settings for this library
        automation_config = ui_settings.get("automation", {})
        auto_labels = automation_config.get("webhookAutoLabels", "Simposter").split(",")
        auto_labels = [label.strip() for label in auto_labels if label.strip()]

        # Process movies
        if new_movies:
            library_mappings = plex_settings.get("libraryMappings", [])
            library_config = next((lib for lib in library_mappings if str(lib.get("id", "")) == str(library_id)), None)

            if library_config and library_config.get("autoGenerateEnabled"):
                template_id = library_config.get("autoGenerateTemplateId")
                preset_id = library_config.get("autoGeneratePresetId")

                if template_id and preset_id:
                    logger.info(f"[AUTO_GEN] Processing {len(new_movies)} new movies for library {library_id} with {template_id}:{preset_id}")
                    from .overlay_engine import prefetch_ratings_for_render
                    prefetch_ratings_for_render(template_id, preset_id,
                                                [m.get("rating_key") or m.get("key") for m in new_movies], False)

                    _lib_preset = (template_id, preset_id)
                    for movie in new_movies:
                        template_id, preset_id = _lib_preset
                        results["movies_processed"] += 1
                        try:
                            rating_key = movie.get("rating_key") or movie.get("key")
                            title = movie.get("title")
                            year = movie.get("year")

                            _mode = _poster_mode_gate(rating_key, library_id, False, template_id, preset_id, auto_send)
                            if _mode == "leave_alone":
                                results["movies_skipped"] += 1
                                continue
                            if _mode is not None:  # overlay_only, handled
                                results[{"ok": "movies_succeeded", "error": "movies_failed"}.get(_mode, "movies_skipped")] += 1
                                continue
                            template_id, preset_id = _rule_preset(rating_key, library_id, False, template_id, preset_id)

                            if kept.for_item("plex-1", rating_key, library_id, False):
                                _keep_poster(rating_key, library_id, False, template_id, preset_id, auto_send)
                                results["movies_skipped"] += 1
                                continue
                            # This library's "Send the poster" off (v1.9.80): only its backdrop / thumb art.
                            if not auto_extras.poster_on("plex-1", library_id, False):
                                logger.info(f"[AUTO_GEN] {title}: this library's poster sending is off; poster skipped")
                                if auto_send:
                                    auto_extras.send_after("plex-1", rating_key, library_id, False, template_id, preset_id, "auto_generate")
                                results["movies_skipped"] += 1
                                continue

                            logger.info(f"[AUTO_GEN] Generating poster for movie: {title} ({year}) [key={rating_key}]")

                            # Resend cached poster if setting requests it and one exists
                            if auto_send and ui_settings.get("automation", {}).get("existingContentMode") == "resend":
                                from .resend_policy import resend_check, saved_out_of_reach
                                cached = load_render_cache(rating_key)
                                _away = "" if cached else saved_out_of_reach(rating_key, template_id, preset_id)
                                if _away:
                                    logger.warning(f"[AUTO_GEN] Nothing sent for {title}: {_away}")
                                    results["movies_skipped"] += 1
                                    continue
                                if cached:
                                    _ok, _why = resend_check(rating_key, template_id, preset_id)
                                    if not _ok:
                                        logger.info(f"[AUTO_GEN] Not resending the saved poster for {title}: {_why}; rendering fresh")
                                        cached = None
                                if cached:
                                    try:
                                        plex_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
                                        plex_session.post(
                                            plex_url,
                                            headers={**plex_headers(), "Content-Type": "image/jpeg"},
                                            data=cached,
                                            timeout=20,
                                        ).raise_for_status()
                                        results["movies_succeeded"] += 1
                                        logger.info(f"[AUTO_GEN] Resent cached poster for {title} (existingContentMode=resend)")
                                        db.record_poster_history(
                                            rating_key=rating_key,
                                            library_id=str(library_id or ""),
                                            title=title,
                                            year=year,
                                            template_id=template_id,
                                            preset_id=preset_id,
                                            action="resent_to_plex",
                                            source="auto_generate",
                                            poster_data=cached,
                                        )
                                        # Remove configured labels after resend
                                        try:
                                            _rm_labels = list(auto_labels)
                                            lib_default_labels = _get_default_remove_labels(library_id)
                                            if lib_default_labels:
                                                _rm_labels = list({*_rm_labels, *lib_default_labels})
                                            if _rm_labels:
                                                logger.info(f"[AUTO_GEN] Removing labels {_rm_labels} from {rating_key} (resend)")
                                                _removed = []
                                                for _lbl in _rm_labels:
                                                    plex_remove_label(rating_key, _lbl)
                                                    logger.info(f"[AUTO_GEN] Removed label '{_lbl}' from {rating_key}")
                                                    _removed.append(_lbl.lower())
                                                if _removed:
                                                    _cur = db.get_movie_labels(rating_key)
                                                    db.update_movie_labels(rating_key, [l for l in _cur if l.lower() not in _removed])
                                        except Exception as _lbl_err:
                                            logger.warning(f"[AUTO_GEN] Label removal after resend failed for {title}: {_lbl_err}")
                                        # Add tracking label if configured (opposite direction
                                        # from the removal above — see get_label_to_add()'s docstring)
                                        try:
                                            _label_to_add = get_label_to_add()
                                            if _label_to_add:
                                                plex_add_label(rating_key, _label_to_add, content_type="1")
                                                logger.info(f"[AUTO_GEN] Added label '{_label_to_add}' to {rating_key} (resend)")
                                                _cur = db.get_movie_labels(rating_key)
                                                if _label_to_add.lower() not in [l.lower() for l in _cur]:
                                                    db.update_movie_labels(rating_key, _cur + [_label_to_add])
                                        except Exception as _lbl_err:
                                            logger.warning(f"[AUTO_GEN] Label add after resend failed for {title}: {_lbl_err}")
                                    except Exception as resend_err:
                                        logger.warning(f"[AUTO_GEN] Cache resend failed for {title}: {resend_err} — falling through to generation")
                                    else:
                                        auto_extras.send_after("plex-1", rating_key, library_id, False, template_id, preset_id, "auto_generate")
                                        continue

                            # Merge global auto_labels with per-library default labels to remove
                            remove_labels = list(auto_labels)
                            if auto_send:
                                lib_default_labels = _get_default_remove_labels(library_id)
                                if lib_default_labels:
                                    remove_labels = list({*remove_labels, *lib_default_labels})

                            # Use the batch processing logic which includes fallback handling
                            result = process_single_movie_poster(
                                rating_key=rating_key,
                                template_id=template_id,
                                preset_id=preset_id,
                                send_to_plex=auto_send,
                                library_id=library_id,
                                labels=remove_labels if auto_send else [],
                                source='auto_generate',
                                send_logos_to_plex=send_logos if auto_send else False,
                            )

                            if result.get("status") == "ok":
                                results["movies_succeeded"] += 1
                                if auto_send:
                                    auto_extras.send_after("plex-1", rating_key, library_id, False, template_id, preset_id, "auto_generate")
                                logger.info(f"[AUTO_GEN] Successfully generated poster for {title}")
                                # Enqueue for retry if ideal template conditions weren't met
                                if retry_enabled:
                                    # Ordinary retry reason + MediUX creator wait (Quirk #250).
                                    try:
                                        retry_queue.apply_result(
                                            result, media_type="movie", rating_key=rating_key,
                                            library_id=library_id, template_id=template_id,
                                            preset_id=preset_id, title=title, log_tag="[AUTO_GEN]")
                                    except Exception as queue_err:
                                        logger.debug("[AUTO_GEN] Failed to update the retry queue for %s: %s", title, queue_err)
                                # Send per-item notification with poster preview
                                _notif_kwargs = dict(
                                    title=title or result.get("title", "Unknown"),
                                    year=year,
                                    template_id=template_id,
                                    preset_id=preset_id,
                                    library_id=library_id,
                                    source="auto_generate",
                                    action="sent_to_plex" if auto_send else "saved",
                                    reason="New in your library (found by a scan)",
                                )
                                try:
                                    send_discord_notification(**_notif_kwargs, poster_data=result.get("poster_data"))
                                except Exception as notif_err:
                                    logger.debug(f"[AUTO_GEN] Discord notification failed: {notif_err}")
                                try:
                                    send_apprise_notification(**_notif_kwargs, poster_data=result.get("poster_data"))
                                except Exception as notif_err:
                                    logger.debug(f"[AUTO_GEN] Apprise notification failed: {notif_err}")
                            elif retry_queue.nothing_to_draw(result):
                                # No poster art yet: not a failure, queued for the retry job (v2.1.4).
                                results["movies_skipped"] += 1
                                retry_queue.queue_no_poster(
                                    result, enabled=retry_enabled, media_type="movie", rating_key=rating_key,
                                    library_id=library_id, template_id=template_id, preset_id=preset_id,
                                    title=title, log_tag="[AUTO_GEN]")
                            else:
                                results["movies_failed"] += 1
                                logger.warning(f"[AUTO_GEN] Failed to generate poster for {title}")

                        except Exception as e:
                            results["movies_failed"] += 1
                            logger.error(f"[AUTO_GEN] Error generating poster for movie {movie.get('title')}: {e}")
                else:
                    logger.debug(f"[AUTO_GEN] Library {library_id} has auto-generation enabled but no template/preset configured")
            else:
                logger.debug(f"[AUTO_GEN] Auto-generation not enabled for movie library {library_id}")

        # Process TV shows
        if new_tv_shows:
            tv_library_mappings = plex_settings.get("tvShowLibraryMappings", [])
            tv_library_config = next((lib for lib in tv_library_mappings if str(lib.get("id", "")) == str(library_id)), None)

            if tv_library_config and tv_library_config.get("autoGenerateEnabled"):
                template_id = tv_library_config.get("autoGenerateTemplateId")
                preset_id = tv_library_config.get("autoGeneratePresetId")

                if template_id and preset_id:
                    logger.info(f"[AUTO_GEN] Processing {len(new_tv_shows)} new TV shows for library {library_id} with {template_id}:{preset_id}")
                    from .overlay_engine import prefetch_ratings_for_render
                    prefetch_ratings_for_render(template_id, preset_id,
                                                [s.get("rating_key") or s.get("key") for s in new_tv_shows], True)

                    _lib_preset = (template_id, preset_id)
                    for show in new_tv_shows:
                        template_id, preset_id = _lib_preset
                        results["tv_shows_processed"] += 1
                        try:
                            rating_key = show.get("rating_key") or show.get("key")
                            title = show.get("title")
                            year = show.get("year")

                            _mode = _poster_mode_gate(rating_key, library_id, True, template_id, preset_id, auto_send)
                            if _mode == "leave_alone":
                                results["tv_shows_skipped"] += 1
                                continue
                            if _mode is not None:  # overlay_only, handled
                                results[{"ok": "tv_shows_succeeded", "error": "tv_shows_failed"}.get(_mode, "tv_shows_skipped")] += 1
                                continue
                            template_id, preset_id = _rule_preset(rating_key, library_id, True, template_id, preset_id)

                            if kept.for_item("plex-1", rating_key, library_id, True):
                                _keep_poster(rating_key, library_id, True, template_id, preset_id, auto_send)
                                results["tv_shows_skipped"] += 1
                                continue
                            # This library's "Send the poster" off (v1.9.80): only its backdrop / thumb art.
                            if not auto_extras.poster_on("plex-1", library_id, True):
                                logger.info(f"[AUTO_GEN] {title}: this library's poster sending is off; poster skipped")
                                if auto_send:
                                    auto_extras.send_after("plex-1", rating_key, library_id, True, template_id, preset_id, "auto_generate")
                                results["tv_shows_skipped"] += 1
                                continue

                            logger.info(f"[AUTO_GEN] Generating posters for TV show: {title} ({year}) [key={rating_key}]")

                            # Resend cached poster if setting requests it and one exists
                            if auto_send and ui_settings.get("automation", {}).get("existingContentMode") == "resend":
                                from .resend_policy import resend_check, saved_out_of_reach
                                cached = load_render_cache(rating_key)
                                _away = "" if cached else saved_out_of_reach(rating_key, template_id, preset_id)
                                if _away:
                                    logger.warning(f"[AUTO_GEN] Nothing sent for {title}: {_away}")
                                    results["tv_shows_skipped"] += 1
                                    continue
                                if cached:
                                    _ok, _why = resend_check(rating_key, template_id, preset_id)
                                    if not _ok:
                                        logger.info(f"[AUTO_GEN] Not resending the saved poster for {title}: {_why}; rendering fresh")
                                        cached = None
                                if cached:
                                    try:
                                        plex_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
                                        plex_session.post(
                                            plex_url,
                                            headers={**plex_headers(), "Content-Type": "image/jpeg"},
                                            data=cached,
                                            timeout=20,
                                        ).raise_for_status()
                                        results["tv_shows_succeeded"] += 1
                                        logger.info(f"[AUTO_GEN] Resent cached poster for {title} (existingContentMode=resend)")
                                        db.record_poster_history(
                                            rating_key=rating_key,
                                            library_id=str(library_id or ""),
                                            title=title,
                                            year=year,
                                            template_id=template_id,
                                            preset_id=preset_id,
                                            action="resent_to_plex",
                                            source="auto_generate",
                                            poster_data=cached,
                                        )
                                        # Remove configured labels after resend
                                        try:
                                            _rm_labels = list(auto_labels)
                                            lib_default_labels = _get_default_remove_labels(library_id)
                                            if lib_default_labels:
                                                _rm_labels = list({*_rm_labels, *lib_default_labels})
                                            if _rm_labels:
                                                logger.info(f"[AUTO_GEN] Removing labels {_rm_labels} from {rating_key} (resend)")
                                                _removed = []
                                                for _lbl in _rm_labels:
                                                    plex_remove_label(rating_key, _lbl)
                                                    logger.info(f"[AUTO_GEN] Removed label '{_lbl}' from {rating_key}")
                                                    _removed.append(_lbl.lower())
                                                if _removed:
                                                    _cur = db.get_tv_labels(rating_key)
                                                    db.update_tv_labels(rating_key, [l for l in _cur if l.lower() not in _removed], library_id=library_id)
                                        except Exception as _lbl_err:
                                            logger.warning(f"[AUTO_GEN] Label removal after resend failed for {title}: {_lbl_err}")
                                        # Add tracking label if configured (opposite direction
                                        # from the removal above — see get_label_to_add()'s docstring)
                                        try:
                                            _label_to_add = get_label_to_add()
                                            if _label_to_add:
                                                plex_add_label(rating_key, _label_to_add)
                                                logger.info(f"[AUTO_GEN] Added label '{_label_to_add}' to {rating_key} (resend)")
                                                _cur = db.get_tv_labels(rating_key)
                                                if _label_to_add.lower() not in [l.lower() for l in _cur]:
                                                    db.update_tv_labels(rating_key, _cur + [_label_to_add], library_id=library_id)
                                        except Exception as _lbl_err:
                                            logger.warning(f"[AUTO_GEN] Label add after resend failed for {title}: {_lbl_err}")
                                    except Exception as resend_err:
                                        logger.warning(f"[AUTO_GEN] Cache resend failed for {title}: {resend_err} — falling through to generation")
                                    else:
                                        auto_extras.send_after("plex-1", rating_key, library_id, True, template_id, preset_id, "auto_generate")
                                        continue

                            # Merge global auto_labels with per-library default labels to remove
                            remove_labels = list(auto_labels)
                            if auto_send:
                                lib_default_labels = _get_default_remove_labels(library_id)
                                if lib_default_labels:
                                    remove_labels = list({*remove_labels, *lib_default_labels})

                            # Use the batch processing logic which includes fallback handling
                            # Season posters go along unless the library keeps the server's
                            # or draws them with their own design (then in their own pass below).
                            from . import piece_plan
                            _season = piece_plan.season("plex-1", rating_key, library_id, True)
                            _own_seasons = _season["source"] == "design" and \
                                (_season["template_id"], _season["preset_id"]) != (template_id, preset_id)
                            result = process_single_tv_show_poster(
                                rating_key=rating_key,
                                template_id=template_id,
                                preset_id=preset_id,
                                send_to_plex=auto_send,
                                library_id=library_id,
                                labels=remove_labels if auto_send else [],
                                include_seasons=_season["source"] != "server" and not _own_seasons,
                                source='auto_generate',
                                send_logos_to_plex=send_logos if auto_send else False
                            )

                            if _own_seasons:
                                from .api.webhooks import _process_webhook_poster_generation
                                _process_webhook_poster_generation(
                                    rating_key, _season["template_id"], _season["preset_id"], auto_send, auto_labels,
                                    library_id, is_tv=True, include_seasons=True, source="auto_generate",
                                    mode_checked=True, include_series=False, seasons_done=True)

                            if result.get("status") == "ok":
                                results["tv_shows_succeeded"] += 1
                                if auto_send:
                                    auto_extras.send_after("plex-1", rating_key, library_id, True, template_id, preset_id, "auto_generate")
                                logger.info(f"[AUTO_GEN] Successfully generated posters for {title}")
                                # Enqueue for retry if ideal template conditions weren't met
                                if retry_enabled:
                                    # Ordinary retry reason + MediUX creator wait (Quirk #250).
                                    try:
                                        retry_queue.apply_result(
                                            result, media_type="tv", rating_key=rating_key,
                                            library_id=library_id, template_id=template_id,
                                            preset_id=preset_id, title=title, log_tag="[AUTO_GEN]")
                                    except Exception as queue_err:
                                        logger.debug("[AUTO_GEN] Failed to update the retry queue for %s: %s", title, queue_err)
                                # Send per-item notification with poster preview
                                _notif_kwargs = dict(
                                    title=title or result.get("title", "Unknown"),
                                    year=year,
                                    template_id=template_id,
                                    preset_id=preset_id,
                                    library_id=library_id,
                                    source="auto_generate",
                                    action="sent_to_plex" if auto_send else "saved",
                                    reason="New in your library (found by a scan)",
                                )
                                try:
                                    send_discord_notification(**_notif_kwargs, poster_data=result.get("poster_data"))
                                except Exception as notif_err:
                                    logger.debug(f"[AUTO_GEN] Discord notification failed: {notif_err}")
                                try:
                                    send_apprise_notification(**_notif_kwargs, poster_data=result.get("poster_data"))
                                except Exception as notif_err:
                                    logger.debug(f"[AUTO_GEN] Apprise notification failed: {notif_err}")
                            elif retry_queue.nothing_to_draw(result):
                                # No poster art yet: not a failure, queued for the retry job (v2.1.4).
                                results["tv_shows_skipped"] += 1
                                retry_queue.queue_no_poster(
                                    result, enabled=retry_enabled, media_type="tv", rating_key=rating_key,
                                    library_id=library_id, template_id=template_id, preset_id=preset_id,
                                    title=title, log_tag="[AUTO_GEN]")
                            else:
                                results["tv_shows_failed"] += 1
                                logger.warning(f"[AUTO_GEN] Failed to generate posters for {title}")

                        except Exception as e:
                            results["tv_shows_failed"] += 1
                            logger.error(f"[AUTO_GEN] Error generating posters for TV show {show.get('title')}: {e}")
                else:
                    logger.debug(f"[AUTO_GEN] Library {library_id} has auto-generation enabled but no template/preset configured")
            else:
                logger.debug(f"[AUTO_GEN] Auto-generation not enabled for TV library {library_id}")

    except Exception as e:
        logger.error(f"[AUTO_GEN] Error processing new content for library {library_id}: {e}", exc_info=True)

    return results


def _resolve_auto_generate_config(group: Dict[str, Any], media_type: str, ui_settings: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Where a Library Group's auto-generate settings live depends on whether
    it has a Plex member: a Plex-anchored group still keeps them on that Plex
    library's own plex.libraryMappings/tvShowLibraryMappings entry (what the
    Plex scan path above reads), a Plex-less group keeps them on the group
    itself (LibraryGroup.autoGenerate*). Returns {template_id, preset_id} when
    auto-generate is enabled and fully configured, else None."""
    plex_member = next((m for m in group.get("members") or [] if m.get("serverId") == "plex-1"), None)
    if plex_member:
        key = "libraryMappings" if media_type == "movie" else "tvShowLibraryMappings"
        mappings = (ui_settings.get("plex") or {}).get(key) or []
        cfg = next((m for m in mappings if str(m.get("id", "")) == str(plex_member.get("libraryId"))), None) or {}
    else:
        cfg = group
    if not cfg.get("autoGenerateEnabled"):
        return None
    template_id = cfg.get("autoGenerateTemplateId")
    preset_id = cfg.get("autoGeneratePresetId")
    if not (template_id and preset_id):
        return None
    return {"template_id": template_id, "preset_id": preset_id}


def _deliver_cached_plex_render(server_id: str, library_id: str, media_type: str, item: Dict[str, Any], cfg: Optional[Dict[str, Any]]) -> bool:
    """A new Jellyfin/Emby item that Plex also has: send it the poster Plex
    last received (the render cached by tmdb id at every successful send).

    Covers the webhook case where Radarr/Sonarr fired before this server had
    imported the file -- the webhook's own cross-server sync found nothing to
    upload to, and without this the item would never get the poster until a
    manual send or Media Mirror run. Returns True if anything was uploaded."""
    from .config import _render_cache_path_by_tmdb
    from .media_server import get_client, ImageType

    tmdb_id = item.get("tmdb_id")
    rating_key = item.get("rating_key")
    if not tmdb_id or not rating_key:
        return False
    # Never copy Plex's full poster onto a leave-alone or overlay-only title.
    from . import poster_mode
    if poster_mode.gate(server_id, rating_key, library_id, media_type == "tv",
                        tmdb_id=tmdb_id, tvdb_id=item.get("tvdb_id"), fresh_tags=True, targeted=True) != "full":
        return False
    cache_type = "tv-show" if media_type == "tv" else "movie"
    client = get_client(server_id)
    if client is None:
        return False

    targets = []  # (item_id, cache_path, season_index)
    series_path = _render_cache_path_by_tmdb(cache_type, tmdb_id)
    if series_path.exists():
        targets.append((rating_key, series_path, None))
    if media_type == "tv" and hasattr(client, "list_seasons"):
        try:
            for season in client.list_seasons(rating_key) or []:
                idx = season.get("index")
                if idx is None:
                    continue
                p = _render_cache_path_by_tmdb(cache_type, tmdb_id, int(idx))
                if p.exists() and season.get("key"):
                    targets.append((season["key"], p, int(idx)))
        except Exception as e:
            logger.debug("[AUTO_GEN] Couldn't list seasons for %s on %s: %s", item.get("title"), server_id, e)
    # A season (or show) this server already got, e.g. from the webhook that
    # reached it straight away (Silo counts any copy of a title as sent).
    already = [t for t in targets if db.poster_already_sent(server_id, t[0])]
    if already:
        targets = [t for t in targets if t not in already]
        logger.debug("[AUTO_GEN] %s: %d poster(s) already on %s, not sent again",
                     item.get("title"), len(already), server_id)
    if not targets:
        return False

    # A webhook that couldn't reach this server yet may still be waiting for
    # it: take it over, so this is recorded (and notified) as that webhook.
    pending = None
    try:
        from .api.webhooks import claim_pending_sync
        pending = claim_pending_sync(server_id, "tv" if media_type == "tv" else "movie", tmdb_id)
    except Exception:
        pending = None
    source = "webhook" if pending else "auto_generate"
    # A copy re-imported under a new id (e.g. after a Radarr upgrade) gets the
    # poster its old id already had: keep that send's source in History and
    # don't announce the same poster a second time.
    previous = None
    if not pending and item.get("reimported_from"):
        try:
            previous = db.get_last_poster_send(server_id, item["reimported_from"])
        except Exception:
            previous = None
        if previous and previous.get("source"):
            source = previous["source"]

    # Which template/preset this render came from: the webhook's, the group's
    # auto-generate config, else whatever Plex's copy was last sent with.
    if pending and pending.get("template_id"):
        preset_info = {"template_id": pending.get("template_id"), "preset_id": pending.get("preset_id")}
    elif previous and previous.get("template_id"):
        preset_info = {"template_id": previous.get("template_id"), "preset_id": previous.get("preset_id")}
    else:
        preset_info = cfg or db.get_last_plex_send_preset(media_type, tmdb_id) or {}

    sent = False
    notify_bytes = None
    for item_id, path, season_index in targets:
        try:
            data, ct = path.read_bytes(), "image/jpeg"
            # "Media server" overlay rule: render for this server when it differs from Plex's.
            from .overlay_refresh import render_for_server
            alt = render_for_server("plex-1", None, season_index, server_id, tmdb_id=tmdb_id, media_type=media_type)
            if alt:
                data, ct = alt
            client.upload_image(item_id, ImageType.POSTER, data, ct)
            sent = True
            from .overlay_refresh import track_synced_copy
            track_synced_copy("plex-1", None, season_index, server_id, item_id, tmdb_id=tmdb_id,
                              media_type=media_type, library_id=str(library_id))
            if season_index is None or notify_bytes is None:
                notify_bytes = data
            if season_index is None:
                # Refresh the grid's cached thumbnail for the movie/show itself.
                try:
                    from . import cache
                    if media_type == "tv":
                        from .api.tv_shows import _save_poster_cache, _poster_cache_url
                        saved = _save_poster_cache(item_id, data, "image/jpeg")
                        if saved:
                            cache.update_tv_poster(item_id, _poster_cache_url(item_id, saved), library_id=str(library_id))
                    else:
                        from .api.movies import _save_poster_cache, _poster_cache_url
                        saved = _save_poster_cache(item_id, data, "image/jpeg")
                        if saved:
                            cache.update_poster(item_id, _poster_cache_url(item_id, saved))
                except Exception:
                    pass
            try:
                history_title = item.get("title") or rating_key
                if season_index is not None:
                    history_title = f"{history_title} - " + ("Specials" if season_index == 0 else f"Season {season_index}")
                from . import hand_sent
                tpl, pre = hand_sent.made_with(media_type, tmdb_id, season_index,
                                               preset_info.get("template_id"), preset_info.get("preset_id"))
                db.record_poster_history(
                    rating_key=item_id,
                    library_id=str(library_id),
                    title=history_title,
                    year=item.get("year"),
                    template_id=tpl,
                    preset_id=pre,
                    action="sent_to_media_server",
                    source=source,
                    poster_data=data,
                    server_id=server_id,
                )
            except Exception:
                pass
            from .media_server import get_server_label
            logger.info("[AUTO_GEN] Sent %s%s's Plex poster to %s (%s)",
                        item.get("title"), f" season {season_index}" if season_index is not None else "",
                        get_server_label(server_id),
                        "re-imported there under a new item id" if item.get("reimported")
                        else "it wasn't on that server when the poster was made")
        except Exception as e:
            logger.warning("[AUTO_GEN] Failed to send cached poster for %s to %s: %s", item.get("title"), server_id, e)
    if sent and previous:
        logger.info("[AUTO_GEN] %s already had this poster before it was re-imported; no notification sent", item.get("title"))
    elif sent:
        notif_kwargs = dict(
            title=item.get("title") or rating_key,
            year=item.get("year"),
            template_id=preset_info.get("template_id") or "",
            preset_id=preset_info.get("preset_id") or "",
            library_id=str(library_id),
            source=source,
            action="sent_to_media_server",
            server_id=server_id,
        )
        try:
            send_discord_notification(**notif_kwargs, poster_data=notify_bytes)
        except Exception as e:
            logger.debug("[AUTO_GEN] Discord notification failed: %s", e)
        try:
            send_apprise_notification(**notif_kwargs, poster_data=notify_bytes)
        except Exception as e:
            logger.debug("[AUTO_GEN] Apprise notification failed: %s", e)
    return sent


def _overlay_seasons(server_id: str, item: Dict[str, Any], library_id: str) -> bool:
    from . import piece_plan
    return piece_plan.overlay_seasons(server_id, item["rating_key"], library_id,
                                      item.get("tmdb_id"), item.get("tvdb_id"))


def _draw_seasons(mode: str, server_id: str, library_id: str, item: Dict[str, Any]) -> None:
    """v1.9.104: a show left alone or given overlays still gets Simposter design
    season posters when its season choice says so (this server's copy only)."""
    from . import piece_plan
    piece_plan.draw_seasons_for_server_poster(mode, server_id, item["rating_key"], library_id, True,
                                              "auto_generate", item.get("tmdb_id"), item.get("tvdb_id"))


def _overlay_only_new_item(server_id: str, library_id: str, media_type: str, item: Dict[str, Any],
                           cfg: Optional[Dict[str, Any]], results: Dict[str, Any]) -> None:
    """A new Jellyfin/Emby item whose title is overlay-only: overlays on this
    copy only (each server's own scan handles its own copy). The preset comes
    from overlay_only.resolve_preset, as for the first draw; the waiting
    webhook's preset, else the group's auto-generate preset, is its last resort."""
    from . import overlay_only
    rating_key = item["rating_key"]
    title = item.get("title") or rating_key
    if db.poster_already_sent(server_id, rating_key):
        results["skipped"] += 1
        logger.info("[AUTO_GEN] Skipping %s on %s -- Simposter already sent it a poster", title, server_id)
        return
    source = "auto_generate"
    preset_info = None
    try:
        from .api.webhooks import claim_pending_sync
        pending = claim_pending_sync(server_id, "tv" if media_type == "tv" else "movie", item.get("tmdb_id"))
    except Exception:
        pending = None
    came_with = None
    if pending and pending.get("preset_id"):
        came_with, source = {"template_id": pending.get("template_id"), "preset_id": pending.get("preset_id")}, "webhook"
    elif cfg and cfg.get("preset_id"):
        came_with = cfg
    # v2.2.0: the same overlays as the first draw and drift (last drawn, the
    # rule's, last sent, the library's overlay preset), then the preset it came with.
    try:
        state = db.get_overlay_state(server_id, str(rating_key), None) or {}
    except Exception:
        state = {}
    preset_info = overlay_only.resolve_preset(state, "tv" if media_type == "tv" else "movie", item.get("tmdb_id"),
                                              server_id, library_id, str(rating_key), last_resort=came_with)
    if not preset_info or not preset_info.get("preset_id"):
        results["skipped"] += 1
        logger.info("[AUTO_GEN] %s on %s is overlay-only but no design is known for it; nothing sent", title, server_id)
        return
    res = overlay_only.apply_for_title(server_id, rating_key, library_id, media_type == "tv",
                                       preset_info.get("template_id") or "uniformlogo", preset_info["preset_id"],
                                       source, include_series=True,
                                       include_seasons=media_type == "tv" and _overlay_seasons(server_id, item, library_id),
                                       other_copies=False)
    if media_type == "tv" and cfg:
        _draw_seasons("overlay_only", server_id, library_id, item)
    if res["status"] == "ok":
        results["processed"] += 1
    elif res["status"] == "error":
        results["failed"] += 1
    else:
        results["skipped"] += 1


def process_new_media_server_content(
    server_id: str,
    library_id: str,
    media_type: str,
    new_items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Auto-generate posters for items a Jellyfin/Emby library scan just
    discovered -- the non-Plex counterpart of process_new_content_for_library().

    Before this, auto-generation only ever ran at the end of a PLEX scan, so a
    Jellyfin/Emby-only library got automatic posters solely from Radarr/Sonarr
    webhooks, never from its own (manual or scheduled) scans.

    Rendering + delivery reuses the exact webhook pipeline already built for
    non-Plex targets (process_webhook_poster_generation(server_id=...), Phase
    8b), so it gets the same sync-to-linked-servers, retry-queue, History and
    notification behavior -- just labelled source="auto_generate".

    For a group that ALSO has a Plex member, an item that Plex has too (same
    tmdb_id/tvdb_id in the Plex member's library) is skipped: the Plex scan's
    own auto-generate already renders it and syncs it to the linked servers,
    so generating it again from the Jellyfin side would double the work and
    could race the Plex render. Only items that exist on the non-Plex side
    alone get generated here.
    """
    from .config import get_library_group_for
    from .api.webhooks import process_webhook_poster_generation

    # "processed" = handed to the render pipeline; it logs/records its own
    # per-item outcome (History, notifications), so success isn't re-counted here.
    results = {"processed": 0, "failed": 0, "skipped": 0}
    if not new_items:
        return results
    try:
        ui_settings = db.get_ui_settings() or {}
        group = get_library_group_for(server_id, library_id, media_type)
        if not group:
            logger.debug("[AUTO_GEN] %s library %s isn't in a library group, skipping auto-generation", server_id, library_id)
            return results
        cfg = _resolve_auto_generate_config(group, media_type, ui_settings)

        plex_member = next((m for m in group.get("members") or [] if m.get("serverId") == "plex-1"), None)
        on_plex: set = set()
        if plex_member:
            plex_lib = str(plex_member.get("libraryId"))
            rows = db.get_cached_movies(library_id=plex_lib) if media_type == "movie" else db.get_cached_tv_shows(library_id=plex_lib)
            for r in rows:
                if r.get("server_id", "plex-1") != "plex-1":
                    continue
                if r.get("tmdb_id"):
                    on_plex.add(("tmdb", str(r["tmdb_id"])))
                if r.get("tvdb_id"):
                    on_plex.add(("tvdb", str(r["tvdb_id"])))

        def _is_on_plex(item: Dict[str, Any]) -> bool:
            return bool(on_plex) and (
                (item.get("tmdb_id") and ("tmdb", str(item["tmdb_id"])) in on_plex)
                or (item.get("tvdb_id") and ("tvdb", str(item["tvdb_id"])) in on_plex)
            )

        # Items Plex also has: Plex renders them, so this server just gets the
        # poster Plex last received. Done whether or not auto-generate is on,
        # since the poster already exists (e.g. a webhook rendered it before
        # this server had imported the file).
        remaining = []
        from . import poster_mode
        for item in new_items:
            if not item.get("rating_key"):
                continue
            # v2.3.0-beta.22: made by hand on Plex before this server had the title.
            if _is_on_plex(item) and auto_extras.poster_on(server_id, library_id, media_type == "tv"):
                from . import hand_sent
                if hand_sent.deliver(server_id, library_id, media_type, item):
                    results["delivered"] = results.get("delivered", 0) + 1
            _mode = poster_mode.gate(server_id, item["rating_key"], library_id, media_type == "tv",
                                     tmdb_id=item.get("tmdb_id"), tvdb_id=item.get("tvdb_id"), fresh_tags=True,
                                     targeted=True)
            if _mode == "leave_alone":
                results["skipped"] += 1
                if cfg:
                    auto_extras.send_for_boxset_title(
                        server_id, item["rating_key"], library_id, media_type == "tv", cfg["template_id"],
                        cfg["preset_id"], True, "auto_generate", tmdb_id=item.get("tmdb_id"),
                        tvdb_id=item.get("tvdb_id"), servers=[server_id] if _is_on_plex(item) else None)
                if media_type == "tv" and cfg and not _is_on_plex(item):
                    _draw_seasons(_mode, server_id, library_id, item)
                continue
            if _mode == "overlay_only":
                _overlay_only_new_item(server_id, library_id, media_type, item, cfg, results)
                continue
            # A webhook (or a sync from another server) already sent this item a
            # poster before this scan first saw it: nothing to do.
            if db.poster_already_sent(server_id, item["rating_key"]):
                results["skipped"] += 1
                logger.info("[AUTO_GEN] Skipping %s on %s -- Simposter already sent it a poster",
                            item.get("title") or item["rating_key"], server_id)
                continue
            if _is_on_plex(item):
                results["skipped"] += 1
                title = item.get("title") or item.get("rating_key")
                if not auto_extras.poster_on(server_id, library_id, media_type == "tv"):
                    logger.info("[AUTO_GEN] %s on %s: this library's poster sending is off; poster skipped", title, server_id)
                elif _deliver_cached_plex_render(server_id, library_id, media_type, item, cfg):
                    results["delivered"] = results.get("delivered", 0) + 1
                else:
                    logger.info("[AUTO_GEN] Skipping %s on %s -- also on Plex, and Plex has no Simposter poster for it yet", title, server_id)
                # Plex's copy got its extras when Plex handled it; this copy may not have existed then.
                if cfg:
                    auto_extras.send_after(server_id, item["rating_key"], library_id, media_type == "tv",
                                           cfg["template_id"], cfg["preset_id"], "auto_generate", servers=[server_id])
                continue
            remaining.append(item)

        if not cfg:
            logger.debug("[AUTO_GEN] Auto-generation not enabled for group %s", group.get("name") or group.get("id"))
            return results
        if not remaining:
            return results

        logger.info("[AUTO_GEN] Processing %d new %s item(s) from %s library %s with %s:%s",
                    len(remaining), media_type, server_id, library_id, cfg["template_id"], cfg["preset_id"])
        from .overlay_engine import prefetch_ratings_for_render
        prefetch_ratings_for_render(cfg["template_id"], cfg["preset_id"],
                                    [i.get("rating_key") for i in remaining], media_type == "tv")
        for item in remaining:
            rating_key = item.get("rating_key")
            title = item.get("title") or rating_key
            if _recently_handled_by_webhook(rating_key, item.get("tmdb_id"), item.get("tvdb_id")):
                results["skipped"] += 1
                logger.info("[AUTO_GEN] Skipping %s on %s -- recently processed by a webhook", title, server_id)
                continue
            results["processed"] += 1
            try:
                process_webhook_poster_generation(
                    rating_key=rating_key,
                    template_id=cfg["template_id"],
                    preset_id=cfg["preset_id"],
                    auto_send=True,
                    auto_labels=[],
                    library_id=library_id,
                    is_tv=(media_type == "tv"),
                    include_seasons=(media_type == "tv"),
                    server_id=server_id,
                    source="auto_generate",
                    mode_checked=True,
                )
            except Exception as e:
                results["failed"] += 1
                logger.error("[AUTO_GEN] Failed to generate poster for %s on %s: %s", title, server_id, e)
    except Exception as e:
        logger.error("[AUTO_GEN] Error processing new %s content for %s library %s: %s", media_type, server_id, library_id, e, exc_info=True)
    logger.info("[AUTO_GEN] %s library %s auto-generation complete: %s", server_id, library_id, results)
    return results


def process_new_media_server_content_async(server_id: str, library_id: str, media_type: str, new_items: List[Dict[str, Any]]) -> None:
    """Runs process_new_media_server_content() in a background thread so the
    scan that discovered the items (a manual Settings click, or the scheduled
    job) returns promptly instead of blocking on every render."""
    if not new_items:
        return
    import threading
    threading.Thread(
        target=process_new_media_server_content,
        args=(server_id, library_id, media_type, list(new_items)),
        name=f"auto-gen-{server_id}-{library_id}",
        daemon=True,
    ).start()
