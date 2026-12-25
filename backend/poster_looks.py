"""Poster looks and the 3D logo (v2.1.0-beta.2).

Looks change the background image before the mattes, fades, logo, text and
overlays are drawn, so logos and badges stay clean. Preset options:

  look_type        "none" | "duotone" | "halftone" | "retro"
  look_strength    0-1, how much of the look is mixed in (default 1)
  look_dark        duotone: colour for the shadows (hex), halftone: ink colour
  look_light       duotone: colour for the highlights, halftone: paper colour
  look_from_poster duotone: take both colours from the poster itself
  look_dot_size    halftone: dot cell size in px on a 2000 px wide canvas (default 22)
  look_halftone_mode "mono" (ink dots on paper) | "color" (dots in the poster's colours)
  look_leak        retro: light leak amount 0-1 (default 0.5)
  look_dust        retro: dust and scratches amount 0-1 (default 0.4)

3D logo (Logo tab, next to the drop shadow; uniform logo templates):

  uniform_logo_extrude_enabled  bool
  uniform_logo_extrude_depth    px on a 2000 px wide canvas (default 24; 14 before v2.1.0-beta.6)
  uniform_logo_extrude_angle    light direction in degrees, like the drop shadow (default -45)
  uniform_logo_extrude_color    side colour (hex), or "" for a darker shade of the logo
  uniform_logo_extrude_bevel    bool, a light edge on the face (default True)

Only Pillow and numpy, which Simposter already has. Every look is
deterministic: the same poster and settings draw the same pixels.
"""
from __future__ import annotations

import math
import zlib
from typing import Any, Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LOOK_TYPES = ("none", "duotone", "halftone", "retro")


