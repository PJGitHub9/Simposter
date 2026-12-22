# backend/api/backup.py
"""Backup and restore original Plex posters."""
import json
import os
import re
import shutil
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import requests
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional

from ..config import settings, plex_session, plex_headers, logger
from .. import database as db
from ..save_paths import resolve_library_label
from .movies import fetch_and_cache_logo, fetch_and_cache_backdrop, fetch_and_cache_square_art, fetch_and_cache_thumb_art
from .save import normalize_logo_for_plex, normalize_backdrop_for_plex

router = APIRouter()

# Logos/Backdrops/Square Art each get their own subfolder within a library's
# backup dir -- avoids filename collisions with posters (which would otherwise
# share the exact same "Title (Year).ext" naming) and lets each asset type be
# backed up/restored/deleted independently, matching the per-type checkbox UI.
# Posters deliberately stay in the library's own base dir with NO subfolder --
# that's the original, pre-existing layout, and changing it would silently
# strand any backup a user already has on disk from before this feature.
_ASSET_SUBDIRS = {"logo": "logos", "backdrop": "backdrops", "square_art": "square_art", "thumb_art": "thumb_art"}
_VALID_ASSET_TYPES = {"poster", "logo", "backdrop", "square_art", "thumb_art"}

# Plex upload endpoint (relative to /library/metadata/{rating_key}/) + which
# save.py normalize function to run bytes through first, per asset type --
# mirrors plexsend.py's manual per-item send endpoints exactly, since a backup
# restore should be exactly as safe/correct as a normal manual send.
_RESTORE_ENDPOINT = {"poster": "posters", "logo": "clearLogos", "backdrop": "arts", "square_art": "squareArts"}


def _get_backup_root() -> Path:
    """Get backup root directory. Computed at call time so settings.CONFIG_DIR is fully resolved."""
    return Path(settings.CONFIG_DIR) / "backups"


def _check_library_id(library_id) -> str:
    """Refuse a library id that could point outside the backups folder.

    The id is used as a folder name (old layout) and in the rename migration
    below, so "..", "/" or "\\" would let a request read, move or delete any
    folder the server can reach.
    """
    lid = str(library_id)
    if not lid or lid in (".", "..") or "/" in lid or "\\" in lid or "\x00" in lid:
        raise HTTPException(400, "Invalid library id")
    return lid


