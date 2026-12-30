import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ..config import (settings, logger, resolve_library_ids, SECRET_MASK, SECRET_FIELD_PATHS, same_origin,
                      SECRET_LIST_FIELD_PATHS, mask_list_secret, unmask_list_secrets)
from ..schemas import UISettings, _DEFAULT_CLEANUP_CATEGORIES
from ..save_paths import DEFAULT_MOVIE_SAVE_LOCATION, DEFAULT_TV_SAVE_LOCATION
from .. import database as db

router = APIRouter()


def _mask_secrets(data: dict) -> dict:
    """Replace credential fields with SECRET_MASK for API responses. Shallow-copies only
    the sections that hold a secret so unrelated nested dicts aren't needlessly cloned."""
    masked = dict(data)
    for section, field in SECRET_FIELD_PATHS:
        section_data = masked.get(section)
        if isinstance(section_data, dict) and section_data.get(field):
            masked[section] = {**section_data, field: SECRET_MASK}
    for section, field in SECRET_LIST_FIELD_PATHS:
        section_data = masked.get(section)
        if isinstance(section_data, dict) and isinstance(section_data.get(field), list):
            masked[section] = {**section_data, field: [mask_list_secret(v) if isinstance(v, str) and v else v
                                                       for v in section_data[field]]}
    return masked


def _restore_unchanged_secrets(incoming: dict, current: dict) -> dict:
    """If a secret field in `incoming` is still the mask sentinel, the caller never
    edited it (GET returns the mask, save round-trips whatever it received) — keep the
    real stored value instead of overwriting it with the literal placeholder string."""
    for section, field in SECRET_FIELD_PATHS:
        incoming_section = incoming.get(section)
        if isinstance(incoming_section, dict) and incoming_section.get(field) == SECRET_MASK:
            stored_section = current.get(section) or {}
            # The Plex token belongs to the saved Plex address: a changed address
            # with the token left masked gets no token, never the old one.
            if (section == "plex" and "url" in incoming_section
                    and not same_origin(incoming_section.get("url"), stored_section.get("url"))):
                incoming_section[field] = ""
                continue
            incoming_section[field] = stored_section.get(field, "")
    for section, field in SECRET_LIST_FIELD_PATHS:
        incoming_section = incoming.get(section)
        if isinstance(incoming_section, dict) and isinstance(incoming_section.get(field), list):
            stored_section = current.get(section) or {}
            incoming_section[field] = unmask_list_secrets(incoming_section[field], stored_section.get(field))
    return incoming


# mediaServers is a list of entries, each carrying its own credential (token
# for Plex, apiKey for Jellyfin/Emby) -- SECRET_FIELD_PATHS above only models
# a fixed category.field shape, not a list of arbitrary entries, so this gets
# its own small mask/restore pair rather than forcing that mechanism to
# handle a shape it wasn't built for. Same security guarantee either way:
# never return a real credential from GET, never let the mask placeholder
# clobber a real stored value on save.
def _mask_media_server_secrets(data: dict) -> dict:
    servers = data.get("mediaServers")
    if not isinstance(servers, list):
        return data
    masked = dict(data)
    masked["mediaServers"] = [
        {**s, **{f: SECRET_MASK for f in ("token", "apiKey", "pin") if s.get(f)}} if isinstance(s, dict) else s
        for s in servers
    ]
    return masked


def _restore_unchanged_media_server_secrets(incoming: dict, current: dict) -> dict:
    incoming_servers = incoming.get("mediaServers")
    if not isinstance(incoming_servers, list):
        return incoming
    current_by_id = {s.get("id"): s for s in (current.get("mediaServers") or []) if isinstance(s, dict)}
    for entry in incoming_servers:
        if not isinstance(entry, dict):
            continue
        existing = current_by_id.get(entry.get("id")) or {}
        # A stored credential stays with the stored address only.
        same = same_origin(entry.get("url"), existing.get("url"))
        if entry.get("token") == SECRET_MASK:
            entry["token"] = existing.get("token", "") if same else ""
        if entry.get("apiKey") == SECRET_MASK:
            entry["apiKey"] = existing.get("apiKey", "") if same else ""
        if entry.get("pin") == SECRET_MASK:
            entry["pin"] = existing.get("pin", "") if same else ""
    return incoming


# arrInstances (Radarr/Sonarr connections, backend/arr_client.py): same idea
# as mediaServers above, one apiKey per entry.
def _mask_arr_secrets(data: dict) -> dict:
    instances = data.get("arrInstances")
    if not isinstance(instances, list):
        return data
    masked = dict(data)
    masked["arrInstances"] = [
        {**i, "apiKey": SECRET_MASK} if isinstance(i, dict) and i.get("apiKey") else i
        for i in instances
    ]
    return masked


def _restore_unchanged_arr_secrets(incoming: dict, current: dict) -> dict:
    """A masked apiKey keeps the stored key, but only for the same address: a
    stored key is never carried over to (and later sent to) another host."""
    instances = incoming.get("arrInstances")
    if not isinstance(instances, list):
        return incoming
    current_by_id = {i.get("id"): i for i in (current.get("arrInstances") or []) if isinstance(i, dict)}
    for entry in instances:
        if not isinstance(entry, dict):
            continue
        entry["url"] = str(entry.get("url") or "").strip().rstrip("/")
        if entry.get("apiKey") == SECRET_MASK:
            existing = current_by_id.get(entry.get("id")) or {}
            same = same_origin(entry.get("url"), existing.get("url"))
            entry["apiKey"] = existing.get("apiKey", "") if same else ""
    return incoming


# Legacy file paths for migration check
_settings_file = Path(settings.SETTINGS_DIR) / "ui_settings.json"
_legacy_settings_file = Path(settings.CONFIG_DIR) / "ui_settings.json"


