# History, backups and tools

The **History** page in the menu has four tabs: **Sent and made** (every poster Simposter made or sent), **Waiting for art**, **Changed on server** and **Runs**.

## History

![History](../images/history.png)

Every poster Simposter made or sent, one row each: a small picture of the poster (hover or click it to see it bigger), the title and year, **What happened** (with the fallback, error or saved file under it), the library, the design (with its kind under it), the source (Manual, Batch, Webhook, Auto) and **When**. Filter by title, library, template, action, source or server.

## Retry queue

The **Waiting for art** tab lists titles waiting for better artwork, for example a textless poster or a logo that doesn't exist yet. They're tried again on a schedule and sent once the result matches your design.

![Retry Queue](../images/retry-queue.png)

When a poster made by batch, webhook or auto-scan can't meet the template's ideal conditions (no clearlogo found, or no textless poster available), Simposter adds the item to a retry queue instead of leaving a compromise poster in place forever.

```mermaid
flowchart LR
  Q[In the retry queue] --> T[Background job tries again]
  T --> M{Ideal result now?}
  M -- yes --> S[Sent to your servers,<br/>leaves the queue]
  M -- no --> C[Attempt count goes up,<br/>stays queued, nothing re-sent]
  C --> T
```

- **Toggle** on/off in Settings → New titles
- **Retry interval** — configurable in hours
- **Max attempts** — 0 = unlimited, or set a cap
- **Manual override** — sending a poster manually removes it from the queue immediately

