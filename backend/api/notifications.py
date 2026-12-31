"""
Discord webhook notifications for poster generation events.
"""
import requests
from typing import Optional, List, Dict, Any
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from .. import database as db
from ..config import logger, SECRET_MASK, unmask_list_secrets, redact_secrets

router = APIRouter()


def _stored_notification(field: str):
    """A saved notification setting, unmasked (for the test buttons)."""
    try:
        from .ui_settings import _read_settings
        return getattr(_read_settings().notifications, field, None)
    except Exception:
        return None


class TestWebhookRequest(BaseModel):
    webhook_url: str


class TestAppriseRequest(BaseModel):
    urls: List[str]


class DiscordNotification(BaseModel):
    """Data for a Discord notification"""
    title: str
    year: Optional[int] = None
    template_id: str
    preset_id: str
    library_id: Optional[str] = None
    source: str  # 'batch', 'manual', 'webhook', 'auto_generate'
    action: str  # 'sent_to_plex', 'saved'
    poster_url: Optional[str] = None  # URL to poster image if available
    count: int = 1  # Number of posters (for batch)
    success_count: int = 0
    failed_count: int = 0


def _get_notification_settings() -> Dict[str, Any]:
    """Get notification settings from the database."""
    try:
        ui_settings = db.get_ui_settings()
        if not ui_settings:
            return {}
        return ui_settings.get("notifications", {})
    except Exception as e:
        logger.error(f"[DISCORD] Failed to get notification settings: {e}")
        return {}


def _library_passes_filter(notify_libraries: List[str], library_id: Optional[str]) -> bool:
    """Library filter, group-aware. Settings -> Notifications stores picked
    library groups as "group:<id>"; older installs stored plain library ids,
    which still work. A library passes when its group is picked, or when it
    (or any library in its group) is in the list. Without the group check, a
    send to a group's Jellyfin/Emby library was dropped whenever only its Plex
    library (or the other way round) had been picked."""
    if not notify_libraries or not library_id:
        return True
    wanted = {str(x) for x in notify_libraries}
    if str(library_id) in wanted:
        return True
    try:
        ui_settings = db.get_ui_settings() or {}
        for group in ui_settings.get("libraryGroups", []) or []:
            ids = {str(m.get("libraryId")) for m in group.get("members", []) or []}
            if str(library_id) not in ids:
                continue
            if f"group:{group.get('id')}" in wanted or ids & wanted:
                return True
    except Exception:
        pass
    return False


def _should_notify_apprise(source: str, library_id: Optional[str] = None) -> bool:
    """Check if an Apprise notification should be sent."""
    settings = _get_notification_settings()

    if not settings.get("appriseEnabled", False):
        return False

    if not settings.get("appriseUrls"):
        return False

    source_map = {
        "batch": "appriseNotifyBatch",
        "manual": "appriseNotifyManual",
        "webhook": "appriseNotifyWebhook",
        "auto_generate": "appriseNotifyAutoGenerate",
        "media_mirror": "appriseNotifyMediaMirror",
        "mediux_follow": "appriseNotifyMediuxFollow",
        "overlay_refresh": "appriseNotifyOverlayRefresh",
        "app_update": "appriseNotifyAppUpdates",
    }

    setting_key = source_map.get(source)
    if setting_key and not settings.get(setting_key, True):
        return False

    # Check library filter
    if not _library_passes_filter(settings.get("appriseNotifyLibraries", []), library_id):
        return False

    return True


def _should_notify(source: str, library_id: Optional[str] = None) -> bool:
    """
    Check if a notification should be sent based on settings.

    Args:
        source: The source of the notification ('batch', 'manual', 'webhook', 'auto_generate')
        library_id: The library ID (optional)

    Returns:
        True if notification should be sent, False otherwise
    """
    settings = _get_notification_settings()

    if not settings.get("discordEnabled", False):
        return False

    if not settings.get("discordWebhookUrl"):
        return False

    # Check source type
    source_map = {
        "batch": "discordNotifyBatch",
        "manual": "discordNotifyManual",
        "webhook": "discordNotifyWebhook",
        "auto_generate": "discordNotifyAutoGenerate",
        "media_mirror": "discordNotifyMediaMirror",
        "mediux_follow": "discordNotifyMediuxFollow",
        "overlay_refresh": "discordNotifyOverlayRefresh",
        "app_update": "discordNotifyAppUpdates",
    }

    setting_key = source_map.get(source)
    if setting_key and not settings.get(setting_key, True):
        return False

    # Check library filter
    if not _library_passes_filter(settings.get("discordNotifyLibraries", []), library_id):
        return False

    return True


def _get_library_name(library_id: Optional[str]) -> str:
    """Get display name for a library. Checks Plex's own libraryMappings/
    tvShowLibraryMappings first (unchanged, original behavior), then falls
    back to scanning libraryGroups for ANY member whose libraryId matches --
    needed because a Jellyfin/Emby-only library (Phase 8a) has no Plex
    mapping entry at all, so without this a Jellyfin/Emby manual-send or
    sync notification showed a raw library id/GUID instead of a real name.
    Doesn't need server_id/media_type to disambiguate -- a Plex library_id
    (short digits) and a Jellyfin/Emby one (a GUID) don't realistically
    collide, the same reasoning this app's db.get_cached_movies() docstring
    already established for not needing server-scoped lookups elsewhere."""
    if not library_id:
        return "Unknown Library"

    try:
        ui_settings = db.get_ui_settings()
        if not ui_settings:
            return library_id

        plex_settings = ui_settings.get("plex", {})

        # Check movie libraries
        for mapping in plex_settings.get("libraryMappings", []):
            if mapping.get("id") == library_id:
                return mapping.get("displayName") or mapping.get("title") or library_id

        # Check TV libraries
        for mapping in plex_settings.get("tvShowLibraryMappings", []):
            if mapping.get("id") == library_id:
                return mapping.get("displayName") or mapping.get("title") or library_id

        # Fall back to a Jellyfin/Emby-only Library Group member (no Plex side
        # to have a mapping entry for at all). Group name first, then the
        # member's own library name -- the same priority the UI (History,
        # Local Assets, search) and backup folders use, so a library is called
        # the same thing everywhere.
        for group in ui_settings.get("libraryGroups", []) or []:
            for member in group.get("members", []) or []:
                if str(member.get("libraryId")) == str(library_id):
                    return group.get("name") or member.get("libraryName") or library_id

        return library_id
    except Exception:
        return library_id


def _get_source_emoji(source: str) -> str:
    """Get emoji for notification source."""
    return {
        "batch": "\U0001F4E6",  # Package
        "manual": "\U0001F3A8",  # Artist palette
        "webhook": "\U0001F517",  # Link
        "auto_generate": "\U0001F504",  # Arrows
        "media_mirror": "\U0001FA9E",  # Mirror
        "overlay_refresh": "\U0001F501",  # Repeat
    }.get(source, "\U0001F3AC")  # Clapper board default


def _get_source_label(source: str) -> str:
    """Get readable label for notification source."""
    return {
        "batch": "Batch Edit",
        "manual": "Manual Send",
        "webhook": "Webhook",
        "auto_generate": "Auto-Generate",
        "media_mirror": "Media Mirror",
        "overlay_refresh": "Overlay check",
        "mediux_first": "MediUX",
    }.get(source, source)


# Embed colour per source, used when everything went fine. Failures always
# switch to orange (partial) or red (all failed).
_SOURCE_COLORS = {
    "manual": 0x9B7CFF,
    "webhook": 0x4DA3FF,
    "auto_generate": 0x3DD6B7,
    "batch": 0xF5C542,
    "media_mirror": 0x5EC8E5,
    "overlay_refresh": 0x3DD6B7,
}
_OK, _WARN, _FAIL = 0x3DD6B7, 0xFFA502, 0xFF4757


def _status_color(source: str, success_count: int = 1, failed_count: int = 0) -> int:
    if failed_count > 0 and success_count == 0:
        return _FAIL
    if failed_count > 0:
        return _WARN
    return _SOURCE_COLORS.get(source, _OK)


def _footer(extra: str = "") -> Dict[str, str]:
    """Footer shared by every Discord embed: "Simposter v1.2.3" plus an optional hint."""
    try:
        from .version_info import get_current_version
        version = get_current_version()
    except Exception:
        version = ""
    text = f"Simposter {version}".strip()
    return {"text": f"{text} · {extra}" if extra else text}


def _payload(embed: Dict[str, Any]) -> Dict[str, Any]:
    """Body for a new webhook message. Only for POST: a PATCH edit must not
    carry `username`."""
    return {"username": "Simposter", "embeds": [embed]}


def _bullets(items: List[str], limit: int = 15) -> str:
    shown = [f"• {t}" for t in items[:limit]]
    if len(items) > limit:
        shown.append(f"...and {len(items) - limit} more")
    return "\n".join(shown)


def _lib_groups(items: List[Any]) -> List[tuple]:
    """[(library or None, [text, ...]), ...] in first-seen order; lines whose
    library isn't known come last."""
    from ..notify_lines import library_of
    groups: List[tuple] = []
    index: Dict[Any, int] = {}
    for it in items:
        lib = library_of(it)
        if lib not in index:
            index[lib] = len(groups)
            groups.append((lib, []))
        groups[index[lib]][1].append(str(it))
    return sorted(groups, key=lambda g: g[0] is None)


def _has_libraries(items: List[Any]) -> bool:
    from ..notify_lines import library_of
    return any(library_of(i) for i in items)


_OTHER_LIBRARY = "Other"


