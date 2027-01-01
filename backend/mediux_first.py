"""MediUX first: a poster mode (v1.9.30).

A title in this mode takes each piece from the best-ranked creator in the
user's MediUX ranking (Settings → Artwork sources) that has it:

  - the show/movie poster and each season poster the servers have;
  - each episode's title card (TV).

A poster no ranked creator has is rendered with the library group's
auto-generate preset (the render Full mode would make), once. A title card
no ranked creator has keeps the server's image. Unranked creators are never
used. Later, when a better-ranked creator has a piece (or any ranked creator
has one that was a template render), it is sent and followed instead: the
"upgrade". Pieces can come from different creators meanwhile.

"mediux_overlay" draws the group's auto-generate preset's overlays on the
MediUX posters (as a follow with overlays does); "mediux" sends them as they
are. Template renders always look the way the preset makes them.

Each MediUX piece sent is an ordinary follow row (mediux_follow), so the
follow job keeps it up to date when the creator changes it. This module only
adds what to send where nothing is followed or a better creator exists.
`mediux_first_pieces` records where each poster came from (mediux, template,
or manual: changed by hand, never touched again until the mode is set again).

Runs: when a title enters the mode, when an automatic render reaches it
(poster_mode.gate: a webhook, auto-generate, a retry), after library scans
(new seasons and episodes; MediUX's cached sets only), and after the daily
follow check (upgrades). Never while MediUX can't be read: an outage never
falls back to a template.
"""
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from . import database as db

logger = logging.getLogger("simposter")

MODES = ("mediux", "mediux_overlay")
SOURCE = "mediux_first"
MEDIUX, TEMPLATE, MANUAL = "mediux", "template", "manual"
# v2.2.0: no creator has the piece, "If missing" keeps the server's poster, and
# the plan has overlays: they were drawn on the server's poster.
SERVER_OV = "server_overlays"
# Follow rows dropped for these reasons were the user's choice: leave the piece alone.
_USER_REASONS = ("Changed by hand", "Stopped by you")

_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_first_pieces (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
          "item_key TEXT NOT NULL, season_index INTEGER NOT NULL, source TEXT NOT NULL, updated_at TEXT, "
          "PRIMARY KEY (group_id, media_type, item_key, season_index))")

_timers: Dict[Tuple[str, str, int], threading.Timer] = {}
# v2.2.0: whether a waiting run is a library-wide sweep; a targeted call for the same title wins.
_sweeps: Dict[Tuple[str, str, int], bool] = {}
# v2.2.0: pieces sent again to add overlays, by preset (see _refresh).
_ov_tried: Set[Tuple[str, str, int, Optional[str]]] = set()
_timers_lock = threading.Lock()
_run_lock = threading.Lock()
_RETRY_SECONDS = 15 * 60
current_title = ""  # the title being worked on (the activity tray shows it)
# Set while the editor sets the mode (v1.9.35): the title waits for Apply
# instead of starting on its own.
_defer = threading.local()

_PENDING = ("CREATE TABLE IF NOT EXISTS mediux_first_pending (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
            "item_key TEXT NOT NULL, since TEXT, PRIMARY KEY (group_id, media_type, item_key))")


def deferring():
    """Context: mode changes inside wait for the editor's Apply."""
    import contextlib

    @contextlib.contextmanager
    def cm():
        _defer.on = True
        try:
            yield
        finally:
            _defer.on = False
    return cm()


def _set_pending(group_id: str, media_type: str, item_key: str, on: bool) -> None:
    with db.get_db() as conn:
        conn.execute(_PENDING)
        if on:
            conn.execute("INSERT OR REPLACE INTO mediux_first_pending VALUES (?,?,?,CURRENT_TIMESTAMP)",
                         (group_id, media_type, item_key))
        else:
            conn.execute("DELETE FROM mediux_first_pending WHERE group_id=? AND media_type=? AND item_key=?",
                         (group_id, media_type, item_key))


def release_pending() -> int:
    """v2.1.19: the editor no longer holds a MediUX plan until Apply. Titles
    still waiting from before are sent now. Returns how many were queued."""
    with db.get_db() as conn:
        conn.execute(_PENDING)
        rows = conn.execute("SELECT group_id, media_type, item_key FROM mediux_first_pending").fetchall()
    n = 0
    for gid, mt, ikey in rows:
        id_type, _, item_id = str(ikey).partition(":")
        tmdb = _tmdb_for(mt, id_type, item_id)
        tvdb = int(item_id) if id_type == "tvdb" and item_id.isdigit() else None
        if not tmdb:
            _set_pending(gid, mt, ikey, False)
            continue
        queue(gid, mt, tmdb, tvdb, delay=5.0, ask_mediux=True, applied=True)
        n += 1
    if n:
        logger.info("[MEDIUX_FIRST] %d title(s) that were waiting for Apply are being sent now", n)
    return n


def is_pending(group_id: str, media_type: str, item_key: str) -> bool:
    with db.get_db() as conn:
        conn.execute(_PENDING)
        return conn.execute("SELECT 1 FROM mediux_first_pending WHERE group_id=? AND media_type=? AND item_key=?",
                            (group_id, media_type, item_key)).fetchone() is not None

# Notification: what was sent, gathered over a quiet minute so a scan that
# touches several titles makes one message.
_notes: Dict[str, List[str]] = {"sent": [], "template": [], "errors": []}
_notes_lock = threading.Lock()
_notes_timer: Optional[threading.Timer] = None
_NOTES_QUIET_SECONDS = 60.0


def _note(title: str, out: Dict[str, Any], library: Optional[str] = None) -> None:
    """Gather one title's pieces for the summary; ``library`` is the name the
    notification lists them under (notify_lines.library_name)."""
    global _notes_timer
    from .notify_lines import Line
    with _notes_lock:
        _notes["sent"] += [Line(f"{title} {x}", library) for x in out["sent"]]
        _notes["template"] += [Line(f"{title} {x}", library) for x in out["template"]]
        _notes["errors"] += out["errors"]
        if _notes_timer is not None:
            _notes_timer.cancel()
        _notes_timer = threading.Timer(_NOTES_QUIET_SECONDS, flush_notifications)
        _notes_timer.daemon = True
        _notes_timer.start()


def flush_notifications() -> None:
    """Send the gathered summary now (Discord/Apprise, "MediUX following" toggles). Never raises."""
    global _notes_timer
    with _notes_lock:
        if _notes_timer is not None:
            _notes_timer.cancel()
            _notes_timer = None
        sent, templated, errors = _notes["sent"], _notes["template"], _notes["errors"]
        _notes["sent"], _notes["template"], _notes["errors"] = [], [], []
    if not sent and not templated:
        return
    try:
        from .api.notifications import send_mediux_first_notification
        send_mediux_first_notification(sent, templated, errors)
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Notification failed: %s", e)


# --- Where each poster came from ----------------------------------------------

def _pieces(group_id: str, media_type: str, item_key: str) -> Dict[int, str]:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        return {int(r[0]): r[1] for r in conn.execute(
            "SELECT season_index, source FROM mediux_first_pieces WHERE group_id=? AND media_type=? AND item_key=?",
            (group_id, media_type, item_key))}


