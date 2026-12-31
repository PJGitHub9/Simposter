"""Small helpers for the webhook handlers: template id cleanup, the duplicate
cooldown, cache updates, item labels and poster mode checks. Split out of
webhooks.py; webhooks.py re-exports these names."""
import re
from typing import Any, Dict, Optional, List
import xml.etree.ElementTree as ET
import time
import threading

from ..config import logger, settings, plex_headers, plex_session
from ..schemas import Movie
from .. import database as db
from .. import cache


def _normalize_template_id(template_id: str) -> str:
    """
    Convert legacy 'default' and 'universal' template IDs to 'uniformlogo'.
    Provides backward compatibility for existing webhook configurations.
    """
    if template_id in ('default', 'universal'):
        logger.info(f"[WEBHOOK] Converting legacy template '{template_id}' to 'uniformlogo'")
        return 'uniformlogo'
    return template_id


# When Sonarr imports multiple episodes for the same season, each episode
# fires a separate webhook. This cooldown coalesces them so only one
# poster generation runs per show+season combo within the cooldown window.
_webhook_cooldowns: Dict[str, float] = {}


_webhook_cooldown_lock = threading.Lock()


WEBHOOK_COOLDOWN_SECONDS = 300  # 5 minutes


def _cooldown_scope(media_type: str, group_id=None, group=None, library_id=None) -> str:
    """The library group a Radarr/Sonarr webhook is for, as its cooldown scope
    (v1.9.141): group_id as is; a group name (the URL maker's ?group=) or a
    library id is turned into its group's id, so the same library always gets
    the same scope. "" for a webhook with no library (the older kind)."""
    if group_id:
        return str(group_id)
    groups = [g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])
              if isinstance(g, dict) and g.get("mediaType") == media_type]
    name = str(group or "").strip().lower()
    if name:
        for g in groups:
            if str(g.get("name") or "").strip().lower() == name:
                return str(g.get("id"))
    if library_id:
        for g in groups:
            if any(str(m.get("libraryId")) == str(library_id) for m in g.get("members") or []):
                return str(g.get("id"))
    # A name or library that matches no group (renamed or removed): treated as
    # a webhook with no library, so it shares the older webhooks' cooldown and
    # never draws a title a second time (v1.9.142).
    return ""


def _check_scoped_cooldown(prefix: str, scope: str, suffix: str, media_type: str) -> str:
    """Cooldown for a Radarr/Sonarr webhook (v1.9.141). Returns "" to go on,
    else why to skip: "self" (this library, or a webhook with no library, had
    it) or "library" (a webhook with no library, skipped because one library's
    webhook has the title; see defer_older / run_deferred_older, v1.9.142).

    A per-library webhook is skipped when its own library, or a webhook with no
    library, handled the title within the cooldown. A webhook with no library
    (the older kind, kept next to the new ones) is skipped when any library
    handled it, and blocks them all: so keeping an old webhook never draws a
    title twice, and one Radarr with a webhook per library still reaches the
    library the title is in."""
    if scope:
        keys = [f"{prefix}:{scope}:{suffix}", f"{prefix}::{suffix}"]
        mark = keys[:1]
    else:
        groups = [g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])
                  if isinstance(g, dict) and g.get("mediaType") == media_type]
        keys = [f"{prefix}::{suffix}"] + [f"{prefix}:{g.get('id')}:{suffix}" for g in groups]
        mark = keys
    with _webhook_cooldown_lock:
        now = time.time()
        for i, k in enumerate(keys):
            last = _webhook_cooldowns.get(k)
            if last and (now - last) < WEBHOOK_COOLDOWN_SECONDS:
                logger.info(f"[WEBHOOK] Cooldown active for key '{k}' - skipping duplicate (last processed {int(now - last)}s ago)")
                return "library" if (not scope and i > 0) else "self"
        for k in mark:
            _webhook_cooldowns[k] = now
    return ""


