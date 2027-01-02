# Designs

A **design** is a look you save, such as `simposter-main` for posters. Every poster Simposter makes, by hand or automatic, uses one. (Before v2.3, designs were called presets.)

## Kinds of design {#the-templates}

| Kind | What it's for | Tab on the Designs page |
|---|---|---|
| **Poster** | The 2:3 poster of movies, shows and seasons: a logo in its own box, fades, vignette, grain, text and overlays | Posters |
| **Title card** | An episode's 16:9 image: its still, the show's logo and the episode's name | Title cards |
| **Thumb art** | The 16:9 image Jellyfin and Emby show in thumbnail views | Other art |
| **Backdrop** | The wide background behind a title. Without a backdrop design, backdrops are sent as they are | Other art |
| **Collection (Simposter)** | A collection poster made in the poster designer. These show only for collections | Other art |
| **Collection (Kometa)** | A collection poster with a flat or gradient background and a centred logo | Other art |

A design holds:

- logo zone and effect intensities,
- text overlays (with `{title}`/`{year}`/`{season}` variables),
- linked overlay badge configuration,
- fallback rules (switch to another design when a logo or textless poster is missing).

Designs can be exported and imported as JSON, and shared between installs.

!!! info "Ready-made designs"
    A small set comes with Simposter: a few poster designs, thumb art and title card designs (one with the episode code under the episode name), and Kometa collection designs.

    - **Imported** automatically at the end of the setup wizard, or any time from **Designs → Ready-made**.
    - **Kept current**: they're read from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository, so new or improved ones arrive without a Simposter update (**Check for new**). **Replace** swaps your copy for the newest one; designs with other names aren't touched.

![Designs, Ready-made](../images/starter-designs.png)

## The Designs page

![Designs](../images/templates-edit.png)

**Designs** in the menu has a tab for **Posters**, **Title cards** and **Other art**, and **Ready-made** for the ones that come with Simposter. Under each design's name it says which libraries use it.

- **Preview** shows a design on the right. **Preview on** picks what it's shown on (a random movie, show or season, or a movie you pick) and **Another** picks a different one; the preview updates straight away. The first poster design is shown when the page opens, and the one in the preview is tagged **In preview**.
- **New design** makes a copy of one of your designs to change. To design one on a real title, use **Save as a new design** in the [poster designer](poster-editor.md).
- **Edit** opens the design to edit its values by typing and shows it in the preview (**Close** folds it again): Series/Movie and Season settings, with tabs for Image, Logo, Text, Extras, Fallback and Overlays. The **Overlays** tab sets which overlays the design draws and in what order.
- **Open designer**, on title card, thumb art and backdrop designs, edits them with a large live preview. **All values** is the list to type in.
- **⋯** holds **Rename**, **Duplicate**, **Share as a file** (the design with its overlays, images and fonts) and **Delete**.
- **Fallback** decides what happens when a title has no logo or no matching poster: keep going, skip it, or switch to another design. A tag on the design says it in words, like **No logo: skip**.
- **Export** at the top of the page opens a window where you tick what to export, by kind (**Posters**, **Collection (Kometa)**, **Thumb art**, **Title cards**; **Only these** picks one kind, **Pick some** lists them one by one). **Download** gives you one file, a .zip when overlay images or fonts go with it. Designs you've ticked in the list start ticked.
- **Import** at the top of the page opens a window: **Open file…** takes an exported .json or .zip, or paste JSON in the box. **Import Simposter defaults** brings back the ready-made ones.

When you save a design that is in use, Simposter says which libraries and how many posters it touches, and offers to update them. Nothing is sent unless you say so.

## Thumb art designs

**Thumb art designs** are designed on the 16:9 thumb shape Jellyfin and Emby show, so the logo, text and fades are placed for that shape instead of a poster squeezed into it.

1. **Create** one with **New design** on that card: give it a name and pick a poster design to start from (it begins looking the way that poster design looks as thumb art today).
2. **Open** it to change its values, and press **Preview** to see it on a title's backdrop.
3. **Use** it on a title's **Thumb art** tab and in Batch Edit (the list next to **Send thumb art**).

| Setting | Choices |
|---|---|
| **Backdrop** (Image tab) | **Textless** (the default), **With text** or **Any**. With **With text**, set the logo to None so the title isn't drawn twice. |
| **Fallback** tab | When a title has no backdrop of that kind: use the first available backdrop, skip the title, or use a different thumb art design (for example a textless design for titles with no text backdrop) |

**Thumb art designer.** Press **Open designer** on a thumb art design (it also opens when you create one) to edit it with a big live preview. The Thumb art tab also has **Open designer**, for a thumb art design or a poster design.

| Part | What it does |
|---|---|
| **Preview title** | Search, or **Random** (movies or shows); pick the backdrop and logo under the preview. These are only for the preview: Batch Edit and the Thumb art tab pick them per title. |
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

![Logo tab in the designer](../images/editor-movie-logo.png)

## How a poster and logo are picked

Every automatic render (Batch Edit, webhooks, auto-generate, retries, the Poster API) goes through the same steps. The designer shows exactly what you pick and never switches to a fallback design.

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
    S(["6. Render and send"]) -.-> R["Listed in Waiting for art if a fallback was used,<br/>a wanted logo was missing, or a better-ranked<br/>MediUX creator could still post a set"]
```

**Rules worth knowing**
- Only one fallback hop: a fallback design's own fallbacks are never followed.
- The poster fallback comes first. If it already switched designs, a missing logo just renders without one.
- The logo fallback applies to movies, TV series posters and season posters. A season set to No Logo never triggers it.
- Overlays on a fallback poster follow the original design's **Use current overlays on fallback poster** option.
- MediUX posters always count as having text, so a design with the Textless filter never picks one.
- With the All filter, the first source in your order wins: put MediUX first to have it picked over TMDb.
- Waiting for art makes the title again later with the **original** design, so once a textless poster or a logo appears, it gets the intended look.

**Example: a textless design with a logo fallback.** A textless poster is found but no logo exists anywhere, so the logo fallback switches to the fallback design (say, a stock poster with no logo). That poster is sent and the title stays in Waiting for art; once a logo appears, the retry renders it with the original design.

**Example: a stock-poster design using MediUX creators.** Set its filter to All (MediUX posters have text) and put MediUX first in the source order. Your rank-1 creator's set is picked first; if a lower-ranked creator's poster is sent, the title stays in Waiting for art until a better-ranked creator posts a set.

## Tips

- **Textless posters** look best with matte and fade effects: filter for them in the poster picker
- **Save designs** before running a batch so you can reproduce the same look later
- **Overlay cache** gives the biggest batch speed boost: keep it on (Settings → General → Performance, with **Show advanced** on)
- **Posters rendered at once** can go much higher than you'd expect (up to 10). See the tip under [Settings → General](../reference/settings.md#general)
- **Waiting for art** means a missing logo today won't be missing forever: Fanart.tv gets new logos regularly
- **A Fanart.tv key matters more than it looks like** if you make collection posters: it's the only automatic logo source for them
- **Check Logs** when a webhook or API key doesn't work: every send has its title and how long it took
