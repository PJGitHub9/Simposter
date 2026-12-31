# backend/api/presets.py
import json
from pathlib import Path
from typing import Any
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Body

from ..preset_compact import COMPACT_VERSION, compact_options, expand_payload
from ..config import load_presets, save_presets, USER_PRESETS_PATH, logger, settings
from ..schemas import PresetAddOverlaysRequest, PresetDeleteRequest, PresetSaveRequest
from pydantic import BaseModel
from .. import database as db
from .template_manager import _get_fallback_settings
from ..middleware.validation import validate_preset_id

router = APIRouter()


def _apply_global_template_defaults(options: dict) -> dict:
    """
    Fill missing template selection defaults (poster_filter, logo_mode, logo source)
    from the global template preferences. Does not override values that are already set.
    """
    opts = dict(options or {})
    try:
        global_defaults = _get_fallback_settings()
    except Exception as e:
        logger.warning("[PRESETS] Could not load global template defaults: %s", e)
        global_defaults = {}

    poster_filter = global_defaults.get("poster_filter")
    logo_mode = global_defaults.get("logo_mode")
    logo_source = global_defaults.get("logo_source")

    if poster_filter is not None and "poster_filter" not in opts:
        opts["poster_filter"] = poster_filter
    if logo_mode is not None and "logo_mode" not in opts:
        opts["logo_mode"] = logo_mode
    # Support both camelCase and snake_case; prefer camelCase used in existing options
    if logo_source is not None and "logoSource" not in opts and "logo_source" not in opts:
        opts["logoSource"] = logo_source

    return opts


# Templates whose presets never show in a poster picker (v1.9.161).
NOT_POSTER_TEMPLATES = ("thumbart", "titlecard", "backdrop", "collection")


@router.get("/presets")
def api_presets(include_thumb: bool = False):
    """Get all presets, reading from database with JSON fallback.

    Thumb art presets (template "thumbart", v1.9.77) are left out unless
    include_thumb=1: every poster picker lists this response's templates, and
    a thumb art preset isn't a poster preset. The same goes for title card,
    backdrop and Simposter collection presets (v1.9.161)."""
    data = _api_presets_all()
    if not include_thumb and isinstance(data, dict):
        data = {k: v for k, v in data.items() if k not in NOT_POSTER_TEMPLATES}
    return data


def _api_presets_all():
    try:
        # Try database first
        data = db.get_all_presets()

        # If database is empty, try loading from JSON
        if not data:
            presets_file = Path(USER_PRESETS_PATH)
            if presets_file.exists():
                logger.info("[PRESETS] Loading from JSON file for migration")
                data = load_presets()
                # Migrate to database
                for template_id, template_data in data.items():
                    if "presets" in template_data:
                        for preset in template_data["presets"]:
                            db.save_preset(
                                template_id,
                                preset["id"],
                                preset.get("name", preset["id"]),
                                preset.get("options", {})
                            )
                logger.info("[PRESETS] Migrated designs to database")

                # Backup JSON file
                backup_path = presets_file.with_suffix(".json.migrated")
                presets_file.replace(backup_path)  # rename() fails on Windows if an old backup exists
                logger.info(f"[PRESETS] Backed up presets.json as {backup_path}")

                # Return migrated data
                return db.get_all_presets()
            else:
                # No presets found, return defaults from JSON fallback
                return load_presets()

        return data
    except Exception as e:
        logger.error(f"[PRESETS] Error loading designs: {e}")
        # Fallback to JSON-based loading
        return load_presets()


def _slugify_preset_name(name: str) -> str:
    """Turn a display name into a preset id — same charset validate_preset_id() allows."""
    import re as _re
    slug = _re.sub(r"\s+", "-", name.strip())
    slug = _re.sub(r"[^a-zA-Z0-9_-]", "", slug)
    return slug.lower() or "preset"