def _new_copies(group_id: str, media_type: str, item_key: str, copies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Copies added to their server after this title's poster was sent, with no
    poster sent to them: a title removed and added again has a new id, and the
    poster counted as sent (v2.3.0-beta.21). Copies that were there at the time
    aren't included, so an update sends them nothing."""
    with db.get_db() as conn:
        conn.execute(_TABLE)
        row = conn.execute("SELECT CAST(strftime('%s', updated_at) AS INTEGER) FROM mediux_first_pieces WHERE group_id=? "
                           "AND media_type=? AND item_key=? AND season_index=-1 AND source IN (?,?,?)",
                           (group_id, media_type, item_key, MEDIUX, TEMPLATE, SERVER_OV)).fetchone()
        if not row or not row[0]:
            return []
        table = "tv_cache" if media_type == "tv" else "movie_cache"
        out = []
        for c in copies:
            a = conn.execute(f"SELECT added_at FROM {table} WHERE server_id=? AND rating_key=?",
                             (c["server_id"], str(c["rating_key"]))).fetchone()
            try:
                if a and int(float(a[0] or 0)) > int(row[0]):
                    out.append(c)
            except (TypeError, ValueError):
                continue
    return [c for c in out if not db.poster_already_sent(c["server_id"], str(c["rating_key"]))]


def _mark(group_id: str, media_type: str, item_key: str, season_index: int, source: str) -> None:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        conn.execute("INSERT OR REPLACE INTO mediux_first_pieces VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
                     (group_id, media_type, item_key, int(season_index), source))


def _forget(group_id: str, media_type: str, item_key: str) -> None:
    with db.get_db() as conn:
        conn.execute(_TABLE)
        conn.execute("DELETE FROM mediux_first_pieces WHERE group_id=? AND media_type=? AND item_key=?",
                     (group_id, media_type, item_key))


def start_over(group_id: str, media_type: str, item_key: str) -> None:
    """A plan picked by hand is sent now: earlier hand changes stop holding it
    back, and pieces that got "If missing" are made again, since that choice or
    the overlay design can be new."""
    _unpause(group_id, media_type, item_key)
    with db.get_db() as conn:
        conn.execute(_TABLE)
        conn.execute("DELETE FROM mediux_first_pieces WHERE group_id=? AND media_type=? AND item_key=? "
                     "AND source IN (?,?)", (group_id, media_type, item_key, TEMPLATE, SERVER_OV))


def on_manual(group_id: str, media_type: str, item_key: str, season_index: int) -> None:
    """The user sent this poster by hand (mediux_follow.on_history): keep it."""
    try:
        if season_index is None or season_index < -1:
            return
        if _pieces(group_id, media_type, item_key).get(int(season_index)) != MANUAL:
            _mark(group_id, media_type, item_key, int(season_index), MANUAL)
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Couldn't record a manual change: %s", e)


# --- Ids and modes --------------------------------------------------------------

def _tvdb_for(tmdb_id) -> Optional[int]:
    try:
        with db.get_db() as conn:
            r = conn.execute("SELECT tvdb_id FROM tv_cache WHERE tmdb_id=? AND tvdb_id IS NOT NULL LIMIT 1",
                             (int(tmdb_id),)).fetchone()
        return int(r[0]) if r else None
    except Exception:
        return None


def _tmdb_for(media_type: str, id_type: str, item_id: str) -> Optional[int]:
    if id_type == "tmdb":
        try:
            return int(item_id)
        except (TypeError, ValueError):
            return None
    try:
        with db.get_db() as conn:
            r = conn.execute("SELECT tmdb_id FROM tv_cache WHERE tvdb_id=? AND tmdb_id IS NOT NULL LIMIT 1",
                             (int(item_id),)).fetchone()
        return int(r[0]) if r else None
    except Exception:
        return None


def mode_of(group_id: str, media_type: str, tmdb_id, tvdb_id=None) -> str:
    from . import poster_mode
    if media_type == "tv" and not tvdb_id and tmdb_id:
        tvdb_id = _tvdb_for(tmdb_id)
    return poster_mode.effective(group_id, media_type, tmdb_id, tvdb_id)[0]


def is_on(group_id: str, media_type: str, tmdb_id, tvdb_id=None) -> bool:
    try:
        return mode_of(group_id, media_type, tmdb_id, tvdb_id) in MODES
    except Exception:
        return False


def titles() -> List[Tuple[str, str, str, str]]:
    """Every (group_id, media_type, id_type, item_id) whose mode is MediUX first."""
    marks = ",".join("?" * len(MODES))
    try:
        with db.get_db() as conn:
            rows = conn.execute(
                f"SELECT group_id, media_type, id_type, item_id FROM poster_modes WHERE manual_mode IN ({marks}) "
                f"OR (manual_mode IS NULL AND rule_mode IN ({marks}))", MODES + MODES).fetchall()
        return [(r[0], r[1], r[2], str(r[3])) for r in rows]
    except Exception:
        return []


def any_titles() -> bool:
    return bool(titles())


# --- Mode changes ---------------------------------------------------------------

def _unpause(group_id: str, media_type: str, ikey: str) -> None:
    """Forget the hand changes that hold pieces back (MANUAL marks, follows
    dropped by hand or by Stop)."""
    from . import mediux_follow as mf
    with db.get_db() as conn:
        conn.execute(_TABLE)
        conn.execute("DELETE FROM mediux_first_pieces WHERE group_id=? AND media_type=? AND item_key=? "
                     "AND source=?", (group_id, media_type, ikey, MANUAL))
        mf.ensure_tables()
        marks = ",".join("?" * len(_USER_REASONS))
        conn.execute(f"UPDATE mediux_follows SET status_reason='Before MediUX first' WHERE group_id=? "
                     f"AND media_type=? AND item_key=? AND status='dropped' AND status_reason IN ({marks})",
                     (group_id, media_type, ikey) + _USER_REASONS)
        # Title cards picked by hand stop holding the show's cards back (v1.9.63).
        conn.execute("UPDATE mediux_follows SET status_reason=NULL WHERE group_id=? AND media_type=? "
                     "AND item_key=? AND status='following' AND status_reason=?",
                     (group_id, media_type, ikey, mf.BY_HAND))


def paused_pieces(group_id: str, media_type: str, ikey: str) -> List[int]:
    """Posters you sent by hand, which MediUX leaves alone (-1 = the show/movie)."""
    return sorted(i for i, src in _pieces(group_id, media_type, ikey).items() if src == MANUAL)


def resume(group_id: str, media_type: str, tmdb_id: int, tvdb_id=None) -> bool:
    """The editor's "Resume plan": hand the paused pieces back to MediUX and send now."""
    from . import custom_posters
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    if not ikey or mode_of(group_id, media_type, tmdb_id, tvdb_id) not in MODES:
        return False
    _unpause(group_id, media_type, ikey)
    _set_pending(group_id, media_type, ikey, False)
    queue(group_id, media_type, int(tmdb_id), tvdb_id, delay=0.5, ask_mediux=True, applied=True)
    return True


def on_mode_change(group_id: str, media_type: str, id_type: str, item_id: str, new_mode: str) -> None:
    """poster_mode.on_mode_change(): start managing a title, or stop. Never raises."""
    try:
        from . import custom_posters, mediux_follow as mf
        tmdb_id = _tmdb_for(media_type, id_type, item_id)
        tvdb_id = int(item_id) if id_type == "tvdb" else None
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        if not ikey:
            return
        if new_mode in MODES:
            # Setting the mode means "manage this title": earlier hand changes no longer hold it back.
            _unpause(group_id, media_type, ikey)
            mf.schedule_check()
            if getattr(_defer, "on", False):
                # Set in the editor: nothing is sent until Apply MediUX first now.
                _set_pending(group_id, media_type, ikey, True)
                logger.debug("[MEDIUX_FIRST] %s %s: held until its picks are saved or applied", group_id, ikey)
                return
            _set_pending(group_id, media_type, ikey, False)
            if tmdb_id:
                queue(group_id, media_type, tmdb_id, tvdb_id, delay=2.0, ask_mediux=True)
            else:
                logger.info("[MEDIUX_FIRST] %s %s:%s has no TMDb id yet; MediUX first starts after the next scan",
                            group_id, id_type, item_id)
            return
        # Leaving the mode: what it sent stops being followed, so the new mode applies.
        _set_pending(group_id, media_type, ikey, False)
        sources = _pieces(group_id, media_type, ikey)
        if not sources:
            return
        dropped = 0
        for idx, src in sources.items():
            if src == MEDIUX:
                dropped += mf.drop(group_id, media_type, ikey, "poster", idx, reason="Poster mode changed")
        for r in mf.list_for_item(group_id, media_type, ikey):
            if r["piece"] == mf.TITLE_CARD and r["status"] == "following" \
                    and (r.get("status_reason") or "") != mf.BY_HAND:  # picked by hand: not ours
                dropped += mf.drop(group_id, media_type, ikey, mf.TITLE_CARD, r["season_index"],
                                   reason="Poster mode changed")
        _forget(group_id, media_type, ikey)
        logger.info("[MEDIUX_FIRST] %s %s is now %s; stopped following the %d piece(s) MediUX first sent",
                    group_id, ikey, new_mode, dropped)
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] Mode change handling failed for %s %s:%s: %s", group_id, id_type, item_id, e)


# --- Running --------------------------------------------------------------------

def queue(group_id: str, media_type: str, tmdb_id: int, tvdb_id=None, delay: float = 60.0,
          ask_mediux: bool = False, retry: bool = False, resend: bool = False, applied: bool = False,
          sweep: bool = False) -> None:
    """refresh() in the background after `delay` seconds; calls for the same
    title while one waits are merged. `retry`: once more 15 minutes later (a
    server can take a while to show a new season). `sweep`: part of a
    library-wide pass (see refresh); merged with a targeted call, it isn't."""
    k = (group_id, media_type, int(tmdb_id))
    with _timers_lock:
        if k in _timers and not resend:
            _sweeps[k] = _sweeps.get(k, True) and sweep
            return
        if k in _timers:  # a send asked for now replaces the check that was waiting
            _timers.pop(k).cancel()
        _sweeps[k] = sweep

        def run():
            with _timers_lock:
                _timers.pop(k, None)
                was_sweep = _sweeps.pop(k, sweep)
            with _run_lock:
                refresh(group_id, media_type, int(tmdb_id), tvdb_id, ask_mediux=ask_mediux, resend=resend,
                        applied=applied, sweep=was_sweep)
            if retry:
                queue(group_id, media_type, tmdb_id, tvdb_id, delay=_RETRY_SECONDS, ask_mediux=False,
                      sweep=was_sweep)

        t = threading.Timer(delay, run)
        t.daemon = True
        _timers[k] = t
    t.start()


def nudge(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
          tmdb_id=None, tvdb_id=None, sweep: bool = True) -> None:
    """An automatic render reached a MediUX first title (poster_mode.gate):
    look again in a minute and 15 minutes later. `sweep` unless the render was
    this title's own trigger (gate's `targeted`). Never raises."""
    try:
        from . import poster_mode
        res = poster_mode._resolve(server_id or "plex-1", str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        if not res:
            return
        group_id, media_type, (id_type, item_id) = res
        tmdb = _tmdb_for(media_type, id_type, item_id) or (int(tmdb_id) if tmdb_id else None)
        if tmdb:
            queue(group_id, media_type, tmdb, int(item_id) if id_type == "tvdb" else None, delay=60.0, retry=True,
                  sweep=sweep)
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] nudge failed for %s: %s", rating_key, e)


def after_scan() -> None:
    """End of a library scan: new seasons and episodes of MediUX first titles
    (and new episodes of shows with MediUX title cards, pr-116 edits)."""
    for group_id, media_type, id_type, item_id in titles():
        tmdb = _tmdb_for(media_type, id_type, item_id)
        if tmdb:
            queue(group_id, media_type, tmdb, int(item_id) if id_type == "tvdb" else None, delay=10.0, sweep=True)
    if card_titles():
        t = threading.Timer(15.0, _cards_after_scan)
        t.daemon = True
        t.start()


