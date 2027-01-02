# The interface and the title window

A quick tour of what you see when Simposter opens: the top bar, the sidebar and each library's grid.

## The layout

<div class="sp-tour">
<img src="../images/movies.png" alt="Simposter's library grid, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:20.5%;--y:3%">1<span class="sp-tip"><strong>Top bar</strong>The version, and a status pill for each media server: green means Simposter can reach it. <a href="#the-layout">More</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:79.5%;--y:3%">2<span class="sp-tip"><strong>Search</strong>Finds any movie, show or collection. Pick a result and choose what to edit: poster, logo, backdrop or square art.</span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:11.5%;--y:12%">3<span class="sp-tip"><strong>Your libraries</strong>One entry per library group, each with its own pages under it: Batch Edit, Collections, Tools and more. <a href="../servers/index.html#library-groups">Library groups</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:9%;--y:42.7%">4<span class="sp-tip"><strong>Workspace</strong>Designs (your saved looks), Overlays (badges), the Poster API and History. <a href="presets.html">Designs</a></span></span>
<span class="sp-pin sp-tip-right sp-tip-up" role="button" tabindex="0" aria-expanded="false" style="--x:8.5%;--y:87.7%">5<span class="sp-tip"><strong>Settings, Logs and Help</strong>Settings has a tab for everything; Logs groups the day's problems at the top. <a href="../reference/settings.html">Settings</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:43.5%;--y:11.1%">6<span class="sp-tip"><strong>Show</strong>The poster grid, or one kind of artwork at a time: Logos, Backdrops, Square Art, Thumb Art. <a href="artwork.html">Artwork types</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:64%;--y:11.1%">7<span class="sp-tip"><strong>Sort and filter</strong>Sort, Order, Label and Mode (the title's poster plan) narrow what's shown; Generated shows only titles Simposter made a poster for. <a href="#library-grid">Library grid</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:87.8%;--y:11.1%">8<span class="sp-tip"><strong>Show posters from</strong>When a title is on more than one server, which server's poster its card shows. <a href="../servers/index.html#merged-browsing">Merged browsing</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:19%;--y:54%">9<span class="sp-tip"><strong>A title's card</strong>The small icons say which servers have it. Click the card to open its title window. <a href="title-window.html">The title window</a></span></span>
</div>
<p class="sp-tour-hint">Select a numbered dot to see what that part does. The same notes are listed under the picture.</p>

