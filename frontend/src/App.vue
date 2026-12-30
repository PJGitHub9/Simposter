<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, defineAsyncComponent } from 'vue'
// v2.2.0: windows that only open now and then (and the 300 KB of release notes the
// changelog carries) load when first opened, not with the first page.
import { useRoute, useRouter } from 'vue-router'
import Sidebar, { type MenuItem } from './components/layout/Sidebar.vue'
import { extraArtFor, thumbSlot } from '@/services/thumbTargets'
import TopNav from './components/layout/TopNav.vue'
import EditorPane from './components/editor/EditorPane.vue'
import TvShowEditorPane from './components/editor/TvShowEditorPane.vue'
const KometaCreatorPane = defineAsyncComponent(() => import('./components/editor/KometaCreatorPane.vue'))
import ActivityTray from './components/layout/ActivityTray.vue'
import NotificationContainer from './components/NotificationContainer.vue'
import ConfirmDialog from './components/ui/ConfirmDialog.vue'
const UpdateAnnouncementModal = defineAsyncComponent(() => import('./components/UpdateAnnouncementModal.vue'))
import { markVersionSeen } from '@/services/lastSeenVersion'
const ChangelogModal = defineAsyncComponent(() => import('./components/ChangelogModal.vue'))
const OnboardingModal = defineAsyncComponent(() => import('./components/OnboardingModal.vue'))
const PosterSetupGuide = defineAsyncComponent(() => import('./components/settings/PosterSetupGuide.vue'))
const QuickStartGuide = defineAsyncComponent(() => import('./components/QuickStartGuide.vue'))
import SectionTabs, { type SectionTab } from './components/layout/SectionTabs.vue'
import SearchEditChoiceModal, { type SearchEditChoice } from './components/SearchEditChoiceModal.vue'
const LogoEditorModal = defineAsyncComponent(() => import('./components/LogoEditorModal.vue'))
const BackdropEditorModal = defineAsyncComponent(() => import('./components/BackdropEditorModal.vue'))
const ThumbArtModal = defineAsyncComponent(() => import('./components/ThumbArtModal.vue'))
const SquareArtModal = defineAsyncComponent(() => import('./components/SquareArtModal.vue'))
import { useUiStore, type TabKey } from './stores/ui'
import { useMovies } from './composables/useMovies'
import { useTvShows } from './composables/useTvShows'
import { useSettingsStore } from './stores/settings'
import { useNotification } from '@/composables/useNotification'
import { useScanStore } from './stores/scan'
import { useServerless } from './composables/useServerless'
import { LIBRARY_ROUTE_NAMES } from './router'
import { useOperationStatus } from './stores/operationStatus'
import { getApiBase } from '@/services/apiBase'
import { libraryInfo } from '@/services/libraryLabel'
import { onboardingLaunchRequested, notifyOnboardingSaved, v2TourLaunchRequested } from '@/composables/useOnboardingLauncher'
const V2TourModal = defineAsyncComponent(() => import('./components/V2TourModal.vue'))
import { apiEditorRequest } from '@/composables/useApiEditorLauncher'
import { APP_VERSION } from '@/version'

// Phase 8a -- a LibraryGroup with at least one member but NO Plex member represents a
// standalone Jellyfin/Emby-only library (created via Settings -> Libraries's "Jellyfin/
// Emby Libraries" section). Gives each one its own sidebar tab, keyed
// `movies-group-{id}`/`tv-shows-group-{id}` so handleTabSelect/handleSubmenuClick's
// existing `tab.replace('movies-', '')`-style parsing naturally yields `group-{id}`,
// which resolveLibraryTarget() below already knows how to turn into a real
// {server, library} pair -- no prefix-branching needed at the call sites.
// Which Artwork/Tools tabs a library shows is decided by sectionTabs below.
const nonPlexGroupTabs = (mediaType: 'movie' | 'tv'): MenuItem[] => {
  // Saved groups only: a group renamed or added in Settings appears after Save.
  const groups = (settings.savedLibraryGroups.value || []).filter(g =>
    g.mediaType === mediaType &&
    (g.members?.length ?? 0) > 0 &&
    !(g.members || []).some(m => m.serverId === 'plex-1')
  )
  const prefix = mediaType === 'movie' ? 'movies' : 'tv-shows'
  const icon = mediaType === 'movie' ? '\u{1F3AC}' : '\u{1F4FA}'
  // Same entries as a Plex library's menu; the Artwork and Tools pages decide
  // which tabs apply (no Square Art without Plex, Media Mirror only with two or
  // more servers).
  const movieItems: [string, string][] = [
    ['batch', '\u{270F}\uFE0F Batch Edit'],
    ['boxsets', 'Boxsets'],
    ['collections', '\u{1F4DA} Collections'],
    ['tools', '\u{1F9F0} Tools'],
  ]
  const tvItems: [string, string][] = [
    ['tv-batch', '\u{270F}\uFE0F Batch Edit'],
    ['tv-boxsets', 'Boxsets'],
    ['tv-collections', '\u{1F4DA} Collections'],
    ['tv-tools', '\u{1F9F0} Tools'],
  ]
  const items = mediaType === 'movie' ? movieItems : tvItems
  return groups.map(g => ({
    key: `${prefix}-group-${g.id}`,
    label: `${icon} ${g.name || 'Library'}`,
    submenu: items
      .map(([k, label]) => ({ key: `${k}-group-${g.id}`, label }))
  }))
}

// Resolves a tab-derived `libId` (either a raw Plex library id, as today, or
// `group-{libraryGroupId}` for a Phase 8a non-Plex tab) into the {library, server}
// query params a route push needs. Omits `server` entirely for the Plex case so every
// existing URL/bookmark stays byte-identical (the backend already defaults to "plex-1"
// when the param is absent).
const resolveLibraryTarget = (libId: string): { library: string; server?: string } => {
  if (libId.startsWith('group-')) {
    const groupId = libId.slice('group-'.length)
    const group = (settings.savedLibraryGroups.value || []).find(g => g.id === groupId)
    const member = group?.members?.[0]
    if (member) return { library: member.libraryId, server: member.serverId }
  }
  return { library: libId }
}

const tabs = computed<MenuItem[]>(() => {
  // Check if Plex is configured
  const plexConfigured = settings.plexActive.value
  // Phase 8a -- a Jellyfin/Emby-only install (no Plex at all) is no longer locked out
  // of the app; it just has no Plex-derived tabs below. See onMounted()'s matching gate.
  // Server-less mode (onboarding done, no server): reduced nav built on the Poster API.
  // No Backup / Restore: that page backs up per-library server artwork. The
  // database backup (presets, overlays, settings, pinned posters) is in
  // Settings -> Advanced.
  if (serverless.value) {
    return [
      { key: 'poster-api', label: '\u{1F50C} Poster API' },
      { key: 'template-manager', label: '\u{1F3A8} Presets' },
      { key: 'overlay-config-manager', label: '\u{1F4D0} Overlays' },
      { key: 'logs', label: '\u{1F4DD} Logs' },
      { key: 'settings', label: '\u{2699}\uFE0F Settings' },
      { key: 'help', label: '\u{2753} Help' }
    ]
  }

  // Not onboarded yet and nothing configured: only show Settings
  if (!anyServerConfigured.value) {
    return [
      { key: 'settings', label: '\u{2699}\uFE0F Settings' }
    ]
  }

  // A Plex-configured install with no real library mappings yet gets ZERO
  // Plex-derived tabs -- not a phantom "Movies" tab. That fallback used to
  // synthesize one from the legacy movieLibraryName setting, from before
  // library tracking went through explicit per-group linking
  // (LibraryGroupCard.vue's "Link a Plex library..." picker) -- a real,
  // reported bug once testPlexConnection() stopped auto-populating
  // libraryMappings on a successful test (see SettingsView.vue): every
  // Plex-configured-but-nothing-linked-yet install now hit this fallback
  // and got a tab with no corresponding entry anywhere in Settings ->
  // Libraries at all. A Plex-less install with only Jellyfin/Emby
  // configured already correctly gets zero Plex-derived tabs here too --
  // its libraries show up via nonPlexGroupTabs() below instead, and a
  // linked Plex library shows up here the moment it's actually linked
  // (settings.plex.value.libraryMappings gains a real entry then).
  const libs = plexConfigured && settings.plex.value.libraryMappings
    ? settings.plex.value.libraryMappings
    : []

  const movieTabs: MenuItem[] = libs.map((lib, idx) => ({
    key: `movies-${lib.id || idx}`,
    label: `\u{1F3AC} ${lib.displayName || lib.title || `Library ${idx + 1}`}`,
    submenu: [
      { key: `batch-${lib.id || idx}`, label: '\u{270F}\uFE0F Batch Edit' },
      { key: `boxsets-${lib.id || idx}`, label: 'Boxsets' },
      { key: `collections-${lib.id || idx}`, label: '\u{1F4DA} Collections' },
      { key: `tools-${lib.id || idx}`, label: '\u{1F9F0} Tools' }
    ]
  }))

  const tvLibs = plexConfigured && settings.plex.value.tvShowLibraryMappings && settings.plex.value.tvShowLibraryMappings.length
    ? settings.plex.value.tvShowLibraryMappings
    : []

  const tvShowTabs: MenuItem[] = tvLibs.length > 0 ? tvLibs.map((lib, idx) => ({
    key: `tv-shows-${lib.id || idx}`,
    label: `\u{1F4FA} ${lib.displayName || lib.title || `TV Library ${idx + 1}`}`,
    submenu: [
      { key: `tv-batch-${lib.id || idx}`, label: '\u{270F}\uFE0F Batch Edit' },
      { key: `tv-boxsets-${lib.id || idx}`, label: 'Boxsets' },
      { key: `tv-collections-${lib.id || idx}`, label: '\u{1F4DA} Collections' },
      { key: `tv-tools-${lib.id || idx}`, label: '\u{1F9F0} Tools' }
    ]
  })) : []

  return [
    ...movieTabs,
    ...nonPlexGroupTabs('movie'),
    ...tvShowTabs,
    ...nonPlexGroupTabs('tv'),
    { key: 'template-manager', label: '\u{1F3A8} Presets' },
    { key: 'overlay-config-manager', label: '\u{1F4D0} Overlays' },
    // Only once enabled (Settings -> Media Servers -> Poster API).
    ...(settings.posterApiEnabledSaved.value ? [{ key: 'poster-api', label: '\u{1F50C} Poster API' }] : []),
    { key: 'history', label: '\u{1F4CB} History' },
    { key: 'settings', label: '\u{2699}\uFE0F Settings' },
    { key: 'logs', label: '\u{1F4DD} Logs' },
    { key: 'help', label: '\u{2753} Help' }
  ]
})

