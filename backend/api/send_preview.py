"""What a bulk action on the library pages would do, before it does it.

Read only: nothing here sends, renders, changes a plan or calls a media server.
It goes by the database (library_list's rows, the poster plans, the overlay
records). Where the outcome needs a render or MediUX to be known, a title is
listed as "will be checked".

Per title, `group` is one of
  change  the action changes it
  check   can't be known without rendering or asking MediUX
  same    it stays as it is
  skip    left out, with the reason
The send itself stays with the endpoints the pages already use.
"""
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import database as db, library_list, poster_mode
from ..config import logger
from ..plan_names import MODE_NAMES

router = APIRouter()

MAX_PREVIEW_ITEMS = 2000
ACTIONS = ("send", "fix-overlays", "recheck", "set-plan")


class SendPreviewRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: Optional[str] = None
    media_type: str = "movie"
    action: str = "send"
    mode: Optional[str] = None  # set-plan: the new plan; None = back to the rules
    # set-plan: picked together with the plan (as in /poster-modes/set)
    overlay_template_id: Optional[str] = None
    overlay_preset_id: Optional[str] = None
    if_missing: Optional[str] = None
    items: List[Dict[str, Any]] = Field(default_factory=list)  # [{key, tmdb_id?, tvdb_id?, title?}]


def _server_name(server_id: str) -> str:
    try:
        from ..media_server import get_server_label
        return get_server_label(server_id) or server_id
    except Exception:
        return server_id


def _origin(row: Dict[str, Any], rules: List[Dict[str, Any]]) -> str:
    plan = row["plan"]
    if plan.get("follows"):
        return "Followed set"
    if plan.get("manual"):
        return "Set by hand"
    n = plan.get("rule")
    if n and 0 < n <= len(rules):
        return f"Tag rule: {rules[n - 1]['value']}"
    return "Library default"


class _Run:
    """One preview: the request, the list rows and what has been collected."""

    def __init__(self, req: SendPreviewRequest) -> None:
        self.req = req
        self.sid = req.server_id or "plex-1"
        self.lib = str(req.library_id)
        self.mt = req.media_type
        self.is_tv = req.media_type == "tv"
        res = library_list.rows_for(self.sid, self.lib, self.mt, req.items)
        self.rows = res["rows"]
        self.rules = res["rules"]
        self.gid = res.get("group_id") or ""
        self.servers: List[str] = []
        self.calls: List[Dict[str, Any]] = []
        self.keys: List[str] = []
        self.maybe: Optional[List[str]] = None  # set by unread()

    def ids(self, it: Dict[str, Any]) -> Tuple[Any, Any]:
        return it.get("tmdb_id"), (it.get("tvdb_id") if self.is_tv else None)

    def copies(self, it: Dict[str, Any]) -> List[Tuple[str, str, Any, str]]:
        """Every server's copy (server_id, rating_key, tmdb_id, library_id), the listed one first."""
        tmdb, tvdb = self.ids(it)
        key = poster_mode.item_key(self.mt, tmdb, tvdb)
        found = poster_mode._member_copies(self.gid, self.mt, key[0], key[1]) if key and self.gid else []
        if not found:
            found = [(self.sid, str(it["key"]), tmdb, self.lib)]
        return sorted(found, key=lambda c: (c[1] != str(it["key"]), c[0]))

    def on(self, copies) -> None:
        for c in copies:
            if c[0] not in self.servers:
                self.servers.append(c[0])

    def unread(self) -> None:
        """Servers of the group whose library has no titles here yet (the first
        scan is still running): the send finds the title there by its ids."""
        if self.maybe is None:
            self.maybe = []
            table = "tv_cache" if self.is_tv else "movie_cache"
            for s, lib in (poster_mode._group_shape(self.gid)[1] if self.gid else []):
                try:
                    with db.get_db() as conn:
                        known = conn.execute(f"SELECT 1 FROM {table} WHERE server_id = ? AND library_id = ? LIMIT 1", (s, lib)).fetchone()
                except Exception:
                    known = True
                if not known and s not in self.maybe:
                    self.maybe.append(s)

    def call(self, copy, it: Dict[str, Any]) -> None:
        tmdb, tvdb = self.ids(it)
        self.calls.append({"server_id": copy[0], "rating_key": str(copy[1]), "library_id": str(copy[3]),
                           "media_type": self.mt, "tmdb_id": tmdb, "tvdb_id": tvdb})

    def overlay_preset(self, copy, it: Dict[str, Any]) -> bool:
        from .. import overlay_only
        try:
            state = db.get_overlay_state(copy[0], str(copy[1]), None) or {}
            found = overlay_only.resolve_preset(state, self.mt, self.ids(it)[0], copy[0], copy[3],
                                                rating_key=str(copy[1]))
        except Exception as e:
            logger.debug("[PREVIEW] Overlay design lookup failed for %s: %s", copy[1], e)
            return False
        return bool(found and found.get("preset_id"))


