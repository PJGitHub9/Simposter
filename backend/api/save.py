from fastapi import APIRouter, HTTPException
from typing import Optional, Tuple
from io import BytesIO
from PIL import Image, PngImagePlugin

from .. import database as db
from ..config import logger, get_media_folder_name
from ..rendering import render_poster_image
from ..schemas import SaveRequest
from ..save_paths import SaveContext, resolve_save_path, resolve_library_label, PathTraversalError

router = APIRouter()


def get_output_format_settings() -> dict:
    """Read the user's output format preference from settings.
    Returns dict with keys: format ('jpg'|'png'|'webp'), ext ('.jpg'|'.png'|'.webp'),
    pil_format ('JPEG'|'PNG'|'WEBP'), quality (int)."""
    from .. import database as db

    fmt = "jpg"
    jpg_quality = 95
    png_compression = 6
    webp_quality = 90

    try:
        settings_data = db.get_ui_settings()
        if settings_data and "imageQuality" in settings_data:
            iq = settings_data["imageQuality"]
            fmt = iq.get("outputFormat", "jpg").lower()
            jpg_quality = iq.get("jpgQuality", 95)
            png_compression = iq.get("pngCompression", 6)
            webp_quality = iq.get("webpQuality", 90)
    except Exception:
        pass

    if fmt == "png":
        return {"format": "png", "ext": ".png", "pil_format": "PNG", "quality": png_compression}
    elif fmt == "webp":
        return {"format": "webp", "ext": ".webp", "pil_format": "WEBP", "quality": webp_quality}
    else:
        return {"format": "jpg", "ext": ".jpg", "pil_format": "JPEG", "quality": jpg_quality}


# Plex's /posters upload endpoint rejects payloads over roughly 10MB (returns a
# 500, not a helpful "too large" error). Leave headroom under the real cap.
_PLEX_UPLOAD_SIZE_LIMIT = 9_500_000


def encode_poster_for_plex(img: Image.Image, for_plex: bool = True,
                           upload_format: Optional[str] = None) -> Tuple[bytes, str]:
    """Encode a freshly-rendered poster for upload to Plex's /posters endpoint.

    PNG (lossless) by default, regardless of the user's local save format
    setting — a Plex upload is a one-time transfer, not a disk-space-constrained
    archive copy, so there's no reason to introduce JPEG generation loss when we
    don't have to. Always flattened to RGB first (the render pipeline returns
    RGBA — every pixel ends up fully opaque, but the file would otherwise carry
    a real, functionally meaningless alpha channel).

    Tiered PNG compression effort, not a tiered quality — every level from 0-9
    decodes to byte-for-byte identical pixels, `compress_level` only trades CPU
    time for a smaller file. Grain/matte effects compress poorly (and slowly)
    under PNG at this canvas size, so a max-effort level-9 encode on every single
    send was measured taking several seconds even though the overwhelming
    majority of posters land well under Plex's size cap either way. Try the fast,
    default level first; only pay for the slow max-effort pass on the rare poster
    where the fast attempt doesn't already fit. If even level 9 doesn't fit,
    falls back to a high-quality JPEG, which reliably stays well under the limit
    (this is the one genuinely lossy step, unchanged from before, and unaffected
    by any of this — it's Plex's ~10MB upload cap that forces it, not the PNG
    encode being fast or slow).

    `for_plex=False` (a Jellyfin/Emby-only upload) only changes the log line
    below: the size cap is Plex's, so the JPEG fallback is logged quietly
    there. The encoded bytes are identical either way.

    `upload_format` ("png" | "jpeg", v2.2.0-beta.18) overrides the poster
    setting serverUploadFormat; title cards pass their own setting."""
    from .. import database as db

    jpg_quality = 95
    wanted_format = upload_format
    upload_format = "png"
    try:
        settings_data = db.get_ui_settings()
        if settings_data and "imageQuality" in settings_data:
            jpg_quality = settings_data["imageQuality"].get("jpgQuality", 95)
            upload_format = str(settings_data["imageQuality"].get("serverUploadFormat") or "png").lower()
    except Exception:
        pass
    if wanted_format:
        upload_format = str(wanted_format).lower()

    rgb = img.convert("RGB")

    # v2.2.0: Settings -> Files and Kometa -> "Upload to media servers as JPEG" (off by default).
    # Full colour detail (no chroma subsampling) at the JPEG quality setting, never
    # below 90. About 6x smaller on the media server and much faster to make than PNG.
    if upload_format == "jpeg":
        try:
            q = int(jpg_quality)
        except (TypeError, ValueError):
            q = 95
        buf_j = BytesIO()
        rgb.save(buf_j, "JPEG", quality=max(90, min(100, q)), subsampling=0, optimize=True)
        data = buf_j.getvalue()
        if len(data) <= _PLEX_UPLOAD_SIZE_LIMIT:
            return data, "image/jpeg"

    buf = BytesIO()
    rgb.save(buf, "PNG", compress_level=6)
    png_bytes = buf.getvalue()
    if len(png_bytes) <= _PLEX_UPLOAD_SIZE_LIMIT:
        return png_bytes, "image/png"

    # Fast pass didn't fit — worth paying for max compression before giving up on PNG.
    buf_slow = BytesIO()
    rgb.save(buf_slow, "PNG", compress_level=9)
    png_bytes_slow = buf_slow.getvalue()
    if len(png_bytes_slow) <= _PLEX_UPLOAD_SIZE_LIMIT:
        return png_bytes_slow, "image/png"

    if for_plex:
        logger.warning(
            "[PLEX] Rendered PNG (%.1fMB even at max compression) exceeds Plex's upload size limit, falling back to JPEG",
            len(png_bytes_slow) / 1_000_000,
        )
    else:
        logger.debug("[ENCODE] PNG is %.1fMB at max compression, using JPEG", len(png_bytes_slow) / 1_000_000)
    buf2 = BytesIO()
    rgb.save(buf2, "JPEG", quality=max(jpg_quality, 98), subsampling=0)
    return buf2.getvalue(), "image/jpeg"


