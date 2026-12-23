# Batch Edit

![Batch Edit](../images/batch-edit.png)

Batch Edit works on many titles at once. Pick what to do at the top: **Create posters** (render with a preset), **Import from MediUX** (send creators' sets as they are and follow them, see [Following MediUX sets](mediux.md#following-mediux-sets)) or, in TV libraries, **Title cards** (below). Your choice is remembered. Once you tick titles, a bar stays at the bottom of the window with how many are picked, **Select all** and **Clear**, the preset, **Change settings** (back to the top) and **Process**. In **Import from MediUX** the bar shows a one-line summary of your choices, **Walk me through it**, **See results** after a run, and **Import**, the only Import button.

## Quick start: the whole library in one look

1. Open **Batch Edit** for the library.
2. Pick the preset, tick your servers under **Send to**.
3. **Select All**, then **Process**.

Start with a few titles to check the result. Posters that couldn't get the artwork the preset wants (no textless poster, no logo) go to the [retry queue](history.md) if retries are on.

## Create posters

The tab reads top to bottom, in boxes like the other two tabs:

1. **Preset**: the preset to render with.
2. **Send to**: each of the group's servers, and/or **Save to disk**.
3. **What to make**: **Show poster** and **Season posters** (TV), **Logos**, **Backdrops** and **Thumb art** (Jellyfin and Emby, with its own preset choice).
4. **Plex labels to remove** when sending (only when Plex is ticked and the library has labels).
5. Select titles in the grid below. Filters help: sort, label, poster plan, "sent" and "saved" state, and a search box. **Select All** selects every title the filters show.
6. Click **Make posters for N titles**. A progress pop-up shows each title as it's done.

**Send backdrops** sends each title's first backdrop without text to the same servers as its poster. **Send thumb art** renders your thumb art preset (or the poster preset, fitted) on a 16:9 thumb over that backdrop, with the logo and no overlays, the same as the Thumb Art editor makes it before you move its sliders, and sends it to the Jellyfin and Emby servers you ticked (Plex has no thumb art). The list next to it picks a thumb art preset instead (see [Presets](presets.md)). While it's ticked, the Preview panel shows the thumb art under the poster. Both go after each title's poster.

Titles set to **Keep server poster** or **MediUX** are skipped unless you tick **Include titles kept as the server's poster or from MediUX** (in the **Titles with another poster plan** box, shown only when such titles are selected). **Set poster plan...** changes the poster plan of every selected title.

TV Batch Edit also has **Show poster** and **Season posters** under **What to make**.

### Batch Results

**Batch Results** above the grid shows the last run for this library, kept on the server, so it's still there after a reload, on another device or after a restart, and a run still going when you open the page shows up when it finishes. It lists only what needs attention: titles that failed (and why), and titles a ticked server didn't get, per server ("Plex ✓, Jellyfin — not linked to this library's group"). A failed logo is listed even when its poster went through. For TV, the failing seasons are listed under their show. Tick **Show all items** for the full list, including servers that simply don't have the title (shown grey, not counted as a problem), or **Fallbacks**, **Skipped** and **Stopped** for those. The last 10 runs for each library can be picked from the list at the top right. Only one batch runs at a time; starting another while one is going is refused.

### Good to know

If Settings → Automation's **Plex label to add** is set, every successfully-sent item in the batch gets tagged with it too — that's a global setting, not something you configure per batch run.

Batch rendering uses the **overlay cache** (pre-rendered effect layers) for a 3-5x speedup over a from-scratch render, and runs multiple items concurrently — see the concurrency tip in [Getting Started → Settings Reference](../reference/settings.md) if a batch feels slow.

## Import from MediUX

Sends creators' sets as they are and follows them. It has its own walkthrough and choices; see [MediUX → In Batch Edit](mediux.md#in-batch-edit).

## Title cards

**Title cards** (TV Batch Edit): makes the selected shows' episode title cards in one go. Pick a preset, select shows in the grid, then press the button under the choices. The preview shows the first episode's card made with the preset:

- **Make them with a title card preset**: every episode on your servers gets a card made with the preset you pick, its overlays included, the same as **Make title cards** in a show's Title cards. Shows go one at a time in the title card queue (the Activity pill shows it), and the list under the button says what each show got. **Leave cards that follow a MediUX set alone** (ticked by default) skips episodes whose card follows a creator's set; untick it to replace those too, which stops them following, so the creator's updates no longer come in for those episodes. On a show that follows a MediUX title card set, a card made for an episode the set doesn't have yet is a placeholder: the creator's card replaces it once they add one. A card made over one the set has stops following it and stays. To swap a whole show's cards for new placeholders, use **Import from MediUX** with a title card fill and **Start over with these choices**.
- Overlays on the title cards your server already has are drawn by the library's **Overlay Refresh** (the library's Tools menu), from each show's label or tag rule or its library (**Settings → Libraries → Artwork → Title cards**).
- MediUX title cards come from **Import from MediUX**: tick **Title cards** there, and pick **Title card overlays** (each show's own choice, none, or a title card preset's overlays) to draw a preset's overlays on the creator's cards.

More on presets, overlays and MediUX cards in [Title cards](title-cards.md).

Collections are never touched.