# Built-in starter presets offered during onboarding (fire-and-forget import on the
# wizard's finish step — see OnboardingModal.vue's importDefaultPreset()). Never applied
# to an existing install automatically outside of onboarding; a returning user who already
# has presets never sees this endpoint called.
#
# "simposter-main" (uniformlogo) is this project's own reference preset (previously named
# "pj" during development) — the one shown as "Default" in the onboarding preview card.
# "budget-daps", "textless-border", and "stock-poster" are alternate uniformlogo looks;
# "Plex-Requests" and "LEAVING-SOON" are Kometa Creator presets for the two most common
# Overlay-style collection use cases. All six ship together so a new user's Template
# Manager isn't empty on first run.
_DEFAULT_PRESETS_TEMPLATE: dict = {
    "kometa": {
        "presets": [
            {
                "name": "Plex-Requests",
                "options": {
                    "kometa_base_color": "#26497f",
                    "kometa_white_wash": False,
                    "kometa_logo_width": 1500,
                    "kometa_logo_offset_y": -500,
                    "kometa_texture_url": "",
                    "matte_height_ratio": 0,
                    "fade_height_ratio": 0,
                    "top_matte_height_ratio": 0,
                    "top_fade_height_ratio": 0,
                    "kometa_center_fade_strength": 0.85,
                    "grain_amount": 0,
                    "border_enabled": False,
                    "border_px": 0,
                    "border_color": "#ffffff",
                    "text_overlay_enabled": True,
                    "custom_text": "Collection Name",
                    "font_family": "Arimo",
                    "font_size": 195,
                    "text_color": "#ffffff",
                    "position_y": 0.7833333333333333,
                    "letter_spacing": 0,
                    "poster_filter": "all",
                    "logo_mode": "first",
                    "logoSource": "tmdb_fanart",
                    "kometa_logo_url": "https://raw.githubusercontent.com/Kometa-Team/Defaults-Image-Creation/main/create_defaults/logos_chart/Plex.png",
                    "shadow_enabled": False,
                },
                "season_options": {
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "position_y": 0.85,
                    "letter_spacing": 1,
                    "logo_mode": "none",
                    "shadow_enabled": False,
                    "shadow_blur": 0,
                },
            },
            {
                "name": "LEAVING-SOON",
                "options": {
                    "kometa_base_color": "#CD1A20",
                    "kometa_white_wash": False,
                    "kometa_logo_width": 1500,
                    "kometa_logo_offset_y": -500,
                    "kometa_texture_url": "",
                    "matte_height_ratio": 0,
                    "fade_height_ratio": 0,
                    "top_matte_height_ratio": 0,
                    "top_fade_height_ratio": 0,
                    "kometa_center_fade_strength": 0.85,
                    "grain_amount": 0,
                    "border_enabled": False,
                    "border_px": 0,
                    "border_color": "#ffffff",
                    "text_overlay_enabled": True,
                    "custom_text": "MOVIES LEAVING SOON",
                    "font_family": "Arimo",
                    "font_size": 250,
                    "text_color": "#ffffff",
                    "position_y": 0.7833333333333333,
                    "letter_spacing": 0,
                    "poster_filter": "all",
                    "logo_mode": "first",
                    "logoSource": "tmdb_fanart",
                    "kometa_logo_url": "https://raw.githubusercontent.com/Kometa-Team/Defaults-Image-Creation/main/create_defaults/logos_chart/Plex.png",
                    "shadow_enabled": False,
                },
                "season_options": {
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "position_y": 0.85,
                    "letter_spacing": 1,
                    "logo_mode": "none",
                    "shadow_enabled": False,
                    "shadow_blur": 0,
                },
            },
        ]
    },
    "uniformlogo": {
        "presets": [
            {
                "name": "simposter-main",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": -0.04,
                    "matte_height_ratio": 0.22,
                    "fade_height_ratio": 0.21,
                    "vignette_strength": 0.03,
                    "grain_amount": 0.22,
                    "logo_scale": 0.45,
                    "logo_offset": 0.88,
                    "uniform_logo_max_w": 1282,
                    "uniform_logo_max_h": 352,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.83,
                    "uniform_logo_h_align": "center",
                    "uniform_logo_v_align": "center",
                    "border_enabled": False,
                    "border_px": 14,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "textless",
                    "logo_preference": "white",
                    "logo_mode": "original",
                    "logo_hex": "#4b5efc",
                    "text_overlay_enabled": False,
                    "custom_text": "",
                    "font_family": "Arial",
                    "font_size": 120,
                    "font_weight": "700",
                    "text_color": "#ffffff",
                    "text_align": "center",
                    "text_transform": "uppercase",
                    "letter_spacing": 2,
                    "line_height": 1.2,
                    "position_y": 0.75,
                    "shadow_enabled": False,
                    "shadow_blur": 10,
                    "shadow_offset_x": 0,
                    "shadow_offset_y": 4,
                    "shadow_color": "#000000",
                    "shadow_opacity": 0.8,
                    "stroke_enabled": False,
                    "stroke_width": 4,
                    "stroke_color": "#000000",
                    "logoSource": "tmdb_fanart",
                    "fallbackPosterAction": "template",
                    "fallbackPosterTemplate": "uniformlogo",
                    "fallbackPosterPreset": "stock-poster",
                    "fallbackLogoAction": "template",
                    "fallbackLogoTemplate": "uniformlogo",
                    "fallbackLogoPreset": "stock-poster",
                },
                "season_options": {
                    "logo_mode": "none",
                    "text_overlay_enabled": True,
                    "custom_text": "{season}",
                    "font_family": "Arimo",
                    "font_size": 150,
                    "letter_spacing": 0,
                    "position_y": 0.85,
                    "shadow_enabled": False,
                    "shadow_blur": 0,
                },
            },
            {
                "name": "budget-daps",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": 0,
                    "matte_height_ratio": 0.09,
                    "fade_height_ratio": 0.1,
                    "vignette_strength": 0.1,
                    "grain_amount": 0,
                    "logo_scale": 0.45,
                    "logo_offset": 0.86,
                    "uniform_logo_max_w": 1523,
                    "uniform_logo_max_h": 360,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.91,
                    "border_enabled": False,
                    "border_px": 11,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "textless",
                    "logo_preference": "white",
                    "logo_mode": "none",
                    "logo_hex": "#ffffff",
                    "text_overlay_enabled": True,
                    "custom_text": "{title}",
                    "font_family": "Arimo",
                    "font_size": 128,
                    "font_weight": "700",
                    "text_color": "#ffffff",
                    "text_align": "center",
                    "text_transform": "uppercase",
                    "letter_spacing": 0,
                    "line_height": 1.1,
                    "position_y": 0.83,
                    "shadow_enabled": False,
                    "shadow_blur": 10,
                    "shadow_offset_x": 0,
                    "shadow_offset_y": 4,
                    "shadow_color": "#000000",
                    "shadow_opacity": 0.8,
                    "stroke_enabled": True,
                    "stroke_width": 7,
                    "stroke_color": "#000000",
                    "logoSource": "tmdb_fanart",
                    "uniform_logo_h_align": "center",
                    "uniform_logo_v_align": "center",
                    "top_matte_height_ratio": 0.01,
                    "top_fade_height_ratio": 0.04,
                    "uniform_logo_shadow_enabled": False,
                    "uniform_logo_shadow_opacity": 60,
                    "uniform_logo_shadow_angle": -45,
                    "uniform_logo_shadow_distance": 8,
                    "uniform_logo_shadow_size": 15,
                    "uniform_logo_shadow_color": "#000000",
                    "text_bbox_enabled": True,
                },
                "season_options": {
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "letter_spacing": 1,
                    "position_y": 0.85,
                    "shadow_blur": 0,
                    "shadow_enabled": False,
                },
            },
            {
                "name": "budget-mm2k",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": 0,
                    "matte_height_ratio": 0.15,
                    "fade_height_ratio": 0.15,
                    "top_matte_height_ratio": 0.01,
                    "top_fade_height_ratio": 0.04,
                    "vignette_strength": 0.1,
                    "grain_amount": 0,
                    "logo_scale": 0.45,
                    "logo_offset": 0.86,
                    "uniform_logo_max_w": 1523,
                    "uniform_logo_max_h": 360,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.91,
                    "uniform_logo_h_align": "center",
                    "uniform_logo_v_align": "center",
                    "uniform_logo_shadow_enabled": False,
                    "uniform_logo_shadow_opacity": 60,
                    "uniform_logo_shadow_angle": -45,
                    "uniform_logo_shadow_distance": 8,
                    "uniform_logo_shadow_size": 15,
                    "uniform_logo_shadow_color": "#000000",
                    "border_enabled": True,
                    "border_px": 26,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "textless",
                    "logo_preference": "white",
                    "logo_mode": "none",
                    "logo_hex": "#ffffff",
                    "text_overlay_enabled": True,
                    "custom_text": "{title}",
                    "font_family": "Arial Bold",
                    "font_size": 150,
                    "font_weight": "700",
                    "text_color": "#ffffff",
                    "text_align": "center",
                    "text_transform": "uppercase",
                    "letter_spacing": 0,
                    "line_height": 1.1,
                    "position_y": 0.83,
                    "shadow_enabled": False,
                    "shadow_blur": 10,
                    "shadow_offset_x": 0,
                    "shadow_offset_y": 4,
                    "shadow_color": "#000000",
                    "shadow_opacity": 0.8,
                    "stroke_enabled": False,
                    "stroke_width": 7,
                    "stroke_color": "#000000",
                    "text_bbox_enabled": True,
                    "text_box_max_w": 1800,
                    "text_box_max_h": 551,
                    "text_box_offset_x": 0.5,
                    "text_box_offset_y": 0.84,
                    "text_box_h_align": "center",
                    "text_box_v_align": "center",
                    "logoSource": "tmdb_fanart",
                },
                "season_options": {
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "letter_spacing": 1,
                    "position_y": 0.85,
                    "shadow_blur": 0,
                },
            },
            {
                "name": "budget-cl2k",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": 0,
                    "matte_height_ratio": 0.15,
                    "fade_height_ratio": 0.15,
                    "top_matte_height_ratio": 0.01,
                    "top_fade_height_ratio": 0.04,
                    "vignette_strength": 0.1,
                    "grain_amount": 0,
                    "logo_scale": 0.45,
                    "logo_offset": 0.86,
                    "uniform_logo_max_w": 1600,
                    "uniform_logo_max_h": 400,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.84,
                    "uniform_logo_h_align": "center",
                    "uniform_logo_v_align": "center",
                    "uniform_logo_shadow_enabled": False,
                    "uniform_logo_shadow_opacity": 60,
                    "uniform_logo_shadow_angle": -45,
                    "uniform_logo_shadow_distance": 8,
                    "uniform_logo_shadow_size": 15,
                    "uniform_logo_shadow_color": "#000000",
                    "border_enabled": True,
                    "border_px": 26,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "textless",
                    "logo_preference": "white",
                    "logo_mode": "original",
                    "logo_hex": "#ffffff",
                    "text_overlay_enabled": False,
                    "custom_text": "",
                    "font_family": "Arial Bold",
                    "font_size": 150,
                    "font_weight": "700",
                    "text_color": "#ffffff",
                    "text_align": "center",
                    "text_transform": "uppercase",
                    "letter_spacing": 0,
                    "line_height": 1.1,
                    "position_y": 0.83,
                    "shadow_enabled": False,
                    "shadow_blur": 10,
                    "shadow_offset_x": 0,
                    "shadow_offset_y": 4,
                    "shadow_color": "#000000",
                    "shadow_opacity": 0.8,
                    "stroke_enabled": False,
                    "stroke_width": 7,
                    "stroke_color": "#000000",
                    "text_bbox_enabled": True,
                    "text_box_max_w": 1800,
                    "text_box_max_h": 551,
                    "text_box_offset_x": 0.5,
                    "text_box_offset_y": 0.84,
                    "text_box_h_align": "center",
                    "text_box_v_align": "center",
                    "logoSource": "tmdb_fanart",
                },
                "season_options": {
                    "top_matte_height_ratio": 0,
                    "top_fade_height_ratio": 0,
                    "text_overlay_enabled": True,
                    "custom_text": "{season}",
                    "font_size": 100,
                    "font_weight": "400",
                    "letter_spacing": 1,
                    "position_y": 0.85,
                    "shadow_blur": 0,
                    "text_box_max_h": 150,
                    "text_box_offset_y": 0.97,
                },
            },
            {
                "name": "textless-border",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": 0,
                    "matte_height_ratio": 0,
                    "fade_height_ratio": 0,
                    "vignette_strength": 0,
                    "grain_amount": 0,
                    "logo_scale": 0.45,
                    "logo_offset": 0.21,
                    "uniform_logo_max_w": 500,
                    "uniform_logo_max_h": 200,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.78,
                    "border_enabled": True,
                    "border_px": 13,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "textless",
                    "logo_preference": "first",
                    "logo_mode": "none",
                    "logo_hex": "#ffffff",
                    "shadow_enabled": False,
                },
                "season_options": {
                    "text_overlay_enabled": True,
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "shadow_enabled": False,
                    "shadow_blur": 0,
                    "letter_spacing": 1,
                    "position_y": 0.85,
                },
            },
            {
                "name": "stock-poster",
                "options": {
                    "poster_zoom": 1,
                    "poster_shift_y": 0,
                    "matte_height_ratio": 0,
                    "fade_height_ratio": 0,
                    "vignette_strength": 0,
                    "grain_amount": 0,
                    "logo_scale": 0.2,
                    "logo_offset": 0.75,
                    "uniform_logo_max_w": 500,
                    "uniform_logo_max_h": 200,
                    "uniform_logo_offset_x": 0.5,
                    "uniform_logo_offset_y": 0.78,
                    "border_enabled": False,
                    "border_px": 12,
                    "border_color": "#ffffff",
                    "overlay_file": "",
                    "overlay_opacity": 0.4,
                    "overlay_mode": "screen",
                    "poster_filter": "text",
                    "logo_preference": "first",
                    "logo_mode": "none",
                    "logo_hex": "#ffffff",
                    "shadow_enabled": False,
                },
                "season_options": {
                    "poster_filter": "textless",
                    "text_overlay_enabled": False,
                    "custom_text": "{season}",
                    "font_family": "Arial",
                    "font_size": 150,
                    "font_weight": "700",
                    "text_color": "#ffffff",
                    "text_align": "center",
                    "text_transform": "uppercase",
                    "letter_spacing": 1,
                    "line_height": 1.2,
                    "position_y": 0.85,
                    "shadow_enabled": False,
                    "shadow_blur": 0,
                    "shadow_offset_x": 0,
                    "shadow_offset_y": 4,
                    "shadow_color": "#000000",
                    "shadow_opacity": 0.8,
                    "stroke_enabled": False,
                    "stroke_width": 4,
                    "stroke_color": "#000000",
                },
            },
        ]
    },
}