??? note "The numbered points"
    1. **Top bar.** The version, and a status pill for each media server: green means Simposter can reach it. [More](#the-layout)
    2. **Search.** Finds any movie, show or collection. Pick a result and choose what to edit: poster, logo, backdrop or square art.
    3. **Your libraries.** One entry per library group, each with its own pages under it: Batch Edit, Collections, Tools and more. [Library groups](../servers/index.md#library-groups)
    4. **Workspace.** Designs (your saved looks), Overlays (badges), the Poster API and History. [Designs](presets.md)
    5. **Settings, Logs and Help.** Settings has a tab for everything; Logs groups the day's problems at the top. [Settings](../reference/settings.md)
    6. **Show.** The poster grid, or one kind of artwork at a time: Logos, Backdrops, Square Art, Thumb Art. [Artwork types](artwork.md)
    7. **Sort and filter.** Sort, Order, Label and Mode (the title's poster plan) narrow what's shown; Generated shows only titles Simposter made a poster for. [Library grid](#library-grid)
    8. **Show posters from.** When a title is on more than one server, which server's poster its card shows. [Merged browsing](../servers/index.md#merged-browsing)
    9. **A title's card.** The small icons say which servers have it. Click the card to open its title window. [The title window](#the-title-window)


- **Top bar**: the version, a status pill for each media server (green = reachable), and a search box that finds any movie, show or collection. Picking a search result asks what you want to edit: poster, logo, backdrop or square art.
- **Menu**: Home, Movies, TV Shows, **Designs** (how posters look), **Overlays** (badges a design can use) and History, with Settings, System, Logs and Help at the bottom. The arrow under them narrows the menu.
- **Home**: your newest posters as a big picture, what needs you, rows of posters, title cards and new titles, and a card for each library. With **UI animations** on (Settings → General), the rows slide by themselves and stop while you point at them. **Stop sliding** at the top turns that off.
- **Library pages**: pick the library at the top, then a tab: Titles, Collections, Other art, MediUX import, Batch Edit, Overlay check, Media Mirror, or Files and backup.
- **Corners**, next to a poster preview (only with a Silo server): Silo rounds the corners of posters, more on a phone than on a computer. Pick one to see what it cuts off. Only the preview changes; the poster is sent as it is.
- **Activity** pill, bottom right: shows whenever something runs in the background, with a ring that fills as the job progresses. It stays on whatever page you go to.
    - Jobs it tracks: a MediUX set or batch import, title cards, a Kometa YML import, Batch Edit, Poster Import, Overlay Refresh, Media Mirror, the boxset scan, the follow check.
    - Click it for the list of jobs, each with its progress and how it ended. Finished jobs drop off after about 30 seconds, or close them with the x.
    - A running Batch Edit has a **Stop** button there.
- **Show** switch at the top of a library: **Posters** (the grid) or one artwork type: **Logos**, **Backdrops**, **Square Art**, **Thumb Art**. These replace the old Artwork menu entry.

A *library group* is one library as Simposter sees it, even when it's on more than one server (Plex "Movies" plus Jellyfin "Movies"). See [Media Servers](../servers/index.md#library-groups).

## Library grid

Every library group opens on a grid of its posters (the screenshot above).

![TV Shows grid](../images/tv-shows.png)

- **Sort / Order / Label / Mode** (the title's poster plan): narrow down what's shown. "Generated" shows only titles Simposter has made a poster for.
- **View: Posters / List**: **List** shows one row per title instead of the posters (see [List view](#list-view) below).
- **Show posters from**: when a title is on more than one server, which server's poster the card shows.
- **More** (right of the filters): **Reload list** loads the library list again; **Re-download posters on this page** fetches the posters shown on this page from the server again.
- The small icons under each card show which servers have the title (Plex, Jellyfin, Emby, Silo). A **Changed** badge means the poster was changed on the server after Simposter sent it (see [History](history.md)).
- Cards Simposter has made a poster for have a resend arrow: it sends that poster again, without rendering, to the servers you pick.
- Click a card to open the editor (collections), or the [title window](#the-title-window) (movies and TV shows).

### List view

**List** shows one row per title, with a small poster thumbnail (where the Posters view has already loaded it), from what Simposter has on record.

| Column | What it shows |
|---|---|
| **Poster** | MediUX set or MediUX with the creator, Simposter design with its design, sent by hand, or the server's own. A poster sent by hand that the plan will replace shows a badge (see below) |
| **Poster plan** | The plan, with where it comes from: **rule 3**, **set by hand** or **library default**. Click it to change the plan right there (see below). A poster that follows a MediUX set shows **Follows the MediUX set**, because the follow keeps it current, with the stored plan under it: that one only applies if you stop following. (Importing a set stores Don't touch so the poster stays put then.) |
| **Title cards** (TV) | Where they came from and how many episodes have one Simposter sent |
| **Overlays** | One line per piece: **Poster**, and for TV **Seasons** and **Title cards**, each with the overlay design drawn on it (and how many seasons or episodes), or **none**. **none yet** in amber means the plan adds overlays to the poster but none are drawn on it yet |
| **Rules** | The rule that decides the plan, such as **3 Plan: Aura-poster** (or, when no rule sets the plan, the first rule that sets a piece). **+N** opens every rule the title matches with what each one decides here, for example **Season posters** or **nothing here (another rule wins)**. The same list shows when you point at the cell |

- **Chip colours** show where each poster or title card came from: purple MediUX, your accent colour for a Simposter design, amber sent by hand, grey the server's own (the key is above the table). A dash means nothing on record.
- **Sort** by clicking a column heading (the header stays at the top as you scroll).
- **Filter** (the Posters view's **Mode** menu, which in List view also has the list's own choices) lists titles by poster plan or by what Simposter last sent, for example only MediUX + overlays, server posters with overlays, posters sent by hand or shows with no title cards sent. Label and search still apply.
- **Overlays menu** (above the table): titles with a given overlay design on any piece, titles with no overlays at all, or titles whose plan adds overlays that aren't drawn yet.
- **Filters above the table**, each with a count. Pick one and a line under it says what it means:
    - **Needs a look**: posters you sent by hand that the plan can replace (**Keep mine**), or posters missing their overlays (**Fix**).
    - **Waiting for MediUX**: none of your MediUX creators has a poster for it yet. It gets one when it is posted.
    - **Waiting for art**: it uses your fallback until better art is out, such as a textless poster or a logo. Simposter keeps checking.
- **Should have overlays, doesn't**: a title whose plan wants overlays but whose poster has none shows the reason, with **Fix** (sends it again with its overlays, after one confirm) and **This is fine** (stops flagging it while its plan stays the same). Both also work on ticked titles. See [A title that should have overlays but doesn't](poster-plans.md#missing-overlays).
- **Click a row** to open the title window.

#### Changing plans from the list

- **One title**: press **Plan** and pick another. A window opens with **From**, **Overlays** and **If missing** and says what will be sent; nothing changes until you press its button. **Back to rules** forgets a plan set by hand, so the library rules and default decide again.
- **Many titles**: tick their boxes (the box in the heading ticks every title shown), then use **Set plan** in the bar at the bottom. The same window opens for all of them, and lists what changes, what stays and what is skipped for the choices you make. **Clear** unticks them.
- Picking a MediUX plan starts MediUX on those titles, as it does in Batch Edit and the editor: posters you sent by hand earlier are replaced.

#### Posters sent by hand that the plan replaces

- **Will be replaced** (red): the plan is MediUX, so MediUX's poster goes out over the one you sent. This happens when a rule (a label or tag) or a plan you pick moves a title into MediUX after you sent its poster by hand. A poster you send by hand while the title is already on MediUX is kept, and shows **Kept by hand**.
- **Can be replaced** (amber): the plan is Simposter design, so the next automatic send (a new download, an upgrade or a label change) puts the design back. It only shows when the library or the rule has a design to send and you sent a different one.
- **Keep mine** keeps your poster, whatever the plan, and its overlays keep updating. Season posters and title cards still follow the plan. **Resume plan** on the title's page undoes it, and so does picking a plan. To stop everything for a title, overlays included, set its plan to **Don't touch**. With titles ticked, **Keep mine (N)** in the bottom bar does the same for each ticked title with a badge.

A poster changed on the server outside Simposter still shows what Simposter last sent (the **Changed** badge in the Posters view tells you).

## The title window

Clicking a movie or TV show opens a large window in two parts:

| Left: **On your server** | Right: **MediUX sets** |
|---|---|
| Every piece of its artwork at its real shape: **Poster, Backdrop, Logo, Square art, Thumb art** | Creators' sets for this title, to preview and import |

![The title window](../images/title-window.png)

### On your server

Each piece shows what's on the server now and a tag:

- **Following <creator>**: it follows a MediUX set and updates itself (see [Following MediUX sets](mediux.md#following-mediux-sets)).
- **Your own**: you made or picked it, or it never followed a set.
- **Removed by the creator**: the creator took it out of the set; you keep the last one.
- A piece no server in the group can take says why, for example "Square art is Plex only".

On the **Poster** tab, the **Poster plan** box is where you change this title's poster: pick **From**, **Overlays** and **If missing**, then press **Change and send**. Nothing is saved or sent before that, and **Cancel** puts it back. **Open in designer** opens the poster editor full screen (**Back** returns to the title); sending from there stops the poster following. **Send poster now** (or **Preview and send**) sends the poster the title's plan makes, also when the group's Auto-send is off. With a Simposter design only the poster goes out; on a MediUX plan it is whatever that plan takes from MediUX.

The **Backdrop**, **Logo**, **Square art** and **Thumb art** tabs show each server's current one side by side at the top, with a box to tick for every server that should get the next one. Below are the ones you can use: MediUX's, one made with a design (square and thumb art), and everything your artwork sources have. Pick one, or upload your own, and press **Send**. Nothing is sent before that. On square and thumb art, **More options** opens the full editor.

### Collection and boxsets

For a movie in a collection, **Collection** (under the pieces):

- names the collection with a link to it on MediUX, for example *Part of Iron Man Collection on MediUX*;
- lists its **boxsets**: a creator's artwork for every title in the series;
- **Open boxset** opens one on the [Boxsets](mediux.md#boxsets) page, where you see every title in it and apply it to all of them at once.

### MediUX sets

**MediUX sets for this movie** are one creator's artwork for this title only.

#### Reading the list

- Each set shows as its poster, with its backdrop and logo inset in the corner and the pieces it has listed below.
- **Order**: sets you follow first (marked **Following**), then your preferred creators in rank order (**Preferred #1** and so on, from Settings → Artwork sources), then the rest, most popular first.
- **Filter** by creator or set name, or with the **Has** chips (for example only sets with a backdrop).
- A set that comes from a boxset is tagged **In** *boxset name*. Importing it here changes this title only; the bar at the bottom links the boxset if you want the whole series.

#### Preview a set: After import

Clicking a set switches the left side to **After import**. Each piece shows what that set would put on your server, with what's there now in the corner. Use **On your server** to switch back.

| A piece says | Meaning |
|---|---|
| **Import + follow** (outlined) | Will be imported and followed |
| **Not ticked, stays** | You unticked it; the server keeps its own |
| **Not in set, stays** | The set doesn't have it |
| **Follow when added** | Ticked although the set lacks it: when the creator adds it, Simposter sends and follows it (On your server shows **Waiting for** *creator* until then) |

- Click a piece to tick or untick it.
- For a show whose set has no title cards yet, tick **Get them when** *creator* **adds them** to wait for those.
- For a show, the set's season posters are listed under the pieces; they come with the poster.

#### Import + follow

1. Tick the pieces you want and pick a set.
2. In the bar at the bottom, tick **Overlays** to draw a poster design's overlays on the set's poster, and pick the design next to it (for example simposter-main or stock-poster).
3. Press **Import + follow**.

| Bar option | Details |
|---|---|
| **Overlays** | Starts ticked when the title already follows a set with overlays. The list starts on the library's **design** (Settings → Library groups) and shows only poster designs: Collection (Kometa) designs such as Plex-Requests make collection posters, so they aren't listed. A design with no overlays is shown but can't be picked. The overlays are drawn again with the same design whenever the set's poster updates; the other pieces go as they are. Batch Edit's MediUX apply and the boxset window have the same picker. |
| **Title cards** (shows, when the set has them) | Ticked by default: imports the cards ticked under Title cards in the same click, with progress shown there. |

**After the import**, the pieces follow the set: when the creator updates one, Simposter sends it again, and changing one by hand stops that piece following. Pieces you didn't tick aren't touched or followed. **Stop following ticked** (next to the On your server heading) stops the ticked pieces.

### TV shows and season posters

- **The poster**: clicking it closes the window and opens the TV editor as before.
- **Season posters** come with a set's poster. The window lists each season's tag under **Season posters**, with **Stop** for one season and **Follow again** for a season you stopped (it sends that season's poster from the set and follows it again; the rest of the show is left alone).
- **A season your server doesn't have yet** gets its poster from the set as soon as it arrives (after a library scan, or a Sonarr or Tautulli message), the same way new episodes get their title cards.
- **Stop following ticked** on the poster stops the series and every season.
- **Follow** *creator* **again**, under a piece you stopped following or changed by hand, does the same for that piece.

### Title cards

TV shows have a **Title cards** section under the pieces, one season at a time, where you can import a MediUX set's cards, make your own with a title card design, or edit one episode's card by hand. It's all explained in [Title cards](title-cards.md).

### Opening the editor directly

If you open a movie or show with `?edit=<id>` in the address, or from search or History, the poster editor opens directly as before.

## Logs and help

Where to look when something didn't happen, and where to get help inside the app.

### Logs

![Logs](../images/logs.png)

The application log, with filters for level and category. **Problems** at the top groups repeated warnings and errors from the whole day and explains what to do about common ones. Check here first when something didn't happen.

- **Category** has one name per service and feature: `PLEX`, `JELLYFIN`, `EMBY`, `SILO`, `SONARR`, `RADARR`, `TMDB`, `OVERLAY`, `TITLE_CARDS`, `SCAN`, `DB` and so on. A line about one server also says which one, as in `[SILO] [silo-1a2b3c4d] Sent poster to Silo: …`. Log days written before 2.2.0-beta.32 get the same categories on this page.
- **Level** → **Warnings and errors** shows only the problems.
- **Level** in the log settings (DEBUG, INFO, WARNING, ERROR) takes effect as soon as you save it. A `LOG_LEVEL` set in the container wins over it. At INFO each poster or title card gets one line saying what was drawn and one line per server it was sent to, with how long the send took; DEBUG adds the data the overlay rules saw and why the rest wasn't drawn.

**Download** (next to Refresh) saves the log so you can send it from whatever device you're on, phone included, without opening the log folder:

- **Today** or **This day** saves the day you're looking at as `simposter-2026-12-28.log`.
- **All days** saves every day Simposter keeps (Max Backups) as one `simposter-logs-<date>.zip`.

API keys, tokens, passwords, webhook secrets and the login cookie are hidden in the downloaded copy, so it's safe to attach to a bug report. With the login on, the download needs the login like every other page.

#### Debug package

**Debug package** (next to Download) makes one `simposter-debug-<date>.zip` to attach when you ask for help. Press **Make debug package**; a large database takes about half a minute, then **Download** appears. It holds:

- `simposter-cleaned.db`: a copy of the database with private details taken out,
- `logs/`: today's and the day before's log (each cut to its last 10 MB), cleaned the same way,
- `info.json`: Simposter's version, the size of each database table and of each cache folder,
- `README.txt`: what's in it and what was taken out.

Taken out of the database and the logs:

- API keys, tokens, passwords, secrets, webhook secrets and list sign-ins,
- server addresses (media servers, Radarr/Sonarr, Seerr, Maintainerr and any other saved address), IP addresses, home network names (`.local`, `.lan`, `plex.direct`…) and web addresses of sites that aren't public artwork or list sites,
- e-mail addresses, the login's username, Seerr usernames and avatars, the owner part of MDBList list addresses,
- the folders of media files and save locations (the file name stays),
- any setting that isn't on Simposter's list of known safe settings (its true/false and number values stay), so a setting added later that holds a secret is left out by default.

The image fingerprints and the saved MediUX answers are left empty to keep the file small. Titles, ids, library and server names, designs, overlays, plans and the history stay. The database opens in any SQLite viewer (for example DB Browser for SQLite) if you want to look through it first. The package is kept for an hour in the `debug-package` folder of the config folder and replaced when you make a new one.

### Help page

**Help** at the bottom of the sidebar has quick tips for each way to set up posters, buttons to open the poster setup guide, the page tour and What's new again, a **Docs** button that opens this site, and links to report a bug or request a feature on GitHub (the bug form gets your version filled in).

![Help page](../images/help.png)
