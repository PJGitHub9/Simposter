"""Why a poster went out, for its notification (v1.9.81).

A webhook handler knows why (Radarr upgraded the file, Sonarr imported
S02E03...), but the notification is built several calls deeper. The handler
sets the reason here for the background task's own context; the notification
code reads it. Each background task runs in its own copied context, so
reasons never leak between webhooks.
"""
import contextvars
from typing import Any, Dict, List, Optional

_reason: contextvars.ContextVar = contextvars.ContextVar("simposter_notify_reason", default=None)


def set_reason(reason: Optional[str]):
    """Set the reason (nothing when None). Returns a token for reset(), or None."""
    return _reason.set(reason) if reason else None


def reset(token) -> None:
    if token is not None:
        _reason.reset(token)


def get_reason() -> Optional[str]:
    return _reason.get()


def _eps(episodes: List[Dict[str, Any]]) -> List[str]:
    out = []
    for e in episodes or []:
        try:
            out.append(f"S{int(e['seasonNumber']):02d}E{int(e['episodeNumber']):02d}")
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _list(items: List[str], limit: int = 4) -> str:
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def radarr(payload: Dict[str, Any], event_type: str) -> str:
    if event_type == "grab":
        return "Radarr: movie grabbed"
    if payload.get("isUpgrade") or payload.get("deletedFiles"):
        return "Radarr: movie file upgraded (replaced by a newer file)"
    return "Radarr: movie imported"


def sonarr(payload: Dict[str, Any], event_type: str) -> str:
    eps = _eps(payload.get("episodes") or [])
    many = len(eps) != 1
    if event_type == "grab":
        return f"Sonarr: episode{'s' if many else ''} grabbed" + (f" ({_list(eps)})" if eps else "")
    if payload.get("isUpgrade") or payload.get("deletedFiles"):
        return f"Sonarr: episode file{'s' if many else ''} replaced by a newer file" + (f" ({_list(eps)})" if eps else "")
    if eps:
        return f"Sonarr: new episode{'s' if many else ''} {_list(eps)}"
    return "Sonarr: show imported"


def tautulli(event_category: str, event: str) -> str:
    return {"added": "Tautulli: recently added", "watched": "Tautulli: watched",
            "updated": "Tautulli: metadata updated"}.get(event_category, f"Tautulli: {event or event_category}")


def posters_made(sub_results: List[Dict[str, Any]]) -> Optional[str]:
    """ "series poster, Season 2 poster" from a TV render's ok sub-results."""
    names = []
    for r in sub_results or []:
        if r.get("status") != "ok":
            continue
        idx = r.get("season_index")
        names.append("series poster" if idx is None else ("Specials poster" if idx == 0 else f"Season {idx} poster"))
    return _list(names, 6) if names else None
