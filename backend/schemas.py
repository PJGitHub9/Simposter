# backend/schemas.py
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class Movie(BaseModel):
    key: str
    title: str
    year: Optional[int] = None
    addedAt: Optional[int] = None
    library_id: Optional[str] = None
    poster: Optional[str] = None
    logo_url: Optional[str] = None
    art_url: Optional[str] = None
    square_art_url: Optional[str] = None
    tmdb_id: Optional[int] = None
    labels: Optional[List[str]] = None
    updated_at: Optional[str] = None
    edition: Optional[str] = None
    server_id: Optional[str] = None  # which configured media server this item came from
                                      # (Quirk #57) -- 'plex-1' for every pre-multi-server
                                      # row, a real value once a scan/Library Group union
                                      # (Quirk #62/#64) includes non-Plex rows.
    also_on: Optional[List[str]] = None  # other server_ids this same title (by tmdb_id) was
                                          # also found on within a merged Library Group,
                                          # collapsed into this one card by _dedupe_by_tmdb_id()
                                          # (Quirk #65/#67) -- empty/None for every non-merged item.
    other_servers: Optional[List[Dict[str, str]]] = None  # {server_id, rating_key} for each
                                          # dropped duplicate above -- lets the manual editor
                                          # fetch/send against a linked title's OTHER servers
                                          # directly, without a second API round-trip to
                                          # resolve which rating_key belongs to which server.
    poster_mode: Optional[str] = "full"  # full | overlay_only | leave_alone for this library group
    poster_mode_reason: Optional[str] = None  # "manual", 'plex label "X"', 'radarr tag "X"', or "" for the default
    poster_mode_warning: Optional[str] = None  # set when the title dropped to Full because its rule stopped matching


class MovieTMDbResponse(BaseModel):
    tmdb_id: Optional[int]


class PreviewRequest(BaseModel):
    template_id: str
    background_url: Optional[str] = None  # Optional to allow backend to fetch from TMDb using tv_show_rating_key
    logo_url: Optional[str] = None
    options: Optional[Dict[str, Any]] = None
    preset_id: Optional[str] = None
    movie_title: Optional[str] = None
    movie_year: Optional[int] = None
    rating_key: Optional[str] = None  # Plex rating key for media info lookup (overlay badges)
    tv_show_rating_key: Optional[str] = None  # For TV show logo fetching and poster fallback
    season_index: Optional[int] = None  # For TV show season poster fetching (1, 2, 3, etc.)
    fallbackPosterAction: Optional[str] = None
    fallbackPosterTemplate: Optional[str] = None
    fallbackPosterPreset: Optional[str] = None
    fallbackLogoAction: Optional[str] = None
    fallbackLogoTemplate: Optional[str] = None
    fallbackLogoPreset: Optional[str] = None
    logoSource: Optional[str] = None
    disableOverlayCache: Optional[bool] = None
    skip_fallback: Optional[bool] = None  # When True, never apply poster/logo fallback (for manual editor preview)
    is_collection: Optional[bool] = False  # True for Plex collection posters (Kometa Creator or Simposter Creator on a collection)
    # Explicit TV-show flag -- SaveRequest/api_plex_send() already have this
    # (render.ts's save()/send() both send it), but /api/preview never did,
    # leaving it to guess via background_url string-pattern-matching
    # (does it look like "/api/tv-show/{key}/poster"?). That guess silently
    # fails whenever the background is a raw external TMDb/Fanart/TVDB
    # candidate URL instead of Simposter's own internal poster-cache URL --
    # i.e. the common case of picking a specific candidate poster, not just
    # a Jellyfin-specific issue. None (the default) preserves the exact
    # original guessing behavior for any caller that doesn't send this.
    is_tv: Optional[bool] = None
    # TMDb id of an item with no media-server item (Template Manager's TMDb
    # preview, the editor's Poster API mode). Only used when there's no
    # rating_key, so overlays can still look up ratings, lists, studio, etc.
    tmdb_id: Optional[int] = None


class SaveRequest(PreviewRequest):
    movie_title: str
    movie_year: Optional[int] = None
    rating_key: Optional[str] = None
    filename: Optional[str] = "poster.jpg"
    library_id: Optional[str] = None
    season_index: Optional[int] = None  # For TV show seasons (e.g., 1, 2, 3)
    is_tv: Optional[bool] = False  # True for TV shows, False for movies


class PresetSaveRequest(BaseModel):
    template_id: str = "uniformlogo"
    preset_id: str
    name: Optional[str] = None
    options: Dict[str, Any]
    season_options: Optional[Dict[str, Any]] = None


class PresetAddOverlaysRequest(BaseModel):
    """Append overlays to a preset's movie/series overlay list (setup wizard)."""
    template_id: str = "uniformlogo"
    preset_id: str
    config_ids: List[str]


class PresetDeleteRequest(BaseModel):
    template_id: str = "uniformlogo"
    preset_id: str


class MediaServerEntry(BaseModel):
    id: str
    type: str  # "plex" | "jellyfin" | "emby" | "silo"
    name: Optional[str] = None  # user-supplied display label (e.g. "jellyfin-main") so
                                 # multiple same-type servers can be told apart in the UI --
                                 # falls back to a generic type label ("Jellyfin"/"Emby")
                                 # everywhere it's displayed when unset/blank.
    url: str = ""
    token: Optional[str] = None    # Plex
    apiKey: Optional[str] = None   # Jellyfin/Emby
    pin: Optional[str] = None      # Silo: PIN of the main profile, if it has one
    # Silo has no thumb image slot it lets apps set, and shows the backdrop as
    # the thumb: send thumb art to Silo's backdrop instead (v1.9.98, opt-in).
    thumbArtAsBackdrop: bool = False
    # Jellyfin/Emby keep a list of backdrops per title. True: a sent backdrop
    # replaces them all. False: it only takes the first one's place (v2.3).
    replaceAllBackdrops: bool = True
    enabled: bool = True