# v2.2.0-beta.18: title cards have their own upload format, apart from posters.
# A title card is a photo-like 16:9 picture, so JPEG (the default) is about a fifth
# of a PNG's size with no visible difference. TitleCardMaker uses about 70.
TITLE_CARD_UPLOAD_FORMAT = "jpeg"
TITLE_CARD_JPG_QUALITY = 85
_TITLE_CARD_QUALITY_FLOOR = 50
_JPEG_MAGIC = b"\xff\xd8\xff"


def title_card_upload_settings() -> Tuple[str, int]:
    """("jpeg" | "png", JPEG quality) for title cards sent to media servers:
    Settings -> Files and Kometa -> "Title card uploads". Installs from before the setting
    get the default (JPEG at 85); posters keep serverUploadFormat."""
    from .. import database as db
    fmt, q = TITLE_CARD_UPLOAD_FORMAT, TITLE_CARD_JPG_QUALITY
    try:
        iq = (db.get_ui_settings() or {}).get("imageQuality") or {}
        raw = str(iq.get("titleCardUploadFormat") or TITLE_CARD_UPLOAD_FORMAT).lower()
        fmt = "png" if raw == "png" else "jpeg"
        q = int(iq.get("titleCardJpgQuality", TITLE_CARD_JPG_QUALITY))
    except (TypeError, ValueError):
        q = TITLE_CARD_JPG_QUALITY
    except Exception:
        pass
    return fmt, max(_TITLE_CARD_QUALITY_FLOOR, min(100, q))


