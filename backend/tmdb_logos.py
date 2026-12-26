"""TMDb's own network and streaming service logos, by name (v2.1.6).

Title logo layers ("Title's network / streaming logo") use TMDb's logos. A
real render looks them up through the title (its TMDb show details and watch
providers, see overlay_engine.title_logo_urls). These lookups by name are for
when there is no title, like the Overlay Manager's preview with example
values:

- streaming: TMDb's list of watch providers in the region (one request,
  kept like any other TMDb response), matched by name.
- network: TMDb has no search for networks, so the name is matched in TMDb's
  daily export of network ids (files.tmdb.org, no key needed), kept on disk
  for 30 days, then the network's own details give its logo.

Every lookup returns "" when TMDb has nothing or can't be reached.
"""
from __future__ import annotations

import gzip
import json
import threading
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Optional

from .config import logger, settings

EXPORT_URL = "https://files.tmdb.org/p/exports/tv_network_ids_{d:%m_%d_%Y}.json.gz"
_MAX_AGE = 30 * 86400
_MAX_EXPORT = 20 * 1024 * 1024
_lock = threading.Lock()
_network_ids: Optional[Dict[str, int]] = None
_failed_at = 0.0


def _norm(name: str) -> str:
    return " ".join(str(name or "").lower().replace("+", " plus").split())


def _cache_file() -> Path:
    d = Path(settings.CONFIG_DIR) / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d / "tmdb_network_ids.json"


def _download_export() -> Optional[Dict[str, int]]:
    """{normalized name: id} from TMDb's newest network export (the lowest id
    for a name used twice, which is the long-standing network)."""
    import requests
    from .config import EXTERNAL_IMAGE_FETCH_HEADERS
    for back in range(1, 4):  # an export is posted once a day, early UTC
        url = EXPORT_URL.format(d=date.today() - timedelta(days=back))
        try:
            r = requests.get(url, headers=EXTERNAL_IMAGE_FETCH_HEADERS, timeout=30)
            if r.status_code != 200 or len(r.content) > _MAX_EXPORT:
                continue
            ids: Dict[str, int] = {}
            for line in gzip.decompress(r.content).decode("utf-8", "replace").splitlines():
                try:
                    row = json.loads(line)
                    key, nid = _norm(row.get("name")), int(row.get("id"))
                except (ValueError, TypeError):
                    continue
                if key and (key not in ids or nid < ids[key]):
                    ids[key] = nid
            if ids:
                return ids
        except Exception as e:
            logger.debug("[TMDB_LOGOS] Network export %s: %s", url, e)
    return None


def network_ids() -> Dict[str, int]:
    global _network_ids, _failed_at
    with _lock:
        f = _cache_file()
        fresh = f.exists() and time.time() - f.stat().st_mtime < _MAX_AGE
        if _network_ids is None and f.exists():
            try:
                _network_ids = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                _network_ids = None
        if (not fresh or _network_ids is None) and time.time() - _failed_at > 3600:
            got = _download_export()
            if got:
                _network_ids = got
                f.write_text(json.dumps(got), encoding="utf-8")
            else:
                _failed_at = time.time()
        return _network_ids or {}


def network_logo_path(name: str) -> str:
    nid = network_ids().get(_norm(name))
    if not nid:
        return ""
    try:
        from .tmdb_client import _cached_tmdb_get
        return str(_cached_tmdb_get(f"/network/{int(nid)}", {}).get("logo_path") or "")
    except Exception as e:
        logger.debug("[TMDB_LOGOS] Network %s: %s", name, e)
        return ""


def streaming_logo_path(name: str, region: str = "US") -> str:
    want = _norm(name)
    if not want:
        return ""
    from .tmdb_client import _cached_tmdb_get
    for kind in ("movie", "tv"):
        try:
            data = _cached_tmdb_get(f"/watch/providers/{kind}", {"watch_region": (region or "US").upper()})
        except Exception as e:
            logger.debug("[TMDB_LOGOS] Providers (%s): %s", kind, e)
            continue
        for p in data.get("results") or []:
            if isinstance(p, dict) and _norm(p.get("provider_name")) == want and p.get("logo_path"):
                return str(p["logo_path"])
    return ""


# --------------------------------------------------------------------------
# Badges by slug (v2.1.7): studio, network and streaming badges in
# "Simposter Asset" mode give a slug ("a24", "netflix", "prime-video").
# --------------------------------------------------------------------------

_slug_cache: Dict[str, str] = {}
_SLUG_CACHE_MAX = 2000


def company_logo_path(company_id: int) -> str:
    try:
        from .tmdb_client import _cached_tmdb_get
        return str(_cached_tmdb_get(f"/company/{int(company_id)}", {}).get("logo_path") or "")
    except Exception as e:
        logger.debug("[TMDB_LOGOS] Company %s: %s", company_id, e)
        return ""


def logo_path_for_slug(slug: str, region: str = "US") -> str:
    """TMDb's logo for a badge slug: a streaming service in the region, then a
    TV network, then a production company with that name. "" when none."""
    slug = str(slug or "").strip().lower()
    if not slug:
        return ""
    key = f"{region}:{slug}"
    if key in _slug_cache:
        return _slug_cache[key]
    from .tmdb_client import _cached_tmdb_get, normalize_provider_name, normalize_studio_name
    from .simposter_assets import _name_to_slug

    def same(name: str, *norms) -> bool:
        return any(f(name) == slug for f in norms)

    path = ""
    for kind in ("movie", "tv"):
        if path:
            break
        try:
            data = _cached_tmdb_get(f"/watch/providers/{kind}", {"watch_region": (region or "US").upper()})
        except Exception:
            continue
        for p in data.get("results") or []:
            if isinstance(p, dict) and p.get("logo_path") and same(str(p.get("provider_name") or ""),
                                                                    normalize_provider_name, _name_to_slug):
                path = str(p["logo_path"])
                break
    if not path:
        for name_key, nid in network_ids().items():
            if _name_to_slug(name_key) == slug or normalize_studio_name(name_key) == slug:
                try:
                    path = str(_cached_tmdb_get(f"/network/{int(nid)}", {}).get("logo_path") or "")
                except Exception:
                    path = ""
                break
    if not path:
        try:
            found = _cached_tmdb_get("/search/company", {"query": slug.replace("-", " ")}).get("results") or []
        except Exception:
            found = []
        match = [c for c in found if isinstance(c, dict) and c.get("logo_path")
                 and same(str(c.get("name") or ""), normalize_studio_name, _name_to_slug)]
        if match:
            path = str(match[0]["logo_path"])
    if len(_slug_cache) > _SLUG_CACHE_MAX:
        _slug_cache.clear()
    _slug_cache[key] = path
    return path
