"""Season posters and a rule's other pieces (v1.9.104).

Season posters: a TV library's Library default can say where season posters
come from, apart from the show poster (LibraryGroup.seasonSource):

  series  the same as the show poster (unset; the behaviour before)
  design  Simposter design, with seasonPresetId (unset = the title's design
          preset: its rule's, else the library's)
  server  keep the server's season posters: automatic sends leave them alone

Rules: a poster plan rule (LibraryGroup.posterModeRules) can also set the
title's other pieces (rule["pieces"]). A piece the rule leaves out is the same
as the library.

Stacking (v1.9.121): every rule a title matches counts, piece by piece. For
each piece, the matching rules that set it are compared: the more hands-off
choice wins ("Keep the server's" season posters, "Don't send"), the same way
"Keep server poster" wins the poster plan; on a tie the higher rule in the list
wins. A rule whose poster plan is "Same as library" sets only its pieces. A
MediUX rule's "Until then" (pieces.poster) belongs to the rule that set the
poster plan. A title not evaluated since v1.9.121 uses the one rule that gave
it its poster plan, as before.

  season     {source: series|design|server, templateId, presetId}
  backdrop   {send: bool, source}
  thumb      {send: bool, presetId, source, overlayPresetId}
             (send false with an overlayPresetId: keep the server's thumb art
             and draw that thumb art preset's overlays on it; v1.9.137)
  titlecard  {send: bool, presetId, overlayPresetId, source, mediuxOverlayPresetId}
             (send false with an overlayPresetId: keep the server's title cards
             and draw that title card preset's overlays on them; pr-116 edits)

From MediUX (pr-116 edits): send true with source "mediux" takes the piece
from the best-ranked creator's set, followed and upgraded like MediUX first.
When no ranked set has the piece, the title gets the library's choice for it.
Title cards' mediuxOverlayPresetId: a title card preset whose overlays go on
the MediUX cards, "none" for none, unset for the library's MediUX overlays.

Manual sends (Batch Edit, the editor) are not affected. Never raises.
"""
import logging
from typing import Any, Dict, List, Optional, Tuple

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


STACK_PIECES = ("season", "backdrop", "thumb", "titlecard")


def _poster_rule(group_id: str, media_type: str, key: Tuple[str, str]) -> Optional[Dict[str, Any]]:
    """The group's rule (as stored, with its pieces) that gave this title its poster plan."""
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


def _valid_piece(piece: str, p: Any) -> bool:
    if not isinstance(p, dict) or not p:
        return False
    if piece == "season":
        return p.get("source") in SEASON_SOURCES
    return isinstance(p.get("send"), bool)


def _hands_off(piece: str, p: Dict[str, Any]) -> int:
    """How hands-off a piece choice is: keeping the server's / not sending wins."""
    if piece == "season":
        return 1 if p.get("source") == "server" else 0
    return 0 if p.get("send") else 1


def rule_name(rule: Dict[str, Any], is_tv: bool = True) -> str:
    """'Plex label "Aura-poster"' / 'Sonarr tag "anime"'."""
    if (rule.get("source") or "plex_label") == "arr_tag":
        return f'{"Sonarr" if is_tv else "Radarr"} tag "{rule.get("value")}"'
    return f'Plex label "{rule.get("value")}"'


def stack(rules: List[Dict[str, Any]], poster_rule: Optional[Dict[str, Any]],
          is_tv: bool = True) -> Optional[Dict[str, Any]]:
    """One rule-shaped dict from every matching rule (in list order): the poster
    plan rule's own fields, and each piece from the rules as the module
    docstring says. "piece_from" names the rule that set each piece."""
    pieces: Dict[str, Any] = {}
    piece_from: Dict[str, str] = {}
    for piece in STACK_PIECES:
        best = None
        for r in rules:
            p = ((r.get("pieces") or {}) if isinstance(r, dict) else {}).get(piece)
            if _valid_piece(piece, p) and (best is None or _hands_off(piece, p) > _hands_off(piece, best[1])):
                best = (r, p)
        if best:
            pieces[piece] = best[1]
            piece_from[piece] = rule_name(best[0], is_tv)
    waiting = ((poster_rule or {}).get("pieces") or {}).get("poster")
    if isinstance(waiting, dict) and waiting:
        pieces["poster"] = waiting
        piece_from["poster"] = rule_name(poster_rule, is_tv)
    if not poster_rule and not pieces:
        return None
    out = {k: v for k, v in (poster_rule or {}).items() if k != "pieces"}
    out.update(pieces=pieces, piece_from=piece_from)
    if poster_rule:
        out["poster_from"] = rule_name(poster_rule, is_tv)
    return out


