"""Overlay refresh (Quirk #166).

Every time Simposter sends a poster that has overlays, it records what went
into that render (source art, template/preset, options) and a summary of what
the overlays drew (which elements, with which values). A per-library-group
check then rebuilds that summary from the item's current data (scan cache,
MDBList, current overlay configs) and, when it differs, re-renders the poster
from the same source art and uploads it again -- the same idea as Kometa
re-applying overlays, without needing the poster Plex currently has.

Plex items additionally get a label (default "Simposter-Overlay") so they can
be found in Plex; Jellyfin/Emby have no labels here, so every change is also
written to the overlay refresh log.
"""
from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import logger
from . import database as db
from . import run_cache

DEFAULT_LABEL = "Simposter-Overlay"
# overlay_state options["_source_kind"] for an overlay-only send (poster modes):
# re-rendered from the clean copy, not from background_url.
CLEAN_BASE = "clean_base"

# Metadata keys inject_plex_media_metadata() (re)computes -- a stored send's
# metadata keeps everything else (season text etc.) and refreshes these.
_INJECTED_KEYS = {
    "media_server",  # per copy: set from the copy's own server, never stored
    "rating_key", "video_resolution", "video_codec", "audio_codec", "audio_channels",
    "audio_language", "edition", "tmdb_id", "media_type", "streaming_platform",
    "streaming_platform_logo_url", "studio", "studio_company_id", "file_paths", "lists",
}

_INTERNAL_POSTER_MARKERS = ("/api/movie/", "/api/tv-show/")


def _has_overlays(options: Dict[str, Any], template_id: Optional[str] = None) -> bool:
    """Did this send use any overlay? Its own overlay lists, or the preset's old
    single overlay link. A send with a preset but no overlays isn't tracked:
    a tracked poster only ever has the overlays it was sent with, so it could
    never change."""
    if options.get("overlay_config_ids") or options.get("overlay_config_ids_below"):
        return True
    preset_id = options.get("preset_id")
    if preset_id and template_id:
        try:
            return bool((db.get_preset(template_id, preset_id) or {}).get("overlay_config_id"))
        except Exception:
            return False
    return False


def _self_referencing_background(url: Optional[str]) -> bool:
    """A background that is the server's own current poster already carries
    the old overlay (Quirk #43) -- re-rendering on top of it would stack them."""
    u = (url or "").lower()
    return any(m in u for m in _INTERNAL_POSTER_MARKERS) and "/poster" in u


def _group_for_library(server_id: str, library_id: Optional[str], media_type: str) -> Optional[dict]:
    if not library_id:
        return None
    try:
        from .config import get_library_group_for
        return get_library_group_for(server_id, str(library_id), media_type)
    except Exception:
        return None


def library_in_group(source_server_id: str, library_id: Optional[str], media_type: str,
                     target_server_id: str) -> Optional[str]:
    """The library id `target_server_id` has in the same group as
    (source_server_id, library_id) -- for recording a poster synced to
    another server under that server's own library."""
    if target_server_id == source_server_id:
        return str(library_id) if library_id is not None else None
    group = _group_for_library(source_server_id, library_id, media_type)
    for m in (group or {}).get("members") or []:
        if m.get("serverId") == target_server_id:
            return str(m.get("libraryId"))
    return None


def _refresh_label(group: Optional[dict]) -> str:
    cfg = (group or {}).get("overlayRefresh") or {}
    if not cfg.get("enabled"):
        return ""
    label = cfg.get("plexLabel")
    return DEFAULT_LABEL if label is None else str(label).strip()


def _summary(options: Dict[str, Any], template_id: str, facts: Optional[dict] = None,
             designs: Optional[dict] = None) -> List[dict]:
    from .templates.universal import overlay_summary
    return overlay_summary(options, template_id, facts, designs)


def _drawn_designs(summary: List[dict], designs: Dict[str, Any]) -> Dict[str, Any]:
    """Look settings of the layers the summary draws, keyed by design hash
    (stored with the send so a later check can say what was restyled)."""
    wanted = {e.get("design") for e in summary}
    return {k: v for k, v in designs.items() if k in wanted}


def record_send(
    server_id: str,
    rating_key: str,
    *,
    template_id: Optional[str],
    options: Optional[Dict[str, Any]],
    background_url: Optional[str],
    logo_url: Optional[str],
    media_type: str = "movie",
    library_id: Optional[str] = None,
    season_index: Optional[int] = None,
    tmdb_id: Optional[Any] = None,
    title: Optional[str] = None,
    year: Optional[Any] = None,
    is_collection: bool = False,
    add_label: bool = True,
    source_kind: Optional[str] = None,
) -> None:
    """Remember the inputs of a poster just sent to `server_id`. Never raises.

    source_kind="clean_base": an overlay-only send (backend/overlay_only.py),
    drawn on the other app's poster kept in config/cache/clean_base/ rather
    than on `background_url`; refresh_state()/remove_state() use that copy."""
    try:
        if not rating_key or not template_id:
            return
        # v1.9.162: collection posters have no overlays and Overlay Refresh never
        # touches them (pj: collections are made by hand, without overlays).
        if is_collection or template_id == "collection" or db.is_collection_key(rating_key):
            db.delete_overlay_state(server_id, rating_key, season_index)
            return
        opts = dict(options or {})
        if not _has_overlays(opts, template_id):
            db.delete_overlay_state(server_id, rating_key, season_index)
            return
        clean_base = source_kind == CLEAN_BASE
        if not clean_base and _self_referencing_background(background_url):
            logger.debug("[OVERLAY_REFRESH] Not tracking %s: background is the server's own poster", rating_key)
            return
        # The "Media server" overlay rule is decided by the server this copy is on.
        opts["metadata"] = dict(opts.get("metadata") or {}, media_server=server_id)
        facts: Dict[str, Any] = {}
        designs: Dict[str, Any] = {}
        summary = _summary(opts, template_id, facts, designs)
        if not summary:
            # Overlays configured but nothing applied to this item: still track
            # it, so a later change (new resolution, rating) can add one.
            pass
        from .templates.universal import overlay_signature
        meta = opts.get("metadata") or {}
        stored_opts = {k: v for k, v in opts.items() if k != "metadata"}
        stored_opts["_base_metadata"] = {k: v for k, v in meta.items() if k not in _INJECTED_KEYS}
        stored_opts["_facts"] = facts
        stored_opts["_designs"] = _drawn_designs(summary, designs)
        if clean_base:
            stored_opts["_source_kind"] = CLEAN_BASE
        if not is_collection and (db.is_collection_key(rating_key) or db.is_collection_key(meta.get("rating_key"))):
            is_collection = True
        try:
            tmdb_val = int(tmdb_id) if tmdb_id not in (None, "") else (int(meta["tmdb_id"]) if meta.get("tmdb_id") else None)
        except (TypeError, ValueError):
            tmdb_val = None
        if is_collection:
            # A collection's TMDb id is a collection id, not a movie id;
            # looking it up as a movie only ever 404s.
            tmdb_val = None
        try:
            year_val = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year_val = None
        db.upsert_overlay_state({
            "server_id": server_id,
            "rating_key": str(rating_key),
            "season_index": season_index,
            "media_type": "tv" if media_type in ("tv", "tv-show", "show") else "movie",
            "library_id": library_id,
            "tmdb_id": tmdb_val,
            "title": title,
            "year": year_val,
            "meta_rating_key": meta.get("rating_key") or rating_key,
            "template_id": template_id,
            "preset_id": opts.get("preset_id"),
            "background_url": background_url,
            "logo_url": logo_url,
            "options": stored_opts,
            "summary": summary,
            "signature": overlay_signature(summary),
            "is_collection": is_collection,
        })
        if add_label and server_id == "plex-1" and summary:
            label = _refresh_label(_group_for_library(server_id, library_id, "tv" if media_type in ("tv", "tv-show", "show") else "movie"))
            if label:
                _apply_plex_label(str(rating_key), label, True)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] record_send failed for %s/%s: %s", server_id, rating_key, e)


def _is_collection_state(state: Dict[str, Any]) -> bool:
    """A tracked collection poster (tracked before v1.9.162)."""
    try:
        return bool(state.get("is_collection")) or db.is_collection_key(str(state.get("rating_key") or "")) \
            or db.is_collection_key(str(state.get("meta_rating_key") or ""))
    except Exception:
        return bool(state.get("is_collection"))


def is_clean_base(state: Dict[str, Any]) -> bool:
    """An overlay-only tracked poster (poster modes): its base is the clean copy."""
    return (state.get("options") or {}).get("_source_kind") == CLEAN_BASE


def _apply_plex_label(rating_key: str, label: str, present: bool) -> None:
    try:
        from .config import plex_add_label, plex_remove_label
        if present:
            plex_add_label(rating_key, label)
        else:
            plex_remove_label(rating_key, label)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] Plex label %s on %s failed: %s", "add" if present else "remove", rating_key, e)


