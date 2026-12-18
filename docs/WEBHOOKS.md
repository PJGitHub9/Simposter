# Webhooks

Simposter can generate and send a poster automatically the moment new media is imported, without you ever opening the app. Three sources are supported: **Radarr** (movies), **Sonarr** (TV), and **Tautulli** (either, event-driven off Plex activity instead of the *arr apps).

All three URLs are also generated for you in **Settings → Automation** — you don't have to hand-build them, but this page explains what each part means and covers a couple of things the generator doesn't show (dry-run testing, poster plans).

---

## Shared setup

**Webhook secret** (optional, recommended if Simposter is reachable from outside your LAN): set one in **Settings → Automation → Webhook Secret**. Once set, every webhook call must include it, either as a query param (`?secret=yoursecret`, works with all three below) or an `X-Webhook-Secret` header (if the sending app supports custom headers). Leaving it unset preserves the old trusted-network behavior — no secret required. When you change or remove the secret and save, Simposter offers to update the Simposter webhooks already in your saved Radarr and Sonarr.

![Settings → Automation](images/settings-automation.png)

**Keep server poster and Server poster + overlays** *(poster plans)*: a title set to **Keep server poster** is skipped by all three webhooks; a title set to **Server poster + overlays** gets only the preset's overlays drawn on its current poster instead of a full render. Set the plan per title (Batch Edit or the editor) or with poster plan rules on each library group in **Settings → Libraries** (a Plex label such as `Custom` can mean Keep server poster). The old "Webhook Ignore Labels" setting became Keep server poster rules on upgrade, and those titles are now also skipped by Overlay Refresh, retries, Batch Edit and Media Mirror. See [OVERLAYS.md](OVERLAYS.md#posters-from-another-app).

**Existing content mode** (**Settings → Automation**): controls what happens when a webhook fires for something that already has a poster.
- `Regenerate` *(default)* — always creates a fresh poster
- `Resend` — if a Simposter poster was already sent for this item, just re-pushes the cached render instead of re-rendering. Also protects manually tuned posters from being overwritten by an automated re-trigger.

**Smart retry**: if a webhook-triggered render doesn't meet the ideal template conditions (no clearlogo found, no textless poster available), the item is queued and retried automatically on the interval configured in Settings → Automation, instead of leaving a permanently-imperfect poster. See **Smart Retry Queue** in [COLLECTIONS_AND_POSTERS.md](COLLECTIONS_AND_POSTERS.md).

**Plex label to add** (**Settings → Automation → When sending**, optional, Plex only): if set, every item a webhook successfully sends a poster for also gets tagged with this label — handy for filtering/smart-collections on what Simposter has touched. Separate from the labels to remove, which are set per library in Settings → Libraries.

---

## One webhook for each library (v1.9.140)

Simposter adds one webhook for each library a Radarr or Sonarr serves, named after the library (e.g. **Simposter (Movies)**), with no preset in the address:

```
http://your-server:8003/api/webhook/radarr?group_id=<library id>
http://your-server:8003/api/webhook/sonarr?include_seasons=true&group_id=<library id>
```

Which libraries a Radarr or Sonarr serves comes from the library's **Radarr/Sonarr** link in Settings → Libraries. A library that isn't linked counts for the first Radarr (movies) or Sonarr (TV) in Settings → Media Servers. When one Radarr serves two libraries it gets a webhook for each: each looks the title up in its own library, so only the library that has it gets a poster, and the other webhook stops quietly (at once when Simposter already knows the title is in the other library). The setup wizard updates the webhooks after its library step, including on a re-run, so a library you link to another Radarr there moves to it, and a Radarr left with no library loses its webhook. If you change a link later, **Each movie/TV library** in Settings → Media Servers adds the missing webhooks, and the webhook left in the other Radarr is listed with the older ones to remove.

Settings → Automation's **Make a webhook URL** builds the same per-library address (`?group_id=`), and needs a library to build one. An older address with `?group=<library name>` or `?library_id=<Plex library id>` still works and is treated as that library's webhook. If the name or id no longer matches a library, it acts as an older webhook (below).

Each title is drawn with, in order:
1. the preset of a **Simposter design** rule that matches its Radarr/Sonarr tag or Plex label (Settings → Libraries, the group's **Poster plan rules**),
2. its library's **Design preset** (the group's **Library default**),
3. the preset in the webhook address, for addresses that have one (below).

With none of these, the title gets no poster and the log says to set a design preset. Settings → Media Servers → **Add webhook** makes this kind of webhook by default (**Each movie/TV library**, or pick one library).

**Older webhooks.** A webhook from before v1.9.140 with no library in its address (the earlier "every library" kind, or one with a preset in its address) keeps working. The setup wizard and Settings → Media Servers list them as older webhooks and offer to remove them. Kept, it never draws a title twice next to the per-library ones: whichever arrives first makes the poster and the other is skipped. When it comes first the title gets the older webhook's preset. When a library's webhook comes first but that library doesn't have the title, the older webhook's turn comes after all, so the title still gets a poster.

---

## Library groups

