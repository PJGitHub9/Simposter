"""v2.1.0-beta.1: pre-release versions (v2.1.0-beta.1) sort before their release
everywhere versions are compared, and the CI version check accepts them."""
import subprocess
import sys
from pathlib import Path

import _harness
from backend.api.version_info import parse_version
from backend.api.ui_settings import _version_tuple, set_last_seen_version
from backend import database as db

ROOT = Path(__file__).resolve().parents[1]


def test_order():
    order = ["v1.9.180", "v2.0.0", "v2.0.2", "v2.1.0-beta.1", "v2.1.0-beta.2", "v2.1.0-beta.10", "v2.1.0", "v2.1.1"]
    assert sorted(order, key=parse_version) == order
    assert parse_version("garbage") == (0, 0, 0, 0, 0)
    assert _version_tuple("v2.1.0-beta.1") and not _version_tuple("v2.1") and not _version_tuple("2.1.0 beta")


def test_last_seen_never_moves_back():
    set_last_seen_version({"version": "v2.1.0-beta.2"})
    set_last_seen_version({"version": "v2.1.0-beta.1"})
    assert db.get_ui_settings()["last_seen_version"] == "v2.1.0-beta.2"
    set_last_seen_version({"version": "v2.1.0"})
    assert db.get_ui_settings()["last_seen_version"] == "v2.1.0"


def test_check_version_script():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_version.py")], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


if __name__ == "__main__":
    _harness.run([test_order, test_last_seen_never_moves_back, test_check_version_script])