def _fresh_options(state: Dict[str, Any]) -> Dict[str, Any]:
    """The stored render options with metadata rebuilt from the item's current
    cached data, the same way a send builds it."""
    from .config import inject_plex_media_metadata
    opts = dict(state.get("options") or {})
    base_meta = dict(opts.pop("_base_metadata", None) or {})
    opts.pop("_facts", None)
    opts.pop("_designs", None)
    opts.pop("_adopted", None)
    opts.pop("_restored", None)
    opts["metadata"] = base_meta
    meta_key = state.get("meta_rating_key") or state.get("rating_key")
    tmdb_id = state.get("tmdb_id")
    if state.get("is_collection") or db.is_collection_key(meta_key) or db.is_collection_key(state.get("rating_key")):
        tmdb_id = None  # a collection id, not a movie id (rows tracked before v1.8.82)
    inject_plex_media_metadata(
        opts,
        meta_key,
        tmdb_id=tmdb_id,
        is_tv=state.get("media_type") == "tv",
        log_prefix="[OVERLAY_REFRESH] ",
    )
    opts["metadata"] = dict(opts.get("metadata") or {}, media_server=state.get("server_id"))
    if state.get("season_index") is not None and opts.get("season_number") in (None, ""):
        opts["season_number"] = str(state["season_index"])
    return opts


def _list_name(key: str) -> str:
    try:
        cached = db.get_list_cache(key) or {}
        if cached.get("title"):
            return str(cached["title"])
    except Exception:
        pass
    return key.rstrip("/").rsplit("/", 1)[-1] or key


def _state_conditions(state: Dict[str, Any]) -> List[dict]:
    """Every condition in the overlays this poster was sent with (layers and
    whole overlays)."""
    conds: List[dict] = []
    for cid in state_overlay_ids(state):
        cfg = db.get_overlay_config(cid) or {}
        conds += [c for c in cfg.get("conditions") or [] if isinstance(c, dict)]
        for el in cfg.get("elements") or []:
            if isinstance(el, dict):
                conds += [c for c in el.get("conditions") or [] if isinstance(c, dict)]
    return conds


def _describe_facts(old: Optional[Dict[str, Any]], new: Dict[str, Any], conditions: List[dict]) -> str:
    """What changed in the data the overlays check, e.g. "now on list Trending;
    Audience rating 8.4 → 8.6", limited to changes that flip one of the
    overlays' rules (a rating moving within a band isn't named). Empty when
    nothing was recorded before (posters sent before this was tracked)."""
    if old is None:
        return ""
    from .overlay_engine import FIELD_LABELS, fields_that_flipped
    flipped = fields_that_flipped(conditions, old, new)
    parts = []
    for field in list(new.keys()) + [f for f in old.keys() if f not in new]:
        before, after = list(old.get(field) or []), list(new.get(field) or [])
        if field not in flipped or before == after:
            continue
        gained = [v for v in after if v not in before]
        lost = [v for v in before if v not in after]
        if field == "list":
            parts += [f"now on list {_list_name(v)}" for v in gained]
            parts += [f"no longer on list {_list_name(v)}" for v in lost]
        elif field == "label":
            parts += [f"label {v} added" for v in gained] + [f"label {v} removed" for v in lost]
        elif field == "filepath":
            parts.append("file changed" + (f" to {after[0]}" if len(after) == 1 else ""))
        elif "@" in field:
            # Per-country fields ("content_rating@GB"): the bare rating / the service names.
            base, _, region = field.partition("@")
            label = f"{FIELD_LABELS.get(base, base.replace('_', ' '))} ({region})"
            def _show(vals):
                keep = [v for v in vals if (not v.isdigit() if base == "streaming" else "/" not in v)]
                return ", ".join(keep or vals) or "—"
            parts.append(f"{label} {_show(before)} → {_show(after)}")
        else:
            label = FIELD_LABELS.get(field, field.replace("_", " "))
            parts.append(f"{label} {', '.join(before) or '—'} → {', '.join(after) or '—'}")
    return "; ".join(parts)


# What a changed layer setting means to a person, by key (first match wins).
_DESIGN_WORDS = [
    ("position", ("position_x", "position_y", "anchor", "horizontal_align", "vertical_align",
                  "horizontal_offset", "vertical_offset", "queue", "queue_positions", "queue_stack", "weight")),
    ("size", ("scale", "max_width", "max_height", "font_size", "addon_scale", "width", "height")),
    ("image", ("asset_id", "url", "image", "badge_assets", "full_cover", "avatar_round")),
    ("text", ("text",)),
    ("font", ("font_family", "font_path", "font_weight", "font_style")),
    ("outline", ("stroke_width", "stroke_color")),
    ("background box", ("back_",)),
    ("color", ("color", "font_color", "text_color", "opacity")),
]


def _design_change_words(old: Optional[dict], new: Optional[dict]) -> List[str]:
    """Which kinds of settings differ between two layer looks, e.g.
    ["position", "color"]. Empty when either side is unknown."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return []
    words: List[str] = []
    for k in sorted(set(old) | set(new)):
        if old.get(k) == new.get(k):
            continue
        word = "settings"
        for name, keys in _DESIGN_WORDS:
            if any(k == key or (key.endswith("_") and k.startswith(key)) for key in keys):
                word = name
                break
        if word not in words:
            words.append(word)
    return words


def _split_avatar(value: Any) -> Tuple[str, str]:
    """(text, avatar part) of a summary value: a Seerr avatar layer's value is
    "avatar:<link>#<picture hash>", after any text it draws."""
    text = str(value or "")
    i = text.find("avatar:")
    if i < 0:
        return text, ""
    return text[:i].strip(), text[i:]


def _describe_change(old: List[dict], new: List[dict],
                     old_designs: Optional[Dict[str, Any]] = None,
                     new_designs: Optional[Dict[str, Any]] = None) -> str:
    """What the overlays draw differently, e.g. "now shows bg_mid; no longer
    shows bg_low; Resolution: 1080 → 4k; Trending restyled (position)"."""
    old_designs = old_designs or {}
    new_designs = new_designs or {}
    old_by = {e.get("label"): e for e in old}
    new_by = {e.get("label"): e for e in new}
    parts: List[str] = []
    for label, e in new_by.items():
        before = old_by.get(label)
        if before is None:
            continue
        if before.get("value") != e.get("value"):
            old_text, old_pic = _split_avatar(before.get("value"))
            new_text, new_pic = _split_avatar(e.get("value"))
            if (old_pic or new_pic) and old_text == new_text:
                parts.append(f"{label}: new requester picture")
            else:
                parts.append(f"{label}: {old_text or '—'} → {new_text or '—'}")
        elif before.get("design") != e.get("design"):
            words = _design_change_words(old_designs.get(before.get("design")), new_designs.get(e.get("design")))
            parts.append(f"{label} restyled" + (f" ({', '.join(words)})" if words else ""))
    shown = [str(lbl) for lbl in new_by if lbl not in old_by]
    gone = [str(lbl) for lbl in old_by if lbl not in new_by]
    lead = []
    if shown:
        lead.append("now shows " + ", ".join(shown))
    if gone:
        lead.append("no longer shows " + ", ".join(gone))
    parts = lead + parts
    if not parts:
        parts.append("layer order changed")
    return "; ".join(parts)


def _display_title(state: Dict[str, Any]) -> str:
    title = state.get("title") or state.get("rating_key") or "?"
    if state.get("season_index") is not None:
        si = state["season_index"]
        title = f"{title} - {'Specials' if si == 0 else f'Season {si}'}"
    if state.get("year"):
        title = f"{title} ({state['year']})"
    return title


def check_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """Compare a tracked poster's recorded overlay with what it would get now."""
    from .templates.universal import overlay_signature
    opts = _fresh_options(state)
    facts: Dict[str, Any] = {}
    designs: Dict[str, Any] = {}
    summary = _summary(opts, state["template_id"], facts, designs)
    designs = _drawn_designs(summary, designs)
    sig = overlay_signature(summary)
    stored_opts = state.get("options") or {}
    changed = sig != state.get("signature")
    reason = ""
    if changed and "_designs" not in stored_opts and _same_layers(state.get("summary") or [], summary):
        # Recorded before layer looks were stored (and before show-when rules
        # were left out of the look): the same layers with the same values is
        # treated as unchanged and the record is moved to the new form.
        changed = False
        try:
            db.upsert_overlay_state({**state, "options": {**stored_opts, "_facts": facts, "_designs": designs},
                                     "summary": summary, "signature": sig})
            state["signature"] = sig
        except Exception as e:
            logger.debug("[OVERLAY_REFRESH] could not update record for %s: %s", state.get("rating_key"), e)
    if changed:
        layers = _describe_change(state.get("summary") or [], summary, stored_opts.get("_designs"), designs)
        cause = _describe_facts(stored_opts.get("_facts"), facts, _state_conditions(state))
        reason = f"{cause} → {layers}" if cause else layers
    return {
        "changed": changed,
        "options": opts,
        "summary": summary,
        "signature": sig,
        "facts": facts,
        "designs": designs,
        "reason": reason,
    }