def _num(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(v):
        return default
    return max(lo, min(hi, v))


def _rgb(value: Any, default: Tuple[int, int, int]) -> Tuple[int, int, int]:
    s = str(value or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except (ValueError, IndexError):
        return default


def look_type(options: Optional[Dict[str, Any]]) -> str:
    t = str((options or {}).get("look_type") or "none").strip().lower()
    return t if t in LOOK_TYPES else "none"


# --------------------------------------------------------------------------
# Duotone
# --------------------------------------------------------------------------

def poster_colors(img: Image.Image) -> Tuple[Tuple[int, int, int], Tuple[int, int, int]]:
    """(dark, light) from the poster: its darkest common colour, pushed darker,
    and its most colourful bright one."""
    small = img.convert("RGB").resize((64, 96), Image.BILINEAR)
    pal = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    colors = pal.getpalette()[:24]
    counts = sorted(pal.getcolors() or [], reverse=True)
    entries = []
    for count, idx in counts:
        r, g, b = colors[idx * 3: idx * 3 + 3]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        sat = max(r, g, b) - min(r, g, b)
        entries.append((count, lum, sat, (r, g, b)))
    if not entries:
        return (20, 24, 60), (255, 120, 90)
    dark = min(entries, key=lambda e: e[1])[3]
    bright = [e for e in entries if e[1] > 90] or entries
    light = max(bright, key=lambda e: e[2] * 2 + e[1])[3]
    dark = tuple(int(c * 0.45) for c in dark)
    light = tuple(min(255, int(c * 1.15 + 20)) for c in light)
    return dark, light  # type: ignore[return-value]


def duotone(img: Image.Image, dark: Tuple[int, int, int], light: Tuple[int, int, int]) -> Image.Image:
    gray = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    # A gentle S-curve keeps the look punchy.
    t = gray * gray * (3 - 2 * gray)
    d, l = np.array(dark, dtype=np.float32), np.array(light, dtype=np.float32)
    out = d + (l - d) * t[..., None]
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGB")


# --------------------------------------------------------------------------
# Halftone
# --------------------------------------------------------------------------

def _stretch(lum: "np.ndarray") -> "np.ndarray":
    """v2.1.0-beta.6: spread dark (or flat) art over the full range before the
    dots are sized, so faces on dark posters don't turn into solid ink. The 2nd
    and 98th percentiles become black and white; art that already spans the
    range is left nearly as it is."""
    lo, hi = float(np.percentile(lum, 2)), float(np.percentile(lum, 98))
    if hi - lo < 0.05:
        return lum
    return np.clip((lum - lo) / (hi - lo), 0.0, 1.0)


def halftone(img: Image.Image, cell: float, mode: str, ink: Tuple[int, int, int],
             paper: Tuple[int, int, int]) -> Image.Image:
    W, H = img.size
    cell = max(4, int(round(cell)))
    cols, rows = W // cell + 2, H // cell + 2
    rgb = img.convert("RGB")
    small = rgb.resize((cols, rows), Image.BOX)
    lum = _stretch(np.asarray(small.convert("L"), dtype=np.float32) / 255.0)
    px = np.asarray(small, dtype=np.uint8)
    k = 2  # drawn at 2x for smooth dots
    if mode == "color":
        canvas = Image.new("RGB", (W * k, H * k), (12, 12, 14))
        draw = ImageDraw.Draw(canvas)
        for y in range(rows):
            shift = (cell / 2) if y % 2 else 0
            for x in range(cols):
                r = (cell * 0.62) * math.sqrt(max(0.05, float(lum[y, x])))
                cx, cy = (x * cell + shift) * k, y * cell * k
                rr = r * k
                draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=tuple(int(v) for v in px[y, x]))
        return canvas.resize((W, H), Image.LANCZOS)
    mask = Image.new("L", (W * k, H * k), 0)
    draw = ImageDraw.Draw(mask)
    for y in range(rows):
        shift = (cell / 2) if y % 2 else 0
        for x in range(cols):
            r = (cell * 0.66) * math.sqrt(max(0.0, 1.0 - float(lum[y, x])))
            if r < 0.4:
                continue
            cx, cy = (x * cell + shift) * k, y * cell * k
            rr = r * k
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
    mask = mask.resize((W, H), Image.LANCZOS)
    return Image.composite(Image.new("RGB", (W, H), ink), Image.new("RGB", (W, H), paper), mask)


# --------------------------------------------------------------------------
# Retro film
# --------------------------------------------------------------------------

def _seed(img: Image.Image) -> int:
    tiny = img.convert("L").resize((16, 16), Image.BILINEAR).tobytes()
    return zlib.crc32(tiny)


def retro(img: Image.Image, leak: float, dust: float) -> Image.Image:
    W, H = img.size
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    # Faded film: lifted blacks, softer whites, warm highlights, cooler shadows, less saturation.
    gray = a.mean(axis=2, keepdims=True)
    a = gray + (a - gray) * 0.72
    a = 0.08 + a * 0.84
    lum = a.mean(axis=2, keepdims=True)
    warm = np.array([1.10, 1.0, 0.80], dtype=np.float32)
    cool = np.array([0.92, 1.0, 1.10], dtype=np.float32)
    a = a * (cool + (warm - cool) * lum)
    rng = np.random.default_rng(_seed(img))
    if leak > 0:
        # A warm light leak from one edge (picked per poster, so not every poster matches).
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        side = int(rng.integers(0, 4))
        cx, cy = [(0, H * 0.25), (W, H * 0.3), (0, H * 0.8), (W, H * 0.75)][side]
        dist = np.sqrt(((xx - cx) / W) ** 2 + ((yy - cy) / H) ** 2)
        glow = np.clip(1.0 - dist / 0.75, 0, 1) ** 1.6 * leak * 0.9
        color = np.array([1.0, 0.45, 0.15], dtype=np.float32)
        a = 1 - (1 - a) * (1 - glow[..., None] * color)  # screen
    out = Image.fromarray((a.clip(0, 1) * 255).astype(np.uint8), "RGB")
    if dust > 0:
        layer = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(layer)
        scale = W / 2000.0
        for _ in range(int(220 * dust)):
            x, y = float(rng.uniform(0, W)), float(rng.uniform(0, H))
            r = float(rng.uniform(0.8, 3.2)) * scale
            draw.ellipse([x - r, y - r, x + r, y + r], fill=int(rng.uniform(90, 200)))
        for _ in range(int(6 * dust)):
            x = float(rng.uniform(0, W))
            y0 = float(rng.uniform(0, H * 0.6))
            draw.line([(x, y0), (x + float(rng.uniform(-6, 6)) * scale, y0 + float(rng.uniform(H * 0.1, H * 0.4)))],
                      fill=int(rng.uniform(60, 130)), width=max(1, int(1.5 * scale)))
        layer = layer.filter(ImageFilter.GaussianBlur(0.6 * scale))
        out = Image.composite(Image.new("RGB", (W, H), (235, 228, 210)), out, layer)
    return out


# --------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------

def apply_look(img: Image.Image, options: Optional[Dict[str, Any]]) -> Image.Image:
    """The poster's background with its preset's look; unchanged for none.
    Keeps the input's mode."""
    options = options or {}
    kind = look_type(options)
    if kind == "none":
        return img
    strength = _num(options.get("look_strength"), 1.0, 0.0, 1.0)
    if strength <= 0:
        return img
    mode = img.mode
    alpha = img.split()[3] if mode == "RGBA" else None
    rgb = img.convert("RGB")
    scale = rgb.width / 2000.0
    if kind == "duotone":
        if options.get("look_from_poster"):
            dark, light = poster_colors(rgb)
        else:
            dark, light = _rgb(options.get("look_dark"), (24, 18, 64)), _rgb(options.get("look_light"), (255, 140, 90))
        styled = duotone(rgb, dark, light)
    elif kind == "halftone":
        hmode = str(options.get("look_halftone_mode") or "mono").lower()
        styled = halftone(rgb, _num(options.get("look_dot_size"), 22, 6, 80) * scale, hmode,
                          _rgb(options.get("look_dark"), (20, 20, 24)), _rgb(options.get("look_light"), (240, 232, 214)))
    else:
        styled = retro(rgb, _num(options.get("look_leak"), 0.5, 0, 1), _num(options.get("look_dust"), 0.4, 0, 1))
    out = Image.blend(rgb, styled, strength) if strength < 1 else styled
    if alpha is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha)
        return out
    return out.convert(mode) if mode not in ("RGB",) else out


