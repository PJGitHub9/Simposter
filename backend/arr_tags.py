"""Simposter's own tags in Radarr/Sonarr (v1.9.70).

For an instance with "Tag titles Simposter manages" ticked (ArrInstance.tagTitles),
the titles of the library groups linked to it get these tags:

  Radarr  simposter           Simposter manages the poster
          simposter-overlay   Simposter draws overlays on it
  Sonarr  simposter-series    Simposter manages the show poster
          simposter-season    ... a season poster
          simposter-titlecards  a title card follows a MediUX set
          simposter-overlays  Simposter draws overlays on the show or a season

"Manages the poster": its plan is MediUX (auto pick, with or without
overlays), it follows a MediUX set you picked, or it's a Simposter design
that Simposter has sent. "Draws overlays": Overlay Refresh tracks overlays
on it (overlay_state), or its plan draws overlays.

Only these tags are ever added or removed; other tags are never touched.
A sync runs after library scans and from Settings (Sync tags now / Remove
Simposter's tags). Never raises from sync_after_scan().
"""
import logging
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

from . import database as db

logger = logging.getLogger("simposter")

TAGS = {
    "radarr": ("simposter", "simposter-overlay"),
    "sonarr": ("simposter-series", "simposter-season", "simposter-titlecards", "simposter-overlays"),
}
ALL_TAGS = frozenset(t for ts in TAGS.values() for t in ts)
_SEND_ACTIONS = ("sent_to_plex", "sent_to_media_server", "resent_to_plex", "resent_to_media_server")
_EDITOR_BATCH = 200

_lock = threading.Lock()
_last: Dict[str, Dict[str, Any]] = {}


def is_ours(label: str) -> bool:
    return str(label or "").strip().lower() in ALL_TAGS


def _groups_for(instance_id: str) -> List[Dict[str, Any]]:
    from . import arr_client
    ui = db.get_ui_settings() or {}
    insts = [i for i in ui.get("arrInstances") or [] if isinstance(i, dict)]
    return [g for g in (ui.get("libraryGroups") or [])
            if isinstance(g, dict) and arr_client.library_arr_id(g, insts) == str(instance_id)]


def _cache_rows(members: List[Tuple[str, str]], media_type: str) -> List[Dict[str, Any]]:
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    cols = "rating_key, server_id, library_id, tmdb_id" + (", tvdb_id" if media_type == "tv" else "")
    out: List[Dict[str, Any]] = []
    with db.get_db() as conn:
        for sid, lib in members:
            out += [dict(r) for r in conn.execute(
                f"SELECT {cols} FROM {table} WHERE COALESCE(server_id, 'plex-1') = ? AND library_id = ?",
                (sid, str(lib))).fetchall()]
    return out


def _sent_keys() -> Set[str]:
    """rating_keys Simposter has sent a poster to (any server)."""
    marks = ",".join("?" * len(_SEND_ACTIONS))
    with db.get_db() as conn:
        return {str(r[0]) for r in conn.execute(
            f"SELECT DISTINCT rating_key FROM poster_history WHERE action IN ({marks}) "
            f"AND COALESCE(status, 'success') = 'success'", _SEND_ACTIONS).fetchall()}


def _overlay_tmdb(media_type: str) -> Dict[int, Set[int]]:
    """tmdb id -> season indexes (-1 the show/movie) with overlays tracked."""
    out: Dict[int, Set[int]] = {}
    with db.get_db() as conn:
        for r in conn.execute("SELECT tmdb_id, season_index FROM overlay_state WHERE media_type = ? "
                              "AND tmdb_id IS NOT NULL AND is_collection = 0", (media_type,)).fetchall():
            out.setdefault(int(r[0]), set()).add(int(r[1]))
    return out


def _season_keys() -> Dict[str, List[str]]:
    """show rating_key -> its season rating_keys."""
    out: Dict[str, List[str]] = {}
    try:
        with db.get_db() as conn:
            for r in conn.execute("SELECT show_rating_key, rating_key FROM season_media_info").fetchall():
                out.setdefault(str(r[0]), []).append(str(r[1]))
    except Exception:
        pass
    return out