class PlexSettings(BaseModel):
    url: str = ""
    token: str = ""
    movieLibraryName: str = ""
    movieLibraryNames: List[str] = Field(default_factory=list)
    libraryMappings: List[Dict[str, Any]] = Field(default_factory=list)
    tvShowLibraryName: str = ""
    tvShowLibraryNames: List[str] = Field(default_factory=list)
    tvShowLibraryMappings: List[Dict[str, Any]] = Field(default_factory=list)
    sendLogosToPlex: bool = False
    # Set automatically when the user removes Plex in Settings → Connections
    # (a previously-saved URL is saved as empty). While true, PLEX_URL/PLEX_TOKEN
    # environment variables are ignored, so a removed Plex can't silently come
    # back on the next container restart. Cleared again as soon as a Plex URL
    # is saved. Managed server-side -- the frontend never needs to send it.
    ignoreEnvCredentials: bool = False


class TMDBSettings(BaseModel):
    apiKey: str = ""


class TVDBSettings(BaseModel):
    apiKey: str = ""
    comingSoon: bool = True


class FanartSettings(BaseModel):
    apiKey: str = ""


class OMDbSettings(BaseModel):
    # OMDb API key (free at omdbapi.com): awards for the overlay starter pack (v2.0.3).
    apiKey: str = ""


class MDBListSettings(BaseModel):
    apiKey: str = ""
    # What fills the overlay fields audience_rating / critic_rating (0-10, like
    # Kometa's): "server" (the first enabled media server that has a rating),
    # "plex", "jellyfin" (Jellyfin or Emby), "silo", or an MDBList source: imdb, tmdb,
    # trakt, tomatoes, tomatoesaudience, metacritic, metacriticuser, letterboxd,
    # myanimelist, score. See server_ratings.py.
    audienceRatingSource: str = "server"
    criticRatingSource: str = "server"
    cacheDays: int = 7  # how long ratings and lists are reused before refetching


class WeTrakrSettings(BaseModel):
    # App key (client_id) from wetrakr.com Settings -> API. Reads public lists;
    # the sign-in for private lists is stored in list_source_auth, not here.
    clientId: str = ""


class SimklSettings(BaseModel):
    # client_id of an AUTH V2 app registered as "TV, devices & command line"
    # (simkl.com/settings/developer). Every SIMKL list read needs a sign-in.
    clientId: str = ""


class FloppySettings(BaseModel):
    url: str = ""    # e.g. http://192.168.1.10:8000
    token: str = ""  # App token (Settings -> Integrations -> App tokens), scope lists:read


class MaintainerrSettings(BaseModel):
    url: str = ""     # e.g. http://192.168.1.10:6246 (a sub-path behind a proxy is fine)
    apiKey: str = ""  # optional; Maintainerr's API doesn't check it, a proxy might


class SeerrSettings(BaseModel):
    url: str = ""     # e.g. http://192.168.1.10:5055 (Seerr, Overseerr or Jellyseerr)
    apiKey: str = ""  # Seerr: Settings -> General -> API Key


class MediuxSettings(BaseModel):
    # MediUX's public API needs no key (v1.8.110); on unless switched off (v2.3.0-beta.10).
    enabled: bool = True
    apiKey: str = ""  # no longer used; kept so older settings round-trip
    # Stage 2 (Quirk #250): up to 5 creator usernames, best first; titles retry until
    # they get the best-ranked creator available.
    creatorRanking: List[str] = Field(default_factory=list)
    retryUnranked: bool = False
    retryUnrankedDays: int = 90
    # pr-116 edits (mediux_upgrade): followed sets switch to a higher-ranked creator's set.
    switchToRanked: bool = False
    switchHandPicked: bool = False
    # v2.3.0-beta.12: art sent untouched uses MediUX's smaller JPG (custom_posters.mediux_send).
    optimizedImages: bool = False


class ImageQualitySettings(BaseModel):
    outputFormat: str = "jpg"  # jpg, png, webp
    jpgQuality: int = 95
    pngCompression: int = 6
    webpQuality: int = 90
    # v2.2.0: what posters are uploaded to media servers as. "png" (default): lossless,
    # larger, slower to make. "jpeg": jpgQuality above, about 6x smaller on the server.
    serverUploadFormat: str = "png"
    # v2.2.0-beta.18: title cards have their own: "jpeg" (default) at titleCardJpgQuality,
    # or "png". A 16:9 photo-like card is about a fifth of the PNG size as JPEG.
    titleCardUploadFormat: str = "jpeg"
    titleCardJpgQuality: int = 85


class PerformanceSettings(BaseModel):
    concurrentRenders: int = 2
    tmdbRateLimit: int = 40  # requests per 10 seconds
    tvdbRateLimit: int = 20
    memoryLimit: int = 2048  # MB
    useOverlayCache: bool = True  # Pre-generate overlay effects for faster batch rendering
    trustedProxies: str = "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128"
                                # Comma/newline-separated IPs or CIDR ranges that bypass
                                # Simposter's own internal per-IP API rate limiter entirely
                                # -- see RateLimitMiddleware._is_trusted(). Defaults to every
                                # private/local IP range: this app's whole security model is
                                # a trusted local network with no auth gate (CLAUDE.md Quirk
                                # #11), so a request from anywhere on the LAN -- a reverse
                                # proxy in front of Simposter especially -- should never trip
                                # a limit meant for one over-eager browser tab (the Logs
                                # page's auto-refresh being the case that was user-reported).
                                # This Pydantic default only matters for a brand-new
                                # UISettings() object built in-process before any DB row
                                # exists; the real, persisted default every existing/fresh
                                # install actually gets comes from init_database()'s
                                # one-time seed (database.py), which the rate limiter's own
                                # direct db.get_setting() read relies on.


# The one default list of cleanup categories (scheduler.py, ui_settings.py and the
# Settings page used to carry their own, different copies).
_DEFAULT_CLEANUP_CATEGORIES = [
    "poster_cache", "logo_cache", "backdrop_cache", "square_art_cache",
    "overlay_effect_cache", "uploaded_files", "overlay_assets", "poster_history", "poster_api_renders", "clean_base",
    "title_card_base",
    "poster_renders", "drift_sent", "history_thumbnails",
]


