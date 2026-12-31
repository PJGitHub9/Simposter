"""Submit an overlay to simposter-assets (v2.1.1-beta.18).

Packages one of your overlays the way simposter-assets keeps submitted
overlays (v2.1.5), all in one folder named after your GitHub account, so it
can be offered to everyone from Starter overlays:

    starter_overlays/user_submitted/<github-name>/<slug>/overlay.json       the starter (version 1 format)
    starter_overlays/user_submitted/<github-name>/<slug>/preview.jpg        a picture of it
    starter_overlays/user_submitted/<github-name>/<slug>/images/<file>      its uploaded images
    starter_overlays/user_submitted/<github-name>/<slug>/fonts/<file>       fonts the other install can't get itself

The picture is the overlay on a sample picture with example values, on one
of your own titles (preview_rating_key, v2.1.5), or a picture you upload.

Uploaded images become links to where they will live in simposter-assets
(raw.githubusercontent.com/.../main/...), so the starter works once the pull
request is merged. Nothing is sent anywhere: the zip is downloaded, and the
person uploads it on GitHub themselves (simposter-assets' upload page forks
the repository and opens the pull request for them).
"""
import base64
import io
import json
import math
import random
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import database as db
from . import overlay_bundle as ob

REPO = "PJGitHub9/simposter-assets"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
UPLOAD_URL = f"https://github.com/{REPO}/upload/main"
GUIDE_URL = f"https://github.com/{REPO}/blob/main/CONTRIBUTING.md"
GROUPS = ("ratings", "informative", "awards", "network", "spoilers", "third_party", "other")
MAX_DESCRIPTION = 200
MAX_NOTES = 160
MAX_PREVIEW = 3 * 1024 * 1024
# GitHub account names: letters, digits and single dashes, 39 at most.
GITHUB_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
USER_DIR = "starter_overlays/user_submitted"


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s[:60].strip("-") or "overlay"


def _shape(config: Dict[str, Any]) -> str:
    s = str(config.get("shape") or "").lower()
    return s if s in ("card", "thumb") else "poster"


# --------------------------------------------------------------------------
# The preview picture
# --------------------------------------------------------------------------

# Values that make most layers show on the sample picture.
EXAMPLE = {
    "title": "Northbound", "year": "2026", "media_type": "movie", "poster_level": "movie", "tmdb_id": 1,
    "video_resolution": "4k", "resolution": "4k", "video_codec": "hevc", "audio_codec": "truehd", "audio_channels": 8,
    "audio_language": "en", "audio_language_text": "EN", "hdr": "dolby_vision", "hdr_text": "Dolby Vision", "atmos": "yes",
    "imdb_rating": 8.1, "tmdb_rating": 7.9, "rt_critic": 94, "rt_critic_state": "fresh", "rt_audience": 88,
    "rt_audience_state": "upright", "audience_rating": 8.4, "critic_rating": 9.1, "runtime": 132, "runtime_text": "2h 12m",
    "aspect_ratio": 2.39, "aspect_ratio_text": "2.39:1", "subtitle_language": ["en", "fr", "es"], "subtitles": "EN · FR · ES",
    "subtitle_count": 3, "post_credits": "after", "post_credits_text": "After credits", "awards_text": "3 Oscars",
    "oscar_wins": 3, "days_since_added": 3, "days_since_release": 30, "show_status": "continuing",
    "next_air": "Friday", "days_to_next_air": 3, "season_number": 2, "episode": 8, "episode_code": "S02E08",
    "episode_title": "Lanterns", "episode_rating": 8.6, "episode_rating_source": "IMDb", "days_since_air": 3,
    "episode_flag": "Season finale", "network": ["HBO"], "streaming@US": ["1899", "Max"],
}


