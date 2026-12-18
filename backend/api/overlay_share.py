"""Sharing overlays between Simposter installs (Overlay Manager -> Share / Import overlay).

A share is Simposter's own overlay format written as YAML:

    simposter_overlays: 1
    exported_with: v1.8.102
    overlays: [{id, name, streaming_region, notes, conditions, elements}]
    assets:   [{id, name, file_type, width, height, file: assets/<name>}]
    fonts:    [{name, file: fonts/<name>}]

It's a plain .yml when the overlays need no uploaded images and no fonts the
other install can't download itself; otherwise a .zip with overlay.yml,
assets/ and fonts/. Linked images (url, simposter-assets badges) stay links.

Import never changes what's already there unless "replace" is asked for: an
identical overlay/image is reused, a different overlay with the same id is
saved as a copy named "<name> (imported)" (overlay_bundle.restore_config).
"""
import base64
import io
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml
from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from ..config import logger
from .. import overlay_bundle as ob
from ..share_fonts import FONT_EXTS, font_names_in_elements, save_font_file, shareable_font_files

router = APIRouter()

FORMAT_KEY = "simposter_overlays"
FORMAT_VERSION = 1
COPY_SUFFIX = " (imported)"
YAML_NAME = "overlay.yml"
_MAX_UPLOAD = 200 * 1024 * 1024
_MAX_ENTRY = 50 * 1024 * 1024
_CONFIG_KEYS = ("id", "name", "streaming_region", "notes", "shape", "conditions", "elements")


def _app_version() -> str:
    try:
        from .. import database as db
        return db._detect_app_version() or ""
    except Exception:
        return ""


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(text or "")).strip("-") or "overlay"


def _dump(doc: Dict[str, Any]) -> bytes:
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, default_flow_style=False).encode("utf-8")


def _prepare(ids: List[str]) -> Dict[str, Any]:
    """The YAML document plus the image/font files a share of these overlays needs."""
    ids = [str(i) for i in ids or [] if i]
    if not ids:
        raise HTTPException(400, "Pick at least one overlay")
    bundle = ob.build_bundle(ids)
    if not bundle["configs"]:
        raise HTTPException(404, "Overlay not found")

    overlays = [{k: c.get(k) for k in _CONFIG_KEYS} for c in bundle["configs"]]
    files: List[Tuple[str, bytes]] = []
    used: Set[str] = set()
    assets = []
    for a in bundle["assets"]:
        entry = {k: a.get(k) for k in ("id", "name", "file_type", "width", "height")}
        if a.get("data"):
            file_name = ob._safe_file_name(a.get("file_name") or a.get("name") or a["id"], a.get("file_type"))
            path = f"assets/{file_name}"
            if path in used:
                path = f"assets/{_slug(a['id'])}-{file_name}"
            used.add(path)
            files.append((path, base64.b64decode(a["data"])))
            entry["file"] = path
        assets.append(entry)

    names: Set[str] = set()
    for c in overlays:
        names |= font_names_in_elements(c.get("elements") or [])
    fonts = []
    for font in shareable_font_files(names):
        path = f"fonts/{font.name}"
        files.append((path, font.read_bytes()))
        fonts.append({"name": font.stem, "file": path})

    doc: Dict[str, Any] = {FORMAT_KEY: FORMAT_VERSION, "exported_with": _app_version(), "overlays": overlays}
    if assets:
        doc["assets"] = assets
    if fonts:
        doc["fonts"] = fonts
    return {"doc": doc, "files": files, "overlays": overlays, "fonts": fonts,
            "images": sum(1 for a in assets if a.get("file"))}


def share_info(ids: List[str]) -> Dict[str, Any]:
    p = _prepare(ids)
    return {
        "overlays": [{"id": c["id"], "name": c.get("name") or c["id"]} for c in p["overlays"]],
        "images": p["images"],
        "fonts": [f["name"] for f in p["fonts"]],
        "zip": bool(p["files"]),
    }


def build_share(ids: List[str]) -> Tuple[str, bytes, str]:
    """(file name, body, media type) for a share of these overlays."""
    p = _prepare(ids)
    overlays = p["overlays"]
    base = _slug(overlays[0].get("name") or overlays[0]["id"]) if len(overlays) == 1 else f"{len(overlays)}-overlays"
    body = _dump(p["doc"])
    if not p["files"]:
        return f"simposter-overlay-{base}.yml", body, "application/x-yaml"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(YAML_NAME, body)
        for path, data in p["files"]:
            zf.writestr(path, data)
    logger.info("[OVERLAY_SHARE] Shared %s as zip: %d image(s), %d font(s)", base, p["images"], len(p["fonts"]))
    return f"simposter-overlay-{base}.zip", buf.getvalue(), "application/zip"


# --- import -----------------------------------------------------------------

def _parse(text: str) -> Dict[str, Any]:
    try:
        # YAML aliases (*name) can make a tiny file expand into a huge or
        # circular structure; a shared overlay never needs them.
        if any(isinstance(t, yaml.AliasToken) for t in yaml.scan(text)):
            raise HTTPException(400, "This file uses YAML aliases (*name), which overlay files don't support")
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        raise HTTPException(400, "This isn't valid YAML")
    if not isinstance(doc, dict):
        raise HTTPException(400, "This isn't a Simposter overlay file")
    if FORMAT_KEY not in doc:
        if "overlays" in doc or "templates" in doc:
            raise HTTPException(400, "This looks like a Kometa overlay file; use Import Kometa")
        raise HTTPException(400, "This isn't a Simposter overlay file")
    try:
        version = int(doc.get(FORMAT_KEY))
    except (TypeError, ValueError):
        raise HTTPException(400, "This isn't a Simposter overlay file")
    if version > FORMAT_VERSION:
        raise HTTPException(400, "This file was made by a newer Simposter; update to import it")
    if not isinstance(doc.get("overlays"), list):
        raise HTTPException(400, "This file has no overlays")
    return doc