def _feed_changes(full: bool):
    """(changes, today) for the daily check: what MediUX's changed-sets feed
    shows since the last daily check (state first_feed_date). changes is
    None when the feed can't be read; on a full check it's an incomplete
    answer (every title read), without asking MediUX."""
    from datetime import date, timedelta
    from . import mediux_client, mediux_follow as mf
    today = mediux_client._utc_today()
    if full:
        return {"sets": set(), "entities": set(), "names": set(), "incomplete": True}, today
    last = mf._get_state("first_feed_date")
    try:
        since = date.fromisoformat(last) if last else today - timedelta(days=1)
    except ValueError:
        since = today - timedelta(days=1)
    if since < today - timedelta(days=mediux_client.FEED_DAYS - 1):
        return {"sets": set(), "entities": set(), "names": set(), "incomplete": True}, today
    return mediux_client.changes_since(since, today), today


def _ask(media_type: str, tmdb_id: int, changes: Dict[str, Any]) -> bool:
    """Read this title's sets from MediUX now? Only when the feed shows a
    change for it (or can't tell), or nothing is cached yet."""
    from . import mediux_client
    if mediux_client.title_changed(media_type, int(tmdb_id), changes):
        return True
    kind = "show" if media_type == "tv" else "movie"
    return mediux_client._read_cache(kind, int(tmdb_id), any_age=True) is None


def check_all(full: bool = False) -> Dict[str, int]:
    """After the follow check: look for better-ranked creators. MediUX asks
    apps to sync from its feeds rather than check every title, so a title's
    sets are read from MediUX only when the changed-sets feed since the last
    daily check has a set for it (or can't tell, or nothing is cached); the
    others are worked out from the sets cached before (a ranking change still
    upgrades them). The weekly full check reads every title (MediUX's 24 h
    cache), at most one a second, so removed sets are noticed. Never raises."""
    from . import mediux_follow as mf
    out = {"titles": 0, "sent": 0, "asked": 0}
    stopped = False
    fresh: Set[Tuple[str, int]] = set()
    feed: Dict[str, Any] = {}  # read when the first title needs it

    def changes() -> Optional[Dict[str, Any]]:
        if "changes" not in feed:
            try:
                feed["changes"], feed["today"] = _feed_changes(full)
            except Exception as e:
                logger.warning("[MEDIUX_FIRST] Changed-sets feed failed: %s", e)
                feed["changes"], feed["today"] = None, None
        return feed["changes"]

    def ask_for(media_type: str, tmdb) -> Optional[bool]:
        """ask_mediux for refresh(): the full check reads through MediUX's
        24 h cache as before; the daily check reads a title the feed points
        to fresh, once, then works from the cache. None: MediUX is down."""
        from . import mediux_client
        if full:
            if out["asked"]:
                time.sleep(1.0)
            out["asked"] += 1
            return True
        kind = "show" if media_type == "tv" else "movie"
        if (kind, int(tmdb)) in fresh:
            return False
        ch = changes()
        if ch is None:
            return None  # MediUX is down: try again next run
        if not _ask(media_type, tmdb, ch):
            return False
        if out["asked"]:
            time.sleep(1.0)
        out["asked"] += 1
        if mediux_client.fetch_sets_now(kind, int(tmdb)) is None:
            return None
        fresh.add((kind, int(tmdb)))
        return False

    for group_id, media_type, id_type, item_id in titles():
        tmdb = _tmdb_for(media_type, id_type, item_id)
        if not tmdb:
            continue
        ask = ask_for(media_type, tmdb)
        if ask is None:
            stopped = True
            break
        with _run_lock:
            res = refresh(group_id, media_type, tmdb, int(item_id) if id_type == "tvdb" else None, ask_mediux=ask,
                          sweep=True)
        if res.get("skipped") in ("MediUX can't be read", MEDIUX_OFF):
            stopped = True
            break
        out["titles"] += 1
        out["sent"] += len(res["sent"])
    for group_id, _ikey, tmdb, tvdb in ([] if stopped else card_titles()):
        if is_on(group_id, "tv", tmdb, tvdb):
            continue  # MediUX first does its title cards itself
        ask = ask_for("tv", tmdb)
        if ask is None:
            stopped = True
            break
        with _run_lock:
            res = refresh_cards(group_id, tmdb, tvdb, ask_mediux=ask)
        if res["state"] != "done":
            continue
        out["titles"] += 1
        out["sent"] += len(res["sent"])
    for fn, rows in ([] if stopped else ((refresh_backdrop, backdrop_titles()), (refresh_thumb, thumb_titles()))):
        if stopped:
            break
        for group_id, media_type, ikey, tmdb, tvdb in rows:
            if is_on(group_id, media_type, tmdb, tvdb):
                continue  # MediUX first does its backdrop and thumb art itself
            ask = ask_for(media_type, tmdb)
            if ask is None:
                stopped = True
                break
            with _run_lock:
                res = fn(group_id, media_type, tmdb, tvdb, ask_mediux=ask)
            if res["state"] == "skipped" and not res["errors"]:
                continue
            out["titles"] += 1
            out["sent"] += len(res["sent"])
    if not stopped and not full and feed.get("today"):
        try:
            mf._set_state("first_feed_date", feed["today"].isoformat())
        except Exception as e:
            logger.debug("[MEDIUX_FIRST] state save failed: %s", e)
    if out["titles"]:
        logger.info("[MEDIUX_FIRST] %s check: %d title(s), %d read from MediUX, %d upgrade(s) sent",
                    "Full" if full else "Daily", out["titles"], out["asked"], out["sent"])
    flush_notifications()
    return out


# --- Overlays (MediUX first with overlays) -------------------------------------

_OV_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_first_overlay (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
             "item_key TEXT NOT NULL, template_id TEXT NOT NULL, preset_id TEXT NOT NULL, updated_at TEXT, "
             "PRIMARY KEY (group_id, media_type, item_key))")

OVERLAY_SOURCES = {
    "chosen": "picked for this title",
    "rule": "this title's MediUX rule",
    "library": "this library's MediUX overlay design",
    "auto_generate": "this library's design",
    "last_drawn": "the design last drawn on it",
    "last_sent": "the design it was last sent with",
}


def set_overlay_preset(group_id: str, media_type: str, item_key: str, template_id: str, preset_id: str) -> None:
    with db.get_db() as conn:
        conn.execute(_OV_TABLE)
        conn.execute("INSERT OR REPLACE INTO mediux_first_overlay VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
                     (group_id, media_type, item_key, template_id or "uniformlogo", preset_id))


def _chosen_overlay(group_id: str, media_type: str, item_key: str) -> Optional[Dict[str, str]]:
    with db.get_db() as conn:
        conn.execute(_OV_TABLE)
        r = conn.execute("SELECT template_id, preset_id FROM mediux_first_overlay WHERE group_id=? AND media_type=? "
                         "AND item_key=?", (group_id, media_type, item_key)).fetchone()
    return {"template_id": r[0], "preset_id": r[1]} if r else None


def library_overlay(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, str]]:
    """The library group's preset for overlays on MediUX posters
    (LibraryGroup.mediuxOverlayPresetId, set by the poster setup guide,
    v1.9.47), else None. Never raises."""
    if not library_id:
        return None
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id, str(library_id), media_type) or {}
        if g.get("mediuxOverlayPresetId"):
            return {"template_id": g.get("mediuxOverlayTemplateId") or "uniformlogo",
                    "preset_id": g["mediuxOverlayPresetId"]}
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Library overlay lookup failed: %s", e)
    return None


def overlay_preset(group_id: str, media_type: str, item_key: str, server_id: str, library_id: Optional[str],
                   rating_key: Optional[str], tmdb_id) -> Optional[Dict[str, Any]]:
    """Whose overlays MediUX first with overlays draws: the preset picked for
    this title in the editor, else its MediUX + overlays rule's, else the
    library's MediUX overlay preset, else the library's auto-generate preset, else the
    preset last drawn on the title, else the one it was last sent with. The
    first of those that has overlays; None when none has any.
    {template_id, preset_id, preset_name, source}."""
    from . import overlay_only
    cands: List[Tuple[str, Optional[Dict[str, Any]]]] = []
    try:
        cands.append(("chosen", _chosen_overlay(group_id, media_type, item_key)))
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Overlay choice lookup failed: %s", e)
    try:  # pr-116 edits: a MediUX + overlays rule's own overlay preset
        from . import piece_plan
        rule = piece_plan.title_rule(server_id, str(rating_key or ""), library_id, media_type == "tv", tmdb_id)
        if rule and rule.get("mode") == "mediux_overlay" and rule.get("overlayPresetId"):
            cands.append(("rule", {"template_id": rule.get("overlayTemplateId") or "uniformlogo",
                                   "preset_id": rule["overlayPresetId"]}))
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Rule overlay lookup failed: %s", e)
    cands.append(("library", library_overlay(server_id, library_id, media_type)))
    cands.append(("auto_generate", overlay_only.overlay_design_preset(server_id, library_id, media_type)))
    if rating_key:
        try:
            st = db.get_overlay_state(server_id, str(rating_key), None) or {}
            cands.append(("last_drawn", {"template_id": st.get("template_id"), "preset_id": st.get("preset_id")}))
        except Exception:
            pass
    try:
        cands.append(("last_sent", db.get_last_plex_send_preset(media_type, tmdb_id)))
    except Exception:
        pass
    for source, c in cands:
        if not c or not c.get("preset_id"):
            continue
        template_id = c.get("template_id") or "uniformlogo"
        ids, _below = overlay_only._overlay_lists(template_id, c["preset_id"], None, None)
        if ids or overlay_only._legacy_overlay(template_id, c["preset_id"]):
            return {"template_id": template_id, "preset_id": c["preset_id"], "source": source,
                    "preset_name": overlay_only.preset_name(template_id, c["preset_id"])}
    return None


# --- The work -------------------------------------------------------------------

def _poster_entry(s: Dict[str, Any], idx: int) -> Optional[Dict[str, Any]]:
    if idx < 0:
        return s.get("poster") or None
    sp = s.get("season_posters") or {}
    return sp.get(idx) or sp.get(str(idx)) or None


