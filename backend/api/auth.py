"""Login, logout and the Security settings for the optional login (v2.2.0).
See backend/auth.py."""

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import auth
from ..config import logger

router = APIRouter()


class LoginBody(BaseModel):
    username: str = Field("", max_length=256)
    password: str = Field("", max_length=1024)


class AuthSettingsBody(BaseModel):
    enabled: bool = False
    method: str = "form"
    username: str = Field("", max_length=64)
    new_password: Optional[str] = Field(None, max_length=1024)
    current_password: Optional[str] = Field(None, max_length=1024)
    session_days: int = auth.DEFAULT_SESSION_DAYS
    local_bypass: bool = False
    proxy_header: str = Field("Remote-User", max_length=64)
    trusted_proxies: List[str] = Field(default_factory=list)


def _headers(request: Request) -> dict:
    return {k.lower(): v for k, v in request.headers.items()}


def _peer(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _is_https(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    if auth.peer_is_trusted_proxy(_peer(request)):
        return (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower() == "https"
    return False


def _set_session_cookie(response, request: Request, token: str, max_age: int) -> None:
    response.set_cookie(auth.COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax",
                        secure=_is_https(request), path="/")


def _client(request: Request) -> Optional[str]:
    return auth.client_ip(_peer(request), _headers(request))[0]


@router.get("/auth/status")
def api_auth_status(request: Request):
    status = auth.public_status()
    who = None
    if status["enabled"]:
        who = auth.request_identity(_peer(request), _headers(request), dict(request.cookies))
    status["authenticated"] = bool(who) or not status["enabled"]
    status["user"] = who if who not in ("api-key", "local-network") else None
    status["via"] = ("local-network" if who == "local-network" else "api-key" if who == "api-key"
                     else "session" if who else None)
    return status


@router.post("/auth/login")
def api_auth_login(body: LoginBody, request: Request):
    if not auth.is_enabled():
        return {"status": "ok", "enabled": False}
    ip = _client(request)
    ok, msg = auth.check_login(body.username, body.password, ip)
    if not ok:
        return JSONResponse({"detail": msg}, status_code=429 if "Too many" in (msg or "") else 401)
    user = auth.load_config().get("username") or body.username
    token, max_age = auth.create_session(user, ip, request.headers.get("user-agent", ""))
    logger.info("[AUTH] %s logged in from %s", user, ip or "(unknown)")
    response = JSONResponse({"status": "ok"})
    _set_session_cookie(response, request, token, max_age)
    return response


@router.post("/auth/logout")
def api_auth_logout(request: Request):
    auth.end_session(request.cookies.get(auth.COOKIE_NAME))
    response = JSONResponse({"status": "ok"})
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return response


@router.get("/auth/settings")
def api_auth_settings():
    return auth.settings_view()


def _clean_proxies(entries: List[str]) -> List[str]:
    import ipaddress
    out = []
    for e in entries or []:
        e = str(e).strip()
        if not e:
            continue
        try:
            net = ipaddress.ip_network(e, strict=False)
        except ValueError:
            raise HTTPException(400, f"{e!r} isn't an IP address or range (like 172.18.0.2 or 172.18.0.0/16).")
        if net.prefixlen < (8 if net.version == 4 else 32):
            raise HTTPException(400, f"{e} is too wide: list your proxy's own address or its Docker network.")
        out.append(str(net))
    return out[:50]


@router.post("/auth/settings")
def api_auth_save_settings(body: AuthSettingsBody, request: Request):
    cfg = dict(auth.load_config())
    method = body.method if body.method in ("form", "proxy") else "form"
    username = body.username.strip()
    trusted = _clean_proxies(body.trusted_proxies)
    has_password = bool(cfg.get("password_hash"))

    # Anyone who can reach Simposter while the login is off could otherwise set their
    # own password, make an API key or turn the login on, and keep that access, so a
    # saved password is asked for before any change (v2.2.0 review).
    if has_password:
        ok, msg = auth.check_current_password(body.current_password, _client(request))
        if not ok:
            raise HTTPException(429 if "Too many" in (msg or "") else 403,
                                msg if "Too many" in (msg or "") else "Enter your current password to change these settings.")

    if not body.enabled:
        # v2.2.0-beta.5: with "Ask for a login" off, only the switch itself changes;
        # the account and the proxy settings can't be set until the login is turned on.
        if body.new_password not in (None, ""):
            raise HTTPException(400, "Turn on \"Ask for a login\" to set a password.")
        method = cfg.get("method") or "form"
        username = cfg.get("username") or ""
        trusted = list(cfg.get("trusted_proxies") or [])
        body = body.model_copy(update={
            "local_bypass": bool(cfg.get("local_bypass")),
            "proxy_header": cfg.get("proxy_header") or "Remote-User",
            "session_days": int(cfg.get("session_days") or auth.DEFAULT_SESSION_DAYS),
        })

    if username and not all(ch.isalnum() or ch in "._-@" for ch in username):
        raise HTTPException(400, "Use letters, numbers and . _ - @ in the user name.")

    if body.new_password not in (None, ""):
        problem = auth.password_problem(body.new_password, username)
        if problem:
            raise HTTPException(400, problem)
        cfg["password_hash"] = auth.hash_password(body.new_password)

    if body.enabled:
        if not username:
            raise HTTPException(400, "Choose a user name first.")
        if not cfg.get("password_hash"):
            raise HTTPException(400, "Choose a password first.")
        if method == "proxy" and not trusted:
            raise HTTPException(400, "List your reverse proxy's address first. The login header is only "
                                     "believed from that address.")

    old_user = cfg.get("username") or ""
    turning_on = bool(body.enabled) and not bool(cfg.get("enabled"))
    if turning_on:
        # Whatever was handed out while the login was off (sessions, an API key)
        # doesn't carry over: only this browser stays in.
        cfg["api_key_hash"] = ""
        cfg["api_key_hint"] = ""
    cfg.update({
        "enabled": bool(body.enabled),
        "method": method,
        "username": username,
        "session_days": max(1, min(auth.MAX_SESSION_DAYS, int(body.session_days or auth.DEFAULT_SESSION_DAYS))),
        "local_bypass": bool(body.local_bypass),
        "proxy_header": (body.proxy_header.strip() or "Remote-User"),
        "trusted_proxies": trusted,
    })
    password_changed = body.new_password not in (None, "")
    auth.save_config(cfg)

    response = JSONResponse({"status": "ok", "settings": auth.settings_view()})
    current = request.cookies.get(auth.COOKIE_NAME)
    if password_changed or username != old_user or turning_on:
        # Every other browser has to log in again with the new details.
        auth.end_all_sessions(keep_token=None)
        current = None
    if cfg["enabled"] and not auth.session_user(current):
        # This browser stays signed in, so turning the login on never locks you out here.
        token, max_age = auth.create_session(username, _client(request), request.headers.get("user-agent", ""))
        _set_session_cookie(response, request, token, max_age)
    logger.info("[AUTH] Security settings saved: login %s (%s)", "on" if cfg["enabled"] else "off", method)
    return response


class PasswordBody(BaseModel):
    current_password: Optional[str] = Field(None, max_length=1024)


def _require_password(body: Optional[PasswordBody], request: Request) -> None:
    if not auth.load_config().get("password_hash"):
        return
    ok, msg = auth.check_current_password(body.current_password if body else None, _client(request))
    if not ok:
        raise HTTPException(429 if "Too many" in (msg or "") else 403,
                            msg if "Too many" in (msg or "") else "Enter your current password first.")


@router.post("/auth/api-key")
def api_auth_new_api_key(request: Request, body: Optional[PasswordBody] = None):
    if not auth.load_config().get("enabled"):
        raise HTTPException(400, "Turn on \"Ask for a login\" first: the API key is only for scripts while the login is on.")
    _require_password(body, request)
    key = auth.new_api_key()
    logger.info("[AUTH] A new API key was made; the old one no longer works")
    return {"api_key": key, "hint": auth.load_config().get("api_key_hint")}


@router.post("/auth/api-key/remove")
def api_auth_delete_api_key(request: Request, body: Optional[PasswordBody] = None):
    _require_password(body, request)
    cfg = dict(auth.load_config())
    cfg["api_key_hash"] = ""
    cfg["api_key_hint"] = ""
    auth.save_config(cfg)
    return {"status": "ok"}


@router.get("/auth/sessions")
def api_auth_sessions():
    return {"sessions": auth.list_sessions()}


@router.post("/auth/sessions/end-others")
def api_auth_end_other_sessions(request: Request):
    n = auth.end_all_sessions(keep_token=request.cookies.get(auth.COOKIE_NAME))
    return {"status": "ok", "ended": n}
