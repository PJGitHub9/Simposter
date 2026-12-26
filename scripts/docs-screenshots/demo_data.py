"""Made-up titles and artwork for the docs screenshots.

Everything here is fictional: titles, years, ids, people and artwork. Nothing
comes from a real library, a real API or a real person. The artwork is drawn
with Pillow on first use and cached in ./.art/.
"""
from __future__ import annotations

import colorsys
import hashlib
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ART_DIR = Path(os.environ.get("DEMO_ART_DIR", Path(__file__).parent / ".art"))

# tmdb ids start at 990001 so they can't match a real title by accident.
MOVIES = [
    dict(id=990001, title="The Glass Orchard", year=2024, res="4k", codec="hevc", audio="truehd", ch=8, edition=None, hue=0.08),
    dict(id=990002, title="Northbound", year=2023, res="1080", codec="h264", audio="eac3", ch=6, edition=None, hue=0.58),
    dict(id=990003, title="Paper Lanterns", year=2022, res="4k", codec="hevc", audio="dts", ch=8, edition="Director's Cut", hue=0.95),
    dict(id=990004, title="Salt and Static", year=2025, res="1080", codec="hevc", audio="aac", ch=2, edition=None, hue=0.50),
    dict(id=990005, title="The Last Lighthouse", year=2021, res="4k", codec="hevc", audio="truehd", ch=8, edition="Extended", hue=0.62),
    dict(id=990006, title="Copper Sky", year=2024, res="720", codec="h264", audio="ac3", ch=6, edition=None, hue=0.05),
    dict(id=990007, title="Midnight Ferry", year=2020, res="1080", codec="h264", audio="eac3", ch=6, edition=None, hue=0.70),
    dict(id=990008, title="Wildflower Season", year=2023, res="4k", codec="hevc", audio="eac3", ch=6, edition=None, hue=0.28),
    dict(id=990009, title="Iron Meridian", year=2026, res="4k", codec="av1", audio="truehd", ch=8, edition="IMAX", hue=0.12),
    dict(id=990010, title="Quiet Harbor", year=2019, res="1080", codec="h264", audio="aac", ch=2, edition=None, hue=0.45),
    dict(id=990011, title="Starfall Academy", year=2025, res="4k", codec="hevc", audio="eac3", ch=6, edition=None, hue=0.78),
    dict(id=990012, title="The Cartographer", year=2022, res="1080", codec="hevc", audio="dts", ch=6, edition=None, hue=0.15),
]
# A made-up collection holding three of the movies.
COLLECTIONS = [dict(id=991001, title="Lighthouse Trilogy", movies=[990005, 990010, 990007], hue=0.60)]

SHOWS = [
    dict(id=992001, tvdb=993001, title="Harbor Lights", year=2022, res="4k", hue=0.55, seasons=2, episodes=6),
    dict(id=992002, tvdb=993002, title="The Clockmakers", year=2024, res="1080", hue=0.10, seasons=2, episodes=5),
    dict(id=992003, tvdb=993003, title="Field Notes", year=2021, res="1080", hue=0.32, seasons=1, episodes=8),
    dict(id=992004, tvdb=993004, title="Orbit Kitchen", year=2025, res="4k", hue=0.83, seasons=1, episodes=6),
]
EPISODE_WORDS = ["Pilot", "The Long Way Round", "Tidewater", "Small Hours", "Signal Fire", "Paper Boats",
                 "Undertow", "Glass Half Full", "Second Wind", "Homecoming"]


def _rgb(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def _font(size: int, bold: bool = True):
    for name in (["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"] if bold else ["DejaVuSans.ttf"]):
        for d in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF"):
            p = Path(d) / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)


