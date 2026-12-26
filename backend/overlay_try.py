"""Draw an overlay on one of your own titles before you add or share it (v2.1.5).

Used by the Starter overlays window ("Try on" a title from your library) and
by Submit to simposter-assets (a title of yours as the picture). The overlay
isn't saved: it is seen by the render only through
database.overlay_config_overrides(), so the same code that draws your
posters draws it, with the title's own values (media info, ratings, TMDb,
Maintainerr, ...).

- Posters: the title's poster, the same base the editor's preview uses.
- Title cards: the show's backdrop, with season 1 episode 1's values.
- Thumb art: the title's backdrop.
"""
from __future__ import annotations

import hashlib
import io
import json
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

from . import database as db
from .config import logger

LOG = "[OVERLAY_TRY]"
TRY_ID = "__overlay_try__"
POSTER_SIZE, WIDE_SIZE = (2000, 3000), (2000, 1125)
OUT_POSTER, OUT_WIDE = (600, 900), (960, 540)
_CACHE_MAX = 48

_lock = threading.Lock()
_cache: "OrderedDict[str, bytes]" = OrderedDict()


def search_titles(q: str, kind: str = "", limit: int = 12) -> List[Dict[str, Any]]:
    """Movies and shows from the last library scan whose title has ``q``.
    kind "movie" or "show" keeps one of them."""
    q = str(q or "").strip()
    tables = [("movie_cache", "movie"), ("tv_cache", "show")]
    if kind in ("movie", "show"):
        tables = [t for t in tables if t[1] == kind]
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    out: List[Dict[str, Any]] = []
    with db.get_db() as conn:
        for table, k in tables:
            rows = conn.execute(
                f"SELECT rating_key, title, year, server_id FROM {table} "
                "WHERE title LIKE ? ESCAPE '\\' COLLATE NOCASE ORDER BY "
                "CASE WHEN title LIKE ? ESCAPE '\\' COLLATE NOCASE THEN 0 ELSE 1 END, added_at DESC LIMIT ?",
                (like, q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%", limit)).fetchall()
            out += [{"rating_key": str(r["rating_key"]), "title": r["title"], "year": r["year"],
                     "kind": k, "server_id": r["server_id"] or "plex-1"} for r in rows]
    starts = q.lower()
    out.sort(key=lambda t: (not str(t["title"]).lower().startswith(starts), str(t["title"]).lower()))
    return out[:limit]


def _title(rating_key: str) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        for table, kind in (("movie_cache", "movie"), ("tv_cache", "show")):
            r = conn.execute(f"SELECT rating_key, title, year, tmdb_id, tvdb_id, server_id, art_url "
                             f"FROM {table} WHERE rating_key = ? LIMIT 1", (str(rating_key),)).fetchone()
            if r:
                return {**dict(r), "kind": kind, "server_id": r["server_id"] or "plex-1"}
    return None


def _backdrop(item: Dict[str, Any]) -> Optional[bytes]:
    from . import media_server
    from .media_server import ImageType
    client = media_server.get_client(item["server_id"])
    if client is not None:
        try:
            data = client.download_image(item["rating_key"], ImageType.BACKDROP)
            if data:
                return data
        except Exception as e:
            logger.debug("%s No backdrop from %s for %s: %s", LOG, item["server_id"], item["rating_key"], e)
    if item.get("art_url"):
        from .overlay_only import _fetch_url
        return _fetch_url(item["art_url"])
    return None


def _base(item: Dict[str, Any], shape: str) -> Optional[bytes]:
    if shape == "poster":
        from .overlay_only import _preview_base
        return _preview_base(item["server_id"], item["rating_key"], None, item["kind"] == "show")[0]
    return _backdrop(item)


def _options(item: Dict[str, Any], shape: str) -> Dict[str, Any]:
    """Render options with the title's own values, the way a real render gets them."""
    is_tv = item["kind"] == "show"
    if shape == "card" and is_tv:
        from . import title_card_overlays as tco
        show = {"server_id": item["server_id"], "rating_key": item["rating_key"], "title": item.get("title"),
                "year": item.get("year"), "tmdb_id": item.get("tmdb_id"), "tvdb_id": item.get("tvdb_id")}
        return tco.episode_options(show, {"season": 1, "episode": 1}, "uniformlogo", None, [TRY_ID], [],
                                   tco.season_metadata(show, None))
    from .config import inject_plex_media_metadata
    opts: Dict[str, Any] = {"overlay_config_ids": [TRY_ID], "metadata": {}}
    try:
        inject_plex_media_metadata(opts, item["rating_key"], tmdb_id=item.get("tmdb_id"), is_tv=is_tv,
                                   log_prefix=f"{LOG} ")
    except Exception as e:
        logger.debug("%s Values for %s failed: %s", LOG, item.get("title"), e)
    meta = opts["metadata"]
    meta.setdefault("media_type", "tv" if is_tv else "movie")
    meta["media_server"] = item["server_id"]
    if item.get("tmdb_id") and not meta.get("tmdb_id"):
        meta["tmdb_id"] = item["tmdb_id"]
    if item.get("title"):
        meta.setdefault("movie_title", item["title"])
    if item.get("year"):
        meta.setdefault("movie_year", str(item["year"]))
    return opts


def overlay_shape(config: Dict[str, Any]) -> str:
    s = str(config.get("shape") or "").lower()
    return s if s in ("card", "thumb") else "poster"


def render(config: Dict[str, Any], rating_key: str, out_size: Optional[Tuple[int, int]] = None) -> bytes:
    """``config`` (an overlay: elements, conditions, streaming_region, shape)
    drawn on the title, as a JPEG. KeyError: no such title; LookupError: no
    picture of it to draw on."""
    item = _title(rating_key)
    if not item:
        raise KeyError(rating_key)
    shape = overlay_shape(config)
    key = hashlib.sha1(json.dumps([config, rating_key, out_size], sort_keys=True, default=str)
                       .encode("utf-8")).hexdigest()
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    base = _base(item, shape)
    if not base:
        raise LookupError("no picture of this title to draw on")

    from PIL import Image
    from .overlay_only import render_overlay_only
    cfg = {"id": TRY_ID, "name": config.get("name") or "Overlay", "elements": list(config.get("elements") or []),
           "conditions": list(config.get("conditions") or []),
           "streaming_region": config.get("streaming_region") or "US", "shape": config.get("shape")}
    size = POSTER_SIZE if shape == "poster" else WIDE_SIZE
    with db.overlay_config_overrides({TRY_ID: cfg}):
        opts = _options(item, shape)
        img = render_overlay_only(base, opts, template_id="uniformlogo", size=size)
    buf = io.BytesIO()
    img.convert("RGB").resize(out_size or (OUT_POSTER if shape == "poster" else OUT_WIDE), Image.LANCZOS).save(
        buf, "JPEG", quality=88)
    data = buf.getvalue()
    with _lock:
        _cache[key] = data
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    logger.info("%s Drew '%s' on %s", LOG, cfg["name"], item.get("title") or rating_key)
    return data
