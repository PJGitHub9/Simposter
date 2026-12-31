import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .api import router as api_router
from .config import FRONTEND_DIR
from .middleware.rate_limit import RateLimitMiddleware
from .middleware.origin_guard import OriginGuardMiddleware, allowed_origins_from_env
from .middleware.auth_guard import AuthGuardMiddleware
from .middleware.host_guard import HostGuardMiddleware
from .middleware.security_headers import SecurityHeadersMiddleware
from .middleware.gzip_json import GZipTextMiddleware
from .scheduler import init_scheduler, shutdown_scheduler


app = FastAPI()


@app.exception_handler(Exception)
async def _unexpected_error(request: Request, exc: Exception):
    """An unhandled error reached the page as a bare "Internal Server Error".
    Log it with the path and answer with a plain sentence the page can show."""
    from fastapi.responses import JSONResponse
    from .config import logger, redact_secrets
    logger.error("[API] %s %s failed: %s", request.method, request.url.path,
                 redact_secrets(f"{type(exc).__name__}: {exc}"), exc_info=exc)
    return JSONResponse(status_code=500, content={
        "detail": "Something went wrong on the server. The log has the details."})

# Initialize the background scheduler on startup
@app.on_event("startup")
async def startup_event():
    # A setup backup or existing-titles run cut off by the restart (v1.9.166).
    from .first_run import recover
    recover()
    init_scheduler()
    from .api.media_server import resume_initial_scans
    resume_initial_scans()
    # Pre-warm simposter asset cache so the first render doesn't block on a
    # synchronous GitHub HTTP fetch.
    import threading
    from .simposter_assets import _fetch_logos
    threading.Thread(target=_fetch_logos, daemon=True, name="simposter-assets-prewarm").start()
    # Overlay effect caches for every preset (series and season settings), so the
    # first batch render of a preset is already fast.
    from .overlay_cache import warm_all
    threading.Thread(target=warm_all, daemon=True, name="overlay-cache-warm").start()
    # v2.3.0-beta.15: originals out of config/cache, finished posters to /posters if mapped.
    from .kept_files import start as start_kept_files
    start_kept_files()
    # Shrink image caches written before cached images were stored downscaled (once).
    from .cache_images import start_shrink_existing
    start_shrink_existing()
    # v2.2.0-beta.33, once: rows moved to the smaller database forms, then one VACUUM.
    from .db_compact import start as start_db_compact
    start_db_compact()
    # Once: logo/backdrop drift fingerprints that ignore the colour under transparent pixels.
    from .poster_drift import recheck_art_fingerprints
    threading.Thread(target=recheck_art_fingerprints, daemon=True, name="drift-fp-recheck").start()
    # Overlay Refresh no longer tracks posters sent without overlays; drop old ones.
    from .overlay_refresh import prune_without_overlays
    threading.Thread(target=prune_without_overlays, daemon=True, name="overlay-refresh-prune").start()
    # v2.1.19, once: overlays on "keep the server's poster, add overlays" titles that have none
    # yet, and MediUX plans that were waiting for the editor's Apply button.
    from .overlay_only import upgrade_once
    threading.Thread(target=upgrade_once, daemon=True, name="plans-act-now").start()

# Shutdown the scheduler gracefully
@app.on_event("shutdown")
async def shutdown_event():
    shutdown_scheduler()

# Rate limiting: per-IP, per-endpoint sliding window (see middleware/rate_limit.py for
# the per-endpoint limits, e.g. batch render: 5/min, webhooks: 60/min). Sits in front of
# CORS so it also throttles unauthenticated/cross-origin abuse.
app.add_middleware(
    RateLimitMiddleware,
    default_limit=300,  # 300 requests per minute for endpoints without a specific limit
    window_seconds=60
)

# Optional login (Settings -> Login and security, off by default; backend/auth.py). Inside the
# cross-site guard below, so a refused cross-site change never reaches it.
app.add_middleware(AuthGuardMiddleware)

# Cross-site guard: refuses POST/PUT/PATCH/DELETE that a browser marks as coming from
# another website (see middleware/origin_guard.py). Without it, any page the user opens
# could send form/multipart/text-plain requests here with no CORS preflight.
app.add_middleware(OriginGuardMiddleware)

# allow_credentials=False: a page on another origin never gets to use the login's
# session cookie.
app.add_middleware(
    CORSMiddleware,
    # Only localhost (the Vite dev server calls http://localhost:8003 directly) and
    # origins listed in ALLOWED_ORIGINS may read API responses from another origin.
    # The built UI is served from the same origin and needs no CORS at all. A
    # wildcard here let any website read /api/database/download.
    allow_origins=sorted(allowed_origins_from_env()),
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# DNS rebinding guard: only answer to home-network names unless ALLOWED_HOSTS says
# otherwise or the login is on (middleware/host_guard.py).
app.add_middleware(HostGuardMiddleware)

# gzip for JSON, text, JS and CSS (not images, which are already compressed).
app.add_middleware(GZipTextMiddleware)

# nosniff, Referrer-Policy, a sandbox for SVG, optional FRAME_ANCESTORS (outermost).
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(api_router, prefix="/api")


@app.get("/login")
def login_page():
    from fastapi.responses import HTMLResponse
    from .login_page import LOGIN_HTML
    return HTMLResponse(LOGIN_HTML, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


# Root alias for the public Poster API. Registered BEFORE the SPA catch-all below so
# the catch-all (which would return index.html) never sees it. Exact path only:
# /poster-api is a Vue route and must still fall through to the SPA.
@app.get("/poster")
def root_poster(request: Request, tmdb_id: Optional[int] = None, type: Optional[str] = None,
                season: Optional[int] = None, preset: Optional[str] = None, group: Optional[str] = None):
    from .api.poster_api import handle_poster_request
    return handle_poster_request(request, tmdb_id, type, season, preset, group)


# Serve built frontend
frontend_path = Path(FRONTEND_DIR)
if (frontend_path / "index.html").exists():
    # Serve static files (JS, CSS, images)
    if (frontend_path / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(frontend_path / "assets")), name="assets")

    # Catch-all route to serve index.html for SPA routing. Only /assets is mounted as
    # StaticFiles above -- everything else under frontend_path (favicon.svg, favicon.ico,
    # and anything else dropped in frontend/public/) was previously swallowed by this
    # route unconditionally returning index.html, so those files 404'd in effect (got
    # index.html's HTML bytes back with the wrong content-type instead of the real file)
    # in the built/Docker app, while working fine against the Vite dev server locally
    # (which serves frontend/public/* directly, never reaching this backend route at all).
    frontend_path_resolved = frontend_path.resolve()

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve a real static file under frontend_path if one exists at this path
        (e.g. favicon.svg); otherwise fall back to index.html for Vue Router."""
        candidate = (frontend_path / full_path).resolve()
        try:
            candidate.relative_to(frontend_path_resolved)
        except ValueError:
            # Path traversal attempt (e.g. ../../etc/passwd) -- never serve outside frontend_path
            return FileResponse(str(frontend_path / "index.html"))
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(frontend_path / "index.html"))
else:
    # Development mode - mount source directory
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
