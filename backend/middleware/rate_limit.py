"""
Rate limiting middleware for Simposter API endpoints.

Implements sliding window rate limiting to prevent abuse and ensure
fair resource allocation across API requests.
"""

import ipaddress
import re
import time
from collections import defaultdict, deque
from typing import Dict, Deque, List, Tuple, Union
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging

# Use the shared logger so logs appear in the main log
logger = logging.getLogger("simposter")

IPNetwork = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]

# Matches backend/database.py's init_database() one-time seed and
# PerformanceSettings.trustedProxies' Pydantic default -- every private/local IP
# range, since this app's whole security model is a trusted local network with no
# auth gate (CLAUDE.md Quirk #11). Only used here as a defense-in-depth fallback for
# the (should-never-happen-after-startup) case where the settings table has no row
# for this key at all yet -- an explicitly-saved empty string (the user deliberately
# clearing the field) is a real, different choice and must stay empty, not fall back
# to this.
_DEFAULT_TRUSTED_PROXIES = "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding window rate limiter middleware.

    Tracks requests per client IP and enforces configurable rate limits
    for different endpoint categories.
    """

    def __init__(self, app, default_limit: int = 60, window_seconds: int = 60):
        """
        Initialize rate limiter.

        Args:
            app: FastAPI application
            default_limit: Default requests allowed per window
            window_seconds: Time window in seconds
        """
        super().__init__(app)
        self.default_limit = default_limit
        self.window_seconds = window_seconds

        # Store request timestamps per client IP and endpoint
        # Format: {(client_ip, endpoint_pattern): deque([timestamp1, timestamp2, ...])}
        self.request_history: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._last_prune = time.time()

        # Endpoint-specific limits (requests per window)
        self.endpoint_limits = {
            # Expensive rendering operations
            # 400ms debounce on slider/option changes means bursts of edits can still
            # produce a preview roughly every 400-500ms in the worst case — 30/min was
            # tight enough to trip during normal active editing, so this has headroom.
            "/api/preview": 120,
            "/api/save": 20,
            "/api/plexsend": 20,
            "/api/batch": 5,  # Legacy /api/batch endpoint — very expensive
            "/api/batch-movies": 5,  # Very expensive: renders the whole selection server-side
            "/api/batch-tv-shows": 5,  # Very expensive: renders the whole selection server-side

            # Library operations
            "/api/scan-library": 5,
            "/api/movies": 100,
            "/api/tv-shows": 100,

            # Cleanup tool -- manual, infrequent Settings-page action, but a scan
            # walks every cache dir on disk so it's not "cheap" the way a poster
            # read is; sized like the other library-maintenance operations above.
            "/api/cleanup": 20,

            # Per-item library endpoints (poster/logo/labels/tmdb for one rating_key)
            # were falling through to the low default_limit (300/60s) meant for
            # unlisted, mostly-expensive endpoints. Browsing the grid fires two
            # requests per visible card (poster ?meta=1 + ?raw=1) -- and "poster
            # density" (Settings -> General and security) allows up to 100 items per page, so a
            # single max-density page already uses ~200 of that 300 budget, and
            # flipping through more than one page in under a minute 429'd every
            # poster after. Poster/logo are cheap disk-cache reads (not external
            # API calls in the common case), so a generous limit here is safe --
            # this bucket also covers /api/movie/{id}/tmdb, which does hit TMDb,
            # so it isn't fully exempted like /api/batch-progress.
            "/api/movie": 2000,
            "/api/tv-show": 2000,
            "/api/mediux": 1500,
            # MediUX following (title window tags, import, stop, check now).
            "/api/mediux-follow": 300,
            "/api/mediux-boxsets": 300,
            "/api/logo": 1500,
            # Poster Import page: the imported-poster grid loads one image per title.
            "/api/poster-import": 1500,
            # Backdrops/Square Art are the same trust class as Logo above (cheap
            # per-item disk-cache reads, not live external API calls in the common
            # case) but were never added here -- they fell through to the low
            # default_limit (300/60s), which the Backdrops/Logos/Square Art library
            # views' own pagination (added alongside this fix) still exceeds on a
            # single page at max Poster Density before this.
            "/api/backdrop": 1500,
            "/api/square-art": 1500,
            "/api/thumb-art": 1500,

            # Public Poster API (also served at the root alias /poster, which maps
            # to this same bucket). Cache hits are cheap; clients such as Plex
            # scanners or Kometa fan out thousands of requests. /api/poster-api/*
            # admin routes are a different path segment and stay on the default.
            "/api/poster": 3000,

            # Moderate operations
            "/api/tmdb": 300,  # server-less nav shares this bucket; tmdb_client rate-limits + caches TMDb itself
            "/api/tvdb": 20,  # Match TVDB's limit
            "/api/presets": 50,
            "/api/templates": 50,

            # Webhook (external trigger)
            # 60 (v1.9.142): one webhook per library means a list import sends
            # several calls per title; the secret already guards this route.
            "/api/webhook": 60,

            # Settings and metadata
            # Every page load reads settings; 30 was hit by a few refreshes or two
            # open tabs, and a refused read used to open the setup wizard.
            "/api/ui-settings": 120,
            "/api/logs": 20,
            "/api/history": 30,
        }

        # Cheap, frequently-polled status endpoints — the frontend polls batch progress
        # every 200ms and scan progress every 3s while a job is running, which would
        # blow through almost any per-minute limit. These just read an in-memory dict,
        # so there's nothing expensive here to protect against.
        self.exempt_endpoints = {
            "/api/batch-progress",
            "/api/scan-progress",
        }

        # Trusted-proxy bypass (Settings -> Performance -> Trusted Proxies). A reverse
        # proxy sitting in front of Simposter is still just "one client" as far as this
        # per-IP limiter is concerned — its own auto-refresh/polling pages (Logs in
        # particular, user-reported) can trip a limit meant for a single browser tab.
        # Re-read from the DB on a short TTL rather than on every single request: this
        # middleware runs ahead of EVERY /api call, including high-frequency ones
        # (/api/movie, /api/logo — thousands/min on a max-density grid page), so a raw
        # SQLite read per request here is a materially hotter path than the TMDb/TVDB
        # clients' own per-call settings read (CLAUDE.md Quirk #220's exact lesson about
        # not calling into settings/DB from a genuinely per-request path).
        self._trusted_networks: List[IPNetwork] = []
        self._trusted_checked_at: float = 0.0
        self._trusted_ttl_seconds: float = 15.0

    def _get_endpoint_pattern(self, path: str) -> str:
        """
        Extract endpoint pattern from request path.

        Converts paths like /api/movie/123/tmdb to /api/movie for matching.

        Args:
            path: Request path

        Returns:
            Endpoint pattern for rate limit matching
        """
        # Remove trailing slash
        path = path.rstrip('/')

        # Root alias of the public Poster API shares the /api/poster bucket
        if path == "/poster":
            return "/api/poster"

        # Extract base API path (first 2-3 segments)
        parts = path.split('/')

        if len(parts) >= 3 and parts[1] == 'api':
            # For /api/movie/123/tmdb -> /api/movie
            # For /api/preview -> /api/preview
            if len(parts) >= 4 and parts[3].isdigit():
                return f"/{parts[1]}/{parts[2]}"
            elif len(parts) >= 3:
                return f"/{parts[1]}/{parts[2]}"

        return path

    def _get_limit_for_endpoint(self, endpoint: str) -> int:
        """
        Get rate limit for specific endpoint.

        Args:
            endpoint: Endpoint pattern

        Returns:
            Requests allowed per window
        """
        # Check for exact match
        if endpoint in self.endpoint_limits:
            return self.endpoint_limits[endpoint]

        # Prefix match on a path-segment boundary only — plain .startswith() would let
        # "/api/batch" match "/api/batch-progress" or "/api/batch-tv-shows" (same text
        # prefix, different endpoint) and apply the wrong, much stricter limit.
        for pattern, limit in self.endpoint_limits.items():
            if endpoint.startswith(pattern + "/"):
                return limit

        return self.default_limit

    def _prune_idle(self, now: float, keep=None) -> None:
        """Forget clients that sent nothing in the last window, at most once a
        window. Without this every address and path ever seen stayed in memory."""
        if now - self._last_prune < self.window_seconds:
            return
        self._last_prune = now
        cutoff = now - self.window_seconds
        for k in [k for k, ts in self.request_history.items() if k != keep and (not ts or ts[-1] < cutoff)]:
            self.request_history.pop(k, None)

    def _clean_old_requests(self, timestamps: Deque[float], current_time: float):
        """
        Remove timestamps outside the current window.

        Args:
            timestamps: Deque of request timestamps
            current_time: Current timestamp
        """
        cutoff = current_time - self.window_seconds

        # Remove old timestamps from the left (oldest)
        while timestamps and timestamps[0] < cutoff:
            timestamps.popleft()

    def _get_client_ip(self, request: Request) -> str:
        """
        The client to rate-limit. X-Forwarded-For / X-Real-IP are believed only
        when the direct peer is a trusted proxy (Settings -> Performance ->
        Trusted Proxies); anyone else could send "X-Forwarded-For: 127.0.0.1"
        and be treated as trusted, skipping the limiter. Through a proxy chain
        the client is the right-most address that isn't itself a trusted proxy
        (the left-most entries are whatever the client chose to send).
        """
        peer = request.client.host if request.client else "unknown"
        if not self._is_trusted(peer):
            return peer

        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
            for hop in reversed(hops):
                if not self._is_trusted(hop):
                    return hop
            if hops:
                return hops[0]

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        return peer

    def _refresh_trusted_networks(self) -> None:
        """Re-parse the trusted-proxies setting at most once per TTL window.
        Best-effort: a read/parse failure just leaves the previous (possibly
        empty) list in place rather than ever raising — this must never be
        allowed to break the actual rate limiting."""
        now = time.time()
        if now - self._trusted_checked_at < self._trusted_ttl_seconds:
            return
        self._trusted_checked_at = now
        try:
            from .. import database as db
            raw = db.get_setting("performance.trustedProxies")
            # None = the settings row genuinely doesn't exist (shouldn't happen
            # once init_database()'s seed has run, but fail open to the trusted
            # default rather than "trust nothing" if it somehow does) -- an
            # explicitly-saved "" is the user's own real choice and stays empty.
            if raw is None:
                raw = _DEFAULT_TRUSTED_PROXIES
        except Exception:
            return
        networks: List[IPNetwork] = []
        for entry in re.split(r"[,\n]+", raw):
            entry = entry.strip()
            if not entry:
                continue
            try:
                networks.append(ipaddress.ip_network(entry, strict=False))
            except ValueError:
                logger.warning(
                    "Settings -> Performance -> Trusted Proxies: ignoring invalid entry %r (not an IP or CIDR range)",
                    entry,
                )
        self._trusted_networks = networks

    def _is_trusted(self, client_ip: str) -> bool:
        """True when `client_ip` falls inside any configured trusted-proxy
        IP/CIDR range — such a client bypasses the internal rate limiter
        entirely (no request-history tracking either, so it can't grow the
        in-memory history dict for a client that's deliberately exempt)."""
        self._refresh_trusted_networks()
        if not self._trusted_networks:
            return False
        try:
            ip_obj = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        return any(ip_obj in net for net in self._trusted_networks)

    async def dispatch(self, request: Request, call_next):
        """
        Process request and enforce rate limits.

        Args:
            request: Incoming request
            call_next: Next middleware in chain

        Returns:
            Response from next middleware or rate limit error
        """
        # Skip rate limiting for non-API routes
        if not (request.url.path.startswith("/api") or request.url.path.rstrip("/") == "/poster"):
            return await call_next(request)

        # Get client identifier and endpoint
        client_ip = self._get_client_ip(request)
        endpoint = self._get_endpoint_pattern(request.url.path)

        if endpoint in self.exempt_endpoints or self._is_trusted(client_ip):
            return await call_next(request)
        limit = self._get_limit_for_endpoint(endpoint)

        # Get or create request history for this client/endpoint
        key = (client_ip, endpoint)
        timestamps = self.request_history[key]

        # Clean old requests outside window
        current_time = time.time()
        self._clean_old_requests(timestamps, current_time)
        self._prune_idle(current_time, keep=key)

        # Check if limit exceeded
        if len(timestamps) >= limit:
            # Calculate retry-after time
            oldest_in_window = timestamps[0]
            retry_after = int(self.window_seconds - (current_time - oldest_in_window)) + 1

            logger.warning(
                f"Rate limit exceeded for {client_ip} on {endpoint} "
                f"({len(timestamps)}/{limit} requests in {self.window_seconds}s)"
            )

            # Return a response directly rather than `raise HTTPException(...)`: this
            # dispatch() runs inside BaseHTTPMiddleware's own anyio task group, which
            # sits outside FastAPI's exception-handling layer — a raised HTTPException
            # here never reaches the handler that turns it into a proper response, it
            # just becomes an unhandled exception and Starlette reports a generic 500
            # instead of this intended 429 (a real, live 500 from a rate-limited
            # request confirmed this in production before this fix).
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "Rate limit exceeded",
                    "limit": limit,
                    "window_seconds": self.window_seconds,
                    "retry_after": retry_after
                },
                headers={"Retry-After": str(retry_after)}
            )

        # Record this request
        timestamps.append(current_time)

        # Add rate limit headers to response
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(limit - len(timestamps))
        response.headers["X-RateLimit-Reset"] = str(int(timestamps[0] + self.window_seconds)) if timestamps else str(int(current_time + self.window_seconds))

        return response


def create_rate_limiter(
    default_limit: int = 60,
    window_seconds: int = 60
) -> RateLimitMiddleware:
    """
    Factory function to create rate limiter with custom settings.

    Args:
        default_limit: Default requests per window
        window_seconds: Time window in seconds

    Returns:
        Configured RateLimitMiddleware instance
    """
    return lambda app: RateLimitMiddleware(app, default_limit, window_seconds)
