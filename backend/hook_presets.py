"""Keep the preset an older webhook named when a library gets its own (v1.9.165).

webui-overhaul-dev put the preset in the webhook's address
(/api/webhook/radarr/{template}/{preset}). A webhook made for one library has
none: its titles are drawn with the library's design preset. A library that
never had one set got no posters after the switch. So the older webhook's
preset is copied to such a library. Only the preset: "make posters for new
titles a scan finds" stays as it was.
"""
from typing import Any, Dict, Iterable, List, Optional

from . import database as db
from .config import logger


def _poster(group: Dict[str, Any], ui: Dict[str, Any]) -> Dict[str, Any]:
    from . import art_plan
    return art_plan.normalize(art_plan.from_legacy(group, ui))


def _exists(template_id: Optional[str], preset_id: Optional[str]) -> bool:
    from .design_preset import _exists as exists
    return exists(template_id or "uniformlogo", preset_id)


def missing(group: Dict[str, Any], ui: Dict[str, Any]) -> bool:
    """Does this library make its posters with Simposter design, without a
    design preset (or with one that was deleted)? Its webhook can't then."""
    po = _poster(group, ui)["poster"]
    return po["source"] == "design" and po["auto"] and not _exists(po.get("templateId"), po.get("presetId"))


def hook_preset(hooks: Iterable[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """The first of these webhooks' presets that still exists."""
    for h in hooks:
        t, p = h.get("template_id") or "uniformlogo", h.get("preset_id")
        if p and _exists(t, p):
            return {"template_id": t, "preset_id": p}
    return None


def copy_to(group_ids: Iterable[str], hooks: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Give each of these libraries that has no design preset the older
    webhooks' one. Returns [{group_id, name, template_id, preset_id,
    preset_name, art_plan}] for the ones changed. Never raises."""
    try:
        found = hook_preset(hooks)
        ids = {str(x) for x in group_ids}
        if not found or not ids:
            return []
        from . import art_plan
        ui = db.get_ui_settings() or {}
        done = []
        for g in ui.get("libraryGroups") or []:
            if str(g.get("id")) not in ids or not g.get("members"):
                continue
            plan = _poster(g, ui)
            po = plan["poster"]
            # With MediUX or the server's posters, a preset beside "make posters
            # for new titles" would change what a scan does.
            if _exists(po.get("templateId"), po.get("presetId")) or (po["source"] != "design" and plan["scan"]):
                continue
            po.update(templateId=found["template_id"], presetId=found["preset_id"])
            auto = {"autoGenerateTemplateId": found["template_id"], "autoGeneratePresetId": found["preset_id"]}
            cfg = art_plan._auto_cfg(g, ui)
            if cfg:
                cfg.update(auto)
            else:  # the Plex library has no mapping entry yet
                art_plan.apply(g, ui, plan)
            done.append({"group_id": str(g.get("id")), "name": g.get("name") or str(g.get("id")), **found,
                         "preset_name": (db.get_preset(found["template_id"], found["preset_id"]) or {}).get("name")
                         or found["preset_id"]})
        if not done:
            return []
        db.save_ui_settings(ui)
        ui = db.get_ui_settings() or {}
        by_id = {str(g.get("id")): g for g in ui.get("libraryGroups") or []}
        for d in done:
            d["art_plan"] = art_plan.normalize(art_plan.from_legacy(by_id[d["group_id"]], ui))
            logger.info("[ARR] %s: its design preset is now %s, from its older webhook", d["name"], d["preset_name"])
        return done
    except Exception as e:
        logger.warning("[ARR] Couldn't copy the older webhook's preset to the library: %s", e)
        return []
