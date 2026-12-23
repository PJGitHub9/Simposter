# History, retry queue and changes

The **History** page (under **Workspace** in the sidebar) has three tabs: every poster Simposter made or sent, the retry queue, and art that was changed on the server after Simposter sent it.

## History

![History](../images/history.png)

Every poster Simposter made or sent, one row each: a small picture of the poster (hover or click it to see it bigger), the title and year, **What happened** (with the fallback, error or saved file under it), the library, the preset (with its kind under it), the source (Manual, Batch, Webhook, Auto) and **When**. Filter by title, library, template, action, source or server.

## Retry queue

The **Retry Queue** tab lists titles waiting for better artwork, for example a textless poster or a logo that doesn't exist yet. They're tried again on a schedule and sent once the result matches your preset.

![Retry Queue](../images/history-retry.png)

When a poster is generated via batch, webhook, or auto-scan and the ideal template conditions aren't met (no clearlogo found, or no textless poster available), Simposter adds the item to a retry queue instead of leaving a compromise poster in place forever. A background job periodically re-attempts it and only re-sends to your servers once the ideal result is actually achieved — a retry that still doesn't meet spec updates the attempt count and leaves it queued, it never re-sends a worse result on top of nothing changing.

- **Toggle** on/off in Settings → Automation
- **Retry interval** — configurable in hours
- **Max attempts** — 0 = unlimited, or set a cap
- **Manual override** — sending a poster manually removes it from the queue immediately

Visible in **History → Retry Queue tab**, with per-item reason badges (*No Logo*, *Poster Fallback*, or *Both*), attempt count, and per-item **Retry Now**/**Dismiss** actions.

## Changed outside Simposter

**Changed Outside Simposter** lists posters, logos and backdrops that were replaced on the server after Simposter sent them (by Kometa, another app or by hand). For each one you can put Simposter's back or keep the server's. Switch to **List** to see one row per title with its servers as tags: tick several titles (or a whole heading) and put back or keep them all at once, or open a row to act on one server. You can also choose what happens automatically: list them, notify you, or put Simposter's back.

After Simposter sends a poster, logo or backdrop, it remembers what it looked like. When a library scan sees that the server's copy changed (Kometa adding an overlay, a manual edit, another tool), it compares the two and lists real changes under **History → Changed Outside Simposter**, with Simposter's version next to the server's. Small differences from the server re-saving or resizing the image don't count.

- Choose what happens when a change is found: don't check, only list it, list it and send a notification, or put Simposter's version back automatically. If another tool keeps changing it, the two will take turns, so automatic put-back is best used when nothing else manages that item's art.
- Per item: **Put Simposter's back** sends what Simposter last sent, **Keep server's** accepts the change and stops reporting it.
- A **Changed** badge marks these items on the Movies, TV Shows, Logos and Backdrops grids; click it to open the list.
- Collection posters are made by hand, so a changed collection poster is only reported: it's listed, and with notify or put-back chosen you get a notification. Simposter never puts a collection poster back or redraws it on its own; **Put Simposter's back** in the list still works when you press it.

Only art Simposter sent is tracked, and only from the version that added this onward.