def _normalize_plex_payload(data: dict) -> dict:
    """
    Normalize plex-related fields to strings/lists of strings.
    Prevents pydantic validation errors when older data stored ints or missing lists.
    """
    if not isinstance(data, dict):
        return {}

    plex = data.get("plex", {}) or {}
    normalized = plex.copy()

    # Strip a trailing slash from the saved URL itself, not just the runtime copy
    # (_apply_runtime_settings() already strips settings.PLEX_URL, but that's a separate
    # in-memory value -- without this, the raw DB-stored/GET-returned url keeps the
    # trailing slash forever, which re-populates the Settings field with it on every
    # load and feeds it back into anything that builds a URL from the raw value
    # directly instead of settings.PLEX_URL, e.g. test_plex_connection()'s plex_url
    # query param).
    if normalized.get("url"):
        normalized["url"] = str(normalized["url"]).rstrip("/")

    if "movieLibraryName" in normalized:
        normalized["movieLibraryName"] = str(normalized["movieLibraryName"])
    # Ensure list exists and is stringified
    if "movieLibraryNames" in normalized and isinstance(normalized["movieLibraryNames"], list):
        normalized["movieLibraryNames"] = [str(x) for x in normalized["movieLibraryNames"]]
    elif normalized.get("movieLibraryName"):
        normalized["movieLibraryNames"] = [str(normalized["movieLibraryName"])]
    else:
        normalized["movieLibraryNames"] = []

    # Normalize library mappings if present
    if "libraryMappings" in normalized and isinstance(normalized["libraryMappings"], list):
        normalized["libraryMappings"] = [
            {
                "id": str(m.get("id", "")),
                "title": str(m.get("title", "")),
                "displayName": str(m.get("displayName", "")),
                "autoGenerateEnabled": m.get("autoGenerateEnabled", False),
                "autoGeneratePresetId": m.get("autoGeneratePresetId"),
                "autoGenerateTemplateId": m.get("autoGenerateTemplateId"),
                "webhookIgnoreLabels": m.get("webhookIgnoreLabels", []) or [],
            }
            for m in normalized["libraryMappings"]
            if isinstance(m, dict)
        ]

    # Normalize TV show library settings
    if "tvShowLibraryName" in normalized:
        normalized["tvShowLibraryName"] = str(normalized["tvShowLibraryName"])
    # Ensure list exists and is stringified
    if "tvShowLibraryNames" in normalized and isinstance(normalized["tvShowLibraryNames"], list):
        normalized["tvShowLibraryNames"] = [str(x) for x in normalized["tvShowLibraryNames"]]
    elif normalized.get("tvShowLibraryName"):
        normalized["tvShowLibraryNames"] = [str(normalized["tvShowLibraryName"])]
    else:
        normalized["tvShowLibraryNames"] = []

    # Normalize TV show library mappings if present
    if "tvShowLibraryMappings" in normalized and isinstance(normalized["tvShowLibraryMappings"], list):
        normalized["tvShowLibraryMappings"] = [
            {
                "id": str(m.get("id", "")),
                "title": str(m.get("title", "")),
                "displayName": str(m.get("displayName", "")),
                "autoGenerateEnabled": m.get("autoGenerateEnabled", False),
                "autoGeneratePresetId": m.get("autoGeneratePresetId"),
                "autoGenerateTemplateId": m.get("autoGenerateTemplateId"),
                "webhookIgnoreLabels": m.get("webhookIgnoreLabels", []) or [],
            }
            for m in normalized["tvShowLibraryMappings"]
            if isinstance(m, dict)
        ]

    data["plex"] = normalized
    return data


_OLD_LEGACY_DEFAULT = "/config/output/{library}/{title}.jpg"


def _migrate_legacy_save_location(merged: dict) -> dict:
    """One-time, idempotent migration for the pre-consolidation `saveLocation` field:
    if a user customized only that legacy field and never touched the newer
    `movieSaveLocation`/`tvShowSaveLocation` fields (still at their untouched
    defaults), carry the legacy value over to whichever of the two is still default.
    Runs on every read but is a no-op as soon as either new field has a real value —
    no separate "migrated" flag needed."""
    legacy = merged.get("saveLocation")
    if not legacy or legacy == DEFAULT_MOVIE_SAVE_LOCATION:
        return merged
    if merged.get("movieSaveLocation") == DEFAULT_MOVIE_SAVE_LOCATION:
        merged["movieSaveLocation"] = legacy
    # v1.9.139: the old untouched default ("{title}.jpg", which every
    # webui-overhaul-dev install stores) is the movie path only: TV keeps its own.
    if legacy == _OLD_LEGACY_DEFAULT:
        return merged
    if merged.get("tvShowSaveLocation") == DEFAULT_TV_SAVE_LOCATION:
        merged["tvShowSaveLocation"] = legacy
    return merged


