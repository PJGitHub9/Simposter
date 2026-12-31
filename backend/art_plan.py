"""A library's artwork plan (v1.9.93): one place that says, per piece, whether
Simposter sends it automatically, where it comes from, and what it's drawn
with. Settings, Library groups shows it as the Library default.

Pieces and their sources:
  poster    design | mediux | server   (+ overlays for mediux/server; waiting for mediux)
  season    series (same as the poster) | design | server   (v1.9.104)
  thumb     design | server   (+ overlays for server, v1.9.137: thumbOverlayPresetId)
  backdrop  design | tmdb | mediux | server   (waiting for mediux: design | tmdb | server; v1.9.94;
                                        v1.9.163: design = the TMDb backdrop drawn with the backdrop
                                        preset presetId, stored as autoBackdropPresetId)
  titlecard design | mediux | server   (waiting for mediux; + overlays for server and mediux, v1.9.128;
                                        mediux without MediUX posters: titleCardSource)

The plan is a view of the settings that already exist (posterModeDefault,
autoGenerate*, mediuxOverlay*, mediuxFallback*, autoSend*, mediuxSend*,
cardFallbackPresetId, followFallbacks; v1.9.94 adds backdropSource,
backdropWaiting and mediuxOneCreator; v1.9.128 titleCardOverlayPresetId and
mediuxCardOverlayPresetId): from_legacy() builds it and
to_legacy() writes it back. The plan itself is never stored, so every part of Simposter
that reads those settings keeps working, and other pages that edit them (the
poster setup guide) stay in step with it.
"""
import copy
from typing import Any, Dict, Optional, Tuple

PIECES = ("poster", "season", "thumb", "backdrop", "titlecard")
SOURCES = {
    "poster": ("design", "mediux", "server"),
    "season": ("series", "design", "server"),
    "thumb": ("design", "server"),
    "backdrop": ("tmdb", "mediux", "server", "design"),
    "titlecard": ("design", "mediux", "server"),
}
_MODE_OF = {("design", False): None, ("design", True): None,
            ("mediux", False): "mediux", ("mediux", True): "mediux_overlay",
            ("server", False): "leave_alone", ("server", True): "overlay_only"}


def _auto_cfg(group: Dict[str, Any], ui: Dict[str, Any]) -> Dict[str, Any]:
    """Where the group's autoGenerate* fields live: its Plex library's mapping
    when it has a Plex member, else the group itself."""
    plex = next((m for m in group.get("members") or [] if m.get("serverId") == "plex-1"), None)
    if not plex:
        return group
    key = "libraryMappings" if group.get("mediaType") == "movie" else "tvShowLibraryMappings"
    maps = (ui.get("plex") or {}).get(key) or []
    return next((m for m in maps if str(m.get("id", "")) == str(plex.get("libraryId"))), None) or {}


