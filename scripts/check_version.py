"""Fail if the app version disagrees across version.ts, CHANGELOG.md and releaseNotes.ts.

Run from the repo root: python scripts/check_version.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def first(pattern: str, path: Path) -> str | None:
    m = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    return m.group(1) if m else None


found = {
    "frontend/src/version.ts": first(r"APP_VERSION\s*=\s*['\"](v[\d.]+)['\"]", ROOT / "frontend/src/version.ts"),
    "CHANGELOG.md (first ## heading)": first(r"^##\s+(v[\d.]+)", ROOT / "CHANGELOG.md"),
    "frontend/src/releaseNotes.ts (first entry)": first(r"version:\s*['\"](v[\d.]+)['\"]", ROOT / "frontend/src/releaseNotes.ts"),
}
for where, v in found.items():
    print(f"{where}: {v}")
if None in found.values() or len(set(found.values())) != 1:
    print("Version mismatch: bump all three together.")
    sys.exit(1)
print("Versions agree.")
