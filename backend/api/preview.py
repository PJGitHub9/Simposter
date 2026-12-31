from fastapi import APIRouter, HTTPException
from io import BytesIO
import json
import threading
import time
from typing import Any, Dict, Optional
import sqlite3

from ..config import logger, load_presets, get_movie_tmdb_id
from ..rendering import render_poster_image, render_with_overlay_cache
from ..schemas import PreviewRequest
from .. import database as db
from ..preset_fallback import merge_fallback_options
from ..tmdb_client import get_images_for_movie, get_movie_details
from ..assets.selection import pick_poster, pick_logo, map_logo_mode_to_preference
from ..logo_sources import get_logos_merged
from .. import poster_sources as _ps
from ..tmdb_render import series_set_id_for_seasons
from ..middleware.validation import (
    validate_template_id,
    validate_preset_id,
    validate_url,
    validate_options
)

router = APIRouter()


def _media_server_poster_fallback(rating_key: str, is_tv: bool):
    """Background for a title whose TMDb/TVDB poster couldn't be used (no TMDb
    key, no match, a failed lookup): the poster it has now on its own media
    server. A Plex item gets Plex's /thumb URL, as before. A Jellyfin/Emby item
    goes through the poster cache, which fetches from the item's own server;
    the returned /api/... path is read from that cache by the renderer
    (rendering._read_own_cached_poster). The old fallback always built a Plex
    URL, so on Jellyfin/Emby without a TMDb key every preview failed with
    "Invalid background image". Returns None when there's no poster at all."""
    from ..config import settings as config_settings
    server_id = db.get_server_id_for_rating_key(rating_key)
    if server_id == "plex-1" and config_settings.PLEX_URL:
        plex_base = config_settings.PLEX_URL.rstrip('/')
        url = f"{plex_base}/library/metadata/{rating_key}/thumb?X-Plex-Token={config_settings.PLEX_TOKEN}"
        logger.info("[PREVIEW] Using Plex poster as fallback: %s", url.split('?')[0])
        return url
    try:
        if is_tv:
            from .tv_shows import fetch_and_cache_tv_poster as _fetch
        else:
            from .movies import fetch_and_cache_poster as _fetch
        cached = _fetch(rating_key)
    except Exception as e:
        logger.warning("[PREVIEW] Couldn't get the media server's poster for %s: %s", rating_key, e)
        return None
    if not cached:
        logger.warning("[PREVIEW] No poster on the media server for %s (server %s)", rating_key, server_id)
        return None
    logger.info("[PREVIEW] Using the media server's own poster as fallback (server %s, key %s)", server_id, rating_key)
    return f"/api/{'tv-show' if is_tv else 'movie'}/{rating_key}/poster"

from ..rendering import is_own_image_path


# v1.9.151: Batch Edit sent the same preview five times in 1.5 s (template,
# preset and movie changes each asked for one). A browser cancelling a request
# doesn't stop the render, so all five ran side by side and the last one took
# 30 s. A request identical to one still rendering now waits for that render
# and gets the same answer.
_inflight: Dict[str, "_Shared"] = {}
_inflight_lock = threading.Lock()


class _Shared:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.result: Any = None
        self.error: Optional[BaseException] = None


@router.post("/preview")
def api_preview(req: PreviewRequest):
    try:
        key = json.dumps(req.model_dump(), sort_keys=True, default=str)
    except Exception:
        return _render_preview(req)
    with _inflight_lock:
        shared = _inflight.get(key)
        owner = shared is None
        if owner:
            shared = _inflight[key] = _Shared()
    if not owner:
        shared.done.wait(timeout=180)
        if not shared.done.is_set():
            return _render_preview(req)
        if shared.error is not None:
            raise shared.error
        return shared.result
    try:
        shared.result = _render_preview(req)
        return shared.result
    except BaseException as e:
        shared.error = e
        raise
    finally:
        with _inflight_lock:
            _inflight.pop(key, None)
        shared.done.set()


