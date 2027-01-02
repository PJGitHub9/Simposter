"""Run Simposter (the current checkout) against the stand-in servers.

    python scripts/docs-screenshots/run_demo.py      # from the repo root

Starts mock_servers.py, then the backend on http://localhost:8003 with a fresh
config folder (./.demo-config next to this file, wiped on every start) and
made-up keys. Build the frontend first (cd frontend && npx vite build) so the
backend serves it. Two lookups are pointed at the stand-in TMDb, and loopback
addresses are allowed for image downloads; both only in this process, nothing
in the repo changes.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONFIG = Path(os.environ.get("DEMO_CONFIG_DIR", HERE / ".demo-config"))

# Fresh, made-up configuration. Nothing here is a real address, key or account.
shutil.rmtree(CONFIG, ignore_errors=True)
CONFIG.mkdir(parents=True)
os.environ.update({
    "CONFIG_DIR": str(CONFIG),
    "PLEX_URL": "http://localhost:32400",
    "PLEX_TOKEN": "demo-plex-token",
    "PLEX_MOVIE_LIBRARY_NAME": "Movies",
    "TMDB_API_KEY": "demo-tmdb-key",
    "DISABLE_UPDATE_CHECK": "1",
    "TZ": "UTC",
})
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import mock_servers  # noqa: E402

# DEMO_FRONTEND_DIR serves another build than frontend/dist.
if os.environ.get("DEMO_FRONTEND_DIR"):
    from backend import config as _config  # noqa: E402
    _config.FRONTEND_DIR = os.environ["DEMO_FRONTEND_DIR"]

mock_servers.serve()

from backend import tmdb_client  # noqa: E402
from backend.middleware import validation  # noqa: E402

tmdb_client.TMDB_API_BASE = f"http://localhost:{mock_servers.TMDB_PORT}/3"
tmdb_client.TMDB_IMG_BASE = mock_servers.TMDB_IMG
try:
    from backend import poster_api
    poster_api.TMDB_POSTER_URL = mock_servers.TMDB_IMG + "/w780{}"
except Exception:
    pass

_orig_check = validation._check_ssrf


def _check_ssrf(url, strict=False):
    reason, host, ips = _orig_check(url, strict)
    if reason and host in ("localhost", "127.0.0.1"):
        return None, host, ips
    return reason, host, ips


validation._check_ssrf = _check_ssrf

import uvicorn  # noqa: E402

if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="127.0.0.1", port=int(os.environ.get("DEMO_PORT", "8003")), log_level="warning")