class SchedulerSettings(BaseModel):
    enabled: bool = False
    cronExpression: str = "0 1 * * *"
    libraryId: Optional[Union[str, int]] = None
    libraryIds: List[str] = Field(default_factory=list)
    # Scheduled cleanup (backend/api/cleanup.py) -- off by default like every other
    # automated/destructive-adjacent feature in this app, even though it's fully
    # reversible via the cleanup trash. Cron rather than a simple interval to match
    # the existing library-scan schedule's own UX/mechanism above.
    cleanupEnabled: bool = False
    cleanupCronExpression: str = "0 3 * * 0"  # weekly, Sunday 3 AM
    cleanupCategories: List[str] = Field(default_factory=lambda: list(_DEFAULT_CLEANUP_CATEGORIES))
    cleanupHistoryDays: int = 180


class AutomationSettings(BaseModel):
    """Settings for automatic poster generation via webhooks"""
    webhookAutoSend: bool = True
    webhookAutoLabels: str = "Simposter"
    labelToAdd: str = ""  # Optional label applied to a Plex item after a poster is sent
                           # successfully — the opposite direction from webhookAutoLabels
                           # (which strips a pre-existing label), see plex_add_label().
    webhookAlwaysRegenerateSeason: bool = False
    webhookSecret: str = ""
    existingContentMode: str = "resend"  # "regenerate" or "resend"; v1.9.158: new installs send the saved copy
    retryUntilTemplateMet: bool = False
    retryIntervalHours: int = 24
    retryMaxAttempts: int = 0
    kometaCompatibility: bool = False  # When true, any newly-added library automatically
                                        # gets "Overlay" added to its Default Labels to
                                        # Remove — see SettingsView.vue's saveSettings()
    reuseCachedPosterDays: float = 0  # 0 = disabled. When > 0, an item that looks "new" to
                                       # Simposter (never-before-seen rating_key) but has a
                                       # recently-sent poster on file for the same TMDb ID
                                       # gets that cached poster resent instead of a fresh
                                       # render/send — protects against a Radarr/Sonarr
                                       # re-grab (or e.g. UMTK re-downloading a trailer)
                                       # causing Plex to re-match an item under a new
                                       # rating_key, which otherwise looks identical to a
                                       # genuinely new library addition. See
                                       # get_reuse_cached_poster_days() in config.py.
    preferredPosterServer: str = "plex-1"  # DEPRECATED, no longer read by anything -- superseded
                                             # by the per-group LibraryGroup.preferredServerId
                                             # field (a single global choice applied to every
                                             # merged group at once wasn't granular enough once
                                             # a real install had more than one linked group).
                                             # Field kept only so an existing stored value on an
                                             # already-upgraded install round-trips harmlessly
                                             # through GET/POST /api/ui-settings; no UI edits it
                                             # anymore.


class NotificationSettings(BaseModel):
    """Settings for Discord and other notifications"""
    discordEnabled: bool = False
    discordWebhookUrl: str = ""
    discordNotifyLibraries: List[str] = Field(default_factory=list)
    discordNotifyBatch: bool = True
    discordNotifyManual: bool = True
    discordNotifyWebhook: bool = True
    discordNotifyAutoGenerate: bool = True
    discordNotifyMediaMirror: bool = True
    discordNotifyMediuxFollow: bool = True
    discordNotifyOverlayRefresh: bool = True
    discordNotifyAppUpdates: bool = True
    appriseEnabled: bool = False
    appriseUrls: List[str] = Field(default_factory=list)
    appriseNotifyLibraries: List[str] = Field(default_factory=list)
    appriseNotifyBatch: bool = True
    appriseNotifyManual: bool = True
    appriseNotifyWebhook: bool = True
    appriseNotifyAutoGenerate: bool = True
    appriseNotifyMediaMirror: bool = True
    appriseNotifyMediuxFollow: bool = True
    appriseNotifyOverlayRefresh: bool = True
    appriseNotifyAppUpdates: bool = True


class LibraryGroupMember(BaseModel):
    """One (server, library) pair inside a LibraryGroup -- e.g. Plex's
    'Movies' library, or Jellyfin's 'Movies-HD' library."""
    serverId: str
    libraryId: str
    libraryName: str = ""  # Display-only snapshot from the last time this member was
                            # added/refreshed -- never used for matching, only so the
                            # UI can show a name without a live per-server lookup.


class MediaMirrorConfig(BaseModel):
    """Media Mirror (Quirk #123) -- designates one member of a LibraryGroup as
    "the truth" and one or more other members as mirror targets, so the
    same poster/logo/backdrop/square-art a user maintains on their primary
    server automatically gets copied to every other linked server, instead
    of each server's art drifting independently. Nested directly on the
    owning LibraryGroup (not a separate top-level settings list) -- mirroring
    is inherently a property of one specific group's membership, matching
    how mergeItems/preferredServerId already live on the group itself."""
    enabled: bool = False
    sourceServerId: Optional[str] = None
    targetServerIds: List[str] = Field(default_factory=list)
    assetTypes: List[str] = Field(default_factory=list)  # subset of poster/logo/backdrop/square_art/thumb_art
    scheduleEnabled: bool = False
    scheduleCron: Optional[str] = None
    lastRunAt: Optional[str] = None
    lastRunStats: Optional[dict] = None  # {"checked", "updated", "skipped", "unmapped", "failed"}
    # Movie-group-only (Collections ride on the owning "movie" LibraryGroup,
    # not a separate media_type -- see api_collections()). Off by default so
    # every existing Media Mirror config is a strict no-op for this. Reuses
    # the SAME sourceServerId/targetServerIds above (same reasoning as the
    # original comment here: mirroring collections in a different direction
    # than the movies they belong to wouldn't make sense) -- but gets its
    # OWN assetTypes list (`collectionAssetTypes`, defaults empty), not the
    # movie `assetTypes` above. A user who wants to mirror ONLY collections
    # (testing the feature, or a group where movies aren't ready to mirror
    # yet) previously had no way to do that -- `assetTypes` being empty
    # correctly meant "nothing to copy" for BOTH movies and collections,
    # since they shared the one list; unchecking every movie asset type
    # (the only way to say "skip movies") also silently zeroed out
    # collections. User-reported directly: "Media Mirror is missing a
    # source server, target server(s), or asset type(s)" with "Also mirror
    # Collections" checked and every movie asset type deliberately
    # unchecked.
    mirrorCollections: bool = False
    collectionAssetTypes: List[str] = Field(default_factory=list)
    lastRunCollectionStats: Optional[dict] = None


