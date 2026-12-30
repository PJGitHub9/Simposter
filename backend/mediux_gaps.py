"""Gaps left by a MediUX set in Batch Edit's Import from MediUX (pr-116 edits).

A set can lack a ticked piece, or part of one: the show poster, some season
posters, the backdrop, or some episodes' title cards. Batch Edit's "Fill gaps
with" picks, for each piece, what those gaps get:

- "server": keep the server's (as before),
- "library": what the title's rule or library sends while no MediUX creator
  has the piece (the MediUX fallback preset for posters, the season choice
  for seasons, the title card fallback preset for cards, TMDb or the
  server's for the backdrop),
- a preset: "preset:<template_id>:<preset_id>" for posters, a title card
  preset id for title cards; "tmdb" for the backdrop (the first textless one).
  Thumb art (v1.9.138, Jellyfin and Emby): "server", "library" (the rule's
  or library's thumb art: made with its thumb art preset, or the server's
  kept) or "preset:<thumb art preset id>".

Gaps that follow a set already (another creator's piece) are left alone,
unless `replace_unranked` is on: then a gap that follows a creator not in the
user's ranking (Settings → Artwork sources), say one a "most popular set" pick left
behind, stops following it and gets the fill like any other gap. Pieces
picked by hand in the title window are never replaced, and pieces you
stopped or replaced by hand (stopped_by_hand) keep what they have.
`reset` (Batch Edit's "Start over with these choices", pr-116 edits) goes
further: every gap that follows another set stops following it, and title
cards Simposter made or sent before (earlier fillers, earlier presets) are
made again with this run's choice. Title cards picked by hand stay.
A filler never creates a follow row, and the set stays followed, so the
creator's piece replaces it when added: season posters and the show poster by
mediux_follow.send_new_seasons() (made posters are marked in
set_fallbacks' mediux_fallbacks table), episode cards by title_cards'
pending-card check, and whole missing pieces by the wanted rows
(import_set(wait_missing=True)). Never raises.

New episodes and seasons (pr-116 edits): Batch Edit keeps each show's
poster and title card choice (the mediux_fill_choices table), and
fill_new(), run right after a Sonarr webhook or a scan, gives the same fill
to seasons and episodes that turn up later and the set lacks. A show with no
set yet is first checked for a set (mediux_noset.look). Choices of "server"
aren't kept, so the library's own fallbacks (set_fallbacks) apply as before.
"""
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

POSTER_CHOICES = ("server", "library")
# An automatic History source (mediux_follow.AUTOMATIC_SOURCES): a filler
# never stops a follow or counts as a change made by hand.
SOURCE = "mediux_follow"
BACKDROP_CHOICES = ("server", "library", "tmdb")


def valid_choice(piece: str, value: str) -> bool:
    """For the API: is `value` a choice `piece` takes?"""
    v = str(value or "")
    if piece == "poster":
        return v in POSTER_CHOICES or (v.startswith("preset:") and len(v.split(":", 2)) == 3 and all(v.split(":", 2)))
    if piece == "backdrop":
        return v in BACKDROP_CHOICES
    if piece in ("title_card", "thumb"):
        return v in POSTER_CHOICES or (v.startswith("preset:") and len(v) > 7)
    return False


def _labels(idxs: List[int]) -> str:
    """-1 and seasons as words: "show poster and season posters specials, 2"."""
    parts = ["show poster"] if any(i < 0 for i in idxs) else []
    seasons = sorted(i for i in idxs if i >= 0)
    if seasons:
        names = ", ".join("specials" if i == 0 else str(i) for i in seasons)
        parts.append(f"season poster{'s' if len(seasons) != 1 else ''} {names}")
    return " and ".join(parts)


def _preset_name(template_id: str, preset_id: str) -> str:
    try:
        from . import database as db
        p = db.get_preset(template_id, preset_id)
        return (p or {}).get("name") or preset_id
    except Exception:
        return preset_id


