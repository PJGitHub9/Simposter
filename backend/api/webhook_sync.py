"""Sending a webhook's poster on to the other servers in a library group, and the
follow-up syncs that wait for Jellyfin/Emby to import the item. Split out of
webhooks.py; webhooks.py re-exports these names."""
from typing import Dict, Any, Optional, List
import time
import threading

from ..config import logger
from .. import database as db, send_outcome
from ..media_server import get_client
from .notifications import send_discord_notification, send_apprise_notification


# ----------------------------------------------------------------------------
# Webhook syncs waiting for a Jellyfin/Emby server to import the item.
#
# Radarr/Sonarr fire as soon as the file is in place; Jellyfin/Emby may not have
# imported it yet (an upgrade often gets a new item id there). Instead of
# waiting for Simposter's next library scan, a follow-up thread looks for the
# item again a few times and sends the poster as soon as it shows up, recorded
# as a webhook send with its own notification. A scan that finds the item
# first takes the entry over (claim_pending_sync) and does the same.
# ----------------------------------------------------------------------------
_PENDING_SYNC_DELAYS = (60, 120, 300, 600, 1200)  # seconds between attempts (~38 min in total)


_pending_syncs: Dict[tuple, Dict[str, Any]] = {}


_pending_lock = threading.Lock()


def _pending_key(server_id: str, find_media_type: str, tmdb_id) -> tuple:
    return (str(server_id), find_media_type, str(tmdb_id))


def claim_pending_sync(server_id: str, find_media_type: str, tmdb_id) -> Optional[Dict[str, Any]]:
    """Take over a waiting webhook sync (used by the Jellyfin/Emby scan when it
    finds the item first). Returns the entry, or None if nothing was waiting."""
    if not tmdb_id:
        return None
    with _pending_lock:
        return _pending_syncs.pop(_pending_key(server_id, find_media_type, tmdb_id), None)


def _queue_pending_sync(server_id: str, member_library_id: Optional[str], plex_library_id: str, find_media_type: str,
                        tmdb_id, tvdb_id, title: str, year, template_id, preset_id, history_action: str,
                        season_index: Optional[int], season_title: Optional[str], image_bytes: bytes) -> None:
    key = _pending_key(server_id, find_media_type, tmdb_id)
    with _pending_lock:
        entry = _pending_syncs.get(key)
        start = entry is None
        if start:
            entry = {
                "server_id": server_id, "member_library_id": member_library_id, "plex_library_id": plex_library_id,
                "media_type": find_media_type, "tmdb_id": tmdb_id, "tvdb_id": tvdb_id, "title": title, "year": year,
                "template_id": template_id, "preset_id": preset_id, "history_action": history_action,
                "queued_at": time.time(),
                "posters": {},
            }
            _pending_syncs[key] = entry
        entry["posters"][season_index] = (image_bytes, season_title)
    if start:
        threading.Thread(target=_run_pending_sync, args=(key,), daemon=True,
                         name=f"webhook-sync-{server_id}-{tmdb_id}").start()


