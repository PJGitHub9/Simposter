"""Debug package (v2.2.0-beta.32): one .zip to send when asking for help.

It holds:
- a cleaned copy of the database (simposter-cleaned.db),
- the newest logs (today's and the day before, each cut to its last 10 MB),
- info.json: version, sizes of the database tables and of the cache folders,
- README.txt: what is in it and what was taken out.

What is taken out, everywhere (database cells and log lines):
- every saved API key, token, password, secret, webhook secret and sign-in
  token, and anything that looks like one (key=..., "token": "...", Bearer ...);
- every server address: the hosts of the media servers, Radarr/Sonarr, Seerr,
  Maintainerr, Floppy and any other address saved in the settings, any IP
  address, any address on a home network (.local, .lan, plex.direct, ...) and
  any web address whose site isn't a public artwork or list site;
- e-mail addresses, the login's username, Seerr usernames and avatars;
- the folders of media files and save locations (the file name stays).

Settings are cleaned from an allow-list: a setting that isn't on it keeps only
true/false and numbers, so a new setting that holds a secret is removed by
default. Inside the settings that are kept (servers, library groups...), any
field named like an address, key, token, password, user or e-mail is removed.

Large copies of public data are left empty to keep the zip small: the image
fingerprints (they say whether a poster changed on the server) and the saved
MediUX API answers. Titles, years, TMDb/TVDB ids, presets, overlays and the
history stay: they're what a bug report needs.

The work runs in a background thread (a large database takes a minute); the
Logs page starts it, polls the state and then downloads the file.
"""
from __future__ import annotations

import datetime
import json
import os
import platform
import re
import shutil
import sqlite3
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .config import settings, logger

LOG = "[DEBUG_PACKAGE]"
LOG_CAP_BYTES = 10 * 1024 * 1024   # per log file
LOG_DAYS = 2                        # today and the day before
CACHE_SCAN_SECONDS = 20             # time limit for measuring the cache folders
KEEP_SECONDS = 3600                 # a finished package is kept this long

REMOVED = "[removed]"

# ---------------------------------------------------------------------------
# Text cleaning
# ---------------------------------------------------------------------------

# Public sites whose addresses say what artwork or list a setting points at.
# Their address stays, without the part after "?" (where keys go).
PUBLIC_HOSTS = (
    "image.tmdb.org", "api.themoviedb.org", "www.themoviedb.org", "themoviedb.org",
    "assets.fanart.tv", "fanart.tv", "webservice.fanart.tv",
    "artworks.thetvdb.com", "thetvdb.com", "api4.thetvdb.com",
    "mediux.io", "mediux.pro", "theposterdb.com", "mdblist.com", "api.mdblist.com",
    "github.com", "raw.githubusercontent.com", "imdb.com", "www.imdb.com",
    "trakt.tv", "letterboxd.com", "wetrakr.com", "simkl.com", "pjgithub9.github.io",
)

_URL_RE = re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]{1,15})://([^\s\"'<>\\`]+)")
_HOST_KW_RE = re.compile(r"(?i)\b(host|hostname|server_name)(\s*[=:]\s*)(['\"]?)([^'\"\s,)]+)\3")
_IPV4_RE = re.compile(r"(?<![\d.])(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])")
_IPV6_RE = re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?![\w:])")
_PRIVATE_HOST_RE = re.compile(
    r"(?i)\b(?:[a-z0-9-]+\.)+(?:plex\.direct|local|lan|home|internal|localdomain|intranet|"
    r"home\.arpa|duckdns\.org|ts\.net|synology\.me|myqnapcloud\.com|ddns\.net|no-ip\.org|"
    r"dyndns\.org|tailscale\.net)\b(?::\d+)?")
_EMAIL_RE = re.compile(r"(?i)\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b")
# A folder that holds media or saved files: keep only the file name.
_POSIX_PATH_RE = re.compile(
    r"(?<![\w/.])/(?:mnt|media|data|share|shares|srv|home|Users|volume\d*|storage|downloads|"
    r"Volumes|nas|disk\d*)/[^\"'<>|\r\n]*")
