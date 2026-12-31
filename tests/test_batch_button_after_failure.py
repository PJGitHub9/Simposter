"""v2.1.12: after a Batch Edit run the page cleared the template, and only the
page load sets it (there's no template picker), so Make posters stayed greyed
out until you left the page and came back. The template now stays, and the
titles that failed stay ticked with their preset so they can run again.
Also v2.1.12: no Plex box (ticked by default) on a library with no Plex server."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import _harness

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
VIEWS = ("views/TvBatchEditView.vue", "views/BatchEditView.vue")


def _reset_block(src: str) -> str:
    i = src.index("// Reset (v2.1.12)")
    return src[i:src.index("}, 1500)", i)]


def test_run_keeps_the_template():
    for v in VIEWS:
        src = (SRC / v).read_text()
        block = _reset_block(src)
        assert "selectedTemplate.value = ''" not in block, v
        assert "afterBatchRun(results" in src and "after.keep.forEach" in block, v
        assert "selectedPreset.value = after.preset" in block, v
        # The button still needs a template, so nothing else may clear it after a run.
        assert ":disabled=\"" in src and "!selectedTemplate" in src, v


def _node_strip_types_ok() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    major, minor = (int(x) for x in out.split(".")[:2])
    return (major, minor) >= (22, 6)


def test_failed_titles_stay_ticked_with_their_preset():
    if not _node_strip_types_ok():
        print("  (skipped the logic check: needs Node 22.6+)")
        return
    mod = (SRC / "services" / "batchEdit.ts").as_uri()
    script = f"""
import {{ afterBatchRun, plexIsSendTarget }} from {json.dumps(mod)}
const sel = new Set(['a', 'b', 'c'])
const out = {{
  failed: afterBatchRun([{{rating_key: 'b', status: 'error'}}, {{rating_key: 'a', status: 'ok'}},
                         {{rating_key: 'zz', status: 'error'}}], sel, 'seasons'),
  allOk: afterBatchRun([{{rating_key: 'a', status: 'ok'}}], sel, 'seasons'),
  none: afterBatchRun(null, sel, 'seasons'),
  numeric: afterBatchRun([{{rating_key: 42, status: 'error'}}], new Set(['42']), 'p'),
  plex: [plexIsSendTarget(['jellyfin-934b0b87'], 'jellyfin-934b0b87'),
         plexIsSendTarget(['plex-1', 'jellyfin-1'], 'jellyfin-1'),
         plexIsSendTarget(null, 'jellyfin-1'),
         plexIsSendTarget(null, ''),
         plexIsSendTarget([], 'plex-1')],
}}
console.log(JSON.stringify(out))
"""
    r = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["failed"] == {"keep": ["b"], "preset": "seasons"}, out
    assert out["allOk"] == {"keep": [], "preset": ""}, out
    assert out["none"] == {"keep": [], "preset": ""}, out
    assert out["numeric"] == {"keep": ["42"], "preset": "p"}, out
    assert out["plex"] == [False, True, False, True, True], out


def test_plex_box_only_when_the_library_has_plex():
    for v in VIEWS:
        src = (SRC / v).read_text()
        assert '<label v-if="plexAvailable" class="bt-check">\n            <input type="checkbox" v-model="sendToPlex" />' in src, v
        assert "sendToPlex.value = plexAvailable.value" in src, v
        assert "sendToPlex.value = true" not in src, v


if __name__ == "__main__":
    _harness.run([test_run_keeps_the_template, test_failed_titles_stay_ticked_with_their_preset,
                  test_plex_box_only_when_the_library_has_plex])