def matched_rules(group_id: str, media_type: str, key: Tuple[str, str]) -> Optional[List[Dict[str, Any]]]:
    """The group's rules (as stored) this title matched, in list order; None
    when it hasn't been evaluated since rules started stacking."""
    from . import poster_mode
    hits = poster_mode.stored_hits_for(group_id, media_type, key)
    if hits is None:
        return None
    want = set(hits)
    g = poster_mode._find_group(group_id) or {}
    return [r for r in (g.get("posterModeRules") or [])
            if isinstance(r, dict) and str(r.get("value") or "").strip() and poster_mode.rule_ident(r) in want]


def _rule_for_key(group_id: str, media_type: str, key: Tuple[str, str]) -> Optional[Dict[str, Any]]:
    """The title's rules stacked into one (see stack()); before the title's
    first evaluation, the one rule that gave it its poster plan."""
    poster_rule = _poster_rule(group_id, media_type, key)
    rules = matched_rules(group_id, media_type, key)
    if rules is None:
        return poster_rule
    return stack(rules, poster_rule, media_type == "tv")


def title_rule(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
               tmdb_id=None, tvdb_id=None, strict: bool = False) -> Optional[Dict[str, Any]]:
    """strict: raise when the lookup fails, instead of acting as if no rule
    matched (title card overlays never draw on a guess)."""
    try:
        from . import poster_mode
        res = poster_mode._resolve(server_id or "plex-1", str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        if not res:
            return None
        return _rule_for_key(*res)
    except Exception as e:
        if strict:
            raise
        logger.debug("[PIECES] Rule lookup failed for %s: %s", rating_key, e)
        return None


def rule_piece(rule: Optional[Dict[str, Any]], piece: str) -> Optional[Dict[str, Any]]:
    p = ((rule or {}).get("pieces") or {}).get(piece)
    return p if isinstance(p, dict) and p else None


def from_mediux(p: Optional[Dict[str, Any]]) -> bool:
    """A rule piece set to From MediUX (pr-116 edits)."""
    return bool(p and p.get("send") is True and p.get("source") == "mediux")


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
           tmdb_id=None, tvdb_id=None, rule: Any = _UNSET, strict: bool = False) -> Dict[str, Any]:
    """The title's rule overrides for backdrop, thumb art and title cards:
    {backdrop: bool|None, thumb: bool|None, thumb_preset_id, thumb_overlay_preset_id, cards: bool|None,
    card_preset_id, card_overlay_preset_id, backdrop_source, thumb_source,
    card_source, card_mediux_overlay_preset_id}. None = the library's choice.
    A *_source is "mediux" when the rule takes that piece From MediUX.
    strict: raise when the rule lookup fails."""
    out: Dict[str, Any] = {"backdrop": None, "thumb": None, "thumb_preset_id": None,
                           "thumb_overlay_preset_id": None,
                           "cards": None, "card_preset_id": None, "card_overlay_preset_id": None,
                           "backdrop_source": None, "thumb_source": None, "card_source": None,
                           "card_mediux_overlay_preset_id": None}
    if rule is _UNSET:
        rule = title_rule(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, strict=strict)
    if not rule:
        return out
    b = rule_piece(rule, "backdrop")
    if b and isinstance(b.get("send"), bool):
        out["backdrop"] = b["send"]
        out["backdrop_source"] = "mediux" if from_mediux(b) else None
    t = rule_piece(rule, "thumb")
    if t and isinstance(t.get("send"), bool):
        out["thumb"] = t["send"]
        if from_mediux(t):
            out["thumb_source"] = "mediux"  # while no creator has it: the library's choice
        else:
            out["thumb_preset_id"] = t.get("presetId") or None
        if t["send"] is False:
            # v1.9.137: keep the server's thumb art, with a thumb art preset's overlays
            out["thumb_overlay_preset_id"] = t.get("overlayPresetId") or None
    if is_tv:
        c = rule_piece(rule, "titlecard")
        if c and isinstance(c.get("send"), bool):
            out["cards"] = c["send"]
            if from_mediux(c):
                out["card_source"] = "mediux"
                out["card_mediux_overlay_preset_id"] = c.get("mediuxOverlayPresetId") or None
            else:
                out["card_preset_id"] = c.get("presetId") or None
            if c["send"] is False:
                out["card_overlay_preset_id"] = c.get("overlayPresetId") or None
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