const ui = useUiStore()
const route = useRoute()
const router = useRouter()
const searchQuery = ref('')
const sidebarOpen = ref(false)
const sidebarCollapsed = ref(localStorage.getItem('sidebarCollapsed') === 'true')
const showChangelog = ref(false)
// Mounted the first time it opens, then kept (so closing still animates).
const changelogMounted = ref(false)
watch(showChangelog, (v) => { if (v) changelogMounted.value = true })
const showOnboarding = ref(false)
const settingsLoadFailed = ref(false)

// What's New only for installs that are set up; a brand-new install gets the
// setup wizard instead (it used to open What's New behind the wizard).
const showUpdateAnnouncement = computed(
  () => settings.loaded.value && settings.onboardingCompleted.value && !showOnboarding.value && !showV2Tour.value
    && settings.v2TourCompleted.value
)

// v1.9.99: the "Welcome to Simposter v2" walkthrough, once, for installs set up
// before v2 (the v2 setup wizard sets v2TourCompleted itself). It stands in for
// What's New until it is done or skipped. "Not now" hides it for this tab session.
const v2TourLater = (() => { try { return sessionStorage.getItem('simposter-v2-tour-later') === '1' } catch { return false } })()
const v2TourHidden = ref(v2TourLater)
const v2TourForced = ref(false)
const showV2Tour = computed(() => settings.loaded.value && settings.onboardingCompleted.value && !showOnboarding.value
  && (v2TourForced.value || (!settings.v2TourCompleted.value && !v2TourHidden.value)))
watch(v2TourLaunchRequested, (val) => { if (val > 0) v2TourForced.value = true })
function onV2TourClose() {
  v2TourForced.value = false
  v2TourHidden.value = true
}

const POSTER_GUIDE_PENDING = 'simposter-poster-guide-pending'
function onOnboardingDone() {
  // The wizard was the introduction; don't follow it with this version's notes.
  void markVersionSeen(APP_VERSION)
  showOnboarding.value = false
  showQuickGuide.value = true
  // v1.9.139: the poster setup guide no longer follows the wizard (it covers the
  // same ground); it stays in Settings → Libraries and Help.
  try { localStorage.removeItem(POSTER_GUIDE_PENDING) } catch { /* ignore */ }
  notifyOnboardingSaved()
}

async function retrySettingsLoad() {
  await settings.load()
  if (settings.loaded.value) window.location.reload()
}
const showQuickGuide = ref(false)

// Settings → Advanced's "Run Startup Wizard" button lives in a routed view, well outside
// where OnboardingModal is mounted here — see useOnboardingLauncher.ts for why this is a
// counter rather than a boolean re-triggering `showOnboarding`.
watch(onboardingLaunchRequested, (val) => {
  if (val > 0) showOnboarding.value = true
})

// Poster API page / server-less search "Open in editor": a TMDb-identified item with no
// media-server rating key. Synthetic key (never sent as a rating key -- the editors gate
// on `apiMode`). Uses its own `apiEdit=<type>:<id>` query param rather than `edit`:
// `edit` is resolved by tryOpenEditItem() against the library lists by rating key OR
// TMDb/TVDB id, so a bare TMDb id there could open an unrelated library item.
watch(apiEditorRequest, (req) => {
  if (!req) return
  const mediaType = req.mediaType === 'tv' ? 'tv-show' : 'movie'
  ui.setSelectedMovie({
    key: `api-${req.mediaType}-${req.tmdb_id}`,
    title: req.title,
    // /api/preview's movie_year is an int -- an empty year must be omitted, not ''.
    year: req.year || undefined,
    poster: null,
    tmdb_id: req.tmdb_id,
    apiMode: true,
    mediaType
  } as any)
  const { edit: _edit, ...rest } = route.query
  router.push({ query: { ...rest, apiEdit: `${req.mediaType}:${req.tmdb_id}` } })
  apiEditorRequest.value = null
})

// Browser back/forward for an API-mode editor: close it when its apiEdit param goes away
// or no longer names the open item (there's no list to re-open an API item from).
watch(() => route.query.apiEdit, (apiEdit) => {
  const sel = ui.selectedMovie.value as any
  if (!sel?.apiMode) return
  const expected = `${sel.mediaType === 'tv-show' ? 'tv' : 'movie'}:${sel.tmdb_id}`
  if (apiEdit !== expected) ui.setSelectedMovie(null)
})

// After the first setup (v1.9.47): how each library gets its posters, once.
const showPosterGuide = ref(false)
const posterGuideReady = () =>
  anyServerConfigured.value && settings.libraryGroups.value.some(g => (g.members || []).length > 0)
const posterGuidePending = () => { try { return localStorage.getItem(POSTER_GUIDE_PENDING) === '1' } catch { return false } }
const closePosterGuide = () => {
  showPosterGuide.value = false
  try { localStorage.removeItem(POSTER_GUIDE_PENDING) } catch { /* ignore */ }
}
// A reload after setup (quick guide closed by the reload, not "Let's go!"): show it now.
const checkPendingPosterGuide = () => {
  if (settings.loaded.value && settings.onboardingCompleted.value && !showOnboarding.value && !showQuickGuide.value
      && !showPosterGuide.value && posterGuidePending() && posterGuideReady()) showPosterGuide.value = true
}
const handleQuickGuideDone = () => {
  showQuickGuide.value = false
  const firstLib = settings.plex.value.libraryMappings?.[0]
  if (firstLib?.id) {
    router.push({ name: 'movies', query: { library: firstLib.id } })
    return
  }
  // Phase 8a -- no Plex library at all, fall back to the first Jellyfin/Emby-only group
  const firstGroup = nonPlexGroupTabs('movie')[0]
  if (firstGroup) {
    router.push({ name: 'movies', query: resolveLibraryTarget(firstGroup.key.replace('movies-', '')) })
  } else {
    router.push({ name: 'movies' })
  }
}

const toggleSidebar = () => {
  sidebarOpen.value = !sidebarOpen.value
}

const toggleSidebarCollapsed = () => {
  sidebarCollapsed.value = !sidebarCollapsed.value
  localStorage.setItem('sidebarCollapsed', String(sidebarCollapsed.value))
}

const closeSidebar = () => {
  sidebarOpen.value = false
}
const { movies, hydratePostersFromSession } = useMovies()
const { tvShows } = useTvShows()
const settings = useSettingsStore()
const { error: notifyError } = useNotification()
// The poster setup guide still pending after a reload (see checkPendingPosterGuide).
watch([() => settings.loaded.value, () => settings.onboardingCompleted.value, showOnboarding, showQuickGuide], checkPendingPosterGuide)
onMounted(checkPendingPosterGuide)
const { anyServerConfigured, serverless } = useServerless()
const scan = useScanStore()
const operationStatus = useOperationStatus()
let scanPoller: number | null = null
let batchPoller: number | null = null
let backupPoller: number | null = null

// State for all-libraries search
const allLibrariesMovies = ref<{ libraryName: string; mediaType: string; movies: any[] }[]>([])
const allLibrariesTvShows = ref<{ libraryName: string; mediaType: string; shows: any[] }[]>([])
const allLibrariesLoaded = ref(false)

// Search groups for libraries that aren't Plex mappings (Jellyfin/Emby
// libraries in a Library Group), labeled via the shared libraryInfo() helper.
// Libraries not tracked anywhere are skipped, matching the Plex loop above.
function nonPlexSearchGroups(
  grouped: Map<string, any[]>,
  mediaType: 'movie' | 'tv-show',
  plexLibs: { id?: string | number }[],
): { libraryName: string; mediaType: string; items: any[] }[] {
  const plexIds = new Set(plexLibs.map(l => String(l.id || 'default')))
  const out: { libraryName: string; mediaType: string; items: any[] }[] = []
  for (const [libId, items] of grouped) {
    if (plexIds.has(String(libId)) || !items.length) continue
    const info = libraryInfo(libId)
    if (!info || info.serverId === 'plex-1') continue
    out.push({ libraryName: info.label, mediaType, items })
  }
  return out
}

