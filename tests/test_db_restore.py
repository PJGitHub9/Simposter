"""v1.9.58: full database backup and restore (backend/api/database_file.py)."""
import io
import sqlite3
from pathlib import Path
import _harness
from _harness import db
from fastapi import HTTPException
from backend.api import database_file as dbf


def copy_now(dst: Path):
    src = sqlite3.connect(str(db.DB_PATH))
    out = sqlite3.connect(str(dst))
    src.backup(out); out.close(); src.close()


def setting(key):
    return db.get_setting(key)


def test_restore_saved_copy_and_undo():
    db.set_setting("test.marker", "old", "test") if hasattr(db, "set_setting") else None
    with db.get_db() as c:
        c.execute("INSERT OR REPLACE INTO settings (key, value, category) VALUES ('test.marker','old','test')")
    saved = Path(db.DB_PATH).parent / "simposter_v1.9.40.db.bak"
    copy_now(saved)
    with db.get_db() as c:
        c.execute("UPDATE settings SET value='new' WHERE key='test.marker'")
    names = [f["name"] for f in dbf.api_database_files()["saved"]]
    assert "simposter_v1.9.40.db.bak" in names, names
    out = dbf.api_database_restore_saved(dbf.RestoreSaved(name="simposter_v1.9.40.db.bak"))
    assert out["status"] == "success", out
    assert setting("test.marker") == "old"
    # The database before the restore was kept, so it can be undone.
    assert out["saved_as"].startswith("simposter_before-restore-"), out
    dbf.api_database_restore_saved(dbf.RestoreSaved(name=out["saved_as"]))
    assert setting("test.marker") == "new"
    # No duplicate pre-upgrade copy of the old file was made.
    assert not (Path(db.DB_PATH).parent / "simposter_v1.9.40.db.bak.1").exists()


def test_older_file_gets_lazy_tables_back():
    from backend import custom_posters as cp
    cp._tables_ready = False
    cp.ensure_tables()
    p = Path(db.DB_PATH).parent / "simposter_v1.0.0.db.bak"
    copy_now(p)
    c = sqlite3.connect(str(p)); c.execute("DROP TABLE poster_import_files"); c.commit(); c.close()
    dbf.api_database_restore_saved(dbf.RestoreSaved(name=p.name))
    assert isinstance(cp.get_files(), list)


def test_bad_names_refused():
    for bad in ("../simposter.db", "simposter.db", "x.db.bak", "simposter_a/b.db.bak"):
        try:
            dbf._saved_path(bad)
            raise AssertionError(bad)
        except HTTPException as e:
            assert e.status_code in (400, 404)


def test_not_a_database_refused():
    p = Path(db.DB_PATH).parent / "junk.db"
    p.write_bytes(b"hello")
    assert not dbf._inspect(p)["ok"]
    other = Path(db.DB_PATH).parent / "other.db"
    c = sqlite3.connect(str(other)); c.execute("CREATE TABLE t (x)"); c.commit(); c.close()
    r = dbf._inspect(other)
    assert not r["ok"] and "isn't a Simposter database" in r["error"], r


def test_newer_backup_refused():
    p = Path(db.DB_PATH).parent / "newer.db"
    copy_now(p)
    c = sqlite3.connect(str(p)); c.execute("UPDATE settings SET value='v99.0.0' WHERE key='app.version'"); c.commit(); c.close()
    try:
        dbf._restore(p)
        raise AssertionError("restored a newer backup")
    except HTTPException as e:
        assert e.status_code == 400 and "newer" in e.detail, e.detail


def test_busy_job_blocks_restore():
    p = Path(db.DB_PATH).parent / "ok.db"
    copy_now(p)
    dbf._busy = lambda: "Library scan"
    try:
        dbf._restore(p)
        raise AssertionError("restored while busy")
    except HTTPException as e:
        assert e.status_code == 409 and "Library scan" in e.detail
    finally:
        import importlib
        dbf._busy = importlib.reload(dbf)._busy


def test_upload_restore():
    with db.get_db() as c:
        c.execute("INSERT OR REPLACE INTO settings (key, value, category) VALUES ('test.marker','up','test')")
    p = Path(db.DB_PATH).parent / "up.db"
    copy_now(p)
    with db.get_db() as c:
        c.execute("UPDATE settings SET value='changed' WHERE key='test.marker'")

    class F:
        file = io.BytesIO(p.read_bytes())
    out = dbf.api_database_restore_upload(F())
    assert out["status"] == "success" and setting("test.marker") == "up", out


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
