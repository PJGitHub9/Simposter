"""v1.9.118: preset exports leave season_options out for thumb art, title cards
and collection art (they never use them); poster presets keep theirs."""
import os, sys, tempfile
SIM = os.environ.get("SIMPOSTER_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SIM)
os.environ["CONFIG_DIR"] = tempfile.mkdtemp()

from backend.api import presets as P  # noqa: E402

season = {"custom_text": "{season}", "font_size": 150}
data = {
    "uniformlogo": {"presets": [{"id": "a", "name": "A", "options": {"font_size": 120}, "season_options": season}]},
    "thumbart": {"presets": [{"id": "b", "name": "B", "options": {"font_size": 120}, "season_options": season}]},
    "titlecard": {"presets": [{"id": "c", "name": "C", "options": {"font_size": 120}, "season_options": season}]},
    "kometa": {"presets": [{"id": "d", "name": "D", "options": {"font_size": 120}, "season_options": season}]},
}
P._attach_overlays = lambda export, raw: export
for fn in (P._full_export, P._compact_export):
    out = fn(data)
    assert "season_options" in out["uniformlogo"]["presets"][0], fn.__name__
    for t in ("thumbart", "titlecard", "kometa"):
        entry = out[t]["presets"][0]
        assert "season_options" not in entry, (fn.__name__, t)
        assert "id" not in entry and entry["name"]
print("ok")
