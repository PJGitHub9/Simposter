# Settings

Every Settings tab at a glance. Settings only take effect when you click **Save Changes**; a section with unsaved changes is highlighted.

| Tab | In short |
|-----|----------|
| [General](#general) | Theme, posters per page, timezone, library display. |
| [Sources](#sources) | TMDb/TVDB/Fanart.tv API keys, MediUX on/off, the Poster API switch, where overlay audience/critic ratings come from (your media server, TMDb or MDBList), the MDBList key, the OMDb key (awards), WeTrakr, SIMKL and Floppy lists, Maintainerr and Seerr (see [Ratings and lists](../overlays/ratings-and-lists.md#ratings)) |
| [Libraries](#libraries) | Library groups: which libraries belong together, library default (poster plan, design, make posters for new titles), automatic sends (poster, backdrop, thumb art), merge items, poster plan rules, labels to remove |
| [Media Servers](#media-servers) | Add and test Plex, Jellyfin, Emby, Silo, Radarr and Sonarr. Only the servers you have are shown, each on one line: **Edit** opens it. Add more with the **Add a server** buttons (and **+ Radarr** / **+ Sonarr**). Radarr and Sonarr can add and remove Simposter webhooks (one for each library) |
| [Output](#output) | Where saved posters go and how they're named, image format and quality |
| [Automation](#automation) | Webhooks and the webhook URL generator, existing-poster handling, retry queue, Plex labels |
| [Performance](#performance) | Concurrent renders (up to 10 — see the tip below), overlay cache, **UI animations**, API rate limits, cache management |
| [Notifications](#notifications) | Discord webhook and Apprise URLs, per-event toggles (batch / manual / webhook / auto-generate / Media Mirror / Overlay Refresh / app updates), which library groups to notify for |
| [Advanced](#advanced) | Run the setup wizard again, run the Simposter v2 tour again, API source order, the title-behind-the-subject add-on, database backup and restore |
| [Cleanup](#cleanup) | Clear Simposter's old cache files, compact its database, and run each media server's own maintenance |

## General

Theme, posters per page, timezone (for schedules and History times), hiding duplicate movies, default sort.

![Settings → General](../images/settings-general.png)

## Sources

![Settings → Sources](../images/settings-sources.png)

| Section | What's in it |
|---|---|
| **Artwork and metadata** | TMDb, TVDB and Fanart.tv keys; the MediUX switch and creator ranking (below) |
| **Overlay ratings** | Where audience and critic ratings come from: your media server, TMDb or MDBList; the MDBList key (see [Ratings and lists](../overlays/ratings-and-lists.md#ratings)) |
| **OMDb** | Free key for the Awards pill and award rules when MDBList isn't used (MDBList goes first when both are set; see [Ratings & info pills](../overlays/ratings-and-lists.md#keys)) |
| **Lists and other services** | WeTrakr, SIMKL and Floppy lists, Maintainerr and Seerr |
| **Poster API** | The on/off switch (see [Poster API](../poster-api.md)) |

### MediUX

- **Use MediUX poster sets** adds MediUX as a source (no account or key needed). Its place in the order is set in **Advanced → API Source Priority**, which every poster pick follows (editor, Batch Edit, webhooks, automation).
- **Preferred MediUX creators** ranks up to 5 creators; their sets are tried first.
- **Retry for a better creator**: with *Retry until the design can be met* (Automation) on, a title whose poster came from a lower-ranked creator keeps retrying until your highest-ranked creator available has a set. This only applies when MediUX comes before the source that supplied the poster in the order. An option also keeps retrying titles that have no ranked creator's poster yet, for a set number of days.

**Switch followed sets to a higher-ranked creator** lets a followed set give way:

| Topic | How it works |
|---|---|
| **When** | A creator higher in your list than the one a title follows posts a set for it |
| **What happens** | The nightly check imports that set and follows it instead (only titles with sets added or changed on MediUX since the last look, up to 100 a night, oldest look first; a ranking change is worked out from the sets read before) and sends a notification |
| **Creators outside your list** | Never switched to. A title following one switches as soon as one of your creators has a set. |
| **Kept** | Pieces you stopped or changed by hand, and title cards you picked by hand |
| **Pieces the new set lacks** | Stay on the old set, or get the show's Batch Edit **Fill with** choice, until the new creator adds them |
| **Sets you imported in a title's window** | Stay unless **Sets I imported by hand too** is on (Simposter knows a set was imported by hand only from v1.9.128 on) |
| **MediUX first titles** | Already pick by rank, so they're left to it |

## Libraries

![Settings → Libraries](../images/settings-libraries.png)

- **Library groups** link the same library across Plex, Jellyfin and Emby (see [Media servers](../servers/index.md)). Each is one line: its libraries, Radarr or Sonarr, artwork and tag rules.
- **Kometa compatibility** always removes the "Overlay" label for every Plex library.
- **Add or remove libraries**. Removing one purges that library's cache and database rows, keeping History.

Click a group to open it. Its page has four steps, with **What titles end up with** beside them:

![A library group opened from the list](../images/settings-library-edit.png)

| Section | What's in it |
|---|---|
| **1. Libraries** | The library on each server that belongs to this group |
| **2. Radarr** / **2. Sonarr** | Which one feeds the group, its webhook, and checking for new titles when a library scan runs |
| **3. Artwork** | Poster, season posters, title cards, backdrop and thumb art: where each comes from, its design, overlays, and what to use when it's missing. Explained in [Poster plans and automatic posters](../guide/poster-plans.md#the-boxes) |
| **4. Tag rules** | Exceptions from Plex labels or Radarr/Sonarr tags (see [Poster plans](../guide/poster-plans.md#the-plan-box)) |
| **Advanced** | What happens when art changes on the server, Plex labels to remove, one card for a title on several servers |

**Scan** and **Remove group** are at the top of the page.

More in [Library groups](../servers/index.md#library-groups).

## Media Servers

![Settings → Media Servers](../images/settings-media-servers.png)

- **Plex, Jellyfin, Emby and Silo**: add, name, test and remove. Only the servers you have are shown, each on one line; **Edit** opens it. Add more with the **Add a server** buttons. Removing a server purges its cached data on save.
- **Radarr and Sonarr** (**+ Radarr** / **+ Sonarr**):
    - **Libraries**: tick the libraries each one serves (the same choice as step 2 on the group's page).
    - Their tags, for poster plan rules.
    - **Webhooks**: add and remove Simposter's webhooks (one for each library).
    - **Tag the titles Simposter manages**.

See [Media servers](../servers/index.md) and [Radarr and Sonarr](../automation/webhooks.md).

## Output

![Settings → Output](../images/settings-output.png)

- **Save-location path templates** for movies, TV shows and collections, with Kometa-compatible designs, including a `{folder}` variable that matches Radarr/Sonarr's real on-disk folder names.
- **Batch subfolder**: put each batch run in its own folder.
- **Image format and quality** for Preview and Save to Disk.
- **Poster uploads: Send posters to media servers as JPEG** (off by default): lossless PNG otherwise. JPEG is about 6 times smaller on the media server's disk; very sharp text can show faint smudging up close.
- **Title card uploads** (v2.2.0-beta.18): **JPEG** (default) or **PNG**, with its own JPEG quality (85 by default, 50 to 100; TitleCardMaker uses about 70). A 1920x1080 card is about 350 KB at 85 instead of about 2 MB as PNG. A card that's already a smaller JPEG (from MediUX, for example) goes as it is. Over Plex's upload size limit the quality steps down until it fits.

## Automation

![Settings → Automation](../images/settings-automation.png)

| Section | What's in it |
|---|---|
| **Webhooks** | Auto-send to your media servers, season posters, the webhook secret and **Make a webhook URL** (see [Webhooks](../automation/webhooks.md)) |
| **Items that already have a poster** | Regenerate or resend. **Reuse a recent poster for (days)** protects a hand-tuned poster when Radarr/Sonarr or a similar tool makes the server re-match an item under a new ID |
| **Retry queue** | See [the retry queue](../guide/history.md#retry-queue) |
| **When sending** | Send logos with posters by default, and an optional Plex label added after a poster is sent |

## Security

The optional login and which addresses Simposter answers to. See [Security and login](security.md).

## Performance

![Settings → Performance](../images/settings-performance.png)

- **Concurrent renders** (up to 10).
- **Overlay cache**.
- **UI animations**: off by default. Pages slide in, posters fade in and lift when you point at them, windows grow into place, and things that change show it: a replaced poster glows, a new preview fades in, background jobs slide in and out of the activity tray. It takes effect when you press Save and stays off when your computer is set to reduce motion.
- **API rate limits** and cache management.

!!! tip "Faster batches"
    - Raise **Concurrent Rendering**: going from 2 to about 8-9 workers has been measured cutting total batch time by more than half on real libraries. Each item takes a bit longer, but the total is much shorter.
    - Keep the **overlay cache** on; it's the biggest speed lever for the poster template.

## Notifications

![Settings → Notifications](../images/settings-notifications.png)

- **Where**: Discord webhook and Apprise URLs.
- **What**: per-event toggles (batch, manual, webhook, auto-generate, Media Mirror, Overlay Refresh, app updates), and which library groups to notify for.

**What a Discord message looks like:**

| Part | Details |
|---|---|
| **One title** | The poster large, the title and year as the heading, and where it was sent |
| **Colour** | Per source: manual purple, webhook blue, batch gold, auto-generate teal; orange or red when something failed |
| **Why** (webhook and auto-generate) | What Radarr, Sonarr or Tautulli reported (movie imported, file upgraded, new episode S02E03, episode file replaced, recently added...), plus for a show the posters it made (for example Season 2 poster) |
| **MediUX Following** | What changed for each title (Season 2 poster added, poster updated, title cards added, a new season on your server) |
| **Several titles** | Grouped under each title's library. A MediUX creator shows their place in your ranking, for example **Koltom (#3)** |

## Advanced

![Settings → Advanced](../images/settings-advanced.png)

- **API Source Priority**: the order used for every poster Simposter picks.
- **Title behind the subject**: install or remove the subject cut-out add-on, explained in [Title behind the subject](../guide/poster-editor.md#title-behind-the-subject).
- **Settings backup** (export and restore) and the full database copy, explained in [Backups and restore](../guide/history.md#settings-backup).
- **Run setup wizard** and **Run the v2 tour** again.

## Cleanup

![Settings → Cleanup](../images/settings-cleanup.png)

- **Clean up Simposter's files**: find and clear its own stale cache (reversible, through the trash).
- **Scheduled cleanup**.
- **Compact the database**.
- **Media server maintenance** for each of your servers, explained in [Media servers](../servers/index.md#server-maintenance).
