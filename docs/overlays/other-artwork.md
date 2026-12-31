# Overlays on other artwork

Overlays aren't only for posters Simposter designs. They can go on another app's poster, on episode title cards and on thumb art, including the images already on your server.

## Posters from another app

Some people let another app (Aura, or any tool that uploads posters) choose the poster for some titles, but still want Simposter's overlays on them. That's part of each title's **poster plan** (the full story is [Poster plans](../guide/poster-plans.md#poster-plans)):

- It's set per library group: the same title in two groups can have two plans, and every server in a group shares it.
- Two plans keep the server's poster:

| Poster plan | What Simposter does |
|---|---|
| **Simposter design** | The default. Simposter renders the whole poster (art, logo, text, effects, overlays) and sends it. |
| **Keep the server's poster, add overlays** | Simposter never replaces the poster. It draws only a preset's overlays on the poster the other app chose and sends that. No logo, text, matte, fade, vignette, grain or border. Which preset: see below. |
| **Don't touch** | Simposter doesn't touch the poster on its own: webhooks, auto-generate, retries, Overlay Refresh, Batch Edit (unless you tick **Include titles kept as the server's poster or from MediUX**) and Media Mirror (posters) all skip it. A poster you send from the editor still replaces it. |

Older versions called these Full, Overlay only and Leave alone. In the plan box, the second is **From: Server's poster** with **Overlays**.

**Set a plan** in **Batch Edit** (select titles, then **Set poster plan...**) or per title in the editor's **Poster plan** card.

- Movies and TV Shows show an icon on titles that aren't Simposter design, and have a **Mode** filter.
- A title with no TMDb or TVDB id can't have a plan (it is always Simposter design).
- Series and season posters follow the show's plan.

### Rules

In each library group's **Rules** (Settings → Libraries → **Edit**), add **poster plan rules** that set the plan from a Plex label or a Radarr/Sonarr tag (e.g. label `Aura` means Keep the server's poster, add overlays, label `Custom` means Don't touch).

- **Several rules matching** stack piece by piece. For the poster: Don't touch beats Keep the server's poster, add overlays and MediUX, and those beat Simposter design; a tie goes to the higher rule.
- **A plan set by hand** always beats a rule; **Back to rules** in the Poster plan card removes it.
- Plan rules read Plex labels and Radarr/Sonarr tags, not Jellyfin or Emby tags. The old per-library "webhook ignore labels" became Don't touch rules on upgrade.

**Radarr/Sonarr tags.** Jellyfin and Emby have no labels, so for those libraries use a tag in Radarr or Sonarr (Aura can add one):

1. Connect Radarr/Sonarr in **Settings → Media Servers**.
2. Tick the library under **Libraries** on its Radarr or Sonarr card there (the library's page shows which one it uses).
3. Add a rule with the source set to Radarr tag or Sonarr tag. The plan applies to every server in the group.

Good to know:

- For rules, Simposter only reads tags (it writes to Radarr or Sonarr only when you use **Add webhook** or **Tag the titles Simposter manages**).
- Tags are read after each library scan, when you save a group's rules, and when a webhook or a newly scanned title needs its plan (at most once a minute there).
- Movies are matched by TMDb id, shows by TVDB id (or TMDb id).
- If Radarr or Sonarr can't be reached, the plans its tags set earlier stay as they are until it can be read again. The log has a warning.

**When a rule stops matching**, a title that kept the server's poster because of a label or tag goes back to Simposter design, since Simposter may now replace its poster with a full one.

- Its card shows an amber warning icon, the editor shows the reason, and the **Mode** filter has **Lost its rule** to list them.
- The warning goes away when the label or tag comes back, you set a plan by hand, you click Dismiss in the editor, or Simposter sends a full poster for the title.

### How "Keep the server's poster, add overlays" works {#how-server-poster--overlays-works}

**The clean copy.** To draw overlays without stacking them, Simposter keeps the other app's poster, without overlays, in `config/cache/clean_base/` (one per server and title, at full size). Every render starts from that copy, so a refresh never draws overlays on a poster that already has them.

```mermaid
flowchart TD
  S[Server's current poster] --> Q{Sent by Simposter?}
  Q -- no --> C[Becomes the clean copy]
  Q -- yes --> E{Clean copy exists?}
  E -- yes --> U[Use it]
  E -- no --> A{Art that poster was<br/>rendered from?}
  A -- yes --> U2[Use that art]
  A -- no --> W[Wait for the other app's poster]
```

- Each server in a group gets its own clean copy, since the other app may only have changed one of them.
- Cleanup has a "Clean base posters" category for copies of titles that left the library.

**Which preset's overlays**

| When | Preset used |
|---|---|
| From the editor or Batch Edit | The preset you pick there |
| On its own (the other app changed the poster, Overlay Refresh) | The first of: the preset last drawn on that title, the preset it was last sent with, the library's overlay preset (**Overlays from** in the group's Library default, Settings → Libraries), the library's design preset |

The editor's Poster plan card names the preset for that title. With none of these, no overlays are drawn until you send the title once or set a design preset.

**When the other app changes a poster**

- A library scan notices the change (the poster no longer matches what Simposter sent), stores it as the new clean copy and sends the overlays again.
- For a title Simposter never sent, the first change the scan sees is taken as the other app's poster (assumed clean) and gets the overlays, using the library's preset as above.
- Season posters aren't checked by scans yet.
- The change is not listed under Changed Outside Simposter for a Keep the server's poster, add overlays title.

**Overlay Refresh** keeps Keep the server's poster, add overlays posters up to date from the clean copy. If a preset has no overlays, the title is left as it is.

## Overlays on title cards

A TV library can keep the title cards the media server already has (each episode's own image) and draw overlays on them, the way Maintainerr puts its leaving badge on episode images. It works like poster overlays: you make **title card overlays**, put them in a **title card preset**, and give shows that preset for their title cards, next to their poster preset.

![Overlays → Title card overlays](../images/overlays-title-cards.png)

1. In **📐 Overlays**, open **Title card overlays** and click **New title card overlay**. It previews at 16:9 (the 2000x1125 card).
2. In **Presets**, open a title card preset (or make one) and add the overlays on its **Overlays** tab. Only title card overlays are offered there, and only poster overlays in poster presets. The top of the list is drawn on top.
3. In **Settings → Libraries**, edit the TV group, and in **Artwork** set **Title cards** to **From: Keep the server's** and **Overlays** to that preset. Or give it to some shows only with a label or tag rule: **Title cards: Keep the server's, with overlays** and the preset.

Title cards Simposter designs with the preset get the same overlays. In the **title card designer** they're on the **Extras** tab (**Overlays**), and the preview draws them on the episode you pick, with that episode's values. Each card made with the preset is drawn for its own episode, and Overlay Refresh keeps it current (below).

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
| Every [Overlay Refresh](refresh.md) run of the library group | Goes through the title cards after the posters, and only uploads the cards whose overlay changed. Give the library group a scheduled Overlay Refresh, daily for `{leaving}`. |
| Saving a title card overlay, or a title card preset's overlays | Offers to refresh the shows that use it |
| A new episode | Gets its card a couple of minutes after Sonarr or Tautulli reports it, and once more 15 minutes later in case the server fetches the episode's image after the file |

### Clean copies of cards

| Card | Its clean copy |
|---|---|
| **The server's own image** | Kept in `config/cache/title_card_base/`, as with [posters from another app](#posters-from-another-app). The overlays are always drawn on that copy. A run only downloads an episode's image when the server says it changed: a new image (the server fetched one, or another app changed it) becomes the new clean copy and gets the overlays again; the same card re-encoded changes nothing. |
| **A card Simposter designed** with a title card preset | The card as designed. When what the preset's overlays show changes (the episode joins or leaves a Maintainerr collection, or the preset's overlays change), Overlay Refresh draws them again on that copy; when none applies the card goes back to the design. Turning a library's overlays off doesn't touch designed cards. |
| **A creator's MediUX card** | The creator's card, which stays followed (below) |

### MediUX title cards

A show whose title cards come from MediUX can have a title card preset's overlays drawn on the creator's cards. This is separate from the poster's overlays, so you can have MediUX posters with Simposter overlays, MediUX title cards with Simposter overlays, or both.

Pick the preset in one of three places; **the first one set wins**:

1. **The title window**: when you import a MediUX set, **Card overlays** next to **Title cards** (beside **Poster overlays** for the poster). It starts on the show's own choice; picking something else is kept for that show.
2. **A rule**: a label or tag rule with **MediUX** or **MediUX + overlays** has **Title card overlays** (the library's, or from a title card preset). A **MediUX + overlays** rule also has **Poster overlays**, its own poster overlay preset instead of the library's.
3. **The library**: **Artwork**, **Title cards: From MediUX**, **Overlays**. Used while the library's posters come from MediUX, or for Simposter design shows when the library's title cards are **From MediUX** (with any poster choice).

Overlay Refresh redraws their overlays when what they show changes, draws them on cards sent before you picked a preset, and puts the creator's card back when you turn them off. New cards from the set get them as they arrive. Shows set to Don't touch keep these cards current too.

### Other details

- **Left alone**: title cards from a MediUX set without card overlays, the server's own cards in a Don't touch or MediUX show, and a MediUX card changed outside Simposter. A show whose artwork plan can't be read is left as it is and listed as failed.
- **A card made with a title card preset, replaced on the server since** (for example by a metadata refresh in Jellyfin): when the show keeps the server's title cards with overlays, **Refresh changed title cards** and scheduled runs take the server's new image and draw the overlays on that. **Re-send all** doesn't look at the server: it sends Simposter's card again.
- **Refresh button**: in a show's **Title cards** (title window), each card has a refresh button in its corner.

    | Card | What the refresh does |
    |---|---|
    | Followed from a MediUX set | Checks MediUX now and brings in the creator's newest card, with your card overlays |
    | Made with a title card preset | Makes it again with the episode's newest picture and name |
    | The server's own | Reads it again from your server, and checks and draws its overlays when the library draws them. Simposter can't bring in a newer image for a card it didn't send. |

- **Turning it off**: set Overlays back to None (or a rule's Title cards to Don't send or Send them). The next Overlay Refresh run puts each episode's own image back.
- **Results**: the run lists each card as "Show S01E05", and the Overlay Refresh page counts the title cards that have overlays. **Re-send all** draws every card again, and **Refresh these** after a check includes the title cards it found. Re-sending or removing selected posters leaves the title cards alone.

## Overlays on thumb art

Thumb art (the 16:9 image Jellyfin and Emby show for a movie or show) can carry overlays too, made the same way:

![Thumb art](../images/thumb-art.png)

1. In **📐 Overlays**, open **Thumb art overlays** and click **New thumb art overlay**. It previews at 16:9 (2000x1125) on the backdrop of the title you pick.
2. In **Presets**, open a thumb art preset (or make one) and add the overlays on its **Overlays** tab, or in the **thumb art designer** on the **Extras** tab. Only thumb art overlays are offered there. The top of the list is drawn on top.

They're drawn on all thumb art Simposter makes with the preset (the designer, a title's Thumb art window, Batch Edit and auto-send), on top of the design, with the title's own values for each server copy, as a poster's overlays are. In Batch Edit and the designer, a poster preset fitted to 16:9 draws no overlays, since its overlays are made for posters. Thumb art made with a preset that has overlays is drawn again only when you send it again.

### Overlays on the server's own thumb art

A library can also keep the thumb art Jellyfin or Emby already has and draw a thumb art preset's overlays on it.

- **For a library**: in its **Artwork** box, set **Thumb art → From** to **Keep the server's** and pick **Overlays from** a thumb art preset.
- **For some titles**: a label or tag rule, under **Other pieces**, sets **Thumb art** to **Keep the server's, with overlays** and the preset.

**Overlay Refresh** looks after them:

- The library's Overlay Refresh page has a **Thumb art** part next to Posters (and Title cards), with its own Check, Refresh and Re-send buttons. A scheduled refresh runs it after the posters.
- Simposter keeps a clean copy of each title's thumb art and always draws on that copy, so overlays never stack. If the server gets a new thumb art image, the next refresh takes it as the new clean copy.
- New titles get their overlays on the next refresh. Turning the setting off puts the server's own images back on the next refresh.
- Saving a thumb art preset or a thumb art overlay offers to refresh the titles that use it.

**Not covered**: thumb art Simposter made and sent itself (its overlays come from the preset it was made with), and titles a rule or a hand choice set to be left alone. This works on Jellyfin and Emby only (Silo uses the backdrop as its thumb art).
