"""Starter overlays: ready-made overlays a user can add from the Overlay Manager.

The list comes from the simposter-assets repo (starter_overlays/index.json and
the files it names), so a new or updated starter only needs a push there. The
last good copy is kept in config/cache/starter_overlays/; the files bundled in
backend/starter_overlays/ are the fallback when neither is available. A remote
starter replaces a bundled one with the same id.

Images and fonts aren't shipped: their layers link to the creator's files
(pinned to a commit), downloaded into the user's image library / config/fonts
when the overlay is added, the same way a Kometa import downloads linked
images (Quirk #164).

A starter may set "min_version" (e.g. "v1.8.40") when it uses something older
Simposter versions can't draw; older installs list it but can't add it.

v2.1.5: overlays people submit live in their own folders,
starter_overlays/user_submitted/<github-name>/<overlay>/overlay.json, listed
under index.json's "user_submitted" ({"path", "author"}). They show in their
own Community group, with the author's name.
"""
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException

from .. import database as db
from ..config import logger, settings
from .kometa_import import _AssetSaver, _font_dir, download_remote_image, _remote_cache

router = APIRouter()

_STARTER_DIR = Path(__file__).resolve().parent.parent / "starter_overlays"
_REMOTE_BASE = "https://raw.githubusercontent.com/PJGitHub9/simposter-assets/main/starter_overlays/"
_REMOTE_MAX_AGE = 600          # re-check simposter-assets at most every 10 minutes
_MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_FONT_BYTES = 10 * 1024 * 1024
_SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.json$")
# v2.1.5: a submitted overlay's file, relative to starter_overlays/.
_USER_FILE = re.compile(r"^user_submitted/([a-z0-9](?:[a-z0-9-]{0,38}))/([a-z0-9][a-z0-9-]{0,59})/overlay\.json$")
COMMUNITY = "community"


