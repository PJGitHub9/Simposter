<script setup lang="ts">
import { copyToClipboard } from '../services/clipboard'
// Help (v1.9.50): quick tips for the common poster set-ups, the guides again,
// and links to the docs and GitHub issues (bug report / feature request).
import { computed, ref } from 'vue'
import { APP_VERSION } from '@/version'
import { useSettingsStore } from '@/stores/settings'
import PosterSetupGuide from '@/components/settings/PosterSetupGuide.vue'
import QuickStartGuide from '@/components/QuickStartGuide.vue'
import ChangelogModal from '@/components/ChangelogModal.vue'
import PageHeader from '@/components/ui/PageHeader.vue'

const REPO = 'https://github.com/PJGitHub9/Simposter'
const settings = useSettingsStore()

const hasServer = computed(() => (settings.mediaServers.value || []).some((s: any) => s?.enabled !== false && s?.url)
  || !!settings.plex.value?.url)
const hasGroups = computed(() => (settings.libraryGroups.value || []).some(g => (g.members || []).length > 0))

const showPosterGuide = ref(false)
const showQuickGuide = ref(false)
const showChangelog = ref(false)
function onPosterGuideClose(saved: boolean) {
  showPosterGuide.value = false
  if (saved) window.location.reload()
}

// Issue forms take field values from the URL (the field's id), so the version is filled in.
const bugUrl = `${REPO}/issues/new?template=bug_report.yml&version=${encodeURIComponent(APP_VERSION)}`
const featureUrl = `${REPO}/issues/new?template=feature_request.yml`
// The docs site (mkdocs.yml, published from webui-overhaul-dev by .github/workflows/docs.yml).
const docsUrl = 'https://pjgithub9.github.io/Simposter/'

const copied = ref(false)
async function copyDetails() {
  const text = `Simposter ${APP_VERSION}\nBrowser: ${navigator.userAgent}`
  // copyToClipboard also works on plain http, where navigator.clipboard is missing.
  if (await copyToClipboard(text)) {
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  }
}

