"""Radarr/Sonarr tags, read only, for poster mode rules (backend/poster_mode.py).

Two requests per instance: /api/v3/tag (id -> label) and /api/v3/movie
(Radarr, keyed by TMDb id) or /api/v3/series (Sonarr, keyed by TVDB id and,
when Sonarr has one, TMDb id). The v3 API is served by Radarr, Sonarr v4 and
Sonarr v5. Writes: the Simposter webhook (when asked), and, for an instance
with "Tag titles Simposter manages" ticked, Simposter's own tags
(backend/arr_tags.py). Nothing else is ever written to Radarr or Sonarr.

A successful fetch replaces the instance's rows in arr_tags; a failed one
leaves them and records the error, and callers must then treat the tags as
unknown (sync_ok() False), not as "no tags".
"""
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from . import database as db
from .config import api_user_agent, redact_secrets

logger = logging.getLogger("simposter")

TYPES = ("radarr", "sonarr")
# A library's arrInstanceId when it was unticked on every Radarr/Sonarr card
# (v1.9.156): it uses none, so no webhook and no tags. Saving keeps it as is
# instead of filling in the first enabled one.
ARR_NONE = "none"
_ID_MAP_DAYS = 30

Key = Tuple[str, str]


class ArrError(Exception):
    pass


class ArrTimeout(ArrError):
    """Radarr/Sonarr took the request but didn't answer in time."""


# How long to wait for Radarr/Sonarr to save a webhook. Before saving, they
# call the Simposter address with a test event and wait for it, so an address
# they can't reach makes the save itself slow. 30 seconds cut that short, and
# the error then named Radarr's address instead of the Simposter one.
ADD_TIMEOUT = 120

# When each app's webhook last reached Simposter (any call to /api/webhook/radarr
# or /sonarr, refused or not). Tells "the test call never arrived" apart from
# "it arrived, but Radarr was slow" after a timed-out save.
_INCOMING: Dict[str, float] = {}


def note_incoming_call(type_: str) -> None:
    _INCOMING[type_] = time.time()


def last_incoming_call(type_: str) -> float:
    return _INCOMING.get(type_, 0.0)


def _instances() -> List[Dict[str, Any]]:
    try:
        ui = db.get_ui_settings() or {}
    except Exception:
        return []
    return [i for i in (ui.get("arrInstances") or []) if isinstance(i, dict)]


def _is_4k(name: Any) -> bool:
    return bool(re.search(r"4k|uhd|2160", str(name or ""), re.I))


def library_arr_id(group: Dict[str, Any], instances: List[Dict[str, Any]]) -> str:
    """The one Radarr (movie library) or Sonarr (TV library) a library uses
    (v1.9.145): its link while that one still exists, else the first enabled
    one of that kind, else "" (none). Webhooks, tag rules and tag syncing all
    go by this, so a library never has two. A library unticked on every
    Radarr/Sonarr card (arrInstanceId "none", v1.9.156) uses none."""
    want = "sonarr" if (group or {}).get("mediaType") == "tv" else "radarr"
    insts = [i for i in instances or [] if isinstance(i, dict) and i.get("type") == want]
    link = str((group or {}).get("arrInstanceId") or "")
    if link == ARR_NONE:  # unticked everywhere (v1.9.156)
        return ""
    if link and any(str(i.get("id")) == link for i in insts):
        return link
    first = next((i for i in insts if i.get("enabled") is not False), None)
    return str(first.get("id")) if first else ""


def fitting_arr_id(group: Dict[str, Any], instances: List[Dict[str, Any]]) -> str:
    """The Radarr/Sonarr a NEW library group starts with: a 4K library takes the
    one called 4K, any other library one that isn't. A group that already
    worked with one keeps library_arr_id's pick, so an update moves nothing."""
    want = "sonarr" if (group or {}).get("mediaType") == "tv" else "radarr"
    on = [i for i in instances if i.get("type") == want and i.get("id") and i.get("enabled") is not False]
    names = " ".join([str((group or {}).get("name") or "")] + [str(m.get("libraryName") or "")
                     for m in (group or {}).get("members") or [] if isinstance(m, dict)])
    same = [i for i in on if _is_4k(i.get("name")) == _is_4k(names)]
    pick = (same or on or [None])[0]
    return str(pick.get("id")) if pick else ""