class OverlayRefreshConfig(BaseModel):
    """Scheduled overlay refresh for one Library Group (Quirk #166): re-checks
    every poster Simposter sent with overlays and re-renders the ones whose
    overlay would now come out differently. Edited only from the group's
    Overlay Refresh page; Settings saves keep the stored value."""
    enabled: bool = False
    scheduleCron: Optional[str] = None
    plexLabel: str = "Simposter-Overlay"  # added to Plex items that get an overlay; "" = none
    lastRunAt: Optional[str] = None
    lastRunStats: Optional[dict] = None


class PosterModeRule(BaseModel):
    """A per-group rule giving matching titles a poster mode (see poster_mode.py).
    source "plex_label": a title whose Plex copy has this label.
    source "arr_tag": a title with this tag in the group's linked Radarr/Sonarr
    (LibraryGroup.arrInstanceId). Both case-insensitive."""
    source: str = "plex_label"
    value: str
    mode: str  # overlay_only | leave_alone | mediux | mediux_overlay | full
    # pr-116 edits: a MediUX + overlays rule's own preset for the overlays on
    # its MediUX posters (None = the library's), and a MediUX rule's title card
    # preset whose overlays go on its MediUX title cards (None = the library's).
    overlayTemplateId: Optional[str] = None
    overlayPresetId: Optional[str] = None
    cardOverlayPresetId: Optional[str] = None
    # v1.9.89: mode "full" (Simposter design) with its own preset: titles with
    # this label or tag are drawn with it instead of the library's design preset.
    templateId: Optional[str] = None
    presetId: Optional[str] = None
    # v1.9.104: the rule's other pieces (backend/piece_plan.py). A piece left
    # out is the same as the library. season: {source: series|design|server,
    # templateId, presetId}; backdrop: {send: bool}; thumb / titlecard:
    # {send: bool, presetId}; titlecard also overlayPresetId (v1.9.128: with
    # send false, the server's own title cards get that preset's overlays).
    pieces: Optional[Dict[str, Any]] = None


class ArrInstance(BaseModel):
    """A Radarr or Sonarr connection (backend/arr_client.py). Read only: its
    tags feed poster mode rules. apiKey is masked on read like media server keys."""
    id: str
    type: str  # "radarr" | "sonarr"
    name: str = ""
    url: str = ""
    apiKey: str = ""
    enabled: bool = True
    # v1.9.70: add Simposter's own tags (simposter, simposter-overlay, ...) to
    # the titles it manages. Off unless ticked; the only write besides the webhook.
    tagTitles: bool = False


