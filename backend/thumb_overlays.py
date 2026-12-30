"""Overlays on the server's own thumb art (v1.9.137).

A library's Thumb art can be "Keep the server's" with a thumb art preset's
overlays (LibraryGroup.thumbOverlayPresetId), and a rule's Thumb art piece can
say the same ({send: false, overlayPresetId}). Like the server's own title
cards with overlays (title_card_overlays.py), Simposter then:

  - keeps a clean copy of the thumb art the server has (config/cache/thumb_base/),
  - draws the preset's thumb art overlays on it for that title's copy on that
    server (its media info, ratings, Maintainerr, Seerr, ...), and
  - uploads the result, remembering a fingerprint of what it uploaded.

Overlay Refresh (overlay_refresh.run_group, scope "thumbs") checks and redraws
them: when an overlay's result changes, it draws again on the clean copy, never
on top of the old overlays. When the server's image changes (someone picked new
thumb art there), that image becomes the new clean copy. Turning the overlays
off puts the clean copy back.

Thumb art Simposter makes itself (the designer, Batch Edit, automatic sends)
already has its preset's overlays (batch_art.render_thumb). on_sent() records
it as "own", so a refresh leaves it alone until the server shows something else.

Jellyfin and Emby only: Plex has no thumb art slot, and Silo's thumb art is
its backdrop.
"""
import io
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import database as db

logger = logging.getLogger("simposter")

TEMPLATE = "thumbart"  # where the thumb art presets live
KEY_PREFIX = "thumb:"
LOG = "[THUMB_OVERLAYS]"
SERVER = "server"  # a record of the server's own image (with or without our overlays)
OWN = "own"        # thumb art Simposter made and sent: left alone
SKIP = "skip"
_FORMAT_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

_TABLE = (
    "CREATE TABLE IF NOT EXISTS thumb_overlays ("
    "server_id TEXT NOT NULL, item_id TEXT NOT NULL, group_id TEXT, media_type TEXT, tmdb_id INTEGER, "
    "label TEXT, kind TEXT, preset_id TEXT, summary TEXT, signature TEXT, fingerprint TEXT, updated_at TEXT, "
    "PRIMARY KEY (server_id, item_id))"
)
# fingerprint: of the image Simposter last uploaded (kind "server": with the
# overlays; NULL means the server shows its own image) or sent (kind "own").

_lock = threading.RLock()
_quiet = threading.local()  # set while this module uploads, so on_sent() ignores it


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def library_preset(group: Optional[Dict[str, Any]]) -> Optional[str]:
    """The thumb art preset whose overlays the Library default draws on the
    server's own thumb art, or None."""
    pid = (group or {}).get("thumbOverlayPresetId")
    return str(pid) if pid else None


