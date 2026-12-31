# backend/templates/universal.py
# Universal template with full creative controls for cinematic posters

from typing import Dict, Any, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageOps, ImageEnhance, ImageFilter, ImageChops, ImageFont
import re
import random
import numpy as np
import os
import io
import time
import hashlib
import threading
from pathlib import Path
from ..config import settings, logger, EXTERNAL_IMAGE_FETCH_HEADERS

# ============================================================
# Helpers
# ============================================================

def _resize_cover(
    img: Image.Image,
    target_w: int,
    target_h: int,
    zoom: float = 1.0,
    shift_y: float = 0.0,
    shift_x: float = 0.0,
) -> Image.Image:
    """
    Resize to fully cover the target canvas (like CSS background-size: cover),
    then apply an extra zoom factor (poster_zoom) and crop.

    shift_y (-0.5..0.5, matching poster_shift_y's own range) moves the crop
    window within whatever vertical slack the cover-resize left over, instead of
    always center-cropping. The available slack is `new_h - target_h` -- for a
    source aspect ratio much narrower than the target canvas (e.g. a 2:3 poster
    on a 1:1 square canvas, i.e. Square Art) that slack is large and a shift
    genuinely reveals previously-hidden content. For a source that already
    closely matches the target aspect (e.g. a 2:3 poster on the default 2:3
    canvas) the slack is at or near zero, so this function's shift_y is a no-op
    there by construction -- callers on the default (non-square) canvas do NOT
    pass shift_y here; they call this with shift_y=0.0 for a plain center-crop,
    then apply the shift themselves as a raw pixel paste-offset afterward, which
    intentionally CAN move the poster off-frame and reveal a black border at the
    edge -- that letterbox look is a deliberate, user-wanted effect for the
    normal poster editor, not a bug (see Quirk #53's follow-up correction: an
    earlier version of this function tried to eliminate that black-border
    behavior everywhere, which undid something the user explicitly relied on).
    """
    w, h = img.size
    if w == 0 or h == 0:
        return img.resize((target_w, target_h), Image.LANCZOS)

    base_scale = max(target_w / w, target_h / h)
    scale = base_scale * max(zoom, 0.01)

    new_w = int(w * scale)
    new_h = int(h * scale)
    resized = img.resize((new_w, new_h), Image.LANCZOS)

    # shift_x (-0.5..0.5) moves the crop window within the horizontal slack the
    # same way shift_y does vertically. Positive moves the image RIGHT (the crop
    # window moves toward the source's left edge). Mostly useful for a wide
    # backdrop used as a poster background, where most of the width is cropped.
    max_x_offset = max(0, new_w - target_w)
    x = int(max_x_offset * (0.5 - shift_x))
    x = max(0, min(x, max_x_offset))

    max_y_offset = max(0, new_h - target_h)
    center_y = max_y_offset // 2
    # Positive shift_y means the poster visually moves DOWN in the frame (matching
    # the original paste-offset convention) -- i.e. the crop window moves UP
    # toward the source's top edge, revealing more of what was above it.
    y = center_y - int(shift_y * max_y_offset)
    y = max(0, min(y, max_y_offset))

    if new_w >= target_w and new_h >= target_h:
        return resized.crop((x, y, x + target_w, y + target_h))

    # Zoomed out below "cover" (zoom < 1): the image no longer fills the canvas
    # on at least one axis. Center it on black on that axis rather than letting
    # crop() pin it to the top-left corner.
    cropped = resized.crop((x, y, x + min(new_w, target_w), y + min(new_h, target_h)))
    out = Image.new(resized.mode, (target_w, target_h))
    out.paste(cropped, ((target_w - cropped.width) // 2, (target_h - cropped.height) // 2))
    return out


def place_on_short_canvas(img: Image.Image, target_w: int, target_h: int, zoom: float = 1.0,
                          shift_y: float = 0.0, shift_x: float = 0.0, thumb: bool = False) -> tuple:
    """Square/Thumb canvas: (image, paste_y). The shift moves the crop window within
    the cover-resize's slack (real content revealed, Quirk #43/#44). On the Thumb
    canvas a 16:9 backdrop has no vertical slack, so the shift did nothing there;
    with no slack the shift is a pixel offset instead, as on the poster canvas
    (Quirk #53). Square (2:3 poster, lots of slack) is unchanged."""
    out = _resize_cover(img, target_w, target_h, zoom=zoom, shift_y=shift_y, shift_x=shift_x)
    if thumb and shift_y:
        w, h = img.size
        if w and h:
            new_h = int(h * max(target_w / w, target_h / h) * max(zoom, 0.01))
            if new_h - target_h < 2:
                return out, int(shift_y * target_h)
    return out, 0


def _add_vignette(img: Image.Image, strength: float) -> Image.Image:
    """Radial vignette; strength 0..1."""
    if strength <= 0:
        return img

    img = img.convert("RGB")
    w, h = img.size
    steps = 60
    if strength <= 1:
        # v2.2.0: the loop below always ends with an ellipse wider than the whole
        # picture, so its mask is one flat value and the 90 px blur of it changes
        # nothing. Same picture, about 140 ms faster per render.
        a = int(255 * strength * ((steps - 1) / steps))
        return Image.composite(Image.new("RGB", (w, h), 0), img, Image.new("L", (w, h), a))
    vig = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(vig)

    max_r = max(w, h)

    for i in range(steps):
        r = max_r * (i / steps)
        a = int(255 * strength * (i / steps))
        bbox = (w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r)
        draw.ellipse(bbox, fill=a)

    vig = vig.filter(ImageFilter.GaussianBlur(90))
    black = Image.new("RGB", (w, h), 0)
    return Image.composite(black, img, vig)



def _add_grain(img: Image.Image, amount: float) -> Image.Image:
    """Film grain; amount 0..0.6"""
    if amount <= 0:
        return img
    
    img = img.convert("RGB")
    w, h = img.size
    
    # Pre-compute grain layer once
    grain_array = np.random.uniform(-128 * amount, 128 * amount, (h, w))
    grain_array = (128 + grain_array).clip(0, 255).astype(np.uint8)
    
    grain = Image.fromarray(grain_array, mode='L')
    grain = grain.filter(ImageFilter.GaussianBlur(1.5))
    grain_rgb = Image.merge("RGB", (grain, grain, grain))
    return Image.blend(img, grain_rgb, amount)


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert #RRGGBB (or RRGGBB) to (r,g,b)."""
    h = str(hex_color or "").strip().lstrip("#")
    if len(h) == 8:  # #RRGGBBAA: the alpha isn't used here
        h = h[:6]
    if len(h) == 3:  # #RGB
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (255, 255, 255)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:  # "#zzzzzz" used to stop the whole render
        return (255, 255, 255)


def _solid_color_logo(logo: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    """
    Return a logo where ONLY the non-transparent regions are filled with `color`,
    keeping the original alpha. No boxes / backgrounds.
    """
    logo = logo.convert("RGBA")
    r, g, b, a = logo.split()
    cr, cg, cb = color
    return Image.merge(
        "RGBA",
        (
            Image.new("L", logo.size, cr),
            Image.new("L", logo.size, cg),
            Image.new("L", logo.size, cb),
            a,
        ),
    )


# Kometa Creator default fonts, from Kometa-Team/Defaults-Image-Creation's
# create_defaults/fonts/ (MIT licensed) — the same alias table
# create_poster.ps1 itself uses (Get-BundledFontPath), so names typed exactly
# as in that ecosystem (e.g. "ComfortAa-Medium") resolve correctly.
_KOMETA_REMOTE_FONTS_BASE_URL = (
    "https://raw.githubusercontent.com/Kometa-Team/Defaults-Image-Creation/"
    "main/create_defaults/fonts/"
)
_KOMETA_REMOTE_FONTS = {
    "barlowregular": "Barlow-Regular.ttf",
    # Upstream renamed Bebas-Regular to BebasNeue-Regular; keep the old name working.
    "bebasregular": "BebasNeue-Regular.ttf",
    "bebasneue": "BebasNeue-Regular.ttf",
    "bebasneueregular": "BebasNeue-Regular.ttf",
    "boecklinsuniverse": "BoecklinsUniverse.ttf",
    "boogalooregular": "Boogaloo-Regular.ttf",
    "cherrycreamsoda": "CherryCreamSoda-Regular.ttf",
    "cherrycreamsodaregular": "CherryCreamSoda-Regular.ttf",
    "comfortaamedium": "Comfortaa-Medium.ttf",
    "jurabold": "Jura-Bold.ttf",
    "limelightregular": "Limelight-Regular.ttf",
    "monoton": "Monoton-Regular.ttf",
    "plusjakartasans": "PlusJakartaSans-Bold.ttf",
    "plusjakartasansbold": "PlusJakartaSans-Bold.ttf",
    "monotonregular": "Monoton-Regular.ttf",
    "pressstart2p": "Press-Start-2P.ttf",
    "righteous": "Righteous-Regular.ttf",
    "righteousregular": "Righteous-Regular.ttf",
    "ryeregular": "Rye-Regular.ttf",
    "specialelite": "SpecialElite-Regular.ttf",
    "specialeliteregular": "SpecialElite-Regular.ttf",
    "trochut": "Trochut-Regular.ttf",
    "trochutregular": "Trochut-Regular.ttf",
    "unifrakturcook": "UnifrakturCook-Bold.ttf",
    "unifrakturcookbold": "UnifrakturCook-Bold.ttf",
    "yesteryear": "Yesteryear-Regular.ttf",
    "yesteryearregular": "Yesteryear-Regular.ttf",
}

# Fonts bundled with Kometa itself (Kometa-Team/Kometa's fonts/ folder, open
# font licenses). Kometa overlay files name them by file, e.g. its default
# "Roboto-Medium.ttf"; fetched and cached on first use like the ones above.
_KOMETA_REPO_FONTS_BASE_URL = "https://raw.githubusercontent.com/Kometa-Team/Kometa/master/fonts/"
_KOMETA_REPO_FONTS = {_n.rsplit(".", 1)[0].lower().replace("-", "").replace("_", ""): _n for _n in (
    "Arimo-Bold.ttf",
    "Arimo-BoldItalic.ttf",
    "Arimo-Italic.ttf",
    "Arimo-Medium.ttf",
    "Arimo-MediumItalic.ttf",
    "Arimo-Regular.ttf",
    "Arimo-SemiBold.ttf",
    "Arimo-SemiBoldItalic.ttf",
    "Comfortaa-Bold.ttf",
    "Comfortaa-Light.ttf",
    "Comfortaa-Medium.ttf",
    "Comfortaa-Regular.ttf",
    "Comfortaa-SemiBold.ttf",
    "Consensus-Bold.otf",
    "Consensus-ExtraLight.otf",
    "Consensus-Light.otf",
    "Consensus-Medium.otf",
    "Consensus-Regular.otf",
    "Consensus-SemiBold.otf",
    "Consensus-Thin.otf",
    "Figtree-Black.ttf",
    "Figtree-BlackItalic.ttf",
    "Figtree-Bold.ttf",
    "Figtree-BoldItalic.ttf",
    "Figtree-ExtraBold.ttf",
    "Figtree-ExtraBoldItalic.ttf",
    "Figtree-Italic.ttf",
    "Figtree-Light.ttf",
    "Figtree-LightItalic.ttf",
    "Figtree-Medium.ttf",
    "Figtree-MediumItalic.ttf",
    "Figtree-Regular.ttf",
    "Figtree-SemiBold.ttf",
    "Figtree-SemiBoldItalic.ttf",
    "Inter-Black.ttf",
    "Inter-Bold.ttf",
    "Inter-ExtraBold.ttf",
    "Inter-ExtraLight.ttf",
    "Inter-Light.ttf",
    "Inter-Medium.ttf",
    "Inter-Regular.ttf",
    "Inter-SemiBold.ttf",
    "Inter-Thin.ttf",
    "Lato-Black.ttf",
    "Lato-BlackItalic.ttf",
    "Lato-Bold.ttf",
    "Lato-BoldItalic.ttf",
    "Lato-Italic.ttf",
    "Lato-Light.ttf",
    "Lato-LightItalic.ttf",
    "Lato-Regular.ttf",
    "Lato-Thin.ttf",
    "Lato-ThinItalic.ttf",
    "LibreFranklin-Black.ttf",
    "LibreFranklin-BlackItalic.ttf",
    "LibreFranklin-Bold.ttf",
    "LibreFranklin-BoldItalic.ttf",
    "LibreFranklin-ExtraBold.ttf",
    "LibreFranklin-ExtraBoldItalic.ttf",
    "LibreFranklin-ExtraLight.ttf",
    "LibreFranklin-ExtraLightItalic.ttf",
    "LibreFranklin-Italic.ttf",
    "LibreFranklin-Light.ttf",
    "LibreFranklin-LightItalic.ttf",
    "LibreFranklin-Medium.ttf",
    "LibreFranklin-MediumItalic.ttf",
    "LibreFranklin-Regular.ttf",
    "LibreFranklin-SemiBold.ttf",
    "LibreFranklin-SemiBoldItalic.ttf",
    "LibreFranklin-Thin.ttf",
    "LibreFranklin-ThinItalic.ttf",
    "Montserrat-Black.ttf",
    "Montserrat-BlackItalic.ttf",
    "Montserrat-Bold.ttf",
    "Montserrat-BoldItalic.ttf",
    "Montserrat-ExtraBold.ttf",
    "Montserrat-ExtraBoldItalic.ttf",
    "Montserrat-ExtraLight.ttf",
    "Montserrat-ExtraLightItalic.ttf",
    "Montserrat-Italic.ttf",
    "Montserrat-Light.ttf",
    "Montserrat-LightItalic.ttf",
    "Montserrat-Medium.ttf",
    "Montserrat-MediumItalic.ttf",
    "Montserrat-Regular.ttf",
    "Montserrat-SemiBold.ttf",
    "Montserrat-SemiBoldItalic.ttf",
    "Montserrat-Thin.ttf",
    "Montserrat-ThinItalic.ttf",
    "Roboto-Black.ttf",
    "Roboto-BlackItalic.ttf",
    "Roboto-Bold.ttf",
    "Roboto-BoldItalic.ttf",
    "Roboto-Italic.ttf",
    "Roboto-Light.ttf",
    "Roboto-LightItalic.ttf",
    "Roboto-Medium.ttf",
    "Roboto-MediumItalic.ttf",
    "Roboto-Regular.ttf",
    "Roboto-Thin.ttf",
    "Roboto-ThinItalic.ttf",
    "SourceSans3-Black.ttf",
    "SourceSans3-BlackItalic.ttf",
    "SourceSans3-Bold.ttf",
    "SourceSans3-BoldItalic.ttf",
    "SourceSans3-ExtraBold.ttf",
    "SourceSans3-ExtraBoldItalic.ttf",
    "SourceSans3-ExtraLight.ttf",
    "SourceSans3-ExtraLightItalic.ttf",
    "SourceSans3-Italic.ttf",
    "SourceSans3-Light.ttf",
    "SourceSans3-LightItalic.ttf",
    "SourceSans3-Medium.ttf",
    "SourceSans3-MediumItalic.ttf",
    "SourceSans3-Regular.ttf",
    "SourceSans3-SemiBold.ttf",
    "SourceSans3-SemiBoldItalic.ttf",
)}


# Open look-alikes for common fonts that aren't free to ship (and aren't in the
# Docker image): a preset naming "Arial" renders with Arimo, Google's
# metric-compatible Arial replacement (Apache 2.0), instead of falling back to
# DejaVu Sans. Only used when the real font isn't installed.
_OPEN_SUBSTITUTES = {
    "arial": ("Arimo-Regular", "Arimo-Bold"),
    "arialbold": ("Arimo-Bold", "Arimo-Bold"),
    "arialregular": ("Arimo-Regular", "Arimo-Bold"),
    "helvetica": ("Arimo-Regular", "Arimo-Bold"),
    "helveticaneue": ("Arimo-Regular", "Arimo-Bold"),
    "helveticabold": ("Arimo-Bold", "Arimo-Bold"),
    # v2.1.1-beta.3: Liberation Sans is in the Docker image but not on Windows
    # or macOS source runs, and many starters use it. Arimo is the same design.
    "liberationsans": ("Arimo-Regular", "Arimo-Bold"),
    "liberationsansregular": ("Arimo-Regular", "Arimo-Bold"),
    "liberationsansbold": ("Arimo-Bold", "Arimo-Bold"),
}

# Fonts downloaded when the Simposter defaults are imported, so they're ready
# (and in the font list) before first use. All open licenses (OFL/Apache 2.0),
# fetched from simposter-assets (Kometa's repos as a backup) rather than
# shipped with Simposter. The defaults import also downloads the rest of
# simposter-assets' fonts (prefetch_all_asset_fonts()).
STARTER_FONTS = [
    "Arimo-Regular", "Arimo-Bold",
    "Roboto-Regular", "Roboto-Medium", "Roboto-Bold",
    "Inter-Regular", "Inter-Bold",
    "Montserrat-Regular", "Montserrat-Bold",
    "Lato-Regular", "Lato-Bold",
    "Comfortaa-Medium", "BebasNeue-Regular",
]


def _normalize_font_token(name: str) -> str:
    return "".join(c for c in (name or "").lower() if c.isalnum())


def _kometa_fonts_cache_dir() -> Path:
    cache_dir = Path(settings.CONFIG_DIR) / "fonts_cache"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return cache_dir


_FAILED_FONT_FETCHES: set = set()


def _load_remote_kometa_font(font_family: str, font_size: int, boldish: bool):
    """
    Fetch-and-cache-on-first-use: if font_family matches one of the Kometa
    Creator default fonts, fetch it once from Kometa-Team/Defaults-Image-
    Creation into a local disk cache, then load from there on every call
    after (never re-fetched, never fetched at all for fonts never requested).
    Fails soft (returns None) on any network/IO error so a GitHub outage never
    breaks rendering — _load_font()'s remaining fallback chain (system fonts,
    then PIL's default) still applies.
    """
    token = _normalize_font_token(font_family)
    # A font already in the cache under this name is used as is. This keeps
    # fonts working that upstream later renamed or removed (e.g. Helvetica-Bold,
    # which isn't free to redistribute, or the old Bebas-Regular).
    cache_dir = _kometa_fonts_cache_dir()
    try:
        for f in cache_dir.iterdir():
            if f.suffix.lower() in (".ttf", ".otf", ".ttc") and _normalize_font_token(f.stem) == token:
                return ImageFont.truetype(str(f), font_size)
    except Exception:
        pass
    filename = _KOMETA_REMOTE_FONTS.get(token)
    base_url = _KOMETA_REMOTE_FONTS_BASE_URL
    if not filename:
        filename = _KOMETA_REPO_FONTS.get(token)
        base_url = _KOMETA_REPO_FONTS_BASE_URL
    if not filename:
        return None

    cache_path = cache_dir / filename
    if not cache_path.exists():
        if filename in _FAILED_FONT_FETCHES:
            return None
        try:
            import requests
            resp = requests.get(base_url + filename, timeout=10)
            resp.raise_for_status()
            cache_path.write_bytes(resp.content)
            logger.info("[FONT] Fetched and cached '%s' from Kometa-Team on GitHub", filename)
        except Exception as e:
            logger.debug("[FONT] Failed to fetch remote font '%s': %s", filename, e)
            # Don't retry on every render; a restart tries again.
            _FAILED_FONT_FETCHES.add(filename)
            return None

    try:
        return ImageFont.truetype(str(cache_path), font_size)
    except Exception as e:
        logger.debug("[FONT] Failed to load cached remote font %s: %s", cache_path, e)
        return None


# Simposter's own font set (PJGitHub9/simposter-assets, fonts/): open-license
# fonts with an index, fonts/fonts.json, mapping each font name to its file and,
# for variable fonts (several weights in one file), the named weight to use.
# Tried before Kometa's repos. Files go in fonts_cache/simposter-assets/, a
# subfolder so the Kometa cache's match-by-file-name never picks up a variable
# file under the wrong weight.
_ASSET_FONTS_BASE_URL = "https://raw.githubusercontent.com/PJGitHub9/simposter-assets/main/fonts/"
_ASSET_FONTS_INDEX_MAX_AGE = 24 * 3600
_asset_fonts_lock = threading.Lock()
_asset_fonts_index: Optional[Dict[str, dict]] = None  # normalized name -> entry
_asset_fonts_index_checked = 0.0


def _asset_fonts_dir() -> Path:
    d = _kometa_fonts_cache_dir() / "simposter-assets"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


def _asset_fonts_entries(refresh: bool = False) -> Dict[str, dict]:
    """fonts.json, keyed by normalized font name. Cached on disk and re-fetched
    once a day; a failed fetch keeps the stored copy (and waits 10 minutes)."""
    global _asset_fonts_index, _asset_fonts_index_checked
    import json
    import time
    with _asset_fonts_lock:
        now = time.time()
        path = _asset_fonts_dir() / "fonts.json"
        if _asset_fonts_index is None and path.exists():
            try:
                _asset_fonts_index = {_normalize_font_token(f["name"]): f
                                      for f in json.loads(path.read_text(encoding="utf-8")).get("fonts", [])
                                      if f.get("name") and f.get("file")}
                _asset_fonts_index_checked = path.stat().st_mtime
            except Exception:
                _asset_fonts_index = None
        stale = now - _asset_fonts_index_checked > _ASSET_FONTS_INDEX_MAX_AGE
        if _asset_fonts_index is None or stale or refresh:
            try:
                import requests
                resp = requests.get(_ASSET_FONTS_BASE_URL + "fonts.json", timeout=10)
                resp.raise_for_status()
                fonts = resp.json().get("fonts", [])
                index = {_normalize_font_token(f["name"]): f for f in fonts if f.get("name") and f.get("file")}
                if index:
                    path.write_text(resp.text, encoding="utf-8")
                    _asset_fonts_index = index
                _asset_fonts_index_checked = now
            except Exception as e:
                logger.debug("[FONT] Couldn't fetch simposter-assets fonts.json: %s", e)
                # Retry in 10 minutes rather than on every render.
                _asset_fonts_index_checked = now - _ASSET_FONTS_INDEX_MAX_AGE + 600
        return _asset_fonts_index or {}


def _asset_font_entry(font_family: str, boldish: bool = False) -> Optional[dict]:
    entries = _asset_fonts_entries()
    token = _normalize_font_token(font_family)
    entry = entries.get(token)
    # A bare family name ("Oswald") with bold asked for uses the family's Bold.
    if entry and boldish and entry.get("style") in (None, "Regular") and _normalize_font_token(entry.get("family", "").replace(" ", "")) == token:
        entry = entries.get(token + "bold") or entry
    return entry


def _ensure_asset_font_file(filename: str) -> Optional[Path]:
    path = _asset_fonts_dir() / filename
    if path.exists():
        return path
    if ("assets", filename) in _FAILED_FONT_FETCHES or "/" in filename or "\\" in filename:
        return None
    try:
        import requests
        resp = requests.get(_ASSET_FONTS_BASE_URL + filename, timeout=30)
        resp.raise_for_status()
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(resp.content)
        tmp.replace(path)
        logger.info("[FONT] Downloaded '%s' from simposter-assets", filename)
        return path
    except Exception as e:
        logger.debug("[FONT] Failed to download '%s' from simposter-assets: %s", filename, e)
        _FAILED_FONT_FETCHES.add(("assets", filename))
        return None


def _load_simposter_asset_font(font_family: str, font_size: int, boldish: bool = False):
    """A font from Simposter's own set (fonts.json), downloaded on first use,
    with the named weight applied for variable fonts. None if it isn't there."""
    entry = _asset_font_entry(font_family, boldish)
    if not entry:
        return None
    path = _ensure_asset_font_file(entry["file"])
    if not path:
        return None
    try:
        font = ImageFont.truetype(str(path), font_size)
        if entry.get("style"):
            try:
                font.set_variation_by_name(entry["style"])
            except Exception as e:
                logger.debug("[FONT] '%s' has no named weight '%s': %s", entry["file"], entry["style"], e)
        return font
    except Exception as e:
        logger.debug("[FONT] Failed to load %s: %s", path, e)
        return None


def asset_font_names() -> List[str]:
    """Every font name in Simposter's own set (for the font list)."""
    return [e["name"] for e in _asset_fonts_entries().values()]


def asset_font_path(font_family: str) -> Optional[Path]:
    """The downloaded file for a font in Simposter's own set (Overlay Manager preview)."""
    entry = _asset_font_entry(font_family)
    return _ensure_asset_font_file(entry["file"]) if entry else None


def prefetch_all_asset_fonts() -> List[str]:
    """Download every file in Simposter's own font set (when the Simposter
    defaults are imported). Returns the files downloaded now."""
    fetched = []
    files = dict.fromkeys(e["file"] for e in _asset_fonts_entries(refresh=True).values())
    for filename in files:
        if (_asset_fonts_dir() / filename).exists():
            continue
        if _ensure_asset_font_file(filename):
            fetched.append(filename)
    if fetched:
        logger.info("[FONT] Downloaded %d font file(s) from simposter-assets", len(fetched))
    return fetched


def _load_downloadable_font(font_family: str, font_size: int, boldish: bool):
    """Simposter's own font set first, then Kometa's repos."""
    return (_load_simposter_asset_font(font_family, font_size, boldish)
            or _load_remote_kometa_font(font_family, font_size, boldish))


def _have_font_file(name: str) -> bool:
    """A font file with exactly this name (any extension) is already on disk."""
    low = (name or "").strip().lower()
    dirs = [Path(settings.CONFIG_DIR) / "fonts", Path(__file__).resolve().parent.parent.parent / "config" / "fonts",
            _kometa_fonts_cache_dir()]
    for d in dirs:
        try:
            if d.is_dir() and any(f.stem.lower() == low and f.suffix.lower() in (".ttf", ".otf", ".ttc") for f in d.iterdir()):
                return True
        except OSError:
            continue
    return False


def prefetch_fonts(names) -> List[str]:
    """Download the Kometa/open fonts in `names` that aren't on disk yet (others
    are ignored). Arial-like names fetch their open look-alike. Returns the
    names that were fetched."""
    fetched = []
    wanted = []
    for name in names or []:
        name = str(name or "").strip()
        if not name:
            continue
        substitute = _OPEN_SUBSTITUTES.get(_normalize_font_token(name))
        wanted.extend(substitute if substitute else (name,))
    for name in dict.fromkeys(wanted):
        if _have_font_file(name):
            continue
        entry = _asset_font_entry(name)
        if entry:
            if not (_asset_fonts_dir() / entry["file"]).exists() and _ensure_asset_font_file(entry["file"]):
                fetched.append(name)
            continue
        if _load_remote_kometa_font(name, 12, False) is not None:
            fetched.append(name)
    if fetched:
        logger.info("[FONT] Downloaded %d font(s): %s", len(fetched), ", ".join(fetched))
    return fetched


_FONT_LIST_CACHE: Dict[str, Tuple[float, List[Path]]] = {}
_FONT_LIST_TTL = 60.0


def _font_files(base_dir: Path) -> List[Path]:
    """The font files under a folder, listed at most once a minute (v2.2.0: every
    text layer walked the font folders about 8 times while fitting its size)."""
    key = str(base_dir)
    now = time.monotonic()
    hit = _FONT_LIST_CACHE.get(key)
    if hit and now - hit[0] < _FONT_LIST_TTL:
        return hit[1]
    files = [f for f in base_dir.rglob('*') if f.suffix.lower() in ('.ttf', '.otf', '.ttc')]
    _FONT_LIST_CACHE[key] = (now, files)
    return files


_FONT_TOP_CACHE: Dict[str, Tuple[float, set]] = {}


def _font_top_names(base_dir: Path) -> Optional[set]:
    """File names directly in a font folder (cached like _font_files), or None where
    file names aren't case-sensitive (Windows, macOS), so a real check is made."""
    import sys
    if os.name == "nt" or sys.platform == "darwin":
        return None
    key = str(base_dir)
    now = time.monotonic()
    hit = _FONT_TOP_CACHE.get(key)
    if hit and now - hit[0] < _FONT_LIST_TTL:
        return hit[1]
    try:
        names = {f.name for f in base_dir.iterdir()}
    except OSError:
        return None
    _FONT_TOP_CACHE[key] = (now, names)
    return names


def _load_font(font_family: str, font_size: int, font_weight: str = "700"):
    """
    Load a font by name. Searches in this order:
    1. /config/fonts (mounted volume for custom fonts)
    2. repo config/fonts (bundled fonts — Docker seeds this from system font
       packages at build time; see Dockerfile)
    3. Kometa Creator default fonts — fetched from Kometa-Team/Defaults-Image-
       Creation (MIT licensed) and cached to disk on first use rather than
       vendored in this repo, so upstream additions/updates there don't need a
       manual re-fetch pass. See _load_remote_kometa_font() below.
    4. System font directories

    Supports exact matches, partial matches, and weight-specific variants.
    Users can upload custom .ttf or .otf files to /config/fonts/
    """
    font_extensions = ['.ttf', '.otf', '.TTF', '.OTF', '.ttc', '.TTC']
    boldish = (font_weight or "").lower() in ("bold", "700", "800", "900")

    def scan_directory(base_dir: Path):
        """Scan directory for matching fonts with fuzzy matching."""
        if not base_dir.exists():
            return None
        top_names = _font_top_names(base_dir)

        def _there(fp: Path) -> bool:
            # The cached listing on case-sensitive systems; a real check elsewhere.
            return (fp.name in top_names) if top_names is not None else fp.exists()

        # Try exact match first
        for ext in font_extensions:
            font_path = base_dir / f"{font_family}{ext}"
            if _there(font_path):
                try:
                    logger.debug("[FONT] Loaded '%s' from %s", font_family, font_path)
                    return ImageFont.truetype(str(font_path), font_size)
                except Exception as e:
                    logger.debug("[FONT] Failed to load %s: %s", font_path, e)

            # Try with weight suffix if bold requested
            if boldish:
                for suffix in ['-Bold', '-bold', 'Bold', 'bold', '-B', 'B', '-Heavy', 'Heavy']:
                    font_path = base_dir / f"{font_family}{suffix}{ext}"
                    if _there(font_path):
                        try:
                            logger.debug("[FONT] Loaded '%s' (bold) from %s", font_family, font_path)
                            return ImageFont.truetype(str(font_path), font_size)
                        except Exception as e:
                            logger.debug("[FONT] Failed to load %s: %s", font_path, e)

        # Try recursive search with fuzzy matching
        try:
            font_lower = font_family.lower().replace(' ', '').replace('-', '')
            matched_fonts = []

            # First pass: collect all matching fonts with metadata
            for font_file in _font_files(base_dir):
                if font_file.suffix.lower() not in ['.ttf', '.otf', '.ttc']:
                    continue

                file_lower = font_file.stem.lower().replace(' ', '').replace('-', '')

                # Match if font_family is in filename
                if font_lower in file_lower or file_lower in font_lower:
                    has_bold = any(w in file_lower for w in ['bold', 'heavy', 'black', 'bd'])
                    has_italic = 'italic' in file_lower or 'oblique' in file_lower
                    has_light = 'light' in file_lower or 'thin' in file_lower

                    # Skip italics unless specifically requested
                    if has_italic and 'italic' not in font_family.lower():
                        continue

                    matched_fonts.append({
                        'path': font_file,
                        'has_bold': has_bold,
                        'has_light': has_light,
                        'has_italic': has_italic,
                        'is_exact_weight': (boldish and has_bold) or (not boldish and not has_bold and not has_light)
                    })

            # Sort by preference: exact weight match first
            matched_fonts.sort(key=lambda x: (
                not x['is_exact_weight'],  # Exact weight match first
                x['has_italic'],  # Non-italic preferred
                x['has_light']  # Non-light preferred
            ))

            # Try loading fonts in priority order
            for font_info in matched_fonts:
                try:
                    font_obj = ImageFont.truetype(str(font_info['path']), font_size)
                    match_type = "exact weight" if font_info['is_exact_weight'] else "fallback weight"
                    logger.debug("[FONT] Loaded '%s' via fuzzy match (%s) from %s", font_family, match_type, font_info['path'])
                    return font_obj
                except Exception as e:
                    logger.debug("[FONT] Failed to load %s: %s", font_info['path'], e)

        except Exception as e:
            logger.debug("[FONT] Error scanning directory %s: %s", base_dir, e)

        return None

    # 1) Check /config/fonts (user custom fonts directory)
    volume_fonts_dir = Path(settings.CONFIG_DIR) / "fonts"
    # Create directory if it doesn't exist
    try:
        volume_fonts_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    font_obj = scan_directory(volume_fonts_dir)
    if font_obj:
        return font_obj

    # 2) Check repo config/fonts (bundled fonts)
    repo_fonts_dir = Path(__file__).resolve().parent.parent.parent / "config" / "fonts"
    font_obj = scan_directory(repo_fonts_dir)
    if font_obj:
        return font_obj

    # 3) Simposter's own font set, then Kometa's (fetched + cached on first use)
    font_obj = _load_downloadable_font(font_family, font_size, boldish)
    if font_obj:
        return font_obj

    # 4) System font directories (Windows/Linux/macOS)
    system_font_dirs = [
        Path('/usr/share/fonts'),  # Linux
        Path('/System/Library/Fonts'),  # macOS system
        Path('/Library/Fonts'),  # macOS shared
        Path('C:/Windows/Fonts'),  # Windows
        Path(os.path.expanduser('~/Library/Fonts')),  # macOS user
        Path(os.path.expanduser('~/.fonts')),  # Linux user
    ]

    for sys_dir in system_font_dirs:
        if sys_dir.exists():
            font_obj = scan_directory(sys_dir)
            if font_obj:
                return font_obj

    # 4b) Open look-alike for a font that isn't free to ship (Arial -> Arimo)
    substitute = _OPEN_SUBSTITUTES.get(_normalize_font_token(font_family))
    if substitute:
        font_obj = _load_downloadable_font(substitute[1] if boldish else substitute[0], font_size, boldish)
        if font_obj:
            logger.debug("[FONT] Using %s in place of '%s'", substitute[1] if boldish else substitute[0], font_family)
            return font_obj

    # 4) Common font name aliases as fallback
    # Map font families to their actual file names on different systems
    system_font_map = {
        'Arial': {
            'regular': ['arial.ttf', 'Arial.ttf'],
            'bold': ['arialbd.ttf', 'Arial Bold.ttf', 'Arial-Bold.ttf']
        },
        'Helvetica': {
            'regular': ['Helvetica.ttf', 'HelveticaNeue.ttc', 'Helvetica Neue.ttf', 'arial.ttf'],  # Fallback to Arial
            'bold': ['Helvetica-Bold.ttf', 'HelveticaNeue-Bold.ttc', 'Helvetica Neue Bold.ttf', 'arialbd.ttf']
        },
        'Times New Roman': {
            'regular': ['times.ttf', 'Times New Roman.ttf'],
            'bold': ['timesbd.ttf', 'Times New Roman Bold.ttf']
        },
        'Georgia': {
            'regular': ['georgia.ttf', 'Georgia.ttf'],
            'bold': ['georgiab.ttf', 'Georgia Bold.ttf']
        },
        'Verdana': {
            'regular': ['verdana.ttf', 'Verdana.ttf'],
            'bold': ['verdanab.ttf', 'Verdana Bold.ttf']
        },
        'Courier New': {
            'regular': ['cour.ttf', 'Courier New.ttf'],
            'bold': ['courbd.ttf', 'Courier New Bold.ttf']
        },
        'Impact': {
            'regular': ['impact.ttf', 'Impact.ttf'],
            'bold': ['impact.ttf', 'Impact.ttf']  # Impact doesn't have bold
        },
        'Trebuchet MS': {
            'regular': ['trebuc.ttf', 'Trebuchet MS.ttf'],
            'bold': ['trebucbd.ttf', 'Trebuchet MS Bold.ttf']
        },
        'Comic Sans MS': {
            'regular': ['comic.ttf', 'Comic Sans MS.ttf'],
            'bold': ['comicbd.ttf', 'Comic Sans MS Bold.ttf']
        },
        'DejaVu Sans': {
            'regular': ['DejaVuSans.ttf'],
            'bold': ['DejaVuSans-Bold.ttf']
        },
        'Liberation Sans': {
            'regular': ['LiberationSans-Regular.ttf'],
            'bold': ['LiberationSans-Bold.ttf']
        },
        'Roboto': {
            'regular': ['Roboto-Regular.ttf'],
            'bold': ['Roboto-Bold.ttf']
        },
    }

    # Build candidate list based on weight
    candidates = []
    if font_family in system_font_map:
        weight_key = 'bold' if boldish else 'regular'
        # Try requested weight first
        candidates.extend(system_font_map[font_family].get(weight_key, []))
        # Then try opposite weight as fallback
        fallback_key = 'regular' if boldish else 'bold'
        candidates.extend(system_font_map[font_family].get(fallback_key, []))

    # Add generic fallbacks (weight-aware)
    if boldish:
        candidates.extend([
            'DejaVuSans-Bold.ttf',
            'LiberationSans-Bold.ttf',
            'FreeSansBold.ttf',
            'arialbd.ttf',  # Windows Arial Bold
            'Arial-Bold.ttf',
        ])
    else:
        candidates.extend([
            'DejaVuSans.ttf',
            'LiberationSans-Regular.ttf',
            'FreeSans.ttf',
            'arial.ttf',  # Windows Arial
            'Arial.ttf',
        ])

    for font_name in candidates:
        try:
            font_obj = ImageFont.truetype(font_name, font_size)
            logger.debug("[FONT] Loaded system font: %s (%s)", font_name, 'bold' if boldish else 'regular')
            return font_obj
        except Exception:
            continue

    logger.warning("[FONT] Could not load '%s' (%s) — using Pillow default. Upload .ttf/.otf files to %s to fix.", font_family, 'bold' if boldish else 'regular', volume_fonts_dir)
    return ImageFont.load_default()


# "Season 2", "Series 2", "Staffel 2"...: a number, not a name.
_PLAIN_SEASON = re.compile(r"(season|series|saison|staffel|temporada|stagione|seizoen|sezon|сезон)\s*\d+|specials", re.I)


def season_name_text(options: Dict[str, Any]) -> str:
    """The {season name} text (v2.2.0-beta.13): the name the server has for the
    season, else TMDb's (Plex and Jellyfin often only say "Season 1"), else the
    {season} text."""
    plain = str(options.get("season_text") or "")
    name = str(options.get("season_name") or "").strip()
    if name and not _PLAIN_SEASON.fullmatch(name):
        return name
    show, number = options.get("season_show_tmdb_id"), str(options.get("season_number") or "")
    if show and number.isdigit():
        from ..tmdb_client import get_tv_seasons
        try:
            name = next((str(s["name"] or "").strip() for s in get_tv_seasons(int(show)) if s["index"] == int(number)), "")
            if name and not _PLAIN_SEASON.fullmatch(name):
                return name
        except Exception as e:
            logger.debug("[TEXT] TMDb season names of %s: %s", show, e)
    return plain


def _render_text_overlay(
    canvas: Image.Image,
    text: str,
    options: Dict[str, Any]
) -> Image.Image:
    """
    Render custom text overlay on the canvas.
    Supports font customization, positioning, shadows, and outlines.
    """
    if not text or not text.strip():
        return canvas

    W, H = canvas.size

    # Extract text options
    font_family = str(options.get("font_family", "Arial"))
    font_size = int(options.get("font_size", 120))
    font_weight = str(options.get("font_weight", "700"))
    text_color = _hex_to_rgb(options.get("text_color", "#ffffff"))
    text_align = str(options.get("text_align", "center"))
    text_transform = str(options.get("text_transform", "uppercase"))
    letter_spacing = int(options.get("letter_spacing", 2))
    line_height = float(options.get("line_height", 1.2))
    position_y = float(options.get("position_y", 0.75))

    # Shadow options
    shadow_enabled = bool(options.get("shadow_enabled", False))  # Default: disabled
    shadow_blur = int(options.get("shadow_blur", 10))
    shadow_offset_x = int(options.get("shadow_offset_x", 0))
    shadow_offset_y = int(options.get("shadow_offset_y", 4))
    shadow_color = _hex_to_rgb(options.get("shadow_color", "#000000"))
    shadow_opacity = float(options.get("shadow_opacity", 0.8))

    # Stroke options
    stroke_enabled = bool(options.get("stroke_enabled", False))
    stroke_width = int(options.get("stroke_width", 4))
    stroke_color = _hex_to_rgb(options.get("stroke_color", "#000000"))

    # Text box — font_size auto-shrinks (down to a floor) until the wrapped text block
    # fits inside the text's own box (text_box_*), separate from the logo's box
    # (uniform_logo_*). Uniform Logo presets always carry text_box_* (the editors write
    # them, and the 'text_box_always' migration added them to older presets), so the box
    # is always on there. Options with neither text_box_* nor text_bbox_enabled (Kometa
    # presets, or an old export imported later) keep the old full-width layout at
    # position_y; an old export with text_bbox_enabled falls back to the logo box.
    bbox_enabled = bool(options.get("text_bbox_enabled", False)) or any(
        options.get(f"text_box_{n}") is not None
        for n in ("max_w", "max_h", "offset_x", "offset_y", "h_align", "v_align")
    )
    bbox_min_font_size = int(options.get("text_bbox_min_font_size", 20))
    def _box_opt(name: str, default):
        val = options.get(f"text_box_{name}")
        if val is not None:
            return val
        return options.get(f"uniform_logo_{name}", default)

    # Replace template variables
    movie_title = str(options.get("movie_title", ""))
    movie_year = str(options.get("movie_year", ""))
    season_text = str(options.get("season_text", ""))
    season_number = str(options.get("season_number", ""))

    text = text.replace("{title}", movie_title)
    text = text.replace("{year}", movie_year)
    text = text.replace("{season}", season_text)
    text = text.replace("{season number}", season_number)
    if "{season name}" in text or "{season_name}" in text:
        season_name = season_name_text(options)
        text = text.replace("{season name}", season_name).replace("{season_name}", season_name)
    # Title cards (v1.9.86): the episode's values. Only text that names them changes.
    if "{episode" in text:
        ep_title = str(options.get("episode_title", ""))
        ep_number = str(options.get("episode_number", ""))
        ep_code = str(options.get("episode_code", ""))
        text = text.replace("{episode title}", ep_title).replace("{episode_title}", ep_title)
        text = text.replace("{episode code}", ep_code).replace("{episode_code}", ep_code)
        text = text.replace("{episode}", ep_number)

    # Apply text transform
    if text_transform == "uppercase":
        text = text.upper()
    elif text_transform == "lowercase":
        text = text.lower()
    elif text_transform == "capitalize":
        text = text.title()

    logger.debug("[TEXT] Rendering '%s' font=%s size=%d bbox=%s", text[:40], font_family, font_size, bbox_enabled)

    # Create a drawing context for text measurement (needs proper size for accurate bbox)
    temp_img = Image.new("RGBA", (W, H))
    temp_draw = ImageDraw.Draw(temp_img)

    # Wrap width and anchor point: the full canvas (minus fixed margins) centered
    # at position_y by default, or the uniformlogo bounding box (size + position)
    # when bbox mode is on.
    margin_left = 100
    margin_right = 100
    if bbox_enabled:
        max_text_width = int(_box_opt("max_w", 600))
        box_h = int(_box_opt("max_h", 240))
        box_cx = W * float(_box_opt("offset_x", 0.5))
        box_cy = H * float(_box_opt("offset_y", 0.78))
    else:
        max_text_width = W - margin_left - margin_right
        box_cx = W / 2
        box_cy = H * position_y

    # Keep the wrap width inside the canvas. A box that already fits is untouched
    # (same pixels as before). One that runs past an edge -- e.g. text using the
    # logo's box on the Thumb canvas, where the Thumb Art editor's Logo Size (150%
    # by default) made a 1523 px box 2284 px wide on a 2000 px canvas -- wrapped
    # its lines to that width, so they ran off both sides.
    room = 2 * min(box_cx, W - box_cx)
    if max_text_width > room:
        max_text_width = max(50, int(room - 2 * max(20, W * 0.03)))

    def layout_at_size(size: int):
        """Load the font at `size`, wrap `text` to max_text_width, and measure the
        resulting block. Returns (font, wrapped_lines, line_widths, line_heights,
        total_height, max_line_width)."""
        f = _load_font(font_family, size, font_weight)

        def apply_letter_spacing(text_line: str) -> str:
            if letter_spacing > 0:
                return ''.join(c + ' ' * letter_spacing for c in text_line).rstrip()
            return text_line

        def measure_text_width(text_line: str) -> int:
            spaced = apply_letter_spacing(text_line)
            bbox = temp_draw.textbbox((0, 0), spaced, font=f)
            return bbox[2] - bbox[0]

        def wrap_line(line: str, max_width: int) -> list[str]:
            """Wrap a line into multiple lines if it exceeds max_width"""
            if not line:
                return ['']
            if measure_text_width(line) <= max_width:
                return [line]

            words = line.split(' ')
            lines_out = []
            current_line = ''

            for word in words:
                test_line = current_line + (' ' if current_line else '') + word
                if measure_text_width(test_line) <= max_width:
                    current_line = test_line
                else:
                    if current_line:
                        lines_out.append(current_line)
                        current_line = word
                    else:
                        if measure_text_width(word) > max_width:
                            for char in word:
                                test_line = current_line + char
                                if measure_text_width(test_line) <= max_width:
                                    current_line = test_line
                                else:
                                    if current_line:
                                        lines_out.append(current_line)
                                    current_line = char
                        else:
                            current_line = word

            if current_line:
                lines_out.append(current_line)
            return lines_out if lines_out else ['']

        lines_split = text.split('\n')
        w_lines: list[str] = []
        for ln in lines_split:
            w_lines.extend(wrap_line(ln, max_text_width))

        l_heights = []
        l_widths = []
        l_top_offsets = []
        for ln in w_lines:
            spaced_line = apply_letter_spacing(ln)
            bbox = temp_draw.textbbox((0, 0), spaced_line, font=f)
            l_widths.append(bbox[2] - bbox[0])
            l_heights.append(bbox[3] - bbox[1])
            # PIL's default text anchor draws relative to the font's ascender line, not the
            # tight glyph bbox — bbox[1] is the gap between them (varies with content: ~18px
            # for all-caps text, ~38px for lowercase with descenders at 100px Arial Bold).
            # Drawing at the raw y-position without subtracting this pushes every line's
            # actual pixels down by that amount, which barely shows when text is centered
            # (slack on both sides absorbs it) but overflows the box when flush top/bottom-
            # aligned (see uniform_logo_v_align below) — must be subtracted at draw time.
            l_top_offsets.append(bbox[1])

        t_height = sum(l_heights) + int(size * (line_height - 1) * (len(w_lines) - 1))
        m_width = max(l_widths) if l_widths else 0
        return f, w_lines, l_widths, l_heights, l_top_offsets, t_height, m_width, apply_letter_spacing

    if bbox_enabled:
        lo, hi = bbox_min_font_size, font_size
        best_size = bbox_min_font_size
        best_layout = None
        while lo <= hi:
            mid = (lo + hi) // 2
            candidate = layout_at_size(mid)
            _, _, _, _, _, cand_height, cand_width, _ = candidate
            if cand_height <= box_h and cand_width <= max_text_width:
                best_size = mid
                best_layout = candidate
                lo = mid + 1  # fits — try a larger size
            else:
                hi = mid - 1  # too big — try smaller
        font_size = best_size
        if best_layout is None:
            # Nothing fit even at the floor size — render at the floor anyway
            # (best effort) rather than showing no text at all.
            best_layout = layout_at_size(bbox_min_font_size)
        font, wrapped_lines, line_widths, line_heights, line_top_offsets, total_height, max_width, apply_letter_spacing = best_layout
        logger.debug("[TEXT] Bounding box shrunk font to size=%d (box=%dx%d)", font_size, max_text_width, box_h)
    else:
        font, wrapped_lines, line_widths, line_heights, line_top_offsets, total_height, max_width, apply_letter_spacing = layout_at_size(font_size)

    # In bbox mode, uniform_logo_h_align/uniform_logo_v_align position the text block
    # (using its actual measured size, which is often smaller than the box once the
    # binary search above picks a font size) within the box — the same two controls
    # that already position the logo within this box (uniformlogo.py). Previously these
    # were read only by the logo renderer; text always centered on the box regardless
    # of what the Horizontal/Vertical Align buttons were set to. text_align then
    # justifies individual lines within that block's own width, same as it always has.
    anchor_cx, anchor_cy, anchor_width = box_cx, box_cy, max_text_width
    if bbox_enabled:
        h_align = str(_box_opt("h_align", "center"))
        v_align = str(_box_opt("v_align", "center"))
        box_top = box_cy - box_h / 2
        box_bottom = box_cy + box_h / 2
        box_left_edge = box_cx - max_text_width / 2
        box_right_edge = box_cx + max_text_width / 2

        if v_align == "top":
            anchor_cy = box_top + total_height / 2
        elif v_align == "bottom":
            anchor_cy = box_bottom - total_height / 2

        if h_align == "left":
            anchor_cx = box_left_edge + max_width / 2
            anchor_width = max_width
        elif h_align == "right":
            anchor_cx = box_right_edge - max_width / 2
            anchor_width = max_width
        # h_align == "center" (default) leaves anchor_cx/anchor_width at the box's own
        # center/full width — text_align continues to justify lines across the whole
        # box exactly as before this feature existed, not just the block's own width.

    # Calculate Y position — centered on the block's anchor (which is the box center
    # unless bbox mode + a non-center vertical align shifted it, see above).
    y_pos = int(anchor_cy - total_height / 2)
    # Keep the block on the canvas: text placed low (e.g. a box near the bottom)
    # that wraps to more lines grew past the bottom edge and was cut off. Text
    # that already fits is untouched.
    _edge = int(max(20, H * 0.03))
    if y_pos + total_height > H - _edge:
        y_pos = int(H - _edge - total_height)
    if y_pos < _edge and total_height <= H - 2 * _edge:
        y_pos = _edge

    # Create layer for text with extra space for shadow/stroke
    padding = max(shadow_blur + abs(shadow_offset_x) + abs(shadow_offset_y), stroke_width) + 50
    text_layer = Image.new("RGBA", (W + padding * 2, H + padding * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)

    # Left/right alignment anchors to the block's edges — anchor_cx/anchor_width hold
    # the box's full width and center by default, or the measured block's own
    # (possibly narrower) width and its aligned position when bbox mode shifted it.
    box_left = anchor_cx - anchor_width / 2
    box_right = anchor_cx + anchor_width / 2

    # Draw each line
    current_y = y_pos + padding
    for i, line in enumerate(wrapped_lines):
        # Add letter spacing
        spaced_line = apply_letter_spacing(line)

        # Calculate X position based on alignment
        line_width = line_widths[i]
        if text_align == "center":
            x_pos = int(anchor_cx - line_width / 2) + padding
        elif text_align == "right":
            x_pos = int(box_right - line_width) + padding
        else:  # left
            x_pos = int(box_left) + padding

        # Draw at the actual glyph top, not the font's ascender line (see l_top_offsets
        # above) — without this, drawn pixels land below the position used for all the
        # box-fit/alignment math, most visibly overflowing the box when flush top/bottom-
        # aligned.
        draw_y = current_y - line_top_offsets[i]

        # Draw shadow if enabled
        if shadow_enabled and shadow_blur > 0:
            # Create shadow layer
            shadow_layer = Image.new("RGBA", text_layer.size, (0, 0, 0, 0))
            shadow_draw = ImageDraw.Draw(shadow_layer)

            shadow_x = x_pos + shadow_offset_x
            shadow_y = draw_y + shadow_offset_y

            # Draw shadow with stroke if stroke is enabled
            if stroke_enabled:
                shadow_draw.text(
                    (shadow_x, shadow_y),
                    spaced_line,
                    font=font,
                    fill=(*shadow_color, int(255 * shadow_opacity)),
                    stroke_width=stroke_width,
                    stroke_fill=(*shadow_color, int(255 * shadow_opacity))
                )
            else:
                shadow_draw.text(
                    (shadow_x, shadow_y),
                    spaced_line,
                    font=font,
                    fill=(*shadow_color, int(255 * shadow_opacity))
                )

            # Blur shadow
            shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))
            text_layer = Image.alpha_composite(text_layer, shadow_layer)
            # alpha_composite returns a new image, so `draw` still points at the old
            # layer and the text below never shows (only its shadow). Kept as is for
            # existing templates (their pixels must not change); title cards opt in
            # to the fix through for_template (v1.9.86).
            if options.get("text_shadow_keeps_fill"):
                draw = ImageDraw.Draw(text_layer)

        # Draw text with stroke/outline if enabled
        if stroke_enabled:
            draw.text(
                (x_pos, draw_y),
                spaced_line,
                font=font,
                fill=(*text_color, 255),
                stroke_width=stroke_width,
                stroke_fill=(*stroke_color, 255)
            )
        else:
            draw.text(
                (x_pos, draw_y),
                spaced_line,
                font=font,
                fill=(*text_color, 255)
            )

        # Move to next line
        current_y += line_heights[i] + int(font_size * (line_height - 1))

    # Crop text layer back to canvas size
    text_layer = text_layer.crop((padding, padding, W + padding, H + padding))

    # Composite text onto canvas
    canvas = canvas.convert("RGBA")
    canvas = Image.alpha_composite(canvas, text_layer)
    return canvas


# Second text box (v1.9.169): title cards can draw a second, separately styled
# block of text (e.g. the episode name big and the episode code small). Its
# settings are the text2_* options; a style value it doesn't set is taken from
# the first box, and the box itself has its own defaults. Off unless
# text2_enabled, so presets without it draw exactly as before.
TEXT2_DEFAULTS: Dict[str, Any] = {
    "custom_text": "{episode_code}",
    "font_size": 48,
    "box_max_w": 1500,
    "box_max_h": 100,
    "box_offset_x": 0.5,
    "box_offset_y": 0.70,
    "box_h_align": "center",
    "box_v_align": "center",
}
# Style keys the second box can set; any it leaves unset follow the first box.
TEXT2_STYLE_KEYS = (
    "custom_text", "font_family", "font_size", "font_weight", "text_color",
    "text_align", "text_transform", "letter_spacing", "line_height",
)
TEXT2_BOX_KEYS = ("max_w", "max_h", "offset_x", "offset_y", "h_align", "v_align")


def second_text_options(options: Dict[str, Any] | None) -> Optional[Dict[str, Any]]:
    """The options the second text box draws with, or None when it's off.

    It needs the preset's custom text on too (it's part of the Text settings),
    and shares the first box's shadow and outline."""
    o = options or {}
    if not o.get("text2_enabled") or not o.get("text_overlay_enabled"):
        return None
    out = dict(o)
    for key in TEXT2_STYLE_KEYS:
        val = o.get(f"text2_{key}")
        if val is not None and val != "":
            out[key] = val
        elif key in TEXT2_DEFAULTS:
            out[key] = TEXT2_DEFAULTS[key]
    for name in TEXT2_BOX_KEYS:
        val = o.get(f"text2_box_{name}")
        out[f"text_box_{name}"] = val if val is not None and val != "" else TEXT2_DEFAULTS[f"box_{name}"]
    out["text_bbox_enabled"] = True
    # Small text (an episode code) can be smaller than the first box's floor.
    out["text_bbox_min_font_size"] = min(int(o.get("text_bbox_min_font_size", 20)), 12)
    if not str(out.get("custom_text") or "").strip():
        return None
    return out


def render_custom_texts(canvas: Image.Image, options: Dict[str, Any]) -> Image.Image:
    """The preset's custom text, then its second text box if that's on."""
    if bool(options.get("text_overlay_enabled", False)):
        custom_text = str(options.get("custom_text", ""))
        if custom_text:
            canvas = _render_text_overlay(canvas, custom_text, options)
    second = second_text_options(options)
    if second is not None:
        canvas = _render_text_overlay(canvas, str(second["custom_text"]), second)
    return canvas


# ============================================================
# Base poster (used by universal + uniformlogo)
# ============================================================

def place_like_poster(img: Image.Image, options: Dict[str, Any] | None) -> Image.Image:
    """v2.1.0-beta.7: img (the size of the raw background art, e.g. its subject
    mask) placed on the canvas exactly as build_base_poster() places the art
    (zoom, shifts, canvas mode), with nothing outside it. Same mode as img."""
    options = options or {}
    from .canvas import resolve_canvas_size
    canvas_w, canvas_h = resolve_canvas_size(options)
    zoom = max(float(options.get("poster_zoom", 1.0)), 0.1)
    shift_y = max(-0.5, min(0.5, float(options.get("poster_shift_y", 0.0))))
    shift_x = max(-0.5, min(0.5, float(options.get("poster_shift_x", 0.0))))
    src = img.convert("RGB")
    out = Image.new("RGB", (canvas_w, canvas_h), (0, 0, 0))
    if options.get("canvas_mode") in ("square", "thumb"):
        placed, paste_y = place_on_short_canvas(src, canvas_w, canvas_h, zoom=zoom, shift_y=shift_y, shift_x=shift_x,
                                                thumb=options.get("canvas_mode") == "thumb")
        out.paste(placed, (0, paste_y))
    else:
        out.paste(_resize_cover(src, canvas_w, canvas_h, zoom=zoom, shift_x=shift_x), (0, int(shift_y * canvas_h)))
    return out.convert(img.mode)


def build_base_poster(
    background: Image.Image,
    options: Dict[str, Any] | None,
) -> Image.Image:
    """
    Base poster builder with matte, fade, vignette, and grain effects.
    Used by:
      - universal template
      - uniformlogo template
    """

    if background is None:
        raise ValueError("Background image is required")

    if options is None:
        options = {}

    # 2:3 canvas by default (TPDB friendly, vertical); options["canvas_mode"] can
    # select a different size (e.g. "square" for Square Art) -- see canvas.py.
    from .canvas import resolve_canvas_size
    canvas_w, canvas_h = resolve_canvas_size(options)

    # ------------- OPTIONS -------------
    poster_zoom = float(options.get("poster_zoom", 1.0))          # 1.0 = normal
    poster_shift_y = float(options.get("poster_shift_y", 0.0))    # -0.5..0.5
    poster_shift_x = float(options.get("poster_shift_x", 0.0))    # -0.5..0.5, manual editor only

    matte_height_ratio = float(options.get("matte_height_ratio", 0.0))  # 0..0.5
    fade_height_ratio = float(options.get("fade_height_ratio", 0.0))    # 0..0.5

    top_matte_height_ratio = float(options.get("top_matte_height_ratio", 0.0))  # 0..0.5
    top_fade_height_ratio = float(options.get("top_fade_height_ratio", 0.0))    # 0..1

    vignette_strength = float(options.get("vignette_strength", 0.0))    # 0..1
    grain_amount = float(options.get("grain_amount", 0.0))              # 0..0.6

    # clamp helpers
    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    poster_zoom = max(poster_zoom, 0.1)
    poster_shift_y = clamp(poster_shift_y, -0.5, 0.5)
    poster_shift_x = clamp(poster_shift_x, -0.5, 0.5)

    matte_height_ratio = clamp(matte_height_ratio, 0.0, 0.5)
    fade_height_ratio = clamp(fade_height_ratio, 0.0, 1.0)

    top_matte_height_ratio = clamp(top_matte_height_ratio, 0.0, 0.5)
    top_fade_height_ratio = clamp(top_fade_height_ratio, 0.0, 1.0)

    vignette_strength = clamp(vignette_strength, 0.0, 1.0)
    grain_amount = clamp(grain_amount, 0.0, 0.6)

    # ------------- BASE POSTER -------------
    base = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 255))

    if options.get("canvas_mode") in ("square", "thumb"):
        # Square Art: shift moves the crop window within the cover-resize's
        # slack, revealing more real source content -- there's genuinely more
        # slack to work with on a square canvas (a 2:3 poster covering a 1:1
        # canvas), and no black-border look is wanted here (Quirk #43/#44).
        poster, paste_y = place_on_short_canvas(background, canvas_w, canvas_h, zoom=poster_zoom, shift_y=poster_shift_y,
                                                shift_x=poster_shift_x, thumb=options.get("canvas_mode") == "thumb")
        from ..poster_looks import apply_look
        base.paste(apply_look(poster, options), (0, paste_y))
    else:
        # Default 2:3 canvas: shift is a raw pixel paste-offset onto the black
        # base canvas, not a crop-window move -- at larger values this can move
        # the poster off-frame and let the black canvas show through as a
        # border, which is the intended, user-relied-on look here (Quirk #53).
        poster = _resize_cover(background, canvas_w, canvas_h, zoom=poster_zoom, shift_x=poster_shift_x)
        shift_px = int(poster_shift_y * canvas_h)
        from ..poster_looks import apply_look
        base.paste(apply_look(poster, options), (0, shift_px))

    # ------------- MATTE + FADE (bottom + top) -------------
    matte_h = int(canvas_h * matte_height_ratio)
    fade_h = int(canvas_h * fade_height_ratio)
    top_matte_h = int(canvas_h * top_matte_height_ratio)
    top_fade_h = int(canvas_h * top_fade_height_ratio)

    if matte_h > 0 or fade_h > 0 or top_matte_h > 0 or top_fade_h > 0:
        # Build a 1-D alpha column using numpy (vectorised), then broadcast to
        # full canvas width via a single C-level resize.  This replaces the
        # O(W × H) pure-Python pixel loop (6 M iterations at 2000×3000) with
        # O(H) numpy ops + a Pillow C resize — ~100–200× faster.
        col = np.zeros(canvas_h, dtype=np.float32)

        if matte_h > 0 or fade_h > 0:
            matte_start = canvas_h - matte_h               # where solid matte begins
            fade_start = max(0, matte_start - fade_h)      # top of fade
            n_fade = matte_start - fade_start
            if n_fade > 0:
                col[fade_start:matte_start] = np.arange(n_fade, dtype=np.float32) / max(fade_h, 1) * 255
            col[matte_start:] = 255.0

        if top_matte_h > 0 or top_fade_h > 0:
            top_matte_end = top_matte_h                              # solid top matte occupies [0, top_matte_end)
            top_fade_end = min(canvas_h, top_matte_end + top_fade_h) # fade occupies [top_matte_end, top_fade_end)
            top_col = np.zeros(canvas_h, dtype=np.float32)
            top_col[:top_matte_end] = 255.0
            n_top_fade = top_fade_end - top_matte_end
            if n_top_fade > 0:
                ramp = np.arange(n_top_fade, dtype=np.float32) / max(top_fade_h, 1) * 255
                top_col[top_matte_end:top_fade_end] = 255.0 - ramp  # mirror of the bottom ramp
            col = np.maximum(col, top_col)

        col_img = Image.fromarray(col.astype(np.uint8).reshape(canvas_h, 1), mode="L")
        matte_mask = col_img.resize((canvas_w, canvas_h), Image.NEAREST)

        black = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 255))
        base = Image.composite(black, base, matte_mask)

    # ------------- VIGNETTE + GRAIN (poster only) -------------
    base_rgb = base.convert("RGB")
    if vignette_strength > 0:
        base_rgb = _add_vignette(base_rgb, vignette_strength)
    base_rgb = _add_grain(base_rgb, grain_amount)

    # --- WASHOUT EFFECT (neutral grey tone overlay) ---
    v12_wash = float(options.get("v12_wash_strength", 0.0))  # Recommended: 0.08–0.15
    if v12_wash > 0:
        # Neutral grey tone for cinematic washout effect
        grey_layer = Image.new("RGB", (canvas_w, canvas_h), (32, 32, 32))
        base_rgb = Image.blend(base_rgb, grey_layer, v12_wash)

    return base_rgb.convert("RGBA")