def _prefetch_preset_fonts(payload: dict, extra_fonts, all_asset_fonts: bool = False) -> None:
    """Download, in the background, the fonts the imported presets use plus any
    listed under "_fonts" (the Simposter defaults' starter set), so they're
    ready before the first render. Only fonts Simposter knows how to fetch
    (Kometa's open fonts, and an open look-alike for Arial) are downloaded."""
    names = [str(n) for n in (extra_fonts or []) if isinstance(n, str)]
    for tpl_data in payload.values():
        if not isinstance(tpl_data, dict):
            continue
        for preset in tpl_data.get("presets", []) or []:
            if not isinstance(preset, dict):
                continue
            for opts in (preset.get("options") or {}, preset.get("season_options") or {}):
                if isinstance(opts, dict) and isinstance(opts.get("font_family"), str):
                    names.append(opts["font_family"])
    if not names and not all_asset_fonts:
        return

    def _run():
        try:
            from ..templates.universal import prefetch_fonts, prefetch_all_asset_fonts
            prefetch_fonts(names)
            if all_asset_fonts:
                prefetch_all_asset_fonts()
        except Exception as e:
            logger.debug("[PRESETS] Font download failed: %s", e)

    import threading
    threading.Thread(target=_run, name="preset-font-prefetch", daemon=True).start()


