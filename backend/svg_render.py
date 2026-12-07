# backend/svg_render.py
"""SVG to PNG with resvg (the `resvg-py` package: prebuilt wheels with resvg
compiled in, so nothing has to be installed on the system, unlike cairosvg,
which needs libcairo).

Used for SVG logos (TMDb and MediUX serve some as SVG): rendering, logo color
analysis and uploads to media servers. An SVG may point at other files or URLs
(<image href>, CSS url(), <use href="other.svg#x">); those references are
removed before rendering so an SVG can't make Simposter read local files or
fetch anything. Embedded data: URIs and in-document #ids are kept.
"""

from __future__ import annotations

import logging
import re
from io import BytesIO
from typing import Optional

logger = logging.getLogger("simposter")

MAX_SIDE = 2000       # long side of the PNG (logos are drawn at most this big)
_MAX_SVG_BYTES = 10 * 1024 * 1024
_MAX_PIXELS = 8000 * 8000

_HREF_RE = re.compile(r'''((?:xlink:)?href\s*=\s*)(["'])(.*?)\2''', re.I | re.S)
_CSS_URL_RE = re.compile(r'''url\(\s*(["']?)(.*?)\1\s*\)''', re.I | re.S)
_ENTITY_RE = re.compile(r"<!ENTITY", re.I)

_available: Optional[bool] = None


def available() -> bool:
    global _available
    if _available is None:
        try:
            import resvg_py  # noqa: F401
            _available = True
        except Exception as e:  # pragma: no cover - depends on the install
            logger.warning("[SVG] resvg-py isn't available, SVG logos can't be used: %s", e)
            _available = False
    return _available


def looks_like_svg(data: bytes, url: str = "", content_type: str = "") -> bool:
    if "image/svg" in (content_type or "").lower():
        return True
    if (url or "").lower().split("?")[0].endswith(".svg"):
        return True
    head = (data or b"")[:1024].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in (data or b"")[:4096].lower())


def _safe_ref(value: str) -> bool:
    v = value.strip()
    return v.startswith("#") or v.lower().startswith("data:")


def sanitize(svg: str) -> str:
    """Drop references to anything outside the document."""
    if _ENTITY_RE.search(svg):
        # Entities can pull in external files; no logo needs them.
        raise ValueError("SVG with entity declarations")
    svg = _HREF_RE.sub(lambda m: m.group(0) if _safe_ref(m.group(3)) else f'{m.group(1)}{m.group(2)}{m.group(2)}', svg)
    svg = _CSS_URL_RE.sub(lambda m: m.group(0) if _safe_ref(m.group(2)) else "none", svg)
    return svg


def svg_to_png(data: bytes, max_side: int = MAX_SIDE) -> Optional[bytes]:
    """PNG bytes for SVG data (long side about ``max_side``), or None when it
    can't be rendered."""
    if not data or len(data) > _MAX_SVG_BYTES or not available():
        return None
    try:
        import resvg_py
        from PIL import Image
        text = sanitize(data.decode("utf-8", errors="replace"))
        first = bytes(resvg_py.svg_to_bytes(svg_string=text, skip_system_fonts=False))
        img = Image.open(BytesIO(first))
        w, h = img.size
        if not w or not h or w * h > _MAX_PIXELS:
            return None
        longest = max(w, h)
        if longest == max_side:
            return first
        zoom = max_side / float(longest)
        if (w * zoom) * (h * zoom) > _MAX_PIXELS:
            return first
        return bytes(resvg_py.svg_to_bytes(svg_string=text, zoom=zoom))
    except Exception as e:
        logger.warning("[SVG] Couldn't render an SVG: %s", e)
        return None
