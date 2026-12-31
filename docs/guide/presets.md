# Designs and templates

A **template** is a kind of image Simposter draws. A **design** is a look you save for one template, such as `simposter-main` for posters. Every render, by hand or automatic, uses a design.

## The templates

- **Poster** — movies and TV shows (and their season posters): places the clearlogo inside a configurable bounding box zone, with matte, fade, top-matte/top-fade, vignette, grain, and wash effects, plus optional overlay badges. (Internally `uniformlogo`.)
- **Thumb art** — the 16:9 image Jellyfin and Emby show in thumbnail views.
- **Title card** — an episode's 16:9 image: its still, the show's logo and the episode's name.
- **Collection** — Plex collections (see [Collections](artwork.md#collections)), in two types: **Kometa** (flat/gradient background, centered logo, optional text and border, with its own designs; internally `kometa`) and **Simposter** (the poster editor with your poster designs).

Backdrops are sent as they are (from TMDb, MediUX or the server), so they have no template or designs.

**Designs** store a named snapshot of a template's settings:

- logo zone and effect intensities,
- text overlays (with `{title}`/`{year}`/`{season}` variables),
- linked overlay badge configuration,
- fallback rules (switch to another design when a logo or textless poster is missing).

Designs can be exported and imported as JSON, and shared between installs.

!!! info "Starter designs"
    A small set ships with Simposter: a few poster designs, thumb art and title card designs (one with the episode code under the episode name), and Kometa collection designs.

    - **Imported** automatically at the end of the setup wizard, or any time with **Import** → **Import Simposter defaults** at the top of the Designs page.
    - **Kept current**: they're read from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository, so new or improved ones arrive without a Simposter update. Importing again updates the defaults; designs with other names aren't touched.

## The Designs page

![Designs](../images/templates-edit.png)

This page lists your designs grouped by template. Every template has a card with its design count, a line on what that image is and a **New design** button; the bar at the top jumps to each one. (This page was called Template Manager before v1.9.123; old links to it still work.)

- **Collections** come in two types: **Kometa** collections have their own designs (the **Collection (Kometa)** group), and **Simposter** collections use your poster designs.
- **Backdrops** are sent as they are, so they have no designs.

- **Preview** shows a design on the right. **Preview on** picks what it's shown on (a random movie, show or season, or a movie you pick) and **Another** picks a different one; the preview updates straight away. The first poster design is shown when the page opens, and the one in the preview is tagged **In preview**.
- **New design** on a Poster or Collection (Kometa) card makes a copy of one of your designs to change here. To design one from scratch, use **Save As** in the poster editor or the Kometa collection editor.
- **Edit** opens the design to edit its values by typing and shows it in the preview (**Close** folds it again), without the poster editor: Series/Movie and Season settings, with tabs for Image, Logo, Text, Extras, Fallback and Overlays. The **Overlays** tab sets which overlays the design draws and in what order.
- **⋯** (More) holds **Rename**, **Duplicate**, **Share as a file** (the design with its overlays, images and fonts) and **Delete**.
- **Fallback** decides what happens when a title has no logo or no matching poster: keep going, skip it, or switch to another design. A tag on the design says it in words, like **No logo: skip**.
- **Export** at the top of the page opens a window where you tick what to export, by kind (**Posters**, **Collection (Kometa)**, **Thumb art**, **Title cards**; **Only these** picks one kind, **Pick some** lists them one by one). **Download** gives you one file, a .zip when overlay images or fonts go with it. Designs you've ticked in the list start ticked.
- **Import** at the top of the page opens a window: **Open file…** takes an exported .json or .zip, or paste JSON in the box. **Import Simposter defaults** brings back the starter designs.

When you change which overlays a design uses, Simposter offers to refresh the posters already sent with it.

## Thumb art designs

**Thumb art designs** are designed on the 16:9 thumb shape Jellyfin and Emby show, so the logo, text and fades are placed for that shape instead of a poster squeezed into it.

1. **Create** one with **New design** on that card: give it a name and pick a poster design to start from (it begins looking the way that poster design looks as thumb art today).
2. **Open** it to change its values, and press **Preview** to see it on a title's backdrop.
3. **Use** it in the Thumb Art editor and in Batch Edit (the list next to **Send thumb art**).

| Setting | Choices |
|---|---|
| **Backdrop** (Image tab) | **Textless** (the default), **With text** or **Any**. With **With text**, set the logo to None so the title isn't drawn twice. |
| **Fallback** tab | When a title has no backdrop of that kind: use the first available backdrop, skip the title, or use a different thumb art design (for example a textless design for titles with no text backdrop) |

**Thumb art designer.** Press **Design** on a thumb art design (it also opens when you create one) to edit it with a big live preview. The Thumb Art editor also has **Open designer**, for a thumb art design or a poster design.

| Part | What it does |
|---|---|
| **Preview title** | Search, or **Random** (movies or shows); pick the backdrop and logo under the preview. These are only for the preview: Batch Edit and the Thumb Art editor pick them per title. |
| **Tabs** (**Backdrop**, **Logo**, **Text**, **Extras**) | The design's settings; the preview follows each change |
| **Boxes** | The logo and text boxes on the preview. Drag a box to move it, or its corner to resize it, and the sliders follow. **Boxes** turns them off. |
| **Save** / **Save as new** / **Undo changes** | Update the design / keep the original and make a copy with your changes / go back to what's saved |
| **Poster designs** in the list | Shown fitted to 16:9. They can't be changed from the designer: **Save** is off, and **Save as new** keeps your changes as a new thumb art design. |

## Title card designs

**Title card designs** draw an episode's title card on the same 16:9 shape, with the episode's still, the show's logo and text such as `{episode_title}` and `{episode_code}`. They have their own designer with a season and episode picker, an optional **second text box**, and title card overlays. Everything about them is in [Title cards](title-cards.md#title-card-designs).

## Logos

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
- Switch to a different design (e.g. a text-only fallback)

A logo drop shadow (Photoshop-style — angle, distance, size, opacity) is also available in the Logo section of poster designs.

![Logo tab in the editor](../images/editor-movie-logo.png)

## How a poster and logo are picked

Every automatic render (Batch Edit, webhooks, auto-generate, the retry queue, the Poster API) goes through the same steps. The manual editor shows exactly what you pick and never switches to a fallback design.

![How fallbacks work](../images/how-fallbacks-work.png)

The full flow, including where the artwork comes from:

```mermaid
flowchart TD
    A{"Imported poster for this title?<br/>(Poster Import)"} -- yes --> L
    A -- no --> B["1. Collect candidates<br/>sources in your order: TMDb, TVDB, Fanart.tv, MediUX<br/>MediUX sets sorted by your creator ranking"]
    B --> C{"2. A poster matches the<br/>design's filter?<br/>(Textless / Text / All)"}
    C -- yes --> L
    C -- no --> F{"3. Poster fallback"}
    F -- Skip --> X(["Nothing sent"])
    F -- Continue --> F1["Same design,<br/>first poster of any kind"] --> L
    F -- Use another design --> F2["Switch to the fallback design,<br/>first poster of any kind"] --> L
    L{"4. Logo found?<br/>(by the design's logo style)"} -- yes --> S
    L -- no --> W{"Design wants a logo,<br/>and step 3 didn't<br/>switch designs?"}
    W -- no --> S
    W -- yes --> G{"5. Logo fallback"}
    G -- Skip --> X
    G -- Continue --> S
    G -- Use another design --> G1["Switch to the fallback design,<br/>pick the poster again with its filter,<br/>use its logo setting"] --> S
    S(["6. Render and send"]) -.-> R["Stays in the retry queue if a fallback was used,<br/>a wanted logo was missing, or a better-ranked<br/>MediUX creator could still post a set"]
```

**Rules worth knowing**
- Only one fallback hop: a fallback design's own fallbacks are never followed.
- The poster fallback comes first. If it already switched designs, a missing logo just renders without one.
- The logo fallback applies to movies, TV series posters and season posters. A season set to No Logo never triggers it.
- Overlays on a fallback poster follow the original design's **Use current overlays on fallback poster** option.
- MediUX posters always count as having text, so a design with the Textless filter never picks one.
- With the All filter, the first source in your order wins: put MediUX first to have it picked over TMDb.
- The retry queue redoes the title later with the **original** design, so once a textless poster or a logo appears, it gets the intended look.

**Example: a textless design with a logo fallback.** A textless poster is found but no logo exists anywhere, so the logo fallback switches to the fallback design (say, a stock poster with no logo). That poster is sent and the title stays in the retry queue; once a logo appears, the retry renders it with the original design.

**Example: a stock-poster design using MediUX creators.** Set its filter to All (MediUX posters have text) and put MediUX first in the source order. Your rank-1 creator's set is picked first; if a lower-ranked creator's poster is sent, the title stays in the retry queue until a better-ranked creator posts a set.

## Tips

- **Textless posters** look best with matte and fade effects — filter for them in the poster picker
- **Save designs** before running a batch so you can reproduce the same look later
- **Overlay cache** gives the biggest batch speed boost — keep it on (Settings → General → Performance)
- **Concurrent Rendering** can go much higher than you'd expect (up to 10) — see the tip under [Settings → General](../reference/settings.md#general)
- **Retry queue** means a missing logo today won't be missing forever — Fanart.tv gets new logos regularly
- **A Fanart.tv key matters more than it looks like** if you make Collection posters — it's the only automatic logo source for them
- **Check the Logs page** (bottom of the sidebar) to diagnose webhook or API key issues — every send/batch item now logs its name and how long it took, not just an internal ID