def _same_layers(old: List[dict], new: List[dict]) -> bool:
    def key(e: dict) -> tuple:
        return (e.get("bucket"), e.get("label"), e.get("value"))
    return [key(e) for e in old] == [key(e) for e in new]


class ItemGone(Exception):
    """The tracked item no longer exists on its server (404) and couldn't be
    found again by its TMDb id."""


def _find_moved_item(client, server_id: str, state: Dict[str, Any]) -> Optional[str]:
    """A tracked movie whose id stopped working may still be in the library
    under a new id (Plex gives a replaced or re-added file a new rating key).
    Look it up by TMDb id in the tracked library and move the tracked row to
    the new id. Movies only: a show's TVDB id isn't stored with the record,
    and Jellyfin/Emby items go through refresh_stale_item_id() first."""
    if state.get("media_type") != "movie" or state.get("season_index") is not None or not state.get("tmdb_id"):
        return None
    try:
        new_key = client.find_item_by_external_id(state["tmdb_id"], None, "movie", library_id=state.get("library_id"))
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] Re-lookup of %s failed: %s", state.get("title"), e)
        return None
    if not new_key or str(new_key) == str(state["rating_key"]):
        return None
    old_key = state["rating_key"]
    db.delete_overlay_state(server_id, old_key, state.get("season_index"))
    state["rating_key"] = str(new_key)
    db.upsert_overlay_state(state)
    logger.info("[OVERLAY_REFRESH] %s moved on its server: %s is now %s", state.get("title") or old_key, old_key, new_key)
    return str(new_key)


def render_for_server(source_server: str, rating_key: Optional[str], season_index: Optional[int],
                      target_server: str, tmdb_id=None, media_type: str = "movie") -> Optional[tuple]:
    """(bytes, content type) of the poster tracked for `rating_key` on
    `source_server`, rendered for `target_server`, when an overlay's "Media
    server" rule comes out differently there. None when nothing is tracked, no
    overlay uses the rule, or the result is the same (send the shared poster)."""
    if not rating_key and not tmdb_id:
        return None
    try:
        from .overlay_engine import overlay_elements_for_options, media_server_outcome
        if rating_key:
            state = db.get_overlay_state(source_server, str(rating_key), season_index)
        else:
            state = db.get_overlay_state_by_tmdb(source_server, media_type, tmdb_id, season_index)
        if not state or not state.get("background_url"):
            return None
        stored = dict(state.get("options") or {})
        elements = overlay_elements_for_options(stored, state.get("template_id"))
        if not any(str(c.get("field") or "").lower() == "media_server"
                   for e in elements for c in (e.get("conditions") or []) if isinstance(c, dict)):
            return None
        if media_server_outcome(elements, source_server) == media_server_outcome(elements, target_server):
            return None
        from .rendering import render_poster_image
        from .api.save import encode_poster_for_plex
        opts = _fresh_options(state)
        opts["metadata"] = dict(opts.get("metadata") or {}, media_server=target_server)
        img = render_poster_image(state["template_id"], state["background_url"], state.get("logo_url"), opts)
        return encode_poster_for_plex(img, for_plex=target_server.startswith("plex"))
    except Exception as e:
        logger.warning("[OVERLAY_REFRESH] Couldn't render %s for %s: %s", rating_key, target_server, e)
        return None


def track_synced_copy(source_server: str, source_rating_key: Optional[str], season_index: Optional[int],
                      target_server: str, target_key: str, *, tmdb_id=None, media_type: str = "movie",
                      library_id: Optional[str] = None) -> None:
    """A webhook/scan sent another server the poster `source_server` got (same
    render, or a per-server one from render_for_server()). Track that copy the
    same way, so Overlay Refresh keeps it up to date too. Without this only the
    source copy was refreshed and the others kept an old overlay (a released
    movie still showing "upcoming" on Silo). Never raises."""
    try:
        state = None
        if source_rating_key:
            state = db.get_overlay_state(source_server, str(source_rating_key), season_index)
        if not state and tmdb_id:
            state = db.get_overlay_state_by_tmdb(source_server, "tv" if media_type in ("tv", "tv-show", "show") else "movie",
                                                 tmdb_id, season_index)
        if not state or not state.get("template_id"):
            return
        if is_clean_base(state):
            return  # overlay-only copies are tracked by overlay_only.py per server
        opts = _fresh_options(state)
        record_send(
            target_server, str(target_key),
            template_id=state["template_id"], options=opts,
            background_url=state.get("background_url"), logo_url=state.get("logo_url"),
            media_type=state.get("media_type") or media_type,
            library_id=library_id, season_index=season_index,
            tmdb_id=state.get("tmdb_id") or tmdb_id, title=state.get("title"), year=state.get("year"),
            is_collection=bool(state.get("is_collection")), add_label=False,
        )
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] Couldn't track %s copy %s: %s", target_server, target_key, e)


def _upload_tracked(client, server_id: str, state: Dict[str, Any], payload: bytes, content_type: str) -> str:
    """Upload a re-rendered poster for a tracked item. If the server says the
    id no longer exists (404), find the item again by TMDb/TVDB id (Jellyfin/
    Emby re-imports, or a Plex rating key that changed) and retry once; the
    tracked row is moved to the new id, so `state` is updated to match.
    Raises ItemGone when it isn't there any more. Returns the id the poster
    was uploaded to."""
    from .api.media_server_send import _upload_poster_and_verify, is_not_found_error, refresh_stale_item_id
    rating_key = state["rating_key"]
    is_collection = bool(state.get("is_collection"))
    try:
        _upload_poster_and_verify(client, server_id, rating_key, payload, content_type, is_collection=is_collection)
        return rating_key
    except Exception as e:
        if not is_not_found_error(e):
            raise
        new_key = None
        if not is_collection:
            new_key = refresh_stale_item_id(server_id, client, str(rating_key)) or _find_moved_item(client, server_id, state)
        if not new_key:
            raise ItemGone(str(e)) from e
    _upload_poster_and_verify(client, server_id, new_key, payload, content_type, is_collection=is_collection)
    state["rating_key"] = new_key
    return new_key


# v1.9.150: one title tracked on Plex, Jellyfin and Silo was drawn three times
# per refresh, with the same inputs. The last few renders are kept by their
# inputs, so the copies after the first reuse it (the "Media server" overlay rule
# puts the server in the options, so a copy that looks different still renders).
_RENDER_MEMO: "OrderedDict[str, Dict[Any, Any]]" = OrderedDict()
_RENDER_MEMO_LOCK = threading.Lock()
_RENDER_MEMO_SIZE = 2  # a drawn poster is ~25 MB in memory; copies of one title come one after another

# v2.2.0-beta.33: metadata that differs between a title's copies on Plex,
# Jellyfin and Silo without changing the picture by itself: the copy's own key
# and file paths, and the stream facts its server reports (Plex "en-us" where
# Silo says "en"). Anything an overlay draws or decides from them (a badge's
# value, filled-in text, which layers a rule keeps) is in the overlay
# signature, so with the signature in the memo key they are left out of it and
# the copies share one render. Without a signature they stay in the key.
_PER_COPY_META = ("rating_key", "file_paths", "video_resolution", "video_codec", "audio_codec", "audio_channels",
                  "audio_language", "edition")


def _render_shared(state: Dict[str, Any], opts: Dict[str, Any], for_plex: bool,
                   signature: Optional[str] = None) -> Tuple[bytes, str]:
    from .rendering import render_poster_image
    from .api.save import encode_poster_for_plex
    key: Optional[str] = None
    try:
        from .overlay_engine import overlay_elements_for_options
        elements = overlay_elements_for_options(dict(state.get("options") or {}), state.get("template_id"))
        meta = dict(opts.get("metadata") or {})
        if not any(str(c.get("field") or "").lower() == "media_server"
                   for e in elements for c in (e.get("conditions") or []) if isinstance(c, dict)):
            # No overlay looks at the server, so its name doesn't change the picture.
            meta.pop("media_server", None)
        if signature:
            for k in _PER_COPY_META:
                meta.pop(k, None)
        key_opts = {**opts, "metadata": meta}
        # v2.1.15: with the overlay signature too, since some of what the overlays
        # draw isn't in the options (a Seerr requester and their picture). Without
        # it a second refresh of the same title reused the first render.
        key = json.dumps([state.get("template_id"), state.get("preset_id"), state.get("background_url"),
                          state.get("logo_url"), key_opts, signature], sort_keys=True, default=str)
    except Exception:
        key = None
    entry: Optional[Dict[Any, Any]] = None
    if key is not None:
        with _RENDER_MEMO_LOCK:
            entry = _RENDER_MEMO.get(key)
            if entry is not None and "encoded" in entry:
                return entry["encoded"]
    img = entry["img"] if entry is not None else render_poster_image(
        state["template_id"], state["background_url"], state.get("logo_url"), opts)
    out = encode_poster_for_plex(img, for_plex=for_plex)
    if key is not None:
        with _RENDER_MEMO_LOCK:
            slot = _RENDER_MEMO.setdefault(key, {"img": img})
            # v2.2.0-beta.33: one encode for every server. encode_poster_for_plex()
            # makes the same bytes either way; for_plex only changes its log line.
            slot["encoded"] = out
            _RENDER_MEMO.move_to_end(key)
            while len(_RENDER_MEMO) > _RENDER_MEMO_SIZE:
                _RENDER_MEMO.popitem(last=False)
    return out


