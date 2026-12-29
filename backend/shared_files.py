"""One file on disk for identical images in a cache folder (v2.2.0-beta.27).

The title card clean copies (cache/title_card_base, and cache/thumb_base for
thumbnail overlays) are kept per server and episode, so a show on Plex and
Jellyfin with the same card had two identical files. They are now hard links
to one file in the folder's _shared/ folder, named by the image's SHA-256:

    cache/title_card_base/plex-1__123.jpg    -> same file as
    cache/title_card_base/jellyfin-x__abc.jpg -> _shared/<sha256>.jpg

Every reader keeps reading the per-episode name, as before. Writers always
replace a file (never write into one), so changing one episode's copy never
changes another's. A file in _shared/ that no episode links to any more (link
count 1) is removed when its last episode copy goes (release()), or by
prune(). On a disk that can't make hard links the copies are written as
plain files, as before.

Note: file managers that add up file sizes count every link, so a folder can
look as big as before; `du` counts each file once.
"""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

from .config import logger

SHARED = "_shared"
_NO_LINKS: Dict[str, bool] = {}  # folder -> hard links failed there once
_lock = threading.Lock()


def shared_dir(folder: Path) -> Path:
    d = Path(folder) / SHARED
    d.mkdir(parents=True, exist_ok=True)
    return d


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _blob(folder: Path, data: bytes, ext: str) -> Path:
    return Path(folder) / SHARED / f"{_digest(data)}{ext}"


def _tmp(path: Path) -> Path:
    return path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")


def _plain_write(path: Path, data: bytes) -> None:
    tmp = _tmp(path)
    try:
        tmp.write_bytes(bytes(data))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _drop_if_unused(blob: Optional[Path]) -> None:
    if blob is None:
        return
    try:
        if blob.stat().st_nlink <= 1:
            blob.unlink()
    except OSError:
        pass


def _shared_twin(path: Path) -> Optional[Path]:
    """The _shared/ file this episode copy is a link to, when the copy is its
    only other link (so the shared file is unused once the copy goes)."""
    try:
        st = path.stat()
    except OSError:
        return None
    if st.st_nlink != 2:
        return None
    try:
        blob = path.parent / SHARED / f"{_digest(path.read_bytes())}{path.suffix}"
        bst = blob.stat()
        return blob if (bst.st_ino, bst.st_dev) == (st.st_ino, st.st_dev) else None
    except OSError:
        return None


def release(path: Optional[Path]) -> None:
    """Remove an episode copy, and its shared file when nothing else uses it."""
    if path is None:
        return
    twin = _shared_twin(path)
    try:
        path.unlink()
    except OSError:
        return
    _drop_if_unused(twin)


def write(path: Path, data: bytes) -> None:
    """Write `data` as `path`, sharing one file with every identical copy in
    the same folder. Replaces `path` (and frees the shared file it used if
    nothing else uses it)."""
    path = Path(path)
    folder = path.parent
    folder.mkdir(parents=True, exist_ok=True)
    old_twin = _shared_twin(path) if path.exists() else None
    if _NO_LINKS.get(str(folder)):
        _plain_write(path, data)
        _drop_if_unused(old_twin)
        return
    blob = _blob(folder, data, path.suffix)
    try:
        with _lock:
            if not blob.exists():
                shared_dir(folder)
                _plain_write(blob, data)
            tmp = _tmp(path)
            if tmp.exists():
                tmp.unlink()
            os.link(blob, tmp)
        os.replace(tmp, path)
    except OSError as e:
        logger.info("[CACHE] Hard links don't work in %s (%s); its copies are kept as separate files", folder, e)
        _NO_LINKS[str(folder)] = True
        _plain_write(path, data)
        _drop_if_unused(blob)
    if old_twin is not None and old_twin != blob:
        _drop_if_unused(old_twin)


def prune(folder: Path) -> int:
    """Remove shared files no episode copy links to any more. Returns how many."""
    d = Path(folder) / SHARED
    n = 0
    if not d.is_dir():
        return 0
    for f in d.iterdir():
        try:
            if f.is_file() and not f.name.endswith(".tmp") and f.stat().st_nlink <= 1:
                f.unlink()
                n += 1
        except OSError:
            pass
    return n


def share_existing(folder: Path) -> Tuple[int, int]:
    """Turn identical files already in `folder` into links to one shared file.
    Returns (files that now share another's file, bytes freed). Safe to stop
    half way: already-shared files are skipped next time."""
    folder = Path(folder)
    if not folder.is_dir():
        return 0, 0
    shared_n = freed = 0
    sd = shared_dir(folder)
    for path in list(folder.iterdir()):
        try:
            if not path.is_file() or path.name.endswith(".tmp"):
                continue
            st = path.stat()
            data = path.read_bytes()
            blob = sd / f"{_digest(data)}{path.suffix}"
            if not blob.exists():
                os.link(path, blob)  # this copy becomes the shared one: nothing written
                continue
            bst = blob.stat()
            if (bst.st_ino, bst.st_dev) == (st.st_ino, st.st_dev):
                continue
            tmp = _tmp(path)
            if tmp.exists():
                tmp.unlink()
            os.link(blob, tmp)
            now = path.stat()
            if (now.st_ino, now.st_mtime_ns, now.st_size) != (st.st_ino, st.st_mtime_ns, st.st_size):
                tmp.unlink()  # replaced while this ran: its new copy stays
                continue
            os.replace(tmp, path)
            if st.st_nlink <= 1:
                shared_n += 1
                freed += st.st_size
        except OSError as e:
            logger.info("[CACHE] Couldn't share identical files in %s: %s", folder, e)
            return shared_n, freed
    return shared_n, freed
