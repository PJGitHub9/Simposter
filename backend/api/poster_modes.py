"""Poster mode endpoints: list, set by hand, and re-apply a group's rules."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import poster_mode
from ..config import logger

router = APIRouter()

MAX_SET_ITEMS = 2000


class PosterModeSetRequest(BaseModel):
    group_id: str
    media_type: str = "movie"
    items: List[Dict[str, Any]] = Field(default_factory=list)  # [{tmdb_id?, tvdb_id?}]
    mode: Optional[str] = None  # None clears the manual mode
    # The editor: a MediUX first title waits for "Apply MediUX first now" (v1.9.35).
    wait_for_apply: bool = False
    # v2.1.19: also make the Simposter design posters now (the other plans start on their own).
    send_now: bool = False
    # v2.2.0: who sets it ("editor", "list", "batch"), for the overlay check.
    set_by: Optional[str] = None
    # v2.3.0-beta.10: picked together with the plan and stored before anything is sent.
    overlay_template_id: Optional[str] = None
    overlay_preset_id: Optional[str] = None  # None: each title's own, its rule's or the library's
    if_missing: Optional[str] = None  # as in /poster-plan/if-missing; used only when it's in the request
    resend: bool = False  # carry the plan out also where nothing changed


class PosterModeReevaluateRequest(BaseModel):
    group_id: str


class PosterModeDismissRequest(BaseModel):
    group_id: str
    media_type: str = "movie"
    items: List[Dict[str, Any]] = Field(default_factory=list)  # [{tmdb_id?, tvdb_id?}]


def _media_type(value: str) -> str:
    if value not in ("movie", "tv"):
        raise HTTPException(status_code=400, detail="media_type must be 'movie' or 'tv'")
    return value


@router.get("/poster-modes")
def api_get_poster_modes(group_id: str, media_type: str = "movie"):
    media_type = _media_type(media_type)
    modes = poster_mode.modes_for_group(group_id, media_type)
    items = [{"id_type": k[0], "item_id": k[1], "mode": v["mode"], "reason": v["reason"], "manual": v["manual"],
              "warning": v["warning"]}
             for k, v in modes.items()]
    return {"items": items, "rules": poster_mode.rules_for(group_id)}


@router.post("/poster-modes/set")
def api_set_poster_modes(req: PosterModeSetRequest):
    media_type = _media_type(req.media_type)
    if req.mode is not None and req.mode not in poster_mode.MODES:
        raise HTTPException(status_code=400, detail=f"Invalid poster mode: {req.mode}")
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    picked = req.mode is not None and (req.overlay_preset_id or "if_missing" in req.model_fields_set or req.resend)
    try:
        if picked:
            from .. import plan_change
            overlay = ({"template_id": req.overlay_template_id or "uniformlogo", "preset_id": req.overlay_preset_id}
                       if req.overlay_preset_id else None)
            updated = plan_change.change(
                req.group_id, media_type, req.items, req.mode, overlay=overlay, resend=req.resend,
                missing=req.if_missing if "if_missing" in req.model_fields_set else plan_change.KEEP,
                set_by=(req.set_by or "editor")[:20])
        elif req.wait_for_apply:
            from .. import mediux_first
            with mediux_first.deferring():
                updated = poster_mode.set_manual(req.group_id, media_type, req.items, req.mode, draw_overlays=True,
                                                     set_by=(req.set_by or "editor")[:20])
        else:
            updated = poster_mode.set_manual(req.group_id, media_type, req.items, req.mode, draw_overlays=True,
                                                     set_by=(req.set_by or "editor")[:20])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info("[MODE] %s: %d title(s) set to %s by hand", req.group_id, updated, req.mode or "rule/default")
    queued = 0
    if req.send_now and (updated or req.resend):
        queued = poster_mode.send_now(req.group_id, media_type, req.items)
    return {"updated": updated, "queued": queued}


class IfMissingRequest(BaseModel):
    group_id: str
    media_type: str = "movie"
    items: List[Dict[str, Any]] = Field(default_factory=list)  # [{tmdb_id?, tvdb_id?}]
    value: Optional[str] = None  # "server", "preset:<template>:<preset>", or None (rule's / library's)


@router.post("/poster-plan/if-missing")
def api_poster_plan_if_missing(req: IfMissingRequest):
    """A title's own MediUX "If missing" (v2.2.0). MediUX titles are looked at
    again now, so a new backup is sent where no ranked creator has the poster."""
    from .. import custom_posters, mediux_first, overlay_check
    media_type = _media_type(req.media_type)
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    keys = [custom_posters._item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id")) for it in req.items]
    try:
        n = overlay_check.set_if_missing(req.group_id, media_type, [k for k in keys if k], req.value)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    for it in req.items:
        if it.get("tmdb_id") and mediux_first.is_on(req.group_id, media_type, it.get("tmdb_id"), it.get("tvdb_id")):
            mediux_first.queue(req.group_id, media_type, int(it["tmdb_id"]), it.get("tvdb_id"), delay=2.0,
                               ask_mediux=True, applied=True)
    logger.info("[MODE] %s: If missing set to %s on %d title(s)", req.group_id, req.value or "the rule's", n)
    return {"updated": n}


@router.post("/poster-modes/dismiss-warning")
def api_dismiss_mode_warning(req: PosterModeDismissRequest):
    """Dismiss the "lost its rule" heads-up on these titles."""
    media_type = _media_type(req.media_type)
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    keys = [k for k in (poster_mode.item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id")) for it in req.items) if k]
    return {"cleared": poster_mode.clear_lost(req.group_id, media_type, keys)}


@router.post("/poster-modes/reevaluate")
def api_reevaluate_poster_modes(req: PosterModeReevaluateRequest):
    # An explicit re-check (Settings Save) always reads the linked Radarr/Sonarr again.
    return poster_mode.evaluate_group(req.group_id, tags_max_age=0)


@router.get("/poster-modes/rule-counts")
def api_poster_mode_rule_counts(group_id: str):
    """How many titles each rule of the group matches now, from the cached library
    and the Radarr/Sonarr tags read last time. Changes no modes and contacts nothing."""
    return poster_mode.evaluate_group(group_id, tags_max_age=None, apply=False)


# --- Poster plans (v1.9.36): the same settings, described as three choices ---------

@router.get("/poster-plan")
def api_poster_plan(server_id: str = "plex-1", rating_key: str = "", library_id: Optional[str] = None,
                    media_type: str = "movie", tmdb_id: Optional[int] = None, tvdb_id: Optional[int] = None):
    """Where a title's poster comes from, its overlays, and what a change on
    the server does (backend/poster_plan.py). Read only."""
    from .. import poster_plan
    if not rating_key:
        raise HTTPException(status_code=400, detail="rating_key is required")
    plan = poster_plan.plan_for(server_id, rating_key, library_id, _media_type(media_type) == "tv",
                                tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    plan["summary"] = poster_plan.describe(plan)
    plan["overlay_start"] = None
    # The design this title gets when it is switched to Simposter design.
    from .. import design_preset, overlay_only
    mt = plan["media_type"]
    d = design_preset.library_preset(server_id, library_id, mt) or design_preset.stand_in(server_id, library_id, mt)
    if d and d.get("preset_id"):
        d = {"template_id": d.get("template_id") or "uniformlogo", "preset_id": d["preset_id"],
             "preset_name": overlay_only.preset_name(d.get("template_id") or "uniformlogo", d["preset_id"])}
    if "if_missing_inherited" not in plan and plan.get("item_key"):
        # What "If missing" is once MediUX is picked: the same answer before and after saving.
        from .. import overlay_check, piece_plan
        rule = piece_plan.title_rule(server_id, rating_key, library_id, mt == "tv", tmdb_id)
        f = design_preset.mediux_fallback(server_id, library_id, mt, rule)
        plan["if_missing_title"] = overlay_check.if_missing(plan.get("group_id") or None, mt, plan["item_key"])
        plan["if_missing_inherited"] = (overlay_only.preset_name(f.get("template_id") or "uniformlogo", f["preset_id"])
                                        if f and f.get("preset_id") else None)
    plan["design_start"] = plan["design_preset"] if plan.get("mode") == "full" and plan.get("design_preset") else d or None
    if not plan.get("overlay_preset") and plan.get("group_id") and plan.get("item_key"):
        # What the Overlays box starts on when another source is picked.
        from .. import mediux_first
        plan["overlay_start"] = mediux_first.overlay_preset(
            plan["group_id"], plan["media_type"], plan["item_key"], server_id, library_id, rating_key, tmdb_id)
    if plan.get("group_id") and tmdb_id:
        from .. import mediux_first
        plan["mediux_checked"] = mediux_first.last_run(plan["group_id"], plan["media_type"], tmdb_id)
    return plan


class PosterPlanApplyRequest(BaseModel):
    server_id: str = "plex-1"
    rating_key: str = Field(..., min_length=1)
    library_id: Optional[str] = None
    media_type: str = "movie"
    tmdb_id: Optional[int] = None
    tvdb_id: Optional[int] = None


class PosterPlanSendRequest(PosterPlanApplyRequest):
    poster_only: bool = False


@router.post("/poster-plan/apply")
def api_poster_plan_apply(req: PosterPlanSendRequest):
    """Carry out the title's plan now (poster_plan.reconcile)."""
    from .. import poster_plan
    return poster_plan.reconcile(req.server_id, req.rating_key, req.library_id,
                                 _media_type(req.media_type) == "tv", req.tmdb_id, req.tvdb_id, req.poster_only)


