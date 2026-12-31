<script setup lang="ts">
import { libraryDesign } from '@/services/libraryDesign'
import { confirmDialog } from '@/composables/useConfirm'
import { noTmdbKeyNote } from '@/composables/useHealth'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { useOperationStatus } from '@/stores/operationStatus'
import { afterBatchRun, batchOutcome, newRequestId, plexIsSendTarget, repeatState } from '@/services/batchEdit'
import { thumbSlot } from '@/services/thumbTargets'
import { loadBackdropPresets } from '@/services/thumbPresets'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useBatchThumbPreview } from '@/composables/useBatchThumbPreview'
import { useNotification } from '@/composables/useNotification'
import { useTvShows } from '../composables/useTvShows'
import { useSettingsStore } from '@/stores/settings'
import { useLibrarySessionCache } from '@/composables/useLibrarySessionCache'
import { useBatchList, type Template, type Preset, type PosterStatus, type PosterStatusEntry } from '@/composables/useBatchList'
import MediuxBatchApply from '../components/batch/MediuxBatchApply.vue'
import TitleCardBatch from '../components/batch/TitleCardBatch.vue'
import BatchRunSummary from '@/components/batch/BatchRunSummary.vue'
import BatchActionBar from '@/components/batch/BatchActionBar.vue'
import { useLibraryGroupPreference } from '@/composables/useLibraryGroupPreference'
import PosterModeMenu from '@/components/PosterModeMenu.vue'
import { MODE_FILTER_OPTIONS, groupIdFor, type PosterMode } from '@/services/posterModes'
import { posterThumbUrl } from '@/services/posterThumb'
import { labelsToRemoveFor } from '@/services/labelsToRemove'
import PageHeader from '@/components/ui/PageHeader.vue'

// Batch Edit does one of three things: render posters with a preset, import
// MediUX sets (v1.9.20: its own mode, not a link under the Process button),
// or do title cards (pr-116 edits: TV only).
const BATCH_MODE_KEY = 'simposter.batchMode'
type BatchMode = 'create' | 'mediux' | 'cards'
const savedMode = localStorage.getItem(BATCH_MODE_KEY)
const batchMode = ref<BatchMode>(savedMode === 'mediux' || savedMode === 'cards' ? savedMode : 'create')
function setBatchMode(m: BatchMode) {
  batchMode.value = m
  try { localStorage.setItem(BATCH_MODE_KEY, m) } catch { /* private mode */ }
}


type TvShow = {
  key: string
  title: string
  year?: number | string
  addedAt?: number
  poster?: string | null
  tmdb_id?: number | string | null
  tvdb_id?: number | string | null
  poster_mode?: string | null
  poster_mode_reason?: string | null
  poster_following?: { creator: string; overlays: boolean } | null
  seasons?: Season[]
}

type Season = {
  key: string
  title: string
  index: number
  poster?: string | null
}


const { success, info, error: showError } = useNotification()
const { tvShows: tvShowsCache, tvShowsLoaded: tvShowsLoadedFlag } = useTvShows()
const settings = useSettingsStore()
const runSummary = ref<InstanceType<typeof BatchRunSummary> | null>(null)

const tvShows = ref<TvShow[]>(tvShowsCache.value)
const includeSeries = ref(true)
const includeSeasons = ref(false)
const loading = ref(false)
const error = ref<string | null>(null)
const selectedShows = ref<Set<string>>(new Set())
const searchQuery = ref('')
const filterLabel = ref<string>('')
const filterMode = ref<string>('')
// Default Sort Order (Settings), as on the movie page.
const [defaultField, defaultOrder] = (settings.defaultSort?.value || 'title-asc').split('-')
const sortBy = ref<'title' | 'year' | 'addedAt'>((defaultField === 'added' ? 'addedAt' : defaultField) as 'title' | 'year' | 'addedAt')
const sortOrder = ref<'asc' | 'desc'>(defaultOrder as 'asc' | 'desc')
const sortKey = computed({
  get: () => `${sortBy.value}-${sortOrder.value}`,
  set: (val: string) => {
    const [field, order] = val.split('-') as [string, string]
    sortBy.value = (field === 'addedAt' ? 'addedAt' : field) as 'title' | 'year' | 'addedAt'
    sortOrder.value = order as 'asc' | 'desc'
  }
})
// Phones: the sort/filter dropdowns collapse behind one button.
const mobileFiltersOpen = ref(false)
const activeBatchFilterCount = computed(() =>
  [filterLabel.value !== '', filterMode.value !== '', sentFilter.value !== 'all', savedFilter.value !== 'all'].filter(Boolean).length
)
const posterLimit = ref<number>(50)
const currentPage = ref<number>(1)
const currentSeasonIndex = ref<number>(0)

// Get current library from route query params
const route = useRoute()
const currentLibrary = computed(() => (route.query.library as string) || '')
// Phase 8a -- see App.vue's resolveLibraryTarget() for where this comes from.
const currentServer = computed(() => (route.query.server as string) || '')

// Label cache (library-specific)
const {
  cache: labelCache,
  load: loadLabelCache,
  save: saveLabelCache,
} = useLibrarySessionCache<string[]>('simposter-labels-cache', currentLibrary, tvShows)
const labelInFlight = new Set<string>()
const allAvailableLabels = ref<string[]>([]) // All labels available in current library

// Reload label cache when library changes
watch(currentLibrary, async (newLib, oldLib) => {
  if (newLib === oldLib) return // Avoid unnecessary reloads
  
  // Clear all library-specific state completely
  labelCache.value = {}
  tvShows.value = []
  selectedShows.value.clear()
  currentPage.value = 1
  posterCache.value = {}
  posterStatus.value = {}
  tvShowsLoadedFlag.value = false
  labelsToRemove.value = new Set()
  selectedTargets.value = new Set()

  // Clear any stale data from previous library to prevent contamination
  if (oldLib && typeof sessionStorage !== 'undefined') {
    const oldLabelKey = `simposter-labels-cache-${oldLib}`
    const oldPosterKey = `simposter-poster-cache-${oldLib}`
    // Don't remove from sessionStorage, but clear from memory
  }

  // Load caches for new library only if we have a valid library ID
  if (newLib) {
    await libraryGroupPref.load(newLib)
    applySendDefaultsFromPreference()
    await fetchMovies()
    // Use efficient bulk cache loading first
    await fetchAllAvailableLabels() // Fetch all labels for library first
    await fetchLabelsFromCache()
    loadLabelCache()
    loadPosterCache()
    await fetchPosterStatus()
    syncLabelsFromSettings()
  }
})

// Template/preset selection
const templates = ref<Template[]>([])
const presets = ref<Preset[]>([])
const presetsDataFull = ref<Record<string, any>>({}) // Store full presets data including options
const selectedTemplate = ref('')
const selectedPreset = ref('')
const sendToPlex = ref(true)
const saveLocally = ref(false)
const sendLogos = ref(false)
// v1.9.71: also send a backdrop / Thumb Art for each title (backend/batch_art.py).
const sendBackdrops = ref(false)
const sendThumbArt = ref(false)
const thumbPresetId = ref('')  // v1.9.77: '' = the poster preset fitted to 16:9
// v1.9.161: a backdrop preset the backdrop is drawn through; '' = as it is.
const backdropPresetId = ref('')
const backdropPresetList = ref<{ id: string; name?: string }[]>([])
loadBackdropPresets().then(list => { backdropPresetList.value = list })
// Multi-server send targets (Quirk #95's follow-up, Batch Edit punch-list item 1) --
// covers both series and season posters (Quirk #100 added real season-level
// Jellyfin/Emby resolution; sync_render_to_linked_servers() resolves each
// season on every linked server via find_season_by_index()). See
// BatchEditView.vue's identical block for the full design note.
const libraryGroupPref = useLibraryGroupPreference('tv')
const selectedTargets = ref<Set<string>>(new Set())
// Poster modes: the group the browsed library belongs to, the selected titles'
// ids for the "Set mode" menu, and how many selected titles aren't Full.
const modeGroupId = computed(() => groupIdFor(libraryGroupPref.group.value, currentServer.value || 'plex-1', currentLibrary.value, 'tv'))
const includeLeaveAlone = ref(false)
const selectedModeItems = computed(() => {
  const keys = selectedShows.value
  return tvShows.value.filter(m => keys.has(m.key))
})
const selectedOverlayOnlyCount = computed(() => selectedModeItems.value.filter(m => m.poster_mode === 'overlay_only').length)
const selectedLeaveAloneCount = computed(() => selectedModeItems.value.filter(m => ['leave_alone', 'mediux', 'mediux_overlay'].includes(m.poster_mode || '')).length)
// Of those, the titles that follow a MediUX set (pr-116 edits): they read as
// following the set, not as Keep server poster.
const selectedFollowingCount = computed(() => selectedModeItems.value.filter(m => !!m.poster_following && ['leave_alone', 'overlay_only'].includes(m.poster_mode || '')).length)
async function onModeChanged(_mode: PosterMode | null, updated: number) {
  if (updated > 0) await fetchMovies(true)
}
// Excludes both 'plex-1' and '' -- the latter is the "All" filter pseudo-option
// useLibraryGroupPreference adds to `options` when a group has merging turned
// off (Quirk #121); it's a display-filter choice, never a real, sendable
// server, so it must never leak into this send-target checkbox list.
const otherServerOptions = computed(() => libraryGroupPref.options.value.filter(o => o.id !== 'plex-1' && o.id !== ''))
// v2.1.12: no Plex box (and nothing sent to Plex) when this library has no Plex server.
const plexAvailable = computed(() => plexIsSendTarget(
  libraryGroupPref.group.value ? libraryGroupPref.group.value.members.map(m => m.serverId) : null,
  currentServer.value, settings.plexActive.value))
watch(plexAvailable, (ok) => { if (!ok) sendToPlex.value = false })
// v2.2.0-beta.12: Thumb art shows only when a linked server takes it.
const thumbAvailable = computed(() => otherServerOptions.value.some(o => thumbSlot(o.id, settings.mediaServers.value) !== null))
const hasAnySendTarget = computed(() => sendToPlex.value || selectedTargets.value.size > 0)
// Which server's poster/identity the grid displays (Quirk #85's exact pattern,
// reused from MoviesView.vue/BatchEditView.vue) -- re-fetches so merged items
// resolve under the newly-preferred server's rating_key/poster.
async function onPreferredServerChange(serverId: string) {
  if (!currentLibrary.value) return
  const ok = await libraryGroupPref.setPreferred(currentLibrary.value, serverId)
  // forceRefresh=true -- see the identical note in BatchEditView.vue's version.
  if (ok) await fetchMovies(true)
}
// The "Send to:" defaults were always sendToPlex=true / selectedTargets={} regardless
// of which server the currently selected/visible items actually live on -- fine for
// every pre-Jellyfin install, but a real, silent no-op for any batch whose items
// aren't Plex-sourced. A first pass at this (Quirk #107) tried deriving the default
// from the "Show posters from" preference (libraryGroupPref.preferredServerId) --
// wrong, because that preference only controls which row WINS the display when an
// item exists on BOTH servers; it says nothing about which server(s) the items
// actually being batch-processed live on. A Jellyfin-only show (no Plex counterpart
// at all -- the exact, reported, real-world case) still displays regardless of the
// preference's value, so deriving from it still left the "Plex" checkbox on and
// nothing else checked -- the identical silent no-op this was meant to fix.
//
// The correct default: check EVERY destination that could possibly apply -- Plex
// plus every linked server -- and let the render pipeline's own already-established
// per-item safety nets sort out what's actually deliverable: Quirk #106 makes a
// checked-but-inapplicable "Send to: Plex" a harmless per-item skip (not an error),
// and sync_render_to_linked_servers() (Quirk #95/#96) already only syncs to a
// server a given item's tmdb_id actually resolves on, silently skipping the rest.
// Checking everything by default costs nothing extra for an item that only lives on
// one server, and is the only way to guarantee a mixed-source batch (some items
// Plex, some Jellyfin, some both) actually delivers everywhere it can without the
// user having to know in advance which item lives where.
function applySendDefaultsFromPreference() {
  sendToPlex.value = plexAvailable.value
  selectedTargets.value = new Set(otherServerOptions.value.map(o => o.id))
}
const toggleTarget = (serverId: string) => {
  const next = new Set(selectedTargets.value)
  if (next.has(serverId)) next.delete(serverId)
  else next.add(serverId)
  selectedTargets.value = next
}
const sentFilter = ref<'all' | 'sent' | 'unsent'>('all')
const savedFilter = ref<'all' | 'saved' | 'unsaved'>('all')
const labelsToRemove = ref<Set<string>>(new Set())
const processing = ref(false)
const currentIndex = ref(0)
// The run's own count, from the poller that also feeds the bar at the top.
const operationStatus = useOperationStatus()
watch([operationStatus.progress, operationStatus.state], ([p, state]) => {
  if (processing.value && state === 'running' && operationStatus.type.value === 'batch') currentIndex.value = p.processed
})
const posterStatus = ref<Record<string, PosterStatus>>({})
const statusLoading = ref(false)

