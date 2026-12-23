# Setup wizard

![Your poster look](../images/wizard-look.png)

The first time you open Simposter, a setup wizard walks you through everything. It takes about five minutes. Have these ready:

- your media server's address and credentials: a **Plex token** (or use **Sign in with Plex** in the wizard; [how to find a token by hand](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/)) and/or a **Jellyfin/Emby API key** (Dashboard → API Keys)
- a **TMDb API key** (free, [themoviedb.org](https://www.themoviedb.org/settings/api)); and optionally a **TVDB key** (extra show artwork) and a **Fanart.tv key**
- optionally, your Radarr/Sonarr address and API key

Every step can be changed later in **Settings**, and Settings → Advanced → **Run setup wizard** opens it again. **Skip setup** on the first page imports the starter presets and closes it without changing anything else.

## 1. Welcome and servers

<img src="../images/wizard-servers.png" alt="Which media servers" width="420">

Pick the servers you use: Plex, Jellyfin, Emby and/or Silo, in any combination.

Or pick **No media server — use Simposter as a poster provider**. The wizard then only asks for your API keys and default look, sets up the [Poster API](../poster-api.md), and ends on the Poster API page. Connecting a server is still recommended: without one there are no file-based badges (4K, HDR, audio), no ratings from the server and nothing that keeps posters up to date ([why](../poster-api.md#why-connect-a-media-server)).

## 2. Connect

<img src="../images/wizard-connect.png" alt="Connect your servers" width="420">

Enter each server's URL and its token or API key, then **Test connection**. For Silo, tick **Send thumb art as the backdrop** if you want thumb art shown there (Silo shows the backdrop where Jellyfin and Emby show thumb art). Use the address Simposter can reach (in Docker, often the server's LAN IP, not `localhost`). At least one server has to connect.

## 3. Libraries

<img src="../images/wizard-libraries.png" alt="Select libraries" width="420">

Untick libraries you don't want Simposter to manage (home videos, YouTube, etc.).

## 4. Library groups

<img src="../images/wizard-groups.png" alt="Library groups" width="420">

Libraries with the same name on different servers are put in one **library group**: Simposter treats Plex "Movies" and Jellyfin "Movies" as one library, shows each title once, and can send a poster to both. Rename a group, or use **Move to...** to put a library in another group (for example Plex "4k Movies" and Jellyfin "4k-Movies"). Only shown when you have libraries to group. More in [Media Servers](../servers/library-groups.md).

## 5. API keys

<img src="../images/wizard-api-keys.png" alt="API keys" width="420">

**TMDb** is required. **TVDB** is optional: it adds TheTVDB's artwork as another source for shows, and TMDb covers shows without it. **Fanart.tv** is optional but is the only source of collection logos ([why](../guide/collections.md#fanarttv-and-collections)). **Test** checks each key. Clicking Next imports the starter presets.

## 6. Your poster look

<img src="../images/wizard-look.png" alt="Your poster look" width="420">

Pick the **default preset** new posters use (each is shown on a sample poster), and tick any **starter overlays** you want on them (resolution/audio badges, audience rating...). Under **Also for new titles** you can also tick **Title cards** for new episodes (TV), **Thumb art** (Jellyfin/Emby) and **Backdrops**; all are off unless you tick them. You can change all of these later.

## 7. Radarr & Sonarr (optional)

<img src="../images/wizard-arr.png" alt="Radarr and Sonarr" width="420">

Add Radarr and/or Sonarr; each shows its address (host and port) so you can tell them apart. Under each one, tick the libraries it serves (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one, so ticking a library that's on another one moves it, and a new library starts on the first one. Leave **Add a webhook for each library** ticked and Simposter creates its webhooks in Radarr/Sonarr when you press Next on the next step: one webhook per library (named after it, on import and upgrade), each drawing titles with its library's design preset. If an older Simposter webhook is already there, tick **Remove its older Simposter webhook** and it's removed once the new ones are in; a library with no design preset takes over the preset in that older webhook. The webhooks work as soon as they're added, so a movie or episode Radarr or Sonarr downloads before you press **Finish** may already get a poster. Tick **Tag the titles Simposter manages** to have Simposter add its own tags (like `simposter`) to the titles it manages; your other tags are never changed. Enter Simposter's address *as Radarr sees it*: in Docker that's usually the container name, e.g. `http://simposter:8003`. If Radarr/Sonarr can't reach that address, the Group settings step says so and which ones failed: go Back to fix the address, or press Next to carry on and add them later in Settings → Media Servers (the Finish page reminds you). Simposter also reads their tags for poster plan rules. More in [Webhooks](../automation/webhooks.md).

## 8. Group settings

<img src="../images/wizard-group-rules.png" alt="Group settings" width="420">

Each library group is one line that sums up its plan. **Walk me through it** opens a short guide for that library, and **Edit** shows its **artwork plan**, the same boxes as Settings → Libraries: Poster, Backdrop, Thumb art and Title cards (TV), each with **Auto-send** and where it comes from (Simposter design with a preset, MediUX, TMDb for backdrops, or keep the server's). It starts on Simposter design with the preset from the look step, plus whatever you ticked under Also for new titles. If any group uses MediUX, a **MediUX creators** box lets you rank up to 5 creators; with none ranked, each title gets its most popular MediUX set. Each library uses one Radarr or Sonarr, ticked on the Radarr & Sonarr step before this one (the first one unless you tick another) and shown here with its address; it sends that library's webhook. Then, optionally, add **poster plan rules**: titles with a certain Plex label or Radarr/Sonarr tag get another plan, for example **Server poster + overlays** (keep another app's poster, add your overlays) or **Keep server poster**. Skip this if no other app manages your posters; the rules are explained in [Poster plans](../guide/poster-plans.md#poster-plans). See [Posters from another app](../overlays/other-artwork.md#posters-from-another-app).

## 9. Extras (optional)

<img src="../images/wizard-extras.png" alt="Extras" width="420">

Connections for overlays: **Maintainerr** ("leaving soon" dates), **MDBList** (ratings from IMDb, Rotten Tomatoes and more, plus lists), and **WeTrakr**, **SIMKL** and **Floppy** lists. Skip any you don't use; they're all in Settings → Sources later.

## 10. Automation

<img src="../images/wizard-automation.png" alt="Automation" width="420">

- **Using Kometa?** (Plex) removes Kometa's "Overlay" label when Simposter sends a poster, so Kometa doesn't replace it.
- **Apply a label after sending** (Plex) tags items Simposter made a poster for.
- **Send logos** to your servers along with posters.
- **Keep overlays up to date** turns on a daily [Overlay Refresh](../overlays/refresh.md).
- **Timezone** and **how often to scan** for new content.

## 11. Performance

<img src="../images/wizard-performance.png" alt="Performance" width="420">

What to do when an item already has a Simposter poster (**Send the saved copy**, the default, or **Make it again**), how many posters to render at once, and the file format for posters saved to disk.

## 12. Notifications

Optionally turn on notifications to be told when posters are made. The wizard uses Apprise URLs (Discord, Slack, Telegram, email and 70+ more); Settings → Notifications also has a plain Discord webhook option.

## 13. Your existing titles

Shown when you have library groups. Each group uses its own preset from the group settings step, so no default preset is needed here. For each group, choose what happens to the titles already there: **New titles only** (nothing already there is touched), **Make posters for everything** (a Batch Edit with your preset on every title, sent to every server in the group) or **Overlays on the current posters** (keeps each title's own poster and draws only your preset's overlays on it; needs a preset with overlays). It runs in the background after setup, once the library scan has finished. Scans make no posters while the wizard is open. With **New titles only**, the first scan of a library only records what is already there; posters are made for titles that arrive after it (from a later scan or a Radarr/Sonarr webhook).

Below the groups, **Back up the artwork your servers have now** (ticked on a new install) saves every library's posters, season posters, logos, backdrops, square art (Plex) and thumb art (Jellyfin, Emby) as they are on the server, before Simposter changes anything. **Include episode title cards** adds every episode's title card. The step shows a rough size (about 2 MB per movie or show, 0.6 MB per season poster and 0.3 MB per title card) and the free space where Simposter keeps its settings. The backup runs in the background after **Finish**, four titles at a time, and a group's existing-titles run waits until its libraries are backed up; nothing is changed without a copy. If the backup stops early or doesn't start, that run is skipped, and a title whose artwork couldn't be saved (the server didn't answer, for example) is left as it is. If Simposter restarts before it's done, the rest isn't picked up again: a message says so and the copy shows as **Stopped early**. A message says which libraries or how many titles that was; make a new backup in **Backup / Restore**, then use Batch Edit for them. The copy is called **Before Simposter** in **Backup / Restore**, where you can put back one title, one library or everything. More in [Backups and restore](../guide/backups.md).

## 14. Finish

The last page shows what was set up, lists what else Simposter v2 can do (title cards in Batch Edit, Import from MediUX, thumb art, backdrops and rules in Settings → Libraries), and lists the presets now in Presets. The library scan started earlier, when you left the Libraries step; on a re-run the wizard doesn't scan.

<img src="../images/wizard-finish.png" alt="Finished" width="420">

To do more titles later, use [Batch Edit](../guide/batch-edit.md). If you skipped the wizard or deleted a starter preset, Presets → **Import** → **Import Simposter defaults** brings them back.
