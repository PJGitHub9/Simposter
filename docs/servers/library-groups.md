# Library groups

A **library group** says "these libraries hold the same content". For example, Plex "Movies" plus Jellyfin "Movies", or Plex "4K Movies" plus Jellyfin "4k-Movies". Manage them in **Settings → Libraries**: each group is one line there, and **Edit** opens its window, where **Linked libraries** has a row for each server type. Pick a library from a row's dropdown to add it, and use ✕ to remove it. Changes are kept when you click **Save Changes**.

![Settings → Libraries](../images/settings-libraries.png)

A group can contain any mix of servers, including just a single Jellyfin library. Each group appears as its own entry in the sidebar.

Each group also holds its **artwork plan** (the **Artwork** section of its window): the poster plan, the design preset, and which pieces are sent on their own for new titles. See [Get posters automatically](../guide/poster-plans.md#get-posters-automatically-for-new-movies-and-episodes).

### Merged browsing

When the same title exists on more than one server in a group (matched by TMDb/TVDB ID), it shows as **one card** in Movies, TV Shows, Logos, Backdrops and Batch Edit. Small icons on the card show which servers have it.

![A library group opened with Edit](../images/settings-library-edit.png)

- **Show posters from** (top of the grid): picks which server's poster is shown for those merged cards.
- **Merge items** (in the group's window in Settings → Libraries): turn it off to show each server's copy as its own card. "Show posters from" then becomes a filter ("All", or one server).

### Sending to more than one server

When an item exists on several servers, sending opens a picker where you choose which servers get the poster or logo, or all of them. This applies in the manual editor, the Logo and Backdrop editors, the grid's resend button, Local Assets resend and Batch Edit. Simposter finds the item's copy on each server for you, and sends one notification listing every server that got it.

## Scans and automatic posters

- **Scan** on a group (Settings → Libraries), **Scan All Libraries**, and **Scheduled Scans** cover every server in your groups, including collections. To limit the schedule, tick specific groups — each is scanned on every server it includes.
- With **Auto-send** on for a group's poster (and **Also check for new titles when a library scan runs**), posters are generated for new items a scan finds, on Jellyfin/Emby as well as Plex. A library's very first scan is treated as importing what's already there, not as new arrivals, so linking an existing library doesn't re-render everything.
- If an item exists on both Plex and Jellyfin, it's generated once (from the Plex side) and then sent to the other servers. If Jellyfin hadn't imported the file yet when the poster was made, Jellyfin's next scan sends it the same poster.
- A normal scan only re-downloads a poster that changed on the server since the last scan (for example after Kometa or someone else replaced it). **Scan and re-download all art** re-downloads everything.

Webhooks (Radarr/Sonarr) can target a whole library group. See [WEBHOOKS.md](../automation/webhooks.md#library-groups).

## Keep Plex and Jellyfin the same

Either:
- send to both: link the libraries in one group (Settings → Libraries) and tick both servers when you send, or
- copy one to the other: **Tools → Media Mirror**, source Plex, target Jellyfin, then **Run Now** or a schedule.
