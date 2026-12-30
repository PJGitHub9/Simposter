"""Per-show batch processing for TV: the series poster, every season and the
show's season list. Split out of batch.py; batch.py re-exports these names."""
from ..schemas import BatchRequest, TVShowBatchRequest
from ..config import settings, logger
import time
from ..tmdb_client import get_tv_show_details, get_tv_external_ids
from backend.assets.selection import map_logo_mode_to_preference
from ..tmdb_render import (
    season_label,
    fetch_tv_series_images, series_set_id_for_seasons,
    NoPosterAvailableError, PresetContext, select_tv_series_assets, select_tv_season_assets,
)
from dataclasses import replace as _dc_replace
from .tv_shows import (plex_session, plex_headers, extract_tmdb_id_from_metadata, extract_tvdb_id_from_metadata,
                       tmdb_id_from_tvdb, tvdb_only_show_details)
from .. import database as db, server_art
from typing import Optional, List, Dict, Any, Union
from .batch_shared import _is_batch_cancel_requested, _update_batch_status
from .batch_render import _render_and_save_poster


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

        # v2.1.12: only a TVDB id (a new show on Jellyfin, say). Ask TMDb which
        # show that is; when TMDb has none, carry on with TVDB/Fanart art only,
        # as the preview already does, instead of failing the show.
        tmdb_id = tmdb_id_from_tvdb(tmdb_id, tvdb_id, "[BATCH TV]", title_hint, rating_key=rating_key)
        # No TMDb key, or no ids: draw on the media server's own posters (as a
        # movie does) instead of failing the show.
        server_art_why = server_art.why_for_show(tmdb_id, tvdb_id)

        logger.debug("[BATCH TV] rating_key=%s [%s] tmdb_id=%s tvdb_id=%s", rating_key, title_hint, tmdb_id, tvdb_id)

        # Fetch TV show details
        if server_art_why:
            show_details = tvdb_only_show_details(rating_key, title_hint)
        elif tmdb_id:
            show_details = get_tv_show_details(tmdb_id)
        else:
            logger.info("[BATCH TV] TMDb has no match for %s (TVDB %s); using TVDB and Fanart art only",
                        title_hint, tvdb_id)
            show_details = tvdb_only_show_details(rating_key, title_hint)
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
                source=source, server_art_why=server_art_why,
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
                server_art_why=server_art_why,
            )

    except NoPosterAvailableError as e:
        # Not a failure -- see the matching comment in _process_single_movie's
        # equivalent except clause. Stays pending for the retry queue's next pass.
        display_title = title_hint
        if display_title == rating_key:
            cached_title, _ = db.get_title_for_rating_key(rating_key)
            display_title = cached_title or rating_key
        logger.info("[BATCH TV] No poster art yet for %s (%s)", display_title, rating_key)
        return {
            "rating_key": rating_key,
            "show_title": display_title if display_title != rating_key else "",
            "status": "no_poster_available",
            "poster_fallback": False,
            "logo_fallback": False,
            # Read by retry_queue.apply_result(): without these the title was never
            # queued, so the "will retry" above never happened (v2.1.4).
            "needs_retry": True,
            "retry_reason": db.RETRY_REASON_NO_POSTER,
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
                server_id=db.get_server_id_for_rating_key(rating_key) or "plex-1",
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
    server_art_why: Optional[str] = None,
):
    """Render series-level poster for a TV show. `server_art_why`: draw on the
    media server's own poster, for this reason (server_art.why_for_show())."""
    _update_batch_status({
        "current_movie": show_details.get("name", rating_key),
        "current_step": "Fetching series images",
    })

    # Get series-level images, merged with TVDB/Fanart if available
    show_imgs = {} if server_art_why else fetch_tv_series_images(
        tmdb_id, tvdb_id, show_details, log_label="[BATCH TV]",
        language_pref=language_pref, stop_when=poster_filter)
    posters = show_imgs.get("posters", [])
    logos = show_imgs.get("logos", [])

    logger.debug("[BATCH TV] Series posters=%d logos=%d filter=%s", len(posters), len(logos), poster_filter)

    _update_batch_status({
        "current_step": "Selecting assets",
    })

    # Select poster (template fallback logic matching preview.py) + logo.
    # Raises NoPosterAvailableError("No poster found for series") when none.
    choice = server_art.show_choice(
        server_art_why, rating_key, show_details.get("name") or rating_key, template_id, preset_id, render_options,
    ) if server_art_why else select_tv_series_assets(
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
            "needs_retry": True,
            "retry_reason": db.RETRY_REASON_NO_POSTER if choice.skip_status == "skipped_no_poster" else "no_logo",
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
        logo_was_expected=str(choice.logo_mode if server_art_why else logo_mode).lower() != "none",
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


def _record_failed(rating_key: str, show_title: str, year, req, source: str, error: Exception,
                   season_title: Optional[str] = None) -> None:
    """A History row for one show or season poster that couldn't be made
    (v2.2.0-beta.12: only movies and whole shows had one)."""
    try:
        db.record_poster_history(
            rating_key=rating_key, library_id=str(req.library_id or ""),
            title=f"{show_title} - {season_title}" if season_title else show_title,
            year=year, template_id=req.template_id, preset_id=req.preset_id, action="failed",
            server_id=db.get_server_id_for_rating_key(rating_key) or "plex-1",
            source=source, status="failed", error_message=str(error),
        )
    except Exception as e:
        logger.debug("[BATCH TV] Failed to record history for %s: %s", show_title, e)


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
    server_art_why: Optional[str] = None,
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
    show_imgs = {} if server_art_why else fetch_tv_series_images(
        tmdb_id, tvdb_id, show_details, log_label=None, language_pref=language_pref)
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
    if not should_render_series and not server_art_why:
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
                series_choice = server_art.show_choice(
                    server_art_why, rating_key, show_title, template_id, preset_id, render_options,
                ) if server_art_why else select_tv_series_assets(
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
                    logo_was_expected=str(series_choice.logo_mode if server_art_why else logo_mode).lower() != "none",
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
                if series_choice.skip_status:  # "Leave the current poster": tried again later
                    results.append({
                        "rating_key": rating_key, "season": "Series", "is_series": True,
                        "status": series_choice.skip_status, "poster_fallback": False, "logo_fallback": False,
                        "needs_retry": True,
                        "retry_reason": db.RETRY_REASON_NO_POSTER if series_choice.skip_status == "skipped_no_poster" else "no_logo",
                    })
        except Exception as e:
            logger.error("[BATCH TV] Failed to render series poster for %s: %s", show_title, e)
            _record_failed(rating_key, show_title, (show_details.get("first_air_date") or "")[:4] or None, req, source, e)
            if series_set_id is None and not server_art_why:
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
        if server_art_why:
            try:
                season_choice = server_art.show_choice(
                    server_art_why, rating_key, f"{show_title} - {season_title}", template_id, preset_id,
                    db.resolve_season_options(render_options, season_options or {}), season_index, season_key)
            except Exception as season_err:
                logger.error("[BATCH TV] No poster to draw on for %s - %s: %s", show_title, season_title, season_err)
                results.append({
                    "rating_key": season_key, "season": season_title, "season_index": season_index,
                    "status": "error", "error": str(season_err),
                    "poster_fallback": False, "logo_fallback": False, "servers": [],
                })
                continue
        else:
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
                **({"needs_retry": True, "retry_reason": db.RETRY_REASON_NO_POSTER} if season_choice.skip_status else {}),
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

        # {season} is always "Season 1" / "Specials", like the editor; the name the
        # server has for the season is {season name} (v2.2.0-beta.13).
        season_render_options["season_text"] = season_label(season_index)
        season_render_options["season_name"] = season_title
        season_render_options["season_show_tmdb_id"] = tmdb_id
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
            _record_failed(rating_key, show_title, (show_details.get("first_air_date") or "")[:4] or None, req, source, season_err, season_title)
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

    out = {
        "rating_key": rating_key,
        "show_title": show_title,
        "status": "ok",
        "seasons_processed": len(results),
        "results": results
    }
    # v2.2.0-beta.12: the show was "ok" even when every poster failed. All
    # failed: the show failed. Some made: still "ok" (so its extras and retry
    # queue entry go ahead), with the failures counted.
    failed = [r for r in results if r.get("status") == "error"]
    if failed:
        out["seasons_failed"] = len(failed)
        if not any(r.get("status") == "ok" for r in results):
            out["status"] = "error"
            out["error"] = failed[0].get("error") or "Every poster failed"
    return out
