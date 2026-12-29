# Backups and restore

Simposter keeps two kinds of backup, and they cover different things:

| Backup | What it saves | Where |
|--------|---------------|-------|
| **Artwork backups** | The posters, logos, backdrops and other art on your **media servers** | A library's **Tools → Backup / Restore** |
| **Settings backup** | Simposter's **own** settings, presets and database | **Settings → Advanced** |

## Before Simposter: the setup wizard's backup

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

## Full backups

**Full backups**, at the top of a library's **Tools → Backup / Restore** page, copy every library at once: posters, season posters, logos, backdrops, square art, thumb art and, with **Include title cards**, every episode's title card.

![Backup / Restore](../images/backups.png)

- **Back up everything now** makes a new copy. The wizard's **Before Simposter** is the first one.
- Each copy is a dated folder under `config/backups/full-copies/` that later backups never change.
- **Delete** removes a copy you no longer need (not while it's still being made).

### Restore from a full backup

1. Open a copy.
2. Pick a **Library** and which kinds of art to **Restore** (Posters, Season posters, Logos, Backdrops, Square art, Thumb art, Title cards).
3. Tick titles (or **Select shown**) and restore them, or use **Restore this library** or **Restore everything**.

![A full backup opened for restore](../images/backups-restore.png)

Each file goes back to the item it came from on the same server. A title the server re-added under a new id is found by title and year.

Restored posters stop being tracked by Overlay Refresh, so a refresh doesn't draw over them. Your library settings still apply the next time a title is sent.

## Per-library backups

Below the full backups, **Backup** saves one library group's current artwork, one kind at a time (posters, logos, backdrops, square or thumb art), for example before trying a new preset on the whole library. For a TV library, **Include season posters** adds them. Each kind shows how many files are backed up and their size, and can be deleted on its own.

Unlike full backups, a per-library backup replaces its files every time you run it.

**Restore** lists what's in the backup folder for the kind you pick. Simposter matches each file name to a title in your library; **Review Restore Matches** shows the matches before anything is sent, and you can assign a file to another title by hand.

## Removing overlays

**Remove overlays** (in the poster editor, or per title and in bulk on [Overlay Refresh](../overlays/refresh.md)) puts back a clean copy for **Keep the server's poster, add overlays** posters.

A poster Simposter designed is drawn again from its source art without overlays. That's Simposter's design, not the poster the server had before: a full backup is how you get that one back. Title cards and thumb art with overlays on the server's own images get their clean copy back when you turn the overlays off.

## Settings backup

**Settings → Advanced** has two ways to back up Simposter itself:

- **Settings backup**:
    - **Export backup** saves your settings, presets and overlays (with their badge images) in one JSON file.
    - **Include API keys and tokens** puts them in the file too. They're saved in plain text, so keep the file safe. Without them, restoring on the same install keeps your current keys, and a new install needs them entered again.
    - **Restore backup** replaces your current settings, presets and overlays with a backup. Caches, History and the retry queue aren't included: scan your libraries after restoring to rebuild the caches.
- **Full database**: **Download database** gives you a copy of the whole database as it is now (it includes your API keys). You can restore a `.db` or `.db.bak` file you downloaded earlier. **Saved copies** lists the copies Simposter makes by itself before each upgrade and before each restore, each with a **Download** link.

The copies made before an upgrade are also on disk in `config/settings/` as `simposter_<old version>.db.bak`.

To share a few presets instead of everything, use **Export** and **Import** on the [Presets](presets.md#the-presets-page) page.
