# backend/api/mediux_follow.py
"""Following MediUX sets (Simposter v2, backend/mediux_follow.py): what a
title follows, import-and-follow, stop following, and a manual check."""
import threading
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import custom_posters, mediux_client
from .. import mediux_follow as mf
from ..config import logger

router = APIRouter()

_check_lock = threading.Lock()


class _Title(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    tmdb_id: Optional[int] = None
    tvdb_id: Optional[int] = None


class ImportRequest(_Title):
    set_id: str = Field(..., min_length=1, max_length=64)
    pieces: List[str] = Field(default_factory=lambda: ["poster", "logo", "backdrop"])
    with_overlays: bool = False
    # The poster preset whose overlays to draw; empty = the library's auto-generate preset.
    overlay_template_id: Optional[str] = None
    overlay_preset_id: Optional[str] = None
    # Ticked pieces the set doesn't have yet: wait for the creator to add them (v1.9.61).
    wait_missing: bool = False


POSTER_TEMPLATES = ("uniformlogo",)


def poster_presets() -> List[dict]:
    """Presets that can draw overlays on a poster: the poster template's
    presets (Kometa Creator presets make collection art and are left out),
    each with whether it has any overlays. Sorted with overlays first, then by name."""
    from .. import database as db, overlay_only
    out = []
    for tid in POSTER_TEMPLATES:
        for p in (db.get_all_presets() or {}).get(tid, {}).get("presets", []) or []:
            pid = str(p.get("id") or "")
            if not pid:
                continue
            try:
                ids, _below = overlay_only._overlay_lists(tid, pid, None, None)
                has = bool(ids) or bool(overlay_only._legacy_overlay(tid, pid))
            except Exception:
                has = False
            out.append({"template_id": tid, "preset_id": pid, "preset_name": p.get("name") or pid,
                        "has_overlays": has})
    out.sort(key=lambda x: (not x["has_overlays"], x["preset_name"].lower()))
    return out


def _overlay_choice(template_id: Optional[str], preset_id: Optional[str]) -> Optional[dict]:
    """The picked overlay preset, checked; None when none was picked."""
    if not preset_id:
        return None
    tid = template_id or "uniformlogo"
    if tid not in POSTER_TEMPLATES:
        raise HTTPException(400, "Overlays come from a poster preset, not a Kometa Creator one")
    found = next((p for p in poster_presets() if p["template_id"] == tid and p["preset_id"] == preset_id), None)
    if not found:
        raise HTTPException(400, f"No poster preset '{preset_id}'")
    if not found["has_overlays"]:
        raise HTTPException(400, f"The {found['preset_name']} preset has no overlays")
    return {"template_id": tid, "preset_id": preset_id}


class DropRequest(_Title):
    piece: str = "poster"
    season_index: Optional[int] = None


def _key(t: _Title):
    if t.media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    key = custom_posters._item_key(t.media_type, t.tmdb_id, t.tvdb_id)
    if not key:
        raise HTTPException(400, "The title needs a TMDb (or TVDB) id")
    gid, _members = custom_posters.group_members(t.server_id, str(t.library_id), t.media_type)
    return gid, key


@router.get("/mediux-follow/item")
def api_item(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie",
             tmdb_id: Optional[int] = None, tvdb_id: Optional[int] = None):
    if not library_id:
        raise HTTPException(400, "library_id is required")
    gid, key = _key(_Title(server_id=server_id, library_id=library_id, media_type=media_type,
                           tmdb_id=tmdb_id, tvdb_id=tvdb_id))
    return {"pieces": [r for r in mf.list_for_item(gid, media_type, key) if r["piece"] != mf.TITLE_CARD],
            "waiting": mf.wanted_for_item(gid, media_type, key)}


@router.get("/mediux-follow/overlay-presets")
def api_overlay_presets():
    """Poster presets an import "with overlays" can draw (Kometa Creator presets left out)."""
    return {"presets": poster_presets()}


def overlay_preset_for(server_id: str, library_id: str, media_type: str) -> Optional[dict]:
    """The template and preset whose overlays "import with overlays" draws: the
    library's auto-generate setting (overlay_only._group_auto_generate, the same
    lookup the import itself makes). None when the library has none, in which
    case there are no overlays to draw."""
    from .. import overlay_only
    from .. import database as db
    from ..mediux_first import library_overlay
    cfg = (library_overlay(server_id, library_id or None, media_type)
           or overlay_only._group_auto_generate(server_id, library_id or None, media_type))
    if not cfg:
        return None
    template_id = str(cfg.get("template_id") or "")
    preset_id = str(cfg.get("preset_id") or "")
    name = overlay_only.preset_name(template_id, preset_id)
    return {"template_id": template_id, "preset_id": preset_id, "preset_name": name}


@router.get("/mediux-follow/overlay-preset")
def api_overlay_preset(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie"):
    return {"preset": overlay_preset_for(server_id, library_id, media_type)}


@router.get("/mediux-follow/title")
def api_title(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie",
              tmdb_id: Optional[int] = None, tvdb_id: Optional[int] = None):
    """Everything the title window needs besides the images: follow rows,
    the title's copies, and which servers can take each piece."""
    if not library_id:
        raise HTTPException(400, "library_id is required")
    t = _Title(server_id=server_id, library_id=library_id, media_type=media_type, tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    gid, key = _key(t)
    info = mf.title_targets(server_id, library_id, media_type, tmdb_id, tvdb_id)
    # Title card rows (one per episode) have their own section and endpoint.
    rows = [r for r in mf.list_for_item(gid, media_type, key) if r["piece"] != mf.TITLE_CARD]
    try:
        from .. import mediux_boxset
        boxsets = mediux_boxset.boxsets_for_sets(
            gid, media_type, [r["set_id"] for r in rows if r.get("status") == "following"])
    except Exception as e:  # the note is optional
        logger.debug("[MEDIUX_BOXSET] Title note: %s", e)
        boxsets = []
    # Same copy the import reads it from (mediux_follow: copies[0]).
    c0 = (info["copies"] or [{}])[0]
    try:
        overlay_preset = overlay_preset_for(c0.get("server_id") or server_id, str(c0.get("library_id") or library_id), media_type)
    except Exception as e:
        logger.debug("[MEDIUX] Overlay preset lookup: %s", e)
        overlay_preset = None
    return {"pieces": rows, "boxsets": boxsets, "overlay_preset": overlay_preset, "copies": info["copies"],
            "can_take": info["can_take"], "reasons": info["reasons"],
            "waiting": mf.wanted_for_item(gid, media_type, key)}


@router.get("/mediux-follow/sets")
def api_sets(media_type: str = "movie", tmdb_id: int = 0, retry: bool = False):
    """A title's MediUX sets, lean: what each set has, with thumbs.
    When MediUX can't be read now (v1.9.63) this says so ("unavailable"),
    with the last sets read if there are any ("stale"), instead of an empty
    list that reads as "no sets". `retry` (the window's Try again) asks again
    now instead of waiting out the few minutes after a failed read; MediUX's
    own "slow down" and the pause after many failures still apply."""
    from .. import mediux_client
    if media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    if not mediux_client.is_enabled() or not tmdb_id:
        return {"enabled": mediux_client.is_enabled(), "sets": []}
    kind = "show" if media_type == "tv" else "movie"
    fetch = mediux_client.get_show_sets if media_type == "tv" else mediux_client.get_movie_sets
    unavailable = stale = False
    got = mediux_client.fetch_sets_now(kind, int(tmdb_id)) if retry else None
    if not got:
        got = fetch(int(tmdb_id))
    # An empty answer with nothing freshly cached: MediUX wasn't read (a
    # successful read is cached, even when the title has no sets).
    if not got and mediux_client._read_cache(kind, int(tmdb_id)) is None:
        unavailable = True
        got = mediux_client._read_cache(kind, int(tmdb_id), any_age=True)
        stale = bool(got)
    out = []
    for s in got or []:
        pieces = {p: {"thumb": (s.get(p) or {}).get("thumb") or (s.get(p) or {}).get("url"),
                      "image_id": (s.get(p) or {}).get("image_id")}
                  for p in mf.PIECES if s.get(p)}
        out.append({"set_id": str(s.get("set_id")), "title": s.get("title") or "", "creator": s.get("creator") or "",
                    "popularity": s.get("popularity") or 0, "pieces": pieces,
                    "seasons": len(s.get("season_posters") or {}),
                    # The set's season posters, for the title window's preview (v1.9.22).
                    "season_posters": [{"season": int(n), "thumb": (e or {}).get("thumb") or (e or {}).get("url")}
                                       for n, e in sorted((s.get("season_posters") or {}).items(),
                                                          key=lambda kv: int(kv[0]))
                                       if (e or {}).get("thumb") or (e or {}).get("url")],
                    # Episode title cards (v1.9.24): how many, by season.
                    "title_cards": {str(n): len(eps or {}) for n, eps in
                                    sorted((s.get("title_cards") or {}).items(), key=lambda kv: int(kv[0]))
                                    if eps},
                    "title_card_cover": _first_card_thumb(s)})
    return {"enabled": True, "sets": out, "unavailable": unavailable, "stale": stale}


def _first_card_thumb(s: dict) -> Optional[str]:
    """The set's first title card, as a cover for a set that has only title cards."""
    for n in sorted((s.get("title_cards") or {}), key=int):
        eps = s["title_cards"][n] or {}
        for e in sorted(eps, key=int):
            return (eps[e] or {}).get("thumb")
    return None


@router.get("/mediux-follow/title-cards")
def api_set_title_cards(tmdb_id: int, set_id: str):
    """A show set's episode title cards, by season (from the cached set list)."""
    from .. import mediux_client
    if not mediux_client.is_enabled():
        return {"seasons": []}
    s = next((x for x in mediux_client.get_show_sets(int(tmdb_id)) or [] if str(x.get("set_id")) == str(set_id)), None)
    if not s:
        raise HTTPException(404, "Set not found on MediUX for this show")
    seasons = []
    for n, eps in sorted((s.get("title_cards") or {}).items(), key=lambda kv: int(kv[0])):
        seasons.append({"season": int(n), "episodes": [
            {"episode": int(e), "thumb": c.get("thumb"), "image_id": c.get("image_id")}
            for e, c in sorted((eps or {}).items(), key=lambda kv: int(kv[0]))]})
    return {"set_id": str(set_id), "creator": s.get("creator") or "", "seasons": seasons}


@router.post("/mediux-follow/import")
def api_import(req: ImportRequest):
    _key(req)
    bad = [p for p in req.pieces if p not in mf.ALL_PIECES]
    if bad or not req.pieces:
        raise HTTPException(400, f"pieces must be some of {', '.join(mf.ALL_PIECES)}")
    if not req.tmdb_id:
        raise HTTPException(400, "MediUX sets are found by TMDb id; this title has none")
    choice = _overlay_choice(req.overlay_template_id, req.overlay_preset_id) if req.with_overlays else None
    out = mf.import_set(req.server_id, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id,
                        req.set_id, req.pieces, req.with_overlays,
                        **({"wait_missing": True} if req.wait_missing else {}),
                        **({"overlay_preset": choice} if choice else {}))
    if out.get("sent") or out.get("waiting"):
        # pr-116 edits: a set picked here isn't switched to a better-ranked
        # creator unless Settings says hand picks may be (mediux_upgrade).
        from .. import mediux_upgrade
        mediux_upgrade.mark_picked(req.server_id, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id,
                                   by_hand=True)
    return out


class BatchTitle(BaseModel):
    tmdb_id: Optional[int] = None
    tvdb_id: Optional[int] = None
    title: str = ""
    set_id: Optional[str] = None
    creator: str = ""


class BatchRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    titles: List[BatchTitle]
    pieces: List[str]
    creator: str = ""
    with_overlays: bool = False
    overlay_template_id: Optional[str] = None
    overlay_preset_id: Optional[str] = None
    # v1.9.20: "creator" (default, as before), "ranking" (Settings → Sources
    # creator order) or "popular"; and whether to leave followed titles alone.
    source: str = "creator"
    fallback_popular: bool = True
    skip_following: bool = False
    # Title cards (pr-116 edits): a title card preset whose overlays go on the
    # creator's cards; "" = none; None = each show's own choice.
    card_overlay_preset_id: Optional[str] = Field(None, max_length=256)
    # Fill gaps with (pr-116 edits): what each ticked piece's gaps get when the
    # set lacks them: {"poster": "server"|"library"|"preset:<t>:<p>",
    # "backdrop": "server"|"library"|"tmdb", "title_card": "server"|
    # "library"|"preset:<id>"}. None: as before (no fill, no waiting).
    fill_gaps: Optional[Dict[str, str]] = None
    # Which titles get the fill (pr-116 edits, two tick boxes, both may be on):
    # gaps in a set that was found, and titles no set fits yet (filled and
    # watched until a set turns up, mediux_noset).
    fill_found: bool = True
    fill_no_set: bool = False
    # Replace pieces that follow a creator not in the ranking (pr-116 edits):
    # they get the fill and wait for a ranked creator. Ranking source only.
    replace_unranked: bool = False
    # Start over with these choices (pr-116 edits): ignore what was sent
    # before (other sets' follows, earlier fillers and Simposter title cards)
    # and apply this run's choices; title cards picked by hand stay. Needs a
    # fill; skip_following and replace_unranked are then ignored.
    reset: bool = False
    # pr-116 edits: titles whose poster plan is MediUX (auto pick) are left
    # alone unless this is on (auto pick already sends each piece from the
    # best-ranked creator and upgrades it).
    include_auto_pick: bool = False
    # pr-116 edits, Your creator order: pieces the picked set lacks come from
    # your other ranked creators' sets first; only what none has gets a fill.
    fill_others: bool = False


def _check_fill_gaps(fill: Optional[Dict[str, str]]) -> None:
    from .. import database as db, design_preset, mediux_gaps
    from ..title_cards import TITLECARD_TEMPLATE
    if fill is None:
        return
    for piece, v in fill.items():
        if not mediux_gaps.valid_choice(piece, v):
            raise HTTPException(400, f"Fill gaps: {piece} can't take {v!r}")
        if piece == "poster" and v.startswith("preset:"):
            _p, t, p = v.split(":", 2)
            if not design_preset._exists(t, p):
                raise HTTPException(400, "Fill gaps: that poster preset no longer exists")
        if piece == "title_card" and v.startswith("preset:"):
            if not db.get_preset(TITLECARD_TEMPLATE, v[7:]):
                raise HTTPException(400, "Fill gaps: that title card preset no longer exists")


TITLE_CARD_PIECE = "title_card"
_batch_lock = threading.Lock()
_batch_state: dict = {"running": False, "done": 0, "total": 0, "results": [], "summary": None}


@router.post("/mediux-follow/batch")
def api_batch(req: BatchRequest):
    """Batch Edit: apply a creator's set (or the most popular set) to many
    titles in the background. Poll GET /mediux-follow/batch."""
    if req.media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    bad = [p for p in req.pieces if p not in mf.ALL_PIECES]
    if bad or not req.pieces:
        raise HTTPException(400, f"pieces must be some of {', '.join(mf.ALL_PIECES)}")
    if not req.titles:
        raise HTTPException(400, "No titles picked")
    if not mediux_client.is_enabled():
        raise HTTPException(400, "MediUX is off. Switch it on in Settings")
    if req.source not in ("creator", "ranking", "popular"):
        raise HTTPException(400, "source must be creator, ranking or popular")
    if req.fill_others and req.source != "ranking":
        raise HTTPException(400, "Filling from your other creators needs Your creator order")
    if req.with_overlays:
        _overlay_choice(req.overlay_template_id, req.overlay_preset_id)
    if req.card_overlay_preset_id:
        from .. import title_card_overlays as tco
        if not tco.preset_lists(req.card_overlay_preset_id)[0]:
            raise HTTPException(400, "That title card preset has no overlays. Pick some in Presets first.")
    _check_fill_gaps(req.fill_gaps)
    if req.fill_no_set and req.fill_gaps is None:
        raise HTTPException(400, "Fill titles with no set needs the Fill gaps choices")
    if req.reset and (req.fill_gaps is None or not (req.fill_found or req.fill_no_set)):
        raise HTTPException(400, "Start over needs one of the fills ticked")
    if req.replace_unranked and not req.reset:
        if req.source != "ranking":
            raise HTTPException(400, "Replacing pieces from creators not in your ranking needs Your creator order")
        if req.fill_gaps is None or not (req.fill_found or req.fill_no_set):
            raise HTTPException(400, "Replacing pieces from creators not in your ranking needs a fill")
        if req.fallback_popular:
            raise HTTPException(400, "Untick the most popular set fallback to replace pieces from creators "
                                     "not in your ranking")
    return _start_batch(req)


def _start_batch(req: "BatchRequest", on_done=None, label: str = ""):
    # Checked before taking the lock, so a bad preset can't leave it held.
    choice = _overlay_choice(req.overlay_template_id, req.overlay_preset_id) if req.with_overlays else None
    extra = {"overlay_preset": choice} if choice else {}
    src = getattr(req, "source", "creator")
    reset = bool(getattr(req, "reset", False) and getattr(req, "fill_gaps", None) is not None)
    skip = bool(getattr(req, "skip_following", False)) and not reset
    if src != "creator" or skip:
        extra.update(source=src, fallback_popular=getattr(req, "fallback_popular", True), skip_following=skip)
    if not getattr(req, "include_auto_pick", True):
        extra["include_auto_pick"] = False
    if getattr(req, "fill_others", False) and src == "ranking":
        extra.update(source=src, fallback_popular=getattr(req, "fallback_popular", True), skip_following=skip,
                     fill_others=True)
    if getattr(req, "card_overlay_preset_id", None) is not None and TITLE_CARD_PIECE in (req.pieces or []):
        extra["card_overlays"] = req.card_overlay_preset_id
    if getattr(req, "fill_gaps", None) is not None:
        # Batch Edit always waits for pieces the set lacks, so the creator's
        # piece replaces the filler when it's added.
        extra["wait_missing"] = True
        if getattr(req, "fill_found", True):
            extra["fill_gaps"] = dict(req.fill_gaps)
        if getattr(req, "fill_no_set", False):
            extra["fill_no_set"] = dict(req.fill_gaps)
        if reset:
            extra["reset"] = True
        elif getattr(req, "replace_unranked", False):
            extra["replace_unranked"] = True
    if not _batch_lock.acquire(blocking=False):
        raise HTTPException(409, "A batch is already running")
    n = len(req.titles)
    noun = ("show" if req.media_type == "tv" else "movie") + ("s" if n != 1 else "")
    _batch_state.update(running=True, done=0, total=n, results=[], summary=None, current="", step="",
                        index=0, noun=noun, sent=0, filled=0,
                        label=label or f"Importing MediUX sets for {n} {noun}")

    def prog(done, total, r):
        _batch_state["done"] = done
        _batch_state["results"].append(r)
        _batch_state["sent"] += len(r.get("sent") or [])
        _batch_state["filled"] += len(r.get("filled") or [])

    def on_step(i, title, text):
        # v1.9.133: which title and what it's doing, for the Activity panel.
        _batch_state.update(current=title, step=text, index=i)

    def _run():
        try:
            out = mf.apply_to_titles(req.server_id, req.library_id, req.media_type,
                                     [t.model_dump() if hasattr(t, "model_dump") else t.dict() for t in req.titles],
                                     req.pieces, req.creator, req.with_overlays, progress=prog, on_step=on_step,
                                     **extra)
            _batch_state["summary"] = {"applied": out["applied"], "skipped": out["skipped"],
                                       **({"no_set": out["no_set"]} if out.get("no_set") else {})}
            if on_done:
                on_done(out)
            mf.schedule_check()
        except Exception as e:
            logger.warning("[MEDIUX_FOLLOW] Batch failed: %s", e)
            _batch_state["summary"] = {"error": str(e)}
        finally:
            _batch_state.update(running=False, current="", step="")
            _batch_lock.release()
    threading.Thread(target=_run, daemon=True, name="mediux-follow-batch").start()
    return {"started": True, "total": len(req.titles)}


def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def batch_now_line(s: dict, position: bool = True) -> str:
    """v1.9.133: "Fallout (2 of 5): Sending 24 title card(s) · 6 pieces sent so far".
    The Activity panel shows its own count, so it asks for no position."""
    name = s.get("current") or ""
    if not name:
        return ""
    line = f"{name} ({int(s.get('index') or 0) + 1} of {s.get('total') or 0})" if position else name
    if s.get("step"):
        line += f": {s['step']}"
    if s.get("sent"):
        line += f" · {_plural(int(s['sent']), 'piece')} sent so far"
    return line


def batch_finish_line(s: dict) -> str:
    """v1.9.133: what a finished batch did, in one line."""
    summary = s.get("summary") or {}
    if s.get("running") or not summary or summary.get("error"):
        return ""
    noun = (s.get("noun") or "titles").rstrip("s")
    results = s.get("results") or []
    got = int(summary.get("applied") or 0)
    waiting = int(summary.get("no_set") or 0)
    skipped = int(summary.get("skipped") or 0)
    errors = sum(1 for r in results if r.get("status") == "error" or r.get("errors"))
    parts = [f"{_plural(got, noun)} got a set"]
    if waiting:
        parts.append(f"{waiting} filled while waiting for a set")
    if skipped:
        parts.append(f"{skipped} skipped")
    line = "Done: " + ", ".join(parts)
    pieces = []
    if s.get("sent"):
        pieces.append(f"{_plural(int(s['sent']), 'piece')} sent")
    if s.get("filled"):
        pieces.append(f"{int(s['filled'])} filled with a preset")
    if pieces:
        line += " · " + ", ".join(pieces)
    if errors:
        line += f" · {_plural(errors, 'title')} had errors"
    return line


@router.get("/mediux-follow/batch")
def api_batch_status():
    s = dict(_batch_state)
    s["now_line"] = batch_now_line(s) if s.get("running") else ""
    s["finish_line"] = batch_finish_line(s)
    return s


@router.post("/mediux-follow/drop")
def api_drop(req: DropRequest):
    gid, key = _key(req)
    if req.piece not in mf.ALL_PIECES:
        raise HTTPException(400, f"piece must be one of {', '.join(mf.ALL_PIECES)}")
    n = mf.drop(gid, req.media_type, key, req.piece, req.season_index, reason="Stopped by you")
    mf.schedule_check()
    return {"dropped": n}


class RefollowRequest(_Title):
    piece: str = "poster"
    season_index: int = -1


@router.post("/mediux-follow/refollow")
def api_refollow(req: RefollowRequest):
    """Follow one stopped piece again (a season poster, the poster, logo, ...):
    sends that piece from the set it followed before (v1.9.120)."""
    _key(req)
    if req.piece not in mf.PIECES:
        raise HTTPException(400, f"piece must be one of {', '.join(mf.PIECES)}")
    if not req.tmdb_id:
        raise HTTPException(400, "MediUX sets are found by TMDb id; this title has none")
    res = mf.refollow(req.server_id, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id,
                      req.piece, req.season_index)
    if res["status"] != "ok":
        raise HTTPException(400, "; ".join(res["errors"][:3]) or "Nothing was sent")
    return res


@router.post("/mediux-follow/check")
def api_check(full: bool = False):
    """Start a follow check now, in the background. started is False, with a
    reason ("off" or "running"), when MediUX is switched off or a check is
    already running."""
    if not mediux_client.is_enabled():
        return {"started": False, "reason": "off"}
    if mf._run_lock.locked() or not _check_lock.acquire(blocking=False):
        return {"started": False, "reason": "running"}

    def _run():
        try:
            mf.run_check(full=full)
        except Exception as e:
            logger.warning("[MEDIUX_FOLLOW] Manual check failed: %s", e)
        finally:
            _check_lock.release()
    threading.Thread(target=_run, daemon=True, name="mediux-follow-check").start()
    return {"started": True}


# --- Boxsets (Simposter v2 Phase 3) ------------------------------------------

def _boxset_or_error(boxset_id: str, force: bool = False):
    from .. import mediux_boxset
    if not mediux_client.is_enabled():
        raise HTTPException(400, "MediUX is off. Switch it on in Settings → Sources")
    try:
        bid = int(str(boxset_id))
    except ValueError:
        raise HTTPException(400, "Boxset id must be a number")
    try:
        b = mediux_boxset.get_boxset(bid, force=force)
    except mediux_client._Failed as e:
        raise HTTPException(503, f"MediUX: {e}")
    if not b:
        raise HTTPException(404, "MediUX has no boxset with that id")
    return b


@router.get("/mediux-follow/collection")
def api_title_collection(tmdb_id: int):
    """The TMDb collection a movie belongs to (MediUX uses the same id), so the
    title window can link it and list the boxsets its sets belong to. From
    TMDb's cached movie details: no MediUX request. {collection: null} for a
    movie in no collection, or when TMDb can't be read."""
    import re
    from .. import tmdb_render
    c: dict = {}
    try:
        c = (tmdb_render._tmdb_raw("movie", int(tmdb_id)) or {}).get("belongs_to_collection") or {}
    except Exception as e:
        logger.debug("[MEDIUX] TMDb collection lookup for %s failed: %s", tmdb_id, e)
        # TMDb unreadable: MediUX's own movie page names the collection too
        # (two GETs: the id lookup and the movie).
        if mediux_client.is_enabled():
            try:
                mid = mediux_client._lookup("movies", int(tmdb_id))
                if mid is not None:
                    m = (mediux_client._json("/movies/%d" % mid) or {}).get("collection") or {}
                    c = {"id": m.get("id"), "name": m.get("title") or m.get("name")}
            except Exception as e2:
                logger.debug("[MEDIUX] MediUX collection lookup for %s failed: %s", tmdb_id, e2)
    if not c.get("id"):
        return {"collection": None}
    name = str(c.get("name") or "")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    cid = int(c["id"])
    return {"collection": {"tmdb_id": cid, "title": name,
                           "url": f"https://mediux.io/collections/{cid}" + (f"-{slug}" if slug else "")}}


@router.get("/mediux-boxsets/find")
def api_boxset_find(link: str):
    """From a pasted MediUX link: a boxset, or a collection's sets with the
    boxset each belongs to."""
    from .. import mediux_boxset
    target = mediux_boxset.parse_link(link)
    if not target:
        raise HTTPException(400, "Paste a MediUX boxset or collection link, for example mediux.io/boxsets/1199")
    if target["kind"] == "boxset":
        b = _boxset_or_error(str(target["id"]))
        return {"kind": "boxset", "boxset": {k: b[k] for k in ("id", "title", "creator", "description", "poster", "counts")}}
    if not mediux_client.is_enabled():
        raise HTTPException(400, "MediUX is off. Switch it on in Settings → Sources")
    try:
        c = mediux_boxset.collection_sets(target["id"])
    except mediux_client._Failed as e:
        raise HTTPException(503, f"MediUX: {e}")
    if not c:
        raise HTTPException(404, "MediUX has no collection with that id")
    return {"kind": "collection", **c}


@router.get("/mediux-boxsets")
def api_boxsets_applied(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie"):
    from .. import mediux_boxset
    if media_type not in ("movie", "tv") or not library_id:
        raise HTTPException(400, "library_id and media_type (movie or tv) are needed")
    gid, _m = custom_posters.group_members(server_id, str(library_id), media_type)
    return {"boxsets": mediux_boxset.applied(gid, media_type)}


class BoxsetScanRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    force: bool = False


@router.post("/mediux-boxsets/scan")
def api_boxset_scan(req: BoxsetScanRequest):
    """Look up, on MediUX, the boxsets this library's titles are in (background)."""
    from .. import mediux_boxset
    if req.media_type not in ("movie", "tv") or not req.library_id:
        raise HTTPException(400, "library_id and media_type (movie or tv) are needed")
    if not mediux_client.is_enabled():
        raise HTTPException(400, "MediUX is off. Switch it on in Settings → Sources")
    if not mediux_boxset.start_scan(req.server_id, req.library_id, req.media_type, req.force):
        raise HTTPException(409, "A boxset scan is already running")
    return {"started": True}


@router.get("/mediux-boxsets/scan")
def api_boxset_scan_status():
    from .. import mediux_boxset
    return mediux_boxset.scan_status()


class BoxsetAutoScanRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    enabled: bool


@router.post("/mediux-boxsets/auto-scan")
def api_boxset_auto_scan(req: BoxsetAutoScanRequest):
    """Switch the weekly boxset rescan on or off for a library."""
    from .. import mediux_boxset
    if req.media_type not in ("movie", "tv") or not req.library_id:
        raise HTTPException(400, "library_id and media_type (movie or tv) are needed")
    mediux_boxset.set_auto_scan(req.server_id, req.library_id, req.media_type, req.enabled)
    return {"auto_scan": req.enabled}


@router.get("/mediux-boxsets/available")
def api_boxsets_available(server_id: str = "plex-1", library_id: str = "", media_type: str = "movie"):
    """Boxsets this library's titles are in, from past scans."""
    from .. import mediux_boxset
    if media_type not in ("movie", "tv") or not library_id:
        raise HTTPException(400, "library_id and media_type (movie or tv) are needed")
    return mediux_boxset.available(server_id, library_id, media_type)


@router.get("/mediux-boxsets/{boxset_id}")
def api_boxset(boxset_id: str, server_id: str = "plex-1", library_id: str = "", media_type: str = "movie",
               refresh: bool = False):
    """A boxset with each of its titles of this library's kind and their status."""
    from .. import mediux_boxset
    if media_type not in ("movie", "tv") or not library_id:
        raise HTTPException(400, "library_id and media_type (movie or tv) are needed")
    b = _boxset_or_error(boxset_id, force=refresh)
    gid, _m = custom_posters.group_members(server_id, str(library_id), media_type)
    st = mediux_boxset.status_for(server_id, library_id, media_type, b)
    applied = next((x for x in mediux_boxset.applied(gid, media_type) if x["id"] == b["id"]), None)
    return {"boxset": {k: b[k] for k in ("id", "title", "creator", "description", "poster", "counts")},
            "applied": applied, "collections": mediux_boxset.collections_status(server_id, library_id, media_type, b),
            **st}


class BoxsetApplyRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    pieces: List[str]
    with_overlays: bool = False
    only_tmdb_ids: Optional[List[int]] = None
    overlay_template_id: Optional[str] = None
    overlay_preset_id: Optional[str] = None
    collection_posters: bool = False
    # v1.9.41: also apply to the boxset's titles that reach the library later
    follow_boxset: bool = False


@router.post("/mediux-boxsets/{boxset_id}/apply")
def api_boxset_apply(boxset_id: str, req: BoxsetApplyRequest):
    """Import each of the boxset's titles in this library from its set, and
    follow them. Runs as the background batch (poll GET /mediux-follow/batch)."""
    from .. import mediux_boxset
    if req.media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    bad = [p for p in req.pieces if p not in mf.ALL_PIECES]
    if bad or not req.pieces:
        raise HTTPException(400, f"pieces must be some of {', '.join(mf.ALL_PIECES)}")
    if req.with_overlays:
        _overlay_choice(req.overlay_template_id, req.overlay_preset_id)
    b = _boxset_or_error(boxset_id)
    st = mediux_boxset.status_for(req.server_id, req.library_id, req.media_type, b)
    only = set(req.only_tmdb_ids or [])
    titles = [BatchTitle(tmdb_id=i["tmdb_id"], title=i["title"], set_id=i["set_id"])
              for i in st["items"] if i["in_library"] and (not only or i["tmdb_id"] in only)]
    if not titles:
        raise HTTPException(400, "None of this boxset's titles are in this library")
    gid, _m = custom_posters.group_members(req.server_id, str(req.library_id), req.media_type)
    batch = BatchRequest(server_id=req.server_id, library_id=req.library_id, media_type=req.media_type,
                         titles=titles, pieces=req.pieces, with_overlays=req.with_overlays,
                         overlay_template_id=req.overlay_template_id, overlay_preset_id=req.overlay_preset_id)
    def done(out):
        if out["applied"]:
            mediux_boxset.remember(gid, req.media_type, b, req.pieces, req.with_overlays,
                                   req.overlay_template_id if req.with_overlays else None,
                                   req.overlay_preset_id if req.with_overlays else None,
                                   follow_new=req.follow_boxset, server_id=req.server_id,
                                   library_id=str(req.library_id),
                                   seen_tmdb_ids=[i["tmdb_id"] for i in st["items"] if i["in_library"]])
            if req.follow_boxset:
                mf.schedule_check()
        if req.collection_posters:
            _batch_state["summary"] = {**(_batch_state.get("summary") or {}),
                                       "collections": mediux_boxset.send_collection_posters(
                                           req.server_id, req.library_id, req.media_type, b)}
    return _start_batch(batch, on_done=done, label=f"Boxset: {b.get('title') or boxset_id}")


class BoxsetFollowRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    enabled: bool


@router.post("/mediux-boxsets/{boxset_id}/follow")
def api_boxset_follow(boxset_id: str, req: BoxsetFollowRequest):
    """Follow boxset on or off for an applied boxset: its titles that reach
    the library later get it too. Turning it on doesn't touch titles already
    in the library."""
    from .. import mediux_boxset
    if req.media_type not in ("movie", "tv"):
        raise HTTPException(400, "media_type must be movie or tv")
    b = _boxset_or_error(boxset_id)
    gid, _m = custom_posters.group_members(req.server_id, str(req.library_id), req.media_type)
    if not mediux_boxset.set_follow_new(gid, req.media_type, b, req.enabled, req.server_id, str(req.library_id)):
        raise HTTPException(400, "Apply this boxset first")
    mf.schedule_check()
    return {"follow_new": req.enabled}


class BoxsetLibraryRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"


@router.post("/mediux-boxsets/{boxset_id}/collection-posters")
def api_boxset_collection_posters(boxset_id: str, req: BoxsetLibraryRequest):
    """Send the boxset's collection posters to the matching collections in this
    library group, without touching its titles."""
    from .. import mediux_boxset
    if req.media_type != "movie":
        raise HTTPException(400, "Collection posters are for movie libraries")
    b = _boxset_or_error(boxset_id)
    return mediux_boxset.send_collection_posters(req.server_id, req.library_id, req.media_type, b)


@router.get("/mediux-boxset-collections")
def api_boxset_collection_choices(server_id: str, library_id: str, media_type: str = "movie"):
    """Collections in this library group, for linking a boxset's collection by hand."""
    from .. import mediux_boxset
    return {"collections": mediux_boxset.collection_choices(server_id, library_id, media_type)}


class CollectionLinkRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"
    tmdb_collection_id: int
    target_server_id: Optional[str] = None  # none: remove the link
    target_rating_key: Optional[str] = None


@router.post("/mediux-boxset-collections/link")
def api_boxset_collection_link(req: CollectionLinkRequest):
    """Link a boxset's collection to a collection on your servers (or unlink)."""
    from .. import mediux_boxset
    if req.media_type != "movie":
        raise HTTPException(400, "Collection posters are for movie libraries")
    if req.target_server_id and req.target_rating_key:
        known = {(c["server_id"], c["rating_key"]) for c in
                 mediux_boxset.collection_choices(req.server_id, req.library_id, req.media_type)}
        rows_ok = (req.target_server_id, str(req.target_rating_key)) in known
        if not rows_ok:
            # Any server copy of a listed collection is fine too.
            from .. import custom_posters, database
            _g, members = custom_posters.group_members(req.server_id, req.library_id, req.media_type)
            rows_ok = any(r["server_id"] == req.target_server_id and str(r["rating_key"]) == str(req.target_rating_key)
                          for r in database.get_cached_collections_multi(members, merge_items=False))
        if not rows_ok:
            raise HTTPException(400, "That collection isn't in this library group. Scan the library first.")
    mediux_boxset.set_collection_link(req.server_id, req.library_id, req.media_type, req.tmdb_collection_id,
                                      req.target_server_id, req.target_rating_key)
    return {"ok": True}


class BoxsetStopRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    media_type: str = "movie"


@router.post("/mediux-boxsets/{boxset_id}/stop")
def api_boxset_stop(boxset_id: str, req: BoxsetStopRequest):
    """Stop following the boxset's sets in this library group. The art stays."""
    from .. import mediux_boxset
    b = _boxset_or_error(boxset_id)
    n = mediux_boxset.stop_following(req.server_id, req.library_id, req.media_type, b)
    mf.schedule_check()
    return {"dropped": n}


# --- Episode title cards (v1.9.24) ------------------------------------------

@router.get("/title-cards/server")
def api_title_cards_server(server_id: str = "plex-1", library_id: str = "", tmdb_id: Optional[int] = None,
                           tvdb_id: Optional[int] = None):
    """A show's episodes on the library group's servers, by season, with the
    MediUX title card each one follows."""
    from .. import title_cards
    if not library_id or not (tmdb_id or tvdb_id):
        raise HTTPException(400, "library_id and tmdb_id are needed")
    out = title_cards.server_cards(server_id, library_id, tmdb_id, tvdb_id)
    t = _Title(server_id=server_id, library_id=library_id, media_type="tv", tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    gid, key = _key(t)
    follows = {}
    for r in mf.list_for_item(gid, "tv", key):
        if r["piece"] == mf.TITLE_CARD:
            sn, en = title_cards.split_index(r["season_index"])
            follows[f"{sn}:{en}"] = {"status": r["status"], "set_id": r["set_id"], "creator": r["creator"],
                                     "reason": r.get("status_reason")}
    out["follows"] = follows
    upgrade_from = title_cards.pending_set_upgrade(gid, tmdb_id, follows)
    out["upgrade_from"] = upgrade_from
    for season in out.get("seasons") or []:
        for ep in season["episodes"]:
            ep["source"] = title_cards.card_source(ep, follows.get(f"{season['season']}:{ep['episode']}"),
                                                   set_pending=bool(upgrade_from))
    return out


@router.get("/title-cards/thumb")
def api_title_card_thumb(server_id: str, item_id: str, v: Optional[str] = None):
    """The episode's title card on the server now, as a small JPEG (404 if none)."""
    from fastapi import Response
    from .. import title_cards
    data = title_cards.current_thumb(server_id, item_id)
    if not data:
        raise HTTPException(404, "No title card")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


class TitleCardImportRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    tmdb_id: int
    tvdb_id: Optional[int] = None
    set_id: str
    episodes: Optional[List[List[int]]] = None  # [[season, episode], ...]; None = all of the set's
    # pr-116 edits: a title card preset whose overlays go on these MediUX
    # cards ("" = none); None = the show's choice (its rule or library).
    card_overlay_preset_id: Optional[str] = Field(None, max_length=256)


@router.post("/title-cards/import")
def api_title_cards_import(req: TitleCardImportRequest):
    """Send a set's title cards to the show's episodes and follow them (background)."""
    from .. import title_cards
    if not mediux_client.is_enabled():
        raise HTTPException(400, "MediUX is off. Switch it on in Settings → Sources")
    only = None
    if req.episodes is not None:
        try:
            only = {(int(p[0]), int(p[1])) for p in req.episodes}
        except (TypeError, ValueError, IndexError):
            raise HTTPException(400, "episodes must be [season, episode] pairs")
        if not only:
            raise HTTPException(400, "No episodes picked")
    card_overlays = req.card_overlay_preset_id
    if card_overlays:
        from .. import title_card_overlays as tco
        if not tco.preset_lists(card_overlays)[0]:
            raise HTTPException(400, "That title card preset has no overlays. Pick some in Presets first.")
    # One import runs at a time; the rest wait their turn (v1.9.63).
    place = title_cards.start_import(req.server_id, req.library_id, req.tmdb_id, req.tvdb_id, req.set_id, only,
                                     card_overlays=card_overlays)
    return {"started": True, "queued": place}


class TitleCardRefreshRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    tmdb_id: int
    tvdb_id: Optional[int] = None
    season: int = Field(..., ge=0)
    episode: int = Field(..., ge=0)


@router.post("/title-cards/refresh")
def api_title_card_refresh(req: TitleCardRefreshRequest):
    """The refresh button on one title card: the newest card where Simposter
    can bring one in, else the server's card read again (pr-116 edits)."""
    from .. import title_cards
    return title_cards.refresh_one(req.server_id, req.library_id, req.tmdb_id, req.tvdb_id, req.season, req.episode)


@router.get("/title-cards/import")
def api_title_cards_import_status():
    from .. import title_cards
    return title_cards.job_status()


# --- Batch Edit's Title cards mode (pr-116 edits) -----------------------------------

class TitleCardBatchShow(BaseModel):
    tmdb_id: Optional[int] = None
    tvdb_id: Optional[int] = None
    title: str = Field("", max_length=512)


class TitleCardBatchRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str = Field(..., min_length=1)
    shows: List[TitleCardBatchShow] = Field(..., max_length=5000)
    action: str  # design | overlays
    preset_id: Optional[str] = Field(None, max_length=256)
    skip_followed: bool = True


_card_batch_lock = threading.Lock()
_card_batch: dict = {"running": False, "total": 0, "counts": None, "error": None, "label": ""}


@router.get("/title-cards/batch-presets")
def api_title_card_batch_presets():
    """Title card presets for Batch Edit, with whether each has overlays."""
    from .. import database as db, title_card_overlays as tco
    block = (db.get_all_presets() or {}).get(tco.CARD_TEMPLATE) or {}
    out = []
    for p in block.get("presets") or []:
        pid = str(p.get("id") or "")
        if pid:
            out.append({"id": pid, "name": str(p.get("name") or pid), "overlays": bool(tco.preset_lists(pid)[0])})
    return {"presets": out}


@router.post("/title-cards/batch")
def api_title_card_batch(req: TitleCardBatchRequest):
    """Batch Edit's Title cards mode for many shows at once.

    design: make every episode's card with a title card preset (its overlays
    included) and send it, one show at a time in the title card queue (status
    at GET /title-cards/import). skip_followed leaves cards that follow a
    MediUX set alone; unticked, those cards are replaced and stop following.
    overlays: check and draw title card overlays on the server's own cards,
    with each show's own choice (its rule or library), in the background
    (status at GET /title-cards/batch)."""
    from .. import title_cards, database as db, title_card_overlays as tco
    shows = [s for s in req.shows if s.tmdb_id]
    skipped = [{"title": s.title or "", "reason": "No TMDb id"} for s in req.shows if not s.tmdb_id]
    if not shows:
        raise HTTPException(400, "None of the picked shows has a TMDb id")
    if req.action == "design":
        if not req.preset_id or not db.get_preset("titlecard", req.preset_id):
            raise HTTPException(404, "Title card preset not found")
        places = [title_cards.start_design(req.server_id, req.library_id, int(s.tmdb_id), s.tvdb_id, req.preset_id,
                                           None, skip_followed=req.skip_followed, source="batch")
                  for s in shows]
        return {"started": True, "queued": len(places), "skipped": skipped}
    if req.action == "overlays":
        if not tco.any_configured():
            raise HTTPException(400, "No library has title card overlays yet. Pick them in Settings, Libraries, "
                                     "Artwork, Title cards (Keep the server's, Overlays from), or in a rule.")
        if not _card_batch_lock.acquire(blocking=False):
            raise HTTPException(409, "A title card overlay check is already running")
        ids = {int(s.tmdb_id) for s in shows}
        _card_batch.update(running=True, total=len(ids), counts=None, error=None,
                           label=f"Title card overlays ({len(ids)} show{'s' if len(ids) != 1 else ''})")

        def _run():
            try:
                _card_batch["counts"] = tco.run_for_shows(ids)
            except Exception as e:
                logger.warning("[TITLE_CARDS] Batch overlay check failed: %s", e)
                _card_batch["error"] = str(e)
            finally:
                _card_batch["running"] = False
                _card_batch_lock.release()
        threading.Thread(target=_run, daemon=True, name="title-card-batch-overlays").start()
        return {"started": True, "total": len(ids), "skipped": skipped}
    raise HTTPException(400, "action must be design or overlays")


class TitleCardBatchPreviewRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str = Field(..., min_length=1)
    tmdb_id: int
    tvdb_id: Optional[int] = None
    preset_id: str = Field(..., min_length=1, max_length=256)


@router.post("/title-cards/batch-preview")
def api_title_card_batch_preview(req: TitleCardBatchPreviewRequest):
    """Batch Edit's Title cards preview (v1.9.136): one show's first episode
    card made with the preset, as the batch would make it. Sends nothing."""
    import base64
    from .. import title_cards
    try:
        out = title_cards.preview_card(req.server_id, req.library_id, req.tmdb_id, req.tvdb_id, req.preset_id)
    except Exception as e:
        logger.warning("[TITLE_CARDS] Batch preview for %s failed: %s", req.tmdb_id, e)
        return {"error": "The preview failed"}
    if out.get("error"):
        return {"error": out["error"]}
    return {"image_base64": base64.b64encode(out["image"]).decode(), "label": out["label"]}


@router.get("/title-cards/batch")
def api_title_card_batch_status():
    return dict(_card_batch)


# --- MediUX first (v1.9.33): the editor's preview and Apply now --------------------

class MediuxFirstPreview(_Title):
    rating_key: str
    season_index: Optional[int] = None
    mode: str = "mediux"


@router.post("/mediux-first/preview")
def api_mediux_first_preview(req: MediuxFirstPreview):
    """The poster MediUX first would send for this title or season, as an image.
    Nothing is sent. status: mediux | template | unavailable | error."""
    import base64
    from .. import mediux_first as mx
    if not req.tmdb_id:
        return {"status": "error", "reason": "This title has no TMDb id, so MediUX can't be searched."}
    res = mx.preview(req.server_id, req.rating_key, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id,
                     req.season_index, req.mode)
    data = res.pop("image_bytes", None)
    if data:
        res["image_data"] = "data:image/jpeg;base64," + base64.b64encode(data).decode()
    return res


class MediuxFirstOverlay(_Title):
    template_id: str = Field("uniformlogo", min_length=1, max_length=128)
    preset_id: str = Field(..., min_length=1, max_length=256)


@router.post("/mediux-first/overlay-preset")
def api_mediux_first_overlay_preset(req: MediuxFirstOverlay):
    """Use this preset's overlays on this title's MediUX posters (and send them again)."""
    from .. import mediux_first as mx
    from .. import overlay_only
    if not req.tmdb_id:
        raise HTTPException(400, "This title has no TMDb id")
    ids, _b = overlay_only._overlay_lists(req.template_id, req.preset_id, None, None)
    if not ids and not overlay_only._legacy_overlay(req.template_id, req.preset_id):
        raise HTTPException(400, "That preset has no overlays. Tick some and save the preset first.")
    if not mx.choose_overlay_preset(req.server_id, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id,
                                    req.template_id, req.preset_id):
        raise HTTPException(409, "This title isn't set to MediUX (auto pick) + overlays")
    return {"status": "queued"}


@router.post("/mediux-first/apply")
def api_mediux_first_apply(req: _Title):
    from .. import mediux_first as mx
    if not req.tmdb_id:
        raise HTTPException(400, "This title has no TMDb id")
    if not mx.apply_now(req.server_id, req.library_id, req.media_type, req.tmdb_id, req.tvdb_id):
        raise HTTPException(409, "This title isn't set to MediUX (auto pick)")
    return {"status": "queued"}


# --- Title cards made with a preset (v1.9.86) ----------------------------------

class TitleCardDesignRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    tmdb_id: int
    tvdb_id: Optional[int] = None
    preset_id: str = Field(..., min_length=1, max_length=256)
    episodes: Optional[List[List[int]]] = None  # [[season, episode], ...]; None = every episode on the servers


@router.post("/title-cards/design")
def api_title_cards_design(req: TitleCardDesignRequest):
    """Make the show's title cards with a title card preset and send them
    (background, in the same queue as imports; status at GET /title-cards/import)."""
    from .. import title_cards, database as db
    if not db.get_preset("titlecard", req.preset_id):
        raise HTTPException(404, "Title card preset not found")
    only = None
    if req.episodes is not None:
        try:
            only = {(int(p[0]), int(p[1])) for p in req.episodes}
        except (TypeError, ValueError, IndexError):
            raise HTTPException(400, "episodes must be [season, episode] pairs")
        if not only:
            raise HTTPException(400, "No episodes picked")
    place = title_cards.start_design(req.server_id, req.library_id, req.tmdb_id, req.tvdb_id, req.preset_id, only)
    return {"started": True, "queued": place}


class TitleCardSendOneRequest(BaseModel):
    server_id: str = "plex-1"
    library_id: str
    tmdb_id: int
    tvdb_id: Optional[int] = None
    season: int = Field(..., ge=0)
    episode: int = Field(..., ge=0)
    options: dict = Field(default_factory=dict)
    background_url: str = Field(..., min_length=1)
    logo_url: Optional[str] = None
    preset_id: str = ""
    episode_title: str = ""


@router.post("/title-cards/send-one")
def api_title_card_send_one(req: TitleCardSendOneRequest):
    """Send one title card made in the designer, with its current (unsaved)
    settings, to every server that has the episode (v1.9.88)."""
    from .. import title_cards
    from ..middleware.validation import validate_url, validate_options
    try:
        from ..rendering import is_own_image_path
        # v1.9.135: the server's own backdrop/logo (cached by Simposter) is read from disk.
        bg = req.background_url if is_own_image_path(req.background_url) else validate_url(req.background_url, allow_data_uri=True)
        logo = (req.logo_url if is_own_image_path(req.logo_url) else validate_url(req.logo_url, allow_data_uri=True)) if req.logo_url else None
        opts = validate_options(req.options or {})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))
    res = title_cards.send_one(req.server_id, req.library_id, req.tmdb_id, req.tvdb_id, req.season, req.episode,
                               opts, bg, logo, req.preset_id, req.episode_title)
    if not res["sent"]:
        raise HTTPException(400, "; ".join(res["errors"]) or "Nothing was sent")
    return res


@router.get("/title-cards/episodes")
def api_title_card_episodes(tmdb_id: int, season: int):
    """A season's episodes from TMDb (name and still), for the title card designer."""
    from ..tmdb_client import get_tv_season_episodes
    try:
        return {"episodes": get_tv_season_episodes(int(tmdb_id), int(season))}
    except Exception as e:
        raise HTTPException(502, f"TMDb: {e}")


@router.get("/title-cards/seasons")
def api_title_card_seasons(tmdb_id: int):
    """A show's seasons from TMDb, for the title card designer."""
    from ..tmdb_client import get_tv_seasons
    try:
        return {"seasons": [{"season": s["index"], "name": s["name"]} for s in get_tv_seasons(int(tmdb_id))]}
    except Exception as e:
        raise HTTPException(502, f"TMDb: {e}")
