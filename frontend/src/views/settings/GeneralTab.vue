<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { useServerless } from '@/composables/useServerless'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import ArtworkSources from '@/components/settings/ArtworkSources.vue'
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'

const props = defineProps<{
  theme: string
  posterDensity: number
  deduplicateMovies: boolean
  defaultSort: string
  timezone: string
  uiAnimations?: boolean
  tmdbApiKey: string
  tvdbApiKey: string
  fanartApiKey: string
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  testingKeys?: Record<string, boolean>
  apiKeyTestResults?: Record<string, string>
  // Which tab this instance is: General (appearance, display, API keys) or
  // Ratings & Lists (rating sources and list services). One component so the
  // key test / sign-in logic isn't duplicated.
  part?: 'general' | 'sources'
  // The page's staged API Priority Order (unsaved edits included), for the
  // MediUX creator note.
  apiOrder?: string[]
}>()

const emit = defineEmits<{
  'update:theme': [value: string]
  'update:posterDensity': [value: number]
  'update:deduplicateMovies': [value: boolean]
  'update:defaultSort': [value: string]
  'update:timezone': [value: string]
  'update:uiAnimations': [value: boolean]
  'update:tmdbApiKey': [value: string]
  'update:tvdbApiKey': [value: string]
  'update:fanartApiKey': [value: string]
  'update:apiOrder': [value: string[]]
  'test-api-key': [keyType: string, apiKey: string]
  'save': []
}>()

const localTheme = computed({
  get: () => props.theme,
  set: (val) => emit('update:theme', val)
})

const localPosterDensity = computed({
  get: () => props.posterDensity,
  set: (val) => emit('update:posterDensity', val)
})

const localDeduplicateMovies = computed({
  get: () => props.deduplicateMovies,
  set: (val) => emit('update:deduplicateMovies', val)
})

const localDefaultSort = computed({
  get: () => props.defaultSort,
  set: (val) => emit('update:defaultSort', val)
})

const localTimezone = computed({
  get: () => props.timezone,
  set: (val) => emit('update:timezone', val)
})

const localUiAnimations = computed({
  get: () => !!props.uiAnimations,
  set: (val) => emit('update:uiAnimations', val)
})

const localTmdbApiKey = computed({
  get: () => props.tmdbApiKey,
  set: (val) => emit('update:tmdbApiKey', val)
})

const localTvdbApiKey = computed({
  get: () => props.tvdbApiKey,
  set: (val) => emit('update:tvdbApiKey', val)
})

const settingsStore = useSettingsStore()
const { serverless } = useServerless()
// ---- MediUX (poster sets). The key is personal; nothing is filled in by default.
function setKey(id: 'tmdb' | 'tvdb' | 'fanart', value: string) {
  if (id === 'tmdb') localTmdbApiKey.value = value
  else if (id === 'tvdb') localTvdbApiKey.value = value
  else localFanartApiKey.value = value
}
const mdxTesting = ref(false)

