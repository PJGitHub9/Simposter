# Batch Edit

![Batch Edit](../images/batch-edit.png)

Batch Edit works on many titles at once.

!!! info "Batch Edit or a poster plan?"
    - **Create posters** here is **one time**: it makes a poster with the design you pick and sends it. The title's [poster plan](poster-plans.md) stays the same, and titles on MediUX or Don't touch are skipped unless you include them.
    - A **poster plan** is the lasting choice: where a title's poster comes from now and every time after (new art, overlay changes, upgrades). Set it for many titles with **Select** and **Set plan** on the Titles tab.

Pick what to do at the top (your choice is remembered):

| Mode | What it does |
|---|---|
| **Create posters** | Renders with a design |
| **Import from MediUX** | Sends creators' sets as they are and follows them (see [Following MediUX sets](mediux.md#following-mediux-sets)) |
| **Title cards** (TV libraries) | Makes episode title cards ([below](#title-cards)) |

Then tick titles on the left. The options and a preview are beside them; on a phone or small window, **Options** in the bar opens them.

The bar at the bottom says how many titles are picked and what they get, and has the one button that starts it, for all three modes. **Import from MediUX** also has **Walk me through it** there.

## Quick start: the whole library in one look

1. Open **Batch Edit** for the library.
2. Press **Select all** in the bar at the bottom.
3. Check the design and the servers under **Options**, then press **Make posters**.

Start with a few titles to check the result. Posters that couldn't get the artwork the design wants (no textless poster, no logo) go to the [retry queue](history.md) if retries are on.

## Create posters

Tick titles in the list. Filters help: sort, label, poster plan, "sent" and "saved" state, and a search box. **Select all** takes every title the filters show. Then check the **Options**:

1. **Design**: the design to render with.
2. **Send to**: each of the group's servers, and/or **Save to disk**.
3. **What to make**: **Show poster** and **Season posters** (TV), **Logos**, **Backdrops** and **Thumb art** (Jellyfin and Emby, with its own design choice).
4. **Plex labels to remove** when sending (only when Plex is ticked and the library has labels).

Press **Make posters for N titles**. A progress pop-up shows each title as it's done.

| Option | What it sends |
|---|---|
| **Send backdrops** | Each title's first backdrop without text, to the same servers as its poster |
| **Send thumb art** | Your thumb art design (or the poster design, fitted) on a 16:9 thumb over that backdrop, with the logo and no overlays, the same as the Thumb Art editor makes it before you move its sliders. Goes to the Jellyfin and Emby servers you ticked (Plex has no thumb art). The list next to it picks a thumb art design instead (see [Designs](presets.md)). While it's ticked, the Preview panel shows the thumb art under the poster. |

Both go after each title's poster.

Titles set to **Don't touch** or **MediUX** are skipped unless you tick **Include titles kept as the server's poster or from MediUX** (in the **Titles with another poster plan** box, shown only when such titles are selected). **Set poster plan...** changes the poster plan of every selected title: pick the plan, then its overlays if it has any, then press **Set plan** (**Set plan and send** for plans that start at once).

TV Batch Edit also has **Show poster** and **Season posters** under **What to make**.

### Results

**Results**, above the list, shows the last run for this library. An earlier run that went well is one line, with **Show**. It's kept on the server, so it's still there after a reload, on another device or after a restart, and a run still going when you open the page shows up when it finishes.

- **By default it lists only what needs attention**: titles that failed (and why), and titles a ticked server didn't get, per server ("Plex ✓, Jellyfin — not linked to this library's group"). A failed logo is listed even when its poster went through. For TV, the failing seasons are listed under their show.
- **Show all items** lists everything, including servers that simply don't have the title (shown grey, not counted as a problem). **Fallbacks**, **Skipped** and **Stopped** show those.
- **Past runs**: the last 10 for each library, from the list at the top right.
- **One batch at a time**: starting another while one is going is refused.
- **Each press runs once** (v2.1.14): if your computer sleeps during a long batch, the browser may send the same request again when it wakes. Simposter recognises the same press and doesn't run it again: you get the first run's result, or a note that it's still running. Closing or reloading the page during a run is fine; the run carries on and Batch Results shows it.

### Good to know

If Settings → Library groups's **Plex label to add** is set, every successfully-sent item in the batch gets tagged with it too — that's a global setting, not something you configure per batch run.

Batch rendering uses the **overlay cache** (pre-rendered effect layers) for a 3-5x speedup over a from-scratch render, and runs multiple items concurrently — see the tip in [Settings → General](../reference/settings.md#general) if a batch feels slow.

## Import from MediUX

Sends creators' sets as they are and follows them. It has its own walkthrough and choices; see [MediUX → In Batch Edit](mediux.md#in-batch-edit).

## Title cards

**Title cards** (TV Batch Edit) makes the selected shows' episode title cards in one go. Pick a design, select shows in the grid, then press the button in the bar at the bottom. The preview shows the first episode's card made with the design.

![Batch Edit for TV shows](../images/batch-edit-tv.png)

| You want | Use |
|---|---|
| Cards made with a title card design | **Make them with a title card design** (below) |
| Overlays on the cards your server already has | The library's **Overlay Refresh** (the library's Tools menu), from each show's label or tag rule or its library (**Settings → Library groups → Artwork → Title cards**) |
| MediUX title cards | **Import from MediUX**: tick **Title cards** there, and pick **Title card overlays** (each show's own choice, none, or a title card design's overlays) to draw a design's overlays on the creator's cards |

**Make them with a title card design**: every episode on your servers gets a card made with the design, its overlays included, the same as **Make title cards** in a show's Title cards.

- Shows go one at a time in the title card queue (the Activity pill shows it), and the list under the button says what each show got.
- **Leave cards that follow a MediUX set alone** (ticked by default) skips episodes whose card follows a creator's set. Untick it to replace those too; that stops them following, so the creator's updates no longer come in for those episodes.
- On a show that follows a MediUX title card set, a card made for an episode the set doesn't have yet is a **placeholder**: the creator's card replaces it once they add one. A card made over one the set has stops following it and stays.
- To swap a whole show's cards for new placeholders, use **Import from MediUX** with a title card fill and **Start over with these choices**.

More on designs, overlays and MediUX cards in [Title cards](title-cards.md).

Collections are never touched.
