# Poster plans

Every title has a **poster plan**: where its poster comes from, whether it gets overlays, and what it gets while MediUX has nothing for it. This page is the one place that explains plans. [Common setups](common-setups.md) has ready-made examples.

!!! tip "Quickest start"
    The [setup wizard](../getting-started/setup-wizard.md) gives each library a plan. To change one later, use **Walk me through it** in a library group's step 3, **Artwork** (Settings → Library groups).

## The plan box {#the-plan-box}

The library default, each label or tag rule, and a title's own plan all use the same box:

| Row | Choices |
|---|---|
| **From** | **MediUX** (your ranked creators), **Simposter design**, **Server's poster + overlays** (keep it and draw overlays on it) or **Don't touch**. A rule can also say **Group default**, and a title **Same as the library**: it then does whatever the group does. |
| **Overlays** | Beside MediUX: **None** or a design. Beside Server's poster: a design. A rule or a title can use the library's. A Simposter design brings its own overlays, so it shows its **Design** instead. |
| **If missing** | MediUX only. What a title gets while none of your ranked creators has its poster, and for pieces a followed set doesn't have: **Simposter design** with a design, or **Keep the server's**. With nothing picked it's the library's design. |

The five plans, by name:

| Plan | What Simposter does with the poster |
|---|---|
| **MediUX + overlays** | Sends your best-ranked creator's poster with a design's overlays, and upgrades it when a better-ranked creator posts one. |
| **MediUX, no overlays** | The same, with no overlays. A normal choice: some people want MediUX posters as they are. |
| **Simposter design** | Makes the whole poster with a design (art, logo, text, effects and overlays) and sends it. |
| **Server's poster + overlays** | Never replaces the poster. Draws only a design's overlays on the poster that's on the server (another app's, or one you uploaded). |
| **Don't touch** | Leaves the poster alone. Automatic sends skip it. A poster you send from the designer still replaces it. |

A title that follows a set you imported shows **MediUX: (creator)'s set**, with or without overlays as you imported it.

!!! example "MediUX with overlays, else a Simposter design"
    **From** MediUX, **Overlays** your overlay design, **If missing** Simposter design with your design.

**Plans act as soon as they apply.** A plan you change on a title's page or in the List view is sent when you press **Change and send**; there's no separate Apply step. A title that gets **Server's poster + overlays**, by hand or because it gets a tagged label, has the overlays drawn on its current poster about a minute later.

**Overlays always have a design.** When a title or rule names none, the overlays come from the design last drawn on the title, else the rule's overlay design, else the design it was last sent with, else the library's overlay design, else its design.

## A title's Poster tab {#poster-tab}

