# Building overlays

Open **📐 Overlays** and create an overlay. The editor has a preview on the right and three tabs on the left:

![The overlay editor](../images/overlay-editor.png)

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

For the badge layers, each value gets its own setting: **None** (draw nothing), **Text**, **Image** (one of your images), **URL** (an image link), or **TMDb logo** (TMDb's logo for the studio, network or streaming service; v2.1.7, before that a logo from the Simposter assets repo).

### Each layer's tabs

- **Look**: the layer's own settings (image, text, font, colours), plus an optional **background box** and **outline** (text).
- **Position**: a 3×3 **Pin to** grid and distances from that edge in pixels of the finished image (a 2000×3000 poster, or a 1920×1080 title card or thumb art), and the layer's **Stack** (below).
- **Show when**: the layer's own rules (see below).

A ⚠ on a layer's header means something is incomplete, for example an image layer with no image, empty text, or a rule with no value. Hover it for the reason.

### Stacks

A stack lines its layers up one after another from a corner, so a layer that isn't shown leaves no gap: the next one moves up. The Premiere and finale flags starter uses one: NEW EPISODE sits in the top left, and a premiere or finale flag goes right under it, or in its place when the episode isn't new.

1. On a layer's **Position** tab, pick **Start a new stack…** under **Stack**. The stack starts where the layer is.
2. On each other layer that should join, pick the same stack.
3. Set where it **Starts at** (the 3×3 grid), which way it **Then goes** (down, up, right or left), the distances from the edges and the **Space between** layers. The little picture shows how it lines up. **Show at most** keeps only the first few that are shown.
4. The order is the layer list's order: the layer highest in the list comes first. Move a layer up or down in the list, or use ↑ and ↓ in the stack's **Order**, which does the same.

Each layer takes the room it needs (a long flag pushes the next one further), and **skipped here** marks a layer that the preview's item doesn't show. Distances are in pixels of the overlay's own image: 2000×3000 for a poster, 1920×1080 for a title card or thumb art. A stack's settings are shared, so a change shows on every layer in it. **Take this layer out** gives a layer back its own position.

Queues imported from Kometa files keep Kometa's fixed spots (each layer takes the next spot, and layers past the last spot aren't drawn). **Line them up automatically** turns one into a stack.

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

**Your images** (on the Overlays page, under Your overlays; it stays open or closed the way you left it) holds uploaded overlay images, plus images from imported Kometa files and starter overlays.

- Each image says which overlays use it (**In 2 overlays**, or **Not used**); deleting one that's in use lists those overlays first.
- **Upload images** takes several files at once, or drag files onto the box.

## Show when: rules

Every layer, and every overlay as a whole, can have rules. All of a layer's rules have to match for it to be drawn. Pick a **field**, an **operator** and a **value**:

| Group | Fields |
|-------|--------|
| **Video** | Resolution (4K / 1080p / 720p / SD), video codec |
| **Audio** | Audio codec, audio channels, audio language |
| **File** | File path / name (pattern match on the file name, e.g. TRaSH naming, CAM/TS, `{edition-…}` tags), edition (Plex only) |
| **Ratings** | Audience rating (0–10) and critic rating (0–10), from your media server or MDBList ([Ratings](ratings-and-lists.md#ratings)). MDBList score, IMDb, Rotten Tomatoes (critics and audience), Metacritic, TMDb, Trakt, Letterboxd need an [MDBList key](ratings-and-lists.md#mdblist-ratings-and-lists). |
| **Lists** | On a list from MDBList, WeTrakr, SIMKL or Floppy (see [Lists from other services](ratings-and-lists.md#lists-from-wetrakr-simkl-and-floppy)) |
| **Dates** | Today's date, date added, days since added, release date, days since release |
| **Item** | Label (Plex only), movie or show, media server, year, show status (TV), TMDb ID, TVDB ID, title, studio, streaming platform, content rating, network (TV), streaming service |

Operators depend on the field:

- **Text and choice fields**: is, is not, is any of, is none of, contains, matches pattern, is set, is empty.
- **Numbers**: is at least, is above, is at most, is below, is exactly, is known, is unknown.
- **Lists**: is on, is on any of, is not on.
- **Dates**: is between, is not between, is after, is before, is on or after, is on or before. Today's date only has "is between" / "is not between".

Notes on some fields:

- **Today's date** is for seasonal overlays.
    - **Every year** picks a month and day for each end (or use **Quick pick** for Christmas, Halloween, St Patrick's Day and others). The range may cross New Year, e.g. Dec 27 to Jan 2.
    - It uses the server's time zone.
    - A poster only changes when it's rendered, so turn on a scheduled [Overlay Refresh](refresh.md) for the library to put seasonal layers on and take them off.
    - In the preview, **Pretend today is** lets you check a season any time of year.
- **A seasonal overlay**: make one overlay with a layer per season (Christmas, Halloween, ...), each with its own Today's date rule, plus any other rule such as being on a list.
- **Days since added** and **Date added** come from the date your last library scan recorded. Use "is at most 7" for a "NEW" badge.
- **Release date** and **Days since release** come from TMDb (movie release date, or a show's first air date), stored for 30 days. Days since release is below 0 before release.
- **Show status** is continuing, ended, canceled or upcoming, from TMDb. TV shows only.
- **Media server** is the server the poster is being sent to: a server by name, or any server of a type (any Plex, any Jellyfin, any Emby, any Silo).
    - **Use it** to leave badges off on a server that draws its own (Silo shows quality badges on its cards): "Media server is none of Any Silo server" on the badge layers.
    - **Sending to several servers** in one send (Batch Edit, webhooks, the editor's send picker, Media Mirror): Simposter draws once per different result, so Plex and Jellyfin share one render and Silo gets its own. Overlays without this rule are drawn once, as before.
    - In the preview, **Sending to** picks the server to preview for.
- **Content rating** is the certification in a country, from TMDb (PG-13 or R in the US, 12A or 15 in GB, TV-MA for US shows). Set the country under the rule (US by default). Plex's spelling with a country prefix (`gb/12A`) matches too.
- **Network** is a TV show's network from TMDb (HBO, Netflix, AMC; a show can have several).
- **Streaming service** is a subscription service the title is on in a country, from TMDb's watch providers (rent/buy doesn't count). Use the service's name or TMDb's provider id (Netflix is 8); set the country under the rule.
- Content rating and network are stored for 30 days and streaming services for 7, so renders don't ask TMDb each time.
- **TMDb ID / TVDB ID** with "is any of" takes a list of IDs. This is how tools like UMTK and TSSK pick items.
- **Label** and **edition** come from Plex only. On Jellyfin/Emby, match the file name instead (most edition tags are in the file name).
- Audience and critic rating are always listed; the other rating fields only appear once an MDBList key is set in Settings → Sources; "On a list" appears once any list service is set up there.
- A rule that can't be checked (missing data) doesn't match, so the layer stays off.
- **TV shows and seasons** have no file of their own, so resolution, codec and audio come from the best episode (highest resolution, then most audio channels).
    - A show with one 4K episode counts as 4K, matching Kometa; each season uses its own episodes.
    - These values are read during a TV scan (one extra request per show), so scan once after updating.
    - On Plex, audio language isn't available this way.
    - File-name rules on a show check the show's folder.

## HDR, Atmos and the next episode

- **HDR** (Dolby Vision, HDR10+, HDR10, HLG or SDR) and **Dolby Atmos** come from your media server (Plex, Jellyfin, Emby), else from a TRaSH-style file name (`[DV HDR10]`, `[TrueHD Atmos 7.1]`). Movies and title cards; a show poster has no file of its own.
- **Days to the next episode** and `{next_air}` (today, tomorrow, a weekday within a week, else a date like Jan 12) come from TMDb's next announced episode, for shows.

## Episode values

Title cards have values of their own episode, for rules and text:

- **Episode rating**: your media server's IMDb or TMDb score for the episode, else TMDb's (with 3 votes or more). `{episode_rating_source}` says which.
- **Air date** and **days since the episode aired**, from TMDb. Below 0 before it airs.
- **Premiere or finale**: Series premiere, Season premiere, Mid-season finale, Season finale or Series finale, from TMDb. The first episode of a season is its premiere (the series premiere in the show's first season). A finale is what TMDb marks as one, or a season's last episode once a later season exists or the show has ended; while a season is still airing, its last listed episode isn't called a finale yet. Specials get no flag.

TMDb's season is read once a day. Runtime, resolution, audio and subtitles also work on title cards.

## Text with values

A **Text** layer can include values that are filled in per item. Use **+ Insert value…** in the Text box, or type them in curly braces:

| Group | Values |
|-------|--------|
| Item | `{title}`, `{year}`, `{edition}` (Plex only), `{studio}`, `{next_air}` (Friday, Jan 12), `{next_air_date}`, `{days_to_next_air}` |
| Video | `{resolution}`, `{video_codec}`, `{hdr_text}` (Dolby Vision, HDR10+, HDR10, HLG) |
| Audio | `{audio_codec}`, `{audio_channels}`, `{audio_language}`, `{audio_language_text}` (EN) |
| Episode (title cards) | `{episode_code}`, `{episode_title}`, `{episode}`, `{episode_rating}`, `{episode_rating_source}`, `{air_date}`, `{days_since_air}`, `{episode_flag}` ([Episode values](#episode-values)) |
| Dates | `{countdown}` ([Countdowns](#countdowns)) |
| Maintainerr | `{leaving}`, `{leaving_date}`, `{leaving_day}`, `{leaving_days}` ([Maintainerr leaving dates](ratings-and-lists.md#maintainerr-leaving-dates)) |
| Seerr | `{requested_by}`, `{requested_by_all}`, `{requested_date}`, `{request_count}`, `{days_since_request}`, `{approved_by}`, `{seerr_status}`, `{requested_seasons}`, `{requested_season_count}` ([Seerr requesters](ratings-and-lists.md#seerr-requesters)) |
| Ratings | `{audience_rating}`, `{critic_rating}` (media server or MDBList); with MDBList also `{mdb_rating}`, `{mdb_imdb_rating}`, `{mdb_tomatoes_rating}`, `{mdb_tomatoesaudience_rating}`, `{mdb_metacritic_rating}`, `{mdb_metacriticuser_rating}`, `{mdb_tmdb_rating}`, `{mdb_trakt_rating}`, `{mdb_letterboxd_rating}`, `{mdb_myanimelist_rating}`, `{mdb_average_rating}` |

If a value is missing for an item (no rating yet, no MDBList key), the layer isn't drawn at all rather than showing an empty or literal `{…}` text.

Ratings can be formatted the way Kometa does by adding a character before the closing brace: `{critic_rating%}` is the rating × 10 as a whole number (7.6 → 76, so `{critic_rating%}%` shows "76%"), `{critic_rating#}` drops a trailing `.0` (9.0 → 9), and `{critic_rating/}` halves it (7.6 → 3.8, for 5-star scales).

### Countdowns

`{countdown}` is the number of days left until a date you pick on the layer itself. Once the text uses it, a **Countdown to** setting appears under the Text box: either a date every year (`Dec 25`) or a fixed date (`2026-12-25`).

- On the day it shows `0`.
- An every-year date starts again after it passes (the day after Dec 25 shows `364`).
- A fixed date that has passed has no value, so the layer isn't drawn.
- A layer using `{countdown}` without a date is never drawn; the layer shows a warning.

Example: a text layer `{countdown} days to Christmas`, Countdown to Dec 25, with "Show when: Today is between Dec 1 and Dec 25". The number on a poster only changes when the poster is made again, so give the library groups using it a daily [Overlay Refresh](refresh.md). In the preview, **Pretend today is** shows the countdown for any day.

## Network and streaming logos

An **Image** layer placed Kometa-style (or the image next to a Text layer) can show the title's own logo instead of a picked image. Set **Source** to:

- **TV network (logo)**: the network a show airs on (TMDb's first network). Movies have none.
- **Where it streams (logo)**: TMDb's first subscription service for the title in the **Streaming country** (US to start).
- **Where it streams and its network (logos side by side)**: both, streaming on the left. When they're the same (a Netflix original on Netflix) the logo shows once; a movie shows only where it streams.

The logos are TMDb's own (v2.1.6; before, they came from simposter-assets' `logos` folder): the network's logo and the streaming service's logo as TMDb lists them for the title. In the editor's preview with example values they're looked up by name. **Logo width** and **Logo height** (Kometa px) are the box each logo is fitted into, after trimming its empty edges; **Gap between logos** spaces the pair. **Soft shadow** helps on a light poster. A title with no logo gets no layer. With **Box color** set to `auto`, a dark logo (HBO, Paramount+) gets a light box and the rest a dark one. The **Streaming & network logos** starter overlay is a ready-made bottom-center pair.

## Badge sets and hide rules

- **Badge sets** (left tab 2): put layers in a set and order them; only the first one whose rules match is drawn. For example, a set of "Ultra HD Dolby Vision", "Ultra HD HDR", "Ultra HD", "1080p" badges shows only the best match. Sets work across all the overlays a preset uses.
- **Hide rules**: a layer can hide other named layers when it's drawn (e.g. a combined "DV + Atmos" badge hides the separate DV and Atmos badges). These mostly come from Kometa imports (`suppress_overlays`); they're shown when a layer has them.

Rename a layer with the pencil icon or by double-clicking its name. Hide rules follow the rename.