def _lib_bullets(items: List[Any], limit: int = 15, max_len: int = 1024) -> str:
    """Discord list: a bold library heading over each library's bullets, or
    plain bullets when no line knows its library. Cut at whole lines to fit
    ``max_len`` (an embed field holds 1024 characters), ending "...and N more"."""
    items = list(items)
    named = _has_libraries(items)
    out: List[str] = []
    shown = 0
    for lib, texts in _lib_groups(items):
        if shown >= limit:
            break
        if named:
            out.append(f"**{lib or _OTHER_LIBRARY}**")
        for t in texts:
            if shown >= limit:
                break
            out.append(f"• {t}")
            shown += 1
    rest = len(items) - shown

    def _text() -> str:
        return "\n".join(out + ([f"...and {rest} more"] if rest > 0 else []))

    while out and len(_text()) > max_len:
        if out.pop().startswith("• "):
            rest += 1
        while out and not out[-1].startswith("• "):
            out.pop()   # a heading left with nothing under it
    return _text()[:max_len]


def _lib_text(items: List[Any], limit: int = 20, one_per_line: bool = False) -> tuple:
    """Plain-text list for Apprise: (text, on_own_lines). One "Library: a, b"
    line per library, or one comma list when no line knows its library. With
    ``one_per_line`` (lines that hold commas themselves), each item gets its
    own "- " line under a "Library:" line."""
    items = list(items)
    named = _has_libraries(items)
    if one_per_line:
        out: List[str] = []
        shown = 0
        for lib, texts in _lib_groups(items):
            if shown >= limit:
                break
            if named:
                out.append(f"{lib or _OTHER_LIBRARY}:")
            for t in texts[:limit - shown]:
                out.append(f"- {t}")
                shown += 1
        if len(items) > shown:
            out.append(f"...and {len(items) - shown} more")
        return "\n".join(out), True
    if not named:
        return _title_list([str(i) for i in items], limit), False
    return "\n".join(f"{lib or _OTHER_LIBRARY}: {_title_list(texts, limit)}"
                     for lib, texts in _lib_groups(items)), True


def _action_sentence(action: str, asset_type: str, server_id: Optional[str],
                     synced_server_ids: Optional[List[str]], source: str = "") -> str:
    """One readable line for a single send: "Poster sent to Plex, Jellyfin"."""
    parts = [p for p in (asset_type or "poster").split("+") if p]
    names = {"poster": "Poster", "logo": "Logo", "backdrop": "Backdrop",
             "square_art": "Square art", "thumb_art": "Thumb art"}
    noun = " and ".join(names.get(p, p) for p in parts) or "Poster"
    servers = _get_servers_label(action, server_id, synced_server_ids)
    if action == "overlay_only_sent" and source in ("mediux_first", "mediux_follow"):
        # MediUX's own poster went up with the overlays on it.
        return "MediUX poster with overlays sent" + (f" to {servers}" if servers else "")
    if action == "overlay_only_sent":
        return f"Overlays applied on {servers}" if servers else "Overlays applied"
    if action == "resent_to_plex":
        return f"{noun} re-sent to {servers}" if servers else f"{noun} re-sent"
    if action in ("sent_to_plex", "sent_to_media_server"):
        return f"{noun} sent to {servers}" if servers else f"{noun} sent"
    return f"{noun} saved in Simposter"


def _get_action_text(action: str, server_id: Optional[str] = None) -> str:
    """Human-readable label for a notification's "Action" field/line,
    server-aware. Consolidates what used to be 3 independently-duplicated
    ternaries (native Discord, Discord-via-Apprise, plain-text Apprise) that
    only ever distinguished "sent_to_plex" from everything else -- silently
    collapsing "sent_to_media_server" (the real Jellyfin/Emby sync action,
    see record_poster_history() call sites in media_server_send.py/webhooks.py)
    and "resent_to_plex" into the same misleading "Saved locally" text. One
    source of truth now, matching get_server_label()'s own "can't drift"
    reasoning (registry.py) -- extend HERE if a new action string is ever
    added, not by re-copying a ternary a 4th time."""
    if action == "sent_to_plex":
        return "Sent to Plex"
    if action == "resent_to_plex":
        return "Resent to Plex"
    if action == "sent_to_media_server":
        if server_id:
            from ..media_server import get_server_label
            return f"Sent to {get_server_label(server_id)}"
        return "Sent to media server"
    if action == "overlay_only_sent":
        # Poster modes: overlays drawn on another app's poster (backend/overlay_only.py).
        return "Overlays applied"
    return "Saved locally"


def _get_asset_type_label(asset_type: str) -> Optional[str]:
    """Readable label for a non-poster asset type, matching this app's own
    established emoji convention (see CLAUDE.md's Emoji Usage Convention) so a
    notification reads consistently with the rest of the UI. Returns None for
    "poster" (the default) so existing poster notifications are unchanged --
    no "Asset" field is added to the embed/body unless something OTHER than a
    poster was sent, which is the whole point of this field existing."""
    labels = {
        "poster": "\U0001F3AC Poster",
        "logo": "\U0001F5BC️ Logo",
        "backdrop": "\U0001F39E️ Backdrop",
        "square_art": "\U0001F533 Square Art",
        "thumb_art": "\U0001F304 Thumb Art",
    }
    # A combined send ("poster+logo") lists every asset, poster included.
    parts = [p for p in (asset_type or "poster").split("+") if p]
    if parts == ["poster"]:
        return None
    if len(parts) == 1:
        return labels.get(parts[0])
    return " + ".join(labels.get(p, p) for p in parts)


def _get_synced_servers_label(synced_server_ids: Optional[List[str]]) -> Optional[str]:
    """Readable "Also synced to: X, Y" value for a notification that ALSO
    pushed to one or more linked Jellyfin/Emby servers alongside its primary
    action (a manual Plex send with a linked library, a webhook/batch run
    whose cross-server sync -- webhooks.py's _sync_poster_to_other_servers()
    or media_server_send.py's sync_render_to_linked_servers() -- reached a
    linked server too). Returns None (no field/line added at all) when the
    list is empty, matching _get_asset_type_label()'s own "only add the field
    when something non-default happened" convention. Deliberately excludes
    'plex-1' -- a Plex delivery already has its own "Action: Sent to Plex"/
    "Resent to Plex" text; this field exists only to surface the servers a
    primary action's own action/server_id can't already express (which is
    always exactly one), not to restate Plex a second time."""
    if not synced_server_ids:
        return None
    from ..media_server import get_server_label
    seen = []
    for sid in synced_server_ids:
        if sid and sid != "plex-1" and sid not in seen:
            seen.append(sid)
    if not seen:
        return None
    return ", ".join(get_server_label(sid) for sid in seen)


def _get_preset_label(template_id: Optional[str], preset_id: Optional[str]) -> str:
    """The preset's display name (falls back to its id, then the template)."""
    if preset_id:
        if template_id:
            try:
                preset = db.get_preset(template_id, preset_id)
                if preset and preset.get("name"):
                    return str(preset["name"])
            except Exception:
                pass
        return str(preset_id)
    return template_id or "N/A"


def _get_servers_label(action: str, server_id: Optional[str], synced_server_ids: Optional[List[str]]) -> Optional[str]:
    """Every server this notification's poster reached: the primary send's
    server (Plex for sent/resent_to_plex, `server_id` for a media-server
    send) followed by any linked servers it was also synced to."""
    ids: List[str] = []
    if action in ("sent_to_plex", "resent_to_plex"):
        ids.append("plex-1")
    elif action in ("sent_to_media_server", "overlay_only_sent") and server_id:
        ids.append(server_id)
    for sid in synced_server_ids or []:
        if sid and sid not in ids:
            ids.append(sid)
    if not ids:
        return None
    from ..media_server import get_server_label
    return ", ".join(get_server_label(sid) for sid in ids)


def _get_short_action(action: str) -> str:
    if action == "resent_to_plex":
        return "Resent"
    if action in ("sent_to_plex", "sent_to_media_server"):
        return "Sent"
    if action == "overlay_only_sent":
        return "Overlays applied"
    return "Saved locally"


def _summary_fields(
    library_id: Optional[str],
    template_id: Optional[str],
    preset_id: Optional[str],
    action: str,
    server_id: Optional[str],
    synced_server_ids: Optional[List[str]],
    asset_type: str = "poster",
) -> List[tuple]:
    """(name, value) pairs shared by every notification layout:
    Library / Preset / Action(s) / Servers (+ Asset for non-poster sends)."""
    fields = [("Library", _get_library_name(library_id))]
    # Logo/backdrop sends aren't rendered from a preset -- leave the field out
    # rather than showing "N/A".
    if preset_id or template_id:
        fields.append(("Preset", _get_preset_label(template_id, preset_id)))
    fields.append(("Action", _get_short_action(action)))
    servers = _get_servers_label(action, server_id, synced_server_ids)
    if servers:
        fields.append(("Servers", servers))
    asset_label = _get_asset_type_label(asset_type)
    if asset_label:
        fields.append(("Asset", asset_label))
    return fields


