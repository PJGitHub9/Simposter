# Title cards

A **title card** is an episode's own image: the 16:9 picture shown for each episode of a TV show. Simposter can make them with your own design, import them from a MediUX creator's set and follow it, or draw your overlays on the cards your server already has.

| Server | Where the title card shows |
|--------|----------------------------|
| Plex | The episode thumbnail |
| Jellyfin, Emby | The episode's main image |
| Silo | The episode's still (Silo versions with episode images; an older Silo is left out) |

Title cards are for TV libraries only. Movie libraries never get them.

## Ways to get title cards

| You want | Use |
|----------|-----|
| Your own design on every episode of one show | [Make them with a title card design](#make-title-cards-for-one-show) in the show's title window |
| Your own design on many shows at once | [Batch Edit → Title cards](#in-batch-edit) |
| One episode tuned by hand | [Edit one title card by hand](#edit-one-title-card-by-hand) |
| A MediUX creator's cards, kept up to date | [Import from a MediUX set](#mediux-title-cards) |
| Cards for new episodes as they arrive | The library's [artwork plan](#title-cards-for-new-episodes) |
| Your overlays on the cards the server already has | [Overlays on title cards](../overlays/other-artwork.md#overlays-on-title-cards) |

## Title card designs

A **title card design** is a saved look for title cards, the same way a poster design is a look for posters. Create one on the **Designs** page with **New design** on the **Title card** card: give it a name and start from the defaults (the episode still, the logo top left, and the episode code and name at the bottom) or from one of your thumb art or title card designs. The designer opens straight away.

### The title card designer

The designer works like the [thumb art designer](presets.md#thumb-art-designs), with a big live preview:

- Pick a show to preview on, then a **Season** and **Episode** under the preview. The background strip starts with that episode's **still**, then the show's backdrops.
- The tabs on the right (**Backdrop**, **Logo**, **Text**, **Extras**) hold the design's settings, and the preview follows each change.
- **Boxes** shows the logo box and the text boxes on the preview: drag a box to move it, or drag its corner to resize it.
- **Save** updates the design, **Save as new** keeps the original and makes a copy, and **Undo changes** goes back to what's saved.

The show, episode and backdrop you pick are only for the preview. Each episode gets its own still when cards are made.

### Text values

The text can use these values, filled in for each episode:

| Value | Becomes |
|-------|---------|
| `{episode_title}` | The episode's name |
| `{episode_code}` | The season and episode code, like S01E05 |
| `{episode}` | The episode number |
| `{season number}` | The season number |
| `{season}` | "Season 1", or "Specials" |
| `{season name}` | The season's own name on TMDb |
| `{title}` | The show's name |

### Second text box

**Text → Second text box** adds a second block of text with its own place and look. A common use: the episode name big in the main text (`{episode_title}`) and the episode code small in the second box (`{episode_code}`).

- Turn on the main custom text first, then **Second text box on**. Turning it on fills its empty fields with a starting point: `{episode_code}` at 48 px, centred a little below the middle.
- It has its own **Text**, **Font**, **Font size**, **Font weight**, **Text color**, **Text align**, **Text case**, **Letter spacing** and box (width, height, position and alignment).
- A style you leave empty (or set to **Same as main text**) follows the main text. The shadow and outline are shared with the main text.
- Its box shows on the preview as **Text 2**, and you can drag and resize it like the others.
- It uses the same values as the main text (see [Text values](#text-values)).

The second box goes out everywhere the design is used: cards made from a show, Batch Edit, automatic cards for new episodes, MediUX fill-ins and previews. A title card design made before v1.9.169 looks exactly the same until you turn the second box on.

### Overlays on your cards

**Extras → Overlays** in the designer (or the design's **Overlays** tab on the Designs page) adds **title card overlays**, drawn on every card made with the design, each with its own episode's values. Overlay Refresh keeps them current, for example when an episode joins a Maintainerr collection. See [Overlays on title cards](../overlays/other-artwork.md#overlays-on-title-cards).

## Make title cards for one show

Open the show's [title window](interface.md#the-title-window). Its **Title cards** section shows one season at a time (pick it with the S1, S2 chips), with each episode's card on your servers now.

![Title cards in the title window](../images/title-cards.png)

Under the MediUX part of the section, **Or make your own with a title card design** lists your title card designs. Pick one, then the current season or **All seasons**, and press **Make N title cards**.

- Each episode gets its own card, drawn from its TMDb still. With no TMDb key, or no still there, it's drawn on the episode's own picture on your media server (Jellyfin and Emby also look it up online when a card already replaced it), and only then on the show's first textless backdrop. Each card has the show's logo and the design's text. It goes to every server that has the show.
- The job waits its turn behind other title card jobs, like an import. The Activity pill shows its progress.
- History has one line per server, for example **Title cards on Jellyfin: 8 title cards made with Clean card**.
- MediUX title cards you followed for those episodes stop being followed, so they aren't replaced later.

**Design** opens the title card designer for this show (or **Design a title card design** when you have none yet).

## Edit one title card by hand

Click an episode's card in the Title cards section (it says **Edit** when you point at it) to open the title card designer on that episode.

1. Pick the background (the episode's still or one of the show's backdrops) and the logo, and change anything on the tabs.
2. Press **Send to S01E05** (the episode's code). The card goes, as it looks now, to every server that has that episode.

Good to know:

- You don't need to save the design first, and the design isn't changed unless you press **Save**.
- A MediUX title card followed for that episode stops being followed.
- Switch to another episode with the Season and Episode pickers and send that one too.
- Title card overlays on the **Extras** tab show in the preview with that episode's values and go out with the card; if you changed them without saving the design, the card keeps them as sent.
- History says **S01E05 title card made by hand**.

## In Batch Edit

In a TV library, **Batch Edit → Title cards** makes the selected shows' cards in one go with a title card design, overlays included. **Leave cards that follow a MediUX set alone** (ticked by default) skips episodes whose card follows a creator's set. See [Batch Edit → Title cards](batch-edit.md) for the details.

![Batch Edit for TV shows](../images/batch-edit-tv.png)

## MediUX title cards

Many MediUX show sets have a title card for every episode. In the show's title window, their cards in the set list say how many, and the **Title cards** chip in **Has** shows only those sets.

1. Pick a set (or use the creator buttons in the Title cards section) and switch to **After import**. Each episode shows the set's card, with the current one in the corner.
2. Click a card to tick or untick it, or use **Tick all** / **Untick all** for the season.
3. Press **Import N title cards from** *creator*. The ticked cards go to every server that has the show, and Simposter follows them. If another show's title cards are still importing, it waits its turn and the button says **Queued, N ahead**.

From then on, a card the creator changes or adds arrives on its own, and a new episode gets its card when it shows up on your server. Episodes the set has no card for keep theirs. **Stop following title cards** keeps the cards but stops the updates.

Each card says where it came from:

- **Following** *creator*, with a **Set followed** badge: it follows a set.
- **Made in Simposter**: made with a title card design or the designer. **Made in Simposter · pending set upgrade** means the creator you follow has no card for that episode yet.
- **Server's own**: anything else.

History has one line per import and server (not one per card), for example **Title cards on Plex: 10 title cards from tallinex (6 new, 4 replaced willtong93's)**. Its Source says Manual, MediUX first or MediUX follow. Its picture is the first card; click it to see up to ten of the cards sent. A run of more than ten shows the first ten, and **Open the show** shows every card.

Batch Edit's **Import from MediUX** and the boxset window (TV libraries) have a **Title cards** piece that does the same for many shows, with a **Title card overlays** choice to draw a design's overlays on the creator's cards. See [MediUX](mediux.md).

### New episodes and upgrades

- **New episodes**: when a followed show gets a new episode, its card from the set is sent as soon as Simposter sees the episode: at the end of a library scan, or a couple of minutes after a Sonarr import or a Tautulli "added" notification (tried again 15 minutes later if the server hasn't picked the file up yet). Otherwise the nightly check sends it.
- **Upgrades**: when Sonarr imports a new file for an episode that already has its card, the server can drop the card, so Simposter sends it again (a couple of minutes after the import, and once more 15 minutes later).
- **Notifications**: a card sent for a new episode, or sent again after an upgrade, gets its own notification with the card as a small picture.

### When a card is changed on the server

If a followed card is replaced on a server (by Kometa, another app or by hand), the next TV scan notices it and follows your **Changed outside Simposter** choice in History:

- With **List** or **Notify**, the episode shows **Changed on** *server* in the title window and in History's **Changed Outside Simposter** tab (under **Title cards**, with **Put Simposter's back** and **Keep server's**). Importing it again also puts the card back.
- With **Resend**, Simposter puts it back on its own.

## Title cards for new episodes

Each TV library's [artwork plan](poster-plans.md#the-boxes) (**Settings → Library groups → Edit → Artwork**) has a **Title cards** box that decides what new shows and episodes get:

- **Simposter design** with a title card design: a new show gets cards for every episode, and later episodes of a show Simposter carded get one too. Older episodes without a card aren't touched.
- **Keep the server's**, with or without the overlays of a title card design (**Overlays from**) drawn on each episode's own image.
- **MediUX** (your ranked creators): each episode gets the best-ranked creator's card, with **Overlays** (a title card design's overlays, or none) and **If missing** (keep the server's image, or make it with a design). It works with any poster choice; with a Simposter design poster, turn on **Auto-send** and new shows and episodes get them, checked daily for a better-ranked creator's card.

**Auto-send** in the box's corner makes Simposter send cards on its own when Sonarr adds an episode. A [poster plan rule](poster-plans.md#the-plan-box) can give some shows a different title card choice, for example MediUX cards for shows with a certain Plex label. The setup wizard's **Also for new titles → Title cards** turns this on for new installs.