def _render(copy: Dict[str, Any], is_tv: bool, preset: Dict[str, str], idxs: List[int]) -> None:
    """The render Full mode makes with `preset`, for these pieces only, with
    no backdrop or title cards after it (the webhook path's inner step)."""
    from .api.webhooks import _process_webhook_poster_generation
    common = dict(rating_key=str(copy["rating_key"]), template_id=preset.get("template_id") or "uniformlogo",
                  preset_id=preset["preset_id"], auto_send=True, auto_labels=[], library_id=copy.get("library_id"),
                  is_tv=is_tv, server_id=copy["server_id"], source=SOURCE, mode_checked=True)
    if -1 in idxs:
        _process_webhook_poster_generation(include_seasons=False, affected_seasons=None, **common)
    seasons = sorted(i for i in idxs if i >= 0)
    if is_tv and seasons:
        _process_webhook_poster_generation(include_seasons=True, affected_seasons=seasons, include_series=False,
                                           seasons_done=True, **common)


REPLACED_REASON = "Replaced: creator not in your ranking"
# A follow a Batch Edit "Start over" replaced (not a change made by hand).
RESET_REASON = "Replaced: Batch Edit started over"
# Follows stopped by something done by hand to that one piece: Stop following
# in the title window or a boxset, art sent by hand, a title card made in
# Simposter (pr-116 edits). Batch Edit leaves these as they are unless it
# starts over.
HAND_REASONS = ("Stopped by you", "Changed by hand", "Replaced by a Simposter title card")
STOPPED_LINE = "kept (you stopped or replaced it by hand)"


def stopped_by_hand(r: Dict[str, Any]) -> bool:
    return r.get("status") == "dropped" and (r.get("status_reason") or "") in HAND_REASONS


def fill(server_id: str, library_id: str, media_type: str, tmdb_id: int, tvdb_id, s: Dict[str, Any],
         pieces: List[str], choices: Optional[Dict[str, str]], seasons: bool = True,
         wait: bool = True, replace_unranked: bool = False, new_only: bool = False,
         reset: bool = False) -> Dict[str, Any]:
    """Find the set's gaps for the ticked pieces and fill them as `choices`
    says (missing keys: keep the server's). Run after the set was imported.
    `new_only`: only gaps not filled or kept before (new seasons and
    episodes); the backdrop is left alone. `reset`: start over (see the
    module notes). Returns {filled: [...], kept: [...], replaced: [...],
    reset: [...], errors: [...]}, all plain text."""
    out: Dict[str, Any] = {"filled": [], "kept": [], "replaced": [], "reset": [], "errors": []}
    try:
        _fill(server_id, library_id, media_type, int(tmdb_id), tvdb_id, s, pieces, choices or {}, seasons,
              wait, out, replace_unranked, new_only and not reset, reset)
    except Exception as e:
        logger.warning("[MEDIUX_GAPS] tmdb %s: %s", tmdb_id, e)
        out["errors"].append(f"gaps: {e}")
    return out


def replaceable(rows: Dict[Tuple[str, int], Dict[str, Any]], set_id: Optional[str],
                rk: Optional[List[str]] = None) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """The following rows `replace_unranked` may replace: a named creator not
    in the ranking, not the set just imported, not picked by hand."""
    from . import mediux_follow as mf, mediux_ranking as mr
    rk = mr.ranking() if rk is None else rk
    return {k: r for k, r in rows.items()
            if (r.get("creator") or "").strip() and mr.rank_of(r.get("creator"), rk) >= mr.UNRANKED
            and (r.get("status_reason") or "") != mf.BY_HAND
            and not (set_id and str(r.get("set_id") or "") == str(set_id))}


def resettable(rows: Dict[Tuple[str, int], Dict[str, Any]], set_id: Optional[str]) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """The following rows a Batch Edit "Start over" replaces: any set but the
    one just imported, except title cards picked by hand."""
    from . import mediux_follow as mf
    return {k: r for k, r in rows.items()
            if (r.get("status_reason") or "") != mf.BY_HAND
            and not (set_id and str(r.get("set_id") or "") == str(set_id))}


