"""v2.2.0 release 3: older options fold under Advanced (still there, still
working), the first-run wizard drops its Performance step and shows one poster
plan box per library, and the rule order is said in one sentence."""
import os

import _harness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def src(rel):
    return open(os.path.join(ROOT, "frontend/src", rel), encoding="utf-8").read()


def test_advanced_folds():
    folds = {
        "views/settings/AutomationTab.vue": "Advanced: make a webhook URL by hand",
        "components/settings/LibraryGroupCard.vue": "Advanced: the library map",
        "components/settings/PosterModeRules.vue": "Advanced: other pieces and Try a title",
        "views/settings/GeneralTab.vue": "Advanced: retrying and switching sets",
        "views/settings/PerformanceTab.vue": "Advanced: rendering and rate limits",
        "views/settings/OutputTab.vue": "Advanced: custom file names",
        "views/settings/LibrariesTab.vue": "Advanced: poster setup guide for every library",
        "components/settings/ArtPlanEditor.vue": "Advanced: shows that follow a MediUX set",
    }
    for f, text in folds.items():
        assert text in src(f), f
    # Folded, not removed.
    assert "<LibraryMap" in src("components/settings/LibraryGroupCard.vue")
    assert "Try a title" in src("components/settings/PosterModeRules.vue")
    assert "switchToRanked" in src("views/settings/GeneralTab.vue")
    assert "localConcurrentRenders" in src("views/settings/PerformanceTab.vue")
    # Webhooks have one home: the Radarr & Sonarr card.
    assert "/settings?tab=media-servers" in src("views/settings/AutomationTab.vue")


def test_rule_that_sets_a_piece_keeps_showing_it():
    s = src("components/settings/PosterModeRules.vue")
    assert "showAdv.value || pieceCount(rule) > 0" in s


def test_wizard_trim():
    s = src("components/OnboardingModal.vue")
    steps = s[s.index("const STEPS = ["):]
    steps = steps[:steps.index("]")]
    assert "'performance'" not in steps and "'automation'" in steps
    assert "if (step.value === 'automation') await saveSettings()" in s
    assert "step === 'performance'" not in s
    assert "through Apprise" in s
    g = src("components/onboarding/GroupRulesStep.vue")
    assert "poster-only" in g and "<PosterModeRules" not in g


def test_rule_order_sentence():
    s = src("components/settings/PosterModeRules.vue")
    assert "Set by hand beats rules, and rules beat the library default." in s
    assert "a Plex label rule beats a tag rule" in src("components/common/LibraryList.vue")


if __name__ == "__main__":
    _harness.run([test_advanced_folds, test_rule_that_sets_a_piece_keeps_showing_it, test_wizard_trim,
                  test_rule_order_sentence])
