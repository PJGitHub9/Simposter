<script setup lang="ts">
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
const docsUrl = `${REPO}/blob/main/docs/USER_GUIDE.md`

const copied = ref(false)
async function copyDetails() {
  const text = `Simposter ${APP_VERSION}\nBrowser: ${navigator.userAgent}`
  try {
    await navigator.clipboard.writeText(text)
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch { /* clipboard blocked (plain http): the version is shown on the page */ }
}

interface Tip { title: string; how: string; where: string }
const POSTER_TIPS: Tip[] = [
  { title: 'Same poster plan for a whole library',
    how: 'Run the poster setup guide, or set Every title in the library\'s Poster plan. New titles get it too.',
    where: 'Settings, Libraries, the library\'s Edit' },
  { title: 'One title done differently',
    how: 'Open the title and change Poster from in the Poster plan card. A plan set by hand always wins over the library\'s.',
    where: 'Click a poster, Poster plan card' },
  { title: 'Follow a MediUX set for one title',
    how: 'Open the title window, pick the set and press Use this set. When the creator updates the set, the new posters come in on their own.',
    where: 'Click a poster, MediUX sets' },
  { title: 'A group of titles by label or tag',
    how: 'Add a rule: titles with a Plex label or a Radarr/Sonarr tag get another plan, for example Keep server poster.',
    where: 'Settings, Libraries, the library\'s Edit, Rules' },
  { title: 'Many titles at once',
    how: 'Tick the titles, then Set poster plan. Or generate posters for all of them with one preset.',
    where: 'Batch Edit' },
  { title: 'See which plan each title has',
    how: 'Use the Mode filter above the grid. The badge on each poster shows its plan; hover for details.',
    where: 'Movies or TV Shows grid' },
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
        <a class="help-btn" :href="docsUrl" target="_blank" rel="noopener">User guide</a>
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
</style>
