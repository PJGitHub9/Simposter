# Environment, files and fonts

**None of these are required.** The settings below — Plex connection, API keys, library names — can be set (and changed later) through the setup wizard or the Settings UI instead, with no env vars or config file editing at all. Setting them as env vars is purely a convenience for pre-filling values (e.g. scripted/repeatable Docker deployments) so you don't have to re-enter them through the UI.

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
| `OMDB_API_KEY` | OMDb API key (awards on overlays). A key saved in Settings wins | `qrst7890` |
| `JELLYFIN_URL` | Adds a Jellyfin server to Settings → Connections (with `JELLYFIN_API_KEY`) | `http://jellyfin:8096` |
| `JELLYFIN_API_KEY` | API key for that Jellyfin server | `0123abcd` |
| `WEBHOOK_SECRET` | Webhook secret, used until one is saved in Settings → New titles (see [Webhooks](../automation/webhooks.md#shared-setup)) | `a-long-random-string` |
| `ALLOWED_ORIGINS` | Other web addresses allowed to call Simposter's API from a browser, comma-separated. Simposter refuses changes a browser sends from any other site (localhost is always allowed) | `https://dash.example.com` |
| `ALLOWED_HOSTS` | Your own domain names for Simposter, comma-separated (`*.example.com` allows every name under it). With the login off, Simposter only answers to IP addresses, names with no dot and home-network names such as `.local`, `.lan` and `.ts.net`; with the login on you can enter it in Settings → Login and security as the [Public address](security.md#public-address) instead | `simposter.example.com` |
| `SIMPOSTER_HOST_CHECK` | `off` stops Simposter checking the address it was called by (not recommended without the login) | `off` |
| `SIMPOSTER_AUTH` | `off` ignores the login for as long as it is set: the way back in if you're locked out | `off` |
| `FRAME_ANCESTORS` | Which pages may show Simposter in a frame. Unset: any page (dashboards like Homarr rely on this) | `'self' https://homarr.lan` |
| `DISABLE_UPDATE_CHECK` | Set to `1` to stop Simposter checking GitHub for a newer version of your branch | `1` |
| `CONFIG_DIR` | Config directory path (Docker default: `/config`) | `/config` |

- **Docker**: set these under `environment:` in `docker-compose.yml`.
- **Local dev**: put them in a `.env` file at the repo root (see [`.env.example`](https://github.com/PJGitHub9/Simposter/blob/main/.env.example)).

!!! info "Env vars only seed a fresh database"
    They're read on first startup of a **fresh, unconfigured** database. Once you've set something through the wizard or Settings, that saved value takes priority, so changing or removing an env var later won't override what you've configured in the UI.

| Variable | After first start |
|---|---|
| `PLEX_URL` / `PLEX_TOKEN` | Ignored once you remove Plex in Settings → Connections, so Plex doesn't come back on the next restart |
| `JELLYFIN_URL` / `JELLYFIN_API_KEY` | Add the server once; after that it's managed in Settings → Connections. A server you remove there isn't added back, and a different `JELLYFIN_URL` adds that server. |
| `TVDB_API_KEY` / `FANART_API_KEY` | Used until a key is saved in Settings → Artwork sources |
| Emby | Set up in the UI only |

## Container and troubleshooting

These aren't Settings values. They're read every time Simposter starts.

| Variable | What it does | Default |
|----------|--------------|---------|
| `PUID`, `PGID` | Docker: the user and group Simposter runs as, and that own `/config` (see [Install](../getting-started/install.md)) | `1000` |
| `UMASK` | Docker: permissions of new files | `0000` |
| `LOG_LEVEL` | How much is logged, for example `DEBUG` | `INFO` |
| `PLEX_VERIFY_TLS` | Set to `false` to accept a Plex certificate that can't be verified | `true` |
| `TVDB_PIN` | Subscriber PIN, only for TVDB keys that need one | none |

## Files and folders

Everything Simposter keeps lives in the `/config` folder (the `./config` bind mount in Docker). Back it up and you've backed up Simposter.

```
config/
├── settings/
│   ├── simposter.db     # SQLite: settings, designs, history, library cache
│   ├── auth.json        # Login settings, once you've used the login
│   └── auth.db          # Login sessions
├── logs/
│   └── simposter.log      # Application logs
├── output/                # Saved posters, unless your save template points elsewhere
│   └── {Library}/
│       └── {Title} ({Year}).jpg
├── originals/             # Not cache: clean posters and title cards that overlays are drawn on,
│                          # sent logos and backdrops (Put back), imported posters
├── posters/               # Finished posters, when you map a share here (see below)
├── assets/                # Overlay images (uploaded or imported from Kometa files)
├── fonts/                 # Your own fonts, and fonts added with Kometa imports
├── fonts_cache/           # Fonts Simposter downloaded
├── backups/               # Artwork backups (full copies are in backups/full-copies/)
├── addons/                # The title-behind-the-subject add-on, when installed
├── overlays/              # Effect layers (matte, fade, vignette), rebuilt when needed
└── cache/
    ├── posters/, backdrops/, logos/ …  # Small copies to show, downloaded again when missing
    └── poster_renders/    # Finished posters, kept to send again (without a share)
```

There are also small caches for badge and profile pictures (`url_badge_cache/`, `seerr_avatar_cache/`).

| Folder | If you delete it |
|---|---|
| `settings/` | Your settings, designs, history and login are gone |
| `output/`, `assets/`, `fonts/`, `backups/` | Your files are gone |
| `overlays/`, `fonts_cache/`, the badge and picture caches | Rebuilt or downloaded again |
| `originals/` | Can't be made again: overlays can no longer be taken off or redrawn on a clean image, and imported posters are gone |
| `posters/` (your share) | Simposter can't send those posters again; the ones on your servers stay |
| `cache/` | Rebuilt, except History pictures, pinned Poster API posters and, without a share, the finished posters. **System → Storage** shows which parts are safe, and [cleans up](settings.md#cleanup) for you |

Old `presets.json` and `ui_settings.json` files move into the database on first run. The database is copied to `simposter_<version>.db.bak`, next to it, before an upgrade changes it; the newest 5 are kept. See [Backups and restore](../guide/history.md).

### Finished posters on another share {#posters-folder}

Simposter keeps every poster it sends, about 1 to 2 MB each, so it can send it again without making it again. They are in `config/cache/poster_renders*` unless you map a share to `/config/posters`:

```yaml
    volumes:
      - ./config:/config
      - /mnt/user/media/simposter-posters:/config/posters
```

On Unraid, add a **Path** with container path `/config/posters`. Restart the container, and the posters you have move over by themselves. **Settings → Files and Kometa** shows the folder and if Simposter can write there (it needs write access for `PUID`/`PGID`).

- While the share can't be reached, sending goes on. New posters stay in `config/cache` and move once it works. Only sending a saved poster again has to wait: Simposter then leaves the poster on your server as it is, and says so in Logs.
- If you take the mapping away, Simposter no longer sees the posters there. Move `poster_renders` and `poster_renders_by_tmdb` back into `config/cache` to keep them.
- Without a share, don't put posters in `config/posters` yourself: a share mapped there later would hide them.
- A folder mapped to `/posters` (2.3.0-beta.15) keeps working. To change it, map the same folder to `/config/posters` instead; nothing has to move.
- To use another path inside the container, set `POSTERS_DIR`.
- This is not the same as **Also save a copy when sending**, which writes posters with readable names, for Kometa.

Never delete `config/originals`. What is safe to delete is in the table [above](#files-and-folders).

### How much space the cache really takes {#cache-size}

Since 2.2.0-beta.27, identical images are kept once: the same title card on two servers (`originals/title_cards/`) and the two resend copies of a poster (`poster_renders/` and `poster_renders_by_tmdb/`) are **hard links** to one file. That needs a disk that can make hard links. Most can: ext4, XFS, btrfs and ZFS on Linux, Synology and other NAS volumes, and NFS. Some can't, for example a Windows folder or an SMB share mounted into Docker.

- **Simposter checks this itself** for each folder when it starts. Where hard links don't work, the log says `Hard links don't work in …`, and the copies are kept as separate files, as before. Nothing breaks or is lost; it only takes more space. Simposter checks again on the next start, so turning hard links on later still saves the space.
- **Check the real size** with `du -sh /path/to/config/cache` on the host, which counts a shared file once. File managers and some NAS screens add up every name, so they can show the old size.
- **Unraid:** turn on **Support Hard Links** in Settings → Global Share Settings, and run `du` on the pool path (for example `/mnt/cache/appdata/...`) rather than `/mnt/user/...`.
- Search the Logs page for `[CACHE]` to see what was saved on the first start.

## Fonts

- **Starter fonts**: importing the Simposter defaults (in the setup wizard, or Designs → **Import Simposter defaults**) also downloads a set of free fonts: Arimo, Roboto, Inter, Montserrat, Lato, Comfortaa and Bebas Neue. Fonts used by any designs you import are downloaded too.
- **More free fonts**: Simposter can also download any font from its own font collection (24 open-licensed families such as Poppins, Oswald and Playfair Display) the first time a design or overlay asks for it, so shared designs render the same on another install.
- **Arial and Helvetica** aren't free to ship, and the Docker image doesn't have them. When a design asks for one and it isn't installed, Simposter uses Arimo, a free font with the same shape and spacing as Arial.
- **Your own fonts**: put `.ttf`/`.otf` files in `config/fonts` and use the file name (without extension) as the font name. They take priority over everything else, so you can use a font you own, like Helvetica.
