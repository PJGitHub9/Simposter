<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { copyToClipboard } from '@/services/clipboard'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore, type MediaServerEntry, type LibraryGroup, type ArrInstance } from '@/stores/settings'
import { mediaServerId } from '@/services/mediaServerId'
import { keyNeedsReentry, sameOrigin } from '@/services/serverOrigin'
import { useServerless } from '@/composables/useServerless'
import LookStep from '@/components/onboarding/LookStep.vue'
import PlexSignIn from '@/components/PlexSignIn.vue'
import ArrStep from '@/components/onboarding/ArrStep.vue'
import ExtrasStep from '@/components/onboarding/ExtrasStep.vue'
import GroupsStep from '@/components/onboarding/GroupsStep.vue'
import GroupRulesStep from '@/components/onboarding/GroupRulesStep.vue'
import FirstRunStep, { type FirstRunMode } from '@/components/onboarding/FirstRunStep.vue'
import { reevaluatePosterModes } from '@/services/posterModes'
import { useNotification } from '@/composables/useNotification'
import { arrLinksNow, coveredText, librarySyncOptions, syncLibraryWebhooks, syncNoPresetText, syncResultText, type ArrHooked } from '@/services/arrSync'
import { presetsCopiedText } from '@/services/arrWebhook'
import { proposeGroups, finalizeGroups, groupsChanged, memberKey, type LibCandidate } from '@/components/onboarding/groupProposals'

const emit = defineEmits<{ (e: 'done'): void }>()

const settings = useSettingsStore()
const { anyServerConfigured } = useServerless()
const router = useRouter()
const apiBase = getApiBase()

// Captured once, at mount, before anything in this run could change it --
// true only when the wizard is being RE-RUN on an already-onboarded install
// (Settings -> Advanced -> "Run Startup Wizard", Quirk #73), never for a
// genuine first-time run (App.vue only ever opens this modal automatically
// while onboardingCompleted is still false, and this session's own
// markOnboardingDone() is the only thing that ever sets it true, always at
// the very end). Used to gate the two "do this automatically" behaviors
// below that make sense for a brand-new install walking through setup for
// the first time, but are a real, reported problem for a re-run used just
// to add one more server to an already-configured install: auto-creating
// Library Groups by name-matching every selected library (a re-run's
// candidates would include the user's EXISTING libraries too, since
// movieLibSections/tvLibSections are populated from whatever's already
// configured -- silently duplicating/merging already-deliberately-arranged
// groups the user never asked to touch this run) and auto-scanning
// immediately on leaving the 'libraries' step (before the user has even
// reached Finish, let alone reviewed or saved anything).
const isRerun = settings.onboardingCompleted.value

// ── Steps ──────────────────────────────────────────────────────────────────
// 'servers' picks any combination of Plex/Jellyfin/Emby; 'connect' then shows
// one identical section per picked server (all three treated the same), and
// 'libraries' lists every connected server's libraries together.
const STEPS = ['welcome', 'servers', 'connect', 'libraries', 'groups', 'apikeys', 'look', 'arr', 'grouprules', 'extras', 'posterapi', 'automation', 'performance', 'notifications', 'firstrun', 'finish'] as const
type Step = typeof STEPS[number]
const step = ref<Step>('welcome')

// ── Servers step ───────────────────────────────────────────────────────────
// Plex defaults to checked (still the overwhelmingly common case); Jellyfin/Emby
// default unchecked. Any combination -- including Plex alone, Jellyfin+Emby with
// no Plex at all, or all three -- is valid.
const wantsPlex = ref(true)
const wantsJellyfinServer = ref(false)
const wantsEmbyServer = ref(false)
const wantsSiloServer = ref(false)
// 'connect' (default) is the original flow. 'none' = no media server: Simposter runs as a
// Poster API provider (welcome -> servers -> apikeys -> posterapi -> finish). On a re-run
// with servers already configured this never removes them -- it only configures the Poster API.
const connectMode = ref<'connect' | 'none'>('connect')
const noServer = computed(() => connectMode.value === 'none')
const canAdvanceServers = computed(() => noServer.value || wantsPlex.value || wantsJellyfinServer.value || wantsEmbyServer.value || wantsSiloServer.value)

// visibleSteps -- the step sequence for this run. Every step currently always
// shows (the per-server choice lives inside 'connect'), but goNext()/goBack()
// still navigate through this list so a future conditional step only needs a
// filter rule here.
const NO_SERVER_STEPS: Step[] = ['welcome', 'servers', 'apikeys', 'look', 'extras', 'posterapi', 'finish']
const visibleSteps = computed<Step[]>(() =>
  noServer.value
    ? NO_SERVER_STEPS
    : STEPS.filter(s => s !== 'posterapi'
      && (s !== 'groups' || groupDraft.value.length > 0)
      && (s !== 'grouprules' || showGroupRules.value)
      && (s !== 'firstrun' || settings.libraryGroups.value.some(g => g.members.length > 0))))
const stepIndex = computed(() => visibleSteps.value.indexOf(step.value))

// ── Plex step ──────────────────────────────────────────────────────────────
const plexUrl = ref('')
const plexToken = ref('')
const testingPlex = ref(false)
const plexError = ref('')
const plexOk = ref(false)

type PlexSection = { key: string; title: string; type: string }
const plexSections = ref<PlexSection[]>([])

// "Sign in with Plex" picked a server: fill it in and test it.
const onPlexSignedIn = (v: { url: string; token: string; name: string }) => {
  plexUrl.value = v.url
  plexToken.value = v.token
  plexOk.value = false
  testPlex()
}

const testPlex = async () => {
  testingPlex.value = true
  plexError.value = ''
  plexOk.value = false
  plexSections.value = []
  try {
    const params = new URLSearchParams({ plex_url: plexUrl.value, plex_token: plexToken.value })
    const res = await fetch(`${apiBase}/api/test-plex-connection?${params}`)
    const data = await res.json()
    if (data.status === 'ok') {
      plexOk.value = true
      plexSections.value = data.sections || []
    } else {
      plexError.value = data.error || data.message || 'Connection failed'
    }
  } catch (e) {
    plexError.value = e instanceof Error ? e.message : 'Connection failed'
  } finally {
    testingPlex.value = false
  }
}

// ── Media Servers step (only reached when wantsJellyfinServer/wantsEmbyServer
// was checked on the 'servers' step) — two fully independent forms, one per
// type, so a user who wants BOTH Jellyfin and Emby can configure both in this
// one step rather than only ever being able to add one at a time. -────────────
const jellyfinUrl = ref('')
const jellyfinApiKey = ref('')
const testingJellyfin = ref(false)
const jellyfinError = ref('')
const jellyfinOk = ref(false)
const addedJellyfinServer = ref<MediaServerEntry | null>(null)

const embyUrl = ref('')
const embyApiKey = ref('')
const testingEmby = ref(false)
const embyError = ref('')
const embyOk = ref(false)
const addedEmbyServer = ref<MediaServerEntry | null>(null)

const siloUrl = ref('')
const siloApiKey = ref('')
const siloPin = ref('')  // only when Silo's main profile has a PIN
const testingSilo = ref(false)
const siloError = ref('')
const siloOk = ref(false)
const addedSiloServer = ref<MediaServerEntry | null>(null)
// v1.9.139: Silo shows the backdrop where others show thumb art; send thumb art there.
const siloThumbAsBackdrop = ref(false)

// On a re-run: the saved Jellyfin/Emby server. Its key comes back masked; a
// test sends the server's id so Simposter uses the saved key, which only
// works with the saved address (sameOrigin). Changing the address clears it.
type SavedServer = { id: string; url: string } | null
const savedJellyfin = ref<SavedServer>(null)
const savedEmby = ref<SavedServer>(null)
const savedSilo = ref<SavedServer>(null)
// Takes the type, not the refs: refs passed from the template arrive unwrapped.
const onServerUrlInput = (type: 'jellyfin' | 'emby' | 'silo') => {
  const [saved, url, keyRef, okRef] = type === 'jellyfin'
    ? [savedJellyfin.value, jellyfinUrl.value, jellyfinApiKey, jellyfinOk]
    : type === 'silo'
      ? [savedSilo.value, siloUrl.value, siloApiKey, siloOk]
      : [savedEmby.value, embyUrl.value, embyApiKey, embyOk]
  okRef.value = false
  if (saved && keyNeedsReentry(url, keyRef.value, saved.url)) keyRef.value = ''
  // A saved PIN is masked too and is only kept for the saved address.
  if (type === 'silo' && saved && keyNeedsReentry(url, siloPin.value, saved.url)) siloPin.value = ''
}

// Shared test logic for both forms above -- the two are otherwise fully
// independent state (separate url/key/status per type), this just avoids two
// copies of the same fetch-and-interpret-the-response block.
async function testMediaServerGeneric(
  type: 'jellyfin' | 'emby' | 'silo', url: string, apiKey: string,
  testingRef: typeof testingJellyfin, errorRef: typeof jellyfinError,
  okRef: typeof jellyfinOk, addedRef: typeof addedJellyfinServer, saved: SavedServer,
  pin = '',
) {
  testingRef.value = true
  errorRef.value = ''
  okRef.value = false
  addedRef.value = null
  // Same saved server (same address): keep its id, so its stored key is used.
  const sameServer = !!saved && sameOrigin(url, saved.url)
  try {
    const res = await fetch(`${apiBase}/api/media-server/test-connection`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type, url: url.trim(), apiKey: apiKey.trim(), pin: pin.trim() || undefined, server_id: sameServer ? saved!.id : undefined }),
    })
    const data = await res.json()
    if (data.connected) {
      okRef.value = true
      addedRef.value = { id: sameServer ? saved!.id : mediaServerId(type, url), type, url: url.trim(), apiKey: apiKey.trim(), enabled: true }
      if (pin.trim()) addedRef.value.pin = pin.trim()
    } else {
      errorRef.value = data.error || 'Could not connect — check the URL and API key'
    }
  } catch (e) {
    errorRef.value = e instanceof Error ? e.message : 'Connection failed'
  } finally {
    testingRef.value = false
  }
}
const testJellyfin = () => testMediaServerGeneric('jellyfin', jellyfinUrl.value, jellyfinApiKey.value, testingJellyfin, jellyfinError, jellyfinOk, addedJellyfinServer, savedJellyfin.value)
const testEmby = () => testMediaServerGeneric('emby', embyUrl.value, embyApiKey.value, testingEmby, embyError, embyOk, addedEmbyServer, savedEmby.value)
const testSilo = () => testMediaServerGeneric('silo', siloUrl.value, siloApiKey.value, testingSilo, siloError, siloOk, addedSiloServer, savedSilo.value, siloPin.value)

// ── Libraries step ─────────────────────────────────────────────────────────
const movieLibSections = computed(() => plexSections.value.filter(s => s.type === 'movie'))
const tvLibSections = computed(() => plexSections.value.filter(s => s.type === 'show'))

const selectedMovieLibs = ref<Set<string>>(new Set())
const selectedTvLibs = ref<Set<string>>(new Set())

const toggleMovieLib = (key: string) => {
  if (selectedMovieLibs.value.has(key)) selectedMovieLibs.value.delete(key)
  else selectedMovieLibs.value.add(key)
}
const toggleTvLib = (key: string) => {
  if (selectedTvLibs.value.has(key)) selectedTvLibs.value.delete(key)
  else selectedTvLibs.value.add(key)
}

// Keeps a library's existing per-library settings (auto-generate, webhook
// ignore labels, display name) when the wizard re-saves the Plex library list.
const withExistingMapping = (m: { id: string; title: string; displayName: string }, existing: any[] | undefined) => {
  const prev = (existing || []).find((e: any) => String(e?.id) === String(m.id))
  return prev ? { ...prev, ...m, displayName: prev.displayName || m.displayName } : m
}

const initLibraries = () => {
  // A re-run starts from the libraries already added, not every library on the server.
  const mapped = (list: any[] | undefined) => new Set((list || []).map(m => String(m?.id)))
  const movieIds = mapped(settings.plex.value.libraryMappings)
  const tvIds = mapped(settings.plex.value.tvShowLibraryMappings)
  const useMapped = isRerun && (movieIds.size > 0 || tvIds.size > 0)
  selectedMovieLibs.value = new Set(movieLibSections.value.map(s => s.key).filter(k => !useMapped || movieIds.has(String(k))))
  selectedTvLibs.value = new Set(tvLibSections.value.map(s => s.key).filter(k => !useMapped || tvIds.has(String(k))))
}

// Jellyfin/Emby libraries -- fetched (GET /api/media-server/libraries, already
// built for Settings -> Media Servers/Libraries) right after the 'connect'
// step saves whichever server(s) were successfully tested, since that endpoint
// only ever sees servers already present in the saved `mediaServers` setting.
// Reuses the exact same "one standalone LibraryGroup per selected library"
// creation shape StandaloneServerLibraries.vue established (Phase 8a) -- see
// saveSettings() below for where those groups actually get built.
interface DiscoveredLibrary { serverId: string; serverType: string; libraryId: string; libraryName: string; mediaType: string }
const nonPlexDiscovered = ref<DiscoveredLibrary[]>([])
const selectedNonPlexLibs = ref<Set<string>>(new Set())  // keyed `${serverId}:${libraryId}`
const nonPlexKey = (d: DiscoveredLibrary) => `${d.serverId}:${d.libraryId}`
const toggleNonPlexLib = (d: DiscoveredLibrary) => {
  const key = nonPlexKey(d)
  if (selectedNonPlexLibs.value.has(key)) selectedNonPlexLibs.value.delete(key)
  else selectedNonPlexLibs.value.add(key)
}
async function fetchNonPlexLibraries() {
  try {
    const res = await fetch(`${apiBase}/api/media-server/libraries`)
    const data = await res.json()
    nonPlexDiscovered.value = (data.libraries || []).filter((l: DiscoveredLibrary) => l.serverId !== 'plex-1')
    // Pre-select everything found, matching initLibraries()'s Plex behavior above.
    selectedNonPlexLibs.value = new Set(nonPlexDiscovered.value.map(nonPlexKey))
  } catch { /* leave empty -- user can add libraries later in Settings */ }
}
const nonPlexMovieLibs = computed(() => nonPlexDiscovered.value.filter(d => d.mediaType === 'movie'))
const nonPlexTvLibs = computed(() => nonPlexDiscovered.value.filter(d => d.mediaType === 'tv'))
const hasTvLibs = computed(() =>
  !noServer.value && (selectedTvLibs.value.size > 0 ||
  nonPlexTvLibs.value.some(d => selectedNonPlexLibs.value.has(nonPlexKey(d))))
)

// ── API Keys step ──────────────────────────────────────────────────────────
const tmdbApiKey = ref('')
const tvdbApiKey = ref('')
const fanartApiKey = ref('')

const tmdbMissing = computed(() => step.value === 'apikeys' && !tmdbApiKey.value.trim())
// v1.9.139: the TVDb key is optional (TMDb covers shows without it).
const canAdvanceApiKeys = computed(() => !!tmdbApiKey.value.trim())

type KeyStatus = 'idle' | 'testing' | 'ok' | 'error'
const tmdbStatus = ref<KeyStatus>('idle')
const tmdbStatusMsg = ref('')
const tvdbStatus = ref<KeyStatus>('idle')
const tvdbStatusMsg = ref('')
const fanartStatus = ref<KeyStatus>('idle')
const fanartStatusMsg = ref('')

