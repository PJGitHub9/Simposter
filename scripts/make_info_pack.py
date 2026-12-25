"""Draws the icons of the "Ratings & info pills" starter overlay and writes its
JSON (backend/starter_overlays/info_pack.json). The icons are Simposter's own
simple drawings, not any service's logo.

Run from the repo root: python scripts/make_info_pack.py
"""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "starter_overlays" / "images" / "info-pack"
SIZE = 96
K = 4  # drawn at 4x, then scaled down for smooth edges
S = SIZE * K

RED = (226, 58, 46, 255)
RED_DARK = (170, 35, 28, 255)
GREEN = (78, 170, 60, 255)
GREEN_DARK = (46, 120, 38, 255)
YELLOW = (250, 204, 72, 255)
CREAM = (255, 240, 190, 255)
WHITE = (255, 255, 255, 255)
TEAL = (1, 180, 200, 255)
GOLD = (245, 190, 40, 255)
GOLD_DARK = (190, 135, 20, 255)


def canvas():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def save(img, name):
    img = img.resize((SIZE, SIZE), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name, optimize=True)


def star_points(cx, cy, r_out, r_in, n=5, rot=-90):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def tomato():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.ellipse([S * .08, S * .18, S * .92, S * .94], fill=RED_DARK)
    d.ellipse([S * .1, S * .17, S * .9, S * .9], fill=RED)
    d.ellipse([S * .22, S * .3, S * .42, S * .45], fill=(255, 130, 110, 200))  # shine
    d.polygon(star_points(S * .5, S * .2, S * .2, S * .07, 5, -90), fill=GREEN)
    d.rectangle([S * .48, S * .04, S * .53, S * .18], fill=GREEN_DARK)
    save(img, "tomato-fresh.png")


def splat():
    img = canvas()
    d = ImageDraw.Draw(img)
    cx, cy = S * .5, S * .52
    pts = []
    for i in range(14):
        a = math.radians(i * 360 / 14)
        r = S * (.36 if i % 2 == 0 else .25)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=GREEN)
    d.ellipse([cx - S * .27, cy - S * .27, cx + S * .27, cy + S * .27], fill=GREEN)
    for (x, y, r) in ((.14, .18, .06), (.86, .2, .05), (.9, .82, .06), (.12, .86, .045)):
        d.ellipse([S * x - S * r, S * y - S * r, S * x + S * r, S * y + S * r], fill=GREEN)
    d.ellipse([cx - S * .12, cy - S * .16, cx - S * .02, cy - S * .06], fill=(150, 215, 120, 255))
    save(img, "tomato-rotten.png")


def bucket(d, box, tilt=False):
    x0, y0, x1, y1 = box
    w = x1 - x0
    top = [(x0, y0), (x1, y0), (x1 - w * .14, y1), (x0 + w * .14, y1)]
    d.polygon(top, fill=WHITE)
    stripes = 5
    for i in range(stripes):
        if i % 2:
            continue
        a, b = i / stripes, (i + 1) / stripes
        tx0, tx1 = x0 + w * a, x0 + w * b
        bx0 = x0 + w * .14 + (w * .72) * a
        bx1 = x0 + w * .14 + (w * .72) * b
        d.polygon([(tx0, y0), (tx1, y0), (bx1, y1), (bx0, y1)], fill=RED)


def puffs(d, centers, r):
    for (x, y) in centers:
        d.ellipse([x - r, y - r, x + r, y + r], fill=CREAM)
        d.ellipse([x - r * .5, y - r * .7, x + r * .2, y - r * .1], fill=YELLOW)


def popcorn_full():
    img = canvas()
    d = ImageDraw.Draw(img)
    puffs(d, [(S * .3, S * .3), (S * .5, S * .22), (S * .7, S * .3), (S * .4, S * .36), (S * .6, S * .36)], S * .14)
    bucket(d, (S * .18, S * .4, S * .82, S * .95))
    save(img, "popcorn-full.png")


def popcorn_spilled():
    img = canvas()
    d = ImageDraw.Draw(img)
    layer = canvas()
    ld = ImageDraw.Draw(layer)
    bucket(ld, (S * .2, S * .3, S * .8, S * .82))
    layer = layer.rotate(-75, resample=Image.BICUBIC, center=(S * .5, S * .55))
    img.alpha_composite(layer, (int(-S * .08), int(S * .05)))
    d = ImageDraw.Draw(img)
    puffs(d, [(S * .74, S * .82), (S * .88, S * .7), (S * .62, S * .9), (S * .86, S * .9)], S * .085)
    save(img, "popcorn-spilled.png")


