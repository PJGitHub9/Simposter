# Poster editor and looks

<div class="sp-tour">
<img src="../images/editor-movie.png" alt="The poster editor, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:35.5%;--y:20.6%">1<span class="sp-tip"><strong>Design</strong>The saved look this poster starts from: reload it, save your changes into it, or Save As a new one. <a href="presets.html">Designs</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:39.4%;--y:34.4%">2<span class="sp-tip"><strong>Image, Logo, Text, Extras</strong>Background art and effects, the logo box, your text, and the border and overlays.</span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:30.5%;--y:45.7%">3<span class="sp-tip"><strong>Art to pick from</strong>Tick the sources (TMDb, Fanart.tv, TVDB, MediUX) and pick a thumbnail. View all shows every poster; Upload takes a file or a link.</span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:14.8%;--y:65.8%">4<span class="sp-tip"><strong>Position and effects</strong>Position and zoom, top and bottom fade, vignette and grain, each folded into its own card. <a href="poster-looks.html">Poster looks</a></span></span>
<span class="sp-pin  sp-tip-up" role="button" tabindex="0" aria-expanded="false" style="--x:30.5%;--y:83.6%">5<span class="sp-tip"><strong>Before you send</strong>Plex labels to remove when the poster is sent (like Kometa's Overlay label), and Preview.</span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:54.3%;--y:13.2%">6<span class="sp-tip"><strong>On the server now</strong>The current poster and logo; ‹ › switches between servers when the title is on more than one.</span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:54.3%;--y:52.5%">7<span class="sp-tip"><strong>Poster plan</strong>What Simposter does with this title from now on, and where that plan came from: a rule, the library default or you. <a href="poster-plans.html#poster-plans">Poster plans</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:60%;--y:6.5%">8<span class="sp-tip"><strong>Preview status</strong>Rendering..., Not up to date or Up to date. The preview also redraws a moment after each change.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:92%;--y:6.5%">9<span class="sp-tip"><strong>Send</strong>Send to Media Server renders and uploads it (you pick the servers). Also Save to Disk, Send Logo Only and the retry queue.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:90.6%;--y:15.5%">10<span class="sp-tip"><strong>Boxes and Guides</strong>Boxes draws the logo box and the text box: drag one to move it, or its corner to resize. Guides shows centre lines and a safe area.</span></span>
</div>
<p class="sp-tour-hint">Select a numbered dot to see what that part does. The same notes are listed under the picture.</p>

??? note "The numbered points"
    1. **Design.** The saved look this poster starts from: reload it, save your changes into it, or Save As a new one. [Designs](presets.md)
    2. **Image, Logo, Text, Extras.** Background art and effects, the logo box, your text, and the border and overlays.
    3. **Art to pick from.** Tick the sources (TMDb, Fanart.tv, TVDB, MediUX) and pick a thumbnail. View all shows every poster; Upload takes a file or a link.
    4. **Position and effects.** Position and zoom, top and bottom fade, vignette and grain, each folded into its own card. [Poster looks](#poster-looks)
    5. **Before you send.** Plex labels to remove when the poster is sent (like Kometa's Overlay label), and Preview.
    6. **On the server now.** The current poster and logo; ‹ › switches between servers when the title is on more than one.
    7. **Poster plan.** What Simposter does with this title from now on, and where that plan came from: a rule, the library default or you. [Poster plans](poster-plans.md#the-plan-box)
    8. **Preview status.** Rendering..., Not up to date or Up to date. The preview also redraws a moment after each change.
    9. **Send.** Send to Media Server renders and uploads it (you pick the servers). Also Save to Disk, Send Logo Only and the retry queue.
    10. **Boxes and Guides.** Boxes draws the logo box and the text box: drag one to move it, or its corner to resize. Guides shows centre lines and a safe area.


The editor has three columns.

**Left: settings.** At the top is the **design** (a saved set of settings) with buttons to reload it, save your changes into it, or **Save As** a new design. Below are four tabs:

| Tab | What's in it |
|-----|--------------|
| **Image** | Posters or backdrops as the background, a text filter (textless only, with text, any), which sources to use (TMDb, Fanart.tv, TVDB, and MediUX once it's switched on, with the creator's name on each poster), the thumbnails to choose from, **View all**, and **Upload** (a file or a link). Cards below set position and zoom, top fade, bottom fade, vignette and grain, and a [look](#poster-looks) (duotone, halftone). |
| **Logo** | Logo mode (none, first available, white, color...), style, source, the logo to use, the logo box (size and position), a drop shadow, and [behind the subject](#title-behind-the-subject). |
| **Text** | Custom text, such as `{title}` or `{season}`, with font, size, color, alignment, shadow and outline. The text sits in its own box, and can go [behind the subject](#title-behind-the-subject). See [text values](#text-values). |
| **Extras** | Border and the overlays to draw on this poster. |

#### Text values

| Value | Becomes |
|-------|---------|
| `{title}` | The title |
| `{year}` | The year |
| `{season}` | On a season poster: "Season 1", or "Specials" |
| `{season number}` | The season number, such as 1 |
| `{season name}` | The season's own name, such as "Murder House": the one your server has, or TMDb's when the server only says "Season 1". A season without a name becomes "Season 1". |

![Logo tab](../images/editor-movie-logo.png)

At the bottom: **Labels to remove on send** (Plex only, e.g. Kometa's "Overlay" label) and **Preview**. The preview also updates by itself a moment after you change something.

**Middle: what's on the server now.** The current poster and logo, with ‹ › to switch between servers when the title is on more than one. The column can be hidden with **‹ Hide**.

The **Poster plan** card sets what Simposter does with this title's poster (see [Poster plans](poster-plans.md#the-plan-box) and [Posters from another app](poster-plans.md#posters-from-another-app)):

- **Simposter design** (the default)
- **MediUX**
- **Server's poster + overlays**: keep another app's poster and only add overlays; the card names the design it draws them with
- **Don't touch**

**Right: the preview.** The status shows *Rendering...*, *Not up to date* or *Up to date*. **Boxes** draws the logo box (yellow) and text box (blue) on the preview; drag a box to move it or its corner to resize it. **Guides** shows centre lines and a safe area.

Buttons above the preview:
- **Send to Media Server**: renders and uploads the poster. If the title is on more than one server, you pick which ones get it.
- **Save to Disk**: writes the poster to your output folder (Settings → Files and Kometa).
- **Send Logo Only**: uploads just the logo.
- **⋯**: add the title to the retry queue (try again later, for example when a textless poster appears on TMDb).

Changes you make here are only used for this poster until you save them into a design.

## TV shows and seasons

![TV editor](../images/editor-tv.png)

TV shows have one more column: **Seasons**. The series poster and each season poster have their own settings and their own preview.

- Click a season (or the series) to edit it. ‹ › next to "Editing posters for" step through them.
- Tick seasons to include them when you save or send. **All** selects every season, **Series only** just the series poster.
- **Rendered Posters** under the preview shows every poster already rendered in this session.
- A design can store different settings for seasons (for example no logo, and the text `{season}` instead). Save Design while a season is open saves the season settings.

## Poster looks

A **Look** restyles the poster's background. It's saved in the design, so every poster made with it gets it. Added in v2.1.0.

**Image tab → Look.** The look changes only the background image. Mattes, fades, the logo, text and overlays are drawn on top afterwards, so they stay clean.

| Look | What it does | Settings |
| --- | --- | --- |
| None | Leaves the background as it is | |
| Duotone | Turns the image into two colours: one for the shadows, one for the highlights | Shadows and Highlights colours, or **Colours from the poster** |
| Halftone | Redraws the image as a grid of dots, bigger where it's darker | **Ink on paper** (two colours) or **In the poster's colours**, dot size |

- **Strength** mixes the look with the original: 100% is the full look, 50% halfway.
- **Colours from the poster** picks the darkest common colour and the most colourful bright one, so each poster gets its own pair.
- **Halftone on dark art** spreads the art over the full range of light and dark first, so faces keep their shape.
- **Repeatable:** the same poster and settings always draw the same picture.
- **Speed:** each look adds well under a second per poster.
- **Grain** (Vignette & grain card) still works on top of any look.
- **[Title behind the subject](#title-behind-the-subject)** finds the subject on the raw art, so a look doesn't affect it.

### Design options

For editing designs by hand or in Template Manager.

| Option | Values |
| --- | --- |
| `look_type` | `none`, `duotone`, `halftone` |
| `look_strength` | 0 to 1 |
| `look_dark`, `look_light` | Hex colours (duotone shadows/highlights, halftone ink/paper) |
| `look_from_poster` | true or false (duotone) |
| `look_halftone_mode` | `mono` or `color` |
| `look_dot_size` | 6 to 80 px |

## Title behind the subject

The main subject of the art (a person, a car, a creature) is drawn in front of the logo or the custom text, so the title sits behind it. It's an add-on you install from Settings, because it needs a machine-learning model that would make the Docker image much bigger. Added in v2.1.0.

### Turn it on

**Settings → General and security → Title behind the subject**, pick a model, then **Install**.

| Step | What happens | Needs |
| --- | --- | --- |
| 1 | ONNX Runtime 1.32.0 (about 80 MB) is installed with pip. If this Python or platform has no build of it, the newest version that fits (1.19 or newer) is installed instead | pypi.org |
| 2 | The model is downloaded and its SHA-256 checked | github.com |
| 3 | The model is loaded once to check it works | |

- **Where it goes:** `config/addons/cutout/`, so it stays through container updates. Nothing is added to the image.
- **Progress** shows while it installs. If a step fails, the card says which one and why, and nothing half-installed is kept.
- **Running from source** (no Docker): the add-on goes into the Python that runs Simposter. ONNX Runtime 1.24 and newer need Python 3.11 or newer, so Python 3.10 gets 1.23.2. Older Python has no build at all, and the card says so.
- **New image with another Python or CPU:** the card says to install again (the runtime is built for one Python).
- **Remove** deletes the runtime, the model and the cached masks. Designs with the toggle on then render as usual.

### Models

| Model | Download | Speed per poster | Edges | Licence |
| --- | --- | --- | --- | --- |
| **Best edges** (IS-Net general use, default) | 179 MB | about 1 to 3 s on a typical CPU | Clean, keeps hair and thin parts | Code Apache-2.0; trained on the DIS5K dataset, which has its own terms of use |
| **Fast** (U2-Net small) | 4.6 MB | under a second | Rougher, can miss thin parts | Apache-2.0 |

Both come from the rembg project's releases. Switching model downloads the new one and deletes the old one. With the runtime, about 260 MB (Best edges) or 85 MB (Fast) on disk.

### Use it in a design

| Where | Toggle |
| --- | --- |
| **Logo tab → Behind the subject** | Put the logo behind the subject |
| **Text tab → Behind the subject** | Put the text behind the subject |

- **Order:** background art, then the logo and text, then the subject cut from the art on top, then the overlays above the logo.
- **No clear subject** (a flat graphic poster, a landscape): the poster renders as usual, and the log says why.
- **The logo or text stays readable:** each line of it is checked on its own. If the subject would hide more than **Hide at most** (40% by default; a slider on the Logo and Text tabs, and in Batch Edit) of any line, the whole logo or text is drawn in front as usual, and the log names the title and how much was covered. Set it to 100% to always keep it behind.
- **Gaps in the subject are filled:** the model is sometimes unsure about part of the subject, like a face framed by a beard and hat, and the title would show through it. A gap that is fully inside the subject and smaller than 2% of the art is made solid. Background that reaches the edge of the art, and bigger openings, stay open.
- **Found on the raw art:** the subject is found on the background image as it was downloaded, before the [look](#poster-looks), grain, mattes, fades, vignette and overlays, then lined up with the poster's zoom and position. So none of those change what counts as the subject, and the cut-out is reused even with grain.
- **Masks are cached** in `config/cache/masks/` (the newest 400), so a re-render of the same art doesn't run the model again.
- Saved in the design, so Batch Edit, webhooks and automation use it too. Works on posters, title cards, backdrops and thumb art.
