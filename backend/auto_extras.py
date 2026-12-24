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
        # v1.9.161: a backdrop preset for the TMDb backdrop (None: as it is).
        "backdrop_preset_id": g.get("autoBackdropPresetId") or None,
        # v1.9.92: title cards for a new Simposter design show, and backdrop /
        # thumb art for MediUX titles (MediUX first doesn't send those).
        "cards": bool(g.get("autoSendTitleCards")),
        "card_preset_id": g.get("cardFallbackPresetId") or None,
        # pr-116 edits: Title cards From MediUX for Simposter design shows.
        "card_source": "mediux" if g.get("titleCardSource") == "mediux" else "design",
        "mediux_backdrop": bool(g.get("mediuxSendBackdrop")),
        "mediux_thumb": bool(g.get("mediuxSendThumbArt")),
        # v1.9.94: the backdrop's source ("tmdb" or "mediux") and, for
        # MediUX, what goes out while no ranked creator has one.
        "backdrop_source": "mediux" if g.get("backdropSource") == "mediux" else "tmdb",
        "backdrop_waiting": "server" if g.get("backdropWaiting") == "server" else "tmdb",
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
               servers: Optional[List[str]] = None, mediux_backdrop: Optional[str] = None,
               mediux_thumb: Optional[str] = None, boxset: Optional[set] = None) -> Dict[str, Any]:
    """Send the group's backdrop / thumb art (and a new show's title cards)
    for one new title. Never raises. `mediux_backdrop` / `mediux_thumb`:
    MediUX first's result for this title's backdrop / thumb art, when it
    just looked (v1.9.94; thumb art from a rule, pr-116 edits). `boxset`:
    the pieces a followed boxset sends for it (send_for_boxset_title)."""
    try:
        cfg = config_for(server_id, library_id, is_tv)
        lib = dict(cfg)  # the library's own choices, before the title's rule
        # v1.9.104: the title's rule can turn each of these on or off (piece_plan.py).
        from . import piece_plan
        ov = piece_plan.extras(server_id, str(rating_key), library_id, is_tv)
        rule_mx_backdrop = ov.get("backdrop_source") == "mediux"
        rule_mx_thumb = ov.get("thumb_source") == "mediux"
        rule_mx_cards = bool(is_tv and ov["cards"] is True and ov.get("card_source") == "mediux")
        if rule_mx_backdrop:
            cfg["backdrop_source"] = "mediux"
        if ov["backdrop"] is not None:
            cfg["backdrop"] = cfg["mediux_backdrop"] = ov["backdrop"]
        if ov["thumb"] is not None:
            cfg["thumb"] = cfg["mediux_thumb"] = ov["thumb"]
            cfg["thumb_preset_id"] = ov["thumb_preset_id"] or cfg["thumb_preset_id"]
        if ov["cards"] is not None:
            cfg["cards"] = ov["cards"]
            cfg["card_preset_id"] = ov["card_preset_id"] or cfg["card_preset_id"]
        if boxset is not None:
            # The boxset's own pieces are left to it. Title cards too: the show follows a set now.
            ov = {**ov, "cards": None}
            rule_mx_cards = cfg["cards"] = False
            if "backdrop" in boxset:
                cfg["backdrop"] = rule_mx_backdrop = False
        # Title cards From MediUX (pr-116 edits): the ranked creators' cards,
        # unless the title's rule picks its own title cards. A rule's From
        # MediUX does the same for any poster choice but MediUX first.
        mediux_cards = rule_mx_cards or bool(is_tv and cfg["cards"] and cfg["card_source"] == "mediux"
                                             and ov["cards"] is None)
        want_cards = bool(is_tv and cfg["cards"] and cfg["card_preset_id"]) and not rule_mx_cards and \
            (cfg["card_source"] != "mediux" or ov["cards"] is True)
        if not (cfg["backdrop"] or cfg["thumb"] or cfg["mediux_backdrop"] or cfg["mediux_thumb"] or want_cards
                or mediux_cards):
            return {}
        sid = server_id or "plex-1"
        from . import poster_mode
        mode, _ = poster_mode.effective_for_item(server_id or "plex-1", str(rating_key), library_id, is_tv)
        result: Dict[str, Any] = {}
        server_poster = mode in ("leave_alone", "overlay_only")
        if mediux_cards and (mode == "full" or (rule_mx_cards and mode not in ("mediux", "mediux_overlay"))):
            from . import mediux_first
            result["title_cards"] = mediux_first.cards_for_new(sid, str(rating_key), library_id)
        elif want_cards and (mode == "full" or (server_poster and ov["cards"])):
            result["title_cards"] = _send_cards(sid, str(rating_key), library_id, cfg["card_preset_id"], source,
                                                any_poster=mode != "full")
        if mode in ("mediux", "mediux_overlay"):
            backdrop, thumb = cfg["mediux_backdrop"], cfg["mediux_thumb"]
        elif mode in SKIP_MODES:
            # Keep server poster titles get nothing extra, unless their rule says so.
            backdrop, thumb = ov["backdrop"] is True, ov["thumb"] is True
        else:
            backdrop, thumb = cfg["backdrop"], cfg["thumb"]
        # What the library would send for this title, for a rule's From MediUX
        # while no ranked creator has the piece (pr-116 edits).
        if mode in ("mediux", "mediux_overlay"):
            lib_backdrop, lib_thumb = lib["mediux_backdrop"], lib["mediux_thumb"]
        elif mode in SKIP_MODES:
            lib_backdrop = lib_thumb = False
        else:
            lib_backdrop, lib_thumb = lib["backdrop"], lib["thumb"]
        if rule_mx_backdrop:
            if lib["backdrop_source"] == "mediux":
                cfg["backdrop_waiting"] = lib["backdrop_waiting"] if lib_backdrop else "server"
            else:
                cfg["backdrop_waiting"] = "tmdb" if lib_backdrop else "server"
        if rule_mx_thumb and thumb:
            if mode in ("mediux", "mediux_overlay"):
                tstate = mediux_thumb or "kept"  # MediUX first looks itself
            else:
                from . import mediux_first
                tstate = mediux_first.thumb_for_new(sid, str(rating_key), library_id, is_tv)
            result["mediux_thumb"] = tstate
            thumb = tstate == "none" and lib_thumb
            if tstate == "sent" and not backdrop:
                mark_sent(sid, rating_key)
        if not (backdrop or thumb):
            if result.get("mediux_thumb"):
                return result
            if cfg["backdrop"] or cfg["thumb"]:
                logger.debug("[AUTO_EXTRAS] %s: poster plan is %s, no backdrop or thumb art sent", rating_key, mode)
            return dict(result, skipped=mode)
        if already_sent(sid, rating_key):
            logger.debug("[AUTO_EXTRAS] %s: backdrop/thumb art already sent once; not again", rating_key)
            return dict(result, skipped="already_sent")
        if backdrop and cfg["backdrop_source"] == "mediux":
            # A MediUX backdrop, followed; the TMDb one only while no ranked
            # creator has one (and only if the plan says so).
            if mode in ("mediux", "mediux_overlay"):
                state = mediux_backdrop or "kept"  # MediUX first looks itself
            else:
                from . import mediux_first
                state = mediux_first.backdrop_for_new(sid, str(rating_key), library_id, is_tv)
            result["mediux_backdrop"] = state
            backdrop = state == "none" and cfg["backdrop_waiting"] == "tmdb"
            if not (backdrop or thumb):
                if state == "sent":
                    mark_sent(sid, rating_key)
                return result
        base_options: Dict[str, Any] = {}
        if template_id and preset_id:
            from . import database as db
            p = db.get_preset(template_id, preset_id)
            base_options = dict((p or {}).get("options") or {})
        targets = list(servers or cfg["servers"] or [server_id or "plex-1"])
        req = SimpleNamespace(
            send_backdrops=backdrop, send_thumb_art=thumb, thumb_preset_id=cfg["thumb_preset_id"],
            backdrop_preset_id=cfg.get("backdrop_preset_id"),
            template_id=template_id or "uniformlogo", send_to_plex="plex-1" in targets,
            targets=[t for t in targets if t != "plex-1"], library_id=library_id,
        )
        from . import batch_art
        out = batch_art.send_extras(str(rating_key), req, is_tv, base_options)
        if any((out.get(k) or {}).get("sent") for k in ("backdrop", "thumb_art")):
            mark_sent(sid, rating_key)
        logger.info("[AUTO_EXTRAS] %s (%s): %s", rating_key, source, out)
        return dict(out, **result)
    except Exception as e:
        logger.warning("[AUTO_EXTRAS] %s: backdrop/thumb art failed: %s", rating_key, e)
        return {"error": str(e)}


