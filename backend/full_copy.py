"""Full copies of the media servers' own artwork (v1.9.160).

The setup wizard's last step can save, before Simposter changes anything, the
artwork every library already has on its server: posters and season posters,
logos, backdrops, square art (Plex), thumb art (Jellyfin, Emby) and the
episodes' title cards. Settings -> Backup & Restore can make the same copy at
any time and restore from one: a title, a library or the whole copy.

A copy is a dated folder under config/backups/full-copies/<copy id>/ that is
written once and never overwritten by a later backup (the per-library backups
in backup.py replace their files on every run):

    copy.json                     summary: when, state, libraries, counts, bytes
    <library folder>/manifest.json   file -> {server_id, rating_key, asset_type, ...}
    <library folder>/posters/Title (Year).jpg
    <library folder>/seasons/Title (Year) - Season 01.jpg
    <library folder>/logos|backdrops|square_art|thumb_art/Title (Year).png
    <library folder>/title_cards/Title (Year)/S01E05.jpg

Files keep the exact bytes the server gave; the extension follows the image
format. Each file is recorded with the server and item it came from, so a
restore puts it back on that same item (falling back to a title/year match in
the library when the server gave the title a new id).

A run uses backup.py's progress (the corner popup, and only one backup or
restore at a time). The setup wizard's "existing titles" run (first_run.py)
waits for each library group's libraries to be copied before it changes them.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import database as db
from .config import logger, settings

LOG = "[FULL_COPY]"
ART_TYPES = ("poster", "season", "logo", "backdrop", "square_art", "thumb_art", "title_card")
_SUBDIRS = {"poster": "posters", "season": "seasons", "logo": "logos", "backdrop": "backdrops",
            "square_art": "square_art", "thumb_art": "thumb_art", "title_card": "title_cards"}
# Art slots each kind of server has (posters and season posters everywhere).
_SERVER_ART = {
    "plex": {"logo", "backdrop", "square_art", "title_card"},
    "jellyfin": {"logo", "backdrop", "thumb_art", "title_card"},
    "emby": {"logo", "backdrop", "thumb_art", "title_card"},
    "silo": {"logo", "backdrop", "title_card"},
}
# Rough sizes for the estimate (MB), from typical TMDb/Fanart art: for a library
# no full backup has yet. After that its own files are measured (_measured).
EST_MB = {"movie": 2.0, "show": 2.0, "season": 0.6, "episode": 0.3}
EST_EPISODES_PER_SEASON = 10
WORKERS = 4

_lock = threading.Lock()
_manifest_lock = threading.Lock()
# Libraries of the running (or last) copy: "server_id|library_id" -> state.
_status: Dict[str, Any] = {"state": "idle", "copy_id": None, "libraries": {}, "error": None}


# ---------------------------------------------------------------------------
# Folders and names
# ---------------------------------------------------------------------------

def root() -> Path:
    return Path(settings.CONFIG_DIR) / "backups" / "full-copies"


def _check_id(copy_id: str) -> str:
    if not copy_id or not re.fullmatch(r"[0-9A-Za-z_-]+", str(copy_id)):
        raise ValueError("unknown copy")
    return str(copy_id)


def copy_dir(copy_id: str) -> Path:
    return root() / _check_id(copy_id)


def _clean(name: Any) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(name or ""))
    return safe.strip(". ") or "unknown"


def _ext(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:3] == b"GIF":
        return "gif"
    return "jpg"


def _base_name(title: Any, year: Any) -> str:
    return f"{_clean(title)} ({year})" if year else _clean(title)


def lib_key(server_id: str, library_id: str) -> str:
    return f"{server_id}|{library_id}"


def _server_kind(server_id: str) -> str:
    try:
        from .mediux_follow import _server_type
        return _server_type(server_id) or ""
    except Exception:
        return "plex" if server_id == "plex-1" else ""


def _has_slot(kind: str, art: str) -> bool:
    if art in ("poster", "season"):
        return True
    return art in _SERVER_ART.get(kind, set())


# ---------------------------------------------------------------------------
# Libraries
# ---------------------------------------------------------------------------

def libraries() -> List[Dict[str, Any]]:
    """Every library in a library group, once: [{server_id, library_id,
    media_type, name, server}]."""
    from .media_server import get_server_label
    from .save_paths import resolve_library_label
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for g in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        media_type = "tv" if g.get("mediaType") == "tv" else "movie"
        for m in g.get("members") or []:
            sid, lid = m.get("serverId"), m.get("libraryId")
            if not sid or not lid or lib_key(sid, str(lid)) in seen:
                continue
            seen.add(lib_key(sid, str(lid)))
            try:
                name = resolve_library_label(str(lid), keep_raw_id=True)
            except Exception:
                name = str(lid)
            try:
                server = get_server_label(sid)
            except Exception:
                server = sid
            out.append({"server_id": sid, "library_id": str(lid), "media_type": media_type,
                        "name": name or str(lid), "server": server or sid, "group_id": g.get("id")})
    return out


def _items(lib: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = (db.get_cached_tv_shows(library_id=lib["library_id"]) if lib["media_type"] == "tv"
            else db.get_cached_movies(library_id=lib["library_id"]))
    sid = lib["server_id"]
    return [r for r in rows or [] if (r.get("server_id") or "plex-1") == sid and r.get("rating_key")]


@lru_cache(maxsize=64)
def _manifest_sizes(path: str, _mtime: float) -> Dict[str, Tuple[int, int]]:
    """What one library of a copy holds: kind -> (bytes, how many). "title" is a
    title's own art, counted per title; "season" its season posters, counted per
    season; "cards" its title cards, counted per season that has them."""
    size = {"title": 0, "season": 0, "cards": 0}
    seen: Dict[str, set] = {k: set() for k in size}
    for e in (_read_json(Path(path)).get("files") or {}).values():
        kind = {"season": "season", "title_card": "cards"}.get(str(e.get("asset_type")), "title")
        size[kind] += int(e.get("size") or 0)
        seen[kind].add((str(e.get("show_key") or e.get("rating_key")),
                        e.get("season_index") if kind != "title" else None))
    return {k: (size[k], len(seen[k])) for k in size}


def _measured() -> Dict[str, Dict[str, float]]:
    """Library key -> MB per title, per season poster and of title cards per
    season, each from the newest copy that has them. Sizes per piece, so a copy
    of 2 shows also tells what 40 take. The files are measured because a copy
    takes them as the server has them: Settings' image quality is only for
    files saved locally, while posters Simposter sends are lossless PNGs."""
    out: Dict[str, Dict[str, float]] = {}
    for info in list_copies():  # newest first
        for row in info.get("libraries") or []:
            if row.get("state") != "done":
                continue
            path = copy_dir(info["id"]) / str(row.get("folder") or "") / "manifest.json"
            try:
                sizes = _manifest_sizes(str(path), path.stat().st_mtime)
            except OSError:
                continue
            got = out.setdefault(str(row.get("key")), {})
            for kind, (size, n) in sizes.items():
                if n:
                    got.setdefault(kind, size / 1048576 / n)
    return out


def estimate(include_title_cards: bool = True) -> Dict[str, Any]:
    """Titles per library from the scan cache, and a size in MB: from the
    library's last full backup, or a rough one when it has none."""
    libs = []
    try:
        measured = _measured()
    except Exception as e:
        logger.debug("%s Couldn't measure the earlier copies: %s", LOG, e)
        measured = {}
    total_mb = 0.0
    for lib in libraries():
        items = _items(lib)
        seasons = sum(len(i.get("seasons") or []) for i in items) if lib["media_type"] == "tv" else 0
        real = measured.get(lib_key(lib["server_id"], lib["library_id"])) or {}
        mb = (len(items) * real.get("title", EST_MB["movie" if lib["media_type"] == "movie" else "show"])
              + seasons * real.get("season", EST_MB["season"]))
        cards_mb = seasons * real.get("cards", EST_EPISODES_PER_SEASON * EST_MB["episode"])
        if include_title_cards:
            mb += cards_mb
        total_mb += mb
        libs.append({**lib, "titles": len(items), "seasons": seasons, "mb": round(mb), "title_cards_mb": round(cards_mb)})
    try:
        free_mb = shutil.disk_usage(Path(settings.CONFIG_DIR)).free / 1048576
    except OSError:
        free_mb = None
    return {"libraries": libs, "mb": round(total_mb), "free_mb": round(free_mb) if free_mb is not None else None,
            "scanned": any(l["titles"] for l in libs)}