def release_scoped_cooldown(cooldown: Optional[tuple]) -> None:
    """Take back the cooldown a Radarr/Sonarr webhook set when its job then
    didn't find the title (v2.1.23). `cooldown` is the (prefix, scope, suffix,
    media_type) given to _check_scoped_cooldown(). Without this, a job that
    gave up still blocked the same title's next events for 5 minutes: a new
    show's later episode imports were all skipped as duplicates, so its poster
    was never made."""
    if not cooldown:
        return
    try:
        prefix, scope, suffix, media_type = cooldown
        if scope:
            keys = [f"{prefix}:{scope}:{suffix}"]
        else:
            groups = [g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])
                      if isinstance(g, dict) and g.get("mediaType") == media_type]
            keys = [f"{prefix}::{suffix}"] + [f"{prefix}:{g.get('id')}:{suffix}" for g in groups]
        with _webhook_cooldown_lock:
            for k in keys:
                _webhook_cooldowns.pop(k, None)
        logger.info("[WEBHOOK] Cooldown cleared for %s, so its next event can try again", keys[0])
    except Exception as e:
        logger.debug("[WEBHOOK] Couldn't clear the cooldown %s: %s", cooldown, e)


# Older webhooks (no library) skipped because a per-library webhook took the
# title (v1.9.142). If every library webhook that took it turns out not to
# hold it (one Radarr, the title went to a library whose webhook is in another
# Radarr), the older webhook's own work runs then, so the title still gets its
# poster. If any of them finds it, the older one is dropped (v1.9.143), so a
# title is never drawn twice.
_deferred_older: Dict[str, tuple] = {}
_scoped_runs: Dict[str, dict] = {}
_DEFERRED_TTL = 1800


def _tidy(now: float) -> None:
    for d in (_deferred_older, _scoped_runs):
        for k in [k for k, v in d.items() if now - (v[0] if isinstance(v, tuple) else v["t"]) > _DEFERRED_TTL]:
            del d[k]


def scoped_started(key: str) -> None:
    """A per-library webhook took the title (key "prefix::suffix")."""
    if not key:
        return
    with _webhook_cooldown_lock:
        now = time.time()
        _tidy(now)
        st = _scoped_runs.get(key)
        if st is None or st["pending"] == 0:
            # A new event for this title: an earlier one's result doesn't count (v1.9.144).
            st = _scoped_runs[key] = {"t": now, "pending": 0, "found": False}
        st["pending"] += 1
        st["t"] = now


def scoped_finished(key: str, found: bool) -> None:
    """A per-library webhook that took the title is done: found it, or missed
    quietly. When the last one is done and none found it, the held older
    webhook runs; when one found it, the held one is dropped."""
    if not key:
        return
    run = None
    with _webhook_cooldown_lock:
        st = _scoped_runs.get(key)
        if st is None:
            return
        st["pending"] = max(0, st["pending"] - 1)
        st["found"] = st["found"] or found
        if st["pending"] == 0:
            item = _deferred_older.pop(key, None)
            if item and not st["found"]:
                run = item
                # Taken now: a library webhook arriving late for this title is
                # skipped, so it's never drawn twice (v1.9.144).
                _webhook_cooldowns[key] = time.time()
    if run:
        _t, func, kwargs = run
        logger.info("[WEBHOOK] No library's webhook found the title; running the older webhook for every library")
        try:
            func(**kwargs)
        except Exception as e:
            logger.error("[WEBHOOK] Older webhook run failed: %s", e)


def defer_older(prefix: str, suffix: str, func, kwargs: dict) -> str:
    """Hold an older webhook's work. Returns "held"; "run" when every library
    webhook that took the title already missed (queue it now); "drop" when one
    already found it."""
    key = f"{prefix}::{suffix}"
    with _webhook_cooldown_lock:
        now = time.time()
        _tidy(now)
        st = _scoped_runs.get(key)
        if st and st["pending"] == 0:
            if not st["found"]:
                _webhook_cooldowns[key] = now
            return "drop" if st["found"] else "run"
        _deferred_older[key] = (now, func, kwargs)
    return "held"


_run_local = threading.local()


def note_quiet_miss(key: str) -> None:
    """Called where a per-library webhook stops quietly without the title."""
    if key:
        _run_local.missed = True


