# Media servers and library groups

Simposter works with **Plex, Jellyfin, Emby and Silo**, in any combination: Plex only, Jellyfin only, or several servers at once (including two of the same kind). This guide covers connecting servers, linking their libraries together, and the features built on top of that.

> Emby uses the same API as Jellyfin and is supported the same way, but it has had far less real-world testing. Please report anything that doesn't work.

## Connecting servers

**Settings → Connections** lists the servers you have, one line each. Press **+ Plex**, **+ Jellyfin**, **+ Emby** or **+ Silo**, enter its address and credentials, and use **Test connection** before saving. **Edit** opens one you have:

![Settings → Connections](../images/settings-media-servers.png)

- **Plex**: the server URL and an X-Plex-Token. Or click **Sign in with Plex**: sign in at plex.tv, pick your server, and Simposter fills both in (it checks which of the server's addresses it can reach). Then Test Connection and Save.
- **Jellyfin / Emby**: the server URL and an API key (in Jellyfin: Dashboard → API Keys).
- **Silo**: the server URL (its web port, usually 8090) and an API key from Silo's admin API keys page, created on an admin account with **no permissions ticked** and not tied to a profile. See [Silo](#silo).

Give each server a **name** (e.g. "Jellyfin-main"). The name appears throughout the app, which matters once you have more than one server of the same type.

Plex is optional. If you use only Jellyfin or Emby, skip Plex in the setup wizard (or remove it later) and everything works from your Jellyfin/Emby libraries.

## Server-specific artwork

- **Thumb art** (Jellyfin and Emby): their 16:9 "Thumb" image. It appears under **Other art** for library groups with a Jellyfin or Emby library.

## Plex-only features

Jellyfin and Emby have no equivalent for these:

- **Square art**: it's a Plex artwork type.
- **Labels**: the labels to remove when sending, "Plex label to add" (Settings → Library groups), Kometa compatibility, poster plan label rules, the Overlay check label and the **Label** overlay rule only apply to Plex items.
- **Edition**: the edition overlay badge and rule read Plex's edition field. On Jellyfin/Emby, match the edition tag in the file name instead (see [Building overlays](../overlays/index.md#show-when-rules)).

## Server maintenance

**System → Storage**, **Media server maintenance**, has a section for each server:

![System → Storage](../images/settings-cleanup.png)

- **Plex**: Empty Trash, Clean Bundles, Optimize Database.
- **Jellyfin / Emby**: the server's own cleanup tasks, namely Optimize database and Clean Cache/Transcode/Log Directory, plus Clean Activity Log. Each shows when it last ran and the result, and shows progress while running.

## Removing a server

Remove a server in **Settings → Connections**. When you save:

- its libraries are removed from every library group, and
- Simposter deletes everything it had cached for that server (posters, logos, backdrops, scan data, Waiting for art entries).

History and your saved poster files are kept. If you remove Plex, Simposter stops using any `PLEX_URL`/`PLEX_TOKEN` environment variables, so it doesn't reconnect on the next restart. Adding Plex back re-enables them.

## Library groups

A **library group** says "these libraries hold the same content". For example, Plex "Movies" plus Jellyfin "Movies", or Plex "4K Movies" plus Jellyfin "4k-Movies". Everything else hangs off the group: which Radarr or Sonarr feeds it, what art its titles get, and the tag rules that make exceptions.

**Settings → Library groups** shows every group as a card: its libraries, its Radarr or Sonarr, what its poster, title cards, backdrop and thumb art come from (or **Not sent**), and its tag rules. **Pick a design** beside Poster means nothing can be made for that group yet. Under **Same library?** Simposter points out two groups that look like one library, such as *Shows* and *TV Shows*; **Put together** joins them. **Edit** opens a group, and clicking a line opens it at that step. A new group opens by itself, with its steps at the top. Only two are required: at least one library, and a design if its posters are made by Simposter (MediUX, Server's poster and Don't touch need none). A library that is already in another group is greyed out, with that group's name.

| Step | What you set |
|---|---|
| **1. Libraries** | The library on each server that belongs to this group |
| **2. Radarr** or **2. Sonarr** | The one that adds titles to this group, and whether scans look for new titles too. With several, a 4K group starts on the one with 4K in its name |
| **3. Artwork** | What every title gets: poster, season posters, title cards, backdrop and thumb art |
| **4. Tag rules** | Exceptions for titles with a Plex label or a Radarr/Sonarr tag |

Under **Advanced**, **What titles end up with** shows the result, for each rule and for every other title. Changes are kept when you press **Save** in the bar at the bottom.

![Settings → Library groups](../images/settings-libraries.png)

A group can contain any mix of servers, including just a single Jellyfin library. Each group is a library under **Movies** or **TV Shows**; with more than one, pick it at the top of the page.

Each group also holds its **artwork plan** (step 3, **Artwork**): the poster plan, the design, and which pieces are sent on their own for new titles. See [Get posters automatically](../guide/poster-plans.md#the-boxes).

#### Merged browsing

When the same title exists on more than one server in a group (matched by TMDb/TVDB ID), it shows as **one card** in Movies, TV Shows, Logos, Backdrops and Batch Edit. Small icons on the card show which servers have it.

![A library group opened from the list](../images/settings-library-edit.png)

- **Posters from** (in **Filters**): picks which server's poster is shown for those merged cards.
- **Show a title found on more than one server as one card** (under **Advanced** on the group's page): turn it off to show each server's copy as its own card. **Posters from** then becomes a filter (all, or one server).

#### Sending to more than one server

When an item exists on several servers, sending opens a picker where you choose which servers get the poster or logo, or all of them. This applies in the poster designer, on a title's other art tabs, in Local Assets and in Batch Edit. Simposter finds the item's copy on each server for you, and sends one notification listing every server that got it.

### Scans and automatic posters

- **Scan** on a group (Settings → Library groups), **Scan all libraries** under **Every group**, and scheduled scans (System → Tasks) cover every server in your groups, including collections. To limit the schedule, tick specific groups; each is scanned on every server it includes.
- With **Auto-send** on for a group's poster (and **Check for new titles when a library scan runs**), posters are generated for new items a scan finds, on Jellyfin/Emby as well as Plex. A library's very first scan is treated as importing what's already there, not as new arrivals, so linking an existing library doesn't re-render everything.
- If an item exists on both Plex and Jellyfin, it's generated once (from the Plex side) and then sent to the other servers. If Jellyfin hadn't imported the file yet when the poster was made, Jellyfin's next scan sends it the same poster.
- A normal scan only re-downloads a poster that changed on the server since the last scan (for example after Kometa or someone else replaced it). **Scan and re-download all art** re-downloads everything.

Webhooks (Radarr/Sonarr) can target a whole library group. See [Webhooks](../automation/webhooks.md#library-groups).

### Keep Plex and Jellyfin the same

Either:
- send to both: link the libraries in one group (Settings → Library groups) and tick both servers when you send, or
- copy one to the other: the library's **Media Mirror** tab, **Copy from** Plex, **Copy to** Jellyfin, then **Save and copy now** or a schedule.

## Silo

[Silo](https://github.com/Silo-Server/silo-server) works like Jellyfin in Simposter: link its libraries into library groups, browse, edit, send, Batch Edit, webhooks, Media Mirror, Overlay check and drift detection all apply. Simposter uses Silo's own API, not its Jellyfin-compatible one.

![Settings → Connections with a Silo server](../images/silo.png)

- **One poster per title.** Silo keeps a single entry per title, so a movie with a 1080p file in one Silo library and a 4K file in another is one title with one poster, backdrop and logo.
    - Simposter shows it in both libraries (each with its own quality badges), but sending from either one changes Silo's poster for both.
    - If the two library groups use different designs, the last send wins.
    - Settings shows a note when Silo libraries are in more than one library group.
- **One Silo server** can be added.
- **API key.** Create it on an admin account, leave every permission unticked (in Silo that means full access) and don't tie it to a profile. A non-admin key, or one with permissions ticked, can't upload images; Test Connection says so.
- **Profile PIN.** Simposter reads your libraries as Silo's main profile, and Test Connection names it. If that profile has a PIN, enter it in the PIN field. Silo locks a profile for 5 minutes after 5 wrong PINs, so Simposter tries a rejected PIN only once.
- Silo can't take square art, thumb art, season logos or TMDb box-set artwork from other apps, and has no labels.
- **Send thumb art as the backdrop** (on the Silo server in Settings → Connections, off by default). Silo shows a title's backdrop wherever a thumb is asked for, so with this on:
    - thumb art you send (from the **Thumb art** tab, Batch Edit or automatic sends) goes to Silo as its backdrop;
    - that backdrop also shows behind the title in Silo, with the thumb art's logo and text on it;
    - on the **Thumb art** tab, Silo is listed as **Silo (as backdrop)**.

    Collections you made in Silo take a poster and a backdrop.
- Titles Silo hasn't matched yet still show, but only merge with Plex/Jellyfin copies once Silo matches them.
- **Silo's own overlays.** Silo can draw its own badges on cards. If you use Simposter's overlays, turn Silo's card overlays off so the badges don't appear twice.
- Collections you made in Silo without a poster show a plain tile until they have one.
- Silo is pre-release software, so its API may still change.

## Media Mirror

**Media Mirror** copies artwork from one server to the others in a group, so they stay in sync. Open it from the library's **Media Mirror** tab, which appears once the group has more than one server.

![Media Mirror](../images/media-mirror.png)

- Turn on **Media Mirror on for this library**, then choose **Copy from**, **Copy to** and which artwork to copy: posters, logos, backdrops, square art (Plex to Plex) and thumb art (Jellyfin and Emby).
- **Collections too** copies collection artwork too, with its own artwork choices.
- **Titles that will be copied** shows which title on the other server matches each one. **Send** on a row copies just that title.
- **Save and copy now** copies once; **Run on a schedule** keeps doing it. Each run sends a notification with how many of each artwork type were copied (a scheduled run that copied nothing stays quiet; toggle "Media Mirror" in Settings → Notifications). Only images that changed since the last run are copied again. Tick **Re-copy everything** to force a full copy, e.g. after artwork was changed directly on a target server.
