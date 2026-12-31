"""Where the files that are NOT cache live (v2.3.0-beta.15).

config/cache/ used to mix three things: display copies that are downloaded
again when missing, finished posters kept to send again, and originals that
can't be made again. Now:

* **Originals** (clean posters and title cards that overlays are drawn on, sent
  logos/backdrops for "Put back", imported posters) are in config/originals/.
  The old folder is renamed once, and a link stays at the old place so an older
  Simposter still finds them. If the rename fails, the old folder stays in use.
* **Finished posters** (poster_renders, poster_renders_by_tmdb) go to
  config/posters when a share is mapped over it (or to POSTERS_DIR). Without one
  they stay in config/cache/: files in config/posters itself would be hidden the
  day a share is mapped over them, and couldn't be moved to it.

While that share can't be written, finished posters go to config/cache/ and are
moved over later. A send that reaches the share removes the copy in the cache,
so a copy in the cache is always the newer one, and is read first.
"""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import logger, settings

# old folder in config/cache -> new one in config/originals
ORIGINALS = {
    "clean_base": "posters",
    "title_card_base": "title_cards",
    "thumb_base": "thumb_art",
    "drift_sent": "sent_art",
    "custom_posters": "imported_posters",
}
FINISHED = ("poster_renders", "poster_renders_by_tmdb")
OLD_DIR = "/posters"   # where beta.15 asked for the share; still used when one is mapped there
MOUNTS = "/proc/self/mountinfo"
_CHECK_SECONDS = 60
_MOVE_SECONDS = 1800

_lock = threading.RLock()       # an older finished poster never replaces a newer one
_placed: Dict[str, Path] = {}   # config folder and old name -> the folder in use
_state: Dict[str, Any] = {"at": 0.0, "path": None, "ok": False, "error": ""}


# --------------------------------------------------------------------------
# Originals
# --------------------------------------------------------------------------

def _is_link(p: Path) -> bool:
    return p.is_symlink()


def _merge(old: Path, new: Path) -> None:
    """Files left in the old folder go to the new one; one already there stays
    unless the old folder's is newer (an older Simposter wrote it)."""
    for src in list(old.rglob("*")):
        if not src.is_file():
            continue
        dest = new / src.relative_to(old)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or src.stat().st_mtime > dest.stat().st_mtime:
            os.replace(src, dest)
        else:
            src.unlink()
    shutil.rmtree(old)


def originals_dir(old_name: str) -> Path:
    """The folder for one kind of original, by its old name in config/cache."""
    root = Path(settings.CONFIG_DIR)
    key = f"{root}|{old_name}"
    hit = _placed.get(key)
    if hit is not None:
        hit.mkdir(parents=True, exist_ok=True)
        return hit
    with _lock:
        if key in _placed:
            return _placed[key]
        old = root / "cache" / old_name
        new = root / "originals" / ORIGINALS[old_name]
        moved = False
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            if old.is_dir() and not _is_link(old):
                if new.exists():
                    _merge(old, new)
                else:
                    os.rename(old, new)
                moved = True
                logger.info("[STORAGE] cache/%s moved to originals/%s", old_name, new.name)
            new.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            logger.warning("[STORAGE] cache/%s can't be moved to originals/ (%s); it stays in use where it is", old_name, e)
            if old.is_dir():
                # For example config/cache on a disk of its own. Tried again next start.
                _placed[key] = old
                return old
            new.mkdir(parents=True, exist_ok=True)
        try:
            if moved:
                old.symlink_to(Path("..") / "originals" / new.name, target_is_directory=True)
        except OSError:
            pass  # a disk without links: only a downgrade would miss it
        _placed[key] = new
        return new


# --------------------------------------------------------------------------
# Finished posters
# --------------------------------------------------------------------------

def _mapped() -> Optional[Path]:
    given = (os.environ.get("POSTERS_DIR") or "").strip()
    if given:
        return Path(given)
    for p in (Path(settings.CONFIG_DIR) / "posters", Path(OLD_DIR)):
        if _has_share(p):
            return p
    return None


def _has_share(p: Path) -> bool:
    """Is something mapped over this folder? A link to another place counts.
    os.path.ismount() misses a folder mapped from the same disk, so the list of
    mounts is asked first."""
    if p.is_symlink():
        return True
    try:
        with open(MOUNTS, encoding="utf-8", errors="replace") as f:
            points = {line.split(" ")[4].replace("\\040", " ") for line in f if line.count(" ") > 4}
        return os.path.realpath(p) in points
    except OSError:
        return os.path.ismount(p)


def _check(path: Path) -> str:
    """'' when files can be written there, else why not."""
    if not path.is_dir():
        return "The folder isn't there."
    probe = path / f".simposter-{os.getpid()}-{threading.get_ident()}"
    try:
        probe.write_bytes(b"ok")
        probe.unlink()
        return ""
    except PermissionError:
        return "Simposter isn't allowed to write there."
    except OSError as e:
        return e.strerror or "Simposter can't write there."