def refresh_state(state: Dict[str, Any], checked: Optional[Dict[str, Any]] = None, source: str = "overlay_refresh") -> Dict[str, Any]:
    """Re-render one tracked poster from its stored source art and upload it.
    Returns {"status": "updated"|"failed", "detail": ...}."""
    from .rendering import render_poster_image
    from .api.save import encode_poster_for_plex
    from .media_server import get_client
    from .save_paths import save_or_cache_render

    checked = checked or check_state(state)
    server_id = state["server_id"]
    rating_key = state["rating_key"]
    is_plex = server_id == "plex-1"
    client = get_client(server_id)
    if client is None:
        return {"status": "failed", "detail": f"server {server_id} is not configured"}
    clean_base = is_clean_base(state)
    if clean_base:
        # Clean copy, else the server's poster if it isn't ours, else the art
        # Simposter last used (overlay_only.resolve_base()).
        from . import overlay_only
        base, base_from = overlay_only.resolve_base(server_id, rating_key, state.get("season_index"),
                                                    state.get("media_type") == "tv")
        if base is None:
            return {"status": "skipped", "detail": base_from}
    elif not state.get("background_url"):
        return {"status": "failed", "detail": "no source image recorded"}

    opts = checked["options"]
    if clean_base:
        img = overlay_only.render_overlay_only(base, opts, template_id=state["template_id"])
        payload, content_type = encode_poster_for_plex(img, for_plex=is_plex)
    else:
        payload, content_type = _render_shared(state, opts, is_plex, checked.get("signature"))
    original_key = rating_key
    rating_key = _upload_tracked(client, server_id, state, payload, content_type)
    if clean_base and str(rating_key) != str(original_key):
        overlay_only.rekey_clean_base(server_id, original_key, rating_key, state.get("season_index"))

    try:
        save_or_cache_render(rating_key, payload, None)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] resend cache update failed for %s: %s", rating_key, e)

    try:
        db.record_poster_history(
            rating_key=rating_key,
            library_id=state.get("library_id"),
            title=_display_title({**state, "year": None}),
            year=state.get("year"),
            template_id=state["template_id"],
            preset_id=state.get("preset_id"),
            action="overlay_refresh",
            source=source,
            poster_data=payload,
            server_id=server_id,
        )
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] history write failed for %s: %s", rating_key, e)

    if is_plex:
        label = _refresh_label(_group_for_library(server_id, state.get("library_id"), state.get("media_type") or "movie"))
        if label:
            _apply_plex_label(rating_key, label, bool(checked["summary"]))

    stored_opts = dict(state.get("options") or {})
    stored_opts.pop("_adopted", None)
    stored_opts.pop("_restored", None)
    stored_opts["_facts"] = checked.get("facts") or {}
    stored_opts["_designs"] = checked.get("designs") or {}
    db.upsert_overlay_state({
        **state,
        "options": stored_opts,
        "summary": checked["summary"],
        "signature": checked["signature"],
    })
    return {"status": "updated", "detail": checked["reason"] or "re-rendered"}


def _refresh_overlay_only(state: Dict[str, Any], source: str) -> Dict[str, Any]:
    """refresh_state() for an Overlay only title whose tracked row isn't a
    clean-base one yet: overlay_only.apply_for_item() with the row's own
    server/key/template/preset/season. Same result shape as refresh_state()."""
    from . import overlay_only
    opts = state.get("options") or {}
    lists = {"ids": [str(c) for c in (opts.get("overlay_config_ids") or []) if c],
             "below": [str(c) for c in (opts.get("overlay_config_ids_below") or []) if c]}
    res = overlay_only.apply_for_item(
        state["server_id"], str(state["rating_key"]), state.get("library_id"), state.get("media_type") == "tv",
        state.get("template_id") or "uniformlogo", state.get("preset_id"), source,
        season_index=state.get("season_index"), overlay_lists=lists if lists["ids"] else None,
        notify=False,  # the refresh run sends its own summary
    )
    if res.get("status") == "ok":
        return {"status": "updated", "detail": "overlays drawn on the clean copy"}
    if res.get("status") == "skipped":
        return {"status": "skipped", "detail": res.get("reason") or "skipped"}
    return {"status": "failed", "detail": res.get("reason") or "failed"}


def remove_state(state: Dict[str, Any], source: str = "overlay_refresh") -> Dict[str, Any]:
    """Re-render one tracked poster from its stored source art with no
    overlays at all, upload it, drop the Plex label and stop tracking it (so a
    later refresh doesn't put the overlays back). The poster gets overlays
    again the next time it's sent with a preset that has them."""
    from .rendering import render_poster_image
    from .api.save import encode_poster_for_plex
    from .media_server import get_client
    from .save_paths import save_or_cache_render

    server_id = state["server_id"]
    rating_key = state["rating_key"]
    is_plex = server_id == "plex-1"
    client = get_client(server_id)
    if client is None:
        return {"status": "failed", "detail": f"server {server_id} is not configured"}
    clean_base = is_clean_base(state)
    if clean_base:
        # Overlay-only poster: "without overlays" is the other app's poster itself.
        from io import BytesIO
        from PIL import Image
        from . import overlay_only
        base, base_from = overlay_only.resolve_base(server_id, rating_key, state.get("season_index"),
                                                    state.get("media_type") == "tv")
        if base is None:
            return {"status": "skipped", "detail": base_from}
        img = overlay_only.render_overlay_only(base, {"overlay_config_ids": [], "overlay_config_ids_below": []},
                                               template_id=state["template_id"])
        payload, content_type = encode_poster_for_plex(img, for_plex=is_plex)
    elif not state.get("background_url"):
        return {"status": "failed", "detail": "no source image recorded"}
    else:
        opts = _fresh_options(state)
        opts["overlay_config_ids"] = []
        opts["overlay_config_ids_below"] = []
        # The preset's legacy single overlay link is read through preset_id.
        opts.pop("preset_id", None)
        img = render_poster_image(state["template_id"], state["background_url"], state.get("logo_url"), opts)
        payload, content_type = encode_poster_for_plex(img, for_plex=is_plex)
    original_key = rating_key
    try:
        rating_key = _upload_tracked(client, server_id, state, payload, content_type)
    except ItemGone:
        db.park_overlay_state(server_id, state["rating_key"], state.get("season_index"))
        return {"status": "gone", "detail": GONE_DETAIL}

    try:
        save_or_cache_render(rating_key, payload, None)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] resend cache update failed for %s: %s", rating_key, e)

    try:
        db.record_poster_history(
            rating_key=rating_key,
            library_id=state.get("library_id"),
            title=_display_title({**state, "year": None}),
            year=state.get("year"),
            template_id=state["template_id"],
            preset_id=state.get("preset_id"),
            action="overlay_removed",
            source=source,
            poster_data=payload,
            server_id=server_id,
        )
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] history write failed for %s: %s", rating_key, e)

    if is_plex:
        label = _refresh_label(_group_for_library(server_id, state.get("library_id"), state.get("media_type") or "movie"))
        if label:
            _apply_plex_label(rating_key, label, False)

    if clean_base and str(rating_key) != str(original_key):
        overlay_only.rekey_clean_base(server_id, original_key, rating_key, state.get("season_index"))
    db.delete_overlay_state(server_id, rating_key, state.get("season_index"))
    return {"status": "removed", "detail": "overlays removed"}


# ---------------------------------------------------------------------------
# Group runs
# ---------------------------------------------------------------------------

run_status: Dict[str, Dict[str, Any]] = {}
run_status_lock = threading.Lock()


def _update_status(group_id: str, updates: dict) -> None:
    with run_status_lock:
        run_status.setdefault(group_id, {}).update(updates)


def get_status(group_id: str) -> Dict[str, Any]:
    with run_status_lock:
        return dict(run_status.get(group_id) or {"state": "idle"})


def find_group(group_id: str) -> Optional[dict]:
    for g in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        if g.get("id") == group_id:
            return g
    return None


def group_pairs(group: dict) -> List[tuple]:
    return [(m.get("serverId"), str(m.get("libraryId"))) for m in (group.get("members") or [])
            if m.get("serverId") and m.get("libraryId") is not None]


def state_overlay_ids(state: Dict[str, Any]) -> List[str]:
    """Overlay config ids a tracked poster was sent with (above and below the
    logo, plus a preset's legacy single link), in order, without repeats."""
    opts = state.get("options") or {}
    ids: List[str] = []
    for value in (opts.get("overlay_config_ids") or [], opts.get("overlay_config_ids_below") or []):
        for cid in value if isinstance(value, list) else [value]:
            if cid and str(cid) not in ids:
                ids.append(str(cid))
    if state.get("preset_id") and state.get("template_id"):
        try:
            preset = db.get_preset(state["template_id"], state["preset_id"])
            linked = (preset or {}).get("overlay_config_id")
            if linked and str(linked) not in ids:
                ids.append(str(linked))
        except Exception:
            pass
    return ids


