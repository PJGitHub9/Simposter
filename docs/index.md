# Simposter

**Preset-based poster generation for Plex, Jellyfin, Emby and Silo.** Make clean, consistent posters, title cards and artwork from TMDb, TVDB, Fanart.tv and MediUX, add overlay badges, and let it all run on its own as new titles arrive.

<div class="hero" markdown>
![Simposter's library grid](images/movies.png)
</div>

## Start here

<div class="grid cards" markdown>

-   :material-download: **[Install](getting-started/install.md)**

    Docker Compose, Unraid or local development. Up and running in a few minutes.

-   :material-auto-fix: **[Setup wizard](getting-started/setup-wizard.md)**

    Servers, libraries, API keys, Radarr and Sonarr, and your default look, step by step.

-   :material-palette: **[Your first poster](getting-started/first-poster.md)**

    Pick a title, pick a preset, send it to your server.

-   :material-update: **[Upgrading to v2](getting-started/upgrading.md)**

    Coming from v1.8? What the v2 tour asks and what carries over.

</div>

## See how it fits together

<div class="grid cards" markdown>

-   :material-sitemap: **[The big picture](getting-started/big-picture.md)**

    Simposter on one page, as diagrams you can click: servers, libraries, rules, presets and what happens when a new movie arrives.

-   :material-compass: **[What should I use?](getting-started/choose.md)**

    Answer a question or two and get the setting to use: poster plans, how titles get posters, which artwork is which, where overlays go.

-   :material-view-gallery: **[Starter overlay gallery](overlays/gallery.md)**

    Every ready-made overlay with its picture, straight from simposter-assets.

-   :material-stethoscope: **[Poster doctor](reference/troubleshooting.md#poster-doctor)**

    A poster didn't arrive, or came out wrong? Find the cause step by step.

</div>

## What it does

<div class="grid cards" markdown>

-   :material-image-edit: **[Poster editor](guide/poster-editor.md)**

    Live preview for movies, shows and every season, with drag-to-place logo and text boxes.

-   :material-tune-variant: **[Presets and templates](guide/presets.md)**

    Save a look once and use it everywhere: posters, thumb art, title cards and collections.

-   :material-television-play: **[Title cards](guide/title-cards.md)**

    Episode images made with your own design, or followed from a MediUX set, with a second text box for the episode code.

-   :material-layers: **[Overlays](overlays/index.md)**

    Resolution, audio, rating and "leaving soon" badges with rules, plus Kometa overlay import.

-   :material-robot: **[Automatic posters](guide/poster-plans.md)**

    One webhook per library from Radarr and Sonarr, poster plan rules from labels and tags, scheduled scans.

-   :material-star-circle: **[MediUX](guide/mediux.md)**

    Import a creator's set and follow it, or let Simposter pick from your ranked creators.

-   :material-server-network: **[Media servers](servers/index.md)**

    Plex, Jellyfin, Emby and Silo in any mix, linked as library groups, with Media Mirror to keep them in step.

-   :material-backup-restore: **[Backups](guide/backups.md)**

    A full copy of your servers' artwork before Simposter changes anything, and restore by title, library or everything.

</div>

## Find your way around

- **Using Simposter** is a tour of every page, in the order you'll likely meet them.
- **Overlays** covers building badges, rules, ratings and lists, and keeping posters current.
- **How it works** draws, as flowcharts you can click, what Simposter does when a webhook, a scan, Batch Edit or a retry runs: poster plans, MediUX, fallbacks, the retry queue and upgrades.
- **Servers and automation** covers connecting servers, Radarr, Sonarr, Tautulli webhooks and the Poster API.
- **Reference** has every Settings tab, environment variables, fonts, files on disk, troubleshooting and the full changelog.

Use the search box at the top to jump straight to a setting or a button by its name.

!!! tip "Something not working?"
    Start with **[Troubleshooting](reference/troubleshooting.md)** and the app's **Logs** page. Bugs and feature requests go to [GitHub issues](https://github.com/PJGitHub9/Simposter/issues).