def get_instance(instance_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not instance_id:
        return None
    for i in _instances():
        if str(i.get("id")) == str(instance_id):
            return i
    return None


def _why_unreachable(base: str, e: Exception) -> str:
    """What to check, in plain words; the technical text goes to the log."""
    base = redact_secrets(base)
    logger.debug("[ARR] %s: %s", base, redact_secrets(str(e)))
    if isinstance(e, requests.Timeout):
        return f"{base} didn't answer in time"
    if isinstance(e, requests.exceptions.SSLError):
        return f"Couldn't connect to {base} securely; check its certificate, or use http://"
    if isinstance(e, requests.ConnectionError):
        return f"Couldn't connect to {base}. Is it running, and is the address right?"
    return redact_secrets(f"Couldn't reach {base}: {e}")


def _get(url: str, api_key: str, path: str, timeout: int) -> Any:
    base = str(url or "").strip().rstrip("/")
    if not base.lower().startswith(("http://", "https://")):
        raise ArrError("The address must start with http:// or https://")
    try:
        r = requests.get(f"{base}{path}", headers={"X-Api-Key": str(api_key or ""), "User-Agent": api_user_agent()},
                         timeout=timeout, allow_redirects=False)
    except requests.RequestException as e:
        raise ArrError(_why_unreachable(base, e))
    if r.status_code in (401, 403):
        raise ArrError("The API key was rejected")
    if 300 <= r.status_code < 400:
        raise ArrError("The address redirects somewhere else; use the direct address (including any URL base)")
    if r.status_code >= 400:
        raise ArrError(f"The server answered {r.status_code}")
    try:
        return r.json()
    except ValueError:
        raise ArrError("The answer wasn't JSON; check the address (including any URL base)")


def _send(method: str, url: str, api_key: str, path: str, json_body: Any = None, timeout: int = 30):
    """Like _get(), but returns (status_code, parsed JSON or None) so a 400
    validation answer can be read. Used to create the Simposter webhook, and
    (v1.9.70) to create Simposter's tags and add/remove them (POST/PUT)."""
    base = str(url or "").strip().rstrip("/")
    if not base.lower().startswith(("http://", "https://")):
        raise ArrError("The address must start with http:// or https://")
    try:
        r = requests.request(method, f"{base}{path}", json=json_body,
                             headers={"X-Api-Key": str(api_key or ""), "User-Agent": api_user_agent()},
                             timeout=timeout, allow_redirects=False) if method in ("POST", "PUT", "DELETE") else None
    except requests.exceptions.ReadTimeout as e:
        raise ArrTimeout(_why_unreachable(base, e))
    except requests.RequestException as e:
        raise ArrError(_why_unreachable(base, e))
    if r is None:
        raise ArrError(f"Unsupported method {method}")
    if r.status_code in (401, 403):
        raise ArrError("The API key was rejected")
    if 300 <= r.status_code < 400:
        raise ArrError("The address redirects somewhere else; use the direct address (including any URL base)")
    try:
        data = r.json()
    except ValueError:
        data = None
    return r.status_code, data


def is_simposter_hook(value: str, type_: str) -> bool:
    """A Simposter webhook URL for this app: /api/webhook/radarr (one for every
    library, v1.9.89) or /api/webhook/radarr/{template}/{preset} (older)."""
    from urllib.parse import urlparse
    path = urlparse(str(value or "")).path.rstrip("/")
    marker = f"/api/webhook/{type_}"
    return path.endswith(marker) or f"{marker}/" in path


def build_webhook_url(type: str, simposter_url: str, template_id: Optional[str], preset_id: Optional[str], secret: str,
                      group_id: Optional[str] = None) -> str:
    """The Simposter webhook URL Radarr/Sonarr should call. Without a preset each
    title is drawn with its library's design preset. Since v1.9.140 Simposter
    makes one per library group (group_id); older URLs without one still work."""
    from urllib.parse import quote, urlencode
    base = str(simposter_url or "").strip().rstrip("/")
    url = f"{base}/api/webhook/{type}"
    if preset_id:
        url += f"/{quote(str(template_id or 'uniformlogo'), safe='')}/{quote(str(preset_id), safe='')}"
    params = []
    if type == "sonarr":
        params.append(("include_seasons", "true"))
    if group_id:
        params.append(("group_id", str(group_id)))
    if secret:
        params.append(("secret", secret))
    return f"{url}?{urlencode(params)}" if params else url


def _field(entry: Dict[str, Any], name: str):
    for f in entry.get("fields") or []:
        if isinstance(f, dict) and f.get("name") == name:
            return f
    return None


def _find_webhook(url, key, type_: str) -> Optional[Dict[str, Any]]:
    """The Webhook connection in this Radarr/Sonarr that points at Simposter, if any."""
    existing = _get(url, key, "/api/v3/notification", 15)
    for n in existing if isinstance(existing, list) else []:
        if not isinstance(n, dict) or n.get("implementation") != "Webhook":
            continue
        f = _field(n, "url")
        if f and is_simposter_hook(str(f.get("value") or ""), type_):
            return n
    return None


def webhook_status(instance: Dict[str, Any]) -> Dict[str, Any]:
    """Read only: is a Simposter webhook already in this Radarr/Sonarr?
    Returns {status: exists|missing|error, name, on_import, error}."""
    type_ = str(instance.get("type") or "")
    try:
        n = _find_webhook(instance.get("url"), instance.get("apiKey"), type_)
    except ArrError as e:
        return {"status": "error", "name": "", "on_import": False, "error": str(e)}
    if not n:
        # A Simposter webhook with the other app's address (a Sonarr one pasted
        # into Radarr, or the reverse): its events can't be used (v1.9.64).
        other = "radarr" if type_ == "sonarr" else "sonarr"
        try:
            w = _find_webhook(instance.get("url"), instance.get("apiKey"), other)
        except ArrError:
            w = None
        if w:
            return {"status": "wrong_app", "name": str(w.get("name") or ""), "on_import": False, "error": ""}
        return {"status": "missing", "name": "", "on_import": False, "error": ""}
    return {"status": "exists", "name": str(n.get("name") or ""),
            "on_import": bool(n.get("onDownload")), "error": ""}


def create_webhook(instance: Dict[str, Any], webhook_url: str, name: str = "Simposter",
                   allow_more: bool = False) -> Dict[str, Any]:
    """Add a "Simposter" webhook (on import and upgrade) to one Radarr/Sonarr.
    Leaves things alone when a Simposter webhook is already there. Radarr/
    Sonarr test the URL before saving, so an address they can't reach comes
    back as an error naming it."""
    from urllib.parse import urlparse
    type_ = str(instance.get("type") or "")
    app = type_.capitalize() or "Radarr"
    url, key = instance.get("url"), instance.get("apiKey")
    out = {"status": "error", "name": "", "error": ""}
    try:
        found = None if allow_more else _find_webhook(url, key, type_)
        if found:
            return {"status": "exists", "name": str(found.get("name") or ""), "error": ""}
        schema = _get(url, key, "/api/v3/notification/schema", 15)
        entry = next((s for s in schema if isinstance(s, dict) and s.get("implementation") == "Webhook"), None)             if isinstance(schema, list) else None
        if not entry:
            out["error"] = f"{app} didn't offer a Webhook connection type"
            return out
        entry["name"] = name or "Simposter"
        for k in list(entry.keys()):
            if k.startswith("on") and isinstance(entry[k], bool):
                entry[k] = False
        entry["onDownload"] = True
        entry["onUpgrade"] = True
        uf = _field(entry, "url")
        if uf is None:
            entry.setdefault("fields", []).append({"name": "url", "value": webhook_url})
        else:
            uf["value"] = webhook_url
        mf = _field(entry, "method")
        if mf is not None:
            mf["value"] = 1  # POST
        started = time.time()
        try:
            status, data = _send("POST", url, key, "/api/v3/notification", entry, timeout=ADD_TIMEOUT)
        except ArrTimeout:
            return _after_add_timeout(instance, webhook_url, name or "Simposter", started)
    except ArrError as e:
        out["error"] = str(e)
        logger.warning("[ARR] Couldn't add the Simposter webhook to %s: %s", instance.get("name") or app, out["error"])
        return out
    if status >= 400:
        msg = ""
        if isinstance(data, list) and data and isinstance(data[0], dict):
            msg = "; ".join(str(d.get("errorMessage") or "") for d in data if isinstance(d, dict) and d.get("errorMessage"))
        elif isinstance(data, dict):
            msg = str(data.get("message") or "")
        p = urlparse(webhook_url)
        out["error"] = redact_secrets(f"{app} couldn't reach Simposter at {p.scheme}://{p.netloc}: {msg or f'answer {status}'}")
        low = msg.lower()
        if "401" in low or "unauthorized" in low:
            out["error"] += (". Simposter refused the test call: the webhook secret doesn't match "
                             "Settings → New titles → Webhook secret")
        elif any(w in low for w in ("refused", "timed out", "timeout", "no such host", "name or service",
                                    "resolve", "unreachable", "no route")):
            out["error"] += (f". Check that {app} can open {p.scheme}://{p.netloc}, for example with curl from "
                             f"inside the {app} container. A VPN container or a separate Docker network can block it. "
                             f"Use an address {app} itself can reach, not localhost or a sign-in page")
        logger.warning("[ARR] Couldn't add the Simposter webhook to %s (HTTP %s): %s",
                       instance.get("name") or app, status, out["error"])
        return out
    logger.info("[ARR] Created the Simposter webhook in %s (%s)", instance.get("name") or app, url)
    return {"status": "created", "name": name or "Simposter", "error": ""}


def _after_add_timeout(instance: Dict[str, Any], webhook_url: str, name: str, started: float) -> Dict[str, Any]:
    """Radarr/Sonarr didn't answer the save in time. It may still have saved the
    webhook, so look first; otherwise say whether its test call ever reached
    Simposter, which is what usually makes the save hang."""
    from urllib.parse import urlparse
    type_ = str(instance.get("type") or "")
    app = type_.capitalize() or "Radarr"
    label = instance.get("name") or app
    try:
        existing = _get(instance.get("url"), instance.get("apiKey"), "/api/v3/notification", 15)
    except ArrError:
        existing = None
    for n in existing if isinstance(existing, list) else []:
        f = _field(n, "url") if isinstance(n, dict) and n.get("implementation") == "Webhook" else None
        if f and str(f.get("value") or "") == webhook_url:
            logger.info("[ARR] %s answered slowly, but saved the Simposter webhook", label)
            return {"status": "created", "name": str(n.get("name") or name), "error": ""}
    p = urlparse(webhook_url)
    where = f"{p.scheme}://{p.netloc}"
    if last_incoming_call(type_) >= started:
        err = (f"{app} didn't finish saving the webhook within {ADD_TIMEOUT} seconds, though its test call "
               f"reached Simposter. Try again, and if it keeps happening, look in {app}'s log (System → Logs)")
    else:
        err = (f"{app} didn't answer within {ADD_TIMEOUT} seconds. Before it saves a webhook, {app} calls Simposter "
               f"at {where} to test it, and that call never arrived. Check that {app} can open {where}, for example "
               f"with curl from inside the {app} container. A VPN container or a separate Docker network can block it. "
               f"Then use an address {app} itself can reach")
    err = redact_secrets(err)
    logger.warning("[ARR] Couldn't add the Simposter webhook to %s: %s", label, err)
    return {"status": "error", "name": "", "error": err}


def _parse_hook(type_: str, value: str) -> Dict[str, Any]:
    """template, preset and group from a Simposter webhook URL (secret left out)."""
    from urllib.parse import urlparse, parse_qs, unquote
    p = urlparse(str(value or ""))
    parts = p.path.split(f"/api/webhook/{type_}/", 1)
    tail = parts[1].split("/") if len(parts) == 2 else []
    q = parse_qs(p.query)
    return {
        "template_id": unquote(tail[0]) if len(tail) > 0 else "",
        "preset_id": unquote(tail[1]) if len(tail) > 1 else "",
        "group_id": (q.get("group_id") or [""])[0],
        "group": (q.get("group") or [""])[0],
        "library_id": (q.get("library_id") or [""])[0],
        # Up to /api/webhook, so a Simposter behind a reverse-proxy path keeps it (v1.9.143).
        "address": (f"{p.scheme}://{p.netloc}" + (p.path.split("/api/webhook/", 1)[0] if "/api/webhook/" in p.path else "")).rstrip("/") if p.netloc else "",
    }


def list_webhooks(instance: Dict[str, Any], names: Optional[set] = None) -> Dict[str, Any]:
    """Every Simposter webhook in this Radarr/Sonarr (v1.9.82), read only:
    {webhooks: [{id, name, on_import, template_id, preset_id, group_id, group, library_id, address}], error}.
    names, when given, is filled with the name (lower case) of every connection there, of any kind."""
    type_ = str(instance.get("type") or "")
    try:
        existing = _get(instance.get("url"), instance.get("apiKey"), "/api/v3/notification", 15)
    except ArrError as e:
        return {"webhooks": [], "error": str(e)}
    if names is not None and isinstance(existing, list):
        names.update(str(n.get("name") or "").strip().lower() for n in existing if isinstance(n, dict))
    out = []
    for n in existing if isinstance(existing, list) else []:
        if not isinstance(n, dict) or n.get("implementation") != "Webhook":
            continue
        value = str((_field(n, "url") or {}).get("value") or "")
        if not is_simposter_hook(value, type_):
            continue
        out.append({"id": n.get("id"), "name": str(n.get("name") or ""), "on_import": bool(n.get("onDownload")),
                    **_parse_hook(type_, value)})
    return {"webhooks": out, "error": ""}


def _url_secret(value: str) -> str:
    from urllib.parse import urlparse, parse_qs
    return (parse_qs(urlparse(str(value or "")).query).get("secret") or [""])[0]


def _with_secret(value: str, secret: str) -> str:
    """The webhook URL with its secret replaced (or dropped when secret is empty);
    the other query parameters keep their order."""
    from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
    p = urlparse(str(value or ""))
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k != "secret"]
    if secret:
        q.append(("secret", secret))
    return urlunparse(p._replace(query=urlencode(q)))