const syncLabelsFromSettings = () => {
  const libId = currentLibrary.value || 'default'
  labelsToRemove.value = new Set(libId === 'default' ? [] : labelsToRemoveFor(libId, 'tv'))
}

const apiBase = getApiBase()

// Poster cache - library-specific
const {
  cache: posterCache,
  load: loadPosterCache,
  save: savePosterCache,
} = useLibrarySessionCache<string | null>('simposter-poster-cache', currentLibrary, tvShows)
const posterInFlight = new Set<string>()

// Filtering, sorting, paging and the status column text: composables/useBatchList.ts
const {
  allLabels,
  filteredMovies,
  totalPages,
  limitedMovies,
  nextPage,
  prevPage,
  progressPercent,
  moviesWithPosters,
  filteredPresets,
  getTemplatePresetText,
  getSentText,
  getSavedText,
  getSentTooltip,
  getSavedTooltip,
} = useBatchList({
  items: tvShows, selected: selectedShows, currentIndex, searchQuery, filterMode, filterLabel, sentFilter, savedFilter,
  sortBy, sortOrder, posterLimit, currentPage, labelCache, allAvailableLabels, posterCache, posterStatus,
  presets, selectedTemplate,
})

const fetchMovies = async (forceRefresh = false) => {
  loading.value = true
  error.value = null
  try {
    if (!tvShowsLoadedFlag.value || forceRefresh) {
      const tvParams = new URLSearchParams()
      if (currentLibrary.value) tvParams.set('library_id', currentLibrary.value)
      if (currentServer.value) tvParams.set('server_id', currentServer.value)
      const res = await fetch(`${apiBase}/api/tv-shows${tvParams.toString() ? '?' + tvParams.toString() : ''}`)
      if (!res.ok) throw new Error(`API error ${res.status}`)
      const data = (await res.json()) as TvShow[]
      tvShowsCache.value = data
      tvShowsLoadedFlag.value = true
    }
    tvShows.value = tvShowsCache.value
  } catch (err: unknown) {
    error.value = err instanceof Error ? err.message : 'Failed to load TV shows'
  } finally {
    loading.value = false
  }
}

const fetchPosters = async () => {
  const missing = limitedMovies.value.filter(
    m => (!posterCache.value[m.key]) && !posterInFlight.has(m.key)
  )
  if (!missing.length) return

  missing.forEach(m => posterInFlight.add(m.key))
  const results = await Promise.all(
    missing.map(async m => {
      try {
        // meta=1 -- see the identical, fuller comment in BatchEditView.vue's
        // own fetchPosters() (Quirk #114): the bare unversioned form used
        // here previously returned the exact same immutable-cached URL
        // regardless of content, so the browser kept serving the pre-batch
        // poster until a hard refresh cleared its own HTTP cache.
        const metaUrl = `${apiBase}/api/tv-show/${m.key}/poster?meta=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
        const res = await fetch(metaUrl)
        if (res.ok) {
          const data = await res.json()
          const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
          return { key: m.key, url }
        }
        return { key: m.key, url: null }
      } catch {
        return { key: m.key, url: null }
      }
    })
  )
  results.forEach(r => {
    posterCache.value[r.key] = r.url
    posterInFlight.delete(r.key)
  })
  savePosterCache()
}

const fetchAllAvailableLabels = async () => {
  try {
    if (!currentLibrary.value) {
      allAvailableLabels.value = []
      return
    }
    
    const res = await fetch(`${apiBase}/api/tv-shows/labels/all?library_id=${encodeURIComponent(currentLibrary.value)}`)
    if (res.ok) {
      const data = await res.json()
      allAvailableLabels.value = data.labels || []
    }
  } catch (e) {
    console.warn('[TvBatchEdit] Failed to fetch all labels:', e)
  }
}

const fetchLabelsFromCache = async () => {
  try {
    // First, try to get labels from backend cache for the current library
    const cacheUrl = `${apiBase}/api/cache/movies${currentLibrary.value ? `?library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
    const cacheRes = await fetch(cacheUrl)
    if (cacheRes.ok) {
      const cacheData = await cacheRes.json()
      const cachedMovies = cacheData.movies || []
      
      let labelsFound = 0
      cachedMovies.forEach((movie: any) => {
        if (movie.labels && movie.labels.length > 0) {
          labelCache.value[movie.rating_key] = movie.labels
          labelsFound++
        }
      })
      
      saveLabelCache()
    }
  } catch (e) {
    console.warn('[TvBatchEdit] Failed to load labels from cache:', e)
  }
}

const fetchLabels = async (list: TvShow[]) => {
  const missing = list.filter(m => !(m.key in labelCache.value) && !labelInFlight.has(m.key))
  if (!missing.length) return

  // Mark all missing movies as in flight
  missing.forEach(m => labelInFlight.add(m.key))

  try {
    // Use bulk endpoint for efficiency if we have many movies
    if (missing.length > 5) {
      const bulkRes = await fetch(`${apiBase}/api/movies/labels/bulk`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(missing.map(m => m.key))
      })
      
      if (bulkRes.ok) {
        const bulkData = await bulkRes.json()
        Object.entries(bulkData.labels || {}).forEach(([movieKey, labels]) => {
          labelCache.value[movieKey] = labels as string[]
          labelInFlight.delete(movieKey)
        })
        saveLabelCache()
        return
      }
    }

    // Fall back to individual requests for smaller sets or if bulk fails
    const results = await Promise.all(
      missing.map(async m => {
        try {
          const labelsRes = await fetch(`${apiBase}/api/movie/${m.key}/labels${currentLibrary.value ? `?library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`)
          const labelsData = await labelsRes.json()
          return { key: m.key, labels: labelsData.labels || [] }
        } catch {
          return { key: m.key, labels: [] }
        }
      })
    )
    results.forEach(r => {
      labelCache.value[r.key] = r.labels
      labelInFlight.delete(r.key)
    })
    saveLabelCache()
  } catch (error) {
    // Clean up in flight status on any error
    missing.forEach(m => labelInFlight.delete(m.key))
    console.error('Failed to fetch labels:', error)
  }
}

const fetchPosterStatus = async () => {
  if (!currentLibrary.value) return
  statusLoading.value = true
  try {
    const ratingKeys = tvShowsCache.value.map(m => m.key)
    if (ratingKeys.length === 0) {
      posterStatus.value = {}
      return
    }

    const res = await fetch(`${apiBase}/api/poster-status`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        library_id: currentLibrary.value,
        rating_keys: ratingKeys,
      }),
    })

    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    const statusMap: Record<string, PosterStatus> = {}
    Object.entries(data.status || {}).forEach(([key, val]) => {
      const entry = val as { sent?: PosterStatusEntry | null; saved?: PosterStatusEntry | null }
      statusMap[key] = {
        sent: entry.sent || null,
        saved: entry.saved || null,
      }
    })
    posterStatus.value = statusMap
  } catch (err) {
    console.error('Failed to fetch poster status', err)
  } finally {
    statusLoading.value = false
  }
}

const loadTemplatesAndPresets = async () => {
  try {
    // Load available templates from backend
    const templatesRes = await fetch(`${apiBase}/api/templates/list`)
    if (templatesRes.ok) {
      const templatesData = await templatesRes.json()
      templates.value = templatesData.templates || []
    } else {
      console.error('Failed to load templates:', templatesRes.status)
      // Fallback to uniformlogo template if API fails
      templates.value = [
        { id: 'uniformlogo', name: 'Poster' }
      ]
    }

    // Auto-select uniformlogo template (only template available)
    selectedTemplate.value = 'uniformlogo'

    // Load presets
    const presetsRes = await fetch(`${apiBase}/api/presets`)
    if (presetsRes.ok) {
      const presetsData = await presetsRes.json()
      presetsDataFull.value = presetsData // Store full data for later use
      // Convert presets structure to flat array
      const allPresets: Preset[] = []
      Object.entries(presetsData).forEach(([templateId, data]: [string, any]) => {
        if (data.presets && Array.isArray(data.presets)) {
          data.presets.forEach((preset: any) => {
            allPresets.push({
              id: preset.id,
              name: preset.name,
              template_id: templateId
            })
          })
        }
      })
      presets.value = allPresets
    } else {
      console.error('Failed to load designs:', presetsRes.status)
    }
  } catch (err) {
    console.error('Error loading templates/presets:', err)
    // Fallback to uniformlogo template
    templates.value = [
      { id: 'uniformlogo', name: 'Poster' }
    ]
    selectedTemplate.value = 'uniformlogo'
  }
}

const toggleMovie = (key: string) => {
  if (selectedShows.value.has(key)) {
    selectedShows.value.delete(key)
  } else {
    selectedShows.value.add(key)
  }
}

// v1.9.110: the bottom bar's "Change settings" scrolls back to the top panel.
const controlsPanelRef = ref<HTMLElement | null>(null)
const scrollToControls = () => controlsPanelRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
// v1.9.131: Import from MediUX runs from the bar at the bottom.
const mediuxRef = ref<InstanceType<typeof MediuxBatchApply> | null>(null)
const barProcessing = computed(() => batchMode.value === 'mediux' ? !!mediuxRef.value?.running : processing.value)
const barProgress = computed(() => batchMode.value === 'mediux'
  ? (mediuxRef.value?.nowLine || `Importing ${mediuxRef.value?.done ?? 0} of ${mediuxRef.value?.total ?? 0}…`)
  : `Processing ${currentIndex.value} / ${selectedShows.value.size}…`)
function onBarProcess() {
  if (batchMode.value === 'mediux') mediuxRef.value?.run()
  else processBatch()
}
// What the grey button is waiting for.
const runNeeds = computed(() => !selectedPreset.value ? 'Pick a design first.'
  : !sendToPlex.value && !saveLocally.value && selectedTargets.value.size === 0 ? 'Pick a server, or Save to disk.'
    : selectedShows.value.size === 0 ? 'Tick shows below.' : '')
