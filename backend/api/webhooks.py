"""
Webhook handlers for automatic poster generation.

This module provides webhook endpoints for integrating with:
- Radarr: Movie library management (webhook on movie import/download)
- Sonarr: TV show library management (webhook on episode import/download)
- Tautulli: Plex activity monitoring (webhook on library events)

When configured, these webhooks automatically generate posters when new media
is added to your Plex library. Settings for auto-send and auto-labels can be
configured in the Performance tab under "Automatic Poster Generation".

Example webhook URLs:
- Radarr: http://your-server:5000/webhook/radarr/{template_id}/{preset_id}
- Sonarr: http://your-server:5000/webhook/sonarr/{template_id}/{preset_id}?include_seasons=true
- Tautulli: http://your-server:5000/webhook/tautulli?template_id=...&preset_id=...&event_types=watched,added
"""

from fastapi import APIRouter, HTTPException, Query, Body, BackgroundTasks, Depends, Request
from typing import Dict, Any, Optional, List, Callable
import hmac
import xml.etree.ElementTree as ET
import time
import threading

from ..config import logger, redact_secrets, settings, plex_headers, plex_session, load_presets, load_render_cache, plex_remove_label, plex_add_label, get_label_to_add
from ..schemas import MovieBatchRequest, TVShowBatchRequest, Movie
from .. import database as db
from .. import retry_queue, send_outcome
from .. import cache
from ..media_server import get_client
from .notifications import send_discord_notification, send_apprise_notification
from .webhook_helpers import (  # noqa: F401  (moved out of webhooks.py; re-exported so old imports keep working)
    _normalize_template_id,
    clean_ids,
    is_library_id,
    webhook_auto_send,
    _webhook_cooldowns,
    _webhook_cooldown_lock,
    WEBHOOK_COOLDOWN_SECONDS,
    _check_webhook_cooldown,
    _cooldown_scope,
    _check_scoped_cooldown,
    release_scoped_cooldown,
    _held_by_other_library,
    _other_library_groups,
    defer_older,
    note_quiet_miss,
    run_tracked,
    scoped_started,
    _library_in_no_group,
    _update_movie_cache,
    _update_tv_cache,
    _fetch_item_labels,
    _get_item_labels,
    _webhook_poster_mode,
    _handle_poster_mode,
    _get_default_remove_labels,
)
from .webhook_lookup import (  # noqa: F401  (moved out of webhooks.py; re-exported so old imports keep working)
    find_plex_movie_by_tmdb_id,
    find_plex_show_by_tvdb_id,
    find_plex_item_with_retry,
    find_media_server_item_by_external_id,
    _nonplex_group_members,
    _nonplex_server_libraries,
    _resolve_webhook_target,
    _find_on_candidates,
)
from .webhook_sync import (  # noqa: F401  (moved out of webhooks.py; re-exported so old imports keep working)
    _PENDING_SYNC_DELAYS,
    _pending_syncs,
    _pending_lock,
    _pending_key,
    claim_pending_sync,
    _queue_pending_sync,
    _deliver_pending_posters,
    _notify_pending_delivery,
    _run_pending_sync,
    _sync_poster_to_other_servers,
)

router = APIRouter()

_WEBHOOK_FAILED = "Simposter couldn't handle this webhook. Its log has the details."


def check_library_id(request: Request) -> None:
    """The address's library_id becomes part of a Plex address (v2.3.0-beta.12)."""
    lib = request.query_params.get("library_id")
    if lib and not is_library_id(lib):
        raise HTTPException(status_code=400, detail="library_id isn't a library id")


def verify_webhook_secret(request: Request) -> None:
    """
    Reject webhook calls when a shared secret is configured but not supplied/matching.

    No-op when settings.WEBHOOK_SECRET is unset (the default) — preserves existing
    trusted-network deployments where no secret was ever configured. When a secret IS
    set (Settings -> New titles -> Webhook Secret, or WEBHOOK_SECRET env var), it must
    be supplied via the "X-Webhook-Secret" header or "?secret=" query param, matching
    how Radarr/Sonarr/Tautulli let you attach a custom header or query string to
    webhook URLs.
    """
    # Note the call before checking the secret: after a timed-out "Add webhook",
    # Settings says whether Radarr/Sonarr's test call got here at all.
    from .. import arr_client
    for app in arr_client.TYPES:
        if f"/webhook/{app}" in request.url.path:
            arr_client.note_incoming_call(app)
    secret = settings.WEBHOOK_SECRET
    if not secret:
        # v2.2.0: with the login on, a webhook needs the secret too; otherwise anyone
        # who can reach Simposter could still start renders and sends through it.
        from .. import auth
        if auth.is_enabled():
            logger.warning("[WEBHOOK] Refused %s: the login is on and no webhook secret is set. "
                           "Set one in Settings -> New titles and add it to the webhook.", request.url.path)
            raise HTTPException(status_code=401, detail=(
                "The login is on, so webhooks need a webhook secret. Set one in Simposter's "
                "Settings -> New titles and add it to this webhook."))
        return
    supplied = request.headers.get("X-Webhook-Secret") or request.query_params.get("secret") or ""
    # Bytes, so a non-ASCII value is a plain mismatch rather than an error (v2.2.0).
    if not hmac.compare_digest(supplied.encode("utf-8"), str(secret).encode("utf-8")):
        logger.warning("[WEBHOOK] Rejected request to %s: missing or invalid webhook secret", request.url.path)
        raise HTTPException(status_code=401, detail="Invalid or missing webhook secret")


# Template migration, the duplicate cooldown, cache updates, label checks and
# poster modes live in webhook_helpers.py; finding items by external id lives in
# webhook_lookup.py; syncing to the other servers lives in webhook_sync.py.


def process_radarr_webhook_with_retry(
    tmdb_id: int,
    title: str,
    year: Optional[int],
    template_id: str,
    preset_id: str,
    auto_send: bool,
    auto_labels: List[str],
    library_id: Optional[str] = None,
    fallback_candidates: Optional[List[tuple]] = None,
    reason: Optional[str] = None,
    quiet_miss: bool = False,
    deferred_key: str = "",
    cooldown: Optional[tuple] = None,
    imdb_id: Optional[str] = None,
    series_tmdb_id: Optional[int] = None,
):
    """
    Background task for Radarr webhooks that waits for Plex import, then generates poster.

    `library_id` (from the webhook URL's own optional query param -- see radarr_webhook())
    scopes find_plex_item_with_retry()'s search to one specific Plex library instead of
    searching every movie library and using whichever has a match first, which is
    ambiguous whenever the same title exists in more than one library.
    """
    from .. import notify_reason
    notify_reason.set_reason(reason)
    logger.info(f"[RADARR_WEBHOOK] Starting delayed processing for: {title} ({year}) - TMDb ID: {tmdb_id}")

    # Find movie with retry logic - returns (rating_key, library_id) tuple
    result = find_plex_item_with_retry(
        find_func=find_plex_movie_by_tmdb_id,
        external_id=tmdb_id,
        item_type="movie",
        library_id=library_id,
        initial_delay=30,
        max_retries=5,
        retry_delay=15
    )

    if not result:
        if fallback_candidates:
            # Group webhook: Plex doesn't have it, but the group's Jellyfin/Emby
            # libraries might (a title can exist on only one server).
            logger.info(f"[RADARR_WEBHOOK] {title} not on Plex -- trying the group's other libraries")
            process_media_server_webhook_with_retry(
                server_id=None, media_type="movie", tmdb_id=tmdb_id, tvdb_id=None, title=title, year=year,
                template_id=template_id, preset_id=preset_id, auto_send=auto_send, library_id=None,
                candidates=fallback_candidates, initial_delay=0, quiet_miss=quiet_miss, deferred_key=deferred_key,
                imdb_id=imdb_id, cooldown=cooldown,
            )
            return
        release_scoped_cooldown(cooldown)
        if quiet_miss:
            logger.info(f"[RADARR_WEBHOOK] {title} (TMDb ID: {tmdb_id}) isn't in this webhook's library; "
                        "if it's in another library, that library's webhook makes its poster")
            note_quiet_miss(deferred_key)
            return
        logger.error(f"[RADARR_WEBHOOK] Could not find movie in Plex after retries: {title} (TMDb ID: {tmdb_id})")
        return

    rating_key, library_id = result

    # The rule's preset, else the URL's (when it still exists), else the library's (v1.9.139).
    from .. import design_preset
    template_id, preset_id = design_preset.resolve("plex-1", rating_key, library_id, False, template_id, preset_id,
                                                   tmdb_id=tmdb_id, log_tag="[RADARR_WEBHOOK]")
    _mode = _webhook_poster_mode("plex-1", rating_key, library_id, False, tmdb_id=tmdb_id)
    if _handle_poster_mode(_mode, "plex-1", rating_key, library_id, False, template_id, preset_id, auto_send,
                           tmdb_id=tmdb_id, title=title, year=year):
        return

    # Now process the poster generation
    process_webhook_poster_generation(
        rating_key=rating_key,
        template_id=template_id,
        preset_id=preset_id,
        auto_send=auto_send,
        auto_labels=auto_labels,
        library_id=library_id,
        is_tv=False,
        mode_checked=True, preset_resolved=True,
    )


# A show the media server added this recently, with no series poster from
# Simposter yet, still counts as new even if a scan cached it first.
NEW_SHOW_WINDOW_SECONDS = 24 * 3600


def _is_new_show(server_id: str, rating_key: str, library_id: Optional[str], log_tag: str) -> bool:
    """Should a TV webhook also make the series poster?

    Yes when the show isn't in the cache yet, and also when a scan cached it
    first (both can run at the same moment) but the server added it in the
    last 24 hours and Simposter has never sent it a poster. Series posters
    are recorded in History under the show's own key; seasons use their own."""
    try:
        cached = db.get_cached_tv_show(rating_key)
        if not cached or (library_id and str(cached.get("library_id") or library_id) != str(library_id)):
            logger.info("%s Detected NEW show -- will generate series poster + season posters", log_tag)
            return True
        added = cached.get("addedAt")
        if added and time.time() - int(added) < NEW_SHOW_WINDOW_SECONDS and not db.poster_already_sent(server_id, rating_key):
            logger.info("%s Show was added in the last 24h and has no series poster yet -- treating it as new", log_tag)
            return True
    except Exception as e:
        logger.warning("%s Could not check cache for new show detection: %s", log_tag, e)
    return False


