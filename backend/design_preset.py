"""Which preset draws a title's Simposter design (v1.9.89).

One answer for webhooks, auto-generate and the overlay paths:

1. A poster plan rule that matched the title (a Plex label or a Radarr/Sonarr
   tag) and says "Simposter design" with its own preset.
2. For a webhook, the preset named in an old webhook URL
   (/webhook/radarr/{template}/{preset}), when that preset still exists
   (v1.9.139: a webhook made for one preset keeps drawing with it).
3. The library's design preset (Settings -> Library groups, the "Library default"
   block; stored as the group's auto-generate template/preset, read whether or
   not "make posters for new titles a scan finds" is on). With none, in a
   MediUX or Server's poster group: its If missing, else its Overlays design.

Never raises: on an error the caller's fallback is returned.
"""
from typing import Any, Dict, Optional, Tuple

from . import database as db
from .config import logger


def _exists(template_id: Optional[str], preset_id: Optional[str]) -> bool:
    if not (template_id and preset_id):
        return False
    try:
        return bool(db.get_preset(template_id, preset_id))
    except Exception:
        return False


def library_preset(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, str]]:
    """The library group's design preset, enabled or not, if it still exists."""
    if not library_id:
        return None
    try:
        from .config import get_library_group_for
        group = get_library_group_for(server_id or "plex-1", str(library_id), media_type)
        if not group:
            return None
        plex_member = next((m for m in group.get("members") or [] if m.get("serverId") == "plex-1"), None)
        if plex_member:
            key = "libraryMappings" if media_type == "movie" else "tvShowLibraryMappings"
            mappings = ((db.get_ui_settings() or {}).get("plex") or {}).get(key) or []
            cfg = next((m for m in mappings if str(m.get("id", "")) == str(plex_member.get("libraryId"))), None) or {}
        else:
            cfg = group
        t, p = cfg.get("autoGenerateTemplateId") or "uniformlogo", cfg.get("autoGeneratePresetId")
        if p and _exists(t, p):
            return {"template_id": t, "preset_id": p}
    except Exception as e:
        logger.debug("[DESIGN_PRESET] Library design lookup failed: %s", e)
    return None


def stand_in(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, str]]:
    """v2.3.0-beta.9: the design for a title that you or a rule set to Simposter
    design in a group whose posters come from elsewhere and that names no design
    for it: the group's If missing design, else its Overlays design. None for a
    Simposter design group (it needs its own) and Don't touch."""
    if not library_id:
        return None
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id or "plex-1", str(library_id), media_type) or {}
        mode = g.get("posterModeDefault")
        picks = []
        if mode in ("mediux", "mediux_overlay") and g.get("mediuxFallbackPresetId") != "none":
            picks.append((g.get("mediuxFallbackTemplateId"), g.get("mediuxFallbackPresetId")))
        if mode in ("mediux_overlay", "overlay_only"):
            picks.append((g.get("mediuxOverlayTemplateId"), g.get("mediuxOverlayPresetId")))
        for t, p in picks:
            if p and _exists(t or "uniformlogo", p):
                return {"template_id": t or "uniformlogo", "preset_id": p}
    except Exception as e:
        logger.debug("[DESIGN_PRESET] Stand-in design lookup failed: %s", e)
    return None


def _reason_matches(rule: Dict[str, Any], reason: str) -> bool:
    value = str(rule.get("value") or "")
    if rule.get("source") == "arr_tag":
        return reason.endswith(f' tag "{value}"') and reason.split(" ", 1)[0] in ("radarr", "sonarr")
    return reason == f'plex label "{value}"'


def rule_preset(group_id: str, mode: str, reason: str) -> Optional[Dict[str, str]]:
    """The preset of the "Simposter design" rule that gave the title its plan."""
    if mode != "full" or not reason or not group_id:
        return None
    from . import poster_mode
    for r in poster_mode.rules_for(group_id):
        if r.get("mode") == "full" and r.get("preset_id") and _reason_matches(r, reason):
            if _exists(r.get("template_id"), r.get("preset_id")):
                return {"template_id": r["template_id"], "preset_id": r["preset_id"]}
            logger.warning("[DESIGN_PRESET] The rule for %s names design %s, which no longer exists",
                           reason, r.get("preset_id"))
    return None