Point Radarr/Sonarr at a **library group** — the recommended setup with any server, and the way to reach more than one server — see [MEDIA_SERVERS.md](MEDIA_SERVERS.md#library-groups). In **Settings → Automation**, pick the group in the generator's **Library group** dropdown; the URL gets a `group` parameter with the group's name:

```
http://your-server:8003/api/webhook/radarr/uniformlogo/default?group=Movies
```

- The item is looked up across the group's libraries, and the poster goes to **every library in the group**.
- The group's libraries are searched in order (Plex first when the group has one) until one has the title.
- If a Jellyfin/Emby server in the group hasn't imported the file yet when the webhook arrives (common with upgrades, which can get a new item there), Simposter looks for it again over the next ~40 minutes and sends the poster as soon as it shows up, with its own notification. That server's next library scan also delivers it, so nothing is lost after a restart.
- The name is matched ignoring upper/lower case, among groups of the right type (movie groups for Radarr, TV groups for Sonarr). Renaming a group changes its URL, so update it in Radarr/Sonarr afterwards.

Without a group, a webhook searches all your libraries: Plex's when Plex is configured, otherwise every Jellyfin/Emby library (from your library groups, or directly from the servers if you have none). A group URL is the more predictable choice.

---

## Radarr

**URL:**
```
http://your-server:8003/api/webhook/radarr/{template_id}/{preset_id}
```
Template and preset are part of the URL path, not query params — e.g. `.../api/webhook/radarr/uniformlogo/default`. Both are optional: without them (`.../api/webhook/radarr`) each title uses its library's design preset. With them, the URL's preset is used instead of the library's (a matching rule's preset still wins), so an older one-preset webhook keeps its look. If that preset was deleted, the library's is used.

**Radarr setup:** Settings → Connect → add a Webhook connection.
- **Trigger on:** On Import, On Upgrade
- **Method:** POST
- **URL:** the path above (add `?secret=yoursecret` if you've set a webhook secret)

Radarr sends its own fixed payload shape (no template configuration needed on Radarr's side) — Simposter reads `movie.tmdbId`, `movie.title`, `movie.year` from it and looks up the matching item by TMDb ID. The match is exact, not a substring check — a webhook for TMDb ID `58` won't accidentally match an unrelated item whose ID happens to start with those digits (e.g. `5825`).

**Test/dry-run:** append `?test=true` to the URL (the base Radarr URL has no other query params, so this is the first one — `&test=true` only if you're also passing `?secret=...`, in which case it becomes `&test=true` after that). Logs the event and what *would* happen, without generating or sending a poster.

---

## Sonarr

**URL:**
```
http://your-server:8003/api/webhook/sonarr/{template_id}/{preset_id}
```

**Sonarr setup:** Settings → Connect → add a Webhook connection.
- **Trigger on:** On Import, On Upgrade
- **Method:** POST
- **URL:** the path above (`?secret=yoursecret` if applicable)

Optional query param:
- `include_seasons` (default `true`) — when true, generates posters for all seasons in addition to the series poster; set to `false` for series-poster-only.

Matches the show by TVDb ID (exact match). A newly-added show generates both the series poster and every season poster in one run; an episode import for an existing show only regenerates the affected season.

**Test/dry-run:** append `?test=true` (or `&test=true` if you're already passing `?secret=...` or `?include_seasons=...`).

---

## Tautulli

**URL:**
```
http://your-server:8003/api/webhook/tautulli?template_id=uniformlogo&preset_id=default&event_types=added
```
Unlike Radarr/Sonarr, Tautulli's template/preset are query params, not path segments — because Tautulli's payload is fully custom (you define the JSON body yourself), so Simposter can't infer anything from Tautulli's side.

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
| `playback.stop` | `watched` | Playback finished |

**Test/dry-run:** append `&test=true` — logs the event without generating a poster.

---

## Debugging a webhook that isn't firing

This is a general troubleshooting checklist — two of the steps below use test tools that are easy to confuse with each other, so read #2 and #5 carefully: they're different things.

1. **`GET /api/webhook/test`** — a plain, generic connectivity check, unrelated to Radarr/Sonarr/Tautulli specifically. Hit it directly in a browser (`http://your-server:8003/api/webhook/test`) to confirm the Simposter server itself is reachable at all, before troubleshooting anything webhook-specific.
2. **`test=true`** — a dry-run flag for one *specific* webhook call. It's not something you configure inside Radarr/Sonarr/Tautulli or set anywhere in Simposter's Settings — you add it yourself, by hand, as an extra query param on the exact same webhook URL you already set up (the one from the Radarr/Sonarr/Tautulli sections above), then paste that into a browser or `curl` it directly. It logs what Simposter received and parsed out of the payload without touching Plex or generating anything, e.g.:
   ```
   http://your-server:8003/api/webhook/radarr/uniformlogo/default?test=true
   ```
   Use `?test=true` if it's the first query param on the URL, or `&test=true` if you're already passing `secret`/`include_seasons`/`template_id` — see each section above for the exact join character for that source.
3. Check the **Logs** page — every real (non-test) webhook call is also logged with the media title and how long it took (`[RADARR_WEBHOOK]`/`[SONARR_WEBHOOK]`/`[TAUTULLI_WEBHOOK]` prefixes), so you can confirm it arrived even without appending `test=true`.
4. Confirm the item isn't set to Keep server poster (a rule on its library group, or set by hand).
5. Check the log line about where Simposter searched — if it says there was nowhere to look, check that your library group is saved in Settings → Libraries and the server is enabled in Settings → Media Servers.
6. If you've set a webhook secret, double check it's actually being sent — a mismatched or missing secret is a silent rejection (403), not an error dialog.
