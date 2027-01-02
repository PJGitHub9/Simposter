"""Poster modes: per library group and title, who makes the poster.

full: Simposter makes it. overlay_only: Simposter adds overlays to a clean
copy. leave_alone: Simposter does not touch it. mediux / mediux_overlay
(v1.9.30): each piece from the best-ranked MediUX creator, else the group's
template, upgraded later (backend/mediux_first.py); automatic renders treat
it as Leave alone (or Overlay only for pieces followed with overlays). Effective mode = manual, else
rule, else full. A title is keyed by TMDb id (movies) or TVDB-else-TMDb id
(shows); a title with no id is always full.
"""
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from . import database as db
from . import run_cache

logger = logging.getLogger("simposter")

MODES = ("full", "overlay_only", "leave_alone", "mediux", "mediux_overlay")
MEDIUX_MODES = ("mediux", "mediux_overlay")


def group_id_for(server_id: str, library_id: str, media_type: str) -> str:
    """The LibraryGroup holding this (server, library); else a pseudo id.
    An ungrouped Plex library uses the id the Settings page backfill gives it."""
    from . import config
    group = config.get_library_group_for(server_id, str(library_id), media_type)
    if group and group.get("id"):
        return str(group["id"])
    if server_id == "plex-1":
        return f"group-{media_type}-{library_id}"
    return f"lib:{server_id}:{library_id}"


def _s(v) -> Optional[str]:
    if v is None or str(v).strip() == "":
        return None
    return str(v).strip()


def item_key(media_type: str, tmdb_id, tvdb_id) -> Optional[Tuple[str, str]]:
    tmdb, tvdb = _s(tmdb_id), _s(tvdb_id)
    if media_type == "movie":
        return ("tmdb", tmdb) if tmdb else None
    if tvdb:
        return ("tvdb", tvdb)
    if tmdb:
        return ("tmdb", tmdb)
    return None


def _col(row, name: str):
    """A column that older databases (or test rows) may not have yet."""
    try:
        return row[name]
    except (IndexError, KeyError):
        return None


def rule_plan(row, group_id: str) -> Tuple[str, str]:
    """The plan a title would have without its hand-set one (v2.2.0): its
    rule's, else the library default, else Simposter design."""
    if row is not None and row["rule_mode"]:
        return (row["rule_mode"], row["rule_reason"] or "")
    d = default_for(group_id)
    return (d, DEFAULT_REASON) if d else ("full", "")


def _eff(row) -> Tuple[str, str]:
    if row is None:
        return ("full", "")
    if row["manual_mode"]:
        return (row["manual_mode"], "manual")
    if row["rule_mode"]:
        return (row["rule_mode"], row["rule_reason"] or "")
    return ("full", "")


_WHERE = "group_id=? AND media_type=? AND id_type=? AND item_id=?"

# v1.9.43: a library's default poster plan (LibraryGroup.posterModeDefault)
# for the titles no label/tag rule matches. Stored per title as a rule mode
# with this reason, so everything that reads rule modes (MediUX first's title
# list, the grid, the editor) sees it; it never wins over a real rule.
DEFAULT_REASON = "library default"


def default_for(group_id: str) -> Optional[str]:
    """The group's default poster plan mode, or None (Simposter design)."""
    if str(group_id).startswith("lib:"):
        return None
    g = _find_group(group_id)
    m = (g or {}).get("posterModeDefault")
    return m if m in _RULE_RANK and m != "full" else None


def _eff_d(row, group_id: str) -> Tuple[str, str]:
    """_eff(), with the library default for a title nothing else decides (a
    title not evaluated yet, such as a new webhook item)."""
    mode, reason = _eff(row)
    if mode == "full" and not reason:
        d = default_for(group_id)
        if d:
            return d, DEFAULT_REASON
    return mode, reason


def _row(conn, group_id, media_type, key):
    return conn.execute(f"SELECT * FROM poster_modes WHERE {_WHERE}",
                        (group_id, media_type, key[0], key[1])).fetchone()


def effective(group_id: str, media_type: str, tmdb_id=None, tvdb_id=None) -> Tuple[str, str]:
    key = item_key(media_type, tmdb_id, tvdb_id)
    if not key:
        return ("full", "")
    with db.get_db() as conn:
        return _eff_d(_row(conn, group_id, media_type, key), group_id)


def _resolve(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
             tmdb_id=None, tvdb_id=None) -> Optional[Tuple[str, str, Tuple[str, str]]]:
    """(group id, media type, item key) for a library item by its server key.
    A season key resolves to its show. tmdb_id/tvdb_id: the item's ids when it
    isn't cached yet (a new webhook item). None when it can't have a mode."""
    media_type = "tv" if is_tv else "movie"
    tmdb, tvdb = db.get_ids_for_rating_key(rating_key)
    if not tmdb and not tvdb:
        tmdb, tvdb = tmdb_id, tvdb_id
    if not tmdb and not tvdb and is_tv:
        with db.get_db() as conn:
            r = conn.execute("SELECT show_rating_key FROM season_media_info WHERE rating_key=?",
                             (rating_key,)).fetchone()
        if r and r["show_rating_key"]:
            tmdb, tvdb = db.get_ids_for_rating_key(r["show_rating_key"])
    key = item_key(media_type, tmdb, tvdb)
    if not key:
        return None
    lib = library_id or db.get_library_id_for_rating_key(rating_key)
    if not lib:
        return None
    return group_id_for(server_id, str(lib), media_type), media_type, key