def _deliver_pending_posters(client, entry: Dict[str, Any], series_item_id: str) -> List[tuple]:
    """Upload every waiting poster whose item (series or season) now exists.
    Returns [(season_index, item_id, bytes)] for the ones sent."""
    from ..media_server import ImageType
    from .media_server_send import _cache_poster_after_upload
    server_id = entry["server_id"]
    is_tv = entry["media_type"] == "tv"
    delivered = []
    for season_index, (image_bytes, season_title) in list(entry["posters"].items()):
        item_id = series_item_id if season_index is None else client.find_season_by_index(series_item_id, season_index)
        if not item_id:
            continue
        if db.poster_already_sent(server_id, item_id):
            delivered.append((season_index, item_id, None))
            continue
        made, by_hand = (entry["template_id"], entry["preset_id"]), False
        if season_index is None:
            # v2.3.0-beta.22: a poster sent to Plex by hand while this one waited.
            from ..hand_sent import newer_than
            newer = newer_than(entry["media_type"], entry["tmdb_id"], entry.get("queued_at") or time.time())
            if newer:
                image_bytes, made, by_hand = newer[0], (newer[1].get("template_id"), newer[1].get("preset_id")), True
        ct = "image/png" if image_bytes[1:4] == b"PNG" else "image/jpeg"
        client.upload_image(item_id, ImageType.POSTER, image_bytes, ct)
        try:
            _cache_poster_after_upload(item_id, image_bytes, ct, is_tv=is_tv)
        except Exception:
            pass
        from ..overlay_refresh import track_synced_copy
        track_synced_copy("plex-1", None, season_index, server_id, item_id, tmdb_id=entry["tmdb_id"],
                          media_type=entry["media_type"], library_id=entry.get("member_library_id"))
        history_title = entry["title"]
        if season_index is not None:
            history_title = f"{history_title} - {season_title or ('Specials' if season_index == 0 else f'Season {season_index}')}"
        try:
            db.record_poster_history(
                rating_key=item_id, library_id=str(entry["plex_library_id"] or ""), title=history_title,
                year=entry["year"], template_id=made[0], preset_id=made[1],
                action=entry["history_action"], source="manual" if by_hand else "webhook", poster_data=image_bytes, server_id=server_id,
            )
        except Exception as history_err:
            logger.debug("[WEBHOOK_SYNC:%s] Failed to record history for item_id=%s: %s", server_id, item_id, history_err)
        delivered.append((season_index, item_id, image_bytes))
    return delivered


def _notify_pending_delivery(entry: Dict[str, Any], poster_data: Optional[bytes]) -> None:
    kwargs = dict(
        title=entry["title"], year=entry["year"], template_id=entry["template_id"] or "",
        preset_id=entry["preset_id"] or "", library_id=entry["plex_library_id"], source="webhook",
        action="resent_to_media_server" if entry["history_action"] == "resent_to_media_server" else "sent_to_media_server",
        server_id=entry["server_id"],
    )
    try:
        send_discord_notification(**kwargs, poster_data=poster_data)
    except Exception as e:
        logger.debug("[WEBHOOK_SYNC] Discord notification failed: %s", e)
    try:
        send_apprise_notification(**kwargs, poster_data=poster_data)
    except Exception as e:
        logger.debug("[WEBHOOK_SYNC] Apprise notification failed: %s", e)


def _run_pending_sync(key: tuple) -> None:
    from ..media_server import get_server_label
    for delay in _PENDING_SYNC_DELAYS:
        time.sleep(delay)
        with _pending_lock:
            entry = _pending_syncs.get(key)
        if entry is None:
            return  # a library scan took it over
        server_id = entry["server_id"]
        label = get_server_label(server_id)
        try:
            client = get_client(server_id)
            if client is None:
                break
            series_item_id = client.find_item_by_external_id(entry["tmdb_id"], entry["tvdb_id"], entry["media_type"],
                                                             library_id=entry["member_library_id"])
            if not series_item_id:
                continue
            delivered = _deliver_pending_posters(client, entry, series_item_id)
        except Exception as e:
            logger.warning("[WEBHOOK_SYNC:%s] Follow-up for %s failed: %s", server_id, entry["title"], e)
            continue
        with _pending_lock:
            if _pending_syncs.get(key) is not entry:
                return
            for season_index, _item_id, _data in delivered:
                entry["posters"].pop(season_index, None)
            done = not entry["posters"]
            if done:
                _pending_syncs.pop(key, None)
        sent = [d for d in delivered if d[2] is not None]
        if sent:
            logger.info("[WEBHOOK_SYNC:%s] %s is on %s now; sent its poster%s", server_id, entry["title"], label,
                        "" if len(sent) == 1 else f"s ({len(sent)})")
            first = next((d[2] for d in sent if d[0] is None), sent[0][2])
            _notify_pending_delivery(entry, first)
        if done:
            return
    with _pending_lock:
        entry = _pending_syncs.pop(key, None)
    if entry is not None:
        logger.info("[WEBHOOK_SYNC:%s] %s still isn't on %s; the poster will be sent after its next library scan",
                    entry["server_id"], entry["title"], get_server_label(entry["server_id"]))


