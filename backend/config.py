from dotenv import load_dotenv
import os
import json
import re
import time
import logging
from logging.handlers import TimedRotatingFileHandler
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pydantic_settings import BaseSettings
from . import cache

# Image bombs (v2.2.0): a small file that decodes to a huge picture. Pillow warns above
# this many pixels and refuses above twice as many. 40 MP is about 5x an 8K backdrop.
try:
    from PIL import Image as _PILImage
    _PILImage.MAX_IMAGE_PIXELS = 40_000_000
except Exception:  # pragma: no cover
    pass

# Project base dir (repo root)
BASE_DIR = Path(__file__).resolve().parent.parent

def mask_sensitive(value: str, visible_chars: int = 4) -> str:
    """
    Mask sensitive data like API keys for logging.
    Shows only the last `visible_chars` characters.

    Examples:
        mask_sensitive("abcdef123456") -> "********3456"
        mask_sensitive("short") -> "****t"
        mask_sensitive("") -> ""
    """
    if not value or len(value) <= visible_chars:
        return "*" * len(value) if value else ""
    return "*" * (len(value) - visible_chars) + value[-visible_chars:]


# Sentinel returned by GET /api/ui-settings (and DB export, when secrets are excluded)
# in place of a real secret value. On save, the frontend echoes back whatever it
# received; if a field still holds this exact sentinel, the caller never touched it,
# so we keep the existing stored value instead of overwriting it with this placeholder.
SECRET_MASK = "********"

# (UISettings section, field) pairs that hold credentials and must never be returned
# in plaintext from a read endpoint. Shared between ui_settings.py (nested JSON shape)
# and database.py (flat "section.field" DB keys).
SECRET_FIELD_PATHS = (
    ("plex", "token"),
    ("tmdb", "apiKey"),
    ("tvdb", "apiKey"),
    ("fanart", "apiKey"),
    ("mdblist", "apiKey"),
    ("omdb", "apiKey"),
    ("wetrakr", "clientId"),
    ("simkl", "clientId"),
    ("floppy", "token"),
    ("maintainerr", "apiKey"),
    ("seerr", "apiKey"),
    ("mediux", "apiKey"),
    ("automation", "webhookSecret"),
    ("posterApi", "key"),
    # A Discord webhook URL is itself the credential: anyone holding it can post.
    ("notifications", "discordWebhookUrl"),
)

# List fields where every entry is a credential (Apprise URLs carry tokens and
# passwords). Each entry is masked on its own, as SECRET_MASK plus a short hash
# of the real value, so a save can put each real URL back even after the user
# removed or reordered entries.
SECRET_LIST_FIELD_PATHS = (
    ("notifications", "appriseUrls"),
)


def mask_list_secret(value: str) -> str:
    import hashlib
    return SECRET_MASK + hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def unmask_list_secrets(incoming, stored) -> list:
    """Put back the real value for every masked entry of `incoming`. A masked
    entry with no stored match (the stored URL was changed elsewhere) is dropped."""
    by_mask = {mask_list_secret(v): v for v in (stored or []) if isinstance(v, str) and v}
    out = []
    for v in incoming or []:
        if isinstance(v, str) and v.startswith(SECRET_MASK):
            if v in by_mask:
                out.append(by_mask[v])
            continue
        out.append(v)
    return out

# Headers to send when fetching an arbitrary, user-supplied external image URL
# (a manually-entered poster/logo/backdrop URL, a TMDb/Fanart candidate, etc.).
# requests' default User-Agent ("python-requests/x.x") is a well-known bot
# signature that some image hosts' anti-hotlink/bot protection blocks outright
# with a 403 -- confirmed directly against theposterdb.com (which sits behind
# Cloudflare): the exact same URL returns 200 for a browser UA or even this
# plain "Simposter/1.0" string, and 403 only for the unmodified requests
# default. Not an attempt to impersonate a browser, just to avoid being
# mistaken for a scraper purely because of an unset header.
EXTERNAL_IMAGE_FETCH_HEADERS = {"User-Agent": "Simposter/1.0"}

# Simple docker/container detection for better guidance when connecting to Plex
def _running_in_container() -> bool:
    try:
        if Path("/.dockerenv").exists():
            return True
        cgroup = Path("/proc/1/cgroup")
        if cgroup.exists() and "docker" in cgroup.read_text():
            return True
    except (OSError, IOError) as e:
        # File system errors reading container detection files
        logger.debug("Container detection failed: %s", e)
    return False

# Load env files in order of priority:
# 1) /config/.env (or ${CONFIG_DIR}/.env) if present
# 2) repo root .env
# Use override=False so container ENV (e.g., CONFIG_DIR=/config) is not clobbered by .env defaults.
env_candidates = []
config_dir_env = os.environ.get("CONFIG_DIR")
if config_dir_env:
    env_candidates.append(Path(config_dir_env) / ".env")
else:
    env_candidates.append(Path("/config/.env"))
env_candidates.append(BASE_DIR / ".env")
for env_path in env_candidates:
    load_dotenv(env_path, override=False)

# ===============================
#  Settings (loads .env properly)
# ===============================
class Settings(BaseSettings):
    # Empty by default, not a placeholder like "http://localhost:32400" --
    # this class-level default only ever kicks in when no PLEX_URL env var is
    # set at all, and _default_ui_settings() (ui_settings.py) copies whatever
    # this evaluates to straight into a fresh install's "not yet configured"
    # settings response. A non-empty placeholder there looked exactly like a
    # real, user-provided value everywhere else in the app that checks
    # `if settings.PLEX_URL` to mean "Plex is configured" -- including once it
    # got saved into the DB as a real settings row by the very first save (an
    # onboarding "Skip Plex" run included), permanently making a genuinely
    # never-configured install look configured. This default was never
    # load-bearing for docker-compose.yml (which never sets this env var) or
    # the documented .env.example convenience flow (that sets a REAL env var,
    # picked up independently via os.getenv() in _env_overrides() below,
    # regardless of this class default) -- verified before removing it. Two
    # other places in this codebase (ui_settings.py, database.py) already
    # special-cased the literal "http://localhost:32400" string as "not
    # really configured" for exactly this reason; fixing it here instead
    # closes the root cause rather than needing a third special case.
    PLEX_URL: str = ""
    PLEX_TOKEN: str = ""
    PLEX_MOVIE_LIBRARY_NAME: str = ""
    PLEX_MOVIE_LIBRARY_NAMES: List[str] = []
    PLEX_VERIFY_TLS: bool = True
    LOG_LEVEL: str = "INFO"

    TMDB_API_KEY: str = ""
    TVDB_API_KEY: str = ""
    TVDB_PIN: str = ""
    FANART_API_KEY: str = ""
    MDBLIST_API_KEY: str = ""
    OMDB_API_KEY: str = ""

    OUTPUT_ROOT: str = ""
    CONFIG_DIR: str = "./config"
    SETTINGS_DIR: str = ""
    UPLOAD_DIR: str = "./uploads"
    LOG_DIR: str = ""
    LOG_FILE: str = ""

    WEBHOOK_DEFAULT_PRESET: str = "default"
    WEBHOOK_AUTO_SEND: bool = True
    WEBHOOK_AUTO_LABELS: str = "Simposter"
    WEBHOOK_SECRET: str = ""

    # Optional: path to resvg binary for SVG rasterization fallback on systems
    # without Cairo (e.g., Windows without GTK runtime). If empty, the app will
    # attempt to locate resvg under ./bin/resvg(.exe) or ./tools/resvg/resvg(.exe).
    RESVG_PATH: str = ""
    # Optional: path to inkscape binary for SVG rasterization fallback.
    INKSCAPE_PATH: str = ""

    class Config:
        env_file = str(BASE_DIR / ".env")
        env_file_encoding = "utf-8"


settings = Settings()