// Search sections, one per library group: copies of the same title on the
// group's servers (same TMDb id, TVDB for shows) become one result led by the
// group's preferred server (else Plex), with the others as other_servers, so
// the editor can send to all of them -- like opening it from the merged grid.
// Groups with "merge items" off keep one result per copy. Libraries in no
// group keep the old per-library sections.
function buildSearchGroups(items: any[], mediaType: 'movie' | 'tv-show', plexLibs: { id?: string | number; displayName?: string; title?: string }[]) {
  const groupType = mediaType === 'tv-show' ? 'tv' : 'movie'
  const lgroups = (settings.libraryGroups.value || []).filter(g => g.mediaType === groupType && (g.members || []).length)
  const memberOf = new Map<string, any>()
  for (const g of lgroups) for (const m of g.members) memberOf.set(`${m.serverId}:${m.libraryId}`, g)
  const inGroup = new Map<string, any[]>()
  const loose = new Map<string, any[]>()
  for (const it of items) {
    const g = memberOf.get(`${it.server_id || 'plex-1'}:${it.library_id}`)
    if (g) {
      if (!inGroup.has(g.id)) inGroup.set(g.id, [])
      inGroup.get(g.id)!.push(it)
    } else {
      const lib = String(it.library_id || 'default')
      if (!loose.has(lib)) loose.set(lib, [])
      loose.get(lib)!.push(it)
    }
  }
  const out: { libraryName: string; mediaType: string; items: any[] }[] = []
  for (const g of lgroups) {
    const groupItems = inGroup.get(g.id) || []
    if (!groupItems.length) continue
    let merged: any[] = groupItems
    if (g.mergeItems !== false) {
      const byId = new Map<string, any[]>()
      merged = []
      for (const it of groupItems) {
        const id = mediaType === 'tv-show' ? (it.tvdb_id || it.tmdb_id) : it.tmdb_id
        if (!id) { merged.push(it); continue }
        if (!byId.has(String(id))) byId.set(String(id), [])
        byId.get(String(id))!.push(it)
      }
      const prefer = g.preferredServerId || 'plex-1'
      for (const copies of byId.values()) {
        const lead = copies.find(c => (c.server_id || 'plex-1') === prefer)
          || copies.find(c => (c.server_id || 'plex-1') === 'plex-1') || copies[0]
        const others = copies.filter(c => c !== lead && (c.server_id || 'plex-1') !== (lead.server_id || 'plex-1'))
        merged.push(others.length ? {
          ...lead,
          other_servers: others.map(c => ({ server_id: c.server_id || 'plex-1', rating_key: c.key })),
          also_on: others.map(c => c.server_id || 'plex-1'),
        } : lead)
      }
    }
    const plexMember = g.members.find((m: any) => m.serverId === 'plex-1')
    const plexLib = plexMember ? plexLibs.find(l => String(l.id) === String(plexMember.libraryId)) : undefined
    out.push({ libraryName: g.name || plexLib?.displayName || plexLib?.title || 'Library', mediaType, items: merged })
  }
  // Libraries in no group: Plex mappings in their order, then the rest.
  for (const lib of plexLibs) {
    const libItems = loose.get(String(lib.id || 'default'))
    if (libItems?.length) {
      out.push({ libraryName: lib.displayName || lib.title || (mediaType === 'tv-show' ? 'TV Shows' : 'Movies'), mediaType, items: libItems })
      loose.delete(String(lib.id || 'default'))
    }
  }
  out.push(...nonPlexSearchGroups(loose, mediaType, []))
  return out
}

// Fetch all movies and TV shows from all libraries for search
const fetchAllLibrariesContent = async () => {
  const apiBase = getApiBase()
  
  // Get or initialize poster cache from sessionStorage
  let posterCache: Record<string, string | null> = {}
  if (typeof sessionStorage !== 'undefined') {
    try {
      const cached = sessionStorage.getItem('simposter-poster-cache')
      if (cached) {
        posterCache = JSON.parse(cached)
      }
    } catch {
      /* ignore */
    }
  }
  
  // Fetch movies
  try {
    const res = await fetch(`${apiBase}/api/movies`)
    if (res.ok) {
      const allMovies = await res.json()

      // Cache poster URLs
      for (const movie of allMovies) {
        if (movie.key && movie.poster) {
          posterCache[movie.key] = movie.poster
        }
      }

      const movieLibs = settings.plex.value.libraryMappings && settings.plex.value.libraryMappings.length
        ? settings.plex.value.libraryMappings
        : [{ id: settings.plex.value.movieLibraryName || 'default', displayName: 'Movies', title: 'Movies' }]

      allLibrariesMovies.value = buildSearchGroups(allMovies, 'movie', movieLibs).map(g => ({ ...g, movies: g.items }))
    }
  } catch {
    /* ignore */
  }

  // Fetch TV shows
  try {
    const res = await fetch(`${apiBase}/api/tv-shows`)
    if (res.ok) {
      const allShows = await res.json()

      // Cache poster URLs
      for (const show of allShows) {
        if (show.key && show.poster) {
          posterCache[show.key] = show.poster
        }
      }

      const tvLibs = settings.plex.value.tvShowLibraryMappings && settings.plex.value.tvShowLibraryMappings.length
        ? settings.plex.value.tvShowLibraryMappings
        : []

      allLibrariesTvShows.value = buildSearchGroups(allShows, 'tv-show', tvLibs).map(g => ({ ...g, shows: g.items }))
    }
  } catch {
    /* ignore */
  }

  // Save poster cache to sessionStorage
  if (typeof sessionStorage !== 'undefined') {
    try {
      sessionStorage.setItem('simposter-poster-cache', JSON.stringify(posterCache))
    } catch {
      /* ignore */
    }
  }

  allLibrariesLoaded.value = true
}

// Grouped content for search - use fetched data when available, fallback to sessionStorage
const groupedContentForSearch = computed(() => {
  const groups: (
    | { libraryName: string; mediaType: string; movies: any[] }
    | { libraryName: string; mediaType: string; shows: any[] }
  )[] = []

  // Add movies if loaded
  if (allLibrariesLoaded.value && (allLibrariesMovies.value.length > 0 || allLibrariesTvShows.value.length > 0)) {
    groups.push(...allLibrariesMovies.value)
    groups.push(...allLibrariesTvShows.value)
    return groups
  }

  // Fallback to sessionStorage
  const movieLibs = settings.plex.value.libraryMappings && settings.plex.value.libraryMappings.length
    ? settings.plex.value.libraryMappings
    : [{ id: settings.plex.value.movieLibraryName || 'default', displayName: 'Movies', title: 'Movies' }]

  const tvLibs = settings.plex.value.tvShowLibraryMappings && settings.plex.value.tvShowLibraryMappings.length
    ? settings.plex.value.tvShowLibraryMappings
    : []

  if (typeof sessionStorage !== 'undefined') {
    // Movies from sessionStorage
    for (const lib of movieLibs) {
      const libId = lib.id || 'default'
      const libName = lib.displayName || lib.title || 'Movies'
      const cacheKey = `simposter-movies-cache-${libId}`
      try {
        const raw = sessionStorage.getItem(cacheKey)
        if (raw) {
          const libMovies = JSON.parse(raw)
          if (Array.isArray(libMovies) && libMovies.length > 0) {
            groups.push({
              libraryName: libName,
              mediaType: 'movie',
              movies: libMovies
            })
          }
        }
      } catch {
        /* ignore */
      }
    }

    // TV shows from sessionStorage
    for (const lib of tvLibs) {
      const libId = lib.id || 'default'
      const libName = lib.displayName || lib.title || 'TV Shows'
      const cacheKey = `simposter-tv-shows-cache-${libId}`
      try {
        const raw = sessionStorage.getItem(cacheKey)
        if (raw) {
          const libShows = JSON.parse(raw)
          if (Array.isArray(libShows) && libShows.length > 0) {
            groups.push({
              libraryName: libName,
              mediaType: 'tv-show',
              shows: libShows
            })
          }
        }
      } catch {
        /* ignore */
      }
    }
  }

  return groups
})

// Reverse of resolveLibraryTarget() above -- given the CURRENT route's
// already-resolved library/server query params, finds which non-Plex-only
// LibraryGroup (if any) they belong to and returns its `group-{id}` suffix,
// matching the tab key nonPlexGroupTabs() generated for it. Without this,
// activeTab/activeSubmenu below would rebuild a tab key straight from
// route.query.library (correct for a Plex tab, where that query param IS
// already the tab-key suffix) -- but for a Jellyfin/Emby-only group tab, the
// URL carries the group's *resolved member's own* library id (e.g. a real
// Jellyfin library id), never the group id itself, so the rebuilt key could
// never match the tab's actual `group-{id}` key -- Sidebar.vue's
// `tab.key === activeKey` check always failed, so a group tab's submenu
// (Logos/Backdrops/etc) silently never rendered at all, and the tab never
// showed as active/highlighted either. Plex tabs are unaffected (serverId
// defaults to/equals 'plex-1', early-returns libQuery unchanged).
const resolveTabSuffix = (libQuery: string, serverQuery: string): string => {
  if (!libQuery) return libQuery
  const serverId = serverQuery || 'plex-1'
  if (serverId === 'plex-1') return libQuery
  const group = (settings.libraryGroups.value || []).find(g =>
    (g.members || []).some(m => m.serverId === serverId && m.libraryId === libQuery)
  )
  return group ? `group-${group.id}` : libQuery
}