def _follows(group_id: str, media_type: str) -> Dict[str, Dict[str, Any]]:
    """item_key -> {poster: bool, poster_overlays: bool, seasons: bool, cards: bool}."""
    from . import mediux_follow as mf
    mf.ensure_tables()
    out: Dict[str, Dict[str, Any]] = {}
    with db.get_db() as conn:
        rows = conn.execute("SELECT item_key, piece, season_index, with_overlays FROM mediux_follows "
                            "WHERE group_id = ? AND media_type = ? AND status = 'following'",
                            (group_id, media_type)).fetchall()
    for r in rows:
        d = out.setdefault(r["item_key"], {"poster": False, "poster_overlays": False, "seasons": False,
                                           "cards": False})
        if r["piece"] == "poster" and int(r["season_index"]) == -1:
            d["poster"] = True
            d["poster_overlays"] = d["poster_overlays"] or bool(r["with_overlays"])
        elif r["piece"] == "poster":
            d["seasons"] = True
        elif r["piece"] == "title_card":
            d["cards"] = True
    return out


def desired(instance: Dict[str, Any]) -> Dict[Tuple[str, str], Set[str]]:
    """{(id_type, id): tags} for every title of the groups linked to this
    instance that should carry at least one of Simposter's tags."""
    from . import poster_mode
    kind = instance.get("type")
    media_type = "tv" if kind == "sonarr" else "movie"
    sent = _sent_keys()
    overlays = _overlay_tmdb(media_type)
    seasons_of = _season_keys() if media_type == "tv" else {}
    out: Dict[Tuple[str, str], Set[str]] = {}
    for g in _groups_for(str(instance.get("id"))):
        if (g.get("mediaType") or "movie") != media_type:
            continue
        gid = str(g.get("id"))
        members = [(str(m.get("serverId") or "plex-1"), str(m.get("libraryId")))
                   for m in (g.get("members") or []) if m.get("libraryId") is not None]
        follows = _follows(gid, media_type)
        by_title: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for sid, lib in members:
            rows = _cache_rows([(sid, lib)], media_type)
            poster_mode.annotate(rows, sid, lib, media_type)
            for r in rows:
                tmdb = r.get("tmdb_id")
                tvdb = r.get("tvdb_id") if media_type == "tv" else None
                key = ("tvdb", str(int(tvdb))) if tvdb else (("tmdb", str(int(tmdb))) if tmdb else None)
                if not key:
                    continue
                t = by_title.setdefault(key, {"mode": r.get("poster_mode") or "full", "tmdb": tmdb, "tvdb": tvdb,
                                              "keys": []})
                t["keys"].append(str(r["rating_key"]))
                if r.get("poster_following"):
                    t["following"] = r["poster_following"]
        for key, t in by_title.items():
            mode = t["mode"]
            ikey = f"tmdb:{int(t['tmdb'])}" if t.get("tmdb") else (f"tvdb:{int(t['tvdb'])}" if t.get("tvdb") else "")
            f = follows.get(ikey) or {}
            mediux = mode in poster_mode.MEDIUX_MODES
            following = bool(t.get("following")) or f.get("poster")
            poster = mediux or following or (mode == "full" and any(k in sent for k in t["keys"]))
            ov_seasons = overlays.get(int(t["tmdb"])) if t.get("tmdb") else None
            draws = (mode in ("overlay_only", "mediux_overlay") or bool((t.get("following") or {}).get("overlays"))
                     or f.get("poster_overlays") or bool(ov_seasons))
            if mode == "leave_alone" and not following:
                poster, draws = False, bool(ov_seasons)
            tags: Set[str] = set()
            if media_type == "movie":
                if poster:
                    tags.add("simposter")
                if draws:
                    tags.add("simposter-overlay")
            else:
                season_keys = [s for k in t["keys"] for s in seasons_of.get(k, [])]
                season = mediux or f.get("seasons") or (mode != "leave_alone" and any(s in sent for s in season_keys))
                if poster:
                    tags.add("simposter-series")
                if season:
                    tags.add("simposter-season")
                if f.get("cards"):
                    tags.add("simposter-titlecards")
                if draws:
                    tags.add("simposter-overlays")
            if tags:
                out.setdefault(key, set()).update(tags)
                if media_type == "tv" and t.get("tmdb"):
                    out.setdefault(("tmdb", str(int(t["tmdb"]))), set()).update(tags)  # Sonarr without a tvdb id
    return out


def _ensure_tag_ids(url: str, key: str, wanted: Tuple[str, ...]) -> Dict[str, int]:
    from .arr_client import ArrError, _get, _send
    tags = _get(url, key, "/api/v3/tag", 30)
    ids = {str(t.get("label") or "").strip().lower(): int(t["id"]) for t in tags or []
           if isinstance(t, dict) and t.get("id") is not None}
    for label in wanted:
        if label not in ids:
            status, data = _send("POST", url, key, "/api/v3/tag", {"label": label})
            if status >= 400 or not isinstance(data, dict) or data.get("id") is None:
                raise ArrError(f"Couldn't create the tag {label} (answer {status})")
            ids[label] = int(data["id"])
            logger.info("[ARR_TAGS] Created tag %s", label)
    return {label: ids[label] for label in wanted}


