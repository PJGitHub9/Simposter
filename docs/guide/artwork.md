# Logos, backdrops, thumb art and collections

Posters aren't the only artwork Simposter handles. The **Show** switch at the top of each library has a tab per artwork type, next to **Posters**. Each shows what's on the server now, with search, sort and label filters, and a count of how many titles have one and how many are missing.

![Logos](../images/logos.png)

## The artwork types

| Type | Servers | What it is |
|------|---------|------------|
| **Logos** | All | The clear logo, the transparent title graphic. Pick one from TMDb, Fanart.tv or TVDB (or upload one) and send it. |
| **Backdrops** | All | The background art behind the poster. Pick one and send it. |
| **Square Art** | Plex only | A 1:1 version of the poster, made with a poster design and sent to Plex's square art slot. |
| **Thumb Art** | Jellyfin, Emby (and Silo, see below) | The 16:9 "Thumb" image shown in thumbnail views, with the logo. The tab only appears for library groups with a Jellyfin or Emby library. |

![Square art](../images/square-art.png)

Silo shows its backdrop where a thumb is asked for: turn on **Send thumb art as the backdrop** for Silo in **Settings → Connections** to send thumb art there as Silo's backdrop. See [Silo](../servers/index.md#silo).

## Sending one

Click a tile to choose a new one from TMDb or Fanart.tv (or make one from a design, for square and thumb art) and send it. If the title is on several servers, you pick which ones get it.

- Square and thumb art start on the **stock-poster** design (the plain poster with its logo); pick another from the list.
- Thumb art lists your **thumb art designs** first (and starts on the first one), then your poster designs fitted to 16:9. **Save as thumb art design** keeps the current look (design, logo size and backdrop position) as a new thumb art design. See [Thumb art designs](presets.md#thumb-art-designs).
- On the Thumb Art tab, the **Missing** filter lists the titles with no thumb art (**Has thumb art** the others); the count of missing ones is next to the title count.

In the poster editor you can also use a **backdrop as the poster background** (Image tab: Backdrops), with zoom and left/right pan.

![Backdrops](../images/backdrops.png)

## Many titles at once

- **Batch Edit → Create posters** can send **Logos**, **Backdrops** and **Thumb art** along with the posters. See [Batch Edit](batch-edit.md#create-posters).
- **New titles** can get a backdrop and thumb art on their own: turn on **Auto-send** in the library's artwork plan. See [Poster plans and automatic posters](poster-plans.md#the-boxes).
- **MediUX sets** can bring a creator's logo, backdrop, square art and thumb art, and keep them up to date. See [MediUX](mediux.md).
- **Overlays on thumb art**: thumb art designs can carry overlays too. See [Overlays on thumb art](../overlays/other-artwork.md#overlays-on-thumb-art).

## Collections

![Collections](../images/collections.png)

Your media servers' movie and TV show collections, on each library's **Collections** page. Collection posters are made by hand: Simposter never makes, replaces or redraws one on its own, and they get no overlays.

Plex Collections don't have their own TMDb/TVDB entry — there's no built-in metadata match, and critically, **no built-in logo source at all**. That's why a [Fanart.tv key matters](#fanarttv-and-collections) here.

### Pick a collection type

Click a collection to pick its **Collection type**:

![Choosing a collection type](../images/collection-type.png)

- **Simposter**: the normal poster editor, with your poster designs.
- **Kometa**: Kometa-style collection posters: a background color or texture, a centered logo and text, with your Collection (Kometa) designs.

Both types support **Save to Disk** and sending to your media servers, same as movies and shows.

#### Simposter collections

The same manual editor used for movies/TV, with your poster designs, made collection-aware — upload your own poster/logo, or let it pull one in automatically (see [Fanart.tv and collections](#fanarttv-and-collections)). Good if you want full manual control per collection.

#### Kometa collections

A dedicated editor, with its own Collection (Kometa) designs, modeled directly on **[bullmoose00](https://github.com/bullmoose00)'s `create_poster.ps1`** (from their [Plex-Stuff](https://github.com/bullmoose00/Plex-Stuff) repo) and the wider Kometa community's poster conventions. Credit to bullmoose00 for the original tool this editor's mechanics are built on.

| Part | What you get |
|---|---|
| **Background** | Flat colour or a live-referenced background texture |
| **Gradient** | A 5-style gradient dropdown |
| **Logo** | Centred, with width-only resize and vertical-offset positioning (matching that script's own logo placement, not a bounding-box system) |
| **Text and border** | As in Kometa's posters |
| **Textures and logo library** | Pulled live from the [Kometa-Team/Defaults-Image-Creation](https://github.com/Kometa-Team/Defaults-Image-Creation) repo, with logos by category (aspect ratio, award, franchise, genre, streaming platform, studio, etc.), so new textures and logos there show up with no update needed on your end |

![Kometa collection editor](../images/kometa-collection.png)

### What Simposter leaves alone

- **No overlays**: collection posters never get overlays. The editor's Overlays card is hidden for collections, Collection (Simposter) designs are saved without overlays, and Overlay Refresh never tracks a collection poster.
- **No automatic posters**: Batch Edit, webhooks and scans never make collection posters. Media Mirror copies collection artwork between servers only if you tick **Also mirror Collections**, and Poster Import uploads collection posters as they are.
- **Changes are only reported**: when a collection poster is changed on the server, it's listed under [Changed outside Simposter](history.md#changed-outside-simposter) (with a notification if you chose that), but Simposter never puts it back by itself. **Put Simposter's back** there still works when you press it.

### Fanart.tv and collections

!!! warning "Get a free Fanart.tv key for collection logos"
    **Without a Fanart.tv API key, collection posters have no automatic logo source**, and you'd be uploading every collection logo by hand. Set one in Settings → Artwork sources or during the setup wizard; it's free at [fanart.tv/get-an-api-key](https://fanart.tv/get-an-api-key/).

- TMDb has **no artwork endpoint for collections at all**.
- Fanart.tv's contributor community tags franchise-wide logos under the TMDb collection's own ID (inside its regular movie-artwork namespace).
- Both collection types fetch this automatically.

For collections Fanart has no art for (studio/curated/genre collections with no single representative franchise, e.g. "Christmas Movies"), the Simposter collection editor's Logo section has an **"Import Logo From Movie"** picker — pulls in a member movie's own logo instead.

### Collections across servers

Collections are matched across servers **by name**, ignoring a trailing "Collection" (Plex "Marvel Cinematic Universe" = Jellyfin "Marvel Cinematic Universe Collection"). When names don't line up, open **Collection matching** on the Collections page:

- Pick the matching collection on each server to link collections with different names (e.g. Plex "MCU" and Jellyfin "Marvel Films").
- Choose **— none —** to split a wrong automatic match.
- **Reset** returns a row to automatic, name-based matching.

Changes save immediately and apply everywhere collections are matched: the merged Collections grid, the send picker and Media Mirror.

Collections work the same on Plex, Jellyfin and Emby, and both types can send to any server that has the collection. When a library group spans several servers, the same collection on each is matched by name (a trailing "Collection" is ignored) and shown as one card, with a **Show from** switch and a server filter.
