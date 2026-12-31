# <img src=".github/icon-512.png" alt="Simposter logo" width="50" height="50"> Simposter

> **Preset-based poster generation for Plex, Jellyfin, Emby and Silo.** Make clean, consistent posters, title cards and artwork from TMDb, TVDB, Fanart.tv and MediUX, add overlay badges, and let it all run on its own as new titles arrive.

**📖 Docs: [pjgithub9.github.io/Simposter](https://pjgithub9.github.io/Simposter/)**

![Simposter](docs/images/movies.png)

## What it does

- **Live poster editor** for movies, shows, every season and collections, with presets you save once and use everywhere
- **Title cards, thumb art, logos and backdrops**, not just posters
- **Overlays**: resolution, audio, rating and "leaving soon" badges with rules, plus Kometa overlay import
- **Automatic posters** for new titles from Radarr and Sonarr webhooks, scheduled scans and poster plan rules
- **MediUX** sets you can import and follow, or pick automatically from your favourite creators
- **Plex, Jellyfin, Emby and Silo** in any mix, linked as library groups, with Media Mirror to keep them in step
- **A setup wizard**, a full artwork backup before anything changes, and a Poster API for other apps

The [docs](https://pjgithub9.github.io/Simposter/) cover every feature, with screenshots.

## Quick start

```yaml
# docker-compose.yml
services:
  simposter:
    image: ghcr.io/pjgithub9/simposter:latest   # or :webui-overhaul-dev for development builds
    container_name: simposter
    ports:
      - "8003:8003"
    environment:
      - CONFIG_DIR=/config
    volumes:
      - ./config:/config
    restart: unless-stopped
```

```bash
docker compose up -d
```

Open `http://localhost:8003` and the setup wizard takes it from there. Unraid, building from source and local development are in [Install](https://pjgithub9.github.io/Simposter/getting-started/install.html).

## Links

- [Docs](https://pjgithub9.github.io/Simposter/) · [Setup wizard](https://pjgithub9.github.io/Simposter/getting-started/setup-wizard.html) · [Troubleshooting](https://pjgithub9.github.io/Simposter/reference/troubleshooting.html) · [Why Simposter?](https://pjgithub9.github.io/Simposter/getting-started/why-simposter.html)
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
- The docs' source is in [`docs/`](docs/index.md).

## Credits

This product uses the TMDB API but is not endorsed or certified by TMDB. Artwork and title details come from [TMDB](https://www.themoviedb.org/), [Fanart.tv](https://fanart.tv/), [TVDB](https://thetvdb.com/) and [MediUX](https://mediux.pro/).

Studio, network and streaming logos are from the "Studio Icons - Coloured - Modded" pack by [lynxstrike](https://github.com/lynxstrike/lynxstrike.repo), based on Kodi's studio icons and licensed [CC BY-SA 3.0 US](https://creativecommons.org/licenses/by-sa/3.0/us/); they're kept in [simposter-assets](https://github.com/PJGitHub9/simposter-assets/tree/main/logos). The logos are their owners' trademarks.

## License

MIT License. See [LICENSE](LICENSE).

Developed with the assistance of [Claude](https://claude.ai/). All features are designed, directed, and tested by a human. (Still learning! :D)
