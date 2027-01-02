"""Posters kept by hand on a Simposter design plan (v2.3.0-beta.23).

"Keep mine" on a title whose plan is a Simposter design: automatic sends (a
download, an upgrade, a new title, the retry queue) leave its movie or show
poster alone. Everything else goes on: Overlay Refresh keeps the overlays on
it current, and season posters, title cards and backdrops are still made.
The plan itself stays as it is. Until beta.23 Keep mine set "Don't touch",
which also stopped the overlays.

The mark goes when a plan is picked for the title by hand, a MediUX set is
followed for its poster, or Resume plan is used. On a MediUX plan the same
thing is mediux_first's MANUAL piece."""
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import database as db
from .config import logger

# tmdb_id / tvdb_id: '' when unknown. A show is looked up by either.
_TABLE = ("CREATE TABLE IF NOT EXISTS poster_kept (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
          "tmdb_id TEXT NOT NULL DEFAULT '', tvdb_id TEXT NOT NULL DEFAULT '', "
          "kept_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (group_id, media_type, tmdb_id, tvdb_id))")
Key = Tuple[str, str]  # ("tmdb" | "tvdb", id)


def _has_table(conn) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='poster_kept'").fetchone() is not None


def _where(key: Key) -> str:
    return f"group_id=? AND media_type=? AND {'tvdb_id' if key[0] == 'tvdb' else 'tmdb_id'}=?"


def is_kept(group_id: str, media_type: str, key: Optional[Key]) -> bool:
    """Never raises."""
    if not group_id or not key or not key[1]:
        return False
    try:
        with db.get_db() as conn:
            return _has_table(conn) and conn.execute(
                f"SELECT 1 FROM poster_kept WHERE {_where(key)}",
                (group_id, media_type, str(key[1]))).fetchone() is not None
    except Exception as e:
        logger.debug("[KEPT] lookup failed: %s", e)
        return False


def keys_for(group_id: str, media_type: str) -> Set[Key]:
    """Every id of a group's kept titles (the library list). Never raises."""
    out: Set[Key] = set()
    try:
        with db.get_db() as conn:
            if _has_table(conn):
                for r in conn.execute("SELECT tmdb_id, tvdb_id FROM poster_kept WHERE group_id=? AND media_type=?",
                                      (group_id, media_type)):
                    out.update(k for k in (("tmdb", r["tmdb_id"]), ("tvdb", r["tvdb_id"])) if k[1])
    except Exception as e:
        logger.debug("[KEPT] lookup failed: %s", e)
    return out


def for_item(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
             tmdb_id=None, tvdb_id=None) -> bool:
    """Is this library item's movie or show poster kept by hand? Never raises."""
    from . import poster_mode
    try:
        res = poster_mode._resolve(server_id or "plex-1", str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
        return bool(res) and is_kept(*res)
    except Exception as e:
        logger.debug("[KEPT] lookup failed for %s: %s", rating_key, e)
        return False


def skips_retry(item: Dict[str, Any], server_id: str) -> bool:
    """A retry queue row that would draw the design over a kept poster. Not the
    one you asked for yourself ("use a textless poster when there is one")."""
    return item.get("reason") != db.RETRY_REASON_MANUAL_TEXTLESS and for_item(
        server_id, item["rating_key"], item.get("library_id") or None, item.get("media_type") == "tv")


def keep(group_id: str, media_type: str, items: List[Dict[str, Any]]) -> int:
    """Keep these titles' posters. A movie also leaves the retry queue, which
    only holds it to draw the design again (a show's seasons can still wait
    there). Sends nothing. Returns how many are kept."""
    from . import poster_mode
    n = 0
    for it in items:
        key = poster_mode.item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id"))
        if not key:
            continue
        ids = {"tmdb": str(it.get("tmdb_id") or ""), "tvdb": ""}
        with db.get_db() as conn:
            if media_type == "tv":
                ids["tvdb"] = str(it.get("tvdb_id") or "")
                r = conn.execute(f"SELECT tmdb_id, tvdb_id FROM tv_cache WHERE CAST({key[0]}_id AS TEXT)=? "
                                 "ORDER BY (tmdb_id IS NULL) + (tvdb_id IS NULL) LIMIT 1", (key[1],)).fetchone()
                if r:
                    ids = {k: ids[k] or str(r[f"{k}_id"] or "") for k in ids}
            conn.execute(_TABLE)
            conn.execute(f"DELETE FROM poster_kept WHERE {_where(key)}", (group_id, media_type, str(key[1])))
            conn.execute("INSERT OR REPLACE INTO poster_kept (group_id, media_type, tmdb_id, tvdb_id) VALUES (?,?,?,?)",
                         (group_id, media_type, ids["tmdb"], ids["tvdb"]))
        n += 1
        if media_type != "tv":
            for _sid, rk, _tmdb, _lib in poster_mode._member_copies(group_id, media_type, *key):
                db.remove_from_retry_queue(rk)
    return n


def forget(group_id: str, media_type: str, keys: Iterable[Optional[Key]]) -> int:
    """The plan takes these posters back. Never raises."""
    try:
        with db.get_db() as conn:
            if not _has_table(conn):
                return 0
            return sum(conn.execute(f"DELETE FROM poster_kept WHERE {_where(k)}",
                                    (group_id, media_type, str(k[1]))).rowcount for k in keys if k and k[1])
    except Exception as e:
        logger.warning("[KEPT] Couldn't hand posters back to their plan: %s", e)
        return 0