const testTmdb = async () => {
  if (!tmdbApiKey.value.trim()) return
  tmdbStatus.value = 'testing'
  tmdbStatusMsg.value = ''
  try {
    const res = await fetch(`${apiBase}/api/test-tmdb`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: tmdbApiKey.value.trim() }),
    })
    const data = await res.json()
    if (data.status === 'ok') { tmdbStatus.value = 'ok'; tmdbStatusMsg.value = data.example || 'Valid' }
    else { tmdbStatus.value = 'error'; tmdbStatusMsg.value = data.error || 'Invalid key' }
  } catch (e) { tmdbStatus.value = 'error'; tmdbStatusMsg.value = e instanceof Error ? e.message : 'Test failed' }
}

const testTvdb = async () => {
  if (!tvdbApiKey.value.trim()) return
  tvdbStatus.value = 'testing'
  tvdbStatusMsg.value = ''
  try {
    const res = await fetch(`${apiBase}/api/test-tvdb`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: tvdbApiKey.value.trim() }),
    })
    const data = await res.json()
    if (data.status === 'ok') { tvdbStatus.value = 'ok'; tvdbStatusMsg.value = 'Valid' }
    else { tvdbStatus.value = 'error'; tvdbStatusMsg.value = data.error || 'Invalid key' }
  } catch (e) { tvdbStatus.value = 'error'; tvdbStatusMsg.value = e instanceof Error ? e.message : 'Test failed' }
}

const testFanart = async () => {
  if (!fanartApiKey.value.trim()) return
  fanartStatus.value = 'testing'
  fanartStatusMsg.value = ''
  try {
    const res = await fetch(`${apiBase}/api/test-fanart`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: fanartApiKey.value.trim() }),
    })
    const data = await res.json()
    if (data.status === 'ok') { fanartStatus.value = 'ok'; fanartStatusMsg.value = data.logo_count != null ? `Valid · ${data.logo_count} logos found` : 'Valid' }
    else { fanartStatus.value = 'error'; fanartStatusMsg.value = data.error || 'Invalid key' }
  } catch (e) { fanartStatus.value = 'error'; fanartStatusMsg.value = e instanceof Error ? e.message : 'Test failed' }
}