def _send(run: _Run, it: Dict[str, Any], row: Dict[str, Any]) -> Tuple[str, str]:
    """Preview and send: what carrying out the current plan does (poster_plan.reconcile)."""
    mode = row["plan"]["mode"]
    origin = _origin(row, run.rules)
    followed = row["poster"]["source"] == "mediux_set"
    if followed and mode not in poster_mode.MEDIUX_MODES:
        return "same", "A followed MediUX set keeps it current"
    if mode == "leave_alone":
        return "skip", f"Don't touch ({origin})"
    copies = run.copies(it)
    if mode in poster_mode.MEDIUX_MODES:
        if row.get("kept_by_hand"):
            return "same", "You sent this poster by hand, so MediUX leaves it"
        if not it.get("tmdb_id"):
            return "skip", "No TMDb id"
        run.on(copies)
        run.call(copies[0], it)
        return "check", "MediUX sends only what is new"
    if mode == "overlay_only":
        ready = [c for c in copies if run.overlay_preset(c, it)]
        if not ready:
            return "skip", "No overlay design picked for it"
        run.on(ready)
        for c in ready:
            run.call(c, it)
        return "change", "Overlays drawn on the server's poster"
    if row.get("kept_by_hand"):
        return "same", "You kept the poster you sent by hand"
    from .. import auto_extras, poster_plan
    first = copies[0]
    tmdb, tvdb = run.ids(it)
    plan = poster_plan.plan_for(first[0], str(first[1]), first[3], run.is_tv, tmdb_id=tmdb, tvdb_id=tvdb)
    preset = plan.get("design_preset")
    if not preset:
        return "skip", "This library has no design. Pick one in Settings, Library groups"
    if not auto_extras.poster_on(first[0], first[3], run.is_tv):
        return "skip", "Sending posters is off for this library"
    run.on(copies)
    run.unread()
    run.call(first, it)
    reason = f"Simposter design: {preset.get('preset_name') or preset.get('preset_id')}"
    if row.get("conflict"):
        reason += ", replaces the poster you sent by hand"
    return "change", reason


def _fix(run: _Run, it: Dict[str, Any], row: Dict[str, Any]) -> Tuple[str, str]:
    """Fix overlays: what library_list.fix_overlays does with this title."""
    from .. import overlay_check
    ov = row.get("overlays") or {}
    mode = row["plan"]["mode"]
    if not ov.get("missing"):
        if mode == "leave_alone":
            return "skip", f"Don't touch ({_origin(row, run.rules)})"
        return "skip", "Not missing overlays"
    code = (ov.get("reason") or {}).get("code")
    copies = run.copies(it)
    if code == "imported":
        run.on(copies)
        return "change", "Keeps the followed set, now with overlays"
    if row["plan"].get("manual") and ov.get("set_by") in overlay_check.NOT_CHOSEN:
        run.on(copies)
        return "check", "Goes back to the tag rule or library default, which adds overlays"
    if mode in poster_mode.MEDIUX_MODES and it.get("tmdb_id"):
        run.on(copies)
        if code == "mediux_waiting":
            return "check", "Waiting for MediUX to have a poster"
        return "change", "MediUX poster sent again with overlays"
    ready = [c for c in copies if run.overlay_preset(c, it)]
    if not ready:
        return "skip", "No overlay design picked for it"
    run.on(ready)
    return "change", "Overlays drawn on the server's poster"


def _recheck_states(run: _Run) -> Tuple[Dict[Tuple[str, str], List[dict]], Dict[int, List[dict]]]:
    """The group's tracked posters: by (server, rating key), and season posters by TMDb id."""
    from .. import overlay_refresh
    by_key: Dict[Tuple[str, str], List[dict]] = {}
    seasons: Dict[int, List[dict]] = {}
    group = overlay_refresh.find_group(run.gid)
    for st in db.get_overlay_states(overlay_refresh.group_pairs(group)) if group else []:
        if overlay_refresh._is_collection_state(st):
            continue
        by_key.setdefault((st["server_id"], str(st["rating_key"])), []).append(st)
        if run.is_tv and st.get("media_type") == "tv" and st.get("season_index") is not None \
                and int(st["season_index"]) >= 0 and st.get("tmdb_id"):
            seasons.setdefault(int(st["tmdb_id"]), []).append(st)
    return by_key, seasons


def _recheck(run: _Run, it: Dict[str, Any], row: Dict[str, Any], tracked) -> Tuple[str, str]:
    """Re-check: an Overlay check run over this title's tracked posters."""
    from .. import overlay_refresh
    if row["plan"]["mode"] == "leave_alone" and row["poster"]["source"] != "mediux_set":
        return "skip", f"Don't touch ({_origin(row, run.rules)})"
    by_key, seasons = tracked
    states: List[dict] = []
    for c in run.copies(it):
        states += by_key.get((c[0], str(c[1])), [])
    if str(it.get("tmdb_id") or "").isdigit():
        states += seasons.get(int(it["tmdb_id"]), [])
    if not states:
        return "skip", "No overlays on record to check"
    for st in states:
        k = overlay_refresh.state_key(st)
        if k not in run.keys:
            run.keys.append(k)
        if st["server_id"] not in run.servers:
            run.servers.append(st["server_id"])
    return "check", "Sent again only if the overlays would now look different"


