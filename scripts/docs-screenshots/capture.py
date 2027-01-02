"""Take the docs screenshots from the demo install.

    python scripts/docs-screenshots/capture.py            # every shot
    python scripts/docs-screenshots/capture.py batch-edit # only shots whose name contains this

Needs run_demo.py running and seed.py run once. Writes PNGs (1440x900 at 1.25,
so 1800x1125) to scripts/docs-screenshots/out/ (git-ignored) and prints a line
per shot. A shot whose step didn't find its button is still saved, marked
CHECK, so someone can look at it and fix the step below.

DEMO_BROWSER is the path of a Chromium to use in place of Playwright's own.

Each SHOTS entry: (file name, path, steps, docs page it's for). Steps:
"click:<text>" a button, tab or other text with exactly that name
"click2:<text>" the same, but the second one on the page
"css:<selector>" click the first match
"wait:<ms>", "scroll:<pixels>", "only:<selector>" (last: a picture of just that part)

The numbered dots of the picture tours (docs/guide/interface.md and
poster-editor.md) are placed in percent. PINS names what each dot points at, and
the run prints where that is now, so a dot can be moved after the UI changes.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import sync_playwright

BASE = os.environ.get("DEMO_URL", "http://localhost:8003")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
MOVIE = "/movies?library=1&title=1000"
SHOW = "/tv-shows?library=2&title=2000"

SHOTS = [
    # Library pages
    ("home.png", "/", ["wait:2500"], "index.md, guide/interface.md"),
    ("movies.png", "/movies", ["wait:2000"], "guide/interface.md, README"),
    ("movies-select.png", "/movies", ["click:Select", "click:The Glass Orchard", "click:Northbound", "click:Copper Sky"], "guide/interface.md"),
    ("movies-list.png", "/movies", ["click:List", "css:text=More columns", "css:tbody tr:nth-child(2) button:text-is('Plan')"], "guide/interface.md"),
    ("title-window.png", MOVIE, ["wait:3500"], "guide/interface.md"),
    ("title-tv.png", SHOW, ["wait:3500"], "guide/interface.md"),
    ("title-backdrop.png", MOVIE, ["click:Backdrop"], "guide/interface.md"),
    ("title-cards.png", SHOW, ["click:Title cards", "wait:2500"], "guide/title-cards.md"),
    ("editor-movie.png", MOVIE, ["click:Open in designer", "wait:5000"], "guide/poster-editor.md"),
    ("editor-movie-logo.png", MOVIE, ["click:Open in designer", "wait:4000", "click:Logo", "wait:1200"], "guide/poster-editor.md"),
    ("editor-tv.png", SHOW, ["click:Open in designer", "wait:5000"], "guide/poster-editor.md"),
    ("batch-edit.png", "/movies/batch-edit", ["css:.select-preset, select:has(option:text-is('Select a design...'))", "click:Select all 12", "wait:1500"], "guide/batch-edit.md"),
    ("batch-edit-tv.png", "/tv-shows/batch-edit", ["css:button:has-text('Title cards')", "wait:1500"], "guide/batch-edit.md, guide/title-cards.md"),
    ("collections.png", "/movies/collections", [], "guide/artwork.md"),
    ("collection-type.png", "/movies/collections", ["click:Lighthouse Trilogy"], "guide/artwork.md"),
    ("kometa-collection.png", "/movies/collections", ["click:Lighthouse Trilogy", "click2:Use", "wait:2500"], "guide/artwork.md"),
    ("boxsets.png", "/movies/boxsets", [], "guide/mediux.md"),
    ("logos.png", "/movies/logos", [], "guide/artwork.md"),
    ("backdrops.png", "/movies/backdrops", [], "guide/artwork.md"),
    ("square-art.png", "/movies/square-art", [], "guide/artwork.md"),
    ("thumb-art.png", "/tv-shows/thumb-art", [], "overlays/other-artwork.md"),
    ("media-mirror.png", "/movies/media-mirror", [], "servers/index.md, guide/history.md"),
    ("poster-import.png", "/movies/poster-import", [], "guide/history.md"),
    ("overlay-refresh.png", "/movies/overlay-refresh", [], "overlays/other-artwork.md, guide/history.md"),
    ("backups.png", "/backup", [], "guide/history.md"),
    # Designs and overlays
    ("templates-edit.png", "/designs", ["wait:1500"], "guide/presets.md"),
    ("starter-designs.png", "/designs/starters?for=designs", ["wait:1500"], "guide/presets.md"),
    ("overlays.png", "/overlays", ["wait:1200"], "overlays/index.md"),
    ("overlay-editor.png", "/overlays", ["click:Edit", "wait:2500"], "overlays/index.md"),
    ("starter-overlays.png", "/designs/starters?for=overlays", ["wait:2500", "click:Awards", "wait:1500"], "overlays/index.md"),
    ("overlays-title-cards.png", "/overlays?kind=card", [], "overlays/other-artwork.md"),
    ("kometa-import.png", "/overlays", ["click:Import", "css:text=Kometa overlay files"], "overlays/kometa.md"),
    # History, System, Logs, Help
    ("history.png", "/history", [], "guide/history.md"),
    ("retry-queue.png", "/history", ["css:button:has-text('Waiting for art')"], "guide/history.md"),
    ("system.png", "/system", ["wait:1500"], "guide/history.md"),
    ("system-tasks.png", "/system/tasks", ["wait:1000"], "guide/interface.md"),
    ("system-backups.png", "/system/backups", ["wait:1000"], "guide/history.md"),
    ("settings-cleanup.png", "/system/storage", ["wait:1500"], "reference/settings.md"),
    ("poster-api.png", "/poster-api", [], "poster-api.md"),
    ("logs.png", "/logs", [], "guide/interface.md"),
    ("help.png", "/help", [], "guide/interface.md"),
    # Settings
    ("settings-media-servers.png", "/settings?tab=media-servers", ["wait:1500"], "servers/index.md, reference/settings.md"),
    ("silo.png", "/settings?tab=media-servers", ["click:+ Silo", "wait:800"], "servers/index.md"),
    ("settings-libraries.png", "/settings?tab=libraries", [], "servers/index.md, reference/settings.md"),
    ("settings-library-edit.png", "/settings?tab=libraries", ["click:Edit", "wait:1500"], "guide/poster-plans.md, servers/index.md"),
    ("settings-library-artwork.png", "/settings?tab=libraries", ["click:Edit", "wait:1500", "only:[data-card='3. Artwork']"], "guide/poster-plans.md"),
    ("settings-sources.png", "/settings?tab=sources", [], "reference/settings.md"),
    ("settings-automation.png", "/settings?tab=automation", ["click:Show advanced"], "automation/webhooks.md, reference/settings.md"),
    ("settings-overlay-data.png", "/settings?tab=overlay-data", [], "overlays/ratings-and-lists.md, reference/settings.md"),
    ("settings-output.png", "/settings?tab=output", [], "reference/settings.md"),
    ("settings-notifications.png", "/settings?tab=notifications", ["click:Send notifications to a Discord channel"], "reference/settings.md"),
    ("settings-general.png", "/settings?tab=general", [], "reference/settings.md"),
    ("settings-security.png", "/settings?tab=security", [], "reference/security.md"),
    ("v2-tour.png", "/settings?tab=general", ["click:Run the v2 tour", "wait:1500"], "getting-started/install.md"),
]

# {picture: [(dot, selector)]}: the middle of the first match, in percent.
PINS: dict[str, list[tuple[int, str]]] = {
    "movies.png": [(1, "header >> text=/^v\\d/"), (2, "input[placeholder^='Search for']"), (3, "nav >> text=Movies"),
                   (4, "nav >> text=Designs"), (5, "nav >> text=System"), (6, "text=/^MediUX import$/"),
                   (7, "text=Library settings"), (8, "button:text-is('Filters')"), (9, "button:text-is('Select')"),
                   (10, "text=The Glass Orchard")],
    "title-window.png": [(1, "text=Next ›"), (2, "button:text-is('Open in designer')"), (3, "button:text-is('Send poster now')"),
                         (4, "[role=tab]:text-is('Square art')"), (5, "button:text-is('Jellyfin') >> nth=0"),
                         (7, "text=All pieces, and what decides them"), (8, "text=What your overlays see")],
    "editor-movie.png": [(2, "button:text-is('Text')"), (3, "text=/^View all posters/"),
                         (4, "text=Top fade"), (5, "text=Labels to remove on send"), (6, "button:has-text('Boxes')"), (7, "text=Up to date"),
                         (8, "text=On your server now"), (9, "text=Plan: Simposter design"), (11, "button:has-text('Send to Media Server')")],
}

# The docs are for the release: no test branch, no beta number, no "done" toasts.
TIDY_CSS = ".activity, .operation-toast { display: none !important } *, *::before { caret-color: transparent !important }"
TIDY_JS = """() => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n
  while ((n = w.nextNode())) if (/v\\d+\\.\\d+\\.\\d+-beta/.test(n.data)) n.data = n.data.replace(/-beta\\.\\d+/g, '') }"""


def run_steps(page, steps) -> list[str]:
    misses = []
    for st in steps:
        kind, _, arg = st.partition(":")
        try:
            if kind == "wait":
                page.wait_for_timeout(int(arg))
            elif kind == "scroll":
                page.mouse.wheel(0, int(arg))
                page.wait_for_timeout(400)
            elif kind == "only":
                page.locator(arg).first.wait_for(timeout=4000)
            elif kind == "css":
                page.locator(arg).first.click(timeout=4000)
                page.wait_for_timeout(800)
            else:
                for loc in (page.get_by_role("button", name=arg, exact=True), page.get_by_role("tab", name=arg, exact=True),
                            page.get_by_text(arg, exact=True), page.get_by_label(arg)):
                    if loc.count():
                        break
                (loc.nth(1) if kind == "click2" else loc.first).click(timeout=4000)
                page.wait_for_timeout(1200)
        except Exception:  # noqa: BLE001
            misses.append(st)
    return misses


def take(shots) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("DEMO_BROWSER") or None)
        for name, path, steps, used_by in shots:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.25, color_scheme="dark",
                                      timezone_id="UTC", locale="en-US")
            page = ctx.new_page()
            page.goto(BASE + path, wait_until="domcontentloaded")
            page.add_style_tag(content=TIDY_CSS)
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:  # noqa: BLE001  a page that keeps polling
                pass
            page.wait_for_timeout(1500)
            misses = run_steps(page, steps)
            page.mouse.move(2, 2)
            page.evaluate(TIDY_JS)
            page.wait_for_timeout(200)
            only = next((s[5:] for s in steps if s.startswith("only:") and s not in misses), None)
            (page.locator(only).first if only else page).screenshot(path=os.path.join(OUT, name))
            flag = f"CHECK (didn't find {', '.join(misses)})" if misses else "ok"
            print(f"{name:32} {flag:40} for {used_by}", flush=True)
            for n, sel in PINS.get(name, []):
                box = page.locator(sel).first.bounding_box() if page.locator(sel).count() else None
                print(f"    dot {n}: " + (f"--x:{(box['x'] + box['width'] / 2) / 14.4:.1f}%;--y:{(box['y'] + box['height'] / 2) / 9:.1f}%" if box else f"CHECK, no {sel}"))
            ctx.close()
        browser.close()


def main(argv):
    only = argv[1] if len(argv) > 1 else ""
    os.makedirs(OUT, exist_ok=True)
    todo = [s for s in SHOTS if only in s[0]]
    with ThreadPoolExecutor(4) as pool:  # four browsers at a time
        list(pool.map(take, [todo[i::4] for i in range(4)]))


if __name__ == "__main__":
    main(sys.argv)