// Starts on the library's own design.
watch([() => filteredPresets.value.length, currentLibrary], () => {
  if (selectedPreset.value || !currentLibrary.value) return
  const own = libraryDesign(currentServer.value || 'plex-1', currentLibrary.value)
  if (own && filteredPresets.value.some((p: { id: string }) => p.id === own.preset)) selectedPreset.value = own.preset
}, { immediate: true })
const barPresetName = computed(() => filteredPresets.value.find((p: { id: string; name?: string }) => p.id === selectedPreset.value)?.name || '')

const selectAll = () => {
  const merged = new Set(selectedShows.value)
  moviesWithPosters.value.forEach(m => merged.add(m.key))
  selectedShows.value = merged
}

const deselectAll = () => {
  selectedShows.value.clear()
}

const toggleLabelToRemove = (label: string) => {
  if (labelsToRemove.value.has(label)) {
    labelsToRemove.value.delete(label)
  } else {
    labelsToRemove.value.add(label)
  }
}

const processBatch = async () => {
  if (selectedShows.value.size === 0 || !selectedTemplate.value) {
    showError('Please select shows and a design')
    return
  }

  if (!sendToPlex.value && !saveLocally.value && selectedTargets.value.size === 0) {
    showError('Choose a server or Save to disk.')
    return
  }

  const count = selectedShows.value.size
  const servers = [...(sendToPlex.value ? ['plex-1'] : []), ...selectedTargets.value]
  if (servers.length && !(await confirmDialog({
    title: `Make and send posters for ${count} ${count === 1 ? 'show' : 'shows'}?`,
    message: `Design: ${barPresetName.value || selectedPreset.value}. This replaces the posters on the server now.${noTmdbKeyNote() ? `\n\n${noTmdbKeyNote()}` : ''}`,
    confirmLabel: 'Make and send',
    impact: { titles: count, servers: servers.map(id => mediaServerLabel(id, settings.mediaServers.value)) },
  }))) return

  processing.value = true
  currentIndex.value = 0

  try {
    const ratingKeys = Array.from(selectedShows.value)

    // Extract fallback settings from preset (similar to preview logic)
    let fallbackPosterAction: string | undefined
    let fallbackPosterTemplate: string | undefined
    let fallbackPosterPreset: string | undefined

    if (selectedPreset.value && selectedTemplate.value) {
      const templateData = presetsDataFull.value[selectedTemplate.value]
      if (templateData && templateData.presets) {
        const preset = templateData.presets.find((p: any) => p.id === selectedPreset.value)
        if (preset) {
          // Get fallback settings from regular options (for series)
          if (preset.options && preset.options.fallbackPosterAction) {
            fallbackPosterAction = preset.options.fallbackPosterAction
            fallbackPosterTemplate = preset.options.fallbackPosterTemplate
            fallbackPosterPreset = preset.options.fallbackPosterPreset
          }
        }
      }
    }

    const payload = {
      rating_keys: ratingKeys,
      template_id: selectedTemplate.value,
      preset_id: selectedPreset.value || undefined,
      options: {},
      send_to_plex: sendToPlex.value,
      save_locally: saveLocally.value,
      send_logos_to_plex: hasAnySendTarget.value && sendLogos.value,
      labels: sendToPlex.value ? Array.from(labelsToRemove.value) : [],
      library_id: currentLibrary.value || undefined,
      targets: Array.from(selectedTargets.value),
      source_server_id: currentServer.value || undefined,
      include_leave_alone: includeLeaveAlone.value,
      send_backdrops: hasAnySendTarget.value && sendBackdrops.value,
      send_thumb_art: thumbAvailable.value && selectedTargets.value.size > 0 && sendThumbArt.value,
      thumb_preset_id: thumbPresetId.value || null,
      backdrop_preset_id: (sendBackdrops.value && backdropPresetId.value) || null,
      // v2.1.14: one id per press, so a request the browser sends again runs once.
      request_id: newRequestId(),
      include_series: includeSeries.value,
      include_seasons: includeSeasons.value,
      // Include fallback settings so batch endpoint can handle template fallbacks
      fallbackPosterAction: fallbackPosterAction,
      fallbackPosterTemplate: fallbackPosterTemplate,
      fallbackPosterPreset: fallbackPosterPreset
    }

    // Use the global batch progress overlay (polls real backend status, persists across pages)
    if (typeof (window as any).startBatchPolling === 'function') {
      (window as any).startBatchPolling()
    }

    runSummary.value?.markRunning()
    const response = await fetch(`${apiBase}/api/batch-tv-shows`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })

    if (!response.ok) {
      if (response.status === 409) throw new Error('A batch is already running. Wait for it to finish (see Batch Results).')
      throw new Error('Failed to process batch')
    }

    const data = await response.json()
    // v2.1.14: the browser sent this press again (it slept through the run)
    // while the first run is still going: nothing new was started.
    if (repeatState(data) === 'still_running') {
      await runSummary.value?.refresh(data.run_id)
      success('This batch is still running. Batch Results shows it when it is done.')
      processing.value = false
      return
    }
    await runSummary.value?.refresh(data.run_id)

    const results: any[] = data.results || []
    const outcome = batchOutcome(results)
    if (outcome.kind === 'error') showError(outcome.message)
    else if (outcome.kind === 'info') info(outcome.message)
    else success(outcome.message)

    // Refresh status for sent/saved indicators
    await fetchPosterStatus()

    // Clear poster cache to force reload of updated posters from Plex
    posterCache.value = {}
    posterInFlight.clear()

    // Refetch posters to show the new Simposter posters
    await fetchPosters()

    // Reset (v2.1.12): the template stays (only the page load sets it, so
    // clearing it left Make posters greyed out), and failed titles stay ticked
    // with their preset so they can be run again straight away.
    const after = afterBatchRun(results, selectedShows.value, selectedPreset.value)
    setTimeout(() => {
      processing.value = false
      selectedShows.value.clear()
      after.keep.forEach((key) => selectedShows.value.add(key))
      selectedPreset.value = after.preset
    }, 1500)
  } catch (err) {
    showError(`Batch processing failed: ${err}`)
    console.error(err)
    processing.value = false
  }
}

// Preview navigation
const previewIndex = ref(0)

// Get all selected movies (across pages) in selection order, merging cached posters
const selectedShowsList = computed(() => {
  const keys = Array.from(selectedShows.value)
  const byKey = new Map(tvShows.value.map(m => [m.key, m]))
  return keys
    .map((key) => {
      const base = byKey.get(key)
      if (!base) return null
      const poster = posterCache.value[key] ?? base.poster ?? null
      return { ...base, poster }
    })
    .filter(Boolean) as TvShow[]
})

// Current movie being previewed
const currentPreviewMovie = computed(() => {
  if (selectedShowsList.value.length === 0) return null
  return selectedShowsList.value[previewIndex.value] || selectedShowsList.value[0]
})