def _inside(path: Path, root: Path) -> bool:
    """True when `path` resolves to `root` or somewhere below it."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _get_backup_dir(library_id: str, asset_type: str = "poster") -> Path:
    """Get backup directory for a library, checking both new (library name) and old (library ID) locations."""
    library_id = _check_library_id(library_id)
    backup_dir = _get_backup_dir_unchecked(library_id, asset_type)
    if not _inside(backup_dir, _get_backup_root()) or backup_dir.resolve() == _get_backup_root().resolve():
        raise HTTPException(400, "Invalid library id")
    return backup_dir


def _non_plex_server_label(library_id: str) -> Optional[str]:
    """For a Jellyfin, Emby or Silo library, the name of its server, so its
    backups get their own folder. None for a Plex library.

    A Plex library and a Jellyfin library in the same Library Group used to get
    the same folder (both named after the group), so one server's backup
    replaced the other's files and the restore list sent them to the wrong item.
    """
    try:
        ui = db.get_ui_settings() or {}
    except Exception:
        return None
    plex = ui.get("plex") or {}
    plex_ids = {str(m.get("id", "")) for m in
                (plex.get("libraryMappings") or []) + (plex.get("tvShowLibraryMappings") or [])}
    if str(library_id) in plex_ids:
        return None
    servers = {s.get("id"): s for s in (ui.get("mediaServers") or [])}
    for g in ui.get("libraryGroups") or []:
        for mem in g.get("members") or []:
            if str(mem.get("libraryId", "")) != str(library_id):
                continue
            server = servers.get(mem.get("serverId")) or {}
            stype = (server.get("type") or "").lower()
            if stype == "plex":
                return None
            return (server.get("name") or "").strip() or stype.capitalize() or None
    return None


def _shared_label_folder_is_free(backup_root: Path, label: str, library_id: str) -> bool:
    """True when the plain group-named folder can be handed to this library:
    no Plex library and no other non-Plex library uses the same label."""
    try:
        ui = db.get_ui_settings() or {}
    except Exception:
        return False
    plex = ui.get("plex") or {}
    for m in (plex.get("libraryMappings") or []) + (plex.get("tvShowLibraryMappings") or []):
        if _sanitize_filename(resolve_library_label(str(m.get("id", "")), keep_raw_id=True)) == label:
            return False
    for g in ui.get("libraryGroups") or []:
        for mem in g.get("members") or []:
            other = str(mem.get("libraryId", ""))
            if other and other != str(library_id) \
                    and _sanitize_filename(resolve_library_label(other, keep_raw_id=True)) == label:
                return False
    return True


def _get_backup_dir_unchecked(library_id: str, asset_type: str = "poster") -> Path:
    backup_root = _get_backup_root()

    # Try new location (library name)
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    plain_top = backup_root / _sanitize_filename(library_name)
    new_top = plain_top
    server_label = _non_plex_server_label(library_id)
    if server_label:
        new_top = backup_root / _sanitize_filename(f"{library_name} ({server_label})")
        # A Jellyfin/Emby-only install already has its backups in the plain
        # group-named folder: move them over once, but only when no other
        # library shares that folder (then nobody else's files go with them).
        if new_top != plain_top and plain_top.is_dir() and not new_top.exists() \
                and _shared_label_folder_is_free(backup_root, plain_top.name, library_id):
            try:
                plain_top.rename(new_top)
                logger.info("[BACKUP] Renamed backup folder %s -> %s", plain_top.name, new_top.name)
            except OSError as e:
                logger.warning("[BACKUP] Could not rename backup folder %s: %s", plain_top, e)
    # One-time migration: a library whose backup was created before it had a
    # readable label (e.g. a Jellyfin library saved under its raw GUID) gets
    # its whole folder renamed to the readable name, so old and new backups
    # don't end up split across two folders.
    old_top = backup_root / str(library_id)
    if old_top != new_top and old_top.is_dir() and not new_top.exists() \
            and not re.fullmatch(r"\d+", str(library_id)):
        try:
            old_top.rename(new_top)
            logger.info("[BACKUP] Renamed backup folder %s -> %s", old_top.name, new_top.name)
        except OSError as e:
            logger.warning("[BACKUP] Could not rename backup folder %s: %s", old_top, e)
    new_dir = new_top
    subdir = _ASSET_SUBDIRS.get(asset_type)
    if subdir:
        new_dir = new_dir / subdir
    if new_dir.exists():
        return new_dir

    # Fall back to old location (library ID) for backward compatibility --
    # posters only, since logo/backdrop/square_art never existed under the old
    # ID-keyed layout in the first place (this whole feature is new). Only
    # fall back if the old dir actually has a real prior backup in it --
    # otherwise a library that's never been backed up before would get its
    # very first backup created under the bare ID folder instead of the
    # library-name folder every other asset type already uses.
    if not subdir:
        old_dir = backup_root / str(library_id)
        if old_dir.exists():
            return old_dir
    return new_dir  # Return even if doesn't exist - caller will handle


def _sanitize_filename(name: str) -> str:
    """Sanitize a string for use as a filename (remove invalid chars, keep readability)."""
    safe = re.sub(r'[<>:"/\\|?*]', '', name)
    safe = safe.strip('. ')
    return safe or 'unknown'


def _normalize_title(title: str) -> str:
    """Normalize a title for fuzzy matching (lowercase, strip punctuation)."""
    t = title.lower().strip()
    t = re.sub(r'[^\w\s]', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _parse_filename(filename: str) -> dict:
    """Parse a backup filename to extract title, year, and optional season_index."""
    stem = Path(filename).stem
    # Try "Title (Year) - Season XX"
    m = re.match(r'^(.+?)\s*\((\d{4})\)\s*-\s*Season\s*(\d+)$', stem)
    if m:
        return {"title": m.group(1).strip(), "year": int(m.group(2)), "season_index": int(m.group(3))}
    # Try "Title - Season XX" (no year)
    m = re.match(r'^(.+?)\s*-\s*Season\s*(\d+)$', stem)
    if m:
        return {"title": m.group(1).strip(), "year": None, "season_index": int(m.group(2))}
    # Try "Title (Year)"
    m = re.match(r'^(.+?)\s*\((\d{4})\)$', stem)
    if m:
        return {"title": m.group(1).strip(), "year": int(m.group(2))}
    # Just a title
    return {"title": stem.strip(), "year": None}


# ---------------------------------------------------------------------------
# Progress tracking (same pattern as batch_status in batch.py)
# ---------------------------------------------------------------------------
backup_status = {
    "state": "idle",
    "total": 0,
    "processed": 0,
    "current_movie": "",
    "current_step": "",
    "started_at": None,
    "finished_at": None,
    "error": None,
}
backup_status_lock = threading.Lock()


def _update_backup_status(updates: dict):
    with backup_status_lock:
        backup_status.update(updates)


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------
class BackupStartRequest(BaseModel):
    library_id: str
    media_type: str = "movie"
    include_seasons: bool = True
    # Which asset type(s) to back up in this run -- any of "poster", "logo",
    # "backdrop", "square_art". Defaults to poster-only so any existing caller
    # that doesn't know about this field keeps its exact original behavior.
    asset_types: List[str] = ["poster"]


class RestorePreviewRequest(BaseModel):
    library_id: str
    media_type: str = "movie"
    asset_type: str = "poster"


class RestoreExecuteItem(BaseModel):
    filename: str
    rating_key: str


class RestoreExecuteRequest(BaseModel):
    library_id: str
    items: List[RestoreExecuteItem]
    asset_type: str = "poster"


# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------
def _load_manifest(backup_dir: Path) -> dict:
    """Load the manifest.json from a backup directory."""
    manifest_path = backup_dir / "manifest.json"
    if manifest_path.exists():
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_manifest(backup_dir: Path, manifest: dict):
    """Save the manifest.json to a backup directory."""
    manifest_path = backup_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def _manifest_put(manifest: dict, filename: str, entry: dict) -> None:
    """Add one file to a manifest that started from the folder's existing one.
    An older entry for the same item under another file name (the title was
    renamed) is dropped so a restore doesn't apply that item twice."""
    key, kind = entry.get("rating_key"), entry.get("type")
    for old in [k for k, v in manifest.items()
                if k != filename and isinstance(v, dict) and v.get("rating_key") == key and v.get("type") == kind]:
        manifest.pop(old, None)
    manifest[filename] = entry


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/backup/progress")
def api_backup_progress():
    with backup_status_lock:
        return dict(backup_status)


