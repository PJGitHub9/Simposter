"""
Optional login (v2.2.0). Off by default: Simposter then works exactly as before
(no login, anyone who reaches the port has full access, see SECURITY.md).

Turned on in Settings -> General and security, with one of two methods:

- ``form``: Simposter's own login page. One account (user name and password).
  The password is stored as a salted scrypt hash. A successful login gets a
  random session token in an HttpOnly, SameSite=Lax cookie (a new one every time); only the token's
  SHA-256 is stored.
- ``proxy``: a reverse proxy (Authelia, Authentik, oauth2-proxy, Tailscale
  Serve...) has already signed the person in and passes their name in a header
  (``Remote-User`` by default). The header is only believed when the request
  comes straight from one of the listed proxy addresses; from anywhere else
  it is ignored and the login page is shown.

Either way:

- webhook and Poster API addresses keep working with their own secret or key,
- "Don't ask on my local network" (off by default) lets private addresses in
  without a login. It never applies to a request that came through a proxy
  (it has X-Forwarded-For or Forwarded) unless that proxy is listed.

Everything lives in ``settings/auth.json`` (mode 0600) and ``settings/auth.db``,
not in the main database, so it is never part of a database download, a backup
or a restore. Locked out: start the container with ``SIMPOSTER_AUTH=off`` (the
login is ignored while it is set), or delete ``settings/auth.json``.
"""

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("simposter")

COOKIE_NAME = "simposter_session"
MIN_PASSWORD_LENGTH = 10
DEFAULT_SESSION_DAYS = 30
MAX_SESSION_DAYS = 365

# Login attempts: after this many failures from one address within the window,
# that address waits LOCK_SECONDS. Each failure for an existing user name also
# adds a short, growing delay for that name, from any address.
FAIL_LIMIT = 5
FAIL_WINDOW = 15 * 60
LOCK_SECONDS = 15 * 60

# OWASP's 16 MB setting (N=2^14, r=8, p=5). A hash made with other numbers still works
# and is made again with these at the next login (v2.2.0-beta.7).
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 5

_lock = threading.RLock()
_config_cache: Optional[Dict[str, Any]] = None
_config_mtime: float = -1.0
_config_checked_at: float = 0.0
_fail_by_ip: Dict[str, List[float]] = {}
_locked_until: Dict[str, float] = {}
_name_failures: Dict[str, Tuple[int, float]] = {}  # name -> (failures in a row, last one)


# ---------------------------------------------------------------- storage

def _settings_dir() -> Path:
    from .config import settings
    return Path(settings.SETTINGS_DIR)


def _config_path() -> Path:
    return _settings_dir() / "auth.json"


def _db_path() -> Path:
    return _settings_dir() / "auth.db"


def is_login_file(path) -> bool:
    """True for the login's own files (auth.json, auth.db and their temporary files).
    No page or API that opens, moves or deletes files by path may touch them: with the
    login off, deleting auth.json would drop the saved password (v2.2.0-beta.7)."""
    try:
        p = Path(os.path.realpath(path))
        return p.name.lower().startswith(("auth.json", "auth.db")) \
            and p.parent == Path(os.path.realpath(_settings_dir()))
    except (OSError, ValueError, TypeError):
        return True


def env_override_off() -> bool:
    return (os.environ.get("SIMPOSTER_AUTH") or "").strip().lower() in ("off", "0", "false", "no", "disabled")


def _defaults() -> Dict[str, Any]:
    return {
        "enabled": False,
        "method": "form",
        "username": "",
        "password_hash": "",
        "session_days": DEFAULT_SESSION_DAYS,
        "local_bypass": False,
        "proxy_header": "Remote-User",
        "trusted_proxies": [],
        "public_hosts": [],
    }


