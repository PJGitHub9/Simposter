<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { useServerless } from '@/composables/useServerless'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{
  theme: string
  posterDensity: number
  deduplicateMovies: boolean
  defaultSort: string
  timezone: string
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
  part?: 'general' | 'ratings'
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
  'update:tmdbApiKey': [value: string]
  'update:tvdbApiKey': [value: string]
  'update:fanartApiKey': [value: string]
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

const localTmdbApiKey = computed({
  get: () => props.tmdbApiKey,
  set: (val) => emit('update:tmdbApiKey', val)
})

const localTvdbApiKey = computed({
  get: () => props.tvdbApiKey,
  set: (val) => emit('update:tvdbApiKey', val)
})

const settingsStore = useSettingsStore()
// Poster API switch (stored in the settings store; saved with the rest of Settings).
const posterApiEnabled = computed(() => !!settingsStore.posterApi.value.enabled)
function togglePosterApi(enabled: boolean) {
  settingsStore.posterApi.value = { ...settingsStore.posterApi.value, enabled }
}
// v2.2.0-beta.10: with the login on, the Poster API is refused until it has a key.
const posterApiNeedsKey = ref(false)
async function loadPosterApiKeyState() {
  try {
    const r = await fetch(`${getApiBase()}/api/poster-api/status`)
    if (!r.ok) return
    const s = await r.json()
    posterApiNeedsKey.value = !!s.login_requires_key && !s.key_set
  } catch { /* only a hint */ }
}
onMounted(loadPosterApiKeyState)
const { serverless } = useServerless()
// Audience/critic rating sources: the media server's own rating (read during
// scans, no key needed), TMDb's user score (audience only, uses the TMDb key
// you already have) or an MDBList source (backend/server_ratings.py).
const serverRatingSources = [
  { value: 'server', label: 'Your media server (first one that has it, else TMDb)' },
  { value: 'plex', label: 'Plex' },
  { value: 'jellyfin', label: 'Jellyfin / Emby' },
]
// v2.2.0-beta.12: only the servers you have, plus whatever is picked now.
const ratingNote = computed(() => {
  const kinds = (settingsStore.mediaServers.value || []).filter(s => s.enabled).map(s => s.type)
  const out: string[] = []
  if (settingsStore.plexActive.value) out.push("Plex uses the library's audience rating (as Kometa does).")
  if (kinds.includes('jellyfin') || kinds.includes('emby')) out.push('Jellyfin/Emby use the community rating.')
  return out.join(' ')
})
function shownServerSources(picked: string) {
  const kinds = (settingsStore.mediaServers.value || []).filter(s => s.enabled).map(s => s.type)
  return serverRatingSources.filter(s => s.value === picked || s.value === 'server'
    || (s.value === 'plex' ? settingsStore.plexActive.value : kinds.includes('jellyfin') || kinds.includes('emby')))
}
const SERVER_SOURCE_VALUES = new Set(serverRatingSources.map(s => s.value))
// With no media server the server choices can't produce anything. The backend
// then uses MDBList when there's a key (IMDb for audience, Rotten Tomatoes for
// critic, server_ratings.MDBLIST_FALLBACK), else TMDb for audience, so show
// that (no setting is changed just by opening this page). Picking something
// else saves normally.
const hasMdblistKey = computed(() => !!settingsStore.mdblist.value.apiKey)
const audienceSource = computed({
  get: () => {
    const v = settingsStore.mdblist.value.audienceRatingSource
    if (!(serverless.value && SERVER_SOURCE_VALUES.has(v))) return v
    return hasMdblistKey.value ? 'imdb' : 'tmdb'
  },
  set: (v: string) => { settingsStore.mdblist.value.audienceRatingSource = v },
})
const criticIsServerless = computed(() =>
  serverless.value && !hasMdblistKey.value && SERVER_SOURCE_VALUES.has(settingsStore.mdblist.value.criticRatingSource))
const criticSource = computed({
  get: () => {
    const v = settingsStore.mdblist.value.criticRatingSource
    return serverless.value && hasMdblistKey.value && SERVER_SOURCE_VALUES.has(v) ? 'tomatoes' : v
  },
  set: (v: string) => { settingsStore.mdblist.value.criticRatingSource = v },
})
const ratingSources = [
  { value: 'imdb', label: 'IMDb' },
  { value: 'tomatoes', label: 'Rotten Tomatoes (critics)' },
  { value: 'tomatoesaudience', label: 'Rotten Tomatoes (audience)' },
  { value: 'trakt', label: 'Trakt' },
  { value: 'metacritic', label: 'Metacritic' },
  { value: 'metacriticuser', label: 'Metacritic (users)' },
  { value: 'letterboxd', label: 'Letterboxd' },
  { value: 'myanimelist', label: 'MyAnimeList' },
  { value: 'score', label: 'MDBList score' },
]
// ---- List sources (WeTrakr, SIMKL, Floppy): key tests and "approve this code" sign-ins.
// Sign-in tokens live server-side (list_source_auth table), never in this page.
type ListProvider = 'wetrakr' | 'simkl' | 'floppy'
type SourceStatus = { configured: boolean; connected: boolean; username?: string | null }
type ConnectState = { userCode: string; url: string; urlComplete?: string | null }
const sourceStatus = ref<Record<string, SourceStatus>>({})
// One-word status for each folded source row (Settings density, v1.9.10).
function listStatus(p: 'wetrakr' | 'simkl', clientId: string | undefined) {
  if (sourceStatus.value[p]?.connected) return { text: 'Connected', on: true }
  return clientId ? { text: 'Client ID set', on: true } : { text: 'Not set', on: false }
}
const sourceTest = ref<Record<string, { ok: boolean; message: string } | null>>({})
const sourceTesting = ref<Record<string, boolean>>({})
const connectState = ref<Record<string, ConnectState | null>>({})
const connectError = ref<Record<string, string>>({})
const pollTimers: Record<string, number> = {}

async function loadSourceStatus() {
  try {
    const res = await fetch(`${getApiBase()}/api/list-sources/status`)
    if (res.ok) sourceStatus.value = await res.json()
  } catch { /* keep what we have */ }
}

async function testSource(provider: ListProvider) {
  sourceTesting.value = { ...sourceTesting.value, [provider]: true }
  sourceTest.value = { ...sourceTest.value, [provider]: null }
  const body = provider === 'floppy'
    ? { url: settingsStore.floppy.value.url, token: settingsStore.floppy.value.token }
    : { client_id: provider === 'wetrakr' ? settingsStore.wetrakr.value.clientId : settingsStore.simkl.value.clientId }
  let result: { ok: boolean; message: string }
  try {
    const res = await fetch(`${getApiBase()}/api/list-sources/${provider}/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    const data = await res.json()
    result = data.status === 'ok'
      ? { ok: true, message: '✓ ' + (data.message || 'Valid') }
      : { ok: false, message: 'Error: ' + (data.error || 'Invalid') }
  } catch {
    result = { ok: false, message: 'Error: could not reach the server' }
  }
  sourceTest.value = { ...sourceTest.value, [provider]: result }
  sourceTesting.value = { ...sourceTesting.value, [provider]: false }
}

// ---- MediUX (poster sets). The key is personal; nothing is filled in by default.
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
// v2.2.0 release 3: the Advanced fold starts open when one of its options is on.
const mdxAdvOpen = retryUnranked.value || switchToRanked.value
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

// ---- Maintainerr (removal dates for "leaving soon" overlays)
const mtrTesting = ref(false)
const mtrTest = ref<{ ok: boolean; message: string } | null>(null)
async function testMaintainerr() {
  mtrTesting.value = true
  mtrTest.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/maintainerr/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: settingsStore.maintainerr.value.url, apiKey: settingsStore.maintainerr.value.apiKey }),
    })
    const data = await res.json()
    mtrTest.value = { ok: !!data.ok, message: (data.ok ? '✓ ' : 'Error: ') + (data.message || 'No answer') }
  } catch {
    mtrTest.value = { ok: false, message: 'Error: could not reach the server' }
  }
  mtrTesting.value = false
}

// ---- Seerr (who requested a title, for "Requested by" overlays)
const srrTesting = ref(false)
const srrTest = ref<{ ok: boolean; message: string } | null>(null)
async function testSeerr() {
  srrTesting.value = true
  srrTest.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/seerr/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: settingsStore.seerr.value.url, apiKey: settingsStore.seerr.value.apiKey }),
    })
    const data = await res.json()
    srrTest.value = { ok: !!data.ok, message: (data.ok ? '✓ ' : 'Error: ') + (data.message || 'No answer') }
  } catch {
    srrTest.value = { ok: false, message: 'Error: could not reach the server' }
  }
  srrTesting.value = false
}

function stopPolling(provider: string) {
  if (pollTimers[provider]) window.clearTimeout(pollTimers[provider])
  delete pollTimers[provider]
}

function setConnectError(provider: string, message: string) {
  connectError.value = { ...connectError.value, [provider]: message }
}

async function connectSource(provider: ListProvider) {
  setConnectError(provider, '')
  stopPolling(provider)
  let data: { user_code?: string; verification_url?: string; verification_url_complete?: string | null; interval?: number; detail?: string }
  try {
    const res = await fetch(`${getApiBase()}/api/list-sources/${provider}/connect`, { method: 'POST' })
    data = await res.json()
    if (!res.ok) {
      setConnectError(provider, data.detail || 'Could not start the sign-in')
      return
    }
  } catch {
    setConnectError(provider, 'Could not reach the server')
    return
  }
  connectState.value = {
    ...connectState.value,
    [provider]: { userCode: data.user_code || '', url: data.verification_url || '', urlComplete: data.verification_url_complete },
  }
  const interval = Math.max(Number(data.interval) || 5, 2) * 1000
  const poll = async () => {
    try {
      const r = await fetch(`${getApiBase()}/api/list-sources/${provider}/connect/poll`, { method: 'POST' })
      const d = await r.json()
      // The tab closed (or Cancel was pressed) while this check was in flight.
      if (unmounted || !(provider in pollTimers)) return
      if (d.status === 'pending') {
        pollTimers[provider] = window.setTimeout(poll, interval)
        return
      }
      stopPolling(provider)
      connectState.value = { ...connectState.value, [provider]: null }
      if (d.status === 'connected') await loadSourceStatus()
      else setConnectError(provider, d.error || 'The sign-in did not finish')
    } catch {
      if (unmounted || !(provider in pollTimers)) return
      pollTimers[provider] = window.setTimeout(poll, interval)
    }
  }
  pollTimers[provider] = window.setTimeout(poll, interval)
}

function cancelConnect(provider: ListProvider) {
  stopPolling(provider)
  connectState.value = { ...connectState.value, [provider]: null }
}

async function disconnectSource(provider: ListProvider) {
  if (!(await confirmDialog({
    title: 'Disconnect this account?',
    message: 'Lists that need the sign-in stop updating until you connect again.',
    confirmLabel: 'Disconnect',
    danger: true,
  }))) return
  await fetch(`${getApiBase()}/api/list-sources/${provider}/connect`, { method: 'DELETE' }).catch(() => null)
  await loadSourceStatus()
}

onMounted(loadSourceStatus)
// A key can only be used for a sign-in once it's saved, so refresh the status after a save.
watch(() => props.unsavedChanges, (now, before) => { if (before && !now) loadSourceStatus() })
let unmounted = false
onBeforeUnmount(() => { unmounted = true; Object.keys(pollTimers).forEach(stopPolling) })

const omdbTesting = ref(false)
const omdbResult = ref<{ ok: boolean; message: string } | null>(null)
const testOmdb = async () => {
  omdbTesting.value = true
  omdbResult.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/test-omdb`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: settingsStore.omdb.value.apiKey }),
    })
    const data = await res.json()
    omdbResult.value = { ok: data.status === 'ok', message: data.message || (data.status === 'ok' ? 'Key works' : 'Key not accepted') }
  } catch {
    omdbResult.value = { ok: false, message: 'Error: could not reach the server' }
  } finally {
    omdbTesting.value = false
  }
}