def _stale_hooks(instance: Dict[str, Any], secret: str):
    """(raw Simposter webhook entries whose URL secret isn't `secret`, error)."""
    type_ = str(instance.get("type") or "")
    try:
        existing = _get(instance.get("url"), instance.get("apiKey"), "/api/v3/notification", 15)
    except ArrError as e:
        return [], str(e)
    out = []
    for n in existing if isinstance(existing, list) else []:
        if not isinstance(n, dict) or n.get("implementation") != "Webhook":
            continue
        value = str((_field(n, "url") or {}).get("value") or "")
        if is_simposter_hook(value, type_) and _url_secret(value) != str(secret or ""):
            out.append(n)
    return out, ""


def secret_status(instance: Dict[str, Any], secret: str) -> Dict[str, Any]:
    """How many Simposter webhooks in this Radarr/Sonarr don't carry the current
    secret (v1.9.84). Never returns the secret."""
    hooks, err = _stale_hooks(instance, secret)
    return {"stale": len(hooks), "names": [str(n.get("name") or "") for n in hooks], "error": err}


def update_webhook_secrets(instance: Dict[str, Any], secret: str) -> Dict[str, Any]:
    """Put the current secret into every Simposter webhook of this Radarr/Sonarr
    that has another one (or none). Only the URL's secret changes."""
    hooks, err = _stale_hooks(instance, secret)
    if err:
        return {"updated": 0, "failed": 0, "error": err}
    updated = failed = 0
    last = ""
    for n in hooks:
        body = dict(n)
        fields = []
        for f in n.get("fields") or []:
            f = dict(f)
            if f.get("name") == "url":
                f["value"] = _with_secret(str(f.get("value") or ""), secret)
            fields.append(f)
        body["fields"] = fields
        try:
            status, data = _send("PUT", instance.get("url"), instance.get("apiKey"),
                                 f"/api/v3/notification/{int(n.get('id'))}", body)
        except (ArrError, TypeError, ValueError) as e:
            failed += 1
            last = str(e)
            continue
        if 200 <= status < 300:
            updated += 1
        else:
            failed += 1
            last = f"{instance.get('name') or 'Radarr/Sonarr'} answered {status}"
    return {"updated": updated, "failed": failed, "error": last}