def load_config(force: bool = False) -> Dict[str, Any]:
    """The saved settings (cached; re-read when the file changes, checked at most once a second)."""
    global _config_cache, _config_mtime, _config_checked_at
    now = time.monotonic()
    with _lock:
        if _config_cache is not None and not force and now - _config_checked_at < 1.0:
            return _config_cache
        _config_checked_at = now
        p = _config_path()
        unreadable: Optional[Exception] = None
        try:
            mtime = p.stat().st_mtime
        except OSError as e:
            mtime = 0.0
            # Only a file that isn't there, in a folder that is, means "no login". A
            # permission or disk error, or a config mount that went away, must not turn
            # a login that is on into one that is off (v2.2.0-beta.7).
            if not isinstance(e, FileNotFoundError) or not p.parent.is_dir():
                unreadable = e
        if unreadable is not None:
            if _config_cache is not None:
                logger.error("[AUTH] Couldn't read %s (%s); the login stays as it was", p, unreadable)
                return _config_cache
            logger.error("[AUTH] Couldn't read %s (%s); nobody can log in until it can be read", p, unreadable)
            return {**_defaults(), "enabled": True}
        if _config_cache is not None and not force and mtime == _config_mtime:
            return _config_cache
        cfg = _defaults()
        if mtime:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("not a settings object")
                cfg.update({k: v for k, v in data.items() if k in cfg})
            except Exception as e:
                # A damaged file must not open the door: keep the login on if it says so,
                # but with nothing that matches, so only the env override gets in.
                logger.error("[AUTH] Couldn't read %s (%s); the login stays as it was", p, e)
                if _config_cache is not None:
                    return _config_cache
                cfg["enabled"] = True
                cfg["password_hash"] = ""
        _config_cache = cfg
        _config_mtime = mtime
        return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    global _config_cache, _config_mtime
    p = _config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    data = json.dumps({k: cfg.get(k, v) for k, v in _defaults().items()}, indent=2)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, p)
    with _lock:
        _config_cache = None
        _config_mtime = -1.0
    load_config(force=True)


def _conn() -> sqlite3.Connection:
    p = _db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    new = not p.exists()
    # v2.2.0-beta.33: wait up to 30 s for a lock, set before the first statement.
    c = sqlite3.connect(str(p), timeout=30)
    c.execute("PRAGMA busy_timeout=30000")
    if new:
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    c.execute("""CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        created REAL NOT NULL,
        expires REAL NOT NULL,
        last_seen REAL NOT NULL,
        ip TEXT,
        user_agent TEXT)""")
    return c


# ---------------------------------------------------------------- state

def is_enabled() -> bool:
    if env_override_off():
        return False
    return bool(load_config().get("enabled"))


def blocks_rebinding() -> bool:
    """True when a page on another name can't use the API: the login is on and
    private addresses aren't let in without it."""
    return is_enabled() and not load_config().get("local_bypass")


MAX_PUBLIC_HOSTS = 5
_HOST_LABEL_OK = set("abcdefghijklmnopqrstuvwxyz0123456789-")


