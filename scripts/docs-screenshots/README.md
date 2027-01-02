# Docs screenshots

Takes the screenshots for the docs site from a demo install that has no real
data in it: stand-in Plex, Jellyfin and TMDb servers with made-up titles and
generated art, run on this computer only. Every server address, token and key
is a placeholder such as `demo-plex-token`.

```bash
# once
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt playwright
playwright install chromium
(cd frontend && npm ci && npx vite build)   # or point DEMO_FRONTEND_DIR at a build you have

# each time
python scripts/docs-screenshots/run_demo.py      # leave running (port 8003)
python scripts/docs-screenshots/seed.py          # in a second terminal
python scripts/docs-screenshots/capture.py       # PNGs land in scripts/docs-screenshots/out/
```

`run_demo.py` starts from an empty config in `scripts/docs-screenshots/.demo-config/`
each time. Nothing here reaches the internet except the starter designs, fonts
and overlays, which come from the simposter-assets repo as in a real install.

- `demo_data.py`: the made-up movies, shows and collection, and the art drawn for them.
- `mock_servers.py`: stand-in Plex (32400), Jellyfin (8096), TMDb (8091), Radarr (7878) and Sonarr (8989).
- `run_demo.py`: the app with those servers, on 127.0.0.1:8003.
- `seed.py`: a finished setup wizard, a scan, group designs, a tag rule, a few poster plans, sent posters, ready-made overlays, title cards and a backup.
- `capture.py`: the shot list. A shot marked CHECK couldn't find a button; fix its step and rerun with its name.
  Pictures are 1440x900 at 1.25. It also prints where the numbered dots of the docs' picture tours go.
  Set `DEMO_BROWSER` to use a Chromium you already have.

Before a shot goes into `docs/images/`, look at it for anything that isn't demo data.
