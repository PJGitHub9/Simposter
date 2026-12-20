# Collections & Poster Guide

How templates, presets, logos, and badges fit together, how batch processing works, and how Plex Collection posters work specifically (they're a different beast — no TMDb/TVDB entry, no built-in artwork source). If you haven't installed Simposter yet, start with [GETTING_STARTED.md](GETTING_STARTED.md).

---

## Templates & Presets

A **template** is a kind of image Simposter draws, and a **preset** is a saved look for one template. The templates:
- **Poster** — movies and TV shows (and their season posters): places the clearlogo inside a configurable bounding box zone, with matte, fade, top-matte/top-fade, vignette, grain, and wash effects, plus optional overlay badges. (Internally `uniformlogo`.)
- **Thumb art** — the 16:9 image Jellyfin and Emby show in thumbnail views.
- **Title card** — an episode's 16:9 image: its still, the show's logo and the episode's name.
- **Collection** — Plex collections (see below), in two types: **Kometa** (flat/gradient background, centered logo, optional text and border, with its own presets; internally `kometa`) and **Simposter** (the poster editor with your poster presets).

Backdrops are sent as they are (from TMDb, MediUX or the server), so they have no template or presets.

![Presets](images/templates-edit.png)

**Presets** store a named snapshot of a template's settings — logo zone, effect intensities, text overlays (with `{title}`/`{year}`/`{season}` variables), linked overlay badge configuration, and fallback rules (switch to another preset when a logo or textless poster is missing). Presets can be exported and imported as JSON, and shared between installs. A small set of starter presets ships with Simposter (a few poster presets plus Kometa collection presets) — imported automatically at the end of the setup wizard, or pull them in any time via **Import** → **Import Simposter defaults** at the top of the Presets page. The starter presets are read from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository, so new or improved ones arrive without a Simposter update; importing again updates the defaults (presets with other names aren't touched).

---

## Logo System

Logos are sourced from TMDb, Fanart.tv, and TVDB, then merged with priority/fallback logic.

| Mode | Behaviour |
|------|-----------|
| Original | Logo's real colors, untouched |
| Match | Tints logo to match the poster's dominant color |
| Hex | Custom hex color (best with white/monochrome logos) |
| None | No logo rendered (e.g. for a text-only season poster) |

| Preference | Picks |
|------------|-------|
| White | Lowest saturation logo |
| Color | Highest saturation logo |
| First | First available |

**Fallback options when no logo is found:**
- Continue without logo
- Skip rendering entirely
- Switch to a different preset (e.g. a text-only fallback)

A logo drop shadow (Photoshop-style — angle, distance, size, opacity) is also available in the Logo section of poster presets.

![Logo tab in the editor](images/editor-movie-logo.png)

---

## How a poster and logo are picked

Every automatic render (Batch Edit, webhooks, auto-generate, the retry queue, the Poster API) goes through the same steps. The manual editor shows exactly what you pick and never switches to a fallback preset.

![How fallbacks work](images/how-fallbacks-work.png)

The full flow, including where the artwork comes from:

```mermaid
flowchart TD
    A{"Imported poster for this title?<br/>(Poster Import)"} -- yes --> L
    A -- no --> B["1. Collect candidates<br/>sources in your order: TMDb, TVDB, Fanart.tv, MediUX<br/>MediUX sets sorted by your creator ranking"]
    B --> C{"2. A poster matches the<br/>preset's filter?<br/>(Textless / Text / All)"}
    C -- yes --> L
    C -- no --> F{"3. Poster fallback"}
    F -- Skip --> X(["Nothing sent"])
    F -- Continue --> F1["Same preset,<br/>first poster of any kind"] --> L
    F -- Use another preset --> F2["Switch to the fallback preset,<br/>first poster of any kind"] --> L
    L{"4. Logo found?<br/>(by the preset's logo style)"} -- yes --> S
    L -- no --> W{"Preset wants a logo,<br/>and step 3 didn't<br/>switch presets?"}
    W -- no --> S
    W -- yes --> G{"5. Logo fallback"}
    G -- Skip --> X
    G -- Continue --> S
    G -- Use another preset --> G1["Switch to the fallback preset,<br/>pick the poster again with its filter,<br/>use its logo setting"] --> S
    S(["6. Render and send"]) -.-> R["Stays in the retry queue if a fallback was used,<br/>a wanted logo was missing, or a better-ranked<br/>MediUX creator could still post a set"]
```

**Rules worth knowing**
- Only one fallback hop: a fallback preset's own fallbacks are never followed.
- The poster fallback comes first. If it already switched presets, a missing logo just renders without one.
- The logo fallback applies to movies, TV series posters and season posters. A season set to No Logo never triggers it.
- Overlays on a fallback poster follow the original preset's **Use current overlays on fallback poster** option.
- MediUX posters always count as having text, so a preset with the Textless filter never picks one.
- With the All filter, the first source in your order wins: put MediUX first to have it picked over TMDb.
- The retry queue redoes the title later with the **original** preset, so once a textless poster or a logo appears, it gets the intended look.