# ============================================================
# Universal template
# ============================================================

def render_universal(
    background: Image.Image,
    logo: Optional[Image.Image],
    options: Dict[str, Any] | None,
) -> Image.Image:
    """
    Primary "default" template renderer.
    Full creative controls for cinematic posters with matte, fade, vignette, and effects.
    """

    if options is None:
        options = {}

    base = build_base_poster(background, options)
    canvas = base  # RGBA 2000x3000
    W, H = canvas.size

    # ------------- LOGO OPTIONS -------------
    logo_scale = float(options.get("logo_scale", 0.5))         # fraction of canvas width
    logo_offset = float(options.get("logo_offset", 0.75))      # 0..1 top→bottom

    logo_mode = str(options.get("logo_mode", "stock") or "stock")
    logo_hex = str(options.get("logo_hex", "#FFFFFF") or "#FFFFFF")

    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    logo_scale = clamp(logo_scale, 0.1, 1.0)
    logo_offset = clamp(logo_offset, 0.0, 1.0)

    # ------------- LOGO -------------
    if logo is not None:
        logo = logo.convert("RGBA")

        if logo_mode == "match":
            # Color match using poster's average color
            poster_avg = background.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
            color = poster_avg[:3]
            logo = _solid_color_logo(logo, color)

        elif logo_mode == "hex":
            color = _hex_to_rgb(logo_hex)
            logo = _solid_color_logo(logo, color)

        # stock: keep original logo RGBA

        # Resize logo to logo_scale * canvas width
        max_w = int(W * logo_scale)
        if max_w > 0 and logo.width > 0:
            scale = max_w / logo.width
            new_size = (int(logo.width * scale), int(logo.height * scale))
            logo = logo.resize(new_size, Image.LANCZOS)

        # Absolute position: 0..1 top→bottom, based on logo height
        y_logo = int((H - logo.height) * logo_offset)
        x_logo = (W - logo.width) // 2

        canvas.alpha_composite(logo, (x_logo, y_logo))

    # ------------- TEXT OVERLAY -------------
    text_overlay_enabled = bool(options.get("text_overlay_enabled", False))
    if text_overlay_enabled:
        custom_text = str(options.get("custom_text", ""))
        if custom_text:
            canvas = _render_text_overlay(canvas, custom_text, options)

    # ------------- ROUNDED CORNERS + BORDER -------------
    canvas = canvas.convert("RGBA")
    radius = int(min(W, H) * 0.03)

    # Rounded mask
    round_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(round_mask).rounded_rectangle(
        [(0, 0), (W, H)],
        radius=radius,
        fill=255
    )
    canvas.putalpha(round_mask)

    border_enabled = bool(options.get("border_enabled", False))
    if border_enabled:
        border_px = int(options.get("border_px", 0))
        border_color = _hex_to_rgb(options.get("border_color", "#FFFFFF"))

        filled_bg = Image.new("RGBA", (W, H), (*border_color, 255))
        canvas = Image.alpha_composite(filled_bg, canvas)

        if border_px > 0:
            outer = round_mask

            inner = Image.new("L", (W, H), 0)
            ImageDraw.Draw(inner).rounded_rectangle(
                [(border_px, border_px), (W - border_px, H - border_px)],
                radius=max(1, radius - border_px),
                fill=255
            )

            border_mask = ImageChops.subtract(outer, inner)
            border_layer = Image.new("RGBA", (W, H), (*border_color, 255))
            border_layer.putalpha(border_mask)
            canvas = Image.alpha_composite(canvas, border_layer)

    return canvas.convert("RGB")