def extrude_logo(logo: Image.Image, options: Dict[str, Any], canvas_w: int = 2000) -> Tuple[Image.Image, int]:
    """The logo with a 3D side behind it. Returns (image, padding) like
    drop_shadow.add_drop_shadow: paste at (x - pad, y - pad)."""
    if logo.mode != "RGBA":
        logo = logo.convert("RGBA")
    scale = canvas_w / 2000.0
    depth = int(round(_num(options.get("uniform_logo_extrude_depth"), 24, 1, 80) * scale))
    angle = math.radians(_num(options.get("uniform_logo_extrude_angle"), -45, -360, 360))
    # Light direction like the drop shadow: the side falls away from the light.
    dx, dy = -math.cos(angle), math.sin(angle)
    side_hex = str(options.get("uniform_logo_extrude_color") or "").strip()
    alpha = logo.split()[3]
    if side_hex:
        side = _rgb(side_hex, (40, 40, 40))
    else:
        arr = np.asarray(logo, dtype=np.float32)
        a = arr[..., 3:4] / 255.0
        total = float(a.sum()) or 1.0
        avg = (arr[..., :3] * a).sum(axis=(0, 1)) / total
        side = tuple(int(c * 0.45) for c in avg)
    pad = depth + 4
    W, H = logo.width + pad * 2, logo.height + pad * 2
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for i in range(depth, 0, -1):
        shade = 1.0 - 0.45 * (i / depth)
        color = tuple(int(c * shade) for c in side) + (255,)
        layer = Image.new("RGBA", logo.size, color)
        layer.putalpha(alpha)
        out.alpha_composite(layer, (pad + int(round(dx * i)), pad + int(round(dy * i))))
    out.alpha_composite(logo, (pad, pad))
    if options.get("uniform_logo_extrude_bevel", True):
        inner = alpha.filter(ImageFilter.MinFilter(3))
        edge = Image.fromarray(np.clip(np.asarray(alpha, dtype=np.int16) - np.asarray(inner, dtype=np.int16), 0, 255)
                               .astype(np.uint8), "L")
        shift = (-int(round(dx)), -int(round(dy)))
        hl = Image.new("L", logo.size, 0)
        hl.paste(edge, shift)
        hl = Image.fromarray((np.asarray(hl, dtype=np.float32) * (np.asarray(alpha, dtype=np.float32) / 255.0) * 0.55)
                             .astype(np.uint8), "L")
        white = Image.new("RGBA", logo.size, (255, 255, 255, 255))
        white.putalpha(hl)
        out.alpha_composite(white, (pad, pad))
    return out, pad


def logo_with_effects(logo: Image.Image, options: Dict[str, Any], canvas_w: int = 2000) -> Tuple[Image.Image, int]:
    """The sized logo with its 3D side and drop shadow, as (image, padding)."""
    pad = 0
    img = logo
    if options.get("uniform_logo_extrude_enabled"):
        img, pad = extrude_logo(logo, options, canvas_w)
    if options.get("uniform_logo_shadow_enabled", False):
        from .drop_shadow import add_drop_shadow
        from .templates.universal import _hex_to_rgb
        img, spad = add_drop_shadow(
            img,
            opacity_pct=float(options.get("uniform_logo_shadow_opacity", 60)),
            angle_deg=float(options.get("uniform_logo_shadow_angle", -45)),
            distance_px=float(options.get("uniform_logo_shadow_distance", 8)),
            size_px=float(options.get("uniform_logo_shadow_size", 15)),
            shadow_color=_hex_to_rgb(str(options.get("uniform_logo_shadow_color", "#000000"))),
        )
        pad += spad
    return img, pad
