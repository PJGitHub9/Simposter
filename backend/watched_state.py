"""Who has watched an episode, for the spoiler blur on title cards (v2.1.0-beta.3).

A title card is one image that everyone on the server sees, so "watched"
follows one person: the user named in the rule ("Watched by" is / isn't
<name>). Names are matched without case, so one rule works on every server
of a library where that person has the same name.

  server         users                                   watched episodes
  -------------  --------------------------------------  -------------------------------------------
  Plex           /accounts (the server's own accounts)   the owner: viewCount in the show's /allLeaves;
                                                         anyone else: their play history
                                                         (/status/sessions/history/all?accountID=)
  Jellyfin/Emby  /Users                                  /Users/{id}/Items?ParentId=<show>&IsPlayed=true
  Silo           /profiles (this key's account);         the season's episode list read as that profile
                 other accounts' profiles                (user_data.played); other accounts: each
                 (/admin/users/{id}/profiles)            episode's detail as that profile

Results are kept for 10 minutes per show and user (forget() clears them when
a webhook says someone watched something). Every failure means "unknown":
a layer that needs it isn't drawn and the render log says why.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .config import logger

_TTL = 600
_cache: Dict[Tuple[str, str, str], Tuple[float, Set[str]]] = {}
_users_cache: Dict[str, Tuple[float, List[Dict[str, str]]]] = {}
_lock = threading.Lock()
_PLEX_HISTORY_MAX = 20000


def _norm(name: Any) -> str:
    return str(name or "").strip().casefold()


def rule_names(value: Any) -> List[str]:
    """The names in a "Watched by" rule's value (v2.1.0-beta.11): one person
    can have a name per server, written as a list or "EnglandPJ, PJ97"."""
    items = value if isinstance(value, (list, tuple)) else [value]
    out: List[str] = []
    for item in items:
        for part in str(item or "").split(","):
            part = part.strip()
            if part and _norm(part) not in {_norm(o) for o in out}:
                out.append(part)
    return out


class NoSuchUser(ValueError):
    """The name isn't a user on this server (another server may have it)."""


def forget(server_id: Optional[str] = None) -> None:
    with _lock:
        for k in [k for k in _cache if server_id is None or k[0] == server_id]:
            _cache.pop(k, None)


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------

def _client(server_id: str):
    from .media_server import registry
    return registry.get_client(server_id)


def _kind(server_id: str) -> str:
    from .media_server.silo_client import SiloClient
    from .media_server.jellyfin_client import JellyfinClient
    if str(server_id).startswith("plex"):
        return "plex"
    client = _client(server_id)
    if isinstance(client, SiloClient):
        return "silo"
    if isinstance(client, JellyfinClient):
        return "jellyfin"
    return ""


def _plex_get(path: str, params: Optional[Dict[str, Any]] = None, json_: bool = True):
    from .config import settings, plex_session, plex_headers
    if not settings.PLEX_URL:
        raise ValueError("Plex isn't set up")
    headers = {**plex_headers(), **({"Accept": "application/json"} if json_ else {})}
    r = plex_session.get(f"{settings.PLEX_URL}{path}", headers=headers, params=params or {}, timeout=20)
    r.raise_for_status()
    return r.json() if json_ else r


def _plex_users() -> List[Dict[str, str]]:
    data = _plex_get("/accounts")
    out = []
    for a in (data.get("MediaContainer") or {}).get("Account") or []:
        aid, name = str(a.get("id") or ""), str(a.get("name") or "").strip()
        if aid and aid != "0" and name:
            out.append({"id": aid, "name": name})
    return out


def _jellyfin_users(client) -> List[Dict[str, str]]:
    import requests
    r = requests.get(f"{client.url}/Users", headers=client._headers(), timeout=15)
    r.raise_for_status()
    return [{"id": str(u["Id"]), "name": str(u.get("Name") or "").strip()} for u in r.json() or [] if u.get("Id")]