# "C:\\Users\\me" or "\\\\nas\\share" (backslashes are doubled in JSON). "(?i:\\b"
# is the start of a search pattern, not drive I.
_WIN_PATH_RE = re.compile(r"(?:(?<!\w)(?<!\(\?)[A-Za-z]:|(?<!\\)(\\{2,})([^\\\s\"']+)(?=(\\+|/)[^\\\"']))(?:\\\\|\\|/)[^\"'<>|\r\n]*")
# What follows the backslash in a search pattern: \b, \d+, \., \{ and so on.
_PATTERN_RE = re.compile(r"[^\w]|\d(?!\w)|[bBdDsSwW](?:(?!\w)|.*?\\[bBdDsSwW](?!\w))")
# Folder names have spaces, so a path runs to the end of its quotes (or line):
# everything after its last slash is kept, the folders before it aren't.
# mdblist.com/lists/<user>/<list>: the list's owner is a username.
_LIST_USER_RE = re.compile(r"(?i)^(mdblist\.com/lists/)[^/\s]+")


# Login names that are also ordinary words in Simposter's data: not replaced.
_COMMON_NAMES = {"admin", "user", "root", "simposter", "plex", "jellyfin", "emby", "silo", "guest", "default"}


class Cleaner:
    """Cleans text with the secrets, hosts and names known for this install."""

    def __init__(self, secrets: Iterable[str] = (), hosts: Iterable[str] = (), names: Iterable[str] = ()):
        self.secrets = sorted({s for s in secrets if s and len(s) >= 8}, key=len, reverse=True)
        self.hosts = sorted({h.lower() for h in hosts if h and len(h) >= 3}, key=len, reverse=True)
        self.names = sorted({n for n in names if n and len(n) >= 3 and n.lower() not in _COMMON_NAMES},
                            key=len, reverse=True)
        self._host_res = [re.compile(r"(?i)(?<![\w.-])" + re.escape(h) + r"(?![\w-])") for h in self.hosts]
        self._name_res = [re.compile(r"(?i)(?<![\w])" + re.escape(n) + r"(?![\w])") for n in self.names]

    # One cell or one log chunk.
    def text(self, value: str) -> str:
        if not value:
            return value
        s = value
        for secret in self.secrets:
            if secret in s:
                s = s.replace(secret, "[secret]")
        s = _redact_patterns(s)
        if "://" in s:
            s = _URL_RE.sub(self._url, s)
        if "host" in s.lower() or "server_name" in s.lower():
            s = _HOST_KW_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}[host]{m.group(3)}", s)
        for rx in self._host_res:
            s = rx.sub("[server]", s)
        s = _PRIVATE_HOST_RE.sub("[host]", s)
        if "." in s:
            s = _IPV4_RE.sub("[ip]", s)
        if s.count(":") >= 3:
            s = _IPV6_RE.sub(_ipv6, s)
        if "@" in s:
            s = _EMAIL_RE.sub("[email]", s)
        if "/" in s:
            s = _POSIX_PATH_RE.sub(_basename, s)
        if ":" in s or "\\\\" in s:
            s = _WIN_PATH_RE.sub(_win_path, s)
        for rx in self._name_res:
            s = rx.sub("[user]", s)
        return s

    def _url(self, m: "re.Match[str]") -> str:
        scheme, rest = m.group(1), m.group(2)
        hostport = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        host = hostport.rsplit("@", 1)[-1].split(":", 1)[0].lower().strip("[]")
        if host and _public_host(host) and "@" not in hostport:
            kept = rest.split("?", 1)[0].split("#", 1)[0]
            kept = _LIST_USER_RE.sub(r"\1[user]", kept)
            return f"{scheme}://{kept}"
        return "[address]"


def _ipv6(m: "re.Match[str]") -> str:
    s = m.group(0)
    if s.count(":") < 3:
        return s
    # Clock times ("12:30:45:123") have no letters and no "::": leave them.
    if "::" not in s and not re.search(r"[a-fA-F]", s):
        return s
    return "[ip]"


