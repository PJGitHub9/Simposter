"""Manual editor support for Overlay only titles: preview and send the preset's
overlays drawn on the server's current poster (no TMDb art, logo or text)."""
import base64
import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import overlay_only

logger = logging.getLogger("simposter")
router = APIRouter()


class OverlayOnlyTarget(BaseModel):
    server_id: str = "plex-1"
    rating_key: str


class OverlayOnlyRequest(BaseModel):
    server_id: str = "plex-1"
    rating_key: str
    is_tv: bool = False
    library_id: Optional[str] = None
    template_id: str = "uniformlogo"
    preset_id: Optional[str] = None
    # None = use the preset's own lists (series or season)
    overlay_config_ids: Optional[List[str]] = None
    overlay_config_ids_below: List[str] = Field(default_factory=list)
    # TV: the season's number when rating_key is a season (0 = Specials)
    season_index: Optional[int] = None
    # preview only: download the server's poster again instead of the copy
    # kept from the last few minutes
    refresh_base: bool = False
    # send only: every server copy to upload to (defaults to the one above)
    targets: Optional[List[OverlayOnlyTarget]] = None


def _lists(req: OverlayOnlyRequest) -> Optional[dict]:
    if req.overlay_config_ids is None:
        return None
    return {"ids": req.overlay_config_ids, "below": req.overlay_config_ids_below}


@router.get("/overlay-only/preset")
def api_overlay_only_preset(server_id: str = "plex-1", rating_key: str = "", library_id: Optional[str] = None,
                            media_type: str = "movie", tmdb_id: Optional[int] = None):
    """Which preset's overlays an Overlay only title gets when Simposter draws them
    on its own (overlay_only.resolve_preset, the lookup the redraw itself uses)."""
    from .. import database as db
    if media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    state = (db.get_overlay_state(server_id, rating_key, None) or {}) if rating_key else {}
    found = overlay_only.resolve_preset(state, media_type, tmdb_id or state.get("tmdb_id"), server_id,
                                        library_id or state.get("library_id"), rating_key=rating_key or None)
    if not found:
        return {"preset": None}
    template_id = str(found.get("template_id") or "uniformlogo")
    preset_id = str(found["preset_id"])
    return {"preset": {"template_id": template_id, "preset_id": preset_id,
                       "preset_name": overlay_only.preset_name(template_id, preset_id),
                       "source": found["source"]}}


@router.post("/overlay-only/preview")
async def api_overlay_only_preview(req: OverlayOnlyRequest):
    """The overlays drawn on the item's current poster, as a JPEG. Nothing is sent."""
    if req.overlay_config_ids is not None and not req.overlay_config_ids:
        return {"status": "skipped", "reason": "No overlays are ticked."}
    result = await run_in_threadpool(
        overlay_only.apply_for_item, req.server_id, req.rating_key, req.library_id, req.is_tv,
        req.template_id, req.preset_id, "manual", req.season_index, _lists(req), False,
        preview=True, refresh_base=req.refresh_base,
    )
    if result.get("status") != "ok":
        return {"status": result.get("status", "error"), "reason": result.get("reason") or ""}
    data = result["image_bytes"]
    mime = result.get("content_type") or "image/jpeg"
    return {"status": "ok", "base": result.get("base"),
            # Drawn on Simposter's own poster that already has overlays.
            "overlaid_base": result.get("base") == overlay_only.OVERLAID_BASE,
            # Simposter knows the poster on this server has its overlays (offer "Remove overlays").
            "has_overlays": overlay_only.has_overlays(req.server_id, req.rating_key, req.season_index),
            "image_data": f"data:{mime};base64,{base64.b64encode(data).decode()}"}


class RemoveOverlaysRequest(BaseModel):
    server_id: str = "plex-1"
    rating_key: str
    season_index: Optional[int] = None


def _other_tracked_copies(state: dict) -> list:
    """Overlay records for the same title (or season) on the other servers of
    its library group, so removing overlays covers every copy, not only the
    one shown in the editor."""
    from .. import database as db
    from ..custom_posters import group_members
    if not state.get("tmdb_id") or state.get("is_collection"):
        return []
    media_type = state.get("media_type") or "movie"
    try:
        _gid, members = group_members(state["server_id"], str(state.get("library_id") or ""), media_type)
    except Exception:
        return []
    allowed = {(str(s), str(l)) for s, l in members}
    season = state.get("season_index")
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM overlay_state WHERE tmdb_id = ? AND media_type = ? AND season_index = ? AND is_collection = 0",
            (int(state["tmdb_id"]), media_type, -1 if season is None else int(season)),
        ).fetchall()
    out = []
    for r in rows:
        row = db._overlay_state_row(r)
        if (row["server_id"], str(row["rating_key"])) == (state["server_id"], str(state["rating_key"])):
            continue
        if (str(row["server_id"]), str(row.get("library_id") or "")) in allowed:
            out.append(row)
    return out


@router.post("/overlay-only/remove-overlays")
async def api_overlay_only_remove(req: RemoveOverlaysRequest):
    """Put the poster back without Simposter's overlays (Overlay Refresh's
    remove: the clean copy for an overlay-only poster, else a re-render from the
    recorded source art) and stop tracking it, on this server and on every other
    server in the library group that has the title with Simposter's overlays."""
    from .. import database as db
    from ..overlay_refresh import remove_state
    state = db.get_overlay_state(req.server_id, req.rating_key, req.season_index)
    if not state:
        raise HTTPException(status_code=404, detail="Simposter has no record of overlays on this poster.")
    states = [state] + _other_tracked_copies(state)

    def _remove_all() -> list:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(4, len(states)), thread_name_prefix="remove-overlays") as pool:
            return list(pool.map(lambda st: remove_state(st, "manual"), states))
    results = await run_in_threadpool(_remove_all)

    from ..media_server.registry import get_server_label
    done = [get_server_label(st["server_id"]) for st, r in zip(states, results) if r.get("status") in ("removed", "ok")]
    failed = [f"{get_server_label(st['server_id'])}: {r.get('detail') or r.get('status')}"
              for st, r in zip(states, results) if r.get("status") not in ("removed", "ok")]
    if not done:
        raise HTTPException(status_code=409, detail="Couldn't remove the overlays (" + "; ".join(failed) + ").")
    return {"status": "ok", "removed_from": done, "failed": failed}


@router.post("/overlay-only/send")
async def api_overlay_only_send(req: OverlayOnlyRequest):
    """Draw the overlays on each target's current poster and upload it."""
    if req.overlay_config_ids is not None and not req.overlay_config_ids:
        raise HTTPException(status_code=400, detail="No overlays are ticked.")
    targets = req.targets or [OverlayOnlyTarget(server_id=req.server_id, rating_key=req.rating_key)]
    def _send(t) -> dict:
        r = overlay_only.apply_for_item(
            t.server_id, t.rating_key,
            req.library_id if t.rating_key == req.rating_key else None, req.is_tv,
            req.template_id, req.preset_id, "manual", req.season_index, _lists(req), True,
        )
        return {"server_id": t.server_id, "rating_key": t.rating_key,
                "status": r.get("status"), "reason": r.get("reason") or ""}

    def _send_all() -> list:
        # Each server is rendered, uploaded and checked on its own; run them side by side.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(4, len(targets)), thread_name_prefix="overlay-only-send") as pool:
            return list(pool.map(_send, targets))
    results = await run_in_threadpool(_send_all)
    ok = sum(1 for r in results if r["status"] == "ok")
    return {"sent": ok, "total": len(results), "results": results}