def _silo_users(client) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    own = set()
    for p in (client._get("/profiles") or {}).get("items") or []:
        if p.get("id") and p.get("name"):
            own.add(str(p["id"]))
            out.append({"id": str(p["id"]), "name": str(p["name"]).strip(), "own": "1",
                        "pin": "1" if p.get("has_pin") else ""})
    try:
        users = (client._get("/admin/users", params={"limit": 200}) or {}).get("items") or []
    except Exception as e:
        logger.debug("[WATCHED] Silo accounts on %s: %s", client.server_id, e)
        users = []
    for u in users:
        uid = str(u.get("id") or "")
        if not uid:
            continue
        try:
            profiles = (client._get(f"/admin/users/{uid}/profiles") or {}).get("items") or []
        except Exception:
            continue
        for p in profiles:
            pid = str(p.get("id") or "")
            if pid and pid not in own and p.get("name"):
                out.append({"id": pid, "name": str(p["name"]).strip(), "user_id": uid})
    return out


def list_users(server_id: str, refresh: bool = False) -> List[Dict[str, str]]:
    """[{id, name}] of the people on a server (10 minute cache). Raises when
    the server can't be asked."""
    now = time.time()
    with _lock:
        hit = _users_cache.get(server_id)
        if hit and not refresh and now - hit[0] < _TTL:
            return hit[1]
    kind = _kind(server_id)
    if kind == "plex":
        users = _plex_users()
    elif kind == "jellyfin":
        users = _jellyfin_users(_client(server_id))
    elif kind == "silo":
        users = _silo_users(_client(server_id))
    else:
        raise ValueError("this server isn't set up")
    with _lock:
        _users_cache[server_id] = (now, users)
    return users


def find_user(server_id: str, name: str) -> Optional[Dict[str, str]]:
    want = _norm(name)
    return next((u for u in list_users(server_id) if _norm(u["name"]) == want), None)


# --------------------------------------------------------------------------
# Watched episodes
# --------------------------------------------------------------------------

def _plex_watched(user: Dict[str, str], show_key: str) -> Set[str]:
    owned: Set[str] = set()
    if user["id"] == "1":  # the server owner: Simposter's own token's watched marks
        data = _plex_get(f"/library/metadata/{show_key}/allLeaves")
        owned = {str(m["ratingKey"]) for m in (data.get("MediaContainer") or {}).get("Metadata") or []
                 if m.get("ratingKey") and int(m.get("viewCount") or 0) > 0}
    # Their play history too (one listing per user, kept 10 minutes). For the
    # owner it adds plays the token's marks may not show (v2.1.0-beta.11: a
    # Plex token from another account sees that account's marks, not the owner's).
    if user["id"] != "1":
        return _plex_history(user, show_key)
    try:
        return owned | _plex_history(user, show_key)
    except Exception as e:  # the owner's marks still answer
        logger.debug("[WATCHED] Plex play history for the owner: %s", e)
        return owned


def _plex_history(user: Dict[str, str], show_key: str) -> Set[str]:
    hkey = ("plex-1", "history", user["id"])
    now = time.time()
    with _lock:
        hit = _cache.get(hkey)
    if hit and now - hit[0] < _TTL:
        seen = hit[1]
    else:
        seen = set()
        start, size = 0, 1000
        while start < _PLEX_HISTORY_MAX:
            data = _plex_get("/status/sessions/history/all",
                             {"accountID": user["id"], "X-Plex-Container-Start": start, "X-Plex-Container-Size": size})
            mc = data.get("MediaContainer") or {}
            rows = mc.get("Metadata") or []
            for m in rows:
                if m.get("type") == "episode" and m.get("ratingKey"):
                    seen.add(f"{m.get('grandparentKey', '').rsplit('/', 1)[-1]}:{m['ratingKey']}")
            if len(rows) < size:
                break
            start += size
        with _lock:
            _cache[hkey] = (now, seen)
    return {k.split(":", 1)[1] for k in seen if k.split(":", 1)[0] == str(show_key)}


def _jellyfin_watched(client, user: Dict[str, str], show_key: str) -> Set[str]:
    import requests
    params = {"ParentId": show_key, "IncludeItemTypes": "Episode", "Recursive": "true", "IsPlayed": "true", "Fields": ""}
    r = requests.get(f"{client.url}/Users/{user['id']}/Items", headers=client._headers(), params=params, timeout=30)
    r.raise_for_status()
    return {str(i["Id"]) for i in r.json().get("Items", []) if i.get("Id")}


