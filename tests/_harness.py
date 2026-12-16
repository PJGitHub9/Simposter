"""Shared setup for the plain-script tests: throwaway CONFIG_DIR, no log file."""
import logging
import os
import sys
import tempfile
import traceback
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="simposter-test-")
os.environ["CONFIG_DIR"] = TMP
os.environ["DISABLE_UPDATE_CHECK"] = "1"
for _k in ("PLEX_URL", "PLEX_TOKEN", "JELLYFIN_URL", "JELLYFIN_API_KEY"):
    os.environ.pop(_k, None)
sys.path.insert(0, os.environ.get("SIMPOSTER_DIR", str(Path(__file__).resolve().parents[1])))

from backend import database as db  # noqa: E402


def detach_log_files() -> None:
    for lg in [logging.getLogger()] + [logging.getLogger(n) for n in logging.root.manager.loggerDict]:
        for h in list(getattr(lg, "handlers", [])):
            if isinstance(h, logging.FileHandler):
                lg.removeHandler(h)


detach_log_files()


def fresh_db(name: str) -> None:
    db.DB_PATH = Path(TMP) / f"{name}.db"
    db.init_database()


def run(tests) -> None:
    failed = 0
    for t in tests:
        try:
            fresh_db(t.__name__)
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
