"""Smaller files for the image caches under config/cache.

Display caches (posters, backdrops, square art, thumb art, logos) are only
shown in the app (grids, the editors' "Current" image, the overlay preview),
so they're stored downscaled: posters 1000px tall, the others 1280px on the
long side, JPEG quality 85; logos 800px wide and kept as PNG (transparency).
Backup downloads full-size images itself (art_cache's full_copy_to).

Resend caches (poster_renders, poster_renders_by_tmdb) are re-uploaded as-is
when a poster is resent, so they keep full resolution and are only stored as
JPEG quality 90 (4:4:4, Quirk #12; 95 before v2.2.0-beta.27) instead of
multi-MB PNG. Identical copies in the two folders are one file (hard links).

shrink_existing() rewrites files written before this (once, in the background).
"""
from __future__ import annotations

import io
import os
import threading
from pathlib import Path
from typing import Optional, Tuple

from .config import logger, settings

# kind -> (max width, max height, keep PNG)
_LIMITS = {
    "poster": (None, 1000, False),
    "backdrop": (1280, 1280, False),
    "square_art": (1280, 1280, False),
    "thumb_art": (1280, 1280, False),
    "logo": (800, 800, True),
    # Copies kept so "Put back" can re-upload them: larger than the display
    # caches, since they go back onto the server.
    "sent_backdrop": (1920, 1920, False),
    "sent_logo": (800, 800, True),
}
_DISPLAY_QUALITY = 85
_RENDER_QUALITY = 90  # v2.2.0-beta.27 (was 95): about 40% smaller, same size in pixels
# A JPEG render is only re-encoded when its own quality is above 90 (read from
# its quantization table), so a copy is never re-encoded twice, and only when
# that makes it at least 10% smaller.
_REENCODE_GAIN = 0.9
# The JPEG standard's luminance table (libjpeg scales it by quality).
_STD_LUMA_SUM = sum((
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99,
))


def jpeg_quality(img) -> Optional[int]:
    """About the quality a JPEG was saved at (libjpeg's scale), or None."""
    try:
        table = (getattr(img, "quantization", None) or {}).get(0)
        if not table:
            return None
        scale = sum(table) * 100.0 / _STD_LUMA_SUM
        q = (200 - scale) / 2 if scale <= 100 else 5000 / scale
        return max(1, min(100, round(q)))
    except Exception:
        return None


def _open(content: bytes):
    from PIL import Image
    img = Image.open(io.BytesIO(content))
    img.load()
    return img


def shrink_display(content: bytes, kind: str) -> Tuple[bytes, str]:
    """(bytes, extension) for a display-cache image. Returns the original
    (with its own extension) when it can't be read or wouldn't get smaller."""
    max_w, max_h, keep_png = _LIMITS.get(kind, (1280, 1280, False))
    orig_ext = _ext_of(content)
    try:
        from PIL import Image
        img = _open(content)
        scale = 1.0
        if max_w and img.width > max_w:
            scale = min(scale, max_w / img.width)
        if max_h and img.height > max_h:
            scale = min(scale, max_h / img.height)
        if scale < 1.0:
            img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
        buf = io.BytesIO()
        if keep_png:
            if img.mode not in ("RGBA", "LA", "P", "RGB", "L"):
                img = img.convert("RGBA")
            img.save(buf, "PNG", optimize=True)
            ext = "png"
        else:
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (0, 0, 0))
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")
            img.save(buf, "JPEG", quality=_DISPLAY_QUALITY, optimize=True)
            ext = "jpg"
        out = buf.getvalue()
        if scale >= 1.0 and len(out) >= len(content):
            return content, orig_ext
        return out, ext
    except Exception as e:
        logger.debug("[CACHE] Could not shrink %s image: %s", kind, e)
        return content, orig_ext


def shrink_render(content: bytes) -> bytes:
    """A PNG render becomes a full-size JPEG quality 90; a JPEG one is
    re-encoded at 90 when that makes it at least 10% smaller (a quality 95
    file from before v2.2.0-beta.27). Anything else is kept as it is."""
    is_png = content.startswith(b"\x89PNG")
    is_jpeg = content[:3] == b"\xff\xd8\xff"
    if not (is_png or is_jpeg):
        return content
    try:
        from PIL import Image
        img = _open(content)
        if is_jpeg:
            q = jpeg_quality(img)
            if q is None or q <= _RENDER_QUALITY + 1:
                return content
        extra = {}
        if img.info.get("icc_profile"):
            extra["icc_profile"] = img.info["icc_profile"]
        if img.info.get("exif"):
            extra["exif"] = img.info["exif"]
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (0, 0, 0))
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=_RENDER_QUALITY, subsampling=0, optimize=True, **extra)
        out = buf.getvalue()
        if is_jpeg and len(out) > len(content) * _REENCODE_GAIN:
            return content
        return out if len(out) < len(content) else content
    except Exception as e:
        logger.debug("[CACHE] Could not convert a render to JPEG: %s", e)
        return content


