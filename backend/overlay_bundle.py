"""
Pack overlay configs and the badge/image asset files they use into plain JSON
(files base64-embedded), and unpack them again.

Used by:
- preset export/import (backend/api/presets.py): a preset that uses overlay
  configs carries those configs and their assets with it, so it renders the
  same on another install.
- the full database backup (backend/api/database.py).
"""
import base64
import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import database as db
from .config import settings, logger

# Preset option keys that hold overlay config ids.
OVERLAY_ID_LIST_KEYS = ("overlay_config_ids", "overlay_config_ids_below")
LEGACY_OVERLAY_ID_KEY = "overlay_config_id"


def _assets_dir() -> Path:
    d = Path(settings.CONFIG_DIR) / "assets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def overlay_ids_in_options(options: Optional[Dict[str, Any]]) -> Set[str]:
    """Overlay config ids a preset's options refer to."""
    ids: Set[str] = set()
    if not isinstance(options, dict):
        return ids
    for key in OVERLAY_ID_LIST_KEYS:
        val = options.get(key)
        if isinstance(val, list):
            ids.update(str(v) for v in val if v)
    legacy = options.get(LEGACY_OVERLAY_ID_KEY) or options.get("overlayConfigId")
    if legacy:
        ids.add(str(legacy))
    return ids


def asset_ids_in_elements(elements: Iterable[Dict[str, Any]]) -> Set[str]:
    """Asset ids used by overlay elements (custom images and image-mode badges)."""
    ids: Set[str] = set()
    for el in elements or []:
        if not isinstance(el, dict):
            continue
        if el.get("asset_id"):
            ids.add(str(el["asset_id"]))
        badge_assets = el.get("badge_assets")
        if isinstance(badge_assets, dict):
            ids.update(str(v) for v in badge_assets.values() if v)
    return ids


def _asset_file(asset: Dict[str, Any]) -> Optional[Path]:
    rel = asset.get("file_path") or ""
    base = Path(settings.CONFIG_DIR).resolve()
    try:
        p = (base / rel).resolve()
        p.relative_to(base)
    except Exception:
        return None
    return p if p.is_file() else None


def pack_asset(asset: Dict[str, Any]) -> Dict[str, Any]:
    """Asset row plus its file as base64 (data is None when the file is missing)."""
    path = _asset_file(asset)
    data = base64.b64encode(path.read_bytes()).decode("ascii") if path else None
    return {
        "id": asset["id"],
        "name": asset.get("name"),
        "file_name": Path(asset.get("file_path") or "").name,
        "file_type": asset.get("file_type"),
        "width": asset.get("width"),
        "height": asset.get("height"),
        "data": data,
    }


def build_bundle(config_ids: Optional[Iterable[str]] = None, all_assets: bool = False) -> Dict[str, Any]:
    """
    Overlay configs (all when config_ids is None) and the assets they use.
    all_assets=True also includes assets no config uses (full backup).
    """
    if config_ids is None:
        configs = db.get_all_overlay_configs()
    else:
        configs = [c for c in (db.get_overlay_config(cid) for cid in sorted(set(config_ids))) if c]

    if all_assets:
        assets = db.get_all_overlay_assets()
    else:
        wanted: Set[str] = set()
        for c in configs:
            wanted |= asset_ids_in_elements(c.get("elements") or [])
        assets = [a for a in (db.get_overlay_asset(aid) for aid in sorted(wanted)) if a]

    return {
        "configs": [
            {
                "id": c["id"],
                "name": c.get("name"),
                "elements": c.get("elements") or [],
                "streaming_region": c.get("streaming_region") or "US",
                "conditions": c.get("conditions") or [],
                "notes": c.get("notes") or "",
            }
            for c in configs
        ],
        "assets": [pack_asset(a) for a in assets],
    }


def _safe_file_name(name: str, file_type: Optional[str]) -> str:
    stem = Path(name or "").stem or "asset"
    ext = Path(name or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = "." + (file_type or "png").lower().lstrip(".")
        if ext not in (".png", ".jpg", ".jpeg", ".webp"):
            ext = ".png"
    stem = re.sub(r"[^\w\-]+", "-", stem).strip("-") or "asset"
    return f"{stem}{ext}"


def _write_asset_file(file_name: str, data: bytes, overwrite: bool) -> str:
    """Write an asset file into config/assets; returns the relative file_path."""
    d = _assets_dir()
    target = d / file_name
    if target.exists() and not overwrite and target.read_bytes() != data:
        stem, ext = target.stem, target.suffix
        n = 2
        while (d / f"{stem}-{n}{ext}").exists():
            if (d / f"{stem}-{n}{ext}").read_bytes() == data:
                return f"assets/{stem}-{n}{ext}"
            n += 1
        target = d / f"{stem}-{n}{ext}"
    if not target.exists() or overwrite or target.read_bytes() != data:
        target.write_bytes(data)
    return f"assets/{target.name}"


_IMAGE_FORMATS = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}


def _image_kind(data: bytes) -> Optional[Tuple[str, int, int]]:
    """(extension, width, height) when data is a PNG, JPEG or WebP image, else None."""
    import io
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            width, height = img.size
            img.verify()
    except Exception:
        return None
    ext = _IMAGE_FORMATS.get(fmt or "")
    return (ext, width, height) if ext else None