def _lists(options: Dict[str, Any]) -> Dict[str, List[str]]:
    return {
        "ids": list(options.get("overlay_config_ids") or []),
        "below": list(options.get("overlay_config_ids_below") or []),
    }


def preset_overlay_lists(template_id: str, preset_id: str) -> Dict[str, Dict[str, List[str]]]:
    """A preset's overlay lists for series and (resolved) season posters.
    Seasons inherit the series lists unless the season config overrides them."""
    preset = db.get_preset(template_id, preset_id)
    if not preset:
        empty = {"ids": [], "below": []}
        return {"series": dict(empty), "season": dict(empty)}
    options = preset.get("options") or {}
    season = db.resolve_season_options(options, preset.get("season_options"))
    return {"series": _lists(options), "season": _lists(season)}


def match_preset_states(template_id: str, preset_id: str,
                        old: Dict[str, Dict[str, List[str]]]) -> Dict[str, List[Dict[str, Any]]]:
    """Tracked posters sent with a preset whose overlays just changed.

    "matching": the snapshot equals the preset's old lists (it followed the
    preset). "different": anything else, except posters already on the new
    lists. A kind (series/season) whose lists didn't change offers nothing."""
    new = preset_overlay_lists(template_id, preset_id)
    empty = {"ids": [], "below": []}
    found: Dict[str, List[Dict[str, Any]]] = {"matching": [], "different": []}
    for state in db.get_all_overlay_states():
        if state.get("template_id") != template_id or state.get("preset_id") != preset_id:
            continue
        kind = "series" if state.get("season_index") is None else "season"
        old_lists = {"ids": list((old.get(kind) or empty).get("ids") or []),
                     "below": list((old.get(kind) or empty).get("below") or [])}
        if old_lists == new[kind]:
            continue
        snap = _lists(state.get("options") or {})
        if snap == old_lists:
            found["matching"].append(state)
        elif snap != new[kind]:
            found["different"].append(state)
    return found


GONE_DETAIL = "no longer in the library; will pick it up again if it comes back"
PARKED_KEEP_DAYS = 60


def _relocate_parked(row: Dict[str, Any]) -> Optional[str]:
    """New item id for a parked poster, from the scan cache (movie or show by
    TMDb id; a season through its show's new id). None when it isn't back."""
    server_id = row["server_id"]
    tmdb_id = row.get("tmdb_id")
    if not tmdb_id or row.get("is_collection"):
        return None
    media_type = row.get("media_type") or "movie"
    key = db.find_cached_key_by_tmdb(server_id, row.get("library_id"), media_type, tmdb_id)
    if not key:
        return None
    season_index = row.get("season_index")
    if season_index is None:
        return key if key != str(row["rating_key"]) else None
    # A season: its show is back (key); resolve the season under it.
    from .media_server import get_client
    client = get_client(server_id)
    if client is None:
        return None
    try:
        season_key = client.find_season_by_index(key, int(season_index))
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] season lookup for %s failed: %s", row.get("title"), e)
        return None
    if not season_key or str(season_key) == str(row["rating_key"]):
        return None
    row["meta_rating_key"] = key
    return str(season_key)


RESTORED_REASON = "came back under a new id; re-sending its poster with overlays"


def keeps_fallback(state: Dict[str, Any]) -> bool:
    """A MediUX plan whose poster isn't from MediUX: the "If missing" design,
    overlays on the server's poster, or one sent by hand. Simposter made it, so
    its overlays are kept up to date. Until v2.3.0-beta.21 these counted as
    "leave alone" and stopped being tracked at the first refresh."""
    from . import custom_posters, mediux_first, poster_mode
    try:
        is_tv = state.get("media_type") == "tv"
        mt = "tv" if is_tv else "movie"
        sid, lib, tmdb = state["server_id"], state.get("library_id"), state.get("tmdb_id")
        mode = poster_mode.effective_for_item(sid, str(state["rating_key"]), lib, is_tv, tmdb_id=tmdb)[0]
        key = custom_posters._item_key(mt, tmdb, None)
        if mode not in poster_mode.MEDIUX_MODES or not key or not lib:
            return False
        season = -1 if state.get("season_index") is None else int(state["season_index"])
        source = mediux_first._pieces(poster_mode.group_id_for(sid, str(lib), mt), mt, key).get(season)
        return source in (mediux_first.TEMPLATE, mediux_first.SERVER_OV, mediux_first.MANUAL)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] plan of %s unknown: %s", state.get("title"), e)
        return True  # never forget a poster because of a failed lookup


def park_moved(pairs: List[tuple]) -> int:
    """Park tracked posters whose item the library scan now lists under another
    id, so restore_parked() moves them over and sends them again. Until
    v2.3.0-beta.21 only a failed upload showed that an item was gone. A title
    with the server's poster or a MediUX one plus overlays never got that far:
    its poster couldn't be read, which counted as "waiting for the other app's
    poster", and the new copy never got overlays. Only when the new id is in
    the scan cache and no poster was sent to it (by hand, say)."""
    from .overlay_only import _show_key_for_season
    states = [s for s in db.get_overlay_states(pairs) if s.get("tmdb_id") and not s.get("is_collection")]
    known = db.cached_item_ids(pairs)
    n = 0
    for st in states:
        sid, key, season = st["server_id"], str(st["rating_key"]), st.get("season_index")
        own = key if season is None else _show_key_for_season(key)
        if not own or (sid, str(own)) in known:
            continue
        new = db.find_cached_key_by_tmdb(sid, st.get("library_id"), st.get("media_type") or "movie", st["tmdb_id"])
        if not new or new == str(own) or (season is None and not db.get_overlay_state(sid, new, None)
                                          and db.poster_already_sent(sid, new)):
            continue
        if db.park_overlay_state(sid, key, season):
            n += 1
    return n


def restore_parked(pairs: List[tuple]) -> Dict[str, str]:
    """Re-attach parked posters (item was gone) whose title is back in the
    library under a new id. Returns {state_key: reason} for the restored rows,
    which the run then always re-sends. Rows parked longer than
    PARKED_KEEP_DAYS are dropped."""
    restored: Dict[str, str] = {}
    for row in db.get_parked_overlay_states(pairs):
        server_id, old_key, season_index = row["server_id"], str(row["rating_key"]), row.get("season_index")
        try:
            new_key = _relocate_parked(row)
        except Exception as e:
            logger.debug("[OVERLAY_REFRESH] relocating %s failed: %s", row.get("title"), e)
            new_key = None
        if not new_key:
            try:
                parked = datetime.fromisoformat(str(row.get("parked_at")))
                if (datetime.utcnow() - parked).days > PARKED_KEEP_DAYS:
                    db.delete_parked_overlay_state(server_id, old_key, season_index)
            except Exception:
                pass
            continue
        db.delete_parked_overlay_state(server_id, old_key, season_index)
        if db.get_overlay_state(server_id, new_key, season_index):
            continue  # already tracked again by a newer send
        if str(row.get("meta_rating_key") or "") == old_key:
            row["meta_rating_key"] = new_key
        row["rating_key"] = new_key
        row.pop("parked_at", None)
        # Kept with the record until it's sent: this run may only be looking, or be for other titles.
        row["options"] = {**(row.get("options") or {}), "_restored": True}
        db.upsert_overlay_state(row)
        st = {"server_id": server_id, "rating_key": new_key, "season_index": season_index}
        restored[state_key(st)] = RESTORED_REASON
        logger.info("[OVERLAY_REFRESH] %s is back on its server (%s is now %s); tracking it again",
                    row.get("title") or old_key, old_key, new_key)
    return restored


ADOPTED_REASON = "wasn't kept up to date before; sending the same poster as the other servers"


def _poster_fingerprint(server_id: str, rating_key: str) -> Optional[str]:
    try:
        with db.get_db() as conn:
            row = conn.execute(
                "SELECT fingerprint FROM poster_fingerprints WHERE server_id = ? AND rating_key = ? AND asset_type = 'poster'",
                (server_id, str(rating_key)),
            ).fetchone()
        if not row:
            return None
        from .db_compact import fp_from_db
        return fp_from_db(row["fingerprint"])  # stored as bytes since v2.2.0-beta.33
    except Exception:
        return None


def _same_poster(source: Dict[str, Any], target_server: str, target_key: str) -> bool:
    """Does the copy on target_server show the poster the tracked copy was last
    sent? Compared by the fingerprints recorded at send time (no download)."""
    a = _poster_fingerprint(source["server_id"], source["rating_key"])
    b = _poster_fingerprint(target_server, target_key)
    if not a or not b:
        return False
    try:
        from .poster_drift import compare
        return not compare(a, b)["drift"]
    except Exception:
        return False


