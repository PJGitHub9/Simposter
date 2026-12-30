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


def test_wizard_saves_its_defaults_once_and_never_on_a_rerun():
    # v2.3.0: everything is written by one commit() at the end; a re-run keeps what is set.
    src = (SRC / "components/OnboardingModal.vue").read_text()
    commit = src[src.index("const commit = async"):src.index("/** The artwork backup.")]
    assert "if (committed.value) return" in commit and commit.index("applyNewInstallDefaults()") < commit.index("await saveStore()")
    defaults = src[src.index("const applyNewInstallDefaults"):src.index("const installStarters")]
    assert defaults.index("if (isRerun) return") < defaults.index("settings.")
    for f in ("concurrentRenders: 2", "outputFormat: 'jpg'", "cronExpression: '0 1 * * *'", "timezone", "labelToAdd: 'Simposter'"):
        assert f in defaults, f


def test_wizard_run_needs_the_backup_it_asked_for():
    src = (SRC / "components/OnboardingModal.vue").read_text()
    # v2.3.0: the backup is waited for, and a failed one stops, before the plan is saved or anything is sent.
    send = src[src.index("const send = async"):src.index("// ── Finishing")]
    assert send.index("if (!ok) return") < send.index("await runBackup(true)") < send.index("await commit()") < send.index("await sendTitle(")
    finish = src[src.index("const finish = async"):src.index("const finishServerless")]
    assert finish.index("await runBackup(!!later)") < finish.index("await commit()")
    backup = src[src.index("const runBackup = async"):src.index("const send = async")]
    assert "if (state.state === 'error') throw" in backup and "(!res.ok || !d.copy_id)) throw" in backup  # 409: one is already running, and is waited for


def test_discard_puts_back_an_empty_label_list():
    # Discard loads the saved lists again (v2.3.0), labels to remove with them.
    src = (SRC / "views/SettingsView.vue").read_text()
    discard = src[src.index("async function discardChanges"):src.index("// What saving will do")]
    assert "settings.load()" in discard and "loadLocalSettings()" in discard
    load = src[src.index("const loadLocalSettings"):src.index("captureSettingsSnapshot = ")]
    assert "localDefaultLabelsToRemove.value" in load and "localDefaultTvLabelsToRemove.value" in load


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