def run_tracked(func, key: str, kwargs: dict) -> None:
    """Run a per-library webhook's work, then tell the held older webhook (if
    any) whether it found the title. An error counts as found, so the older
    one never draws over it."""
    _run_local.missed = False
    try:
        func(**kwargs)
    finally:
        missed = bool(getattr(_run_local, "missed", False))
        _run_local.missed = False
        scoped_finished(key, not missed)


def _library_in_no_group(media_type: str, library_id) -> bool:
    """A ?library_id= that no library group holds while there are groups of
    this kind (a library removed since the webhook was made, v1.9.143)."""
    if not library_id:
        return False
    groups = [g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])
              if isinstance(g, dict) and g.get("mediaType") == media_type and g.get("members")]
    return bool(groups) and not any(str(m.get("libraryId")) == str(library_id)
                                    for g in groups for m in g.get("members") or [])


def _held_by_other_library(media_type: str, scope: str, ext_id) -> Optional[str]:
    """For a per-library webhook (v1.9.141): the name of another library group
    that already holds this title when this one doesn't, from the library
    cache, so the webhook can stop at once instead of retrying. None when this
    library holds it, nobody does yet (a new import), or it can't tell."""
    if not scope or not ext_id:
        return None
    try:
        groups = [g for g in ((db.get_ui_settings() or {}).get("libraryGroups") or [])
                  if isinstance(g, dict) and g.get("mediaType") == media_type]
        if not any(str(g.get("id")) == scope for g in groups):
            return None
        table, col = ("movie_cache", "tmdb_id") if media_type == "movie" else ("tv_cache", "tvdb_id")
        with db.get_db() as conn:
            rows = conn.execute(f"SELECT library_id, server_id FROM {table} WHERE {col} = ?", (int(ext_id),)).fetchall()
        held = {(str(r[1] or "plex-1"), str(r[0])) for r in rows}
        if not held:
            return None

        def holds(g):
            return any((str(m.get("serverId") or "plex-1"), str(m.get("libraryId"))) in held for m in g.get("members") or [])
        mine = next(g for g in groups if str(g.get("id")) == scope)
        if holds(mine):
            return None
        other = next((g for g in groups if str(g.get("id")) != scope and holds(g)), None)
        return (other.get("name") or other.get("id")) if other else None
    except Exception as e:
        logger.debug("[WEBHOOK] Library check skipped: %s", e)
        return None


def _other_library_groups(media_type: str, scope: str) -> int:
    """How many other library groups of this media type there are (v1.9.141)."""
    if not scope:
        return 0
    groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    return sum(1 for g in groups if isinstance(g, dict) and g.get("mediaType") == media_type
               and str(g.get("id")) != scope and g.get("members"))


def _check_webhook_cooldown(key: str) -> bool:
    """
    Check if a webhook with this key was recently processed.

    Returns True if the webhook should be SKIPPED (within cooldown period).
    Returns False if the webhook should be PROCESSED (first occurrence or cooldown expired).
    """
    with _webhook_cooldown_lock:
        now = time.time()
        last_processed = _webhook_cooldowns.get(key)

        if last_processed and (now - last_processed) < WEBHOOK_COOLDOWN_SECONDS:
            logger.info(f"[WEBHOOK] Cooldown active for key '{key}' - skipping duplicate (last processed {int(now - last_processed)}s ago)")
            return True  # Skip - duplicate within cooldown

        # Record this webhook and allow processing
        _webhook_cooldowns[key] = now

        # Cleanup old entries to prevent memory growth
        cutoff = now - WEBHOOK_COOLDOWN_SECONDS * 2
        expired = [k for k, v in _webhook_cooldowns.items() if v < cutoff]
        for k in expired:
            del _webhook_cooldowns[k]

        return False  # Process this webhook