def adopt_group_copies(group: dict) -> int:
    """Track every copy of a tracked title on the group's other servers.

    A poster sent to one server could reach the others without a tracking
    record (sends before v1.8.93, Media Mirror, a server added later), so
    Overlay Refresh only ever updated the tracked copy and the others kept an
    old overlay. Each such copy gets a record copied from the tracked one:
    when its recorded poster matches the tracked copy's, it's treated as up to
    date; otherwise the next refresh sends it (reason ADOPTED_REASON). Movies
    and whole shows only; collections and overlay-only titles aren't copied."""
    pairs = group_pairs(group)
    if len(pairs) < 2:
        return 0
    states = db.get_overlay_states(pairs)
    tracked = {(s["server_id"], str(s["rating_key"]), s.get("season_index")) for s in states}
    tables = {"movie": "movie_cache", "tv": "tv_cache"}
    # tmdb id -> keys, per (table, server, library): one query per library.
    copies: Dict[tuple, Dict[int, List[str]]] = {}
    try:
        with db.get_db() as conn:
            for table in tables.values():
                for sid, lid in pairs:
                    by_tmdb: Dict[int, List[str]] = {}
                    for r in conn.execute(
                        f"SELECT rating_key, tmdb_id FROM {table} WHERE server_id = ? AND library_id = ? AND tmdb_id IS NOT NULL",
                        (sid, str(lid)),
                    ):
                        by_tmdb.setdefault(int(r["tmdb_id"]), []).append(str(r["rating_key"]))
                    copies[(table, sid, str(lid))] = by_tmdb
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] sibling lookup failed: %s", e)
        return 0
    adopted = 0
    seen = set()
    for src in states:
        if src.get("is_collection") or is_clean_base(src) or not src.get("tmdb_id"):
            continue
        if src.get("season_index") not in (None, -1):
            continue
        mtype = src.get("media_type") or "movie"
        table = tables.get(mtype)
        if not table:
            continue
        for sid, lid in pairs:
            if sid == src["server_id"]:
                continue
            try:
                keys = copies.get((table, sid, str(lid)), {}).get(int(src["tmdb_id"]), [])
            except (TypeError, ValueError):
                continue
            for key in keys:
                ident = (sid, key, src.get("season_index"))
                if ident in tracked or ident in seen:
                    continue
                if db.is_collection_key(key):
                    continue
                seen.add(ident)
                same = _same_poster(src, sid, key)
                opts = dict(src.get("options") or {})
                if not same:
                    opts["_adopted"] = True
                try:
                    db.upsert_overlay_state({
                        **src,
                        "server_id": sid,
                        "rating_key": key,
                        "library_id": str(lid),
                        "meta_rating_key": key,
                        "options": opts,
                        "summary": src.get("summary") if same else [],
                        "signature": src.get("signature") if same else "",
                    })
                    adopted += 1
                except Exception as e:
                    logger.debug("[OVERLAY_REFRESH] couldn't track %s copy %s: %s", sid, key, e)
    if adopted:
        logger.info("[OVERLAY_REFRESH] Now also keeping %d more copies up to date in group %s (copies on other servers that weren't tracked)",
                    adopted, group.get("name") or group.get("id"))
    return adopted


def state_key(state: Dict[str, Any]) -> str:
    si = state.get("season_index")
    return f"{state['server_id']}:{state['rating_key']}:{-1 if si is None else si}"


def prune_without_overlays(pairs: Optional[List[tuple]] = None) -> int:
    """Stop tracking posters that were sent without any overlay (tracked by
    versions before v1.8.17). They can never change, so they only clutter
    Overlay Refresh. pairs limits it to some (server_id, library_id) pairs."""
    removed = 0
    try:
        states = db.get_overlay_states(pairs) if pairs is not None else db.get_all_overlay_states()
        for state in states:
            # v1.9.162: collection posters are no longer tracked (they get no overlays).
            if not state_overlay_ids(state) or _is_collection_state(state):
                db.delete_overlay_state(state["server_id"], state["rating_key"], state.get("season_index"))
                removed += 1
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] Prune failed: %s", e)
    if removed:
        logger.info("[OVERLAY_REFRESH] Stopped tracking %d poster(s) that were sent without overlays", removed)
    return removed


def _synced_now(data_module, force: bool) -> bool:
    """maintainerr_data / seerr_data .sync(); True only when a fetch was made
    (a fresh snapshot without one is no news for the run's log line)."""
    try:
        before = (data_module.status() or {}).get("fetched_at")
    except Exception:
        before = None
    if not data_module.sync(force=force):
        return False
    try:
        return (data_module.status() or {}).get("fetched_at") != before
    except Exception:
        return True


def prepare_data(states: List[Dict[str, Any]], force_sync: bool = False) -> Dict[str, int]:
    """Before a run checks posters: fetch the lists and ratings its overlays use
    that are past their refresh time (Overlay Manager > Scheduler), so the run
    sees them. Everything still fresh comes from the cache with no API call.
    v2.2.0-beta.33: Maintainerr and Seerr too (their snapshot is fetched again
    when it's over an hour old); `force_sync` (a run started with Force)
    fetches them every time, as every run did before."""
    out = {"lists": 0, "ratings": 0}
    try:
        from . import list_sources, overlay_engine
        elements: List[Dict[str, Any]] = []
        seen = set()
        for state in states:
            for cid in state_overlay_ids(state):
                if cid in seen:
                    continue
                seen.add(cid)
                cfg = db.get_overlay_config(cid) or {}
                elements.extend(e for e in cfg.get("elements") or [] if isinstance(e, dict))
                if cfg.get("conditions"):
                    elements.append({"conditions": cfg["conditions"]})
        if not elements:
            return out
        needs = overlay_engine.needed_data(elements)
        if needs.get("maintainerr"):
            from . import maintainerr_client, maintainerr_data
            if maintainerr_client.is_configured() and _synced_now(maintainerr_data, force_sync):
                out["maintainerr"] = 1
        if needs.get("seerr"):
            from . import seerr_client, seerr_data
            if seerr_client.is_configured() and _synced_now(seerr_data, force_sync):
                out["seerr"] = 1
            # v2.1.15: download each requester's picture again in this run, so a
            # changed picture is drawn (and counts as a change).
            seerr_client.refresh_avatars()
        if needs["lists"]:
            out["lists"] = list_sources.refresh_due(needs["lists"])
        if needs["ratings"]:
            from . import mdblist_client as mdb
            if mdb.has_key():
                for kind, media in (("movie", "movie"), ("show", "tv")):
                    ids = [s.get("tmdb_id") for s in states if s.get("media_type") == media and s.get("tmdb_id") and not s.get("is_collection")]
                    if ids:
                        out["ratings"] += mdb.prefetch_ratings(kind, ids)
    except Exception as e:
        logger.info("[OVERLAY_REFRESH] Updating lists/ratings before the run failed: %s", e)
    if out["lists"] or out["ratings"] or out.get("maintainerr") or out.get("seerr"):
        logger.info("[OVERLAY_REFRESH] Updated %d list(s), %d rating(s)%s%s before checking", out["lists"], out["ratings"],
                    " and the Maintainerr removal dates" if out.get("maintainerr") else "",
                    " and the Seerr requests" if out.get("seerr") else "")
    return out


data_refresh_status: Dict[str, Any] = {"state": "idle"}


def maintainerr_overlays_in_use() -> bool:
    """Maintainerr is set up and some overlay uses its removal dates; the
    Overlay Refresh page and Scheduler then suggest refreshing daily, since
    {leaving} ("Wednesday" -> "tomorrow") changes from day to day."""
    try:
        from . import maintainerr_client, overlay_engine
        if not maintainerr_client.is_configured():
            return False
        for cfg in db.get_all_overlay_configs():
            els = [e for e in cfg.get("elements") or [] if isinstance(e, dict)]
            if cfg.get("conditions"):
                els.append({"conditions": cfg["conditions"]})
            if els and overlay_engine.needed_data(els).get("maintainerr"):
                return True
    except Exception:
        return False
    return False