def _card_entry(s: Dict[str, Any], season: int, episode: int) -> Optional[Dict[str, Any]]:
    cards = s.get("title_cards") or {}
    eps = cards.get(season) or cards.get(str(season)) or {}
    return eps.get(episode) or eps.get(str(episode)) or None


def _held_back(row: Optional[Dict[str, Any]]) -> bool:
    return bool(row) and row["status"] == "dropped" and (row.get("status_reason") or "") in _USER_REASONS


MEDIUX_OFF = "MediUX is off"


def _sets(media_type: str, tmdb_id: int, ask_mediux: bool) -> Optional[List[Dict[str, Any]]]:
    from . import mediux_client
    kind = "show" if media_type == "tv" else "movie"
    if not ask_mediux:
        cached = mediux_client._read_cache(kind, int(tmdb_id), any_age=True)
        if cached is not None:
            return cached
    return mediux_client._get_sets(kind, int(tmdb_id), strict=True)


def refresh(group_id: str, media_type: str, tmdb_id: int, tvdb_id=None, ask_mediux: bool = False,
            resend: bool = False, applied: bool = False, sweep: bool = False) -> Dict[str, Any]:
    """Fill and upgrade one MediUX first title. Never raises.
    `sweep` (v2.2.0): a library-wide pass (the daily or weekly check, the pass
    after a scan). It keeps the older fallbacks, so titles that got nothing
    before this update wait for their own trigger (a webhook, a plan change,
    Fix) instead of all being sent at once.
    Returns {sent: [...], template: [...], errors: [...], skipped: reason}."""
    global current_title
    out: Dict[str, Any] = {"sent": [], "template": [], "errors": [], "skipped": ""}
    try:
        _refresh(group_id, media_type, int(tmdb_id), tvdb_id, ask_mediux, out, resend, applied, sweep)
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] %s tmdb %s failed: %s", media_type, tmdb_id, e)
        out["errors"].append(str(e))
    finally:
        current_title = ""
        _remember_run(group_id, media_type, int(tmdb_id), out)
    return out


# How the last look at a title ended, so its page can say so (v2.3.0-beta.10).
_runs: Dict[Tuple[str, str, int], Dict[str, Any]] = {}


def _remember_run(group_id: str, media_type: str, tmdb_id: int, out: Dict[str, Any]) -> None:
    k = (group_id, media_type, tmdb_id)
    if out["skipped"] == MEDIUX_OFF:
        text = "MediUX is off in Settings, Artwork sources"
    elif out["errors"] or out["skipped"]:
        text = out["errors"][0] if out["errors"] else out["skipped"]
    else:
        text = "" if out["sent"] or out["template"] else "The server already has what this plan gives"
    n = (_runs.pop(k, None) or {"n": 0})["n"] + 1
    _runs[k] = {"n": n, "text": text}
    while len(_runs) > 500:
        _runs.pop(next(iter(_runs)))


def last_run(group_id: str, media_type: str, tmdb_id) -> Optional[Dict[str, Any]]:
    """{n: how many looks since the app started, text: why nothing was sent, or ""}."""
    return _runs.get((group_id, media_type, int(tmdb_id))) if tmdb_id else None


def _refresh(group_id, media_type, tmdb_id, tvdb_id, ask_mediux, out, resend: bool = False,
             applied: bool = False, sweep: bool = False) -> None:
    from . import custom_posters, mediux_ranking as mr, mediux_follow as mf, overlay_only
    is_tv = media_type == "tv"
    if is_tv and not tvdb_id:
        tvdb_id = _tvdb_for(tmdb_id)
    mode = mode_of(group_id, media_type, tmdb_id, tvdb_id)
    if mode not in MODES:
        out["skipped"] = "not MediUX first"
        return
    pkey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    if pkey and is_pending(group_id, media_type, pkey):
        if not applied:
            out["skipped"] = "waiting for Apply"
            return
        _set_pending(group_id, media_type, pkey, False)
    member = mf._member_for_group(group_id, media_type, tmdb_id)
    if not member:
        out["skipped"] = "not in the library"
        return
    _gid, copies = mf._copies(member[0], member[1], media_type, tmdb_id, tvdb_id)
    if not copies:
        out["skipped"] = "not in the library"
        return
    from . import mediux_client
    if not mediux_client.is_enabled():
        out["skipped"] = MEDIUX_OFF
        logger.info("[MEDIUX_FIRST] tmdb %s: MediUX is off in Settings > Artwork sources; leaving the poster as it is", tmdb_id)
        return
    sets = _sets(media_type, tmdb_id, ask_mediux)
    if sets is None:
        out["skipped"] = "MediUX can't be read"
        logger.info("[MEDIUX_FIRST] tmdb %s: MediUX can't be read; trying again later (no template fallback)", tmdb_id)
        return
    global current_title
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    title = copies[0].get("title") or ikey
    current_title = title
    year = copies[0].get("year")
    rk = mr.ranking()
    ranked = mr.auto_pick_sets(sets, rk)
    follows = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(group_id, media_type, ikey)}
    sources = _pieces(group_id, media_type, ikey)

    # v1.9.104: season posters apart from the show poster (piece_plan.py).
    from . import piece_plan, poster_mode as _pm, design_preset as _dp
    _title_rule = piece_plan._rule_for_key(group_id, media_type, _pm.item_key(media_type, tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id)))
    season_pick = (piece_plan.season_for_key(group_id, _pm.item_key(media_type, tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id)),
                                             member[0], member[1], _dp.mediux_fallback(member[0], member[1], media_type, _title_rule,
                                                                                         legacy_unset=sweep, group_id=group_id,
                                                                                         item_key=ikey))
                   if is_tv else {"source": "series"})
    design_seasons: List[int] = []
    wanted = [-1]
    if is_tv and season_pick["source"] != "server":
        try:
            wanted += sorted(custom_posters._season_keys(copies[0]))
        except Exception as e:
            out["errors"].append(f"seasons: {e}")
    send: Dict[str, Dict[int, Dict[str, Any]]] = {}
    set_by_id: Dict[str, Dict[str, Any]] = {}
    need_template: List[int] = []
    plan = title_plan(member[0], member[1], media_type)
    # pr-116 edits: a rule can take the backdrop or thumb art From MediUX, or
    # turn the backdrop off ("Send it" keeps the library's source).
    _rule_ov = piece_plan.extras(None, "", None, is_tv, rule=_title_rule)
    if _rule_ov.get("backdrop_source") == "mediux":
        want_backdrop = True
    elif _rule_ov["backdrop"] is not None:
        want_backdrop = bool(_rule_ov["backdrop"] and plan["source_mediux"])
    else:
        want_backdrop = plan["backdrop"]
    want_thumb = _rule_ov.get("thumb_source") == "mediux"
    # Keep pieces from one creator when possible (v1.9.94): the set with the
    # most pieces this title needs leads; the rest are filled by rank.
    preferred = (_preferred(ranked, [i for i in wanted if i < 0 or season_pick["source"] != "design"], want_backdrop, is_tv)
                 if plan["one_creator"] else None)
    with_overlays = mode == "mediux_overlay"
    # v2.2.0: a targeted run sends a piece that went out without overlays (no
    # overlay preset then) again once a preset with overlays is there.
    ov_now = (overlay_preset(group_id, media_type, ikey, copies[0]["server_id"], copies[0].get("library_id"),
                             copies[0].get("rating_key"), tmdb_id) if with_overlays and not sweep else None)
    new_copies = _new_copies(group_id, media_type, ikey, copies)
    target = new_copies[0] if new_copies else copies[0]
    again = resend or bool(new_copies)
    for idx in wanted:
        row = follows.get(("poster", idx))
        if _held_back(row) or sources.get(idx) == MANUAL:
            continue
        if idx >= 0 and season_pick["source"] == "design":
            if again or sources.get(idx) != TEMPLATE:
                design_seasons.append(idx)
            continue
        cur = mr.rank_of(row["creator"], rk) if row and row["status"] == "following" else None
        best = _pick(ranked, preferred, lambda s: _poster_entry(s, idx))
        # v2.3.0-beta.21: asked for (Fix, Preview and send), a followed poster goes
        # out again whoever started the follow: an import follows a set without
        # a row in mediux_first_pieces, and Fix then sent nothing. From the set
        # that's followed, unless a better one is there now.
        if again and row and row["status"] == "following" and not (best and _better(row, best[0], rk, preferred)):
            own = next((s for s in sets if str(s.get("set_id")) == str(row["set_id"]) and _poster_entry(s, idx)), None)
            if own:
                sid = str(own["set_id"])
                send.setdefault(sid, {})[idx] = _poster_entry(own, idx)
                set_by_id[sid] = own
                continue
        if best:
            # resend: the overlays changed, so the current MediUX pieces go out again.
            add_overlays = (ov_now is not None and sources.get(idx) == MEDIUX and row is not None
                            and row.get("status") == "following" and not row.get("with_overlays")
                            and (group_id, ikey, idx, ov_now.get("preset_id")) not in _ov_tried)
            if add_overlays:
                # Tried once per preset (until a restart), so a failed send isn't repeated every run.
                _ov_tried.add((group_id, ikey, idx, ov_now.get("preset_id")))
            if _better(row, best[0], rk, preferred) or ((again or add_overlays) and sources.get(idx) == MEDIUX):
                sid = str(best[0].get("set_id"))
                send.setdefault(sid, {})[idx] = best[1]
                set_by_id[sid] = best[0]
        elif cur is None and (again or sources.get(idx) not in (TEMPLATE, SERVER_OV)):
            need_template.append(idx)

    from . import design_preset
    preset = design_preset.mediux_fallback(member[0], member[1], media_type, _title_rule, legacy_unset=sweep,
                                           group_id=group_id, item_key=ikey)
    ov = None
    send_overlays = with_overlays
    if ov_now is not None:
        ov = ov_now
    elif with_overlays and (send or (need_template and not (preset and preset.get("preset_id")))):
        ov = overlay_preset(group_id, media_type, ikey, copies[0]["server_id"], copies[0].get("library_id"),
                            copies[0].get("rating_key"), tmdb_id)
    if with_overlays and send and not ov:
        if sweep:
            out["errors"].append("no overlays to draw: pick a design with overlays in the editor (the auto pick "
                                 "note) or set a design in Settings, Library groups")
            send = {}
        else:
            # v2.2.0: send the MediUX poster all the same, and say why it has no overlays.
            send_overlays = False
            out["errors"].append("sent without overlays: no design with overlays (pick one in the editor or in "
                                 "Settings, Library groups)")
    # A run takes a while (downloads, overlays, cards). If the title stops
    # being MediUX first meanwhile (Import + follow in the title window, a new
    # plan), stop before the next step instead of sending over it (v1.9.64).
    def still_on() -> bool:
        if mode_of(group_id, media_type, tmdb_id, tvdb_id) in MODES:
            return True
        if not out.get("skipped"):
            out["skipped"] = "plan changed while sending"
            logger.info("[MEDIUX_FIRST] %s: no longer MediUX first; stopped sending", title)
        return False

    for sid, entries in send.items():
        if not still_on():
            break
        creator = set_by_id[sid].get("creator") or ""
        sent: List[str] = []
        errors: List[str] = []
        mf._import_posters(group_id, media_type, tmdb_id, tvdb_id, ikey, copies, entries, sid, creator,
                           send_overlays, title, year, sent, errors, set_mode=False,
                           overlay_preset=ov if send_overlays else None)
        out["errors"].extend(errors)
        now = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(group_id, media_type, ikey)}
        for idx in entries:
            r = now.get(("poster", idx))
            if r and r["status"] == "following" and str(r["set_id"]) == sid:
                _mark(group_id, media_type, ikey, idx, MEDIUX)
                out["sent"].append(f"{_label(idx)} from {mr.creator_label(creator, rk) or creator}")

    if need_template and still_on():
        if (not preset or not preset.get("preset_id")) and with_overlays and ov and not sweep:
            # v2.2.0: "If missing" keeps the server's poster, but the plan has
            # overlays: draw them on the server's poster (once; marked).
            c0 = target
            seasons_ov = [i for i in need_template if i >= 0]
            res = overlay_only.apply_for_title(c0["server_id"], str(c0["rating_key"]), c0.get("library_id"), is_tv,
                                               ov.get("template_id") or "uniformlogo", ov["preset_id"], SOURCE,
                                               include_series=-1 in need_template, include_seasons=bool(seasons_ov),
                                               affected_seasons=seasons_ov or None, tmdb_id=tmdb_id, tvdb_id=tvdb_id,
                                               title_hint=title, year_hint=year) or {}
            # Only pieces that were drawn are marked; the others are tried again next time.
            ok = {(-1 if r.get("season_index") is None else int(r["season_index"]))
                  for r in res.get("results") or [] if r.get("status") == "ok"}
            done = [i for i in need_template if i in ok]
            for idx in done:
                _mark(group_id, media_type, ikey, idx, SERVER_OV)
            if done:
                out["template"] = [f"{_label(i)} (overlays on the server's poster)" for i in done]
            if len(done) < len(need_template):
                out["errors"].append("couldn't draw the overlays on the server's "
                                     + ", ".join(_label(i) for i in need_template if i not in done))
        elif not preset or not preset.get("preset_id"):
            out["errors"].append("no auto-generate design for this library, so there's no design to fall back to")
        else:
            _render_template(target, media_type, preset, need_template)
            out["template"] = [_label(i) for i in need_template]
            for idx in need_template:
                _mark(group_id, media_type, ikey, idx, TEMPLATE)

    if design_seasons and still_on():
        _render_template(target, media_type, season_pick, design_seasons)
        for idx in design_seasons:
            mf.drop(group_id, media_type, ikey, "poster", idx, reason="Season posters are Simposter design")
            _mark(group_id, media_type, ikey, idx, TEMPLATE)
        out["template"] = (out.get("template") or []) + [_label(i) for i in design_seasons]

    if is_tv and still_on():
        # With no creators ranked, title cards come from the most popular set
        # that has them, not only the poster's set (v1.9.141).
        card_sets = ranked if rk else mr.auto_pick_card_sets(sets, rk)
        _fill_cards(group_id, member, tmdb_id, tvdb_id, card_sets, rk, follows, out, still_on, preferred)

    # The backdrop from MediUX (v1.9.94), when the library's plan says so.
    backdrop_state = None
    if want_backdrop and still_on():
        backdrop_state = _fill_backdrop(group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out)
    thumb_state = None
    if want_thumb and still_on():
        thumb_state = _fill_thumb(group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out)

    # Backdrop / thumb art for MediUX titles, once (v1.9.92, Automatic sends).
    if still_on():
        try:
            from . import auto_extras
            c0 = copies[0]
            auto_extras.send_after(c0["server_id"], str(c0["rating_key"]), c0.get("library_id"), is_tv,
                                   (preset or {}).get("template_id"), (preset or {}).get("preset_id"), source=SOURCE,
                                   mediux_backdrop=backdrop_state, mediux_thumb=thumb_state)
        except Exception as e:
            logger.debug("[MEDIUX_FIRST] %s: extras failed: %s", title, e)

    if out["sent"] or out["template"]:
        _note(title, out, _library(group_id, copies[0]))
    if out["sent"] or out["template"] or out["errors"]:
        logger.info("[MEDIUX_FIRST] %s: %s%s%s", title,
                    ("sent " + ", ".join(out["sent"])) if out["sent"] else "nothing new from MediUX",
                    ("; rendered with %s:%s: %s" % ((preset or {}).get("template_id"), (preset or {}).get("preset_id"),
                                                     ", ".join(out["template"]))) if out["template"] else "",
                    ("; " + "; ".join(out["errors"][:3])) if out["errors"] else "")