def _ext_of(content: bytes) -> str:
    if content.startswith(b"\x89PNG"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return "jpg"


def write_display(cache_dir: Path, stem: str, content: bytes, kind: str) -> Optional[Path]:
    """Write a shrunk display image as {stem}.{ext}, removing the same item's
    file under any other extension (it would otherwise be found first)."""
    data, ext = shrink_display(content, kind)
    target = cache_dir / f"{stem}.{ext}"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        for other in ("jpg", "jpeg", "png", "webp"):
            if other != ext:
                stale = cache_dir / f"{stem}.{other}"
                if stale.exists():
                    try:
                        stale.unlink()
                    except OSError:
                        pass
        return target
    except Exception as e:
        logger.debug("[CACHE] Failed to write %s cache for %s: %s", kind, stem, e)
        return None


# ---------------------------------------------------------------------------
# One-time pass over files written before this
# ---------------------------------------------------------------------------

_MARKER = "cache_shrink_v1"
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _cache_root() -> Path:
    return Path(settings.CONFIG_DIR) / "cache"


def _shrink_dir(folder: Path, kind: Optional[str]) -> Tuple[int, int, int]:
    """(files changed, bytes before, bytes after). kind None = a resend cache."""
    changed = before = after = 0
    if not folder.is_dir():
        return 0, 0, 0
    for path in list(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in _IMAGE_EXTS:
            continue
        try:
            content = path.read_bytes()
            stat = path.stat()
            if kind is None:
                data, ext = shrink_render(content), path.suffix.lstrip(".")
            else:
                data, ext = shrink_display(content, kind)
            if len(data) >= len(content):
                continue
            target = path.with_suffix(f".{ext}") if kind is not None else path
            tmp = target.with_suffix(target.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
            # Same modification time: cache-busting URLs and thumbnails stay valid.
            os.utime(target, (stat.st_atime, stat.st_mtime))
            if target != path and path.exists():
                path.unlink()
            changed += 1
            before += len(content)
            after += len(data)
        except Exception as e:
            logger.debug("[CACHE] Could not shrink %s: %s", path, e)
    return changed, before, after


def shrink_existing(force: bool = False) -> dict:
    """Shrink every cached image written before this change. Runs once per
    database (recorded in applied_migrations after it finishes); safe to
    interrupt, since already-small files are skipped on the next run."""
    from . import database as db
    if not force:
        try:
            with db.get_db() as conn:
                if conn.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (_MARKER,)).fetchone():
                    return {"skipped": True}
        except Exception:
            pass
    root = _cache_root()
    folders = [
        ("posters", "poster"), ("backdrops", "backdrop"), ("square_art", "square_art"),
        ("thumb_art", "thumb_art"), ("logos", "logo"),
        ("poster_renders", None), ("poster_renders_by_tmdb", None),
    ]
    totals = {"files": 0, "before": 0, "after": 0}
    for name, kind in folders:
        changed, before, after = _shrink_dir(root / name, kind)
        if changed:
            logger.info("[CACHE] Shrank %d file(s) in cache/%s: %.0f MB -> %.0f MB",
                        changed, name, before / 1e6, after / 1e6)
        totals["files"] += changed
        totals["before"] += before
        totals["after"] += after
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (_MARKER,))
            conn.commit()
    except Exception:
        pass
    if totals["files"]:
        logger.info("[CACHE] Image caches shrunk: %d file(s), %.1f GB freed",
                    totals["files"], (totals["before"] - totals["after"]) / 1e9)
    return totals


_SENT_MARKER = "drift_sent_shrink_v1"


def shrink_sent_copies(force: bool = False) -> dict:
    """Once: shrink the logo/backdrop copies kept in cache/drift_sent (full
    size until now). They are named {server}__{key}.logo / .backdrop."""
    from . import database as db
    if not force:
        try:
            with db.get_db() as conn:
                if conn.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (_SENT_MARKER,)).fetchone():
                    return {"skipped": True}
        except Exception:
            pass
    from .kept_files import originals_dir
    folder = originals_dir("drift_sent")
    changed = before = after = 0
    if folder.is_dir():
        for path in list(folder.iterdir()):
            kind = {".logo": "sent_logo", ".backdrop": "sent_backdrop"}.get(path.suffix.lower())
            if not kind or not path.is_file():
                continue
            try:
                content = path.read_bytes()
                stat = path.stat()
                data, _ext = shrink_display(content, kind)
                if len(data) >= len(content):
                    continue
                tmp = path.with_name(path.name + ".tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
                os.utime(path, (stat.st_atime, stat.st_mtime))
                changed += 1
                before += len(content)
                after += len(data)
            except Exception as e:
                logger.debug("[CACHE] Could not shrink %s: %s", path, e)
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (_SENT_MARKER,))
            conn.commit()
    except Exception:
        pass
    if changed:
        logger.info("[CACHE] Shrank %d kept sent copy(ies): %.0f MB -> %.0f MB", changed, before / 1e6, after / 1e6)
    return {"files": changed, "before": before, "after": after}


