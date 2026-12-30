# backend/rendering.py
from __future__ import annotations

from collections import OrderedDict
from io import BytesIO
import re
import shutil
import subprocess
import tempfile
import threading
from typing import Any, Dict, Optional
from pathlib import Path

import requests
from PIL import Image

from .config import logger, settings, EXTERNAL_IMAGE_FETCH_HEADERS
from .templates import get_renderer

# ---------------------------------------------------------------------------
# In-memory image byte cache
# ---------------------------------------------------------------------------
# During live editing the user picks one poster + one logo then repeatedly
# adjusts sliders. Without a cache every 300 ms debounce fires a fresh HTTP
# download of the same two images. This LRU cache keeps rendered cycles fast
# after the first download.
_IMAGE_BYTE_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_IMAGE_BYTE_CACHE_MAX = 30  # ~30-60 MB for typical JPEG poster/logo bytes
_IMAGE_BYTE_CACHE_LOCK = threading.Lock()


def fetch_logo_for_upload(url: str) -> "tuple[bytes, str]":
    """PNG bytes of a logo for uploading to a media server. Goes through
    _download_image(), so the copy the render just downloaded is reused from
    the byte cache, SVG logos are converted, and a failed download is retried
    instead of the upload being skipped."""
    img = _download_image(url)
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), "image/png"


class _BytesResponse:
    """Stands in for a requests response when the bytes came from disk."""

    def __init__(self, content: bytes):
        self.content = content
        self.headers: dict = {}


def _mediux_auth_headers(url: str) -> dict:
    from . import mediux_client
    return mediux_client.auth_headers_for(url)


_OWN_POSTER_PATH = re.compile(r"^/api/(movie|tv-show)/([A-Za-z0-9_-]+)/poster(?:\?[^#]*)?$")
# v1.9.135: a title's backdrop or logo from the media server, as the thumb art
# and title card designers use them when TMDb has none (or no TMDb key is set).
_OWN_ART_PATH = re.compile(r"^/api/(backdrop|logo)/([A-Za-z0-9_-]+)(?:\?[^#]*)?$")
_OWN_UPLOAD_PATH = re.compile(r"^/api/uploaded/([A-Za-z0-9_.-]+)$")
# v2.1.15: the media server's own poster a batch drew on when there was no
# TMDb art (no TMDb id or no TMDb key), kept by content so Overlay Refresh can
# draw on the same picture later (store_render_source()).
_RENDER_SOURCE_PATH = re.compile(r"^/api/render-source/([0-9a-f]{40}\.(?:jpg|png|webp))$")


def _render_source_dir() -> Path:
    from .config import settings as _settings
    return Path(_settings.CONFIG_DIR) / "cache" / "render_sources"