def _release(gid, media_type, ikey, keys: List[Tuple[str, int]], replace, label: str, out,
             reset: bool = False) -> None:
    """Stop following these pieces (an unranked creator's, or any other set's
    on a start over) so they get the fill."""
    from . import mediux_follow as mf
    if not keys:
        return
    for piece, idx in keys:
        mf.drop(gid, media_type, ikey, piece, idx, reason=RESET_REASON if reset else REPLACED_REASON)
    who = sorted({replace[k].get("creator") or "a creator" for k in keys})
    if reset:
        out["reset"].append(f"{label}: stopped following {', '.join(who)}")
    else:
        out["replaced"].append(f"{label}: was {', '.join(who)}")


def _fill(server_id, library_id, media_type, tmdb_id, tvdb_id, s, pieces, choices, seasons, wait, out,
          replace_unranked=False, new_only=False, reset=False) -> None:
    from . import custom_posters, mediux_follow as mf, poster_mode, piece_plan
    is_tv = media_type == "tv"
    gid, copies = mf._copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
    if not copies:
        return
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    key = poster_mode.item_key(media_type, tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id))
    following = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(gid, media_type, ikey)
                 if r["status"] == "following"}
    if reset:
        replace = resettable(following, s.get("set_id"))
    else:
        replace = replaceable(following, s.get("set_id")) if replace_unranked else {}
    if replace:
        following = {k: r for k, r in following.items() if k not in replace}
    stopped: Set[Tuple[str, int]] = set()
    if not reset:
        stopped = {(r["piece"], int(r["season_index"])) for r in mf.list_for_item(gid, media_type, ikey)
                   if stopped_by_hand(r)}
    try:
        rule = piece_plan._rule_for_key(gid, media_type, key)
    except Exception:
        rule = None

    if "poster" in pieces:
        _posters(server_id, library_id, media_type, tmdb_id, s, choices.get("poster") or "server", seasons, wait,
                 gid, ikey, key, copies, following, rule, out, replace, new_only, reset, stopped)
    if ("backdrop" in pieces and not new_only and not s.get("backdrop") and ("backdrop", -1) not in following
            and ("backdrop", -1) in stopped):
        out["kept"].append(f"backdrop: {STOPPED_LINE}")
    elif "backdrop" in pieces and not new_only and not s.get("backdrop") and ("backdrop", -1) not in following:
        _release(gid, media_type, ikey, [k for k in [("backdrop", -1)] if k in replace], replace, "backdrop", out,
                 reset)
        _backdrop(server_id, library_id, is_tv, choices.get("backdrop") or "server", gid, key, copies, out)
    if ("thumb" in pieces and not new_only and not s.get("thumb") and ("thumb", -1) not in following
            and ("thumb", -1) in stopped):
        out["kept"].append(f"thumb art: {STOPPED_LINE}")
    elif "thumb" in pieces and not new_only and not s.get("thumb") and ("thumb", -1) not in following:
        _release(gid, media_type, ikey, [k for k in [("thumb", -1)] if k in replace], replace, "thumb art", out,
                 reset)
        _thumb(server_id, library_id, is_tv, choices.get("thumb") or "server", gid, key, copies, out)
    if is_tv and mf.TITLE_CARD in pieces:
        _cards(server_id, library_id, tmdb_id, tvdb_id, s, choices.get("title_card") or "server", gid, ikey, key,
               following, out, replace, reset, stopped)


# --- Posters -----------------------------------------------------------------

