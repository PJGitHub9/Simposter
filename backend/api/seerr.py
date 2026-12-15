# backend/api/seerr.py
"""Seerr connection: Test button and the requester names the overlay editor
offers for the "Requested by" rule."""

from fastapi import APIRouter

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