def clean_public_host(value: str) -> str:
    """A "Public address" from Settings -> General and security as a bare host name (v2.2.0-beta.8).

    Takes "simposter.example.com", or the same with http(s)://, a port or a trailing
    slash, and returns "simposter.example.com". Anything else (a path, a user name,
    a query, an IP address, a wildcard, odd characters) raises ValueError with a
    message for the user."""
    from urllib.parse import urlsplit
    raw = str(value or "").strip()
    v = raw.lower()
    if not v:
        raise ValueError("Enter a host name like simposter.example.com.")
    if any(ch.isspace() or ch in "\\@?#*%" for ch in v) or len(v) > 300:
        raise ValueError(f"{raw!r} isn't a plain address. Enter just the name, like simposter.example.com.")
    if "://" in v:
        scheme, _, rest = v.partition("://")
        if scheme not in ("http", "https"):
            raise ValueError(f"{raw!r} isn't a web address. Enter just the name, like simposter.example.com.")
        if rest.endswith("/"):
            rest = rest[:-1]
        if "/" in rest:
            raise ValueError(f"{raw!r} has a path. Enter just the name, like simposter.example.com.")
        v = rest
    elif v.endswith("/"):
        v = v[:-1]
    if "/" in v or "[" in v or "]" in v:
        raise ValueError(f"{raw!r} isn't a plain address. Enter just the name, like simposter.example.com.")
    if ":" in v:
        v, _, port = v.partition(":")
        if not port.isdigit() or not (0 < int(port) < 65536):
            raise ValueError(f"{raw!r} has a port that isn't valid. Enter just the name, like simposter.example.com.")
    v = v.rstrip(".")
    try:
        ipaddress.ip_address(v)
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip:
        raise ValueError("IP addresses are always answered; enter a host name like simposter.example.com.")
    try:
        check = urlsplit("//" + v)
        if check.hostname != v or check.port is not None:
            raise ValueError
    except ValueError:
        raise ValueError(f"{raw!r} isn't a valid host name. Enter just the name, like simposter.example.com.")
    labels = v.split(".")
    if len(v) > 253 or len(labels) < 2 or not all(
            0 < len(lb) <= 63 and set(lb) <= _HOST_LABEL_OK and not lb.startswith("-") and not lb.endswith("-")
            for lb in labels) or labels[-1].isdigit():
        raise ValueError(f"{raw!r} isn't a valid host name. Use letters, numbers, dots and dashes, like "
                         "simposter.example.com (a name with no dot is already answered).")
    return v


def public_hosts(cfg: Optional[Dict[str, Any]] = None) -> set:
    """The Public addresses saved in Settings -> General and security, re-checked on read so a
    hand-edited auth.json can't add anything odd."""
    cfg = cfg if cfg is not None else load_config()
    out = set()
    entries = cfg.get("public_hosts")
    if not isinstance(entries, list):
        return out
    for e in entries[:MAX_PUBLIC_HOSTS]:
        if isinstance(e, str):
            try:
                out.add(clean_public_host(e))
            except ValueError:
                continue
    return out


def active_public_hosts() -> set:
    """Public addresses that count right now: only while the login is on, like the
    other reverse proxy settings. ALLOWED_HOSTS covers Simposter without a login."""
    try:
        if not is_enabled():
            return set()
        return public_hosts()
    except Exception:
        return set()


def public_status() -> Dict[str, Any]:
    cfg = load_config()
    return {
        "enabled": is_enabled(),
        "saved_enabled": bool(cfg.get("enabled")),
        "env_override_off": env_override_off(),
        "method": cfg.get("method") or "form",
    }


def settings_view() -> Dict[str, Any]:
    """Settings for the Security tab: never the hashes."""
    cfg = load_config()
    return {
        "enabled": bool(cfg.get("enabled")),
        "active": is_enabled(),
        "env_override_off": env_override_off(),
        "method": cfg.get("method") or "form",
        "username": cfg.get("username") or "",
        "has_password": bool(cfg.get("password_hash")),
        "session_days": int(cfg.get("session_days") or DEFAULT_SESSION_DAYS),
        "local_bypass": bool(cfg.get("local_bypass")),
        "proxy_header": cfg.get("proxy_header") or "Remote-User",
        "trusted_proxies": list(cfg.get("trusted_proxies") or []),
        "public_hosts": sorted(public_hosts(cfg)),
        "min_password_length": MIN_PASSWORD_LENGTH,
        "webhook_secret_set": _webhook_secret_set(),
        "poster_api_open": _poster_api_open(),
    }


def _poster_api_open() -> bool:
    """The Poster API is on with no key: refused while the login is on."""
    try:
        from . import poster_api_store
        cfg = poster_api_store.get_settings()
        return bool(cfg.enabled and not cfg.key)
    except Exception:
        return False


def _webhook_secret_set() -> bool:
    try:
        from .config import settings
        return bool(getattr(settings, "WEBHOOK_SECRET", ""))
    except Exception:
        return False


