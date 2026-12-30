"""
Input validation utilities for Simposter API.

Provides validation functions for common input types to prevent
injection attacks and ensure data integrity.
"""

import ipaddress
import posixpath
import re
import socket
import threading
import time
from urllib.parse import urlparse
from typing import Optional, List, Any, Dict, Tuple
from fastapi import HTTPException, status


class ValidationError(Exception):
    """Custom exception for validation errors."""
    pass


# Ranges with no legitimate use as a poster/logo/badge source under any configuration
# (cloud metadata services, unspecified/multicast addresses). Blocked unconditionally,
# even for hosts that would otherwise qualify for the private-network exception below.
_ALWAYS_BLOCKED_NETWORKS = [
    ipaddress.ip_network("169.254.0.0/16"),  # link-local, incl. cloud metadata (169.254.169.254)
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("fe80::/10"),
]

# Paths that are always served from local disk / this app's own known endpoints, so a
# private-network host is safe to reach here regardless of which private host it is.
_SAFE_INTERNAL_PATH_PREFIXES = (
    "/api/uploaded/",  # served by backend/api/uploads.py — user-uploaded posters/logos
    "/api/movie/",
    "/api/tv-show/",
    "/api/logo/",       # served by movies.py's logo cache — a sibling of /api/movie/, not nested under it
    "/api/backdrop/",   # served by movies.py's backdrop cache (art_cache.py) — same trust class as /api/logo/
    "/api/square-art/", # same trust class/factory (art_cache.py) as /api/logo//api/backdrop/ -- was
                         # never added here at all (found auditing this list during Phase 5/Jellyfin
                         # work, unrelated to Jellyfin itself -- see CLAUDE.md Quirk #72). Not yet a
                         # live bug (nothing currently feeds a /api/square-art/ URL back into another
                         # render the way Quirk #42 found for /api/logo/), but the exact same latent
                         # gap that Quirk explicitly warned future code shouldn't have to rediscover.
    "/api/thumb-art/",  # Jellyfin/Emby Thumb Art cache (art_cache.py), same trust class as /api/square-art/
    "/api/local-assets/",
    "/library/metadata/",  # Plex's own API — reached only via the resolved-host check below
)


# Cloud metadata services. Blocked even for this app's own safe paths below.
_METADATA_ADDRESSES = {
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("fd00:ec2::254"),
}


# v1.9.153: each image download looked its host up four times for this check
# (twice per check, and safe_get() checks again), plus once to connect. On a
# network whose DNS stalls now and then (a 5 s resolver timeout), every lookup
# was another chance to wait, and a TMDb preview took 5-16 s. Answers are kept
# briefly; a name that doesn't resolve is looked up again next time.
_RESOLVE_TTL = 120.0
_RESOLVE_CACHE: Dict[str, Tuple[float, List["ipaddress._BaseAddress"]]] = {}
_RESOLVE_LOCK = threading.Lock()


def _resolve_all(hostname: str) -> List["ipaddress._BaseAddress"]:
    """Every address a hostname resolves to, IPv4 and IPv6. Empty if it can't be
    resolved. Checking only one IPv4 address let a host whose AAAA record (or
    second A record) points inside the network through."""
    try:
        return [ipaddress.ip_address(hostname)]
    except ValueError:
        pass
    key = hostname.lower()
    now = time.monotonic()
    with _RESOLVE_LOCK:
        hit = _RESOLVE_CACHE.get(key)
        if hit and now - hit[0] < _RESOLVE_TTL:
            return list(hit[1])
    out = _lookup(hostname)
    if out:
        with _RESOLVE_LOCK:
            if len(_RESOLVE_CACHE) > 500:
                _RESOLVE_CACHE.clear()
            _RESOLVE_CACHE[key] = (now, list(out))
    return out


def _lookup(hostname: str) -> List["ipaddress._BaseAddress"]:
    try:
        infos = socket.getaddrinfo(hostname, None)
    except (socket.gaierror, UnicodeError, OSError):
        return []
    out = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        except ValueError:
            continue
        # An IPv4 address carried in IPv6 is judged as the IPv4 address.
        mapped = getattr(ip, "ipv4_mapped", None)
        out.append(mapped or ip)
    return out


