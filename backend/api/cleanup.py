"""Manual, on-demand cleanup for Simposter's own disk cache and DB bloat.

Conceptually modeled on Kometa-Team's ImageMaid (github.com/Kometa-Team/ImageMaid),
which does the equivalent job for Plex's own image cache -- but scoped entirely to
files/rows Simposter itself already owns and writes, so (unlike ImageMaid) this
never needs a second filesystem mount into Plex's own server data directory.

Every destructive action goes through a reversible "trash" step first (files moved,
DB rows exported to JSON), mirroring ImageMaid's own move/restore/clear split --
nothing is ever permanently deleted except via the explicit, separately-confirmed
"Empty Trash" action. See CLAUDE.md's Cleanup Tool quirk if this file is touched
again.
"""
import re
import shutil
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional

import threading

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import database as db
from .. import kept_files
from ..auth import is_login_file
from ..config import (
    settings,
    plex_headers,
    plex_session,
    logger,
    POSTER_CACHE_DIR,
    LOGO_CACHE_DIR,
    ART_CACHE_DIR,
    SQUARE_ART_CACHE_DIR,
)

router = APIRouter()

TRASH_DIR = Path(settings.CONFIG_DIR) / "cache" / "_cleanup_trash"
OVERLAY_CACHE_DIR = Path(settings.CONFIG_DIR) / "overlays"
OVERLAY_ASSETS_DIR = Path(settings.CONFIG_DIR) / "assets"

# A scan's results are only trusted for this long -- past it, "Clean Selected"
# requires a fresh scan rather than acting on what could be a stale world-view
# (files may have changed, a library may have been rescanned, etc.).
_SCAN_TTL_SECONDS = 600

# Populated by /scan, consumed by /clean. Category id -> list of absolute file
# paths (for file-backed categories) or asset ids (for "overlay_assets").
# poster_history isn't cached here -- its candidate set is just "rows older than
# N days," recomputed identically and safely at clean time.
_last_scan: Dict[str, List[str]] = {}
_last_scan_at: Optional[float] = None
_last_scan_history_days: int = 180


def _human_bytes(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} GB"


def _scan_dir_orphans(cache_dir: Path, known_keys: set) -> List[Path]:
    """Files directly inside `cache_dir` whose filename (minus extension) isn't
    a rating_key Simposter currently has a movie_cache/tv_cache row for. TV show
    posters are cached as tv_<rating_key> (tv_shows._save_poster_cache), so that
    prefix is stripped before the lookup."""
    orphans: List[Path] = []
    if not cache_dir.exists():
        return orphans
    for f in cache_dir.iterdir():
        if not f.is_file():
            continue
        stem = f.stem
        if stem in known_keys or (stem.startswith("tv_") and stem[3:] in known_keys):
            continue
        orphans.append(f)
    return orphans


def _history_thumbnail_orphans() -> List[Path]:
    """History thumbnails no poster_history row points at. Files from the last
    hour are skipped: the thumbnail is written just before its row."""
    from ..config import HISTORY_THUMBNAIL_DIR
    d = Path(HISTORY_THUMBNAIL_DIR)
    if not d.is_dir():
        return []
    referenced = db.get_referenced_history_thumbnails()
    cutoff = time.time() - 3600
    out: List[Path] = []
    for f in d.iterdir():
        try:
            if f.is_file() and f.name not in referenced and f.stat().st_mtime < cutoff:
                out.append(f)
        except OSError:
            pass
    return out


def _poster_api_thumb(row_id) -> Path:
    from ..poster_api_store import cache_dir
    return cache_dir() / "thumbs" / f"{row_id}.jpg"


def _dir_size(paths: List[Path]) -> int:
    total = 0
    for p in paths:
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


class CleanRequest(BaseModel):
    categories: List[str]
    # 0 would move every history entry to the trash; at least one day is kept.
    history_days: int = Field(180, ge=1)


# One clean at a time: the scheduled job and the Clean button share the last scan.
_clean_lock = threading.Lock()


class TrashActionRequest(BaseModel):
    batch_id: str


@router.get("/cleanup/schedule")
def api_cleanup_schedule_status():
    """Next-run info for the scheduled cleanup job, if one is currently active --
    enabled/cron/categories themselves live in the regular settings (Settings ->
    Cleanup applies/cancels the actual job as a side effect of saving, same as
    the poster-retry scheduler), this just exposes what the live APScheduler job
    computed so the UI can show "Next run: ..."."""
    from ..scheduler import get_cleanup_schedule
    info = get_cleanup_schedule()
    return {"active": info is not None, "next_run_time": info.get("next_run_time") if info else None}


