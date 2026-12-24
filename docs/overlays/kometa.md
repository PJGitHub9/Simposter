# Kometa overlays

**📐 Overlays → Import Kometa** turns Kometa overlay files into Simposter overlays (one overlay per file).

![Import Kometa](../images/kometa-import.png)

> **Beta.** Kometa import and live Kometa files work, but Kometa files vary a lot and some may still import slightly differently than Kometa draws them. Please report anything that looks off.

1. Add the overlay `.yml` files, or **Paste YAML** to paste one in. Add the images and fonts they use alongside: loose files, a folder, or a zip.
    - **`overlay_files` entries** from your Kometa `config.yml` work too, such as `- default: ratings` with its `template_variables`: Simposter downloads Kometa's built-in file (`defaults/overlays/ratings.yml` from Kometa's GitHub, kept for a week) and expands it with your variables, all entries into one overlay.
    - A `- file:` entry uses the uploaded file with that name.
    - Copying the lines straight out of `config.yml` is fine, even when the first line lost its indent.
2. Pick the library type the files are for:
    - **Movies** or **TV Shows**;
    - **Movies and TV Shows**: one overlay for both kinds of library, like a Kometa file both libraries use. Layers that only apply to one kind, or look different, get a movie/show rule so they only show there.

    Also add the images the files use, unless they're already in Your images from an earlier import: an image with the same file name is reused.
3. **Check** shows a report per file and per overlay: what imported, what was skipped and why, and which images weren't found.
4. **Import** saves the overlays. Re-importing a file updates the same overlay instead of creating a copy.