def _posters(server_id, library_id, media_type, tmdb_id, s, choice, seasons, wait, gid, ikey, key, copies,
             following, rule, out, replace=None, new_only=False, reset=False, stopped=None) -> None:
    from . import design_preset, piece_plan, set_fallbacks
    is_tv = media_type == "tv"
    gaps = _poster_gaps(s, is_tv and seasons, copies, out)
    if new_only:
        done = set_fallbacks._made(gid, ikey, set_fallbacks.SEASON)
        gaps = [i for i in gaps if i not in done]
    mine = [i for i in gaps if ("poster", i) in (stopped or ())]
    if mine:
        out["kept"].append(f"{_labels(mine)}: {STOPPED_LINE}")
        gaps = [i for i in gaps if i not in mine]
    held = [i for i in gaps if ("poster", i) in following]
    if held:
        who = sorted({following[("poster", i)].get("creator") or "a creator" for i in held})
        out["kept"].append(f"{_labels(held)}: still follows {', '.join(who)}")
    gaps = [i for i in gaps if i not in held]
    freed = [i for i in gaps if ("poster", i) in (replace or {})]
    _release(gid, media_type, ikey, [("poster", i) for i in freed], replace, _labels(freed), out, reset)
    if not gaps:
        return

    plan: Dict[Tuple[str, str], List[int]] = {}
    kept: List[int] = []
    why = ""
    if choice == "server":
        kept = list(gaps)
    elif choice.startswith("preset:"):
        _p, t, p = choice.split(":", 2)
        if design_preset._exists(t, p):
            plan[(t, p)] = list(gaps)
        else:
            kept, why = list(gaps), "the design no longer exists"
    else:  # library: what the rule or library sends while no creator has it
        main = design_preset.mediux_fallback(server_id, library_id, media_type, rule)
        season_pick = (piece_plan.season_for_key(gid, key, server_id, library_id, main) if is_tv
                       else {"source": "series"})
        for i in gaps:
            pick: Optional[Dict[str, Any]] = main
            if i >= 0 and season_pick.get("source") == "server":
                pick = None
            elif i >= 0 and season_pick.get("source") == "design" and season_pick.get("preset_id"):
                pick = season_pick
            if pick and pick.get("preset_id"):
                plan.setdefault((pick.get("template_id") or "uniformlogo", pick["preset_id"]), []).append(i)
            else:
                kept.append(i)
        if kept:
            why = "the library keeps the server's"

    c0 = copies[0]
    for (t, p), idxs in plan.items():
        try:
            _render(c0, is_tv, {"template_id": t, "preset_id": p}, idxs)
            set_fallbacks._mark(gid, ikey, set_fallbacks.SEASON, idxs, p)
            out["filled"].append(f"{_labels(idxs)} made with {_preset_name(t, p)}")
        except Exception as e:
            out["errors"].append(f"{_labels(idxs)}: {e}")
            kept += idxs
    if kept:
        if wait:
            # Marked with no preset: the follow check still sends the
            # creator's poster for these when it's added (send_new_seasons).
            set_fallbacks._mark(gid, ikey, set_fallbacks.SEASON, kept, "")
        out["kept"].append(f"{_labels(sorted(kept))}: kept the server's" + (f" ({why})" if why else ""))


def _poster_gaps(s: Dict[str, Any], seasons: bool, copies, out) -> List[int]:
    """The show poster (-1) if the set lacks it, and the seasons on the
    servers the set has no poster for."""
    from . import custom_posters
    gaps: List[int] = []
    if not s.get("poster"):
        gaps.append(-1)
    if seasons:
        on_server: Set[int] = set()
        for c in copies:
            try:
                on_server |= set(custom_posters._season_keys(c))
            except Exception as e:
                out["errors"].append(f"seasons on {c['server_id']}: {e}")
        in_set = {int(n) for n, e in (s.get("season_posters") or {}).items() if e}
        gaps += sorted(i for i in on_server if i not in in_set)
    return gaps


# --- Backdrop ----------------------------------------------------------------

def _backdrop_source(server_id, library_id, is_tv, choice, gid, key) -> str:
    if choice != "library":
        return choice
    from . import auto_extras, piece_plan
    cfg = auto_extras.config_for(server_id, library_id, is_tv)
    try:
        ov = piece_plan.extras_for_key(gid, "tv" if is_tv else "movie", key)
    except Exception:
        ov = {}
    if ov.get("backdrop") is False:
        return "server"
    if ov.get("backdrop_source") == "mediux" or cfg["backdrop_source"] == "mediux":
        return cfg["backdrop_waiting"]
    return "tmdb" if (cfg["backdrop"] or cfg["mediux_backdrop"] or ov.get("backdrop")) else "server"