# ===============================
#  Load from ui_settings.json as fallback
# ===============================
def _load_ui_settings_fallback():
    """
    Load Plex/TMDB credentials from database or JSON fallback.
    This allows users to configure via GUI without needing .env or docker-compose.

    Priority order:
    1. Explicit environment variables (docker-compose/.env) - highest priority
    2. Database (simposter.db) - user-facing config
    3. ui_settings.json (legacy) - backward compatibility
    4. Defaults - lowest priority

    Note: Environment variables still override everything so docker deployments can force values,
    while database/UI settings remain the primary interactive config.
    """
    data = None

    # Try loading from database first
    try:
        # Import database module dynamically to avoid circular import issues
        import importlib
        import sys

        # Get the parent directory of this file (backend/)
        backend_dir = Path(__file__).parent
        if str(backend_dir.parent) not in sys.path:
            sys.path.insert(0, str(backend_dir.parent))

        db = importlib.import_module('backend.database')
        data = db.get_ui_settings()
    except (ImportError, AttributeError, sqlite3.Error) as e:
        # Database might not be initialized yet during startup
        logger.debug("Could not load settings from database: %s", e)

    # Fallback to JSON files if database is empty
    if not data:
        settings_dir = Path(settings.CONFIG_DIR) / "settings"
        ui_settings_file = settings_dir / "ui_settings.json"
        legacy_ui_settings = Path(settings.CONFIG_DIR) / "ui_settings.json"

        settings_file = ui_settings_file if ui_settings_file.exists() else legacy_ui_settings

        if settings_file.exists():
            try:
                data = json.loads(settings_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Failed to load settings from %s: %s", settings_file, e)
                return

    if not data:
        return  # No settings to load

    try:
        # Load Plex settings - database/JSON takes priority over defaults
        plex_data = data.get("plex", {})
        if plex_data.get("url"):
            # Strip trailing slashes to prevent double-slash URLs like //library/metadata
            settings.PLEX_URL = plex_data["url"].rstrip("/")
        if plex_data.get("token"):
            settings.PLEX_TOKEN = plex_data["token"]
        if plex_data.get("movieLibraryName"):
            # Convert to string in case it's stored as an integer
            settings.PLEX_MOVIE_LIBRARY_NAME = str(plex_data["movieLibraryName"])
        movie_libs = plex_data.get("movieLibraryNames") or []
        if movie_libs:
            settings.PLEX_MOVIE_LIBRARY_NAMES = [str(x).strip() for x in movie_libs if str(x).strip()]

        # Load TMDB settings
        tmdb_data = data.get("tmdb", {})
        if tmdb_data.get("apiKey"):
            settings.TMDB_API_KEY = tmdb_data["apiKey"]

        # Explicit environment variables override database/JSON so docker-compose can force values
        plex_url_env = os.getenv("PLEX_URL")
        plex_token_env = os.getenv("PLEX_TOKEN")
        plex_lib_env = os.getenv("PLEX_MOVIE_LIBRARY_NAME")
        plex_libs_env = os.getenv("PLEX_MOVIE_LIBRARY_NAMES")
        tmdb_key_env = os.getenv("TMDB_API_KEY")

        # ...except Plex credentials the user has explicitly removed in the UI
        # (PlexSettings.ignoreEnvCredentials) -- otherwise a removed Plex would
        # silently come back on every container restart.
        plex_env_ignored = bool(plex_data.get("ignoreEnvCredentials"))
        # The main Plex server switched off via its "Enabled" checkbox: Plex is
        # off app-wide (saved URL/token kept), and env vars don't switch it back on.
        _servers = data.get("mediaServers")
        if isinstance(_servers, str):
            try:
                _servers = json.loads(_servers)
            except ValueError:
                _servers = []
        _plex1 = next((s for s in (_servers or []) if isinstance(s, dict) and s.get("id") == "plex-1"), None)
        if _plex1 is not None and _plex1.get("enabled") is False:
            settings.PLEX_URL = ""
            settings.PLEX_TOKEN = ""
            plex_env_ignored = True
        if plex_url_env and not plex_env_ignored:
            settings.PLEX_URL = plex_url_env.rstrip("/")
        if plex_token_env and not plex_env_ignored:
            settings.PLEX_TOKEN = plex_token_env
        if plex_lib_env:
            settings.PLEX_MOVIE_LIBRARY_NAME = plex_lib_env
        if plex_libs_env:
            settings.PLEX_MOVIE_LIBRARY_NAMES = [s.strip() for s in plex_libs_env.split(",") if s.strip()]
        if tmdb_key_env:
            settings.TMDB_API_KEY = tmdb_key_env

    except (KeyError, TypeError, ValueError) as e:
        logger.warning("Error applying settings to config: %s", e)

# Normalize paths relative to repo root so npm/uvicorn cwd doesn't matter
def _resolve_path(p: str) -> str:
    path = Path(p)
    if path.is_absolute():
        return str(path)
    return str((BASE_DIR / path).resolve())

settings.CONFIG_DIR = _resolve_path(settings.CONFIG_DIR)
settings.SETTINGS_DIR = _resolve_path(settings.SETTINGS_DIR or str(Path(settings.CONFIG_DIR) / "settings"))
settings.OUTPUT_ROOT = _resolve_path(settings.OUTPUT_ROOT)
settings.UPLOAD_DIR = _resolve_path(settings.UPLOAD_DIR)
settings.LOG_DIR = _resolve_path(settings.LOG_DIR or str(Path(settings.CONFIG_DIR) / "logs"))
settings.LOG_FILE = _resolve_path(settings.LOG_FILE) if settings.LOG_FILE else str(Path(settings.LOG_DIR) / "simposter.log")
POSTER_CACHE_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "posters")
LOGO_CACHE_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "logos")
ART_CACHE_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "backdrops")
SQUARE_ART_CACHE_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "square_art")
THUMB_ART_CACHE_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "thumb_art")
HISTORY_THUMBNAIL_DIR = str(Path(settings.CONFIG_DIR) / "cache" / "history_thumbnails")

# Load from ui_settings.json if environment variables weren't provided
_load_ui_settings_fallback()

# Normalize movie library names list (support legacy single value and new list)
def _normalize_movie_libraries():
    names = []
    # Prefer explicit list
    if settings.PLEX_MOVIE_LIBRARY_NAMES:
        names = [str(n).strip() for n in settings.PLEX_MOVIE_LIBRARY_NAMES if str(n).strip()]
    # Fallback to single legacy name
    if not names and settings.PLEX_MOVIE_LIBRARY_NAME:
        names = [str(settings.PLEX_MOVIE_LIBRARY_NAME).strip()]
    # Final fallback to "1"
    if not names:
        names = ["1"]
    settings.PLEX_MOVIE_LIBRARY_NAMES = names

_normalize_movie_libraries()

# Ensure folders exist
Path(settings.CONFIG_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.SETTINGS_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.OUTPUT_ROOT).mkdir(parents=True, exist_ok=True)
Path(settings.LOG_DIR).mkdir(parents=True, exist_ok=True)
Path(POSTER_CACHE_DIR).mkdir(parents=True, exist_ok=True)
Path(LOGO_CACHE_DIR).mkdir(parents=True, exist_ok=True)
Path(ART_CACHE_DIR).mkdir(parents=True, exist_ok=True)
Path(SQUARE_ART_CACHE_DIR).mkdir(parents=True, exist_ok=True)
Path(THUMB_ART_CACHE_DIR).mkdir(parents=True, exist_ok=True)
Path(HISTORY_THUMBNAIL_DIR).mkdir(parents=True, exist_ok=True)

# Migrate legacy log locations into the dedicated config/logs folder
preferred_log = Path(settings.LOG_FILE).resolve()
legacy_log_in_config = (Path(settings.CONFIG_DIR) / "simposter.log").resolve()
legacy_log_in_repo_logs = (BASE_DIR / "logs" / "simposter.log").resolve()
for candidate in (legacy_log_in_config, legacy_log_in_repo_logs):
    if candidate == preferred_log:
        continue
    if candidate.exists() and not preferred_log.exists():
        try:
            preferred_log.parent.mkdir(parents=True, exist_ok=True)
            candidate.replace(preferred_log)
        except OSError:
            shutil.copy2(candidate, preferred_log)
settings.LOG_FILE = str(preferred_log)


# ==========================
#  Logging with sensitive data redaction
# ==========================
# Secret-looking query/header values, e.g. "?api_key=abc", "&apikey=abc",
# "X-Plex-Token=abc", "secret=abc", 'MediaBrowser Token="abc"'. Catches keys that
# aren't saved yet (a "Test" button) and URLs inside requests' exception text.
_SECRET_PARAM_RE = re.compile(
    r"(?i)((?:api_?key|apikey|api_token|x-plex-token|plex-token|token|secret)=)[^&\s'\"<>,;)]+"
)
# A bare "key=" query parameter (the Poster API key, ?key=...). Only after ? or &,
# so words ending in "key=" elsewhere aren't touched.
# "code=" is a sign-in code (Plex), good for a token until it expires.
_KEY_PARAM_RE = re.compile(r"(?i)([?&](?:key|code|password|passwd)=)[^&\s'\"<>,;)]+")
_SECRET_HEADER_RE = re.compile(r'(?i)(token=")[^"]*(")')
_SECRET_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}")
# A Discord webhook URL is itself the secret: the part after the webhook id is a
# token. Requests' error text repeats the path ("url: /api/webhooks/<id>/<token>").
_WEBHOOK_TOKEN_RE = re.compile(r"(?i)(/api/webhooks/[0-9]+/|discord://[0-9]+/)[A-Za-z0-9._-]+")

# The password in an address like http://user:password@host.
_URL_PASSWORD_RE = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^\s/:@'\"<>]+:)[^\s/@'\"<>]+(?=@)")

_known_secrets_cache: dict = {"at": 0.0, "values": ()}


def _media_server_secrets() -> list:
    """Tokens/API keys of every configured media server, read straight from the
    settings table (config.py can't import database.py)."""
    try:
        import sqlite3
        db_path = Path(settings.SETTINGS_DIR) / "simposter.db"
        if not db_path.exists():
            return []
        # A short wait on purpose: this runs inside log formatting (redact_secrets,
        # once a minute), where a long wait would hold up every log line.
        # v2.2.0-beta.33: busy_timeout set explicitly, before the first statement.
        conn = sqlite3.connect(str(db_path), timeout=2)
        conn.execute("PRAGMA busy_timeout=2000")
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'mediaServers' LIMIT 1").fetchone()
            arr_row = conn.execute("SELECT value FROM settings WHERE key = 'arrInstances' LIMIT 1").fetchone()
            # List-source keys and sign-in tokens (backend/list_sources.py).
            extra = [r[0] for r in conn.execute(
                "SELECT value FROM settings WHERE key IN ('wetrakr.clientId', 'simkl.clientId', 'floppy.token', 'posterApi.key', 'maintainerr.apiKey', 'seerr.apiKey', 'mediux.apiKey')"
            ).fetchall()]
            try:
                for (data_json,) in conn.execute("SELECT data_json FROM list_source_auth").fetchall():
                    auth = json.loads(data_json or "{}")
                    extra += [auth.get(k) for k in ("access_token", "refresh_token")]
            except sqlite3.Error:
                pass  # table not created yet
        finally:
            conn.close()
        servers = json.loads(row[0]) if row and row[0] else []
        try:
            arr = json.loads(arr_row[0]) if arr_row and arr_row[0] else []
            servers = (servers if isinstance(servers, list) else []) + (arr if isinstance(arr, list) else [])
        except ValueError:
            pass
        out = [str(v) for v in extra if v]
        for s in servers if isinstance(servers, list) else []:
            if isinstance(s, dict):
                for k in ("token", "apiKey"):
                    if s.get(k):
                        out.append(str(s[k]))
        return out
    except Exception:
        return []


def _known_secrets() -> tuple:
    """Every saved secret value, longest first, refreshed at most once a minute."""
    import time as _time
    now = _time.time()
    if now - _known_secrets_cache["at"] < 60:
        return _known_secrets_cache["values"]
    vals = [
        getattr(settings, name, "") or ""
        for name in ("PLEX_TOKEN", "TMDB_API_KEY", "TVDB_API_KEY", "FANART_API_KEY",
                     "MDBLIST_API_KEY", "OMDB_API_KEY", "WEBHOOK_SECRET")
    ]
    vals += _media_server_secrets()
    values = tuple(sorted({str(v) for v in vals if v and len(str(v)) >= 6}, key=len, reverse=True))
    _known_secrets_cache.update(at=now, values=values)
    return values


def url_origin(url) -> tuple:
    """(scheme, host, port) of a server address, lower-cased, default port filled
    in, path ignored. "plex.local:32400" (no scheme) counts as http."""
    from urllib.parse import urlparse
    s = str(url or "").strip()
    if not s:
        return ("", "", None)
    if "://" not in s:
        s = "http://" + s
    p = urlparse(s)
    scheme = (p.scheme or "").lower()
    try:
        port = p.port
    except ValueError:
        port = None
    if port is None:
        port = {"http": 80, "https": 443}.get(scheme)
    return (scheme, (p.hostname or "").lower(), port)


def same_origin(a, b) -> bool:
    """True when two server addresses point at the same server. A saved API key
    or token may only be reused for the address it was saved with; anything else
    must ask for the key again, so a stored key is never sent to another host."""
    return url_origin(a) == url_origin(b)


