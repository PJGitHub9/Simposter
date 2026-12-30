"""Overlay-only posters (poster modes, mode "overlay_only").

Another app (e.g. Aura) owns the poster; Simposter only draws its overlays on
top of it. The other app's poster is kept as a "clean copy" in
config/cache/clean_base/ ({server}__{key}[__s{season}].{ext}), downloaded at
full size from the server. A clean copy is never a poster Simposter sent
itself (Quirk #43): when the server's poster matches the fingerprint of what
Simposter last sent, the art Simposter last rendered from (overlay_state's
background_url) is used as the base instead, without saving it as a clean copy.

After an upload: drift fingerprint (so the next scan doesn't see our own
poster as a change), resend cache, History (action "overlay_only_sent"), and
an overlay_state row marked "clean_base" so Overlay Refresh re-renders from
the clean copy (overlay_refresh.refresh_state()).
"""
from __future__ import annotations

import hashlib
import io
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from . import database as db
from .config import logger

CANVAS = (2000, 3000)
WAITING = "waiting for the other app's poster"
# The poster on the server is Simposter's own and still has its overlays, and
# there is no clean copy or source art to draw on instead.
HAS_OVERLAYS = "the poster on the server already has Simposter's overlays"
# Editor previews only: drawn on that poster anyway, so overlays show twice.
OVERLAID_BASE = "Simposter's poster that already has overlays"
_FORMAT_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif", "BMP": "bmp", "TIFF": "tif"}

_waiting_logged: set = set()
_waiting_lock = threading.Lock()


# --------------------------------------------------------------------------
# Clean copies
# --------------------------------------------------------------------------

def _mx_url(url):
    from . import mediux_client
    return mediux_client.translate_legacy(url)


def _mx_headers(url):
    from . import mediux_client
    return mediux_client.auth_headers_for(url)


def _clean_dir() -> Path:
    # Always from settings at call time (tests and installs override CONFIG_DIR).
    from .config import settings
    d = Path(settings.CONFIG_DIR) / "cache" / "clean_base"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(part: Any) -> str:
    from .poster_drift import _safe as drift_safe
    return drift_safe(str(part))


def _stem(server_id: str, rating_key: str, season_index: Optional[int] = None) -> str:
    stem = f"{_safe(server_id or 'plex-1')}__{_safe(rating_key)}"
    if season_index is not None:
        stem += f"__s{int(season_index)}"
    return stem


_KNOWN_EXTS = tuple(sorted(set(_FORMAT_EXT.values())))


def _files_for(stem: str) -> List[Path]:
    """Existing files for one item: checks the known extensions directly
    instead of listing the folder (called once per item in a refresh run)."""
    d = _clean_dir()
    out = []
    for ext in _KNOWN_EXTS:
        p = d / f"{stem}.{ext}"
        try:
            if p.is_file():
                out.append(p)
        except OSError:
            pass
    return out


def clean_base_path(server_id: str, rating_key: str, season_index: Optional[int] = None) -> Optional[Path]:
    """The existing clean copy for this item (any extension), or None."""
    if not rating_key:
        return None
    files = _files_for(_stem(server_id, rating_key, season_index))
    return files[0] if files else None


def _ext_for(data: bytes) -> str:
    try:
        fmt = Image.open(io.BytesIO(data)).format
        return _FORMAT_EXT.get(fmt or "", "jpg")
    except Exception:
        return "jpg"


def save_clean_base(server_id: str, rating_key: str, season_index: Optional[int], data: bytes) -> Path:
    """Write (replace) the clean copy for this item and return its path."""
    stem = _stem(server_id, rating_key, season_index)
    path = _clean_dir() / f"{stem}.{_ext_for(data)}"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(bytes(data))
    os.replace(tmp, path)
    for old in _files_for(stem):
        if old != path:
            try:
                old.unlink()
            except OSError:
                pass
    return path


def remove_server_clean_bases(server_id: str) -> int:
    """Delete every clean copy of a removed media server. Returns the count."""
    removed = 0
    prefix = f"{_safe(server_id)}__"
    try:
        for f in _clean_dir().iterdir():
            if f.is_file() and f.name.startswith(prefix):
                f.unlink(missing_ok=True)
                removed += 1
    except OSError:
        pass
    return removed


def rekey_clean_base(server_id: str, old_key: str, new_key: str, season_index: Optional[int] = None) -> bool:
    """Move a clean copy to an item's new id (Jellyfin/Emby re-import, Plex
    re-add). If one already exists under the new id, the old one is dropped."""
    old = clean_base_path(server_id, old_key, season_index)
    if old is None or str(old_key) == str(new_key):
        return False
    new_stem = _stem(server_id, new_key, season_index)
    if _files_for(new_stem):
        old.unlink(missing_ok=True)
    else:
        os.replace(old, old.with_name(new_stem + old.suffix))
    return True