@router.get("/backup/status/{library_id}")
def api_backup_status(library_id: str, media_type: str = "movie", asset_type: str = "poster"):
    """Return backup info derived from the filesystem, for one asset type."""
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    backup_dir = _get_backup_dir(library_id, asset_type)
    logger.debug("[BACKUP] Status check for library %s (%s) asset_type=%s, path: %s", library_id, library_name, asset_type, backup_dir)
    if not backup_dir.exists():
        return {"count": 0, "last_date": None, "total_size": 0, "path": str(backup_dir)}

    files = [f for f in backup_dir.iterdir() if f.is_file() and f.suffix in (".jpg", ".jpeg", ".png", ".webp")]
    if not files:
        return {"count": 0, "last_date": None, "total_size": 0, "path": str(backup_dir)}

    total_size = sum(f.stat().st_size for f in files)
    latest_mtime = max(f.stat().st_mtime for f in files)
    last_date = datetime.fromtimestamp(latest_mtime, tz=timezone.utc).isoformat()

    return {"count": len(files), "last_date": last_date, "total_size": total_size, "path": str(backup_dir)}


@router.get("/backup/status-all/{library_id}")
def api_backup_status_all(library_id: str, media_type: str = "movie"):
    """Status for all four asset types in one call, so the UI can show all of
    them without four sequential round-trips."""
    return {
        asset_type: api_backup_status(library_id, media_type, asset_type)
        for asset_type in _VALID_ASSET_TYPES
    }


@router.get("/backup/file/{library_id}/{filename:path}")
def api_backup_file(library_id: str, filename: str, media_type: str = "movie", asset_type: str = "poster"):
    """Serve a backup image file for thumbnails in the restore preview."""
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    backup_dir = _get_backup_dir(library_id, asset_type)
    file_path = backup_dir / filename
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(404, "File not found")
    try:
        file_path.resolve().relative_to(backup_dir.resolve())
    except ValueError:
        raise HTTPException(403, "Access denied")
    return FileResponse(file_path, media_type="image/jpeg")


@router.post("/backup/start")
def api_backup_start(req: BackupStartRequest):
    """Start backing up the selected asset type(s) for a library."""
    _check_library_id(req.library_id)
    with backup_status_lock:
        if backup_status["state"] == "running":
            raise HTTPException(409, "A backup/restore operation is already running")

    asset_types = [a for a in req.asset_types if a in _VALID_ASSET_TYPES] or ["poster"]

    if req.media_type == "tv-show":
        items = db.get_cached_tv_shows(library_id=req.library_id)
    else:
        items = db.get_cached_movies(library_id=req.library_id)

    if not items:
        raise HTTPException(404, "No items found in cache for this library. Run a library scan first.")

    is_tv = req.media_type == "tv-show"
    # Seasons only apply to posters -- logos/backdrops/square art have no
    # per-season variant anywhere else in this app either.
    est_total = 0
    for at in asset_types:
        est_total += len(items)
        if at == "poster" and is_tv and req.include_seasons:
            est_total += len(items)  # rough estimate; refined once seasons are actually fetched

    _update_backup_status({
        "state": "running",
        "total": est_total,
        "processed": 0,
        "current_movie": "",
        "current_step": "Starting backup...",
        "started_at": time.time(),
        "finished_at": None,
        "error": None,
    })

    thread = threading.Thread(
        target=_run_backup,
        args=(req.library_id, items, is_tv, req.include_seasons, asset_types),
        daemon=True,
    )
    thread.start()

    return {"status": "started", "total": est_total, "asset_types": asset_types}


