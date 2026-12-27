"""The Local Assets page's endpoints: list, open, delete and rename saved files
under the save roots. Split out of movies.py; movies.py re-exports these names
and includes this router."""
from typing import List
from pathlib import Path
import os
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import auth
from ..config import logger
from ..save_paths import resolve_save_root
from .asset_cache import _image_metadata_cache, _read_image_metadata

router = APIRouter()

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _get_unique_asset_roots() -> List[Path]:
    """Browsable output roots across both the movie and TV save-location templates.
    Most installs have both templates resolve to the same root (the default templates
    both start with "/config/output/{library}/..."), but a user can point them at
    different locations, so Local Assets needs to cover both rather than only the
    legacy single "saveLocation" field it used to read."""
    candidates: List[Path] = []
    for media_type in ("movie", "tv-show"):
        root = resolve_save_root(media_type)
        if root not in candidates:
            candidates.append(root)
    # Drop any root nested inside another candidate — walking the parent already covers it.
    return [r for r in candidates if not any(r != other and r.is_relative_to(other) for other in candidates)]


def _find_asset_under_roots(path: str) -> Path:
    """Resolve a relative asset path against each candidate output root, returning
    the first that both stays within its root (blocks traversal) and exists on disk.
    Raises 403 if `path` escapes every candidate root, or 404 if it's contained but
    doesn't exist anywhere. Only images, like the list: with a save location of
    "/config/..." this reached the database and the login's own file, and could
    delete them (v2.2.0-beta.7)."""
    roots = _get_unique_asset_roots()
    any_contained = False
    for root in roots:
        candidate = (root / path).resolve()
        if candidate.is_relative_to(root):
            any_contained = True
            if candidate.suffix.lower() not in _IMAGE_EXTENSIONS or auth.is_login_file(candidate):
                continue
            if candidate.exists() and candidate.is_file():
                return candidate
    if not any_contained:
        raise HTTPException(status_code=403, detail="Access denied")
    raise HTTPException(status_code=404, detail="File not found")


@router.get("/local-assets")
def api_local_assets():
    """List all saved poster assets from the movie/TV output folders defined in UI settings."""
    try:
        output_roots = _get_unique_asset_roots()

        assets = []
        # Supported image extensions
        image_extensions = _IMAGE_EXTENSIONS

        for output_root in output_roots:
            if not output_root.exists():
                continue
            for root, dirs, files in os.walk(output_root):
                for file in files:
                    file_path = Path(root) / file
                    if file_path.suffix.lower() in image_extensions:
                        try:
                            stat = file_path.stat()
                            rel_path = file_path.relative_to(output_root)

                            # Read library metadata from the image (cached — see
                            # _read_image_metadata — so unchanged files are instant
                            # on repeat "Refresh" clicks instead of re-opening every file)
                            metadata = _read_image_metadata(file_path, stat_result=stat)

                            asset = {
                                "filename": file,
                                "path": str(rel_path),
                                "full_path": str(file_path),
                                "size": stat.st_size,
                                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                                "folder": str(rel_path.parent) if rel_path.parent != Path('.') else ""
                            }

                            # Add library metadata if available
                            if metadata:
                                asset["library_id"] = metadata.get("library_id")
                                asset["library_name"] = metadata.get("library_name")
                                asset["movie_title"] = metadata.get("movie_title")
                                asset["movie_year"] = metadata.get("movie_year")
                                if metadata.get("rating_key"):
                                    asset["rating_key"] = metadata.get("rating_key")
                                    asset["is_tv"] = metadata.get("is_tv", False)

                            assets.append(asset)
                        except Exception as e:
                            logger.debug(f"[LOCAL_ASSETS] Failed to stat {file_path}: {e}")

        # Sort by modified time (newest first)
        assets.sort(key=lambda x: x['modified'], reverse=True)

        logger.info(f"[LOCAL_ASSETS] Found {len(assets)} assets in {[str(r) for r in output_roots]}")
        return {
            "assets": assets,
            "count": len(assets),
            "output_path": str(output_roots[0]) if output_roots else "",
            "output_paths": [str(r) for r in output_roots],
        }
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to list assets: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't list the local assets. The log has the details.")


@router.get("/local-assets/{path:path}")
def api_local_asset_file(path: str):
    """Serve a local asset file."""
    try:
        file_path = _find_asset_under_roots(path)
        return FileResponse(file_path)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to serve file {path}: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't open the file. The log has the details.")


