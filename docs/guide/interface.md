# The interface and the title page

What each page is for, and where to find things. New in v2.3: a shorter menu, a Home page, and a page of its own for every title. Coming from an older version? See [Where things moved](../getting-started/install.md#where-things-moved).

## The layout

<div class="sp-tour">
<img src="../images/movies.png" alt="Simposter's Movies page, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:17%;--y:3.5%">1<span class="sp-tip"><strong>Version</strong>The version you run. It says so here when a newer one is out. <a href="../getting-started/install.html#update">Updates</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:70%;--y:3.5%">2<span class="sp-tip"><strong>Search</strong>Finds any movie, show or collection in any library. Press <kbd>/</kbd> from any page.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:97.5%;--y:8.5%">3<span class="sp-tip"><strong>Your servers</strong>One pill per media server. Green means Simposter can reach it. <a href="../servers/index.html">Media servers</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:11%;--y:16.2%">4<span class="sp-tip"><strong>Movies and TV Shows</strong>Each opens the library you looked at last. With more than one library, pick it at the top of the page. <a href="../servers/index.html#library-groups">Library groups</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:11%;--y:27.8%">5<span class="sp-tip"><strong>Designs and Overlays</strong>Designs are how your posters look. Overlays are the badges a design can use. <a href="presets.html">Designs</a></span></span>
<span class="sp-pin sp-tip-right sp-tip-up" role="button" tabindex="0" aria-expanded="false" style="--x:11%;--y:79%">6<span class="sp-tip"><strong>Settings, System, Logs and Help</strong>System has schedules, storage, backups and updates. <a href="#the-system-page">The System page</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:60.5%;--y:11.5%">7<span class="sp-tip"><strong>Tabs</strong>Everything about this library: collections, other art, MediUX, Batch Edit, Media Mirror and, under More, Overlay check and Files and backup. <a href="#library-pages">Library pages</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:56.5%;--y:20.8%">8<span class="sp-tip"><strong>Library settings</strong>What every title in this library gets by default. <a href="poster-plans.html">Poster plans</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:79.2%;--y:29.8%">9<span class="sp-tip"><strong>Filters and Select</strong>Filters narrows the list. Select ticks several titles at once. <a href="#many-titles-at-once">Many titles at once</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:91%;--y:29.8%">10<span class="sp-tip"><strong>Posters or List</strong>List shows each title's plan and what was sent, one row per title. <a href="#list-view">List view</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:20.5%;--y:45%">11<span class="sp-tip"><strong>A title</strong>The small icons under it say which servers have it. Click it to open its page. <a href="#the-title-window">The title page</a></span></span>
</div>
<p class="sp-tour-hint">Select a numbered dot to see what that part does. The same notes are listed under the picture.</p>

??? note "The numbered points"
    1. **Version.** The version you run. It says so here when a newer one is out. [Updates](../getting-started/install.md#update)
    2. **Search.** Finds any movie, show or collection in any library. Press <kbd>/</kbd> from any page.
    3. **Your servers.** One pill per media server. Green means Simposter can reach it. [Media servers](../servers/index.md)
    4. **Movies and TV Shows.** Each opens the library you looked at last. With more than one library, pick it at the top of the page. [Library groups](../servers/index.md#library-groups)
    5. **Designs and Overlays.** Designs are how your posters look. Overlays are the badges a design can use. [Designs](presets.md)
    6. **Settings, System, Logs and Help.** System has schedules, storage, backups and updates. [The System page](#the-system-page)
    7. **Tabs.** Everything about this library: collections, other art, MediUX, Batch Edit, Media Mirror and, under More, Overlay check and Files and backup. [Library pages](#library-pages)
    8. **Library settings.** What every title in this library gets by default. [Poster plans](poster-plans.md)
    9. **Filters and Select.** Filters narrows the list. Select ticks several titles at once. [Many titles at once](#many-titles-at-once)
    10. **Posters or List.** List shows each title's plan and what was sent, one row per title. [List view](#list-view)
    11. **A title.** The small icons under it say which servers have it. Click it to open its page. [The title page](#the-title-window)

| In the menu | What it's for |
|---|---|
| **Home** | What needs you, and what Simposter did lately |
| **Movies**, **TV Shows** | Your libraries |
| **Designs** | How posters, title cards and other art look ([Designs](presets.md)) |
| **Overlays** | Badges a design can use ([Overlays](../overlays/index.md)) |
| **History** | What was made, what is waiting and what changed ([History](history.md)) |
| **Settings** | Servers, libraries and keys ([Settings](../reference/settings.md)) |
| **System** | Health, schedules, storage, backups, updates and the Poster API |
| **Logs**, **Help** | [Logs and help](#logs-and-help) |

- The arrow under the menu makes it narrow. On a phone the menu opens with the button at the top left.
- A small box at the bottom right shows what runs in the background, with its progress. It stays when you change page. Click it for the list; a running Batch Edit has a **Stop** button there.

## Home

![Home](../images/home.png)

- **The big picture** steps through your newest posters. **Open title** goes to that title.
- **Needs you** lists only what you have to do something about. It's gone when there is nothing.
- **The numbers** open the matching list, for example the titles waiting for art.
- Below are your latest posters and title cards, new titles, a card for each library, the last 7 days and what runs next.
- With **UI animations** on (Settings → General), the rows slide by themselves and stop while you point at them. **Stop sliding** turns that off.

## Library pages

Movies and TV Shows have the same tabs:

| Tab | What you do there |
|---|---|
| **Titles** | Browse, open a title, or select many |
| **Collections** | Make [collection posters](artwork.md#collections) |
| **Other art** | [Logos, backdrops, square art and thumb art](artwork.md) |
| **MediUX import** | Apply a [boxset](mediux.md#boxsets) to the whole series |
| **Batch Edit** | Make [many posters once](batch-edit.md) |
| **Media Mirror** | Copy [one server's art to another](../servers/index.md#media-mirror) |
| **More → Overlay check** | Redraw posters whose [overlays are out of date](../overlays/other-artwork.md#overlay-refresh) |
| **More → Files and backup** | [Poster Import, Local Assets, Backup and restore](history.md#backup-restore) |

A *library group* is one library as Simposter sees it, even when it's on more than one server (Plex "Movies" plus Jellyfin "Movies"). See [Library groups](../servers/index.md#library-groups).

### Library grid

- **The buttons at the top left** show titles that need something, each with a count: **Needs a look**, **Waiting for MediUX**, **Waiting for art**, **Don't touch**. Pick one and a line under it says what it means.
- **Sort** and **Filters**: label, poster plan, what was last sent, overlays, **Poster generated** (only titles Simposter made a poster for) and **Posters from** (whose poster the cards show when a title is on several servers).
- **Jump to letter** appears at the side when you sort by title.
- **More**: the poster size, **Reload list**, and **Re-download posters on this page**.
- **On a card**: icons for the servers that have the title, and a badge for a plan that isn't the usual one. **Changed** means the poster was changed on the server after Simposter sent it ([Changed on server](history.md#changed-outside-simposter)).

### Many titles at once

![Three movies selected](../images/movies-select.png)

1. Press **Select** (or <kbd>S</kbd>) and click the titles. **Select all** takes every title the filters show.
2. In the bar at the bottom, pick a plan under **Set plan**, or leave it to keep each title's own.
3. Press **Preview and send**. You see what changes for which titles before anything goes out.

**Check overlays** redraws only the ticked titles whose overlays are out of date. To make posters once without changing any plan, use [Batch Edit](batch-edit.md).

### List view

![List view with the Plan menu open](../images/movies-list.png)

**List** shows one row per title. **More columns** adds the last three.

| Column | What it shows |
|---|---|
| **Poster plan** | The plan, with where it comes from under it: **Library default**, **Tag rule 1** or **Set by hand**. A poster that follows a MediUX set says so, because the follow keeps it current |
| **Title cards** (TV) | Where they came from and how many episodes have one Simposter sent |
| **Servers** | Which servers have the title |
| **Status** | **No issues**, or what is going on: waiting, don't touch, missing overlays |
| **Poster on record** | What Simposter last sent: a MediUX creator, a design, sent by hand, or the server's own |
| **Overlays** | The design whose overlays are on the poster, and for TV on the seasons and title cards. **none yet** in amber means the plan adds overlays that aren't drawn yet |
| **Rules** | The tag rule that decides the plan. **+N** opens every rule the title matches and what each one decides |

- **Sort** by clicking a column heading. **Click a row** to open the title.
- **Needs a look** lists posters you sent by hand that the plan can replace (**Keep mine**) and posters missing their overlays (**Fix**).
- **Should have overlays, doesn't**: **Fix** sends the poster again with its overlays, after one confirm. **This is fine** stops flagging it while its plan stays the same. Both also work on ticked titles. See [A title that should have overlays but doesn't](poster-plans.md#missing-overlays).

#### Changing plans from the list

- **One title**: press **Plan** and pick another. A window opens with **From**, **Overlays** and **If missing** and says what will be sent; nothing changes until you press its button. **Back to rules** forgets a plan set by hand, so the library rules and default decide again.
- **Many titles**: tick their boxes (the box in the heading ticks every title shown), then use **Set plan** in the bar at the bottom. The same window opens for all of them, and lists what changes, what stays and what is skipped.
- Picking a MediUX plan starts MediUX on those titles: posters you sent by hand earlier are replaced.

#### Posters sent by hand that the plan replaces

- **Will be replaced** (red): the plan is MediUX, so MediUX's poster goes out over the one you sent. This happens when a rule (a label or tag) or a plan you pick moves a title into MediUX after you sent its poster by hand. A poster you send by hand while the title is already on MediUX is kept, and shows **Kept by hand**.
- **Can be replaced** (amber): the plan is Simposter design, so the next automatic send (a new download, an upgrade or a label change) puts the design back. It only shows when the library or the rule has a design to send and you sent a different one.
- **Keep mine** keeps your poster, whatever the plan, and its overlays keep updating. Season posters and title cards still follow the plan. **Resume plan** on the title's page undoes it, and so does picking a plan. To stop everything for a title, overlays included, set its plan to **Don't touch**. With titles ticked, **Keep mine (N)** in the bottom bar does the same for each ticked title with a badge.

A poster changed on the server outside Simposter still shows what Simposter last sent (the **Changed** badge tells you).

## The title page {#the-title-window}

Click a movie or show to open its page. Nothing on it is sent until you press a button that says so.

<div class="sp-tour">
<img src="../images/title-window.png" alt="A movie's title page, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:39%;--y:14.6%">1<span class="sp-tip"><strong>Title page</strong>Every title has its own address, so you can bookmark it. Esc goes back to the list.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:99%;--y:10.9%">2<span class="sp-tip"><strong>Previous and Next</strong>The next title in the list you came from. The arrow keys do the same.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:73%;--y:18.2%">3<span class="sp-tip"><strong>Open in designer</strong>Change the art, logo, text or design of this one poster. <a href="poster-editor.html">The poster designer</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:93.3%;--y:18.2%">4<span class="sp-tip"><strong>Send poster now</strong>Makes the poster this title's plan asks for and sends it.</span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:56%;--y:22.8%">5<span class="sp-tip"><strong>Tabs</strong>One tab for each kind of art the title can have, and MediUX import. <a href="#other-art-on-a-title">Other art on a title</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:38.4%;--y:29.4%">6<span class="sp-tip"><strong>Which server</strong>Whose poster you see. Only the picture changes.</span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:80.5%;--y:37.7%">7<span class="sp-tip"><strong>Poster plan</strong>Where this title's poster comes from. Change it here for this title only. <a href="poster-plans.html#poster-plans">Poster plans</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:58.5%;--y:58.6%">8<span class="sp-tip"><strong>All pieces</strong>What decides each kind of art on this title: a rule, the library or you.</span></span>
<span class="sp-pin sp-tip-up" role="button" tabindex="0" aria-expanded="false" style="--x:55.5%;--y:69%">9<span class="sp-tip"><strong>What your overlays see</strong>The values Simposter read for this title, and which overlays draw with them. <a href="../overlays/index.html#check-a-title">Check a title</a></span></span>
</div>
<p class="sp-tour-hint">Select a numbered dot to see what that part does. The same notes are listed under the picture.</p>

??? note "The numbered points"
    1. **Title page.** Every title has its own address, so you can bookmark it. Esc goes back to the list.
    2. **Previous and Next.** The next title in the list you came from. The arrow keys do the same.
    3. **Open in designer.** Change the art, logo, text or design of this one poster. [The poster designer](poster-editor.md)
    4. **Send poster now.** Makes the poster this title's plan asks for and sends it.
    5. **Tabs.** One tab for each kind of art the title can have, and MediUX import. [Other art on a title](#other-art-on-a-title)
    6. **Which server.** Whose poster you see. Only the picture changes.
    7. **Poster plan.** Where this title's poster comes from. Change it here for this title only. [Poster plans](poster-plans.md#poster-plans)
    8. **All pieces.** What decides each kind of art on this title: a rule, the library or you.
    9. **What your overlays see.** The values Simposter read for this title, and which overlays draw with them. [Check a title](../overlays/index.md#check-a-title)

### The Poster tab {#on-your-server}

- **Poster plan**: pick **From**, **Overlays** or **If missing**. A bar then says what will happen, with **Cancel** and **Change and send**. See [Poster plans](poster-plans.md#the-plan-box).
- **Now** and **After** under the poster compare the one on your server with the one the plan makes.
- **If it changes on the server**: what to do when another app or a person replaces the poster.
- **What your overlays see**: your media server's and ratings services' values for this title. A green dot marks the ones your overlays use. Open an overlay to see why it draws, or why it doesn't.
- **On your servers**: what was sent to each server, when, and whether it's still there.
- **Following**: each kind of art that follows a MediUX set, and its creator. **MediUX sets** opens the import tab.
- **Why this poster**: what decided it. **Explain** says it in full.
- **Check overlays** redraws the poster only if its overlays would look different now.
- **Refresh** reads the title again from your servers, for when you changed something there.

Problems show as a yellow bar above the poster with its fix in it, such as **Fix: add overlays**, **Keep mine** or **Resume plan**.

### Season posters {#tv-shows-and-season-posters}

![A show's title page](../images/title-tv.png)

A show's Poster tab has **Season posters**. Click a season to see its poster on the left; **Edit season posters** opens them in the [designer](poster-editor.md#tv-shows-and-seasons).

- **Season posters** come with a MediUX set's poster. **Stop** ends it for one season and **Follow again** sends that season's poster again and follows it; the rest of the show is left alone.
- **A season your server doesn't have yet** gets its poster from the set as soon as it arrives.
- **Title cards** have [their own tab](title-cards.md), one season at a time.

### Other art on a title

![The Backdrop tab](../images/title-backdrop.png)

**Backdrop**, **Logo**, **Thumb art** and **Square art** work the same way:

1. At the top is what each server has now. Tick the servers that should get the new one.
2. Pick one below: from your artwork sources, MediUX, a design (square and thumb art) or your own file.
3. Press **Send**. Nothing is sent before that.

On square and thumb art, **More options** opens the full editor. Square art is for Plex, thumb art for Jellyfin, Emby and Silo.

### MediUX import {#mediux-sets}

Finished artwork by MediUX creators, for this title.

1. **Pick a set.** Sets you follow come first, then your [preferred creators](mediux.md#preferred-creators), then the most popular. Filter by creator or by what a set must have.
2. **Choose what to take.** Each piece shows the set's picture next to what is on your server **now**. Tick the ones you want. For the poster and title cards you can pick a design whose **overlays** are drawn on top.
3. **Import.** The pieces are sent and followed: when the creator updates one, Simposter sends it again.

- **Ticked, but not in the set yet**: it's sent and followed when the creator adds it. That works for title cards too.
- **Not ticked**: stays as it is, and isn't followed.
- Changing a followed piece by hand stops that piece following. **Stop following** and **Follow again** are next to each piece. See [Following MediUX sets](mediux.md#following-mediux-sets).
- The overlay list shows poster designs only. A design without overlays can't be picked.

#### Collection and boxsets {#collection-and-boxsets}

For a movie in a collection, **Collection** under the sets names it and lists its **boxsets**: one creator's artwork for every title in the series. **Open boxset** shows every title in it and applies it to all of them ([Boxsets](mediux.md#boxsets)).

## Keyboard

| Key | Does |
|---|---|
| <kbd>/</kbd> | Search, from any page |
| <kbd>S</kbd> | Select titles, on Movies and TV Shows |
| <kbd>←</kbd> <kbd>→</kbd> | Previous or next title, on a title's page |
| <kbd>Esc</kbd> | Closes a title or a window |

No shortcut sends anything.

## The System page

![System, Tasks](../images/system-tasks.png)

| Tab | What's there |
|---|---|
| **Status** | What needs attention, whether your servers answer, what is running, and **Make a debug package** |
| **Tasks** | Every scheduled job, when it ran and when it runs next. Press the schedule under **Runs** to change it, or **Run now** |
| **Storage** | Cleanup, the trash, and what takes up space ([Storage and cleanup](../reference/settings.md#cleanup)) |
| **Backups** | The database, your settings and your libraries' artwork ([Backups](history.md#backup-restore)) |
| **Updates** | The version you run and what changed |
| **Poster API** | Posters for other apps ([Poster API](../poster-api.md)) |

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

**Debug package** (next to Download, and on System → Status) makes one `simposter-debug-<date>.zip` to attach when you ask for help. Press **Make debug package**; a large database takes about half a minute, then **Download** appears. It holds:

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

**Help** at the bottom of the menu has the ways to set up your posters with where to click for each, examples, and the keyboard shortcuts. Its buttons open the poster setup guide, a tour of the pages, What's new and this site. **Report a bug** and **Request a feature** open a GitHub form with your version filled in.

![Help page](../images/help.png)
