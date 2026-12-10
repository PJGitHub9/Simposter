"""Poster plans (v1.9.36): one way to describe what Simposter does with a title.

The poster modes grew one at a time (Full, Overlay only, Leave alone, MediUX
first, MediUX first with overlays, plus "import and follow a MediUX set"
outside the modes). Each mode is really an answer to the same three
questions, so a plan states them separately:

  poster     where the poster comes from
             "design"  a Simposter template and preset
             "mediux"  MediUX: your best-ranked creator ("ranked", falls back to
                       the design) or one set you follow ("set")
             "server"  the poster already on the server (another app's, or one
                       you uploaded); Simposter doesn't make one
  overlays   off, or the preset whose overlays are drawn on that poster
  on_change  what happens when the poster is changed on the server
             "put_back" | "redraw" | "notify" | "list" | "ignore"

This module only reads: it maps the stored modes and follows onto a plan,
the same decisions poster_mode.gate() and poster_drift make (tests check
they agree). `to_mode()` is the way back, for setting a plan. Rendering and
sending stay where they are (see reconcile()).
"""
import logging
from typing import Any, Dict, Optional, Tuple

from . import database as db

logger = logging.getLogger("simposter")

POSTER_SOURCES = ("design", "mediux", "server")
ON_CHANGE = ("put_back", "redraw", "notify", "list", "ignore")

# The Changed outside Simposter setting (poster_drift.ACTIONS) as a plan's on_change.
_DRIFT_TO_ON_CHANGE = {"off": "ignore", "list": "list", "notify": "notify", "resend": "put_back"}

LABELS = {
    "poster": {"design": "Simposter design", "mediux": "MediUX", "server": "Keep the server's poster"},
    "on_change": {
        "put_back": "Put ours back",
        "redraw": "Redraw the overlays on the new poster",
        "notify": "Tell me",
        "list": "List it in History",
        "ignore": "Do nothing",
    },
}


def _drift_on_change() -> str:
    try:
        from . import poster_drift
        return _DRIFT_TO_ON_CHANGE.get(poster_drift.get_action(), "list")
    except Exception:
        return "list"


def _follow_row(group_id: str, media_type: str, item_key: str) -> Optional[Dict[str, Any]]:
    """The show/movie poster's follow row, when it is following."""
    try:
        from . import mediux_follow as mf
        for r in mf.list_for_item(group_id, media_type, item_key):
            if r["piece"] == "poster" and int(r["season_index"]) == -1 and r["status"] == "following":
                return r
    except Exception as e:
        logger.debug("[PLAN] Follow lookup failed: %s", e)
    return None


def from_mode(mode: str, reason: str = "", followed: Optional[str] = None,
              follow: Optional[Dict[str, Any]] = None, drift_on_change: Optional[str] = None) -> Dict[str, Any]:
    """The plan for a stored mode. `followed` is poster_mode._followed_mode()
    ("leave_alone"/"overlay_only" when the poster follows a MediUX set),
    `follow` that follow row (set id, creator). No database reads apart from
    the Changed outside Simposter setting when `drift_on_change` is None."""
    from .poster_mode import automatic_mode
    automatic, _r = automatic_mode(mode, reason, followed)
    on_drift = drift_on_change or _drift_on_change()
    origin = "default" if not reason else ("manual" if reason == "manual" else "rule")
    plan: Dict[str, Any] = {"mode": mode, "origin": origin, "reason": reason, "automatic": automatic,
                            "mediux": None, "fallback": None}
    if mode in ("mediux", "mediux_overlay"):
        plan.update(poster="mediux", overlays=mode == "mediux_overlay", fallback="design",
                    mediux={"pick": "ranked"})
    elif mode == "overlay_only":
        plan.update(poster="server", overlays=True)
    elif mode == "leave_alone":
        plan.update(poster="server", overlays=False)
    elif followed:
        # Full, but the poster follows a MediUX set (imported and followed).
        plan.update(poster="mediux", overlays=followed == "overlay_only", origin="following",
                    mediux={"pick": "set", "set_id": (follow or {}).get("set_id"),
                            "creator": (follow or {}).get("creator")})
    else:
        # Full: the design's own preset draws its overlays, if it has any.
        plan.update(poster="design", overlays=None)
    # What a change on the server does: the same as poster_drift.check_after_download,
    # which goes by the automatic mode.
    if automatic == "leave_alone":
        plan["on_change"] = "ignore"
    elif automatic == "overlay_only":
        plan["on_change"] = "redraw"
    else:
        plan["on_change"] = on_drift
    return plan


def to_mode(poster: str, overlays: bool = False, pick: str = "ranked") -> Tuple[str, bool]:
    """The stored mode for a plan's choices, and whether it needs a MediUX set
    followed (pick "set": the import-and-follow path, mode Full)."""
    if poster not in POSTER_SOURCES:
        raise ValueError(f"poster must be one of {', '.join(POSTER_SOURCES)}")
    if poster == "design":
        return "full", False
    if poster == "server":
        return ("overlay_only" if overlays else "leave_alone"), False
    if pick == "set":
        return "full", True
    return ("mediux_overlay" if overlays else "mediux"), False