def _set_plan(run: _Run, it: Dict[str, Any], row: Dict[str, Any]) -> Tuple[str, str, bool]:
    """Set plan: (group, reason, whether it sends), going by poster_mode.set_manual
    and on_mode_change. MediUX plans and "Server's poster + overlays" start on the
    change; the others send nothing until the next automatic send."""
    from .. import overlay_only, plan_change
    mode = run.req.mode
    overlay = ({"template_id": run.req.overlay_template_id or "uniformlogo", "preset_id": run.req.overlay_preset_id}
               if run.req.overlay_preset_id else None)
    picked = mode is not None and bool(run.gid) and plan_change.differs(
        run.gid, run.mt, dict(it, tvdb_id=run.ids(it)[1]), mode, overlay,
        run.req.if_missing if "if_missing" in run.req.model_fields_set else plan_change.KEEP)
    tmdb, tvdb = run.ids(it)
    key = poster_mode.item_key(run.mt, tmdb, tvdb)
    if not key or not run.gid:
        return "skip", "No TMDb or TVDB id", False
    current, manual = row["plan"]["mode"], row["plan"].get("manual")
    if mode is None:
        if not manual:
            return "same", "Already goes by the rules", False
        with db.get_db() as conn:
            target = poster_mode.rule_plan(poster_mode._row(conn, run.gid, run.mt, key), run.gid)[0]
    else:
        target = mode
        if manual and current == mode and not picked:
            return "same", "Already set to this", False
    name = MODE_NAMES.get(target, target)
    follows = row["poster"]["source"] == "mediux_set"
    if target == current and not picked:
        return "change", f"Stays {name}, now {'by the rules' if mode is None else 'set by hand'}", False
    copies = run.copies(it)
    if target in poster_mode.MEDIUX_MODES:
        run.on(copies)
        return "check", f"{name}: MediUX then sends what it has", True
    if target == "overlay_only" and overlay:
        run.on(copies)
        return "change", f"{name}: overlays from {overlay_only.preset_name(overlay['template_id'], overlay['preset_id'])}", True
    if target == "overlay_only":
        undrawn = [c for c in copies if not overlay_only.has_drawn(c[0], c[1])]
        ready = [c for c in undrawn if run.overlay_preset(c, it)]
        if ready:
            run.on(ready)
            return "change", f"{name}: overlays drawn in about a minute", True
        if undrawn:
            return "change", f"{name}: no overlay design picked, so nothing is drawn", False
        return "change", f"{name}: nothing sent now", False
    if follows:
        return "change", f"{name}: the followed set stays until you stop following it", False
    return "change", f"{name}: nothing sent now", False


@router.post("/send-preview")
def api_send_preview(req: SendPreviewRequest):
    """What a bulk action would do to these titles. Changes and sends nothing."""
    if req.media_type not in ("movie", "tv"):
        raise HTTPException(status_code=400, detail="media_type must be 'movie' or 'tv'")
    if req.action not in ACTIONS:
        raise HTTPException(status_code=400, detail=f"action must be one of {', '.join(ACTIONS)}")
    if req.mode is not None and req.mode not in poster_mode.MODES:
        raise HTTPException(status_code=400, detail=f"Invalid poster mode: {req.mode}")
    if not req.library_id:
        raise HTTPException(status_code=400, detail="library_id is required")
    if len(req.items) > MAX_PREVIEW_ITEMS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_PREVIEW_ITEMS} titles at once")
    req.items = [it for it in req.items if it.get("key")]
    run = _Run(req)
    tracked = _recheck_states(run) if req.action == "recheck" else None
    out: List[Dict[str, Any]] = []
    for it in req.items:
        row = run.rows.get(str(it["key"]))
        sends = False
        if not row:
            group, reason = "skip", "Not found in this library"
        elif req.action == "set-plan":
            group, reason, sends = _set_plan(run, it, row)
        else:
            if req.action == "send":
                group, reason = _send(run, it, row)
            elif req.action == "fix-overlays":
                group, reason = _fix(run, it, row)
            else:
                group, reason = _recheck(run, it, row, tracked)
            sends = group in ("change", "check")
        out.append({"key": str(it["key"]), "title": it.get("title") or str(it["key"]),
                    "group": group, "reason": reason, "sends": sends})
    # Silo has one poster per title for all its libraries: say which others change.
    shared: Dict[str, int] = {}
    for call in run.calls:
        for s in db.get_silo_shared_libraries(call["server_id"], call["rating_key"]):
            shared[s["name"]] = shared.get(s["name"], 0) + 1
    return {"items": out,
            "shared": [{"name": k, "titles": n} for k, n in sorted(shared.items())],
            "servers": [{"id": s, "name": _server_name(s)} for s in run.servers]
                       + [{"id": s, "name": f"{_server_name(s)} (if it has the title)"} for s in run.maybe or [] if s not in run.servers],
            "calls": run.calls,
            "keys": run.keys,
            "group_id": run.gid or None,
            "sends": any(i["sends"] for i in out)}