Then turn the overlays on in a preset (or the editor's Extras → Overlays).

### What carries over

- Kometa's own templates, including `default: templates`, variables, defaults, conditionals and optional values. Simposter expands them the way Kometa does.
- Images from files, links (`url:`, `git:`) and Kometa's defaults (`default:`/`pmm:`). Linked images are downloaded into **Your images**.
- Positions (`horizontal_align`/`vertical_align` and offsets), background boxes (`back_color`, size, radius, padding, border), text with `text(…)` and variables (including the `%`, `#` and `/` rating formats), fonts, outlines.
- `group`/`weight` (as badge sets) and `suppress_overlays` (as hide rules).
- `queues` (layers fill a list of positions, highest weight first), `blur`, images next to text (addon images) and `font_style` for variable fonts.
- Filters: resolution, codecs, channels, language, file path, edition, labels, year, title, studio, ratings, `added`, `tvdb_status`/`tmdb_status`, and the usual modifiers (`.not`, `.regex`, `.gte`, `.lte`, …). Comma-separated values (`label.not: Coming Soon, RequestNeeded`) are split, as in Kometa.
- Builders: `tmdb_movie`, `tmdb_show` and `tvdb_show` ID lists, `mdblist_list`, and `tmdb_discover` with `with_watch_providers` (as a streaming-service rule in its `watch_region`).
- `content_rating` and `network` filters and searches. Kometa's built-in content rating files (`content_rating_us_movie`, `_us_show`, `_uk`, `_au`, `_de`, `_nz`, `commonsense`) check their own country.

### What doesn't

These are listed in the import report:

- builders other than the ID lists and MDBList lists (Trakt, Plex searches, other list sources). Those layers are imported but hidden, so you can see and edit them.
- unknown filters (imported but hidden, with a note on the rule)
- text overlays with no `horizontal_offset`/`vertical_offset` (Kometa rejects these too)
- `text()` with nothing inside (Kometa draws nothing for it either)

An ID list (`tmdb_movie: 123, 456`) is copied at import time. If another tool rewrites the file regularly, use [Live Kometa files](#live-kometa-files) so the list stays current.

### Fonts

Kometa overlay files name font files, and Kometa's default is `Roboto-Medium.ttf`. Simposter finds each font in this order, so imported text looks the same as in Kometa:

1. Fonts you add with the import.
2. Its own font collection (24 open-source families such as Roboto, Oswald, Poppins, Bebas Neue and Playfair Display, in every weight), downloaded the first time it's needed.
3. Kometa's fonts.
4. A regular-weight system font, if it can't find it anywhere.

Your own fonts go in `config/fonts`.

### UMTK and TSSK

Overlay files from [UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa) (upcoming movies/shows, top 10) and TSSK (TV show status) import as described above. Their item lists change daily, so they work best as live Kometa files. TSSK's status overlays use the **Show status** field (from TMDb, so very rarely it can differ from TVDB). An empty TSSK file (nothing to show yet) imports as an overlay with no layers.

## Live Kometa files

Some tools rewrite their Kometa overlay files every day (UMTK and TSSK update their item lists). **📐 Overlays → Advanced → Live Kometa files** (beta) keeps an overlay in step with such a file:

- **File path on the Simposter server**: the `.yml` file. **Browse…** lists the folders on the Simposter server so you can pick it. In Docker, mount the folder with the file into the Simposter container (for example `- /mnt/user/appdata/kometa/config:/kometa/config:ro`) and use the path inside the container.
- **Or a link**: a file someone shares.
    - A GitHub file (`https://github.com/…/overlays.yml`): the page link is turned into the raw file.
    - Kometa's `git: Path/To/File` shorthand (Kometa's Community-Configs repo, as in a Kometa config). `repo:` needs your Kometa `custom_repo`, so paste the full link instead.
    - Each check asks GitHub whether the file changed, so an unchanged file isn't downloaded again.
    - Images the file names by path are looked for relative to the link.
- **Ask before applying changes**: a change is shown as **Changes waiting** and only imported when you press **Apply changes**. Recommended for a link someone else edits, since their changes would otherwise reach your posters at the next check.
- **Overlay name** (optional), **Library type** (Movies / TV shows / Movies and TV shows), and **Check the file** (every hour to once a day).
- **When it changes, re-render posters whose overlay now looks different**: runs Overlay Refresh for every library of that type after the file changes.

Each entry shows when it was last checked and last changed, with **Check now**, **Open overlay**, **Edit**, **Pause/Resume** and **Remove** (removing keeps the overlay it made). Images and fonts the file uses are looked for next to the file and in the folders above it, as Kometa's own paths are relative to its config folder.

Rules you add to the whole overlay ("Show overlay when") are kept when the file is re-imported. Edits to individual layers are replaced by the file's content on the next change.

## Sharing overlays

To give an overlay to another Simposter user, use the **share** button on it in Overlays (or tick several and use **Share selected**). You get:

- a **.yml** file when nothing else is needed. It's plain text, so it can also be opened in a text editor or pasted into a post;
- a **.zip** when the overlay uses images you uploaded or fonts Simposter can't download by itself: `overlay.yml`, the images and the fonts.

Linked images (image links, simposter-assets badges) stay links.

**On the other install**, use **Import overlay** (next to Import Kometa) and pick the file or paste the YAML. Nothing of theirs is overwritten:

| They already have | Result |
|---|---|
| An overlay with the same layers | Reused |
| A different overlay with the same id | Saved as a copy named "(imported)", unless they tick **Replace my copy**, which updates it in place (presets using it pick up the new version) |
| A font with the same name | Kept |

The imported overlay still has to be ticked in a preset (poster editor → Extras → Overlays) to be drawn.

To give someone a preset with its overlays, use the **share** button on the preset in Presets (or **Share selected** for several). Tick **Include overlays** and download:

- a **.zip** when the overlays use images or fonts Simposter can't download by itself: `presets.json`, the images, and the fonts from your `config/fonts`;
- a **.json** when nothing else is needed.

The other install imports it with Presets → Import / Export → **Open file**. Overlays already there with identical layers are reused; a different overlay with the same id is imported under a new id, so nothing of theirs is overwritten. Fonts with a name they already have are kept as they are. Without "Include overlays", the shared preset has its overlays turned off.
