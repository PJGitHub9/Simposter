"""v2.2.0 release 3: older options fold under Advanced (still there, still
working), the first-run wizard asks one poster plan, and the rule order is said in one sentence."""
import os

import _harness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def src(rel):
    return open(os.path.join(ROOT, "frontend/src", rel), encoding="utf-8").read()


def test_advanced_folds():
    folds = {
        "views/settings/AutomationTab.vue": 'label="Make a webhook URL by hand" group wide advanced',
        "components/settings/LibraryGroupCard.vue": 'data-setting="Library advanced settings"',
        "components/settings/PosterModeRules.vue": "Advanced: other pieces and Try a title",
        "views/settings/GeneralTab.vue": 'label="Switch followed sets to a higher-ranked creator" advanced',
        "views/settings/PerformanceTab.vue": 'label="Posters rendered at once" advanced',
        "views/settings/OutputTab.vue": 'label="Custom file names" group wide advanced',
        "views/settings/LibrariesTab.vue": 'label="Poster setup guide for every library" group advanced',
        "components/settings/ArtPlanEditor.vue": "Advanced: shows that follow a MediUX set",
    }
    for f, text in folds.items():
        assert text in src(f), f
    # Folded, not removed.
    assert "<LibraryMap" in src("components/settings/LibraryGroupCard.vue")
    assert "Try a title" in src("components/settings/PosterModeRules.vue")
    assert "switchToRanked" in src("views/settings/GeneralTab.vue")
    assert "localConcurrentRenders" in src("views/settings/PerformanceTab.vue")
    # Webhooks have one home: the library group's page.
    assert "/settings?tab=libraries" in src("views/settings/AutomationTab.vue")


def test_rule_that_sets_a_piece_keeps_showing_it():
    s = src("components/settings/PosterModeRules.vue")
    assert "showAdv.value || pieceCount(rule) > 0" in s


def test_wizard_trim():
    # v2.3.0: four steps; the rest is on Home's "Finish setup".
    s = src("components/OnboardingModal.vue")
    assert "['Connect servers', 'Libraries and groups', 'Choose a poster plan', 'Try it']" in s
    f = src("components/home/FinishSetup.vue")
    assert "Connect Radarr and Sonarr" in f and "through Apprise" in f


def test_rule_order_sentence():
    s = src("components/settings/PosterModeRules.vue")
    assert "Order: a followed MediUX set, then a choice on the title, then tag rules, then the library default." in s
    assert "a Plex label rule beats a tag rule" in src("components/common/LibraryList.vue")


if __name__ == "__main__":
    _harness.run([test_advanced_folds, test_rule_that_sets_a_piece_keeps_showing_it, test_wizard_trim,
                  test_rule_order_sentence])
