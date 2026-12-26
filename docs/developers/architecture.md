# Simposter Architecture & Execution Flow

This document explains how Simposter starts, how the backend and frontend interact, and what the key modules/functions do. It is written for developers who want a deeper, code-level understanding rather than a deployment guide.

---

## Runtime Overview

- **Frontend**: Vue 3 + Vite (`frontend/`). Builds to static assets; during development Vite serves the SPA, in production FastAPI serves the built assets.
- **Backend**: FastAPI (`backend/`) with routers under `backend/api/`. Entrypoint is `backend/main.py`.
- **Database**: SQLite at `config/settings/simposter.db` (or `SETTINGS_DIR/simposter.db`). Accessed via helpers in `backend/database.py`.
- **External services**: Plex (library metadata/posters), TMDb (movies metadata/posters/logos), TVDB (TV shows metadata/posters/logos), Fanart.tv (HD clearlogos)
- **Images**: Posters/logos fetched from multiple sources and cached; rendered via templates with fallback support; returned to the frontend or saved to disk and/or Plex.

---

## Startup Flow

### 1. Backend Initialization (`backend/main.py`)
- Loads configuration from `backend/config.py` (environment variables + database fallbacks)
- Mounts all API routers from `backend/api/`
- Calls `init_database()` to ensure tables exist and run version checks
- Initializes APScheduler (`init_scheduler()`) and restores any saved schedules from database

### 2. Database Initialization (`backend/database.py`)
- `_get_db_path()` determines where `simposter.db` lives (uses `SETTINGS_DIR`/`CONFIG_DIR`)
- `init_database()` creates/migrates tables, migrates legacy `ui_settings` to `settings`, then calls `check_and_update_version()`
- `check_and_update_version()` compares stored `app.version` (from `settings` table) with `frontend/src/version.ts`
- On version change: calls `_backup_database()` to create `simposter_vX.Y.Z.db.bak`, then updates the stored version

**Tables created:**
- `settings` — Key/value pairs + category for UI settings and app version
- `presets` — Template/preset storage with options JSON (`options_json`/`season_options_json`)
- `poster_history` — Poster generation history tracking
- `movie_cache` — Cached Plex/TMDb movie data; also holds poster/logo URLs and Plex media metadata (resolution, codec, audio, edition) as columns, not separate tables
- `tv_cache` — Cached Plex/TVDB TV show data (same shape as `movie_cache`, plus seasons)
- `collection_cache` — Cached Plex Collections
- `label_cache` / `tv_label_cache` — Plex labels per item
- `overlay_configs`, `overlay_assets` — Overlay configuration and badge assets
- `streaming_provider_cache` — TMDb watch provider results per `(tmdb_id, media_type, region)`, 7-day TTL
- `poster_retry_queue` — Items whose render didn't meet ideal template conditions, pending re-attempt

### 3. Scheduler Initialization (`backend/scheduler.py`)
- `init_scheduler()` creates background scheduler daemon
- Reads scheduler settings from database
- If enabled, restores cron schedule for automatic library scans

### 4. Frontend Initialization (Dev vs Prod)
- **Dev**: Vite serves the SPA and proxies API calls to FastAPI
- **Prod**: FastAPI serves the built `dist/` assets; frontend calls `/api/*`

---

## Backend Deep Dive

### Configuration (`backend/config.py`)
- **`settings = Settings()`**: Pydantic `BaseSettings` that reads `.env` and environment variables
- **`_load_ui_settings_fallback()`**: Loads UI settings from database or JSON if env vars are absent
- **`resolve_library_ids()` / `resolve_library_id()`**: Map Plex library names/IDs to numeric section IDs
- **`plex_headers()`**: Returns Plex authentication headers
- **`get_plex_movies()`**: Hits Plex sections, builds `Movie` objects, caches them