def _split(template_id: Optional[str], preset_id: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """A main-Plex mapping can hold "template:preset" in its preset field."""
    if preset_id and ":" in str(preset_id):
        t, p = str(preset_id).split(":", 1)
        return t or template_id, p
    return template_id, preset_id


def from_legacy(group: Dict[str, Any], ui: Dict[str, Any]) -> Dict[str, Any]:
    g = group or {}
    cfg = _auto_cfg(g, ui or {})
    scan = bool(cfg.get("autoGenerateEnabled"))
    dt, dp = _split(cfg.get("autoGenerateTemplateId"), cfg.get("autoGeneratePresetId"))
    dt = dt or ("uniformlogo" if dp else None)
    mode = g.get("posterModeDefault")
    source = {"mediux": "mediux", "mediux_overlay": "mediux",
              "leave_alone": "server", "overlay_only": "server"}.get(mode, "design")
    overlays = mode in ("mediux_overlay", "overlay_only")
    mediux = source == "mediux"

    fb = g.get("mediuxFallbackPresetId")
    if fb is None:  # unset: the design preset, scans on or off (v2.2.0 release 1)
        waiting, wt, wp = ("design", dt, dp) if dp else ("server", None, None)
    elif fb == "none":
        waiting, wt, wp = "server", None, None
    else:
        waiting, wt, wp = "design", g.get("mediuxFallbackTemplateId") or "uniformlogo", fb

    card = g.get("cardFallbackPresetId") or None
    card_overlays = g.get("titleCardOverlayPresetId") or None
    mx_cards = g.get("mediuxCardOverlayPresetId") or None
    if mediux or g.get("titleCardSource") == "mediux":
        # pr-116 edits: MediUX title cards for Simposter design shows too
        # (titleCardSource); with MediUX posters they always are.
        titlecard = {"auto": True if mediux else bool(g.get("autoSendTitleCards")), "source": "mediux", "presetId": card,
                     "waiting": "design" if card else "server",
                     # pr-116 edits: overlays on the MediUX title cards
                     "mediuxOverlayPresetId": str(mx_cards) if mx_cards else None}
    elif card_overlays:
        # v1.9.128: the server's own title cards, with the overlays of a
        # title card preset drawn on them.
        titlecard = {"auto": False, "source": "server", "presetId": card, "waiting": "server",
                     "overlays": True, "overlayPresetId": str(card_overlays)}
    else:
        titlecard = {"auto": bool(g.get("autoSendTitleCards")), "source": "design", "presetId": card,
                     "waiting": "server"}
    thumb_on = g.get("mediuxSendThumbArt") if mediux else g.get("autoSendThumbArt")
    back_on = g.get("mediuxSendBackdrop") if mediux else g.get("autoSendBackdrop")
    return {
        "scan": scan,
        "fillFollowedGaps": bool(g.get("followFallbacks")),
        "oneCreator": bool(g.get("mediuxOneCreator")),
        "poster": {"auto": g.get("autoSendPoster", True) is not False, "source": source,
                   "templateId": dt, "presetId": dp,
                   "overlays": overlays,
                   "overlayTemplateId": (g.get("mediuxOverlayTemplateId") or "uniformlogo") if g.get("mediuxOverlayPresetId") else None,
                   "overlayPresetId": g.get("mediuxOverlayPresetId") or None,
                   "waiting": waiting, "waitingTemplateId": wt, "waitingPresetId": wp},
        "season": {"source": g.get("seasonSource") if g.get("seasonSource") in ("design", "server") else "series",
                   "templateId": g.get("seasonTemplateId") or None, "presetId": g.get("seasonPresetId") or None},
        "thumb": ({"auto": False, "source": "server", "presetId": g.get("autoThumbPresetId") or None,
                   "overlays": True, "overlayPresetId": str(g["thumbOverlayPresetId"])}
                  if g.get("thumbOverlayPresetId") else
                  {"auto": bool(thumb_on), "source": "design", "presetId": g.get("autoThumbPresetId") or None}),
        "backdrop": _backdrop_piece(g, back_on),
        "titlecard": titlecard,
    }


def _backdrop_piece(g: Dict[str, Any], back_on: Any) -> Dict[str, Any]:
    """v1.9.163: like thumb art, a backdrop preset shows as "Simposter design"
    (source design, or MediUX's waiting design) with its preset; without one the
    TMDb backdrop goes as it is (source tmdb, waiting tmdb)."""
    src = g.get("backdropSource") if g.get("backdropSource") in ("mediux", "server") else "tmdb"
    preset = g.get("autoBackdropPresetId") or None
    waiting = "server" if g.get("backdropWaiting") == "server" else "tmdb"
    piece: Dict[str, Any] = {"auto": bool(back_on) and src != "server", "source": src, "waiting": waiting}
    if preset and src == "tmdb":
        piece.update(source="design", presetId=preset)
    elif preset and src == "mediux" and waiting == "tmdb":
        piece.update(waiting="design", presetId=preset)
    return piece


def normalize(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Fill gaps and drop values a piece can't take."""
    p = copy.deepcopy(plan or {})
    out: Dict[str, Any] = {"scan": bool(p.get("scan")), "fillFollowedGaps": bool(p.get("fillFollowedGaps")),
                           "oneCreator": bool(p.get("oneCreator"))}
    for piece in PIECES:
        d = dict(p.get(piece) or {})
        if d.get("source") not in SOURCES[piece]:
            d["source"] = SOURCES[piece][0]
        if piece != "season":
            d["auto"] = bool(d.get("auto", piece == "poster"))
        waits = ("tmdb", "server", "design") if piece == "backdrop" else ("server", "design")
        if d.get("waiting") not in waits:
            d["waiting"] = waits[0]
        d["overlays"] = bool(d.get("overlays"))
        out[piece] = d
    return out


def to_legacy(plan: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(group fields, auto-generate fields) for a plan. The auto-generate
    fields go to the Plex mapping of a Plex-anchored group, else the group.
    A switch that only applies to the other kind of title (MediUX or not) is
    left out, so it keeps its stored value."""
    p = normalize(plan)
    po, th, bd, tc = p["poster"], p["thumb"], p["backdrop"], p["titlecard"]
    mediux = po["source"] == "mediux"
    grp: Dict[str, Any] = {
        "posterModeDefault": _MODE_OF[(po["source"], po["overlays"])],
        "autoSendPoster": po["auto"],
        "mediuxOverlayTemplateId": (po.get("overlayTemplateId") or "uniformlogo") if po.get("overlayPresetId") else None,
        "mediuxOverlayPresetId": po.get("overlayPresetId") or None,
        "autoThumbPresetId": th.get("presetId") or None,
        # v1.9.163: the preset counts only for Simposter design (or MediUX's waiting design).
        "autoBackdropPresetId": (bd.get("presetId") or None)
        if bd["source"] == "design" or (bd["source"] == "mediux" and bd["waiting"] == "design") else None,
        "cardFallbackPresetId": tc.get("presetId") or None,
        "followFallbacks": p["fillFollowedGaps"],
        "mediuxOneCreator": p["oneCreator"],
        "backdropSource": bd["source"] if bd["source"] in ("mediux", "server") else None,
        "backdropWaiting": "server" if bd["waiting"] == "server" else None,
        "seasonSource": p["season"]["source"] if p["season"]["source"] != "series" else None,
        "seasonTemplateId": (p["season"].get("templateId") or "uniformlogo")
        if p["season"]["source"] == "design" and p["season"].get("presetId") else None,
        "seasonPresetId": p["season"].get("presetId") or None if p["season"]["source"] == "design" else None,
    }
    card_preset = tc.get("overlayPresetId") or None
    card_overlays = tc["source"] == "server" and tc["overlays"] and card_preset
    if not mediux:  # MediUX posters: kept as stored, like autoSendTitleCards
        grp["titleCardOverlayPresetId"] = str(card_preset) if card_overlays else None
    # v1.9.137: the server's own thumb art, with a thumb art preset's overlays
    grp["thumbOverlayPresetId"] = str(th["overlayPresetId"]) \
        if th["source"] == "server" and th["overlays"] and th.get("overlayPresetId") else None
    thumb_on = th["auto"] and th["source"] == "design"
    back_on = bd["auto"] and bd["source"] != "server"
    if mediux:
        grp["mediuxSendThumbArt"] = thumb_on
        grp["mediuxSendBackdrop"] = back_on
        if po["waiting"] == "design" and (po.get("waitingPresetId") or po.get("presetId")):
            grp["mediuxFallbackTemplateId"] = po.get("waitingTemplateId") or po.get("templateId") or "uniformlogo"
            grp["mediuxFallbackPresetId"] = po.get("waitingPresetId") or po.get("presetId")
        else:
            grp["mediuxFallbackTemplateId"] = None
            grp["mediuxFallbackPresetId"] = "none"
        if tc["source"] == "mediux":
            grp["cardFallbackPresetId"] = tc.get("presetId") if tc["waiting"] == "design" else None
            grp["mediuxCardOverlayPresetId"] = tc.get("mediuxOverlayPresetId") or None
    else:
        grp["autoSendThumbArt"] = thumb_on
        grp["autoSendBackdrop"] = back_on
        grp["autoSendTitleCards"] = tc["auto"] and tc["source"] in ("design", "mediux")
        grp["titleCardSource"] = "mediux" if tc["source"] == "mediux" else None
        if tc["source"] == "mediux":
            grp["cardFallbackPresetId"] = tc.get("presetId") if tc["waiting"] == "design" else None
            grp["mediuxCardOverlayPresetId"] = tc.get("mediuxOverlayPresetId") or None
    auto = {"autoGenerateEnabled": p["scan"],
            "autoGenerateTemplateId": (po.get("templateId") or "uniformlogo") if po.get("presetId") else None,
            "autoGeneratePresetId": po.get("presetId") or None}
    return grp, auto


def apply(group: Dict[str, Any], ui: Dict[str, Any], plan: Dict[str, Any]) -> None:
    """Write a plan into the group (and its Plex mapping) in place."""
    grp, auto = to_legacy(plan)
    # v2.2.0: an unset MediUX "If missing" shows as the design preset; saved
    # unchanged it stays unset, so library-wide sweeps keep the older rule.
    if (group.get("mediuxFallbackPresetId") is None and grp.get("mediuxFallbackPresetId") not in (None, "none")
            and grp.get("mediuxFallbackPresetId") == _split(auto.get("autoGenerateTemplateId"),
                                                            auto.get("autoGeneratePresetId"))[1]):
        grp["mediuxFallbackPresetId"] = None
        grp["mediuxFallbackTemplateId"] = None
    group.update(grp)
    cfg = _auto_cfg(group, ui)
    if cfg is group:
        group.update(auto)
        return
    if not cfg:  # the Plex library has no mapping entry yet
        plex = next(m for m in group.get("members") or [] if m.get("serverId") == "plex-1")
        key = "libraryMappings" if group.get("mediaType") == "movie" else "tvShowLibraryMappings"
        name = str(plex.get("libraryName") or group.get("name") or "")
        # Named, or its tab says "Library 2" (v2.3.0-beta.13).
        cfg = {"id": str(plex.get("libraryId")), "title": name, "displayName": str(group.get("name") or name)}
        ui.setdefault("plex", {}).setdefault(key, []).append(cfg)
    cfg.update(auto)


def same(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return normalize(a) == normalize(b)


def library_plan(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, Any]]:
    """The artwork plan of the library group this library belongs to."""
    if not library_id:
        return None
    from . import database as db
    from .config import get_library_group_for
    group = get_library_group_for(server_id or "plex-1", str(library_id), media_type)
    if not group:
        return None
    return normalize(from_legacy(group, db.get_ui_settings() or {}))
