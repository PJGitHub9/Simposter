"""Followed sets switch to a better-ranked creator (pr-116 edits).

Settings → Artwork sources, Preferred MediUX creators: "Switch followed sets to a
higher-ranked creator" (mediux.switchToRanked). A title that follows a MediUX
set (from Batch Edit, the no-set watch, or the title window) is looked at by
the daily follow check. When a creator higher in the ranking than the one it
follows has a set with any of its followed pieces, that set is imported and
followed in its place, with a notification.

What a switch keeps:
- pieces that aren't followed (stopped, or changed by hand): never sent,
- title cards picked by hand in the title window,
- pieces and seasons the new set doesn't have: they stay on the old set, or
  get the show's Batch Edit Fill with choice, until the new creator adds them
  (the new set is waited on for them),
- sets imported by hand in a title's window, unless "Sets I picked by hand
  too" (mediux.switchHandPicked) is on. Simposter knows a set was picked by
  hand only from this build on.
Creators outside the ranking are never switched to; a title following one is
switched as soon as a ranked creator has a set. MediUX first titles are left
to MediUX first, which picks by rank itself. Never raises.
"""
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from . import database as db

logger = logging.getLogger(__name__)

_TABLE = """
    CREATE TABLE IF NOT EXISTS mediux_follow_picks (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        by_hand INTEGER DEFAULT 0,
        looked_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key)
    )"""

# MediUX asks apps to sync from its feeds rather than check every title. A
# followed title's sets are read from MediUX only when the changed-sets feed
# since its last look has a set for it (or can't tell, or its MediUX id isn't
# known yet); the others are worked out from the sets cached before, so a
# ranking change still switches them. At most _DAILY_LIMIT titles are read a
# daily run (oldest look first; the rest stay due), every due title on the
# weekly run, one title a second.
_DAILY_LIMIT = 100
_GAP = 1.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _settings() -> Dict[str, Any]:
    from . import mediux_ranking
    return mediux_ranking._mediux_settings()


def is_on() -> bool:
    return bool(_settings().get("switchToRanked", False))


def hand_too() -> bool:
    return bool(_settings().get("switchHandPicked", False))


def _set(group_id: str, media_type: str, item_key: str, **cols) -> None:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        conn.execute("INSERT OR IGNORE INTO mediux_follow_picks (group_id, media_type, item_key) VALUES (?,?,?)",
                     (group_id, media_type, item_key))
        for k, v in cols.items():
            conn.execute(f"UPDATE mediux_follow_picks SET {k}=? WHERE group_id=? AND media_type=? AND item_key=?",
                         (v, group_id, media_type, item_key))
        conn.commit()


def _key(server_id: str, library_id: str, media_type: str, tmdb_id, tvdb_id) -> Optional[Tuple[str, str]]:
    from . import custom_posters, mediux_follow as mf
    gid, copies = mf._copies(server_id, str(library_id), media_type, tmdb_id, tvdb_id)
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    return (gid, ikey) if copies and ikey else None


def mark_picked(server_id: str, library_id: str, media_type: str, tmdb_id, tvdb_id, by_hand: bool) -> None:
    """A set was imported in the title window (by_hand) or by Batch Edit (not).
    Never raises."""
    try:
        k = _key(server_id, library_id, media_type, tmdb_id, tvdb_id)
        if k:
            _set(k[0], media_type, k[1], by_hand=1 if by_hand else 0)
    except Exception as e:
        logger.debug("[MEDIUX_UPGRADE] mark failed for tmdb %s: %s", tmdb_id, e)


def picked_by_hand(group_id: str, media_type: str, item_key: str) -> bool:
    try:
        with db.get_db() as conn:
            conn.execute(_TABLE)
            r = conn.execute("SELECT by_hand FROM mediux_follow_picks WHERE group_id=? AND media_type=? "
                             "AND item_key=?", (group_id, media_type, item_key)).fetchone()
        return bool(r and r[0])
    except Exception:
        return False


