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


# Thumb art presets' picture choice (v1.9.102), like a poster preset's
# poster_filter + fallbackPosterAction: "textless" (the default, and what every
# thumb art used before), "text" or "all"; when none matches, "continue" uses
# the first backdrop, "skip" sends no thumb art and "template" switches to
# another thumb art preset (fallbackBackdropPreset), which picks with its own choice.
BACKDROP_FILTERS = ("textless", "text", "all")


def _matching(items: List[Dict[str, Any]], flt: str) -> Optional[str]:
    if flt == "all":
        return items[0]["url"] if items else None
    want_text = flt == "text"
    hit = next((i for i in items if bool(i.get("has_text")) == want_text), None)
    return hit["url"] if hit else None


def pick_thumb_backdrop(backdrops: List[Dict[str, Any]], template_id: str,
                        options: Optional[Dict[str, Any]], _depth: int = 0) -> Dict[str, Any]:
    """The backdrop a title's thumb art is drawn on, for a thumb art preset's
    choice and fallback. {url, options, preset_id, fallback, skip}: options is the
    fallback preset's when it switched; url None with skip=True means send none.
    A poster preset fitted to 16:9 keeps the old pick (textless first)."""
    items = [i for i in backdrops or [] if isinstance(i, dict) and i.get("url")]
    opts = dict(options or {})
    out: Dict[str, Any] = {"url": None, "options": opts, "preset_id": None, "fallback": None, "skip": False}
    if template_id != THUMB_TEMPLATE:
        out["url"] = _pick(items)
        return out
    flt = str(opts.get("backdrop_filter") or "textless")
    if flt not in BACKDROP_FILTERS:
        flt = "textless"
    out["url"] = _matching(items, flt)
    if out["url"] or not items:
        return out
    action = str(opts.get("fallbackBackdropAction") or "continue")
    if action == "skip":
        out.update(skip=True, fallback="skip")
        return out
    if action == "template" and opts.get("fallbackBackdropPreset") and _depth == 0:
        pid = str(opts["fallbackBackdropPreset"])
        try:
            from .tmdb_render import load_preset_context
            fopts = dict(load_preset_context(THUMB_TEMPLATE, pid, {}, log_label="[BATCH_THUMB]").options)
        except Exception as e:
            logger.warning("[BATCH_THUMB] Fallback thumb art preset %s couldn't be loaded: %s", pid, e)
            fopts = None
        if fopts is not None:
            for k in ("movie_title", "movie_year"):
                if k in opts:
                    fopts[k] = opts[k]
            sub = pick_thumb_backdrop(items, THUMB_TEMPLATE, {**fopts, "fallbackBackdropAction": "continue"}, _depth + 1)
            sub.update(preset_id=pid, fallback="template")
            return sub
    out.update(url=items[0]["url"], fallback="continue")
    return out


def _label(server_id: str) -> str:
    try:
        from .media_server import get_server_label
        return get_server_label(server_id)
    except Exception:
        return server_id


def _server_images(rating_key: str) -> Dict[str, Any]:
    """The title's own backdrop and logo from its media server (Plex, Jellyfin,
    Emby), cached, as Simposter's own /api/backdrop|logo paths. Used for thumb
    art when TMDb gives no backdrop: no TMDb API key, no TMDb id, or TMDb has none."""
    out: Dict[str, Any] = {"backdrops": [], "logos": [], "source": "server"}
    if not rating_key:
        return out
    from .api import asset_cache as ac
    for kind, fetch, url_of in (("backdrops", ac.fetch_and_cache_backdrop, ac._art_cache_url),
                                ("logos", ac.fetch_and_cache_logo, ac._logo_cache_url)):
        try:
            path = fetch(str(rating_key))
            if path:
                out[kind].append({"url": url_of(str(rating_key), path), "has_text": False, "source": "server"})
        except Exception as e:
            logger.debug("[BATCH] Server %s for %s couldn't be read: %s", kind, rating_key, e)
    return out


