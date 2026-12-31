"""Real send-to-Jellyfin/Emby support -- the capability Quirk #68 explicitly
disabled "Send to Plex" for, rather than leaving a confusing failure, with a
note that real support was separate, later work. This is that work.

Deliberately a NEW, separate module rather than threading a server_id branch
through plexsend.py (large, already complex, Plex-only by design -- see that
file's own docstrings). The two files duplicate some structure (bytes
resolution, cache-update-after-upload) rather than sharing it, matching this
project's own established preference for keeping Plex's working code
completely untouched over a shared abstraction that risks it (see Quirk #61's
identical reasoning for upsert_media_server_movies() vs. bulk_refresh_cache()).

Deliberately scoped to poster/logo/backdrop only (no square_art -- Jellyfin's
own client.upload_image() raises NotImplementedError for it, see Quirk #59).

api_send_poster()/api_send_logo() now DO send Discord/Apprise notifications
(added in the Jellyfin-only-user audit pass -- was deliberately deferred
before, "a reasonable, explicitly-noted simplification for a first version,
not an oversight"), via _notify_manual_send() below -- mirrors plexsend.py's
equivalent manual-send notification (source="manual", the same source string
plexsend.py already uses, so the existing "notify me on manual sends" Settings
toggle governs this too, not a separate one). Title/year are resolved from
cache (db.get_title_for_rating_key()) since MediaServerSendRequest carries
neither -- a cache miss (item never scanned) falls back to the raw item id,
same graceful-degradation pattern the rest of this app already uses (see
CLAUDE.md Quirk #24's identical rating_key fallback for History). The sync
paths (sync_render_to_linked_servers() in this same file, and webhooks.py's
_sync_poster_to_other_servers()) deliberately do NOT get this treatment --
batch.py's own direct-Plex-upload branch has no per-item notification either
(only one summary notification at the very end of a whole batch run, see
send_batch_notification()), so adding one only for the sync branch would be a
NEW inconsistency, not a cleanup.
"""
import base64
from typing import Any, Dict, List, Optional

import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import logger
from ..media_server import get_client, get_server_label, ImageType
from ..save_paths import save_or_cache_render

def _mx_url(url):
    from .. import mediux_client
    return mediux_client.translate_legacy(url)


def _mx_headers(url):
    from .. import mediux_client
    return mediux_client.auth_headers_for(url)


router = APIRouter(prefix="/media-server", tags=["media-server"])


class MediaServerSendRequest(BaseModel):
    rating_key: str
    image_data: Optional[str] = None   # base64 data URL, e.g. "data:image/png;base64,..."
    image_url: Optional[str] = None    # external URL to download
    is_tv: bool = False
    # When given, `rating_key` is treated as the SERIES item id on this server
    # (not the item to upload to directly) and is resolved to that specific
    # season's own item id via find_season_by_index() before uploading. None
    # (the default) preserves the original behavior exactly -- upload
    # straight to `rating_key` (Quirk #100, see MediaServerClient's own
    # docstring for how season resolution actually works).
    season_index: Optional[int] = None
    # Optional explicit hint, used instead of the db.get_server_id_for_rating_key()
    # lookup in _resolve_non_plex_client(). A season's own item id (whether
    # sent here directly, or resolved above via season_index) is never
    # individually scanned/cached -- only the series-level item gets a
    # server_id row -- so that lookup silently defaults to 'plex-1' for any
    # season rating_key and the send is wrongly rejected with "This item is
    # on Plex". The caller (the TV editor's send picker) already knows which
    # server it's targeting and can pass it straight through.
    server_id: Optional[str] = None
    notify: bool = True  # False when the editor sends one combined notification itself
    # What the uploaded preview was rendered from (the manual editors send it),
    # so the poster can be tracked for overlay refresh (Quirk #166):
    # {template_id, preset_id, background_url, logo_url, options, library_id,
    #  source_server_id, meta_rating_key, media_type, title, year, tmdb_id}
    render: Optional[Dict[str, Any]] = None


def _resolve_image_bytes(req: MediaServerSendRequest, art: bool = False) -> tuple:
    """Mirrors plexsend.py's identical art_data/art_url resolution pattern
    (base64 data URL preferred, external URL as fallback) -- see
    api_plex_send_backdrop() for the pattern this was copied from."""
    if req.image_data:
        try:
            header, data = req.image_data.split(",", 1)
            content_type = "image/png" if "png" in header else "image/jpeg"
            return base64.b64decode(data), content_type
        except Exception as e:
            raise HTTPException(400, f"Invalid image_data: {e}")
    if req.image_url:
        from ..middleware.validation import validate_url
        url = validate_url(req.image_url)
        if art:  # a backdrop or thumb art goes out untouched
            from .. import custom_posters
            small = custom_posters.optimized(_mx_url(url))
            if small:
                return small, "image/jpeg"
        try:
            from ..config import EXTERNAL_IMAGE_FETCH_HEADERS
            from ..middleware.validation import safe_get
            r = safe_get(_mx_url(url), timeout=15, headers=EXTERNAL_IMAGE_FETCH_HEADERS, headers_for=_mx_headers)
            r.raise_for_status()
            content_type = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
            return r.content, content_type
        except Exception as e:
            raise HTTPException(500, f"Failed to download image: {e}")
    raise HTTPException(400, "Either image_url or image_data must be provided.")


def _resolve_season_item_id(client, series_item_id: str, season_index: Optional[int], title_hint: str = "?") -> Optional[str]:
    """When season_index is given, resolves the specific season's own item id
    on this server via find_season_by_index() (Quirk #100) -- returns the
    series_item_id unchanged when season_index is None, so every existing
    series-only caller is a strict no-op through this helper. Returns None
    (not the series id) when a season was requested but couldn't be resolved
    -- callers must treat that as "nothing to upload to", never silently
    fall back to the series item."""
    if season_index is None:
        return series_item_id
    resolved = client.find_season_by_index(series_item_id, season_index)
    if not resolved:
        logger.debug("[MEDIA_SERVER_SEND:%s] Could not resolve season %s for series item=%s [%s]",
                     client.server_id, season_index, series_item_id, title_hint)
    return resolved