@router.get("/cleanup/scan")
def api_cleanup_scan(history_days: int = Query(180, ge=1)):
    """Dry-run report only -- never modifies or deletes anything. Computes every
    category's orphan candidates fresh and caches them (see _last_scan above) so
    the follow-up /cleanup/clean call acts on exactly what was shown, not a
    possibly-different recomputation."""
    global _last_scan, _last_scan_at, _last_scan_history_days

    # Collections and seasons are cached in the same folders as movies and shows,
    # so they count as known too (live collection posters were trashed as orphans).
    known_keys = db.get_all_item_keys()
    preset_blob = db.get_all_preset_reference_blob()
    overlay_elements_blob = db.get_all_overlay_elements_blob()
    known_template_preset_pairs = db.get_all_preset_template_pairs()

    categories = []
    scan: Dict[str, List[str]] = {}

    # --- Disk cache: poster / logo / backdrop / square art -------------------
    def add_file_category(cid: str, label: str, description: str, cache_dir: Path, include_thumbs: bool = False):
        orphans = _scan_dir_orphans(cache_dir, known_keys)
        if include_thumbs:
            orphans += _scan_dir_orphans(cache_dir / "thumbs", known_keys)
        scan[cid] = [str(p) for p in orphans]
        categories.append({
            "id": cid,
            "label": label,
            "description": description,
            "kind": "files",
            "count": len(orphans),
            "bytes": _dir_size(orphans),
        })

    add_file_category(
        "poster_cache", "Orphaned poster cache",
        "Cached posters for movies, shows, seasons and collections no longer in your library, as of the last scan.",
        Path(POSTER_CACHE_DIR), include_thumbs=True,
    )
    add_file_category(
        "logo_cache", "Orphaned logo cache",
        "Cached clearlogos for items no longer in your library, as of the last scan.",
        Path(LOGO_CACHE_DIR),
    )
    add_file_category(
        "backdrop_cache", "Orphaned backdrop cache",
        "Cached backdrops (and their generated thumbnails) for items no longer in your library.",
        Path(ART_CACHE_DIR), include_thumbs=True,
    )
    add_file_category(
        "square_art_cache", "Orphaned square art cache",
        "Cached square art (and its generated thumbnails) for items no longer in your library.",
        Path(SQUARE_ART_CACHE_DIR), include_thumbs=True,
    )

    # --- Overlay-only clean copies (backend/overlay_only.py, poster modes) ----
    from ..overlay_only import clean_base_orphans
    clean_orphans = clean_base_orphans()
    scan["clean_base"] = [str(p) for p in clean_orphans]
    categories.append({
        "id": "clean_base",
        "label": "Clean base posters",
        "description": "Other apps' posters kept for Server's poster + overlays titles that are no longer in your library.",
        "kind": "files",
        "count": len(clean_orphans),
        "bytes": _dir_size(clean_orphans),
    })

    # --- Title card clean copies nothing will draw on again (v2.2.0-beta.27) ---
    from ..title_card_overlays import leftover_bases
    card_leftovers = leftover_bases()
    scan["title_card_base"] = [str(p) for p in card_leftovers]
    categories.append({
        "id": "title_card_base",
        "label": "Leftover title card bases",
        "description": "Clean copies of episode title cards (kept so overlays are drawn on the server's own card) "
                        "for shows no longer in your library as of the last scan, for example a show your media "
                        "server re-imported under a new id.",
        "kind": "files",
        "count": len(card_leftovers),
        "bytes": _dir_size(card_leftovers),
    })

    # --- Resend cache, kept sent copies, History thumbnails ------------------
    all_item_keys = db.get_all_item_keys()
    resend_orphans = [p for d in kept_files.finished_dirs("poster_renders") for p in _scan_dir_orphans(d, all_item_keys)]
    scan["poster_renders"] = [str(p) for p in resend_orphans]
    categories.append({
        "id": "poster_renders",
        "label": "Orphaned resend copies",
        "description": "Saved posters for the resend arrow whose item is no longer in your library "
                        "(for example a Jellyfin or Silo item that was re-imported under a new id).",
        "kind": "files",
        "count": len(resend_orphans),
        "bytes": _dir_size(resend_orphans),
    })
    from .. import poster_drift
    sent_orphans = poster_drift.orphan_sent_copies()
    scan["drift_sent"] = [str(p) for p in sent_orphans]
    categories.append({
        "id": "drift_sent",
        "label": "Orphaned sent logo/backdrop copies",
        "description": "Copies kept for \"Put back\" (Changed Outside Simposter) whose item is no longer in your library.",
        "kind": "files",
        "count": len(sent_orphans),
        "bytes": _dir_size(sent_orphans),
    })
    thumb_orphans = _history_thumbnail_orphans()
    scan["history_thumbnails"] = [str(p) for p in thumb_orphans]
    categories.append({
        "id": "history_thumbnails",
        "label": "Orphaned History thumbnails",
        "description": "Thumbnails no History entry points to any more (left behind by trimmed or removed entries).",
        "kind": "files",
        "count": len(thumb_orphans),
        "bytes": _dir_size(thumb_orphans),
    })

    # --- Overlay effect cache (config/overlays/{template_id}/{preset_id}--{sig}.png)
    from ..overlay_cache import is_orphan as is_overlay_cache_orphan
    overlay_cache_orphans: List[Path] = []
    if OVERLAY_CACHE_DIR.exists():
        for template_dir in OVERLAY_CACHE_DIR.iterdir():
            if not template_dir.is_dir():
                continue
            for f in template_dir.iterdir():
                # {preset_id}--{signature}.png (backend/overlay_cache.py); old {preset_id}.png
                # files are leftovers too.
                if f.is_file() and is_overlay_cache_orphan(template_dir.name, f.stem, known_template_preset_pairs):
                    overlay_cache_orphans.append(f)
    scan["overlay_effect_cache"] = [str(p) for p in overlay_cache_orphans]
    categories.append({
        "id": "overlay_effect_cache",
        "label": "Orphaned overlay effect cache",
        "description": "Pre-rendered matte/fade/vignette layers for designs that have since been deleted or renamed.",
        "kind": "files",
        "count": len(overlay_cache_orphans),
        "bytes": _dir_size(overlay_cache_orphans),
    })

    # --- Uploaded files never referenced by any saved preset -----------------
    uploaded_orphans: List[Path] = []
    upload_dir = Path(settings.UPLOAD_DIR)
    if upload_dir.exists():
        for f in upload_dir.iterdir():
            if f.is_file() and f"/api/uploaded/{f.name}" not in preset_blob:
                uploaded_orphans.append(f)
    scan["uploaded_files"] = [str(p) for p in uploaded_orphans]
    categories.append({
        "id": "uploaded_files",
        "label": "Unused uploaded images",
        "description": "Custom posters/logos uploaded in the editor that were never saved into a design. "
                        "Note: a file you just uploaded but haven't saved yet will show here too.",
        "kind": "files",
        "count": len(uploaded_orphans),
        "bytes": _dir_size(uploaded_orphans),
    })

    # --- Overlay Manager assets never referenced by any overlay config -------
    all_assets = db.get_all_overlay_assets()
    orphan_asset_ids = [a["id"] for a in all_assets if a["id"] not in overlay_elements_blob]
    orphan_asset_paths = [OVERLAY_ASSETS_DIR / a["file_path"] for a in all_assets if a["id"] in orphan_asset_ids]
    scan["overlay_assets"] = orphan_asset_ids
    categories.append({
        "id": "overlay_assets",
        "label": "Unused overlay badge assets",
        "description": "Badge/custom images uploaded in Designs → Overlays that no overlay config currently uses.",
        "kind": "files",
        "count": len(orphan_asset_ids),
        "bytes": _dir_size([p for p in orphan_asset_paths if p.exists()]),
    })

    # --- Poster API renders not served within retentionDays (rendered rows only) ---
    from .. import poster_api_store as _pas
    stale_days = _pas.get_settings().retentionDays
    stale_rows = _pas.list_stale_rendered(stale_days)
    scan["poster_api_renders"] = [str(r["id"]) for r in stale_rows]
    stale_bytes = 0
    for r in stale_rows:
        stale_bytes += _dir_size([Path(r["file_path"])] + [p for p in [_poster_api_thumb(r["id"])] if p.exists()])
    categories.append({
        "id": "poster_api_renders",
        "label": f"Poster API renders not served in {stale_days} days",
        "description": "Posters the Poster API rendered on demand that nothing has requested recently. "
                        "Pinned and library posters are never included; they re-render on the next request.",
        "kind": "files",
        "count": len(stale_rows),
        "bytes": stale_bytes,
    })

    # --- Records of what was sent to titles that are gone (v2.3) --------------
    gone_records = db.get_gone_title_records()
    categories.append({
        "id": "gone_records",
        "label": "Records of removed titles",
        "description": f"What Simposter sent to titles that left your library more than {db.GONE_RECORD_DAYS} days ago "
                        "(or came back under a new id). Your History entries stay.",
        "kind": "rows",
        "count": len(gone_records),
        "bytes": 0,
    })

    # --- Old History entries (retention trim, not an orphan) ------------------
    history_count = db.get_poster_history_count_older_than(history_days)
    categories.append({
        "id": "poster_history",
        "label": "Old History entries",
        "description": f"History entries older than {history_days} days.",
        "kind": "rows",
        "count": history_count,
        "bytes": 0,
    })

    _last_scan = scan
    _last_scan_at = time.time()
    _last_scan_history_days = history_days

    total_bytes = sum(c["bytes"] for c in categories)

    # Flag if the reference data itself might be stale -- a library nobody's
    # rescanned in a while makes "orphaned" less trustworthy, not less true.
    stale_cache_warning = None
    try:
        newest = db.get_movie_cache_stats().get("max_updated")
        if newest:
            from datetime import datetime, timezone
            last = datetime.fromisoformat(newest)
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            age_hours = (datetime.now(timezone.utc) - last).total_seconds() / 3600
            if age_hours > 24:
                stale_cache_warning = f"Your library cache is {int(age_hours)} hours old -- consider running a fresh scan before cleaning for the most accurate results."
    except Exception:
        pass

    return {
        "scanned_at": _last_scan_at,
        "history_days": history_days,
        "categories": categories,
        "total_bytes": total_bytes,
        "total_bytes_human": _human_bytes(total_bytes),
        "stale_cache_warning": stale_cache_warning,
    }