def _with_address(value: str, base: str, type_: str) -> str:
    """The webhook URL with everything before /api/webhook/ replaced by base
    (the Simposter address, with any reverse-proxy path)."""
    marker = "/api/webhook/"
    value = str(value or "")
    if marker not in value:
        return value
    return str(base or "").rstrip("/") + marker + value.split(marker, 1)[1]


def update_webhook_address(instance: Dict[str, Any], ids: List[Any], base: str) -> Dict[str, Any]:
    """Point these Simposter webhooks at another Simposter address (v1.9.148).
    Only the part before /api/webhook/ changes; library, secret and events stay."""
    type_ = str(instance.get("type") or "")
    want = {str(i) for i in ids}
    try:
        existing = _get(instance.get("url"), instance.get("apiKey"), "/api/v3/notification", 15)
    except ArrError as e:
        return {"updated": [], "error": str(e)}
    updated, last = [], ""
    for n in existing if isinstance(existing, list) else []:
        if not isinstance(n, dict) or str(n.get("id")) not in want or n.get("implementation") != "Webhook":
            continue
        value = str((_field(n, "url") or {}).get("value") or "")
        if not is_simposter_hook(value, type_):
            continue
        body = dict(n)
        body["fields"] = [dict(f, value=_with_address(str(f.get("value") or ""), base, type_)) if f.get("name") == "url" else dict(f)
                          for f in n.get("fields") or []]
        try:
            status, _ = _send("PUT", instance.get("url"), instance.get("apiKey"), f"/api/v3/notification/{int(n.get('id'))}", body)
        except (ArrError, TypeError, ValueError) as e:
            last = str(e)
            continue
        if 200 <= status < 300:
            updated.append(str(n.get("name") or ""))
        else:
            last = f"{instance.get('name') or 'Radarr/Sonarr'} answered {status}"
    return {"updated": updated, "error": last}