Visible in **History → Retry Queue tab**, with per-item reason badges (*No Logo*, *Poster Fallback*, or *Both*), attempt count, and per-item **Retry Now**/**Dismiss** actions.

## Changed outside Simposter

**Changed Outside Simposter** lists posters, logos and backdrops that were replaced on the server after Simposter sent them (by Kometa, another app or by hand).

- **For each one**: put Simposter's back, or keep the server's.
- **List** shows one row per title with its servers as tags: tick several titles (or a whole heading) and put back or keep them all at once, or open a row to act on one server.
- **What happens automatically**: list them, notify you, or put Simposter's back.

After Simposter sends a poster, logo or backdrop, it remembers what it looked like. When a library scan sees that the server's copy changed (Kometa adding an overlay, a manual edit, another tool), it compares the two and lists real changes under **History → Changed Outside Simposter**, with Simposter's version next to the server's. Small differences from the server re-saving or resizing the image don't count.

- Choose what happens when a change is found: don't check, only list it, list it and send a notification, or put Simposter's version back automatically. If another tool keeps changing it, the two will take turns, so automatic put-back is best used when nothing else manages that item's art.
- Per item: **Put Simposter's back** sends what Simposter last sent, **Keep server's** accepts the change and stops reporting it.
- A **Changed** badge marks these items on the Movies, TV Shows, Logos and Backdrops grids; click it to open the list.
- Collection posters are made by hand, so a changed collection poster is only reported: it's listed, and with notify or put-back chosen you get a notification. Simposter never puts a collection poster back or redraws it on its own; **Put Simposter's back** in the list still works when you press it.

Only art Simposter sent is tracked, and only from the version that added this onward.

## Backups and restore

Simposter keeps two kinds of backup, and they cover different things:

| Backup | What it saves | Where |
|--------|---------------|-------|
| **Artwork backups** | The posters, logos, backdrops and other art on your **media servers** | A library's **Tools → Backup / Restore** |
| **Settings backup** | Simposter's **own** settings, designs and database | **System → Backups** |

### Before Simposter: the setup wizard's backup

On a new install, the setup wizard's **Your existing titles** step has **Back up the artwork your servers have now** ticked. It saves every library's artwork as it is on the server, before Simposter changes anything:

- posters, season posters, logos and backdrops,
- square art (Plex) and thumb art (Jellyfin, Emby),
- with **Include episode title cards**, every episode's title card.

The step shows a rough size (about 2 MB per movie or show, 0.6 MB per season poster and 0.3 MB per title card) and the free space where Simposter keeps its settings. Once a library has a full backup, the size shown under **Full backups** comes from the real files in its newest one: the average per title, season poster and title card, times what the library has now. The image quality in Settings plays no part, because a backup keeps the files as the media server has them.

The backup runs in the background after **Finish**, four titles at a time. A library group's existing-titles run waits until its libraries are backed up, so nothing is changed without a copy:

- If the backup stops early or doesn't start, that run is skipped.
- A title whose artwork couldn't be saved (the server didn't answer, for example) is left as it is.
- If Simposter restarts before the backup is done, the rest isn't picked up again. A message says so, and the copy shows as **Stopped early**. Make a new backup, then use [Batch Edit](batch-edit.md) for those libraries.

The copy is called **Before Simposter** in **Backup / Restore**.

### Full backups

**Full backups**, at the top of a library's **Tools → Backup / Restore** page, copy every library at once: posters, season posters, logos, backdrops, square art, thumb art and, with **Include title cards**, every episode's title card.

![Backup / Restore](../images/backups.png)

- **Back up everything now** makes a new copy. The wizard's **Before Simposter** is the first one.
- Each copy is a dated folder under `config/backups/full-copies/` that later backups never change.
- **Delete** removes a copy you no longer need (not while it's still being made).

#### Restore from a full backup

1. Open a copy.
2. Pick a **Library** and which kinds of art to **Restore** (Posters, Season posters, Logos, Backdrops, Square art, Thumb art, Title cards).
3. Tick titles (or **Select shown**) and restore them, or use **Restore this library** or **Restore everything**.

![A full backup opened for restore](../images/backups-restore.png)

Each file goes back to the item it came from on the same server. A title the server re-added under a new id is found by title and year.

Restored posters stop being tracked by Overlay Refresh, so a refresh doesn't draw over them. Your library settings still apply the next time a title is sent.

### Per-library backups

Below the full backups, **Backup** saves one library group's current artwork, one kind at a time (posters, logos, backdrops, square or thumb art), for example before trying a new design on the whole library. For a TV library, **Include season posters** adds them. Each kind shows how many files are backed up and their size, and can be deleted on its own.

Unlike full backups, a per-library backup replaces its files every time you run it.

**Restore** lists what's in the backup folder for the kind you pick. Simposter matches each file name to a title in your library; **Review Restore Matches** shows the matches before anything is sent, and you can assign a file to another title by hand.

### Removing overlays

**Remove overlays** (in the poster editor, or per title and in bulk on [Overlay Refresh](../overlays/other-artwork.md#overlay-refresh)) puts back a clean copy for **Server's poster + overlays** posters.

A poster Simposter designed is drawn again from its source art without overlays. That's Simposter's design, not the poster the server had before: a full backup is how you get that one back. Title cards and thumb art with overlays on the server's own images get their clean copy back when you turn the overlays off.

### Settings backup

**System → Backups** has two ways to back up Simposter itself:

- **Settings backup**:
    - **Export backup** saves your settings, designs and overlays (with their badge images) in one JSON file.
    - **Include API keys and tokens** puts them in the file too. They're saved in plain text, so keep the file safe. Without them, restoring on the same install keeps your current keys, and a new install needs them entered again.
    - **Restore backup** replaces your current settings, designs and overlays with a backup. Caches, History and the retry queue aren't included: scan your libraries after restoring to rebuild the caches.
- **Full database**: **Download database** gives you a copy of the whole database as it is now (it includes your API keys). You can restore a `.db` or `.db.bak` file you downloaded earlier. **Saved copies** lists the copies Simposter makes by itself before each upgrade and before each restore, each with a **Download** link.

The copies made before an upgrade are also on disk in `config/settings/` as `simposter_<old version>.db.bak`.

To share a few designs instead of everything, use **Export** and **Import** on the [Designs](presets.md#the-designs-page) page.

## Library tools

Every library page has these at the top: **MediUX import**, **Batch Edit** and **Media Mirror** (when the library is on more than one server) as tabs, and **Overlay check** and **Files and backup** (Poster Import, Local Assets, Backup and restore) under **More**. Overlay check and Media Mirror are also listed on each group in Settings → Library groups, with a button to set them up.

### Overlay check

Re-renders posters whose overlay would now look different, for example when a rating changed, a movie was upgraded to 4K or a title joined a list.

| Button | What it does |
|---|---|
| **Check for changes** | Lists them without sending anything |
| **Update changed posters** | Sends them |
| **Check on a schedule** | Does it automatically |

Libraries that draw overlays on title cards or on the server's own thumb art get a **Title cards** or **Thumb art** part next to Posters, each with its own buttons. See [Overlay Refresh](../overlays/other-artwork.md#overlay-refresh) and [Overlays on the server's own thumb art](../overlays/other-artwork.md#overlays-on-the-servers-own-thumb-art).

![Overlay Refresh](../images/overlay-refresh.png)

### Media Mirror

Copies artwork from one server to the others in the group (for example Plex → Jellyfin), once or on a schedule. **Save and copy now** saves what is on the screen and copies it. The table below shows which title on each server matches. See [Media Mirror](../servers/index.md#media-mirror).

![Media Mirror](../images/media-mirror.png)

### Poster Import

Applies posters you've picked elsewhere, from a Kometa-style file with `url_poster` links: a Kometa metadata file (titles keyed by TMDb id, shows by TVDB id) or TPDbCollectionMaker's output (titles, seasons and collections). Paste or load the file, press **Check** to see which titles were found in this library group, then **Import**. Choose what happens to each poster:

![Poster Import](../images/poster-import.png)

- **Render with a design**: the poster becomes the background of a normal Simposter render (logo, text, effects, overlays).
- **Overlays only**: the title is set to Server's poster + overlays and the design's overlays are drawn on the poster.
- **Use as-is and leave alone**: the poster is uploaded unchanged and the title is set to Don't touch.

- **Collections** are always uploaded as-is.
- **Each linked image** is downloaded once and kept, and stays that title's poster: later renders and Overlay Refresh keep using it. The **Imported posters** tab lists them and can remove one.
- **Live files**: point at a file on the Simposter server, such as one of your Kometa metadata files, or at a link to a file someone shares (a GitHub file or Kometa's `git:` shorthand). It's read again on a schedule, and titles that are new or whose link changed are imported.
- **Ask before applying** shows the new or changed titles first, to import with **Apply**. Recommended for a file someone else edits.

### Local Assets

Lists the posters Simposter has saved to disk. You can filter by library and folder, change the thumbnail size, rename or delete files, and **resend** a saved poster to its server, or to any server in its library group, without re-rendering it.

### Backup / Restore

Copies the artwork on your servers to a folder so you can put it back later, one library at a time or every library at once. See [Backups and restore](#backups-and-restore).

![Backup / Restore](../images/backups.png)