# ---------------------------------------------------------------- passwords

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return "scrypt$%d$%d$%d$%s$%s" % (_SCRYPT_N, _SCRYPT_R, _SCRYPT_P,
                                      base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, dk_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p),
                            dklen=len(expected), maxmem=128 * 1024 * 1024)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def needs_rehash(stored: str) -> bool:
    return not stored.startswith("scrypt$%d$%d$%d$" % (_SCRYPT_N, _SCRYPT_R, _SCRYPT_P))


# Checked when no password is saved, so an attempt takes as long either way.
_DUMMY_HASH = None


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_hex(8))
    return _DUMMY_HASH


def password_problem(password: str, username: str = "") -> Optional[str]:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > 1024:
        return "That password is too long."
    if username and password.strip().lower() == username.strip().lower():
        return "The password can't be the user name."
    return None


# ---------------------------------------------------------------- addresses

def _parse_networks(entries) -> List[Any]:
    nets = []
    for e in entries or []:
        try:
            nets.append(ipaddress.ip_network(str(e).strip(), strict=False))
        except ValueError:
            continue
    return nets


def _ip(value: Optional[str]):
    if not value:
        return None
    v = value.strip()
    if v.startswith("[") and "]" in v:
        v = v[1:v.index("]")]
    try:
        return ipaddress.ip_address(v)
    except ValueError:
        return None


def _in(ip, nets) -> bool:
    if ip is None:
        return False
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return any(ip.version == n.version and ip in n for n in nets)


def peer_is_trusted_proxy(peer: Optional[str]) -> bool:
    return _in(_ip(peer), _parse_networks(load_config().get("trusted_proxies")))


def client_ip(peer: Optional[str], headers: Dict[str, str]) -> Tuple[Optional[str], bool]:
    """(the client's address, whether it came through a proxy that isn't listed).
    X-Forwarded-For is only read when the direct peer is a listed proxy; the client
    is then the right-most address that isn't itself a listed proxy."""
    nets = _parse_networks(load_config().get("trusted_proxies"))
    forwarded = headers.get("x-forwarded-for") or headers.get("x-real-ip") or headers.get("forwarded")
    if not _in(_ip(peer), nets):
        return peer, bool(forwarded)
    # From a listed proxy: the client is the address that proxy says. Never the
    # proxy's own address (v2.2.0 review), which is usually a private one.
    xff = headers.get("x-forwarded-for") or ""
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    for hop in reversed(hops):
        if not _in(_ip(hop), nets):
            return (hop if _ip(hop) else None), False
    real = headers.get("x-real-ip")
    if real and _ip(real):
        return real.strip(), False
    return None, False


# Headers a browser or any proxy sends anyway: with one of these as the "user name"
# header, everyone who comes through the proxy would count as logged in.
_NOT_A_LOGIN_HEADER = {
    "host", "user-agent", "cookie", "origin", "referer", "connection", "authorization", "via", "forwarded",
    "x-real-ip", "x-client-ip", "true-client-ip", "cf-connecting-ip", "cf-ray", "cf-visitor", "cf-ipcountry",
    "cdn-loop", "cache-control", "pragma", "priority", "dnt", "te", "range", "upgrade", "upgrade-insecure-requests",
    "transfer-encoding", "keep-alive", "expect", "x-requested-with", "x-request-id", "x-scheme", "x-original-uri",
    "x-original-url", "x-original-method", "x-webhook-secret",
    "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-forwarded-port", "x-forwarded-server",
    "x-forwarded-uri", "x-forwarded-method", "x-forwarded-ssl", "x-forwarded-scheme", "x-forwarded-prefix",
}