def redact_secrets(text) -> str:
    """Hide API keys, tokens and secrets in a string before it is logged or
    returned to the browser."""
    if text is None:
        return ""
    s = str(text)
    if not s:
        return s
    s = _SECRET_PARAM_RE.sub(r"\1***", s)
    s = _KEY_PARAM_RE.sub(r"\1***", s)
    s = _SECRET_HEADER_RE.sub(r"\1***\2", s)
    s = _SECRET_BEARER_RE.sub(r"\1***", s)
    s = _WEBHOOK_TOKEN_RE.sub(r"\1***", s)
    s = _URL_PASSWORD_RE.sub(r"\1***", s)
    for secret in _known_secrets():
        if secret in s:
            s = s.replace(secret, secret[:4] + "***")
    return s


class RedactingFormatter(logging.Formatter):
    """Custom formatter that redacts sensitive information from logs."""

    def format(self, record):
        # Tag API (uvicorn*) logs - keep original level but add API tag
        if record.name.startswith("uvicorn"):
            record.api_tag = "[API] "
        else:
            record.api_tag = ""

        return redact_secrets(super().format(record))

    def formatMessage(self, record):
        # v2.2.0-beta.32: one category per line, one name per service
        # (backend/log_categories.py). Request lines keep their [API] tag.
        if not record.name.startswith("uvicorn"):
            from .log_categories import format_message
            record.message = format_message(record.message, getattr(record, "module", ""))
        return super().formatMessage(record)

# High-frequency UI progress-polling endpoints (batch/scan/backup progress bars,
# polled every 200ms-3s while an operation runs) add zero diagnostic value to the
# access log and drown out everything else in it -- dropped entirely below,
# regardless of configured LOG_LEVEL, rather than just downgraded to DEBUG.
_NOISY_POLL_PATHS = (
    "/api/batch-progress",
    "/api/backup/progress",
    "/api/scan-progress",
    # The top bar's server status, every minute per open tab: half of a DEBUG log.
    "/api/plex-status",
    "/api/media-server/status",
    # v2.2.0-beta.32: polled while the Logs/Overlays/title card pages are open
    # (2,500 of 3,400 request lines in one day's DEBUG log).
    "GET /api/overlay-refresh/data-refresh",
    "GET /api/activity",
    "GET /api/title-cards/import",
)

class APILogDowngradeFilter(logging.Filter):
    """Force uvicorn access logs to DEBUG level so they don't spam INFO,
    and drop known high-frequency polling requests entirely."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name.startswith("uvicorn"):
            record.levelname = "DEBUG"
            record.levelno = logging.DEBUG
            try:
                msg = record.getMessage()
            except Exception:
                msg = ""
            if any(p in msg for p in _NOISY_POLL_PATHS):
                return False
            # v2.2.0: relabelled as DEBUG, the request lines still reached the log
            # file at INFO (one line per poster tile of a grid page). Only kept at DEBUG.
            if logging.getLogger("simposter").getEffectiveLevel() > logging.DEBUG:
                return False
        return True

logger = logging.getLogger("simposter")
level_name = settings.LOG_LEVEL.upper()
level = getattr(logging, level_name, logging.INFO)
logger.setLevel(level)


def apply_log_level(name) -> str:
    """Set how much Simposter logs (DEBUG, INFO, WARNING or ERROR). v2.2.0-beta.32:
    the Level picked on the Logs page was saved but never used, so "set the log
    level to DEBUG" did nothing unless LOG_LEVEL was set in the container."""
    lvl = str(name or "INFO").upper()
    if lvl not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        lvl = "INFO"
    logger.setLevel(getattr(logging, lvl))
    return lvl


def _saved_log_level() -> Optional[str]:
    """The Level saved on the Logs page, read before the database module loads."""
    try:
        import sqlite3
        db_path = Path(settings.SETTINGS_DIR) / "simposter.db"
        if not db_path.exists():
            return None
        # v2.2.0-beta.33: wait up to 30 s for a lock (was 5 s), set before the first statement.
        conn = sqlite3.connect(str(db_path), timeout=30)
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'logs.level' LIMIT 1").fetchone()
        finally:
            conn.close()
        if not row or not row[0]:
            return None
        value = str(row[0]).strip().strip('"')
        return value or None
    except Exception:
        return None


# A LOG_LEVEL set in the container wins over the Logs page, as before.
if not os.environ.get("LOG_LEVEL"):
    _saved = _saved_log_level()
    if _saved:
        apply_log_level(_saved)

def _get_log_max_backups() -> int:
    """
    Read maxBackups from database settings, falling back to 7 if unavailable.
    This is called early during config load, so database might not exist yet.
    """
    try:
        import sqlite3
        db_path = Path(settings.SETTINGS_DIR) / "simposter.db"
        if not db_path.exists():
            return 7  # Default if DB doesn't exist yet

        # v2.2.0-beta.33: wait up to 30 s for a lock (was 5 s), set before the first statement.
        conn = sqlite3.connect(str(db_path), timeout=30)
        conn.execute("PRAGMA busy_timeout=30000")
        cursor = conn.cursor()
        # Try both key formats (with and without logs. prefix)
        cursor.execute(
            "SELECT value FROM settings WHERE key IN ('logs.maxBackups', 'maxBackups') LIMIT 1"
        )
        row = cursor.fetchone()
        conn.close()

        if row and row[0]:
            return int(row[0])
        return 7  # Default
    except Exception:
        return 7  # Default on any error


if not logger.handlers:
    log_dir = os.path.dirname(settings.LOG_FILE)
    os.makedirs(log_dir, exist_ok=True)

    def _rotate_namer(default_name: str) -> str:
        """Rename uvicorn rotation file to simposter-YYYYMMDD.log style."""
        p = Path(default_name)
        # default_name ends with .YYYY-MM-DD; normalize to YYYYMMDD
        date_part = p.name.split(".")[-1].replace("-", "")
        base_stem = Path(settings.LOG_FILE).stem
        return str(p.with_name(f"{base_stem}-{date_part}.log"))

    # Read maxBackups from database settings (user's UI setting)
    _max_backups = _get_log_max_backups()

    class _DailyLogHandler(TimedRotatingFileHandler):
        """v2.2.0: the rotated files are named simposter-YYYYMMDD.log (see the namer),
        which the standard clean-up never matched, so backupCount did nothing and old
        logs were only trimmed at the next start. This keeps the newest backupCount."""

        def getFilesToDelete(self):
            if self.backupCount <= 0:
                return []
            log_path = Path(self.baseFilename)
            base = Path(settings.LOG_FILE).stem
            pat = re.compile(rf"^{re.escape(base)}-\d{{8}}\.log$")
            files = sorted(
                (f for f in log_path.parent.glob(f"{base}-*.log") if pat.match(f.name)),
                key=lambda f: f.name, reverse=True)
            return [str(f) for f in files[self.backupCount:]]

    fh = _DailyLogHandler(
        settings.LOG_FILE,
        when="midnight",
        interval=1,
        backupCount=_max_backups,
        encoding="utf-8",
        utc=False,
    )
    fh.suffix = "%Y-%m-%d"
    fh.namer = _rotate_namer

    # Clean up excess old log files on startup (if more than maxBackups exist)
    def _cleanup_old_logs(max_backups: int):
        """Delete excess rotated log files if more than max_backups exist."""
        try:
            log_path = Path(settings.LOG_FILE)
            log_dir_path = log_path.parent
            base_stem = log_path.stem  # e.g., "simposter"

            # Find all rotated log files matching pattern: simposter-YYYYMMDD.log
            rotated_logs = sorted(
                [f for f in log_dir_path.glob(f"{base_stem}-*.log") if f != log_path],
                key=lambda f: f.stat().st_mtime,
                reverse=True  # Newest first
            )

            # Keep only max_backups files, delete the rest
            if len(rotated_logs) > max_backups:
                for old_log in rotated_logs[max_backups:]:
                    try:
                        old_log.unlink()
                    except OSError:
                        pass  # Ignore deletion errors
        except Exception:
            pass  # Don't fail startup on cleanup errors

    _cleanup_old_logs(_max_backups)

    sh = logging.StreamHandler()

    fmt = RedactingFormatter("%(asctime)s %(api_tag)s[%(levelname)s] %(message)s")
    fh.setFormatter(fmt)
    sh.setFormatter(fmt)
    downgrade_filter = APILogDowngradeFilter()
    fh.addFilter(downgrade_filter)
    sh.addFilter(downgrade_filter)

    logger.addHandler(fh)
    logger.addHandler(sh)

# Attach handlers to uvicorn loggers so access logs land in our file too, labeled as [API] at DEBUG.
api_formatter = RedactingFormatter("%(asctime)s %(api_tag)s[%(levelname)s] %(message)s")
for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi"):
    uv_logger = logging.getLogger(name)
    uv_logger.handlers = []
    for h in logger.handlers:
        clone = h
        # Only adjust formatter on the clone if it's a Stream/FileHandler
        try:
            clone.setFormatter(api_formatter)
        except (AttributeError, ValueError) as e:
            logger.debug("Could not set formatter on handler %s: %s", type(clone).__name__, e)
        uv_logger.addHandler(clone)
    uv_logger.setLevel(logging.DEBUG)
    uv_logger.propagate = False

# Warn early if Plex URL points to localhost inside a container (common unRAID/Docker pitfall)
if _running_in_container():
    plex_url_lower = settings.PLEX_URL.lower()
    if "localhost" in plex_url_lower or "127.0.0.1" in plex_url_lower:
        logger.warning(
            "[PLEX] PLEX_URL is set to %s inside a container. "
            "If Plex runs on the host, use the host IP (e.g. http://192.168.x.x:32400) "
            "or run the container with host networking/extra_hosts so Plex is reachable.",
            settings.PLEX_URL,
        )


class PlexNotSetUpError(requests.exceptions.InvalidURL):
    """A Plex call made while no Plex server is set up (v2.1.17)."""


class _PlexSession(requests.Session):
    """requests.Session that, with no Plex address set, fails a Plex call at
    once with "Plex isn't set up" (v2.1.17). Before, a Jellyfin-only setup
    still sent these calls to "/library/metadata/..." and each failed with
    "Invalid URL ... No scheme supplied", which read like a bug in the logs.
    Same exception family as before (InvalidURL), so callers behave the same."""

    def request(self, method, url, *args, **kwargs):  # type: ignore[override]
        if isinstance(url, str) and url.startswith("/"):
            raise PlexNotSetUpError("Plex isn't set up (no Plex server address in Settings)")
        return super().request(method, url, *args, **kwargs)