def _looked(group_id: str, media_type: str, item_key: str) -> str:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        r = conn.execute("SELECT looked_at FROM mediux_follow_picks WHERE group_id=? AND media_type=? "
                         "AND item_key=?", (group_id, media_type, item_key)).fetchone()
    return (r[0] if r else None) or ""


def _titles() -> List[Tuple[Tuple[str, str, str], List[Dict[str, Any]]]]:
    """Followed titles (tmdb keys only), oldest look first."""
    from . import mediux_follow as mf
    mf.ensure_tables()
    with db.get_db() as conn:
        rows = mf._rows(conn.execute("SELECT %s FROM mediux_follows" % ", ".join(mf._COLUMNS)))
    by: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for r in rows:
        if str(r["item_key"]).startswith("tmdb:"):
            by.setdefault((r["group_id"], r["media_type"], r["item_key"]), []).append(r)
    out = [(k, rs) for k, rs in by.items() if any(r["status"] == "following" for r in rs)]
    out.sort(key=lambda kv: _looked(*kv[0]))
    return out


def _current(rows: List[Dict[str, Any]]) -> Tuple[Optional[str], str, int]:
    """(set id, creator, rank) the title mostly follows; hand-picked cards
    don't count."""
    from . import mediux_follow as mf, mediux_ranking as mr
    live = [r for r in rows if r["status"] == "following" and r.get("set_id")
            and (r.get("status_reason") or "") != mf.BY_HAND]
    if not live:
        return None, "", mr.UNRANKED
    ids = [str(r["set_id"]) for r in live]
    show = next((r for r in live if r["piece"] == "poster" and int(r["season_index"]) == -1), None)
    sid = str(show["set_id"]) if show else max(set(ids), key=ids.count)
    creator = next((r.get("creator") or "" for r in live if str(r["set_id"]) == sid), "")
    return sid, creator, mr.rank_of(creator)


def _stopped(r: Dict[str, Any]) -> bool:
    """Stopped by a change made by hand. A piece the creator removed, or one
    Batch Edit's replace option freed for a filler, may take the new set's."""
    from . import mediux_gaps
    return r["status"] == "dropped" and (r.get("status_reason") or "") not in (mediux_gaps.REPLACED_REASON,
                                                                               mediux_gaps.RESET_REASON)


def _plan(rows: List[Dict[str, Any]], wanted: List[Dict[str, Any]]):
    """(pieces to bring over, seasons to leave, cards to leave)."""
    from . import mediux_follow as mf, title_cards as tc
    pieces: List[str] = []
    for r in rows:
        if r["status"] == "following" and (r.get("status_reason") or "") != mf.BY_HAND and r["piece"] not in pieces:
            pieces.append(r["piece"])
    for w in wanted:
        if w["piece"] not in pieces:
            pieces.append(w["piece"])
    skip_seasons = {int(r["season_index"]) for r in rows if r["piece"] == "poster" and _stopped(r)}
    skip_cards = {tc.split_index(int(r["season_index"])) for r in rows if r["piece"] == tc.TITLE_CARD
                  and (_stopped(r) or (r["status"] == "following"
                                       and (r.get("status_reason") or "") == mf.BY_HAND))}
    return pieces, skip_seasons, skip_cards