# ---------------------------------------------------------------------------
# v2.2.0-beta.27: resend copies at quality 90 and kept once, title card bases
# kept once for every server
# ---------------------------------------------------------------------------

_RENDERS_MARKER = "render_cache_q90_links_v1"   # re-encoded at 90 (and linked, if links work)
_RENDER_LINKS_MARKER = "render_cache_links_v1"   # identical copies linked (only where links work)
_CARD_BASE_MARKER = "title_card_base_shared_v1"


def _done(marker: str) -> bool:
    from . import database as db
    try:
        with db.get_db() as conn:
            return bool(conn.execute("SELECT 1 FROM applied_migrations WHERE name = ?", (marker,)).fetchone())
    except Exception:
        return False


def _mark(marker: str) -> None:
    from . import database as db
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO applied_migrations (name) VALUES (?)", (marker,))
            conn.commit()
    except Exception:
        pass


def _same_file(path: Path, st: os.stat_result) -> bool:
    """`path` is still the file `st` was read from (no send replaced it since)."""
    try:
        now = path.stat()
    except OSError:
        return False
    return (now.st_ino, now.st_dev, now.st_mtime_ns, now.st_size) == (st.st_ino, st.st_dev, st.st_mtime_ns, st.st_size)


def _replace_checked(path: Path, st: os.stat_result, make_tmp) -> bool:
    """Put make_tmp(tmp) in place of `path` unless a send replaced `path`
    after `st` was read. Returns whether it did."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.relink.tmp")
    try:
        if tmp.exists():
            tmp.unlink()
        make_tmp(tmp)
        if not _same_file(path, st):
            return False
        os.replace(tmp, path)
        return True
    except OSError as e:
        logger.debug("[CACHE] Could not replace %s: %s", path, e)
        return False
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def shrink_and_link_renders(force: bool = False) -> dict:
    """Once: re-encode the resend copies (cache/poster_renders and
    cache/poster_renders_by_tmdb) at quality 90, and make identical copies one
    file. A copy a send replaces while this runs is left alone. Where the disk
    can't make hard links, every copy is re-encoded on its own and the linking
    is tried again on a later start (links_work), in case they are turned on."""
    import hashlib
    from . import shared_files
    root = _cache_root()
    links = shared_files.links_work(root / "poster_renders", root / "poster_renders_by_tmdb")
    reencode = force or not _done(_RENDERS_MARKER)
    link = links and (force or not _done(_RENDER_LINKS_MARKER))
    if not reencode and not link:
        return {"skipped": True}
    groups: dict = {}
    seen = set()
    before = 0
    for name in ("poster_renders", "poster_renders_by_tmdb"):
        folder = root / name
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            try:
                if not path.is_file() or path.suffix.lower() not in _IMAGE_EXTS:
                    continue
                st = path.stat()
                inode = (st.st_dev, st.st_ino)
                if inode in seen:
                    continue  # already a link to a copy listed earlier
                seen.add(inode)
                before += st.st_size
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                groups.setdefault(digest, []).append((path, st))
            except OSError:
                continue
    linked = reencoded = 0

    def _reencode(path: Path, st: os.stat_result) -> os.stat_result:
        try:
            content = path.read_bytes()
        except OSError:
            return st
        data = shrink_render(content)
        if len(data) >= len(content):
            return st
        nonlocal reencoded
        if _replace_checked(path, st, lambda tmp, data=data: tmp.write_bytes(data)):
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
            reencoded += 1
            try:
                return path.stat()
            except OSError:
                return st
        return st

    for items in groups.values():
        keeper, kst = items[0]
        if reencode:
            kst = _reencode(keeper, kst)
        if link:
            for other, ost in items[1:]:
                if _replace_checked(other, ost, lambda tmp: os.link(keeper, tmp)):
                    linked += 1
        elif reencode:
            for other, ost in items[1:]:
                _reencode(other, ost)
    after = 0
    seen.clear()
    for name in ("poster_renders", "poster_renders_by_tmdb"):
        folder = root / name
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            try:
                st = path.stat()
                if path.is_file() and (st.st_dev, st.st_ino) not in seen:
                    seen.add((st.st_dev, st.st_ino))
                    after += st.st_size
            except OSError:
                pass
    _mark(_RENDERS_MARKER)
    if links:
        _mark(_RENDER_LINKS_MARKER)
    logger.info("[CACHE] Resend copies: %d re-encoded at quality %d, %d identical copies now share one file%s: "
                "%.2f GB -> %.2f GB", reencoded, _RENDER_QUALITY, linked,
                "" if links else " (hard links don't work on this disk)", before / 1e9, after / 1e9)
    return {"reencoded": reencoded, "linked": linked, "before": before, "after": after}


def share_title_card_bases(force: bool = False) -> dict:
    """Once: identical title card clean copies (the same card on two servers)
    become one file (backend/shared_files.py). Thumb art's too."""
    from . import shared_files
    if not force and _done(_CARD_BASE_MARKER):
        return {"skipped": True}
    total_n = total_freed = 0
    no_links = False
    from .kept_files import originals_dir
    for name in ("title_card_base", "thumb_base"):
        folder = originals_dir(name)
        if not folder.is_dir():
            continue
        result = shared_files.share_existing(folder)
        if result is None:
            no_links = True  # tried again next start, in case hard links are turned on
            continue
        n, freed = result
        total_n += n
        total_freed += freed
        logger.info("[CACHE] %s: %d file(s) now share an identical copy, %.2f GB freed",
                    name, n, freed / 1e9)
    if no_links:
        return {"files": total_n, "freed": total_freed, "no_links": True}
    _mark(_CARD_BASE_MARKER)
    return {"files": total_n, "freed": total_freed}


