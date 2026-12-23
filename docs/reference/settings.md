# Settings

Every Settings tab at a glance. Settings only take effect when you click **Save Changes**; a section with unsaved changes is highlighted.

| Tab | In short |
|-----|----------|
| [General](#general) | Theme, posters per page, timezone, library display. |
| [Sources](#sources) | TMDb/TVDB/Fanart.tv API keys, MediUX on/off, the Poster API switch, where overlay audience/critic ratings come from (your media server, TMDb or MDBList), the MDBList key, WeTrakr, SIMKL and Floppy lists, Maintainerr and Seerr (see [OVERLAYS.md](../overlays/ratings-and-lists.md#ratings)) |
| [Libraries](#libraries) | Library groups: which libraries belong together, library default (poster plan, design preset, make posters for new titles), automatic sends (poster, backdrop, thumb art), merge items, poster plan rules, labels to remove |
| [Media Servers](#media-servers) | Add and test Plex, Jellyfin, Emby, Silo, Radarr and Sonarr. Only the servers you have are shown, each on one line: **Edit** opens it. Add more with the **Add a server** buttons (and **+ Radarr** / **+ Sonarr**). Radarr and Sonarr can add and remove Simposter webhooks (one for each library) |
| [Output](#output) | Where saved posters go and how they're named, image format and quality |
| [Automation](#automation) | Webhooks and the webhook URL generator, existing-poster handling, retry queue, Plex labels |
| [Performance](#performance) | Concurrent renders (up to 10 — see the tip below), overlay cache, **UI animations**, API rate limits, cache management |
| [Notifications](#notifications) | Discord webhook and Apprise URLs, per-event toggles (batch / manual / webhook / auto-generate / Media Mirror / Overlay Refresh / app updates), which library groups to notify for |
| [Advanced](#advanced) | Run the setup wizard again, run the Simposter v2 tour again, API source order, database backup and restore |
| [Cleanup](#cleanup) | Clear Simposter's old cache files, compact its database, and run each media server's own maintenance |

## General

Theme, posters per page, timezone (for schedules and History times), hiding duplicate movies, default sort

![Settings → General](../images/settings-general.png)

Theme, posters per page, timezone, library display.

## Sources

TMDb/TVDB/Fanart.tv API keys, MediUX on/off, the Poster API switch, where overlay audience/critic ratings come from (your media server, TMDb or MDBList), the MDBList key, WeTrakr, SIMKL and Floppy lists, Maintainerr and Seerr (see [OVERLAYS.md](../overlays/ratings-and-lists.md#ratings))

![Settings → Sources](../images/settings-sources.png)

TMDb/TVDB/Fanart.tv keys and the MediUX switch. **Use MediUX poster sets** adds MediUX as a source (no account or key needed); its place in the order is set in **Advanced → API Source Priority**, which every poster pick follows (editor, Batch Edit, webhooks, automation). Under it, **Preferred MediUX creators** ranks up to 5 creators: their sets are tried first, and with *Retry until the preset can be met* (Automation) on, a title whose poster came from a lower-ranked creator keeps retrying until your highest-ranked creator available has a set. This only applies when MediUX comes before the source that supplied the poster in the order. An option also keeps retrying titles that have no ranked creator's poster yet, for a set number of days. **Switch followed sets to a higher-ranked creator** lets a followed set give way: when a creator higher in your list than the one a title follows posts a set for it, the nightly check imports that set and follows it instead (up to 100 titles a night, oldest look first, all of them in the weekly full check) and sends a notification. Creators not in your list are never switched to, and a title following one switches as soon as one of your creators has a set. Pieces you stopped or changed by hand, and title cards you picked by hand, stay as they are; pieces the new set doesn't have stay on the old set, or get the show's Batch Edit **Fill with** choice, until the new creator adds them. Sets you import in a title's window stay unless **Sets I imported by hand too** is on (Simposter knows a set was imported by hand only from v1.9.128 on). MediUX first titles already pick by rank and are left to it. Then where audience/critic ratings come from; MDBList, WeTrakr, SIMKL, Floppy, Maintainerr and Seerr; and the **Poster API** switch.

## Libraries

**Library groups** (link the same library across Plex/Jellyfin/Emby — see [MEDIA_SERVERS.md](../servers/index.md)), each shown as a one-line summary; **Edit** opens a window with **Linked libraries**, **Artwork** (the Library default: poster plan, design preset and what is sent on its own), **Rules** (poster plan rules from Plex labels or Radarr/Sonarr tags, see [Poster plans](../guide/poster-plans.md#poster-plans)), **Server changes** (what happens when art changes on the server, Plex labels to remove) and **Scan and remove**; **Kometa compatibility** (always removes the "Overlay" label for every Plex library), add/remove libraries (removing purges that library's cache/DB rows, keeping History)

Library groups: which libraries belong together, library default (poster plan, design preset, make posters for new titles), automatic sends (poster, backdrop, thumb art), merge items, poster plan rules, labels to remove

![Settings → Libraries](../images/settings-libraries.png)

Click **Edit** on a library group to see all its settings:

![A library group opened with Edit](../images/settings-library-edit.png)

The Artwork section is explained in [Poster plans and automatic posters](../guide/poster-plans.md#get-posters-automatically-for-new-movies-and-episodes), and library groups in [Library groups](../servers/library-groups.md).

## Media Servers

Add, name, test and remove Plex, Jellyfin, Emby and Silo servers (removing one purges its cached data on save); Radarr and Sonarr (**Libraries**: tick the libraries each one serves; their tags for poster plan rules, **Webhooks**, and **Tag the titles Simposter manages**)

Add and test Plex, Jellyfin, Emby, Silo, Radarr and Sonarr. Only the servers you have are shown, each on one line: **Edit** opens it. Add more with the **Add a server** buttons (and **+ Radarr** / **+ Sonarr**). Radarr and Sonarr can add and remove Simposter webhooks (one for each library)

![Settings → Media Servers](../images/settings-media-servers.png)

See [Media servers](../servers/index.md) and [Radarr and Sonarr](../automation/radarr-sonarr.md).

## Output

Save-location path templates (with Kometa-compatible presets, including a `{folder}` variable that matches Radarr/Sonarr's real on-disk folder names) for movies, TV shows, and collections; batch subfolder option; image format/quality

Where saved posters go and how they're named, image format and quality

![Settings → Output](../images/settings-output.png)

## Automation

**Webhooks** (auto-send to your media servers, season posters, the webhook secret and **Make a webhook URL**); **Items that already have a poster** (regenerate or resend, and **Reuse a recent poster for (days)**, which protects a hand-tuned poster when Radarr/Sonarr or a similar tool makes the server re-match an item under a new ID); the **Retry queue**; **When sending** (send logos with posters by default, and an optional Plex label added after a poster is sent)

Webhooks and the webhook URL generator, existing-poster handling, retry queue, Plex labels

![Settings → Automation](../images/settings-automation.png)

See [Webhooks](../automation/webhooks.md) and the [retry queue](../guide/history.md#retry-queue).

## Performance

Concurrent renders (up to 10 — see the tip below), overlay cache, **UI animations**, API rate limits, cache management

![Settings → Performance](../images/settings-performance.png)

Concurrent renders, overlay cache, **UI animations** (off by default; pages slide in, posters fade in and lift when you point at them, windows grow into place, and things that change show it: a replaced poster glows, a new preview fades in, background jobs slide in and out of the activity tray; takes effect when you press Save and stays off when your computer is set to reduce motion), API rate limits

> **Tip:** if batch renders feel slow, try raising **Concurrent Rendering** in Performance — it's not capped at a low number the way some tools are. Going from 2 to ~8-9 workers has been measured cutting total batch time by more than half on real libraries, at the cost of each individual item taking a bit longer (worth it for the total time saved). Overlay cache should also stay on; it's the single biggest speed lever for the poster template.

## Notifications

Discord webhook and Apprise URLs, per-event toggles (batch / manual / webhook / auto-generate / Media Mirror / Overlay Refresh / app updates), which library groups to notify for

Discord and Apprise. Discord messages for one title show the poster large, the title and year as the heading, where it was sent, and a colour per source (manual purple, webhook blue, batch gold, auto-generate teal; orange or red when something failed). Webhook and auto-generate messages have a **Why** line: what Radarr, Sonarr or Tautulli reported (movie imported, file upgraded, new episode S02E03, episode file replaced, recently added...), plus for a show the posters it made (for example Season 2 poster). **MediUX Following** messages say what changed for each title (Season 2 poster added, poster updated, title cards added, a new season on your server). Messages that list several titles group them under each title's library, and a MediUX creator shows their place in your ranking, for example **Koltom (#3)**.

![Settings → Notifications](../images/settings-notifications.png)

## Advanced

API source priority order (used for every poster Simposter picks), **Settings backup** (export and restore), **Run setup wizard** and **Run the v2 tour**

![Settings → Advanced](../images/settings-advanced.png)

Run the setup wizard again, run the Simposter v2 tour again, API source order, database backup and restore

Settings backup and the full database copy are explained in [Backups and restore](../guide/backups.md#settings-backup).

## Cleanup

Find and clear Simposter's own stale cache (reversible), compact Simposter's database, scheduled cleanup, and **Media Server Maintenance** for each of your servers

Clear Simposter's old cache files, compact its database, and run each media server's own maintenance

![Settings → Cleanup](../images/settings-cleanup.png)

Media server maintenance is explained in [Media servers](../servers/index.md#server-maintenance).