def _delete_local_asset_file(path: str) -> dict:
    """Delete a single local asset file and clean up any empty parent folders left
    behind. Shared by the single-file DELETE endpoint and the bulk-delete endpoint."""
    file_path = _find_asset_under_roots(path)
    output_root = next(r for r in _get_unique_asset_roots() if file_path.is_relative_to(r))

    file_path.unlink()
    logger.info(f"[LOCAL_ASSETS] Deleted file: {file_path}")

    # Clean up empty parent folders
    deleted_folders = []
    parent_dir = file_path.parent
    while parent_dir != output_root and parent_dir > output_root:
        try:
            # Check if directory is empty
            if not any(parent_dir.iterdir()):
                parent_dir.rmdir()
                deleted_folders.append(str(parent_dir.relative_to(output_root)))
                logger.info(f"[LOCAL_ASSETS] Deleted empty folder: {parent_dir}")
                parent_dir = parent_dir.parent
            else:
                # Directory not empty, stop cleanup
                break
        except Exception as e:
            logger.debug(f"[LOCAL_ASSETS] Could not delete folder {parent_dir}: {e}")
            break

    result = {"success": True, "message": f"Deleted {path}"}
    if deleted_folders:
        result["deleted_folders"] = deleted_folders
    return result


@router.delete("/local-assets/{path:path}")
def api_delete_local_asset(path: str):
    """Delete a local asset file."""
    try:
        return _delete_local_asset_file(path)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LOCAL_ASSETS] Failed to delete file {path}: {e}")
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Couldn't delete the file. The log has the details.")


class LocalAssetBulkDeleteRequest(BaseModel):
    paths: List[str]  # relative asset paths, as returned by GET /local-assets


@router.post("/local-assets/delete-bulk")
def api_local_assets_delete_bulk(req: LocalAssetBulkDeleteRequest):
    """Bulk-delete one or more saved local asset files."""
    results = []
    for rel_path in req.paths:
        entry: dict = {"path": rel_path}
        try:
            _delete_local_asset_file(rel_path)
            entry["status"] = "ok"
        except HTTPException as e:
            entry.update(status="error", reason=str(e.detail))
        except Exception as e:
            logger.error(f"[LOCAL_ASSETS] Failed to delete file {rel_path}: {e}")
            entry.update(status="error", reason=str(e))
        results.append(entry)

    succeeded = sum(1 for r in results if r["status"] == "ok")
    return {"status": "ok", "succeeded": succeeded, "total": len(results), "results": results}


class LocalAssetRenameRequest(BaseModel):
    path: str      # relative asset path, as returned by GET /local-assets
    new_name: str  # new file name only (no folders); the extension is kept if omitted


@router.post("/local-assets/rename")
def api_local_asset_rename(req: LocalAssetRenameRequest):
    """Rename a saved asset file within its own folder. The image (and its
    embedded library/rating-key metadata) is untouched, so it can still be
    resent afterwards."""
    file_path = _find_asset_under_roots(req.path)
    output_root = next(r for r in _get_unique_asset_roots() if file_path.is_relative_to(r))

    new_name = (req.new_name or "").strip()
    if not new_name or new_name in (".", "..") or any(c in new_name for c in '/\\<>:"|?*\0'):
        raise HTTPException(400, 'Enter a file name without folders or any of / \\ < > : " | ? *')
    if any(ord(c) < 32 for c in new_name):
        raise HTTPException(400, "File name contains invalid characters")
    # Keep the original extension unless the user typed an image extension of their own.
    image_exts = _IMAGE_EXTENSIONS
    if Path(new_name).suffix.lower() not in image_exts:
        new_name = f"{new_name}{file_path.suffix}"

    target = file_path.with_name(new_name)
    if target.resolve() == file_path.resolve():
        return {"status": "ok", "path": req.path, "filename": file_path.name}
    if target.exists():
        raise HTTPException(409, f'A file named "{new_name}" already exists in this folder')

    file_path.rename(target)
    _image_metadata_cache.pop(str(file_path), None)
    logger.info(f"[LOCAL_ASSETS] Renamed {file_path} -> {target.name}")
    rel = target.relative_to(output_root)
    return {
        "status": "ok",
        "path": str(rel),  # same form GET /local-assets returns
        "filename": target.name,
        "full_path": str(target),
    }