def _notify_manual_send(rating_key: str, server_id: str, asset_type: str) -> None:
    """Fires the same Discord/Apprise notification plexsend.py's equivalent
    manual sends already do (source="manual", action="sent_to_media_server") --
    best-effort, never raises (a notification failure must never fail the
    send itself, matching every other notification call site in this app)."""
    try:
        from .. import database as db
        from .notifications import send_discord_notification, send_apprise_notification
        title, year = db.get_title_for_rating_key(rating_key)
        library_id = db.get_library_id_for_rating_key(rating_key)
        kwargs = dict(
            title=title or rating_key,
            year=year,
            library_id=library_id,
            source="manual",
            action="sent_to_media_server",
            asset_type=asset_type,
            server_id=server_id,
        )
        send_discord_notification(**kwargs)
        send_apprise_notification(**kwargs)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND:%s] Notification failed: %s", server_id, e)


class SendSummaryNotifyRequest(BaseModel):
    rating_key: str                    # the item as loaded in the editor
    server_ids: List[str]              # every server the send reached
    assets: List[str] = ["poster"]     # e.g. ["poster", "logo"]
    template_id: str = ""
    preset_id: str = ""
    library_id: Optional[str] = None
    title: Optional[str] = None
    year: Optional[int] = None
    image_data: Optional[str] = None   # base64 data URL to attach (the rendered poster)
    image_url: Optional[str] = None    # or an external image URL (a picked TMDb/Fanart logo/backdrop)


@router.post("/notify-send")
def api_notify_send_summary(req: SendSummaryNotifyRequest):
    """One Discord/Apprise notification for a whole editor send (poster and/or
    logo to one or more servers), instead of one per upload. The editor sends
    its uploads with notify=false, then calls this once with every server that
    succeeded. Best-effort: a notification failure never fails anything."""
    server_ids = [s for s in dict.fromkeys(req.server_ids) if s]
    if not server_ids:
        return {"status": "skipped"}
    # Plex (when included) leads the "Action" line; the rest go in "Also synced to".
    if "plex-1" in server_ids:
        server_ids = ["plex-1"] + [s for s in server_ids if s != "plex-1"]
    try:
        from .. import database as db
        from .notifications import send_discord_notification, send_apprise_notification
        title, year = req.title, req.year
        if not title:
            title, cached_year = db.get_title_for_rating_key(req.rating_key)
            year = year or cached_year
        library_id = req.library_id or db.get_library_id_for_rating_key(req.rating_key)
        poster_data = None
        if req.image_data:
            try:
                encoded = req.image_data.split(",", 1)[1] if "," in req.image_data else req.image_data
                poster_data = base64.b64decode(encoded)
            except Exception:
                poster_data = None
        elif req.image_url:
            # A logo/backdrop picked from TMDb/Fanart has no upload bytes, so
            # fetch it for the notification thumbnail (best-effort, size-capped).
            try:
                from ..config import EXTERNAL_IMAGE_FETCH_HEADERS
                from ..middleware.validation import validate_url, safe_get
                r = safe_get(_mx_url(validate_url(req.image_url)), timeout=10, headers=EXTERNAL_IMAGE_FETCH_HEADERS, headers_for=_mx_headers)
                if r.ok and len(r.content) <= 8_000_000:
                    poster_data = r.content
            except Exception as e:
                logger.debug("[MEDIA_SERVER_SEND] Could not fetch notification image: %s", e)
        assets = [a for a in dict.fromkeys(req.assets) if a] or ["poster"]
        kwargs = dict(
            title=title or req.rating_key,
            year=year,
            template_id=req.template_id,
            preset_id=req.preset_id,
            library_id=library_id,
            source="manual",
            action="sent_to_media_server",
            asset_type="+".join(assets),
            server_id=server_ids[0],
            synced_server_ids=server_ids[1:],
        )
        send_discord_notification(**kwargs, poster_data=poster_data)
        send_apprise_notification(**kwargs, poster_data=poster_data)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] Summary notification failed: %s", e)
    return {"status": "ok"}


@router.get("/resolve-season-item")
def api_resolve_season_item(server_id: str, series_item_id: str, season_index: int):
    """Resolves a specific season's own item id on `server_id`, given that
    server's already-known SERIES item id (e.g. from a merged item's
    `other_servers`, Quirk #67/#75) and a season index. Used by the TV
    editor's multi-server preview toggle/send picker (Quirk #100) to build a
    season-scoped linkedServers list -- `other_servers` only ever carries
    series-level rating_keys (Phase 4b's dedup is show-level only), so a
    season target needs this extra resolution step the series case doesn't.
    Read-only, no upload -- a thin wrapper around find_season_by_index()."""
    client = get_client(server_id)
    if not client:
        raise HTTPException(404, f"No configured/enabled media server for server_id={server_id}")
    item_id = client.find_season_by_index(series_item_id, season_index)
    return {"item_id": item_id}


def _resolve_non_plex_client(rating_key: str, server_id_hint: Optional[str] = None):
    """Every caller here only makes sense for a non-Plex item (Plex already
    has its own send flow, plexsend.py) -- resolves and validates the
    server_id the same way fetch_and_cache_poster()/art_cache.py already do
    (Quirk #65), rejecting a Plex or unconfigured server_id with a clear
    error rather than silently no-op'ing.

    server_id_hint: use this instead of the DB lookup when given -- required
    for a season item id, which (unlike a movie/series rating_key) is never
    individually cached with its own server_id row, so the lookup alone
    would always misresolve it to the 'plex-1' default and reject the send."""
    from .. import database as db
    server_id = server_id_hint or db.get_server_id_for_rating_key(rating_key)
    if server_id == "plex-1":
        raise HTTPException(400, "This item is on Plex -- use /api/plex/send instead.")
    client = get_client(server_id)
    if not client:
        raise HTTPException(404, f"No configured/enabled media server for rating_key={rating_key} (server_id={server_id})")
    return server_id, client


def _server_type_of(server_id: str) -> str:
    try:
        from .. import mediux_follow as mf
        return mf._server_type(server_id)
    except Exception:
        return ""


_STALE_ID_MESSAGE = ("This title isn't on the server under the id Simposter has, and it couldn't be found "
                     "again by its TMDb/TVDB id. Scan the library in Simposter, then try again.")


def is_not_found_error(e: Exception) -> bool:
    """True for an HTTP 404 from a media server call (requests.HTTPError)."""
    return getattr(getattr(e, "response", None), "status_code", None) == 404