def check(full: bool = False, fetched: Optional[Dict[tuple, Any]] = None) -> Dict[str, Any]:
    """Switch followed titles to a better-ranked creator's set where one is
    out. `fetched`: sets already read this run, by (media_type, tmdb_id).
    Returns {checked, updated: [Line], errors, skipped_outage, asked}. Never raises."""
    from . import mediux_client, mediux_first, mediux_follow as mf, mediux_gaps, mediux_ranking as mr
    from .notify_lines import Line, library_name
    result: Dict[str, Any] = {"checked": 0, "updated": [], "errors": [], "skipped_outage": False, "asked": 0}
    try:
        if not is_on():
            return result
        rk = mr.ranking()
        if not rk:
            return result
        todo = _titles()
    except Exception as e:
        result["errors"].append(str(e))
        return result
    hand = hand_too()
    fetched = fetched if fetched is not None else {}
    asked = 0
    for (gid, mt, ikey), rows in todo:
        title = next((r.get("title") for r in rows if r.get("title")), None) or ikey
        try:
            tmdb_id = int(ikey.split(":", 1)[1])
            if mediux_first.is_on(gid, mt, tmdb_id):
                continue  # MediUX first picks by rank itself
            if not hand and picked_by_hand(gid, mt, ikey):
                continue
            sid, creator, rank = _current(rows)
            if not sid or rank == 0:
                continue  # nothing followed, or already your #1
            wanted = mf.wanted_for_item(gid, mt, ikey)
            pieces, skip_seasons, skip_cards = _plan(rows, wanted)
            if not pieces:
                continue
            started = _now()
            if (mt, tmdb_id) in fetched:
                sets = fetched[(mt, tmdb_id)]
            else:
                ch = mediux_client.changes_after(_looked(gid, mt, ikey))
                if ch is None:
                    result["skipped_outage"] = True
                    break
                kind = "movie" if mt == "movie" else "show"
                cached = (mediux_client._read_cache(mt, tmdb_id, any_age=True)
                          or mediux_client._read_cache(kind, tmdb_id, any_age=True))
                if cached is not None and not mediux_client.title_changed(mt, tmdb_id, ch, title):
                    sets = cached  # nothing new on MediUX for it since the last look
                else:
                    if not full and asked >= _DAILY_LIMIT:
                        continue  # left for the next check (its last look stays as it was)
                    if asked:
                        time.sleep(_GAP)
                    asked += 1
                    sets = mediux_client.fetch_sets_now(mt, tmdb_id)
                    if sets is None:
                        result["skipped_outage"] = True
                        break
                fetched[(mt, tmdb_id)] = sets
            _set(gid, mt, ikey, looked_at=started)
            result["checked"] += 1
            best = mf.pick_ranked(sets or [], rk, pieces, fallback_popular=False)
            followed = {str(r.get("set_id")) for r in rows if r["status"] == "following"}
            if not best or str(best.get("set_id")) in followed or mr.rank_of(best.get("creator"), rk) >= rank:
                continue
            member = mf._member_for_group(gid, mt, tmdb_id)
            if not member:
                continue
            kept = mediux_gaps.choices_for(gid, mt, ikey)
            gaps = ({p: kept.get(p) or "server" for p in pieces if p in ("poster", "backdrop", "title_card")}
                    if kept else None)
            out = mf.import_set(member[0], member[1], mt, tmdb_id, None, str(best.get("set_id")), pieces,
                                any(bool(r.get("with_overlays")) for r in rows if r["status"] == "following"),
                                wait_missing=True, skip_seasons=skip_seasons or None, skip_cards=skip_cards or None,
                                **({"fill_gaps": gaps} if gaps is not None else {}))
            if out.get("sent") or out.get("waiting"):
                lib = library_name(group_id=gid, library_id=member[1], server_id=member[0])
                names = ", ".join(("title cards" if p == mf.TITLE_CARD else p.replace("_", " "))
                                  for p in out.get("sent") or [])
                old = mr.creator_label(creator, rk) or "the old set"
                result["updated"].append(Line(
                    f"{title}: switched to {mr.creator_label(best.get('creator'), rk)}'s set from {old}"
                    + (f", {names} sent" if names else ""), lib))
                logger.info("[MEDIUX_UPGRADE] %s: switched from %s's set %s to %s's set %s", title, creator or "?",
                            sid, best.get("creator") or "?", best.get("set_id"))
            result["errors"].extend(f"{title}: {e}" for e in (out.get("errors") or [])[:3])
        except Exception as e:
            result["errors"].append(f"{title}: {e}")
    result["asked"] = asked
    return result