class LibraryGroup(BaseModel):
    """A user-defined set of libraries across different media servers that
    represent 'the same logical library' -- e.g. Plex 'Movies' + Jellyfin
    'Movies-HD' both feeding one merged 'Movies' view. Settings (auto-generate,
    labels) are unified across the whole group, not kept per-member -- the
    user explicitly chose this over independent per-server-library settings.
    See CLAUDE.md's Jellyfin-integration Quirks for the full design rationale."""
    id: str
    name: str
    mediaType: str  # "movie" | "tv"
    members: List[LibraryGroupMember] = Field(default_factory=list)
    autoGenerateEnabled: bool = False
    autoGeneratePresetId: Optional[str] = None
    autoGenerateTemplateId: Optional[str] = None
    # What webhooks and auto-generate send for a new title in this group (v1.9.80,
    # backend/auto_extras.py). Defaults are the behaviour before: the poster only.
    autoSendPoster: bool = True
    autoSendBackdrop: bool = False
    autoSendThumbArt: bool = False
    autoThumbPresetId: Optional[str] = None
    # v1.9.161: a backdrop preset the TMDb backdrop is drawn through; None sends it as it is.
    autoBackdropPresetId: Optional[str] = None
    # If a poster, logo or backdrop changes on the server (v1.9.83): off, list,
    # notify or resend, as poster_drift.ACTIONS. None: the History setting.
    onServerChange: Optional[str] = None  # None: the poster preset fitted to 16:9
    labelsToRemove: List[str] = Field(default_factory=list)
    preferredServerId: Optional[str] = None  # Which member's row wins when this group's
                                              # merged grid finds the same tmdb_id on more
                                              # than one server (database.py's
                                              # _dedupe_by_tmdb_id()). None = the function's
                                              # own default ('plex-1' if a Plex member
                                              # exists, else most-recently-updated) --
                                              # replaces the old global
                                              # automation.preferredPosterServer setting,
                                              # which applied the same choice to every
                                              # group at once; this is scoped per-group
                                              # instead, edited from that group's own
                                              # Linked Libraries section in Settings.
    mergeItems: bool = True  # Whether a title present on more than one of this group's
                              # linked servers collapses into a single card (True, the
                              # original/default behavior -- database.py's
                              # _dedupe_by_tmdb_id()) or shows as one card per server
                              # (False -- every server's copy of an item stays its own
                              # card). Per-group, not global, matching preferredServerId's
                              # own precedent -- a user may want one group merged and
                              # another kept separate. See CLAUDE.md's Jellyfin-integration
                              # Quirks.
    mirror: Optional[MediaMirrorConfig] = None
    overlayRefresh: Optional[OverlayRefreshConfig] = None
    # Manual cross-server collection matching. Collections match across a
    # group's servers by normalized title; this overrides that per collection.
    # Keyed "serverId:ratingKey" -> a match key: collections sharing a key are
    # treated as the same collection (merged card, send targets, Media Mirror),
    # and a collection with its own unique key is split from its title match.
    # Edited from the Collections page's "Collection matching" window.
    collectionMatchOverrides: Dict[str, str] = Field(default_factory=dict)
    # Poster mode rules (plex_label -> overlay_only/leave_alone). Applied after
    # every scan by poster_mode.evaluate_group(); manual modes win over them.
    posterModeRules: List[PosterModeRule] = Field(default_factory=list)
    # v1.9.43: the poster plan of every title no rule matches (None = Simposter
    # design): overlay_only | leave_alone | mediux | mediux_overlay.
    posterModeDefault: Optional[str] = None
    # v1.9.47: the preset whose overlays MediUX + overlays draws on this
    # library's MediUX posters (before the auto-generate preset).
    mediuxOverlayTemplateId: Optional[str] = None
    mediuxOverlayPresetId: Optional[str] = None
    # v1.9.90: what a MediUX title gets when no ranked creator has the piece.
    # None: the design preset when auto-generate is on (the older behaviour);
    # "none": keep the server's poster; else a preset id.
    mediuxFallbackTemplateId: Optional[str] = None
    mediuxFallbackPresetId: Optional[str] = None
    # v1.9.91: the title card preset for episodes no ranked creator (MediUX
    # first) or followed set has a card for; None: keep the server's image.
    cardFallbackPresetId: Optional[str] = None
    # v1.9.91: followed sets get fallback season posters (design preset) and
    # title cards (cardFallbackPresetId) for new seasons and episodes.
    followFallbacks: bool = False
    # v1.9.92: Automatic sends. Title cards for a new Simposter design show
    # (and new episodes of shows Simposter carded), with cardFallbackPresetId;
    # backdrop / thumb art for MediUX titles (MediUX first sends neither).
    autoSendTitleCards: bool = False
    # v1.9.128: keep the episodes' own images (the server's title cards) and
    # draw the overlays of this title card preset on them
    # (backend/title_card_overlays.py; Overlay Refresh keeps them up to date).
    titleCardOverlayPresetId: Optional[str] = None
    # v1.9.137: keep the server's own thumb art and draw the overlays of this
    # thumb art preset on it (backend/thumb_overlays.py; Jellyfin and Emby).
    thumbOverlayPresetId: Optional[str] = None
    # pr-116 edits: for a library whose titles get MediUX posters, the title
    # card preset whose overlays go on their MediUX title cards.
    mediuxCardOverlayPresetId: Optional[str] = None
    # pr-116 edits: "mediux" = title cards from the ranked MediUX creators for
    # shows whose posters are Simposter design (MediUX first shows get them
    # anyway); None = what the other title card fields say.
    titleCardSource: Optional[str] = None
    # v1.9.93: the artwork plan (backend/art_plan.py), a view of the fields
    # above: filled in when settings are read, written back into them when a
    # changed plan is saved. Never stored itself.
    artPlan: Optional[Dict[str, Any]] = None
    mediuxSendBackdrop: bool = False
    mediuxSendThumbArt: bool = False
    # v1.9.94: the backdrop's source ("mediux" / "server"; None = TMDb), what goes
    # out while no ranked creator has a MediUX backdrop ("server"; None = TMDb), and
    # "Keep pieces from one creator when possible" for MediUX titles.
    backdropSource: Optional[str] = None
    backdropWaiting: Optional[str] = None
    mediuxOneCreator: bool = False
    # v1.9.104: season posters of a TV library (backend/piece_plan.py): None =
    # the same as the show poster (as before), "design" = Simposter design with
    # seasonPresetId (None = the library's design preset), "server" = keep the
    # server's season posters.
    seasonSource: Optional[str] = None
    seasonTemplateId: Optional[str] = None
    seasonPresetId: Optional[str] = None
    # The Radarr (movie group) or Sonarr (show group) whose tags "arr_tag"
    # rules read: an ArrInstance id from UISettings.arrInstances, or None.
    arrInstanceId: Optional[str] = None


class PosterApiSettings(BaseModel):
    """Public poster API (/api/poster, /poster). Edited from the Poster API page."""
    enabled: bool = False
    key: str = ""  # empty = open access (a notice is shown in the UI)
    defaultMoviePreset: str = ""  # uniformlogo preset id; "" = first preset
    defaultTvPreset: str = ""
    waitSeconds: int = 10  # how long a request waits for a render before 302 to TMDb (2-30)
    retentionDays: int = 90  # rendered cache entries unserved this long are pruned
    # Library group (LibraryGroup.id) a request uses when it names none: which
    # library copy's poster is served and whose media info feeds overlay badges.
    # "" = any library (Plex copy first).
    movieGroup: str = ""
    tvGroup: str = ""


class PosterApiTarget(BaseModel):
    """Identifies a Poster API cache entry (type accepts the public route's aliases)."""
    type: str
    tmdb_id: int
    season: Optional[int] = None
    preset: Optional[str] = None
    group: Optional[str] = None  # library group id ("" / None = the default slot)


class PosterApiClearRequest(PosterApiTarget):
    source: Optional[str] = None  # rendered | pinned | library; None = every source


class PosterApiBulkRequest(BaseModel):
    """Regenerate or clear several Poster API tiles at once."""
    action: str  # "regenerate" | "clear"
    items: List[PosterApiClearRequest] = Field(default_factory=list)


class PosterApiPinRequest(BaseModel):
    type: str
    tmdb_id: int
    season: Optional[int] = None
    title: str = ""
    image_data: str  # data URL (data:image/...;base64,...)