def refresh_all_data() -> Dict[str, Any]:
    """Overlays → Scheduler → "Refresh now": fetch every list any overlay uses
    and the ratings of every tracked poster whose overlays use a rating,
    regardless of their age. Doesn't re-render anything."""
    from . import list_sources, overlay_engine
    out: Dict[str, Any] = {"lists": 0, "ratings": 0}
    data_refresh_status.update({"state": "running", "lists": 0, "ratings": 0, "error": None,
                                "started_at": datetime.now().isoformat(timespec="seconds")})
    try:
        elements: List[Dict[str, Any]] = []
        for cfg in db.get_all_overlay_configs():
            elements.extend(e for e in cfg.get("elements") or [] if isinstance(e, dict))
            if cfg.get("conditions"):
                elements.append({"conditions": cfg["conditions"]})
        needs = overlay_engine.needed_data(elements)
        if needs.get("maintainerr"):
            from . import maintainerr_client, maintainerr_data
            if maintainerr_client.is_configured():
                out["maintainerr"] = 1 if maintainerr_data.sync(force=True) else 0
        if needs.get("seerr"):
            from . import seerr_client, seerr_data
            if seerr_client.is_configured():
                out["seerr"] = 1 if seerr_data.sync(force=True) else 0
        if needs["lists"]:
            out["lists"] = list_sources.refresh_due(needs["lists"], force=True)
            data_refresh_status["lists"] = out["lists"]
        from . import mdblist_client as mdb
        from . import server_ratings
        states = db.get_all_overlay_states()
        by_config: Dict[str, bool] = {}
        for kind, media in (("movie", "movie"), ("show", "tv")):
            ids = []
            for s in states:
                if s.get("media_type") != media or not s.get("tmdb_id") or s.get("is_collection"):
                    continue
                for cid in state_overlay_ids(s):
                    if cid not in by_config:
                        cfg = db.get_overlay_config(cid) or {}
                        els = [e for e in cfg.get("elements") or [] if isinstance(e, dict)]
                        if cfg.get("conditions"):
                            els.append({"conditions": cfg["conditions"]})
                        by_config[cid] = bool(overlay_engine.needed_data(els)["ratings"])
                    if by_config[cid]:
                        ids.append(s["tmdb_id"])
                        break
            if ids:
                # TMDb scores are read again on each poster's next render.
                server_ratings.forget_tmdb_scores(media, ids)
                if media == "tv":
                    # v2.2.0-beta.33: a show's score comes from its details, kept up to a day.
                    from . import tmdb_client
                    tmdb_client.forget_cached([f"/tv/{t}" for t in ids if str(t).isdigit()])
                if mdb.has_key():
                    out["ratings"] += mdb.prefetch_ratings(kind, ids, force=True)
                data_refresh_status["ratings"] = out["ratings"]
        logger.info("[OVERLAY_REFRESH] Refreshed %d list(s) and %d rating(s) on request", out["lists"], out["ratings"])
        data_refresh_status.update({"state": "done", **out, "finished_at": datetime.now().isoformat(timespec="seconds")})
    except Exception as e:
        logger.warning("[OVERLAY_REFRESH] Refreshing lists/ratings failed: %s", e)
        data_refresh_status.update({"state": "error", "error": str(e)})
    return out


def start_data_refresh() -> bool:
    """refresh_all_data() in a background thread. False if one is already running."""
    with run_status_lock:
        if data_refresh_status.get("state") == "running":
            return False
        data_refresh_status["state"] = "running"
    threading.Thread(target=refresh_all_data, daemon=True).start()
    return True


class RunProgress:
    """v2.2.0-beta.33: a run's long loops logged nothing until the end. One
    INFO line about every 60 s or every 10%, whichever comes first
    ("Movies: 600 of 1,921 checked, 0 changed"), for loops of SMALL or more."""
    EVERY_SECONDS = 60.0
    SMALL = 50

    def __init__(self, name: str, total: int, noun: str = "checked") -> None:
        self.name, self.total, self.noun = name, int(total), noun
        self.last_at = time.monotonic()
        self.last_tenth = 0

    def step(self, done: int, changed: int) -> None:
        if self.total < self.SMALL or done <= 0 or done >= self.total:
            return
        tenth = done * 10 // self.total
        now = time.monotonic()
        if tenth > self.last_tenth or now - self.last_at >= self.EVERY_SECONDS:
            self.last_tenth, self.last_at = max(tenth, self.last_tenth), now
            logger.info("[OVERLAY_REFRESH] %s: %s of %s %s, %s changed", self.name, f"{done:,}", f"{self.total:,}",
                        self.noun, f"{changed:,}")


def run_group(group_id: str, apply: bool, only_keys: Optional[List[str]] = None,
              force: bool = False, scheduled: bool = False, remove: bool = False,
              scope: str = "all") -> Dict[str, Any]:
    """Check (apply=False) or check-and-refresh (apply=True) every tracked
    poster in one group, or with remove=True re-send them without overlays.
    scope (v1.9.128): "all", "posters" (no title cards) or "cards" (the
    group's title cards only); v1.9.137 adds "thumbs" (the overlays on the
    server's own thumb art only). Progress goes to run_status[group_id].
    v2.2.0-beta.33: presets, overlays, settings and poster plans are read once
    per run (backend/run_cache.py) instead of once per poster copy."""
    with run_cache.active():
        return _run_group(group_id, apply, only_keys, force, scheduled, remove, scope)


def _server_answers(server_id: str, known: Dict[str, bool]) -> bool:
    """Asked once per run and server, when its first poster is due."""
    if server_id not in known:
        from .media_server import get_client
        client = get_client(server_id)
        try:
            known[server_id] = client is None or server_id == "plex-1" or bool(client.test_connection())
        except Exception:
            known[server_id] = False
    return known[server_id]


