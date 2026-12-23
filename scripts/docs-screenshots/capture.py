"""Take the docs screenshots from the demo install.

    python scripts/docs-screenshots/capture.py            # every shot
    python scripts/docs-screenshots/capture.py batch-edit # only shots whose name contains this

Needs run_demo.py running and seed.py run once. Writes 1440x900 PNGs to
scripts/docs-screenshots/out/ (git-ignored) and prints a line per shot. A
shot whose click didn't find its button is still saved, marked CHECK, so
someone can look at it and fix the step below.

Each SHOTS entry: (file name, path, steps, docs page it's for). A step is
"click:<visible text>", "wait:<ms>" or "scroll:<pixels>".
"""
from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("DEMO_URL", "http://localhost:8003")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

SHOTS = [
    # Library pages
    ("movies.png", "/movies", [], "guide/interface.md, README"),
    ("tv-shows.png", "/tv-shows", [], "guide/interface.md"),
    ("title-window.png", "/movies", ["click:The Glass Orchard", "wait:2000"], "guide/title-window.md"),
    ("editor-movie.png", "/movies?edit=1001", ["wait:2500"], "guide/poster-editor.md"),
    ("editor-movie-logo.png", "/movies", ["click:Copper Sky", "wait:1500", "click:Edit logo", "wait:2500"], "guide/artwork.md"),
    ("editor-tv.png", "/tv-shows", ["click:Harbor Lights", "wait:1500", "click:Edit poster", "wait:2500"], "guide/poster-editor.md"),
    ("title-cards.png", "/tv-shows", ["click:Harbor Lights", "wait:1500", "click:Title cards", "wait:2000"], "guide/title-cards.md"),
    ("batch-edit.png", "/movies/batch-edit", ["wait:1500"], "guide/batch-edit.md"),
    ("batch-edit-tv.png", "/tv-shows/batch-edit", ["wait:1500"], "guide/batch-edit.md, guide/title-cards.md"),
    ("collections.png", "/movies/collections", [], "guide/collections.md"),
    ("collection-chooser.png", "/movies/boxsets", [], "guide/collections.md"),
    ("logos.png", "/movies/logos", [], "guide/artwork.md"),
    ("backdrops.png", "/movies/backdrops", [], "guide/artwork.md"),
    ("square-art.png", "/movies/square-art", [], "overlays/other-artwork.md"),
    ("thumb-art.png", "/tv-shows/thumb-art", [], "overlays/other-artwork.md"),
    ("media-mirror.png", "/movies/media-mirror", [], "servers/media-mirror.md"),
    ("poster-import.png", "/movies/poster-import", [], "guide/mediux.md"),
    ("overlay-refresh.png", "/movies/overlay-refresh", [], "overlays/refresh.md"),
    # Other pages
    ("backups.png", "/backup", [], "guide/backups.md"),
    ("backups-restore.png", "/backup", ["click:Restore", "wait:1000"], "guide/backups.md"),
    ("templates-edit.png", "/templates", [], "guide/presets.md"),
    ("overlays.png", "/overlays", [], "overlays/index.md"),
    ("overlay-editor.png", "/overlays", ["click:Edit", "wait:1500"], "overlays/building.md"),
    ("starter-overlays.png", "/overlays", ["click:Starter overlays", "wait:1500"], "overlays/index.md"),
    ("overlays-title-cards.png", "/overlays?kind=card", [], "overlays/other-artwork.md"),
    ("kometa-creator.png", "/overlays", ["click:Kometa", "wait:1500"], "overlays/kometa.md"),
    ("history.png", "/history", [], "guide/history.md"),
    ("poster-api.png", "/poster-api", [], "poster-api.md"),
    ("logs.png", "/logs", [], "guide/logs-and-help.md"),
    ("help.png", "/help", [], "guide/logs-and-help.md"),
    # Settings
    ("settings-general.png", "/settings?tab=general", [], "reference/settings.md"),
    ("settings-media-servers.png", "/settings?tab=media-servers", [], "servers/index.md"),
    ("settings-libraries.png", "/settings?tab=libraries", [], "servers/library-groups.md"),
    ("settings-library-edit.png", "/settings?tab=libraries", ["click:Edit", "wait:1500"], "guide/poster-plans.md"),
    ("settings-ratings.png", "/settings?tab=ratings", [], "overlays/ratings-and-lists.md"),
    ("settings-output.png", "/settings?tab=output", [], "reference/settings.md"),
    ("settings-performance.png", "/settings?tab=performance", [], "reference/settings.md"),
    ("settings-automation.png", "/settings?tab=automation", [], "automation/radarr-sonarr.md, automation/webhooks.md"),
    ("settings-notifications.png", "/settings?tab=notifications", [], "reference/settings.md"),
    ("settings-cleanup.png", "/settings?tab=cleanup", [], "reference/settings.md"),
    ("settings-advanced.png", "/settings?tab=advanced", [], "reference/settings.md"),
]


def run_steps(page, steps) -> list[str]:
    misses = []
    for st in steps:
        kind, _, arg = st.partition(":")
        if kind == "wait":
            page.wait_for_timeout(int(arg))
        elif kind == "scroll":
            page.mouse.wheel(0, int(arg))
            page.wait_for_timeout(400)
        elif kind == "click":
            loc = page.get_by_text(arg, exact=True)
            if loc.count() == 0:
                loc = page.get_by_role("button", name=arg)
            try:
                loc.first.click(timeout=4000)
                page.wait_for_timeout(600)
            except Exception:  # noqa: BLE001
                misses.append(arg)
    return misses


def main(argv):
    only = argv[1] if len(argv) > 1 else ""
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark",
                                  timezone_id="UTC", locale="en-US")
        page = ctx.new_page()
        for name, path, steps, used_by in SHOTS:
            if only and only not in name:
                continue
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(1200)
            misses = run_steps(page, steps)
            page.screenshot(path=os.path.join(OUT, name))
            flag = f"CHECK (didn't find {', '.join(misses)})" if misses else "ok"
            print(f"{name:32} {flag:40} for {used_by}")
        browser.close()


if __name__ == "__main__":
    main(sys.argv)
