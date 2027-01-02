"""Set up the demo install the way a finished setup wizard leaves it.

    python scripts/docs-screenshots/seed.py         # while run_demo.py is running

Adds the stand-in Plex and Jellyfin, links their libraries into two library
groups, imports the starter presets, scans, and sends a few posters so History
and the grids have something in them. Every value is made up.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("DEMO_URL", "http://localhost:8003")


def call(method: str, path: str, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", "Origin": BASE})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw[:1] in (b"{", b"[") else raw
    except urllib.error.HTTPError as e:
        print(f"  {method} {path} -> {e.code}: {e.read()[:300]!r}")
        raise


def soft(msg, fn):
    """A step the screenshots can do without: report a failure and carry on."""
    step(msg)
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        print(f"  skipped: {e}")


def step(msg):
    print(f"- {msg}", flush=True)


def main():
    step("servers, library groups, wizard done")
    s = call("GET", "/api/ui-settings")
    s["mediaServers"] = [
        {"id": "plex-1", "type": "plex", "name": "Plex", "url": "http://localhost:32400", "token": "demo-plex-token", "enabled": True},
        {"id": "jellyfin-1", "type": "jellyfin", "name": "Jellyfin", "url": "http://localhost:8096", "apiKey": "demo-jellyfin-key", "enabled": True},
    ]
    s["libraryGroups"] = [
        {"id": "group-movies", "name": "Movies", "mediaType": "movie",
         "members": [{"serverId": "plex-1", "libraryId": "1", "libraryName": "Movies"},
                     {"serverId": "jellyfin-1", "libraryId": "jf-lib-movies", "libraryName": "Movies"}]},
        {"id": "group-tv", "name": "TV Shows", "mediaType": "tv",
         "members": [{"serverId": "plex-1", "libraryId": "2", "libraryName": "TV Shows"},
                     {"serverId": "jellyfin-1", "libraryId": "jf-lib-tv", "libraryName": "TV Shows"}]},
    ]
    # The app's own mappings of the Plex libraries, as Settings saves them.
    s["plex"]["libraryMappings"] = [{"id": "1", "title": "Movies", "displayName": "Movies"}]
    s["plex"]["tvShowLibraryMappings"] = [{"id": "2", "title": "TV Shows", "displayName": "TV Shows"}]
    s["arrInstances"] = [
        {"id": "radarr-1", "type": "radarr", "name": "Radarr", "url": "http://localhost:7878", "apiKey": "demo-radarr-key", "enabled": True},
        {"id": "sonarr-1", "type": "sonarr", "name": "Sonarr", "url": "http://localhost:8989", "apiKey": "demo-sonarr-key", "enabled": True},
    ]
    s["onboarding_completed"] = True
    s["v2_tour_completed"] = True
    s["timezone"] = "UTC"
    call("POST", "/api/ui-settings", s)
    version = open(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "version.ts")).read().split("'")[1]
    call("POST", "/api/ui-settings/last-seen-version", {"version": version})

    step("starter presets")
    defaults = call("GET", "/api/presets/default-template?refresh=true")
    call("POST", "/api/presets/import", defaults)

    step("each library's artwork: a design, title cards, one tag rule")
    s = call("GET", "/api/ui-settings")
    for g in s["libraryGroups"]:
        tv = g["mediaType"] == "tv"
        g["arrInstanceId"] = "sonarr-1" if tv else "radarr-1"
        g["posterModeRules"] = [{"source": "arr_tag", "value": "keep-poster", "mode": "leave_alone"}] if not tv else []
        p = g["artPlan"]
        p["poster"].update(templateId="uniformlogo", presetId="simposter-main")
        if tv:
            p["titlecard"].update(auto=True, presetId="simposter-titlecard")
    call("POST", "/api/ui-settings", s)

    def hooks():
        for inst, group in (("radarr-1", "group-movies"), ("sonarr-1", "group-tv")):
            call("POST", f"/api/arr/{inst}/webhooks", {"group_id": group, "simposter_url": "http://simposter:8003"})
    soft("webhooks in the stand-in Radarr and Sonarr", hooks)

    def starters():
        ids = ["starter-quality-corner", "starter-critic-stamp", "starter-library-flags", "starter-show-status-ribbon",
               "starter-episode-info-strip", "starter-episode-rating", "starter-episode-flags"]
        for sid in ids:
            call("POST", f"/api/overlay-starters/{sid}/install")
        call("POST", "/api/presets/add-overlays", {"template_id": "uniformlogo", "preset_id": "simposter-main", "config_ids": ids[:2]})
    soft("ready-made overlays, two of them in the main design", starters)

    step("scan")
    call("POST", "/api/scan-library")
    for _ in range(120):
        time.sleep(2)
        st = call("GET", "/api/scan-progress")
        if isinstance(st, dict) and st.get("state") not in ("running", "starting"):
            break
    print("  scan:", json.dumps(st)[:200])

    soft("posters for six movies (History, grids)", lambda: call("POST", "/api/batch-movies", {
        "rating_keys": [str(1000 + i) for i in range(6)], "template_id": "uniformlogo",
        "preset_id": "simposter-main", "options": {}, "send_to_plex": True,
        "library_id": "1"}, timeout=600))

    soft("posters for two shows", lambda: call("POST", "/api/batch-tv-shows", {
        "rating_keys": ["2000", "2100"], "template_id": "uniformlogo",
        "preset_id": "simposter-main", "options": {}, "send_to_plex": True, "targets": ["jellyfin-1"],
        "send_thumb_art": True, "library_id": "2"}, timeout=600))
    soft("one title waiting for a textless poster", lambda: call("POST", "/api/retry-queue", {
        "rating_key": "1008", "library_id": "1", "template_id": "uniformlogo", "preset_id": "simposter-main",
        "title": "Iron Meridian"}))

    def plans():
        for tmdb, mode in ((990006, "overlay_only"), (990007, "mediux"), (990010, "leave_alone")):
            call("POST", "/api/poster-modes/set", {"group_id": "group-movies", "media_type": "movie",
                                                   "items": [{"tmdb_id": tmdb}], "mode": mode, "wait_for_apply": True})
    soft("three titles with their own poster plan", plans)

    soft("title cards for Harbor Lights", lambda: call("POST", "/api/title-cards/batch", {
        "server_id": "plex-1", "library_id": "2", "action": "design",
        "preset_id": "simposter-titlecard",
        "shows": [{"tmdb_id": 992001, "tvdb_id": 993001, "title": "Harbor Lights"}]}))

    def backup():
        call("POST", "/api/backup/full-copy/start", {"title_cards": True, "kind": "manual"})
        for _ in range(150):
            time.sleep(2)
            st = call("GET", "/api/backup/full-copy/status")
            if isinstance(st, dict) and not st.get("running"):
                break
    soft("a full backup (Backups page)", backup)
    print("Done. Open " + BASE)


if __name__ == "__main__":
    sys.exit(main())
