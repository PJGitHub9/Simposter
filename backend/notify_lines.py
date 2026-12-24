"""Notification list lines that know their library (v1.9.119).

The summaries (MediUX first, MediUX following, boxsets, changed outside
Simposter, auto-generate) list titles from any library. A ``Line`` is the text
of one list entry plus the library it came from; it is still a plain ``str``
for logs and everything else, and ``backend/api/notifications.py`` groups the
lines under a library heading when it sends them. Plain strings still work:
they are listed without a heading.
"""
from typing import Optional


class Line(str):
    """One notification list line; ``library`` is the library's display name or None."""

    library: Optional[str]

    def __new__(cls, text: str, library: Optional[str] = None) -> "Line":
        obj = str.__new__(cls, text)
        obj.library = (str(library).strip() or None) if library else None
        return obj


def line(text: str, library: Optional[str] = None) -> Line:
    return Line(text, library)


def library_of(item) -> Optional[str]:
    return getattr(item, "library", None)


def _group_name(g: dict) -> Optional[str]:
    name = g.get("name") or next(
        (m.get("libraryName") for m in g.get("members") or [] if m.get("libraryName")), None)
    return str(name) if name else None


def library_name(group_id: Optional[str] = None, library_id: Optional[str] = None,
                 server_id: Optional[str] = None) -> Optional[str]:
    """The name a library is shown under: its library group's name (what
    History, Local Assets and backups call it), else the server library's own
    name. ``server_id`` narrows a ``library_id`` to that server's library (two
    Plex servers can both have a library "1"). None when it can't be told;
    never a raw id. Never raises."""
    try:
        from . import database as db
        groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
        if group_id:
            for g in groups:
                if str(g.get("id")) == str(group_id) and _group_name(g):
                    return _group_name(g)
        if library_id:
            for g in groups:
                for m in g.get("members") or []:
                    if (str(m.get("libraryId")) == str(library_id)
                            and (not server_id or not m.get("serverId") or m.get("serverId") == server_id)
                            and _group_name(g)):
                        return _group_name(g)
            if server_id and server_id != "plex-1":
                return None   # no group has it and only plex-1 has library mappings
            plex = (db.get_ui_settings() or {}).get("plex") or {}
            for m in (plex.get("libraryMappings") or []) + (plex.get("tvShowLibraryMappings") or []):
                if str(m.get("id")) == str(library_id) and (m.get("displayName") or m.get("title")):
                    return str(m.get("displayName") or m.get("title"))
    except Exception:
        pass
    return None