// MediUX creator ranking (Quirk #250). Edits the store directly like the key above;
// the page-wide Save sends it.
const MAX_CREATORS = 5
const newCreator = ref('')
const mdxRanking = computed(() => settingsStore.mediux.value.creatorRanking || [])
const mediuxNotFirst = computed(() => (props.apiOrder ?? settingsStore.apiOrder.value)[0] !== 'mediux')
function setRanking(list: string[]) {
  settingsStore.mediux.value = { ...settingsStore.mediux.value, creatorRanking: list }
}
function addCreator() {
  const name = newCreator.value.trim()
  if (!name || mdxRanking.value.length >= MAX_CREATORS) return
  if (mdxRanking.value.some(c => c.toLowerCase() === name.toLowerCase())) { newCreator.value = ''; return }
  setRanking([...mdxRanking.value, name])
  newCreator.value = ''
}
function removeCreator(i: number) {
  setRanking(mdxRanking.value.filter((_, j) => j !== i))
}
function moveCreator(i: number, dir: -1 | 1) {
  const j = i + dir
  const list = [...mdxRanking.value]
  if (j < 0 || j >= list.length) return
  const a = list[i] as string
  list[i] = list[j] as string
  list[j] = a
  setRanking(list)
}
const retryUnrankedDays = computed({
  get: () => settingsStore.mediux.value.retryUnrankedDays ?? 90,
  set: (v: number) => {
    const n = Math.max(1, Math.min(365, Math.round(Number(v) || 90)))
    settingsStore.mediux.value = { ...settingsStore.mediux.value, retryUnrankedDays: n }
  },
})
const retryUnranked = computed({
  get: () => !!settingsStore.mediux.value.retryUnranked,
  set: (v: boolean) => { settingsStore.mediux.value = { ...settingsStore.mediux.value, retryUnranked: v } },
})
// pr-116 edits: followed sets switch to a higher-ranked creator's set (mediux_upgrade).
const switchToRanked = computed({
  get: () => !!settingsStore.mediux.value.switchToRanked,
  set: (v: boolean) => { settingsStore.mediux.value = { ...settingsStore.mediux.value, switchToRanked: v } },
})
const switchHandPicked = computed({
  get: () => !!settingsStore.mediux.value.switchHandPicked,
  set: (v: boolean) => { settingsStore.mediux.value = { ...settingsStore.mediux.value, switchHandPicked: v } },
})
const mdxTest = ref<{ ok: boolean; message: string } | null>(null)
async function testMediux() {
  mdxTesting.value = true
  mdxTest.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/test-mediux`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
    const data = await res.json()
    mdxTest.value = { ok: !!data.ok, message: (data.ok ? '✓ ' : 'Error: ') + (data.message || 'No answer') }
  } catch {
    mdxTest.value = { ok: false, message: 'Error: could not reach the server' }
  }
  mdxTesting.value = false
}

// MediUX follow check now (the scheduled one runs daily around 4 AM)
const mdxChecking = ref(false)
const mdxCheck = ref<{ ok: boolean; message: string } | null>(null)
async function checkMediuxNow() {
  mdxChecking.value = true
  mdxCheck.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/mediux-follow/check`, { method: 'POST' })
    const data = res.ok ? await res.json() : null
    if (!data) mdxCheck.value = { ok: false, message: `Couldn't start the check (error ${res.status}).` }
    else if (data.started) mdxCheck.value = { ok: true, message: 'Checking your MediUX titles now. New posters are sent as they turn up.' }
    else if (data.reason === 'off') mdxCheck.value = { ok: false, message: 'MediUX is off. Switch it on above and save first.' }
    else mdxCheck.value = { ok: true, message: 'A MediUX check is already running. New posters are sent as it finds them.' }
  } catch {
    mdxCheck.value = { ok: false, message: "Couldn't reach Simposter to start the check." }
  }
  mdxChecking.value = false
}

const localFanartApiKey = computed({
  get: () => props.fanartApiKey,
  set: (val) => emit('update:fanartApiKey', val)
})

// Common timezones list
const TIMEZONE_LIST = [
  { value: 'UTC', label: 'UTC (Coordinated Universal Time)' },
  { value: 'America/New_York', label: 'Eastern Time (US & Canada)' },
  { value: 'America/Chicago', label: 'Central Time (US & Canada)' },
  { value: 'America/Denver', label: 'Mountain Time (US & Canada)' },
  { value: 'America/Los_Angeles', label: 'Pacific Time (US & Canada)' },
  { value: 'America/Toronto', label: 'Toronto' },
  { value: 'America/Vancouver', label: 'Vancouver' },
  { value: 'America/Anchorage', label: 'Alaska' },
  { value: 'Pacific/Honolulu', label: 'Hawaii' },
  { value: 'America/Sao_Paulo', label: 'São Paulo' },
  { value: 'America/Argentina/Buenos_Aires', label: 'Buenos Aires' },
  { value: 'Europe/London', label: 'London' },
  { value: 'Europe/Paris', label: 'Paris' },
  { value: 'Europe/Berlin', label: 'Berlin' },
  { value: 'Europe/Amsterdam', label: 'Amsterdam' },
  { value: 'Europe/Rome', label: 'Rome' },
  { value: 'Europe/Madrid', label: 'Madrid' },
  { value: 'Europe/Stockholm', label: 'Stockholm' },
  { value: 'Europe/Athens', label: 'Athens, Istanbul' },
  { value: 'Europe/Moscow', label: 'Moscow' },
  { value: 'Asia/Dubai', label: 'Dubai' },
  { value: 'Asia/Kolkata', label: 'India' },
  { value: 'Asia/Bangkok', label: 'Bangkok' },
  { value: 'Asia/Singapore', label: 'Singapore' },
  { value: 'Asia/Shanghai', label: 'Beijing, Shanghai' },
  { value: 'Asia/Hong_Kong', label: 'Hong Kong' },
  { value: 'Asia/Tokyo', label: 'Tokyo' },
  { value: 'Asia/Seoul', label: 'Seoul' },
  { value: 'Australia/Perth', label: 'Perth' },
  { value: 'Australia/Sydney', label: 'Sydney' },
  { value: 'Australia/Melbourne', label: 'Melbourne' },
  { value: 'Pacific/Auckland', label: 'Auckland' },
]