def _basename(m: "re.Match[str]") -> str:
    p = m.group(0).rstrip("\\/")
    tail = re.split(r"[\\/]+", p)[-1] if p else ""
    return f"[folder]/{tail}" if tail else "[folder]"


def _win_path(m: "re.Match[str]") -> str:
    r"""The file name only, but an overlay rule's search pattern ("\\bDV\\b") is
    kept: a network path starts with twice the backslashes it has further on,
    a pattern doesn't."""
    lead, name, sep = m.group(1), m.group(2), m.group(3)
    after_word = m.start() > 0 and m.string[m.start() - 1].isalnum()  # "S\\\\d+E\\\\d+"
    if lead and len(lead) != 2 * len(sep) and (
            after_word or lead == sep and _PATTERN_RE.match(m.group(0)[len(lead):])):
        kept = len(lead) + len(name)
        return m.group(0)[:kept] + _WIN_PATH_RE.sub(_win_path, m.group(0)[kept:])
    return _basename(m)


def _public_host(host: str) -> bool:
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in PUBLIC_HOSTS)


def _redact_patterns(s: str) -> str:
    """The log download's own patterns (key=..., "token": "...", headers, cookie)."""
    from .api.logs import _redact_for_download
    return _redact_for_download(s)


# ---------------------------------------------------------------------------
# What this install knows: secrets, server hosts, user names
# ---------------------------------------------------------------------------

_DENY_WORDS = {
    "url", "urls", "uri", "uris", "host", "hosts", "hostname", "address", "addresses", "addr", "ip", "ips",
    "token", "tokens", "secret", "secrets", "password", "passwords", "passwd", "pass", "pin", "cookie",
    "session", "user", "username", "usernames", "users", "email", "emails", "login", "avatar", "proxies",
    "proxy", "credential", "credentials", "auth", "authorization", "bearer", "webhookurl",
}


