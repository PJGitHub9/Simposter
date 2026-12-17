"""Fallback season posters and title cards (v1.9.91).

Two cases, both set in Settings, Libraries, Library default:

- MediUX first (auto pick): an episode none of your ranked creators has a
  title card for gets one made with the library's title card fallback preset
  (LibraryGroup.cardFallbackPresetId). Unset: the server keeps its image, as
  before.
- A followed set (Import + follow), opt-in with LibraryGroup.followFallbacks:
  a new season the set has no poster for gets one made with the design preset,
  and a new episode the set has no card for gets one made with the title card
  fallback preset.

A fallback never creates a follow row, so the existing checks still send the
creator's piece when they add it (mediux_follow._pending_seasons,
title_cards._pending_cards, MediUX first's rank check), replacing the
fallback. Each fallback is made once (mediux_fallbacks table). Episodes that
already got a card from Simposter (title_card_sent) are never redrawn.
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from . import database as db

logger = logging.getLogger(__name__)

SEASON = "season_poster"
CARD = "title_card"
DESIGN_CARD = "design_card"

_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_fallbacks (group_id TEXT NOT NULL, item_key TEXT NOT NULL, "
          "piece TEXT NOT NULL, idx INTEGER NOT NULL, preset_id TEXT, made_at TEXT, "
          "PRIMARY KEY (group_id, item_key, piece, idx))")


def _made(group_id: str, item_key: str, piece: str) -> Set[int]:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        return {int(r[0]) for r in conn.execute(
            "SELECT idx FROM mediux_fallbacks WHERE group_id=? AND item_key=? AND piece=?",
            (group_id, item_key, piece)).fetchall()}


def _mark(group_id: str, item_key: str, piece: str, idxs, preset_id: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db.get_db() as conn:
        conn.execute(_TABLE)
        for i in idxs:
            conn.execute("INSERT OR REPLACE INTO mediux_fallbacks (group_id, item_key, piece, idx, preset_id, made_at) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (group_id, item_key, piece, int(i), preset_id, now))
        conn.commit()


def _group(server_id: str, library_id: Optional[str]) -> Dict[str, Any]:
    if not library_id:
        return {}
    try:
        from .config import get_library_group_for
        return get_library_group_for(server_id or "plex-1", str(library_id), "tv") or {}
    except Exception:
        return {}


def card_preset(server_id: str, library_id: Optional[str], override: Optional[str] = None) -> Optional[str]:
    """The library's title card fallback preset id, if set and it still exists.
    `override`: a rule's title card preset (v1.9.104), used instead when set."""
    p = override or _group(server_id, library_id).get("cardFallbackPresetId")
    if not p:
        return None
    try:
        from .title_cards import TITLECARD_TEMPLATE
        if db.get_preset(TITLECARD_TEMPLATE, p):
            return p
    except Exception:
        pass
    logger.warning("[FALLBACK] The title card fallback preset %s no longer exists", p)
    return None


def follow_on(server_id: str, library_id: Optional[str]) -> bool:
    return bool(_group(server_id, library_id).get("followFallbacks"))


def _carded_before(able: List[Dict[str, Any]], eps_by_copy: Dict[str, List[dict]]) -> Set[Tuple[int, int]]:
    """Episodes Simposter already sent a card to on any server."""
    from . import title_cards as tc
    out: Set[Tuple[int, int]] = set()
    for c in able:
        try:
            sent = tc._sent_rows(c["server_id"])
        except Exception:
            continue
        for e in eps_by_copy.get(c["server_id"], []):
            if str(e.get("key")) in sent:
                out.add((int(e["season"]), int(e["episode"])))
    return out


def make_cards(group_id: str, server_id: str, library_id: str, tmdb_id: int, tvdb_id, item_key: str,
               preset_id: str, pairs: Set[Tuple[int, int]], able: List[Dict[str, Any]],
               eps_by_copy: Dict[str, List[dict]], out: Dict[str, Any], why: str, source: str,
               piece: str = CARD, replacing: Optional[Set[Tuple[int, int]]] = None) -> int:
    """Make fallback cards for `pairs` not made before and never carded by
    Simposter. `replacing`: episodes whose card is being replaced on purpose
    (Batch Edit's replace option or a start over), made even though Simposter
    carded or filled them. The pairs made are added to out["pairs"].
    Returns how many were sent."""
    from . import title_cards as tc
    rep = set(replacing or ())
    done = {tc.split_index(i) for i in _made(group_id, item_key, piece)} - rep
    todo = set(pairs) - done - (_carded_before(able, eps_by_copy) - rep)
    if not todo:
        return 0
    res = tc.render_cards(server_id, library_id, tmdb_id, tvdb_id, preset_id, only=todo, source=source)
    made = res.get("pairs") or []
    _mark(group_id, item_key, piece, [tc.follow_index(s, e) for s, e in made], preset_id)
    out.setdefault("pairs", []).extend(tuple(x) for x in made)
    if made:
        out.setdefault("sent", []).append(f"{len(made)} fallback title card{'s' if len(made) != 1 else ''} ({why})")
        logger.info("[FALLBACK] tmdb %s: made %d title card(s) with %s (%s)", tmdb_id, len(made), preset_id, why)
    out.setdefault("errors", []).extend(f"fallback cards: {e}" for e in (res.get("errors") or [])[:3])
    return len(made)