// Title cards mode (v1.9.136): the preview shows the show's first episode card
// made with the picked title card preset, overlays included, not the poster.
const cardChoice = ref<{ action: 'design'; presetId: string }>({ action: 'design', presetId: '' })
const cardPreview = ref<{ image: string | null; label: string; error: string; loading: boolean }>({ image: null, label: '', error: '', loading: false })
const cardPreviewCache = new Map<string, { image: string | null; label: string; error: string }>()
let cardPreviewSeq = 0
async function loadCardPreview() {
  const show = currentPreviewMovie.value
  const { action, presetId } = cardChoice.value
  if (batchMode.value !== 'cards' || action !== 'design' || !show || !presetId) return
  const seq = ++cardPreviewSeq
  if (!show.tmdb_id) {
    cardPreview.value = { image: null, label: '', error: 'This show has no TMDb id, so it gets no title cards.', loading: false }
    return
  }
  const key = `${currentLibrary.value}|${show.key}|${presetId}`
  const hit = cardPreviewCache.get(key)
  if (hit) { cardPreview.value = { ...hit, loading: false }; return }
  cardPreview.value = { image: null, label: '', error: '', loading: true }
  try {
    const res = await fetch(`${apiBase}/api/title-cards/batch-preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ server_id: currentServer.value || 'plex-1', library_id: currentLibrary.value,
        tmdb_id: Number(show.tmdb_id), tvdb_id: show.tvdb_id ? Number(show.tvdb_id) : null, preset_id: presetId }),
    })
    const d = await res.json().catch(() => ({}))
    if (seq !== cardPreviewSeq) return
    const out = res.ok && d.image_base64
      ? { image: `data:image/jpeg;base64,${d.image_base64}`, label: String(d.label || ''), error: '' }
      : { image: null, label: '', error: String(d.error || (typeof d.detail === 'string' ? d.detail : '') || 'The preview failed.') }
    if (out.image) cardPreviewCache.set(key, out)
    cardPreview.value = { ...out, loading: false }
  } catch (e) {
    if (seq === cardPreviewSeq) cardPreview.value = { image: null, label: '', error: `The preview failed: ${(e as Error).message}`, loading: false }
  }
}
watch([batchMode, cardChoice, () => currentPreviewMovie.value?.key, currentLibrary], loadCardPreview)

const nextPreview = () => {
  if (previewIndex.value < selectedShowsList.value.length - 1) {
    previewIndex.value++
  }
}

const prevPreview = () => {
  if (previewIndex.value > 0) {
    previewIndex.value--
  }
}

const goToPreview = (index: number) => {
  previewIndex.value = index
}

// Reset preview index when selection changes
watch(selectedShows, () => {
  previewIndex.value = 0
})

watch(selectedShowsList, (list) => {
  if (previewIndex.value >= list.length) {
    previewIndex.value = Math.max(0, list.length - 1)
  }

  // Preload all selected shows concurrently for fast navigation
  if (list.length > 0 && selectedTemplate.value) {
    const concurrency = Math.min(3, settings.performance.value.concurrentRenders || 2)
    const queue = [...list]
    const runWorkers = async () => {
      const workers = Array.from({ length: Math.min(concurrency, queue.length) }, async () => {
        while (queue.length > 0) {
          const show = queue.shift()
          if (show) await preloadShowPreview(show)
        }
      })
      await Promise.all(workers)
    }
    runWorkers()
  }
})

// Season cycling for TV shows
const currentSeasons = ref<Season[]>([])
const loadingSeasons = ref(false)
const hasNavigatedToSeason = ref(false) // Track if user has navigated to a season

const fetchSeasons = async (showKey: string) => {
  if (!includeSeasons.value) {
    currentSeasons.value = []
    return
  }

  loadingSeasons.value = true
  try {
    const res = await fetch(`${apiBase}/api/tv-show/${showKey}/seasons${currentLibrary.value ? `?library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`)
    if (!res.ok) throw new Error(`Failed to fetch seasons`)
    const data = await res.json()

    const actualSeasons = data.seasons || []

    if (includeSeries.value) {
      // Add synthetic "Series" entry at the beginning
      const seriesEntry = {
        index: -1,
        key: showKey,
        title: 'Series',
        poster: currentPreviewMovie.value?.poster || null,
        isSeries: true
      }
      currentSeasons.value = [seriesEntry, ...actualSeasons]
      currentSeasonIndex.value = 0
      // series entry (index -1) shows without requiring navigation
    } else {
      // No series entry — go straight to actual seasons
      currentSeasons.value = actualSeasons
      currentSeasonIndex.value = 0
      hasNavigatedToSeason.value = true  // show first season immediately
    }
  } catch (err) {
    console.error('Failed to fetch seasons:', err)
    currentSeasons.value = []
  } finally {
    loadingSeasons.value = false
  }
}

const nextSeason = () => {
  if (currentSeasonIndex.value < currentSeasons.value.length - 1) {
    currentSeasonIndex.value++
    hasNavigatedToSeason.value = true
    // Schedule preload for next season after navigating
    if (selectedTemplate.value) {
      schedulePreload()
    }
  }
}

const prevSeason = () => {
  if (currentSeasonIndex.value > 0) {
    currentSeasonIndex.value--
    hasNavigatedToSeason.value = true
    // Schedule preload for next season after navigating
    if (selectedTemplate.value) {
      schedulePreload()
    }
  }
}

const currentSeason = computed(() => {
  if (!includeSeasons.value || currentSeasons.value.length === 0) return null
  const season = currentSeasons.value[currentSeasonIndex.value]
  // Return series entry (index -1) without requiring navigation
  // For actual seasons, require navigation to prevent auto-displaying first season
  if (season?.index === -1 || hasNavigatedToSeason.value) {
    return season
  }
  return null
})

// Watch for preview movie changes to fetch seasons
watch(currentPreviewMovie, async (newMovie, oldMovie) => {
  hasNavigatedToSeason.value = false // Reset navigation flag when changing shows
  if (newMovie && includeSeasons.value) {
    await fetchSeasons(newMovie.key)
  } else {
    currentSeasons.value = []
    currentSeasonIndex.value = 0
  }

  // Schedule background preload when a new movie is selected
  // Only if we actually changed movies and have a template selected
  if (newMovie && newMovie.key !== oldMovie?.key && selectedTemplate.value) {
    schedulePreload()
  }
})

// Watch for includeSeasons toggle
watch(includeSeasons, async (enabled) => {
  hasNavigatedToSeason.value = false // Reset navigation flag when toggling
  if (enabled && currentPreviewMovie.value) {
    await fetchSeasons(currentPreviewMovie.value.key)
  } else {
    currentSeasons.value = []
    currentSeasonIndex.value = 0
    // When disabling seasons, we need to fetch the show-level preview
    previewCache.value = {}
    fetchPreview()
  }
})

// Watch for includeSeries toggle — rebuild season list to add/remove the Series entry
watch(includeSeries, async () => {
  hasNavigatedToSeason.value = false
  if (includeSeasons.value && currentPreviewMovie.value) {
    previewCache.value = {}
    await fetchSeasons(currentPreviewMovie.value.key)
  }
})

// Preview rendering
const previewImage = ref<string | null>(null)
// Thumb art preview under the poster while "Send thumb art" is ticked (v1.9.76)
const thumbPreview = useBatchThumbPreview({
  apiBase,
  enabled: computed(() => thumbAvailable.value && sendThumbArt.value && selectedTargets.value.size > 0),
  ratingKey: computed(() => currentPreviewMovie.value?.key),
  templateId: selectedTemplate,
  presetId: selectedPreset,
  thumbPresetId,
  isTv: true,
})
const thumbPreviewImage = thumbPreview.image
const thumbPreviewLoading = thumbPreview.loading
const thumbPreviewError = thumbPreview.error
const thumbPresetList = thumbPreview.thumbPresets
const previewLoading = ref(false)
const previewCache = ref<Record<string, string>>({})
let preloadTimeout: ReturnType<typeof setTimeout> | null = null
let currentPreviewAbortController: AbortController | null = null
let previewRequestId = 0

const cancelPreload = () => {
  if (preloadTimeout !== null) {
    clearTimeout(preloadTimeout)
    preloadTimeout = null
  }
}

const schedulePreload = () => {
  // Cancel any existing preload
  cancelPreload()

  // Start preload immediately (no delay) to prepare for navigation
  preloadTimeout = setTimeout(() => {
    // Preload the next item in the list if available
    if (selectedShowsList.value.length > 1 && previewIndex.value < selectedShowsList.value.length - 1) {
      const nextShow = selectedShowsList.value[previewIndex.value + 1]
      preloadShowPreview(nextShow)
    }
  }, 500)
}

// Preload preview for a specific show in the background
const preloadShowPreview = async (show: any) => {
  if (!selectedTemplate.value) return

  // Build the cache key for this show
  const libraryPart = currentLibrary.value ? `lib:${currentLibrary.value}` : 'no-lib'
  const seasonIdx = includeSeasons.value ? -1 : undefined // Always preload series entry first
  const cacheKey = includeSeasons.value
    ? `${libraryPart}|${show.key}|${selectedTemplate.value}|${selectedPreset.value || 'none'}|season:${seasonIdx}`
    : `${libraryPart}|${show.key}|${selectedTemplate.value}|${selectedPreset.value || 'none'}|show`

  // Skip if already cached
  if (previewCache.value[cacheKey]) {
    return
  }

  // Get poster_filter from preset if available. With no preset, prefer a
  // textless poster: the template draws its logo, so a poster with its title
  // printed on it (or the show's current poster) would show two.
  let posterFilter = selectedPreset.value ? 'all' : 'textless'
  if (selectedPreset.value && selectedTemplate.value) {
    const templateData = presetsDataFull.value[selectedTemplate.value]
    if (templateData && templateData.presets) {
      const preset = templateData.presets.find((p: any) => p.id === selectedPreset.value)
      if (preset && preset.options) {
        posterFilter = preset.options.poster_filter || 'all'
      }
    }
  }

  // Fetch the correct poster using the select-poster endpoint
  let posterUrl = show.poster || ''

  // If we have a textless/text filter, use the select-poster endpoint
  if (posterFilter === 'textless' || posterFilter === 'text') {
    const selectParams = new URLSearchParams({
      poster_filter: posterFilter,
      ...(currentLibrary.value && { library_id: currentLibrary.value })
    })

    try {
      const selectRes = await fetch(`${apiBase}/api/tv-show/${show.key}/select-poster?${selectParams}`)
      if (selectRes.ok) {
        const selectData = await selectRes.json()
        if (selectData.url) {
          posterUrl = selectData.url
        } else {
          console.warn('[TV BATCH PREVIEW] Preload poster selection returned no URL, using fallback')
        }
      } else {
        console.warn('[TV BATCH PREVIEW] Preload poster selection failed, using fallback')
      }
    } catch (err) {
      console.error('[TV BATCH PREVIEW] Preload error selecting poster:', err)
    }
  }

  // Build the payload with correct options and selected poster
  const payload = {
    template_id: selectedTemplate.value,
    background_url: posterUrl,
    logo_url: null,
    options: { poster_filter: posterFilter },
    preset_id: selectedPreset.value || undefined,
    movie_title: show.title,
    movie_year: show.year ? Number(show.year) : undefined,
    tv_show_rating_key: show.key
  }

  try {
    const response = await fetch(`${apiBase}/api/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })

    if (response.ok) {
      const data = await response.json()
      const img = `data:image/jpeg;base64,${data.image_base64}`
      previewCache.value[cacheKey] = img
    }
  } catch (err) {
    // preload failure is non-critical
  }
}

// v1.9.151: watchers ask through this, so a burst of changes (template, preset
// reset, preset load, show, season) sends one preview, not one each; a request
// the browser cancels still renders on the server.
let previewDebounceTimer: ReturnType<typeof setTimeout> | null = null
const debouncedFetchPreview = () => {
  if (previewDebounceTimer) clearTimeout(previewDebounceTimer)
  previewDebounceTimer = setTimeout(() => {
    previewDebounceTimer = null
    fetchPreview()
  }, 300)
}
onUnmounted(() => { if (previewDebounceTimer) clearTimeout(previewDebounceTimer) })

const fetchPreview = async (isPreload = false) => {
  // If this is a manual fetch (not preload), cancel any scheduled preload
  if (!isPreload) {
    cancelPreload()

    // Cancel any in-flight preview request
    if (currentPreviewAbortController) {
      currentPreviewAbortController.abort()
      currentPreviewAbortController = null
    }
  }

  if (!currentPreviewMovie.value || !selectedTemplate.value) {
    previewImage.value = null
    return
  }

  // Assign a unique ID to this request to track ordering
  const requestId = ++previewRequestId

  // Determine if we're viewing a show or a specific season
  const movie = currentPreviewMovie.value
  const isShowLevel = movie.seasons !== undefined // Has seasons = show level

  // Build cache key - include library, show key, template, preset, and season index
  let cacheKey: string
  const libraryPart = currentLibrary.value ? `lib:${currentLibrary.value}` : 'no-lib'

  if (includeSeasons.value && !isShowLevel) {
    // Viewing a specific season - include season info in cache key
    cacheKey = `${libraryPart}|${movie.key}|${selectedTemplate.value}|${selectedPreset.value || 'none'}|season:${movie.title}`
  } else if (includeSeasons.value && currentSeason.value && currentSeasons.value.length > 0) {
    // Viewing show with seasons enabled AND seasons have been loaded AND a season is selected
    // Use season index for more reliable cache key (title can have special chars)
    const seasonIdx = currentSeason.value.index
    cacheKey = `${libraryPart}|${movie.key}|${selectedTemplate.value}|${selectedPreset.value || 'none'}|season:${seasonIdx}`
  } else {
    // Viewing show without seasons OR seasons not loaded yet
    cacheKey = `${libraryPart}|${movie.key}|${selectedTemplate.value}|${selectedPreset.value || 'none'}|show`
  }

  if (previewCache.value[cacheKey]) {
    // If this is a manual fetch (not preload), update the preview image
    if (!isPreload) {
      previewImage.value = previewCache.value[cacheKey] || null
    }
    return
  }

  // Only show loading indicator for manual fetches, not preloads
  if (!isPreload) {
    previewLoading.value = true
    // Clear the preview image while loading to prevent showing stale cached poster
    previewImage.value = null
  }

  // Create abort controller for this request
  const abortController = new AbortController()
  if (!isPreload) {
    currentPreviewAbortController = abortController
  }

  try {
    // Determine which poster to use
    let posterUrl = movie.poster
    let targetKey = movie.key
    let seasonIndex: number | undefined = undefined

    // Important: Only use season-specific rendering if we have seasons loaded AND includeSeasons is checked
    // This ensures the series poster shows by default when includeSeasons is first checked
    const shouldRenderSeason = includeSeasons.value && currentSeason.value && isShowLevel && currentSeasons.value.length > 0

    // If viewing seasons and we have a current season
    if (shouldRenderSeason) {
      // Check if this is the series entry (index -1) or an actual season
      if (currentSeason.value.index === -1) {
        // Series poster - don't set seasonIndex (will render as series)
        targetKey = currentSeason.value.key
        posterUrl = currentSeason.value.poster || null
        seasonIndex = undefined
      } else {
        // Actual season - set seasonIndex for season-specific rendering
        targetKey = currentSeason.value.key
        posterUrl = currentSeason.value.poster || null
        seasonIndex = currentSeason.value.index
      }
    }

    // Check if we should use poster selection based on preset's poster_filter
    let posterFilter = selectedPreset.value ? 'all' : 'textless'  // see the series preview above
    let seriesPosterFilter = 'all'
    let fallbackPosterAction: string | undefined
    let fallbackPosterTemplate: string | undefined
    let fallbackPosterPreset: string | undefined

    if (selectedPreset.value && selectedTemplate.value) {
      const templateData = presetsDataFull.value[selectedTemplate.value]
      if (templateData && templateData.presets) {
        const preset = templateData.presets.find((p: any) => p.id === selectedPreset.value)
        if (preset) {
          seriesPosterFilter = preset.options?.poster_filter || 'all'
          // Use season_options poster_filter if we're actually viewing a season (seasonIndex is defined)
          // Otherwise use regular options poster_filter (for series-level rendering)
          if (seasonIndex !== undefined && preset.season_options && preset.season_options.poster_filter) {
            posterFilter = preset.season_options.poster_filter

            // Also get fallback settings from season_options
            if (preset.season_options.fallbackPosterAction) {
              fallbackPosterAction = preset.season_options.fallbackPosterAction
              fallbackPosterTemplate = preset.season_options.fallbackPosterTemplate
              fallbackPosterPreset = preset.season_options.fallbackPosterPreset
            }
          } else if (preset.options && preset.options.poster_filter) {
            posterFilter = preset.options.poster_filter

            // Also get fallback settings from regular options
            if (preset.options.fallbackPosterAction) {
              fallbackPosterAction = preset.options.fallbackPosterAction
              fallbackPosterTemplate = preset.options.fallbackPosterTemplate
              fallbackPosterPreset = preset.options.fallbackPosterPreset
            }
          }
        }
      }
    }

    // If we have a textless/text filter, use the new select-poster endpoint
    let posterSelectionFailed = false
    if (posterFilter === 'textless' || posterFilter === 'text') {
      const selectParams = new URLSearchParams({
        poster_filter: posterFilter,
        ...(seasonIndex !== undefined && { season_index: seasonIndex.toString(), series_poster_filter: seriesPosterFilter }),
        ...(currentLibrary.value && { library_id: currentLibrary.value })
      })

      try {
        // Use movie.key (the show's rating key) not targetKey (which could be a season)
        // The endpoint needs the show's key to look up TMDB ID
        const selectRes = await fetch(`${apiBase}/api/tv-show/${movie.key}/select-poster?${selectParams}`)
        if (selectRes.ok) {
          const selectData = await selectRes.json()
          posterUrl = selectData.url
        } else {
          const errorText = await selectRes.text()
          console.warn('[TV BATCH PREVIEW] Poster selection failed:', selectRes.status, errorText)
          posterSelectionFailed = true
          posterUrl = undefined  // Clear poster URL so backend handles fallback
        }
      } catch (err) {
        console.error('[TV BATCH PREVIEW] Error selecting poster:', err)
      }
    }

    // Fetch poster if still not available AND poster selection didn't fail
    // (If poster selection failed, let the backend handle the fallback using tv_show_rating_key)
    if (!posterUrl && !posterSelectionFailed) {
      const posterRes = await fetch(`${apiBase}/api/tv-show/${targetKey}/poster?meta=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`)
      const posterData = await posterRes.json()
      if (posterData.url) {
        posterUrl = posterData.url.startsWith('http') ? posterData.url : `${apiBase}${posterData.url}`
      }
    }

    // Build options object with season_text and poster_filter
    const options: Record<string, any> = {}

    // Add poster_filter to options so preview endpoint respects it
    options.poster_filter = posterFilter

    // IMPORTANT: Only add season_text when we're actually rendering a season poster
    // This ensures the preview API doesn't mistakenly use season_options for series posters
    if (shouldRenderSeason) {
      const cur = currentSeason.value
      if (cur && cur.index !== -1) {
        // The same texts Batch Edit draws: {season} is "Season 1", {season name} its own name.
        options.season_text = cur.index === 0 ? 'Specials' : `Season ${cur.index}`
        options.season_number = String(cur.index)
        options.season_name = cur.title
        options.season_show_tmdb_id = movie.tmdb_id || null
      }
      // else: Series entry (index -1) - don't add season_text
    }
    // else: Rendering series poster - don't add season_text

    const payload = {
      template_id: selectedTemplate.value,
      background_url: posterUrl || null,  // Use null instead of undefined for proper JSON serialization
      logo_url: null,
      options,
      preset_id: selectedPreset.value || null,
      movie_title: movie.title,
      movie_year: movie.year ? Number(movie.year) : null,
      // Add TV show rating key so preview endpoint can fetch logos and apply fallback logic
      tv_show_rating_key: movie.key,
      // Include season index if rendering a season (use null instead of undefined)
      season_index: seasonIndex !== undefined ? seasonIndex : null,
      // Include fallback settings from preset
      fallbackPosterAction: fallbackPosterAction,
      fallbackPosterTemplate: fallbackPosterTemplate,
      fallbackPosterPreset: fallbackPosterPreset
    }

    const response = await fetch(`${apiBase}/api/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: abortController.signal
    })

    if (response.ok) {
      const data = await response.json()
      const img = `data:image/jpeg;base64,${data.image_base64}`

      // Always cache the result
      previewCache.value[cacheKey] = img

      // Only update preview image if this request is still the most recent one
      // This prevents race conditions where an older request completes after a newer one
      if (!isPreload && requestId === previewRequestId) {
        previewImage.value = img
      }
    } else {
      console.error('[TV BATCH PREVIEW] Preview response not OK:', response.status)
      const errorText = await response.text()
      console.error('[TV BATCH PREVIEW] Error details:', errorText)
      if (!isPreload && requestId === previewRequestId) {
        previewImage.value = null
      }
    }
  } catch (err) {
    // Ignore abort errors - these are expected when canceling
    if (err instanceof Error && err.name === 'AbortError') {
      return
    }
    console.error('[TV BATCH PREVIEW] Preview failed:', err)
    if (!isPreload && requestId === previewRequestId) {
      previewImage.value = null
    }
  } finally {
    // Only update loading state for manual fetches
    if (!isPreload) {
      previewLoading.value = false
    }
  }
}