def add_library_webhook(instance: Dict[str, Any], webhook_url: str, name: str, group_id: str,
                        only_library: bool = False) -> Dict[str, Any]:
    """A Simposter webhook for one library group (v1.9.82). Several can sit in one
    Radarr/Sonarr (one per library); one already pointing at this group is left
    as it is. only_library: nothing to tell apart, so it's called plain
    "Simposter" (v2.3.0-beta.12), unless a connection there has that name:
    Radarr and Sonarr want each name once."""
    type_ = str(instance.get("type") or "")
    names: set = set()
    listed = list_webhooks(instance, names)
    if listed["error"]:
        logger.warning("[ARR] Couldn't read the webhooks of %s before adding one: %s",
                       instance.get("name") or type_, listed["error"])
        return {"status": "error", "name": "", "error": listed["error"]}
    if group_id:
        same = next((w for w in listed["webhooks"] if w["group_id"] == str(group_id)), None)
    else:  # v1.9.89-v1.9.139: the one webhook for every library (none are made since v1.9.140)
        same = next((w for w in listed["webhooks"] if not (w["group_id"] or w["group"] or w["library_id"])
                     and not w["preset_id"]), None)
    if same:
        return {"status": "exists", "name": same["name"], "error": ""}
    if only_library and "simposter" not in names:
        name = "Simposter"
    return create_webhook(instance, webhook_url, name=name, allow_more=True)