def _scene(w: int, h: int, hue: float, seed: str) -> Image.Image:
    """A soft gradient landscape: sky, a sun, two layers of hills."""
    rnd = int(hashlib.md5(seed.encode()).hexdigest()[:8], 16)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    top, bottom = _rgb(hue, 0.55, 0.30), _rgb(hue + 0.06, 0.65, 0.85)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    sx, sy, sr = w * (0.25 + (rnd % 50) / 100), h * 0.38, min(w, h) * 0.12
    d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=_rgb(hue + 0.12, 0.35, 1.0))
    for layer, (base, amp, val) in enumerate([(0.62, 0.08, 0.35), (0.75, 0.06, 0.18)]):
        pts = [(0, h)]
        for i in range(0, 21):
            x = w * i / 20
            y = h * (base + amp * ((((rnd >> (i % 16)) + i * 7 + layer * 13) % 10) / 10 - 0.5))
            pts.append((x, y))
        pts.append((w, h))
        d.polygon(pts, fill=_rgb(hue + 0.5 * layer, 0.5, val))
    return img.filter(ImageFilter.GaussianBlur(1.2))


def _title_text(img: Image.Image, text: str, y_ratio: float, size_ratio: float, fill=(255, 255, 255)):
    d = ImageDraw.Draw(img)
    w, h = img.size
    size = int(w * size_ratio)
    font = _font(size)
    while d.textlength(text.upper(), font=font) > w * 0.86 and size > 12:
        size -= 4
        font = _font(size)
    tw = d.textlength(text.upper(), font=font)
    d.text(((w - tw) / 2, h * y_ratio), text.upper(), font=font, fill=fill, stroke_width=max(2, size // 18), stroke_fill=(0, 0, 0))


def _path(name: str) -> Path:
    ART_DIR.mkdir(parents=True, exist_ok=True)
    return ART_DIR / name


def art(kind: str, key: str) -> Path:
    """kind: poster, poster-text, backdrop, logo, still, season, square, thumb.
    key: "<tmdb id>" or "<tmdb id>-s<season>" or "<tmdb id>-s<season>e<episode>"."""
    p = _path(f"{kind}-{key}.png" if kind == "logo" else f"{kind}-{key}.jpg")
    if p.exists():
        return p
    base_id = int(key.split("-")[0])
    item = next((x for x in MOVIES + SHOWS + COLLECTIONS if x["id"] == base_id), None)
    hue = item["hue"] if item else 0.5
    title = item["title"] if item else "Demo"
    if kind in ("poster", "poster-text", "season"):
        img = _scene(1000, 1500, hue, key)
        if kind == "poster-text":
            _title_text(img, title, 0.80, 0.09)
        if kind == "season":
            _title_text(img, f"Season {key.split('-s')[1]}", 0.84, 0.07)
    elif kind in ("backdrop", "thumb"):
        img = _scene(1920, 1080, hue + 0.02, key + "b")
        if kind == "thumb":
            _title_text(img, title, 0.70, 0.06)
    elif kind == "still":
        img = _scene(1280, 720, hue + 0.15, key)
    elif kind == "square":
        img = _scene(1000, 1000, hue, key)
        _title_text(img, title, 0.72, 0.08)
    elif kind == "logo":
        font = _font(150)
        tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        tw = int(tmp.textlength(title.upper(), font=font)) + 40
        img = Image.new("RGBA", (tw, 220), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((20, 20), title.upper(), font=font, fill=(255, 255, 255, 255),
                                  stroke_width=6, stroke_fill=_rgb(hue, 0.7, 0.5))
        img.save(p, "PNG")
        return p
    else:
        raise KeyError(kind)
    img.save(p, "JPEG", quality=88)
    return p


def episode_title(show_index: int, season: int, episode: int) -> str:
    return EPISODE_WORDS[(show_index * 3 + season * 2 + episode) % len(EPISODE_WORDS)]


def air_date(show: dict, season: int, episode: int) -> str:
    """Made-up air dates. Orbit Kitchen is on air now (a new episode every
    week, the first two days ago), so its title cards show NEW EPISODE."""
    import datetime as dt
    if show["id"] == 992004:
        return (dt.date.today() - dt.timedelta(days=2) + dt.timedelta(weeks=episode - 1)).isoformat()
    return f"{show['year'] + season - 1}-0{min(season, 9)}-1{episode % 10}"


def episode_type(show: dict, season: int, episode: int) -> str:
    """TMDb's episode_type: the last episode of a season is its finale; Harbor
    Lights' second season breaks halfway (a mid-season finale)."""
    if episode == show["episodes"]:
        return "finale"
    if show["id"] == 992001 and season == 2 and episode == 3:
        return "mid_season"
    return "standard"
