"""Setup wizard's "first run" for library groups (backend/first_run.py)."""
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import first_run

router = APIRouter()


class FirstRunChoice(BaseModel):
    group_id: str
    mode: str  # new_only | full | overlay_only
    preset_id: Optional[str] = None


class FirstRunStart(BaseModel):
    choices: List[FirstRunChoice]


@router.get("/first-run/plan")
def api_first_run_plan(group_id: str, preset_id: Optional[str] = None):
    out = first_run.plan(group_id, preset_id)
    if not out.get("found"):
        raise HTTPException(404, "Library group not found")
    return out


@router.post("/first-run/start")
def api_first_run_start(req: FirstRunStart):
    for c in req.choices:
        if c.mode not in first_run.MODES:
            raise HTTPException(400, f"Unknown mode: {c.mode}")
    return {"started": first_run.start([c.model_dump() for c in req.choices])}


@router.get("/first-run/status")
def api_first_run_status():
    return first_run.get_status()
