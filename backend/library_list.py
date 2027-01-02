"""The library list view (pr-116 edits): one row per title with what the
database knows about it, for the library pages' List view.

Read only: nothing here sends, renders or changes a plan. Every lookup is a
bulk read of a table Simposter already keeps, so a whole library costs a
handful of queries, and a table that isn't there yet reads as empty.

Per title:
  poster     where the poster on the server came from, by Simposter's records:
               mediux_set  a followed MediUX set (creator)
               mediux      MediUX first (a ranked creator's poster)
               fallback    MediUX first sent the design (no ranked creator yet)
               design      a Simposter design sent automatically (preset)
               by_hand     sent by you (the editor, Batch Edit, an import)
               server      the server's own poster
             plus its overlays (the overlay preset drawn on it, if any)
  plan       the poster plan (mode) and the rule that decides it; for a poster
             that follows a MediUX set, the follow (the stored plan applies only
             if the follow stops)
  rules      every label/tag rule the title matched at its last check
  following  the MediUX pieces that follow a set: whole set, posters only or
             title cards only, with the creators
  cards      TV: where the episode title cards came from, how many episodes
             have one Simposter sent, and the overlays drawn on them
  overlays   (v2.2.0-beta.16) the overlay preset drawn on each piece: poster,
             season posters and (TV) title cards, and whether the plan adds
             poster overlays that aren't drawn yet
  decides    which matching rule decides the plan and each piece; `idle` the
             matching rules that decide nothing for this title
  conflict   a poster sent by hand that the plan will (MediUX) or can (an
             automatic Simposter design send) replace; keep_mine() keeps it

keep_mine() is the one write here: the List view's "Keep mine" button.
"""
import json
import logging
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import database as db

logger = logging.getLogger("simposter")

MAX_ITEMS = 20000
_CHUNK = 500

# poster_history: what counts as a poster put on the server, and who did it.
SENT_ACTIONS = ("sent_to_plex", "sent_to_media_server", "resent_to_plex", "resent_to_media_server",
                "overlay_only_sent")
BY_HAND_SOURCES = ("manual", "batch")
MEDIUX_SOURCES = ("mediux_first", "mediux_follow")

POSTER_LABELS = {
    "mediux_set": "MediUX set",
    "mediux": "MediUX",
    "fallback": "Simposter design (no MediUX yet)",
    "design": "Simposter design",
    "by_hand": "Sent by hand",
    "server": "Server's poster",
}
CARD_LABELS = {
    "mediux_set": "MediUX set",
    "mediux": "From MediUX",
    "design": "Simposter design",
    "made": "Made in Simposter",
    "server": "Server's title cards",
}
from .plan_names import MODE_NAMES as MODE_LABELS  # noqa: E402


def _chunks(values: List[Any]) -> Iterable[List[Any]]:
    for i in range(0, len(values), _CHUNK):
        yield values[i:i + _CHUNK]


def _table_rows(sql: str, args: Tuple = (), create: Optional[str] = None) -> List[Any]:
    """Rows of one query; [] when the table isn't there yet. Never raises."""
    try:
        with db.get_db() as conn:
            if create:
                conn.execute(create)
            return conn.execute(sql, args).fetchall()
    except Exception as e:
        logger.debug("[LIST] Read failed (%s): %s", sql.split(" WHERE")[0], e)
        return []


def _in_rows(sql_head: str, column: str, values: List[Any], args: Tuple = ()) -> List[Any]:
    out: List[Any] = []
    for part in _chunks(values):
        marks = ",".join("?" * len(part))
        out.extend(_table_rows(f"{sql_head} AND {column} IN ({marks})", tuple(args) + tuple(part)))
    return out


class _Names:
    """Preset names, read once per request."""

    def __init__(self) -> None:
        self._all: Optional[Dict[str, Any]] = None

    def name(self, template_id: Optional[str], preset_id: Optional[str]) -> Optional[str]:
        if not preset_id:
            return None
        if self._all is None:
            try:
                self._all = db.get_all_presets() or {}
            except Exception:
                self._all = {}
        pid = str(preset_id)
        short = pid.split(":", 1)[1] if ":" in pid else pid
        for p in (self._all.get(template_id or "uniformlogo") or {}).get("presets", []) or []:
            if p.get("id") in (pid, short):
                return p.get("name") or short
        return short

    def has_overlays(self, template_id: Optional[str], preset_id: Optional[str]) -> bool:
        self.name(template_id, preset_id)  # reads the designs
        pid = str(preset_id or "")
        short = pid.split(":", 1)[1] if ":" in pid else pid
        for p in ((self._all or {}).get(template_id or "uniformlogo") or {}).get("presets", []) or []:
            if p.get("id") in (pid, short):
                return bool(_overlay_ids(json.dumps(p.get("options") or {})) or p.get("overlay_config_id"))
        return False


