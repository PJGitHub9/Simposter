"""Fail if the app version disagrees across version.ts, CHANGELOG.md and releaseNotes.ts.

Run from the repo root: python scripts/check_version.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# v1.2.3, or a pre-release such as v2.1.0-beta.1 (X.Y.Z: X major, Y features, Z fixes).
VERSION = r"v\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?"


def first(pattern: str, path: Path) -> str | None:
    m = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    return m.group(1) if m else None


found = {
    "frontend/src/version.ts": first(rf"APP_VERSION\s*=\s*['\"]({VERSION})['\"]", ROOT / "frontend/src/version.ts"),
    "CHANGELOG.md (first ## heading)": first(rf"^##\s+({VERSION})(?:\s|$)", ROOT / "CHANGELOG.md"),
    "frontend/src/releaseNotes.ts (first entry)": first(rf"version:\s*['\"]({VERSION})['\"]", ROOT / "frontend/src/releaseNotes.ts"),
}
for where, v in found.items():
    print(f"{where}: {v}")
if None in found.values() or len(set(found.values())) != 1:
    print("Version mismatch: bump all three together.")
    sys.exit(1)
print("Versions agree.")