def _presets(plan: Dict[str, Any], server_id: str, library_id: Optional[str], media_type: str,
             group_id: str, item_key: Optional[str], rating_key: Optional[str], tmdb_id) -> None:
    """Fill in design_preset (the library's auto-generate preset: what
    automatic renders and MediUX fallbacks use) and overlay_preset."""
    from . import overlay_only
    design = overlay_only._group_auto_generate(server_id, library_id, media_type)
    plan["design_preset"] = ({"template_id": design.get("template_id"), "preset_id": design.get("preset_id"),
                              "preset_name": overlay_only.preset_name(design.get("template_id") or "uniformlogo",
                                                                      design["preset_id"])}
                             if design and design.get("preset_id") else None)
    ov = None
    try:
        if plan["mode"] == "mediux_overlay" and item_key:
            from . import mediux_first
            ov = mediux_first.overlay_preset(group_id, media_type, item_key, server_id, library_id,
                                             rating_key, tmdb_id)
        elif plan["overlays"] and rating_key:
            state = db.get_overlay_state(server_id, str(rating_key), None) or {}
            ov = overlay_only.resolve_preset(state, media_type, tmdb_id, server_id, library_id)
            if ov and ov.get("preset_id"):
                ov = dict(ov, preset_name=overlay_only.preset_name(ov.get("template_id") or "uniformlogo",
                                                                   ov["preset_id"]))
    except Exception as e:
        logger.debug("[PLAN] Overlay preset lookup failed: %s", e)
    plan["overlay_preset"] = ov or None


def plan_for(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
             tmdb_id=None, tvdb_id=None, with_presets: bool = True) -> Dict[str, Any]:
    """The plan for a library item. Read only (unlike gate(), it never nudges
    MediUX first or re-reads labels and tags). Never raises."""
    from . import poster_mode, custom_posters
    server_id = server_id or "plex-1"
    media_type = "tv" if is_tv else "movie"
    try:
        mode, reason = poster_mode.effective_for_item(server_id, str(rating_key), library_id, is_tv,
                                                      tmdb_id=tmdb_id, tvdb_id=tvdb_id)
        followed = None
        follow = None
        group_id, ikey = "", None
        res = poster_mode._resolve(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        if res:
            group_id = res[0]
            tmdb = res[2][1] if res[2][0] == "tmdb" else tmdb_id
            tvdb = res[2][1] if res[2][0] == "tvdb" else tvdb_id
            ikey = custom_posters._item_key(media_type, tmdb, tvdb)
        if mode in ("full",) + poster_mode.MEDIUX_MODES:
            followed = poster_mode._followed_mode(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
            if followed and group_id and ikey:
                follow = _follow_row(group_id, media_type, ikey)
        plan = from_mode(mode, reason, followed, follow)
        plan.update(group_id=group_id, media_type=media_type, item_key=ikey)
        if with_presets:
            lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
            _presets(plan, server_id, lib, media_type, group_id, ikey, str(rating_key), tmdb_id)
        return plan
    except Exception as e:
        logger.warning("[PLAN] lookup failed for %s, treating it as a Simposter design: %s", rating_key, e)
        return dict(from_mode("full", "", None, None, "list"), group_id="", media_type=media_type, item_key=None)


def describe(plan: Dict[str, Any]) -> str:
    """One line for logs and the UI: "MediUX (best-ranked creator, else the design) + overlays; on change: do nothing"."""
    poster = LABELS["poster"].get(plan.get("poster"), plan.get("poster"))
    mx = plan.get("mediux") or {}
    if plan.get("poster") == "mediux":
        poster += " (best-ranked creator, else the design)" if mx.get("pick") == "ranked" else \
            f" (following {mx.get('creator') or 'a set'})"
    ov = " + overlays" if plan.get("overlays") else ""
    return f"{poster}{ov}; on change: {LABELS['on_change'].get(plan.get('on_change'), plan.get('on_change'))}"


def reconcile(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
              tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """Carry out a title's plan now ("Apply"). Routes to the code that already
    does each part; nothing new is rendered here:
      design            the auto-generate render (webhook pipeline)
      mediux, ranked    MediUX first (mediux_first.apply_now)
      mediux, set       the follow job keeps it current; nothing to do now
      server + overlays overlays drawn on the server's poster
      server            nothing
    Returns {"action": ..., "status": "queued"|"done"|"skipped", "reason"}."""
    plan = plan_for(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
    lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
    media_type = plan["media_type"]
    if plan["poster"] == "mediux" and (plan.get("mediux") or {}).get("pick") == "ranked":
        from . import mediux_first
        tmdb = tmdb_id or (db.get_ids_for_rating_key(str(rating_key)) or (None, None))[0]
        if not tmdb:
            return {"action": "mediux", "status": "skipped", "reason": "no TMDb id"}
        ok = mediux_first.apply_now(server_id, lib, media_type, int(tmdb), tvdb_id)
        return {"action": "mediux", "status": "queued" if ok else "skipped", "reason": ""}
    if plan["poster"] == "mediux":
        return {"action": "mediux_follow", "status": "skipped", "reason": "the follow job keeps it current"}
    if plan["poster"] == "server":
        if not plan["overlays"]:
            return {"action": "none", "status": "skipped", "reason": "the server's poster is kept"}
        from . import overlay_only
        res = overlay_only.on_external_poster(server_id, str(rating_key), None)
        return {"action": "overlays", "status": "done" if res.get("status") == "ok" else "skipped",
                "reason": res.get("reason") or ""}
    preset = plan.get("design_preset")
    if not preset:
        return {"action": "design", "status": "skipped", "reason": "this library has no auto-generate preset"}
    from .api.webhooks import process_webhook_poster_generation
    process_webhook_poster_generation(rating_key=str(rating_key), template_id=preset["template_id"] or "uniformlogo",
                                      preset_id=preset["preset_id"], auto_send=True, auto_labels=[],
                                      library_id=lib, is_tv=is_tv, server_id=server_id, source="manual",
                                      mode_checked=True)
    return {"action": "design", "status": "done", "reason": ""}
