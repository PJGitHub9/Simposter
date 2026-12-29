# Poster editor

<div class="sp-tour">
<img src="../images/editor-movie.png" alt="The poster editor, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:35.5%;--y:20.6%">1<span class="sp-tip"><strong>Preset</strong>The saved look this poster starts from: reload it, save your changes into it, or Save As a new one. <a href="presets.html">Presets</a></span></span>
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
    1. **Preset.** The saved look this poster starts from: reload it, save your changes into it, or Save As a new one. [Presets](presets.md)
    2. **Image, Logo, Text, Extras.** Background art and effects, the logo box, your text, and the border and overlays.
    3. **Art to pick from.** Tick the sources (TMDb, Fanart.tv, TVDB, MediUX) and pick a thumbnail. View all shows every poster; Upload takes a file or a link.
    4. **Position and effects.** Position and zoom, top and bottom fade, vignette and grain, each folded into its own card. [Poster looks](poster-looks.md)
    5. **Before you send.** Plex labels to remove when the poster is sent (like Kometa's Overlay label), and Preview.
    6. **On the server now.** The current poster and logo; ‹ › switches between servers when the title is on more than one.
    7. **Poster plan.** What Simposter does with this title from now on, and where that plan came from: a rule, the library default or you. [Poster plans](poster-plans.md#poster-plans)
    8. **Preview status.** Rendering..., Not up to date or Up to date. The preview also redraws a moment after each change.
    9. **Send.** Send to Media Server renders and uploads it (you pick the servers). Also Save to Disk, Send Logo Only and the retry queue.
    10. **Boxes and Guides.** Boxes draws the logo box and the text box: drag one to move it, or its corner to resize. Guides shows centre lines and a safe area.


The editor has three columns.

**Left: settings.** At the top is the **preset** (a saved set of settings) with buttons to reload it, save your changes into it, or **Save As** a new preset. Below are four tabs:

| Tab | What's in it |
|-----|--------------|
| **Image** | Posters or backdrops as the background, a text filter (textless only, with text, any), which sources to use (TMDb, Fanart.tv, TVDB, and MediUX once it's switched on, with the creator's name on each poster), the thumbnails to choose from, **View all**, and **Upload** (a file or a link). Cards below set position and zoom, top fade, bottom fade, vignette and grain, and a [look](poster-looks.md) (duotone, halftone). |
| **Logo** | Logo mode (none, first available, white, color...), style, source, the logo to use, the logo box (size and position), a drop shadow, and [behind the subject](title-behind-subject.md). |
| **Text** | Custom text, such as `{title}` or `{season}`, with font, size, color, alignment, shadow and outline. The text sits in its own box, and can go [behind the subject](title-behind-subject.md). See [text values](#text-values). |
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

The **Poster plan** card sets what Simposter does with this title's poster (see [Poster plans](poster-plans.md#poster-plans) and [Posters from another app](../overlays/other-artwork.md#posters-from-another-app)):

- **Simposter design** (the default)
- **MediUX**
- **Keep the server's poster, add overlays**: keep another app's poster and only add overlays; the card names the preset it draws them with
- **Keep server poster**

**Right: the preview.** The status shows *Rendering...*, *Not up to date* or *Up to date*. **Boxes** draws the logo box (yellow) and text box (blue) on the preview; drag a box to move it or its corner to resize it. **Guides** shows centre lines and a safe area.

Buttons above the preview:
- **Send to Media Server**: renders and uploads the poster. If the title is on more than one server, you pick which ones get it.
- **Save to Disk**: writes the poster to your output folder (Settings → Output).
- **Send Logo Only**: uploads just the logo.
- **⋯**: add the title to the retry queue (try again later, for example when a textless poster appears on TMDb).

Changes you make here are only used for this poster until you save them into a preset.

## TV shows and seasons

![TV editor](../images/editor-tv.png)

TV shows have one more column: **Seasons**. The series poster and each season poster have their own settings and their own preview.

- Click a season (or the series) to edit it. ‹ › next to "Editing posters for" step through them.
- Tick seasons to include them when you save or send. **All** selects every season, **Series only** just the series poster.
- **Rendered Posters** under the preview shows every poster already rendered in this session.
- A preset can store different settings for seasons (for example no logo, and the text `{season}` instead). Save Preset while a season is open saves the season settings.