def _run_group(group_id: str, apply: bool, only_keys: Optional[List[str]] = None,
               force: bool = False, scheduled: bool = False, remove: bool = False,
               scope: str = "all") -> Dict[str, Any]:
    if scope not in ("all", "posters", "cards", "thumbs"):
        scope = "all"
    run_id = uuid.uuid4().hex[:12]
    apply = apply or remove
    mode = "remove" if remove else ("apply" if apply else "check")
    _update_status(group_id, {
        "state": "running", "mode": mode, "run_id": run_id, "total": 0, "processed": 0,
        "current": "", "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0,
        "error": None, "items": [], "cards": None, "thumbs": None, "scope": scope, "started_at": datetime.now().isoformat(timespec="seconds"),
    })
    group = None
    log_entries: List[Dict[str, Any]] = []
    try:
        group = find_group(group_id)
        if not group:
            raise ValueError("Library group not found")
        name = group.get("name") or group_id
        whole_run = only_keys is None  # phase lines only for a whole group's run, not a webhook's few titles
        restored = {}
        do_posters = scope in ("all", "posters")
        if only_keys is not None and not any(not str(k).startswith(("card:", "thumb:")) for k in only_keys):
            # v2.2.0-beta.31: only title cards / thumb art picked (an overlay edit
            # that touches no poster): skip the group's poster housekeeping.
            do_posters = False
        if do_posters:
            prune_without_overlays(group_pairs(group))
            if not remove:
                try:
                    park_moved(group_pairs(group))
                except Exception as e:
                    logger.warning("[OVERLAY_REFRESH] looking for titles under a new id failed: %s", e)
            restored = {} if remove else restore_parked(group_pairs(group))
            if not remove:
                try:
                    adopt_group_copies(group)
                except Exception as e:
                    logger.warning("[OVERLAY_REFRESH] tracking other servers' copies failed: %s", e)
        states = db.get_overlay_states(group_pairs(group)) if do_posters else []
        if only_keys is not None:
            wanted = set(only_keys)
            states = [s for s in states if state_key(s) in wanted]
        # Poster modes: a Leave alone title is never touched (and stops being tracked).
        from . import poster_mode
        kept_states = []
        overlay_only_keys = set()
        if whole_run and states:
            logger.info("[OVERLAY_REFRESH] %s: checking the poster plans of %s poster(s)", name, f"{len(states):,}")
        for st in states:
            if _is_collection_state(st):
                # v1.9.162: collection posters are never refreshed; stop tracking them.
                db.delete_overlay_state(st["server_id"], st["rating_key"], st.get("season_index"))
                continue
            pmode = poster_mode.gate(st["server_id"], str(st["rating_key"]), st.get("library_id"),
                                     st.get("media_type") == "tv")
            if pmode == "leave_alone" and not keeps_fallback(st):
                db.delete_overlay_state(st["server_id"], st["rating_key"], st.get("season_index"))
            else:
                kept_states.append(st)
                if pmode == "overlay_only":
                    overlay_only_keys.add(state_key(st))
        states = kept_states
        # v1.9.128: the group's title cards (title_card_overlays.py) are done
        # after the posters: all of them on a whole-group run, else only the
        # episodes whose "card:" keys were picked.
        from . import title_card_overlays, thumb_overlays
        card_only = title_card_overlays.parse_keys(only_keys) if only_keys is not None else None
        do_cards = scope in ("all", "cards") and (only_keys is None or bool(card_only))
        # v1.9.137: then the overlays on the server's own thumb art.
        thumb_only = thumb_overlays.parse_keys(only_keys) if only_keys is not None else None
        do_thumbs = scope in ("all", "thumbs") and (only_keys is None or bool(thumb_only))
        if not remove:
            _update_status(group_id, {"current": "Updating lists and ratings"})
            if whole_run:
                logger.info("[OVERLAY_REFRESH] %s: updating the lists, ratings and other data the overlays use", name)
            prepare_data(states + (title_card_overlays.prepare_states(group) if do_cards else [])
                         + (thumb_overlays.prepare_states(group) if do_thumbs else []), force_sync=force)
        _update_status(group_id, {"total": len(states)})
        items: List[Dict[str, Any]] = []
        counts = {"changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0, "gone": 0}
        if whole_run and states:
            logger.info("[OVERLAY_REFRESH] %s: checking %s poster(s)", name, f"{len(states):,}")
        progress = RunProgress(name, len(states))
        answers: Dict[str, bool] = {}   # server -> answered when first needed (v2.3.0-beta.22)
        waiting: Dict[str, int] = {}
        for i, state in enumerate(states):
            progress.step(i, counts["changed"])
            title = _display_title(state)
            _update_status(group_id, {"processed": i, "current": title})
            entry = {
                "key": state_key(state), "server_id": state["server_id"], "rating_key": state["rating_key"],
                "season_index": state.get("season_index"), "title": title,
            }
            try:
                if remove:
                    result = remove_state(state, source="overlay_refresh")
                    entry["status"] = result["status"]
                    entry["reason"] = result["detail"]
                    if result["status"] == "removed":
                        counts["removed"] += 1
                    elif result["status"] == "gone":
                        counts["gone"] += 1
                    elif result["status"] == "skipped":
                        counts["unchanged"] += 1  # overlay-only title waiting for its base poster
                    else:
                        counts["failed"] += 1
                    items.append(entry)
                    log_entries.append({
                        "server_id": entry["server_id"], "rating_key": entry["rating_key"],
                        "season_index": entry["season_index"], "title": title,
                        "status": entry["status"], "detail": entry["reason"],
                    })
                    _update_status(group_id, {**counts, "items": items[-500:]})
                    continue
                checked = check_state(state)
                if state_key(state) in restored or (state.get("options") or {}).get("_restored"):
                    # Back under a new id: whatever poster it has now wasn't
                    # rendered by this record, so always send ours.
                    checked["changed"] = True
                    checked["reason"] = RESTORED_REASON
                elif (state.get("options") or {}).get("_adopted"):
                    checked["changed"] = True
                    checked["reason"] = ADOPTED_REASON
                if not checked["changed"] and not force:
                    counts["unchanged"] += 1
                    # Posters tracked before the checked values were recorded:
                    # record them now, so the next change can say what changed.
                    if "_facts" not in (state.get("options") or {}) or "_designs" not in (state.get("options") or {}):
                        try:
                            db.upsert_overlay_state({
                                **state,
                                "options": {**(state.get("options") or {}), "_facts": checked["facts"], "_designs": checked["designs"]},
                                "summary": checked["summary"],
                                "signature": checked["signature"],
                            })
                        except Exception as e:
                            logger.debug("[OVERLAY_REFRESH] recording checked values for %s failed: %s", title, e)
                    continue
                counts["changed"] += 1
                entry["reason"] = checked["reason"] or "forced"
                entry["overlay"] = [e.get("label") + (f" = {e['value']}" if e.get("value") else "") for e in checked["summary"]]
                if apply and not _server_answers(state["server_id"], answers):
                    # Off right now: nothing is drawn for it. The next run does it.
                    from .media_server import get_server_label
                    waiting[state["server_id"]] = waiting.get(state["server_id"], 0) + 1
                    counts["waiting"] = counts.get("waiting", 0) + 1
                    entry["status"] = "waiting"
                    entry["reason"] = f"{get_server_label(state['server_id'])} is off; sent by the next run once it's back"
                elif apply:
                    if state_key(state) in overlay_only_keys and not is_clean_base(state):
                        # An Overlay only title tracked from an earlier full
                        # send: never re-render a full poster over the other
                        # app's; draw the overlays on its clean copy instead.
                        result = _refresh_overlay_only(state, "scheduled" if scheduled else "overlay_refresh")
                    else:
                        result = refresh_state(state, checked, source="scheduled" if scheduled else "overlay_refresh")
                    entry["status"] = result["status"]
                    if result["status"] == "updated":
                        counts["updated"] += 1
                    elif result["status"] == "skipped":
                        # Overlay-only title waiting for the other app's poster: not a failure.
                        counts["changed"] -= 1
                        counts["unchanged"] += 1
                        entry["reason"] = result["detail"]
                    else:
                        counts["failed"] += 1
                        entry["reason"] = result["detail"]
                else:
                    entry["status"] = "changed"
            except ItemGone:
                # Removed from the library: park it instead of failing on every
                # run; restore_parked() re-attaches it if the title comes back.
                db.park_overlay_state(state["server_id"], state["rating_key"], state.get("season_index"))
                counts["gone"] += 1
                entry["status"] = "gone"
                entry["reason"] = GONE_DETAIL
                from .media_server import get_server_label
                logger.info("[OVERLAY_REFRESH] %s is no longer on %s; parked until it comes back", title, get_server_label(state["server_id"]))
            except Exception as e:
                counts["failed"] += 1
                entry["status"] = "failed"
                entry["reason"] = str(e)
                logger.warning("[OVERLAY_REFRESH] %s failed: %s", title, e)
            items.append(entry)
            if apply:
                log_entries.append({
                    "server_id": entry["server_id"], "rating_key": entry["rating_key"],
                    "season_index": entry["season_index"], "title": title,
                    "status": entry.get("status"), "detail": entry.get("reason"),
                })
            _update_status(group_id, {**counts, "items": items[-500:]})
        for sid, n in waiting.items():
            from .media_server import get_server_label
            logger.warning("[OVERLAY_REFRESH] %s: %s is off, so %d poster(s) wait for the next run", name, get_server_label(sid), n)

        cards: Dict[str, int] = {}
        if do_cards:
            def card_item(entry: Dict[str, Any]) -> None:
                items.append(entry)
                if apply:
                    log_entries.append({
                        "server_id": entry["server_id"], "rating_key": entry["rating_key"],
                        "season_index": None, "title": entry["title"],
                        "status": entry["status"], "detail": entry["reason"],
                    })
                _update_status(group_id, {"items": items[-500:]})

            cards = title_card_overlays.run_for_group(
                group, mode, force=force, report=card_item, only=card_only,
                progress=lambda text: _update_status(group_id, {"current": text}))
            if not any(cards.values()):  # failures count, even with nothing checked
                cards = {}

        thumbs: Dict[str, int] = {}
        if do_thumbs:
            def thumb_item(entry: Dict[str, Any]) -> None:
                items.append(entry)
                if apply:
                    log_entries.append({
                        "server_id": entry["server_id"], "rating_key": entry["rating_key"],
                        "season_index": None, "title": entry["title"],
                        "status": entry["status"], "detail": entry["reason"],
                    })
                _update_status(group_id, {"items": items[-500:]})

            thumbs = thumb_overlays.run_for_group(
                group, mode, force=force, report=thumb_item, only=thumb_only,
                progress=lambda text: _update_status(group_id, {"current": text}))
            if not any(thumbs.values()):
                thumbs = {}

        stats = {"checked": len(states), **counts}
        if scope != "all":
            stats["scope"] = scope
        if cards:
            stats["cards"] = cards
        if thumbs:
            stats["thumbs"] = thumbs
        _update_status(group_id, {"state": "done", "processed": len(states), "current": "", **counts,
                                  "cards": cards or None, "thumbs": thumbs or None,
                                  "items": items[-500:], "finished_at": datetime.now().isoformat(timespec="seconds")})
        if apply:
            db.add_overlay_refresh_log(run_id, group_id, log_entries)
            cfg = dict(group.get("overlayRefresh") or {})
            cfg["lastRunAt"] = datetime.now().isoformat(timespec="seconds")
            cfg["lastRunStats"] = stats
            db.set_library_group_overlay_refresh(group_id, cfg)
            _notify(group, stats, items, scheduled)
        logger.info("[OVERLAY_REFRESH] %s run for group %s: %s", mode, group.get("name") or group_id, stats)
        return stats
    except Exception as e:
        logger.error("[OVERLAY_REFRESH] Run failed for group %s: %s", group_id, e)
        _update_status(group_id, {"state": "error", "error": str(e)})
        if apply and log_entries:
            db.add_overlay_refresh_log(run_id, group_id, log_entries)
        return {"error": str(e)}


def start_run(group_id: str, apply: bool, only_keys: Optional[List[str]] = None,
              force: bool = False, scheduled: bool = False, remove: bool = False,
              scope: str = "all") -> bool:
    """Start run_group() in a background thread. False if one is already running."""
    with run_status_lock:
        if (run_status.get(group_id) or {}).get("state") == "running":
            return False
        run_status.setdefault(group_id, {})["state"] = "running"
    threading.Thread(target=run_group, args=(group_id, apply, only_keys, force, scheduled, remove, scope), daemon=True).start()
    return True


def _notify(group: dict, stats: Dict[str, int], items: List[Dict[str, Any]], scheduled: bool) -> None:
    """Summary notification; a scheduled run that changed nothing stays quiet."""
    cards = stats.get("cards") or {}
    thumbs = stats.get("thumbs") or {}
    if (scheduled and not stats.get("updated") and not stats.get("failed") and not stats.get("removed")
            and not cards.get("updated") and not cards.get("failed") and not cards.get("removed")
            and not thumbs.get("updated") and not thumbs.get("failed") and not thumbs.get("removed")):
        return
    try:
        from .api.notifications import send_overlay_refresh_notification
        send_overlay_refresh_notification(group, stats, items, scheduled)
    except Exception as e:
        logger.debug("[OVERLAY_REFRESH] notification failed: %s", e)