def store_render_source(data: bytes) -> str:
    """Keep a base image Simposter drew on and return the path the renderer
    reads it from (/api/render-source/<sha1>.<ext>). Same bytes, same file."""
    import hashlib
    try:
        fmt = (Image.open(BytesIO(data)).format or "").upper()
    except Exception:
        fmt = ""
    ext = {"PNG": "png", "WEBP": "webp"}.get(fmt, "jpg")
    name = f"{hashlib.sha1(data).hexdigest()}.{ext}"
    d = _render_source_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / name
    if not path.is_file():
        tmp = path.with_name(name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return f"/api/render-source/{name}"


def is_own_image_path(url: Optional[str]) -> bool:
    """True for Simposter's own cached poster, backdrop or logo path, which
    _download_image() reads from disk and never fetches over HTTP."""
    return bool(url and (_OWN_POSTER_PATH.match(url) or _OWN_ART_PATH.match(url)
                         or _RENDER_SOURCE_PATH.match(url)))


def _read_own_cached_poster(url: str) -> Optional[bytes]:
    """Bytes of a title's poster from Simposter's own poster cache, for a
    relative /api/movie/<key>/poster or /api/tv-show/<key>/poster path (what
    /api/preview falls back to for a Jellyfin/Emby title with no TMDb poster).
    Read from disk, never fetched over HTTP. None for any other URL, or when the
    poster isn't cached.

    v2.2.0: also /api/uploaded/<file> (your own uploads), and the same paths as
    full addresses (http://simposter:8003/api/...), which the editor sends. With
    the login on, fetching them over HTTP got "log in first"."""
    url = url or ""
    if url.startswith(("http://", "https://")):
        from urllib.parse import urlsplit
        try:
            parts = urlsplit(url)
        except ValueError:
            return None
        url = parts.path + (("?" + parts.query) if parts.query else "")
    src = _RENDER_SOURCE_PATH.match(url)
    if src:
        candidate = _render_source_dir() / src.group(1)
        try:
            return candidate.read_bytes() if candidate.is_file() else None
        except OSError:
            return None
    up = _OWN_UPLOAD_PATH.match(url)
    if up:
        from .config import settings as _settings
        name = up.group(1)
        if name != Path(name).name or name in ("", ".", ".."):
            return None
        candidate = Path(_settings.UPLOAD_DIR) / name
        try:
            return candidate.read_bytes() if candidate.is_file() else None
        except OSError:
            return None
    art = _OWN_ART_PATH.match(url or "")
    if art:
        from .api import asset_cache
        find = asset_cache._art_cache_path if art.group(1) == "backdrop" else asset_cache._logo_cache_path
        try:
            path = find(art.group(2))
            return path.read_bytes() if path else None
        except OSError:
            return None
    m = _OWN_POSTER_PATH.match(url or "")
    if not m:
        return None
    from .config import POSTER_CACHE_DIR
    name = m.group(2) if m.group(1) == "movie" else f"tv_{m.group(2)}"
    for ext in ("jpg", "jpeg", "png", "webp"):
        candidate = Path(POSTER_CACHE_DIR) / f"{name}.{ext}"
        if candidate.is_file():
            try:
                return candidate.read_bytes()
            except OSError:
                return None
    return None


def _download_image(url: str) -> Image.Image:
    """
    Fetch an image from a URL and return a PIL Image (RGBA).
    Supports both raster images and SVG files (rendered with resvg-py).
    Raises ValueError if the URL is empty or the fetch fails.
    """
    if not url:
        raise ValueError("Empty image URL")

    own = _read_own_cached_poster(url)
    if own is not None:
        img = Image.open(BytesIO(own))
        img.load()
        return img.convert("RGBA")

    from .middleware.validation import assert_fetch_url_safe, safe_get
    assert_fetch_url_safe(url)

    # Cache hit — skip HTTP entirely
    with _IMAGE_BYTE_CACHE_LOCK:
        raw = _IMAGE_BYTE_CACHE.get(url)
        if raw is not None:
            _IMAGE_BYTE_CACHE.move_to_end(url)
    if raw is not None:
        logger.debug("[CACHE] Image cache hit: %s", url[:80])
        try:
            img = Image.open(BytesIO(raw))
            img.load()
            return img.convert("RGBA")
        except Exception:
            with _IMAGE_BYTE_CACHE_LOCK:
                _IMAGE_BYTE_CACHE.pop(url, None)
            raw = None  # fall through to re-download

    # Kometa Creator textures/logos are also kept on disk (kometa_assets.py),
    # so a restart doesn't download them again.
    from . import kometa_assets
    is_kometa_asset = kometa_assets.is_kometa_asset_url(url)
    disk_raw = kometa_assets.read_image(url) if is_kometa_asset else None
    if disk_raw is None:
        # Posters imported through Tools -> Poster Import are kept on disk too.
        from . import custom_posters
        disk_raw = custom_posters.read_cached(url)

    # Retry with backoff on timeouts and connection errors. Connection errors
    # include "Temporary failure in name resolution", which a container's DNS
    # resolver returns now and then during a busy batch.
    max_retries = 0 if disk_raw is not None else 3
    resp = _BytesResponse(disk_raw) if disk_raw is not None else None
    import time as _time
    _dl_start = _time.perf_counter()
    for attempt in range(max_retries):
        try:
            # Increase timeout from 20s to 60s for slow connections
            from . import mediux_client
            resp = safe_get(mediux_client.translate_legacy(url), timeout=60, headers=EXTERNAL_IMAGE_FETCH_HEADERS,
                            headers_for=_mediux_auth_headers)
            resp.raise_for_status()
            break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt  # 1s, 2s
                kind = "Timeout" if isinstance(e, requests.exceptions.Timeout) else "Connection error"
                logger.info("%s downloading image (attempt %d/%d), retrying in %ds: %s", kind, attempt + 1, max_retries, wait_time, url)
                import time
                time.sleep(wait_time)
            else:
                stale = kometa_assets.read_image(url, allow_stale=True) if is_kometa_asset else None
                if stale is not None:
                    resp = _BytesResponse(stale)
                    break
                logger.warning("Failed to download image after %d attempts: %s (%s)", max_retries, url, e)
                raise ValueError(f"Failed to download image after {max_retries} attempts: {url}") from e
        except Exception as e:
            stale = kometa_assets.read_image(url, allow_stale=True) if is_kometa_asset else None
            if stale is not None:
                logger.debug("Using the cached copy of %s after a failed download: %s", url, e)
                resp = _BytesResponse(stale)
                break
            logger.exception("Failed to download image: %s", url)
            raise ValueError(f"Failed to download image: {url}") from e
    if is_kometa_asset and not isinstance(resp, _BytesResponse) and resp is not None:
        kometa_assets.write_image(url, resp.content)
    # v1.9.152: say when a download is what made a render slow.
    _dl_secs = _time.perf_counter() - _dl_start
    if disk_raw is None and resp is not None and _dl_secs >= 1.5:
        logger.info("[RENDER] Downloading an image took %.1f s (%.1f MB): %s",
                    _dl_secs, len(resp.content) / 1e6, url[:120])

    # Store in cache (evict LRU if over limit)
    with _IMAGE_BYTE_CACHE_LOCK:
        _IMAGE_BYTE_CACHE[url] = resp.content
        _IMAGE_BYTE_CACHE.move_to_end(url)
        if len(_IMAGE_BYTE_CACHE) > _IMAGE_BYTE_CACHE_MAX:
            _IMAGE_BYTE_CACHE.popitem(last=False)
            logger.debug("[CACHE] Image cache evicted LRU entry")

    content_type = resp.headers.get("content-type", "").lower()
    is_svg = (
        url.lower().split("?")[0].endswith(".svg")
        or "image/svg" in content_type
    )

    if is_svg:
        # Strategy 0: resvg-py (self-contained wheel; external references removed
        # first, see svg_render.py). The others below are older fallbacks.
        from . import svg_render
        png_data = svg_render.svg_to_png(resp.content)
        if png_data:
            img = Image.open(BytesIO(png_data))
            img.load()
            logger.debug("Converted SVG to PNG via resvg: %s", url)
            return img.convert("RGBA")

        # The fallbacks below only ever get the cleaned SVG (v2.2.0): one with
        # entity declarations, or too large, is not drawn at all. They used to get
        # the raw bytes, external references included. CairoSVG is gone: the
        # Docker image has no Cairo, and it fetched the references itself.
        if len(resp.content) > svg_render._MAX_SVG_BYTES:
            raise ValueError(f"SVG too large: {url[:120]}")
        try:
            _svg_clean = svg_render.sanitize(resp.content.decode("utf-8", errors="replace")).encode("utf-8")
        except ValueError as e:
            raise ValueError(f"SVG refused ({e}): {url[:120]}")

        # Strategy 2: pillow-resvg plugin (bundles resvg for Windows/mac/Linux)
        try:
            import pillow_resvg  # type: ignore  # noqa: F401 - registers SVG opener with Pillow
            try:
                img = Image.open(BytesIO(_svg_clean))
                img.load()
                logger.debug("Successfully converted SVG to PNG via pillow-resvg: %s", url)
                return img.convert("RGBA")
            except Exception as e:
                logger.exception("pillow-resvg failed to decode SVG: %s", url)
        except Exception as e:
            logger.warning("SVG pillow-resvg backend unavailable: %s", e)

        # Strategy 3: external resvg binary (no system installs required)
        # Look for explicit settings.RESVG_PATH, else common repo locations
        resvg_path: Optional[str] = None
        try:
            candidate = settings.RESVG_PATH.strip() if getattr(settings, "RESVG_PATH", "") else ""
            if candidate:
                p = Path(candidate)
                if p.exists():
                    resvg_path = str(p)
            if not resvg_path:
                # Try ./bin/resvg(.exe) and ./tools/resvg/resvg(.exe)
                for rel in ("bin/resvg.exe", "bin/resvg", "tools/resvg/resvg.exe", "tools/resvg/resvg"):
                    p = (Path(__file__).resolve().parent.parent / rel).resolve()
                    if p.exists():
                        resvg_path = str(p)
                        break
        except Exception:
            resvg_path = None

        if resvg_path:
            try:
                with tempfile.TemporaryDirectory() as td:
                    svg_fp = Path(td) / "in.svg"
                    png_fp = Path(td) / "out.png"
                    svg_fp.write_bytes(_svg_clean)
                    # Render at default size; allow resvg to use viewBox. Users can override with RESVG_PATH wrapper if needed.
                    subprocess.run([resvg_path, str(svg_fp), str(png_fp)], check=True, timeout=20)
                    img = Image.open(png_fp)
                    img.load()
                    logger.debug("Successfully converted SVG to PNG via resvg binary: %s", url)
                    return img.convert("RGBA")
            except Exception as e:
                logger.exception("resvg binary failed to convert SVG: %s (path=%s)", url, resvg_path)

        # Strategy 4: Inkscape CLI (widely available)
        inkscape_path: Optional[str] = None
        try:
            cand = settings.INKSCAPE_PATH.strip() if getattr(settings, "INKSCAPE_PATH", "") else ""
            if cand:
                p = Path(cand)
                if p.exists():
                    inkscape_path = str(p)
            if not inkscape_path:
                # Common install locations on Windows/macOS/Linux
                common = [
                    "C:/Program Files/Inkscape/bin/inkscape.exe",
                    "C:/Program Files/Inkscape/inkscape.exe",
                    "/usr/bin/inkscape",
                    "/usr/local/bin/inkscape",
                ]
                for rel in common:
                    p = Path(rel)
                    if p.exists():
                        inkscape_path = str(p)
                        break
            if not inkscape_path:
                # Fallback to PATH, but only if actually present
                found = shutil.which("inkscape")
                if found:
                    inkscape_path = found
        except Exception:
            inkscape_path = None

        if inkscape_path:
            try:
                with tempfile.TemporaryDirectory() as td:
                    svg_fp = Path(td) / "in.svg"
                    png_fp = Path(td) / "out.png"
                    svg_fp.write_bytes(_svg_clean)
                    # Inkscape 1.x syntax
                    cmd = [inkscape_path, "--export-type=png", f"--export-filename={png_fp}", str(svg_fp)]
                    subprocess.run(cmd, check=True, timeout=30)
                    img = Image.open(png_fp)
                    img.load()
                    logger.debug("Successfully converted SVG to PNG via Inkscape: %s", url)
                    return img.convert("RGBA")
            except FileNotFoundError:
                logger.debug("Inkscape not found at path=%s; skipping SVG conversion", inkscape_path)
            except Exception:
                logger.exception("Inkscape failed to convert SVG: %s (path=%s)", url, inkscape_path)

        # If all strategies failed, abort gracefully so rendering can continue without a logo
        raise ValueError(f"SVG not supported or failed to convert: {url}")

    try:
        img = Image.open(BytesIO(resp.content))
        img.load()
        return img.convert("RGBA")
    except Exception as e:
        logger.exception("Failed to decode image from URL: %s", url)
        raise ValueError(f"Failed to decode image: {url}") from e


def render_poster_image(
    template_id: str,
    background_url: str,
    logo_url: Optional[str],
    options: Optional[Dict[str, Any]] = None,
) -> Image.Image:
    """
    Single, canonical entry point for rendering.

    - Downloads the background and optional logo.
    - Looks up the template renderer via templates.get_renderer(...)
    - Passes (bg, logo, options) to that renderer.

    It does *not* know about TMDB, Radarr, presets, poster_filter, etc.
    That logic stays in the API layer (batch/webhooks/plexsend).
    """
    if options is None:
        options = {}
    from .templates.canvas import for_template
    options = for_template(template_id, options)
    # "No Logo" means no logo, whatever logo_url a caller passes. /api/preview
    # always did this; /api/plex/send and the other render paths didn't, so a
    # season whose preset says No Logo got the series logo when sent (Quirk #242).
    if str(options.get("logo_mode") or "").lower() == "none":
        logo_url = None

    if template_id == "kometa":
        # Collections have no photo background source (no TMDb/Fanart art for a
        # Plex collection) — synthesize a flat-color canvas instead of fetching one,
        # unless a background texture was chosen (kometa_texture_url), in which case
        # that image IS the background — fetched independently of the logo, so a
        # texture and a real logo can be composited together (texture underneath,
        # logo on top, same as they would be over a flat color).
        texture_url = options.get("kometa_texture_url")
        if texture_url:
            try:
                bg = _download_image(texture_url).convert("RGB")
            except ValueError:
                logger.warning("Texture download failed, falling back to flat color: %s", texture_url)
                texture_url = None
        if not texture_url:
            from .templates.universal import _hex_to_rgb
            from .templates.canvas import resolve_canvas_size
            base_color = _hex_to_rgb(str(options.get("kometa_base_color", "#202020")))
            bg = Image.new("RGB", resolve_canvas_size(options), base_color)

        if logo_url:
            try:
                logo = _download_image(logo_url)
            except ValueError:
                logger.warning("Logo download failed, continuing without logo: %s", logo_url)
                logo = None
        else:
            logo = None
    # 1) Download images — poster and logo are independent, so fetch them in parallel
    # rather than one after the other. Matters most on a cold cache (e.g. the first
    # preview after opening the editor for a movie); once both are cached, this is
    # already near-instant either way. Same downloads, same decode, same pixels —
    # purely a wait-time change.
    elif logo_url:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as executor:
            bg_future = executor.submit(_download_image, background_url)
            logo_future = executor.submit(_download_image, logo_url)
            bg = bg_future.result()
            try:
                logo = logo_future.result()
            except ValueError:
                # If logo fails, we just render without a logo
                logger.warning("Logo download failed, continuing without logo: %s", logo_url)
                logo = None
    else:
        bg = _download_image(background_url)
        logo = None

    logger.debug(
        "[RENDER] template=%s bg=%s logo=%s options_keys=%s",
        template_id,
        background_url,
        logo_url,
        sorted(options.keys()) if options else [],
    )

    # 2) Template renderer
    renderer = get_renderer(template_id)
    img = renderer(bg, logo, options)
    return img


def render_with_overlay_cache(
    template_id: str,
    preset_id: str,
    poster_url: str,
    logo_url: Optional[str],
    render_options: Dict[str, Any],
    use_cache: bool = True,
) -> Image.Image:
    """
    Render with optional overlay cache.

    If cache is enabled and overlay exists, uses fast path:
    - Download poster
    - Apply zoom/shift
    - Composite cached overlay
    - For uniformlogo: apply logo positioning, text overlay, border
    Otherwise falls back to full render_poster_image.
    """

    from .templates.universal import _resize_cover, _hex_to_rgb, _solid_color_logo, _render_text_overlay, _add_grain
    from PIL import ImageOps

    from .templates.canvas import for_template
    render_options = for_template(template_id, render_options)
    if str((render_options or {}).get("logo_mode") or "").lower() == "none":
        logo_url = None

    # Keyed by preset AND the effect settings + canvas (backend/overlay_cache.py),
    # so a season config or a square canvas never reuses another variant's layer.
    from .overlay_cache import cache_path as _overlay_cache_path, ensure as _ensure_overlay_cache
    overlay_path = _overlay_cache_path(template_id, preset_id, render_options) if preset_id else Path("")

    if use_cache and preset_id and overlay_path.exists():
        try:
            logger.debug(f"[CACHE] Overlay cache enabled and found: {overlay_path}")

            # Download poster and logo in parallel, reusing the shared _download_image()
            # helper instead of a bespoke fetch — gives this path the same LRU byte cache
            # (so repeated renders of the same poster/logo skip the network entirely after
            # the first fetch), retry/backoff on slow connections, SSRF validation, and SVG
            # logo support that the non-cached render path already had. No change to the
            # decoded pixels themselves, just fewer/faster fetches.
            from concurrent.futures import ThreadPoolExecutor

            bg = None
            logo_img = None

            with ThreadPoolExecutor(max_workers=2) as executor:
                # Submit both downloads
                bg_future = executor.submit(_download_image, poster_url)
                logo_future = executor.submit(_download_image, logo_url) if logo_url else None

                # Get background (always needed)
                bg = bg_future.result()

                # Get logo if present
                if logo_future:
                    logo_img = logo_future.result()

            # Base canvas with poster zoom/shift
            from .templates.canvas import resolve_canvas_size
            canvas_w, canvas_h = resolve_canvas_size(render_options)
            poster_zoom = float(render_options.get("poster_zoom", 1.0))
            poster_shift_y = float(render_options.get("poster_shift_y", 0.0))
            poster_shift_x = max(-0.5, min(0.5, float(render_options.get("poster_shift_x", 0.0))))

            canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 255))

            # Must mirror build_base_poster()'s canvas_mode branch (universal.py) --
            # square canvas moves the crop window within cover-resize slack (real
            # content revealed); default canvas pastes at a raw pixel offset,
            # intentionally letting the black base canvas show through as a
            # border at larger shift values (Quirk #53).
            if render_options.get("canvas_mode") in ("square", "thumb"):
                from .templates.universal import place_on_short_canvas
                base, paste_y = place_on_short_canvas(bg, canvas_w, canvas_h, zoom=poster_zoom, shift_y=poster_shift_y,
                                                      shift_x=poster_shift_x, thumb=render_options.get("canvas_mode") == "thumb")
                from .poster_looks import apply_look
                canvas.paste(apply_look(base, render_options), (0, paste_y))
            else:
                base = _resize_cover(bg, canvas_w, canvas_h, zoom=poster_zoom, shift_x=poster_shift_x)
                shift_px = int(poster_shift_y * canvas_h)
                from .poster_looks import apply_look
                canvas.paste(apply_look(base, render_options), (0, shift_px))

            # Composite cached overlay
            overlay = Image.open(overlay_path).convert("RGBA")
            canvas = Image.alpha_composite(canvas, overlay)

            # Apply grain after overlay (fresh per-render for proper blending)
            grain_amount = float(render_options.get("grain_amount", 0.0))
            if grain_amount > 0:
                canvas_rgb = canvas.convert("RGB")
                canvas_rgb = _add_grain(canvas_rgb, grain_amount)
                canvas = canvas_rgb.convert("RGBA")

            # ---- Overlay configs, "below logo+text" bucket (must mirror uniformlogo.py) ----
            from .templates.universal import apply_overlay_config
            from .overlay_engine import overlay_metadata
            metadata = overlay_metadata(render_options)
            overlay_config_ids = render_options.get("overlay_config_ids") or []
            overlay_config_ids_below = [
                cid for cid in (render_options.get("overlay_config_ids_below") or []) if cid in overlay_config_ids
            ]
            no_overlays = bool(render_options.get("no_overlays"))  # v1.9.162: collection posters
            if overlay_config_ids_below and not no_overlays:
                canvas = apply_overlay_config(canvas, None, template_id, metadata, overlay_config_ids_below)

            # Logo handling
            # v2.1.0-beta.4: title behind the subject (subject_cutout.py)
            from .subject_cutout import Layering, title_of
            from .templates.universal import place_like_poster
            # The subject is found on the raw background art, before any look, grain,
            # matte, fade or overlay, then placed like the art (v2.1.0-beta.7).
            layering = Layering(render_options, title_of(render_options), raw=bg,
                                place=lambda m: place_like_poster(m, render_options))
            layering.take(canvas, layering.logo and bool(logo_url and logo_img), "logo")
            if logo_url and logo_img:
                logo = logo_img

                logo_mode = str(render_options.get("logo_mode", "stock") or "stock")
                logo_hex = str(render_options.get("logo_hex", "#FFFFFF") or "#FFFFFF")

                if logo_mode == "match":
                    poster_avg = bg.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
                    color = poster_avg[:3]
                    logo = _solid_color_logo(logo, color)
                elif logo_mode == "hex":
                    color = _hex_to_rgb(logo_hex)
                    logo = _solid_color_logo(logo, color)

                if template_id in ("uniformlogo", "thumbart", "titlecard", "backdrop", "collection"):
                    max_w = render_options.get("uniform_logo_max_w", 600)
                    # Height-anchored limits follow the canvas, as the full render does
                    # (uniformlogo.py -> scale_options_for_canvas): without this a thumb
                    # or square preview drew a tall logo larger than the real render.
                    from .templates.canvas import scale_options_for_canvas as _scale_for_canvas
                    max_h = _scale_for_canvas(render_options).get("uniform_logo_max_h", 240)
                    offset_x_pct = render_options.get("uniform_logo_offset_x", 0.5)
                    offset_y_pct = render_options.get("uniform_logo_offset_y", 0.78)

                    cx = int(canvas_w * offset_x_pct)
                    cy = int(canvas_h * offset_y_pct)

                    lw, lh = logo.size
                    scale = max_w / lw
                    if lh * scale > max_h:
                        scale = max_h / lh

                    if render_options.get("uniform_logo_override_enabled", False):
                        scale = render_options.get("uniform_logo_override_scale", scale)
                        offset_y_pct = render_options.get("uniform_logo_override_offset_y", offset_y_pct)
                        cy = int(canvas_h * offset_y_pct)

                    new_w = int(lw * scale)
                    new_h = int(lh * scale)
                    logo_res = logo.resize((new_w, new_h), Image.LANCZOS)

                    h_align = render_options.get("uniform_logo_h_align", "center")
                    v_align = render_options.get("uniform_logo_v_align", "center")

                    box_left = cx - max_w // 2
                    box_right = cx + max_w // 2
                    box_top = cy - max_h // 2
                    box_bottom = cy + max_h // 2

                    if h_align == "left":
                        x = box_left
                    elif h_align == "right":
                        x = box_right - new_w
                    else:
                        x = cx - new_w // 2

                    if v_align == "top":
                        y = box_top
                    elif v_align == "bottom":
                        y = box_bottom - new_h
                    else:
                        y = cy - new_h // 2

                    if render_options.get("uniform_logo_shadow_enabled", False):
                        from .poster_looks import logo_with_effects
                        shadowed, pad = logo_with_effects(logo_res, render_options, canvas_w)
                        canvas.paste(shadowed, (x - pad, y - pad), shadowed)
                    else:
                        canvas.paste(logo_res, (x, y), logo_res)

                    logger.info("[CACHE] Applied uniformlogo positioning with cached overlay")
                else:
                    logger.info(f"[CACHE] Template {template_id} logo positioning not implemented in cache path; falling back")
                    return render_poster_image(template_id, poster_url, logo_url, render_options)

            # Text overlay
            # (and a title card's second text box, v1.9.169)
            from .templates.canvas import scale_options_for_canvas as _scale_for_canvas
            from .templates.universal import render_custom_texts
            canvas = layering.put_back(canvas)
            layering.take(canvas, layering.text, "text")
            canvas = render_custom_texts(canvas, _scale_for_canvas(render_options))
            canvas = layering.put_back(canvas)

            # Border
            if render_options.get("border_enabled", False):
                px = render_options.get("border_px", 0)
                if px > 0:
                    border_color = render_options.get("border_color", "#FFFFFF")
                    canvas = ImageOps.expand(canvas, border=px, fill=border_color)

            # Apply overlay configurations, "above logo+text" bucket (mirrors uniformlogo.py)
            overlay_config_ids_above = [cid for cid in overlay_config_ids if cid not in overlay_config_ids_below]
            if (preset_id or overlay_config_ids_above) and not no_overlays:
                canvas = apply_overlay_config(canvas, preset_id, template_id, metadata, overlay_config_ids_above)

            logger.info("[CACHE] Successfully rendered with cached overlay")
            return canvas.convert("RGB")

        except Exception as e:
            logger.warning(f"[CACHE] Failed to use overlay cache, falling back to full render: {e}")

    else:
        if use_cache and preset_id:
            logger.info("[CACHE] No cached overlay yet for design '%s' with these settings; full render this time, building it for next time", preset_id)
        else:
            logger.debug("[CACHE] Overlay cache off for template=%s preset=%s; full render", template_id, preset_id)
        # Self-heal a missing cache instead of falling back to a full render forever.
        # A preset can end up with no cached overlay for reasons that have nothing
        # to do with this specific render: POST /api/presets/import (used by
        # onboarding's default-preset import and Template Manager's "Import
        # Simposter defaults", Quirk #71/#72) writes presets straight into the DB
        # via db.merge_presets() and never calls generate_overlay() the way
        # api_save_preset() does -- so every one of this app's own shipped default
        # presets (simposter-main, budget-daps, ...) permanently took the slow,
        # full-render path on every single use, forever, until a user happened to
        # manually re-save that exact preset once through the editor. Generating +
        # persisting it now, via the same generate_overlay() call api_save_preset()
        # already uses, means only the *next* render of this template/preset pays
        # the slow path, not every one from here on.
        #
        # Safe to do here specifically because: (1) generate_overlay() only bakes
        # deterministic, options-only effects (matte/fade/vignette/wash) with zero
        # per-item content -- no logo/text/poster is ever part of this cached PNG
        # (Quirk #19) -- so it's correct to reuse across every item that shares
        # this template+preset; (2) this branch is only reachable when the caller
        # already explicitly opted into use_cache=True, and the one caller that
        # must never cache mid-edit state -- the manual single-item editor's live
        # preview -- always sends disableOverlayCache=true (render.ts, Quirk #17),
        # so it can never reach here with unsaved slider-drag values baked in.
        if use_cache and preset_id:
            _ensure_overlay_cache(template_id, preset_id, render_options)

    return render_poster_image(template_id, poster_url, logo_url, render_options)


