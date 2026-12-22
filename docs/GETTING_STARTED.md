# Getting Started

This walks through installing Simposter, the first-launch setup wizard, generating your first poster, and a reference for every Settings tab. For a tour of every page, see the [User Guide](USER_GUIDE.md). For connecting Plex, Jellyfin, Emby and/or Silo and linking their libraries, see [MEDIA_SERVERS.md](MEDIA_SERVERS.md). For webhook setup (Radarr/Sonarr/Tautulli), see [WEBHOOKS.md](WEBHOOKS.md). For templates, logos and Collections, see [COLLECTIONS_AND_POSTERS.md](COLLECTIONS_AND_POSTERS.md). For overlays (badges, rules, Kometa import, MDBList), see [OVERLAYS.md](OVERLAYS.md).

---

## Install

### Docker Compose (recommended)

Two ways to get the image — pull the pre-built one from GHCR (fastest, no local build), or build it yourself from source. Both use the same `./config` bind mount, so your database, presets, and saved posters live outside the container either way.

**Option A — pull the pre-built image (no clone/build needed):**

```yaml
# docker-compose.yml
services:
  simposter:
    image: ghcr.io/pjgithub9/simposter:latest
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

Images are built and pushed to [ghcr.io/pjgithub9/simposter](https://github.com/PJGithub9/Simposter/pkgs/container/simposter) automatically, tagged by branch name. `latest` tracks `main`, the stable release. For development builds with the newest features, use `ghcr.io/pjgithub9/simposter:webui-overhaul-dev` instead. The version badge in the top bar shows a dot when a newer version of your branch is out, and a "Move to" link if your branch has been merged into another one.

**Updating (Option A):**
```bash
docker compose pull
docker compose up -d
```

**Option B — build from source (what the repo's own `docker-compose.yml` does by default):**

```bash
git clone https://github.com/PJGitHub9/Simposter.git
cd Simposter
docker compose up -d --build
```

This builds from the included `Dockerfile` instead of pulling an image — useful if you want to run a fork, a local branch, or verify exactly what's running by building it yourself. The shipped `docker-compose.yml` uses `build: .`; swap it for `image: ghcr.io/pjgithub9/simposter:<tag>` (Option A above) if you'd rather not build locally at all.

Open `http://localhost:8003` — the setup wizard takes it from there (see below).

**Updating (Option B):**
```bash
git pull
docker compose up -d --build
```
`./config` is a bind-mounted folder, not part of the image — pulling or rebuilding never touches your settings, database, or saved posters, in either option.

**File permissions:** if `./config` is owned by a specific user/group on your host (common on Unraid/NAS setups) and the container's default user can't write to it, set `PUID`/`PGID` (and optionally `UMASK`) under `environment:` in `docker-compose.yml` — the container's entrypoint creates a matching user and takes ownership of `/config` before starting, the same convention LinuxServer.io images use:
```yaml
environment:
  - PUID=1000
  - PGID=1000
  - UMASK=0002
```

### Unraid

There's no Community Applications template yet. Add it by hand: **Docker → Add Container**, then:

| Field | Value |
|-------|-------|
| Name | `simposter` |
| Repository | `ghcr.io/pjgithub9/simposter:latest` |
| Network type | `bridge` (or the custom network your Plex/Jellyfin/Radarr containers use) |
| Port | container `8003` → host `8003` |
| Path | container `/config` → host `/mnt/user/appdata/simposter` |
| Variable `PUID` | `99` |
| Variable `PGID` | `100` |
| Variable `TZ` | your timezone, e.g. `America/Toronto` (Unraid usually fills this in) |

Apply, then open `http://<unraid-ip>:8003`. To update, use **Check for Updates** on the Docker tab (or `docker pull` the image). If Radarr/Sonarr run on the same Docker network, they can reach Simposter at `http://simposter:8003`; otherwise use the Unraid IP.

### Alternative: build script + `docker run`

If you'd rather manage the container yourself instead of using Compose:

```bash
# Windows
build-docker.bat

# Linux/Mac
./build-docker.sh

# Then run it
docker run -d \
  --name simposter \
  -p 8003:8003 \
  -v /path/to/config:/config \
  simposter:latest
```

Both scripts accept an optional tag argument (e.g. `build-docker.bat dev`) if you want to label the image something other than `latest`/`local`.

### Local development (no Docker)

Requires Python 3.x and Node.js `^20.19.0` or `>=22.12.0` (see `frontend/package.json`).

The simplest path — one command, one terminal, both servers with hot-reload:

```bash
cd frontend
npm install
npm run dev:full
```

This runs the backend (`uvicorn` on port 8003) and frontend (Vite dev server) concurrently. The backend half reads a `.env` file from the repo root (`../.env` relative to `frontend/`) — copy [`.env.example`](../.env.example) to `.env` first if you want to pre-fill Plex/API keys; if you skip that, `npm run dev:full` still works, you'll just configure everything through the onboarding wizard/Settings UI instead once the app is running.

Prefer two separate terminals (e.g. to see backend/frontend logs independently)?
```bash
# Terminal 1 — backend (from the repo root)
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8003

# Terminal 2 — frontend
cd frontend
npm install
npm run dev
```

---

## First Launch: Setup Wizard

The first time you open Simposter, a setup wizard walks you through everything. It takes about five minutes. Have these ready:

- your media server's address and credentials: a **Plex token** (or use **Sign in with Plex** in the wizard; [how to find a token by hand](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/)) and/or a **Jellyfin/Emby API key** (Dashboard → API Keys)
- a **TMDb API key** (free, [themoviedb.org](https://www.themoviedb.org/settings/api)); and optionally a **TVDB key** (extra show artwork) and a **Fanart.tv key**
- optionally, your Radarr/Sonarr address and API key

Every step can be changed later in **Settings**, and Settings → Advanced → **Run setup wizard** opens it again. **Skip setup** on the first page imports the starter presets and closes it without changing anything else.

### 1. Welcome and servers

<img src="images/wizard-servers.png" alt="Which media servers" width="420">

Pick the servers you use: Plex, Jellyfin, Emby and/or Silo, in any combination.

Or pick **No media server — use Simposter as a poster provider**. The wizard then only asks for your API keys and default look, sets up the [Poster API](POSTER_API.md), and ends on the Poster API page. Connecting a server is still recommended: without one there are no file-based badges (4K, HDR, audio), no ratings from the server and nothing that keeps posters up to date ([why](POSTER_API.md#why-connect-a-media-server)).

### 2. Connect

<img src="images/wizard-connect.png" alt="Connect your servers" width="420">

Enter each server's URL and its token or API key, then **Test connection**. For Silo, tick **Send thumb art as the backdrop** if you want thumb art shown there (Silo shows the backdrop where Jellyfin and Emby show thumb art). Use the address Simposter can reach (in Docker, often the server's LAN IP, not `localhost`). At least one server has to connect.

### 3. Libraries

<img src="images/wizard-libraries.png" alt="Select libraries" width="420">

Untick libraries you don't want Simposter to manage (home videos, YouTube, etc.).

### 4. Library groups

<img src="images/wizard-groups.png" alt="Library groups" width="420">

Libraries with the same name on different servers are put in one **library group**: Simposter treats Plex "Movies" and Jellyfin "Movies" as one library, shows each title once, and can send a poster to both. Rename a group, or use **Move to...** to put a library in another group (for example Plex "4k Movies" and Jellyfin "4k-Movies"). Only shown when you have libraries to group. More in [Media Servers](MEDIA_SERVERS.md#library-groups).

### 5. API keys

<img src="images/wizard-api-keys.png" alt="API keys" width="420">

**TMDb** is required. **TVDB** is optional: it adds TheTVDB's artwork as another source for shows, and TMDb covers shows without it. **Fanart.tv** is optional but is the only source of collection logos ([why](COLLECTIONS_AND_POSTERS.md#fanarttv-and-collections)). **Test** checks each key. Clicking Next imports the starter presets.

### 6. Your poster look

<img src="images/wizard-look.png" alt="Your poster look" width="420">

Pick the **default preset** new posters use (each is shown on a sample poster), and tick any **starter overlays** you want on them (resolution/audio badges, audience rating...). Under **Also for new titles** you can also tick **Title cards** for new episodes (TV), **Thumb art** (Jellyfin/Emby) and **Backdrops**; all are off unless you tick them. You can change all of these later.

### 7. Radarr & Sonarr (optional)

<img src="images/wizard-arr.png" alt="Radarr and Sonarr" width="420">

Add Radarr and/or Sonarr; each shows its address (host and port) so you can tell them apart. Under each one, tick the libraries it serves (movie libraries on a Radarr, TV libraries on a Sonarr). Each library uses one, so ticking a library that's on another one moves it, and a new library starts on the first one. Leave **Add a webhook for each library** ticked and Simposter creates its webhooks in Radarr/Sonarr when you press Next on the next step: one webhook per library (named after it, on import and upgrade), each drawing titles with its library's design preset. If an older Simposter webhook is already there, tick **Remove its older Simposter webhook** and it's removed once the new ones are in; a library with no design preset takes over the preset in that older webhook. The webhooks work as soon as they're added, so a movie or episode Radarr or Sonarr downloads before you press **Finish** may already get a poster. Tick **Tag the titles Simposter manages** to have Simposter add its own tags (like `simposter`) to the titles it manages; your other tags are never changed. Enter Simposter's address *as Radarr sees it*: in Docker that's usually the container name, e.g. `http://simposter:8003`. If Radarr/Sonarr can't reach that address, the Group settings step says so and which ones failed: go Back to fix the address, or press Next to carry on and add them later in Settings → Media Servers (the Finish page reminds you). Simposter also reads their tags for poster plan rules. More in [Webhooks](WEBHOOKS.md).

### 8. Group settings

<img src="images/wizard-group-rules.png" alt="Group settings" width="420">

Each library group is one line that sums up its plan. **Walk me through it** opens a short guide for that library, and **Edit** shows its **artwork plan**, the same boxes as Settings → Libraries: Poster, Backdrop, Thumb art and Title cards (TV), each with **Auto-send** and where it comes from (Simposter design with a preset, MediUX, TMDb for backdrops, or keep the server's). It starts on Simposter design with the preset from the look step, plus whatever you ticked under Also for new titles. If any group uses MediUX, a **MediUX creators** box lets you rank up to 5 creators; with none ranked, each title gets its most popular MediUX set. Each library uses one Radarr or Sonarr, ticked on the Radarr & Sonarr step before this one (the first one unless you tick another) and shown here with its address; it sends that library's webhook. Then, optionally, add **poster plan rules**: titles with a certain Plex label or Radarr/Sonarr tag get another plan, for example **Server poster + overlays** (keep another app's poster, add your overlays) or **Keep server poster**. Skip this if no other app manages your posters; the rules are explained in [Poster plans](USER_GUIDE.md#poster-plans). See [Posters from another app](OVERLAYS.md#posters-from-another-app).

### 9. Extras (optional)

<img src="images/wizard-extras.png" alt="Extras" width="420">

Connections for overlays: **Maintainerr** ("leaving soon" dates), **MDBList** (ratings from IMDb, Rotten Tomatoes and more, plus lists), and **WeTrakr**, **SIMKL** and **Floppy** lists. Skip any you don't use; they're all in Settings → Sources later.

### 10. Automation

<img src="images/wizard-automation.png" alt="Automation" width="420">

- **Using Kometa?** (Plex) removes Kometa's "Overlay" label when Simposter sends a poster, so Kometa doesn't replace it.
- **Apply a label after sending** (Plex) tags items Simposter made a poster for.
- **Send logos** to your servers along with posters.
- **Keep overlays up to date** turns on a daily [Overlay Refresh](OVERLAYS.md#overlay-refresh).
- **Timezone** and **how often to scan** for new content.

### 11. Performance

<img src="images/wizard-performance.png" alt="Performance" width="420">

What to do when an item already has a Simposter poster (**Send the saved copy**, the default, or **Make it again**), how many posters to render at once, and the file format for posters saved to disk.

### 12. Notifications

Optionally turn on notifications to be told when posters are made. The wizard uses Apprise URLs (Discord, Slack, Telegram, email and 70+ more); Settings → Notifications also has a plain Discord webhook option.

### 13. Your existing titles

Shown when you have library groups. Each group uses its own preset from the group settings step, so no default preset is needed here. For each group, choose what happens to the titles already there: **New titles only** (nothing already there is touched), **Make posters for everything** (a Batch Edit with your preset on every title, sent to every server in the group) or **Overlays on the current posters** (keeps each title's own poster and draws only your preset's overlays on it; needs a preset with overlays). It runs in the background after setup, once the library scan has finished. Scans make no posters while the wizard is open. With **New titles only**, the first scan of a library only records what is already there; posters are made for titles that arrive after it (from a later scan or a Radarr/Sonarr webhook).

Below the groups, **Back up the artwork your servers have now** (ticked on a new install) saves every library's posters, season posters, logos, backdrops, square art (Plex) and thumb art (Jellyfin, Emby) as they are on the server, before Simposter changes anything. **Include episode title cards** adds every episode's title card. The step shows a rough size (about 2 MB per movie or show, 0.6 MB per season poster and 0.3 MB per title card) and the free space where Simposter keeps its settings. The backup runs in the background after **Finish**, four titles at a time, and a group's existing-titles run waits until its libraries are backed up; nothing is changed without a copy. If the backup stops early or doesn't start, that run is skipped, and a title whose artwork couldn't be saved (the server didn't answer, for example) is left as it is. If Simposter restarts before it's done, the rest isn't picked up again: a message says so and the copy shows as **Stopped early**. A message says which libraries or how many titles that was; make a new backup in **Backup / Restore**, then use Batch Edit for them. The copy is called **Before Simposter** in **Backup / Restore**, where you can put back one title, one library or everything.

### 14. Finish

The last page shows what was set up, lists what else Simposter v2 can do (title cards in Batch Edit, Import from MediUX, thumb art, backdrops and rules in Settings → Libraries), and lists the presets now in Presets. The library scan started earlier, when you left the Libraries step; on a re-run the wizard doesn't scan.

<img src="images/wizard-finish.png" alt="Finished" width="420">

To do more titles later, use [Batch Edit](USER_GUIDE.md#batch-edit). If you skipped the wizard or deleted a starter preset, Presets → **Import** → **Import Simposter defaults** brings them back.

### Upgrading from v1 (main or webui-overhaul-dev)

An install set up before v2 skips the wizard and gets a short **Welcome to Simposter v2** tour once instead: add the new starter presets (ones you have are left alone), connect or check Radarr/Sonarr on the same step as the wizard (tick the libraries each one serves, tags, and **Add a webhook for each library**, which starts unticked when Radarr/Sonarr were already connected), and check each library's artwork plan. Nothing changes unless you change it there. **Don't show again** or **Remind me later** close it. The tour also points out two schedule changes: with a timezone set in Settings → General, scheduled jobs run on that time, and in a cron weekday field 0 now means Sunday. **Settings → Advanced → Run the v2 tour** opens it again.

---

## Your First Poster

![Poster editor](images/editor-movie.png)

1. Open a library in the sidebar and click a title.
2. Pick a preset at the top of the editor.
3. Change the background (**Image** tab), logo (**Logo** tab), text or overlays if you like. The preview on the right updates after each change.
4. Click **Send to Media Server** (pick the servers if the title is on more than one) and/or **Save to Disk**.

The [User Guide](USER_GUIDE.md) explains every part of the editor and the other pages, with step-by-step guides for batch runs, automatic posters and overlays.

---

## Settings Reference

| Tab | What's in it |
|-----|--------------|
| **General** | Theme, posters per page, timezone (for schedules and History times), hiding duplicate movies, default sort |
| **Sources** | TMDb/TVDB/Fanart.tv API keys, MediUX on/off, the Poster API switch, where overlay audience/critic ratings come from (your media server, TMDb or MDBList), the MDBList key, WeTrakr, SIMKL and Floppy lists, Maintainerr and Seerr (see [OVERLAYS.md](OVERLAYS.md#ratings)) |
| **Libraries** | **Library groups** (link the same library across Plex/Jellyfin/Emby — see [MEDIA_SERVERS.md](MEDIA_SERVERS.md)), each shown as a one-line summary; **Edit** opens a window with **Linked libraries**, **Artwork** (the Library default: poster plan, design preset and what is sent on its own), **Rules** (poster plan rules from Plex labels or Radarr/Sonarr tags, see [Poster plans](USER_GUIDE.md#poster-plans)), **Server changes** (what happens when art changes on the server, Plex labels to remove) and **Scan and remove**; **Kometa compatibility** (always removes the "Overlay" label for every Plex library), add/remove libraries (removing purges that library's cache/DB rows, keeping History) |
| **Media Servers** | Add, name, test and remove Plex, Jellyfin, Emby and Silo servers (removing one purges its cached data on save); Radarr and Sonarr (**Libraries**: tick the libraries each one serves; their tags for poster plan rules, **Webhooks**, and **Tag the titles Simposter manages**) |
| **Output** | Save-location path templates (with Kometa-compatible presets, including a `{folder}` variable that matches Radarr/Sonarr's real on-disk folder names) for movies, TV shows, and collections; batch subfolder option; image format/quality |
| **Automation** | **Webhooks** (auto-send to your media servers, season posters, the webhook secret and **Make a webhook URL**); **Items that already have a poster** (regenerate or resend, and **Reuse a recent poster for (days)**, which protects a hand-tuned poster when Radarr/Sonarr or a similar tool makes the server re-match an item under a new ID); the **Retry queue**; **When sending** (send logos with posters by default, and an optional Plex label added after a poster is sent) |
| **Performance** | Concurrent renders (up to 10 — see the tip below), overlay cache, **UI animations**, API rate limits, cache management |
| **Notifications** | Discord webhook and Apprise URLs, per-event toggles (batch / manual / webhook / auto-generate / Media Mirror / Overlay Refresh / app updates), which library groups to notify for |
| **Advanced** | API source priority order (used for every poster Simposter picks), **Settings backup** (export and restore), **Run setup wizard** and **Run the v2 tour** |
| **Cleanup** | Find and clear Simposter's own stale cache (reversible), compact Simposter's database, scheduled cleanup, and **Media Server Maintenance** for each of your servers |

| Output | Notifications |
|---|---|
| ![Settings → Output](images/settings-output.png) | ![Settings → Notifications](images/settings-notifications.png) |

> **Tip:** if batch renders feel slow, try raising **Concurrent Rendering** in Performance — it's not capped at a low number the way some tools are. Going from 2 to ~8-9 workers has been measured cutting total batch time by more than half on real libraries, at the cost of each individual item taking a bit longer (worth it for the total time saved). Overlay cache should also stay on; it's the single biggest speed lever for the poster template.

---

## Fonts

- **Starter fonts**: importing the Simposter defaults (in the setup wizard, or Presets → **Import Simposter defaults**) also downloads a set of free fonts: Arimo, Roboto, Inter, Montserrat, Lato, Comfortaa and Bebas Neue. Fonts used by any presets you import are downloaded too.
- **More free fonts**: Simposter can also download any font from its own font collection (24 open-licensed families such as Poppins, Oswald and Playfair Display) the first time a preset or overlay asks for it, so shared presets render the same on another install.
- **Arial and Helvetica** aren't free to ship, and the Docker image doesn't have them. When a preset asks for one and it isn't installed, Simposter uses Arimo, a free font with the same shape and spacing as Arial.
- **Your own fonts**: put `.ttf`/`.otf` files in `config/fonts` and use the file name (without extension) as the font name. They take priority over everything else, so you can use a font you own, like Helvetica.

---

## Environment Variables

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
| `WEBHOOK_SECRET` | Webhook secret, used until one is saved in Settings → Automation (see [Webhooks](WEBHOOKS.md#shared-setup)) | `a-long-random-string` |
| `ALLOWED_ORIGINS` | Other web addresses allowed to call Simposter's API from a browser, comma-separated. Simposter refuses changes a browser sends from any other site (localhost is always allowed) | `https://dash.example.com` |
| `DISABLE_UPDATE_CHECK` | Set to `1` to stop Simposter checking GitHub for a newer version of your branch | `1` |
| `CONFIG_DIR` | Config directory path (Docker default: `/config`) | `/config` |

For Docker, set these under `environment:` in `docker-compose.yml`. For local dev, put them in a `.env` file at the repo root (see [`.env.example`](../.env.example)). Env vars only seed a **fresh, unconfigured** database on first startup — once you've set something through the wizard or Settings, that saved value takes priority from then on, so changing/removing an env var later won't silently override what you've already configured in the UI. If you remove Plex in Settings → Media Servers, `PLEX_URL`/`PLEX_TOKEN` are ignored from then on, so Plex doesn't come back on the next restart. `JELLYFIN_URL`/`JELLYFIN_API_KEY` add the server once; after that it's managed in Settings → Media Servers (a server you remove there isn't added back, and a different `JELLYFIN_URL` adds that server). Emby servers are set up in the UI only. `TVDB_API_KEY`/`FANART_API_KEY` are used until a key is saved in Settings → Sources.

---

## File Layout

```
config/
├── settings/
│   └── simposter.db       # SQLite — settings, presets, history, cache
├── logs/
│   └── simposter.log      # Application logs
├── cache/
│   └── poster_renders/    # Cached rendered posters for resend mode
├── overlays/              # Pre-rendered effect layers (matte/fade/vignette), rebuilt automatically
├── assets/                # Overlay images (uploaded or imported from Kometa files)
├── fonts/                 # Your own fonts, and fonts added with Kometa imports
├── fonts_cache/           # Fonts Simposter downloaded (starter fonts, Kometa's fonts)
└── output/                # Saved poster files
    └── {Library}/
        └── {Title} ({Year}).jpg
```

Legacy `presets.json` and `ui_settings.json` migrate automatically to SQLite on first run. A database backup is created automatically on version upgrades.
