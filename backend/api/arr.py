"""Radarr/Sonarr connections: test one, list an instance's tags, and add or
remove Simposter's own webhooks in it (v1.9.82).

Otherwise read only (see backend/arr_client.py). The connections themselves are saved
with the rest of the settings (UISettings.arrInstances).
"""
from typing import List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import arr_client, hook_presets
from ..config import SECRET_MASK

router = APIRouter()


class ArrTestRequest(BaseModel):
    type: str
    url: str = ""
    apiKey: str = ""
    instance_id: Optional[str] = None


def _origin(url) -> tuple:
    p = urlparse(str(url or "").strip())
    return (p.scheme.lower(), p.netloc.lower())


@router.post("/arr/test")
def api_arr_test(req: ArrTestRequest):
    if req.type not in arr_client.TYPES:
        raise HTTPException(status_code=400, detail="type must be 'radarr' or 'sonarr'")
    key = req.apiKey
    if key in (SECRET_MASK, ""):
        # The page never sees the real key. Use the stored one, but only for
        # the stored address, so it is never sent to another host.
        stored = arr_client.get_instance(req.instance_id) or {}
        if not stored.get("apiKey"):
            return {"ok": False, "app": "", "version": "", "error": "Enter the API key"}
        if _origin(req.url) != _origin(stored.get("url")):
            return {"ok": False, "app": "", "version": "",
                    "error": "The address changed, so enter the API key again"}
        key = stored["apiKey"]
    return arr_client.test_connection(req.type, req.url, key)


class ArrWebhookRequest(BaseModel):
    simposter_url: str
    # v1.9.140: ignored. Webhooks are made per library and carry no preset, so
    # each title is drawn with its library's design preset.
    template_id: str = "uniformlogo"
    preset_id: str = ""
    # The library groups to add a webhook for; empty: the groups linked to this
    # Radarr/Sonarr, plus the unlinked ones when it's the first of its kind.
    group_ids: Optional[List[str]] = None
    # v1.9.141 (setup wizard, after the group step): also remove this app's
    # per-library webhooks for libraries now linked to another Radarr/Sonarr.
    prune_moved: bool = False
    # v1.9.143 (wizard sync): a Radarr/Sonarr that serves no library answers
    # status "none" instead of an error.
    sync_only: bool = False
    # v1.9.148 (wizard and Settings sync): when set, a library webhook is not
    # added beside a webhook with no library (the older all-libraries kind)
    # unless that one's id is listed here (it is about to be removed), so a
    # title is never sent twice. Absent: the old behaviour.
    replacing_ids: Optional[List[int]] = None
    # v1.9.148: also point this one's library webhooks at simposter_url.
    update_address: bool = False


def _media_for(instance: dict) -> str:
    return "movie" if instance.get("type") == "radarr" else "tv"


def _target_groups(instance: dict, ui: dict, group_ids: Optional[List[str]]) -> list:
    """The library groups this Radarr/Sonarr gets a webhook for (v1.9.140)."""
    want = _media_for(instance)
    groups = [g for g in ui.get("libraryGroups") or [] if g.get("mediaType") == want and g.get("members")]
    if group_ids:
        ids = {str(x) for x in group_ids}
        return [g for g in groups if str(g.get("id")) in ids]
    # One Radarr/Sonarr per library (v1.9.145): its link, else the first
    # enabled one of that kind.
    me = str(instance.get("id"))
    insts = [i for i in ui.get("arrInstances") or [] if isinstance(i, dict)]
    return [g for g in groups if arr_client.library_arr_id(g, insts) == me]


def _only_library(instance: dict, ui: dict, group_id) -> bool:
    """This Radarr/Sonarr serves no other library group, so its webhook needs
    no library in its name."""
    return {str(g.get("id")) for g in _target_groups(instance, ui, None)} <= {str(group_id)}


def _hook_name(group: dict) -> str:
    return f"Simposter ({group.get('name') or group.get('id')})"[:100]