def generate_overlay(
    options: Dict[str, Any],
    canvas_w: int = 2000,
    canvas_h: int = 3000
) -> Image.Image:
    """
    Generate a cached overlay containing deterministic effects (matte, fade, vignette, wash).
    Grain is applied fresh per-render for proper blending and visibility.
    
    Returns RGBA image that can be composited over any poster.
    """
    from PIL import ImageDraw, ImageFilter
    
    # Extract options with defaults
    matte_height_ratio = float(options.get("matte_height_ratio", 0.0))
    fade_height_ratio = float(options.get("fade_height_ratio", 0.0))
    top_matte_height_ratio = float(options.get("top_matte_height_ratio", 0.0))
    top_fade_height_ratio = float(options.get("top_fade_height_ratio", 0.0))
    vignette_strength = float(options.get("vignette_strength", 0.0))
    v12_wash_strength = float(options.get("v12_wash_strength", 0.0))

    # Clamp values
    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    matte_height_ratio = clamp(matte_height_ratio, 0.0, 0.5)
    fade_height_ratio = clamp(fade_height_ratio, 0.0, 1.0)
    top_matte_height_ratio = clamp(top_matte_height_ratio, 0.0, 0.5)
    top_fade_height_ratio = clamp(top_fade_height_ratio, 0.0, 1.0)
    vignette_strength = clamp(vignette_strength, 0.0, 1.0)
    v12_wash_strength = clamp(v12_wash_strength, 0.0, 1.0)
    
    # Start with transparent canvas
    overlay = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    
    # --- MATTE + FADE (bottom + top) ---
    # These create opacity gradients that darken the bottom and/or top portion
    matte_h = int(canvas_h * matte_height_ratio)
    fade_h = int(canvas_h * fade_height_ratio)
    top_matte_h = int(canvas_h * top_matte_height_ratio)
    top_fade_h = int(canvas_h * top_fade_height_ratio)

    if matte_h > 0 or fade_h > 0 or top_matte_h > 0 or top_fade_h > 0:
        # Create black layer with alpha gradient
        matte_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        pixels = matte_layer.load()

        matte_start = canvas_h - matte_h
        fade_start = max(0, matte_start - fade_h)
        top_matte_end = top_matte_h
        top_fade_end = min(canvas_h, top_matte_end + top_fade_h)

        for y in range(canvas_h):
            if y >= matte_start:
                bottom_alpha = 255  # solid black
            elif y >= fade_start:
                t = (y - fade_start) / max(fade_h, 1)
                bottom_alpha = int(255 * t)
            else:
                bottom_alpha = 0  # transparent

            if y < top_matte_end:
                top_alpha = 255  # solid black
            elif y < top_fade_end:
                t = (top_fade_end - y) / max(top_fade_h, 1)  # mirror of the bottom ramp
                top_alpha = int(255 * t)
            else:
                top_alpha = 0  # transparent

            alpha = max(bottom_alpha, top_alpha)

            for x in range(canvas_w):
                pixels[x, y] = (0, 0, 0, alpha)

        overlay = Image.alpha_composite(overlay, matte_layer)
    
    # --- VIGNETTE ---
    # Creates radial darkening from edges
    if vignette_strength > 0:
        vig_layer = Image.new("L", (canvas_w, canvas_h), 0)
        draw = ImageDraw.Draw(vig_layer)
        
        steps = 60
        max_r = max(canvas_w, canvas_h)
        
        for i in range(steps):
            r = max_r * (i / steps)
            a = int(255 * vignette_strength * (i / steps))
            bbox = (canvas_w / 2 - r, canvas_h / 2 - r, canvas_w / 2 + r, canvas_h / 2 + r)
            draw.ellipse(bbox, fill=a)
        
        vig_layer = vig_layer.filter(ImageFilter.GaussianBlur(90))
        
        # Convert to RGBA black with alpha from vignette
        vig_rgba = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        vig_pixels = vig_rgba.load()
        vig_alpha = vig_layer.load()
        
        for y in range(canvas_h):
            for x in range(canvas_w):
                vig_pixels[x, y] = (0, 0, 0, vig_alpha[x, y])
        
        overlay = Image.alpha_composite(overlay, vig_rgba)
    
    # --- WASH EFFECT ---
    # Neutral grey tone overlay for cinematic washout
    if v12_wash_strength > 0:
        wash_layer = Image.new("RGBA", (canvas_w, canvas_h), (32, 32, 32, int(255 * v12_wash_strength)))
        overlay = Image.alpha_composite(overlay, wash_layer)
    
    return overlay