# ---------------------------------------------------------------------------
# Copy summaries
# ---------------------------------------------------------------------------

def _read_json(p: Path) -> Dict[str, Any]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_json(p: Path, data: Dict[str, Any]) -> None:
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def list_copies() -> List[Dict[str, Any]]:
    out = []
    if not root().is_dir():
        return out
    for d in sorted(root().iterdir(), reverse=True):
        if d.is_dir() and (d / "copy.json").is_file():
            info = _read_json(d / "copy.json")
            if info.get("id") == d.name:
                out.append(info)
    return out


def mark_interrupted() -> List[Dict[str, Any]]:
    """At startup (v1.9.166): a copy still marked as running was cut off when
    Simposter stopped. Say so, so it no longer looks unfinished and can be
    deleted; the libraries it finished can still be restored. Returns those
    copies. Never raises."""
    out = []
    try:
        for info in list_copies():
            if info.get("state") != "running":
                continue
            info.update(state="error", error="Simposter restarted while it was being made")
            _write_json(copy_dir(info["id"]) / "copy.json", info)
            logger.warning("%s Copy %s was cut off by a restart", LOG, info["id"])
            out.append(info)
    except Exception as e:
        logger.warning("%s Couldn't check for copies cut off by a restart: %s", LOG, e)
    return out