def _sample_art(size: Tuple[int, int]) -> bytes:
    """A plain made-up picture (dusk sky, hills, a figure) to draw the overlay on."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = size
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    top, bottom = (30, 40, 90), (220, 120, 80)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    d.ellipse([W * .58, H * .14, W * .82, H * .14 + W * .24], fill=(255, 214, 150))
    rnd = random.Random(7)
    for k, col in enumerate([(70, 50, 80), (40, 30, 55), (20, 16, 28)]):
        base = H * (.58 + k * .12)
        pts = [(0, H)] + [(x, base - H * .05 * math.sin(x / (W / 12) + k + rnd.random()) - rnd.random() * H * .02)
                          for x in range(0, W + W // 20, W // 20)] + [(W, H)]
        d.polygon(pts, fill=col)
    cx, fw = W * .47, W * .08
    d.ellipse([cx - fw * .6, H * .52, cx + fw * .6, H * .52 + fw * 1.2], fill=(16, 14, 20))
    d.rounded_rectangle([cx - fw, H * .52 + fw * 1.1, cx + fw, H], int(fw * .5), fill=(16, 14, 20))
    buf = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(1.0)).save(buf, "JPEG", quality=92)
    return buf.getvalue()


def preview_jpeg(config_id: str, rating_key: Optional[str] = None) -> bytes:
    """The overlay drawn on the sample picture with example values, or on one
    of your titles (rating_key, v2.1.5), as a JPEG (400x600 for posters,
    800x450 for title cards and thumb art). KeyError: no such overlay or title;
    LookupError: no picture of the title to draw on."""
    from PIL import Image
    from .overlay_only import render_overlay_only
    config = db.get_overlay_config(config_id)
    if not config:
        raise KeyError(config_id)
    shape = _shape(config)
    if rating_key:
        from . import overlay_try
        return overlay_try.render(config, str(rating_key), (400, 600) if shape == "poster" else (800, 450))
    size, out = ((2000, 1125), (800, 450)) if shape != "poster" else ((2000, 3000), (400, 600))
    meta = dict(EXAMPLE)
    if shape == "card":
        meta.update(media_type="tv", poster_level="episode", episode_rating_key="1")
    elif shape == "thumb":
        meta.update(poster_level="movie")
    img = render_overlay_only(_sample_art(size), {"overlay_config_ids": [config_id], "metadata": meta}, size=size)
    buf = io.BytesIO()
    img.convert("RGB").resize(out, Image.LANCZOS).save(buf, "JPEG", quality=88)
    return buf.getvalue()


# --------------------------------------------------------------------------
# The package
# --------------------------------------------------------------------------

def _file_name(name: str, file_type: Optional[str]) -> str:
    return ob._safe_file_name(name, file_type)


def build_package(config_id: str, form: Dict[str, Any]) -> Tuple[str, bytes, Dict[str, Any]]:
    """(zip name, zip bytes, the starter) for this overlay and the details the
    person typed: description, notes, group, author, author_url, preview (base64 JPEG/PNG, optional)."""
    config = db.get_overlay_config(config_id)
    if not config:
        raise KeyError(config_id)
    description = str(form.get("description") or "").strip()
    notes = str(form.get("notes") or "").strip()
    github = str(form.get("github") or "").strip().lstrip("@")
    if not GITHUB_NAME.match(github):
        raise ValueError("Add your GitHub account name (letters, digits and dashes): your overlay goes in a folder with that name")
    github = github.lower()
    author = str(form.get("author") or "").strip() or github
    if not description:
        raise ValueError("Write a short description")
    if len(description) > MAX_DESCRIPTION:
        raise ValueError(f"Keep the description to {MAX_DESCRIPTION} characters")
    if len(notes) > MAX_NOTES:
        raise ValueError(f"Keep the note to {MAX_NOTES} characters")
    group = str(form.get("group") or "other").lower()
    if group not in GROUPS:
        group = "other"
    author_url = str(form.get("author_url") or "").strip() or f"https://github.com/{github}"
    if author_url and not re.match(r"^https://[^\s]+$", author_url):
        raise ValueError("The link has to start with https://")

    name = str(form.get("name") or config.get("name") or "Overlay").strip()
    key = slug(name)
    sid = f"starter-{github}-{key}"
    folder = f"{USER_DIR}/{github}/{key}"
    files: List[Tuple[str, bytes]] = []

    # Uploaded images -> files in the package and links to where they'll live.
    assets = {a["id"]: a for a in ob.build_bundle([config_id])["assets"]}
    urls: Dict[str, str] = {}
    used: set = set()
    for aid, a in assets.items():
        if not a.get("data"):
            continue
        fname = _file_name(a.get("file_name") or a.get("name") or aid, a.get("file_type"))
        if fname in used:
            fname = f"{slug(aid)}-{fname}"
        used.add(fname)
        path = f"{folder}/images/{fname}"
        files.append((path, base64.b64decode(a["data"])))
        urls[aid] = RAW + path

    elements = []
    for el in config.get("elements") or []:
        el = json.loads(json.dumps(el))
        aid = el.pop("asset_id", None)
        if aid and aid in urls:
            el["url"] = urls[aid]
        badge = el.pop("badge_assets", None)
        if isinstance(badge, dict):
            mapped = {str(v): urls[a] for v, a in badge.items() if a in urls}
            if mapped:
                el["badge_urls"] = {**(el.get("badge_urls") or {}), **mapped}
        elements.append(el)

    # Fonts the other install can't download itself.
    from .share_fonts import font_names_in_elements, shareable_font_files
    fonts = []
    for font in shareable_font_files(font_names_in_elements(elements)):
        path = f"{folder}/fonts/{font.name}"
        files.append((path, font.read_bytes()))
        fonts.append({"file": font.name, "url": RAW + path})

    preview = form.get("preview")
    if preview:
        raw = base64.b64decode(str(preview).split(",", 1)[-1])
        if len(raw) > MAX_PREVIEW:
            raise ValueError("The picture is larger than 3 MB")
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((800, 1200))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        preview_bytes = buf.getvalue()
    else:
        rk = str(form.get("preview_rating_key") or "").strip() or None
        try:
            preview_bytes = preview_jpeg(config_id, rk)
        except (KeyError, LookupError):
            if not rk:
                raise
            preview_bytes = preview_jpeg(config_id)  # that title has no picture: the sample one
    files.append((f"{folder}/preview.jpg", preview_bytes))

    try:
        version = db._detect_app_version() or ""
    except Exception:
        version = ""
    starter: Dict[str, Any] = {"id": sid, "group": group}
    if _shape(config) != "poster":
        starter["shape"] = _shape(config)
    starter.update({
        "preview": f"{folder}/preview.jpg", "name": name, "description": description, "notes": notes,
        "credit": {"author": author, **({"url": author_url} if author_url else {})},
        "min_version": (re.match(r"v\d+\.\d+\.\d+(?:-beta\.\d+)?", version) or [""])[0], "conditions": config.get("conditions") or [],
        "fonts": fonts, "streaming_region": config.get("streaming_region") or "US", "elements": elements,
    })
    if not starter["min_version"]:
        starter.pop("min_version")
    doc = {"version": 1, "overlays": [starter]}
    files.insert(0, (f"{folder}/overlay.json", (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8")))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, data in files:
            zf.writestr(path, data)
    return f"simposter-assets-{github}-{key}.zip", buf.getvalue(), starter