def _update_movie_cache(rating_key: str, library_id: Optional[str] = None):
    """
    Fetch movie metadata from Plex and update the cache.
    This ensures newly added movies appear in the library view.
    """
    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        logger.debug(f"[WEBHOOK] Fetching Plex metadata from: {url}")
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.content)

        video = root.find(".//Video")
        if video is not None:
            # Get library_id from the metadata if not provided
            actual_library_id = library_id
            if not actual_library_id:
                actual_library_id = video.get("librarySectionID")
                logger.debug(f"[WEBHOOK] Extracted librarySectionID from Plex: {actual_library_id}")

            if not actual_library_id:
                logger.warning(f"[WEBHOOK] No library_id found for movie {rating_key}, using 'default'")
                actual_library_id = "default"

            # Create Movie object for cache
            movie = Movie(
                key=rating_key,
                title=video.get("title", "Unknown"),
                year=int(video.get("year")) if video.get("year") else None,
                addedAt=int(video.get("addedAt", 0)),
                library_id=actual_library_id
            )

            # Get TMDB ID if available
            tmdb_id = None
            for guid in video.findall(".//Guid"):
                guid_id = guid.get("id", "")
                if "tmdb://" in guid_id:
                    try:
                        tmdb_id = int(guid_id.split("tmdb://")[1])
                    except (ValueError, IndexError):
                        pass
                    break

            cache.upsert_movie(movie, tmdb_id=tmdb_id)
            logger.info(f"[WEBHOOK] Updated movie cache for {rating_key} ({movie.title}) in library {actual_library_id}")
        else:
            logger.warning(f"[WEBHOOK] No Video element found in Plex response for {rating_key}")

    except Exception as e:
        logger.warning(f"[WEBHOOK] Failed to update movie cache for {rating_key}: {e}", exc_info=True)


def _update_tv_cache(rating_key: str, library_id: Optional[str] = None):
    """
    Fetch TV show metadata from Plex and update the cache.
    This ensures newly added shows appear in the library view.
    """
    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        logger.debug(f"[WEBHOOK] Fetching Plex TV metadata from: {url}")
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.content)

        directory = root.find(".//Directory[@type='show']")
        if directory is not None:
            # Get library_id from the metadata if not provided
            actual_library_id = library_id
            if not actual_library_id:
                actual_library_id = directory.get("librarySectionID")
                logger.debug(f"[WEBHOOK] Extracted librarySectionID from Plex: {actual_library_id}")

            if not actual_library_id:
                logger.warning(f"[WEBHOOK] No library_id found for TV show {rating_key}, using 'default'")
                actual_library_id = "default"

            # Get external IDs
            tmdb_id = None
            tvdb_id = None
            for guid in directory.findall(".//Guid"):
                guid_id = guid.get("id", "")
                if "tmdb://" in guid_id:
                    try:
                        tmdb_id = int(guid_id.split("tmdb://")[1])
                    except (ValueError, IndexError):
                        pass
                elif "tvdb://" in guid_id:
                    try:
                        tvdb_id = int(guid_id.split("tvdb://")[1])
                    except (ValueError, IndexError):
                        pass

            # Create show dict for cache
            show = {
                "key": rating_key,
                "title": directory.get("title", "Unknown"),
                "year": int(directory.get("year")) if directory.get("year") else None,
                "addedAt": int(directory.get("addedAt", 0)),
                "library_id": actual_library_id
            }

            cache.upsert_tv_show(show, tmdb_id=tmdb_id, tvdb_id=tvdb_id)
            logger.info(f"[WEBHOOK] Updated TV cache for {rating_key} ({show['title']}) in library {actual_library_id}")
        else:
            logger.warning(f"[WEBHOOK] No Directory[@type='show'] element found in Plex response for {rating_key}")

    except Exception as e:
        logger.warning(f"[WEBHOOK] Failed to update TV cache for {rating_key}: {e}", exc_info=True)


def _fetch_item_labels(rating_key: str) -> Optional[List[str]]:
    """
    Get labels for a Plex item by rating_key.

    Returns:
        List of label names (strings); an empty list when the item has none;
        None when the request failed (so a caller can tell the two apart).
    """
    try:
        url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
        r = plex_session.get(url, headers=plex_headers(), timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.content)

        labels = []
        # Look for labels in Video (movies) or Directory (TV shows)
        for elem in root.findall(".//*[@ratingKey]"):
            for label in elem.findall(".//Label"):
                tag = label.get("tag")
                if tag:
                    labels.append(tag)

        logger.debug(f"[WEBHOOK] Found labels for {rating_key}: {labels}")
        return labels
    except Exception as e:
        logger.warning(f"[WEBHOOK] Failed to get labels for {rating_key}: {e}")
        return None