def get_copy(copy_id: str) -> Optional[Dict[str, Any]]:
    p = copy_dir(copy_id) / "copy.json"
    return _read_json(p) if p.is_file() else None


def delete_copy(copy_id: str) -> bool:
    d = copy_dir(copy_id)
    with _lock:
        if _status.get("state") == "running" and _status.get("copy_id") == copy_id:
            raise RuntimeError("this copy is still being made")
    if not d.is_dir():
        return False
    shutil.rmtree(d)
    return True


# ---------------------------------------------------------------------------
# Making a copy
# ---------------------------------------------------------------------------

def status() -> Dict[str, Any]:
    with _lock:
        return {**_status, "libraries": {k: dict(v) for k, v in _status["libraries"].items()}}


def pending(pairs: Iterable[Tuple[str, str]]) -> bool:
    """Is a running copy still to finish one of these libraries?"""
    with _lock:
        if _status.get("state") != "running":
            return False
        libs = _status["libraries"]
        return any(libs.get(lib_key(s, str(l)), {}).get("state") in ("queued", "running") for s, l in pairs)


def failed_titles(copy_id: str, pairs: Iterable[Tuple[str, str]]) -> Optional[List[Dict[str, Any]]]:
    """The titles in these libraries whose posters this copy couldn't save
    (v1.9.165). None when the copy didn't finish every one of the libraries,
    so nothing in them may be changed. Read from the copy itself: another copy
    may have been started since."""
    try:
        info = get_copy(copy_id) or {}
    except ValueError:
        return None
    rows = {r.get("key"): r for r in info.get("libraries") or [] if r.get("state") == "done"}
    out: List[Dict[str, Any]] = []
    for s, l in pairs:
        row = rows.get(lib_key(s, str(l)))
        if not row:
            return None
        manifest = _read_json(copy_dir(copy_id) / str(row.get("folder") or "") / "manifest.json")
        if "files" not in manifest:
            return None
        out.extend(f for f in manifest.get("failed") or [] if f.get("hold"))
    return out


def covered(pairs: Iterable[Tuple[str, str]]) -> Optional[bool]:
    """None when the last copy didn't include these libraries (no copy was
    asked for), True when it finished all of them, False otherwise."""
    with _lock:
        libs = _status["libraries"]
        rows = [libs.get(lib_key(s, str(l))) for s, l in pairs]
    rows = [r for r in rows if r is not None]
    if not rows:
        return None
    return all(r.get("state") == "done" for r in rows)


