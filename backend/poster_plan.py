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
from typing import Any, Dict, List, Optional, Tuple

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
        "list": "List it in Activity",
        "ignore": "Do nothing",
    },
}


def _drift_on_change() -> str:
    try:
        from . import poster_drift
        return _DRIFT_TO_ON_CHANGE.get(poster_drift.get_action(), "list")
    except Exception:
        return "list"


def _library_drift_action(server_id: str, rating_key: str, library_id: Optional[str],
                          is_tv: bool) -> Optional[str]:
    """The library group's own drift action (poster_drift.ACTIONS), or None."""
    try:
        from . import config, poster_drift
        lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
        if not lib:
            return None
        return poster_drift.group_action(config.get_library_group_for(server_id, str(lib), "tv" if is_tv else "movie"))
    except Exception:
        return None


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


def other_follows(group_id: str, media_type: str, item_key: str) -> Optional[Dict[str, Any]]:
    """When the show/movie poster follows no set but other pieces do (the set
    had no show poster, say): {creators, pieces} so the Poster plan can say the
    title follows a set (pr-116 edits). None otherwise. Never raises."""
    try:
        from . import mediux_follow as mf
        rows = [r for r in mf.list_for_item(group_id, media_type, item_key) if r["status"] == "following"]
    except Exception:
        return None
    if not rows or any(r["piece"] == "poster" and int(r["season_index"]) == -1 for r in rows):
        return None
    names = {"poster": "season posters", mf.TITLE_CARD: "title cards"}
    pieces: List[str] = []
    for r in rows:
        n = names.get(r["piece"]) or r["piece"].replace("_", " ")
        if n not in pieces:
            pieces.append(n)
    creators = sorted({r.get("creator") or "" for r in rows} - {""})
    return {"creators": creators, "pieces": pieces}


def on_change_options(plan: Dict[str, Any]) -> list:
    """What "If it changes on the server" can be set to for this plan (v1.9.38).
    Put back needs something to put back: Simposter's render, or MediUX's
    current piece (best creator; a followed set's piece isn't kept)."""
    poster, overlays = plan.get("poster"), plan.get("overlays")
    if poster == "design":
        return ["put_back", "notify", "list", "ignore"]
    if poster == "server":
        return ["redraw", "notify", "list", "ignore"] if overlays else ["ignore"]
    opts = ["put_back"] if (plan.get("mediux") or {}).get("pick") == "ranked" else []
    if overlays:
        opts.append("redraw")
    return opts + ["notify", "list", "ignore"]


