"""A small picture of each design for the Designs list (v2.3.0): the design on
one of your own titles, made once and kept until the design changes. Sends nothing."""
import base64
import hashlib
import io
import re
import threading
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from PIL import Image

from .. import database as db
from ..config import load_presets, logger, settings
from ..poster_api_store import preset_hash

router = APIRouter()

WIDE = ("thumbart", "backdrop", "titlecard")
SIZE = {False: (240, 360), True: (400, 225)}
TRIES = 3   # titles to try before giving up: one may lack the art a design wants
_one = threading.Lock()   # one drawing at a time: a list of designs must not slow the server
_failed: dict = {}        # path -> reason, so a design that can't be drawn isn't tried on every visit


def _dir() -> Path:
    d = Path(settings.CONFIG_DIR) / "cache" / "design_pictures"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _stem(template_id: str, preset_id: str) -> str:
    return hashlib.sha256(f"{template_id}\n{preset_id}".encode()).hexdigest()[:20]


def _samples(shows: bool) -> List[Tuple]:
    """(rating_key, tmdb_id, tvdb_id, server_id, library_id, title, year). The lowest TMDb
    ids are long-known titles, which have the most artwork; the same ones for every design."""
    table = "tv_cache" if shows else "movie_cache"
    with db.get_db() as conn:
        return [tuple(r) for r in conn.execute(
            f"SELECT rating_key, tmdb_id, tvdb_id, server_id, library_id, title, year FROM {table} "
            "WHERE tmdb_id IS NOT NULL AND CAST(tmdb_id AS INTEGER) > 0 "
            "GROUP BY tmdb_id ORDER BY CAST(tmdb_id AS INTEGER) LIMIT ?", (TRIES,)).fetchall()]


def _draw(template_id: str, preset_id: str) -> Optional[bytes]:
    if template_id == "kometa":   # a collection poster: no title behind it
        from ..schemas import PreviewRequest
        from .preview import _render_preview
        preset = next(p for p in load_presets()["kometa"]["presets"] if p.get("id") == preset_id)
        out = _render_preview(PreviewRequest(template_id="kometa", preset_id=preset_id, background_url="",
                                             options=dict(preset.get("options") or {}),
                                             movie_title="Sample Collection", skip_fallback=True))
        return base64.b64decode(out["image_base64"])
    kinds = [True] if template_id == "titlecard" else [False, True]
    for shows in kinds:
        for key, tmdb_id, tvdb_id, server_id, library_id, title, year in _samples(shows):
            try:
                if template_id == "titlecard":
                    from ..title_cards import preview_card
                    out = preview_card(server_id or "plex-1", str(library_id or ""), int(tmdb_id),
                                       int(tvdb_id) if tvdb_id else None, preset_id)
                    image = out.get("image")
                elif template_id in WIDE:
                    from ..batch_art import preview_thumb
                    out = preview_thumb("", template_id, preset_id, shows, tmdb_id=int(tmdb_id), title=title,
                                        year=str(year) if year else None)
                    image = base64.b64decode(out["image_base64"]) if out.get("image_base64") else None
                else:
                    from ..tmdb_render import render_for_tmdb
                    out = render_for_tmdb("tv" if shows else "movie", int(tmdb_id), None, template_id, preset_id)
                    image = out.image_bytes if out else None
                if image:
                    return image
            except Exception as e:
                logger.debug("[DESIGNS] Picture of %s/%s with tmdb %s: %s", template_id, preset_id, tmdb_id, e)
    return None


def _tidy(folder: Path) -> None:
    """Drop the pictures of designs that are gone."""
    known = {_stem(t, str(p.get("id"))) for t, block in load_presets().items() if isinstance(block, dict)
             for p in block.get("presets") or []}
    for f in folder.glob("*.jpg"):
        if f.name.split("-")[0] not in known:
            f.unlink(missing_ok=True)


@router.get("/design-picture/{template_id}/{preset_id}")
def api_design_picture(template_id: str, preset_id: str, request: Request):
    block = load_presets().get(template_id)
    if not isinstance(block, dict) or not any(p.get("id") == preset_id for p in block.get("presets") or []):
        raise HTTPException(404, "Design not found")
    version = re.sub(r"\W", "", preset_hash(template_id, preset_id))[:16]
    folder, stem = _dir(), _stem(template_id, preset_id)
    path = folder / f"{stem}-{version}.jpg"
    etag = f'"{path.stem}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if path.exists() and request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    if not path.exists():
        with _one:
            if not path.exists():
                samples = str(_samples(True) + _samples(False))   # new titles: worth another try
                if _failed.get(path.name) == samples:
                    raise HTTPException(404, "No picture for this design")
                try:
                    raw = _draw(template_id, preset_id)
                    if not raw:
                        raise ValueError("no title in your libraries has the art it needs")
                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    img.thumbnail(SIZE[template_id in WIDE], Image.LANCZOS)
                    tmp = path.with_suffix(".tmp")
                    img.save(tmp, "JPEG", quality=84)
                except Exception as e:
                    _failed[path.name] = samples
                    logger.info("[DESIGNS] No picture for %s/%s: %s", template_id, preset_id, e)
                    raise HTTPException(404, "No picture for this design")
                for old in folder.glob(f"{stem}-*.jpg"):
                    old.unlink(missing_ok=True)
                tmp.replace(path)
                _tidy(folder)
    return FileResponse(path, media_type="image/jpeg", headers=headers)
