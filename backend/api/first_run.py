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
    # v1.9.165: set when an artwork backup was asked for first. Only titles in
    # that copy are changed; no copy id means it didn't start, so none are.
    backup_required: bool = False
    backup_copy_id: Optional[str] = None
    backup_error: Optional[str] = None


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
    backup = {"copy_id": req.backup_copy_id, "error": req.backup_error} if req.backup_required else None
    return {"started": first_run.start([c.model_dump() for c in req.choices], backup)}


@router.post("/first-run/notice-seen")
def api_first_run_notice_seen():
    """The message about a run a restart cut off was shown (v1.9.166)."""
    first_run.notice_seen()
    return {"ok": True}


@router.get("/first-run/status")
def api_first_run_status():
    return first_run.get_status()
