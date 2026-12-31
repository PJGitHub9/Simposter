"""One category per log line (v2.2.0-beta.32).

Every line Simposter writes starts with a category in square brackets, such as
[PLEX] or [OVERLAY]. Over time the tags grew in several shapes: some carry a
server id ("[SILO_CLIENT:silo-1a2b3c4d]"), some have spaces ("[LIVE KOMETA]"),
and a few services had two or three names ("[PLEXSEND]", "[PLEX_CLIENT:plex-1]").
The Logs page only understood the plain shape, so Silo's and the other servers'
own lines had no category at all, and lines without any tag couldn't be filtered.

normalize() is used by the log formatter (backend/config.py): the line is written
as "[CATEGORY] [server-id] message", with one name per service, and a line with
no tag gets one from the file that wrote it. The Logs page (LogsView.vue) applies
the same table to older log files.

No imports from the rest of Simposter: config.py imports this module.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

# A tag at the very start of the message: [NAME] or [NAME:id], NAME in capitals,
# digits, underscores or spaces.
_TAG = re.compile(r"^\[([A-Z][A-Z0-9_ ]{0,40})(?::([^\]\s]{1,64}))?\]\s?")

# Other names for the same service or feature, after spaces became underscores.
ALIASES = {
    "SILO_CLIENT": "SILO",
    "JELLYFIN_CLIENT": "JELLYFIN",
    "EMBY_CLIENT": "EMBY",
    "PLEX_CLIENT": "PLEX",
    "PLEXSEND": "PLEX",
    "PLEX_AUTH": "PLEX",
    "PLEX_STATUS": "PLEX",
    "PLEX_SCAN": "PLEX",
    "SONARR_WEBHOOK": "SONARR",
    "SONARR_WEBHOOK_TEST": "SONARR",
    "RADARR_WEBHOOK": "RADARR",
    "RADARR_WEBHOOK_TEST": "RADARR",
    "TAUTULLI_WEBHOOK": "TAUTULLI",
    "TAUTULLI_WEBHOOK_TEST": "TAUTULLI",
    "LIVE_KOMETA": "KOMETA",
    "KOMETA_IMPORT": "KOMETA",
    "BATCH_TV": "BATCH",
    "BATCH_TV_SHOWS": "BATCH",
    "BATCH_MOVIES": "BATCH",
    "BATCH_LEGACY": "BATCH",
    "BATCH_THUMB": "BATCH",
    "BATCH_BACKDROP": "BATCH",
    "MEDIA_SERVER_SCAN": "SCAN",
    "RENDER_CACHE": "CACHE",
    "OVERLAY_CACHE": "CACHE",
    "ART_CACHE": "CACHE",
    "TEST_TMDB": "TMDB",
    "TEST_TVDB": "TVDB",
    "TEST_FANART": "FANART",
    "DB_IMPORT": "DB",
    "DB_RESTORE": "DB",
    "DB_EXPORT": "DB",
    "SCHEDULER_API": "SCHEDULER",
    "TITLE_CARD_OVERLAYS": "TITLE_CARDS",
    "LIST": "LISTS",
    "FONT": "FONTS",
}

# Tags that only say "a media server": the server id says which service it is.
_SERVER_TAGS = {"MEDIA_SERVER_SEND", "WEBHOOK_SYNC", "MEDIA_SERVER", "MEDIA_SERVER_WEBHOOK"}
_SERVICE_BY_PREFIX = (("plex", "PLEX"), ("jellyfin", "JELLYFIN"), ("emby", "EMBY"), ("silo", "SILO"))

# A line without a tag: the file (module) that wrote it decides.
MODULE_CATEGORIES = {
    "database": "DB",
    "migrate_to_db": "DB",
    "migrate_to_normalized_db": "DB",
    "plex_client": "PLEX",
    "jellyfin_client": "JELLYFIN",
    "emby_client": "EMBY",
    "silo_client": "SILO",
    "tmdb_client": "TMDB",
    "tvdb_client": "TVDB",
    "fanart_client": "FANART",
    "mediux_client": "MEDIUX",
    "seerr_client": "SEERR",
    "maintainerr_client": "MAINTAINERR",
    "mdblist_client": "MDBLIST",
    "arr_client": "ARR",
    "scheduler": "SCHEDULER",
    "auth": "AUTH",
    "main": "APP",
}


def service_for_server(server_id: str) -> Optional[str]:
    sid = (server_id or "").lower()
    for prefix, name in _SERVICE_BY_PREFIX:
        if sid.startswith(prefix):
            return name
    return None


def canonical(tag: str, server_id: Optional[str] = None) -> str:
    """The category for a tag as written in the code ("LIVE KOMETA" -> "KOMETA")."""
    name = re.sub(r"\s+", "_", (tag or "").strip().upper())
    if name in _SERVER_TAGS and server_id:
        return service_for_server(server_id) or ALIASES.get(name, name)
    return ALIASES.get(name, name)


def normalize(message: str, module: str = "") -> Tuple[str, str, Optional[str]]:
    """(category, rest of the message, server id or None) for one log message."""
    msg = message or ""
    m = _TAG.match(msg)
    if not m:
        return MODULE_CATEGORIES.get(module or "", "APP"), msg, None
    server_id = m.group(2)
    return canonical(m.group(1), server_id), msg[m.end():], server_id


def format_message(message: str, module: str = "") -> str:
    """The message as written to the log file: "[CATEGORY] [server-id] text"."""
    category, rest, server_id = normalize(message, module)
    if server_id:
        return f"[{category}] [{server_id}] {rest}"
    return f"[{category}] {rest}"
