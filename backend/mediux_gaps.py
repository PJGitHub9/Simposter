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

Gaps that follow a set already (another creator's piece) are left alone,
unless `replace_unranked` is on: then a gap that follows a creator not in the
user's ranking (Settings → Sources), say one a "most popular set" pick left
behind, stops following it and gets the fill like any other gap. Pieces
picked by hand in the title window are never replaced.
A filler never creates a follow row, and the set stays followed, so the
creator's piece replaces it when added: season posters and the show poster by
mediux_follow.send_new_seasons() (made posters are marked in
set_fallbacks' mediux_fallbacks table), episode cards by title_cards'
pending-card check, and whole missing pieces by the wanted rows
(import_set(wait_missing=True)). Never raises.
"""
import logging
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
    if piece == "title_card":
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


def fill(server_id: str, library_id: str, media_type: str, tmdb_id: int, tvdb_id, s: Dict[str, Any],
         pieces: List[str], choices: Optional[Dict[str, str]], seasons: bool = True,
         wait: bool = True, replace_unranked: bool = False) -> Dict[str, Any]:
    """Find the set's gaps for the ticked pieces and fill them as `choices`
    says (missing keys: keep the server's). Run after the set was imported.
    Returns {filled: [...], kept: [...], replaced: [...], errors: [...]}, all
    plain text."""
    out: Dict[str, Any] = {"filled": [], "kept": [], "replaced": [], "errors": []}
    try:
        _fill(server_id, library_id, media_type, int(tmdb_id), tvdb_id, s, pieces, choices or {}, seasons,
              wait, out, replace_unranked)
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


def _release(gid, media_type, ikey, keys: List[Tuple[str, int]], replace, label: str, out) -> None:
    """Stop following these pieces (an unranked creator's) so they get the fill."""
    from . import mediux_follow as mf
    if not keys:
        return
    for piece, idx in keys:
        mf.drop(gid, media_type, ikey, piece, idx, reason=REPLACED_REASON)
    who = sorted({replace[k].get("creator") or "a creator" for k in keys})
    out["replaced"].append(f"{label}: was {', '.join(who)}")


def _fill(server_id, library_id, media_type, tmdb_id, tvdb_id, s, pieces, choices, seasons, wait, out,
          replace_unranked=False) -> None:
    from . import custom_posters, mediux_follow as mf, poster_mode, piece_plan
    is_tv = media_type == "tv"
    gid, copies = mf._copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
    if not copies:
        return
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    key = poster_mode.item_key(media_type, tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id))
    following = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(gid, media_type, ikey)
                 if r["status"] == "following"}
    replace = replaceable(following, s.get("set_id")) if replace_unranked else {}
    if replace:
        following = {k: r for k, r in following.items() if k not in replace}
    try:
        rule = piece_plan._rule_for_key(gid, media_type, key)
    except Exception:
        rule = None

    if "poster" in pieces:
        _posters(server_id, library_id, media_type, tmdb_id, s, choices.get("poster") or "server", seasons, wait,
                 gid, ikey, key, copies, following, rule, out, replace)
    if "backdrop" in pieces and not s.get("backdrop") and ("backdrop", -1) not in following:
        _release(gid, media_type, ikey, [k for k in [("backdrop", -1)] if k in replace], replace, "backdrop", out)
        _backdrop(server_id, library_id, is_tv, choices.get("backdrop") or "server", gid, key, copies, out)
    if is_tv and mf.TITLE_CARD in pieces:
        _cards(server_id, library_id, tmdb_id, tvdb_id, s, choices.get("title_card") or "server", gid, ikey, key,
               following, out, replace)


# --- Posters -----------------------------------------------------------------

def _posters(server_id, library_id, media_type, tmdb_id, s, choice, seasons, wait, gid, ikey, key, copies,
             following, rule, out, replace=None) -> None:
    from . import custom_posters, design_preset, piece_plan, set_fallbacks
    is_tv = media_type == "tv"
    gaps: List[int] = []
    if not s.get("poster"):
        gaps.append(-1)
    if is_tv and seasons:
        on_server: Set[int] = set()
        for c in copies:
            try:
                on_server |= set(custom_posters._season_keys(c))
            except Exception as e:
                out["errors"].append(f"seasons on {c['server_id']}: {e}")
        in_set = {int(n) for n, e in (s.get("season_posters") or {}).items() if e}
        gaps += sorted(i for i in on_server if i not in in_set)
    held = [i for i in gaps if ("poster", i) in following]
    if held:
        who = sorted({following[("poster", i)].get("creator") or "a creator" for i in held})
        out["kept"].append(f"{_labels(held)}: still follows {', '.join(who)}")
    gaps = [i for i in gaps if i not in held]
    freed = [i for i in gaps if ("poster", i) in (replace or {})]
    _release(gid, media_type, ikey, [("poster", i) for i in freed], replace, _labels(freed), out)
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
            kept, why = list(gaps), "the preset no longer exists"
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


# --- Title cards -------------------------------------------------------------

def _cards(server_id, library_id, tmdb_id, tvdb_id, s, choice, gid, ikey, key, following, out,
           replace=None) -> None:
    from . import mediux_follow as mf, piece_plan, set_fallbacks, title_cards as tc
    _g, _c, able = tc._able_copies(server_id, library_id, tmdb_id, tvdb_id)
    if not able:
        return
    eps = set_fallbacks._episodes(able, out)
    on_server = {(int(e["season"]), int(e["episode"])) for lst in eps.values() for e in lst}
    in_set = {(int(n), int(e)) for n, lst in (s.get("title_cards") or {}).items() for e in (lst or {})}
    held = {tc.split_index(i) for (p, i) in following if p == mf.TITLE_CARD}
    gaps = on_server - in_set
    still = gaps & held
    gaps -= held
    if still:
        out["kept"].append(f"{_count(len(still))}: still follow another set")
    freed = sorted((p, i) for (p, i) in (replace or {}) if p == mf.TITLE_CARD and tc.split_index(i) in gaps)
    _release(gid, "tv", ikey, freed, replace, _count(len(freed)), out)
    if not gaps:
        return
    preset: Optional[str] = None
    why = ""
    if choice.startswith("preset:"):
        preset = set_fallbacks.card_preset(server_id, library_id, choice[7:])
        why = "" if preset else "the preset no longer exists"
    elif choice == "library":
        try:
            ov = piece_plan.extras_for_key(gid, "tv", key)
        except Exception:
            ov = {"cards": None, "card_preset_id": None}
        if ov.get("cards") is not False:
            preset = set_fallbacks.card_preset(server_id, library_id, ov.get("card_preset_id"))
        why = "" if preset else "no title card fallback preset is set for the library"
    if not preset:
        out["kept"].append(f"{_count(len(gaps))}: kept the server's" + (f" ({why})" if why else ""))
        return
    res: Dict[str, Any] = {"sent": [], "errors": []}
    n = set_fallbacks.make_cards(gid, server_id, library_id, tmdb_id, tvdb_id, ikey, preset, gaps, able, eps,
                                 res, "the set has none", SOURCE,
                                 replacing={tc.split_index(i) for _p, i in freed})
    name = _preset_name(tc.TITLECARD_TEMPLATE, preset)
    if n:
        out["filled"].append(f"{_count(n)} made with {name}")
    if len(gaps) > n:
        out["kept"].append(f"{_count(len(gaps) - n)}: kept (Simposter sent a card there before, or it couldn't "
                           "be made)")
    out["errors"].extend(res.get("errors") or [])


def _count(n: int) -> str:
    return f"{n} title card{'s' if n != 1 else ''}"