def _apply_runtime_settings(merged: dict):
    """Update global settings with latest UI settings so runtime calls use fresh values."""
    plex_data = merged.get("plex", {}) or {}
    tmdb_data = merged.get("tmdb", {}) or {}
    tvdb_data = merged.get("tvdb", {}) or {}
    fanart_data = merged.get("fanart", {}) or {}
    library_mappings = plex_data.get("libraryMappings") or []
    tv_names = plex_data.get("tvShowLibraryNames") or []
    if not tv_names and plex_data.get("tvShowLibraryName"):
        tv_names = [plex_data.get("tvShowLibraryName")]
    tv_names = [str(n) for n in tv_names if str(n).strip()]
    tv_library_mappings = plex_data.get("tvShowLibraryMappings") or []
    url = plex_data.get("url") or ""
    token = plex_data.get("token") or ""
    # The main Plex server's "Enabled" checkbox (Settings -> Connections) is its
    # 'plex-1' mediaServers entry. Disabled = Plex is off app-wide (every Plex code
    # path checks settings.PLEX_URL), while the saved URL/token are kept.
    _plex1 = next((s for s in (merged.get("mediaServers") or []) if isinstance(s, dict) and s.get("id") == "plex-1"), None)
    if _plex1 is not None and _plex1.get("enabled") is False:
        url, token = "", ""
    names = plex_data.get("movieLibraryNames") or []
    if not names and plex_data.get("movieLibraryName"):
        names = [plex_data.get("movieLibraryName")]
    names = [str(n) for n in names if str(n).strip()]

    # Use object.__setattr__ to avoid pydantic field restrictions
    # Strip trailing slashes to prevent double-slash URLs like //library/metadata
    object.__setattr__(settings, "PLEX_URL", url.rstrip("/") if url else "")
    object.__setattr__(settings, "PLEX_TOKEN", token)
    object.__setattr__(settings, "PLEX_MOVIE_LIBRARY_NAMES", names or [])
    object.__setattr__(settings, "PLEX_MOVIE_LIBRARY_NAME", names[0] if names else "")

    # Resolve IDs from names or IDs (passes through numeric IDs)
    try:
        ids = resolve_library_ids(settings.PLEX_MOVIE_LIBRARY_NAMES)
    except Exception:
        ids = settings.PLEX_MOVIE_LIBRARY_NAMES

    # Persist resolved IDs back on settings for downstream use
    object.__setattr__(settings, "PLEX_MOVIE_LIB_IDS", ids)

    default_id = ids[0] if ids else ""
    object.__setattr__(settings, "PLEX_DEFAULT_MOVIE_LIB_ID", default_id)

    # TMDB runtime key
    # A key saved in Settings wins; otherwise the TMDB_API_KEY env var (Docker/Unraid).
    tmdb_key = tmdb_data.get("apiKey") or os.getenv("TMDB_API_KEY", "")
    object.__setattr__(settings, "TMDB_API_KEY", tmdb_key)

    # TVDB runtime key
    # A key saved in Settings wins; otherwise the TVDB_API_KEY env var (Docker/Unraid).
    tvdb_key = tvdb_data.get("apiKey") or os.getenv("TVDB_API_KEY", "")
    object.__setattr__(settings, "TVDB_API_KEY", tvdb_key)

    # Fanart runtime key
    # A key saved in Settings wins; otherwise the FANART_API_KEY env var (Docker/Unraid).
    fanart_key = fanart_data.get("apiKey") or os.getenv("FANART_API_KEY", "")
    object.__setattr__(settings, "FANART_API_KEY", fanart_key)

    # MDBList runtime key (ratings and lists for overlays)
    mdblist_data = merged.get("mdblist", {}) or {}
    object.__setattr__(settings, "MDBLIST_API_KEY", mdblist_data.get("apiKey") or "")
    # OMDb key (awards on overlays)
    omdb_data = merged.get("omdb", {}) or {}
    object.__setattr__(settings, "OMDB_API_KEY", omdb_data.get("apiKey") or os.getenv("OMDB_API_KEY", ""))

    # Library mappings for name/id resolution
    object.__setattr__(settings, "PLEX_LIBRARY_MAPPINGS", library_mappings)

    # TV libraries: store mappings and resolved IDs for backend/tv_shows.py
    object.__setattr__(settings, "PLEX_TV_LIBRARY_MAPPINGS", tv_library_mappings)
    try:
        tv_ids = resolve_library_ids(tv_names) if tv_names else []
    except Exception:
        tv_ids = tv_names
    object.__setattr__(settings, "PLEX_TV_SHOW_LIB_IDS", tv_ids)

    # Webhook shared secret (DB-backed, falls back to WEBHOOK_SECRET env var if never set in UI)
    automation_data = merged.get("automation", {}) or {}
    webhook_secret = automation_data.get("webhookSecret") or os.getenv("WEBHOOK_SECRET") or ""
    object.__setattr__(settings, "WEBHOOK_SECRET", webhook_secret)


def _default_ui_settings() -> UISettings:
    """Defaults seeded from environment to make docker-compose setup easier."""
    return UISettings(
        plex={
            "url": settings.PLEX_URL,
            "token": settings.PLEX_TOKEN,
            "movieLibraryName": settings.PLEX_MOVIE_LIBRARY_NAME,
            "movieLibraryNames": [x for x in (getattr(settings, "PLEX_MOVIE_LIBRARY_NAMES", []) or ([settings.PLEX_MOVIE_LIBRARY_NAME] if settings.PLEX_MOVIE_LIBRARY_NAME else [])) if x],
            "libraryMappings": [
                {
                    "id": lid,
                    "title": getattr(settings, "PLEX_MOVIE_LIBRARY_NAMES", [settings.PLEX_MOVIE_LIBRARY_NAME])[idx]
                    if idx < len(getattr(settings, "PLEX_MOVIE_LIBRARY_NAMES", [])) else settings.PLEX_MOVIE_LIBRARY_NAME,
                    "displayName": getattr(settings, "PLEX_MOVIE_LIBRARY_NAMES", [settings.PLEX_MOVIE_LIBRARY_NAME])[idx]
                    if idx < len(getattr(settings, "PLEX_MOVIE_LIBRARY_NAMES", [])) else settings.PLEX_MOVIE_LIBRARY_NAME,
                }
                for idx, lid in enumerate(getattr(settings, "PLEX_MOVIE_LIB_IDS", []))
            ],
        },
        tmdb={"apiKey": getattr(settings, "TMDB_API_KEY", "")},
        tvdb={"apiKey": getattr(settings, "TVDB_API_KEY", ""), "comingSoon": False},
        fanart={"apiKey": getattr(settings, "FANART_API_KEY", "")},
        saveBatchInSubfolder=False,
    )