class UISettings(BaseModel):
    theme: str = "neon"
    uiAnimations: bool = False
    posterDensity: int = 20
    deduplicateMovies: bool = False
    defaultSort: str = "added-desc"
    timezone: str = "UTC"
    saveLocation: str = "/config/output/{library}/{title} ({year}).jpg"  # Legacy field for backwards compatibility
    movieSaveLocation: str = "/config/output/{library}/{title} ({year}).jpg"
    tvShowSaveLocation: str = "/config/output/{library}/{title} ({year}).jpg"
    collectionSaveLocation: str = "/config/output/{library}/Collections/{title}.jpg"
    saveBatchInSubfolder: bool = False
    tvShowSaveMode: str = "flat"  # "flat" (all in one folder with prefixes) or "nested" (each show in its own folder)
    saveToAssetFolderOnSend: bool = False  # When true, "Send to Plex" also writes the render to the
    # configured local asset folder (via the same template as "Save to Disk") instead of the hidden
    # internal resend cache — the asset-folder file becomes the resend source.
    defaultLabelsToRemove: Union[List[str], Dict[str, List[str]]] = Field(default_factory=list)
    defaultTvLabelsToRemove: Union[List[str], Dict[str, List[str]]] = Field(default_factory=list)
    plex: PlexSettings = Field(default_factory=PlexSettings)
    tmdb: TMDBSettings = Field(default_factory=TMDBSettings)
    tvdb: TVDBSettings = Field(default_factory=TVDBSettings)
    fanart: FanartSettings = Field(default_factory=FanartSettings)
    mdblist: MDBListSettings = Field(default_factory=MDBListSettings)
    omdb: OMDbSettings = Field(default_factory=OMDbSettings)
    posterApi: PosterApiSettings = Field(default_factory=PosterApiSettings)
    wetrakr: WeTrakrSettings = Field(default_factory=WeTrakrSettings)
    simkl: SimklSettings = Field(default_factory=SimklSettings)
    floppy: FloppySettings = Field(default_factory=FloppySettings)
    maintainerr: MaintainerrSettings = Field(default_factory=MaintainerrSettings)
    seerr: SeerrSettings = Field(default_factory=SeerrSettings)
    mediux: MediuxSettings = Field(default_factory=MediuxSettings)
    imageQuality: ImageQualitySettings = Field(default_factory=ImageQualitySettings)
    performance: PerformanceSettings = Field(default_factory=PerformanceSettings)
    scheduler: SchedulerSettings = Field(default_factory=SchedulerSettings)
    automation: AutomationSettings = Field(default_factory=AutomationSettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)
    apiOrder: List[str] = Field(default_factory=lambda: ["tmdb", "tvdb", "fanart", "mediux"])
    onboarding_completed: bool = False
    # v1.9.99: the "What's new in v2" walkthrough was finished or skipped.
    # Installs set up with the v2 wizard set it when the wizard ends.
    v2_tour_completed: bool = False
    # v1.9.139: the newest version whose What's new was seen, kept on the
    # server so every browser agrees (set by POST /api/ui-settings/last-seen-version).
    last_seen_version: Optional[str] = None
    mediaServers: List[MediaServerEntry] = Field(default_factory=list)
    libraryGroups: List[LibraryGroup] = Field(default_factory=list)
    arrInstances: List[ArrInstance] = Field(default_factory=list)

class PlexLogoSendRequest(BaseModel):
    rating_key: str
    logo_url: Optional[str] = None   # external URL to download
    logo_data: Optional[str] = None  # base64 data URL (for uploads)
    is_tv: bool = False
    library_id: Optional[str] = None
    notify: bool = True  # False when the editor sends one combined notification itself


class PlexBackdropSendRequest(BaseModel):
    rating_key: str
    art_url: Optional[str] = None   # external URL to download
    art_data: Optional[str] = None  # base64 data URL (for uploads)
    is_tv: bool = False
    is_collection: bool = False
    library_id: Optional[str] = None
    notify: bool = True  # False when the editor sends one combined notification itself


class PlexSquareArtSendRequest(BaseModel):
    # Plex's squareArts endpoint is a genuinely separate slot from posters/arts,
    # confirmed against python-plexapi's SquareArtMixin source (not a guess) --
    # POST /library/metadata/{ratingKey}/squareArts, image type "backgroundSquare".
    rating_key: str
    art_url: Optional[str] = None   # external URL to download
    art_data: Optional[str] = None  # base64 data URL (for uploads)
    is_tv: bool = False
    is_collection: bool = False
    library_id: Optional[str] = None


class PlexSendRequest(BaseModel):
    template_id: str
    preset_id: str  # ADD THIS
    rating_key: str
    background_url: Optional[str] = None  # Keep for extracting tmdb_id; empty for collections (no photo background)
    logo_url: Optional[str] = None  # Can be removed
    options: Optional[Dict[str, Any]] = None  # Can be removed
    labels: Optional[List[str]] = None
    library_id: Optional[str] = None  # For history tracking
    is_tv: bool = False  # Needed for the "save to asset folder on send" template resolution
    is_collection: bool = False  # True when sending a Plex collection poster (uses /library/collections/ instead of /library/metadata/)
    season_index: Optional[int] = None  # Set when sending a specific season's poster
    notify: bool = True  # False when the editor sends one combined notification itself


class LabelsResponse(BaseModel):
    labels: List[str]


class LabelsRemoveRequest(BaseModel):
    labels: List[str]