def process_sonarr_webhook_with_retry(
    tvdb_id: int,
    title: str,
    year: Optional[int],
    template_id: str,
    preset_id: str,
    auto_send: bool,
    auto_labels: List[str],
    include_seasons: bool,
    affected_seasons: Optional[List[int]] = None,
    library_id: Optional[str] = None,
    fallback_candidates: Optional[List[tuple]] = None,
    reason: Optional[str] = None,
    quiet_miss: bool = False,
    deferred_key: str = "",
    cooldown: Optional[tuple] = None,
    imdb_id: Optional[str] = None,
    series_tmdb_id: Optional[int] = None,
):
    """
    Background task for Sonarr webhooks that waits for Plex import, then generates poster.

    `library_id` (from the webhook URL's own optional query param -- see sonarr_webhook())
    scopes find_plex_item_with_retry()'s search to one specific Plex library instead of
    searching every TV library and using whichever has a match first, which is ambiguous
    whenever the same show exists in more than one library.
    """
    from .. import notify_reason
    notify_reason.set_reason(reason)
    logger.info(f"[SONARR_WEBHOOK] Starting delayed processing for: {title} ({year}) - TVDb ID: {tvdb_id}, affected_seasons: {affected_seasons}")

    # Find TV show with retry logic - returns (rating_key, library_id) tuple
    result = find_plex_item_with_retry(
        find_func=find_plex_show_by_tvdb_id,
        external_id=tvdb_id,
        item_type="TV show",
        library_id=library_id,
        initial_delay=30,
        max_retries=5,
        retry_delay=15
    )

    if not result:
        if fallback_candidates:
            logger.info(f"[SONARR_WEBHOOK] {title} not on Plex -- trying the group's other libraries")
            process_media_server_webhook_with_retry(
                server_id=None, media_type="tv", tmdb_id=series_tmdb_id, tvdb_id=tvdb_id, title=title, year=year,
                template_id=template_id, preset_id=preset_id, auto_send=auto_send, library_id=None,
                include_seasons=include_seasons, affected_seasons=affected_seasons,
                candidates=fallback_candidates, initial_delay=0, quiet_miss=quiet_miss, deferred_key=deferred_key,
                imdb_id=imdb_id, cooldown=cooldown,
            )
            return
        release_scoped_cooldown(cooldown)
        if quiet_miss:
            logger.info(f"[SONARR_WEBHOOK] {title} (TVDb ID: {tvdb_id}) isn't in this webhook's library; "
                        "if it's in another library, that library's webhook makes its poster")
            note_quiet_miss(deferred_key)
            return
        logger.error(f"[SONARR_WEBHOOK] Could not find TV show in Plex after retries: {title} (TVDb ID: {tvdb_id})")
        return

    rating_key, library_id = result

    # The rule's preset, else the URL's (when it still exists), else the library's (v1.9.139).
    from .. import design_preset
    template_id, preset_id = design_preset.resolve("plex-1", rating_key, library_id, True, template_id, preset_id,
                                                   tvdb_id=tvdb_id, log_tag="[SONARR_WEBHOOK]")
    _mode = _webhook_poster_mode("plex-1", rating_key, library_id, True, tvdb_id=tvdb_id)
    from .. import piece_plan
    # Season posters get overlays only when the library's season choice is "same
    # as the show"; drawn-by-design seasons are drawn apart (as auto_generate does).
    _ov_seasons = include_seasons and _mode == "overlay_only" and \
        piece_plan.overlay_seasons("plex-1", rating_key, library_id, tvdb_id=tvdb_id)
    if _handle_poster_mode(_mode, "plex-1", rating_key, library_id, True, template_id, preset_id, auto_send,
                           include_seasons=_ov_seasons, affected_seasons=affected_seasons, tvdb_id=tvdb_id,
                           title=title, year=year):
        piece_plan.draw_seasons_for_server_poster(_mode, "plex-1", rating_key, library_id, auto_send, "webhook",
                                                  tvdb_id=tvdb_id)
        return

    # Check if this is a NEW show - if so, generate series poster too
    is_new_show = _is_new_show("plex-1", rating_key, library_id, "[SONARR_WEBHOOK]")

    # If it's a new show and include_seasons is True, generate series poster first
    if is_new_show and include_seasons:
        logger.info(f"[SONARR_WEBHOOK] Generating series poster for NEW show: {title}")
        process_webhook_poster_generation(
            rating_key=rating_key,
            template_id=template_id,
            preset_id=preset_id,
            auto_send=auto_send,
            auto_labels=auto_labels,
            library_id=library_id,
            is_tv=True,
            include_seasons=False,  # Series poster only
            affected_seasons=None,
            mode_checked=True, preset_resolved=True,
        )

    # Now process the poster generation (season posters if include_seasons=True)
    process_webhook_poster_generation(
        rating_key=rating_key,
        template_id=template_id,
        preset_id=preset_id,
        auto_send=auto_send,
        auto_labels=auto_labels,
        library_id=library_id,
        is_tv=True,
        include_seasons=include_seasons,
        affected_seasons=affected_seasons,
        mode_checked=True, preset_resolved=True,
    )


# Seconds before each retry of a Jellyfin/Emby lookup (about 10 minutes in all).
MEDIA_SERVER_RETRY_DELAYS = [15, 15, 30, 30, 60, 60, 120, 120, 150]