// A library page opened without ?library= (e.g. the root URL redirects to a bare
// /movies) used to load EVERY library of that type, unmerged, while the sidebar
// highlighted the first tab. Fill in that first tab's library so the page matches
// the sidebar and the library group's merge applies.
const MOVIE_LIBRARY_ROUTES = new Set(['movies', 'batch-edit', 'boxsets', 'collections', 'logos', 'backdrops', 'square-art', 'thumb-art', 'media-mirror', 'overlay-refresh', 'poster-import', 'local-assets'])
const TV_LIBRARY_ROUTES = new Set(['tv-shows', 'tv-batch-edit', 'tv-boxsets', 'tv-collections', 'tv-logos', 'tv-backdrops', 'tv-square-art', 'tv-thumb-art', 'tv-media-mirror', 'tv-overlay-refresh', 'tv-poster-import', 'tv-local-assets'])
watch(
  [() => route.name, () => route.query.library, () => settings.loaded.value, tabs],
  () => {
    if (!settings.loaded.value || route.query.library) return
    const name = String(route.name || '')
    let prefix: string | null = null
    if (MOVIE_LIBRARY_ROUTES.has(name)) prefix = 'movies-'
    else if (TV_LIBRARY_ROUTES.has(name)) prefix = 'tv-shows-'
    else if (name === 'backup') prefix = route.query.type === 'tv-show' ? 'tv-shows-' : 'movies-'
    if (!prefix) return
    const first = tabs.value.find(t => t.key.startsWith(prefix as string))
    if (!first) return
    router.replace({ name: route.name as string, query: { ...route.query, ...resolveLibraryTarget(first.key.slice(prefix.length)) } })
  },
  { immediate: true }
)

// Artwork and Tools: one sidebar entry each per library; the pages inside them
// keep their own routes and show a tab strip (SectionTabs.vue) to switch.
const ARTWORK_ROUTES = {
  movie: ['logos', 'backdrops', 'square-art', 'thumb-art'],
  tv: ['tv-logos', 'tv-backdrops', 'tv-square-art', 'tv-thumb-art'],
}
const TOOLS_ROUTES = {
  movie: ['overlay-refresh', 'media-mirror', 'poster-import', 'local-assets'],
  tv: ['tv-overlay-refresh', 'tv-media-mirror', 'tv-poster-import', 'tv-local-assets'],
}

const sectionTabs = computed<{ title: string; tabs: SectionTab[] } | null>(() => {
  if (serverless.value) return null
  const name = String(route.name || '')
  const isBackup = name === 'backup'
  const isTv = isBackup ? route.query.type === 'tv-show' : name.startsWith('tv-')
  const kind = isTv ? 'tv' : 'movie'
  const gridRoute = isTv ? 'tv-shows' : 'movies'
  // The library grid shares the artwork switch (Posters | Logos | ...), so the
  // artwork pages are reached from the library itself, not a separate menu entry.
  const section = (ARTWORK_ROUTES[kind].includes(name) || name === gridRoute) ? 'artwork'
    : (TOOLS_ROUTES[kind].includes(name) || isBackup) ? 'tools' : null
  if (!section) return null
  const library = String(route.query.library || '')
  const server = String(route.query.server || 'plex-1')
  const query: Record<string, string> = { library }
  if (route.query.server) query.server = String(route.query.server)
  const group = (settings.libraryGroups.value || []).find(g =>
    (g.members || []).some(m => m.serverId === server && m.libraryId === library)
  )
  const members = group?.members || [{ serverId: server, libraryId: library }]
  const hasPlex = members.some(m => m.serverId === 'plex-1')
  // Thumb Art needs a Jellyfin/Emby member, or a Silo sending it as the backdrop (v1.9.98).
  const hasNonPlex = members.some(m => thumbSlot(m.serverId, settings.mediaServers.value) !== null)
  const p = isTv ? 'tv-' : ''
  const tab = (routeName: string, label: string): SectionTab => ({
    key: routeName, label, to: { name: routeName, query }, active: name === routeName,
  })
  if (section === 'artwork') {
    return {
      title: 'Show',
      tabs: [
        tab(gridRoute, 'Posters'),
        tab(`${p}logos`, 'Logos'),
        tab(`${p}backdrops`, 'Backdrops'),
        ...(hasPlex ? [tab(`${p}square-art`, 'Square Art')] : []),
        ...(hasNonPlex ? [tab(`${p}thumb-art`, 'Thumb Art')] : []),
      ],
    }
  }
  return {
    title: 'Tools',
    tabs: [
      tab(`${p}overlay-refresh`, 'Overlay Refresh'),
      ...(members.length > 1 ? [tab(`${p}media-mirror`, 'Media Mirror')] : []),
      { ...tab(`${p}poster-import`, 'Poster Import'), groupStart: true },
      tab(`${p}local-assets`, 'Local Assets'),
      {
        key: 'backup', label: 'Backup / Restore',
        to: { name: 'backup', query: { ...query, type: isTv ? 'tv-show' : 'movie' } },
        active: isBackup,
      },
    ],
  }
})

const activeTab = computed<TabKey>(() => {
  if (serverless.value) return (route.name as TabKey) || 'poster-api'
  const libQuery = resolveTabSuffix((route.query.library as string) || '', (route.query.server as string) || '')
  if (route.name === 'backup' && (route.query.type as string) === 'tv-show') {
    if (libQuery) return `tv-shows-${libQuery}`
    const firstTvLib = settings.plex.value.tvShowLibraryMappings && settings.plex.value.tvShowLibraryMappings[0]
    return `tv-shows-${firstTvLib?.id || 'default'}`
  }
  if (route.name === 'batch-edit' || route.name === 'boxsets' || route.name === 'local-assets' || route.name === 'movies' || route.name === 'collections' || route.name === 'backup' || route.name === 'logos' || route.name === 'backdrops' || route.name === 'square-art' || route.name === 'thumb-art' || route.name === 'media-mirror' || route.name === 'overlay-refresh' || route.name === 'poster-import') {
    if (libQuery) return `movies-${libQuery}`
    // fallback to first lib key
    const firstLib = settings.plex.value.libraryMappings && settings.plex.value.libraryMappings[0]
    return `movies-${firstLib?.id || 'default'}`
  }
  if (route.name === 'tv-shows' || route.name === 'tv-batch-edit' || route.name === 'tv-boxsets' || route.name === 'tv-collections' || route.name === 'tv-local-assets' || route.name === 'tv-logos' || route.name === 'tv-backdrops' || route.name === 'tv-square-art' || route.name === 'tv-thumb-art' || route.name === 'tv-media-mirror' || route.name === 'tv-overlay-refresh' || route.name === 'tv-poster-import') {
    if (libQuery) return `tv-shows-${libQuery}`
    // fallback to first TV lib key
    const firstTvLib = settings.plex.value.tvShowLibraryMappings && settings.plex.value.tvShowLibraryMappings[0]
    return `tv-shows-${firstTvLib?.id || 'default'}`
  }
  return (route.name as TabKey) || 'movies'
})

const activeSubmenu = computed<string>(() => {
  const libQuery = resolveTabSuffix((route.query.library as string) || '', (route.query.server as string) || '')
  if (route.name === 'batch-edit') return `batch-${libQuery || 'default'}`
  if (route.name === 'boxsets') return `boxsets-${libQuery || 'default'}`
  if (route.name === 'tv-boxsets') return `tv-boxsets-${libQuery || 'default'}`
  if (route.name === 'tv-batch-edit') return `tv-batch-${libQuery || 'default'}`
  if (route.name === 'collections') return `collections-${libQuery || 'default'}`
  if (route.name === 'tv-collections') return `tv-collections-${libQuery || 'default'}`
  const lib = libQuery || 'default'
  const name = String(route.name || '')
  if (ARTWORK_ROUTES.movie.includes(name)) return `artwork-${lib}`
  if (ARTWORK_ROUTES.tv.includes(name)) return `tv-artwork-${lib}`
  if (TOOLS_ROUTES.movie.includes(name)) return `tools-${lib}`
  if (TOOLS_ROUTES.tv.includes(name)) return `tv-tools-${lib}`
  if (name === 'backup') return route.query.type === 'tv-show' ? `tv-tools-${lib}` : `tools-${lib}`
  return ''
})
const showBackButton = computed(() => !!ui.selectedMovie.value)

const handleSelect = (movie: { key: string; title: string; year?: number | string; poster?: string | null; tmdb_id?: string | number; tvdb_id?: string | number; mediaType?: 'movie' | 'tv-show' | 'collection'; creatorMode?: 'simposter' | 'kometa' }) => {
  // Guard against native DOM events being passed instead of movie objects
  if (!movie || typeof movie !== 'object' || !movie.key || !movie.title) {
    return
  }
  // Trust an explicitly emitted mediaType (e.g. collections, which carry their own
  // creatorMode too) — only fall back to route-based inference for the plain
  // movie/TV grids, which don't emit one.
  const mediaType = movie.mediaType || (route.name === 'tv-shows' ? 'tv-show' : 'movie')
  ui.setSelectedMovie({ ...movie, mediaType })

  // Push a new history entry so the browser back button returns to the exact page/sort state
  const itemId = mediaType === 'tv-show' ? (movie.tvdb_id || movie.key) : (movie.tmdb_id || movie.key)
  router.push({ query: { ...route.query, edit: String(itemId) } })
}

const handleTabSelect = (tab: TabKey) => {
  // Always close editor if open
  if (ui.selectedMovie.value) {
    ui.setSelectedMovie(null)
  }
  if (tab.startsWith('movies-')) {
    const libId = tab.replace('movies-', '')
    router.push({ name: 'movies', query: resolveLibraryTarget(libId) })
  } else if (tab.startsWith('tv-shows-')) {
    const libId = tab.replace('tv-shows-', '')
    router.push({ name: 'tv-shows', query: resolveLibraryTarget(libId) })
  } else {
    router.push({ name: tab })
  }
}

const handleBack = () => {
  ui.setSelectedMovie(null)

  // Remove edit parameter from URL, keep other query params
  const { edit, apiEdit, ...remainingQuery } = route.query
  router.replace({ query: remainingQuery })
}

