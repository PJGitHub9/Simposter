# <img src=".github/icon-512.png" alt="Simposter logo" width="50" height="50"> Simposter

> **Preset-based poster generation for Plex, Jellyfin, Emby and Silo** — Create clean, consistent custom posters with TMDb/TVDB/Fanart.tv artwork, overlay badges, and full batch automation.

![Simposter](docs/images/movies.png)


---

## Features

- **Live-preview poster editor** for movies, TV shows (per-season, independent artwork/logo/text), and **Collections** (two dedicated creators, including a Kometa-style one)
- **Plex, Jellyfin, Emby and Silo** — use any combination (Plex not required), link the same library across servers, and send artwork to several servers at once
- **Media Mirror** — keep posters, logos and backdrops in sync from one server to the others, on demand or on a schedule
- **Multi-source artwork** — TMDb, TVDB, Fanart.tv and MediUX poster sets, with one configurable priority order and fallback rules
- **Overlays** — resolution, codec, audio, edition, studio and streaming badges, images and text with per-layer rules (file name, ratings, lists, show status, days since added…)
- **Kometa overlay import** (beta) — bring in your Kometa overlay files (including UMTK/TSSK ones, kept in sync as they change), with MDBList ratings and lists
- **Overlay Refresh** — re-render posters whose overlay would now look different (new rating, 4K upgrade, list change), on a schedule
- **Changed outside Simposter** — notices when a poster, logo or backdrop it sent was changed on the server, and lets you put Simposter's back or keep the new one
- **Batch edit** — apply a preset across your whole library in one run, with live progress
- **Webhooks** — Radarr, Sonarr, and Tautulli, auto-generate on import (target a whole library group across servers)
- **Scheduled scans** and a **smart retry queue** for hands-off automation
- **Guided setup wizard** on first launch — media servers, API keys, libraries, automation, all in one flow
- **Cleanup tools** — clear Simposter's own stale cache, and run each media server's built-in maintenance
- **Poster API** — other apps (like Ether) can request a poster by TMDb id and get your pinned, library or freshly rendered poster. It also runs with no media server at all, though connecting one is recommended: file details for badges, server ratings, and posters kept up to date
- **6 themes**, Discord/Apprise notifications, full History audit log with hover previews

Full breakdown of all of this in the docs below.

---

## Screenshots

| | |
|---|---|
| ![Poster editor](docs/images/editor-movie.png) **Poster editor**: live preview, posters/logos from TMDb, Fanart.tv and TVDB, drag the logo and text boxes | ![TV editor](docs/images/editor-tv.png) **TV shows**: series and season posters, each with its own settings |
| ![Overlay editor](docs/images/overlay-editor.png) **Overlays**: badges, ratings and text with rules, previewed on your own titles | ![Batch Edit](docs/images/batch-edit.png) **Batch Edit**: one preset across a whole library, sent to every server |
| ![Library groups](docs/images/settings-libraries.png) **Library groups**: Plex, Jellyfin, Emby and Silo libraries linked as one | ![Setup wizard](docs/images/wizard-look.png) **Setup wizard**: servers, libraries, keys and your default look in a few minutes |

A full tour of every page is in **[Using Simposter](docs/guide/interface.md)**.

---

## Quick Start

```bash
git clone https://github.com/PJGitHub9/Simposter.git
cd Simposter
docker compose up -d --build
```

Open `http://localhost:8003` — a setup wizard walks you through your media servers, API keys and libraries from there ([step by step](docs/getting-started/setup-wizard.md)). No manual config file editing required.

**Updating:** `git pull && docker compose up -d --build` — your data lives in the bind-mounted `./config` folder, untouched by rebuilds.

