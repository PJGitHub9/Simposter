# Install and upgrade

Simposter runs as one Docker container with a single `/config` folder for its database, designs and saved posters. Pick the way that suits your setup, then open it in a browser and the [setup wizard](setup-wizard.md) takes over.

## Docker Compose (recommended)

Two ways to get the image — pull the pre-built one from GHCR (fastest, no local build), or build it yourself from source. Both use the same `./config` bind mount, so your database, designs, and saved posters live outside the container either way.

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

Open `http://localhost:8003`: the [setup wizard](setup-wizard.md) takes it from there.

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

## Unraid

There's no Community Applications template yet. Add it by hand: **Docker → Add Container**, then:

| Field | Value |
|-------|-------|
| Name | `simposter` |
| Repository | `ghcr.io/pjgithub9/simposter:latest` |
| Network type | `bridge` (or the custom network your Plex/Jellyfin/Radarr containers use) |
| Port | container `8003` → host `8003` |
| Path | container `/config` → host `/mnt/user/appdata/simposter` |
| Path (optional) | container `/config/posters` → a share for [finished posters](../reference/environment.md#posters-folder) |
| Variable `PUID` | `99` |
| Variable `PGID` | `100` |
| Variable `TZ` | your timezone, e.g. `America/Toronto` (Unraid usually fills this in) |

Apply, then open `http://<unraid-ip>:8003`. To update, use **Check for Updates** on the Docker tab (or `docker pull` the image). If Radarr/Sonarr run on the same Docker network, they can reach Simposter at `http://simposter:8003`; otherwise use the Unraid IP.

## Alternative: build script + `docker run`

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

## Local development (no Docker)

Requires Python 3.12 or newer (the Docker image uses 3.12; `requirements.txt` pins numpy 2.5, which needs it) and Node.js `^20.19.0` or `>=22.12.0` (see `frontend/package.json`).

The simplest path — one command, one terminal, both servers with hot-reload:

```bash
cd frontend
npm install
npm run dev:full
```

This runs the backend (`uvicorn` on port 8003) and frontend (Vite dev server) concurrently. The backend half reads a `.env` file from the repo root (`../.env` relative to `frontend/`) — copy [`.env.example`](https://github.com/PJGitHub9/Simposter/blob/main/.env.example) to `.env` first if you want to pre-fill Plex/API keys; if you skip that, `npm run dev:full` still works, you'll just configure everything through the onboarding wizard/Settings UI instead once the app is running.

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

## Where things moved in v2.3 {#where-things-moved}

v2.3 is a new look with a shorter menu. Your settings, designs, overlays and plans all carry over, nothing is sent because of the upgrade, and old links and bookmarks open the right page.

| You're looking for | It's now |
|---|---|
| **Presets**, **Template Manager** | [Designs](../guide/presets.md) |
| **Overlay Manager** | [Overlays](../overlays/index.md) |
| Each library in the sidebar | **Movies** and **TV Shows**; with more than one library, pick it at the top of the page |
| **Tools** | The tabs on each library: **Batch Edit**, **Media Mirror**, and **Overlay check** and **Files and backup** under **More** |
| **Logos**, **Backdrops**, **Square Art**, **Thumb Art** | The library's **Other art** tab, or the title's own tabs |
| **Boxsets** | The library's **MediUX import** tab |
| The title window | A [page of its own](../guide/interface.md#the-title-window) for each title |
| The poster editor | The [poster designer](../guide/poster-editor.md): **Open in designer** on a title |
| **Overlay Refresh** | **Overlay check** |
| **Retry Queue** | **History → Waiting for art** |
| **Changed Outside Simposter** | **History → Changed on server** |
| Settings → **Media Servers**, **Integrations** | **Settings → Connections** |
| Settings → **Automation** | **Settings → New titles**; schedules are in **System → Tasks** |
| Settings → **Ratings** | **Settings → Overlay data** |
| Settings → **Cleanup** | **System → Storage** |
| Settings → **Advanced** | **Settings → General**, with **Show advanced** on |

New in v2.3: the [Home page](../guide/interface.md#home), [Select](../guide/interface.md#many-titles-at-once) with a preview before anything is sent, [What your overlays see](../overlays/index.md#check-a-title) on each title, and the [System page](../guide/interface.md#the-system-page).

## Upgrading to v2

Simposter v2 (v2.0.0 and later on `latest`) brings the setup wizard, per-library webhooks, an artwork plan for every library, title cards, MediUX following and full artwork backups. If you're coming from v1.8 (the `main` branch or an older `webui-overhaul-dev`), your settings, designs and posters carry over.

### Which image has v2

From v2.0.0, `latest` is Simposter v2.

| Image tag | What it runs |
|-----------|--------------|
| `ghcr.io/pjgithub9/simposter:latest` | `main`, the stable release: Simposter v2 from v2.0.0 |
| `ghcr.io/pjgithub9/simposter:webui-overhaul-dev` | The development branch, with the newest features before they reach `main` |
| `ghcr.io/pjgithub9/simposter:v1.8-stable` | The last v1.8 release (v1.8.107), kept for [going back](#going-back-to-v18) |

### Before you upgrade

Make a **Full backup** of your artwork first: open any library's **More → Files and backup → Backup and restore** and press **Back up everything now** (see [Full backups](../guide/history.md#full-backups)). New installs get a **Before Simposter** backup from the setup wizard, but an upgrade doesn't, so this is the copy to restore from if you don't like what v2 sends.

### Upgrading

If you're on `latest`, pull and restart. Unraid users press **Check for Updates** instead:

```bash
docker compose pull
docker compose up -d
```

If you were already on `webui-overhaul-dev` you have v2, and you can stay there or move to `latest` for the stable releases.

The version badge in the top bar shows a dot when a newer version of your branch is out, and a **Move to** link if your branch has been merged into another one.

### What happens on the first start

- Your database is upgraded in place. Before that, a copy of the old one is saved beside it in `config/settings/` as `simposter_<old version>.db.bak` (or `simposter_pre-upgrade.db.bak` when the old version isn't known). This happens on every version upgrade.
- Settings, designs, overlays, History and saved posters are all kept.
- Nothing is redrawn on its own. Titles keep their posters until a webhook, a scan that finds a new title, Batch Edit or a plan you change sends something.
- Your older Radarr and Sonarr webhook keeps working as it is. You don't have to switch to per-library webhooks.
- No new ports, volumes or environment variables are needed. The image now sets a few memory settings (`MALLOC_ARENA_MAX` and two others) that keep memory use lower after big renders.

### The v2 tour

An install set up before v2 skips the wizard and gets a short **Welcome to Simposter v2** tour once instead:

![Welcome to Simposter v2](../images/v2-tour.png)

1. **Ready-made designs**: add the new ones. Ones you already have are left alone.
2. **Radarr and Sonarr**: connect or check them on the same step as the wizard. Tick the libraries each one serves, pick tags, and decide on **Add a webhook for each library** (it starts unticked when Radarr or Sonarr were already connected). See [Webhooks](../automation/webhooks.md#one-webhook-for-each-library).
3. **Artwork plans**: check each library's [artwork plan](../guide/poster-plans.md#the-boxes).

Nothing changes unless you change it there. **Don't show again** or **Remind me later** close it, and **Settings → General → Run the v2 tour** opens it again.

### Things that work differently

- **Schedules**: with a timezone set in **Settings → General**, scheduled jobs run on that time. In a cron weekday field, 0 now means Sunday.
- **Webhooks are per library**: Simposter adds one Radarr or Sonarr webhook for each library, drawing titles with that library's design. An older webhook with a design in its address keeps working. When you remove it in favour of per-library webhooks, a library with no design takes over the older webhook's design. The v2 tour, the wizard and **Settings → Library groups** warn about a library with no design. See [Older webhooks](../automation/webhooks.md#one-webhook-for-each-library).
- **Items that already have a poster**: new installs default to **Resend** (send the saved copy). An install that never changed this setting keeps **Regenerate**. See [Webhooks](../automation/webhooks.md#shared-setup).
- **Poster plan names**: Full is now **Simposter design**, Overlay only is **Server's poster + overlays**, Leave alone is **Don't touch**, and MediUX first is **MediUX**. See [Poster plans](../guide/poster-plans.md).

### Going back to v1.8

If v2 doesn't work out, you can run v1.8 again:

1. Stop the container.
2. In `config/settings/`, rename `simposter.db` (keep it, in case you come back), then rename the copy the upgrade made to `simposter.db`. It's `simposter_v1.8.107.db.bak`, named after the version you came from, or `simposter_pre-upgrade.db.bak` if v1.8 hadn't recorded its version since your last settings change.
3. Change the image to `ghcr.io/pjgithub9/simposter:v1.8-stable` and start it again.

Posters v2 already sent to your servers stay there. Restore them from the Full backup you made before upgrading.

### Want to start fresh instead?

**Settings → General → Run setup wizard** opens the full [setup wizard](setup-wizard.md) on an existing install. It doesn't scan your libraries again on a re-run.