def restore_assets(assets: list, replace: bool = False) -> Dict[str, int]:
    """Save bundle assets into config/assets and the overlay_assets table.
    Without replace, an asset whose id exists (with its file) is reused.
    Returns counts: saved, reused, missing (no file data in the bundle)."""
    counts = {"saved": 0, "reused": 0, "missing": 0}
    for a in assets or []:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        aid = str(a["id"])
        if not replace:
            existing = db.get_overlay_asset(aid)
            if existing and _asset_file(existing):
                counts["reused"] += 1
                continue
        raw = a.get("data")
        if not raw:
            logger.warning("[OVERLAY_BUNDLE] Asset %s has no file data; skipped", aid)
            counts["missing"] += 1
            continue
        try:
            data = base64.b64decode(raw)
        except Exception:
            logger.warning("[OVERLAY_BUNDLE] Asset %s has invalid file data; skipped", aid)
            counts["missing"] += 1
            continue
        # Only a real PNG, JPEG or WebP is saved, and its type comes from the
        # bytes, never from the file's own file_type (v2.2.0: a bundle could
        # say "svg+xml" and have a script served as Simposter's own page).
        kind = _image_kind(data)
        if not kind:
            logger.warning("[OVERLAY_BUNDLE] Asset %s is not a PNG, JPEG or WebP image; skipped", aid)
            counts["missing"] += 1
            continue
        ext, width, height = kind
        name_for_file = Path(str(a.get("file_name") or a.get("name") or aid)).stem + ext
        rel = _write_asset_file(_safe_file_name(name_for_file, ext.lstrip(".")), data, overwrite=replace)
        db.save_overlay_asset(
            aid,
            a.get("name") or Path(rel).stem,
            rel,
            Path(rel).suffix.lstrip("."),
            width,
            height,
        )
        counts["saved"] += 1
    return counts


def _same_layers(existing: Dict[str, Any], c: Dict[str, Any]) -> bool:
    return (json.dumps(existing.get("elements") or [], sort_keys=True) == json.dumps(c.get("elements") or [], sort_keys=True)
            and json.dumps(existing.get("conditions") or [], sort_keys=True) == json.dumps(c.get("conditions") or [], sort_keys=True))


def restore_config(c: Dict[str, Any], mode: str = "copy", copy_suffix: str = "") -> Tuple[str, str]:
    """Save one bundle overlay config. Returns (final_id, outcome).

    outcome "imported": the id was new. "reused": an overlay with that id and
    the same layers/conditions already exists (nothing written). With
    mode="copy", a different overlay with that id is kept and this one is saved
    under a new id ("copied", copy_suffix appended to its name). mode="replace"
    overwrites the overlay with that id ("replaced")."""
    cid = str(c["id"])
    elements = c.get("elements") or []
    name = c.get("name") or cid
    new_id, outcome = cid, "imported"
    existing = db.get_overlay_config(cid)
    if existing:
        if mode != "replace" and _same_layers(existing, c):
            return cid, "reused"
        if mode == "replace":
            outcome = "replaced"
        else:
            name = f"{name}{copy_suffix}"
            if copy_suffix:
                # The same file imported again: reuse the copy made last time.
                for other in db.get_all_overlay_configs():
                    if other.get("name") == name and _same_layers(other, c):
                        return str(other["id"]), "reused"
            new_id, outcome = f"overlay-{uuid.uuid4().hex[:12]}", "copied"
    notes = c.get("notes") if isinstance(c.get("notes"), str) else None
    if mode == "replace" and notes is None:
        notes = ""  # replacing takes their version, credits included
    db.save_overlay_config(new_id, name, elements, c.get("streaming_region") or "US",
                           conditions=c.get("conditions") if isinstance(c.get("conditions"), list) else [],
                           notes=notes, shape=db.overlay_shape(c.get("shape")))
    return new_id, outcome


def restore_bundle(bundle: Optional[Dict[str, Any]], replace: bool = False) -> Dict[str, str]:
    """
    Recreate overlay configs and assets from a bundle.

    replace=False (preset import): keeps everything already there. An asset
    whose id already exists is reused. A config whose id exists with the same
    elements is reused; with different elements it's saved under a new id.
    Returns {old_config_id: new_config_id} for configs that got a new id.

    replace=True (database restore): deletes every existing overlay config and
    asset row first, then restores the bundle with its original ids.
    """
    remap: Dict[str, str] = {}
    if not isinstance(bundle, dict):
        return remap
    configs = bundle.get("configs") or []
    assets = bundle.get("assets") or []

    if replace:
        with db.get_db() as conn:
            conn.execute("DELETE FROM overlay_configs")
            conn.execute("DELETE FROM overlay_assets")
        db._run_cache.invalidate()  # v2.2.0-beta.33: a running Overlay Refresh reads overlays again

    restore_assets(assets, replace=replace)

    for c in configs:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        new_id, _outcome = restore_config(c, mode="replace" if replace else "copy")
        if new_id != str(c["id"]):
            remap[str(c["id"])] = new_id

    logger.info(
        "[OVERLAY_BUNDLE] Restored %d overlay config(s), %d asset(s)%s",
        len(configs), len(assets), f", {len(remap)} renamed" if remap else "",
    )
    return remap


def remap_options(options: Dict[str, Any], remap: Dict[str, str]) -> Dict[str, Any]:
    """Point a preset's overlay config ids at their new ids."""
    if not remap or not isinstance(options, dict):
        return options
    out = dict(options)
    for key in OVERLAY_ID_LIST_KEYS:
        val = out.get(key)
        if isinstance(val, list):
            out[key] = [remap.get(str(v), v) for v in val]
    for key in (LEGACY_OVERLAY_ID_KEY, "overlayConfigId"):
        if out.get(key) in remap:
            out[key] = remap[out[key]]
    return out


def bundle_for_presets(preset_entries: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Bundle for the overlay configs a list of preset entries uses, or None."""
    ids: Set[str] = set()
    for p in preset_entries:
        ids |= overlay_ids_in_options(p.get("options"))
        ids |= overlay_ids_in_options(p.get("season_options"))
    if not ids:
        return None
    bundle = build_bundle(ids)
    return bundle if bundle["configs"] else None