@router.post("/backup/restore/preview")
def api_restore_preview(req: RestorePreviewRequest):
    """Scan backup folder and auto-match files to Plex items. Returns a review list."""
    backup_dir = _get_backup_dir(req.library_id, req.asset_type)
    if not backup_dir.exists():
        raise HTTPException(404, "No backup found for this library")

    files = [f for f in backup_dir.iterdir() if f.is_file() and f.suffix in (".jpg", ".jpeg", ".png", ".webp")]
    if not files:
        raise HTTPException(404, "No backup files found for this library")

    manifest = _load_manifest(backup_dir)

    # Load cached items for name-based matching
    if req.media_type == "tv-show":
        cached_items = db.get_cached_tv_shows(library_id=req.library_id)
    else:
        cached_items = db.get_cached_movies(library_id=req.library_id)

    # Build lookup indexes
    title_year_lookup = {}  # "normalized_title|year" -> item
    title_lookup = {}       # "normalized_title" -> item
    for item in cached_items:
        title = item.get("title", "")
        year = item.get("year")
        norm = _normalize_title(title)
        if norm and year:
            title_year_lookup[f"{norm}|{year}"] = item
        if norm and norm not in title_lookup:
            title_lookup[norm] = item

    results = []
    for f in sorted(files, key=lambda x: x.name.lower()):
        filename = f.name
        file_size = f.stat().st_size
        entry = {
            "filename": filename,
            "file_size": file_size,
            "rating_key": None,
            "plex_title": None,
            "match_type": "unmatched",
            "is_season": False,
        }

        # 1. Try manifest match (most reliable)
        manifest_entry = manifest.get(filename, {})
        if manifest_entry.get("rating_key"):
            entry["rating_key"] = manifest_entry["rating_key"]
            entry["plex_title"] = manifest_entry.get("title", "")
            entry["match_type"] = "manifest"
            entry["is_season"] = manifest_entry.get("type") == "season"
            results.append(entry)
            continue

        # 2. Try filename parsing + matching against cached items
        parsed = _parse_filename(filename)
        parsed_title = parsed.get("title", "")
        parsed_year = parsed.get("year")
        parsed_season = parsed.get("season_index")
        norm_parsed = _normalize_title(parsed_title)

        matched_item = None
        if norm_parsed and parsed_year:
            matched_item = title_year_lookup.get(f"{norm_parsed}|{parsed_year}")
        if not matched_item and norm_parsed:
            matched_item = title_lookup.get(norm_parsed)

        if matched_item:
            if parsed_season is not None:
                # Season poster — find the season's rating_key
                show_key = matched_item.get("rating_key", "")
                season_key = None
                # Try cached seasons first
                seasons = matched_item.get("seasons") or []
                for s in seasons:
                    idx = s.get("index") or s.get("season_index")
                    if idx is not None and int(idx) == parsed_season:
                        season_key = s.get("rating_key") or s.get("key") or s.get("ratingKey")
                        break
                # Fallback: fetch seasons from Plex API
                if not season_key and show_key:
                    plex_seasons = _get_show_seasons(show_key)
                    for s in plex_seasons:
                        if s.get("index") == parsed_season:
                            season_key = s.get("key")
                            break
                if season_key:
                    entry["rating_key"] = season_key
                    entry["plex_title"] = f"{matched_item.get('title', '')} - Season {parsed_season}"
                    entry["match_type"] = "name_match"
                    entry["is_season"] = True
            else:
                entry["rating_key"] = matched_item.get("rating_key", "")
                title_display = matched_item.get("title", "")
                if matched_item.get("year"):
                    title_display += f" ({matched_item['year']})"
                entry["plex_title"] = title_display
                entry["match_type"] = "name_match"

        results.append(entry)

    return {
        "items": results,
        "total": len(results),
        "matched": sum(1 for r in results if r["match_type"] != "unmatched"),
        "unmatched": sum(1 for r in results if r["match_type"] == "unmatched"),
    }


@router.post("/backup/restore/execute")
def api_restore_execute(req: RestoreExecuteRequest):
    """Execute restore for user-confirmed file-to-rating_key pairs."""
    with backup_status_lock:
        if backup_status["state"] == "running":
            raise HTTPException(409, "A backup/restore operation is already running")

    # Determine media type from backup folder or first item
    media_type = "movie"  # default
    # Try to infer from first item's rating_key by checking cache
    if req.items:
        first_key = req.items[0].rating_key
        if db.get_cached_tv_shows(library_id=req.library_id):
            for show in db.get_cached_tv_shows(library_id=req.library_id):
                if show.get("rating_key") == first_key:
                    media_type = "tv-show"
                    break

    asset_type = req.asset_type if req.asset_type in _VALID_ASSET_TYPES else "poster"
    backup_dir = _get_backup_dir(req.library_id, asset_type)
    if not backup_dir.exists():
        raise HTTPException(404, "No backup found for this library")

    if not req.items:
        raise HTTPException(400, "No items to restore")

    valid_items = []
    for item in req.items:
        file_path = backup_dir / item.filename
        if not _inside(file_path, backup_dir):
            continue
        if file_path.exists() and file_path.is_file():
            valid_items.append({
                "file_path": file_path,
                "rating_key": item.rating_key,
                "filename": item.filename,
            })

    if not valid_items:
        raise HTTPException(404, "No valid files found to restore")

    _update_backup_status({
        "state": "running",
        "total": len(valid_items),
        "processed": 0,
        "current_movie": "",
        "current_step": "Starting restore...",
        "started_at": time.time(),
        "finished_at": None,
        "error": None,
    })

    thread = threading.Thread(
        target=_restore_selected,
        args=(valid_items, asset_type),
        daemon=True,
    )
    thread.start()

    return {"status": "started", "total": len(valid_items)}


