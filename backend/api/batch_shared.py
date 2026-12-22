"""Shared state and small helpers for batch rendering: the live batch status,
cancel checks, per-server report helpers and cached-render info. Split out of
batch.py; batch.py re-exports everything here."""
from ..config import logger
from ..rendering import render_with_overlay_cache
from .. import database as db
from .. import batch_runs
import threading
from typing import Optional, List, Dict, Any


batch_status = {
    "state": "idle",
    "total": 0,
    "processed": 0,
    "current_movie": "",
    "current_step": "",
    "started_at": None,
    "finished_at": None,
    "error": None,
    "cancel_requested": False,
}


batch_status_lock = threading.Lock()


def _update_batch_status(updates: dict):
    """Thread-safe batch status update."""
    with batch_status_lock:
        batch_status.update(updates)


def _is_batch_cancel_requested() -> bool:
    with batch_status_lock:
        return bool(batch_status.get("cancel_requested"))


def _server_type_label(server_id: str) -> str:
    """Best-effort display label for a batch-progress step string (e.g.
    "Sending to Jellyfin") -- derives the type straight from the server_id's
    own "{type}-{...}" shape, the same convention MovieCard.vue's
    serverTypeFor() already uses for its grid badges, rather than a DB lookup
    for a custom name. This is purely cosmetic progress text shown in the
    global-operation-overlay popup, not something that needs to honor a
    user-set server name -- generic "Jellyfin"/"Emby" is enough context for
    "what's currently happening," and avoids a settings read per batch item."""
    server_type = (server_id or "").split("-")[0]
    return {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby", "silo": "Silo"}.get(server_type, server_type.capitalize() or "linked server")


def _requested_servers(req) -> List[str]:
    """Servers this batch was asked to send to (Plex when ticked, then targets)."""
    out = ["plex-1"] if getattr(req, "send_to_plex", False) else []
    for t in getattr(req, "targets", None) or []:
        if t and t not in out:
            out.append(t)
    return out


def _report_unreported(report: List[Dict], server_ids, outcome: str, reason: Optional[str]) -> None:
    """Record `outcome` for each server that has no entry yet (Batch Edit run summary)."""
    have = {e.get("server_id") for e in report}
    for sid in server_ids or []:
        if sid and sid not in have:
            batch_runs.add_report(report, sid, (outcome, reason))


def _after_synced_logos(report: List[Dict], synced: List[Dict], logo_bytes: Optional[bytes],
                        library_id: Any, source: str, season_index: Optional[int] = None) -> None:
    """For each linked server that took the logo (v1.9.23): remember what was
    sent for drift detection and stop following a MediUX logo, as the direct
    Plex logo send does. Never raises."""
    if not logo_bytes:
        return
    took = {e.get("server_id") for e in report or [] if (e.get("logo") or {}).get("outcome") == "sent"}
    for s in synced or []:
        sid, iid = s.get("server_id"), s.get("item_id")
        if sid not in took or not iid:
            continue
        try:
            from .. import poster_drift
            poster_drift.record_sent(sid, str(iid), logo_bytes, "logo")
        except Exception:
            pass
        try:
            from .. import mediux_follow
            mediux_follow.on_manual_send(str(iid), sid, "logo", library_id=str(library_id or "") or None,
                                         season_index=season_index, source=source)
        except Exception:
            pass


def _report_logo(report: List[Dict], server_id: str, res: tuple) -> None:
    for e in report:
        if e.get("server_id") == server_id:
            e["logo"] = {"outcome": res[0], "reason": res[1]}
            return
    report.append(batch_runs.server_entry(server_id, None, res))


def _retry_reason(logo_missing: bool, poster_fallback: bool, logo_fallback: bool) -> Optional[str]:
    if logo_missing and poster_fallback:
        return "no_logo_and_poster_fallback"
    if logo_missing:
        return "no_logo"
    if poster_fallback:
        return "poster_fallback"
    if logo_fallback:
        return "logo_fallback"
    return None


def _cached_render_info(template_id, preset_id, source, needs_retry: bool, retry_reason: Optional[str]) -> dict:
    """Stored next to the by-tmdb cached poster (config.save_render_cache_by_tmdb)."""
    return {"template_id": template_id, "preset_id": preset_id, "source": source,
            "needs_retry": bool(needs_retry), "retry_reason": retry_reason if needs_retry else None}


def _log_reuse_retry(title: str, reuse: tuple, wanted_preset: Optional[str]) -> None:
    needs, reason, made_with = reuse
    if needs:
        logger.info("[BATCH] %s: the reused poster was made with preset '%s' (%s), not '%s' as asked; "
                    "it still needs a retry", title, made_with[1] or "unknown", reason, wanted_preset)


# A poster sent by hand (the editor) is what the user chose: reusing it for a
# re-added item never puts the item in the retry queue.
_MANUAL_SOURCES = ("manual",)


def reused_poster_retry(info: Optional[dict], template_id: Optional[str], preset_id: Optional[str],
                        media_type: str, tmdb_id, season_index: Optional[int] = None) -> tuple:
    """(needs_retry, retry_reason, made_with) for a by-tmdb cached poster about
    to be reused for a re-added item. needs_retry when it was a fallback render
    or was made with another template/preset than the one asked for, unless it
    was a manual send. made_with = (template_id, preset_id) it was rendered with,
    or (None, None) when unknown."""
    if info is None:
        info = db.get_last_render_info_for_tmdb(media_type, tmdb_id, season_index)
    if not info:
        # Nothing says what the image is: treat it like a fallback so the retry
        # queue gets another look rather than silently accepting it.
        return True, "unknown_cached_poster", (None, None)
    made_with = (info.get("template_id"), info.get("preset_id"))
    if info.get("source") in _MANUAL_SOURCES:
        return False, None, made_with
    if info.get("needs_retry"):
        return True, info.get("retry_reason") or "poster_fallback", made_with
    if template_id and preset_id and made_with != (template_id, preset_id):
        return True, "cached_other_preset", made_with
    return False, None, made_with


def _record_overlay_send(server_id, item_id, req, template_id, render_options, background_url, logo_url,
                         media_type="movie", tmdb_id=None, title=None, year=None, season_index=None):
    """Remember a sent poster's render inputs for overlay refresh (Quirk #166).
    The item's library on `server_id` is looked up in the batch library's group."""
    try:
        from ..overlay_refresh import record_send, library_in_group
        source_server = getattr(req, "source_server_id", None) or "plex-1"
        library_id = library_in_group(source_server, getattr(req, "library_id", None), media_type, server_id)
        record_send(
            server_id, item_id, template_id=template_id, options=render_options,
            background_url=background_url, logo_url=logo_url, media_type=media_type,
            library_id=library_id, season_index=season_index, tmdb_id=tmdb_id,
            title=title, year=year,
        )
    except Exception as e:
        logger.debug("[BATCH] overlay refresh record failed for %s: %s", item_id, e)


def _per_server_poster(template_id, preset_id, poster_url, logo_url, render_options, use_cache,
                       own_server, payload, content_type):
    """For overlays with a "Media server" rule: a function giving the poster to
    send to a given server, rendering again only when the rule comes out
    differently for that server (renders are reused per outcome). None when no
    overlay uses the rule, so the shared render goes everywhere as before."""
    from ..overlay_engine import overlay_elements_for_options, media_server_outcome
    from .save import encode_poster_for_plex
    elements = overlay_elements_for_options(render_options, template_id)
    if not any(str(c.get("field") or "").lower() == "media_server"
               for e in elements for c in (e.get("conditions") or []) if isinstance(c, dict)):
        return None
    cache = {media_server_outcome(elements, own_server): (payload, content_type)}

    def poster_for(server_id):
        outcome = media_server_outcome(elements, server_id)
        if outcome not in cache:
            opts = dict(render_options)
            opts["metadata"] = dict(render_options.get("metadata") or {}, media_server=server_id)
            try:
                img = render_with_overlay_cache(template_id, preset_id, poster_url, logo_url, opts, use_cache=use_cache)
                cache[outcome] = encode_poster_for_plex(img, for_plex=str(server_id).startswith("plex"))
                logger.info("[BATCH] Rendered a separate poster for %s (its overlays use a Media server rule)", server_id)
            except Exception as e:
                logger.warning("[BATCH] Separate render for %s failed, sending the shared poster: %s", server_id, e)
                cache[outcome] = (payload, content_type)
        return cache[outcome]

    return poster_for