def send_for_boxset_title(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
                          template_id: Optional[str], preset_id: Optional[str], auto_send: bool,
                          source: str = "auto", tmdb_id=None, tvdb_id=None,
                          servers: Optional[List[str]] = None) -> Dict[str, Any]:
    """A new title a followed boxset sends the poster of (v1.9.165): the
    library's backdrop and thumb art still go out, unless the boxset has that
    piece. {} for any other title. Never raises."""
    if not auto_send:
        return {}
    from . import poster_mode
    pieces = poster_mode.boxset_pieces(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
    if pieces is None:
        return {}
    return send_after(server_id, rating_key, library_id, is_tv, template_id, preset_id, source,
                      servers=servers, boxset=pieces)


def _send_cards(server_id: str, rating_key: str, library_id: Optional[str], preset_id: str,
                source: str, any_poster: bool = False) -> Dict[str, Any]:
    """Title cards for every episode of a new Simposter design show (v1.9.92),
    once per show (title_cards.title_card_shows). Followed shows are left to
    their set. any_poster (v1.9.104): a rule turned title cards on for a show
    that keeps its server poster."""
    from . import poster_mode, title_cards as tc, set_fallbacks, piece_plan
    if any_poster:
        if not piece_plan.seasons_drawn_for_server_poster(server_id, rating_key, library_id):
            return {"skipped": "follows a MediUX set"}
    elif poster_mode.gate(server_id, rating_key, library_id, True) != "full":
        return {"skipped": "not Simposter design"}
    if not set_fallbacks.card_preset(server_id, library_id, preset_id):
        return {"skipped": "no title card preset"}
    ids = tc.tmdb_ids_for_show(rating_key=rating_key, server_id=server_id)
    if not ids:
        return {"skipped": "show not in the cache"}
    tmdb_id = sorted(ids)[0]
    from . import mediux_follow as mf
    gid, _copies = mf._copies(server_id, str(library_id or ""), "tv", tmdb_id, None)
    if any(int(r["tmdb_id"]) == tmdb_id and r["group_id"] == gid for r in tc.card_shows({tmdb_id})):
        return {"skipped": "cards made before"}
    res = tc.render_cards(server_id, str(library_id or ""), tmdb_id, None, preset_id, source=source)
    logger.info("[AUTO_EXTRAS] %s: %d of %d title cards made with %s", rating_key, res.get("sent", 0),
                res.get("total", 0), preset_id)
    return {"sent": res.get("sent", 0), "errors": (res.get("errors") or [])[:3]}