def title_images(rating_key: str, tmdb_id: Optional[int], is_tv: bool) -> Dict[str, Any]:
    """TMDb's backdrops and logos for a title, or the media server's own when
    TMDb has no backdrop for it (no TMDb API key, no TMDb id, a TMDb error or
    no backdrops). {} when neither has a backdrop."""
    images: Dict[str, Any] = {}
    if tmdb_id:
        try:
            images = _images(tmdb_id, is_tv)
        except Exception as e:
            logger.info("[BATCH] TMDb images for %s unavailable (%s); trying the media server's", rating_key, e)
            images = {}
    if _pick(images.get("backdrops") or []):
        return images
    server = _server_images(rating_key)
    if server["backdrops"]:
        if not server["logos"] and images.get("logos"):
            server["logos"] = images["logos"]
        return server
    return images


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
        own_server = db.get_server_id_for_rating_key(rating_key) or "plex-1"
        lib = db.get_library_id_for_rating_key(rating_key) or req.library_id
        _gid, copies = mf._copies(own_server, str(lib), "tv" if is_tv else "movie", tmdb_id, tvdb_id)
        copies = [c for c in copies if c["server_id"] in servers] or \
            [{"server_id": own_server, "rating_key": str(rating_key), "library_id": lib}] * (own_server in servers)
        images = title_images(rating_key, tmdb_id, is_tv)
        backdrop = _pick(images.get("backdrops") or [])
        if not backdrop:
            return {"error": "no backdrop found on TMDb or your media server for this title"}
        if getattr(req, "send_backdrops", False):
            if images.get("source") == "server":
                # The only backdrop is the server's own, so there's nothing new to send.
                out["backdrop"] = {"sent": [], "errors": ["no TMDb backdrop (no TMDb API key or match), so the server's own backdrop stays"]}
            else:
                out["backdrop"] = _send_backdrop(copies, backdrop, is_tv, title)
        if getattr(req, "send_thumb_art", False):
            tpl, opts = thumb_render_setup(req.template_id, getattr(req, "thumb_preset_id", None), base_options)
            logo = pick_logo_url(images, opts)
            opts = dict(opts, movie_title=title, movie_year=str(year) if year else "")
            pick = pick_thumb_backdrop(images.get("backdrops") or [], tpl, opts)
            if pick["skip"]:
                want = "with text" if pick["options"].get("backdrop_filter") == "text" else "textless"
                logger.info("[BATCH] %s: no %s backdrop, so no thumb art (the preset's fallback is Skip)", title, want)
                out["thumb_art"] = {"sent": [], "errors": [f"no {want} backdrop, skipped (thumb art preset's fallback)"]}
            else:
                if pick["fallback"] == "template":
                    logger.info("[BATCH] %s: thumb art uses fallback preset %s", title, pick["preset_id"])
                out["thumb_art"] = _send_thumb(copies, pick["url"], logo, tpl, pick["options"], is_tv, title)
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
    return logos[0]["url"] if logos else None


def pick_logo_url(images: Dict[str, Any], options: Optional[Dict[str, Any]]) -> Optional[str]:
    """The logo for thumb art and title cards, picked the way posters pick
    theirs (pr-116 edits): the preset's logo choice (logo_preference, else
    logo_mode: White logo, Color logo, First logo, No logo), the White logo
    fallback setting (Settings) and the language preference. None for No
    logo, or when no logo fits and the fallback is Skip."""
    from .assets.selection import pick_logo, map_logo_mode_to_preference
    opts = options or {}
    mode = str(opts.get("logo_mode") or "first").lower()
    if mode == "none":
        return None
    logos = [i for i in images.get("logos") or [] if isinstance(i, dict) and i.get("url")]
    if not logos:
        return None
    pref = map_logo_mode_to_preference(opts.get("logo_preference") or mode)
    if pref == "first":
        return logos[0]["url"]
    try:
        fallback = db.get_setting("fallback.white_logo_fallback") or "use_next"
        lang = db.get_setting("pref.language") or "en"
        logo = pick_logo(logos, pref, fallback, lang)
    except Exception as e:
        logger.debug("[BATCH] Logo pick failed, using the first logo: %s", e)
        return logos[0]["url"]
    return logo.get("url") if isinstance(logo, dict) else None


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
    img.convert("RGB").save(buf, "JPEG", quality=92, subsampling=0)  # full colour, like every other poster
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
    images = title_images(rating_key, tmdb_id, is_tv)
    if not _pick(images.get("backdrops") or []):
        return {"error": "No backdrop found on TMDb or your media server for this title"}
    if template_id == THUMB_TEMPLATE:  # previewing a thumb art preset itself (Template Manager)
        thumb_preset_id, preset_id = preset_id, None
    if thumb_preset_id:
        tpl = THUMB_TEMPLATE
        base = dict(load_preset_context(THUMB_TEMPLATE, thumb_preset_id, options or {}, log_label="[BATCH_THUMB]").options)
    else:
        tpl = template_id
        base = dict(load_preset_context(template_id, preset_id, options or {}, log_label="[BATCH_THUMB]").options)
    base.update(movie_title=title or "", movie_year=str(year) if year else "")
    pick = pick_thumb_backdrop(images.get("backdrops") or [], tpl, base)
    if pick["skip"]:
        want = "with text" if base.get("backdrop_filter") == "text" else "textless"
        return {"error": f"No {want} backdrop for this title, and the preset's fallback is Skip"}
    return {"image_base64": base64.b64encode(render_thumb(tpl, pick["url"], pick_logo_url(images, base), pick["options"])).decode()}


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