def _sync_poster_to_other_servers(tmdb_id: Optional[int], media_type: str, title_hint: str = "?", library_id: Optional[str] = None, season_index: Optional[int] = None, tvdb_id: Optional[int] = None, template_id: Optional[str] = None, preset_id: Optional[str] = None, year: Optional[int] = None, season_title: Optional[str] = None, image_bytes: Optional[bytes] = None, report: Optional[Dict[str, List[str]]] = None, history_action: str = "sent_to_media_server", source_rating_key: Optional[str] = None, source: str = "webhook") -> List[str]:
    """Phase 6 (webhooks) -- after a webhook-triggered Plex render+send
    succeeds, check whether the same title also exists on any OTHER server
    that's actually linked to this Plex library via a Library Group
    (Quirk #62/#64) and upload the same just-rendered poster there too.
    This is the piece of "real, automated content on Jellyfin" that was
    still missing after Quirks #65-70 (those only covered manually browsing/
    editing an already-scanned item) -- without this, Jellyfin never got a
    poster from a Radarr/Sonarr-triggered generation at all.

    Group-scoped, not "every enabled server" (fixed in Quirk #95 -- the
    original v1.6.116 version of this function looped get_enabled_clients()
    unconditionally, which meant a webhook could push a poster to a
    Jellyfin/Emby server that was never linked to this Plex library at all,
    purely because it happened to also have an item with a matching
    tmdb_id -- e.g. a user's personal Jellyfin server with an unrelated
    library. `library_id` (the Plex library the item was ACTUALLY found in
    by this webhook, resolved by find_plex_movie_by_tmdb_id()/
    find_plex_show_by_tvdb_id() before this is called -- not necessarily the
    same as an explicit ?library_id= query param, since that param is only
    a search-scoping hint) is used to look up that library's own
    LibraryGroup and restrict the sync to just its other, non-Plex members.
    A library with no group (or a group with no other members) correctly
    syncs to nothing -- there's no "linked" server to sync to, and this
    function must never guess.

    Deliberately runs strictly AFTER the existing Plex webhook path has
    already fully succeeded, reads the render bytes that path *just* wrote
    (save_render_cache_by_tmdb(), called unconditionally on every successful
    send since Quirk #41) directly off disk rather than through
    load_render_cache_by_tmdb() -- that wrapper is gated by
    reuseCachedPosterDays and a tmdb_last_seen "recently scan-confirmed"
    check (Quirk #41's own design, meant for a different problem: reusing an
    OLD render across a rating_key rotation), which would very often return
    None here even though the file was written moments ago in this exact
    request, since a webhook path never touches tmdb_last_seen (only scans
    do). Best-effort and fully isolated: any failure here is logged and
    swallowed, never raised -- this must never be able to affect the Plex
    path's own already-committed success.

    `season_index` (Quirk #100): when given, reads the per-season cache file
    save_render_cache_by_tmdb() also writes (_render_cache_path_by_tmdb()
    already supports this) and, on each linked server, resolves the SERIES
    item first (as always) then that specific season via
    find_season_by_index() -- a server where the season can't be resolved is
    skipped for this call, never a hard failure. None (the default) is the
    original series-only behavior, unchanged.

    `tvdb_id` (Quirk #111): REQUIRED for a TV item to ever resolve on any
    target server -- both PlexClient.find_item_by_external_id() and
    JellyfinClient.find_item_by_external_id() only match media_type == "tv"
    via a tvdb://<id> (Plex) / ProviderIds.Tvdb (Jellyfin) lookup, never
    tmdb_id, matching this app's pre-existing Quirk #25 webhook-matching
    convention. Before this fix, every call site here hardcoded the third
    positional arg to None, meaning find_item_by_external_id() returned None
    immediately (no network call at all) for every TV sync attempt, for the
    entire lifetime of this function -- TV webhook cross-server sync never
    actually worked. Movies are unaffected (movie matching is tmdb_id-based,
    tvdb_id is simply unused/None for that branch).

    `template_id`/`preset_id` (Quirk #112): passed through purely so a
    successful sync can write a poster_history row -- this function's own
    upload used to be completely invisible in History, the same gap
    media_server_send.py's sync_render_to_linked_servers() had (that
    function's callers in batch.py were fixed first). `year` is left `None`
    for the history row here (this function only ever has `title_hint`, a
    plain display string, not a split title/year the way batch.py's callers
    do) -- acceptable, since the row still identifies the right item/server/
    template/preset, which is what actually matters for "did this sync
    happen." Update (Quirk #151): callers now pass `year` and, for a
    season, `season_title`, so the row reads "Show - Season 1 (2015)" like
    the matching Plex row instead of the bare show name with no year.

    Returns the list of server_ids actually synced to (empty list for a
    no-op/every-failure run) -- added so the webhook's own per-item Discord/
    Apprise notification (built right after this returns, in
    process_webhook_poster_generation()) can say "Also synced to: Jellyfin"
    instead of staying completely silent about a sync that happened in the
    same request. Previously this function was pure fire-and-forget with no
    return value at all."""
    synced_server_ids: List[str] = []
    if not tmdb_id:
        return synced_server_ids
    try:
        from ..config import _render_cache_path_by_tmdb, get_library_group_members
        from ..media_server import get_enabled_clients, PlexClient, ImageType

        find_media_type = "tv" if media_type == "tv-show" else "movie"

        if not library_id:
            logger.debug("[WEBHOOK_SYNC] No library_id resolved for tmdb_id=%s [%s] -- cannot determine linked servers, skipping cross-server sync", tmdb_id, title_hint)
            return synced_server_ids
        members = get_library_group_members("plex-1", str(library_id), find_media_type)
        # Keep each member's own library_id (not just server_id) -- see the
        # matching fix/comment in media_server_send.py's
        # sync_render_to_linked_servers() for the real bug this closes
        # (an unscoped find_item_by_external_id() can resolve to the wrong
        # same-tmdb_id item when it exists in more than one library on the
        # same server).
        allowed_servers = {sid: lid for sid, lid in (members or []) if sid != "plex-1"}
        if not allowed_servers:
            logger.debug("[WEBHOOK_SYNC] Plex library %s has no linked Library Group members -- skipping cross-server sync for tmdb_id=%s [%s]", library_id, tmdb_id, title_hint)
            return synced_server_ids

        # image_bytes: the caller's exact bytes (the resend path passes the
        # poster it just re-sent to Plex); otherwise the render cached by tmdb id.
        if image_bytes is None:
            cache_path = _render_cache_path_by_tmdb(media_type, tmdb_id, season_index)
            if not cache_path.exists():
                return synced_server_ids
            image_bytes = cache_path.read_bytes()
            from ..hand_sent import made_with
            template_id, preset_id = made_with(media_type, tmdb_id, season_index, template_id, preset_id)
        from ..media_server import get_server_label

        for client in get_enabled_clients():
            if isinstance(client, PlexClient) or client.server_id not in allowed_servers:
                continue
            item_id = None
            try:
                series_item_id = client.find_item_by_external_id(tmdb_id, tvdb_id, find_media_type, library_id=allowed_servers.get(client.server_id))
                item_id = None
                if series_item_id:
                    item_id = series_item_id if season_index is None else client.find_season_by_index(series_item_id, season_index)
                send_bytes, send_type = image_bytes, "image/jpeg"
                # "Media server" overlay rule: render for this server when it differs from Plex's.
                from ..overlay_refresh import render_for_server
                alt = render_for_server("plex-1", source_rating_key, season_index, client.server_id,
                                        tmdb_id=tmdb_id, media_type=find_media_type)
                if alt:
                    send_bytes, send_type = alt
                if not item_id:
                    # Usually the server hasn't imported the file yet (an upgrade
                    # often gets a new item id there). A follow-up looks again a
                    # few times over the next ~40 minutes; the server's next
                    # library scan also delivers it (auto_generate).
                    what = title_hint if season_index is None else f"{title_hint} season {season_index}"
                    logger.info("[WEBHOOK_SYNC:%s] %s isn't on this server yet -- checking again over the next few minutes", client.server_id, what)
                    send_outcome.add(client.server_id, False, "it doesn't have this title yet; tried again after its next scan")
                    if report is not None:
                        report.setdefault("pending", []).append(get_server_label(client.server_id))
                    _queue_pending_sync(client.server_id, allowed_servers.get(client.server_id), str(library_id), find_media_type,
                                        tmdb_id, tvdb_id, title_hint, year, template_id, preset_id, history_action,
                                        season_index, season_title, send_bytes)
                    continue
                client.upload_image(item_id, ImageType.POSTER, send_bytes, send_type)
                logger.info("[WEBHOOK_SYNC:%s] Synced poster for tmdb_id=%s [%s]%s -> item_id=%s", client.server_id, tmdb_id, title_hint,
                            f" season {season_index}" if season_index is not None else "", item_id)
                from ..overlay_refresh import track_synced_copy
                track_synced_copy("plex-1", source_rating_key, season_index, client.server_id, item_id,
                                  tmdb_id=tmdb_id, media_type=find_media_type,
                                  library_id=allowed_servers.get(client.server_id))
                # Keep the local disk cache/DB row in sync too, so the merged
                # grid (Quirk #65/#67) reflects this without needing a rescan --
                # mirrors media_server_send.py's identical post-upload pattern.
                try:
                    # TV shows/seasons use the TV poster cache (see _cache_poster_after_upload)
                    from .media_server_send import _cache_poster_after_upload
                    _cache_poster_after_upload(item_id, send_bytes, send_type, is_tv=(media_type == "tv-show"))
                except Exception as cache_err:
                    logger.debug("[WEBHOOK_SYNC:%s] Failed to update local cache for item_id=%s: %s", client.server_id, item_id, cache_err)
                try:
                    history_title = title_hint
                    if season_index is not None:
                        _season_label = season_title or ("Specials" if season_index == 0 else f"Season {season_index}")
                        history_title = f"{title_hint} - {_season_label}"
                    db.record_poster_history(
                        rating_key=item_id,
                        library_id=str(library_id or ""),
                        title=history_title,
                        year=year,
                        template_id=template_id,
                        preset_id=preset_id,
                        action=history_action,
                        source=source,
                        poster_data=send_bytes,
                        server_id=client.server_id,
                    )
                except Exception as history_err:
                    logger.debug("[WEBHOOK_SYNC:%s] Failed to record history for item_id=%s: %s", client.server_id, item_id, history_err)
                synced_server_ids.append(client.server_id)
                send_outcome.add(client.server_id, True)
                if report is not None:
                    report.setdefault("sent", []).append(get_server_label(client.server_id))
            except Exception as e:
                send_outcome.add(client.server_id, False, e)
                from ..batch_runs import record_upload_failures
                record_upload_failures([{"server_id": client.server_id, "poster": {"outcome": "failed", "reason": e}}],
                                       item_id or "", str(library_id or ""), title_hint, year, template_id, preset_id, source)
                logger.warning("[WEBHOOK_SYNC:%s] Failed to sync poster for tmdb_id=%s [%s]: %s", client.server_id, tmdb_id, title_hint, e)
    except Exception as e:
        logger.debug("[WEBHOOK_SYNC] _sync_poster_to_other_servers failed for tmdb_id=%s [%s]: %s", tmdb_id, title_hint, e)
    return synced_server_ids