# Default presets live in the simposter-assets repo (presets/defaults.json), so
# new or updated defaults ship without a release. Read at most every 10 minutes,
# the last good copy kept in config/cache/default_presets.json, and the
# presets above used when neither is available. A preset may set "min_version"
# when it uses an option older versions don't have: an older install keeps
# the bundled preset of the same name instead (or skips it).
_DEFAULTS_URL = "https://raw.githubusercontent.com/PJGitHub9/simposter-assets/main/presets/defaults.json"
_DEFAULTS_MAX_AGE = 600
_DEFAULTS_MAX_BYTES = 2 * 1024 * 1024
_defaults_lock = __import__("threading").Lock()
_defaults_remote: Optional[dict] = None
_defaults_checked = 0.0


def _defaults_cache_file() -> Path:
    d = Path(settings.CONFIG_DIR) / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d / "default_presets.json"


def _valid_defaults(data: Any) -> bool:
    templates = data.get("templates") if isinstance(data, dict) else None
    return isinstance(templates, dict) and any(
        isinstance(t, dict) and isinstance(t.get("presets"), list) and t["presets"] for t in templates.values()
    )


def _remote_defaults(refresh: bool = False) -> Optional[dict]:
    """presets/defaults.json from simposter-assets, else the last good copy."""
    import time
    global _defaults_remote, _defaults_checked
    with _defaults_lock:
        if _defaults_remote is None:
            try:
                data = json.loads(_defaults_cache_file().read_text(encoding="utf-8"))
                _defaults_remote = data if _valid_defaults(data) else None
            except Exception:
                _defaults_remote = None
        now = time.time()
        if refresh or now - _defaults_checked > _DEFAULTS_MAX_AGE:
            _defaults_checked = now
            try:
                import requests
                from ..config import EXTERNAL_IMAGE_FETCH_HEADERS
                r = requests.get(_DEFAULTS_URL, headers=EXTERNAL_IMAGE_FETCH_HEADERS, timeout=10)
                r.raise_for_status()
                if len(r.content) > _DEFAULTS_MAX_BYTES:
                    raise ValueError("defaults.json is larger than 2 MB")
                data = r.json()
                if not _valid_defaults(data):
                    raise ValueError("defaults.json has no designs")
                _defaults_cache_file().write_text(json.dumps(data), encoding="utf-8")
                _defaults_remote = data
            except Exception as e:
                logger.debug("[PRESETS] Couldn't fetch default designs from simposter-assets: %s", e)
        return _defaults_remote


def _too_new(preset: dict) -> bool:
    needed = str(preset.get("min_version") or "").strip()
    if not needed:
        return False
    try:
        from .version_info import parse_version
        current = db.get_app_version()
        return current != "unknown" and parse_version(needed) > parse_version(current)
    except Exception:
        return False


def _default_preset_entry(preset: dict) -> dict:
    entry = {
        "id": preset.get("id") or _slugify_preset_name(preset["name"]),
        "name": preset["name"],
        "options": preset.get("options") or {},
    }
    if preset.get("season_options"):
        entry["season_options"] = preset["season_options"]
    from ..simposter_assets import asset_url
    preview = asset_url(preset.get("preview"))
    if preview:
        entry["preview_url"] = preview  # shown by the setup wizard; ignored on import
    return entry


def build_default_presets(refresh: bool = False) -> dict:
    """The default presets in import format, from simposter-assets when
    available. Also used by onboarding and Template Manager's import."""
    remote = _remote_defaults(refresh)
    source = "simposter-assets" if remote else "built-in"
    templates = (remote or {}).get("templates") or {}
    result: dict = {"_source": source}
    from ..templates.universal import STARTER_FONTS
    fonts = list(STARTER_FONTS)
    for name in (remote or {}).get("fonts") or []:
        if isinstance(name, str) and name not in fonts:
            fonts.append(name)
    result["_fonts"] = fonts           # downloaded on import (api_presets_import)
    result["_asset_fonts"] = True      # ...and the rest of simposter-assets' fonts
    if remote and isinstance(remote.get("_overlays"), dict):
        result["_overlays"] = remote["_overlays"]  # overlays the presets use (overlay_bundle)
    for template_id in list(_DEFAULT_PRESETS_TEMPLATE) + [t for t in templates if t not in _DEFAULT_PRESETS_TEMPLATE]:
        bundled = {p["name"]: p for p in (_DEFAULT_PRESETS_TEMPLATE.get(template_id) or {}).get("presets", [])}
        chosen = []
        source_presets = (templates.get(template_id) or {}).get("presets") if remote else None
        if source_presets is None:
            source_presets = list(bundled.values())
        for preset in source_presets:
            if not isinstance(preset, dict) or not preset.get("name"):
                continue
            if _too_new(preset):
                if preset["name"] in bundled:
                    chosen.append(_default_preset_entry(bundled[preset["name"]]))
                continue
            chosen.append(_default_preset_entry(preset))
        if chosen:
            result[template_id] = {"presets": chosen}
    return result


@router.get("/presets/default-template")
def api_presets_default_template(refresh: bool = False):
    """The starter presets for onboarding and Template Manager's "Import
    Simposter defaults" (never applied automatically). From simposter-assets
    presets/defaults.json, the bundled ones as fallback."""
    return build_default_presets(refresh)


def _attach_overlays(export: dict, raw_entries: list) -> dict:
    """Add the overlay configs (and their asset files) the exported presets use,
    under "_overlays", so the presets render the same after importing elsewhere."""
    from ..overlay_bundle import bundle_for_presets
    bundle = bundle_for_presets(raw_entries)
    if bundle:
        export["_overlays"] = bundle
    return export


def _selected_presets(keys: Optional[list]) -> dict:
    """All presets, or only the given [{template_id, preset_id}] ones."""
    data = db.get_all_presets()
    if not keys:
        return data
    wanted = {(str(k.get("template_id")), str(k.get("preset_id"))) for k in keys if isinstance(k, dict)}
    out: dict = {}
    for template_id, tdata in data.items():
        picked = [p for p in tdata.get("presets", []) if (template_id, str(p.get("id"))) in wanted]
        if picked:
            out[template_id] = {"presets": picked}
    return out