def wait_for(pairs: List[Tuple[str, str]], timeout: float, poll: float = 3.0) -> bool:
    """Wait until a running copy has done these libraries. False on timeout."""
    deadline = time.time() + timeout
    while pending(pairs):
        if time.time() > deadline:
            return False
        time.sleep(poll)
    return True


class _Library:
    """One library being copied: its folder, manifest and counters."""

    def __init__(self, base: Path, lib: Dict[str, Any], kind: str):
        self.lib = lib
        self.kind = kind
        label = f"{lib['name']} ({lib['server']})"
        self.folder = _clean(label)
        n = 2
        while (base / self.folder).exists():
            self.folder = _clean(f"{label} {n}")
            n += 1
        self.dir = base / self.folder
        self.dir.mkdir(parents=True)
        self.manifest: Dict[str, Dict[str, Any]] = {}
        self.files = 0
        self.bytes = 0
        self.failed = 0
        self.failed_items: Dict[str, Dict[str, Any]] = {}
        self.no_poster = 0

    def save(self, art: str, stem: str, data: bytes, entry: Dict[str, Any], sub: Optional[str] = None) -> None:
        """Write one file. Never overwrites: a clash gets the item id added."""
        d = self.dir / _SUBDIRS[art]
        if sub:
            d = d / _clean(sub)
        ext = _ext(data)
        with _manifest_lock:
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{stem}.{ext}"
            if p.exists():
                p = d / f"{stem} [{_clean(entry.get('rating_key'))}].{ext}"
            if p.exists():
                return
            p.write_bytes(data)
            rel = p.relative_to(self.dir).as_posix()
            self.manifest[rel] = {**entry, "asset_type": art, "server_id": self.lib["server_id"],
                                  "library_id": self.lib["library_id"], "media_type": self.lib["media_type"],
                                  "size": len(data)}
            self.files += 1
            self.bytes += len(data)

    def fail(self, item: Dict[str, Any], art: str = "poster") -> None:
        """Some of this title's art couldn't be saved. Counted once per title.
        "hold": art the existing-titles run could replace, so it leaves the title alone."""
        with _manifest_lock:
            row = self.failed_items.setdefault(str(item.get("rating_key")), {
                **{k: item.get(k) for k in ("rating_key", "title", "year", "tmdb_id", "tvdb_id")}, "hold": False})
            row["hold"] = row["hold"] or art in ("poster", "season", "logo")
            self.failed = len(self.failed_items)

    def missing_poster(self) -> None:
        with _manifest_lock:
            self.no_poster += 1

    def write_manifest(self) -> None:
        with _manifest_lock:
            _write_json(self.dir / "manifest.json", {"library": self.lib, "files": self.manifest,
                                                     "failed": list(self.failed_items.values())})


def _download(server_id: str, item_id: str, art: str) -> Optional[bytes]:
    """The image, or None when the item has none. Raises when it couldn't be
    read, so a server that doesn't answer isn't taken for missing art (v1.9.165)."""
    from .media_server import get_client, ImageType
    client = get_client(server_id)
    if client is None:
        raise RuntimeError(f"server {server_id} isn't set up or is switched off")
    image_type = {"poster": ImageType.POSTER, "season": ImageType.POSTER, "logo": ImageType.LOGO,
                  "backdrop": ImageType.BACKDROP, "square_art": ImageType.SQUARE_ART,
                  "thumb_art": ImageType.THUMB_ART}[art]
    try:
        read = getattr(client, "read_image", None) or client.download_image
        return read(str(item_id), image_type) or None
    except NotImplementedError:
        return None


