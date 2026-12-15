# backend/api/seerr.py
"""Seerr connection: Test button and the requester names the overlay editor
offers for the "Requested by" rule."""

import io

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

router = APIRouter()


@router.post("/seerr/test")
def api_seerr_test(payload: dict):
    from .. import seerr_client
    result = seerr_client.test(payload or {})
    try:
        from .. import seerr_data
        seerr_data.clear()
    except ImportError:
        pass
    return result


@router.get("/seerr/requesters")
def api_seerr_requesters():
    try:
        from .. import seerr_data
        seerr_data.ensure_fresh()
        return {"requesters": seerr_data.requester_names()}
    except Exception:
        return {"requesters": []}


@router.get("/seerr/avatar")
def api_seerr_avatar(name: str, round: bool = True):
    """A requester's avatar (by display name) as PNG, for the overlay preview."""
    from .. import seerr_client, seerr_data
    seerr_data.ensure_fresh()
    img = seerr_client.load_avatar(seerr_data.avatar_for(name), round_=round)
    if img is None:
        raise HTTPException(status_code=404, detail="No avatar for that requester")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return Response(content=buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