def delete_webhook(instance: Dict[str, Any], notification_id: int) -> Dict[str, Any]:
    """Remove one connection, only when it is a Simposter webhook (v1.9.82)."""
    listed = list_webhooks(instance)
    if listed["error"]:
        return {"status": "error", "error": listed["error"]}
    if not any(str(w["id"]) == str(notification_id) for w in listed["webhooks"]):
        return {"status": "error", "error": "That connection isn't a Simposter webhook"}
    try:
        status, data = _send("DELETE", instance.get("url"), instance.get("apiKey"),
                             f"/api/v3/notification/{int(notification_id)}")
    except ArrError as e:
        return {"status": "error", "error": str(e)}
    if status >= 400:
        return {"status": "error", "error": f"{str(instance.get('type') or '').capitalize()} answered {status}"}
    logger.info("[ARR] Removed Simposter webhook %s from %s", notification_id, instance.get("name") or instance.get("type"))
    return {"status": "removed", "error": ""}


def test_connection(type: str, url: str, api_key: str) -> Dict[str, Any]:
    out = {"ok": False, "app": "", "version": "", "error": ""}
    if type not in TYPES:
        out["error"] = "Unknown type"
        return out
    try:
        data = _get(url, api_key, "/api/v3/system/status", 10)
    except ArrError as e:
        out["error"] = str(e)
        return out
    if not isinstance(data, dict):
        out["error"] = "Unexpected answer from the server"
        return out
    out["app"], out["version"] = str(data.get("appName") or ""), str(data.get("version") or "")
    if out["app"].lower() != type:
        out["error"] = f"This address is {out['app'] or 'another app'}, not {type.capitalize()}"
        return out
    out["ok"] = True
    return out