def plex_is_set_up() -> bool:
    return bool((settings.PLEX_URL or "").strip())


def _build_plex_session() -> requests.Session:
    """
    Shared requests session for Plex calls with connection pooling and light retries.
    This keeps sockets open so we can handle many concurrent label/poster lookups faster.
    """
    session = _PlexSession()
    adapter = HTTPAdapter(
        pool_connections=32,
        pool_maxsize=64,
        max_retries=Retry(total=2, backoff_factor=0.2, status_forcelist=[502, 503, 504]),
    )
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.verify = settings.PLEX_VERIFY_TLS
    return session


plex_session = _build_plex_session()


# ==========================
#  Presets
# ==========================
DEFAULT_PRESETS_PATH = os.path.join(os.path.dirname(__file__), "presets.json")
LEGACY_PRESETS_PATH = os.path.join(settings.CONFIG_DIR, "presets.json")
USER_PRESETS_PATH = os.path.join(settings.SETTINGS_DIR, "presets.json")


# FRONTEND DIRECTORY (serve built dist if present; otherwise use source for dev)
_frontend_base = Path(__file__).resolve().parent.parent / "frontend"
_frontend_dist = _frontend_base / "dist"
FRONTEND_DIR = str(_frontend_dist if _frontend_dist.exists() else _frontend_base)


