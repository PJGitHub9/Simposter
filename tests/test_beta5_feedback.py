"""v2.3.0-beta.5: the page switch, the side menu and titles that carry their year."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

import _harness

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def src(name):
    return (SRC / name).read_text(encoding="utf-8")


def test_nothing_is_drawn_beside_the_page():
    # A Teleport straight into .main-pane became the node Vue inserts the next page
    # before; removing it left every later page blank until a refresh.
    for f in SRC.rglob("*.vue"):
        s = f.read_text(encoding="utf-8")
        assert not re.search(r"<Teleport[^>]*main-pane", s), f
    window = src("components/title/TitleWindow.vue")
    assert "'#title-host'" in window and "? '.main-pane'" not in window
    app = src("App.vue")
    assert re.search(r"<router-view[^>]*/>\s*(<!--.*?-->\s*)?<div id=\"title-host\"></div>\s*</section>", app, re.S)


def test_logs_is_in_the_side_menu():
    app = src("App.vue")
    assert "key: 'logs', label: 'Logs'" in app and "t('logs', 'Logs')" not in app
    assert "path: '/logs', alias: '/system/logs'" in src("router.ts")
    assert "  logs: '" in src("components/layout/Sidebar.vue")


def test_a_title_shows_its_year_once():
    code = re.sub(r"export function titleYear\(.*?\): string", "function titleYear(title, year)", src("utils/titleYear.ts"))
    code += "\nconsole.log(JSON.stringify([titleYear('Dig (2026)', 2026), titleYear('Dune', '2021'), titleYear('1917', 2019), titleYear('Dune'), titleYear('Dig (2025)', 2026)]))"
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as f:
        f.write(code)
    try:
        out = subprocess.run(["node", f.name], capture_output=True, text=True)
    except FileNotFoundError:
        return
    finally:
        Path(f.name).unlink(missing_ok=True)
    assert json.loads(out.stdout) == ["Dig (2026)", "Dune (2021)", "1917 (2019)", "Dune", "Dig (2025) (2026)"], out.stderr


def test_overlay_choices_name_their_piece():
    s = src("components/title/TitleWindow.vue")
    assert "Overlays on the poster" in s and "Overlays on the title cards" in s
    assert "Overlays on the title cards" in src("components/title/TitleCards.vue")


if __name__ == "__main__":
    _harness.run([test_nothing_is_drawn_beside_the_page, test_logs_is_in_the_side_menu,
                  test_a_title_shows_its_year_once, test_overlay_choices_name_their_piece])