def clean_base_orphans() -> List[Path]:
    """Clean copies whose rating key is in no cache table (the item left the
    library), for Settings -> Cleanup's "Clean base posters" category."""
    known = set(db.get_all_known_rating_keys())
    try:
        with db.get_db() as conn:
            for table in ("collection_cache", "season_media_info", "overlay_state"):
                try:
                    known.update(r[0] for r in conn.execute(f"SELECT rating_key FROM {table}").fetchall() if r[0])
                except Exception:
                    pass
    except Exception:
        pass
    known_safe = {_safe(k) for k in known}
    orphans: List[Path] = []
    try:
        for f in _clean_dir().iterdir():
            if not f.is_file() or f.name.endswith(".tmp"):
                continue
            parts = f.stem.split("__")
            if len(parts) < 2 or parts[1] not in known_safe:
                orphans.append(f)
    except OSError:
        pass
    return orphans


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def render_overlay_only(base: bytes, options: Dict[str, Any], template_id: str = "uniformlogo",
                        size: Tuple[int, int] = CANVAS) -> Image.Image:
    """The base poster cover-resized to `size` (2000x3000; a title card uses
    16:9) with only the overlays drawn on it: the below list, then the above
    list (plus the preset's legacy single overlay link), the same split
    uniformlogo uses. No logo, text, matte, fade, vignette, grain or border."""
    from .templates.universal import _resize_cover, apply_overlay_config

    canvas = _resize_cover(Image.open(io.BytesIO(base)).convert("RGB"), *size)
    from .overlay_engine import overlay_metadata
    metadata = overlay_metadata(options)
    preset_id = options.get("preset_id")
    ids = list(options.get("overlay_config_ids") or [])
    below = [cid for cid in (options.get("overlay_config_ids_below") or []) if cid in ids]
    if below:
        canvas = apply_overlay_config(canvas, None, template_id, metadata, below)
    above = [cid for cid in ids if cid not in below]
    if preset_id or above:
        canvas = apply_overlay_config(canvas, preset_id, template_id, metadata, above)
    return canvas.convert("RGB") if canvas.mode != "RGB" else canvas


# --------------------------------------------------------------------------
# Base resolution
# --------------------------------------------------------------------------

def _fetch_url(url: str) -> Optional[bytes]:
    """Download the stored source art (a TMDb/Fanart URL). None on failure."""
    try:
        from .middleware.validation import assert_fetch_url_safe, safe_get
        from .config import EXTERNAL_IMAGE_FETCH_HEADERS
        assert_fetch_url_safe(url)
        resp = safe_get(_mx_url(url), timeout=60, headers=EXTERNAL_IMAGE_FETCH_HEADERS, headers_for=_mx_headers)
        resp.raise_for_status()
        return resp.content or None
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Couldn't fetch %s: %s", url, e)
        return None


def _log_waiting(server_id: str, rating_key: str, season_index: Optional[int]) -> None:
    key = (server_id, str(rating_key), season_index)
    with _waiting_lock:
        if key in _waiting_logged:
            return
        _waiting_logged.add(key)
    logger.info("[OVERLAY_ONLY] %s on %s: couldn't download the poster there and there's no clean copy "
                "or source art; waiting for the other app's poster", _title_for_log(rating_key, season_index), server_id)


def _log_has_overlays(server_id: str, rating_key: str, season_index: Optional[int]) -> None:
    key = ("overlaid", server_id, str(rating_key), season_index)
    with _waiting_lock:
        if key in _waiting_logged:
            return
        _waiting_logged.add(key)
    logger.info("[OVERLAY_ONLY] %s on %s: the poster there is Simposter's own and already has overlays, and "
                "there's no clean copy or source art; not adding them again (remove them in the editor)",
                _title_for_log(rating_key, season_index), server_id)


def _usable_background(state: Optional[Dict[str, Any]]) -> Optional[str]:
    from .overlay_refresh import _self_referencing_background
    bg = (state or {}).get("background_url")
    return bg if bg and not _self_referencing_background(bg) else None


# Editor previews: the base poster is kept in memory for a few minutes so
# ticking overlays doesn't download the server's full-size poster every time.
# Sends never use it.
_PREVIEW_BASE_TTL = 300
_preview_bases: Dict[Tuple[str, str, Optional[int]], Tuple[float, bytes, str]] = {}
_preview_lock = threading.Lock()


def _preview_base(server_id: str, rating_key: str, season_index: Optional[int], is_tv: bool,
                  refresh: bool = False) -> Tuple[Optional[bytes], str]:
    key = (server_id, str(rating_key), season_index)
    now = time.time()
    with _preview_lock:
        hit = _preview_bases.get(key)
        if hit and not refresh and now - hit[0] < _PREVIEW_BASE_TTL:
            return hit[1], hit[2]
    base, base_from = resolve_base(server_id, rating_key, season_index, is_tv, allow_overlaid=True)
    with _preview_lock:
        for k in [k for k, v in _preview_bases.items() if now - v[0] >= _PREVIEW_BASE_TTL]:
            _preview_bases.pop(k, None)
        if base is not None:
            _preview_bases[key] = (now, base, base_from)
        else:
            _preview_bases.pop(key, None)
    return base, base_from


def _forget_preview_base(server_id: str, rating_key: str, season_index: Optional[int]) -> None:
    with _preview_lock:
        _preview_bases.pop((server_id, str(rating_key), season_index), None)


def has_overlays(server_id: str, rating_key: str, season_index: Optional[int] = None) -> bool:
    """Does Simposter know the poster it last sent to this copy has overlays?
    The Overlay Refresh row exists exactly when the last tracked send carried
    overlays (a send without overlays deletes it, overlay_refresh.record_send)."""
    try:
        return db.get_overlay_state(server_id, str(rating_key), season_index) is not None
    except Exception:
        return False