# ============================================================
# Overlay Rendering
# ============================================================

def _prepare_overlays(
    preset_id: Optional[str],
    template_id: str,
    metadata: Optional[Dict[str, Any]],
    overlay_config_ids: Optional[list],
    log: bool = True,
):
    """Resolve which overlay elements apply to this item. Returns
    (meta, ctx, selected); ctx is None when there are no configs at all.
    Shared by apply_overlay_config() and overlay_summary(), so the refresh
    check and the real render always agree on what an item's overlay has."""
    from .. import database as db
    from ..config import logger

    meta = metadata if metadata is not None else {}

    # Collect all config IDs to apply (deduped, ordered)
    config_ids: list[str] = []
    seen: set[str] = set()

    # 1. From preset's linked overlay_config_id
    if preset_id:
        try:
            preset = db.get_preset(template_id, preset_id)
            if preset:
                linked_id = preset.get("overlay_config_id")
                if linked_id and linked_id not in seen:
                    config_ids.append(linked_id)
                    seen.add(linked_id)
        except Exception as e:
            logger.error(f"[OVERLAY] Failed to load design {preset_id}: {e}")

    # 2. From explicit overlay_config_ids
    if overlay_config_ids:
        for cid in overlay_config_ids:
            if cid and cid not in seen:
                config_ids.append(cid)
                seen.add(cid)

    if not config_ids:
        if log:
            logger.debug("[OVERLAY] No overlay config IDs to apply (preset_id=%s, explicit_ids=%s)", preset_id, overlay_config_ids)
        return meta, None, []

    # Pre-pass: resolve streaming platform and studio if any config needs them
    tmdb_id = meta.get("tmdb_id")
    if tmdb_id:
        needs_streaming = "streaming_platform" not in meta
        needs_studio = "studio" not in meta

        for cid in config_ids:
            if not needs_streaming and not needs_studio:
                break
            try:
                cfg = db.get_overlay_config(cid)
                if not cfg:
                    continue
                element_types = {e.get("type") for e in cfg.get("elements", [])}

                if needs_streaming and "streaming_platform_badge" in element_types:
                    try:
                        from ..tmdb_client import get_watch_providers, normalize_provider_name
                        region = cfg.get("streaming_region") or "US"
                        media_type = meta.get("media_type", "movie")
                        providers = get_watch_providers(int(tmdb_id), media_type, region)
                        if providers:
                            provider = providers[0]
                            slug = normalize_provider_name(provider.get("provider_name", ""))
                            meta["streaming_platform"] = slug
                            # Store TMDb logo URL so "url" mode works without manual URL config
                            logo_path = provider.get("logo_path", "")
                            if logo_path:
                                meta["streaming_platform_logo_url"] = f"https://image.tmdb.org/t/p/w200{logo_path}"
                            logger.debug("[OVERLAY] Resolved streaming platform: %s (region=%s)", slug, region)
                    except Exception as sp_err:
                        logger.debug("[OVERLAY] Streaming platform pre-pass error: %s", sp_err)
                    needs_streaming = False

                if needs_studio and "studio_badge" in element_types:
                    try:
                        from ..tmdb_client import get_studio_name, get_studio_company_id
                        media_type = meta.get("media_type", "movie")
                        slug = get_studio_name(int(tmdb_id), media_type)
                        if slug:
                            meta["studio"] = slug
                            logger.debug("[OVERLAY] Resolved studio: %s", slug)
                        company_id = get_studio_company_id(int(tmdb_id), media_type)
                        if company_id is not None:
                            meta["studio_company_id"] = company_id
                            logger.debug("[OVERLAY] Resolved studio company_id: %s", company_id)
                    except Exception as st_err:
                        logger.debug("[OVERLAY] Studio pre-pass error: %s", st_err)
                    needs_studio = False

            except Exception as cfg_err:
                logger.debug("[OVERLAY] Pre-pass config error for %s: %s", cid, cfg_err)

    if log:
        logger.debug("[OVERLAY] Metadata available for overlays: %s", {k: v for k, v in meta.items() if k != "labels"})

    # Gather every element from every config first, so one selection pass can
    # apply conditions, group/weight and suppress across all of them (Kometa's
    # groups span overlay files). Elements without those keys pass straight
    # through, in their original order.
    all_elements: list = []
    # Whole-overlay conditions, checked once the context is built: [(conditions, elements, name)]
    gated: list = []
    config_names: list = []
    # Which overlay each layer comes from (overlay_summary(drawn=...), v2.2.0-beta.31).
    element_config: dict = {}
    for config_id in config_ids:
        try:
            overlay_config = db.get_overlay_config(config_id)
            if not overlay_config:
                _warn_missing_overlay(preset_id, config_id)
                continue

            elements = overlay_config.get("elements", [])
            config_names.append((overlay_config.get("name") or config_id, len(elements)))
            if not elements:
                continue

            if log:
                logger.debug("[OVERLAY] Overlay '%s': %d layers %s", overlay_config.get("name"), len(elements),
                             [e.get("type", "unknown") for e in elements])
            config_elements = [e for e in elements if isinstance(e, dict)]
            for e in config_elements:
                element_config.setdefault(id(e), config_id)
            all_elements.extend(config_elements)
            if overlay_config.get("conditions"):
                gated.append((overlay_config["conditions"], config_elements, overlay_config.get("name") or config_id))
        except Exception as e:
            logger.error(f"[OVERLAY] Failed to load overlay config {config_id}: {e}")

    from .. import overlay_engine
    # Stand-ins so data the whole-overlay conditions use (ratings, lists, file paths) gets loaded.
    every_element = list(all_elements)
    ctx = overlay_engine.build_context(meta, elements=all_elements + [{"conditions": conds} for conds, _, _ in gated])
    # Every condition the item is checked against (layers and whole overlays), for overlay_summary(facts=...).
    ctx["_condition_elements"] = every_element + [{"conditions": conds} for conds, _, _ in gated]
    ctx["_element_config"] = element_config
    gated_reasons: dict = {}
    for conds, config_elements, config_name in gated:
        failed = next((c for c in conds if isinstance(c, dict) and not overlay_engine.check_condition(c, ctx)), None)
        if failed is not None:
            skip = {id(e) for e in config_elements}
            all_elements = [e for e in all_elements if id(e) not in skip]
            why = f"the overlay '{config_name}' doesn't apply: " + overlay_engine.describe_failure(failed, ctx)
            for e in config_elements:
                gated_reasons[id(e)] = why
    selected = overlay_engine.select_elements(all_elements, ctx)
    # For the title page's "What your overlays see" (overlay_data.py).
    ctx["_layers"] = {"every": every_element, "eligible": all_elements, "gated": gated_reasons}
    if log:
        _log_overlay_summary(meta, ctx, config_names, every_element, all_elements, gated_reasons, selected)

    return meta, ctx, selected


