"""Login, logout and the Security settings for the optional login (v2.2.0).
See backend/auth.py."""

import asyncio
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import auth
from ..config import logger
from starlette.concurrency import run_in_threadpool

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
    public_hosts: List[str] = Field(default_factory=list, max_length=20)


def _headers(request: Request) -> dict:
    return auth.header_map(request.headers.raw)


def _peer(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _is_https(request: Request) -> bool:
    """Whether the browser is on https, for the cookie's Secure mark. The browser's own
    Origin says it best; X-Forwarded-Proto is read from any proxy, listed or not
    (v2.2.0-beta.7), because someone who forges it only changes their own cookie."""
    if request.url.scheme == "https":
        return True
    origin = (request.headers.get("origin") or "").lower()
    if origin.startswith(("https://", "http://")):
        return origin.startswith("https://")
    return (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower() == "https"


def _set_session_cookie(response, request: Request, token: str, max_age: int) -> None:
    response.set_cookie(auth.COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax",
                        secure=_is_https(request), path="/")


def _client(request: Request) -> Optional[str]:
    return auth.client_ip(_peer(request), _headers(request))[0]


@router.get("/auth/status")
def api_auth_status(request: Request):
    status = auth.public_status()
    who, via = None, ""
    if status["enabled"]:
        who, via = auth.identify(_peer(request), _headers(request), dict(request.cookies))
    status["authenticated"] = bool(who) or not status["enabled"]
    status["user"] = who if via != "local-network" else None
    status["via"] = via or None
    return status


@router.post("/auth/login")
async def api_auth_login(body: LoginBody, request: Request):
    # async, so the wait after wrong tries doesn't hold one of the server's few worker
    # threads: many slow guesses at once could stop every page (v2.2.0-beta.7).
    if not auth.is_enabled():
        return {"status": "ok", "enabled": False}
    ip = _client(request)
    delay, msg = auth.begin_login(body.username, ip)
    if msg:
        return JSONResponse({"detail": msg}, status_code=429)
    if delay > 0:
        await asyncio.sleep(delay)
    return await run_in_threadpool(_finish_login, body, request, ip)


def _finish_login(body: LoginBody, request: Request, ip: Optional[str]):
    ok, msg = auth.finish_login(body.username, body.password, ip)
    if not ok:
        return JSONResponse({"detail": msg}, status_code=401)
    # The session this browser had before ends here; the new one gets its own token.
    auth.end_session(request.cookies.get(auth.COOKIE_NAME))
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
    response.delete_cookie(auth.COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=_is_https(request))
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


def _clean_public_hosts(entries: List[str]) -> List[str]:
    out: List[str] = []
    for e in entries or []:
        if not str(e or "").strip():
            continue
        try:
            host = auth.clean_public_host(str(e))
        except ValueError as err:
            raise HTTPException(400, str(err))
        if host not in out:
            out.append(host)
    if len(out) > auth.MAX_PUBLIC_HOSTS:
        raise HTTPException(400, f"List at most {auth.MAX_PUBLIC_HOSTS} public addresses.")
    return out


@router.post("/auth/settings")
def api_auth_save_settings(body: AuthSettingsBody, request: Request):
    cfg = dict(auth.load_config())
    method = body.method if body.method in ("form", "proxy") else "form"
    username = body.username.strip()
    trusted = _clean_proxies(body.trusted_proxies)
    public = _clean_public_hosts(body.public_hosts) if body.enabled else None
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
        public = sorted(auth.public_hosts(cfg))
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
        problem = auth.proxy_header_problem(body.proxy_header.strip() or "Remote-User") if method == "proxy" else None
        if problem:
            raise HTTPException(400, problem)
        if method == "proxy" and not trusted:
            raise HTTPException(400, "List your reverse proxy's address first. The login header is only "
                                     "believed from that address.")

    old_user = cfg.get("username") or ""
    turning_on = bool(body.enabled) and not bool(cfg.get("enabled"))
    # Sessions handed out while the login was off don't carry over: only this browser
    # stays in (below).
    cfg.update({
        "enabled": bool(body.enabled),
        "method": method,
        "username": username,
        "session_days": max(1, min(auth.MAX_SESSION_DAYS, int(body.session_days or auth.DEFAULT_SESSION_DAYS))),
        "local_bypass": bool(body.local_bypass),
        "proxy_header": (body.proxy_header.strip() or "Remote-User"),
        "trusted_proxies": trusted,
        "public_hosts": public,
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


@router.get("/auth/sessions")
def api_auth_sessions():
    if not auth.is_enabled():
        # Addresses and browsers of the people who log in: not for everyone on the network.
        return {"sessions": []}
    return {"sessions": auth.list_sessions()}


@router.post("/auth/sessions/end-others")
def api_auth_end_other_sessions(request: Request):
    if not auth.is_enabled():
        raise HTTPException(409, "The login is off.")
    n = auth.end_all_sessions(keep_token=request.cookies.get(auth.COOKIE_NAME))
    return {"status": "ok", "ended": n}
