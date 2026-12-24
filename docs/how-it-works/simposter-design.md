# Making a Simposter design

When the gate says **Simposter design**, the title goes through these steps.

```mermaid
flowchart TD
  A[Simposter design] --> P1{A matching Simposter design<br/>rule names a preset?}
  P1 -- yes --> OK[That preset]
  P1 -- no --> P2{An older webhook's address<br/>names a preset that still exists?}
  P2 -- yes --> OK
  P2 -- no --> P3{The library has<br/>a design preset?}
  P3 -- yes --> OK
  P3 -- no --> X1[No poster;<br/>the log says to set a design preset]
  OK --> PO{Library sends posters?}
  PO -- no --> EX[Only backdrop / thumb art]
  PO -- yes --> RS{Already has a poster<br/>and the setting is Resend?}
  RS -- "yes, and the resend check passes" --> R[Re-upload the saved poster<br/>to every server in the group]
  RS -- no --> RN[Render fresh]
  RN --> ART[Pick the art: see below]
```

## Resend or render fresh?

**Items that already have a poster: Resend** (the default for new installs) re-uploads the saved poster untouched, but only when that's still what the preset would make. Otherwise it renders fresh:

| The saved poster is rendered fresh instead when... |
|---|
| the preset draws **overlays** (ratings, resolution and file details may have changed) |
| it was made with **another preset**, or with a **fallback** preset |
| the preset was **edited** after it was made |
| it's an **overlay-only** copy of another app's poster |
| there's **no record** of what it was rendered with |

The resend shortcut is for Plex items; the same saved poster then goes to the group's other servers. A title found only on Jellyfin, Emby or Silo is rendered fresh.

**Reuse a recent poster for (days)** is the same idea for a title the server re-added under a new id; it never applies to a preset with overlays.

## Picking the art and the fallbacks

```mermaid
flowchart TD
    A{"Imported poster for this title?<br/>(Poster Import)"} -- yes --> L
    A -- no --> B["Collect candidates<br/>sources in your order: TMDb, TVDB, Fanart.tv, MediUX<br/>MediUX sets sorted by your creator ranking"]
    B --> C{"A poster matches the<br/>preset's filter?<br/>(Textless / Text / All)"}
    C -- yes --> L
    C -- no --> F{"Poster fallback"}
    F -- Skip --> X(["Nothing sent"])
    F -- Continue --> F1["Same preset,<br/>first poster of any kind"] --> L
    F -- Use another preset --> F2["Switch to the fallback preset,<br/>first poster of any kind"] --> L
    L{"Logo found?<br/>(by the preset's logo style)"} -- yes --> S
    L -- no --> W{"Preset wants a logo,<br/>and the poster step didn't<br/>switch presets?"}
    W -- no --> S
    W -- yes --> G{"Logo fallback"}
    G -- Skip --> X
    G -- Continue --> S
    G -- Use another preset --> G1["Switch to the fallback preset,<br/>pick the poster again with its filter"] --> S
    S(["Render and send"]) -.-> R["Into the retry queue if a fallback was used,<br/>a wanted logo was missing, or a better-ranked<br/>MediUX creator could still post a set"]
```

- **MediUX posters always have text**, so a textless filter never picks one.
- **A fallback preset** keeps the first preset's overlays unless that preset's *use current overlays on fallback poster* is off.
- **No TMDb key**: the designers can still use the server's own backdrop and logo.

## Sending and afterwards

```mermaid
flowchart LR
  R[Rendered poster] --> S[Sent to every server<br/>in the library group]
  S --> J{A Jellyfin/Emby copy<br/>not imported yet?}
  J -- yes --> W[Looked for again for ~40 min,<br/>and at its next scan]
  S --> LB[Plex: remove the library's<br/>labels to remove, add your<br/>label after sending]
  S --> H[History row]
  S --> RQ[Retry queue updated]
  S --> EX[New title: backdrop, thumb art,<br/>title cards, once]
```

- **Kometa compatibility** also removes Kometa's "Overlay" label on Plex.
- **Extras go once per title**: later webhooks for it (new episodes, plays) don't send them again, so a backdrop you changed by hand stays.
