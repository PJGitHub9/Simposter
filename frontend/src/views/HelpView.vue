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
    how: 'Run the poster setup guide, or set the Poster plan in the library\'s Library default. New titles get it too.',
    where: 'Settings → Libraries → the library\'s Edit' },
  { title: 'One title done differently',
    how: 'Open the title and change Poster from in the Poster plan card. A plan set by hand always wins over the library\'s.',
    where: 'Click a poster, Poster plan card' },
  { title: 'Follow a MediUX set for one title',
    how: 'Open the title window, pick the set and press Import + follow. When the creator updates the set, the new posters come in on their own.',
    where: 'Click a poster, MediUX sets' },
  { title: 'Get pieces a set doesn\'t have yet',
    how: 'Pick the set, then tick a piece it lacks, such as title cards or a logo. It says Follow when added, and comes in when the creator adds it.',
    where: 'Click a poster, MediUX sets, After import' },
  { title: settings.plexActive.value ? 'A group of titles by label or tag' : 'A group of titles by tag',
    how: 'Add a rule: titles with a ' + (settings.plexActive.value ? 'Plex label or a ' : '') + 'Radarr/Sonarr tag get another plan, for example Keep server poster.',
    where: 'Settings → Libraries → the library\'s Edit → Rules' },
  { title: 'Many titles at once',
    how: 'Tick the titles, then Set poster plan. Or generate posters for all of them with one preset.',
    where: 'Batch Edit' },
  { title: 'See which plan each title has',
    how: 'Use the Mode filter above the grid. The badge on each poster shows its plan; hover for details.',
    where: 'Movies or TV Shows grid' },
])
interface Example { name: string; want: string; guide: string[]; settings: string; note?: string }
const EXAMPLES: Example[] = [
  { name: 'MediUX (auto pick), your design as the fallback',
    want: 'Every title gets a MediUX poster from your favourite creators. A title none of them has gets your design until one of them posts it.',
    guide: ['Automatic posters: tick the library and pick your preset (this is the fallback)',
      'Use MediUX: Yes, and list your creators, best first',
      'Priority: MediUX (auto pick)'],
    settings: 'Settings → Libraries: Poster plan set to MediUX (auto pick), Design preset set to your preset. Creators in Settings → Sources → MediUX.',
    note: 'A title moves up to a better-ranked creator\'s poster when one posts it.' },
  { name: 'Your design first, MediUX before TMDb, TVDB and Fanart',
    want: 'Every title gets your design. When it can\'t be made (no textless poster or logo), the poster with text comes from your MediUX creators first.',
    guide: ['Automatic posters: tick the library and pick your preset',
      'Use MediUX: Yes, and list your creators',
      'Priority: your preset first, and tick "take the artwork from your MediUX creators first"',
      'When your preset can\'t be made: Use a poster with text'],
    settings: 'Settings → Libraries: Poster plan set to Simposter design. Settings → Advanced → API Source Priority: MediUX at the top.',
    note: 'MediUX posters have text, so your design still takes its textless poster from TMDb, TVDB or Fanart. To switch to your design once it can be made, turn on Retry until the preset can be met in Settings → Automation.' },
  { name: 'A TV library with MediUX sets only',
    want: 'Shows and their seasons only ever get posters from MediUX sets. A show none of your creators has keeps the poster it has.',
    guide: ['Automatic posters: leave the TV library unticked',
      'Use MediUX: Yes, and list your creators',
      'Priority: MediUX (auto pick)',
      'Webhooks: set up Sonarr so new shows get theirs straight away'],
    settings: 'Settings → Libraries: the TV library\'s Poster plan set to MediUX (auto pick), Also check for new titles when a library scan runs unticked.',
    note: 'To have one show follow a set you picked yourself, open it and press Import + follow.' },
]

