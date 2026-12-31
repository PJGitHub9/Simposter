# Overlays

Overlays are badges, images and text drawn on top of a poster: a 4K or Dolby Vision badge, the audience rating, a "NEW SEASON" ribbon, a frame. Simposter draws them into the poster it renders, so whatever server receives the poster (Plex, Jellyfin, Emby, Silo) shows them.

This section covers [building overlays](building.md) and their rules, [ratings and lists](ratings-and-lists.md), [importing Kometa overlay files](kometa.md), [overlays on title cards, thumb art and other apps' posters](other-artwork.md), and [keeping posters up to date](refresh.md) when their overlay would change.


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

## How overlays fit in

![Overlays page](../images/overlays.png)

- An **overlay** is a named set of **layers**. You build overlays in **📐 Overlays** (sidebar).
- An overlay does nothing until it's turned on in a **preset** (Presets page) or in the poster editor (**Extras → Overlays**). A preset can use several overlays.
- Each overlay sits **above** the logo and text by default; tick **Place below logo & text** next to it in the editor's Extras → Overlays to draw it underneath.
- Overlays apply wherever that preset renders: the manual editor, Batch Edit, webhooks, auto-generate and the retry queue.
- Poster presets support overlays. Collection (Kometa) presets don't.

Simposter renders the poster from the original artwork with the overlay baked in. It doesn't stack badges on top of whatever poster is currently on your server, so a poster never collects two copies of the same badge.

## The Overlays page

The **Overlays** page (under **Workspace** in the sidebar) starts with a short "How overlays work" guide.

- **Starter overlays**: ready-made overlays (resolution/audio badges, audience rating, Maintainerr "leaving soon", critic stamps, a spec strip, award banners and more). One click adds them with their images.
- **Import**: a Simposter overlay file, or your Kometa overlay files (beta).
- **New overlay**: build your own.
- **Your images**: images for badges and image layers. Each one says which overlays use it. **Upload images** takes several at once, or drag files onto the box.

The overlay editor has the list of layers on the left and a live preview on the right. Preview it with example values, or on a real movie or show from your library.

![Overlay editor](../images/overlay-editor.png)

An overlay does nothing until it's added to a preset: tick it in the poster editor (Extras → Overlays) or in Presets, then save the preset. Overlays has two lists: **Poster overlays** go in poster presets, and **Title card overlays** go in title card presets, which can draw them on the server's own title cards ([Overlays on title cards](other-artwork.md#overlays-on-title-cards)).

## Starter overlays

**📐 Overlays → Starter overlays** lists ready-made overlays you can add with one click. The list comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets/tree/main/starter_overlays) repository, so new ones appear without updating Simposter (**Check for new** looks again right away). Tabs at the top split them into **Posters**, **Title cards** and **Thumb art & backdrops** (a starter file says which with `"shape": "card"` or `"thumb"`). Inside each tab they're sorted into groups, with a button per group to show only that group: **Ratings**, **Informative**, **Awards**, **Networks & streaming**, **Spoilers** and **Needs another app** (like Maintainerr). A starter file in simposter-assets names its group with `"group": "awards"` (`ratings`, `informative`, `awards`, `network`, `spoilers`, `third_party`).

- **MediaInfo - jmxd**: resolution, HDR/Dolby Vision, audio codec and edition badges (needs TRaSH-style file names).
- **Audience Rating - jmxd**: a green/yellow/red audience score badge, using your media server's audience rating (or MDBList, see [Ratings](ratings-and-lists.md#ratings)).
- **Ratings & info pills**: IMDb, TMDb and Rotten Tomatoes pills, plus awards, runtime, aspect ratio, subtitles and post-credits pills. Works on Plex, Jellyfin, Emby and Silo; see [Ratings & info pills](info-pills.md) for where each value comes from. Its icons ship with Simposter and are also in simposter-assets.
- **Critic stamp**: a round Rotten Tomatoes stamp in the top-right corner, red when the critics score is fresh and olive when it's rotten, with the audience score in a smaller stamp beside it.
- **Spec strip**: a slim black strip along the bottom with resolution, audio format, channels, runtime and aspect ratio. A slot with no value stays empty.
- **Award banner**: a gold tab hanging from the top edge with the title's awards ("3 Oscars", "Emmy nominee"). Nothing shows without awards; see [Ratings & info pills](info-pills.md) for where awards come from.
- **Library flags**: flags down the top left for NEW (first two weeks), STAY FOR THE CREDITS and LEAVING with [Maintainerr](ratings-and-lists.md#maintainerr-leaving-dates)'s date. They stack without gaps.
- **Spoiler blur - one person** and **Spoiler blur - show label**: title cards stay blurred, with the episode name hidden, until the episode is watched or the label is removed. See [Spoiler blur](spoiler-blur.md).
- **Awards season - Oscars / Golden Globes / Emmys**: "Up for 13" before the ceremony, then how many it won and didn't win. See [Awards season](awards-season.md).
- **Streaming & network logos**: where the title streams and, for shows, its TV network, at the bottom center.
- **Maintainerr - Leaving Soon**: a red border and "Leaving &lt;day&gt;" text on titles a Maintainerr collection will remove (needs [Maintainerr](ratings-and-lists.md#maintainerr-leaving-dates)).

For title cards (need v2.1.1, see [Episode values](building.md#episode-values)):

- **Episode info strip**: the episode code, runtime, resolution and audio in a row along the bottom left.
- **Language pills**: the audio language and subtitle languages in the bottom right.
- **Episode rating**: a star and the episode's own score in the top right, green, yellow or red.
- **Premiere and finale flags**: NEW EPISODE for a week after it airs, and a flag for premieres and finales, stacked in the top left (needs v2.1.2).
- **Watched tick**: a green WATCHED badge on episodes the person you pick has watched; pick the person in its Watched by rule.

For thumb art: **Backdrop logos**, the streaming and network logos in the bottom left.

More posters: **Leaving soon banner** (a red bar counting down to the day Maintainerr removes the title), **Show status ribbon** (New episode Friday, Returning Jan 12, Ended or Canceled across the top of show posters) and **Quality corner** (4K, the HDR format and Atmos stacked in the top right; see [HDR, Atmos and the next episode](building.md#hdr-atmos-and-the-next-episode)).

![Starter overlays](../images/starter-overlays.png)

The Simposter ones (Ratings & info pills, Critic stamp, Spec strip, Award banner, Library flags and the spoiler blurs) need v2.1.0; the stamp, strip, banner and flags are text layers only. The jmxd ones were made by [jmxd](https://github.com/jmxd/Kometa); the Leaving Soon border image is by [netplexflix](https://github.com/netplexflix/Overlays). Adding one downloads its images (and any font it uses) from the creator's repository into **Your images**; none of their files are bundled with Simposter. After adding, tick it in a preset to use it, as with any overlay. **Replace** (on one you've already added) overwrites it with the version that ships with Simposter, including any updates since you added it; your own changes to it are lost, and presets using it stay linked.

**Show on** (v2.1.5) draws every starter on one of your own movies or shows instead of the sample pictures: type a few letters of its name and pick it. Each picture then uses that title's poster and its own values (media info, ratings, awards, Maintainerr, ...), so you see what the overlay would really add before you add it, and a layer whose rules the title doesn't meet isn't shown. Title cards are drawn on a show's backdrop with its first episode's values, so pick a show for them. The larger view of a starter has the same search. Simposter remembers the title in this browser; **Sample pictures** goes back.

**Community** (v2.1.5) holds overlays other Simposter users shared through [Submit to simposter-assets](#submit-to-simposter-assets), with who made each one. They're checked before they're added to simposter-assets, and they're added and updated like any other starter.

When a starter you added gets a new version in simposter-assets, Simposter says so: the overlay's card on the Overlays page shows **Update available** (a click opens that starter), and in Starter overlays its card is outlined in amber, with a note at the top and an **Update** button in place of Replace. Update swaps your copy for the new version, so changes you made to your copy are replaced. **Keep mine** keeps your copy and stops offering that version (a later one is offered again).

## Add a 4K or rating badge

1. **Overlays → Starter overlays → Add** next to "MediaInfo - jmxd" (resolution and audio) or "Audience Rating - jmxd".
2. Open a poster in the editor, go to **Extras → Overlays**, tick the overlay and save the preset.
3. Send posters as usual. To update posters you already sent, use **Tools → Overlay Refresh**.

## Limits

- **Labels and editions** come from Plex only. On Jellyfin/Emby, use file-name rules (edition tags are usually in the file name).
- **HDR and Dolby Vision** are read from the file name, as in Kometa's default overlays.
- **Square Art and Thumb Art** use the preset's overlays too, but layers are placed for a 2:3 poster, so check how they sit on the square or wide image. Overlay Refresh tracks posters, title cards when the library draws overlays on them, and the server's own thumb art when the library draws overlays on it; not square art or thumb art Simposter made. Collection (Kometa) presets don't support overlays.
- **Title card overlays** use the show's media info (best episode), not each episode's own file. They're their own kind of overlay, placed for the 16:9 card, so a layer made for a 2:3 poster needs its own title card overlay.
- **Kometa builders** other than TMDb/TVDB ID lists and MDBList lists (Trakt, Plex searches, IMDb lists…) aren't supported; those layers import hidden.
- **Overlay Refresh** only tracks posters sent since it existed, and re-renders from the artwork they were rendered from.
- **Preview**: the Overlay Manager preview draws a variable font at its default weight; the real render uses the weight you picked.

## Where an overlay is used

Each card under **Your overlays** has a line saying where the overlay is used: the presets that have it ticked, then the libraries and label or tag rules that use those presets. Hover it for the full list. "Not in a preset yet" means it isn't drawn anywhere until you tick it in a preset.

## Submit to simposter-assets

Made an overlay others would like? Offer it for Starter overlays:

1. On its card, open the **…** menu and pick **Submit to simposter-assets**.
2. Write a short description (where it sits and what it shows), a note if it needs something, pick a group and type your **GitHub account** name. The name for the credit and its link are optional; they default to your GitHub account and its page.
3. Pick the picture: the overlay drawn with example values, on **one of your titles** (search for it under the picture; it's drawn with that title's own values), or **Upload a picture instead**.
4. Tick that the images and fonts are yours or free to share, and press **Download the package**.
5. Unzip it, press **Open GitHub's upload page**, sign in with that GitHub account and drag the `starter_overlays` folder onto the page. Pick **Create a new branch and start a pull request**, then **Propose changes**.

Since v2.1.5 the package is one folder, `starter_overlays/user_submitted/<your GitHub account>/<overlay name>/`, holding `overlay.json`, `preview.jpg` and the overlay's images and fonts (uploaded images become links to where they'll live in simposter-assets; a font goes in only when Simposter can't download it itself). A pull request can only change the folder named after the account that opens it, and the overlay shows up in the **Community** group. Submitting again with the same name updates your folder. Nothing is sent from Simposter. An automatic check looks over the pull request, and once it's merged everyone sees the overlay after **Check for new**. The details are in simposter-assets' [contributing guide](https://github.com/PJGitHub9/simposter-assets/blob/main/CONTRIBUTING.md).
