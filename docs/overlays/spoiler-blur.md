# Spoiler blur

Title cards can give away an episode before you've watched it. The spoiler blur blurs the card and hides its name until the episode is watched, then puts the card back sharp. Added in v2.1.0.

Add one from **Overlays → Starter overlays**, then tick it in a title card preset (or in the library's title card overlays).

| Starter | Blurs | Until | Servers |
| --- | --- | --- | --- |
| **Spoiler blur - one person** | Each episode the person hasn't watched | That person watches it | Plex, Jellyfin, Emby, Silo |
| **Spoiler blur - show label** | Every episode of the show | You remove the label `spoiler` | Plex (labels are Plex only) |

Both draw a strong blur over the whole card (which hides the episode name too), then the episode code (`S01E05`) sharp on top. The one-person version adds "Not watched yet".

## Pick the person

A title card is one image that everyone on the server sees, so "watched" has to follow one person.

1. Open **Spoiler blur - one person** in the Overlay Manager.
2. In its whole-overlay rule **Watched by is not**, pick the person from the list (it lists everyone on your servers). Until you do, nothing is blurred.
3. Save. To follow someone else in another library, duplicate the overlay and pick that person.

The name is matched without case. If the same person has a different name on another server (EnglandPJ on Plex, PJ97 on Silo), list both, separated by a comma: `EnglandPJ, PJ97`. Each server uses the name it has, and the card is sharp once that person has watched the episode there.

The preview's **Example values** use the **Watched the episode** test value, not your server. Pick **A real show** to see the card as it will be drawn.

## Where "watched" comes from

| Server | Who can be picked | How Simposter knows they watched |
| --- | --- | --- |
| Plex | Every account on the server (Settings → Users) | The owner: Plex's watched mark. Anyone else: their play history on the server |
| Jellyfin / Emby | Every user | Their played mark |
| Silo | Every profile | The profile's watched mark. A profile with a PIN can't be read, except the main profile when its PIN is in Settings → Media Servers |

If Simposter can't tell (the person isn't on that server, or the server can't be reached), the card is **not** blurred, and the render log says why.

## When the card turns sharp

| Trigger | Delay | Setup |
| --- | --- | --- |
| Tautulli webhook (Plex) | About 20 seconds | Add `"username": "{username}"` and `"grandparent_rating_key": "{grandparent_rating_key}"` to the Tautulli webhook's JSON, and turn on its **Watched** trigger. Only the person you picked counts; anyone else watching changes nothing |
| Jellyfin's Webhook plugin | About 20 seconds | See [Jellyfin](#jellyfin) below. Only the person you picked counts. Marking an episode unwatched blurs its card again |
| Overlay Refresh | Its schedule | Nothing: every scheduled run checks the watched state again (all servers, including Jellyfin, Emby and Silo). Overlay Refresh is off until you turn it on with a schedule |

The Tautulli webhook doesn't need `watched` in its `event_types` for this, so it doesn't redraw posters when someone watches.

Emby and Silo have no instant trigger yet, so their cards turn sharp on the next Overlay Refresh.

### Jellyfin

Install **Webhook** from Jellyfin's plugin catalog (Dashboard → Plugins → Catalog), restart Jellyfin, then in Dashboard → Plugins → Webhook:

1. **Server Url**: your Jellyfin address (any value works for Simposter).
2. **Add Generic Destination**:
    - **Webhook Url**: `http://your-simposter:8003/api/webhook/jellyfin` (Settings → Automation → Webhooks → Jellyfin makes it for you).
    - **Notification Type**: tick **Playback Stop** and **User Data Saved**.
    - **Item Type**: tick **Episodes**.
    - Tick **Send All Properties (ignores template)**.
    - If you set a webhook secret in Simposter, add a request header `X-Webhook-Secret` with it.
3. Save.

Playback Stop counts when the episode was played to the end; User Data Saved counts when it's marked watched or unwatched by hand. Every other event is ignored, and so is anyone a **Watched by** rule doesn't name. The webhook only checks title cards: it never makes posters.

To check it, play an episode to the end (or mark one watched) as the person you picked: Simposter's log shows a `[JELLYFIN_WEBHOOK]` line saying what it did. With `?test=true` on the address it only says what it would do.

## Your own rules

`watched_by` is a rule field in the overlay editor (group Item): **Watched by is not Sam** draws a layer until Sam has watched the episode; **Watched by is Sam** draws it once Sam has. It only works on title cards. The preview has a **Watched the episode** test value to see both states.