def _copy_item(state: _Library, item: Dict[str, Any], title_cards: bool) -> None:
    from .api import backup as backup_api
    from . import title_cards as tc
    sid = state.lib["server_id"]
    key = str(item.get("rating_key"))
    title, year = item.get("title") or "Unknown", item.get("year")
    base = _base_name(title, year)
    entry = {"rating_key": key, "title": title, "year": year}

    for art in ("poster", "logo", "backdrop", "square_art", "thumb_art"):
        if not _has_slot(state.kind, art):
            continue
        try:
            data = _download(sid, key, art)
        except Exception as e:
            logger.debug("%s %s of %s failed: %s", LOG, art, key, e)
            state.fail(item, art)
            continue
        if data:
            state.save(art, base, data, entry)
        elif art == "poster":
            state.missing_poster()  # nothing to save, so nothing is lost

    if state.lib["media_type"] != "tv":
        return
    try:
        seasons = backup_api._get_show_seasons(key) if sid == "plex-1" else _seasons(sid, key)
    except Exception:
        seasons = []
    if not seasons and item.get("seasons"):
        state.fail(item)  # the scan saw seasons, so the list couldn't be read
    for s in seasons:
        try:
            data = _download(sid, s["key"], "season")
        except Exception as e:
            logger.debug("%s season %s of %s failed: %s", LOG, s.get("index"), key, e)
            state.fail(item)
            continue
        if data:
            state.save("season", f"{base} - Season {int(s['index']):02d}", data,
                       {**entry, "rating_key": str(s["key"]), "show_key": key, "season_index": int(s["index"])})
    if not title_cards or not _has_slot(state.kind, "title_card"):
        return
    try:
        eps = tc.episodes(sid, key, refresh=True)
    except Exception as e:
        logger.debug("%s episodes of %s failed: %s", LOG, key, e)
        state.fail(item, "title_card")
        return
    for ep in eps:
        try:
            data = tc.download(state.kind, sid, str(ep["key"]), strict=True)
        except Exception as e:
            logger.debug("%s title card %s of %s failed: %s", LOG, ep.get("key"), key, e)
            state.fail(item, "title_card")
            continue
        if data:
            state.save("title_card", f"S{int(ep['season']):02d}E{int(ep['episode']):02d}", data,
                       {**entry, "rating_key": str(ep["key"]), "show_key": key,
                        "season_index": int(ep["season"]), "episode": int(ep["episode"]),
                        "episode_title": ep.get("title") or ""}, sub=base)


def _seasons(server_id: str, show_key: str) -> List[Dict[str, Any]]:
    from .media_server import get_client
    client = get_client(server_id)
    if client is None or not hasattr(client, "list_seasons"):
        return []
    out = []
    for s in client.list_seasons(show_key) or []:
        idx = s.get("index") if s.get("index") is not None else s.get("season_index")
        k = s.get("key") or s.get("rating_key") or s.get("id")
        if k and idx is not None:
            out.append({"key": str(k), "index": int(idx)})
    return out


def _progress(**fields) -> None:
    from .api.backup import _update_backup_status
    _update_backup_status(fields)