@router.get("/backup/library-items/{library_id}")
def api_library_items(library_id: str, media_type: str = "movie"):
    """Return cached library items for manual match assignment in the restore preview."""
    if media_type == "tv-show":
        cached = db.get_cached_tv_shows(library_id=library_id)
    else:
        cached = db.get_cached_movies(library_id=library_id)

    items = []
    for c in cached:
        title = c.get("title", "")
        year = c.get("year")
        rating_key = c.get("rating_key", "")
        items.append({
            "rating_key": rating_key,
            "title": f"{title} ({year})" if year else title,
            "year": year,
        })
        # For TV shows, include seasons
        if media_type == "tv-show":
            seasons = c.get("seasons") or []
            # If no seasons in cache, fetch from Plex
            if not seasons and rating_key:
                seasons = _get_show_seasons(rating_key)
            for s in seasons:
                sk = s.get("rating_key") or s.get("key") or s.get("ratingKey")
                si = s.get("index") or s.get("season_index")
                if sk and si is not None:
                    items.append({
                        "rating_key": sk,
                        "title": f"{title} - Season {si}",
                        "year": year,
                        "is_season": True,
                    })

    return {"items": items}


@router.delete("/backup/delete/{library_id}")
def api_backup_delete(library_id: str, media_type: str = "movie", asset_type: str = "poster"):
    """Delete all backup files for a library, for one asset type."""
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    backup_dir = _get_backup_dir(library_id, asset_type)
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
        logger.info("[BACKUP] Deleted %s backup folder for library %s", asset_type, library_id)
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Full copies of every library's artwork (v1.9.160, backend/full_copy.py)
# ---------------------------------------------------------------------------
class FullCopyStartRequest(BaseModel):
    title_cards: bool = True
    kind: str = "manual"  # "setup" from the setup wizard


class FullCopyRestoreRequest(BaseModel):
    library_keys: Optional[List[str]] = None
    art_types: Optional[List[str]] = None
    title_keys: Optional[List[str]] = None


def _full_copy_or_404(copy_id: str) -> dict:
    from .. import full_copy
    try:
        info = full_copy.get_copy(copy_id)
    except ValueError:
        info = None
    if not info:
        raise HTTPException(404, "Backup not found")
    return info


@router.get("/backup/full-copy/estimate")
def api_full_copy_estimate(title_cards: bool = True):
    from .. import full_copy
    return full_copy.estimate(title_cards)


@router.post("/backup/full-copy/start")
def api_full_copy_start(req: FullCopyStartRequest):
    from .. import full_copy
    try:
        return full_copy.start(req.title_cards, "setup" if req.kind == "setup" else "manual")
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@router.get("/backup/full-copy/status")
def api_full_copy_status():
    from .. import full_copy
    return full_copy.status()


@router.get("/backup/full-copies")
def api_full_copies():
    from .. import full_copy
    return {"copies": full_copy.list_copies()}


@router.get("/backup/full-copies/{copy_id}/titles")
def api_full_copy_titles(copy_id: str, library: str):
    from .. import full_copy
    _full_copy_or_404(copy_id)
    return {"titles": full_copy.titles(copy_id, library)}


@router.get("/backup/full-copies/{copy_id}/file")
def api_full_copy_file(copy_id: str, library: str, path: str):
    from .. import full_copy
    _full_copy_or_404(copy_id)
    p = full_copy.file_path(copy_id, library, path)
    if not p:
        raise HTTPException(404, "File not found")
    return FileResponse(p)


@router.post("/backup/full-copies/{copy_id}/count")
def api_full_copy_count(copy_id: str, req: FullCopyRestoreRequest):
    from .. import full_copy
    _full_copy_or_404(copy_id)
    return {"files": full_copy.count_selected(copy_id, req.library_keys, req.art_types, req.title_keys)}


@router.post("/backup/full-copies/{copy_id}/restore")
def api_full_copy_restore(copy_id: str, req: FullCopyRestoreRequest):
    from .. import full_copy
    _full_copy_or_404(copy_id)
    try:
        n = full_copy.restore(copy_id, req.library_keys, req.art_types, req.title_keys)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    if not n:
        raise HTTPException(404, "Nothing in this backup matches what you picked.")
    return {"status": "started", "files": n}


@router.delete("/backup/full-copies/{copy_id}")
def api_full_copy_delete(copy_id: str):
    from .. import full_copy
    _full_copy_or_404(copy_id)
    try:
        full_copy.delete_copy(copy_id)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Background workers