# Kinds that never use season settings (thumb art, title cards, collection
# art): exports leave their season_options out (v1.9.118). Rendering already
# ignores them for these kinds; they were leftovers from the poster preset a
# thumb art / title card preset was started from.
_NO_SEASON_TEMPLATES = ("thumbart", "titlecard", "kometa", "backdrop", "collection")


def _full_export(data: dict) -> dict:
    raw_entries = [p for tdata in data.values() for p in tdata.get("presets", [])]
    export: dict = {}
    for template_id, tdata in data.items():
        # Strip internal IDs — export is name+options only
        drop = {"id", "season_options"} if template_id in _NO_SEASON_TEMPLATES else {"id"}
        export[template_id] = {"presets": [{k: v for k, v in p.items() if k not in drop} for p in tdata.get("presets", [])]}
    return _attach_overlays(export, raw_entries)


@router.get("/presets/export")
def api_presets_export():
    """Export all presets — IDs are internal and excluded; import generates fresh ones.
    Overlay configs the presets use are included under "_overlays"."""
    try:
        return _full_export(db.get_all_presets())
    except Exception as e:
        logger.error(f"[PRESETS] Error exporting designs: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't export the designs. The log has the details.")


def _compact_options(opts: dict) -> dict:
    """Leave out options equal to the renderer's own default (preset_compact.py)."""
    return compact_options(opts)


def _compact_export(data: dict) -> dict:
    raw_entries = [p for tdata in data.values() for p in tdata.get("presets", [])]
    compact: dict = {}
    for template_id, tdata in data.items():
        compact_presets = []
        for preset in tdata.get("presets", []):
            raw_options = preset.get("options", {})
            opts = _compact_options(raw_options)
            # Diff against the raw (uncompacted) options, not the global defaults — a
            # season field's fallback is "inherit from this preset's options" via
            # resolve_season_options(), not "fall back to the factory default," so it
            # must not be stripped just because it happens to equal _PRESET_DEFAULTS.
            season_diff = db.diff_season_options(raw_options, preset.get("season_options") or {})
            # id is intentionally omitted — import will generate a fresh one to avoid conflicts
            entry: dict = {"name": preset["name"], "options": opts}
            if season_diff and template_id not in _NO_SEASON_TEMPLATES:
                entry["season_options"] = season_diff
            compact_presets.append(entry)
        compact[template_id] = {"presets": compact_presets}
    # Import puts the left-out values back (preset_compact.expand_payload).
    compact["_compact"] = COMPACT_VERSION
    return _attach_overlays(compact, raw_entries)


@router.get("/presets/export-compact")
def api_presets_export_compact():
    """Export presets for sharing — defaults stripped from options, internal IDs omitted,
    season_options reduced to only the fields that differ from options."""
    try:
        return _compact_export(db.get_all_presets())
    except Exception as e:
        logger.error(f"[PRESETS] Error exporting compact designs: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't export. The log has the details.")


@router.post("/presets/export-selected")
def api_presets_export_selected(req: dict = Body(...)):
    """Export only the given presets ({"keys": [{template_id, preset_id}], "compact": bool}),
    with the overlay configs they use."""
    try:
        data = _selected_presets(req.get("keys") or [])
        return _compact_export(data) if req.get("compact") else _full_export(data)
    except Exception as e:
        logger.error(f"[PRESETS] Error exporting selected designs: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't export. The log has the details.")


def _generate_overlay_caches_async(payload: dict) -> None:
    """Build the overlay effect cache for every imported preset with an id, in a
    background thread."""
    targets = []
    for template_id, tpl_data in payload.items():
        presets_list = tpl_data.get("presets", []) if isinstance(tpl_data, dict) else []
        for preset in presets_list:
            if isinstance(preset, dict) and preset.get("id"):
                targets.append((template_id, preset["id"]))
    if not targets:
        return

    def _run():
        try:
            from ..overlay_cache import refresh_preset
            refreshed = 0
            for template_id, preset_id in targets:
                try:
                    refreshed += 1 if refresh_preset(template_id, preset_id) else 0
                except Exception as err:
                    logger.warning(f"[PRESETS] Overlay cache for '{preset_id}' failed: {err}")
            if refreshed:
                logger.info(f"[PRESETS] Generated overlay cache for {refreshed} imported preset(s)")
        except Exception as overlay_batch_err:
            logger.warning(f"[PRESETS] Overlay cache generation for imported designs failed: {overlay_batch_err}")

    import threading
    threading.Thread(target=_run, name="preset-overlay-cache", daemon=True).start()


# Plain def (not async): FastAPI runs it in a worker thread, so file writes in
# restore_bundle()/merge_presets() never block other requests.
@router.post("/presets/import")
def api_presets_import(payload: dict = Body(...), keep_existing: bool = False):
    """
    Import presets from JSON (merges with existing presets).
    Expected shape matches /presets: { template_id: { presets: [{id,name,options}, ...] } }
    """
    try:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON payload")

        payload = dict(payload)
        extra_fonts = payload.pop("_fonts", None)
        all_asset_fonts = bool(payload.pop("_asset_fonts", False))
        overlays = payload.pop("_overlays", None)
        compact_version = payload.pop("_compact", None)
        restored_overlays = 0
        if isinstance(overlays, dict):
            from ..overlay_bundle import restore_bundle, remap_options
            remap = restore_bundle(overlays, replace=False)
            restored_overlays = len(overlays.get("configs") or [])
            if remap:
                for tpl_data in payload.values():
                    if not isinstance(tpl_data, dict):
                        continue
                    for preset in tpl_data.get("presets", []) or []:
                        if isinstance(preset, dict):
                            preset["options"] = remap_options(preset.get("options") or {}, remap)
                            if preset.get("season_options"):
                                preset["season_options"] = remap_options(preset["season_options"], remap)
        # Drop any other non-template keys (future metadata like "_simposter").
        payload = {k: v for k, v in payload.items() if not str(k).startswith("_")}
        if compact_version is not None:
            payload = expand_payload(payload, compact_version)

        # keep_existing (v1.9.139): presets that already exist are left as they are
        # (the setup wizard and the v2 tour, so your edits to a starter preset stay).
        db.merge_presets(payload, keep_existing=keep_existing)
        logger.info("[PRESETS] Imported and merged designs from JSON")
        _prefetch_preset_fonts(payload, extra_fonts, all_asset_fonts)

        # Real root cause found while investigating a reported "every render of
        # the default 'simposter-main' preset takes 10+ seconds" — this import
        # path never generates the overlay cache the way api_save_preset() does,
        # so every preset imported here (onboarding's default-preset import,
        # Template Manager's "Import Simposter defaults", a shared-preset-file
        # import) permanently fell back to the slow full-render path forever,
        # until a user happened to manually re-save that exact preset once.
        # rendering.render_with_overlay_cache() now self-heals a missing cache on
        # its own (see that function's own comment), but generating it proactively
        # here as well means the *first* render of a freshly-imported preset is
        # already fast, not just every one after it. Only covers entries that
        # already carry an explicit `id` in the payload (the default-template
        # import always does, via _slugify_preset_name()) -- the id
        # merge_presets() assigns for an id-less "shared/compact" import isn't
        # returned from that call, so those still rely purely on self-heal.
        # Runs in a background thread: on a slow CPU each preset's effect layer
        # can take over a minute, and doing it before replying made the request
        # time out in the browser (onboarding showed "Failed to import preset"
        # although the import had worked). A render before it finishes builds
        # the missing layer itself.
        _generate_overlay_caches_async(payload)

        return {"message": "Designs imported and merged", "overlay_configs": restored_overlays}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PRESETS] Error importing designs: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't import the designs. The log has the details.")


