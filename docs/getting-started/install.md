# Install

Simposter runs as one Docker container with a single `/config` folder for its database, presets and saved posters. Pick the way that suits your setup, then open it in a browser and the [setup wizard](setup-wizard.md) takes over.

## Docker Compose (recommended)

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