# ---------------------------------------------------------------------------
def _download_poster(rating_key: str, out_path: Path, server_id: Optional[str] = None) -> bool:
    """Download a poster by rating_key. Returns True on success.

    Resolves server_id per-item (db.get_server_id_for_rating_key()) rather
    than taking a server_id parameter -- matches the exact pattern
    art_cache.py's fetch_and_cache() already established (Quirk #65/#120) for
    Logo/Backdrop/Square Art, so a Jellyfin/Emby-linked library's items are
    backed up correctly with zero new request-schema fields needed: the
    library_id a backup run is scoped to already resolves to the right
    server's own cached items via db.get_cached_movies()/get_cached_tv_shows(),
    so every rating_key this function ever receives already belongs to the
    right server -- this just needs to fetch from wherever that actually is."""
    try:
        from .. import database as db
        # A season isn't in the item caches, so its show's server is passed in
        # (looked up alone it would default to Plex).
        server_id = server_id or db.get_server_id_for_rating_key(rating_key)
        if server_id != "plex-1":
            from ..media_server import get_client, ImageType
            client = get_client(server_id)
            if not client:
                return False
            data = client.download_image(rating_key, ImageType.POSTER)
            if not data:
                return False
            out_path.write_bytes(data)
            return True

        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/thumb"
        resp = plex_session.get(url, headers=plex_headers(), timeout=10, stream=True)
        if resp.status_code != 200:
            return False
        with open(out_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return True
    except Exception as e:
        logger.debug("[BACKUP] Download error for key=%s: %s", rating_key, e)
        return False


def _get_show_seasons(show_rating_key: str) -> list:
    """Fetch seasons for a TV show. Returns list of {key, title, index}.

    Same per-item server_id resolution as _download_poster() above. Plex
    keeps its original direct XML fetch (list_seasons() was deliberately never
    added to PlexClient/the abstract MediaServerClient interface -- Quirk
    #100's own established scope -- so there's no abstraction to route
    through for Plex here, same as api_tv_show_seasons()). A non-Plex client
    with no list_seasons() method (guarded via hasattr, matching
    api_tv_show_seasons()'s identical defensive check) returns no seasons
    rather than raising."""
    try:
        from .. import database as db
        server_id = db.get_server_id_for_rating_key(show_rating_key)
        if server_id != "plex-1":
            from ..media_server import get_client
            client = get_client(server_id)
            if not client or not hasattr(client, "list_seasons"):
                return []
            return client.list_seasons(show_rating_key)

        url = f"{settings.PLEX_URL}/library/metadata/{show_rating_key}/children"
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)

        seasons = []
        for directory in root.findall(".//Directory"):
            season_key = directory.get("ratingKey")
            season_title = directory.get("title", "")
            season_index = directory.get("index")
            if season_key and season_index is not None:
                seasons.append({
                    "key": season_key,
                    "title": season_title,
                    "index": int(season_index),
                })
        seasons.sort(key=lambda s: s["index"])
        return seasons
    except Exception as e:
        logger.debug("[BACKUP] Failed to fetch seasons for show %s: %s", show_rating_key, e)
        return []


def _backup_library(library_id: str, items: list, is_tv: bool, include_seasons: bool, progress_offset: int = 0) -> tuple:
    """Download all posters for a library from Plex using human-readable filenames.
    Returns (succeeded, failed). Does NOT set the final "done" status itself --
    see _run_backup(), which may be running this as one of several selected
    asset types in the same operation."""
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    backup_dir = _get_backup_dir(library_id, "poster")
    backup_dir.mkdir(parents=True, exist_ok=True)
    logger.info("[BACKUP] Saving %d posters for library '%s' to: %s (tv=%s, seasons=%s)", len(items), library_name, backup_dir, is_tv, include_seasons)

    # Start from the folder's manifest: a run that skips or fails an item must
    # not drop the entry for the file an earlier run left there.
    manifest = _load_manifest(backup_dir)
    succeeded = 0
    failed = 0
    total_items = len(items)
    _update_backup_status({"total": progress_offset + total_items})

    for idx, item in enumerate(items):
        rating_key = item.get("rating_key") or item.get("key", "")
        title = item.get("title", "Unknown")
        year = item.get("year")

        if year:
            base_name = f"{_sanitize_filename(title)} ({year})"
        else:
            base_name = _sanitize_filename(title)

        filename = f"{base_name}.jpg"

        _update_backup_status({
            "processed": progress_offset + idx,
            "current_movie": title,
            "current_step": f"Downloading poster ({idx + 1}/{total_items})",
        })

        out_path = backup_dir / filename
        if _download_poster(rating_key, out_path):
            _manifest_put(manifest, filename, {
                "rating_key": rating_key,
                "title": title,
                "year": year,
                "type": "tv-show" if is_tv else "movie",
            })
            succeeded += 1
        else:
            failed += 1

        if is_tv and include_seasons:
            show_server = db.get_server_id_for_rating_key(rating_key)
            seasons = _get_show_seasons(rating_key)
            if seasons:
                total_items += len(seasons)
                _update_backup_status({"total": progress_offset + total_items})

                for season in seasons:
                    season_key = season["key"]
                    season_index = season["index"]
                    season_filename = f"{base_name} - Season {season_index:02d}.jpg"

                    _update_backup_status({
                        "current_movie": f"{title} - Season {season_index}",
                        "current_step": "Downloading season poster",
                    })

                    season_out = backup_dir / season_filename
                    if _download_poster(season_key, season_out, server_id=show_server):
                        _manifest_put(manifest, season_filename, {
                            "rating_key": season_key,
                            "title": f"{title} - Season {season_index}",
                            "year": year,
                            "type": "season",
                            "parent_key": rating_key,
                            "season_index": season_index,
                        })
                        succeeded += 1
                    else:
                        failed += 1

    _save_manifest(backup_dir, manifest)
    logger.info("[BACKUP] Library %s poster backup complete: %d/%d succeeded (path: %s)", library_id, succeeded, succeeded + failed, backup_dir)
    return succeeded, failed