def _silo_watched(client, user: Dict[str, str], show_key: str) -> Set[str]:
    from .media_server.silo_client import split_key, qualify, _url_id
    content_id, lib = split_key(show_key)
    out: Set[str] = set()
    if user.get("own"):
        if user.get("pin") and str(user["id"]) != str(client._profile() or ""):
            raise ValueError(f"the Silo profile {user['name']} has a PIN, so Simposter can't read what it watched")
        headers = client._headers()
        headers["X-Profile-Id"] = user["id"]
        if user.get("pin"):
            headers["X-Profile-Token"] = client._profile_token(user["id"])
        for season in client._seasons(show_key):
            r = client._request("GET", f"{client.url}/api/v2/catalog/series/{_url_id(content_id)}/seasons/"
                                       f"{int(season['index'])}/episodes", headers=headers, timeout=(10, 30))
            r.raise_for_status()
            for ep in (r.json() or {}).get("items") or []:
                if ((ep.get("user_data") or {}).get("played")) and ep.get("content_id"):
                    eid = str(ep["content_id"])
                    out.add(qualify(eid, lib) if lib else eid)
        return out
    # Another account's profile: each episode's detail as that profile.
    from . import title_cards as tc
    for ep in tc.episodes(client.server_id, show_key):
        eid, _l = split_key(str(ep["key"]))
        detail = client._get(f"/admin/users/{user['user_id']}/profiles/{user['id']}/catalog/items/{_url_id(eid)}") or {}
        if (detail.get("user_state") or {}).get("played"):
            out.add(str(ep["key"]))
    return out


def watched_episodes(server_id: str, user_name: str, show_key: str) -> Set[str]:
    """Episode keys of `show_key` that `user_name` has watched on this
    server. Raises (with a plain reason) when it can't be told."""
    key = (str(server_id), _norm(user_name), str(show_key))
    now = time.time()
    with _lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    user = find_user(server_id, user_name)
    if not user:
        raise NoSuchUser(f"no user called {user_name} on this server")
    kind = _kind(server_id)
    if kind == "plex":
        seen = _plex_watched(user, show_key)
    elif kind == "jellyfin":
        seen = _jellyfin_watched(_client(server_id), user, show_key)
    elif kind == "silo":
        seen = _silo_watched(_client(server_id), user, show_key)
    else:
        raise ValueError("this server isn't set up")
    with _lock:
        _cache[key] = (now, seen)
    return seen


def fill(ctx: Dict[str, Any], names: List[str], notes: Dict[str, str]) -> None:
    """ctx["watched_by"]: which of `names` have watched this title card's
    episode. Left unset (so a rule on it fails and its layer isn't drawn)
    when it can't be told."""
    if ctx.get("watched_by") not in (None, ""):
        return
    episode = ctx.get("episode_rating_key")
    show = ctx.get("show_rating_key")
    target = ctx.get("media_server")
    server = target[0] if isinstance(target, list) and target else target
    if not episode or not show or not server:
        notes["watched_by"] = "only title cards have a watched state"
        return
    out: List[str] = []
    why: List[str] = []
    missing: List[str] = []
    for name in names:
        try:
            if str(episode) in watched_episodes(str(server), name, str(show)):
                out.append(name)
        except NoSuchUser:
            # v2.1.0-beta.11: a rule can name the same person once per server
            # ("EnglandPJ, PJ97"); a name another server uses isn't an error.
            missing.append(name)
        except Exception as e:
            why.append(f"{name}: {e}")
    if why:
        notes["watched_by"] = "; ".join(why)
        return
    if missing and len(missing) == len(names):
        notes["watched_by"] = f"no user called {', '.join(missing)} on this server"
        return
    ctx["watched_by"] = out


# --------------------------------------------------------------------------
# Which users the overlays care about (for webhooks)
# --------------------------------------------------------------------------

def users_in_rules() -> Set[str]:
    """Every name a "Watched by" rule of a saved overlay names (casefolded)."""
    from . import database as db
    names: Set[str] = set()
    try:
        configs = db.get_all_overlay_configs() or []
    except Exception:
        return names
    for cfg in configs:
        for cond in list(cfg.get("conditions") or []) + [c for e in cfg.get("elements") or [] for c in (e.get("conditions") or [])]:
            if isinstance(cond, dict) and str(cond.get("field") or "").lower() == "watched_by":
                names |= {_norm(v) for v in rule_names(cond.get("value"))}
    return names