def _backdrop(server_id, library_id, is_tv, choice, gid, key, copies, out) -> None:
    src = _backdrop_source(server_id, library_id, is_tv, choice, gid, key)
    if src != "tmdb":
        out["kept"].append("backdrop: kept the server's" + (" (the library keeps the server's)"
                                                            if choice == "library" else ""))
        return
    from types import SimpleNamespace
    from . import batch_art
    targets = sorted({c["server_id"] for c in copies})
    c0 = copies[0]
    req = SimpleNamespace(send_backdrops=True, send_thumb_art=False, thumb_preset_id=None, template_id="uniformlogo",
                          send_to_plex="plex-1" in targets, targets=[t for t in targets if t != "plex-1"],
                          library_id=c0.get("library_id"))
    res = batch_art.send_extras(str(c0["rating_key"]), req, is_tv, {})
    b = res.get("backdrop") or {}
    if b.get("sent"):
        out["filled"].append("backdrop from TMDb")
    else:
        err = res.get("error") or "; ".join((b.get("errors") or [])[:2]) or "not sent"
        out["errors"].append(f"backdrop from TMDb: {err}")


# --- Thumb art (v1.9.138) ----------------------------------------------------

def _thumb_choice(server_id, library_id, is_tv, choice, gid, key) -> Tuple[str, Optional[str]]:
    """("server", None), or ("design", thumb art preset id or None for the
    poster preset at 16:9) for a set's missing thumb art."""
    if choice.startswith("preset:"):
        return "design", choice[7:]
    if choice != "library":
        return "server", None
    from . import auto_extras, piece_plan
    cfg = auto_extras.config_for(server_id, library_id, is_tv)
    try:
        ov = piece_plan.extras_for_key(gid, "tv" if is_tv else "movie", key)
    except Exception:
        ov = {}
    if ov.get("thumb") is False:
        return "server", None
    if ov.get("thumb") is True and ov.get("thumb_source") != "mediux":
        return "design", ov.get("thumb_preset_id") or cfg["thumb_preset_id"]
    # The library's thumb art (a rule's From MediUX gets it too while no creator has one).
    if cfg["thumb"] or cfg["mediux_thumb"]:
        return "design", cfg["thumb_preset_id"]
    return "server", None


def _thumb(server_id, library_id, is_tv, choice, gid, key, copies, out) -> None:
    src, preset_id = _thumb_choice(server_id, library_id, is_tv, choice, gid, key)
    if src != "design":
        out["kept"].append("thumb art: kept the server's" + (" (the library keeps the server's)"
                                                             if choice == "library" else ""))
        return
    from types import SimpleNamespace
    from . import batch_art, design_preset
    targets = sorted({c["server_id"] for c in copies if c["server_id"] != "plex-1"})
    if not targets:
        out["kept"].append("thumb art: no Jellyfin or Emby copy")
        return
    c0 = copies[0]
    base: Dict[str, Any] = {}
    template_id = "uniformlogo"
    if not preset_id:
        # No thumb art preset: the library's poster preset, fitted to 16:9.
        lib = design_preset.library_preset(server_id, library_id, "tv" if is_tv else "movie")
        if lib:
            from . import database as db
            template_id = lib["template_id"]
            base = dict((db.get_preset(lib["template_id"], lib["preset_id"]) or {}).get("options") or {})
    req = SimpleNamespace(send_backdrops=False, send_thumb_art=True, thumb_preset_id=preset_id,
                          template_id=template_id, send_to_plex=False, targets=targets,
                          library_id=c0.get("library_id"))
    rk = next((str(c["rating_key"]) for c in copies if c["server_id"] in targets), str(c0["rating_key"]))
    res = batch_art.send_extras(rk, req, is_tv, base)
    t = res.get("thumb_art") or {}
    if t.get("sent"):
        out["filled"].append("thumb art made with " + (_thumb_name(preset_id) if preset_id else "the poster design"))
    else:
        err = res.get("error") or "; ".join((t.get("errors") or [])[:2]) or "not sent"
        out["errors"].append(f"thumb art: {err}")


