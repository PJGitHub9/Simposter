# Radarr and Sonarr

Radarr and Sonarr tell Simposter the moment a movie or episode is imported, so posters arrive without a scan. This page covers connecting them; the webhooks themselves are in [Webhooks](webhooks.md).

![Settings → Media Servers, with Radarr & Sonarr below the servers](../images/settings-media-servers.png)

**Settings → Media Servers** also has a Radarr section and a Sonarr section. Add an instance with its address and API key (Radarr/Sonarr: Settings → General → API Key) and press Test Connection. You can add several, for example a separate 4K Radarr.

Simposter uses them for three things:

- **Libraries**: tick the libraries each instance serves under **Libraries** on its card (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one Radarr or Sonarr, so ticking a library that's on another one moves it; unticking leaves it with none (no webhook, no tags). The library's own page shows which one it uses, with an **Edit** link back to the card.
- **Tags for rules**: a library's rules can use the tags of the Radarr or Sonarr it's ticked on, in [poster plan rules](../overlays/other-artwork.md#posters-from-another-app). For this Simposter only reads tags.
- **Webhooks**: under an instance's **Webhooks**, **Add webhook** creates Simposter's webhook in Radarr or Sonarr for each ticked library that has none yet, and **Remove** takes one off again. Once an instance has webhooks, saving after you tick or untick a library adds or removes that library's webhook. See [Webhooks](webhooks.md).
- **Simposter's own tags** (optional): **Tag the titles Simposter manages** adds tags such as `simposter` to the titles whose posters Simposter manages, so you can filter on them in other tools. Your other tags are never changed. See [Let another app own the poster](../guide/poster-plans.md#let-another-app-own-the-poster).

Removing an instance unlinks it from its groups.