_HISTORY_MARKER = "history_thumbnails_300_v1"


def shrink_history_thumbnails(force: bool = False) -> dict:
    """Once (v2.2.0-beta.28): History thumbnails wider than 300px become 300px
    JPEG quality 75, under the same name (the rows point at it)."""
    if not force and _done(_HISTORY_MARKER):
        return {"skipped": True}
    from PIL import Image
    from . import database as db
    folder = _cache_root() / "history_thumbnails"
    width, quality = db.HISTORY_THUMB_WIDTH, db.HISTORY_THUMB_QUALITY
    changed = before = after = 0
    if folder.is_dir():
        for path in list(folder.iterdir()):
            try:
                if not path.is_file() or path.suffix.lower() not in _IMAGE_EXTS or path.name.startswith("card_"):
                    continue
                st = path.stat()
                content = path.read_bytes()
                img = _open(content)
                if img.width <= width:
                    continue
                img = img.resize((width, max(1, round(img.height * width / img.width))), Image.LANCZOS)
                buf = io.BytesIO()
                img.convert("RGB").save(buf, "JPEG", quality=quality)
                data = buf.getvalue()
                if len(data) >= len(content):
                    continue
                if _replace_checked(path, st, lambda tmp, data=data: tmp.write_bytes(data)):
                    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
                    changed += 1
                    before += len(content)
                    after += len(data)
            except Exception as e:
                logger.debug("[CACHE] Could not shrink %s: %s", path, e)
    _mark(_HISTORY_MARKER)
    if changed:
        logger.info("[CACHE] Shrank %d History thumbnail(s): %.0f MB -> %.0f MB", changed, before / 1e6, after / 1e6)
    return {"files": changed, "before": before, "after": after}


def start_shrink_existing() -> None:
    def _run():
        shrink_existing()
        shrink_sent_copies()
        for step in (shrink_and_link_renders, share_title_card_bases, shrink_history_thumbnails):
            try:
                step()
            except Exception as e:
                logger.warning("[CACHE] %s stopped: %s", step.__name__, e)
    threading.Thread(target=_run, name="cache-shrink", daemon=True).start()