def load_presets() -> dict:
    """Load presets from database or fallback to defaults."""
    try:
        # Import database module dynamically to avoid circular import issues
        import importlib
        import sys

        # Get the parent directory of this file (backend/)
        backend_dir = Path(__file__).parent
        if str(backend_dir.parent) not in sys.path:
            sys.path.insert(0, str(backend_dir.parent))

        db = importlib.import_module('backend.database')
        presets = db.get_all_presets()

        # If database has presets, return them
        if presets:
            logger.debug("[PRESETS] Loaded %d templates from database", len(presets))
            return presets
    except Exception as e:
        logger.warning("[PRESETS] Failed to load from database: %s", e)

    # Fallback to JSON file if database is empty or fails
    logger.debug("[PRESETS] Falling back to JSON file")

    # Migrate legacy location if present
    if not os.path.exists(USER_PRESETS_PATH) and os.path.exists(LEGACY_PRESETS_PATH):
        try:
            Path(USER_PRESETS_PATH).parent.mkdir(parents=True, exist_ok=True)
            Path(LEGACY_PRESETS_PATH).replace(USER_PRESETS_PATH)
        except OSError:
            shutil.copy2(LEGACY_PRESETS_PATH, USER_PRESETS_PATH)

    if not os.path.exists(USER_PRESETS_PATH):
        try:
            with open(DEFAULT_PRESETS_PATH, "r", encoding="utf-8") as f:
                defaults = json.load(f)
        except FileNotFoundError:
            defaults = {"default": {"presets": []}}

        with open(USER_PRESETS_PATH, "w", encoding="utf-8") as f:
            json.dump(defaults, f, indent=2)

        return defaults

    with open(USER_PRESETS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_presets(data: dict) -> None:
    with open(USER_PRESETS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ==========================
#  Plex Helpers
# ==========================
def plex_headers() -> Dict[str, str]:
    return {"X-Plex-Token": settings.PLEX_TOKEN} if settings.PLEX_TOKEN else {}


def resolve_library_id(name) -> str:
    """Resolve library section name to id (Plex)"""
    # Be defensive: allow int/None/empty and normalize to a string
    if name is None or name == "":
        return "1"
    name_str = str(name).strip()
    if not name_str:
        return "1"
    if name_str.isdigit():
        return name_str

    if not settings.PLEX_URL:
        # No Plex configured (server-less, or Jellyfin/Emby only): nothing to ask.
        return "1"
    url = f"{settings.PLEX_URL}/library/sections"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=8)
        r.raise_for_status()
        root = ET.fromstring(r.text)
        logger.debug("[PLEX] Resolved sections from %s", url)
    except Exception as e:
        logger.warning("[PLEX] Failed to resolve sections from %s: %s", url, e)
        return "1"

    for directory in root.findall(".//Directory"):
        if (directory.get("title") or "").strip().lower() == name_str.lower():
            return directory.get("key")

    return "1"


def resolve_library_ids(names: List[str]) -> List[str]:
    ids = []
    seen = set()
    for n in names:
        lib_id = resolve_library_id(n)
        if lib_id not in seen:
            ids.append(lib_id)
            seen.add(lib_id)
    return ids


PLEX_MOVIE_LIB_IDS = resolve_library_ids(settings.PLEX_MOVIE_LIBRARY_NAMES)
PLEX_DEFAULT_MOVIE_LIB_ID = PLEX_MOVIE_LIB_IDS[0] if PLEX_MOVIE_LIB_IDS else "1"


# --- Fetch Plex Movies ---
def get_plex_movies(library_ids: Optional[List[str]] = None):
    from .schemas import Movie

    # Prefer runtime-updated settings attribute over the module-level constant
    # (module-level is resolved once at startup; new users save libraries during onboarding
    # which updates settings.PLEX_MOVIE_LIB_IDS via _apply_runtime_settings, not the constant)
    lib_ids = library_ids or getattr(settings, "PLEX_MOVIE_LIB_IDS", None) or PLEX_MOVIE_LIB_IDS or []
    out: List[Movie] = []

    for lib_id in lib_ids:
        url = f"{settings.PLEX_URL}/library/sections/{lib_id}/all?type=1"
        try:
            r = plex_session.get(url, headers=plex_headers(), timeout=6)
            r.raise_for_status()
            logger.debug("[PLEX] GET %s -> %s", url, r.status_code)
        except Exception as e:
            logger.warning("[PLEX] Unreachable while listing movies for library %s: %s", lib_id, e)
            continue

        root = ET.fromstring(r.text)
        for video in root.findall(".//Video"):
            key = video.get("ratingKey")
            title = video.get("title") or ""
            year = video.get("year")
            added_at = video.get("addedAt")
            edition_title = video.get("editionTitle")  # e.g., "Director's Cut", "Extended Edition"

            out.append(
                Movie(
                    key=key,
                    title=title,
                    year=int(year) if year else None,
                    addedAt=int(added_at) if added_at else None,
                    library_id=lib_id,
                    edition=edition_title or None,
                )
            )

    logger.debug("[PLEX] Loaded %d movies from %d libraries (%s)", len(out), len(lib_ids), ",".join(lib_ids))
    try:
        cache.refresh_from_list(out)
    except (sqlite3.Error, AttributeError) as e:
        logger.debug("[CACHE] refresh_from_list failed: %s", e, exc_info=True)
    return out


def extract_tmdb_id_from_metadata(xml_text: str) -> Optional[int]:
    import re
    if xml_text.startswith("<html"):
        return None

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        logger.debug("Failed to parse XML metadata: %s", e)
        return None

    tmdb_ids: List[int] = []
    imdb_id = None
    for g in root.findall(".//Guid"):
        gid = g.get("id") or ""
        match = re.search(r"(?:tmdb|themoviedb)://(\d+)", gid)
        if match and int(match.group(1)) not in tmdb_ids:
            tmdb_ids.append(int(match.group(1)))
        imdb = re.search(r"imdb://(tt\d+)", gid)
        if imdb and not imdb_id:
            imdb_id = imdb.group(1)
    if len(tmdb_ids) > 1:
        return _pick_tmdb_id(tmdb_ids, imdb_id)
    return tmdb_ids[0] if tmdb_ids else None


# (tmdb ids, imdb id) -> chosen id, so a scan doesn't ask TMDb again for every item.
_TMDB_PICKS: Dict[tuple, int] = {}


def _pick_tmdb_id(tmdb_ids: List[int], imdb_id: Optional[str]) -> int:
    """Plex sometimes attaches two TMDb ids to one item (e.g. an old entry for
    the film's working title plus the real one). Use the one TMDb itself
    links to the item's IMDb id; without an IMDb id or a match, keep the
    first, as before."""
    key = (tuple(tmdb_ids), imdb_id)
    if key in _TMDB_PICKS:
        return _TMDB_PICKS[key]
    chosen = tmdb_ids[0]
    if imdb_id:
        # v2.2.0-beta.12: a choice made without TMDb (no API key yet, as in the
        # first scan of the setup wizard, or TMDb unreachable) is only a guess:
        # don't remember it, so the next scan checks again.
        if not settings.TMDB_API_KEY:
            return chosen
        try:
            from .tmdb_client import find_tmdb_ids_by_imdb
            matches = [i for i in find_tmdb_ids_by_imdb(imdb_id) if i in tmdb_ids]
            if matches:
                chosen = matches[0]
        except Exception as e:
            logger.debug("[TMDB] Couldn't check IMDb %s against TMDb ids %s: %s", imdb_id, tmdb_ids, e)
            return chosen
    logger.info("[TMDB] Plex lists several TMDb ids %s (IMDb %s); using %s", tmdb_ids, imdb_id or "none", chosen)
    _TMDB_PICKS[key] = chosen
    return chosen


def extract_tvdb_id_from_metadata(xml_text: str) -> Optional[int]:
    import re
    if xml_text.startswith("<html"):
        return None

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        logger.debug("Failed to parse XML metadata for TVDB: %s", e)
        return None

    for g in root.findall(".//Guid"):
        gid = g.get("id") or ""
        match = re.search(r"(?:tvdb|thetvdb)://(\d+)", gid)
        if match:
            return int(match.group(1))
    return None


def extract_media_info_from_metadata(xml_text: str) -> Dict[str, str]:
    """
    Extract media stream info from Plex metadata XML.
    Returns a dict suitable for overlay metadata and DB caching.

    Extracted fields:
        video_resolution  — from <Media videoResolution="1080">
        video_codec       — from <Media videoCodec="h264">
        audio_codec       — from <Media audioCodec="aac">
        audio_channels    — from <Media audioChannels="2">
        audio_language    — from first <Stream streamType="2"> languageTag or language
        edition           — from <Video editionTitle="..."> or <Movie editionTitle="...">

    For TV shows at the series level there is no <Media>, so this may return
    an empty dict.  Callers should treat missing keys as "not available".
    """
    if not xml_text or xml_text.startswith("<html"):
        return {}

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return {}

    # Pick the first <Media> element (highest quality stream Plex returns first)
    media = root.find(".//Media")
    if media is None:
        return {}

    info: Dict[str, str] = {}
    vr = media.get("videoResolution")
    if vr:
        info["video_resolution"] = vr.lower()
    vc = media.get("videoCodec")
    if vc:
        info["video_codec"] = vc.lower()
    ac = media.get("audioCodec")
    if ac:
        info["audio_codec"] = ac.lower()
    ach = media.get("audioChannels")
    if ach:
        info["audio_channels"] = ach

    # Audio language from first audio stream (streamType="2")
    for stream in media.iter("Stream"):
        if stream.get("streamType") == "2":
            lang = stream.get("languageTag") or stream.get("language")
            if lang:
                info["audio_language"] = lang.lower()
            break

    # Edition from the parent Video/Movie/Directory element
    for tag in ("Video", "Movie", "Directory"):
        item = root.find(f".//{tag}")
        if item is not None:
            edition = item.get("editionTitle")
            if edition:
                info["edition"] = edition
            break

    return info


_API_USER_AGENT: Optional[str] = None


def api_user_agent() -> str:
    """User-Agent for Simposter's own API calls (MDBList, TMDb, Fanart.tv,
    TVDB...), so services show "Simposter/<version>" instead of
    "python-requests"."""
    global _API_USER_AGENT
    if _API_USER_AGENT is None:
        try:
            from .api.version_info import get_current_version
            version = str(get_current_version() or "").lstrip("v") or "1"
        except Exception:
            version = "1"
        _API_USER_AGENT = f"Simposter/{version} (+https://github.com/PJGitHub9/Simposter)"
    return _API_USER_AGENT


def _resolution_rank(value: Optional[str]) -> int:
    """Order resolutions so the best can be picked: 8k > 4k > 1440 > 1080 > 720 > SD."""
    v = str(value or "").strip().lower().rstrip("p")
    if not v:
        return 0
    if v.endswith("k"):
        try:
            return {8: 7, 4: 6, 2: 4}.get(int(v[:-1]), 4)
        except ValueError:
            return 0
    if v == "sd":
        return 1
    try:
        n = int(v)
    except ValueError:
        return 0
    return 7 if n >= 4320 else 6 if n >= 2160 else 5 if n >= 1440 else 4 if n >= 1080 else 3 if n >= 720 else 2 if n >= 576 else 1


def best_media_info(infos: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A show's or season's media info: the highest-resolution episode's (more
    audio channels breaks a tie). Like Kometa, which treats a show as 4K when
    any of its episodes is."""
    best: Dict[str, Any] = {}
    best_key = (-1, -1)
    for info in infos or []:
        if not info:
            continue
        try:
            channels = int(float(info.get("audio_channels") or 0))
        except (TypeError, ValueError):
            channels = 0
        key = (_resolution_rank(info.get("video_resolution")), channels)
        if key > best_key:
            best, best_key = info, key
    return dict(best)


def _media_element_info(media) -> Dict[str, str]:
    info: Dict[str, str] = {}
    for attr, field in (("videoResolution", "video_resolution"), ("videoCodec", "video_codec"),
                        ("audioCodec", "audio_codec")):
        val = media.get(attr)
        if val:
            info[field] = val.lower()
    if media.get("audioChannels"):
        info["audio_channels"] = media.get("audioChannels")
    for stream in media.iter("Stream"):
        if stream.get("streamType") == "2":
            lang = stream.get("languageTag") or stream.get("language")
            if lang:
                info["audio_language"] = lang.lower()
            break
    return info


def extract_episode_media_infos(xml_text: str) -> List[tuple]:
    """[(season_rating_key, info)] for every episode in a Plex episode list
    (/allLeaves or a season's /children); an episode with several versions
    counts as its best one."""
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return []
    out = []
    for video in root.iter("Video"):
        infos = [_media_element_info(m) for m in video.findall("Media")]
        out.append((video.get("parentRatingKey"), best_media_info(infos)))
    return out


def plex_show_media_info(rating_key: str, season: bool = False) -> Dict[str, Any]:
    """Best-episode media info for a Plex show (or season), fetched live. Shows
    and seasons have no file of their own, so Plex returns no <Media> for them.
    Returns {"show": info, "seasons": {season_key: info}}."""
    path = "children" if season else "allLeaves"
    r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{rating_key}/{path}",
                         headers=plex_headers(), timeout=20)
    r.raise_for_status()
    episodes = extract_episode_media_infos(r.text)
    by_season: Dict[str, list] = {}
    for season_key, info in episodes:
        if season_key:
            by_season.setdefault(str(season_key), []).append(info)
    return {
        "show": best_media_info([info for _, info in episodes]),
        "seasons": {k: best_media_info(v) for k, v in by_season.items()},
    }


def get_plex_media_info(rating_key: str) -> Dict[str, str]:
    """Return media stream info for *rating_key*, using DB cache when available."""
    # 1. Check cache first. The library scan stores only the edition (it's in
    #    Plex's listing), so a row without stream details isn't a hit: fetch the
    #    rest, or 4K/codec/audio overlays would be skipped.
    cached: Dict[str, str] = {}
    try:
        from . import database as db
        cached = db.get_cached_media_info(rating_key) or {}
        if any(cached.get(k) for k in _STREAM_FIELDS):
            logger.debug("[PLEX] Media info cache hit for %s: %s", rating_key, cached)
            return cached
    except Exception:
        pass  # DB not available yet or import error
    info = _fetch_plex_media_info(rating_key)
    if cached and not info:
        return cached
    return {**cached, **info} if info else info


_STREAM_FIELDS = ("video_resolution", "video_codec", "audio_codec", "audio_channels")


def _fetch_plex_media_info(rating_key: str) -> Dict[str, str]:

    # 2. Fetch from Plex and cache the result (only for a Plex item; a
    #    Jellyfin/Emby item's media info comes from its scan)
    try:
        from . import database as db
        if not settings.PLEX_URL or db.get_server_id_for_rating_key(str(rating_key)) != "plex-1":
            return {}
    except Exception:
        pass
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
        info = extract_media_info_from_metadata(r.text)
        if not info:
            # A show or season has no file of its own: use its best episode's.
            kind = ""
            try:
                node = ET.fromstring(r.text).find("Directory")
                kind = (node.get("type") if node is not None else "") or ""
            except Exception:
                pass
            if kind in ("show", "season"):
                from . import database as db
                result = plex_show_media_info(rating_key, season=kind == "season")
                info = result["show"]
                if kind == "show":
                    if info:
                        db.update_tv_media_info(rating_key, info.get("video_resolution"), info.get("audio_codec"),
                                                info.get("audio_channels"), video_codec=info.get("video_codec"),
                                                audio_language=info.get("audio_language"))
                    db.set_season_media_info("plex-1", rating_key, result["seasons"])
                elif info:
                    db.set_season_media_info("plex-1", None, {str(rating_key): info})
                return info
        if info:
            try:
                from . import database as db
                # Try movie first, then TV
                db.update_movie_media_info(
                    rating_key,
                    info.get("video_resolution"),
                    info.get("audio_codec"),
                    info.get("audio_channels"),
                    video_codec=info.get("video_codec"),
                    audio_language=info.get("audio_language"),
                    edition=info.get("edition"),
                )
                db.update_tv_media_info(
                    rating_key,
                    info.get("video_resolution"),
                    info.get("audio_codec"),
                    info.get("audio_channels"),
                    video_codec=info.get("video_codec"),
                    audio_language=info.get("audio_language"),
                    edition=info.get("edition"),
                )
            except Exception:
                pass  # Non-critical
        return info
    except Exception as e:
        logger.debug("[PLEX] Failed to fetch media info for %s: %s", rating_key, e)
        return {}


def inject_plex_media_metadata(
    render_options: Dict[str, Any],
    rating_key: Optional[str],
    *,
    tmdb_id: Optional[Any] = None,
    is_tv: Optional[bool] = None,
    plex_xml_text: Optional[str] = None,
    log_prefix: str = "",
) -> Dict[str, Any]:
    """Fetch Plex media info (resolution/codec/audio/edition) for *rating_key*
    and merge it into render_options["metadata"], plus inject tmdb_id/media_type
    for studio/streaming-platform badge resolution.

    This is the single consolidated version of a pattern that used to be
    duplicated, nearly byte-for-byte, across preview.py, batch.py (x2), save.py,
    and plexsend.py — see CLAUDE.md Quirk #56. (overlay_config.py's
    /overlay-preview-metadata endpoint calls get_plex_media_info()/
    get_movie_tmdb_id() too, but builds a standalone response dict rather than
    injecting into render options, so it's a different consumer of those two
    primitives, not a copy of this pattern — deliberately left untouched.)

    Callers that already know tmdb_id/is_tv (batch.py, preview.py always do)
    should pass them to skip an extra Plex fetch. Callers that already have the
    raw metadata XML in hand (plexsend.py, from its own title/year lookup)
    should pass plex_xml_text to derive tmdb_id/is_tv from it instead of
    re-fetching. If neither is given but rating_key is, this fetches metadata
    once and derives both from it (save.py's case — this also replaces that
    call site's own redundant second fetch-and-parse for the same purpose).

    Mutates render_options in place and returns it for convenient chaining.
    """
    if not rating_key:
        return render_options

    # The overlay engine looks up this item's stored file paths by rating_key
    # (filename conditions, Kometa's filepath.regex).
    render_options["metadata"] = {**(render_options.get("metadata") or {}), "rating_key": str(rating_key)}

    plex_media = get_plex_media_info(rating_key)
    if plex_media:
        existing_meta = render_options.get("metadata") or {}
        render_options["metadata"] = {**existing_meta, **plex_media}
        logger.debug("%sInjected Plex media info for rating_key=%s: %s", log_prefix, rating_key, plex_media)

    resolved_tmdb_id = tmdb_id
    resolved_is_tv = is_tv

    # A Jellyfin/Emby item (or no Plex at all): the ids are already in the scan
    # cache, and a Plex lookup would only fail.
    if (resolved_tmdb_id is None or resolved_is_tv is None) and plex_xml_text is None:
        try:
            from . import database as db
            if not settings.PLEX_URL or db.get_server_id_for_rating_key(str(rating_key)) != "plex-1":
                cached_tmdb, _cached_tvdb = db.get_ids_for_rating_key(str(rating_key))
                if resolved_tmdb_id is None and cached_tmdb:
                    resolved_tmdb_id = cached_tmdb
                if resolved_is_tv is None:
                    with db.get_db() as conn:
                        resolved_is_tv = conn.execute(
                            "SELECT 1 FROM tv_cache WHERE rating_key = ? LIMIT 1", (str(rating_key),)
                        ).fetchone() is not None
        except Exception as e:
            logger.debug("%sCached id lookup failed for %s: %s", log_prefix, rating_key, e)

    if (resolved_tmdb_id is None or resolved_is_tv is None) and settings.PLEX_URL:
        xml_text = plex_xml_text
        if xml_text is None:
            try:
                r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{rating_key}", headers=plex_headers(), timeout=5)
                if r.ok:
                    xml_text = r.text
            except Exception as e:
                logger.debug("%sFailed to fetch metadata for tmdb_id/is_tv: %s", log_prefix, e)

        if xml_text:
            if resolved_tmdb_id is None:
                resolved_tmdb_id = extract_tmdb_id_from_metadata(xml_text)
            if resolved_is_tv is None:
                try:
                    resolved_is_tv = ET.fromstring(xml_text).find(".//Directory") is not None
                except ET.ParseError:
                    resolved_is_tv = None

    if resolved_tmdb_id:
        render_options.setdefault("metadata", {})
        render_options["metadata"]["tmdb_id"] = resolved_tmdb_id
        render_options["metadata"]["media_type"] = "tv" if resolved_is_tv else "movie"
        logger.debug("%sInjected tmdb_id=%s media_type=%s for studio/streaming badge resolution", log_prefix, resolved_tmdb_id, render_options["metadata"]["media_type"])

    return render_options


def get_movie_tmdb_id(rating_key: str) -> Optional[int]:
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"

    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
        logger.debug("[PLEX] GET %s -> %s", url, r.status_code)
    except Exception as e:
        logger.warning("[PLEX] Failed to fetch metadata for %s: %s", rating_key, e)
        return None

    tmdb_id = extract_tmdb_id_from_metadata(r.text)
    try:
        cache.update_tmdb(rating_key, tmdb_id)
    except (sqlite3.Error, AttributeError) as e:
        logger.debug("[CACHE] update_tmdb failed: %s", e, exc_info=True)

    # Piggyback: extract and cache media info from the same response
    try:
        media_info = extract_media_info_from_metadata(r.text)
        if media_info:
            from . import database as db
            db.update_movie_media_info(
                rating_key,
                media_info.get("video_resolution"),
                media_info.get("audio_codec"),
                media_info.get("audio_channels"),
                video_codec=media_info.get("video_codec"),
                audio_language=media_info.get("audio_language"),
                edition=media_info.get("edition"),
            )
    except Exception as e:
        logger.debug("[CACHE] media info update failed: %s", e)

    return tmdb_id


# ==========================================================================
# {folder} template variable support
# ==========================================================================
# Resolves the REAL on-disk folder name for a movie, straight from Plex's own
# knowledge of the media file path -- independent of whichever metadata
# language/title Plex happens to be displaying. Works regardless of which tool
# (Radarr, manual import, etc.) originally created the folder, since Plex
# always reflects the true filesystem structure.
def extract_folder_name_from_metadata(xml_text: str) -> Optional[str]:
    """Extract the parent folder name of the video file from Plex metadata XML
    (real on-disk path, e.g. 'Before Sunrise (1995)')."""
    if not xml_text or xml_text.startswith("<html"):
        return None
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None

    part = root.find(".//Part")
    if part is None:
        return None
    file_path = part.get("file")
    if not file_path:
        return None

    clean_path = file_path.replace("\\", "/").rstrip("/")
    segments = clean_path.split("/")
    # Require the file to sit inside its own per-title subfolder, i.e. at least two
    # directory levels above the filename (.../<library-root>/<title-folder>/<file>).
    # Flat libraries (.../<library-root>/<file>.mkv, no per-movie subfolder) would
    # otherwise resolve segments[-2] to the shared library-root folder name (e.g.
    # "movies") for every item, silently colliding every movie's {folder} onto the
    # same save path instead of falling back to {title} as intended.
    if len(segments) >= 4:
        return segments[-2]
    return None


def extract_media_paths_from_metadata(xml_text: str) -> List[str]:
    """Every media file path in a Plex /library/metadata/{key} response.

    Movies: one <Part file> per version (a movie with 4K + 1080p copies has two).
    Shows: no <Part> at this level, so the show folder(s) from <Location path>.
    Used by overlay conditions that match on the file name (Kometa's
    filepath.regex). Returns [] on any parse failure."""
    if not xml_text or xml_text.startswith("<html"):
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    paths = [p.get("file") for p in root.findall(".//Part") if p.get("file")]
    if not paths:
        paths = [loc.get("path") for loc in root.findall(".//Location") if loc.get("path")]
    seen = set()
    return [p for p in paths if not (p in seen or seen.add(p))]


def get_movie_folder_name(rating_key: str) -> Optional[str]:
    """Fetch the real on-disk folder name for this rating_key.

    Returns None for TV shows/seasons (no <Part> at that metadata level) or on
    any lookup failure -- callers should fall back to {title} in that case,
    which apply_save_location_variables() in save_paths.py already does."""
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
    except Exception as e:
        logger.debug("[PLEX] Failed to fetch metadata for folder name %s: %s", rating_key, e)
        return None
    return extract_folder_name_from_metadata(r.text)


def extract_show_folder_name_from_episode_metadata(xml_text: str) -> Optional[str]:
    """Extract the show-level parent folder name from an EPISODE's Plex metadata
    XML. Handles TWO structures: Show/Season NN/episode.ext (most shows, goes
    up 3 levels), or Show/episode.ext (no season subfolder, goes up 2 levels)
    -- detected by checking if the immediate parent looks like a season folder."""
    if not xml_text or xml_text.startswith("<html"):
        return None
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None

    part = root.find(".//Part")
    if part is None:
        return None
    file_path = part.get("file")
    if not file_path:
        return None

    clean_path = file_path.replace("\\", "/").rstrip("/")
    segments = [s for s in clean_path.split("/") if s]

    if len(segments) < 2:
        return None

    parent = segments[-2]
    is_season_folder = bool(re.match(r'^(season\s*\d+|specials?)$', parent, re.IGNORECASE))

    if is_season_folder:
        if len(segments) < 3:
            return None
        return segments[-3]
    else:
        return parent


def get_show_folder_name(rating_key: str) -> Optional[str]:
    """Fetch the real on-disk folder name for a TV show's rating_key.

    Unlike movies, a show's own metadata has no <Part> element (only episodes
    do), so this first fetches the show's episode list and uses the first
    episode found to derive the parent show folder.

    Returns None if the show has no episodes yet, or on any lookup failure --
    callers should fall back to {title} in that case, same as movies."""
    episodes_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/allLeaves"
    try:
        r = plex_session.get(episodes_url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
    except Exception as e:
        logger.debug("[PLEX] Failed to fetch episode list for show folder name %s: %s", rating_key, e)
        return None

    try:
        root = ET.fromstring(r.text)
    except ET.ParseError:
        return None

    first_episode = root.find(".//Video")
    if first_episode is None:
        return None
    episode_rating_key = first_episode.get("ratingKey")
    if not episode_rating_key:
        return None

    episode_url = f"{settings.PLEX_URL}/library/metadata/{episode_rating_key}"
    try:
        r2 = plex_session.get(episode_url, headers=plex_headers(), timeout=6)
        r2.raise_for_status()
    except Exception as e:
        logger.debug("[PLEX] Failed to fetch episode metadata for show folder name %s: %s", rating_key, e)
        return None

    return extract_show_folder_name_from_episode_metadata(r2.text)


def get_media_folder_name(rating_key: str, is_tv: bool = False) -> Optional[str]:
    """Single entry point for {folder} resolution -- routes to get_show_folder_name()
    for TV shows or get_movie_folder_name() for movies. Callers should use this
    instead of calling get_movie_folder_name() directly, so TV shows also get
    a resolved {folder} instead of always falling back to {title}.

    Behavior for movies is byte-identical to calling get_movie_folder_name()
    directly (this just forwards to it) -- no change to existing behavior.

    Server-aware at THIS single entry point rather than requiring every
    caller to check first: get_show_folder_name()/get_movie_folder_name()
    are both unconditionally Plex-only (a live Plex metadata fetch), always
    doomed for a Jellyfin/Emby-sourced rating_key. Several callers (batch.py's
    two closures) already guard this themselves at the call site, but that
    pattern doesn't scale -- save.py's own direct call had no such guard and
    silently paid for a doomed fetch on every "Save to Disk" of a Jellyfin
    item whenever Plex happened to be configured-but-unreachable. Checking
    once, here, protects every current and future caller uniformly."""
    try:
        from . import database as db
        if db.get_server_id_for_rating_key(rating_key) != "plex-1":
            return None
    except Exception:
        pass  # DB not available yet or lookup failed -- fall through to the original behavior
    if is_tv:
        return get_show_folder_name(rating_key)
    return get_movie_folder_name(rating_key)


def get_library_section_id(rating_key: str) -> Optional[str]:
    """
    Fetch metadata for a rating_key and return the librarySectionID if present.
    Works for movies, TV shows, and seasons.
    """
    url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
    try:
        r = plex_session.get(url, headers=plex_headers(), timeout=6)
        r.raise_for_status()
        root = ET.fromstring(r.text)

        # Try Video (movies, episodes), Directory (TV shows, seasons), or any child element
        for element in root.iter():
            if element.tag in ("Video", "Directory"):
                lib_id = element.get("librarySectionID") or element.get("librarySectionId")
                if lib_id:
                    return lib_id
    except Exception as e:
        logger.debug("[PLEX] Failed to resolve librarySectionID for %s: %s", rating_key, e)
    return None


def find_rating_key_by_title_year(title: str, year: Optional[int], library_ids: Optional[List[str]] = None):
    movies = get_plex_movies(library_ids=library_ids)
    title_norm = title.lower().strip()

    for m in movies:
        if m.title.lower().strip() == title_norm:
            if year is None or m.year == year:
                logger.debug("[PLEX] Matched title/year '%s' (%s) -> rating_key=%s", title, year, m.key)
                return m.key

    logger.warning("[PLEX] Could not match '%s' (%s) to a rating_key", title, year)
    return None


def plex_remove_label(rating_key: str, label: str, content_type: Optional[str] = None):
    """Attempts 3 different Plex label removal methods. Works for movies, TV shows, and seasons.

    content_type (1=movie, 2=show, 3=season, 4=episode): pass this when the caller has
    already fetched this item's metadata moments earlier (e.g. api_plex_send() parses it
    for {title}/{year} substitution first) so this function doesn't re-fetch the exact
    same metadata a second time just to re-derive a value the caller already has.
    """

    if not label:
        return

    # Resolve library for this item (fallback to default)
    lib_id = get_library_section_id(rating_key) or PLEX_DEFAULT_MOVIE_LIB_ID

    if content_type is None:
        # Detect content type (1=movie, 2=show, 3=season, 4=episode)
        # Try to determine from metadata
        content_type = "1"  # Default to movie
        try:
            metadata_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
            r = plex_session.get(metadata_url, headers=plex_headers(), timeout=5)
            if r.status_code == 200:
                root = ET.fromstring(r.text)
                # Check for Directory (TV show/season) vs Video (movie/episode)
                if root.find(".//Directory[@type='show']") is not None:
                    content_type = "2"  # TV show
                elif root.find(".//Directory[@type='season']") is not None:
                    content_type = "3"  # Season
                elif root.find(".//Video[@type='episode']") is not None:
                    content_type = "4"  # Episode
                # Otherwise stays as "1" for movie
        except Exception:
            pass  # Use default type if detection fails

    # Method 1: Use library sections endpoint with detected type
    try:
        url = f"{settings.PLEX_URL}/library/sections/{lib_id}/all"
        params = {"type": content_type, "id": rating_key, "label[].tag.tag-": label}
        r = plex_session.put(url, headers=plex_headers(), params=params, timeout=8)
        if r.status_code in (200, 204):
            logger.debug("[PLEX] Removed label via sections endpoint rating_key=%s label=%s type=%s", rating_key, label, content_type)
            return
    except (requests.RequestException, requests.Timeout) as e:
        logger.debug("[PLEX] Method 1 failed: %s", e)

    # Method 2: Use metadata/labels endpoint (type-agnostic, most reliable)
    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/labels"
        params = {"tag.tag": label, "tag.type": "label"}
        r = plex_session.delete(url, headers=plex_headers(), params=params, timeout=8)
        if r.status_code in (200, 204):
            logger.debug("[PLEX] Removed label via metadata/labels rating_key=%s label=%s", rating_key, label)
            return
    except (requests.RequestException, requests.Timeout) as e:
        logger.debug("[PLEX] Method 2 failed: %s", e)

    # Method 3: Use metadata PUT with detected type
    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        params = {"label[].tag.tag-": label, "type": content_type}
        r = plex_session.put(url, headers=plex_headers(), params=params, timeout=8)
        logger.debug("[PLEX] Attempted label removal via metadata PUT rating_key=%s label=%s type=%s status=%s", rating_key, label, content_type, r.status_code)
    except (requests.RequestException, requests.Timeout) as e:
        logger.debug("[PLEX] Method 3 failed: %s", e)


def get_label_to_add() -> str:
    """Reads Settings → Library groups's "Label to add after sending" fresh from the DB (not
    the pydantic `settings` object — that one is only kept in sync for a handful of fields
    by `_apply_runtime_settings()`, and `labelToAdd` isn't among them, matching how
    plexsend.py/scheduler.py already read `webhookAutoLabels` fresh from
    db.get_ui_settings() rather than trusting a possibly-stale `settings.*` attribute)."""
    try:
        from . import database as db
        ui = db.get_ui_settings() or {}
        return (ui.get("automation", {}) or {}).get("labelToAdd", "") or ""
    except Exception:
        return ""


def plex_add_label(rating_key: str, label: str, content_type: Optional[str] = None):
    """Adds a label to a Plex item after a poster is sent.

    This is NOT symmetric with plex_remove_label() above, despite looking like it should
    be — found the hard way, via a live-tested v1.6.77 attempt that used the same
    `label[].tag.tag+`/`tag.tag-` diff-syntax pattern for both directions. Real-world
    logs showed the `+` variant returning a clean 200/204 on every attempt while never
    actually attaching the label (confirmed by re-fetching and checking), and the
    `/library/metadata/{id}/labels` sub-endpoint (which supports DELETE for removal)
    404s on PUT — it has no add equivalent. Plex's tag-diff query syntax only supports
    *removing* a value from a multi-value field this way; there's no matching "append one
    value" operator despite `-` implying `+` should exist too.

    The actual correct approach (matching what python-plexapi's `_edit_tags()` does for
    non-remove edits) is to send the *complete* desired label list as indexed params —
    `label[0].tag.tag=A&label[1].tag.tag=B&...` — which replaces the field outright, plus
    `label.locked=1` so Plex doesn't let its metadata agent silently overwrite the edit on
    a future refresh. So this fetches the item's current labels first and PUTs back
    (existing + new), not just the new one — a partial list would silently wipe out any
    labels that aren't part of this workflow (e.g. `4k`, a personal rating tag, etc.).

    This is a distinct feature from `defaultLabelsToRemove`/`webhookAutoLabels` — those
    exist to strip a label an external tool (Kometa, a Radarr/Sonarr custom format) applies
    *before* Simposter runs, so Simposter doesn't keep reprocessing an already-handled item.
    `labelToAdd` (Settings → Library groups) is the opposite direction: an optional label
    Simposter applies *after* successfully sending, purely so a user can see at a glance
    (or filter/smart-collection on) which Plex items got a Simposter-generated poster.
    """
    if not label:
        return

    existing_labels: List[str] = []
    try:
        metadata_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        r = plex_session.get(metadata_url, headers=plex_headers(), timeout=5)
        if r.status_code == 200:
            root = ET.fromstring(r.text)
            if content_type is None:
                content_type = "1"
                if root.find(".//Directory[@type='show']") is not None:
                    content_type = "2"
                elif root.find(".//Directory[@type='season']") is not None:
                    content_type = "3"
                elif root.find(".//Video[@type='episode']") is not None:
                    content_type = "4"
            for lbl_el in root.findall(".//Label"):
                tag = (lbl_el.get("tag") or "").strip()
                if tag:
                    existing_labels.append(tag)
    except Exception as e:
        logger.warning("[PLEX] Could not fetch existing labels for rating_key=%s before adding '%s': %s", rating_key, label, e)

    if content_type is None:
        content_type = "1"

    if label.strip().lower() in (t.lower() for t in existing_labels):
        logger.debug("[PLEX] Label '%s' already present on rating_key=%s, nothing to add", label, rating_key)
        return

    full_labels = existing_labels + [label]
    params: Dict[str, Any] = {"type": content_type, "label.locked": 1}
    for i, tag in enumerate(full_labels):
        params[f"label[{i}].tag.tag"] = tag

    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        r = plex_session.put(url, headers=plex_headers(), params=params, timeout=8)
        logger.info("[PLEX] Add-label rating_key=%s label=%s (kept %d existing) status=%s", rating_key, label, len(existing_labels), r.status_code)
    except (requests.RequestException, requests.Timeout) as e:
        logger.warning("[PLEX] Add-label request failed for rating_key=%s label=%s: %s", rating_key, label, e)
        return

    if r.status_code not in (200, 204):
        logger.warning("[PLEX] Add-label for rating_key=%s label=%s got unexpected status=%s", rating_key, label, r.status_code)
        return

    # Verify — a bare success status isn't proof enough for an add (unlike removal, where
    # it's harmless either way), see this function's docstring for why that bit us before.
    try:
        r2 = plex_session.get(metadata_url, headers=plex_headers(), timeout=5)
        if r2.status_code == 200:
            root2 = ET.fromstring(r2.text)
            now_present = any((el.get("tag") or "").strip().lower() == label.strip().lower() for el in root2.findall(".//Label"))
            if now_present:
                logger.info("[PLEX] Confirmed label '%s' now present on rating_key=%s", label, rating_key)
            else:
                logger.warning("[PLEX] Add-label PUT for rating_key=%s returned %s but label '%s' still isn't present afterward", rating_key, r.status_code, label)
    except Exception as e:
        logger.debug("[PLEX] Could not re-verify label add for rating_key=%s: %s", rating_key, e)


# ==============================================================================
# Poster Render Cache
# Stores the most recently rendered+sent JPEG for each rating_key so that
# webhooks/auto-gen can resend the same poster instead of regenerating.
# ==============================================================================

def _render_cache_path(rating_key: str) -> Path:
    from .kept_files import finished_path   # the mapped /posters folder, or config/cache
    return finished_path("poster_renders", f"{rating_key}.jpg")


# v2.2.0: every send saves the same poster twice (by rating key and by TMDb id).
# The JPEG is now made once, and the second file is a hard link to the first, so
# it takes no extra space. Both files are always replaced, never written into,
# so changing one never changes the other.
import hashlib as _hashlib
import threading as _threading
from collections import OrderedDict as _OrderedDict

_RENDER_LOCK = _threading.Lock()
_SHRUNK: "_OrderedDict[str, bytes]" = _OrderedDict()   # sha256 of a render -> its JPEG
_WRITTEN: "_OrderedDict[str, Path]" = _OrderedDict()   # sha256 of a JPEG -> a file that holds it


def _shrunk_render(img_bytes: bytes) -> bytes:
    from .cache_images import shrink_render  # full-size JPEG 90 (v2.2.0-beta.27)
    key = _hashlib.sha256(img_bytes).hexdigest()
    with _RENDER_LOCK:
        hit = _SHRUNK.get(key)
        if hit is not None:
            _SHRUNK.move_to_end(key)
            return hit
    out = shrink_render(img_bytes)
    with _RENDER_LOCK:
        _SHRUNK[key] = out
        while len(_SHRUNK) > 4:
            _SHRUNK.popitem(last=False)
    return out


def _write_render_file(p: Path, data: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    digest = _hashlib.sha256(data).hexdigest()
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{_threading.get_ident()}.tmp")
    with _RENDER_LOCK:
        other = _WRITTEN.get(digest)
    linked = False
    if other is not None and other != p:
        try:
            if other.stat().st_size == len(data):
                if tmp.exists():
                    tmp.unlink()
                os.link(other, tmp)
                linked = True
        except OSError:
            linked = False
    try:
        if not linked:
            tmp.write_bytes(data)
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    with _RENDER_LOCK:
        _WRITTEN[digest] = p
        while len(_WRITTEN) > 16:
            _WRITTEN.popitem(last=False)


def save_render_cache(rating_key: str, img_bytes: bytes) -> None:
    """Persist rendered poster bytes so they can be resent later."""
    try:
        from .kept_files import write_finished
        data = _shrunk_render(img_bytes)
        write_finished("poster_renders", f"{rating_key}.jpg", lambda p: _write_render_file(p, data))
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to save for %s: %s", rating_key, e)


def load_render_cache(rating_key: str) -> Optional[bytes]:
    """Return previously saved rendered poster bytes, or None."""
    try:
        p = _render_cache_path(rating_key)
        if p.exists():
            return p.read_bytes()
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to load for %s: %s", rating_key, e)
    return None


# ==============================================================================
# Poster Render Cache — keyed by TMDb ID, not rating_key
#
# The cache above is keyed by Plex rating_key, which is exactly the thing that
# changes when Radarr/Sonarr (or a tool like UMTK re-grabbing a trailer/file)
# causes Plex to re-match an item as a "new" library entry — same movie, new
# rating_key. Simposter's own movie_cache is also keyed by rating_key, so a
# rotated rating_key looks indistinguishable from "never processed before,"
# and a poster the user carefully hand-tuned gets silently regenerated from
# scratch. This second cache tracks the most recently sent poster per
# (media_type, tmdb_id, season_index) instead, so a rotated rating_key can
# still find and reuse it.
#
# Age is NOT tracked via file mtime. The grace period is meant to answer
# "how long has it actually been since this title disappeared from the
# library," not "how long since we last rendered its poster" — a movie that's
# sat untouched (and un-re-rendered) for a year shouldn't lose its reuse
# eligibility just because nobody's regenerated its poster recently. That's
# what db.tmdb_last_seen tracks: it's touched on every scan for every
# currently-present item with a known tmdb_id (see movies.py/tv_shows.py scan
# loops), independent of rendering/sending. Staleness here is computed from
# db.get_tmdb_days_since_last_seen(), not Path.stat().st_mtime.
# ==============================================================================

def _render_cache_path_by_tmdb(media_type: str, tmdb_id: int, season_index: Optional[int] = None) -> Path:
    from .kept_files import finished_path
    return finished_path("poster_renders_by_tmdb", _render_name_by_tmdb(media_type, tmdb_id, season_index))


def _render_name_by_tmdb(media_type: str, tmdb_id: int, season_index: Optional[int] = None) -> str:
    season_part = f"_s{season_index}" if season_index is not None else ""
    return f"{media_type}_{tmdb_id}{season_part}.jpg"


def save_render_cache_by_tmdb(media_type: str, tmdb_id: Optional[int], img_bytes: bytes, season_index: Optional[int] = None,
                              info: Optional[dict] = None) -> None:
    """Persist rendered poster bytes under the TMDb ID, so a future rating_key
    rotation for the same title can still find and reuse it. Called alongside
    (not instead of) save_render_cache() at every successful send -- this is
    additive, not a replacement for the existing rating_key-keyed cache."""
    if not tmdb_id:
        return
    try:
        from .kept_files import drop_finished, write_finished
        sub, name = "poster_renders_by_tmdb", _render_name_by_tmdb(media_type, tmdb_id, season_index)
        data = _shrunk_render(img_bytes)
        # What the poster was made with (template/preset, fallback, source), read
        # by the "reuse cached poster" shortcut to decide whether the new item
        # still needs a retry. Removed when not given, so it never describes an
        # older image.
        side = str(Path(name).with_suffix(".json"))
        drop_finished(sub, side)
        write_finished(sub, name, lambda p: _write_render_file(p, data))
        if info:
            import json as _json
            write_finished(sub, side, lambda p: p.write_text(_json.dumps(info), encoding="utf-8"))
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to save by-tmdb cache for %s tmdb_id=%s: %s", media_type, tmdb_id, e)


def load_render_cache_info_by_tmdb(media_type: str, tmdb_id: Optional[int], season_index: Optional[int] = None) -> Optional[dict]:
    """What the by-tmdb cached poster was made with, or None when unknown
    (cached before v1.8.93, or nothing cached)."""
    if not tmdb_id:
        return None
    try:
        import json as _json
        from .kept_files import finished_path
        side = finished_path("poster_renders_by_tmdb",
                             str(Path(_render_name_by_tmdb(media_type, tmdb_id, season_index)).with_suffix(".json")))
        if side.exists():
            return _json.loads(side.read_text(encoding="utf-8"))
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to read by-tmdb cache info for %s tmdb_id=%s: %s", media_type, tmdb_id, e)
    return None


def load_render_cache_by_tmdb(media_type: str, tmdb_id: Optional[int], max_age_days: float, season_index: Optional[int] = None) -> Optional[bytes]:
    """Return previously saved poster bytes for this TMDb ID if one exists and
    the title has been absent no longer than max_age_days (per tmdb_last_seen),
    else None. max_age_days <= 0 always returns None (feature off). If we have
    no last-seen record at all for this key (e.g. cached before this table
    existed), we can't vouch for it being recent, so we don't reuse it --
    err toward a fresh render rather than trusting an unknown-age file."""
    if not tmdb_id or not max_age_days or max_age_days <= 0:
        return None
    try:
        from . import database as db
        p = _render_cache_path_by_tmdb(media_type, tmdb_id, season_index)
        if not p.exists():
            return None
        days_absent = db.get_tmdb_days_since_last_seen(media_type, tmdb_id, season_index)
        if days_absent is None or days_absent > max_age_days:
            return None
        return p.read_bytes()
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to load by-tmdb cache for %s tmdb_id=%s: %s", media_type, tmdb_id, e)
        return None


def purge_stale_render_cache_by_tmdb(max_age_days: float) -> None:
    """Delete both the DB last-seen row and the on-disk cached poster file for
    any (media_type, tmdb_id, season_index) that's been absent from the
    library longer than max_age_days -- "obviously that item has been removed
    for good" territory. Call this once per scan (after tmdb_last_seen has
    been freshly touched for everything still present) rather than on every
    cache read, so a single long scan doesn't repeatedly re-scan the table."""
    if not max_age_days or max_age_days <= 0:
        return
    try:
        from . import database as db
        stale = db.purge_stale_tmdb_last_seen(max_age_days)
        for row in stale:
            try:
                from .kept_files import drop_finished
                name = _render_name_by_tmdb(row["media_type"], row["tmdb_id"], row["season_index"])
                drop_finished("poster_renders_by_tmdb", name)
                drop_finished("poster_renders_by_tmdb", str(Path(name).with_suffix(".json")))
            except Exception as e:
                logger.debug("[RENDER_CACHE] Failed to purge by-tmdb cache file for %s: %s", row, e)
        if stale:
            logger.info("[RENDER_CACHE] Purged %d stale by-tmdb cache entr%s (absent > %s days)",
                        len(stale), "y" if len(stale) == 1 else "ies", max_age_days)
    except Exception as e:
        logger.debug("[RENDER_CACHE] Failed to purge stale by-tmdb cache: %s", e)


