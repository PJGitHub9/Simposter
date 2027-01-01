<script setup lang="ts">
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { useReloadAfterScan } from '@/composables/useReloadAfterScan'
import { nextTick, computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MovieGrid from '../components/movies/MovieGrid.vue'
import MoreMenu from '../components/common/MoreMenu.vue'
import LibraryList from '../components/common/LibraryList.vue'
import LibraryHeader from '../components/library/LibraryHeader.vue'
import LibraryToolbar from '../components/library/LibraryToolbar.vue'
import SelectionBar from '../components/library/SelectionBar.vue'
import SendPreviewDialog from '../components/library/SendPreviewDialog.vue'
import { saveView, savedView, useLibraryBrowser, type ChipKey } from '../components/library/useLibraryBrowser'
import UiButton from '../components/ui/UiButton.vue'
import EmptyState from '../components/ui/EmptyState.vue'
import { listShowOptions } from '../components/common/libraryListTypes'
import { titleToOpen } from '@/stores/ui'
import LetterBar from '@/components/library/LetterBar.vue'
import { TILE_PX, tileSize, useSelectKey } from '@/composables/useLibraryKeys'
import TitleWindow from '../components/title/TitleWindow.vue'
import { useSettingsStore } from '../stores/settings'
import { useTvShows } from '../composables/useTvShows'
import { useLibraryGroupPreference } from '../composables/useLibraryGroupPreference'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import { MODE_FILTER_OPTIONS, matchesModeFilter } from '@/services/posterModes'

type TvShow = {
  key: string
  title: string
  year?: number | string
  addedAt?: number
  poster?: string | null
  mediaType?: 'movie' | 'tv-show'
  tmdb_id?: number
  tvdb_id?: number
  edition?: string | null
  server_id?: string | null
  also_on?: string[] | null
  other_servers?: { server_id: string; rating_key: string }[] | null
  poster_mode?: string | null
  poster_mode_reason?: string | null
  poster_following?: { creator: string; overlays: boolean } | null
  poster_mode_warning?: string | null
}

// Simple module-level caches so navigating away/back does not refetch everything
const { tvShows: tvShowsCache, tvShowsLoaded: tvShowsLoadedFlag, setTvShowPoster } = useTvShows()
const posterCacheStore = ref<Record<string, string | null>>({})
const labelCacheStore = ref<Record<string, string[]>>({})
const posterInFlight = new Set<string>()
const labelInFlight = new Set<string>()
const tvShowsLoaded = tvShowsLoadedFlag
const route = useRoute()
const currentLibrary = computed(() => (route.query.library as string) || 'default')
// Phase 8a -- see MoviesView.vue's identical computed for the full reasoning.
const currentServer = computed(() => (route.query.server as string) || '')
// Labels are a Plex-only concept (Quirk #59/#93) -- see MoviesView.vue's
// identical computed for the full reasoning.
const currentGroupHasPlex = computed(() => {
  if (!currentServer.value || currentServer.value === 'plex-1') return true
  const group = (settings.libraryGroups.value || []).find(g =>
    (g.members || []).some(m => m.serverId === currentServer.value && m.libraryId === currentLibrary.value)
  )
  return !!group?.members?.some(m => m.serverId === 'plex-1')
})
const libraryGroupPref = useLibraryGroupPreference('tv')
async function onPreferredServerChange(serverId: string) {
  if (!currentLibrary.value || currentLibrary.value === 'default') return
  const ok = await libraryGroupPref.setPreferred(currentLibrary.value, serverId)
  if (ok) await fetchTvShows()
}
const POSTER_CACHE_KEY = computed(() => `simposter-tv-poster-cache-${currentLibrary.value}`)
const LABELS_CACHE_KEY = computed(() => `simposter-tv-labels-cache-${currentLibrary.value}`)
const TVSHOWS_CACHE_KEY = computed(() => `simposter-tv-shows-cache-${currentLibrary.value}`)
const CACHE_VERSION_KEY = 'simposter-tv-cache-version'
const CURRENT_CACHE_VERSION = '1' // Increment this to invalidate all caches

const loadPosterCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    // Check cache version - clear if outdated
    const cachedVersion = sessionStorage.getItem(CACHE_VERSION_KEY)
    if (cachedVersion !== CURRENT_CACHE_VERSION) {
      clearAllCaches()
      sessionStorage.setItem(CACHE_VERSION_KEY, CURRENT_CACHE_VERSION)
      return
    }

    const raw = sessionStorage.getItem(POSTER_CACHE_KEY.value)
    if (raw) {
      posterCacheStore.value = JSON.parse(raw)
    }
  } catch {
    /* ignore */
  }
}

const savePosterCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(POSTER_CACHE_KEY.value, JSON.stringify(posterCacheStore.value))
  } catch {
    /* ignore */
  }
}

const loadLabelCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem(LABELS_CACHE_KEY.value)
    if (raw) {
      labelCacheStore.value = JSON.parse(raw)
    }
  } catch {
    /* ignore */
  }
}

const saveLabelCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(LABELS_CACHE_KEY.value, JSON.stringify(labelCacheStore.value))
  } catch {
    /* ignore */
  }
}

const loadTvShowsCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem(TVSHOWS_CACHE_KEY.value)
    if (raw) {
      const cached = JSON.parse(raw)
      // Only use cache if it actually has TV shows
      if (cached && cached.length > 0) {
        // STRICT validation: only show TV shows from current library
        const currentLib = currentLibrary.value || 'default'
        const validCached = cached.filter((show: any) => {
          const cachedLib = String(show.library_id || 'default')
          // STRICT: library IDs must match exactly
          return cachedLib === currentLib
        })
        if (validCached.length > 0) {
          tvShowsCache.value = validCached
        } else {
          // No valid shows for this library, clear the cache
          tvShowsCache.value = []
        }
        // Don't set tvShowsLoaded here - let onMounted decide whether to fetch fresh
      }
    }
  } catch {
    /* ignore */
  }
}

const saveTvShowsCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(TVSHOWS_CACHE_KEY.value, JSON.stringify(tvShowsCache.value))
  } catch {
    /* ignore */
  }
}

const clearAllCaches = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.removeItem(POSTER_CACHE_KEY.value)
    sessionStorage.removeItem(LABELS_CACHE_KEY.value)
    sessionStorage.removeItem(TVSHOWS_CACHE_KEY.value)
    posterCacheStore.value = {}
    labelCacheStore.value = {}
    tvShowsCache.value = []
    tvShowsLoaded.value = false
  } catch {
    /* ignore */
  }
}

const refreshData = async () => {
  clearAllCaches()
  sessionStorage.setItem(CACHE_VERSION_KEY, CURRENT_CACHE_VERSION)
  tvShows.value = []
  await fetchTvShows()
  await fetchPosters(paged.value)
  await fetchLabels(paged.value)
  await browser.loadRows()
}

