"""v1.9.25: saving Settings (a full UISettings save) no longer erases the
settings that are written on their own: the template fallback options
(fallback.*, pref.*) and the stored app version."""
import _harness
from backend import database as db
from backend.api.ui_settings import _read_settings


def test_full_save_keeps_fallback_and_version():
    db.set_setting("pref.language", "de")
    db.set_setting("fallback.logo_mode", "text")
    db.set_db_version("v9.9.9")
    data = _read_settings(include_env=False).model_dump(exclude_none=False)
    data["theme"] = "light"
    db.save_ui_settings(data)
    assert db.get_setting("pref.language") == "de"
    assert db.get_setting("fallback.logo_mode") == "text"
    assert db.get_db_version() == "v9.9.9"
    assert db.get_setting("theme") == "light"


def test_raw_round_trip_and_removal_still_work():
    db.set_setting("pref.language", "de")
    raw = db.get_ui_settings()
    db.save_ui_settings(raw)                      # kept keys present in the payload: no duplicate error
    assert db.get_setting("pref.language") == "de"
    raw = db.get_ui_settings()
    raw.pop("defaultSort", None)
    raw["oldLegacyKey"] = "x"
    db.save_ui_settings(raw)
    raw.pop("oldLegacyKey")
    db.save_ui_settings(raw)                      # keys the form owns are still removed as before
    assert db.get_setting("oldLegacyKey") is None


if __name__ == "__main__":
    _harness.run([test_full_save_keeps_fallback_and_version, test_raw_round_trip_and_removal_still_work])