class PosterPlanOnChangeRequest(BaseModel):
    group_id: str
    media_type: str = "movie"
    items: List[Dict[str, Any]] = Field(default_factory=list)
    on_change: Optional[str] = None  # None: back to the default


@router.post("/poster-plan/on-change")
def api_poster_plan_on_change(req: PosterPlanOnChangeRequest):
    """A title's own "If it changes on the server" (v1.9.38)."""
    from .. import poster_plan
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    try:
        n = poster_plan.set_on_change(req.group_id, _media_type(req.media_type), req.items, req.on_change)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"updated": n}


@router.post("/poster-plan/resume")
def api_poster_plan_resume(req: PosterPlanApplyRequest):
    """Undo a pause from a hand send (v1.9.38): the plan takes the poster back."""
    from .. import poster_plan
    return poster_plan.resume(req.server_id, req.rating_key, req.library_id, _media_type(req.media_type) == "tv",
                              req.tmdb_id, req.tvdb_id)


class PosterPlanOverlaysRequest(PosterPlanApplyRequest):
    template_id: str = "uniformlogo"
    preset_id: str = Field(..., min_length=1)


@router.post("/poster-plan/overlays")
def api_poster_plan_overlays(req: PosterPlanOverlaysRequest):
    """The card's overlay preset (v1.9.44): draw this preset's overlays on the
    title's poster now, and keep using it for later redraws."""
    from .. import poster_plan
    res = poster_plan.choose_overlays(req.server_id, req.rating_key, req.library_id, _media_type(req.media_type) == "tv",
                                      req.template_id, req.preset_id, req.tmdb_id, req.tvdb_id)
    if res.get("status") == "error":
        raise HTTPException(status_code=400, detail=res.get("reason") or "Can't pick overlays for this plan")
    return res


