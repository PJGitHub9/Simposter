---
hide:
  - toc
---

# The big picture

Simposter on one page: what you set up, what starts a poster, and what happens on the way to your server. **The boxes in these diagrams are links**: click one to open its page. **⤢ Enlarge** under a diagram opens it full screen.

## How the pieces fit

```mermaid
flowchart TD
  SRV["Media servers<br/>Plex · Jellyfin · Emby · Silo"] --> GRP["Library groups<br/>one library, on every server"]
  GRP --> LIB["Artwork plan<br/>what the library gets by default"]
  LIB --> TP{"This title's<br/>poster plan"}
  RULE["Poster plan rules<br/>a Plex label or a<br/>Radarr/Sonarr tag"] -- beat the library --> TP
  HAND["Set by hand<br/>editor or Batch Edit"] -- beats the rules --> TP
  TP -- Simposter design --> PRE["Preset<br/>the look: art, logo,<br/>text, effects"]
  SRCS["Art sources<br/>TMDb · Fanart.tv · TVDB · MediUX"] --> PRE
  OVL["Overlays<br/>badges, ratings, text"] -- ticked in --> PRE
  TP -- Keep the server's poster, add overlays --> OVS["Overlays drawn on<br/>the server's own poster"]
  OVL -.-> OVS
  TP -- MediUX --> MX["From your ranked<br/>MediUX creators"]
  TP -- Keep server poster --> KEEP["Nothing sent"]
  PRE --> OUT["Sent to every server<br/>in the library group"]
  OVS --> OUT
  MX --> OUT
  click SRV "../servers/index.html" "Media servers"
  click GRP "../servers/library-groups.html" "Library groups"
  click LIB "../guide/poster-plans.html#1-set-the-librarys-artwork-plan" "The artwork plan"
  click TP "../how-it-works/poster-plan.html" "The poster plan gate"
  click RULE "../guide/poster-plans.html#rules" "Poster plan rules"
  click HAND "../guide/poster-plans.html#poster-plans" "Poster plans"
  click PRE "../guide/presets.html" "Presets"
  click SRCS "../how-it-works/simposter-design.html#picking-the-art-and-the-fallbacks" "Picking the art"
  click OVL "../overlays/index.html" "Overlays"
  click OVS "../overlays/other-artwork.html#posters-from-another-app" "Posters from another app"
  click MX "../guide/mediux.html" "MediUX"
  click KEEP "../how-it-works/skipped.html" "What's never touched"
  click OUT "../servers/library-groups.html#sending-to-more-than-one-server" "Sending to more than one server"
```

<div class="sp-steps" markdown>

1. **Connect your servers.** Plex, Jellyfin, Emby and Silo, in any mix. Libraries that hold the same movies or shows become one **library group**, so a title shows once and its poster goes to every server.
2. **Pick each library's artwork plan.** Where its posters come from (one of the four poster plans below), plus season posters, backdrops, thumb art and title cards.
3. **Make the exceptions.** A rule turns a Plex label or a Radarr/Sonarr tag into another plan or preset. A plan you set on a title by hand beats every rule.
4. **Save a look as a preset.** The art filter, logo box, text, fades, grain and the overlays to draw. Starter presets come with Simposter.

</div>

## The four poster plans

<div class="grid cards" markdown>