def from_mode(mode: str, reason: str = "", followed: Optional[str] = None,
              follow: Optional[Dict[str, Any]] = None, drift_on_change: Optional[str] = None,
              on_change_override: Optional[str] = None) -> Dict[str, Any]:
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
    elif followed:
        # The poster follows a MediUX set (imported and followed). An import
        # stores Overlay only / Leave alone so the poster stays put if the
        # follow ever stops; while it follows, the set is the poster's source
        # and the follow decides the overlays (v1.9.42).
        plan.update(poster="mediux", overlays=followed == "overlay_only", origin="following",
                    mediux={"pick": "set", "set_id": (follow or {}).get("set_id"),
                            "creator": (follow or {}).get("creator")})
    elif mode == "overlay_only":
        plan.update(poster="server", overlays=True)
    elif mode == "leave_alone":
        plan.update(poster="server", overlays=False)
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
    # Per title (v1.9.38): a choice made in the editor wins while the plan allows it.
    plan["on_change_default"] = plan["on_change"]
    plan["on_change_options"] = on_change_options(plan)
    plan["on_change_custom"] = False
    if on_change_override and on_change_override in plan["on_change_options"]:
        plan["on_change"] = on_change_override
        plan["on_change_custom"] = True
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
    """Fill in design_preset (a rule's preset, else the library's design
    preset: what automatic renders and MediUX fallbacks use) and overlay_preset."""
    from . import overlay_only
    design = None
    if rating_key and plan.get("mode") == "full":
        # v1.9.89: a "Simposter design" rule's preset wins over the library's.
        from . import design_preset
        design = design_preset.for_title(server_id, rating_key, library_id, media_type == "tv", tmdb_id)
    if not design and plan.get("mode") in ("mediux", "mediux_overlay"):
        from . import design_preset
        from . import piece_plan
        rule = piece_plan.title_rule(server_id, rating_key, library_id, media_type == "tv", tmdb_id) if rating_key else None
        design = design_preset.mediux_fallback(server_id, library_id, media_type, rule,
                                               group_id=group_id or None, item_key=item_key)
        # v2.2.0: the title's own "If missing", for the plan card's third row.
        from . import overlay_check
        plan["if_missing_title"] = overlay_check.if_missing(group_id or None, media_type, item_key)
        plan["if_missing_none"] = not (design and design.get("preset_id"))
        # What "rule or library" gives when the title has no pick of its own.
        inherited = (design_preset.mediux_fallback(server_id, library_id, media_type, rule)
                     if plan["if_missing_title"] else design)
        plan["if_missing_inherited"] = (overlay_only.preset_name(inherited.get("template_id") or "uniformlogo",
                                                                 inherited["preset_id"])
                                        if inherited and inherited.get("preset_id") else None)
    elif not design:
        design = overlay_only.overlay_design_preset(server_id, library_id, media_type)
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
            ov = overlay_only.resolve_preset(state, media_type, tmdb_id, server_id, library_id,
                                             rating_key=str(rating_key))
            if ov and ov.get("preset_id"):
                ov = dict(ov, preset_name=overlay_only.preset_name(ov.get("template_id") or "uniformlogo",
                                                                   ov["preset_id"]))
    except Exception as e:
        logger.debug("[PLAN] Overlay design lookup failed: %s", e)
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
        if mode in ("full", "overlay_only", "leave_alone") + poster_mode.MEDIUX_MODES:
            followed = poster_mode._followed_mode(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
            if followed and group_id and ikey:
                follow = _follow_row(group_id, media_type, ikey)
        override = _override(group_id, media_type, res[2]) if res else None
        # The library's own "If it changes on the server" (v1.9.83), else the History setting.
        lib_action = _library_drift_action(server_id, str(rating_key), library_id, is_tv)
        drift = _DRIFT_TO_ON_CHANGE.get(lib_action or "", None)
        plan = from_mode(mode, reason, followed, follow, drift_on_change=drift, on_change_override=override)
        plan["on_change_from"] = "library" if drift else "history"
        plan.update(group_id=group_id, media_type=media_type, item_key=ikey)
        plan["paused"] = _paused(plan, group_id, media_type, ikey, res[2]) if group_id and ikey else None
        plan["set_pieces"] = (other_follows(group_id, media_type, ikey)
                              if group_id and ikey and plan.get("origin") != "following" else None)
        if with_presets:
            lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
            _presets(plan, server_id, lib, media_type, group_id, ikey, str(rating_key), tmdb_id)
        plan["now"] = _now(plan, str(rating_key), group_id, media_type, ikey)
        if with_presets:
            plan["why"] = why(plan, server_id, str(rating_key))
            if res and plan.get("origin") != "following":
                extra = rule_contest(group_id, media_type, res[2], mode, reason)
                if extra:
                    plan["why"] = (plan["why"] + " " + extra).strip()
            plan["last_send"] = last_send(server_id, str(rating_key))
        if with_presets:
            # v1.9.121: each piece, what it resolves to and which rule decided it.
            from . import piece_plan
            plan["pieces_plan"] = piece_plan.title_pieces(server_id, str(rating_key), library_id, is_tv, plan,
                                                          tmdb_id, tvdb_id)
        return plan
    except Exception as e:
        logger.warning("[PLAN] lookup failed for %s, treating it as a Simposter design: %s", rating_key, e)
        return dict(from_mode("full", "", None, None, "list"), group_id="", media_type=media_type, item_key=None)


def describe(plan: Dict[str, Any]) -> str:
    """One line for logs and the UI: "MediUX (best-ranked creator, else the design) + overlays; on change: do nothing"."""
    poster = LABELS["poster"].get(plan.get("poster"), plan.get("poster"))
    mx = plan.get("mediux") or {}
    if plan.get("poster") == "mediux":
        poster += " (top creator, else the design)" if mx.get("pick") == "ranked" else \
            f" (following {mx.get('creator') or 'a set'})"
    ov = " + overlays" if plan.get("overlays") else ""
    return f"{poster}{ov}; on change: {LABELS['on_change'].get(plan.get('on_change'), plan.get('on_change'))}"


def reconcile(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
              tmdb_id=None, tvdb_id=None, poster_only: bool = False) -> Dict[str, Any]:
    """Carry out a title's plan now ("Apply"). Routes to the code that already
    does each part; nothing new is rendered here:
      design            the auto-generate render (webhook pipeline)
      mediux, ranked    MediUX first (mediux_first.apply_now)
      mediux, set       the follow job keeps it current; nothing to do now
      server + overlays overlays drawn on the server's poster
      server            nothing
    `poster_only` (the title page's button): the design's poster alone, without the
    library's backdrop, thumb art or title cards, and also when its Auto-send is off.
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
        return {"action": "design", "status": "skipped", "reason": "this library has no auto-generate design"}
    _unkeep(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)  # asked for: "Keep mine" is over
    from .api import webhooks
    from . import send_outcome
    with send_outcome.collect() as sent:
        make = webhooks._process_webhook_poster_generation if poster_only else webhooks.process_webhook_poster_generation
        make(rating_key=str(rating_key), template_id=preset["template_id"] or "uniformlogo",
             preset_id=preset["preset_id"], auto_send=True, auto_labels=[],
             library_id=lib, is_tv=is_tv, server_id=server_id, source="manual", mode_checked=True)
        # The other servers get theirs from Plex's render, so when Plex fails they
        # were never tried. Render for each of them instead.
        key = str(plan.get("item_key") or "")
        if server_id == "plex-1" and sent and not any(e["ok"] or e["server_id"] != "plex-1" for e in sent) and ":" in key:
            from .poster_mode import _member_copies
            for sid, rk, _tmdb, copy_lib in _member_copies(plan["group_id"], media_type, *key.split(":", 1)):
                # One render can already have gone to several linked servers.
                if sid not in {e["server_id"] for e in sent}:
                    webhooks._process_webhook_poster_generation(
                        rk, preset["template_id"] or "uniformlogo", preset["preset_id"], True, [], copy_lib,
                        is_tv=is_tv, server_id=sid, source="manual", mode_checked=True)
    return {"action": "design", **send_outcome.summary(sent)}


# --- Per-title "If it changes on the server" (v1.9.38) ------------------------------

_OC_TABLE = ("CREATE TABLE IF NOT EXISTS poster_plan_on_change (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
             "id_type TEXT NOT NULL, item_id TEXT NOT NULL, on_change TEXT NOT NULL, updated_at TEXT, "
             "PRIMARY KEY (group_id, media_type, id_type, item_id))")


def _override(group_id: str, media_type: str, key) -> Optional[str]:
    try:
        with db.get_db() as conn:
            conn.execute(_OC_TABLE)
            r = conn.execute("SELECT on_change FROM poster_plan_on_change WHERE group_id=? AND media_type=? "
                             "AND id_type=? AND item_id=?", (group_id, media_type, key[0], key[1])).fetchone()
        return r[0] if r else None
    except Exception as e:
        logger.debug("[PLAN] on_change lookup failed: %s", e)
        return None


def set_on_change(group_id: str, media_type: str, items, on_change: Optional[str]) -> int:
    """Store (or with None clear) the titles' own "If it changes" choice.
    A choice the title's plan doesn't offer is kept but not used."""
    from .poster_mode import item_key
    if on_change is not None and on_change not in ON_CHANGE:
        raise ValueError(f"on_change must be one of {', '.join(ON_CHANGE)}")
    n = 0
    with db.get_db() as conn:
        conn.execute(_OC_TABLE)
        for it in items:
            key = item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id"))
            if not key:
                continue
            if on_change is None:
                conn.execute("DELETE FROM poster_plan_on_change WHERE group_id=? AND media_type=? AND id_type=? "
                             "AND item_id=?", (group_id, media_type, key[0], key[1]))
            else:
                conn.execute("INSERT OR REPLACE INTO poster_plan_on_change VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
                             (group_id, media_type, key[0], key[1], on_change))
            n += 1
    return n


def change_override(server_id: str, rating_key: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """For poster_drift: the title's own "If it changes" choice when it has one
    its plan allows, with the plan; else (None, None) and the usual handling
    applies. A season poster uses its show's choice."""
    from .poster_mode import _resolve, infer_is_tv
    try:
        is_tv = infer_is_tv(rating_key)
        res = _resolve(server_id, str(rating_key), None, is_tv)
        if not res or not _override(res[0], res[1], res[2]):
            return None, None
        plan = plan_for(server_id, str(rating_key), None, is_tv, with_presets=False)
        return (plan["on_change"], plan) if plan.get("on_change_custom") else (None, None)
    except Exception as e:
        logger.debug("[PLAN] change override failed for %s: %s", rating_key, e)
        return None, None


def put_back(server_id: str, rating_key: str, plan: Dict[str, Any]) -> bool:
    """"Put ours back" for a changed poster: MediUX's current piece for a MediUX
    plan, else Simposter's last render (poster_drift.resend)."""
    if plan.get("poster") == "mediux" and (plan.get("mediux") or {}).get("pick") == "ranked":
        from . import mediux_first
        tmdb, tvdb = db.get_ids_for_rating_key(str(rating_key))
        lib = db.get_library_id_for_rating_key(str(rating_key))
        if not tmdb or not lib:
            return False
        return mediux_first.apply_now(server_id, lib, plan["media_type"], int(tmdb), tvdb, resend=True)
    from . import poster_drift
    return poster_drift.resend(server_id, str(rating_key))


# --- What the plan is doing right now (v1.9.43) ----------------------------------

_RETRY_WHY = {
    "poster_fallback": "no poster the design accepts, for example no textless one",
    "logo_fallback": "no logo the design accepts",
    "no_logo": "no logo",
    "no_logo_and_poster_fallback": "no poster the design accepts and no logo",
    "manual_textless_pending": "no textless poster",
    "no_poster": "no poster art on TMDb or Fanart yet",
}


def _now(plan: Dict[str, Any], rating_key: str, group_id: str, media_type: str,
         ikey: Optional[str]) -> Optional[Dict[str, Any]]:
    """A fallback in use, or a wait for something better: {kind, text}, else
    None. Read only, never raises.
      design: the title is in the retry queue (the preset couldn't be met, so
              its fallback was sent, or a better-ranked MediUX creator may post)
      mediux: MediUX first sent the auto-generate design (no ranked creator has
              it yet), or a creator below your #1"""
    try:
        if plan.get("poster") == "design" and rating_key:
            with db.get_db() as conn:
                r = conn.execute("SELECT * FROM poster_retry_queue WHERE rating_key=? AND status='pending'",
                                 (rating_key,)).fetchone()
            if not r:
                # Only a boxset's new title, and only until its poster has gone out.
                if ikey and str(ikey).startswith("tmdb:"):
                    from . import mediux_boxset
                    box = mediux_boxset.claims(group_id, media_type, str(ikey).split(":", 1)[1])
                    if box:
                        name = box if box.startswith("a ") else f"The {box} boxset"
                        return {"kind": "boxset", "text": f"{name[0].upper()}{name[1:]} you follow sends this title's poster."}
                return None
            r = dict(r)
            from . import overlay_only
            name = overlay_only.preset_name(r.get("template_id") or "uniformlogo", r.get("preset_id") or "") \
                if r.get("preset_id") else "The design"
            parts = []
            why = _RETRY_WHY.get(r.get("reason") or "")
            if why:
                parts.append(f"{name} can't be made yet ({why}), so its fallback is used.")
            sent = r.get("sent_creator")
            if sent:
                parts.append(f"The poster used is {sent}'s from MediUX.")
            if r.get("creator_wait"):
                parts.append("A better MediUX creator's poster replaces it when one posts.")
            if why:
                parts.append(f"Simposter keeps trying and switches to {name} when it can.")
            return {"kind": "design_fallback" if why else "creator_wait", "text": " ".join(parts)} if parts else None
        if plan.get("mode") in ("mediux", "mediux_overlay") and ikey:
            from . import mediux_first, mediux_ranking
            with db.get_db() as conn:
                conn.execute(mediux_first._TABLE)
                r = conn.execute("SELECT source FROM mediux_first_pieces WHERE group_id=? AND media_type=? "
                                 "AND item_key=? AND season_index=-1", (group_id, media_type, ikey)).fetchone()
            src = r[0] if r else None
            if src == "template":
                preset = (plan.get("design_preset") or {}).get("preset_name") or "the library's design"
                return {"kind": "mediux_fallback",
                        "text": f"None of your ranked MediUX creators has this yet, so {preset} was sent. "
                                f"It switches to one of your creators's poster when one posts."}
            if src == mediux_first.SERVER_OV:
                return {"kind": "mediux_fallback",
                        "text": "None of your ranked MediUX creators has this yet, so the server's poster was kept "
                                "and the plan's overlays were drawn on it. It switches to one of your creators's poster "
                                "when one posts."}
            if src == "mediux":
                f = _follow_row(group_id, media_type, ikey)
                creator = (f or {}).get("creator") or ""
                rank = mediux_ranking.rank_of(creator)
                if creator and 0 < rank < mediux_ranking.UNRANKED:
                    return {"kind": "creator_wait",
                            "text": f"Using {creator}'s poster (your #{rank + 1} creator). "
                                    f"It moves to a better creator when one posts."}
    except Exception as e:
        logger.debug("[PLAN] Status lookup failed: %s", e)
    return None


# --- Why this poster (v2.1.19) -----------------------------------------------------

_SENT_ACTIONS = ("sent_to_plex", "resent_to_plex", "sent_to_media_server", "overlay_only_sent", "overlay_refresh")


def _origin_text(plan: Dict[str, Any]) -> str:
    reason = plan.get("reason") or ""
    if plan.get("origin") == "following":
        creator = (plan.get("mediux") or {}).get("creator")
        return f"Follows {creator}'s MediUX set" if creator else "Follows a MediUX set"
    if reason == "manual":
        return "Set by hand"
    if reason == "library default" or not reason:
        return "Library default"
    return f"Tag rule ({reason})"


def last_send(server_id: str, rating_key: str) -> Optional[Dict[str, Any]]:
    """What Simposter last put on this poster: {kind: "poster"|"overlays", preset_id, at (UTC)}, else None."""
    try:
        marks = ",".join("?" * len(_SENT_ACTIONS))
        with db.get_db() as conn:
            r = conn.execute(f"SELECT action, preset_id, created_at FROM poster_history WHERE rating_key=? "
                             f"AND (server_id=? OR server_id IS NULL) AND action IN ({marks}) "
                             f"AND (status IS NULL OR status='success') ORDER BY datetime(created_at) DESC LIMIT 1",
                             (rating_key, server_id) + _SENT_ACTIONS).fetchone()
        if not r:
            return None
        kind = "overlays" if r["action"] in ("overlay_only_sent", "overlay_refresh") else "poster"
        return {"kind": kind, "preset_id": r["preset_id"], "at": r["created_at"]}
    except Exception:
        return None


from .plan_names import MODE_NAMES as _PLAN_NAMES  # noqa: E402


def rule_contest(group_id: str, media_type: str, key, mode: str, reason: str) -> str:
    """v2.1.21: when the title has two or more tags or labels whose rules want
    different poster plans, one plain sentence on which won and why. Set by
    hand and the library default don't contest. Never raises."""
    try:
        from . import poster_mode as pm
        if not reason or reason in ("manual", pm.DEFAULT_REASON):
            return ""
        hits = pm.stored_hits_for(group_id, media_type, tuple(key)) or []
        if len(hits) < 2:
            return ""
        rules = {pm.rule_ident(r): r for r in reversed(pm.rules_for(group_id))}
        order = [pm.rule_ident(r) for r in pm.rules_for(group_id)]
        arr_type = None
        if any(h.startswith("arr_tag:") for h in hits):
            arr_type = pm.group_arr(group_id, max_age=None)[1]
        posters = [rules[h] for h in hits if h in rules and rules[h].get("mode") not in (None, pm.LIBRARY_POSTER)]
        winner = next((r for r in posters if r["mode"] == mode and pm._rule_reason(r, arr_type) == reason), None)
        if not winner:
            winner = next((r for r in posters if r["mode"] == mode), None)
        losers = [r for r in posters if r["mode"] != mode]
        if not winner or not losers:
            return ""
        other = losers[0]
        w_rank, o_rank = pm._RULE_RANK.get(winner["mode"], 0), pm._RULE_RANK.get(other["mode"], 0)
        if w_rank > o_rank:
            because = "the more hands-off plan wins"
        elif winner["source"] != other["source"]:
            because = "a Plex label rule wins a tie with a tag rule" if winner["source"] == "plex_label" else "it's the stronger match"
        else:
            wi = order.index(pm.rule_ident(winner)) if pm.rule_ident(winner) in order else 0
            oi = order.index(pm.rule_ident(other)) if pm.rule_ident(other) in order else 0
            because = "it's higher in the rule list" if wi < oi else "it wins the tie"
        more = f" and {len(losers) - 1} more" if len(losers) > 1 else ""
        return (f"It also has the {pm._rule_reason(other, arr_type)}{more}, which asks for "
                f"{_PLAN_NAMES.get(other['mode'], other['mode'])}; the {pm._rule_reason(winner, arr_type)} wins "
                f"because {because}.")
    except Exception as e:
        logger.debug("[PLAN] Rule contest line failed for %s: %s", key, e)
        return ""


def why(plan: Dict[str, Any], server_id: str, rating_key: str) -> str:
    """One plain line on why the poster looks the way it does: where the plan
    comes from and what it does (last_send() says when Simposter last sent
    it). Never raises."""
    try:
        parts = [_origin_text(plan) + ":"]
        poster, overlays = plan.get("poster"), plan.get("overlays")
        ov = (plan.get("overlay_preset") or {}).get("preset_name")
        design = (plan.get("design_preset") or {}).get("preset_name")
        if poster == "server":
            if not overlays:
                parts.append("keeps the server's poster and Simposter doesn't touch it.")
            else:
                from . import overlay_only
                drawn = overlay_only.has_drawn(server_id, rating_key)
                name = ov or "no design"
                parts.append(f"keeps the server's poster and adds overlays from {name}.")
                if not drawn:
                    parts.append("Overlays aren't drawn on it yet." if ov
                                 else "No overlays can be drawn until a design is picked in Settings, Library groups.")
        elif poster == "mediux":
            from . import mediux_client
            if not mediux_client.is_enabled():
                parts.append("the poster would come from MediUX, but MediUX is off in Settings, Artwork sources, "
                             "so the poster stays as it is.")
            elif (plan.get("mediux") or {}).get("pick") == "set":
                parts.append("the set sends its poster" + (", with overlays." if overlays else "."))
            else:
                parts.append("the poster comes from your top MediUX creator who has it"
                             + (f", else {design}" if design else ", else the server's poster is kept")
                             + (f", with overlays from {ov}." if overlays and ov else
                                (", with overlays (no design with overlays found)." if overlays else ".")))
                now = plan.get("now") or {}
                if now.get("text"):
                    parts.append(now["text"])
        else:
            parts.append(f"Simposter design with {design}." if design else "Simposter design.")
        return " ".join(parts)
    except Exception as e:
        logger.debug("[PLAN] Why line failed for %s: %s", rating_key, e)
        return ""


# --- Paused by a hand send (v1.9.38) --------------------------------------------------

def _paused(plan: Dict[str, Any], group_id: str, media_type: str, ikey: str, key=None) -> Optional[Dict[str, Any]]:
    """What a hand send paused: MediUX pieces kept as you sent them, a poster
    with "Keep mine" on a Simposter design plan (kept.py), or a followed MediUX set that stopped because you changed its poster."""
    try:
        if plan["mode"] in ("mediux", "mediux_overlay"):
            from . import mediux_first
            pieces = mediux_first.paused_pieces(group_id, media_type, ikey)
            if pieces:
                return {"kind": "mediux", "pieces": [mediux_first._label(i) for i in pieces]}
            return None
        if plan["mode"] == "full" and plan["poster"] == "design":
            from . import kept
            if kept.is_kept(group_id, media_type, key):
                return {"kind": "kept", "pieces": ["poster"]}
        if plan["poster"] in ("design", "server"):
            from . import mediux_follow as mf
            rows = [r for r in mf.list_for_item(group_id, media_type, ikey)
                    if r["piece"] == "poster" and int(r["season_index"]) == -1]
            if rows and rows[0]["status"] == "dropped" and (rows[0].get("status_reason") or "") == "Changed by hand":
                return {"kind": "set", "creator": rows[0].get("creator") or "", "set_id": str(rows[0].get("set_id") or ""),
                        "with_overlays": bool(rows[0].get("with_overlays")), "pieces": ["poster"]}
    except Exception as e:
        logger.debug("[PLAN] Pause lookup failed: %s", e)
    return None


def _unkeep(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool, tmdb_id=None, tvdb_id=None) -> None:
    from . import kept, poster_mode
    res = poster_mode._resolve(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
    if res:
        kept.forget(res[0], res[1], [res[2]])


def resume(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
           tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """"Resume plan": undo the pause. MediUX: the paused pieces go back to
    MediUX and are sent now. A followed set: follow it again and send the
    set's poster (and the other pieces dropped by hand) in the background.
    "Keep mine" on a design: the design makes the poster again, now."""
    plan = plan_for(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, with_presets=False)
    paused = plan.get("paused")
    if not paused:
        return {"status": "skipped", "reason": "nothing is paused"}
    if paused["kind"] == "kept":
        _unkeep(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        plan = plan_for(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, with_presets=False)
        paused = plan.get("paused")
        if not paused:  # else: kept after a followed set stopped; follow it again
            import threading
            threading.Thread(target=reconcile, args=(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, True),
                             daemon=True).start()
            return {"status": "queued", "reason": ""}
    lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
    tmdb, tvdb = db.get_ids_for_rating_key(str(rating_key))
    tmdb, tvdb = tmdb or tmdb_id, tvdb or tvdb_id
    if not tmdb:
        return {"status": "skipped", "reason": "no TMDb id"}
    media_type = plan["media_type"]
    if paused["kind"] == "mediux":
        from . import mediux_first
        _unkeep(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        ok = mediux_first.resume(plan["group_id"], media_type, int(tmdb), tvdb)
        return {"status": "queued" if ok else "skipped", "reason": ""}
    from . import mediux_follow as mf, overlay_only
    pieces = sorted({r["piece"] for r in mf.list_for_item(plan["group_id"], media_type, plan["item_key"])
                     if r["status"] == "dropped" and (r.get("status_reason") or "") == "Changed by hand"
                     and r["piece"] != mf.TITLE_CARD})
    preset = None
    if paused.get("with_overlays"):
        state = db.get_overlay_state(server_id, str(rating_key), None) or {}
        preset = overlay_only.resolve_preset(state, media_type, tmdb, server_id, lib)

    def run():
        res = mf.import_set(server_id, str(lib), media_type, int(tmdb), tvdb, paused["set_id"], pieces or ["poster"],
                            paused.get("with_overlays", False), overlay_preset=preset)
        logger.info("[PLAN] Resumed following %s's set for %s: sent %s", paused.get("creator"), plan["item_key"],
                    ", ".join(res.get("sent") or []) or "nothing")
    import threading
    threading.Thread(target=run, daemon=True).start()
    return {"status": "queued", "reason": ""}


def choose_overlays(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                    template_id: str, preset_id: str, tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """The overlay preset picked in the card (v1.9.44), drawn now in the
    background. MediUX (ranked) + overlays: remembered for the title and the
    MediUX posters sent again (mediux_first.choose_overlay_preset). Keep
    server poster + overlays, or a followed set with overlays: drawn on the
    poster by overlay_only.apply_for_title, which records it as the preset
    last drawn, so later redraws and the set's updates use it. A Simposter
    design draws its own preset's overlays: nothing to pick."""
    plan = plan_for(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, with_presets=False)
    if not plan.get("overlays") or plan.get("poster") == "design":
        return {"status": "error", "reason": "This poster plan has no overlays to pick"}
    lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
    tmdb, tvdb = db.get_ids_for_rating_key(str(rating_key))
    tmdb, tvdb = tmdb or tmdb_id, tvdb or tvdb_id
    media_type = plan["media_type"]
    if plan.get("mode") == "mediux_overlay":
        from . import mediux_first
        if not tmdb:
            return {"status": "error", "reason": "no TMDb id"}
        ok = mediux_first.choose_overlay_preset(server_id, lib, media_type, int(tmdb), tvdb, template_id, preset_id)
        return {"status": "queued" if ok else "error", "reason": "" if ok else "not a MediUX + overlays title"}
    from . import overlay_only, mediux_follow as mf
    following = plan.get("origin") == "following"
    # Not a hand change: a followed set keeps following, and its source says who drew it.
    source = mf.SOURCE if following else "overlay_refresh"

    def run():
        res = overlay_only.apply_for_title(server_id, str(rating_key), lib, is_tv, template_id or "uniformlogo",
                                           preset_id, source, include_series=True, include_seasons=is_tv,
                                           tmdb_id=tmdb, tvdb_id=tvdb)
        ok = sum(1 for r in res.get("results", []) if r.get("status") == "ok")
        logger.info("[PLAN] %s: overlays from design %s drawn on %d copy(ies)", plan.get("item_key"), preset_id, ok)
    import threading
    threading.Thread(target=run, daemon=True).start()
    return {"status": "queued", "reason": ""}


def keep_mine(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
              tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """"Keep mine" for a paused followed set: stop following it for good (as Stop does),
    and keep the library's design off the poster too."""
    plan = plan_for(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, with_presets=False)
    if not plan.get("paused") or plan["paused"]["kind"] != "set":
        return {"status": "skipped"}
    from . import mediux_follow as mf
    with db.get_db() as conn:
        mf.ensure_tables()
        conn.execute("UPDATE mediux_follows SET status_reason='Stopped by you' WHERE group_id=? AND media_type=? "
                     "AND item_key=? AND status='dropped' AND status_reason='Changed by hand'",
                     (plan["group_id"], plan["media_type"], plan["item_key"]))
    if plan["mode"] == "full":
        from . import kept, poster_mode
        res = poster_mode._resolve(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        if res:
            kept.keep(res[0], res[1], [{f"{res[2][0]}_id": res[2][1]}])
    return {"status": "done"}