**Example: a textless preset with a logo fallback.** A textless poster is found but no logo exists anywhere, so the logo fallback switches to the fallback preset (say, a stock poster with no logo). That poster is sent and the title stays in the retry queue; once a logo appears, the retry renders it with the original preset.

**Example: a stock-poster preset using MediUX creators.** Set its filter to All (MediUX posters have text) and put MediUX first in the source order. Your rank-1 creator's set is picked first; if a lower-ranked creator's poster is sent, the title stays in the retry queue until a better-ranked creator posts a set.

---

## Overlay Badges

Badges pull live metadata from your media server (resolution, codec, audio channels; edition title on Plex) or TMDb (studio, streaming platform) and render on top of the poster:

- **Video** — Resolution (4K, 1080p, 720p) and codec (HEVC, AV1, H.264)
- **Audio** — Codec (Atmos, DTS-X, TrueHD), channels, language
- **Edition** — Theatrical, Extended, Director's Cut, IMAX, Unrated
- **Studio / Streaming platform** — Auto-detected
- **Custom images** — Your own badge assets (4K logo, Dolby Vision seal, etc.)
- **Text labels** — Custom text with full font/size/color control
- **Full-poster images** — An image that stretches to fill the whole canvas, e.g. a frame
- **Ratings** — audience and critic scores from your media server or TMDb, or IMDb, Rotten Tomatoes and more from MDBList, as text or as rules

Each badge value can be individually set to **None**, **Text**, **Image**, **URL** or **Simposter Asset** mode — so you can show 4K as a badge image but render Dolby Atmos as text, for example. A whole overlay can also be placed **below** the logo/text instead of the default above.

Every layer can have **Show when** rules (file name, ratings, MDBList lists, show status, days since added, labels…), and you can import Kometa overlay files directly. The full guide is in **[OVERLAYS.md](OVERLAYS.md)**.

---

## Logos, Backdrops, Square Art & Thumb Art

Each library's **Show** switch (at the top of the library page) has a tab per artwork type next to **Posters**, showing what every item currently has on your server, with search, sort and label filters (Logos, Backdrops and Square Art also filter by "missing"). Click an item to open its editor:

![Artwork → Logos](images/logos.png)

- **🖼️ Logos**: pick a clear logo from TMDb, Fanart.tv or TVDB (or upload one) and send it.
- **🎞️ Backdrops**: pick a background image and send it.
- **🔳 Square Art** (Plex only): renders a 1:1 version of the poster with your poster preset, and sends it to Plex's square art slot.
- **🌄 Thumb Art** (Jellyfin/Emby only, shown when the library group has a Jellyfin or Emby library): a 16:9 landscape image with the logo, sent to Jellyfin/Emby's Thumb image.

If the item is on more than one server, Send asks which servers get it. In the poster editor you can also use a **backdrop as the poster background** (Images: Backdrops), with zoom and left/right pan.

---

## Local Assets

**📁 Local Assets** lists the posters Simposter has saved to disk. You can filter by library and folder, change the thumbnail size, rename or delete files, and **resend** a saved poster to its server, or to any server in its library group, without re-rendering it.

---

## Collections

Plex Collections don't have their own TMDb/TVDB entry — there's no built-in metadata match, and critically, **no built-in logo source at all**.

![Collections](images/collections.png)

Click a collection to pick its **Collection type**, Simposter or Kometa:

![Choosing a collection type](images/collection-chooser.png)

### Simposter collections
The same manual editor used for movies/TV, with your poster presets, made collection-aware — upload your own poster/logo, or let it pull one in automatically (see Fanart.tv below). Good if you want full manual control per collection.