# Missing overlay configs already reported this run (preset, config) -- once is enough.
_missing_overlay_warned: set = set()


def _warn_missing_overlay(preset_id: Optional[str], config_id: str) -> None:
    from ..config import logger
    key = (preset_id or "", config_id)
    if key in _missing_overlay_warned:
        logger.debug("[OVERLAY] Overlay %s not found (design %s)", config_id, preset_id)
        return
    _missing_overlay_warned.add(key)
    where = f"Design '{preset_id}' turns on" if preset_id else "This render turns on"
    logger.warning("[OVERLAY] %s an overlay that no longer exists (%s), so it's skipped. "
                   "Open the design in the editor and save it to remove it. (Shown once.)", where, config_id)


def _item_title(meta: Dict[str, Any]) -> str:
    title = meta.get("movie_title") or meta.get("title")
    year = meta.get("movie_year") or meta.get("year")
    if not title and meta.get("rating_key"):
        try:
            from .. import database as db
            title, year = db.get_title_for_rating_key(str(meta["rating_key"]))
        except Exception:
            title = None
    if not title:
        return f"item {meta.get('rating_key')}" if meta.get("rating_key") else "this poster"
    name = str(title)
    # "Stags (2024)" already carries its year (v2.2.0-beta.32: was "Stags (2024) (2024)").
    if year and not name.rstrip().endswith(f"({year})"):
        name = f"{name} ({year})"
    if meta.get("episode_code"):  # a title card: say which episode
        name = f"{name} {meta['episode_code']}"
    return name