# --- The title's plan, piece by piece (v1.9.121) --------------------------------------

_POSTER_TEXT = {"full": "Simposter design", "overlay_only": "Server's poster + overlays",
                "leave_alone": "Server's poster, untouched", "mediux": "Top MediUX creator",
                "mediux_overlay": "Top MediUX creator + overlays"}


def _pname(template_id: Optional[str], preset_id: Optional[str]) -> str:
    if not preset_id:
        return ""
    try:
        from .overlay_only import preset_name
        return preset_name(template_id or "uniformlogo", preset_id)
    except Exception:
        return str(preset_id)


def title_pieces(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
                 plan: Dict[str, Any], tmdb_id=None, tvdb_id=None) -> Dict[str, Any]:
    """What automatic sends do with each of a title's pieces, and who decided it:
    {"rules": [names of the matching rules, in list order],
     "pieces": [{piece, label, text, from, note}]}. `from` is a rule's name,
    "Library" or "Set by hand". Mirrors auto_extras.send_after() and season().
    `plan` is poster_plan.plan_for()'s (mode, reason, origin, design_preset).
    Read only, never raises."""
    out: Dict[str, Any] = {"rules": [], "pieces": []}
    try:
        from . import poster_mode, auto_extras
        sid = server_id or "plex-1"
        lib = library_id or db.get_library_id_for_rating_key(str(rating_key))
        res = poster_mode._resolve(sid, str(rating_key), lib, is_tv, tmdb_id, tvdb_id)
        merged = None
        if res:
            matched = matched_rules(*res)
            out["rules"] = [rule_name(r, is_tv) for r in (matched or [])]
            merged = _rule_for_key(*res)
        from_ = (merged or {}).get("piece_from") or {}
        mode = plan.get("mode") or "full"
        reason = plan.get("reason") or ""
        rows: List[Dict[str, Any]] = []

        # Poster
        if plan.get("origin") == "following":
            text = "Following a MediUX set"
        else:
            text = _POSTER_TEXT.get(mode, mode)
            if mode == "full" and (plan.get("design_preset") or {}).get("preset_name"):
                text += f": {plan['design_preset']['preset_name']}"
        if reason == "manual":
            who = "Set by hand"
        elif not reason or reason == poster_mode.DEFAULT_REASON:
            who = "Library"
        else:
            who = (merged or {}).get("poster_from") or reason
        cfg = auto_extras.config_for(sid, lib, is_tv)
        rows.append({"piece": "poster", "label": "Poster", "text": text, "from": who,
                     "note": "Auto-send is off for posters" if not cfg["poster"] and mode == "full" else ""})

        # Season posters
        if is_tv:
            g = _group(sid, lib, "tv")
            design = None
            if g.get("seasonSource") == "design" or rule_piece(merged, "season"):
                from . import design_preset
                design = design_preset.for_title(sid, rating_key, lib, True, tmdb_id, tvdb_id)
            s = _season(g, merged, design) if (g.get("seasonSource") or rule_piece(merged, "season")) else \
                {"source": "series", "from": "library", "template_id": None, "preset_id": None}
            text = {"series": "Like the poster", "server": "Server's, untouched"}.get(s["source"]) or \
                f"Simposter design: {_pname(s.get('template_id'), s.get('preset_id'))}"
            rows.append({"piece": "season", "label": "Season posters", "text": text,
                         "from": from_.get("season", "Library") if s["from"] == "rule" else "Library", "note": ""})

        # Backdrop and thumb art (auto_extras.send_after)
        ov = extras(sid, str(rating_key), lib, is_tv, rule=merged)
        mediux = mode in poster_mode.MEDIUX_MODES

        def lib_on(kind: str) -> bool:
            if mediux:
                return bool(cfg[f"mediux_{kind}"])
            if mode in auto_extras.SKIP_MODES:
                return False
            return bool(cfg[kind])

        on = ov["backdrop"] if ov["backdrop"] is not None else lib_on("backdrop")
        src = "TMDb"
        if cfg["backdrop_source"] == "mediux":
            src = "MediUX, else TMDb" if cfg["backdrop_waiting"] == "tmdb" else "MediUX"
        if ov.get("backdrop_source") == "mediux":
            # pr-116 edits: the rule's From MediUX, else the library's choice
            lib_tmdb = lib_on("backdrop") and (cfg["backdrop_source"] != "mediux" or cfg["backdrop_waiting"] == "tmdb")
            src = "MediUX, else TMDb" if lib_tmdb else "MediUX"
        # v1.9.163: the TMDb backdrop drawn with the library's backdrop preset (Simposter design).
        if cfg.get("backdrop_preset_id") and "TMDb" in src:
            design = f"Simposter design: {_pname('backdrop', cfg['backdrop_preset_id'])}"
            src = design if src == "TMDb" else src.replace("TMDb", design)
        note = ""
        if not on and ov["backdrop"] is None and mode == "leave_alone" and cfg["backdrop"]:
            note = "Not sent when the poster is kept untouched. A rule can turn it on."
        rows.append({"piece": "backdrop", "label": "Backdrop", "text": f"Sent ({src})" if on else "Not sent",
                     "from": from_.get("backdrop", "Library") if ov["backdrop"] is not None else "Library",
                     "note": note})

        on = ov["thumb"] if ov["thumb"] is not None else lib_on("thumb")
        tp = ov["thumb_preset_id"] or cfg["thumb_preset_id"]
        text = (f"Sent: {_pname('thumbart', tp)}" if tp else "Sent") if on else "Not sent"
        note = ""
        if ov.get("thumb_source") == "mediux":
            # pr-116 edits: the rule's From MediUX, else the library's choice
            text = "From your MediUX creators"
            if lib_on("thumb"):
                text += f"; until then {_pname('thumbart', tp)}" if tp else "; until then Simposter's"
            note = "MediUX thumb art goes to Jellyfin and Emby only."
        # v1.9.137: the server's own thumb art with a thumb art preset's overlays
        if ov["thumb"] is False:
            tov = ov.get("thumb_overlay_preset_id")
        elif ov["thumb"] is None and not on:
            tov = _group(sid, lib, "tv" if is_tv else "movie").get("thumbOverlayPresetId")
            if mode == "leave_alone" and reason != poster_mode.DEFAULT_REASON:
                tov = None
        else:
            tov = None
        if tov:
            text = f"Server's, with overlays: {_pname('thumbart', tov)}"
            note = "Drawn on Jellyfin and Emby. Overlay Refresh keeps them up to date."
        rows.append({"piece": "thumb", "label": "Thumb art", "text": text,
                     "from": from_.get("thumb", "Library") if ov["thumb"] is not None else "Library",
                     "note": note})

        # Title cards (TV)
        if is_tv:
            note = ""
            who = from_.get("titlecard", "Library") if ov["cards"] is not None else "Library"
            card_overlays = None  # pr-116 edits: overlays on the server's own title cards
            if ov["cards"] is False:
                text = "Not sent"
                # Leave alone and MediUX shows never get them (title_card_overlays.show_preset)
                if not mediux and mode != "leave_alone":
                    card_overlays = ov.get("card_overlay_preset_id")
            elif mediux:
                text = "From your MediUX creators"
                try:  # pr-116 edits: with a title card preset's overlays
                    from . import title_card_overlays as tco
                    mx = tco.mediux_card_preset(_group(sid, lib, "tv"), sid, str(rating_key), lib, tmdb_id, tvdb_id)
                    if mx:
                        from .title_cards import TITLECARD_TEMPLATE
                        text += f", with overlays: {_pname(TITLECARD_TEMPLATE, mx)}"
                except Exception as e:
                    logger.debug("[PIECES] MediUX card overlays of %s: %s", rating_key, e)
            elif ov["cards"] is True and ov.get("card_source") == "mediux":
                # pr-116 edits: the rule's Title cards: From MediUX, with the
                # library's choice while no creator has an episode's card
                from .title_cards import TITLECARD_TEMPLATE
                from . import mediux_first
                pid = mediux_first._library_card_choice(sid, lib, mode)
                text = "From your MediUX creators" + (
                    f"; until then {_pname(TITLECARD_TEMPLATE, pid)}" if pid else "; until then the server's")
                try:
                    from . import title_card_overlays as tco
                    mx = tco.mediux_card_preset(_group(sid, lib, "tv"), sid, str(rating_key), lib, tmdb_id, tvdb_id)
                    if mx:
                        text += f", with overlays: {_pname(TITLECARD_TEMPLATE, mx)}"
                except Exception as e:
                    logger.debug("[PIECES] MediUX card overlays of %s: %s", rating_key, e)
            elif ov["cards"] is None and cfg.get("card_source") == "mediux" and mode == "full":
                # pr-116 edits: Title cards From MediUX for Simposter design shows
                if not cfg["cards"]:
                    text, note = "Not sent", "Turn on Auto-send under Title cards to get them from MediUX."
                else:
                    pid = cfg["card_preset_id"]
                    from .title_cards import TITLECARD_TEMPLATE
                    text = "From your MediUX creators" + (
                        f"; until then {_pname(TITLECARD_TEMPLATE, pid)}" if pid else "")
                    try:
                        from . import title_card_overlays as tco
                        mx = tco.mediux_card_preset(_group(sid, lib, "tv"), sid, str(rating_key), lib, tmdb_id,
                                                    tvdb_id)
                        if mx:
                            text += f", with overlays: {_pname(TITLECARD_TEMPLATE, mx)}"
                    except Exception as e:
                        logger.debug("[PIECES] MediUX card overlays of %s: %s", rating_key, e)
            else:
                want = ov["cards"] if ov["cards"] is not None else cfg["cards"]
                preset = ov["card_preset_id"] or cfg["card_preset_id"]
                server_poster = mode in ("leave_alone", "overlay_only")
                if want and not preset:
                    text, note = "Not sent", "No title card preset is set."
                elif want and (mode == "full" or (server_poster and ov["cards"])):
                    from .title_cards import TITLECARD_TEMPLATE
                    text = f"Simposter design: {_pname(TITLECARD_TEMPLATE, preset)}"
                else:
                    text = "Not sent"
                    if want and server_poster:
                        note = ("The library's title cards go with a Simposter design poster. "
                                "A rule can set Title cards to Make them with a preset.")
            if ov["cards"] is None and text == "Not sent" and not mediux and mode != "leave_alone":
                card_overlays = _group(sid, lib, "tv").get("titleCardOverlayPresetId") or None
            if card_overlays:
                from .title_cards import TITLECARD_TEMPLATE
                text = f"Server's, with overlays: {_pname(TITLECARD_TEMPLATE, card_overlays)}"
                note = ""
            rows.append({"piece": "titlecard", "label": "Title cards", "text": text, "from": who, "note": note})
        out["pieces"] = rows
    except Exception as e:
        logger.debug("[PIECES] Plan list failed for %s: %s", rating_key, e)
    return out