// Library loaders (posters, library contents, scan status). Runs from onMounted, and
// again when a server-less session gets its first server configured mid-session.
// Guarded so overlapping calls never run twice at once; startScanPolling() itself
// clears any existing interval, so polling can't be double-started either.
let libraryLoading: Promise<void> | null = null
const startLibraryLoading = () => {
  if (libraryLoading) return libraryLoading
  hydratePostersFromSession()
  scan.checking.value = true
  libraryLoading = Promise.allSettled([
    fetchAllLibrariesContent(),
    fetchScanStatus().then((running) => {
      if (running) startScanPolling()
      else scan.checking.value = false
    }),
  ]).then(() => undefined).finally(() => {
    libraryLoading = null
  })
  return libraryLoading
}

onMounted(async () => {
  const applyTheme = (theme: string) => {
    document.documentElement.dataset.theme = theme
  }
  applyTheme(settings.theme.value)
  watch(
    () => settings.theme.value,
    (t) => applyTheme(t)
  )

  // Wait for settings to load before checking Plex configuration
  if (!settings.loaded.value) {
    await settings.load()
  }

  // Check if any server is configured — show onboarding for new users. Phase 8a: an
  // install with only Jellyfin/Emby configured (no Plex) is no longer redirected to
  // Settings — matches the tabs computed's identical anyServerConfigured check above.
  // Only a settings load that SUCCEEDED can say "not set up yet". A refused or
  // failed load (rate limit, server restarting) leaves onboardingCompleted at
  // its default false, which used to open the setup wizard on a configured
  // install; show a reload message instead.
  if (!settings.loaded.value) {
    settingsLoadFailed.value = true
  } else if (!settings.onboardingCompleted.value) {
    showOnboarding.value = true
  } else if (serverless.value && LIBRARY_ROUTE_NAMES.has(String(route.name || ''))) {
    // Server-less mode lands on the Poster API page (the router guard handles deep links).
    router.replace('/poster-api')
  }

  // Server-less mode has no libraries to load, search or scan.
  if (!serverless.value) startLibraryLoading()
  // Check if batch operation is running
  fetchBatchStatus().then((running) => {
    if (running) startBatchPolling()
  })
  // Check if backup operation is running
  fetchBackupStatus().then((running) => {
    if (running) startBackupPolling()
  })

  // Restore edit state from URL if present
  if (route.query.edit) {
    // We need to wait for content to load before we can find the item
    // This will be handled by a watcher below
  }
})

// Onboarding can finish (or the last server can be removed) while a library page is open.
watch(serverless, (v, old) => {
  if (v && LIBRARY_ROUTE_NAMES.has(String(route.name || ''))) {
    ui.setSelectedMovie(null)
    router.replace('/poster-api')
  }
  // server-less -> configured mid-session: start the library loaders onMounted skipped
  if (old && !v) startLibraryLoading()
})

const tryOpenEditItem = () => {
  const editId = route.query.edit
  if (!editId || ui.selectedMovie.value) return
  const mediaType = route.name === 'tv-shows' ? 'tv-show' : 'movie'
  const allItems = mediaType === 'tv-show' ? tvShows.value : movies.value
  const id = String(editId)
  // History links pass the server's own item id (a Plex rating key or a
  // Jellyfin/Emby id); the grid's own links pass the TMDb/TVDB id. Try the
  // item id first, including a merged card's other server copies, then the
  // TMDb/TVDB id.
  const item = allItems.find((m: any) => String(m.key) === id
      || (m.other_servers || []).some((o: any) => String(o.rating_key) === id))
    || (() => {
      // The same title can be in two libraries (4K and regular): the open one's first.
      const same = allItems.filter((m: any) => String((mediaType === 'tv-show' ? m.tvdb_id : m.tmdb_id) || m.key) === id)
      return same.find((m: any) => inLibrary(m, String(route.query.library || ''))) || same[0]
    })()
  if (item) {
    ui.setSelectedMovie({ ...item, mediaType })
  }
}

// Watch for URL edit parameter changes (browser back/forward)
watch(() => route.query.edit, (editId) => {
  if (editId && !ui.selectedMovie.value) {
    tryOpenEditItem()
  } else if (!editId && ui.selectedMovie.value && !(ui.selectedMovie.value as any).apiMode) {
    // Edit parameter removed, close editor (an API-mode editor tracks `apiEdit` instead)
    ui.setSelectedMovie(null)
  }
})

// When items load after navigation (e.g. from History), apply a pending edit param
watch([movies, tvShows], () => {
  tryOpenEditItem()
})

onUnmounted(() => {
  stopScanPolling()
  stopBatchPolling()
  stopBackupPolling()
})

const fetchScanStatus = async () => {
  const apiBase = getApiBase()
  try {
    const res = await fetch(`${apiBase}/api/scan-progress`)
    if (!res.ok) return false
    const data = await res.json()
    if (scan.applyStatus) scan.applyStatus(data)
    else scan.checking.value = false
    return data.state === 'running'
  } catch {
    scan.checking.value = false
    return false
  }
}

const startScanPolling = () => {
  stopScanPolling()
  const apiBase = getApiBase()
  scanPoller = window.setInterval(async () => {
    try {
      const res = await fetch(`${apiBase}/api/scan-progress`)
      if (!res.ok) return
      const data = await res.json()
      if (scan.applyStatus) scan.applyStatus(data)
      if (data.state && data.state !== 'running') {
        stopScanPolling()
      }
    } catch {
      /* ignore */
    }
  }, 1000)
}

const stopScanPolling = () => {
  if (scanPoller !== null) {
    clearInterval(scanPoller)
    scanPoller = null
  }
}

// App.vue never unmounts (it's the root component) -- polling ownership
// lives here, driven purely by the shared scan store's own visibility,
// instead of being tied to whichever page happened to trigger the scan
// (SettingsView.vue used to run its own separate poller for this, started
// only when ITS OWN scanLibrary() fired a scan and explicitly stopped by
// onBeforeRouteLeave the moment the user navigated away -- but the overlay
// itself is globally visible via this same shared store regardless of
// route, so navigating away mid-scan froze it at whatever state that
// component's poller last captured, even though the scan kept running
// server-side the whole time). Watching scan.visible here means polling
// starts/stops correctly regardless of which page started the scan or
// whether that page is still mounted.
watch(() => scan.visible.value, (visible) => {
  if (visible) startScanPolling()
  else stopScanPolling()
})

// Batch progress polling
const fetchBatchStatus = async () => {
  const apiBase = getApiBase()
  try {
    const res = await fetch(`${apiBase}/api/batch-progress`)
    if (!res.ok) return false
    const data = await res.json()
    operationStatus.applyStatus(data, 'batch')
    return data.state === 'running'
  } catch {
    return false
  }
}

const startBatchPolling = () => {
  stopBatchPolling()
  const apiBase = getApiBase()
  const startedAt = Date.now()
  const GRACE_PERIOD = 3000 // 3s grace period for backend to receive request and set state to "running"

  const pollOnce = async () => {
    try {
      const res = await fetch(`${apiBase}/api/batch-progress`)
      if (!res.ok) return
      const data = await res.json()
      const inGracePeriod = Date.now() - startedAt < GRACE_PERIOD

      if (data.state === 'running') {
        // Batch is running — show progress immediately
        operationStatus.applyStatus(data, 'batch')
      } else if (!inGracePeriod) {
        // Grace period elapsed — batch is truly done (or never started), apply final state and stop
        operationStatus.applyStatus(data, 'batch')
        stopBatchPolling()
      }
      // During grace period with non-running state: skip — old "done" from previous batch
    } catch {
      /* ignore */
    }
  }

  // Delay first poll slightly so the batch request reaches the backend first
  setTimeout(pollOnce, 300)

  batchPoller = window.setInterval(pollOnce, 200)
}

const stopBatchPolling = () => {
  if (batchPoller !== null) {
    clearInterval(batchPoller)
    batchPoller = null
  }
}

// Export for use by BatchEditModal
;(window as any).startBatchPolling = startBatchPolling

// The setup wizard's whole-library first run is several batches in a row. The batch
// poller stops when one finishes, so re-attach it whenever the next group starts.
let firstRunWatcher: number | null = null
// v1.9.165: say which libraries the run left alone and why (a backup that
// failed), instead of ending without a word. Stays until clicked.
type FirstRunGroup = { name: string; state: string; error: string | null; not_backed_up?: number }
const reportFirstRun = (data: { state: string; error?: string | null; groups?: FirstRunGroup[] }) => {
  if (data.state === 'error' && data.error) notifyError(`Your existing titles weren't processed: ${data.error}`, 0)
  for (const g of data.groups || []) {
    if (g.error) notifyError(`${g.name || 'A library'}: ${g.error}`, 0)
    else if (g.not_backed_up) {
      const one = g.not_backed_up === 1
      notifyError(`${g.name || 'A library'}: ${g.not_backed_up} ${one ? 'title was' : 'titles were'} left as ${one ? 'it is' : 'they are'}, because the backup couldn't save ${one ? 'its' : 'their'} artwork.`, 0)
    }
  }
}
// v1.9.166: a restart cut the setup's run off. Shown once, until clicked.
const showFirstRunNotice = (data: { notice?: string }) => {
  if (!data.notice) return
  notifyError(data.notice, 0)
  void fetch(`${getApiBase()}/api/first-run/notice-seen`, { method: 'POST' }).catch(() => {})
}
const watchFirstRun = () => {
  if (firstRunWatcher !== null) return
  const tick = async () => {
    try {
      const res = await fetch(`${getApiBase()}/api/first-run/status`)
      if (!res.ok) return
      const data = await res.json()
      const running = (data.groups || []).some((g: { state: string }) => g.state === 'running')
      if (running && batchPoller === null) startBatchPolling()
      if (data.state !== 'waiting' && data.state !== 'running' && firstRunWatcher !== null) {
        clearInterval(firstRunWatcher)
        firstRunWatcher = null
        reportFirstRun(data)
        showFirstRunNotice(data)
      }
    } catch { /* keep trying */ }
  }
  firstRunWatcher = window.setInterval(tick, 2000)
  void tick()
}
;(window as any).watchFirstRun = watchFirstRun
// A first run still going after a page reload: pick the progress popup back up.
onMounted(async () => {
  try {
    const res = await fetch(`${getApiBase()}/api/first-run/status`)
    if (!res.ok) return
    const data = await res.json()
    if (data.state === 'waiting' || data.state === 'running') watchFirstRun()
    else showFirstRunNotice(data)
  } catch { /* nothing running */ }
})

