"""v1.9.139: a webui-overhaul-dev install stores the old default saveLocation
("{title}.jpg"); moving to v2 must not copy it into the TV path."""
import _harness
from backend.api import ui_settings as us
from backend.save_paths import DEFAULT_MOVIE_SAVE_LOCATION as DM, DEFAULT_TV_SAVE_LOCATION as DT

OLD = "/config/output/{library}/{title}.jpg"


def test_old_dev_default_leaves_tv_alone():
    m = us._migrate_legacy_save_location({"saveLocation": OLD, "movieSaveLocation": OLD, "tvShowSaveLocation": DT})
    assert m["movieSaveLocation"] == OLD and m["tvShowSaveLocation"] == DT
    m = us._migrate_legacy_save_location({"saveLocation": OLD, "movieSaveLocation": DM, "tvShowSaveLocation": DT})
    assert m["movieSaveLocation"] == OLD and m["tvShowSaveLocation"] == DT


def test_custom_legacy_still_copied():
    custom = "/posters/{library}/{title}.png"
    m = us._migrate_legacy_save_location({"saveLocation": custom, "movieSaveLocation": DM, "tvShowSaveLocation": DT})
    assert m["movieSaveLocation"] == custom and m["tvShowSaveLocation"] == custom
    m = us._migrate_legacy_save_location({"saveLocation": custom, "movieSaveLocation": "/x.jpg", "tvShowSaveLocation": "/y.jpg"})
    assert m["movieSaveLocation"] == "/x.jpg" and m["tvShowSaveLocation"] == "/y.jpg"


if __name__ == "__main__":
    _harness.run([test_old_dev_default_leaves_tv_alone, test_custom_legacy_still_copied])
