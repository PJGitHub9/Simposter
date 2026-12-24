# Logos, backdrops, square art and thumb art

Posters aren't the only artwork Simposter handles. The **Show** switch at the top of each library has a tab per artwork type, next to **Posters**. Each shows what's on the server now, with search, sort and label filters, and a count of how many titles have one and how many are missing.

![Logos](../images/logos.png)

## The artwork types

| Type | Servers | What it is |
|------|---------|------------|
| **Logos** | All | The clear logo, the transparent title graphic. Pick one from TMDb, Fanart.tv or TVDB (or upload one) and send it. |
| **Backdrops** | All | The background art behind the poster. Pick one and send it. |
| **Square Art** | Plex only | A 1:1 version of the poster, made with a poster preset and sent to Plex's square art slot. |
| **Thumb Art** | Jellyfin, Emby (and Silo, see below) | The 16:9 "Thumb" image shown in thumbnail views, with the logo. The tab only appears for library groups with a Jellyfin or Emby library. |

![Square art](../images/square-art.png)

Silo shows its backdrop where a thumb is asked for: turn on **Send thumb art as the backdrop** for Silo in **Settings → Media Servers** to send thumb art there as Silo's backdrop. See [Silo](../servers/silo.md).

## Sending one

Click a tile to choose a new one from TMDb or Fanart.tv (or make one from a preset, for square and thumb art) and send it. If the title is on several servers, you pick which ones get it.

- Square and thumb art start on the **stock-poster** preset (the plain poster with its logo); pick another from the list.
- Thumb art lists your **thumb art presets** first (and starts on the first one), then your poster presets fitted to 16:9. **Save as thumb art preset** keeps the current look (preset, logo size and backdrop position) as a new thumb art preset. See [Thumb art presets](presets.md#thumb-art-presets).
- On the Thumb Art tab, the **Missing** filter lists the titles with no thumb art (**Has thumb art** the others); the count of missing ones is next to the title count.

In the poster editor you can also use a **backdrop as the poster background** (Image tab: Backdrops), with zoom and left/right pan.

![Backdrops](../images/backdrops.png)

## Many titles at once

- **Batch Edit → Create posters** can send **Logos**, **Backdrops** and **Thumb art** along with the posters. See [Batch Edit](batch-edit.md#create-posters).
- **New titles** can get a backdrop and thumb art on their own: turn on **Auto-send** in the library's artwork plan. See [Poster plans and automatic posters](poster-plans.md#get-posters-automatically-for-new-movies-and-episodes).
- **MediUX sets** can bring a creator's logo, backdrop, square art and thumb art, and keep them up to date. See [MediUX](mediux.md).
- **Overlays on thumb art**: thumb art presets can carry overlays too. See [Overlays on thumb art](../overlays/other-artwork.md#overlays-on-thumb-art).