# Which fetch_and_cache_X function (imported from movies.py, backing the same
# Logo/Backdrop/Square Art disk caches those library-browsing grids use) to
# call for each non-poster asset type. Reused rather than writing a second,
# parallel "download this asset from Plex" implementation -- see art_cache.py's
# make_art_cache() and CLAUDE.md Quirk #42/#49 for why this is the one function
# that already knows how to fetch each of these correctly.
_FETCH_AND_CACHE = {
    "logo": fetch_and_cache_logo,
    "backdrop": fetch_and_cache_backdrop,
    "square_art": fetch_and_cache_square_art,
    # Jellyfin/Emby only (Quirk #153); Plex items are skipped, not counted as failures.
    "thumb_art": fetch_and_cache_thumb_art,
}


# Art types each kind of server has a slot for. An item on a server without
# that slot is skipped, not counted as a failed download.
_SERVER_ART = {
    "plex": {"logo", "backdrop", "square_art"},
    "jellyfin": {"logo", "backdrop", "thumb_art"},
    "emby": {"logo", "backdrop", "thumb_art"},
    "silo": {"logo", "backdrop"},
}


def _server_has_art(server_id: str, asset_type: str, cache: Optional[dict] = None) -> bool:
    if cache is not None and server_id in cache:
        kind = cache[server_id]
    else:
        kind = "plex" if server_id == "plex-1" else ""
        if not kind:
            try:
                from ..mediux_follow import _server_type
                kind = _server_type(server_id)
            except Exception:
                kind = ""
        if cache is not None:
            cache[server_id] = kind
    return asset_type in _SERVER_ART.get(kind, {asset_type})


def _backup_art_library(library_id: str, items: list, asset_type: str, progress_offset: int = 0) -> tuple:
    """Back up logo/backdrop/square_art/thumb_art for a library. No season
    variants for these (unlike posters) -- one file per movie/show. Returns
    (succeeded, failed, skipped); skipped counts items whose server has no
    slot for this art type."""
    library_name = resolve_library_label(library_id, keep_raw_id=True)
    backup_dir = _get_backup_dir(library_id, asset_type)
    backup_dir.mkdir(parents=True, exist_ok=True)
    fetch_and_cache = _FETCH_AND_CACHE[asset_type]
    logger.info("[BACKUP] Saving %d %s files for library '%s' to: %s", len(items), asset_type, library_name, backup_dir)

    # Start from the folder's manifest: a run that skips or fails an item must
    # not drop the entry for the file an earlier run left there.
    manifest = _load_manifest(backup_dir)
    succeeded = 0
    failed = 0
    skipped = 0
    server_kinds: dict = {}
    total_items = len(items)
    _update_backup_status({"total": progress_offset + total_items})

    for idx, item in enumerate(items):
        rating_key = item.get("rating_key") or item.get("key", "")
        title = item.get("title", "Unknown")
        year = item.get("year")
        base_name = f"{_sanitize_filename(title)} ({year})" if year else _sanitize_filename(title)

        _update_backup_status({
            "processed": progress_offset + idx,
            "current_movie": title,
            "current_step": f"Downloading {asset_type.replace('_', ' ')} ({idx + 1}/{total_items})",
        })
        if not _server_has_art(db.get_server_id_for_rating_key(rating_key), asset_type, server_kinds):
            skipped += 1
            continue

        try:
            # force_refresh=True: a backup should reflect what's CURRENTLY in
            # Plex, not whatever this app's own cache happened to have last --
            # this also has the (desirable, not just tolerated) side effect of
            # refreshing that live cache to match, same as a fresh scan would.
            # The cache keeps a downscaled copy (cache_images.py); the backup
            # gets the full-size original written straight to its file.
            backup_path = fetch_and_cache(rating_key, force_refresh=True, full_copy_to=backup_dir / base_name)
        except Exception as e:
            logger.debug("[BACKUP] %s fetch failed for %s: %s", asset_type, rating_key, e)
            backup_path = None

        if backup_path:
            _manifest_put(manifest, backup_path.name, {"rating_key": rating_key, "title": title, "year": year})
            succeeded += 1
        else:
            failed += 1

    _save_manifest(backup_dir, manifest)
    logger.info("[BACKUP] Library %s %s backup complete: %d/%d succeeded, %d skipped (the server has no %s) (path: %s)",
                library_id, asset_type, succeeded, succeeded + failed, skipped, asset_type.replace("_", " "), backup_dir)
    return succeeded, failed, skipped


