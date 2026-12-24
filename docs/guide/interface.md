# The interface

A quick tour of what you see when Simposter opens: the top bar, the sidebar and each library's grid.

## The layout

![Movies grid](../images/movies.png)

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
| **Poster from** | MediUX set or MediUX with the creator, Simposter design with its preset, sent by hand, or the server's own |
| **Overlays** | The overlays on the poster |
| **Poster plan** | The plan, with the rule that set it, "set by hand" or "library default". A poster that follows a MediUX set shows **Follows the MediUX set**, because the follow keeps it current, with the stored plan under it: that one only applies if you stop following. (Importing a set stores Keep server poster so the poster stays put then.) |
| **MediUX** | Whether it follows a set (whole set, posters only or title cards only, with the creator) |
| **Rules** | Every rule the title matches, by its number and what it looks for (for example **1 Sonarr tag "testtag1"**) |
| **Title cards** (TV) | Where they came from, how many episodes have one Simposter sent or overlays on, and the card overlays' preset |

- **Chip colours** show where each poster or title card came from: purple MediUX, your accent colour for a Simposter design, amber sent by hand, grey the server's own (the key is above the table). A dash means nothing on record.
- **Sort** by clicking a column heading (the header stays at the top as you scroll).
- **Filter** (the Posters view's **Mode** menu, which in List view also has the list's own choices) lists titles by poster plan or by what Simposter last sent, for example only MediUX + overlays, server posters with overlays, posters sent by hand or shows with no title cards sent. Label and search still apply.
- **Click a row** to open the title window.
- The list only reads; it never sends anything. A poster changed on the server outside Simposter still shows what Simposter last sent (the **Changed** badge in the Posters view tells you).

