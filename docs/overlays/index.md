# Overlays

Overlays are badges, images and text drawn on top of a poster: a 4K or Dolby Vision badge, the audience rating, a "NEW SEASON" ribbon, a frame. Simposter draws them into the poster it renders, so whatever server receives the poster (Plex, Jellyfin, Emby, Silo) shows them.

This section covers [building overlays](#building-overlays) and their rules, [ratings and lists](ratings-and-lists.md), [importing Kometa overlay files](kometa.md), [overlays on title cards, thumb art and other apps' posters](other-artwork.md), and [keeping posters up to date](other-artwork.md#overlay-refresh) when their overlay would change.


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
- Share a design together with its overlays and images as a single file.

**Stay current**
- Overlay Refresh finds posters whose overlay would now look different (a new rating, a list, an upgrade, an edited overlay) and re-sends them, on a schedule or right after you edit an overlay, and says what changed.

Works with Plex, Jellyfin, Emby and Silo. Labels and editions come from Plex only; see [Limits](#limits).

## How overlays fit in

![Overlays page](../images/overlays.png)

- An **overlay** is a named set of **layers**. You build overlays in **📐 Overlays** (sidebar).
- An overlay does nothing until it's turned on in a **design** (Designs page) or in the poster editor (**Extras → Overlays**). A design can use several overlays.
- Each overlay sits **above** the logo and text by default; tick **Place below logo & text** next to it in the editor's Extras → Overlays to draw it underneath.
- Overlays apply wherever that design renders: the manual editor, Batch Edit, webhooks, auto-generate and the retry queue.
- Poster designs support overlays. Collection (Kometa) designs don't.

Simposter renders the poster from the original artwork with the overlay baked in. It doesn't stack badges on top of whatever poster is currently on your server, so a poster never collects two copies of the same badge.

## The Overlays page

The **Overlays** page (under **Workspace** in the sidebar) starts with a short "How overlays work" guide.

- **Ready-made overlays**: ready-made overlays (resolution/audio badges, audience rating, Maintainerr "leaving soon", critic stamps, a spec strip, award banners and more). One click adds them with their images.
- **Import**: a Simposter overlay file, or your Kometa overlay files (beta).
- **New overlay**: build your own.
- **Your images**: images for badges and image layers. Each one says which overlays use it. **Upload images** takes several at once, or drag files onto the box.

The overlay editor has the list of layers on the left and a live preview on the right. Preview it with example values, or on a real movie or show from your library.

![Overlay editor](../images/overlay-editor.png)

An overlay does nothing until it's added to a design: tick it in the poster editor (Extras → Overlays) or in Designs, then save the design. Overlays has two lists: **Poster overlays** go in poster designs, and **Title card overlays** go in title card designs, which can draw them on the server's own title cards ([Overlays on title cards](other-artwork.md#overlays-on-title-cards)).

## Check a title's overlays {#check-a-title}

Open a title and look at **What your overlays see** on the **Poster** tab. It lists each overlay with the layers it draws on this title. Open an overlay to see why its other layers aren't drawn, for example "Audience rating is 6.4; needs: is at least 8".

Below that are the values your rules get: resolution, HDR, codecs, edition, ratings, runtime, labels, lists and so on. A dot marks the ones your overlays use. With several servers, pick one at the top, as their files can differ. If the next overlay check would redraw the poster, that is said first.

It uses the design last sent to that server, or the title's poster plan when no poster with overlays was sent. Opening it sends nothing.

## Starter overlays

**📐 Overlays → Ready-made overlays** lists ready-made overlays you can add with one click. The list comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets/tree/main/starter_overlays) repository, so new ones appear without updating Simposter (**Check for new** looks again right away). Tabs at the top split them into **Posters**, **Title cards** and **Thumb art & backdrops** (a starter file says which with `"shape": "card"` or `"thumb"`). Inside each tab they're sorted into groups, with a button per group to show only that group: **Ratings**, **Informative**, **Awards**, **Networks & streaming**, **Spoilers** and **Needs another app** (like Maintainerr). A starter file in simposter-assets names its group with `"group": "awards"` (`ratings`, `informative`, `awards`, `network`, `spoilers`, `third_party`).

- **MediaInfo - jmxd**: resolution, HDR/Dolby Vision, audio codec and edition badges (needs TRaSH-style file names).
- **Audience Rating - jmxd**: a green/yellow/red audience score badge, using your media server's audience rating (or MDBList, see [Ratings](ratings-and-lists.md#ratings)).
- **Ratings & info pills**: IMDb, TMDb and Rotten Tomatoes pills, plus awards, runtime, aspect ratio, subtitles and post-credits pills. Works on Plex, Jellyfin, Emby and Silo; see [Ratings & info pills](ratings-and-lists.md#ratings--info-pills) for where each value comes from. Its icons ship with Simposter and are also in simposter-assets.
- **Critic stamp**: a round Rotten Tomatoes stamp in the top-right corner, red when the critics score is fresh and olive when it's rotten, with the audience score in a smaller stamp beside it.
- **Spec strip**: a slim black strip along the bottom with resolution, audio format, channels, runtime and aspect ratio. A slot with no value stays empty.
- **Award banner**: a gold tab hanging from the top edge with the title's awards ("3 Oscars", "Emmy nominee"). Nothing shows without awards; see [Ratings & info pills](ratings-and-lists.md#ratings--info-pills) for where awards come from.
- **Library flags**: flags down the top left for NEW (first two weeks), STAY FOR THE CREDITS and LEAVING with [Maintainerr](ratings-and-lists.md#maintainerr-leaving-dates)'s date. They stack without gaps.
- **Spoiler blur - one person** and **Spoiler blur - show label**: title cards stay blurred, with the episode name hidden, until the episode is watched or the label is removed. See [Spoiler blur](other-artwork.md#spoiler-blur).
- **Awards season - Oscars / Golden Globes / Emmys**: "Up for 13" before the ceremony, then how many it won and didn't win. See [Awards season](ratings-and-lists.md#awards-season).
- **Streaming & network logos**: where the title streams and, for shows, its TV network, at the bottom center.
- **Maintainerr - Leaving Soon**: a red border and "Leaving &lt;day&gt;" text on titles a Maintainerr collection will remove (needs [Maintainerr](ratings-and-lists.md#maintainerr-leaving-dates)).

For title cards (need v2.1.1, see [Episode values](#episode-values)):

- **Episode info strip**: the episode code, runtime, resolution and audio in a row along the bottom left.
- **Language pills**: the audio language and subtitle languages in the bottom right.
- **Episode rating**: a star and the episode's own score in the top right, green, yellow or red.
- **Premiere and finale flags**: NEW EPISODE for a week after it airs, and a flag for premieres and finales, stacked in the top left (needs v2.1.2).
- **Watched tick**: a green WATCHED badge on episodes the person you pick has watched; pick the person in its Watched by rule.

For thumb art: **Backdrop logos**, the streaming and network logos in the bottom left.

More posters: **Leaving soon banner** (a red bar counting down to the day Maintainerr removes the title), **Show status ribbon** (New episode Friday, Returning Jan 12, Ended or Canceled across the top of show posters) and **Quality corner** (4K, the HDR format and Atmos stacked in the top right; see [HDR, Atmos and the next episode](#hdr-atmos-and-the-next-episode)).

![Starter overlays](../images/starter-overlays.png)

The Simposter ones (Ratings & info pills, Critic stamp, Spec strip, Award banner, Library flags and the spoiler blurs) need v2.1.0; the stamp, strip, banner and flags are text layers only. The jmxd ones were made by [jmxd](https://github.com/jmxd/Kometa); the Leaving Soon border image is by [netplexflix](https://github.com/netplexflix/Overlays). Adding one downloads its images (and any font it uses) from the creator's repository into **Your images**; none of their files are bundled with Simposter. After adding, tick it in a design to use it, as with any overlay. **Replace** (on one you've already added) overwrites it with the version that ships with Simposter, including any updates since you added it; your own changes to it are lost, and designs using it stay linked.

**Show on** (v2.1.5) draws every starter on one of your own movies or shows instead of the sample pictures: type a few letters of its name and pick it. Each picture then uses that title's poster and its own values (media info, ratings, awards, Maintainerr, ...), so you see what the overlay would really add before you add it, and a layer whose rules the title doesn't meet isn't shown. Title cards are drawn on a show's backdrop with its first episode's values, so pick a show for them. The larger view of a starter has the same search. Simposter remembers the title in this browser; **Sample pictures** goes back.

**Community** (v2.1.5) holds overlays other Simposter users shared through [Submit to simposter-assets](#submit-to-simposter-assets), with who made each one. They're checked before they're added to simposter-assets, and they're added and updated like any other starter.

When a starter you added gets a new version in simposter-assets, Simposter says so: the overlay's card on the Overlays page shows **Update available** (a click opens that starter), and in Starter overlays its card is outlined in amber, with a note at the top and an **Update** button in place of Replace. Update swaps your copy for the new version, so changes you made to your copy are replaced. **Keep mine** keeps your copy and stops offering that version (a later one is offered again).

## Add a 4K or rating badge

1. **Overlays → Ready-made overlays → Add** next to "MediaInfo - jmxd" (resolution and audio) or "Audience Rating - jmxd".
2. Open a poster in the editor, go to **Extras → Overlays**, tick the overlay and save the design.
3. Send posters as usual. To update posters you already sent, use **Tools → Overlay Refresh**.

## Limits

- **Labels and editions** come from Plex only. On Jellyfin/Emby, use file-name rules (edition tags are usually in the file name).
- **HDR and Dolby Vision** are read from the file name, as in Kometa's default overlays.
- **Square Art and Thumb Art** use the design's overlays too, but layers are placed for a 2:3 poster, so check how they sit on the square or wide image. Overlay Refresh tracks posters, title cards when the library draws overlays on them, and the server's own thumb art when the library draws overlays on it; not square art or thumb art Simposter made. Collection (Kometa) designs don't support overlays.
- **Title card overlays** use the show's media info (best episode), not each episode's own file. They're their own kind of overlay, placed for the 16:9 card, so a layer made for a 2:3 poster needs its own title card overlay.
- **Kometa builders** other than TMDb/TVDB ID lists and MDBList lists (Trakt, Plex searches, IMDb lists…) aren't supported; those layers import hidden.
- **Overlay Refresh** only tracks posters sent since it existed, and re-renders from the artwork they were rendered from.
- **Preview**: the Overlay Manager preview draws a variable font at its default weight; the real render uses the weight you picked.

## Where an overlay is used

Each card under **Your overlays** has a line saying where the overlay is used: the designs that have it ticked, then the libraries and label or tag rules that use those designs. Hover it for the full list. "Not in a design yet" means it isn't drawn anywhere until you tick it in a design.

## Submit to simposter-assets

Made an overlay others would like? Offer it for Starter overlays:

1. On its card, open the **…** menu and pick **Submit to simposter-assets**.
2. Write a short description (where it sits and what it shows), a note if it needs something, pick a group and type your **GitHub account** name. The name for the credit and its link are optional; they default to your GitHub account and its page.
3. Pick the picture: the overlay drawn with example values, on **one of your titles** (search for it under the picture; it's drawn with that title's own values), or **Upload a picture instead**.
4. Tick that the images and fonts are yours or free to share, and press **Download the package**.
5. Unzip it, press **Open GitHub's upload page**, sign in with that GitHub account and drag the `starter_overlays` folder onto the page. Pick **Create a new branch and start a pull request**, then **Propose changes**.

Since v2.1.5 the package is one folder, `starter_overlays/user_submitted/<your GitHub account>/<overlay name>/`, holding `overlay.json`, `preview.jpg` and the overlay's images and fonts (uploaded images become links to where they'll live in simposter-assets; a font goes in only when Simposter can't download it itself). A pull request can only change the folder named after the account that opens it, and the overlay shows up in the **Community** group. Submitting again with the same name updates your folder. Nothing is sent from Simposter. An automatic check looks over the pull request, and once it's merged everyone sees the overlay after **Check for new**. The details are in simposter-assets' [contributing guide](https://github.com/PJGitHub9/simposter-assets/blob/main/CONTRIBUTING.md).

## Starter overlay gallery

Every ready-made overlay you can add from **📐 Overlays → Ready-made overlays**, with its picture. Pick a tab for the kind of image, a group to narrow it down, and select an overlay to read what it shows and what it needs.

<div class="sp-gallery"></div>

<noscript>The gallery needs JavaScript. The same pictures are in <a href="https://github.com/PJGitHub9/simposter-assets/tree/main/previews/overlays">simposter-assets' previews folder</a>.</noscript>

!!! info "Always the current list"
    The gallery reads the list live from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets/tree/main/starter_overlays) repository, the same place Simposter's own Starter overlays window gets it, so a starter shows up here the moment it's added there. Some need a newer Simposter than you have: the overlay's note says which version.

### Add one

1. In Simposter, open **📐 Overlays** and press **Ready-made overlays**.
2. Find the overlay (the same tabs and groups as above) and press **Add**. Its images and any font come with it.
3. Tick it in a design: the poster editor's **Extras → Overlays**, or the **Overlays** tab of a design on the Designs page. Then save the design.

**Show on** in the Starter overlays window draws every starter on one of your own titles first, with its real values, so you see what it would add before you add it. More in [Starter overlays](#starter-overlays).

### Share your own

Made an overlay others would like? **Submit to simposter-assets** on its card builds a package for a pull request, and once it's merged it appears in the **Community** group, here and in everyone's Starter overlays. See [Submit to simposter-assets](#submit-to-simposter-assets).

## Building overlays

Open **📐 Overlays** and create an overlay. The editor has a preview on the right and three tabs on the left:

![The overlay editor](../images/overlay-editor.png)

1. **Layers**: the layers, top of the list = drawn on top. Drag on the preview to move a layer; use the ↑ ↓ buttons to change its order.
2. **Badge sets**: groups of layers where only one is shown (see [below](#badge-sets-and-hide-rules)).
3. **Show overlay when**: rules for the whole overlay. When they don't match an item, none of its layers are drawn.

#### Layer types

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

#### Each layer's tabs

- **Look**: the layer's own settings (image, text, font, colours), plus an optional **background box** and **outline** (text).
- **Position**: a 3×3 **Pin to** grid and distances from that edge in pixels of the finished image (a 2000×3000 poster, or a 1920×1080 title card or thumb art), and the layer's **Stack** (below).
- **Show when**: the layer's own rules (see below).

A ⚠ on a layer's header means something is incomplete, for example an image layer with no image, empty text, or a rule with no value. Hover it for the reason.

#### Stacks

A stack lines its layers up one after another from a corner, so a layer that isn't shown leaves no gap: the next one moves up. The Premiere and finale flags starter uses one: NEW EPISODE sits in the top left, and a premiere or finale flag goes right under it, or in its place when the episode isn't new.

1. On a layer's **Position** tab, pick **Start a new stack…** under **Stack**. The stack starts where the layer is.
2. On each other layer that should join, pick the same stack.
3. Set where it **Starts at** (the 3×3 grid), which way it **Then goes** (down, up, right or left), the distances from the edges and the **Space between** layers. The little picture shows how it lines up. **Show at most** keeps only the first few that are shown.
4. The order is the layer list's order: the layer highest in the list comes first. Move a layer up or down in the list, or use ↑ and ↓ in the stack's **Order**, which does the same.

Each layer takes the room it needs (a long flag pushes the next one further), and **skipped here** marks a layer that the preview's item doesn't show. Distances are in pixels of the overlay's own image: 2000×3000 for a poster, 1920×1080 for a title card or thumb art. A stack's settings are shared, so a change shows on every layer in it. **Take this layer out** gives a layer back its own position.

Queues imported from Kometa files keep Kometa's fixed spots (each layer takes the next spot, and layers past the last spot aren't drawn). **Line them up automatically** turns one into a stack.

#### Preview

- **Preview with: Example values** lets you set test values (resolution, codecs, ratings…) and see which layers appear. Only the fields your overlay uses are listed; **More values** shows the rest.
- **Preview with: A real movie or show** uses a real item's data from your library, including its MDBList ratings.
- A **title card overlay** is previewed on a TV show only. Pick the show, then the **Episode**: the preview uses that episode's own title card from your server (before Simposter's overlays) and its episode code, title and numbers.
- **Enlarge** (the button on the preview's corner) opens the preview as big as your window allows. You can still drag layers there; Esc or a click outside closes it.
- For a frame or border, use a **Full-poster image** layer (**Full-card image** on a title card overlay). An **Image** layer is drawn at its own size, so a full-size frame there may stop short of the edges; picking a full-size image for one switches it over.
- **Compare on several posters** shows small previews for three example items plus any real items you add, so you can check a rule set at a glance.
- Layers that won't be drawn for the current values show faded in the main preview.

The editor asks before closing with unsaved changes.

#### Your images

**Your images** (on the Overlays page, under Your overlays; it stays open or closed the way you left it) holds uploaded overlay images, plus images from imported Kometa files and starter overlays.

- Each image says which overlays use it (**In 2 overlays**, or **Not used**); deleting one that's in use lists those overlays first.
- **Upload images** takes several files at once, or drag files onto the box.

### Show when: rules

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
    - A poster only changes when it's rendered, so turn on a scheduled [Overlay Refresh](other-artwork.md#overlay-refresh) for the library to put seasonal layers on and take them off.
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
- Audience and critic rating are always listed; the other rating fields only appear once an MDBList key is set in Settings → Overlay data; "On a list" appears once any list service is set up there.
- A rule that can't be checked (missing data) doesn't match, so the layer stays off.
- **TV shows and seasons** have no file of their own, so resolution, codec and audio come from the best episode (highest resolution, then most audio channels).
    - A show with one 4K episode counts as 4K, matching Kometa; each season uses its own episodes.
    - These values are read during a TV scan (one extra request per show), so scan once after updating.
    - On Plex, audio language isn't available this way.
    - File-name rules on a show check the show's folder.

### HDR, Atmos and the next episode

- **HDR** (Dolby Vision, HDR10+, HDR10, HLG or SDR) and **Dolby Atmos** come from your media server (Plex, Jellyfin, Emby), else from a TRaSH-style file name (`[DV HDR10]`, `[TrueHD Atmos 7.1]`). Movies and title cards; a show poster has no file of its own.
- **Days to the next episode** and `{next_air}` (today, tomorrow, a weekday within a week, else a date like Jan 12) come from TMDb's next announced episode, for shows.

### Episode values

Title cards have values of their own episode, for rules and text:

- **Episode rating**: your media server's IMDb or TMDb score for the episode, else TMDb's (with 3 votes or more). `{episode_rating_source}` says which.
- **Air date** and **days since the episode aired**, from TMDb. Below 0 before it airs.
- **Premiere or finale**: Series premiere, Season premiere, Mid-season finale, Season finale or Series finale, from TMDb. The first episode of a season is its premiere (the series premiere in the show's first season). A finale is what TMDb marks as one, or a season's last episode once a later season exists or the show has ended; while a season is still airing, its last listed episode isn't called a finale yet. Specials get no flag.

TMDb's season is read once a day. Runtime, resolution, audio and subtitles also work on title cards.

### Text with values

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

#### Countdowns

`{countdown}` is the number of days left until a date you pick on the layer itself. Once the text uses it, a **Countdown to** setting appears under the Text box: either a date every year (`Dec 25`) or a fixed date (`2026-12-25`).

- On the day it shows `0`.
- An every-year date starts again after it passes (the day after Dec 25 shows `364`).
- A fixed date that has passed has no value, so the layer isn't drawn.
- A layer using `{countdown}` without a date is never drawn; the layer shows a warning.

Example: a text layer `{countdown} days to Christmas`, Countdown to Dec 25, with "Show when: Today is between Dec 1 and Dec 25". The number on a poster only changes when the poster is made again, so give the library groups using it a daily [Overlay Refresh](other-artwork.md#overlay-refresh). In the preview, **Pretend today is** shows the countdown for any day.

### Network and streaming logos

An **Image** layer placed Kometa-style (or the image next to a Text layer) can show the title's own logo instead of a picked image. Set **Source** to:

- **TV network (logo)**: the network a show airs on (TMDb's first network). Movies have none.
- **Where it streams (logo)**: TMDb's first subscription service for the title in the **Streaming country** (US to start).
- **Where it streams and its network (logos side by side)**: both, streaming on the left. When they're the same (a Netflix original on Netflix) the logo shows once; a movie shows only where it streams.

The logos come from simposter-assets' `logos` folder (v2.1.6 and v2.1.7 used TMDb's logos instead): lynxstrike's "Studio Icons - Coloured - Modded" pack, licensed CC BY-SA 3.0 US. **Logo width** and **Logo height** (Kometa px) are the box each logo is fitted into, after trimming its empty edges; **Gap between logos** spaces the pair. **Soft shadow** helps on a light poster. A title with no logo gets no layer. With **Box color** set to `auto`, a dark logo (HBO, Paramount+) gets a light box and the rest a dark one. The **Streaming & network logos** starter overlay is a ready-made bottom-center pair.

### Badge sets and hide rules

- **Badge sets** (left tab 2): put layers in a set and order them; only the first one whose rules match is drawn. For example, a set of "Ultra HD Dolby Vision", "Ultra HD HDR", "Ultra HD", "1080p" badges shows only the best match. Sets work across all the overlays a design uses.
- **Hide rules**: a layer can hide other named layers when it's drawn (e.g. a combined "DV + Atmos" badge hides the separate DV and Atmos badges). These mostly come from Kometa imports (`suppress_overlays`); they're shown when a layer has them.

Rename a layer with the pencil icon or by double-clicking its name. Hide rules follow the rename.
