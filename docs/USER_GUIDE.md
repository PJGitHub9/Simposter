# User Guide

A page-by-page tour of Simposter, followed by step-by-step guides for the things most people set up first. If you haven't installed it yet, start with [Getting Started](GETTING_STARTED.md).

- [The layout](#the-layout)
- [Library grid](#library-grid)
- [The poster editor](#the-poster-editor)
- [TV shows and seasons](#tv-shows-and-seasons)
- [Batch Edit](#batch-edit)
- [Collections](#collections)
- [Artwork: logos, backdrops, square art, thumb art](#artwork-logos-backdrops-square-art-thumb-art)
- [Tools: Overlay Refresh, Media Mirror, Poster Import, Local Assets, Backup](#tools-overlay-refresh-media-mirror-poster-import-local-assets-backup)
- [Presets](#presets)
- [Overlays](#overlays)
- [History](#history)
- [Settings](#settings)
- [Poster API](#poster-api)
- [Logs](#logs)
- [How-to guides](#how-to-guides)

---

## The layout

![Movies grid](images/movies.png)

- **Top bar**: the version, a status pill for each media server (green = reachable), and a search box that finds any movie, show or collection. Picking a search result asks what you want to edit: poster, logo, backdrop or square art.
- **Sidebar**: under **Libraries**, one entry per library group (for example "Movies" and "Movies (4k)"), each with its sub-pages always listed under it: **Batch Edit**, **Collections** (movies only) and **Tools**. Under **Workspace** are Presets, Overlays and History. **Settings** and **Logs** sit at the bottom, with the button that narrows the sidebar. The sidebar stays in view while you scroll; if the list is longer than the window, it scrolls by itself.
- **Activity** pill, bottom right: shows whenever something runs in the background (a MediUX set or batch import, title cards, a Kometa YML import, Batch Edit, Poster Import, Overlay Refresh, Media Mirror, the boxset scan, the follow check). It stays on whatever page you go to, with a ring that fills as the job progresses. Click it for the list of jobs, each with its progress and how it ended; finished jobs drop off after about 30 seconds, or close them with the x. A running Batch Edit has a **Stop** button there.
- **Show** switch at the top of a library: **Posters** (the grid) or one artwork type: **Logos**, **Backdrops**, **Square Art**, **Thumb Art**. These replace the old Artwork menu entry.

A *library group* is one library as Simposter sees it, even when it's on more than one server (Plex "Movies" plus Jellyfin "Movies"). See [Media Servers](MEDIA_SERVERS.md#library-groups).

---

## Library grid

Every library group opens on a grid of its posters (the screenshot above).

- **Sort / Order / Label / Mode** (the title's poster plan): narrow down what's shown. "Generated" shows only titles Simposter has made a poster for.
- **View: Posters / List**: **List** shows one row per title instead of the posters, with a small poster thumbnail (where the Posters view has already loaded it), from what Simposter has on record. Coloured chips show where each poster or title card came from (purple MediUX, your accent colour for a Simposter design, amber sent by hand, grey the server's own; the key is above the table), and a dash means nothing on record. The columns are: where the poster came from (MediUX set or MediUX with the creator, Simposter design with its preset, sent by hand, or the server's own), the overlays on it, the poster plan (with the rule that set it, "set by hand" or "library default"; a poster that follows a MediUX set shows **Follows the MediUX set**, because the follow keeps it current, with the stored plan under it: that one only applies if you stop following. Importing a set stores Keep server poster so the poster stays put then), whether it follows a MediUX set (whole set, posters only or title cards only, with the creator) and every rule the title matches, by its number and what it looks for (for example **1 Sonarr tag "testtag1"**). TV libraries add the title cards: where they came from, how many episodes have one Simposter sent or overlays on, and the card overlays' preset. Click a column heading to sort by it (the header stays at the top as you scroll), and use **Filter** (the Posters view's **Mode** menu, which in List view also has the list's own choices) to list titles by poster plan, or by what Simposter last sent, for example only MediUX + overlays, server posters with overlays, posters sent by hand or shows with no title cards sent. Label and search still apply. Click a row to open the title window. The list only reads; it never sends anything. A poster changed on the server outside Simposter still shows what Simposter last sent (the **Changed** badge in the Posters view tells you).
- **Show posters from**: when a title is on more than one server, which server's poster the card shows.
- **More** (right of the filters): **Reload list** loads the library list again; **Re-download posters on this page** fetches the posters shown on this page from the server again.
- The small icons under each card show which servers have the title (Plex, Jellyfin, Emby, Silo). A **Changed** badge means the poster was changed on the server after Simposter sent it (see [History](#history)).
- Cards Simposter has made a poster for have a resend arrow: it sends that poster again, without rendering, to the servers you pick.
- Click a card to open the editor (collections), or the **title window** (movies and TV shows, below).

### The title window (movies and TV shows)

Clicking a movie or TV show opens a large window in two parts. On the left, **On your server** shows every piece of its artwork at its real shape: **Poster, Backdrop, Logo, Square art, Thumb art**. On the right are its **MediUX sets**. Each piece shows what's on the server now and a tag:

- **Following <creator>**: it follows a MediUX set and updates itself (see [Following MediUX sets](#following-mediux-sets)).
- **Your own**: you made or picked it, or it never followed a set.
- **Removed by the creator**: the creator took it out of the set; you keep the last one.
- A piece no server in the group can take says why, for example "Square art is Plex only".

Click a piece's picture (it carries an **Edit** label) to open its usual editor: the poster editor full screen (**Back** returns to the window), the others as their usual pop-ups. Sending from an editor stops that piece following.

**Collection** (movies in a collection, under the pieces) names the collection with a link to it on MediUX, for example *Part of Iron Man Collection on MediUX*, and lists its **boxsets**: a creator's artwork for every title in the series. **Open boxset** opens it on the Boxsets page, where you see every title in it and apply it to all of them at once.

**MediUX sets for this movie** are one creator's artwork for this title only. A set that comes from a boxset is tagged **In** *boxset name*; importing it here changes this title only, and the bar at the bottom links the boxset if you want the whole series. Each set shows as its poster, with its backdrop and logo inset in the corner and the pieces it has listed below. Sets you follow come first (marked **Following**), then your preferred creators in rank order (**Preferred #1** and so on, from Settings → Sources), then the rest, most popular first. Filter by creator or set name, or with the **Has** chips (for example only sets with a backdrop). Clicking a set switches the left side to **After import**: each piece shows what that set would put on your server, with what's there now in the corner. Pieces that will be imported and followed are outlined and say **Import + follow**; an unticked piece says **Not ticked, stays** and a piece the set doesn't have says **Not in set, stays**. Tick one of those to wait for it: it says **Follow when added**, and when the creator adds that piece to the set, Simposter sends it and follows it (On your server shows **Waiting for** *creator* until then). For a show whose set has no title cards yet, tick **Get them when** *creator* **adds them** to wait for those. Click a piece there to tick or untick it, and use **On your server** to switch back. For a show, the set's season posters are listed under the pieces; they come with the poster. Tick the pieces you want, pick a set, then use the bar at the bottom: tick **Overlays** to draw a poster preset's overlays on the set's poster and pick the preset next to it (for example simposter-main or stock-poster), then **Import + follow**. For a show, when the set has title cards, **Title cards** next to the button (ticked by default) imports them in the same click: the ones ticked under Title cards, with progress shown there. Overlays starts ticked when the title already follows a set with overlays. The list starts on the library's **design preset** (Settings → Libraries) and shows only poster presets: Collection (Kometa) presets such as Plex-Requests make collection posters, so they aren't listed. A preset with no overlays is shown but can't be picked. The overlays are drawn again with the same preset whenever the set's poster updates; the other pieces go as they are. Batch Edit's MediUX apply and the boxset window have the same picker. The imported pieces follow the set from then on: when the creator updates one, Simposter sends it again, and changing one by hand stops that piece following. Pieces you didn't tick aren't touched or followed. **Stop following ticked** (next to the On your server heading) stops the ticked pieces.

For a TV show, clicking the poster closes the window and opens the TV editor as before. Importing a set's poster also brings its season posters; the window lists each season's tag under **Season posters**, with **Stop** for one season and **Follow again** for a season you stopped (it sends that season's poster from the set and follows it again; the rest of the show is left alone). A season the set has but your server doesn't yet gets its poster as soon as the season arrives (after a library scan, or a Sonarr or Tautulli message), the same way new episodes get their title cards. **Stop following ticked** on the poster stops the series and every season. A piece you stopped following, or changed by hand, has a **Follow** *creator* **again** link under it that does the same for that piece.


**Title cards** (TV shows): a title card is an episode's own image, the 16:9 picture shown for each episode. Plex shows it as the episode thumbnail; Jellyfin and Emby as the episode's main image; Silo as the episode's still (Silo versions with episode images; an older Silo is left out). The Title cards section, under the pieces, shows one season at a time (pick it with the S1, S2 chips) with each episode's card on your servers now. Many MediUX show sets have a title card for every episode: their cards in the set list say how many, and the **Title cards** chip in **Has** shows only those sets. Pick one (or use the creator buttons in the section) and switch to **After import**: each episode shows the set's card, with the current one in the corner. Click a card to tick or untick it, or use Tick all / Untick all for the season. **Import N title cards from** *creator* sends the ticked ones to every server that has the show and follows them (if another show's title cards are still importing, it waits its turn and the button says **Queued, N ahead**), so a card the creator changes or adds later arrives on its own, and a new episode gets its card when it shows up on your server. Episodes the set has no card for keep theirs. Each card says where it came from: a card that follows a set has a **Set followed** badge and reads **Following** *creator*; one made with a title card preset or the designer reads **Made in Simposter** (or **Made in Simposter · pending set upgrade** while the creator you follow has no card for that episode yet); the rest read **Server's own**. **Stop following title cards** keeps the cards but stops the updates. History has one line per import and server (not one per card), for example **Title cards on Plex: 10 title cards from tallinex (6 new, 4 replaced willtong93's)**; its Source says Manual, MediUX first or MediUX follow. If a followed card is replaced on a server (by Kometa, another app or by hand), the next TV scan notices it and follows your **Changed outside Simposter** choice (History): with List or Notify, the episode shows **Changed on** *server* here and in History's **Changed Outside Simposter** tab (under **Title cards**, with **Put Simposter's back** and **Keep server's**), and importing it again puts the card back; with Resend, Simposter puts it back on its own. Batch Edit's **Import from MediUX** and the boxset window (TV libraries) have a **Title cards** piece that does the same for many shows.

**Make your own title cards.** Under the MediUX part of the Title cards section, **Or make your own with a title card preset** lists your title card presets (see [Presets](#presets)). Pick one, then the current season or **All seasons**, and press **Make N title cards**. Each episode gets its own card, drawn from its TMDb still (or the show's first textless backdrop when TMDb has no still) with the show's logo and the preset's text, and it goes to every server that has the show. It waits its turn behind other title card jobs, like an import. History has one line per server, for example **Title cards on Jellyfin: 8 title cards made with Clean card**. MediUX title cards you follow for those episodes stop being followed, so they aren't replaced later. If the preset has title card overlays (its **Overlays** tab, or **Extras** in the designer), each card gets them drawn for its own episode, and Overlay Refresh keeps them current, for example when an episode joins a Maintainerr collection ([Overlays on title cards](OVERLAYS.md#overlays-on-title-cards)). **Design** opens the title card designer for this show (or **Design a title card preset** when you have none yet).

**Edit one title card by hand.** Click an episode's card in the Title cards section (it says **Edit** when you point at it) to open the title card designer on that episode. Pick the background (the episode's still or one of the show's backdrops), the logo, and change anything on the tabs, then press **Send to S01E05** (the episode's code): the card goes, as it looks now, to every server that has that episode. You don't need to save the preset first, and the preset isn't changed unless you press Save. A MediUX title card followed for that episode stops being followed. You can switch to another episode with the Season and Episode pickers and send that one too. Title card overlays on the **Extras** tab show in the preview with that episode's values and go out with the card; if you changed them without saving the preset, the card keeps them as sent. History says **S01E05 title card made by hand**.

If you open a movie or show with `?edit=<id>` in the address, or from search or History, the poster editor opens directly as before.

---

## The poster editor

![Poster editor](images/editor-movie.png)

The editor has three columns.

**Left: settings.** At the top is the **preset** (a saved set of settings) with buttons to reload it, save your changes into it, or **Save As** a new preset. Below are four tabs:

| Tab | What's in it |
|-----|--------------|
| **Image** | Posters or backdrops as the background, a text filter (textless only, with text, any), which sources to use (TMDb, Fanart.tv, TVDB, and MediUX once it's switched on, with the creator's name on each poster), the thumbnails to choose from, **View all**, and **Upload** (a file or a link). Cards below set position and zoom, top fade, bottom fade, vignette and grain. |
| **Logo** | Logo mode (none, first available, white, color...), style, source, the logo to use, the logo box (size and position), and a drop shadow. |
| **Text** | Custom text, such as `{title}` or `{season}`, with font, size, color, alignment, shadow and outline. The text sits in its own box. |
| **Extras** | Border and the overlays to draw on this poster. |

![Logo tab](images/editor-movie-logo.png)

At the bottom: **Labels to remove on send** (Plex only, e.g. Kometa's "Overlay" label) and **Preview**. The preview also updates by itself a moment after you change something.

**Middle: what's on the server now.** The current poster and logo, with ‹ › to switch between servers when the title is on more than one. The **Poster plan** card sets what Simposter does with this title's poster: Simposter design (the default), MediUX, Server poster + overlays (keep another app's poster and only add overlays; the card names the preset it draws them with) or Keep server poster. See [Poster plans](#poster-plans) and [Posters from another app](OVERLAYS.md#posters-from-another-app). The column can be hidden with **‹ Hide**.

**Right: the preview.** The status shows *Rendering...*, *Not up to date* or *Up to date*. **Boxes** draws the logo box (yellow) and text box (blue) on the preview; drag a box to move it or its corner to resize it. **Guides** shows centre lines and a safe area.

Buttons above the preview:
- **Send to Media Server**: renders and uploads the poster. If the title is on more than one server, you pick which ones get it.
- **Save to Disk**: writes the poster to your output folder (Settings → Output).
- **Send Logo Only**: uploads just the logo.
- **⋯**: add the title to the retry queue (try again later, for example when a textless poster appears on TMDb).

Changes you make here are only used for this poster until you save them into a preset.

---

## TV shows and seasons

![TV editor](images/editor-tv.png)

TV shows have one more column: **Seasons**. The series poster and each season poster have their own settings and their own preview.

- Click a season (or the series) to edit it. ‹ › next to "Editing posters for" step through them.
- Tick seasons to include them when you save or send. **All** selects every season, **Series only** just the series poster.
- **Rendered Posters** under the preview shows every poster already rendered in this session.
- A preset can store different settings for seasons (for example no logo, and the text `{season}` instead). Save Preset while a season is open saves the season settings.

---

## Batch Edit

![Batch Edit](images/batch-edit.png)

Batch Edit works on many titles at once. Pick what to do at the top: **Create posters** (render with a preset, below), **Import from MediUX** (send creators' sets as they are and follow them, see [Following MediUX sets](#following-mediux-sets)) or, in TV libraries, **Title cards** (below). Your choice is remembered. Once you tick titles, a bar stays at the bottom of the window with how many are picked, **Select all** and **Clear**, the preset, **Change settings** (back to the top) and **Process**. In **Import from MediUX** the bar shows a one-line summary of your choices, **Walk me through it**, **See results** after a run, and **Import**, the only Import button.

**Create posters:**

The tab reads top to bottom, in boxes like the other two tabs:

1. **Preset**: the preset to render with.
2. **Send to**: each of the group's servers, and/or **Save to disk**.
3. **What to make**: **Show poster** and **Season posters** (TV), **Logos**, **Backdrops** and **Thumb art** (Jellyfin and Emby, with its own preset choice).
4. **Plex labels to remove** when sending (only when Plex is ticked and the library has labels).
5. Select titles in the grid below. Filters help: sort, label, poster plan, "sent" and "saved" state, and a search box. **Select All** selects every title the filters show.
6. Click **Make posters for N titles**. A progress pop-up shows each title as it's done.

**Batch Results** above the grid shows the last run for this library, kept on the server, so it's still there after a reload, on another device or after a restart, and a run still going when you open the page shows up when it finishes. It lists only what needs attention: titles that failed (and why), and titles a ticked server didn't get, per server ("Plex ✓, Jellyfin — not linked to this library's group"). A failed logo is listed even when its poster went through. For TV, the failing seasons are listed under their show. Tick **Show all items** for the full list, including servers that simply don't have the title (shown grey, not counted as a problem), or **Fallbacks**, **Skipped** and **Stopped** for those. The last 10 runs for each library can be picked from the list at the top right. Only one batch runs at a time; starting another while one is going is refused.

Titles set to **Keep server poster** or **MediUX** are skipped unless you tick **Include titles kept as the server's poster or from MediUX** (in the **Titles with another poster plan** box, shown only when such titles are selected). **Set poster plan...** changes the poster plan of every selected title.

TV Batch Edit also has **Show poster** and **Season posters** under **What to make**.

**Title cards** (TV Batch Edit): makes the selected shows' episode title cards in one go. Pick a preset, select shows in the grid, then press the button under the choices. The preview shows the first episode's card made with the preset:

- **Make them with a title card preset**: every episode on your servers gets a card made with the preset you pick, its overlays included, the same as **Make title cards** in a show's Title cards. Shows go one at a time in the title card queue (the Activity pill shows it), and the list under the button says what each show got. **Leave cards that follow a MediUX set alone** (ticked by default) skips episodes whose card follows a creator's set; untick it to replace those too, which stops them following, so the creator's updates no longer come in for those episodes. On a show that follows a MediUX title card set, a card made for an episode the set doesn't have yet is a placeholder: the creator's card replaces it once they add one. A card made over one the set has stops following it and stays. To swap a whole show's cards for new placeholders, use **Import from MediUX** with a title card fill and **Start over with these choices**.
- Overlays on the title cards your server already has are drawn by the library's **Overlay Refresh** (the library's Tools menu), from each show's label or tag rule or its library (**Settings → Libraries → Artwork → Title cards**).
- MediUX title cards come from **Import from MediUX**: tick **Title cards** there, and pick **Title card overlays** (each show's own choice, none, or a title card preset's overlays) to draw a preset's overlays on the creator's cards.

Collections are never touched.

**Send backdrops** sends each title's first backdrop without text to the same servers as its poster. **Send thumb art** renders your thumb art preset (or the poster preset, fitted) on a 16:9 thumb over that backdrop, with the logo and no overlays, the same as the Thumb Art editor makes it before you move its sliders, and sends it to the Jellyfin and Emby servers you ticked (Plex has no thumb art). The list next to it picks a thumb art preset instead (see [Presets](#presets)). While it's ticked, the Preview panel shows the thumb art under the poster. Both go after each title's poster.

---

## Collections

![Collections](images/collections.png)

Plex, Jellyfin and Emby collections (movie library groups only). Click one to pick its **Collection type**:

- **Simposter**: the normal poster editor, with your poster presets.
- **Kometa**: Kometa-style collection posters: a background color or texture, a centered logo and text, with your Collection (Kometa) presets.

Collection logos come from Fanart.tv, so a Fanart.tv key matters here ([why](COLLECTIONS_AND_POSTERS.md#fanarttv-and-collections)). **Collection matching** links collections with different names on different servers ([details](MEDIA_SERVERS.md#collections-across-servers)).

---

## Artwork: logos, backdrops, square art, thumb art

![Logos](images/logos.png)

The **Show** switch at the top of each library has a tab per artwork type, next to **Posters**. Each shows what's on the server now, with a count of how many titles have one and how many are missing.

- **Logos**: clear logos (the transparent title graphic).
- **Backdrops**: the background art behind the poster in Plex/Jellyfin.
- **Square Art**: Plex only.
- **Thumb Art**: Jellyfin/Emby only (the 16:9 "Thumb" image). Silo shows its backdrop as the thumb: turn on **Send thumb art as the backdrop** for Silo in Settings → Media Servers to send thumb art there as Silo's backdrop. The **Missing** filter lists the titles with no thumb art (**Has thumb art** the others); the count of missing ones is next to the title count.

Click a tile to choose a new one from TMDb/Fanart.tv (or make one from a preset, for square and thumb art) and send it. Square and thumb art start on the **stock-poster** preset (the plain poster with its logo); pick another from the list. Thumb art lists your **thumb art presets** first (and starts on the first one), then your poster presets fitted to 16:9. **Save as thumb art preset** keeps the current look (preset, logo size and backdrop position) as a new thumb art preset. If the title is on several servers you pick which ones get it.

![Backdrops](images/backdrops.png)

---

## Tools: Overlay Refresh, Media Mirror, Poster Import, Local Assets, Backup

The **Tools** page of each library group has these tabs.

**Overlay Refresh** re-renders posters whose overlay would now look different, for example when a rating changed, a movie was upgraded to 4K or a title joined a list. **Check for changes** lists them without sending anything; **Refresh changed posters** sends them. Libraries that draw overlays on title cards or on the server's own thumb art get a **Title cards** or **Thumb art** part next to Posters, each with its own buttons. Turn on **Refresh on a schedule** to do it automatically. See [Overlay Refresh](OVERLAYS.md#overlay-refresh) and [Overlays on the server's own thumb art](OVERLAYS.md#overlays-on-the-servers-own-thumb-art).

![Overlay Refresh](images/overlay-refresh.png)

**Media Mirror** copies artwork from one server to the others in the group (for example Plex → Jellyfin), once or on a schedule. The table below confirms which title on each server matches. See [Media Mirror](MEDIA_SERVERS.md#media-mirror).

![Media Mirror](images/media-mirror.png)

**Poster Import** applies posters you've picked elsewhere, from a Kometa-style file with `url_poster` links: a Kometa metadata file (titles keyed by TMDb id, shows by TVDB id) or TPDbCollectionMaker's output (titles, seasons and collections). Paste or load the file, press **Check** to see which titles were found in this library group, then **Import**. Choose what happens to each poster:

- **Render with a preset**: the poster becomes the background of a normal Simposter render (logo, text, effects, overlays).
- **Overlays only**: the title is set to Server poster + overlays and the preset's overlays are drawn on the poster.
- **Use as-is and leave alone**: the poster is uploaded unchanged and the title is set to Keep server poster.

Collections are always uploaded as-is. Each linked image is downloaded once and kept, and stays that title's poster: later renders and Overlay Refresh keep using it (the **Imported posters** tab lists them and can remove one). Under **Live files** you can point at a file on the Simposter server, such as one of your Kometa metadata files, or at a link to a file someone shares (a GitHub file or Kometa's `git:` shorthand). It's read again on a schedule and titles that are new or whose link changed are imported. Tick **Ask before applying** to see the new or changed titles first and import them with **Apply**; that's recommended for a file someone else edits.

**Local Assets** lists the posters saved to your output folder, with resend, rename and delete.

**Backup / Restore** downloads the artwork currently on your server (posters, logos, backdrops, square/thumb art) to a folder, so you can put it back later, for example before trying a new preset on your whole library. This is different from the database backup in Settings → Advanced, which saves Simposter's own settings and presets.

**Full backups**, at the top of the page, copy every library at once: posters, season posters, logos, backdrops, square art, thumb art and, with **Include title cards**, every episode's title card. The setup wizard makes the first one (**Before Simposter**); **Back up everything now** makes another. Each copy is a dated folder under `config/backups/full-copies/` that later backups never change (the per-library backup below replaces its files on every run). Open a copy, pick a library and which kinds of art, then **Restore** the titles you tick, **Restore this library** or **Restore everything**. Each file goes back to the item it came from on the same server (a title the server re-added under a new id is found by title and year). Restored posters stop being tracked by Overlay Refresh, so a refresh doesn't draw over them; your library settings still apply the next time a title is sent.

Removing overlays: **Remove overlays** (in the poster editor, or per title and in bulk on Overlay Refresh) puts back a clean copy for Overlay only posters. A poster Simposter designed is drawn again from its source art without overlays, which is Simposter's design, not the poster the server had before; a full backup is how you get that one back. Title cards and thumb art with overlays on the server's own images get their clean copy back when you turn the overlays off.

---

## Presets

![Presets](images/templates-edit.png)

Two words, one rule. A **template** is a kind of image Simposter draws: **Poster**, **Thumb art**, **Title card** or **Collection**. A **preset** is a look you save for one template, such as simposter-main for posters. This page lists your presets grouped by template: every template has a card with its preset count, a line on what that image is and a **New preset** button, and the bar at the top jumps to each one. Collections come in two types: **Kometa** collections have their own presets (the **Collection (Kometa)** group), and **Simposter** collections use your poster presets. Backdrops are sent as they are, so they have no presets. (This page was called Template Manager before v1.9.123; old links to it still work.)

**Thumb art presets** are designed on the 16:9 thumb shape Jellyfin and Emby show, so the logo, text and fades are placed for that shape instead of a poster squeezed into it. Create one with **New preset** on that card: give it a name and pick a poster preset to start from (it begins looking the way that poster preset looks as thumb art today), then open it to change its values and press **Preview** to see it on a title's backdrop. Use them in the Thumb Art editor and in Batch Edit (the list next to **Send thumb art**). Each one picks its backdrop: **Backdrop** in its Image tab is **Textless** (the default), **With text** or **Any**, and its **Fallback** tab says what to do when a title has none of that kind: use the first available backdrop, skip the title, or use a different thumb art preset (for example a textless design for titles with no text backdrop). With **With text**, set the logo to None so the title isn't drawn twice.

**Thumb art designer.** Press **Design** on a thumb art preset (it also opens when you create one) to edit it with a big live preview. Pick a title to preview on (search, or **Random**; movies or shows), and the backdrop and logo under the preview. The tabs on the right (**Backdrop**, **Logo**, **Text**, **Extras**) hold the preset's settings, and the preview follows each change. **Save** updates the preset, **Save as new** keeps the original and makes a copy with your changes, and **Undo changes** goes back to what's saved. The title, backdrop and logo you pick are only for the preview: Batch Edit and the Thumb Art editor pick them per title. The preview shows the logo box and the text box (turn them off with **Boxes**): drag a box to move it, or drag its corner to resize it, and the sliders follow. The preset list also has your poster presets, shown fitted to 16:9. A poster preset can't be changed from the designer: **Save** is off, and **Save as new** keeps your changes as a new thumb art preset. The Thumb Art editor also has **Open designer**, for a thumb art preset or a poster preset.

**Title card presets** draw an episode's title card on the same 16:9 shape. Create one with **New preset** on that card: give it a name and start from the defaults (the episode still, the logo top left, and the episode code and name at the bottom) or from one of your thumb art or title card presets, and the designer opens. It works like the thumb art designer, with a **Season** and **Episode** picker under the preview: the background strip starts with that episode's **still**, then the show's backdrops. The text can use **{episode_title}**, **{episode_code}** (S01E05), **{episode}** (the number), **{season number}** and **{title}** (the show). **Text → Second text box** adds a second block of text with its own text, font, size, weight, color, case, spacing and box, for example the episode name big in the main text and the episode code small in the second; a style you leave empty follows the main text, and both share the shadow and outline. It's off unless you turn it on, and its box shows on the preview as **Text 2**. **Extras → Overlays** adds title card overlays, drawn on every card made with the preset. Use the preset from a show's Title cards section (see [The title window](#the-title-window-movies-and-tv-shows)).

- **Preview** shows a preset on the right. **Preview on** picks what it's shown on (a random movie, show or season, or a movie you pick) and **Another** picks a different one; the preview updates straight away. The first poster preset is shown when the page opens, and the one in the preview is tagged **In preview**.
- **New preset** on a Poster or Collection (Kometa) card makes a copy of one of your presets to change here. To design one from scratch, use **Save As** in the poster editor or the Kometa collection editor.
- **Edit** opens the preset to edit its values by typing and shows it in the preview (**Close** folds it again), without the poster editor: Series/Movie and Season settings, with tabs for Image, Logo, Text, Extras, Fallback and Overlays. The **Overlays** tab sets which overlays the preset draws and in what order.
- **⋯** (More) holds **Rename**, **Duplicate**, **Share as a file** (the preset with its overlays, images and fonts) and **Delete**.
- **Fallback** decides what happens when a title has no logo or no matching poster: keep going, skip it, or switch to another preset. A tag on the preset says it in words, like **No logo: skip**.
- **Export** at the top of the page opens a window where you tick what to export, by kind (**Posters**, **Collection (Kometa)**, **Thumb art**, **Title cards**; **Only these** picks one kind, **Pick some** lists them one by one). **Download** gives you one file, a .zip when overlay images or fonts go with it. Presets you've ticked in the list start ticked.
- **Import** at the top of the page opens a window: **Open file…** takes an exported .json or .zip, or paste JSON in the box. **Import Simposter defaults** brings back the starter presets.

When you change which overlays a preset uses, Simposter offers to refresh the posters already sent with it.

---

## Overlays

![Overlays](images/overlays.png)

Overlays are badges, images and text drawn on top of the poster: 4K, Dolby Vision, the rating, a "NEW SEASON" ribbon. The page starts with a short "How overlays work" guide.

- **Starter overlays**: ready-made overlays (resolution/audio badges, audience rating, Maintainerr "leaving soon"). One click adds them with their images.
- **Import**: a Simposter overlay file, or your Kometa overlay files (beta).
- **New overlay**: build your own.
- **Your images**: images for badges and image layers. Each one says which overlays use it. **Upload images** takes several at once, or drag files onto the box.

![Starter overlays](images/starter-overlays.png)

The overlay editor has the list of layers on the left and a live preview on the right. Preview it with example values, or on a real movie or show from your library.

![Overlay editor](images/overlay-editor.png)

An overlay does nothing until it's added to a preset: tick it in the poster editor (Extras → Overlays) or in Presets, then save the preset. Overlays has two lists: **Poster overlays** go in poster presets, and **Title card overlays** go in title card presets, which can draw them on the server's own title cards ([Overlays on title cards](OVERLAYS.md#overlays-on-title-cards)). The full guide is [Overlays](OVERLAYS.md).

---

## History

![History](images/history.png)

Every poster Simposter made or sent, one row each: a small picture of the poster (hover or click it to see it bigger), the title and year, **What happened** (with the fallback, error or saved file under it), the library, the preset (with its kind under it), the source (Manual, Batch, Webhook, Auto) and **When**. Filter by title, library, template, action, source or server.

The **Retry Queue** tab lists titles waiting for better artwork, for example a textless poster or a logo that doesn't exist yet. They're tried again on a schedule and sent once the result matches your preset.

![Retry Queue](images/history-retry.png)

**Changed Outside Simposter** lists posters, logos and backdrops that were replaced on the server after Simposter sent them (by Kometa, another app or by hand). For each one you can put Simposter's back or keep the server's. Switch to **List** to see one row per title with its servers as tags: tick several titles (or a whole heading) and put back or keep them all at once, or open a row to act on one server. You can also choose what happens automatically: list them, notify you, or put Simposter's back.

---

## Settings

| Tab | Use it to |
|-----|-----------|
| **General** | Theme, posters per page, timezone, library display. |
| **Sources** | TMDb/TVDB/Fanart.tv keys and the MediUX switch. **Use MediUX poster sets** adds MediUX as a source (no account or key needed); its place in the order is set in **Advanced → API Source Priority**, which every poster pick follows (editor, Batch Edit, webhooks, automation). Under it, **Preferred MediUX creators** ranks up to 5 creators: their sets are tried first, and with *Retry until the preset can be met* (Automation) on, a title whose poster came from a lower-ranked creator keeps retrying until your highest-ranked creator available has a set. This only applies when MediUX comes before the source that supplied the poster in the order. An option also keeps retrying titles that have no ranked creator's poster yet, for a set number of days. **Switch followed sets to a higher-ranked creator** lets a followed set give way: when a creator higher in your list than the one a title follows posts a set for it, the nightly check imports that set and follows it instead (up to 100 titles a night, oldest look first, all of them in the weekly full check) and sends a notification. Creators not in your list are never switched to, and a title following one switches as soon as one of your creators has a set. Pieces you stopped or changed by hand, and title cards you picked by hand, stay as they are; pieces the new set doesn't have stay on the old set, or get the show's Batch Edit **Fill with** choice, until the new creator adds them. Sets you import in a title's window stay unless **Sets I imported by hand too** is on (Simposter knows a set was imported by hand only from v1.9.128 on). MediUX first titles already pick by rank and are left to it. Then where audience/critic ratings come from; MDBList, WeTrakr, SIMKL, Floppy, Maintainerr and Seerr; and the **Poster API** switch. |
| **Libraries** | Library groups: which libraries belong together, library default (poster plan, design preset, make posters for new titles), automatic sends (poster, backdrop, thumb art), merge items, poster plan rules, labels to remove |
| **Media Servers** | Add and test Plex, Jellyfin, Emby, Silo, Radarr and Sonarr. Only the servers you have are shown, each on one line: **Edit** opens it. Add more with the **Add a server** buttons (and **+ Radarr** / **+ Sonarr**). Radarr and Sonarr can add and remove Simposter webhooks (one for each library) |
| **Output** | Where saved posters go and how they're named, image format and quality |
| **Performance** | Concurrent renders, overlay cache, **UI animations** (off by default; pages slide in, posters fade in and lift when you point at them, windows grow into place, and things that change show it: a replaced poster glows, a new preview fades in, background jobs slide in and out of the activity tray; takes effect when you press Save and stays off when your computer is set to reduce motion), API rate limits |
| **Automation** | Webhooks and the webhook URL generator, existing-poster handling, retry queue, Plex labels |
| **Notifications** | Discord and Apprise. Discord messages for one title show the poster large, the title and year as the heading, where it was sent, and a colour per source (manual purple, webhook blue, batch gold, auto-generate teal; orange or red when something failed). Webhook and auto-generate messages have a **Why** line: what Radarr, Sonarr or Tautulli reported (movie imported, file upgraded, new episode S02E03, episode file replaced, recently added...), plus for a show the posters it made (for example Season 2 poster). **MediUX Following** messages say what changed for each title (Season 2 poster added, poster updated, title cards added, a new season on your server). Messages that list several titles group them under each title's library, and a MediUX creator shows their place in your ranking, for example **Koltom (#3)**. |
| **Advanced** | Run the setup wizard again, run the Simposter v2 tour again, API source order, database backup and restore |
| **Cleanup** | Clear Simposter's old cache files, compact its database, and run each media server's own maintenance |

Settings only take effect when you click **Save Changes**. A section with unsaved changes is highlighted.

![Media Servers](images/settings-media-servers.png)

![Libraries](images/settings-libraries.png)

Click **Edit** on a library group to see all its settings:

![Library group](images/settings-group-card.png)

The full list of what each setting does is in [Getting Started → Settings reference](GETTING_STARTED.md#settings-reference).

---

## Poster API

![Poster API](images/poster-api.png)

Other apps can request a poster by TMDb id and get the one you pinned, the one already in your library, or a fresh render with your preset. Turn it on in Settings → Sources (**Poster API**), then set a key on the Poster API page and copy the URL. See [Poster API](POSTER_API.md).

---

## Logs

![Logs](images/logs.png)

The application log, with filters for level and category. **Problems** at the top groups repeated warnings and errors from the whole day and explains what to do about common ones. Check here first when something didn't happen.

---

## How-to guides

### Make your first poster

1. Open a library in the sidebar and click a movie.
2. Pick a preset at the top of the editor (for example `simposter-main`).
3. In the **Image** tab, click a different thumbnail if you'd like another background. In the **Logo** tab, pick a logo.
4. Wait for the preview to say *Up to date*.
5. Click **Send to Media Server**.

To keep your changes for other titles, click the save icon next to the preset (changes the preset) or type a name and click **Save As** (new preset).

### Give the whole library the same look

1. Open **Batch Edit** for the library.
2. Pick the preset, tick your servers under **Send to**.
3. **Select All**, then **Process**.

Start with a few titles to check the result. Posters that couldn't get the artwork the preset wants (no textless poster, no logo) go to the [retry queue](#history) if retries are on.

### Get posters automatically for new movies and episodes

1. In **Settings → Libraries**, click **Edit** on a group (it opens in a window with its own **Save Changes**). A section you changed is marked **Not saved yet**, with a dot in the side menu, and the group's card says **Unsaved** until you save. **Done**, Escape or a click outside asks whether to **Save changes**, **Keep editing** or **Discard changes** (back to how the group was saved). The window has a side menu with five sections: **Linked libraries**, **Artwork**, **Rules**, **Server changes** (what happens when art changes on the server, and Plex labels to remove) and **Scan and remove**. The **Artwork** section is the library's artwork plan: one box per piece (Poster, Backdrop, Thumb art, and Title cards for TV). **Auto-send** in a box's corner makes Simposter send that piece automatically when Radarr or Sonarr adds a new title (their webhook tells Simposter straight away). The Poster box's **Auto-send** is only for Simposter design posters: off, new titles keep the server's poster until you make one; MediUX and Keep the server's posters are handled automatically whatever it says. **Also check for new titles when a library scan runs**, under the boxes, makes a library scan send the same artwork for new titles it finds, for a library Radarr or Sonarr doesn't manage or as a backup. Each box says where the piece comes from (**From**) and, for MediUX, what to send **Until then** (until a ranked creator has it). Point at a label for more detail. **Poster**: Simposter design with a preset; MediUX (your ranked creators) with overlays or none, and **While no ranked creator has it** (keep the server's poster, or make it with a preset); or keep the server's poster, with or without overlays. When the poster isn't Simposter design, a smaller **Design preset** box sets the preset for titles a rule or you set to Simposter design. **Season posters** (TV): **Same as the poster** (the default), **Simposter design** with a preset (its season settings; empty uses the design preset), even when the show poster is from MediUX or the server, or **Keep the server's**, so automatic sends never touch them (Batch Edit still sends them when you ask). **Thumb art**: Simposter design (a thumb art preset, or the poster preset fitted to 16:9) or keep the server's; Jellyfin and Emby only, since Silo has no thumb art. **Backdrop**: the first textless backdrop from TMDb; MediUX (your ranked creators), where the best-ranked creator's backdrop is sent and followed and swapped when a higher-ranked creator posts one, with **While no ranked creator has one** sending the TMDb backdrop or keeping the server's; or keep the server's. **Title cards** (TV): Simposter design with a title card preset (a new show gets cards for every episode; later episodes of a show Simposter carded get one too, older ones without a card aren't touched), or keep the server's, with or without the overlays of a title card preset (**Overlays from**) drawn on each episode's own image (see [Overlays on title cards](OVERLAYS.md#overlays-on-title-cards)); or **MediUX** (your ranked creators), where each episode gets the best-ranked creator's card, with **Overlays** (a title card preset's overlays drawn on the creator's cards, or none) and **While no ranked creator has one** (keep the server's image or make it with a preset). MediUX title cards work with any poster choice: with MediUX posters they come from MediUX anyway; with a Simposter design poster, turn on **Auto-send** and new shows and episodes get them, checked daily for a better-ranked creator's card (shows with their own title card choice in a rule are left alone). **Keep pieces from one creator when possible** (when the poster, backdrop or title cards are MediUX): off, each piece comes from the best-ranked creator that has it, so a title can mix creators; on, the creator whose set has the most pieces for the title is used first and the rest are filled by rank. **Fill gaps in followed MediUX sets** (TV): a new season or episode a followed set doesn't have yet gets the design preset's season poster and the title card preset's card until the creator adds theirs. Your existing settings are shown as a plan, and nothing changes until you edit it. **Show the map** (in the Artwork header) lists, for each rule and for every other title, what those titles end up with piece by piece once rules and the Library default are worked out; what a rule sets itself is tagged **rule**. Use it to check a setup before you save. New to the Artwork section? **Walk me through it** (in the Artwork header) asks one question at a time, like the Poster setup guide: where posters come from, what MediUX titles get until a creator has a poster, overlays, season posters, title cards, backdrop and thumb art, what happens when a new title is added, and filling followed sets. It explains how rules and a title's own plan win over the library, ends with what the library will do in plain sentences, and **Use these choices** fills in the Artwork boxes for you. Nothing is saved until **Save Changes**.
2. For posters the moment a file is imported, connect Radarr/Sonarr: the setup wizard can create the webhook for you, or in **Settings → Media Servers** click **Add webhook** under the Radarr or Sonarr's **Webhooks** (**Remove** takes it off again; only Simposter's webhooks are shown). Simposter adds one webhook for each library the Radarr or Sonarr serves, and each title gets its library's design preset. To draw some titles with another preset, add a **Simposter design** rule with that preset for their Radarr/Sonarr tag or Plex label (in the group's **Poster plan rules**). An older webhook with a preset in its address keeps working and keeps drawing with that preset (a matching rule's preset still wins); when you add the per-library webhooks, Simposter offers to remove older ones (with a preset in the address, or the earlier one for every library) so a title isn't drawn twice. If you later change the webhook secret, saving offers to update these webhooks too. You can also copy the URL from **Settings → Automation → Make a webhook URL**. See [Webhooks](WEBHOOKS.md).
3. Each title gets its backdrop and thumb art once, so later webhooks for it (new episodes, plays) don't send them again. Titles set to **Keep server poster** get none of these. Turn **Poster** off to send only the other pieces and leave the poster as it comes.

### Add a 4K or rating badge

1. **Overlays → Starter overlays → Add** next to "MediaInfo - jmxd" (resolution and audio) or "Audience Rating - jmxd".
2. Open a poster in the editor, go to **Extras → Overlays**, tick the overlay and save the preset.
3. Send posters as usual. To update posters you already sent, use **Tools → Overlay Refresh**.

### Keep Plex and Jellyfin the same

Either:
- send to both: link the libraries in one group (Settings → Libraries) and tick both servers when you send, or
- copy one to the other: **Tools → Media Mirror**, source Plex, target Jellyfin, then **Run Now** or a schedule.

### Help page

**Help** at the bottom of the sidebar has quick tips for each way to set up posters, buttons to open the poster setup guide, the page tour and What's new again, and links to report a bug or request a feature on GitHub (the bug form gets your version filled in).

### Poster setup guide

The quickest way to set up automatic posters. Open it any time from **Settings → Libraries → Poster setup guide** or the Help page (the setup wizard covers the same choices, so it no longer opens by itself after setup). For each library it asks: should new titles get a poster automatically (and with which preset), should Radarr/Sonarr tell Simposter the moment a title arrives (webhooks), do you want MediUX posters (and your top 5 creators), MediUX first or your design first, what to do when your preset can't be made yet (no textless poster or logo), and whether MediUX posters get overlays (and which preset). It shows a summary before saving. Everything it sets can be changed later in the places below; titles with a plan set by hand, or matched by a label or tag rule, keep theirs.

### Poster plans

Every title has a **poster plan**: three choices that say what Simposter does with its poster. In the editor it's the **Poster plan** card under the current poster; in Batch Edit, **Set poster plan...**; for a whole library, the group's Edit in Settings → Libraries: **Poster plan** under **Library default** sets the plan of the whole library, and **Poster plan rules** give titles with a Plex label or a Radarr/Sonarr tag another one. A **Simposter design** rule can name its own preset, for example anime-style for titles tagged anime. A **MediUX** rule has **Until then**: what its titles get while none of your ranked creators has the piece (the library's choice, keep the server's, the design preset, or make it with a preset). Example, a mostly Simposter design TV library where shows tagged `mediux` follow MediUX: a Sonarr tag rule `mediux` set to **MediUX (auto pick)** with **Until then: make it with** your preset. A rule's **Other pieces** sets the rest for those titles: season posters, backdrop, thumb art and title cards, each **Same as library** unless you change it (for example: titles tagged kids keep the server's poster but get Simposter design title cards). A rule's own poster plan can be **Same as library** too, so it sets only other pieces. Backdrop, thumb art and title cards also offer **From MediUX**: the piece comes from your ranked creators' sets, is followed, and is upgraded by the daily check, whatever the title's poster plan. While no ranked creator's set has that piece (or that episode's card), the title gets what the library would send for it. MediUX thumb art goes to Jellyfin and Emby only. Title cards From MediUX also pick their **Overlays**: the library's MediUX card overlays, none, or a title card preset's overlays. For example, a rule for the label `Aura-titlecard` with Title cards **From MediUX** gives those shows MediUX title cards while their posters stay as they are.

**When several rules match a title**, they stack piece by piece. Each piece (poster, season posters, backdrop, thumb art, title cards) is decided only by the matching rules that set it; **Same as library** leaves it to the others. If two rules set a piece differently, the hands-off choice wins (**Keep server poster**, **Keep the server's** or **Don't send**); if they still tie (for example **Send it** and **From MediUX**), the higher rule wins (rules are numbered, 1 at the top). A piece no rule sets follows the Library default, and a plan you set by hand on a title beats every rule. So with Aura-style labels you can have one rule per piece Aura handles, and a show with two of the labels gets both. The rules screen shows this: a **How rules work together** list, a row of chips under each rule for the pieces it sets, and a **Try a title** box where you tick the labels or tags a title has and see which rule decides each piece. In the title window, the **Poster plan** card lists each piece, what it gets and which rule (or the Library default, or a choice made by hand) decided it.

- **Poster plan** (library default): Simposter design unless you pick another. A rule that matches a title wins over it, and a plan set by hand in the editor or Batch Edit wins over both. New titles get it as soon as they arrive. Saving it applies it to every title in the library: with MediUX, their posters are sent (as when you set MediUX on many titles by hand). Setting it back to Simposter design returns the titles to Simposter design without a "lost its rule" note.
- Example, shows always from MediUX: set the TV library's **Poster plan** (under **Library default**) to **MediUX**, its **Design preset** to simposter-main, and **If no creator has it yet** to make it with simposter-main. Each show gets your best-ranked creator's poster among the up to 5 you rank in Settings → Sources; a show none of them has gets simposter-main, replaced when one of them posts. A show from your #3 creator moves to #1 or #2 when they post it.
- Example, movies from your design with fallbacks: keep **Every title** on Simposter design, set simposter-main's **If no poster** and **If no logo** to another preset (for example stock-poster), turn on **Retry until the preset can be met** (Automation) and put MediUX first in API Source Priority. A movie with no textless poster or logo gets stock-poster on your best-ranked creator's MediUX poster; it moves to a better creator's poster when one posts, and to simposter-main when a textless poster and logo exist.
- **What's happening now**: when a fallback is in use the card says so, for example "simposter-main can't be made yet (no poster the preset accepts), so its fallback was sent", or "None of your ranked MediUX creators has this yet, so simposter-main was sent", or "Using bob's poster (your #2 creator)".


- **Poster from**:
  - **Simposter design**: Simposter makes it with one of your poster presets (the default).
  - **MediUX (auto pick)**: from your best-ranked MediUX creator, else the library's design preset, and upgraded when a better creator posts it. A title whose set you imported and follow shows **MediUX: (creator)'s set** instead, with or without overlays as you imported it. Picking another source there asks first, then stops following the set for the poster (the poster on your servers stays until the new plan sends one). If you stop following, the card shows **Keep server poster** (with overlays if you imported with them), so the imported poster stays.
  - **Keep server poster**: the poster on the server stays (another app's, or one you uploaded).
- **Overlays**: draw a preset's overlays on that poster. A Simposter design draws the overlays saved in its own preset. For the other sources, **Overlays from** picks the preset: picking one draws its overlays on your servers now, and later redraws (and a followed set's updates) use it.
- **If it changes on the server**: what happens when something else replaces the poster. For a Simposter design it's the library's **If a poster changes on the server** (Settings → Libraries, on each library), or the **Changed outside Simposter** setting in History when the library uses that (the default): list it, tell me, or put ours back; with **Keep server poster + overlays** the overlays are drawn on the new poster; otherwise nothing.
  - Each title can have its own choice: pick it in the card's **If it changes on the server** list. **Library: ...** follows the library's own choice, and **Default: ...** the Changed outside Simposter setting (or, for Server poster + overlays, redraws the overlays). The other choices depend on the plan: **Put our poster back** (a Simposter design, or MediUX from your best creator; you're told when it happens), **Draw the overlays again** (when the plan has overlays) and **Leave it** (listed in History), with **Tell me when it happens** under it for a notification too (shown whenever the title ends up on Leave it, also through the library setting; ticking it saves the choice for this title). Keep server poster has only Leave it.
- **Paused**: when you send a poster by hand to a MediUX title, or to a title following a MediUX set, that poster is kept and the card says **Paused: you sent this by hand**. **Resume plan** goes back to the plan (MediUX sends its poster again; a followed set sends the set's poster and follows it again). **Keep mine** (followed sets) keeps your poster and stops asking.

The Movies and TV Shows grids show a followed set's poster with the MediUX badge, and the **Mode** filter lists it under **MediUX set you picked**.

Older names: Full is **Simposter design**, Overlay only is **Server poster + overlays**, Leave alone is **Keep server poster**, MediUX first (later just MediUX) is **MediUX (auto pick)**, and MediUX first with overlays is **MediUX (auto pick) + overlays**.

### Following MediUX sets

A MediUX creator's set can stay up to date by itself. In the movie editor, pick a MediUX poster (switch MediUX on in Settings → Sources first) and press **Use this set and follow it** under the current poster. Simposter sends the set's poster, logo and backdrop to every server the movie is on, then follows them: when the creator changes one, the new version is sent for you.

- **When it checks**: every night between 4:00 and 5:00 it looks at the sets MediUX says changed that day; every Sunday between 5:00 and 6:00 it reads every set you follow. The exact minute is picked at random once per install, so not every Simposter asks MediUX at the same moment. Nothing is checked while you follow nothing.
- **Your changes win**: send a poster, logo or backdrop yourself (editor, Batch Edit, Poster Import, the Logos or Backdrops pages) and only that piece stops following. For a show, a season you replace stops following on its own.
- **Stop following**: the editor shows *Following <creator>'s set · Stop*. Stop ends following for the poster (and its seasons); the logo and backdrop keep following. **Follow again** in the title window follows a stopped piece again (see [The title window](#the-title-window-movies-and-tv-shows)).
- **If the creator removes a piece**, you keep the last one. If MediUX is down, the check waits until the next night; nothing stops following because of it.
- **Poster plan**: a followed poster counts as Keep server poster for automatic renders (webhooks, auto-generate, retries), so they never replace it.
- **Which servers get what**: square art goes to Plex only, thumb art to Jellyfin and Emby only, and Silo takes the poster, logo and backdrop.
- **Notifications**: one message per check that sent something, switched with *MediUX following* in Settings → Notifications.

- **Title cards for new episodes**: when a followed show gets a new episode, its card from the set is sent as soon as Simposter sees the episode: at the end of a library scan, or a couple of minutes after a Sonarr import or a Tautulli "added" notification (tried again 15 minutes later if the server hasn't picked the file up yet). Otherwise the nightly check sends it. Cards you replaced or stopped following are left alone.
- **Title card notifications**: a card sent for a new episode, or sent again after an upgrade, gets its own notification, for example **Title card for Dig (2026) S01E09 sent**, with the card as a small picture (MediUX following toggles in Settings, Notifications).
- **Title cards after an upgrade**: when Sonarr imports a new file for an episode that already has its card, the server can drop the card, so Simposter sends it again (a couple of minutes after the import, and once more 15 minutes later).

### MediUX (auto pick)

The **MediUX (auto pick)** poster plan, for titles you'd rather take from MediUX than from your own preset (it was called MediUX first). It differs from following a set: following keeps one creator's set for a title, while auto pick takes each piece from whichever ranked creator has it and moves up when a better one posts it. To keep one creator's set for a title, import it in the title's window or with Batch Edit instead. Set it per title (**Poster from** in the editor's Poster plan card, or **Set poster plan...** in Batch Edit) or with a rule on the library group (a Plex label or a Radarr/Sonarr tag). It uses your creator ranking (Settings → Sources):

- **Each piece from your best creator**: the poster, each season poster and each episode's title card come from the highest-ranked creator who has that piece. They can come from different creators: if your #1 has seasons 1 to 3 and your #2 also has season 4, season 4 comes from #2.
- **Then your preset**: a poster or season poster none of your ranked creators has is made with the library's design preset (the poster a Simposter design plan would make). A title card none of them has keeps the server's own image. Creators outside your ranking are never used. Before you rank any creator, each title takes its most popular MediUX set (for title cards, the most popular set that has title cards). Title cards you import yourself from the title window are left alone: auto pick won't replace them with a higher-ranked creator's. Choosing MediUX (auto pick) for the show again hands them back.
- **Upgrades**: when a higher-ranked creator posts a piece later, it replaces what was sent (a poster made with your preset, or a lower-ranked creator's). This is looked at every night after the follow check, after library scans (new seasons and episodes) and when Sonarr or Tautulli reports something new.
- **MediUX (auto pick) + overlays** draws a preset's overlays on the MediUX posters: the preset you picked for the title in the editor (**Use ... overlays** in the MediUX note above the preview), else the library's design preset, else the preset last drawn on the title or last sent with it; the first of those that has overlays. If none has any, the MediUX poster isn't sent and the editor note says so. Template posters look the way the design preset makes them either way.
- **Your changes win**: a poster or season you send yourself is kept and never replaced. Choosing MediUX (auto pick) again takes the whole title back.
- **Automatic renders** (webhooks, auto-generate, retries) skip an auto pick title; they only prompt it to look for new pieces. If MediUX can't be read, nothing falls back to your preset; it tries again later.
- **Switching to another plan** stops following everything MediUX sent, so the new plan applies.
- **Setting it in the editor sends nothing yet**: the preview and note show what would go out, and **Apply MediUX now** sends it. Until then the title waits (automatic runs and the nightly check skip it). Set from Batch Edit or a rule, it starts at once.
- **In the editor**: the preview shows the poster MediUX sends for the title (on a show, for the series or the season you're viewing), with a note naming the creator and their place in your ranking. **Apply MediUX now** sends it straight away instead of waiting for the next run. When none of your ranked creators has the poster, the note says which preset makes it and the preview is your own render. **Preview my own render** switches to the normal editor preview; sending that replaces the poster, and MediUX keeps your poster until you choose MediUX again.

### Let another app own the poster

**Tags in Radarr and Sonarr**: in Settings → Media Servers, tick **Tag the titles Simposter manages** on a Radarr or Sonarr to have Simposter add its own tags to the titles of the library groups linked to it, so you can filter or exclude them in other tools. Radarr gets **simposter** (Simposter manages the poster: a MediUX plan, a MediUX set you picked, or a Simposter design it has sent) and **simposter-overlay** (Simposter draws overlays on it). Sonarr gets **simposter-series** (show poster), **simposter-season** (a season poster), **simposter-titlecards** (title cards follow a MediUX set) and **simposter-overlays** (overlays on the show or a season). The tags are updated after each library scan and come off when Simposter stops managing that piece. **Sync tags now** runs it straight away and **Remove Simposter's tags** takes them all off. Your other tags are never changed, and Simposter's tags aren't offered for poster plan rules.

If Aura or another tool picks your posters, set those titles' **Poster from** to **Keep server poster**, with **Overlays** on (Simposter just adds your overlays) or off (Simposter doesn't touch them). Set it per title in the editor or Batch Edit, or with rules on the library group: a Plex label or a Radarr/Sonarr tag. See [Posters from another app](OVERLAYS.md#posters-from-another-app).


**Boxsets**: a boxset is one creator's artwork for a whole series of titles (for example every Marvel film). Open **Boxsets** under a library in the sidebar. **Boxsets for your movies** (or shows) lists every boxset your titles are in, as a poster gallery: each card says how many of its titles you have and which, with **Applied** on the ones already applied here. Search by boxset, creator or title, or tick **Hide applied**. MediUX can't list boxsets, so the list comes from a scan: press **Scan library** and Simposter checks each title's MediUX sets for the boxset they belong to. The first scan can take a while on a big library (it shows its progress, and you can leave the page); answers are kept, so **Scan again** only checks titles added or not checked for a week. If MediUX stops answering, the scan stops and keeps what it found. You can still paste a MediUX link under **Have a MediUX link?**: a boxset link (mediux.io/boxsets/...) opens it; a collection link (mediux.io/collections/...) lists the boxsets that include that collection. The boxset window shows its titles of that library's kind as a poster gallery with their status (filter: All, Following, Not following, and the titles not in your library). In the bar at the bottom, pick the pieces, then **Apply** (it says **Apply to N movies and follow boxset**, or shows, while **Follow boxset** is ticked): each title in your library gets its artwork from the boxset and follows it. **Stop following** keeps the art but stops the updates. A title that follows a boxset's set shows "Part of boxset ..." in its window. Applying again starts on the overlay preset you used last time. In a movie library the window also lists the boxset's **Collection posters** that match a collection on your servers (by name, or by your matches in Collection matching); **Also send the collection poster** sends them with the apply, and **Send collection posters now** sends them alone. The boxset's own poster is listed first as **Boxset poster**: it goes to a collection named like the boxset (for example **Wizarding World** for "Wizarding World (of Harry Potter) Collection Boxset"), or use **Link** under it to pick any collection, such as one with every film in the boxset. It never takes a collection that one of the boxset's own collection posters already goes to, unless you link it. They aren't followed, so send them again if the creator changes them. Tick **Scan again every week** under the gallery to have Simposter rescan that library weekly and pick up new boxsets and newly added titles.

**Follow boxset** (in the boxset window's bar, on by default when you apply): the boxset's titles that aren't in your library yet get it when they arrive, with the same pieces and overlay preset, and follow their set like the rest. When a new title shows up (after a library scan, or when a webhook or auto-generate reaches it), it gets the boxset's poster instead of a template poster first. The nightly MediUX check also re-reads the boxset, so a set the creator adds later counts too. Titles that were in your library when you applied, but weren't picked, and titles you changed by hand or that follow another creator's set are left alone. If MediUX can't be reached, the title waits and is tried again at the next scan or nightly check. On an applied boxset the box switches it straight away, without applying anything again; **Stop following** also stops it. A notification (the *MediUX following* switches) lists the titles it applied to.

**In Batch Edit**: switch to **Import from MediUX** at the top. It works in three steps: pick the titles in the list (**Select All** for the whole library), check the choices, then press **Import** in the bar at the bottom. The top of the tab shows **What the import will do** in plain sentences. **Walk me through it** (there or in the bar, once titles are picked) asks whose sets you want, which pieces, what to do when a set lacks a piece or a title has no set, and what to do with titles that already follow a set, then shows the same summary; **Use these choices** fills in the choices, and nothing is sent until you press **Import**. **All options** shows every choice as a numbered form, in the walkthrough's order. The choices start on: your creator order only (no most popular fallback; most popular sets when no creators are ranked), every piece, gaps filled for now, titles with no set filled and watched, **The rule's or library's choice** as the fill, and **Start over with these choices**. **Whose sets**:
- **Your creator order**: for each title, the set from your best-ranked creator (Settings → Sources, **Preferred MediUX creators**) that has a ticked piece. With *If none of them has a set, use its most popular set* off, those titles are skipped instead.
- **One creator**: that creator's set for every title. A set picked this way counts as picked by hand, so **Switch followed sets to a higher-ranked creator** leaves it unless **Sets I picked myself too** is on (Batch Edit warns you when that switch would move them). Simposter knows a set was picked this way only from v1.9.128 on.
- **Each title's most popular set**.

**All options** reads top to bottom, one box per question:

1. **Whose sets** (above).
2. **Pieces**: poster, logo, backdrop, square art, thumb art and, for TV, title cards. Each title gets the ones its set has; the poster brings the season posters.
3. **When a set is missing a piece** and 4. **When no set is found for a title**: with **Your creator order**, **Try my other creators first** takes a piece the picked set lacks from the next ranked creator who has it (each piece follows the set it came from), and only what none of them has gets the fill; each result lists what came **From your other creators**. A new season or episode later still gets the main set's fill until a creator adds it. Filling, or trying your other creators, can mix and match: a show can end up with some title cards from the creator and the rest from a preset or another creator, so they won't all look alike; choose **Leave it as the server has it** if every piece should match. **Fill it for now** (3): a show poster, a season on your server the set has no poster for, the backdrop or an episode's title card. **Fill it now and keep looking** (4): a title none of your sources has a set for gets every ticked piece filled, the result says **No set yet: filled with presets, waiting for a creator**, and the follow check looks for a set each day (up to 100 titles a day, all of them in the weekly full check), from the same **Whose sets** choice; the first set found is imported and followed in place of the fillers, and you get a notification. For a show, Simposter also looks right away when a new episode or season arrives (after Sonarr's webhook or a library scan). A title stops waiting when you import a set for it another way or change its poster by hand. 5. **Fill with** has one choice per ticked piece, for both: **Keep the server's**, **The rule's or library's choice** (what the title's rule or library sends while no ranked creator has the piece: the MediUX **While no ranked creator has it** preset for the poster, the **Season posters** choice for seasons, TMDb or the server's for the backdrop, the thumb art choice for thumb art, and the title cards' **While no ranked creator has one** preset for cards), or a preset (TMDb textless for the backdrop, a thumb art preset for thumb art). Thumb art is the wide tile Jellyfin and Emby show in rows; it's sent to Jellyfin and Emby only (and Silo when it takes thumb art as its backdrop), since Plex has none. The backdrop, the wide background, goes to every server. Logo and square art keep the server's. The set stays followed for the gaps: when the creator adds the piece, Simposter sends it in place of the filler (the show poster and season posters with the new-season check, title cards with the new-episode check, a whole missing piece with the daily follow check). Each show keeps its **Fill with** choice for posters and title cards: a season or episode that arrives later, after Sonarr's webhook or a library scan, gets the same fill when the set has nothing for it, ahead of the library's own fallbacks. **Keep the server's** isn't kept, so the library's fallbacks apply as before. Running Batch Edit again replaces the choice, and a show stops using it when it no longer follows a set or waits for one.
6. **Titles that already have MediUX artwork**: **Start over with these choices**, **Give them the new set where it has pieces** or **Leave titles that follow a set as they are**, explained below. **Include titles on MediUX (auto pick)** is off by default: those titles already get each piece from your best-ranked creator, so they're left alone and listed as such (boxsets aren't affected). Tick it to give them a followed set too. Pieces you stopped following or replaced by hand (a season poster you changed, a title card you made in the Title cards tab) are kept, and each result counts them, unless you **Start over**. **Leave titles that follow a set as they are** leaves titles you've already set up alone, so you can run it over a whole library again later to fill in new titles; titles already filled and waiting for a set are left alone too. **Give them the new set** replaces their followed pieces where it has them. A gap that follows another creator's set is left alone, unless you tick **Also replace pieces from creators not in your ranking** (with **Your creator order**, a fill ticked and *use its most popular set* off, since that could pick them again): a gap that follows a creator who isn't in your ranking, say one a most popular set pick left behind, stops following them and gets the fill, then waits for your creators like the other fillers. With **Leave them** chosen, a title that only follows such creators is no longer skipped. Title cards you picked by hand in the title window, and pieces from the set just imported, are kept. **Start over with these choices** (needs a fill in 3 or 4) goes further, for any source: each title gets its set and your Fill with choices as if nothing was sent before. Pieces that follow any other set, earlier fillers and title cards Simposter made before (say with an older title card preset) are replaced, and the fillers wait for the creator like any other. It's how to resend a new title card preset to many shows as placeholders until MediUX has their cards. Only title cards you picked by hand in a title's window are kept; pieces you stopped or replaced by hand get the new choices too. While it's on, the replace option is hidden, and each result lists what was **Started over**.
7. **Overlays** (shown when Poster or Title cards is ticked): **Posters: draw overlays from** a poster preset, as in the title window, and **Title cards** (each show's own choice, none, or a title card preset's overlays).

Press **Import** in the bar at the bottom: progress shows in the bar and at the top of the tab (**See results** takes you there), then each title with the creator and pieces it got, what was **Replaced**, what was **Filled**, what is **Waiting for** the creator, what was **Left as is**, and any error in red, or why it was skipped.