def _rule_presets(group: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for r in group.get("posterModeRules") or []:
        t = ((r or {}).get("pieces") or {}).get("thumb") if isinstance(r, dict) else None
        if isinstance(t, dict) and t.get("send") is False and t.get("overlayPresetId"):
            out.append(str(t["overlayPresetId"]))
    return out


def group_setting(group: Optional[Dict[str, Any]]) -> Optional[List[str]]:
    """The thumb art presets whose overlays this group draws on the server's
    own thumb art (the Library default's and its rules'), or None."""
    g = group or {}
    ids: List[str] = []
    for pid in [library_preset(g)] + _rule_presets(g):
        if pid and pid not in ids:
            ids.append(pid)
    return ids or None


def preset_ids(preset_id: Optional[str]) -> List[str]:
    """The thumb art overlays a thumb art preset draws, in order ([] for None
    or a preset that's gone)."""
    if not preset_id:
        return []
    from .batch_art import thumb_overlay_lists
    from .tmdb_render import load_preset_context
    try:
        opts = dict(load_preset_context(TEMPLATE, str(preset_id), {}, log_label=LOG).options)
    except Exception as e:
        logger.debug("%s Overlays of thumb art design %s: %s", LOG, preset_id, e)
        return []
    return thumb_overlay_lists(TEMPLATE, opts)


def presets_using(config_id: str) -> List[str]:
    """Thumb art presets whose overlay list has this overlay."""
    out = []
    try:
        block = (db.get_all_presets() or {}).get(TEMPLATE) or {}
    except Exception:
        return out
    for p in block.get("presets") or []:
        if p.get("id") and config_id in preset_ids(str(p["id"])):
            out.append(str(p["id"]))
    return out


def _groups() -> List[Dict[str, Any]]:
    return list((db.get_ui_settings() or {}).get("libraryGroups") or [])


def prepare_states(group: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Stand-ins for overlay_refresh.prepare_data(), so a run fetches the
    Maintainerr/Seerr data and lists the thumb art overlays use."""
    out = []
    for pid in group_setting(group) or []:
        ids = preset_ids(pid)
        if ids:
            out.append({"template_id": "uniformlogo", "preset_id": None,
                        "media_type": "tv" if group.get("mediaType") == "tv" else "movie",
                        "options": {"overlay_config_ids": ids, "overlay_config_ids_below": []}})
    return out


# Keys of a run's result items: "thumb:{server}:{item}".
def item_key(server_id: str, item_id: str) -> str:
    return f"{KEY_PREFIX}{server_id}:{item_id}"


def parse_keys(keys: Optional[List[str]]) -> Set[Tuple[str, str]]:
    """{(server, item)} from result item keys (others ignored)."""
    out: Set[Tuple[str, str]] = set()
    for k in keys or []:
        if not isinstance(k, str) or not k.startswith(KEY_PREFIX):
            continue
        parts = k[len(KEY_PREFIX):].split(":", 1)
        if len(parts) == 2 and all(parts):
            out.add((parts[0], parts[1]))
    return out


# --------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------

def _ensure(conn) -> None:
    conn.execute(_TABLE)


def _load(row) -> Dict[str, Any]:
    out = dict(row)
    try:
        out["summary"] = json.loads(out.get("summary") or "[]")
    except (TypeError, ValueError):
        out["summary"] = []
    return out


def _row(server_id: str, item_id: str) -> Optional[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        r = conn.execute("SELECT * FROM thumb_overlays WHERE server_id = ? AND item_id = ?",
                         (server_id, str(item_id))).fetchone()
    return _load(r) if r else None


def group_rows(group_id: str) -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        return [_load(r) for r in conn.execute("SELECT * FROM thumb_overlays WHERE group_id = ?",
                                               (group_id,)).fetchall()]


def count(group_id: str) -> int:
    """Titles of the group whose thumb art has Simposter's overlays now."""
    try:
        with db.get_db() as conn:
            _ensure(conn)
            return int(conn.execute("SELECT COUNT(*) FROM thumb_overlays WHERE group_id = ? AND kind = ? "
                                    "AND fingerprint IS NOT NULL", (group_id, SERVER)).fetchone()[0])
    except Exception:
        return 0


def _save(row: Dict[str, Any]) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute(
            "INSERT OR REPLACE INTO thumb_overlays (server_id, item_id, group_id, media_type, tmdb_id, label, kind, "
            "preset_id, summary, signature, fingerprint, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (row["server_id"], str(row["item_id"]), row.get("group_id"), row.get("media_type"), row.get("tmdb_id"),
             row.get("label"), row.get("kind") or SERVER, row.get("preset_id"),
             json.dumps(row.get("summary") or []), row.get("signature"), row.get("fingerprint")))
        conn.commit()


def _delete(server_id: str, item_id: str) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute("DELETE FROM thumb_overlays WHERE server_id = ? AND item_id = ?", (server_id, str(item_id)))
        conn.commit()
    from . import shared_files
    shared_files.release(clean_path(server_id, item_id))


def remove_server(server_id: str) -> int:
    """A media server was removed: drop its records and clean copies."""
    with db.get_db() as conn:
        _ensure(conn)
        n = conn.execute("DELETE FROM thumb_overlays WHERE server_id = ?", (server_id,)).rowcount
        conn.commit()
    prefix = f"{_safe(server_id)}__"
    from . import shared_files
    try:
        for f in _clean_dir().iterdir():
            if f.is_file() and f.name.startswith(prefix):
                f.unlink(missing_ok=True)
        shared_files.prune(_clean_dir())
    except OSError:
        pass
    return n


def on_sent(server_id: str, item_id: str, data: bytes) -> None:
    """Simposter sent thumb art of its own (designer, Batch Edit, automatic):
    it already has its preset's overlays, so a refresh leaves it alone. Never
    raises; does nothing for this module's own uploads."""
    if getattr(_quiet, "on", False):
        return
    try:
        from . import poster_drift
        old = _row(server_id, item_id) or {}
        _delete(server_id, item_id)  # the server's old image is no longer the base
        _save({"server_id": server_id, "item_id": str(item_id), "group_id": old.get("group_id"),
               "media_type": old.get("media_type"), "tmdb_id": old.get("tmdb_id"), "label": old.get("label"),
               "kind": OWN, "fingerprint": poster_drift.fingerprint(data)})
    except Exception as e:
        logger.debug("%s Couldn't note thumb art sent to %s on %s: %s", LOG, item_id, server_id, e)


# --------------------------------------------------------------------------
# Clean copies
# --------------------------------------------------------------------------

def _clean_dir() -> Path:
    from .config import settings
    d = Path(settings.CONFIG_DIR) / "cache" / "thumb_base"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(part: Any) -> str:
    from .poster_drift import _safe as drift_safe
    return drift_safe(str(part))


def clean_path(server_id: str, item_id: str) -> Optional[Path]:
    stem = f"{_safe(server_id)}__{_safe(item_id)}"
    for ext in sorted(set(_FORMAT_EXT.values())):
        p = _clean_dir() / f"{stem}.{ext}"
        if p.is_file():
            return p
    return None


def _save_clean(server_id: str, item_id: str, data: bytes) -> None:
    from PIL import Image
    try:
        ext = _FORMAT_EXT.get(Image.open(io.BytesIO(data)).format or "", "jpg")
    except Exception:
        ext = "jpg"
    from . import shared_files
    old = clean_path(server_id, item_id)
    path = _clean_dir() / f"{_safe(server_id)}__{_safe(item_id)}.{ext}"
    # One file for identical copies (the same card on Plex and Jellyfin), v2.2.0-beta.27.
    shared_files.write(path, bytes(data))
    if old is not None and old != path:
        shared_files.release(old)


def _read_clean(server_id: str, item_id: str) -> Optional[bytes]:
    path = clean_path(server_id, item_id)
    try:
        return path.read_bytes() if path is not None else None
    except OSError:
        return None


# --------------------------------------------------------------------------
# The server
# --------------------------------------------------------------------------

def _thumb_server(server_id: str) -> bool:
    """Does this server take thumb art (Jellyfin, Emby)?"""
    from . import mediux_follow as mf
    try:
        return mf._server_type(server_id) in ("jellyfin", "emby")
    except Exception:
        return False


def _client(server_id: str):
    from . import media_server
    return media_server.get_client(server_id)


def download(server_id: str, item_id: str) -> Optional[bytes]:
    from .media_server.base import ImageType
    client = _client(server_id)
    if client is None:
        return None
    return client.download_image(str(item_id), ImageType.THUMB_ART)


def upload(server_id: str, item_id: str, data: bytes) -> None:
    """Put `data` on the item as its thumb art (not recorded as Simposter's own)."""
    from .media_server.base import ImageType
    from .api.save import normalize_backdrop_for_plex
    client = _client(server_id)
    if client is None:
        raise ValueError(f"server {server_id} isn't configured")
    payload, ctype = normalize_backdrop_for_plex(data, "image/jpeg", for_plex=False)
    _quiet.on = True
    try:
        client.upload_image(str(item_id), ImageType.THUMB_ART, payload, ctype)
    finally:
        _quiet.on = False


def _drifted(old_fp: Optional[str], data: bytes) -> bool:
    """Is `data` a different image from the one with fingerprint `old_fp`?"""
    from . import poster_drift
    fp = poster_drift.fingerprint(data)
    if not old_fp or not fp:
        return True
    try:
        return bool(poster_drift.compare(old_fp, fp)["drift"])
    except Exception:
        return True


# --------------------------------------------------------------------------
# Titles
# --------------------------------------------------------------------------

def group_items(group: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every title of the group on a server that takes thumb art, one entry
    per server copy."""
    from .overlay_refresh import group_pairs
    is_tv = group.get("mediaType") == "tv"
    table = "tv_cache" if is_tv else "movie_cache"
    out: List[Dict[str, Any]] = []
    takes: Dict[str, bool] = {}
    with db.get_db() as conn:
        for server_id, library_id in group_pairs(group):
            if server_id not in takes:
                takes[server_id] = _thumb_server(server_id)
            if not takes[server_id]:
                continue
            for r in conn.execute(
                    f"SELECT rating_key, title, year, tmdb_id, tvdb_id FROM {table} "
                    "WHERE COALESCE(server_id, 'plex-1') = ? AND library_id = ? ORDER BY title",
                    (server_id, str(library_id))).fetchall():
                out.append({"server_id": server_id, "library_id": str(library_id), "rating_key": str(r["rating_key"]),
                            "title": r["title"], "year": r["year"], "tmdb_id": r["tmdb_id"], "tvdb_id": r["tvdb_id"],
                            "is_tv": is_tv})
    return out


def item_preset(item: Dict[str, Any], group: Dict[str, Any]) -> Optional[str]:
    """The thumb art preset whose overlays go on this title's own thumb art;
    None when its plan draws none (Simposter sends its own thumb art, or no
    overlays are picked); SKIP for a title its rule or own choice leaves
    alone. Raises when the plan can't be read: the caller leaves it alone."""
    from . import piece_plan, poster_mode
    mode, reason = poster_mode.effective_for_item(item["server_id"], item["rating_key"], item["library_id"],
                                                  item["is_tv"], strict=True)
    ex = piece_plan.extras(item["server_id"], item["rating_key"], item["library_id"], item["is_tv"], strict=True)
    if ex["thumb"] is True:
        return None  # Simposter's own thumb art (or MediUX's)
    if ex["thumb"] is False:
        return ex.get("thumb_overlay_preset_id") or None
    if mode == "leave_alone" and reason != poster_mode.DEFAULT_REASON:
        return SKIP  # Leave alone (a rule or the title's own choice): never touched
    return library_preset(group)


def _label(item: Dict[str, Any]) -> str:
    t = item.get("title") or "Untitled"
    return f"{t} ({item['year']})" if item.get("year") else str(t)


def _entry(server_id: str, item_id: str, label: str, status: str, reason: str,
           summary: Optional[List[dict]] = None) -> Dict[str, Any]:
    return {"key": item_key(server_id, item_id), "server_id": server_id, "rating_key": str(item_id),
            "season_index": None, "title": label, "status": status, "reason": reason,
            "overlay": [e.get("label") + (f" = {e['value']}" if e.get("value") else "") for e in (summary or [])]}


def _options(item: Dict[str, Any], ids: List[str]) -> Dict[str, Any]:
    from .batch_art import thumb_overlay_metadata
    meta = thumb_overlay_metadata(item["rating_key"], item["server_id"], item["is_tv"], tmdb_id=item.get("tmdb_id"),
                                  title=item.get("title"), year=item.get("year"))
    return {"overlay_config_ids": list(ids), "overlay_config_ids_below": [], "metadata": meta}


def _summarize(options: Dict[str, Any]) -> Tuple[List[dict], str]:
    from .overlay_refresh import _summary
    from .templates.universal import overlay_signature
    summary = _summary(options, "uniformlogo")
    return summary, overlay_signature(summary)


def render(base: bytes, options: Dict[str, Any]) -> bytes:
    from .batch_art import draw_thumb_overlays
    return draw_thumb_overlays(base, list(options.get("overlay_config_ids") or []), options.get("metadata") or {})


def process_item(item: Dict[str, Any], group_id: str, preset_id: Optional[str], mode: str = "apply",
                 force: bool = False, counts: Optional[Dict[str, int]] = None,
                 report: Optional[Callable[[Dict[str, Any]], None]] = None) -> Dict[str, int]:
    """Check (mode "check"), update ("apply") or take the overlays off
    ("remove") one title's thumb art on one server, with the overlays of thumb
    art preset `preset_id` (None: none, so thumb art with Simposter's overlays
    gets the server's image back)."""
    from . import poster_drift
    from .overlay_refresh import _describe_change
    c = counts if counts is not None else {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0,
                                            "failed": 0, "removed": 0}
    server_id, key = item["server_id"], str(item["rating_key"])
    label = _label(item)

    def emit(status: str, reason: str, summary: Optional[List[dict]] = None) -> None:
        if report:
            report(_entry(server_id, key, label, status, reason, summary))

    row = _row(server_id, key)
    ids = preset_ids(preset_id) if mode != "remove" else []
    if row is None and not ids:
        return c  # nothing to draw, nothing to put back
    if row and row.get("kind") == OWN and (mode == "remove" or not ids):
        return c  # Simposter's own thumb art: its overlays are part of the design
    ours_before = bool(row and row.get("kind") != OWN and row.get("fingerprint"))
    if row is not None and row.get("kind") != OWN and not row.get("fingerprint") and not ids:
        if mode != "check":
            _delete(server_id, key)  # the server shows its own image and nothing is drawn now
        return c
    c["checked"] += 1
    try:
        if mode == "remove":
            if ours_before:
                base = _read_clean(server_id, key)
                if base is None:
                    c["failed"] += 1
                    emit("failed", "the server's own image wasn't kept")
                    return c
                upload(server_id, key, base)
                c["removed"] += 1
                emit("removed", "overlays removed")
            _delete(server_id, key)
            return c

        data = download(server_id, key)
        if not data:
            c["unchanged"] += 1  # no thumb art on the server yet
            return c
        if row and row.get("kind") == OWN:
            if not _drifted(row.get("fingerprint"), data):
                c["unchanged"] += 1  # Simposter's own thumb art: left as it is
                return c
            row = None  # replaced on the server since: that image is the server's own now
        ours = bool(row and row.get("fingerprint")) and not _drifted(row.get("fingerprint"), data)
        new_image = bool(row and row.get("fingerprint")) and not ours
        options = _options(item, ids)
        summary, sig = _summarize(options)
        want = bool(summary)

        if mode == "check":
            reason = ""
            if row is None:
                reason = "overlays to add" if want else ""
            elif new_image and want:
                reason = "the image on the server changed"
            elif (sig != row.get("signature") or force) and (want or ours):
                reason = _describe_change(row.get("summary") or [], summary) or "forced"
            if reason:
                c["changed"] += 1
                emit("changed", reason, summary)
            else:
                c["unchanged"] += 1
            return c

        if ours:
            base = _read_clean(server_id, key)
            if base is None:
                c["failed"] += 1
                emit("failed", "the server's own image wasn't kept")
                return c
        else:
            _save_clean(server_id, key, data)
            base = data
        record = {"server_id": server_id, "item_id": key, "group_id": group_id,
                  "media_type": "tv" if item["is_tv"] else "movie", "tmdb_id": item.get("tmdb_id"),
                  "label": label, "kind": SERVER, "preset_id": preset_id, "summary": summary, "signature": sig,
                  "fingerprint": row.get("fingerprint") if ours else None}
        if not want:
            if ours:
                upload(server_id, key, base)  # put the server's own image back
                record["fingerprint"] = None
                c["updated"] += 1
                emit("updated", "no overlay applies any more")
            else:
                c["unchanged"] += 1
            _save(record)
            return c
        if ours and sig == row.get("signature") and not force:
            c["unchanged"] += 1
            return c
        payload = render(base, options)
        upload(server_id, key, payload)
        record["fingerprint"] = poster_drift.fingerprint(payload)
        _save(record)
        if new_image:
            reason = "new image on the server"
        elif not ours:
            reason = "overlays added"
        elif sig != row.get("signature"):
            reason = _describe_change(row.get("summary") or [], summary) or "overlays changed"
        else:
            reason = "forced"
        c["updated"] += 1
        emit("updated", reason, summary)
    except Exception as e:
        c["failed"] += 1
        logger.warning("%s %s on %s failed: %s", LOG, label, server_id, e)
        emit("failed", str(getattr(e, "detail", None) or e))
    return c


def _restore_group(group_id: str, mode: str, report: Optional[Callable[[Dict[str, Any]], None]],
                   only: Optional[Set[Tuple[str, str]]] = None) -> Dict[str, int]:
    """The overlays were turned off: put the server's own images back."""
    counts = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    for row in group_rows(group_id):
        server_id, key = row["server_id"], str(row["item_id"])
        if only is not None and (server_id, key) not in only:
            continue
        if row.get("kind") == OWN:
            continue
        label = row.get("label") or key
        if not row.get("fingerprint"):
            if mode != "check":
                _delete(server_id, key)
            continue
        counts["checked"] += 1
        reason = "thumb art overlays are off for this library"
        if mode == "check":
            counts["changed"] += 1
            if report:
                report(_entry(server_id, key, label, "changed", reason))
            continue
        base = _read_clean(server_id, key)
        try:
            if base is None:
                raise ValueError("the server's own image wasn't kept")
            upload(server_id, key, base)
            _delete(server_id, key)
            counts["removed"] += 1
            if report:
                report(_entry(server_id, key, label, "removed", reason))
        except Exception as e:
            counts["failed"] += 1
            logger.warning("%s Couldn't put the server's image back on %s: %s", LOG, label, e)
            if report:
                report(_entry(server_id, key, label, "failed", str(e)))
    return counts


def run_for_group(group: Dict[str, Any], mode: str = "apply", force: bool = False,
                  progress: Optional[Callable[[str], None]] = None,
                  report: Optional[Callable[[Dict[str, Any]], None]] = None,
                  only: Optional[Set[Tuple[str, str]]] = None) -> Dict[str, int]:
    """Every title's thumb art in the group (or only the copies in `only`,
    {(server, item)}). mode: "check", "apply" or "remove". Never raises."""
    total = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    group_id = str(group.get("id") or "")
    with _lock:
        try:
            if not group_setting(group) or mode == "remove":
                if any(r.get("kind") != OWN for r in group_rows(group_id)):
                    for k, v in _restore_group(group_id, "remove" if mode == "remove" else mode,
                                               report, only).items():
                        total[k] += v
                return total
            items = group_items(group)
            if only is not None:
                items = [i for i in items if (i["server_id"], i["rating_key"]) in only]
            if only is None and mode != "check":
                listed = {(i["server_id"], i["rating_key"]) for i in items}
                for r in group_rows(group_id):
                    # Titles that left the library. One with our overlays is
                    # kept until the server no longer has it, so its overlaid
                    # image never becomes the next clean copy.
                    if (r["server_id"], str(r["item_id"])) in listed:
                        continue
                    if r.get("kind") == OWN or not r.get("fingerprint"):
                        _delete(r["server_id"], r["item_id"])
            for item in items:
                if progress:
                    progress(f"Thumb art: {item.get('title') or item['rating_key']}")
                try:
                    preset_id = item_preset(item, group)
                except Exception as e:
                    total["failed"] += 1
                    logger.warning("%s %s on %s: couldn't read its artwork plan, left as it is: %s", LOG,
                                   item.get("title"), item["server_id"], e)
                    if report:
                        report(_entry(item["server_id"], item["rating_key"], _label(item), "failed",
                                      "couldn't read this title's artwork plan, so its thumb art was left as it is"))
                    continue
                if preset_id == SKIP:
                    continue
                process_item(item, group_id, preset_id, mode=mode, force=force, counts=total, report=report)
        except Exception as e:
            total["failed"] += 1
            logger.error("%s Run for group %s failed: %s", LOG, group.get("name") or group_id, e)
    if total["updated"] or total["removed"] or total["failed"]:
        logger.info("%s %s (%s): %s", LOG, group.get("name") or group_id, mode, total)
    return total


# --------------------------------------------------------------------------
# Refresh offers (an overlay or a thumb art preset was saved)
# --------------------------------------------------------------------------

def _preset_name(preset_id: str) -> str:
    try:
        return str((db.get_preset(TEMPLATE, preset_id) or {}).get("name") or preset_id)
    except Exception:
        return preset_id


def _offer(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if not r.get("group_id"):
            continue
        g = out.setdefault(r["group_id"], {"group_id": r["group_id"], "keys": [], "titles": {}, "presets": []})
        g["keys"].append(item_key(r["server_id"], str(r["item_id"])))
        g["titles"].setdefault((r["server_id"], str(r["item_id"])), str(r.get("label") or r["item_id"]))
        if r.get("preset_id") and str(r["preset_id"]) not in g["presets"]:
            g["presets"].append(str(r["preset_id"]))
    return [{"group_id": g["group_id"], "keys": g["keys"], "presets": [_preset_name(p) for p in g["presets"]],
             "items": [{"title": t, "server_id": k[0]} for k, t in g["titles"].items()]} for g in out.values()]


def _server_rows() -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        return [dict(r) for r in conn.execute(
            "SELECT server_id, item_id, group_id, label, preset_id FROM thumb_overlays WHERE kind = ?",
            (SERVER,)).fetchall()]


def by_overlay(config_id: str) -> List[Dict[str, Any]]:
    """Thumb art drawn with a preset that has this overlay, per library group:
    [{group_id, keys, presets, items: [{title, server_id}]}]."""
    presets = set(presets_using(config_id))
    if not presets:
        return []
    return _offer([r for r in _server_rows() if str(r.get("preset_id") or "") in presets])


def by_preset(preset_id: str) -> List[Dict[str, Any]]:
    """The same as by_overlay, for the thumb art drawn with one preset."""
    return _offer([r for r in _server_rows() if str(r.get("preset_id") or "") == str(preset_id)])