const batchStopping = ref(false)
const stopBatch = async () => {
  if (batchStopping.value) return
  batchStopping.value = true
  const apiBase = getApiBase()
  try {
    await fetch(`${apiBase}/api/batch-cancel`, { method: 'POST' })
    // Doesn't wait for the batch to actually finish winding down -- the
    // existing poller (already running at 200ms) picks up the resulting
    // state=cancelled the same way it picks up state=done, no extra
    // polling logic needed here.
  } catch {
    /* the regular poller will just keep showing "running" if this failed --
       the button stays clickable to try again */
  } finally {
    batchStopping.value = false
  }
}

// --- Backup progress polling (same pattern as batch) ---
const fetchBackupStatus = async () => {
  const apiBase = getApiBase()
  try {
    const res = await fetch(`${apiBase}/api/backup/progress`)
    if (!res.ok) return false
    const data = await res.json()
    operationStatus.applyStatus(data, 'backup')
    return data.state === 'running'
  } catch {
    return false
  }
}

const startBackupPolling = () => {
  stopBackupPolling()
  const apiBase = getApiBase()
  const startedAt = Date.now()
  const GRACE_PERIOD = 3000

  const pollOnce = async () => {
    try {
      const res = await fetch(`${apiBase}/api/backup/progress`)
      if (!res.ok) return
      const data = await res.json()
      const inGracePeriod = Date.now() - startedAt < GRACE_PERIOD

      if (data.state === 'running') {
        operationStatus.applyStatus(data, 'backup')
      } else if (!inGracePeriod) {
        operationStatus.applyStatus(data, 'backup')
        stopBackupPolling()
      }
    } catch {
      /* ignore */
    }
  }

  setTimeout(pollOnce, 300)
  backupPoller = window.setInterval(pollOnce, 500)
}

const stopBackupPolling = () => {
  if (backupPoller !== null) {
    clearInterval(backupPoller)
    backupPoller = null
  }
}

;(window as any).startBackupPolling = startBackupPolling

type SearchResultItem = {
  key: string
  title: string
  year?: number | string
  poster?: string | null
  logo_url?: string | null
  art_url?: string | null
  square_art_url?: string | null
  mediaType?: 'movie' | 'tv-show'
  tmdb_id?: string | number
  tvdb_id?: string | number
  library_id?: string | number | null
  server_id?: string
  other_servers?: { server_id: string; rating_key: string; library_id?: string | number | null }[]
}

// Search results already carry logo_url/art_url/square_art_url (GET /api/movies|tv-shows
// already returns all four asset URLs for every item — see backend/api/movies.py's
// api_movies()), so no extra fetch is needed to open any of the four choice modals below.
const pendingSearchItem = ref<SearchResultItem | null>(null)
// Loosely typed -- each modal declares its own item shape (LogoItem/BackdropItem/
// SquareArtItem) and the object built below is structurally compatible with all
// three, same as the existing `as any` bridging pattern SquareArtView.vue's own
// openModal() already uses for this identical kind of "adapt a list item" step.
const activeSearchLogoItem = ref<any>(null)
const activeSearchBackdropItem = ref<any>(null)
const activeSearchSquareArtItem = ref<any>(null)
const activeSearchThumbArtItem = ref<any>(null)
// Square art and thumb art only for a title on a server that takes them.
const searchItemArt = computed(() => {
  const i = pendingSearchItem.value
  return extraArtFor([i?.server_id || 'plex-1', ...(i?.other_servers || []).map(s => s.server_id)], settings.mediaServers.value)
})

/** Is this title (or a copy of it on another server) in that library? */
const inLibrary = (item: { library_id?: string | number | null; other_servers?: { library_id?: string | number | null }[] }, library: string) =>
  !!library && [item.library_id, ...(item.other_servers || []).map(o => o.library_id)].some(l => l != null && String(l) === library)

/** The library page of a title, the way the menu opens it: a group by its Plex library, else its first one. */
const titleLibraryQuery = (item: SearchResultItem): Record<string, string> => {
  const library = String(item.library_id ?? '')
  if (!library) return {}
  const server = item.server_id || 'plex-1'
  const group = (settings.savedLibraryGroups.value || []).find(g =>
    (g.members || []).some(m => m.serverId === server && String(m.libraryId) === library))
  const m = group?.members?.find(x => x.serverId === 'plex-1') || group?.members?.[0] || { serverId: server, libraryId: library }
  return { library: String(m.libraryId), ...(m.serverId === 'plex-1' ? {} : { server: m.serverId }) }
}

const openPosterEditorFor = (item: SearchResultItem) => {
  const mediaType = item.mediaType || 'movie'
  const routeName = mediaType === 'tv-show' ? 'tv-shows' : 'movies'
  const itemId = mediaType === 'tv-show' ? (item.tvdb_id || item.key) : (item.tmdb_id || item.key)
  ui.setSelectedMovie({ ...item, mediaType })
  // Must carry the same `edit` query param handleSelect() sets — the route.query.edit
  // watcher below treats a missing edit param as "user closed the editor" and clears
  // the selection, which is what caused search-select to bounce back to the library grid.
  // On the title's own library page that page's sort and filters stay; from any
  // other page, closing the editor shows the title's library (v2.2.0-beta.12).
  const here = route.name === routeName && inLibrary(item, String(route.query.library || ''))
  router.push({ name: routeName, query: { ...(here ? route.query : titleLibraryQuery(item)), edit: String(itemId) } })
}

// Search used to jump straight to the poster editor -- now it asks what to edit first
// (Poster/Logo/Backdrop/Square Art), so a search result can open any of the same
// per-item editors Logos/Backdrops/Square Art's own grids already offer.
const handleSearchSelect = (item: SearchResultItem) => {
  pendingSearchItem.value = item
}

const handleSearchChoice = (choice: SearchEditChoice) => {
  const item = pendingSearchItem.value
  pendingSearchItem.value = null
  if (!item) return
  const isTv = item.mediaType === 'tv-show'
  if (choice === 'poster') {
    openPosterEditorFor(item)
  } else if (choice === 'logo') {
    activeSearchLogoItem.value = { ...item, is_tv: isTv }
  } else if (choice === 'backdrop') {
    activeSearchBackdropItem.value = { ...item, is_tv: isTv }
  } else if (choice === 'square-art') {
    // Square art goes to the Plex copy, whichever server's copy the search shows.
    const plex = (item.server_id || 'plex-1') === 'plex-1' ? null : (item.other_servers || []).find(s => s.server_id === 'plex-1')
    activeSearchSquareArtItem.value = {
      ...item, mediaType: item.mediaType || 'movie',
      ...(plex ? { key: plex.rating_key, server_id: 'plex-1', library_id: plex.library_id ?? null } : {}),
    }
  } else if (choice === 'thumb-art') {
    activeSearchThumbArtItem.value = {
      ...item, mediaType: item.mediaType || 'movie', server_id: item.server_id || 'plex-1', other_servers: item.other_servers || [],
    }
  }
}