def _require_fresh_scan():
    if _last_scan_at is None or (time.time() - _last_scan_at) > _SCAN_TTL_SECONDS:
        raise HTTPException(400, "Scan results are missing or stale -- run a new scan first.")


@router.post("/cleanup/clean")
def api_cleanup_clean(req: CleanRequest):
    """Moves every selected category's scanned candidates into a new trash batch
    instead of deleting them outright -- see the module docstring. Requires a
    /cleanup/scan to have run recently (_SCAN_TTL_SECONDS) so this only ever acts
    on candidates the user actually saw in a report."""
    if not _clean_lock.acquire(blocking=False):
        raise HTTPException(409, "A cleanup is already running")
    try:
        return _clean_locked(req)
    finally:
        _clean_lock.release()


def _clean_locked(req: CleanRequest):
    _require_fresh_scan()

    unknown = [c for c in req.categories if c not in _last_scan and c not in ("poster_history", "gone_records")]
    if unknown:
        raise HTTPException(400, f"Unknown or unscanned categories: {unknown}")

    batch_id = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    batch_dir = TRASH_DIR / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    manifest: Dict = {"batch_id": batch_id, "created_at": time.time(), "categories": {}}
    moved_files = 0
    deleted_rows = 0

    for cid in req.categories:
        if cid == "poster_history":
            rows = db.export_and_delete_poster_history_older_than(req.history_days)
            if rows:
                import json
                (batch_dir / "poster_history.json").write_text(json.dumps(rows, default=str))
                manifest["categories"]["poster_history"] = {"kind": "rows", "count": len(rows)}
                deleted_rows += len(rows)
                # Their thumbnails go to the trash too (restored with the rows).
                still_used = db.get_referenced_history_thumbnails()
                thumb_dir = batch_dir / "history_thumbs"
                moved_thumbs = []
                from ..config import HISTORY_THUMBNAIL_DIR
                wanted = []
                for r in rows:
                    if r.get("thumbnail_path"):
                        wanted.append(r["thumbnail_path"])
                    # Title card previews (v2.2.0-beta.28) go with their row too.
                    wanted.extend(str(Path(HISTORY_THUMBNAIL_DIR) / n) for n in db.card_preview_files(r.get("card_previews")))
                for tp in dict.fromkeys(wanted):
                    if Path(tp).name in still_used:
                        continue
                    src = Path(tp)
                    if src.exists() and not is_login_file(src):
                        thumb_dir.mkdir(exist_ok=True)
                        dest = thumb_dir / src.name
                        shutil.move(str(src), str(dest))
                        moved_thumbs.append({"original_path": str(src), "trashed_path": str(dest)})
                        moved_files += 1
                if moved_thumbs:
                    manifest["categories"]["poster_history_thumbnails"] = {"kind": "files", "files": moved_thumbs}
            continue

        if cid == "gone_records":
            import json
            records = db.get_gone_title_records()   # looked up again: a title may be back since the scan
            if records:
                (batch_dir / "gone_records.json").write_text(json.dumps(records, default=str))
                manifest["categories"]["gone_records"] = {"kind": "gone_rows", "count": len(records)}
                deleted_rows += db.delete_gone_title_records(records)
            continue

        if cid == "overlay_assets":
            asset_ids = _last_scan.get("overlay_assets", [])
            if asset_ids:
                import json
                exported = []
                cat_dir = batch_dir / "overlay_assets"
                cat_dir.mkdir(exist_ok=True)
                for asset_id in asset_ids:
                    asset = db.get_overlay_asset(asset_id)
                    if not asset:
                        continue
                    src = OVERLAY_ASSETS_DIR / asset["file_path"]
                    if src.exists() and not is_login_file(src):
                        dest = cat_dir / src.name
                        shutil.move(str(src), str(dest))
                    exported.append(asset)
                    db.delete_overlay_asset(asset_id)
                    moved_files += 1
                (batch_dir / "overlay_assets.json").write_text(json.dumps(exported, default=str))
                manifest["categories"]["overlay_assets"] = {"kind": "asset_rows", "count": len(exported)}
            continue

        if cid == "poster_api_renders":
            import json
            from .. import poster_api_store as _pas
            wanted = set(_last_scan.get("poster_api_renders", []))
            # Re-check staleness now: a poster served since the scan is no longer a candidate.
            rows = [r for r in _pas.list_stale_rendered(_pas.get_settings().retentionDays)
                    if str(r["id"]) in wanted and r["source"] == "rendered"]
            if rows:
                cat_dir = batch_dir / cid
                cat_dir.mkdir(exist_ok=True)
                exported = []
                for r in rows:
                    entry = {k: r[k] for k in ("media_type", "tmdb_id", "season_index", "preset_key", "source",
                                               "file_path", "title", "preset_hash", "created_at",
                                               "last_served_at", "hits")}
                    src = Path(r["file_path"])
                    if src.exists() and not is_login_file(src):
                        dest = cat_dir / f"{r['id']}_{src.name}"
                        shutil.move(str(src), str(dest))
                        entry["trashed_path"] = str(dest)
                        moved_files += 1
                    thumb = _poster_api_thumb(r["id"])
                    if thumb.exists():
                        tdest = cat_dir / f"{r['id']}_thumb.jpg"
                        shutil.move(str(thumb), str(tdest))
                        entry["trashed_thumb"] = str(tdest)
                        moved_files += 1
                    db.poster_api_cache_delete(r["media_type"], r["tmdb_id"], r["season_index"],
                                               r["preset_key"], r["source"])
                    exported.append(entry)
                    deleted_rows += 1
                (batch_dir / "poster_api_renders.json").write_text(json.dumps(exported, default=str))
                manifest["categories"]["poster_api_renders"] = {"kind": "poster_api_rows", "count": len(exported)}
            continue

        # Plain file categories: preserve the original absolute path in the
        # manifest so Restore can put each file back exactly where it came from.
        paths = _last_scan.get(cid, [])
        if not paths:
            continue
        cat_dir = batch_dir / cid
        cat_dir.mkdir(exist_ok=True)
        moved = []
        for original in paths:
            src = Path(original)
            if not src.exists():
                continue
            # Namespace by a short hash of the original path to avoid collisions
            # between e.g. the top-level cache file and its thumbs/ counterpart,
            # which otherwise share the same filename.
            dest = cat_dir / f"{abs(hash(str(src))) % 100000}_{src.name}"
            shutil.move(str(src), str(dest))
            moved.append({"original_path": str(src), "trashed_path": str(dest)})
            moved_files += 1
        manifest["categories"][cid] = {"kind": "files", "files": moved}

    import json
    (batch_dir / "manifest.json").write_text(json.dumps(manifest, default=str))

    logger.info("[CLEANUP] Batch %s: moved %d files, deleted %d rows", batch_id, moved_files, deleted_rows)

    # Force a fresh scan before any further clean -- the files just moved are
    # gone from their original locations now, so the cached candidate lists for
    # any category not included in this request are still valid, but it's not
    # worth the complexity of partial invalidation for a manually-triggered,
    # infrequent action.
    global _last_scan_at
    _last_scan_at = None

    return {"batch_id": batch_id, "moved_files": moved_files, "deleted_rows": deleted_rows}


