# Retries, upgrades and changes

## The retry queue

A poster that couldn't follow its preset goes into the retry queue instead of staying a compromise forever. It needs **Retry until the preset can be met** on (Settings → Automation).

| Goes in when | Example |
|---|---|
| A poster fallback switched presets | No textless poster, so the fallback preset was used |
| A logo fallback was used, or a wanted logo was missing | No clearlogo yet |
| A better-ranked MediUX creator could still post a set | The poster came from your #3 creator |
| A poster you queued by hand is waiting for a textless poster | **Add to Retry Queue** in the editor |
| TMDb and Fanart have no poster art for the title yet, so nothing was sent | A movie announced before its key art is out |

```mermaid
flowchart TD
  J[Retry job, on its schedule] --> M{Over the most attempts?}
  M -- yes --> X1[Removed]
  M -- no --> G{Still Simposter design?}
  G -- no --> X2[Removed:<br/>its plan changed]
  G -- yes --> W{Only waiting for a<br/>better MediUX creator?}
  W -- "yes, none yet" --> X3[Checked cheaply, no render,<br/>no attempt counted]
  W -- "no, or one posted" --> R[Render again with the same preset]
  R --> I{Ideal result now?}
  I -- yes --> S[Sent, removed from the queue]
  I -- no --> K[Nothing sent, attempt counted,<br/>stays queued]
  R -- title gone from the server --> X4[Removed]
```

A retry only sends when the result is **ideal**: it never replaces a poster with another compromise.

## Upgraded files

| What happened | What Simposter does |
|---|---|
| **Radarr upgrades a movie** | The upgrade's webhook goes down the normal [trigger](triggers.md) path. With Resend, a preset with overlays renders fresh, since resolution, codecs and audio may have changed; a preset without overlays re-uploads the saved poster. |
| **Sonarr upgrades an episode** | Only that season is redone. A followed MediUX title card is sent again (a couple of minutes after the import, and once more 15 minutes later), since the server can drop it. |
| **Jellyfin/Emby gets a new item for the upgraded file** | Simposter looks for the new item for about 40 minutes and sends the poster when it shows up; that server's next scan also delivers it. |
| **The server re-adds a title under a new id** | **Reuse a recent poster for (days)** sends the poster made for the old id, unless the preset draws overlays. |
| **Backdrop, thumb art** | Not sent again: each title gets its extras once. |

## Posters changed on the server

After each send, Simposter keeps a small fingerprint of the poster (also logos and backdrops). When a scan sees the server's image changed, it compares:

```mermaid
flowchart TD
  S[Scan: the server has a new image] --> F{Differs from what<br/>Simposter sent?}
  F -- "no, just re-encoded" --> X[Nothing]
  F -- yes --> P{Title's plan}
  P -- Keep the server's poster, add overlays --> C[New image becomes the clean copy,<br/>overlays drawn again]
  P -- other --> A{Changed Outside Simposter setting<br/>or the title's own choice}
  A -- List --> L[Listed in History]
  A -- Notify --> N[Listed + one summary message per scan]
  A -- Put ours back --> R[Listed + the last poster sent again]
```

Titles Simposter never sent a poster to have no fingerprint and are never reported.

## Overlay Refresh

Overlay Refresh redraws posters whose overlay would now look different (a rating changed, a 4K upgrade, a list changed). It starts from the clean art, never from a poster that already has overlays, and it never touches collections. See [Overlay Refresh](../overlays/refresh.md).