def for_title(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
              tmdb_id=None, tvdb_id=None) -> Optional[Dict[str, str]]:
    """{template_id, preset_id, source: "rule" | "library"} for this title, or None."""
    from . import poster_mode
    server_id = server_id or "plex-1"
    media_type = "tv" if is_tv else "movie"
    mode = None
    try:
        lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
    except Exception:
        lib = library_id
    try:
        mode, reason = poster_mode.effective_for_item(server_id, str(rating_key), lib, is_tv,
                                                      tmdb_id=tmdb_id, tvdb_id=tvdb_id)
        res = poster_mode._resolve(server_id, str(rating_key), lib, is_tv, tmdb_id, tvdb_id)
        if res:
            found = rule_preset(res[0], mode, reason)
            if found:
                return dict(found, source="rule")
    except Exception as e:
        logger.debug("[DESIGN_PRESET] Rule design lookup failed for %s: %s", rating_key, e)
    found = library_preset(server_id, lib, media_type) or (stand_in(server_id, lib, media_type) if mode == "full" else None)
    return dict(found, source="library") if found else None


def resolve(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
            url_template: Optional[str], url_preset: Optional[str], tmdb_id=None, tvdb_id=None,
            log_tag: str = "[WEBHOOK]") -> Tuple[Optional[str], Optional[str]]:
    """(template_id, preset_id) a webhook or scan draws this title with: a
    matching rule's preset, else the one in the webhook URL (v1.9.139: the
    URL's preset beats the library's, so an old one-preset webhook keeps its
    look), else the library's (may be None)."""
    found = for_title(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
    url_t = url_template or "uniformlogo"
    if found and found["source"] == "rule":
        if url_preset and (found["preset_id"], found["template_id"]) != (url_preset, url_t):
            logger.info("%s %s: using the rule's design %s over the URL's %s",
                        log_tag, rating_key, found["preset_id"], url_preset)
        return found["template_id"], found["preset_id"]
    if url_preset and (_exists(url_t, url_preset) or not found):
        return url_t, url_preset
    if found:
        if url_preset:
            logger.info("%s %s: the URL's design %s no longer exists; using the library's %s",
                        log_tag, rating_key, url_preset, found["preset_id"])
        return found["template_id"], found["preset_id"]
    return None, None


def mediux_fallback(server_id: str, library_id: Optional[str], media_type: str,
                    rule: Optional[Dict[str, Any]] = None, legacy_unset: bool = False,
                    group_id: Optional[str] = None, item_key: Optional[str] = None) -> Optional[Dict[str, str]]:
    """The preset a MediUX title gets when no ranked creator has the piece
    (v1.9.90, LibraryGroup.mediuxFallbackPresetId). Unset: the library's design
    preset, whether or not scans make posters (v2.2.0 release 1; before, only
    with "make posters for new titles" on, so titles with scans off got
    nothing). `legacy_unset`: the older rule, for library-wide sweeps, so
    titles skipped before wait for their own trigger. "none": no fallback.
    `rule` (v1.9.105): the title's MediUX rule; its pieces.poster.waiting
    ("server" or "design" with presetId, else the design preset) wins.
    `group_id`/`item_key` (v2.2.0): the title's own choice beats both."""
    from . import overlay_only
    if not library_id:
        return None
    if group_id and item_key:
        from . import overlay_check
        own = overlay_check.if_missing(group_id, media_type, item_key)
        if own == "server":
            return None
        if own and own.startswith("preset:"):
            _p, t, p = (own.split(":", 2) + ["", ""])[:3]
            if p and _exists(t or "uniformlogo", p):
                return {"template_id": t or "uniformlogo", "preset_id": p}
            logger.warning("[DESIGN_PRESET] The title's own MediUX fallback design %s no longer exists", p)
    w = ((rule or {}).get("pieces") or {}).get("poster") or {}
    if w.get("waiting") == "server":
        return None
    if w.get("waiting") == "design":
        t, p = w.get("templateId") or "uniformlogo", w.get("presetId")
        if p and _exists(t, p):
            return {"template_id": t, "preset_id": p}
        if p:
            logger.warning("[DESIGN_PRESET] The rule's MediUX fallback design %s no longer exists", p)
        return library_preset(server_id, library_id, media_type) or stand_in(server_id, library_id, media_type)
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id or "plex-1", str(library_id), media_type) or {}
        p = g.get("mediuxFallbackPresetId")
        if p is None:
            if legacy_unset:
                return overlay_only._group_auto_generate(server_id, library_id, media_type)
            return library_preset(server_id, library_id, media_type)
        if p == "none":
            return None
        t = g.get("mediuxFallbackTemplateId") or "uniformlogo"
        if _exists(t, p):
            return {"template_id": t, "preset_id": p}
        logger.warning("[DESIGN_PRESET] The MediUX fallback design %s no longer exists", p)
    except Exception as e:
        logger.debug("[DESIGN_PRESET] MediUX fallback lookup failed: %s", e)
    return None