def proxy_header_problem(name: str) -> Optional[str]:
    n = (name or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{1,64}", n):
        return "The header name can only have letters, numbers, - and _."
    if n in _NOT_A_LOGIN_HEADER or n.startswith(("accept", "content-", "sec-", "if-")):
        return (f"{name.strip()} is sent with every request, logged in or not, so it can't show who logged in. "
                "Use the header your proxy sets after its login, like Remote-User.")
    return None


def _is_private(ip_str: Optional[str]) -> bool:
    ip = _ip(ip_str)
    if ip is None:
        return False
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


# ---------------------------------------------------------------- sessions

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(username: str, ip: Optional[str], user_agent: str) -> Tuple[str, int]:
    days = max(1, min(MAX_SESSION_DAYS, int(load_config().get("session_days") or DEFAULT_SESSION_DAYS)))
    token = secrets.token_urlsafe(32)
    now = time.time()
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
                  (_token_hash(token), username, now, now + days * 86400, now, ip or "", (user_agent or "")[:200]))
    return token, days * 86400


_last_seen_written: Dict[str, float] = {}
# token hash -> (user name, session expiry, when checked). A grid page loads hundreds
# of images at once; each would otherwise open the session store.
_session_memo: Dict[str, Tuple[str, float, float]] = {}
# Goes up whenever sessions end, so a check that was already reading the store can't
# put an ended session back in the memo.
_session_gen = 0
_SESSION_MEMO_SECONDS = 30.0


def _forget_sessions() -> None:
    global _session_gen
    with _lock:
        _session_gen += 1
        _session_memo.clear()


def session_user(token: Optional[str]) -> Optional[str]:
    if not token or len(token) > 200:
        return None
    th = _token_hash(token)
    now = time.time()
    with _lock:
        hit = _session_memo.get(th)
        gen = _session_gen
    if hit and hit[1] > now and now - hit[2] < _SESSION_MEMO_SECONDS \
            and hit[0] == (load_config().get("username") or ""):
        return hit[0]
    try:
        with _conn() as c:
            row = c.execute("SELECT username, expires, created FROM sessions WHERE token_hash=?", (th,)).fetchone()
            if not row:
                return None
            # A shorter "Stay logged in for" also counts for sessions made before it.
            days = max(1, min(MAX_SESSION_DAYS, int(load_config().get("session_days") or DEFAULT_SESSION_DAYS)))
            expires = min(float(row[1]), float(row[2]) + days * 86400)
            if expires < now:
                c.execute("DELETE FROM sessions WHERE token_hash=?", (th,))
                return None
            # A session for another user name (renamed account) no longer counts.
            if row[0] != (load_config().get("username") or ""):
                return None
            if now - _last_seen_written.get(th, 0) > 300:
                _last_seen_written[th] = now
                if len(_last_seen_written) > 1000:
                    _last_seen_written.clear()
                c.execute("UPDATE sessions SET last_seen=? WHERE token_hash=?", (now, th))
            with _lock:
                if len(_session_memo) > 2000:
                    _session_memo.clear()
                if gen == _session_gen:
                    _session_memo[th] = (row[0], expires, now)
            return row[0]
    except sqlite3.Error as e:
        logger.error("[AUTH] Session store error: %s", e)
        return None


def end_session(token: Optional[str]) -> None:
    if not token:
        return
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))
    _forget_sessions()  # after the delete is saved


def end_all_sessions(keep_token: Optional[str] = None) -> int:
    with _conn() as c:
        if keep_token:
            cur = c.execute("DELETE FROM sessions WHERE token_hash<>?", (_token_hash(keep_token),))
        else:
            cur = c.execute("DELETE FROM sessions")
        n = cur.rowcount or 0
    _forget_sessions()  # after the delete is saved
    return n


def list_sessions() -> List[Dict[str, Any]]:
    now = time.time()
    with _conn() as c:
        rows = c.execute("SELECT username, created, last_seen, expires, ip, user_agent FROM sessions "
                         "WHERE expires >= ? ORDER BY last_seen DESC LIMIT 50", (now,)).fetchall()
    return [{"username": r[0], "created": r[1], "last_seen": r[2], "expires": r[3], "ip": r[4], "user_agent": r[5]}
            for r in rows]


# ---------------------------------------------------------------- login attempts

IP_FAIL_LIMIT = 30  # any names, one address