def posters_folder(fresh: bool = False) -> Dict[str, Any]:
    """{path, ok, error}. path is None when no folder is mapped."""
    if not fresh and time.time() - _state["at"] < _CHECK_SECONDS:
        return {k: _state[k] for k in ("path", "ok", "error")}
    path = _mapped()
    error = _check(path) if path else ""
    ok = path is not None and not error
    if error and error != _state["error"]:
        logger.warning("[STORAGE] Finished posters can't go to %s: %s They go to config/cache until it works.", path, error)
    _state.update(at=time.time(), path=str(path) if path else None, ok=ok, error=error)
    return {"path": _state["path"], "ok": ok, "error": error}


def _failed(e: OSError) -> None:
    logger.warning("[STORAGE] Finished posters can't go to %s (%s); this one is kept in config/cache", _state["path"], e)
    _state.update(at=time.time(), ok=False, error=e.strerror or "Simposter can't write there.")


def _cache(sub: str) -> Path:
    return Path(settings.CONFIG_DIR) / "cache" / sub


def finished_dirs(sub: str) -> List[Path]:
    """Every folder finished posters of this kind can be in, newest copies first."""
    out = [_cache(sub)]
    folder = posters_folder()
    if folder["path"]:
        out.append(Path(folder["path"]) / sub)
    return out


def finished_path(sub: str, name: str) -> Path:
    """Where this finished poster is now, or where it would go."""
    dirs = finished_dirs(sub)
    for d in dirs:
        p = d / name
        if p.exists():
            return p
    return (dirs[-1] if posters_folder()["ok"] else dirs[0]) / name


def write_finished(sub: str, name: str, write) -> Path:
    """`write(path)` makes the file. Tries the mapped folder, then the cache."""
    if posters_folder()["ok"]:
        path = Path(_state["path"]) / sub / name
        try:
            # First, so that move_finished() can't put the older copy over this one.
            with _lock:
                (_cache(sub) / name).unlink(missing_ok=True)
            write(path)
            return path
        except OSError as e:
            _failed(e)
    path = _cache(sub) / name
    write(path)
    return path


def drop_finished(sub: str, name: str) -> int:
    n = 0
    with _lock:
        for d in finished_dirs(sub):
            try:
                (d / name).unlink()
                n += 1
            except FileNotFoundError:
                pass
            except OSError as e:
                logger.debug("[STORAGE] Couldn't remove %s: %s", d / name, e)
    return n


def waiting() -> int:
    """Finished posters still in the cache though a folder is mapped."""
    if not posters_folder()["path"]:
        return 0
    n = 0
    for sub in FINISHED:
        try:
            n += sum(1 for f in _cache(sub).iterdir() if f.suffix == ".jpg")
        except OSError:
            pass
    return n


def move_finished() -> int:
    """Move finished posters from the cache to the mapped folder. Each is copied,
    compared, and only then removed here. Safe to stop at any point."""
    if not posters_folder(fresh=True)["ok"]:
        return 0
    root = Path(_state["path"])
    moved, sizes = 0, 0
    linked: Dict[tuple, Path] = {}   # one file under two names stays one file there
    try:
        for sub in FINISHED:
            src_dir, dest_dir = _cache(sub), root / sub
            if not src_dir.is_dir():
                continue
            # What a poster was made with (.json) goes first: it means nothing alone.
            for src in sorted(src_dir.iterdir(), key=lambda p: p.suffix != ".json"):
                if src.suffix not in (".jpg", ".json"):
                    continue
                try:
                    st = src.stat()
                except FileNotFoundError:
                    continue
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest, tmp = dest_dir / src.name, dest_dir / f"{src.name}.moving.tmp"
                try:
                    tmp.unlink(missing_ok=True)
                    twin = linked.get((st.st_dev, st.st_ino))
                    try:
                        if twin is None:
                            raise OSError
                        os.link(twin, tmp)
                    except OSError:
                        shutil.copyfile(src, tmp)
                        if tmp.stat().st_size != st.st_size or tmp.read_bytes() != src.read_bytes():
                            raise OSError(5, "The copy differs from the original")
                    with _lock:
                        try:
                            now = src.stat()
                        except FileNotFoundError:
                            continue   # a send just put a newer one there
                        if (now.st_ino, now.st_mtime_ns) != (st.st_ino, st.st_mtime_ns):
                            continue   # replaced meanwhile: next round
                        os.replace(tmp, dest)
                        src.unlink()
                    if st.st_nlink > 1:
                        linked[(st.st_dev, st.st_ino)] = dest
                    moved += 1
                    sizes += st.st_size
                except FileNotFoundError:
                    continue
                finally:
                    tmp.unlink(missing_ok=True)
    except OSError as e:
        _failed(e)
    if moved:
        logger.info("[STORAGE] %d finished poster file(s), %.0f MB, moved from config/cache to %s", moved, sizes / 1e6, root)
    return moved


def start() -> None:
    """Move the originals out of the cache now, and finished posters to the
    mapped folder in the background, then look again every half hour."""
    for name in ORIGINALS:
        originals_dir(name)

    def _run():
        while True:
            try:
                move_finished()
            except Exception as e:
                logger.warning("[STORAGE] Moving finished posters stopped: %s", e)
            time.sleep(_MOVE_SECONDS)

    if _mapped() is not None:
        threading.Thread(target=_run, daemon=True, name="posters-move").start()