def sync(instance_id: str, remove_all: bool = False) -> Dict[str, Any]:
    """Add Simposter's tags where they belong and take them off where they
    don't. `remove_all`: take every one of them off. Returns {status, added,
    removed, titles, error}."""
    from . import arr_client
    from .arr_client import ArrError, _get, _send
    inst = arr_client.get_instance(instance_id)
    out: Dict[str, Any] = {"status": "error", "added": {}, "removed": {}, "titles": 0, "error": ""}
    if not inst or inst.get("type") not in TAGS:
        out["error"] = "No such Radarr/Sonarr"
        return out
    kind = inst["type"]
    url, key = inst.get("url"), inst.get("apiKey")
    name = inst.get("name") or kind.capitalize()
    with _lock:
        try:
            want = {} if remove_all else desired(inst)
            ids = _ensure_tag_ids(url, key, TAGS[kind])
            items = _get(url, key, "/api/v3/movie" if kind == "radarr" else "/api/v3/series", 60)
            if not isinstance(items, list):
                raise ArrError("Unexpected answer from the server")
            add: Dict[str, List[int]] = {t: [] for t in TAGS[kind]}
            remove: Dict[str, List[int]] = {t: [] for t in TAGS[kind]}
            tagged = 0
            for it in items:
                if not isinstance(it, dict) or it.get("id") is None:
                    continue
                keys = [("tmdb", it.get("tmdbId"))] if kind == "radarr" else [("tvdb", it.get("tvdbId")),
                                                                               ("tmdb", it.get("tmdbId"))]
                should: Set[str] = set()
                for id_type, value in keys:
                    try:
                        n = int(value or 0)
                    except (TypeError, ValueError):
                        n = 0
                    if n > 0 and (id_type, str(n)) in want:
                        should = want[(id_type, str(n))]
                        break
                has = set(it.get("tags") or [])
                tagged += 1 if should else 0
                for label in TAGS[kind]:
                    tid = ids[label]
                    if label in should and tid not in has:
                        add[label].append(int(it["id"]))
                    elif label not in should and tid in has:
                        remove[label].append(int(it["id"]))
            path = "/api/v3/movie/editor" if kind == "radarr" else "/api/v3/series/editor"
            field = "movieIds" if kind == "radarr" else "seriesIds"
            for how, todo in (("add", add), ("remove", remove)):
                for label, item_ids in todo.items():
                    for i in range(0, len(item_ids), _EDITOR_BATCH):
                        batch = item_ids[i:i + _EDITOR_BATCH]
                        status, _d = _send("PUT", url, key, path,
                                           {field: batch, "tags": [ids[label]], "applyTags": how})
                        if status >= 400:
                            raise ArrError(f"{name} answered {status} when changing the tag {label}")
                    if item_ids:
                        out["added" if how == "add" else "removed"][label] = len(item_ids)
            out.update(status="ok", titles=tagged)
            changes = ", ".join([f"+{n} {t}" for t, n in out["added"].items()] +
                                [f"-{n} {t}" for t, n in out["removed"].items()]) or "no changes"
            logger.info("[ARR_TAGS] %s: %s (%d title(s) carry Simposter tags)", name, changes, tagged)
            arr_client.refresh(instance_id, 0)  # rules read the tags we just wrote
        except ArrError as e:
            out["error"] = str(e)
            logger.warning("[ARR_TAGS] %s: tag sync failed: %s", name, e)
        except Exception as e:
            out["error"] = str(e)
            logger.warning("[ARR_TAGS] %s: tag sync failed: %s", name, e)
    _last[str(instance_id)] = out
    return out


def last_result(instance_id: str) -> Optional[Dict[str, Any]]:
    return _last.get(str(instance_id))


def _enabled_instances() -> List[Dict[str, Any]]:
    from . import arr_client
    return [i for i in arr_client._instances()
            if i.get("tagTitles") and i.get("enabled") is not False and i.get("type") in TAGS]


def sync_after_scan(media_type: Optional[str] = None) -> None:
    """After a library scan: sync each instance that has tagging on, in the
    background. Never raises."""
    try:
        todo = [i for i in _enabled_instances()
                if media_type is None or i["type"] == ("sonarr" if media_type == "tv" else "radarr")]
        if not todo:
            return

        def run():
            for i in todo:
                sync(str(i["id"]))
        threading.Thread(target=run, daemon=True, name="arr-tags").start()
    except Exception as e:
        logger.debug("[ARR_TAGS] Not started: %s", e)