@router.post("/poster-plan/keep-mine")
def api_poster_plan_keep_mine(req: PosterPlanApplyRequest):
    """Keep the poster sent by hand and stop following the set for good."""
    from .. import poster_plan
    return poster_plan.keep_mine(req.server_id, req.rating_key, req.library_id, _media_type(req.media_type) == "tv",
                                 req.tmdb_id, req.tvdb_id)


# --- Library list view (pr-116 edits) --------------------------------------------------

class LibraryListRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: Optional[str] = None
    media_type: str = "movie"
    items: List[Dict[str, Any]] = Field(default_factory=list)  # [{key, tmdb_id?, tvdb_id?}]


@router.post("/library-list")
def api_library_list(req: LibraryListRequest):
    """The List view's rows: each title's poster source and overlays, plan and
    rules, MediUX follows and (TV) title cards. Read only (backend/library_list.py)."""
    from .. import library_list
    media_type = _media_type(req.media_type)
    if len(req.items) > library_list.MAX_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {library_list.MAX_ITEMS} titles per request")
    return library_list.rows_for(req.server_id, req.library_id, media_type, req.items)


@router.post("/library-list/overlays-fine")
def api_library_list_overlays_fine(req: LibraryListRequest):
    """"This is fine" (v2.2.0): stop flagging these titles for missing overlays
    while their plan stays the same."""
    from .. import library_list
    media_type = _media_type(req.media_type)
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    return library_list.overlays_fine(req.server_id, req.library_id, media_type, req.items)


@router.post("/library-list/fix-overlays")
def api_library_list_fix_overlays(req: LibraryListRequest):
    """Fix (v2.2.0): give these flagged titles the overlays their plan wants."""
    from .. import library_list
    media_type = _media_type(req.media_type)
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    return library_list.fix_overlays(req.server_id, req.library_id, media_type, req.items)


@router.post("/library-list/keep-mine")
def api_library_list_keep_mine(req: LibraryListRequest):
    """The List view's "Keep mine": keep the posters sent by hand on these
    titles instead of letting the plan replace them (library_list.keep_mine)."""
    from .. import library_list
    media_type = _media_type(req.media_type)
    if len(req.items) > MAX_SET_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_SET_ITEMS} items per request")
    return library_list.keep_mine(req.server_id, req.library_id, media_type, req.items)