def _thumb_name(preset_id: str) -> str:
    try:
        from . import database as db
        p = db.get_preset("thumbart", preset_id) or {}
        return str(p.get("name") or preset_id)
    except Exception:
        return preset_id


# --- Title cards -------------------------------------------------------------

def _cards(server_id, library_id, tmdb_id, tvdb_id, s, choice, gid, ikey, key, following, out,
           replace=None, reset=False, stopped=None) -> None:
    from . import mediux_follow as mf, piece_plan, set_fallbacks, title_cards as tc
    _g, _c, able = tc._able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not able:
        return
    eps = set_fallbacks._episodes(able, out)
    on_server = {(int(e["season"]), int(e["episode"])) for lst in eps.values() for e in lst}
    in_set = {(int(n), int(e)) for n, lst in (s.get("title_cards") or {}).items() for e in (lst or {})}
    held = {tc.split_index(i) for (p, i) in following if p == mf.TITLE_CARD}
    gaps = on_server - in_set
    mine = gaps & {tc.split_index(i) for (p, i) in (stopped or ()) if p == mf.TITLE_CARD}
    if mine:
        out["kept"].append(f"{_count(len(mine))}: {STOPPED_LINE}")
        gaps -= mine
    still = gaps & held
    gaps -= held
    if still and not reset:  # on a start over these are the hand picks, counted by import_set
        out["kept"].append(f"{_count(len(still))}: still follow another set")
    freed = sorted((p, i) for (p, i) in (replace or {}) if p == mf.TITLE_CARD and tc.split_index(i) in gaps)
    _release(gid, "tv", ikey, freed, replace, _count(len(freed)), out, reset)
    if not gaps:
        return
    preset: Optional[str] = None
    why = ""
    if choice.startswith("preset:"):
        preset = set_fallbacks.card_preset(server_id, library_id, choice[7:])
        why = "" if preset else "the design no longer exists"
    elif choice == "library":
        try:
            ov = piece_plan.extras_for_key(gid, "tv", key)
        except Exception:
            ov = {"cards": None, "card_preset_id": None}
        if ov.get("cards") is not False:
            preset = set_fallbacks.card_preset(server_id, library_id, ov.get("card_preset_id"))
        why = "" if preset else "no title card fallback design is set for the library"
    if not preset:
        out["kept"].append(f"{_count(len(gaps))}: kept the server's" + (f" ({why})" if why else ""))
        return
    res: Dict[str, Any] = {"sent": [], "errors": []}
    replacing = {tc.split_index(i) for _p, i in freed}
    before: Set[Tuple[int, int]] = set()
    if reset:
        # Start over: earlier fillers and cards Simposter sent are made again.
        before = ({tc.split_index(i) for i in set_fallbacks._made(gid, ikey, set_fallbacks.CARD)}
                  | set_fallbacks._carded_before(able, eps)) & gaps
        replacing |= gaps
    n = set_fallbacks.make_cards(gid, server_id, library_id, tmdb_id, tvdb_id, ikey, preset, gaps, able, eps,
                                 res, "the set has none", SOURCE, replacing=replacing)
    name = _preset_name(tc.TITLECARD_TEMPLATE, preset)
    if n:
        out["filled"].append(f"{_count(n)} made with {name}")
    redone = before & set(res.get("pairs") or [])
    if redone:
        out["reset"].append(f"{_count(len(redone))}: replaced what Simposter sent before")
    if len(gaps) > n:
        out["kept"].append(f"{_count(len(gaps) - n)}: kept (Simposter sent a card there before, or it couldn't "
                           "be made)")
    out["errors"].extend(res.get("errors") or [])


def _count(n: int) -> str:
    return f"{n} title card{'s' if n != 1 else ''}"


# --- New episodes and seasons (pr-116 edits) -----------------------------------

_CHOICES = """
    CREATE TABLE IF NOT EXISTS mediux_fill_choices (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        server_id TEXT NOT NULL,
        library_id TEXT NOT NULL,
        tmdb_id INTEGER NOT NULL,
        tvdb_id INTEGER,
        title TEXT,
        pieces TEXT NOT NULL,
        choices TEXT NOT NULL,
        updated_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key)
    )"""