def resolve_base(server_id: str, rating_key: str, season_index: Optional[int], is_tv: bool,
                 allow_overlaid: bool = False, info: Optional[Dict[str, Any]] = None) -> Tuple[Optional[bytes], str]:
    """The image to draw overlays on. The server's poster is looked at first
    (the other app may have changed it since the clean copy was saved):
    - not what Simposter last sent: the other app's poster; it replaces the
      clean copy and is used;
    - Simposter's own but with no overlays on record: a plain render, used too
      (and kept as the clean copy);
    - Simposter's own with overlays: the stored clean copy, else the art
      Simposter last rendered from. With nothing else, (None, HAS_OVERLAYS), or
      with allow_overlaid (editor previews) that poster itself, OVERLAID_BASE.
    (None, WAITING) when the poster couldn't be downloaded and nothing else is
    usable. `info`, when given, gets server_shows_ours=True when the server's
    poster is Simposter's own with overlays (so an identical new render needn't
    be sent again)."""
    existing = clean_base_path(server_id, rating_key, season_index)

    # A poster imported for this title (Tools -> Poster Import) is the base the
    # user chose; it wins over whatever the server shows.
    from . import custom_posters
    imported = custom_posters.lookup_for_item(server_id, str(rating_key), season_index)
    if imported:
        return imported, "the imported poster"

    from . import media_server, poster_drift
    from .media_server import ImageType
    client = media_server.get_client(server_id)
    data = None
    if client is not None:
        try:
            data = client.download_image(rating_key, ImageType.POSTER)
        except Exception as e:
            logger.debug("[OVERLAY_ONLY] Couldn't download the poster of %s from %s: %s", rating_key, server_id, e)
    overlaid = False
    if data:
        matches = poster_drift.matches_sent(server_id, rating_key, data)
        owner: Tuple[str, Optional[int]] = (str(rating_key), season_index)
        # No fingerprint but History has a send: Simposter's own poster from
        # before fingerprints existed (v1.8.11).
        if matches is None and db.poster_already_sent(server_id, rating_key):
            matches = True
        if matches is not True and season_index is not None:
            # A season with no poster of its own is served the show's poster,
            # which may be Simposter's fresh overlay-only one (Quirk #43).
            show_key = _show_key_for_season(rating_key)
            if show_key and poster_drift.matches_sent(server_id, show_key, data) is True:
                matches = True
                owner = (show_key, None)
        if matches is not True:
            save_clean_base(server_id, rating_key, season_index, data)
            return data, "the server's poster"
        if not has_overlays(server_id, owner[0], owner[1]):
            # Simposter's own render without overlays: as good a base as the
            # other app's poster. Kept as the clean copy, so after the overlays
            # are added (and the server's poster has them) it's still there.
            save_clean_base(server_id, rating_key, season_index, data)
            return data, "Simposter's earlier poster (no overlays)"
        overlaid = True
        if info is not None:
            info["server_shows_ours"] = True

    if existing is not None:
        try:
            return existing.read_bytes(), "clean copy"
        except OSError as e:
            logger.debug("[OVERLAY_ONLY] Couldn't read %s: %s", existing, e)

    bg = _usable_background(db.get_overlay_state(server_id, rating_key, season_index))
    if bg:
        fetched = _fetch_url(bg)
        if fetched:
            return fetched, "the art Simposter last used"

    if overlaid:
        if allow_overlaid:
            return data, OVERLAID_BASE
        _log_has_overlays(server_id, rating_key, season_index)
        return None, HAS_OVERLAYS
    _log_waiting(server_id, rating_key, season_index)
    return None, WAITING


# --------------------------------------------------------------------------
# Item identity
# --------------------------------------------------------------------------

def _cached_row(rating_key: str) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        for table in ("movie_cache", "tv_cache"):
            row = conn.execute(
                f"SELECT title, year, tmdb_id, library_id FROM {table} WHERE rating_key = ? LIMIT 1",
                (str(rating_key),),
            ).fetchone()
            if row:
                return dict(row)
    return None


def _show_key_for_season(season_key: str) -> Optional[str]:
    try:
        with db.get_db() as conn:
            row = conn.execute("SELECT show_rating_key FROM season_media_info WHERE rating_key = ?",
                               (str(season_key),)).fetchone()
        return row[0] if row and row[0] else None
    except Exception:
        return None


def _identity(server_id: str, rating_key: str, season_index: Optional[int]) -> Dict[str, Any]:
    """title, year, tmdb_id, library_id of the item (a season: of its show)."""
    row = None
    if season_index is not None:
        show_key = _show_key_for_season(rating_key)
        if show_key:
            row = _cached_row(show_key)
    else:
        row = _cached_row(rating_key)
    out = dict(row or {})
    if not out.get("title") or not out.get("tmdb_id"):
        state = db.get_overlay_state(server_id, rating_key, season_index) or {}
        for k in ("title", "year", "tmdb_id", "library_id"):
            if not out.get(k) and state.get(k):
                out[k] = state[k]
    return out


def _title_for_log(rating_key: str, season_index: Optional[int]) -> str:
    try:
        row = _cached_row(_show_key_for_season(rating_key) or rating_key) if season_index is not None else _cached_row(rating_key)
        title = (row or {}).get("title") or f"item {rating_key}"
    except Exception:
        title = f"item {rating_key}"
    if season_index is not None:
        title = f"{title} - {'Specials' if season_index == 0 else f'Season {season_index}'}"
    return title


# --------------------------------------------------------------------------
# Apply
# --------------------------------------------------------------------------