def _send_discord_single(
    title: str,
    year: Optional[int] = None,
    template_id: str = "",
    preset_id: str = "",
    library_id: Optional[str] = None,
    source: str = "manual",
    action: str = "sent_to_plex",
    poster_url: Optional[str] = None,
    poster_data: Optional[bytes] = None,
    count: int = 1,
    success_count: int = 0,
    failed_count: int = 0,
    asset_type: str = "poster",
    server_id: Optional[str] = None,
    synced_server_ids: Optional[List[str]] = None,
    reason: Optional[str] = None,
) -> bool:
    """
    Send a Discord webhook notification for poster generation.

    Args:
        poster_data: Optional bytes of the poster image to attach directly to Discord
        synced_server_ids: Linked Jellyfin/Emby server_ids ALSO reached this run
            (webhook/batch cross-server sync), on top of whatever `action` already
            says -- see _get_synced_servers_label()'s own docstring.

    Returns:
        True if notification was sent successfully, False otherwise
    """
    if not _should_notify(source, library_id):
        logger.debug(f"[DISCORD] Notification skipped (disabled or filtered): source={source}, library={library_id}")
        return False

    settings = _get_notification_settings()
    webhook_url = settings.get("discordWebhookUrl", "")

    if not webhook_url:
        return False

    try:
        embed = _build_notification_embed(
            title, year, template_id, library_id, source, action, count,
            success_count, failed_count, poster_data=poster_data, asset_type=asset_type,
            server_id=server_id, synced_server_ids=synced_server_ids, preset_id=preset_id, reason=reason,
        )
        if not poster_data and poster_url:
            embed["thumbnail"] = {"url": poster_url}

        # Send with or without file attachment
        if poster_data:
            # Use multipart/form-data to include the image
            import json
            files = {
                "file": ("poster.jpg", poster_data, "image/jpeg")
            }
            payload_json = json.dumps(_payload(embed))
            response = requests.post(
                webhook_url,
                data={"payload_json": payload_json},
                files=files,
                timeout=15
            )
        else:
            # Simple JSON request without file
            payload = _payload(embed)
            response = requests.post(
                webhook_url,
                json=payload,
                timeout=10
            )

        if response.status_code in (200, 204):
            logger.info(f"[DISCORD] Notification sent: {title} ({source})")
            return True
        else:
            logger.warning(f"[DISCORD] Failed to send notification: HTTP {response.status_code}")
            return False

    except Exception as e:
        logger.error(f"[DISCORD] Error sending notification: {e}")
        return False


def _resolve_discord_webhook_url(apprise_url: str) -> Optional[str]:
    """
    Convert an Apprise URL to a raw Discord webhook URL if it is a Discord URL.
    Handles both:
      - Raw webhook: https://discord.com/api/webhooks/...
      - Apprise scheme: discord://webhook_id/webhook_token
    Returns the HTTPS webhook URL, or None if not a Discord URL.
    """
    import re
    url = apprise_url.strip()
    if url.startswith("https://discord.com/api/webhooks/"):
        return url
    if url.startswith("https://discordapp.com/api/webhooks/"):
        return url
    # Apprise discord:// or discords:// (TTS variant) scheme
    m = re.match(r"^discords?://([^/]+)/(.+)$", url, re.IGNORECASE)
    if m:
        webhook_id, webhook_token = m.group(1), m.group(2)
        # Strip any trailing Apprise options (e.g. ?tts=yes)
        webhook_token = webhook_token.split("?")[0].rstrip("/")
        return f"https://discord.com/api/webhooks/{webhook_id}/{webhook_token}"
    return None