def refresh_stale_item_id(server_id: str, client, rating_key: str) -> Optional[str]:
    """Jellyfin/Emby give an item a new id when they re-import its file, so a
    cached id can stop working until the next scan. Look the item up again by
    its TMDb/TVDB id in the same library; if it's there under a new id, move
    the cached rows to that id and return it. None when there's nothing better
    to try (not cached, no external id, not found, or the same id)."""
    if server_id == "plex-1":
        return None
    from .. import database as db
    ident = db.get_cached_item_identity(rating_key)
    if not ident or ident.get("server_id") != server_id:
        return None
    if not (ident.get("tmdb_id") or ident.get("tvdb_id")):
        return None
    try:
        new_id = client.find_item_by_external_id(
            ident.get("tmdb_id"), ident.get("tvdb_id"), ident["media_type"],
            library_id=ident.get("library_id"),
        )
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND:%s] Re-lookup of %s failed: %s", server_id, rating_key, e)
        return None
    if not new_id or str(new_id) == str(rating_key):
        return None
    db.rekey_media_server_item(server_id, rating_key, str(new_id))
    logger.info("[MEDIA_SERVER_SEND:%s] '%s' was re-imported on the server: %s is now %s",
                server_id, ident.get("title") or rating_key, rating_key, new_id)
    return str(new_id)


def upload_with_stale_retry(server_id: str, client, rating_key: str, season_index: Optional[int], upload) -> tuple:
    """Run upload(item_id) for this item (or its season), and if the server
    says the id no longer exists, find the item again by TMDb/TVDB id and try
    once more. Returns (item_id uploaded to, current rating_key). Raises an
    HTTPException 404 when the item can't be found; other upload errors are
    raised as they are."""
    item_id = _resolve_season_item_id(client, rating_key, season_index)
    if item_id:
        try:
            upload(item_id)
            return item_id, rating_key
        except Exception as e:
            if not is_not_found_error(e):
                raise
    # Either the upload 404ed, or the season couldn't be found under this
    # series id (a stale series id lists no seasons at all).
    new_key = refresh_stale_item_id(server_id, client, rating_key)
    if not new_key:
        if item_id is None:
            raise HTTPException(404, f"Could not resolve season {season_index} for series {rating_key} on {server_id}")
        raise HTTPException(404, _STALE_ID_MESSAGE)
    item_id = _resolve_season_item_id(client, new_key, season_index)
    if not item_id:
        raise HTTPException(404, f"Could not resolve season {season_index} for series {new_key} on {server_id}")
    upload(item_id)
    return item_id, new_key


def _upload_poster_and_verify(client, server_id: str, item_id: str, image_bytes: bytes, content_type: str, is_collection: bool = False) -> None:
    """Core upload+verify-diagnostic logic for a poster, factored out of
    api_send_poster() so batch.py's multi-server sync (which already has a
    resolved (client, item_id) pair from find_item_by_external_id() rather
    than a rating_key to look up via _resolve_non_plex_client()) can reuse
    the exact same upload call and Quirk #77 verification diagnostics
    instead of a third independent copy of this logic. Raises on a genuine
    upload failure (caller's responsibility to catch/report); the
    verification re-fetch is purely diagnostic and never raises.

    `is_collection` (default False, so every existing caller is unaffected)
    threads through to PlexClient.upload_image()'s own is_collection flag --
    a Plex collection's poster write has to go to /library/collections/{id}/
    posters, not /library/metadata/{id}/posters (see plexsend.py's
    _plex_media_segment()). Jellyfin/Emby ignore it (no such URL distinction
    there -- interface parity only, same as upload_image()'s own doc)."""
    client.upload_image(item_id, ImageType.POSTER, image_bytes, content_type, is_collection=is_collection)
    from .. import poster_drift
    poster_drift.record_sent(server_id, item_id, image_bytes)

    # A 200 from upload_image() only proves the server ACCEPTED the request --
    # not that it actually stored the new image (see CLAUDE.md Quirk #36's
    # plex_add_label() precedent for the identical class of bug: a bare HTTP
    # success status is not proof a field/asset edit actually took effect).
    # Re-fetch immediately and compare size against what was just sent -- a
    # missing image or a size wildly different from what was uploaded is a
    # strong signal the upload didn't really apply, even though nothing
    # raised. Purely diagnostic (logged, not surfaced as a request failure —
    # a verification-fetch problem of its own isn't proof the upload failed
    # either), specifically to give real data the next time this is tried,
    # rather than continuing to guess from a clean-looking log.
    try:
        verify_bytes = client.download_image(item_id, ImageType.POSTER)
        sent_len = len(image_bytes)
        got_len = len(verify_bytes) if verify_bytes is not None else 0
        # A relative threshold, not a fixed byte count -- Jellyfin may
        # legitimately re-encode/re-compress on its end, so an exact or
        # near-exact match isn't guaranteed even on a genuine success; the
        # real signal worth flagging is "way smaller than what was sent"
        # (e.g. still returning an old, unrelated, or placeholder image)
        # rather than any difference at all.
        if verify_bytes is None:
            logger.warning(
                "[MEDIA_SERVER_SEND:%s] Poster upload returned success but re-fetching immediately after found NO image at all for item_id=%s (sent %d bytes) -- the upload likely did not actually apply",
                server_id, item_id, sent_len,
            )
        elif sent_len > 0 and got_len < sent_len * 0.5 and type(client).__name__ != "SiloClient":
            # (Silo always stores its own WebP, so its copy is normally much
            # smaller than the PNG sent; a size check means nothing there.)
            logger.warning(
                "[MEDIA_SERVER_SEND:%s] Poster upload returned success but re-fetched image (%d bytes) is far smaller than what was sent (%d bytes) for item_id=%s -- may still be showing an old/different image",
                server_id, got_len, sent_len, item_id,
            )
        else:
            logger.debug(
                "[MEDIA_SERVER_SEND:%s] Poster upload verified -- re-fetched %d bytes vs. %d bytes sent for item_id=%s",
                server_id, got_len, sent_len, item_id,
            )
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND:%s] Post-upload verification fetch failed (non-fatal): %s", server_id, e)


