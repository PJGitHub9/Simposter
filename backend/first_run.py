"""First run for a library group: one background Batch Edit of a whole group,
started from the setup wizard's last step (Quirk #254).

Per group the user picks:
  new_only      nothing is touched now; only new titles get posters later
  full          a normal Batch Edit of every title with the chosen preset
  overlay_only  every title is set to Overlay only (poster modes, Quirk #224)
                and the preset's overlays are drawn on the current posters

The groups run one after another through the same `_execute_batch()` Batch
Edit uses, so progress shows in the usual batch popup, the run is kept in
Batch Edit's run summary, and every poster mode / multi-server rule applies.
It waits for a running library scan first (the wizard starts one), because
the title list comes from the scan cache.
"""
import json
import threading
import time
from typing import Any, Dict, List, Optional

from . import database as db
from .config import logger

MODES = ("new_only", "full", "overlay_only")

_lock = threading.Lock()
_status: Dict[str, Any] = {"state": "idle", "groups": [], "current": None, "error": None}
_WAIT_SECONDS = 3 * 3600  # longest wait for a scan or another batch
# v1.9.166: the groups still to do, and the message about a run a restart cut off.
_PENDING, _NOTICE = "first_run_pending", "first_run_notice"
_BACKUP_WAIT_SECONDS = 24 * 3600  # longest wait for the setup artwork backup


def setup_finished() -> bool:
    """False only while the setup wizard of a new install is still open
    (onboarding_completed is "false"). Scans make no automatic posters then
    (v1.9.159): the wizard's own scan runs while keys, presets and library
    plans are still being chosen, and the "existing titles" choice is made on
    its last step."""
    try:
        return (db.get_setting("onboarding_completed") or "true").strip().lower() != "false"
    except Exception:
        return True


def get_status() -> Dict[str, Any]:
    with _lock:
        out = {**_status, "groups": [dict(g) for g in _status["groups"]]}
    try:
        out["notice"] = db.get_setting(_NOTICE) or ""
    except Exception:
        out["notice"] = ""
    return out


def _remember(clear: bool = False) -> None:
    """Keep the groups still to do in the database, so a restart in the middle
    of the run can be told to the user (v1.9.166)."""
    with _lock:
        left = [] if clear else [{"name": g.get("name") or "", "started": g["state"] == "running"} for g in _status["groups"]
                                 if g["state"] in ("queued", "waiting", "running")]
    value = json.dumps({"groups": left}) if left else ""
    try:
        db.set_setting(_PENDING, value)
    except Exception as e:
        logger.debug("[FIRST_RUN] Couldn't save the run's progress: %s", e)


def recover() -> None:
    """At startup (v1.9.166): a setup backup or existing-titles run that a
    restart cut off isn't picked up again; leave the user a notice, shown until
    they have seen it. Never raises."""
    try:
        from . import full_copy
        cut = [c for c in full_copy.mark_interrupted() if c.get("kind") == "setup"]
        pending = json.loads(db.get_setting(_PENDING) or "{}")
        groups = pending.get("groups") or []
        if not groups and not cut:
            return
        if groups:
            names = _listed([g.get("name") or "a library" for g in groups if not g.get("started")])
            part = _listed([g.get("name") or "a library" for g in groups if g.get("started")])
            text = "Simposter restarted before your existing titles were done."
            if part:
                text += f" {part}: only some titles may have been processed."
            if names:
                text += f" {names}: nothing was changed."
            if cut:
                text += " The artwork backup stopped early too: make a new one in Backup & Restore, then run Batch Edit."
            else:
                text += " Run Batch Edit to finish."
        else:
            text = ("Simposter restarted during the setup's artwork backup, so the backup stopped early and none of your "
                    "existing titles were changed. Make a new one in Backup & Restore, then run Batch Edit if you "
                    "wanted posters for them.")
        db.set_setting(_NOTICE, text)
        db.set_setting(_PENDING, "")
        logger.warning("[FIRST_RUN] %s", text)
    except Exception as e:
        logger.warning("[FIRST_RUN] Couldn't check for a run cut off by a restart: %s", e)


def notice_seen() -> None:
    db.set_setting(_NOTICE, "")


