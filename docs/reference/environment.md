# Environment variables

**None of these are required.** Everything below — Plex connection, API keys, library names — can be set (and changed later) through the setup wizard or the Settings UI instead, with no env vars or config file editing at all. Setting them as env vars is purely a convenience for pre-filling values (e.g. scripted/repeatable Docker deployments) so you don't have to re-enter them through the UI.

| Variable | What it pre-fills | Example |
|----------|--------------------|---------|
| `PLEX_URL` | Plex server URL | `http://plex:32400` |
| `PLEX_TOKEN` | Plex auth token | `xxxyyyzzz` |
| `PLEX_MOVIE_LIBRARY_NAME` | Movie library name | `Movies` |
| `PLEX_MOVIE_LIBRARY_NAMES` | Several movie library names, comma-separated | `Movies,4K Movies` |
| `TMDB_API_KEY` | TMDb API key | `abcd1234` |
| `TVDB_API_KEY` | TVDB API key | `efgh5678` |
| `FANART_API_KEY` | Fanart.tv API key | `ijkl9012` |
| `MDBLIST_API_KEY` | MDBList API key (ratings and lists for overlays) | `mnop3456` |
| `JELLYFIN_URL` | Adds a Jellyfin server to Settings → Media Servers (with `JELLYFIN_API_KEY`) | `http://jellyfin:8096` |
| `JELLYFIN_API_KEY` | API key for that Jellyfin server | `0123abcd` |
| `WEBHOOK_SECRET` | Webhook secret, used until one is saved in Settings → Automation (see [Webhooks](../automation/webhooks.md#shared-setup)) | `a-long-random-string` |
| `ALLOWED_ORIGINS` | Other web addresses allowed to call Simposter's API from a browser, comma-separated. Simposter refuses changes a browser sends from any other site (localhost is always allowed) | `https://dash.example.com` |
| `DISABLE_UPDATE_CHECK` | Set to `1` to stop Simposter checking GitHub for a newer version of your branch | `1` |
| `CONFIG_DIR` | Config directory path (Docker default: `/config`) | `/config` |

For Docker, set these under `environment:` in `docker-compose.yml`. For local dev, put them in a `.env` file at the repo root (see [`.env.example`](https://github.com/PJGitHub9/Simposter/blob/main/.env.example)). Env vars only seed a **fresh, unconfigured** database on first startup — once you've set something through the wizard or Settings, that saved value takes priority from then on, so changing/removing an env var later won't silently override what you've already configured in the UI. If you remove Plex in Settings → Media Servers, `PLEX_URL`/`PLEX_TOKEN` are ignored from then on, so Plex doesn't come back on the next restart. `JELLYFIN_URL`/`JELLYFIN_API_KEY` add the server once; after that it's managed in Settings → Media Servers (a server you remove there isn't added back, and a different `JELLYFIN_URL` adds that server). Emby servers are set up in the UI only. `TVDB_API_KEY`/`FANART_API_KEY` are used until a key is saved in Settings → Sources.
