# backend/api/mediux.py
"""MediUX connection test (Settings -> Ratings & Lists) and old image links."""

import re

from fastapi import APIRouter, HTTPException, Query

from ..config import redact_secrets

router = APIRouter()


@router.post("/test-mediux")
def api_test_mediux(payload: dict = None):
    """Can Simposter reach MediUX's public API? (No key since v1.8.110.)"""
    from .. import mediux_client
    try:
        ok, message = mediux_client.check_connection()
    except Exception as e:
        return {"ok": False, "message": redact_secrets(str(e)) or "MediUX test failed."}
    return {"ok": bool(ok), "message": redact_secrets(message)}


_ASSET_RE = re.compile(r"^[A-Za-z0-9-]+$")
_V_RE = re.compile(r"^[0-9]{1,20}$")
_SIZE_KEY = {"thumb": "thumb", "jpg": "jpg", "original": None}
@router.get("/mediux/image")
def api_mediux_image(asset: str = Query(...), v: str = Query(""), size: str = Query("jpg")):
    """Older image links (images.mediux.io, saved before v1.8.110): redirect to the
    same image on MediUX's public image host, which needs no key."""
    from fastapi.responses import RedirectResponse
    from .. import mediux_client
    if not _ASSET_RE.match(asset or ""):
        raise HTTPException(status_code=400, detail="Invalid asset id")
    if v and not _V_RE.match(v):
        raise HTTPException(status_code=400, detail="Invalid version")
    if size not in _SIZE_KEY:
        raise HTTPException(status_code=400, detail="Invalid size")
    if size == "thumb":
        target = mediux_client.thumb_url(asset)
    elif size == "jpg":
        target = "%s/assets/jpg/%s.jpg" % (mediux_client.IMG, asset)
    else:
        target = mediux_client.translate_legacy("https://images.mediux.io/assets/%s" % asset)
    return RedirectResponse(target, status_code=302, headers={"Cache-Control": "public, max-age=86400"})