// Include any currently-saved timezone that isn't in the standard list
const timezones = computed(() => {
  const known = new Set(TIMEZONE_LIST.map(t => t.value))
  const current = props.timezone
  const detected = Intl.DateTimeFormat().resolvedOptions().timeZone
  const extras: { value: string; label: string }[] = []
  for (const tz of [current, detected]) {
    if (tz && !known.has(tz)) {
      known.add(tz)
      extras.push({ value: tz, label: tz })
    }
  }
  return extras.length ? [...extras, ...TIMEZONE_LIST] : TIMEZONE_LIST
})
</script>

<template>
  <div class="tab-content">
    <template v-if="!part || part === 'general'">
      <SettingsCard title="Appearance" :unsaved="changed?.appearance || changed?.animations">
        <SettingsRow label="Theme">
          <template #default="{ id }">
            <select :id="id" v-model="localTheme">
              <option value="neon">Neon</option>
              <option value="slate">Slate</option>
              <option value="dracula">Dracula</option>
              <option value="nord">Nord</option>
              <option value="oled">OLED</option>
              <option value="light">Light</option>
            </select>
          </template>
        </SettingsRow>
        <SettingsRow label="Items per page" help="Posters per page in the library grid.">
          <template #default="{ id }">
            <input :id="id" v-model.number="localPosterDensity" type="range" min="10" max="100" step="1" />
            <output>{{ localPosterDensity }}</output>
          </template>
        </SettingsRow>
        <SettingsRow label="UI animations" help="Pages slide in, posters fade in and things that change light up. Applies to every browser once you save."
          more="Posters lift when you point at them, windows grow into place, a poster that was just replaced glows, a poster plan badge pops when it changes, a new editor preview fades in, and the Try a title table lights up the rows your ticks changed. Background jobs slide in and out of the activity tray, which pulses when one finishes (red if it failed). Messages slide away when they go and show how long they'll stay. Libraries show placeholder posters while they load. Stays off if your computer is set to reduce motion.">
          <template #default="{ id }"><input :id="id" v-model="localUiAnimations" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Timezone" help="For schedules and History times.">
          <template #default="{ id }">
            <select :id="id" v-model="localTimezone">
              <option v-for="tz in timezones" :key="tz.value" :value="tz.value">{{ tz.label }}</option>
            </select>
          </template>
        </SettingsRow>
      </SettingsCard>

      <SettingsCard title="Library display" :unsaved="changed?.libraryDisplay">
        <SettingsRow label="Hide duplicate movies (multiple editions)" help="Show only the newest edition (Extended, Director's Cut…).">
          <template #default="{ id }">
            <input :id="id" v-model="localDeduplicateMovies" type="checkbox" role="switch" />
          </template>
        </SettingsRow>
        <SettingsRow label="Default sort order" help="For the library and Batch Edit.">
          <template #default="{ id }">
            <select :id="id" v-model="localDefaultSort">
              <option value="title-asc">Title (A-Z)</option>
              <option value="title-desc">Title (Z-A)</option>
              <option value="year-desc">Year (Newest First)</option>
              <option value="year-asc">Year (Oldest First)</option>
              <option value="added-desc">Recently Added</option>
              <option value="added-asc">Oldest Added</option>
            </select>
          </template>
        </SettingsRow>
      </SettingsCard>
    </template>

    <template v-if="part === 'sources'">
      <ArtworkSources
        :order="apiOrder || []"
        :keys="{ tmdb: localTmdbApiKey, tvdb: localTvdbApiKey, fanart: localFanartApiKey }"
        :mediux-on="settingsStore.mediux.value.enabled"
        :mediux-small="!!settingsStore.mediux.value.optimizedImages"
        :testing="testingKeys"
        :results="apiKeyTestResults"
        :mediux-testing="mdxTesting"
        :mediux-result="mdxTest"
        :unsaved="changed?.apiKeys || changed?.mediux"
        @update:order="emit('update:apiOrder', $event)"
        @key="setKey"
        @mediux="settingsStore.mediux.value.enabled = $event"
        @mediux-small="settingsStore.mediux.value = { ...settingsStore.mediux.value, optimizedImages: $event }"
        @test="(id, value) => emit('test-api-key', id, value)"
        @test-mediux="testMediux"
      />

      <SettingsCard v-if="settingsStore.mediux.value.enabled" title="MediUX" :unsaved="changed?.mediux">
        <template v-if="settingsStore.mediux.value.enabled">
          <SettingsRow label="Preferred MediUX creators" group wide
            help="Up to 5, best first. Their sets are tried first. With none listed, MediUX takes each title's most popular set."
            more="Titles keep retrying until they get the top creator available. Retrying needs &quot;Retry titles waiting for art&quot; on (System → Tasks).">
            <div class="mdx-ranking">
              <ol v-if="mdxRanking.length" class="mdx-ranking-list">
                <li v-for="(c, i) in mdxRanking" :key="c" class="mdx-ranking-item">
                  <span class="mdx-rank">#{{ i + 1 }}</span>
                  <span class="mdx-name">{{ c }}</span>
                  <UiButton size="sm" :disabled="i === 0" :aria-label="`Move ${c} up`" @click="moveCreator(i, -1)">↑</UiButton>
                  <UiButton size="sm" :disabled="i === mdxRanking.length - 1" :aria-label="`Move ${c} down`" @click="moveCreator(i, 1)">↓</UiButton>
                  <UiButton size="sm" :aria-label="`Remove ${c}`" @click="removeCreator(i)">✕</UiButton>
                </li>
              </ol>
              <div v-if="mdxRanking.length < MAX_CREATORS" class="inline">
                <input v-model="newCreator" type="text" aria-label="MediUX username" placeholder="MediUX username" @keydown.enter.prevent="addCreator" />
                <UiButton :disabled="!newCreator.trim()" @click="addCreator">Add</UiButton>
              </div>
              <span v-if="mdxRanking.length && mediuxNotFirst" class="help-text warn">MediUX has to be first in the list above for these to be used. <button type="button" class="link-btn" @click="emit('update:apiOrder', ['mediux', ...(apiOrder || []).filter(x => x !== 'mediux')])">Put it first</button></span>
            </div>
          </SettingsRow>
          <SettingsRow label="Keep retrying titles without a ranked creator" advanced :changed="retryUnranked"
            help="Also titles that don't have a ranked creator's poster yet.">
            <template #default="{ id }"><input :id="id" v-model="retryUnranked" type="checkbox" role="switch" /></template>
          </SettingsRow>
          <SettingsRow label="Retry unranked titles for (days)" advanced :changed="retryUnrankedDays !== 90">
            <template #default="{ id }"><input :id="id" v-model.number="retryUnrankedDays" type="number" min="1" max="365" :disabled="!retryUnranked" /></template>
          </SettingsRow>
          <SettingsRow label="Switch followed sets to a higher-ranked creator" advanced :changed="switchToRanked"
            help="The nightly check imports a better creator's set and follows it instead, and you get a notification."
            more="Creators not in this list are never switched to. Pieces you stopped or changed by hand and title cards you picked by hand stay as they are. Anything the new set doesn't have stays on the old set, or gets the show's Batch Edit fill, until the new creator adds it. MediUX titles already work this way.">
            <template #default="{ id }"><input :id="id" v-model="switchToRanked" type="checkbox" role="switch" /></template>
          </SettingsRow>
          <SettingsRow label="Switch sets I picked myself too" advanced :changed="switchHandPicked"
            help="Off: a set you import in a title's window, or with Batch Edit's One creator, stays."
            more="Simposter knows a set was picked this way only from this version on.">
            <template #default="{ id }"><input :id="id" v-model="switchHandPicked" type="checkbox" role="switch" :disabled="!switchToRanked" /></template>
          </SettingsRow>
          <SettingsRow label="Check MediUX now" group help="Followed sets and MediUX titles are checked every night around 4 AM.">
            <UiButton :busy="mdxChecking" @click="checkMediuxNow">{{ mdxChecking ? 'Starting...' : 'Check now' }}</UiButton>
            <template v-if="mdxCheck" #below><span :class="['api-test-result', mdxCheck.ok ? 'success' : 'error']">{{ mdxCheck.message }}</span></template>
          </SettingsRow>
        </template>
      </SettingsCard>

    </template>

  </div>
</template>

<style scoped>
.api-test-result { font-size: var(--fs-small); }
.api-test-result.success { color: var(--success); }
.api-test-result.error { color: var(--danger); }
.warn { color: var(--warning); }
.inline { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.inline input { flex: 1 1 200px; }
.mdx-ranking { display: flex; flex-direction: column; gap: var(--space-2); width: 100%; max-width: 420px; }
.mdx-ranking-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.mdx-ranking-item { display: flex; align-items: center; gap: var(--space-2); }
.mdx-rank { color: var(--text-tertiary); font-size: var(--fs-small); }
.mdx-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
</style>