def _library(group_id: str, copy: Optional[Dict[str, Any]]) -> Optional[str]:
    """The library name the notification lists a title under."""
    from .notify_lines import library_name
    copy = copy or {}
    return library_name(group_id=group_id, library_id=copy.get("library_id"), server_id=copy.get("server_id"))


def _label(idx: int) -> str:
    return "poster" if idx < 0 else "Specials" if idx == 0 else f"season {idx}"


def _render_template(copy: Dict[str, Any], media_type: str, preset: Dict[str, Any], idxs: List[int]) -> None:
    """The render Full mode would make, for these pieces only (the normal webhook pipeline)."""
    from .api.webhooks import process_webhook_poster_generation
    is_tv = media_type == "tv"
    common = dict(rating_key=str(copy["rating_key"]), template_id=preset.get("template_id") or "uniformlogo",
                  preset_id=preset["preset_id"], auto_send=True, auto_labels=[], library_id=copy.get("library_id"),
                  is_tv=is_tv, server_id=copy["server_id"], source=SOURCE, mode_checked=True,
                  # The preset was already chosen here (the library's, or the season
                  # design pick); don't let the webhook path swap it for another.
                  preset_resolved=True)
    if -1 in idxs:
        process_webhook_poster_generation(include_seasons=False, affected_seasons=None, **common)
    seasons = [i for i in idxs if i >= 0]
    if is_tv and seasons:
        process_webhook_poster_generation(include_seasons=True, affected_seasons=seasons, **common)


_LIBRARY = object()


def _fill_cards(group_id, member, tmdb_id, tvdb_id, ranked, rk, follows, out, still_on=None,
                preferred: Optional[str] = None, fallback: Any = _LIBRARY) -> None:
    """Title cards: each episode on the servers from the best-ranked creator
    that has one. `fallback`: the preset for episodes no ranked creator has
    (None: the server keeps its own); by default the library's (or the rule's)."""
    from . import mediux_follow as mf, mediux_ranking as mr, title_cards as tc, set_fallbacks
    # v1.9.104: the title's rule can turn title cards off or name its own preset.
    from . import piece_plan, poster_mode as _pm
    ov = piece_plan.extras_for_key(group_id, "tv", _pm.item_key("tv", tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id)))
    if ov["cards"] is False:
        return
    if fallback is _LIBRARY:
        card_preset = set_fallbacks.card_preset(member[0], member[1], ov["card_preset_id"])  # v1.9.91
    else:
        card_preset = set_fallbacks.card_preset(member[0], member[1], fallback) if fallback else None
    if not card_preset and not any(s.get("title_cards") for s in ranked):
        return
    # Title cards picked by hand in the title window (v1.9.63) are the user's
    # choice: MediUX first leaves the show's title cards alone.
    if any(p == tc.TITLE_CARD and r["status"] == "following" and (r.get("status_reason") or "") == mf.BY_HAND
           for (p, _i), r in follows.items()):
        return
    try:
        _g, _copies, able = tc._able_copies(member[0], member[1], tmdb_id, tvdb_id)
    except Exception as e:
        out["errors"].append(f"title cards: {e}")
        return
    have: Set[Tuple[int, int]] = set()
    eps_by_copy: Dict[str, List[dict]] = {}
    for c in able:
        try:
            eps_by_copy[c["server_id"]] = tc.episodes(c["server_id"], c["rating_key"])
            have |= {(int(e["season"]), int(e["episode"])) for e in eps_by_copy[c["server_id"]]}
        except Exception as e:
            out["errors"].append(f"episodes on {c['server_id']}: {e}")
    by_set: Dict[str, Tuple[Dict[str, Any], Set[Tuple[int, int]]]] = {}
    no_card: Set[Tuple[int, int]] = set()
    for sn, en in sorted(have):
        row = follows.get((tc.TITLE_CARD, tc.follow_index(sn, en)))
        if _held_back(row):
            continue
        best = _pick(ranked, preferred, lambda s: _card_entry(s, sn, en))
        if best:
            if _better(row, best[0], rk, preferred):
                by_set.setdefault(str(best[0].get("set_id")), (best[0], set()))[1].add((sn, en))
        elif row is None and sn > 0:
            no_card.add((sn, en))
    for sid, (s, pairs) in by_set.items():
        if still_on and not still_on():
            return
        res = tc.import_cards(member[0], member[1], tmdb_id, tvdb_id, sid, only=pairs, set_entry=s, log_empty=False,
                              source="mediux_first")
        if res["sent"]:
            out["sent"].append(f"{res['sent']} title card{'s' if res['sent'] != 1 else ''} from "
                               f"{mr.creator_label(s.get('creator'), rk) or '?'}")
        out["errors"].extend(f"title cards: {e}" for e in res["errors"][:3])
    # No ranked creator has these cards: the library's title card fallback
    # preset, made once; a creator's card replaces it when one posts.
    if card_preset and no_card and (not still_on or still_on()):
        from . import custom_posters
        ikey = custom_posters._item_key("tv", tmdb_id, tvdb_id)
        set_fallbacks.make_cards(group_id, member[0], member[1], tmdb_id, tvdb_id, ikey, card_preset, no_card,
                                 able, eps_by_copy, out, "no ranked creator has them", SOURCE)