const forcePosterRefresh = async () => {
  if (forceRefreshingPosters.value || loading.value) return
  forceRefreshingPosters.value = true
  try {
    // Force refresh posters from Plex and get updated URLs
    const currentShows = paged.value
    const results = await Promise.all(
      currentShows.map(async (s) => {
        try {
          // Force refresh the poster file from Plex and get the new URL with timestamp
          const posterMetaUrl = `${apiBase}/api/tv-show/${s.key}/poster?meta=1&force_refresh=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
          const posterRes = await fetch(posterMetaUrl)
          if (posterRes.ok) {
            const data = await posterRes.json()
            const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
            return { key: s.key, url }
          }
          return { key: s.key, url: null }
        } catch (e) {
          console.warn(`Failed to refresh poster for ${s.title}:`, e)
          return { key: s.key, url: null }
        }
      })
    )

    // Update poster cache with new URLs (with updated timestamps)
    results.forEach((r) => {
      posterCache.value[r.key] = r.url
      setTvShowPoster(r.key, r.url)
    })
    savePosterCache()
  } catch (e) {
    console.error('Force poster refresh failed:', e)
  } finally {
    forceRefreshingPosters.value = false
  }
}

// NOTE: Initial cache load moved to onMounted to ensure route is ready
// Reload caches when library changes
watch(currentLibrary, () => {
  // Clear display AND cache immediately to prevent showing wrong library's shows
  loading.value = true
  tvShows.value = []
  tvShowsCache.value = []
  tvShowsLoaded.value = false
  clearAllCaches()
  loadPosterCache()
  loadLabelCache()
  // Don't load TV shows cache - force fresh fetch from API
  fetchTvShows().then(() => {
    fetchPosters(paged.value)
    fetchLabels(paged.value)
  })
  libraryGroupPref.load(currentLibrary.value !== 'default' ? currentLibrary.value : '')
})

const props = defineProps<{
  search?: string
}>()

const emit = defineEmits<{
  (e: 'select', tvShow: TvShow): void
}>()

const tvShows = ref<TvShow[]>(tvShowsCache.value)
const loading = ref(false)
const error = ref<string | null>(null)

const apiBase = getApiBase()
const settings = useSettingsStore()

const pageSize = computed(() => settings.posterDensity.value || 20)

// Parse defaultSort from settings (format: "field-order" like "title-asc" or "added-desc")
const getDefaultSort = () => {
  const defaultSort = settings.defaultSort?.value || 'title-asc'
  const [field, order] = defaultSort.split('-')

  // Map "added" to "addedAt" for internal use
  const sortField = field === 'added' ? 'addedAt' : field

  return {
    sortBy: sortField as 'title' | 'year' | 'addedAt',
    sortOrder: order as 'asc' | 'desc'
  }
}

// Initialize from URL query parameters (route already declared on line 27)
const router = useRouter()
const page = ref(Number(route.query.page) || 1)

// Use URL query parameters if present, otherwise use settings default
const defaultSortSettings = getDefaultSort()
const sortBy = ref<'title' | 'year' | 'addedAt'>((route.query.sortBy as any) || defaultSortSettings.sortBy)
const sortOrder = ref<'asc' | 'desc'>((route.query.sortOrder as any) || defaultSortSettings.sortOrder)

const filterLabel = ref<string>((route.query.label as string) || '')

const posterCache = posterCacheStore
const labelCache = labelCacheStore
const forceRefreshingPosters = ref(false)

// Get all unique labels from cache
const allLabels = computed(() => {
  const labels = new Set<string>()
  Object.values(labelCache.value).forEach(showLabels => {
    if (Array.isArray(showLabels)) {
      showLabels.forEach(label => labels.add(label))
    }
  })
  return Array.from(labels).sort()
})

const filterCached = ref(false)
const filterMode = ref<string>('')

// Posters (the grid) or List (pr-116 edits): one row per title with its poster
// source, overlays, plan, follows and title cards. Kept for every library page.
const viewMode = ref<'grid' | 'list'>(route.query.view === 'list' ? 'list' : savedView())

// Status chips, list-only filters, ticked titles and their actions.
const browser = useLibraryBrowser({
  all: tvShows,
  isTv: true,
  serverId: currentServer,
  libraryId: currentLibrary,
  onPlans: (plans) => onPlansChanged(plans),
})
watch(browser.routeView, (v) => { if (v) viewMode.value = v })
const LIST_SHOW = listShowOptions(true)

// The search names nothing here: the list under the search box covers every library.
const notHere = computed(() => {
  const term = (props.search || '').trim().toLowerCase()
  return !!term && !tvShows.value.some(m => m.title.toLowerCase().includes(term))
})
const filtered = computed(() => {
  const term = (props.search || '').trim().toLowerCase()
  let result = tvShows.value

  // Filter by search term
  if (term) {
    result = result.filter((s) => s.title.toLowerCase().includes(term))
  }

  // Filter by label
  if (filterLabel.value) {
    result = result.filter(s => {
      const labels = labelCache.value[s.key] || []
      return labels.includes(filterLabel.value)
    })
  }

  // Filter by cached poster
  if (filterCached.value) {
    result = result.filter(s => cachedKeys.value.has(s.key))
  }

  // Filter by poster mode
  if (filterMode.value) {
    result = result.filter(s => matchesModeFilter(s, filterMode.value))
  }

  return result.filter(browser.matches)
})

const sorted = computed(() => {
  const list = [...filtered.value]
  const multiplier = sortOrder.value === 'asc' ? 1 : -1

  if (sortBy.value === 'title') {
    list.sort((a, b) => multiplier * compareTitles(a.title, b.title))
  } else if (sortBy.value === 'year') {
    list.sort((a, b) => multiplier * ((Number(a.year) || 0) - (Number(b.year) || 0)))
  } else if (sortBy.value === 'addedAt') {
    list.sort((a, b) => multiplier * ((a.addedAt || 0) - (b.addedAt || 0)))
  }
  return list
})

const totalPages = computed(() => Math.max(1, Math.ceil(sorted.value.length / pageSize.value)))

// A plan changed: the plan filter and the grid go by it too.
function onPlansChanged(plans: Record<string, { mode: string; reason: string }>) {
  for (const s of tvShows.value) {
    const p = plans[s.key]
    if (!p || (s.poster_mode === p.mode && s.poster_mode_reason === p.reason)) continue
    s.poster_mode = p.mode
    s.poster_mode_reason = p.reason
    if (p.reason === 'manual') s.poster_mode_warning = ''
  }
}

const listItems = computed(() => sorted.value.map((s) => ({ ...s, poster: posterCache.value[s.key] ?? s.poster ?? null })))

const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  const slice = sorted.value.slice(start, start + pageSize.value)
  return slice.map((s) => ({ ...s, poster: posterCache.value[s.key] ?? s.poster ?? null }))
})

watch(pageSize, () => {
  page.value = 1
})

watch(() => props.search, () => {
  page.value = 1
})

watch(filterMode, () => {
  page.value = 1
})

watch(() => filterLabel.value, () => {
  page.value = 1
})

watch([() => browser.chip.value, () => browser.recordFilter.value, () => browser.overlayFilter.value, filterCached], () => {
  page.value = 1
})

watch(filtered, (list) => {
  browser.keepOnly(list)
  if (page.value > totalPages.value) page.value = totalPages.value
})

watch(paged, (list) => {
  fetchPosters(list)
  fetchLabels(list)
})

// Only the newest fetchTvShows() call may apply its result (see MoviesView's
// fetchMovies: a bare /tv-shows load racing the ?library= load).
let tvShowsFetchSeq = 0
const fetchTvShows = async () => {
  const seq = ++tvShowsFetchSeq
  loading.value = true
  error.value = null
  try {
    // Always fetch to ensure we have the correct library's data
    const tvShowsParams = new URLSearchParams()
    if (currentLibrary.value) tvShowsParams.set('library_id', currentLibrary.value)
    if (currentServer.value) tvShowsParams.set('server_id', currentServer.value)
    const res = await fetch(`${apiBase}/api/tv-shows${tvShowsParams.toString() ? '?' + tvShowsParams.toString() : ''}`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = (await res.json()) as (TvShow & { labels?: string[] })[]
    if (seq !== tvShowsFetchSeq) return
    // Seed caches from server data when available
    data.forEach((s) => {
      if (s.poster && !(s.key in posterCacheStore.value)) {
        posterCacheStore.value[s.key] = s.poster
      }
      if (s.labels && !(s.key in labelCacheStore.value)) {
        labelCacheStore.value[s.key] = s.labels
      }
    })
    savePosterCache()
    saveLabelCache()

    tvShowsCache.value = data

    // IMPORTANT: Don't use hydratePostersFromSession() - it uses wrong cache key!
    // Instead, manually apply poster cache from our library-specific cache
    tvShowsCache.value.forEach((s: TvShow) => {
      if (s.key in posterCacheStore.value && posterCacheStore.value[s.key]) {
        s.poster = posterCacheStore.value[s.key]
      }
    })

    tvShowsLoaded.value = true
    saveTvShowsCache()
    tvShows.value = tvShowsCache.value
  } catch (err: unknown) {
    if (seq === tvShowsFetchSeq) error.value = err instanceof Error ? err.message : 'Failed to load TV shows'
  } finally {
    if (seq === tvShowsFetchSeq) loading.value = false
  }
}

const fetchPosters = async (list: TvShow[]) => {
  const missing = list.filter((s) => !(s.key in posterCache.value) && !posterInFlight.has(s.key))
  if (!missing.length) return
  missing.forEach((s) => posterInFlight.add(s.key))
  const results = await Promise.all(
    missing.map(async (s) => {
      try {
        const posterMetaUrl = `${apiBase}/api/tv-show/${s.key}/poster?meta=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
        const posterRes = await fetch(posterMetaUrl)
        if (posterRes.ok) {
          const data = await posterRes.json()
          const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
          return { key: s.key, url }
        }
        return { key: s.key, url: null }
      } catch {
        return { key: s.key, url: null }
      }
    })
  )
  results.forEach((r) => {
    posterCache.value[r.key] = r.url
    posterInFlight.delete(r.key)
    // Update global TV shows cache so search bar sees latest poster
    setTvShowPoster(r.key, r.url)
  })
  savePosterCache()
}

const fetchLabels = async (list: TvShow[]) => {
  const missing = list.filter((s) => !(s.key in labelCache.value) && !labelInFlight.has(s.key))
  if (!missing.length) return
  missing.forEach((s) => labelInFlight.add(s.key))
  const results = await Promise.all(
    missing.map(async (s) => {
      try {
        const labelsRes = await fetch(`${apiBase}/api/tv-show/${s.key}/labels${currentLibrary.value ? `?library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`)
        const labelsData = await labelsRes.json()
        return { key: s.key, labels: labelsData.labels || [] }
      } catch {
        return { key: s.key, labels: [] }
      }
    })
  )
  results.forEach((r) => {
    labelCache.value[r.key] = r.labels
    labelInFlight.delete(r.key)
  })
  saveLabelCache()
}

// Simposter v2 Phase 4: a card click opens the title window; its poster
// "Edit" opens the TV editor the usual way (App.vue), unchanged.
const windowShow = ref<(TvShow & Record<string, unknown>) | null>(null)
const handleSelect = (tvShow: TvShow) => {
  windowShow.value = { ...tvShow, mediaType: 'tv-show' as const }
}
const openShowEditor = () => {
  const show = windowShow.value
  windowShow.value = null
  if (show) emit('select', { ...show, fromTitle: true } as any)   // closing it comes back here
}
async function jumpTo(i: number) {
  page.value = Math.floor(i / pageSize.value) + 1
  await nextTick()
  const el = document.querySelectorAll<HTMLElement>('.main-pane .grid .card')[i % pageSize.value]
  el?.scrollIntoView({ block: 'center' })
  el?.focus({ preventScroll: true })
}
// Previous / next title, in the list as filtered and sorted.
const near = (by: number) => {
  const i = sorted.value.findIndex(m => String(m.key) === String(windowShow.value?.key))
  return i < 0 ? null : sorted.value[i + by] || null
}
const goTitle = (by: -1 | 1) => {
  const to = near(by)
  if (to) windowShow.value = { ...to, mediaType: 'tv-show' as const } as any
}
watch(titleToOpen, (t) => {
  if (t?.mediaType !== 'tv-show') return
  windowShow.value = t as any
  titleToOpen.value = null
}, { immediate: true })
const onWindowChanged = () => {
  const key = windowShow.value?.key
  if (key) handleRefreshPoster(key as string)
  browser.loadRows()
}

const nextPage = () => {
  if (page.value < totalPages.value) page.value += 1
}

const prevPage = () => {
  if (page.value > 1) page.value -= 1
}

const cachedKeys = ref<Set<string>>(new Set())

const fetchCachedKeys = async () => {
  try {
    const res = await fetch(`${apiBase}/api/render-cache/cached-keys`)
    if (res.ok) {
      const data = await res.json()
      cachedKeys.value = new Set(data.cached_keys || [])
    }
  } catch {
    /* non-critical */
  }
}

const handleRefreshPoster = async (ratingKey: string) => {
  try {
    const res = await fetch(`${apiBase}/api/tv-show/${ratingKey}/poster?meta=1&force_refresh=1`)
    if (!res.ok) return
    const data = await res.json()
    const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
    posterCache.value[ratingKey] = url
    setTvShowPoster(ratingKey, url)
    savePosterCache()
  } catch {
    /* ignore */
  }
}

// --- Toolbar and selection ----------------------------------------------------
const sortValue = computed(() => `${sortBy.value}:${sortOrder.value}`)
function setSort(v: string) {
  const [by, order] = v.split(':')
  sortBy.value = by as 'title' | 'year' | 'addedAt'
  sortOrder.value = order as 'asc' | 'desc'
  page.value = 1
}
function setView(v: 'grid' | 'list') {
  viewMode.value = v
  saveView(v)
  // Titles already ticked stay ticked in the Posters view.
  if (v === 'grid' && browser.picked.value.size) browser.selecting.value = true
}
const activeFilters = computed(() => [filterLabel.value, filterMode.value, browser.recordFilter.value,
  browser.overlayFilter.value, filterCached.value].filter(Boolean).length)
function clearFilters() {
  filterLabel.value = ''
  filterMode.value = ''
  browser.recordFilter.value = ''
  browser.overlayFilter.value = ''
  filterCached.value = false
}
const picking = computed(() => browser.selecting.value || browser.picked.value.size > 0)
function toggleSelect() {
  if (picking.value) browser.clearPicked()
  else browser.selecting.value = true
}
useSelectKey(toggleSelect, () => !windowShow.value)
const toggleCard = (key: string, shift: boolean) => browser.toggle(key, shift, sorted.value.map(i => i.key))
function onBulkDone() {
  const items = browser.preview.value?.items || []
  const keys = new Set(items.map(i => i.key))
  browser.afterSend(items)
  // New posters may be on the servers: fetch the ones on this page again.
  if (viewMode.value === 'grid') paged.value.filter(m => keys.has(m.key)).forEach(m => handleRefreshPoster(m.key))
}

// Sync URL query parameters with state
watch([page, sortBy, sortOrder, filterLabel], () => {
  // Everything else in the address stays: without `server` the page would show
  // (and save plans to) the Plex library with the same id.
  const query = { ...route.query }
  for (const k of ['page', 'sortBy', 'sortOrder', 'label']) delete query[k]

  if (page.value > 1) query.page = String(page.value)

  // Only add sort parameters if they differ from settings default
  const defaults = getDefaultSort()
  if (sortBy.value !== defaults.sortBy) query.sortBy = sortBy.value
  if (sortOrder.value !== defaults.sortOrder) query.sortOrder = sortOrder.value
  if (filterLabel.value) query.label = filterLabel.value

  // Update URL without triggering navigation
  router.replace({ query })
}, { deep: true })

// Watch for route query changes (browser back/forward buttons)
watch(() => route.query, (newQuery) => {
  const defaults = getDefaultSort()
  page.value = Number(newQuery.page) || 1
  sortBy.value = (newQuery.sortBy as any) || defaults.sortBy
  sortOrder.value = (newQuery.sortOrder as any) || defaults.sortOrder
  filterLabel.value = (newQuery.label as string) || ''
}, { deep: true })

useReloadAfterScan(() => !tvShows.value.length && !loading.value, () => fetchTvShows())

onMounted(async () => {
  // Load caches AFTER route is fully ready (prevents loading wrong library)
  loadPosterCache()
  loadLabelCache()
  loadTvShowsCache()

  if (!settings.loaded.value && !settings.loading.value) {
    await settings.load()
  }
  await fetchTvShows()

  // Deep-link: open editor directly if URL contains ?edit=<rating_key>
  const editKey = route.query.edit as string
  if (editKey && tvShows.value.length) {
    const item = tvShows.value.find(s => String(s.key) === String(editKey))
    if (item) {
      emit('select', item)
      return
    }
  }

  await fetchPosters(paged.value)
  await fetchLabels(paged.value)
  fetchCachedKeys()
  libraryGroupPref.load(currentLibrary.value !== 'default' ? currentLibrary.value : '')
})
</script>

<template>
  <div class="view">
    <LibraryHeader media-type="tv" :count="loading ? null : tvShows.length" noun="TV shows" noun-one="TV show" show-default />

    <LibraryToolbar
      :chips="browser.chips.value" :chip="browser.chip.value" :view="viewMode" :sort="sortValue"
      :selecting="picking" :active-filters="activeFilters"
      :named="browser.overlayFilter.value === 'missing' ? 'Should have overlays' : ''"
      @clear-named="browser.overlayFilter.value = ''"
      @update:chip="(v: ChipKey) => browser.chip.value = v" @update:view="setView" @update:sort="setSort"
      @toggle-select="toggleSelect" @clear-filters="clearFilters"
    >
      <template #filters>
          <label v-if="currentGroupHasPlex">
            Label
            <select v-model="filterLabel">
              <option value="">All labels</option>
              <option v-for="label in allLabels" :key="label" :value="label">{{ label }}</option>
            </select>
          </label>
          <label>
            Poster plan
            <select v-model="filterMode">
              <option v-for="opt in MODE_FILTER_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </label>
          <label>
            Poster on record
            <select v-model="browser.recordFilter.value">
              <option value="">Any</option>
              <optgroup label="Poster">
                <option v-for="opt in LIST_SHOW.filter(o => o.group === 'poster')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </optgroup>
              <optgroup label="Title cards">
                <option v-for="opt in LIST_SHOW.filter(o => o.group === 'cards')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </optgroup>
            </select>
          </label>
          <label>
            Overlays
            <select v-model="browser.overlayFilter.value">
              <option value="">Any</option>
              <option value="none">No overlays on any piece</option>
              <option value="missing">Should have overlays, has none</option>
              <optgroup v-if="browser.overlayPresets.value.length" label="Overlay design">
                <option v-for="p in browser.overlayPresets.value" :key="p.name" :value="`p:${p.name}`">{{ p.name }} ({{ p.n }})</option>
              </optgroup>
            </select>
          </label>
          <label class="check" title="Only titles Simposter has made a poster for (saved renders)">
            <input v-model="filterCached" type="checkbox" />
            Poster generated{{ filterCached && cachedKeys.size ? ` (${cachedKeys.size})` : '' }}
          </label>
          <label v-if="libraryGroupPref.hasChoice.value">
            Posters from
            <select :value="libraryGroupPref.preferredServerId.value" :disabled="libraryGroupPref.saving.value"
                    @change="onPreferredServerChange(($event.target as HTMLSelectElement).value)">
              <option v-for="opt in libraryGroupPref.options.value" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
            </select>
          </label>
      </template>
      <template #more>
        <MoreMenu>
          <div class="tile-size" role="group" aria-label="Poster size" @click.stop>
            <span>Poster size</span>
            <button v-for="(name, k) in { s: 'Small', m: 'Medium', l: 'Large' }" :key="k" type="button" :aria-pressed="tileSize === k" :class="{ on: tileSize === k }" @click="tileSize = k">{{ name }}</button>
          </div>
          <button type="button" class="more-item" :disabled="loading" @click="refreshData">
            {{ loading ? 'Refreshing…' : 'Reload list' }}
            <small>Clear this page's saved copy and load the list again</small>
          </button>
          <button type="button" class="more-item danger" :disabled="loading || forceRefreshingPosters" @click="forcePosterRefresh">
            {{ forceRefreshingPosters ? 'Re-downloading…' : 'Re-download posters on this page' }}
            <small>Fetch these poster images from the server again</small>
          </button>
        </MoreMenu>
      </template>
    </LibraryToolbar>

    <LetterBar v-if="viewMode === 'grid' && sortBy === 'title' && totalPages > 1" :items="sorted" @jump="jumpTo" />
    <p v-if="browser.rowsError.value" class="load-error" role="alert">
      {{ browser.rowsError.value }} <UiButton size="sm" @click="browser.loadRows()">Try again</UiButton>
    </p>
    <EmptyState v-if="error" title="Couldn't load TV shows" :message="error">
      <UiButton @click="fetchTvShows">Try again</UiButton>
    </EmptyState>
    <LoadingBlock v-else-if="loading" label="Loading TV shows" kind="posters" :style="{ '--tile': TILE_PX[tileSize] }" />
    <EmptyState v-else-if="!tvShows.length" title="No TV shows in this library yet" message="A library scan adds them. Run one from System, Tasks." />
    <p v-else-if="!sorted.length && browser.waitingForRows.value" class="load-note" role="status">Loading status…</p>
    <EmptyState v-else-if="!sorted.length && notHere" :title="`No &quot;${search!.trim()}&quot; in this library`" message="Titles in your other libraries are in the list under the search box." />
    <EmptyState v-else-if="!sorted.length" title="No titles match" message="Try another chip, clear the filters or the search." />
    <MovieGrid v-else-if="viewMode === 'grid'" :style="{ '--tile': TILE_PX[tileSize] }" :items="paged" :cachedKeys="cachedKeys" :isTV="true" hide-heading
               :selecting="picking" :picked="browser.picked.value" @toggle="toggleCard"
               @select="handleSelect" @refresh="handleRefreshPoster" @resend-done="handleRefreshPoster" />
    <LibraryList v-else :items="listItems" :isTv="true" :browser="browser" :order="sortValue" @select="handleSelect" />
    <TitleWindow v-if="windowShow" :key="String(windowShow.key)" :movie="windowShow as any" :prev="near(-1)" :next="near(1)" @go="goTitle" @close="windowShow = null" @changed="onWindowChanged" @edit-poster="openShowEditor" />
    <div v-if="viewMode === 'grid' && totalPages > 1" class="pager">
      <UiButton size="sm" @click="prevPage" :disabled="page === 1">Previous</UiButton>
      <span>Page {{ page }} of {{ totalPages }}</span>
      <UiButton size="sm" @click="nextPage" :disabled="page === totalPages">Next</UiButton>
    </div>
    <SelectionBar :browser="browser" :shown="sorted" />
    <SendPreviewDialog v-if="browser.preview.value" :request="browser.preview.value" :group-id="browser.groupId.value"
                       @close="browser.preview.value = null" @done="onBulkDone" />
  </div>
</template>

<style scoped>
.tile-size { display: flex; align-items: center; gap: 4px; padding: 6px 10px; font-size: var(--fs-small); color: var(--text-secondary); }
.tile-size span { margin-right: auto; }
.tile-size button { padding: 4px 8px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: none; color: var(--text-primary); font: inherit; font-size: var(--fs-meta); cursor: pointer; }
.tile-size button.on { border-color: var(--accent); font-weight: 600; }
.view { display: flex; flex-direction: column; gap: var(--space-4); }
.pager { display: flex; align-items: center; justify-content: center; gap: var(--space-3); font-size: var(--fs-small); color: var(--text-secondary); }
.load-note, .load-error { margin: 0 0 var(--space-3); font-size: var(--fs-small); color: var(--text-secondary); }
.load-error { color: var(--danger); }
</style>
