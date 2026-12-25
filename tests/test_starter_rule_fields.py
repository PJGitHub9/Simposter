"""v2.1.0-beta.12: every "Show when" field a starter overlay uses is one the
overlay editor knows (frontend/src/services/overlayFields.ts: a rule field, or
a {value} a text layer can use), so no starter shows "Simposter doesn't know".
Also: a rule on "leaving" alone loads Maintainerr's dates."""
import json
import re
from pathlib import Path

import _harness  # noqa: F401  (sets up the app)
from backend import overlay_engine

ROOT = Path(__file__).resolve().parents[1]


def _editor_fields():
    s = (ROOT / "frontend/src/services/overlayFields.ts").read_text(encoding="utf-8")
    fields = s[s.index("export const FIELDS"):s.index("const ALIASES")]
    known = set(re.findall(r"value: '([a-z_0-9]+)', label", fields))
    variables = s[s.index("export const TEXT_VARIABLES"):]
    known |= set(re.findall(r"\{ key: '([a-z_0-9]+)'", variables))
    # v2.1.1: awards season fields, made per award id with template strings.
    line = s[s.index("export const AWARDS_SEASON"):].split("\n", 1)[0]
    from backend.awards_season import SUFFIXES
    for aid in re.findall(r"\['([a-z_]+)', '", line):
        known |= {f"{aid}_{suffix}" for suffix in SUFFIXES}
    return known | {"file_path", "labels", "lists", "filename", "mdblist_list"}


def _starter_fields():
    used = {}
    for path in sorted((ROOT / "backend/starter_overlays").glob("*.json")):
        for o in json.loads(path.read_text(encoding="utf-8")).get("overlays", []):
            conds = list(o.get("conditions") or []) + [c for e in o.get("elements") or [] for c in (e.get("conditions") or [])]
            for c in conds:
                if isinstance(c, dict) and c.get("field"):
                    used.setdefault(str(c["field"]).lower(), o["id"])
    return used


def test_every_starter_rule_field_is_known():
    known = _editor_fields()
    unknown = {f: sid for f, sid in _starter_fields().items() if f not in known}
    assert not unknown, unknown
    for f in ("awards_text", "leaving", "runtime_text", "aspect_ratio_text", "subtitles", "post_credits_text",
              "rt_critic_state", "rt_audience_state", "watched_by", "award_nominations"):
        assert f in known, f


def test_leaving_rule_loads_maintainerr():
    needs = overlay_engine.needed_data([{"type": "text_label", "text": "X",
                                         "conditions": [{"field": "leaving", "op": "exists"}]}])
    assert needs["maintainerr"] is True


if __name__ == "__main__":
    _harness.run([test_every_starter_rule_field_is_known, test_leaving_rule_loads_maintainerr])