def _resolve_to_ip(hostname: str) -> Optional["ipaddress._BaseAddress"]:
    """First resolved address, or None (kept for older callers)."""
    ips = _resolve_all(hostname)
    return ips[0] if ips else None


def _ip_is_private(ip) -> bool:
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified


def _host_is_always_blocked(hostname: str) -> bool:
    return any(any(ip in net for net in _ALWAYS_BLOCKED_NETWORKS if ip.version == net.version)
               for ip in _resolve_all(hostname))


def _host_is_private(hostname: str) -> bool:
    return any(_ip_is_private(ip) for ip in _resolve_all(hostname))


def check_ssrf_safe(url: str, strict: bool = False) -> Optional[str]:
    """
    Check whether a URL is safe to fetch server-side.

    Returns None if safe, or a human-readable reason string if it should be blocked.

    strict=True blocks ALL private/internal hosts with no exceptions — use this for
    endpoints that reflect the fetched bytes back to the caller (image proxies), where
    there's no legitimate reason to ever target an internal host. strict=False (default)
    additionally allows the configured Plex host and this app's own known local-file
    paths, for the render pipeline's background/logo fetches.
    """
    return _check_ssrf(url, strict)[0]


def _check_ssrf(url: str, strict: bool = False) -> Tuple[Optional[str], str, List["ipaddress._BaseAddress"]]:
    """check_ssrf_safe(), plus the hostname and the addresses the verdict was
    made on (v1.9.154). The host is looked up once here, so safe_get() can
    connect to exactly these addresses instead of looking the name up again."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return "URL must use http:// or https://", "", []

    hostname = parsed.hostname or ""
    if not hostname:
        return "URL is missing a host", "", []

    ips = _resolve_all(hostname)

    # Normalize before the prefix check so a crafted "../" can't make an unsafe path
    # (e.g. a cloud metadata path) masquerade as one of our own safe prefixes.
    # The path is decoded first (v2.2.0): "%2e%2e" is sent as a literal "..", which
    # normpath alone doesn't see. Any dot segment or backslash makes it not one of ours.
    from urllib.parse import unquote
    raw_path = parsed.path or "/"
    decoded_path = raw_path
    for _ in range(3):
        nxt = unquote(decoded_path)
        if nxt == decoded_path:
            break
        decoded_path = nxt
    has_dot_segment = "\\" in decoded_path or any(seg in (".", "..") for seg in decoded_path.split("/"))
    normalized_path = posixpath.normpath(decoded_path)
    is_safe_internal_path = (not has_dot_segment) and normalized_path.startswith(_SAFE_INTERNAL_PATH_PREFIXES)

    # This app's own known-safe serving paths are trusted regardless of what IP the
    # hostname happens to resolve to. This matters on deployments (seedboxes, VPN
    # tunnels, Docker networking quirks) where the app's own public-facing hostname
    # can resolve -- from the backend's own network vantage point -- to a link-local
    # address, which would otherwise unconditionally hit the always-blocked check
    # below and incorrectly reject a request for a file this app itself just served
    # (e.g. a freshly-uploaded poster/logo, reported as "upload shows in the UI but
    # can't be selected" -- the very next /api/preview call rejects the uploaded
    # file's own URL). Never applies in strict mode -- the external-URL image proxy
    # has no legitimate reason to ever request one of these paths from a third party.
    if not strict and is_safe_internal_path:
        if any(ip in _METADATA_ADDRESSES for ip in ips):
            return "URL resolves to a blocked network range", hostname, ips
        return None, hostname, ips

    if strict and not ips:
        # The fetch would fail anyway; refusing here also stops a name that
        # only resolves later (to an internal address) from passing this check.
        return "URL host could not be resolved", hostname, ips

    if any(any(ip in net for net in _ALWAYS_BLOCKED_NETWORKS if ip.version == net.version) for ip in ips):
        return "URL resolves to a blocked network range", hostname, ips

    if any(_ip_is_private(ip) for ip in ips):
        if strict:
            return "Private/internal network URLs are not allowed", hostname, ips

        from ..config import settings
        plex_host = (urlparse(settings.PLEX_URL).hostname or "").lower()
        is_configured_plex = bool(plex_host) and hostname.lower() == plex_host
        if not is_configured_plex:
            return "Private/internal network URLs are not allowed for this host", hostname, ips

    return None, hostname, ips


def assert_fetch_url_safe(url: str) -> None:
    """SSRF guard for internal server-side fetches made outside a request-validation
    context (e.g. the rendering pipeline). Raises ValueError, not HTTPException, so it
    fits the existing error handling of its callers."""
    if not url or not re.match(r'^https?://', url):
        raise ValueError(f"Refusing to fetch: not an http(s) URL: {url!r}")
    reason = check_ssrf_safe(url)
    if reason:
        raise ValueError(f"Refusing to fetch URL ({reason}): {url[:120]}")


def assert_external_fetch_safe(url: str) -> None:
    """Stricter SSRF guard for endpoints that reflect the fetched bytes back to the
    caller (image proxy/asset-image). No private-network exceptions."""
    if not url or not re.match(r'^https?://', url):
        raise ValueError(f"Refusing to fetch: not an http(s) URL: {url!r}")
    reason = check_ssrf_safe(url, strict=True)
    if reason:
        raise ValueError(f"Refusing to fetch URL ({reason}): {url[:120]}")


_REDIRECT_CODES = (301, 302, 303, 307, 308)


# v1.9.154: the check above and the connection used to look the host up
# separately, so a name that answers a public address to the check and a LAN
# address to the connection (DNS rebinding) got past it. The 120 s answer cache
# made that easy: the check kept passing on the old answer. safe_get() now
# connects only to the addresses the check approved. urllib3 opens every
# connection through urllib3.util.connection.create_connection(), so while a
# safe_get() runs, this thread's pin sends a connection for that host name to
# the approved addresses; TLS still checks the certificate against the name.
_PINS = threading.local()
_PIN_INSTALL_LOCK = threading.Lock()
_pin_installed = False


def _install_pin_hook() -> None:
    global _pin_installed
    if _pin_installed:
        return
    with _PIN_INSTALL_LOCK:
        if _pin_installed:
            return
        import urllib3.util.connection as u3conn
        original = u3conn.create_connection

        def create_connection(address, *args, **kwargs):
            pins = getattr(_PINS, "map", None)
            if not pins:
                return original(address, *args, **kwargs)
            host, port = address[0], address[1]
            key = _pin_key(str(host))
            if key in pins.get("via", ()):
                return original(address, *args, **kwargs)  # the request's proxy
            approved = pins["hosts"].get(key)
            if not approved:
                # Inside safe_get() every connection is to the checked host or
                # its proxy; anything else was never checked.
                raise OSError(f"Refusing to connect to {host}: not the address that was checked")
            last: Optional[BaseException] = None
            for ip in approved:
                try:
                    return original((str(ip), port), *args, **kwargs)
                except OSError as e:
                    last = e
            raise last  # type: ignore[misc]

        create_connection._simposter_pin = True  # type: ignore[attr-defined]
        u3conn.create_connection = create_connection
        _pin_installed = True


def _pin_key(host: str) -> str:
    """One spelling of a host name for the pin: no brackets, no trailing dot,
    lower case, and IDNA (urllib3 connects to the xn-- form)."""
    h = host.strip().strip("[]").rstrip(".").lower()
    try:
        return h.encode("idna").decode("ascii")
    except UnicodeError:
        return h


def _proxy_hosts(url: str, proxies: Optional[Dict[str, Any]]) -> set:
    """The proxy host requests will connect to for this URL, if any."""
    try:
        import requests
        from requests.utils import select_proxy
        merged = requests.Session().merge_environment_settings(url, proxies or {}, None, None, None)["proxies"]
        proxy = select_proxy(url, merged)
        host = urlparse(proxy).hostname if proxy else None
        return {_pin_key(host)} if host else set()
    except Exception:
        return set()


def _approved_addresses(url: str, strict: bool) -> Tuple[str, List["ipaddress._BaseAddress"]]:
    """The same verdict as assert_external_fetch_safe()/assert_fetch_url_safe(),
    and the addresses it was made on. Raises ValueError when blocked or when the
    host has no address to connect to."""
    if not url or not re.match(r'^https?://', url):
        raise ValueError(f"Refusing to fetch: not an http(s) URL: {url!r}")
    reason, host, ips = _check_ssrf(url, strict=strict)
    if not reason and not ips:
        # A lookup that stalled: ask once more rather than let the connection
        # look the name up on its own.
        reason, host, ips = _check_ssrf(url, strict=strict)
        if not reason and not ips:
            reason = "URL host could not be resolved"
    if reason:
        raise ValueError(f"Refusing to fetch URL ({reason}): {url[:120]}")
    return _pin_key(host), ips


def safe_get(url: str, strict: bool = False, max_redirects: int = 5, headers_for=None, **kwargs):
    """requests.get() that applies the SSRF check to the first URL and to every
    redirect it follows. A plain requests.get() only checks what we hand it, so a
    public URL that redirects to a LAN or metadata address would get through.
    strict matches assert_external_fetch_safe() (no private hosts at all), else
    assert_fetch_url_safe(). headers_for(url) may return extra headers for that hop only
    (so a credential is dropped when a redirect leaves its host).
    Each hop connects only to the addresses its check approved (v1.9.154).
    Raises ValueError for a blocked URL or too many redirects."""
    import requests
    from urllib.parse import urljoin

    _install_pin_hook()
    kwargs["allow_redirects"] = False
    for _ in range(max_redirects + 1):
        host, ips = _approved_addresses(url, strict)
        hop = dict(kwargs)
        if headers_for is not None:
            hop["headers"] = {**(kwargs.get("headers") or {}), **(headers_for(url) or {})}
        previous = getattr(_PINS, "map", None)
        _PINS.map = {"hosts": {host: list(ips)}, "via": _proxy_hosts(url, hop.get("proxies"))}
        try:
            resp = requests.get(url, **hop)
        finally:
            _PINS.map = previous
        location = resp.headers.get("Location")
        if resp.status_code not in _REDIRECT_CODES or not location:
            return resp
        resp.close()
        url = urljoin(url, location)
    raise ValueError(f"Too many redirects: {url[:120]}")


def validate_rating_key(rating_key: str) -> str:
    """
    Validate Plex rating key format.

    Plex rating keys are typically numeric strings or alphanumeric with specific patterns.

    Args:
        rating_key: Plex rating key to validate

    Returns:
        Validated rating key

    Raises:
        HTTPException: If rating key is invalid
    """
    if not rating_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating key cannot be empty"
        )

    # Alphanumeric, hyphens, underscores (Plex/Jellyfin/Emby ids), and '@' for
    # Silo's per-library keys (<content_id>@silo-<library>, Quirk #240).
    if not re.match(r'^[a-zA-Z0-9_@-]+$', rating_key):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid rating key format. Must be alphanumeric with optional hyphens, underscores or @."
        )

    # Reasonable length limit (prevent DOS)
    if len(rating_key) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating key too long (max 100 characters)"
        )

    return rating_key


def validate_tmdb_id(tmdb_id: Any) -> int:
    """
    Validate TMDB ID.

    TMDB IDs are positive integers.

    Args:
        tmdb_id: TMDB ID to validate (int or str)

    Returns:
        Validated TMDB ID as integer

    Raises:
        HTTPException: If TMDB ID is invalid
    """
    try:
        tmdb_id_int = int(tmdb_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TMDB ID must be a valid integer"
        )

    if tmdb_id_int <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TMDB ID must be a positive integer"
        )

    # TMDB IDs are typically < 10 million (as of 2026)
    if tmdb_id_int > 100_000_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TMDB ID out of valid range"
        )

    return tmdb_id_int


def validate_tvdb_id(tvdb_id: Any) -> int:
    """
    Validate TVDB ID.

    TVDB IDs are positive integers.

    Args:
        tvdb_id: TVDB ID to validate (int or str)

    Returns:
        Validated TVDB ID as integer

    Raises:
        HTTPException: If TVDB ID is invalid
    """
    try:
        tvdb_id_int = int(tvdb_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TVDB ID must be a valid integer"
        )

    if tvdb_id_int <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TVDB ID must be a positive integer"
        )

    # TVDB IDs are typically < 1 million
    if tvdb_id_int > 10_000_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="TVDB ID out of valid range"
        )

    return tvdb_id_int


def validate_season_number(season: Any) -> int:
    """
    Validate season number.

    Season numbers are non-negative integers (0 = specials).

    Args:
        season: Season number to validate

    Returns:
        Validated season number

    Raises:
        HTTPException: If season number is invalid
    """
    try:
        season_int = int(season)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Season number must be a valid integer"
        )

    if season_int < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Season number cannot be negative"
        )

    # Reasonable upper limit (prevent DOS)
    if season_int > 500:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Season number out of valid range (max 500)"
        )

    return season_int


def validate_library_id(library_id: str) -> str:
    """
    Validate Plex library ID.

    Library IDs are typically numeric strings.

    Args:
        library_id: Library ID to validate

    Returns:
        Validated library ID

    Raises:
        HTTPException: If library ID is invalid
    """
    if not library_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Library ID cannot be empty"
        )

    # Allow alphanumeric and hyphens
    if not re.match(r'^[a-zA-Z0-9-]+$', library_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid library ID format"
        )

    if len(library_id) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Library ID too long (max 50 characters)"
        )

    return library_id


def validate_template_id(template_id: str) -> str:
    """
    Validate template ID.

    Template IDs should be alphanumeric with underscores.

    Args:
        template_id: Template ID to validate

    Returns:
        Validated template ID

    Raises:
        HTTPException: If template ID is invalid
    """
    if not template_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Template ID cannot be empty"
        )

    # Allow alphanumeric and underscores
    if not re.match(r'^[a-z0-9_]+$', template_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid template ID format. Must be lowercase alphanumeric with underscores."
        )

    if len(template_id) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Template ID too long (max 50 characters)"
        )

    return template_id


def validate_preset_id(preset_id: str) -> str:
    """
    Validate preset ID.

    Preset IDs should be alphanumeric with hyphens and underscores.

    Args:
        preset_id: Preset ID to validate

    Returns:
        Validated preset ID

    Raises:
        HTTPException: If preset ID is invalid
    """
    if not preset_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Design ID cannot be empty"
        )

    # Allow alphanumeric, hyphens, underscores
    if not re.match(r'^[a-zA-Z0-9_-]+$', preset_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid design ID format. Must be alphanumeric with hyphens/underscores."
        )

    if len(preset_id) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Design ID too long (max 100 characters)"
        )

    return preset_id


def validate_url(url: str, allow_data_uri: bool = False) -> str:
    """
    Validate URL format.

    Args:
        url: URL to validate
        allow_data_uri: Whether to allow data: URIs

    Returns:
        Validated URL

    Raises:
        HTTPException: If URL is invalid
    """
    if not url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="URL cannot be empty"
        )

    # Check for data URI
    if url.startswith("data:"):
        if not allow_data_uri:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Data URIs are not allowed"
            )
        # Basic data URI validation
        if not re.match(r'^data:image/[a-z]+;base64,', url):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid data URI format"
            )
        return url

    # Validate HTTP/HTTPS URLs
    if not re.match(r'^https?://', url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="URL must start with http:// or https://"
        )

    # Prevent SSRF: resolve the host and block private/internal/cloud-metadata ranges,
    # with narrow exceptions for the configured Plex server and this app's own
    # known local-file paths (see check_ssrf_safe for the exact rules).
    reason = check_ssrf_safe(url)
    if reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=reason
        )

    # Length check
    if len(url) > 2048:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="URL too long (max 2048 characters)"
        )

    return url


def validate_file_path(file_path: str, allowed_dirs: Optional[List[str]] = None) -> str:
    """
    Validate file path to prevent directory traversal attacks.

    Args:
        file_path: File path to validate
        allowed_dirs: List of allowed directory prefixes

    Returns:
        Validated file path

    Raises:
        HTTPException: If file path is invalid or outside allowed directories
    """
    if not file_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File path cannot be empty"
        )

    # Check for directory traversal attempts
    if ".." in file_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Directory traversal not allowed"
        )

    # Check for absolute paths (should be relative or in allowed dirs)
    if file_path.startswith("/") or (len(file_path) > 1 and file_path[1] == ":"):
        if allowed_dirs:
            # Verify path starts with one of the allowed directories
            if not any(file_path.startswith(allowed_dir) for allowed_dir in allowed_dirs):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="File path not in allowed directories"
                )

    # Check for null bytes (path injection)
    if "\x00" in file_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Null bytes not allowed in file path"
        )

    return file_path


def validate_labels(labels: List[str]) -> List[str]:
    """
    Validate list of Plex labels.

    Args:
        labels: List of label strings

    Returns:
        Validated labels

    Raises:
        HTTPException: If labels are invalid
    """
    if not isinstance(labels, list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Labels must be a list"
        )

    # Limit number of labels (prevent DOS)
    if len(labels) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many labels (max 50)"
        )

    validated = []
    for label in labels:
        if not isinstance(label, str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Each label must be a string"
            )

        # Trim whitespace
        label = label.strip()

        if not label:
            continue  # Skip empty labels

        # Length check
        if len(label) > 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Label too long: '{label[:50]}...' (max 100 characters)"
            )

        # Basic sanitization: alphanumeric, spaces, hyphens, underscores
        if not re.match(r'^[a-zA-Z0-9 _-]+$', label):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid label format: '{label}'. Must be alphanumeric with spaces, hyphens, underscores."
            )

        validated.append(label)

    return validated


def validate_options(options: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate template options dictionary.

    Args:
        options: Options dictionary

    Returns:
        Validated options

    Raises:
        HTTPException: If options are invalid
    """
    if not isinstance(options, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Options must be a dictionary"
        )

    # Limit size (prevent DOS)
    if len(options) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many options (max 100)"
        )

    # Validate specific option types
    numeric_options = [
        "posterZoom", "posterShiftY", "matteHeight", "fadeHeight",
        "vignette", "grain", "wash", "logoScale", "logoOffsetY",
        "fontSize", "letterSpacing", "lineHeight", "positionY",
        "shadowBlur", "shadowOffsetX", "shadowOffsetY", "shadowOpacity",
        "strokeWidth", "cornerRadius", "borderWidth"
    ]

    boolean_options = [
        "textOverlayEnabled", "shadowEnabled", "strokeEnabled",
        "roundedCorners", "borderEnabled", "uniform_override"
    ]

    string_options = [
        "logoMode", "logoHex", "matteColor", "customText",
        "fontFamily", "fontWeight", "textColor", "textAlign",
        "textTransform", "shadowColor", "strokeColor", "borderColor"
    ]

    for key, value in options.items():
        # Validate key format (prevent injection)
        if not re.match(r'^[a-zA-Z0-9_]+$', key):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid option key: '{key}'"
            )

        # Type validation
        if key in numeric_options:
            if not isinstance(value, (int, float)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Option '{key}' must be numeric"
                )
        elif key in boolean_options:
            if not isinstance(value, bool):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Option '{key}' must be boolean"
                )
        elif key in string_options:
            if not isinstance(value, str):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Option '{key}' must be string"
                )
            # Length check for strings
            if len(value) > 500:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Option '{key}' too long (max 500 characters)"
                )

    return options