def _overlay_lists(template_id: str, preset_id: Optional[str], season_index: Optional[int],
                   overlay_lists: Optional[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    if overlay_lists is not None:
        ids = overlay_lists.get("ids", overlay_lists.get("overlay_config_ids")) or []
        below = overlay_lists.get("below", overlay_lists.get("overlay_config_ids_below")) or []
    elif preset_id:
        from .overlay_refresh import preset_overlay_lists
        lists = preset_overlay_lists(template_id, preset_id)["season" if season_index is not None else "series"]
        ids, below = lists.get("ids") or [], lists.get("below") or []
    else:
        ids, below = [], []
    ids = [str(c) for c in ids if c]
    below = [str(c) for c in below if c and str(c) in ids]
    return ids, below


def _legacy_overlay(template_id: str, preset_id: Optional[str]) -> Optional[str]:
    if not preset_id:
        return None
    try:
        return (db.get_preset(template_id, preset_id) or {}).get("overlay_config_id")
    except Exception:
        return None


def _notify(source: str, server_id: str, library_id: Optional[str], title: str, year: Any,
            template_id: str, preset_id: Optional[str], payload: bytes,
            synced_server_ids: Optional[List[str]] = None) -> None:
    """The same per-send Discord/Apprise notification other sends use, with
    action "overlay_only_sent" ("Overlays applied"). Batch runs notify once for
    the whole batch, so a batch item doesn't. Never raises."""
    if source == "batch":
        return
    try:
        from .api.notifications import send_discord_notification, send_apprise_notification
        kwargs = dict(title=title, year=year, template_id=template_id or "", preset_id=preset_id or "",
                      library_id=library_id, source=source, action="overlay_only_sent",
                      poster_data=payload, server_id=server_id, synced_server_ids=synced_server_ids or None)
        send_discord_notification(**kwargs)
        send_apprise_notification(**kwargs)
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Notification failed: %s", e)


NO_OVERLAYS = "design has no overlays"


def apply_for_item(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                   template_id: str, preset_id: Optional[str], source: str,
                   season_index: Optional[int] = None,
                   overlay_lists: Optional[Dict[str, Any]] = None,
                   upload: bool = True, title_hint: Optional[str] = None,
                   year_hint: Any = None, preview: bool = False,
                   refresh_base: bool = False, notify: bool = True) -> Dict[str, Any]:
    """Draw the preset's overlays (or `overlay_lists`) on this item's clean
    copy and upload the result. Returns {"status": "ok"|"skipped"|"error", ...};
    an ok result carries "image_bytes"/"content_type" (the encoded poster).
    upload=False only renders (nothing is sent, recorded or notified), for a
    caller that just wants the image (Batch Edit's local save).
    An upload is skipped ({"unchanged": True}) when the server still shows the
    poster Simposter last sent there and the new render is byte-identical.
    notify=False leaves the notification to the caller (apply_for_title)."""
    template_id = template_id or "uniformlogo"
    ids, below = _overlay_lists(template_id, preset_id, season_index, overlay_lists)
    if not ids and not _legacy_overlay(template_id, preset_id):
        return {"status": "skipped", "reason": NO_OVERLAYS}

    log_title = _title_for_log(rating_key, season_index)
    if preview:
        upload = False
        base, base_from = _preview_base(server_id, rating_key, season_index, is_tv, refresh=refresh_base)
    else:
        base_info: Dict[str, Any] = {}
        base, base_from = resolve_base(server_id, rating_key, season_index, is_tv, info=base_info)
        _forget_preview_base(server_id, rating_key, season_index)
    if base is None:
        return {"status": "skipped", "reason": base_from}

    from . import media_server, overlay_refresh, poster_drift
    from .config import inject_plex_media_metadata
    from .api.save import encode_poster_for_plex
    from .api.media_server_send import (_cache_poster_after_upload, _upload_poster_and_verify,
                                        upload_with_stale_retry)

    client = media_server.get_client(server_id) if upload else None
    if upload and client is None:
        return {"status": "error", "reason": f"server {server_id} is not configured"}

    ident = _identity(server_id, rating_key, season_index)
    tmdb_id = ident.get("tmdb_id")
    library_id = library_id if library_id is not None else ident.get("library_id")
    title = ident.get("title") or title_hint or f"item {rating_key}"
    year = ident.get("year") or year_hint

    opts: Dict[str, Any] = {"overlay_config_ids": ids, "overlay_config_ids_below": below,
                            "preset_id": preset_id, "metadata": {}}
    try:
        inject_plex_media_metadata(opts, rating_key, tmdb_id=tmdb_id, is_tv=is_tv, log_prefix="[OVERLAY_ONLY] ")
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Metadata for %s failed: %s", log_title, e)

    try:
        img = render_overlay_only(base, opts, template_id=template_id)
        if preview:
            # Half size JPEG: a full-size PNG takes ~1s to encode and is several MB.
            buf = io.BytesIO()
            img.resize((CANVAS[0] // 2, CANVAS[1] // 2), Image.LANCZOS).save(
                buf, "JPEG", quality=90, subsampling=0)
            payload, content_type = buf.getvalue(), "image/jpeg"
        else:
            payload, content_type = encode_poster_for_plex(img, for_plex=server_id == "plex-1")
    except Exception as e:
        logger.error("[OVERLAY_ONLY] Rendering %s failed: %s", log_title, e)
        return {"status": "error", "reason": "drawing the overlays failed (the log has the details)"}

    if not upload:
        return {"status": "ok", "uploaded": False, "item_id": str(rating_key), "rating_key": str(rating_key),
                "base": base_from, "image_bytes": payload, "content_type": content_type}
    digest = hashlib.sha256(payload).hexdigest()
    if base_info.get("server_shows_ours") and db.get_overlay_only_hash(server_id, str(rating_key)) == digest:
        logger.info("[OVERLAY_ONLY] %s: overlays unchanged on %s, not sent again", log_title, server_id)
        return {"status": "ok", "unchanged": True, "item_id": str(rating_key), "rating_key": str(rating_key),
                "base": base_from, "title": title, "year": year, "library_id": library_id,
                "image_bytes": payload, "content_type": content_type}
    try:
        if server_id == "plex-1":
            _upload_poster_and_verify(client, server_id, rating_key, payload, content_type)
            item_id, current_key = str(rating_key), str(rating_key)
        else:
            item_id, current_key = upload_with_stale_retry(
                server_id, client, str(rating_key), None,
                lambda iid: _upload_poster_and_verify(client, server_id, iid, payload, content_type),
            )
    except Exception as e:
        detail = getattr(e, "detail", None)
        logger.error("[OVERLAY_ONLY] Upload of %s to %s failed: %s", log_title, server_id, detail or e)
        # Our own HTTPException sentences are plain; a raw exception can carry the
        # server's address, so the page only gets a plain line for those.
        return {"status": "error", "reason": f"upload failed: {detail}" if isinstance(detail, str) and detail
                else "upload to the server failed (the log has the details)"}
    item_id = str(item_id)
    if item_id != str(rating_key):
        rekey_clean_base(server_id, rating_key, item_id, season_index)

    # Our own upload is never "the other app changed it" on the next scan.
    poster_drift.record_sent(server_id, item_id, payload)
    db.set_overlay_only_hash(server_id, item_id, digest)
    _cache_poster_after_upload(item_id, payload, content_type, is_tv=bool(is_tv))  # display + resend cache

    display = title
    if season_index is not None:
        display = f"{title} - {'Specials' if season_index == 0 else f'Season {season_index}'}"
    try:
        db.record_poster_history(
            rating_key=item_id, library_id=library_id, title=display, year=year,
            template_id=template_id, preset_id=preset_id, action="overlay_only_sent",
            source=source, poster_data=payload, server_id=server_id,
        )
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] History write failed for %s: %s", log_title, e)

    prev_bg = _usable_background(db.get_overlay_state(server_id, item_id, season_index))
    overlay_refresh.record_send(
        server_id, item_id, template_id=template_id, options=opts, background_url=prev_bg, logo_url=None,
        media_type="tv" if is_tv else "movie", library_id=library_id, season_index=season_index,
        tmdb_id=tmdb_id, title=title, year=year, source_kind=overlay_refresh.CLEAN_BASE,
    )

    if notify:
        _notify(source, server_id, library_id, display, year, template_id, preset_id, payload)
    logger.info("[OVERLAY_ONLY] %s: overlays applied on %s (base: %s)", log_title, server_id, base_from)
    return {"status": "ok", "item_id": item_id, "rating_key": current_key, "base": base_from,
            "image_bytes": payload, "content_type": content_type,
            "title": title, "year": year, "library_id": library_id}


def apply_for_title(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                    template_id: str, preset_id: Optional[str], source: str,
                    include_series: bool = True, include_seasons: bool = False,
                    affected_seasons: Optional[List[int]] = None, other_copies: bool = True,
                    servers: Optional[List[str]] = None, tmdb_id=None, tvdb_id=None,
                    render_unsent_own: bool = False, title_hint: Optional[str] = None,
                    year_hint: Any = None) -> Dict[str, Any]:
    """Overlay-only for a whole title (poster modes): this copy and,
    with `other_copies`, every other copy in its library group (found by
    TMDb/TVDB id). For a show: the show poster (include_series) and its seasons
    (include_seasons, filtered to `affected_seasons` when given). `servers`
    limits which servers get it (Batch Edit's send choices); with `render_unsent_own`, this copy is still
    rendered (not uploaded) when it isn't in `servers`, so the caller can save it.
    title_hint/year_hint: the caller's title/year for an item not in the cache yet.
    Never raises.
    Returns {"status": "ok"|"skipped"|"error", "results": [...]}."""
    from . import poster_mode
    server_id = server_id or "plex-1"
    media_type = "tv" if is_tv else "movie"
    copies: List[Tuple[str, str, Optional[str]]] = [(server_id, str(rating_key), library_id)]
    if other_copies and library_id:
        try:
            db_tmdb, db_tvdb = db.get_ids_for_rating_key(str(rating_key))
            key = poster_mode.item_key(media_type, db_tmdb or tmdb_id, db_tvdb or tvdb_id)
            if key:
                gid = poster_mode.group_id_for(server_id, str(library_id), media_type)
                for sid, rk, _tmdb, lib in poster_mode._member_copies(gid, media_type, key[0], key[1]):
                    if (sid, rk) not in {(c[0], c[1]) for c in copies}:
                        copies.append((sid, rk, lib))
        except Exception as e:
            logger.debug("[OVERLAY_ONLY] Couldn't find other copies of %s: %s", rating_key, e)

    hints: Dict[str, Any] = {}
    if title_hint:
        hints["title_hint"] = title_hint
    if year_hint:
        hints["year_hint"] = year_hint
    def _one_copy(ci: int, sid: str, rk: str, lib: Optional[str]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        up = servers is None or sid in servers
        if not up and not (render_unsent_own and ci == 0):
            return out
        if not is_tv or include_series:
            r = apply_for_item(sid, rk, lib, is_tv, template_id, preset_id, source, upload=up, notify=False, **hints)
            out.append({**r, "server_id": sid, "season_index": None, "copy_rating_key": rk})
        if is_tv and include_seasons:
            try:
                from .api.batch import _list_show_seasons
                seasons = _list_show_seasons(rk, sid)
            except Exception as e:
                logger.warning("[OVERLAY_ONLY] Couldn't list the seasons of %s on %s: %s",
                               _title_for_log(rk, None), sid, e)
                out.append({"status": "error", "reason": "couldn't list the seasons (the log has the details)", "server_id": sid})
                return out
            for s in seasons:
                if affected_seasons and s["index"] not in affected_seasons:
                    continue
                r = apply_for_item(sid, s["key"], lib, True, template_id, preset_id, source,
                                   season_index=s["index"], upload=up, notify=False, **hints)
                out.append({**r, "server_id": sid, "season_index": s["index"], "copy_rating_key": rk})
        return out

    # Each server copy is rendered, uploaded and checked on its own, so they run
    # side by side (mostly network waits); results keep the copies' order.
    results: List[Dict[str, Any]] = []
    if len(copies) == 1:
        results = _one_copy(0, *copies[0])
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(4, len(copies)), thread_name_prefix="overlay-only") as pool:
            futures = [pool.submit(_one_copy, ci, sid, rk, lib) for ci, (sid, rk, lib) in enumerate(copies)]
            for f in futures:
                try:
                    results.extend(f.result())
                except Exception as e:
                    logger.error("[OVERLAY_ONLY] A server copy failed: %s", e)
                    results.append({"status": "error", "reason": "a server copy failed (the log has the details)"})
    _notify_title(results, source, template_id, preset_id, library_id, title_hint, year_hint)
    statuses = [r.get("status") for r in results]
    status = "ok" if "ok" in statuses else ("error" if "error" in statuses else "skipped")
    return {"status": status, "results": results}


def _notify_title(results: List[Dict[str, Any]], source: str, template_id: str, preset_id: Optional[str],
                  library_id: Optional[str], title_hint: Optional[str], year_hint: Any) -> None:
    """One notification for a whole title (every server and season it reached),
    instead of one per upload. Nothing when nothing was sent, or for a batch
    (Batch Edit sends one notification for the whole run)."""
    if source == "batch":
        return
    sent = [r for r in results if r.get("status") == "ok" and r.get("image_bytes")
            and not r.get("unchanged") and r.get("uploaded", True) is not False]
    if not sent:
        return
    servers: List[str] = []
    for r in sent:
        if r.get("server_id") and r["server_id"] not in servers:
            servers.append(r["server_id"])
    primary = "plex-1" if "plex-1" in servers else (servers[0] if servers else "plex-1")
    series = next((r for r in sent if r.get("season_index") is None), sent[0])
    _notify(source, primary, series.get("library_id") or library_id,
            series.get("title") or title_hint or "", series.get("year") or year_hint,
            template_id, preset_id, series["image_bytes"],
            synced_server_ids=[s for s in servers if s != primary])


def on_external_poster(server_id: str, rating_key: str, season_index: Optional[int] = None,
                       notify: bool = True, skip_if_ours: bool = False) -> Dict[str, Any]:
    """Drift found a new poster from the other app on an overlay-only title:
    keep it as the clean copy and put the overlays back on it, with the
    title's last-used template/preset. Also the first draw on a title that
    just became overlay-only (queue_first_draw). notify=False: no per-title
    notification (a run over many titles)."""
    from . import media_server
    from .media_server import ImageType
    title = _title_for_log(rating_key, season_index)
    client = media_server.get_client(server_id)
    data = None
    if client is not None:
        try:
            data = client.download_image(rating_key, ImageType.POSTER)
        except Exception as e:
            logger.debug("[OVERLAY_ONLY] Couldn't download the poster of %s from %s: %s", title, server_id, e)
    if not data:
        logger.info("[OVERLAY_ONLY] %s: couldn't download the new poster from %s", title, server_id)
        return {"status": "error", "reason": "download failed"}
    if skip_if_ours:
        # A first draw: a poster Simposter sent itself (its own design, overlays
        # included) is not another app's poster, so nothing is drawn on it.
        from .poster_drift import matches_sent
        if matches_sent(server_id, rating_key, data):
            logger.info("[OVERLAY_ONLY] %s: the poster on %s is the one Simposter sent; no overlays drawn on it",
                        title, server_id)
            return {"status": "skipped", "reason": "Simposter's own poster"}
    save_clean_base(server_id, rating_key, season_index, data)

    state = db.get_overlay_state(server_id, rating_key, season_index) or {}
    ident = _identity(server_id, rating_key, season_index)
    is_tv = state.get("media_type") == "tv" if state else (season_index is not None or _is_tv(rating_key))
    media_type = "tv" if is_tv else "movie"
    library_id = state.get("library_id") or ident.get("library_id")
    if library_id is None:
        try:
            library_id = db.get_library_id_for_rating_key(str(rating_key))
        except Exception:
            library_id = None

    found = resolve_preset(state, media_type, ident.get("tmdb_id"), server_id, library_id, rating_key=rating_key)
    template_id, preset_id = (found or {}).get("template_id"), (found or {}).get("preset_id")
    if not preset_id:
        logger.info("[OVERLAY_ONLY] %s: new poster kept as the clean copy, but no design is known "
                    "for it (no earlier send, no design); overlays not applied", title)
        return {"status": "skipped", "reason": "no design"}
    return apply_for_item(server_id, rating_key, library_id, is_tv, template_id or "uniformlogo", preset_id,
                          source="auto_generate", season_index=season_index, notify=notify)


# --- First draw (v2.1.19) --------------------------------------------------------
# A title set to "Keep the server's poster, add overlays" used to get overlays
# only when a scan saw another app change its poster. Now it gets them as soon
# as the plan starts to apply (a tag rule matches, a plan set by hand), and once
# after the upgrade for every such title that has none yet.

_first_lock = threading.Lock()
_first_queue: List[Tuple[float, str, str]] = []  # (due time, server_id, rating_key)
_first_seen: set = set()
_first_design: Dict[Tuple[str, str], Dict[str, Any]] = {}  # the overlay design picked with the plan (plan_change)
_first_worker: Optional[threading.Thread] = None
_FIRST_NOTIFY_MAX = 3  # more titles at once than this: one log line, no per-title notifications
# A webhook or scan that made the change usually draws the overlays itself within
# seconds; waiting a minute and checking again keeps two draws from crossing.
FIRST_DRAW_DELAY = 60.0
# What the tray shows: titles drawn or being drawn since the queue was last empty.
_first_progress: Dict[str, Any] = {"done": 0, "total": 0, "current": ""}
_first_stop = False


def first_draw_status() -> Dict[str, Any]:
    with _first_lock:
        n = len(_first_seen)
        return {"running": n > 0, "left": n, **_first_progress}


def stop_first_draw() -> int:
    """Drop what is still waiting; the titles keep their posters. Returns how many."""
    global _first_stop
    with _first_lock:
        n = len(_first_seen)
        _first_seen.difference_update((sid, rk) for _due, sid, rk in _first_queue)
        _first_queue.clear()
        _first_design.clear()
        _first_stop = bool(_first_seen)  # the worker is in the middle of a batch
    return n


def has_drawn(server_id: str, rating_key: str) -> bool:
    """True when Simposter has drawn overlays on this poster before (it has an overlay state)."""
    try:
        return bool(db.get_overlay_state(server_id, str(rating_key), None))
    except Exception:
        return False


def queue_first_draw(copies: List[Tuple[str, str]], delay: float = FIRST_DRAW_DELAY,
                     design: Optional[Dict[str, Any]] = None) -> int:
    """Draw overlays on each (server_id, rating_key) copy's current poster, in
    the background after `delay` seconds, one at a time, unless Simposter has
    drawn on it by then. `design` {template_id, preset_id}: draw this one, also
    where overlays were drawn before. Returns how many were queued."""
    global _first_worker
    added = 0
    due = time.time() + max(0.0, delay)
    with _first_lock:
        for sid, rk in copies:
            k = (sid or "plex-1", str(rk))
            if design:
                _first_design[k] = design
            if k in _first_seen:
                if design:  # already waiting: with this design, and sooner
                    waiting = [q for q in _first_queue if (q[1], q[2]) == k]
                    _first_queue[:] = [q for q in _first_queue if (q[1], q[2]) != k]
                    if waiting:
                        _first_queue.append((min(due, waiting[0][0]), k[0], k[1]))
                    else:  # being drawn right now: once more after it
                        _first_queue.append((due, k[0], k[1]))
                        _first_progress["total"] += 1
                continue
            _first_seen.add(k)
            _first_queue.append((due, k[0], k[1]))
            added += 1
        if len(_first_seen) == added:  # nothing was waiting: a new count
            _first_progress.update(done=0, total=0, current="")
            globals()["_first_stop"] = False
        _first_progress["total"] += added
        if added and (_first_worker is None or not _first_worker.is_alive()):
            _first_worker = threading.Thread(target=_first_run, name="overlay-first-draw", daemon=True)
            _first_worker.start()
    return added


def _first_run() -> None:
    while True:
        with _first_lock:
            if not _first_queue:
                return
            now = time.time()
            batch = [(sid, rk) for due, sid, rk in _first_queue if due <= now]
            if batch:
                _first_queue[:] = [q for q in _first_queue if q[0] > now]
            wait = 0.0 if batch else max(1.0, min(q[0] for q in _first_queue) - now)
        if not batch:
            time.sleep(wait)
            continue
        notify = len(batch) <= _FIRST_NOTIFY_MAX
        drawn = skipped = 0
        for i, (sid, rk) in enumerate(batch):
            if _first_stop:
                with _first_lock:
                    _first_seen.difference_update(batch[i:])
                logger.info("[OVERLAY_ONLY] Stopped: %d title(s) keep their posters without overlays", len(batch) - i)
                break
            with _first_lock:
                design = _first_design.pop((sid, rk), None)
            try:
                _first_progress["current"] = db.get_title_for_rating_key(rk)[0] or ""
                from . import poster_mode
                if not design and has_drawn(sid, rk):
                    skipped += 1
                    continue
                if poster_mode.effective_for_item(sid, rk, None, _is_tv(rk))[0] != "overlay_only":
                    skipped += 1  # the plan changed again meanwhile
                    continue
                if design:
                    res = apply_for_title(sid, rk, db.get_library_id_for_rating_key(rk), _is_tv(rk),
                                          design.get("template_id") or "uniformlogo", design["preset_id"],
                                          "overlay_refresh", include_series=True, include_seasons=_is_tv(rk),
                                          other_copies=False)
                else:
                    res = on_external_poster(sid, rk, None, notify=notify, skip_if_ours=True)
                if res.get("status") == "ok":
                    drawn += 1
                else:
                    skipped += 1
            except Exception as e:
                skipped += 1
                logger.warning("[OVERLAY_ONLY] First draw failed for %s on %s: %s", rk, sid, e)
            finally:
                with _first_lock:
                    if (sid, rk) not in _first_design:  # else picked again while this one was drawn
                        _first_seen.discard((sid, rk))
                    _first_progress["done"] += 1
        logger.info("[OVERLAY_ONLY] Overlays drawn on %d server poster(s) that had none yet; %d skipped",
                    drawn, skipped)


def first_draw_pass() -> int:
    """Queue every overlay-only title (by hand or a rule) whose posters have no
    overlays from Simposter yet. Run once after upgrading to v2.1.19."""
    from . import poster_mode
    copies: List[Tuple[str, str]] = []
    try:
        with db.get_db() as conn:
            groups = [(r[0], r[1]) for r in conn.execute(
                "SELECT DISTINCT group_id, media_type FROM poster_modes").fetchall()]
    except Exception as e:
        logger.warning("[OVERLAY_ONLY] First draw pass couldn't read poster plans: %s", e)
        return 0
    for gid, mt in groups:
        try:
            with db.get_db() as conn:
                rows = conn.execute("SELECT * FROM poster_modes WHERE group_id=? AND media_type=?",
                                    (gid, mt)).fetchall()
            for r in rows:
                if poster_mode._eff_d(r, gid)[0] != "overlay_only":
                    continue
                for sid, rk, _tmdb, _lib in poster_mode._member_copies(gid, mt, r["id_type"], r["item_id"]):
                    if not has_drawn(sid, rk):
                        copies.append((sid, rk))
        except Exception as e:
            logger.warning("[OVERLAY_ONLY] First draw pass failed for %s: %s", gid, e)
    n = queue_first_draw(copies, delay=0)
    logger.info("[OVERLAY_ONLY] First draw pass: %d poster(s) set to keep the server's poster with overlays "
                "have none yet; drawing them now", n)
    return n


_UPGRADE_MARKER = "v2.1.19_plans_act_now"


def upgrade_once(delay: float = 90.0) -> None:
    """Once per database, a little after startup: draw overlays on the titles
    set to keep the server's poster with overlays that have none yet, and send
    the MediUX plans that were waiting for the editor's Apply button."""
    time.sleep(delay)
    try:
        with db.get_db() as conn:
            if conn.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (_UPGRADE_MARKER,)).fetchone():
                return
    except Exception:
        return
    try:
        first_draw_pass()
    except Exception as e:
        logger.warning("[OVERLAY_ONLY] First draw pass failed: %s", e)
    try:
        from .mediux_first import release_pending
        release_pending()
    except Exception as e:
        logger.warning("[MEDIUX_FIRST] Couldn't send the titles waiting for Apply: %s", e)
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (_UPGRADE_MARKER,))
            conn.commit()
    except Exception:
        pass