@router.post("/presets/save")
def api_save_preset(req: PresetSaveRequest):
    """Save a preset to the database and generate overlay cache."""
    from ..config import settings

    template_id = req.template_id or "uniformlogo"
    preset_id = validate_preset_id(req.preset_id)
    if template_id in ("thumbart", "titlecard", "backdrop"):
        # Designed on the Thumb canvas: stored that way (canvas.for_template), no season settings.
        req.options = {**(req.options or {}), "canvas_mode": "thumb", "canvas_native": True}
        req.season_options = None
    elif template_id == "collection":
        # Collection posters have no seasons (v1.9.161) and no overlays (v1.9.162).
        req.season_options = None
        req.options = {**(req.options or {}), "overlay_config_ids": [], "overlay_config_ids_below": []}
    # Keep season_options as None when not provided — db.save_preset will preserve the existing value
    season_options = req.season_options

    # Merge with existing preset options so fields not managed by the EditorPane
    # (fallback rules, overlayConfigId, logoSource, etc.) survive a slider-only save.
    # New values from req.options take precedence; existing unknowns are preserved.
    existing = db.get_preset(template_id, preset_id)
    if existing:
        merged = {**existing["options"], **req.options}
    else:
        merged = dict(req.options)
    options = _apply_global_template_defaults(merged)

    owner = db.get_preset_template_for_id(preset_id)
    if owner and owner != template_id:
        raise HTTPException(
            status_code=409,
            detail=f"The name '{preset_id}' is already used by a design in another template. Pick another name.",
        )

    try:
        # Save to database (use explicit name if provided, fall back to preset_id)
        preset_name = req.name if req.name else preset_id
        if not db.save_preset(template_id, preset_id, preset_name, options, season_options):
            raise HTTPException(
                status_code=409,
                detail=f"The name '{preset_id}' is already used by a design in another template. Pick another name.",
            )
        logger.info(f"[PRESETS] Saved design {preset_id} for template {template_id}")
        
        # Overlay effect caches for this preset (series + season settings).
        from ..overlay_cache import refresh_preset
        refresh_preset(template_id, preset_id)

        return {"message": f"Design '{preset_id}' saved."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PRESETS] Error saving design: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't save the design. The log has the details.")


class ThumbPresetCreateRequest(BaseModel):
    name: str
    from_template_id: str = "uniformlogo"
    from_preset_id: Optional[str] = None
    logo_scale: float = 1.5  # the Thumb Art editor's Logo Size, 150% by default
    poster_shift_y: Optional[float] = None


def _thumb_options_from(from_template_id: str, from_preset_id: Optional[str],
                        logo_scale: float = 1.5, poster_shift_y: Optional[float] = None) -> dict:
    """A preset's options as a thumb art preset starts out: rescaled to the 16:9
    canvas (scale_options_for_canvas), the logo box times logo_scale, overlays,
    fallbacks and season settings left out."""
    from ..templates.canvas import scale_options_for_canvas
    src = db.get_preset(from_template_id, from_preset_id) if from_preset_id else None
    if from_preset_id and not src:
        raise HTTPException(status_code=404, detail="Poster design not found")
    opts = dict((src or {}).get("options") or {})
    for k in ("overlay_config_ids", "overlay_config_ids_below", "overlay_config_id",
              "fallbackPosterAction", "fallbackPosterTemplate", "fallbackPosterPreset",
              "fallbackLogoAction", "fallbackLogoTemplate", "fallbackLogoPreset", "fallbackKeepOverlays",
              "canvas_native"):
        opts.pop(k, None)
    if from_template_id != "thumbart":  # a thumb art preset's values are already on the 16:9 canvas
        opts = scale_options_for_canvas({**opts, "canvas_mode": "thumb"})
    scale = max(0.1, min(5.0, float(logo_scale or 1.0)))
    for k in ("uniform_logo_max_w", "uniform_logo_max_h"):
        if opts.get(k) is not None:
            opts[k] = round(float(opts[k]) * scale, 1)
    if poster_shift_y is not None:
        opts["poster_shift_y"] = poster_shift_y
    opts.update(canvas_mode="thumb", canvas_native=True)
    return opts


@router.get("/presets/thumb-fit")
def api_thumb_fit(template_id: str = "uniformlogo", preset_id: str = "", logo_scale: float = 1.5):
    """A poster preset fitted to 16:9, unsaved (v1.9.79): what the Thumb art
    designer shows when a poster preset is opened. The poster preset is never
    changed from there; Save as new stores these values as a thumb art preset."""
    return {"options": _thumb_options_from(template_id, validate_preset_id(preset_id), logo_scale)}


@router.post("/presets/thumb-from-poster")
def api_thumb_preset_from_poster(req: ThumbPresetCreateRequest):
    """New thumb art preset (v1.9.77) that starts as a poster preset looks on the
    Thumb canvas today: its options rescaled to the 16:9 canvas
    (scale_options_for_canvas), the logo box times the Thumb Art editor's Logo Size,
    and its backdrop position. Overlays and season settings are left out."""
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Give the design a name")
    opts = _thumb_options_from(req.from_template_id, req.from_preset_id, req.logo_scale, req.poster_shift_y)
    # Preset ids are unique across all templates (they're the table's key), so a
    # new id must not match a preset of any other template either.
    existing = db.get_all_preset_ids()
    base_id = _slugify_preset_name(name) or "thumb"
    preset_id, n = base_id, 2
    while preset_id in existing:
        preset_id, n = f"{base_id}-{n}", n + 1
    db.save_preset("thumbart", preset_id, name, opts, None)
    from ..overlay_cache import refresh_preset
    refresh_preset("thumbart", preset_id)
    logger.info("[PRESETS] New thumb art design %s from %s:%s", preset_id, req.from_template_id, req.from_preset_id)
    return {"template_id": "thumbart", "preset_id": preset_id, "name": name, "options": opts}


