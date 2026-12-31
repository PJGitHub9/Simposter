"""Overlay Refresh page API (Quirk #166). The logic lives in
backend/overlay_refresh.py; this is config, run/status and the log."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import logger, get_library_group_for
from .. import database as db
from .. import overlay_refresh as refresh

router = APIRouter(prefix="/overlay-refresh", tags=["overlay-refresh"])


def _group_name(group: dict) -> str:
    """The name a library group is shown under (its name, else its first
    library's name), never its internal id."""
    from ..notify_lines import library_name
    return library_name(str(group.get("id") or "")) or "Unnamed library group"


def _require_group(group_id: str) -> dict:
    group = refresh.find_group(group_id)
    if not group:
        raise HTTPException(404, "Library group not found")
    return group


@router.get("/group")
def api_overlay_refresh_group(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie"):
    """The library group this library belongs to, with its refresh config,
    how many posters are tracked, the next scheduled run and run status."""
    group = get_library_group_for(server_id, library_id, media_type) if library_id else None
    if not group:
        return {"group": None}
    from .. import scheduler as scheduler_module, title_card_overlays, thumb_overlays
    return {
        "group": group,
        "tracked": db.count_overlay_states(refresh.group_pairs(group)),
        # v1.9.128: title cards with overlays, and whether the group draws them.
        "trackedCards": title_card_overlays.count(group["id"]),
        "cardOverlays": bool(title_card_overlays.group_setting(group)),
        # v1.9.137: thumb art with overlays, and whether the group draws them.
        "trackedThumbs": thumb_overlays.count(group["id"]),
        "thumbOverlays": bool(thumb_overlays.group_setting(group)),
        "schedule": scheduler_module.get_overlay_refresh_schedule(group["id"]),
        "status": refresh.get_status(group["id"]),
        "maintainerrOverlays": refresh.maintainerr_overlays_in_use(),
    }


class RefreshConfigRequest(BaseModel):
    group_id: str
    config: Dict[str, Any]


@router.post("/config")
def api_overlay_refresh_config(req: RefreshConfigRequest):
    group = _require_group(req.group_id)
    current = dict(group.get("overlayRefresh") or {})
    cfg = {
        "enabled": bool(req.config.get("enabled")),
        "scheduleCron": (req.config.get("scheduleCron") or "").strip() or None,
        "plexLabel": str(req.config.get("plexLabel") if req.config.get("plexLabel") is not None else refresh.DEFAULT_LABEL).strip(),
        "lastRunAt": current.get("lastRunAt"),
        "lastRunStats": current.get("lastRunStats"),
    }
    from .. import scheduler as scheduler_module
    if cfg["enabled"] and cfg["scheduleCron"] and scheduler_module._build_cron_trigger(cfg["scheduleCron"]) is None:
        raise HTTPException(400, "Invalid schedule (expected a cron expression like '0 4 * * *')")
    updated = db.set_library_group_overlay_refresh(req.group_id, cfg)
    if updated is None:
        raise HTTPException(404, "Library group not found")
    try:
        if cfg["enabled"] and cfg["scheduleCron"]:
            scheduler_module.schedule_overlay_refresh(req.group_id, cfg["scheduleCron"])
        else:
            scheduler_module.cancel_overlay_refresh(req.group_id)
    except Exception as e:
        logger.warning("[OVERLAY_REFRESH] Could not update the schedule for %s: %s", req.group_id, e)
    return {"group": updated, "schedule": scheduler_module.get_overlay_refresh_schedule(req.group_id)}


class RefreshRunRequest(BaseModel):
    group_id: str
    apply: bool = False          # False = check only (nothing is uploaded)
    keys: Optional[List[str]] = None  # limit to these "server:rating_key:season" keys
    force: bool = False          # re-render even when nothing changed
    remove: bool = False         # re-send without overlays and stop tracking
    scope: str = "all"           # v1.9.128: "all", "posters" or "cards" (title cards); v1.9.137 "thumbs"


@router.post("/run")
def api_overlay_refresh_run(req: RefreshRunRequest):
    _require_group(req.group_id)
    if req.scope not in ("all", "posters", "cards", "thumbs"):
        raise HTTPException(400, "scope must be all, posters, cards or thumbs")
    if not refresh.start_run(req.group_id, req.apply, req.keys, req.force, remove=req.remove, scope=req.scope):
        raise HTTPException(409, "A check or refresh is already running for this group")
    return {"status": "started"}


@router.get("/by-overlay")
def api_overlay_refresh_by_overlay(config_id: str):
    """Tracked posters sent with this overlay, per library group. Used by the
    Overlay Manager to offer a refresh after the overlay is saved."""
    from ..media_server import get_server_label
    from .. import title_card_overlays, thumb_overlays
    states = [s for s in db.get_all_overlay_states() if config_id in refresh.state_overlay_ids(s)]
    # v1.9.128: title cards drawn with a title card preset that has this overlay.
    cards = {c["group_id"]: c for c in title_card_overlays.by_overlay(config_id)}
    # v1.9.137: the server's thumb art drawn with a thumb art preset that has it.
    thumbs = {t["group_id"]: t for t in thumb_overlays.by_overlay(config_id)}
    groups = []
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        pairs = set(refresh.group_pairs(group))
        mine = [s for s in states if (s["server_id"], str(s.get("library_id"))) in pairs]
        card = cards.get(group.get("id")) or {}
        thumb = thumbs.get(group.get("id")) or {}
        if not mine and not card and not thumb:
            continue
        g = _with_thumbs(_with_cards({
            "group_id": group.get("id"),
            "group_name": _group_name(group),
            "keys": [refresh.state_key(s) for s in mine],
            "items": _title_items(mine),
            "running": refresh.get_status(group.get("id")).get("state") == "running",
        }, card), thumb)
        groups.append(g)
    return {"groups": groups, "total": sum(len(g["items"]) for g in groups),
            "total_cards": sum(g["card_shows"] for g in groups),
            "total_card_skipped": sum(g.get("card_skipped") or 0 for g in groups),
            "total_thumbs": sum(g["thumb_titles"] for g in groups)}


def _with_cards(g: Dict[str, Any], card: Dict[str, Any]) -> Dict[str, Any]:
    """Add one group's title cards (title_card_overlays.by_overlay/by_preset)
    to a refresh offer: their keys to "keys", one item per show (kind "card")."""
    from ..media_server import get_server_label
    g["keys"] = list(g["keys"]) + list(card.get("keys") or [])
    shows: Dict[str, Dict[str, Any]] = {}
    for it in card.get("items") or []:
        name = str(it.get("title") or "Show")
        row = shows.setdefault(name, {"title": name, "servers": [], "kind": "card"})
        label = get_server_label(it.get("server_id"))
        if label not in row["servers"]:
            row["servers"].append(label)
    g["items"] = sorted(list(g["items"]) + list(shows.values()),
                        key=lambda r: (r.get("kind") == "card", str(r["title"]).lower()))
    g["card_shows"] = len(shows)
    g["card_presets"] = list(card.get("presets") or [])
    # v2.2.0-beta.31: show copies whose title cards the edit can't change (left out).
    g["card_skipped"] = int(card.get("skipped") or 0)
    return g


def _with_thumbs(g: Dict[str, Any], thumb: Dict[str, Any]) -> Dict[str, Any]:
    """v1.9.137: the same for one group's thumb art with overlays
    (thumb_overlays.by_overlay/by_preset): one item per title (kind "thumb")."""
    from ..media_server import get_server_label
    g["keys"] = list(g["keys"]) + list(thumb.get("keys") or [])
    titles: Dict[str, Dict[str, Any]] = {}
    for it in thumb.get("items") or []:
        name = str(it.get("title") or "Title")
        row = titles.setdefault(name, {"title": name, "servers": [], "kind": "thumb"})
        label = get_server_label(it.get("server_id"))
        if label not in row["servers"]:
            row["servers"].append(label)
    order = {"poster": 0, "card": 1, "thumb": 2}
    g["items"] = sorted(list(g["items"]) + list(titles.values()),
                        key=lambda r: (order.get(r.get("kind") or "poster", 0), str(r["title"]).lower()))
    g["thumb_titles"] = len(titles)
    g["thumb_presets"] = list(thumb.get("presets") or [])
    return g


class OverlayRunRequest(BaseModel):
    config_id: str
    group_ids: Optional[List[str]] = None  # default: every group that uses it


@router.post("/run-overlay")
def api_overlay_refresh_run_overlay(req: OverlayRunRequest):
    """Refresh the posters sent with one overlay. Only posters whose overlay
    now comes out differently are re-sent (a normal, non-forced refresh)."""
    found = api_overlay_refresh_by_overlay(req.config_id)["groups"]
    started, busy = [], []
    for g in found:
        if req.group_ids is not None and g["group_id"] not in req.group_ids:
            continue
        if refresh.start_run(g["group_id"], True, g["keys"]):
            started.append(g["group_name"])
        else:
            busy.append(g["group_name"])
    return {"started": started, "busy": busy}


class PresetRefreshRequest(BaseModel):
    template_id: str
    preset_id: str
    # The preset's overlay lists before the save: {"series"|"season": {"ids": [...], "below": [...]}}
    old: Dict[str, Dict[str, List[str]]]
    include_different: bool = False
    group_ids: Optional[List[str]] = None  # run-preset only; default: every group found


def _title_items(states: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from ..media_server import get_server_label
    titles: Dict[str, Dict[str, Any]] = {}
    for s in states:
        name = refresh._display_title(s)
        row = titles.setdefault(name, {"title": name, "servers": [], "kind": "poster"})
        label = get_server_label(s["server_id"])
        if label not in row["servers"]:
            row["servers"].append(label)
    return sorted(titles.values(), key=lambda r: str(r["title"]).lower())


def _preset_groups(req: PresetRefreshRequest) -> List[Dict[str, Any]]:
    if req.template_id == "titlecard":
        return _card_preset_groups(req)
    if req.template_id == "thumbart":
        return _thumb_preset_groups(req)
    found = refresh.match_preset_states(req.template_id, req.preset_id, req.old)
    groups = []
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        pairs = set(refresh.group_pairs(group))
        part: Dict[str, Any] = {}
        for kind in ("matching", "different"):
            mine = [s for s in found[kind] if (s["server_id"], str(s.get("library_id"))) in pairs]
            part[kind] = {"states": mine, "keys": [refresh.state_key(s) for s in mine],
                          "items": _title_items(mine)}
        if not part["matching"]["states"] and not part["different"]["states"]:
            continue
        groups.append({"group_id": group.get("id"), "group_name": _group_name(group), **part})
    return groups


def _card_preset_groups(req: PresetRefreshRequest) -> List[Dict[str, Any]]:
    """v1.9.128: a title card preset's overlays changed. The title cards drawn
    with it always follow its lists, so they are all "matching"."""
    from .. import title_card_overlays
    # v2.2.0-beta.31: with the list before the save, only the cards the change can affect.
    old = (req.old or {}).get("series") if isinstance(req.old, dict) else None
    cards = {c["group_id"]: c for c in title_card_overlays.by_preset(req.preset_id, old)}
    groups = []
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        card = cards.get(group.get("id"))
        if not card:
            continue
        g = _with_cards({"keys": [], "items": []}, card)
        groups.append({"group_id": group.get("id"), "group_name": _group_name(group),
                       "matching": {"states": [], "keys": g["keys"], "items": g["items"]},
                       "different": {"states": [], "keys": [], "items": []}})
    return groups


def _thumb_preset_groups(req: PresetRefreshRequest) -> List[Dict[str, Any]]:
    """v1.9.137: a thumb art preset's overlays changed. The server's thumb art
    drawn with it always follows its list, so it is all "matching"."""
    from .. import thumb_overlays
    thumbs = {t["group_id"]: t for t in thumb_overlays.by_preset(req.preset_id)}
    groups = []
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        thumb = thumbs.get(group.get("id"))
        if not thumb:
            continue
        g = _with_thumbs({"keys": [], "items": []}, thumb)
        groups.append({"group_id": group.get("id"), "group_name": _group_name(group),
                       "matching": {"states": [], "keys": g["keys"], "items": g["items"]},
                       "different": {"states": [], "keys": [], "items": []}})
    return groups


@router.post("/by-preset")
def api_overlay_refresh_by_preset(req: PresetRefreshRequest):
    """Tracked posters sent with a preset whose overlays just changed, per
    library group: those that followed the old lists ("matching") and those
    that currently have other overlays ("different")."""
    groups = _preset_groups(req)
    out = []
    for g in groups:
        out.append({
            "group_id": g["group_id"], "group_name": g["group_name"],
            "matching": {"keys": g["matching"]["keys"], "items": g["matching"]["items"]},
            "different": {"keys": g["different"]["keys"], "items": g["different"]["items"]},
            "running": refresh.get_status(g["group_id"]).get("state") == "running",
        })
    return {
        "groups": out,
        "total_matching": sum(len(g["matching"]["items"]) for g in out),
        "total_different": sum(len(g["different"]["items"]) for g in out),
    }


@router.post("/run-preset")
def api_overlay_refresh_run_preset(req: PresetRefreshRequest):
    """Point the chosen tracked posters at the preset's new overlay lists and
    refresh them (non-forced: only posters that now look different are sent)."""
    new = refresh.preset_overlay_lists(req.template_id, req.preset_id)
    started, busy = [], []
    for g in _preset_groups(req):
        if req.group_ids is not None and g["group_id"] not in req.group_ids:
            continue
        states = g["matching"]["states"] + (g["different"]["states"] if req.include_different else [])
        card_keys = [k for k in g["matching"]["keys"] if str(k).startswith("card:")]
        if not states and not card_keys:
            continue
        if refresh.get_status(g["group_id"]).get("state") == "running":
            busy.append(g["group_name"])
            continue
        for s in states:
            kind = "series" if s.get("season_index") is None else "season"
            db.set_overlay_state_overlay_lists(s["server_id"], str(s["rating_key"]), s.get("season_index"),
                                               new[kind]["ids"], new[kind]["below"])
        if refresh.start_run(g["group_id"], True, [refresh.state_key(s) for s in states] + card_keys):
            started.append(g["group_name"])
        else:
            busy.append(g["group_name"])
    return {"started": started, "busy": busy}


@router.get("/status")
def api_overlay_refresh_status(group_id: str):
    return refresh.get_status(group_id)


@router.get("/items")
def api_overlay_refresh_items(group_id: str):
    """Every tracked poster in the group with what its overlay last showed."""
    group = _require_group(group_id)
    states = db.get_overlay_states(refresh.group_pairs(group))
    from ..media_server import get_server_label
    names = {c["id"]: c.get("name") or c["id"] for c in db.get_all_overlay_configs()}
    preset_names = {
        (tid, p["id"]): p.get("name") or p["id"]
        for tid, block in db.get_all_presets().items()
        for p in block.get("presets") or []
    }
    out = []
    usage: dict = {}
    for s in states:
        overlays = []
        for cid in refresh.state_overlay_ids(s):
            overlays.append({"id": cid, "name": names.get(cid, cid), "missing": cid not in names})
            entry = usage.setdefault(cid, {"id": cid, "name": names.get(cid, cid), "missing": cid not in names, "count": 0})
            entry["count"] += 1
        out.append({
            "overlays": overlays,
            "key": refresh.state_key(s),
            "server_id": s["server_id"],
            "server": get_server_label(s["server_id"]),
            "rating_key": s["rating_key"],
            "season_index": s.get("season_index"),
            "title": s.get("title"),
            "year": s.get("year"),
            "preset_id": s.get("preset_id"),
            "template_id": s.get("template_id"),
            "preset_name": preset_names.get((s.get("template_id"), s.get("preset_id"))) if s.get("preset_id") else None,
            "overlay": [e.get("label") + (f" = {e['value']}" if e.get("value") else "") for e in (s.get("summary") or [])],
            "updated_at": s.get("updated_at"),
        })
    return {"items": out, "overlays": sorted(usage.values(), key=lambda o: (o["missing"], str(o["name"]).lower()))}


@router.get("/log")
def api_overlay_refresh_log(group_id: str, limit: int = 300):
    return {"entries": db.get_overlay_refresh_log(group_id, max(1, min(limit, 2000)))}


class DataRefreshRequest(BaseModel):
    ratingsDays: float
    listsHours: float


@router.get("/data-refresh")
def api_overlay_data_refresh():
    """How often ratings and lists are re-fetched (Overlay Manager > Scheduler),
    plus every library group's Overlay Refresh schedule for the overview."""
    from .. import list_sources
    from .. import scheduler as scheduler_module
    groups = []
    for group in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        cfg = group.get("overlayRefresh") or {}
        groups.append({
            "id": group.get("id"),
            "name": group.get("name"),
            "mediaType": group.get("mediaType"),
            "members": group.get("members") or [],
            "enabled": bool(cfg.get("enabled")),
            "scheduleCron": cfg.get("scheduleCron") or "",
            "lastRunAt": cfg.get("lastRunAt"),
            "nextRun": (scheduler_module.get_overlay_refresh_schedule(group.get("id")) or {}).get("next_run_time"),
        })
    return {**list_sources.get_refresh_settings(), "groups": groups,
            "data_refresh": dict(refresh.data_refresh_status),
            "maintainerrOverlays": refresh.maintainerr_overlays_in_use(),
            "runs": {g["id"]: refresh.get_status(g["id"]).get("state") for g in groups if g.get("id")}}


@router.post("/data-refresh/now")
def api_overlay_data_refresh_now():
    """Fetch every list and rating overlays use now, regardless of age."""
    if not refresh.start_data_refresh():
        raise HTTPException(409, "Lists and ratings are already being refreshed")
    return {"status": "started"}


@router.post("/data-refresh")
def api_overlay_data_refresh_save(req: DataRefreshRequest):
    from .. import list_sources
    try:
        return list_sources.save_refresh_settings(req.ratingsDays, req.listsHours)
    except (TypeError, ValueError):
        raise HTTPException(400, "Enter a number of days and hours")