# What fill_new() fills: posters (the show poster and season posters) and
# title cards. The backdrop doesn't change with a new episode.
_KEPT = ("poster", "title_card")


def _db():
    from . import database as db
    return db.get_db()


def remember(server_id: str, library_id: str, media_type: str, tmdb_id: int, tvdb_id, title: str,
             pieces: List[str], choices: Optional[Dict[str, str]]) -> bool:
    """Keep a show's Batch Edit fill choice for its new episodes and seasons
    (Batch Edit, Import from MediUX). A show with nothing to fill (every
    choice "server", or no choice) is forgotten. Movies are skipped. Never raises."""
    if media_type != "tv":
        return False
    try:
        from . import custom_posters, mediux_follow as mf
        gid, copies = mf._copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        if not copies or not ikey:
            return False
        keep = {p: v for p, v in (choices or {}).items()
                if p in _KEPT and p in (pieces or []) and v and v != "server"}
        if not keep:
            forget(gid, media_type, ikey)
            return False
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with _db() as conn:
            conn.execute(_CHOICES)
            conn.execute(
                "INSERT OR REPLACE INTO mediux_fill_choices (group_id, media_type, item_key, server_id, library_id, "
                "tmdb_id, tvdb_id, title, pieces, choices, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (gid, media_type, ikey, server_id, str(library_id), int(tmdb_id), int(tvdb_id) if tvdb_id else None,
                 copies[0].get("title") or title or "", json.dumps([p for p in pieces if p in keep]),
                 json.dumps(keep), now))
            conn.commit()
        return True
    except Exception as e:
        logger.debug("[MEDIUX_GAPS] remember failed for tmdb %s: %s", tmdb_id, e)
        return False


def forget(group_id: str, media_type: str, item_key: str) -> None:
    try:
        with _db() as conn:
            conn.execute(_CHOICES)
            conn.execute("DELETE FROM mediux_fill_choices WHERE group_id=? AND media_type=? AND item_key=?",
                         (group_id, media_type, item_key))
            conn.commit()
    except Exception as e:
        logger.debug("[MEDIUX_GAPS] forget failed: %s", e)


def kept_rows(tmdb_ids: Optional[Set[int]] = None) -> List[Dict[str, Any]]:
    with _db() as conn:
        conn.execute(_CHOICES)
        rows = [dict(r) for r in conn.execute("SELECT * FROM mediux_fill_choices").fetchall()]
    return [r for r in rows if tmdb_ids is None or int(r["tmdb_id"]) in tmdb_ids]


def choices_for(group_id: str, media_type: str, item_key: str) -> Dict[str, str]:
    """The kept fill choice of one title ({} when none). Never raises."""
    try:
        with _db() as conn:
            conn.execute(_CHOICES)
            r = conn.execute("SELECT choices FROM mediux_fill_choices WHERE group_id=? AND media_type=? "
                             "AND item_key=?", (group_id, media_type, item_key)).fetchone()
        return dict(json.loads(r[0])) if r else {}
    except Exception:
        return {}


def any_kept() -> bool:
    try:
        with _db() as conn:
            conn.execute(_CHOICES)
            return conn.execute("SELECT 1 FROM mediux_fill_choices LIMIT 1").fetchone() is not None
    except Exception:
        return False


def _new_gaps(r: Dict[str, Any], s: Dict[str, Any], gid: str, ikey: str, copies, following, pieces) -> bool:
    """Is there a season poster or an episode's title card this show's fill
    hasn't covered yet (a new season or episode the set lacks)?"""
    from . import mediux_follow as mf, set_fallbacks, title_cards as tc
    scratch: Dict[str, Any] = {"errors": []}
    if "poster" in pieces:
        done = set_fallbacks._made(gid, ikey, set_fallbacks.SEASON)
        if any(i not in done and ("poster", i) not in following for i in _poster_gaps(s, True, copies, scratch)):
            return True
    if mf.TITLE_CARD in pieces:
        _g, _c, able = tc._able_copies(r["server_id"], r["library_id"], int(r["tmdb_id"]), r.get("tvdb_id"))
        if able:
            eps = set_fallbacks._episodes(able, scratch)
            on_server = {(int(e["season"]), int(e["episode"])) for lst in eps.values() for e in lst}
            in_set = {(int(n), int(e)) for n, lst in (s.get("title_cards") or {}).items() for e in (lst or {})}
            held = {tc.split_index(i) for (p, i) in following if p == mf.TITLE_CARD}
            done = {tc.split_index(i) for i in set_fallbacks._made(gid, ikey, set_fallbacks.CARD)}
            if on_server - in_set - held - done - set_fallbacks._carded_before(able, eps):
                return True
    return False