def star(color, name, dark):
    img = canvas()
    d = ImageDraw.Draw(img)
    d.polygon(star_points(S * .5, S * .54, S * .46, S * .2), fill=dark)
    d.polygon(star_points(S * .5, S * .5, S * .44, S * .19), fill=color)
    save(img, name)


def clock():
    img = canvas()
    d = ImageDraw.Draw(img)
    w = S * .08
    d.ellipse([S * .1, S * .1, S * .9, S * .9], outline=WHITE, width=int(w))
    d.line([(S * .5, S * .5), (S * .5, S * .25)], fill=WHITE, width=int(w))
    d.line([(S * .5, S * .5), (S * .68, S * .6)], fill=WHITE, width=int(w))
    d.ellipse([S * .45, S * .45, S * .55, S * .55], fill=WHITE)
    save(img, "clock.png")


def frame():
    img = canvas()
    d = ImageDraw.Draw(img)
    w = int(S * .08)
    x0, y0, x1, y1 = S * .06, S * .24, S * .94, S * .76
    L = S * .22
    for (px, py, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line([(px, py), (px + dx * L, py)], fill=WHITE, width=w)
        d.line([(px, py), (px, py + dy * L * .7)], fill=WHITE, width=w)
    d.rectangle([S * .3, S * .4, S * .7, S * .6], fill=WHITE)
    save(img, "aspect.png")


def bubble():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([S * .06, S * .14, S * .94, S * .72], radius=S * .14, fill=WHITE)
    d.polygon([(S * .24, S * .7), (S * .44, S * .7), (S * .22, S * .9)], fill=WHITE)
    dark = (30, 30, 30, 255)
    d.rounded_rectangle([S * .18, S * .3, S * .58, S * .38], radius=S * .03, fill=dark)
    d.rounded_rectangle([S * .64, S * .3, S * .82, S * .38], radius=S * .03, fill=dark)
    d.rounded_rectangle([S * .18, S * .48, S * .36, S * .56], radius=S * .03, fill=dark)
    d.rounded_rectangle([S * .42, S * .48, S * .82, S * .56], radius=S * .03, fill=dark)
    save(img, "subtitles.png")


def film():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([S * .14, S * .06, S * .86, S * .94], radius=S * .06, fill=WHITE)
    dark = (30, 30, 30, 255)
    for i in range(5):
        y = S * (.12 + i * .17)
        d.rectangle([S * .19, y, S * .27, y + S * .08], fill=dark)
        d.rectangle([S * .73, y, S * .81, y + S * .08], fill=dark)
    d.rectangle([S * .33, S * .14, S * .67, S * .46], fill=dark)
    d.rectangle([S * .33, S * .54, S * .67, S * .86], fill=dark)
    d.polygon([(S * .44, S * .6), (S * .44, S * .8), (S * .6, S * .7)], fill=WHITE)
    save(img, "credits.png")


def trophy():
    img = canvas()
    d = ImageDraw.Draw(img)
    w = int(S * .07)
    d.arc([S * .08, S * .14, S * .38, S * .5], 90, 270, fill=GOLD, width=w)
    d.arc([S * .62, S * .14, S * .92, S * .5], 270, 90, fill=GOLD, width=w)
    d.chord([S * .2, S * .02, S * .8, S * .66], 0, 180, fill=GOLD)
    d.rectangle([S * .2, S * .1, S * .8, S * .34], fill=GOLD)
    d.rectangle([S * .44, S * .6, S * .56, S * .78], fill=GOLD_DARK)
    d.rounded_rectangle([S * .26, S * .78, S * .74, S * .92], radius=S * .03, fill=GOLD)
    d.polygon(star_points(S * .5, S * .3, S * .12, S * .05), fill=(255, 245, 200, 255))
    save(img, "trophy.png")


# ---------------------------------------------------------------- overlay JSON

PILL = {
    "type": "text_label", "placement": "kometa",
    "font_family": "Arial", "font_weight": "700", "font_size": 40, "font_color": "#FFFFFF",
    "back_color": "#000000B8", "back_radius": 32, "back_padding": 16, "back_height": 70,
    "addon_position": "left", "addon_offset": 12, "addon_scale": 0.5,
}
LEFT = [{"horizontal_align": "left", "vertical_align": "top", "horizontal_offset": 30, "vertical_offset": 30 + i * 86}
        for i in range(4)]
# v2.1.0-beta.6: the info pills sit in the top-right column, clear of the logo,
# which lives in the bottom part of most presets (they covered it bottom-left).
RIGHT = [{"horizontal_align": "right", "vertical_align": "top", "horizontal_offset": 30, "vertical_offset": 30 + i * 86}
         for i in range(5)]
GOOD, OK, BAD = "#5CCB6E", "#F2C14E", "#EE6A5F"


def pill(name, text, image, queue, positions, weight, conditions, **extra):
    el = dict(PILL)
    el.update({"name": name, "text": text, "builtin_image": f"info-pack/{image}", "queue": queue,
               "queue_positions": positions, "weight": weight, "conditions": conditions,
               **positions[0]})
    el.update(extra)
    return el


def scored(name, field, text, image, weight, high, low):
    out = []
    for label, color, cond in (
        ("high", GOOD, [{"field": field, "op": "gte", "value": high}]),
        ("mid", OK, [{"field": field, "op": "gte", "value": low}, {"field": field, "op": "lt", "value": high}]),
        ("low", BAD, [{"field": field, "op": "lt", "value": low}]),
    ):
        out.append(pill(f"{name} ({label})", text, image, "ratings", LEFT, weight, cond,
                        back_line_color=color, back_line_width=4))
    return out


def overlay():
    els = []
    els += scored("IMDb", "imdb_rating", "IMDb {imdb_rating#}", "star-gold.png", 40, 7.5, 6)
    els += scored("TMDb", "tmdb_rating", "TMDb {tmdb_rating%}%", "star-teal.png", 30, 7.5, 6)
    els.append(pill("Rotten Tomatoes (fresh)", "{rt_critic}%", "tomato-fresh.png", "ratings", LEFT, 20,
                    [{"field": "rt_critic_state", "op": "eq", "value": "fresh"}, {"field": "rt_critic", "op": "exists"}]))
    els.append(pill("Rotten Tomatoes (rotten)", "{rt_critic}%", "tomato-rotten.png", "ratings", LEFT, 20,
                    [{"field": "rt_critic_state", "op": "eq", "value": "rotten"}, {"field": "rt_critic", "op": "exists"}]))
    els.append(pill("RT audience (upright)", "{rt_audience}%", "popcorn-full.png", "ratings", LEFT, 10,
                    [{"field": "rt_audience_state", "op": "eq", "value": "upright"}, {"field": "rt_audience", "op": "exists"}]))
    els.append(pill("RT audience (spilled)", "{rt_audience}%", "popcorn-spilled.png", "ratings", LEFT, 10,
                    [{"field": "rt_audience_state", "op": "eq", "value": "spilled"}, {"field": "rt_audience", "op": "exists"}]))
    els.append(pill("Awards", "{awards_text}", "trophy.png", "info", RIGHT, 50,
                    [{"field": "awards_text", "op": "exists"}]))
    els.append(pill("Runtime", "{runtime_text}", "clock.png", "info", RIGHT, 40,
                    [{"field": "runtime", "op": "exists"}]))
    els.append(pill("Aspect ratio", "{aspect_ratio_text}", "aspect.png", "info", RIGHT, 30,
                    [{"field": "aspect_ratio", "op": "exists"}]))
    els.append(pill("Subtitles", "{subtitles}", "subtitles.png", "info", RIGHT, 20,
                    [{"field": "subtitle_language", "op": "exists"}]))
    els.append(pill("Post-credits scene", "{post_credits_text}", "credits.png", "info", RIGHT, 10,
                    [{"field": "post_credits", "op": "in", "value": ["during", "after", "both"]}]))
    return {
        "id": "starter-info-pills",
        "name": "Ratings & info pills",
        "description": ("Rating pills (IMDb, TMDb, Rotten Tomatoes critics and audience) in the top-left corner and "
                        "info pills (awards, runtime, aspect ratio, subtitles, post-credits scene) in the top-right, clear of the logo. "
                        "A pill only shows when its value is known."),
        "notes": ("Simposter's own icons. Where each value comes from (Plex, Jellyfin, Emby, Silo, MDBList, TMDb, "
                  "OMDb) is in the docs: Overlays > Ratings & info pills. Awards come from MDBList, or "
                  "a free OMDb key (Settings > Sources). Delete the layers you don't want; the others move up to fill the gap."),
        "credit": {"author": "Simposter", "url": "https://pjgithub9.github.io/Simposter/"},
        "min_version": "v2.1.0-beta.1",
        "streaming_region": "US",
        "conditions": [],
        "fonts": [],
        "elements": els,
    }


if __name__ == "__main__":
    tomato(); splat(); popcorn_full(); popcorn_spilled()
    star(GOLD, "star-gold.png", GOLD_DARK)
    star(TEAL, "star-teal.png", (0, 120, 140, 255))
    clock(); frame(); bubble(); film(); trophy()
    data = {"version": 1, "overlays": [overlay()]}
    (ROOT / "backend" / "starter_overlays" / "info_pack.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print("wrote", len(list(OUT.glob("*.png"))), "icons and info_pack.json")
