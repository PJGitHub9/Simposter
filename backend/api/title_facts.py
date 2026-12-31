"""Title page: what each server copy of one title got, from the local database.

GET /api/title-facts?copy=<server_id>:<rating_key>&copy=...  Read only; no
media server is contacted. Only what was recorded is returned: a copy with no
history, fingerprint, overlay record or retry entry comes back empty."""
import sqlite3
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query

from .. import database as db
from .. import library_list

router = APIRouter()

MAX_COPIES = 20

# Poster actions (a successful one of these is what was last sent).
_SENT = library_list.SENT_ACTIONS + ("overlay_refresh", "overlay_removed")


def _is_poster_row(row: Dict[str, Any]) -> bool:
    """Title cards, design cards and thumb art are recorded under the same
    rating key and actions; they say nothing about the poster."""
    if row.get("template_id") in ("titlecard", "thumbart", "thumb"):
        return False
    return not row.get("card_previews") and "title card" not in str(row.get("detail") or "").lower()


def _rows(sql: str, args: tuple) -> List[Dict[str, Any]]:
    try:
        with db.get_db() as conn:
            try:
                return [dict(r) for r in conn.execute(sql, args).fetchall()]
            except sqlite3.OperationalError:  # a table not made yet: not an error for the log
                return []
    except Exception:
        return []


def facts_for(server_id: str, rating_key: str, names=None) -> Dict[str, Any]:
    names = names or library_list._Names()
    marks = ",".join("?" * len(_SENT))
    history = [r for r in _rows(
        "SELECT action, source, template_id, preset_id, status, error_message, detail, card_previews, created_at "
        "FROM poster_history WHERE rating_key = ? AND server_id = ? "
        f"AND (action IN ({marks}) OR COALESCE(status, 'success') != 'success') ORDER BY id DESC LIMIT 50",
        (rating_key, server_id) + _SENT) if _is_poster_row(r)]
    ok = next((r for r in history if (r["status"] or "success") == "success"), None)
    failed = history[0] if history and (history[0]["status"] or "success") != "success" else None

    state = db.get_overlay_state(server_id, rating_key, None)
    overlays = None
    if state and library_list._overlay_ids(_options_json(server_id, rating_key)):
        overlays = names.name(state.get("template_id"), state.get("preset_id")) or "Overlays"

    marks_rows = _rows("SELECT asset_type, sent_at, drift_detected_at FROM poster_fingerprints "
                       "WHERE server_id = ? AND rating_key = ?", (server_id, rating_key))
    poster_mark = next((r for r in marks_rows if r["asset_type"] == "poster"), None)

    retry = _rows("SELECT reason, status FROM poster_retry_queue WHERE rating_key = ? AND status = 'pending'",
                  (rating_key,))

    return {
        "server_id": server_id,
        "rating_key": rating_key,
        "sent": None if not ok else {
            "action": ok["action"],
            "source": ok["source"] or "manual",
            "preset": names.name(ok["template_id"], ok["preset_id"]) if ok["preset_id"] else None,
            "at": ok["created_at"],
        },
        "failed": None if not failed else {"at": failed["created_at"], "error": failed["error_message"] or ""},
        # tracked: a fingerprint of what was sent is kept, so a scan can notice a change.
        "tracked": bool(poster_mark),
        "changed_at": poster_mark["drift_detected_at"] if poster_mark else None,
        "overlays": overlays,
        # Overlay Refresh can check this copy.
        "refreshable": bool(state) and not state.get("is_collection"),
        "retry": bool(retry) and server_id == db.get_server_id_for_rating_key(rating_key),
    }


def _options_json(server_id: str, rating_key: str) -> Optional[str]:
    rows = _rows("SELECT options_json FROM overlay_state WHERE server_id = ? AND rating_key = ? AND season_index = -1",
                 (server_id, rating_key))
    return rows[0]["options_json"] if rows else None


def with_shared(facts: Dict[str, Any], names) -> Dict[str, Any]:
    """Silo keeps one set of art per title for all its libraries: name the
    other libraries, and when the last send went through one of them, show that
    send here too ("Not sent" would be wrong: the poster is on this copy)."""
    shared = db.get_silo_shared_libraries(facts["server_id"], facts["rating_key"])
    facts["shares_with"] = [s["name"] for s in shared]
    facts["sent_via"] = None
    for s in shared:
        other = facts_for(facts["server_id"], s["rating_key"], names)
        if other["sent"] and (not facts["sent"] or (other["sent"]["at"] or "") > (facts["sent"]["at"] or "")):
            for k in ("sent", "tracked", "changed_at", "overlays"):
                facts[k] = other[k]
            facts["sent_via"] = s["name"]
    return facts


@router.get("/title-facts")
def api_title_facts(copy: List[str] = Query(default=[])):
    names = library_list._Names()
    out = []
    for c in copy[:MAX_COPIES]:
        server_id, sep, rating_key = c.partition(":")
        if sep and server_id and rating_key:
            out.append(with_shared(facts_for(server_id, rating_key, names), names))
    return {"copies": out}


@router.get("/title-ids")
def api_title_ids(rating_key: str, is_tv: bool = False) -> Dict[str, Optional[int]]:
    """v2.3.0-beta.12: a title's TMDb and TVDB id. One the library scan hasn't
    read yet is asked from the title's own server, so its page works right away."""
    from ..middleware.validation import validate_rating_key
    from ..item_ids import find_ids
    return find_ids(validate_rating_key(rating_key), is_tv)


@router.get("/title-overlay-data")
def api_title_overlay_data(server_id: str, rating_key: str, is_tv: bool = False, template_id: str = "",
                           preset_id: str = "") -> Dict[str, Any]:
    """v2.3.0-beta.19: what the overlay rules see for one copy of a title, and
    what each overlay draws on it or why not (overlay_data.py). Sends nothing."""
    from ..middleware.validation import validate_rating_key
    from ..overlay_data import for_copy
    return for_copy(server_id, validate_rating_key(rating_key), is_tv, template_id, preset_id)
