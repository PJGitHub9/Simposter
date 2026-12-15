"""Batch Edit extras (v1.9.71): send a backdrop and/or Thumb Art for each
title, as options next to Include Seasons.

Backdrop: the first textless backdrop from the title's image sources (the
same list the backdrop editor offers, in your API order), else the first
one. Sent to every copy of the title on the servers the batch sends to,
through the same senders the editors use (Plex, Jellyfin, Emby).

Thumb Art (Jellyfin/Emby's 16:9 "Thumb" image): the batch's template and
preset rendered on a 16:9 canvas over that backdrop with the title's logo,
as the Thumb Art editor does; sent to the Jellyfin/Emby copies only (Plex
has no Thumb slot). Overlays are left off, as they're made for posters.

Never raises: returns what was sent and any problems per piece.
"""
import base64
import io
import logging
from typing import Any, Dict, List, Optional

from . import database as db

logger = logging.getLogger("simposter")

THUMB_TYPES = ("jellyfin", "emby")
THUMB_TEMPLATE = "thumbart"  # thumb art presets (templates/canvas.py)
THUMB_LOGO_SCALE = 1.5  # keep in step with ThumbArtModal logoScale default (150)


def wanted(req) -> bool:
    return bool(getattr(req, "send_backdrops", False) or getattr(req, "send_thumb_art", False))


def _servers(req) -> List[str]:
    return (["plex-1"] if getattr(req, "send_to_plex", False) else []) + \
        [t for t in (getattr(req, "targets", None) or []) if t != "plex-1"]


def _images(tmdb_id: int, is_tv: bool) -> Dict[str, Any]:
    if is_tv:
        from .api.tv_shows import api_tmdb_tv_images
        return api_tmdb_tv_images(int(tmdb_id)) or {}
    from .api.movies import api_tmdb_images
    return api_tmdb_images(int(tmdb_id)) or {}


def _pick(items: List[Dict[str, Any]]) -> Optional[str]:
    items = [i for i in items or [] if isinstance(i, dict) and i.get("url")]
    best = next((i for i in items if not i.get("has_text")), None) or (items[0] if items else None)
    return best["url"] if best else None


def _label(server_id: str) -> str:
    try:
        from .media_server import get_server_label
        return get_server_label(server_id)
    except Exception:
        return server_id