### Kometa collections
A dedicated editor, with its own Collection (Kometa) presets, modeled directly on **[bullmoose00](https://github.com/bullmoose00)'s `create_poster.ps1`** (from their [Plex-Stuff](https://github.com/bullmoose00/Plex-Stuff) repo) and the wider Kometa community's poster conventions — flat color or a live-referenced background texture, a 5-style gradient dropdown, centered logo (width-only resize, vertical-offset positioning — matching that script's own logo placement, not a bounding-box system), text, border. Credit to bullmoose00 for the original tool this editor's mechanics are built on. Pulls its background textures and a categorized logo library (aspect ratio, award, franchise, genre, streaming platform, studio, etc.) live from the [Kometa-Team/Defaults-Image-Creation](https://github.com/Kometa-Team/Defaults-Image-Creation) repo, so new textures/logos there show up automatically with no update needed on your end.

![Kometa collection editor](images/kometa-creator.png)

Both types support Save to Disk and sending to your media servers, same as movies/TV.

### Collections across servers

Collections work the same on Plex, Jellyfin and Emby, and both types can send to any server that has the collection. When a library group spans several servers, the same collection on each is matched by name (a trailing "Collection" is ignored) and shown as one card, with a **Show from** switch and a server filter. For collections whose names don't match, use **Collection matching** on the Collections page — see [MEDIA_SERVERS.md](MEDIA_SERVERS.md#collections-across-servers).

### Fanart.tv and Collections

This is the one non-obvious part: TMDb has **no artwork endpoint for Collections at all** — but Fanart.tv's contributor community tags franchise-wide logos under the TMDb collection's own ID (inside its regular movie-artwork namespace). Both collection types fetch this automatically. **Without a Fanart.tv API key, Collection posters have no automatic logo source** — you'd be uploading every collection logo by hand. Set one in Settings → Sources or during the setup wizard; it's free at [fanart.tv/get-an-api-key](https://fanart.tv/get-an-api-key/).

For collections Fanart has no art for (studio/curated/genre collections with no single representative franchise, e.g. "Christmas Movies"), the Simposter collection editor's Logo section has an **"Import Logo From Movie"** picker — pulls in a member movie's own logo instead.

---

## Batch Processing

1. Go to **Batch Edit** (Movies or TV)
2. Select items — search, label filters, or select all
3. Choose a preset
4. **Preview** — step through selected items to spot-check renders before committing
5. Set labels to remove (optional)
6. Run the batch — progress tracked live, results summary shown when complete

![Batch Edit](images/batch-edit.png)

If Settings → Automation's **Plex label to add** is set, every successfully-sent item in the batch gets tagged with it too — that's a global setting, not something you configure per batch run.

Batch rendering uses the **overlay cache** (pre-rendered effect layers) for a 3-5x speedup over a from-scratch render, and runs multiple items concurrently — see the concurrency tip in [Getting Started → Settings Reference](GETTING_STARTED.md#settings-reference) if a batch feels slow.

---

## Smart Retry Queue

When a poster is generated via batch, webhook, or auto-scan and the ideal template conditions aren't met (no clearlogo found, or no textless poster available), Simposter adds the item to a retry queue instead of leaving a compromise poster in place forever. A background job periodically re-attempts it and only re-sends to your servers once the ideal result is actually achieved — a retry that still doesn't meet spec updates the attempt count and leaves it queued, it never re-sends a worse result on top of nothing changing.

![History → Retry Queue](images/history-retry.png)

- **Toggle** on/off in Settings → Automation
- **Retry interval** — configurable in hours
- **Max attempts** — 0 = unlimited, or set a cap
- **Manual override** — sending a poster manually removes it from the queue immediately

Visible in **History → Retry Queue tab**, with per-item reason badges (*No Logo*, *Poster Fallback*, or *Both*), attempt count, and per-item **Retry Now**/**Dismiss** actions.

---

## History

Every poster generation is logged in the **History** tab:
- Timestamp, template, preset, source (manual / batch / webhook / auto-generate)
- Whether a fallback preset was used
- Hover "View" to preview the poster thumbnail
- Filter by library, template, action

![History](images/history.png)

### Changed outside Simposter

After Simposter sends a poster, logo or backdrop, it remembers what it looked like. When a library scan sees that the server's copy changed (Kometa adding an overlay, a manual edit, another tool), it compares the two and lists real changes under **History → Changed Outside Simposter**, with Simposter's version next to the server's. Small differences from the server re-saving or resizing the image don't count.

- Choose what happens when a change is found: don't check, only list it, list it and send a notification, or put Simposter's version back automatically. If another tool keeps changing it, the two will take turns, so automatic put-back is best used when nothing else manages that item's art.
- Per item: **Put Simposter's back** sends what Simposter last sent, **Keep server's** accepts the change and stops reporting it.
- A **Changed** badge marks these items on the Movies, TV Shows, Logos and Backdrops grids; click it to open the list.
- Collection posters are made by hand, so a changed collection poster is only reported: it's listed, and with notify or put-back chosen you get a notification. Simposter never puts a collection poster back or redraws it on its own; **Put Simposter's back** in the list still works when you press it.

Only art Simposter sent is tracked, and only from the version that added this onward.

---

## Tips

- **Textless posters** look best with matte and fade effects — filter for them in the poster picker
- **Save presets** before running a batch so you can reproduce the same look later
- **Overlay cache** gives the biggest batch speed boost — keep it on (Settings → Performance)
- **Concurrent Rendering** can go much higher than you'd expect (up to 10) — see the tip in [Getting Started](GETTING_STARTED.md#settings-reference)
- **Retry queue** means a missing logo today won't be missing forever — Fanart.tv gets new logos regularly
- **A Fanart.tv key matters more than it looks like** if you make Collection posters — it's the only automatic logo source for them
- **Check the Logs page** (bottom of the sidebar) to diagnose webhook or API key issues — every send/batch item now logs its name and how long it took, not just an internal ID
