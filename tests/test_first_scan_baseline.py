"""v1.9.158: a library's first Plex scan sets the starting point and makes no
posters ("New titles only" in the setup wizard), and new installs default to
sending the saved copy."""
import inspect
from pathlib import Path

import _harness
from backend import database as db
from backend.api import library_scan, ui_settings


def _rows(*keys):
    return [{"rating_key": k, "title": f"T{k}"} for k in keys]


def test_first_scan_of_a_library_makes_nothing():
    # Fresh install: nothing cached before the scan, so every title is "new".
    assert library_scan._new_for_auto_generate(_rows("1", "2", "3"), set(), "5", "movie") == []


def test_library_added_later_makes_nothing():
    # Another library was cached before, this one never was.
    assert library_scan._new_for_auto_generate(_rows("10", "11"), {"1", "2", "3"}, "7", "TV") == []


def test_later_scan_makes_only_new_titles():
    db.set_setting("onboarding_completed", "true")
    out = library_scan._new_for_auto_generate(_rows("1", "2", "4"), {"1", "2", "3"}, "5", "movie")
    assert [r["rating_key"] for r in out] == ["4"], out


def test_nothing_new():
    assert library_scan._new_for_auto_generate(_rows("1", "2"), {"1", "2"}, "5", "movie") == []


def test_scan_uses_it_for_movies_and_shows():
    src = inspect.getsource(library_scan.api_scan_library)
    assert "_new_for_auto_generate(cached_movies, pre_scan_movie_keys" in src
    assert "_new_for_auto_generate(cached_shows, pre_scan_tv_keys" in src
    assert "new_movies=auto_movies" in src and "new_tv_shows=auto_shows" in src


def test_new_install_defaults_to_saved_copy():
    s = ui_settings._read_settings(include_env=False)
    assert s.automation.existingContentMode == "resend"
    db.save_ui_settings(s.model_dump())  # the wizard's save (Finish or Skip)
    assert (db.get_ui_settings() or {})["automation"]["existingContentMode"] == "resend"


def test_old_settings_without_the_field_keep_make_it_again():
    s = ui_settings._read_settings(include_env=False).model_dump()
    s["automation"].pop("existingContentMode")
    db.save_ui_settings(s)
    assert ui_settings._read_settings(include_env=False).automation.existingContentMode == "regenerate"


def test_saved_choice_is_kept():
    s = ui_settings._read_settings(include_env=False).model_dump()
    s["automation"]["existingContentMode"] = "regenerate"
    db.save_ui_settings(s)
    assert ui_settings._read_settings(include_env=False).automation.existingContentMode == "regenerate"


def test_wizard_default_is_saved_copy():
    vue = (Path(__file__).resolve().parents[1] / "frontend/src/components/OnboardingModal.vue").read_text(encoding="utf-8")
    defaults = vue[vue.index("const applyNewInstallDefaults"):vue.index("const installStarters")]
    assert "if (isRerun) return" in defaults and "existingContentMode: 'resend'" in defaults


def test_no_posters_while_setup_is_open():
    from backend import first_run
    db.set_setting("onboarding_completed", "false")
    assert first_run.setup_finished() is False
    assert library_scan._new_for_auto_generate(_rows("1", "2", "4"), {"1", "2", "3"}, "5", "movie") == []
    db.set_setting("onboarding_completed", "true")
    assert first_run.setup_finished() is True
    out = library_scan._new_for_auto_generate(_rows("1", "2", "4"), {"1", "2", "3"}, "5", "movie")
    assert [r["rating_key"] for r in out] == ["4"], out


def test_media_server_scan_checks_setup():
    from backend.api import media_server
    assert "setup_finished()" in inspect.getsource(media_server)


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
