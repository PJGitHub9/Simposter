"""Radarr/Sonarr connections: test one, list an instance's tags, and add or
remove Simposter's own webhooks in it (v1.9.82).

Otherwise read only (see backend/arr_client.py). The connections themselves are saved
with the rest of the settings (UISettings.arrInstances).
"""
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import arr_client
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
    template_id: str = "uniformlogo"
    preset_id: str = ""  # v1.9.89: empty = the one webhook, drawn with each library's preset


@router.get("/arr/{instance_id}/webhook")
def api_arr_webhook_status(instance_id: str):
    """Read only: does this Radarr/Sonarr already have a Simposter webhook?"""
    instance = arr_client.get_instance(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    return arr_client.webhook_status(instance)


@router.post("/arr/{instance_id}/webhook")
def api_arr_webhook(instance_id: str, req: ArrWebhookRequest):
    """Create the Simposter webhook inside a saved Radarr/Sonarr instance
    (setup wizard). The instance's stored key is used."""
    from .. import database as db
    instance = arr_client.get_instance(instance_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Unknown Radarr/Sonarr instance (save it first)")
    if not str(req.simposter_url or "").strip().lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="The Simposter address must start with http:// or https://")
    secret = _current_secret()
    url = arr_client.build_webhook_url(instance.get("type"), req.simposter_url, req.template_id, req.preset_id, secret)
    result = arr_client.create_webhook(instance, url)
    # The page never sees the webhook secret (it's masked in Settings).
    from ..config import redact_secrets
    return {**result, "url": redact_secrets(url)}


class ArrLibraryWebhookRequest(BaseModel):
    simposter_url: str
    # v1.9.89: both optional. No group: the one webhook for every library of
    # this Radarr/Sonarr; no preset: each library's design preset draws it.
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
    (Settings -> Media Servers, v1.9.82). One per library; the stored key is used."""
    from .. import database as db
    instance = _saved_instance(instance_id)
    if not str(req.simposter_url or "").strip().lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="The Simposter address must start with http:// or https://")
    ui = db.get_ui_settings() or {}
    want = "movie" if instance.get("type") == "radarr" else "tv"
    secret = _current_secret()
    if not req.group_id:
        url = arr_client.build_webhook_url(instance.get("type"), req.simposter_url, req.template_id, req.preset_id, secret)
        return arr_client.add_library_webhook(instance, url, "Simposter", "")
    group = next((g for g in ui.get("libraryGroups") or [] if str(g.get("id")) == str(req.group_id)), None)
    if not group:
        raise HTTPException(status_code=404, detail="Unknown library (save Settings first)")
    if group.get("mediaType") != want:
        raise HTTPException(status_code=400, detail=f"{instance.get('type', '').capitalize()} sends {'movies' if want == 'movie' else 'shows'}; pick a {'movie' if want == 'movie' else 'TV'} library")
    url = arr_client.build_webhook_url(instance.get("type"), req.simposter_url, req.template_id, req.preset_id,
                                       secret, group_id=str(req.group_id))
    name = f"Simposter ({group.get('name') or req.group_id})"[:100]
    return arr_client.add_library_webhook(instance, url, name, str(req.group_id))


@router.delete("/arr/{instance_id}/webhooks/{notification_id}")
def api_arr_delete_webhook(instance_id: str, notification_id: int):
    """Remove one Simposter webhook from this Radarr/Sonarr (v1.9.82). Other
    connections are never touched."""
    return arr_client.delete_webhook(_saved_instance(instance_id), notification_id)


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
