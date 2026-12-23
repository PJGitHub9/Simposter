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

The **Artwork** section is the library's artwork plan: one box per piece (Poster, Backdrop, Thumb art, and Title cards for TV). Each box says where the piece comes from (**From**) and, for MediUX, what to send **Until then** (until a ranked creator has it). Point at a label for more detail.

- **Auto-send** in a box's corner makes Simposter send that piece automatically when Radarr or Sonarr adds a new title (their webhook tells Simposter straight away). The Poster box's **Auto-send** is only for Simposter design posters: off, new titles keep the server's poster until you make one; MediUX and Keep the server's posters are handled automatically whatever it says.
- **Also check for new titles when a library scan runs**, under the boxes, makes a library scan send the same artwork for new titles it finds, for a library Radarr or Sonarr doesn't manage or as a backup.

Your existing settings are shown as a plan, and nothing changes until you edit it. Nothing is saved until **Save Changes**.

#### The boxes

| Box | Choices |
|-----|---------|
| **Poster** | Simposter design with a preset; MediUX (your ranked creators) with overlays or none, and **While no ranked creator has it** (keep the server's poster, or make it with a preset); or keep the server's poster, with or without overlays. When the poster isn't Simposter design, a smaller **Design preset** box sets the preset for titles a rule or you set to Simposter design. |
| **Season posters** (TV) | **Same as the poster** (the default); **Simposter design** with a preset (its season settings; empty uses the design preset), even when the show poster is from MediUX or the server; or **Keep the server's**, so automatic sends never touch them (Batch Edit still sends them when you ask). |
| **Backdrop** | The first textless backdrop from TMDb; MediUX (your ranked creators), where the best-ranked creator's backdrop is sent and followed and swapped when a higher-ranked creator posts one, with **While no ranked creator has one** sending the TMDb backdrop or keeping the server's; or keep the server's. |
| **Thumb art** | Simposter design (a thumb art preset, or the poster preset fitted to 16:9) or keep the server's. Jellyfin and Emby only, since Silo has no thumb art. |
| **Title cards** (TV) | Simposter design with a title card preset; keep the server's, with or without a title card preset's overlays (**Overlays from**); or MediUX (your ranked creators). See [Title cards for new episodes](title-cards.md#title-cards-for-new-episodes). |

Two more switches apply when a piece comes from MediUX:

- **Keep pieces from one creator when possible** (when the poster, backdrop or title cards are MediUX): off, each piece comes from the best-ranked creator that has it, so a title can mix creators; on, the creator whose set has the most pieces for the title is used first and the rest are filled by rank.
- **Fill gaps in followed MediUX sets** (TV): a new season or episode a followed set doesn't have yet gets the design preset's season poster and the title card preset's card until the creator adds theirs.

MediUX title cards work with any poster choice: with MediUX posters they come from MediUX anyway; with a Simposter design poster, turn on **Auto-send** and new shows and episodes get them, checked daily for a better-ranked creator's card (shows with their own title card choice in a rule are left alone).

#### Check it before you save

- **Show the map** (in the Artwork header) lists, for each rule and for every other title, what those titles end up with piece by piece once rules and the Library default are worked out; what a rule sets itself is tagged **rule**.
- **Walk me through it** (in the Artwork header) asks one question at a time, like the Poster setup guide: where posters come from, what MediUX titles get until a creator has a poster, overlays, season posters, title cards, backdrop and thumb art, what happens when a new title is added, and filling followed sets. It explains how rules and a title's own plan win over the library, ends with what the library will do in plain sentences, and **Use these choices** fills in the Artwork boxes for you.

### 2. Connect Radarr and Sonarr

For posters the moment a file is imported, connect Radarr/Sonarr: the setup wizard can create the webhook for you, or in **Settings → Media Servers** click **Add webhook** under the Radarr or Sonarr's **Webhooks** (**Remove** takes it off again; only Simposter's webhooks are shown). Simposter adds one webhook for each library the Radarr or Sonarr serves, and each title gets its library's design preset. To draw some titles with another preset, add a **Simposter design** rule with that preset for their Radarr/Sonarr tag or Plex label (in the group's **Poster plan rules**). An older webhook with a preset in its address keeps working and keeps drawing with that preset (a matching rule's preset still wins); when you add the per-library webhooks, Simposter offers to remove older ones (with a preset in the address, or the earlier one for every library) so a title isn't drawn twice. If you later change the webhook secret, saving offers to update these webhooks too. You can also copy the URL from **Settings → Automation → Make a webhook URL**. See [Webhooks](../automation/webhooks.md).

### 3. What each title gets, and when

Each title gets its backdrop and thumb art once, so later webhooks for it (new episodes, plays) don't send them again. Titles set to **Keep server poster** get none of these. Turn **Poster** off to send only the other pieces and leave the poster as it comes.

## Poster plans

Every title has a **poster plan**: three choices that say what Simposter does with its poster. In the editor it's the **Poster plan** card under the current poster; in Batch Edit, **Set poster plan...**; for a whole library, the group's Edit in Settings → Libraries: **Poster plan** under **Library default** sets the plan of the whole library, and **Poster plan rules** give titles with a Plex label or a Radarr/Sonarr tag another one. A **Simposter design** rule can name its own preset, for example anime-style for titles tagged anime. A **MediUX** rule has **Until then**: what its titles get while none of your ranked creators has the piece (the library's choice, keep the server's, the design preset, or make it with a preset). Example, a mostly Simposter design TV library where shows tagged `mediux` follow MediUX: a Sonarr tag rule `mediux` set to **MediUX (auto pick)** with **Until then: make it with** your preset. A rule's **Other pieces** sets the rest for those titles: season posters, backdrop, thumb art and title cards, each **Same as library** unless you change it (for example: titles tagged kids keep the server's poster but get Simposter design title cards). A rule's own poster plan can be **Same as library** too, so it sets only other pieces. Backdrop, thumb art and title cards also offer **From MediUX**: the piece comes from your ranked creators' sets, is followed, and is upgraded by the daily check, whatever the title's poster plan. While no ranked creator's set has that piece (or that episode's card), the title gets what the library would send for it. MediUX thumb art goes to Jellyfin and Emby only. Title cards From MediUX also pick their **Overlays**: the library's MediUX card overlays, none, or a title card preset's overlays. For example, a rule for the label `Aura-titlecard` with Title cards **From MediUX** gives those shows MediUX title cards while their posters stay as they are.

**When several rules match a title**, they stack piece by piece. Each piece (poster, season posters, backdrop, thumb art, title cards) is decided only by the matching rules that set it; **Same as library** leaves it to the others. If two rules set a piece differently, the hands-off choice wins (**Keep server poster**, **Keep the server's** or **Don't send**); if they still tie (for example **Send it** and **From MediUX**), the higher rule wins (rules are numbered, 1 at the top). A piece no rule sets follows the Library default, and a plan you set by hand on a title beats every rule. So with Aura-style labels you can have one rule per piece Aura handles, and a show with two of the labels gets both. The rules screen shows this: a **How rules work together** list, a row of chips under each rule for the pieces it sets, and a **Try a title** box where you tick the labels or tags a title has and see which rule decides each piece. In the title window, the **Poster plan** card lists each piece, what it gets and which rule (or the Library default, or a choice made by hand) decided it.

### The poster plan card

- **Poster from**:
  - **Simposter design**: Simposter makes it with one of your poster presets (the default).
  - **MediUX (auto pick)**: from your best-ranked MediUX creator, else the library's design preset, and upgraded when a better creator posts it. A title whose set you imported and follow shows **MediUX: (creator)'s set** instead, with or without overlays as you imported it. Picking another source there asks first, then stops following the set for the poster (the poster on your servers stays until the new plan sends one). If you stop following, the card shows **Keep server poster** (with overlays if you imported with them), so the imported poster stays.
  - **Keep server poster**: the poster on the server stays (another app's, or one you uploaded).
- **Overlays**: draw a preset's overlays on that poster. A Simposter design draws the overlays saved in its own preset. For the other sources, **Overlays from** picks the preset: picking one draws its overlays on your servers now, and later redraws (and a followed set's updates) use it.
- **If it changes on the server**: what happens when something else replaces the poster. For a Simposter design it's the library's **If a poster changes on the server** (Settings → Libraries, on each library), or the **Changed outside Simposter** setting in History when the library uses that (the default): list it, tell me, or put ours back; with **Keep server poster + overlays** the overlays are drawn on the new poster; otherwise nothing.
  - Each title can have its own choice: pick it in the card's **If it changes on the server** list. **Library: ...** follows the library's own choice, and **Default: ...** the Changed outside Simposter setting (or, for Server poster + overlays, redraws the overlays). The other choices depend on the plan: **Put our poster back** (a Simposter design, or MediUX from your best creator; you're told when it happens), **Draw the overlays again** (when the plan has overlays) and **Leave it** (listed in History), with **Tell me when it happens** under it for a notification too (shown whenever the title ends up on Leave it, also through the library setting; ticking it saves the choice for this title). Keep server poster has only Leave it.
- **Paused**: when you send a poster by hand to a MediUX title, or to a title following a MediUX set, that poster is kept and the card says **Paused: you sent this by hand**. **Resume plan** goes back to the plan (MediUX sends its poster again; a followed set sends the set's poster and follows it again). **Keep mine** (followed sets) keeps your poster and stops asking.

### Library default and examples

- **Poster plan** (library default): Simposter design unless you pick another. A rule that matches a title wins over it, and a plan set by hand in the editor or Batch Edit wins over both. New titles get it as soon as they arrive. Saving it applies it to every title in the library: with MediUX, their posters are sent (as when you set MediUX on many titles by hand). Setting it back to Simposter design returns the titles to Simposter design without a "lost its rule" note.
- Example, shows always from MediUX: set the TV library's **Poster plan** (under **Library default**) to **MediUX**, its **Design preset** to simposter-main, and **If no creator has it yet** to make it with simposter-main. Each show gets your best-ranked creator's poster among the up to 5 you rank in Settings → Sources; a show none of them has gets simposter-main, replaced when one of them posts. A show from your #3 creator moves to #1 or #2 when they post it.
- Example, movies from your design with fallbacks: keep **Every title** on Simposter design, set simposter-main's **If no poster** and **If no logo** to another preset (for example stock-poster), turn on **Retry until the preset can be met** (Automation) and put MediUX first in API Source Priority. A movie with no textless poster or logo gets stock-poster on your best-ranked creator's MediUX poster; it moves to a better creator's poster when one posts, and to simposter-main when a textless poster and logo exist.
- **What's happening now**: when a fallback is in use the card says so, for example "simposter-main can't be made yet (no poster the preset accepts), so its fallback was sent", or "None of your ranked MediUX creators has this yet, so simposter-main was sent", or "Using bob's poster (your #2 creator)".

The Movies and TV Shows grids show a followed set's poster with the MediUX badge, and the **Mode** filter lists it under **MediUX set you picked**.

Older names: Full is **Simposter design**, Overlay only is **Server poster + overlays**, Leave alone is **Keep server poster**, MediUX first (later just MediUX) is **MediUX (auto pick)**, and MediUX first with overlays is **MediUX (auto pick) + overlays**.

## Poster setup guide

The quickest way to set up automatic posters. Open it any time from **Settings → Libraries → Poster setup guide** or the Help page (the setup wizard covers the same choices, so it no longer opens by itself after setup). For each library it asks: should new titles get a poster automatically (and with which preset), should Radarr/Sonarr tell Simposter the moment a title arrives (webhooks), do you want MediUX posters (and your top 5 creators), MediUX first or your design first, what to do when your preset can't be made yet (no textless poster or logo), and whether MediUX posters get overlays (and which preset). It shows a summary before saving. Everything it sets can be changed later in the places below; titles with a plan set by hand, or matched by a label or tag rule, keep theirs.

## Let another app own the poster

If Aura or another tool picks your posters, set those titles' **Poster from** to **Keep server poster**, with **Overlays** on (Simposter just adds your overlays) or off (Simposter doesn't touch them). Set it per title in the editor or Batch Edit, or with rules on the library group: a Plex label or a Radarr/Sonarr tag. See [Posters from another app](../overlays/other-artwork.md#posters-from-another-app).

**Tags in Radarr and Sonarr**: in Settings → Media Servers, tick **Tag the titles Simposter manages** on a Radarr or Sonarr to have Simposter add its own tags to the titles of the library groups linked to it, so you can filter or exclude them in other tools. Radarr gets **simposter** (Simposter manages the poster: a MediUX plan, a MediUX set you picked, or a Simposter design it has sent) and **simposter-overlay** (Simposter draws overlays on it). Sonarr gets **simposter-series** (show poster), **simposter-season** (a season poster), **simposter-titlecards** (title cards follow a MediUX set) and **simposter-overlays** (overlays on the show or a season). The tags are updated after each library scan and come off when Simposter stops managing that piece. **Sync tags now** runs it straight away and **Remove Simposter's tags** takes them all off. Your other tags are never changed, and Simposter's tags aren't offered for poster plan rules.
