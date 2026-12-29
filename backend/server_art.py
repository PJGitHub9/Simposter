# backend/server_art.py
"""The media server's own poster as the art for a show or season, for a render
with no TMDb art to use (no TMDb key, or no ids). Movies did this since
v2.1.15 (batch_movie._server_art_choice); shows failed with "TMDB_API_KEY not
set" in Batch Edit's poster pick, preview and render."""

from __future__ import annotations

import logging
from typing import Any, Optional, Tuple

from . import database as db

logger = logging.getLogger("simposter")


def why_for_show(tmdb_id: Any, tvdb_id: Any) -> Optional[str]:
    """Why a show has to be drawn on its server's poster, or None when TMDb (or,
    for a show TMDb doesn't know, TVDB/Fanart) can give art."""
    from . import tmdb_client
    from .config import settings
    if not tmdb_id and not tvdb_id:
        return ("No TMDb or TVDB id for this show (refresh its metadata on the media server, "
                "then scan the library)")
    if tmdb_client.has_key():
        return None
    if tmdb_id or not (settings.TVDB_API_KEY or settings.FANART_API_KEY):
        return "no TMDb key set"
    return None


def show_poster(show_key: str, season_index: Optional[int] = None,
                season_key: Optional[str] = None) -> Tuple[Optional[str], str]:
    """(path the renderer reads, where it came from) for a show's poster or one
    of its seasons' (the show's when the season has none). Never a poster
    Simposter drew overlays on: then its clean copy
    (overlay_only.resolve_base()). (None, why) when there's none to use."""
    from . import overlay_only
    from .rendering import store_render_source
    server_id = db.get_server_id_for_rating_key(show_key) or "plex-1"
    if season_index is not None:
        if not season_key:
            from .api.batch_tv import _list_show_seasons
            try:
                season_key = next((str(s["key"]) for s in _list_show_seasons(show_key, server_id)
                                   if s["index"] == int(season_index)), None)
            except Exception as e:
                logger.debug("[SERVER_ART] Seasons of %s on %s: %s", show_key, server_id, e)
        if season_key:
            base, base_from = overlay_only.resolve_base(server_id, season_key, season_index, is_tv=True)
            if base is not None:
                return store_render_source(base), base_from
    base, base_from = overlay_only.resolve_base(server_id, show_key, None, is_tv=True)
    return (store_render_source(base) if base is not None else None), base_from


def show_choice(why: str, show_key: str, title: str, template_id: str, preset_id: Optional[str], options: dict,
                season_index: Optional[int] = None, season_key: Optional[str] = None):
    """The batch render's AssetChoice for that poster. No logo is added: the
    server's poster already shows the title."""
    from .tmdb_render import AssetChoice
    url, base_from = show_poster(show_key, season_index, season_key)
    if not url:
        raise Exception(f"{why}, and the media server's poster can't be used ({base_from})")
    logger.info("[BATCH TV] %s: %s, so using %s instead of TMDb art", title, why, base_from)
    return AssetChoice(
        poster={"url": url, "source": "media_server", "has_text": True}, poster_url=url, logo_url=None,
        template_id=template_id, preset_id=preset_id, options=dict(options), logo_mode="none",
        poster_fallback_action=None, poster_fallback_template=None, poster_fallback_preset=None,
        logo_fallback_used=False, logo_fallback_template=None, logo_fallback_preset=None, skip_status=None,
    )
