# Architecture

How the code is laid out: what runs, where things live and which module does what. For what happens to one title, step by step, see [How a poster is made](workflow.md). For what the features do from a user's side, see [How it works](../getting-started/big-picture.md).

## The pieces

```mermaid
flowchart LR
    B["Browser<br/>Vue 3 app"] -->|/api| F["FastAPI<br/>backend/"]
    H["Radarr, Sonarr,<br/>Tautulli, Jellyfin"] -->|/api/webhook| F
    S["Scheduled jobs<br/>(APScheduler)"] --> F
    F --> D[("SQLite<br/>simposter.db")]
    F --> C[("/config<br/>caches, fonts,<br/>overlays, output")]
    F <--> M["Plex, Jellyfin,<br/>Emby, Silo"]
    F --> E["TMDb, TVDB, Fanart.tv,<br/>MediUX, rating and<br/>list services"]
```

| Part | What it is |
|---|---|
| **Backend** | Python (FastAPI). One process: the API, the scheduled jobs and the render workers |
| **Frontend** | Vue 3 and Vue Router, built with Vite. In production FastAPI serves the built files; in development Vite serves them and proxies `/api` to port 8003 |
| **Database** | One SQLite file, `config/settings/simposter.db`, in WAL mode |
| **Rendering** | Pillow and NumPy, plus `resvg` for SVG logos |

Simposter has no login of its own. See [Security](security.md).

## Startup

`backend/main.py` does this:

1. Loads configuration (`backend/config.py`): environment variables and `.env` through Pydantic settings, with values saved in the database taking priority once you've set them.
2. Initialises the database (`backend/database.py`). When the app version has changed, the database is copied to `simposter_<version>.db.bak` **before** any migration runs, then tables are created and migrated.
3. Finishes a half-done first-run setup (`first_run.recover()`).
4. Starts the scheduler (`scheduler.init_scheduler()`) and restores saved schedules.
5. Starts background threads: studio logo lookup, overlay cache warm-up, shrinking old cached images, and one-time upkeep jobs.

It serves the API under `/api`, the public `/poster` endpoint and the built frontend. Every request passes through:

| Middleware | What it does |
|---|---|
| `middleware/rate_limit.py` | Per-endpoint request limits (300 a minute by default) |
| `middleware/origin_guard.py` | Refuses changes a browser sends from another website |
| CORS | Localhost, plus `ALLOWED_ORIGINS` |

## Backend modules

Routers live in `backend/api/` (registered in `backend/api/__init__.py`). The logic they call lives in `backend/`.

### Media servers

| Module | Role |
|---|---|
| `media_server/base.py` | `MediaServerClient`, the interface every server type implements |
| `media_server/plex_client.py`, `jellyfin_client.py`, `silo_client.py` | Plex; Jellyfin and Emby; Silo |
| `media_server/registry.py` | The configured servers: `get_client()`, `get_enabled_clients()` |
| `api/movies.py`, `api/tv_shows.py`, `api/library_scan.py` | Plex library data and scans |
| `api/media_server.py` | Scans and library groups for the other servers |

### Deciding what to do with a title

| Module | Role |
|---|---|
| `poster_plan.py` | A title's [poster plan](../guide/poster-plans.md): where the poster comes from, whether overlays are drawn, what happens on changes |
| `poster_mode.py` | Rules, per-title settings and `gate()`, the check every automatic path makes first |
| `piece_plan.py`, `art_plan.py` | The same for season posters and for other artwork |
| `design_preset.py` | Which preset draws a title |
| `resend_policy.py` | Whether a saved poster may be sent again instead of drawn again |
| `retry_queue.py` | What goes on the retry queue |

### Making images

| Module | Role |
|---|---|
| `tmdb_client.py`, `tvdb_client.py`, `fanart_client.py`, `mediux_client.py` | Artwork sources |
| `poster_sources.py`, `logo_sources.py`, `assets/selection.py` | Source order and picking a poster and logo |
| `simposter_assets.py` | Studio, network and streaming logos |
| `tmdb_render.py` | Applies a preset's asset and fallback rules to one title |
| `rendering.py` | The two render entry points (below) |
| `templates/` | The renderers. `universal.py` draws posters, backdrops, thumbs, title cards and Simposter collection posters; `kometa.py` draws Kometa-style collection posters |
| `overlay_engine.py`, `overlay_cache.py` | Overlay values and rules, and cached effect layers |
| `overlay_only.py`, `overlay_refresh.py` | Overlays on the server's own poster, and redrawing when values change |
| `title_cards.py`, `title_card_overlays.py`, `thumb_overlays.py` | Episode title cards and thumb art |
| `subject_cutout.py` | The optional [title-behind-the-subject](../guide/title-behind-subject.md) add-on |