-   :material-palette: **[Simposter design](../guide/poster-plans.md#poster-plans)**

    ---

    Simposter makes the whole poster: art from TMDb, Fanart.tv, TVDB or MediUX, your logo box, text, effects and overlays. The default.

-   :material-layers-plus: **[Keep the server's poster, add overlays](../overlays/other-artwork.md#posters-from-another-app)**

    ---

    Another app (Aura, Kometa, Posterizarr, you) picks the poster. Simposter only adds your overlays on top of it.

-   :material-star-circle: **[MediUX](../guide/mediux.md)**

    ---

    Each piece from the highest-ranked of your MediUX creators that has it, moving up when a better-ranked one posts it.

-   :material-lock: **[Keep server poster](../how-it-works/skipped.md)**

    ---

    Hands off. No automatic path changes the poster; only one you send from the editor replaces it.

</div>

Not sure which one fits a library? **[What should I use?](choose.md)** asks a couple of questions and tells you.

## What starts a poster

Seven things can start a poster. All but two ask the title's poster plan first: the editor sends what you made, and Overlay Refresh only redraws posters that already have overlays.

```mermaid
flowchart LR
  A["Radarr / Sonarr<br/>a file imported or upgraded"] --> G{"Poster plan"}
  T["Tautulli<br/>added, updated, watched"] --> G
  S["Library scan<br/>new titles it finds"] --> G
  B["Batch Edit<br/>the titles you tick"] --> G
  R["Retry queue<br/>on its schedule"] --> G
  O["Overlay Refresh<br/>an overlay would change"] --> RD["Redrawn with<br/>the new overlay"]
  E["The editor<br/>you press Send"] --> D["Sent as you made it"]
  G --> M["Made and sent"]
  click A "../how-it-works/triggers.html#radarr-and-sonarr-webhooks" "Radarr and Sonarr webhooks"
  click T "../automation/webhooks.html#tautulli" "Tautulli"
  click S "../how-it-works/triggers.html#library-scans" "Library scans"
  click B "../how-it-works/triggers.html#batch-edit" "Batch Edit"
  click R "../how-it-works/retries-and-upgrades.html#the-retry-queue" "The retry queue"
  click O "../overlays/refresh.html" "Overlay Refresh"
  click E "../how-it-works/triggers.html#the-editor" "The editor"
  click G "../how-it-works/poster-plan.html" "The poster plan gate"
  click M "../how-it-works/simposter-design.html" "Making a Simposter design"
```

## A new movie arrives, step by step

What happens between Radarr importing a file and the poster showing up on your server, for a movie whose plan is Simposter design. Sonarr works the same way for a show, with its seasons.

```mermaid
sequenceDiagram
  autonumber
  participant R as Radarr
  participant S as Simposter
  participant M as Media server
  participant A as TMDb and Fanart.tv
  R->>S: Webhook: movie imported
  Note over S: Checks the secret, the event,<br/>the TMDb id and duplicates<br/>(same title in the last 5 minutes)
  S-->>R: Accepted, the rest runs in the background
  Note over S: Waits 30 seconds so the<br/>server can add the file
  S->>M: Is the movie in the library yet?
  M-->>S: Found (or up to 5 more tries, 15 s apart)
  Note over S: Poster plan gate: the title's<br/>labels and tags are read fresh
  S->>A: Art that fits the preset, and the logo
  A-->>S: Poster art and logo
  Note over S: Draws the preset,<br/>then its overlays on top
  S->>M: The poster, to every server in the group
  Note over S: History row, labels,<br/>and the retry queue if the<br/>preset couldn't be met yet
```

- **Didn't arrive?** The [Poster doctor](../reference/troubleshooting.md#poster-doctor) walks you to the cause.
- **Every step logs a tag** you can search for on the Logs page: `[RADARR_WEBHOOK]`, `[SONARR_WEBHOOK]`, `[MODE]`, `[AUTO_GEN]`, `[RETRY]`. The [How it works](../how-it-works/index.md) pages draw each step in full.

## Where to go next

<div class="grid cards" markdown>

-   :material-compass: **[What should I use?](choose.md)**

    Question-by-question guides: poster plans, how titles get posters, which artwork is which, where overlays go.

-   :material-cursor-default-click: **[The interface](../guide/interface.md)**

    A clickable tour of the main screen, and of the [poster editor](../guide/poster-editor.md).

-   :material-view-gallery: **[Starter overlay gallery](../overlays/gallery.md)**

    Every ready-made overlay, with its picture, ready to add in one click.

-   :material-stethoscope: **[Poster doctor](../reference/troubleshooting.md#poster-doctor)**

    Something didn't work? Answer a few questions to find out why.

</div>
