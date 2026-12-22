"""v1.9.99: the "Welcome to Simposter v2" tour flag. Off by default (an upgraded
install sees the tour once), saved when sent, and kept when a page from before
v2 saves settings without it."""
import json
import _harness
from _harness import db
from backend.api import ui_settings as uis
from backend.schemas import UISettings


def read():
    return json.loads(uis.get_ui_settings().body)


def test_default_off_and_saved():
    assert read()["v2_tour_completed"] is False
    uis.save_ui_settings_endpoint(UISettings(onboarding_completed=True, v2_tour_completed=True))
    d = read()
    assert d["v2_tour_completed"] is True and d["onboarding_completed"] is True


def test_older_page_keeps_flag():
    uis.save_ui_settings_endpoint(UISettings(onboarding_completed=True, v2_tour_completed=True))
    uis.save_ui_settings_endpoint(UISettings(onboarding_completed=True))  # no tour flag sent
    assert read()["v2_tour_completed"] is True
    uis.save_ui_settings_endpoint(UISettings(onboarding_completed=True, v2_tour_completed=False))
    assert read()["v2_tour_completed"] is False


if __name__ == "__main__":
    _harness.run([test_default_off_and_saved, test_older_page_keeps_flag])