// Watch for changes to fetch posters and labels
watch(moviesWithPosters, async (list) => {
  fetchPosters()
  // Only fetch individual labels for movies not already cached
  fetchLabels(list)
})

// Reset to page 1 when filters change
watch([searchQuery, filterLabel, sortBy, sortOrder, posterLimit], () => {
  currentPage.value = 1
})

// Ensure current page doesn't exceed total pages
watch(totalPages, () => {
  if (currentPage.value > totalPages.value) {
    currentPage.value = Math.max(1, totalPages.value)
  }
})

// Clear preset when template changes
watch(selectedTemplate, (newTemplate) => {
  selectedPreset.value = ''
  previewCache.value = {}
  debouncedFetchPreview()

  // Schedule a preload if we have a movie selected and now have a template
  if (newTemplate && currentPreviewMovie.value) {
    schedulePreload()
  }
})

// Update preview when preset or selected movie changes
watch(selectedPreset, () => {
  previewCache.value = {}
  debouncedFetchPreview()

  // Schedule a preload for the new preset/template combination
  if (selectedPreset.value && currentPreviewMovie.value) {
    schedulePreload()
  }
})

watch(currentPreviewMovie, () => {
  // When seasons are enabled, the currentSeason watch will handle preview fetching
  // When seasons are disabled, we need to fetch the show-level preview
  if (!includeSeasons.value) {
    debouncedFetchPreview()
  }
  // If includeSeasons is true, the watch(currentSeason) will trigger when seasons load
})

// Update preview when season changes
// Watch currentSeason instead of currentSeasonIndex because currentSeason is a computed
// property that changes when seasons are loaded, even if the index stays at 0
watch(currentSeason, (newSeason, oldSeason) => {
  // Fetch preview when we have a valid season (not null)
  // This handles both initial load and navigation between seasons
  if (newSeason && includeSeasons.value) {
    debouncedFetchPreview()
  }
})

onMounted(async () => {
  // Wait for route to be ready 
  await new Promise(resolve => setTimeout(resolve, 0))

  // Ensure settings are loaded so defaults are available
  if (!settings.loaded.value) {
    await settings.load()
  }

  sendLogos.value = (settings.plex.value as any).sendLogosToPlex ?? false

  // Clear any stale cache data first to prevent cross-library contamination on page load
  labelCache.value = {}
  posterCache.value = {}
  tvShows.value = []
  selectedShows.value.clear()


  // Only proceed if we have a valid library context
  if (currentLibrary.value) {
    // Load templates/presets first
    await loadTemplatesAndPresets()
    await libraryGroupPref.load(currentLibrary.value)
    applySendDefaultsFromPreference()

    // Then fetch fresh data. Always this library's own list (v1.9.103): the
    // shared cache may hold another page's list (another library, or several
    // merged), which showed other libraries' titles here.
    await fetchMovies(true)

    // Try to load labels from backend cache first (much faster for bulk)
    await fetchLabelsFromCache()
    
    // Load any additional cached data from sessionStorage for this specific library
    loadLabelCache()
    loadPosterCache()

    // Load latest sent/saved status for this library
    await fetchPosterStatus()

    // Seed labels to remove from settings defaults
    syncLabelsFromSettings()
    
    // Fetch fresh posters and any missing labels for the loaded movies
    fetchPosters()
    fetchLabels(tvShows.value) // This will only fetch labels for movies not already in cache
  }
})
</script>