# --- Choosing pieces (v1.9.94) -----------------------------------------------------

def title_plan(server_id: str, library_id: Optional[str], media_type: str) -> Dict[str, Any]:
    """What the library's artwork plan asks of MediUX beyond posters and title
    cards: backdrop (MediUX backdrops for MediUX titles, with the automatic
    backdrop switch on), backdrop_any (MediUX backdrops for every title),
    waiting ("tmdb" | "server") and one_creator."""
    g: Dict[str, Any] = {}
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id or "plex-1", str(library_id or ""), media_type) or {}
    except Exception:
        pass
    on = g.get("backdropSource") == "mediux"
    return {"source_mediux": on,
            "backdrop": on and bool(g.get("mediuxSendBackdrop")),
            "backdrop_any": on and bool(g.get("autoSendBackdrop")),
            "waiting": "server" if g.get("backdropWaiting") == "server" else "tmdb",
            "one_creator": bool(g.get("mediuxOneCreator"))}


def _preferred(ranked: List[Dict[str, Any]], wanted: List[int], backdrop: bool, cards: bool) -> Optional[str]:
    """The set with the most of the pieces this title needs (the show or movie
    poster, each season poster, the backdrop, title cards); ties go to the
    better-ranked creator. None when no ranked set has any."""
    best, best_n = None, 0
    for s in ranked:  # best rank first, so a tie keeps the earlier one
        n = sum(1 for i in wanted if _poster_entry(s, i))
        n += 1 if backdrop and s.get("backdrop") else 0
        n += 1 if cards and s.get("title_cards") else 0
        if n > best_n:
            best, best_n = str(s.get("set_id")), n
    return best


def _pick(ranked: List[Dict[str, Any]], preferred: Optional[str], entry_of) -> Optional[Tuple[Dict[str, Any], Any]]:
    """(set, entry) for one piece: the preferred set when it has it, else the
    best-ranked set that does."""
    if preferred:
        for s in ranked:
            if str(s.get("set_id")) == preferred:
                e = entry_of(s)
                if e:
                    return s, e
                break
    for s in ranked:
        e = entry_of(s)
        if e:
            return s, e
    return None


def _better(row: Optional[Dict[str, Any]], s: Dict[str, Any], rk, preferred: Optional[str]) -> bool:
    """Send set `s`'s piece over what the title follows now? Always when it
    follows nothing; by rank normally; with one creator preferred, whenever
    the chosen set is a different one."""
    from . import mediux_ranking as mr
    if not row or row["status"] != "following":
        return True
    if preferred:
        return str(row["set_id"]) != str(s.get("set_id"))
    return mr.rank_of(s.get("creator"), rk) < mr.rank_of(row["creator"], rk)


def _fill_backdrop(group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out) -> str:
    """The backdrop from the best-ranked creator that has one, followed.
    Returns "sent", "kept" (it follows the right one already), "held" (you
    changed it by hand), "none" (no ranked creator has one) or "failed"."""
    return _fill_art("backdrop", group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out)


def _fill_thumb(group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out) -> str:
    """The thumb art from the best-ranked creator that has one, followed
    (pr-116 edits). Like _fill_backdrop; "none" too when no server here takes
    thumb art (Jellyfin and Emby only), so the library's choice goes out."""
    from . import mediux_follow as mf
    if not any(mf._server_type(c["server_id"]) in mf._PIECE_SERVERS["thumb"] for c in copies):
        return "none"
    return _fill_art("thumb", group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out)


def _fill_art(piece, group_id, media_type, ikey, copies, ranked, rk, follows, preferred, title, out) -> str:
    from . import mediux_follow as mf
    row = follows.get((piece, -1))
    if _held_back(row):
        return "held"
    best = _pick(ranked, preferred, lambda s: s.get(piece))
    if not best:
        return "kept" if row and row["status"] == "following" else "none"
    s, entry = best
    if not _better(row, s, rk, preferred):
        return "kept"
    sid, creator = str(s.get("set_id")), s.get("creator") or ""
    sent: List[str] = []
    skipped: List[Dict[str, str]] = []
    errors: List[str] = []
    ok = mf._import_art(group_id, media_type, ikey, copies, piece, entry, sid, creator, title,
                        sent, skipped, errors)
    out["errors"].extend(errors)
    if ok:
        from . import mediux_ranking as mr
        what = "thumb art" if piece == "thumb" else piece
        out["sent"].append(f"{what} from {mr.creator_label(creator, rk) or creator}")
        return "sent"
    return "failed"


# --- MediUX backdrops for titles that aren't MediUX first (v1.9.94) -------------

_BD_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_backdrop_titles (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
             "item_key TEXT NOT NULL, tmdb_id INTEGER NOT NULL, tvdb_id INTEGER, "
             "PRIMARY KEY (group_id, media_type, item_key))")


def _bd_remember(group_id: str, media_type: str, ikey: str, tmdb_id: int, tvdb_id, on: bool) -> None:
    with db.get_db() as conn:
        conn.execute(_BD_TABLE)
        if on:
            conn.execute("INSERT OR REPLACE INTO mediux_backdrop_titles VALUES (?,?,?,?,?)",
                         (group_id, media_type, ikey, int(tmdb_id), int(tvdb_id) if tvdb_id else None))
        else:
            conn.execute("DELETE FROM mediux_backdrop_titles WHERE group_id=? AND media_type=? AND item_key=?",
                         (group_id, media_type, ikey))
        conn.commit()
    if on:
        try:
            from . import mediux_follow as mf
            mf.schedule_check()
        except Exception:
            pass


def backdrop_titles() -> List[Tuple[str, str, str, int, Optional[int]]]:
    try:
        with db.get_db() as conn:
            conn.execute(_BD_TABLE)
            return [(r[0], r[1], r[2], int(r[3]), r[4]) for r in conn.execute(
                "SELECT group_id, media_type, item_key, tmdb_id, tvdb_id FROM mediux_backdrop_titles")]
    except Exception:
        return []


def _rule_extras(group_id: str, media_type: str, tmdb_id, tvdb_id) -> Dict[str, Any]:
    from . import piece_plan, poster_mode
    return piece_plan.extras_for_key(group_id, media_type,
                                     poster_mode.item_key(media_type, tmdb_id, tvdb_id) or ("tmdb", str(tmdb_id)))


def _backdrop_wanted(group_id: str, media_type: str, tmdb_id, tvdb_id, member) -> bool:
    """A MediUX backdrop for this title: its rule's From MediUX, its rule's
    "Send it" with a library whose backdrops are MediUX, or the library's
    plan (pr-116 edits: rules)."""
    ov = _rule_extras(group_id, media_type, tmdb_id, tvdb_id)
    plan = title_plan(member[0], member[1], media_type)
    if ov.get("backdrop_source") == "mediux":
        return True
    if ov["backdrop"] is not None:
        return bool(ov["backdrop"] and plan["source_mediux"])
    return plan["backdrop_any"]


def refresh_backdrop(group_id: str, media_type: str, tmdb_id: int, tvdb_id=None,
                     ask_mediux: bool = False) -> Dict[str, Any]:
    """The MediUX backdrop for a title whose poster isn't MediUX first: picked
    by rank, followed, and upgraded by the daily check. Never raises.
    {"state": sent | kept | held | none | failed | off | skipped, "sent", "errors"}."""
    from . import custom_posters, mediux_ranking as mr, mediux_follow as mf
    out: Dict[str, Any] = {"state": "skipped", "sent": [], "errors": []}
    try:
        is_tv = media_type == "tv"
        if is_tv and not tvdb_id:
            tvdb_id = _tvdb_for(tmdb_id)
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        member = mf._member_for_group(group_id, media_type, tmdb_id)
        if not ikey or not member:
            return out
        if not _backdrop_wanted(group_id, media_type, tmdb_id, tvdb_id, member):
            _bd_remember(group_id, media_type, ikey, tmdb_id, tvdb_id, False)
            out["state"] = "off"
            return out
        _gid, copies = mf._copies(member[0], member[1], media_type, tmdb_id, tvdb_id)
        sets = _sets(media_type, tmdb_id, ask_mediux) if copies else None
        if sets is None:
            return out
        rk = mr.ranking()
        ranked = mr.auto_pick_sets(sets, rk)
        follows = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(group_id, media_type, ikey)}
        title = copies[0].get("title") or ikey
        out["state"] = _fill_backdrop(group_id, media_type, ikey, copies, ranked, rk, follows, None, title, out)
        _bd_remember(group_id, media_type, ikey, tmdb_id, tvdb_id, out["state"] != "held")
        if out["sent"]:
            _note(title, {"sent": out["sent"], "template": [], "errors": []}, _library(group_id, copies[0]))
            logger.info("[MEDIUX_FIRST] %s: sent %s", title, ", ".join(out["sent"]))
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] Backdrop for %s tmdb %s failed: %s", media_type, tmdb_id, e)
        out["errors"].append(str(e))
    return out


