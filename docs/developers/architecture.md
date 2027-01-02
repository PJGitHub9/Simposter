# Architecture

How the code is laid out: what runs, where things live and which module does what. For the code path one title takes, see [How a poster is made, in code](#how-a-poster-is-made-in-code). For the same from a user's side, see [The big picture](../getting-started/big-picture.md) and [How a poster is made](../how-it-works/triggers.md).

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

The login is optional and off by default. See [Security and login](../reference/security.md).

## Startup

`backend/main.py` does this:

1. Loads configuration (`backend/config.py`): environment variables and `.env` through Pydantic settings, with values saved in the database taking priority once you've set them.
2. Initialises the database (`backend/database.py`). When the app version has changed, the database is copied to `simposter_<version>.db.bak` **before** any migration runs, then tables are created and migrated.
3. Finishes a half-done first-run setup (`first_run.recover()`).
4. Starts the scheduler (`scheduler.init_scheduler()`) and restores saved schedules.
5. Starts background threads: studio logo lookup, overlay cache warm-up, shrinking old cached images, and one-time upkeep jobs.

It serves the API under `/api`, the public `/poster` endpoint, the login page and the built frontend. A request passes through these, outermost first:

| Middleware (`backend/middleware/`) | What it does |
|---|---|
| `security_headers.py` | `nosniff`, `Referrer-Policy`, a sandbox for SVG, optional `FRAME_ANCESTORS` |
| `gzip_json.py` | Compresses JSON, text, JavaScript and CSS |
| `host_guard.py` | Answers only home-network names and `ALLOWED_HOSTS` while the login is off (DNS rebinding) |
| CORS | Localhost, plus `ALLOWED_ORIGINS`, without cookies |
| `origin_guard.py` | Refuses changes a browser sends from another website |
| `auth_guard.py` | The optional login (`backend/auth.py`) |
| `rate_limit.py` | Per-endpoint request limits (300 a minute by default) |

## Backend modules

Routers live in `backend/api/` (registered in `backend/api/__init__.py`). The logic they call lives in `backend/`.

### Login, logs and upkeep

| Module | Role |
|---|---|
| `auth.py`, `api/auth.py`, `login_page.py` | The optional login and its sessions |
| `log_categories.py`, `log_labels.py`, `log_problems.py` | Log line categories, names and the Problems list |
| `debug_package.py` | The zip you send when asking for help |
| `db_compact.py` | The daily database tidy |
| `shared_files.py`, `run_cache.py` | One file for identical cached images; lookups remembered during an Overlay check run |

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
| `design_preset.py` | Which design draws a title |
| `plan_names.py` | The plan names shown to people |
| `overlay_check.py` | Flags titles that should have overlays and don't |
| `kept_files.py` | Where finished posters and originals are kept, apart from the cache |
| `kept.py`, `hand_sent.py` | Posters you sent by hand and kept (**Keep mine**): automatic sends leave them, overlay updates don't |
| `plan_change.py`, `send_outcome.py` | Changing a title's plan and sending it, and what came of it |
| `resend_policy.py` | Whether a saved poster may be sent again instead of drawn again |
| `retry_queue.py` | What is listed in Waiting for art (the code calls it the retry queue) |

### What the pages read

| Module | Role |
|---|---|
| `api/home.py` | The Home page: what needs you, the numbers and the latest sends |
| `library_list.py` | The facts behind the library grid, its filters and the List view |
| `api/title_facts.py` | One title's page: what each server has, what was sent and what its overlays see |
| `api/send_preview.py` | **Preview and send**: what would change, before anything is sent |
| `api/design_impact.py`, `api/design_pictures.py` | Which libraries and posters a design touches, and its sample pictures |
| `api/system.py` | The System page: health, tasks, storage and the debug package |
| `setup_later.py` | Home's **Finish setup** list |

### Making images

| Module | Role |
|---|---|
| `tmdb_client.py`, `tvdb_client.py`, `fanart_client.py`, `mediux_client.py` | Artwork sources |
| `poster_sources.py`, `logo_sources.py`, `assets/selection.py` | Source order and picking a poster and logo |
| `simposter_assets.py` | Studio, network and streaming logos |
| `tmdb_render.py` | Applies a design's asset and fallback rules to one title |
| `rendering.py` | The two render entry points (below) |
| `templates/` | The renderers. `universal.py` draws posters, backdrops, thumbs, title cards and Simposter collection posters; `kometa.py` draws Kometa-style collection posters |
| `overlay_engine.py`, `overlay_cache.py` | Overlay values and rules, and cached effect layers |
| `overlay_only.py`, `overlay_refresh.py` | Overlays on the server's own poster, and redrawing when values change |
| `title_cards.py`, `title_card_overlays.py`, `thumb_overlays.py` | Episode title cards and thumb art |
| `subject_cutout.py` | The optional [title-behind-the-subject](../guide/poster-editor.md#title-behind-the-subject) add-on |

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
| `render_poster_image(template_id, background_url, logo_url, options)` | Downloads the art, picks the renderer from `templates/__init__.py` and draws everything | Save, Send, Overlay check, title cards, batch art |
| `render_with_overlay_cache(template_id, preset_id, ...)` | Puts a cached effect layer (matte, fade, vignette, wash) over the art, then draws the logo, text, border and overlays. Falls back to a full render if there's no layer | Batch Edit, webhooks, auto-generate, retries, the Poster API, preview when the cache is on for it |

Cached layers are stored as `config/overlays/{template}/{preset}--{signature}.png`. The signature covers the effect settings and canvas size, so changing either makes a new layer. A missing layer is rebuilt.

Template IDs are `uniformlogo` (posters), `thumbart`, `titlecard`, `backdrop`, `collection` and `kometa`. All but `kometa` use the same renderer with a different canvas and options.

## Scheduled jobs

All run inside the app (`scheduler.py`).

| Job | When |
|---|---|
| Library scan, cleanup | Your cron schedule |
| Retry queue | Every N hours |
| Media Mirror, Overlay check | Your cron schedule, per library group |
| Live Kometa files, Poster Import files | Every N hours |
| MediUX followed sets | Daily soon after 04:00, plus a full check on Sundays soon after 05:00 |
| Boxset check | Every 24 hours (weekly where turned on) |
| App update check | Shortly after start, then on an interval |
| Database tidy | An hour after start, then daily |

## Database

`database.py` creates the core tables; some features add their own when first used. Login sessions are kept apart, in `settings/auth.db`.

| Group | Tables (examples) |
|---|---|
| **Configuration** | `settings`, `presets`, `overlay_configs`, `overlay_assets`, `live_kometa_files`, `list_source_auth` |
| **Library cache** | `movie_cache`, `tv_cache`, `collection_cache`, `label_cache`, `tv_label_cache`, `season_media_info`, `item_facts` |
| **What was done** | `poster_history`, `poster_retry_queue`, `poster_fingerprints`, `batch_runs`, `poster_api_requests` |
| **Plans and state** | `poster_modes`, `poster_rule_hits`, `overlay_state`, `overlay_refresh_log`, `mirror_sync_state` |
| **Outside data** | `tmdb_cache`, `streaming_provider_cache`, `item_ratings`, `server_ratings`, `list_cache`, `arr_tags`, `maintainerr_items`, `seerr_requests` |

## How a poster is made, in code

### What starts it

| Start | Entry point |
|---|---|
| **The designer** | `POST /api/preview`, then `POST /api/save`, `/api/plex/send` or `/api/send-poster` |
| **Batch Edit** | `POST /api/batch-movies` or `/api/batch-tv-shows` (`api/batch.py`) |
| **Webhooks** | `/api/webhook/radarr`, `/sonarr`, `/tautulli`, `/jellyfin` (`api/webhooks.py`) |
| **A library scan** | `auto_generate.process_new_content_for_library()` (Plex), `process_new_media_server_content()` (others) |
| **The retry queue** | The scheduled retry job (`scheduler.py`) |
| **Overlay check** | `overlay_refresh.py` |
| **Another program** | `GET /poster` ([Poster API](../poster-api.md)) |

The designer does what you tell it. Webhooks, scans, retries and Batch Edit first ask what the title's plan is.

### The automatic path

```mermaid
flowchart TD
    A["A webhook, scan,<br/>retry or batch"] --> G{"1. What is this<br/>title's plan?"}
    G -->|"Don't touch"| X["Skip"]
    G -->|"Server's poster<br/>+ overlays"| O["Overlays on the<br/>server's poster"]
    G -->|"MediUX"| U["MediUX sends it;<br/>the fallback design<br/>covers gaps"]
    G -->|"Simposter design"| P["2. Which design?"]
    P --> R{"3. Send the saved<br/>poster again?"}
    R -->|yes| S["5. Send and save"]
    R -->|no| T["4. Pick art and render"]
    T --> S
    O --> S
    S --> H["6. History,<br/>retry queue,<br/>notification"]
```

#### 1. What is the plan?

`poster_mode.gate()` returns the title's mode from, in order, what you set by hand, a matching tag rule, then the library default. Modes are the code's names for [poster plans](../guide/poster-plans.md) (`plan_names.py`):

| Mode | Plan |
|---|---|
| `full` | Simposter design |
| `overlay_only` | Server's poster + overlays |
| `leave_alone` | Don't touch |
| `mediux` | MediUX, no overlays |
| `mediux_overlay` | MediUX + overlays |

The gate also steps aside for a title that follows a [MediUX set](../guide/mediux.md), or whose followed boxset is about to send its poster.

#### 2. Which design?

`design_preset.resolve()` picks, in order:

1. The design named by the tag rule that matched.
2. For a webhook, the design in the webhook URL, if it still exists.
3. The library's design.

#### 3. Send the saved poster again?

This applies to webhooks and scans, with **If Simposter made its poster before** set to resend (**Settings → New titles**). `resend_policy` decides whether the saved image is still what the design would make now. It isn't if the design draws overlays, if a different or fallback design was used, or if the design was edited since. Then Simposter renders fresh.

#### 4. Pick art and render

`_process_single_movie()` (`api/batch_movie.py`) or `_process_single_tv_show()` (`api/batch_tv.py`) does the work. Batch Edit, webhooks, scans and retries all call these.

```mermaid
flowchart TD
    A["Details and artwork<br/>from the sources in<br/>your priority order"] --> B["Pick poster and logo<br/>(design filters and<br/>languages)"]
    B --> C{"Found what the<br/>design asks for?"}
    C -->|no| D["Fallback: keep going,<br/>another design, or skip"]
    C -->|yes| E["Effect layer<br/>(cached)"]
    D -->|not skipped| E
    E --> F["Logo, text, border,<br/>overlays"]
```

| Step | Where |
|---|---|
| Source order | `poster_sources.py`, `logo_sources.py` |
| Pick a poster and logo | `assets/selection.py` (`pick_poster()`, `pick_logo()`) |
| Design rules and fallbacks | `tmdb_render.py` |
| Draw | `rendering.render_with_overlay_cache()`, which calls into `templates/` |
| Overlay elements | `apply_overlay_config()` in `templates/universal.py` |

A render that had to settle for less than the design asked for (no textless poster, no logo, a fallback design) can be marked for a retry.

#### 5. Send and save

| What | How |
|---|---|
| **To Plex** | The image is encoded (`encode_poster_for_plex()`), uploaded, then labels are added or removed as configured |
| **To Jellyfin, Emby and Silo** | `sync_render_to_linked_servers()` (`api/media_server_send.py`) sends to the servers in the library group that have the title |
| **To a folder** | `save_paths.py` works out the path from your template |
| **Logos, seasons** | Sent too when the request or design asks for them |

A run from the retry queue only uploads when the render now meets the design.

#### 6. Record it

| What | Where |
|---|---|
| History row, with its source and action | `poster_history` |
| Needs a better render later | `retry_queue.apply_result()` |
| Discord and Apprise | The notification settings decide which sources send |

### Per starting point

#### The designer {#the-editor}

The backend renders the preview on every change, with the effect cache off. **Save** and **Send** render again in full (`render_poster_image()`), so what's sent matches the preview. The plan check in step 1 doesn't apply: you asked for it. What a send means for later runs is covered in [The designer](../how-it-works/triggers.md#the-editor).

#### Batch Edit

The request runs on a thread pool sized by **Posters rendered at once**. The page follows it with `GET /api/batch-progress` and can stop it with `POST /api/batch-cancel`. Past runs are at `/api/batch-runs`.

#### Webhooks

1. The request is checked against the webhook secret and answered straight away. A secret is required while the login is on.
2. A repeat for the same item within 5 minutes is ignored.
3. In the background, Simposter looks for the item on your server, waiting and trying again if it isn't imported yet.
4. Then the automatic path above.

URLs and options are on [Webhooks](../automation/webhooks.md).

#### Scans

A scan refreshes the library cache, then hands titles it hasn't seen before to `auto_generate`, for libraries set to make posters for new titles. A library's first scan only records what's there.

#### Overlay check {#overlay-refresh}

Works out each title's overlay values again and redraws only the posters where they changed. See [Overlay check](../how-it-works/triggers.md#overlay-refresh).

#### Poster API

`GET /poster` takes a TMDb or TVDB id. It serves a poster this install already has for the title, and renders one only if there is none. The title doesn't need to be in a library. See [Poster API](../poster-api.md).

## Frontend

| Path (under `frontend/src/`) | What's there |
|---|---|
| `main.ts`, `App.vue`, `router.ts` | Start-up, the page frame and navigation, routes |
| `views/` | One component per page; `views/settings/` has one per Settings section; `views/system/` has the System page |
| `components/` | Shared parts. `ui/` has the buttons, cards, tabs and badges every page uses; `layout/` the menu and top bar; `library/`, `title/`, `home/`, `designs/`, `settings/` and `system/` the parts of those pages; `editor/` the poster designer |
| `services/` | API helpers. `render.ts` builds preview and save requests; `overlayEngine.ts` and `overlayFields.ts` support the overlay designer |
| `stores/` | Small shared reactive objects (settings, UI, scans, activity). No state library |

The live preview in the designers is drawn by the backend (`POST /api/preview`), so it matches what gets sent.

## Where files go

Everything is under `/config`. See [Environment, files and fonts](../reference/environment.md).

## Working on the code

[Install → Local development](../getting-started/install.md#local-development-no-docker) sets it up. [Contributing](contributing.md) covers the checks and pull requests.
