# Overlay check, title cards, thumb art and spoiler blur

Overlays aren't only for posters Simposter designs. They can go on another app's poster, on episode title cards and on thumb art, including the images already on your server.

Overlays on another app's poster are a poster plan: see [Posters from another app](../guide/poster-plans.md#posters-from-another-app).

## Overlays on title cards

A TV library can keep the title cards the media server already has (each episode's own image) and draw overlays on them, the way Maintainerr puts its leaving badge on episode images. It works like poster overlays: you make **title card overlays**, put them in a **title card design**, and give shows that design for their title cards, next to their poster design.

![Overlays, Title cards tab](../images/overlays-title-cards.png)

1. In **Overlays**, open the **Title cards** tab and press **New title card overlay**. It previews at 16:9 (the 2000x1125 card).
2. In **Designs → Title cards**, open a design (or make one) and add the overlays on its **Overlays** tab. Only title card overlays are offered there, and only poster overlays in poster designs. The top of the list is drawn on top.
3. In **Settings → Library groups**, edit the TV group, and in **Artwork** set **Title cards** to **From: Keep the server's** and **Overlays** to that design. Or give it to some shows only with a label or tag rule: **Title cards: Keep the server's, with overlays** and the design.

Title cards Simposter designs with the design get the same overlays. In the **title card designer** they're on the **Extras** tab (**Overlays**), and the preview draws them on the episode you pick, with that episode's values. Each card made with the design is drawn for its own episode, and Overlay check keeps it current (below).

### Values on a card

An episode's card is checked like a poster of its season: the show's ids, ratings and media info, its Maintainerr leaving date and its Seerr request.

- **Maintainerr**: the episode's own collections come first (an **episode** collection such as "Episodes Leaving Plex"), then its season's and its show's.
- **Text variables** (Insert value → Episode): `{episode_code}` (S01E05), `{episode_title}`, `{episode}` and `{season_number}`.
- **The Poster rule** is **Title card** for a title card, so a layer with "Poster is Series poster" isn't drawn on cards, and "Poster is Title card" keeps a layer to cards only.
- A card where no layer applies is left as the server has it.

### Designing a card overlay

- It previews at 16:9 (the 2000x1125 card) on a TV show you pick (only TV libraries are listed) and the **Episode** you pick: that episode's own title card as the server has it, with its code, title and values (its Maintainerr collections included). The show's backdrop stands in when the episodes can't be listed.
- **Enlarge**, in the preview's corner, shows it bigger.
- Layers are placed as on the card that gets sent: Kometa-style layers keep to their edges and scale with the card's height; Simposter's own layers sit at the same fractions of the card with the same font sizes.

### When cards are drawn

| Trigger | What happens |
|---|---|
| Every [Overlay check](#overlay-refresh) run of the library group | Goes through the title cards after the posters, and only uploads the cards whose overlay changed. Give the library group a scheduled Overlay check, daily for `{leaving}`. |
| Saving a title card overlay, or a title card design's overlays | Offers to refresh the shows that use it |
| A new episode | Gets its card a couple of minutes after Sonarr or Tautulli reports it, and once more 15 minutes later in case the server fetches the episode's image after the file |

### Clean copies of cards

| Card | Its clean copy |
|---|---|
| **The server's own image** | Kept in `config/originals/title_cards/`, as with [posters from another app](../guide/poster-plans.md#posters-from-another-app). The overlays are always drawn on that copy. A run only downloads an episode's image when the server says it changed: a new image (the server fetched one, or another app changed it) becomes the new clean copy and gets the overlays again; the same card re-encoded changes nothing. When two servers have the same card, both copies are one file on disk. **System → Storage** has a **Leftover title card bases** category for shows that left the library. |
| **A card Simposter designed** with a title card design | The card as designed. When what the design's overlays show changes (the episode joins or leaves a Maintainerr collection, or the design's overlays change), Overlay check draws them again on that copy; when none applies the card goes back to the design. Turning a library's overlays off doesn't touch designed cards. |
| **A creator's MediUX card** | The creator's card, which stays followed (below) |

### MediUX title cards

A show whose title cards come from MediUX can have a title card design's overlays drawn on the creator's cards. This is separate from the poster's overlays, so you can have MediUX posters with Simposter overlays, MediUX title cards with Simposter overlays, or both.

Pick the design in one of three places; **the first one set wins**:

1. **The title's page**: when you import a MediUX set, **Overlays on the title cards** (and **Overlays on the poster** for the poster). It starts on the show's own choice; picking something else is kept for that show.
2. **A rule**: a label or tag rule with **MediUX** or **MediUX + overlays** has **Title card overlays** (the library's, or from a title card design). A **MediUX + overlays** rule also has **Poster overlays**, its own poster overlay design instead of the library's.
3. **The library**: **Artwork**, **Title cards: From MediUX**, **Overlays**. Used while the library's posters come from MediUX, or for Simposter design shows when the library's title cards are **From MediUX** (with any poster choice).

Overlay check redraws their overlays when what they show changes, draws them on cards sent before you picked a design, and puts the creator's card back when you turn them off. New cards from the set get them as they arrive. Don't touch shows keep these cards current too.

### Other details

- **Left alone**: title cards from a MediUX set without card overlays, the server's own cards in a Don't touch or MediUX show, and a MediUX card changed outside Simposter. A show whose artwork plan can't be read is left as it is and listed as failed.
- **A card made with a title card design, replaced on the server since** (for example by a metadata refresh in Jellyfin): when the show keeps the server's title cards with overlays, **Update changed title cards** and scheduled runs take the server's new image and draw the overlays on that. **Re-send all** doesn't look at the server: it sends Simposter's card again.
- **Refresh button**: on a show's **Title cards** tab, each card has a refresh button in its corner.

    | Card | What the refresh does |
    |---|---|
    | Followed from a MediUX set | Checks MediUX now and brings in the creator's newest card, with your card overlays |
    | Made with a title card design | Makes it again with the episode's newest picture and name |
    | The server's own | Reads it again from your server, and checks and draws its overlays when the library draws them. Simposter can't bring in a newer image for a card it didn't send. |

- **Turning it off**: set Overlays back to None (or a rule's Title cards to Don't send or Send them). The next Overlay check run puts each episode's own image back.
- **After you edit an overlay or a title card design**: the refresh Simposter offers only lists the shows whose title cards the edit can change: cards that showed that overlay at their last check (restyled, moved, or no longer matching) and cards whose values match the overlay's rules as saved now. The other shows are left out, and the offer says how many. When Simposter can't tell (a rule on a value it didn't note, an overlay with groups or suppress, or cards not checked since v2.2.0-beta.31), those cards are checked as before. A card that gets closer to a date in a rule (a Maintainerr removal date) isn't an edit: the scheduled refresh picks it up.
- **Results**: the run lists each card as "Show S01E05", and the Overlay check page counts the title cards that have overlays. **Re-send all** draws every card again, and the check's own update button includes the title cards it found. Re-sending or removing selected posters leaves the title cards alone.

## Overlays on thumb art

Thumb art (the 16:9 image Jellyfin and Emby show for a movie or show) can carry overlays too, made the same way:

![Thumb art](../images/thumb-art.png)

1. In **Overlays → Title cards**, switch to **Thumb art** and press **New thumb art overlay**. It previews at 16:9 (2000x1125) on the backdrop of the title you pick.
2. In **Designs → Other art**, open a thumb art design (or make one) and add the overlays on its **Overlays** tab, or in the **thumb art designer** on the **Extras** tab. Only thumb art overlays are offered there. The top of the list is drawn on top.

They're drawn on all thumb art Simposter makes with the design (the designer, a title's Thumb art tab, Batch Edit and auto-send), on top of the design, with the title's own values for each server copy, as a poster's overlays are. In Batch Edit and the designer, a poster design fitted to 16:9 draws no overlays, since its overlays are made for posters. Thumb art made with a design that has overlays is drawn again only when you send it again.

### Overlays on the server's own thumb art

A library can also keep the thumb art Jellyfin or Emby already has and draw a thumb art design's overlays on it.

- **For a library**: in its **Artwork** box, set **Thumb art → From** to **Keep the server's** and pick **Overlays from** a thumb art design.
- **For some titles**: a label or tag rule, under **Other pieces**, sets **Thumb art** to **Keep the server's, with overlays** and the design.

**Overlay check** looks after them:

- The library's Overlay check page has a **Thumb art** part next to Posters (and Title cards), with its own buttons. A scheduled check runs it after the posters.
- Simposter keeps a clean copy of each title's thumb art and always draws on that copy, so overlays never stack. If the server gets a new thumb art image, the next check takes it as the new clean copy.
- New titles get their overlays at the next check. Turning the setting off puts the server's own images back at the next check.
- Saving a thumb art design or a thumb art overlay offers to refresh the titles that use it.

**Not covered**: thumb art Simposter made and sent itself (its overlays come from the design it was made with), and titles a rule or a hand choice set to be left alone. This works on Jellyfin and Emby only (Silo uses the backdrop as its thumb art).

## Spoiler blur

Title cards can give away an episode before you've watched it. The spoiler blur blurs the card and hides its name until the episode is watched, then puts the card back sharp. Added in v2.1.0.

Add one from **Overlays → Ready-made overlays**, then tick it in a title card design (or in the library's title card overlays).

| Overlay | Blurs | Until | Servers |
| --- | --- | --- | --- |
| **Spoiler blur - one person** | Each episode the person hasn't watched | That person watches it | Plex, Jellyfin, Emby, Silo |
| **Spoiler blur - show label** | Every episode of the show | You remove the label `spoiler` | Plex (labels are Plex only) |

Both draw a strong blur over the whole card (which hides the episode name too), then the episode code (`S01E05`) sharp on top. The one-person version adds "Not watched yet".

### Pick the person

A title card is one image that everyone on the server sees, so "watched" has to follow one person.

1. Open **Spoiler blur - one person** in the Overlays page.
2. In its whole-overlay rule **Watched by is not**, pick the person from the list (it lists everyone on your servers). Until you do, nothing is blurred.
3. Save. To follow someone else in another library, duplicate the overlay and pick that person.

The name is matched without case. If the same person has a different name on another server (EnglandPJ on Plex, PJ97 on Silo), list both, separated by a comma: `EnglandPJ, PJ97`. Each server uses the name it has, and the card is sharp once that person has watched the episode there.

The preview's **Example values** use the **Watched the episode** test value, not your server. Pick **A real show** to see the card as it will be drawn.

### Where "watched" comes from

| Server | Who can be picked | How Simposter knows they watched |
| --- | --- | --- |
| Plex | Every account on the server (Settings → Users) | The owner: Plex's watched mark. Anyone else: their play history on the server |
| Jellyfin / Emby | Every user | Their played mark |
| Silo | Every profile | The profile's watched mark. A profile with a PIN can't be read, except the main profile when its PIN is in Settings → Connections |

If Simposter can't tell (the person isn't on that server, or the server can't be reached), the card is **not** blurred, and the render log says why.

### When the card turns sharp

| Trigger | Delay | Setup |
| --- | --- | --- |
| Tautulli webhook (Plex) | About 20 seconds | Add `"username": "{username}"` and `"grandparent_rating_key": "{grandparent_rating_key}"` to the Tautulli webhook's JSON, and turn on its **Watched** trigger. Only the person you picked counts; anyone else watching changes nothing |
| Jellyfin's Webhook plugin | About 20 seconds | See [Jellyfin](#jellyfin) below. Only the person you picked counts. Marking an episode unwatched blurs its card again |
| Overlay check | Its schedule | Nothing: every scheduled run checks the watched state again (all servers, including Jellyfin, Emby and Silo). Overlay check is off until you turn it on with a schedule |

The Tautulli webhook doesn't need `watched` in its `event_types` for this, so it doesn't redraw posters when someone watches.

Emby and Silo have no instant trigger yet, so their cards turn sharp on the next Overlay check.

#### Jellyfin

Install **Webhook** from Jellyfin's plugin catalog (Dashboard → Plugins → Catalog), restart Jellyfin, then in Dashboard → Plugins → Webhook:

1. **Server Url**: your Jellyfin address (any value works for Simposter).
2. **Add Generic Destination**:
    - **Webhook Url**: `http://your-simposter:8003/api/webhook/jellyfin` (Settings → New titles → **Make a webhook URL by hand**, with **Show advanced** on, makes it for you).
    - **Notification Type**: tick **Playback Stop** and **User Data Saved**.
    - **Item Type**: tick **Episodes**.
    - Tick **Send All Properties (ignores template)**.
    - If you set a webhook secret in Simposter, add a request header `X-Webhook-Secret` with it.
3. Save.

Playback Stop counts when the episode was played to the end; User Data Saved counts when it's marked watched or unwatched by hand. Every other event is ignored, and so is anyone a **Watched by** rule doesn't name. The webhook only checks title cards: it never makes posters.

To check it, play an episode to the end (or mark one watched) as the person you picked: Simposter's log shows a `[JELLYFIN_WEBHOOK]` line saying what it did. With `?test=true` on the address it only says what it would do.

### Your own rules

`watched_by` is a rule field in the overlay editor (group Item): **Watched by is not Sam** draws a layer until Sam has watched the episode; **Watched by is Sam** draws it once Sam has. It only works on title cards. The preview has a **Watched the episode** test value to see both states.

## Overlay check {#overlay-refresh}

A poster's overlay can change after it's been sent: a better rating, a new list membership, a 4K upgrade, an edited overlay. **Overlay check** (a library's **More** tab) finds posters whose overlay would now come out differently and re-renders them.

![Overlay check](../images/overlay-refresh.png)

- **Check for changes** lists the posters that would change, with the reason: what changed in the item's data, then the layers, e.g. "now on list Trending: added Trending frame" or "Audience rating 8.4 → 8.7: added High score". Only data that crossed one of the overlay's rules is named, so a rating moving from 8.4 to 8.5 without crossing a threshold isn't a change. It doesn't send anything.
- **Update changed posters** re-renders and sends those posters. **Re-send all** re-sends every tracked poster.
- **Posters and Title cards**: a TV library that draws overlays on its title cards has a **Title cards** part next to **Posters**, each with its own buttons and results. **Update both now** does both, as a scheduled run does.
- **Check on a schedule** runs it by itself (say, every night). A scheduled run that changes nothing sends no notification.
- **Plex label**: posters refreshed on Plex get this label (default `Simposter-Overlay`), like Kometa's `Overlay` label.
- **Tracked posters** lists every poster Simposter is tracking, with the overlays each was sent with. Filter by an overlay to re-send just the posters that use it, or re-send one poster.
- **One title, or a few**: **Check overlays** on a title's page, or under **Select** on the library, checks just those. A poster you sent by hand and kept (**Keep mine**) keeps getting its overlays updated too.
- **After editing an overlay**: when you save a changed overlay in the Overlays page, Simposter lists the tracked posters sent with it, per library, and offers to refresh them. Only posters whose overlay now looks different are re-sent. A title card overlay lists the shows whose title cards use it and the title card design they get it from.

How it works and its limits:

- Only posters sent by Simposter since this feature existed are tracked. A poster is re-rendered from the artwork it was originally rendered from, not from what's on the server now.
- A poster keeps the overlays it was sent with. Turning an overlay on or off in a design reaches already-sent posters the next time they're sent (use Re-send in Tracked posters).
- New data (resolution, file name, date added, media server ratings) arrives with library scans; MDBList ratings and lists arrive from MDBList.
- Runs are logged and send a summary notification (toggle "Overlay check" in Settings → Notifications). A poster sent to several servers is listed once, with the servers.
- A TV library that draws overlays on its title cards has them checked in the same scheduled run, after the posters (see [Overlays on title cards](#overlays-on-title-cards)).

### Scheduler

Overlays page → **Scheduler** sets how often the outside data overlays use is fetched again. These are the only settings that cost API calls:

- **Re-check ratings every N days** (default 45, or your old MDBList setting if you'd changed it): a rating older than this is fetched again, 100 items per request, only for items whose overlay uses a rating.
- **Re-check lists every N hours** (default 24): a list older than this is downloaded again. That's one request per page of the list (100 to 1,000 items a page depending on the service), not one per item, and only for lists an overlay uses. It applies to MDBList, WeTrakr, SIMKL and Floppy lists.

A file name, quality or edition doesn't need this: a library scan or webhook picks up those changes. Labels come from your last library scan.

**Refresh ratings & lists now** fetches everything due right away instead of waiting.

The section also lists every library group's **Overlay check** schedule (below), with **Run now** and a link to each. Example: lists every 3 hours, ratings every 7 days and an hourly Overlay check means lists are downloaded every 3 hours and each rating once a week, and the hourly run uses the stored values, fetching whatever is due first, so it makes no other API calls.

### Reading the overlay log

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