@router.post("/presets/add-overlays")
def api_add_overlays(req: PresetAddOverlaysRequest):
    """Add overlays to a preset for movies and series only (setup wizard).

    New ids go after the existing ones, without repeats. Season posters never
    get them: a season config without its own overlay list would inherit the
    series list (Quirk #198), so it is given empty lists instead. A season
    config that already has its own list is left alone."""
    template_id = req.template_id or "uniformlogo"
    preset_id = validate_preset_id(req.preset_id)
    ids = [str(i) for i in req.config_ids if str(i or "").strip()]
    if not ids:
        raise HTTPException(status_code=400, detail="config_ids is empty")
    current = db.get_preset(template_id, preset_id)
    if not current:
        raise HTTPException(status_code=404, detail="Design not found")
    options = dict(current["options"] or {})
    stored_season = current.get("season_options") or {}
    merged = list(options.get("overlay_config_ids") or [])
    for i in ids:
        if i not in merged:
            merged.append(i)
    season_full = None
    if template_id not in ("thumbart", "titlecard", "backdrop") and "overlay_config_ids" not in stored_season:
        season_full = db.resolve_season_options(options, stored_season)
        season_full["overlay_config_ids"] = []
        season_full["overlay_config_ids_below"] = []
    options["overlay_config_ids"] = merged
    db.save_preset(template_id, preset_id, current.get("name") or preset_id, options, season_full)
    from ..overlay_cache import refresh_preset
    refresh_preset(template_id, preset_id)
    logger.info(f"[PRESETS] Added overlays {ids} to design {preset_id} (movies and series only)")
    return {"status": "ok", "overlay_config_ids": merged, "season_cleared": season_full is not None}


@router.post("/presets/save-season-options")
def api_save_season_options(req: dict = Body(...)):
    """Save only the season_options for a preset without modifying the base options."""
    import json

    template_id = req.get('template_id') or "uniformlogo"
    preset_id = req.get('preset_id')
    season_options = req.get('season_options', {})
    
    if not preset_id:
        raise HTTPException(status_code=400, detail="preset_id is required")

    try:
        # Get current preset to verify it exists
        current = db.get_preset(template_id, preset_id)
        if not current:
            raise HTTPException(status_code=404, detail="Design not found")

        # Store only what differs from the base options — the editor sends a complete
        # options blob here, but persisting it verbatim would duplicate ~45 fields that
        # are almost always identical to the series preset.
        season_diff = db.mark_season_saved(db.diff_season_options(current["options"], season_options))

        # Update only season_options_json in the database
        with db.get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE presets SET season_options_json = ?, updated_at = CURRENT_TIMESTAMP WHERE template_id = ? AND id = ?",
                (json.dumps(season_diff), template_id, preset_id)
            )
        db._run_cache.invalidate()  # v2.2.0-beta.33: a running Overlay Refresh reads the preset again

        logger.info(f"[PRESETS] Saved season options for design {preset_id}")
        from ..overlay_cache import refresh_preset
        refresh_preset(template_id, preset_id)
        return {"message": f"Season options for design '{preset_id}' saved."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PRESETS] Error saving season options: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't save the season options. The log has the details.")