const handleSubmenuClick = (parentKey: TabKey, submenuKey: string) => {
  // Always close editor if open
  if (ui.selectedMovie.value) {
    ui.setSelectedMovie(null)
  }

  if (parentKey.startsWith('movies-')) {
    const libId = parentKey.replace('movies-', '')
    const target = resolveLibraryTarget(libId)
    if (submenuKey.startsWith('artwork-')) {
      router.push({ name: 'logos', query: target })
    } else if (submenuKey.startsWith('tools-')) {
      router.push({ name: 'overlay-refresh', query: target })
    } else if (submenuKey.startsWith('boxsets-')) {
      router.push({ name: 'boxsets', query: target })
    } else if (submenuKey.startsWith('batch-')) {
      router.push({ name: 'batch-edit', query: target })
    } else if (submenuKey.startsWith('collections-')) {
      router.push({ name: 'collections', query: target })
    } else if (submenuKey.startsWith('logos-')) {
      router.push({ name: 'logos', query: target })
    } else if (submenuKey.startsWith('backdrops-')) {
      router.push({ name: 'backdrops', query: target })
    } else if (submenuKey.startsWith('square-art-')) {
      router.push({ name: 'square-art', query: target })
    } else if (submenuKey.startsWith('thumb-art-')) {
      router.push({ name: 'thumb-art', query: target })
    } else if (submenuKey.startsWith('media-mirror-')) {
      router.push({ name: 'media-mirror', query: target })
    } else if (submenuKey.startsWith('overlay-refresh-')) {
      router.push({ name: 'overlay-refresh', query: target })
    } else if (submenuKey.startsWith('assets-')) {
      router.push({ name: 'local-assets', query: target })
    } else if (submenuKey.startsWith('backup-')) {
      router.push({ name: 'backup', query: { ...target, type: 'movie' } })
    }
  } else if (parentKey.startsWith('tv-shows-')) {
    const libId = parentKey.replace('tv-shows-', '')
    const target = resolveLibraryTarget(libId)
    if (submenuKey.startsWith('tv-artwork-')) {
      router.push({ name: 'tv-logos', query: target })
    } else if (submenuKey.startsWith('tv-tools-')) {
      router.push({ name: 'tv-overlay-refresh', query: target })
    } else if (submenuKey.startsWith('tv-boxsets-')) {
      router.push({ name: 'tv-boxsets', query: target })
    } else if (submenuKey.startsWith('tv-batch-')) {
      router.push({ name: 'tv-batch-edit', query: target })
    } else if (submenuKey.startsWith('tv-collections-')) {
      router.push({ name: 'tv-collections', query: target })
    } else if (submenuKey.startsWith('tv-logos-')) {
      router.push({ name: 'tv-logos', query: target })
    } else if (submenuKey.startsWith('tv-backdrops-')) {
      router.push({ name: 'tv-backdrops', query: target })
    } else if (submenuKey.startsWith('tv-square-art-')) {
      router.push({ name: 'tv-square-art', query: target })
    } else if (submenuKey.startsWith('tv-thumb-art-')) {
      router.push({ name: 'tv-thumb-art', query: target })
    } else if (submenuKey.startsWith('tv-media-mirror-')) {
      router.push({ name: 'tv-media-mirror', query: target })
    } else if (submenuKey.startsWith('tv-overlay-refresh-')) {
      router.push({ name: 'tv-overlay-refresh', query: target })
    } else if (submenuKey.startsWith('tv-assets-')) {
      router.push({ name: 'tv-local-assets', query: target })
    } else if (submenuKey.startsWith('tv-backup-')) {
      router.push({ name: 'backup', query: { ...target, type: 'tv-show' } })
    }
  }
}
</script>

<template>
  <div class="shell">
    <NotificationContainer />
    <ConfirmDialog />
    <ActivityTray />
    <div v-if="settingsLoadFailed && !settings.loaded.value" class="settings-load-error" role="alert">
      Simposter couldn't load its settings (the server may be busy or restarting).
      <button type="button" @click="retrySettingsLoad">Try again</button>
    </div>
    <OnboardingModal v-if="showOnboarding" @done="onOnboardingDone" />
    <QuickStartGuide v-if="showQuickGuide" :serverless="!anyServerConfigured" @done="handleQuickGuideDone" />
    <PosterSetupGuide v-if="showPosterGuide" @close="closePosterGuide" />
    <V2TourModal v-if="showV2Tour" @close="onV2TourClose" />
    <UpdateAnnouncementModal v-if="showUpdateAnnouncement" @view-full-changelog="showChangelog = true" />

    <!-- Mobile sidebar overlay -->
    <div v-if="sidebarOpen" class="sidebar-overlay" @click="closeSidebar"></div>

    <ChangelogModal v-if="changelogMounted" :visible="showChangelog" @close="showChangelog = false" />

    <SearchEditChoiceModal
      v-if="pendingSearchItem"
      :item="pendingSearchItem"
      :square-art="searchItemArt.squareArt"
      :thumb-art="searchItemArt.thumbArt"
      @close="pendingSearchItem = null"
      @choose="handleSearchChoice"
    />
    <LogoEditorModal
      v-if="activeSearchLogoItem"
      :item="activeSearchLogoItem"
      @close="activeSearchLogoItem = null"
    />
    <BackdropEditorModal
      v-if="activeSearchBackdropItem"
      :item="activeSearchBackdropItem"
      @close="activeSearchBackdropItem = null"
    />
    <ThumbArtModal
      v-if="activeSearchThumbArtItem"
      :item="activeSearchThumbArtItem"
      @close="activeSearchThumbArtItem = null"
    />
    <SquareArtModal
      v-if="activeSearchSquareArtItem"
      :item="activeSearchSquareArtItem"
      @close="activeSearchSquareArtItem = null"
    />

    <TopNav
      :search="searchQuery"
      :show-back="showBackButton"
      :movies="groupedContentForSearch.length > 0 ? groupedContentForSearch : movies"
      @update:search="searchQuery = $event"
      @back="handleBack"
      @select-movie="handleSearchSelect"
      @show-changelog="showChangelog = true"
    >
      <template #menu-toggle>
        <button class="hamburger-btn" @click="toggleSidebar" aria-label="Toggle menu">
          <svg v-if="!sidebarOpen" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <line x1="3" y1="6" x2="21" y2="6" />
            <line x1="3" y1="12" x2="21" y2="12" />
            <line x1="3" y1="18" x2="21" y2="18" />
          </svg>
          <svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </template>
    </TopNav>
    <!-- Library scans show in the Activity tray (bottom right), from /api/activity. -->
    <!-- New unified operation status overlay -->
    <!-- Batch Edit and library scans show in the Activity tray (bottom right, with Stop
         for a batch, v1.9.101); this box is left for backup / restore. -->
    <div v-if="operationStatus.visible.value && operationStatus.type.value !== 'batch' && operationStatus.type.value !== 'scan'" class="global-operation-overlay glass">
      <div v-if="operationStatus.state.value === 'running'" class="spinner"></div>
      <div v-else-if="operationStatus.state.value === 'done'" class="checkmark">✓</div>
      <div v-else-if="operationStatus.state.value === 'error'" class="error-icon">✕</div>
      <div v-else-if="operationStatus.state.value === 'cancelled'" class="error-icon">■</div>

      <div class="operation-body">
        <p class="title">
          {{ operationStatus.state.value === 'running' ? 'Backup / Restore in progress...' :
             operationStatus.state.value === 'error' ? 'Backup / Restore failed!' : 'Backup / Restore complete!' }}
        </p>

        <p v-if="operationStatus.state.value === 'running'" class="batch-status">
          <span class="batch-count">{{ operationStatus.progress.value.processed + 1 }}/{{ operationStatus.progress.value.total }}</span>
          <span v-if="operationStatus.currentStep.value" class="batch-step">{{ operationStatus.currentStep.value }}</span>
          <span v-if="operationStatus.currentMovie.value" class="batch-movie">{{ operationStatus.currentMovie.value }}</span>
        </p>
        <p v-if="operationStatus.currentMovie.value" class="current">{{ operationStatus.currentMovie.value }}</p>
        <p v-if="operationStatus.currentStep.value" class="step">{{ operationStatus.currentStep.value }}</p>

        <div v-if="operationStatus.progress.value.total" class="progress-row">
          <div class="progress-bar">
            <div
              class="progress-fill"
              :style="{ width: Math.min(100, Math.round((operationStatus.progress.value.processed / operationStatus.progress.value.total) * 100)) + '%' }"
            ></div>
          </div>
          <span class="progress-text">{{ operationStatus.progress.value.processed }} / {{ operationStatus.progress.value.total }}</span>
        </div>

        <p v-if="operationStatus.error.value" class="error-text">{{ operationStatus.error.value }}</p>
      </div>
    </div>

    <!-- Normal workspace (movies/settings/logs) -->
    <div v-if="!ui.selectedMovie.value" class="workspace" :style="{ '--sidebar-w': sidebarCollapsed ? '52px' : '260px' }">
      <Sidebar :tabs="tabs" :active="activeTab" :active-submenu="activeSubmenu" :mobile-open="sidebarOpen" :collapsed="sidebarCollapsed" @select="(tab) => { handleTabSelect(tab); closeSidebar() }" @submenu-click="(parentKey, submenuKey) => { handleSubmenuClick(parentKey, submenuKey); closeSidebar() }" @toggle-collapse="toggleSidebarCollapsed" />
      <section class="main-pane glass">
        <SectionTabs v-if="sectionTabs" :title="sectionTabs.title" :tabs="sectionTabs.tabs" />
        <router-view :key="activeTab" :search="searchQuery" @select="handleSelect" />
      </section>
    </div>

    <!-- Inline editor when a movie is selected -->
    <div v-else class="workspace" :style="{ '--sidebar-w': sidebarCollapsed ? '52px' : '260px' }">
      <Sidebar :tabs="tabs" :active="activeTab" :active-submenu="activeSubmenu" :mobile-open="sidebarOpen" :collapsed="sidebarCollapsed" @select="(tab) => { handleTabSelect(tab); closeSidebar() }" @submenu-click="(parentKey, submenuKey) => { handleSubmenuClick(parentKey, submenuKey); closeSidebar() }" @toggle-collapse="toggleSidebarCollapsed" />
      <section class="main-pane glass">
        <TvShowEditorPane
          v-if="ui.selectedMovie.value.mediaType === 'tv-show'"
          :movie="ui.selectedMovie.value"
          @close="ui.setSelectedMovie(null)"
        />
        <KometaCreatorPane
          v-else-if="ui.selectedMovie.value.mediaType === 'collection' && ui.selectedMovie.value.creatorMode === 'kometa'"
          :movie="ui.selectedMovie.value"
          @close="ui.setSelectedMovie(null)"
        />
        <EditorPane
          v-else
          :movie="ui.selectedMovie.value"
          @close="ui.setSelectedMovie(null)"
        />
      </section>
    </div>
  </div>
</template>