def _run(copy_id: str, libs: List[Dict[str, Any]], title_cards: bool, kind: str) -> None:
    base = copy_dir(copy_id)
    info = _read_json(base / "copy.json")
    totals = {"files": 0, "bytes": 0, "failed": 0}
    processed = 0
    try:
        if kind == "setup":
            # The wizard's own library scan fills the title lists.
            from .first_run import _wait_idle
            _progress(current_step="Waiting for the library scan to finish…")
            _wait_idle("scan")
        lib_items = [(lib, _items(lib)) for lib in libs]
        total = sum(len(items) for _, items in lib_items)
        _progress(total=total, processed=0)
        for lib, items in lib_items:
            k = lib_key(lib["server_id"], lib["library_id"])
            with _lock:
                _status["libraries"][k]["state"] = "running"
            state = _Library(base, lib, _server_kind(lib["server_id"]))
            label = f"{lib['name']} ({lib['server']})"
            done = 0

            def one(item, state=state):
                try:
                    _copy_item(state, item, title_cards)
                except Exception as e:
                    logger.debug("%s %s failed: %s", LOG, item.get("rating_key"), e)
                    state.fail(item)
                return item

            with ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="full-copy") as pool:
                for item in pool.map(one, items):
                    done += 1
                    _progress(processed=processed + done, current_movie=item.get("title") or "",
                              current_step=f"Backing up {label} ({done}/{len(items)})")
            processed += len(items)
            state.write_manifest()
            for t in totals:
                totals[t] += getattr(state, t)
            row = {"key": k, **lib, "folder": state.folder, "titles": len(items), "files": state.files,
                   "bytes": state.bytes, "failed": state.failed, "no_poster": state.no_poster, "state": "done"}
            info["libraries"] = [r for r in info.get("libraries") or [] if r.get("key") != k] + [row]
            info.update(totals)
            _write_json(base / "copy.json", info)
            with _lock:
                _status["libraries"][k].update(state="done", files=state.files, failed=state.failed)
            logger.info("%s %s: %d file(s), %.0f MB, %d title(s) without a poster", LOG, label,
                        state.files, state.bytes / 1048576, state.no_poster)
            if state.failed:
                logger.warning("%s %s: the artwork of %d of %d title(s) couldn't be saved in full", LOG, label,
                               state.failed, len(items))
        info.update(state="done", finished_at=datetime.now().isoformat(timespec="seconds"), **totals)
        _write_json(base / "copy.json", info)
        with _lock:
            _status.update(state="done")
        _progress(state="done", processed=processed, total=processed, current_movie="",
                  current_step=f"Artwork backup complete: {totals['files']} files, {totals['bytes'] / 1048576:.0f} MB"
                  + (f". Not saved in full: {totals['failed']} title{'' if totals['failed'] == 1 else 's'}"
                     if totals["failed"] else ""),
                  finished_at=time.time())
    except Exception as e:
        logger.error("%s Stopped: %s", LOG, e, exc_info=True)
        info.update(state="error", error=str(e), **totals)
        try:
            _write_json(base / "copy.json", info)
        except OSError:
            pass
        with _lock:
            _status.update(state="error", error=str(e))
        _progress(state="error", error=str(e), current_step="Artwork backup stopped", finished_at=time.time())


def start(title_cards: bool = True, kind: str = "manual") -> Dict[str, Any]:
    """Start a full copy in the background. Raises RuntimeError when another
    backup or restore is running, or there's no library to copy."""
    from .api.backup import backup_status, backup_status_lock
    libs = libraries()
    if not libs:
        raise RuntimeError("No libraries are set up yet.")
    copy_id = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    n = 2
    while copy_dir(copy_id).exists():
        copy_id = datetime.now().strftime("%Y-%m-%d_%H%M%S") + f"-{n}"
        n += 1
    with backup_status_lock:
        if backup_status["state"] == "running":
            raise RuntimeError("A backup or restore is already running.")
        backup_status.update({"state": "running", "total": 0, "processed": 0, "current_movie": "",
                              "current_step": "Starting the artwork backup…", "started_at": time.time(),
                              "finished_at": None, "error": None})
    base = copy_dir(copy_id)
    base.mkdir(parents=True, exist_ok=False)
    info = {"id": copy_id, "kind": kind, "created_at": datetime.now().isoformat(timespec="seconds"),
            "finished_at": None, "state": "running", "title_cards": bool(title_cards),
            "libraries": [], "files": 0, "bytes": 0, "failed": 0}
    _write_json(base / "copy.json", info)
    with _lock:
        _status.update(state="running", copy_id=copy_id, error=None,
                       libraries={lib_key(l["server_id"], l["library_id"]): {"state": "queued", "name": l["name"]}
                                  for l in libs})
    threading.Thread(target=_run, args=(copy_id, libs, bool(title_cards), kind), name="full-copy", daemon=True).start()
    logger.info("%s Started copy %s of %d librar%s (title cards: %s)", LOG, copy_id, len(libs),
                "y" if len(libs) == 1 else "ies", "yes" if title_cards else "no")
    return {"copy_id": copy_id, "libraries": len(libs)}


# ---------------------------------------------------------------------------
# Browsing and restoring
# ---------------------------------------------------------------------------

def _library_rows(copy_id: str) -> List[Tuple[Dict[str, Any], Path, Dict[str, Any]]]:
    base = copy_dir(copy_id)
    out = []
    for row in (get_copy(copy_id) or {}).get("libraries") or []:
        folder = row.get("folder") or ""
        d = base / folder
        if not folder or "/" in folder or "\\" in folder or folder in (".", "..") or not d.is_dir():
            continue
        out.append((row, d, (_read_json(d / "manifest.json").get("files") or {})))
    return out