def _batch_dir(batch_id: str) -> Path:
    """Trash folder for one batch. Batch ids are made by this module
    ("<unix time>-<8 hex>"); anything with a path separator or dots is refused
    so a request can't point the restore or delete at another folder."""
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", batch_id):
        raise HTTPException(400, "Invalid trash batch id")
    return TRASH_DIR / batch_id


def _read_manifest(batch_id: str) -> Dict:
    manifest_path = _batch_dir(batch_id) / "manifest.json"
    if not manifest_path.exists():
        raise HTTPException(404, f"Trash batch {batch_id} not found")
    import json
    return json.loads(manifest_path.read_text())


@router.get("/cleanup/trash")
def api_cleanup_list_trash():
    if not TRASH_DIR.exists():
        return {"batches": []}
    batches = []
    for batch_dir in sorted(TRASH_DIR.iterdir(), reverse=True):
        manifest_path = batch_dir / "manifest.json"
        if not batch_dir.is_dir() or not manifest_path.exists():
            continue
        import json
        try:
            manifest = json.loads(manifest_path.read_text())
        except Exception:
            continue
        total_bytes = sum(f.stat().st_size for f in batch_dir.rglob("*") if f.is_file())
        batches.append({
            "batch_id": manifest.get("batch_id", batch_dir.name),
            "created_at": manifest.get("created_at"),
            "categories": list(manifest.get("categories", {}).keys()),
            "bytes": total_bytes,
            "bytes_human": _human_bytes(total_bytes),
        })
    return {"batches": batches}