def _get_item_labels(rating_key: str) -> List[str]:
    """Labels for a Plex item; an empty list if it has none or the request failed."""
    return _fetch_item_labels(rating_key) or []


def _webhook_poster_mode(server_id: Optional[str], rating_key: str, library_id: Optional[str], is_tv: bool,
                         tmdb_id=None, tvdb_id=None) -> str:
    """The title's poster mode for a webhook. A Plex item's label rules are
    applied to its fresh labels first, so a label added a moment ago counts."""
    from .. import poster_mode
    server_id = server_id or "plex-1"
    labels = None
    if server_id == "plex-1":
        # Only ask Plex for labels when the group has label rules, and keep the
        # stored mode when the request fails (None): an empty list would clear it.
        try:
            lib = library_id or db.get_library_id_for_rating_key(rating_key)
            has_rules = True
            if lib:
                has_rules = bool(poster_mode.rules_for(
                    poster_mode.group_id_for(server_id, str(lib), "tv" if is_tv else "movie")))
        except Exception:
            has_rules = True
        if has_rules:
            labels = _fetch_item_labels(rating_key)
    return poster_mode.gate(server_id, rating_key, library_id, is_tv, labels=labels,
                            tmdb_id=tmdb_id, tvdb_id=tvdb_id, fresh_tags=True, targeted=True)


def _handle_poster_mode(mode: str, server_id: Optional[str], rating_key: str, library_id: Optional[str],
                        is_tv: bool, template_id: str, preset_id: Optional[str], auto_send: bool,
                        source: str = "webhook", include_seasons: bool = False,
                        affected_seasons: Optional[List[int]] = None, other_copies: bool = True,
                        tmdb_id=None, tvdb_id=None, title: Optional[str] = None,
                        year: Optional[int] = None) -> bool:
    """Act on a non-full poster mode. Returns True when the caller must stop
    (leave_alone: nothing happens; overlay_only: overlays applied to the clean
    copy of this title -- and, with other_copies, every copy in its library
    group -- instead of a full render). False for a full title."""
    if mode == "full":
        return False
    log_title = title or rating_key
    if not title:
        try:
            log_title = db.get_title_for_rating_key(rating_key)[0] or rating_key
        except Exception:
            pass
    if mode == "leave_alone":
        from .. import auto_extras
        if auto_extras.send_for_boxset_title(server_id, rating_key, library_id, is_tv, template_id, preset_id,
                                             auto_send, source, tmdb_id=tmdb_id, tvdb_id=tvdb_id):
            logger.info("[WEBHOOK] %s: its poster is left to the boxset", log_title)
        else:
            logger.info("[WEBHOOK] %s is left alone (poster mode); nothing sent", log_title)
        return True
    if not auto_send:
        logger.info("[WEBHOOK] %s is overlay-only and sending is off for this webhook; nothing sent", log_title)
        return True
    from .. import overlay_only
    # v2.2.0: the same overlays as the first draw and drift (the preset last
    # drawn, the rule's, the last sent, the library's overlay preset); the
    # preset this webhook came with stands where the design preset stood.
    try:
        state = db.get_overlay_state(server_id or "plex-1", str(rating_key), None) or {}
    except Exception:
        state = {}
    chosen = overlay_only.resolve_preset(state, "tv" if is_tv else "movie", tmdb_id, server_id or "plex-1",
                                         library_id, str(rating_key),
                                         last_resort={"template_id": template_id, "preset_id": preset_id}
                                         if preset_id else None)
    if not chosen or not chosen.get("preset_id"):
        logger.info("[WEBHOOK] %s is overlay-only but no design is known; nothing sent", log_title)
        return True
    res = overlay_only.apply_for_title(server_id or "plex-1", rating_key, library_id, is_tv,
                                       chosen.get("template_id") or "uniformlogo", chosen["preset_id"], source,
                                       include_series=True, include_seasons=bool(is_tv and include_seasons),
                                       affected_seasons=affected_seasons, other_copies=other_copies,
                                       tmdb_id=tmdb_id, tvdb_id=tvdb_id, title_hint=title, year_hint=year)
    logger.info("[WEBHOOK] %s is overlay-only: %s (%d poster%s)", log_title, res["status"], len(res["results"]),
                "" if len(res["results"]) == 1 else "s")
    return True


