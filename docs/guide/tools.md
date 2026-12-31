# Library tools

The **Tools** page of each library group (in the sidebar, under the library) has these tabs: Overlay Refresh, Media Mirror, Poster Import, Local Assets and Backup / Restore.

## Overlay Refresh

Re-renders posters whose overlay would now look different, for example when a rating changed, a movie was upgraded to 4K or a title joined a list.

| Button | What it does |
|---|---|
| **Check for changes** | Lists them without sending anything |
| **Refresh changed posters** | Sends them |
| **Refresh on a schedule** | Does it automatically |

Libraries that draw overlays on title cards or on the server's own thumb art get a **Title cards** or **Thumb art** part next to Posters, each with its own buttons. See [Overlay Refresh](../overlays/refresh.md) and [Overlays on the server's own thumb art](../overlays/other-artwork.md#overlays-on-the-servers-own-thumb-art).

![Overlay Refresh](../images/overlay-refresh.png)

## Media Mirror

Copies artwork from one server to the others in the group (for example Plex → Jellyfin), once or on a schedule. The table below confirms which title on each server matches. See [Media Mirror](../servers/media-mirror.md).

![Media Mirror](../images/media-mirror.png)

## Poster Import

Applies posters you've picked elsewhere, from a Kometa-style file with `url_poster` links: a Kometa metadata file (titles keyed by TMDb id, shows by TVDB id) or TPDbCollectionMaker's output (titles, seasons and collections). Paste or load the file, press **Check** to see which titles were found in this library group, then **Import**. Choose what happens to each poster:

![Poster Import](../images/poster-import.png)

- **Render with a preset**: the poster becomes the background of a normal Simposter render (logo, text, effects, overlays).
- **Overlays only**: the title is set to Keep the server's poster, add overlays and the preset's overlays are drawn on the poster.
- **Use as-is and leave alone**: the poster is uploaded unchanged and the title is set to Keep server poster.

- **Collections** are always uploaded as-is.
- **Each linked image** is downloaded once and kept, and stays that title's poster: later renders and Overlay Refresh keep using it. The **Imported posters** tab lists them and can remove one.
- **Live files**: point at a file on the Simposter server, such as one of your Kometa metadata files, or at a link to a file someone shares (a GitHub file or Kometa's `git:` shorthand). It's read again on a schedule, and titles that are new or whose link changed are imported.
- **Ask before applying** shows the new or changed titles first, to import with **Apply**. Recommended for a file someone else edits.

## Local Assets

Lists the posters Simposter has saved to disk. You can filter by library and folder, change the thumbnail size, rename or delete files, and **resend** a saved poster to its server, or to any server in its library group, without re-rendering it.

## Backup / Restore

Copies the artwork on your servers to a folder so you can put it back later, one library at a time or every library at once. See [Backups and restore](backups.md).

![Backup / Restore](../images/backups.png)