- **The server buttons** above the poster choose whose copy you see. The season posters and [What your overlays see](../overlays/index.md#check-a-title) follow the same choice. **Refresh**, at the top of the page, reads the pictures, seasons and file details from all its servers again. It sends nothing.
- **Following** lists every piece of the title and the MediUX creator it follows, with how many season posters and title cards. **Stop** ends following and leaves the picture as it is. **Follow again** sends the creator's version, after asking.
- **Season posters** shows each season's poster and who it and the season's title cards follow. Click one to see it big.

## Which plan a title has {#which-plan-a-title-has}

Set by hand beats rules, and rules beat the library default.

```mermaid
flowchart TD
  A[A title] --> H{Plan set by hand?<br/>title page, List view, Select, an import}
  H -- yes --> HP[That plan]
  H -- no --> R{A label or tag rule matches?}
  R -- yes --> RP[The rule's plan]
  R -- no --> DP[The library default]
```

| Where | What it sets |
|---|---|
| The **Poster plan** card on a title's **Poster** tab | One title |
| The library's **List** view: a row's **Plan** button | One title |
| **Select** on the library's Titles tab, then **Set plan** (or Batch Edit, **Set poster plan...**) | The ticked titles |
| Step 3, **Artwork**, of a group in Settings → Library groups | The library default |
| Step 4, **Tag rules**, of the same group | Titles with a Plex label or a Radarr/Sonarr tag |

**Back to library default** on the card (**Back to rules** in the List view's menu) clears a plan set by hand, so the rules or the library default decide again.

- A title with no TMDb or TVDB id can't have a plan; it is always Simposter design.
- The plan is per library group: every server in the group shares it, and the same title in two groups can have two plans.
- Webhooks read the title's Plex labels and Radarr/Sonarr tags fresh (tags at most once a minute), so a label added a moment ago counts.
- Saving the library default applies it to every title that has no rule or plan of its own. New titles get it as soon as they arrive.

### When several rules match a title {#when-several-rules-match-a-title}

Rules stack piece by piece (poster, season posters, backdrop, thumb art, title cards). Each piece is decided only by the matching rules that set it; **Group default** leaves it to the others.

If two rules set a piece differently, the more hands-off one wins: **Don't touch** beats **Server's poster** and **MediUX**, and those beat **Simposter design**. If they still tie, a Plex label rule beats a Radarr/Sonarr tag rule, then the higher rule wins (rule 1 is at the top).

```mermaid
flowchart TD
  P[One piece of one title] --> Hn{Set by hand?}
  Hn -- yes --> H[Your choice wins]
  Hn -- no --> M{Matching rules that set this piece?}
  M -- none --> L[Library default]
  M -- one --> O[That rule]
  M -- several, they differ --> HO{Is one more hands-off?}
  HO -- yes --> K[The hands-off one wins]
  HO -- no --> T[A Plex label beats a tag,<br/>then the higher rule wins]
```

**Why this poster** on the title's page names the other rule and says which won and why. In the List view, hover over a title's plan to see the same line.

**When a rule stops matching**, the title follows the library default again, and Simposter may replace its poster. Its page shows **Lost its rule** with the reason, and **Filters → Poster plan** has **Lost its rule**. The warning goes away when the label or tag comes back, you set a plan by hand, you click **Dismiss**, or Simposter sends a poster for the title.

## Rules {#rules}

Add rules in a library group's step 4, **Tag rules** (Settings → Library groups). A rule says: when a title has this Plex label or Radarr/Sonarr tag, use this plan.

| Rule setting | What it does |
|---|---|
| **Simposter design** with its own design | For example an anime look for titles tagged anime |
| **MediUX** with **If missing** | What its titles get while no ranked creator has the poster: the library's choice, keep the server's, or a design |
| **Server's poster + overlays** | Keep the poster that's on the server now and draw this design's overlays on it, or the group's |
| **Group default** | The poster does what the group does (the choice names it). For a rule that only sets other pieces |
| **Don't touch** | Simposter leaves these posters alone |
| **Other pieces** (under **Advanced**) | Season posters, backdrop, thumb art and title cards for those titles, each **Group default** unless you change it. Only pieces a server in the group takes are listed. A rule that already sets another piece always shows it. |

**Radarr and Sonarr tags.** Jellyfin and Emby have no labels, so for those libraries use a tag in Radarr or Sonarr:

1. Connect Radarr or Sonarr in **Settings → Connections**.
2. Tick the library on its Radarr or Sonarr card there.
3. Add a rule with the source set to the Radarr or Sonarr tag.

- Simposter only reads tags for rules. It writes to Radarr or Sonarr only for its own webhooks and for **Tag the titles Simposter manages** (below).
- Tags are read after each library scan, when you save a library's rules, and when a webhook or a newly scanned title needs its plan.
- Movies are matched by TMDb id, shows by TVDB id (or TMDb id).
- If Radarr or Sonarr can't be reached, the plans its tags set earlier stay until it can be read again. The log has a warning.

**Seeing it in the app:** **How rules work together** is at the top of step 4. Under **Advanced** there are **What titles end up with** and **Try a title** (tick a title's labels or tags to see which rule decides each piece). On a title's page, **All pieces, and what decides them** in the Poster plan card lists them for that title.

## The library's artwork plan {#the-boxes}

A library's **Artwork** section has one box per piece. The Poster box is the plan box above; the others say where each piece comes from.

![Step 3, Artwork, of a library group](../images/settings-library-artwork.png)

| Box | Choices |
|-----|---------|
| **Poster** | The plan box. When From isn't Simposter design, a title that a rule or you set to Simposter design uses the **If missing** design, else the **Overlays** one. **Titles you switch to Simposter design use** picks another; it shows when there is no such design, or with **Show advanced** on. |
| **Season posters** (TV) | **Same as the poster** (the default); **Simposter design** with a design (its season settings), even when the show poster is from MediUX or the server; or **Keep the server's**. A design with no season overlays makes no season posters for Server's poster + overlays shows. |
| **Backdrop** | The first textless backdrop from TMDb; MediUX (your ranked creators, followed and upgraded), with **If missing** sending the TMDb backdrop or keeping the server's; or keep the server's. |
| **Thumb art** | Simposter design (a thumb art design, or the poster design fitted to 16:9) or keep the server's. Jellyfin and Emby only. |
| **Title cards** (TV) | Simposter design with a title card design; keep the server's, with or without a title card design's overlays; or MediUX. See [Title cards](title-cards.md#title-cards-for-new-episodes). |

- **Auto-send** in a box's corner sends that piece when Radarr or Sonarr adds a new title. The Poster box's Auto-send is only for Simposter design; MediUX and Server's poster plans are handled automatically.
- **Check for new titles when a library scan runs** (step 2) makes a scan do the same for new titles it finds, for a library Radarr or Sonarr doesn't manage or as a backup.
- **MediUX: keep pieces from one creator when possible**: off, each piece comes from the best-ranked creator that has it; on, the creator with the most pieces for the title is used first.
- **If missing** on a MediUX poster also covers followed sets on TV: a new season or episode the set doesn't have yet gets a Simposter design until the creator adds theirs, or keeps the server's. For other libraries this is under **Advanced: shows that follow a MediUX set**.

Each title gets its backdrop and thumb art **once**, so later webhooks for it don't send them again. **Don't touch** and MediUX titles get none of these from Simposter's own designs.

## Switching one title {#switching-one-title}

1. Open the title (or find it in the library's **List** view).
2. In the **Poster plan** card (or the row's **Plan** menu), pick **From**, **Overlays** and **If missing**.
3. Press **Change and send**. The plan is saved and one poster goes out with the overlays you picked. Until then nothing changes, and **Cancel** puts it back. **Back to library default** undoes a saved plan.

A title can be on another plan than its library and its rules. That's how one show gets a MediUX poster in a library of Simposter designs, or keeps an Aura poster in a MediUX library.

**If it changes on the server**: what happens when something else replaces the poster. By default it follows the library's choice. Each title can have its own:

| Choice | When offered | What it does |
|---|---|---|
| **Library: ...** | Always | Follows the library's choice |
| **Put our poster back** | Simposter design, or MediUX | Sends ours again; you're told when it happens |
| **Draw the overlays again** | The plan has overlays | Redraws them on the new poster |
| **Leave it** | Always (the only choice for Don't touch) | Listed in History; **Tell me when it happens** adds a notification |

**Paused**: when you send a poster by hand to a MediUX title, or to a title following a set, that poster is kept and the title's page says **Paused: you sent this by hand**. **Resume plan** goes back to the plan; **Keep mine** keeps your poster. On a Simposter design title, press **Keep mine** to get the same: automatic sends leave the poster alone and its overlays keep updating. **Don't touch** is the plan that stops everything, overlays included.

## Posters from another app (Aura and labels) {#posters-from-another-app}

If Aura or another tool picks some posters, give those titles **Server's poster + overlays** (Simposter adds only your overlays) or **Don't touch** (Simposter leaves them alone). Do it per title, or with a rule on the label or tag the other app adds. Aura adds a label per image type, so one rule per label covers it.

### How Server's poster + overlays works {#how-server-poster--overlays-works}

**The clean copy.** To draw overlays without stacking them, Simposter keeps the other app's poster, without overlays, in `config/cache/clean_base/` (one per server and title). Every draw starts from that copy.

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
- A library scan notices when the other app changes a poster, stores it as the new clean copy and draws the overlays again. Season posters aren't checked by scans yet.
- For a title Simposter never sent, the first poster the scan sees is taken as the other app's (assumed clean).
- [Overlay check](../overlays/other-artwork.md#overlay-refresh) keeps these posters up to date from the clean copy. A design with no overlays leaves the title as it is.
- **System → Storage** has a **Clean base posters** category for copies of titles that left the library.

## What the automatic paths do with each plan {#what-the-automatic-paths-do}

Webhooks, scans and retries look at the plan before they make anything:

| Plan | What an automatic path does |
|---|---|
| **Simposter design** | [Makes the poster](../how-it-works/triggers.md#making-a-simposter-design) with the rule's design, else the library's design. An older webhook address with a design in it keeps drawing with that design (a matching rule's design still wins). |
| **Server's poster + overlays** | Draws overlays on the clean copy, with the design chosen as in [The plan box](#the-plan-box). |
| **MediUX** (either) | Asks MediUX to look for new pieces for that title. MediUX sends them itself; nothing is rendered by the trigger. |
| **Don't touch** | Sends nothing. |
| A followed set | The set keeps the poster (with overlays if you imported it with them). |
| A title a followed boxset claims | The boxset sends its poster. |

## What's never touched {#whats-never-touched}

| Left alone | By | Why |
|---|---|---|
| **Collection posters** | Webhooks, scans, Overlay check, Batch Edit's poster runs | Collections are made by hand; they get no overlays |
| **Don't touch titles** | Every automatic path, Media Mirror (posters), Batch Edit (unless you include them) | Another app or you own the poster |
| **MediUX titles** | Webhooks, scans, retries, Batch Edit poster runs | MediUX sends their pieces itself |
| **Pieces that follow a MediUX set** | Every automatic path except the follow check | The set keeps them current |
| **A poster, season or card you sent by hand** | MediUX upgrades and followed sets | Your choice wins. Its overlays still update |
| **Titles found by a library's first scan** | Scans | They were already there; only later arrivals count as new |
| **New titles while setup isn't finished** | Scans | Nothing is made before the wizard's Finish |
| **Backdrop and thumb art a title already got** | Later webhooks for it | Extras go once per title |
| **Your other Radarr/Sonarr tags** | Tag the titles Simposter manages | Simposter only adds and removes its own tags |

## A title that should have overlays but doesn't {#missing-overlays}

When a title's plan (from its rule or the library default) wants overlays but its poster has none, its page says **Should have overlays** with the reason, and **Needs a look** on the library lists it. **Fix** sends that title again with its overlays; **This is fine** stops flagging it while its plan stays the same. A title you set to no overlays yourself is never flagged. See the [Poster doctor](../reference/troubleshooting.md) for the reasons.

## Tags in Radarr and Sonarr {#tags-in-radarr-and-sonarr}

In Settings → Connections, tick **Tag the titles Simposter manages** on a Radarr or Sonarr. Simposter then adds its own tags to the titles of the libraries linked to it, so you can filter or exclude them in other tools.

| App | Tag | Means Simposter... |
|---|---|---|
| Radarr | **simposter** | manages the poster (a MediUX plan, a set you picked, or a Simposter design it has sent) |
| Radarr | **simposter-overlay** | draws overlays on it |
| Sonarr | **simposter-series** | manages the show poster |
| Sonarr | **simposter-season** | manages a season poster |
| Sonarr | **simposter-titlecards** | has title cards following a MediUX set |
| Sonarr | **simposter-overlays** | draws overlays on the show or a season |

- The tags are updated after each library scan and come off when Simposter stops managing that piece. **Sync tags now** runs it straight away; **Remove Simposter's tags** takes them all off.
- Your other tags are never changed, and Simposter's tags aren't offered for rules.

??? note "Older names"
    | Old | Now |
    |---|---|
    | Full | **Simposter design** |
    | Overlay only, Keep the server's poster, add overlays | **Server's poster + overlays** |
    | Leave alone, Keep server poster | **Don't touch** |
    | MediUX first, MediUX (auto pick) | **MediUX** |
    | MediUX first with overlays, MediUX, with overlays | **MediUX + overlays** |