<template>
  <div class="batch-edit-view">
    <PageHeader title="Batch Edit" subtitle="Make posters for many titles at once, or import them from MediUX." />
    <!-- Top Controls -->
    <div ref="controlsPanelRef" class="controls-panel">
            <div class="batch-mode" role="tablist" aria-label="What to do">
        <button type="button" role="tab" :aria-selected="batchMode === 'create'" :class="{ on: batchMode === 'create' }" @click="setBatchMode('create')">
          Create posters
          <small>Make them with a design</small>
        </button>
        <button type="button" role="tab" :aria-selected="batchMode === 'mediux'" :class="{ on: batchMode === 'mediux' }" @click="setBatchMode('mediux')">
          Import from MediUX
          <small>Send creators' sets and follow them</small>
        </button>
        <button type="button" role="tab" :aria-selected="batchMode === 'cards'" :class="{ on: batchMode === 'cards' }" @click="setBatchMode('cards')">
          Title cards
          <small>Make them with a design or check overlays</small>
        </button>
      </div>

      <template v-if="batchMode === 'create'">
      <div class="bt">
      <p class="bt-note">One time: makes posters with a design for the selected shows and sends them. Their poster plan stays the same. To change what they get from now on, use <b>Set plan</b> on the Titles tab.</p>

      <fieldset class="bt-group" :disabled="processing">
        <legend>Design</legend>
        <select aria-label="Design" v-model="selectedPreset" class="bt-select">
          <option value="">Select a design...</option>
          <option v-for="preset in filteredPresets" :key="preset.id" :value="preset.id">{{ preset.name }}</option>
        </select>
      </fieldset>

      <fieldset class="bt-group" :disabled="processing">
        <legend>Send to</legend>
        <!-- Plex and any linked Jellyfin/Emby server are peer checkboxes; non-Plex
             options show once this library is linked via a Library Group (Quirk #62/#64). -->
        <div class="bt-row">
          <label v-if="plexAvailable" class="bt-check">
            <input type="checkbox" v-model="sendToPlex" />
            Plex
          </label>
          <label v-for="opt in otherServerOptions" :key="opt.id" class="bt-check">
            <input type="checkbox" :checked="selectedTargets.has(opt.id)" @change="toggleTarget(opt.id)" />
            {{ opt.label }}
          </label>
          <label class="bt-check">
            <input type="checkbox" v-model="saveLocally" />
            Save to disk
          </label>
        </div>
      </fieldset>

      <fieldset class="bt-group" :disabled="processing">
        <legend>What to make</legend>
        <div class="bt-row">
          <label class="bt-check">
            <input type="checkbox" v-model="includeSeries" />
            Show poster
          </label>
          <label class="bt-check">
            <input type="checkbox" v-model="includeSeasons" />
            Season posters
          </label>
          <label class="bt-check" :class="{ 'bt-off': !hasAnySendTarget }">
            <input type="checkbox" v-model="sendLogos" :disabled="!hasAnySendTarget" />
            Logos
          </label>
          <label class="bt-check" :class="{ 'bt-off': !hasAnySendTarget }"
            title="The first textless backdrop from your image sources, as it is or through a backdrop design, sent to the same servers">
            <input type="checkbox" v-model="sendBackdrops" :disabled="!hasAnySendTarget" />
            Backdrops
          </label>
          <label v-if="thumbAvailable" class="bt-check" :class="{ 'bt-off': selectedTargets.size === 0 }"
            title="A thumb art design, or this poster design on a 16:9 canvas, over the backdrop with the logo. Jellyfin and Emby only">
            <input type="checkbox" v-model="sendThumbArt" :disabled="selectedTargets.size === 0" />
            Thumb art
          </label>
        </div>
        <select v-if="sendBackdrops && hasAnySendTarget && backdropPresetList.length" v-model="backdropPresetId" class="bt-select"
          aria-label="Backdrop design" title="Which look the backdrops use">
          <option value="">Backdrop: TMDb, as it is</option>
          <option v-for="p in backdropPresetList" :key="p.id" :value="p.id">Backdrop: {{ p.name || p.id }}</option>
        </select>
        <select v-if="thumbAvailable && sendThumbArt && selectedTargets.size > 0" v-model="thumbPresetId" class="bt-select"
          aria-label="Thumb art design" title="Which look the thumb art uses">
          <option value="">Thumb art: this poster design, fitted to 16:9</option>
          <option v-for="p in thumbPresetList" :key="p.id" :value="p.id">Thumb art: {{ p.name || p.id }}</option>
        </select>
        <p v-if="!hasAnySendTarget" class="bt-sub">Logos and backdrops need a server to send to.<template v-if="thumbAvailable"> Thumb art is for Jellyfin and Emby.</template></p>
      </fieldset>

      <fieldset v-if="sendToPlex && allLabels.length > 0" class="bt-group" :disabled="processing">
        <details :open="labelsToRemove.size > 0">
          <summary>Plex labels to remove: {{ labelsToRemove.size ? [...labelsToRemove].join(', ') : 'none' }}</summary>
          <div class="bt-row">
            <label v-for="label in allLabels" :key="label" class="bt-check">
              <input type="checkbox" :checked="labelsToRemove.has(label)" @change="toggleLabelToRemove(label)" />
              {{ label }}
            </label>
          </div>
        </details>
      </fieldset>

      <fieldset v-if="selectedOverlayOnlyCount > 0 || selectedLeaveAloneCount > 0" class="bt-group" :disabled="processing">
        <legend>Titles with another poster plan</legend>
        <label v-if="selectedLeaveAloneCount > 0" class="bt-check">
          <input type="checkbox" v-model="includeLeaveAlone" />
          Include titles kept as the server's poster or from MediUX
        </label>
        <p class="bt-sub">
          <template v-if="selectedOverlayOnlyCount > 0">{{ selectedOverlayOnlyCount }} selected title{{ selectedOverlayOnlyCount === 1 ? ' is' : 's are' }} Server poster + overlays: the design's overlays are drawn on their current poster, and no new poster is made. </template>
          <template v-if="selectedLeaveAloneCount > 0">{{ selectedLeaveAloneCount }} selected title{{ selectedLeaveAloneCount === 1 ? ' is' : 's are' }} Don't touch or MediUX ({{ includeLeaveAlone ? 'processed because the box above is ticked' : 'skipped unless you tick the box above' }}).</template>
          <template v-if="selectedFollowingCount > 0">{{ selectedFollowingCount }} selected title{{ selectedFollowingCount === 1 ? ' follows' : 's follow' }} a MediUX set for the poster (counted above by the plan the set gave {{ selectedFollowingCount === 1 ? 'it' : 'them' }}).</template>
        </p>
      </fieldset>

      <button
        class="btn-plex bt-run"
        @click="processBatch"
        :disabled="selectedShows.size === 0 || !selectedTemplate || !selectedPreset || (!sendToPlex && !saveLocally && selectedTargets.size === 0) || processing"
      >
        <span v-if="!processing">Make posters for {{ selectedShows.size }} show{{ selectedShows.size === 1 ? '' : 's' }}</span>
        <span v-else>Processing {{ currentIndex }} / {{ selectedShows.size }}...</span>
      </button>
      <p v-if="!processing && runNeeds" class="bt-sub">{{ runNeeds }}</p>
      </div>
      </template>
      <TitleCardBatch v-else-if="batchMode === 'cards'" :titles="selectedShowsList" :server-id="currentServer || 'plex-1'" :library-id="currentLibrary" @mediux="setBatchMode('mediux')" @choice="cardChoice = $event" />
      <MediuxBatchApply v-else ref="mediuxRef" :titles="selectedShowsList" :server-id="currentServer || 'plex-1'" :library-id="currentLibrary" media-type="tv" />

      <!-- Progress Bar -->
      <div v-if="processing" class="progress-bar">
        <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
      </div>
    </div>

    <!-- Batch run summary (saved on the server, Quirk #253) -->
    <BatchRunSummary ref="runSummary" media-type="tv" :library-id="currentLibrary || ''" :server-id="currentServer || 'plex-1'" />
    <!-- Movie Selection Controls -->
    <div class="movie-controls">
      <div class="filter-row">
        <button type="button" class="mobile-filters-toggle" :aria-expanded="mobileFiltersOpen" @click="mobileFiltersOpen = !mobileFiltersOpen">
          <span>Sort &amp; filter</span>
          <span class="mobile-filters-summary">{{ activeBatchFilterCount ? `${activeBatchFilterCount} filter${activeBatchFilterCount === 1 ? '' : 's'} on` : '' }}</span>
          <span>{{ mobileFiltersOpen ? '▴' : '▾' }}</span>
        </button>
        <div class="filter-groups" :class="{ 'mobile-open': mobileFiltersOpen }">
          <div class="limit-control">
            <label for="poster-limit">Show:</label>
            <select id="poster-limit" v-model.number="posterLimit" class="filter-select">
              <option :value="25">25 posters</option>
              <option :value="50">50 posters</option>
              <option :value="100">100 posters</option>
              <option :value="200">200 posters</option>
              <option :value="500">500 posters</option>
            </select>
          </div>
          <div class="sort-control">
            <label for="sort-key">Sort:</label>
            <select id="sort-key" v-model="sortKey" class="filter-select">
              <option value="title-asc">Title (A-Z)</option>
              <option value="title-desc">Title (Z-A)</option>
              <option value="year-desc">Year (Newest First)</option>
              <option value="year-asc">Year (Oldest First)</option>
              <option value="addedAt-desc">Date Added (Newest First)</option>
              <option value="addedAt-asc">Date Added (Oldest First)</option>
            </select>
          </div>
          <select v-if="allLabels.length || filterLabel" aria-label="Label" v-model="filterLabel" class="filter-select">
            <option value="">All Labels</option>
            <option v-for="label in allLabels" :key="label" :value="label">
              {{ label }}
            </option>
          </select>
          <select aria-label="Poster plan" v-model="filterMode" class="filter-select" title="Poster plan">
            <option v-for="opt in MODE_FILTER_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select aria-label="Sent state" v-model="sentFilter" class="filter-select">
            <option value="all">All Sent States</option>
            <option value="sent">Sent</option>
            <option value="unsent">Not Sent</option>
          </select>
          <select aria-label="Save state" v-model="savedFilter" class="filter-select">
            <option value="all">All Save States</option>
            <option value="saved">Saved</option>
            <option value="unsaved">Not Saved</option>
          </select>
          <!-- Only shown once this library is actually linked to another
               server via a Library Group (Quirk #62/#64) -- see the identical
               control in BatchEditView.vue. -->
          <div v-if="libraryGroupPref.hasChoice.value" class="server-view-control">
            <label for="server-view-select">Show posters from:</label>
            <select
              id="server-view-select"
              :value="libraryGroupPref.preferredServerId.value"
              class="filter-select"
              :disabled="libraryGroupPref.saving.value"
              @change="onPreferredServerChange(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="opt in libraryGroupPref.options.value" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
            </select>
          </div>
        </div>
        <input aria-label="Filter shows"
          v-model="searchQuery"
          type="text"
          placeholder="Filter shows..."
          class="filter-input"
        />
      </div>

      <div class="selection-row">
        <div class="selection-summary">
          <h3>{{ selectedShows.size }} of {{ tvShows.length }} selected</h3>
          <span v-if="filteredMovies.length > posterLimit" class="limit-notice">
            Showing {{ posterLimit }} of {{ filteredMovies.length }} shows
          </span>
        </div>
        <div class="selection-actions">
          <button class="btn-small" @click="selectAll">Select All</button>
          <button class="btn-small" @click="deselectAll">Deselect All</button>
          <PosterModeMenu
            :group-id="modeGroupId"
            media-type="tv"
            :items="selectedModeItems"
            run-sends
            @changed="onModeChanged"
          />
        </div>
      </div>
    </div>

    <!-- Content Area with Grid and Preview -->
    <div class="content-area">
      <!-- Movie Grid Container -->
      <div class="grid-container">
        <div v-if="loading" class="loading">Loading shows...</div>
        <div v-else-if="error" class="error">{{ error }}</div>
        <div v-else class="movie-grid">
          <div
            v-for="movie in moviesWithPosters"
            :key="movie.key"
            class="movie-card"
            :class="{ selected: selectedShows.has(movie.key) }"
            @click="toggleMovie(movie.key)"
          >
            <div class="checkbox-overlay">
              <input
                type="checkbox"
                :aria-label="`Select ${movie.title}`"
                :checked="selectedShows.has(movie.key)"
                @click.stop="toggleMovie(movie.key)"
                class="movie-checkbox"
              />
            </div>
            <div class="poster">
              <img
                :src="posterThumbUrl(movie.poster || `/api/tv-show/${movie.key}/poster?w=200${currentLibrary ? `&library_id=${encodeURIComponent(currentLibrary)}` : ''}`)!"
                :alt="movie.title"
                loading="lazy"
              />
            </div>
            <div class="movie-info">
              <p class="title">{{ movie.title }}</p>
              <p class="year">{{ movie.year }}</p>
              <div class="status-row">
                <span class="pill pill-template" :title="`Design: ${getTemplatePresetText(movie.key)}`">
                  {{ getTemplatePresetText(movie.key) }}
                </span>
                <span
                  class="pill"
                  :class="getSentText(movie.key) ? 'pill-sent' : 'pill-unsent'"
                  :title="getSentTooltip(movie.key)"
                >
                  {{ getSentText(movie.key) ? 'Sent' : 'Not sent' }}
                </span>
                <span
                  class="pill"
                  :class="getSavedText(movie.key) ? 'pill-saved' : 'pill-unsaved'"
                  :title="getSavedTooltip(movie.key)"
                >
                  {{ getSavedText(movie.key) ? 'Saved' : 'Not saved' }}
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- Pagination Controls -->
        <div v-if="!loading && !error && totalPages > 1" class="pagination-controls">
          <button class="page-btn" @click="prevPage" :disabled="currentPage === 1">
            ← Previous
          </button>
          <span class="page-info">
            Page {{ currentPage }} of {{ totalPages }}
          </span>
          <button class="page-btn" @click="nextPage" :disabled="currentPage === totalPages">
            Next →
          </button>
        </div>
      </div>

      <!-- Preview Sidebar -->
      <div v-if="currentPreviewMovie" class="preview-sidebar">
        <h3>Preview</h3>

        <!-- Title and Year Header -->
        <div class="preview-header">
          <p class="preview-title">{{ currentPreviewMovie.title }}</p>
          <p class="preview-year">{{ currentPreviewMovie.year }}</p>
        </div>

        <!-- Title cards mode (v1.9.136): the first episode's card, not the poster -->
        <template v-if="batchMode === 'cards'">
          <template v-if="cardChoice.action === 'design'">
            <div class="preview-thumb tc-preview">
              <div v-if="cardPreview.loading" class="preview-loading">Rendering...</div>
              <img v-else-if="cardPreview.image" :src="cardPreview.image" :alt="`${currentPreviewMovie.title} title card`" />
              <div v-else-if="!cardChoice.presetId" class="preview-loading tc-msg">Pick a title card design to preview</div>
              <div v-else-if="cardPreview.error" class="preview-loading tc-msg">{{ cardPreview.error }}</div>
            </div>
            <p v-if="cardPreview.label && !cardPreview.loading" class="preview-thumb-label tc-label">{{ cardPreview.label }}, as it would be made. Every episode gets its own still and values.</p>
          </template>
        </template>

        <template v-else>
        <!-- Preview Poster -->
        <div class="preview-poster">
          <div v-if="previewLoading" class="preview-loading">Rendering...</div>
          <img
            v-else-if="previewImage"
            :src="previewImage"
            :alt="currentPreviewMovie.title"
          />
          <div v-else-if="!selectedTemplate" class="preview-loading">Select a template to preview</div>
          <div v-else class="preview-loading">Waiting for preview...</div>
        </div>

        <!-- Thumb art preview (Send thumb art ticked) -->
        <div v-if="thumbAvailable && sendThumbArt && selectedTargets.size > 0 && selectedTemplate" class="preview-thumb-block">
          <p class="preview-thumb-label">Thumb art</p>
          <div class="preview-thumb">
            <div v-if="thumbPreviewLoading" class="preview-loading">Rendering...</div>
            <img v-else-if="thumbPreviewImage" :src="thumbPreviewImage" :alt="`${currentPreviewMovie.title} thumb art`" />
            <div v-else-if="thumbPreviewError" class="preview-loading">{{ thumbPreviewError }}</div>
          </div>
        </div>

        <!-- Season Navigation - Below Poster -->
        <div v-if="includeSeasons && currentSeasons.length > 0" class="season-nav-inline">
          <button
            class="season-arrow-btn"
            @click="prevSeason"
            :disabled="currentSeasonIndex === 0"
          >
            ←
          </button>
          <span class="season-label">
            {{ currentSeason?.title || `Season ${currentSeasonIndex + 1}` }}
          </span>
          <button
            class="season-arrow-btn"
            @click="nextSeason"
            :disabled="currentSeasonIndex === currentSeasons.length - 1"
          >
            →
          </button>
        </div>

        <!-- Hints -->
        <div v-if="!selectedTemplate || !selectedPreset" class="preview-hints">
          <p v-if="!selectedTemplate" class="preview-hint">Select a template to preview</p>
          <p v-else-if="!selectedPreset" class="preview-hint">No design yet: the preview uses the poster defaults and a textless poster where there is one</p>
        </div>
        </template>

        <!-- Show Navigation -->
        <div v-if="selectedShowsList.length > 1" class="preview-nav-section">
          <div class="preview-nav">
            <button
              class="nav-btn"
              @click="prevPreview"
              :disabled="previewIndex === 0"
            >
              ← Prev
            </button>
            <span class="nav-counter">{{ previewIndex + 1 }} / {{ selectedShowsList.length }}</span>
            <button
              class="nav-btn"
              @click="nextPreview"
              :disabled="previewIndex === selectedShowsList.length - 1"
            >
              Next →
            </button>
          </div>
        </div>

        <!-- Movie List -->
        <div v-if="selectedShowsList.length > 1" class="preview-list">
          <h4>Selected TV Shows ({{ selectedShowsList.length }})</h4>
          <div class="movie-list-scroll">
            <button
              v-for="(movie, index) in selectedShowsList"
              :key="movie.key"
              :class="['movie-list-item', { active: index === previewIndex }]"
              @click="goToPreview(index)"
            >
              <span class="list-item-number">{{ index + 1 }}</span>
              <span class="list-item-title">{{ movie.title }}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
    <BatchActionBar
      :count="selectedShows.size"
      :total="moviesWithPosters.length"
      noun="TV shows"
      :mode="batchMode"
      :preset-name="barPresetName"
      :can-process="!(selectedShows.size === 0 || !selectedTemplate || !selectedPreset || (!sendToPlex && !saveLocally && selectedTargets.size === 0) || processing)"
      :processing="barProcessing"
      :progress="barProgress"
      :import-summary="mediuxRef?.shortLine"
      :can-import="!!mediuxRef?.canRun"
      :has-results="!!mediuxRef?.hasResults"
      @process="onBarProcess"
      @guide="mediuxRef?.openGuide()"
      @select-all="selectAll"
      @clear="deselectAll"
      @settings="scrollToControls"
    />

  </div>

</template>

<style scoped>
.batch-edit-view {
  padding: 0;
  max-width: 100%;
}

.controls-panel {
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  padding: 1.5rem;
  margin-bottom: 1.5rem;
  border: 1px solid var(--border, #2a2f3e);
}

/* Batch Results Panel */
.batch-mode { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 4px 0 18px; max-width: 900px; }
.batch-mode button {
  display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 10px 14px;
  border-radius: 8px; border: 1px solid var(--border); background: transparent; color: var(--text-primary);
  font: inherit; font-weight: 600; text-align: left; cursor: pointer;
}
.batch-mode button small { font-weight: 400; font-size: var(--fs-small); color: var(--text-secondary); }
.batch-mode button:hover { border-color: var(--text-secondary); }
.batch-mode button.on { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); }
@media (max-width: 720px) { .batch-mode { grid-template-columns: 1fr; } }
.selection-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.5rem;
  margin-bottom: 1rem;
}

.actions-row {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.actions-row > :last-child {
  align-self: flex-end;
}

.mode-note {
  margin: 0;
  font-size: var(--fs-meta);
  color: var(--muted);
}

.checkboxes {
  display: flex;
  gap: 1.5rem;
  align-items: center;
}

.progress-bar {
  width: 100%;
  height: 6px;
  background: var(--border, #2a2f3e);
  border-radius: 3px;
  overflow: hidden;
  margin-top: 1rem;
}

.progress-fill {
  height: 100%;
  background: var(--accent, #3dd6b7);
  transition: width 0.3s ease;
}

.movie-controls {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  margin-bottom: 1.5rem;
  padding: 1rem;
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  border: 1px solid var(--border, #2a2f3e);
}

.filter-row {
  display: flex;
  gap: 0.75rem;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
}

.filter-groups {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  align-items: center;
}

.btn-small {
  padding: 0.5rem 1rem;
  background: var(--surface-alt, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-small:hover {
  background: var(--accent, #3dd6b7);
  color: var(--accent-contrast);
  border-color: var(--accent, #3dd6b7);
}

.limit-control {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.sort-control {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.sort-control label {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  font-weight: 500;
  white-space: nowrap;
}

.server-view-control {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.server-view-control label {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  font-weight: 500;
  white-space: nowrap;
}

.selection-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
}

.selection-row.template-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem;
  align-items: end;
}

.selection-summary {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.selection-summary h3 {
  margin: 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-lead);
}

.selection-actions {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.limit-control label {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  font-weight: 500;
  white-space: nowrap;
}

.limit-notice {
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-body);
  font-weight: 500;
  margin-left: 0.5rem;
}

.filter-select {
  padding: 0.6rem 1rem;
  background: var(--input-bg, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  font-size: var(--fs-body);
  min-width: 150px;
}

.filter-select:focus {
  outline: none;
  border-color: var(--accent, #3dd6b7);
}

.filter-input {
  padding: 0.6rem 1rem;
  background: var(--input-bg, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  font-size: var(--fs-body);
  min-width: 260px;
  flex: 1;
}

.filter-input:focus {
  outline: none;
  border-color: var(--accent, #3dd6b7);
}

.loading,
.error {
  padding: 2rem;
  text-align: center;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-title);
}

.error {
  color: #ff6b6b;
}

.content-area {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1.5rem;
}
.content-area:has(> .preview-sidebar) { grid-template-columns: minmax(0, 1fr) 300px; }

.grid-container {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}

.movie-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 1rem;
}

.pagination-controls {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 1rem;
  padding: 1rem;
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  border: 1px solid var(--border, #2a2f3e);
}

.page-btn {
  padding: 0.6rem 1.2rem;
  background: var(--accent, #3dd6b7);
  color: var(--accent-contrast);
  border: none;
  border-radius: 6px;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  min-width: 100px;
}

.page-btn:hover:not(:disabled) {
  background: #2bc4a3;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(61, 214, 183, 0.3);
}

.page-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
  transform: none;
}

.page-info {
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 500;
  min-width: 120px;
  text-align: center;
}

.preview-sidebar {
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  padding: 1.5rem;
  border: 1px solid var(--border, #2a2f3e);
  position: sticky;
  top: 1.5rem;
  height: fit-content;
}

.preview-sidebar h3 {
  margin: 0 0 1rem 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-title);
}

/* Preview header with title and year */
.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 1rem;
  margin-bottom: 0.75rem;
}

.preview-title {
  margin: 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-lead);
  font-weight: 600;
  flex: 1;
}

.preview-year {
  margin: 0;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  white-space: nowrap;
}

.preview-thumb-block {
  margin-top: 0.75rem;
}

.preview-thumb-label {
  margin: 0 0 0.35rem;
  font-size: var(--text-sm, 0.85rem);
  color: var(--text-secondary, #9aa4b2);
}

.preview-thumb {
  aspect-ratio: 16/9;
  overflow: hidden;
  background: var(--surface-alt, #242933);
  border-radius: 6px;
  position: relative;
}

.tc-msg {
  width: 85%;
  text-align: center;
}

.tc-label {
  margin-top: 0.4rem;
}

.preview-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.preview-poster {
  aspect-ratio: 2/3;
  overflow: hidden;
  background: var(--surface-alt, #242933);
  border-radius: 6px;
  position: relative;
}

.preview-poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.preview-loading {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
}

/* Season navigation inline below poster */
.season-nav-inline {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 1rem;
  margin-top: 0.75rem;
  padding: 0.5rem;
}

.season-arrow-btn {
  background: transparent;
  border: none;
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-page);
  cursor: pointer;
  padding: 0.25rem 0.5rem;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  line-height: 1;
}

.season-arrow-btn:hover:not(:disabled) {
  color: #2bc4a3;
  transform: scale(1.2);
}

.season-arrow-btn:disabled {
  color: rgba(170, 170, 170, 0.3);
  cursor: not-allowed;
  transform: none;
}

.season-label {
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 500;
  text-align: center;
  min-width: 120px;
}

/* Hints section */
.preview-hints {
  margin-top: 0.75rem;
}

.preview-hint {
  margin: 0.5rem 0 0 0;
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-body);
  font-style: italic;
}

.movie-card {
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  background: var(--surface, #1a1f2e);
  border: 2px solid transparent;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.movie-card:hover {
  border-color: rgba(61, 214, 183, 0.3);
  transform: translateY(-4px);
}

.movie-card.selected {
  border-color: var(--accent, #3dd6b7);
}

.checkbox-overlay {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 10;
}

.movie-checkbox {
  cursor: pointer;
  width: 20px;
  height: 20px;
  accent-color: var(--accent, #3dd6b7);
}

.poster {
  aspect-ratio: 2/3;
  overflow: hidden;
  background: var(--surface-alt, #242933);
}

.poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.movie-info {
  padding: 0.75rem;
}

.title {
  margin: 0 0 0.25rem 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.year {
  margin: 0;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
}

.meta {
  margin: 0;
  color: var(--text-secondary, #999);
  font-size: var(--fs-small);
  line-height: 1.3;
}

.status-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: 999px;
  font-size: var(--fs-meta);
  font-weight: 600;
  color: #dce6ff;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.08);
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pill-template {
  background: rgba(91, 141, 238, 0.14);
  border-color: rgba(91, 141, 238, 0.3);
  color: #a8c3ff;
}

.pill-sent {
  background: rgba(61, 214, 183, 0.16);
  border-color: rgba(61, 214, 183, 0.35);
  color: #9bf2df;
}

.pill-unsent {
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(255, 255, 255, 0.08);
  color: #c8d0e0;
}

.pill-saved {
  background: rgba(255, 193, 7, 0.14);
  border-color: rgba(255, 193, 7, 0.35);
  color: #ffe28a;
}

.pill-unsaved {
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(255, 255, 255, 0.08);
  color: #c8d0e0;
}

/* Disabled select styling */
.disabled-select {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Label selector */
.label-selector {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.75rem;
  background: var(--surface-alt, #242933);
  border-radius: 6px;
  border: 1px solid var(--border, #2a2f3e);
  flex: 1;
}

.send-targets-group {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 1.25rem;
  row-gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: var(--surface-alt, #242933);
  border-radius: 6px;
  border: 1px solid var(--border, #2a2f3e);
  border-left: 3px solid var(--accent, #3dd6b7);
}

.targets-label {
  color: var(--text-primary, #fff);
  font-weight: 500;
  font-size: var(--fs-body);
}

.label-selector-title {
  color: var(--text-primary, #fff);
  font-weight: 500;
  font-size: var(--fs-body);
  margin: 0;
}

/* Preview navigation section wrapper */
.preview-nav-section {
  margin-top: 1rem;
  padding-top: 1rem;
  border-top: 1px solid var(--border, #2a2f3e);
}

/* Preview navigation */
.preview-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.5rem 0.75rem;
  background: transparent;
  border-radius: 6px;
  border: 1px solid rgba(61, 214, 183, 0.25);
}

.nav-btn {
  padding: 0.4rem 0.9rem;
  background: rgba(61, 214, 183, 0.1);
  color: var(--accent, #3dd6b7);
  border: 1px solid rgba(61, 214, 183, 0.3);
  border-radius: 4px;
  font-size: var(--fs-body);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.nav-btn:hover:not(:disabled) {
  background: rgba(61, 214, 183, 0.2);
  border-color: rgba(61, 214, 183, 0.5);
  transform: translateY(-1px);
}

.nav-btn:disabled {
  opacity: 0.25;
  cursor: not-allowed;
  transform: none;
}

.nav-counter {
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 500;
  min-width: 80px;
  text-align: center;
}

/* Preview movie list */
.preview-list {
  margin-top: 1rem;
  border-top: 1px solid var(--border, #2a2f3e);
  padding-top: 1rem;
}

.preview-list h4 {
  margin: 0 0 0.75rem 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 600;
}

.movie-list-scroll {
  max-height: 300px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.movie-list-scroll::-webkit-scrollbar {
  width: 6px;
}

.movie-list-scroll::-webkit-scrollbar-track {
  background: var(--surface-alt, #242933);
  border-radius: 3px;
}

.movie-list-scroll::-webkit-scrollbar-thumb {
  background: var(--border, #2a2f3e);
  border-radius: 3px;
}

.movie-list-scroll::-webkit-scrollbar-thumb:hover {
  background: var(--accent, #3dd6b7);
}

.movie-list-item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 4px;
  cursor: pointer;
  text-align: left;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
}

.movie-list-item:hover {
  background: rgba(61, 214, 183, 0.08);
  border-color: rgba(61, 214, 183, 0.2);
  color: var(--text-primary, #fff);
}

.movie-list-item.active {
  background: rgba(61, 214, 183, 0.15);
  border-color: rgba(61, 214, 183, 0.4);
  color: var(--accent, #3dd6b7);
  font-weight: 600;
}

.list-item-number {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 24px;
  background: var(--surface-alt, #242933);
  border-radius: 4px;
  font-size: var(--fs-meta);
  font-weight: 700;
  flex-shrink: 0;
}

.movie-list-item.active .list-item-number {
  background: var(--accent, #3dd6b7);
  color: var(--accent-contrast);
}

.list-item-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Mobile responsive styles */
@media (max-width: 1200px) {
  .content-area,
  .content-area:has(> .preview-sidebar) {
    grid-template-columns: minmax(0, 1fr);
  }

  .preview-sidebar {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    top: auto;
    max-height: 50vh;
    overflow-y: auto;
    border-radius: 12px 12px 0 0;
    z-index: 50;
    box-shadow: 0 -4px 24px rgba(0, 0, 0, 0.4);
  }
}

@media (max-width: 900px) {
  .batch-edit-view {
    padding: 0;
  }

  .controls-panel {
    padding: 1rem;
    margin-bottom: 1rem;
  }

  .selection-row.template-row {
    grid-template-columns: 1fr;
    gap: 0.75rem;
  }

  .actions-row {
    gap: 0.75rem;
  }

  .checkboxes {
    flex-wrap: wrap;
    gap: 1rem;
  }

  .label-selector {
    width: 100%;
  }

  .movie-controls {
    padding: 0.75rem;
    margin-bottom: 1rem;
  }

  .filter-row {
    flex-direction: column;
    gap: 0.75rem;
  }

  .filter-groups {
    width: 100%;
    gap: 0.5rem;
  }

  .limit-control,
  .sort-control {
    flex: 1;
    min-width: 45%;
  }

  .filter-select {
    width: 100%;
    min-width: auto;
    padding: 0.5rem 0.75rem;
    font-size: var(--fs-body);
  }

  .filter-input {
    width: 100%;
    min-width: auto;
  }

  .selection-summary h3 {
    font-size: var(--fs-body);
  }

  .selection-actions {
    gap: 0.5rem;
  }

  .btn-small {
    padding: 0.4rem 0.8rem;
    font-size: var(--fs-body);
  }

  .movie-grid {
    grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
    gap: 0.75rem;
  }

  .movie-info {
    padding: 0.5rem;
  }

  .title {
    font-size: var(--fs-small);
  }

  .year {
    font-size: var(--fs-meta);
  }

  .pill {
    font-size: var(--fs-caption);
    padding: 2px 6px;
  }

  .pagination-controls {
    padding: 0.75rem;
    gap: 0.5rem;
  }

  .page-btn {
    padding: 0.5rem 0.8rem;
    font-size: var(--fs-body);
    min-width: 80px;
  }

  .page-info {
    font-size: var(--fs-body);
    min-width: 100px;
  }

  .preview-sidebar {
    padding: 1rem;
    max-height: 40vh;
  }
}

@media (max-width: 600px) {
  .batch-edit-view {
    padding: 0.75rem;
  }

  .controls-panel {
    padding: 0.75rem;
  }

  .movie-controls {
    padding: 0.5rem;
    gap: 0.5rem;
  }

  .limit-control,
  .sort-control {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.25rem;
    min-width: 100%;
  }

  .limit-control label,
  .sort-control label {
    font-size: var(--fs-small);
  }

  .filter-select {
    width: 100%;
  }

  .selection-row {
    flex-direction: column;
    align-items: stretch;
    gap: 0.5rem;
  }

  .selection-summary {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.25rem;
  }

  .selection-actions {
    width: 100%;
    justify-content: stretch;
  }

  .btn-small {
    flex: 1;
  }

  .movie-grid {
    grid-template-columns: repeat(auto-fill, minmax(100px, 1fr));
    gap: 0.5rem;
  }

  .movie-card:hover {
    transform: none;
  }

  .movie-info {
    padding: 0.4rem;
  }

  .title {
    font-size: var(--fs-meta);
  }

  .year {
    font-size: var(--fs-caption);
  }

  .status-row {
    gap: 4px;
    margin-top: 4px;
  }

  .pill {
    font-size: var(--fs-caption);
    padding: 2px 4px;
  }

  .preview-sidebar {
    padding: 0.75rem;
    max-height: 35vh;
  }

  .preview-sidebar h3 {
    font-size: var(--fs-lead);
    margin-bottom: 0.5rem;
  }

  .preview-nav {
    padding: 0.4rem;
  }

  .nav-btn {
    padding: 0.4rem 0.6rem;
    font-size: var(--fs-small);
  }

  .nav-counter {
    font-size: var(--fs-small);
  }

  .season-nav-inline {
    gap: 0.5rem;
    padding: 0.4rem;
  }

  .season-label {
    font-size: var(--fs-small);
    min-width: 100px;
  }

}

.mobile-filters-toggle {
  display: none;
}

@media (max-width: 600px) {
  .mobile-filters-toggle {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.04);
    color: var(--text-primary, #eef);
    font-size: var(--fs-body);
    font-weight: 600;
    cursor: pointer;
  }

  .mobile-filters-summary {
    flex: 1;
    text-align: right;
    font-size: var(--fs-meta);
    font-weight: 400;
    color: var(--text-secondary, #9aa);
  }

  .filter-groups:not(.mobile-open) {
    display: none;
  }
}

/* v1.9.110: compact top. Search first, filters on one row, a normal-width preset box. */
@media (min-width: 769px) {
  .filter-row { align-items: center; justify-content: flex-start; }
  .filter-row > .filter-input { order: -1; flex: 1 1 220px; min-width: 200px; padding: 0.5rem 0.8rem; }
  .filter-groups { gap: 0.5rem; }
  .limit-control > label, .sort-control > label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

}

@media (max-width: 1200px) {
  .batch-edit-view:has(.batch-bar) { padding-bottom: 90px; }
  .batch-edit-view:has(.batch-bar) .preview-sidebar { bottom: 76px; max-height: calc(50vh - 76px); }
}
@media (max-width: 600px) {
  .batch-edit-view:has(.batch-bar) { padding-bottom: 130px; }
  .batch-edit-view:has(.batch-bar) .preview-sidebar { bottom: 112px; max-height: calc(50vh - 112px); }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .limit-notice { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .season-arrow-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .season-arrow-btn:hover:not(:disabled) { color: color-mix(in srgb, #2bc4a3 55%, black); }
:root[data-theme='light'] .preview-hint { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .pill { color: var(--text-primary); }
:root[data-theme='light'] .pill-template { color: var(--text-secondary); }
:root[data-theme='light'] .pill-sent { color: var(--text-primary); }
:root[data-theme='light'] .pill-unsent { color: var(--text-primary); }
:root[data-theme='light'] .pill-saved { color: color-mix(in srgb, #ffe28a 55%, black); }
:root[data-theme='light'] .pill-unsaved { color: var(--text-primary); }
:root[data-theme='light'] .nav-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .movie-list-item.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .page-btn { color: var(--accent-contrast); }
</style>

