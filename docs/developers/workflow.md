# How a poster is made

The code path from "something asked for a poster" to "it's on your server". For the same journeys from a user's side, see [How it works](../getting-started/big-picture.md); for the module map, see [Architecture](architecture.md).

## What starts it

| Start | Entry point |
|---|---|
| **The editor** | `POST /api/preview`, then `POST /api/save`, `/api/plex/send` or `/api/send-poster` |
| **Batch Edit** | `POST /api/batch-movies` or `/api/batch-tv-shows` (`api/batch.py`) |
| **Webhooks** | `/api/webhook/radarr`, `/sonarr`, `/tautulli`, `/jellyfin` (`api/webhooks.py`) |
| **A library scan** | `auto_generate.process_new_content_for_library()` (Plex), `process_new_media_server_content()` (others) |
| **The retry queue** | The scheduled retry job (`scheduler.py`) |
| **Overlay Refresh** | `overlay_refresh.py` |
| **Another program** | `GET /poster` ([Poster API](../poster-api.md)) |

The editor does what you tell it. Webhooks, scans, retries and Batch Edit first ask what the title's plan is.

## The automatic path

```mermaid
flowchart TD
    A["A webhook, scan,<br/>retry or batch"] --> G{"1. What is this<br/>title's plan?"}
    G -->|"Don't touch"| X["Skip"]
    G -->|"Keep the server's poster,<br/>add overlays"| O["Overlays on the<br/>server's poster"]
    G -->|"MediUX"| U["MediUX sends it;<br/>the fallback preset<br/>covers gaps"]
    G -->|"Simposter design"| P["2. Which preset?"]
    P --> R{"3. Send the saved<br/>poster again?"}
    R -->|yes| S["5. Send and save"]
    R -->|no| T["4. Pick art and render"]
    T --> S
    O --> S
    S --> H["6. History,<br/>retry queue,<br/>notification"]
```

### 1. What is the plan?

`poster_mode.gate()` returns the title's mode from, in order, what you set by hand, a matching tag rule, then the library default. Modes are the code's names for [poster plans](../guide/poster-plans.md):

| Mode | Plan |
|---|---|
| `full` | Simposter design |
| `overlay_only` | Keep the server's poster, add overlays |
| `leave_alone` | Don't touch |
| `mediux`, `mediux_overlay` | MediUX, without or with overlays |

The gate also steps aside for a title that follows a [MediUX set](../guide/mediux.md), or whose followed boxset is about to send its poster.

### 2. Which preset?

`design_preset.resolve()` picks, in order:

1. The preset named by the tag rule that matched.
2. For a webhook, the preset in the webhook URL, if it still exists.
3. The library's design preset.

### 3. Send the saved poster again?

This applies to webhooks and scans, with **Items that already have a poster** set to resend (**Settings → Automation**). `resend_policy` decides whether the saved image is still what the preset would make now. It isn't if the preset draws overlays, if a different or fallback preset was used, or if the preset was edited since. Then Simposter renders fresh.

### 4. Pick art and render

`_process_single_movie()` (`api/batch_movie.py`) or `_process_single_tv_show()` (`api/batch_tv.py`) does the work. Batch Edit, webhooks, scans and retries all call these.

```mermaid
flowchart TD
    A["Details and artwork<br/>from the sources in<br/>your priority order"] --> B["Pick poster and logo<br/>(preset filters and<br/>languages)"]
    B --> C{"Found what the<br/>preset asks for?"}
    C -->|no| D["Fallback: keep going,<br/>another preset, or skip"]
    C -->|yes| E["Effect layer<br/>(cached)"]
    D -->|not skipped| E
    E --> F["Logo, text, border,<br/>overlays"]
```

| Step | Where |
|---|---|
| Source order | `poster_sources.py`, `logo_sources.py` |
| Pick a poster and logo | `assets/selection.py` (`pick_poster()`, `pick_logo()`) |
| Preset rules and fallbacks | `tmdb_render.py` |
| Draw | `rendering.render_with_overlay_cache()`, which calls into `templates/` |
| Overlay elements | `apply_overlay_config()` in `templates/universal.py` |

A render that had to settle for less than the preset asked for (no textless poster, no logo, a fallback preset) can be marked for a retry.

### 5. Send and save

| What | How |
|---|---|
| **To Plex** | The image is encoded (`encode_poster_for_plex()`), uploaded, then labels are added or removed as configured |
| **To Jellyfin, Emby and Silo** | `sync_render_to_linked_servers()` (`api/media_server_send.py`) sends to the servers in the library group that have the title |
| **To a folder** | `save_paths.py` works out the path from your template |
| **Logos, seasons** | Sent too when the request or preset asks for them |

A run from the retry queue only uploads when the render now meets the preset.

### 6. Record it

| What | Where |
|---|---|
| History row, with its source and action | `poster_history` |
| Needs a better render later | `retry_queue.apply_result()` |
| Discord and Apprise | The notification settings decide which sources send |

## Per starting point

### The editor

The backend renders the preview on every change, with the effect cache off. **Save** and **Send** render again in full (`render_poster_image()`), so what's sent matches the preview. The plan check in step 1 doesn't apply: you asked for it. What a send means for later runs is covered in [Plans and overlays](../how-it-works/poster-plan.md).

### Batch Edit

The request runs on a thread pool sized by **Concurrent renders**. The page follows it with `GET /api/batch-progress` and can stop it with `POST /api/batch-cancel`. Past runs are at `/api/batch-runs`.

### Webhooks

1. The request is checked against the webhook secret, if one is set, and answered straight away.
2. A repeat for the same item within 5 minutes is ignored.
3. In the background, Simposter looks for the item on your server, waiting and trying again if it isn't imported yet.
4. Then the automatic path above.

URLs and options are on [Webhooks](../automation/webhooks.md).

### Scans

A scan refreshes the library cache, then hands titles it hasn't seen before to `auto_generate`, for libraries set to make posters for new titles. A library's first scan only records what's there.

### Overlay Refresh

Works out each title's overlay values again and redraws only the posters where they changed. See [Overlay Refresh](../overlays/refresh.md).

### Poster API

`GET /poster` takes a TMDb or TVDB id. It serves a poster this install already has for the title, and renders one only if there is none. The title doesn't need to be in a library. See [Poster API](../poster-api.md).