def encode_title_card_for_upload(data: bytes, for_plex: bool = True, keep_original: bool = False) -> Tuple[bytes, str]:
    """The file a title card goes to a media server as, by the title card upload
    setting (not serverUploadFormat, which is for posters).

    PNG: as before (encode_poster_for_plex, PNG with its JPEG fallback over
    Plex's size limit). JPEG: the card at the title card quality, full colour
    detail. A card that is already a JPEG goes as it is when that file is the
    smaller one (re-encoding can't add detail back), or always when
    keep_original (the server's own card put back, a copy from another server).
    Over Plex's size limit the quality steps down until it fits."""
    from ..custom_posters import ready_jpeg
    ready = ready_jpeg(data)
    if ready:
        return ready
    fmt, q = title_card_upload_settings()
    try:
        img = Image.open(BytesIO(data))
        img.load()
    except Exception as e:
        logger.warning("[PLEX] Couldn't read a title card, uploading it as it is: %s", e)
        return data, "image/jpeg"
    if fmt == "png":
        return encode_poster_for_plex(img.convert("RGB"), for_plex=for_plex, upload_format="png")

    original_ok = (data[:3] == _JPEG_MAGIC and img.mode in ("RGB", "L")
                   and len(data) <= _PLEX_UPLOAD_SIZE_LIMIT)
    if original_ok and keep_original:
        return data, "image/jpeg"
    rgb = img.convert("RGB")
    out = b""
    for quality in sorted({q, *[x for x in (80, 70, 60, _TITLE_CARD_QUALITY_FLOOR) if x < q]}, reverse=True):
        buf = BytesIO()
        rgb.save(buf, "JPEG", quality=quality, subsampling=0, optimize=True)
        out = buf.getvalue()
        if len(out) <= _PLEX_UPLOAD_SIZE_LIMIT:
            if quality != q:
                logger.info("[PLEX] Title card at JPEG quality %d was over the upload size limit, sent at %d", q, quality)
            break
    if original_ok and len(data) <= len(out):
        return data, "image/jpeg"
    return out, "image/jpeg"


def normalize_logo_for_plex(logo_bytes: bytes, fallback_content_type: str = "image/png") -> Tuple[bytes, str]:
    """Normalize logo bytes through PIL before upload to Plex's clearLogos endpoint,
    rather than forwarding raw bytes from an arbitrary source (TMDb/Fanart/upload)
    untouched. Rules out source format quirks (indexed color, ICC profiles,
    interlacing, unusual bit depth) that have caused logos to appear cropped once
    in Plex despite looking correct everywhere in Simposter, without touching
    dimensions/aspect ratio. Falls back to the original bytes/content-type if the
    image can't be parsed, rather than failing the upload outright.

    Every code path that uploads a logo to Plex — the standalone "Send Logo"
    button, and logo uploads during batch/webhook/retry/auto-generate sends —
    must go through this rather than posting fetched bytes directly."""
    from .. import svg_render
    if svg_render.looks_like_svg(logo_bytes, content_type=fallback_content_type):
        # Media servers want a raster logo: render SVG (TMDb/MediUX) to PNG first.
        png = svg_render.svg_to_png(logo_bytes)
        if png:
            logo_bytes = png
    try:
        img = Image.open(BytesIO(logo_bytes)).convert("RGBA")
        buf = BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue(), "image/png"
    except Exception as e:
        logger.warning("[PLEX] Failed to normalize logo image, uploading raw bytes instead: %s", e)
        return logo_bytes, fallback_content_type


def normalize_backdrop_for_plex(backdrop_bytes: bytes, fallback_content_type: str = "image/jpeg", for_plex: bool = True) -> Tuple[bytes, str]:
    """Normalize backdrop bytes through PIL before upload to Plex's /art endpoint.

    Unlike a logo (small, transparent), a backdrop is an opaque photographic image
    that can be multi-MB at full TMDb/Fanart resolution — reuses
    encode_poster_for_plex()'s RGB-flatten + tiered-PNG-then-JPEG-fallback logic
    (same Plex upload size cap applies) rather than normalize_logo_for_plex()'s
    always-PNG approach, which would be the wrong tradeoff here."""
    from ..custom_posters import ready_jpeg
    ready = ready_jpeg(backdrop_bytes)
    if ready:
        return ready
    try:
        img = Image.open(BytesIO(backdrop_bytes)).convert("RGB")
        return encode_poster_for_plex(img, for_plex=for_plex)
    except Exception as e:
        logger.warning("[PLEX] Failed to normalize backdrop image, uploading raw bytes instead: %s", e)
        return backdrop_bytes, fallback_content_type