Prefer not to build locally? Pre-built images are published to [ghcr.io/pjgithub9/simposter](https://github.com/PJGithub9/Simposter/pkgs/container/simposter) — see **[Install](docs/getting-started/install.md)** for the compose snippet, Unraid and local dev.

---

## Documentation

The full docs live in [`docs/`](docs/index.md) and are built into a searchable site with MkDocs Material.

| Section | What's in it |
|---------|--------------|
| **[Getting started](docs/getting-started/install.md)** | [Install](docs/getting-started/install.md) (Docker, Unraid, local dev), the [setup wizard](docs/getting-started/setup-wizard.md) step by step, [your first poster](docs/getting-started/first-poster.md), [upgrading to v2](docs/getting-started/upgrading.md) |
| **[Using Simposter](docs/guide/interface.md)** | Every page with screenshots: the [poster editor](docs/guide/poster-editor.md), [presets](docs/guide/presets.md), [Batch Edit](docs/guide/batch-edit.md), [title cards](docs/guide/title-cards.md), [collections](docs/guide/collections.md), [poster plans and automatic posters](docs/guide/poster-plans.md), [MediUX](docs/guide/mediux.md), [backups](docs/guide/backups.md) and more |
| **[Overlays](docs/overlays/index.md)** | Building overlays and their rules, ratings and lists, Kometa import, overlays on title cards and thumb art, Overlay Refresh |
| **[Servers and automation](docs/servers/index.md)** | Plex, Jellyfin, Emby and Silo, [library groups](docs/servers/library-groups.md), [Media Mirror](docs/servers/media-mirror.md), [Radarr and Sonarr](docs/automation/radarr-sonarr.md), [webhooks](docs/automation/webhooks.md), the [Poster API](docs/poster-api.md) |
| **[Reference](docs/reference/settings.md)** | Every Settings tab, [environment variables](docs/reference/environment.md), [fonts](docs/reference/fonts.md), [files on disk](docs/reference/files.md), [troubleshooting](docs/reference/troubleshooting.md) |
| **[Developers](docs/developers/architecture.md)** | [Architecture](docs/developers/architecture.md), [how a poster is made](docs/developers/workflow.md), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) |
| **[CHANGELOG.md](CHANGELOG.md)** | Full version history |

---

## Why Simposter?

A few related projects solve overlapping problems — no affiliation with any of them, just worth knowing which fits:

- **[Kometa](https://kometa.wiki/)** manages your whole Plex metadata/collection setup, including posters pulled from its own defaults repo. Simposter is poster-generation-only, with a live in-app editor and per-item control — the two pair well together (Simposter's Kometa-type collection posters are directly modeled on Kometa's own poster conventions).
- **[Posterizarr](https://github.com/fscorrupt/Posterizarr)** is best for mass library operations — a similar automation-first poster tool, but it misses out on manual per-item customization. Simposter leans more toward interactive editing (live preview, manual per-item tuning) alongside its automation, rather than automation-only.
- **[PosterTools](https://postertools.org/square-lab/)** is best for non-selfhosters — a hosted poster/title-card creation tool, no server to run yourself.
- **[TitleCardMaker](https://github.com/CollinHeist/TitleCardMaker)** focuses specifically on TV episode title cards, a different artifact than posters.
- **[UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa)** generates "coming soon" overlays, a narrower and complementary use case. Its Kometa overlay files can be imported into Simposter and kept in sync.

**Poster styles that inspired Simposter:** [darkmatte](https://www.reddit.com/r/PlexPosters/) and [ikonok](https://www.reddit.com/r/PlexPosters/) — both from r/PlexPosters.

---

## License

MIT License — See [LICENSE](LICENSE) for details.

---

## Credits

Built with [FastAPI](https://fastapi.tiangolo.com/), [Vue 3](https://vuejs.org/), [Pillow](https://python-pillow.org/), [TMDb API](https://www.themoviedb.org/documentation/api), [TVDB API](https://thetvdb.com/api-information), and [Fanart.tv API](https://fanart.tv/get-an-api-key/).

Developed with the assistance of [Claude](https://claude.ai/). All features are designed, directed, and tested by a human. (Still learning! :D)
