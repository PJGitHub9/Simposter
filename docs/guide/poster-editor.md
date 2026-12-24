# Poster editor

![Poster editor](../images/editor-movie.png)

The editor has three columns.

**Left: settings.** At the top is the **preset** (a saved set of settings) with buttons to reload it, save your changes into it, or **Save As** a new preset. Below are four tabs:

| Tab | What's in it |
|-----|--------------|
| **Image** | Posters or backdrops as the background, a text filter (textless only, with text, any), which sources to use (TMDb, Fanart.tv, TVDB, and MediUX once it's switched on, with the creator's name on each poster), the thumbnails to choose from, **View all**, and **Upload** (a file or a link). Cards below set position and zoom, top fade, bottom fade, vignette and grain, and a [look](poster-looks.md) (duotone, halftone, retro film). |
| **Logo** | Logo mode (none, first available, white, color...), style, source, the logo to use, the logo box (size and position), a drop shadow, a [3D logo](poster-looks.md#3d-logo), and [behind the subject](title-behind-subject.md). |
| **Text** | Custom text, such as `{title}` or `{season}`, with font, size, color, alignment, shadow and outline. The text sits in its own box, and can go [behind the subject](title-behind-subject.md). |
| **Extras** | Border and the overlays to draw on this poster. |

![Logo tab](../images/editor-movie-logo.png)

At the bottom: **Labels to remove on send** (Plex only, e.g. Kometa's "Overlay" label) and **Preview**. The preview also updates by itself a moment after you change something.

**Middle: what's on the server now.** The current poster and logo, with ‹ › to switch between servers when the title is on more than one. The column can be hidden with **‹ Hide**.

The **Poster plan** card sets what Simposter does with this title's poster (see [Poster plans](poster-plans.md#poster-plans) and [Posters from another app](../overlays/other-artwork.md#posters-from-another-app)):

- **Simposter design** (the default)
- **MediUX**
- **Server poster + overlays**: keep another app's poster and only add overlays; the card names the preset it draws them with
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