class MovieBatchRequest(BaseModel):
    rating_keys: List[str]
    template_id: str
    preset_id: Optional[str] = None
    background_url: Optional[str] = None
    logo_url: Optional[str] = None
    options: dict
    send_to_plex: bool = False
    save_locally: bool = False
    labels: List[str] = []
    library_id: Optional[str] = None
    fallbackPosterAction: Optional[str] = None
    fallbackPosterTemplate: Optional[str] = None
    fallbackPosterPreset: Optional[str] = None
    fallbackLogoAction: Optional[str] = None
    fallbackLogoTemplate: Optional[str] = None
    fallbackLogoPreset: Optional[str] = None
    send_logos_to_plex: bool = False
    send_only_if_ideal: bool = False  # Skip Plex upload if the render still needs_retry (used by the retry queue)
    # MediUX creator ranking (Quirk #250): set by the retry job for a creator wait --
    # don't upload unless the pick is better ranked than mediux_sent_creator.
    mediux_guard: bool = False
    mediux_no_downgrade: bool = False  # rows with another reason too: never a lower-ranked creator
    mediux_sent_creator: Optional[str] = None
    require_textless_poster: bool = False  # Forces needs_retry=True until the selected poster is genuinely
    # textless, regardless of fallbackPosterAction -- set only when resolving a manually-queued
    # RETRY_REASON_MANUAL_TEXTLESS retry item (database.py), since the ordinary needs_retry check
    # doesn't catch a missing textless poster when fallbackPosterAction is "continue" (the default).
    include_leave_alone: bool = False  # Poster modes: also process titles set to Leave alone (an explicit override)
    request_id: Optional[str] = Field(None, max_length=100)  # v2.1.14: one-time id per press (backend/request_once.py)
    send_backdrops: bool = False  # v1.9.71: also send a backdrop (backend/batch_art.py)
    send_thumb_art: bool = False  # v1.9.71: also send Thumb Art (Jellyfin/Emby)
    thumb_preset_id: Optional[str] = None  # v1.9.77: a thumb art preset; None = the poster preset fitted to 16:9
    backdrop_preset_id: Optional[str] = None  # v1.9.161: a backdrop preset; None = the backdrop as it is
    batch_subfolder: Optional[str] = None  # Server-computed once per batch run; any client value is overwritten
    targets: List[str] = []  # Non-Plex server_ids to ALSO sync the rendered poster/logo to, in
    # addition to whatever send_to_plex already does (or doesn't) -- purely additive, does not
    # replace send_to_plex (unlike ResendTarget/ResendCachedRequest's single-list model, since
    # send_to_plex already gates a large block of Plex-only side effects -- label add/remove,
    # retry-queue resolution, "sent_to_plex" history -- that shouldn't change shape here). Each
    # requested target is further scoped server-side to only the servers actually linked to this
    # batch's library via a Library Group (see CLAUDE.md Quirk #95's identical webhook-sync fix)
    # -- a target that isn't linked is silently skipped, never blindly synced to. 'plex-1' in this
    # list is a no-op (Plex already has its own real send path via send_to_plex).
    source_server_id: Optional[str] = None  # Which server `library_id` itself belongs to -- i.e. the
    # server of the LIBRARY GROUP ANCHOR this batch is being browsed/sent from, not necessarily the
    # server any one selected item's rating_key resolves to (a merged item can display under a
    # different server's identity than the group's own anchor). None/omitted defaults to "plex-1" at
    # the call site, matching every pre-Phase-8a caller's implicit assumption. Required (non-"plex-1")
    # for `targets` to resolve anything at all when browsing a Plex-less, Jellyfin/Emby-anchored
    # LibraryGroup (Quirk #116/#132) -- without it, sync_render_to_linked_servers() looks for a
    # ("plex-1", library_id) member pair that can never exist for that group.


class TVShowBatchRequest(BaseModel):
    rating_keys: List[str]
    template_id: str
    preset_id: Optional[str] = None
    background_url: Optional[str] = None
    logo_url: Optional[str] = None
    options: dict
    send_to_plex: bool = False
    save_locally: bool = False
    labels: List[str] = []
    library_id: Optional[str] = None
    include_series: bool = True   # Render the series-level poster
    include_seasons: bool = True  # Render individual season posters
    fallbackPosterAction: Optional[str] = None
    fallbackPosterTemplate: Optional[str] = None
    fallbackPosterPreset: Optional[str] = None
    send_logos_to_plex: bool = False
    send_only_if_ideal: bool = False  # Skip Plex upload if the render still needs_retry (used by the retry queue)
    # MediUX creator ranking (Quirk #250): set by the retry job for a creator wait --
    # don't upload unless the pick is better ranked than mediux_sent_creator.
    mediux_guard: bool = False
    mediux_no_downgrade: bool = False  # rows with another reason too: never a lower-ranked creator
    mediux_sent_creator: Optional[str] = None
    require_textless_poster: bool = False  # See MovieBatchRequest's field of the same name.
    include_leave_alone: bool = False  # Poster modes: also process titles set to Leave alone (an explicit override)
    request_id: Optional[str] = Field(None, max_length=100)  # v2.1.14: one-time id per press (backend/request_once.py)
    send_backdrops: bool = False  # v1.9.71: see MovieBatchRequest
    send_thumb_art: bool = False
    thumb_preset_id: Optional[str] = None  # v1.9.77: a thumb art preset; None = the poster preset fitted to 16:9
    backdrop_preset_id: Optional[str] = None  # v1.9.161: a backdrop preset; None = the backdrop as it is
    batch_subfolder: Optional[str] = None  # Server-computed once per batch run; any client value is overwritten
    targets: List[str] = []  # See MovieBatchRequest.targets -- covers both series- and season-level
    # posters/logos (JellyfinClient gained real season-level item resolution in Quirk #100; the
    # earlier "series-level only" limitation this comment used to describe is closed).
    source_server_id: Optional[str] = None  # See MovieBatchRequest.source_server_id.


# Legacy batch request - kept for backward compatibility
class BatchRequest(BaseModel):
    rating_keys: List[str]
    request_id: Optional[str] = Field(None, max_length=100)  # v2.1.14: one-time id per press (backend/request_once.py)
    template_id: str
    preset_id: Optional[str] = None
    background_url: Optional[str] = None
    logo_url: Optional[str] = None
    options: dict
    send_to_plex: bool = False
    save_locally: bool = False
    labels: List[str] = []
    library_id: Optional[str] = None
    include_seasons: bool = False  # TV shows: render all seasons instead of series poster
    batch_subfolder: Optional[str] = None  # Server-computed once per batch run; any client value is overwritten


