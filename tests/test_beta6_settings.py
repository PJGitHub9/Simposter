"""v2.3.0-beta.6: Settings follows the order you set things up. Nothing went
missing in the move, old addresses still open, and each setting has one home."""
import re
from pathlib import Path

import _harness

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def src(name):
    return (SRC / name).read_text(encoding="utf-8")


def everything():
    return "\n".join(p.read_text(encoding="utf-8") for d in ("views/settings", "components/settings") for p in (SRC / d).glob("*.vue"))


def test_the_menu_is_in_order():
    page = src("views/SettingsView.vue")
    block = page[page.index("const SECTIONS"):page.index("const OLD_TABS")]
    assert re.findall(r"label: '([^']+)'", block) == [
        "Connections", "Library groups", "Artwork sources", "New titles", "Overlay data",
        "Files and Kometa", "Notifications", "General and security"]


def test_old_addresses_open_the_right_place():
    page = src("views/SettingsView.vue")
    ids = re.findall(r"\{ id: '([^']+)'", page[page.index("const SECTIONS"):page.index("const OLD_TABS")])
    old = dict(re.findall(r"^  (\w+): \{ section: '([^']+)'", page[page.index("const OLD_TABS"):], re.M))
    for tab in ("general", "media-servers", "libraries", "sources", "automation", "output", "notifications"):
        assert tab in ids, tab
    assert old == {"ratings": "overlay-data", "security": "general", "performance": "general", "advanced": "general"}, old
    # The card an old address scrolls to exists.
    titles = set(re.findall(r'<SettingsCard[^>]*\btitle="([^"]+)"', everything()))
    for card in re.findall(r"section: '[^']+', card: '([^']+)'", page):
        assert card in titles, card
    assert "'/system/storage'" in page


def test_no_setting_went_missing():
    rows = everything()
    for label in (
        "Preferred MediUX creators",
        "Switch followed sets to a higher-ranked creator", "Check MediUX now",
        "TMDb requests per 10 seconds", "TVDB requests per 10 seconds",
        "Send webhook posters to your media servers", "Always regenerate season posters", "Webhook secret",
        "Make a webhook URL by hand", "If Simposter made its poster before", "Reuse a recent poster for (days, 0 = off)",
        "Retry titles waiting for art", "Send the logo with each poster", "Plex label to add",
        "Kometa compatibility", "Also save a copy when sending to a media server", "File naming", "Custom file names",
        "Show and season posters", "Put each batch run in its own folder", "Format", "Title card upload format",
        "Send posters to media servers as JPEG", "Theme", "Items per page", "Timezone", "UI animations",
        "Hide duplicate movies (multiple editions)", "Default sort order", "Ask for a login", "Use the overlay cache",
        "Posters rendered at once", "Memory limit", "Trusted proxy IPs", "Title behind the subject",
        "Clear this browser's cache", "Clear the server cache", "Setup wizard", "Scan all libraries",
        "Poster setup guide for every library", "Check for new titles when a library scan runs",
    ):
        assert rows.count(f'label="{label}"') == 1, (label, rows.count(f'label="{label}"'))
    assert 'data-setting="Plex labels to remove"' in src("components/settings/PlexLabelsCard.vue")
    # The artwork sources are one list; settings search still finds each by its old name.
    sources = src("components/settings/ArtworkSources.vue")
    for part in ('data-setting="API source priority"', "`${INFO[id]!.name} API key` : 'Use MediUX poster sets'",
                 "name: 'TMDb'", "name: 'TVDB'", "name: 'Fanart.tv'", "name: 'MediUX'"):
        assert part in sources, part


def test_schedules_are_only_in_tasks():
    page, tab, auto = src("views/SettingsView.vue"), src("views/settings/LibrariesTab.vue"), src("views/settings/AutomationTab.vue")
    # Saving Settings no longer touches the scan schedule.
    assert "'/api/scheduler/library-scan', {" not in page and "updateScheduler" not in page
    assert "cron expression" not in tab and "/system/tasks" in tab
    assert "update:retry" not in auto and "/system/tasks" in auto
    tasks = src("components/system/TaskEditor.vue")
    for call in ("/api/scheduler/library-scan", "retryUntilTemplateMet", "retryIntervalHours", "retryMaxAttempts", "library_ids"):
        assert call in tasks, call


def test_the_poster_api_switch_is_on_its_page():
    page = src("views/PosterApiView.vue")
    assert "Turn on the Poster API" in page and "setEnabled" in page
    assert "t('poster-api', 'Poster API')," in src("App.vue")
    assert "posterApi" not in src("views/settings/GeneralTab.vue")


def test_webhooks_are_set_up_on_the_group():
    card = src("components/settings/LibraryGroupCard.vue")
    assert "<GroupWebhook v-if=\"arrLinked && arrHook === false && !arrUnsaved\"" in card
    assert "group_ids: [props.groupId]" in src("components/settings/GroupWebhook.vue")


def test_the_group_never_claims_more_than_it_does():
    card = src("components/settings/LibraryGroupCard.vue")
    text = card[card.index("const arrives = computed"):card.index("// Opens that Radarr/Sonarr's card")]
    assert "webhookAutoSend !== false" in text and "arrHook.value === null) return ''" in text
    assert "but not sent" in text and "get nothing by themselves yet" in text
    assert "adds a new title" not in src("components/settings/LibraryMap.vue")


def test_light_theme_keeps_switches_visible():
    css = src("assets/main.css")
    rule = css[css.index("/* Light theme overrides for inputs"):]
    assert rule[rule.index(":root"):].startswith(":root[data-theme='light'] input:not([role='switch']),")


def test_app_texts_use_the_new_names():
    old = re.compile(r"Settings(?:,| →| >|&gt;| &gt;) ?(?:Media [sS]ervers|Libraries|Sources|Automation|Output|Security)\b")
    root = SRC.parent.parent
    for p in [*SRC.rglob("*.vue"), *SRC.rglob("*.ts"), *(root / "backend").rglob("*.py")]:
        if p.name in ("releaseNotes.ts", "majorReleases.ts"):
            continue
        for line in p.read_text(encoding="utf-8").split("\n"):
            assert "re.sub(" in line or not old.search(line), (p.name, line.strip()[:160])


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