interface Tip { title: string; how: string; where: string }
const POSTER_TIPS = computed<Tip[]>(() => [
  { title: 'Same poster plan for a whole library',
    how: 'Run the poster setup guide, or set the library\'s default poster plan. New titles get it too.',
    where: 'Settings, Library groups, pick the group, 3. Artwork' },
  { title: 'One title done differently',
    how: 'Open the title and change From in the Poster plan card. It wins over tag rules and the library\'s default. A MediUX set you follow sends its own pieces, unless you pick Don\'t touch or Server\'s poster.',
    where: 'Click a poster, Poster plan card' },
  { title: 'Follow a MediUX set for one title',
    how: 'Open the title, go to its MediUX import tab, pick the set and import it. You can follow one creator for the poster and another for the title cards. When the creator updates the set, the new posters come in on their own.',
    where: 'Click a poster, MediUX import' },
  { title: 'Get pieces a set doesn\'t have yet',
    how: 'Pick the set, then tick a piece it lacks, such as title cards or a logo. It says Follow when added, and comes in when the creator adds it.',
    where: 'Click a poster, MediUX import' },
  { title: settings.plexActive.value ? 'A group of titles by label or tag' : 'A group of titles by tag',
    how: 'Add a rule: titles with a ' + (settings.plexActive.value ? 'Plex label or a ' : '') + 'Radarr/Sonarr tag get another plan, for example Don\'t touch.',
    where: 'Settings, Library groups, pick the group, 4. Tag rules' },
  { title: 'Many titles at once',
    how: 'Press Select, tick the titles, then Set plan, or Preview and send.',
    where: 'Movies or TV Shows, Select' },
  { title: 'See which plan each title has',
    how: 'Press Filters and pick a poster plan. The badge on each poster shows its plan; hover for details.',
    where: 'Movies or TV Shows grid' },
])
interface Example { name: string; want: string; guide: string[]; settings: string; note?: string }
const EXAMPLES: Example[] = [
  { name: 'MediUX, your design as the fallback',
    want: 'Every title gets a MediUX poster from your favourite creators. A title none of them has gets your design until one of them posts it.',
    guide: ['Automatic posters: tick the library and pick your design (this is the fallback)',
      'Use MediUX: Yes, and list your creators, best first',
      'Priority: MediUX'],
    settings: 'Settings, Library groups: the library default\'s From set to MediUX, with your design as the fallback. Creators in Settings, Artwork sources, MediUX.',
    note: 'A title moves up to a better-ranked creator\'s poster when one posts it.' },
  { name: 'Your design first, MediUX before TMDb, TVDB and Fanart',
    want: 'Every title gets your design. When it can\'t be made (no textless poster or logo), the poster with text comes from your MediUX creators first.',
    guide: ['Automatic posters: tick the library and pick your design',
      'Use MediUX: Yes, and list your creators',
      'Priority: your design first, and tick "take the artwork from your MediUX creators first"',
      'When your design can\'t be made: Use a poster with text'],
    settings: 'Settings, Library groups: the library default\'s From set to Simposter design. Settings, Artwork sources, API source priority (advanced): MediUX at the top.',
    note: 'MediUX posters have text, so your design still takes its textless poster from TMDb, TVDB or Fanart. That poster stays until you send the title again. To have Simposter switch by itself, use "Use another design" with System, Tasks, Retry titles waiting for art on.' },
  { name: 'A TV library with MediUX sets only',
    want: 'Shows and their seasons only ever get posters from MediUX sets. A show none of your creators has keeps the poster it has.',
    guide: ['Automatic posters: leave the TV library unticked',
      'Use MediUX: Yes, and list your creators',
      'Priority: MediUX',
      'Webhooks: set up Sonarr so new shows get theirs straight away'],
    settings: 'Settings, Library groups: the TV library default\'s From set to MediUX, If missing set to keep the server\'s poster.',
    note: 'To have one show follow a set you picked yourself, open it and press Import + follow.' },
]

// Which plan wins, first match first (poster_mode.resolve, mediux_follow, piece_plan).
const ORDER: [string, string][] = [
  ["You set the title to Don't touch or Server's poster", 'That is kept'],
  ['The title follows a MediUX set you imported', 'The set sends its pieces'],
  ['You set another plan on the title', 'That plan'],
  ['Tag rules match', "The most hands-off one: Don't touch, then MediUX or Server's poster, then Simposter design. On a tie, the higher rule"],
  ['Nothing above', 'The library default'],
]
const MISSING: [string, string, string][] = [
  ['Simposter design', "The rule's design, else the library's", "The design's own fallback: a poster with text, another design, or nothing"],
  ['MediUX', 'Your best-ranked creator who has it', "If missing: the title's choice, then the rule's, then the library's"],
  ["Server's poster + overlays", "The server's poster with overlays", 'Nothing'],
  ["Don't touch", 'Nothing', 'Nothing'],
]

const MORE_TIPS: Tip[] = [
  { title: 'A design that can\'t be made yet',
    how: 'Titles that got another design, no logo or nothing at all are tried again when Retry is on. A poster with text stays until you send again. Set what they get in the design\'s fallback settings.',
    where: 'Activity, Waiting for art' },
  { title: 'Someone changed a poster on the server',
    how: 'Choose per library or per title: put our poster back, draw the overlays again, or leave it. Changes are listed so you can review them.',
    where: 'Activity, Changed on server' },
  { title: 'Overlays on any poster',
    how: 'Ratings, resolution and other badges can go on your design, a MediUX poster or the server\'s own poster.',
    where: 'Designs, overlays' },
  { title: 'Overlays that stay current',
    how: 'Ratings and other badges can be redrawn on a schedule, so they follow what your servers report.',
    where: 'System, Tasks' },
]
</script>