def _env_overrides() -> dict:
    """Use explicit environment variables to override stored UI settings."""
    out: dict = {}
    plex_url = os.getenv("PLEX_URL")
    plex_token = os.getenv("PLEX_TOKEN")
    plex_lib = os.getenv("PLEX_MOVIE_LIBRARY_NAME")
    plex_libs = os.getenv("PLEX_MOVIE_LIBRARY_NAMES")
    tmdb_key = os.getenv("TMDB_API_KEY")
    tvdb_key = os.getenv("TVDB_API_KEY")
    fanart_key = os.getenv("FANART_API_KEY")
    mdblist_key = os.getenv("MDBLIST_API_KEY")

    if plex_url:
        out.setdefault("plex", {})["url"] = plex_url
    if plex_token:
        out.setdefault("plex", {})["token"] = plex_token
    if plex_lib:
        out.setdefault("plex", {})["movieLibraryName"] = plex_lib
    if plex_libs:
        out.setdefault("plex", {})["movieLibraryNames"] = [s.strip() for s in plex_libs.split(",") if s.strip()]
    if tmdb_key:
        out.setdefault("tmdb", {})["apiKey"] = tmdb_key
    if tvdb_key:
        out.setdefault("tvdb", {})["apiKey"] = tvdb_key
    if fanart_key:
        out.setdefault("fanart", {})["apiKey"] = fanart_key
    if mdblist_key:
        out.setdefault("mdblist", {})["apiKey"] = mdblist_key
    omdb_key = os.getenv("OMDB_API_KEY")
    if omdb_key:
        out.setdefault("omdb", {})["apiKey"] = omdb_key
    return out


def api_order() -> "list[str]":
    """The saved source order (Settings -> Advanced), read straight from the database
    (v2.2.0). Opening a title used _read_settings() for this, which can also look up
    Plex library names over HTTP."""
    try:
        data = db.get_ui_settings() or {}
        order = data.get("apiOrder")
        if isinstance(order, list) and order:
            return [str(x) for x in order]
        return list(_default_ui_settings().apiOrder or [])
    except Exception:
        return []


def _read_settings(include_env: bool = True) -> UISettings:
    """
    Read settings from database, creating defaults if missing.
    Falls back to JSON files for backward compatibility during migration.
    
    Note: include_env is now primarily for backward compatibility.
    ENV variables are copied to DB on startup, so DB values should take precedence.
    """
    try:
        # Try reading from database first
        try:
            data = db.get_ui_settings()
        except Exception as db_err:
            # Initialize database if missing table, then retry once
            if "no such table: settings" in str(db_err):
                logger.warning("[DB] Settings table missing; initializing database...")
                try:
                    db.init_database()
                    data = db.get_ui_settings()
                except Exception:
                    data = None
            else:
                raise

        # If no database settings, try legacy JSON files
        if data is None:
            logger.info("[UI_SETTINGS] No database settings found, checking JSON files...")

            if not _settings_file.exists() and _legacy_settings_file.exists():
                try:
                    _settings_file.parent.mkdir(parents=True, exist_ok=True)
                    _legacy_settings_file.replace(_settings_file)
                except OSError:
                    data = json.loads(_legacy_settings_file.read_text(encoding="utf-8"))

            if _settings_file.exists():
                data = json.loads(_settings_file.read_text(encoding="utf-8"))
                logger.info("[UI_SETTINGS] Loaded from JSON, will migrate to database on next save")

        # If still no data, use defaults
        if data is None:
            logger.info("[UI_SETTINGS] No existing settings, using defaults")
            defaults = _default_ui_settings().model_dump(
                exclude_none=False, exclude_defaults=False, exclude_unset=False
            )
            # Save defaults to database
            db.save_ui_settings(defaults)
            return UISettings(**defaults)

        # Normalize legacy values before merging
        data = _normalize_plex_payload(data)

        # v1.9.158: the default for "When Simposter already made this poster"
        # became "resend" for new installs. Saved settings without the field
        # (from before it existed) have always behaved as "regenerate"
        # (auto_generate/webhooks read the raw value), so they keep it.
        # A new install has no automation settings saved yet, so it gets the new default.
        _auto = data.get("automation")
        if isinstance(_auto, dict) and _auto and "existingContentMode" not in _auto:
            data = {**data, "automation": {**_auto, "existingContentMode": "regenerate"}}

        # Merge with defaults so newly added fields are included
        defaults = _default_ui_settings().model_dump(exclude_none=False, exclude_defaults=False)
        merged = {**defaults, **data}
        for nested_key in ("plex", "tmdb", "tvdb", "fanart", "mdblist", "omdb", "posterApi", "wetrakr", "simkl", "floppy", "maintainerr", "seerr", "mediux", "imageQuality", "performance", "automation", "scheduler", "notifications"):
            merged[nested_key] = {**defaults.get(nested_key, {}), **data.get(nested_key, {})}

        # ENV variables are now copied to DB on container startup instead of runtime overrides
        # This allows users to modify the values via UI after initial setup
        # Only apply ENV overrides for completely fresh/default databases
        if include_env:
            env_overrides = _env_overrides()
            if env_overrides:
                # Check if database has any non-default values
                plex_data = merged.get("plex", {})
                tmdb_data = merged.get("tmdb", {})
                
                has_configured_settings = (
                    (plex_data.get("url") and plex_data.get("url") != "http://localhost:32400") or
                    (plex_data.get("token") and plex_data.get("token") != "") or
                    (tmdb_data.get("apiKey") and tmdb_data.get("apiKey") != "")
                )
                
                if plex_data.get("ignoreEnvCredentials"):
                    # Plex was removed in the UI -- don't resurrect it from env vars
                    env_overrides.pop("plex", None)
                if not has_configured_settings:
                    logger.debug("[UI_SETTINGS] Database appears empty, applying ENV overrides")
                    for nested_key, nested_values in env_overrides.items():
                        merged[nested_key] = {**merged.get(nested_key, {}), **nested_values}
                else:
                    logger.debug("[UI_SETTINGS] Database has user settings, ENV overrides disabled")

        merged = _normalize_plex_payload(merged)
        merged = _migrate_legacy_save_location(merged)
        _apply_runtime_settings(merged)
        return UISettings(**merged)
    except Exception as e:
        logger.error(f"[UI_SETTINGS] Failed to read settings: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't read the settings. The log has the details.")