def _overlay_ids(options_json: Optional[str]) -> List[str]:
    try:
        o = json.loads(options_json or "{}")
    except Exception:
        return []
    ids = list(o.get("overlay_config_ids") or []) + list(o.get("overlay_config_ids_below") or [])
    return [str(i) for i in ids if i]


def _ikey(media_type: str, tmdb_id, tvdb_id) -> Optional[str]:
    from . import custom_posters
    try:
        return custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    except (TypeError, ValueError):
        return None


def _rule_number(rules: List[Dict[str, Any]], reason: str) -> Optional[int]:
    if not reason or reason in ("manual", "library default"):
        return None
    from . import design_preset
    for i, r in enumerate(rules):
        if design_preset._reason_matches(r, reason):
            return i + 1
    return None


# What a rule's piece is called in the List view (piece_plan.STACK_PIECES, and
# "poster": a MediUX rule's "Until then").
PIECE_LABELS = {
    "plan": "Poster plan",
    "poster": "Until MediUX has one",
    "season": "Season posters",
    "backdrop": "Backdrop",
    "thumb": "Thumb art",
    "titlecard": "Title cards",
}
# Plans that draw overlays on the poster themselves (Simposter design draws its
# own preset's, which may or may not have any).
OVERLAY_MODES = ("overlay_only", "mediux_overlay")


def _raw_rules(gid: str) -> List[Dict[str, Any]]:
    """The group's rules as stored (with their pieces), numbered the same way
    as poster_mode.rules_for (invalid entries dropped)."""
    from . import poster_mode
    if not gid or str(gid).startswith("lib:"):
        return []
    g = poster_mode._find_group(gid) or {}
    out: List[Dict[str, Any]] = []
    for r in g.get("posterModeRules") or []:
        if not isinstance(r, dict):
            continue
        source = r.get("source") or "plex_label"
        value = str(r.get("value") or "").strip()
        mode = r.get("mode")
        if source in poster_mode.RULE_SOURCES and value and \
                (mode in poster_mode._RULE_RANK or mode == poster_mode.LIBRARY_POSTER):
            out.append(r)
    return out


def _decides(raw: List[Dict[str, Any]], matched: List[int], plan_rule: Optional[int]) -> Tuple[List[Dict[str, Any]], List[int]]:
    """([{piece, label, rule}], idle rule numbers) for one title: the rule that
    decides the plan, and for each piece the rule that wins it the way
    piece_plan.stack() picks (most hands-off, then the higher rule)."""
    from . import piece_plan
    out: List[Dict[str, Any]] = []
    used = set()
    if plan_rule:
        out.append({"piece": "plan", "label": PIECE_LABELS["plan"], "rule": plan_rule})
        used.add(plan_rule)
        pr = raw[plan_rule - 1] if 0 < plan_rule <= len(raw) else None
        waiting = ((pr or {}).get("pieces") or {}).get("poster")
        if isinstance(waiting, dict) and waiting:
            out.append({"piece": "poster", "label": PIECE_LABELS["poster"], "rule": plan_rule})
    for piece in piece_plan.STACK_PIECES:
        best = None
        for n in matched:
            if not 0 < n <= len(raw):
                continue
            p = (raw[n - 1].get("pieces") or {}).get(piece)
            if piece_plan._valid_piece(piece, p) and \
                    (best is None or piece_plan._hands_off(piece, p) > piece_plan._hands_off(piece, best[1])):
                best = (n, p)
        if best:
            out.append({"piece": piece, "label": PIECE_LABELS[piece], "rule": best[0]})
            used.add(best[0])
    return out, [n for n in matched if n not in used]