def effective_for_item(server_id: str, rating_key: str, library_id: Optional[str],
                       is_tv: bool, tmdb_id=None, tvdb_id=None, strict: bool = False) -> Tuple[str, str]:
    """Mode for a library item by its server key (see _resolve()). strict:
    raise when the lookup fails, instead of treating the item as Full."""
    try:
        res = _resolve(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        if not res:
            return ("full", "")
        group_id, media_type, key = res

        def _load() -> Tuple[str, str]:
            with db.get_db() as conn:
                return _eff_d(_row(conn, group_id, media_type, key), group_id)

        # v2.2.0-beta.33: a title's copies on Plex, Jellyfin and Silo resolve to
        # the same row; read it once per Overlay Refresh run (run_cache).
        return run_cache.get_or_load(("poster_mode.effective", group_id, media_type, key), _load)
    except Exception as e:
        if strict:
            raise
        logger.warning("[MODE] lookup failed for %s, treating it as Full: %s", rating_key, e)
        return ("full", "")


def _log_title(rating_key: str) -> str:
    try:
        title, year = db.get_title_for_rating_key(str(rating_key))
        if title:
            return f"{title} ({year})" if year and not str(title).rstrip().endswith(f"({year})") else str(title)
    except Exception:
        pass
    return f"item {rating_key}"


def gate(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
         labels: Optional[List[str]] = None, tmdb_id=None, tvdb_id=None, fresh_tags: bool = False,
         allow_followed: bool = False, targeted: bool = False) -> str:
    """The effective mode for an automatic path (webhook, auto-generate, retry,
    batch, drift, mirror). `labels`: fresh Plex labels (webhooks) -- applied to
    the group's rules first, so a label added a moment ago counts in the same
    request. `fresh_tags`: also re-read the linked Radarr/Sonarr's tags (at most
    once a minute) for this title, so a tag added since the last scan counts.
    A title whose poster follows a MediUX set (backend/mediux_follow.py) is
    Leave alone (Overlay only if it follows with overlays) unless
    `allow_followed` (the follow job itself). `targeted` (v2.2.0): this
    title's own trigger (a webhook, a new item); else a MediUX title it reaches
    is nudged as part of a sweep (Overlay Refresh, drift, retries, batches).
    Logs once at INFO for a non-full title. Never raises."""
    server_id = server_id or "plex-1"
    memo_key = None
    if (run_cache.is_active() and labels is None and not fresh_tags and not allow_followed and library_id
            and tmdb_id is None and tvdb_id is None):
        memo_key = _gate_memo_key(server_id, str(rating_key), str(library_id), is_tv, targeted)
    if memo_key is not None:
        # v2.2.0-beta.33: decided once per title per Overlay Refresh run, not
        # once per server copy. Each copy still logs (only when it changes).
        mode, reason = run_cache.get_or_load(memo_key, lambda: _gate_decide(
            server_id, rating_key, library_id, is_tv, labels, tmdb_id, tvdb_id, fresh_tags, allow_followed, targeted))
    else:
        mode, reason = _gate_decide(server_id, rating_key, library_id, is_tv, labels, tmdb_id, tvdb_id,
                                    fresh_tags, allow_followed, targeted)
    if mode != "full":
        _log_mode(server_id, rating_key, mode, reason)
    return mode


def _gate_memo_key(server_id: str, rating_key: str, library_id: str, is_tv: bool, targeted: bool):
    """What gate() decides a title's mode from, without the server's own key:
    its group (the server and library only count through it), media type and
    TMDb/TVDB ids (as _resolve() and _followed_mode() find them: the item's,
    else its show's for a season). Copies on other servers with the same values
    get the same answer (the MediUX nudge and boxset claim are queued by these
    values too). None: not memoized."""
    try:
        media_type = "tv" if is_tv else "movie"
        tmdb, tvdb = db.get_ids_for_rating_key(rating_key)
        if not tmdb and not tvdb and is_tv:
            with db.get_db() as conn:
                r = conn.execute("SELECT show_rating_key FROM season_media_info WHERE rating_key=?",
                                 (rating_key,)).fetchone()
            if r and r["show_rating_key"]:
                tmdb, tvdb = db.get_ids_for_rating_key(r["show_rating_key"])
        if not tmdb and not tvdb:
            return None
        return ("poster_mode.gate", group_id_for(server_id, library_id, media_type), media_type,
                str(tmdb or ""), str(tvdb or ""), bool(targeted))
    except Exception:
        return None


def _gate_decide(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                 labels: Optional[List[str]], tmdb_id, tvdb_id, fresh_tags: bool,
                 allow_followed: bool, targeted: bool) -> Tuple[str, str]:
    """gate()'s (mode, reason), without its log line."""
    if (labels is not None and server_id == "plex-1") or fresh_tags:
        mode, reason = evaluate_item(server_id, rating_key, library_id, is_tv,
                                     labels=labels if server_id == "plex-1" else None,
                                     tmdb_id=tmdb_id, tvdb_id=tvdb_id, fresh_tags=fresh_tags)
    else:
        mode, reason = effective_for_item(server_id, rating_key, library_id, is_tv,
                                          tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    if mode in MEDIUX_MODES:
        # MediUX first sends this title's pieces itself: an automatic render
        # only prompts it to look (new season, new title), and is skipped.
        from . import mediux_first
        mediux_first.nudge(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id, sweep=not targeted)
    followed = None
    if not allow_followed and mode in ("full",) + MEDIUX_MODES:
        followed = _followed_mode(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
    mode, reason = automatic_mode(mode, reason, followed)
    if mode == "full" and not allow_followed:
        # A followed boxset will send this new title's poster: don't render a
        # template first (v1.9.41).
        box = _boxset_claim(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        if box:
            mode, reason = "leave_alone", f"{_boxset_name(box)} sends its poster"
    return mode, reason


# v2.2.0-beta.32: a title's plan was logged every time it was looked up (every
# Overlay Refresh, every title card pass: 7,000 lines a day for ~200 shows).
# Now at INFO the first time and when it changes, at DEBUG after that.
_MODE_LOGGED: Dict[Tuple[str, str], Tuple[str, str]] = {}


def _log_mode(server_id, rating_key, mode, reason) -> None:
    key = (str(server_id or ""), str(rating_key))
    value = (str(mode), str(reason or ""))
    if _MODE_LOGGED.get(key) == value:
        # v2.2.0-beta.33: the title is only looked up when the line is written.
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("[MODE] %s: %s (%s)", _log_title(rating_key), mode, reason or "set")
        return
    line = ("[MODE] %s: %s (%s)", _log_title(rating_key), mode, reason or "set")
    if len(_MODE_LOGGED) > 20000:
        _MODE_LOGGED.clear()
    _MODE_LOGGED[key] = value
    logger.info(*line)


def _boxset_name(title: str) -> str:
    """"the Marvel boxset", without doubling words the title already has."""
    name = str(title or "").strip()
    if not name.lower().startswith(("the ", "a ")):
        name = f"the {name}"
    return name if name.lower().endswith("boxset") else f"{name} boxset"


def _claim_key(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool, tmdb_id, tvdb_id):
    """(group_id, media_type, tmdb_id) a boxset claim is looked up by, or None."""
    from . import mediux_boxset
    if not mediux_boxset.any_followed():
        return None
    res = _resolve(server_id, str(rating_key), library_id, is_tv, tmdb_id, tvdb_id)
    if not res:
        return None
    group_id, media_type, (id_type, item_id) = res
    tmdb = int(item_id) if id_type == "tmdb" else None
    if tmdb is None:
        from . import mediux_first
        tmdb = mediux_first._tmdb_for(media_type, id_type, item_id) or (int(tmdb_id) if tmdb_id else None)
    return (group_id, media_type, tmdb) if tmdb else None


def boxset_pieces(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
                  tmdb_id=None, tvdb_id=None) -> Optional[set]:
    """The pieces a followed boxset sends for a Simposter design title gate()
    left to it (v1.9.165), else None: the library's other pieces still go out
    (auto_extras.send_for_boxset_title). Never raises."""
    try:
        from . import mediux_boxset
        sid = server_id or "plex-1"
        key = _claim_key(sid, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        if not key or not mediux_boxset.claims(*key):
            return None
        if effective_for_item(sid, str(rating_key), library_id, is_tv, tmdb_id=tmdb_id, tvdb_id=tvdb_id)[0] != "full" \
                or _followed_mode(sid, rating_key, library_id, is_tv, tmdb_id, tvdb_id):
            return None
        return mediux_boxset.claim_pieces(*key)
    except Exception as e:
        logger.debug("[MODE] boxset pieces failed for %s: %s", rating_key, e)
        return None


def _boxset_claim(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                  tmdb_id=None, tvdb_id=None) -> Optional[str]:
    """The followed boxset that will send this title's poster (and start it
    now), else None. Never raises."""
    try:
        from . import mediux_boxset
        key = _claim_key(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        box = mediux_boxset.claims(*key) if key else None
        if box:
            mediux_boxset.queue_apply_new(delay=5.0)
        return box
    except Exception as e:
        logger.debug("[MODE] boxset check failed for %s: %s", rating_key, e)
        return None


def automatic_mode(mode: str, reason: str, followed: Optional[str]) -> Tuple[str, str]:
    """What an automatic path does with a title (v1.9.36, shared by gate() and
    poster_plan): "full" renders it, "overlay_only" draws overlays on the
    server's poster, "leave_alone" skips it. `followed` is _followed_mode():
    a poster that follows a MediUX set is left to the follow job (overlays
    only if it follows with overlays). MediUX first titles are sent by
    mediux_first, never rendered here."""
    if mode == "full" and followed:
        return followed, "following a MediUX set"
    if mode in MEDIUX_MODES:
        return followed or "leave_alone", "MediUX"
    return mode, reason


def _followed_mode(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                   tmdb_id=None, tvdb_id=None) -> Optional[str]:
    """leave_alone/overlay_only when this title's show/movie poster follows a
    MediUX set, else None. Never raises."""
    try:
        from . import custom_posters, mediux_follow
        media_type = "tv" if is_tv else "movie"
        key = str(rating_key)
        tmdb, tvdb = db.get_ids_for_rating_key(key)
        if not tmdb and not tvdb and is_tv:
            with db.get_db() as conn:
                r = conn.execute("SELECT show_rating_key FROM season_media_info WHERE rating_key=?",
                                 (key,)).fetchone()
            if r and r["show_rating_key"]:
                key = str(r["show_rating_key"])
                tmdb, tvdb = db.get_ids_for_rating_key(key)
        if not tmdb and not tvdb:
            tmdb, tvdb = tmdb_id, tvdb_id
        ikey = custom_posters._item_key(media_type, tmdb, tvdb)
        lib = library_id or db.get_library_id_for_rating_key(key)
        if not ikey or not lib:
            return None
        gid = group_id_for(server_id, str(lib), media_type)
        if not mediux_follow.is_followed(gid, media_type, ikey, "poster"):
            return None
        return "overlay_only" if mediux_follow.follows_with_overlays(gid, media_type, ikey) else "leave_alone"
    except Exception as e:
        logger.debug("[MODE] MediUX follow lookup failed for %s: %s", rating_key, e)
        return None


def infer_is_tv(rating_key: str) -> bool:
    """True unless the key is a cached movie (shows, seasons and unknown keys)."""
    try:
        with db.get_db() as conn:
            return conn.execute("SELECT 1 FROM movie_cache WHERE rating_key = ? LIMIT 1",
                                (str(rating_key),)).fetchone() is None
    except Exception:
        return False


RULE_SOURCES = ("plex_label", "arr_tag")
_ARR_REASONS = ("radarr tag", "sonarr tag")
from .plan_names import MODE_NAMES as _MODE_NAMES  # noqa: E402
# Leave alone wins over the others; among equals the earlier rule wins.
# "full" (v1.9.89): a rule can say Simposter design, usually with its own
# preset. It ranks below the others, so Keep server poster or MediUX still win.
_RULE_RANK = {"full": 0, "overlay_only": 1, "mediux": 1, "mediux_overlay": 1, "leave_alone": 2}
# v1.9.121: a rule whose poster plan is "Same as library" sets only its other
# pieces (piece_plan.py). It matches titles but never decides the poster plan.
LIBRARY_POSTER = "library"


def _find_group(group_id: str) -> Optional[Dict[str, Any]]:
    try:
        ui = db.get_ui_settings() or {}
    except Exception:
        return None
    for g in ui.get("libraryGroups") or []:
        if isinstance(g, dict) and str(g.get("id")) == str(group_id):
            return g
    return None


def _group_shape(group_id: str) -> Tuple[List[str], List[Tuple[str, str]], List[Dict[str, Any]]]:
    """(media types, members as (server_id, library_id), rules) for a group id.

    A real LibraryGroup gives its own values. `group-{type}-{lib}` with no
    group yet is an ungrouped Plex library; `lib:{server}:{lib}` is any other
    ungrouped library (media type unknown, so both). Neither has rules."""
    g = _find_group(group_id)
    if g:
        members = [(str(m.get("serverId")), str(m.get("libraryId")))
                   for m in (g.get("members") or []) if m.get("serverId") and m.get("libraryId") is not None]
        return [g.get("mediaType") or "movie"], members, rules_for(group_id)
    gid = str(group_id)
    for mt in ("movie", "tv"):
        prefix = f"group-{mt}-"
        if gid.startswith(prefix) and len(gid) > len(prefix):
            return [mt], [("plex-1", gid[len(prefix):])], []
    if gid.startswith("lib:"):
        parts = gid.split(":", 2)
        if len(parts) == 3:
            return ["movie", "tv"], [(parts[1], parts[2])], []
    return ["movie", "tv"], [], []


def rules_for(group_id: str) -> List[Dict[str, Any]]:
    """The group's poster mode rules (LibraryGroup.posterModeRules); [] for an
    ungrouped (`lib:`) library or a group with none. Invalid entries dropped."""
    if str(group_id).startswith("lib:"):
        return []
    g = _find_group(group_id)
    out: List[Dict[str, Any]] = []
    for r in (g or {}).get("posterModeRules") or []:
        if not isinstance(r, dict):
            continue
        source = r.get("source") or "plex_label"
        value = str(r.get("value") or "").strip()
        mode = r.get("mode")
        if source in RULE_SOURCES and value and (mode in _RULE_RANK or mode == LIBRARY_POSTER):
            rule = {"source": source, "value": value, "mode": mode}
            if mode == "full" and _s(r.get("presetId")):
                rule.update(template_id=_s(r.get("templateId")) or "uniformlogo", preset_id=_s(r.get("presetId")))
            out.append(rule)
    return out


def rule_ident(rule: Dict[str, Any]) -> str:
    """A rule's identity for its stored matches (source and value, case-insensitive)."""
    return f'{rule.get("source") or "plex_label"}:{str(rule.get("value") or "").strip().lower()}'


def _rule_reason(rule: Dict[str, Any], arr_type: Optional[str] = None) -> str:
    if rule["source"] == "arr_tag":
        return f'{arr_type or "radarr"} tag "{rule["value"]}"'
    return f'plex label "{rule["value"]}"'


def _has_tag_rules(rules: List[Dict[str, Any]]) -> bool:
    return any(r["source"] == "arr_tag" for r in rules)


def _is_tag_reason(reason) -> bool:
    return str(reason or "").startswith(_ARR_REASONS)


def group_arr(group_id: str, max_age: Optional[int] = 60) -> Tuple[Optional[str], Optional[str], bool]:
    """The group's linked Radarr/Sonarr: (instance id, type, usable).

    No link: (None, None, False) -- tag rules then match nothing. A link whose
    instance is missing, disabled, of the wrong type, or can't be read is not
    usable: its tags are unknown, so tag-rule modes must be left as they are.
    max_age None: don't contact Radarr/Sonarr, use the tags read last time."""
    g = _find_group(group_id)
    from . import arr_client
    # Its link, else the first enabled one of its kind (v1.9.145).
    iid = arr_client.library_arr_id(g or {}, arr_client._instances()) if g else ""
    if not iid:
        return (None, None, False)
    inst = arr_client.get_instance(iid)
    want = "sonarr" if (g.get("mediaType") or "movie") == "tv" else "radarr"
    if not inst or inst.get("type") != want:
        return (iid, inst.get("type") if inst else None, False)
    if max_age is None:
        return (iid, want, inst.get("enabled") is not False and arr_client.sync_ok(iid))
    return (iid, want, arr_client.refresh(iid, max_age))


def _lookup_tags(get, media_type: str, key: Tuple[str, str]) -> List[str]:
    """A title's Radarr/Sonarr tags by its item key. A show Simposter only
    knows by TMDb id that Sonarr doesn't list under it is tried by TVDB id."""
    found = get(key)
    if found is None and media_type == "tv" and key[0] == "tmdb":
        from . import arr_client
        tvdb = arr_client.tvdb_for_tmdb(key[1])
        if tvdb:
            found = get(("tvdb", tvdb))
    return found or []


def _best_rule(rules: List[Dict[str, Any]], labels, tags=None):
    """(best label rule, best tag rule, indexes of every rule that matched) for a
    title's Plex labels and Radarr/Sonarr tags. Within a source, leave_alone
    beats overlay_only and the earlier rule wins a tie. tags None = unknown:
    tag rules are skipped (the caller then uses the tag result stored earlier)."""
    have = {str(l).strip().lower() for l in (labels or []) if l}
    have_tags = None if tags is None else {str(t).strip().lower() for t in tags if t}
    lab = tag = None
    hits: List[int] = []
    for i, r in enumerate(rules):
        value = r["value"].strip().lower()
        poster = r["mode"] != LIBRARY_POSTER  # "Same as library" rules only set other pieces
        if r["source"] == "plex_label":
            if value in have:
                hits.append(i)
                if poster and (lab is None or _RULE_RANK[r["mode"]] > _RULE_RANK[lab["mode"]]):
                    lab = r
        elif have_tags is not None and value in have_tags:
            hits.append(i)
            if poster and (tag is None or _RULE_RANK[r["mode"]] > _RULE_RANK[tag["mode"]]):
                tag = r
    return lab, tag, hits


def _combine(lab: Optional[Tuple[str, str]], tag: Optional[Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """The stronger of a label result and a tag result, each (mode, reason) or None."""
    if lab and tag:
        return tag if _RULE_RANK.get(tag[0], 0) > _RULE_RANK.get(lab[0], 0) else lab
    return lab or tag


def _stored_tag(row) -> Optional[Tuple[str, str]]:
    """What the tag rules last decided for a title (kept apart from the
    combined rule mode, so it survives while Radarr/Sonarr can't be read)."""
    if row is None:
        return None
    if row["tag_mode"]:
        return (row["tag_mode"], row["tag_reason"] or "")
    if row["rule_mode"] and _is_tag_reason(row["rule_reason"]):
        return (row["rule_mode"], row["rule_reason"])
    return None


def _stored_tag_modes(group_id: str, media_type: str) -> Dict[Tuple[str, str], Tuple[str, str]]:
    out: Dict[Tuple[str, str], Tuple[str, str]] = {}
    with db.get_db() as conn:
        for r in conn.execute("SELECT * FROM poster_modes WHERE group_id=? AND media_type=?",
                              (group_id, media_type)).fetchall():
            t = _stored_tag(r)
            if t:
                out[(r["id_type"], r["item_id"])] = t
    return out


def _labels(raw) -> List[str]:
    try:
        v = json.loads(raw) if raw else []
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _cached_rows(members: List[Tuple[str, str]], media_type: str) -> List[Any]:
    if not members:
        return []
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    cols = "rating_key, server_id, library_id, tmdb_id, labels_json" + (", tvdb_id" if media_type == "tv" else "")
    where = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(members))
    params: List[Any] = []
    for s, l in members:
        params += [s, l]
    with db.get_db() as conn:
        return conn.execute(f"SELECT {cols} FROM {table} WHERE {where}", params).fetchall()


def evaluate_group(group_id: str, tags_max_age: Optional[int] = 60, apply: bool = True) -> Dict[str, Any]:
    """Re-apply the group's rules to its cached items (Plex members' labels,
    the linked Radarr/Sonarr's tags), replacing every rule mode in the group.
    Manual modes are kept. When the linked Radarr/Sonarr can't be read, each
    title keeps the result its tag rules gave last time (label rules are still
    applied), and the match count of a tag rule is None (unknown).
    apply False: only count the matches (Settings shows them), change nothing."""
    media_types, members, rules = _group_shape(group_id)
    default = default_for(group_id)
    matched = changed = 0
    per_rule: List[Optional[int]] = [0] * len(rules)
    tags: Optional[Dict[Tuple[str, str], List[str]]] = None
    arr_type = None
    outage = False
    if _has_tag_rules(rules):
        iid, arr_type, usable = group_arr(group_id, tags_max_age)
        if iid is None:
            tags = {}
        elif usable:
            from . import arr_client
            tags = arr_client.tags_for(iid)
        else:
            outage = True
            logger.warning("[MODE] %s: its Radarr/Sonarr tags couldn't be read; poster modes set by tag rules "
                           "are kept as they are", group_id)
    for mt in media_types:
        stored = _stored_tag_modes(group_id, mt) if outage else {}
        stored_hits = _group_hits(group_id, mt) if outage else {}
        matches: Dict[Tuple[str, str], Tuple[str, str]] = {}
        tag_modes: Dict[Tuple[str, str], Tuple[str, str]] = {}
        rule_keys: List[set] = [set() for _ in rules]
        hit_idx: Dict[Tuple[str, str], set] = {}
        if rules or default:
            for row in _cached_rows(members, mt):
                key = item_key(mt, row["tmdb_id"], row["tvdb_id"] if mt == "tv" else None)
                if not key:
                    continue
                labels = _labels(row["labels_json"]) if (row["server_id"] or "plex-1") == "plex-1" else []
                item_tags = None if tags is None else (_lookup_tags(tags.get, mt, key) if tags else [])
                lab_rule, tag_rule, hits = _best_rule(rules, labels, item_tags)
                for i in hits:
                    rule_keys[i].add(key)
                if hits:
                    hit_idx.setdefault(key, set()).update(hits)
                if outage:
                    tag = stored.get(key)
                else:
                    tag = (tag_rule["mode"], _rule_reason(tag_rule, arr_type)) if tag_rule else None
                if tag:
                    tag_modes[key] = tag
                best = _combine((lab_rule["mode"], _rule_reason(lab_rule)) if lab_rule else None, tag)
                if best is None:
                    if not default:
                        continue
                    best = (default, DEFAULT_REASON)
                prev = matches.get(key)
                if prev is None or _rank(best) > _rank(prev):
                    matches[key] = best
        if outage:
            # A tag-ruled title that isn't in the cache right now keeps its mode too.
            for key, tag in stored.items():
                matches.setdefault(key, tag)
        hits_by_key = {key: [rule_ident(rules[i]) for i in sorted(idx)] for key, idx in hit_idx.items()}
        if outage:
            # Tags unknown: each title keeps the tag rules it matched last time.
            for key, old in stored_hits.items():
                kept = [h for h in old if h.startswith("arr_tag:")]
                if kept:
                    hits_by_key[key] = _ordered_hits(rules, (hits_by_key.get(key) or []) + kept)
        for i, keys in enumerate(rule_keys):
            if outage and rules[i]["source"] == "arr_tag":
                per_rule[i] = None
            elif per_rule[i] is not None:
                per_rule[i] += len(keys)
        matched += len(matches)
        if not apply:
            continue
        replace_group_hits(group_id, mt, hits_by_key)
        changed += len(set_rule_modes(group_id, mt, matches, None if outage else tag_modes))
    if changed:
        logger.info("[MODE] %s: %d title(s) matched poster mode rules%s, %d changed", group_id, matched,
                    f" or the library default ({_MODE_NAMES.get(default, default)})" if default else "", changed)
    return {"matched": matched, "changed": changed, "per_rule": per_rule}


# v1.9.121: every rule a title matches (not just the one that set its poster
# plan), as rule_ident()s in rule-list order, so piece_plan can stack the
# rules' pieces. Kept apart from poster_modes, whose rows mean "a mode".
_HITS_TABLE = ("CREATE TABLE IF NOT EXISTS poster_rule_hits (group_id TEXT NOT NULL, media_type TEXT NOT NULL, "
               "id_type TEXT NOT NULL, item_id TEXT NOT NULL, hits TEXT NOT NULL, "
               "PRIMARY KEY (group_id, media_type, id_type, item_id))")


def _ordered_hits(rules: List[Dict[str, Any]], hits: List[str]) -> List[str]:
    """hits without repeats, in rule-list order (ones no rule has any more last)."""
    order = {}
    for i, r in enumerate(rules):
        order.setdefault(rule_ident(r), i)
    seen: List[str] = []
    for h in hits:
        if h not in seen:
            seen.append(h)
    return sorted(seen, key=lambda h: order.get(h, len(order)))


def _parse_hits(raw) -> List[str]:
    try:
        v = json.loads(raw) if raw else []
        return [str(h) for h in v] if isinstance(v, list) else []
    except Exception:
        return []


def stored_hits_for(group_id: str, media_type: str, key: Tuple[str, str]) -> Optional[List[str]]:
    """The rules this title matched at its last evaluation ([] none), or None
    when it hasn't been evaluated since v1.9.121. Never raises."""
    try:
        with db.get_db() as conn:
            conn.execute(_HITS_TABLE)
            r = conn.execute("SELECT hits FROM poster_rule_hits WHERE group_id=? AND media_type=? AND id_type=? "
                             "AND item_id=?", (group_id, media_type, key[0], str(key[1]))).fetchone()
            if r is not None:
                return _parse_hits(r[0])
            # A group evaluated since then stores a marker row: no row means no matches.
            m = conn.execute("SELECT 1 FROM poster_rule_hits WHERE group_id=? AND media_type=? AND id_type='' "
                             "AND item_id=''", (group_id, media_type)).fetchone()
        return [] if m is not None else None
    except Exception as e:
        logger.debug("[MODE] Couldn't read rule matches for %s %s: %s", group_id, key, e)
        return None


def _group_hits(group_id: str, media_type: str) -> Dict[Tuple[str, str], List[str]]:
    with db.get_db() as conn:
        conn.execute(_HITS_TABLE)
        rows = conn.execute("SELECT id_type, item_id, hits FROM poster_rule_hits WHERE group_id=? AND media_type=? "
                            "AND id_type != ''", (group_id, media_type)).fetchall()
    return {(r[0], r[1]): _parse_hits(r[2]) for r in rows}


def _write_hits(conn, group_id: str, media_type: str, key: Tuple[str, str], hits: List[str]) -> None:
    conn.execute(_HITS_TABLE)
    args = (group_id, media_type, key[0], str(key[1]))
    if hits:
        conn.execute("INSERT OR REPLACE INTO poster_rule_hits (group_id, media_type, id_type, item_id, hits) "
                     "VALUES (?,?,?,?,?)", args + (json.dumps(hits),))
    else:
        conn.execute("DELETE FROM poster_rule_hits WHERE group_id=? AND media_type=? AND id_type=? AND item_id=?", args)


def replace_group_hits(group_id: str, media_type: str, hits_by_key: Dict[Tuple[str, str], List[str]]) -> None:
    """Store a whole group's rule matches (an empty marker row says it was evaluated)."""
    with db.get_db() as conn:
        conn.execute(_HITS_TABLE)
        conn.execute("DELETE FROM poster_rule_hits WHERE group_id=? AND media_type=?", (group_id, media_type))
        conn.execute("INSERT INTO poster_rule_hits (group_id, media_type, id_type, item_id, hits) "
                     "VALUES (?, ?, '', '', '[]')", (group_id, media_type))
        conn.executemany("INSERT INTO poster_rule_hits (group_id, media_type, id_type, item_id, hits) "
                         "VALUES (?,?,?,?,?)", [(group_id, media_type, k[0], str(k[1]), json.dumps(h))
                                                for k, h in hits_by_key.items() if h])


def _rank(result: Tuple[str, str]) -> int:
    """A rule result's strength: the library default is below every rule."""
    return -1 if result[1] == DEFAULT_REASON else _RULE_RANK.get(result[0], 0)


def _cached_labels(group_id: str, media_type: str, key: Tuple[str, str]) -> List[str]:
    """The cached Plex labels of a title's Plex copies in the group."""
    _types, members, _rules = _group_shape(group_id)
    plex = [m for m in members if m[0] == "plex-1"]
    if not plex or (key[0] == "tvdb" and media_type != "tv"):
        return []
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    col = "tvdb_id" if key[0] == "tvdb" else "tmdb_id"
    where = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(plex))
    params: List[Any] = [key[1]]
    for s_id, lib in plex:
        params += [s_id, lib]
    with db.get_db() as conn:
        rows = conn.execute(f"SELECT labels_json FROM {table} WHERE CAST({col} AS TEXT) = ? AND ({where})",
                            params).fetchall()
    out: List[str] = []
    for r in rows:
        out += _labels(r["labels_json"])
    return out


def evaluate_item(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                  labels: Optional[List[str]] = None, tmdb_id=None, tvdb_id=None,
                  fresh_tags: bool = False) -> Tuple[str, str]:
    """Apply the group's rules to one title and return its effective (mode, reason).

    labels: fresh Plex labels (a Plex webhook); None = use the cached ones.
    fresh_tags: re-read the linked Radarr/Sonarr (at most once a minute) and
    use this title's tags. When tags aren't read now, or can't be, the result
    the tag rules gave last time is used. tmdb_id/tvdb_id: the item's ids when
    it isn't cached yet. On an error the stored mode is returned."""
    try:
        res = _resolve(server_id, rating_key, library_id, is_tv, tmdb_id, tvdb_id)
        if not res:
            return ("full", "")
        group_id, media_type, key = res
        rules = rules_for(group_id)
        tag_rules = _has_tag_rules(rules)
        use_labels = labels is not None and server_id == "plex-1"
        use_tags = fresh_tags and tag_rules
        if not (use_labels or use_tags):
            with db.get_db() as conn:
                return _eff_d(_row(conn, group_id, media_type, key), group_id)
        if not use_labels:
            labels = _cached_labels(group_id, media_type, key)
        item_tags: Optional[List[str]] = None
        arr_type = None
        if use_tags:
            iid, arr_type, usable = group_arr(group_id, 60)
            if iid is None:
                item_tags = []
            elif usable:
                from . import arr_client
                item_tags = _lookup_tags(lambda k: arr_client.tags_of(iid, k), media_type, key)
        lab_rule, tag_rule, hit_list = _best_rule(rules, labels, item_tags)
        lab = (lab_rule["mode"], _rule_reason(lab_rule)) if lab_rule else None
        new_hits = [rule_ident(rules[i]) for i in hit_list]
        if item_tags is None:
            # Tags weren't read now: keep the tag rules this title matched last time.
            kept = [h for h in (stored_hits_for(group_id, media_type, key) or []) if h.startswith("arr_tag:")]
            new_hits = _ordered_hits(rules, new_hits + kept)
        with db.get_db() as conn:
            _write_hits(conn, group_id, media_type, key, new_hits)
            row = _row(conn, group_id, media_type, key)
            before = _eff_d(row, group_id)[0]
            if not tag_rules:
                tag_val, tag_write = None, (None, None)
            elif item_tags is not None:
                tag_val = (tag_rule["mode"], _rule_reason(tag_rule, arr_type)) if tag_rule else None
                tag_write = tag_val or (None, None)
            else:
                tag_val, tag_write = _stored_tag(row), _KEEP
            best = _combine(lab, tag_val)
            if best is None and default_for(group_id):
                best = (default_for(group_id), DEFAULT_REASON)
            _apply_rule(conn, group_id, media_type, key, row,
                        best[0] if best else None, best[1] if best else None, tag_write)
            result = _eff_d(_row(conn, group_id, media_type, key), group_id)
        if result[0] != before:
            on_mode_change(group_id, media_type, key[0], key[1], result[0])
        return result
    except Exception as e:
        logger.warning("[MODE] Couldn't apply rules to %s, using its stored mode: %s", rating_key, e)
        return effective_for_item(server_id, rating_key, library_id, is_tv, tmdb_id=tmdb_id, tvdb_id=tvdb_id)


def evaluate_item_labels(server_id: str, rating_key: str, library_id: Optional[str], is_tv: bool,
                         labels: List[str], tmdb_id=None, tvdb_id=None) -> Tuple[str, str]:
    """Apply the group's label rules to one title from fresh labels (webhooks)."""
    return evaluate_item(server_id, rating_key, library_id, is_tv, labels=labels,
                         tmdb_id=tmdb_id, tvdb_id=tvdb_id)


def _member_copies(group_id: str, media_type: str, id_type: str, item_id: str) -> List[Tuple[str, str, Optional[int], str]]:
    """Every member server's copy of a title: (server_id, rating_key, tmdb_id, library_id)."""
    _types, members, _rules = _group_shape(group_id)
    if not members:
        return []
    table = "tv_cache" if media_type == "tv" else "movie_cache"
    col = "tvdb_id" if id_type == "tvdb" else "tmdb_id"
    if col == "tvdb_id" and media_type != "tv":
        return []
    where = " OR ".join(["(server_id = ? AND library_id = ?)"] * len(members))
    params: List[Any] = [item_id]
    for s, l in members:
        params += [s, l]
    with db.get_db() as conn:
        rows = conn.execute(f"SELECT server_id, rating_key, tmdb_id, library_id FROM {table} "
                            f"WHERE CAST({col} AS TEXT) = ? AND ({where})", params).fetchall()
    return [(r["server_id"] or "plex-1", str(r["rating_key"]), r["tmdb_id"], r["library_id"]) for r in rows]


def on_mode_change(group_id: str, media_type: str, id_type: str, item_id: str, new_mode: str,
                   draw_overlays: bool = True) -> None:
    """Clean up after a title's effective mode changes. leave_alone: drop its
    retry-queue rows, Overlay Refresh tracking and drift marks on every member
    server. overlay_only and MediUX first: drop its retry-queue rows and drift
    marks. full: nothing. MediUX first starts (or stops) managing it. Never raises."""
    from . import mediux_first, overlay_check
    mediux_first.on_mode_change(group_id, media_type, id_type, item_id, new_mode)
    from . import kept
    if new_mode in MEDIUX_MODES and kept.is_kept(group_id, media_type, (id_type, item_id)):
        # A rule moved a title with "Keep mine" to MediUX: its poster still stays.
        from . import custom_posters
        ikey = custom_posters._item_key(media_type, mediux_first._tmdb_for(media_type, id_type, item_id),
                                        int(item_id) if id_type == "tvdb" else None)
        if ikey:
            mediux_first.on_manual(group_id, media_type, ikey, -1)
    # v2.2.0: a new plan ends a "This is fine" on the title.
    keys = [f"{id_type}:{item_id}"]
    try:
        tmdb = mediux_first._tmdb_for(media_type, id_type, item_id)
        if tmdb:
            keys.append(f"tmdb:{tmdb}")
    except Exception:
        pass
    overlay_check.forget(group_id, media_type, keys)
    if new_mode not in ("leave_alone", "overlay_only") + MEDIUX_MODES:
        return
    try:
        copies = _member_copies(group_id, media_type, id_type, item_id)
        if not copies:
            return
        if new_mode == "overlay_only" and draw_overlays:
            # v2.1.19: the plan acts as soon as it applies, not only when another
            # app changes the poster later.
            from . import overlay_only
            overlay_only.queue_first_draw([(sid, rk) for sid, rk, _t, _l in copies
                                           if not overlay_only.has_drawn(sid, rk)])
        with db.get_db() as conn:
            for server_id, rk, tmdb, lib in copies:
                keys = [rk]
                if media_type == "tv":
                    keys += [str(r["rating_key"]) for r in conn.execute(
                        "SELECT rating_key FROM season_media_info WHERE show_rating_key = ?", (rk,)).fetchall()]
                marks = ",".join("?" * len(keys))
                conn.execute(f"DELETE FROM poster_retry_queue WHERE rating_key IN ({marks})", keys)
                if new_mode == "leave_alone":
                    sql = (f"DELETE FROM overlay_state WHERE server_id = ? AND (rating_key IN ({marks}) "
                           f"OR meta_rating_key IN ({marks})")
                    params: List[Any] = [server_id] + keys + keys
                    if tmdb:
                        sql += " OR (media_type = ? AND tmdb_id = ? AND (library_id IS NULL OR library_id = ?))"
                        params += [media_type, int(tmdb), lib]
                    conn.execute(sql + ")", params)
                conn.execute(f"UPDATE poster_fingerprints SET drift_detected_at = NULL, drift_score = NULL, "
                             f"drift_action = NULL WHERE server_id = ? AND asset_type = 'poster' "
                             f"AND rating_key IN ({marks})", [server_id] + keys)
        logger.info("[MODE] %s %s:%s is now %s; cleared its retry queue%s on %d server cop%s",
                    group_id, id_type, item_id, new_mode,
                    ", Overlay Refresh tracking and drift marks" if new_mode == "leave_alone" else " and drift marks",
                    len(copies), "y" if len(copies) == 1 else "ies")
    except Exception as e:
        logger.warning("[MODE] Cleanup after mode change failed for %s %s:%s: %s", group_id, id_type, item_id, e)


def annotate(items: List[Dict[str, Any]], server_id: str, library_id: Optional[str], media_type: str) -> List[Dict[str, Any]]:
    """Add poster_mode/poster_mode_reason to list items with one lookup per request."""
    modes: Dict[Tuple[str, str], Dict[str, Any]] = {}
    default = None
    if library_id:
        try:
            gid = group_id_for(server_id or "plex-1", str(library_id), media_type)
            modes = modes_for_group(gid, media_type)
            default = default_for(gid)
        except Exception as e:
            logger.debug("[MODE] Couldn't load poster modes for %s: %s", library_id, e)
    if default:
        default_m = {"mode": default, "reason": DEFAULT_REASON, "warning": ""}
    follows = _poster_follows(server_id, library_id, media_type)
    for it in items:
        key = item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id") if media_type == "tv" else None)
        m = modes.get(key) if key else None
        stored = m
        if default and (m is None or (m["mode"] == "full" and not m["reason"])):
            m = default_m
        it["poster_mode"] = m["mode"] if m else "full"
        it["poster_mode_reason"] = m["reason"] if m else ""
        it["poster_mode_warning"] = m["warning"] if m else ""
        # v2.2.0 (overlay_check): who set a hand-set plan, and the plan without it.
        it["poster_mode_set_by"] = (stored or {}).get("set_by")
        it["poster_rule_plan"] = ((stored or {}).get("rule_plan")
                                  or ((default, DEFAULT_REASON) if default else ("full", "")))
        # A poster that follows a MediUX set shows as that set (v1.9.42), as
        # the editor's Poster plan does; MediUX first keeps its own label.
        tmdb, tvdb = _s(it.get("tmdb_id")), _s(it.get("tvdb_id"))
        fkey = f"tmdb:{tmdb}" if tmdb else (f"tvdb:{tvdb}" if media_type == "tv" and tvdb else None)
        f = follows.get(fkey) if fkey and follows else None
        it["poster_following"] = f if f and it["poster_mode"] not in MEDIUX_MODES else None
    return items


def _poster_follows(server_id: str, library_id: Optional[str], media_type: str) -> Dict[str, Dict[str, Any]]:
    """item_key -> {creator, overlays} for the group's posters that follow a MediUX set. Never raises."""
    if not library_id:
        return {}
    try:
        from . import mediux_follow
        mediux_follow.ensure_tables()
        gid = group_id_for(server_id or "plex-1", str(library_id), media_type)
        with db.get_db() as conn:
            rows = conn.execute(
                "SELECT item_key, creator, with_overlays FROM mediux_follows WHERE group_id=? AND media_type=? "
                "AND piece='poster' AND season_index=-1 AND status='following'", (gid, media_type)).fetchall()
        return {r[0]: {"creator": r[1] or "", "overlays": bool(r[2])} for r in rows}
    except Exception as e:
        logger.debug("[MODE] Couldn't load MediUX follows for %s: %s", library_id, e)
        return {}


@db._invalidates_run_cache  # v2.2.0-beta.33: a running Overlay Refresh reads plans again
def set_manual(group_id: str, media_type: str, items: List[Dict[str, Any]], mode: Optional[str],
               draw_overlays: bool = False, set_by: Optional[str] = None) -> int:
    """Set (mode None: clear) the plan by hand. draw_overlays (v2.1.19, the
    Poster plan menu and the editor): a title that becomes "keep the server's
    poster, add overlays" gets them drawn on its current poster. Imports and
    Batch Edit leave it False because they draw the overlays themselves.
    `set_by` (v2.2.0): who set it (editor, list, import, wizard,
    poster_import, fix); overlay_check reads it. Cleared with the plan."""
    if mode is not None and mode not in MODES:
        raise ValueError(f"Invalid poster mode: {mode!r}")
    changes: List[Tuple[str, str, str]] = []
    count = 0
    # v2.3.0-beta.23: picking a plan (or Back to rules) ends "Keep mine".
    from . import kept
    kept.forget(group_id, media_type, [item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id")) for it in items])
    with db.get_db() as conn:
        for it in items:
            key = item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id"))
            if not key:
                continue
            row = _row(conn, group_id, media_type, key)
            before = _eff_d(row, group_id)[0]
            args = (group_id, media_type, key[0], key[1])
            if row is None:
                if mode is None:
                    continue
                conn.execute(
                    "INSERT INTO poster_modes (group_id, media_type, id_type, item_id, manual_mode, set_by) "
                    "VALUES (?,?,?,?,?,?)", args + (mode, set_by))
            else:
                if row["manual_mode"] == mode and not row["lost_mode"]:
                    if mode is not None and set_by and _col(row, "set_by") != set_by:
                        conn.execute(f"UPDATE poster_modes SET set_by=? WHERE {_WHERE}", (set_by,) + args)
                    continue
                if mode is None and not row["rule_mode"]:
                    conn.execute(f"DELETE FROM poster_modes WHERE {_WHERE}", args)
                else:
                    # Setting a mode by hand also answers a "lost its rule" heads-up.
                    conn.execute(f"UPDATE poster_modes SET manual_mode=?, set_by=?, lost_mode=NULL, lost_reason=NULL, "
                                 f"lost_at=NULL, updated_at=CURRENT_TIMESTAMP WHERE {_WHERE}",
                                 (mode, set_by if mode is not None else None) + args)
            count += 1
            after = _eff_d(_row(conn, group_id, media_type, key), group_id)[0]
            if after != before:
                changes.append((key[0], key[1], after))
    for id_type, item_id, new_mode in changes:
        on_mode_change(group_id, media_type, id_type, item_id, new_mode, draw_overlays=draw_overlays)
    return count


def send_now(group_id: str, media_type: str, items: List[Dict[str, Any]]) -> int:
    """Carry out these titles' plans now, in the background (v2.1.19: the
    Poster plan menu and the editor send right away). MediUX plans and "keep
    the server's poster, add overlays" already start on a mode change
    (on_mode_change), so this only makes the Simposter design posters.
    Returns how many server copies were queued."""
    from . import poster_plan
    work: List[Tuple[str, str, str]] = []
    for it in items:
        key = item_key(media_type, it.get("tmdb_id"), it.get("tvdb_id"))
        if not key:
            continue
        with db.get_db() as conn:
            mode = _eff_d(_row(conn, group_id, media_type, key), group_id)[0]
        if mode != "full":
            continue
        for sid, rk, _tmdb, lib in _member_copies(group_id, media_type, key[0], key[1]):
            work.append((sid, rk, lib))
    if not work:
        return 0

    def run():
        done = 0
        for sid, rk, lib in work:
            try:
                res = poster_plan.reconcile(sid, rk, lib, media_type == "tv")
                done += 1 if res.get("status") == "done" else 0
            except Exception as e:
                logger.warning("[MODE] Sending the plan for %s on %s failed: %s", rk, sid, e)
        logger.info("[MODE] %s: sent %d of %d Simposter design poster(s) after a plan change", group_id, done, len(work))
    import threading
    threading.Thread(target=run, name="plan-send-now", daemon=True).start()
    return len(work)


_KEEP = object()  # _apply_rule(tag=_KEEP): leave the stored tag result untouched


def _apply_rule(conn, group_id: str, media_type: str, key: Tuple[str, str], row,
                mode: Optional[str], reason: Optional[str], tag=_KEEP) -> None:
    """Write one title's rule result (mode None = no rule matches it).

    tag: what the tag rules alone decided, (mode, reason) or (None, None);
    _KEEP when tags weren't read. A title that had a rule mode, has no hand-set
    mode and now matches nothing drops to Full; its row is kept with
    lost_mode/lost_reason so the UI can show a heads-up (see warning_text())."""
    args = (group_id, media_type, key[0], key[1])
    set_tag = tag is not _KEEP
    tm, tr = tag if set_tag else (None, None)
    if mode:
        if row is None:
            conn.execute("INSERT INTO poster_modes (group_id, media_type, id_type, item_id, rule_mode, rule_reason, "
                         "tag_mode, tag_reason) VALUES (?,?,?,?,?,?,?,?)", args + (mode, reason, tm, tr))
            return
        tag_changed = set_tag and (row["tag_mode"], row["tag_reason"]) != (tm, tr)
        if (row["rule_mode"], row["rule_reason"]) != (mode, reason) or row["lost_mode"] or tag_changed:
            if not set_tag:
                tm, tr = row["tag_mode"], row["tag_reason"]
            conn.execute(f"UPDATE poster_modes SET rule_mode=?, rule_reason=?, tag_mode=?, tag_reason=?, "
                         f"lost_mode=NULL, lost_reason=NULL, lost_at=NULL, updated_at=CURRENT_TIMESTAMP "
                         f"WHERE {_WHERE}", (mode, reason, tm, tr) + args)
        return
    if row is None or not (row["rule_mode"] or row["rule_reason"] or row["tag_mode"]):
        return
    if row["manual_mode"]:
        conn.execute(f"UPDATE poster_modes SET rule_mode=NULL, rule_reason=NULL, tag_mode=NULL, tag_reason=NULL, "
                     f"updated_at=CURRENT_TIMESTAMP WHERE {_WHERE}", args)
    elif row["rule_mode"] and row["rule_reason"] == DEFAULT_REASON:
        # The library default was changed back to Simposter design: no "lost its rule" heads-up.
        if row["lost_mode"]:
            conn.execute(f"UPDATE poster_modes SET rule_mode=NULL, rule_reason=NULL, tag_mode=NULL, tag_reason=NULL "
                         f"WHERE {_WHERE}", args)
        else:
            conn.execute(f"DELETE FROM poster_modes WHERE {_WHERE}", args)
    elif row["rule_mode"]:
        conn.execute(f"UPDATE poster_modes SET rule_mode=NULL, rule_reason=NULL, tag_mode=NULL, tag_reason=NULL, "
                     f"lost_mode=?, lost_reason=?, lost_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP "
                     f"WHERE {_WHERE}", (row["rule_mode"], row["rule_reason"]) + args)
    elif row["lost_mode"]:
        conn.execute(f"UPDATE poster_modes SET rule_reason=NULL, tag_mode=NULL, tag_reason=NULL WHERE {_WHERE}", args)
    else:
        conn.execute(f"DELETE FROM poster_modes WHERE {_WHERE}", args)


@db._invalidates_run_cache  # v2.2.0-beta.33: a running Overlay Refresh reads plans again
def set_rule_modes(group_id: str, media_type: str,
                   matches: Dict[Tuple[str, str], Tuple[str, str]],
                   tag_modes: Optional[Dict[Tuple[str, str], Tuple[str, str]]] = None) -> List[Tuple[str, str]]:
    """Replace rule_mode/rule_reason for the whole group+type.

    Keys in `matches` get the value, all others are cleared. tag_modes: what
    the tag rules alone decided per title this pass ({} = nothing matched);
    None = tags weren't read, leave each matched title's stored tag result.
    Returns the keys whose effective mode changed."""
    for mode, _reason in matches.values():
        if mode not in MODES:
            raise ValueError(f"Invalid poster mode: {mode!r}")
    changed: List[Tuple[str, str]] = []
    new_modes: Dict[Tuple[str, str], str] = {}
    with db.get_db() as conn:
        rows = conn.execute("SELECT * FROM poster_modes WHERE group_id=? AND media_type=?",
                            (group_id, media_type)).fetchall()
        existing = {(r["id_type"], r["item_id"]): r for r in rows}
        for key, r in existing.items():
            if key in matches or not (r["rule_mode"] or r["rule_reason"] or r["tag_mode"]):
                continue
            before = _eff(r)[0]
            _apply_rule(conn, group_id, media_type, key, r, None, None, (None, None))
            after = r["manual_mode"] or "full"
            if after != before:
                changed.append(key)
                new_modes[key] = after
        for key, (mode, reason) in matches.items():
            r = existing.get(key)
            before = _eff(r)[0]
            tag = _KEEP if tag_modes is None else (tag_modes.get(key) or (None, None))
            _apply_rule(conn, group_id, media_type, key, r, mode, reason, tag)
            after = r["manual_mode"] if (r is not None and r["manual_mode"]) else mode
            if after != before:
                changed.append(key)
                new_modes[key] = after
    for key in changed:
        on_mode_change(group_id, media_type, key[0], key[1], new_modes[key])
    return changed


def warning_text(row) -> str:
    """The heads-up for a title that dropped to Full because its rule stopped matching."""
    if row is None or not row["lost_mode"] or row["manual_mode"] or row["rule_mode"]:
        return ""
    was = _MODE_NAMES.get(row["lost_mode"], row["lost_mode"])
    why = f" ({row['lost_reason']})" if row["lost_reason"] else ""
    return (f"Was {was}{why}. That rule no longer matches, so the title follows the library default "
            f"now, and Simposter may replace its poster.")


def clear_lost(group_id: str, media_type: str, keys: List[Tuple[str, str]]) -> int:
    """Dismiss the "lost its rule" heads-up for these titles. Returns how many had one."""
    n = 0
    with db.get_db() as conn:
        for key in keys:
            args = (group_id, media_type, key[0], key[1])
            row = _row(conn, group_id, media_type, key)
            if row is None or not row["lost_mode"]:
                continue
            if row["manual_mode"] or row["rule_mode"]:
                conn.execute(f"UPDATE poster_modes SET lost_mode=NULL, lost_reason=NULL, lost_at=NULL WHERE {_WHERE}", args)
            else:
                conn.execute(f"DELETE FROM poster_modes WHERE {_WHERE}", args)
            n += 1
    return n


def clear_lost_for_item(server_id: Optional[str], rating_key: str, is_tv: Optional[bool] = None) -> None:
    """Simposter sent a full poster for this title: nothing left to warn about. Never raises."""
    try:
        with db.get_db() as conn:
            if conn.execute("SELECT 1 FROM poster_modes WHERE lost_mode IS NOT NULL LIMIT 1").fetchone() is None:
                return
        tv = infer_is_tv(rating_key) if is_tv is None else is_tv
        res = _resolve(server_id or "plex-1", str(rating_key), None, tv)
        if res:
            clear_lost(res[0], res[1], [res[2]])
    except Exception as e:
        logger.debug("[MODE] Clearing the lost-rule heads-up for %s failed: %s", rating_key, e)


def modes_for_group(group_id: str, media_type: str) -> Dict[Tuple[str, str], Dict[str, Any]]:
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    with db.get_db() as conn:
        for r in conn.execute("SELECT * FROM poster_modes WHERE group_id=? AND media_type=?",
                              (group_id, media_type)).fetchall():
            mode, reason = _eff(r)
            out[(r["id_type"], r["item_id"])] = {"mode": mode, "reason": reason, "manual": r["manual_mode"],
                                                 "warning": warning_text(r), "set_by": _col(r, "set_by"),
                                                 "rule_plan": rule_plan(r, group_id)}
    return out


def tv_lookup(modes: Dict[Tuple[str, str], Dict[str, Any]], tmdb_id, tvdb_id) -> Optional[Dict[str, Any]]:
    key = item_key("tv", tmdb_id, tvdb_id)
    return modes.get(key) if key else None