### Features around them

| Area | Modules |
|---|---|
| MediUX | `mediux_first.py`, `mediux_follow.py`, `mediux_boxset.py`, `mediux_upgrade.py`, `mediux_ranking.py`, `mediux_gaps.py`, `mediux_noset.py` |
| Automation | `scheduler.py`, `auto_generate.py`, `auto_extras.py`, `batch_art.py`, `batch_runs.py`, `api/batch*.py`, `api/webhooks.py` |
| Ratings and info | `item_facts.py`, `server_ratings.py`, `mdblist_client.py`, `awards_season.py`, `watched_state.py`, `maintainerr_*.py`, `seerr_*.py` |
| Lists | `list_sources.py`, `wetrakr_client.py`, `simkl_client.py`, `floppy_client.py` |
| Radarr and Sonarr | `arr_client.py`, `arr_tags.py`, `api/arr.py` |
| Changes on the server | `poster_drift.py`, `api/media_mirror.py` |
| Imports and saving | `custom_posters.py`, `kometa_import.py`, `live_kometa.py`, `save_paths.py`, `full_copy.py` |
| Poster API | `poster_api.py`, `poster_api_store.py` |

## Rendering

`backend/rendering.py` has two entry points:

| Function | What it does | Used by |
|---|---|---|
| `render_poster_image(template_id, background_url, logo_url, options)` | Downloads the art, picks the renderer from `templates/__init__.py` and draws everything | Save, Send, Overlay Refresh, title cards, batch art |
| `render_with_overlay_cache(template_id, preset_id, ...)` | Puts a cached effect layer (matte, fade, vignette, wash) over the art, then draws the logo, text, border and overlays. Falls back to a full render if there's no layer | Batch Edit, webhooks, auto-generate, retries, the Poster API, preview when the cache is on for it |

Cached layers are stored as `config/overlays/{template}/{preset}--{signature}.png`. The signature covers the effect settings and canvas size, so changing either makes a new layer. A missing layer is rebuilt.

Template IDs are `uniformlogo` (posters), `thumbart`, `titlecard`, `backdrop`, `collection` and `kometa`. All but `kometa` use the same renderer with a different canvas and options.

## Scheduled jobs

All run inside the app (`scheduler.py`).

| Job | When |
|---|---|
| Library scan, cleanup | Your cron schedule |
| Retry queue | Every N hours |
| Media Mirror, Overlay Refresh | Your cron schedule, per library group |
| Live Kometa files, Poster Import files | Every N hours |
| MediUX followed sets | Daily soon after 04:00, plus a full check on Sundays soon after 05:00 |
| Boxset check | Every 24 hours (weekly where turned on) |
| App update check | Shortly after start, then on an interval |

## Database

`database.py` creates the core tables; some features add their own when first used.

| Group | Tables (examples) |
|---|---|
| **Configuration** | `settings`, `presets`, `overlay_configs`, `overlay_assets`, `live_kometa_files`, `list_source_auth` |
| **Library cache** | `movie_cache`, `tv_cache`, `collection_cache`, `label_cache`, `tv_label_cache`, `season_media_info`, `item_facts` |
| **What was done** | `poster_history`, `poster_retry_queue`, `poster_fingerprints`, `batch_runs`, `poster_api_requests` |
| **Plans and state** | `poster_modes`, `poster_rule_hits`, `overlay_state`, `overlay_refresh_log`, `mirror_sync_state` |
| **Outside data** | `streaming_provider_cache`, `item_ratings`, `server_ratings`, `list_cache`, `arr_tags`, `maintainerr_items`, `seerr_requests` |

## Frontend

| Path (under `frontend/src/`) | What's there |
|---|---|
| `main.ts`, `App.vue`, `router.ts` | Start-up, the page frame and navigation, routes |
| `views/` | One component per page; `views/settings/` has one per Settings tab |
| `components/` | Shared parts: the editors, layout, windows |
| `services/` | API helpers. `render.ts` builds preview and save requests; `overlayEngine.ts` and `overlayFields.ts` support the overlay designer |
| `stores/` | Small shared reactive objects (settings, UI, scans, activity). No state library |

The live preview in the editors is drawn by the backend (`POST /api/preview`), so it matches what gets sent.

## Where files go

Everything is under `/config`. See [Files and folders](../reference/files.md).

## Working on the code

[Install → Local development](../getting-started/install.md#local-development-no-docker) sets it up. [Contributing](contributing.md) covers the checks and pull requests.