def get_reuse_cached_poster_days() -> float:
    """Reads Settings → New titles's "Reuse Cached Poster For (days)" fresh from
    the DB. 0 (default) disables the feature entirely -- every item is always
    freshly rendered, matching pre-existing behavior."""
    try:
        from . import database as db
        ui = db.get_ui_settings() or {}
        val = (ui.get("automation", {}) or {}).get("reuseCachedPosterDays", 0)
        return float(val or 0)
    except Exception:
        return 0.0


def normalize_collection_title(name: str) -> str:
    """Strips a trailing " Collection" (case-insensitive) and lowercases/trims
    for fuzzy-matching a collection's name across servers/sources. Extracted
    from movies.py's _best_collection_match() (originally built to match a
    plain Plex collection title against TMDb's own "X Collection"-suffixed
    search results) into a shared, module-level function so database.py's
    cross-server collection dedup (get_cached_collections_multi(), Quirk
    #130's follow-up) can reuse the identical normalization instead of a
    second, driftable copy. User-reported directly, confirming the same
    pattern applies a second place: "i think jellyfin adds 'collection' to
    the end of the collection name whereas plex doesnt" -- e.g. Plex's "Marvel
    Cinematic Universe" vs. Jellyfin's "Marvel Cinematic Universe Collection"
    for what is, in the real world, the exact same collection."""
    n = (name or "").strip().lower()
    if n.endswith(" collection"):
        n = n[: -len(" collection")]
    return n.strip()