<template>
  <div class="help-page">
    <PageHeader flush title="Help" subtitle="Tips for setting up your posters, the guides, and where to ask for help." />

    <section class="help-card">
      <h2>Guides</h2>
      <div class="help-actions">
        <button v-if="hasServer && hasGroups" type="button" class="help-btn primary" @click="showPosterGuide = true">Poster setup guide</button>
        <button type="button" class="help-btn" @click="showQuickGuide = true">Tour of the pages</button>
        <button type="button" class="help-btn" @click="showChangelog = true">What's new</button>
        <a class="help-btn" :href="docsUrl" target="_blank" rel="noopener">Docs</a>
      </div>
      <p v-if="!(hasServer && hasGroups)" class="help-note">The poster setup guide appears once a media server and a library are set up.</p>
    </section>

    <section class="help-card">
      <h2>Ways to set up your posters</h2>
      <p class="help-note">Mix them freely: a library plan for most titles, and your own pick for the few you care about.</p>
      <div class="tips">
        <div v-for="t in POSTER_TIPS" :key="t.title" class="tip">
          <strong>{{ t.title }}</strong>
          <p>{{ t.how }}</p>
          <span class="tip-where">{{ t.where }}</span>
        </div>
      </div>
    </section>

    <section class="help-card">
      <h2>Examples</h2>
      <p class="help-note">Each library can have its own. Answer the poster setup guide like this, or set it by hand where it says.</p>
      <div class="examples">
        <div v-for="(e, i) in EXAMPLES" :key="e.name" class="example">
          <span class="ex-tag">Library {{ 'ABC'[i] }}</span>
          <strong>{{ e.name }}</strong>
          <p>{{ e.want }}</p>
          <span class="ex-label">In the guide</span>
          <ol><li v-for="g in e.guide" :key="g">{{ g }}</li></ol>
          <span class="ex-label">Or by hand</span>
          <p>{{ e.settings }}</p>
          <p v-if="e.note" class="ex-note">{{ e.note }}</p>
        </div>
      </div>
    </section>

    <section class="help-card">
      <h2>What decides a poster</h2>
      <p class="help-note">The first line that fits wins. Season posters, backdrops, thumb art and title cards are each decided the same way, on their own.</p>
      <div class="help-scroll"><table class="help-table">
        <thead><tr><th></th><th>If</th><th>Then</th></tr></thead>
        <tbody><tr v-for="(o, i) in ORDER" :key="i"><td>{{ i + 1 }}</td><td>{{ o[0] }}</td><td>{{ o[1] }}</td></tr></tbody>
      </table></div>
      <h3 class="help-sub">And when the art isn't there</h3>
      <div class="help-scroll"><table class="help-table">
        <thead><tr><th>Plan</th><th>First choice</th><th>If that is missing</th></tr></thead>
        <tbody><tr v-for="m in MISSING" :key="m[0]"><td>{{ m[0] }}</td><td>{{ m[1] }}</td><td>{{ m[2] }}</td></tr></tbody>
      </table></div>
    </section>

    <section class="help-card">
      <h2>Good to know</h2>
      <div class="tips">
        <div v-for="t in MORE_TIPS" :key="t.title" class="tip">
          <strong>{{ t.title }}</strong>
          <p>{{ t.how }}</p>
          <span class="tip-where">{{ t.where }}</span>
        </div>
      </div>
    </section>

    <section class="help-card">
      <h2>Keyboard</h2>
      <div class="tips">
        <div class="tip"><strong><kbd>/</kbd> Search</strong><p>From any page.</p></div>
        <div class="tip"><strong><kbd>S</kbd> Select titles</strong><p>On Movies and TV Shows.</p></div>
        <div class="tip"><strong><kbd>←</kbd> <kbd>→</kbd> Previous or next title</strong><p>On a title's page, in the order of the list you came from.</p></div>
        <div class="tip"><strong><kbd>Esc</kbd> Back</strong><p>Closes a title or a window. No shortcut sends anything.</p></div>
      </div>
    </section>

    <section class="help-card">
      <h2>Found a bug or have an idea?</h2>
      <p>Simposter is built in the open on GitHub. Reports and ideas are welcome. You need a GitHub account to post.</p>
      <div class="help-actions">
        <a class="help-btn" :href="bugUrl" target="_blank" rel="noopener">Report a bug</a>
        <a class="help-btn" :href="featureUrl" target="_blank" rel="noopener">Request a feature</a>
        <a class="help-btn" :href="`${REPO}/issues`" target="_blank" rel="noopener">See open issues</a>
        <button type="button" class="help-btn" @click="copyDetails">{{ copied ? 'Copied' : 'Copy version details' }}</button>
      </div>
      <p class="help-note">You're on {{ APP_VERSION }}. For a bug, the lines from Logs around the time it happened help a lot. Check it for anything private before posting.</p>
    </section>

    <section class="help-card">
      <h2>Credits</h2>
      <p class="help-note">This product uses the TMDB API but is not endorsed or certified by TMDB. Artwork and title details come from <a href="https://www.themoviedb.org/" target="_blank" rel="noopener">TMDB</a>, with more art from Fanart.tv, TVDB and MediUX, and ratings from the services you connect.</p>
      <p class="help-note">Studio, network and streaming logos are from the "Studio Icons - Coloured - Modded" pack by <a href="https://github.com/lynxstrike/lynxstrike.repo" target="_blank" rel="noopener">lynxstrike</a>, based on Kodi's studio icons, licensed <a href="https://creativecommons.org/licenses/by-sa/3.0/us/" target="_blank" rel="noopener">CC BY-SA 3.0 US</a> and kept in simposter-assets. The logos themselves are their owners' trademarks.</p>
    </section>

    <PosterSetupGuide v-if="showPosterGuide" @close="onPosterGuideClose" />
    <QuickStartGuide v-if="showQuickGuide" :serverless="!hasServer" @done="showQuickGuide = false" />
    <ChangelogModal :visible="showChangelog" @close="showChangelog = false" />
  </div>