@router.post("/cleanup/trash/restore")
def api_cleanup_restore(req: TrashActionRequest):
    manifest = _read_manifest(req.batch_id)
    batch_dir = _batch_dir(req.batch_id)

    restored_files = 0
    restored_rows = 0

    for cid, info in manifest.get("categories", {}).items():
        if info.get("kind") == "files":
            for entry in info.get("files", []):
                src = Path(entry["trashed_path"])
                dest = Path(entry["original_path"])
                if src.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(dest))
                    restored_files += 1
        elif info.get("kind") == "rows" and cid == "poster_history":
            import json
            rows_path = batch_dir / "poster_history.json"
            if rows_path.exists():
                rows = json.loads(rows_path.read_text())
                db.restore_poster_history_rows(rows)
                restored_rows += len(rows)
        elif info.get("kind") == "gone_rows":
            import json
            rows_path = batch_dir / "gone_records.json"
            if rows_path.exists():
                restored_rows += db.restore_gone_title_records(json.loads(rows_path.read_text()))
        elif info.get("kind") == "poster_api_rows" and cid == "poster_api_renders":
            import json
            rows_path = batch_dir / "poster_api_renders.json"
            if rows_path.exists():
                for entry in json.loads(rows_path.read_text()):
                    dest = Path(entry["file_path"])
                    trashed = entry.get("trashed_path")
                    if trashed and Path(trashed).exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(trashed, str(dest))
                        restored_files += 1
                    elif not dest.exists():
                        continue  # nothing to point the row at
                    db.poster_api_cache_restore_row(entry)
                    restored_rows += 1
                    tt = entry.get("trashed_thumb")
                    if tt and Path(tt).exists():
                        new = db.poster_api_cache_get(entry["media_type"], entry["tmdb_id"], entry["season_index"],
                                                      entry["preset_key"], entry["source"])
                        if new:
                            tdest = _poster_api_thumb(new["id"])
                            tdest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(tt, str(tdest))
                            restored_files += 1
        elif info.get("kind") == "asset_rows" and cid == "overlay_assets":
            import json
            rows_path = batch_dir / "overlay_assets.json"
            cat_dir = batch_dir / "overlay_assets"
            if rows_path.exists():
                assets = json.loads(rows_path.read_text())
                for asset in assets:
                    src = cat_dir / Path(asset["file_path"]).name
                    dest = OVERLAY_ASSETS_DIR / asset["file_path"]
                    if src.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(src), str(dest))
                    db.save_overlay_asset(
                        asset["id"], asset["name"], asset["file_path"],
                        asset["file_type"], asset["width"], asset["height"],
                    )
                    restored_rows += 1

    shutil.rmtree(batch_dir, ignore_errors=True)
    logger.info("[CLEANUP] Restored batch %s: %d files, %d rows", req.batch_id, restored_files, restored_rows)
    return {"restored_files": restored_files, "restored_rows": restored_rows}


