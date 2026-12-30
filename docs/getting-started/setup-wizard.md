# Setup wizard and your first poster

The first time you open Simposter, a setup wizard walks you through everything. It takes about five minutes. Have these ready:

- your media server's address and credentials: a **Plex token** (or use **Sign in with Plex** in the wizard; [how to find a token by hand](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/)) and/or a **Jellyfin/Emby API key** (Dashboard → API Keys)
- a **TMDb API key** (free, [themoviedb.org](https://www.themoviedb.org/settings/api)); and optionally a **TVDB key** (extra show artwork) and a **Fanart.tv key**
- optionally, your Radarr/Sonarr address and API key

Every step can be changed later in **Settings**, and Settings → General and security → **Run setup wizard** opens it again. **Skip setup** on the first page imports the starter designs and closes it without changing anything else.

??? abstract "The 14 steps at a glance"
    | # | Step | You decide |
    |---|---|---|
    | 1 | [Welcome and servers](#1-welcome-and-servers) | Which servers, or none (Poster API only) |
    | 2 | [Connect](#2-connect) | Each server's address and token |
    | 3 | [Libraries](#3-libraries) | Which libraries Simposter manages |
    | 4 | [Library groups](#4-library-groups) | Which libraries are the same library on different servers |
    | 5 | [API keys](#5-api-keys) | TMDb (required), TVDB and Fanart.tv |
    | 6 | [Your poster look](#6-your-poster-look) | Default design, starter overlays, other artwork for new titles |
    | 7 | [Radarr & Sonarr](#7-radarr--sonarr-optional) | Which Radarr/Sonarr serves each library, webhooks, tags |
    | 8 | [Group settings](#8-group-settings) | Each library's artwork plan, MediUX creators, rules |
    | 9 | [Extras](#9-extras-optional) | Maintainerr, MDBList and list services |
    | 10 | [Automation](#10-automation) | Kometa label, Plex label, logos, Overlay Refresh, scans |
    | 11 | [Performance](#11-performance) | Existing posters, render count, file format |
    | 12 | [Notifications](#12-notifications) | Apprise URLs |
    | 13 | [Your existing titles](#13-your-existing-titles) | What happens to titles already there, and a backup first |
    | 14 | [Finish](#14-finish) | A summary |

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

Libraries with the same name on different servers are put in one **library group**: Simposter treats Plex "Movies" and Jellyfin "Movies" as one library, shows each title once, and can send a poster to both. Rename a group, or use **Move to...** to put a library in another group (for example Plex "4k Movies" and Jellyfin "4k-Movies"). Only shown when you have libraries to group. More in [Media Servers](../servers/index.md#library-groups).

## 5. API keys

<img src="../images/wizard-api-keys.png" alt="API keys" width="420">

**TMDb** is required. **TVDB** is optional: it adds TheTVDB's artwork as another source for shows, and TMDb covers shows without it. **Fanart.tv** is optional but is the only source of collection logos ([why](../guide/artwork.md#fanarttv-and-collections)). **Test** checks each key. While something required is missing, a link beside **Next** says what and takes you to it. Clicking Next imports the starter designs and starts the first scan of your libraries.

## 6. Your poster look

<img src="../images/wizard-look.png" alt="Your poster look" width="420">

Pick the **default design** new posters use (each is shown on a sample poster), and tick any **starter overlays** you want on them (resolution/audio badges, audience rating...). Under **Also for new titles** you can also tick **Title cards** for new episodes (TV), **Thumb art** (Jellyfin/Emby) and **Backdrops**; all are off unless you tick them. You can change all of these later.

## 7. Radarr & Sonarr (optional)

<img src="../images/wizard-arr.png" alt="Radarr and Sonarr" width="420">

Add Radarr and/or Sonarr; each shows its address (host and port) so you can tell them apart.

| Setting | What it does |
|---|---|
| **Libraries** under each one | Tick the libraries it serves (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one, so ticking a library that's on another one moves it, and a new library starts on the first one. |
| **Add a webhook for each library** (leave ticked) | Simposter creates its webhooks in Radarr/Sonarr when you press Next on the next step: one per library (named after it, on import and upgrade), each drawing titles with its library's design. |
| **Remove its older Simposter webhook** | Shown if an older Simposter webhook is already there; it's removed once the new ones are in. A library with no design takes over the design in that older webhook. |
| **Tag the titles Simposter manages** | Simposter adds its own tags (like `simposter`) to the titles it manages; your other tags are never changed. |
| **Simposter's address** | As Radarr sees it: in Docker that's usually the container name, e.g. `http://simposter:8003`. |

- The webhooks work as soon as they're added, so a movie or episode Radarr or Sonarr downloads before you press **Finish** may already get a poster.
- **If Radarr/Sonarr can't reach that address**, the Group settings step says so and which ones failed. Go Back to fix the address, or press Next to carry on and add them later in Settings → Connections (the Finish page reminds you).
- Simposter also reads their tags for poster plan rules. More in [Webhooks](../automation/webhooks.md).

## 8. Group settings

<img src="../images/wizard-group-rules.png" alt="Group settings" width="420">

Each library group is one line that sums up its plan.

- **Walk me through it** opens a short guide for that library.
- **Edit** shows its **artwork plan**, the same boxes as Settings → Library groups: Poster, Backdrop, Thumb art and Title cards (TV), each with **Auto-send** and where it comes from (Simposter design with a design, MediUX, TMDb for backdrops, or keep the server's). It starts on Simposter design with the design from the look step, plus whatever you ticked under Also for new titles.
- **MediUX creators** (shown if any group uses MediUX) ranks up to 5 creators. With none ranked, each title gets its most popular MediUX set.
- **Radarr or Sonarr**: each library uses the one ticked on the step before (the first one unless you tick another), shown here with its address; it sends that library's webhook.
- **Poster plan rules** (optional): titles with a certain Plex label or Radarr/Sonarr tag get another plan, for example **Server's poster + overlays** (keep another app's poster, add your overlays) or **Don't touch**. Skip this if no other app manages your posters. The rules are explained in [Poster plans](../guide/poster-plans.md#the-plan-box); see also [Posters from another app](../guide/poster-plans.md#posters-from-another-app).

## 9. Extras (optional)

<img src="../images/wizard-extras.png" alt="Extras" width="420">

Connections for overlays: **Maintainerr** ("leaving soon" dates), **MDBList** (ratings from IMDb, Rotten Tomatoes and more, plus lists), and **WeTrakr**, **SIMKL** and **Floppy** lists. Skip any you don't use; they're all in Settings → Overlay data later.

## 10. Automation

<img src="../images/wizard-automation.png" alt="Automation" width="420">

- **Using Kometa?** (Plex) removes Kometa's "Overlay" label when Simposter sends a poster, so Kometa doesn't replace it.
- **Apply a label after sending** (Plex) tags items Simposter made a poster for.
- **Send logos** to your servers along with posters.
- **Keep overlays up to date** turns on a daily [Overlay Refresh](../overlays/other-artwork.md#overlay-refresh).
- **Timezone** and **how often to scan** for new content.

## 11. Performance

<img src="../images/wizard-performance.png" alt="Performance" width="420">

What to do when an item already has a Simposter poster (**Send the saved copy**, the default, or **Make it again**), how many posters to render at once, and the file format for posters saved to disk.

## 12. Notifications

Optionally turn on notifications to be told when posters are made. The wizard uses Apprise URLs (Discord, Slack, Telegram, email and 70+ more); Settings → Notifications also has a plain Discord webhook option.

## 13. Your existing titles

Shown when you have library groups. Each group uses its own design from the group settings step, so no default design is needed here.

For each group, choose what happens to the titles already there:

| Choice | What happens |
|---|---|
| **New titles only** | Nothing already there is touched. The first scan of a library only records what is already there; posters are made for titles that arrive after it (from a later scan or a Radarr/Sonarr webhook). |
| **Make posters for everything** | A Batch Edit with your design on every title, sent to every server in the group |
| **Overlays on the current posters** | Keeps each title's own poster and draws only your design's overlays on it; needs a design with overlays |

It runs in the background after setup, once the library scan has finished. Scans make no posters while the wizard is open.

### Back up first

**Back up the artwork your servers have now**, below the groups, is ticked on a new install. It saves every library's artwork as it is on the server, before Simposter changes anything.

| What's saved | Rough size |
|---|---|
| Posters, logos, backdrops, square art (Plex), thumb art (Jellyfin, Emby) | about 2 MB per movie or show |
| Season posters | about 0.6 MB each |
| Every episode's title card, with **Include episode title cards** | about 0.3 MB each |

The step also shows the free space where Simposter keeps its settings.

```mermaid
flowchart LR
  F[Finish] --> B[Backup runs<br/>4 titles at a time]
  B -->|library backed up| E[That group's<br/>existing-titles run]
  B -->|stopped early or didn't start| S[That run is skipped]
```

- **Nothing is changed without a copy**: a group's existing-titles run waits until its libraries are backed up. A title whose artwork couldn't be saved (the server didn't answer, for example) is left as it is.
- **If Simposter restarts** before the backup is done, the rest isn't picked up again. A message says so, and which libraries or how many titles that was, and the copy shows as **Stopped early**. Make a new backup in **Backup / Restore**, then use Batch Edit for them.
- The copy is called **Before Simposter** in **Backup / Restore**, where you can put back one title, one library or everything. More in [Backups and restore](../guide/history.md#backups-and-restore).

## 14. Finish

The last page shows what was set up, lists what else Simposter v2 can do (title cards in Batch Edit, Import from MediUX, thumb art, backdrops and rules in Settings → Library groups), and lists the designs now in Designs. The library scan started earlier, when you left the Libraries step; on a re-run the wizard doesn't scan.

<img src="../images/wizard-finish.png" alt="Finished" width="420">

To do more titles later, use [Batch Edit](../guide/batch-edit.md). If you skipped the wizard or deleted a starter design, Designs → **Import** → **Import Simposter defaults** brings them back.

## Your first poster

![Poster editor](../images/editor-movie.png)

Once the [setup wizard](setup-wizard.md) is done, your libraries are in the sidebar. Here's the quickest way to one finished poster.

1. Open a library in the sidebar and click a movie. For a movie or show this opens the [title window](../guide/interface.md#the-title-window); click the poster to open the editor.
2. Pick a design at the top of the editor (for example `simposter-main`).
3. Change the background (**Image** tab), logo (**Logo** tab), text or overlays if you like. The preview on the right updates a moment after each change.
4. Wait for the preview to say *Up to date*.
5. Click **Send to Media Server** (pick the servers if the title is on more than one) and/or **Save to Disk**.

To keep your changes for other titles, click the save icon next to the design (changes the design) or type a name and click **Save As** (new design).

### Where to next

- **The whole library in one go**: [Batch Edit](../guide/batch-edit.md).
- **Posters for new movies and episodes without lifting a finger**: [Poster plans and automatic posters](../guide/poster-plans.md) and [Webhooks](../automation/webhooks.md).
- **A 4K or rating badge**: [Overlays](../overlays/index.md#add-a-4k-or-rating-badge).
- **Every part of the editor explained**: [Poster editor](../guide/poster-editor.md).