// ── Automation step ────────────────────────────────────────────────────────
// Timezone (auto-detect from browser, allow override)
const timezone = ref(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')
const COMMON_TIMEZONES = [
  'UTC',
  'America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles',
  'America/Toronto', 'America/Vancouver', 'America/Sao_Paulo', 'America/Argentina/Buenos_Aires',
  'Europe/London', 'Europe/Paris', 'Europe/Berlin', 'Europe/Amsterdam',
  'Europe/Rome', 'Europe/Madrid', 'Europe/Stockholm', 'Europe/Athens', 'Europe/Moscow',
  'Asia/Dubai', 'Asia/Kolkata', 'Asia/Bangkok', 'Asia/Singapore',
  'Asia/Tokyo', 'Asia/Seoul', 'Asia/Shanghai', 'Asia/Hong_Kong',
  'Australia/Sydney', 'Australia/Melbourne', 'Australia/Perth',
  'Pacific/Auckland', 'Pacific/Honolulu',
]
// Ensure detected timezone is in the list
const timezoneOptions = computed(() => {
  const list = [...COMMON_TIMEZONES]
  const detected = Intl.DateTimeFormat().resolvedOptions().timeZone
  if (detected && !list.includes(detected)) list.unshift(detected)
  return list
})

// Kometa
const usingKometa = ref(false)

// Send logos to Plex
const sendLogosToPlex = ref(false)

// Label when poster is sent
const sendLabel = ref(true)
const labelName = ref('Simposter')

// Overlay Refresh (every library group): off on a first run. A re-run starts
// from the groups' current setting and only writes it when changed here.
const orEnabled = ref(false)
const orHour = ref(4)
const orLabel = ref('Simposter-Overlay')
let orInitial = ''
let orWritten = ''  // what this wizard last wrote (v1.9.165)
const orState = () => JSON.stringify([orEnabled.value, orHour.value, orLabel.value.trim()])
const saveOverlayRefresh = async () => {
  // Already written here (Back, then Next again): write a change, turning it off included.
  if (orWritten ? orState() === orWritten : (isRerun ? orState() === orInitial : !orEnabled.value)) return
  orWritten = orState()
  const config = { enabled: orEnabled.value, scheduleCron: `0 ${orHour.value} * * *`, plexLabel: orLabel.value.trim() }
  for (const g of settings.libraryGroups.value.filter(x => x.members.length > 0)) {
    try {
      await fetch(`${apiBase}/api/overlay-refresh/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ group_id: g.id, config }),
      })
    } catch { /* set it later on the Overlay Refresh page */ }
  }
}

// Scan schedule
type ScanFreq = 'never' | 'daily' | 'weekly' | 'custom'
const scanFrequency = ref<ScanFreq>('daily')
const customCron = ref('0 1 * * *')
const scanCronExpression = computed(() => {
  if (scanFrequency.value === 'never') return ''
  if (scanFrequency.value === 'daily') return '0 1 * * *'
  if (scanFrequency.value === 'weekly') return '0 1 * * 0'
  return customCron.value
})

// ── Performance step ───────────────────────────────────────────────────────
// v1.9.158: a new install sends the saved copy by default (a re-run keeps the saved choice).
const existingContentMode = ref<'regenerate' | 'resend'>('resend')
const concurrentRenders = ref(2)
const outputFormat = ref<'jpg' | 'png' | 'webp'>('jpg')
const jpgQuality = ref(95)
const webpQuality = ref(90)

// ── Notifications step ─────────────────────────────────────────────────────
const wantsNotifications = ref(false)
const appriseUrls = ref('')  // one URL per line

// ── Save settings ──────────────────────────────────────────────────────────
const saving = ref(false)
// Everything saveSettings() writes, as last saved. It used to save once per
// wizard, so a change made after going Back from a later step was lost (v1.9.165).
let savedState = ''
const wizardState = () => JSON.stringify([
  [...selectedMovieLibs.value], [...selectedTvLibs.value], wantsPlex.value, plexOk.value, plexUrl.value, plexToken.value,
  usingKometa.value, sendLogosToPlex.value, tmdbApiKey.value, tvdbApiKey.value, fanartApiKey.value,
  concurrentRenders.value, outputFormat.value, jpgQuality.value, webpQuality.value, timezone.value,
  existingContentMode.value, sendLabel.value, labelName.value, scanFrequency.value, scanCronExpression.value,
  defaultPresetId.value, lookPresetChanged.value, installedOverlayConfigIds.value, orState(),
  [...plannedGroups.value], settings.libraryGroups.value.map(g => [g.id, g.members]),
])

// ── Look step (default preset + starter overlays) ──────────────────────────
// The default preset is used for auto-generate on every library group (and the
// Poster API without a server). Ticked starter overlays are installed when
// leaving the step and added to the preset at Finish, for movies and series only.
const lookRef = ref<InstanceType<typeof LookStep> | null>(null)
const defaultPresetId = ref('')
const initialDefaultPresetId = ref('')
const lookOverlayIds = ref<string[]>([])
// v1.9.139: Look step ticks for new titles (all off to start).
const lookExtras = ref({ titlecards: false, thumb: false, backdrop: false })
const installedOverlayConfigIds = ref<string[]>([])
const lookWarned = ref(false)
const lookInstallFailed = ref(false)
const lookPresetChanged = ref(false)
let overlaysAdded = ''  // the preset and overlays already added

// ── Radarr & Sonarr step ───────────────────────────────────────────────────
// Connections save themselves when they test fine. The step is unmounted once
// left, so its group links are read on leaving and applied at Finish.
const arrRef = ref<InstanceType<typeof ArrStep> | null>(null)

// ── Library groups step ─────────────────────────────────────────────────────
// The draft holds the saved groups that take part (renamable, can receive new
// libraries) plus proposed new ones. Built when leaving Libraries.
const groupDraft = ref<LibraryGroup[]>([])
const groupExistingIds = ref<string[]>([])
const groupLockedMembers = ref<string[]>([])
// Groups saved by this wizard run: still editable after going Back to Libraries.
// Kept in the browser until setup is finished (v1.9.53), so a first run that
// was closed half way and opened again still treats them as its own: a library
// unticked this time leaves its group, instead of keeping a hidden group (with
// auto-generate turned on) for a library the user didn't pick.
const WIZARD_GROUPS_KEY = 'simposter-onboarding-groups'
const loadWizardGroups = (): Set<string> => {
  if (isRerun) return new Set()
  try {
    const ids = JSON.parse(localStorage.getItem(WIZARD_GROUPS_KEY) || '[]')
    const known = new Set(settings.libraryGroups.value.map(g => g.id))
    return new Set((Array.isArray(ids) ? ids : []).filter((id: unknown) => typeof id === 'string' && known.has(id)))
  } catch { return new Set() }
}
const rememberWizardGroups = () => {
  try {
    if (isRerun || !wizardGroupIds.size) localStorage.removeItem(WIZARD_GROUPS_KEY)
    else localStorage.setItem(WIZARD_GROUPS_KEY, JSON.stringify([...wizardGroupIds]))
  } catch { /* private mode: only this visit's groups are tidied */ }
}
let wizardGroupIds = loadWizardGroups()

const pickedCandidates = (): LibCandidate[] => {
  const out: LibCandidate[] = []
  if (wantsPlex.value) {
    movieLibSections.value.filter(s => selectedMovieLibs.value.has(s.key))
      .forEach(s => out.push({ serverId: 'plex-1', libraryId: String(s.key), libraryName: s.title, mediaType: 'movie' }))
    tvLibSections.value.filter(s => selectedTvLibs.value.has(s.key))
      .forEach(s => out.push({ serverId: 'plex-1', libraryId: String(s.key), libraryName: s.title, mediaType: 'tv' }))
  }
  nonPlexDiscovered.value
    .filter(d => selectedNonPlexLibs.value.has(nonPlexKey(d)))
    .forEach(d => out.push({ serverId: d.serverId, libraryId: d.libraryId, libraryName: d.libraryName, mediaType: d.mediaType as 'movie' | 'tv' }))
  return out
}

// The libraries the draft was made for. Back and Next again with the same ones
// keeps what was arranged by hand; a saved draft is rebuilt from what was saved.
let groupDraftFor = ''
const buildGroupDraft = () => {
  const saved = settings.libraryGroups.value.filter(g => !wizardGroupIds.has(g.id))
  const candidates = pickedCandidates()
  const picked = new Set(candidates.map(memberKey))
  const madeFor = [...picked].sort().join('|')
  if (groupDraft.value.length && groupDraftFor === madeFor) return
  groupDraftFor = madeFor
  // Saved groups shown: those holding a picked library (all on a re-run: so new
  // libraries can join them). Their own members can't be moved here.
  const shown = saved.filter(g => isRerun || g.members.some(m => picked.has(memberKey(m))))
  groupExistingIds.value = shown.map(g => g.id)
  groupLockedMembers.value = shown.flatMap(g => g.members.map(memberKey))
  // Groups this run already saved keep their arrangement (minus libraries no
  // longer picked); only newly picked libraries get proposed.
  const kept = (JSON.parse(JSON.stringify(settings.libraryGroups.value.filter(g => wizardGroupIds.has(g.id)))) as LibraryGroup[])
    .map(g => ({ ...g, members: g.members.filter(m => picked.has(memberKey(m))) }))
    .filter(g => g.members.length > 0)
  groupDraft.value = [
    ...JSON.parse(JSON.stringify(shown)) as LibraryGroup[],
    ...kept,
    ...proposeGroups(candidates, [...saved, ...kept]),
  ]
}

const saveGroups = async () => {
  groupDraftFor = ''
  const all = settings.libraryGroups.value
  const before = all.filter(g => wizardGroupIds.has(g.id))
  const saved = all.filter(g => !wizardGroupIds.has(g.id))
  const shownIds = new Set(groupExistingIds.value)
  const shown = saved.filter(g => shownIds.has(g.id))
  const final = finalizeGroups(groupDraft.value, shown)
  const created = final.filter(g => !shownIds.has(g.id))
  if (!groupsChanged(final, [...shown, ...before])) return
  const byId = new Map(final.map(g => [g.id, g]))
  settings.libraryGroups.value = [...saved.map(g => byId.get(g.id) || g), ...created]
  wizardGroupIds = new Set(created.map(g => g.id))
  rememberWizardGroups()
  await settings.save()
}
const extrasRef = ref<InstanceType<typeof ExtrasStep> | null>(null)
// Each library's Radarr/Sonarr as ticked on the arr step (v1.9.156), by
// library id: shown and written on the group rules step.
const arrLinks = ref<Record<string, string>>({})
// v1.9.141: webhooks are set up on the Radarr/Sonarr step, but libraries are
// linked to a Radarr/Sonarr on the group step after it. Once that's saved,
// each Radarr/Sonarr gets the webhooks for the libraries now linked to it and
// loses the ones for libraries another one serves. v1.9.142: also on a re-run
// where the webhooks already existed. v1.9.143: a Radarr/Sonarr with no
// webhook of its own uses the address typed here or another one's, and old
// webhooks are only removed once every new one is in, so a library you move
// never ends up with none. Runs in the background, with a note if one fails.
// What the Radarr/Sonarr step asked for (v1.9.145/146): the kinds to add
// webhooks for (none when its tick is off), the address and whether it was
// edited, and the older webhooks ticked for removal. services/arrSync.ts does
// the work, in the background, with a note when it's done or fails.
const arrHooked = ref<ArrHooked>({ types: [], url: '' })
const oldPresets = ref<Record<string, { templateId: string; presetId: string }>>({})
const { success: notifySuccess, info: notifyInfo, error: notifyError } = useNotification()
// v1.9.157: the webhooks are added while Next waits on the Group settings
// step. One that fails (most often an address Radarr/Sonarr can't reach) is
// shown on that step once, and on the Finish page, instead of a toast that
// was gone while the next step was read.
const arrSyncErrors = ref<string[]>([])
const arrSyncWarned = ref(false)
let arrSyncFailedKey = ''
const syncArrWebhooks = async (before: Map<string, string>): Promise<boolean> => {
  const opts = librarySyncOptions(arrHooked.value, settings.libraryGroups.value, settings.arrInstances.value, before)
  if (!opts) return true
  // Next pressed again on the same failing setup: go on without trying again.
  const key = JSON.stringify([opts, [...arrLinksNow(settings.libraryGroups.value, settings.arrInstances.value)]])
  if (arrSyncWarned.value && arrSyncErrors.value.length && key === arrSyncFailedKey) return true
  const r = await syncLibraryWebhooks(settings.arrInstances.value, opts)
  arrSyncErrors.value = r.errors
  const text = syncResultText(r)
  if (text) notifySuccess(text)
  const covered = coveredText(r)
  if (covered) notifyInfo(covered, 12000)
  const copied = presetsCopiedText(r.presets)
  if (copied) notifyInfo(copied, 12000)
  // A new install's libraries get their preset when the wizard saves, later on.
  const none = isRerun ? syncNoPresetText(r) : ''
  if (none) notifyError(none, 15000)
  if (!r.errors.length) { arrSyncWarned.value = false; return true }
  arrSyncFailedKey = key
  if (arrSyncWarned.value) return true
  arrSyncWarned.value = true
  return false
}
const groupRulesRef = ref<InstanceType<typeof GroupRulesStep> | null>(null)
// First run: what to do with the titles already in each library group (started after Finish).
const firstRunChoices = ref<Record<string, FirstRunMode>>({})

// v1.9.160: back up every library's artwork on its server before Simposter
// changes anything (backend/full_copy.py). Ticked on a new install; the
// existing-titles run waits for each library's copy.
const backupArtwork = ref(!isRerun)
const backupTitleCards = ref(true)
const backupEstimateMb = ref<number | null>(null)
const backupFreeMb = ref<number | null>(null)
const loadBackupEstimate = async () => {
  try {
    const res = await fetch(`${getApiBase()}/api/backup/full-copy/estimate?title_cards=${backupTitleCards.value}`)
    if (!res.ok) return
    const d = await res.json()
    backupEstimateMb.value = d.scanned ? d.mb : null
    backupFreeMb.value = d.free_mb ?? null
  } catch { /* the estimate is only a hint */ }
}
watch(backupTitleCards, loadBackupEstimate)
watch(step, s => { if (s === 'firstrun') void loadBackupEstimate() })
const sizeMb = (mb: number) => mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb} MB`
// Shown when there's a group and something to link or match on: a Radarr/
// Sonarr instance, or a Plex library (label rules).
const showGroupRules = computed(() => {
  const groups = settings.libraryGroups.value.filter(g => g.members.length > 0)
  return groups.length > 0  // the artwork plan is for every group (v1.9.96)
})
// Groups whose artwork plan was set on the group settings step: the wizard's
// auto-generate default (applyAutoGenerate) leaves them as picked.
const plannedGroups = ref<Set<string>>(new Set())
const saveGroupRules = async () => {
  const r = groupRulesRef.value
  if (!r || !r.changed()) return
  for (const id of r.planGroupIds()) plannedGroups.value.add(id)
  const ruleIds = r.apply()
  await settings.save()
  if (settings.error.value) return
  for (const id of ruleIds) await reevaluatePosterModes(id)
}

// On a re-run, the preset the groups already use (auto-generate), so stepping
// through without changing it leaves every group as it is.
const currentAutoGeneratePreset = (): string => {
  const all: any[] = [
    ...(settings.plex.value.libraryMappings || []),
    ...(settings.plex.value.tvShowLibraryMappings || []),
    ...settings.libraryGroups.value,
  ]
  return String(all.find(x => x?.autoGeneratePresetId)?.autoGeneratePresetId || '')
}

// Turn on auto-generate with the default preset. Plex libraries keep their
// settings on the Plex library mapping (what automation reads, Quirk #119);
// a group without Plex keeps them on the group.
const applyAutoGenerate = () => {
  const preset = defaultPresetId.value
  // A re-run leaves auto-generate alone unless a different preset was picked.
  if (!preset || (isRerun && !lookPresetChanged.value)) return
  const on = (o: any) => ({ ...o, autoGenerateEnabled: true, autoGeneratePresetId: preset, autoGenerateTemplateId: 'uniformlogo' })
  // A plex library whose group got its artwork plan on the group settings step keeps it.
  const planned = new Set(settings.libraryGroups.value
    .filter(g => plannedGroups.value.has(g.id))
    .flatMap(g => (g.members || []).filter(m => m.serverId === 'plex-1').map(m => String(m.libraryId))))
  const onMap = (m: any) => planned.has(String(m.id)) ? m : on(m)
  settings.plex.value = {
    ...settings.plex.value,
    libraryMappings: (settings.plex.value.libraryMappings || []).map(onMap),
    tvShowLibraryMappings: (settings.plex.value.tvShowLibraryMappings || []).map(onMap),
  }
  settings.libraryGroups.value = settings.libraryGroups.value.map(g =>
    (g.members || []).some(m => m.serverId === 'plex-1') || plannedGroups.value.has(g.id) ? g : on(g))
}

// Add the installed starter overlays to the default preset (movies and series
// only; the backend gives seasons empty lists). Once per preset and overlay choice.
const addOverlaysToDefaultPreset = async () => {
  const key = JSON.stringify([defaultPresetId.value, installedOverlayConfigIds.value])
  if (overlaysAdded === key || !defaultPresetId.value || !installedOverlayConfigIds.value.length) return
  overlaysAdded = key
  try {
    await fetch(`${apiBase}/api/presets/add-overlays`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_id: 'uniformlogo', preset_id: defaultPresetId.value, config_ids: installedOverlayConfigIds.value }),
    })
  } catch { /* the overlays are installed; they can be ticked in the editor */ }
}

const saveSettings = async () => {
  const state = wizardState()
  if (state === savedState) return
  saving.value = true
  try {
    const movieMappings = movieLibSections.value
      .filter(s => selectedMovieLibs.value.has(s.key))
      .map(s => ({ id: s.key, title: s.title, displayName: s.title }))

    const tvMappings = tvLibSections.value
      .filter(s => selectedTvLibs.value.has(s.key))
      .map(s => ({ id: s.key, title: s.title, displayName: s.title }))

    // Labels to remove after sending (Kometa adds "Overlay") -- Plex-only concept
    // (Quirk #93), only meaningful when Plex was actually chosen.
    const labelsToRemove = wantsPlex.value && usingKometa.value ? ['Overlay'] : []

    // sendLogosToPlex applies to any linked server today (Quirk #93 relabeled the UI
    // to say so, though the underlying field name stayed the same) so it's always
    // written -- but the rest of this object (url/token/library mappings) is
    // Plex-specific and only overwritten when Plex was actually chosen this run, so
    // re-running the wizard without Plex can't blank out a real prior Plex connection.
    // Only when Plex was actually connected this run: otherwise the library
    // lists are empty and saving them would wipe the existing Plex libraries.
    settings.plex.value = wantsPlex.value && plexOk.value ? {
      ...settings.plex.value,
      url: plexUrl.value,
      token: plexToken.value,
      movieLibraryName: movieMappings[0]?.title || '',
      movieLibraryNames: movieMappings.map(m => m.title),
      libraryMappings: movieMappings.map(m => withExistingMapping(m, settings.plex.value.libraryMappings)),
      tvShowLibraryName: tvMappings[0]?.title || '',
      tvShowLibraryNames: tvMappings.map(m => m.title),
      tvShowLibraryMappings: tvMappings.map(m => withExistingMapping(m, settings.plex.value.tvShowLibraryMappings)),
      sendLogosToPlex: sendLogosToPlex.value,
    } : {
      ...settings.plex.value,
      sendLogosToPlex: sendLogosToPlex.value,
    }
    settings.tmdb.value = { apiKey: tmdbApiKey.value.trim() }
    settings.tvdb.value = { ...settings.tvdb.value, apiKey: tvdbApiKey.value.trim() }
    settings.fanart.value = { apiKey: fanartApiKey.value.trim() }
    settings.performance.value = {
      ...settings.performance.value,
      concurrentRenders: concurrentRenders.value,
    }
    settings.imageQuality.value = {
      ...settings.imageQuality.value,
      outputFormat: outputFormat.value,
      jpgQuality: jpgQuality.value,
      webpQuality: webpQuality.value,
    }
    settings.timezone.value = timezone.value
    settings.automation.value = {
      ...settings.automation.value,
      existingContentMode: existingContentMode.value,
      // First run only: a re-run keeps what's set in Settings → Automation.
      ...(isRerun ? {} : { webhookAutoSend: true }),
      // "Apply a label after sending" (this step's toggle) tags an item with a label
      // once Simposter sends its poster — that's labelToAdd, not webhookAutoLabels
      // (which instead strips a pre-existing label, e.g. one Kometa/Radarr/Sonarr
      // applied to mark "needs a poster" — handled separately above via
      // defaultLabelsToRemove/usingKometa). Previously this toggle was wired to
      // webhookAutoLabels by mistake, which meant "apply a label" silently did
      // nothing (removing a label that was never there is a no-op) — see CLAUDE.md.
      ...(isRerun ? {} : { webhookAlwaysRegenerateSeason: false, retryUntilTemplateMet: true }),
      // labelToAdd/kometaCompatibility are Plex-only (Quirk #93) -- only include them
      // (overwriting whatever's already there) when Plex was actually chosen this run,
      // matching this step's controls being hidden entirely otherwise.
      ...(wantsPlex.value ? {
        labelToAdd: sendLabel.value ? labelName.value : '',
        kometaCompatibility: usingKometa.value,
      } : {}),
    }
    const allLibIds = [
      ...movieMappings.map(m => m.id),
      ...tvMappings.map(m => m.id),
    ]
    // The scheduled scan covers every server: the Plex libraries listed here (empty =
    // all of them), plus every library group's Jellyfin/Emby libraries. With no Plex,
    // libraryIds is empty and the scheduler just scans the Jellyfin/Emby groups.
    settings.scheduler.value = {
      ...settings.scheduler.value,
      enabled: scanFrequency.value !== 'never',
      cronExpression: scanCronExpression.value || '0 1 * * *',
      // Empty = every library on every server (narrow it later in Settings -> Libraries).
      // A re-run keeps the selection made in Settings.
      libraryIds: isRerun ? (settings.scheduler.value.libraryIds || []) : [],
    }
    // defaultLabelsToRemove keyed by library ID so SettingsView renders correctly --
    // Plex-only concept, skipped entirely when Plex wasn't chosen.
    // First run only: a re-run keeps each library's own list (Kometa compatibility
    // adds "Overlay" when the lists are read anyway, Quirk #227).
    if (!isRerun && wantsPlex.value && plexOk.value) {
      // Merge, so libraries not picked this run keep their own label lists.
      const labelsRecord: Record<string, string[]> = { ...settings.defaultLabelsToRemove.value }
      allLibIds.forEach(id => { labelsRecord[id] = labelsToRemove })
      settings.defaultLabelsToRemove.value = labelsRecord
    }

    // Library groups are created on the 'groups' step (groupProposals.ts).

    applyAutoGenerate()
    await settings.save()
    if (!settings.error.value) savedState = state
    await addOverlaysToDefaultPreset()
    await saveOverlayRefresh()
  } catch { /* still advance */ }
  finally { saving.value = false }
}

// ── Default preset import ──────────────────────────────────────────────────
const importingPreset = ref(false)
const presetImported = ref(false)
const presetError = ref('')

const importDefaultPreset = async () => {
  importingPreset.value = true
  presetError.value = ''
  try {
    const res = await fetch(`${apiBase}/api/presets/default-template?refresh=true`)
    if (!res.ok) throw new Error('Failed to fetch default preset')
    const data = await res.json()
    // keep_existing (v1.9.139): a re-run doesn't reset starter presets you edited.
    const importRes = await fetch(`${apiBase}/api/presets/import?keep_existing=1`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    if (!importRes.ok) throw new Error('Failed to import preset')
    presetImported.value = true
  } catch (e) {
    presetError.value = e instanceof Error ? e.message : 'Import failed'
  } finally {
    importingPreset.value = false
  }
}

// Finish page (v1.9.140): what's really in Presets now, by kind, instead of a fixed list.
const TEMPLATE_KIND: Record<string, string> = {
  uniformlogo: 'poster', titlecard: 'title card', thumbart: 'thumb art', kometa: 'collection',
  backdrop: 'backdrop', collection: 'collection',
}
const KIND_ORDER = ['poster', 'title card', 'thumb art', 'backdrop', 'collection', 'other']
const finishPresetGroups = ref<{ kind: string; names: string[] }[]>([])
const defaultPresetName = ref('')
// v2.2.0-beta.12: whether new titles get a poster by themselves, from what was saved.
const autoSends = computed<'all' | 'some' | 'none'>(() => {
  const mappings = [...(settings.plex.value.libraryMappings || []), ...(settings.plex.value.tvShowLibraryMappings || [])]
  const on = settings.libraryGroups.value.filter(g => (g.members || []).length).map(g => {
    if (g.artPlan) return !!g.artPlan.poster?.auto
    const plex = (g.members || []).find(m => m.serverId === 'plex-1')
    return plex ? !!mappings.find(m => String(m.id) === String(plex.libraryId))?.autoGenerateEnabled : !!g.autoGenerateEnabled
  })
  return on.length && on.every(Boolean) ? 'all' : on.some(Boolean) ? 'some' : 'none'
})
const loadFinishPresets = async () => {
  try {
    const d = await (await fetch(`${apiBase}/api/presets?include_thumb=1`)).json()
    const groups: Record<string, string[]> = {}
    for (const [tid, t] of Object.entries<any>(d || {})) {
      if (tid.startsWith('_') || !Array.isArray(t?.presets)) continue
      const kind = TEMPLATE_KIND[tid] || 'other'
      for (const p of t.presets) {
        ;(groups[kind] ||= []).push(String(p?.name || p?.id || ''))
        if (tid === 'uniformlogo' && String(p?.id) === defaultPresetId.value) defaultPresetName.value = String(p?.name || p?.id)
      }
    }
    finishPresetGroups.value = Object.entries(groups)
      .map(([kind, names]) => ({ kind, names: names.filter(Boolean) }))
      .sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind))
  } catch { finishPresetGroups.value = [] }
}

watch(() => step.value, (st) => { if (st === 'finish') void loadFinishPresets() })

// ── Save Plex settings early (before full saveSettings) ───────────────────
const savePlexEarly = async () => {
  const movieMappings = movieLibSections.value
    .filter(s => selectedMovieLibs.value.has(s.key))
    .map(s => ({ id: s.key, title: s.title, displayName: s.title }))
  const tvMappings = tvLibSections.value
    .filter(s => selectedTvLibs.value.has(s.key))
    .map(s => ({ id: s.key, title: s.title, displayName: s.title }))
  settings.plex.value = {
    ...settings.plex.value,
    url: plexUrl.value,
    token: plexToken.value,
    movieLibraryName: movieMappings[0]?.title || '',
    movieLibraryNames: movieMappings.map(m => m.title),
    libraryMappings: movieMappings.map(m => withExistingMapping(m, settings.plex.value.libraryMappings)),
    tvShowLibraryName: tvMappings[0]?.title || '',
    tvShowLibraryNames: tvMappings.map(m => m.title),
    tvShowLibraryMappings: tvMappings.map(m => withExistingMapping(m, settings.plex.value.tvShowLibraryMappings)),
  }
  await settings.save()
}

// ── Poster API step (no-media-server path only) ───────────────────────────
type PaPreset = { id: string; name?: string }
const paEnabled = ref(true)
const paKey = ref('')            // plaintext only while newly generated; SECRET_MASK when one already exists
const paKeyIsNew = ref(false)
const paMoviePreset = ref('')
const paTvPreset = ref('')
const paWaitSeconds = ref(10)
const paRetentionDays = ref(90)
const paPresets = ref<PaPreset[]>([])
const paSaving = ref(false)
const paError = ref('')
const paKeyEmpty = computed(() => !paKey.value)
// With a freshly generated key the URLs carry the real key, ready to copy into
// another app; a key that already existed comes back masked, so YOUR_KEY is shown.
const paKeyForUrl = computed(() => (paKeyIsNew.value ? encodeURIComponent(paKey.value) : 'YOUR_KEY'))
const paTemplates = computed(() => {
  const base = apiBase.replace(/\/$/, '')
  const q = paKey.value ? `&key=${paKeyForUrl.value}` : ''
  return [
    { label: 'Movies', value: `${base}/poster?tmdb_id={tmdb_id}&type=movie${q}` },
    { label: 'TV shows', value: `${base}/poster?tmdb_id={tmdb_id}&type=tv${q}` },
  ]
})

const loadPosterApiStep = async () => {
  try {
    const res = await fetch(`${apiBase}/api/presets`)
    if (res.ok) paPresets.value = (await res.json())?.uniformlogo?.presets || []
  } catch { /* selects fall back to the "(default)" option */ }
  try {
    const res = await fetch(`${apiBase}/api/poster-api/settings`)
    if (res.ok) {
      const d = await res.json()
      paKey.value = d.key || ''
      // Default to the starter preset simposter-main when nothing is chosen yet.
      const starter = paPresets.value.some(p => p.id === 'simposter-main') ? 'simposter-main' : ''
      paMoviePreset.value = d.defaultMoviePreset || starter
      paTvPreset.value = d.defaultTvPreset || starter
      paWaitSeconds.value = d.waitSeconds ?? 10
      paRetentionDays.value = d.retentionDays ?? 90
    }
  } catch { /* defaults */ }
}

const paGenerateKey = async () => {
  try {
    const res = await fetch(`${apiBase}/api/poster-api/generate-key`, { method: 'POST' })
    if (!res.ok) throw new Error(String(res.status))
    paKey.value = (await res.json()).key
    paKeyIsNew.value = true
  } catch { paError.value = 'Failed to generate a key' }
}
const paCopy = async (text: string) => { await copyToClipboard(text) }

// Saves the Poster API settings and the API keys entered earlier. Servers are never touched.
const savePosterApiStep = async (): Promise<boolean> => {
  paSaving.value = true
  paError.value = ''
  try {
    const res = await fetch(`${apiBase}/api/poster-api/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        enabled: paEnabled.value,
        key: paKey.value,
        defaultMoviePreset: paMoviePreset.value,
        defaultTvPreset: paTvPreset.value,
        waitSeconds: paWaitSeconds.value,
        retentionDays: paRetentionDays.value,
      }),
    })
    if (!res.ok) {
      let msg = `Save failed (${res.status})`
      try { const j = await res.json(); if (j?.detail) msg = String(j.detail) } catch { /* ignore */ }
      paError.value = msg
      return false
    }
    // Keep the store in step (R9) so the settings save below can't send a stale posterApi.
    settings.posterApi.value = { ...(await res.json()) }
    settings.tmdb.value = { apiKey: tmdbApiKey.value.trim() }
    settings.tvdb.value = { ...settings.tvdb.value, apiKey: tvdbApiKey.value.trim() }
    settings.fanart.value = { apiKey: fanartApiKey.value.trim() }
    // No media server: audience ratings come from TMDb (the "server" default
    // would fall back to it anyway; this makes Settings show what's used).
    // Only when there really is no server (a re-run on an install with servers keeps its choice).
    if (!anyServerConfigured.value && ['server', 'plex', 'jellyfin'].includes(settings.mdblist.value.audienceRatingSource)) {
      settings.mdblist.value = { ...settings.mdblist.value, audienceRatingSource: 'tmdb' }
    }
    await settings.save()
    return true
  } catch (e) {
    paError.value = e instanceof Error ? e.message : 'Save failed'
    return false
  } finally {
    paSaving.value = false
  }
}

// ── Navigation ─────────────────────────────────────────────────────────────
// Plex, Jellyfin and Emby are treated the same on the 'connect' step. Next tests
// every picked server that's filled in but not tested yet (an unchanged saved
// server on a re-run needs no click); one that fails stops here with its error.
// A picked server left empty is skipped for this run (add it later in
// Settings -> Media Servers).
const connectedCount = computed(() =>
  (wantsPlex.value && plexOk.value ? 1 : 0) +
  (wantsJellyfinServer.value && jellyfinOk.value ? 1 : 0) +
  (wantsEmbyServer.value && embyOk.value ? 1 : 0) +
  (wantsSiloServer.value && siloOk.value ? 1 : 0)
)
const untestedServers = () => [
  wantsPlex.value && !plexOk.value && plexUrl.value.trim() && plexToken.value.trim() ? testPlex : null,
  wantsJellyfinServer.value && !jellyfinOk.value && jellyfinUrl.value.trim() && jellyfinApiKey.value.trim() ? testJellyfin : null,
  wantsEmbyServer.value && !embyOk.value && embyUrl.value.trim() && embyApiKey.value.trim() ? testEmby : null,
  wantsSiloServer.value && !siloOk.value && siloUrl.value.trim() && siloApiKey.value.trim() ? testSilo : null,
].filter((t): t is () => Promise<void> => !!t)
const canAdvanceConnect = computed(() => connectedCount.value > 0 || untestedServers().length > 0)

const canAdvance = computed(() => {
  if (advancing.value) return false
  if (step.value === 'posterapi') return !paSaving.value
  if (step.value === 'servers') return canAdvanceServers.value
  if (step.value === 'connect') return canAdvanceConnect.value
  if (step.value === 'apikeys') return canAdvanceApiKeys.value
  return true
})

// Navigate by scanning forward/backward through the FULL step list for the next
// one that's in visibleSteps, rather than indexing into visibleSteps -- safe even
// if a handler changes what's visible in the same tick it calls goNext().
// True while a Next click is still working (saving, importing presets...), so
// the button can show a spinner and can't be clicked twice.
const advancing = ref(false)
const goNext = async () => {
  if (advancing.value) return
  advancing.value = true
  try {
    await goNextInner()
  } finally {
    advancing.value = false
  }
}

const goNextInner = async () => {
  if (step.value === 'apikeys') {
    if (librariesPicked && !isRerun) {
      settings.tmdb.value = { apiKey: tmdbApiKey.value.trim() }
      settings.tvdb.value = { ...settings.tvdb.value, apiKey: tvdbApiKey.value.trim() }
      settings.fanart.value = { apiKey: fanartApiKey.value.trim() }
      try { await settings.save() } catch { /* the save at Finish sends it too */ }
      startInitialScans()
    }
    // Import the starter presets now (not at the end) so the look step can list them.
    if (!presetImported.value) await importDefaultPreset()
    if (noServer.value) await loadPosterApiStep()
  }
  if (step.value === 'look') {
    lookPresetChanged.value = !!lookRef.value?.presetChanged()
    installedOverlayConfigIds.value = lookRef.value ? await lookRef.value.installTicked() : []
    lookInstallFailed.value = installedOverlayConfigIds.value.length < lookOverlayIds.value.length
    // Show failed installs once; the next click moves on with what installed.
    if (lookInstallFailed.value && !lookWarned.value) { lookWarned.value = true; return }
    if (noServer.value && defaultPresetId.value && (!isRerun || lookPresetChanged.value)) {
      paMoviePreset.value = defaultPresetId.value
      paTvPreset.value = defaultPresetId.value
    }
  }
  if (step.value === 'arr' && arrRef.value) {
    if (!arrRef.value.canContinue()) return  // webhook box ticked with no address (v1.9.155)
    arrLinks.value = arrRef.value.links()
    arrHooked.value = arrRef.value.hooked()
    oldPresets.value = arrRef.value.oldPresets()
  }
  if (step.value === 'grouprules') {
    const linksBefore = arrLinksNow(settings.libraryGroups.value, settings.arrInstances.value)
    await saveGroupRules()
    if (!(await syncArrWebhooks(linksBefore))) return
  }
  if (step.value === 'extras' && extrasRef.value?.changed()) {
    extrasRef.value.apply()
    try { await settings.save() } catch { /* the save at Finish sends it too */ }
  }
  if (noServer.value) {
    if (step.value === 'posterapi' && !(await savePosterApiStep())) return
  }
  if (step.value === 'connect') {
    // Test what's filled in but untested; a failure stays on this step (each
    // form shows its own error).
    const pending = untestedServers()
    if (pending.length) {
      await Promise.all(pending.map(t => t()))
      if ((wantsPlex.value && !plexOk.value && plexError.value)
        || (wantsJellyfinServer.value && !jellyfinOk.value && jellyfinError.value)
        || (wantsEmbyServer.value && !embyOk.value && embyError.value)
        || (wantsSiloServer.value && !siloOk.value && siloError.value)) return
    }
    // A picked server left empty is skipped for this run.
    if (wantsPlex.value && !plexOk.value) wantsPlex.value = false
    if (wantsJellyfinServer.value && !jellyfinOk.value) wantsJellyfinServer.value = false
    if (wantsEmbyServer.value && !embyOk.value) wantsEmbyServer.value = false
    if (wantsSiloServer.value && !siloOk.value) wantsSiloServer.value = false
    if (plexOk.value) initLibraries()
    // Save Jellyfin/Emby immediately, same reasoning as the Plex early-save below — don't let a
    // real, successfully-tested server sit only in local component state until
    // the wizard's much-later final save, in case the user closes out early.
    // Merge rather than overwrite: mediaServers may already hold entries seeded
    // by the backend (Quirk #57) or from a prior run — replace by id, don't
    // just append blindly (Quirk #70).
    const toAdd = [
      jellyfinOk.value ? addedJellyfinServer.value : null,
      embyOk.value ? addedEmbyServer.value : null,
      siloOk.value && addedSiloServer.value ? { ...addedSiloServer.value, thumbArtAsBackdrop: siloThumbAsBackdrop.value } : null,
    ].filter((s): s is MediaServerEntry => !!s)
    if (toAdd.length) {
      const addIds = new Set(toAdd.map(s => s.id))
      const existing = settings.mediaServers.value.filter(s => !addIds.has(s.id))
      settings.mediaServers.value = [...existing, ...toAdd]
      await settings.save()
    }
    // Discover what's actually on the server(s) just saved, for the upcoming
    // 'libraries' step -- GET /api/media-server/libraries only sees servers
    // already present in the saved mediaServers setting, hence fetching this
    // only after the save above, not any earlier.
    await fetchNonPlexLibraries()
  }
  if (step.value === 'libraries') {
    if (wantsPlex.value) {
      // Save Plex connection + selected library mappings either way -- a
      // re-run still needs this persisted so the wizard doesn't lose it if
      // closed early. Only the SCAN itself (below) is skipped on a re-run.
      await savePlexEarly()
    }
    // First-time onboarding only: scan everything picked, in the background
    // while the user finishes setup. A re-run doesn't (its normal Settings ->
    // Libraries save scans just what changed, Quirk #33).
    // v2.2.0-beta.12: started after the API keys step: a scan without the TMDb
    // key can't tell which TMDb id is right when Plex lists two.
    librariesPicked = true
  }
  if (step.value === 'libraries') buildGroupDraft()
  if (step.value === 'groups') await saveGroups()
  if (step.value === 'performance') await saveSettings()
  if (step.value === 'notifications') {
    // Save notification prefs, then auto-import the default preset in the background
    settings.notifications.value = {
      ...settings.notifications.value,
      appriseEnabled: wantsNotifications.value && !!appriseUrls.value.trim(),
      appriseUrls: wantsNotifications.value
        ? appriseUrls.value.split('\n').map(u => u.trim()).filter(Boolean)
        : [],
    }
    await settings.save()
    // v1.9.139: only if the API keys step's import failed. A second import
    // overwrote the starter preset, wiping the overlays added on Performance.
    if (!presetImported.value) void importDefaultPreset()
  }
  let nextIdx = STEPS.indexOf(step.value) + 1
  while (nextIdx < STEPS.length && !visibleSteps.value.includes(STEPS[nextIdx]!)) nextIdx++
  if (nextIdx < STEPS.length) step.value = STEPS[nextIdx]!
}

// Simposter runs one scan at a time (a second one gets 409), and each scan
// request only returns once that scan is done, so the wizard's scans run one
// after another. Starting them all at once left every library but one
// unscanned. A 409 (another scan is running) waits and tries again.
let initialScansStarted = false  // once per wizard, even if the user steps back
let librariesPicked = false      // the Libraries step was passed
const startInitialScans = () => {
  if (isRerun || initialScansStarted || !librariesPicked) return
  initialScansStarted = true
  // Queued on the server (v1.9.54), so closing the tab doesn't stop the later scans.
  const libraries = nonPlexDiscovered.value
    .filter(d => selectedNonPlexLibs.value.has(nonPlexKey(d)))
    .map(d => ({ server_id: d.serverId, library_id: d.libraryId, media_type: d.mediaType, library_name: d.libraryName || d.libraryId }))
  void fetch(`${apiBase}/api/media-server/initial-scans`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plex: wantsPlex.value, libraries }),
  }).catch(() => { /* the scheduled scan picks them up */ })
}

const goBack = () => {
  let idx = STEPS.indexOf(step.value) - 1
  while (idx >= 0 && !visibleSteps.value.includes(STEPS[idx]!)) idx--
  if (idx >= 0) step.value = STEPS[idx]!
}

// ── Close ──────────────────────────────────────────────────────────────────
const markOnboardingDone = async (saveWizardSettings = true) => {
  try {
    // Defense-in-depth: saveSettings() (above) is only ever triggered from
    // ONE specific step-transition (`if (step.value === 'performance')` in
    // goNext()) -- if that exact moment is ever missed for any reason (an
    // odd navigation path, a step-index edge case, etc.), the wizard's real
    // collected automation/performance/Plex/library-group fields never make
    // it to the backend at all, and they'd otherwise stay stranded at their
    // plain in-memory defaults -- which the unconditional settings.save()
    // below would then persist AS the final result, silently discarding
    // whatever the user actually configured (a real, reported case: the
    // "existing content mode" toggle showing its default in the DB despite
    // being set to "resend" in the wizard). Calling it again here is a safe
    // no-op in the normal case (nothing changed since it last saved),
    // and the real save in the bug case -- either way, this function is the
    // ONE path guaranteed to run on every close/skip.
    // Skip (saveWizardSettings=false) only marks setup as done: the wizard's
    // fields still hold their defaults then, and saving them would overwrite
    // the real settings (timezone, performance, automation, scan schedule...).
    if (saveWizardSettings) await saveSettings()
    settings.onboardingCompleted.value = true
    settings.v2TourCompleted.value = true  // the v2 wizard already covered it
    await settings.save()
    try { localStorage.removeItem(WIZARD_GROUPS_KEY) } catch { /* ignore */ }
    if (saveWizardSettings) {
      await startFirstRun(await startArtworkBackup())
    }
  } catch { /* non-fatal */ }
}

// Start the artwork backup before the existing-titles run, so that run sees
// the libraries as waiting for their copy.
// v1.9.165: a backup that didn't start is passed on too, so the run changes nothing.
type SetupBackup = { copyId: string | null; error: string }
const startArtworkBackup = async (): Promise<SetupBackup | null> => {
  if (!backupArtwork.value) return null
  let error = ''
  try {
    const res = await fetch(`${getApiBase()}/api/backup/full-copy/start`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title_cards: backupTitleCards.value, kind: isRerun ? 'manual' : 'setup' }),
    })
    const d = await res.json().catch(() => ({}))
    if (res.ok && d.copy_id) {
      ;(window as any).startBackupPolling?.()
      return { copyId: String(d.copy_id), error: '' }
    }
    error = typeof d.detail === 'string' ? d.detail : `the server answered ${res.status}`
  } catch { error = "Simposter didn't answer" }
  notifyError(`The artwork backup didn't start: ${error.replace(/\.$/, '')}. Your existing titles weren't changed. Make the backup in Backup & Restore, then run Batch Edit.`, 0)
  return { copyId: null, error }
}

// Start the chosen whole-library runs (one Batch Edit per group, in the
// background). The backend waits for the library scan to finish first.
const startFirstRun = async (backup: SetupBackup | null) => {
  if (backup && !backup.copyId) return  // said above; nothing may change without its backup
  const preset = defaultPresetId.value
  const choices = Object.entries(firstRunChoices.value)
    .filter(([id, mode]) => mode !== 'new_only' && settings.libraryGroups.value.some(g => g.id === id))
    .map(([group_id, mode]) => ({ group_id, mode, preset_id: preset || null }))
  // v1.9.139: each library's own preset is used; the Look preset only fills in.
  if (!choices.length) return
  try {
    await fetch(`${getApiBase()}/api/first-run/start`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
        choices,
        ...(backup ? { backup_required: true, backup_copy_id: backup.copyId, backup_error: backup.error || null } : {}),
      }),
    })
  } catch { /* the watcher says so once Simposter answers again (v1.9.166) */ }
  ;(window as any).watchFirstRun?.()
}

const close = async () => {
  if (noServer.value) {
    // Poster-provider path: the keys and Poster API were already saved on the previous step.
    // Skip the full wizard save (it would write library/scan/performance defaults over a real
    // install's settings on a re-run) and only mark onboarding complete.
    try {
      settings.onboardingCompleted.value = true
      settings.v2TourCompleted.value = true  // the v2 wizard already covered it
      await settings.save()
    } catch { /* non-fatal */ }
    await addOverlaysToDefaultPreset()
    await settings.load()
    emit('done')
    router.push('/poster-api')
    return
  }
  await markOnboardingDone()
  await settings.load()
  emit('done')
  // Scan was already started when the user advanced from the libraries step;
  // just hook into polling so the UI reflects scan progress
  ;(window as any).startScanPolling?.()
}

// Finish → Batch Edit for the first movie library (or TV when there's none),
// for users who want their existing posters made by Simposter too.
const goToBatchEdit = async () => {
  await close()
  const plexMovie = settings.plex.value.libraryMappings?.[0]?.id
  const plexTv = settings.plex.value.tvShowLibraryMappings?.[0]?.id
  const group = (type: 'movie' | 'tv') => settings.libraryGroups.value.find(g => g.mediaType === type && (g.members || []).length)
  if (plexMovie) return router.push({ name: 'batch-edit', query: { library: String(plexMovie) } })
  const gm = group('movie')
  if (gm) return router.push({ name: 'batch-edit', query: { library: gm.members[0]!.libraryId, server: gm.members[0]!.serverId } })
  if (plexTv) return router.push({ name: 'tv-batch-edit', query: { library: String(plexTv) } })
  const gt = group('tv')
  if (gt) return router.push({ name: 'tv-batch-edit', query: { library: gt.members[0]!.libraryId, server: gt.members[0]!.serverId } })
  return router.push({ name: 'batch-edit' })
}

const skip = async () => {
  // v1.9.139: Skip setup still gets the starter presets (kept if you edited them).
  if (!presetImported.value && !importingPreset.value) await importDefaultPreset()
  await markOnboardingDone(false)
  startInitialScans()
  await settings.load()
  emit('done')
}

onMounted(() => {
  initialDefaultPresetId.value = isRerun ? currentAutoGeneratePreset() : ''
  defaultPresetId.value = initialDefaultPresetId.value
  // A re-run starts from the current settings, not the wizard's defaults, so
  // stepping through it doesn't silently reset anything that isn't changed.
  if (isRerun) {
    if (settings.timezone.value) timezone.value = settings.timezone.value
    concurrentRenders.value = settings.performance.value.concurrentRenders ?? concurrentRenders.value
    outputFormat.value = (settings.imageQuality.value.outputFormat as any) || outputFormat.value
    jpgQuality.value = settings.imageQuality.value.jpgQuality ?? jpgQuality.value
    webpQuality.value = settings.imageQuality.value.webpQuality ?? webpQuality.value
    existingContentMode.value = (settings.automation.value.existingContentMode as any) || existingContentMode.value
    sendLogosToPlex.value = !!settings.plex.value.sendLogosToPlex
    usingKometa.value = !!settings.automation.value.kometaCompatibility
    sendLabel.value = !!settings.automation.value.labelToAdd
    if (settings.automation.value.labelToAdd) labelName.value = settings.automation.value.labelToAdd
    const orGroup = settings.libraryGroups.value.find(g => g.overlayRefresh?.enabled)
    if (orGroup) {
      orEnabled.value = true
      const hour = /^0 (\d{1,2}) \* \* \*$/.exec(orGroup.overlayRefresh?.scheduleCron || '')
      if (hour) orHour.value = Number(hour[1])
      if (orGroup.overlayRefresh?.plexLabel != null) orLabel.value = orGroup.overlayRefresh.plexLabel
    }
    const sched = settings.scheduler.value
    if (!sched.enabled) scanFrequency.value = 'never'
    else if (sched.cronExpression === '0 1 * * *') scanFrequency.value = 'daily'
    else if (sched.cronExpression === '0 1 * * 0') scanFrequency.value = 'weekly'
    else { scanFrequency.value = 'custom'; customCron.value = sched.cronExpression || customCron.value }
    const urls = settings.notifications.value.appriseUrls || []
    wantsNotifications.value = !!settings.notifications.value.appriseEnabled && urls.length > 0
    appriseUrls.value = urls.join('\n')
  }
  orInitial = orState()
  if (settings.plex.value.url) plexUrl.value = settings.plex.value.url
  if (settings.plex.value.token) plexToken.value = settings.plex.value.token
  if (settings.tmdb.value.apiKey) tmdbApiKey.value = settings.tmdb.value.apiKey
  if (settings.tvdb.value.apiKey) tvdbApiKey.value = settings.tvdb.value.apiKey
  if (settings.fanart.value.apiKey) fanartApiKey.value = settings.fanart.value.apiKey
  // Re-running the wizard (Settings → Advanced → Run Startup Wizard) with servers
  // already configured: pre-check and prefill. Saved keys come back masked; the
  // test sends the saved server's id so the backend uses the stored key (only
  // for the stored address, Quirk #81), and the saved id is kept so saving
  // restores the key. Plex defaults to checked either way; Jellyfin/Emby only
  // pre-check if an entry of that type already exists.
  wantsPlex.value = true
  const existingJellyfin = settings.mediaServers.value.find(s => s.type === 'jellyfin')
  if (existingJellyfin) {
    wantsJellyfinServer.value = true
    jellyfinUrl.value = existingJellyfin.url
    savedJellyfin.value = { id: existingJellyfin.id, url: existingJellyfin.url }
    if (existingJellyfin.apiKey) jellyfinApiKey.value = existingJellyfin.apiKey  // masked
  }
  const existingEmby = settings.mediaServers.value.find(s => s.type === 'emby')
  if (existingEmby) {
    wantsEmbyServer.value = true
    embyUrl.value = existingEmby.url
    savedEmby.value = { id: existingEmby.id, url: existingEmby.url }
    if (existingEmby.apiKey) embyApiKey.value = existingEmby.apiKey  // masked
  }
  const existingSilo = settings.mediaServers.value.find(s => s.type === 'silo')
  if (existingSilo) {
    wantsSiloServer.value = true
    siloUrl.value = existingSilo.url
    savedSilo.value = { id: existingSilo.id, url: existingSilo.url }
    if (existingSilo.apiKey) siloApiKey.value = existingSilo.apiKey  // masked
    if (existingSilo.pin) siloPin.value = existingSilo.pin  // masked
    siloThumbAsBackdrop.value = !!existingSilo.thumbArtAsBackdrop
  }
})
</script>

<template>
  <Teleport to="body">
    <div class="modal-overlay ob-backdrop">
      <div class="ob-modal">
        <!-- Progress dots -->
        <div class="ob-dots">
          <span
            v-for="(s, i) in visibleSteps"
            :key="s"
            class="ob-dot"
            :class="{ active: i === stepIndex, done: i < stepIndex }"
          />
        </div>

        <!-- ── Welcome ── -->
        <template v-if="step === 'welcome'">
          <div class="ob-icon">🎬</div>
          <h2 class="ob-title">Welcome to Simposter</h2>
          <p class="ob-sub">Let's get you set up in a few quick steps. You'll connect your media server(s), pick your libraries, and configure your defaults.</p>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="skip">Skip setup</button>
            <button class="ob-btn-primary" @click="goNext">Get started</button>
          </div>
        </template>

        <!-- ── Servers (which to configure) ── -->
        <template v-else-if="step === 'servers'">
          <div class="ob-icon">🖥️</div>
          <h2 class="ob-title">Which media server(s) do you use?</h2>
          <label class="ob-lib-row" :class="{ selected: !noServer }" @click="connectMode = 'connect'">
            <span class="ob-checkbox" :class="{ checked: !noServer }" style="border-radius: 50%;"></span>
            Connect a media server (recommended)
          </label>
          <label class="ob-lib-row" :class="{ selected: noServer }" @click="connectMode = 'none'">
            <span class="ob-checkbox" :class="{ checked: noServer }" style="border-radius: 50%;"></span>
            No media server — use Simposter as a poster provider (Poster API)
          </label>
          <p v-if="noServer" class="ob-sub">Simposter will serve posters by TMDb id to other apps. Any media servers you already connected stay as they are.</p>
          <template v-if="!noServer">
          <p class="ob-sub">Pick any combination — Simposter can send posters to more than one server at once.</p>
          <label class="ob-lib-row" :class="{ selected: wantsPlex }" @click="wantsPlex = !wantsPlex">
            <span class="ob-checkbox" :class="{ checked: wantsPlex }">
              <svg v-if="wantsPlex" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </span>
            <img src="/icons/plex.svg" class="ob-server-icon" alt="" />
            Plex
          </label>
          <label class="ob-lib-row" :class="{ selected: wantsJellyfinServer }" @click="wantsJellyfinServer = !wantsJellyfinServer">
            <span class="ob-checkbox" :class="{ checked: wantsJellyfinServer }">
              <svg v-if="wantsJellyfinServer" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </span>
            <img src="/icons/jellyfin.svg" class="ob-server-icon" alt="" />
            Jellyfin
          </label>
          <label class="ob-lib-row" :class="{ selected: wantsEmbyServer }" @click="wantsEmbyServer = !wantsEmbyServer">
            <span class="ob-checkbox" :class="{ checked: wantsEmbyServer }">
              <svg v-if="wantsEmbyServer" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </span>
            <img src="/icons/emby.svg" class="ob-server-icon" alt="" />
            Emby
          </label>
          <label class="ob-lib-row" :class="{ selected: wantsSiloServer }" @click="wantsSiloServer = !wantsSiloServer">
            <span class="ob-checkbox" :class="{ checked: wantsSiloServer }">
              <svg v-if="wantsSiloServer" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </span>
            <img src="/icons/silo.svg" class="ob-server-icon" alt="" />
            Silo
          </label>
          </template>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Connect: one identical section per picked server ── -->
        <template v-else-if="step === 'connect'">
          <div class="ob-icon">🖥️</div>
          <h2 class="ob-title">Connect your servers</h2>
          <p class="ob-sub">Enter the connection details for each server you picked, and test it.</p>

          <div v-if="wantsPlex" class="ob-form ob-server-form">
            <div class="ob-server-heading"><img src="/icons/plex.svg" class="ob-server-icon" alt="" /> Plex</div>
            <PlexSignIn @connected="onPlexSignedIn" />
            <label class="ob-label">Server URL</label>
            <input v-model="plexUrl" class="ob-input" type="url" placeholder="http://192.168.1.100:32400" @keyup.enter="testPlex" @input="plexOk = false" />
            <label class="ob-label">Token</label>
            <input v-model="plexToken" class="ob-input" type="password" placeholder="Plex Web → Account → Authorized Devices" @keyup.enter="testPlex" @input="plexOk = false" />
            <div v-if="plexError" class="ob-error">{{ plexError }}</div>
            <div v-if="plexOk" class="ob-success">
              Connected! Found {{ plexSections.filter(s => s.type === 'movie').length }} movie {{ plexSections.filter(s => s.type === 'movie').length === 1 ? 'library' : 'libraries' }}<template v-if="plexSections.filter(s => s.type === 'show').length > 0"> and {{ plexSections.filter(s => s.type === 'show').length }} TV {{ plexSections.filter(s => s.type === 'show').length === 1 ? 'library' : 'libraries' }}</template>.
            </div>
            <div class="ob-actions ob-server-actions">
              <button class="ob-btn-secondary" :disabled="testingPlex || !plexUrl || !plexToken" @click="testPlex">
                <span v-if="testingPlex" class="ob-spinner" />
                {{ testingPlex ? 'Testing...' : 'Test connection' }}
              </button>
            </div>
          </div>

          <div v-if="wantsJellyfinServer" class="ob-form ob-server-form">
            <div class="ob-server-heading"><img src="/icons/jellyfin.svg" class="ob-server-icon" alt="" /> Jellyfin</div>
            <label class="ob-label">Server URL</label>
            <input v-model="jellyfinUrl" class="ob-input" type="url" placeholder="http://192.168.1.100:8096" @keyup.enter="testJellyfin" @input="onServerUrlInput('jellyfin')" />
            <label class="ob-label">API Key</label>
            <input v-model="jellyfinApiKey" class="ob-input" type="password" placeholder="Dashboard → API Keys" @keyup.enter="testJellyfin" @input="jellyfinOk = false" />
            <div v-if="jellyfinError" class="ob-error">{{ jellyfinError }}</div>
            <div v-if="jellyfinOk" class="ob-success">Connected!</div>
            <div class="ob-actions ob-server-actions">
              <button class="ob-btn-secondary" :disabled="testingJellyfin || !jellyfinUrl || !jellyfinApiKey" @click="testJellyfin">
                <span v-if="testingJellyfin" class="ob-spinner" />
                {{ testingJellyfin ? 'Testing...' : 'Test connection' }}
              </button>
            </div>
          </div>

          <div v-if="wantsEmbyServer" class="ob-form ob-server-form">
            <div class="ob-server-heading"><img src="/icons/emby.svg" class="ob-server-icon" alt="" /> Emby</div>
            <label class="ob-label">Server URL</label>
            <input v-model="embyUrl" class="ob-input" type="url" placeholder="http://192.168.1.100:8096" @keyup.enter="testEmby" @input="onServerUrlInput('emby')" />
            <label class="ob-label">API Key</label>
            <input v-model="embyApiKey" class="ob-input" type="password" placeholder="Dashboard → API Keys" @keyup.enter="testEmby" @input="embyOk = false" />
            <div v-if="embyError" class="ob-error">{{ embyError }}</div>
            <div v-if="embyOk" class="ob-success">Connected!</div>
            <div class="ob-actions ob-server-actions">
              <button class="ob-btn-secondary" :disabled="testingEmby || !embyUrl || !embyApiKey" @click="testEmby">
                <span v-if="testingEmby" class="ob-spinner" />
                {{ testingEmby ? 'Testing...' : 'Test connection' }}
              </button>
            </div>
          </div>

          <div v-if="wantsSiloServer" class="ob-form ob-server-form">
            <div class="ob-server-heading"><img src="/icons/silo.svg" class="ob-server-icon" alt="" /> Silo</div>
            <label class="ob-label">Server URL</label>
            <input v-model="siloUrl" class="ob-input" type="url" placeholder="http://192.168.1.100:8090" @keyup.enter="testSilo" @input="onServerUrlInput('silo')" />
            <label class="ob-label">API Key</label>
            <input v-model="siloApiKey" class="ob-input" type="password" placeholder="Silo admin → API keys" @keyup.enter="testSilo" @input="siloOk = false" />
            <p class="ob-hint-text">Create the key on an admin account and leave every permission unticked (a key with permissions ticked can't upload images). Don't tie it to a profile.</p>
            <label class="ob-label">Profile PIN (optional)</label>
            <input v-model="siloPin" class="ob-input" type="password" autocomplete="off" placeholder="Only if Silo's main profile has a PIN" @keyup.enter="testSilo" @input="siloOk = false" />
            <div v-if="siloError" class="ob-error">{{ siloError }}</div>
            <div v-if="siloOk" class="ob-success">Connected!</div>
            <label class="ob-lib-row" :class="{ selected: siloThumbAsBackdrop }" style="margin-top: 8px;" @click.prevent="siloThumbAsBackdrop = !siloThumbAsBackdrop">
              <span class="ob-checkbox" :class="{ checked: siloThumbAsBackdrop }"><svg v-if="siloThumbAsBackdrop" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
              <span class="ob-row-body">
                <span class="ob-row-title">Send thumb art as the backdrop</span>
                <span class="ob-row-desc" style="display: block;">Silo shows the backdrop where Jellyfin and Emby show thumb art, so thumb art goes there.</span>
              </span>
            </label>
            <div class="ob-actions ob-server-actions">
              <button class="ob-btn-secondary" :disabled="testingSilo || !siloUrl || !siloApiKey" @click="testSilo">
                <span v-if="testingSilo" class="ob-spinner" />
                {{ testingSilo ? 'Testing...' : 'Test connection' }}
              </button>
            </div>
          </div>

          <p class="ob-hint-text" style="margin-top: 12px;">
            Connect at least one server to continue. Any you don't test now are skipped — add them later in Settings → Media Servers.
          </p>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Libraries (covers whichever server(s) were picked) ── -->
        <template v-else-if="step === 'libraries'">
          <div class="ob-icon">📚</div>
          <h2 class="ob-title">Select your libraries</h2>
          <p class="ob-sub">Choose which libraries Simposter should manage.</p>
          <!-- One list per media type, every server's libraries side by side and
               tagged with their server. Plex libraries come from the connection
               test; Jellyfin/Emby ones are discovered right after the 'connect'
               step saves those servers (fetchNonPlexLibraries()). -->
          <div class="ob-lib-section" v-if="(wantsPlex && movieLibSections.length > 0) || nonPlexMovieLibs.length > 0">
            <div class="ob-lib-heading">Movie libraries</div>
            <template v-if="wantsPlex">
              <label v-for="lib in movieLibSections" :key="'plex:' + lib.key" class="ob-lib-row" :class="{ selected: selectedMovieLibs.has(lib.key) }" @click="toggleMovieLib(lib.key)">
                <span class="ob-checkbox" :class="{ checked: selectedMovieLibs.has(lib.key) }">
                  <svg v-if="selectedMovieLibs.has(lib.key)" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </span>
                🎬 {{ lib.title }} <span class="ob-optional">(plex)</span>
              </label>
            </template>
            <label v-for="lib in nonPlexMovieLibs" :key="nonPlexKey(lib)" class="ob-lib-row" :class="{ selected: selectedNonPlexLibs.has(nonPlexKey(lib)) }" @click="toggleNonPlexLib(lib)">
              <span class="ob-checkbox" :class="{ checked: selectedNonPlexLibs.has(nonPlexKey(lib)) }">
                <svg v-if="selectedNonPlexLibs.has(nonPlexKey(lib))" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </span>
              🎬 {{ lib.libraryName }} <span class="ob-optional">({{ lib.serverType }})</span>
            </label>
          </div>
          <div class="ob-lib-section" v-if="(wantsPlex && tvLibSections.length > 0) || nonPlexTvLibs.length > 0">
            <div class="ob-lib-heading">TV show libraries</div>
            <template v-if="wantsPlex">
              <label v-for="lib in tvLibSections" :key="'plex:' + lib.key" class="ob-lib-row" :class="{ selected: selectedTvLibs.has(lib.key) }" @click="toggleTvLib(lib.key)">
                <span class="ob-checkbox" :class="{ checked: selectedTvLibs.has(lib.key) }">
                  <svg v-if="selectedTvLibs.has(lib.key)" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </span>
                📺 {{ lib.title }} <span class="ob-optional">(plex)</span>
              </label>
            </template>
            <label v-for="lib in nonPlexTvLibs" :key="nonPlexKey(lib)" class="ob-lib-row" :class="{ selected: selectedNonPlexLibs.has(nonPlexKey(lib)) }" @click="toggleNonPlexLib(lib)">
              <span class="ob-checkbox" :class="{ checked: selectedNonPlexLibs.has(nonPlexKey(lib)) }">
                <svg v-if="selectedNonPlexLibs.has(nonPlexKey(lib))" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </span>
              📺 {{ lib.libraryName }} <span class="ob-optional">({{ lib.serverType }})</span>
            </label>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Library groups ── -->
        <template v-else-if="step === 'groups'">
          <div class="ob-icon">🗂️</div>
          <h2 class="ob-title">Library groups</h2>
          <p class="ob-sub">Check how your libraries are grouped. Rename a group or move a library if it's in the wrong one.</p>
          <GroupsStep
            v-model:groups="groupDraft"
            :existing-ids="groupExistingIds"
            :locked-members="groupLockedMembers"
          />
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance || advancing" @click="goNext">
              <span v-if="advancing" class="ob-spinner" />
              {{ advancing ? 'Saving…' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── API Keys ── -->
        <template v-else-if="step === 'apikeys'">
          <div class="ob-icon">🔑</div>
          <h2 class="ob-title">API keys</h2>
          <p class="ob-sub">Simposter uses these to fetch posters and logos. Get free keys from each provider's developer portal.</p>
          <div class="ob-form">
            <div class="ob-key-row">
              <div class="ob-key-header">
                <label class="ob-label">TMDb API key <span class="ob-required">required</span></label>
                <a class="ob-key-link" href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener">Get key →</a>
              </div>
              <div class="ob-key-input-row">
                <input v-model="tmdbApiKey" class="ob-input" :class="{ 'ob-input-error': tmdbMissing }" type="password" placeholder="eyJhbGciOiJIUzI1NiJ9..." @input="tmdbStatus = 'idle'" />
                <button class="ob-btn-test" :disabled="!tmdbApiKey.trim() || tmdbStatus === 'testing'" @click="testTmdb">
                  <span v-if="tmdbStatus === 'testing'" class="ob-spinner" />
                  <span v-else>Test</span>
                </button>
              </div>
              <div v-if="tmdbStatus === 'ok'" class="ob-key-status ok">✓ {{ tmdbStatusMsg }}</div>
              <div v-else-if="tmdbStatus === 'error'" class="ob-key-status error">✗ {{ tmdbStatusMsg }}</div>
            </div>
            <div class="ob-key-row">
              <div class="ob-key-header">
                <label class="ob-label">TVDb API key <span class="ob-optional">optional</span></label>
                <a class="ob-key-link" href="https://thetvdb.com/api-information" target="_blank" rel="noopener">Get key →</a>
              </div>
              <div class="ob-key-input-row">
                <input v-model="tvdbApiKey" class="ob-input" type="password" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" @input="tvdbStatus = 'idle'" />
                <button class="ob-btn-test" :disabled="!tvdbApiKey.trim() || tvdbStatus === 'testing'" @click="testTvdb">
                  <span v-if="tvdbStatus === 'testing'" class="ob-spinner" />
                  <span v-else>Test</span>
                </button>
              </div>
              <div v-if="tvdbStatus === 'ok'" class="ob-key-status ok">✓ {{ tvdbStatusMsg }}</div>
              <div v-else-if="tvdbStatus === 'error'" class="ob-key-status error">✗ {{ tvdbStatusMsg }}</div>
              <div v-else class="ob-hint-text" style="margin-top: 4px;">Adds TheTVDB's artwork as another source for shows. TMDb covers shows without it.</div>
            </div>
            <div class="ob-key-row">
              <div class="ob-key-header">
                <label class="ob-label">Fanart.tv API key <span class="ob-optional">optional</span></label>
                <a class="ob-key-link" href="https://fanart.tv/get-an-api-key/" target="_blank" rel="noopener">Get key →</a>
              </div>
              <div class="ob-key-input-row">
                <input v-model="fanartApiKey" class="ob-input" type="password" placeholder="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" @input="fanartStatus = 'idle'" />
                <button class="ob-btn-test" :disabled="!fanartApiKey.trim() || fanartStatus === 'testing'" @click="testFanart">
                  <span v-if="fanartStatus === 'testing'" class="ob-spinner" />
                  <span v-else>Test</span>
                </button>
              </div>
              <div v-if="fanartStatus === 'ok'" class="ob-key-status ok">✓ {{ fanartStatusMsg }}</div>
              <div v-else-if="fanartStatus === 'error'" class="ob-key-status error">✗ {{ fanartStatusMsg }}</div>
              <div class="ob-hint-text">Recommended if you plan to make posters for Plex Collections — it's the only source of franchise/collection logos (TMDb has none).</div>
            </div>
          </div>
          <div v-if="advancing" class="ob-hint-text">Importing the starter presets — this can take a few seconds…</div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">
              <span v-if="advancing" class="ob-spinner" />
              {{ advancing ? 'Importing presets…' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── Look: default preset + starter overlays ── -->
        <template v-else-if="step === 'look'">
          <div class="ob-icon">🎨</div>
          <h2 class="ob-title">Your poster look</h2>
          <p class="ob-sub">Pick the preset new posters use, and any starter overlays you want on them.</p>
          <LookStep
            ref="lookRef"
            v-model:preset-id="defaultPresetId"
            v-model:overlay-ids="lookOverlayIds"
            v-model:extras="lookExtras"
            :has-tv="hasTvLibs"
            :has-thumb-server="(wantsJellyfinServer && jellyfinOk) || (wantsEmbyServer && embyOk) || (wantsSiloServer && siloOk && siloThumbAsBackdrop)"
            :presets-ready="presetImported || !!presetError"
          />
          <div v-if="lookWarned && lookInstallFailed" class="ob-error">
            Some overlays couldn't be added. Click Next to continue without them, or add them later in Overlays.
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">
              <span v-if="advancing" class="ob-spinner" />
              {{ advancing ? 'Adding overlays…' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── Radarr & Sonarr ── -->
        <template v-else-if="step === 'arr'">
          <div class="ob-icon">📡</div>
          <h2 class="ob-title">Radarr &amp; Sonarr</h2>
          <p class="ob-sub">Optional. Connect them so new movies and episodes get their poster as soon as they're imported.</p>
          <ArrStep ref="arrRef" :preset-id="defaultPresetId" :during-setup="!isRerun" />
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Group rules: Radarr/Sonarr per group, poster mode rules ── -->
        <template v-else-if="step === 'grouprules'">
          <div class="ob-icon">🧩</div>
          <h2 class="ob-title">Group settings</h2>
          <p class="ob-sub">What each library gets automatically, and where it comes from. The rest is optional.</p>
          <GroupRulesStep ref="groupRulesRef" :links="arrLinks" :preset-id="defaultPresetId" :extras="lookExtras" :keep-links="isRerun" :old-presets="oldPresets" />
          <div v-if="arrSyncWarned && arrSyncErrors.length" class="ob-error">
            <strong>Some Radarr/Sonarr webhooks weren't added.</strong>
            <div v-for="e in arrSyncErrors" :key="e">{{ e }}</div>
            <div>Go Back to the Radarr &amp; Sonarr step to change the Simposter address, or press Next to carry on without them.</div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance || advancing" @click="goNext">
              <span v-if="advancing" class="ob-spinner" />
              {{ advancing ? 'Saving…' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── First run: what to do with the titles already in each group ── -->
        <template v-else-if="step === 'firstrun'">
          <div class="ob-icon">🚀</div>
          <h2 class="ob-title">Your existing titles</h2>
          <p class="ob-sub">Choose what Simposter does with what's already in each library.</p>
          <FirstRunStep v-model:choices="firstRunChoices" :preset-id="defaultPresetId" />
          <div class="ob-info-box ob-backup-box">
            <label class="ob-backup-check">
              <input type="checkbox" v-model="backupArtwork" @change="loadBackupEstimate" />
              <strong>Back up the artwork your servers have now</strong>
            </label>
            <div class="ob-backup-text">
              Saves every library's posters, season posters, logos, backdrops and other artwork before
              Simposter changes anything. It runs in the background after Finish, and the existing titles above
              wait for it. A title whose artwork couldn't be saved is left as it is. You can put any of it back from Backup &amp; Restore: one title, one library or everything.
            </div>
            <label v-if="backupArtwork" class="ob-backup-check ob-backup-sub">
              <input type="checkbox" v-model="backupTitleCards" />
              Include episode title cards
            </label>
            <div v-if="backupArtwork" class="ob-backup-text">
              <template v-if="backupEstimateMb !== null">
                About {{ sizeMb(backupEstimateMb) }}<template v-if="backupFreeMb !== null">; {{ sizeMb(backupFreeMb) }} free where Simposter keeps its settings</template>.
              </template>
              <template v-else>The size shows here once the library scan has listed your titles.</template>
            </div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Extras: Maintainerr, ratings and lists ── -->
        <template v-else-if="step === 'extras'">
          <div class="ob-icon">⭐</div>
          <h2 class="ob-title">Extras</h2>
          <p class="ob-sub">Optional connections for overlays: "leaving soon" dates, ratings and lists. Skip any you don't use.</p>
          <ExtrasStep ref="extrasRef" />
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="advancing" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">
              <span v-if="advancing" class="ob-spinner" />
              {{ advancing ? 'Saving…' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── Poster API (no media server) ── -->
        <template v-else-if="step === 'posterapi'">
          <div class="ob-icon">🔌</div>
          <h2 class="ob-title">Poster API</h2>
          <p class="ob-sub">Other apps can request a poster by TMDb id and get it rendered with your preset.</p>
          <div class="ob-form">
            <label class="ob-lib-row" :class="{ selected: paEnabled }" @click="paEnabled = !paEnabled">
              <span class="ob-checkbox" :class="{ checked: paEnabled }">
                <svg v-if="paEnabled" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </span>
              Enable Poster API
            </label>
            <div class="ob-key-row">
              <label class="ob-label">API key</label>
              <div class="ob-key-input-row">
                <input class="ob-input ob-input-mono" type="text" :value="paKey" readonly placeholder="No key set" />
                <button v-if="paKeyIsNew" class="ob-btn-test" @click="paCopy(paKey)">Copy</button>
                <button class="ob-btn-test" @click="paGenerateKey">Generate</button>
              </div>
              <div v-if="paKeyEmpty" class="ob-hint-text">Anyone who can reach Simposter can use your TMDb quota through this API — set a key.</div>
              <div v-else-if="paKeyIsNew" class="ob-hint-text">Copy it now — it is masked after setup.</div>
            </div>
            <div class="ob-key-row">
              <label class="ob-label">Default movie preset</label>
              <select class="ob-input" v-model="paMoviePreset">
                <option value="">simposter-main (default)</option>
                <option v-for="p in paPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </div>
            <div class="ob-key-row">
              <label class="ob-label">Default TV preset</label>
              <select class="ob-input" v-model="paTvPreset">
                <option value="">simposter-main (default)</option>
                <option v-for="p in paPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </div>
            <div class="ob-key-row">
              <label class="ob-label">URL formats</label>
              <div v-for="t in paTemplates" :key="t.label" class="ob-hint-text">
                {{ t.label }}: <code style="word-break: break-all;">{{ t.value }}</code>
                <button class="ob-btn-test" style="margin-left: 6px;" @click="paCopy(t.value)">Copy</button>
              </div>
              <div class="ob-hint-text">
                {tmdb_id} is the TMDb id.
                <template v-if="paKeyIsNew"> The URLs include your new key, ready to paste into the other app.</template>
                <template v-else-if="paKey"> Replace YOUR_KEY with your key.</template>
              </div>
            </div>
            <div v-if="paError" class="ob-key-status error">✗ {{ paError }}</div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="!canAdvance" @click="goNext">
              <span v-if="paSaving" class="ob-spinner" /><span v-else>Next</span>
            </button>
          </div>
        </template>

        <!-- ── Automation ── -->
        <template v-else-if="step === 'automation'">
          <div class="ob-icon">⚙️</div>
          <h2 class="ob-title">Automation</h2>
          <p class="ob-sub">A few quick preferences for how Simposter runs in the background.</p>

          <div class="ob-form">
            <!-- Kometa / "Apply a label" — both Plex-only concepts (label add/remove
                 has no Jellyfin/Emby equivalent, Quirk #59/#93), hidden entirely rather
                 than shown-but-inert when Plex wasn't picked on the 'servers' step. -->
            <template v-if="wantsPlex">
              <div class="ob-switch-row" @click="usingKometa = !usingKometa">
                <div class="ob-switch-body">
                  <div class="ob-switch-label">Using Kometa?</div>
                  <div class="ob-switch-desc">If yes, Simposter will remove the "Overlay" label from Plex items after sending a poster so Kometa doesn't overwrite your artwork.</div>
                </div>
                <div class="ob-switch" :class="{ on: usingKometa }"><div class="ob-switch-thumb" /></div>
              </div>

              <div class="ob-switch-row" @click="sendLabel = !sendLabel">
                <div class="ob-switch-body">
                  <div class="ob-switch-label">Apply a label after sending a poster?</div>
                  <div class="ob-switch-desc">Tags Plex items with a label so you can track which posters were generated by Simposter.</div>
                </div>
                <div class="ob-switch" :class="{ on: sendLabel }"><div class="ob-switch-thumb" /></div>
              </div>
              <div v-if="sendLabel" class="ob-indent">
                <label class="ob-label">Label name</label>
                <input v-model="labelName" class="ob-input" type="text" placeholder="Simposter" />
              </div>
            </template>

            <!-- Applies to any linked server today, not Plex-only (Quirk #93) -- shown
                 regardless of which server(s) were picked. -->
            <div class="ob-switch-row" @click="sendLogosToPlex = !sendLogosToPlex">
              <div class="ob-switch-body">
                <div class="ob-switch-label">Send logos to your media server(s)?</div>
                <div class="ob-switch-desc">After generating a poster, also upload the clear logo so it appears in your media info panels.</div>
              </div>
              <div class="ob-switch" :class="{ on: sendLogosToPlex }"><div class="ob-switch-thumb" /></div>
            </div>

            <!-- Overlay Refresh: every library group (hidden without groups). -->
            <template v-if="!noServer">
              <div class="ob-switch-row" @click="orEnabled = !orEnabled">
                <div class="ob-switch-body">
                  <div class="ob-switch-label">Keep overlays up to date (Overlay Refresh)?</div>
                  <div class="ob-switch-desc">Re-checks posters Simposter sent with overlays and re-sends the ones whose overlay now looks different (new ratings, lists, Maintainerr dates).</div>
                </div>
                <div class="ob-switch" :class="{ on: orEnabled }"><div class="ob-switch-thumb" /></div>
              </div>
              <div v-if="orEnabled" class="ob-indent">
                <label class="ob-label">Runs daily at</label>
                <select v-model.number="orHour" class="ob-input ob-select">
                  <option v-for="h in 24" :key="h - 1" :value="h - 1">{{ String(h - 1).padStart(2, '0') }}:00</option>
                </select>
                <template v-if="wantsPlex && plexOk">
                  <label class="ob-label">Plex label for posters with overlays</label>
                  <input v-model="orLabel" class="ob-input" type="text" placeholder="Simposter-Overlay" />
                  <div class="ob-hint-text">Leave empty for no label. Separate from the label above, which goes on every poster Simposter sends.</div>
                </template>
              </div>
            </template>

            <!-- Timezone -->
            <div class="ob-field-group">
              <div class="ob-field-label">Timezone</div>
              <div class="ob-field-desc">Used for scheduled scan times. Auto-detected from your browser.</div>
              <select v-model="timezone" class="ob-input ob-select">
                <option v-for="tz in timezoneOptions" :key="tz" :value="tz">{{ tz }}</option>
              </select>
            </div>

            <!-- Scan schedule -- covers every connected server's libraries. -->
            <div class="ob-field-group">
              <div class="ob-field-label">How often should Simposter scan for new content?</div>
              <div class="ob-seg">
                <button class="ob-seg-btn" :class="{ active: scanFrequency === 'never' }" @click="scanFrequency = 'never'">Never</button>
                <button class="ob-seg-btn" :class="{ active: scanFrequency === 'daily' }" @click="scanFrequency = 'daily'">Daily</button>
                <button class="ob-seg-btn" :class="{ active: scanFrequency === 'weekly' }" @click="scanFrequency = 'weekly'">Weekly</button>
                <button class="ob-seg-btn" :class="{ active: scanFrequency === 'custom' }" @click="scanFrequency = 'custom'">Custom</button>
              </div>
              <div v-if="scanFrequency === 'custom'" class="ob-indent">
                <label class="ob-label">Cron expression</label>
                <input v-model="customCron" class="ob-input ob-input-mono" type="text" placeholder="0 1 * * *" />
                <div class="ob-hint-text">minute hour day month weekday — e.g. <code>0 1 * * *</code> = daily at 1 AM</div>
              </div>
              <div v-else-if="scanFrequency !== 'never'" class="ob-hint-text">{{ scanFrequency === 'daily' ? 'Runs at 1 AM every day' : 'Runs at 1 AM every Sunday' }}</div>
            </div>
          </div>

          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Performance ── -->
        <template v-else-if="step === 'performance'">
          <div class="ob-icon">⚡</div>
          <h2 class="ob-title">Performance</h2>
          <p class="ob-sub">Set rendering defaults. These can be changed any time in Settings → Performance.</p>
          <div class="ob-form">
            <div class="ob-field-group">
              <div class="ob-field-label">When Simposter already made this poster</div>
              <div class="ob-field-desc">For automatic sends only.</div>
              <div class="ob-toggle-group">
                <button class="ob-toggle-btn" :class="{ active: existingContentMode === 'regenerate' }" @click="existingContentMode = 'regenerate'">
                  <span class="ob-toggle-icon">🔄</span>
                  <div><div class="ob-toggle-name">Make it again</div></div>
                </button>
                <button class="ob-toggle-btn" :class="{ active: existingContentMode === 'resend' }" @click="existingContentMode = 'resend'">
                  <span class="ob-toggle-icon">📤</span>
                  <div><div class="ob-toggle-name">Send the saved copy (faster)</div></div>
                </button>
              </div>
            </div>
            <div class="ob-field-group">
              <div class="ob-field-label">Concurrent renders</div>
              <div class="ob-field-desc">Posters generated in parallel during batch runs (1–4).</div>
              <div class="ob-slider-row">
                <input v-model.number="concurrentRenders" type="range" min="1" max="4" class="ob-slider" />
                <span class="ob-slider-val">{{ concurrentRenders }}</span>
              </div>
            </div>
            <div class="ob-field-group">
              <div class="ob-field-label">Output format</div>
              <div class="ob-field-desc">File format for generated posters. JPEG is recommended for Plex compatibility.</div>
              <div class="ob-seg">
                <button class="ob-seg-btn" :class="{ active: outputFormat === 'jpg' }" @click="outputFormat = 'jpg'">JPEG</button>
                <button class="ob-seg-btn" :class="{ active: outputFormat === 'png' }" @click="outputFormat = 'png'">PNG</button>
                <button class="ob-seg-btn" :class="{ active: outputFormat === 'webp' }" @click="outputFormat = 'webp'">WebP</button>
              </div>
            </div>
            <div v-if="outputFormat === 'jpg'" class="ob-field-group">
              <div class="ob-field-label">JPEG quality <span class="ob-quality-val">{{ jpgQuality }}</span></div>
              <div class="ob-slider-row">
                <input v-model.number="jpgQuality" type="range" min="60" max="100" class="ob-slider" />
                <span class="ob-slider-val">{{ jpgQuality }}</span>
              </div>
            </div>
            <div v-if="outputFormat === 'webp'" class="ob-field-group">
              <div class="ob-field-label">WebP quality <span class="ob-quality-val">{{ webpQuality }}</span></div>
              <div class="ob-slider-row">
                <input v-model.number="webpQuality" type="range" min="60" max="100" class="ob-slider" />
                <span class="ob-slider-val">{{ webpQuality }}</span>
              </div>
            </div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="saving" @click="goNext">
              <span v-if="saving" class="ob-spinner" />
              {{ saving ? 'Saving...' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── Notifications ── -->
        <template v-else-if="step === 'notifications'">
          <div class="ob-icon">🔔</div>
          <h2 class="ob-title">Notifications</h2>
          <p class="ob-sub">Get notified when posters are generated via Discord, Slack, email, or 70+ services through Apprise.</p>

          <div class="ob-switch-row" @click="wantsNotifications = !wantsNotifications">
            <div class="ob-switch-body">
              <div class="ob-switch-label">Enable notifications?</div>
              <div class="ob-switch-desc">Uses Apprise — supports Discord, Slack, Telegram, email, and 70+ more via URL schemes.</div>
            </div>
            <div class="ob-switch" :class="{ on: wantsNotifications }"><div class="ob-switch-thumb" /></div>
          </div>

          <div v-if="wantsNotifications" class="ob-indent ob-notif-urls">
            <label class="ob-label">Apprise URL(s) <span class="ob-optional">one per line</span></label>
            <textarea
              v-model="appriseUrls"
              class="ob-input ob-textarea"
              rows="3"
              placeholder="discord://webhook_id/webhook_token&#10;slack://tokenA/tokenB/tokenC"
            />
            <div class="ob-hint-text">Find your URL scheme at <a href="https://github.com/caronc/apprise/wiki" target="_blank" rel="noopener" class="ob-key-link">Apprise wiki →</a></div>
          </div>

          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" @click="goNext">Next</button>
          </div>
        </template>

        <!-- ── Finish ── -->
        <template v-else-if="step === 'finish'">
          <div class="ob-icon">🎉</div>
          <h2 class="ob-title">You're all set!</h2>
          <p v-if="noServer" class="ob-sub">The Poster API is configured. A set of starter presets is ready to go.</p>
          <p v-else-if="isRerun" class="ob-sub">Your changes are saved.</p>
          <p v-else class="ob-sub">Simposter is configured and your library scan has started. A set of starter presets is ready to go.</p>

          <div class="ob-preset-card" :class="{ imported: presetImported }">
            <div class="ob-preset-card-icon">{{ importingPreset ? '⏳' : presetImported ? '✅' : '🎨' }}</div>
            <div class="ob-preset-card-body">
              <div class="ob-preset-card-name">Starter presets</div>
              <div class="ob-preset-card-desc">
                <span v-if="importingPreset">Importing...</span>
                <span v-else-if="presetError" class="ob-preset-card-err">{{ presetError }}</span>
                <template v-else-if="finishPresetGroups.length">
                  <span v-for="(g, i) in finishPresetGroups" :key="g.kind">{{ i ? ' · ' : (presetImported ? 'In Presets now: ' : '') }}{{ g.names.length }} {{ g.kind }} preset{{ g.names.length === 1 ? '' : 's' }} ({{ g.names.slice(0, 4).join(', ') }}{{ g.names.length > 4 ? ', …' : '' }})</span>
                </template>
                <span v-else-if="presetImported">Imported. You'll find them in Presets.</span>
                <span v-else>Poster, title card, thumb art and collection presets you can start from.</span>
              </div>
            </div>
            <div class="ob-preset-card-action">
              <span v-if="importingPreset" class="ob-spinner" />
              <span v-else-if="presetImported" class="ob-imported-badge">✓</span>
            </div>
          </div>

          <div v-if="defaultPresetId" class="ob-info-box">
            <div>Default poster preset: <strong>{{ defaultPresetName || defaultPresetId }}</strong></div>
            <div v-if="installedOverlayConfigIds.length">
              Overlays added to it: {{ installedOverlayConfigIds.length }} (movies and shows, not season posters)
            </div>
            <div v-if="!noServer && autoSends === 'all'">New movies and shows get their poster automatically. Libraries set to MediUX or the server's own posters keep those instead.</div>
            <div v-else-if="!noServer && autoSends === 'some'">New movies and shows get their poster automatically in the libraries with Auto-send on.</div>
            <div v-else-if="!noServer">Auto-send is off, so new movies and shows keep their server's poster until you make one. Turn it on in Settings → Libraries.</div>
          </div>

          <div v-if="!noServer && arrSyncErrors.length" class="ob-error">
            Some Radarr/Sonarr webhooks weren't added, so new downloads there won't get their artwork right away.
            Settings → Media Servers → Webhooks can add them once Radarr/Sonarr can reach Simposter.
          </div>

          <div v-if="!noServer && backupArtwork" class="ob-info-box">
            Your servers' current artwork is backed up in the background first. It's in Backup &amp; Restore once it's done.
          </div>
          <div v-if="!noServer && Object.values(firstRunChoices).some(m => m !== 'new_only')" class="ob-info-box">
            <template v-if="isRerun">Your existing titles will be processed in the background. Progress shows in the corner; you can keep using Simposter.</template>
            <template v-else>Your existing titles will be processed in the background once the library scan finishes. Progress shows in the corner; you can keep using Simposter.</template>
          </div>
          <div v-else-if="!noServer" class="ob-info-box">
            For your existing posters to be made and managed by Simposter, run a Batch Edit.
            <button class="ob-link-btn" @click="goToBatchEdit">Open Batch Edit →</button>
          </div>

          <div v-if="!noServer" class="ob-info-box">
            <div><strong>Also in Simposter v2</strong></div>
            <ul class="ob-finish-list">
              <li>Title cards for episodes: Batch Edit → Title cards, or a show's window.</li>
              <li>Whole sets from MediUX creators: Batch Edit → Import from MediUX.</li>
              <li>{{ wantsJellyfinServer || wantsEmbyServer ? 'Thumb art and backdrops' : 'Backdrops' }}, and per-library rules by {{ wantsPlex ? 'Plex label or ' : '' }}Radarr/Sonarr tag: Settings → Libraries.</li>
            </ul>
          </div>

          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" @click="close">{{ noServer ? 'Go to Poster API' : 'Go to Simposter' }}</button>
          </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.ob-finish-list { margin: 6px 0 0; padding-left: 18px; }
.ob-finish-list li { margin: 2px 0; }
.ob-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9000;
  background: rgba(0, 0, 0, 0.75);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.ob-modal {
  background: var(--surface);
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-radius: 16px;
  padding: 32px 28px 24px;
  width: 100%;
  max-width: 520px;
  max-height: 90vh;
  overflow-y: auto;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.6);
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* Progress dots */
.ob-dots { display: flex; gap: 6px; justify-content: center; }
.ob-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: color-mix(in srgb, var(--text-primary) 15%, transparent);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}
.ob-dot.active { background: var(--accent); width: 20px; border-radius: 4px; }
.ob-dot.done { background: color-mix(in srgb, var(--accent) 40%, transparent); }

.ob-icon { font-size: 34px; text-align: center; line-height: 1; }
.ob-title { margin: 0; font-size: var(--fs-heading); font-weight: 700; color: var(--text-primary); text-align: center; }
.ob-sub { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); text-align: center; line-height: 1.5; }

/* Form */
.ob-form { display: flex; flex-direction: column; gap: 14px; }

.ob-label {
  font-size: var(--fs-caption); font-weight: 600; color: var(--text-secondary);
  margin-bottom: 4px; display: block;
}

.ob-input {
  width: 100%; padding: 9px 11px;
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  border-radius: 8px; color: var(--text-primary); font-size: var(--fs-body);
  box-sizing: border-box; transition: border-color 0.15s;
}
.ob-input:focus { outline: none; border-color: var(--accent); }
.ob-input-error { border-color: rgba(255, 100, 100, 0.5) !important; }
.ob-input-mono { font-family: var(--font-mono); }

/* API key rows */
.ob-key-row { display: flex; flex-direction: column; gap: 5px; }
.ob-key-header { display: flex; align-items: center; justify-content: space-between; }
.ob-key-input-row { display: flex; gap: 6px; }
.ob-key-input-row .ob-input { flex: 1; }
.ob-key-link { font-size: var(--fs-caption); color: var(--accent); text-decoration: none; }
.ob-key-link:hover { text-decoration: underline; }
.ob-key-status { font-size: var(--fs-meta); padding: 3px 0; }
.ob-key-status.ok { color: var(--accent); }
.ob-key-status.error { color: #ff8080; }
.ob-btn-test {
  padding: 0 14px; background: color-mix(in srgb, var(--text-primary) 7%, transparent); color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent); border-radius: 8px; font-size: var(--fs-small);
  font-weight: 600; cursor: pointer; white-space: nowrap; display: flex; align-items: center; gap: 6px;
  transition: background 0.15s; flex-shrink: 0;
}
.ob-btn-test:disabled { opacity: 0.45; cursor: not-allowed; }
.ob-btn-test:not(:disabled):hover { background: color-mix(in srgb, var(--text-primary) 11%, transparent); }
.ob-required { font-size: var(--fs-caption); font-weight: 700; color: #ff8080; text-transform: uppercase; margin-left: 6px; }
.ob-optional { font-size: var(--fs-caption); color: var(--text-secondary); text-transform: uppercase; margin-left: 6px; }

/* Notifications */
.ob-notif-urls { margin-top: 4px; }
.ob-textarea { resize: vertical; min-height: 72px; font-family: var(--font-mono); font-size: var(--fs-small); line-height: 1.5; }

/* Preset card error text */
.ob-preset-card-err { color: #ff8080; }

/* Status messages */
.ob-error { padding: 10px 12px; background: rgba(255, 100, 100, 0.1); border: 1px solid rgba(255, 100, 100, 0.25); border-radius: 8px; color: #ff8080; font-size: var(--fs-small); }
.ob-success { padding: 10px 12px; background: color-mix(in srgb, var(--accent) 10%, transparent); border: 1px solid color-mix(in srgb, var(--accent) 25%, transparent); border-radius: 8px; color: var(--accent); font-size: var(--fs-small); }
.ob-info-box { padding: 10px 12px; background: color-mix(in srgb, var(--accent-2) 10%, transparent); border: 1px solid color-mix(in srgb, var(--accent-2) 25%, transparent); border-radius: 8px; color: color-mix(in srgb, var(--accent-2) 55%, var(--text-primary)); font-size: var(--fs-small); line-height: 1.5; }

/* Library picker */
.ob-lib-section { display: flex; flex-direction: column; gap: 6px; }
.ob-server-form { margin-top: 16px; padding: 14px; border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent); border-radius: 10px; }
.ob-server-heading { display: flex; align-items: center; gap: 8px; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); margin-bottom: 4px; }
.ob-server-actions { justify-content: flex-start; margin-top: 8px; }
.ob-lib-heading { font-size: var(--fs-caption); font-weight: 600; color: var(--text-secondary); text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 2px; }
.ob-lib-row {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent); border-radius: 8px;
  cursor: pointer; font-size: var(--fs-body); color: var(--text-primary); transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; user-select: none;
}
.ob-lib-row:hover { background: color-mix(in srgb, var(--text-primary) 4%, transparent); }
.ob-lib-row.selected { border-color: color-mix(in srgb, var(--accent) 40%, transparent); background: color-mix(in srgb, var(--accent) 8%, transparent); color: var(--text-primary); }
.ob-checkbox {
  width: 18px; height: 18px; border: 2px solid color-mix(in srgb, var(--text-primary) 20%, transparent);
  border-radius: 4px; display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.ob-checkbox.checked { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); }
.ob-server-icon { width: 18px; height: 18px; flex-shrink: 0; }

/* Select */
.ob-select { appearance: none; cursor: pointer; }
.ob-quality-val { font-size: var(--fs-caption); font-weight: 700; color: var(--accent); margin-left: 6px; }

/* Toggle switch */
.ob-switch-row {
  display: flex; align-items: flex-start; gap: 14px; padding: 12px 14px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent); border-radius: 10px;
  cursor: pointer; transition: background 0.15s; user-select: none;
}
.ob-switch-row:hover { background: color-mix(in srgb, var(--text-primary) 3%, transparent); }
.ob-switch-body { flex: 1; }
.ob-switch-label { font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); margin-bottom: 3px; }
.ob-switch-desc { font-size: var(--fs-meta); color: var(--text-secondary); line-height: 1.4; }
.ob-switch {
  width: 38px; height: 22px; border-radius: 11px; flex-shrink: 0;
  background: color-mix(in srgb, var(--text-primary) 12%, transparent); position: relative;
  transition: background 0.2s; margin-top: 2px;
}
.ob-switch.on { background: var(--accent); }
.ob-switch-thumb {
  position: absolute; top: 3px; left: 3px;
  width: 16px; height: 16px; border-radius: 50%; background: #fff;
  transition: transform 0.2s;
}
.ob-switch.on .ob-switch-thumb { transform: translateX(16px); }

/* Indent (for conditional sub-fields) */
.ob-indent { padding-left: 4px; display: flex; flex-direction: column; gap: 4px; }

/* Segmented control */
.ob-seg { display: flex; gap: 4px; margin-top: 4px; }
.ob-seg-btn {
  flex: 1; padding: 7px 4px; font-size: var(--fs-small); font-weight: 600;
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent); border-radius: 7px;
  background: color-mix(in srgb, var(--text-primary) 3%, transparent); color: var(--text-secondary);
  cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.ob-seg-btn:hover { background: color-mix(in srgb, var(--text-primary) 6%, transparent); color: var(--text-primary); }
.ob-seg-btn.active { background: color-mix(in srgb, var(--accent) 12%, transparent); border-color: color-mix(in srgb, var(--accent) 40%, transparent); color: var(--accent); }

.ob-hint-text { font-size: var(--fs-meta); color: var(--text-secondary); margin-top: 4px; }
.ob-hint-text code { font-family: var(--font-mono); background: color-mix(in srgb, var(--text-primary) 6%, transparent); padding: 1px 5px; border-radius: 4px; }

/* Performance toggles */
.ob-field-group { display: flex; flex-direction: column; gap: 6px; }
.ob-field-label { font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); }
.ob-field-desc { font-size: var(--fs-meta); color: var(--text-secondary); line-height: 1.4; }
.ob-toggle-group { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
.ob-toggle-btn {
  display: flex; align-items: center; gap: 12px; padding: 11px 14px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent); border-radius: 8px;
  background: color-mix(in srgb, var(--text-primary) 3%, transparent); color: var(--text-secondary);
  cursor: pointer; text-align: left; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; width: 100%;
}
.ob-toggle-btn:hover { background: color-mix(in srgb, var(--text-primary) 6%, transparent); }
.ob-toggle-btn.active { border-color: color-mix(in srgb, var(--accent) 45%, transparent); background: color-mix(in srgb, var(--accent) 10%, transparent); color: var(--text-primary); }
.ob-toggle-icon { font-size: var(--fs-heading); flex-shrink: 0; }
.ob-toggle-name { font-size: var(--fs-body); font-weight: 600; margin-bottom: 2px; }
.ob-toggle-desc { font-size: var(--fs-meta); opacity: 0.7; }

/* Slider */
.ob-slider-row { display: flex; align-items: center; gap: 12px; margin-top: 4px; }
.ob-slider { flex: 1; accent-color: var(--accent); }
.ob-slider-val { font-size: var(--fs-body); font-weight: 700; color: var(--accent); min-width: 20px; text-align: center; }

/* Preset card */
.ob-preset-card {
  display: flex; align-items: center; gap: 14px; padding: 14px 16px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent); border-radius: 10px;
  background: color-mix(in srgb, var(--text-primary) 3%, transparent); transition: border-color 0.2s, background 0.2s;
}
.ob-preset-card.imported { border-color: color-mix(in srgb, var(--accent) 40%, transparent); background: color-mix(in srgb, var(--accent) 7%, transparent); }
.ob-preset-card-icon { font-size: 28px; flex-shrink: 0; }
.ob-preset-card-body { flex: 1; min-width: 0; }
.ob-preset-card-name { font-size: var(--fs-body); font-weight: 700; color: var(--text-primary); margin-bottom: 3px; }
.ob-preset-card-desc { font-size: var(--fs-meta); color: var(--text-secondary); line-height: 1.4; }
.ob-preset-card-action { flex-shrink: 0; }
.ob-btn-import {
  padding: 8px 16px; background: var(--accent); color: var(--accent-contrast);
  border: none; border-radius: 7px; font-size: var(--fs-small); font-weight: 700;
  cursor: pointer; display: flex; align-items: center; gap: 6px; transition: opacity 0.15s;
}
.ob-btn-import:disabled { opacity: 0.5; cursor: not-allowed; }
.ob-btn-import:not(:disabled):hover { opacity: 0.85; }
.ob-imported-badge { font-size: var(--fs-small); font-weight: 600; color: var(--accent); }

/* Actions */
.ob-actions {
  display: flex; justify-content: flex-end; gap: 8px;
  margin-top: 4px; padding-top: 8px;
  border-top: 1px solid color-mix(in srgb, var(--text-primary) 6%, transparent);
}
.ob-btn-primary {
  padding: 9px 22px; background: var(--accent); color: var(--accent-contrast);
  border: none; border-radius: 8px; font-size: var(--fs-body); font-weight: 700;
  cursor: pointer; display: flex; align-items: center; gap: 8px; transition: opacity 0.15s;
}
.ob-btn-primary:disabled { opacity: 0.45; cursor: not-allowed; }
.ob-btn-primary:not(:disabled):hover { opacity: 0.88; }
.ob-btn-secondary {
  padding: 9px 18px; background: color-mix(in srgb, var(--text-primary) 7%, transparent); color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent); border-radius: 8px; font-size: var(--fs-body);
  font-weight: 600; cursor: pointer; display: flex; align-items: center; gap: 8px; transition: background 0.15s;
}
.ob-btn-secondary:disabled { opacity: 0.45; cursor: not-allowed; }
.ob-btn-secondary:not(:disabled):hover { background: color-mix(in srgb, var(--text-primary) 11%, transparent); }
.ob-btn-secondary.ob-btn-active {
  background: var(--accent); color: var(--accent-contrast); border-color: transparent;
}
.ob-btn-ghost {
  padding: 9px 14px; background: transparent; color: var(--text-secondary);
  border: none; border-radius: 8px; font-size: var(--fs-body); cursor: pointer; transition: color 0.15s;
}
.ob-btn-ghost:hover { color: var(--text-primary); }

/* Spinner */
.ob-link-btn {
  background: none; border: none; padding: 0; margin-left: 4px;
  color: var(--accent); font-size: var(--fs-small); font-weight: 600; cursor: pointer;
}
.ob-link-btn:hover { text-decoration: underline; }
.ob-spinner {
  display: inline-block; width: 14px; height: 14px;
  border: 2px solid color-mix(in srgb, var(--text-primary) 25%, transparent); border-top-color: currentColor;
  border-radius: 50%; animation: ob-spin 0.8s linear infinite;
}
@keyframes ob-spin { to { transform: rotate(360deg); } }

@media (max-width: 520px) {
  .ob-modal { padding: 22px 16px 18px; }
  .ob-title { font-size: var(--fs-title); }
  .ob-seg { flex-wrap: wrap; }
  .ob-seg-btn { flex: none; width: calc(50% - 2px); }
  .ob-preset-card { flex-wrap: wrap; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .ob-modal { background: var(--surface-soft); }
:root[data-theme='light'] .ob-title { color: var(--text-primary); }
:root[data-theme='light'] .ob-sub { color: var(--text-secondary); }
:root[data-theme='light'] .ob-label { color: var(--text-secondary); }
:root[data-theme='light'] .ob-input { color: var(--text-primary); }
:root[data-theme='light'] .ob-key-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-key-status.ok { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-key-status.error { color: color-mix(in srgb, #ff8080 55%, black); }
:root[data-theme='light'] .ob-btn-test { color: var(--text-primary); }
:root[data-theme='light'] .ob-required { color: color-mix(in srgb, #ff8080 55%, black); }
:root[data-theme='light'] .ob-optional { color: var(--text-secondary); }
:root[data-theme='light'] .ob-preset-card-err { color: color-mix(in srgb, #ff8080 55%, black); }
:root[data-theme='light'] .ob-error { color: color-mix(in srgb, #ff8080 55%, black); }
:root[data-theme='light'] .ob-success { color: color-mix(in srgb, var(--accent) 55%, black); }
:root[data-theme='light'] .ob-info-box { color: var(--text-secondary); }
:root[data-theme='light'] .ob-server-heading { color: var(--text-primary); }
:root[data-theme='light'] .ob-lib-heading { color: var(--text-secondary); }
:root[data-theme='light'] .ob-lib-row { color: var(--text-primary); }
:root[data-theme='light'] .ob-lib-row.selected { color: var(--text-primary); }
:root[data-theme='light'] .ob-quality-val { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-switch-label { color: var(--text-primary); }
:root[data-theme='light'] .ob-switch-desc { color: var(--text-secondary); }
:root[data-theme='light'] .ob-seg-btn { color: var(--text-secondary); }
:root[data-theme='light'] .ob-seg-btn:hover { color: var(--text-primary); }
:root[data-theme='light'] .ob-seg-btn.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-hint-text { color: var(--text-secondary); }
:root[data-theme='light'] .ob-field-label { color: var(--text-primary); }
:root[data-theme='light'] .ob-field-desc { color: var(--text-secondary); }
:root[data-theme='light'] .ob-toggle-btn { color: var(--text-secondary); }
:root[data-theme='light'] .ob-toggle-btn.active { color: var(--text-primary); }
:root[data-theme='light'] .ob-slider-val { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-preset-card-name { color: var(--text-primary); }
:root[data-theme='light'] .ob-preset-card-desc { color: var(--text-secondary); }
:root[data-theme='light'] .ob-imported-badge { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .ob-btn-secondary { color: var(--text-primary); }
:root[data-theme='light'] .ob-btn-ghost { color: var(--text-secondary); }
:root[data-theme='light'] .ob-btn-ghost:hover { color: var(--text-primary); }
:root[data-theme='light'] .ob-link-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
.ob-backup-box { display: flex; flex-direction: column; gap: 0.4rem; margin-top: 0.75rem; text-align: left; }
.ob-backup-check { display: inline-flex; align-items: center; gap: 0.5rem; cursor: pointer; }
.ob-backup-sub { margin-left: 1.6rem; font-size: 0.9em; }
.ob-backup-text { margin-left: 1.6rem; font-size: 0.85em; opacity: 0.85; }
</style>