def _prune_shared() -> None:
    """Emptied trash can leave a title card base's shared file with no episode
    copy linking to it (backend/shared_files.py): remove those."""
    from .. import shared_files
    for name in ("title_card_base", "thumb_base"):
        try:
            shared_files.prune(kept_files.originals_dir(name))
        except Exception as e:
            logger.debug("[CLEANUP] Shared file prune in %s: %s", name, e)


@router.post("/cleanup/trash/empty")
def api_cleanup_empty_batch(req: TrashActionRequest):
    batch_dir = _batch_dir(req.batch_id)
    if not batch_dir.exists():
        raise HTTPException(404, f"Trash batch {req.batch_id} not found")
    freed = sum(f.stat().st_size for f in batch_dir.rglob("*") if f.is_file())
    shutil.rmtree(batch_dir, ignore_errors=True)
    _prune_shared()
    logger.info("[CLEANUP] Permanently emptied trash batch %s (%s)", req.batch_id, _human_bytes(freed))
    return {"bytes_freed": freed}


@router.post("/cleanup/trash/empty-all")
def api_cleanup_empty_all_trash():
    if not TRASH_DIR.exists():
        return {"bytes_freed": 0}
    freed = sum(f.stat().st_size for f in TRASH_DIR.rglob("*") if f.is_file())
    shutil.rmtree(TRASH_DIR, ignore_errors=True)
    TRASH_DIR.mkdir(parents=True, exist_ok=True)
    _prune_shared()
    logger.info("[CLEANUP] Permanently emptied all cleanup trash (%s)", _human_bytes(freed))
    return {"bytes_freed": freed}