def _build_notification_embed(
    title: str,
    year: Optional[int],
    template_id: str,
    library_id: Optional[str],
    source: str,
    action: str,
    count: int,
    success_count: int,
    failed_count: int,
    poster_data: Optional[bytes] = None,
    asset_type: str = "poster",
    server_id: Optional[str] = None,
    synced_server_ids: Optional[List[str]] = None,
    preset_id: Optional[str] = None,
    reason: Optional[str] = None,
) -> dict:
    """Build a Discord embed dict, shared by the native Discord and Apprise Discord paths."""
    emoji = _get_source_emoji(source)
    source_label = _get_source_label(source)
    color = _status_color(source, success_count, failed_count)

    if count > 1:
        description = f"**{success_count}** posters generated successfully"
        if failed_count > 0:
            description += f"\n**{failed_count}** failed"
        embed = {
            "title": f"{emoji} {source_label} Complete",
            "description": description,
            "color": color,
            "fields": [
                {"name": name, "value": value, "inline": True}
                for name, value in _summary_fields(library_id, template_id, preset_id, action, server_id, synced_server_ids, asset_type)
            ],
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat(),
        }
        if poster_data:
            embed["thumbnail"] = {"url": "attachment://poster.jpg"}
        return embed

    # One title: source on the author line, the title itself as the heading,
    # what happened as a sentence, and the poster shown large.
    year_str = f" ({year})" if year else ""
    fields = [("Library", _get_library_name(library_id))]
    if preset_id or template_id:
        fields.append(("Preset", _get_preset_label(template_id, preset_id)))
    asset_label = _get_asset_type_label(asset_type)
    if asset_label:
        fields.append(("Asset", asset_label))
    # Why it was sent (v1.9.81): "Radarr: movie file upgraded", "Sonarr: new episode S02E03"...
    description = _action_sentence(action, asset_type, server_id, synced_server_ids, source)
    if reason:
        description += f"\n**Why:** {reason}"
    embed = {
        "author": {"name": f"{emoji} {source_label}"},
        "title": f"{title}{year_str}",
        "description": description,
        "color": color,
        "fields": [{"name": n, "value": v, "inline": True} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }
    if poster_data:
        # A small picture beside the text (v1.9.68): the large one filled the channel.
        embed["thumbnail"] = {"url": "attachment://poster.jpg"}
    return embed


def _send_apprise_single(
    title: str,
    year: Optional[int] = None,
    template_id: str = "",
    preset_id: str = "",
    library_id: Optional[str] = None,
    source: str = "manual",
    action: str = "sent_to_plex",
    count: int = 1,
    success_count: int = 0,
    failed_count: int = 0,
    poster_data: Optional[bytes] = None,
    asset_type: str = "poster",
    server_id: Optional[str] = None,
    synced_server_ids: Optional[List[str]] = None,
    reason: Optional[str] = None,
) -> bool:
    """
    Send an Apprise notification for poster generation events.
    Discord webhook URLs (raw or apprise scheme) receive rich embeds identical to
    the native Discord integration. All other URLs go through Apprise as plain text.
    """
    if not _should_notify_apprise(source, library_id):
        logger.debug(f"[APPRISE] Notification skipped (disabled or filtered): source={source}")
        return False

    settings = _get_notification_settings()
    urls = settings.get("appriseUrls", [])
    if not urls:
        return False

    emoji = _get_source_emoji(source)
    source_label = _get_source_label(source)
    library_name = _get_library_name(library_id)
    action_text = _get_action_text(action, server_id)

    discord_urls: List[str] = []
    other_urls: List[str] = []
    for url in urls:
        if not url.strip():
            continue
        discord_webhook = _resolve_discord_webhook_url(url)
        if discord_webhook:
            discord_urls.append(discord_webhook)
        else:
            other_urls.append(url.strip())

    overall_ok = True

    # --- Discord URLs: send rich embed directly ---
    if discord_urls:
        import json as _json
        embed = _build_notification_embed(
            title=title, year=year, template_id=template_id,
            library_id=library_id, source=source, action=action,
            count=count, success_count=success_count, failed_count=failed_count,
            poster_data=poster_data, asset_type=asset_type, server_id=server_id,
            synced_server_ids=synced_server_ids, preset_id=preset_id, reason=reason,
        )
        for webhook_url in discord_urls:
            try:
                if poster_data:
                    files = {"file": ("poster.jpg", poster_data, "image/jpeg")}
                    resp = requests.post(
                        webhook_url,
                        data={"payload_json": _json.dumps(_payload(embed))},
                        files=files,
                        timeout=15,
                    )
                else:
                    resp = requests.post(
                        webhook_url,
                        json=_payload(embed),
                        timeout=10,
                    )
                if resp.status_code in (200, 204):
                    logger.info(f"[APPRISE] Discord embed sent: {title} ({source})")
                else:
                    logger.warning(f"[APPRISE] Discord embed failed: HTTP {resp.status_code}")
                    overall_ok = False
            except Exception as e:
                logger.error(f"[APPRISE] Discord embed error: {e}")
                overall_ok = False

    # --- Other URLs: plain text via Apprise ---
    if other_urls:
        try:
            import apprise
            ap = apprise.Apprise()
            for url in other_urls:
                ap.add(url)

            if len(ap) > 0:
                notify_title = f"{emoji} Simposter - {source_label} Complete"
                if count > 1:
                    body = f"{success_count} posters generated successfully"
                    if failed_count > 0:
                        body += f"\n{failed_count} failed"
                else:
                    year_str = f" ({year})" if year else ""
                    body = f"{title}{year_str}"
                    if reason:
                        body += f"\nWhy: {reason}"
                for name, value in _summary_fields(library_id, template_id, preset_id, action, server_id, synced_server_ids, asset_type):
                    body += f"\n{name}: {value}"

                result = ap.notify(title=notify_title, body=body)
                if result:
                    logger.info(f"[APPRISE] Notification sent: {title} ({source})")
                else:
                    logger.warning(f"[APPRISE] One or more Apprise services failed")
                    overall_ok = False
        except ImportError:
            logger.error("[APPRISE] apprise library not installed, add 'apprise' to requirements.txt")
            overall_ok = False
        except Exception as e:
            logger.error(f"[APPRISE] Error sending notification: {e}")
            overall_ok = False

    return overall_ok


_MIRROR_ASSET_LABELS = [
    ("poster", "Posters"),
    ("logo", "Logos"),
    ("backdrop", "Backdrops"),
    ("square_art", "Square Art"),
    ("thumb_art", "Thumb Art"),
]


def _mirror_count_lines(counts: Dict[str, Dict[str, int]], prefix: str = "") -> List[tuple]:
    """("Posters", "3/40 copied (37 unchanged)") pairs, one per asset type that
    the run actually checked."""
    lines = []
    for key, label in _MIRROR_ASSET_LABELS:
        c = counts.get(key)
        if not c or not c.get("total"):
            continue
        value = f"{c.get('copied', 0)}/{c['total']} copied"
        extras = []
        if c.get("unchanged"):
            extras.append(f"{c['unchanged']} unchanged")
        if c.get("failed"):
            extras.append(f"{c['failed']} failed")
        if extras:
            value += f" ({', '.join(extras)})"
        lines.append((f"{prefix}{label}" if not prefix else f"{prefix}{label.lower()}", value))
    return lines


def send_media_mirror_notification(
    group_name: str,
    library_id: Optional[str],
    source_server_id: Optional[str],
    target_server_ids: List[str],
    asset_counts: Dict[str, Dict[str, int]],
    collection_counts: Dict[str, Dict[str, int]],
    totals: Dict[str, int],
    scheduled: bool = False,
    error: Optional[str] = None,
) -> None:
    """Run summary for a Media Mirror run (Quirk #151): which servers, and per
    asset type how many items were copied out of how many the source had.
    Sent to Discord and/or Apprise, controlled by their own "Media Mirror"
    toggles in Settings -> Notifications plus the usual library filter.

    A scheduled run that copied nothing and had no failures is not announced
    -- a nightly "nothing changed" message would just be noise. A manual run
    always is, and a failed run always is."""
    nothing_happened = not error and not totals.get("updated") and not totals.get("failed")
    if scheduled and nothing_happened:
        logger.debug("[MIRROR] Scheduled run changed nothing -- no notification")
        return

    send_discord = _should_notify("media_mirror", library_id)
    send_apprise = _should_notify_apprise("media_mirror", library_id)
    if not send_discord and not send_apprise:
        return

    from ..media_server import get_server_label
    group_label = group_name or _get_library_name(library_id)
    servers = None
    if source_server_id:
        targets = ", ".join(get_server_label(t) for t in target_server_ids) or "none"
        servers = f"{get_server_label(source_server_id)} → {targets}"

    fields: List[tuple] = [("Library", group_label)]
    if servers:
        fields.append(("Servers", servers))
    if error:
        description = f"Run failed: {error}"
        color = 0xFF4757
    else:
        fields.extend(_mirror_count_lines(asset_counts))
        fields.extend(_mirror_count_lines(collection_counts, prefix="Collection "))
        if totals.get("unmapped"):
            fields.append(("Unmapped", f"{totals['unmapped']} item(s) not found on a target"))
        if totals.get("failed"):
            description = f"Run finished with {totals['failed']} failed item(s)"
            color = 0xFFA502
        elif totals.get("updated"):
            description = f"Run successful: {totals['updated']} of {totals.get('checked', 0)} item(s) updated"
            color = 0x3DD6B7
        else:
            description = f"Run successful, nothing changed ({totals.get('checked', 0)} item(s) checked)"
            color = 0x3DD6B7

    title = f"\U0001FA9E {'Scheduled ' if scheduled else ''}Media Mirror Complete"
    embed = {
        "title": title,
        "description": description,
        "color": color,
        "fields": [{"name": n, "value": v, "inline": True} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }

    settings = _get_notification_settings()
    if send_discord:
        try:
            resp = requests.post(settings.get("discordWebhookUrl", ""), json=_payload(embed), timeout=10)
            if resp.status_code not in (200, 204):
                logger.warning("[DISCORD] Media Mirror notification failed: HTTP %s", resp.status_code)
        except Exception as e:
            logger.error("[DISCORD] Media Mirror notification error: %s", e)

    if send_apprise:
        other_urls: List[str] = []
        for url in settings.get("appriseUrls", []) or []:
            if not url.strip():
                continue
            discord_webhook = _resolve_discord_webhook_url(url)
            if discord_webhook:
                try:
                    resp = requests.post(discord_webhook, json=_payload(embed), timeout=10)
                    if resp.status_code not in (200, 204):
                        logger.warning("[APPRISE] Media Mirror Discord embed failed: HTTP %s", resp.status_code)
                except Exception as e:
                    logger.error("[APPRISE] Media Mirror Discord embed error: %s", e)
            else:
                other_urls.append(url.strip())
        if other_urls:
            try:
                import apprise
                ap = apprise.Apprise()
                for url in other_urls:
                    ap.add(url)
                body = description + "".join(f"\n{n}: {v}" for n, v in fields)
                if len(ap) > 0 and not ap.notify(title=f"{title} - Simposter", body=body):
                    logger.warning("[APPRISE] One or more Apprise services failed (Media Mirror)")
            except Exception as e:
                logger.error("[APPRISE] Media Mirror notification error: %s", e)



def _strip_emoji(text: str) -> str:
    """Drop a leading emoji from a field name for plain-text Apprise bodies."""
    i = 0
    while i < len(text) and (ord(text[i]) > 0x2000 or text[i] == " "):
        i += 1
    return text[i:] or text


def _title_list(titles: List[str], limit: int = 15) -> str:
    shown = ", ".join(titles[:limit])
    return shown + (f" and {len(titles) - limit} more" if len(titles) > limit else "")


def send_mediux_first_notification(sent: List[str], templated: List[str], errors: List[str]) -> None:
    """One summary for MediUX first's sends (backend/mediux_first.py): pieces
    filled or upgraded from MediUX, and pieces made with the template because no
    ranked creator has them. Uses the "MediUX following" toggles."""
    if not sent and not templated:
        return
    fields: List[tuple] = []
    if sent:
        fields.append(("\U0001F3A8 From MediUX", sent))
    if templated:
        fields.append(("\U0001F9E9 Made with your design (none of your creators has it yet)", templated))
    if errors:
        fields.append(("\u26A0\uFE0F Problems", f"{len(errors)} (see the log)"))
    parts = []
    if sent:
        parts.append(f"{len(sent)} from MediUX")
    if templated:
        parts.append(f"{len(templated)} with your design")
    _send_summary("mediux_follow", "\U0001F3C6 MediUX", ", ".join(parts), fields, bool(errors))


def _send_summary(toggle: str, title: str, description: str, fields: List[tuple], warn: bool) -> None:
    """A titled summary to Discord and Apprise (Discord URLs in Apprise get the embed).
    A field value may be a list of titles: Discord shows it as bullets, plain
    Apprise as a comma list."""
    send_discord = _should_notify(toggle)
    send_apprise = _should_notify_apprise(toggle)
    if not send_discord and not send_apprise:
        return

    def _embed_value(v: Any) -> str:
        return _lib_bullets(v) if isinstance(v, list) else str(v)[:1024]

    def _text_field(n: str, v: Any) -> str:
        if not isinstance(v, list):
            return f"\n{_strip_emoji(n)}: {v}"
        text, own_lines = _lib_text(v, 20, one_per_line=_has_libraries(v))
        return f"\n{_strip_emoji(n)}:" + ("\n" if own_lines else " ") + text

    embed = {
        "title": title,
        "description": description,
        "color": _WARN if warn else _OK,
        "fields": [{"name": n, "value": _embed_value(v), "inline": False} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }
    settings = _get_notification_settings()
    if send_discord:
        try:
            resp = requests.post(settings.get("discordWebhookUrl", ""), json=_payload(embed), timeout=10)
            if resp.status_code not in (200, 204):
                logger.warning("[DISCORD] %s notification failed: HTTP %s", title, resp.status_code)
        except Exception as e:
            logger.error("[DISCORD] %s notification error: %s", title, e)
    if send_apprise:
        other_urls: List[str] = []
        for url in settings.get("appriseUrls", []) or []:
            if not url.strip():
                continue
            discord_webhook = _resolve_discord_webhook_url(url)
            if discord_webhook:
                try:
                    resp = requests.post(discord_webhook, json=_payload(embed), timeout=10)
                    if resp.status_code not in (200, 204):
                        logger.warning("[APPRISE] %s Discord embed failed: HTTP %s", title, resp.status_code)
                except Exception as e:
                    logger.error("[APPRISE] %s Discord embed error: %s", title, e)
            else:
                other_urls.append(url.strip())
        if other_urls:
            try:
                import apprise
                ap = apprise.Apprise()
                for url in other_urls:
                    ap.add(url)
                body = description + "".join(_text_field(n, v) for n, v in fields)
                if len(ap) > 0 and not ap.notify(title=f"{title} - Simposter", body=body):
                    logger.warning("[APPRISE] One or more Apprise services failed (%s)", title)
            except Exception as e:
                logger.error("[APPRISE] %s notification error: %s", title, e)


def send_mediux_follow_notification(updated: List[str], gone: List[str], errors: List[str],
                                    full: bool = False) -> None:
    """One summary per MediUX follow check that changed something
    (backend/mediux_follow.py): titles whose followed art was updated, and
    pieces the creator removed. Controlled by the "MediUX following" toggles
    in Settings -> Notifications. The library filter doesn't apply (a run
    covers every library)."""
    if not updated and not gone:
        return
    fields: List[tuple] = []
    if updated:
        fields.append(("\U0001F3A8 Updated", updated))
    if gone:
        fields.append(("\U0001F5D1\uFE0F Removed by the creator", gone))
    if errors:
        fields.append(("\u26A0\uFE0F Problems", f"{len(errors)} (see the log)"))
    description = f"{len(updated)} title(s) got the creator's new art" if updated else "No new art"
    title = "\U0001F517 MediUX Following" + (" (weekly check)" if full else "")
    _send_summary("mediux_follow", title, description, fields, bool(errors))


def send_title_card_notification(show: str, episodes: List[str], servers: List[str], reason: str,
                                 card: Optional[bytes] = None, creator: str = "",
                                 library: Optional[str] = None) -> None:
    """Title cards sent on their own (a new episode, or Sonarr replaced an
    episode's file), v1.9.68: "Title card for Dig (2026) S01E09 sent", with
    the card as a small picture. "MediUX following" toggles. Never raises."""
    try:
        send_discord = _should_notify("mediux_follow")
        send_apprise = _should_notify_apprise("mediux_follow")
        if not episodes or (not send_discord and not send_apprise):
            return
        shown = ", ".join(episodes[:6]) + (f" and {len(episodes) - 6} more" if len(episodes) > 6 else "")
        many = len(episodes) != 1
        title = f"Title card{'s' if many else ''} for {show} {shown} sent"
        why = {"again": f"Sonarr replaced the file{'s' if many else ''}, so the card{'s were' if many else ' was'} sent again.",
               "new_episode": f"New episode{'s' if many else ''} on your server."}.get(reason, "")
        fields = []
        if library:
            fields.append(("Library", library))
        if creator:
            try:
                from ..mediux_ranking import creator_label
                creator = creator_label(creator) or creator
            except Exception:
                pass
            fields.append(("Creator", creator))
        if servers:
            fields.append(("Sent to", " + ".join(_server_names(servers))))
        embed = {
            "author": {"name": "\U0001F517 MediUX Following"},
            "title": title[:256],
            "description": why,
            "color": _OK,
            "fields": [{"name": n, "value": str(v)[:1024], "inline": True} for n, v in fields],
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat(),
        }
        settings = _get_notification_settings()
        if send_discord and settings.get("discordWebhookUrl"):
            try:
                if not _post_embed(settings["discordWebhookUrl"], embed, card):
                    logger.warning("[DISCORD] Title card notification failed")
            except Exception as e:
                logger.error("[DISCORD] Title card notification error: %s", e)
        if send_apprise:
            other: List[str] = []
            for url in settings.get("appriseUrls", []) or []:
                if not url.strip():
                    continue
                hook = _resolve_discord_webhook_url(url)
                if hook:
                    try:
                        _post_embed(hook, embed, card)
                    except Exception as e:
                        logger.error("[APPRISE] Title card Discord embed error: %s", e)
                else:
                    other.append(url.strip())
            if other:
                import apprise
                ap = apprise.Apprise()
                for url in other:
                    ap.add(url)
                body = why + "".join(f"\n{n}: {v}" for n, v in fields)
                if len(ap) > 0:
                    ap.notify(title=f"{title} - Simposter", body=body)
    except Exception as e:
        logger.debug("[NOTIFY] Title card notification failed: %s", e)


def _server_names(server_ids: List[str]) -> List[str]:
    from ..media_server import get_server_label
    out = []
    for sid in server_ids:
        try:
            out.append(get_server_label(sid))
        except Exception:
            out.append(sid)
    return out


def send_mediux_boxset_notification(applied: List[str]) -> None:
    """Titles a followed boxset was applied to on its own when they reached
    the library (backend/mediux_boxset.apply_new). Uses the "MediUX following"
    toggles."""
    if not applied:
        return
    _send_summary("mediux_follow", "\U0001F4E6 MediUX boxset",
                  f"{len(applied)} new title(s) got their boxset's artwork",
                  [("Applied", applied)], False)


def send_poster_drift_notification(items: List[Dict[str, Any]]) -> None:
    """One summary per scan of posters changed outside Simposter (poster_drift.py).
    Only sent when the drift action is "notify" or "resend"; uses the normal
    Discord/Apprise switches. The library filter doesn't apply (an item can
    belong to any library)."""
    send_discord = _should_notify("poster_drift")
    send_apprise = _should_notify_apprise("poster_drift")
    if not items or (not send_discord and not send_apprise):
        return
    from ..media_server import get_server_label
    from ..notify_lines import Line, library_name
    resent = [i for i in items if i.get("resent")]
    lines: List[Line] = []
    for i in items:
        sid = i.get("server_id") or "plex-1"
        line = f"{i.get('title') or i.get('rating_key')} ({get_server_label(sid)})"
        if (i.get("asset_type") or "poster") != "poster":
            line += f" · {i['asset_type']}"
        if "resent" in i:
            line += ", re-sent" if i["resent"] else ", re-send failed"
        lib_id = i.get("library_id")
        if not lib_id and i.get("rating_key"):
            try:
                lib_id = db.get_library_id_for_rating_key(str(i["rating_key"]))
            except Exception:
                lib_id = None
        lines.append(Line(line, library_name(library_id=lib_id, server_id=sid) if lib_id else None))
    title = "\U0001F50D Art Changed Outside Simposter"
    cards = sum(1 for i in items if i.get("asset_type") == "title card")
    description = f"{len(items)} item(s) were changed on the server since Simposter sent them."
    if resent:
        description += f" {len(resent)} re-sent."
    embed = {
        "title": title,
        "description": description,
        "color": _WARN,
        "fields": [{"name": "Items", "value": _lib_bullets(lines), "inline": False}],
        "footer": _footer("See Activity, Changed on server"
                          + (", and the show's Title cards section" if cards else "")),
        "timestamp": datetime.utcnow().isoformat(),
    }
    settings = _get_notification_settings()
    if send_discord:
        try:
            resp = requests.post(settings.get("discordWebhookUrl", ""), json=_payload(embed), timeout=10)
            if resp.status_code not in (200, 204):
                logger.warning("[DISCORD] Poster drift notification failed: HTTP %s", resp.status_code)
        except Exception as e:
            logger.error("[DISCORD] Poster drift notification error: %s", e)
    if send_apprise:
        other_urls: List[str] = []
        for url in settings.get("appriseUrls", []) or []:
            if not url.strip():
                continue
            discord_webhook = _resolve_discord_webhook_url(url)
            if discord_webhook:
                try:
                    requests.post(discord_webhook, json=_payload(embed), timeout=10)
                except Exception as e:
                    logger.error("[APPRISE] Poster drift Discord embed error: %s", e)
            else:
                other_urls.append(url.strip())
        if other_urls:
            try:
                import apprise
                ap = apprise.Apprise()
                for url in other_urls:
                    ap.add(url)
                body = description + "\n" + _lib_text(lines, 15, one_per_line=True)[0]
                if len(ap) > 0 and not ap.notify(title=f"{title} - Simposter", body=body):
                    logger.warning("[APPRISE] One or more Apprise services failed (poster drift)")
            except Exception as e:
                logger.error("[APPRISE] Poster drift notification error: %s", e)


def send_app_update_notification(
    current: str,
    latest: str,
    branch: Optional[str],
    highlights: List[str],
    more: int = 0,
    version_count: int = 1,
    url: str = "",
) -> bool:
    """"Update available" notice (backend/update_notice.py): the newer version,
    what it includes (from that branch's release notes) and how to update.
    Uses the "App updates" toggles; there's no library to filter on. Returns
    True if it went out on at least one channel."""
    send_discord = _should_notify("app_update")
    send_apprise = _should_notify_apprise("app_update")
    if not send_discord and not send_apprise:
        return False

    title = f"\U0001F195 Update available: {latest}"
    where = f" on the {branch} branch" if branch and branch != "main" else ""
    description = f"You're running {current}{where}. Consider updating to {latest}."
    if version_count > 1:
        description += f" ({version_count} new versions)"
    fields: List[tuple] = []
    if highlights:
        # Discord caps a field at 1024 characters: add whole lines while they fit.
        text, left = "", more
        for i, h in enumerate(highlights):
            line = f"\u2022 {h}\n"
            if len(text) + len(line) > 960:
                left += len(highlights) - i
                break
            text += line
        if left:
            text += f"\u2026and {left} more change{'s' if left != 1 else ''}"
        fields.append(("Updates include", text.strip()))
    fields.append(("How to update", "Docker: pull the new image and restart. From source: pull the branch and restart."))
    if url:
        fields.append(("Details", url))

    embed = {
        "title": title,
        "description": description,
        "color": 0x3DD6B7,
        "fields": [{"name": n, "value": v, "inline": False} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }
    if url:
        embed["url"] = url

    sent = False
    settings = _get_notification_settings()
    if send_discord:
        try:
            resp = requests.post(settings.get("discordWebhookUrl", ""), json=_payload(embed), timeout=10)
            if resp.status_code in (200, 204):
                sent = True
            else:
                logger.warning("[DISCORD] Update notification failed: HTTP %s", resp.status_code)
        except Exception as e:
            logger.error("[DISCORD] Update notification error: %s", e)

    if send_apprise:
        other_urls: List[str] = []
        for apprise_url in settings.get("appriseUrls", []) or []:
            if not apprise_url.strip():
                continue
            discord_webhook = _resolve_discord_webhook_url(apprise_url)
            if discord_webhook:
                try:
                    resp = requests.post(discord_webhook, json=_payload(embed), timeout=10)
                    if resp.status_code in (200, 204):
                        sent = True
                    else:
                        logger.warning("[APPRISE] Update Discord embed failed: HTTP %s", resp.status_code)
                except Exception as e:
                    logger.error("[APPRISE] Update Discord embed error: %s", e)
            else:
                other_urls.append(apprise_url.strip())
        if other_urls:
            try:
                import apprise
                ap = apprise.Apprise()
                for u in other_urls:
                    ap.add(u)
                body = description + "".join(f"\n\n{n}:\n{v}" for n, v in fields)
                if len(ap) > 0:
                    if ap.notify(title=f"Simposter update available: {latest}", body=body):
                        sent = True
                    else:
                        logger.warning("[APPRISE] One or more Apprise services failed (update notice)")
            except Exception as e:
                logger.error("[APPRISE] Update notification error: %s", e)
    return sent


def send_overlay_refresh_notification(
    group: Dict[str, Any],
    stats: Dict[str, int],
    items: List[Dict[str, Any]],
    scheduled: bool = False,
) -> None:
    """Run summary for an overlay refresh (Quirk #166): how many tracked
    posters were checked/updated/failed, plus a few of the updated titles.
    Uses its own "Overlay Refresh" toggles; library filter = the group's
    first member library."""
    members = (group or {}).get("members") or []
    library_id = str(members[0].get("libraryId")) if members else None
    send_discord = _should_notify("overlay_refresh", library_id)
    send_apprise = _should_notify_apprise("overlay_refresh", library_id)
    if not send_discord and not send_apprise:
        return

    # One line per title: the same poster on Plex and Jellyfin is two tracked
    # rows, but one change from the user's point of view.
    def _by_title(status: str) -> List[Dict[str, Any]]:
        from ..media_server import get_server_label
        merged: Dict[str, Dict[str, Any]] = {}
        for i in items:
            if i.get("status") != status:
                continue
            row = merged.setdefault(str(i.get("title")), {"title": i.get("title"), "reasons": [], "servers": []})
            reason = i.get("reason")
            if reason and reason not in row["reasons"]:
                row["reasons"].append(reason)
            label = get_server_label(i.get("server_id") or "")
            if label not in row["servers"]:
                row["servers"].append(label)
        return list(merged.values())

    updated = _by_title("updated")
    removed = _by_title("removed")
    n_updated = len(updated) or stats.get("updated", 0)
    n_removed = len(removed) or stats.get("removed", 0)
    fields: List[tuple] = [("Library", (group or {}).get("name") or _get_library_name(library_id))]
    fields.append(("Checked", str(stats.get("checked", 0))))
    if stats.get("removed"):
        fields.append(("Overlays removed", str(n_removed)))
    else:
        fields.append(("Updated", str(n_updated)))
    if stats.get("failed"):
        fields.append(("Failed", str(stats["failed"])))
    if stats.get("gone"):
        fields.append(("No longer in library", str(stats["gone"])))
    cards = stats.get("cards") or {}
    if cards.get("updated") or cards.get("removed") or cards.get("failed"):
        parts = [f"{cards[k]} {word}" for k, word in (("updated", "updated"), ("removed", "overlays removed"),
                                                      ("failed", "failed")) if cards.get(k)]
        fields.append(("Title cards", ", ".join(parts)))
    thumbs = stats.get("thumbs") or {}  # v1.9.137: overlays on the server's own thumb art
    if thumbs.get("updated") or thumbs.get("removed") or thumbs.get("failed"):
        parts = [f"{thumbs[k]} {word}" for k, word in (("updated", "updated"), ("removed", "overlays removed"),
                                                       ("failed", "failed")) if thumbs.get(k)]
        fields.append(("Thumb art", ", ".join(parts)))
    if updated:
        # One line per reason with the titles it affected, e.g.
        # "now shows bg_mid (3): Buddy, Clayface, Drive -- Plex, Jellyfin".
        by_reason: Dict[str, Dict[str, Any]] = {}
        for r in updated:
            reason = "; ".join(r["reasons"]) or "re-rendered"
            entry = by_reason.setdefault(reason, {"titles": [], "servers": []})
            entry["titles"].append(str(r["title"]))
            for s in r["servers"]:
                if s not in entry["servers"]:
                    entry["servers"].append(s)
        lines = []
        for reason, entry in sorted(by_reason.items(), key=lambda kv: -len(kv[1]["titles"])):
            titles = entry["titles"]
            shown = ", ".join(titles[:6]) + (f" +{len(titles) - 6} more" if len(titles) > 6 else "")
            count = f" ({len(titles)})" if len(titles) > 1 else ""
            lines.append(f"**{reason}**{count}: {shown} ({', '.join(entry['servers'])})")
        text = ""
        for i, line in enumerate(lines):
            rest = len(lines) - i
            if len(text) + len(line) + 1 > 960:
                text += f"...and {rest} more change{'s' if rest != 1 else ''}"
                break
            text += line + "\n"
        fields.append(("Changes", text.strip()))
    if stats.get("failed"):
        description = f"Finished with {stats['failed']} failed poster(s)"
        color = 0xFFA502
    elif stats.get("removed"):
        description = f"Overlays removed from {n_removed} poster(s)"
        color = 0x3DD6B7
    elif stats.get("updated"):
        description = f"{n_updated} poster(s) re-rendered with updated overlays"
        color = 0x3DD6B7
    else:
        description = f"Nothing changed ({stats.get('checked', 0)} poster(s) checked)"
        color = 0x3DD6B7

    title = f"\U0001F501 {'Scheduled ' if scheduled else ''}Overlay check complete"
    embed = {
        "title": title,
        "description": description,
        "color": color,
        "fields": [{"name": n, "value": v, "inline": n != "Changes"} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }

    settings = _get_notification_settings()
    if send_discord:
        try:
            resp = requests.post(settings.get("discordWebhookUrl", ""), json=_payload(embed), timeout=10)
            if resp.status_code not in (200, 204):
                logger.warning("[DISCORD] Overlay refresh notification failed: HTTP %s", resp.status_code)
        except Exception as e:
            logger.error("[DISCORD] Overlay refresh notification error: %s", e)

    if send_apprise:
        other_urls: List[str] = []
        for url in settings.get("appriseUrls", []) or []:
            if not url.strip():
                continue
            discord_webhook = _resolve_discord_webhook_url(url)
            if discord_webhook:
                try:
                    requests.post(discord_webhook, json=_payload(embed), timeout=10)
                except Exception as e:
                    logger.error("[APPRISE] Overlay refresh Discord embed error: %s", e)
            else:
                other_urls.append(url.strip())
        if other_urls:
            try:
                import apprise
                ap = apprise.Apprise()
                for url in other_urls:
                    ap.add(url)
                body = description + "".join(f"\n{n}: {v}" for n, v in fields)
                body = body.replace("**", "")
                if len(ap) > 0 and not ap.notify(title=f"{title} - Simposter", body=body):
                    logger.warning("[APPRISE] One or more Apprise services failed (overlay refresh)")
            except Exception as e:
                logger.error("[APPRISE] Overlay refresh notification error: %s", e)


def send_batch_notification(
    library_id: Optional[str],
    template_id: str,
    preset_id: str,
    success_count: int,
    failed_count: int,
    source: str = "batch",
    action: str = "sent_to_plex",
    synced_server_ids: Optional[List[str]] = None,
) -> bool:
    """
    Send a notification for batch processing completion.

    Args:
        library_id: The library ID
        template_id: Template used
        preset_id: Preset used
        success_count: Number of successful posters
        failed_count: Number of failed posters
        source: Source type ('batch', 'auto_generate', etc.)
        action: Was previously ALWAYS hardcoded "sent_to_plex" here, regardless
            of whether the batch run actually targeted Plex at all -- a real,
            misleading bug for a Jellyfin/Emby-only batch (req.send_to_plex
            False, targets=[...] only), which would still have said "Sent to
            Plex" despite never touching Plex. Callers now pass the batch's
            real `req.send_to_plex`-derived action instead.
        synced_server_ids: Union of every non-Plex server_id actually synced
            to across the whole batch run, for the "Also synced to" field --
            independent of `action`, since a run can send to Plex directly
            AND sync to a linked Jellyfin/Emby server in the same pass.

    Returns:
        True if notification was sent successfully
    """
    total = success_count + failed_count
    return send_discord_notification(
        title=f"{total} posters processed",
        template_id=template_id,
        preset_id=preset_id,
        library_id=library_id,
        source=source,
        action=action,
        count=total,
        success_count=success_count,
        failed_count=failed_count,
        synced_server_ids=synced_server_ids,
    )


def start_batch_progress_notification(
    library_id: Optional[str],
    template_id: str,
    total_count: int,
    source: str = "batch",
    preset_id: Optional[str] = None,
) -> Optional[str]:
    """
    Send initial batch progress notification and return the message ID for updates.

    Returns:
        Message ID if successful, None otherwise
    """
    if not _should_notify(source, library_id):
        return None

    settings = _get_notification_settings()
    webhook_url = settings.get("discordWebhookUrl", "")
    if not webhook_url:
        return None

    try:
        library_name = _get_library_name(library_id)
        emoji = _get_source_emoji(source)
        source_label = _get_source_label(source)

        embed = {
            "title": f"{emoji} {source_label} Started",
            "description": f"Processing **0/{total_count}** posters...",
            "color": 0x3DD6B7,  # Simposter accent color
            "fields": [
                {
                    "name": "Library",
                    "value": library_name,
                    "inline": True
                },
                {
                    "name": "Preset",
                    "value": _get_preset_label(template_id, preset_id),
                    "inline": True
                },
                {
                    "name": "Status",
                    "value": "Starting...",
                    "inline": True
                }
            ],
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat()
        }

        # Add ?wait=true to get the message object back (including ID)
        response = requests.post(
            f"{webhook_url}?wait=true",
            json=_payload(embed),
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            message_id = data.get("id")
            logger.info(f"[DISCORD] Batch progress started, message_id={message_id}")
            return message_id
        else:
            logger.warning(f"[DISCORD] Failed to start batch progress: HTTP {response.status_code}")
            return None

    except Exception as e:
        logger.error(f"[DISCORD] Error starting batch progress: {e}")
        return None


def update_batch_progress_notification(
    message_id: str,
    library_id: Optional[str],
    template_id: str,
    current_index: int,
    total_count: int,
    current_title: str,
    success_count: int,
    failed_count: int,
    source: str = "batch",
    poster_data: Optional[bytes] = None,
    poster_fallback_count: int = 0,
    logo_fallback_count: int = 0,
    preset_id: Optional[str] = None,
) -> bool:
    """
    Update an existing batch progress notification.

    Args:
        message_id: The Discord message ID to update
        poster_data: Optional poster image bytes to show as thumbnail

    Returns:
        True if update was successful
    """
    settings = _get_notification_settings()
    webhook_url = settings.get("discordWebhookUrl", "")
    if not webhook_url or not message_id:
        return False

    try:
        library_name = _get_library_name(library_id)
        emoji = _get_source_emoji(source)
        source_label = _get_source_label(source)

        # Progress bar
        progress_pct = int((current_index / total_count) * 100) if total_count > 0 else 0
        filled = int(progress_pct / 10)
        progress_bar = "█" * filled + "░" * (10 - filled)

        embed = {
            "title": f"{emoji} {source_label} In Progress",
            "description": f"**{current_index}/{total_count}** - {current_title}\n\n`{progress_bar}` {progress_pct}%",
            "color": 0x3DD6B7,
            "fields": [
                {
                    "name": "Library",
                    "value": library_name,
                    "inline": True
                },
                {
                    "name": "Preset",
                    "value": _get_preset_label(template_id, preset_id),
                    "inline": True
                },
                {
                    "name": "Success",
                    "value": str(success_count),
                    "inline": True
                }
            ],
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat()
        }

        if failed_count > 0:
            embed["fields"].append({
                "name": "Failed",
                "value": str(failed_count),
                "inline": True
            })

        # Show fallback counts if any were used
        if poster_fallback_count > 0 or logo_fallback_count > 0:
            fallback_parts = []
            if poster_fallback_count > 0:
                fallback_parts.append(f"Poster: {poster_fallback_count}")
            if logo_fallback_count > 0:
                fallback_parts.append(f"Logo: {logo_fallback_count}")
            embed["fields"].append({
                "name": "\U0001F504 Fallbacks",
                "value": " | ".join(fallback_parts),
                "inline": True
            })

        # Add poster thumbnail if provided
        if poster_data:
            embed["thumbnail"] = {"url": "attachment://poster.jpg"}

        edit_url = f"{webhook_url}/messages/{message_id}"

        if poster_data:
            import json
            files = {
                "file": ("poster.jpg", poster_data, "image/jpeg")
            }
            payload_json = json.dumps({"embeds": [embed]})
            response = requests.patch(
                edit_url,
                data={"payload_json": payload_json},
                files=files,
                timeout=15
            )
        else:
            response = requests.patch(
                edit_url,
                json={"embeds": [embed]},
                timeout=10
            )

        if response.status_code == 200:
            return True
        else:
            logger.warning(f"[DISCORD] Failed to update batch progress: HTTP {response.status_code}")
            return False

    except Exception as e:
        logger.error(f"[DISCORD] Error updating batch progress: {e}")
        return False


def complete_batch_progress_notification(
    message_id: str,
    library_id: Optional[str],
    template_id: str,
    total_count: int,
    success_count: int,
    failed_count: int,
    source: str = "batch",
    poster_data: Optional[bytes] = None,
    poster_fallback_count: int = 0,
    logo_fallback_count: int = 0,
    synced_server_ids: Optional[List[str]] = None,
    preset_id: Optional[str] = None,
    action: str = "sent_to_plex",
) -> bool:
    """
    Update batch progress notification with final completion status.
    """
    settings = _get_notification_settings()
    webhook_url = settings.get("discordWebhookUrl", "")
    if not webhook_url or not message_id:
        return False

    try:
        library_name = _get_library_name(library_id)
        emoji = _get_source_emoji(source)
        source_label = _get_source_label(source)

        # Color based on results
        if failed_count > 0 and success_count == 0:
            color = 0xFF4757  # Red for all failures
        elif failed_count > 0:
            color = 0xFFA502  # Orange for partial failures
        else:
            color = 0x3DD6B7  # Green for success

        description = f"**{success_count}** posters generated successfully"
        if failed_count > 0:
            description += f"\n**{failed_count}** failed"

        fields = [
            {"name": name, "value": value, "inline": True}
            for name, value in _summary_fields(library_id, template_id, preset_id, action, None, synced_server_ids)
        ]
        fields.append({"name": "Total", "value": str(total_count), "inline": True})

        # Show fallback counts if any were used
        if poster_fallback_count > 0 or logo_fallback_count > 0:
            fallback_parts = []
            if poster_fallback_count > 0:
                fallback_parts.append(f"Poster: {poster_fallback_count}")
            if logo_fallback_count > 0:
                fallback_parts.append(f"Logo: {logo_fallback_count}")
            fields.append({
                "name": "\U0001F504 Fallbacks",
                "value": " | ".join(fallback_parts),
                "inline": True
            })

        embed = {
            "title": f"{emoji} {source_label} Complete",
            "description": description,
            "color": color,
            "fields": fields,
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat()
        }

        if poster_data:
            embed["thumbnail"] = {"url": "attachment://poster.jpg"}

        edit_url = f"{webhook_url}/messages/{message_id}"

        if poster_data:
            import json
            files = {
                "file": ("poster.jpg", poster_data, "image/jpeg")
            }
            payload_json = json.dumps({"embeds": [embed]})
            response = requests.patch(
                edit_url,
                data={"payload_json": payload_json},
                files=files,
                timeout=15
            )
        else:
            response = requests.patch(
                edit_url,
                json={"embeds": [embed]},
                timeout=10
            )

        if response.status_code == 200:
            logger.info(f"[DISCORD] Batch progress completed")
            return True
        else:
            logger.warning(f"[DISCORD] Failed to complete batch progress: HTTP {response.status_code}")
            return False

    except Exception as e:
        logger.error(f"[DISCORD] Error completing batch progress: {e}")
        return False


@router.post("/notifications/test-apprise")
def test_apprise_notification(request: TestAppriseRequest):
    """Test Apprise URLs by sending a test notification to all of them."""
    if not request.urls:
        return {"success": False, "error": "No URLs provided"}

    valid_urls = [u.strip() for u in request.urls if u.strip()]
    # Saved URLs come back to the page masked; test the real ones.
    if any(u.startswith(SECRET_MASK) for u in valid_urls):
        valid_urls = unmask_list_secrets(valid_urls, _stored_notification("appriseUrls") or [])
    if not valid_urls:
        return {"success": False, "error": "No valid URLs provided"}

    try:
        import apprise
        ap = apprise.Apprise()
        for url in valid_urls:
            ap.add(url)

        if len(ap) == 0:
            return {"success": False, "error": "No valid Apprise URLs could be loaded"}

        result = ap.notify(
            title="\U0001F3AC Simposter Test",
            body="Your Apprise notification is configured correctly!"
        )

        if result:
            return {"success": True}
        else:
            return {"success": False, "error": "Apprise failed to deliver to one or more services. Check your URLs."}

    except ImportError:
        return {"success": False, "error": "Apprise library not installed. Run: pip install apprise"}
    except Exception as e:
        # The error text can repeat a URL, and Apprise URLs carry tokens.
        msg = str(e)
        for url in valid_urls:
            msg = msg.replace(url, "[notification URL]")
        msg = redact_secrets(msg)
        logger.error("[APPRISE] Test error: %s", msg)
        return {"success": False, "error": msg}


@router.post("/notifications/test-discord")
def test_discord_webhook(request: TestWebhookRequest):
    """Test a Discord webhook by sending a test message."""
    if not request.webhook_url:
        return {"success": False, "error": "Webhook URL is required"}
    if request.webhook_url == SECRET_MASK:
        # The saved URL comes back to the page masked; test the real one.
        request.webhook_url = _stored_notification("discordWebhookUrl") or ""
        if not request.webhook_url:
            return {"success": False, "error": "Webhook URL is required"}

    try:
        embed = {
            "title": "\U0001F3AC Simposter Test",
            "description": "Your Discord webhook is configured correctly!",
            "color": 0x3DD6B7,  # Simposter accent color
            "fields": [
                {
                    "name": "Status",
                    "value": "Connection successful",
                    "inline": True
                }
            ],
            "footer": _footer(),
            "timestamp": datetime.utcnow().isoformat()
        }

        payload = _payload(embed)

        response = requests.post(
            request.webhook_url,
            json=payload,
            timeout=10
        )

        if response.status_code in (200, 204):
            return {"success": True}
        else:
            return {"success": False, "error": f"Discord returned HTTP {response.status_code}"}

    except requests.exceptions.Timeout:
        return {"success": False, "error": "Connection timed out"}
    except requests.exceptions.ConnectionError as e:
        # The raw error is a long Python message that repeats the webhook
        # address (its token is the secret): the log gets it, redacted.
        logger.warning("[DISCORD] Test webhook couldn't connect: %s", redact_secrets(str(e).replace(request.webhook_url, "[webhook address]")))
        return {"success": False, "error": "Couldn't reach Discord. Check the webhook URL and this server's internet connection. The log has the details."}
    except requests.exceptions.RequestException as e:
        logger.warning("[DISCORD] Test webhook failed: %s", redact_secrets(str(e).replace(request.webhook_url, "[webhook address]")))
        return {"success": False, "error": "That doesn't look like a working Discord webhook URL. The log has the details."}
    except Exception as e:
        logger.error("[DISCORD] Test webhook error: %s", redact_secrets(str(e).replace(request.webhook_url, "[webhook address]")))
        return {"success": False, "error": "An unexpected error occurred"}


# ---------------------------------------------------------------------------
# Auto-generate notifications are held for a short quiet window and merged.
#
# A scan that finds another app's new posters (overlay-only titles), or a scan
# that finds several new items, used to send one notification per title per
# server -- 20 shows on Plex, Jellyfin and Silo meant up to 60 messages. They
# are now queued per channel (Discord / Apprise): once nothing new has arrived
# for _AUTO_QUIET_SECONDS (or the oldest has waited _AUTO_MAX_WAIT_SECONDS),
# one title sends the normal notification (all its servers in one), several
# titles send one summary. Other sources (manual, webhook, batch...) are sent
# straight away as before.
# ---------------------------------------------------------------------------
import threading as _threading
import time as _time
import atexit as _atexit

_AUTO_QUIET_SECONDS = 90
_AUTO_MAX_WAIT_SECONDS = 600
_AUTO_SUMMARY_LINES = 40

_auto_lock = _threading.Lock()
# channel -> {"entries": {title_key: entry}, "first": monotonic, "poster": bytes|None}
_auto_queue: Dict[str, Dict[str, Any]] = {}
_auto_timer: Optional[_threading.Timer] = None


def _auto_enqueue(channel: str, kwargs: Dict[str, Any]) -> None:
    global _auto_timer
    title = kwargs.get("title") or ""
    year = kwargs.get("year")
    key = f"{title}|{year or ''}"
    servers: List[str] = []
    action = kwargs.get("action") or "sent_to_plex"
    for sid in ([("plex-1" if action in ("sent_to_plex", "resent_to_plex") else kwargs.get("server_id"))]
                + list(kwargs.get("synced_server_ids") or [])):
        if sid and sid not in servers:
            servers.append(sid)
    with _auto_lock:
        bucket = _auto_queue.setdefault(channel, {"entries": {}, "first": _time.monotonic(), "poster": None})
        entry = bucket["entries"].get(key)
        if entry is None:
            entry = dict(kwargs)
            entry.pop("poster_data", None)
            entry["_servers"] = []
            entry["_actions"] = []
            bucket["entries"][key] = entry
        for sid in servers:
            if sid not in entry["_servers"]:
                entry["_servers"].append(sid)
        if action not in entry["_actions"]:
            entry["_actions"].append(action)
        # Keep one image per channel (the first title's), not one per title:
        # a busy scan would otherwise hold dozens of multi-MB posters.
        if bucket["poster"] is None and kwargs.get("poster_data") and len(bucket["entries"]) == 1:
            bucket["poster"] = kwargs.get("poster_data")
        oldest = min(b["first"] for b in _auto_queue.values())
        delay = max(1.0, min(_AUTO_QUIET_SECONDS, _AUTO_MAX_WAIT_SECONDS - (_time.monotonic() - oldest)))
        if _auto_timer is not None:
            _auto_timer.cancel()
        _auto_timer = _threading.Timer(delay, flush_auto_notifications)
        _auto_timer.daemon = True
        _auto_timer.start()


def _single_kwargs(entry: Dict[str, Any], poster: Optional[bytes]) -> Dict[str, Any]:
    kw = {k: v for k, v in entry.items() if not k.startswith("_")}
    servers = entry.get("_servers") or []
    action = entry.get("_actions", [kw.get("action")])[0] or kw.get("action")
    if action in ("sent_to_plex", "resent_to_plex"):
        primary = "plex-1"
    else:
        primary = kw.get("server_id") or (servers[0] if servers else None)
    kw["action"] = action
    kw["server_id"] = primary
    kw["synced_server_ids"] = [s for s in servers if s != primary] or None
    kw["poster_data"] = poster
    return kw


def _auto_summary(entries: List[Dict[str, Any]]) -> tuple:
    """(embed, plain-text body, title) for several auto-generated titles."""
    from ..media_server import get_server_label
    from ..notify_lines import Line, library_name
    presets: List[str] = []
    actions: List[str] = []
    lines: List[Line] = []
    for e in entries:
        if e.get("preset_id") or e.get("template_id"):
            p = _get_preset_label(e.get("template_id"), e.get("preset_id"))
            if p not in presets:
                presets.append(p)
        for a in e.get("_actions") or []:
            s = _get_short_action(a)
            if s not in actions:
                actions.append(s)
    for e in entries:
        year = f" ({e['year']})" if e.get("year") else ""
        servers = ", ".join(get_server_label(s) for s in e.get("_servers") or [])
        lib_id = e.get("library_id")
        sid = (e.get("_servers") or [None])[0]
        lib = library_name(library_id=lib_id, server_id=sid) if lib_id else None
        if lib_id and not lib:
            lib = _get_library_name(lib_id)   # a raw id still beats nothing here
        lines.append(Line(f"{e.get('title')}{year}" + (f": {servers}" if servers else ""), lib))
    items_text = _lib_bullets(lines, limit=_AUTO_SUMMARY_LINES, max_len=3800)
    title = f"{_get_source_emoji('auto_generate')} Auto-Generate Complete"
    description = f"**{len(entries)}** titles updated\n\n{items_text}"
    fields: List[tuple] = []
    if not _has_libraries(lines):
        fields.append(("Library", "Unknown Library"))
    if presets:
        fields.append(("Preset", ", ".join(presets)[:1024]))
    fields.append(("Action", ", ".join(actions) or "Sent"))
    embed = {
        "title": title,
        "description": description,
        "color": 0x3DD6B7,
        "fields": [{"name": n, "value": v, "inline": True} for n, v in fields],
        "footer": _footer(),
        "timestamp": datetime.utcnow().isoformat(),
    }
    body = (f"{len(entries)} titles updated\n\n" + _lib_text(lines, _AUTO_SUMMARY_LINES, one_per_line=True)[0]
            + "".join(f"\n{n}: {v}" for n, v in fields))
    return embed, body, title


def _post_embed(url: str, embed: Dict[str, Any], poster: Optional[bytes]) -> bool:
    import json as _json
    if poster:
        embed = dict(embed, thumbnail={"url": "attachment://poster.jpg"})
        resp = requests.post(url, data={"payload_json": _json.dumps(_payload(embed))},
                             files={"file": ("poster.jpg", poster, "image/jpeg")}, timeout=15)
    else:
        resp = requests.post(url, json=_payload(embed), timeout=10)
    return resp.status_code in (200, 204)


def _send_auto_summary(channel: str, entries: List[Dict[str, Any]], poster: Optional[bytes]) -> None:
    embed, body, title = _auto_summary(entries)
    settings = _get_notification_settings()
    try:
        if channel == "discord":
            if not settings.get("discordEnabled") or not settings.get("discordWebhookUrl"):
                return
            if _post_embed(settings["discordWebhookUrl"], embed, poster):
                logger.info("[DISCORD] Auto-generate summary sent (%d titles)", len(entries))
            else:
                logger.warning("[DISCORD] Auto-generate summary failed")
            return
        if not settings.get("appriseEnabled"):
            return
        other_urls: List[str] = []
        for url in settings.get("appriseUrls", []) or []:
            if not url.strip():
                continue
            hook = _resolve_discord_webhook_url(url)
            if hook:
                if not _post_embed(hook, embed, poster):
                    logger.warning("[APPRISE] Auto-generate summary Discord embed failed")
            else:
                other_urls.append(url.strip())
        if other_urls:
            import apprise
            ap = apprise.Apprise()
            for url in other_urls:
                ap.add(url)
            if len(ap) > 0 and not ap.notify(title=f"{title} - Simposter", body=body):
                logger.warning("[APPRISE] One or more Apprise services failed (auto-generate summary)")
        logger.info("[APPRISE] Auto-generate summary sent (%d titles)", len(entries))
    except Exception as e:
        logger.error("[%s] Auto-generate summary error: %s", channel.upper(), e)


def flush_auto_notifications() -> None:
    """Send everything queued by auto-generate: the normal notification for a
    single title, one summary for several. Never raises."""
    global _auto_timer
    with _auto_lock:
        queued = dict(_auto_queue)
        _auto_queue.clear()
        if _auto_timer is not None:
            _auto_timer.cancel()
            _auto_timer = None
    for channel, bucket in queued.items():
        entries = list(bucket["entries"].values())
        if not entries:
            continue
        try:
            if len(entries) == 1:
                kw = _single_kwargs(entries[0], bucket.get("poster"))
                if channel == "discord":
                    _send_discord_single(**kw)
                else:
                    _send_apprise_single(**kw)
            else:
                _send_auto_summary(channel, entries, bucket.get("poster"))
        except Exception as e:
            logger.error("[NOTIFY] Auto-generate flush failed (%s): %s", channel, e)


_atexit.register(flush_auto_notifications)


def send_discord_notification(**kwargs) -> bool:
    """Per-send Discord notification. Auto-generate sends are held and merged
    (see above); MediUX first's template renders are in its own summary
    (send_mediux_first_notification); everything else goes out immediately."""
    if kwargs.get("source") == "mediux_first":
        return False
    if kwargs.get("source") == "auto_generate":
        if not _should_notify("auto_generate", kwargs.get("library_id")):
            return False
        _auto_enqueue("discord", kwargs)
        return True
    return _send_discord_single(**kwargs)


def send_apprise_notification(**kwargs) -> bool:
    """Per-send Apprise notification, same holding rule as Discord."""
    if kwargs.get("source") == "mediux_first":
        return False
    if kwargs.get("source") == "auto_generate":
        if not _should_notify_apprise("auto_generate", kwargs.get("library_id")):
            return False
        _auto_enqueue("apprise", kwargs)
        return True
    return _send_apprise_single(**kwargs)
