# How a poster is made

| Trigger | What starts it | Goes through the poster plan gate? |
|---|---|---|
| **Radarr / Sonarr webhook** | A file imported or upgraded | Yes, with the title's labels and tags read fresh |
| **Tautulli webhook** | The events you pick: added, updated, watched | Yes |
| **Library scan** | New titles a scan finds, when the library makes posters for them | Yes |
| **Batch Edit** | You, for the ticked titles | Yes (see [Batch Edit](#batch-edit)) |
| **Select → Preview and send** | You, for the ticked titles | Yes: each title gets what its plan says, or the plan you set there |
| **Waiting for art** | Its schedule (System → Tasks) | Yes; titles that aren't Simposter design leave the list |
| **Overlay check** | Its schedule, or you | Redraws only what already has overlays |
| **The designer** | You press Send | No: what you send is what goes |

The poster plan gate is the table in [What the automatic paths do with each plan](../guide/poster-plans.md#what-the-automatic-paths-do).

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
  F -- found --> PR[Pick the design:<br/>rule, URL, library]
  F2 -- found --> PR
  PR --> G[Poster plan gate]
```

- **Jellyfin, Emby and Silo** are given longer than Plex: growing waits over about 10 minutes, matching by TVDB, TMDb or IMDb id, then by name and year. A lookup that gives up lets the next event for the title try again.
- **Sonarr** works out which seasons the episodes are in. A show that's new (or added in the last 24 hours with no series poster yet) gets the series poster and every season; an existing show gets only the affected seasons.
- **Per-library webhooks** (`?group_id=`) look the title up in that group's libraries, Plex first. An [older webhook](../automation/webhooks.md#older-webhooks) with no library waits for the library webhooks and runs only if none of them holds the title.
- **The webhook secret**, when set, is checked before anything else.
- **Send webhook posters to your media servers** (Settings → New titles) off: webhooks make and save the poster but send nothing.
- A **Server's poster + overlays** title gets its overlays from the design chosen as in [The plan box](../guide/poster-plans.md#the-plan-box); the webhook's own design is used only when no other is known.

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
| Simposter design | Renders it with the design you picked |
| Server's poster + overlays | Draws that design's overlays on the clean copy, to the servers you ticked |
| Don't touch, MediUX, a followed MediUX set | Skipped, unless you tick **Include titles kept as the server's poster or from MediUX** |
| Collections | Never touched |

**Import from MediUX** and **Title cards** are their own modes; see [MediUX → In Batch Edit](../guide/mediux.md#in-batch-edit).

## The designer {#the-editor}

What you design is what goes, to the servers you pick. Sending by hand also changes what automatic paths do next:

- a piece that followed a MediUX set **stops following**;
- a MediUX title is **paused** (its page offers **Resume plan** and **Keep mine**);
- the poster is what **Resend** reuses later.

## Making a Simposter design

When the gate says **Simposter design**, the title goes through these steps.

```mermaid
flowchart TD
  A[Simposter design] --> P1{A matching Simposter design<br/>rule names a design?}
  P1 -- yes --> OK[That design]
  P1 -- no --> P2{An older webhook's address<br/>names a design that still exists?}
  P2 -- yes --> OK
  P2 -- no --> P3{The library has<br/>a design?}
  P3 -- yes --> OK
  P3 -- no --> X1[No poster;<br/>the log says to set a design]
  OK --> PO{Library sends posters?}
  PO -- no --> EX[Only backdrop / thumb art]
  PO -- yes --> RS{Already has a poster<br/>and the setting is Resend?}
  RS -- "yes, and the resend check passes" --> R[Re-upload the saved poster<br/>to every server in the group]
  RS -- no --> RN[Render fresh]
  RN --> ART[Pick the art: see below]
```

### Resend or render fresh?

**If Simposter made its poster before: Resend the last one** (Settings → New titles; the default for new installs) re-uploads the saved poster untouched, but only when that's still what the design would make. Otherwise it renders fresh:

| The saved poster is rendered fresh instead when... |
|---|
| the design draws **overlays** (ratings, resolution and file details may have changed) |
| it was made with **another design**, or with a **fallback** design |
| the design was **edited** after it was made |
| it's an **overlay-only** copy of another app's poster |
| there's **no record** of what it was rendered with |

The resend shortcut is for Plex items; the same saved poster then goes to the group's other servers. A title found only on Jellyfin, Emby or Silo is rendered fresh.

**Reuse a recent poster for (days)** is the same idea for a title the server re-added under a new id; it never applies to a design with overlays.

### Picking the art and the fallbacks

```mermaid
flowchart TD
    A{"Imported poster for this title?<br/>(Poster Import)"} -- yes --> L
    A -- no --> B["Collect candidates<br/>sources in your order: TMDb, TVDB, Fanart.tv, MediUX<br/>MediUX sets sorted by your creator ranking"]
    B --> C{"A poster matches the<br/>design's filter?<br/>(Textless / Text / All)"}
    C -- yes --> L
    C -- no --> F{"Poster fallback"}
    F -- Skip --> X(["Nothing sent"])
    F -- Continue --> F1["Same design,<br/>first poster of any kind"] --> L
    F -- Use another design --> F2["Switch to the fallback design,<br/>first poster of any kind"] --> L
    L{"Logo found?<br/>(by the design's logo style)"} -- yes --> S
    L -- no --> W{"Design wants a logo,<br/>and the poster step didn't<br/>switch designs?"}
    W -- no --> S
    W -- yes --> G{"Logo fallback"}
    G -- Skip --> X
    G -- Continue --> S
    G -- Use another design --> G1["Switch to the fallback design,<br/>pick the poster again with its filter"] --> S
    S(["Render and send"]) -.-> R["Into Waiting for art if a fallback was used,<br/>a wanted logo was missing, or a better-ranked<br/>MediUX creator could still post a set"]
```

- **MediUX posters always have text**, so a textless filter never picks one.
- **A fallback design** keeps the first design's overlays unless that design's *use current overlays on fallback poster* is off.
- **No TMDb key**: the designer can still use the server's own backdrop and logo.

### Sending and afterwards

```mermaid
flowchart LR
  R[Rendered poster] --> S[Sent to every server<br/>in the library group]
  S --> J{A Jellyfin/Emby copy<br/>not imported yet?}
  J -- yes --> W[Looked for again for ~40 min,<br/>and at its next scan]
  S --> LB[Plex: remove the library's<br/>labels to remove, add your<br/>label after sending]
  S --> H[History row]
  S --> RQ[Waiting for art updated]
  S --> EX[New title: backdrop, thumb art,<br/>title cards, once]
```

- **Kometa compatibility** also removes Kometa's "Overlay" label on Plex.
- **Extras go once per title**: later webhooks for it (new episodes, plays) don't send them again, so a backdrop you changed by hand stays.

## Retries, upgrades and changes

### Waiting for art {#the-retry-queue}

A poster that couldn't follow its design goes into Waiting for art instead of staying a compromise forever. Trying again by itself needs **Retry titles waiting for art** on (System → Tasks).

| Goes in when | Example |
|---|---|
| A poster fallback switched designs | No textless poster, so the fallback design was used |
| A logo fallback was used, or a wanted logo was missing | No clearlogo yet |
| A better-ranked MediUX creator could still post a set | The poster came from your #3 creator |
| You asked for it | **More → Try again later** in the designer, until a textless poster exists |
| TMDb and Fanart have no poster art for the title yet, so nothing was sent | A movie announced before its key art is out |

```mermaid
flowchart TD
  J[Retry job, on its schedule] --> M{Over the most attempts?}
  M -- yes --> X1[Removed]
  M -- no --> G{Still Simposter design?}
  G -- no --> X2[Removed:<br/>its plan changed]
  G -- yes --> W{Only waiting for a<br/>better MediUX creator?}
  W -- "yes, none yet" --> X3[Checked cheaply, no render,<br/>no attempt counted]
  W -- "no, or one posted" --> R[Render again with the same design]
  R --> I{Ideal result now?}
  I -- yes --> S[Sent, removed from the list]
  I -- no --> K[Nothing sent, attempt counted,<br/>stays listed]
  R -- title gone from the server --> X4[Removed]
```

A retry only sends when the result is **ideal**: it never replaces a poster with another compromise. A poster you sent by hand and kept (**Keep mine**) isn't replaced; its overlays still update.

### Upgraded files

| What happened | What Simposter does |
|---|---|
| **Radarr upgrades a movie** | The upgrade's webhook goes down the normal [trigger](triggers.md) path. With Resend, a design with overlays renders fresh, since resolution, codecs and audio may have changed; a design without overlays re-uploads the saved poster. |
| **Sonarr upgrades an episode** | Only that season is redone. A followed MediUX title card is sent again (a couple of minutes after the import, and once more 15 minutes later), since the server can drop it. |
| **Jellyfin/Emby gets a new item for the upgraded file** | Simposter looks for the new item for about 40 minutes and sends the poster when it shows up; that server's next scan also delivers it. |
| **The server re-adds a title under a new id** | **Reuse a recent poster for (days)** sends the poster made for the old id, unless the design draws overlays. |
| **Backdrop, thumb art** | Not sent again: each title gets its extras once. |

### Posters changed on the server

After each send, Simposter keeps a small fingerprint of the poster (also logos and backdrops). When a scan sees the server's image changed, it compares:

```mermaid
flowchart TD
  S[Scan: the server has a new image] --> F{Differs from what<br/>Simposter sent?}
  F -- "no, just re-encoded" --> X[Nothing]
  F -- yes --> P{Title's plan}
  P -- Server's poster + overlays --> C[New image becomes the clean copy,<br/>overlays drawn again]
  P -- other --> A{Changed on server setting<br/>or the title's own choice}
  A -- List --> L[Listed in History]
  A -- Notify --> N[Listed + one summary message per scan]
  A -- Put ours back --> R[Listed + the last poster sent again]
```

Titles Simposter never sent a poster to have no fingerprint and are never reported.

### Overlay check {#overlay-refresh}

Overlay check redraws posters whose overlay would now look different (a rating changed, a 4K upgrade, a list changed). It starts from the clean art, never from a poster that already has overlays, and it never touches collections. See [Overlay check](../overlays/other-artwork.md#overlay-refresh).