# ---------------------------------------------------------------------------
# Plex server maintenance -- plain Plex API calls, no filesystem access to the
# Plex server needed at all. Verified against python-plexapi's real source
# (Library.emptyTrash/cleanBundles/optimize in plexapi/library.py) rather than
# guessed, matching this project's established "pull real source, don't guess
# at Plex API behavior" lesson.
# ---------------------------------------------------------------------------

def _require_plex():
    if not settings.PLEX_URL or not settings.PLEX_TOKEN:
        raise HTTPException(400, "PLEX_URL and PLEX_TOKEN must be set.")


def _plex_target(server_id: str = "plex-1"):
    """(base_url, headers) for a Plex server's maintenance calls. "plex-1" is
    the primary connection (settings.PLEX_URL/PLEX_TOKEN); any other id is an
    additional Plex entry from Settings -> Connections, which keeps its own
    url/token on that entry."""
    if not server_id or server_id == "plex-1":
        _require_plex()
        return settings.PLEX_URL.rstrip("/"), plex_headers()
    from .. import database as _db
    entry = next((s for s in (_db.get_ui_settings() or {}).get("mediaServers") or []
                  if isinstance(s, dict) and s.get("id") == server_id), None)
    if not entry or entry.get("type") != "plex":
        raise HTTPException(404, f"No Plex server with id '{server_id}'")
    if not entry.get("url") or not entry.get("token"):
        raise HTTPException(400, f"Plex server '{server_id}' has no URL/token saved")
    return entry["url"].rstrip("/"), {"X-Plex-Token": entry["token"], "Accept": "application/xml"}


@router.post("/cleanup/plex/empty-trash")
def api_cleanup_plex_empty_trash(server_id: str = "plex-1"):
    """PUT /library/sections/{key}/emptyTrash for every library section -- Plex
    has no single server-wide emptyTrash call, only a per-section one."""
    base, headers = _plex_target(server_id)
    try:
        r = plex_session.get(f"{base}/library/sections", headers=headers, timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)
        section_keys = [d.get("key") for d in root.findall(".//Directory") if d.get("key")]
    except Exception as e:
        raise HTTPException(500, f"Failed to list Plex library sections: {e}")

    emptied = []
    for key in section_keys:
        try:
            plex_session.put(f"{base}/library/sections/{key}/emptyTrash", headers=headers, timeout=30)
            emptied.append(key)
        except Exception as e:
            logger.warning("[CLEANUP] Empty Trash failed for section %s: %s", key, e)
    logger.info("[CLEANUP] Plex (%s) Empty Trash run for %d/%d sections", server_id, len(emptied), len(section_keys))
    return {"sections_emptied": len(emptied), "sections_total": len(section_keys)}


@router.post("/cleanup/plex/clean-bundles")
def api_cleanup_plex_clean_bundles(server_id: str = "plex-1"):
    base, headers = _plex_target(server_id)
    try:
        plex_session.put(f"{base}/library/clean/bundles?async=1", headers=headers, timeout=30)
    except Exception as e:
        raise HTTPException(500, f"Failed to start Clean Bundles: {e}")
    logger.info("[CLEANUP] Plex (%s) Clean Bundles started", server_id)
    return {"status": "started"}


@router.post("/cleanup/plex/optimize-db")
def api_cleanup_plex_optimize_db(server_id: str = "plex-1"):
    base, headers = _plex_target(server_id)
    try:
        plex_session.put(f"{base}/library/optimize?async=1", headers=headers, timeout=30)
    except Exception as e:
        raise HTTPException(500, f"Failed to start Optimize DB: {e}")
    logger.info("[CLEANUP] Plex (%s) Optimize DB started", server_id)
    return {"status": "started"}


# ---------------------------------------------------------------------------
# Jellyfin/Emby server maintenance -- the server's own built-in scheduled
# tasks, started via its API (GET /ScheduledTasks, POST
# /ScheduledTasks/Running/{Id}). Task keys verified against a real Jellyfin
# server's /ScheduledTasks listing. Only these routine cleanup tasks are
# offered -- library scans, migrations and the vaguely named "User data
# cleanup task" are deliberately left out. Matched by the task's stable Key
# (its Id differs per install), and only tasks the server actually reports
# are shown. Emby uses the same API, but its task keys haven't been checked
# against a real Emby server.
# ---------------------------------------------------------------------------

MEDIA_SERVER_MAINTENANCE_TASKS = [
    "OptimizeDatabaseTask",
    "DeleteCacheFiles",
    "DeleteTranscodeFiles",
    "CleanLogFiles",
    "CleanActivityLog",
]


def _jellyfin_like_client(server_id: str):
    from ..media_server import get_client
    from ..media_server.jellyfin_client import JellyfinClient
    client = get_client(server_id)
    if not client or not isinstance(client, JellyfinClient):
        raise HTTPException(404, f"No enabled Jellyfin/Emby server with id '{server_id}'")
    return client


