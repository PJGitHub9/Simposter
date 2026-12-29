# Triggers

| Trigger | What starts it | Goes through the poster plan gate? |
|---|---|---|
| **Radarr / Sonarr webhook** | A file imported or upgraded | Yes, with the title's labels and tags read fresh |
| **Tautulli webhook** | The events you pick: added, updated, watched | Yes |
| **Library scan** | New titles a scan finds, when the library makes posters for them | Yes |
| **Batch Edit** | You, for the ticked titles | Yes (see [Batch Edit](#batch-edit)) |
| **Retry queue** | Its schedule (Settings → Automation) | Yes; titles that aren't Simposter design leave the queue |
| **Overlay Refresh** | Its schedule, or you | Redraws only what already has overlays |
| **The editor** | You press Send | No: what you send is what goes |

## Radarr and Sonarr webhooks

```mermaid
flowchart TD
  W[Webhook arrives] --> E{Event type<br/>Radarr: import, download, file imported<br/>Sonarr: series or episode import, download}
  E -- other --> I1[Ignored]
  E -- yes --> ID{Has a TMDb id<br/>Sonarr: TVDB id}
  ID -- no --> I2[Ignored, logged]
  ID -- yes --> T{test=true?}
  T -- yes --> D[Dry run: logs what it found,<br/>sends nothing]
  T -- no --> C{Same title in the last 5 minutes<br/>for this library?}
  C -- yes --> I3[Skipped as a duplicate]
  C -- no --> H{Another library's webhook<br/>holds this title?}
  H -- yes --> I4[Stops quietly]
  H -- no --> Q[Queued in the background]
  Q --> F[Wait 30 s, then look the title up<br/>up to 5 more tries, 15 s apart]
  F -- not found --> FG{Group has other servers?}
  FG -- yes --> F2[Try the group's Jellyfin/Emby/Silo libraries]
  FG -- no --> X[Logged as not found]
  F -- found --> PR[Pick the preset:<br/>rule, URL, library]
  F2 -- found --> PR
  PR --> G[Poster plan gate]
```

- **Sonarr** works out which seasons the episodes are in. A show that's new (or added in the last 24 hours with no series poster yet) gets the series poster and every season; an existing show gets only the affected seasons.
- **Per-library webhooks** (`?group_id=`) look the title up in that group's libraries, Plex first. An [older webhook](../automation/webhooks.md#older-webhooks) with no library waits for the library webhooks and runs only if none of them holds the title.
- **The webhook secret**, when set, is checked before anything else.

## Library scans

```mermaid
flowchart TD
  S[Library scan] --> N[Titles not in the cache before the scan]
  N --> W{Setup wizard finished?}
  W -- no --> X1[No posters]
  W -- yes --> F{Every title is new?<br/>first scan of this library}
  F -- yes --> X2[Starting point only, no posters]
  F -- no --> R{Handled by a webhook<br/>in the last 5 minutes?}
  R -- yes --> X3[Skipped]
  R -- no --> A{Library makes posters<br/>for new titles a scan finds?}
  A -- no --> X4[Nothing]
  A -- yes --> G[Poster plan gate]
```

A scan also re-reads each title's labels and tags, so the poster plan rules are up to date for the next trigger.

## Batch Edit

Batch Edit asks the same gate for each ticked title, with one difference:

| Plan | Batch Edit does |
|---|---|
| Simposter design | Renders it with the preset you picked |
| Keep the server's poster, add overlays | Draws that preset's overlays on the clean copy, to the servers you ticked |
| Keep server poster, MediUX, a followed MediUX set | Skipped, unless you tick **Include titles kept as the server's poster or from MediUX** |
| Collections | Never touched |

**Import from MediUX** and **Title cards** are their own modes; see [MediUX → In Batch Edit](../guide/mediux.md#in-batch-edit).

## The editor

What you design is what goes, to the servers you pick. Sending by hand also changes what automatic paths do next:

- a piece that followed a MediUX set **stops following**;
- a MediUX title is **paused** (the poster plan card offers **Resume plan**);
- the poster is what **Resend** reuses later.