def _same_preset(sent: Optional[Tuple[Any, Any]], design: Optional[Tuple[Any, Any]]) -> bool:
    """A hand send with the very preset an automatic send would use."""
    if not sent or not design or not sent[1] or not design[1]:
        return False
    short = lambda v: str(v).split(":", 1)[1] if ":" in str(v) else str(v)  # noqa: E731
    return (sent[0] or "uniformlogo") == (design[0] or "uniformlogo") and short(sent[1]) == short(design[1])


def _conflict(src: str, mode: str, kept_by_hand: bool, follows: bool,
              sent: Optional[Tuple[Any, Any]] = None, design: Optional[Tuple[Any, Any]] = None) -> Optional[Dict[str, str]]:
    """A poster sent by hand that the plan replaces. MediUX sends its own
    poster (unless the hand send is kept: mediux_first MANUAL); a Simposter
    design goes out again on the next automatic send (a new download, an
    upgrade, a label change) when the library or the rule has a design
    preset to send, unless the hand send used that same preset.
    Keep server poster (+ overlays) keeps it."""
    from . import poster_mode
    if src != "by_hand" or follows:
        return None
    if mode in poster_mode.MEDIUX_MODES and not kept_by_hand:
        return {"kind": "will", "label": "Will be replaced",
                "why": "The poster plan is MediUX, so MediUX's poster goes out over the one you sent by hand."}
    if mode == "full" and design and not kept_by_hand and not _same_preset(sent, design):
        return {"kind": "can", "label": "Can be replaced",
                "why": "The poster plan is Simposter design, so the next automatic send (a new download, "
                       "an upgrade or a label change) puts the design back over the one you sent by hand."}
    return None


def _rule_design(rules: List[Dict[str, Any]], n: Optional[int]) -> Optional[Tuple[Any, Any]]:
    r = rules[n - 1] if n and 0 < n <= len(rules) else None
    return (r.get("template_id") or "uniformlogo", r["preset_id"]) if r and r.get("preset_id") else None


def _following(rows: List[Any]) -> Optional[Dict[str, Any]]:
    """The follow rows of one title that still follow: what they cover."""
    from .mediux_follow import TITLE_CARD
    live = [r for r in rows if (r["status"] or "following") == "following"]
    if not live:
        return None
    pieces = {r["piece"] for r in live}
    creators: List[str] = []
    for r in live:
        c = r["creator"] or ""
        if c and c not in creators:
            creators.append(c)
    cards = TITLE_CARD in pieces
    art = bool(pieces - {TITLE_CARD})
    kind = "whole" if cards and art else ("cards" if cards else "posters")
    seasons = sorted({int(r["season_index"]) for r in live if r["piece"] == "poster" and int(r["season_index"]) >= 0})
    return {"kind": kind, "label": {"whole": "Whole set", "cards": "Title cards only", "posters": "Posters only"}[kind],
            "creators": creators, "pieces": sorted(pieces),
            "episodes": sum(1 for r in live if r["piece"] == TITLE_CARD), "seasons": len(seasons),
            "overlays": any(bool(r["with_overlays"]) for r in live if r["piece"] != TITLE_CARD)}