def _fetch_scheduled_tasks(client) -> list:
    import requests as _requests
    try:
        r = _requests.get(f"{client.url}/ScheduledTasks", headers=client._headers(),
                          params={"isHidden": "false"}, timeout=10)
        r.raise_for_status()
        return r.json() or []
    except Exception as e:
        raise HTTPException(502, f"Couldn't read scheduled tasks from {client.server_id}: {e}")


@router.get("/cleanup/media-server/{server_id}/tasks")
def api_cleanup_media_server_tasks(server_id: str):
    """The supported maintenance tasks on one Jellyfin/Emby server, in a fixed
    order, with their current state and last result."""
    client = _jellyfin_like_client(server_id)
    by_key = {t.get("Key"): t for t in _fetch_scheduled_tasks(client)}
    tasks = []
    for key in MEDIA_SERVER_MAINTENANCE_TASKS:
        t = by_key.get(key)
        if not t:
            continue
        last = t.get("LastExecutionResult") or {}
        tasks.append({
            "key": key,
            "name": t.get("Name") or key,
            "description": t.get("Description") or "",
            "state": t.get("State") or "Idle",
            "progress": t.get("CurrentProgressPercentage"),
            "last_run_end": last.get("EndTimeUtc"),
            "last_run_status": last.get("Status"),
        })
    return {"server_id": server_id, "tasks": tasks}


@router.post("/cleanup/media-server/{server_id}/tasks/{task_key}/run")
def api_cleanup_media_server_run_task(server_id: str, task_key: str):
    """Start one supported maintenance task now (asynchronous on the server --
    poll the task list for its state)."""
    if task_key not in MEDIA_SERVER_MAINTENANCE_TASKS:
        raise HTTPException(400, f"'{task_key}' isn't a supported maintenance task")
    client = _jellyfin_like_client(server_id)
    task = next((t for t in _fetch_scheduled_tasks(client) if t.get("Key") == task_key), None)
    if not task or not task.get("Id"):
        raise HTTPException(404, f"Server {server_id} doesn't have the '{task_key}' task")
    import requests as _requests
    try:
        r = _requests.post(f"{client.url}/ScheduledTasks/Running/{task['Id']}", headers=client._headers(), timeout=15)
        r.raise_for_status()
    except Exception as e:
        raise HTTPException(502, f"Failed to start '{task.get('Name') or task_key}' on {server_id}: {e}")
    logger.info("[CLEANUP] Started %s maintenance task '%s'", server_id, task.get("Name") or task_key)
    return {"status": "started", "name": task.get("Name") or task_key}


# ---------------------------------------------------------------------------
# Simposter's own SQLite database -- distinct from the Plex "Optimize DB" call
# above, which only ever touches Plex's own server-side database. This app's
# `simposter.db` accumulates free pages from years of ALTER TABLE migrations
# and cache/history churn (WAL mode never reclaims that space on its own) --
# VACUUM rewrites the file to reclaim it. Manual/confirmed only, like every
# other destructive-ish action in this tool -- never run automatically.
# ---------------------------------------------------------------------------

@router.get("/cleanup/database/stats")
def api_cleanup_database_stats():
    conn = db.connect_other(db.DB_PATH)  # v2.2.0-beta.33: 30 s wait, like get_db()
    try:
        page_count = conn.execute("PRAGMA page_count;").fetchone()[0]
        freelist_count = conn.execute("PRAGMA freelist_count;").fetchone()[0]
        page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
    finally:
        conn.close()
    return {
        "file_size_bytes": page_count * page_size,
        "reclaimable_bytes": freelist_count * page_size,
    }


@router.post("/cleanup/database/vacuum")
def api_cleanup_database_vacuum():
    import sqlite3
    before = Path(db.DB_PATH).stat().st_size
    # VACUUM can't run inside a transaction and needs its own connection --
    # reusing the app's pooled connection here would risk a "cannot VACUUM
    # from within a transaction" error if anything else has one open.
    conn = sqlite3.connect(str(db.DB_PATH), timeout=30, isolation_level=None)
    try:
        conn.execute("VACUUM;")
        conn.execute("PRAGMA optimize;")
    except Exception as e:
        raise HTTPException(500, f"VACUUM failed: {e}")
    finally:
        conn.close()
    after = Path(db.DB_PATH).stat().st_size
    logger.info("[CLEANUP] Database VACUUM: %s -> %s (%s reclaimed)",
                _human_bytes(before), _human_bytes(after), _human_bytes(max(0, before - after)))
    return {"bytes_before": before, "bytes_after": after, "bytes_reclaimed": max(0, before - after)}
