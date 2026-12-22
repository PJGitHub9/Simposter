"""v1.9.165: smaller fixes. The title card table's columns can be added by two
threads at once; the wizard saves again after Back; Discard restores an empty
label list."""
import sqlite3
import threading
from pathlib import Path

import _harness
from backend import title_cards

SRC = Path(__file__).resolve().parents[1] / "frontend/src"


def test_columns_added_by_another_thread_meanwhile():
    class Stale:
        """A connection that read the column list before another thread added them."""
        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql, *a):
            return [] if sql.startswith("PRAGMA") else self.conn.execute(sql, *a)
    conn = sqlite3.connect(":memory:")
    title_cards._ensure_sent_table(conn)
    title_cards._ensure_sent_table(Stale(conn))
    cols = [r[1] for r in conn.execute("PRAGMA table_info(title_card_sent)")]
    assert len(cols) == len(set(cols)) and "origin" in cols, cols


def test_real_errors_still_show():
    class Broken:
        def execute(self, sql, *a):
            if sql.startswith("ALTER"):
                raise sqlite3.OperationalError("disk I/O error")
            return []
    try:
        title_cards._ensure_sent_table(Broken())
    except sqlite3.OperationalError:
        return
    raise AssertionError("hidden")


def test_many_threads_at_once():
    from backend import database as db
    errors = []

    def one():
        try:
            with db.get_db() as conn:
                title_cards._ensure_sent_table(conn)
                conn.commit()
        except Exception as e:
            errors.append(e)
    ts = [threading.Thread(target=one) for _ in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors, errors


def test_wizard_saves_again_when_something_changed():
    src = (SRC / "components/OnboardingModal.vue").read_text()
    save = src[src.index("const saveSettings = async"):src.index("// ── Default preset import")]
    assert "if (state === savedState) return" in save and "settingsSaved" not in src
    state = src[src.index("const wizardState = "):src.index("// ── Look step")]
    for f in ("concurrentRenders", "outputFormat", "existingContentMode", "scanCronExpression", "timezone",
              "labelName", "defaultPresetId", "orState()"):
        assert f in state, f


def test_wizard_run_needs_the_backup_it_asked_for():
    src = (SRC / "components/OnboardingModal.vue").read_text()
    assert "await startFirstRun(await startArtworkBackup())" in src
    assert "backup_required: true, backup_copy_id: backup.copyId" in src


def test_discard_puts_back_an_empty_label_list():
    src = (SRC / "views/settings/LibrariesTab.vue").read_text()
    reset = src[src.index("const resetLibraryLabels"):src.index("const toggleLibraryLabel")]
    assert "if (list) map[libraryId] = [...list]" in reset


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
