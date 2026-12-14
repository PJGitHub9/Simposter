"""What webhooks and auto-generate send for a new title, per library group (v1.9.80).

Each LibraryGroup has autoSendPoster (default on: the behaviour before),
autoSendBackdrop and autoSendThumbArt (default off), and autoThumbPresetId
(a thumb art preset; None means the poster preset fitted to 16:9, as in Batch
Edit). Backdrop and thumb art go through batch_art.send_extras, the same code
Batch Edit uses, to the title's copies in the group. Titles whose poster plan
is Keep server poster or MediUX get nothing extra: their art is not Simposter's.
Each title gets its extras once (table auto_extras_sent): webhooks can fire many
times for one title (Sonarr episode imports, Tautulli plays), and a backdrop or
thumb art someone changed by hand afterwards is not sent over again.
"""
import logging
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

logger = logging.getLogger("simposter")

SKIP_MODES = ("leave_alone", "mediux", "mediux_overlay")


def _media(is_tv: bool) -> str:
    return "tv" if is_tv else "movie"


def config_for(server_id: Optional[str], library_id: Optional[str], is_tv: bool) -> Dict[str, Any]:
    from . import config
    group = None
    if library_id:
        group = config.get_library_group_for(server_id or "plex-1", str(library_id), _media(is_tv))
    g = group or {}
    return {
        "poster": g.get("autoSendPoster", True) is not False,
        "backdrop": bool(g.get("autoSendBackdrop")),
        "thumb": bool(g.get("autoSendThumbArt")),
        "thumb_preset_id": g.get("autoThumbPresetId") or None,
        "servers": sorted({str(m.get("serverId")) for m in g.get("members") or [] if m.get("serverId")}),
    }


def _ensure_table(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS auto_extras_sent ("
                 "server_id TEXT NOT NULL, rating_key TEXT NOT NULL, sent_at TEXT, "
                 "PRIMARY KEY (server_id, rating_key))")


def already_sent(server_id: str, rating_key: str) -> bool:
    from . import database as db
    with db.get_db() as conn:
        _ensure_table(conn)
        return conn.execute("SELECT 1 FROM auto_extras_sent WHERE server_id=? AND rating_key=?",
                            (server_id, str(rating_key))).fetchone() is not None


def mark_sent(server_id: str, rating_key: str) -> None:
    from . import database as db
    with db.get_db() as conn:
        _ensure_table(conn)
        conn.execute("INSERT OR REPLACE INTO auto_extras_sent (server_id, rating_key, sent_at) "
                     "VALUES (?, ?, datetime('now'))", (server_id, str(rating_key)))
        conn.commit()


def poster_on(server_id: Optional[str], library_id: Optional[str], is_tv: bool) -> bool:
    return config_for(server_id, library_id, is_tv)["poster"]


def send_after(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
               template_id: Optional[str], preset_id: Optional[str], source: str = "auto",
               servers: Optional[List[str]] = None) -> Dict[str, Any]:
    """Send the group's backdrop / thumb art for one new title. Never raises."""
    try:
        cfg = config_for(server_id, library_id, is_tv)
        if not (cfg["backdrop"] or cfg["thumb"]):
            return {}
        sid = server_id or "plex-1"
        if already_sent(sid, rating_key):
            logger.debug("[AUTO_EXTRAS] %s: backdrop/thumb art already sent once; not again", rating_key)
            return {"skipped": "already_sent"}
        from . import poster_mode
        mode, _ = poster_mode.effective_for_item(server_id or "plex-1", str(rating_key), library_id, is_tv)
        if mode in SKIP_MODES:
            logger.info("[AUTO_EXTRAS] %s: poster plan is %s, no backdrop or thumb art sent", rating_key, mode)
            return {"skipped": mode}
        base_options: Dict[str, Any] = {}
        if template_id and preset_id:
            from . import database as db
            p = db.get_preset(template_id, preset_id)
            base_options = dict((p or {}).get("options") or {})
        targets = list(servers or cfg["servers"] or [server_id or "plex-1"])
        req = SimpleNamespace(
            send_backdrops=cfg["backdrop"], send_thumb_art=cfg["thumb"], thumb_preset_id=cfg["thumb_preset_id"],
            template_id=template_id or "uniformlogo", send_to_plex="plex-1" in targets,
            targets=[t for t in targets if t != "plex-1"], library_id=library_id,
        )
        from . import batch_art
        out = batch_art.send_extras(str(rating_key), req, is_tv, base_options)
        if any((out.get(k) or {}).get("sent") for k in ("backdrop", "thumb_art")):
            mark_sent(sid, rating_key)
        logger.info("[AUTO_EXTRAS] %s (%s): %s", rating_key, source, out)
        return out
    except Exception as e:
        logger.warning("[AUTO_EXTRAS] %s: backdrop/thumb art failed: %s", rating_key, e)
        return {"error": str(e)}