def fill_new(tmdb_ids: Optional[Set[int]] = None, ask_mediux: bool = False) -> Dict[str, Any]:
    """New seasons and episodes of shows Batch Edit filled get the show's kept
    choice, where the followed set has nothing for them (or there's no set
    yet). A show still waiting for a set is first checked for one on MediUX.
    Run right after a Sonarr webhook (`tmdb_ids`) or a scan (all shows), before
    set_fallbacks.run_followed, so the show's own choice wins over the
    library's. Returns {updated: [Line], errors: [...]}. Never raises."""
    from . import mediux_client, mediux_first, mediux_follow as mf, mediux_noset
    from .notify_lines import Line, library_name
    total: Dict[str, Any] = {"updated": [], "errors": []}
    try:
        todo = kept_rows(tmdb_ids)
    except Exception as e:
        total["errors"].append(str(e))
        return total
    for r in todo:
        tmdb_id = int(r["tmdb_id"])
        title = r.get("title") or r["item_key"]
        try:
            gid, mt, ikey = r["group_id"], r["media_type"], r["item_key"]
            if mediux_first.is_on(gid, mt, tmdb_id):
                continue  # MediUX first has its own fallbacks
            following = {(x["piece"], int(x["season_index"])): x for x in mf.list_for_item(gid, mt, ikey)
                         if x["status"] == "following"}
            waiting = mediux_noset.is_waiting(gid, mt, ikey)
            if not following and not waiting:
                forget(gid, mt, ikey)  # the show left the plan (stopped, or changed by hand)
                continue
            _gid, copies = mf._copies(r["server_id"], r["library_id"], mt, tmdb_id, r.get("tvdb_id"))
            if not copies:
                continue
            s: Dict[str, Any] = {}
            if following:
                ids = [str(x.get("set_id")) for x in following.values() if x.get("set_id")]
                set_id = max(set(ids), key=ids.count) if ids else None
                sets = (mediux_client.get_show_sets(tmdb_id) if ask_mediux
                        else mediux_client.cached_show_sets(tmdb_id))
                s = next((x for x in sets or [] if str(x.get("set_id")) == str(set_id)), None) if set_id else None
                if s is None:
                    continue  # can't tell what the set has
            pieces = json.loads(r["pieces"] or "[]")
            if not _new_gaps(r, s, gid, ikey, copies, following, pieces):
                continue
            lib = library_name(group_id=gid, library_id=r["library_id"], server_id=r["server_id"])
            if waiting and not following:
                # Something new and still no set: look on MediUX now, not only at the daily check.
                looked = mediux_noset.look(mediux_noset.row(gid, mt, ikey))
                total["errors"].extend(looked.get("errors") or [])
                if looked.get("line"):
                    total["updated"].append(looked["line"])
                if looked.get("found"):
                    continue  # imported, and its new gaps filled with the kept choice
            out = fill(r["server_id"], r["library_id"], mt, tmdb_id, r.get("tvdb_id"), s, pieces,
                       json.loads(r["choices"] or "{}"), seasons=True, wait=True, new_only=True)
            if out["filled"]:
                total["updated"].append(Line(f"{title}: {'; '.join(out['filled'])}, until a creator has them",
                                             lib))
            total["errors"].extend(f"{title}: {e}" for e in out["errors"][:3])
        except Exception as e:
            total["errors"].append(f"{title}: {e}")
    return total
