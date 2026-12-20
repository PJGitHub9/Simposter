# Media Servers: Plex, Jellyfin, Emby & Silo

Simposter works with **Plex, Jellyfin, Emby and Silo**, in any combination: Plex only, Jellyfin only, or several servers at once (including two of the same kind). This guide covers connecting servers, linking their libraries together, and the features built on top of that.

> Emby uses the same API as Jellyfin and is supported the same way, but it has had far less real-world testing. Please report anything that doesn't work.

---

## Connecting servers

**Settings → Media Servers** has a section for each server type. Click **+ Add a … Server**, enter its URL and credentials, and use **Test Connection** before saving:

![Settings → Media Servers](images/settings-media-servers.png)

- **Plex**: the server URL and an X-Plex-Token. Or click **Sign in with Plex**: sign in at plex.tv, pick your server, and Simposter fills both in (it checks which of the server's addresses it can reach). Then Test Connection and Save.
- **Jellyfin / Emby**: the server URL and an API key (in Jellyfin: Dashboard → API Keys).
- **Silo**: the server URL (its web port, usually 8090) and an API key from Silo's admin API keys page, created on an admin account with **no permissions ticked** and not tied to a profile. See [Silo](#silo) below.

Give each server a **name** (e.g. "Jellyfin-main"). The name appears throughout the app, which matters once you have more than one server of the same type.

Plex is optional. If you use only Jellyfin or Emby, skip Plex in the setup wizard (or remove it later) and everything works from your Jellyfin/Emby libraries.

The setup wizard asks which servers you use up front (any combination) and connects them all on one page.

---

## Radarr and Sonarr

**Settings → Media Servers** also has a Radarr section and a Sonarr section. Add an instance with its address and API key (Radarr/Sonarr: Settings → General → API Key) and press Test Connection. You can add several, for example a separate 4K Radarr.

Simposter uses them for three things:

- **Libraries**: tick the libraries each instance serves under **Libraries** on its card (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one Radarr or Sonarr, so ticking a library that's on another one moves it; unticking leaves it with none (no webhook, no tags). The library's own page shows which one it uses, with an **Edit** link back to the card.
- **Tags for rules**: a library's rules can use the tags of the Radarr or Sonarr it's ticked on, in [poster plan rules](OVERLAYS.md#posters-from-another-app). For this Simposter only reads tags.
- **Webhooks**: under an instance's **Webhooks**, **Add webhook** creates Simposter's webhook in Radarr or Sonarr for each ticked library that has none yet, and **Remove** takes one off again. Once an instance has webhooks, saving after you tick or untick a library adds or removes that library's webhook. See [Webhooks](WEBHOOKS.md).
- **Simposter's own tags** (optional): **Tag the titles Simposter manages** adds tags such as `simposter` to the titles whose posters Simposter manages, so you can filter on them in other tools. Your other tags are never changed. See [Let another app own the poster](USER_GUIDE.md#let-another-app-own-the-poster).

Removing an instance unlinks it from its groups.

## Library groups

A **library group** says "these libraries hold the same content". For example, Plex "Movies" plus Jellyfin "Movies", or Plex "4K Movies" plus Jellyfin "4k-Movies". Manage them in **Settings → Libraries**: each group is one line there, and **Edit** opens its window, where **Linked libraries** has a row for each server type. Pick a library from a row's dropdown to add it, and use ✕ to remove it. Changes are kept when you click **Save Changes**.

![Settings → Libraries](images/settings-libraries.png)

A group can contain any mix of servers, including just a single Jellyfin library. Each group appears as its own entry in the sidebar.

Each group also holds its **artwork plan** (the **Artwork** section of its window): the poster plan, the design preset, and which pieces are sent on their own for new titles. See [Get posters automatically](USER_GUIDE.md#get-posters-automatically-for-new-movies-and-episodes).

### Merged browsing

When the same title exists on more than one server in a group (matched by TMDb/TVDB ID), it shows as **one card** in Movies, TV Shows, Logos, Backdrops and Batch Edit. Small icons on the card show which servers have it.

![A library group opened with Edit](images/settings-group-card.png)

- **Show posters from** (top of the grid): picks which server's poster is shown for those merged cards.
- **Merge items** (in the group's window in Settings → Libraries): turn it off to show each server's copy as its own card. "Show posters from" then becomes a filter ("All", or one server).

### Sending to more than one server

When an item exists on several servers, sending opens a picker where you choose which servers get the poster or logo, or all of them. This applies in the manual editor, the Logo and Backdrop editors, the grid's resend button, Local Assets resend and Batch Edit. Simposter finds the item's copy on each server for you, and sends one notification listing every server that got it.

---

## Scans and automatic posters

- **Scan** on a group (Settings → Libraries), **Scan All Libraries**, and **Scheduled Scans** cover every server in your groups, including collections. To limit the schedule, tick specific groups — each is scanned on every server it includes.
- With **Auto-send** on for a group's poster (and **Also check for new titles when a library scan runs**), posters are generated for new items a scan finds, on Jellyfin/Emby as well as Plex. A library's very first scan is treated as importing what's already there, not as new arrivals, so linking an existing library doesn't re-render everything.
- If an item exists on both Plex and Jellyfin, it's generated once (from the Plex side) and then sent to the other servers. If Jellyfin hadn't imported the file yet when the poster was made, Jellyfin's next scan sends it the same poster.
- A normal scan only re-downloads a poster that changed on the server since the last scan (for example after Kometa or someone else replaced it). **Scan and re-download all art** re-downloads everything.

Webhooks (Radarr/Sonarr) can target a whole library group. See [WEBHOOKS.md](WEBHOOKS.md#library-groups).

---

## Media Mirror

**Media Mirror** copies artwork from one server to the others in a group, so they stay in sync. Open it from the group's **Tools** page in the sidebar (Media Mirror tab). The tab only appears once the group has more than one server.

![Media Mirror](images/media-mirror.png)

- Choose the **source** server, the **target** servers, and which artwork to copy: posters, logos, backdrops and/or square art (square art is Plex-only).
- **Also mirror Collections** copies collection artwork too, with its own artwork choices.
- The mapping tables show which item on each target server matches each source item, with search and pages, and tabs for Movies/TV and Collections. Use the per-row **Send** button to copy a single item.
- **Run Now** for a one-off copy, or turn on the **schedule**. Each run sends a notification with how many of each artwork type were copied (a scheduled run that copied nothing stays quiet; toggle "Media Mirror" in Settings → Notifications). Only images that changed since the last run are copied again. Tick **Re-copy everything** to force a full copy, e.g. after artwork was changed directly on a target server.

---

## Collections across servers

Collections are matched across servers **by name**, ignoring a trailing "Collection" (Plex "Marvel Cinematic Universe" = Jellyfin "Marvel Cinematic Universe Collection"). When names don't line up, open **Collection matching** on the Collections page:

- Pick the matching collection on each server to link collections with different names (e.g. Plex "MCU" and Jellyfin "Marvel Films").
- Choose **— none —** to split a wrong automatic match.
- **Reset** returns a row to automatic, name-based matching.

Changes save immediately and apply everywhere collections are matched: the merged Collections grid, the send picker and Media Mirror.

---

## Server maintenance

**Settings → Cleanup → Media Server Maintenance** has a section for each server:

![Settings → Cleanup](images/settings-cleanup.png)

- **Plex**: Empty Trash, Clean Bundles, Optimize Database.
- **Jellyfin / Emby**: the server's own cleanup tasks, namely Optimize database and Clean Cache/Transcode/Log Directory, plus Clean Activity Log. Each shows when it last ran and the result, and shows progress while running.

---

## Removing a server

Remove a server in **Settings → Media Servers**. When you save:

- its libraries are removed from every library group, and
- Simposter deletes everything it had cached for that server (posters, logos, backdrops, scan data, retry-queue entries).

History and your saved poster files are kept. If you remove Plex, Simposter stops using any `PLEX_URL`/`PLEX_TOKEN` environment variables, so it doesn't reconnect on the next restart. Adding Plex back re-enables them.

---

## Silo

[Silo](https://github.com/Silo-Server/silo-server) works like Jellyfin in Simposter: link its libraries into library groups, browse, edit, send, Batch Edit, webhooks, Media Mirror, Overlay Refresh and drift detection all apply. Simposter uses Silo's own API, not its Jellyfin-compatible one.

- **One poster per title.** Silo keeps a single entry per title, so a movie with a 1080p file in one Silo library and a 4K file in another is one title with one poster, backdrop and logo. Simposter shows it in both libraries (each with its own quality badges), but sending from either one changes Silo's poster for both. If the two library groups use different presets, the last send wins. Settings shows a note when Silo libraries are in more than one library group.
- **One Silo server** can be added.
- **API key.** Create it on an admin account, leave every permission unticked (in Silo that means full access) and don't tie it to a profile. A non-admin key, or one with permissions ticked, can't upload images; Test Connection says so.
- **Profile PIN.** Simposter reads your libraries as Silo's main profile, and Test Connection names it. If that profile has a PIN, enter it in the PIN field. Silo locks a profile for 5 minutes after 5 wrong PINs, so Simposter tries a rejected PIN only once.
- Silo can't take square art, thumb art, season logos or TMDb box-set artwork from other apps, and has no labels.
- **Send thumb art as the backdrop** (on the Silo server in Settings → Media Servers, off by default). Silo shows a title's backdrop wherever a thumb is asked for, so with this on, thumb art you send (from the Thumb Art page, Batch Edit or automatic sends) goes to Silo as its backdrop. That backdrop also shows behind the title in Silo, with the thumb art's logo and text on it. On the Thumb Art page, Silo is listed as **Silo (as backdrop)**. Collections you made in Silo take a poster and a backdrop.
- Titles Silo hasn't matched yet still show, but only merge with Plex/Jellyfin copies once Silo matches them.
- **Silo's own overlays.** Silo can draw its own badges on cards. If you use Simposter's overlays, turn Silo's card overlays off so the badges don't appear twice.
- Collections you made in Silo without a poster show a plain tile until they have one.
- Silo is pre-release software, so its API may still change.

---

## Server-specific artwork

- **Thumb Art** (🌄, Jellyfin/Emby only): their 16:9 "Thumb" image. The page only appears for library groups that include a Jellyfin or Emby library.

## Plex-only features

Jellyfin and Emby have no equivalent for these:

- **Square art**: it's a Plex artwork type.
- **Labels**: the labels to remove when sending (each library group's Edit view), "Plex label to add" (Settings → Automation), Kometa compatibility, poster plan label rules, the Overlay Refresh label and the **Label** overlay rule only apply to Plex items.
- **Edition**: the edition overlay badge and rule read Plex's edition field. On Jellyfin/Emby, match the edition tag in the file name instead (see [OVERLAYS.md](OVERLAYS.md#show-when-rules)).