def rows_for(server_id: str, library_id: Optional[str], media_type: str,
             items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """{"rules": [...], "rows": {rating_key: row}} for the given library items
    ({key, tmdb_id, tvdb_id}). Read only, never raises."""
    from . import poster_mode, mediux_first
    server_id = server_id or "plex-1"
    is_tv = media_type == "tv"
    items = [dict(it) for it in (items or [])[:MAX_ITEMS] if it.get("key")]
    names = _Names()
    try:
        gid = poster_mode.group_id_for(server_id, str(library_id), media_type) if library_id else ""
    except Exception:
        gid = ""
    rules = poster_mode.rules_for(gid) if gid else []
    raw_rules = _raw_rules(gid) if gid else []
    if len(raw_rules) != len(rules):
        raw_rules = []
    ident_no = {}
    for i, r in enumerate(rules):
        ident_no.setdefault(poster_mode.rule_ident(r), i + 1)
    try:
        poster_mode.annotate(items, server_id, library_id, media_type)
    except Exception as e:
        logger.debug("[LIST] Plans unavailable: %s", e)
    keys = [str(it["key"]) for it in items]
    ikeys = {str(it["key"]): _ikey(media_type, it.get("tmdb_id"), it.get("tvdb_id") if is_tv else None)
             for it in items}

    # Last poster put on the server, per title.
    last: Dict[str, Any] = {}
    for r in _in_rows("SELECT rating_key, source, action, template_id, preset_id, created_at, id FROM poster_history "
                      "WHERE COALESCE(status, 'success') = 'success'", "rating_key", keys):
        if r["action"] in SENT_ACTIONS:
            prev = last.get(str(r["rating_key"]))
            if prev is None or int(r["id"]) > int(prev["id"]):
                last[str(r["rating_key"])] = r
    # Overlays drawn on the poster (any server of the title; this server first).
    ov: Dict[str, Any] = {}
    for r in _in_rows("SELECT rating_key, server_id, template_id, preset_id, options_json FROM overlay_state "
                      "WHERE season_index = -1", "rating_key", keys):
        k = str(r["rating_key"])
        if k not in ov or r["server_id"] == server_id:
            ov[k] = r

    # Overlays drawn on season posters (TV): per show (TMDb id), the presets and
    # how many seasons have overlays.
    season_ov: Dict[int, Dict[str, Any]] = {}
    if is_tv:
        tmdbs = sorted({int(it["tmdb_id"]) for it in items if str(it.get("tmdb_id") or "").isdigit()})
        for r in _in_rows("SELECT tmdb_id, season_index, server_id, template_id, preset_id, options_json "
                          "FROM overlay_state WHERE season_index >= 0 AND media_type = 'tv'", "tmdb_id", tmdbs):
            if r["tmdb_id"] is None or not _overlay_ids(r["options_json"]):
                continue
            so = season_ov.setdefault(int(r["tmdb_id"]), {"names": [], "seasons": set()})
            so["seasons"].add(int(r["season_index"]))
            n = names.name(r["template_id"], r["preset_id"]) or "Overlays"
            if n not in so["names"]:
                so["names"].append(n)

    follows: Dict[str, List[Any]] = {}
    mx_pieces: Dict[str, str] = {}
    kept_keys: Any = set()
    hits: Dict[Tuple[str, str], List[str]] = {}
    if gid:
        from . import mediux_follow
        try:
            mediux_follow.ensure_tables()
        except Exception:
            pass
        for r in _table_rows("SELECT item_key, piece, season_index, creator, with_overlays, status FROM mediux_follows "
                             "WHERE group_id = ? AND media_type = ?", (gid, media_type)):
            follows.setdefault(r["item_key"], []).append(r)
        for r in _table_rows("SELECT item_key, source FROM mediux_first_pieces WHERE group_id = ? AND media_type = ? "
                             "AND season_index = -1", (gid, media_type), create=mediux_first._TABLE):
            mx_pieces[r["item_key"]] = r["source"]
        from . import kept as kept_posters
        kept_keys = kept_posters.keys_for(gid, media_type)
        try:
            hits = poster_mode._group_hits(gid, media_type)
        except Exception as e:
            logger.debug("[LIST] Rule matches unavailable: %s", e)

    cards: Dict[int, Dict[str, Any]] = {}
    if is_tv:
        cards = _cards(gid, [it.get("tmdb_id") for it in items], names)
        mx_card_titles = {r["item_key"] for r in _table_rows(
            "SELECT item_key FROM mediux_card_titles WHERE group_id = ?", (gid,),
            create=mediux_first._CARD_TABLE)} if gid else set()
    group = {}
    if is_tv and library_id:
        try:
            from .config import get_library_group_for
            group = get_library_group_for(server_id, str(library_id), "tv") or {}
        except Exception:
            group = {}

    # The preset an automatic Simposter design send uses: a rule's own, else the library's.
    lib_design: Optional[Tuple[Any, Any]] = None
    if library_id:
        try:
            from . import overlay_only
            d = overlay_only._group_auto_generate(server_id, str(library_id), media_type) or {}
            if d.get("preset_id"):
                lib_design = (d.get("template_id") or "uniformlogo", d["preset_id"])
        except Exception as e:
            logger.debug("[LIST] Library design unavailable: %s", e)

    # What a MediUX title gets when MediUX has no poster ("If missing").
    missing_design: Optional[Tuple[Any, Any]] = None
    if library_id:
        try:
            from . import design_preset
            d = design_preset.mediux_fallback(server_id, str(library_id), media_type) or {}
            if d.get("preset_id"):
                missing_design = (d.get("template_id") or "uniformlogo", d["preset_id"])
        except Exception as e:
            logger.debug("[LIST] If missing design unavailable: %s", e)

    from . import overlay_check
    overlay_check.backfill()
    fine = overlay_check.dismissed(gid, media_type) if gid else {}
    out: Dict[str, Dict[str, Any]] = {}
    for it in items:
        key = str(it["key"])
        ikey = ikeys.get(key)
        mode = it.get("poster_mode") or "full"
        reason = it.get("poster_mode_reason") or ""
        frows = follows.get(ikey or "", [])
        poster_follow = next((r for r in frows if r["piece"] == "poster" and int(r["season_index"]) == -1
                              and (r["status"] or "following") == "following"), None)
        any_poster_row = next((r for r in frows if r["piece"] == "poster" and int(r["season_index"]) == -1), None)
        h = last.get(key)
        src, creator, preset, when = "server", "", None, None
        mxs = mx_pieces.get(ikey or "") if mode in poster_mode.MEDIUX_MODES else None
        if poster_follow is not None:
            src, creator = "mediux_set", poster_follow["creator"] or ""
        elif mxs == "mediux":
            src, creator = "mediux", (any_poster_row["creator"] if any_poster_row is not None else "") or ""
        elif mxs == "template":
            src = "fallback"
        elif h is not None:
            when = h["created_at"]
            hsrc = (h["source"] or "manual")
            if h["action"] == "overlay_only_sent":
                src = "server"
            elif hsrc in BY_HAND_SOURCES:
                src = "by_hand"
            elif hsrc in MEDIUX_SOURCES:
                src = "mediux"
                creator = (any_poster_row["creator"] if any_poster_row is not None else "") or ""
            else:
                src = "design"
            if src in ("by_hand", "design") and h["preset_id"]:
                preset = names.name(h["template_id"], h["preset_id"])
        if when is None and h is not None:
            when = h["created_at"]
        o = ov.get(key)
        ov_ids = _overlay_ids(o["options_json"]) if o is not None else []
        poster_ov = names.name(o["template_id"], o["preset_id"]) if (o is not None and ov_ids) else None
        if poster_ov is None and o is not None and ov_ids:
            poster_ov = "Overlays"
        kept_by_hand = mxs == "manual" if mode in poster_mode.MEDIUX_MODES else mode == "full" and \
            (poster_mode.item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id") if is_tv else None) in kept_keys)
        title_hits = hits.get(poster_mode.item_key(media_type, it.get("tmdb_id"),
                                                    it.get("tvdb_id") if is_tv else None) or ("", ""), [])
        matched = sorted({ident_no[h2] for h2 in title_hits if h2 in ident_no})
        plan_rule = _rule_number(rules, reason)
        decides, idle = _decides(raw_rules, matched, plan_rule) if raw_rules else (
            ([{"piece": "plan", "label": PIECE_LABELS["plan"], "rule": plan_rule}] if plan_rule else []),
            [n for n in matched if n != plan_rule])
        expects = mode in OVERLAY_MODES or bool(poster_follow is not None and poster_follow["with_overlays"])
        # v2.2.0 release 2: should have overlays but has none (overlay_check),
        # with a reason; "This is fine" holds while the plan stays the same.
        check = overlay_check.status(
            mode, reason, it.get("poster_mode_set_by"), tuple(it.get("poster_rule_plan") or ("full", "")),
            ({"overlays": bool(poster_follow["with_overlays"])} if poster_follow is not None
             and mode not in poster_mode.MEDIUX_MODES else None),
            src, poster_ov, mxs, sent=h is not None,
            design_overlays=src == "fallback" and names.has_overlays(
                *((h["template_id"], h["preset_id"]) if h is not None and h["preset_id"] else missing_design or (None, None))))
        pkey = overlay_check.plan_key(mode, reason, it.get("poster_mode_set_by"),
                                      tuple(it.get("poster_rule_plan") or ("full", "")))
        dismissed = bool(check) and overlay_check.is_dismissed(fine, ikey, *pkey)
        ov_row: Dict[str, Any] = {
            "poster": poster_ov,
            "missing": bool(check) and not dismissed,
            "expected": expects or bool(check),
            "reason": check,
            "dismissed": dismissed,
            "set_by": it.get("poster_mode_set_by"),
            "plan_key": list(pkey),
        }
        if is_tv:
            so = season_ov.get(int(it["tmdb_id"])) if str(it.get("tmdb_id") or "").isdigit() else None
            ov_row["seasons"] = {"names": so["names"], "count": len(so["seasons"])} if so else None
        row: Dict[str, Any] = {
            "poster": {"source": src, "label": POSTER_LABELS[src], "creator": creator, "preset": preset,
                       "overlays": poster_ov, "sent_at": when},
            "plan": {"mode": mode, "label": MODE_LABELS.get(mode, mode), "reason": reason,
                     "rule": plan_rule,
                     "manual": reason == "manual", "library_default": reason == "library default" or not reason,
                     # A poster that follows a MediUX set: the follow keeps it current and the
                     # stored plan only takes over if the follow stops (poster_plan.from_mode,
                     # poster_mode.automatic_mode). An import stores Keep server poster (or
                     # overlays) by hand so the poster stays put then.
                     "follows": ({"creator": poster_follow["creator"] or "",
                                  "overlays": bool(poster_follow["with_overlays"])}
                                 if poster_follow is not None and mode not in poster_mode.MEDIUX_MODES else None)},
            "rules": matched,
            "decides": decides,
            "idle": idle,
            "following": _following(frows),
            "overlays": ov_row,
            "kept_by_hand": kept_by_hand,
            "conflict": _conflict(src, mode, kept_by_hand, poster_follow is not None,
                                  (h["template_id"], h["preset_id"]) if h is not None else None,
                                  _rule_design(rules, plan_rule) or lib_design),
        }
        if is_tv:
            c = cards.get(int(it["tmdb_id"])) if it.get("tmdb_id") else None
            row["cards"] = _card_row(c, frows, mode, ikey in mx_card_titles if ikey else False, group, names)
            ov_row["cards"] = ({"names": row["cards"]["overlays"].split(", "), "count": row["cards"]["overlaid"]}
                               if row["cards"]["overlays"] else None)
        out[key] = row
    return {"rules": [{"n": i + 1, "source": r["source"], "value": r["value"], "mode": r["mode"]}
                      for i, r in enumerate(rules)],
            "group_id": gid or None,
            "rows": out}


def keep_mine(server_id: str, library_id: Optional[str], media_type: str,
              items: List[Dict[str, Any]]) -> Dict[str, int]:
    """The List view's "Keep mine" (v2.2.0-beta.16): keep the poster sent by
    hand on these titles.
      MediUX plan        the poster is marked kept by hand (as a hand send in
                         MediUX does): MediUX goes on with the seasons and title
                         cards
      Simposter design   automatic sends skip the poster (kept.py); until
                         v2.3.0-beta.23 this set the plan to Don't touch
    Either way its overlays are still updated, the plan stays as it is and
    Resume plan undoes it. Titles whose poster no plan would replace are left
    as they are. Returns {"kept": n, "plan_set": 0, "skipped": n}."""
    from . import kept as kept_posters, mediux_first, poster_mode
    server_id = server_id or "plex-1"
    if not library_id:
        return {"kept": 0, "plan_set": 0, "skipped": len(items or [])}
    gid = poster_mode.group_id_for(server_id, str(library_id), media_type)
    res = rows_for(server_id, library_id, media_type, items)
    kept = skipped = 0
    design: List[Dict[str, Any]] = []
    for it in items or []:
        row = res["rows"].get(str(it.get("key") or ""))
        if not row or not row.get("conflict"):
            skipped += 1
            continue
        if row["plan"]["mode"] in poster_mode.MEDIUX_MODES:
            ikey = _ikey(media_type, it.get("tmdb_id"), it.get("tvdb_id") if media_type == "tv" else None)
            if not ikey:
                skipped += 1
                continue
            mediux_first.on_manual(gid, media_type, ikey, -1)
            kept += 1
        else:
            design.append({"tmdb_id": it.get("tmdb_id"), "tvdb_id": it.get("tvdb_id")})
    done = kept_posters.keep(gid, media_type, design)
    kept += done
    skipped += len(design) - done
    logger.info("[LIST] Keep mine: %d kept, %d skipped", kept, skipped)
    return {"kept": kept, "plan_set": 0, "skipped": skipped}


def _flagged(server_id: str, library_id: Optional[str], media_type: str, items: List[Dict[str, Any]]):
    """(group id, [(item, row)]) for the given titles the overlay check flags."""
    from . import poster_mode
    server_id = server_id or "plex-1"
    if not library_id:
        return None, []
    gid = poster_mode.group_id_for(server_id, str(library_id), media_type)
    res = rows_for(server_id, library_id, media_type, items)
    out = []
    for it in items or []:
        row = res["rows"].get(str(it.get("key") or ""))
        if row and (row.get("overlays") or {}).get("missing"):
            out.append((it, row))
    return gid, out


def overlays_fine(server_id: str, library_id: Optional[str], media_type: str,
                  items: List[Dict[str, Any]]) -> Dict[str, int]:
    """"This is fine" (v2.2.0): stop flagging these titles while their plan stays the same."""
    from . import overlay_check
    gid, flagged = _flagged(server_id, library_id, media_type, items)
    plans = {}
    for it, row in flagged:
        k = _ikey(media_type, it.get("tmdb_id"), it.get("tvdb_id") if media_type == "tv" else None)
        if k:
            pk = (row.get("overlays") or {}).get("plan_key")
            plans[k] = tuple(pk) if pk else (row["plan"]["mode"], row["plan"]["reason"])
    n = overlay_check.dismiss(gid, media_type, list(plans), plans) if gid else 0
    logger.info("[LIST] This is fine: %d title(s) no longer flagged for missing overlays", n)
    return {"dismissed": n}


def fix_overlays(server_id: str, library_id: Optional[str], media_type: str,
                 items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Fix (v2.2.0): give these flagged titles the overlays their plan wants.
      imported            keep following the MediUX set, now with overlays
      older import, no    back to the tag rule or library default, which
        set followed      wants overlays and acts now
      MediUX plans        MediUX first sends the title again (targeted)
      otherwise           overlays drawn on each copy's current poster
    Only the titles asked for, never a whole library; the sends run in the
    background. Returns {fixed (started), errors}."""
    import threading
    from . import poster_mode, mediux_first, overlay_check
    server_id = server_id or "plex-1"
    gid, flagged = _flagged(server_id, library_id, media_type, items)
    started, errors = 0, []
    later: List[Any] = []
    for it, row in flagged:
        ovs = row.get("overlays") or {}
        code = (ovs.get("reason") or {}).get("code")
        mode = row["plan"]["mode"]
        tmdb, tvdb = it.get("tmdb_id"), it.get("tvdb_id") if media_type == "tv" else None
        ids = [{"tmdb_id": tmdb, "tvdb_id": tvdb}]
        try:
            if code == "imported":
                later.append(("follow", tmdb, tvdb, None))
            elif row["plan"].get("manual") and ovs.get("set_by") in overlay_check.NOT_CHOSEN:
                poster_mode.set_manual(gid, media_type, ids, None, draw_overlays=True)
            elif mode in poster_mode.MEDIUX_MODES and tmdb:
                mediux_first.queue(gid, media_type, int(tmdb), tvdb, delay=1.0, ask_mediux=True, resend=True,
                                   applied=True)
            else:
                key = poster_mode.item_key(media_type, tmdb, tvdb)
                copies = [(c[0], c[1]) for c in poster_mode._member_copies(gid, media_type, key[0], key[1])] if key else []
                if not copies:
                    errors.append(f"{it.get('key')}: not found on your servers")
                    continue
                later.append(("draw", copies, None, None))
            started += 1
        except Exception as e:
            logger.warning("[LIST] Fix overlays failed for %s: %s", it.get("key"), e)
            errors.append(str(e))
    if later:
        def run():
            from . import mediux_follow, overlay_only
            for kind, a, b, _ in later:
                try:
                    if kind == "follow":
                        r = mediux_follow.add_overlays(server_id, str(library_id), media_type, a, b)
                        for e in r.get("errors") or []:
                            logger.info("[LIST] Fix overlays: %s", e)
                    else:
                        for sid, rk in a:
                            overlay_only.on_external_poster(sid, rk, None, notify=len(later) <= 3)
                except Exception as e:
                    logger.warning("[LIST] Fix overlays failed: %s", e)
        threading.Thread(target=run, name="fix-overlays", daemon=True).start()
    logger.info("[LIST] Fix overlays: %d of %d flagged title(s) started", started, len(flagged))
    return {"fixed": started, "errors": errors[:20]}


def _cards(gid: str, tmdb_ids: List[Any], names: _Names) -> Dict[int, Dict[str, Any]]:
    """Per show (TMDb id): episodes with a card Simposter sent (by origin),
    episodes with overlays drawn on, the overlay presets, the designed preset."""
    from . import title_cards, title_card_overlays as tco
    ids = sorted({int(t) for t in tmdb_ids if t})
    out: Dict[int, Dict[str, Any]] = {}
    if not ids:
        return out

    def get(t: int) -> Dict[str, Any]:
        return out.setdefault(t, {"sent": set(), "set": set(), "made": set(), "overlaid": set(),
                                  "overlay_presets": [], "design": None, "overlay_choice": None})
    try:
        with db.get_db() as conn:
            title_cards._ensure_sent_table(conn)
    except Exception:
        pass
    for r in _in_rows("SELECT tmdb_id, season, episode, origin FROM title_card_sent WHERE 1=1", "tmdb_id", ids):
        if r["season"] is None or r["episode"] is None:
            continue
        c = get(int(r["tmdb_id"]))
        ep = (int(r["season"]), int(r["episode"]))
        c["sent"].add(ep)
        if r["origin"] in ("set", "made"):
            c[r["origin"]].add(ep)
    try:
        with db.get_db() as conn:
            conn.execute(tco._TABLE)
    except Exception:
        pass
    preset_names: Dict[str, str] = {}
    for r in _in_rows("SELECT tmdb_id, season, episode, preset_id FROM title_card_overlays WHERE preset_id IS NOT NULL",
                      "tmdb_id", ids):
        if r["tmdb_id"] is None:
            continue
        c = get(int(r["tmdb_id"]))
        if r["season"] is not None and r["episode"] is not None:
            c["overlaid"].add((int(r["season"]), int(r["episode"])))
        # One lookup per preset, not per episode (v2.2.0: 12,000 episodes opened
        # 12,000 database connections and took about 7 s).
        pid = str(r["preset_id"])
        n = preset_names.get(pid)
        if n is None:
            n = preset_names[pid] = tco._preset_name(pid)
        if n not in c["overlay_presets"]:
            c["overlay_presets"].append(n)
    if gid:
        for r in _table_rows("SELECT tmdb_id, preset_id, source FROM title_card_shows WHERE group_id = ?", (gid,),
                             create=title_cards._SHOWS_TABLE):
            if int(r["tmdb_id"]) in ids:
                get(int(r["tmdb_id"]))["design"] = names.name(tco.CARD_TEMPLATE, r["preset_id"]) \
                    if r["preset_id"] else "Simposter design"
    return out


def _card_row(c: Optional[Dict[str, Any]], frows: List[Any], mode: str, rule_mediux: bool,
              group: Dict[str, Any], names: _Names) -> Dict[str, Any]:
    from .mediux_follow import TITLE_CARD
    from . import poster_mode
    c = c or {"sent": set(), "set": set(), "made": set(), "overlaid": set(), "overlay_presets": [], "design": None}
    followed = [r for r in frows if r["piece"] == TITLE_CARD and (r["status"] or "following") == "following"]
    creators: List[str] = []
    for r in followed:
        if r["creator"] and r["creator"] not in creators:
            creators.append(r["creator"])
    preset = None
    if followed:
        src = "mediux_set"
    elif rule_mediux or (mode in poster_mode.MEDIUX_MODES and c["set"]) or \
            (group.get("titleCardSource") == "mediux" and c["set"]):
        src = "mediux"
    elif c["design"]:
        src, preset = "design", c["design"]
    elif c["made"]:
        src = "made"
    elif c["set"]:
        src = "mediux_set" if c["set"] else "server"
    else:
        src = "server"
    return {"source": src, "label": CARD_LABELS[src], "creators": creators, "preset": preset,
            "episodes": len(c["sent"]), "overlaid": len(c["overlaid"]),
            "overlays": ", ".join(c["overlay_presets"]) or None}