def _log_overlay_summary(meta, ctx, config_names, every_element, eligible, gated_reasons, selected) -> None:
    """One readable block per overlay render: what was applied, the data the
    rules saw, what was drawn and why the rest wasn't."""
    from .. import overlay_engine
    from ..config import logger
    if not config_names:
        return
    overlays = ", ".join(f"'{n}' ({c} layer{'s' if c != 1 else ''})" for n, c in config_names)
    # v2.2.0-beta.32: one INFO line per render, with what was drawn; the data
    # the rules saw and why the rest wasn't drawn are at DEBUG (they were 4 lines
    # per title card, two thirds of a day's log).
    logger.debug("[OVERLAY]   Data: %s", overlay_engine.data_summary(ctx, every_element))

    selected_ids = {id(e) for e in selected}
    explained = dict((id(e), why) for e, why in overlay_engine.explain_selection(eligible, ctx))
    drawn = []
    for e in every_element:
        if id(e) not in selected_ids:
            continue
        label = overlay_engine.element_label(e)
        if e.get("type") in _BADGE_DEFAULTS:
            field = e.get("metadata_field") or _BADGE_DEFAULTS[e["type"]][0]
            value = ctx.get(field) or meta.get(field)
            label += f" = {value}" if value else f" (no {overlay_engine.FIELD_LABELS.get(field, field)} for this item, so it shows nothing)"
        drawn.append(label)
    drew_text = "; ".join(drawn) if drawn else "nothing"

    skipped = [(e, gated_reasons.get(id(e)) or explained.get(id(e)) or "not drawn")
               for e in every_element if id(e) not in selected_ids]
    # One summary line at INFO (the per-layer reasons are at DEBUG): a
    # 25-layer overlay used to add ~10 lines to every poster render.
    kinds = {"rules didn't match": 0, "lost in a badge set": 0, "hidden by another layer": 0}
    for e, why in skipped:
        logger.debug("[OVERLAY]   Skipped %s: %s", overlay_engine.element_label(e), why)
        if "another layer won" in why:
            kinds["lost in a badge set"] += 1
        elif why.startswith("hidden by"):
            kinds["hidden by another layer"] += 1
        else:
            kinds["rules didn't match"] += 1
    if skipped:
        parts = ", ".join(f"{n} {k}" for k, n in kinds.items() if n)
        logger.debug("[OVERLAY]   Not drawn: %d (%s)", len(skipped), parts)
    logger.info("[OVERLAY] %s: drew %d of %d layers (%s) from %s",
                _item_title(meta), len(selected), len(every_element), drew_text, overlays)