def titles(copy_id: str, library_key: str) -> List[Dict[str, Any]]:
    """The titles one library has in a copy, with which art each has."""
    out: Dict[str, Dict[str, Any]] = {}
    for row, _d, files in _library_rows(copy_id):
        if row.get("key") != library_key:
            continue
        for rel, e in files.items():
            tkey = str(e.get("show_key") or e.get("rating_key"))
            t = out.setdefault(tkey, {"key": tkey, "title": e.get("title"), "year": e.get("year"),
                                      "poster": None, "art": {}})
            t["art"][e.get("asset_type")] = t["art"].get(e.get("asset_type"), 0) + 1
            if e.get("asset_type") == "poster":
                t["poster"] = rel
    return sorted(out.values(), key=lambda t: (str(t["title"] or "").lower(), t["year"] or 0))


def file_path(copy_id: str, library_key: str, rel: str) -> Optional[Path]:
    for row, d, files in _library_rows(copy_id):
        if row.get("key") == library_key and rel in files:
            p = (d / rel).resolve()
            if p.is_file() and str(p).startswith(str(d.resolve())):
                return p
    return None


def _selected(copy_id: str, library_keys: Optional[List[str]], art_types: Optional[List[str]],
              title_keys: Optional[List[str]]) -> List[Tuple[Path, Dict[str, Any]]]:
    arts = set(art_types or ART_TYPES)
    titles_set = set(str(t) for t in title_keys) if title_keys else None
    out = []
    for row, d, files in _library_rows(copy_id):
        if library_keys and row.get("key") not in library_keys:
            continue
        for rel, e in files.items():
            if e.get("asset_type") not in arts:
                continue
            if titles_set is not None and str(e.get("show_key") or e.get("rating_key")) not in titles_set:
                continue
            p = d / rel
            if p.is_file():
                out.append((p, e))
    return out


def count_selected(copy_id: str, library_keys=None, art_types=None, title_keys=None) -> int:
    return len(_selected(copy_id, library_keys, art_types, title_keys))


def _new_key(e: Dict[str, Any]) -> Optional[str]:
    """The title's id now, when the server re-added it under a new one
    (title and year match in the same library). Top-level art only."""
    if e.get("asset_type") in ("season", "title_card"):
        return None
    rows = (db.get_cached_tv_shows(library_id=e.get("library_id")) or []) + \
           (db.get_cached_movies(library_id=e.get("library_id")) or [])
    hits = [r for r in rows if (r.get("server_id") or "plex-1") == e.get("server_id")
            and (r.get("title") or "").strip().lower() == str(e.get("title") or "").strip().lower()
            and (not e.get("year") or r.get("year") == e.get("year"))]
    return str(hits[0]["rating_key"]) if len(hits) == 1 else None


def _upload(e: Dict[str, Any], key: str, data: bytes) -> None:
    from .media_server import get_client, ImageType
    from .api.save import normalize_logo_for_plex, normalize_backdrop_for_plex
    from . import title_cards as tc
    sid = e["server_id"]
    art = e["asset_type"]
    if art == "title_card":
        tc.upload(_server_kind(sid), sid, key, data, keep_original=True)
        return
    client = get_client(sid)
    if client is None:
        raise RuntimeError(f"server {sid} isn't set up")
    ctype = {"png": "image/png", "webp": "image/webp", "gif": "image/gif"}.get(_ext(data), "image/jpeg")
    is_plex = _server_kind(sid) == "plex"
    if art == "logo":
        data, ctype = normalize_logo_for_plex(data, ctype)
    elif art in ("backdrop", "square_art", "thumb_art"):
        data, ctype = normalize_backdrop_for_plex(data, ctype, for_plex=is_plex)
    image_type = {"poster": ImageType.POSTER, "season": ImageType.POSTER, "logo": ImageType.LOGO,
                  "backdrop": ImageType.BACKDROP, "square_art": ImageType.SQUARE_ART,
                  "thumb_art": ImageType.THUMB_ART}[art]
    client.upload_image(str(key), image_type, data, ctype)


