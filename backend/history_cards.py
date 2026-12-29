"""Title card previews for History (v2.2.0-beta.28).

A title card run writes one History line per server ("12 title cards from
tallinex"). Up to ten of the cards sent are kept with it as small pictures,
so the line opens a pop-out with them; a run of more cards shows the first ten
and points to the show for the rest.

The pictures are 360px wide JPEGs (about 15 KB) in cache/history_thumbnails/,
named by their content, so the Plex and Jellyfin lines of one run share them.
"""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MAX_CARDS = 10
WIDTH = 360
QUALITY = 75


def thumb(data: Optional[bytes]) -> Optional[bytes]:
    """A small JPEG of a card, or None when it can't be read."""
    if not data:
        return None
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.load()
        if img.width > WIDTH:
            img = img.resize((WIDTH, max(1, round(img.height * WIDTH / img.width))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=QUALITY)
        return buf.getvalue()
    except Exception:
        return None


class Collector:
    """The first MAX_CARDS cards of a run, in episode order."""

    def __init__(self) -> None:
        self.cards: List[Tuple[str, bytes]] = []

    def add(self, code: str, data: Optional[bytes]) -> None:
        if len(self.cards) >= MAX_CARDS:
            return
        small = thumb(data)
        if small:
            self.cards.append((code, small))

    def previews(self, total: int) -> Optional[Dict[str, Any]]:
        return {"total": int(total), "cards": list(self.cards)} if self.cards else None


def _dir() -> Path:
    from .config import HISTORY_THUMBNAIL_DIR
    d = Path(HISTORY_THUMBNAIL_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(cards: List[Tuple[str, bytes]]) -> List[Dict[str, str]]:
    """Write the pictures (once per content) and return [{code, file}]."""
    out: List[Dict[str, str]] = []
    d = _dir()
    for code, data in cards[:MAX_CARDS]:
        if not data:
            continue
        name = f"card_{hashlib.sha256(data).hexdigest()[:24]}.jpg"
        path = d / name
        if not path.exists():
            tmp = path.with_name(f"{name}.{os.getpid()}.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, path)
        out.append({"code": str(code), "file": name})
    return out


def card_path(raw: Any, index: int) -> Optional[Path]:
    """The file of a History row's card `index` (its card_previews column)."""
    from .database import card_preview_files
    files = card_preview_files(raw)
    if index < 0 or index >= len(files):
        return None
    p = _dir() / files[index]
    return p if p.is_file() else None
