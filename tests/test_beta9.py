"""v2.3.0-beta.9: hidden Settings sections stay hidden on wide screens, open
cards for the overlay services, and the design a switched title gets."""
import re
from pathlib import Path
from unittest import mock

import _harness
from backend import config, design_preset as dp, poster_mode

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def src(name):
    return (SRC / name).read_text(encoding="utf-8")


def test_two_columns_do_not_beat_a_hidden_section():
    rule = re.search(r"\.two-columns \{[^}]*\}", src("assets/main.css")).group(0)
    assert "display: grid;" in rule and "display: grid !important" not in rule
    assert 'v-show="on"' in src("components/settings/SettingsSection.vue")


def design_for(group, mode="full", rule=None):
    with mock.patch.object(config, "get_library_group_for", lambda *a, **k: group), \
            mock.patch.object(dp, "_exists", lambda t, p: bool(p) and p != "deleted"), \
            mock.patch.object(poster_mode, "effective_for_item", lambda *a, **k: (mode, "manual")), \
            mock.patch.object(poster_mode, "_resolve", lambda *a, **k: None):
        found = dp.for_title("jellyfin-1", "1", "9", False)
        return found and found["preset_id"]


def test_a_switched_title_uses_if_missing_then_overlays():
    m = [{"serverId": "jellyfin-1", "libraryId": "9"}]
    both = {"members": m, "posterModeDefault": "mediux_overlay", "mediuxFallbackPresetId": "main", "mediuxOverlayPresetId": "badges"}
    assert design_for(both) == "main"
    assert design_for(dict(both, autoGeneratePresetId="own")) == "own"
    assert design_for(dict(both, mediuxFallbackPresetId="none")) == "badges"
    assert design_for(dict(both, mediuxFallbackPresetId="deleted")) == "badges"
    assert design_for({"members": m, "posterModeDefault": "overlay_only", "mediuxOverlayPresetId": "badges"}) == "badges"


def test_no_stand_in_where_none_is_wanted():
    m = [{"serverId": "jellyfin-1", "libraryId": "9"}]
    left = {"members": m, "mediuxFallbackPresetId": "main", "mediuxOverlayPresetId": "badges"}
    for default in (None, "full", "leave_alone"):  # old MediUX choices don't come back
        assert design_for(dict(left, posterModeDefault=default)) is None
    # A title on the group's own plan is not switched.
    assert design_for(dict(left, posterModeDefault="mediux_overlay"), mode="mediux_overlay") is None


def test_every_service_has_an_open_card():
    page = src("components/settings/OverlayServices.vue")
    for name in ("MDBList", "OMDb", "WeTrakr", "SIMKL", "Floppy", "Maintainerr", "Seerr"):
        assert f"name: '{name}'" in page, name
    for path in ("/api/test-mdblist", "/api/test-omdb", "/api/list-sources/wetrakr/test", "/api/list-sources/simkl/test",
                 "/api/list-sources/floppy/test", "/api/maintainerr/test", "/api/seerr/test", "/connect/poll"):
        assert path in page, path
    assert ':data-setting="`${s.name} ${f.label}`"' in page and 'data-setting="Audience rating"' in page  # the search finds them
    assert 'class="fold"' not in page
    assert "by hand use" not in src("components/settings/ArtPlanEditor.vue")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