def process_media_server_webhook_with_retry(
    server_id: Optional[str],
    media_type: str,  # "movie" | "tv"
    tmdb_id: Optional[int],
    tvdb_id: Optional[int],
    title: str,
    year: Optional[int],
    template_id: str,
    preset_id: str,
    auto_send: bool,
    library_id: Optional[str],
    include_seasons: bool = False,
    affected_seasons: Optional[List[int]] = None,
    candidates: Optional[List[tuple]] = None,
    initial_delay: int = 30,
    reason: Optional[str] = None,
    quiet_miss: bool = False,
    deferred_key: str = "",
    imdb_id: Optional[str] = None,
    cooldown: Optional[tuple] = None,
):
    """Phase 8b -- non-Plex counterpart to process_radarr_webhook_with_retry()/
    process_sonarr_webhook_with_retry() above, for a webhook URL that
    specified a non-Plex `server_id` (see radarr_webhook()/sonarr_webhook()'s
    own `server_id` query param). Resolves the item on that SPECIFIC server
    (`library_id` is REQUIRED, not optional -- see
    find_media_server_item_by_external_id()'s own docstring for why there's
    no whole-server-search equivalent to fall back to), pre-seeds a real
    cache row for it, then hands off to the exact same
    process_webhook_poster_generation() the Plex wrappers already use, just
    with `server_id` passed through so it routes the render through
    sync_render_to_linked_servers() (Quirk #106/#110/#132) instead of a
    direct Plex POST.

    Deliberately ONE function covering both media types (matching
    process_webhook_poster_generation()'s own `is_tv`-branching shape),
    not two near-duplicate functions the way the two Plex wrappers are
    split -- the one genuinely different TV-only step (new-show detection,
    a second series-poster-first call, mirroring
    process_sonarr_webhook_with_retry()'s own logic exactly) is the only
    real branch below; everything else is identical for movie/TV.

    No label-based ignore check here: poster modes (leave alone / overlay only,
    from Plex label rules) replace the old ignore labels."""
    from .. import notify_reason
    notify_reason.set_reason(reason)
    logger.info("[MEDIA_SERVER_WEBHOOK:%s] Starting delayed processing for: %s (%s) -- tmdb=%s tvdb=%s library=%s",
                server_id, title, year, tmdb_id, tvdb_id, library_id)

    # `candidates` (see _resolve_webhook_target()): the URL named no server
    # and Plex isn't configured, so search every Jellyfin/Emby library in the
    # user's Library Groups, in order, and use whichever has the item.
    found_server = {"id": server_id}

    def _find_func(_external_id_unused, lib_id):
        # find_plex_item_with_retry() calls find_func(external_id, library_id)
        # -- tmdb_id/tvdb_id are already bound via closure above, so the first
        # positional arg here is intentionally unused.
        # v2.1.23: also by IMDb id, then name and year (Jellyfin/Emby).
        hints = {"imdb_id": imdb_id, "title": title, "year": year}
        if candidates:
            hit = _find_on_candidates(candidates, tmdb_id, tvdb_id, media_type, **hints)
            if hit:
                found_server["id"] = hit[2]
                return (hit[0], hit[1])
            return None
        return find_media_server_item_by_external_id(server_id, tmdb_id, tvdb_id, media_type, lib_id, **hints)

    # v2.1.23: a growing wait over about 10 minutes (it was 5 tries 15 s apart).
    # A new show is often still being added and identified when Sonarr's
    # first import event comes, and gave up after 75 s.
    result = find_plex_item_with_retry(
        find_func=_find_func,
        external_id=(tvdb_id if media_type == "tv" else tmdb_id),
        item_type=f"{media_type} (server={server_id or 'group libraries'})",
        library_id=library_id,
        initial_delay=initial_delay,
        delays=MEDIA_SERVER_RETRY_DELAYS,
    )

    if not result:
        release_scoped_cooldown(cooldown)
        if quiet_miss:
            logger.info("[MEDIA_SERVER_WEBHOOK:%s] %s isn't in this webhook's library (tmdb=%s tvdb=%s); "
                        "if it's in another library, that library's webhook makes its poster",
                        server_id, title, tmdb_id, tvdb_id)
            note_quiet_miss(deferred_key)
            return
        ids = ", ".join(f"{k} {v}" for k, v in (("TVDB", tvdb_id), ("TMDb", tmdb_id), ("IMDb", imdb_id)) if v)
        logger.error("[MEDIA_SERVER_WEBHOOK:%s] Gave up on %s %s (%s) after about %d minutes: no library has it by %s "
                     "or by its name and year. Its next Sonarr/Radarr event tries again; a library scan or Batch Edit "
                     "also makes its poster.", server_id or "group libraries", media_type, title, year,
                     round((initial_delay + sum(MEDIA_SERVER_RETRY_DELAYS)) / 60), ids or "any id")
        return

    item_id, library_id = result
    server_id = found_server["id"]

    # New-show detection must happen BEFORE the cache pre-seed below, or
    # every show would look "already cached" the instant it's seeded.
    is_new_show = media_type == "tv" and _is_new_show(server_id, item_id, library_id, f"[MEDIA_SERVER_WEBHOOK:{server_id}]")

    # Pre-seed a real cache row -- title/year/tmdb_id/tvdb_id are already
    # known from the webhook payload, so no extra metadata fetch is needed.
    # This is what lets _process_single_movie()/_process_single_tv_show()'s
    # own db.get_server_id_for_rating_key() check (Quirk #106) correctly
    # recognize this item as belonging to `server_id` instead of silently
    # defaulting to 'plex-1' for a rating_key it's never seen before. Uses
    # the genuinely single-item-safe writers (Quirk #132's new upsert_media_
    # server_*_single()) -- NEVER the bulk upsert_media_server_movies()/
    # _tv_shows(), which would treat every OTHER already-cached item in this
    # (server_id, library_id) pair as orphaned and delete it.
    try:
        seed = {"rating_key": item_id, "title": title, "year": year, "tmdb_id": tmdb_id, "tvdb_id": tvdb_id}
        if media_type == "tv":
            # v2.1.13: a new show with only a TVDB id gets its TMDb id from TMDb.
            from ..tvdb_match import fill_tmdb_from_tvdb
            if fill_tmdb_from_tvdb([seed], f"[MEDIA_SERVER_WEBHOOK:{server_id}]"):
                tmdb_id = seed["tmdb_id"]
            db.upsert_media_server_tv_show_single(server_id, library_id, seed)
        else:
            db.upsert_media_server_movie_single(server_id, library_id, seed)
    except Exception as e:
        logger.warning("[MEDIA_SERVER_WEBHOOK:%s] Failed to pre-seed cache for %s [%s]: %s -- continuing anyway", server_id, item_id, title, e)

    # The rule's preset, else the URL's (when it still exists), else the library's (v1.9.139).
    from .. import design_preset
    template_id, preset_id = design_preset.resolve(server_id, item_id, library_id, media_type == "tv", template_id, preset_id,
                                                   tmdb_id=tmdb_id, tvdb_id=tvdb_id, log_tag="[MEDIA_SERVER_WEBHOOK]")
    _mode = _webhook_poster_mode(server_id, item_id, library_id, media_type == "tv", tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    from .. import piece_plan
    # Same season handling as the Sonarr path above.
    _ov_seasons = include_seasons and media_type == "tv" and _mode == "overlay_only" and \
        piece_plan.overlay_seasons(server_id, item_id, library_id, tmdb_id=tmdb_id, tvdb_id=tvdb_id)
    if _handle_poster_mode(_mode, server_id, item_id, library_id, media_type == "tv", template_id, preset_id, auto_send,
                           include_seasons=_ov_seasons, affected_seasons=affected_seasons,
                           tmdb_id=tmdb_id, tvdb_id=tvdb_id, title=title, year=year):
        if media_type == "tv":
            piece_plan.draw_seasons_for_server_poster(_mode, server_id, item_id, library_id, auto_send, "webhook",
                                                      tmdb_id=tmdb_id, tvdb_id=tvdb_id)
        return

    if media_type == "tv":
        if is_new_show and include_seasons:
            logger.info("[MEDIA_SERVER_WEBHOOK:%s] Generating series poster for NEW show: %s", server_id, title)
            process_webhook_poster_generation(
                rating_key=item_id,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                auto_labels=[],
                library_id=library_id,
                is_tv=True,
                include_seasons=False,  # Series poster only
                affected_seasons=None,
                server_id=server_id,
                mode_checked=True, preset_resolved=True,
            )
        process_webhook_poster_generation(
            rating_key=item_id,
            template_id=template_id,
            preset_id=preset_id,
            auto_send=auto_send,
            auto_labels=[],
            library_id=library_id,
            is_tv=True,
            include_seasons=include_seasons,
            affected_seasons=affected_seasons,
            server_id=server_id,
            mode_checked=True, preset_resolved=True,
        )
    else:
        process_webhook_poster_generation(
            rating_key=item_id,
            template_id=template_id,
            preset_id=preset_id,
            auto_send=auto_send,
            auto_labels=[],
            library_id=library_id,
            is_tv=False,
            server_id=server_id,
            mode_checked=True, preset_resolved=True,
        )


def _notify_reason(sub_results: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """The notification's "Why" line (v1.9.81): what the webhook said, plus the
    TV posters this run made."""
    from .. import notify_reason
    why = notify_reason.get_reason()
    made = notify_reason.posters_made(sub_results) if sub_results else None
    if made:
        why = f"{why}. Made: {made}" if why else f"Made: {made}"
    return why


def process_webhook_poster_generation(
    rating_key: str,
    template_id: str,
    preset_id: str,
    auto_send: bool,
    auto_labels: List[str],
    library_id: Optional[str],
    is_tv: bool = False,
    include_seasons: bool = False,
    affected_seasons: Optional[List[int]] = None,
    server_id: str = "plex-1",
    source: str = "webhook",
    mode_checked: bool = False,
    reason: Optional[str] = None,
    preset_resolved: bool = False,
):
    """The poster (unless the library's "Send the poster" is off), then the
    library's backdrop / thumb art (v1.9.80, backend/auto_extras.py). Extras
    are sent only for a new title: not when only some seasons changed, and not
    when sending is off."""
    from .. import notify_reason
    _token = notify_reason.set_reason(reason or (None if notify_reason.get_reason() else
                                                 "New in your library (found by a scan)" if source == "auto_generate" else None))
    try:
        _poster_then_extras(rating_key, template_id, preset_id, auto_send, auto_labels, library_id, is_tv,
                            include_seasons, affected_seasons, server_id, source, mode_checked, preset_resolved)
    finally:
        notify_reason.reset(_token)


def _poster_then_extras(rating_key, template_id, preset_id, auto_send, auto_labels, library_id, is_tv,
                        include_seasons, affected_seasons, server_id, source, mode_checked, preset_resolved=False):
    from .. import auto_extras, design_preset
    if not preset_resolved:
        # v1.9.89: a "Simposter design" rule's preset, else the library's design
        # preset, else the one the caller passed (design_preset.py).
        template_id, preset_id = design_preset.resolve(server_id, rating_key, library_id, is_tv,
                                                       template_id, preset_id, log_tag=f"[{str(source).upper()}]")
    if not preset_id:
        logger.warning("[WEBHOOK] %s: no poster made, its library has no design. Pick one in "
                       "Settings, Library groups", db.get_title_for_rating_key(rating_key)[0] or rating_key)
        return
    new_title = not affected_seasons
    try:
        poster = auto_extras.poster_on(server_id, library_id, is_tv)
    except Exception:
        poster = True
    if poster:
        _process_webhook_poster_generation(
            rating_key, template_id, preset_id, auto_send, auto_labels, library_id, is_tv=is_tv,
            include_seasons=include_seasons, affected_seasons=affected_seasons, server_id=server_id,
            source=source, mode_checked=mode_checked,
        )
    else:
        logger.info("[WEBHOOK] %s: this library's poster sending is off; poster skipped", rating_key)
    if auto_send and new_title:
        auto_extras.send_after(server_id, rating_key, library_id, is_tv, template_id, preset_id, source=source)


def _process_webhook_poster_generation(
    rating_key: str,
    template_id: str,
    preset_id: str,
    auto_send: bool,
    auto_labels: List[str],
    library_id: Optional[str],
    is_tv: bool = False,
    include_seasons: bool = False,
    affected_seasons: Optional[List[int]] = None,
    server_id: str = "plex-1",
    source: str = "webhook",
    mode_checked: bool = False,
    include_series: bool = True,
    seasons_done: bool = False,
):
    """
    Background task to generate and send poster to Plex (or, since Phase 8b,
    to a specific Jellyfin/Emby server instead -- see `server_id`).
    Also reused by auto_generate.process_new_media_server_content() for
    scan-discovered Jellyfin/Emby items, which passes source="auto_generate"
    so History/notifications label them correctly.
    This runs asynchronously after the webhook returns a response.

    Args:
        affected_seasons: For TV shows, only process these specific seasons.
                         If None or empty, process all seasons (for new series).
        server_id: Which configured server `rating_key` actually lives on and
                   should be rendered/sent to. Defaults to "plex-1" -- every
                   call site before Phase 8b implicitly assumed this, so the
                   default reproduces that exact behavior byte-for-byte.
                   `rating_key` for a non-"plex-1" server is NOT a Plex
                   rating_key -- it's whatever find_media_server_item_by_
                   external_id() resolved it to on that server. Several
                   Plex-only steps below (the cache-resend fast path, direct
                   Plex label add/remove) are skipped entirely for a non-Plex
                   server_id -- there is no equivalent "resend" fast path for
                   Jellyfin/Emby yet (Quirk #59: no label mechanism to key a
                   resend-skip off of), and _process_single_movie()/
                   _process_single_tv_show()'s own is_plex_item gating
                   (Quirk #106) already correctly routes a non-Plex item
                   through sync_render_to_linked_servers() instead of a
                   direct Plex POST.
    """
    _wh_start = time.time()
    # Best-effort display title for log readability — a cheap local DB cache lookup,
    # never a network call. Upgraded to the real title below once the batch functions
    # return one, but this covers every log line before that point too.
    title_hint = rating_key
    try:
        _cached_title, _ = db.get_title_for_rating_key(rating_key)
        if _cached_title:
            title_hint = _cached_title
    except Exception:
        pass
    # Season posters apart from the show poster (v1.9.104, piece_plan.py):
    # "server" keeps the server's, "design" draws them with their own preset.
    season_pick = None
    if is_tv and include_seasons and not seasons_done:
        try:
            from .. import piece_plan
            season_pick = piece_plan.season(server_id, rating_key, library_id, True)
        except Exception as e:
            logger.debug("[WEBHOOK] Season choice failed for %s: %s", rating_key, e)
        if season_pick and season_pick["source"] == "server":
            if affected_seasons:
                logger.info("[WEBHOOK] %s: this library keeps the server's season posters; nothing sent for "
                            "season(s) %s", title_hint, affected_seasons)
                return
            include_seasons = False
    design_seasons = bool(season_pick and season_pick["source"] == "design")

    def _seasons_only() -> None:
        logger.info("[WEBHOOK] %s: season posters drawn with %s:%s (the library's season choice)",
                    title_hint, season_pick["template_id"], season_pick["preset_id"])
        _process_webhook_poster_generation(
            rating_key, season_pick["template_id"], season_pick["preset_id"], auto_send, auto_labels,
            library_id, is_tv=True, include_seasons=True, affected_seasons=affected_seasons,
            server_id=server_id, source=source, mode_checked=True, include_series=False, seasons_done=True)

    # Poster mode (leave alone / overlay only) before anything else, the resend
    # fast path included. Callers that already checked pass mode_checked=True.
    if not mode_checked:
        try:
            _mode = _webhook_poster_mode(server_id, rating_key, library_id, is_tv)
            if _handle_poster_mode(_mode, server_id, rating_key, library_id, is_tv, template_id, preset_id,
                                   auto_send, source=source, include_seasons=include_seasons and not design_seasons,
                                   affected_seasons=affected_seasons,
                                   other_copies=source != "auto_generate",
                                   title=title_hint if title_hint != rating_key else None):
                if design_seasons and auto_send and _mode in ("leave_alone", "overlay_only"):
                    from .. import piece_plan
                    if piece_plan.seasons_drawn_for_server_poster(server_id, rating_key, library_id):
                        _seasons_only()
                return
        except Exception as mode_err:
            logger.warning("[WEBHOOK] Poster mode check failed for %s [%s]: %s", rating_key, title_hint, mode_err)
    if design_seasons and (season_pick["template_id"], season_pick["preset_id"]) != (template_id or "uniformlogo", preset_id):
        _seasons_only()
        if affected_seasons:
            return
        include_seasons = False
    if include_series and source != "manual":
        from .. import kept
        if kept.for_item(server_id, rating_key, library_id, is_tv):
            # "Keep mine" (v2.3.0-beta.23): the seasons go on, the poster stays.
            logger.info("[WEBHOOK] %s: you kept the poster you sent, so its design isn't drawn over it", title_hint)
            if not (is_tv and include_seasons):
                return
            include_series = False
    try:
        # ------------------------------------------------------------------
        # Resend cached poster if the setting is "resend" and a cached
        # render exists for this item (i.e. it was previously sent by Simposter).
        # Plex-only -- it POSTs directly to Plex's own .../posters endpoint and
        # does Plex label add/remove, neither of which has a non-Plex
        # equivalent built yet. A non-Plex server_id falls straight through
        # to full generation below, same as if this setting were off.
        # ------------------------------------------------------------------
        if auto_send and server_id == "plex-1" and include_series:
            try:
                _ui = db.get_ui_settings()
                if _ui.get("automation", {}).get("existingContentMode") == "resend":
                    from ..resend_policy import resend_check, saved_out_of_reach
                    cached = load_render_cache(rating_key)
                    _away = "" if cached else saved_out_of_reach(rating_key, template_id, preset_id)
                    if _away:
                        logger.warning("[WEBHOOK] Nothing sent for %s [%s]: %s", title_hint, rating_key, _away)
                        send_outcome.add("plex-1", False, _away)
                        return
                    if cached:
                        _ok, _why = resend_check(rating_key, template_id, preset_id)
                        if not _ok:
                            logger.info("[WEBHOOK] Not resending the saved poster for %s [%s]: %s; rendering fresh",
                                        title_hint, rating_key, _why)
                            cached = None
                    if cached:
                        plex_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}/posters"
                        plex_session.post(
                            plex_url,
                            headers={**plex_headers(), "Content-Type": "image/jpeg"},
                            data=cached,
                            timeout=20,
                        ).raise_for_status()
                        _title, _year = db.get_title_for_rating_key(rating_key)
                        # The same poster to the library group's other servers
                        # (Jellyfin/Emby): resend used to stop at Plex.
                        _report: Dict[str, List[str]] = {}
                        try:
                            _tmdb, _tvdb = db.get_ids_for_rating_key(str(rating_key))
                            _sync_poster_to_other_servers(
                                _tmdb, "tv-show" if is_tv else "movie", title_hint, library_id=library_id,
                                tvdb_id=_tvdb, template_id=template_id, preset_id=preset_id, year=_year,
                                image_bytes=cached, report=_report, source_rating_key=str(rating_key),
                            )
                        except Exception as sync_err:
                            logger.debug("[WEBHOOK] Resend to linked servers failed for %s [%s]: %s", rating_key, title_hint, sync_err)
                        send_outcome.add("plex-1", True)
                        _where = ["Plex"] + _report.get("sent", [])
                        _note = f"; not yet imported on {', '.join(_report['pending'])} (sends after its next scan)" if _report.get("pending") else ""
                        logger.info("[WEBHOOK] Resent cached poster for %s [%s] to %s (existingContentMode=resend) in %.1fs%s",
                                    title_hint, rating_key, ", ".join(_where), time.time() - _wh_start, _note)
                        try:
                            db.record_poster_history(
                                rating_key=rating_key,
                                library_id=str(library_id or ""),
                                title=_title,
                                year=_year,
                                template_id=template_id,
                                preset_id=preset_id,
                                action="resent_to_plex",
                                source=source,
                                poster_data=cached,
                            )
                        except Exception:
                            pass
                        # Remove configured labels after resend (same as full pipeline)
                        try:
                            resend_labels = list(auto_labels)
                            if library_id:
                                lib_default_labels = _get_default_remove_labels(str(library_id))
                                if lib_default_labels:
                                    resend_labels = list({*resend_labels, *lib_default_labels})
                            if resend_labels:
                                logger.info("[WEBHOOK] Removing labels %s from %s [%s] (resend)", resend_labels, rating_key, title_hint)
                                removed = []
                                for lbl in resend_labels:
                                    plex_remove_label(rating_key, lbl)
                                    logger.info("[WEBHOOK] Removed label '%s' from %s [%s]", lbl, rating_key, title_hint)
                                    removed.append(lbl.lower())
                                if removed:
                                    current = db.get_movie_labels(rating_key)
                                    updated = [l for l in current if l.lower() not in removed]
                                    db.update_movie_labels(rating_key, updated)
                        except Exception as lbl_err:
                            logger.warning("[WEBHOOK] Label removal after resend failed for %s [%s]: %s", rating_key, title_hint, lbl_err)
                        # Add tracking label if configured (opposite direction from the
                        # removal above — see get_label_to_add()'s docstring)
                        try:
                            label_to_add = get_label_to_add()
                            if label_to_add:
                                plex_add_label(rating_key, label_to_add, content_type="1")
                                logger.info("[WEBHOOK] Added label '%s' to %s [%s] (resend)", label_to_add, rating_key, title_hint)
                                current = db.get_movie_labels(rating_key)
                                if label_to_add.lower() not in [l.lower() for l in current]:
                                    db.update_movie_labels(rating_key, current + [label_to_add])
                        except Exception as lbl_err:
                            logger.warning("[WEBHOOK] Label add after resend failed for %s [%s]: %s", rating_key, title_hint, lbl_err)
                        return
            except Exception as resend_err:
                logger.warning("[WEBHOOK] Cache resend check failed for %s [%s]: %s — falling through to generation", rating_key, title_hint, resend_err)

        from .batch import _process_single_movie, _process_single_tv_show

        # Load preset options
        presets_data = load_presets()
        template_presets = presets_data.get(template_id, {}).get("presets", [])
        preset = next((p for p in template_presets if p.get("id") == preset_id), None)

        if not preset:
            logger.error(f"[WEBHOOK] Design '{preset_id}' not found for template '{template_id}'")
            return

        # Merge global auto_labels with per-library default labels to remove
        if library_id:
            lib_default_labels = _get_default_remove_labels(library_id)
            if lib_default_labels:
                auto_labels = list({*auto_labels, *lib_default_labels})
                logger.debug("[WEBHOOK] Labels to remove for library %s: %s", library_id, auto_labels)

        # Read sendLogosToPlex global setting
        send_logos = False
        try:
            from .. import database as _db
            _ui = _db.get_ui_settings()
            send_logos = bool(_ui.get("plex", {}).get("sendLogosToPlex", False))
        except Exception:
            pass

        options = preset.get("options", {})

        # Non-Plex (Jellyfin/Emby) target: never a direct Plex send -- route
        # through _process_single_movie()/_process_single_tv_show()'s existing
        # is_plex_item-gated sync_render_to_linked_servers() path instead
        # (Quirk #106/#110), the same mechanism the non-Plex half of Batch
        # Edit's own "send to" picker already uses (Quirk #96). source_server_id
        # (Quirk #132) is what lets that sync correctly resolve this item's own
        # Library Group when `library_id` is itself a non-Plex-anchored library.
        is_plex_target = server_id == "plex-1"

        # For a non-Plex origin, deliver to the origin server AND every other
        # member of its Library Group (Plex included) in one go, via the
        # batch pipeline's sync_render_to_linked_servers() -- which already
        # resolves the group from any origin server (Quirk #132) and each
        # member's own copy of the item by tmdb/tvdb id (members that don't
        # have the item are skipped). Previously only the origin server got
        # the poster, so a 3+-server group's other members were never
        # updated by a Jellyfin/Emby-origin webhook or auto-generate. The
        # Plex-origin path keeps using _sync_poster_to_other_servers() below.
        nonplex_targets: List[str] = []
        if auto_send and not is_plex_target:
            nonplex_targets = [server_id]
            if library_id:
                try:
                    from ..config import get_library_group_members
                    for member_sid, _member_lib in get_library_group_members(server_id, str(library_id), "tv" if is_tv else "movie") or []:
                        if member_sid and member_sid not in nonplex_targets:
                            nonplex_targets.append(member_sid)
                except Exception as grp_err:
                    logger.debug("[WEBHOOK] Couldn't resolve library group for %s/%s: %s", server_id, library_id, grp_err)

        if is_tv:
            # Create TV show batch request
            request = TVShowBatchRequest(
                rating_keys=[rating_key],
                template_id=template_id,
                preset_id=preset_id,
                options=options,
                send_to_plex=auto_send and is_plex_target,
                save_locally=False,
                labels=auto_labels if is_plex_target else [],
                library_id=library_id,
                source_server_id=server_id,
                targets=nonplex_targets,
                include_seasons=include_seasons,
                include_series=include_series,
                fallbackPosterAction=options.get("fallbackPosterAction"),
                fallbackPosterTemplate=options.get("fallbackPosterTemplate"),
                fallbackPosterPreset=options.get("fallbackPosterPreset"),
                send_logos_to_plex=send_logos,
            )

            # Get base settings from preset
            base_options = dict(options)
            base_poster_filter = base_options.get("poster_filter", "all")
            base_logo_preference = base_options.get("logo_preference") or base_options.get("logo_mode", "white")
            base_logo_mode = base_options.get("logo_mode", "white")
            white_logo_fallback = base_options.get("fallbackLogoAction", "use_next")
            language_pref = base_options.get("language_preference", "en")

            # Extract season_options from preset if available (matching batch.py behavior)
            season_opts = preset.get("season_options", {})
            if season_opts:
                season_options = {**season_opts}
                season_poster_filter = season_options.get("poster_filter", base_poster_filter)
                logger.debug("[WEBHOOK] Extracted season_options with poster_filter='%s'", season_poster_filter)
            else:
                season_options = dict(base_options)
                season_poster_filter = base_poster_filter

            # Process the TV show
            result = _process_single_tv_show(
                idx=0,
                rating_key=rating_key,
                req=request,
                base_options=base_options,
                base_poster_filter=base_poster_filter,
                base_logo_preference=base_logo_preference,
                base_logo_mode=base_logo_mode,
                white_logo_fallback=white_logo_fallback,
                language_pref=language_pref,
                presets_data=presets_data,
                season_poster_filter=season_poster_filter,
                season_options=season_options,
                source=source,
                affected_seasons=affected_seasons
            )

            # Check result status - batch functions return "ok" on success
            result_status = result.get("status")
            send_outcome.add_result(server_id, result)
            if result_status == "ok":
                show_title = result.get("show_title") or title_hint
                logger.info("[WEBHOOK] Successfully processed TV show %s [%s] in %.1fs", rating_key, show_title, time.time() - _wh_start)
                # Enqueue for retry if ideal template conditions weren't met
                try:
                    _ui = db.get_ui_settings() or {}
                    if _ui.get("automation", {}).get("retryUntilTemplateMet", False):
                        retry_queue.apply_result(
                            result, media_type="tv", rating_key=rating_key, library_id=library_id,
                            template_id=template_id, preset_id=preset_id, title=show_title,
                            log_tag="[WEBHOOK]")
                except Exception as q_err:
                    logger.debug("[WEBHOOK] TV retry queue update failed for %s [%s]: %s", rating_key, show_title, q_err)
                # Update cache so the show appears in library view. Plex-only --
                # it re-fetches metadata live from Plex using `rating_key` as a
                # real Plex rating_key, which a non-Plex server_id's rating_key
                # isn't. For a non-Plex target, process_media_server_webhook_
                # with_retry() already seeded a correct cache row (title/year/
                # tmdb_id/tvdb_id straight from the webhook payload) BEFORE this
                # function ever ran, so there's nothing new to refresh here.
                if is_plex_target:
                    try:
                        logger.info("[WEBHOOK] Updating TV cache for %s [%s] (library_id=%s)", rating_key, show_title, library_id)
                        _update_tv_cache(rating_key, library_id)
                    except Exception as cache_err:
                        logger.warning("[WEBHOOK] Failed to update TV cache for %s [%s]: %s", rating_key, show_title, cache_err, exc_info=True)
                # A show poster rendered without seasons is the result itself, not in a
                # list: until v2.3.0-beta.21 it reached Plex and no other server.
                sub_results = result.get("results")
                if sub_results is None:
                    sub_results = [{"season_index": None, **result, "rating_key": rating_key}]
                # Phase 6c/Quirk #100 -- sync EVERY successfully-sent sub-result
                # (the series AND any season) to any other enabled server
                # (Jellyfin/Emby) that also has this show, closing the deferred
                # half of Quirk #71 (which was Radarr/movies only). Season-level
                # sync IS possible now (Quirk #100 -- JellyfinClient genuinely
                # has season-item resolution, contrary to what every prior
                # Quirk here assumed without ever checking against a real
                # server) -- each sub-result's own `season_index` (None for the
                # series, set explicitly by batch.py's per-season result dict
                # otherwise) is passed straight through, so a season sync that
                # fails to resolve on one server is skipped for just that
                # server/season, never blocking the rest.
                # Fully additive/best-effort, see _sync_poster_to_other_servers()'s
                # own docstring for why this can never affect the Plex result above.
                # Plex-origin only for now (is_plex_target) -- _sync_poster_to_
                # other_servers() has the IDENTICAL get_library_group_members()
                # "plex-1" hardcode Quirk #132 just fixed in sync_render_to_
                # linked_servers(), never fixed here too. A non-Plex origin's
                # single resolved target already got the render directly via
                # this request's own targets=[server_id] (Quirk #132/Phase 8b)
                # -- syncing from a non-Plex origin to OTHER members of the same
                # Library Group (a 3+-server group) is real, deferred follow-up
                # work, not yet needed for the common 2-member case.
                _tv_synced_server_ids: List[str] = []
                if auto_send and is_plex_target:
                    try:
                        _sync_cached = db.get_cached_tv_shows()
                        _sync_info = next((s for s in _sync_cached if s.get("key") == rating_key or s.get("rating_key") == rating_key), None)
                        _sync_tmdb_id = _sync_info.get("tmdb_id") if _sync_info else None
                        # tvdb_id is REQUIRED for find_item_by_external_id() to ever
                        # resolve a TV item on any target server (Quirk #111) -- this
                        # call site was missed when that fix landed elsewhere, so
                        # Sonarr-webhook-triggered TV sync still silently never worked.
                        _sync_tvdb_id = _sync_info.get("tvdb_id") if _sync_info else None
                        for _r in sub_results:
                            if _r.get("status") != "ok":
                                continue
                            _synced = _sync_poster_to_other_servers(
                                _sync_tmdb_id, "tv-show", show_title, library_id=library_id,
                                season_index=_r.get("season_index"), tvdb_id=_sync_tvdb_id,
                                template_id=template_id, preset_id=preset_id,
                                year=_sync_info.get("year") if _sync_info else None,
                                season_title=_r.get("season") if _r.get("season_index") is not None else None,
                                source_rating_key=_r.get("rating_key"), source=source,
                            )
                            for _sid in _synced:
                                if _sid not in _tv_synced_server_ids:
                                    _tv_synced_server_ids.append(_sid)
                    except Exception as sync_err:
                        logger.debug("[WEBHOOK] TV cross-server sync failed for %s [%s]: %s", rating_key, show_title, sync_err)
                # Only notify if at least one poster was actually created/sent.
                # Sub-results with status != "ok" mean the season was skipped (already had a poster,
                # no poster found, etc.) — e.g. a Sonarr episode webhook for S01E03 when S01
                # already has a poster will return "ok" at the show level but all sub-results skipped.
                posters_created = [r for r in result.get("results") or [] if r.get("status") == "ok"]
                if not posters_created:
                    logger.debug("[WEBHOOK] No new posters created for TV show %s [%s] — skipping notifications", rating_key, show_title)
                else:
                    _tv_notif_kwargs = dict(
                        title=result.get("show_title", "Unknown TV Show"),
                        template_id=template_id,
                        preset_id=preset_id,
                        library_id=library_id,
                        source=source,
                        action=("sent_to_plex" if is_plex_target else "sent_to_media_server") if auto_send else "saved",
                        server_id=server_id,
                        synced_server_ids=_tv_synced_server_ids,
                        reason=_notify_reason(posters_created),
                    )
                    try:
                        tv_poster_data = next((r.get("poster_data") for r in posters_created if r.get("poster_data")), None)
                        send_discord_notification(**_tv_notif_kwargs, poster_data=tv_poster_data)
                    except Exception as notif_err:
                        logger.debug(f"[WEBHOOK] Failed to send Discord notification: {notif_err}")
                    try:
                        send_apprise_notification(**_tv_notif_kwargs, poster_data=tv_poster_data)
                    except Exception as notif_err:
                        logger.debug(f"[WEBHOOK] Failed to send Apprise notification: {notif_err}")
            elif retry_queue.nothing_to_draw(result):
                # No poster art on TMDb/Fanart yet: queue it so the retry job tries
                # again (v2.1.4; before this the title was never queued).
                _ui = db.get_ui_settings() or {}
                retry_queue.queue_no_poster(
                    result, enabled=bool(_ui.get("automation", {}).get("retryUntilTemplateMet", False)),
                    media_type="tv", rating_key=rating_key, library_id=library_id,
                    template_id=template_id, preset_id=preset_id,
                    title=result.get("show_title") or title_hint, log_tag="[WEBHOOK]")
            else:
                # Log full result for debugging
                logger.debug("[WEBHOOK] Result dict for %s [%s]: %s", rating_key, title_hint, result)
                error_msg = result.get('error') or result.get('message', 'Unknown error')
                logger.warning("[WEBHOOK] Unexpected result status for TV show %s [%s]: status=%s, error=%s", rating_key, title_hint, result_status, error_msg)

        else:
            # Create movie batch request
            request = MovieBatchRequest(
                rating_keys=[rating_key],
                template_id=template_id,
                preset_id=preset_id,
                options=options,
                send_to_plex=auto_send and is_plex_target,
                save_locally=False,
                labels=auto_labels if is_plex_target else [],
                library_id=library_id,
                source_server_id=server_id,
                targets=nonplex_targets,
                send_logos_to_plex=send_logos,
            )

            # Get base settings from preset
            base_options = dict(options)
            base_poster_filter = base_options.get("poster_filter", "all")
            base_logo_preference = base_options.get("logo_preference") or base_options.get("logo_mode", "white")
            base_logo_mode = base_options.get("logo_mode", "white")
            white_logo_fallback = base_options.get("fallbackLogoAction", "use_next")
            language_pref = base_options.get("language_preference", "en")

            # Process the movie
            result = _process_single_movie(
                idx=0,
                rating_key=rating_key,
                req=request,
                base_options=base_options,
                base_poster_filter=base_poster_filter,
                base_logo_preference=base_logo_preference,
                base_logo_mode=base_logo_mode,
                white_logo_fallback=white_logo_fallback,
                language_pref=language_pref,
                presets_data=presets_data,
                source=source
            )

            # Check result status - batch functions return "ok" on success
            result_status = result.get("status")
            send_outcome.add_result(server_id, result)
            if result_status == "ok":
                movie_title = result.get("title") or title_hint
                logger.info("[WEBHOOK] Successfully processed movie %s [%s] in %.1fs", rating_key, movie_title, time.time() - _wh_start)
                # Enqueue for retry if ideal template conditions weren't met
                try:
                    _ui = db.get_ui_settings() or {}
                    if _ui.get("automation", {}).get("retryUntilTemplateMet", False):
                        retry_queue.apply_result(
                            result, media_type="movie", rating_key=rating_key, library_id=library_id,
                            template_id=template_id, preset_id=preset_id, title=movie_title,
                            log_tag="[WEBHOOK]")
                except Exception as q_err:
                    logger.debug("[WEBHOOK] Retry queue update failed for %s [%s]: %s", rating_key, movie_title, q_err)
                # Update cache so the movie appears in library view. Plex-only --
                # see the identical comment on the TV branch's _update_tv_cache()
                # call above for why a non-Plex server_id skips this (the cache
                # row was already correctly seeded before this function ran).
                if is_plex_target:
                    try:
                        logger.info("[WEBHOOK] Updating movie cache for %s [%s] (library_id=%s)", rating_key, movie_title, library_id)
                        _update_movie_cache(rating_key, library_id)
                    except Exception as cache_err:
                        logger.warning("[WEBHOOK] Failed to update movie cache for %s [%s]: %s", rating_key, movie_title, cache_err, exc_info=True)
                # Phase 6 (Quirk #71) -- sync the just-sent poster to any other
                # enabled server (Jellyfin/Emby) that also has this title.
                # Fully additive/best-effort, see _sync_poster_to_other_servers()'s
                # own docstring for why this can never affect the Plex result above.
                # _process_single_movie()'s result dict has no tmdb_id key, so this
                # resolves it the same way the notification block just below does
                # (a fresh cache lookup, now that _update_movie_cache() above has
                # just populated it) -- a small duplicated query, not worth
                # restructuring the existing notification code to share.
                # Plex-origin only for now -- see the identical is_plex_target
                # gate/comment on the TV branch's equivalent block above.
                _movie_synced_server_ids: List[str] = []
                if auto_send and is_plex_target:
                    try:
                        _sync_cached = db.get_cached_movies()
                        _sync_info = next((m for m in _sync_cached if m.get("key") == rating_key or m.get("rating_key") == rating_key), None)
                        _movie_synced_server_ids = _sync_poster_to_other_servers(_sync_info.get("tmdb_id") if _sync_info else None, "movie", movie_title, library_id=library_id, template_id=template_id, preset_id=preset_id, year=_sync_info.get("year") if _sync_info else None, source_rating_key=str(rating_key), source=source)
                    except Exception as sync_err:
                        logger.debug("[WEBHOOK] Cross-server poster sync failed for %s [%s]: %s", rating_key, movie_title, sync_err)
                # Send Discord notification (include poster image)
                try:
                    # Get movie title from cache if available
                    cached_movies = db.get_cached_movies()
                    movie_info = next((m for m in cached_movies if m.get("key") == rating_key or m.get("rating_key") == rating_key), None)
                    movie_title = movie_info.get("title") if movie_info else "Unknown Movie"
                    movie_year = movie_info.get("year") if movie_info else None
                    _movie_notif_kwargs = dict(
                        title=movie_title,
                        year=movie_year,
                        template_id=template_id,
                        preset_id=preset_id,
                        library_id=library_id,
                        source=source,
                        action=("sent_to_plex" if is_plex_target else "sent_to_media_server") if auto_send else "saved",
                        server_id=server_id,
                        synced_server_ids=_movie_synced_server_ids,
                        reason=_notify_reason(),
                    )
                    send_discord_notification(**_movie_notif_kwargs, poster_data=result.get("poster_data"))
                except Exception as notif_err:
                    logger.debug(f"[WEBHOOK] Failed to send Discord notification: {notif_err}")
                try:
                    send_apprise_notification(**_movie_notif_kwargs, poster_data=result.get("poster_data"))
                except Exception as notif_err:
                    logger.debug(f"[WEBHOOK] Failed to send Apprise notification: {notif_err}")
            elif retry_queue.nothing_to_draw(result):
                # See the TV branch above.
                _ui = db.get_ui_settings() or {}
                retry_queue.queue_no_poster(
                    result, enabled=bool(_ui.get("automation", {}).get("retryUntilTemplateMet", False)),
                    media_type="movie", rating_key=rating_key, library_id=library_id,
                    template_id=template_id, preset_id=preset_id,
                    title=result.get("title") or title_hint, log_tag="[WEBHOOK]")
            else:
                # Log full result for debugging
                logger.debug("[WEBHOOK] Result dict for %s [%s]: %s", rating_key, title_hint, result)
                error_msg = result.get('error') or result.get('message', 'Unknown error')
                logger.warning("[WEBHOOK] Unexpected result status for movie %s [%s]: status=%s, error=%s", rating_key, title_hint, result_status, error_msg)

    except Exception as e:
        send_outcome.add(server_id, False, e)
        logger.error("[WEBHOOK] Error in background poster generation for %s [%s]: %s", rating_key, title_hint, e, exc_info=True)


# ============================================================================
# RADARR WEBHOOKS - Movie poster generation
# ============================================================================

# Since v1.9.140 Simposter makes one webhook per library (?group_id=). The
# poster is drawn with a matching rule's preset, else an older URL's preset
# (when it still exists), else the library's design preset (v1.9.139).
@router.post("/webhook/radarr", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
@router.post("/webhook/radarr/{template_id}/{preset_id}", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
def radarr_webhook(
    background_tasks: BackgroundTasks,
    template_id: str = "",
    preset_id: str = "",
    payload: Dict[str, Any] = Body(...),
    test: bool = Query(default=False),
    library_id: Optional[str] = Query(
        default=None,
        description="Optional Plex library section id to scope the TMDb-ID lookup to. "
                    "Omitted (the default) searches every movie library and uses whichever "
                    "one has a match first -- ambiguous if the same title exists in more "
                    "than one library. Generated by the Webhook URL Generator in Settings -> "
                    "Automation when a specific library is selected there. REQUIRED (not "
                    "optional) when `server_id` below names a non-Plex server.",
    ),
    server_id: Optional[str] = Query(
        default=None,
        description="Phase 8b: which configured media server (Settings -> Connections) "
                    "this webhook's content actually lives on. Omitted or 'plex-1' (the "
                    "default) reproduces the original Plex-only behavior exactly. Any other "
                    "value routes the lookup/render/send through that Jellyfin/Emby server "
                    "instead -- `library_id` above becomes required in that case, since "
                    "there's no 'search every library on this server' equivalent.",
    ),
    group_id: Optional[str] = Query(
        default=None,
        description="A Library Group id (Settings -> Library groups). The item is looked up "
                    "across the group's libraries and the poster is delivered to every "
                    "library in the group. Takes priority over library_id/server_id.",
    ),
    group: Optional[str] = Query(
        default=None,
        description="Same as group_id, but by the group's name (case-insensitive) -- "
                    "what the Webhook URL Generator produces, e.g. ?group=4k-Movies.",
    ),
):
    """
    Handle Radarr webhook events for movie imports/upgrades.

    Expected payload includes:
    - eventType: "MovieImport", "MovieDownload", etc.
    - movie: { tmdbId, title, year, ... }
    - movieFile: { path, releaseGroup, ... }

    Query params:
    - test: If true, performs a dry run with detailed logging but no poster generation
    - library_id: Optional -- scope the Plex lookup to one specific movie library
    - server_id: Optional (Phase 8b) -- target a specific non-Plex server instead of Plex
    """
    is_plex_webhook = not server_id or server_id == "plex-1"
    if not is_plex_webhook and not library_id:
        raise HTTPException(status_code=400, detail="library_id is required when server_id names a non-Plex server")
    # A URL that names no server (or one created before Plex was removed)
    # may still belong to a Jellyfin/Emby library -- see _resolve_webhook_target().
    if is_plex_webhook and not (group_id or group) and _library_in_no_group("movie", library_id):
        # A library removed since this webhook was made: search every library,
        # as an older webhook does, instead of one that's gone (v1.9.143).
        logger.info(f"[WEBHOOK] library_id={library_id} is in no library group any more; searching every library")
        library_id = None
    _target_kind, _resolved_server, _resolved_library, webhook_candidates = _resolve_webhook_target(server_id, library_id, "movie", group_id or group)
    if _target_kind == "none":
        return {"status": "ignored", "reason": "No media server library found to look this item up on -- see the log for details"}
    plex_fallback = None
    if _target_kind == "media_server":
        is_plex_webhook = False
        server_id, library_id = _resolved_server, _resolved_library
    elif _target_kind == "plex" and ((group_id or group) or webhook_candidates):
        # Group webhook with a Plex member: look up in that Plex library, with
        # the group's Jellyfin/Emby libraries as the fallback.
        library_id = _resolved_library
        plex_fallback, webhook_candidates = webhook_candidates, None
    # Normalize template_id for backward compatibility
    template_id = _normalize_template_id(template_id)

    try:
        payload = clean_ids(payload, "RADARR_WEBHOOK")
        event_type = payload.get("eventType", "").lower()
        logger.info(f"[RADARR_WEBHOOK{'_TEST' if test else ''}] Received {event_type} event (template={template_id}, preset={preset_id})")

        # Only process relevant events
        if event_type not in ["movieimport", "moviedownload", "moviefileimported", "download", "grab"]:
            logger.debug(f"[RADARR_WEBHOOK] Skipping event type: {event_type}")
            return {"status": "ignored", "reason": f"Event type {event_type} not processed"}

        if not payload.get("movie") and (payload.get("series") or payload.get("episodes")):
            # A Sonarr event on the Radarr address (v1.9.64): say how to fix it.
            logger.warning("[RADARR_WEBHOOK] This is a Sonarr event (%s), sent to the Radarr webhook address. "
                           "In Sonarr, change the Simposter webhook's URL to the Sonarr one (/api/webhook/sonarr/...)",
                           (payload.get("series") or {}).get("title") or "a show")
            return {"status": "ignored", "reason": "Sonarr event sent to the Radarr webhook address"}
        movie = payload.get("movie") or {}
        remote = payload.get("remoteMovie") or {}
        # Radarr puts the id on "movie"; some events only carry it on "remoteMovie" (v1.9.64).
        tmdb_id = movie.get("tmdbId") or remote.get("tmdbId")
        movie_imdb = str(movie.get("imdbId") or remote.get("imdbId") or "").strip() or None
        title = movie.get("title") or remote.get("title") or "Unknown"
        year = movie.get("year") or remote.get("year")

        if not tmdb_id:
            # Nothing to make a poster for (an event about no particular movie,
            # or one Radarr hasn't matched). Answer OK so Radarr doesn't mark the
            # webhook as failing, and say what came in (v1.9.64).
            logger.info("[RADARR_WEBHOOK] %s event with no TMDb id (title %r, fields: %s); nothing to do",
                        event_type or "unknown", title, ", ".join(sorted(payload.keys()))[:200])
            return {"status": "ignored", "reason": "No TMDb id in the event"}

        logger.info(f"[RADARR_WEBHOOK{'_TEST' if test else ''}] Processing: {title} ({year}) - TMDb ID: {tmdb_id}")

        # Get automation settings
        auto_send = webhook_auto_send()
        auto_labels = [l.strip() for l in settings.WEBHOOK_AUTO_LABELS.split(",") if l.strip()] if settings.WEBHOOK_AUTO_LABELS else []

        if test:
            logger.info(f"[RADARR_WEBHOOK_TEST] === DRY RUN - NO POSTER GENERATION ===")
            logger.info(f"[RADARR_WEBHOOK_TEST] Movie: {title} ({year})")
            logger.info(f"[RADARR_WEBHOOK_TEST] TMDb ID: {tmdb_id}")
            logger.info(f"[RADARR_WEBHOOK_TEST] Template: {template_id}")
            logger.info(f"[RADARR_WEBHOOK_TEST] Design: {preset_id}")
            logger.info(f"[RADARR_WEBHOOK_TEST] Auto-send to Plex: {auto_send}")
            logger.info(f"[RADARR_WEBHOOK_TEST] Labels to apply: {auto_labels}")

            # Try to find the movie on the target server (Plex, or a specific
            # Jellyfin/Emby server per Phase 8b's server_id param)
            if is_plex_webhook:
                result = find_plex_movie_by_tmdb_id(tmdb_id, library_id)
                if not result and plex_fallback:
                    _hit = _find_on_candidates(plex_fallback, tmdb_id, None, "movie")
                    if _hit:
                        result, server_id = (_hit[0], _hit[1]), _hit[2]
            else:
                if webhook_candidates:
                    _hit = _find_on_candidates(webhook_candidates, tmdb_id, None, "movie")
                    result = (_hit[0], _hit[1]) if _hit else None
                    if _hit:
                        server_id = _hit[2]
                else:
                    result = find_media_server_item_by_external_id(server_id, tmdb_id, None, "movie", library_id)
            if result:
                rating_key, lib_id = result
                logger.info(f"[RADARR_WEBHOOK_TEST] Found with rating_key: {rating_key}, library: {lib_id} (server={server_id or 'plex-1'})")
            else:
                rating_key = None
                lib_id = None
                logger.warning(f"[RADARR_WEBHOOK_TEST] Movie NOT found (server={server_id or 'plex-1'})")

            return {
                "status": "test_success",
                "movie": title,
                "year": year,
                "tmdb_id": tmdb_id,
                "rating_key": rating_key,
                "library_id": lib_id,
                "server_id": server_id or "plex-1",
                "template_id": template_id,
                "preset_id": preset_id,
                "auto_send": auto_send,
                "labels": auto_labels if is_plex_webhook else [],
                "message": "Test mode - no poster generated"
            }

        # Cooldown check - prevent duplicate poster generation. Keyed on the
        # movie and the library the webhook is for (v1.9.140): two webhooks for
        # one library never draw it twice, while one Radarr with a webhook per
        # library still reaches the library the movie is in. An older webhook
        # with no library blocks, and is blocked by, every library (v1.9.141).
        _scope = _cooldown_scope("movie", group_id, group, library_id)
        # A per-library webhook for a movie another library already holds (one
        # Radarr serving two libraries) stops here, quietly (v1.9.141).
        _elsewhere = _held_by_other_library("movie", _scope, tmdb_id)
        if _elsewhere:
            logger.info(f"[RADARR_WEBHOOK] {title} is in the library {_elsewhere}, not this webhook's; that library's webhook makes its poster")
            return {"status": "ignored", "reason": f"In the library {_elsewhere}, not this webhook's library",
                    "event_type": event_type, "title": title, "tmdb_id": tmdb_id}
        _quiet = _other_library_groups("movie", _scope) > 0
        _skip = _check_scoped_cooldown("radarr", _scope, str(tmdb_id), "movie")
        if _skip == "self":
            return {
                "status": "skipped",
                "reason": "Duplicate webhook within cooldown period",
                "event_type": event_type,
                "title": title,
                "tmdb_id": tmdb_id,
            }
        # An older webhook (no library) that a library's webhook beat to the
        # title waits: it runs only if that library doesn't hold it (v1.9.142).
        _dkey = f"radarr::{tmdb_id}" if _quiet else ""

        _held = ""

        def _queue(func, **kw):
            nonlocal _held
            if _skip == "library":
                _held = defer_older("radarr", str(tmdb_id), func, kw)
                if _held == "run":
                    background_tasks.add_task(func, **kw)
            elif _dkey:
                scoped_started(_dkey)
                background_tasks.add_task(run_tracked, func, _dkey, kw)
            else:
                background_tasks.add_task(func, **kw)

        # Queue background task with delay/retry logic. This allows Plex (or,
        # per Phase 8b, the target Jellyfin/Emby server) time to import the
        # file before we try to find it.
        from .. import notify_reason
        _why = notify_reason.radarr(payload, event_type)
        if is_plex_webhook:
            _queue(
                process_radarr_webhook_with_retry,
                tmdb_id=tmdb_id,
                title=title,
                year=year,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                auto_labels=auto_labels,
                library_id=library_id,
                fallback_candidates=plex_fallback,
                reason=_why,
                quiet_miss=_quiet,
                deferred_key=_dkey,
                imdb_id=movie_imdb,
                cooldown=("radarr", _scope, str(tmdb_id), "movie"),
            )
        else:
            _queue(
                process_media_server_webhook_with_retry,
                server_id=server_id,
                candidates=webhook_candidates,
                media_type="movie",
                tmdb_id=tmdb_id,
                tvdb_id=None,
                title=title,
                year=year,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                library_id=library_id,
                reason=_why,
                quiet_miss=_quiet,
                deferred_key=_dkey,
                imdb_id=movie_imdb,
                cooldown=("radarr", _scope, str(tmdb_id), "movie"),
            )

        if _skip == "library" and _held != "run":
            return {"status": "skipped", "event_type": event_type, "title": title, "tmdb_id": tmdb_id,
                    "reason": "A library's own webhook has this title; this one runs only if that library doesn't hold it"}

        return {
            "status": "queued",
            "event_type": event_type,
            "title": title,
            "tmdb_id": tmdb_id,
            "server_id": server_id or "plex-1",
            "template_id": template_id,
            "preset_id": preset_id,
            "auto_send": auto_send,
            "labels": auto_labels if is_plex_webhook else [],
            "message": "Poster generation queued (will wait for import)"
        }

    except HTTPException:
        raise
    except Exception as e:
        # The caller may be anyone on the network: the reason stays in the log.
        logger.error("[RADARR_WEBHOOK] Error processing webhook: %s", redact_secrets(f"{type(e).__name__}: {e}"))
        raise HTTPException(status_code=500, detail=_WEBHOOK_FAILED)


# ============================================================================
# SONARR WEBHOOKS - TV show poster generation with season control
# ============================================================================

# Since v1.9.140 Simposter makes one webhook per library (?group_id=). The
# poster is drawn with a matching rule's preset, else an older URL's preset
# (when it still exists), else the library's design preset (v1.9.139).
@router.post("/webhook/sonarr", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
@router.post("/webhook/sonarr/{template_id}/{preset_id}", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
def sonarr_webhook(
    background_tasks: BackgroundTasks,
    template_id: str = "",
    preset_id: str = "",
    include_seasons: bool = Query(True, description="Generate posters for all seasons"),
    test: bool = Query(default=False),
    library_id: Optional[str] = Query(
        default=None,
        description="Optional Plex library section id to scope the TVDb-ID lookup to. "
                    "Omitted (the default) searches every TV library and uses whichever "
                    "one has a match first -- ambiguous if the same show exists in more "
                    "than one library. Generated by the Webhook URL Generator in Settings -> "
                    "Automation when a specific library is selected there. REQUIRED (not "
                    "optional) when `server_id` below names a non-Plex server.",
    ),
    server_id: Optional[str] = Query(
        default=None,
        description="Phase 8b: which configured media server (Settings -> Connections) "
                    "this webhook's content actually lives on. Omitted or 'plex-1' (the "
                    "default) reproduces the original Plex-only behavior exactly. Any other "
                    "value routes the lookup/render/send through that Jellyfin/Emby server "
                    "instead -- `library_id` above becomes required in that case.",
    ),
    group_id: Optional[str] = Query(
        default=None,
        description="A Library Group id (Settings -> Library groups). The item is looked up "
                    "across the group's libraries and the poster is delivered to every "
                    "library in the group. Takes priority over library_id/server_id.",
    ),
    group: Optional[str] = Query(
        default=None,
        description="Same as group_id, but by the group's name (case-insensitive) -- "
                    "what the Webhook URL Generator produces, e.g. ?group=4k-Movies.",
    ),
    payload: Dict[str, Any] = Body(...)
):
    """
    Handle Sonarr webhook events for TV show imports/upgrades.

    Expected payload includes:
    - eventType: "SeriesImport", "EpisodeFileImport", etc.
    - series: { tvdbId, title, year, ... }
    - episodes: [ { seasonNumber, episodeNumber, ... }, ... ]

    Query params:
    - include_seasons: If True, generate posters for all seasons. If False, only series poster.
    - test: If true, performs a dry run with detailed logging but no poster generation
    - library_id: Optional -- scope the Plex lookup to one specific TV library
    - server_id: Optional (Phase 8b) -- target a specific non-Plex server instead of Plex
    """
    is_plex_webhook = not server_id or server_id == "plex-1"
    if not is_plex_webhook and not library_id:
        raise HTTPException(status_code=400, detail="library_id is required when server_id names a non-Plex server")
    # A URL that names no server (or one created before Plex was removed)
    # may still belong to a Jellyfin/Emby library -- see _resolve_webhook_target().
    if is_plex_webhook and not (group_id or group) and _library_in_no_group("tv", library_id):
        # A library removed since this webhook was made: search every library,
        # as an older webhook does, instead of one that's gone (v1.9.143).
        logger.info(f"[WEBHOOK] library_id={library_id} is in no library group any more; searching every library")
        library_id = None
    _target_kind, _resolved_server, _resolved_library, webhook_candidates = _resolve_webhook_target(server_id, library_id, "tv", group_id or group)
    if _target_kind == "none":
        return {"status": "ignored", "reason": "No media server library found to look this item up on -- see the log for details"}
    plex_fallback = None
    if _target_kind == "media_server":
        is_plex_webhook = False
        server_id, library_id = _resolved_server, _resolved_library
    elif _target_kind == "plex" and ((group_id or group) or webhook_candidates):
        # Group webhook with a Plex member: look up in that Plex library, with
        # the group's Jellyfin/Emby libraries as the fallback.
        library_id = _resolved_library
        plex_fallback, webhook_candidates = webhook_candidates, None
    # Normalize template_id for backward compatibility
    template_id = _normalize_template_id(template_id)

    try:
        payload = clean_ids(payload, "SONARR_WEBHOOK")
        event_type = payload.get("eventType", "").lower()
        logger.info(f"[SONARR_WEBHOOK{'_TEST' if test else ''}] Received {event_type} event (template={template_id}, preset={preset_id}, include_seasons={include_seasons})")

        # Only process relevant events
        if event_type not in ["seriesimport", "episodefileimport", "seriesdownload", "episodedownload", "download", "grab", "episodeimport"]:
            logger.debug(f"[SONARR_WEBHOOK] Skipping event type: {event_type}")
            return {"status": "ignored", "reason": f"Event type {event_type} not processed"}

        if not payload.get("series") and payload.get("movie"):
            # A Radarr event on the Sonarr address (v1.9.64): say how to fix it.
            logger.warning("[SONARR_WEBHOOK] This is a Radarr event (%s), sent to the Sonarr webhook address. "
                           "In Radarr, change the Simposter webhook's URL to the Radarr one (/api/webhook/radarr/...)",
                           (payload.get("movie") or {}).get("title") or "a movie")
            return {"status": "ignored", "reason": "Radarr event sent to the Sonarr webhook address"}
        series = payload.get("series", {})
        tvdb_id = series.get("tvdbId")
        # v2.1.23: Sonarr v4 also sends the show's TMDb and IMDb ids. A Jellyfin
        # with no TheTVDB plugin knows a new show only by those.
        series_tmdb = series.get("tmdbId") or None
        series_imdb = str(series.get("imdbId") or "").strip() or None
        title = series.get("title", "Unknown")
        year = series.get("year")

        if not tvdb_id:
            logger.warning("[SONARR_WEBHOOK] No TVDb ID found in payload")
            raise HTTPException(status_code=400, detail="Missing tvdbId in payload")

        logger.info(f"[SONARR_WEBHOOK{'_TEST' if test else ''}] Processing: {title} ({year}) - TVDb ID: {tvdb_id}")

        # Get episodes from payload to determine which seasons were affected
        episodes = payload.get("episodes", [])
        affected_seasons = set()
        for ep in episodes:
            season_num = ep.get("seasonNumber")
            if season_num is not None:
                affected_seasons.add(season_num)

        logger.info(f"[SONARR_WEBHOOK{'_TEST' if test else ''}] Affected seasons: {sorted(affected_seasons) if affected_seasons else 'Series only'}")
        # v1.9.69: which episodes, and whether this replaced an existing file.
        try:
            _eps = ", ".join(f"S{int(e.get('seasonNumber')):02d}E{int(e.get('episodeNumber')):02d}"
                             for e in (episodes or []) if e.get("seasonNumber") is not None
                             and e.get("episodeNumber") is not None)
            _upgrade = payload.get("isUpgrade")
            _replaced = len(payload.get("deletedFiles") or [])
            logger.info("[SONARR_WEBHOOK] Episodes: %s (%s event%s%s)", _eps or "none listed", event_type or "?",
                        ", upgrade" if _upgrade else "", f", replaced {_replaced} file(s)" if _replaced else "")
        except Exception:
            pass

        # Get automation settings
        auto_send = webhook_auto_send()
        auto_labels = [l.strip() for l in settings.WEBHOOK_AUTO_LABELS.split(",") if l.strip()] if settings.WEBHOOK_AUTO_LABELS else []

        if test:
            logger.info(f"[SONARR_WEBHOOK_TEST] === DRY RUN - NO POSTER GENERATION ===")
            logger.info(f"[SONARR_WEBHOOK_TEST] TV Show: {title} ({year})")
            logger.info(f"[SONARR_WEBHOOK_TEST] TVDb ID: {tvdb_id}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Template: {template_id}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Design: {preset_id}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Include all seasons: {include_seasons}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Affected seasons from payload: {sorted(affected_seasons) if affected_seasons else 'None'}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Auto-send to Plex: {auto_send}")
            logger.info(f"[SONARR_WEBHOOK_TEST] Labels to apply: {auto_labels}")

            # Try to find the show on the target server (Plex, or a specific
            # Jellyfin/Emby server per Phase 8b's server_id param)
            if is_plex_webhook:
                result = find_plex_show_by_tvdb_id(tvdb_id, library_id)
                if not result and plex_fallback:
                    _hit = _find_on_candidates(plex_fallback, None, tvdb_id, "tv")
                    if _hit:
                        result, server_id = (_hit[0], _hit[1]), _hit[2]
            else:
                if webhook_candidates:
                    _hit = _find_on_candidates(webhook_candidates, None, tvdb_id, "tv")
                    result = (_hit[0], _hit[1]) if _hit else None
                    if _hit:
                        server_id = _hit[2]
                else:
                    result = find_media_server_item_by_external_id(server_id, None, tvdb_id, "tv", library_id)
            if result:
                rating_key, lib_id = result
                logger.info(f"[SONARR_WEBHOOK_TEST] Found with rating_key: {rating_key}, library: {lib_id} (server={server_id or 'plex-1'})")
            else:
                rating_key = None
                lib_id = None
                logger.warning(f"[SONARR_WEBHOOK_TEST] TV show NOT found (server={server_id or 'plex-1'})")

            return {
                "status": "test_success",
                "tv_show": title,
                "year": year,
                "tvdb_id": tvdb_id,
                "rating_key": rating_key,
                "library_id": lib_id,
                "server_id": server_id or "plex-1",
                "template_id": template_id,
                "preset_id": preset_id,
                "include_seasons": include_seasons,
                "affected_seasons": sorted(affected_seasons) if affected_seasons else [],
                "auto_send": auto_send,
                "labels": auto_labels if is_plex_webhook else [],
                "message": "Test mode - no poster generated"
            }

        # Followed MediUX title cards for the new episodes (v1.9.25)
        try:
            from .. import title_cards
            if event_type != "grab":
                # The imported episodes (v1.9.65): a new file can drop the card
                # Simposter sent, so their followed cards go out again.
                imported = set()
                for ep in episodes or []:
                    try:
                        imported.add((int(ep.get("seasonNumber")), int(ep.get("episodeNumber"))))
                    except (TypeError, ValueError, AttributeError):
                        pass
                title_cards.on_new_show_episodes(tvdb_id=tvdb_id, episodes=imported)
        except Exception as e:
            logger.debug("[SONARR_WEBHOOK] Title card check not queued: %s", e)

        # Cooldown check - prevent duplicate poster generation when multiple
        # episodes for the same season arrive in quick succession
        seasons_key = ",".join(str(s) for s in sorted(affected_seasons)) if affected_seasons else "all"
        # v1.9.140: keyed on the library the webhook is for, not the preset;
        # an older webhook with no library covers every library (v1.9.141).
        _scope = _cooldown_scope("tv", group_id, group, library_id)
        _elsewhere = _held_by_other_library("tv", _scope, tvdb_id)
        if _elsewhere:
            logger.info(f"[SONARR_WEBHOOK] {title} is in the library {_elsewhere}, not this webhook's; that library's webhook makes its poster")
            return {"status": "ignored", "reason": f"In the library {_elsewhere}, not this webhook's library",
                    "event_type": event_type, "title": title, "tvdb_id": tvdb_id}
        _quiet = _other_library_groups("tv", _scope) > 0

        _skip = _check_scoped_cooldown("sonarr", _scope, f"{tvdb_id}:{seasons_key}", "tv")
        if _skip == "self":
            return {
                "status": "skipped",
                "reason": "Duplicate webhook within cooldown period",
                "event_type": event_type,
                "title": title,
                "tvdb_id": tvdb_id,
                "affected_seasons": sorted(list(affected_seasons)),
            }
        # An older webhook (no library) that a library's webhook beat to the
        # title waits: it runs only if that library doesn't hold it (v1.9.142).
        _dkey = f"sonarr::{tvdb_id}:{seasons_key}" if _quiet else ""

        _held = ""

        def _queue(func, **kw):
            nonlocal _held
            if _skip == "library":
                _held = defer_older("sonarr", f"{tvdb_id}:{seasons_key}", func, kw)
                if _held == "run":
                    background_tasks.add_task(func, **kw)
            elif _dkey:
                scoped_started(_dkey)
                background_tasks.add_task(run_tracked, func, _dkey, kw)
            else:
                background_tasks.add_task(func, **kw)

        # Queue background task with delay/retry logic. This allows Plex (or,
        # per Phase 8b, the target Jellyfin/Emby server) time to import the
        # file before we try to find it.
        from .. import notify_reason
        _why = notify_reason.sonarr(payload, event_type)
        if is_plex_webhook:
            _queue(
                process_sonarr_webhook_with_retry,
                tvdb_id=tvdb_id,
                title=title,
                year=year,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                auto_labels=auto_labels,
                include_seasons=include_seasons,
                affected_seasons=list(affected_seasons) if affected_seasons else None,
                library_id=library_id,
                fallback_candidates=plex_fallback,
                reason=_why,
                quiet_miss=_quiet,
                deferred_key=_dkey,
                imdb_id=series_imdb,
                series_tmdb_id=series_tmdb,
                cooldown=("sonarr", _scope, f"{tvdb_id}:{seasons_key}", "tv"),
            )
        else:
            _queue(
                process_media_server_webhook_with_retry,
                server_id=server_id,
                candidates=webhook_candidates,
                media_type="tv",
                tmdb_id=series_tmdb,
                tvdb_id=tvdb_id,
                title=title,
                year=year,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                library_id=library_id,
                include_seasons=include_seasons,
                affected_seasons=list(affected_seasons) if affected_seasons else None,
                reason=_why,
                quiet_miss=_quiet,
                deferred_key=_dkey,
                imdb_id=series_imdb,
                cooldown=("sonarr", _scope, f"{tvdb_id}:{seasons_key}", "tv"),
            )

        if _skip == "library" and _held != "run":
            return {"status": "skipped", "event_type": event_type, "title": title, "tvdb_id": tvdb_id,
                "affected_seasons": sorted(list(affected_seasons)),
                    "reason": "A library's own webhook has this title; this one runs only if that library doesn't hold it"}

        return {
            "status": "queued",
            "event_type": event_type,
            "title": title,
            "tvdb_id": tvdb_id,
            "server_id": server_id or "plex-1",
            "template_id": template_id,
            "preset_id": preset_id,
            "include_seasons": include_seasons,
            "affected_seasons": sorted(list(affected_seasons)),
            "auto_send": auto_send,
            "labels": auto_labels if is_plex_webhook else [],
            "message": "Poster generation queued (will wait for import)"
        }

    except HTTPException:
        raise
    except Exception as e:
        # The caller may be anyone on the network: the reason stays in the log.
        logger.error("[SONARR_WEBHOOK] Error processing webhook: %s", redact_secrets(f"{type(e).__name__}: {e}"))
        raise HTTPException(status_code=500, detail=_WEBHOOK_FAILED)


# ============================================================================
# TAUTULLI WEBHOOKS - Plex library event poster generation
# ============================================================================

@router.post("/webhook/tautulli", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
def tautulli_webhook(
    background_tasks: BackgroundTasks,
    template_id: str = Query("", description="Optional (v1.9.89): the design for a library with no design"),
    preset_id: str = Query("", description="Optional (v1.9.89): the library's design is used first"),
    event_types: str = Query("watched,added", description="Comma-separated list of events to process: watched, added, updated"),
    include_seasons: bool = Query(True, description="For TV shows: generate posters for all seasons"),
    test: bool = Query(default=False),
    # Named scope_library_id, NOT library_id -- this function already has its own local
    # `library_id` variable further down (the library the item is ultimately RESOLVED to,
    # reassigned once the search/rating_key is known and read by the label-skip-check /
    # poster-generation calls below). Naming this query param the same thing would have
    # been silently overwritten by that local variable's own `library_id = None`
    # initialization before ever being used to scope the search -- the param would have
    # had zero effect while looking like it should. Radarr/Sonarr's webhook functions
    # don't have this collision (they hand library_id straight to a background task
    # instead of using it locally), so this rename is Tautulli-specific.
    scope_library_id: Optional[str] = Query(
        default=None,
        alias="library_id",
        description="Optional Plex library section id to scope the TMDb/TVDb-ID lookup to, "
                    "used only when Tautulli's payload doesn't already include rating_key "
                    "directly (the default payload template does, so this rarely matters in "
                    "practice). Omitted searches every library of the right type and uses "
                    "whichever has a match first -- ambiguous if the same title exists in "
                    "more than one library.",
    ),
    payload: Dict[str, Any] = Body(...)
):
    """
    Handle Tautulli webhook events (Plex library notifications).

    Expected payload includes:
    - event: Event type (library.new, library.update, etc.)
    - media_type: movie or episode
    - title, year, tmdb_id/tvdb_id
    - rating_key: Plex rating key (if available)

    Query params:
    - template_id: Required - Template to use
    - preset_id: Required - Preset to use
    - event_types: Comma-separated events to process (watched, added, updated)
    - include_seasons: For TV shows, generate posters for all seasons
    - test: If true, performs a dry run with detailed logging but no poster generation
    - library_id: Optional -- scope the Plex lookup to one library (only used as a
      fallback when the payload has no rating_key)
    """
    # Normalize template_id for backward compatibility
    template_id = _normalize_template_id(template_id)

    try:
        payload = clean_ids(payload, "TAUTULLI_WEBHOOK")
        event = payload.get("event", "").lower()
        media_type = payload.get("media_type", "").lower()

        logger.info(f"[TAUTULLI_WEBHOOK{'_TEST' if test else ''}] Received {event} event, media_type={media_type}")

        # Map Tautulli event names to our categories
        event_map = {
            "library.new": "added",
            "created": "added",  # Tautulli sometimes sends "created" for new items
            "library.update": "updated",
            "playback.stop": "watched",
            "watched": "watched",  # Tautulli's Watched trigger ({action} is "watched")
        }

        event_category = event_map.get(event, "unknown")
        # Spoiler blur (v2.1.0): when the person a "Watched by" rule names
        # watched an episode, redraw that show's title cards. Only that person
        # counts, whoever else watches; it doesn't need "watched" in event_types.
        spoiler_queued = False
        if media_type == "episode" and event_category == "watched" and not test:
            try:
                from .. import watched_state
                who = [str(payload.get(k) or "").strip() for k in ("username", "user", "friendly_name")]
                spoiler_queued = watched_state.on_watched(
                    [w for w in who if w], tmdb_id=payload.get("grandparent_tmdb_id") or None,
                    show_key=str(payload.get("grandparent_rating_key") or "") or None, server_id="plex-1")
            except Exception as e:
                logger.debug("[TAUTULLI_WEBHOOK] Spoiler check failed: %s", e)
        from .. import notify_reason
        _tautulli_why = notify_reason.tautulli(event_category, event)
        processing_events = [e.strip().lower() for e in event_types.split(",")]

        logger.info(f"[TAUTULLI_WEBHOOK] Event category: '{event_category}', Processing events: {processing_events}")

        # Check if we should process this event
        if event_category not in processing_events:
            logger.info(f"[TAUTULLI_WEBHOOK] Event '{event_category}' not in processing list: {processing_events} - IGNORING")
            out = {"status": "ignored", "reason": f"Event type {event_category} not in processing list"}
            if spoiler_queued:
                out["title_cards"] = "checking this show's title cards again (spoiler blur)"
            return out

        if media_type not in ["movie", "episode", "show", "season"]:
            logger.warning(f"[TAUTULLI_WEBHOOK] Unknown media type: {media_type}")
            raise HTTPException(status_code=400, detail=f"Unknown media type: {media_type}")

        # Extract title early for logging
        title = payload.get("title", "Unknown")
        year = payload.get("year")

        # Handle season media type - ignore gracefully as we process seasons via the show
        if media_type == "season":
            logger.info(f"[TAUTULLI_WEBHOOK] Ignoring season event for '{title}' - seasons are processed via their parent show")
            return {"status": "ignored", "reason": "Season events are handled when processing their parent TV show"}

        # Skip episode events for "added" category to avoid duplicate processing
        # (Tautulli sends an event for each episode, but we only want to process once per show/season)
        if media_type == "episode" and event_category == "added" and not test:
            # Followed MediUX title cards for the new episode (v1.9.25)
            if not payload.get("grandparent_tvdb_id") and not payload.get("grandparent_rating_key"):
                logger.info("[TAUTULLI_WEBHOOK] '%s': no grandparent_rating_key or grandparent_tvdb_id in the "
                            "payload, so followed title cards can't be checked for this episode (add one of "
                            "them to the Tautulli webhook's JSON)", title)
            try:
                from .. import title_cards
                title_cards.on_new_show_episodes(tvdb_id=payload.get("grandparent_tvdb_id"),
                                                 rating_key=payload.get("grandparent_rating_key"),
                                                 server_id="plex-1")
            except Exception as e:
                logger.debug("[TAUTULLI_WEBHOOK] Title card check not queued: %s", e)
        if media_type == "episode" and event_category == "added":
            logger.info(f"[TAUTULLI_WEBHOOK] Skipping episode '{title}' for 'added' event - only process show-level events to avoid duplicates")
            return {"status": "ignored", "reason": "Episode events for 'added' category are skipped to avoid duplicates. Configure Tautulli to send show-level events instead."}

        # Get automation settings
        auto_send = webhook_auto_send()
        auto_labels = [l.strip() for l in settings.WEBHOOK_AUTO_LABELS.split(",") if l.strip()] if settings.WEBHOOK_AUTO_LABELS else []

        # Test mode - detailed logging
        if test:
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] === DRY RUN - NO POSTER GENERATION ===")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Event: {event} (category: {event_category})")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Media type: {media_type}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Title: {title} ({year})")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Template: {template_id}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Design: {preset_id}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Processing events: {processing_events}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Include seasons (TV): {include_seasons}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Auto-send to Plex: {auto_send}")
            logger.info(f"[TAUTULLI_WEBHOOK_TEST] Labels to apply: {auto_labels}")

            rating_key = payload.get("rating_key")
            lib_id = None
            if media_type == "movie":
                tmdb_id = payload.get("tmdb_id")
                logger.info(f"[TAUTULLI_WEBHOOK_TEST] TMDb ID: {tmdb_id}")
                logger.info(f"[TAUTULLI_WEBHOOK_TEST] Rating key from payload: {rating_key}")
                if not rating_key and tmdb_id:
                    result = find_plex_movie_by_tmdb_id(int(tmdb_id), scope_library_id)
                    if result:
                        rating_key, lib_id = result
                    logger.info(f"[TAUTULLI_WEBHOOK_TEST] Rating key from TMDb lookup: {rating_key}, library: {lib_id}")
            else:
                tvdb_id = payload.get("tvdb_id")
                logger.info(f"[TAUTULLI_WEBHOOK_TEST] TVDb ID: {tvdb_id}")
                logger.info(f"[TAUTULLI_WEBHOOK_TEST] Rating key from payload: {rating_key}")
                if not rating_key and tvdb_id:
                    result = find_plex_show_by_tvdb_id(int(tvdb_id), scope_library_id)
                    if result:
                        rating_key, lib_id = result
                    logger.info(f"[TAUTULLI_WEBHOOK_TEST] Rating key from TVDb lookup: {rating_key}, library: {lib_id}")

            return {
                "status": "test_success",
                "event": event,
                "event_category": event_category,
                "media_type": media_type,
                "title": title,
                "year": year,
                "rating_key": rating_key,
                "library_id": lib_id,
                "template_id": template_id,
                "preset_id": preset_id,
                "include_seasons": include_seasons if media_type != "movie" else None,
                "auto_send": auto_send,
                "labels": auto_labels,
                "message": "Test mode - no poster generated"
            }

        # Tautulli often provides rating_key directly
        rating_key = payload.get("rating_key")
        library_id = None

        if media_type == "movie":
            tmdb_id = payload.get("tmdb_id")

            # If no rating_key but have TMDb ID, search for it
            if not rating_key and tmdb_id:
                result = find_plex_movie_by_tmdb_id(int(tmdb_id), scope_library_id)
                if result:
                    rating_key, library_id = result

            if not rating_key:
                logger.warning("[TAUTULLI_WEBHOOK] No rating_key found for movie")
                raise HTTPException(status_code=400, detail="Missing rating_key for movie")

            # If we have a rating_key but no library_id, look it up from Plex metadata
            if rating_key and not library_id:
                try:
                    meta_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
                    r = plex_session.get(meta_url, headers=plex_headers(), timeout=10)
                    r.raise_for_status()
                    root = ET.fromstring(r.content)
                    video = root.find(".//Video")
                    if video is not None:
                        library_id = video.get("librarySectionID")
                        logger.debug(f"[TAUTULLI_WEBHOOK] Got library_id {library_id} from Plex metadata for movie {rating_key}")
                except Exception as e:
                    logger.warning(f"[TAUTULLI_WEBHOOK] Failed to get library_id from Plex metadata: {e}")

            logger.info(f"[TAUTULLI_WEBHOOK] Movie: {title} ({year}) - rating_key: {rating_key}, library: {library_id}")

            # Cooldown check - prevent duplicate poster generation
            cooldown_key = f"tautulli:movie:{rating_key}:{template_id}:{preset_id}"
            if _check_webhook_cooldown(cooldown_key):
                return {
                    "status": "skipped",
                    "reason": "Duplicate webhook within cooldown period",
                    "title": title,
                    "rating_key": rating_key,
                }

            _mode = _webhook_poster_mode("plex-1", rating_key, library_id, False, tmdb_id=tmdb_id)
            if _mode == "leave_alone":
                # A followed boxset sends the poster; the library's backdrop still goes out (v1.9.165).
                from .. import auto_extras
                background_tasks.add_task(
                    auto_extras.send_for_boxset_title, "plex-1", rating_key, library_id, False, template_id, preset_id,
                    auto_send, "webhook", tmdb_id=tmdb_id)
                return {"status": "skipped", "reason": "Poster mode: leave alone", "title": title,
                        "rating_key": rating_key}
            if _mode == "overlay_only":
                background_tasks.add_task(
                    _handle_poster_mode, _mode, "plex-1", rating_key, library_id, False, template_id, preset_id,
                    auto_send, tmdb_id=tmdb_id, title=title, year=year,
                )
                return {"status": "queued", "poster_mode": "overlay_only", "title": title, "rating_key": rating_key,
                        "library_id": library_id, "template_id": template_id, "preset_id": preset_id}

            # Queue background task to generate and send poster
            background_tasks.add_task(
                process_webhook_poster_generation,
                rating_key=rating_key,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                auto_labels=auto_labels,
                library_id=library_id,
                is_tv=False,
                mode_checked=True,
                reason=_tautulli_why,
            )

            return {
                "status": "queued",
                "event": event,
                "event_category": event_category,
                "media_type": media_type,
                "title": title,
                "rating_key": rating_key,
                "library_id": library_id,
                "template_id": template_id,
                "preset_id": preset_id,
                "auto_send": auto_send,
                "labels": auto_labels
            }

        else:  # episode or show
            tvdb_id = payload.get("tvdb_id")

            # For episodes, we need the show's rating_key, not the episode's
            # If rating_key is provided, it might be the episode - we need the show
            if rating_key and media_type == "episode":
                # Get the show's rating_key and library_id from the episode
                try:
                    ep_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
                    r = plex_session.get(ep_url, headers=plex_headers(), timeout=10)
                    r.raise_for_status()
                    root = ET.fromstring(r.content)
                    # Get grandparentRatingKey (show's rating key) and librarySectionID
                    video = root.find(".//Video")
                    if video is not None:
                        rating_key = video.get("grandparentRatingKey")
                        library_id = video.get("librarySectionID")
                        logger.debug(f"[TAUTULLI_WEBHOOK] Got show rating_key {rating_key}, library {library_id} from episode")
                except Exception as e:
                    logger.warning(f"[TAUTULLI_WEBHOOK] Failed to get show rating_key from episode: {e}")
                    rating_key = None

            # If still no rating_key but have TVDb ID, search for it
            if not rating_key and tvdb_id:
                result = find_plex_show_by_tvdb_id(int(tvdb_id), scope_library_id)
                if result:
                    rating_key, library_id = result

            # If we have rating_key but still no library_id, fetch from Plex metadata
            if rating_key and not library_id:
                try:
                    meta_url = f"{settings.PLEX_URL}/library/metadata/{rating_key}"
                    r = plex_session.get(meta_url, headers=plex_headers(), timeout=10)
                    r.raise_for_status()
                    root = ET.fromstring(r.content)
                    # TV shows use <Directory> element, not <Video>
                    directory = root.find(".//Directory")
                    if directory is not None:
                        library_id = directory.get("librarySectionID")
                        logger.debug(f"[TAUTULLI_WEBHOOK] Got library_id {library_id} from Plex metadata for show {rating_key}")
                except Exception as e:
                    logger.warning(f"[TAUTULLI_WEBHOOK] Failed to get library_id from Plex metadata for show: {e}")

            if not rating_key:
                logger.warning("[TAUTULLI_WEBHOOK] No rating_key found for TV show")
                raise HTTPException(status_code=400, detail="Missing rating_key for TV show")

            season_num = payload.get("season")
            episode_num = payload.get("episode")

            logger.info(f"[TAUTULLI_WEBHOOK] TV Show: {title} - rating_key: {rating_key}, library: {library_id}")

            # Cooldown check - prevent duplicate poster generation
            cooldown_key = f"tautulli:tv:{rating_key}:{template_id}:{preset_id}"
            if _check_webhook_cooldown(cooldown_key):
                return {
                    "status": "skipped",
                    "reason": "Duplicate webhook within cooldown period",
                    "title": title,
                    "rating_key": rating_key,
                }

            _mode = _webhook_poster_mode("plex-1", rating_key, library_id, True, tvdb_id=tvdb_id)
            if _mode == "leave_alone":
                # A followed boxset sends the poster; the library's backdrop still goes out (v1.9.165).
                from .. import auto_extras
                background_tasks.add_task(
                    auto_extras.send_for_boxset_title, "plex-1", rating_key, library_id, True, template_id, preset_id,
                    auto_send, "webhook", tvdb_id=tvdb_id)
                return {"status": "skipped", "reason": "Poster mode: leave alone", "title": title,
                        "rating_key": rating_key}
            if _mode == "overlay_only":
                background_tasks.add_task(
                    _handle_poster_mode, _mode, "plex-1", rating_key, library_id, True, template_id, preset_id,
                    auto_send, include_seasons=include_seasons, tvdb_id=tvdb_id, title=title, year=year,
                )
                return {"status": "queued", "poster_mode": "overlay_only", "title": title, "rating_key": rating_key,
                        "library_id": library_id, "template_id": template_id, "preset_id": preset_id}

            # Queue background task to generate and send poster
            background_tasks.add_task(
                process_webhook_poster_generation,
                rating_key=rating_key,
                template_id=template_id,
                preset_id=preset_id,
                auto_send=auto_send,
                auto_labels=auto_labels,
                library_id=library_id,
                is_tv=True,
                include_seasons=include_seasons,
                mode_checked=True,
                reason=_tautulli_why,
            )

            return {
                "status": "queued",
                "event": event,
                "event_category": event_category,
                "media_type": media_type,
                "title": title,
                "rating_key": rating_key,
                "library_id": library_id,
                "season": season_num,
                "episode": episode_num,
                "template_id": template_id,
                "preset_id": preset_id,
                "include_seasons": include_seasons,
                "auto_send": auto_send,
                "labels": auto_labels
            }

    except HTTPException:
        raise
    except Exception as e:
        # The caller may be anyone on the network: the reason stays in the log.
        logger.error("[TAUTULLI_WEBHOOK] Error processing webhook: %s", redact_secrets(f"{type(e).__name__}: {e}"))
        raise HTTPException(status_code=500, detail=_WEBHOOK_FAILED)


@router.get("/webhook/test")
def test_webhook():
    """Test endpoint to verify webhooks are working."""
    return {
        "status": "ok",
        "message": "Webhook endpoints are active",
        "endpoints": [
            "/webhook/radarr/{template_id}/{preset_id}",
            "/webhook/sonarr/{template_id}/{preset_id}?include_seasons=true|false",
            "/webhook/tautulli?template_id=...&preset_id=...&event_types=watched,added,updated&include_seasons=true|false"
        ]
    }


@router.post("/webhook/jellyfin", dependencies=[Depends(verify_webhook_secret), Depends(check_library_id)])
def jellyfin_webhook(
    test: bool = Query(default=False, description="Check the payload and the show without redrawing anything"),
    payload: Dict[str, Any] = Body(...),
):
    """Jellyfin's Webhook plugin (v2.1.0-beta.9): spoiler blur only. When the
    person a "Watched by" rule names finishes an episode (Playback Stop) or
    marks it watched or unwatched (User Data Saved), that show's title cards are
    checked again about 20 seconds later. It makes no posters."""
    from .. import watched_state
    payload = clean_ids(payload, "JELLYFIN_WEBHOOK")
    out = watched_state.on_jellyfin_event(payload, test=test)
    logger.info("[JELLYFIN_WEBHOOK%s] %s %s: %s", "_TEST" if test else "", payload.get("NotificationType") or "?",
                payload.get("NotificationUsername") or "?", out.get("title_cards") or out.get("reason") or out.get("status"))
    return out