def _hook_group(w: dict, groups: list) -> str:
    """The library group id a Simposter webhook is for: its group_id, the group
    its ?group=<name> names (the Automation URL maker's older form), or
    (v1.9.142) the group holding its ?library_id=. "" when none matches, as for
    a webhook with no library (the webhooks' cooldown does the same)."""
    if w.get("group_id"):
        return str(w["group_id"])
    name = str(w.get("group") or "").strip().lower()
    if name:
        g = next((g for g in groups if str(g.get("name") or "").strip().lower() == name), None)
        if g:
            return str(g.get("id"))
    lib = str(w.get("library_id") or "").strip()
    if lib:
        g = next((g for g in groups if any(str(m.get("libraryId")) == lib for m in g.get("members") or [])), None)
        if g:
            return str(g.get("id"))
    return ""


def _older(hooks: list, groups: Optional[list] = None, targets: Optional[set] = None) -> list:
    """Simposter webhooks to offer for removal: ones not made for one library
    group (the old one-preset or all-libraries ones, ones scoped by a Plex
    library id), and (v1.9.141) ones for a library this Radarr/Sonarr no longer
    serves: linked to another one, or removed (targets: the ids it serves)."""
    groups = [g for g in groups or [] if isinstance(g, dict)]
    out = []
    for w in hooks:
        gid = _hook_group(w, groups)
        if not gid:
            out.append(w)
        elif targets is not None and gid not in targets:
            out.append(w)
    return out