def _cache_poster_after_upload(item_id: str, image_bytes: bytes, content_type: str, is_tv: Optional[bool] = None) -> Optional[str]:
    """Updates the local poster disk cache + the resend cache after a
    successful non-Plex poster upload -- factored out of api_send_poster()
    for the same reuse reason as _upload_poster_and_verify() above. Never
    raises; returns the new cache URL, or None if either write failed.

    TV shows and seasons live in the TV poster cache (tv_<id> files, served
    by /api/tv-show/<id>/poster), not the movie one; writing the movie cache
    for them left the editor's "current poster" for a Jellyfin/Emby show or
    season stale after a send. is_tv=None looks the item up in tv_cache."""
    new_poster_url = None
    try:
        from .. import cache as cache_mod
        from .. import database as db
        if is_tv is None:
            with db.get_db() as conn:
                is_tv = conn.execute("SELECT 1 FROM tv_cache WHERE rating_key = ?", (str(item_id),)).fetchone() is not None
        if is_tv:
            from .tv_shows import _save_poster_cache as _tv_save, _poster_cache_url as _tv_url
            saved = _tv_save(item_id, image_bytes, content_type)
            if saved:
                new_poster_url = _tv_url(item_id, saved)
                cache_mod.update_tv_poster(item_id, new_poster_url)  # no-op for a season (no tv_cache row)
        else:
            from .movies import _save_poster_cache, _poster_cache_url
            saved = _save_poster_cache(item_id, image_bytes, content_type)
            if saved:
                new_poster_url = _poster_cache_url(item_id, saved)
                cache_mod.update_poster(item_id, new_poster_url)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] Failed to update poster cache after upload for item_id=%s: %s", item_id, e)

    # Also feeds the SAME resend cache plexsend.py's api_plex_send() writes to
    # (save_or_cache_render()) -- this was missing entirely before, which
    # meant a poster sent to Jellyfin never showed up as resendable: the
    # grid's paper-airplane resend arrow (MovieCard.vue) is gated on whether
    # /api/render-cache/cached-keys knows about this rating_key, and that
    # endpoint only ever finds what save_or_cache_render() has written.
    # User-reported directly: "the arrow to send posters isnt there when
    # its on the jellyfin poster view." Deliberately passes ctx=None (always
    # the hidden internal cache, never the visible asset-folder path) rather
    # than building a real SaveContext -- "save to asset folder on send"
    # resolves {folder} from Plex's own metadata (get_media_folder_name()),
    # which has no Jellyfin equivalent wired up yet; falling back to the
    # hidden cache unconditionally is a safe, correct simplification (the
    # poster is still genuinely resendable), just not asset-folder-aware for
    # a Jellyfin-sourced send specifically.
    try:
        save_or_cache_render(item_id, image_bytes, None)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] Failed to update resend cache after upload for item_id=%s: %s", item_id, e)

    return new_poster_url


def _cache_logo_after_upload(item_id: str, image_bytes: bytes, content_type: str, is_tv: bool = False) -> Optional[str]:
    """Updates the local logo disk cache + DB logo_url after a successful
    non-Plex logo upload -- factored out of api_send_logo() for the same
    reuse reason as the poster helpers above. Never raises."""
    new_logo_url = None
    try:
        from .. import database as db
        from .movies import _save_logo_cache, _logo_cache_url
        saved = _save_logo_cache(item_id, image_bytes, content_type)
        if saved:
            new_logo_url = _logo_cache_url(item_id, saved)
            if is_tv:
                db.update_tv_logo_url(item_id, new_logo_url)
            else:
                db.update_movie_logo_url(item_id, new_logo_url)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] Failed to update logo cache after upload for item_id=%s: %s", item_id, e)
    return new_logo_url


def refresh_local_art_cache(item_id: str, asset: str, image_bytes: bytes, content_type: str) -> None:
    """After an upload that didn't go through the send endpoints (Media Mirror,
    Silo's shared-poster siblings), point Simposter's own cached poster, logo
    or backdrop for this item at the image just sent, so the Movies/Logos/
    Backdrops pages show it without waiting for the next scan. Never raises."""
    try:
        from .. import database as db
        if asset == "poster":
            _cache_poster_after_upload(item_id, image_bytes, content_type)
            return
        with db.get_db() as conn:
            is_tv = conn.execute("SELECT 1 FROM tv_cache WHERE rating_key = ?", (str(item_id),)).fetchone() is not None
        if asset == "logo":
            _cache_logo_after_upload(item_id, image_bytes, content_type, is_tv=is_tv)
        elif asset == "backdrop":
            from .movies import _save_art_cache, _art_cache_url, _art_thumbnail
            saved = _save_art_cache(item_id, image_bytes, content_type)
            if saved:
                _art_thumbnail(item_id, saved)
                (db.update_tv_art_url if is_tv else db.update_movie_art_url)(item_id, _art_cache_url(item_id, saved))
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] Could not refresh the local %s cache for %s: %s", asset, item_id, e)


def _record_editor_render(req: "MediaServerSendRequest", server_id: str, item_id: str, current_key: Optional[str] = None) -> None:
    """Track a manual-editor poster sent to Jellyfin/Emby for overlay refresh.
    Metadata is rebuilt the same way the preview built it (from the item the
    editor rendered, meta_rating_key). Never raises."""
    try:
        from ..config import inject_plex_media_metadata
        from ..overlay_refresh import record_send, library_in_group
        r = req.render or {}
        template_id = r.get("template_id")
        if not template_id:
            return
        media_type = "tv" if (r.get("media_type") in ("tv", "tv-show") or req.is_tv) else "movie"
        opts = dict(r.get("options") or {})
        # The preview endpoint sets these from the request body the same way.
        opts["movie_title"] = r.get("title") or ""
        opts["movie_year"] = r.get("year") or ""
        if r.get("preset_id"):
            opts["preset_id"] = r["preset_id"]
        meta_key = str(r.get("meta_rating_key") or req.rating_key)
        if current_key and meta_key == str(req.rating_key):
            meta_key = str(current_key)  # the item was re-imported under a new id
        from .. import database as _db
        # A collection's TMDb id is a collection id; it must not be used as a movie id.
        is_collection = r.get("media_type") == "collection" or _db.is_collection_key(meta_key) or _db.is_collection_key(req.rating_key)
        render_tmdb_id = None if is_collection else r.get("tmdb_id")
        inject_plex_media_metadata(opts, meta_key, tmdb_id=render_tmdb_id, is_tv=media_type == "tv")
        library_id = library_in_group(r.get("source_server_id") or server_id, r.get("library_id"), media_type, server_id)
        record_send(
            server_id, item_id, template_id=template_id, options=opts,
            background_url=r.get("background_url"), logo_url=r.get("logo_url"),
            media_type=media_type, library_id=library_id,
            season_index=req.season_index if req.season_index is not None else r.get("season_index"),
            tmdb_id=render_tmdb_id, title=r.get("title"), year=r.get("year"),
            is_collection=is_collection,
        )
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND] overlay refresh record failed for %s: %s", item_id, e)


