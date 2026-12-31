"""Setup wizard's "first run" for library groups (backend/first_run.py)."""
from typing import List, Literal, Optional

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


class SendLater(BaseModel):
    """What the setup's "Try it" step sent, for the servers that didn't have the title yet."""
    how: Literal["mediux", "overlay", "design"]
    server_id: str = "plex-1"
    rating_key: str = ""
    library_id: str
    media_type: Literal["movie", "tv"]
    title: str = ""
    tmdb_id: Optional[int] = None
    tvdb_id: Optional[int] = None
    preset_id: Optional[str] = None
    set_id: Optional[str] = None
    with_overlays: bool = False
    logos: bool = False
    sent_to: List[str] = []


@router.post("/first-run/send-later")
def api_first_run_send_later(req: SendLater):
    """Send the same poster to the group's other servers once their library is
    read (backend/setup_later.py). Returns their ids; none when all have it."""
    from .. import item_ids, setup_later
    if not (req.tmdb_id or req.tvdb_id) and req.rating_key:
        # The scan hasn't read this title's ids yet: ask its own server.
        found = item_ids.find_ids(req.rating_key, req.media_type == "tv")
        req.tmdb_id, req.tvdb_id = found["tmdb_id"], found["tvdb_id"]
    if not (req.tmdb_id or req.tvdb_id) or (req.how == "mediux" and not req.set_id) or (req.how != "mediux" and not req.preset_id):
        raise HTTPException(400, "Nothing to send later")
    return {"waiting": setup_later.add(req.model_dump())}