def _prune(now: float) -> None:
    for ip in [ip for ip, ts in _fail_by_ip.items() if not ts or ts[-1] < now - FAIL_WINDOW]:
        _fail_by_ip.pop(ip, None)
    for ip in [ip for ip, t in _locked_until.items() if t < now]:
        _locked_until.pop(ip, None)


def locked_for(ip: Optional[str]) -> int:
    with _lock:
        t = _locked_until.get(ip or "", 0)
    return max(0, int(t - time.time()))


def _attempt(keys: List[str], now: float) -> Optional[str]:
    """Count an attempt for each key before the slow password check (so parallel
    guesses are counted too). A message when one of the keys is locked."""
    with _lock:
        _prune(now)
        for k in keys:
            if _locked_until.get(k, 0) > now:
                return "Too many failed logins. Try again in %d minutes." % max(1, int((_locked_until[k] - now) / 60) + 1)
        for k, limit in zip(keys, (FAIL_LIMIT, IP_FAIL_LIMIT)):
            ts = _fail_by_ip.setdefault(k, [])
            ts[:] = [t for t in ts if t > now - FAIL_WINDOW]
            ts.append(now)
            if len(ts) > limit:
                _locked_until[k] = now + LOCK_SECONDS
                logger.warning("[AUTH] Too many failed logins from %s; it waits %d minutes",
                               k.split("|", 1)[0] or "(unknown)", LOCK_SECONDS // 60)
                return "Too many failed logins. Try again in %d minutes." % (LOCK_SECONDS // 60)
        if len(_fail_by_ip) > 10000:
            _fail_by_ip.clear()
    return None


def _ip_key(ip: Optional[str]) -> str:
    """IPv6 addresses are counted per /64, the block one home or server gets."""
    a = _ip(ip)
    if a is not None and a.version == 6 and not getattr(a, "ipv4_mapped", None):
        return str(ipaddress.ip_network(f"{a}/64", strict=False))
    return ip or ""


def _login_keys(username: str, ip: Optional[str]) -> Tuple[str, List[str]]:
    name = (username or "").strip().lower()[:64]
    ipk = _ip_key(ip)
    return name, [f"{ipk}|{name}", ipk]


def begin_login(username: str, ip: Optional[str]) -> Tuple[float, Optional[str]]:
    """Count an attempt. (seconds to wait before finish_login, message when locked)."""
    now = time.time()
    name, keys = _login_keys(username, ip)
    locked = _attempt(keys, now)
    if locked:
        return 0.0, locked
    with _lock:
        fails, last = _name_failures.get(name, (0, 0.0))
    if now - last > FAIL_WINDOW:
        fails = 0
    return min(5.0, 0.25 * (2 ** min(fails, 5)) - 0.25), None


def finish_login(username: str, password: str, ip: Optional[str]) -> Tuple[bool, Optional[str]]:
    """The password check itself, after begin_login() let the attempt through."""
    name, keys = _login_keys(username, ip)
    cfg = load_config()
    stored_user = cfg.get("username") or ""
    stored_hash = cfg.get("password_hash") or ""
    name_ok = bool(stored_user) and hmac.compare_digest(name.encode(), stored_user.strip().lower().encode())
    # The saved hash is worked out for a wrong user name too, so both take the same time.
    pw_ok = verify_password(password, stored_hash or _dummy_hash())
    if name_ok and pw_ok and stored_hash:
        with _lock:
            _fail_by_ip.pop(keys[0], None)
            # A good login isn't a failure: take it off the address's count again.
            if _fail_by_ip.get(keys[1]):
                _fail_by_ip[keys[1]].pop()
            _name_failures.pop(name, None)
        if needs_rehash(stored_hash):
            try:
                with _lock:
                    fresh = load_config(force=True)
                    if fresh.get("password_hash") == stored_hash:
                        save_config({**fresh, "password_hash": hash_password(password)})
            except OSError as e:
                logger.warning("[AUTH] Couldn't save the stronger password hash: %s", e)
        return True, None
    with _lock:
        if len(_name_failures) > 10000:
            _name_failures.clear()
        _name_failures[name] = (_name_failures.get(name, (0, 0.0))[0] + 1, time.time())
    # What was typed is only logged when it is the account's name: people do type
    # their password into the user name box (v2.2.0-beta.7).
    logger.warning("[AUTH] Failed login for %s from %s",
                   repr(stored_user) if name_ok else "an unknown user name", ip or "(unknown)")
    return False, "Wrong user name or password."


def check_login(username: str, password: str, ip: Optional[str]) -> Tuple[bool, Optional[str]]:
    """(ok, message). An address gets FAIL_LIMIT tries per user name and IP_FAIL_LIMIT
    in all within FAIL_WINDOW, then waits LOCK_SECONDS. Any user name tried and
    failed gets a short, growing delay, the same for real and made-up names."""
    delay, locked = begin_login(username, ip)
    if locked:
        return False, locked
    if delay > 0:
        time.sleep(delay)
    return finish_login(username, password, ip)


def check_current_password(password: Optional[str], ip: Optional[str]) -> Tuple[bool, Optional[str]]:
    """The saved password, for changing Security settings; counted like a login."""
    cfg = load_config()
    stored = cfg.get("password_hash") or ""
    if not stored:
        return True, None
    return check_login(cfg.get("username") or "", password or "", ip)


# ---------------------------------------------------------------- request check

DUPLICATE = "\x00"


def header_map(raw) -> Dict[str, str]:
    """Lower-case header names -> value, from ASGI's (name, value) byte pairs. A header
    sent twice isn't quietly cut down to one of them: address lists are joined in order,
    anything else is marked, so it never passes for a real value."""
    out: Dict[str, str] = {}
    for k, v in raw or []:
        name, value = k.decode("latin-1").lower(), v.decode("latin-1")
        if name in out:
            sep = "; " if name == "cookie" else ", " if name in ("x-forwarded-for", "forwarded") else DUPLICATE
            value = out[name] + sep + value
        out[name] = value
    return out


def identify(peer: Optional[str], headers: Dict[str, str], cookies: Dict[str, str]) -> Tuple[Optional[str], str]:
    """(who this request is from, how: "proxy", "session" or "local-network").
    (None, "") when it needs a login. Only called while the login is on."""
    cfg = load_config()
    if (cfg.get("method") or "form") == "proxy":
        header = (cfg.get("proxy_header") or "Remote-User").strip().lower()
        if not proxy_header_problem(header) and peer_is_trusted_proxy(peer):
            user = (headers.get(header) or "").strip()
            if user and len(user) <= 256 and DUPLICATE not in user:
                return user, "proxy"
    user = session_user(cookies.get(COOKIE_NAME))
    if user:
        return user, "session"
    if cfg.get("local_bypass") and local_bypass_applies(peer, headers):
        return "local-network", "local-network"
    return None, ""


def request_identity(peer: Optional[str], headers: Dict[str, str], cookies: Dict[str, str]) -> Optional[str]:
    return identify(peer, headers, cookies)[0]


# Any of these, even empty, means the request came through a proxy or tunnel.
_FORWARD_HEADERS = ("x-forwarded-for", "x-real-ip", "forwarded", "x-forwarded-host", "x-forwarded-proto",
                    "x-forwarded-port", "x-forwarded-server", "x-client-ip", "true-client-ip", "cf-connecting-ip",
                    "cf-ray", "cdn-loop", "via")


def local_bypass_applies(peer: Optional[str], headers: Dict[str, str]) -> bool:
    """The local-network pass is only for a browser that connects straight to
    Simposter from a private address (v2.2.0 review): never for a request that
    came through any proxy, listed or not, because a proxy's own address is
    private and what it says about the client can be forged."""
    if any(h in headers for h in _FORWARD_HEADERS):
        return False
    if peer_is_trusted_proxy(peer):
        return False
    return _is_private(peer)
