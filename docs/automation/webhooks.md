# Radarr, Sonarr and webhooks

Radarr and Sonarr tell Simposter the moment a movie or episode is imported, so posters arrive without a scan. This page covers connecting them; the webhooks themselves are in [Webhooks](webhooks.md).

![Settings → Connections, with Radarr & Sonarr below the servers](../images/settings-media-servers.png)

**Settings → Media Servers** also has a Radarr section and a Sonarr section. Add an instance with its address and API key (Radarr/Sonarr: Settings → General → API Key) and press Test Connection. You can add several, for example a separate 4K Radarr.

Simposter uses them for three things:

- **Libraries**: tick the libraries each instance serves under **Libraries** on its card (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one Radarr or Sonarr, so ticking a library that's on another one moves it; unticking leaves it with none (no webhook, no tags). The library's own page shows which one it uses, with an **Edit** link back to the card.
- **Tags for rules**: a library's rules can use the tags of the Radarr or Sonarr it's ticked on, in [poster plan rules](../guide/poster-plans.md#posters-from-another-app). For this Simposter only reads tags.
- **Webhooks**: under an instance's **Webhooks**, **Add webhook** creates Simposter's webhook in Radarr or Sonarr for each ticked library that has none yet, and **Remove** takes one off again. Once an instance has webhooks, saving after you tick or untick a library adds or removes that library's webhook. The card says when a library has no webhook yet, with a button that goes straight there (v2.3.0-beta.10). See [Webhooks](webhooks.md).
- **Simposter's own tags** (optional): **Tag the titles Simposter manages** adds tags such as `simposter` to the titles whose posters Simposter manages, so you can filter on them in other tools. Your other tags are never changed. See [Let another app own the poster](../guide/poster-plans.md#posters-from-another-app).

Removing an instance unlinks it from its groups.

## Webhooks

Simposter can generate and send a poster automatically the moment new media is imported, without you ever opening the app. Three sources are supported: **Radarr** (movies), **Sonarr** (TV), and **Tautulli** (either, event-driven off Plex activity instead of the *arr apps).

All three URLs are also generated for you in **Settings → New titles** — you don't have to hand-build them, but this page explains what each part means and covers a couple of things the generator doesn't show (dry-run testing, poster plans).

### Shared setup

![Settings → New titles](../images/settings-automation.png)

| Setting | Where | What it does |
|---|---|---|
| **Webhook secret** | Settings → New titles → Webhook Secret | Optional; recommended if Simposter is reachable from outside your LAN. Once set, every webhook call must include it, either as a query param (`?secret=yoursecret`, works with all three) or an `X-Webhook-Secret` header (if the sending app supports custom headers). Unset, no secret is required (the old trusted-network behaviour). When you change or remove it and save, Simposter offers to update the Simposter webhooks already in your saved Radarr and Sonarr. |
| **Existing content mode** | Settings → New titles | What happens when a webhook fires for something that already has a poster (below) |
| **Smart retry** | System → Tasks | If a render doesn't meet the template's ideal conditions (no clearlogo, no textless poster), the item is queued and retried on the interval set there, instead of leaving a permanently imperfect poster. See the [retry queue](../guide/history.md#retry-queue). |
| **Plex label to add** | Settings → Library groups → Every group (optional, Plex only) | Every item a webhook sends a poster for also gets this label, handy for filtering or smart collections on what Simposter has touched. Separate from the labels to remove, which are on each group's page (step 5). |

**Existing content mode**

| Mode | What it does |
|---|---|
| `Resend` (default for new installs) | If a Simposter poster was already sent for this item, re-pushes the cached render instead of re-rendering. Also protects hand-tuned posters from an automated re-trigger. |
| `Regenerate` | Always makes a fresh poster (the default before v1.9.158; installs that never changed it keep it) |

**Poster plans and webhooks**

| Plan | What all three webhooks do |
|---|---|
| **Don't touch** | Skip the title |
| **Server's poster + overlays** | Draw only the design's overlays on its current poster, instead of a full render |

Set the plan per title (Batch Edit or the editor) or with poster plan rules on each library group in **Settings → Library groups** (a Plex label such as `Custom` can mean Don't touch). The old "Webhook Ignore Labels" setting became Don't touch rules on upgrade, and those titles are now also skipped by Overlay Refresh, retries, Batch Edit and Media Mirror. See [Posters from another app](../guide/poster-plans.md#posters-from-another-app).

### One webhook for each library

Simposter adds one webhook for each library a Radarr or Sonarr serves, with no design in the address. It's called **Simposter**, or **Simposter (Movies)** and so on when that Radarr or Sonarr serves more than one library. Webhooks you already have keep their name.

```
http://your-server:8003/api/webhook/radarr?group_id=<library id>
http://your-server:8003/api/webhook/sonarr?include_seasons=true&group_id=<library id>
```

#### Which Radarr or Sonarr serves a library

- **Exactly one per library**: ticked under **Libraries** on its card in Settings → Connections, or on the wizard's Radarr & Sonarr step. The lists show each one's address (host and port) so you can tell them apart.
- **Ticking** a library that's on another one moves it there. **Unticking** leaves it with none, and its webhook is removed when you save.
- **A new library** starts on the first enabled one in Settings → Connections.
- **One Radarr serving two libraries** gets a webhook for each. Each looks the title up in its own library, so only the library that has it gets a poster; the other webhook stops quietly (at once when Simposter already knows the title is in the other library).

#### How webhooks get added and moved

- **Setup wizard** (after its library step, including on a re-run): first adds the webhooks each Radarr now needs, then removes the ones for libraries another Radarr serves now. With the webhook box ticked, it asks for the Simposter address before it moves on.
- **If one Radarr/Sonarr can't take its new webhooks**, it keeps its old ones and a note names it. The others still switch over, and the webhooks of libraries that moved are only removed once every Radarr (or every Sonarr) took its new ones.
- **In Settings**, once a Radarr or Sonarr has webhooks, saving after you tick or untick a library moves its webhook the same way. **Add webhook** under **Webhooks** adds any that are missing; it makes this kind of webhook by default (**Each movie/TV library**, or pick one library).
- **Make a webhook URL** (Settings → New titles) builds the same per-library address (`?group_id=`) and needs a library to build one.
- **Older addresses** with `?group=<library name>` or `?library_id=<Plex library id>` still work and are treated as that library's webhook. If the name or id no longer matches a library, it acts as an older webhook (below).

#### Which design draws a title

1. The design of a **Simposter design** rule that matches its Radarr/Sonarr tag or Plex label (Settings → Library groups, the group's **Poster plan rules**).
2. Its library's **Design** (the group's **Library default**).
3. The design in the webhook address, for addresses that have one (below).

With none of these, the title gets no poster and the log says to set a design. Settings → Library groups and the v2 tour also mark such a library.

#### Older webhooks

A webhook from before v1.9.140 with no library in its address (the earlier "every library" kind, or one with a design in its address) keeps working.

- **Listed** as older webhooks in the setup wizard and Settings → Connections, with an offer to remove them.
- **While one is kept**, the wizard and a Settings save add no library webhooks to that Radarr/Sonarr (they would send each title twice). Remove it to switch that Radarr/Sonarr to one webhook per library.
- **Its design**: each of its libraries with no design takes that design over, whether you add the new webhooks before or after removing it. Only the design: making posters for new titles a scan finds stays as it was.
- **Never draws a title twice** next to the per-library ones:

```mermaid
flowchart LR
  O[Older webhook arrives first] --> OP[Title gets the older<br/>webhook's design]
  N[A library's webhook arrives first] --> W[Older one waits]
  W -->|no library webhook<br/>finds the title| R[Older one runs]
  W -->|found| X[Older one is skipped]
```

### Library groups

Each Radarr/Sonarr webhook is for one **library group** (a library, with all the servers in it; see [Library groups](../servers/index.md#library-groups)). The setup wizard and Settings → Connections add them for you. To make one by hand, pick the library in **Settings → New titles → Make a webhook URL**; the URL gets the group's id:

```
http://your-server:8003/api/webhook/radarr?group_id=<group id>
```

- The item is looked up across the group's libraries, and the poster goes to **every library in the group**.
- The group's libraries are searched in order (Plex first when the group has one) until one has the title.
- If a Jellyfin/Emby server in the group hasn't imported the file yet when the webhook arrives (common with upgrades, which can get a new item there), Simposter looks for it again over the next ~40 minutes and sends the poster as soon as it shows up, with its own notification. That server's next library scan also delivers it, so nothing is lost after a restart.
- Older addresses with `?group=<name>` (matched ignoring upper/lower case) or `?library_id=<Plex library id>` still work and count as that library's webhook. Renaming the library breaks a `?group=` address, so the id is the safer choice.

A webhook with no library in its address is the older kind (see **Older webhooks** above): it still works and searches Plex first, then the Jellyfin/Emby libraries in your library groups, but new ones are always per library.

### Radarr

**URL:**
```
http://your-server:8003/api/webhook/radarr?group_id=<group id>
```
One per library (see **Library groups**).

!!! note "A design in the address"
    A template and design can still be put in the path (`.../api/webhook/radarr/{template_id}/{preset_id}?group_id=...`), but are best left out: without them each title uses its library's design.

    - With them, the URL's design is used instead of the library's (a matching rule's design still wins), so an older one-design webhook keeps its look.
    - If that design was deleted, the library's is used.

**Radarr setup:** Settings → Connect → add a Webhook connection.
- **Trigger on:** On Import, On Upgrade
- **Method:** POST
- **URL:** the address above (add `&secret=yoursecret` if you've set a webhook secret)

Radarr sends its own fixed payload shape (no template configuration needed on Radarr's side) — Simposter reads `movie.tmdbId`, `movie.title`, `movie.year` from it and looks up the matching item by TMDb ID. The match is exact, not a substring check — a webhook for TMDb ID `58` won't accidentally match an unrelated item whose ID happens to start with those digits (e.g. `5825`).

**Test/dry-run:** add `&test=true` to the URL. Logs the event and what *would* happen, without generating or sending a poster.

### Sonarr

**URL:**
```
http://your-server:8003/api/webhook/sonarr?include_seasons=true&group_id=<group id>
```
One per library, as for Radarr.

**Sonarr setup:** Settings → Connect → add a Webhook connection.
- **Trigger on:** On Import, On Upgrade
- **Method:** POST
- **URL:** the address above (`&secret=yoursecret` if applicable)

Optional query param:
- `include_seasons` (default `true`) — when true, generates posters for all seasons in addition to the series poster; set to `false` for series-poster-only.

Matches the show by TVDb ID (exact match). A newly-added show generates both the series poster and every season poster in one run; an episode import for an existing show only regenerates the affected season.

**Test/dry-run:** add `&test=true` to the URL.

### Tautulli

**URL:**
```
http://your-server:8003/api/webhook/tautulli?event_types=added
```
Each title is drawn with its library's design, so the address needs no design. `template_id` and `preset_id` can still be added as query parameters; as with older Radarr and Sonarr addresses, that design is then used instead of the library's (a matching rule's design still wins). Without `event_types`, Simposter acts on `watched` and `added`. You define the JSON body yourself in Tautulli (below).

**Method:** POST
**Trigger:** Recently Added (or whichever notification agent event you want to map — see Event Types below)

**JSON Payload — Movies:**
```json
{
  "event": "{action}",
  "media_type": "{media_type}",
  "title": "{title}",
  "year": "{year}",
  "rating_key": "{rating_key}",
  "tmdb_id": "{themoviedb_id}",
  "thetvdb_id": "{thetvdb_id}"
}
```

**JSON Payload — TV Shows:**
```json
{
  "event": "{action}",
  "media_type": "{media_type}",
  "title": "{show_name}",
  "year": "{year}",
  "rating_key": "{rating_key}",
  "tmdb_id": "{themoviedb_id}",
  "thetvdb_id": "{thetvdb_id}"
}
```

**Event Types** (`event_types` query param — comma-separate multiple):

| Tautulli Event | Simposter value | Fires when |
|----------------|-----------------|------------|
| `library.new` / `created` | `added` | New media added |
| `library.update` | `updated` | Metadata updated |
| `playback.stop` / `watched` | `watched` | Playback finished / Tautulli's Watched trigger |

**Spoiler blur:** a watched episode by the person a "Watched by" rule names redraws that show's title cards, whatever `event_types` says. Add `"username": "{username}"` and `"grandparent_rating_key": "{grandparent_rating_key}"` to the JSON (see [Spoiler blur](../overlays/other-artwork.md#when-the-card-turns-sharp)).

**Test/dry-run:** append `&test=true` — logs the event without generating a poster.

### Jellyfin

The Jellyfin webhook (`/api/webhook/jellyfin`, v2.1.0) is for the [spoiler blur](../overlays/other-artwork.md#jellyfin) only: it tells Simposter when someone finished an episode or marked it watched, so that show's title cards are checked again. It doesn't make posters; Radarr and Sonarr do that for Jellyfin. Setup is on the spoiler blur page.

### Debugging a webhook that isn't firing

This is a general troubleshooting checklist — two of the steps below use test tools that are easy to confuse with each other, so read #2 and #5 carefully: they're different things.

1. **`GET /api/webhook/test`** — a plain, generic connectivity check, unrelated to Radarr/Sonarr/Tautulli specifically. Hit it directly in a browser (`http://your-server:8003/api/webhook/test`) to confirm the Simposter server itself is reachable at all, before troubleshooting anything webhook-specific.
2. **`test=true`**: a dry-run flag for one *specific* webhook call. It logs what Simposter received and parsed out of the payload without touching Plex or generating anything.
    - It isn't set inside Radarr/Sonarr/Tautulli or in Simposter's Settings. Add it by hand to the same webhook URL you already set up, then open that in a browser or `curl` it, e.g.:

        ```
        http://your-server:8003/api/webhook/radarr?group_id=<library id>&test=true
        ```

    - Copy the library's address from Settings and add `&test=true` to the end (use `?test=true` only if the address has no `?` yet).
3. Check the **Logs** page — every real (non-test) webhook call is also logged with the media title and how long it took (`[RADARR]`/`[SONARR]`/`[TAUTULLI]` categories), so you can confirm it arrived even without appending `test=true`.
4. Confirm the item isn't set to Don't touch (a rule on its library group, or set by hand).
5. Check the log line about where Simposter searched — if it says there was nowhere to look, check that your library group is saved in Settings → Library groups and the server is enabled in Settings → Connections.
6. If you've set a webhook secret, double check it's actually being sent — a mismatched or missing secret is rejected with 401, not an error dialog.