</template>

<style scoped>
kbd { padding: 1px 6px; border: 1px solid var(--border); border-radius: 4px; font: inherit; font-size: var(--fs-meta); }
.help-scroll { overflow-x: auto; }
.help-table { width: 100%; min-width: 440px; border-collapse: collapse; font-size: var(--fs-small); }
.help-table th, .help-table td { padding: 8px 12px 8px 0; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); }
.help-table th { color: var(--text-secondary); font-weight: 500; }
.help-sub { margin: var(--space-4) 0 var(--space-2); font-size: var(--fs-body); font-weight: 600; }
.help-page { display: flex; flex-direction: column; gap: 16px; }
.help-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; }
.help-card h2 { margin: 0 0 8px; font-size: 1.05rem; }
.help-card > p { margin: 0 0 10px; color: var(--text-secondary); }
.help-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.help-btn { display: inline-flex; align-items: center; padding: 7px 14px; border-radius: 8px; border: 1px solid var(--border);
  background: transparent; color: inherit; font: inherit; cursor: pointer; text-decoration: none; }
.help-btn:hover { border-color: var(--accent); }
.help-btn.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.help-note { margin: 10px 0 0; font-size: 0.85em; color: var(--text-secondary); }
.help-card > .help-note:first-of-type { margin-top: 0; margin-bottom: 10px; }
.tips { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.tip { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; }
.tip p { margin: 0; font-size: 0.9em; color: var(--text-secondary); }
.tip-where { margin-top: auto; font-size: 0.8em; color: var(--accent); }
.examples { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 10px; }
.example { border: 1px solid var(--border); border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 6px; }
.example p { margin: 0; font-size: 0.9em; color: var(--text-secondary); }
.example ol { margin: 0; padding-left: 18px; font-size: 0.9em; display: flex; flex-direction: column; gap: 2px; }
.ex-tag { align-self: flex-start; font-size: 0.75em; padding: 2px 8px; border-radius: 999px; background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--accent); }
.ex-label { margin-top: 4px; font-size: 0.75em; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-secondary); }
.example .ex-note { font-size: 0.82em; font-style: italic; }
</style>