@router.get("/arr/{instance_id}/webhook")
def api_arr_webhook_status(instance_id: str, group_ids: str = ""):
    """Read only: does this Radarr/Sonarr already have Simposter's webhooks?
    Since v1.9.140 there is one per library: status is "exists" only when every
    library it serves (group_ids, comma separated, or as _target_groups picks)
    has its own; libraries lists each with has_hook, older the webhooks not
    made for one library."""
    from .. import database as db
    instance = arr_client.get_instance(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    base = arr_client.webhook_status(instance)
    if base["status"] not in ("exists", "missing"):
        return {**base, "libraries": [], "older": []}
    listed = arr_client.list_webhooks(instance)
    if listed["error"]:
        return {**base, "libraries": [], "older": []}
    ids = [x for x in group_ids.split(",") if x.strip()] or None
    ui = db.get_ui_settings() or {}
    groups = ui.get("libraryGroups") or []
    targets = _target_groups(instance, ui, ids)
    tids = {str(g.get("id")) for g in targets}
    # Older is judged against every library this one serves, not only the ones
    # asked about, so a valid webhook is never offered for removal (v1.9.142).
    all_tids = {str(g.get("id")) for g in _target_groups(instance, ui, None)} | tids
    hooked = {_hook_group(w, groups) for w in listed["webhooks"]}
    libs = [{"id": str(g.get("id")), "name": g.get("name") or str(g.get("id")), "has_hook": str(g.get("id")) in hooked}
            for g in targets]
    mine = [w for w in listed["webhooks"] if _hook_group(w, groups) in tids]
    status = "exists" if libs and all(x["has_hook"] for x in libs) else "missing"
    on_import = all(w.get("on_import") for w in mine) if mine else base["on_import"]
    return {"status": status, "name": ", ".join(w["name"] for w in mine) or base["name"], "on_import": on_import,
            "error": "", "libraries": libs, "older": [{"id": w["id"], "name": w["name"]} for w in _older(listed["webhooks"], groups, all_tids)]}


@router.post("/arr/{instance_id}/webhook")
def api_arr_webhook(instance_id: str, req: ArrWebhookRequest):
    """Add Simposter's webhooks to a saved Radarr/Sonarr (setup wizard, poster
    setup guide): one per library group (v1.9.140; there is no webhook for
    every library any more). Libraries that already have theirs are left as
    they are. The instance's stored key is used."""
    from .. import database as db
    instance = arr_client.get_instance(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    if not str(req.simposter_url or "").strip().lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="The Simposter address must start with http:// or https://")
    ui = db.get_ui_settings() or {}
    groups = ui.get("libraryGroups") or []
    targets = _target_groups(instance, ui, req.group_ids)
    if req.group_ids:
        # Only libraries that use this one (v1.9.148: Settings syncs just the
        # libraries whose Radarr/Sonarr changed, on every one of that kind).
        served = {str(g.get("id")) for g in _target_groups(instance, ui, None)}
        targets = [g for g in targets if str(g.get("id")) in served]
    if not targets and not (req.prune_moved or req.sync_only):
        kind = "movie" if _media_for(instance) == "movie" else "TV"
        if any(g.get("mediaType") == _media_for(instance) and g.get("members") for g in groups if isinstance(g, dict)):
            app = "Radarr" if instance.get("type") == "radarr" else "Sonarr"
            raise HTTPException(status_code=400, detail=f"No {kind} library uses this {app}: tick one under Libraries on its card in Settings -> Connections")
        raise HTTPException(status_code=400, detail=f"No {kind} library to add a webhook for (add one in Settings -> Library groups first)")
    secret = _current_secret()
    created, exists, errors = [], [], []
    before = arr_client.list_webhooks(instance)
    by_group = {_hook_group(w, groups): w for w in before["webhooks"]} if not before["error"] else {}
    covered_by = []
    if req.replacing_ids is not None and not before["error"]:
        keep = {str(x) for x in req.replacing_ids}
        covered_by = [w["name"] for w in before["webhooks"] if not _hook_group(w, groups) and str(w["id"]) not in keep]
    updated = []
    if req.update_address and not before["error"]:
        base = str(req.simposter_url).strip().rstrip("/")
        stale = [w["id"] for g in targets for w in [by_group.get(str(g.get("id")))]
                 if w and str(w.get("address") or "").rstrip("/") != base]
        if stale:
            res = arr_client.update_webhook_address(instance, stale, base)
            updated = res["updated"]
            if res["error"]:
                errors.append(f"address: {res['error']}")
    for g in ([] if covered_by else targets):
        have = by_group.get(str(g.get("id")))
        if have:  # e.g. one made with the Automation URL maker's ?group=<name>
            exists.append(have.get("name") or _hook_name(g))
            continue
        url = arr_client.build_webhook_url(instance.get("type"), req.simposter_url, None, None,
                                           secret, group_id=str(g.get("id")))
        r = arr_client.add_library_webhook(instance, url, _hook_name(g), str(g.get("id")),
                                           only_library=len(targets) == 1 and _only_library(instance, ui, g.get("id")))
        if r.get("status") == "created":
            created.append(r.get("name") or _hook_name(g))
        elif r.get("status") == "exists":
            exists.append(r.get("name") or _hook_name(g))
        else:
            errors.append(f"{g.get('name') or g.get('id')}: {r.get('error') or 'failed'}")
    # v1.9.165: a library whose webhook names no preset is drawn with its design
    # preset. One without gets the preset of the older webhook being replaced.
    presets_copied: list = []
    if not covered_by and not before["error"]:
        after = arr_client.list_webhooks(instance) if created else before
        plain = {_hook_group(w, groups) for w in after["webhooks"] if not w.get("preset_id")}
        presets_copied = hook_presets.copy_to([g.get("id") for g in targets if str(g.get("id")) in plain],
                                              [w for w in before["webhooks"] if not _hook_group(w, groups)])
    status = "created" if created else ("exists" if exists and not errors else "error")
    if created and errors:
        status = "partial"
    if covered_by and not errors:
        status = "covered"
    if not targets:  # prune_moved/sync_only on a Radarr/Sonarr with no library (v1.9.142)
        status = "none"
    listed = arr_client.list_webhooks(instance)
    tids = {str(g.get("id")) for g in targets}
    moved = []
    if req.prune_moved and not listed["error"]:
        # Libraries another Radarr/Sonarr of this kind serves now: linked to
        # it, or not linked when it's the first one (v1.9.143).
        elsewhere = set()
        for other in ui.get("arrInstances") or []:
            if isinstance(other, dict) and other.get("type") == instance.get("type") \
                    and str(other.get("id")) != str(instance.get("id")) and other.get("enabled") is not False:
                elsewhere |= {str(g.get("id")) for g in _target_groups(other, ui, None)}
        # v1.9.156: and libraries unticked on every card (they use none).
        insts = [i for i in ui.get("arrInstances") or [] if isinstance(i, dict)]
        elsewhere |= {str(g.get("id")) for g in groups if isinstance(g, dict) and g.get("members")
                      and g.get("mediaType") == _media_for(instance) and not arr_client.library_arr_id(g, insts)}
        for w in listed["webhooks"]:
            gid = _hook_group(w, groups)
            if gid in elsewhere and gid not in tids:
                if w.get("preset_id"):  # the library's new webhook elsewhere has none
                    presets_copied += hook_presets.copy_to([gid], [w])
                if arr_client.delete_webhook(instance, w["id"]).get("status") == "removed":
                    moved.append(w["name"])
        if moved:
            listed = arr_client.list_webhooks(instance)
    older = [{"id": w["id"], "name": w["name"]} for w in _older(listed["webhooks"], groups, tids)] if not listed["error"] else []
    ui = db.get_ui_settings() or {}
    named = {_hook_group(w, groups) for w in listed["webhooks"] if w.get("preset_id")} if not listed["error"] else set()
    no_preset = [] if covered_by else [
        g.get("name") or str(g.get("id")) for g in ui.get("libraryGroups") or []
        if str(g.get("id")) in tids - named and hook_presets.missing(g, ui)]
    return {"status": status, "name": ", ".join(created + exists), "created": created, "exists": exists,
            "errors": errors, "error": "; ".join(errors), "older": older, "moved": moved,
            "covered_by": covered_by, "updated": updated,
            # v1.9.165: libraries given an older webhook's preset, and ones
            # whose webhook can't make posters for want of a design preset.
            "presets_copied": presets_copied, "no_preset": no_preset}


class ArrLibraryWebhookRequest(BaseModel):
    simposter_url: str
    # No preset: each library's design preset draws it. A library is needed
    # since v1.9.140 (no webhook for every library any more).
    template_id: str = "uniformlogo"
    preset_id: str = ""
    group_id: str = ""


def _saved_instance(instance_id: str) -> dict:
    instance = arr_client.get_instance(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    return instance


def _current_secret() -> str:
    """The secret the webhook endpoints check: the one saved in Settings, or
    the WEBHOOK_SECRET env var when none is saved (ui_settings does the same).
    Reading only the saved one left the env var's secret out of the address,
    so Radarr/Sonarr's test call was refused and the webhook wasn't added."""
    import os
    from .. import database as db
    saved = str(((db.get_ui_settings() or {}).get("automation") or {}).get("webhookSecret") or "")
    return saved or os.getenv("WEBHOOK_SECRET") or ""


@router.get("/arr-webhooks/secret-status")
def api_arr_webhook_secret_status():
    """Saved Radarr/Sonarr whose Simposter webhooks don't carry the saved webhook
    secret (v1.9.84): asked after the secret changes. The secret never leaves."""
    secret = _current_secret()
    out = []
    for inst in arr_client._instances():
        if inst.get("enabled") is False or not inst.get("url"):
            continue
        st = arr_client.secret_status(inst, secret)
        if st["stale"] or st["error"]:
            out.append({"id": inst.get("id"), "name": inst.get("name") or inst.get("type"),
                        "type": inst.get("type"), **st})
    return {"instances": out, "stale": sum(i["stale"] for i in out)}


@router.post("/arr-webhooks/update-secret")
def api_arr_webhook_update_secret():
    """Put the saved webhook secret into every Simposter webhook in the saved,
    enabled Radarr/Sonarr instances (v1.9.84)."""
    secret = _current_secret()
    out = []
    for inst in arr_client._instances():
        if inst.get("enabled") is False or not inst.get("url"):
            continue
        r = arr_client.update_webhook_secrets(inst, secret)
        if r["updated"] or r["failed"] or r["error"]:
            out.append({"id": inst.get("id"), "name": inst.get("name") or inst.get("type"), **r})
    return {"instances": out, "updated": sum(i["updated"] for i in out), "failed": sum(i["failed"] for i in out)}


@router.get("/arr/{instance_id}/webhooks")
def api_arr_webhooks(instance_id: str):
    """Every Simposter webhook in this Radarr/Sonarr (v1.9.82). Read only."""
    return arr_client.list_webhooks(_saved_instance(instance_id))


@router.post("/arr/{instance_id}/webhooks")
def api_arr_add_library_webhook(instance_id: str, req: ArrLibraryWebhookRequest):
    """Add a Simposter webhook for one library group to this Radarr/Sonarr
    (Settings -> Connections, v1.9.82). One per library; the stored key is used."""
    from .. import database as db
    instance = _saved_instance(instance_id)
    if not str(req.simposter_url or "").strip().lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="The Simposter address must start with http:// or https://")
    ui = db.get_ui_settings() or {}
    want = "movie" if instance.get("type") == "radarr" else "tv"
    secret = _current_secret()
    if not req.group_id:
        raise HTTPException(status_code=400, detail="Pick the library this webhook is for")
    group = next((g for g in ui.get("libraryGroups") or [] if str(g.get("id")) == str(req.group_id)), None)
    if not group:
        raise HTTPException(status_code=404, detail="Unknown library (save Settings first)")
    if group.get("mediaType") != want:
        raise HTTPException(status_code=400, detail=f"{instance.get('type', '').capitalize()} sends {'movies' if want == 'movie' else 'shows'}; pick a {'movie' if want == 'movie' else 'TV'} library")
    # One Radarr/Sonarr per library (v1.9.146): only the one it uses.
    insts = [i for i in ui.get("arrInstances") or [] if isinstance(i, dict)]
    uses = arr_client.library_arr_id(group, insts)
    app = 'Radarr' if want == 'movie' else 'Sonarr'
    if uses and uses != str(instance.get("id")):
        other = next((i for i in insts if str(i.get("id")) == uses), {})
        raise HTTPException(status_code=400, detail=f"{group.get('name') or 'This library'} uses {other.get('name') or other.get('type') or 'another one'}: each library has one {app}, ticked under Libraries on its card in Settings -> Connections")
    if not uses:  # unticked on every card (v1.9.156)
        raise HTTPException(status_code=400, detail=f"{group.get('name') or 'This library'} uses no {app}: tick it under Libraries on this {app}'s card in Settings -> Connections")
    url = arr_client.build_webhook_url(instance.get("type"), req.simposter_url, req.template_id, req.preset_id,
                                       secret, group_id=str(req.group_id))
    return arr_client.add_library_webhook(instance, url, _hook_name(group), str(req.group_id),
                                          only_library=_only_library(instance, ui, req.group_id))


@router.delete("/arr/{instance_id}/webhooks/{notification_id}")
def api_arr_delete_webhook(instance_id: str, notification_id: int):
    """Remove one Simposter webhook from this Radarr/Sonarr (v1.9.82). Other
    connections are never touched."""
    from .. import database as db
    instance = _saved_instance(instance_id)
    listed = arr_client.list_webhooks(instance)
    out = arr_client.delete_webhook(instance, notification_id)
    out["presets_copied"] = []
    if out.get("status") == "removed" and not listed["error"]:
        # v1.9.165: an older webhook with its own preset: the libraries it drew
        # for keep that preset. Also one with no webhook of its own yet
        # (v1.9.166: removing the older one first lost it), unless another
        # older webhook still draws its titles with a preset.
        ui = db.get_ui_settings() or {}
        groups = ui.get("libraryGroups") or []
        named = [w for w in listed["webhooks"] if w.get("preset_id")]
        gone = [w for w in named if str(w["id"]) == str(notification_id)]
        if gone:
            mine = {str(g.get("id")) for g in _target_groups(instance, ui, None)}
            own = _hook_group(gone[0], groups)
            plain = {_hook_group(w, groups) for w in listed["webhooks"] if not w.get("preset_id")}
            kept = {_hook_group(w, groups) for w in named if w is not gone[0]}
            ids = {own} if own else mine
            if "" in kept:
                ids &= plain
            out["presets_copied"] = hook_presets.copy_to(ids - (kept - plain), gone)
    return out


@router.get("/arr/{instance_id}/tags")
def api_arr_tags(instance_id: str):
    if not arr_client.get_instance(instance_id):
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance")
    synced = arr_client.refresh(instance_id, 300)
    return {"tags": arr_client.known_tags(instance_id), "synced": synced,
            "error": "" if synced else arr_client.last_error(instance_id)}


@router.post("/arr/{instance_id}/tags/sync")
def api_arr_tags_sync(instance_id: str, remove: bool = False):
    """Add Simposter's tags to the titles it manages (and take them off the
    rest), or with remove=true take all of Simposter's tags off (v1.9.70)."""
    from .. import arr_tags
    if not arr_client.get_instance(instance_id):
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    res = arr_tags.sync(instance_id, remove_all=remove)
    if res["status"] != "ok":
        raise HTTPException(status_code=502, detail=res["error"] or "Tag sync failed (see the log)")
    return res


@router.get("/arr/{instance_id}/tags/status")
def api_arr_tags_status(instance_id: str):
    from .. import arr_tags
    return {"last": arr_tags.last_result(instance_id)}