def _listed(names: List[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""


def _find_group(group_id: str) -> Optional[dict]:
    for g in (db.get_ui_settings() or {}).get("libraryGroups") or []:
        if g.get("id") == group_id:
            return g
    return None


def _titles(group: dict) -> List[dict]:
    """The group's titles the way its Movies/TV Shows page lists them (linked
    servers merged by TMDb/TVDB id, the group's own "show from" choice)."""
    pairs = [(m.get("serverId"), m.get("libraryId")) for m in group.get("members") or []
             if m.get("serverId") and m.get("libraryId")]
    if not pairs:
        return []
    preferred = group.get("preferredServerId") or None
    merge = group.get("mergeItems") is not False
    if group.get("mediaType") == "tv":
        return db.get_cached_tv_shows_multi(pairs, preferred, merge)
    return db.get_cached_movies_multi(pairs, preferred, merge)


def _preset_overlay_count(template_id: str, preset_id: str) -> int:
    from .config import load_presets
    for p in (load_presets().get(template_id, {}).get("presets") or []):
        if p.get("id") == preset_id:
            o = p.get("options") or {}
            ids = list(o.get("overlay_config_ids") or []) + list(o.get("overlay_config_ids_below") or [])
            if o.get("overlay_config_id"):
                ids.append(o["overlay_config_id"])
            return len(ids)
    return 0


def _template_of(preset_id: str) -> Optional[str]:
    from .config import load_presets
    for template_id, data in load_presets().items():
        if template_id in ("thumbart", "titlecard", "backdrop", "collection"):
            continue
        if any(p.get("id") == preset_id for p in (data.get("presets") or [])):
            return template_id
    return None


def _group_design(group: dict, fallback: Optional[str]) -> Dict[str, Any]:
    """v1.9.139: the group's own poster plan decides the first run. A library
    on Simposter design uses its own preset (the wizard's Look preset only when
    it has none); a library that keeps the server's posters or uses MediUX gets
    nothing made now."""
    from . import art_plan
    try:
        po = art_plan.normalize(art_plan.from_legacy(group, db.get_ui_settings() or {}))["poster"]
    except Exception:
        po = {"source": "design"}
    source = po.get("source") or "design"
    preset = None
    modes = ["new_only"]
    if source == "design":
        pid = po.get("presetId")
        if pid and _template_of(pid):
            preset = pid
        elif fallback and _template_of(fallback):
            preset = fallback
        if preset:
            modes = ["new_only", "full", "overlay_only"]
    elif source == "server" and po.get("overlays") and po.get("overlayPresetId") and _template_of(po["overlayPresetId"]):
        # Keep the server's posters, with overlays: the first run can draw them now.
        preset = po["overlayPresetId"]
        modes = ["new_only", "overlay_only"]
    return {"source": source, "preset_id": preset, "modes": modes}


def plan(group_id: str, preset_id: Optional[str] = None) -> Dict[str, Any]:
    """What a first run of this group would touch."""
    group = _find_group(group_id)
    if not group:
        return {"found": False}
    design = _group_design(group, preset_id)
    preset_id = design["preset_id"]
    from .media_server import get_server_label
    items = _titles(group)
    servers = []
    for m in group.get("members") or []:
        label = get_server_label(m.get("serverId") or "")
        if label not in servers:
            servers.append(label)
    template_id = _template_of(preset_id) if preset_id else None
    return {
        "found": True,
        "group_id": group_id,
        "name": group.get("name") or "",
        "media_type": group.get("mediaType") or "movie",
        "titles": len(items),
        "servers": servers,
        "preset_overlays": _preset_overlay_count(template_id, preset_id) if template_id else 0,
        "poster_source": design["source"],
        "modes": design["modes"],
        "preset_id": preset_id,
        "preset_name": _preset_name(template_id, preset_id) if template_id else "",
    }


def _preset_name(template_id: str, preset_id: str) -> str:
    p = db.get_preset(template_id, preset_id) if template_id and preset_id else None
    return (p or {}).get("name") or preset_id or ""


def _wait_idle(what: str) -> bool:
    """Wait for a library scan / another batch to finish. False when it never did."""
    from .api.batch import batch_status
    from .api.movies import scan_status
    deadline = time.time() + _WAIT_SECONDS
    while time.time() < deadline:
        busy = scan_status.get("state") == "running" if what == "scan" else batch_status.get("state") == "running"
        if not busy:
            return True
        time.sleep(3)
    return False


def _build_request(group: dict, preset_id: str, template_id: str, keys: List[str]):
    from .schemas import MovieBatchRequest, TVShowBatchRequest
    is_tv = group.get("mediaType") == "tv"
    members = group.get("members") or []
    plex = next((m for m in members if m.get("serverId") == "plex-1"), None)
    anchor = plex or members[0]
    targets: List[str] = []
    for m in members:
        sid = m.get("serverId")
        if sid and sid != "plex-1" and sid not in targets:
            targets.append(sid)
    labels: List[str] = []
    if plex:
        try:
            from .api.webhooks import _get_default_remove_labels
            labels = _get_default_remove_labels(str(plex.get("libraryId")))
        except Exception:
            labels = []
    send_logos = bool(((db.get_ui_settings() or {}).get("plex") or {}).get("sendLogosToPlex"))
    common = dict(
        rating_keys=keys, template_id=template_id, preset_id=preset_id, options={},
        send_to_plex=bool(plex), save_locally=False, labels=labels,
        library_id=str(anchor.get("libraryId")), send_logos_to_plex=send_logos,
        targets=targets, source_server_id=anchor.get("serverId") or "plex-1",
    )
    return (TVShowBatchRequest(include_series=True, include_seasons=True, **common) if is_tv
            else MovieBatchRequest(**common)), is_tv


def _set(index: int, **fields) -> None:
    with _lock:
        _status["groups"][index].update(fields)


def _not_saved(titles: List[dict], failed: List[dict]) -> List[dict]:
    """The titles whose posters the backup couldn't save (v1.9.165), matched by
    server id, TMDb/TVDB id or title and year: a linked title shows as one, and
    the copy that failed can be the one on another server."""
    keys = {str(f["rating_key"]) for f in failed if f.get("rating_key")}
    tmdb = {str(f["tmdb_id"]) for f in failed if f.get("tmdb_id")}
    tvdb = {str(f["tvdb_id"]) for f in failed if f.get("tvdb_id")}
    names = {(str(f.get("title") or "").lower(), str(f.get("year") or "")) for f in failed}
    return [t for t in titles
            if str(t.get("rating_key")) in keys or str(t.get("tmdb_id") or "-") in tmdb
            or str(t.get("tvdb_id") or "-") in tvdb
            or (str(t.get("title") or "").lower(), str(t.get("year") or "")) in names]


def _run(choices: List[dict], backup: Optional[Dict[str, Any]] = None) -> None:
    from fastapi import HTTPException
    from . import poster_mode
    from .api.batch import _execute_batch
    with _lock:
        _status.update({"state": "waiting", "error": None, "current": None})
    try:
        if not _wait_idle("scan"):
            raise RuntimeError("the library scan never finished")
        with _lock:
            _status["state"] = "running"
        for i, c in enumerate(choices):
            group = _find_group(c["group_id"])
            mode = c["mode"]
            if not group or mode == "new_only":
                _set(i, state="skipped")
                continue
            with _lock:
                _status["current"] = i
            try:
                # v1.9.160: a setup artwork backup of these libraries comes first.
                from . import full_copy
                pairs = [(m.get("serverId"), str(m.get("libraryId"))) for m in group.get("members") or []
                         if m.get("serverId") and m.get("libraryId")]
                if full_copy.pending(pairs):
                    _set(i, state="waiting")
                    logger.info("[FIRST_RUN] %s: waiting for the artwork backup of its libraries", group.get("name"))
                    full_copy.wait_for(pairs, _BACKUP_WAIT_SECONDS)
                failed: Optional[List[dict]] = []
                if backup is not None:
                    # v1.9.165: a backup was asked for, so only titles it saved are changed.
                    if not backup.get("copy_id"):
                        why = backup.get("error") or ""
                        _set(i, state="skipped", error="The artwork backup didn't start" + (f" ({why.rstrip('.')})" if why else "") +
                                                       ", so nothing was changed. Run Batch Edit once you have a backup.")
                        logger.warning("[FIRST_RUN] %s skipped: the artwork backup didn't start (%s)", group.get("name"), why or "no reason given")
                        continue
                    failed = full_copy.failed_titles(backup["copy_id"], pairs)
                if failed is None or (backup is None and full_copy.covered(pairs) is False):
                    logger.warning("[FIRST_RUN] %s skipped: the artwork backup of its libraries didn't finish", group.get("name"))
                    _set(i, state="skipped", error="The artwork backup of these libraries didn't finish, so nothing "
                                                   "was changed. Run Batch Edit once you have a backup.")
                    continue
                preset_id = c["preset_id"]
                template_id = _template_of(preset_id)
                if not template_id:
                    raise RuntimeError(f"preset {preset_id!r} not found")
                titles = _titles(group)
                left = _not_saved(titles, failed) if failed else []
                if left:
                    gone = {id(t) for t in left}
                    titles = [t for t in titles if id(t) not in gone]
                    _set(i, not_backed_up=len(left))
                    logger.warning("[FIRST_RUN] %s: %d title(s) left alone, the backup couldn't save their artwork",
                                   group.get("name"), len(left))
                    if not titles:
                        _set(i, state="skipped", error="The backup couldn't save this library's artwork, so nothing "
                                                       "was changed. Check that the server is reachable, make a new "
                                                       "backup in Settings → Backup & Restore, then run Batch Edit.")
                        continue
                keys = [t["rating_key"] for t in titles if t.get("rating_key")]
                if not keys:
                    _set(i, state="done", total=0)
                    continue
                if mode == "overlay_only":
                    if not _preset_overlay_count(template_id, preset_id):
                        _set(i, state="skipped", error="The preset has no overlays, so there is nothing to draw.")
                        continue
                    n = poster_mode.set_manual(group["id"], group.get("mediaType") or "movie", titles, "overlay_only",
                                               set_by="wizard")
                    logger.info("[FIRST_RUN] %s: %d title(s) set to Server's poster + overlays", group.get("name"), n)
                req, is_tv = _build_request(group, preset_id, template_id, keys)
                _set(i, state="running", total=len(keys))
                _remember()
                if not _wait_idle("batch"):
                    raise RuntimeError("another batch kept running")
                logger.info("[FIRST_RUN] %s: running %s on %d title(s) with %s", group.get("name"), mode, len(keys), preset_id)
                _execute_batch(req, is_tv)
                _set(i, state="done")
            except HTTPException as e:
                _set(i, state="error", error=str(e.detail))
            except Exception as e:
                logger.error("[FIRST_RUN] %s failed: %s", group.get("name"), e, exc_info=True)
                _set(i, state="error", error=str(e))
            finally:
                _remember()
        with _lock:
            _status.update({"state": "done", "current": None})
    except Exception as e:
        logger.error("[FIRST_RUN] Stopped: %s", e)
        with _lock:
            _status.update({"state": "error", "error": str(e), "current": None})
    finally:
        _remember(clear=True)


def start(choices: List[dict], backup: Optional[Dict[str, Any]] = None) -> bool:
    """Run the chosen groups in the background. False if a run is going.
    backup (v1.9.165): {copy_id, error} when an artwork backup was asked for
    first. Without a copy_id it never started, and nothing is changed."""
    clean = []
    for c in choices:
        if c.get("mode") not in MODES or c.get("mode") == "new_only" or not c.get("group_id"):
            continue
        group = _find_group(c["group_id"])
        if not group:
            continue
        design = _group_design(group, c.get("preset_id"))
        preset = design["preset_id"]
        if preset and c["mode"] in design["modes"]:
            clean.append({"group_id": c["group_id"], "mode": c["mode"], "preset_id": preset})
    if not clean:
        return False
    with _lock:
        if _status["state"] in ("waiting", "running"):
            return False
        names = {g["id"]: g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])}
        _status.update({
            "state": "waiting", "error": None, "current": None,
            "groups": [{"group_id": c["group_id"], "name": (names.get(c["group_id"]) or {}).get("name") or "",
                        "mode": c["mode"], "state": "queued", "total": 0, "error": None, "not_backed_up": 0} for c in clean],
        })
    _remember()
    threading.Thread(target=_run, args=(clean, backup), name="first-run", daemon=True).start()
    return True