def apply_overlay_config(
    canvas: Image.Image,
    preset_id: Optional[str],
    template_id: str,
    metadata: Optional[Dict[str, Any]] = None,
    overlay_config_ids: Optional[list] = None
) -> Image.Image:
    """
    Apply overlay configurations to the canvas.

    Overlay configs come from two sources (both are applied, deduped):
    1. The preset's linked overlay_config_id (legacy single-link)
    2. Explicit overlay_config_ids passed in render options (multi-select)

    Args:
        canvas: The base poster image
        preset_id: The preset ID (to look up overlay_config_id)
        template_id: The template ID
        metadata: Optional metadata dict with fields like video_resolution, audio_codec, labels, etc.
        overlay_config_ids: Optional list of overlay config IDs to apply directly

    Returns:
        Canvas with overlays applied
    """
    from ..config import logger
    from .. import overlay_engine

    meta, ctx, selected = _prepare_overlays(preset_id, template_id, metadata, overlay_config_ids)
    if ctx is None:
        return canvas

    # Convert to RGBA for overlay compositing
    if canvas.mode != "RGBA":
        canvas = canvas.convert("RGBA")

    W, H = canvas.size

    # Kometa blur(N): blur what's under this overlay bucket once, before its layers.
    canvas = overlay_engine.apply_blur(canvas, overlay_engine.blur_radius(selected, W, H))
    queued = overlay_engine.queue_placements(selected, ctx, W, H)  # v2.1.2: stacks measure their layers

    for element in selected:
        if element.get("type") == "blur":
            continue
        if id(element) in queued:
            pos = queued[id(element)]
            if pos is None:
                continue  # the queue has no position left for this layer
            element = {**element, **pos, "placement": "kometa"}
        try:
            if element.get("placement") == "kometa":
                canvas = overlay_engine.render_kometa_element(canvas, element, ctx)
            else:
                text = element.get("text")
                if element.get("type") == "text_label" and isinstance(text, str) and "{" in text:
                    # Fill {variables} like Kometa-placed text does; a missing value skips the layer.
                    filled = overlay_engine.fill_text(text, ctx, element)
                    if filled is None:
                        continue
                    element = {**element, "text": filled}
                if element.get("type") == "custom_image" and overlay_engine._uses_seerr_avatar(element):
                    # The requester's avatar comes from the item's data; no avatar, no layer.
                    avatar = overlay_engine._load_element_image(element, ctx)
                    if avatar is None:
                        continue
                    element = {**element, "_image": avatar}
                canvas = _apply_overlay_element(canvas, element, W, H, meta)
        except Exception as elem_err:
            logger.error(f"[OVERLAY] Failed to apply element {element.get('type')}: {elem_err}")

    return canvas


