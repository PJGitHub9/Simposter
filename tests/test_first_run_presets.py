"""v1.9.139: the first run ("Make posters for everything") uses each library's
own preset, falls back to the wizard's Look preset, and offers nothing but
"new titles only" to libraries that keep the server's posters or use MediUX.
merge_presets(keep_existing) leaves presets you already have alone."""
import _harness
from _harness import db
from backend import first_run


def _group(**kw):
    g = {"id": "g1", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}]}
    g.update(kw)
    return g


def test_group_design():
    first_run._template_of = lambda p: "uniformlogo" if p in ("mine", "look") else None
    d = first_run._group_design(_group(autoGenerateEnabled=True, autoGenerateTemplateId="uniformlogo", autoGeneratePresetId="mine"), "look")
    assert d["preset_id"] == "mine" and "full" in d["modes"], d
    d = first_run._group_design(_group(), "look")
    assert d["preset_id"] == "look" and d["source"] == "design", d
    d = first_run._group_design(_group(posterModeDefault="mediux"), "look")
    assert d["source"] == "mediux" and d["modes"] == ["new_only"] and not d["preset_id"], d
    d = first_run._group_design(_group(posterModeDefault="leave_alone"), "look")
    assert d["source"] == "server" and d["modes"] == ["new_only"], d
    # A deleted preset and no Look preset: nothing to make.
    d = first_run._group_design(_group(autoGeneratePresetId="gone", autoGenerateTemplateId="uniformlogo"), None)
    assert d["modes"] == ["new_only"] and not d["preset_id"], d


def test_merge_presets_keep_existing():
    db.merge_presets({"uniformlogo": {"presets": [{"id": "kp", "name": "Mine", "options": {"a": 1}}]}})
    db.merge_presets({"uniformlogo": {"presets": [{"id": "kp", "name": "Starter", "options": {"a": 2}},
                                                  {"id": "kp2", "name": "New", "options": {}}]}}, keep_existing=True)
    assert db.get_preset("uniformlogo", "kp")["name"] == "Mine"
    assert db.get_preset("uniformlogo", "kp2")["name"] == "New"
    db.merge_presets({"uniformlogo": {"presets": [{"id": "kp", "name": "Starter", "options": {"a": 2}}]}})
    assert db.get_preset("uniformlogo", "kp")["name"] == "Starter"


if __name__ == "__main__":
    _harness.run([test_group_design, test_merge_presets_keep_existing])