def _editor_render_for_server(req: "MediaServerSendRequest", server_id: str):
    """The editor's poster rendered again for `server_id` when an overlay's
    "Media server" rule comes out differently there than for the server the
    preview was made for. None means send the preview as it is."""
    r = req.render or {}
    template_id = r.get("template_id")
    if not template_id or not r.get("background_url"):
        return None
    try:
        from .. import database as db
        from ..overlay_engine import overlay_elements_for_options, media_server_outcome
        opts = dict(r.get("options") or {})
        meta_key0 = str(r.get("meta_rating_key") or req.rating_key)
        if r.get("media_type") == "collection" or db.is_collection_key(meta_key0):
            return None  # v1.9.162: collection posters have no overlays, so the preview is it
        elements = overlay_elements_for_options(opts, template_id)
        if not any(str(c.get("field") or "").lower() == "media_server"
                   for e in elements for c in (e.get("conditions") or []) if isinstance(c, dict)):
            return None
        meta_key = str(r.get("meta_rating_key") or req.rating_key)
        preview_server = db.get_server_id_for_rating_key(meta_key) or "plex-1"
        if media_server_outcome(elements, preview_server) == media_server_outcome(elements, server_id):
            return None
        from ..config import inject_plex_media_metadata
        from ..rendering import render_poster_image
        opts["movie_title"] = r.get("title") or ""
        opts["movie_year"] = r.get("year") or ""
        if r.get("preset_id"):
            opts["preset_id"] = r["preset_id"]
        is_tv = r.get("media_type") in ("tv", "tv-show") or req.is_tv
        is_collection = r.get("media_type") == "collection" or db.is_collection_key(meta_key)
        inject_plex_media_metadata(opts, meta_key, tmdb_id=None if is_collection else r.get("tmdb_id"), is_tv=is_tv)
        opts["metadata"] = dict(opts.get("metadata") or {}, media_server=server_id)
        opts["skip_fallback"] = True
        return render_poster_image(template_id, r["background_url"], r.get("logo_url"), opts)
    except Exception as e:
        logger.warning("[MEDIA_SERVER_SEND] Couldn't render the poster for %s, sending the preview: %s", server_id, e)
        return None