def webhook_auto_send() -> bool:
    """Settings > New titles, "Send webhook posters to your media servers"
    (v2.2.0: before, only the WEBHOOK_AUTO_SEND environment variable was read
    and the switch did nothing). The environment variable still wins when it
    is set."""
    import os
    if "WEBHOOK_AUTO_SEND" in os.environ:
        return bool(settings.WEBHOOK_AUTO_SEND)
    try:
        auto = (db.get_ui_settings() or {}).get("automation") or {}
        return bool(auto.get("webhookAutoSend", True))
    except Exception:
        return True


def _get_default_remove_labels(library_id: str) -> List[str]:
    """
    Get the per-library 'Default Labels to Remove' configured in Settings.
    These are merged with the global auto-labels when sending posters via
    auto-generate, webhooks, or scheduled scans.
    """
    try:
        ui_settings = db.get_ui_settings()
        if not ui_settings:
            return []
        labels: List[str] = []
        # Both lists: TV libraries' labels live in defaultTvLabelsToRemove (this
        # used to read only the movie list, so TV labels were never removed by
        # webhooks/auto-generate/scans), and the setup wizard has stored TV
        # libraries in the movie list. Plex library ids are unique per server.
        for key in ("defaultLabelsToRemove", "defaultTvLabelsToRemove"):
            raw = ui_settings.get(key) or {}
            if isinstance(raw, dict):
                labels.extend(raw.get(str(library_id), []) or [])
            elif isinstance(raw, list):
                labels.extend(raw)
        # Kometa compatibility always removes Kometa's "Overlay" label.
        if (ui_settings.get("automation") or {}).get("kometaCompatibility"):
            labels.append("Overlay")
        out: List[str] = []
        for l in labels:
            if l and l not in out:
                out.append(l)
        return out
    except Exception as e:
        logger.warning(f"[WEBHOOK] Failed to get default remove labels for library {library_id}: {e}")
        return []


# Ids a webhook sends (v2.3.0-beta.12). They end up in addresses on Plex, TMDb
# and TVDB, so anything that isn't an id is dropped, as if it wasn't sent.
_NUMBER = re.compile(r"[0-9]{1,19}")
_IMDB = re.compile(r"tt[0-9]{1,12}")
_SERVER_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_ID_FIELDS = {
    **{k: _NUMBER for k in ("rating_key", "parent_rating_key", "grandparent_rating_key", "tmdb_id", "tvdb_id",
                            "grandparent_tmdb_id", "grandparent_tvdb_id", "tmdbId", "tvdbId")},
    "imdb_id": _IMDB, "imdbId": _IMDB, "SeriesId": _SERVER_ID,
}


def is_library_id(value) -> bool:
    return bool(_SERVER_ID.fullmatch(str(value)))


def clean_ids(payload: Dict[str, Any], source: str) -> Dict[str, Any]:
    """The payload with every id that isn't one left out."""
    dropped = []

    def clean(part, where=""):
        out = dict(part)
        for k, want in _ID_FIELDS.items():
            v = out.get(k)
            if v is None or v == "":
                continue
            if not isinstance(v, bool) and want.fullmatch(str(v).strip()):
                out[k] = v.strip() if isinstance(v, str) else v
            else:
                del out[k]
                dropped.append(where + k)
        return out

    out = clean(payload)
    for k in ("movie", "remoteMovie", "series"):
        if isinstance(out.get(k), dict):
            out[k] = clean(out[k], k + ".")
    if dropped:
        logger.warning("[%s] Ignored %s: not a valid id", source, ", ".join(dropped))
    return out
