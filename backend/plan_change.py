"""One plan change, sent once (v2.3.0-beta.10).

The title page, the designer's plan card and "Set plan" on several titles pick
the poster plan, its overlay design and "If missing" together. All of it is
stored before anything is queued, so the first poster that goes out already has
the chosen overlays, and only one goes out."""
from typing import Any, Dict, List, Optional, Tuple

from . import database as db, poster_mode
from .config import logger

KEEP = object()  # leave each title's own If missing as it is


def _same(a: Optional[Dict[str, Any]], b: Optional[Dict[str, Any]]) -> bool:
    if not a or not b:
        return False
    return (str(a.get("template_id") or "uniformlogo"), str(a.get("preset_id") or "")) == \
        (str(b.get("template_id") or "uniformlogo"), str(b.get("preset_id") or ""))


def _drawn(copies, overlay: Dict[str, Any]) -> bool:
    """Every copy's overlays were last drawn from this design."""
    return bool(copies) and all(_same(db.get_overlay_state(sid, str(rk), None), overlay) for sid, rk, _t, _l in copies)


def differs(group_id: str, media_type: str, it: Dict[str, Any], mode: Optional[str],
            overlay: Optional[Dict[str, Any]] = None, missing: Any = KEEP) -> bool:
    """Whether the overlay design or If missing picked is new for a title that
    is already on this plan. Read only (the bulk preview uses it too)."""
    from . import custom_posters, mediux_first, overlay_check
    tmdb, tvdb = it.get("tmdb_id"), it.get("tvdb_id")
    key = poster_mode.item_key(media_type, tmdb, tvdb)
    ikey = custom_posters._item_key(media_type, tmdb, tvdb)
    if not key or not ikey:
        return False
    if mode in poster_mode.MEDIUX_MODES:
        if missing is not KEEP and (missing or None) != overlay_check.if_missing(group_id, media_type, ikey):
            return True
        return bool(mode == "mediux_overlay" and overlay
                    and not _same(mediux_first._chosen_overlay(group_id, media_type, ikey), overlay))
    if mode == "overlay_only" and overlay:
        return not _drawn(poster_mode._member_copies(group_id, media_type, key[0], key[1]), overlay)
    return False


def change(group_id: str, media_type: str, items: List[Dict[str, Any]], mode: str,
           overlay: Optional[Dict[str, Any]] = None, missing: Any = KEEP, resend: bool = False,
           set_by: str = "editor") -> int:
    """Set the plan with its picks and start it. Returns how many titles changed.
    `overlay` {template_id, preset_id}: None keeps each title's own (or its
    rule's, or the library's). `resend`: carry it out also where nothing
    changed (the title page's Change and send)."""
    from . import custom_posters, mediux_first, overlay_check, overlay_only
    if mode not in poster_mode.MODES:
        raise ValueError(f"Invalid poster mode: {mode!r}")
    if overlay and mode not in ("mediux_overlay", "overlay_only"):
        overlay = None
    if mode not in poster_mode.MEDIUX_MODES:
        missing = KEEP
    if missing is not KEEP and missing is not None and missing != "server" and not str(missing).startswith("preset:"):
        raise ValueError(f"Invalid If missing value: {missing!r}")
    work: List[Tuple[Tuple[str, str], str, Any, Any]] = []
    counted = 0
    for it in items:
        tmdb, tvdb = it.get("tmdb_id"), it.get("tvdb_id")
        key = poster_mode.item_key(media_type, tmdb, tvdb)
        ikey = custom_posters._item_key(media_type, tmdb, tvdb)
        if not key or not ikey:
            continue
        with db.get_db() as conn:
            row = poster_mode._row(conn, group_id, media_type, key)
        before = poster_mode._eff_d(row, group_id)[0]
        new_pick = differs(group_id, media_type, it, mode, overlay, missing)
        if before != mode or new_pick or not row or row["manual_mode"] != mode:
            counted += 1
        if before != mode or new_pick or resend:
            work.append((key, ikey, tmdb or mediux_first._tmdb_for(media_type, *key), tvdb))
        if overlay and mode == "mediux_overlay":
            mediux_first.set_overlay_preset(group_id, media_type, ikey, overlay.get("template_id") or "uniformlogo",
                                            overlay["preset_id"])
        if missing is not KEEP:
            overlay_check.set_if_missing(group_id, media_type, [ikey], missing or None)
    # MediUX is queued below, once, and overlays from a picked design are drawn below.
    with mediux_first.deferring():
        poster_mode.set_manual(group_id, media_type, items, mode, draw_overlays=not overlay, set_by=set_by)
    for key, ikey, tmdb, tvdb in work:
        if mode in poster_mode.MEDIUX_MODES:
            if not tmdb:
                mediux_first._set_pending(group_id, media_type, ikey, False)
                logger.info("[MODE] %s %s has no TMDb id yet; MediUX starts after the next scan", group_id, ikey)
                continue
            mediux_first.start_over(group_id, media_type, ikey)
            mediux_first.queue(group_id, media_type, int(tmdb), tvdb, delay=2.0, ask_mediux=True, resend=True, applied=True)
        elif mode == "overlay_only":
            copies = [(sid, rk) for sid, rk, _t, _l in poster_mode._member_copies(group_id, media_type, key[0], key[1])]
            if overlay:
                overlay_only.queue_first_draw(copies, delay=2.0, design=overlay)
            elif resend:
                overlay_only.queue_first_draw(copies, delay=2.0)
    return counted
