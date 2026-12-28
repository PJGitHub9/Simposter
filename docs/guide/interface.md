# The interface

A quick tour of what you see when Simposter opens: the top bar, the sidebar and each library's grid.

## The layout

<div class="sp-tour">
<img src="../images/movies.png" alt="Simposter's library grid, with numbered points to select">
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:20.5%;--y:3%">1<span class="sp-tip"><strong>Top bar</strong>The version, and a status pill for each media server: green means Simposter can reach it. <a href="#the-layout">More</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:79.5%;--y:3%">2<span class="sp-tip"><strong>Search</strong>Finds any movie, show or collection. Pick a result and choose what to edit: poster, logo, backdrop or square art.</span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:11.5%;--y:12%">3<span class="sp-tip"><strong>Your libraries</strong>One entry per library group, each with its own pages under it: Batch Edit, Collections, Tools and more. <a href="../servers/library-groups.html">Library groups</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:9%;--y:42.7%">4<span class="sp-tip"><strong>Workspace</strong>Presets (your saved looks), Overlays (badges), the Poster API and History. <a href="presets.html">Presets</a></span></span>
<span class="sp-pin sp-tip-right sp-tip-up" role="button" tabindex="0" aria-expanded="false" style="--x:8.5%;--y:87.7%">5<span class="sp-tip"><strong>Settings, Logs and Help</strong>Settings has a tab for everything; Logs groups the day's problems at the top. <a href="../reference/settings.html">Settings</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:43.5%;--y:11.1%">6<span class="sp-tip"><strong>Show</strong>The poster grid, or one kind of artwork at a time: Logos, Backdrops, Square Art, Thumb Art. <a href="artwork.html">Artwork types</a></span></span>
<span class="sp-pin" role="button" tabindex="0" aria-expanded="false" style="--x:64%;--y:11.1%">7<span class="sp-tip"><strong>Sort and filter</strong>Sort, Order, Label and Mode (the title's poster plan) narrow what's shown; Generated shows only titles Simposter made a poster for. <a href="#library-grid">Library grid</a></span></span>
<span class="sp-pin sp-tip-left" role="button" tabindex="0" aria-expanded="false" style="--x:87.8%;--y:11.1%">8<span class="sp-tip"><strong>Show posters from</strong>When a title is on more than one server, which server's poster its card shows. <a href="../servers/library-groups.html#merged-browsing">Merged browsing</a></span></span>
<span class="sp-pin sp-tip-right" role="button" tabindex="0" aria-expanded="false" style="--x:19%;--y:54%">9<span class="sp-tip"><strong>A title's card</strong>The small icons say which servers have it. Click the card to open its title window. <a href="title-window.html">The title window</a></span></span>
</div>
<p class="sp-tour-hint">Select a numbered dot to see what that part does. The same notes are listed under the picture.</p>

??? note "The numbered points"
    1. **Top bar.** The version, and a status pill for each media server: green means Simposter can reach it. [More](#the-layout)
    2. **Search.** Finds any movie, show or collection. Pick a result and choose what to edit: poster, logo, backdrop or square art.
    3. **Your libraries.** One entry per library group, each with its own pages under it: Batch Edit, Collections, Tools and more. [Library groups](../servers/library-groups.md)
    4. **Workspace.** Presets (your saved looks), Overlays (badges), the Poster API and History. [Presets](presets.md)
    5. **Settings, Logs and Help.** Settings has a tab for everything; Logs groups the day's problems at the top. [Settings](../reference/settings.md)
    6. **Show.** The poster grid, or one kind of artwork at a time: Logos, Backdrops, Square Art, Thumb Art. [Artwork types](artwork.md)
    7. **Sort and filter.** Sort, Order, Label and Mode (the title's poster plan) narrow what's shown; Generated shows only titles Simposter made a poster for. [Library grid](#library-grid)
    8. **Show posters from.** When a title is on more than one server, which server's poster its card shows. [Merged browsing](../servers/library-groups.md#merged-browsing)
    9. **A title's card.** The small icons say which servers have it. Click the card to open its title window. [The title window](title-window.md)


- **Top bar**: the version, a status pill for each media server (green = reachable), and a search box that finds any movie, show or collection. Picking a search result asks what you want to edit: poster, logo, backdrop or square art.
- **Sidebar**: under **Libraries**, one entry per library group (for example "Movies" and "Movies (4k)"), each with its sub-pages always listed under it: **Batch Edit**, **Collections** (movies only) and **Tools**. Under **Workspace** are Presets, Overlays and History. **Settings** and **Logs** sit at the bottom, with the button that narrows the sidebar. The sidebar stays in view while you scroll; if the list is longer than the window, it scrolls by itself.
- **Activity** pill, bottom right: shows whenever something runs in the background, with a ring that fills as the job progresses. It stays on whatever page you go to.
    - Jobs it tracks: a MediUX set or batch import, title cards, a Kometa YML import, Batch Edit, Poster Import, Overlay Refresh, Media Mirror, the boxset scan, the follow check.
    - Click it for the list of jobs, each with its progress and how it ended. Finished jobs drop off after about 30 seconds, or close them with the x.
    - A running Batch Edit has a **Stop** button there.
- **Show** switch at the top of a library: **Posters** (the grid) or one artwork type: **Logos**, **Backdrops**, **Square Art**, **Thumb Art**. These replace the old Artwork menu entry.

A *library group* is one library as Simposter sees it, even when it's on more than one server (Plex "Movies" plus Jellyfin "Movies"). See [Media Servers](../servers/library-groups.md).

## Library grid

Every library group opens on a grid of its posters (the screenshot above).

![TV Shows grid](../images/tv-shows.png)

- **Sort / Order / Label / Mode** (the title's poster plan): narrow down what's shown. "Generated" shows only titles Simposter has made a poster for.
- **View: Posters / List**: **List** shows one row per title instead of the posters (see [List view](#list-view) below).
- **Show posters from**: when a title is on more than one server, which server's poster the card shows.
- **More** (right of the filters): **Reload list** loads the library list again; **Re-download posters on this page** fetches the posters shown on this page from the server again.
- The small icons under each card show which servers have the title (Plex, Jellyfin, Emby, Silo). A **Changed** badge means the poster was changed on the server after Simposter sent it (see [History](history.md)).
- Cards Simposter has made a poster for have a resend arrow: it sends that poster again, without rendering, to the servers you pick.
- Click a card to open the editor (collections), or the [title window](title-window.md) (movies and TV shows).

### List view

**List** shows one row per title, with a small poster thumbnail (where the Posters view has already loaded it), from what Simposter has on record.

| Column | What it shows |
|---|---|
| **Poster** | MediUX set or MediUX with the creator, Simposter design with its preset, sent by hand, or the server's own. A poster sent by hand that the plan will replace shows a badge (see below) |
| **Poster plan** | The plan, with where it comes from: **rule 3**, **set by hand** or **library default**. Click it to change the plan right there (see below). A poster that follows a MediUX set shows **Follows the MediUX set**, because the follow keeps it current, with the stored plan under it: that one only applies if you stop following. (Importing a set stores Keep server poster so the poster stays put then.) |
| **Title cards** (TV) | Where they came from and how many episodes have one Simposter sent |
| **Overlays** | One line per piece: **Poster**, and for TV **Seasons** and **Title cards**, each with the overlay preset drawn on it (and how many seasons or episodes), or **none**. **none yet** in amber means the plan adds overlays to the poster but none are drawn on it yet |
| **Rules** | The rule that decides the plan, such as **3 Plan: Aura-poster** (or, when no rule sets the plan, the first rule that sets a piece). **+N** opens every rule the title matches with what each one decides here, for example **Season posters** or **nothing here (another rule wins)**. The same list shows when you point at the cell |

- **Chip colours** show where each poster or title card came from: purple MediUX, your accent colour for a Simposter design, amber sent by hand, grey the server's own (the key is above the table). A dash means nothing on record.
- **Sort** by clicking a column heading (the header stays at the top as you scroll).
- **Filter** (the Posters view's **Mode** menu, which in List view also has the list's own choices) lists titles by poster plan or by what Simposter last sent, for example only MediUX + overlays, server posters with overlays, posters sent by hand or shows with no title cards sent. Label and search still apply.
- **Overlays menu** (above the table): titles with a given overlay preset on any piece, titles with no overlays at all, or titles whose plan adds overlays that aren't drawn yet.
- **Needs a look** (above the table, with a count) shows only the titles with a badge or **none yet**.
- **Click a row** to open the title window.

#### Changing plans from the list

- **One title**: click its plan and pick another. **Back to rules** forgets a plan set by hand, so the library rules and default decide again. The change is made at once.
- **Many titles**: tick their boxes (the box in the heading ticks every title shown), then use **Set poster plan…** in the bar at the bottom. **Clear** unticks them.
- Picking a MediUX plan starts MediUX on those titles, as it does in Batch Edit and the editor: posters you sent by hand earlier are replaced.

#### Posters sent by hand that the plan replaces

- **Will be replaced** (red): the plan is MediUX, so MediUX's poster goes out over the one you sent. This happens when a rule (a label or tag) or a plan you pick moves a title into MediUX after you sent its poster by hand. A poster you send by hand while the title is already on MediUX is kept, and shows **Kept by hand**.
- **Can be replaced** (amber): the plan is Simposter design, so the next automatic send (a new download, an upgrade or a label change) puts the design back. It only shows when the library or the rule has a design preset to send and you sent a different one.
- **Keep mine** keeps your poster. On a MediUX plan it marks the poster as kept by hand, and MediUX still does the seasons and title cards (**Resume plan** in the editor undoes it). On a Simposter design plan it sets the title's plan by hand to **Keep server poster**, so automatic sends skip it (**Back to rules** undoes it). With titles ticked, **Keep mine (N)** in the bottom bar does the same for each ticked title with a badge.

A poster changed on the server outside Simposter still shows what Simposter last sent (the **Changed** badge in the Posters view tells you).

