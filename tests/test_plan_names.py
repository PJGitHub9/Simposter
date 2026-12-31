"""v2.2.0 release 3: one set of poster plan names, shared by the backend and
the screens. The older names (Overlay only, Leave alone, Keep server poster,
MediUX (auto pick)) are gone from what people read."""
import os
import re

import _harness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = {
    "full": "Simposter design",
    "mediux": "MediUX, no overlays",
    "mediux_overlay": "MediUX + overlays",
    "overlay_only": "Server's poster + overlays",
    "leave_alone": "Don't touch",
}
OLD = ["Overlay only", "Leave alone", "Keep server poster", "MediUX (auto pick)", "MediUX, with overlays",
       "Keep the server's poster, add overlays", "Don't touch (keep"]
# Release history keeps the names a release shipped with.
SKIP = {"releaseNotes.ts", "majorReleases.ts"}


def test_backend_maps_are_one():
    from backend import library_list, plan_names, poster_mode
    assert plan_names.MODE_NAMES == NAMES
    assert poster_mode._MODE_NAMES is plan_names.MODE_NAMES
    assert library_list.MODE_LABELS is plan_names.MODE_NAMES


def test_frontend_map_matches():
    src = open(os.path.join(ROOT, "frontend/src/services/posterModes.ts"), encoding="utf-8").read()
    block = src[src.index("export const MODE_LABELS"):]
    block = block[:block.index("}")]
    for mode, name in NAMES.items():
        js = name.replace("'", "\\'")
        assert re.search(rf"{mode}: ['\"]({re.escape(name)}|{re.escape(js)})['\"]", block), (mode, block)


def _strip_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(l for l in text.splitlines() if not l.strip().startswith("//"))


def test_no_old_names_on_screen():
    found = []
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "frontend/src")):
        for f in files:
            if f in SKIP or not f.endswith((".vue", ".ts")):
                continue
            path = os.path.join(dirpath, f)
            text = _strip_comments(open(path, encoding="utf-8").read())
            for old in OLD:
                if old in text:
                    found.append(f"{os.path.relpath(path, ROOT)}: {old}")
    assert not found, "\n".join(found)


if __name__ == "__main__":
    _harness.run([test_backend_maps_are_one, test_frontend_map_matches, test_no_old_names_on_screen])