def _user_entries(index: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(path, author) of each submitted overlay index.json lists, safe paths only."""
    out = []
    for e in index.get("user_submitted") or []:
        if not isinstance(e, dict):
            continue
        path = str(e.get("path") or "")
        m = _USER_FILE.match(path)
        if m:
            out.append((path, str(e.get("author") or m.group(1))))
    return out


def _disk_name(path: str) -> str:
    """Where a submitted overlay's file is kept in the cache folder."""
    m = _USER_FILE.match(path)
    return f"user--{m.group(1)}--{m.group(2)}.json" if m else ""


def _community(overlays: List[Dict[str, Any]], author: str) -> List[Dict[str, Any]]:
    for o in overlays:
        o["_community"] = author
    return overlays

_lock = threading.Lock()
_remote: Optional[List[Dict[str, Any]]] = None
_remote_checked = 0.0


def _cache_dir() -> Path:
    d = Path(settings.CONFIG_DIR) / "cache" / "starter_overlays"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _overlays_in(text: str, source: str) -> List[Dict[str, Any]]:
    data = json.loads(text)
    out = []
    for o in data.get("overlays", []):
        if isinstance(o, dict) and o.get("id"):
            out.append({**o, "_source": source})
    return out


def _fetch(name: str) -> str:
    import requests
    from ..config import EXTERNAL_IMAGE_FETCH_HEADERS
    r = requests.get(_REMOTE_BASE + name, headers=EXTERNAL_IMAGE_FETCH_HEADERS, timeout=10)
    r.raise_for_status()
    if len(r.content) > _MAX_FILE_BYTES:
        raise ValueError(f"{name} is larger than 2 MB")
    return r.text


def _read_disk_copy() -> Optional[List[Dict[str, Any]]]:
    d = _cache_dir()
    index = d / "index.json"
    if not index.exists():
        return None
    out: List[Dict[str, Any]] = []
    try:
        idx = json.loads(index.read_text(encoding="utf-8"))
        for name in idx.get("files", []):
            f = d / str(name)
            if _SAFE_FILE.match(str(name)) and f.exists():
                out += _overlays_in(f.read_text(encoding="utf-8"), "simposter-assets")
        for path, author in _user_entries(idx):
            f = d / _disk_name(path)
            if f.exists():
                out += _community(_overlays_in(f.read_text(encoding="utf-8"), "simposter-assets"), author)
        return out
    except Exception:
        return None


def _remote_starters(refresh: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Starters from simposter-assets: fetched at most every 10 minutes, else
    the last good copy on disk. None when there has never been one."""
    global _remote, _remote_checked
    with _lock:
        now = time.time()
        if _remote is None:
            _remote = _read_disk_copy()
        if refresh or now - _remote_checked > _REMOTE_MAX_AGE:
            _remote_checked = now
            try:
                index_text = _fetch("index.json")
                index = json.loads(index_text)
                names = [str(n) for n in index.get("files", []) if _SAFE_FILE.match(str(n)) and str(n) != "index.json"]
                files = {n: _fetch(n) for n in names}
                overlays: List[Dict[str, Any]] = []
                for n, text in files.items():
                    overlays += _overlays_in(text, "simposter-assets")
                # v2.1.5: submitted overlays. One that can't be read is skipped,
                # never the whole list.
                for path, author in _user_entries(index):
                    try:
                        text = _fetch(path)
                        got = _community(_overlays_in(text, "simposter-assets"), author)
                    except Exception as e:
                        logger.debug("[STARTERS] Skipped %s: %s", path, e)
                        continue
                    overlays += got
                    files[_disk_name(path)] = text
                d = _cache_dir()
                for old in d.glob("*.json"):
                    if old.name != "index.json" and old.name not in files:
                        old.unlink(missing_ok=True)
                for n, text in files.items():
                    (d / n).write_text(text, encoding="utf-8")
                (d / "index.json").write_text(index_text, encoding="utf-8")
                _remote = overlays
            except Exception as e:
                logger.debug("[STARTERS] Couldn't fetch starter overlays from simposter-assets: %s", e)
        return _remote


def _bundled_starters() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for path in sorted(_STARTER_DIR.glob("*.json")):
        try:
            out += _overlays_in(path.read_text(encoding="utf-8"), "built-in")
        except Exception as e:
            logger.warning("[STARTERS] Couldn't read %s: %s", path.name, e)
    return out


def _load_starters(refresh: bool = False) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {s["id"]: s for s in _bundled_starters()}
    remote = _remote_starters(refresh) or []
    for s in remote:
        if not s.get("_community"):
            by_id[s["id"]] = s
    for s in remote:  # v2.1.5: a submitted overlay never takes an official one's place
        if s.get("_community") and s["id"] not in by_id:
            by_id[s["id"]] = s
    return list(by_id.values())


def _version_block(starter: Dict[str, Any]) -> Optional[str]:
    """The version a starter needs when this install is older, else None."""
    needed = str(starter.get("min_version") or "").strip()
    if not needed:
        return None
    from .version_info import parse_version
    current = db.get_app_version()
    if current == "unknown":
        return None
    return needed if parse_version(needed) > parse_version(current) else None


def _find(starter_id: str) -> Dict[str, Any]:
    starter = next((s for s in _load_starters() if s["id"] == starter_id), None)
    if not starter:
        raise HTTPException(404, "No such starter overlay")
    return starter


from ..simposter_assets import asset_url  # noqa: E402


# v2.1.1-beta.7: groups in the Starter overlays window. A starter names its
# group with "group" (one of STARTER_GROUPS' ids); these are the groups of the
# starters that shipped before that key existed.
STARTER_GROUPS = [
    ("ratings", "Ratings"),
    ("informative", "Informative"),
    ("awards", "Awards"),
    ("network", "Networks & streaming"),
    ("spoilers", "Spoilers"),
    ("third_party", "Needs another app"),
    ("other", "Other"),
    (COMMUNITY, "Community"),
]
_KNOWN_GROUPS = {
    "starter-jmxd-audience-rating": "ratings", "starter-critic-stamp": "ratings", "starter-info-pills": "ratings",
    "starter-jmxd-media-info": "informative", "starter-spec-strip": "informative", "starter-library-flags": "informative",
    "starter-award-banner": "awards", "starter-awards-season-oscars": "awards",
    "starter-awards-season-golden-globes": "awards", "starter-awards-season-emmys": "awards",
    "starter-spoiler-blur-user": "spoilers", "starter-spoiler-blur-label": "spoilers",
    "starter-maintainerr-leaving-soon": "third_party",
}


def starter_group(starter: Dict[str, Any]) -> str:
    if starter.get("_community"):
        return COMMUNITY  # v2.1.5: submitted by someone, in their own group
    ids = {g for g, _ in STARTER_GROUPS} - {COMMUNITY}
    g = str(starter.get("group") or "").strip().lower()
    return g if g in ids else _KNOWN_GROUPS.get(starter.get("id"), "other")


def starter_shape(starter: Dict[str, Any]) -> str:
    """What the starter is drawn on: poster, card (title cards) or thumb (thumb art)."""
    shape = str(starter.get("shape") or "").strip().lower()
    return shape if shape in ("card", "thumb") else "poster"


# v2.1.2: "Update available". Each install records a fingerprint of the
# starter as published (table starter_installs); when the published
# starter's fingerprint differs, its Replace becomes Update. Starters added
# before v2.1.2 have no fingerprint: their saved copy is compared with the
# starter instead (image ids and links aside), and the fingerprint is recorded
# when they match.
_FP_KEYS = ("name", "elements", "conditions", "notes", "shape", "streaming_region", "fonts")
_IMAGE_KEYS = ("asset_id", "url", "builtin_image")


def starter_fingerprint(starter: Dict[str, Any]) -> str:
    import hashlib
    body = {k: starter.get(k) for k in _FP_KEYS}
    return hashlib.sha1(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


_FP_TABLE = ("CREATE TABLE IF NOT EXISTS starter_installs (starter_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, "
             "updated_at TEXT DEFAULT CURRENT_TIMESTAMP)")


def _stored_fp(starter_id: str) -> Optional[str]:
    with db.get_db() as conn:
        conn.execute(_FP_TABLE)
        row = conn.execute("SELECT fingerprint FROM starter_installs WHERE starter_id = ?", (starter_id,)).fetchone()
    return row[0] if row else None


def _store_fp(starter_id: str, fp: str) -> None:
    with db.get_db() as conn:
        conn.execute(_FP_TABLE)
        conn.execute("INSERT INTO starter_installs (starter_id, fingerprint) VALUES (?, ?) ON CONFLICT(starter_id) "
                     "DO UPDATE SET fingerprint = excluded.fingerprint, updated_at = CURRENT_TIMESTAMP", (starter_id, fp))


def _same_as_installed(starter: Dict[str, Any], cfg: Dict[str, Any]) -> bool:
    """A saved copy (from before fingerprints) matches the published starter,
    leaving out the image ids and links that installing fills in."""
    def els(items: Any) -> List[Dict[str, Any]]:
        return [{k: v for k, v in e.items() if k not in _IMAGE_KEYS and v is not None}
                for e in (items or []) if isinstance(e, dict)]
    return (els(starter.get("elements")) == els(cfg.get("elements"))
            and (starter.get("conditions") or []) == (cfg.get("conditions") or []))


def update_available(starter: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> bool:
    """Is the published starter newer than the copy this install added?"""
    if cfg is None:
        cfg = db.get_overlay_config(starter["id"])
    if not cfg:
        return False
    fp = starter_fingerprint(starter)
    try:
        stored = _stored_fp(starter["id"])
    except Exception:
        stored = None
    if stored:
        return stored != fp
    if _same_as_installed(starter, cfg):
        try:
            _store_fp(starter["id"], fp)
        except Exception:
            pass
        return False
    return True


@router.get("/overlay-starters")
def api_list_starters(refresh: bool = False):
    items = []
    for s in _load_starters(refresh):
        cfg = db.get_overlay_config(s["id"])
        items.append({
            "id": s["id"],
            "name": s.get("name") or s["id"],
            # Starter files are shared with older versions, whose Settings had other names.
            "description": re.sub(r"Settings(?: →| >|,) (?:Ratings & Lists|General|Sources)", "Settings, Overlay data", s.get("description") or ""),
            "credit": s.get("credit") or {},
            "layers": len(s.get("elements") or []),
            "installed": cfg is not None,
            "update_available": update_available(s, cfg) if cfg else False,
            "needs_version": _version_block(s),
            "source": s.get("_source"),
            "preview_url": asset_url(s.get("preview")),
            "group": starter_group(s),
            "shape": starter_shape(s),
            # Does nothing until a person is picked in its Watched by rule.
            "needs_person": '"Pick a person"' in json.dumps([s.get("conditions"), s.get("elements")]),
            # v2.1.5: who submitted it (simposter-assets' user_submitted folders).
            "community_author": s.get("_community") or None,
        })
    items.sort(key=lambda i: i["name"].lower())
    return {"starters": items, "groups": [{"id": g, "name": n} for g, n in STARTER_GROUPS]}


_IMAGES_DIR = _STARTER_DIR / "images"


def _builtin_image(name: str) -> Optional[bytes]:
    """Bytes of an image shipped in backend/starter_overlays/images, or None.
    Only plain relative names inside that folder."""
    try:
        path = (_IMAGES_DIR / name).resolve()
        if _IMAGES_DIR.resolve() not in path.parents or path.suffix.lower() not in (".png", ".webp"):
            return None
        return path.read_bytes() if path.is_file() else None
    except Exception:
        return None


def _download_font(font: Dict[str, Any]) -> Optional[str]:
    """Fetch a font the overlay uses into config/fonts unless it's already there."""
    name = Path(str(font.get("file") or "")).name
    url = str(font.get("url") or "")
    if not name or not url or Path(name).suffix.lower() not in (".ttf", ".otf"):
        return None
    target = _font_dir() / name
    if target.exists():
        return name
    try:
        from ..middleware.validation import safe_get
        from ..config import EXTERNAL_IMAGE_FETCH_HEADERS
        r = safe_get(url, strict=True, headers=EXTERNAL_IMAGE_FETCH_HEADERS, timeout=30, stream=True)
        r.raise_for_status()
        content = r.raw.read(_MAX_FONT_BYTES + 1, decode_content=True)
        if len(content) > _MAX_FONT_BYTES:
            raise ValueError("larger than 10 MB")
        from PIL import ImageFont
        import io
        ImageFont.truetype(io.BytesIO(content), 20)  # a real font, or this raises
        target.write_bytes(content)
        return name
    except Exception as e:
        logger.warning("[STARTERS] Couldn't download font %s: %s", name, e)
        return None


@router.post("/overlay-starters/{starter_id}/install")
def api_install_starter(starter_id: str, replace: bool = False):
    """Add a starter overlay: download its images and fonts, then save it under
    the starter's id. Already added: 409 unless replace=true, which overwrites
    it with the shipped version (layers, notes and whole-overlay rules; local
    edits are lost). Overwritten in place, not deleted and re-added: deleting
    an overlay unticks it from every preset that uses it."""
    starter = _find(starter_id)
    needed = _version_block(starter)
    if needed:
        raise HTTPException(409, f"This starter overlay needs Simposter {needed} or newer")
    existing = db.get_overlay_config(starter_id)
    if existing and not replace:
        raise HTTPException(409, "This starter overlay is already added")

    _remote_cache.clear()
    saver = _AssetSaver(dry_run=False)
    elements: List[Dict[str, Any]] = []
    missing: List[str] = []
    for el in starter.get("elements") or []:
        el = dict(el)
        builtin = el.pop("builtin_image", None)
        if builtin and not el.get("asset_id"):
            # An image shipped with Simposter (backend/starter_overlays/images/).
            content = _builtin_image(str(builtin))
            asset_id = saver.save(Path(str(builtin)).name, content) if content else None
            if asset_id:
                el["asset_id"] = asset_id
            elif not el.get("url"):
                # With a url (simposter-assets' own copy) the download below
                # decides whether the image is missing.
                missing.append(Path(str(builtin)).name)
        url = el.get("url")
        if url and not el.get("asset_id"):
            got = download_remote_image(url)
            asset_id = saver.save(got[0], got[1]) if got else None
            if asset_id:
                el["asset_id"] = asset_id
            else:
                missing.append(url.rsplit("/", 1)[-1])
        elements.append(el)
    fonts = [f for f in (_download_font(f) for f in starter.get("fonts") or []) if f]

    db.save_overlay_config(
        starter_id, starter.get("name") or starter_id, elements, starter.get("streaming_region") or "US",
        conditions=starter.get("conditions") or [],
        notes=starter.get("notes") or "",
        shape=starter.get("shape") or None,
    )
    try:  # v2.1.2: which version was added, for "Update available"
        _store_fp(starter_id, starter_fingerprint(starter))
    except Exception:
        pass
    logger.info("[STARTERS] Added '%s': %d image(s) downloaded, %d reused, %d missing, fonts %s",
                starter.get("name"), saver.saved, saver.reused, len(missing), fonts or "none")
    return {"status": "ok", "config_id": starter_id, "images": saver.saved + saver.reused,
            "missing": missing, "fonts": fonts}


@router.get("/overlay-try/titles")
def api_try_titles(q: str = "", kind: str = ""):
    """v2.1.5: titles from your libraries to draw an overlay on (title search)."""
    from .. import overlay_try
    if len(q.strip()) < 1:
        return {"titles": []}
    return {"titles": overlay_try.search_titles(q, kind)}


@router.get("/overlay-starters/{starter_id}/try")
def api_try_starter(starter_id: str, rating_key: str):
    """v2.1.5: the starter drawn on one of your titles, with its own values,
    before you add it. Its images come from their links; its fonts are
    downloaded as when it's added."""
    from fastapi.responses import Response
    from .. import overlay_try
    starter = _find(starter_id)
    for f in starter.get("fonts") or []:
        _download_font(f)
    try:
        data = overlay_try.render(starter, rating_key)
    except KeyError:
        raise HTTPException(404, "That title isn't in your libraries")
    except LookupError as e:
        raise HTTPException(404, f"No picture of that title to draw on ({e})")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@router.post("/overlay-starters/{starter_id}/keep")
def api_keep_starter(starter_id: str):
    """v2.1.2: "Keep mine": stop offering the update for the starter as it is
    published now (a later change to it is offered again)."""
    starter = _find(starter_id)
    if not db.get_overlay_config(starter_id):
        raise HTTPException(404, "This starter overlay isn't added")
    _store_fp(starter_id, starter_fingerprint(starter))
    return {"status": "ok"}


@router.get("/overlay-check")
def api_overlay_check(ids: str, rating_key: str = ""):
    """v2.3.0-beta.12: which of these overlays draw nothing on this title, and
    which cover each other. An overlay not added yet is read from its starter.
    Without a title, the newest one is used. Read only."""
    from .. import overlay_spots
    configs = []
    for i in dict.fromkeys(x.strip() for x in ids.split(",") if x.strip()):
        cfg = db.get_overlay_config(i)
        if not cfg:
            cfg = next((s for s in _load_starters() if s["id"] == i), None)
            for f in (cfg or {}).get("fonts") or []:
                _download_font(f)
        if cfg:
            configs.append({**cfg, "id": i})
    key = rating_key or overlay_spots.newest_title()
    if not configs or not key:
        return {"title": "", "nothing": [], "overlaps": []}
    try:
        return overlay_spots.check(configs[:20], key)
    except KeyError:
        raise HTTPException(404, "That title isn't in your libraries")
