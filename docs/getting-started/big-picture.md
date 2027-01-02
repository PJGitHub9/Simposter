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
  HAND["Set by hand<br/>on the title, or with Select"] -- beats the rules --> TP
  TP -- Simposter design --> PRE["Design<br/>the look: art, logo,<br/>text, effects"]
  SRCS["Art sources<br/>TMDb · Fanart.tv · TVDB · MediUX"] --> PRE
  OVL["Overlays<br/>badges, ratings, text"] -- ticked in --> PRE
  TP -- Server's poster + overlays --> OVS["Overlays drawn on<br/>the server's own poster"]
  OVL -.-> OVS
  TP -- MediUX --> MX["From your ranked<br/>MediUX creators"]
  TP -- Don't touch --> KEEP["Nothing sent"]
  PRE --> OUT["Sent to every server<br/>in the library group"]
  OVS --> OUT
  MX --> OUT
  click SRV "../servers/index.html" "Media servers"
  click GRP "../servers/index.html#library-groups" "Library groups"
  click LIB "../guide/poster-plans.html#the-boxes" "The artwork plan"
  click TP "../guide/poster-plans.html#which-plan-a-title-has" "The poster plan gate"
  click RULE "../guide/poster-plans.html#rules" "Poster plan rules"
  click HAND "../guide/poster-plans.html#the-plan-box" "Poster plans"
  click PRE "../guide/presets.html" "Designs"
  click SRCS "../how-it-works/triggers.html#picking-the-art-and-the-fallbacks" "Picking the art"
  click OVL "../overlays/index.html" "Overlays"
  click OVS "../guide/poster-plans.html#posters-from-another-app" "Posters from another app"
  click MX "../guide/mediux.html" "MediUX"
  click KEEP "../guide/poster-plans.html#whats-never-touched" "What's never touched"
  click OUT "../servers/index.html#sending-to-more-than-one-server" "Sending to more than one server"
```

<div class="sp-steps" markdown>

1. **Connect your servers.** Plex, Jellyfin, Emby and Silo, in any mix. Libraries that hold the same movies or shows become one **library group**, so a title shows once and its poster goes to every server.
2. **Pick each library's artwork plan.** Where its posters come from (one of the four poster plans below), plus season posters, backdrops, thumb art and title cards.
3. **Make the exceptions.** A rule turns a Plex label or a Radarr/Sonarr tag into another plan or design. A plan you set on a title by hand beats every rule.
4. **Save a look as a design.** The art filter, logo box, text, fades, grain and the overlays to draw. Ready-made designs come with Simposter.

</div>

## The four poster plans

<div class="grid cards" markdown>

-   :material-palette: **[Simposter design](../guide/poster-plans.md#the-plan-box)**

    ---

    Simposter makes the whole poster: art from TMDb, Fanart.tv, TVDB or MediUX, your logo box, text, effects and overlays. The default.

-   :material-layers-plus: **[Server's poster + overlays](../guide/poster-plans.md#posters-from-another-app)**

    ---

    Another app (Aura, Kometa, Posterizarr, you) picks the poster. Simposter only adds your overlays on top of it.

-   :material-star-circle: **[MediUX](../guide/mediux.md)**

    ---

    Each piece from the highest-ranked of your MediUX creators that has it, moving up when a better-ranked one posts it.

-   :material-lock: **[Don't touch](../guide/poster-plans.md#whats-never-touched)**

    ---

    Hands off. No automatic path changes the poster; only one you send from the designer replaces it.

</div>

Not sure which one fits a library? **[What should I use?](#what-should-i-use)** asks a couple of questions and tells you.

## What starts a poster

Seven things can start a poster. All but two ask the title's poster plan first: the designer sends what you made, and Overlay check only redraws posters that already have overlays.

```mermaid
flowchart LR
  A["Radarr / Sonarr<br/>a file imported or upgraded"] --> G{"Poster plan"}
  T["Tautulli<br/>added, updated, watched"] --> G
  S["Library scan<br/>new titles it finds"] --> G
  B["Batch Edit, or<br/>Select on a library<br/>the titles you tick"] --> G
  R["Waiting for art<br/>on its schedule"] --> G
  O["Overlay check<br/>an overlay would change"] --> RD["Redrawn with<br/>the new overlay"]
  E["The designer<br/>you press Send"] --> D["Sent as you made it"]
  G --> M["Made and sent"]
  click A "../how-it-works/triggers.html#radarr-and-sonarr-webhooks" "Radarr and Sonarr webhooks"
  click T "../automation/webhooks.html#tautulli" "Tautulli"
  click S "../how-it-works/triggers.html#library-scans" "Library scans"
  click B "../how-it-works/triggers.html#batch-edit" "Batch Edit"
  click R "../how-it-works/triggers.html#the-retry-queue" "Waiting for art"
  click O "../overlays/other-artwork.html#overlay-refresh" "Overlay check"
  click E "../how-it-works/triggers.html#the-editor" "The designer"
  click G "../guide/poster-plans.html#which-plan-a-title-has" "The poster plan gate"
  click M "../how-it-works/triggers.html#making-a-simposter-design" "Making a Simposter design"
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
  M-->>S: Found (or tried again: 5 times on Plex,<br/>for about 10 minutes elsewhere)
  Note over S: Poster plan gate: the title's<br/>labels and tags are read fresh
  S->>A: Art that fits the design, and the logo
  A-->>S: Poster art and logo
  Note over S: Draws the design,<br/>then its overlays on top
  S->>M: The poster, to every server in the group
  Note over S: History row, labels,<br/>and Waiting for art if the<br/>design couldn't be met yet