def embed_library_metadata(
    img: Image.Image,
    library_id: Optional[str],
    library_label: Optional[str],
    movie_title: Optional[str] = None,
    movie_year: Optional[str] = None,
) -> Image.Image:
    """
    Embed library metadata into image for reliable filtering.
    Uses PNG metadata for PNG files, falls back to comment-based metadata for JPEG.
    """
    metadata = {}

    if library_id:
        metadata["simposter_library_id"] = str(library_id)
        metadata["simposter_library_name"] = str(library_label or library_id)

    if movie_title:
        metadata["simposter_movie_title"] = str(movie_title)
    if movie_year:
        metadata["simposter_movie_year"] = str(movie_year)

    if not metadata:
        return img

    # For PNG images, use PNG metadata chunks
    # For JPEG, we'll embed in EXIF or use a different approach
    # Since PIL doesn't easily support custom EXIF fields, we'll use PNG metadata when possible
    # and for JPEG we'll store in the info dict which can be retrieved later

    # Store in image info dict (available for both formats)
    if not hasattr(img, 'info'):
        img.info = {}
    img.info.update(metadata)

    return img


@router.post("/save")
def api_save(req: SaveRequest):
    # Add movie details to options for template variable substitution
    render_options = dict(req.options or {})
    render_options["movie_title"] = req.movie_title or ""
    render_options["movie_year"] = str(req.movie_year) if req.movie_year else ""

    # Load preset season_options if rendering a season (same logic as preview endpoint)
    if req.preset_id:
        preset = db.get_preset(req.template_id or "uniformlogo", req.preset_id)
        if preset:
            # Check if this is a season render based on season_text presence
            is_season = False
            try:
                st = (render_options.get("season_text") or "").strip()
                is_season = len(st) > 0
            except (AttributeError, TypeError):
                is_season = False

            # Use season_options when rendering a season
            if is_season and isinstance(preset.get("season_options"), dict):
                preset_season_opts = preset.get("season_options", {})
                logger.info("[SAVE] Using season_options for design '%s' (season_text='%s')", req.preset_id, st)
                # Merge preset season options with request options (request options take precedence)
                merged_options = {**preset_season_opts, **render_options}
                render_options = merged_options

    # Pass preset_id so the template renderer can look up linked overlay configs
    if req.preset_id:
        render_options["preset_id"] = req.preset_id
    # v1.9.162: collection posters never get overlays.
    if req.is_collection or req.template_id == "collection":
        from ..overlay_engine import without_overlays
        render_options = without_overlays(render_options)

    # Inject Plex media metadata (resolution/codec/audio/edition) plus
    # tmdb_id/media_type for studio/streaming-platform badges. is_tv is passed
    # straight from the request (already known) instead of re-fetching and
    # re-parsing metadata just to re-derive it, which this call site used to do.
    if req.rating_key:
        try:
            from ..config import inject_plex_media_metadata
            inject_plex_media_metadata(
                render_options, req.rating_key,
                is_tv=req.is_tv,
                log_prefix="[SAVE] ",
            )
        except Exception as e:
            logger.debug("[SAVE] Failed to inject media info: %s", e)

    try:
        img = render_poster_image(
            req.template_id,
            req.background_url,
            req.logo_url,
            render_options,
        )
    except ValueError as e:
        # The picture can't be fetched, e.g. a season with no poster anywhere.
        if "download image" not in str(e):
            raise
        logger.warning("[SAVE] %s: %s", req.movie_title, e)
        raise HTTPException(status_code=422, detail="The picked image couldn't be loaded. Pick another one and try again.")

    # Resolve library label for template substitution (prefer display name/title over id)
    # A request without a library (older pages, API calls) uses the library the
    # title was scanned from, instead of the "default" folder.
    library_id = req.library_id
    if not library_id and req.rating_key and not req.is_collection:
        library_id = db.get_library_id_for_rating_key(req.rating_key)
    library_label = resolve_library_label(library_id)

    fmt_settings = get_output_format_settings()

    # {folder} template variable: resolve the real on-disk folder name from Plex.
    # get_media_folder_name() routes to the movie or show-level resolver based on
    # is_tv (see backend/config.py) -- collections have no single <Part>/episode
    # file to derive one from, so they're excluded here and
    # apply_save_location_variables() falls back to {title} automatically.
    folder_name = None
    if req.rating_key and not req.is_collection:
        folder_name = get_media_folder_name(req.rating_key, req.is_tv)

    media_type = "collection" if req.is_collection else ("tv-show" if req.is_tv else "movie")
    ctx = SaveContext(
        media_type=media_type,
        title=req.movie_title,
        year=req.movie_year,
        rating_key=req.rating_key,
        library_label=library_label,
        season=req.season_index if req.is_tv else None,
        filename_override=req.filename,
        folder_name=folder_name,
    )
    try:
        out_path = resolve_save_path(ctx, fmt_settings["ext"])
    except PathTraversalError as e:
        raise HTTPException(status_code=400, detail=str(e))

    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Embed library metadata into the image
    img = embed_library_metadata(img, library_id, library_label, req.movie_title, str(req.movie_year) if req.movie_year else None)

    # Save using the correct format based on user's output format setting
    pil_format = fmt_settings["pil_format"]
    file_ext = out_path.suffix.lower()

    if pil_format == "PNG" or file_ext == '.png':
        # For PNG, properly embed metadata in PNG chunks
        pnginfo = PngImagePlugin.PngInfo()
        pnginfo.add_text("simposter_library_id", str(library_id or ""))
        pnginfo.add_text("simposter_library_name", str(library_label or ""))
        pnginfo.add_text("simposter_movie_title", str(req.movie_title or ""))
        pnginfo.add_text("simposter_movie_year", str(req.movie_year or ""))
        pnginfo.add_text("simposter_rating_key", str(req.rating_key or ""))
        pnginfo.add_text("simposter_is_tv", "1" if req.is_tv else "0")
        img.save(out_path, "PNG", pnginfo=pnginfo, compress_level=fmt_settings["quality"])
    elif pil_format == "WEBP" or file_ext == '.webp':
        # For WebP, convert to RGB and save with quality setting
        img_rgb = img.convert("RGB")
        img_rgb.save(out_path, "WEBP", quality=fmt_settings["quality"])
    else:
        # For JPEG, embed metadata in EXIF UserComment field
        img_rgb = img.convert("RGB")

        # Create EXIF data with library metadata
        exif = img_rgb.getexif()
        if exif is None:
            from PIL.Image import Exif
            exif = Exif()

        # EXIF UserComment tag (0x9286) - store as JSON for easy parsing
        import json
        metadata_json = json.dumps({
            "simposter_library_id": str(library_id or ""),
            "simposter_library_name": str(library_label or ""),
            "simposter_movie_title": str(req.movie_title or ""),
            "simposter_movie_year": str(req.movie_year or ""),
            "simposter_rating_key": str(req.rating_key or ""),
            "simposter_is_tv": "1" if req.is_tv else "0",
        })
        exif[0x9286] = metadata_json.encode('utf-8')  # UserComment field
        exif_bytes = exif.tobytes()
        img_rgb.save(out_path, "JPEG", quality=fmt_settings["quality"], exif=exif_bytes, subsampling=0)

    logger.info("Saved poster to %s (library: %s)", out_path, library_label)
    # v2.2.0-beta.12: listed in History like a Batch Edit save. Square art saves
    # here too, under its own file name: not a poster, so not listed.
    if req.rating_key and (req.filename or "poster.jpg") == "poster.jpg":
        try:
            season = "" if not req.is_tv or req.season_index is None else (
                " - Specials" if req.season_index == 0 else f" - Season {req.season_index}")
            db.record_poster_history(
                rating_key=req.rating_key, library_id=str(library_id or ""),
                title=f"{req.movie_title}{season}", year=req.movie_year,
                template_id=req.template_id, preset_id=req.preset_id,
                action="saved_local", save_path=str(out_path), source="manual",
                server_id=db.get_server_id_for_rating_key(req.rating_key) or "plex-1",
            )
        except Exception as e:
            logger.debug("[SAVE] Couldn't record history for %s: %s", req.rating_key, e)
    return {"status": "ok", "saved_path": out_path}