const mdblistTesting = ref(false)
const mdblistResult = ref<{ ok: boolean; message: string } | null>(null)
async function testMdblist() {
  mdblistTesting.value = true
  mdblistResult.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/test-mdblist`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: settingsStore.mdblist.value.apiKey }),
    })
    const data = await res.json()
    mdblistResult.value = data.status === 'ok'
      ? { ok: true, message: `✓ ${data.message || 'Valid'}` }
      : { ok: false, message: `Error: ${data.error || 'Invalid key'}` }
  } catch {
    mdblistResult.value = { ok: false, message: 'Error: could not reach the server' }
  } finally {
    mdblistTesting.value = false
  }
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
    <h2>{{ part === 'ratings' ? 'Sources' : 'General' }}</h2>
    <p v-if="part === 'ratings'" class="section-description">Where artwork, metadata, ratings and lists come from.</p>

    <template v-if="part !== 'ratings'">
    <div :class="['section', { 'section-unsaved': changed?.appearance }]">
      <h3>Appearance</h3>

      <label>
        <span class="label-text">Theme</span>
        <select v-model="localTheme">
          <option value="neon">Neon</option>
          <option value="slate">Slate</option>
          <option value="dracula">Dracula</option>
          <option value="nord">Nord</option>
          <option value="oled">OLED</option>
          <option value="light">Light</option>
        </select>
      </label>

      <label>
        <span class="label-text">Items per page: {{ localPosterDensity }}</span>
        <input
          type="range"
          v-model.number="localPosterDensity"
          min="10"
          max="100"
          step="1"
        />
        <span class="help-text">Posters per page in the library grid.</span>
      </label>

      <label>
        <span class="label-text">Timezone</span>
        <select v-model="localTimezone">
          <option v-for="tz in timezones" :key="tz.value" :value="tz.value">
            {{ tz.label }}
          </option>
        </select>
        <span class="help-text">For schedules and History times.</span>
      </label>
    </div>

    <div :class="['section', { 'section-unsaved': changed?.libraryDisplay }]">
      <h3>Library Display</h3>

      <div class="display-options">
        <label class="checkbox-option">
          <input type="checkbox" v-model="localDeduplicateMovies" />
          <div class="checkbox-content">
            <span class="checkbox-label-text">Hide duplicate movies (multiple editions)</span>
            <span class="checkbox-description">
              Show only the newest edition (Extended, Director's Cut…).
            </span>
          </div>
        </label>

        <label>
          <span class="label-text">Default Sort Order</span>
          <select v-model="localDefaultSort">
            <option value="title-asc">Title (A-Z)</option>
            <option value="title-desc">Title (Z-A)</option>
            <option value="year-desc">Year (Newest First)</option>
            <option value="year-asc">Year (Oldest First)</option>
            <option value="added-desc">Recently Added</option>
            <option value="added-asc">Oldest Added</option>
          </select>
          <span class="help-text">For the library and Batch Edit.</span>
        </label>
      </div>
    </div>

    </template>

    <template v-else>
    <div :class="['section', { 'section-unsaved': changed?.apiKeys }]">
      <h3>Artwork and metadata</h3>
      <div class="api-keys-grid">
        <label>
          <span class="label-text">TMDb API Key <span class="required">*</span></span>
          <div class="input-with-button">
            <input
              v-model="localTmdbApiKey"
              type="password"
              placeholder="Enter your TMDb API key"
            />
            <button
              @click="emit('test-api-key', 'tmdb', localTmdbApiKey)"
              class="secondary"
              :disabled="!localTmdbApiKey || testingKeys?.tmdb"
              type="button"
            >
              {{ testingKeys?.tmdb ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="apiKeyTestResults?.tmdb" :class="['api-test-result', apiKeyTestResults.tmdb.includes('error') || apiKeyTestResults.tmdb.includes('Error') ? 'error' : 'success']">
            {{ apiKeyTestResults.tmdb }}
          </span>
          <span class="help-text">Required: posters and metadata. Key from <a href="https://www.themoviedb.org/settings/api" target="_blank">tmdb.org</a>.</span>
        </label>

        <label>
          <span class="label-text">TVDB API Key</span>
          <div class="input-with-button">
            <input
              v-model="localTvdbApiKey"
              type="password"
              placeholder="Enter your TVDB API key"
            />
            <button
              @click="emit('test-api-key', 'tvdb', localTvdbApiKey)"
              class="secondary"
              :disabled="!localTvdbApiKey || testingKeys?.tvdb"
              type="button"
            >
              {{ testingKeys?.tvdb ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="apiKeyTestResults?.tvdb" :class="['api-test-result', apiKeyTestResults.tvdb.includes('error') || apiKeyTestResults.tvdb.includes('Error') ? 'error' : 'success']">
            {{ apiKeyTestResults.tvdb }}
          </span>
          <span class="help-text">TV artwork. Key from <a href="https://www.thetvdb.com/api" target="_blank">thetvdb.com</a>.</span>
        </label>

        <label>
          <span class="label-text">Fanart.tv API Key</span>
          <div class="input-with-button">
            <input
              v-model="localFanartApiKey"
              type="password"
              placeholder="Enter your Fanart.tv API key"
            />
            <button
              @click="emit('test-api-key', 'fanart', localFanartApiKey)"
              class="secondary"
              :disabled="!localFanartApiKey || testingKeys?.fanart"
              type="button"
            >
              {{ testingKeys?.fanart ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="apiKeyTestResults?.fanart" :class="['api-test-result', apiKeyTestResults.fanart.includes('error') || apiKeyTestResults.fanart.includes('Error') ? 'error' : 'success']">
            {{ apiKeyTestResults.fanart }}
          </span>
          <span class="help-text" title="TMDb has no artwork for collections, so without Fanart.tv collection posters can't find a logo on their own.">Logos, and the only source of collection logos. Key from <a href="https://fanart.tv/api/" target="_blank">fanart.tv</a>.</span>
        </label>

        <div class="mdx-block">
          <span class="label-text">MediUX</span>
          <div class="input-with-button">
            <label class="mdx-toggle">
              <input v-model="settingsStore.mediux.value.enabled" type="checkbox" />
              Use MediUX poster sets
            </label>
            <button
              @click="testMediux"
              class="secondary"
              :disabled="mdxTesting"
              type="button"
            >
              {{ mdxTesting ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="mdxTest" :class="['api-test-result', mdxTest.ok ? 'success' : 'error']">
            {{ mdxTest.message }}
          </span>
          <span class="help-text">Poster sets, no key needed. Its place among sources: Advanced → API Source Priority.</span>
        </div>

        <div v-if="settingsStore.mediux.value.enabled" class="mdx-ranking">
          <span class="label-text">Preferred MediUX creators</span>
          <ol v-if="mdxRanking.length" class="mdx-ranking-list">
            <li v-for="(c, i) in mdxRanking" :key="c" class="mdx-ranking-item">
              <span class="mdx-rank">#{{ i + 1 }}</span>
              <span class="mdx-name">{{ c }}</span>
              <button type="button" class="mdx-btn" :disabled="i === 0" title="Move up" @click="moveCreator(i, -1)">↑</button>
              <button type="button" class="mdx-btn" :disabled="i === mdxRanking.length - 1" title="Move down" @click="moveCreator(i, 1)">↓</button>
              <button type="button" class="mdx-btn" title="Remove" @click="removeCreator(i)">✕</button>
            </li>
          </ol>
          <div v-if="mdxRanking.length < MAX_CREATORS" class="input-with-button">
            <input v-model="newCreator" type="text" placeholder="MediUX username" @keydown.enter.prevent="addCreator" />
            <button type="button" class="secondary" :disabled="!newCreator.trim()" @click="addCreator">Add</button>
          </div>
          <span class="help-text" title="Titles keep retrying until they get the highest-ranked creator available. Retrying needs &quot;Retry until the preset can be met&quot; on (Settings → Automation).">Up to 5, best first. Their sets are tried first. With none listed, MediUX takes each title's most popular set.</span>
          <span v-if="mdxRanking.length && mediuxNotFirst" class="help-text mdx-warning">MediUX has to come before the other sources for these to be used (Advanced → API Source Priority).</span>
          <!-- v2.2.0 release 3: folded under Advanced; open when one is on. -->
          <details class="fold adv-fold" :open="mdxAdvOpen">
            <summary>
              <span class="fold-name">Advanced: retrying and switching sets</span>
              <span class="fold-what">Keep retrying titles without a ranked creator, and move followed sets to a better-ranked creator</span>
            </summary>
            <div class="fold-body">
          <label class="mdx-unranked">
            <input v-model="retryUnranked" type="checkbox" />
            Also keep retrying titles that don't have a ranked creator's poster yet, for
            <input v-model.number="retryUnrankedDays" type="number" min="1" max="365" class="mdx-days" :disabled="!retryUnranked" />
            days
          </label>
          <label class="mdx-unranked mdx-switch">
            <input v-model="switchToRanked" type="checkbox" />
            <span>
              Switch followed sets to a higher-ranked creator
              <span class="help-text">When a creator higher in this list than the one a title follows posts a set for it, the nightly check imports that set and follows it instead, and you get a notification. Creators not in this list are never switched to. Pieces you stopped or changed by hand and title cards you picked by hand stay as they are. Anything the new set doesn't have stays on the old set, or gets the show's Batch Edit fill, until the new creator adds it. MediUX titles already work this way.</span>
            </span>
          </label>
          <label class="mdx-unranked mdx-switch mdx-switch-sub" :class="{ 'mdx-off': !switchToRanked }">
            <input v-model="switchHandPicked" type="checkbox" :disabled="!switchToRanked" />
            <span>
              Sets I picked myself too
              <span class="help-text">Off: a set you import in a title's window, or with Batch Edit's One creator, stays. Simposter knows a set was picked this way only from this version on.</span>
            </span>
          </label>
            </div>
          </details>
          <div class="input-with-button mdx-check">
            <span class="help-text">Followed sets and MediUX titles are checked every night around 4 AM.</span>
            <button type="button" class="secondary" :disabled="mdxChecking" @click="checkMediuxNow">
              {{ mdxChecking ? 'Starting...' : 'Check now' }}
            </button>
          </div>
          <span v-if="mdxCheck" :class="['api-test-result', mdxCheck.ok ? 'success' : 'error']">{{ mdxCheck.message }}</span>
        </div>
      </div>
    </div>

    <div :class="['section', { 'section-unsaved': changed?.ratings }]">
      <h3>Overlay ratings</h3>
      <p class="section-description">Where the <code>audience_rating</code> and <code>critic_rating</code> overlay values come from (0–10).</p>
      <div class="api-keys-grid">
        <label>
          <span class="label-text">Audience rating</span>
          <select v-model="audienceSource">
            <optgroup label="No extra key needed">
              <template v-if="!serverless">
                <option v-for="s in shownServerSources(audienceSource)" :key="s.value" :value="s.value">{{ s.label }}</option>
              </template>
              <option value="tmdb">TMDb (user score)</option>
            </optgroup>
            <optgroup label="MDBList (needs the key below)">
              <option v-for="s in ratingSources" :key="s.value" :value="s.value">{{ s.label }}</option>
            </optgroup>
          </select>
          <span v-if="serverless" class="help-text">TMDb needs no extra key. MDBList sources fall back to TMDb without the MDBList key.</span>
          <span v-else class="help-text" :title="`${ratingNote} An MDBList source without the MDBList key falls back to your servers, then TMDb.`">Default: the first media server (in Media Servers order) with a rating, else TMDb.</span>
        </label>
        <label>
          <span class="label-text">Critic rating</span>
          <select v-model="criticSource">
            <optgroup v-if="!serverless" label="Your media server (no key needed)">
              <option v-for="s in shownServerSources(criticSource)" :key="s.value" :value="s.value">{{ s.label.replace(', else TMDb', '') }}</option>
            </optgroup>
            <option v-if="criticIsServerless" :value="settingsStore.mdblist.value.criticRatingSource" disabled>None (needs a media server or MDBList)</option>
            <optgroup label="MDBList (needs the key below)">
              <option v-for="s in ratingSources" :key="s.value" :value="s.value">{{ s.label }}</option>
            </optgroup>
          </select>
          <span v-if="serverless" class="help-text">TMDb has no critic score: pick an MDBList source and add the MDBList key.</span>
          <span v-else class="help-text">Your server's critic rating, or MDBList. TMDb has none.</span>
        </label>
      </div>
    </div>

    <div :class="['section', { 'section-unsaved': changed?.ratings }]">
      <h3>Lists and other services</h3>
      <p class="section-description">Optional. They let overlays show more ratings, or appear only on titles in a list.</p>

      <details class="fold">
        <summary>
          <span class="fold-name">MDBList</span>
          <span class="fold-what">Ratings (IMDb, Rotten Tomatoes, Trakt…) and lists</span>
          <span :class="['fold-status', { on: !!settingsStore.mdblist.value.apiKey }]">{{ settingsStore.mdblist.value.apiKey ? 'Key set' : 'Not set' }}</span>
        </summary>
        <div class="fold-body api-keys-grid">
          <label>
            <span class="label-text">MDBList API Key</span>
          <div class="input-with-button">
            <input v-model="settingsStore.mdblist.value.apiKey" type="password" placeholder="Enter your MDBList API key" />
            <button
              @click="testMdblist"
              class="secondary"
              :disabled="!settingsStore.mdblist.value.apiKey || mdblistTesting"
              type="button"
            >
              {{ mdblistTesting ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="mdblistResult" :class="['api-test-result', mdblistResult.ok ? 'success' : 'error']">
            {{ mdblistResult.message }}
          </span>
            <span class="help-text" title="Kometa overlay files that use mdblist_list need it. Results are stored; how often they're fetched again is set in Overlays → Scheduler.">Free key at <a href="https://mdblist.com/preferences/" target="_blank">mdblist.com/preferences</a> (daily limit).</span>
          </label>
        </div>
      </details>

      <details class="fold">
        <summary>
          <span class="fold-name">OMDb</span>
          <span class="fold-what">Awards (Oscars, Emmys) on overlays</span>
          <span :class="['fold-status', { on: !!settingsStore.omdb.value.apiKey }]">{{ settingsStore.omdb.value.apiKey ? 'Key set' : 'Not set' }}</span>
        </summary>
        <div class="fold-body api-keys-grid">
          <label>
            <span class="label-text">OMDb API Key</span>
            <div class="input-with-button">
              <input v-model="settingsStore.omdb.value.apiKey" type="password" placeholder="Enter your OMDb API key" />
              <button @click="testOmdb" class="secondary" :disabled="!settingsStore.omdb.value.apiKey || omdbTesting" type="button">
                {{ omdbTesting ? 'Testing...' : 'Test' }}
              </button>
            </div>
            <span v-if="omdbResult" :class="['api-test-result', omdbResult.ok ? 'success' : 'error']">{{ omdbResult.message }}</span>
            <span class="help-text">For the Awards pill and award rules when you don't use MDBList (MDBList is used first when both keys are set). Free key at <a href="https://www.omdbapi.com/apikey.aspx" target="_blank" rel="noopener">omdbapi.com</a> (1,000 lookups a day; results are stored).</span>
          </label>
        </div>
      </details>

      <details class="fold">
        <summary>
          <span class="fold-name">WeTrakr</span>
          <span class="fold-what">Lists, including your watchlist</span>
          <span :class="['fold-status', { on: listStatus('wetrakr', settingsStore.wetrakr.value.clientId).on }]">{{ listStatus('wetrakr', settingsStore.wetrakr.value.clientId).text }}</span>
        </summary>
        <div class="fold-body api-keys-grid">
          <label>
            <span class="label-text">WeTrakr Client ID</span>
          <div class="input-with-button">
            <input v-model="settingsStore.wetrakr.value.clientId" type="password" placeholder="Paste the Client ID (not the secret)" />
            <button class="secondary" type="button" :disabled="!settingsStore.wetrakr.value.clientId || sourceTesting.wetrakr" @click="testSource('wetrakr')">
              {{ sourceTesting.wetrakr ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="sourceTest.wetrakr" :class="['api-test-result', sourceTest.wetrakr.ok ? 'success' : 'error']">{{ sourceTest.wetrakr.message }}</span>
            <span class="help-text" title="Simposter doesn't need the client secret or the redirect URL (any value works there). Free for personal use.">Create an app at <a href="https://wetrakr.com/profile/settings/api" target="_blank">wetrakr.com → Settings → API</a> and copy its Client ID. Public lists need only this.</span>
          </label>
        <div class="connect-box">
          <span class="label-text">Your account</span>
          <template v-if="connectState.wetrakr">
            <p class="connect-code">Go to <a :href="connectState.wetrakr.url" target="_blank">{{ connectState.wetrakr.url }}</a> and enter <strong>{{ connectState.wetrakr.userCode }}</strong></p>
            <span class="help-text">Waiting for you to approve it on WeTrakr…</span>
            <button class="secondary" type="button" @click="cancelConnect('wetrakr')">Cancel</button>
          </template>
          <template v-else-if="sourceStatus.wetrakr?.connected">
            <p class="connect-ok">✓ Connected{{ sourceStatus.wetrakr.username ? ' as ' + sourceStatus.wetrakr.username : '' }}</p>
            <button class="secondary" type="button" @click="disconnectSource('wetrakr')">Disconnect</button>
          </template>
          <template v-else>
            <button class="secondary" type="button" :disabled="!sourceStatus.wetrakr?.configured || unsavedChanges" @click="connectSource('wetrakr')">Connect account</button>
            <span class="help-text">{{ !sourceStatus.wetrakr?.configured || unsavedChanges ? 'Save the Client ID first.' : 'Only for your private and tracking lists.' }}</span>
          </template>
          <span v-if="connectError.wetrakr" class="api-test-result error">{{ connectError.wetrakr }}</span>
        </div>
        </div>
      </details>

      <details class="fold">
        <summary>
          <span class="fold-name">SIMKL</span>
          <span class="fold-what">Your SIMKL lists</span>
          <span :class="['fold-status', { on: listStatus('simkl', settingsStore.simkl.value.clientId).on }]">{{ listStatus('simkl', settingsStore.simkl.value.clientId).text }}</span>
        </summary>
        <div class="fold-body api-keys-grid">
          <label>
            <span class="label-text">SIMKL Client ID</span>
          <div class="input-with-button">
            <input v-model="settingsStore.simkl.value.clientId" type="password" placeholder="Enter your SIMKL client ID" />
            <button class="secondary" type="button" :disabled="!settingsStore.simkl.value.clientId || sourceTesting.simkl" @click="testSource('simkl')">
              {{ sourceTesting.simkl ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="sourceTest.simkl" :class="['api-test-result', sourceTest.simkl.ok ? 'success' : 'error']">{{ sourceTest.simkl.message }}</span>
            <span class="help-text" title="That app type has no secret and supports the code sign-in; Client IDs of older SIMKL apps don't work. Custom lists need SIMKL PRO or VIP.">New app at <a href="https://simkl.com/settings/developer/" target="_blank">simkl.com/settings/developer</a>, type "TV, devices &amp; command line". Copy its Client ID.</span>
          </label>
        <div class="connect-box">
          <span class="label-text">Your account</span>
          <template v-if="connectState.simkl">
            <p class="connect-code">
              Open <a :href="connectState.simkl.urlComplete || connectState.simkl.url" target="_blank">{{ connectState.simkl.url }}</a>
              and approve code <strong>{{ connectState.simkl.userCode }}</strong>
            </p>
            <span class="help-text">Waiting for you to approve it on SIMKL…</span>
            <button class="secondary" type="button" @click="cancelConnect('simkl')">Cancel</button>
          </template>
          <template v-else-if="sourceStatus.simkl?.connected">
            <p class="connect-ok">✓ Connected{{ sourceStatus.simkl.username ? ' as ' + sourceStatus.simkl.username : '' }}</p>
            <button class="secondary" type="button" @click="disconnectSource('simkl')">Disconnect</button>
          </template>
          <template v-else>
            <button class="secondary" type="button" :disabled="!sourceStatus.simkl?.configured || unsavedChanges" @click="connectSource('simkl')">Connect account</button>
            <span class="help-text">{{ !sourceStatus.simkl?.configured || unsavedChanges ? 'Save the client ID first.' : 'Every SIMKL list needs it.' }}</span>
          </template>
          <span v-if="connectError.simkl" class="api-test-result error">{{ connectError.simkl }}</span>
        </div>
        </div>
      </details>

      <details class="fold">
        <summary>
          <span class="fold-name">Floppy</span>
          <span class="fold-what">Lists on your own Floppy server</span>
          <span :class="['fold-status', { on: !!(settingsStore.floppy.value.url && settingsStore.floppy.value.token) }]">{{ settingsStore.floppy.value.url && settingsStore.floppy.value.token ? 'Set' : 'Not set' }}</span>
        </summary>
        <div class="fold-body api-keys-grid">
          <label>
            <span class="label-text">Floppy server address</span>
            <input v-model="settingsStore.floppy.value.url" type="text" placeholder="http://192.168.1.10:8000" />
            <span class="help-text">Including the port. Changing it needs the token again.</span>
          </label>
          <label>
            <span class="label-text">Floppy App Token</span>
          <div class="input-with-button">
            <input v-model="settingsStore.floppy.value.token" type="password" placeholder="flp_..." />
            <button class="secondary" type="button" :disabled="!settingsStore.floppy.value.url || !settingsStore.floppy.value.token || sourceTesting.floppy" @click="testSource('floppy')">
              {{ sourceTesting.floppy ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="sourceTest.floppy" :class="['api-test-result', sourceTest.floppy.ok ? 'success' : 'error']">{{ sourceTest.floppy.message }}</span>
            <span class="help-text">Floppy: Settings → Integrations → App tokens, scope <code>lists:read</code>.</span>
          </label>
        </div>
      </details>

      <details class="fold">
        <summary>
          <span class="fold-name">Maintainerr</span>
          <span class="fold-what">"Leaving soon" dates for overlays</span>
          <span :class="['fold-status', { on: !!settingsStore.maintainerr.value.url }]">{{ settingsStore.maintainerr.value.url ? 'Set' : 'Not set' }}</span>
        </summary>
        <div class="fold-body">
          <p class="help-text" title="Values: {leaving}, {leaving_date}, {leaving_day}, {leaving_days}. Turn off Maintainerr's own overlays for these items.">Adds <code>{leaving}</code>-style values and "Show when" rules on the removal date. Maintainerr 3.20 or newer.</p>
          <p v-if="serverless" class="help-text">Needs a media server: Maintainerr's items are matched to scanned libraries.</p>
          <div class="api-keys-grid">
            <label>
              <span class="label-text">Maintainerr address</span>
              <input v-model="settingsStore.maintainerr.value.url" type="text" placeholder="http://192.168.1.10:6246" />
              <span class="help-text">Including the port. Changing it needs the key again.</span>
            </label>
            <label>
              <span class="label-text">API key (optional)</span>
          <div class="input-with-button">
            <input v-model="settingsStore.maintainerr.value.apiKey" type="password" placeholder="Only if a proxy needs it" />
            <button class="secondary" type="button" :disabled="!settingsStore.maintainerr.value.url || mtrTesting" @click="testMaintainerr">
              {{ mtrTesting ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="mtrTest" :class="['api-test-result', mtrTest.ok ? 'success' : 'error']">{{ mtrTest.message }}</span>
              <span class="help-text">Only if a proxy in front of it needs one (sent as <code>X-Api-Key</code>).</span>
            </label>
          </div>
        </div>
      </details>
      <details class="fold">
        <summary>
          <span class="fold-name">Seerr</span>
          <span class="fold-what">Who requested a title, for overlays</span>
          <span :class="['fold-status', { on: !!settingsStore.seerr.value.url }]">{{ settingsStore.seerr.value.url ? 'Set' : 'Not set' }}</span>
        </summary>
        <div class="fold-body">
          <p class="help-text" title="Values: {requested_by}, {requested_by_all}, {requested_date}, {request_count}, {days_since_request}, {approved_by}, {seerr_status}. Declined requests are ignored.">Adds <code>{requested_by}</code>-style values, "Show when" rules and the requester's avatar. Also works with Overseerr and Jellyseerr.</p>
          <div class="api-keys-grid">
            <label>
              <span class="label-text">Seerr address</span>
              <input v-model="settingsStore.seerr.value.url" type="text" placeholder="http://192.168.1.10:5055" />
              <span class="help-text">Including the port. Changing it needs the key again.</span>
            </label>
            <label>
              <span class="label-text">API key</span>
          <div class="input-with-button">
            <input v-model="settingsStore.seerr.value.apiKey" type="password" placeholder="Seerr API key" />
            <button class="secondary" type="button" :disabled="!settingsStore.seerr.value.url || !settingsStore.seerr.value.apiKey || srrTesting" @click="testSeerr">
              {{ srrTesting ? 'Testing...' : 'Test' }}
            </button>
          </div>
          <span v-if="srrTest" :class="['api-test-result', srrTest.ok ? 'success' : 'error']">{{ srrTest.message }}</span>
              <span class="help-text">In Seerr: Settings → General → API Key.</span>
            </label>
          </div>
        </div>
      </details>
    </div>

    <details :class="['fold', 'poster-api-fold', { 'section-unsaved': changed?.posterApi }]" :open="!!changed?.posterApi">
      <summary>
        <span class="fold-name">Poster API</span>
        <span class="fold-what">Lets other apps ask Simposter for a poster by TMDb id</span>
        <span :class="['fold-status', { on: posterApiEnabled }]">{{ posterApiEnabled ? 'On' : 'Off' }}</span>
      </summary>
      <div class="fold-body">
      <label class="poster-api-toggle">
        <input type="checkbox" :checked="posterApiEnabled" @change="togglePosterApi(($event.target as HTMLInputElement).checked)" />
        Enable Poster API
      </label>
      <router-link v-if="posterApiEnabled && settingsStore.posterApiEnabledSaved.value" to="/poster-api" class="poster-api-link">Open the Poster API page</router-link>
        <p class="help-text">Turning it on adds its page to the sidebar, where you set the key and default presets.</p>
        <p v-if="posterApiEnabled && posterApiNeedsKey" class="help-text poster-api-warn">The login is on, so the Poster API refuses every request until you set a key on its page.</p>
      </div>
    </details>
    </template>

    <div class="actions">
      <button @click="emit('save')" class="primary" :disabled="!unsavedChanges">
        {{ unsavedChanges ? 'Save Changes' : 'No Changes' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.adv-fold { margin-top: 10px; }
.connect-box {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.connect-code {
  margin: 0;
  color: var(--text-primary);
}

.connect-code strong {
  font-family: var(--font-mono);
  font-size: 1.1em;
  letter-spacing: 1px;
}

.connect-ok {
  margin: 0;
  color: #3dd6b7;
}

.section-coming-soon {
  opacity: 0.5;
  pointer-events: none;
  user-select: none;
}

.coming-soon-badge {
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: var(--fs-caption);
  font-weight: 600;
  vertical-align: middle;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-secondary, #9aa4b2);
}

.source-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}

.source-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.02);
}

.source-name {
  font-weight: 600;
  color: var(--text-primary);
}

.section-description code,
.help-text code {
  font-size: 0.85em;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.06);
}

.tab-content {
  padding: 20px;
  max-width: 1600px;
}

h2 {
  margin-top: 0;
  margin-bottom: 24px;
  color: var(--text-primary);
  font-size: var(--fs-page);
}

h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
}

label {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 16px;
}

.label-text {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.help-text {
  font-size: var(--fs-meta);
  color: var(--text-muted);
  margin-top: -4px;
}

.help-text a {
  color: var(--accent);
  text-decoration: none;
}

.help-text a:hover {
  text-decoration: underline;
}

.api-keys-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
}

@media (max-width: 1200px) {
  .api-keys-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 768px) {
  .api-keys-grid {
    grid-template-columns: 1fr;
  }
}

.api-test-section {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}

.api-test-result {
  font-size: var(--fs-small);
  padding: 6px 12px;
  border-radius: 6px;
  font-weight: 500;
}

.api-test-result.success {
  background: rgba(76, 175, 80, 0.15);
  color: #4caf50;
  border: 1px solid rgba(76, 175, 80, 0.3);
}

.api-test-result.error {
  background: rgba(255, 71, 87, 0.15);
  color: #ff4757;
  border: 1px solid rgba(255, 71, 87, 0.3);
}

select,
input[type="range"] {
  width: 100%;
  max-width: 400px;
}

input[type="text"],
input[type="password"] {
  width: 100%;
  max-width: 400px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
}

input[type="text"]:focus,
input[type="password"]:focus {
  outline: none;
  border-color: var(--accent);
  background: rgba(255, 255, 255, 0.06);
}

.input-with-button {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.input-with-button input {
  flex: 1;
  margin: 0;
}

.input-with-button button {
  padding: 10px 16px;
  white-space: nowrap;
  margin-top: 0;
  height: 40px;
}

.required {
  color: #ff6b6b;
}

.section-description {
  margin: -8px 0 16px 0;
  color: var(--text-muted);
  font-size: var(--fs-small);
}

select,
input[type="range"] {
  width: 100%;
  max-width: 400px;
}

select {
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
}

input[type="range"] {
  height: 6px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  outline: none;
}

input[type="range"]::-webkit-slider-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
}

.actions {
  display: flex;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}

button {
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
  border-color: var(--accent);
}

button.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
}

button.primary:hover:not(:disabled) {
  opacity: 0.9;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.display-options {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.checkbox-option {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 16px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  margin-bottom: 0;
}

.checkbox-option:hover {
  background: rgba(255, 255, 255, 0.05);
  border-color: var(--accent);
}

.checkbox-option input[type="checkbox"] {
  margin-top: 2px;
  width: 18px;
  height: 18px;
  cursor: pointer;
  flex-shrink: 0;
}

.checkbox-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.checkbox-label-text {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.checkbox-description {
  font-size: var(--fs-meta);
  color: var(--text-muted);
  line-height: 1.4;
}

/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
.section.section-unsaved {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}

/* MediUX creator ranking (Quirk #250) */
.mdx-block { display: flex; flex-direction: column; gap: 6px; }
.mdx-toggle { display: flex; flex-direction: row; align-items: center; justify-content: flex-start; gap: 8px; flex: 1; margin: 0; }
.mdx-toggle input, .poster-api-toggle input { flex: 0 0 auto; }
.mdx-toggle input, .poster-api-toggle input, .mdx-unranked input[type="checkbox"] { width: auto; margin: 0; }
.mdx-ranking {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 16px;
}
.mdx-ranking-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.mdx-ranking-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
}
.mdx-rank {
  color: var(--accent);
  font-weight: 600;
  min-width: 24px;
}
.mdx-name {
  flex: 1;
  color: var(--text-primary);
}
.mdx-btn {
  padding: 2px 8px;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: transparent;
  color: var(--text-primary);
  cursor: pointer;
}
.mdx-btn:disabled {
  opacity: 0.35;
  cursor: default;
}
.mdx-warning {
  color: #e5a00d;
}
.mdx-unranked {
  display: flex;
  flex-direction: row;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: var(--fs-small);
  color: var(--text-primary);
  margin-bottom: 0;
}
.mdx-switch { align-items: flex-start; flex-wrap: nowrap; }
.mdx-switch > span { display: flex; flex-direction: column; gap: 2px; }
.mdx-switch-sub { margin-left: 24px; }
.mdx-off { opacity: 0.55; }
.mdx-days {
  width: 64px;
}

.poster-api-warn { color: var(--warning, #f59e0b); }
.poster-api-toggle { display: flex; flex-direction: row; align-items: center; gap: 8px; margin: 4px 0 0; }
.poster-api-link { display: inline-block; margin-top: 8px; color: var(--accent); }
.poster-api-fold { margin-bottom: 12px; }
.poster-api-fold.section-unsaved { border-color: rgba(255, 200, 0, 0.4); background: rgba(255, 200, 0, 0.08); }
@media (min-width: 1100px) { .mdx-ranking { grid-column: span 2; } }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .connect-ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .help-text a { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .api-test-result.success { color: var(--text-secondary); }
:root[data-theme='light'] .api-test-result.error { color: color-mix(in srgb, #ff4757 55%, black); }
:root[data-theme='light'] .required { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .mdx-rank { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .mdx-warning { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .poster-api-link { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