def _episodes(able: List[Dict[str, Any]], out: Dict[str, Any]) -> Dict[str, List[dict]]:
    from . import title_cards as tc
    eps: Dict[str, List[dict]] = {}
    for c in able:
        try:
            eps[c["server_id"]] = tc.episodes(c["server_id"], c["rating_key"])
        except Exception as e:
            out.setdefault("errors", []).append(f"episodes on {c['server_id']}: {e}")
    return eps


# --- Followed sets ------------------------------------------------------------

def _followed_shows(tmdb_ids) -> List[Tuple[str, str, Dict[str, Any], List[Dict[str, Any]]]]:
    """(group_id, item_key, show row, all rows) for shows whose poster follows a set."""
    from . import mediux_follow as mf
    mf.ensure_tables()
    with db.get_db() as conn:
        rows = mf._rows(conn.execute("SELECT %s FROM mediux_follows WHERE media_type='tv'" % ", ".join(mf._COLUMNS)))
    by: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in rows:
        by.setdefault((r["group_id"], r["item_key"]), []).append(r)
    out = []
    for (gid, ikey), rs in by.items():
        if not ikey.startswith("tmdb:"):
            continue
        if tmdb_ids is not None and int(ikey.split(":", 1)[1]) not in tmdb_ids:
            continue
        show = next((r for r in rs if r["piece"] == "poster" and int(r["season_index"]) == -1
                     and r["status"] == "following" and r["set_id"]), None)
        if show:
            out.append((gid, ikey, show, rs))
    return out


def run_followed(tmdb_ids: Optional[Set[int]] = None, ask_mediux: bool = False) -> Dict[str, Any]:
    """Fallbacks for followed show sets in libraries that turned them on. New
    seasons: higher than every season the set covers or that has a follow row.
    New episodes: after the last episode with a followed card. Never raises."""
    from . import custom_posters, design_preset, mediux_client, mediux_first, mediux_follow as mf
    from . import title_cards as tc
    total: Dict[str, Any] = {"sent": [], "errors": [], "updated": []}
    try:
        shows = _followed_shows(tmdb_ids)
    except Exception as e:
        total["errors"].append(str(e))
        return total
    for gid, ikey, show, rows in shows:
        tmdb_id = int(ikey.split(":", 1)[1])
        try:
            if mediux_first.is_on(gid, "tv", tmdb_id):
                continue  # MediUX first has its own fallbacks
            member = mf._member_for_group(gid, "tv", tmdb_id)
            if not member or not follow_on(member[0], member[1]):
                continue
            sets = mediux_client.get_show_sets(tmdb_id) if ask_mediux else mediux_client.cached_show_sets(tmdb_id)
            s = next((x for x in sets or [] if str(x.get("set_id")) == str(show["set_id"])), None)
            if s is None:
                continue  # can't tell what the set has
            title = show.get("title") or ikey
            out: Dict[str, Any] = {"sent": [], "errors": []}
            from .notify_lines import Line, library_name
            from .mediux_ranking import creator_label
            lib = library_name(group_id=gid, library_id=member[1], server_id=member[0])
            who = creator_label(s.get("creator")) or "the creator"
            _gid, copies = mf._copies(member[0], member[1], "tv", tmdb_id, None)
            if not copies:
                continue

            # Season posters
            season_rows = {int(r["season_index"]) for r in rows if r["piece"] == "poster" and int(r["season_index"]) >= 0}
            from . import piece_plan
            c0 = copies[0]
            if season_rows and piece_plan.season(c0["server_id"], str(c0["rating_key"]), c0.get("library_id"),
                                                 True)["source"] == "server":
                season_rows = set()  # v1.9.104: this show keeps the server's season posters
            if season_rows:  # imported with season posters
                in_set = {int(n) for n, e in (s.get("season_posters") or {}).items() if e}
                on_server: Set[int] = set()
                for c in copies:
                    try:
                        on_server |= set(custom_posters._season_keys(c))
                    except Exception as e:
                        out["errors"].append(f"seasons on {c['server_id']}: {e}")
                top = max(season_rows | in_set)
                new = sorted(i for i in on_server if i > top and i not in in_set and i not in season_rows
                             and i not in _made(gid, ikey, SEASON))
                preset = design_preset.library_preset(member[0], member[1], "tv") if new else None
                if new and preset:
                    mediux_first._render_template(copies[0], "tv", preset, new)
                    _mark(gid, ikey, SEASON, new, preset["preset_id"])
                    names = ", ".join(f"Season {i}" for i in new)
                    out["sent"].append(f"{names} poster made with {preset['preset_id']}")
                    total["updated"].append(Line(f"{title}: {names} poster made with your design preset until "
                                                 f"{who} adds one", lib))
                elif new:
                    out["errors"].append("no design preset for this library")

            # Title cards
            card_rows = [tc.split_index(int(r["season_index"])) for r in rows
                         if r["piece"] == tc.TITLE_CARD and r["status"] == "following"]
            preset_id = card_preset(member[0], member[1]) if card_rows else None
            if card_rows and preset_id:
                last = max(card_rows)
                have_rows = {tc.split_index(int(r["season_index"])) for r in rows if r["piece"] == tc.TITLE_CARD}
                set_cards = {(int(n), int(e)) for n, eps in (s.get("title_cards") or {}).items() for e in (eps or {})}
                _g, _c, able = tc._able_copies(member[0], member[1], tmdb_id, None)
                eps = _episodes(able, out)
                pairs = {(int(e["season"]), int(e["episode"])) for lst in eps.values() for e in lst}
                new_eps = {p for p in pairs if p > last and p[0] > 0 and p not in set_cards and p not in have_rows}
                if new_eps:
                    n = make_cards(gid, member[0], member[1], tmdb_id, None, ikey, preset_id, new_eps, able, eps,
                                   out, "the followed set has none yet", mf.SOURCE)
                    if n:
                        total["updated"].append(Line(f"{title}: {n} title card{'s' if n != 1 else ''} made with "
                                                     f"your fallback preset until {who} adds them", lib))
            total["sent"].extend(f"{title}: {x}" for x in out["sent"])
            total["errors"].extend(f"{title}: {e}" for e in out["errors"][:3])
        except Exception as e:
            total["errors"].append(f"tmdb {tmdb_id}: {e}")
    return total


