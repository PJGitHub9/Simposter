# MediUX

[MediUX](https://mediux.io) is a community site where creators share poster sets: posters, season posters, logos, backdrops, square art, thumb art and title cards for a title. Simposter can use them three ways:

| Way | What it does | Where |
|-----|--------------|-------|
| **Import a set and follow it** | One creator's set for a title, kept up to date when the creator changes it | The [title page](interface.md#mediux-sets), [Batch Edit](#in-batch-edit), [boxsets](#boxsets) |
| **MediUX** | Each piece from the best of your ranked creators, upgraded when a better one posts it | A title's [poster plan](poster-plans.md#the-plan-box), or a library's artwork plan |
| **A source for your own designs** | MediUX posters as backgrounds in the designer, alongside TMDb, Fanart.tv and TVDB | The designer's **Image** tab |

## Turn it on and rank your creators

1. **Settings → Artwork sources**: turn **MediUX** on in the list. No account or key is needed.
2. **Preferred MediUX creators**, below the list, ranks up to 5 creators. Their sets are tried first everywhere Simposter picks a set for you.
3. MediUX's place among your sources is set in the list in **Settings → Artwork sources**, which every poster pick follows (the designer, Batch Edit, webhooks, scans).

More on these switches, including **Switch followed sets to a higher-ranked creator**, in [Settings → Artwork sources](../reference/settings.md#sources).

## Following MediUX sets

A creator's set can stay up to date by itself.

1. Check that MediUX is on in Settings → Artwork sources (it is by default on a new install since v2.3.0-beta.10).
2. Open the title, go to its **MediUX import** tab, pick a set, tick what to take and press **Import** ([step by step](interface.md#mediux-sets)). In the designer, **Use this set and follow it** under the current poster does the same for the MediUX poster you picked.
3. Simposter sends the pieces to every server the title is on, then follows them: when the creator changes one, the new version is sent for you.

```mermaid
flowchart LR
  A[Follow a set] --> B[Nightly check, 4-5 AM:<br/>sets MediUX says changed today]
  A --> C[Sunday check, 5-6 AM:<br/>every set you follow]
  B --> D{Creator changed<br/>a piece you still follow?}
  C --> D
  D -- yes --> E[New version sent<br/>+ notification]
  D -- no --> F[Nothing sent]
```

| Topic | How it works |
|---|---|
| **When it checks** | The exact minute is picked at random once per install, so not every Simposter asks MediUX at the same moment. Nothing is checked while you follow nothing. |
| **Your changes win** | Send a poster, logo or backdrop yourself (the designer, Batch Edit, Poster Import, the title's other tabs) and only that piece stops following. On a show, a season you replace stops following on its own. |
| **Stop following** | **Following** on the title's [Poster tab](interface.md#the-title-window) lists every piece and its creator, each with **Stop** and **Follow again**. Stopping the poster stops its seasons too; the logo and backdrop keep following. |
| **Creator removes a piece** | You keep the last one. |
| **MediUX is down** | The check waits until the next night; nothing stops following because of it. |
| **Poster plan** | A followed poster counts as Don't touch for automatic renders (webhooks, auto-generate, retries), so they never replace it. |
| **Which servers get what** | Square art: Plex only. Thumb art: Jellyfin and Emby only. Silo: poster, logo and backdrop. |
| **Notifications** | One message per check that sent something (*MediUX following* in Settings → Notifications). |

### Title cards on a followed show

| When | What happens |
|---|---|
| **A new episode arrives** | Its card from the set is sent as soon as Simposter sees the episode: at the end of a library scan, or a couple of minutes after a Sonarr import or a Tautulli "added" notification (tried again 15 minutes later if the server hasn't picked the file up yet). Otherwise the nightly check sends it. |
| **Sonarr upgrades an episode's file** | The server can drop the card, so Simposter sends it again (a couple of minutes after the import, and once more 15 minutes later). |
| **Cards you replaced or stopped following** | Left alone. |
| **Notification** | Each card sent for a new episode or after an upgrade gets its own, for example **Title card for Dig (2026) S01E09 sent**, with the card as a small picture (*MediUX following* toggles in Settings → Notifications). |

## MediUX, piece by piece {#mediux-auto-pick}

**MediUX** is a poster plan for titles you'd rather take from MediUX than from your own design (it was called MediUX first).

!!! info "Auto pick or follow a set?"
    - **Follow a set**: one creator's set for a title. Import it on the title's page or with Batch Edit.
    - **Auto pick**: each piece from whichever ranked creator has it, moving up when a better one posts it.

**Set it** per title (**From** in the Poster plan card on its page), for many with **Select** and **Set plan**, or with a rule on the library group (a Plex label or a Radarr/Sonarr tag). It uses your creator ranking from Settings → Artwork sources.

```mermaid
flowchart TD
  P[A poster, season poster or title card] --> R{Does a ranked creator have it?}
  R -- yes --> B[Take it from the highest-ranked one]
  R -- no, poster or season --> D[Make it with the library's design]
  R -- no, title card --> K[Keep the server's own card]
  B --> U[Later: a higher-ranked creator posts it] --> X[Replaced]
  D --> U
```

- **Each piece from your best creator.** The poster, each season poster and each episode's title card can come from different creators: if your #1 has seasons 1 to 3 and your #2 also has season 4, season 4 comes from #2.
- **Only your ranking.** Creators outside your ranking are never used. Before you rank any creator, each title takes its most popular MediUX set (for title cards, the most popular set that has title cards).
- **Upgrades** are looked for every night after the follow check, after library scans (new seasons and episodes) and when Sonarr or Tautulli reports something new.
- **Title cards you imported yourself** from the title page are left alone; choosing MediUX for the show again hands them back.

| Topic | How it works |
|---|---|
| **+ overlays** | **MediUX + overlays** draws a design's overlays on the MediUX posters. It uses the first of these that has overlays: the design you picked for the title (**Overlays** in its Poster plan card), the library's design, the design last drawn on or sent with the title. If none has any, the MediUX poster isn't sent and the title's page says so. Template posters look the way the design makes them either way. |
| **Your changes win** | A poster or season you send yourself is kept and never replaced. Choosing MediUX again takes the whole title back. |
| **Automatic renders** | Webhooks, auto-generate and retries skip an auto pick title; they only prompt it to look for new pieces. If MediUX can't be read, nothing falls back to your design; it tries again later. |
| **Switching to another plan** | Stops following everything MediUX sent, so the new plan applies. |
| **Starts** | At once: when you press **Change and send** on a title, and as soon as a rule or the library's plan is saved. |
| **The designer preview** | Shows the poster MediUX sends (on a show, for the series or the season you're viewing), with a note naming the creator and their place in your ranking. When none of your ranked creators has it, the note names the design that makes it and the preview is your own render. **Preview my own render** switches to the normal preview; sending that replaces the poster, and MediUX keeps your poster until you choose MediUX again. |

## Boxsets

A **boxset** is one creator's artwork for a whole series of titles (for example every Marvel film). Open the library's **MediUX import** tab.

![Boxsets](../images/boxsets.png)

### Finding boxsets

- **Boxsets for your movies** (or shows) is a poster gallery of every boxset your titles are in. Each card says how many of its titles you have and which, with **Applied** on the ones already applied here.
- **Search** by boxset, creator or title, or tick **Hide applied**.
- **Scan library**: MediUX can't list boxsets, so Simposter checks each title's MediUX sets for the boxset they belong to.
    - The first scan can take a while on a big library. It shows its progress, and you can leave the page.
    - Answers are kept, so **Scan again** only checks titles added or not checked for a week.
    - If MediUX stops answering, the scan stops and keeps what it found.
    - **Scan again every week**, under the gallery, rescans that library weekly for new boxsets and newly added titles.
- **Have a MediUX link?** A boxset link (mediux.io/boxsets/...) opens it; a collection link (mediux.io/collections/...) lists the boxsets that include that collection.

### Applying a boxset

1. Open a boxset. Its titles of that library's kind show as a poster gallery with their status (filter: All, Following, Not following, and the titles not in your library).
2. In the bar at the bottom, pick the pieces.
3. Press **Apply** (it reads **Apply to N movies and follow boxset**, or shows, while **Follow boxset** is ticked). Each title in your library gets its artwork from the boxset and follows it.

After applying:

- **Stop following** keeps the art but stops the updates.
- A title that follows a boxset's set shows "Part of boxset ..." on its page.
- Applying again starts on the overlay design you used last time.

### Collection posters (movie libraries)

| Item | What it does |
|---|---|
| **Collection posters** | The boxset's posters that match a collection on your servers (by name, or by your matches in Collection matching) |
| **Also send the collection poster** | Sends them with the apply |
| **Send collection posters now** | Sends them alone |
| **Boxset poster** (listed first) | Goes to a collection named like the boxset (for example **Wizarding World** for "Wizarding World (of Harry Potter) Collection Boxset"). **Link** under it picks any collection, such as one with every film in the boxset. It never takes a collection one of the boxset's own collection posters already goes to, unless you link it. |

Collection posters aren't followed, so send them again if the creator changes them.

### Follow boxset

**Follow boxset** is in the boxset window's bar and on by default when you apply.

- **New titles**: the boxset's titles that aren't in your library yet get it when they arrive, with the same pieces and overlay design, and follow their set like the rest. When one shows up (a library scan, or a webhook or auto-generate reaching it), it gets the boxset's poster instead of a template poster first.
- **New sets**: the nightly MediUX check re-reads the boxset, so a set the creator adds later counts too.
- **Left alone**: titles that were in your library when you applied but weren't picked, titles you changed by hand, and titles that follow another creator's set.
- **MediUX unreachable**: the title waits and is tried again at the next scan or nightly check.
- **On an applied boxset** the box switches straight away, without applying anything again. **Stop following** also stops it.
- **Notification** (the *MediUX following* switches): lists the titles it applied to.

## In Batch Edit

Switch to **Import from MediUX** at the top.

1. Pick the titles in the list (**Select all** for the whole library).
2. Check the choices. The top of the tab shows **What the import will do** in plain sentences.
3. Press **Import** in the bar at the bottom.

**Two ways to set the choices:**

- **Walk me through it** (at the top, or in the bar once titles are picked) asks whose sets you want, which pieces, what to do when a set lacks a piece or a title has no set, and what to do with titles that already follow a set. It shows the same summary; **Use these choices** fills them in. Nothing is sent until you press **Import**.
- **All options** shows every choice as a numbered form, in the walkthrough's order.

!!! note "Defaults"
    Your creator order only (no most popular fallback; most popular sets when no creators are ranked), every piece, gaps filled for now, titles with no set filled and watched, **The rule's or library's choice** as the fill, and **Start over with these choices**.

### 1. Whose sets

| Choice | What each title gets |
|---|---|
| **Your creator order** | The set from your best-ranked creator (Settings → Artwork sources, **Preferred MediUX creators**) that has a ticked piece. With *If none of them has a set, use its most popular set* off, titles none of them has are skipped. |
| **One creator** | That creator's set for every title. It counts as picked by hand, so **Switch followed sets to a higher-ranked creator** leaves it unless **Sets I picked myself too** is on (Batch Edit warns you when that switch would move them). Simposter knows a set was picked this way only from v1.9.128 on. |
| **Each title's most popular set** | Just that. |

### 2. Pieces

Poster, logo, backdrop, square art, thumb art and, for TV, title cards. Each title gets the ones its set has; the poster brings the season posters.

### 3. When a set is missing a piece · 4. When no set is found for a title

| Choice | What happens |
|---|---|
| **Try my other creators first** (with Your creator order) | A piece the picked set lacks comes from the next ranked creator who has it (each piece follows the set it came from). Only what none of them has gets the fill. Each result lists what came **From your other creators**. A new season or episode later still gets the main set's fill until a creator adds it. |
| **Fill it for now** (3) | Fills a show poster, a season on your server the set has no poster for, the backdrop or an episode's title card. |
| **Fill it now and keep looking** (4) | A title none of your sources has a set for gets every ticked piece filled (result: **No set yet: filled with designs, waiting for a creator**). The daily follow check reads MediUX's list of sets added or changed that day and looks again only at the waiting titles that list names (up to 100 a day; the rest wait for the next check), using the same **Whose sets** choice. A title MediUX doesn't know yet is looked at again when a set with its name shows up, and in the weekly full check. The first set found is imported and followed in place of the fillers, with a notification. For a show, Simposter also looks right away when a new episode or season arrives (after Sonarr's webhook or a library scan). A title stops waiting when you import a set for it another way or change its poster by hand. |
| **Leave it as the server has it** | Choose this if every piece should match. |

!!! warning "Fills can mix and match"
    Filling, or trying your other creators, can leave a show with some title cards from the creator and the rest from a design or another creator, so they won't all look alike.

### 5. Fill with

One choice per ticked piece, used by both 3 and 4:

| Choice | What fills the gap |
|---|---|
| **Keep the server's** | The server's own image. Not kept for later, so the library's fallbacks apply as before. |
| **The rule's or library's choice** | What the title's rule or library sends while no ranked creator has the piece: the MediUX **If missing** design (poster), the **Season posters** choice (seasons), TMDb or the server's (backdrop), the thumb art choice (thumb art), the title cards' **If missing** design (cards) |
| **A design** | TMDb textless for the backdrop, a thumb art design for thumb art. Logo and square art keep the server's. |

- **Where pieces go**: thumb art (the wide tile Jellyfin and Emby show in rows) goes to Jellyfin and Emby only, and Silo when it takes thumb art as its backdrop; Plex has none. The backdrop (the wide background) goes to every server.
- **The set stays followed for the gaps.** When the creator adds the piece, Simposter sends it in place of the filler: the show poster and season posters with the new-season check, title cards with the new-episode check, a whole missing piece with the daily follow check.
- **Each show keeps its Fill with choice** for posters and title cards. A season or episode that arrives later (Sonarr's webhook or a library scan) gets the same fill when the set has nothing for it, ahead of the library's own fallbacks. Running Batch Edit again replaces the choice, and a show stops using it when it no longer follows a set or waits for one.

### 6. Titles that already have MediUX artwork

| Choice | What happens |
|---|---|
| **Leave titles that follow a set as they are** | Titles you've already set up are left alone, so you can run it over a whole library again later to fill in new titles. Titles already filled and waiting for a set are left alone too. A title that only follows creators outside your ranking is no longer skipped. |
| **Give them the new set where it has pieces** | Replaces their followed pieces where the new set has them. |
| **Start over with these choices** (needs a fill in 3 or 4) | For any source, each title gets its set and your Fill with choices as if nothing was sent before. Pieces that follow any other set, earlier fillers and title cards Simposter made before (say with an older title card design) are replaced, and the fillers wait for the creator like any other. Only title cards you picked by hand on a title's page are kept; pieces you stopped or replaced by hand get the new choices too. The replace option is hidden while it's on, and each result lists what was **Started over**. It's how to resend a new title card design to many shows as placeholders until MediUX has their cards. |

- **Kept unless you Start over**: pieces you stopped following or replaced by hand (a season poster you changed, a title card you made in the Title cards tab). Each result counts them.
- **Always kept**: title cards you picked by hand in the title page, and pieces from the set just imported.
- **Include titles on MediUX** is off by default: those titles already get each piece from your best-ranked creator, so they're left alone and listed as such (boxsets aren't affected). Tick it to give them a followed set too.
- **Also replace pieces from creators not in your ranking** (with **Your creator order**, a fill ticked and *use its most popular set* off, since that could pick them again): a gap that follows a creator outside your ranking (say one a most popular set pick left behind) stops following them, gets the fill, and waits for your creators like the other fillers. Without it, a gap that follows another creator's set is left alone.

### 7. Overlays

Shown when Poster or Title cards is ticked.

- **Posters: draw overlays from** a poster design, as in the title page.
- **Title cards**: each show's own choice, none, or a title card design's overlays.

### Results

Progress shows in the bar and at the top of the tab (**See results** takes you there). Each title lists:

- the creator and pieces it got,
- what was **Replaced**, **Filled**, **Waiting for** the creator, or **Left as is**,
- any error in red, or why it was skipped.

## MediUX paths

MediUX artwork reaches a title three ways. All three send pieces on their own schedule, which is why the [gate](poster-plans.md#which-plan-a-title-has) treats their titles as "don't render".

| Path | Who picks the set | Updated when |
|---|---|---|
| **MediUX** poster plan | Your creator ranking, piece by piece | A higher-ranked creator posts a piece |
| **A set you imported and follow** | You, in the title page or Batch Edit | That creator changes the set |
| **A followed boxset** | You, on the library's MediUX import tab | The creator changes it, or a new title of the boxset arrives |

### The MediUX poster plan {#mediux-mediux-auto-pick}

```mermaid
flowchart TD
  T["Trigger: nightly check, library scan,<br/>Sonarr/Tautulli new item, or a webhook nudge"] --> P[For each piece:<br/>poster, each season, each title card]
  P --> R{A ranked creator<br/>has this piece?}
  R -- yes --> B[Take it from the<br/>highest-ranked one]
  R -- "no: poster or season" --> D[Make it with the<br/>library's design]
  R -- "no: title card" --> K[Keep the server's card]
  B --> O{+ overlays?}
  O -- yes --> OV[Draw the design's overlays on it]
  O -- no --> SEND[Send]
  OV --> SEND
  D --> SEND
  SEND --> U[Later: a higher-ranked<br/>creator posts it] --> P
```

- **Nobody ranked yet**: each title takes its most popular set.
- **Your changes win**: a poster or season you send by hand is kept (the title shows as paused).
- **MediUX unreachable**: nothing falls back to your design; it tries again later.
- **Set on a title's page**: it's sent at once. **Apply MediUX now** sends the title's MediUX posters again without waiting for the next check.

### Followed sets

```mermaid
flowchart LR
  N["Nightly 4-5 AM:<br/>sets MediUX says changed"] --> C{A piece you still<br/>follow changed?}
  S["Sunday 5-6 AM:<br/>every set you follow"] --> C
  C -- yes --> SEND[New version sent<br/>with your overlays]
  C -- no --> X[Nothing]
  E["New episode or season<br/>(scan, Sonarr, Tautulli)"] --> EP{The set has it?}
  EP -- yes --> SEND
  EP -- "no, and a fill was picked" --> FILL[Fill from a design,<br/>replaced when the creator adds it]
```

- **A piece you change by hand** stops following; the rest of the set keeps following.
- **Switch followed sets to a higher-ranked creator** (Settings → Artwork sources) moves a followed title to a better creator's set, up to 100 titles a night.
- **Asking MediUX politely**: the nightly checks read MediUX's list of sets changed each day and ask about only the titles it names (titles waiting for a first set, MediUX first titles, the switch to a higher-ranked creator). Sunday's full check reads every title you follow, one a second.

### Boxsets {#mediux-boxsets}

```mermaid
flowchart TD
  A[Apply a boxset] --> T[Each title you have gets<br/>its set and follows it]
  A --> F{Follow boxset ticked?}
  F -- yes --> NW[A boxset title added later] --> G[The gate keeps it from a template<br/>render: the boxset sends its poster]
```

More detail on every option: [MediUX](mediux.md).