# Metadata badge types (new + legacy aliases)
_BADGE_DEFAULTS = {
    "video_badge":              ("video_resolution", 40),
    "audio_badge":              ("audio_codec", 30),
    "edition_badge":            ("edition", 30),
    "streaming_platform_badge": ("streaming_platform", 30),
    "studio_badge":             ("studio", 30),
    "resolution_badge":         ("video_resolution", 40),  # legacy alias
    "codec_badge":              ("audio_codec", 30),       # legacy alias
}


def _element_label(element: Dict[str, Any]) -> str:
    name = (element.get("name") or "").strip()
    if name:
        return name
    return (element.get("type") or "element").replace("_", " ")


def _element_value(element: Dict[str, Any], meta: Dict[str, Any], ctx: Dict[str, Any]) -> str:
    """The item-specific part of what an element draws (badge value, filled
    text), so a change in it counts as an overlay change."""
    from .. import overlay_engine
    etype = element.get("type")
    if etype in _BADGE_DEFAULTS:
        field = element.get("metadata_field") or _BADGE_DEFAULTS[etype][0]
        return str(meta.get(field) or "")
    if etype == "label_badge":
        return ",".join(sorted(str(l) for l in (meta.get("labels") or [])))
    # A Seerr avatar (image layer, or next to text) is the requester's: another
    # requester, or a new avatar, is another picture.
    avatar = ""
    if overlay_engine._uses_seerr_avatar(element):
        link = ctx.get('_requester_avatar') or ''
        avatar = f"avatar:{link}"
        if link:
            # v2.1.15: and the picture itself, which can change behind the same link.
            from .. import seerr_client
            digest = seerr_client.avatar_digest(str(link))
            if digest:
                avatar += f"#{digest}"
    text = element.get("text")
    if isinstance(text, str) and "{" in text:
        filled = overlay_engine.fill_text(text, ctx, element) or ""
        return " ".join(p for p in (filled, avatar) if p)
    return avatar


# Element keys that only decide WHETHER a layer is drawn, not how it looks.
# Left out of the design hash: whether a layer is drawn is already in the
# summary, so a changed rule (e.g. a tool rewriting a TMDb ID list every day)
# must not count as a new look for posters it doesn't affect.
_SELECTION_ONLY_KEYS = {"conditions", "group", "weight", "suppress", "show_if_label", "hide_if_label", "name"}


def element_design(el: Dict[str, Any]) -> Dict[str, Any]:
    """The settings of an overlay element that change how it looks."""
    return {k: v for k, v in el.items() if k not in _SELECTION_ONLY_KEYS and not str(k).startswith("_")}


def overlay_summary(options: Dict[str, Any], template_id: str, facts: Optional[dict] = None,
                    designs: Optional[dict] = None, drawn: Optional[list] = None) -> list:
    """What the overlays would draw on this item right now: a list of
    {bucket, label, value, design} (design = short hash of the element's
    look settings, so restyling an element also counts as a change; its
    show-when rules are left out). Uses the same selection as the real render,
    below-logo bucket then above-logo.
    `facts`, when given, is filled with the item's value for every field the
    overlays' conditions check (kept out of the summary/signature, so a value
    that changes without changing the poster isn't a change).
    `designs`, when given, is filled with {design hash: look settings}, so a
    later check can say what was restyled.
    `drawn`, when given, is filled with the ids of the overlays that drew at
    least one layer (kept out of the summary/signature too; v2.2.0-beta.31)."""
    import hashlib
    import json
    from .. import overlay_engine as _oe
    metadata = _oe.overlay_metadata(options)
    preset_id = options.get("preset_id")
    ids = options.get("overlay_config_ids") or []
    below = [c for c in (options.get("overlay_config_ids_below") or []) if c in ids]
    above = [c for c in ids if c not in below]
    out = []
    for bucket, bucket_ids, bucket_preset in (("below", below, None), ("above", above, preset_id)):
        if not bucket_ids and not bucket_preset:
            continue
        meta, ctx, selected = _prepare_overlays(bucket_preset, template_id, metadata, bucket_ids, log=False)
        if ctx is None:
            continue
        if facts is not None:
            from .. import overlay_engine
            facts.update(overlay_engine.condition_facts(ctx.get("_condition_elements") or [], ctx))
        if drawn is not None:
            owners = ctx.get("_element_config") or {}
            for el in selected:
                cid = owners.get(id(el))
                if cid and cid not in drawn:
                    drawn.append(cid)
        for el in selected:
            look = element_design(el)
            design = hashlib.sha1(json.dumps(look, sort_keys=True, default=str).encode()).hexdigest()[:12]
            if designs is not None:
                designs[design] = json.loads(json.dumps(look, default=str))
            out.append({
                "bucket": bucket,
                "label": _element_label(el),
                "value": _element_value(el, meta, ctx),
                "design": design,
            })
    return out


def overlay_signature(summary: list) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps(summary, sort_keys=True).encode()).hexdigest()


def _get_text_anchor(element: Dict[str, Any]) -> str:
    """Map element text_align to PIL text anchor. Default is center ('mm')."""
    align = (element.get("text_align") or "center").lower()
    return {"left": "lm", "right": "rm"}.get(align, "mm")


def _apply_overlay_element(canvas: Image.Image, element: Dict[str, Any], W: int, H: int, metadata: Dict[str, Any]) -> Image.Image:
    """Apply a single overlay element to the canvas."""
    from ..config import logger

    element_type = element.get("type")
    logger.debug("[OVERLAY] Processing element type='%s' at position=(%.2f, %.2f)",
                element_type, element.get("position_x", 0.5), element.get("position_y", 0.5))

    # Check conditional rendering based on labels
    if not _should_render_element(element, metadata):
        logger.debug("[OVERLAY]   -> Skipped (conditional label filter)")
        return canvas

    # Calculate position
    pos_x = element.get("position_x", 0.5)
    pos_y = element.get("position_y", 0.5)
    x = int(W * pos_x)
    y = int(H * pos_y)

    if element_type in _BADGE_DEFAULTS:
        default_field, default_font_size = _BADGE_DEFAULTS[element_type]
        return _apply_metadata_badge(canvas, element, x, y, metadata, default_field, default_font_size)
    elif element_type == "custom_image":
        return _apply_custom_image(canvas, element, x, y)
    elif element_type == "full_cover_image":
        return _apply_full_cover_image(canvas, element)
    elif element_type == "text_label":
        return _apply_text_label(canvas, element, x, y)
    elif element_type == "label_badge":
        return _apply_label_badge(canvas, element, x, y, metadata)

    logger.warning("[OVERLAY]   -> Unknown element type '%s', skipping", element_type)
    return canvas


