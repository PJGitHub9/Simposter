# Upgrading to v2

Simposter v2 brings the setup wizard, per-library webhooks, an artwork plan for every library, title cards, MediUX following and full artwork backups. If you're coming from v1.8 (the `main` branch or an older `webui-overhaul-dev`), your settings, presets and posters carry over.

## Which image has v2

| Image tag | What it runs |
|-----------|--------------|
| `ghcr.io/pjgithub9/simposter:webui-overhaul-dev` | Simposter v2, the development branch with the newest features |
| `ghcr.io/pjgithub9/simposter:latest` | `main`, the stable v1.8 release |

To move to v2, change the image tag in your `docker-compose.yml` (or the Unraid template) to `webui-overhaul-dev`, then pull and restart:

```bash
docker compose pull
docker compose up -d
```

The version badge in the top bar shows a dot when a newer version of your branch is out, and a **Move to** link if your branch has been merged into another one.

## What happens on the first start

- Your database is upgraded in place. Before that, a copy of the old one is saved beside it in `config/settings/` as `simposter_<old version>.db.bak`. This happens on every version upgrade.
- Settings, presets, overlays, History and saved posters are all kept.

## The v2 tour

An install set up before v2 skips the wizard and gets a short **Welcome to Simposter v2** tour once instead:

![Welcome to Simposter v2](../images/v2-tour.png)

1. **Starter presets**: add the new starter presets. Ones you already have are left alone.
2. **Radarr and Sonarr**: connect or check them on the same step as the wizard. Tick the libraries each one serves, pick tags, and decide on **Add a webhook for each library** (it starts unticked when Radarr or Sonarr were already connected). See [Webhooks](../automation/webhooks.md#one-webhook-for-each-library-v19140).
3. **Artwork plans**: check each library's [artwork plan](../guide/poster-plans.md#get-posters-automatically-for-new-movies-and-episodes).

Nothing changes unless you change it there. **Don't show again** or **Remind me later** close it, and **Settings → Advanced → Run the v2 tour** opens it again.

## Things that work differently

- **Schedules**: with a timezone set in **Settings → General**, scheduled jobs run on that time. In a cron weekday field, 0 now means Sunday.
- **Webhooks are per library**: Simposter adds one Radarr or Sonarr webhook for each library, drawing titles with that library's design preset. An older webhook with a preset in its address keeps working. When you remove it in favour of per-library webhooks, a library with no design preset takes over the older webhook's preset. The v2 tour, the wizard and **Settings → Libraries** warn about a library with no design preset. See [Older webhooks](../automation/webhooks.md#one-webhook-for-each-library-v19140).
- **Items that already have a poster**: new installs default to **Resend** (send the saved copy). An install that never changed this setting keeps **Regenerate**. See [Webhooks](../automation/webhooks.md#shared-setup).
- **Poster plan names**: Full is now **Simposter design**, Overlay only is **Server poster + overlays**, Leave alone is **Keep server poster**, and MediUX first is **MediUX (auto pick)**. See [Poster plans](../guide/poster-plans.md).
- **Presets page**: it was called Template Manager. Old links to it still work.

## Want to start fresh instead?

**Settings → Advanced → Run setup wizard** opens the full [setup wizard](setup-wizard.md) on an existing install. It doesn't scan your libraries again on a re-run.
