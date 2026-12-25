"""Poster looks (v2.1.0-beta.2; retro film and the 3D logo dropped in beta.7).

Looks change the background image before the mattes, fades, logo, text and
overlays are drawn, so logos and badges stay clean. Preset options:

  look_type        "none" | "duotone" | "halftone" (a preset with "retro" from an earlier beta renders as none)
  look_strength    0-1, how much of the look is mixed in (default 1)
  look_dark        duotone: colour for the shadows (hex), halftone: ink colour
  look_light       duotone: colour for the highlights, halftone: paper colour
  look_from_poster duotone: take both colours from the poster itself
  look_dot_size    halftone: dot cell size in px on a 2000 px wide canvas (default 22)
  look_halftone_mode "mono" (ink dots on paper) | "color" (dots in the poster's colours)

logo_with_effects() draws the logo's drop shadow for both render paths.

Only Pillow and numpy, which Simposter already has. Every look is
deterministic: the same poster and settings draw the same pixels.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

LOOK_TYPES = ("none", "duotone", "halftone")  # retro film was dropped in v2.1.0-beta.7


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
        return img
    out = Image.blend(rgb, styled, strength) if strength < 1 else styled
    if alpha is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha)
        return out
    return out.convert(mode) if mode not in ("RGB",) else out


def logo_with_effects(logo: Image.Image, options: Dict[str, Any], canvas_w: int = 2000) -> Tuple[Image.Image, int]:
    """The sized logo with its drop shadow, as (image, padding)."""
    pad = 0
    img = logo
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