def backdrop_for_new(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool) -> str:
    """auto_extras: a new title's MediUX backdrop. Returns the state."""
    from . import custom_posters
    media_type = "tv" if is_tv else "movie"
    try:
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(str(rating_key))
        if not tmdb_id:
            return "none"
        gid, _m = custom_posters.group_members(server_id, str(library_id or ""), media_type)
        return refresh_backdrop(gid, media_type, int(tmdb_id), tvdb_id)["state"]
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Backdrop for %s failed: %s", rating_key, e)
        return "none"


# --- MediUX thumb art from a rule (pr-116 edits) --------------------------------
# A label or tag rule's Thumb art: From MediUX. The best-ranked creator's thumb
# art goes out (Jellyfin and Emby take it), followed and upgraded by the daily
# check. While no ranked creator has one, the library's choice goes out
# (auto_extras.send_after). MediUX first titles get theirs in _refresh.

_TH_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_thumb_titles (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
             "item_key TEXT NOT NULL, tmdb_id INTEGER NOT NULL, tvdb_id INTEGER, "
             "PRIMARY KEY (group_id, media_type, item_key))")


def _th_remember(group_id: str, media_type: str, ikey: str, tmdb_id: int, tvdb_id, on: bool) -> None:
    with db.get_db() as conn:
        conn.execute(_TH_TABLE)
        if on:
            conn.execute("INSERT OR REPLACE INTO mediux_thumb_titles VALUES (?,?,?,?,?)",
                         (group_id, media_type, ikey, int(tmdb_id), int(tvdb_id) if tvdb_id else None))
        else:
            conn.execute("DELETE FROM mediux_thumb_titles WHERE group_id=? AND media_type=? AND item_key=?",
                         (group_id, media_type, ikey))
        conn.commit()
    if on:
        try:
            from . import mediux_follow as mf
            mf.schedule_check()
        except Exception:
            pass


def thumb_titles() -> List[Tuple[str, str, str, int, Optional[int]]]:
    try:
        with db.get_db() as conn:
            conn.execute(_TH_TABLE)
            return [(r[0], r[1], r[2], int(r[3]), r[4]) for r in conn.execute(
                "SELECT group_id, media_type, item_key, tmdb_id, tvdb_id FROM mediux_thumb_titles")]
    except Exception:
        return []


def refresh_thumb(group_id: str, media_type: str, tmdb_id: int, tvdb_id=None,
                  ask_mediux: bool = False) -> Dict[str, Any]:
    """The MediUX thumb art a title's rule asks for. Never raises.
    {"state": sent | kept | held | none | failed | off | skipped, "sent", "errors"}."""
    from . import custom_posters, mediux_ranking as mr, mediux_follow as mf
    out: Dict[str, Any] = {"state": "skipped", "sent": [], "errors": []}
    try:
        is_tv = media_type == "tv"
        if is_tv and not tvdb_id:
            tvdb_id = _tvdb_for(tmdb_id)
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        member = mf._member_for_group(group_id, media_type, tmdb_id)
        if not ikey or not member:
            return out
        if _rule_extras(group_id, media_type, tmdb_id, tvdb_id).get("thumb_source") != "mediux":
            _th_remember(group_id, media_type, ikey, tmdb_id, tvdb_id, False)
            out["state"] = "off"
            return out
        _gid, copies = mf._copies(member[0], member[1], media_type, tmdb_id, tvdb_id)
        if not copies:
            return out
        if not any(mf._server_type(c["server_id"]) in mf._PIECE_SERVERS["thumb"] for c in copies):
            out["state"] = "none"  # no server here takes thumb art from MediUX
            return out
        sets = _sets(media_type, tmdb_id, ask_mediux)
        if sets is None:
            return out
        rk = mr.ranking()
        ranked = mr.auto_pick_sets(sets, rk)
        follows = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(group_id, media_type, ikey)}
        title = copies[0].get("title") or ikey
        out["state"] = _fill_thumb(group_id, media_type, ikey, copies, ranked, rk, follows, None, title, out)
        _th_remember(group_id, media_type, ikey, tmdb_id, tvdb_id, out["state"] != "held")
        if out["sent"]:
            _note(title, {"sent": out["sent"], "template": [], "errors": []}, _library(group_id, copies[0]))
            logger.info("[MEDIUX_FIRST] %s: sent %s", title, ", ".join(out["sent"]))
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] Thumb art for %s tmdb %s failed: %s", media_type, tmdb_id, e)
        out["errors"].append(str(e))
    return out


def thumb_for_new(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool) -> str:
    """auto_extras: a new title's MediUX thumb art. Returns the state."""
    from . import custom_posters
    media_type = "tv" if is_tv else "movie"
    try:
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(str(rating_key))
        if not tmdb_id:
            return "none"
        gid, _m = custom_posters.group_members(server_id, str(library_id or ""), media_type)
        return refresh_thumb(gid, media_type, int(tmdb_id), tvdb_id)["state"]
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Thumb art for %s failed: %s", rating_key, e)
        return "none"


# --- MediUX title cards for Simposter design shows (pr-116 edits) ---------------
# A TV library's Title cards: From MediUX (titleCardSource "mediux") with a
# poster plan that isn't MediUX: each show whose poster is Simposter design
# gets its title cards from the best-ranked creator that has them, followed,
# and upgraded by the daily check, like MediUX first's title cards. While no
# ranked creator has an episode's card, the library's "Until then" preset
# (cardFallbackPresetId) makes it, or the server keeps its own. A label or
# tag rule's Title cards: From MediUX does the same for its shows with any
# poster choice but MediUX first, with the library's choice for the episodes
# no ranked creator has (_library_card_choice).

_CARD_TABLE = ("CREATE TABLE IF NOT EXISTS mediux_card_titles (group_id TEXT NOT NULL, item_key TEXT NOT NULL, "
               "tmdb_id INTEGER NOT NULL, tvdb_id INTEGER, PRIMARY KEY (group_id, item_key))")


def _cards_remember(group_id: str, ikey: str, tmdb_id: int, tvdb_id, on: bool) -> None:
    with db.get_db() as conn:
        conn.execute(_CARD_TABLE)
        if on:
            conn.execute("INSERT OR REPLACE INTO mediux_card_titles VALUES (?,?,?,?)",
                         (group_id, ikey, int(tmdb_id), int(tvdb_id) if tvdb_id else None))
        else:
            conn.execute("DELETE FROM mediux_card_titles WHERE group_id=? AND item_key=?", (group_id, ikey))
        conn.commit()
    if on:
        try:
            from . import mediux_follow as mf
            mf.schedule_check()
        except Exception:
            pass


def card_titles() -> List[Tuple[str, str, int, Optional[int]]]:
    try:
        with db.get_db() as conn:
            conn.execute(_CARD_TABLE)
            return [(r[0], r[1], int(r[2]), r[3]) for r in conn.execute(
                "SELECT group_id, item_key, tmdb_id, tvdb_id FROM mediux_card_titles")]
    except Exception:
        return []


def cards_plan(server_id: str, library_id: Optional[str]) -> Dict[str, Any]:
    """{"on": the library's title cards come From MediUX for shows that
    aren't MediUX first, "auto": sent automatically}."""
    g: Dict[str, Any] = {}
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id or "plex-1", str(library_id or ""), "tv") or {}
    except Exception:
        pass
    on = g.get("titleCardSource") == "mediux" and g.get("posterModeDefault") not in ("mediux", "mediux_overlay")
    return {"on": on, "auto": on and bool(g.get("autoSendTitleCards"))}


def _library_card_choice(server_id: str, library_id: Optional[str], mode: str) -> Optional[str]:
    """The title card preset the library would use for a show with this
    poster choice, for a rule's From MediUX while no creator has a card:
    the library's "Until then" when its title cards are MediUX, its design
    preset when it sends title cards with a Simposter design poster, else
    None (the server keeps its own)."""
    g: Dict[str, Any] = {}
    try:
        from .config import get_library_group_for
        g = get_library_group_for(server_id or "plex-1", str(library_id or ""), "tv") or {}
    except Exception:
        pass
    if g.get("titleCardSource") == "mediux" or g.get("posterModeDefault") in MODES:
        return g.get("cardFallbackPresetId") or None
    if g.get("autoSendTitleCards") and mode == "full":
        return g.get("cardFallbackPresetId") or None
    return None