@router.post("/send-poster")
def api_send_poster(req: MediaServerSendRequest):
    server_id, client = _resolve_non_plex_client(req.rating_key, req.server_id)
    image_bytes, _content_type = _resolve_image_bytes(req)

    from io import BytesIO
    from PIL import Image
    from .save import encode_poster_for_plex
    # Reused despite the Plex-specific name -- it's a generic RGB-flatten +
    # tiered-PNG-then-JPEG-under-size-limit encode (Quirk #12), not coupled to
    # Plex's own upload beyond the size cap it enforces, which is a reasonable
    # safety net for any destination. Takes a PIL Image, not raw bytes (unlike
    # normalize_logo_for_plex()/normalize_backdrop_for_plex() below) -- decode
    # first.
    img = _editor_render_for_server(req, server_id) or Image.open(BytesIO(image_bytes))
    image_bytes, content_type = encode_poster_for_plex(img, for_plex=False)

    try:
        item_id, current_key = upload_with_stale_retry(
            server_id, client, req.rating_key, req.season_index,
            lambda iid: _upload_poster_and_verify(client, server_id, iid, image_bytes, content_type),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[MEDIA_SERVER_SEND:%s] Poster upload failed rating_key=%s: %s", server_id, req.rating_key, e)
        if req.render:
            _record_editor_history(req, server_id, req.rating_key, req.rating_key, None, error=str(e))
        raise HTTPException(500, f"Failed to upload poster: {e}")

    new_poster_url = _cache_poster_after_upload(item_id, image_bytes, content_type,
                                                is_tv=True if (req.is_tv or req.season_index is not None) else None)

    logger.info("[MEDIA_SERVER_SEND:%s] Poster sent for item_id=%s%s", server_id, item_id,
                f" (season {req.season_index} of series {current_key})" if req.season_index is not None else "")
    # current_key (not item_id) -- only the series/movie-level id is ever
    # scanned/cached with its own title/library_id row (Quirk #100); a
    # season-resolved item_id is never individually cached, so looking it up
    # directly would always miss.
    if req.notify:
        _notify_manual_send(current_key, server_id, "poster")
    if req.render:
        _record_editor_render(req, server_id, item_id, current_key)
        _record_editor_history(req, server_id, item_id, current_key, image_bytes)
    return {"status": "ok", "poster_url": new_poster_url, "item_id": item_id, "rating_key": current_key}


def _record_editor_history(req: "MediaServerSendRequest", server_id: str, item_id: str,
                           current_key: Optional[str], image_bytes: Optional[bytes],
                           error: Optional[str] = None) -> None:
    """History row for a poster the editor sent to Jellyfin/Emby (Plex sends
    write their own in plexsend.py). Only editor sends (they carry `render`):
    other callers of api_send_poster() record their own rows. Never raises."""
    try:
        from .. import database as db
        r = req.render or {}
        key = str(current_key or req.rating_key)
        season = req.season_index if req.season_index is not None else r.get("season_index")
        if season is not None:
            # A season isn't cached under its own id, and a lookup would find
            # this season's previous History row, which already has the
            # " - Season N" suffix. The editor sends the show's own title.
            title, year = r.get("title"), r.get("year")
            if not title:
                title, year = db.get_title_for_rating_key(key)
                title = (title or "").split(" - Season ")[0].split(" - Specials")[0] or None
        else:
            title, year = db.get_title_for_rating_key(key)
            title = title or r.get("title")
            year = year or r.get("year")
        if season is not None and title:
            title = f"{title} - {'Specials' if season == 0 else f'Season {season}'}"
        library_id = db.get_library_id_for_rating_key(key)
        if not library_id and r.get("library_id"):
            # The editor's library is the item's home server's; find this
            # server's library in the same group.
            from ..overlay_refresh import library_in_group
            media_type = "tv" if (req.is_tv or r.get("media_type") == "tv") else "movie"
            library_id = library_in_group(r.get("source_server_id") or "plex-1", str(r["library_id"]),
                                          media_type, server_id) or str(r["library_id"])
        db.record_poster_history(
            rating_key=item_id,
            library_id=library_id,
            title=title,
            year=year,
            template_id=r.get("template_id"),
            preset_id=r.get("preset_id"),
            action="failed" if error else "sent_to_media_server",
            source="manual",
            poster_data=image_bytes,
            server_id=server_id,
            status="failed" if error else "success",
            error_message=error,
        )
    except Exception as e:
        logger.debug("[HISTORY] Failed to record manual send to %s: %s", server_id, e)


@router.post("/send-logo")
def api_send_logo(req: MediaServerSendRequest):
    server_id, client = _resolve_non_plex_client(req.rating_key, req.server_id)
    image_bytes, content_type = _resolve_image_bytes(req)

    from .save import normalize_logo_for_plex
    image_bytes, content_type = normalize_logo_for_plex(image_bytes, content_type)

    try:
        item_id, current_key = upload_with_stale_retry(
            server_id, client, req.rating_key, req.season_index,
            lambda iid: client.upload_image(iid, ImageType.LOGO, image_bytes, content_type),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[MEDIA_SERVER_SEND:%s] Logo upload failed rating_key=%s: %s", server_id, req.rating_key, e)
        raise HTTPException(500, f"Failed to upload logo: {e}")

    new_logo_url = _cache_logo_after_upload(item_id, image_bytes, content_type, is_tv=req.is_tv)

    logger.info("[MEDIA_SERVER_SEND:%s] Logo sent for item_id=%s%s", server_id, item_id,
                f" (season {req.season_index} of series {current_key})" if req.season_index is not None else "")
    if req.notify:
        _notify_manual_send(current_key, server_id, "logo")
    try:
        from .. import mediux_follow
        mediux_follow.on_manual_send(current_key, server_id, "logo", season_index=req.season_index)
    except Exception:
        pass
    return {"status": "ok", "logo_url": new_logo_url, "item_id": item_id, "rating_key": current_key}


def sync_render_to_linked_servers(
    tmdb_id: Optional[int],
    media_type: str,          # "movie" | "tv" -- matches MediaServerClient.find_item_by_external_id()'s convention
    library_id: Optional[str],
    target_ids: List[str],
    poster_bytes: Optional[bytes] = None,
    poster_content_type: Optional[str] = None,
    logo_bytes: Optional[bytes] = None,
    logo_content_type: Optional[str] = None,
    title_hint: str = "?",
    season_index: Optional[int] = None,
    tvdb_id: Optional[int] = None,
    source_server_id: str = "plex-1",
    known_item_ids: Optional[Dict[str, str]] = None,
    poster_for_server=None,
    report: Optional[List[Dict]] = None,
) -> List[Dict[str, str]]:
    """Sends already-rendered poster/logo bytes (whichever are given -- both
    are optional and independent) to whichever of `target_ids` are BOTH
    requested AND actually linked to `library_id` via a Library Group
    (Quirk #62/#64) -- the same group-scoping fix Quirk #95 applied to
    webhook cross-server sync (_sync_poster_to_other_servers() in
    webhooks.py, a separate, not-yet-unified implementation of a similar
    idea -- see that function's own docstring), applied here so a caller
    (batch.py's multi-server send, Quirk #95's follow-up) can't reach an
    enabled-but-unlinked server just because a requested target happens to
    also have a matching tmdb_id. Returns a list of {"server_id", "item_id"}
    dicts, one per server actually synced to (poster and/or logo -- a partial
    per-item failure on one asset type doesn't exclude a server that
    succeeded on the other). `item_id` is the resolved item's own id ON THAT
    SERVER (Plex rating_key, or a Jellyfin/Emby GUID) -- deliberately NOT just
    a bare list of server_ids (that's all this returned before Quirk #112),
    since callers need the real id to write a meaningful poster_history row
    for the sync (rating_key=item_id, server_id=server_id) -- see the
    "History not showing it" gap Quirk #112 closes.
    'plex-1' IS a valid target here (as of Quirk #110) -- PlexClient fully
    implements find_item_by_external_id()/upload_image()/find_season_by_index()
    (Quirk #58/#100) the same as any other MediaServerClient, so this function
    genuinely works for Plex too. This matters for a merged item currently
    displayed under a NON-Plex identity (rating_key is Jellyfin/Emby's, not
    Plex's) -- batch.py's direct rating_key-based Plex upload can never reach
    Plex for that item, so it instead asks this function to resolve the item's
    real Plex-side identity via tmdb_id, exactly as it already does for a
    Jellyfin/Emby target. Most callers still only ever pass non-Plex ids here
    -- Plex's own direct upload path (with its full label/retry-queue/history
    side effects) stays the better path whenever rating_key genuinely already
    IS the Plex identity; this is purely additive, not a replacement.

    `season_index` (Quirk #100): when given, `tmdb_id` still identifies the
    SHOW (tmdb_id has no reliable per-season identity), and each linked
    server's SERIES item (resolved via find_item_by_external_id() exactly as
    before) is then further resolved to that specific season via
    find_season_by_index() -- a server where the season can't be resolved is
    skipped for this sync, same as an unmatched series would be, never a hard
    failure for the others.

    `tvdb_id`: REQUIRED (not merely helpful) for `media_type == "tv"` to ever
    resolve anything at all -- both PlexClient's and JellyfinClient's own
    find_item_by_external_id() implementations only match a TV show via its
    tvdb:// GUID (matching this app's pre-existing, Quirk #25-established
    convention -- Plex webhooks have always matched TV shows by tvdb_id, never
    tmdb_id), and return None immediately, before any network call is even
    attempted, whenever tvdb_id is falsy. This function omitted the parameter
    entirely until Quirk #111 and always passed a hardcoded `None` in its
    place, meaning it silently could not resolve a single TV show on any
    target server -- Plex or Jellyfin/Emby -- despite every earlier Quirk in
    this area (#96/#99/#100/#110) believing it had been verified working,
    because every one of those tests used a mock configured to return a
    truthy value unconditionally, which never exercised this real
    argument-gating check. See Quirk #111 for the full story.

    `source_server_id` (Quirk #132): the server the CALLING item's own
    `library_id` actually belongs to -- defaults to "plex-1" since every
    caller before Phase 8a only ever had a Plex-anchored library_id, but
    get_library_group_members() requires the EXACT (server_id, library_id)
    pair that's a real member of the group, not just any library_id -- a
    standalone Jellyfin/Emby-only LibraryGroup (Quirk #116, no Plex member
    at all) has a non-Plex library_id as its anchor, and hardcoding
    "plex-1" here meant that pair could never match any group member, so
    this function silently returned [] for every batch item browsed from
    a Plex-less group's own tab, no matter how correctly everything else
    was configured.

    `known_item_ids`: {server_id: item id} the caller already has, e.g. the
    batch item's own rating_key on its own server. Used as-is instead of a
    TMDb/TVDB lookup, and that server is always allowed (it's where the item
    came from). Without this, an item browsed under its Jellyfin copy only
    reached Jellyfin if the TMDb lookup there succeeded.

    `report`: when given, gets one entry per requested server with the poster
    (and logo) outcome -- sent / not_sent / not_on_server / failed and why
    (batch_runs.add_report()), for the Batch Edit run summary (Quirk #253).
    The return value is unchanged."""
    from ..batch_runs import add_report as _add_report

    def _note(sid, outcome, reason=None):
        _add_report(report, sid,
                    (outcome, reason) if poster_bytes else None,
                    (outcome, reason) if logo_bytes else None)

    known_item_ids = {k: str(v) for k, v in (known_item_ids or {}).items() if k and v}
    # v2.1.12: a show is matched by its TVDB id, so a TVDB-only show still syncs.
    if not target_ids or (not tmdb_id and not known_item_ids and not (media_type == "tv" and tvdb_id)):
        for t in target_ids or []:
            if t:
                _note(t, "not_sent", "no TMDb id for this title")
        return []
    from ..config import get_library_group_members
    linked = get_library_group_members(source_server_id, str(library_id or ""), media_type) if library_id else None
    # Keep each linked member's OWN library_id, not just its server_id --
    # a real, live-reported bug (Gran Turismo existing in both a linked
    # "4k-Movies" Jellyfin library and an untracked "Movies" library on the
    # same server) traced to this being discarded here, so
    # find_item_by_external_id() searched the whole server unscoped and
    # could resolve to the wrong same-tmdb_id item nondeterministically.
    allowed = {sid: lid for sid, lid in (linked or [])}
    # The item's OWN library is always a valid target, group or no group.
    # get_library_group_members() returns None for a single-member group (by
    # design -- "nothing to merge" for the browsing grid), which made a
    # Jellyfin-only group's own webhook/batch send silently deliver nowhere:
    # it rendered fine, then had no allowed target. The group-scoping guard
    # exists to stop syncs to OTHER, unlinked libraries -- the source library
    # itself was never the risk.
    if library_id and source_server_id:
        allowed.setdefault(source_server_id, str(library_id))
    for sid in known_item_ids:
        allowed.setdefault(sid, None)
    requested = {t for t in target_ids if t}
    to_sync = requested & allowed.keys()
    if not to_sync:
        if requested:
            logger.warning(
                "[MEDIA_SERVER_SEND] Nothing sent for [%s]: requested %s, but only %s are linked to library %s",
                title_hint, sorted(requested), sorted(allowed.keys()), library_id,
            )
        for t in requested:
            _note(t, "not_sent", "not linked to this library's group")
        return []

    skipped = sorted(requested - to_sync)
    if skipped:
        logger.info("[MEDIA_SERVER_SEND] Not sending [%s] to %s: not linked to library %s",
                    title_hint, ", ".join(get_server_label(s) for s in skipped), library_id)
        for t in skipped:
            _note(t, "not_sent", "not linked to this library's group")

    synced: List[Dict[str, str]] = []
    for server_id in to_sync:
        client = get_client(server_id)
        if not client:
            logger.info("[MEDIA_SERVER_SEND] Not sending [%s] to %s: that server isn't configured or is disabled",
                        title_hint, server_id)
            _note(server_id, "not_sent", "server isn't configured or is disabled")
            continue
        try:
            if server_id in known_item_ids:
                # The caller's own item on this server: already the right item
                # (for a season, the season itself), no lookup needed.
                item_id = known_item_ids[server_id]
            else:
                series_item_id = client.find_item_by_external_id(tmdb_id, tvdb_id, media_type, library_id=allowed.get(server_id)) if tmdb_id or tvdb_id else None
                if not series_item_id:
                    logger.info("[MEDIA_SERVER_SEND:%s] Not sending [%s]: no item with TMDb %s%s in its linked library",
                                server_id, title_hint, tmdb_id, f" / TVDB {tvdb_id}" if tvdb_id else "")
                    _note(server_id, "not_on_server",
                          f"no item with {'TVDB ' + str(tvdb_id) if media_type == 'tv' and tvdb_id else 'TMDb ' + str(tmdb_id)} in its linked library")
                    continue
                item_id = _resolve_season_item_id(client, series_item_id, season_index, title_hint)
            if not item_id:
                # Series resolved fine, but this specific season didn't --
                # skip this server for this sync rather than falling back to
                # the series item (which would silently overwrite the show's
                # own poster with a season's).
                _note(server_id, "not_sent", f"season {season_index} not found on this server")
                continue
        except Exception as e:
            logger.warning("[MEDIA_SERVER_SEND:%s] Sync failed for tmdb_id=%s [%s]: %s", server_id, tmdb_id, title_hint, e)
            _note(server_id, "failed", str(e))
            continue
        did_something = False
        poster_res = logo_res = None
        sent_poster = None  # the poster this server actually got (its own render, maybe)
        try:
            if poster_bytes:
                # A poster whose overlays use the "Media server" rule may need
                # its own render for this server (poster_for_server returns it).
                p_bytes, p_ct = poster_bytes, poster_content_type or "image/png"
                if poster_for_server is not None:
                    alt = poster_for_server(server_id)
                    if alt:
                        p_bytes, p_ct = alt
                _upload_poster_and_verify(client, server_id, item_id, p_bytes, p_ct)
                _cache_poster_after_upload(item_id, p_bytes, p_ct, is_tv=(media_type == "tv"))
                did_something = True
                poster_res = ("sent", None)
                sent_poster = p_bytes
        except Exception as e:
            logger.warning("[MEDIA_SERVER_SEND:%s] Poster sync failed for tmdb_id=%s [%s]: %s", server_id, tmdb_id, title_hint, e)
            poster_res = ("failed", str(e))
        try:
            if logo_bytes:
                client.upload_image(item_id, ImageType.LOGO, logo_bytes, logo_content_type or "image/png")
                _cache_logo_after_upload(item_id, logo_bytes, logo_content_type or "image/png", is_tv=(media_type == "tv"))
                did_something = True
                logo_res = ("sent", None)
        except Exception as e:
            logger.warning("[MEDIA_SERVER_SEND:%s] Logo sync failed for tmdb_id=%s [%s]: %s", server_id, tmdb_id, title_hint, e)
            logo_res = ("failed", str(e))
        _add_report(report, server_id, poster_res, logo_res)
        if did_something:
            # poster_bytes: what this server got, for its History row and drift
            # fingerprint (v1.9.100: a per-server render was fingerprinted as
            # the shared one, so the next scan reported it changed outside Simposter).
            synced.append({"server_id": server_id, "item_id": item_id, "poster_bytes": sent_poster})
            logger.info("[MEDIA_SERVER_SEND:%s] Synced poster/logo for tmdb_id=%s [%s] -> item_id=%s", server_id, tmdb_id, title_hint, item_id)
    return synced


@router.post("/send-thumb-art")
def api_send_thumb_art(req: MediaServerSendRequest):
    """Upload Thumb Art (Jellyfin/Emby's 16:9 "Thumb" image). Jellyfin/Emby only:
    Plex has no such slot, and _resolve_non_plex_client() already rejects a Plex
    item. Same shape as api_send_backdrop()."""
    server_id, client = _resolve_non_plex_client(req.rating_key, req.server_id)
    from ..media_server.silo_client import thumb_as_backdrop
    if thumb_as_backdrop(server_id):
        # Silo: thumb art goes to the backdrop (Silo shows it as the thumb).
        return api_send_backdrop(req)
    if _server_type_of(server_id) == "silo":
        raise HTTPException(400, "Silo has no thumb art. To send it as Silo's backdrop, turn on "
                                 "\"Send thumb art as the backdrop\" for Silo in Settings, Connections.")
    image_bytes, content_type = _resolve_image_bytes(req, art=True)

    from .save import normalize_backdrop_for_plex
    image_bytes, content_type = normalize_backdrop_for_plex(image_bytes, content_type, for_plex=False)

    try:
        # A 404 means the server no longer has this item id (Jellyfin re-imported
        # the file); upload_with_stale_retry() finds it again by TMDb/TVDB id.
        _, rating_key = upload_with_stale_retry(
            server_id, client, req.rating_key, None,
            lambda iid: client.upload_image(iid, ImageType.THUMB_ART, image_bytes, content_type),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[MEDIA_SERVER_SEND:%s] Thumb art upload failed rating_key=%s: %s", server_id, req.rating_key, e)
        raise HTTPException(500, f"Failed to upload thumb art: {e}")

    new_url = None
    try:
        from .movies import _save_thumb_art_cache, _thumb_art_cache_url, _thumb_art_thumbnail
        saved = _save_thumb_art_cache(rating_key, image_bytes, content_type)
        if saved:
            _thumb_art_thumbnail(rating_key, saved)
            new_url = _thumb_art_cache_url(rating_key, saved)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND:%s] Failed to update thumb art cache after upload: %s", server_id, e)

    logger.info("[MEDIA_SERVER_SEND:%s] Thumb art sent for rating_key=%s", server_id, rating_key)
    if req.notify:
        _notify_manual_send(rating_key, server_id, "thumb_art")
    try:
        from .. import mediux_follow
        mediux_follow.on_manual_send(rating_key, server_id, "thumb", season_index=None)
    except Exception:
        pass
    return {"status": "ok", "thumb_art_url": new_url, "rating_key": rating_key}


@router.post("/send-backdrop")
def api_send_backdrop(req: MediaServerSendRequest):
    server_id, client = _resolve_non_plex_client(req.rating_key, req.server_id)
    image_bytes, content_type = _resolve_image_bytes(req, art=True)

    from .save import normalize_backdrop_for_plex
    image_bytes, content_type = normalize_backdrop_for_plex(image_bytes, content_type, for_plex=False)

    try:
        _, rating_key = upload_with_stale_retry(
            server_id, client, req.rating_key, None,
            lambda iid: client.upload_image(iid, ImageType.BACKDROP, image_bytes, content_type),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[MEDIA_SERVER_SEND:%s] Backdrop upload failed rating_key=%s: %s", server_id, req.rating_key, e)
        raise HTTPException(500, f"Failed to upload backdrop: {e}")

    new_art_url = None
    try:
        from .. import database as db
        from .movies import _save_art_cache, _art_cache_url, _art_thumbnail
        saved = _save_art_cache(rating_key, image_bytes, content_type)
        if saved:
            _art_thumbnail(rating_key, saved)
            new_art_url = _art_cache_url(rating_key, saved)
            if req.is_tv:
                db.update_tv_art_url(rating_key, new_art_url)
            else:
                db.update_movie_art_url(rating_key, new_art_url)
    except Exception as e:
        logger.debug("[MEDIA_SERVER_SEND:%s] Failed to update backdrop cache after upload: %s", server_id, e)

    logger.info("[MEDIA_SERVER_SEND:%s] Backdrop sent for rating_key=%s", server_id, rating_key)
    # Was missing entirely before -- poster/logo sends both notify via
    # _notify_manual_send(), backdrop simply never got the same call added
    # (not a deliberate scope cut, see api_send_poster()/api_send_logo()'s
    # own notification calls and this module's docstring, which only
    # excludes square_art for a real reason -- Jellyfin has no equivalent).
    if req.notify:
        _notify_manual_send(rating_key, server_id, "backdrop")
    try:
        from .. import mediux_follow
        mediux_follow.on_manual_send(rating_key, server_id, "backdrop", season_index=None)
    except Exception:
        pass
    return {"status": "ok", "art_url": new_art_url, "rating_key": rating_key}
