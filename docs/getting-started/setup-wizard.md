# Setup and your first poster

The first time you open Simposter, a short setup asks for four things. Have these ready:

- your media server's address and its token or API key: a **Plex token** (or use **Sign in with Plex**; [how to find a token by hand](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/)), a **Jellyfin/Emby API key** (Dashboard → API Keys), or **Silo**'s
- a **TMDb API key** (free, [themoviedb.org](https://www.themoviedb.org/settings/api)); a **TVDB** or **Fanart.tv** key is optional

Nothing is sent to your servers until the last step, and then only the titles you pick. Everything can be changed later in **Settings**, and Settings → General → **Run setup wizard** opens the setup again.

| # | Step | You decide |
|---|---|---|
| 1 | [Connect servers](#1-connect-servers) | Which servers you use |
| 2 | [Libraries and groups](#2-libraries-and-groups) | Which libraries Simposter manages, and your TMDb key |
| 3 | [Choose a poster plan](#3-choose-a-poster-plan) | Where posters come from, and which overlays go on them |
| 4 | [Try it](#4-try-it) | Up to three titles to see the result on |

## 1. Connect servers

Pick the servers you use (Plex, Jellyfin, Emby and Silo work together), fill in each address and token, and press **Test connection**. Use an address Simposter can reach: in Docker that's often the server's LAN IP, not `localhost`.

**I have no media server** sets up the [Poster API](../poster-api.md) instead, which gives posters to other apps by TMDb id. Connecting a server is still recommended ([why](../poster-api.md#why-connect-a-media-server)).

## 2. Libraries and groups

Untick libraries you don't want Simposter to manage. Libraries with the same name on different servers are put in one **library group**: Simposter shows each title once and sends its poster to all of them. Move a library to another group if a name differs between servers. More in [Media Servers](../servers/index.md#library-groups).

The first scan of your libraries starts when you leave this step. It only reads.

## 3. Choose a poster plan

| Plan | What you get |
|---|---|
| **MediUX + overlays** | Community poster sets where they exist, your design where they don't, overlays on both |
| **Simposter design** | Every poster made from TMDb art with your design |
| **Server's poster + overlays** | Your current posters stay, with overlays added |
| **MediUX, no overlays** | Community poster sets as they are, your design where there are none |

Tick the overlays you like. They're in two lists: **On posters**, and **On title cards (episodes)** when you have a TV library. The preview at the side shows the poster ones on one of your own titles.

Title card overlays go into the title card design your TV library already uses. Without one, they are drawn on your server's own title cards, from a new design called **Title card overlays**. New episodes get them by themselves; the episodes you have now get them at the next [overlay check](../overlays/other-artwork.md#overlay-refresh). One that needs a person (Watched tick, Spoiler blur) does nothing until you pick them in **Overlays**.

<img src="../images/setup-overlays.png" alt="Overlays to pick from, each with a picture" width="560">

A line under the preview says when two of them cover each other, and when one has nothing to show on the title in the preview (an award banner on a movie without awards, for example).

## 4. Try it

Pick up to three titles, look at the result, and press **Send**, or **Finish without sending**. A server whose library hasn't been read yet gets the same poster once it has been, unless you change that title's plan or send it another poster first.

### Back up first

**Back up the artwork your servers have now** is ticked on a new install. It saves every library's artwork as it is on the server, before Simposter changes anything.

| What's saved | Rough size |
|---|---|
| Posters, logos, backdrops, square art (Plex), thumb art (Jellyfin, Emby) | about 2 MB per movie or show |
| Season posters | about 0.6 MB each |
| Every episode's title card, with **Include episode title cards** | about 0.3 MB each |

With the backup ticked, sending waits until it is done. The copy is called **Before Simposter** in a library's **More → Files and backup → Backup and restore**, where you can put back one title, one library or everything. More in [Backups and restore](../guide/history.md#backups-and-restore).

### After the setup

Home shows a **Finish setup** list with what the setup didn't ask: Radarr and Sonarr, ratings, notifications and more. None of it is required.

To do more titles, open a library, press **Select**, tick them, and then **Preview and send**. That uses the plan each title already has, and shows what would change before anything is sent. **Designs → Ready-made** brings a deleted ready-made design back.

## Your first poster

![Poster designer](../images/editor-movie.png)

Once the setup is done, your libraries are under Movies and TV Shows in the menu. Here's the quickest way to one finished poster.

1. Open **Movies** in the menu, click a movie, then **Open in designer**.
2. Pick a design at the top (for example `simposter-main`).
3. Change the background (**Image** tab), logo (**Logo** tab), text or overlays if you like. The preview in the middle updates a moment after each change.
4. Wait for the preview to say *Up to date*.
5. Press **Send to Media Server** (pick the servers if the title is on more than one). To save a file instead, use **More → Save to disk**.

To keep your changes for other titles, click the save icon next to the design (changes the design), or open **Save as a new design**.

### Where to next

- **Find your way around**: [The interface](../guide/interface.md).
- **The whole library in one go**: [Batch Edit](../guide/batch-edit.md).
- **Posters for new movies and episodes without lifting a finger**: [Poster plans and automatic posters](../guide/poster-plans.md) and [Webhooks](../automation/webhooks.md).
- **A 4K or rating badge**: [Overlays](../overlays/index.md#add-a-4k-or-rating-badge).
- **Every part of the designer explained**: [Poster designer](../guide/poster-editor.md).
