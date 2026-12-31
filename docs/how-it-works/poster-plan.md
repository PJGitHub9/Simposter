# The poster plan gate

Before an automatic path renders anything, it asks one question: **what is this title's poster plan?** The answer comes from the title's TMDb id (movies) or TVDB id (shows); a title with neither is always Simposter design.

## Which plan a title has

```mermaid
flowchart TD
  A[A title] --> H{Plan set by hand<br/>editor or Batch Edit?}
  H -- yes --> HP[That plan]
  H -- no --> R{A poster plan rule matches?<br/>Plex label, Radarr/Sonarr tag}
  R -- yes --> RP["The rule's plan<br/>(several rules: the hands-off one wins,<br/>then the higher rule)"]
  R -- no --> D{Library default<br/>set?}
  D -- yes --> DP[The library default]
  D -- no --> SD[Simposter design]
```

Webhooks read the title's Plex labels and its Radarr/Sonarr tags **fresh** (tags at most once a minute), so a label added a moment ago counts.

## What the gate turns the plan into

The plan is then turned into what an automatic path actually does:

```mermaid
flowchart TD
  P[Title's plan] --> M{MediUX auto pick?}
  M -- yes --> N["Nudge MediUX to look for new pieces"] --> MF{Poster follows a set<br/>with overlays?}
  MF -- yes --> OO[Keep the server's poster, add overlays]
  MF -- no --> LA1[Keep server poster]
  M -- no --> F{Simposter design?}
  F -- no --> SAME[Keep server poster or<br/>Keep the server's poster, add overlays, as set]
  F -- yes --> FS{Poster follows a MediUX set<br/>you imported?}
  FS -- "yes, with overlays" --> OO
  FS -- "yes, no overlays" --> LA2[Keep server poster]
  FS -- no --> BX{A followed boxset<br/>claims this title?}
  BX -- yes --> LA3[Keep server poster:<br/>the boxset sends it]
  BX -- no --> FULL[Simposter design:<br/>render it]
```

| Result | What the automatic path does |
|---|---|
| **Simposter design** | [Makes the poster](simposter-design.md) |
| **Keep the server's poster, add overlays** | Draws the preset's overlays on the clean copy of the server's poster, for this title and its copies in the library group. Nothing if sending is off or no preset is known. |
| **Keep server poster** | Sends nothing. A boxset title gets its poster from the boxset instead. |

!!! info "MediUX titles are never rendered by a trigger"
    A webhook, scan or retry only *prompts* MediUX (auto pick) to look for new pieces. MediUX sends them itself; see [MediUX paths](mediux.md).

## Other pieces

The plan above is for the **poster**. Season posters, backdrop, thumb art and title cards each have their own choice in the library's artwork plan or a rule's **Other pieces** (see [Poster plans](../guide/poster-plans.md#rules)).

| Piece | Sent automatically when |
|---|---|
| **Season posters** | With the show poster, unless the library keeps the server's season posters. "Simposter design" seasons with their own preset are drawn separately with that preset. |
| **Backdrop, thumb art** | Once per new title, after its poster, when **Auto-send** is on for them. Not for Keep server poster or MediUX titles (thumb art: Jellyfin and Emby only). |
| **Title cards** | For a new Simposter design show when the library's title cards are on; MediUX cards come through MediUX. |