@router.get("/ui-settings")
def get_ui_settings():
    settings_obj = _read_settings()
    data = settings_obj.model_dump(exclude_none=False, exclude_defaults=False, exclude_unset=False)
    # Each library's artwork plan, built from its settings (v1.9.93, art_plan.py).
    from .. import art_plan
    for g in data.get("libraryGroups") or []:
        if isinstance(g, dict):
            try:
                g["artPlan"] = art_plan.normalize(art_plan.from_legacy(g, data))
            except Exception as e:
                logger.warning("[UI_SETTINGS] Artwork plan for %s: %s", g.get("id"), e)
                g["artPlan"] = None
    return JSONResponse(content=_mask_arr_secrets(_mask_media_server_secrets(_mask_secrets(data))))

@router.get("/ping")
def api_ping():
    return {
        "status": "ok",
        "app_version": db.get_app_version(),
        "db_version": db.get_db_version()
    }


def _version_tuple(v) -> tuple:
    """v1.2.3 or v2.1.0-beta.1 as a comparable tuple (a pre-release sorts
    before its release); () when it isn't a version."""
    import re as _re
    if not _re.fullmatch(r"[vV]?\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?", str(v or "").strip()):
        return ()
    from .version_info import parse_version
    return parse_version(str(v))


@router.post("/ui-settings/last-seen-version")
def set_last_seen_version(payload: dict):
    """v1.9.139: remember the newest version whose What's new this install has
    seen, on the server, so every browser agrees. Never moves backwards."""
    version = str((payload or {}).get("version") or "").strip()
    if not _version_tuple(version):
        raise HTTPException(400, "version must look like v1.2.3")
    data = db.get_ui_settings() or {}
    stored = _version_tuple(data.get("last_seen_version"))
    # A seen version newer than the app itself is left from a build that was
    # taken back (the 2.1.0 betas on webui-overhaul-dev, v2.0.3); let it move down.
    running = _version_tuple(db.get_app_version())
    if stored < _version_tuple(version) or (running and stored > running):
        data["last_seen_version"] = version
        db.save_ui_settings(data)
    return {"last_seen_version": data.get("last_seen_version")}