### Database (`backend/database.py`)
- **`_get_db_path()`**: Computes the SQLite path based on env/config
- **`_configure_conn()`**: Applies WAL mode, sync settings, busy_timeout defaults
- **`get_db()` (context manager)**: Yields a configured SQLite connection; used across API modules
- **`get_db_version()` / `set_db_version()`**: Store/read `app.version` in the `settings` table
- **`get_app_version()`**: Reads `frontend/src/version.ts`
- **`_backup_database(db_version)`**: Copies `simposter.db` to `simposter_v<db_version>.db.bak` before version bumps
- **`check_and_update_version()`**: Compares database/app versions, triggers backup, then writes new version
- **`init_database()`**: Creates tables, migrates legacy `ui_settings`, seeds indexes, then calls `check_and_update_version()`

### Logos (`backend/simposter_assets.py`, `backend/tmdb_logos.py`)
- Since v2.1.7, badges in "TMDb logo" mode (the `asset` badge mode) and title logo layers use TMDb's own logos; the `logos/` collection in simposter-assets is no longer read.
- **`get_asset_url(slug, company_id=None, logo_path=None, region="US")`**: the title's own TMDb `logo_path` (studio or streaming service, from the overlay pre-pass) first, then a company's logo by id, then `tmdb_logos.logo_path_for_slug()` (a streaming service in the region, a TV network from TMDb's daily network export, a company search), returning an `image.tmdb.org` URL or `None`.
- `asset_url(path)` still links simposter-assets files (starter and preset previews).

### Key API Routers (`backend/api/`)

#### `version_info.py`
- `get_version_info` (GET `/version-info`) — Returns `version`, `branch`, `docker_tag`, `display_version`, `update_available`, `latest_version`, `update_url`
- `get_current_version()`: Reads from `frontend/src/version.ts`, falls back to `build-info.json` (Docker builds)
- `get_git_branch()`: Checks `GIT_BRANCH` env var → `git rev-parse` → `.git/HEAD` → `build-info.json`
- `get_docker_tag()`: Checks `DOCKER_TAG` env var → `build-info.json`
- `check_for_updates()`: reads `frontend/src/version.ts` for the running branch from `raw.githubusercontent.com` and compares versions. Also reads `branches.json` from `main`, so users of a merged, retired or deleted branch are told where to move (`branch_status`, `branch_move_to`, `branch_message`). Cached for an hour; `DISABLE_UPDATE_CHECK=1` turns it off, `SIMPOSTER_GITHUB_REPO` overrides the repo
- **`build-info.json`**: Written at Docker build time (`RUN ... echo {...} > /app/build-info.json`) with `git_branch`, `app_version`, `docker_tag`; read at runtime when git/version.ts are unavailable

#### `movies.py`
- `api_movies` — List movies (cached DB if fresh, otherwise Plex)
- `api_movie_poster` — Fetch/cached poster bytes or JSON metadata
- `api_movie_labels` / `api_movie_labels_bulk` — Fetch Plex labels
- `api_tmdb_images` — Merge TMDb + Fanart images respecting priority
- `api_scan_library` — Walk Plex library, cache movies/posters/labels (in `library_scan.py`, included into this router)
- Local asset routes are in `local_assets.py` (also included into this router); poster/logo/art cache helpers are in `asset_cache.py`

#### `tv_shows.py`
- `api_tv_shows` — List TV shows (cached DB if fresh, otherwise Plex)
- `api_tv_show_poster` — Fetch/cached TV show poster with metadata
- TVDB metadata integration with season/episode support

#### `preview.py`
- `api_preview` — Compose poster with template/options; returns base64 JPEG
- Supports logo/poster fallback to different template/preset when assets missing
- **`skip_fallback`**: When `True` (sent by the manual editor), no fallback is applied — selected preset always renders as-is
- Respects JPEG quality settings from database

#### `save.py`
- `save_rendered` — Save rendered poster locally and/or send to Plex
- Optional label handling (add/remove Plex labels)
- Uses JPEG quality from settings

#### `batch.py`
- `/api/batch-movies` / `/api/batch-tv-shows` — Process multiple movies/TV shows with template/preset (a legacy combined `/api/batch` endpoint still exists for backward compatibility)
- `_process_single_movie()` (`batch_movie.py`), `_process_single_tv_show()` (`batch_tv.py`) and `_render_and_save_poster()` (`batch_render.py`) — the shared per-item render functions batch, webhook, auto-generate, and the retry queue all funnel through. Shared batch status and per-server send helpers are in `batch_shared.py`; `batch.py` re-exports all of them
- Supports concurrent rendering via `ThreadPoolExecutor` (`concurrentRenders`, up to 10)
- Logo/poster fallback logic matching preview behavior, plus overlay-cache reuse for a 3-5x speedup over the manual editor's uncached render

#### `overlay_config.py`
- `/overlay-configs` — list, get, save, usage (which presets use it), delete. A config holds its layers, `streaming_region` and whole-overlay `conditions`
- `/overlay-assets` — list, upload, serve the file, delete, rescan the folder (overlay images)
- `GET /fonts` — fonts text layers can use (system fonts plus `config/fonts`)
- `GET /asset-image` — simposter-assets badge image, optional `company_id` for TMDb lookup; `GET /proxy-image` — relays an external image for the preview (strict SSRF guard)
- `GET /overlay-preview-metadata` — an item's data for the editor preview: media info, labels, file paths, ids, studio/streaming, and on request MDBList ratings/lists, days since added and show status

#### `kometa_import.py` / `live_kometa.py` / `mdblist.py` / `overlay_refresh.py`
- `POST /overlay-configs/kometa-import` — import Kometa overlay YAML (plus images, fonts, zips); `dry_run` returns the report only. The logic is in `backend/kometa_import.py` (Kometa template expansion, filter and placement mapping)
- `/live-kometa-files` — list, add/edit, `POST /{id}/sync`, delete. Server-side overlay files re-imported on a schedule (`backend/live_kometa.py`)
- `POST /test-mdblist` — MDBList key test; ratings and lists are fetched by `backend/mdblist_client.py` when an overlay needs them
- `/overlay-refresh/group`, `/config`, `/run`, `/status`, `/items`, `/log` — re-render tracked posters whose overlay would now come out differently (`backend/overlay_refresh.py`)

#### `scheduler.py`
- `api_schedule_library_scan` (POST) — Schedule library scans with cron expression
- `api_cancel_library_scan` (DELETE) — Cancel scheduled scans
- `api_get_library_scan_schedule` (GET) — Get current schedule status and next run time
- `api_scheduler_status` (GET) — Check if scheduler is running
- Settings persist to database

#### `webhooks.py`
- `/webhook/radarr/{template_id}/{preset_id}` — Radarr movie webhook (matches Plex by exact TMDb GUID)
- `/webhook/sonarr/{template_id}/{preset_id}` — Sonarr TV webhook (matches by exact TVDb GUID; `include_seasons` query param)
- `/webhook/tautulli` — Tautulli event handler (`added`/`updated`/`watched` events, fully custom JSON payload)
- `/webhook/jellyfin` — Jellyfin Webhook plugin (Playback Stop / User Data Saved): spoiler blur redraws only (v2.1.0)
- All three: shared webhook secret support, `?test=true` dry-run mode, ignore-label filtering — see [docs/WEBHOOKS.md](../automation/webhooks.md) for setup and payload details
- Helpers live beside it: `webhook_helpers.py` (cooldowns, cache updates, labels, poster modes), `webhook_lookup.py` (finding the item on each server), `webhook_sync.py` (pending and cross-server poster sync); `webhooks.py` re-exports them

#### `presets.py` / `template_manager.py`
- CRUD for presets; import/export (merge mode)
- Fallback rule configuration per preset/template
- Global template preferences (logo source, poster filter, logo mode)

#### `ui_settings.py`
- `api_ui_settings` (GET/POST) — Read/write UI settings
- `_apply_runtime_settings` — Immediately updates runtime keys/paths so new settings take effect without restart

#### `history.py`
- `api_poster_history` — List poster generation history with filtering
- Tracks manual, batch, webhook, and auto-generate operations
- Filterable by library, template, preset, action, source

---

### Overlay modules

- **`overlay_engine.py`**: rule checking (`check_condition()`; `select_elements()` with badge sets and hide rules), per-render data loading (`needed_data()` decides what's needed, `build_context()` loads it: file paths, ids, MDBList ratings/lists, days since added, show status), Kometa-style placement (`render_kometa_element()`), `{value}` text filling (`fill_text()`), and the log explanations (`explain_selection()`, `data_summary()`). `frontend/src/services/overlayEngine.ts` is the preview's copy of the selection logic; keep the two in step.
- **`overlay_cache.py`**: pre-rendered effect layers, one file per preset and settings signature, built at startup and when a preset is saved.
- **`overlay_bundle.py`**: packs overlay configs and their images into preset exports and database backups, and restores them.

### Media servers (`backend/media_server/`)

Every Plex/Jellyfin/Emby call that isn't legacy Plex-only code goes through a `MediaServerClient` (`base.py`): `PlexClient` and `JellyfinClient` (which also serves Emby) implement library listing, item lookup by TMDb/TVDB id, season resolution, and image download/upload. `registry.py`'s `get_client(server_id)` builds one from the `mediaServers` setting. Cached rows (`movie_cache`, `tv_cache`, `collection_cache`, history, retry queue) carry a `server_id`; library groups (`libraryGroups` setting) link libraries across servers.

Related routers:
- `media_server.py` — server tests, library discovery, per-library scans, library-group preferences, collection matching, cache purge for a removed server
- `media_server_send.py` — sending posters/logos/backdrops to Jellyfin/Emby, and syncing a render to a group's other servers
- `media_mirror.py` — Media Mirror config, mappings, runs and schedules
- `cleanup.py` — Simposter cache cleanup, plus Plex maintenance and Jellyfin/Emby scheduled tasks

---

## Rendering Flow

### 1. Preview Rendering
```
User selects movie → Frontend calls /api/preview
→ Backend resolves poster/logo URLs from TMDb/Fanart/TVDB
→ Apply template options (matte/fade/vignette/logo positioning)
→ Inject overlay badges if preset has overlayConfigId
  → Fetch Plex media metadata (resolution, codec, audio)
  → Render badges with text/image modes
→ Generate final poster with PIL
→ Return base64 JPEG to frontend
```

### 2. Save to Disk / Upload to Plex
```
User clicks "Save" → Frontend calls /api/save
User clicks "Send to Plex" → Frontend calls /api/plex/send
→ Backend renders poster (same pipeline as preview, no fallback — skip_fallback=true)
→ Save to disk at configured output path (supports {library}, {title}, {year}, {season},
  {folder} — real Plex on-disk folder name — and {filename} — Kometa-compatible naming)
→ (Optional) Upload to Plex via `/library/metadata/{rating_key}/posters`
  (or `/library/collections/{id}/posters` for a collection)
→ (Optional) Remove configured Plex labels, and add "Label to Add After Sending" if set
→ Record history entry with action='sent_to_plex' or 'saved'
```

### 3. Batch Rendering
```
User selects movies/TV shows + template/preset → Frontend calls /api/batch-movies or /api/batch-tv-shows
(legacy combined /api/batch endpoint still exists for backward compatibility)
→ Backend creates ThreadPoolExecutor (concurrentRenders workers, up to 10)
→ For each item:
  → Render poster (with overlay badges if configured; fallback IS active here, unlike preview)
  → Save locally and/or upload to Plex
  → Record history entry with source='batch'
→ Return progress updates to frontend (polled via /api/batch-progress)
```

### 4. Overlay Rendering
```
Backend receives render request with preset_id
→ Load preset options: overlay_config_ids (drawn above logo/text) and overlay_config_ids_below
→ inject_plex_media_metadata(): media info from the scan cache (Plex, Jellyfin or Emby), tmdb_id, rating_key
→ _prepare_overlays() (templates/universal.py):
  - needed_data(): which extra data the rules and {text} values use (file paths, ids,
    MDBList ratings/lists, date added, show status); build_context() loads only that and
    records why anything is missing
  - pre-pass for studio / streaming platform badges (TMDb)
  - drop overlays whose whole-overlay conditions fail
  - select_elements(): each layer's conditions, legacy show_if_label/hide_if_label,
    badge sets (group + weight, first match wins), hide rules (suppress)
  - log one block: data used, layers drawn, why the rest were skipped
→ Draw the below bucket before the logo/text and the above bucket after:
  - badges: badge_modes[value] → none / text / image (overlay_assets) / url / asset (simposter-assets)
  - placement "kometa": align + offsets in a 1000x1500 space, optional back box and outline
  - text: {value} placeholders filled; a layer with a missing value is skipped
```

**Element types:**
- `video_badge` — Video metadata (resolution, codec)
- `audio_badge` — Audio metadata (codec, channels, language)
- `edition_badge` — Edition metadata (theatrical, extended, director's cut)
- `studio_badge` — Production studio / network (auto-detected from TMDb)
- `streaming_platform_badge` — Streaming platform (auto-detected from TMDb watch providers)
- `custom_image` — User-uploaded badge asset
- `full_cover_image` — Image stretched to fill the whole canvas, placed below or above the logo/text
- `text_label` — Custom text overlay

- `box_only` — a background box with nothing in it (from Kometa `backdrop` overlays)

Every element can have `conditions`, `group`/`weight`, `suppress`, a `name`, and Kometa placement keys. A whole overlay can be placed **below** the logo/text instead of the default above, via `overlay_config_ids_below` on the preset.

**Legacy aliases (still render for old configs, hidden from the UI):** `resolution_badge` → `video_badge`, `codec_badge` → `audio_badge`, `label_badge` → removed from the UI entirely

---

## Frontend Deep Dive

### State Management (Pinia)
- **`stores/ui.ts`**: SessionStorage cache with LRU eviction (4MB limit)
  - Stores posters, labels, movies per library
  - Auto-evicts least-recently-used items when quota exceeded

### Key Views

#### `MoviesView.vue` / `TvShowsView.vue`
- Movie/TV show library grid with filtering and sorting
- SessionStorage caching for instant load
- Library-specific cache keys to prevent contamination

#### `BatchEditView.vue` / `TvBatchEditView.vue`
- Bulk poster generation interface
- Preview sidebar with real-time rendering
- Progress tracking during batch operations

#### `TemplateManagerView.vue`
- Preset CRUD (create, update, delete, import, export, "Copy compact" for sharing)
- "Import Simposter defaults" — pulls in the same starter preset bundle onboarding offers
- Fallback configuration (poster/logo missing → switch template/preset)
- Preview rendering with movie search

#### `CollectionsView.vue` / `KometaCreatorPane.vue`
- Plex Collections have no TMDb/TVDB entry — selecting one opens a picker between the Simposter Creator (`EditorPane.vue`, made collection-aware) and the Kometa Creator (`KometaCreatorPane.vue`), a dedicated smaller editor for the separate `kometa` template
- Kometa Creator pulls background textures and a categorized logo library live from the `Kometa-Team/Defaults-Image-Creation` GitHub repo — no vendoring, updates there show up automatically

#### `OverlayConfigManagerView.vue`
- Overlay editor: layers (top of the list is drawn on top), badge sets, whole-overlay conditions; each layer has Look / Position / Show when tabs
- Live canvas preview with example values or a real item, compare on several posters, drag to move
- Image library, Kometa import (`KometaImportModal.vue`), live Kometa files (`LiveKometaFiles.vue`)
- Rule fields and text values come from `frontend/src/services/overlayFields.ts`

#### `OverlayRefreshView.vue`
- Per library group: schedule, Plex label, check and refresh runs, tracked posters with their overlays, run log

#### `SettingsView.vue`
- Plex/TMDb/TVDB/Fanart API key configuration
- Performance settings (concurrent rendering, JPEG quality, overlay cache)
- Library management — output paths, per-library ignore/remove labels, auto-generate, add/remove libraries, "Kometa Compatibility" (auto-checks "Overlay" removal for newly-added libraries)
- Automation — webhook auto-send, retry queue, "Label to Add After Sending"
- Scheduled scans configuration
- Advanced tab — API source priority, database backup/restore, "Run setup wizard" (re-opens the onboarding wizard)

#### `HistoryView.vue`
- Poster generation history table
- Filtering by library, template, preset, action, source
- Preview on hover (loads poster from disk or Plex)

---

## Caching Strategy

### Frontend Caching
- **SessionStorage** with LRU eviction (4MB limit)
- **Cache keys**: `movies_${library_id}`, `posters_${library_id}`, `labels_${library_id}`
- **Validation**: On load, filter cached items by current `library_id` to prevent contamination

### Backend Caching
- **SQLite tables**:
  - `movie_cache` / `tv_cache` — Item metadata (title, year, TMDb ID, etc.)
  - `poster_cache` / `tv_poster_cache` — Poster metadata (URL, width, height)
  - `label_cache` / `tv_label_cache` — Plex labels per item
  - `media_metadata_cache` — Plex media metadata (resolution, codec, audio)
  - `item_ratings` / `list_cache` — MDBList ratings and list members, kept for the configured number of days
  - `overlay_state` / `overlay_refresh_log` — what each sent poster was rendered with, for Overlay Refresh
  - `live_kometa_files` — watched Kometa overlay files
  - `mirror_sync_state` — Media Mirror change detection
- **Disk cache**: Downloaded poster/logo files in `POSTER_CACHE_DIR`
- **Overlay cache**: Pre-rendered template effect layers (matte/fade/vignette) in `config/overlays/{template}/{preset}--{signature}.png`, built at startup and when a preset is saved (`overlay_cache.py`)

### Cache Invalidation
- **Manual**: "Refresh Cache" button in Settings
- **Automatic**: Cache refreshes when `forceRefresh=true` in API calls
- **Scheduled**: Library scans update cache with new/changed items

---

## Request Tracing (Practical Steps)

1. **Frontend action** triggers `fetch('/api/xyz')`
2. **FastAPI router** handles request → may read/write database via `get_db()` or hit Plex/TMDb/TVDB/Fanart
3. **Response** (JSON or image/base64) updates Pinia state and the view

**Key API flows:**
- **Movies**: `api/movies.py::api_movies`, `tmdb_client.py`, `fanart_client.py`, `logo_sources.py::get_logos_merged`
- **TV shows**: `api/tv_shows.py::api_tv_shows`, `tvdb_client.py` for TVDB metadata
- **Previews**: `api/preview.py::api_preview` (supports logo fallback to different template/preset)
- **Save/upload**: `api/save.py::save_rendered`
- **Batch rendering**: `api/batch.py::api_batch_render` (concurrent processing with fallback logic)
- **Overlay configs**: `api/overlay_config.py` for badge/asset management
- **Presets/fallbacks**: `api/presets.py` CRUD with merge import; `api/template_manager.py` fallback preferences
- **Cache control**: `api/cache.py`, `cache.py` module, helpers in `config.py`/`movies.py`
- **Webhooks**: `api/webhooks.py` — Radarr, Sonarr, and Tautulli endpoints
- **History tracking**: `api/history.py` provides poster history with source filtering

---

## Configuration & Deployment

### Environment Variables
```bash
# Required
PLEX_URL=http://plex:32400       # Plex server URL
PLEX_TOKEN=xxxxxxxxxxxx          # Plex authentication token
TMDB_API_KEY=xxxxxxxxxxxx        # TMDb API key

# Optional
PLEX_MOVIE_LIBRARY_NAME=Movies   # Movie library name (or use library_id)
PLEX_TV_LIBRARY_NAME=TV Shows    # TV library name (or use library_id)
TVDB_API_KEY=xxxxxxxxxxxx        # TVDB API key (for TV shows)
FANART_API_KEY=xxxxxxxxxxxx      # Fanart.tv API key (for logos)
CONFIG_DIR=/config               # Config directory path (Docker)
DISABLE_UPDATE_CHECK=1           # Turn off the GitHub update check
SIMPOSTER_GITHUB_REPO=owner/repo # Repo the update check reads from
```

### Docker Deployment

Images are published to `ghcr.io/pjgithub9/simposter` (branch-tagged, plus `latest` tracking `main`) by `.github/workflows/publish-ghcr.yml` on every push — pull one directly instead of building, or build from source with `docker compose up -d --build` / `build-docker.bat`/`.sh`. See [Install](../getting-started/install.md#docker-compose-recommended) for both paths in full.

```yaml
services:
  simposter:
    image: ghcr.io/pjgithub9/simposter:latest   # or build: . to build from source
    ports:
      - "8003:8003"
    volumes:
      - ./config:/config           # Persistent settings/database/logs
    environment:
      - PLEX_URL=http://plex:32400
      - PLEX_TOKEN=xxxxxxxxxxxx
      - TMDB_API_KEY=xxxxxxxxxxxx
```

**If building locally**, two build-args get baked into `/app/build-info.json` (read at runtime for the version-info endpoint and update-available check):
```bash
docker build --build-arg GIT_BRANCH=main --build-arg DOCKER_TAG=latest -t simposter:latest .
```
- `GIT_BRANCH` — which branch this image was built from (`build-docker.bat`/`.sh` and the GHCR workflow both detect/pass this automatically; a build path that doesn't pass it explicitly falls back to `unknown`, which silently disables the update-available check)
- `DOCKER_TAG` — overrides the tag shown in the UI, and lets it warn about an unsupported/unmaintained tag

No `.git` directory needs to be present in the build context — branch detection moved off `git rev-parse` and onto this explicit build-arg specifically so the image can be built from a plain source archive, not just a full git checkout.

### File Paths
- **Config/settings**: `config/` (or `/config`) holds `settings/` and `ui_settings.json` fallback
- **Output**: `/output` (configurable) for rendered assets
- **Uploads**: `uploads/` for user-uploaded templates/assets
- **Logs**: `config/logs/simposter.log`

---

## Tips for Exploring the Codebase

### Start Here
- **Backend**: `backend/main.py` to see router wiring
- **Frontend**: `frontend/src/views` for page logic; `stores/` for state shape
- **Database**: `backend/database.py` for schema and migrations

### Finding Specific Functionality
- **API routes**: Grep for `/api/<route>` inside `backend/api/`
- **Rendering logic**: Check `backend/templates/uniformlogo.py` and `backend/rendering.py`
- **Overlay badges**: `backend/templates/universal.py` for badge rendering

### Understanding Data Flow
1. User interacts with Vue component
2. Component calls API endpoint via `fetch()`
3. FastAPI router handles request (may read DB, hit external APIs)
4. Response updates Pinia store
5. Vue reactivity updates UI

---

## Performance Considerations

### Rendering Optimization
- **Overlay cache**: Pre-render template effects for 3-5x speedup (uniformlogo only)
- **Logo selection**: Analyzes top 6 candidates using TMDb w300 thumbnails
- **Concurrent batch**: ThreadPoolExecutor with configurable workers (default: 2)

### Database Optimization
- **Indexed queries**: Composite indexes on `library_id + rating_key` for 5-10x faster lookups
- **WAL mode**: Better concurrency for simultaneous reads/writes
- **Batch inserts**: Use `executemany()` for bulk cache updates

### Frontend Optimization
- **SessionStorage LRU cache**: 4MB limit with auto-eviction
- **Lazy loading**: Images load on-demand with `loading="lazy"`
- **Debounced saves**: 300ms delay on slider changes reduces I/O

---

## Testing & Debugging

### Backend Debugging
```bash
# View logs in real-time
tail -f config/logs/simposter.log

# Inspect database
sqlite3 config/settings/simposter.db
> SELECT * FROM settings WHERE category = 'performance';
> SELECT * FROM presets WHERE template_id = 'uniformlogo';

# Test API endpoints
curl http://localhost:8003/api/movies?library_id=1
```

### Frontend Debugging
```javascript
// Check sessionStorage cache in browser console
JSON.parse(sessionStorage.getItem('movies_1'))

// Clear all cache
sessionStorage.clear()

// Use Vue Devtools
// Install: https://devtools.vuejs.org/
```

---

**Last Updated**: 2026-03-16
**Current Version**: v1.5.71
