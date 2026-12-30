"""Overlays on the server's own title cards (v1.9.128).

A TV library's artwork plan can keep the episodes' own images (the title cards
the media server has) and draw overlays on them: Title cards, From "Keep the
server's", Overlays from: a title card preset, whose overlay list (title card
overlays, in drawing order) is drawn (LibraryGroup field
titleCardOverlayPresetId). A rule can do the same for its shows (its Title
cards piece {send: false, overlayPresetId}), or turn them off ({send: false}
with no preset). They are drawn on a 16:9 canvas. Since the pr-116 edits the
overlays come from a preset, like posters, instead of a list on the library.

It works like Overlay only posters (overlay_only.py): the server's image is
kept as a clean copy in config/cache/title_card_base/, and the overlays are
always drawn on that copy, never on a card that already has them. The image on
the server is only downloaded when it may have changed: its change stamp
(title_cards.episodes(); Plex thumb path, Jellyfin/Emby ImageTags.Primary)
differs from the one recorded after the last look or upload. A changed image is
compared with the fingerprint of what Simposter last uploaded, so a server that
only re-encoded it isn't taken for a new image.

Values: an episode is checked like a poster of its season (the season's
Maintainerr and Seerr data, the show's ids, ratings and media info), with
poster_level "episode" and {episode_code} (S01E05), {episode_title} and
{episode} for text layers. A card with no overlay that applies is left as the
server has it.

Shows that are Leave alone are skipped. A show whose plan draws no overlays any
more (MediUX, a rule that turns them off or sends Simposter's own cards) gets
the server's own images back. A show whose plan can't be read is left as it is
and the run says so (it never draws overlays it isn't sure about).

When: every Overlay Refresh run of the library group (overlay_refresh.run_group
calls run_for_group; one episode listing per show and server), and a couple of
minutes after Sonarr or Tautulli report new episodes (on_new_episodes). Turning
the overlays off puts the clean copies back on the next run.

Cards Simposter made itself (a MediUX set, a title card preset) are left alone:
they are in title_card_sent. Sending one of those to an episode drops its
record here (forget(), called from title_cards._remember_sent). One made with a
title card preset whose image was replaced on the server since (say by a
metadata refresh) is the server's own card again when the show's plan draws
overlays on those (_replaced_on_server). Re-send all doesn't look for that: it
sends again what Simposter has.

MediUX title cards with Simposter's overlays (pr-116 edits): a title card
preset's overlays can be drawn on the cards Simposter takes from MediUX sets.
Which preset (mediux_card_preset()): the one picked for the show in the title
window's MediUX import, else the show's rule (a Title cards: From MediUX
piece's mediuxOverlayPresetId, "none" for none; a MediUX rule's
cardOverlayPresetId), else the library's (mediuxCardOverlayPresetId, when its titles get their
posters from MediUX). Such a card is recorded like a designed card (template
DESIGNED, the MediUX card as its clean copy), so Overlay Refresh keeps its
overlays current, follows a change of preset, and puts the card back as
MediUX made it when the overlays are turned off.
"""
from __future__ import annotations

import io
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import database as db
from .config import logger
from .db_compact import fp_from_db, fp_to_db

CANVAS = (2000, 1125)  # templates/canvas.py CANVAS_SIZES["thumb"]
KEY_PREFIX = "card:"
POSTER_LEVEL = "episode"
TEMPLATE = "uniformlogo"  # the overlay engine's template when drawing
CARD_TEMPLATE = "titlecard"  # title_cards.TITLECARD_TEMPLATE: where the presets live
LOG = "[TITLE_CARD_OVERLAYS]"
_FORMAT_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
_RETRY_SECONDS = 15 * 60

_TABLE = (
    "CREATE TABLE IF NOT EXISTS title_card_overlays ("
    "server_id TEXT NOT NULL, item_id TEXT NOT NULL, group_id TEXT, show_key TEXT, tmdb_id INTEGER, "
    "season INTEGER, episode INTEGER, label TEXT, template_id TEXT, preset_id TEXT, summary TEXT, "
    "signature TEXT, fingerprint TEXT, stamp TEXT, updated_at TEXT, drawn TEXT, facts TEXT, sent_hash TEXT, "
    "PRIMARY KEY (server_id, item_id))"
)
# v2.2.0-beta.31: drawn = ids of the overlays that drew something on the card
# at its last check, facts = the values their rules checked then (both kept out
# of the signature), so an overlay or preset edit only re-checks the cards it
# can change (cards_for_overlay / cards_for_preset_change). NULL: not known yet,
# the card is always checked. sent_hash = sha1 of the bytes last uploaded, so
# a redraw that comes out byte for byte the same isn't sent again.
_NEW_COLUMNS = ("drawn", "facts", "sent_hash")
_migrated: Set[str] = set()
# fingerprint: of the card Simposter last uploaded to the episode (NULL: the
# server shows its own image). stamp: the server's change stamp after that
# upload, or when the image was last looked at.

# One run at a time: an Overlay Refresh run and a new-episode run never
# upload the same card side by side.
_lock = threading.RLock()
_UNSET: Any = object()


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def library_preset(group: Optional[Dict[str, Any]]) -> Optional[str]:
    """The title card preset whose overlays the Library default draws on the
    server's own title cards, or None."""
    g = group or {}
    if g.get("mediaType") == "movie":
        return None
    if g.get("posterModeDefault") in ("mediux", "mediux_overlay"):
        return None  # MediUX title cards: a stored choice waits for a switch back
    pid = g.get("titleCardOverlayPresetId")
    return str(pid) if pid else None