def _run_backup(library_id: str, items: list, is_tv: bool, include_seasons: bool, asset_types: list):
    """Thread target for /backup/start -- runs each selected asset type in
    turn (sequentially, within the one "running" operation the status lock
    already limits to one at a time) and sets the final "done" status once."""
    total_succeeded = 0
    total_failed = 0
    total_skipped = 0
    processed_offset = 0

    for asset_type in asset_types:
        skipped = 0
        if asset_type == "poster":
            succeeded, failed = _backup_library(library_id, items, is_tv, include_seasons, processed_offset)
        else:
            succeeded, failed, skipped = _backup_art_library(library_id, items, asset_type, processed_offset)
        total_succeeded += succeeded
        total_failed += failed
        total_skipped += skipped
        processed_offset += succeeded + failed + skipped

    _update_backup_status({
        "state": "done",
        "processed": processed_offset,
        "total": processed_offset,
        "current_movie": "",
        "current_step": f"Backup complete: {total_succeeded} saved, {total_failed} failed"
                        + (f", {total_skipped} skipped (art the server doesn't have)" if total_skipped else ""),
        "finished_at": time.time(),
    })


def _restore_selected(items: list, asset_type: str = "poster"):
    """Restore user-confirmed asset files, for one asset type.

    Resolves server_id per-item (same pattern as _download_poster()/
    _get_show_seasons() above) -- a restore's items list comes from whatever
    library the backup was originally scoped to, so each rating_key already
    belongs to whichever server that library lives on; this just needs to
    upload there instead of always assuming Plex."""
    from .. import database as db
    from ..media_server import get_client, ImageType

    succeeded = 0
    failed = 0
    total = len(items)
    endpoint_segment = _RESTORE_ENDPOINT.get(asset_type, "posters")
    image_type_for_asset = {
        "poster": ImageType.POSTER, "logo": ImageType.LOGO,
        "backdrop": ImageType.BACKDROP, "square_art": ImageType.SQUARE_ART,
        "thumb_art": ImageType.THUMB_ART,
    }.get(asset_type, ImageType.POSTER)

    for idx, item in enumerate(items):
        file_path = item["file_path"]
        rating_key = item["rating_key"]
        filename = item["filename"]

        _update_backup_status({
            "processed": idx,
            "current_movie": Path(filename).stem,
            "current_step": f"Restoring {asset_type.replace('_', ' ')} ({idx + 1}/{total})",
        })

        try:
            payload = file_path.read_bytes()
            content_type = {".png": "image/png", ".webp": "image/webp"}.get(file_path.suffix.lower(), "image/jpeg")

            # Posters restore exactly as they always have -- these bytes came
            # straight from Plex's own /thumb, a byte-for-byte round trip back
            # to Plex needs no re-encode. Logo/backdrop/square_art go through
            # the same PIL normalize pass plexsend.py's manual sends already
            # use (Quirk #26/#28: never forward raw source bytes unnormalized
            # to a Plex image-upload endpoint).
            if asset_type == "logo":
                payload, content_type = normalize_logo_for_plex(payload, content_type)
            elif asset_type in ("backdrop", "square_art", "thumb_art"):
                payload, content_type = normalize_backdrop_for_plex(payload, content_type)

            server_id = db.get_server_id_for_rating_key(rating_key)
            if server_id != "plex-1":
                client = get_client(server_id)
                if not client:
                    raise RuntimeError(f"No configured/enabled media server for server_id={server_id}")
                # square_art on a non-Plex server raises NotImplementedError
                # (Quirk #59, no Jellyfin/Emby equivalent exists) -- caught by
                # this function's own broad except below, counted as a normal
                # per-item failure rather than aborting the whole restore run.
                client.upload_image(rating_key, image_type_for_asset, payload, content_type)
            elif asset_type == "thumb_art":
                raise NotImplementedError("Plex has no thumb art slot")
            else:
                url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/{endpoint_segment}"
                headers = {
                    "X-Plex-Token": settings.PLEX_TOKEN,
                    "Content-Type": content_type,
                }
                resp = requests.post(url, headers=headers, data=payload, timeout=20)
                resp.raise_for_status()
            # A restore sets the item's art on purpose: use it as the baseline
            # for drift detection (poster_drift.py).
            try:
                from .. import poster_drift
                poster_drift.record_sent(server_id, rating_key, payload, asset_type)
            except Exception:
                pass
            succeeded += 1
        except Exception as e:
            logger.debug("[BACKUP] Error restoring %s (key=%s): %s", filename, rating_key, e)
            failed += 1

    _update_backup_status({
        "state": "done",
        "processed": total,
        "current_movie": "",
        "current_step": f"Restore complete: {succeeded} restored, {failed} failed",
        "finished_at": time.time(),
    })
    logger.info("[BACKUP] Selective restore complete: %d/%d succeeded", succeeded, total)