def _render_preview(req: PreviewRequest):
    # Input validation
    try:
        if req.template_id:
            req.template_id = validate_template_id(req.template_id)
        if req.preset_id:
            req.preset_id = validate_preset_id(req.preset_id)
        if req.background_url:
            # Internal API patterns (/api/movie/.../poster, /api/tv-show/.../poster)
            # are parsed for the rating_key and never fetched directly as HTTP requests,
            # so skip URL validation for them (avoids blocking private-network app URLs).
            # Match only when the path component starts with /api/ — not when buried in a query param.
            from urllib.parse import urlparse
            _parsed = urlparse(req.background_url)
            _path = _parsed.path  # path only, no query string
            is_internal_api = (
                _path.startswith("/api/movie/") or
                _path.startswith("/api/tv-show/") or
                is_own_image_path(req.background_url)
            )
            if not is_internal_api:
                req.background_url = validate_url(req.background_url, allow_data_uri=True)
        # v1.9.135: the server's own logo (cached by Simposter) is read from disk.
        if req.logo_url and not is_own_image_path(req.logo_url):
            req.logo_url = validate_url(req.logo_url, allow_data_uri=True)
        if req.options:
            req.options = validate_options(req.options)
    except HTTPException:
        raise  # Re-raise validation errors
    except Exception as e:
        logger.error(f"[PREVIEW] Validation error: {e}")
        raise HTTPException(status_code=400, detail=f"Validation error: {str(e)}")

    ui_settings_data = None
    use_overlay_cache = True  # Overlay cache enabled by default
    white_logo_fallback = "use_next"  # Default fallback behavior
    language_pref = "en"  # Default language preference
    start_time = time.perf_counter()

    try:
        from .. import database as db
        ui_settings_data = db.get_ui_settings()
        if ui_settings_data:
            use_overlay_cache = ui_settings_data.get("performance", {}).get("useOverlayCache", True)
            logger.debug(f"[PREVIEW] Global overlay cache setting: {use_overlay_cache}")
        else:
            logger.debug("[PREVIEW] No UI settings found, using default: overlay cache enabled")

        # Load white logo fallback setting
        white_logo_fallback = db.get_setting("fallback.white_logo_fallback") or "use_next"
        logger.debug(f"[PREVIEW] White logo fallback setting: {white_logo_fallback}")

        # Load language preference
        language_pref = db.get_setting("pref.language") or "en"
        logger.debug(f"[PREVIEW] Language preference: {language_pref}")
    except Exception as e:
        logger.warning(f"[PREVIEW] Failed to load UI settings: {e}")
        pass

    try:
        # Load preset options if preset_id is provided
        render_options = dict(req.options or {})
        # Allow explicit fallback fields/logo source to come through even when options are empty
        explicit_overrides = {
            "fallbackPosterAction": req.fallbackPosterAction,
            "fallbackPosterTemplate": req.fallbackPosterTemplate,
            "fallbackPosterPreset": req.fallbackPosterPreset,
            "fallbackLogoAction": req.fallbackLogoAction,
            "fallbackLogoTemplate": req.fallbackLogoTemplate,
            "fallbackLogoPreset": req.fallbackLogoPreset,
            "logoSource": req.logoSource,
        }
        for key, value in explicit_overrides.items():
            if value is not None and key not in render_options:
                render_options[key] = value
        # Without a preset, a filter sent in the options is used (Batch Edit's
        # preview asks for textless then); a preset's filter replaces it below.
        poster_filter = render_options.get("poster_filter") or "all"
        series_poster_filter = None  # the preset's own series filter (season previews use it to pick the MediUX set)
        logo_preference = render_options.get("logo_preference") or render_options.get("logo_mode") or "first"
        # Map logo_mode values (like "original") to valid pick_logo preferences (like "white")
        logo_preference = map_logo_mode_to_preference(logo_preference)

        template_id = req.template_id

        if req.preset_id:
            logger.debug("[PREVIEW] Loading preset '%s' for template '%s'", req.preset_id, template_id)
            logger.debug("[PREVIEW] Incoming request options keys: %s", list(render_options.keys()))
            logger.debug("[PREVIEW] season_text in request: %s", render_options.get("season_text"))
            presets = load_presets()

            if template_id in presets:
                preset_list = presets[template_id]["presets"]
                preset = next((p for p in preset_list if p["id"] == req.preset_id), None)

                if preset:
                    # Decide whether to use season-specific options based on season_text
                    is_season = False
                    try:
                        st = (render_options.get("season_text") or "").strip()
                        # Thumb art and title cards are one 16:9 image per show or
                        # episode: their season text is only a text variable, never a
                        # reason to switch to the season options (v1.9.86).
                        is_season = len(st) > 0 and template_id not in ("thumbart", "titlecard", "backdrop", "collection")
                    except (AttributeError, TypeError) as e:
                        logger.debug("Failed to parse season_text: %s", e)
                        is_season = False

                    # Prefer season_options when rendering a season target — resolved on top of
                    # the base options, since season_options may be stored as a sparse diff
                    # (only the fields that differ) rather than a full copy.
                    if is_season and isinstance(preset.get("season_options"), dict):
                        preset_options = db.resolve_season_options(preset.get("options", {}), preset.get("season_options", {}))
                        logger.info("[PREVIEW] Using season_options for preset '%s' (season_text='%s')", req.preset_id, st)
                        logger.debug("[PREVIEW] season_options from DB: text_overlay_enabled=%s custom_text=%s logo_mode=%s", 
                                    preset_options.get("text_overlay_enabled"), 
                                    preset_options.get("custom_text"), 
                                    preset_options.get("logo_mode"))
                    else:
                        preset_options = preset.get("options", {})
                        logger.debug("[PREVIEW] Using regular options for preset '%s' (is_season=%s)", req.preset_id, is_season)
                    
                    # Remove deprecated disableOverlayCache flag from preset options
                    # (overlay cache now respects global settings)
                    if "disableOverlayCache" in preset_options:
                        del preset_options["disableOverlayCache"]
                        logger.debug("[PREVIEW] Removed deprecated disableOverlayCache flag from preset '%s'", req.preset_id)
                    
                    # Merge preset options (request options take precedence so sliders work)
                    render_options = {**preset_options, **render_options}
                    poster_filter = render_options.get("poster_filter", preset_options.get("poster_filter", "all"))
                    series_poster_filter = (preset.get("options") or {}).get("poster_filter", "all")
                    logo_preference = render_options.get("logo_preference") or render_options.get("logo_mode") or preset_options.get("logo_preference") or preset_options.get("logo_mode") or "first"
                    logo_preference = map_logo_mode_to_preference(logo_preference)
                    logger.debug("[PREVIEW] Applied preset '%s' options (is_season=%s): %s", req.preset_id, is_season, preset_options)
                    logger.debug("[PREVIEW] Effective opts: text_overlay_enabled=%s custom_text=%s logo_mode=%s", render_options.get("text_overlay_enabled"), render_options.get("custom_text"), render_options.get("logo_mode"))
                    logo_override = render_options.get("logo_url") or render_options.get("logoUrl")
                    if logo_override:
                        logo_url = logo_override
                else:
                    logger.warning("[PREVIEW] Preset '%s' not found for template '%s'", req.preset_id, template_id)
            else:
                logger.warning("[PREVIEW] Template '%s' not found in presets", template_id)

        # Add movie details to options for template variable substitution
        if req.movie_title:
            render_options["movie_title"] = req.movie_title
        if req.movie_year:
            render_options["movie_year"] = str(req.movie_year)

        # Merge top-level fallback fields from request into render_options
        # Only add if not already present (preset values take precedence)
        if req.fallbackPosterAction and "fallbackPosterAction" not in render_options:
            render_options["fallbackPosterAction"] = req.fallbackPosterAction
        if req.fallbackPosterTemplate and "fallbackPosterTemplate" not in render_options:
            render_options["fallbackPosterTemplate"] = req.fallbackPosterTemplate
        if req.fallbackPosterPreset and "fallbackPosterPreset" not in render_options:
            render_options["fallbackPosterPreset"] = req.fallbackPosterPreset
        if req.fallbackLogoAction and "fallbackLogoAction" not in render_options:
            render_options["fallbackLogoAction"] = req.fallbackLogoAction
        if req.fallbackLogoTemplate and "fallbackLogoTemplate" not in render_options:
            render_options["fallbackLogoTemplate"] = req.fallbackLogoTemplate
        if req.fallbackLogoPreset and "fallbackLogoPreset" not in render_options:
            render_options["fallbackLogoPreset"] = req.fallbackLogoPreset

        # Allow per-request opt-out of overlay cache for live editing
        # Only disable cache if explicitly requested; respect global setting otherwise
        disable_overlay_cache = render_options.get("disableOverlayCache")
        if req.disableOverlayCache is not None:
            disable_overlay_cache = req.disableOverlayCache
        
        if disable_overlay_cache is True:  # Explicitly True, not just falsy
            use_overlay_cache = False
            logger.debug(f"[PREVIEW] Overlay cache disabled via preset/request flag (disableOverlayCache={disable_overlay_cache})")
        else:
            logger.debug(f"[PREVIEW] Using global overlay cache setting: {use_overlay_cache}")

        # If background_url contains a rating key pattern, try TMDB lookup
        background_url = req.background_url
        logo_url = req.logo_url

        logger.debug("[PREVIEW] background_url=%s logo_url=%s", background_url[:100] if background_url else None, logo_url)

        # Check if this is a Plex URL or API URL - if so, extract rating key and fetch from TMDB
        rating_key = None
        # Trust an explicit is_tv when the caller sent one (render.ts's
        # preview() now does, matching save()/send()) -- the background_url
        # pattern-sniffing below is a real but fragile fallback: it silently
        # guesses wrong whenever the background is a raw external TMDb/
        # Fanart/TVDB URL rather than Simposter's own /api/tv-show/.../poster
        # cache URL, which is exactly what picking a specific candidate
        # poster looks like. See PreviewRequest.is_tv's own docstring.
        is_tv_show = bool(req.is_tv) if req.is_tv is not None else False
        tmdb_id = None
        if background_url:
            if "/library/metadata/" in background_url and "/thumb" in background_url:
                # Plex URL format
                rating_key = background_url.split("/library/metadata/")[1].split("/")[0]
            elif "/api/movie/" in background_url and "/poster" in background_url:
                # API URL format: /api/movie/{rating_key}/poster
                rating_key = background_url.split("/api/movie/")[1].split("/")[0]
            elif "/api/tv-show/" in background_url and "/poster" in background_url:
                # API URL format: /api/tv-show/{rating_key}/poster
                rating_key = background_url.split("/api/tv-show/")[1].split("/")[0]
                is_tv_show = True

        # Also check if tv_show_rating_key was explicitly provided
        if req.tv_show_rating_key and not rating_key:
            rating_key = req.tv_show_rating_key
            is_tv_show = True
            logger.debug("[PREVIEW] Using explicitly provided TV show rating_key=%s", rating_key)

        # Fallback: use rating_key from request body (sent by frontend for media info lookup)
        if req.rating_key and not rating_key:
            rating_key = req.rating_key
            logger.debug("[PREVIEW] Using rating_key from request body: %s", rating_key)

        # Best-effort display title for log readability — a cheap local DB cache lookup
        # (movie_cache/tv_cache from the last library scan, or poster_history as a last
        # resort), never a network call. Falls back to silently omitting the name below
        # when not cached (e.g. an item that's never been scanned).
        display_title = None
        if rating_key:
            try:
                _title, _year = db.get_title_for_rating_key(rating_key)
                if _title:
                    display_title = f"{_title} ({_year})" if _year else _title
            except Exception:
                display_title = None
        _dt = f" [{display_title}]" if display_title else ""

        logger.info("[PREVIEW] %s: %s, preset '%s' (key %s)", "TV show" if is_tv_show else "Movie",
                    display_title or req.movie_title or "unknown title", req.preset_id or "none",
                    rating_key or (f"tmdb {req.tmdb_id}" if req.tmdb_id else None))

        if rating_key and not is_tv_show:
            try:
                logger.debug("[PREVIEW] Detected rating_key=%s%s from URL", rating_key, _dt)

                # Get TMDB ID -- server-aware: get_movie_tmdb_id() is Plex-only
                # (a direct /library/metadata/{rating_key} fetch), which always
                # 404s for a Jellyfin/Emby item id, since that id was never a
                # real Plex rating_key to begin with. This endpoint independently
                # re-derives tmdb_id rather than trusting a client-supplied one,
                # so it needs the same fix Quirk #90 already applied to
                # api_movie_tmdb() -- reuse the tmdb_id already cached from the
                # last scan instead of a doomed live Plex fetch. Without this,
                # every preview for a Jellyfin-sourced item silently fell all the
                # way through to the "no tmdb_id found, use whatever poster the
                # server currently has" fallback below -- which for a
                # Simposter-managed item is already-composited output, not raw
                # source art (the exact class of bug Quirk #43 already fixed for
                # Square Art, recurring here via a different code path).
                # The cached id (Quirk #90/#120), else Plex live for a Plex item,
                # else the item's own server and an IMDb-only match (v2.1.15).
                from ..item_ids import resolve_movie_tmdb_id, why_no_tmdb_id
                from .. import tmdb_client as _tmdb_client
                tmdb_id = resolve_movie_tmdb_id(rating_key, "[PREVIEW]")
                _no_tmdb_why = None
                if not tmdb_id:
                    _no_tmdb_why = why_no_tmdb_id(rating_key)
                elif not _tmdb_client.has_key():
                    # v2.1.15: no key means no TMDb lookups, so don't try one (it
                    # failed and logged "TMDB lookup failed" on every preview).
                    _no_tmdb_why = "no TMDb key set"
                if tmdb_id and not _no_tmdb_why:
                    logger.debug("[PREVIEW] Found tmdb_id=%s for rating_key=%s%s", tmdb_id, rating_key, _dt)

                    # Fetch TMDB images (respect language preference with original language fallback)
                    movie_details = get_movie_details(tmdb_id)
                    imgs = get_images_for_movie(tmdb_id, movie_details.get("original_language"))
                    posters = []

                    # Get logos using merged sources based on preference
                    logo_source_pref = render_options.get("logoSource") or render_options.get("logo_source")
                    logos = get_logos_merged(tmdb_id, logo_source_pref, movie_details.get("original_language"), tmdb_imgs=imgs)

                    # Only auto-pick a poster from TMDB when the frontend hasn't provided a
                    # specific selection. If background_url is already a direct image URL
                    # (e.g., a TMDb or Fanart URL chosen from the thumbnail strip), use it as-is.
                    should_fetch_poster = (
                        not background_url
                        or "/library/metadata/" in background_url
                        or "/api/movie/" in background_url
                    )
                    poster_fallback_action_used = None

                    if should_fetch_poster:
                        # Candidates from every source in the user's order (same list as
                        # batch); later sources only when earlier ones have no match.
                        posters = _ps.movie_posters(tmdb_id, movie_details, imgs,
                                                    language_pref=language_pref, stop_when=poster_filter)
                        # Pick poster based on filter
                        poster = pick_poster(posters, poster_filter)

                        # Poster fallback handling
                        if not poster:
                            if req.skip_fallback:
                                # Manual editor preview: never switch templates, just use first available poster
                                logger.info("[PREVIEW] skip_fallback=True — bypassing poster fallback, using first available poster")
                                poster = posters[0] if posters else None
                                poster_fallback_action_used = "continue"
                            else:
                                fallback_action = render_options.get("fallbackPosterAction") or "continue"
                                poster_fallback_action_used = fallback_action
                                fallback_poster_template = render_options.get("fallbackPosterTemplate")
                                fallback_poster_preset = render_options.get("fallbackPosterPreset")
                                if fallback_action == "template" and fallback_poster_template:
                                    presets = load_presets()
                                    tpl_presets = presets.get(fallback_poster_template, {}).get("presets", [])
                                    fpreset = next((p for p in tpl_presets if p.get("id") == fallback_poster_preset), None) if fallback_poster_preset else None
                                    if fpreset:
                                        fp_opts = fpreset.get("options", {})
                                        # Merge fallback preset options, letting fallback override current options to mirror batch behavior
                                        render_options = merge_fallback_options(render_options, fp_opts)
                                        poster_filter = render_options.get("poster_filter", poster_filter)
                                        logo_preference = render_options.get("logo_preference") or render_options.get("logo_mode") or logo_preference
                                        logo_preference = map_logo_mode_to_preference(logo_preference)
                                        logo_mode = render_options.get("logo_mode", "first")
                                        template_id = fallback_poster_template
                                        if fallback_poster_preset:
                                            req.preset_id = fallback_poster_preset
                                        logo_source_pref = render_options.get("logoSource") or render_options.get("logo_source")
                                        logos = get_logos_merged(tmdb_id, logo_source_pref, movie_details.get("original_language"), tmdb_imgs=imgs)
                                    else:
                                        logger.warning("[PREVIEW] Fallback poster preset '%s' not found for template '%s'", fallback_poster_preset, fallback_poster_template)
                                    # Re-pick poster with updated filter from fallback preset (or same filter if no preset options)
                                    poster = pick_poster(posters, poster_filter)
                                elif fallback_action == "skip":
                                    raise HTTPException(status_code=400, detail="Poster fallback is set to skip (no poster found).")
                                else:  # continue
                                    poster = posters[0] if posters else None

                        if poster:
                            background_url = poster.get("url")
                            logger.info("[PREVIEW] Picked TMDB poster with filter='%s': %s", poster_filter, background_url)
                        else:
                            raise HTTPException(status_code=404, detail="No valid poster found (even after fallback).")
                    else:
                        logger.debug("[PREVIEW] Using pre-selected poster URL from frontend: %s", background_url[:100] if background_url else None)

                    # Pick logo based on preference (only if logo_mode is not 'none')
                    logo_mode = render_options.get("logo_mode", "first")
                    # Disable logo fallback only if poster fallback was actually used
                    # (not just configured - only when it actually triggered)
                    allow_logo_fallback = poster_fallback_action_used in (None, "continue")
                    if not logo_url and logo_mode != "none":
                        logo = pick_logo(logos, logo_preference, white_logo_fallback, language_pref)

                        # If no logo, try logo fallback — only if poster fallback wasn't already used
                        # (poster fallback takes precedence when it triggers)
                        # skip_fallback=True (manual editor) bypasses all fallback logic
                        if not logo and allow_logo_fallback and not req.skip_fallback:
                            logger.info(
                                "[PREVIEW] No logo before fallback; action=%s template=%s preset=%s logos=%s",
                                render_options.get("fallbackLogoAction"),
                                render_options.get("fallbackLogoTemplate"),
                                render_options.get("fallbackLogoPreset"),
                                len(logos) if logos is not None else "n/a",
                            )
                            fallback_logo_action = render_options.get("fallbackLogoAction") or "continue"
                            fallback_logo_template = render_options.get("fallbackLogoTemplate")
                            fallback_logo_preset = render_options.get("fallbackLogoPreset")
                            if fallback_logo_action == "template" and fallback_logo_template:
                                presets = load_presets()
                                tpl_presets = presets.get(fallback_logo_template, {}).get("presets", [])
                                fpreset = next((p for p in tpl_presets if p.get("id") == fallback_logo_preset), None) if fallback_logo_preset else None
                                if fpreset:
                                    fp_opts = fpreset.get("options", {})
                                    # Merge fallback preset options, letting fallback override current options
                                    # to mirror batch behavior and ensure template-specific settings (e.g., text overlay)
                                    # take effect. Request-supplied transient sliders can still override both.
                                    render_options = merge_fallback_options(render_options, fp_opts)
                                    poster_filter = render_options.get("poster_filter", poster_filter)
                                    logo_preference = render_options.get("logo_preference") or render_options.get("logo_mode") or logo_preference
                                    logo_preference = map_logo_mode_to_preference(logo_preference)
                                    logo_mode = render_options.get("logo_mode", logo_mode)
                                    template_id = fallback_logo_template
                                    if fallback_logo_preset:
                                        req.preset_id = fallback_logo_preset
                                    logo_source_pref = render_options.get("logoSource") or render_options.get("logo_source")
                                    logos = get_logos_merged(tmdb_id, logo_source_pref, movie_details.get("original_language"))
                                    # If fallback preset provides a static logo URL, use it directly
                                    logo_override = render_options.get("logo_url") or render_options.get("logoUrl")
                                    if logo_override:
                                        logo_url = logo_override
                                        logo = None
                                    if logo_url is None:
                                        logo = pick_logo(logos, logo_preference, white_logo_fallback, language_pref)
                                    if logo:
                                        logger.info("[PREVIEW] Fallback logo from template '%s' preset '%s'", fallback_logo_template, fallback_logo_preset)
                                else:
                                    logger.warning("[PREVIEW] Fallback logo preset '%s' not found for template '%s'", fallback_logo_preset, fallback_logo_template)
                            elif fallback_logo_action == "skip":
                                logger.info("[PREVIEW] Skipping logo due to fallback action 'skip'")
                            # else: continue without logo
                        elif not logo and not allow_logo_fallback:
                            logger.info("[PREVIEW] Skipping logo fallback because poster fallback action was '%s'", poster_fallback_action_used)

                        if logo:
                            logo_url = logo.get("url")
                            logger.info("[PREVIEW] Picked TMDB logo with preference='%s': %s", logo_preference, logo_url)
                    elif logo_mode == "none":
                        logger.debug("[PREVIEW] Skipping logo fetch because logo_mode='none'")
                else:
                    # Collections (the Kometa creator) have no TMDb id of their own,
                    # so that's expected there, not worth a warning on every preview.
                    # v2.1.15: an expected outcome on a setup without TMDb (or for a
                    # title the server knows only by IMDb id), so info, not a warning.
                    (logger.debug if (template_id == "kometa" or getattr(req, "is_collection", False)) else logger.info)(
                        "[PREVIEW] Using the media server's poster for rating_key=%s%s (%s)", rating_key, _dt,
                        _no_tmdb_why or "no TMDb id")
                    # Fallback: the media server's own poster. Also treated as
                    # "not yet resolved" when background_url is still the
                    # frontend's own internal marker URL (/api/movie/.../poster)
                    # -- a bare `not background_url` check never fires here for
                    # Batch Edit's preview panel, which always sends that
                    # marker URL non-empty, so this fallback silently never ran
                    # and the marker URL itself got treated as a literal image
                    # source downstream (a confusing self-referential 404,
                    # not a real Plex/TMDb failure).
                    if not background_url or "/api/movie/" in background_url or "/api/tv-show/" in background_url:
                        background_url = _media_server_poster_fallback(rating_key, is_tv=False)
            except Exception as e:
                logger.warning("[PREVIEW] TMDB lookup failed: %s", e)
                # Fallback: the media server's own poster -- same
                # marker-URL-aware check as above, still requiring rating_key
                # (matching the original condition's own requirement).
                if rating_key and (not background_url or "/api/movie/" in background_url or "/api/tv-show/" in background_url):
                    background_url = _media_server_poster_fallback(rating_key, is_tv=False)

        elif rating_key and is_tv_show:
            # Handle TV show logo and poster fetching (including seasons)
            try:
                from ..config import settings as config_settings, plex_session, plex_headers
                from ..config import extract_tmdb_id_from_metadata, extract_tvdb_id_from_metadata
                from ..tmdb_client import get_tv_show_details, get_images_for_tv_show, get_tv_external_ids, get_tv_season_images
                from .. import tvdb_client
                from ..fanart_client import get_images_for_tv_show as get_fanart_tv_images

                logger.debug("[PREVIEW] Detected TV show rating_key=%s%s season_index=%s from URL", rating_key, _dt, req.season_index)

                # Fetch TV show metadata -- server-aware, matching the identical
                # movie-branch fix above (and Quirk #90's api_tv_show_tmdb()):
                # the Plex XML fetch below always 404s for a Jellyfin/Emby item
                # id, so use the tmdb_id/tvdb_id already cached from the last
                # scan for a non-Plex item instead.
                # A season's poster URL has the season's key, which isn't in the
                # scan cache (it would count as a Plex item): go by its show.
                _show_key = req.tv_show_rating_key or rating_key
                if db.get_server_id_for_rating_key(_show_key) != "plex-1":
                    tmdb_id, tvdb_id = db.get_ids_for_rating_key(_show_key)
                    if tmdb_id or tvdb_id:
                        logger.debug("[PREVIEW] Resolved tmdb_id=%s tvdb_id=%s for non-Plex TV rating_key=%s%s from DB cache", tmdb_id, tvdb_id, rating_key, _dt)
                else:
                    # Also prefer the cached tmdb_id/tvdb_id over a live fetch
                    # for a genuine Plex show, same as the movie branch above --
                    # the TV scan already resolves and caches both for Plex
                    # shows too (Quirk #120). Only falls through to the live
                    # fetch when nothing's cached yet.
                    tmdb_id, tvdb_id = db.get_ids_for_rating_key(rating_key)
                    if not tmdb_id:
                        url = f"{config_settings.PLEX_URL}/library/metadata/{rating_key}"
                        r = plex_session.get(url, headers=plex_headers(), timeout=6)
                        r.raise_for_status()

                        tmdb_id = extract_tmdb_id_from_metadata(r.text)
                        tvdb_id = extract_tvdb_id_from_metadata(r.text)

                if tmdb_id and not tvdb_id:
                    try:
                        external_ids = get_tv_external_ids(tmdb_id)
                        tvdb_id = external_ids.get("tvdb_id")
                    except Exception:
                        pass

                # v2.1.12: only a TVDB id -- ask TMDb which show it is first, so
                # the preview shows the same art a batch render picks.
                if not tmdb_id and tvdb_id:
                    from .tv_shows import tmdb_id_from_tvdb
                    tmdb_id = tmdb_id_from_tvdb(tmdb_id, tvdb_id, "[PREVIEW]", _dt.strip(" []"), rating_key=_show_key)

                # No TMDb key (or no ids): the media server's own poster, as a
                # batch render uses.
                from .. import server_art
                _server_why = server_art.why_for_show(tmdb_id, tvdb_id)
                if _server_why and not (background_url and "/api/movie/" not in background_url
                                        and "/api/tv-show/" not in background_url):
                    _server_url, _from = server_art.show_poster(
                        _show_key, req.season_index, rating_key if _show_key != rating_key else None)
                    logger.info("[PREVIEW] %s, so using %s", _server_why, _from)
                    background_url = _server_url or _media_server_poster_fallback(rating_key, is_tv=True)
                elif _server_why:
                    logger.debug("[PREVIEW] %s: using the poster it was sent", _server_why)
                elif tmdb_id:
                    logger.debug("[PREVIEW] Found TV show tmdb_id=%s for rating_key=%s%s", tmdb_id, rating_key, _dt)

                    # Get TV show details and images
                    show_details = get_tv_show_details(tmdb_id)
                    original_language = show_details.get("original_language")

                    # Only fetch posters if background_url is not already a direct image URL
                    # (Frontend may have already selected a specific poster via /select-poster endpoint)
                    should_fetch_poster = not background_url or (bool(config_settings.PLEX_URL) and background_url.startswith(config_settings.PLEX_URL)) or "/api/" in background_url

                    if should_fetch_poster:
                        # Fetch series or season posters based on season_index
                        # Candidates from every source in the user's order (same lists as batch).
                        posters = []
                        ordered_series_posters = []
                        if req.season_index is not None:
                            # Fetch season posters. The series list picks the MediUX set
                            # the season follows (the series poster isn't rendered here)
                            # and is the last-resort fallback below.
                            logger.info("[PREVIEW] Fetching season %d poster for tmdb_id=%s", req.season_index, tmdb_id)
                            set_filter = series_poster_filter or poster_filter
                            ordered_series_posters = _ps.series_posters(
                                tmdb_id, tvdb_id, show_details,
                                language_pref=language_pref, stop_when=set_filter)
                            posters = _ps.season_posters(
                                tmdb_id, tvdb_id, req.season_index, show_details, [],
                                series_set_id=series_set_id_for_seasons(tmdb_id, ordered_series_posters, set_filter),
                                language_pref=language_pref, stop_when=poster_filter)
                        else:
                            # Fetch series posters
                            posters = _ps.series_posters(tmdb_id, tvdb_id, show_details,
                                                         language_pref=language_pref, stop_when=poster_filter)

                        # Pick poster based on filter
                        poster = pick_poster(posters, poster_filter)
                        poster_fallback_action_used = None

                        # Poster fallback handling (skip_fallback, sent by the manual
                        # editors and Template Manager, never switches presets --
                        # same as the movie branch above)
                        if not poster and req.skip_fallback:
                            logger.info("[PREVIEW] skip_fallback=True — bypassing poster fallback, using first available poster")
                            poster = posters[0] if posters else None
                            poster_fallback_action_used = "continue"
                        elif not poster:
                            fallback_action = render_options.get("fallbackPosterAction") or "continue"
                            poster_fallback_action_used = fallback_action
                            fallback_poster_template = render_options.get("fallbackPosterTemplate")
                            fallback_poster_preset = render_options.get("fallbackPosterPreset")
                            if fallback_action == "template" and fallback_poster_template:
                                presets = load_presets()
                                tpl_presets = presets.get(fallback_poster_template, {}).get("presets", [])
                                fpreset = next((p for p in tpl_presets if p.get("id") == fallback_poster_preset), None) if fallback_poster_preset else None
                                if fpreset:
                                    # Use the fallback preset's season options if this is a season poster,
                                    # resolved against its own base options (season_options may be a sparse diff).
                                    if req.season_index is not None and "season_options" in fpreset:
                                        fp_opts = db.resolve_season_options(fpreset.get("options", {}), fpreset.get("season_options", {}))
                                        logger.debug("[PREVIEW] Using season_options from fallback preset")
                                    else:
                                        fp_opts = fpreset.get("options", {})
                                    render_options = merge_fallback_options(render_options, fp_opts)
                                    # NOTE: Don't update poster_filter here - we already tried with the original filter and failed
                                    # The fallback template will be used to render whatever poster we find below
                                    logo_preference = render_options.get("logo_preference") or render_options.get("logo_mode") or logo_preference
                                    logo_preference = map_logo_mode_to_preference(logo_preference)
                                    template_id = fallback_poster_template
                                    req.preset_id = fallback_poster_preset  # Update preset_id to match fallback
                                    logger.info("[PREVIEW] Applied poster fallback: %s/%s", fallback_poster_template, fallback_poster_preset)
                                    # After switching to fallback template, try to get ANY available poster
                                    poster = pick_poster(posters, "all")
                                    if poster:
                                        logger.info("[PREVIEW] Using fallback poster from TMDB after template switch")
                                else:
                                    logger.warning("[PREVIEW] Fallback poster preset '%s' not found for template '%s'", fallback_poster_preset, fallback_poster_template)
                            elif fallback_action == "skip":
                                raise HTTPException(status_code=400, detail="Poster fallback is set to skip (no poster found).")
                            else:  # continue
                                # Re-pick with "all" filter to get any available poster
                                poster = pick_poster(posters, "all")
                                if not poster:
                                    logger.warning("[PREVIEW] No posters available even with 'all' filter")

                        if poster:
                            background_url = poster.get("url")
                            logger.info("[PREVIEW] Picked TV show poster with filter='%s': %s", poster_filter, background_url)
                        else:
                            # If no season poster found, fall back to series poster as last resort
                            if req.season_index is not None:
                                logger.warning("[PREVIEW] No season %d poster found, falling back to series poster", req.season_index)
                                series_poster = pick_poster(ordered_series_posters, "all")  # Use "all" to get any poster
                                if series_poster:
                                    background_url = series_poster.get("url")
                                    logger.info("[PREVIEW] Using series poster as fallback: %s", background_url)
                                else:
                                    logger.warning("[PREVIEW] No valid TV show poster found (even series poster)")
                            else:
                                logger.warning("[PREVIEW] No valid TV show poster found (even after fallback)")
                    else:
                        # background_url is already a direct image URL (from frontend /select-poster)
                        logger.debug("[PREVIEW] Using pre-selected poster URL from frontend: %s", background_url[:100] if background_url else None)

                    # Fetch logos (always from series, not season-specific)
                    show_imgs = get_images_for_tv_show(tmdb_id, original_language)
                    logos = show_imgs.get("logos", [])

                    # Add TVDB logos if available
                    if tvdb_id and config_settings.TVDB_API_KEY:
                        try:
                            tvdb_imgs = tvdb_client.get_series_images(int(tvdb_id))
                            logos.extend(tvdb_imgs.get("logos", []))
                        except Exception as e:
                            logger.warning("[PREVIEW] Failed to fetch TVDB logos: %s", e)

                    # Add Fanart logos if available
                    if tvdb_id and config_settings.FANART_API_KEY:
                        try:
                            fanart_imgs = get_fanart_tv_images(int(tvdb_id))
                            logos.extend(fanart_imgs.get("logos", []))
                        except Exception as e:
                            logger.warning("[PREVIEW] Failed to fetch Fanart logos: %s", e)

                    # Pick logo based on preference (only if logo_mode is not 'none')
                    logo_mode = render_options.get("logo_mode", "first")
                    if not logo_url and logo_mode != "none":
                        logo = pick_logo(logos, logo_preference, white_logo_fallback, language_pref)
                        if logo:
                            logo_url = logo.get("url")
                            logger.info("[PREVIEW] Picked TV show logo with preference='%s': %s", logo_preference, logo_url)
                    elif logo_mode == "none":
                        logger.debug("[PREVIEW] Skipping TV show logo fetch because logo_mode='none'")
                else:
                    logger.warning("[PREVIEW] Could not find TMDB ID for TV show rating_key=%s%s, trying TVDB", rating_key, _dt)
                    # Fallback 1: Try TVDB if we have a tvdb_id
                    if tvdb_id and not background_url:
                        try:
                            logger.info("[PREVIEW] Trying TVDB poster lookup for tvdb_id=%s", tvdb_id)
                            tvdb_imgs = tvdb_client.get_series_images(int(tvdb_id))
                            tvdb_posters = tvdb_imgs.get("posters", [])
                            if tvdb_posters:
                                poster = pick_poster(tvdb_posters, poster_filter)
                                if poster:
                                    background_url = poster.get("url")
                                    logger.info("[PREVIEW] Using TVDB poster: %s", background_url)
                                else:
                                    # Try any poster
                                    background_url = tvdb_posters[0].get("url") if tvdb_posters else None
                                    if background_url:
                                        logger.info("[PREVIEW] Using first TVDB poster: %s", background_url)
                            # Also try to get logos from TVDB
                            tvdb_logos = tvdb_imgs.get("logos", [])
                            if tvdb_logos and not logo_url:
                                logo = pick_logo(tvdb_logos, logo_preference, white_logo_fallback, language_pref)
                                if logo:
                                    logo_url = logo.get("url")
                                    logger.info("[PREVIEW] Using TVDB logo: %s", logo_url)
                        except Exception as tvdb_err:
                            logger.warning("[PREVIEW] TVDB lookup failed: %s", tvdb_err)

                    # Fallback 2: the media server's own poster -- also treated as
                    # "not yet resolved" when background_url is still the
                    # frontend's own internal marker URL, same reasoning as
                    # the movie branch above.
                    if not background_url or "/api/movie/" in background_url or "/api/tv-show/" in background_url:
                        background_url = _media_server_poster_fallback(rating_key, is_tv=True)
            except Exception as e:
                logger.warning("[PREVIEW] TV show lookup failed: %s", e)
                # Fallback: the media server's own poster -- same
                # marker-URL-aware check as above.
                if rating_key and (not background_url or "/api/movie/" in background_url or "/api/tv-show/" in background_url):
                    background_url = _media_server_poster_fallback(rating_key, is_tv=True)

        # Final check: if we still don't have a background_url, raise a clear error.
        # Exception: the "kometa" template has no photo background at all (collections
        # have no TMDb/Fanart art source) — render_poster_image() synthesizes a flat-color
        # canvas from options.kometa_base_color instead, so an empty background_url here
        # is expected, not an error.
        if not background_url and template_id != "kometa":
            logger.error("[PREVIEW] No background URL available after all lookups (rating_key=%s%s, is_tv=%s)", rating_key, _dt, is_tv_show)
            raise HTTPException(status_code=400, detail="Could not find a poster image. Check that the item has a valid TMDB/TVDB ID or a poster on its media server.")

        # Inject real Plex media metadata (video_resolution, audio_codec, etc.)
        # for overlay badge rendering, plus tmdb_id/media_type for studio/
        # streaming-platform badges. Always inject when we have a rating_key,
        # because overlays can come from preset-linked configs OR explicit IDs.
        if rating_key:
            from ..config import inject_plex_media_metadata
            inject_plex_media_metadata(
                render_options, rating_key,
                tmdb_id=tmdb_id, is_tv=is_tv_show,
                log_prefix="[PREVIEW] ",
            )
        elif req.tmdb_id:
            # No media-server item (Template Manager's TMDb preview, the
            # editor's Poster API mode): give overlays the TMDb id so ratings,
            # lists, studio and release-date rules work, as Poster API renders do.
            meta = render_options.get("metadata") or {}
            meta.setdefault("tmdb_id", req.tmdb_id)
            meta.setdefault("media_type", "tv" if (req.is_tv or is_tv_show) else "movie")
            render_options["metadata"] = meta

        # A title card in the designer (pr-116 edits): its overlays are checked
        # against the picked episode's values (its own Maintainerr collections,
        # its season's data), as when the card is sent.
        card_server = render_options.pop("card_server_id", None)
        if template_id == "titlecard" and req.tmdb_id:
            has_overlays = bool(render_options.get("overlay_config_ids"))
            if not has_overlays and req.preset_id:
                try:
                    has_overlays = bool((db.get_preset("titlecard", req.preset_id) or {}).get("options", {})
                                        .get("overlay_config_ids"))
                except Exception:
                    has_overlays = False
            if has_overlays and render_options.get("season_number") not in (None, "") \
                    and render_options.get("episode_number") not in (None, ""):
                try:
                    from .. import title_card_overlays as tco
                    card_meta = tco.design_metadata(req.tmdb_id, int(render_options["season_number"]),
                                                    int(render_options["episode_number"]), card_server)
                    if card_meta:
                        render_options["metadata"] = {**(render_options.get("metadata") or {}), **card_meta}
                except Exception as e:
                    logger.debug("[PREVIEW] Episode values for the title card overlays: %s", e)

        # Thumb art (v1.9.136) draws only thumb art overlays: a thumb art preset
        # saved from a poster preset can still list poster ones, never drawn on
        # thumb art when it's sent.
        if template_id in ("thumbart", "backdrop") and render_options.get("overlay_config_ids"):
            from ..batch_art import thumb_shaped
            keep = thumb_shaped([str(i) for i in render_options.get("overlay_config_ids") or [] if i])
            render_options["overlay_config_ids"] = keep
            render_options["overlay_config_ids_below"] = [i for i in render_options.get("overlay_config_ids_below") or []
                                                          if i in keep]

        # Pass preset_id so the template renderer can look up linked overlay configs
        if req.preset_id:
            render_options["preset_id"] = req.preset_id
        # v1.9.162: collection posters (and Simposter collection presets) never get overlays.
        if getattr(req, "is_collection", False) or template_id == "collection":
            from ..overlay_engine import without_overlays
            render_options = without_overlays(render_options)

        logo_mode_val = render_options.get("logo_mode", "first")
        effective_logo_url = None if logo_mode_val == "none" else logo_url

        # v1.9.152: the log line splits the time into choosing the art and drawing.
        draw_start = time.perf_counter()
        # Use overlay cache only if we have a background_url (can't use cache when fetching from TMDb)
        if req.preset_id and background_url:
            img = render_with_overlay_cache(
                template_id,
                req.preset_id,
                background_url,
                effective_logo_url,
                render_options,
                use_cache=use_overlay_cache,
            )
        else:
            img = render_poster_image(
                template_id,
                background_url,
                effective_logo_url,
                render_options,
            )

        now = time.perf_counter()
        elapsed_ms = (now - start_time) * 1000
        logger.info(
            "[PREVIEW] Render time %.1f ms (choosing art %.0f ms, drawing %.0f ms) template=%s preset=%s cache=%s",
            elapsed_ms,
            (draw_start - start_time) * 1000,
            (now - draw_start) * 1000,
            template_id,
            req.preset_id or "none",
            "on" if use_overlay_cache else "off",
        )
    except HTTPException:
        raise  # e.g. "Could not find a poster image" -- keep its own message
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid background image.")
    except Exception:
        logger.exception("Preview render failed")
        raise HTTPException(status_code=500, detail="Preview failed.")

    buf = BytesIO()
    # Get JPEG quality from settings
    quality = 95
    try:
        if ui_settings_data and "imageQuality" in ui_settings_data:
            quality = ui_settings_data["imageQuality"].get("jpgQuality", 95)
        elif ui_settings_data is None:
            from .. import database as db
            ui_settings_data = db.get_ui_settings()
            if ui_settings_data and "imageQuality" in ui_settings_data:
                quality = ui_settings_data["imageQuality"].get("jpgQuality", 95)
    except (ImportError, AttributeError, KeyError, sqlite3.Error) as e:
        logger.debug("Failed to load image quality settings: %s", e)
    img.convert("RGB").save(buf, "JPEG", quality=quality, subsampling=0)

    import base64
    return {"image_base64": base64.b64encode(buf.getvalue()).decode()}
