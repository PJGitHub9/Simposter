# Settings

The menu follows the order you set things up.

- **Nothing is saved until you press Save.** A bar at the bottom says how many changes you have, with **Discard** and **Save**. Saving sends no posters.
- **Show advanced** shows the settings most people never need. Each page says how many it hides.
- **Schedules** are all in **System → Tasks**.

| Section | In short |
|-----|----------|
| [Connections](#media-servers) | Plex, Jellyfin, Emby, Silo, Radarr and Sonarr |
| [Library groups](#libraries) | Which libraries belong together, and for each group its Radarr or Sonarr, artwork and tag rules |
| [Artwork sources](#sources) | TMDb, TVDB and Fanart.tv keys, MediUX creators, and the order they are tried |
| [New titles](#automation) | What happens when a title arrives, already has a poster, or waits for its art |
| [Overlay data](#overlay-data) | Ratings, lists and the services overlays read |
| [Files and Kometa](#output) | Image quality, saving to disk, Kometa |
| [Notifications](#notifications) | Discord and Apprise |
| [General](#general) | Theme, animations, timezone, performance, guides |
| [Login and security](security.md) | Asking for a login, and the addresses Simposter answers to |

Links to the older tabs (such as `/settings?tab=ratings` or `?tab=security`) still open the right place.

## Connections {#media-servers}

![Settings → Connections](../images/settings-media-servers.png)

- **Plex, Jellyfin, Emby and Silo**: add, name, test and remove. Only the servers you have are shown, each on one line; **Edit** opens it. Add more with **+ Plex**, **+ Jellyfin**, **+ Emby** and **+ Silo**. Removing a server purges its cached data on save.
- **A new backdrop replaces all old ones** (Jellyfin and Emby, on): turned off, only the backdrop shown first is replaced and the others stay.
- **Radarr and Sonarr** (**+ Radarr** / **+ Sonarr**):
    - **Libraries**: tick the libraries each one serves (the same choice as step 2 on the group's page).
    - Their tags, for poster plan rules.
    - **Webhooks**: every Simposter webhook in it, to add or remove. A group's page (step 2) sets up its own.
    - **Tag the titles Simposter manages**.

See [Media servers](../servers/index.md) and [Radarr and Sonarr](../automation/webhooks.md).

## Library groups {#libraries}

![Settings → Library groups](../images/settings-libraries.png)

- **Library groups** link the same library across Plex, Jellyfin and Emby (see [Media servers](../servers/index.md)). Each is a card with its libraries, Radarr or Sonarr, artwork and tag rules. **Edit** opens it; clicking a line opens it at that step.
- **Every group** (below the cards): send the logo with each poster, a Plex label to add, and scan all libraries now. The scan schedule is in System → Tasks.
- **Add or remove libraries**. Removing one purges that library's cache and database rows, keeping History.

Click a group to open it. Its page goes in order, one step under the other. On a new or unfinished group, the top of the page shows which steps are required and what is still missing:

![A library group opened from the list](../images/settings-library-edit.png)

| Section | What's in it |
|---|---|
| **1. Libraries** | The library on each server that belongs to this group |
| **2. Radarr** / **2. Sonarr** | Which one feeds the group, setting up its webhook, and checking for new titles when a library scan runs |
| **3. Artwork** | Poster, season posters, title cards, backdrop and thumb art: where each comes from, its design, overlays, and what to use when it's missing. Explained in [Poster plans and automatic posters](../guide/poster-plans.md#the-boxes) |
| **4. Tag rules** | Exceptions from Plex labels or Radarr/Sonarr tags (see [Poster plans](../guide/poster-plans.md#the-plan-box)) |
| **5. Plex labels to remove** | Labels Plex should lose when Simposter sends a poster, such as Kometa's Overlay. Only with a Plex library |
| **Kept up to date** | Shortcuts to the group's [Overlay check](../overlays/other-artwork.md#overlay-refresh) and [Media Mirror](../servers/index.md#media-mirror) |
| **Advanced** | What happens when art changes on the server, one card for a title on several servers, and **What titles end up with** |

**Scan** and **Remove group** are at the top of the page.

More in [Library groups](../servers/index.md#library-groups).

## Artwork sources {#sources}

![Settings → Artwork sources](../images/settings-sources.png)

- **Where artwork comes from**: TMDb, TVDB, Fanart.tv and MediUX in one list, each with its key or switch and a **Test**. The list is also the order Simposter tries them in for every poster it picks; the arrows change it.
- **MediUX**: your creators (below). Shown when MediUX is on.
- **Request limits** (advanced): the TMDb and TVDB rate limits.

### MediUX

- **MediUX**'s switch in the list adds it as a source (no account or key needed). Its place in the list is its place in the order, which every poster pick follows (the designer, Batch Edit, webhooks, scans).
- **Smaller images** (off by default) sends MediUX's optimized JPG instead of the full file, exactly as MediUX made it. Title cards become 1280x720 and posters up to 1000x1500; both are several times smaller. Logos, and posters or title cards your overlays are drawn on, keep the original, and so does anything MediUX has no JPG of. It applies from the next send; art already on your servers stays as it is.
- **Preferred MediUX creators** ranks up to 5 creators; their sets are tried first.
- **Retry for a better creator**: with **Retry titles waiting for art** (System → Tasks) on, a title whose poster came from a lower-ranked creator keeps retrying until your highest-ranked creator available has a set. This only applies when MediUX comes before the source that supplied the poster in the order. An option also keeps retrying titles that have no ranked creator's poster yet, for a set number of days.

**Switch followed sets to a higher-ranked creator** lets a followed set give way:

| Topic | How it works |
|---|---|
| **When** | A creator higher in your list than the one a title follows posts a set for it |
| **What happens** | The nightly check imports that set and follows it instead (only titles with sets added or changed on MediUX since the last look, up to 100 a night, oldest look first; a ranking change is worked out from the sets read before) and sends a notification |
| **Creators outside your list** | Never switched to. A title following one switches as soon as one of your creators has a set. |
| **Kept** | Pieces you stopped or changed by hand, and title cards you picked by hand |
| **Pieces the new set lacks** | Stay on the old set, or get the show's Batch Edit **Fill with** choice, until the new creator adds them |
| **Sets you imported by hand** | Stay unless **Sets I imported by hand too** is on (Simposter knows a set was imported by hand only from v1.9.128 on) |
| **MediUX first titles** | Already pick by rank, so they're left to it |

## New titles {#automation}

![Settings → New titles](../images/settings-automation.png)

| Card | What's in it |
|---|---|
| **When a title arrives** | Send webhook posters to your media servers, and always regenerate season posters. Advanced: the webhook secret and **Make a webhook URL by hand** (see [Webhooks](../automation/webhooks.md)) |
| **When it already has a poster** | Regenerate or resend. Advanced: **Reuse a recent poster for (days)** protects a hand-tuned poster when Radarr/Sonarr or a similar tool makes the server re-match an item under a new ID |
| **When its art isn't there yet** | Whether those titles are tried again. The switch and how often are in System → Tasks (see [Waiting for art](../guide/history.md#retry-queue)) |

## Overlay data {#overlay-data}

| Card | What's in it |
|---|---|
| **Overlay ratings** | Where the audience and critic ratings come from: your media server, TMDb or MDBList (see [Ratings and lists](../overlays/ratings-and-lists.md#ratings)) |
| **MDBList**, **OMDb** | Keys for more ratings and for awards (OMDb: awards when MDBList isn't used; see [Ratings & info pills](../overlays/ratings-and-lists.md#keys)) |
| **WeTrakr**, **SIMKL**, **Floppy** | Lists for "On a list" rules |
| **Maintainerr**, **Seerr** | Leaving dates, and who requested a title |

Each card says whether it is set up and has its own **Test** button.

## Files and Kometa {#output}

![Settings → Files and Kometa](../images/settings-output.png)

- **Image quality**: the format and quality for previews and **Save to disk**.
- **File naming**: **Default**, **Flat** or **Kometa asset folders**, each with examples. Advanced: write your own path, including a `{folder}` variable that matches Radarr and Sonarr's folder names.
- **Put each batch run in its own folder**.
- **Send posters to media servers as JPEG** (off by default): lossless PNG otherwise. JPEG is about 6 times smaller on the media server's disk; very sharp text can show faint smudging up close.
- **Title card upload format**: **JPEG** (default) or **PNG**, with its own JPEG quality (85 by default, 50 to 100; TitleCardMaker uses about 70). A 1920x1080 card is about 350 KB at 85 instead of about 2 MB as PNG. A card that's already a smaller JPEG (from MediUX, for example) goes as it is. Over Plex's upload size limit the quality steps down until it fits.
- **Finished posters**: where the posters Simposter sent are kept, and how to put them [on another share](environment.md#posters-folder).
- **Kometa**: **Kometa compatibility** always removes Kometa's "Overlay" label from Plex titles when a poster is sent, **Also save a copy when sending to a media server** fills Kometa's asset folders, and one button names files the way Kometa reads them.

## Notifications

![Settings → Notifications](../images/settings-notifications.png)

- **Where**: Discord webhook and Apprise URLs.
- **What**: per-event toggles (batch, manual, webhook, auto-generate, Media Mirror, Overlay check, app updates), and which library groups to notify for.

**What a Discord message looks like:** the small line on top says what it's about (**Media Mirror**, **Overlay check · scheduled**), the title says what happened (**12 items copied**, **38 posters sent, 2 failed**). Apprise gets the same in its title.

| Part | Details |
|---|---|
| **One title** | The poster large, the title and year as the heading, and where it was sent |
| **Colour** | Per source: manual purple, webhook blue, batch gold, auto-generate teal; orange or red when something failed |
| **Why** (webhook and auto-generate) | What Radarr, Sonarr or Tautulli reported (movie imported, file upgraded, new episode S02E03, episode file replaced, recently added...), plus for a show the posters it made (for example Season 2 poster) |
| **MediUX Following** | What changed for each title (Season 2 poster added, poster updated, title cards added, a new season on your server) |
| **Several titles** | Grouped under each title's library. A MediUX creator shows their place in your ranking, for example **Koltom (#3)** |

## General {#general}

![Settings → General](../images/settings-general.png)

- **Appearance**: theme, items per page, **UI animations** (off by default; they stay off when your computer is set to reduce motion), and the timezone for schedules and History times.
- **Library display**: hiding duplicate movies, default sort.
- **Performance** (advanced): overlay cache, posters rendered at once (up to 10), memory limit, trusted proxy IPs, clearing caches, and the [Title behind the subject](../guide/poster-editor.md#title-behind-the-subject) add-on.
- **Guides**: run the setup wizard or the v2 tour again.
- **Settings on other pages**: a list, with where to change each and what it's set to.

!!! tip "Faster batches"
    - Raise **Posters rendered at once**: going from 2 to about 8-9 has been measured cutting total batch time by more than half on real libraries. Each item takes a bit longer, but the total is much shorter.
    - Keep the **overlay cache** on; it's the biggest speed lever for the poster template.

## Moved to System

- **Poster API**: its switch is on its own page, System → Poster API (see [Poster API](../poster-api.md)).
- **Schedules**: System → Tasks.
- **Backups and restore**: System → Backups (see [Backups and restore](../guide/history.md#settings-backup)).
- **Cleanup**: System → Storage.

### Cleanup

![System → Storage](../images/settings-cleanup.png)

- **Clean up Simposter's files**: find and clear its own stale cache (reversible, through the trash). **Records of removed titles** are Simposter's notes about titles that left every library more than 30 days ago; History stays.
- **Scheduled cleanup**.
- **Compact the database**.
- **Media server maintenance** for each of your servers, explained in [Media servers](../servers/index.md#server-maintenance).
