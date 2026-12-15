"""Season posters and a rule's other pieces (v1.9.104).

Season posters: a TV library's Library default can say where season posters
come from, apart from the show poster (LibraryGroup.seasonSource):

  series  the same as the show poster (unset; the behaviour before)
  design  Simposter design, with seasonPresetId (unset = the title's design
          preset: its rule's, else the library's)
  server  keep the server's season posters: automatic sends leave them alone

Rules: a poster plan rule (LibraryGroup.posterModeRules) can also set the
title's other pieces (rule["pieces"]). A piece the rule leaves out is the same
as the library. The rule that gave the title its poster plan is the one used.

  season     {source: series|design|server, templateId, presetId}
  backdrop   {send: bool}
  thumb      {send: bool, presetId}
  titlecard  {send: bool, presetId}

Manual sends (Batch Edit, the editor) are not affected. Never raises.
"""
import logging
from typing import Any, Dict, Optional, Tuple

from . import database as db

logger = logging.getLogger("simposter")

SEASON_SOURCES = ("series", "design", "server")
_UNSET = object()


def _group(server_id: Optional[str], library_id: Optional[str], media_type: str) -> Dict[str, Any]:
    if not library_id:
        return {}
    try:
        from .config import get_library_group_for
        return get_library_group_for(server_id or "plex-1", str(library_id), media_type) or {}
    except Exception:
        return {}


def _rule_for_key(group_id: str, media_type: str, key: Tuple[str, str]) -> Optional[Dict[str, Any]]:
    """The group's rule (as stored, with its pieces) that gave this title its plan."""
    from . import poster_mode, design_preset
    with db.get_db() as conn:
        row = poster_mode._row(conn, group_id, media_type, key)
    reason = (row["rule_reason"] if row is not None else None) or ""
    if not reason or reason == poster_mode.DEFAULT_REASON:
        return None
    g = poster_mode._find_group(group_id) or {}
    for r in g.get("posterModeRules") or []:
        if isinstance(r, dict) and r.get("mode") == row["rule_mode"] and design_preset._reason_matches(r, reason):
            return r
    return None


