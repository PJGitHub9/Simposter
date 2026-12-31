"""Do these overlays show on a title, and do any cover each other? (v2.3.0-beta.12)

Each overlay is drawn on its own on a plain picture with the title's real
values, by the code that draws posters. What changed is where it sits; two
overlays that change the same place cover each other. Read only.

Used by the setup's design step and by a design's Overlays tab."""
from __future__ import annotations

import io
from typing import Any, Dict, List, Optional

from . import database as db
from .config import logger

SIZE = (400, 600)
# Share of the smaller overlay that has to be covered before it's worth saying.
MIN_SHARE = 0.08
# Frames and shades that are meant to lie under badges.
UNDER = ("full_cover_image", "blur")


def _plain() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", SIZE, (110, 116, 122)).save(buf, "PNG")
    return buf.getvalue()


def _mask(config: Dict[str, Any], item: Dict[str, Any]):
    """An L image, 255 where the overlay draws; None when it draws nothing."""
    from PIL import Image, ImageChops
    from . import overlay_try
    from .overlay_only import render_overlay_only
    cfg = {"id": overlay_try.TRY_ID, "name": config.get("name") or "Overlay",
           "elements": list(config.get("elements") or []), "conditions": list(config.get("conditions") or []),
           "streaming_region": config.get("streaming_region") or "US", "shape": config.get("shape")}
    base = _plain()
    with db.overlay_config_overrides({overlay_try.TRY_ID: cfg}):
        img = render_overlay_only(base, overlay_try._options(item, "poster"), template_id="uniformlogo", size=SIZE)
    diff = ImageChops.difference(img.convert("RGB"), Image.open(io.BytesIO(base)).convert("RGB")).convert("L")
    mask = diff.point(lambda v: 255 if v > 12 else 0)
    return mask if mask.getbbox() else None


def _count(mask) -> int:
    return mask.histogram()[255]


def place_name(box) -> str:
    """The part of the poster a box (left, top, right, bottom) is in, in words."""
    x, y = (box[0] + box[2]) / 2 / SIZE[0], (box[1] + box[3]) / 2 / SIZE[1]
    row = "top" if y < 1 / 3 else "bottom" if y > 2 / 3 else "middle"
    col = "left" if x < 1 / 3 else "right" if x > 2 / 3 else ""
    return " ".join(p for p in (row, col) if p)


def _queues(config: Dict[str, Any]) -> set:
    # Overlays that share a stack make room for each other, so they never collide.
    return {str(e["queue"]) for e in config.get("elements") or [] if e.get("queue")}


def check(configs: List[Dict[str, Any]], rating_key: str) -> Dict[str, Any]:
    """{"title", "nothing": [{id, name} that draw nothing here],
    "overlaps": [{a, b, a_name, b_name, where}]}.
    KeyError: no such title."""
    from PIL import ImageChops
    from . import overlay_try
    item = overlay_try._title(rating_key)
    if not item:
        raise KeyError(rating_key)
    nothing: List[Dict[str, str]] = []
    drawn = []
    for cfg in configs:
        if overlay_try.overlay_shape(cfg) != "poster":
            continue
        badges = [e for e in cfg.get("elements") or [] if e.get("type") not in UNDER]
        try:
            mask = _mask({**cfg, "elements": badges}, item) if badges else None
            if mask is None:
                if len(badges) == len(cfg.get("elements") or []) or _mask(cfg, item) is None:
                    nothing.append({"id": cfg["id"], "name": cfg.get("name") or cfg["id"]})
                continue
        except Exception as e:
            logger.debug("[OVERLAY_SPOTS] Couldn't check %s on %s: %s", cfg.get("name"), item.get("title"), e)
            continue
        drawn.append((cfg, mask))
    overlaps = []
    for i, (a, ma) in enumerate(drawn):
        for b, mb in drawn[i + 1:]:
            if _queues(a) & _queues(b):
                continue
            both = ImageChops.darker(ma, mb)
            if _count(both) >= MIN_SHARE * min(_count(ma), _count(mb)) and both.getbbox():
                overlaps.append({"a": a["id"], "b": b["id"], "a_name": a.get("name") or a["id"],
                                 "b_name": b.get("name") or b["id"], "where": place_name(both.getbbox())})
    return {"title": item.get("title") or "", "nothing": nothing, "overlaps": overlaps}


def newest_title() -> Optional[str]:
    """A title to check on when none is open: the newest movie, else show."""
    with db.get_db() as conn:
        for table in ("movie_cache", "tv_cache"):
            row = conn.execute(f"SELECT rating_key FROM {table} ORDER BY added_at DESC LIMIT 1").fetchone()
            if row:
                return str(row["rating_key"])
    return None
