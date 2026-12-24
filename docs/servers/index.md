# Media servers

Simposter works with **Plex, Jellyfin, Emby and Silo**, in any combination: Plex only, Jellyfin only, or several servers at once (including two of the same kind). This guide covers connecting servers, linking their libraries together, and the features built on top of that.

> Emby uses the same API as Jellyfin and is supported the same way, but it has had far less real-world testing. Please report anything that doesn't work.

## Connecting servers

**Settings → Media Servers** has a section for each server type. Click **+ Add a … Server**, enter its URL and credentials, and use **Test Connection** before saving:

![Settings → Media Servers](../images/settings-media-servers.png)

- **Plex**: the server URL and an X-Plex-Token. Or click **Sign in with Plex**: sign in at plex.tv, pick your server, and Simposter fills both in (it checks which of the server's addresses it can reach). Then Test Connection and Save.
- **Jellyfin / Emby**: the server URL and an API key (in Jellyfin: Dashboard → API Keys).
- **Silo**: the server URL (its web port, usually 8090) and an API key from Silo's admin API keys page, created on an admin account with **no permissions ticked** and not tied to a profile. See [Silo](silo.md).

Give each server a **name** (e.g. "Jellyfin-main"). The name appears throughout the app, which matters once you have more than one server of the same type.

Plex is optional. If you use only Jellyfin or Emby, skip Plex in the setup wizard (or remove it later) and everything works from your Jellyfin/Emby libraries.

The setup wizard asks which servers you use up front (any combination) and connects them all on one page.

## Server-specific artwork

- **Thumb Art** (🌄, Jellyfin/Emby only): their 16:9 "Thumb" image. The page only appears for library groups that include a Jellyfin or Emby library.

## Plex-only features

Jellyfin and Emby have no equivalent for these:

- **Square art**: it's a Plex artwork type.
- **Labels**: the labels to remove when sending (each library group's Edit view), "Plex label to add" (Settings → Automation), Kometa compatibility, poster plan label rules, the Overlay Refresh label and the **Label** overlay rule only apply to Plex items.
- **Edition**: the edition overlay badge and rule read Plex's edition field. On Jellyfin/Emby, match the edition tag in the file name instead (see [Building overlays](../overlays/building.md#show-when-rules)).

## Server maintenance

**Settings → Cleanup → Media Server Maintenance** has a section for each server:

![Settings → Cleanup](../images/settings-cleanup.png)

- **Plex**: Empty Trash, Clean Bundles, Optimize Database.
- **Jellyfin / Emby**: the server's own cleanup tasks, namely Optimize database and Clean Cache/Transcode/Log Directory, plus Clean Activity Log. Each shows when it last ran and the result, and shows progress while running.

## Removing a server

Remove a server in **Settings → Media Servers**. When you save:

- its libraries are removed from every library group, and
- Simposter deletes everything it had cached for that server (posters, logos, backdrops, scan data, retry-queue entries).

History and your saved poster files are kept. If you remove Plex, Simposter stops using any `PLEX_URL`/`PLEX_TOKEN` environment variables, so it doesn't reconnect on the next restart. Adding Plex back re-enables them.