@router.post("/ui-settings")
def save_ui_settings_endpoint(payload: UISettings, allow_empty_media_servers: bool = False):
    # Silo rating keys carry no server part (CLAUDE.md Quirk #240), so only one
    # Silo server can be configured.
    if sum(1 for s in (payload.mediaServers or []) if getattr(s, "type", None) == "silo") > 1:
        raise HTTPException(400, "Only one Silo server can be added")
    _history_days = getattr(payload.scheduler, "cleanupHistoryDays", 180) if payload.scheduler else 180
    if _history_days is None or _history_days < 1:
        raise HTTPException(400, "Cleanup history must be at least 1 day")
    try:
        # Merge defaults + current + incoming payload to avoid losing fields
        defaults = _default_ui_settings().model_dump(exclude_none=False, exclude_defaults=False, exclude_unset=False)
        current = _read_settings(include_env=False).model_dump(
            exclude_none=False, exclude_defaults=False, exclude_unset=False
        )
        incoming = payload.model_dump(
            exclude_none=False, exclude_defaults=False, exclude_unset=False
        )
        # The frontend never sees real secret values (GET returns SECRET_MASK) — if a
        # secret field still holds that placeholder, the user didn't change it, so keep
        # the real stored value rather than clobbering it with the literal placeholder.
        # The stored Floppy token only belongs to the stored Floppy server: if the
        # address changes and the token wasn't re-entered, drop it rather than
        # keeping it for (and later sending it to) the new address.
        _old_floppy = (current.get("floppy") or {})
        _new_floppy = (incoming.get("floppy") or {})
        if isinstance(_new_floppy, dict) and _new_floppy.get("token") in (SECRET_MASK, "", None):
            if not same_origin(_new_floppy.get("url"), _old_floppy.get("url")):
                incoming["floppy"] = {**_new_floppy, "token": ""}
        # Same rule for the Maintainerr API key.
        _old_mtr = (current.get("maintainerr") or {})
        _new_mtr = (incoming.get("maintainerr") or {})
        if "maintainerr" in payload.model_fields_set and isinstance(_new_mtr, dict)                 and _new_mtr.get("apiKey") in (SECRET_MASK, "", None):
            if not same_origin(_new_mtr.get("url"), _old_mtr.get("url")):
                incoming["maintainerr"] = {**_new_mtr, "apiKey": ""}
        # Same rule for the Seerr API key.
        _old_srr = (current.get("seerr") or {})
        _new_srr = (incoming.get("seerr") or {})
        if "seerr" in payload.model_fields_set and isinstance(_new_srr, dict) \
                and _new_srr.get("apiKey") in (SECRET_MASK, "", None):
            if not same_origin(_new_srr.get("url"), _old_srr.get("url")):
                incoming["seerr"] = {**_new_srr, "apiKey": ""}
        incoming = _restore_unchanged_secrets(incoming, current)
        incoming = _restore_unchanged_media_server_secrets(incoming, current)
        incoming = _restore_unchanged_arr_secrets(incoming, current)
        merged = {**defaults, **current, **incoming}
        # Radarr/Sonarr connections: a payload that doesn't carry the list (an
        # older client, or a page loaded before one was added) keeps the stored one.
        if "arrInstances" not in payload.model_fields_set:
            merged["arrInstances"] = current.get("arrInstances") or []
        # v1.9.99: a page from before v2 doesn't send the tour flag; keep the stored one.
        if "v2_tour_completed" not in payload.model_fields_set:
            merged["v2_tour_completed"] = bool(current.get("v2_tour_completed"))
        # v1.9.139: only its own endpoint moves the last seen version.
        _seen = current.get("last_seen_version")
        if _seen and _version_tuple(_seen):
            merged["last_seen_version"] = _seen
        else:
            merged.pop("last_seen_version", None)
        for nested_key in ("plex", "tmdb", "tvdb", "fanart", "mdblist", "omdb", "posterApi", "wetrakr", "simkl", "floppy", "maintainerr", "seerr", "mediux", "imageQuality", "performance", "automation", "scheduler", "notifications"):
            merged[nested_key] = {
                **defaults.get(nested_key, {}),
                **current.get(nested_key, {}),
                **incoming.get(nested_key, {}),
            }
        # An older client/payload that omits posterApi entirely would otherwise be
        # filled with schema defaults (key "", enabled False) by the model and wipe the
        # stored section; only an explicitly-sent posterApi may change it.
        if "posterApi" not in payload.model_fields_set:
            merged["posterApi"] = current.get("posterApi") or defaults.get("posterApi")
        if "omdb" not in payload.model_fields_set:
            merged["omdb"] = current.get("omdb") or defaults.get("omdb")
        if "maintainerr" not in payload.model_fields_set:
            merged["maintainerr"] = current.get("maintainerr") or defaults.get("maintainerr")
        if "seerr" not in payload.model_fields_set:
            merged["seerr"] = current.get("seerr") or defaults.get("seerr")
        if "mediux" not in payload.model_fields_set:
            merged["mediux"] = current.get("mediux") or defaults.get("mediux")
        else:
            # A client from before creator ranking (Quirk #250) sends only apiKey; the
            # model fills the other fields with defaults, which mustn't wipe them.
            _mdx_set = getattr(payload.mediux, "model_fields_set", set())
            for _f in ("creatorRanking", "retryUnranked", "retryUnrankedDays", "switchToRanked", "switchHandPicked"):
                if _f not in _mdx_set and _f in (current.get("mediux") or {}):
                    merged["mediux"][_f] = current["mediux"][_f]

        # mediaServers/libraryGroups are top-level LIST fields, unlike the dict-shaped
        # keys above -- {**current, **incoming} means `incoming`'s value wins outright
        # whenever the key is present, with no protection at all against an incoming
        # payload that's empty/incomplete for a reason unrelated to the user actually
        # wanting to clear it (a stale in-memory store on the sending tab, a request
        # racing an in-flight load, etc.). Both are bound directly to the frontend
        # store with no local staging ref (Quirk #79/#119), so every real settings
        # save is supposed to echo back the CURRENT full list -- an empty incoming
        # list when the DB already has real entries is far more likely a bug on the
        # sending side than a deliberate "remove every server/group" action, and this
        # app has already been burned twice by exactly this shape of silent-wipe bug
        # (Quirk #60's original missing-field case, Quirk #62's libraryGroups case).
        # Reported live: a real mediaServers wipe from an unrelated settings save left
        # Media Mirror's "Run Now" failing with "Source server 'plex-1' is not
        # configured/enabled" even though every other part of the UI still showed
        # Plex as configured (libraryGroups, a separate setting, was untouched).
        for list_key in ("mediaServers", "libraryGroups"):
            # The frontend sets allow_empty_media_servers only when the user
            # actually removed server(s) this save -- removing the LAST one
            # legitimately sends an empty list, which this guard would
            # otherwise silently undo.
            if list_key == "mediaServers" and allow_empty_media_servers:
                continue
            incoming_list = incoming.get(list_key)
            current_list = current.get(list_key)
            if isinstance(current_list, list) and current_list and (not isinstance(incoming_list, list) or not incoming_list):
                logger.warning(
                    "[UI_SETTINGS] Incoming '%s' was empty/missing but %d already-saved entr%s existed -- "
                    "keeping the existing entries instead of silently wiping them",
                    list_key, len(current_list), "y" if len(current_list) == 1 else "ies",
                )
                merged[list_key] = current_list

        # overlayRefresh is edited only from its own page (saved straight to the
        # DB), so a Settings save -- which sends whatever the store loaded --
        # must not overwrite it with an older copy.
        stored_refresh = {g.get("id"): g.get("overlayRefresh") for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        for g in merged.get("libraryGroups") or []:
            if isinstance(g, dict) and g.get("id") in stored_refresh:
                g["overlayRefresh"] = stored_refresh[g.get("id")]

        # Media Mirror's config is also saved from its own page, so keep the
        # stored copy. The one Settings-side edit to it is removing a media
        # server, which drops that server from the mirror: redo that here for
        # every server that was saved before but is missing from this save.
        stored_mirror = {g.get("id"): g.get("mirror") for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        before_ids = {s.get("id") for s in (current.get("mediaServers") or []) if isinstance(s, dict)}
        after_ids = {s.get("id") for s in (merged.get("mediaServers") or []) if isinstance(s, dict)}
        removed_ids = before_ids - after_ids
        for g in merged.get("libraryGroups") or []:
            if not isinstance(g, dict) or g.get("id") not in stored_mirror:
                continue
            mirror = stored_mirror[g.get("id")]
            if isinstance(mirror, dict) and removed_ids:
                mirror = dict(mirror)
                mirror["targetServerIds"] = [t for t in (mirror.get("targetServerIds") or []) if t not in removed_ids]
                if mirror.get("sourceServerId") in removed_ids:
                    mirror["sourceServerId"] = None
                    mirror["enabled"] = False
            g["mirror"] = mirror

        # The preferred server (the library pages' "Show from" picker) and the
        # manual collection matches are saved by their own endpoints too
        # (/library-group/preferred-server, /collection-matching). A store loaded
        # before that change would put the old value back, so keep the stored
        # copy; only removing a media server clears its entries here.
        stored_groups = {g.get("id"): g for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        for g in merged.get("libraryGroups") or []:
            if not isinstance(g, dict) or g.get("id") not in stored_groups:
                continue
            stored = stored_groups[g.get("id")]
            pref = stored.get("preferredServerId")
            g["preferredServerId"] = None if pref in removed_ids else pref
            overrides = stored.get("collectionMatchOverrides") or {}
            if isinstance(overrides, dict):
                g["collectionMatchOverrides"] = {k: v for k, v in overrides.items()
                                                 if str(k).split(":", 1)[0] not in removed_ids}

        # Poster mode rules: a group whose payload doesn't carry posterModeRules
        # (an older client, or a store loaded before the field existed) keeps
        # the stored list; an explicit list, including [], replaces it.
        sent_rules = set()
        if "libraryGroups" in payload.model_fields_set:
            for pg in payload.libraryGroups or []:
                if "posterModeRules" in pg.model_fields_set:
                    sent_rules.add(pg.id)
        stored_rules = {g.get("id"): g.get("posterModeRules") for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        for g in merged.get("libraryGroups") or []:
            if isinstance(g, dict) and g.get("id") not in sent_rules and g.get("id") in stored_rules:
                g["posterModeRules"] = stored_rules[g.get("id")] or []

        # The library default poster plan (v1.9.43): kept when not sent, like the rules.
        sent_default = set()
        if "libraryGroups" in payload.model_fields_set:
            for pg in payload.libraryGroups or []:
                if "posterModeDefault" in pg.model_fields_set:
                    sent_default.add(pg.id)
        stored_default = {g.get("id"): g.get("posterModeDefault") for g in (current.get("libraryGroups") or [])
                          if isinstance(g, dict)}
        for g in merged.get("libraryGroups") or []:
            if not isinstance(g, dict):
                continue
            if g.get("id") not in sent_default and g.get("id") in stored_default:
                g["posterModeDefault"] = stored_default[g.get("id")]
            if g.get("posterModeDefault") not in (None, "overlay_only", "leave_alone", "mediux", "mediux_overlay"):
                g["posterModeDefault"] = None

        # A group's Radarr/Sonarr link: kept when the group's payload doesn't
        # carry the field, and cleared when the instance no longer exists.
        sent_arr = set()
        if "libraryGroups" in payload.model_fields_set:
            for pg in payload.libraryGroups or []:
                if "arrInstanceId" in pg.model_fields_set:
                    sent_arr.add(pg.id)
        stored_arr = {g.get("id"): g.get("arrInstanceId") for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        stored_groups = {g.get("id"): g for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        arr_ids_after = {i.get("id") for i in (merged.get("arrInstances") or []) if isinstance(i, dict)}
        for g in merged.get("libraryGroups") or []:
            if not isinstance(g, dict):
                continue
            if g.get("id") not in sent_arr and g.get("id") in stored_arr:
                g["arrInstanceId"] = stored_arr[g.get("id")]
            from ..arr_client import ARR_NONE, fitting_arr_id, library_arr_id
            # "none" (v1.9.156): unticked on every Radarr/Sonarr card, kept as is.
            if g.get("arrInstanceId") and g.get("arrInstanceId") != ARR_NONE \
                    and g.get("arrInstanceId") not in arr_ids_after:
                g["arrInstanceId"] = None
            # One Radarr/Sonarr per library (v1.9.145): a library with none
            # gets the first enabled one of its kind, as webhooks already did.
            if not g.get("arrInstanceId") and g.get("members"):
                # A group no Radarr/Sonarr served until now starts with the one that fits (4K with 4K).
                had = library_arr_id(stored_groups.get(g.get("id")) or {}, current.get("arrInstances") or []) if g.get("id") in stored_groups else ""
                g["arrInstanceId"] = (library_arr_id if had else fitting_arr_id)(g, merged.get("arrInstances") or []) or None

        # Track an explicit Plex removal (see PlexSettings.ignoreEnvCredentials).
        # Computed here rather than trusted from the payload: the frontend
        # rebuilds the plex object from scratch on every save and never sends it.
        current_plex = current.get("plex") or {}
        merged_plex = merged.get("plex") or {}
        if (merged_plex.get("url") or "").strip():
            merged_plex["ignoreEnvCredentials"] = False
        elif (current_plex.get("url") or "").strip():
            merged_plex["ignoreEnvCredentials"] = True
            logger.info("[UI_SETTINGS] Plex removed -- PLEX_URL/PLEX_TOKEN environment variables will be ignored from now on")
        else:
            merged_plex["ignoreEnvCredentials"] = bool(current_plex.get("ignoreEnvCredentials"))
        merged["plex"] = merged_plex

        # Artwork plans (v1.9.93): a plan that differs from the one the stored
        # settings give was edited on the page, so it's written into those
        # settings; an unchanged one is ignored (other fields sent with it, for
        # example from the poster setup guide, win). The plan itself isn't stored.
        from .. import art_plan
        stored_groups = {g.get("id"): g for g in (current.get("libraryGroups") or []) if isinstance(g, dict)}
        for g in merged.get("libraryGroups") or []:
            if not isinstance(g, dict):
                continue
            plan = g.pop("artPlan", None)
            if not isinstance(plan, dict):
                continue
            before = stored_groups.get(g.get("id"))
            try:
                if before is not None and art_plan.same(plan, art_plan.from_legacy(before, current)):
                    continue
                art_plan.apply(g, merged, plan)
                logger.info("[UI_SETTINGS] Artwork plan saved for library group %s", g.get("name") or g.get("id"))
            except Exception as e:
                logger.warning("[UI_SETTINGS] Couldn't save the artwork plan for %s: %s", g.get("id"), e)

        merged = _normalize_plex_payload(merged)
        _apply_runtime_settings(merged)

        # Save to database (ensure DB exists)
        try:
            db.save_ui_settings(merged)
        except Exception as db_err:
            if "no such table: settings" in str(db_err):
                logger.warning("[DB] Settings table missing; initializing database before save...")
                db.init_database()
                db.save_ui_settings(merged)
            else:
                raise
        logger.info("[UI_SETTINGS] Saved to database")

        # Radarr/Sonarr: drop the stored tags of removed instances, and of ones
        # whose address or key changed (they came from another server).
        try:
            from .. import arr_client
            _arr_sig = lambda i: (str(i.get("type") or ""), str(i.get("url") or ""), str(i.get("apiKey") or ""))
            _arr_before = {i.get("id"): i for i in (current.get("arrInstances") or []) if isinstance(i, dict)}
            _arr_after = {i.get("id"): i for i in (merged.get("arrInstances") or []) if isinstance(i, dict)}
            for _iid, _inst in _arr_before.items():
                if _iid not in _arr_after or _arr_sig(_arr_after[_iid]) != _arr_sig(_inst):
                    arr_client.delete_instance_data(str(_iid))
        except Exception as arr_err:
            logger.debug("[UI_SETTINGS] Radarr/Sonarr tag cleanup failed: %s", arr_err)

        # A different Maintainerr server (or key) makes the stored snapshot of
        # removal dates meaningless; drop it so the next render fetches anew.
        _mtr_before = current.get("maintainerr") or {}
        _mtr_after = merged.get("maintainerr") or {}
        _mtr_key = lambda d: (str(d.get("url") or ""), str(d.get("apiKey") or ""))
        if _mtr_key(_mtr_before) != _mtr_key(_mtr_after):
            try:
                from .. import maintainerr_data
                maintainerr_data.clear()
            except Exception as mtr_err:
                logger.debug("[UI_SETTINGS] Clearing the Maintainerr snapshot failed: %s", mtr_err)

        # Same for Seerr: another server (or key) means other requests.
        _srr_key = lambda d: (str(d.get("url") or ""), str(d.get("apiKey") or ""))
        if _srr_key(current.get("seerr") or {}) != _srr_key(merged.get("seerr") or {}):
            try:
                from .. import seerr_data
                seerr_data.clear()
            except Exception as srr_err:
                logger.debug("[UI_SETTINGS] Clearing the Seerr snapshot failed: %s", srr_err)

        # Apply retry scheduler setting
        try:
            from ..scheduler import schedule_poster_retry, cancel_poster_retry
            automation = merged.get("automation", {})
            if automation.get("retryUntilTemplateMet", False):
                interval_hours = float(automation.get("retryIntervalHours", 24))
                schedule_poster_retry(interval_hours)
            else:
                cancel_poster_retry()
        except Exception as retry_sched_err:
            logger.debug("[UI_SETTINGS] Failed to apply retry scheduler: %s", retry_sched_err)

        # Apply cleanup scheduler setting
        try:
            from ..scheduler import schedule_cleanup, cancel_cleanup
            scheduler_settings = merged.get("scheduler", {})
            if scheduler_settings.get("cleanupEnabled", False):
                schedule_cleanup(
                    scheduler_settings.get("cleanupCronExpression", "0 3 * * 0"),
                    scheduler_settings.get("cleanupCategories") or list(_DEFAULT_CLEANUP_CATEGORIES),
                    int(scheduler_settings.get("cleanupHistoryDays", 180)),
                )
            else:
                cancel_cleanup()
        except Exception as cleanup_sched_err:
            logger.debug("[UI_SETTINGS] Failed to apply cleanup scheduler: %s", cleanup_sched_err)

        # Apply the library scan schedule when it changed (v1.9.140): the setup
        # wizard saves it with the rest of the settings, and until now it only
        # took effect after a restart.
        try:
            from ..scheduler import schedule_library_scan, cancel_library_scan, scan_library_ids
            old_s, new_s = current.get("scheduler") or {}, merged.get("scheduler") or {}
            key = lambda sc: (bool(sc.get("enabled")), str(sc.get("cronExpression") or ""), scan_library_ids(sc))
            if key(old_s) != key(new_s):
                if new_s.get("enabled"):
                    schedule_library_scan(str(new_s.get("cronExpression") or "0 1 * * *"), scan_library_ids(new_s))
                else:
                    cancel_library_scan()
        except Exception as scan_sched_err:
            logger.debug("[UI_SETTINGS] Failed to apply the library scan schedule: %s", scan_sched_err)

        # Schedules follow the Timezone setting, so re-time them when it changes.
        if str(current.get("timezone") or "") != str(merged.get("timezone") or ""):
            try:
                from ..scheduler import apply_schedule_timezone
                apply_schedule_timezone()
            except Exception as tz_err:
                logger.debug("[UI_SETTINGS] Re-timing schedules failed: %s", tz_err)

        # Delete JSON files after successful migration
        for json_file in [_settings_file, _legacy_settings_file]:
            if json_file.exists():
                try:
                    backup_path = json_file.with_suffix(".json.migrated")
                    json_file.rename(backup_path)
                    logger.info(f"[UI_SETTINGS] Migrated {json_file} to database, backed up as .migrated")
                except Exception as e:
                    logger.warning(f"[UI_SETTINGS] Could not remove {json_file}: {e}")

        # Return merged view including environment overrides so UI reflects runtime values
        merged_with_env = merged.copy()
        env_overrides = _env_overrides()
        for nested_key, nested_values in env_overrides.items():
            merged_with_env[nested_key] = {**merged_with_env.get(nested_key, {}), **nested_values}
        return _mask_arr_secrets(_mask_media_server_secrets(_mask_secrets(merged_with_env)))
    except Exception as e:
        logger.error(f"[UI_SETTINGS] Failed to save settings: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't save the settings. The log has the details.")
