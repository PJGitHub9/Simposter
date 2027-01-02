# Simposter

**Design-based poster generation for Plex, Jellyfin, Emby and Silo.** Make clean, consistent posters, title cards and artwork from TMDb, TVDB, Fanart.tv and MediUX, add overlay badges, and let it all run on its own as new titles arrive.

<div class="hero" markdown>
![Simposter's Home page](images/home.png)
</div>

## Start here

<div class="grid cards" markdown>

-   :material-download: **[Install](getting-started/install.md)**

    Docker Compose, Unraid or local development. Up and running in a few minutes.

-   :material-auto-fix: **[Setup wizard](getting-started/setup-wizard.md)**

    Four steps: servers, libraries, where posters come from, and a try-out on a few titles.

-   :material-palette: **[Your first poster](getting-started/setup-wizard.md#your-first-poster)**

    Pick a title, pick a design, send it to your server.

-   :material-update: **[New in v2.3: where things moved](getting-started/install.md#where-things-moved)**

    Coming from an older version? Where each page went. From v1.8, see [Upgrading to v2](getting-started/install.md#upgrading-to-v2).

</div>

## See how it fits together

<div class="grid cards" markdown>

-   :material-sitemap: **[The big picture](getting-started/big-picture.md)**

    Simposter on one page, as diagrams you can click: servers, libraries, rules, designs and what happens when a new movie arrives.

-   :material-compass: **[What should I use?](getting-started/big-picture.md#what-should-i-use)**

    Answer a question or two and get the setting to use: poster plans, how titles get posters, which artwork is which, where overlays go.

-   :material-view-gallery: **[Ready-made overlay gallery](overlays/index.md#starter-overlay-gallery)**

    Every ready-made overlay with its picture, straight from simposter-assets.

-   :material-stethoscope: **[Poster doctor](reference/troubleshooting.md#poster-doctor)**

    A poster didn't arrive, or came out wrong? Find the cause step by step.

</div>

## What it does

<div class="grid cards" markdown>

-   :material-image-edit: **[Poster designer](guide/poster-editor.md)**

    Live preview for movies, shows and every season, with drag-to-place logo and text boxes.

-   :material-tune-variant: **[Designs](guide/presets.md)**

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

-   :material-backup-restore: **[Backups](guide/history.md#backups-and-restore)**

    A full copy of your servers' artwork before Simposter changes anything, and restore by title, library or everything.

</div>

## Find your way around

- **Using Simposter** is a tour of every page, in the order you'll likely meet them.
- **Overlays** covers building badges, rules, ratings and lists, and keeping posters current.
- **How it works** draws, as flowcharts you can click, what Simposter does when a webhook, a scan, Batch Edit or a retry runs: poster plans, MediUX, fallbacks, Waiting for art and upgrades.
- **Servers and automation** covers connecting servers, Radarr, Sonarr, Tautulli webhooks and the Poster API.
- **Reference** has every Settings page, environment variables, fonts, files on disk, troubleshooting and the full changelog.

Use the search box at the top to jump straight to a setting or a button by its name.

!!! tip "Something not working?"
    Start with **[Troubleshooting](reference/troubleshooting.md)** and the app's **Logs** page. Bugs and feature requests go to [GitHub issues](https://github.com/PJGitHub9/Simposter/issues).

## Why Simposter?

Simposter makes posters, title cards and other artwork for your media server from designs you make once, with a live designer for the titles you want to tune by hand and automation for everything else. It works with Plex, Jellyfin, Emby and Silo, in any mix.

### How it compares

A few related projects solve overlapping problems. There's no affiliation with any of them; this is just to help you pick what fits.

| Project | Best for | What it does | Next to Simposter |
|---|---|---|---|
| **[Kometa](https://kometa.wiki/)** | Your whole Plex metadata and collection setup | Manages metadata and collections, with posters from its own defaults repo | Pairs well. Simposter only makes artwork, and its Kometa-type collection posters follow Kometa's own poster conventions |
| **[Posterizarr](https://github.com/fscorrupt/Posterizarr)** | Whole libraries on autopilot | Automation-first, with a web UI for single titles too: Manual mode makes or replaces one item's artwork (search, upload or URL, with a logo browser), the Asset Replacer picks a new image from its providers, and Dynamic Overlays (Kometa-style YAML, live preview studio) are drawn without touching the clean files. Plex, Jellyfin and Emby (Silo experimental); Tautulli, Sonarr and Radarr triggers | Simposter centres on a visual editor: designs, then fine-tune any title's poster by hand, with automation alongside |
| **[PosterTools](https://postertools.org/square-lab/)** | People who don't self-host | Hosted poster and title card maker | No server to run |
| **[TitleCardMaker](https://github.com/CollinHeist/TitleCardMaker)** | TV episode title cards | Title cards only | A different kind of artwork than posters |
| **[UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa)** | "Coming soon" overlays | Narrower, complementary | Its Kometa overlay files can be imported into Simposter and kept in sync |

**Poster styles that inspired Simposter:** [darkmatte](https://www.reddit.com/r/PlexPosters/) and [ikonok](https://www.reddit.com/r/PlexPosters/) — both from r/PlexPosters.

### Credits

Built with [FastAPI](https://fastapi.tiangolo.com/), [Vue 3](https://vuejs.org/), [Pillow](https://python-pillow.org/), [TMDb API](https://www.themoviedb.org/documentation/api), [TVDB API](https://thetvdb.com/api-information), and [Fanart.tv API](https://fanart.tv/get-an-api-key/).

Developed with the assistance of [Claude](https://claude.ai/). All features are designed, directed, and tested by a human. (Still learning! :D)

### License

Simposter is released under the [MIT License](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/LICENSE).