# --- Simposter design shows: new episodes (v1.9.92) ------------------------------

def run_design_cards(tmdb_ids: Optional[Set[int]] = None) -> Dict[str, Any]:
    """New episodes of shows Simposter made title cards for get one with the
    library's title card preset, when its Automatic sends has Title cards on.
    Only episodes after the last one Simposter carded; only Simposter design
    titles (not MediUX, not followed). Returns {sent, errors}. Never raises."""
    from . import auto_extras, poster_mode, mediux_follow as mf
    from . import title_cards as tc
    total: Dict[str, Any] = {"sent": 0, "errors": []}
    try:
        rows = tc.card_shows(tmdb_ids)
    except Exception as e:
        total["errors"].append(str(e))
        return total
    for r in rows:
        tmdb_id = int(r["tmdb_id"])
        try:
            member = mf._member_for_group(r["group_id"], "tv", tmdb_id)
            if not member:
                continue
            cfg = auto_extras.config_for(member[0], member[1], True)
            _g, copies, able = tc._able_copies(member[0], member[1], tmdb_id, None)
            if not able:
                continue
            c0 = able[0]
            # v1.9.104: the show's rule can turn title cards on or off, with its own preset.
            from . import piece_plan
            ov = piece_plan.extras(c0["server_id"], str(c0["rating_key"]), c0.get("library_id"), True)
            if ov.get("card_source") == "mediux":
                continue  # the rule takes its title cards From MediUX (mediux_first.refresh_cards)
            if ov["cards"] is not None:
                cfg = dict(cfg, cards=ov["cards"], card_preset_id=ov["card_preset_id"] or cfg["card_preset_id"])
            if not (cfg["cards"] and cfg["card_preset_id"]) or not card_preset(member[0], member[1], cfg["card_preset_id"]):
                continue
            if poster_mode.gate(c0["server_id"], str(c0["rating_key"]), c0.get("library_id"), True) != "full":
                continue
            out: Dict[str, Any] = {"sent": [], "errors": []}
            eps = _episodes(able, out)
            carded = _carded_before(able, eps)
            if not carded:
                continue
            last = max(carded)
            pairs = {(int(e["season"]), int(e["episode"])) for lst in eps.values() for e in lst}
            new = {p for p in pairs if p > last and p[0] > 0}
            if new:
                from . import custom_posters
                ikey = custom_posters._item_key("tv", tmdb_id, None)
                total["sent"] += make_cards(r["group_id"], member[0], member[1], tmdb_id, None, ikey,
                                            cfg["card_preset_id"], new, able, eps, out, "new episode",
                                            "auto_generate", piece=DESIGN_CARD)
            total["errors"].extend(f"tmdb {tmdb_id}: {e}" for e in out["errors"][:3])
        except Exception as e:
            total["errors"].append(f"tmdb {tmdb_id}: {e}")
    return total