def resolve_preset(state: Dict[str, Any], media_type: str, tmdb_id: Any,
                   server_id: str, library_id: Optional[str],
                   rating_key: Optional[str] = None,
                   last_resort: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Which template and preset an Overlay only title's overlays come from when
    Simposter draws them on its own (another app changed the poster, Overlay
    Refresh): the preset last drawn on it, else the one it was last sent with,
    else its library's auto-generate preset. None when none is known.
    `last_resort` (v2.2.0): the preset a webhook or new item came with (an old
    per-preset webhook address, or the design preset); it takes the design
    preset's place at the end, so webhooks draw the same overlays as the first
    draw and drift.
    `source` says which: "last_drawn", "last_sent", "webhook" or "auto_generate"."""
    if state.get("preset_id"):
        return {"template_id": state.get("template_id"), "preset_id": state.get("preset_id"), "source": "last_drawn"}
    # v2.1.21: a "Server's poster" tag rule can name its own overlay preset.
    if rating_key:
        try:
            from . import piece_plan
            rule = piece_plan.title_rule(server_id, str(rating_key), library_id, media_type == "tv", tmdb_id)
            if rule and rule.get("mode") == "overlay_only" and rule.get("overlayPresetId"):
                return {"template_id": rule.get("overlayTemplateId") or "uniformlogo",
                        "preset_id": rule["overlayPresetId"], "source": "rule"}
        except Exception as e:
            logger.debug("[OVERLAY_ONLY] Rule overlay lookup failed for %s: %s", rating_key, e)
    last = db.get_last_plex_send_preset(media_type, tmdb_id) or {}
    if last.get("preset_id"):
        return {"template_id": last.get("template_id"), "preset_id": last.get("preset_id"), "source": "last_sent"}
    # v1.9.90: the library's overlay preset (Settings, Library groups, Library default).
    from .mediux_first import library_overlay
    lib = library_overlay(server_id, library_id, media_type)
    if lib:
        return dict(lib, source="library")
    if last_resort and last_resort.get("preset_id"):
        return {"template_id": last_resort.get("template_id") or "uniformlogo",
                "preset_id": last_resort["preset_id"], "source": "webhook"}
    cfg = overlay_design_preset(server_id, library_id, media_type)
    if cfg and cfg.get("preset_id"):
        return {"template_id": cfg.get("template_id"), "preset_id": cfg.get("preset_id"), "source": "auto_generate"}
    return None


def preset_name(template_id: str, preset_id: str) -> str:
    """A preset's display name (a compound "template:preset" id is handled),
    falling back to its id."""
    short = preset_id.split(":", 1)[1] if ":" in preset_id else preset_id
    try:
        for p in (db.get_all_presets() or {}).get(template_id, {}).get("presets", []) or []:
            if p.get("id") in (preset_id, short):
                return p.get("name") or short
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Design name lookup failed: %s", e)
    return short


def _is_tv(rating_key: str) -> bool:
    try:
        return db.get_cached_tv_show(str(rating_key)) is not None
    except Exception:
        return False


def library_design_preset(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, Any]]:
    """The library's design preset ({template_id, preset_id}), whether or not
    "Make posters for new titles found by scans" is on (v2.1.19). Overlays use
    it as their last fallback: before, with scans off the lookup found nothing,
    so titles set to draw overlays got none while the settings page still
    showed the preset. None when the library has none. Never raises."""
    try:
        from .design_preset import library_preset
        return library_preset(server_id, library_id, media_type)
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Design lookup failed: %s", e)
        return None


def overlay_design_preset(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, Any]]:
    """The design preset overlays fall back to: the auto-generate preset when
    scans make posters, else (v2.1.19) the library's design preset all the same."""
    return (_group_auto_generate(server_id, library_id, media_type)
            or library_design_preset(server_id, library_id, media_type))


def _group_auto_generate(server_id: str, library_id: Optional[str], media_type: str) -> Optional[Dict[str, Any]]:
    if not library_id:
        return None
    try:
        from .config import get_library_group_for
        from .auto_generate import _resolve_auto_generate_config
        group = get_library_group_for(server_id, str(library_id), media_type)
        if not group:
            return None
        return _resolve_auto_generate_config(group, media_type, db.get_ui_settings() or {})
    except Exception as e:
        logger.debug("[OVERLAY_ONLY] Auto-generate design lookup failed: %s", e)
        return None