@router.post("/presets/delete")
def api_delete_preset(req: PresetDeleteRequest):
    """Delete a preset from the database."""
    template_id = req.template_id or "uniformlogo"
    preset_id = req.preset_id

    try:
        deleted = db.delete_preset(template_id, preset_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Design not found")

        logger.info(f"[PRESETS] Deleted design {preset_id} from template {template_id}")
        from ..overlay_cache import remove_preset
        remove_preset(template_id, preset_id)
        return {"message": f"Design '{preset_id}' deleted."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PRESETS] Error deleting design: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't delete the design. The log has the details.")


# ---------------------------------------------------------------------------
# Title card presets (v1.9.86): episode title cards on the 16:9 canvas, drawn
# like thumb art. The episode's still is the background; the text can use
# {episode_title}, {episode}, {episode_code} (S01E05), {season number} and
# {season name}.
# ---------------------------------------------------------------------------

TITLECARD_DEFAULTS = {
    "canvas_mode": "thumb",
    "canvas_native": True,
    "poster_zoom": 1.0,
    "poster_shift_y": 0.0,
    "matte_height_ratio": 0.0,
    "fade_height_ratio": 0.45,
    "top_matte_height_ratio": 0.0,
    "top_fade_height_ratio": 0.0,
    "vignette_strength": 0.15,
    "grain_amount": 0.0,
    "logo_mode": "stock",
    "logo_preference": "white",
    "uniform_logo_max_w": 460,
    "uniform_logo_max_h": 170,
    "uniform_logo_offset_x": 0.15,
    "uniform_logo_offset_y": 0.12,
    "uniform_logo_h_align": "left",
    "uniform_logo_v_align": "top",
    "text_overlay_enabled": True,
    "custom_text": "{episode_code}\n{episode_title}",
    "font_family": "Arimo",
    "font_size": 84,
    "font_weight": "700",
    "text_color": "#ffffff",
    "text_align": "center",
    "text_transform": "uppercase",
    "letter_spacing": 0,
    "line_height": 1.15,
    "text_bbox_enabled": True,
    "text_box_max_w": 1500,
    "text_box_max_h": 240,
    "text_box_offset_x": 0.5,
    "text_box_offset_y": 0.84,
    "text_box_h_align": "center",
    "text_box_v_align": "center",
    "shadow_enabled": True,
    "shadow_blur": 12,
    "shadow_offset_x": 0,
    "shadow_offset_y": 4,
    "shadow_color": "#000000",
    "shadow_opacity": 0.8,
    "stroke_enabled": False,
    # Second text box (v1.9.169), off until turned on. Its style follows the
    # first box unless set here.
    "text2_enabled": False,
    "text2_custom_text": "{episode_code}",
    "text2_font_size": 48,
    "text2_box_max_w": 1500,
    "text2_box_max_h": 100,
    "text2_box_offset_x": 0.5,
    "text2_box_offset_y": 0.70,
    "text2_box_h_align": "center",
    "text2_box_v_align": "center",
}


class TitleCardPresetCreateRequest(BaseModel):
    name: str
    # Start from another title card or thumb art preset (both are 16:9), else the defaults.
    from_template_id: Optional[str] = None
    from_preset_id: Optional[str] = None


@router.post("/presets/titlecard-new")
def api_titlecard_preset_new(req: TitleCardPresetCreateRequest):
    """New title card preset (v1.9.86), from the defaults or a copy of a title
    card / thumb art preset (same canvas, so no rescale)."""
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Give the design a name")
    opts = dict(TITLECARD_DEFAULTS)
    if req.from_preset_id:
        tpl = req.from_template_id if req.from_template_id in ("titlecard", "thumbart") else "titlecard"
        src = db.get_preset(tpl, validate_preset_id(req.from_preset_id))
        if not src:
            raise HTTPException(status_code=404, detail="Design not found")
        opts = dict(src.get("options") or {})
        for k in ("overlay_config_ids", "overlay_config_ids_below", "overlay_config_id"):
            opts.pop(k, None)
        opts.update(canvas_mode="thumb", canvas_native=True)
    # Preset ids are unique across all templates (they're the table's key), so a
    # new id must not match a preset of any other template either.
    existing = db.get_all_preset_ids()
    base_id = _slugify_preset_name(name) or "title-card"
    preset_id, n = base_id, 2
    while preset_id in existing:
        preset_id, n = f"{base_id}-{n}", n + 1
    db.save_preset("titlecard", preset_id, name, opts, None)
    logger.info("[PRESETS] New title card design %s", preset_id)
    return {"template_id": "titlecard", "preset_id": preset_id, "name": name, "options": opts}


# ---------------------------------------------------------------------------
# Backdrop presets (v1.9.161): a title's backdrop (Plex's background art, and
# Jellyfin/Emby/Silo's backdrop), designed on the 16:9 canvas like thumb art.
# A new one starts as the plain backdrop: no fade, no logo, no text.
# ---------------------------------------------------------------------------

BACKDROP_DEFAULTS = {
    "canvas_mode": "thumb",
    "canvas_native": True,
    "poster_zoom": 1.0,
    "poster_shift_y": 0.0,
    "matte_height_ratio": 0.0,
    "fade_height_ratio": 0.0,
    "top_matte_height_ratio": 0.0,
    "top_fade_height_ratio": 0.0,
    "vignette_strength": 0.0,
    "grain_amount": 0.0,
    "logo_mode": "none",
    "uniform_logo_max_w": 700,
    "uniform_logo_max_h": 260,
    "uniform_logo_offset_x": 0.5,
    "uniform_logo_offset_y": 0.5,
    "text_overlay_enabled": False,
    "backdrop_filter": "textless",
}

# 16:9 presets a backdrop preset can start from (same canvas, so no rescale).
_BACKDROP_SOURCES = ("backdrop", "thumbart", "titlecard")


class BackdropPresetCreateRequest(BaseModel):
    name: str
    from_template_id: Optional[str] = None
    from_preset_id: Optional[str] = None


@router.post("/presets/backdrop-new")
def api_backdrop_preset_new(req: BackdropPresetCreateRequest):
    """New backdrop preset (v1.9.161), from the defaults (the plain backdrop) or a
    copy of another backdrop, thumb art or title card preset. Overlays aren't copied."""
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Give the design a name")
    opts = dict(BACKDROP_DEFAULTS)
    if req.from_preset_id:
        tpl = req.from_template_id if req.from_template_id in _BACKDROP_SOURCES else "backdrop"
        src = db.get_preset(tpl, validate_preset_id(req.from_preset_id))
        if not src:
            raise HTTPException(status_code=404, detail="Design not found")
        opts = dict(src.get("options") or {})
        for k in ("overlay_config_ids", "overlay_config_ids_below", "overlay_config_id"):
            opts.pop(k, None)
        opts.update(canvas_mode="thumb", canvas_native=True)
    existing = db.get_all_preset_ids()
    base_id = _slugify_preset_name(name) or "backdrop"
    preset_id, n = base_id, 2
    while preset_id in existing:
        preset_id, n = f"{base_id}-{n}", n + 1
    db.save_preset("backdrop", preset_id, name, opts, None)
    from ..overlay_cache import refresh_preset
    refresh_preset("backdrop", preset_id)
    logger.info("[PRESETS] New backdrop design %s", preset_id)
    return {"template_id": "backdrop", "preset_id": preset_id, "name": name, "options": opts}


# ---------------------------------------------------------------------------
# Collection presets (v1.9.161): saved looks for Simposter-type collection
# posters, kept apart from the poster presets. A new one starts as a copy of a
# poster preset (or another collection preset), without its season settings,
# fallbacks or Retry Queue choices, which collections don't use.
# ---------------------------------------------------------------------------

class CollectionPresetCreateRequest(BaseModel):
    name: str
    from_template_id: str = "uniformlogo"
    from_preset_id: str


@router.post("/presets/collection-new")
def api_collection_preset_new(req: CollectionPresetCreateRequest):
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Give the design a name")
    tpl = req.from_template_id if req.from_template_id in ("uniformlogo", "collection") else "uniformlogo"
    src = db.get_preset(tpl, validate_preset_id(req.from_preset_id))
    if not src:
        raise HTTPException(status_code=404, detail="Design not found")
    opts = dict(src.get("options") or {})
    for k in ("fallbackPosterAction", "fallbackPosterTemplate", "fallbackPosterPreset",
              "fallbackLogoAction", "fallbackLogoTemplate", "fallbackLogoPreset", "fallbackKeepOverlays",
              "canvas_mode", "canvas_native", "overlay_config_id"):
        opts.pop(k, None)
    # v1.9.162: collection posters get no overlays.
    opts["overlay_config_ids"] = []
    opts["overlay_config_ids_below"] = []
    existing = db.get_all_preset_ids()
    base_id = _slugify_preset_name(name) or "collection"
    preset_id, n = base_id, 2
    while preset_id in existing:
        preset_id, n = f"{base_id}-{n}", n + 1
    db.save_preset("collection", preset_id, name, opts, None)
    from ..overlay_cache import refresh_preset
    refresh_preset("collection", preset_id)
    logger.info("[PRESETS] New collection design %s from %s:%s", preset_id, tpl, req.from_preset_id)
    return {"template_id": "collection", "preset_id": preset_id, "name": name, "options": opts}
