# Overlays

Overlays are badges, images and text drawn on top of a poster: a 4K or Dolby Vision badge, the audience rating, a "NEW SEASON" ribbon, a frame. Simposter draws them into the poster it renders, so whatever server receives the poster (Plex, Jellyfin, Emby, Silo) shows them.

This guide covers building overlays, the rules that decide which posters get which layers, importing Kometa overlay files, ratings and lists from MDBList, and keeping posters up to date when their overlay would change.

- [What overlays can do](#what-overlays-can-do)
- [How overlays fit in](#how-overlays-fit-in)
- [Building an overlay](#building-an-overlay)
- [Show when: rules](#show-when-rules)
- [Text with values](#text-with-values)
- [Badge sets and hide rules](#badge-sets-and-hide-rules)
- [Importing Kometa overlays](#importing-kometa-overlays)
- [Ratings](#ratings)
- [MDBList ratings and lists](#mdblist-ratings-and-lists)
- [Lists from WeTrakr, SIMKL and Floppy](#lists-from-wetrakr-simkl-and-floppy)
- [Scheduler](#scheduler)
- [Overlay Refresh](#overlay-refresh)
- [Posters from another app](#posters-from-another-app)
- [Overlays on title cards](#overlays-on-title-cards)
- [Live Kometa files](#live-kometa-files)
- [Sharing overlays](#sharing-overlays)
- [Reading the overlay log](#reading-the-overlay-log)
- [Limits](#limits)

---

## What overlays can do

**Show information about the item**
- Quality badges: resolution (4K, 1080p…), HDR/Dolby Vision (from the file name), video codec, audio codec, channels and language, with a different image or text per value.
- Edition (Director's Cut, Extended, IMAX…), studio or TV network logo, and where the title streams.
- Audience and critic ratings, as a number on the poster or as a rule (e.g. a frame only above 8.5). They come from your media server (Plex's audience/critic rating, Jellyfin/Emby's community/critic rating) with no extra setup, or from MDBList (IMDb, Rotten Tomatoes, Metacritic, TMDb, Trakt, Letterboxd, MyAnimeList) with an MDBList key.
- Any text, with values filled in per item: `{title}`, `{year}`, `{audience_rating}`, `{resolution}`…

**Decide which posters get which layers**
- Rules on resolution, codecs, audio, file name (patterns), edition, labels, year, title, studio, streaming service, ratings, days since added, show status, TMDb/TVDB ID lists, and membership of lists on MDBList, WeTrakr, SIMKL or Floppy.
- Badge sets: show only the best match of several (e.g. "4K DV" over "4K HDR" over "4K").
- Hide rules: one layer hides others when it's drawn.
- Rules for a whole overlay (e.g. only for 4K items).

**Work with movies, TV shows and seasons**
- TV shows and seasons use their best episode's quality: a show with any 4K episode counts as 4K, as in Kometa, and each season poster uses its own episodes. Run a TV scan to fill this in.

**Look the way you want**
- Your own images, image links, full-poster frames, text in any font (yours, Simposter's font collection, or Kometa's), background boxes with rounded corners and borders, outlines, blur, and Kometa-style positions and queues.

**Reuse what you have**
- Import Kometa overlay files (including Kometa's own default templates, UMTK and TSSK), or keep an overlay in step with a file another tool rewrites daily.
- Share a preset together with its overlays and images as a single file.

**Stay current**
- Overlay Refresh finds posters whose overlay would now look different (a new rating, a list, an upgrade, an edited overlay) and re-sends them, on a schedule or right after you edit an overlay, and says what changed.

Works with Plex, Jellyfin, Emby and Silo. Labels and editions come from Plex only; see [Limits](#limits).

---

## How overlays fit in

![Overlays page](images/overlays.png)

- An **overlay** is a named set of **layers**. You build overlays in **📐 Overlays** (sidebar).
- An overlay does nothing until it's turned on in a **preset** (Presets page) or in the poster editor (**Extras → Overlays**). A preset can use several overlays.
- Each overlay sits **above** the logo and text by default; tick **Place below logo & text** next to it in the editor's Extras → Overlays to draw it underneath.
- Overlays apply wherever that preset renders: the manual editor, Batch Edit, webhooks, auto-generate and the retry queue.
- Poster presets support overlays. Collection (Kometa) presets don't.

Simposter renders the poster from the original artwork with the overlay baked in. It doesn't stack badges on top of whatever poster is currently on your server, so a poster never collects two copies of the same badge.

---

## Building an overlay

Open **📐 Overlays** and create an overlay. The editor has a preview on the right and three tabs on the left:

![The overlay editor](images/overlay-editor.png)

1. **Layers**: the layers, top of the list = drawn on top. Drag on the preview to move a layer; use the ↑ ↓ buttons to change its order.
2. **Badge sets**: groups of layers where only one is shown (see [below](#badge-sets-and-hide-rules)).
3. **Show overlay when**: rules for the whole overlay. When they don't match an item, none of its layers are drawn.

### Layer types

**+ Add layer** offers:

| Layer | What it shows |
|-------|---------------|
| **Video** | Resolution or video codec, with a different image or text per value |
| **Audio** | Audio codec, channels or language, per value |
| **Edition** | Director's Cut, Extended, IMAX… (Plex editions) |
| **Streaming** | Where the title streams, from TMDb, for the region you pick |
| **Studio** | The studio or TV network logo |
| **Image** | One of your images, or an image link |
| **Text** | Any text, with [values](#text-with-values) like `{audience_rating}` |
| **Full-poster image** | An image stretched over the whole poster, e.g. a frame (use a PNG with a see-through middle) |

Imported Kometa files can also create **background box** layers (a coloured box with no image or text).

For the badge layers, each value gets its own setting: **None** (draw nothing), **Text**, **Image** (one of your images), **URL** (an image link), or **Simposter Asset** (a logo from the Simposter assets repo, e.g. studio and streaming logos).

### Each layer's tabs

- **Look**: the layer's own settings (image, text, font, colours), plus an optional **background box** and **outline** (text).
- **Position**: a 3×3 **Pin to** grid and distances from that edge in pixels of the finished 2000×3000 poster.
- **Show when**: the layer's own rules (see below).

A ⚠ on a layer's header means something is incomplete, for example an image layer with no image, empty text, or a rule with no value. Hover it for the reason.

### Preview

- **Preview with: Example values** lets you set test values (resolution, codecs, ratings…) and see which layers appear. Only the fields your overlay uses are listed; **More values** shows the rest.
- **Preview with: A real movie or show** uses a real item's data from your library, including its MDBList ratings.
- A **title card overlay** is previewed on a TV show only. Pick the show, then the **Episode**: the preview uses that episode's own title card from your server (before Simposter's overlays) and its episode code, title and numbers.
- **Enlarge** (the button on the preview's corner) opens the preview as big as your window allows. You can still drag layers there; Esc or a click outside closes it.
- For a frame or border, use a **Full-poster image** layer (**Full-card image** on a title card overlay). An **Image** layer is drawn at its own size, so a full-size frame there may stop short of the edges; picking a full-size image for one switches it over.
- **Compare on several posters** shows small previews for three example items plus any real items you add, so you can check a rule set at a glance.
- Layers that won't be drawn for the current values show faded in the main preview.

The editor asks before closing with unsaved changes.

### Your images

**Your images** (on the Overlays page, under Your overlays; it stays open or closed the way you left it) holds uploaded overlay images. Images from imported Kometa files and starter overlays land here too. Each image says which overlays use it (**In 2 overlays**, or **Not used**), and deleting one that's in use lists those overlays first. **Upload images** takes several files at once, or drag files onto the box.

---

## Show when: rules

Every layer, and every overlay as a whole, can have rules. All of a layer's rules have to match for it to be drawn. Pick a **field**, an **operator** and a **value**:

| Group | Fields |
|-------|--------|
| **Video** | Resolution (4K / 1080p / 720p / SD), video codec |
| **Audio** | Audio codec, audio channels, audio language |
| **File** | File path / name (pattern match on the file name, e.g. TRaSH naming, CAM/TS, `{edition-…}` tags), edition (Plex only) |
| **Ratings** | Audience rating (0–10) and critic rating (0–10), from your media server or MDBList ([Ratings](#ratings)). MDBList score, IMDb, Rotten Tomatoes (critics and audience), Metacritic, TMDb, Trakt, Letterboxd need an [MDBList key](#mdblist-ratings-and-lists). |
| **Lists** | On a list from MDBList, WeTrakr, SIMKL or Floppy (see [Lists from other services](#lists-from-wetrakr-simkl-and-floppy)) |
| **Dates** | Today's date, date added, days since added, release date, days since release |
| **Item** | Label (Plex only), movie or show, media server, year, show status (TV), TMDb ID, TVDB ID, title, studio, streaming platform, content rating, network (TV), streaming service |

Operators depend on the field:

- **Text and choice fields**: is, is not, is any of, is none of, contains, matches pattern, is set, is empty.
- **Numbers**: is at least, is above, is at most, is below, is exactly, is known, is unknown.
- **Lists**: is on, is on any of, is not on.
- **Dates**: is between, is not between, is after, is before, is on or after, is on or before. Today's date only has "is between" / "is not between".

Notes on some fields:

- **Today's date** is for seasonal overlays. Tick **Every year** to pick a month and day for each end (or use **Quick pick** for Christmas, Halloween, St Patrick's Day and others); the range may cross New Year, e.g. Dec 27 to Jan 2. It uses the server's time zone. A poster only changes when it's rendered, so turn on a scheduled [Overlay Refresh](#overlay-refresh) for the library to put seasonal layers on and take them off. In the preview, **Pretend today is** lets you check a season any time of year.
- **A seasonal overlay**: make one overlay with a layer per season (Christmas, Halloween, ...), each with its own Today's date rule, plus any other rule such as being on a list.
- **Days since added** and **Date added** come from the date your last library scan recorded. Use "is at most 7" for a "NEW" badge.
- **Release date** and **Days since release** come from TMDb (movie release date, or a show's first air date), stored for 30 days. Days since release is below 0 before release.
- **Show status** is continuing, ended, canceled or upcoming, from TMDb. TV shows only.
- **Media server** is the server the poster is being sent to: pick a server by name, or any server of a type (any Plex, any Jellyfin, any Emby, any Silo). Use it to leave badges off on a server that draws its own (Silo shows quality badges on its cards): "Media server is none of Any Silo server" on the badge layers. When a poster goes to several servers in one send (Batch Edit, webhooks, the editor's send picker, Media Mirror), Simposter draws it once per different result, so Plex and Jellyfin share one render and Silo gets its own. Overlays without this rule are drawn once, as before. In the preview, **Sending to** picks the server to preview for.
- **Content rating** is the certification in a country, from TMDb (PG-13 or R in the US, 12A or 15 in GB, TV-MA for US shows). Set the country under the rule (US by default). Plex's spelling with a country prefix (`gb/12A`) matches too.
- **Network** is a TV show's network from TMDb (HBO, Netflix, AMC; a show can have several).
- **Streaming service** is a subscription service the title is on in a country, from TMDb's watch providers (rent/buy doesn't count). Use the service's name or TMDb's provider id (Netflix is 8); set the country under the rule.
- Content rating and network are stored for 30 days and streaming services for 7, so renders don't ask TMDb each time.
- **TMDb ID / TVDB ID** with "is any of" takes a list of IDs. This is how tools like UMTK and TSSK pick items.
- **Label** and **edition** come from Plex only. On Jellyfin/Emby, match the file name instead (most edition tags are in the file name).
- Audience and critic rating are always listed; the other rating fields only appear once an MDBList key is set in Settings → Sources; "On a list" appears once any list service is set up there.
- A rule that can't be checked (missing data) doesn't match, so the layer stays off.
- **TV shows and seasons**: a show or season has no file of its own, so resolution, codec and audio come from its best episode (highest resolution, then most audio channels). A show with one 4K episode counts as 4K, matching Kometa; each season uses its own episodes. These values are read during a TV scan (one extra request per show), so scan once after updating. On Plex, audio language isn't available this way. File-name rules on a show check the show's folder.

---

## Text with values

A **Text** layer can include values that are filled in per item. Use **+ Insert value…** in the Text box, or type them in curly braces:

| Group | Values |
|-------|--------|
| Item | `{title}`, `{year}`, `{edition}` (Plex only), `{studio}` |
| Video | `{resolution}`, `{video_codec}` |
| Audio | `{audio_codec}`, `{audio_channels}`, `{audio_language}` |
| Dates | `{countdown}` ([Countdowns](#countdowns)) |
| Maintainerr | `{leaving}`, `{leaving_date}`, `{leaving_day}`, `{leaving_days}` ([Maintainerr leaving dates](#maintainerr-leaving-dates)) |
| Seerr | `{requested_by}`, `{requested_by_all}`, `{requested_date}`, `{request_count}`, `{days_since_request}`, `{approved_by}`, `{seerr_status}`, `{requested_seasons}`, `{requested_season_count}` ([Seerr requesters](#seerr-requesters)) |
| Ratings | `{audience_rating}`, `{critic_rating}` (media server or MDBList); with MDBList also `{mdb_rating}`, `{mdb_imdb_rating}`, `{mdb_tomatoes_rating}`, `{mdb_tomatoesaudience_rating}`, `{mdb_metacritic_rating}`, `{mdb_metacriticuser_rating}`, `{mdb_tmdb_rating}`, `{mdb_trakt_rating}`, `{mdb_letterboxd_rating}`, `{mdb_myanimelist_rating}`, `{mdb_average_rating}` |

If a value is missing for an item (no rating yet, no MDBList key), the layer isn't drawn at all rather than showing an empty or literal `{…}` text.

Ratings can be formatted the way Kometa does by adding a character before the closing brace: `{critic_rating%}` is the rating × 10 as a whole number (7.6 → 76, so `{critic_rating%}%` shows "76%"), `{critic_rating#}` drops a trailing `.0` (9.0 → 9), and `{critic_rating/}` halves it (7.6 → 3.8, for 5-star scales).

### Countdowns

`{countdown}` is the number of days left until a date you pick on the layer itself. Once the text uses it, a **Countdown to** setting appears under the Text box: either a date every year (`Dec 25`) or a fixed date (`2026-12-25`).

- On the day it shows `0`.
- An every-year date starts again after it passes (the day after Dec 25 shows `364`).
- A fixed date that has passed has no value, so the layer isn't drawn.
- A layer using `{countdown}` without a date is never drawn; the layer shows a warning.

Example: a text layer `{countdown} days to Christmas`, Countdown to Dec 25, with "Show when: Today is between Dec 1 and Dec 25". The number on a poster only changes when the poster is made again, so give the library groups using it a daily [Overlay Refresh](#overlay-refresh). In the preview, **Pretend today is** shows the countdown for any day.

---

## Badge sets and hide rules

- **Badge sets** (left tab 2): put layers in a set and order them; only the first one whose rules match is drawn. For example, a set of "Ultra HD Dolby Vision", "Ultra HD HDR", "Ultra HD", "1080p" badges shows only the best match. Sets work across all the overlays a preset uses.
- **Hide rules**: a layer can hide other named layers when it's drawn (e.g. a combined "DV + Atmos" badge hides the separate DV and Atmos badges). These mostly come from Kometa imports (`suppress_overlays`); they're shown when a layer has them.

Rename a layer with the pencil icon or by double-clicking its name. Hide rules follow the rename.

---

## Starter overlays

**📐 Overlays → Starter overlays** lists ready-made overlays you can add with one click. The list comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets/tree/main/starter_overlays) repository, so new ones appear without updating Simposter (**Check for new** looks again right away):

- **MediaInfo - jmxd**: resolution, HDR/Dolby Vision, audio codec and edition badges (needs TRaSH-style file names).
- **Audience Rating - jmxd**: a green/yellow/red audience score badge, using your media server's audience rating (or MDBList, see [Ratings](#ratings)).
- **Maintainerr - Leaving Soon**: a red border and "Leaving &lt;day&gt;" text on titles a Maintainerr collection will remove (needs [Maintainerr](#maintainerr-leaving-dates)).

![Starter overlays](images/starter-overlays.png)

The first two were made by [jmxd](https://github.com/jmxd/Kometa); the Leaving Soon border image is by [netplexflix](https://github.com/netplexflix/Overlays). Adding one downloads its images (and any font it uses) from the creator's repository into **Your images**; none of their files are bundled with Simposter. After adding, tick it in a preset to use it, as with any overlay. **Replace** (on one you've already added) overwrites it with the version that ships with Simposter, including any updates since you added it; your own changes to it are lost, and presets using it stay linked.

## Importing Kometa overlays

**📐 Overlays → Import Kometa** turns Kometa overlay files into Simposter overlays (one overlay per file).

![Import Kometa](images/kometa-import.png)

> **Beta.** Kometa import and live Kometa files work, but Kometa files vary a lot and some may still import slightly differently than Kometa draws them. Please report anything that looks off.

1. Add the overlay `.yml` files, or **Paste YAML** to paste one in. You can also paste the `overlay_files` entries from your Kometa `config.yml`, such as `- default: ratings` with its `template_variables`: Simposter downloads Kometa's built-in file (`defaults/overlays/ratings.yml` from Kometa's GitHub, kept for a week) and expands it with your variables, all entries into one overlay. A `- file:` entry uses the uploaded file with that name. Copying the lines straight out of `config.yml` is fine, even when the first line lost its indent. Add the images and fonts they use alongside: loose files, a folder, or a zip.
2. Pick the library type the files are for: **Movies**, **TV Shows**, or **Movies and TV Shows** (one overlay for both kinds of library, like a Kometa file both libraries use; layers that only apply to one kind, or look different, get a movie/show rule so they only show there). Also add the images the files use, unless they're already in Your images from an earlier import: an image with the same file name is reused.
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

Kometa overlay files name font files, and Kometa's default is `Roboto-Medium.ttf`. Fonts you add with the import are used first. Otherwise Simposter downloads the font the first time it's needed: from its own font collection (24 open-source families such as Roboto, Oswald, Poppins, Bebas Neue and Playfair Display, in every weight), then from Kometa's, so imported text looks the same as in Kometa. A font it can't find anywhere falls back to a regular-weight system font. Your own fonts go in `config/fonts`.

### UMTK and TSSK

Overlay files from [UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa) (upcoming movies/shows, top 10) and TSSK (TV show status) import as described above. Their item lists change daily, so they work best as live Kometa files. TSSK's status overlays use the **Show status** field (from TMDb, so very rarely it can differ from TVDB). An empty TSSK file (nothing to show yet) imports as an overlay with no layers.

---

## Ratings

`audience_rating` and `critic_rating` (0–10) work without any extra service. Pick where they come from in **Settings → Sources → Audience rating comes from / Critic rating comes from**:

![Settings → Sources](images/settings-ratings.png)

- **Your media server** (the default): the first enabled server in Settings → Media Servers, in the order they're listed, that has a rating for the item. With only Plex or only Jellyfin, that's simply your server. If no server has an audience rating for the item, TMDb's user score is used.
- **Plex**: the audience and critic rating Plex shows for the item. Which site those come from (Rotten Tomatoes, IMDb, TMDb) is set per library in Plex (Edit library → Advanced → Ratings source). This is what Kometa's `audience_rating` uses.
- **Jellyfin / Emby**: the community rating (0–10) and critic rating (0–100, shown as 0–10).
- **TMDb**: TMDb's user score (0–10), using the TMDb key you already have. Audience rating only; TMDb has no critic score.
- **An MDBList source** (IMDb, Rotten Tomatoes, ...): needs an MDBList key (below). Without a key, the media server's rating is used instead, then TMDb.

**No media server** ([Poster API](POSTER_API.md) / server-less installs): the audience rating comes from TMDb, so rating overlays work with no extra key. A critic rating needs an MDBList source and key. Video, audio and edition badges need a media server (they come from the file details a library scan reads), so they never draw; studio and streaming badges come from TMDb and do.

Media server ratings are read during library scans, so scan the library once after updating. A rating found on one server applies to the same movie or show on your other servers (matched by TMDb ID). The render log says where each rating came from ("Audience rating 8.6 (from Plex)").

## MDBList ratings and lists

[MDBList](https://mdblist.com) provides ratings from many sources and user-made lists. Add a free API key in **Settings → Sources → MDBList** (get one at mdblist.com/preferences, API section; the free tier has a daily request limit). Then:

- **Audience rating comes from** / **Critic rating comes from**: besides Plex and Jellyfin/Emby ([Ratings](#ratings)), an MDBList source (IMDb, Rotten Tomatoes critics or audience, Trakt, Metacritic, Letterboxd, MyAnimeList, or the MDBList score). All are scaled to 0–10. (TMDb is its own source and doesn't need MDBList; `{mdb_tmdb_rating}` is still available as text.)

Simposter only contacts MDBList when an overlay actually uses a rating or list, and remembers the results; how often they are fetched again is set in [Scheduler](#scheduler). If MDBList is unreachable, the render still happens; layers that needed the missing value are left off.

For a list rule, choose **On a list** and paste the list's URL (`https://mdblist.com/lists/user/list-name`).

### Lists from WeTrakr, SIMKL and Floppy

"On a list" also works with these services. Set them up in **Settings → Sources**:

- **WeTrakr**: the **Client ID** of an app you create at wetrakr.com → Settings → API (not the client secret; the redirect URL isn't used). Public lists work with just the Client ID. To use your own private lists and your tracking lists (Watchlist, Watching, Watched, On hold, Dropped), click **Connect account**: Simposter shows a code to enter at wetrakr.com/activate.
- **SIMKL**: a client ID from an app registered at simkl.com/settings/developer as **TV, devices & command line**, then **Connect account** (approve the code on simkl.com). Every SIMKL list needs the connection. Plan to Watch, Watching, Completed, On Hold and Dropped work on a free account; custom lists need SIMKL PRO or VIP.
- **Floppy**: your server's address (e.g. `http://192.168.1.10:8000`) and an app token from Floppy's Settings → Integrations → App tokens, with the `lists:read` scope.

In the rule, the dropdown lists your own lists from every connected service, grouped by service. To use someone else's public list, choose **Paste a list link…** and paste its link. Lists are matched by TMDb ID and re-fetched as often as [Scheduler](#scheduler) says; until then the stored copy is used, so a render never waits on a list service. If a service can't be reached, layers that need its list stay off and the overlay log says why.

### Maintainerr leaving dates

[Maintainerr](https://github.com/Maintainerr/Maintainerr) removes items after they've been in one of its collections for a set number of days. Simposter can show that date on the poster. Add Maintainerr's address (e.g. `http://192.168.1.10:6246`) in **Settings → Sources → Maintainerr** and click **Test** (needs Maintainerr 3.20 or newer; the API key is optional, only for a proxy that asks for one). Turn off Maintainerr's own overlays for these items, or the two will keep replacing each other's posters.

Text values (Insert value → Maintainerr):

| Value | Example |
|-------|---------|
| `{leaving}` | `today`, `tomorrow`, a weekday within the next 6 days (`Wednesday`), else `Nov 12` |
| `{leaving_date}` | `Nov 12` |
| `{leaving_day}` | `Wednesday` |
| `{leaving_days}` | `6` |

Write the sentence yourself: `Leaving {leaving}`. Show when fields: **Removal date** (date rules), **Days until removal** (`is at most 7`, or `is set` = in any Maintainerr collection) and **Maintainerr collection** (its name).

Example: a red box layer with "Show when: Days until removal is set", and a text layer `Leaving {leaving}`. Items not in a Maintainerr collection get neither.

### Seerr requesters

[Seerr](https://github.com/seerr-team/seerr) (also Overseerr and Jellyseerr) knows who requested each movie or show. Simposter can put that name on the poster. Add Seerr's address (e.g. `http://192.168.1.10:5055`) and its API key (Seerr: **Settings → General → API Key**) in **Settings → Sources → Seerr** and click **Test**.

Text values (Insert value → Seerr):

| Value | Example |
|-------|---------|
| `{requested_by}` | `Mom`: the display name of whoever requested it first |
| `{requested_by_all}` | `Mom, Aunt Mary`: everyone who requested it |
| `{requested_date}` | `2026-11-02`: the date of the first request |
| `{request_count}` | `2`: how many people requested it |
| `{days_since_request}` | `3`: days since the first request |
| `{approved_by}` | `Admin`: who approved the request (missing while it's pending) |
| `{seerr_status}` | `Available`, `Partially available`, `Processing`, `Pending` or `Deleted` |
| `{requested_seasons}` | `S1–S3, S5`: shows, every season anyone requested |
| `{requested_season_count}` | `4`: how many seasons were requested |

Show when fields (group Seerr):

- **Requested by** matches anyone who requested the title, e.g. `Requested by is Mom` to give one person's requests their own colour.
- **Number of requesters**, **Days since requested** (e.g. `is at most 7` for a "New request" badge) and **Approved by**.
- **Seerr status**, e.g. `is Partially available` for a "Missing seasons" badge on shows.
- **Requested in 4K** (yes / no).
- **Number of requested seasons**, and **This season requested** (yes / no, season posters only).

**Series or season poster**: the **Poster** field (group Item) is *Series poster*, *Season poster* or *Movie poster*. Add `Poster is Season poster` to a layer to keep it off the series poster, or `Poster is Series poster` for the other way round. (A preset can also give its season posters different overlays altogether.)

On a **season poster**, the Seerr values use only the requests that asked for that season: `{requested_by}` is whoever requested that season, and `{seerr_status}` is that season's own status (e.g. *Processing* while it downloads, even when the show is *Partially available*). A season nobody requested has no Seerr values, so `Requested by` layers aren't drawn on it; use **This season requested is No** to mark those seasons. `{requested_seasons}` lists the whole show's requested seasons on every poster.

**Requester avatar**: an **Image** layer can show the requester's profile picture: set its **Source** to *Seerr: avatar of whoever requested it*. A Kometa-placed **Text** layer can put it next to the text the same way (*Image next to the text* → Source), e.g. a round avatar beside `Requested by {requested_by}`. **Round** cuts it to a circle; at scale 1 it's 150 px square. Avatars come from Seerr (local users) or from where Seerr links them (Plex, Gravatar) and are kept for a week. In the preview, example values show a placeholder with the initial; pick a real movie to see the real avatar.

- Declined requests are ignored; pending, approved and available ones count.
- Titles are matched by TMDb ID (and TVDB ID for shows), so every server in a library group gets the same name. A season poster uses the requests for that season (see above).
- Requests are fetched at most once an hour (Overlay Refresh fetches them first). A title requested after its poster was made gets the name the next time the poster is made, so give the library group an [Overlay Refresh](#overlay-refresh).

Example: a text layer `Requested by {requested_by}`. Titles nobody requested (added by hand) get no layer.

Every active Maintainerr collection counts, whatever its action, including ones that only unmonitor, change the quality profile or do nothing (a "do nothing" collection with no day count makes its items due today). To show only real removals, add a **Maintainerr collection** rule naming the collections that delete. An item in several collections uses the earliest date, as Maintainerr does. The Plex and Jellyfin copies of a title get the same date. A season in a season collection gets its own date; any other season gets its show's. Simposter fetches Maintainerr's collections at most once an hour while rendering, and always just before an Overlay Refresh run. Because `{leaving}` changes from day to day, give the library group a daily [Overlay Refresh](#overlay-refresh) (e.g. `5 0 * * *`); the page shows a hint when it doesn't run daily. Postponing an item in Maintainerr moves its date, and the next refresh updates the poster.

---

## Scheduler

Overlay Manager → **Scheduler** sets how often the outside data overlays use is fetched again. These are the only settings that cost API calls:

- **Re-check ratings every N days** (default 45, or your old MDBList setting if you'd changed it): a rating older than this is fetched again, 100 items per request, only for items whose overlay uses a rating.
- **Re-check lists every N hours** (default 24): a list older than this is downloaded again. That's one request per page of the list (100 to 1,000 items a page depending on the service), not one per item, and only for lists an overlay uses. It applies to MDBList, WeTrakr, SIMKL and Floppy lists.

A file name, quality or edition doesn't need this: a library scan or webhook picks up those changes. Labels come from your last library scan.

**Refresh ratings & lists now** fetches everything due right away instead of waiting.

The section also lists every library group's **Overlay Refresh** schedule (below), with **Run now** and a link to each. Example: lists every 3 hours, ratings every 7 days and an hourly Overlay Refresh means lists are downloaded every 3 hours and each rating once a week, and the hourly run uses the stored values, fetching whatever is due first, so it makes no other API calls.

## Overlay Refresh

A poster's overlay can change after it's been sent: a better rating, a new list membership, a 4K upgrade, an edited overlay. **Overlay Refresh** (each library's **Tools** page in the sidebar) finds posters whose overlay would now come out differently and re-renders them.

![Overlay Refresh](images/overlay-refresh.png)

- **Check for changes** lists the posters that would change, with the reason: what changed in the item's data, then the layers, e.g. "now on list Trending: added Trending frame" or "Audience rating 8.4 → 8.7: added High score". Only data that crossed one of the overlay's rules is named, so a rating moving from 8.4 to 8.5 without crossing a threshold isn't a change. It doesn't send anything.
- **Refresh changed posters** re-renders and sends those posters. **Re-send all** re-sends every tracked poster.
- **Posters and Title cards**: a TV library that draws overlays on its title cards has a **Title cards** part next to **Posters**, each with its own Check, Refresh and Re-send all, and the results are listed apart. **Refresh both now** does both, as a scheduled run does.
- **Schedule** runs it automatically (e.g. nightly). A scheduled run that changes nothing sends no notification.
- **Plex label**: posters refreshed on Plex get this label (default `Simposter-Overlay`), like Kometa's `Overlay` label.
- **Tracked posters** lists every poster Simposter is tracking, with the overlays each was sent with. Filter by an overlay to re-send just the posters that use it, or re-send one poster.
- **After editing an overlay**: when you save a changed overlay in the Overlay Manager, Simposter lists the tracked posters sent with it, per library, and offers to refresh them. Only posters whose overlay now looks different are re-sent. A title card overlay lists the shows whose title cards use it and the title card preset they get it from.

How it works and its limits:

- Only posters sent by Simposter since this feature existed are tracked. A poster is re-rendered from the artwork it was originally rendered from, not from what's on the server now.
- A poster keeps the overlays it was sent with. Turning an overlay on or off in a preset reaches already-sent posters the next time they're sent (use Re-send in Tracked posters).
- New data (resolution, file name, date added, media server ratings) arrives with library scans; MDBList ratings and lists arrive from MDBList.
- Runs are logged and send a summary notification (toggle "Overlay Refresh" in Settings → Notifications). A poster sent to several servers is listed once, with the servers.
- A TV library that draws overlays on its title cards has them checked in the same scheduled run, after the posters (see [Overlays on title cards](#overlays-on-title-cards)).

---

## Posters from another app

Some people let another app (Aura, or any tool that uploads posters) choose the poster for some titles, but still want Simposter's overlays on them. That's part of each title's **poster plan** (the full story is [Poster plans](USER_GUIDE.md#poster-plans) in the User Guide), set per library group: the same title in two groups can have two plans, and every server in a group shares it. Two plans keep the server's poster:

| Poster plan | What Simposter does |
|---|---|
| **Simposter design** | The default. Simposter renders the whole poster (art, logo, text, effects, overlays) and sends it. |
| **Server poster + overlays** | Simposter never replaces the poster. It draws only a preset's overlays on the poster the other app chose and sends that. No logo, text, matte, fade, vignette, grain or border. Which preset: see below. |
| **Keep server poster** | Simposter doesn't touch the poster on its own: webhooks, auto-generate, retries, Overlay Refresh, Batch Edit (unless you tick **Include titles kept as the server's poster or from MediUX**) and Media Mirror (posters) all skip it. A poster you send from the editor still replaces it. |

Older versions called these Full, Overlay only and Leave alone.

Set a plan in **Batch Edit** (select titles, then **Set poster plan...**) or per title in the editor's **Poster plan** card. Movies and TV Shows show an icon on titles that aren't Simposter design, and have a **Mode** filter. A title with no TMDb or TVDB id can't have a plan (it is always Simposter design). Series and season posters follow the show's plan.

**Rules**: in each library group's **Rules** (Settings → Libraries → **Edit**), add **poster plan rules** that set the plan from a Plex label or a Radarr/Sonarr tag (e.g. label `Aura` means Server poster + overlays, label `Custom` means Keep server poster). When several rules match, they stack piece by piece: for the poster, Keep server poster beats Server poster + overlays and MediUX, and those beat Simposter design; a tie goes to the higher rule. A plan set by hand always beats a rule; **Use library rules** in the Poster plan card removes it. Jellyfin/Emby tags are planned. The old per-library "webhook ignore labels" became Keep server poster rules on upgrade.

**Radarr/Sonarr tags**: Jellyfin and Emby have no labels, so for those libraries use a tag in Radarr or Sonarr (Aura can add one). Connect Radarr/Sonarr in **Settings → Media Servers**, tick the library under **Libraries** on its Radarr or Sonarr card there (the library's page shows which one it uses), then add a rule with the source set to Radarr tag or Sonarr tag. The plan applies to every server in the group. For rules, Simposter only reads tags (it writes to Radarr or Sonarr only when you use **Add webhook** or **Tag the titles Simposter manages**).

- Tags are read after each library scan, when you save a group's rules, and when a webhook or a newly scanned title needs its plan (at most once a minute there).
- Movies are matched by TMDb id, shows by TVDB id (or TMDb id).
- If Radarr or Sonarr can't be reached, the plans its tags set earlier stay as they are until it can be read again. The log has a warning.

**When a rule stops matching**: a title that kept the server's poster because of a label or tag, and loses it, goes back to Simposter design. Its card shows an amber warning icon and the editor shows the reason, because Simposter may now replace its poster with a full one. The **Mode** filter has **Lost its rule** to list them. The warning goes away when the label or tag comes back, you set a plan by hand, you click Dismiss in the editor, or Simposter sends a full poster for the title.

**The clean copy**: to draw overlays without stacking them, Simposter keeps the other app's poster, without overlays, in `config/cache/clean_base/` (one per server and title, at full size). Every Server poster + overlays render starts from that copy, so a refresh never draws overlays on a poster that already has them. The clean copy is taken from the server's poster when Simposter sees it is not one Simposter itself sent (a poster Simposter sent is never used as the clean copy). If the title's current poster is Simposter's own and no clean copy exists, Simposter uses the art that poster was originally rendered from; with neither, the title waits for the other app's poster. Each server in a group gets its own clean copy, since the other app may only have changed one of them. Cleanup has a "Clean base posters" category for copies of titles that left the library.

**Which preset's overlays**: from the editor or Batch Edit, the preset you pick there. When Simposter draws them on its own (the other app changed the poster, Overlay Refresh), it uses the preset last drawn on that title, else the preset it was last sent with, else the library's overlay preset (**Overlays from** in the group's Library default, Settings → Libraries), else the library's design preset. The editor's Poster plan card names the preset for that title. With none of these, no overlays are drawn until you send the title once or set a design preset.

**When the other app changes a poster**: a library scan notices the change (the poster no longer matches what Simposter sent), stores it as the new clean copy and sends the overlays again. For a title Simposter never sent, the first change the scan sees is taken as the other app's poster (assumed clean) and gets the overlays, using the library's preset as above. Season posters aren't checked by scans yet. The change is not listed under Changed Outside Simposter for a Server poster + overlays title.

Overlay Refresh keeps Server poster + overlays posters up to date from the clean copy. If a preset has no overlays, the title is left as it is.

---

## Overlays on title cards

A TV library can keep the title cards the media server already has (each episode's own image) and draw overlays on them, the way Maintainerr puts its leaving badge on episode images. It works like poster overlays: you make **title card overlays**, put them in a **title card preset**, and give shows that preset for their title cards, next to their poster preset.

1. In **📐 Overlays**, open **Title card overlays** and click **New title card overlay**. It previews at 16:9 (the 2000x1125 card).
2. In **Presets**, open a title card preset (or make one) and add the overlays on its **Overlays** tab. Only title card overlays are offered there, and only poster overlays in poster presets. The top of the list is drawn on top.
3. In **Settings → Libraries**, edit the TV group, and in **Artwork** set **Title cards** to **From: Keep the server's** and **Overlays** to that preset. Or give it to some shows only with a label or tag rule: **Title cards: Keep the server's, with overlays** and the preset.

Title cards Simposter designs with the preset get the same overlays. In the **title card designer** they're on the **Extras** tab (**Overlays**), and the preview draws them on the episode you pick, with that episode's values. Each card made with the preset is drawn for its own episode, and Overlay Refresh keeps it current (below).

- **Values**: an episode's card is checked like a poster of its season: the show's ids, ratings and media info, its Maintainerr leaving date and its Seerr request. For Maintainerr, the episode's own collections come first (an **episode** collection such as "Episodes Leaving Plex"), then its season's and its show's. Text layers can also use `{episode_code}` (S01E05), `{episode_title}`, `{episode}` and `{season_number}` (Insert value → Episode). The **Poster** rule is **Title card** for a title card, so a layer with "Poster is Series poster" isn't drawn on cards, and "Poster is Title card" keeps a layer to cards only. A card where no layer applies is left as the server has it.
- **Designing for a card**: a title card overlay previews at 16:9 (the 2000x1125 card) on a TV show you pick (only TV libraries are listed) and the **Episode** you pick: that episode's own title card as the server has it, with its code, title and values (its Maintainerr collections included). The show's backdrop stands in when the episodes can't be listed. **Enlarge** in the preview's corner shows it bigger. The Poster rule is Title card. Layers are placed as on the card that gets sent: Kometa-style layers keep to their edges and scale with the card's height, Simposter's own layers sit at the same fractions of the card with the same font sizes.
- **When**: every [Overlay Refresh](#overlay-refresh) run of the library group goes through the title cards after the posters, and only uploads the cards whose overlay changed. Saving a title card overlay, or a title card preset's overlays, offers to refresh the shows that use it. New episodes get theirs a couple of minutes after Sonarr or Tautulli reports them (and once more 15 minutes later, in case the server fetches the episode's image after the file). Give the library group a scheduled Overlay Refresh, daily for `{leaving}`.
- **The clean copy**: as with [Overlay only posters](#posters-from-another-app), the server's own image is kept in `config/cache/title_card_base/` and the overlays are always drawn on that copy, never on a card that already has them. A run only downloads an episode's image when the server says it changed. When it's a new image (the server fetched one, or another app changed it), it becomes the new clean copy and gets the overlays again; when it's the same card re-encoded, nothing happens.
- **Designed cards**: a card Simposter designs with a title card preset keeps the card as designed as its clean copy. When what the preset's overlays show changes (the episode joins or leaves a Maintainerr collection, or the preset's overlays change), Overlay Refresh draws them again on that copy, and when none applies the card goes back to the design. Turning a library's overlays off doesn't touch designed cards.
- **MediUX title cards**: a show whose title cards come from MediUX can have a title card preset's overlays drawn on the creator's cards. This is separate from the poster's overlays, so you can have MediUX posters with Simposter overlays, MediUX title cards with Simposter overlays, or both. Pick the preset in one of three places; the first one set wins:
  1. **The title window**: when you import a MediUX set, **Card overlays** next to **Title cards** (beside **Poster overlays** for the poster). It starts on the show's own choice; picking something else is kept for that show.
  2. **A rule**: a label or tag rule with **MediUX** or **MediUX + overlays** has **Title card overlays** (the library's, or from a title card preset). A **MediUX + overlays** rule also has **Poster overlays**, its own poster overlay preset instead of the library's.
  3. **The library**: **Artwork**, **Title cards: From MediUX**, **Overlays**. Used while the library's posters come from MediUX, or for Simposter design shows when the library's title cards are **From MediUX** (with any poster choice).

  The creator's card is kept as the clean copy and stays followed. Overlay Refresh redraws its overlays when what they show changes, draws them on cards sent before you picked a preset, and puts the creator's card back when you turn them off. New cards from the set get them as they arrive. Leave alone shows keep these cards current too.
- **Left alone**: title cards from a MediUX set without card overlays, the server's own cards in a Leave alone or MediUX show, and a card changed outside Simposter. A show whose artwork plan can't be read is left as it is and listed as failed.
- **Refresh button**: in a show's **Title cards** (title window), each card has a refresh button in its corner. A card followed from a MediUX set: MediUX is checked now and the creator's newest card is brought in, with your card overlays. A card made with a title card preset: made again with the episode's newest picture and name. The server's own card: read again from your server, and its overlays checked and drawn when the library draws them; Simposter can't bring in a newer image for a card it didn't send.
- **Turning it off**: set Overlays back to None (or a rule's Title cards to Don't send or Send them). The next Overlay Refresh run puts each episode's own image back.
- The run's results list each card as "Show S01E05", and the Overlay Refresh page counts the title cards that have overlays. **Re-send all** draws every card again, and **Refresh these** after a check includes the title cards it found. Re-sending or removing selected posters leaves the title cards alone.

---

## Overlays on thumb art

Thumb art (the 16:9 image Jellyfin and Emby show for a movie or show) can carry overlays too, made the same way:

1. In **📐 Overlays**, open **Thumb art overlays** and click **New thumb art overlay**. It previews at 16:9 (2000x1125) on the backdrop of the title you pick.
2. In **Presets**, open a thumb art preset (or make one) and add the overlays on its **Overlays** tab, or in the **thumb art designer** on the **Extras** tab. Only thumb art overlays are offered there. The top of the list is drawn on top.

They're drawn on all thumb art Simposter makes with the preset (the designer, a title's Thumb art window, Batch Edit and auto-send), on top of the design, with the title's own values for each server copy, as a poster's overlays are. In Batch Edit and the designer, a poster preset fitted to 16:9 draws no overlays, since its overlays are made for posters.

### Overlays on the server's own thumb art

A library can also keep the thumb art Jellyfin or Emby already has and draw a thumb art preset's overlays on it. In the library's **Artwork** box, set **Thumb art → From** to **Keep the server's** and pick **Overlays from** a thumb art preset. A label or tag rule can do the same for its titles: under **Other pieces**, set **Thumb art** to **Keep the server's, with overlays** and pick the preset.

**Overlay Refresh** looks after them. The library's Overlay Refresh page has a **Thumb art** part next to Posters (and Title cards), with its own Check, Refresh and Re-send buttons, and a scheduled refresh runs it after the posters. Simposter keeps a clean copy of each title's thumb art and always draws on that copy, so overlays never stack. If the server gets a new thumb art image, the next refresh takes it as the new clean copy. New titles get their overlays on the next refresh. Turning the setting off puts the server's own images back on the next refresh.

Thumb art that Simposter made and sent itself is left alone: its overlays come from the preset it was made with. Titles a rule or a hand choice set to be left alone are skipped. This works on Jellyfin and Emby only (Silo uses the backdrop as its thumb art).

Saving a thumb art preset or a thumb art overlay offers to refresh the titles that use it.

Thumb art made with a preset that has overlays is drawn again only when you send it again.

---

## Live Kometa files

Some tools rewrite their Kometa overlay files every day (UMTK and TSSK update their item lists). **📐 Overlays → Advanced → Live Kometa files** (beta) keeps an overlay in step with such a file:

- **File path on the Simposter server**: the `.yml` file. **Browse…** lists the folders on the Simposter server so you can pick it. In Docker, mount the folder with the file into the Simposter container (for example `- /mnt/user/appdata/kometa/config:/kometa/config:ro`) and use the path inside the container.
- **Or a link**: a file someone shares, such as a GitHub file (`https://github.com/…/overlays.yml`; the page link is turned into the raw file) or Kometa's `git: Path/To/File` shorthand (Kometa's Community-Configs repo, as in a Kometa config). `repo:` needs your Kometa `custom_repo`, so paste the full link instead. Each check asks GitHub whether the file changed, so an unchanged file isn't downloaded again. Images the file names by path are looked for relative to the link.
- **Ask before applying changes**: a change is shown as **Changes waiting** and only imported when you press **Apply changes**. Recommended for a link someone else edits, since their changes would otherwise reach your posters at the next check.
- **Overlay name** (optional), **Library type** (Movies / TV shows / Movies and TV shows), and **Check the file** (every hour to once a day).
- **When it changes, re-render posters whose overlay now looks different**: runs Overlay Refresh for every library of that type after the file changes.

Each entry shows when it was last checked and last changed, with **Check now**, **Open overlay**, **Edit**, **Pause/Resume** and **Remove** (removing keeps the overlay it made). Images and fonts the file uses are looked for next to the file and in the folders above it, as Kometa's own paths are relative to its config folder.

Rules you add to the whole overlay ("Show overlay when") are kept when the file is re-imported. Edits to individual layers are replaced by the file's content on the next change.

---

## Sharing overlays

To give an overlay to another Simposter user, use the **share** button on it in Overlays (or tick several and use **Share selected**). You get:

- a **.yml** file when nothing else is needed. It's plain text, so it can also be opened in a text editor or pasted into a post;
- a **.zip** when the overlay uses images you uploaded or fonts Simposter can't download by itself: `overlay.yml`, the images and the fonts.

Linked images (image links, simposter-assets badges) stay links. The other install uses **Import overlay** (next to Import Kometa) and picks the file or pastes the YAML. Nothing of theirs is overwritten: an overlay they already have with the same layers is reused, and a different overlay with the same id is saved as a copy named "(imported)", unless they tick **Replace my copy**, which updates it in place (presets using it pick up the new version). Fonts with a name they already have are kept. The imported overlay still has to be ticked in a preset (poster editor → Extras → Overlays) to be drawn.

To give someone a preset with its overlays, use the **share** button on the preset in Presets (or **Share selected** for several). Tick **Include overlays** and download:

- a **.zip** when the overlays use images or fonts Simposter can't download by itself: `presets.json`, the images, and the fonts from your `config/fonts`;
- a **.json** when nothing else is needed.

The other install imports it with Presets → Import / Export → **Open file**. Overlays already there with identical layers are reused; a different overlay with the same id is imported under a new id, so nothing of theirs is overwritten. Fonts with a name they already have are kept as they are. Without "Include overlays", the shared preset has its overlays turned off.

---

## Reading the overlay log

Each poster rendered with overlays writes one block to the log (the **Logs** page), for example:

```
[OVERLAY] Dune (2021): overlays 'Media Info' (81 layers); drew 3 of 81 layers
[OVERLAY]   Data: 4K, HEVC, TRUEHD, 8ch, TMDb ID 438631, file Dune (2021) {edition-IMAX} ... .mkv, ratings: none found
[OVERLAY]   Drew: Ultra-HD; IMAX; DV-HDR-TrueHD-Atmos
[OVERLAY]   Skipped 1080P: Resolution is 4k; needs: is 1080p
[OVERLAY]   Skipped Dolby Vision: hidden by DV-HDR-TrueHD-Atmos
```

- **Data** shows what the rules were checked against, and why something is missing (no MDBList key, no TMDb ID, no date added yet, "scan the library").
- **Skipped** lines give the first rule that didn't match with the item's actual value, another layer winning its badge set, or a hide rule. Up to 8 are listed; set the log level to DEBUG to see the rest.

If a layer you expect isn't drawn, this is the first place to look.

---

## Limits

- **Labels and editions** come from Plex only. On Jellyfin/Emby, use file-name rules (edition tags are usually in the file name).
- **HDR and Dolby Vision** are read from the file name, as in Kometa's default overlays.
- **Square Art and Thumb Art** use the preset's overlays too, but layers are placed for a 2:3 poster, so check how they sit on the square or wide image. Overlay Refresh tracks posters, title cards when the library draws overlays on them, and the server's own thumb art when the library draws overlays on it; not square art or thumb art Simposter made. Collection (Kometa) presets don't support overlays.
- **Title card overlays** use the show's media info (best episode), not each episode's own file. They're their own kind of overlay, placed for the 16:9 card, so a layer made for a 2:3 poster needs its own title card overlay.
- **Kometa builders** other than TMDb/TVDB ID lists and MDBList lists (Trakt, Plex searches, IMDb lists…) aren't supported; those layers import hidden.
- **Overlay Refresh** only tracks posters sent since it existed, and re-renders from the artwork they were rendered from.
- **Preview**: the Overlay Manager preview draws a variable font at its default weight; the real render uses the weight you picked.