def _should_render_element(element: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
    """Check if element should be rendered based on conditional rules (case-insensitive)."""
    show_if_label = element.get("show_if_label")
    hide_if_label = element.get("hide_if_label")
    labels = metadata.get("labels", [])
    labels_lower = [l.lower() for l in labels]

    if show_if_label and show_if_label.lower() not in labels_lower:
        return False

    if hide_if_label and hide_if_label.lower() in labels_lower:
        return False

    return True


def _calc_paste_position(x: int, y: int, ow: int, oh: int, anchor: str) -> tuple[int, int]:
    """Calculate top-left paste position for an image given an anchor point."""
    h_anchors = {
        "left":   0,
        "center": ow // 2,
        "right":  ow,
    }
    v_anchors = {
        "top":    0,
        "center": oh // 2,
        "bottom": oh,
    }
    parts = anchor.lower().split("-") if anchor else ["center"]
    if len(parts) == 1:
        h_off = h_anchors.get("center", ow // 2)
        v_off = v_anchors.get("center", oh // 2)
    else:
        v_off = v_anchors.get(parts[0], oh // 2)
        h_off = h_anchors.get(parts[1], ow // 2)
    return x - h_off, y - v_off


def _apply_canvas_size_constraints(img: Image.Image, element: Dict[str, Any], W: int, H: int) -> Image.Image:
    """Apply percentage-based width/height and max-pixel constraints (custom_image only)."""
    ow, oh = img.size

    pct_width = element.get("width")
    pct_height = element.get("height")
    if pct_width and pct_width > 0:
        ratio = int(W * pct_width) / ow
        ow = int(W * pct_width)
        oh = int(oh * ratio)
        img = img.resize((ow, oh), Image.LANCZOS)
    if pct_height and pct_height > 0:
        ratio = int(H * pct_height) / oh
        oh = int(H * pct_height)
        ow = int(ow * ratio)
        img = img.resize((ow, oh), Image.LANCZOS)

    max_width = element.get("max_width")
    max_height = element.get("max_height")
    if max_width or max_height:
        ow, oh = img.size
        cap = 1.0
        if max_width and ow > max_width:
            cap = min(cap, max_width / ow)
        if max_height and oh > max_height:
            cap = min(cap, max_height / oh)
        if cap < 1.0:
            img = img.resize((int(ow * cap), int(oh * cap)), Image.LANCZOS)

    return img


def _render_badge_asset(canvas: Image.Image, element: Dict[str, Any], x: int, y: int, asset_id: str, value: str = "") -> Optional[Image.Image]:
    """Try to render a badge using an asset image. Returns updated canvas on success, None on failure.
    Uses alpha_composite so semi-transparent badge edges composite correctly without darkening."""
    from .. import database as db

    asset = db.get_overlay_asset(asset_id)
    if not asset:
        return None

    asset_path = Path(settings.CONFIG_DIR) / asset["file_path"]
    if not asset_path.exists():
        return None

    overlay_img = Image.open(asset_path).convert("RGBA")

    # Per-value scale/anchor override element-level fallback
    val_key = value.lower() if value else ""
    badge_scales = element.get("badge_scales") or {}
    badge_anchors = element.get("badge_anchors") or {}
    scale_multiplier = badge_scales.get(val_key) if val_key in badge_scales else element.get("scale")
    anchor = badge_anchors.get(val_key) if val_key in badge_anchors else element.get("anchor", "center")

    if scale_multiplier and scale_multiplier > 0:
        ow, oh = overlay_img.size
        overlay_img = overlay_img.resize((int(ow * scale_multiplier), int(oh * scale_multiplier)), Image.LANCZOS)

    ow, oh = overlay_img.size
    paste_x, paste_y = _calc_paste_position(x, y, ow, oh, anchor or "center")
    badge_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    badge_layer.paste(overlay_img, (paste_x, paste_y))
    return Image.alpha_composite(canvas, badge_layer)


def _normalize_badge_url(url: str) -> str:
    """Normalize known URL patterns to direct-download equivalents.
    GitHub blob viewer URLs → raw.githubusercontent.com CDN URLs."""
    import re
    # github.com/.../blob/branch/path → raw.githubusercontent.com/.../branch/path
    m = re.match(r'https?://github\.com/([^/]+/[^/]+)/blob/([^?#]+)', url)
    if m:
        return f'https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}'
    # Strip stray ?raw / ?raw=true suffixes that users copy from GitHub
    url = re.sub(r'\?raw(=true)?$', '', url, flags=re.IGNORECASE)
    return url


def _fetch_url_badge_image(url: str) -> Optional[Image.Image]:
    """Download a badge image from a URL with 7-day disk cache. Returns None on any error."""
    import requests as _requests
    from ..config import logger

    if not url or not url.startswith(("http://", "https://")):
        return None

    # Normalize before caching so blob URLs and raw URLs share the same cache entry
    url = _normalize_badge_url(url)

    from ..middleware.validation import assert_external_fetch_safe
    try:
        assert_external_fetch_safe(url)
    except ValueError as e:
        logger.warning("[OVERLAY] Refused to fetch URL badge: %s", e)
        return None

    cache_dir = Path(settings.CONFIG_DIR) / "url_badge_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    url_hash = hashlib.md5(url.encode()).hexdigest()
    cache_path = cache_dir / f"{url_hash}.png"

    # Return cached copy if fresh (7-day TTL)
    if cache_path.exists():
        age = time.time() - cache_path.stat().st_mtime
        if age < 604800:
            try:
                return Image.open(cache_path).convert("RGBA")
            except Exception:
                cache_path.unlink(missing_ok=True)

    # Download and cache
    try:
        from ..middleware.validation import safe_get
        resp = safe_get(url, strict=True, timeout=10, headers=EXTERNAL_IMAGE_FETCH_HEADERS)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        img.save(str(cache_path), "PNG")
        logger.debug("[OVERLAY] Cached URL badge: %s → %s", url[:80], cache_path.name)
        return img
    except Exception as e:
        logger.warning("[OVERLAY] Failed to fetch URL badge '%s': %s", url[:80], e)
        return None


# Friendly display labels for auto-detected slugs (streaming_platform and studio fields).
# Used as fallback when badge_texts is empty — so "apple-tv-plus" renders as "Apple TV+"
# rather than "APPLE-TV-PLUS" even for configs that pre-date the default text pre-population.
_SLUG_DISPLAY_LABELS: dict[str, str] = {
    # Streaming platforms
    "netflix": "Netflix", "prime-video": "Prime Video", "disney-plus": "Disney+",
    "max": "Max", "hulu": "Hulu", "apple-tv-plus": "Apple TV+",
    "paramount-plus": "Paramount+", "peacock": "Peacock", "tubi": "Tubi",
    "crunchyroll": "Crunchyroll", "shudder": "Shudder", "mubi": "MUBI",
    # Studios / networks
    "a24": "A24", "amazon-mgm": "Amazon MGM", "apple-original": "Apple Original",
    "disney": "Disney", "marvel-studios": "Marvel Studios", "pixar": "Pixar",
    "warner-bros": "Warner Bros.", "universal": "Universal", "paramount": "Paramount",
    "sony-pictures": "Sony Pictures", "20th-century": "20th Century", "lionsgate": "Lionsgate",
    "blumhouse": "Blumhouse", "focus-features": "Focus Features", "dreamworks": "DreamWorks",
    "amblin": "Amblin", "legendary": "Legendary", "bad-robot": "Bad Robot",
    "hbo": "HBO", "fx": "FX", "amc": "AMC", "showtime": "Showtime", "starz": "Starz",
    "cbs": "CBS", "nbc": "NBC", "abc": "ABC", "fox": "FOX",
}


def _apply_metadata_badge(
    canvas: Image.Image, element: Dict[str, Any], x: int, y: int,
    metadata: Dict[str, Any], default_field: str = "video_resolution", default_font_size: int = 40,
) -> Image.Image:
    """Unified metadata badge renderer for video, audio, edition, and legacy types.
    Supports per-value badge modes: none (skip), text (render text), image (render asset)."""
    from ..config import logger

    metadata_field = element.get("metadata_field") or default_field
    value = metadata.get(metadata_field, "")
    if not value:
        logger.debug("[OVERLAY]   -> Metadata badge: no value for field '%s' (metadata keys: %s)", metadata_field, list(metadata.keys()))
        return canvas

    logger.debug("[OVERLAY]   -> Metadata badge: %s = '%s'", metadata_field, value)

    # Check per-value mode; fall back to '__other__' catch-all, then "text"
    badge_modes = element.get("badge_modes") or {}
    _key = value.lower()
    mode = badge_modes.get(_key)
    if mode is None:
        mode = badge_modes.get("__other__", "text")

    if mode == "none":
        logger.debug("[OVERLAY]   -> Mode is 'none' for value '%s', skipping", value)
        return canvas

    if mode == "image":
        badge_assets = element.get("badge_assets") or {}
        asset_id = badge_assets.get(value.lower())
        if asset_id:
            try:
                result = _render_badge_asset(canvas, element, x, y, asset_id, value=value)
                if result is not None:
                    logger.debug("[OVERLAY]   -> Rendered metadata badge as image (asset=%s)", asset_id)
                    return result
            except Exception as e:
                logger.warning(f"[OVERLAY] Failed to render metadata badge asset: {e}")
        logger.debug("[OVERLAY]   -> Image mode but asset not found, falling through to text")

    if mode == "url":
        badge_urls = element.get("badge_urls") or {}
        url = (badge_urls.get(value.lower()) or "").strip()
        # Auto-fall back to TMDb-derived logo URL stored in metadata during pre-pass
        if not url:
            auto_key = f"{metadata_field}_logo_url"
            url = (metadata.get(auto_key) or "").strip()
        if url:
            img = _fetch_url_badge_image(url)
            if img is not None:
                if img.mode != "RGBA":
                    img = img.convert("RGBA")
                val_key = value.lower()
                badge_scales = element.get("badge_scales") or {}
                badge_anchors = element.get("badge_anchors") or {}
                scale_multiplier = (badge_scales[val_key] if val_key in badge_scales
                                    else badge_scales.get("__other__") if "__other__" in badge_scales
                                    else element.get("scale"))
                anchor = (badge_anchors[val_key] if val_key in badge_anchors
                          else badge_anchors.get("__other__") if "__other__" in badge_anchors
                          else element.get("anchor", "center"))
                if scale_multiplier and scale_multiplier > 0:
                    ow, oh = img.size
                    img = img.resize((int(ow * scale_multiplier), int(oh * scale_multiplier)), Image.LANCZOS)
                ow, oh = img.size
                paste_x, paste_y = _calc_paste_position(x, y, ow, oh, anchor or "center")
                # alpha_composite (not paste) is required: paste() linearly blends the alpha
                # channel even with an RGBA mask, causing semi-transparent edge pixels to set
                # canvas alpha < 255, which then renders as black on convert("RGB").
                # alpha_composite uses the "over" operation which always keeps dst alpha = 255
                # when the destination is fully opaque.
                badge_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                badge_layer.paste(img, (paste_x, paste_y))
                canvas = Image.alpha_composite(canvas, badge_layer)
                logger.debug("[OVERLAY]   -> Rendered metadata badge from URL: %s", url[:80])
                return canvas
        logger.debug("[OVERLAY]   -> URL mode: no URL or fetch failed for '%s', falling through to text", value)

    if mode == "asset":
        from ..simposter_assets import get_asset_url
        slug_aliases = element.get("slug_aliases") or {}
        effective_slug = slug_aliases.get(value.lower(), value.lower())
        # Pass TMDb company ID for studio badges — more reliable than slug matching
        company_id: Optional[int] = None
        if metadata and element.get("type") == "studio_badge":
            try:
                raw_cid = metadata.get("studio_company_id")
                if raw_cid is not None:
                    company_id = int(raw_cid)
            except (TypeError, ValueError):
                pass
        asset_url = get_asset_url(effective_slug, company_id=company_id)
        if asset_url:
            img = _fetch_url_badge_image(asset_url)
            if img is not None:
                if img.mode != "RGBA":
                    img = img.convert("RGBA")
                val_key = value.lower()
                badge_scales = element.get("badge_scales") or {}
                badge_anchors = element.get("badge_anchors") or {}
                scale_multiplier = (badge_scales[val_key] if val_key in badge_scales
                                    else badge_scales.get("__other__") if "__other__" in badge_scales
                                    else element.get("scale"))
                anchor = (badge_anchors[val_key] if val_key in badge_anchors
                          else badge_anchors.get("__other__") if "__other__" in badge_anchors
                          else element.get("anchor", "center"))
                if scale_multiplier and scale_multiplier > 0:
                    ow, oh = img.size
                    img = img.resize((int(ow * scale_multiplier), int(oh * scale_multiplier)), Image.LANCZOS)
                ow, oh = img.size
                paste_x, paste_y = _calc_paste_position(x, y, ow, oh, anchor or "center")
                badge_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                badge_layer.paste(img, (paste_x, paste_y))
                canvas = Image.alpha_composite(canvas, badge_layer)
                logger.debug("[OVERLAY]   -> Rendered metadata badge from simposter asset: %s", asset_url[:80])
                return canvas
        logger.debug("[OVERLAY]   -> Asset mode: no simposter asset for '%s', falling through to text", value)

    # Text rendering using element font settings
    font_family = element.get("font_family", "arial")
    font_size = element.get("font_size", default_font_size)
    font_color_hex = element.get("font_color", "#FFFFFF")
    font = _load_font(font_family, font_size)

    if font_color_hex and font_color_hex.startswith("#") and len(font_color_hex) >= 7:
        rgb = tuple(int(font_color_hex[i:i+2], 16) for i in (1, 3, 5))
    else:
        rgb = (255, 255, 255)

    # Use custom display text if set, fall back to friendly slug label, then uppercase raw value
    badge_texts = element.get("badge_texts") or {}
    display_text = badge_texts.get(value.lower()) or _SLUG_DISPLAY_LABELS.get(value.lower()) or value.upper()

    logger.debug("[OVERLAY]   -> Rendering metadata badge text '%s' (font=%s size=%s color=%s) at (%d, %d)",
                display_text, font_family, font_size, font_color_hex, x, y)

    draw = ImageDraw.Draw(canvas)
    anchor = _get_text_anchor(element)
    draw.text((x, y), display_text, fill=(*rgb, 255), font=font, anchor=anchor)
    return canvas


def _apply_custom_image(canvas: Image.Image, element: Dict[str, Any], x: int, y: int) -> Image.Image:
    """Apply custom image overlay from asset library (or an image already
    loaded for this item, such as a Seerr requester's avatar, in "_image")."""
    from .. import database as db

    overlay_img = element.get("_image")
    if overlay_img is None:
        asset_id = element.get("asset_id")
        if not asset_id:
            return canvas

        asset = db.get_overlay_asset(asset_id)
        if not asset:
            return canvas

        asset_path = Path(settings.CONFIG_DIR) / asset["file_path"]
        if not asset_path.exists():
            return canvas

        overlay_img = Image.open(asset_path).convert("RGBA")

    W, H = canvas.size

    # Apply scale multiplier first (if provided)
    scale_multiplier = element.get("scale")
    if scale_multiplier and scale_multiplier > 0:
        ow, oh = overlay_img.size
        overlay_img = overlay_img.resize((int(ow * scale_multiplier), int(oh * scale_multiplier)), Image.LANCZOS)

    # Apply percentage-based width/height and max-pixel constraints
    overlay_img = _apply_canvas_size_constraints(overlay_img, element, W, H)

    ow, oh = overlay_img.size
    anchor = element.get("anchor", "center")
    paste_x, paste_y = _calc_paste_position(x, y, ow, oh, anchor)

    badge_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    badge_layer.paste(overlay_img, (paste_x, paste_y))
    return Image.alpha_composite(canvas, badge_layer)


def _apply_full_cover_image(canvas: Image.Image, element: Dict[str, Any]) -> Image.Image:
    """Apply a full-bleed image overlay that stretches to the canvas's current
    size at this point in the pipeline — intentional, not a bug: behaves like
    _apply_custom_image, which is also canvas-size-relative."""
    from .. import overlay_engine

    # An uploaded asset, else an image URL (Kometa overlays that use url:).
    overlay_img = overlay_engine._load_element_image(element)
    if overlay_img is None:
        return canvas
    W, H = canvas.size
    overlay_img = overlay_img.resize((W, H), Image.LANCZOS)
    return Image.alpha_composite(canvas, overlay_img)


def _apply_text_label(canvas: Image.Image, element: Dict[str, Any], x: int, y: int) -> Image.Image:
    """Apply text label overlay."""
    text = element.get("text", "")
    if not text:
        return canvas

    font_family = element.get("font_family", "arial")
    font_size = element.get("font_size", 40)
    font_color = element.get("font_color", "#FFFFFF")

    if font_color.startswith("#") and len(font_color) >= 7:
        rgb = tuple(int(font_color[i:i+2], 16) for i in (1, 3, 5))
    else:
        rgb = (255, 255, 255)

    font = _load_font(font_family, font_size)
    draw = ImageDraw.Draw(canvas)
    anchor = _get_text_anchor(element)
    draw.text((x, y), text, fill=(*rgb, 255), font=font, anchor=anchor)
    return canvas


def _apply_label_badge(canvas: Image.Image, element: Dict[str, Any], x: int, y: int, metadata: Dict[str, Any]) -> Image.Image:
    """Apply badge based on Plex label presence."""
    label_name = element.get("label_name", "")
    if not label_name:
        return canvas

    labels = metadata.get("labels", [])
    if label_name not in labels:
        return canvas

    # Render the label as a badge
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", 30)
    except:
        font = ImageFont.load_default()

    anchor = _get_text_anchor(element)
    draw.text((x, y), label_name, fill=(255, 255, 255, 255), font=font, anchor=anchor)
    return canvas