const MORE_TIPS: Tip[] = [
  { title: 'A preset that can\'t be made yet',
    how: 'Titles with no textless poster or logo wait in the retry queue and switch to your preset once one exists. Set what they get meanwhile in the preset\'s Fallback tab.',
    where: 'History, Retry Queue' },
  { title: 'Someone changed a poster on the server',
    how: 'Choose per library or per title: put our poster back, draw the overlays again, or leave it. Changes are listed so you can review them.',
    where: 'History, Changed Outside Simposter' },
  { title: 'Overlays on any poster',
    how: 'Ratings, resolution and other badges can go on your design, a MediUX poster or the server\'s own poster.',
    where: 'Overlays, then a preset' },
]
</script>

<template>
  <div class="help-page">
    <header class="help-head">
      <h1>Help</h1>
      <p>Tips for setting up your posters, the guides, and where to ask for help.</p>
    </header>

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
      <h2>Found a bug or have an idea?</h2>
      <p>Simposter is built in the open on GitHub. Reports and ideas are welcome. You need a GitHub account to post.</p>
      <div class="help-actions">
        <a class="help-btn" :href="bugUrl" target="_blank" rel="noopener">Report a bug</a>
        <a class="help-btn" :href="featureUrl" target="_blank" rel="noopener">Request a feature</a>
        <a class="help-btn" :href="`${REPO}/issues`" target="_blank" rel="noopener">See open issues</a>
        <button type="button" class="help-btn" @click="copyDetails">{{ copied ? 'Copied' : 'Copy version details' }}</button>
      </div>
      <p class="help-note">You're on {{ APP_VERSION }}. For a bug, the lines from the Logs page around the time it happened help a lot. Check it for anything private before posting.</p>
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
.help-page { max-width: 1000px; margin: 0 auto; padding: 24px 20px 48px; display: flex; flex-direction: column; gap: 16px; }
.help-head h1 { margin: 0 0 4px; font-size: 1.5rem; }
.help-head p { margin: 0; color: var(--text-secondary, #9aa4b2); }
.help-card { background: var(--surface, rgba(255,255,255,0.03)); border: 1px solid var(--border, rgba(255,255,255,0.08)); border-radius: 12px; padding: 16px 18px; }
.help-card h2 { margin: 0 0 8px; font-size: 1.05rem; }
.help-card > p { margin: 0 0 10px; color: var(--text-secondary, #9aa4b2); }
.help-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.help-btn { display: inline-flex; align-items: center; padding: 7px 14px; border-radius: 8px; border: 1px solid var(--border, rgba(255,255,255,0.15));
  background: transparent; color: inherit; font: inherit; cursor: pointer; text-decoration: none; }
.help-btn:hover { border-color: var(--accent, #3ddbb0); }
.help-btn.primary { background: var(--accent, #3ddbb0); border-color: var(--accent, #3ddbb0); color: #04110d; font-weight: 600; }
.help-note { margin: 10px 0 0; font-size: 0.85em; color: var(--text-secondary, #9aa4b2); }
.help-card > .help-note:first-of-type { margin-top: 0; margin-bottom: 10px; }
.tips { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.tip { border: 1px solid var(--border, rgba(255,255,255,0.08)); border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; }
.tip p { margin: 0; font-size: 0.9em; color: var(--text-secondary, #9aa4b2); }
.tip-where { margin-top: auto; font-size: 0.8em; color: var(--accent, #3ddbb0); }
.examples { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 10px; }
.example { border: 1px solid var(--border, rgba(255,255,255,0.08)); border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 6px; }
.example p { margin: 0; font-size: 0.9em; color: var(--text-secondary, #9aa4b2); }
.example ol { margin: 0; padding-left: 18px; font-size: 0.9em; display: flex; flex-direction: column; gap: 2px; }
.ex-tag { align-self: flex-start; font-size: 0.75em; padding: 2px 8px; border-radius: 999px; background: rgba(61,219,176,0.12); color: var(--accent, #3ddbb0); }
.ex-label { margin-top: 4px; font-size: 0.75em; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-secondary, #9aa4b2); }
.example .ex-note { font-size: 0.82em; font-style: italic; }
</style>