def title_rule(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
               tmdb_id=None, tvdb_id=None) -> Optional[Dict[str, Any]]:
    try:
        from . import poster_mode
        res = poster_mode._resolve(server_id or "plex-1", str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        if not res:
            return None
        return _rule_for_key(*res)
    except Exception as e:
        logger.debug("[PIECES] Rule lookup failed for %s: %s", rating_key, e)
        return None


def rule_piece(rule: Optional[Dict[str, Any]], piece: str) -> Optional[Dict[str, Any]]:
    p = ((rule or {}).get("pieces") or {}).get(piece)
    return p if isinstance(p, dict) and p else None


def _preset_ok(template_id: Optional[str], preset_id: Optional[str]) -> bool:
    try:
        return bool(template_id and preset_id and db.get_preset(template_id, preset_id))
    except Exception:
        return False


def _season(g: Dict[str, Any], rule: Optional[Dict[str, Any]], design: Optional[Dict[str, str]]) -> Dict[str, Any]:
    source = g.get("seasonSource") if g.get("seasonSource") in SEASON_SOURCES else "series"
    t, p, frm = g.get("seasonTemplateId"), g.get("seasonPresetId"), "library"
    rp = rule_piece(rule, "season")
    if rp and rp.get("source") in SEASON_SOURCES:
        source, t, p, frm = rp["source"], rp.get("templateId"), rp.get("presetId"), "rule"
    out: Dict[str, Any] = {"source": source, "from": frm, "template_id": None, "preset_id": None}
    if source != "design":
        return out
    if p and _preset_ok(t or "uniformlogo", p):
        out.update(template_id=t or "uniformlogo", preset_id=p)
    elif design:
        if p:
            logger.warning("[PIECES] Season preset %s no longer exists; using the design preset", p)
        out.update(template_id=design["template_id"], preset_id=design["preset_id"])
    else:
        logger.info("[PIECES] Season posters are set to Simposter design but there's no preset; "
                    "treating them like the show poster")
        out["source"] = "series"
    return out


def season(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
           tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """{source, template_id, preset_id, from} for a show's season posters."""
    if not is_tv:
        return {"source": "series", "from": "library", "template_id": None, "preset_id": None}
    try:
        lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
        g = _group(server_id, lib, "tv")
        rule = title_rule(server_id, rating_key, lib, True, tmdb_id, tvdb_id)
        if not g.get("seasonSource") and not rule_piece(rule, "season"):
            return {"source": "series", "from": "library", "template_id": None, "preset_id": None}
        from . import design_preset
        design = design_preset.for_title(server_id, rating_key, lib, True, tmdb_id, tvdb_id)
        return _season(g, rule, design)
    except Exception as e:
        logger.debug("[PIECES] Season choice failed for %s: %s", rating_key, e)
        return {"source": "series", "from": "library", "template_id": None, "preset_id": None}


def season_for_key(group_id: str, key: Tuple[str, str], server_id: str, library_id: Optional[str],
                   fallback: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """season() for a show known by its item key (MediUX first, followed sets).
    `fallback`: the design preset to use when the choice names none."""
    try:
        g = _group(server_id, library_id, "tv")
        rule = _rule_for_key(group_id, "tv", key)
        if not g.get("seasonSource") and not rule_piece(rule, "season"):
            return {"source": "series", "from": "library", "template_id": None, "preset_id": None}
        design = fallback
        if not design:
            from . import design_preset
            design = design_preset.library_preset(server_id, library_id, "tv")
        return _season(g, rule, design)
    except Exception as e:
        logger.debug("[PIECES] Season choice failed for %s: %s", key, e)
        return {"source": "series", "from": "library", "template_id": None, "preset_id": None}


def extras(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
           tmdb_id=None, tvdb_id=None, rule: Any = _UNSET) -> Dict[str, Any]:
    """The title's rule overrides for backdrop, thumb art and title cards:
    {backdrop: bool|None, thumb: bool|None, thumb_preset_id, cards: bool|None,
    card_preset_id}. None = the library's choice."""
    out: Dict[str, Any] = {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                           "cards": None, "card_preset_id": None}
    if rule is _UNSET:
        rule = title_rule(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
    if not rule:
        return out
    b = rule_piece(rule, "backdrop")
    if b and isinstance(b.get("send"), bool):
        out["backdrop"] = b["send"]
    t = rule_piece(rule, "thumb")
    if t and isinstance(t.get("send"), bool):
        out["thumb"] = t["send"]
        out["thumb_preset_id"] = t.get("presetId") or None
    if is_tv:
        c = rule_piece(rule, "titlecard")
        if c and isinstance(c.get("send"), bool):
            out["cards"] = c["send"]
            out["card_preset_id"] = c.get("presetId") or None
    return out


def extras_for_key(group_id: str, media_type: str, key: Tuple[str, str]) -> Dict[str, Any]:
    try:
        rule = _rule_for_key(group_id, media_type, key)
    except Exception:
        rule = None
    return extras(None, "", None, media_type == "tv", rule=rule)


def season_indexes(server_id: str, rating_key: str) -> list:
    """The show's season numbers on this server ([] when they can't be listed)."""
    try:
        from .api.batch import _list_show_seasons
        return sorted({int(s["index"]) for s in _list_show_seasons(str(rating_key), server_id) or []
                       if s.get("index") is not None})
    except Exception as e:
        logger.debug("[PIECES] Couldn't list seasons for %s: %s", rating_key, e)
        return []


def seasons_drawn_for_server_poster(server_id: Optional[str], rating_key: str, library_id: Optional[str],
                                    tmdb_id=None, tvdb_id=None) -> bool:
    """A show that keeps its server poster (with or without overlays): may
    Simposter design draw its season posters? Not for a MediUX title (MediUX
    first does its seasons) or one that follows a MediUX set or boxset."""
    try:
        from . import poster_mode
        sid = server_id or "plex-1"
        mode, _ = poster_mode.effective_for_item(sid, str(rating_key), library_id, True, tmdb_id, tvdb_id)
        if mode not in ("leave_alone", "overlay_only"):
            return False
        return not poster_mode._followed_mode(sid, str(rating_key), library_id, True, tmdb_id, tvdb_id)
    except Exception:
        return False


def overlay_seasons(server_id: Optional[str], rating_key: str, library_id: Optional[str],
                    tmdb_id=None, tvdb_id=None) -> bool:
    """Do the overlay paths put overlays on this show's season posters? Not
    when its seasons keep the server's or are drawn by Simposter design."""
    return season(server_id, rating_key, library_id, True, tmdb_id, tvdb_id)["source"] == "series"


def draw_seasons_for_server_poster(mode: str, server_id: Optional[str], rating_key: str,
                                   library_id: Optional[str], auto_send: bool, source: str,
                                   tmdb_id=None, tvdb_id=None) -> bool:
    """For a show the scans left alone or gave overlays: draw its season posters
    with Simposter design when the season choice says so. True when it did."""
    if not auto_send or mode not in ("leave_alone", "overlay_only"):
        return False
    pick = season(server_id, rating_key, library_id, True, tmdb_id, tvdb_id)
    if pick["source"] != "design":
        return False
    if not seasons_drawn_for_server_poster(server_id, rating_key, library_id, tmdb_id, tvdb_id):
        return False
    try:
        from .api.webhooks import _process_webhook_poster_generation
        logger.info("[PIECES] %s: season posters drawn with %s:%s", rating_key, pick["template_id"], pick["preset_id"])
        _process_webhook_poster_generation(
            str(rating_key), pick["template_id"], pick["preset_id"], auto_send, [], library_id, is_tv=True,
            include_seasons=True, affected_seasons=None, server_id=server_id or "plex-1", source=source,
            mode_checked=True, include_series=False, seasons_done=True)
        return True
    except Exception as e:
        logger.warning("[PIECES] %s: season posters failed: %s", rating_key, e)
        return False