def _after_restore(e: Dict[str, Any], key: str, data: bytes) -> None:
    """The restored art is now what the item should show: drift baseline, and
    a poster stops being tracked by Overlay Refresh (so a refresh doesn't draw
    Simposter's design over it again)."""
    art = e["asset_type"]
    sid = e["server_id"]
    if art == "title_card":
        # The server's own card again: no longer a card Simposter made.
        try:
            from . import title_cards as tc
            with db.get_db() as conn:
                tc._ensure_sent_table(conn)
                conn.execute("DELETE FROM title_card_sent WHERE server_id = ? AND item_id = ?", (sid, str(key)))
                conn.commit()
            tc._sent_changed()  # v2.2.0-beta.33: a running Overlay Refresh reads the rows again
        except Exception as ex:
            logger.debug("%s title card record of %s: %s", LOG, key, ex)
        return
    try:
        from . import poster_drift
        poster_drift.record_sent(sid, key, data, "poster" if art == "season" else art)
    except Exception:
        pass
    if art in ("poster", "season"):
        season = e.get("season_index") if art == "season" else None
        keys = {str(key)} | ({str(e["show_key"])} if art == "season" and e.get("show_key") else set())
        for k in keys:
            try:
                db.delete_overlay_state(sid, k, season)
            except Exception:
                pass
        if sid == "plex-1" and art == "poster":
            try:
                from . import overlay_refresh as orf
                group = orf._group_for_library(sid, e.get("library_id"), e.get("media_type") or "movie")
                label = orf._refresh_label(group)
                if label:
                    orf._apply_plex_label(str(key), label, False)
            except Exception:
                pass


def _run_restore(items: List[Tuple[Path, Dict[str, Any]]]) -> None:
    from .api.backup import _update_backup_status
    ok = failed = 0
    total = len(items)

    def one(pair) -> bool:
        p, e = pair
        data = p.read_bytes()
        key = str(e["rating_key"])
        try:
            _upload(e, key, data)
        except Exception as first:
            new = _new_key(e)
            if not new or new == key:
                logger.debug("%s restore of %s (%s) failed: %s", LOG, key, e.get("asset_type"), first)
                return False
            key = new
            try:
                _upload(e, key, data)
            except Exception as again:
                logger.debug("%s restore of %s (%s) failed: %s", LOG, key, e.get("asset_type"), again)
                return False
        _after_restore(e, key, data)
        return True

    try:
        with ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="full-restore") as pool:
            for i, (pair, good) in enumerate(zip(items, pool.map(one, items))):
                if good:
                    ok += 1
                else:
                    failed += 1
                _update_backup_status({"processed": i + 1, "current_movie": pair[1].get("title") or "",
                                       "current_step": f"Restoring artwork ({i + 1}/{total})"})
        _update_backup_status({"state": "done", "processed": total, "total": total, "current_movie": "",
                               "current_step": f"Restore complete: {ok} restored, {failed} failed",
                               "finished_at": time.time()})
        logger.info("%s Restore: %d of %d file(s) put back, %d failed", LOG, ok, total, failed)
    except Exception as ex:
        logger.error("%s Restore stopped: %s", LOG, ex, exc_info=True)
        _update_backup_status({"state": "error", "error": str(ex), "current_step": "Restore stopped",
                               "finished_at": time.time()})


def restore(copy_id: str, library_keys: Optional[List[str]] = None, art_types: Optional[List[str]] = None,
            title_keys: Optional[List[str]] = None) -> int:
    """Put the copy's files back on their items in the background. Returns how
    many files. Raises RuntimeError when another backup or restore is running."""
    from .api.backup import backup_status, backup_status_lock
    items = _selected(copy_id, library_keys, art_types, title_keys)
    if not items:
        return 0
    with backup_status_lock:
        if backup_status["state"] == "running":
            raise RuntimeError("A backup or restore is already running.")
        backup_status.update({"state": "running", "total": len(items), "processed": 0, "current_movie": "",
                              "current_step": "Starting restore…", "started_at": time.time(),
                              "finished_at": None, "error": None})
    threading.Thread(target=_run_restore, args=(items,), name="full-restore", daemon=True).start()
    return len(items)