def fetch_tags(instance: Dict[str, Any]) -> Dict[Key, List[str]]:
    """{(id_type, id): [tag labels]} for every tagged title. Raises ArrError."""
    kind = instance.get("type")
    if kind not in TYPES:
        raise ArrError("Unknown type")
    url, key = instance.get("url"), instance.get("apiKey")
    tags = _get(url, key, "/api/v3/tag", 30)
    items = _get(url, key, "/api/v3/movie" if kind == "radarr" else "/api/v3/series", 30)
    if not isinstance(tags, list) or not isinstance(items, list):
        raise ArrError("Unexpected answer from the server")
    labels = {t.get("id"): str(t.get("label") or "").strip() for t in tags if isinstance(t, dict)}
    out: Dict[Key, List[str]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        names = [labels[t] for t in (it.get("tags") or []) if labels.get(t)]
        if not names:
            continue
        ids = [("tmdb", it.get("tmdbId"))] if kind == "radarr" else [("tvdb", it.get("tvdbId")), ("tmdb", it.get("tmdbId"))]
        for id_type, value in ids:
            try:
                n = int(value or 0)
            except (TypeError, ValueError):
                n = 0
            if n > 0:
                out[(id_type, str(n))] = names
    return out


def _sync_row(instance_id: str):
    with db.get_db() as conn:
        return conn.execute("SELECT * FROM arr_tag_sync WHERE instance_id = ?", (str(instance_id),)).fetchone()


def sync_ok(instance_id: Optional[str]) -> bool:
    """True when the stored tags come from a successful sync and the last attempt didn't fail."""
    if not instance_id:
        return False
    row = _sync_row(instance_id)
    return bool(row and row["synced_at"] and not row["error"])


def last_error(instance_id: str) -> str:
    row = _sync_row(instance_id)
    return (row["error"] or "") if row else ""


def refresh(instance_id: Optional[str], max_age_seconds: int = 60) -> bool:
    """Fetch the instance's tags unless they were fetched within max_age_seconds.
    Returns whether the stored tags can be trusted. Never raises."""
    try:
        inst = get_instance(instance_id)
        if not inst or inst.get("enabled") is False:
            return False
        iid = str(inst["id"])
        row = _sync_row(iid)
        now = time.time()
        if row and row["attempted_at"] and now - float(row["attempted_at"]) < max_age_seconds:
            return bool(row["synced_at"] and not row["error"])
        try:
            tags = fetch_tags(inst)
        except Exception as e:  # ArrError, or an answer in a shape fetch_tags() didn't expect
            msg = redact_secrets(str(e))
            with db.get_db() as conn:
                conn.execute(
                    "INSERT INTO arr_tag_sync (instance_id, synced_at, attempted_at, error) VALUES (?, NULL, ?, ?) "
                    "ON CONFLICT(instance_id) DO UPDATE SET attempted_at = excluded.attempted_at, error = excluded.error",
                    (iid, now, msg))
            logger.warning("[ARR] Couldn't read tags from %s (%s): %s. Poster modes set by its tags are kept as they are.",
                           inst.get("name") or iid, inst.get("type"), msg)
            return False
        with db.get_db() as conn:
            conn.execute("DELETE FROM arr_tags WHERE instance_id = ?", (iid,))
            conn.executemany("INSERT INTO arr_tags (instance_id, id_type, item_id, tags_json) VALUES (?,?,?,?)",
                             [(iid, k[0], k[1], json.dumps(v)) for k, v in tags.items()])
            conn.execute(
                "INSERT INTO arr_tag_sync (instance_id, synced_at, attempted_at, error) VALUES (?, ?, ?, '') "
                "ON CONFLICT(instance_id) DO UPDATE SET synced_at = excluded.synced_at, "
                "attempted_at = excluded.attempted_at, error = ''", (iid, now, now))
        logger.debug("[ARR] %s: %d tagged title id(s)", inst.get("name") or iid, len(tags))
        return True
    except Exception as e:
        logger.warning("[ARR] Tag refresh failed for %s: %s", instance_id, redact_secrets(str(e)))
        return False


def tags_for(instance_id: Optional[str]) -> Dict[Key, List[str]]:
    if not instance_id:
        return {}
    out: Dict[Key, List[str]] = {}
    with db.get_db() as conn:
        for r in conn.execute("SELECT id_type, item_id, tags_json FROM arr_tags WHERE instance_id = ?",
                              (str(instance_id),)).fetchall():
            try:
                v = json.loads(r["tags_json"] or "[]")
            except ValueError:
                v = []
            out[(r["id_type"], r["item_id"])] = [str(t) for t in v] if isinstance(v, list) else []
    return out


def tags_of(instance_id: Optional[str], key: Key) -> Optional[List[str]]:
    """One title's tags; None when the instance has no row for it."""
    if not instance_id:
        return None
    with db.get_db() as conn:
        r = conn.execute("SELECT tags_json FROM arr_tags WHERE instance_id = ? AND id_type = ? AND item_id = ?",
                         (str(instance_id), key[0], str(key[1]))).fetchone()
    if r is None:
        return None
    try:
        v = json.loads(r["tags_json"] or "[]")
    except ValueError:
        return []
    return [str(t) for t in v] if isinstance(v, list) else []


def known_tags(instance_id: Optional[str]) -> List[str]:
    from .arr_tags import is_ours  # Simposter's own tags make no sense as rules
    seen = {t for tags in tags_for(instance_id).values() for t in tags if t and not is_ours(t)}
    return sorted(seen, key=str.lower)


def tvdb_for_tmdb(tmdb_id) -> Optional[str]:
    """A show's TVDB id from its TMDb id (TMDb external ids), remembered for
    30 days including "none". A failed lookup is not remembered."""
    key = str(tmdb_id or "").strip()
    if not key:
        return None
    now = time.time()
    with db.get_db() as conn:
        row = conn.execute("SELECT tvdb_id, checked_at FROM arr_id_map WHERE tmdb_id = ?", (key,)).fetchone()
    if row and now - float(row["checked_at"] or 0) < _ID_MAP_DAYS * 86400:
        return row["tvdb_id"] or None
    try:
        from . import tmdb_client
        ext = tmdb_client.get_tv_external_ids(int(key)) or {}
    except Exception as e:
        logger.debug("[ARR] TVDB id lookup for TMDb %s failed: %s", key, redact_secrets(str(e)))
        return None
    tvdb = str(ext.get("tvdb_id")) if ext.get("tvdb_id") else None
    with db.get_db() as conn:
        conn.execute("INSERT INTO arr_id_map (tmdb_id, tvdb_id, checked_at) VALUES (?,?,?) "
                     "ON CONFLICT(tmdb_id) DO UPDATE SET tvdb_id = excluded.tvdb_id, checked_at = excluded.checked_at",
                     (key, tvdb, now))
    return tvdb


def delete_instance_data(instance_id: str) -> None:
    with db.get_db() as conn:
        conn.execute("DELETE FROM arr_tags WHERE instance_id = ?", (str(instance_id),))
        conn.execute("DELETE FROM arr_tag_sync WHERE instance_id = ?", (str(instance_id),))