def send_extras(rating_key: str, req, is_tv: bool, base_options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not wanted(req):
        return out
    title = ""
    try:
        from . import mediux_follow as mf
        title, year = db.get_title_for_rating_key(rating_key)
        title = title or rating_key
        servers = _servers(req)
        if not servers:
            return {"error": "no server selected to send to"}
        tmdb_id, tvdb_id = db.get_ids_for_rating_key(rating_key)
        if not tmdb_id:
            return {"error": "no TMDb id, so no backdrop to pick"}
        own_server = db.get_server_id_for_rating_key(rating_key) or "plex-1"
        lib = db.get_library_id_for_rating_key(rating_key) or req.library_id
        _gid, copies = mf._copies(own_server, str(lib), "tv" if is_tv else "movie", tmdb_id, tvdb_id)
        copies = [c for c in copies if c["server_id"] in servers] or \
            [{"server_id": own_server, "rating_key": str(rating_key), "library_id": lib}] * (own_server in servers)
        images = _images(tmdb_id, is_tv)
        backdrop = _pick(images.get("backdrops") or [])
        if not backdrop:
            return {"error": "no backdrop found for this title"}
        if getattr(req, "send_backdrops", False):
            out["backdrop"] = _send_backdrop(copies, backdrop, is_tv, title)
        if getattr(req, "send_thumb_art", False):
            logo = _first_logo(images)
            tpl, opts = thumb_render_setup(req.template_id, getattr(req, "thumb_preset_id", None), base_options)
            opts = dict(opts, movie_title=title, movie_year=str(year) if year else "")
            out["thumb_art"] = _send_thumb(copies, backdrop, logo, tpl, opts, is_tv, title)
    except Exception as e:
        logger.warning("[BATCH] Backdrop/thumb art for %s failed: %s", title or rating_key, e)
        out["error"] = str(e)
    return out


def _send_backdrop(copies: List[Dict[str, Any]], url: str, is_tv: bool, title: str) -> Dict[str, Any]:
    from .schemas import PlexBackdropSendRequest
    from .api.plexsend import api_plex_send_backdrop
    from .api.media_server_send import MediaServerSendRequest, api_send_backdrop
    res: Dict[str, Any] = {"sent": [], "errors": []}
    for c in copies:
        sid = c["server_id"]
        try:
            if sid == "plex-1":
                api_plex_send_backdrop(PlexBackdropSendRequest(rating_key=str(c["rating_key"]), art_url=url, is_tv=is_tv,
                                                               library_id=str(c.get("library_id") or "") or None,
                                                               notify=False))
            else:
                api_send_backdrop(MediaServerSendRequest(rating_key=str(c["rating_key"]), image_url=url, is_tv=is_tv,
                                                         server_id=sid, notify=False))
            res["sent"].append(sid)
        except Exception as e:
            res["errors"].append(f"{_label(sid)}: {getattr(e, 'detail', e)}")
    logger.info("[BATCH] %s: backdrop sent to %s%s", title, " + ".join(_label(s) for s in res["sent"]) or "no server",
                f" ({'; '.join(res['errors'])})" if res["errors"] else "")
    return res


def _first_logo(images: Dict[str, Any]) -> Optional[str]:
    logos = [i for i in images.get("logos") or [] if isinstance(i, dict) and i.get("url")]
    return logos[0]["url"] if logos else None  # the Thumb Art editor's default logo


def thumb_render_setup(template_id: str, thumb_preset_id: Optional[str],
                       base_options: Optional[Dict[str, Any]]) -> tuple:
    """(template_id, options) for a title's thumb art: the thumb art preset when one is
    picked, else the batch's poster preset (fitted to 16:9 in render_thumb)."""
    if thumb_preset_id:
        from .tmdb_render import load_preset_context
        return THUMB_TEMPLATE, dict(load_preset_context(THUMB_TEMPLATE, thumb_preset_id, {}, log_label="[BATCH_THUMB]").options)
    return template_id, dict(base_options or {})


def render_thumb(template_id: str, backdrop: str, logo: Optional[str], base_options: Dict[str, Any]) -> bytes:
    """The batch's thumb art as JPEG bytes: the template on the 16:9 canvas, no overlays,
    with the Thumb Art editor's starting sliders (ThumbArtModal: logo size 150%;
    backdrop position starts at the preset's poster_shift_y, kept as is)."""
    from .rendering import render_poster_image
    opts = dict(base_options or {})
    opts["canvas_mode"] = "thumb"
    if template_id != THUMB_TEMPLATE:  # a poster preset fitted to 16:9; a thumb art preset is used as it is
        for k in ("uniform_logo_max_w", "uniform_logo_max_h"):
            if opts.get(k) is not None:
                opts[k] = float(opts[k]) * THUMB_LOGO_SCALE
    for k in ("overlay_config_ids", "overlay_config_ids_below", "overlay_config_id"):
        opts.pop(k, None)
    img = render_poster_image(template_id, backdrop, logo, opts)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def preview_thumb(rating_key: str, template_id: str, preset_id: Optional[str], is_tv: bool,
                  options: Optional[Dict[str, Any]] = None, thumb_preset_id: Optional[str] = None,
                  tmdb_id: Optional[int] = None, title: Optional[str] = None, year: Optional[str] = None) -> Dict[str, Any]:
    """Batch Edit's thumb art preview: exactly what send_extras would render for this
    title (same backdrop, logo, options). {image_base64} or {error}."""
    from .tmdb_render import load_preset_context
    if rating_key:
        title, year = db.get_title_for_rating_key(rating_key)
        tmdb_id, _tvdb = db.get_ids_for_rating_key(rating_key)
    if not tmdb_id:
        return {"error": "No TMDb id, so no backdrop to pick"}
    images = _images(tmdb_id, is_tv)
    backdrop = _pick(images.get("backdrops") or [])
    if not backdrop:
        return {"error": "No backdrop found for this title"}
    if template_id == THUMB_TEMPLATE:  # previewing a thumb art preset itself (Template Manager)
        thumb_preset_id, preset_id = preset_id, None
    if thumb_preset_id:
        tpl = THUMB_TEMPLATE
        base = dict(load_preset_context(THUMB_TEMPLATE, thumb_preset_id, options or {}, log_label="[BATCH_THUMB]").options)
    else:
        tpl = template_id
        base = dict(load_preset_context(template_id, preset_id, options or {}, log_label="[BATCH_THUMB]").options)
    base.update(movie_title=title or "", movie_year=str(year) if year else "")
    return {"image_base64": base64.b64encode(render_thumb(tpl, backdrop, _first_logo(images), base)).decode()}


def _send_thumb(copies: List[Dict[str, Any]], backdrop: str, logo: Optional[str], template_id: str, base_options: Dict[str, Any],
                is_tv: bool, title: str) -> Dict[str, Any]:
    from .api.media_server_send import MediaServerSendRequest, api_send_thumb_art
    res: Dict[str, Any] = {"sent": [], "errors": []}
    from .media_server.silo_client import thumb_as_backdrop
    thumb_copies = [c for c in copies if c["server_id"] != "plex-1"
                    and (_type(c["server_id"]) in THUMB_TYPES or thumb_as_backdrop(c["server_id"]))]
    if not thumb_copies:
        res["errors"].append("Thumb art goes to Jellyfin and Emby (and Silo's backdrop, when that's on); "
                             "none of the servers sent to has this title")
        return res
    try:
        data_url = "data:image/jpeg;base64," + base64.b64encode(render_thumb(template_id, backdrop, logo, base_options)).decode()
    except Exception as e:
        res["errors"].append(f"render failed: {e}")
        logger.warning("[BATCH] %s: thumb art render failed: %s", title, e)
        return res
    for c in thumb_copies:
        sid = c["server_id"]
        try:
            api_send_thumb_art(MediaServerSendRequest(rating_key=str(c["rating_key"]), image_data=data_url, is_tv=is_tv,
                                                      server_id=sid, notify=False))
            res["sent"].append(sid)
        except Exception as e:
            res["errors"].append(f"{_label(sid)}: {getattr(e, 'detail', e)}")
    logger.info("[BATCH] %s: thumb art sent to %s%s", title, " + ".join(_label(s) for s in res["sent"]) or "no server",
                f" ({'; '.join(res['errors'])})" if res["errors"] else "")
    return res


def _type(server_id: str) -> str:
    try:
        from . import mediux_follow as mf
        return mf._server_type(server_id)
    except Exception:
        return ""