def on_watched(user_names: List[str], tmdb_id: Any = None, show_key: Optional[str] = None,
               server_id: Optional[str] = "plex-1", delay: float = 20.0) -> bool:
    """A webhook says someone watched an episode. When it's a person a
    "Watched by" rule names, redraw that show's title card overlays soon.
    Returns True when a redraw was queued."""
    wanted = users_in_rules()
    hit = [n for n in user_names if n and _norm(n) in wanted]
    if not hit:
        return False
    forget(server_id)
    tid = tmdb_id
    if not tid and show_key:
        try:
            from . import database as db
            tid = db.get_ids_for_rating_key(str(show_key))[0]
        except Exception:
            tid = None
    if not tid:
        logger.info("[WATCHED] %s watched something, but the show couldn't be found; the next Overlay Refresh "
                    "will update its title cards", hit[0])
        return False

    def run() -> None:
        from . import title_card_overlays as tco
        for group in tco._groups():
            if group.get("mediaType") == "movie":
                continue
            try:
                tco.run_for_group(group, "apply", tmdb_ids={int(tid)})
            except Exception as e:
                logger.debug("[WATCHED] Title card redraw for %s: %s", tid, e)

    t = threading.Timer(delay, run)
    t.daemon = True
    t.start()
    logger.info("[WATCHED] %s watched an episode of TMDb %s: its title cards are checked again in %ds",
                hit[0], tid, int(delay))
    return True


# --------------------------------------------------------------------------
# Jellyfin's Webhook plugin (v2.1.0-beta.9)
# --------------------------------------------------------------------------

def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes")


def _jellyfin_show(series_id: str) -> Tuple[Optional[str], Any]:
    """(Simposter server id, TMDb id) of a Jellyfin series id, or (None, None).
    Asks each Jellyfin/Emby server, then Simposter's own cache."""
    from .media_server import registry
    from .media_server.jellyfin_client import JellyfinClient
    for client in registry.get_enabled_clients():
        if not isinstance(client, JellyfinClient):
            continue
        try:
            meta = client.get_item_metadata(series_id)
        except Exception as e:
            logger.debug("[WATCHED] %s doesn't know series %s: %s", client.server_id, series_id, e)
            continue
        if meta and meta.tmdb_id:
            return client.server_id, meta.tmdb_id
    try:
        from . import database as db
        tid = db.get_ids_for_rating_key(series_id)[0]
    except Exception:
        tid = None
    return None, tid


def on_jellyfin_event(payload: Dict[str, Any], test: bool = False, delay: float = 20.0) -> Dict[str, Any]:
    """An event from Jellyfin's Webhook plugin (Generic destination, Send All
    Properties or the template in the docs). Counts:
      PlaybackStop with PlayedToCompletion true;
      UserDataSaved with Played true, or SaveReason TogglePlayed (marked
      watched or unwatched by hand, so a card can blur again).
    Only episodes, and only for a person a "Watched by" rule names."""
    kind = str(payload.get("NotificationType") or "").strip()
    if str(payload.get("ItemType") or "").strip().lower() != "episode":
        return {"status": "ignored", "reason": "not an episode"}
    if kind == "PlaybackStop":
        counts = _truthy(payload.get("PlayedToCompletion"))
    elif kind == "UserDataSaved":
        counts = _truthy(payload.get("Played")) or str(payload.get("SaveReason") or "").strip() == "TogglePlayed"
    else:
        return {"status": "ignored", "reason": f"event {kind or '(none)'} isn't used; send Playback Stop or User Data Saved"}
    if not counts:
        return {"status": "ignored", "reason": "the episode wasn't watched"}
    user = str(payload.get("NotificationUsername") or "").strip()
    series = str(payload.get("SeriesId") or "").strip().replace("-", "").lower()
    if not user or not series:
        return {"status": "ignored", "reason": "NotificationUsername or SeriesId missing"}
    if _norm(user) not in users_in_rules():
        return {"status": "ignored", "reason": f"no Watched by rule names {user}"}
    server_id, tmdb_id = _jellyfin_show(series)
    if test:
        return {"status": "ok", "test": True, "user": user, "server": server_id, "tmdb_id": tmdb_id}
    if on_watched([user], tmdb_id=tmdb_id, show_key=series, server_id=server_id, delay=delay):
        return {"status": "ok", "title_cards": "checking this show's title cards again (spoiler blur)"}
    return {"status": "ignored", "reason": "the show couldn't be found; the next Overlay Refresh updates its title cards"}