```

- **Didn't arrive?** The [Poster doctor](../reference/troubleshooting.md#poster-doctor) walks you to the cause.
- **Every step logs a tag** you can search for on the Logs page: `[RADARR]`, `[SONARR]`, `[MODE]`, `[AUTO_GEN]`, `[RETRY]`. The [How it works](#how-simposter-decides) pages draw each step in full.

## Where to go next

<div class="grid cards" markdown>

-   :material-compass: **[What should I use?](#what-should-i-use)**

    Question-by-question guides: poster plans, how titles get posters, which artwork is which, where overlays go.

-   :material-cursor-default-click: **[The interface](../guide/interface.md)**

    Clickable tours of the library and title pages, and of the [poster designer](../guide/poster-editor.md).

-   :material-view-gallery: **[Ready-made overlay gallery](../overlays/index.md#starter-overlay-gallery)**

    Every ready-made overlay, with its picture, ready to add in one click.

-   :material-stethoscope: **[Poster doctor](../reference/troubleshooting.md#poster-doctor)**

    Something didn't work? Answer a few questions to find out why.

</div>

## What should I use?

Simposter has more than one way to do most things. Each guide below asks a question or two, then tells you what to use and where to read more. Press an earlier answer to go back and change it.

### Where should posters come from?

The poster plan: Simposter's design, another app's poster with your badges, MediUX, or hands off.

<div class="sp-chooser" data-tree="poster-plan"><noscript>This guide needs JavaScript; every answer is in the table below.</noscript></div>

??? note "All the answers at once"
    <!-- chooser-table: poster-plan -->

### How should titles get their posters?

New titles as they arrive, the ones already there, or one by hand.

<div class="sp-chooser" data-tree="trigger"><noscript>This guide needs JavaScript; every answer is in the table below.</noscript></div>

??? note "All the answers at once"
    <!-- chooser-table: trigger -->

### Which kind of artwork is that?

Posters, season posters, title cards, backdrops, thumb art, square art, logos and collections, by where they show.

<div class="sp-chooser" data-tree="artwork"><noscript>This guide needs JavaScript; every answer is in the table below.</noscript></div>

??? note "All the answers at once"
    <!-- chooser-table: artwork -->

### Where do my overlays go?

Badges on Simposter's posters, on another app's posters, on title cards and on thumb art.

<div class="sp-chooser" data-tree="overlays"><noscript>This guide needs JavaScript; every answer is in the table below.</noscript></div>

??? note "All the answers at once"
    <!-- chooser-table: overlays -->

!!! tip "Something not working?"
    The [Poster doctor](../reference/troubleshooting.md#poster-doctor) works the same way for problems.

## How Simposter decides

Every poster Simposter sends goes down the same road: **something starts it**, **the title's poster plan decides who makes it**, then the poster is **made, sent and remembered**. These pages draw that road from the code, one part at a time.

```mermaid
flowchart LR
  T["1. A trigger<br/>webhook, scan, Batch Edit,<br/>retry, refresh, you"] --> G{"2. Poster plan<br/>for this title"}
  G -- Don't touch --> L[Nothing sent]
  G -- Server's poster + overlays --> O[Overlays drawn on<br/>the clean copy]
  G -- MediUX --> M[MediUX sends its pieces<br/>on its own schedule]
  G -- Simposter design --> P["3. Make the poster<br/>design, art, fallbacks"]
  P --> S["4. Send to every server<br/>in the library group"]
  S --> A["5. Afterwards<br/>labels, extras, History,<br/>Waiting for art"]
  click T "../how-it-works/triggers.html" "Triggers"
  click G "../guide/poster-plans.html#which-plan-a-title-has" "The poster plan gate"
  click O "../guide/poster-plans.html#how-server-poster--overlays-works" "How Server's poster + overlays works"
  click M "../guide/mediux.html#mediux-paths" "MediUX paths"
  click P "../how-it-works/triggers.html#making-a-simposter-design" "Making a Simposter design"
  click S "../how-it-works/triggers.html#sending-and-afterwards" "Sending and afterwards"
  click A "../how-it-works/triggers.html#retries-upgrades-and-changes" "Retries, upgrades and changes"
  click L "../guide/poster-plans.html#whats-never-touched" "What's never touched"
```

Each box is a link to its page. **⤢ Enlarge** opens the diagram full screen.

| Page | Answers |
|---|---|
| [Triggers](../how-it-works/triggers.md) | What starts a poster, and what each trigger checks first |
| [The poster plan gate](../guide/poster-plans.md#which-plan-a-title-has) | Which plan a title has, and what each plan does |
| [Making a Simposter design](../how-it-works/triggers.md#making-a-simposter-design) | Which design, which art, what happens when art is missing |
| [MediUX paths](../guide/mediux.md#mediux-paths) | Auto pick, followed sets and boxsets |
| [Retries, upgrades and changes](../how-it-works/triggers.md#retries-upgrades-and-changes) | Waiting for art, upgraded files, posters changed on the server |
| [What's never touched](../guide/poster-plans.md#whats-never-touched) | Collections, hand-made posters and other things left alone |

!!! tip "Read the logs alongside"
    Each step logs a tag you can search for on the Logs page: `[RADARR]`, `[SONARR]`, `[AUTO_GEN]`, `[BATCH]`, `[MODE]`, `[RETRY]`, `[RESEND]`.