def refresh_cards(group_id: str, tmdb_id: int, tvdb_id=None, ask_mediux: bool = False) -> Dict[str, Any]:
    """MediUX title cards for one Simposter design show, or a show whose rule
    takes title cards From MediUX (see above). Never raises. {"state": done | off | skipped | not_design, "sent", "errors"}."""
    from . import custom_posters, mediux_ranking as mr, mediux_follow as mf, piece_plan, poster_mode
    out: Dict[str, Any] = {"state": "skipped", "sent": [], "errors": []}
    try:
        if not tvdb_id:
            tvdb_id = _tvdb_for(tmdb_id)
        ikey = custom_posters._item_key("tv", tmdb_id, tvdb_id)
        member = mf._member_for_group(group_id, "tv", tmdb_id)
        if not ikey or not member:
            return out
        library_on = cards_plan(member[0], member[1])["auto"]
        rule_on = _rule_extras(group_id, "tv", tmdb_id, tvdb_id).get("card_source") == "mediux"
        if not (library_on or rule_on):
            _cards_remember(group_id, ikey, tmdb_id, tvdb_id, False)
            out["state"] = "off"
            return out
        _gid, copies = mf._copies(member[0], member[1], "tv", tmdb_id, tvdb_id)
        if not copies:
            return out
        c = copies[0]
        # The library's From MediUX: only shows whose poster is Simposter
        # design, unless the show's rule picks its own title cards. A rule's
        # From MediUX: any poster choice but MediUX first (which does its
        # title cards itself), and the library's choice while no creator has
        # an episode's card (pr-116 edits).
        mode, _r = poster_mode.effective_for_item(c["server_id"], str(c["rating_key"]), c.get("library_id"), True,
                                                  strict=True)
        ov = piece_plan.extras(c["server_id"], str(c["rating_key"]), c.get("library_id"), True, tmdb_id, tvdb_id,
                               strict=True)
        fallback: Any = _LIBRARY
        if mode in MODES:
            ok = False
        elif ov.get("card_source") == "mediux":
            ok, fallback = True, _library_card_choice(member[0], member[1], mode)
        else:
            ok = library_on and mode == "full" and ov["cards"] is None
        if not ok:
            _cards_remember(group_id, ikey, tmdb_id, tvdb_id, False)
            out["state"] = "not_design"
            return out
        sets = _sets("tv", int(tmdb_id), ask_mediux)
        if sets is None:
            return out
        rk = mr.ranking()
        # v1.9.140: with no creators ranked, the most popular set with title cards.
        ranked = mr.auto_pick_card_sets(sets, rk)
        follows = {(r["piece"], int(r["season_index"])): r for r in mf.list_for_item(group_id, "tv", ikey)}
        _cards_remember(group_id, ikey, tmdb_id, tvdb_id, True)
        res: Dict[str, Any] = {"sent": [], "template": [], "errors": []}
        _fill_cards(group_id, member, tmdb_id, tvdb_id, ranked, rk, follows, res, fallback=fallback)
        out.update(state="done", sent=res["sent"] + res["template"], errors=res["errors"])
        if out["sent"]:
            title = c.get("title") or ikey
            _note(title, res, _library(group_id, c))
            logger.info("[MEDIUX_FIRST] %s: title cards: %s", title, ", ".join(out["sent"]))
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] Title cards for tmdb %s failed: %s", tmdb_id, e)
        out["errors"].append(str(e))
    return out


def cards_for_new(server_id: str, rating_key: str, library_id: Optional[str]) -> Dict[str, Any]:
    """auto_extras: a new Simposter design show's MediUX title cards."""
    from . import custom_posters
    try:
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(str(rating_key))
        if not tmdb_id:
            return {"state": "skipped"}
        gid, _m = custom_posters.group_members(server_id, str(library_id or ""), "tv")
        return refresh_cards(gid, int(tmdb_id), tvdb_id)
    except Exception as e:
        logger.debug("[MEDIUX_FIRST] Title cards for %s failed: %s", rating_key, e)
        return {"state": "skipped"}


def _cards_after_scan() -> None:
    for group_id, _ikey, tmdb, tvdb in card_titles():
        with _run_lock:
            refresh_cards(group_id, tmdb, tvdb)
    flush_notifications()


# --- Editor preview (read only) ---------------------------------------------------

def best_poster(media_type: str, tmdb_id: int, idx: int, ask_mediux: bool = False) -> Dict[str, Any]:
    """The poster MediUX first would use for piece `idx` (-1 = the show/movie,
    else a season), without sending anything. The same choice _refresh makes:
    the best-ranked creator that has the piece; unranked creators never.
    {"status": "mediux", "creator", "rank", "set_id", "set_title", "url"} |
    {"status": "template"} (no ranked creator has it) |
    {"status": "unavailable"} (MediUX can't be read) |
    {"status": "off"} (MediUX is switched off in Settings > Artwork sources)."""
    from . import mediux_ranking as mr, mediux_client
    if not mediux_client.is_enabled():
        return {"status": "off"}
    sets = _sets(media_type, int(tmdb_id), ask_mediux)
    if sets is None:
        return {"status": "unavailable"}
    rk = mr.ranking()
    ranked = mr.auto_pick_sets(sets, rk)
    for s in ranked:
        e = _poster_entry(s, idx)
        if e and e.get("url"):
            return {"status": "mediux", "creator": s.get("creator") or "", "rank": (mr.rank_of(s.get("creator"), rk) + 1) if rk else 0,
                    "set_id": str(s.get("set_id") or ""), "set_title": s.get("title") or "",
                    "url": e["url"]}
    return {"status": "template", "ranked_creators": len(rk or [])}


def preview(server_id: str, rating_key: str, library_id: Optional[str], media_type: str, tmdb_id: int,
            tvdb_id=None, season_index: Optional[int] = None, mode: str = "mediux") -> Dict[str, Any]:
    """What MediUX first sends for this poster, for the editor's preview.
    Nothing is sent or recorded. With "mediux_overlay" the group's
    auto-generate preset's overlays are drawn on the MediUX poster, as the
    real send does. A template piece returns the preset it would use."""
    import io
    from PIL import Image
    from . import custom_posters, overlay_only
    idx = -1 if season_index is None else int(season_index)
    from . import design_preset, piece_plan
    try:
        from . import poster_mode as _pm
        _gid = _pm.group_id_for(server_id or "plex-1", str(library_id), media_type) if library_id else None
    except Exception:
        _gid = None
    preset = design_preset.mediux_fallback(server_id, library_id, media_type,
                                           piece_plan.title_rule(server_id, rating_key, library_id, media_type == "tv",
                                                                 tmdb_id, tvdb_id),
                                           group_id=_gid,
                                           item_key=custom_posters._item_key(media_type, tmdb_id, tvdb_id)) or {}
    preset_info = {"template_id": preset.get("template_id") or "", "preset_id": preset.get("preset_id") or "",
                   "preset_name": overlay_only.preset_name(preset.get("template_id") or "uniformlogo",
                                                           preset["preset_id"]) if preset.get("preset_id") else ""}
    out: Dict[str, Any] = dict(best_poster(media_type, tmdb_id, idx), **preset_info)
    gid, ikey = "", None
    try:
        gid, _m = custom_posters.group_members(server_id, str(library_id or ""), media_type)
        ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
        out["kept_by_hand"] = bool(ikey) and _pieces(gid, media_type, ikey).get(idx) == MANUAL
        out["pending"] = bool(ikey) and is_pending(gid, media_type, ikey)
    except Exception:
        out["kept_by_hand"] = False
        out["pending"] = False
    ov = None
    if mode == "mediux_overlay" and ikey:
        show_key = rating_key
        ov = overlay_preset(gid, media_type, ikey, server_id, library_id, show_key, tmdb_id)
        out["overlay_preset"] = dict(ov, source_text=OVERLAY_SOURCES.get(ov["source"], "")) if ov else None
    if out["status"] != "mediux":
        return out
    try:
        base = custom_posters.download(out["url"])
    except Exception as e:
        return dict(out, status="error", reason=f"couldn't download the MediUX poster: {e}")
    if ov:
        template_id = ov["template_id"]
        ids, below = overlay_only._overlay_lists(template_id, ov["preset_id"], season_index, None)
        opts: Dict[str, Any] = {"overlay_config_ids": ids, "overlay_config_ids_below": below,
                                "preset_id": ov["preset_id"], "metadata": {}}
        try:
            from .config import inject_plex_media_metadata
            inject_plex_media_metadata(opts, rating_key, tmdb_id=tmdb_id, is_tv=media_type == "tv",
                                       log_prefix="[MEDIUX_FIRST] ")
        except Exception as e:
            logger.debug("[MEDIUX_FIRST] Preview metadata failed: %s", e)
        img = overlay_only.render_overlay_only(base, opts, template_id=template_id)
        out["overlays"] = True
    else:
        img = Image.open(io.BytesIO(base)).convert("RGB")
        out["overlays"] = False
    img.thumbnail((1000, 1500), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, subsampling=0)
    out["image_bytes"] = buf.getvalue()
    return out


def apply_now(server_id: str, library_id: Optional[str], media_type: str, tmdb_id: int, tvdb_id=None,
              resend: bool = False) -> bool:
    """Run MediUX first for this title now (the editor's Apply button). Pieces
    you sent by hand stay; set the mode again to hand them back. `resend`
    sends the current MediUX pieces again (new overlays)."""
    from . import custom_posters
    gid, _m = custom_posters.group_members(server_id, str(library_id or ""), media_type)
    if mode_of(gid, media_type, tmdb_id, tvdb_id) not in MODES:
        return False
    queue(gid, media_type, int(tmdb_id), tvdb_id, delay=0.5, ask_mediux=True, resend=resend, applied=True)
    return True


def choose_overlay_preset(server_id: str, library_id: Optional[str], media_type: str, tmdb_id: int, tvdb_id,
                          template_id: str, preset_id: str) -> bool:
    """The editor's "Use these overlays": remember the preset for this title
    and send its MediUX posters again with them."""
    from . import custom_posters
    gid, _m = custom_posters.group_members(server_id, str(library_id or ""), media_type)
    ikey = custom_posters._item_key(media_type, tmdb_id, tvdb_id)
    if not ikey or mode_of(gid, media_type, tmdb_id, tvdb_id) != "mediux_overlay":
        return False
    set_overlay_preset(gid, media_type, ikey, template_id, preset_id)
    queue(gid, media_type, int(tmdb_id), tvdb_id, delay=0.5, ask_mediux=False, resend=True,
          applied=not is_pending(gid, media_type, ikey))
    return True
