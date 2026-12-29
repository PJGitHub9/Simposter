# Poster plans and automatic posters

Simposter can look after artwork on its own: new movies and episodes get a poster (and a backdrop, thumb art and title cards if you like) the moment Radarr or Sonarr imports them, and each title follows a **poster plan** that says where its poster comes from. This page covers the library's **artwork plan**, poster plans and rules, and the poster setup guide.

!!! tip "Quickest start"
    The [setup wizard](../getting-started/setup-wizard.md) sets all of this up for you. To change it later without reading everything below, use **Walk me through it** in a library's Artwork section, or the [poster setup guide](#poster-setup-guide).

## Get posters automatically for new movies and episodes

### 1. Set the library's artwork plan

In **Settings → Libraries**, click **Edit** on a group. It opens in a window with its own **Save Changes** and a side menu with five sections: **Linked libraries**, **Artwork**, **Rules**, **Server changes** (what happens when art changes on the server, and Plex labels to remove) and **Scan and remove**.

![A library's Edit window: linked libraries and artwork](../images/settings-library-edit.png)

- A section you changed is marked **Not saved yet**, with a dot in the side menu, and the group's card says **Unsaved** until you save.
- **Done**, Escape or a click outside asks whether to **Save changes**, **Keep editing** or **Discard changes** (back to how the group was saved).

The **Artwork** section is the library's artwork plan: one box per piece (Poster, Backdrop, Thumb art, and Title cards for TV). Each box says where the piece comes from (**From**) and, for MediUX, what to send **If missing** (until a ranked creator has it). Point at a label for more detail.

- **Auto-send** in a box's corner makes Simposter send that piece automatically when Radarr or Sonarr adds a new title (their webhook tells Simposter straight away). The Poster box's **Auto-send** is only for Simposter design posters: off, new titles keep the server's poster until you make one; MediUX and Keep the server's posters are handled automatically whatever it says.
- **Also check for new titles when a library scan runs**, under the boxes, makes a library scan send the same artwork for new titles it finds, for a library Radarr or Sonarr doesn't manage or as a backup.

Your existing settings are shown as a plan, and nothing changes until you edit it. Nothing is saved until **Save Changes**.

#### The boxes

| Box | Choices |
|-----|---------|
| **Poster** | The [plan box](#the-plan-box): **From** MediUX, Simposter design, Server's poster or Don't touch, with **Overlays** beside MediUX or the server's poster, and **If missing** under MediUX. When the poster isn't Simposter design, a smaller **Design preset** box sets the preset for titles a rule or you set to Simposter design. |
| **Season posters** (TV) | **Same as the poster** (the default); **Simposter design** with a preset (its season settings; empty uses the design preset), even when the show poster is from MediUX or the server; or **Keep the server's**, so automatic sends never touch them (Batch Edit still sends them when you ask). |
| **Backdrop** | The first textless backdrop from TMDb; MediUX (your ranked creators), where the best-ranked creator's backdrop is sent and followed and swapped when a higher-ranked creator posts one, with **If missing** sending the TMDb backdrop or keeping the server's; or keep the server's. |
| **Thumb art** | Simposter design (a thumb art preset, or the poster preset fitted to 16:9) or keep the server's. Jellyfin and Emby only, since Silo has no thumb art. |
| **Title cards** (TV) | Simposter design with a title card preset; keep the server's, with or without a title card preset's overlays (**Overlays from**); or MediUX (your ranked creators). See [Title cards for new episodes](title-cards.md#title-cards-for-new-episodes). |

Two more switches apply when a piece comes from MediUX:

- **Keep pieces from one creator when possible** (when the poster, backdrop or title cards are MediUX): off, each piece comes from the best-ranked creator that has it, so a title can mix creators; on, the creator whose set has the most pieces for the title is used first and the rest are filled by rank.
- **If missing** on a MediUX poster also covers followed sets (TV): a new season or episode a followed set doesn't have yet gets a Simposter design (the design preset's season poster and the title card preset's card) until the creator adds theirs, or keeps the server's. With another poster source, **Followed MediUX sets: make missing pieces with Simposter design** sets this on its own.

MediUX title cards work with any poster choice: with MediUX posters they come from MediUX anyway; with a Simposter design poster, turn on **Auto-send** and new shows and episodes get them, checked daily for a better-ranked creator's card (shows with their own title card choice in a rule are left alone).

#### Check it before you save

- **Show the map** (in the Artwork header) lists, for each rule and for every other title, what those titles end up with piece by piece once rules and the Library default are worked out; what a rule sets itself is tagged **rule**.
- **Walk me through it** (in the Artwork header) asks one question at a time, like the Poster setup guide:
    1. where posters come from, and what MediUX titles get until a creator has a poster;
    2. overlays and season posters;
    3. title cards, backdrop and thumb art;
    4. what happens when a new title is added, and filling followed sets.

    It explains how rules and a title's own plan win over the library, ends with what the library will do in plain sentences, and **Use these choices** fills in the Artwork boxes for you.

### 2. Connect Radarr and Sonarr

For posters the moment a file is imported, connect Radarr and Sonarr (more in [Webhooks](../automation/webhooks.md)).

- **Add the webhook**: the setup wizard can create it, or in **Settings → Media Servers** click **Add webhook** under the Radarr or Sonarr's **Webhooks** (**Remove** takes it off; only Simposter's webhooks are shown). You can also copy the URL from **Settings → Automation → Make a webhook URL**.
- **One webhook per library** the Radarr or Sonarr serves. Each title gets its library's design preset.
- **Another preset for some titles**: add a **Simposter design** rule with that preset for their Radarr/Sonarr tag or Plex label (in the group's **Poster plan rules**).
- **Older webhooks** with a preset in the address keep working and keep drawing with that preset (a matching rule's preset still wins). When you add the per-library webhooks, Simposter offers to remove older ones (with a preset in the address, or the earlier one for every library) so a title isn't drawn twice.
- **Changing the webhook secret**: saving offers to update these webhooks too.

### 3. What each title gets, and when

- Each title gets its backdrop and thumb art **once**, so later webhooks for it (new episodes, plays) don't send them again.
- Titles set to **Keep server poster** get none of these.
- Turn **Poster** off to send only the other pieces and leave the poster as it comes.

## Poster plans

Every title has a **poster plan**: three choices that say what Simposter does with its poster.

| Where | What it sets |
|---|---|
| The editor's **Poster plan** card, under the current poster | One title, sent right away |
| The library page's **List** view: tick titles, then **Set poster plan...** | The ticked titles, sent right away after one question |
| Batch Edit, **Set poster plan...** | The ticked titles |
| A group's **Edit** in Settings → Libraries, **Poster plan** under **Library default** | The whole library |
| The same window, **Poster plan rules** | Titles with a Plex label or a Radarr/Sonarr tag |

```mermaid
flowchart LR
  H[Set by hand on the title] -->|beats| R[Matching rules]
  R -->|beat| L[Library default]
```

**Plans act as soon as they apply** (v2.1.19). A plan you set in the editor or the List view is sent at once; there's no separate Apply step. A title that gets **Keep the server's poster, add overlays**, by hand or because it gets a tagged label, has the overlays drawn on its current poster about a minute later, not only the next time another app changes the poster. A poster Simposter sent itself never gets them drawn twice.

### The plan box

The library default, each tag rule and the editor's Poster plan card use the same box for the poster (v2.1.21):

| Row | Choices |
|---|---|
| **From** | **MediUX** (your ranked creators), **Simposter design**, **Server's poster** (keep it and draw overlays on it) or **Don't touch**. A rule or the editor can also say **Same as the library**. |
| **Overlays** (beside From) | For MediUX: **None** or a preset. For the server's poster: a preset. A rule or title can use the library's. A Simposter design brings its own overlays, so it shows its **Preset** here instead. |
| **If missing** (MediUX only) | What a title gets while none of your ranked creators has the poster, and for pieces a followed set doesn't have: **Simposter design** with a preset, or **Keep the server's**. It has no overlay picker, because a design preset brings its own overlays. In the editor it's shown, not set: it comes from the tag rule or the library. |

!!! example "MediUX with pj2's overlays, else a Simposter design with pj"
    **From** MediUX, **Overlays** pj2; **If missing** Simposter design: pj.

On a phone, Overlays sits under From.

**Back to rules** on the card (and in the List view's menu) clears a plan set by hand, so the tag rules or the library default decide again.

**Overlays always have a preset.** When a title or rule names none, the overlays come from the rule's overlay preset, else the library's overlay preset, else its design preset, whether or not **Also check for new titles when a library scan runs** is on.

### Rules

| Rule setting | What it does |
|---|---|
| **Simposter design** with its own preset | For example anime-style for titles tagged anime |
| **MediUX** with **If missing** | What its titles get while none of your ranked creators has the piece: the library's choice, keep the server's, the design preset, or make it with a preset |
| **Server's poster** with **Overlays** | Keep the poster another app sent and draw this preset's overlays on it, or the library's (v2.1.21) |
| **Other pieces** | Season posters, backdrop, thumb art and title cards for those titles, each **Same as library** unless you change it (for example: titles tagged kids keep the server's poster but get Simposter design title cards). The rule's own poster plan can be **Same as library** too, so it sets only other pieces. |
| **From MediUX** (backdrop, thumb art, title cards) | The piece comes from your ranked creators' sets, is followed, and is upgraded by the daily check, whatever the title's poster plan. While no ranked creator's set has it (or that episode's card), the title gets what the library would send. MediUX thumb art goes to Jellyfin and Emby only. Title cards From MediUX also pick their **Overlays**: the library's MediUX card overlays, none, or a title card preset's overlays. |

!!! example "Examples"
    - **A mostly Simposter design TV library where shows tagged `mediux` follow MediUX**: a Sonarr tag rule `mediux` set to **From** MediUX with **If missing**: Simposter design with your preset.
    - **MediUX title cards only**: a rule for the label `Aura-titlecard` with Title cards **From MediUX** gives those shows MediUX title cards while their posters stay as they are.

### When several rules match a title

They stack piece by piece (poster, season posters, backdrop, thumb art, title cards). Each piece is decided only by the matching rules that set it; **Same as library** leaves it to the others.

```mermaid
flowchart TD
  P[One piece of one title] --> Hn{Set by hand?}
  Hn -- yes --> H[Your choice wins]
  Hn -- no --> M{Matching rules that set this piece?}
  M -- none --> L[Library default]
  M -- one --> O[That rule]
  M -- several, they differ --> HO{Is one hands-off?<br/>Keep server poster, Keep the server's, Don't send}
  HO -- yes --> K[Hands-off wins]
  HO -- no --> T[Higher rule wins<br/>rule 1 is at the top]
```

When two rules want different poster plans for one title, **Why this poster** in the editor names the other rule and says which won and why (the more hands-off plan, or the higher rule). In the List view, hover over a title's poster or plan to see the same Why line.

So with Aura-style labels you can have one rule per piece Aura handles, and a show with two of the labels gets both.

**Seeing it in the app:**

- **How rules work together**: a list on the rules screen.
- A row of chips under each rule for the pieces it sets.
- **Try a title**: tick the labels or tags a title has and see which rule decides each piece.
- In the title window, the **Poster plan** card lists each piece, what it gets and which rule (or the Library default, or a choice made by hand) decided it.

### The poster plan card

The card uses the [plan box](#the-plan-box):

| From | What happens |
|---|---|
| **MediUX** | From your best-ranked MediUX creator, upgraded when a better creator posts it. **If missing** shows what the title gets until then. |
| **MediUX: (creator)'s set** | Shown for a title whose set you imported and follow, with or without overlays as you imported it. Picking another source asks first, then stops following the set for the poster (the poster on your servers stays until the new plan sends one). |
| **Simposter design** | Simposter makes it with the preset picked in the editor, overlays included. |
| **Server's poster** | The poster on the server stays (another app's, or one you uploaded), with overlays drawn on it. |
| **Don't touch** | The poster on the server stays and Simposter leaves it alone. A poster you send from the editor still replaces it. |

**Why this poster** says in one line where the plan comes from (set by hand, a tag rule or the library default), what it does, and when Simposter last sent the poster or drew its overlays.

**Overlays**: beside MediUX or the server's poster. **None** (MediUX only) turns them off; picking a preset draws its overlays on your servers now, and later redraws (and a followed set's updates) use it. A Simposter design draws the overlays saved in its own preset.

**If it changes on the server**: what happens when something else replaces the poster.

- **By default** it follows the library: for a Simposter design, the library's **If a poster changes on the server** (Settings → Libraries, on each library), or the **Changed outside Simposter** setting in History when the library uses that (the default): list it, tell me, or put ours back. With **Keep server poster + overlays** the overlays are drawn on the new poster; otherwise nothing.
- **Each title can have its own choice**:

| Choice | When offered | What it does |
|---|---|---|
| **Library: ...** | Always | Follows the library's own choice |
| **Default: ...** | Always | The Changed outside Simposter setting (or, for Keep the server's poster, add overlays, redraws the overlays) |
| **Put our poster back** | Simposter design, or MediUX from your best creator | Sends ours again; you're told when it happens |
| **Draw the overlays again** | The plan has overlays | Redraws them on the new poster |
| **Leave it** | Always (the only choice for Keep server poster) | Listed in History. **Tell me when it happens** under it adds a notification; it shows whenever the title ends up on Leave it, also through the library setting, and ticking it saves the choice for this title. |

**Paused**: when you send a poster by hand to a MediUX title, or to a title following a MediUX set, that poster is kept and the card says **Paused: you sent this by hand**.

- **Resume plan** goes back to the plan (MediUX sends its poster again; a followed set sends the set's poster and follows it again).
- **Keep mine** (followed sets) keeps your poster and stops asking.

### Library default and examples

**Poster plan** (library default) is Simposter design unless you pick another.

- A rule that matches a title wins over it, and a plan set by hand in the editor or Batch Edit wins over both.
- New titles get it as soon as they arrive.
- Saving it applies it to every title in the library: with MediUX, their posters are sent (as when you set MediUX on many titles by hand).
- Setting it back to Simposter design returns the titles to Simposter design without a "lost its rule" note.

!!! example "Shows always from MediUX"
    Set the TV library's **Poster plan** (under **Library default**) to **MediUX**, its **Design preset** to simposter-main, and **If no creator has it yet** to make it with simposter-main.

    - Each show gets your best-ranked creator's poster among the up to 5 you rank in Settings → Sources.
    - A show none of them has gets simposter-main, replaced when one of them posts.
    - A show from your #3 creator moves to #1 or #2 when they post it.

!!! example "Movies from your design, with fallbacks"
    Keep **Every title** on Simposter design, set simposter-main's **If no poster** and **If no logo** to another preset (for example stock-poster), turn on **Retry until the preset can be met** (Automation) and put MediUX first in API Source Priority.

    - A movie with no textless poster or logo gets stock-poster on your best-ranked creator's MediUX poster.
    - It moves to a better creator's poster when one posts, and to simposter-main when a textless poster and logo exist.

**What's happening now**: when a fallback is in use the card says so, for example:

- "simposter-main can't be made yet (no poster the preset accepts), so its fallback was sent"
- "None of your ranked MediUX creators has this yet, so simposter-main was sent"
- "Using bob's poster (your #2 creator)"

The Movies and TV Shows grids show a followed set's poster with the MediUX badge, and the **Mode** filter lists it under **MediUX set you picked**.

??? note "Older names"
    | Old | Now |
    |---|---|
    | Full | **Simposter design** |
    | Overlay only | **Keep the server's poster, add overlays** |
    | Leave alone | **Keep server poster** |
    | MediUX first (later just MediUX) | **MediUX (auto pick)** |
    | MediUX first with overlays | **MediUX, with overlays** |

## Poster setup guide

The quickest way to set up automatic posters. Open it any time from **Settings → Libraries → Poster setup guide** or the Help page. (The setup wizard covers the same choices, so it no longer opens by itself after setup.)

For each library it asks:

1. Should new titles get a poster automatically, and with which preset?
2. Should Radarr/Sonarr tell Simposter the moment a title arrives (webhooks)?
3. Do you want MediUX posters, and who are your top 5 creators?
4. MediUX first or your design first?
5. What to do when your preset can't be made yet (no textless poster or logo)?
6. Do MediUX posters get overlays, and from which preset?

It shows a summary before saving. Everything it sets can be changed later in the places above; titles with a plan set by hand, or matched by a label or tag rule, keep theirs.

## Let another app own the poster

If Aura or another tool picks your posters, set those titles' **Poster from** to **Keep server poster**:

- **Overlays on**: Simposter just adds your overlays.
- **Overlays off**: Simposter doesn't touch them.

Set it per title in the editor or Batch Edit, or with rules on the library group (a Plex label or a Radarr/Sonarr tag). See [Posters from another app](../overlays/other-artwork.md#posters-from-another-app).

### Tags in Radarr and Sonarr

In Settings → Media Servers, tick **Tag the titles Simposter manages** on a Radarr or Sonarr. Simposter then adds its own tags to the titles of the library groups linked to it, so you can filter or exclude them in other tools.

| App | Tag | Means Simposter... |
|---|---|---|
| Radarr | **simposter** | manages the poster (a MediUX plan, a MediUX set you picked, or a Simposter design it has sent) |
| Radarr | **simposter-overlay** | draws overlays on it |
| Sonarr | **simposter-series** | manages the show poster |
| Sonarr | **simposter-season** | manages a season poster |
| Sonarr | **simposter-titlecards** | has title cards following a MediUX set |
| Sonarr | **simposter-overlays** | draws overlays on the show or a season |

- The tags are updated after each library scan and come off when Simposter stops managing that piece.
- **Sync tags now** runs it straight away; **Remove Simposter's tags** takes them all off.
- Your other tags are never changed, and Simposter's tags aren't offered for poster plan rules.