def _words(key: str) -> List[str]:
    parts = re.split(r"[^A-Za-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(key or "")))
    return [p.lower() for p in parts if p]


def denied_key(key: str) -> bool:
    """True for a field that holds an address, key, token, password or a person."""
    w = _words(key)
    if not w:
        return False
    joined = "".join(w)
    if joined in ("apikey", "key", "clientid", "clientsecret", "accesstoken", "refreshtoken", "privatekey"):
        return True
    if w[-1] == "key" and len(w) >= 2 and w[-2] in ("api", "private", "secret", "access", "poster"):
        return True
    if w[-1] == "id" and len(w) >= 2 and w[-2] == "client":
        return True
    return any(x in _DENY_WORDS for x in w)


# Settings kept as they are (after cleaning the text in them). Anything else
# keeps only true/false and numbers.
SAFE_SETTING_KEYS = {
    "apiOrder", "app.version", "last_seen_version", "libraryGroups", "mediaServers", "arrInstances",
    "deduplicateMovies", "defaultSort", "onboarding_completed", "posterDensity", "saveBatchInSubfolder",
    "saveToAssetFolderOnSend", "theme", "timezone", "tvShowSaveMode", "uiAnimations", "v2_tour_completed",
    "saveLocation", "movieSaveLocation", "tvShowSaveLocation", "collectionSaveLocation",
}
SAFE_SETTING_PREFIXES = (
    "automation.", "imageQuality.", "logs.", "performance.", "scheduler.", "defaultLabelsToRemove.",
    "defaultTvLabelsToRemove.", "mediux.", "mdblist.", "notifications.", "plex.", "posterApi.", "tvdb.",
    "overlay", "titleCards.", "titleCard.", "ui.", "fanart.", "omdb.", "seerr.", "maintainerr.",
)


def _safe_setting(key: str) -> bool:
    if denied_key(key.rsplit(".", 1)[-1]) or denied_key(key):
        return False
    return key in SAFE_SETTING_KEYS or key.startswith(SAFE_SETTING_PREFIXES)


def _clean_json(value: Any, cleaner: Cleaner, key: str = "") -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if denied_key(k) and _filled(v):
                out[k] = REMOVED
            else:
                out[k] = _clean_json(v, cleaner, k)
        return out
    if isinstance(value, list):
        return [_clean_json(v, cleaner, key) for v in value]
    if isinstance(value, str):
        return cleaner.text(value)
    return value


def _filled(v: Any) -> bool:
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    return bool(v)


def clean_setting(key: str, raw: Optional[str], cleaner: Cleaner) -> Optional[str]:
    """One row of the settings table, as it goes into the package."""
    if raw is None or raw == "":
        return raw
    try:
        value = json.loads(raw)
        is_json = True
    except (ValueError, TypeError):
        value, is_json = raw, False
    if value is None or isinstance(value, bool):
        return raw  # true/false and "not set" say nothing private
    if not _safe_setting(key):
        if isinstance(value, (int, float)) and not denied_key(key):
            return raw
        if not _filled(value):
            return raw  # an empty value stays empty: it shows the setting isn't used
        return json.dumps(REMOVED) if is_json else REMOVED
    if isinstance(value, (int, float)):
        return raw
    cleaned = _clean_json(value, cleaner, key)
    return json.dumps(cleaned) if is_json else cleaned


def _collect(value: Any, key: str, secrets: Set[str], hosts: Set[str]) -> None:
    """Secrets and server hosts inside a saved setting."""
    if isinstance(value, dict):
        for k, v in value.items():
            _collect(v, k, secrets, hosts)
        return
    if isinstance(value, list):
        for v in value:
            _collect(v, key, secrets, hosts)
        return
    if not isinstance(value, str) or not value.strip():
        return
    v = value.strip()
    for m in _URL_RE.finditer(v):
        hostport = m.group(2).split("/", 1)[0]
        if "@" in hostport:
            secrets.add(hostport.rsplit("@", 1)[0])
        host = hostport.rsplit("@", 1)[-1].split(":", 1)[0].strip("[]")
        if host and not _public_host(host):
            hosts.add(host)
        # A whole address that is itself a secret (Discord, Apprise).
        if denied_key(key):
            secrets.add(v)
    if denied_key(key):
        if "://" not in v and not _IPV4_RE.fullmatch(v):
            if any(w in _words(key) for w in ("url", "host", "hostname", "address", "uri")):
                hosts.add(v.split("/", 1)[0].split(":", 1)[0])
            else:
                secrets.add(v)


def known_values(conn: sqlite3.Connection) -> Tuple[Set[str], Set[str], Set[str]]:
    """(secrets, hosts, names) of this install: from the settings table, the
    list sign-ins, the login, and the values Simposter was started with."""
    secrets: Set[str] = set()
    hosts: Set[str] = set()
    names: Set[str] = set()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    except sqlite3.Error:
        rows = []
    for key, raw in rows:
        try:
            value = json.loads(raw) if raw else raw
        except (ValueError, TypeError):
            value = raw
        if isinstance(value, str) and denied_key(key.rsplit(".", 1)[-1]):
            _collect(value, key.rsplit(".", 1)[-1], secrets, hosts)
        else:
            _collect(value, key, secrets, hosts)
    try:
        for (data,) in conn.execute("SELECT data_json FROM list_source_auth").fetchall():
            _collect(json.loads(data or "{}"), "token", secrets, hosts)
    except (sqlite3.Error, ValueError):
        pass
    try:
        for row in conn.execute("SELECT requested_by, approved_by FROM seerr_requests").fetchall():
            names.update(str(x) for x in row if x)
    except sqlite3.Error:
        pass
    for attr in ("PLEX_TOKEN", "TMDB_API_KEY", "TVDB_API_KEY", "TVDB_PIN", "FANART_API_KEY", "MDBLIST_API_KEY",
                 "OMDB_API_KEY", "WEBHOOK_SECRET"):
        v = getattr(settings, attr, "") or ""
        if v:
            secrets.add(str(v))
    for attr in ("PLEX_URL",):
        _collect(getattr(settings, attr, "") or "", "url", secrets, hosts)
    for env in ("JELLYFIN_URL", "EMBY_URL", "SEERR_URL", "MAINTAINERR_URL"):
        _collect(os.environ.get(env, ""), "url", secrets, hosts)
    for env in ("JELLYFIN_API_KEY", "EMBY_API_KEY", "SEERR_API_KEY", "MAINTAINERR_API_KEY", "MEDIUX_API_KEY"):
        if os.environ.get(env):
            secrets.add(os.environ[env])
    try:
        from . import auth
        cfg = auth.load_config()
        if cfg.get("username"):
            names.add(str(cfg["username"]))
        for h in cfg.get("public_hosts") or []:
            _collect(str(h), "host", secrets, hosts)
        if cfg.get("password_hash"):
            secrets.add(str(cfg["password_hash"]))
    except Exception:
        pass
    try:
        from .config import _known_secrets
        secrets.update(_known_secrets())
    except Exception:
        pass
    # Hosts that are only a word ("plex") would blank ordinary text: keep the ones with a dot or a dash.
    hosts = {h for h in hosts if h and ("." in h or "-" in h) and not _IPV4_RE.fullmatch(h)}
    secrets = {s for s in secrets if s and s != REMOVED and len(s) >= 8}
    return secrets, hosts, names


# ---------------------------------------------------------------------------
# The database copy
# ---------------------------------------------------------------------------

# (table, column): left empty to keep the package small (public or bulky data).
EMPTIED = {
    ("mediux_etags", "body"): None,
    # v2.2.0-beta.33: kept TMDb answers, compressed (the cleaner can't read them).
    ("tmdb_cache", "body"): None,
    ("title_card_sent", "fingerprint"): "",
    ("title_card_overlays", "fingerprint"): "",
    ("poster_fingerprints", "fingerprint"): "",
    ("thumb_overlays", "fingerprint"): "",
}
# (table, column): stored zlib-compressed since v2.2.0-beta.33. Unpacked to text
# in the copy first, so the cleaning and the leak check below can read them.
COMPRESSED = {("mediux_sets", "sets_json")}
# (table, column): a person's name or picture.
PEOPLE = {("seerr_requests", "requested_by"), ("seerr_requests", "approved_by"), ("seerr_requests", "avatar")}
# Columns that only hold hashes or times: nothing to clean.
_SKIP_COLUMNS = {"signature", "sha256", "sent_hash", "etag", "stamp", "fingerprint", "source_hash", "preset_hash"}


def _tables(conn: sqlite3.Connection) -> List[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _columns(conn: sqlite3.Connection, table: str) -> List[str]:
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]


def clean_database(path: Path, cleaner: Cleaner, progress=None) -> Dict[str, int]:
    """Clean the database file at `path` in place. Returns counts per kind."""
    counts = {"settings": 0, "cells": 0}  # settings changed, text cells checked
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        cache: Dict[str, str] = {}

        def scrub(v):
            if not isinstance(v, str) or not v:
                return v
            hit = cache.get(v)
            if hit is not None:
                return hit
            out = cleaner.text(v)
            if len(v) < 200 and len(cache) < 200_000:
                cache[v] = out
            return out

        conn.create_function("debug_clean", 1, scrub, deterministic=True)

        def inflate(v):
            from .db_compact import unpack_text
            return unpack_text(v) if isinstance(v, bytes) else v

        conn.create_function("debug_inflate", 1, inflate, deterministic=True)
        tables = _tables(conn)
        for i, table in enumerate(tables):
            if progress:
                progress(f"Cleaning the database ({i + 1} of {len(tables)} tables)")
            cols = _columns(conn, table)
            if table == "settings":
                rows = conn.execute("SELECT rowid, key, value FROM settings").fetchall()
                for rowid, key, value in rows:
                    new = clean_setting(str(key), value, cleaner)
                    if new != value:
                        conn.execute("UPDATE settings SET value = ? WHERE rowid = ?", (new, rowid))
                        counts["settings"] += 1
                continue
            for col in cols:
                q = f'"{table}"', f'"{col}"'
                if (table, col) in COMPRESSED:
                    conn.execute(f"UPDATE {q[0]} SET {q[1]} = debug_inflate({q[1]}) WHERE typeof({q[1]}) = 'blob'")
                if (table, col) in EMPTIED:
                    conn.execute(f"UPDATE {q[0]} SET {q[1]} = ? WHERE {q[1]} IS NOT NULL", (EMPTIED[(table, col)],))
                    continue
                if (table, col) in PEOPLE:
                    conn.execute(f"UPDATE {q[0]} SET {q[1]} = '[user]' WHERE {q[1]} IS NOT NULL AND {q[1]} != ''")
                    continue
                if col in _SKIP_COLUMNS or col.endswith("_at"):
                    continue
                if table == "list_source_auth" and col == "data_json":
                    conn.execute(f"UPDATE {q[0]} SET {q[1]} = '{{}}'")
                    continue
                # OR REPLACE: two keys that clean to the same text keep one row.
                cur = conn.execute(f"UPDATE OR REPLACE {q[0]} SET {q[1]} = debug_clean({q[1]}) WHERE typeof({q[1]}) = 'text'")
                counts["cells"] += max(cur.rowcount, 0)
        conn.commit()
        # Statistics about the original data aren't needed.
        try:
            conn.execute("DELETE FROM sqlite_stat1")
            conn.commit()
        except sqlite3.Error:
            pass
    finally:
        conn.close()
    return counts


def leak_check(path: Path, cleaner: Cleaner) -> List[str]:
    """Tables/columns where a known secret, host or name still appears (should be none)."""
    found = []
    needles = [s for s in cleaner.secrets if len(s) >= 6] + list(cleaner.hosts) + list(cleaner.names)
    if not needles:
        return found
    needles = [n.lower() for n in needles]
    conn = sqlite3.connect(str(path))
    try:
        for table in _tables(conn):
            for col in _columns(conn, table):
                hits = " OR ".join(f'instr(lower("{col}"), ?) > 0' for _ in needles)
                row = conn.execute(f'SELECT 1 FROM "{table}" WHERE typeof("{col}") = \'text\' AND ({hits}) LIMIT 1',
                                   needles).fetchone()
                if row:
                    found.append(f"{table}.{col}")
    finally:
        conn.close()
    return found


def _blank_columns(path: Path, places: List[str]) -> None:
    conn = sqlite3.connect(str(path))
    try:
        for place in places:
            table, col = place.split(".", 1)
            conn.execute(f'UPDATE "{table}" SET "{col}" = ? WHERE typeof("{col}") = \'text\'', (REMOVED,))
        conn.commit()
    finally:
        conn.close()


def table_sizes(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Rows and bytes per table of the original database (bytes when SQLite has dbstat)."""
    sizes: Dict[str, int] = {}
    try:
        for name, size in conn.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
            sizes[name] = int(size or 0)
    except sqlite3.Error:
        pass
    out = []
    for table in _tables(conn):
        try:
            rows = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        except sqlite3.Error:
            rows = None
        out.append({"table": table, "rows": rows, "bytes": sizes.get(table)})
    out.sort(key=lambda t: -(t["bytes"] or 0))
    indexes = sum(v for k, v in sizes.items() if k not in {t["table"] for t in out})
    if indexes:
        out.append({"table": "(indexes)", "rows": None, "bytes": indexes})
    return out


# ---------------------------------------------------------------------------
# Logs, cache sizes, info
# ---------------------------------------------------------------------------

def _log_files() -> List[Tuple[Path, str]]:
    from .api.logs import _own_log_files
    try:
        return _own_log_files()[:LOG_DAYS]
    except Exception:
        return []


def _tail_lines(path: Path, cap: int) -> Iterable[str]:
    size = path.stat().st_size
    with open(path, "rb") as f:
        if size > cap:
            f.seek(size - cap)
            f.readline()  # start on a whole line
            yield f"[... the first {(size - cap) / 1048576:.1f} MB of this day were left out ...]\n"
        while True:
            chunk = f.readlines(1024 * 1024)
            if not chunk:
                break
            yield b"".join(chunk).decode("utf-8", errors="replace")


def cache_sizes(limit_seconds: float = CACHE_SCAN_SECONDS) -> Dict[str, Any]:
    """Size and file count of each folder in the cache folder (and the config
    folder's other folders), stopping after `limit_seconds`."""
    root = Path(settings.CONFIG_DIR)
    deadline = time.monotonic() + limit_seconds
    result: Dict[str, Any] = {"complete": True, "folders": []}

    def walk(top: Path) -> Tuple[int, int]:
        total = files = 0
        stack = [top]
        while stack:
            if time.monotonic() > deadline:
                result["complete"] = False
                return total, files
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                stack.append(Path(e.path))
                            elif e.is_file(follow_symlinks=False):
                                st = e.stat(follow_symlinks=False)
                                total += st.st_size
                                files += 1
                        except OSError:
                            continue
            except OSError:
                continue
        return total, files

    tops: List[Path] = []
    cache = root / "cache"
    if cache.is_dir():
        tops += sorted(p for p in cache.iterdir() if p.is_dir() and not p.is_symlink())
    if root.is_dir():
        tops += sorted(p for p in root.iterdir() if p.is_dir() and p.name not in ("cache", "logs"))
    for top in tops:
        size, files = walk(top)
        rel = str(top.relative_to(root)).replace("\\", "/")
        result["folders"].append({"folder": rel, "bytes": size, "files": files})
        if not result["complete"]:
            break
    result["folders"].sort(key=lambda f: -f["bytes"])
    return result


def _info(original: Path, tables: List[Dict[str, Any]], counts: Dict[str, int],
          caches: Dict[str, Any], logs: List[str], leaks: List[str]) -> Dict[str, Any]:
    from .api.version_info import get_current_version, get_git_branch, get_docker_tag
    def safe(fn):
        try:
            return fn()
        except Exception:
            return None
    return {
        "made_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "simposter_version": safe(get_current_version),
        "branch": safe(get_git_branch),
        "docker_tag": safe(get_docker_tag),
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()}",
        "in_container": os.path.exists("/.dockerenv"),
        "log_level": logging_level_name(),
        "database_bytes": _file_size(original),
        "database_wal_bytes": _file_size(Path(str(original) + "-wal")),
        "tables": tables,
        "cleaned": {"settings_changed": counts.get("settings", 0), "text_cells_checked": counts.get("cells", 0),
                    "blanked_after_check": leaks},
        "cache_folders": caches,
        "logs": logs,
    }


def logging_level_name() -> str:
    import logging
    return logging.getLevelName(logger.getEffectiveLevel())


def _file_size(p: Path) -> Optional[int]:
    try:
        return p.stat().st_size
    except OSError:
        return None


README = """Simposter debug package
=======================

Made {made_at} by Simposter {version}.

What's in it
------------
- simposter-cleaned.db: a copy of the database with private details taken out.
- logs/: the newest log days (each cut to its last 10 MB), cleaned the same way.
- info.json: Simposter's version, the size of each database table and of each
  cache folder, and how many values were cleaned.

What was taken out
------------------
- API keys, tokens, passwords, secrets, webhook secrets and list sign-ins.
- Server addresses: media servers, Radarr/Sonarr, Seerr, Maintainerr and any
  other address in the settings, IP addresses, home network names, and web
  addresses of sites that aren't public artwork or list sites.
- E-mail addresses, the login's username, Seerr usernames and avatars.
- The folders of media files and save locations (file names stay).
- Settings that aren't on Simposter's list of known safe settings (their
  true/false and number values stay).

To keep the file small, the image fingerprints and the saved MediUX answers
are left empty.

What stays
----------
Titles, years, TMDb/TVDB/IMDb ids, library and server names, presets, overlays,
poster plans and the history: what's needed to find a bug.

Look through it before you send it if you like: the database opens in any
SQLite viewer (for example DB Browser for SQLite) and the logs are plain text.
"""


# ---------------------------------------------------------------------------
# The job
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_state: Dict[str, Any] = {"state": "idle"}


def _work_dir() -> Path:
    d = Path(settings.CONFIG_DIR) / "debug-package"
    d.mkdir(parents=True, exist_ok=True)
    return d


def status() -> Dict[str, Any]:
    with _lock:
        st = dict(_state)
    if st.get("state") == "ready":
        path = Path(st.get("path") or "")
        if not path.is_file() or time.time() - float(st.get("finished") or 0) > KEEP_SECONDS:
            _discard()
            return {"state": "idle"}
    st.pop("path", None)
    return st


def ready_file() -> Optional[Path]:
    with _lock:
        if _state.get("state") != "ready":
            return None
        p = Path(_state.get("path") or "")
    return p if p.is_file() else None


def _discard() -> None:
    with _lock:
        _state.clear()
        _state["state"] = "idle"
    shutil.rmtree(Path(settings.CONFIG_DIR) / "debug-package", ignore_errors=True)


def start() -> Dict[str, Any]:
    with _lock:
        if _state.get("state") == "working":
            return {k: v for k, v in _state.items() if k != "path"}
        _state.clear()
        _state.update(state="working", step="Starting", started=time.time())
    threading.Thread(target=_run, name="debug-package", daemon=True).start()
    return status()


def _step(text: str) -> None:
    with _lock:
        _state["step"] = text


def _run() -> None:
    started = time.monotonic()
    try:
        path = build(_step)
        with _lock:
            _state.update(state="ready", step="Ready", path=str(path), size=path.stat().st_size,
                          finished=time.time(), seconds=round(time.monotonic() - started, 1),
                          filename=path.name)
        logger.info("%s Made %s (%.1f MB) in %.0f s", LOG, path.name, path.stat().st_size / 1048576,
                    time.monotonic() - started)
    except Exception as e:
        logger.exception("%s Couldn't make the debug package", LOG)
        with _lock:
            _state.update(state="failed", step="Failed", error=str(e)[:300])


def build(progress=None, db_path: Optional[Path] = None, out_dir: Optional[Path] = None) -> Path:
    """Make the package and return the path of the .zip."""
    from . import database as db
    progress = progress or (lambda _t: None)
    source = Path(db_path or db.DB_PATH)
    work = Path(out_dir) if out_dir else _work_dir()
    for old in work.glob("*"):
        try:
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
            else:
                old.unlink()
        except OSError:
            pass
    copy = work / "work.db"
    cleaned = work / "simposter-cleaned.db"

    progress("Copying the database")
    src = sqlite3.connect(str(source), timeout=60)
    try:
        tables = table_sizes(src)
        secrets, hosts, names = known_values(src)
        src.execute("VACUUM INTO ?", (str(copy),))
    finally:
        src.close()
    cleaner = Cleaner(secrets, hosts, names)

    counts = clean_database(copy, cleaner, progress)
    progress("Checking the cleaned copy")
    leaks = leak_check(copy, cleaner)
    if leaks:
        logger.warning("%s A private value was still in %s after cleaning; those columns were emptied",
                       LOG, ", ".join(leaks))
        _blank_columns(copy, leaks)
    progress("Shrinking the cleaned copy")
    conn = sqlite3.connect(str(copy))
    try:
        conn.execute("VACUUM INTO ?", (str(cleaned),))
    finally:
        conn.close()
    copy.unlink(missing_ok=True)

    progress("Measuring the cache folders")
    caches = cache_sizes()

    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
    zip_path = work / f"simposter-debug-{stamp}.zip"
    progress("Adding the logs")
    log_names: List[str] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(cleaned, "simposter-cleaned.db")
        for path, day in _log_files():
            name = f"logs/simposter-{day[:4]}-{day[4:6]}-{day[6:]}.log"
            with zf.open(name, "w") as out:
                for chunk in _tail_lines(path, LOG_CAP_BYTES):
                    out.write(cleaner.text(chunk).encode("utf-8"))
            log_names.append(name)
        info = _info(source, tables, counts, caches, log_names, leaks)
        zf.writestr("info.json", json.dumps(info, indent=2))
        zf.writestr("README.txt", README.format(made_at=info["made_at"], version=info["simposter_version"] or "?"))
    cleaned.unlink(missing_ok=True)
    return zip_path