def _dict_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _normalize_overlays(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Check every overlay entry before anything is written; ids and names
    become strings. Any unreadable entry rejects the whole file."""
    out = []
    for i, c in enumerate(doc.get("overlays") or [], start=1):
        if not isinstance(c, dict) or c.get("id") in (None, ""):
            raise HTTPException(400, f"Overlay {i} in this file has no id")
        cid = str(c["id"])
        elements = c.get("elements") or []
        conditions = c.get("conditions") or []
        if not _dict_list(elements):
            raise HTTPException(400, f"Overlay {cid} has layers Simposter can't read")
        if not _dict_list(conditions):
            raise HTTPException(400, f"Overlay {cid} has Show when rules Simposter can't read")
        out.append({
            "id": cid,
            "name": str(c.get("name") if c.get("name") not in (None, "") else cid),
            "streaming_region": str(c.get("streaming_region") or "US"),
            "notes": c["notes"] if isinstance(c.get("notes"), str) else "",
            "shape": c.get("shape") if c.get("shape") in ("card", "thumb") else "poster",
            "conditions": conditions,
            "elements": elements,
        })
    if not out:
        raise HTTPException(400, "This file has no overlays")
    return out


def _restore(doc: Dict[str, Any], files: Dict[str, bytes], replace: bool) -> Dict[str, Any]:
    overlays = _normalize_overlays(doc)
    assets = []
    for a in doc.get("assets") or []:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        data = files.get(str(a.get("file") or ""))
        assets.append({
            "id": str(a["id"]), "name": a.get("name"), "file_type": a.get("file_type"),
            "width": a.get("width"), "height": a.get("height"),
            "file_name": Path(str(a.get("file") or "")).name or None,
            "data": base64.b64encode(data).decode("ascii") if data else None,
        })
    counts = ob.restore_assets(assets)

    fonts_saved = 0
    for f in doc.get("fonts") or []:
        path = str((f or {}).get("file") or "") if isinstance(f, dict) else ""
        data = files.get(path)
        if data and save_font_file(Path(path).name, data):
            fonts_saved += 1

    results = []
    for c in overlays:
        new_id, outcome = ob.restore_config(c, mode="replace" if replace else "copy", copy_suffix=COPY_SUFFIX)
        name = c["name"] + (COPY_SUFFIX if outcome == "copied" or (outcome == "reused" and new_id != c["id"]) else "")
        results.append({"id": new_id, "name": name, "outcome": outcome})
    logger.info("[OVERLAY_SHARE] Imported %s; images saved %d, reused %d, missing %d; fonts saved %d",
                ", ".join(f"{r['name']} ({r['outcome']})" for r in results),
                counts["saved"], counts["reused"], counts["missing"], fonts_saved)
    return {"overlays": results, "images_saved": counts["saved"], "images_reused": counts["reused"],
            "images_missing": counts["missing"], "fonts_saved": fonts_saved}


def import_overlay_text(text: str, replace: bool = False) -> Dict[str, Any]:
    if not (text or "").strip():
        raise HTTPException(400, "Nothing to import")
    return _restore(_parse(text), {}, replace)


def import_overlay_bytes(raw: bytes, replace: bool = False) -> Dict[str, Any]:
    if len(raw) > _MAX_UPLOAD:
        raise HTTPException(413, "File is too large")
    if raw[:4] != b"PK\x03\x04":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(400, "Not an overlay .yml or .zip file")
        return import_overlay_text(text, replace)

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(400, "Not a valid zip file")
    entries = {i.filename: i for i in zf.infolist()}

    def read(name: str) -> Optional[bytes]:
        info = entries.get(name)
        if not info or info.is_dir() or info.file_size > _MAX_ENTRY:
            return None
        return zf.read(info)

    raw_yaml = read(YAML_NAME)
    if raw_yaml is None:
        raise HTTPException(400, f"This zip has no {YAML_NAME}")
    try:
        doc = _parse(raw_yaml.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise HTTPException(400, "This isn't valid YAML")

    # Only files the YAML names, under assets/ or fonts/ (no "..").
    files: Dict[str, bytes] = {}
    wanted = [str((a or {}).get("file") or "") for a in doc.get("assets") or [] if isinstance(a, dict)]
    wanted += [str((f or {}).get("file") or "") for f in doc.get("fonts") or [] if isinstance(f, dict)]
    for name in wanted:
        if not re.fullmatch(r"(assets|fonts)/[^/\\]+", name) or ".." in name:
            continue
        if name.startswith("fonts/") and Path(name).suffix.lower() not in FONT_EXTS:
            continue
        data = read(name)
        if data:
            files[name] = data
    return _restore(doc, files, replace)


# --- routes -----------------------------------------------------------------

@router.post("/overlay-configs/share-info")
def api_overlay_share_info(req: dict = Body(...)):
    return share_info(req.get("ids") or [])


@router.post("/overlay-configs/share")
def api_overlay_share(req: dict = Body(...)):
    name, body, media = build_share(req.get("ids") or [])
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/overlay-configs/import-file")
async def api_overlay_import_file(file: UploadFile = File(...), replace: bool = Form(False)):
    raw = await file.read(_MAX_UPLOAD + 1)
    return await run_in_threadpool(import_overlay_bytes, raw, replace)


@router.post("/overlay-configs/import-text")
def api_overlay_import_text(req: dict = Body(...)):
    return import_overlay_text(str(req.get("yaml") or ""), bool(req.get("replace")))
