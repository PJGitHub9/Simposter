# Overlay Refresh

A poster's overlay can change after it's been sent: a better rating, a new list membership, a 4K upgrade, an edited overlay. **Overlay Refresh** (each library's **Tools** page in the sidebar) finds posters whose overlay would now come out differently and re-renders them.

![Overlay Refresh](../images/overlay-refresh.png)

- **Check for changes** lists the posters that would change, with the reason: what changed in the item's data, then the layers, e.g. "now on list Trending: added Trending frame" or "Audience rating 8.4 → 8.7: added High score". Only data that crossed one of the overlay's rules is named, so a rating moving from 8.4 to 8.5 without crossing a threshold isn't a change. It doesn't send anything.
- **Refresh changed posters** re-renders and sends those posters. **Re-send all** re-sends every tracked poster.
- **Posters and Title cards**: a TV library that draws overlays on its title cards has a **Title cards** part next to **Posters**, each with its own Check, Refresh and Re-send all, and the results are listed apart. **Refresh both now** does both, as a scheduled run does.
- **Schedule** runs it automatically (e.g. nightly). A scheduled run that changes nothing sends no notification.
- **Plex label**: posters refreshed on Plex get this label (default `Simposter-Overlay`), like Kometa's `Overlay` label.
- **Tracked posters** lists every poster Simposter is tracking, with the overlays each was sent with. Filter by an overlay to re-send just the posters that use it, or re-send one poster.
- **After editing an overlay**: when you save a changed overlay in the Overlay Manager, Simposter lists the tracked posters sent with it, per library, and offers to refresh them. Only posters whose overlay now looks different are re-sent. A title card overlay lists the shows whose title cards use it and the title card preset they get it from.

How it works and its limits:

- Only posters sent by Simposter since this feature existed are tracked. A poster is re-rendered from the artwork it was originally rendered from, not from what's on the server now.
- A poster keeps the overlays it was sent with. Turning an overlay on or off in a preset reaches already-sent posters the next time they're sent (use Re-send in Tracked posters).
- New data (resolution, file name, date added, media server ratings) arrives with library scans; MDBList ratings and lists arrive from MDBList.
- Runs are logged and send a summary notification (toggle "Overlay Refresh" in Settings → Notifications). A poster sent to several servers is listed once, with the servers.
- A TV library that draws overlays on its title cards has them checked in the same scheduled run, after the posters (see [Overlays on title cards](other-artwork.md#overlays-on-title-cards)).

## Scheduler

Overlay Manager → **Scheduler** sets how often the outside data overlays use is fetched again. These are the only settings that cost API calls:

- **Re-check ratings every N days** (default 45, or your old MDBList setting if you'd changed it): a rating older than this is fetched again, 100 items per request, only for items whose overlay uses a rating.
- **Re-check lists every N hours** (default 24): a list older than this is downloaded again. That's one request per page of the list (100 to 1,000 items a page depending on the service), not one per item, and only for lists an overlay uses. It applies to MDBList, WeTrakr, SIMKL and Floppy lists.

A file name, quality or edition doesn't need this: a library scan or webhook picks up those changes. Labels come from your last library scan.

**Refresh ratings & lists now** fetches everything due right away instead of waiting.

The section also lists every library group's **Overlay Refresh** schedule (below), with **Run now** and a link to each. Example: lists every 3 hours, ratings every 7 days and an hourly Overlay Refresh means lists are downloaded every 3 hours and each rating once a week, and the hourly run uses the stored values, fetching whatever is due first, so it makes no other API calls.

## Reading the overlay log

Each poster rendered with overlays writes one block to the log (the **Logs** page), for example:

```
[OVERLAY] Dune (2021): overlays 'Media Info' (81 layers); drew 3 of 81 layers
[OVERLAY]   Data: 4K, HEVC, TRUEHD, 8ch, TMDb ID 438631, file Dune (2021) {edition-IMAX} ... .mkv, ratings: none found
[OVERLAY]   Drew: Ultra-HD; IMAX; DV-HDR-TrueHD-Atmos
[OVERLAY]   Skipped 1080P: Resolution is 4k; needs: is 1080p
[OVERLAY]   Skipped Dolby Vision: hidden by DV-HDR-TrueHD-Atmos
```

- **Data** shows what the rules were checked against, and why something is missing (no MDBList key, no TMDb ID, no date added yet, "scan the library").
- **Skipped** lines give the first rule that didn't match with the item's actual value, another layer winning its badge set, or a hide rule. Up to 8 are listed; set the log level to DEBUG to see the rest.

If a layer you expect isn't drawn, this is the first place to look.