<style scoped>
.settings-load-error {
  position: fixed;
  top: 12px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 2000;
  display: flex;
  align-items: center;
  gap: 12px;
  max-width: calc(100vw - 32px);
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid rgba(255, 107, 107, 0.5);
  background: #2a1416;
  color: #ffd6d6;
  font-size: var(--fs-body);
}
.settings-load-error button {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.25);
  background: rgba(255, 255, 255, 0.08);
  color: inherit;
  cursor: pointer;
}
.shell {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: calc(100vh - 24px);
}

.workspace {
  display: grid;
  /* minmax(0, 1fr): .main-pane is overflow:clip, which keeps a plain 1fr
     column from shrinking below its widest content */
  grid-template-columns: var(--sidebar-w, 260px) minmax(0, 1fr);
  gap: 14px;
  flex: 1;
  align-items: stretch;
  transition: grid-template-columns 0.2s ease;
}

.main-pane {
  padding: 16px;
  background: rgba(14, 16, 24, 0.75);
  height: 100%;
  /* clip, not auto: the window does the scrolling (nothing caps this pane's
     height), and an overflow:auto pane that never scrolls stops sticky
     elements inside it (Template Manager / Batch Edit previews) sticking */
  overflow: clip;
  min-width: 0;
}

.global-scan-overlay {
  position: fixed;
  top: 16px;
  right: 16px;
  z-index: 3000;
  display: flex;
  gap: 10px;
  padding: 12px 14px;
  background: rgba(0, 0, 0, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  color: #eef2ff;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  max-width: 360px;
}

.global-scan-overlay .spinner {
  width: 18px;
  height: 18px;
  border: 2px solid rgba(255, 255, 255, 0.2);
  border-top-color: var(--accent, #3dd6b7);
  border-radius: 50%;
  animation: spin 0.9s linear infinite;
  flex-shrink: 0;
}

.global-scan-overlay .checkmark {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--accent, #3dd6b7);
  color: #0b0d14;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: var(--fs-meta);
  flex-shrink: 0;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.global-scan-overlay .scan-body {
  flex: 1;
}

.global-scan-overlay .title {
  margin: 0 0 4px 0;
  font-weight: 600;
}

.global-scan-overlay .current {
  margin: 0 0 6px 0;
  font-size: var(--fs-small);
  color: #dbe4ff;
}

.global-scan-overlay .progress-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 6px 0 8px;
}

.global-scan-overlay .progress-bar {
  flex: 1;
  height: 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.global-scan-overlay .progress-fill {
  height: 100%;
  background: #3dd6b7;
  border-radius: 4px;
  transition: width 0.2s ease;
}

.global-scan-overlay .progress-text {
  font-size: var(--fs-meta);
  color: #dbe4ff;
  min-width: 80px;
  text-align: right;
}

.global-scan-overlay .scan-list {
  margin: 0;
  padding-left: 18px;
  max-height: 140px;
  overflow-y: auto;
  font-size: var(--fs-small);
}

/* New unified operation overlay styles */
.global-operation-overlay {
  position: fixed;
  top: 16px;
  right: 16px;
  z-index: 3000;
  display: flex;
  gap: 10px;
  padding: 12px 14px;
  background: rgba(0, 0, 0, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  color: #eef2ff;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  max-width: 400px;
}

.global-operation-overlay .spinner {
  width: 18px;
  height: 18px;
  border: 2px solid rgba(255, 255, 255, 0.2);
  border-top-color: var(--accent, #3dd6b7);
  border-radius: 50%;
  animation: spin 0.9s linear infinite;
  flex-shrink: 0;
}

.global-operation-overlay .checkmark {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--accent, #3dd6b7);
  color: #0b0d14;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: var(--fs-meta);
  flex-shrink: 0;
}

.global-operation-overlay .error-icon {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #ff6b6b;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: var(--fs-meta);
  flex-shrink: 0;
}

.global-operation-overlay .operation-body {
  flex: 1;
  min-width: 0;
}

.global-operation-overlay .title {
  margin: 0 0 4px 0;
  font-size: var(--fs-body);
  font-weight: 600;
  color: #fff;
}

.global-operation-overlay .current {
  margin: 0 0 2px 0;
  font-size: var(--fs-small);
  color: #dbe4ff;
  font-weight: 500;
}

.global-operation-overlay .step {
  margin: 0 0 6px 0;
  font-size: var(--fs-meta);
  color: var(--accent, #3dd6b7);
  font-style: italic;
}

.global-operation-overlay .batch-status {
  margin: 0 0 6px 0;
  font-size: var(--fs-small);
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.global-operation-overlay .batch-count {
  font-weight: 600;
  color: var(--accent, #3dd6b7);
}

.global-operation-overlay .batch-step {
  font-style: italic;
  color: #a8b3cf;
}

.global-operation-overlay .batch-movie {
  font-weight: 500;
  color: #dbe4ff;
}

.global-operation-overlay .progress-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 6px 0 8px;
}

.global-operation-overlay .progress-bar {
  flex: 1;
  height: 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.global-operation-overlay .progress-fill {
  height: 100%;
  background: #3dd6b7;
  border-radius: 4px;
  transition: width 0.2s ease;
}

.global-operation-overlay .progress-text {
  font-size: var(--fs-meta);
  color: #dbe4ff;
  min-width: 80px;
  text-align: right;
}

.global-operation-overlay .error-text {
  margin: 6px 0 0 0;
  font-size: var(--fs-meta);
  color: #ff6b6b;
  font-weight: 500;
}

.stop-batch-btn {
  margin-top: 4px;
  padding: 4px 12px;
  font-size: var(--fs-meta);
  font-weight: 600;
  color: #ff6b6b;
  background: rgba(255, 107, 107, 0.1);
  border: 1px solid rgba(255, 107, 107, 0.3);
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}

.stop-batch-btn:hover:not(:disabled) {
  background: rgba(255, 107, 107, 0.2);
  border-color: rgba(255, 107, 107, 0.5);
}

.stop-batch-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

/* Mobile hamburger button */
.hamburger-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  flex-shrink: 0;
}

.hamburger-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(61, 214, 183, 0.4);
}

/* Mobile sidebar overlay */
.sidebar-overlay {
  display: none;
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.6);
  z-index: 99;
  backdrop-filter: blur(2px);
}

/* Tablet breakpoint - sidebar collapses to hamburger */
@media (max-width: 900px) {
  .workspace {
    /* minmax(0, 1fr): with .main-pane at overflow:clip (below) a plain 1fr
       column would grow to the page's widest child instead of the screen */
    grid-template-columns: minmax(0, 1fr);
  }

  .hamburger-btn {
    display: flex;
  }

  .sidebar-overlay {
    display: block;
  }

  .main-pane {
    padding: 12px;
    /* clip, not auto: on phones the window scrolls, and an overflow:auto
       pane would stop sticky elements (the editor's pinned preview) sticking */
    height: auto;
    overflow: clip;
    min-width: 0;
  }

  .global-scan-overlay,
  .global-operation-overlay {
    left: 16px;
    right: 16px;
    max-width: none;
    width: auto;
  }
}

/* Mobile breakpoint - smaller adjustments */
@media (max-width: 600px) {
  .shell {
    gap: 8px;
    min-height: calc(100vh - 16px);
  }

  .workspace {
    gap: 8px;
  }

  .main-pane {
    padding: 10px;
    border-radius: 10px;
  }

  .global-scan-overlay,
  .global-operation-overlay {
    top: auto;
    bottom: 16px;
    left: 12px;
    right: 12px;
    padding: 8px 10px;
    font-size: var(--fs-meta);
    gap: 8px;
    border-radius: 8px;
  }

  .global-scan-overlay .spinner,
  .global-scan-overlay .checkmark,
  .global-operation-overlay .spinner,
  .global-operation-overlay .checkmark,
  .global-operation-overlay .error-icon {
    width: 16px;
    height: 16px;
    font-size: var(--fs-caption);
  }

  .global-scan-overlay .title,
  .global-operation-overlay .title {
    font-size: var(--fs-meta);
    margin-bottom: 2px;
  }

  .global-scan-overlay .current,
  .global-operation-overlay .current,
  .global-operation-overlay .step {
    font-size: var(--fs-caption);
    margin-bottom: 4px;
  }

  .global-scan-overlay .progress-row,
  .global-operation-overlay .progress-row {
    margin: 4px 0;
  }

  .global-scan-overlay .progress-bar,
  .global-operation-overlay .progress-bar {
    height: 4px;
  }

  .global-scan-overlay .progress-text,
  .global-operation-overlay .progress-text {
    min-width: 50px;
    font-size: var(--fs-caption);
  }

  .global-operation-overlay .batch-status {
    font-size: var(--fs-caption);
    gap: 4px;
  }

  .global-scan-overlay .scan-list {
    display: none;
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .settings-load-error { background: var(--surface-soft); color: var(--text-primary); }
:root[data-theme='light'] .global-scan-overlay .current { color: var(--text-primary); }
:root[data-theme='light'] .global-scan-overlay .progress-text { color: var(--text-primary); }
:root[data-theme='light'] .global-operation-overlay .title { color: var(--text-primary); }
:root[data-theme='light'] .global-operation-overlay .current { color: var(--text-primary); }
:root[data-theme='light'] .global-operation-overlay .step { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .global-operation-overlay .batch-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .global-operation-overlay .batch-step { color: var(--text-secondary); }
:root[data-theme='light'] .global-operation-overlay .batch-movie { color: var(--text-primary); }
:root[data-theme='light'] .global-operation-overlay .progress-text { color: var(--text-primary); }
:root[data-theme='light'] .global-operation-overlay .error-text { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .stop-batch-btn { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .hamburger-btn { color: var(--text-primary); }
</style>