def _rule_presets(group: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for r in group.get("posterModeRules") or []:
        c = ((r or {}).get("pieces") or {}).get("titlecard") if isinstance(r, dict) else None
        if isinstance(c, dict) and c.get("send") is False and c.get("overlayPresetId"):
            out.append(str(c["overlayPresetId"]))
    return out


def group_setting(group: Optional[Dict[str, Any]]) -> Optional[List[str]]:
    """The title card presets whose overlays this TV group draws on the
    server's own title cards (the Library default's and its rules'), or None."""
    g = group or {}
    if g.get("mediaType") == "movie":
        return None
    ids: List[str] = []
    for pid in [library_preset(g)] + _rule_presets(g) + mediux_presets(g):
        if pid and pid not in ids:
            ids.append(pid)
    return ids or None


# --------------------------------------------------------------------------
# MediUX title cards with overlays
# --------------------------------------------------------------------------

MEDIUX_MODES = ("mediux", "mediux_overlay")
_MX_TABLE = ("CREATE TABLE IF NOT EXISTS title_card_mediux_overlay (group_id TEXT NOT NULL, item_key TEXT NOT NULL, "
             "preset_id TEXT, updated_at TEXT, PRIMARY KEY (group_id, item_key))")


def mediux_library_preset(group: Optional[Dict[str, Any]]) -> Optional[str]:
    """The title card preset whose overlays go on the MediUX title cards of
    this library's titles, when its titles get their posters from MediUX or
    its title cards are From MediUX (titleCardSource)."""
    g = group or {}
    if g.get("mediaType") == "movie" or (g.get("posterModeDefault") not in MEDIUX_MODES
                                         and g.get("titleCardSource") != "mediux"):
        return None
    pid = g.get("mediuxCardOverlayPresetId")
    return str(pid) if pid else None


def _choice_rows(group_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        conn.execute(_MX_TABLE)
        sql, args = "SELECT group_id, item_key, preset_id FROM title_card_mediux_overlay", []
        if group_id is not None:
            sql += " WHERE group_id = ?"
            args.append(str(group_id))
        return [dict(zip(("group_id", "item_key", "preset_id"), r)) for r in conn.execute(sql, args).fetchall()]


def mediux_presets(group: Dict[str, Any]) -> List[str]:
    """Every title card preset this group draws on MediUX title cards."""
    out: List[str] = []
    pid = mediux_library_preset(group)
    if pid:
        out.append(pid)
    for r in group.get("posterModeRules") or []:
        if isinstance(r, dict) and r.get("mode") in MEDIUX_MODES and r.get("cardOverlayPresetId"):
            out.append(str(r["cardOverlayPresetId"]))
        tc = ((r.get("pieces") or {}).get("titlecard") if isinstance(r, dict) else None) or {}
        if isinstance(tc, dict) and tc.get("source") == "mediux" and tc.get("mediuxOverlayPresetId") \
                and tc.get("mediuxOverlayPresetId") != "none":
            out.append(str(tc["mediuxOverlayPresetId"]))  # a rule's Title cards: From MediUX
    try:
        out += [str(r["preset_id"]) for r in _choice_rows(str(group.get("id") or "")) if r.get("preset_id")]
    except Exception as e:
        logger.debug("%s Picked MediUX card designs: %s", LOG, e)
    return out


def mediux_choice(group_id: str, item_key: str) -> Tuple[bool, Optional[str]]:
    """(picked, preset) for a show's MediUX title cards picked in the title window."""
    with db.get_db() as conn:
        conn.execute(_MX_TABLE)
        r = conn.execute("SELECT preset_id FROM title_card_mediux_overlay WHERE group_id = ? AND item_key = ?",
                         (str(group_id), str(item_key))).fetchone()
    return (True, r[0] or None) if r else (False, None)


def _rule_or_library(group: Dict[str, Any], server_id: str, rating_key: str, library_id: Optional[str],
                     tmdb_id=None, tvdb_id=None, strict: bool = False) -> Optional[str]:
    from . import piece_plan
    rule = piece_plan.title_rule(server_id, str(rating_key), library_id, True, tmdb_id, tvdb_id, strict=strict)
    tc = piece_plan.rule_piece(rule, "titlecard")
    if piece_plan.from_mediux(tc) and tc.get("mediuxOverlayPresetId"):
        # A rule's Title cards: From MediUX with its own overlays, or "none"
        # (pr-116 edits); unset falls through to the rule's or library's.
        pid = tc["mediuxOverlayPresetId"]
        return None if pid == "none" else str(pid)
    if rule and rule.get("mode") in MEDIUX_MODES and rule.get("cardOverlayPresetId"):
        return str(rule["cardOverlayPresetId"])
    return mediux_library_preset(group)


def set_mediux_choice(group: Dict[str, Any], item_key: str, preset_id: Optional[str], server_id: str,
                      rating_key: str, library_id: Optional[str], tmdb_id=None, tvdb_id=None) -> None:
    """The title window's MediUX import picked this preset (None: none) for the
    show's MediUX title cards. Kept only when it differs from what the rule or
    library gives, so a later change there still reaches the show."""
    gid = str(group.get("id") or "")
    try:
        same = (_rule_or_library(group, server_id, rating_key, library_id, tmdb_id, tvdb_id) or None) == \
            (preset_id or None)
    except Exception:
        same = False
    with db.get_db() as conn:
        conn.execute(_MX_TABLE)
        if same:
            conn.execute("DELETE FROM title_card_mediux_overlay WHERE group_id = ? AND item_key = ?", (gid, item_key))
        else:
            conn.execute("INSERT OR REPLACE INTO title_card_mediux_overlay (group_id, item_key, preset_id, updated_at) "
                         "VALUES (?, ?, ?, datetime('now'))", (gid, str(item_key), preset_id or None))
        conn.commit()


def mediux_card_preset(group: Optional[Dict[str, Any]], server_id: str, rating_key: str, library_id: Optional[str],
                       tmdb_id=None, tvdb_id=None, strict: bool = False) -> Optional[str]:
    """The title card preset whose overlays go on this show's MediUX title
    cards (see the module docstring), or None. A preset with no overlays
    counts as none. strict: raise when the show's rules can't be read."""
    from . import custom_posters
    g = group or {}
    pid: Optional[str] = None
    key = custom_posters._item_key("tv", tmdb_id, tvdb_id)
    picked = False
    if key and g.get("id"):
        picked, pid = mediux_choice(str(g["id"]), key)
    if not picked:
        pid = _rule_or_library(g, server_id, rating_key, library_id, tmdb_id, tvdb_id, strict=strict)
    return pid if pid and preset_lists(pid)[0] else None


def preset_lists(preset_id: Optional[str]) -> Tuple[List[str], List[str]]:
    """(ids, below) of a title card preset's overlay list; ([], []) for None
    or a preset that's gone."""
    if not preset_id:
        return [], []
    from .overlay_only import _overlay_lists
    try:
        return _overlay_lists(CARD_TEMPLATE, preset_id, None, None)
    except Exception as e:
        logger.debug("%s Overlays of title card design %s: %s", LOG, preset_id, e)
        return [], []


def presets_using(config_id: str) -> List[str]:
    """Title card presets whose overlay list has this overlay."""
    out = []
    try:
        block = (db.get_all_presets() or {}).get(CARD_TEMPLATE) or {}
    except Exception:
        return out
    for p in block.get("presets") or []:
        if p.get("id") and config_id in preset_lists(str(p["id"]))[0]:
            out.append(str(p["id"]))
    return out


def _groups() -> List[Dict[str, Any]]:
    return list((db.get_ui_settings() or {}).get("libraryGroups") or [])


def any_configured() -> bool:
    try:
        return any(group_setting(g) for g in _groups())
    except Exception:
        return False


def prepare_states(group: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Stand-ins for overlay_refresh.prepare_data(), so a run fetches the
    Maintainerr/Seerr data and lists the title card overlays use."""
    out = []
    pids = list(group_setting(group) or [])
    try:  # designed cards' own presets too
        for r in group_rows(str(group.get("id") or "")):
            pid = r.get("preset_id")
            if r.get("template_id") == DESIGNED and pid and pid not in pids:
                pids.append(str(pid))
    except Exception as e:
        logger.debug("%s Designs of the group's designed cards: %s", LOG, e)
    for pid in pids:
        ids, below = preset_lists(pid)
        if ids:
            out.append({"template_id": TEMPLATE, "preset_id": None, "media_type": "tv",
                        "options": {"overlay_config_ids": ids, "overlay_config_ids_below": below}})
    return out


# Keys of a run's result items: "card:{server}:{show}:{episode}".
def item_key(server_id: str, show_key: str, item_id: str) -> str:
    return f"{KEY_PREFIX}{server_id}:{show_key}:{item_id}"


def parse_keys(keys: List[str]) -> Dict[Tuple[str, str], Set[str]]:
    """{(server, show): {episode keys}} from result item keys (others ignored)."""
    out: Dict[Tuple[str, str], Set[str]] = {}
    for k in keys or []:
        if not isinstance(k, str) or not k.startswith(KEY_PREFIX):
            continue
        parts = k[len(KEY_PREFIX):].split(":", 2)
        if len(parts) == 3 and all(parts):
            out.setdefault((parts[0], parts[1]), set()).add(parts[2])
    return out


# --------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------

def _ensure(conn) -> None:
    conn.execute(_TABLE)
    where = str(getattr(db, "DB_PATH", ""))
    if where in _migrated:
        return
    have = {r[1] for r in conn.execute("PRAGMA table_info(title_card_overlays)").fetchall()}
    for col in _NEW_COLUMNS:
        if col not in have:
            conn.execute(f"ALTER TABLE title_card_overlays ADD COLUMN {col} TEXT")
    conn.commit()
    _migrated.add(where)


def _loads(value: Any, default: Any) -> Any:
    if value is None or value == "":
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _dumps(value: Any) -> Optional[str]:
    return None if value is None else json.dumps(value, sort_keys=True)


def _rows(server_id: str, show_key: Optional[str] = None, group_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    sql, args = "SELECT * FROM title_card_overlays WHERE server_id = ?", [server_id]
    if show_key is not None:
        sql += " AND show_key = ?"
        args.append(str(show_key))
    if group_id is not None:
        sql += " AND group_id = ?"
        args.append(group_id)
    with db.get_db() as conn:
        _ensure(conn)
        out = {}
        for r in conn.execute(sql, args).fetchall():
            row = dict(r)
            row["fingerprint"] = fp_from_db(row.get("fingerprint"))  # bytes since v2.2.0-beta.33
            row["summary"] = _loads(row.get("summary"), [])
            row["drawn"] = _loads(row.get("drawn"), None)
            row["facts"] = _loads(row.get("facts"), None)
            out[str(row["item_id"])] = row
        return out


def group_rows(group_id: str) -> List[Dict[str, Any]]:
    with db.get_db() as conn:
        _ensure(conn)
        rows = [dict(r) for r in conn.execute(
            "SELECT server_id, item_id, show_key, label, fingerprint, preset_id, template_id FROM title_card_overlays "
            "WHERE group_id = ?",
            (group_id,)).fetchall()]
    for row in rows:
        row["fingerprint"] = fp_from_db(row.get("fingerprint"))
    return rows


def count(group_id: str) -> int:
    """Episodes of the group whose card has Simposter's overlays now."""
    try:
        with db.get_db() as conn:
            _ensure(conn)
            return int(conn.execute("SELECT COUNT(*) FROM title_card_overlays WHERE group_id = ? "
                                    "AND fingerprint IS NOT NULL", (group_id,)).fetchone()[0])
    except Exception:
        return 0


def _save(row: Dict[str, Any]) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute(
            "INSERT OR REPLACE INTO title_card_overlays (server_id, item_id, group_id, show_key, tmdb_id, season, "
            "episode, label, template_id, preset_id, summary, signature, fingerprint, stamp, updated_at, "
            "drawn, facts, sent_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?, ?, ?)",
            (row["server_id"], str(row["item_id"]), row.get("group_id"), str(row.get("show_key") or ""),
             row.get("tmdb_id"), row.get("season"), row.get("episode"), row.get("label"), row.get("template_id"),
             row.get("preset_id"), json.dumps(row.get("summary") or []), row.get("signature"),
             fp_to_db(row.get("fingerprint")), row.get("stamp"), _dumps(row.get("drawn")), _dumps(row.get("facts")),
             row.get("sent_hash")))
        conn.commit()


def _note_checked(updates: List[Tuple[Any, ...]]) -> None:
    """Record, for unchanged cards, what the check saw (drawn overlays, the
    values their rules checked, summary, stamp), in one write per show:
    [(server_id, item_id, drawn, facts, summary, signature, stamp, preset_id,
    group_id)]. Only cards whose stored values differ are passed in."""
    if not updates:
        return
    with db.get_db() as conn:
        _ensure(conn)
        conn.executemany(
            "UPDATE title_card_overlays SET drawn = ?, facts = ?, summary = ?, signature = ?, stamp = ?, "
            "preset_id = ?, group_id = ?, updated_at = datetime('now') WHERE server_id = ? AND item_id = ?",
            [(_dumps(d), _dumps(f), json.dumps(sm or []), sig, st, pid, gid, sid, str(key))
             for sid, key, d, f, sm, sig, st, pid, gid in updates])
        conn.commit()


def _set_stamp(server_id: str, item_id: str, stamp: Optional[str]) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute("UPDATE title_card_overlays SET stamp = ? WHERE server_id = ? AND item_id = ?",
                     (stamp, server_id, str(item_id)))
        conn.commit()


def _delete(server_id: str, item_id: str) -> None:
    with db.get_db() as conn:
        _ensure(conn)
        conn.execute("DELETE FROM title_card_overlays WHERE server_id = ? AND item_id = ?", (server_id, str(item_id)))
        conn.commit()
    from . import shared_files
    shared_files.release(clean_path(server_id, item_id))


def forget(server_id: str, item_id: str) -> None:
    """Simposter sent a card of its own to this episode: stop drawing on it."""
    _delete(server_id, item_id)


def remove_server(server_id: str) -> int:
    """A media server was removed: drop its records and clean copies."""
    with db.get_db() as conn:
        _ensure(conn)
        n = conn.execute("DELETE FROM title_card_overlays WHERE server_id = ?", (server_id,)).rowcount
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


# --------------------------------------------------------------------------
# Clean copies
# --------------------------------------------------------------------------

def _clean_dir() -> Path:
    from .config import settings
    d = Path(settings.CONFIG_DIR) / "cache" / "title_card_base"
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


def leftover_bases() -> List[Path]:
    """Clean copies nothing will draw on again, for Settings -> Cleanup
    (v2.2.0-beta.27): a copy with no record here, or whose show is in no
    library any more as of the last scan (a show Jellyfin re-imported under a
    new id keeps its old episodes' copies otherwise). Never lists anything
    when no show is known yet (no library scanned)."""
    from .database import get_all_known_rating_keys
    try:
        shows = {str(k) for k in get_all_known_rating_keys()}
    except Exception:
        shows = set()
    kept: Dict[str, Optional[str]] = {}
    try:
        with db.get_db() as conn:
            _ensure(conn)
            for r in conn.execute("SELECT server_id, item_id, show_key FROM title_card_overlays").fetchall():
                kept[f"{_safe(r[0])}__{_safe(r[1])}"] = str(r[2] or "") or None
    except Exception as e:
        logger.debug("%s Leftover scan: %s", LOG, e)
        return []
    out: List[Path] = []
    try:
        for f in _clean_dir().iterdir():
            if not f.is_file() or f.name.endswith(".tmp"):
                continue
            if f.stem not in kept:
                out.append(f)
            elif shows and kept[f.stem] and kept[f.stem] not in shows:
                out.append(f)
    except OSError:
        pass
    return out


def _read_clean(server_id: str, item_id: str) -> Optional[bytes]:
    path = clean_path(server_id, item_id)
    try:
        return path.read_bytes() if path is not None else None
    except OSError:
        return None


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def episode_options(show: Dict[str, Any], ep: Dict[str, Any], template_id: str, preset_id: Optional[str],
                    ids: List[str], below: List[str], season_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Render options for one episode's card: the season's metadata plus the
    episode's own values."""
    sn, en = int(ep["season"]), int(ep["episode"])
    meta = dict(season_meta)
    meta.update(media_server=show["server_id"], season_number=sn, poster_level=POSTER_LEVEL,
                episode=en, episode_code=f"S{sn:02d}E{en:02d}", episode_title=ep.get("title") or "")
    if ep.get("key"):
        meta["episode_rating_key"] = str(ep["key"])  # its own Maintainerr collections
    meta["show_rating_key"] = str(show["rating_key"])  # watched state (spoiler blur, v2.1.0)
    if not meta.get("labels"):
        try:  # the show's labels, for a label rule on its title cards (Plex, Jellyfin/Emby tags)
            meta["labels"] = db.get_tv_labels(str(show["rating_key"]))
        except Exception:
            pass
    if show.get("title"):
        meta.setdefault("movie_title", show["title"])
    if show.get("year"):
        meta.setdefault("movie_year", str(show["year"]))
    if show.get("tvdb_id") and not meta.get("tvdb_id"):
        meta["tvdb_id"] = show["tvdb_id"]
    return {"overlay_config_ids": list(ids), "overlay_config_ids_below": list(below), "preset_id": preset_id,
            "metadata": meta, "season_number": sn}


def season_metadata(show: Dict[str, Any], season_key: Optional[str]) -> Dict[str, Any]:
    """What a season poster of this season would be checked against (the
    season's id for its Maintainerr data; the show's when the server doesn't
    say which season an episode is in)."""
    from .config import inject_plex_media_metadata
    opts: Dict[str, Any] = {"metadata": {}}
    try:
        inject_plex_media_metadata(opts, season_key or show["rating_key"], tmdb_id=show.get("tmdb_id"), is_tv=True,
                                   log_prefix=f"{LOG} ")
    except Exception as e:
        logger.debug("%s Metadata for %s failed: %s", LOG, show.get("title"), e)
    meta = dict(opts.get("metadata") or {})
    meta.setdefault("media_type", "tv")
    if show.get("tmdb_id") and not meta.get("tmdb_id"):
        meta["tmdb_id"] = show["tmdb_id"]
    return meta


def summarize(options: Dict[str, Any], template_id: str) -> Tuple[List[dict], str]:
    summary, sig, _drawn, _facts = summarize_full(options, template_id)
    return summary, sig


def summarize_full(options: Dict[str, Any], template_id: str) -> Tuple[List[dict], str, List[str], Dict[str, Any]]:
    """(summary, signature, drawn overlay ids, condition values) of one card.
    The last two aren't part of the signature (v2.2.0-beta.31)."""
    from .templates.universal import overlay_signature, overlay_summary
    facts: Dict[str, Any] = {}
    drawn: List[str] = []
    summary = overlay_summary(options, template_id, facts, None, drawn)
    labels = (options.get("metadata") or {}).get("labels")
    facts.setdefault("label", sorted({str(x) for x in (labels or []) if x not in (None, "")}))
    return summary, overlay_signature(summary), drawn, facts


def _sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha1(data).hexdigest()


def render(base: bytes, options: Dict[str, Any], template_id: str) -> bytes:
    """The card with the overlays drawn on it, as JPEG bytes."""
    from .overlay_only import render_overlay_only
    img = render_overlay_only(base, options, template_id=template_id, size=CANVAS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92, subsampling=0)
    return buf.getvalue()


# --------------------------------------------------------------------------
# Title cards Simposter designs (pr-116 edits)
# --------------------------------------------------------------------------
# A card made with a title card preset (title_cards.render_cards, send_one)
# gets that preset's overlays, drawn for its episode. The card as designed is
# kept as the clean copy and the record has template_id DESIGNED, so Overlay
# Refresh redraws it from that copy when the overlay's result changes (an
# episode joining a Maintainerr collection), with the preset's saved list.

DESIGNED = "titlecard-design"


def option_lists(options: Optional[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    """(ids, below) of a title card preset's options as the designer has them."""
    from .overlay_only import _overlay_lists
    o = options or {}
    return _overlay_lists(CARD_TEMPLATE, None, None, {"ids": o.get("overlay_config_ids") or [],
                                                     "below": o.get("overlay_config_ids_below") or []})


def designed_card(show: Dict[str, Any], ep: Dict[str, Any], base: bytes, ids: List[str], below: List[str],
                  preset_id: Optional[str], group_id: Optional[str],
                  seasons: Optional[Dict[Any, Dict[str, Any]]] = None) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    """(card to send, record to keep) for a designed card: `base` with the
    overlays `ids` drawn for this episode of this show copy. The record is
    None when there are no overlays. `seasons` caches season metadata."""
    if not ids:
        return base, None
    from . import poster_drift
    season_key = ep.get("season_key") or None
    cache = seasons if seasons is not None else {}
    if season_key not in cache:
        cache[season_key] = season_metadata(show, season_key)
    opts = episode_options(show, ep, TEMPLATE, None, ids, below, cache[season_key])
    summary, sig, drawn, facts = summarize_full(opts, TEMPLATE)
    payload = render(base, opts, TEMPLATE) if summary else base
    record = {"server_id": show["server_id"], "item_id": str(ep["key"]), "group_id": group_id,
              "show_key": str(show["rating_key"]), "tmdb_id": show.get("tmdb_id"), "season": int(ep["season"]),
              "episode": int(ep["episode"]), "label": _label(show, ep), "template_id": DESIGNED,
              "preset_id": preset_id or None, "summary": summary, "signature": sig,
              "fingerprint": poster_drift.fingerprint(payload) if summary else None, "stamp": None,
              "drawn": drawn, "facts": facts, "sent_hash": _sha(payload) if summary else None}
    return payload, record


def keep_designed(record: Optional[Dict[str, Any]], base: bytes) -> None:
    """After the designed card was sent: keep its clean copy and record, so
    Overlay Refresh keeps its overlays current. Call after title_cards._send
    (which drops the episode's old record)."""
    if not record:
        return
    try:
        _save_clean(record["server_id"], record["item_id"], base)
        _save(record)
    except Exception as e:
        logger.debug("%s Couldn't keep the designed card of %s: %s", LOG, record.get("label"), e)


def design_metadata(tmdb_id: Any, season: int, episode: int, server_id: Optional[str] = None) -> Dict[str, Any]:
    """What an overlay on this episode's designed card is checked against (as
    when it's sent): the values of a copy of the show that has the episode,
    `server_id`'s first. {} when no copy has it. For the designer's preview."""
    from . import title_cards as tc
    try:
        tid = int(tmdb_id)
    except (TypeError, ValueError):
        return {}
    with db.get_db() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT rating_key, title, year, tmdb_id, tvdb_id, COALESCE(server_id, 'plex-1') AS server_id, library_id "
            "FROM tv_cache WHERE tmdb_id = ?", (tid,)).fetchall()]
    rows.sort(key=lambda r: (r["server_id"] != server_id, r["server_id"] != "plex-1"))
    for r in rows:
        if _card_type(r["server_id"]) is None:
            continue
        try:
            ep = next((e for e in tc.episodes(r["server_id"], str(r["rating_key"]))
                       if int(e["season"]) == int(season) and int(e["episode"]) == int(episode)), None)
        except Exception as e:
            logger.debug("%s Episodes of %s on %s: %s", LOG, r.get("title"), r["server_id"], e)
            continue
        if not ep:
            continue
        show = {**r, "rating_key": str(r["rating_key"])}
        meta = episode_options(show, ep, TEMPLATE, None, [], [], season_metadata(show, ep.get("season_key") or None))
        return dict(meta["metadata"])
    return {}


# --------------------------------------------------------------------------
# Shows
# --------------------------------------------------------------------------

def _card_type(server_id: str) -> Optional[str]:
    """plex / jellyfin / emby / silo when the server takes title cards."""
    from . import mediux_follow as mf, title_cards as tc
    try:
        typ = mf._server_type(server_id)
    except Exception:
        return None
    if typ not in tc.SERVER_TYPES:
        return None
    if typ == "silo" and not tc._silo_takes_stills(server_id):
        return None
    return typ


def group_shows(group: Dict[str, Any], tmdb_ids: Optional[Set[int]] = None) -> List[Dict[str, Any]]:
    """Every show of the group, one entry per server copy."""
    from .overlay_refresh import group_pairs
    out: List[Dict[str, Any]] = []
    with db.get_db() as conn:
        for server_id, library_id in group_pairs(group):
            for r in conn.execute(
                    "SELECT rating_key, title, year, tmdb_id, tvdb_id FROM tv_cache "
                    "WHERE COALESCE(server_id, 'plex-1') = ? AND library_id = ? ORDER BY title",
                    (server_id, str(library_id))).fetchall():
                if tmdb_ids is not None and (r["tmdb_id"] is None or int(r["tmdb_id"]) not in tmdb_ids):
                    continue
                out.append({"server_id": server_id, "library_id": str(library_id), "rating_key": str(r["rating_key"]),
                            "title": r["title"], "year": r["year"], "tmdb_id": r["tmdb_id"], "tvdb_id": r["tvdb_id"]})
    return out


SKIP = "skip"


def show_preset(show: Dict[str, Any], group: Dict[str, Any]) -> Optional[str]:
    """The title card preset whose overlays go on this show's own title cards;
    None when its plan draws none (MediUX, a rule that sends Simposter's own
    cards or turns them off); SKIP for a Leave alone show (never touched).
    Raises when the plan can't be read: the caller leaves the show alone."""
    from . import piece_plan, poster_mode
    mode, _reason = poster_mode.effective_for_item(show["server_id"], show["rating_key"], show["library_id"], True,
                                                   strict=True)
    if mode == "leave_alone":
        return SKIP
    if mode in ("mediux", "mediux_overlay"):
        return None
    ex = piece_plan.extras(show["server_id"], show["rating_key"], show["library_id"], True, strict=True)
    if ex["cards"] is True:
        return None
    if ex["cards"] is False:
        return ex.get("card_overlay_preset_id") or None
    return library_preset(group)


def _mediux_preset_quiet(show: Dict[str, Any], group: Dict[str, Any]) -> Optional[str]:
    """mediux_card_preset() for a run's show list; None when it can't be read."""
    if not mediux_presets(group):
        return None
    try:
        return mediux_card_preset(group, show["server_id"], show["rating_key"], show.get("library_id"),
                                  show.get("tmdb_id"), show.get("tvdb_id"))
    except Exception:
        return None


def _has_overlaid(show: Dict[str, Any]) -> bool:
    """Cards with Simposter's overlays, or designed cards that may get them."""
    return any(r.get("fingerprint") or r.get("template_id") == DESIGNED
               for r in _rows(show["server_id"], str(show["rating_key"])).values())


def _label(show: Dict[str, Any], ep: Dict[str, Any]) -> str:
    return f"{show.get('title') or 'Show'} S{int(ep['season']):02d}E{int(ep['episode']):02d}"


def _entry(show: Dict[str, Any], key: str, label: str, status: str, reason: str,
           summary: Optional[List[dict]] = None) -> Dict[str, Any]:
    return {"key": item_key(show["server_id"], str(show.get("rating_key") or ""), key),
            "server_id": show["server_id"], "rating_key": key,
            "season_index": None, "title": label, "status": status, "reason": reason,
            "overlay": [e.get("label") + (f" = {e['value']}" if e.get("value") else "") for e in (summary or [])]}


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


def _replaced_on_server(typ: str, server_id: str, ep: Dict[str, Any], sent: Dict[str, Any]) -> Optional[bytes]:
    """The image the server has now, when it isn't the card Simposter made for
    this episode any more; None when it is, or when that can't be told. Only
    downloads it when the server's change stamp moved."""
    from . import poster_drift, title_cards as tc
    key, stamp = str(ep["key"]), ep.get("stamp") or None
    if sent.get("origin") != "made" or not sent.get("fingerprint") or (stamp and stamp == sent.get("stamp")):
        return None
    data = tc.download(typ, server_id, key)
    fp = poster_drift.fingerprint(data) if data else None
    if not fp:
        return None
    if poster_drift.compare(sent["fingerprint"], fp)["drift"]:
        return data
    if stamp:
        tc._set_stamp(server_id, key, stamp)  # our card, re-encoded or re-stamped
    return None


def process_show(show: Dict[str, Any], group_id: str, preset_id: Optional[str], mode: str = "apply",
                 force: bool = False, report: Optional[Callable[[Dict[str, Any]], None]] = None,
                 only: Optional[Set[str]] = None) -> Dict[str, int]:
    """Check (mode "check"), update ("apply") or take the overlays off
    ("remove") every episode card of one show copy (or the episodes in
    `only`), with the overlays of title card preset `preset_id` (None: none,
    so cards with Simposter's overlays get the server's image back). Raises
    when the server can't list the episodes. Returns counts."""
    from . import poster_drift, title_cards as tc
    from .overlay_refresh import _describe_change
    counts = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    server_id, show_key = show["server_id"], str(show["rating_key"])
    typ = _card_type(server_id)
    if typ is None:
        return counts
    template_id = TEMPLATE
    ids, below = preset_lists(preset_id)

    def emit(entry: Dict[str, Any]) -> None:
        if report:
            report(entry)

    eps = tc.episodes(server_id, show_key, refresh=True)
    rows = _rows(server_id, show_key)
    # v2.2.0-beta.33: the server's sent rows, read once per run (not per show copy) while nothing writes them.
    own = tc.sent_rows_for_run(server_id)
    seasons: Dict[Any, Dict[str, Any]] = {}
    mx: Dict[str, Any] = {}

    def mx_preset() -> Any:
        """The show's MediUX card preset now (_UNSET when it can't be read)."""
        if "pid" not in mx:
            try:
                group = next((g for g in _groups() if str(g.get("id") or "") == str(group_id)), None)
                mx["pid"] = mediux_card_preset(group, server_id, show_key, show.get("library_id"),
                                               show.get("tmdb_id"), show.get("tvdb_id"), strict=True)
            except Exception as e:
                logger.debug("%s MediUX card design of %s: %s", LOG, show.get("title"), e)
                mx["pid"] = _UNSET
        return mx["pid"]
    uploaded: List[str] = []
    seen: Set[str] = set()
    noted: List[Tuple[Any, ...]] = []  # unchanged cards whose checked values moved (one write at the end)
    for ep in sorted(eps, key=lambda e: (int(e["season"]), int(e["episode"]))):
        key = str(ep["key"])
        seen.add(key)
        if only is not None and key not in only:
            continue
        row = rows.get(key)
        replaced: Optional[bytes] = None
        if key in own and ids and mode != "remove" and not force:
            try:
                replaced = _replaced_on_server(typ, server_id, ep, own[key])
            except Exception as e:
                logger.debug("%s Couldn't compare %s on %s: %s", LOG, _label(show, ep), server_id, e)
            if replaced is not None:
                # The server's own card again: a new clean copy, not the design.
                row = None
                if mode == "apply":
                    logger.info("%s %s on %s was replaced on the server: using that image", LOG, _label(show, ep),
                                server_id)
                    _delete(server_id, key)
                    tc.forget_sent(server_id, key)
        if key in own and replaced is None:
            # Simposter's own card (MediUX set or a title card preset); a
            # designed card with its preset's overlays is redrawn from its copy.
            # A MediUX card's preset is the show's choice now (it may change).
            sent = own[key]
            from_set = sent.get("origin") == "set"
            if row and row.get("template_id") == DESIGNED:
                _designed_step(show, typ, ep, row, sent, mode, force, counts, emit, seasons,
                               preset=mx_preset() if from_set else _UNSET, noted=noted)
            elif from_set and mode != "remove" and mx_preset() not in (None, _UNSET):
                _adopt_set_card(show, group_id, typ, ep, sent, mx_preset(), mode, counts, emit, seasons)
            continue
        if row and row.get("template_id") == DESIGNED:
            # No longer recorded as Simposter's card: the card as designed is
            # its clean copy, so any overlays are drawn on that, never on top.
            row = {**row, "template_id": CARD_TEMPLATE}
        if row is None and not ids:
            continue  # nothing to draw, nothing to put back
        label = _label(show, ep)
        counts["checked"] += 1
        stamp = ep.get("stamp") or None
        try:
            if mode == "remove":
                if row and row.get("fingerprint"):
                    base = _read_clean(server_id, key)
                    if base is None:
                        counts["failed"] += 1
                        emit(_entry(show, key, label, "failed", "the server's own image wasn't kept"))
                        continue
                    tc.upload(typ, server_id, key, base, keep_original=True)
                    counts["removed"] += 1
                    emit(_entry(show, key, label, "removed", "overlays removed"))
                if row:
                    _delete(server_id, key)
                continue

            season_key = ep.get("season_key") or None
            if season_key not in seasons:
                seasons[season_key] = season_metadata(show, season_key)
            opts = episode_options(show, ep, template_id, None, ids, below, seasons[season_key])
            summary, sig, drawn, facts = summarize_full(opts, template_id)
            want = bool(summary)
            ours = bool(row and row.get("fingerprint"))
            same_stamp = bool(row and stamp and row.get("stamp") == stamp)

            if mode == "check":
                reason = ""
                if replaced is not None:
                    reason = "the image on the server changed" if want else ""
                elif row is None:
                    reason = "new episode" if want else ""
                elif not same_stamp and (want or ours):
                    reason = "the image on the server changed"
                elif (sig != row.get("signature") or force) and (want or ours):
                    reason = _describe_change(row.get("summary") or [], summary) or "forced"
                if reason:
                    counts["changed"] += 1
                    emit(_entry(show, key, label, "changed", reason, summary))
                else:
                    counts["unchanged"] += 1
                continue

            # v2.2.0-beta.31: settle an unchanged card before any image work
            # (no clean copy read, no download), and note what the check saw.
            if same_stamp and not force and row is not None and (
                    (ours and want and sig == row.get("signature"))
                    or (not ours and not want and row.get("template_id") != DESIGNED)):
                counts["unchanged"] += 1
                if (row.get("drawn") != drawn or row.get("facts") != facts or sig != row.get("signature")
                        or (row.get("summary") or []) != summary or row.get("preset_id") != preset_id
                        or row.get("group_id") != group_id):
                    noted.append((server_id, key, drawn, facts, summary, sig, row.get("stamp"), preset_id, group_id))
                continue

            # apply: which image is the base, and does the server show ours?
            base: Optional[bytes] = None
            new_image = False
            if same_stamp and clean_path(server_id, key) is not None:
                base = _read_clean(server_id, key)
            else:
                data = replaced if replaced is not None else tc.download(typ, server_id, key)
                if not data:
                    if row is None:
                        logger.debug("%s %s on %s: no image yet", LOG, label, server_id)
                    counts["unchanged"] += 1
                    continue
                if ours and not _drifted(row.get("fingerprint"), data):
                    # Our card, re-encoded or re-stamped: draw on the clean copy
                    # (without one, never on this card: the overlays would stack).
                    base = _read_clean(server_id, key)
                else:
                    _save_clean(server_id, key, data)
                    base, new_image, ours = data, row is not None, False
            if base is None:
                counts["failed"] += 1
                emit(_entry(show, key, label, "failed", "the server's own image wasn't kept"))
                continue
            record = {"server_id": server_id, "item_id": key, "group_id": group_id, "show_key": show_key,
                      "tmdb_id": show.get("tmdb_id"), "season": int(ep["season"]), "episode": int(ep["episode"]),
                      "label": label, "template_id": CARD_TEMPLATE, "preset_id": preset_id,
                      "summary": summary, "signature": sig, "fingerprint": row.get("fingerprint") if ours else None,
                      "stamp": stamp, "drawn": drawn, "facts": facts,
                      "sent_hash": row.get("sent_hash") if ours else None}
            if not want:
                if ours:
                    tc.upload(typ, server_id, key, base, keep_original=True)  # put the server's own image back
                    record.update(fingerprint=None, stamp=None, sent_hash=None)
                    uploaded.append(key)
                    counts["updated"] += 1
                    emit(_entry(show, key, label, "updated", "no overlay applies any more"))
                else:
                    counts["unchanged"] += 1
                _save(record)
                continue
            if ours and sig == row.get("signature") and not force:
                counts["unchanged"] += 1
                if (row.get("stamp") != stamp or row.get("drawn") != drawn or row.get("facts") != facts
                        or row.get("preset_id") != preset_id or row.get("group_id") != group_id):
                    noted.append((server_id, key, drawn, facts, summary, sig, stamp, preset_id, group_id))
                continue
            payload = render(base, opts, template_id)
            digest = _sha(payload)
            if ours and not new_image and not force and row.get("sent_hash") == digest:
                # Redrawn byte for byte the same as the card on the server: not sent again.
                _save({**record, "stamp": stamp})
                counts["unchanged"] += 1
                continue
            tc.upload(typ, server_id, key, payload)
            record.update(fingerprint=poster_drift.fingerprint(payload), stamp=None, sent_hash=digest)
            _save(record)
            uploaded.append(key)
            if replaced is not None:
                reason = "new image on the server"
            elif row is None:
                reason = "overlays added"
            elif new_image:
                reason = "new image on the server"
            elif not ours:
                reason = "overlays added"
            elif sig != row.get("signature"):
                reason = _describe_change(row.get("summary") or [], summary) or "overlays changed"
            else:
                reason = "forced"
            counts["updated"] += 1
            emit(_entry(show, key, label, "updated", reason, summary))
        except Exception as e:
            counts["failed"] += 1
            logger.warning("%s %s on %s failed: %s", LOG, label, server_id, e)
            emit(_entry(show, key, label, "failed", str(getattr(e, "detail", None) or e)))

    try:
        _note_checked(noted)
    except Exception as e:
        logger.debug("%s Couldn't note the checked values of %s on %s: %s", LOG, show.get("title"), server_id, e)
    if mode != "check" and only is None:
        for key in set(rows) - seen:
            _delete(server_id, key)  # the episode left the server
    if uploaded:
        # The stamps the server reports now are those of our uploads.
        try:
            now = {str(e["key"]): e.get("stamp") for e in tc.episodes(server_id, show_key, refresh=True)}
            for key in uploaded:
                if now.get(key):
                    _set_stamp(server_id, key, now[key])
        except Exception as e:
            logger.debug("%s Couldn't read the new stamps of %s on %s: %s", LOG, show.get("title"), server_id, e)
    return counts


def _designed_step(show: Dict[str, Any], typ: str, ep: Dict[str, Any], row: Dict[str, Any], sent: Dict[str, Any],
                   mode: str, force: bool, counts: Dict[str, int], emit: Callable[[Dict[str, Any]], None],
                   seasons: Dict[Any, Dict[str, Any]], preset: Any = _UNSET,
                   noted: Optional[List[Tuple[Any, ...]]] = None) -> None:
    """One designed card in a run: redraw its preset's overlays on the card as
    designed when what they show changed ("remove": the card as designed).
    `preset` (a MediUX card's preset now; _UNSET: keep the card's own): a
    different preset redraws it with that one, None puts the card back."""
    if sent.get("origin") != "set":
        preset = _UNSET
    sent_preset = row.get("preset_id")
    from . import poster_drift, title_cards as tc
    from .overlay_refresh import _describe_change
    server_id, key = show["server_id"], str(ep["key"])
    if sent.get("changed_at"):
        return  # replaced outside Simposter: left as it is
    label = _label(show, ep)
    counts["checked"] += 1
    try:
        if mode == "remove":
            base = _read_clean(server_id, key)
            if row.get("fingerprint") and base is not None:
                tc.upload(typ, server_id, key, base, keep_original=True)
                tc._remember_sent(server_id, key, base, sent.get("origin") or "made")  # drops the record
                counts["removed"] += 1
                emit(_entry(show, key, label, "removed", "overlays removed"))
            else:
                _delete(server_id, key)
            return
        if preset is not _UNSET and (preset or None) != (row.get("preset_id") or None):
            if not preset:
                # The show's MediUX cards get no overlays any more: the card as MediUX made it.
                if mode == "check":
                    counts["changed"] += 1
                    emit(_entry(show, key, label, "changed", "overlays turned off"))
                    return
                base = _read_clean(server_id, key)
                if base is None:
                    counts["failed"] += 1
                    emit(_entry(show, key, label, "failed", "the card as MediUX made it wasn't kept"))
                    return
                tc.upload(typ, server_id, key, base, keep_original=True)
                tc._remember_sent(server_id, key, base, sent.get("origin") or "set")  # drops the record
                counts["updated"] += 1
                emit(_entry(show, key, label, "updated", "overlays turned off"))
                return
            row, force = {**row, "preset_id": str(preset)}, True
        if not row.get("preset_id"):
            counts["unchanged"] += 1  # sent from the designer without a saved preset: kept as sent
            return
        ids, below = preset_lists(row.get("preset_id"))
        season_key = ep.get("season_key") or None
        if season_key not in seasons:
            seasons[season_key] = season_metadata(show, season_key)
        opts = episode_options(show, ep, TEMPLATE, None, ids, below, seasons[season_key])
        summary, sig, drawn, facts = summarize_full(opts, TEMPLATE)
        if sig == row.get("signature") and not force:
            counts["unchanged"] += 1
            if noted is not None and mode != "check" and (row.get("drawn") != drawn or row.get("facts") != facts):
                noted.append((server_id, key, drawn, facts, summary, sig, row.get("stamp"),
                               row.get("preset_id"), row.get("group_id")))
            return
        reason = _describe_change(row.get("summary") or [], summary) or ("forced" if force else "overlays changed")
        if preset not in (None, _UNSET) and str(preset) != str(sent_preset):
            reason = "another overlay design"
        if mode == "check":
            counts["changed"] += 1
            emit(_entry(show, key, label, "changed", reason, summary))
            return
        base = _read_clean(server_id, key)
        if base is None:
            counts["failed"] += 1
            emit(_entry(show, key, label, "failed", "the card as designed wasn't kept"))
            return
        payload = render(base, opts, TEMPLATE) if summary else base
        digest = _sha(payload)
        if not force and row.get("sent_hash") == digest and preset in (None, _UNSET):
            # Redrawn byte for byte the same as the card on the server: not sent again.
            _save({**row, "summary": summary, "signature": sig, "drawn": drawn, "facts": facts})
            counts["unchanged"] += 1
            return
        tc.upload(typ, server_id, key, payload)
        tc._remember_sent(server_id, key, payload, sent.get("origin") or "made", keep_overlays=True)
        _save({**row, "summary": summary, "signature": sig,
               "fingerprint": poster_drift.fingerprint(payload) if summary else None, "stamp": None,
               "drawn": drawn, "facts": facts, "sent_hash": digest})
        counts["updated"] += 1
        emit(_entry(show, key, label, "updated", reason, summary))
    except Exception as e:
        counts["failed"] += 1
        logger.warning("%s %s on %s failed: %s", LOG, label, server_id, e)
        emit(_entry(show, key, label, "failed", str(getattr(e, "detail", None) or e)))


def _adopt_set_card(show: Dict[str, Any], group_id: str, typ: str, ep: Dict[str, Any], sent: Dict[str, Any],
                    preset_id: str, mode: str, counts: Dict[str, int], emit: Callable[[Dict[str, Any]], None],
                    seasons: Dict[Any, Dict[str, Any]]) -> None:
    """A MediUX card Simposter sent before the show's MediUX cards got
    overlays: the card on the server (as MediUX made it) becomes its clean
    copy and gets the preset's overlays. A card changed since is left alone."""
    from . import title_cards as tc
    server_id, key = show["server_id"], str(ep["key"])
    if sent.get("changed_at"):
        return
    ids, below = preset_lists(preset_id)
    season_key = ep.get("season_key") or None
    if season_key not in seasons:
        seasons[season_key] = season_metadata(show, season_key)
    summary, _sig = summarize(episode_options(show, ep, TEMPLATE, None, ids, below, seasons[season_key]), TEMPLATE)
    if not summary:
        return  # nothing to draw on this episode yet
    label = _label(show, ep)
    counts["checked"] += 1
    if mode == "check":
        counts["changed"] += 1
        emit(_entry(show, key, label, "changed", "overlays added", summary))
        return
    try:
        data = tc.download(typ, server_id, key)
        if not data or _drifted(sent.get("fingerprint"), data):
            counts["unchanged"] += 1  # not the card Simposter sent: left as it is
            return
        payload, record = designed_card(show, ep, data, ids, below, preset_id, group_id, seasons)
        tc.upload(typ, server_id, key, payload)
        tc._remember_sent(server_id, key, payload, "set", keep_overlays=True)
        keep_designed(record, data)
        counts["updated"] += 1
        emit(_entry(show, key, label, "updated", "overlays added", summary))
    except Exception as e:
        counts["failed"] += 1
        logger.warning("%s %s on %s failed: %s", LOG, label, server_id, e)
        emit(_entry(show, key, label, "failed", str(getattr(e, "detail", None) or e)))


def _restore_group(group_id: str, mode: str, report: Optional[Callable[[Dict[str, Any]], None]]) -> Dict[str, int]:
    """The overlays were turned off: put the server's own images back."""
    from . import title_cards as tc
    counts = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    for row in group_rows(group_id):
        if row.get("template_id") == DESIGNED:
            continue  # a designed card's overlays come from its own preset
        server_id, key = row["server_id"], str(row["item_id"])
        show = {"server_id": server_id, "rating_key": str(row.get("show_key") or "")}
        label = row.get("label") or key
        if not row.get("fingerprint"):
            if mode != "check":
                _delete(server_id, key)
            continue
        counts["checked"] += 1
        if mode == "check":
            counts["changed"] += 1
            if report:
                report(_entry(show, key, label, "changed", "title card overlays are off for this library"))
            continue
        typ = _card_type(server_id)
        base = _read_clean(server_id, key)
        try:
            if typ is None or base is None:
                raise ValueError("the server's own image wasn't kept" if base is None else "server not available")
            tc.upload(typ, server_id, key, base, keep_original=True)
            _delete(server_id, key)
            counts["removed"] += 1
            if report:
                report(_entry(show, key, label, "removed", "title card overlays are off for this library"))
        except Exception as e:
            counts["failed"] += 1
            logger.warning("%s Couldn't put the server's image back on %s: %s", LOG, label, e)
            if report:
                report(_entry(show, key, label, "failed", str(e)))
    return counts


def run_for_group(group: Dict[str, Any], mode: str = "apply", force: bool = False,
                  progress: Optional[Callable[[str], None]] = None,
                  report: Optional[Callable[[Dict[str, Any]], None]] = None,
                  tmdb_ids: Optional[Set[int]] = None,
                  only: Optional[Dict[Tuple[str, str], Set[str]]] = None) -> Dict[str, int]:
    """Every title card of the group (or of the shows in `tmdb_ids`, or only
    the episodes in `only`, {(server, show): {episode keys}}). mode: "check",
    "apply" or "remove". Never raises. Returns counts.
    v2.2.0-beta.33: presets, overlays, settings, plans and sent-card rows are
    read once per run (backend/run_cache.py); progress is logged."""
    from . import run_cache
    with run_cache.active():
        return _run_for_group(group, mode, force, progress, report, tmdb_ids, only)


def _run_for_group(group: Dict[str, Any], mode: str = "apply", force: bool = False,
                   progress: Optional[Callable[[str], None]] = None,
                   report: Optional[Callable[[Dict[str, Any]], None]] = None,
                   tmdb_ids: Optional[Set[int]] = None,
                   only: Optional[Dict[Tuple[str, str], Set[str]]] = None) -> Dict[str, int]:
    total = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    group_id = str(group.get("id") or "")
    setting = group_setting(group)
    whole = tmdb_ids is None and only is None
    with _lock:
        try:
            if not setting:
                rows = group_rows(group_id)
                if whole and any(r.get("template_id") != DESIGNED for r in rows):
                    for k, v in _restore_group(group_id, mode, report).items():
                        total[k] += v
                if only is None and not any(r.get("template_id") == DESIGNED for r in rows):
                    return total
            shows = group_shows(group, tmdb_ids)
            if only is not None:
                shows = [sh for sh in shows if (sh["server_id"], sh["rating_key"]) in only]
            if whole and mode != "check":
                # Shows that left the library: forget their cards.
                listed = {(sh["server_id"], sh["rating_key"]) for sh in shows}
                _forget_unlisted([r for r in group_rows(group_id)
                                  if (r["server_id"], str(r.get("show_key") or "")) not in listed])
            from .overlay_refresh import RunProgress
            name = group.get("name") or group_id
            if whole and shows:
                logger.info("%s %s: checking the title cards of %s show copies", LOG, name, f"{len(shows):,}")
            run_progress = RunProgress(f"{name} title cards", len(shows), "show copies checked")
            for done, show in enumerate(shows):
                run_progress.step(done, total["changed"] + total["updated"] + total["removed"])
                if progress:
                    progress(f"Title cards: {show.get('title') or show['rating_key']}")
                try:
                    preset_id = show_preset(show, group)
                except Exception as e:
                    # Never draw overlays a show's plan may not want.
                    total["failed"] += 1
                    logger.warning("%s %s on %s: couldn't read its artwork plan, left as it is: %s", LOG,
                                   show.get("title"), show["server_id"], e)
                    if report:
                        report(_entry(show, show["rating_key"], show.get("title") or show["rating_key"], "failed",
                                      "couldn't read this show's artwork plan, so its title cards were left as they are"))
                    continue
                show_only = (only or {}).get((show["server_id"], show["rating_key"]))
                if preset_id == SKIP:
                    # Leave alone: only Simposter's own cards with overlays
                    # (designed, or MediUX cards given overlays) are kept current.
                    designed = {str(r["item_id"]) for r in _rows(show["server_id"], str(show["rating_key"])).values()
                                if r.get("template_id") == DESIGNED}
                    if show_only is not None:
                        designed &= set(show_only)
                    if not designed:
                        continue
                    preset_id, show_only = None, designed
                elif preset_id is None and not _has_overlaid(show) and not _mediux_preset_quiet(show, group):
                    continue
                if mode == "remove":
                    preset_id = None
                try:
                    counts = process_show(show, group_id, preset_id, mode=mode, force=force, report=report,
                                          only=show_only)
                except Exception as e:
                    total["failed"] += 1
                    logger.warning("%s %s on %s: couldn't list the episodes: %s", LOG, show.get("title"),
                                   show["server_id"], e)
                    if report:
                        report(_entry(show, show["rating_key"], show.get("title") or show["rating_key"], "failed",
                                      f"couldn't list the episodes: {e}"))
                    continue
                for k, v in counts.items():
                    total[k] += v
        except Exception as e:
            total["failed"] += 1
            logger.error("%s Run for group %s failed: %s", LOG, group.get("name") or group_id, e)
    if total["updated"] or total["removed"] or total["failed"]:
        logger.info("%s %s (%s): %s", LOG, group.get("name") or group_id, mode, total)
    return total


def _forget_unlisted(rows: List[Dict[str, Any]]) -> None:
    """Records of shows the group no longer lists. A card that has our
    overlays is only forgotten once the server no longer lists its episode:
    forgetting it while it's still there (the library cache briefly empty, a
    show moved to another group) would make its overlaid card the next clean
    copy, and the overlays would be drawn on top of themselves."""
    from . import title_cards as tc
    listed: Dict[Tuple[str, str], Optional[Set[str]]] = {}
    for r in rows:
        server_id, key, show_key = r["server_id"], str(r["item_id"]), str(r.get("show_key") or "")
        if not r.get("fingerprint"):
            _delete(server_id, key)  # the server shows its own image (or the card as Simposter made it)
            continue
        if (server_id, show_key) not in listed:
            try:
                listed[(server_id, show_key)] = {str(e["key"]) for e in tc.episodes(server_id, show_key, refresh=True)}
            except Exception as e:
                logger.debug("%s Episodes of show %s on %s (kept its records): %s", LOG, show_key, server_id, e)
                listed[(server_id, show_key)] = None
        eps = listed[(server_id, show_key)]
        if eps is not None and key not in eps:
            _delete(server_id, key)


# --------------------------------------------------------------------------
# Which cards an edit can change (v2.2.0-beta.31)
# --------------------------------------------------------------------------
# A card's record keeps the overlays that drew something on it (drawn) and the
# values their rules checked (facts) at its last check. After an overlay is
# edited, a card can only come out differently when that overlay drew on it
# before (its look, text or position changed, or it stops matching) or when
# its rules, as saved now, pass on the card's values (it starts matching).
# Anything this can't tell for sure counts as "can change": a card checked
# before these were recorded, a rule on a value that wasn't recorded, and
# overlays that use group/weight or suppress (one overlay's layers can then
# hide or show another's). Time passing (a removal date coming closer) isn't
# an edit: the scheduled refresh picks those up, as before.

def _fact_key(cond: Dict[str, Any]) -> str:
    from . import overlay_engine as oe
    field = str(cond.get("field") or "").strip().lower()
    if field in oe._REGIONAL_FIELDS:
        return oe.regional_key(field, oe.condition_region(cond))
    if field in oe._LIST_FIELDS:
        return "list"
    if field == "labels":
        return "label"
    if field in ("file_path", "filename"):
        return "filepath"
    return field


def _overlay_parts(config_id: str) -> Optional[Tuple[List[dict], List[dict]]]:
    """(layers, whole-overlay conditions) of an overlay as saved now; None
    when its effect on a card can't be told from the card's record alone."""
    cfg = db.get_overlay_config(config_id) or {}
    elements = [e for e in cfg.get("elements") or [] if isinstance(e, dict)]
    if any(e.get("group") or e.get("suppress") for e in elements):
        return None
    conds = [c for c in cfg.get("conditions") or [] if isinstance(c, dict)]
    return elements, conds


def _facts_ctx(facts: Dict[str, Any]) -> Dict[str, Any]:
    """A rule context from recorded values. Values stay as recorded text
    (overlay_engine._ctx_from_facts makes "2" the number 2.0, which an "equals
    2" rule compares as text and misses); number and date rules read text."""
    ctx: Dict[str, Any] = {}
    for field, values in (facts or {}).items():
        values = [v for v in (values if isinstance(values, list) else [values]) if v not in (None, "")]
        if field == "list":
            ctx["lists"] = values
        elif field == "label":
            ctx["labels"] = values
        elif field == "filepath":
            ctx["file_paths"] = values
        elif "@" in field or field == "network":
            ctx[field] = values
        else:
            ctx[field] = values[0] if len(values) == 1 else (values or None)
    return ctx


def _rules_pass(parts: Tuple[List[dict], List[dict]], facts: Dict[str, Any]) -> bool:
    """Could the overlay draw on a card with these values? True when unsure."""
    from . import overlay_engine as oe
    elements, conds = parts
    ctx = _facts_ctx(facts)
    if "watched_by" in facts and not facts.get("watched_by"):
        ctx["watched_by"] = []  # nobody (or not known): "not watched by" rules can pass

    def known(c: Dict[str, Any]) -> bool:
        key = _fact_key(c)
        return bool(key) and not key.startswith("_") and key in facts

    for c in conds:
        if not known(c):
            return True
        if not oe.check_condition(c, ctx):
            return False
    for e in elements:
        rules = [c for c in e.get("conditions") or [] if isinstance(c, dict)]
        if not all(known(c) for c in rules):
            return True
        if oe._labels_pass(e, ctx) and all(oe.check_condition(c, ctx) for c in rules):
            return True
    return False


def can_change(row: Dict[str, Any], affected: Set[str], parts: Dict[str, Any]) -> bool:
    """Can an edit of the overlays `affected` change this card? `parts`:
    {overlay id: _overlay_parts()} of those that could start drawing on it."""
    drawn = _loads(row.get("drawn"), None) if isinstance(row.get("drawn"), (str, type(None))) else row.get("drawn")
    facts = _loads(row.get("facts"), None) if isinstance(row.get("facts"), (str, type(None))) else row.get("facts")
    if drawn is None or facts is None:
        return True
    if affected & set(drawn):
        return True
    for cid, part in parts.items():
        if part is None or _rules_pass(part, facts):
            return True
    return False


def _narrow(rows: List[Dict[str, Any]], affected: Set[str], could_start: Set[str]) -> Tuple[List[Dict[str, Any]], int]:
    """(rows an edit can change, number of show copies left out). Every row
    when one of the overlays can't be judged (group/weight, suppress)."""
    parts = {cid: _overlay_parts(cid) for cid in could_start}
    if any(p is None for p in parts.values()):
        return rows, 0
    kept, shows_all, shows_kept = [], set(), set()
    for r in rows:
        show = (r["server_id"], str(r.get("show_key") or ""))
        shows_all.add(show)
        if can_change(r, affected, parts):
            kept.append(r)
            shows_kept.add(show)
    return kept, len(shows_all - shows_kept)


def by_overlay(config_id: str) -> List[Dict[str, Any]]:
    """Title cards drawn with a preset that has this overlay, per library
    group: [{group_id, keys, items: [{title, server_id}], skipped}] (one item
    per show copy). Used to offer a refresh after the overlay is saved. Since
    v2.2.0-beta.31 only the cards the edit can change are listed; skipped
    counts the show copies left out."""
    presets = set(presets_using(config_id))
    if not presets:
        return []
    out: Dict[str, Dict[str, Any]] = {}
    with db.get_db() as conn:
        _ensure(conn)
        rows = [dict(r) for r in conn.execute(
            "SELECT server_id, item_id, group_id, show_key, label, preset_id, drawn, facts "
            "FROM title_card_overlays").fetchall()]
    rows = [r for r in rows if str(r.get("preset_id") or "") in presets and r.get("group_id")]
    skipped: Dict[str, int] = {}
    for gid in {r["group_id"] for r in rows}:
        mine, n = _narrow([r for r in rows if r["group_id"] == gid], {config_id}, {config_id})
        skipped[gid] = n
        out.setdefault(gid, {"group_id": gid, "keys": [], "shows": {}, "presets": []})
        for r in mine:
            r["_keep"] = True
    for r in rows:
        if not r.get("_keep"):
            continue
        g = out[r["group_id"]]
        g["keys"].append(item_key(r["server_id"], str(r.get("show_key") or ""), str(r["item_id"])))
        label = str(r.get("label") or "")
        title = label.rsplit(" S", 1)[0] if " S" in label else label
        g["shows"].setdefault((r["server_id"], str(r.get("show_key") or "")), title)
        if str(r["preset_id"]) not in g["presets"]:
            g["presets"].append(str(r["preset_id"]))
    return [{"group_id": g["group_id"], "keys": g["keys"], "presets": [_preset_name(p) for p in g["presets"]],
             "items": [{"title": t, "server_id": k[0]} for k, t in g["shows"].items()],
             "skipped": skipped.get(g["group_id"], 0)} for g in out.values() if g["keys"]]


def _preset_name(preset_id: str) -> str:
    """A title card preset's name, for the refresh offer (its id if it's gone)."""
    try:
        return str((db.get_preset(CARD_TEMPLATE, preset_id) or {}).get("name") or preset_id)
    except Exception:
        return preset_id


def preset_change(old: Optional[Dict[str, Any]], preset_id: str) -> Optional[Tuple[Set[str], Set[str]]]:
    """(overlays whose result can change, overlays that may start drawing) when
    a title card preset's list went from `old` ({ids, below}) to what it is
    now; None when the old list isn't known (every card is checked)."""
    if not isinstance(old, dict) or not isinstance(old.get("ids"), list):
        return None
    old_ids = [str(x) for x in old.get("ids") or []]
    old_below = {str(x) for x in old.get("below") or []}
    new_ids, new_below = preset_lists(preset_id)
    new_ids = [str(x) for x in new_ids]
    new_below_set = {str(x) for x in new_below}
    added = set(new_ids) - set(old_ids)
    removed = set(old_ids) - set(new_ids)
    common = [x for x in old_ids if x in new_ids]
    moved = {x for x in common if (x in old_below) != (x in new_below_set)}
    if common != [x for x in new_ids if x in old_ids]:
        moved |= set(common)  # drawing order changed
    return added | removed | moved, added


def by_preset(preset_id: str, old: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """The same as by_overlay, for the title cards drawn with one preset.
    With the preset's list before the save (`old`), only the cards the change
    can affect (v2.2.0-beta.31)."""
    out: Dict[str, Dict[str, Any]] = {}
    with db.get_db() as conn:
        _ensure(conn)
        rows = [dict(r) for r in conn.execute(
            "SELECT server_id, item_id, group_id, show_key, label, drawn, facts FROM title_card_overlays "
            "WHERE preset_id = ?",
            (str(preset_id),)).fetchall()]
    rows = [r for r in rows if r.get("group_id")]
    change = preset_change(old, preset_id)
    skipped: Dict[str, int] = {}
    if change is not None:
        affected, could_start = change
        if not affected:
            return []
        kept_rows: List[Dict[str, Any]] = []
        for gid in {r["group_id"] for r in rows}:
            mine, skipped[gid] = _narrow([r for r in rows if r["group_id"] == gid], affected, could_start)
            kept_rows.extend(mine)
        rows = kept_rows
    for r in rows:
        if not r.get("group_id"):
            continue
        g = out.setdefault(r["group_id"], {"group_id": r["group_id"], "keys": [], "shows": {}})
        g["keys"].append(item_key(r["server_id"], str(r.get("show_key") or ""), str(r["item_id"])))
        label = str(r.get("label") or "")
        g["shows"].setdefault((r["server_id"], str(r.get("show_key") or "")), label.rsplit(" S", 1)[0])
    return [{"group_id": g["group_id"], "keys": g["keys"],
             "items": [{"title": t, "server_id": k[0]} for k, t in g["shows"].items()],
             "skipped": skipped.get(g["group_id"], 0)} for g in out.values()]


# --------------------------------------------------------------------------
# New episodes (Sonarr import, Tautulli "added")
# --------------------------------------------------------------------------

_timers: Dict[int, threading.Timer] = {}
_timers_lock = threading.Lock()


def on_new_episodes(tmdb_ids: Set[int], delay: float = 120.0) -> None:
    """Draw the overlays on a show's new episodes a couple of minutes after a
    webhook, and once more 15 minutes later (the server may fetch the
    episode's image after the file). Cheap when no library uses this."""
    if not tmdb_ids or not any_configured():
        return
    for tmdb_id in tmdb_ids:
        _schedule(int(tmdb_id), delay, retry=True)


def _schedule(tmdb_id: int, delay: float, retry: bool) -> None:
    with _timers_lock:
        if tmdb_id in _timers:
            return

        def run() -> None:
            with _timers_lock:
                _timers.pop(tmdb_id, None)
            run_for_shows({tmdb_id})
            if retry:
                _schedule(tmdb_id, _RETRY_SECONDS, retry=False)

        t = threading.Timer(delay, run)
        t.daemon = True
        _timers[tmdb_id] = t
    t.start()


def run_for_shows(tmdb_ids: Set[int]) -> Dict[str, int]:
    """Apply to these shows in every group that draws on title cards."""
    total = {"checked": 0, "changed": 0, "updated": 0, "unchanged": 0, "failed": 0, "removed": 0}
    for group in _groups():
        if not group_setting(group):
            continue
        counts = run_for_group(group, "apply", tmdb_ids=set(tmdb_ids))
        for k, v in counts.items():
            total[k] += v
    return total


# --------------------------------------------------------------------------
# The overlay editor's preview
# --------------------------------------------------------------------------

def preview_episodes(server_id: str, show_key: str) -> List[Dict[str, Any]]:
    """A show's episodes, in order, for the editor's episode picker:
    [{key, season, episode, title}]. Raises when the server can't list them."""
    from . import title_cards as tc
    if _card_type(server_id) is None:
        raise ValueError("this server doesn't take title cards")
    eps = tc.episodes(server_id, str(show_key))
    out = [{"key": str(e["key"]), "season": int(e["season"]), "episode": int(e["episode"]),
            "title": e.get("title") or ""} for e in eps]
    return sorted(out, key=lambda e: (e["season"] == 0, e["season"], e["episode"]))


def preview_image(server_id: str, item_id: str) -> Optional[bytes]:
    """The episode's title card as the overlays would start from: the
    server's own image kept before Simposter drew on it, else the image on
    the server now. None when it has none."""
    from . import title_cards as tc
    typ = _card_type(server_id)
    if typ is None:
        return None
    row = _rows(server_id).get(str(item_id))
    if row and row.get("fingerprint"):
        kept = _read_clean(server_id, str(item_id))
        if kept:
            return kept
    return tc.download(typ, server_id, str(item_id))