def get_library_group_for(server_id: str, library_id: str, media_type: str) -> Optional[dict]:
    """Finds and returns the whole LibraryGroup a (server_id, library_id) pair
    belongs to (Quirk #62/#64), or None if it's in no group at all. The shared
    lookup behind get_library_group_members()/get_library_group_preferred_server()
    below -- both just pick a different field off the same group, so this is
    the one place that actually reads `libraryGroups`."""
    try:
        from . import database as db, run_cache

        def _find() -> Optional[dict]:
            ui = db.get_ui_settings() or {}
            groups = ui.get("libraryGroups") or []
            for group in groups:
                if group.get("mediaType") != media_type:
                    continue
                members = group.get("members") or []
                if any(m.get("serverId") == server_id and m.get("libraryId") == str(library_id) for m in members):
                    return group
            return None

        # v2.2.0-beta.33: once per Overlay Refresh run (run_cache); a copy each
        # time, since callers may change the group they get.
        return run_cache.get_or_load(("library_group_for", server_id, str(library_id), media_type), _find,
                                     copy=True)
    except Exception as e:
        logger.debug("[LIBRARY_GROUP] Failed to resolve group for %s/%s (%s): %s", server_id, library_id, media_type, e)
        return None


def get_library_group_members(server_id: str, library_id: str, media_type: str) -> Optional[List[tuple]]:
    """Given a (server_id, library_id) pair (a Plex library_id in every real
    caller today), returns every member of its LibraryGroup as a
    (server_id, library_id) tuple list -- including the pair passed in -- IF
    that group has more than one member (i.e. it's actually linked to
    another server's library). Returns None when there's no group, or the
    group only has this one member -- meaning "nothing to merge, use the
    normal single-library query" -- so every caller's existing single-library
    code path is unaffected unless a real link exists."""
    group = get_library_group_for(server_id, library_id, media_type)
    if not group:
        return None
    members = group.get("members") or []
    if len(members) <= 1:
        return None
    return [(m.get("serverId"), m.get("libraryId")) for m in members]


def get_library_group_preferred_server(server_id: str, library_id: str, media_type: str) -> Optional[str]:
    """The specific group's own preferredServerId (Quirk #82's per-group
    picker, replacing the old single global automation.preferredPosterServer
    setting) -- None when the group has none set (or there's no group at
    all), in which case database.py's _dedupe_by_tmdb_id() falls back to its
    own default (Plex if present, else most-recently-updated)."""
    group = get_library_group_for(server_id, library_id, media_type)
    if not group:
        return None
    return group.get("preferredServerId") or None


def get_library_group_merge_enabled(server_id: str, library_id: str, media_type: str) -> bool:
    """The specific group's own mergeItems setting (Quirk #119's follow-up --
    the user asked for a real per-group choice between "1 poster per item"
    (merged, the original default) and showing each linked server's copy as
    its own card). Defaults to True (merge) when there's no group at all, or
    the group predates this field and has no explicit value -- matching the
    behavior every existing install already had before this setting existed,
    so this is a strict no-op unless a group is explicitly opted out."""
    group = get_library_group_for(server_id, library_id, media_type)
    if not group:
        return True
    return group.get("mergeItems", True) is not False
