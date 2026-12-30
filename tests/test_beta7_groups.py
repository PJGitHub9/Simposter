"""v2.3.0-beta.7: a library group says what it still needs, and what art it makes."""
import json
import os
import re
import subprocess

import _harness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(ROOT, "frontend")


def src(path):
    with open(os.path.join(FRONT, "src", path), encoding="utf-8") as f:
        return f.read()


def run_setup(cases):
    """groupMissing and the art cells for each group, from the real module."""
    js = """
const ts = require('typescript'), fs = require('fs');
const load = (f, req) => { const m = { exports: {} };
  new Function('module', 'exports', 'require', ts.transpileModule(fs.readFileSync('src/services/' + f, 'utf8'),
    { compilerOptions: { module: 'commonjs', target: 'es2020' } }).outputText)(m, m.exports, req); return m.exports };
const plan = load('artPlanEdit.ts', require), g = load('groupSetup.ts', () => plan);
const d = { posters: [{ id: 'uniformlogo:main', name: 'Main' }], cards: [{ id: 'c1', name: 'Card' }], thumbs: [], backdrops: [{ id: 'b1', name: 'Wide' }] };
const out = JSON.parse(process.argv[1]).map(c => { const base = plan.defaultArtPlan(), p = {};
  for (const k of ['poster', 'season', 'titlecard', 'backdrop', 'thumb']) p[k] = { ...base[k], ...(c[k] || {}) };
  const x = { id: 'g', name: 'G', mediaType: c.type || 'tv', members: c.empty ? [] : [{ serverId: 's', libraryId: '1' }], artPlan: { ...base, ...p } };
  return [g.groupMissing(x, d.posters), g.posterCell(x, d).text, g.posterCell(x, d).note || '', g.cardCell(x, d).text, g.backdropCell(x, d).text, g.thumbCell(x, d).text] });
console.log(JSON.stringify(out));
"""
    r = subprocess.run(["node", "-e", js, json.dumps(cases)], cwd=FRONT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def have_node():
    return os.path.isdir(os.path.join(FRONT, "node_modules", "typescript"))


def test_what_is_required():
    if not have_node():
        print("  (skipped: no node_modules)")
        return
    got = [r[0] for r in run_setup([
        {"empty": True}, {}, {"poster": {"presetId": "main"}}, {"poster": {"presetId": "gone"}},
        {"poster": {"source": "mediux"}}, {"poster": {"source": "server"}}, {"poster": {"auto": False}}])]
    assert got == ["library", "design", "", "design", "", "", ""], got


def test_the_art_columns():
    if not have_node():
        print("  (skipped: no node_modules)")
        return
    rows = run_setup([
        {"poster": {"presetId": "main"}},
        {"poster": {"source": "mediux", "overlays": True}, "titlecard": {"source": "mediux"}},
        {"poster": {"source": "server"}, "season": {"source": "server"},
         "titlecard": {"auto": True, "presetId": "c1"}, "backdrop": {"auto": True, "source": "design", "presetId": "b1"},
         "thumb": {"auto": True}},
        {"backdrop": {"auto": True}, "titlecard": {"auto": True, "source": "server"}}])
    assert rows[0][1:] == ["Main", "", "Not sent", "Not sent", "Not sent"], rows[0]
    assert rows[1][1:4] == ["MediUX + overlays", "", "MediUX"], rows[1]
    assert rows[2][1:] == ["Don't touch", "seasons: server's", "Card", "Wide", "Poster design"], rows[2]
    assert rows[3][1:5] == ["Pick a design", "", "Not sent", "TMDb"], rows[3]


def test_every_new_group_opens():
    tab = src("views/settings/LibrariesTab.vue")
    body = tab[tab.index("function createGroup("):tab.index("async function joinGroups")]
    assert "selected.value = group.id" in body
    # A server saved while the page was built already: its libraries are fetched.
    assert re.search(r"watch\(\(\) => JSON\.stringify\(settingsStore\.savedServerUrls\.value\), \(\) => \{ void fetchDiscoveredLibraries", tab)


def test_used_libraries_are_named_and_off():
    card = src("components/settings/LibraryGroupCard.vue")
    assert ':disabled="!!o.usedIn"' in card and "(in ${usedIn})" in card
    # The steps show from the start.
    assert '<template v-if="hasAnyMember">' not in card and "Link a library first" not in card


def test_library_groups_stay_in_the_menu():
    view = src("views/SettingsView.vue")
    line = next(x for x in view.splitlines() if x.startswith("const SERVER_ONLY"))
    assert "'libraries'" not in line
    assert "Add a server first" in view and "Next: put your libraries in groups" in view


if __name__ == "__main__":
    _harness.run([test_what_is_required, test_the_art_columns, test_every_new_group_opens,
                  test_used_libraries_are_named_and_off, test_library_groups_stay_in_the_menu])