# Overlay Configuration schemas
class OverlayElement(BaseModel):
    type: str  # "video_badge" | "audio_badge" | "edition_badge" | "streaming_platform_badge" | "studio_badge" | "custom_image" | "full_cover_image" | "text_label"
               # Legacy aliases (still render, hidden from UI): "resolution_badge" | "codec_badge" | "label_badge"
    position_x: float = 0.5  # 0.0 to 1.0 (left to right)
    position_y: float = 0.5  # 0.0 to 1.0 (top to bottom)
    width: Optional[float] = None  # Width as percentage of poster width (0.0 to 1.0)
    height: Optional[float] = None  # Height as percentage of poster height (0.0 to 1.0)
    max_width: Optional[int] = None  # Max width in pixels
    max_height: Optional[int] = None  # Max height in pixels
    scale: Optional[float] = None  # Scale multiplier for images (0.1 to 2.0), applied before width/height
    anchor: Optional[str] = None  # Image anchor: "top-left"|"top-center"|"top-right"|"center-left"|"center"|"center-right"|"bottom-left"|"bottom-center"|"bottom-right" (default: "center")
    asset_id: Optional[str] = None  # For custom_image/full_cover_image: reference to overlay_assets. full_cover_image ignores position/width/height/scale/anchor — always stretches to the full canvas.
    text: Optional[str] = None  # For text_label: the text to display
    font_family: Optional[str] = None  # For text_label
    font_size: Optional[int] = None  # For text_label
    font_weight: Optional[str] = None  # For Kometa-placed text: "400"/"700" (default "700"); Kometa imports set "400" since Kometa has no weight
    font_color: Optional[str] = None  # For text_label
    label_name: Optional[str] = None  # For label_badge: Plex label to check
    show_if_label: Optional[str] = None  # Show only if this Plex label is present
    hide_if_label: Optional[str] = None  # Hide if this Plex label is present
    metadata_field: Optional[str] = None  # Metadata field to check (e.g., "video_resolution", "audio_codec")
    badge_modes: Optional[Dict[str, str]] = None  # Maps metadata value -> "none" | "text" | "image" | "url"
    badge_assets: Optional[Dict[str, str]] = None  # Maps metadata value -> asset_id (e.g., {"4k": "asset-123"})
    badge_texts: Optional[Dict[str, str]] = None  # Maps metadata value -> custom display text (e.g., {"1080": "HD"})
    badge_scales: Optional[Dict[str, float]] = None  # Maps metadata value -> scale multiplier (image/url mode only)
    badge_anchors: Optional[Dict[str, str]] = None  # Maps metadata value -> anchor point (image/url mode only)
    badge_urls: Optional[Dict[str, str]] = None  # Maps metadata value -> image URL (url mode only)
    slug_aliases: Optional[Dict[str, str]] = None  # Maps TMDb slug -> canonical asset slug (e.g., {"cj-enm-studios": "cj-entertainment-studios"})
    text_align: Optional[str] = None  # "left" | "center" | "right" (default: "center")

    # --- Overlay engine v2 (backend/overlay_engine.py); all optional ---
    name: Optional[str] = None  # Element name, used by suppress
    group: Optional[str] = None  # Only the highest-weight element of a group renders
    weight: Optional[float] = None
    suppress: Optional[List[str]] = None  # Names of elements hidden when this one renders
    conditions: Optional[List[Dict[str, Any]]] = None  # [{"field", "op", "value"}], all must pass
    placement: Optional[str] = None  # "kometa" = align/offset placement below; default = position_x/y
    horizontal_align: Optional[str] = None  # left | center | right
    vertical_align: Optional[str] = None  # top | center | bottom
    horizontal_offset: Optional[Union[int, float, str]] = None  # Kometa 1000x1500 units, or "10%"
    vertical_offset: Optional[Union[int, float, str]] = None
    back_color: Optional[str] = None  # #RRGGBB or #RRGGBBAA
    back_width: Optional[float] = None
    back_height: Optional[float] = None
    back_radius: Optional[float] = None
    back_padding: Optional[float] = None
    back_align: Optional[str] = None  # where content sits inside the back box (default center)
    back_line_color: Optional[str] = None
    back_line_width: Optional[float] = None
    url: Optional[str] = None  # External image for a kometa-placed element
    font_path: Optional[str] = None  # Font file, relative to the config dir
    stroke_width: Optional[float] = None
    stroke_color: Optional[str] = None
    box_only: Optional[bool] = None  # Kometa "backdrop": draw only the back box
    countdown_to: Optional[str] = None  # {countdown} target: YYYY-MM-DD (fixed) or MM-DD (yearly)
    font_style: Optional[str] = None  # Named style of a variable font (Kometa font_style)
    # Image drawn next to a text layer (Kometa text addon); the image is asset_id/url
    addon_position: Optional[str] = None  # left | right | top | bottom
    addon_offset: Optional[float] = None  # gap between text and image, Kometa px
    addon_align: Optional[str] = None  # start | center | end: cross-axis alignment, default center (Kometa)
    addon_scale: Optional[float] = None
    # "seerr_avatar": the image (of an image layer, or next to a text layer) is
    # the first Seerr requester's avatar instead of asset_id/url
    image_source: Optional[str] = None
    avatar_round: Optional[bool] = None  # Seerr avatar cut to a circle (default true)
    blur_amount: Optional[float] = None  # type "blur": Kometa blur(N), 1-100
    # Kometa queue: selected layers take these positions, highest weight first
    queue: Optional[str] = None
    queue_positions: Optional[List[Dict[str, Any]]] = None
    # v2.1.2: a stack instead of fixed positions: the first layer at a corner
    # (horizontal/vertical_align + offsets), the rest one after another
    # (direction down/up/right/left, gap and offsets in Kometa px, max layers).
    queue_stack: Optional[Dict[str, Any]] = None


class OverlayConfigSaveRequest(BaseModel):
    id: str
    name: str
    elements: List[OverlayElement]
    streaming_region: str = "US"  # ISO 3166-1 alpha-2 region for TMDb watch provider lookups
    # Conditions for the whole overlay: when any fails, none of its layers draw.
    conditions: Optional[List[Dict[str, Any]]] = None
    # Notes / credits shown with the overlay (None keeps the stored ones).
    notes: Optional[str] = None
    # v1.9.128: "card" (made for a 16:9 title card) or "poster"; the editor opens
    # it in that shape. None keeps the stored one.
    shape: Optional[str] = None


class OverlayConfigDeleteRequest(BaseModel):
    id: str


class OverlayAssetUploadRequest(BaseModel):
    id: str
    name: str
    file_type: str
    width: int
    height: int


class OverlayAssetDeleteRequest(BaseModel):
    id: str


# Radarr webhook schemas removed
