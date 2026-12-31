<script setup lang="ts">
import { useReloadAfterScan } from '@/composables/useReloadAfterScan'
import { nextTick, computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MovieGrid from '../components/movies/MovieGrid.vue'
import LoadingTiles from '../components/common/LoadingTiles.vue'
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
import { useMovies } from '../composables/useMovies'
import { useLibraryGroupPreference } from '../composables/useLibraryGroupPreference'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import { MODE_FILTER_OPTIONS, matchesModeFilter } from '@/services/posterModes'

type Movie = {
  key: string
  title: string
  year?: number | string
  addedAt?: number
  poster?: string | null
  mediaType?: 'movie' | 'tv-show'
  library_id?: string | number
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
const { movies: moviesCache, moviesLoaded: moviesLoadedFlag, setMoviePoster } = useMovies()
const posterCacheStore = ref<Record<string, string | null>>({})
const labelCacheStore = ref<Record<string, string[]>>({})
const posterInFlight = new Set<string>()
const labelInFlight = new Set<string>()
const moviesLoaded = moviesLoadedFlag
const route = useRoute()
const currentLibrary = computed(() => (route.query.library as string) || '')
// Phase 8a -- which server currentLibrary belongs to. Absent for every existing
// Plex-derived tab/URL (backend defaults to "plex-1"); set for a Jellyfin/Emby-only
// tab, see App.vue's resolveLibraryTarget().
const currentServer = computed(() => (route.query.server as string) || '')
// Labels are a Plex-only concept (Quirk #59/#93) -- "Filter by Label" is
// meaningless for a library with no Plex member at all. A plain Plex tab
// (currentServer empty/'plex-1') always has one by construction; a
// Jellyfin/Emby-only tab only does if its Library Group also links a Plex
// library (a merged group).
const currentGroupHasPlex = computed(() => {
  if (!currentServer.value || currentServer.value === 'plex-1') return true
  const group = (settings.libraryGroups.value || []).find(g =>
    (g.members || []).some(m => m.serverId === currentServer.value && m.libraryId === currentLibrary.value)
  )
  return !!group?.members?.some(m => m.serverId === 'plex-1')
})
const libraryGroupPref = useLibraryGroupPreference('movie')
async function onPreferredServerChange(serverId: string) {
  if (!currentLibrary.value) return
  const ok = await libraryGroupPref.setPreferred(currentLibrary.value, serverId)
  if (ok) await fetchMovies()
}
const POSTER_CACHE_KEY = computed(() => `simposter-poster-cache-${currentLibrary.value || 'all'}`)
const LABELS_CACHE_KEY = computed(() => `simposter-labels-cache-${currentLibrary.value || 'all'}`)
const MOVIES_CACHE_KEY = computed(() => `simposter-movies-cache-${currentLibrary.value || 'all'}`)
const CACHE_VERSION_KEY = 'simposter-cache-version'
const CURRENT_CACHE_VERSION = '2' // Increment this to invalidate all caches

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
  } catch (e) {
    console.warn('[MoviesView] Failed to load poster cache:', e)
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

const loadMoviesCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem(MOVIES_CACHE_KEY.value)
    if (raw) {
      const cached = JSON.parse(raw)
      // Only use cache if it actually has movies
      if (cached && cached.length > 0) {
        // STRICT validation: only show movies from current library
        const currentLib = currentLibrary.value || ''
        const validCached = cached.filter((m: any) => {
          const cachedLib = String(m.library_id || '')
          // STRICT: library IDs must match exactly
          return cachedLib === currentLib
        })
        if (validCached.length > 0) {
          moviesCache.value = validCached
        } else {
          // No valid movies for this library, clear the cache
          moviesCache.value = []
        }
        // Don't set moviesLoaded here - let onMounted decide whether to fetch fresh
      }
    }
  } catch (e) {
    console.warn('[MoviesView] loadMoviesCache - Error:', e)
  }
}

const saveMoviesCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(MOVIES_CACHE_KEY.value, JSON.stringify(moviesCache.value))
  } catch {
    /* ignore */
  }
}

const clearAllCaches = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.removeItem(POSTER_CACHE_KEY.value)
    sessionStorage.removeItem(LABELS_CACHE_KEY.value)
    sessionStorage.removeItem(MOVIES_CACHE_KEY.value)
    posterCacheStore.value = {}
    labelCacheStore.value = {}
    moviesCache.value = []
    movies.value = []
    moviesLoaded.value = false
  } catch {
    /* ignore */
  }
}

const refreshData = async () => {
  clearAllCaches()
  sessionStorage.setItem(CACHE_VERSION_KEY, CURRENT_CACHE_VERSION)
  movies.value = []
  moviesLoaded.value = false
  await fetchMovies()
  await fetchPosters(paged.value)
  await fetchLabels(paged.value)
  await browser.loadRows()
}

const forceRefreshingPosters = ref(false)
const forcePosterRefresh = async () => {
  if (forceRefreshingPosters.value || loading.value) return
  forceRefreshingPosters.value = true
  try {
    // Force refresh posters from Plex and get updated URLs
    const currentMovies = paged.value
    const results = await Promise.all(
      currentMovies.map(async (m) => {
        try {
          // Force refresh the poster file from Plex and get the new URL with timestamp
          const posterMetaUrl = `${apiBase}/api/movie/${m.key}/poster?meta=1&force_refresh=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
          const posterRes = await fetch(posterMetaUrl)
          if (posterRes.ok) {
            const data = await posterRes.json()
            const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
            return { key: m.key, url }
          }
          return { key: m.key, url: null }
        } catch (e) {
          console.warn(`Failed to refresh poster for ${m.title}:`, e)
          return { key: m.key, url: null }
        }
      })
    )

    // Update poster cache with new URLs (with updated timestamps)
    results.forEach((r) => {
      posterCache.value[r.key] = r.url
      setMoviePoster(r.key, r.url)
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
watch(currentLibrary, (newLib, oldLib) => {
  // Clear display AND cache immediately to prevent showing wrong library's movies
  loading.value = true
  movies.value = []
  moviesCache.value = []
  moviesLoaded.value = false

  clearAllCaches()
  loadPosterCache()
  loadLabelCache()
  // Don't load movies cache - force fresh fetch from API
  fetchMovies().then(() => {
    fetchPosters(paged.value)
    fetchLabels(paged.value)
  })
  libraryGroupPref.load(newLib || '')
})

const props = defineProps<{
  search?: string
}>()

const emit = defineEmits<{
  (e: 'select', movie: Movie): void
}>()

const movies = ref<Movie[]>(moviesCache.value)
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

// Initialize from URL query parameters (route already declared on line 25)
const router = useRouter()
const page = ref(Number(route.query.page) || 1)

// Use URL query parameters if present, otherwise use settings default
const defaultSortSettings = getDefaultSort()
const sortBy = ref<'title' | 'year' | 'addedAt'>((route.query.sortBy as any) || defaultSortSettings.sortBy)
const sortOrder = ref<'asc' | 'desc'>((route.query.sortOrder as any) || defaultSortSettings.sortOrder)

const filterLabel = ref<string>((route.query.label as string) || '')

const posterCache = posterCacheStore
const labelCache = labelCacheStore

// Get all unique labels from cache
const allLabels = computed(() => {
  const labels = new Set<string>()
  Object.values(labelCache.value).forEach(movieLabels => {
    if (Array.isArray(movieLabels)) {
      movieLabels.forEach(label => labels.add(label))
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
  all: movies,
  isTv: false,
  serverId: currentServer,
  libraryId: currentLibrary,
  onPlans: (plans) => onPlansChanged(plans),
})
watch(browser.routeView, (v) => { if (v) viewMode.value = v })
const LIST_SHOW = listShowOptions(false)

// The search names nothing here: the list under the search box covers every library.
const notHere = computed(() => {
  const term = (props.search || '').trim().toLowerCase()
  return !!term && !movies.value.some(m => m.title.toLowerCase().includes(term))
})
const filtered = computed(() => {
  const term = (props.search || '').trim().toLowerCase()
  let result = movies.value

  // Filter by search term
  if (term) {
    result = result.filter((m) => m.title.toLowerCase().includes(term))
  }

  // Filter by label
  if (filterLabel.value) {
    result = result.filter(m => {
      const labels = labelCache.value[m.key] || []
      return labels.includes(filterLabel.value)
    })
  }

  // Filter by cached poster
  if (filterCached.value) {
    result = result.filter(m => cachedKeys.value.has(m.key))
  }

  // Filter by poster mode
  if (filterMode.value) {
    result = result.filter(m => matchesModeFilter(m, filterMode.value))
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
  for (const s of movies.value) {
    const p = plans[s.key]
    if (!p || (s.poster_mode === p.mode && s.poster_mode_reason === p.reason)) continue
    s.poster_mode = p.mode
    s.poster_mode_reason = p.reason
    if (p.reason === 'manual') s.poster_mode_warning = ''
  }
}

const listItems = computed(() => sorted.value.map((m) => ({ ...m, poster: posterCache.value[m.key] ?? m.poster ?? null })))

const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  const slice = sorted.value.slice(start, start + pageSize.value)
  return slice.map((m) => ({ ...m, poster: posterCache.value[m.key] ?? m.poster ?? null }))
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

// Only the newest fetchMovies() call may apply its result. Opening the app at a
// bare /movies starts a load with no library (every library, unmerged), then
// App.vue fills in ?library= and the currentLibrary watcher starts a second,
// merged load; if the first finished last it overwrote the grid with duplicates.
let moviesFetchSeq = 0
const fetchMovies = async (forceRefresh = false) => {
  const seq = ++moviesFetchSeq
  loading.value = true
  error.value = null
  try {
    // Always fetch to ensure we have the correct library's data
    const params = new URLSearchParams()
    if (currentLibrary.value) params.set('library_id', currentLibrary.value)
    if (currentServer.value) params.set('server_id', currentServer.value)
    if (forceRefresh) params.set('force_refresh', 'true')
    if (settings.deduplicateMovies.value) params.set('deduplicate', 'true')
    const url = `${apiBase}/api/movies${params.toString() ? '?' + params.toString() : ''}`
    const res = await fetch(url)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = (await res.json()) as (Movie & { labels?: string[] })[]
    if (seq !== moviesFetchSeq) return
    // Seed caches from server data when available
    data.forEach((m) => {
      if (m.poster && !(m.key in posterCacheStore.value)) {
        posterCacheStore.value[m.key] = m.poster
      }
      if (m.labels && !(m.key in labelCacheStore.value)) {
        labelCacheStore.value[m.key] = m.labels
      }
    })
    savePosterCache()
    saveLabelCache()

    moviesCache.value = data

    // IMPORTANT: Don't use hydratePostersFromSession() - it uses wrong cache key!
    // Instead, manually apply poster cache from our library-specific cache
    moviesCache.value.forEach((m: Movie) => {
      if (m.key in posterCacheStore.value && posterCacheStore.value[m.key]) {
        m.poster = posterCacheStore.value[m.key]
      }
    })

    moviesLoaded.value = true
    saveMoviesCache()
    movies.value = moviesCache.value
  } catch (err: unknown) {
    if (seq === moviesFetchSeq) error.value = err instanceof Error ? err.message : 'Failed to load movies'
  } finally {
    if (seq === moviesFetchSeq) loading.value = false
  }
}

const fetchPosters = async (list: Movie[]) => {
  const missing = list.filter((m) => !(m.key in posterCache.value) && !posterInFlight.has(m.key))
  if (!missing.length) return
  missing.forEach((m) => posterInFlight.add(m.key))
  const results = await Promise.all(
    missing.map(async (m) => {
      try {
        const posterMetaUrl = `${apiBase}/api/movie/${m.key}/poster?meta=1${currentLibrary.value ? `&library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`
        const posterRes = await fetch(posterMetaUrl)
        if (posterRes.ok) {
          const data = await posterRes.json()
          const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
          return { key: m.key, url }
        }
        return { key: m.key, url: null }
      } catch {
        return { key: m.key, url: null }
      }
    })
  )
  results.forEach((r) => {
    posterCache.value[r.key] = r.url
    posterInFlight.delete(r.key)
    // Update global movies cache so search bar sees latest poster
    setMoviePoster(r.key, r.url)
  })
  savePosterCache()
}

const fetchLabels = async (list: Movie[]) => {
  const missing = list.filter((m) => !(m.key in labelCache.value) && !labelInFlight.has(m.key))
  if (!missing.length) return
  missing.forEach((m) => labelInFlight.add(m.key))
  const results = await Promise.all(
    missing.map(async (m) => {
      try {
        const labelsRes = await fetch(`${apiBase}/api/movie/${m.key}/labels${currentLibrary.value ? `?library_id=${encodeURIComponent(currentLibrary.value)}` : ''}`)
        const labelsData = await labelsRes.json()
        return { key: m.key, labels: labelsData.labels || [] }
      } catch {
        return { key: m.key, labels: [] }
      }
    })
  )
  results.forEach((r) => {
    labelCache.value[r.key] = r.labels
    labelInFlight.delete(r.key)
  })
  saveLabelCache()
}

// Clicking a movie opens its title window (Simposter v2): every piece of its
// artwork, MediUX sets and following, and the editors. The ?edit= deep link
// below still opens the poster editor directly.
const windowMovie = ref<(Movie & Record<string, unknown>) | null>(null)
const handleSelect = (movie: Movie) => {
  windowMovie.value = { ...movie, mediaType: 'movie' as const }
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
  const i = sorted.value.findIndex(m => String(m.key) === String(windowMovie.value?.key))
  return i < 0 ? null : sorted.value[i + by] || null
}
const goTitle = (by: -1 | 1) => {
  const to = near(by)
  if (to) windowMovie.value = { ...to, mediaType: 'movie' as const }
}
watch(titleToOpen, (t) => {
  if (t?.mediaType !== 'movie') return
  windowMovie.value = t as any
  titleToOpen.value = null
}, { immediate: true })
const onWindowChanged = () => {
  const key = windowMovie.value?.key
  if (key) handleRefreshPoster(String(key), true)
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
    /* non-critical — resend button just won't appear */
  }
}

const handleRefreshPoster = async (ratingKey: string, forceRefresh?: boolean) => {
  try {
    const res = await fetch(`${apiBase}/api/movie/${ratingKey}/poster?meta=1&force_refresh=1`)
    if (!res.ok) return
    const data = await res.json()
    const url = data.url ? (data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`) : null
    posterCache.value[ratingKey] = url
    setMoviePoster(ratingKey, url)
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
useSelectKey(toggleSelect, () => !windowMovie.value)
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

useReloadAfterScan(() => !movies.value.length && !loading.value, () => fetchMovies())

onMounted(async () => {
  // Load caches AFTER route is fully ready (prevents loading wrong library)
  loadPosterCache()
  loadLabelCache()
  loadMoviesCache()

  if (!settings.loaded.value && !settings.loading.value) {
    await settings.load()
  }
  await fetchMovies()

  // Deep-link: open editor directly if URL contains ?edit=<rating_key>
  const editKey = route.query.edit as string
  if (editKey && movies.value.length) {
    const item = movies.value.find(m => String(m.key) === String(editKey))
    if (item) {
      emit('select', item)
      return
    }
  }

  await fetchPosters(paged.value)
  await fetchLabels(paged.value)
  fetchCachedKeys()
  libraryGroupPref.load(currentLibrary.value)
})
</script>

<template>
  <div class="view">
    <LibraryHeader media-type="movie" :count="loading ? null : movies.length" noun="movies" noun-one="movie" show-default />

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
              <option v-for="opt in LIST_SHOW" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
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
    <EmptyState v-if="error" title="Couldn't load movies" :message="error">
      <UiButton @click="() => fetchMovies()">Try again</UiButton>
    </EmptyState>
    <div v-else-if="loading">
      <p class="load-note" role="status">Loading movies…</p>
      <LoadingTiles />
    </div>
    <EmptyState v-else-if="!movies.length" title="No movies in this library yet" message="A library scan adds them. Run one from System, Tasks." />
    <p v-else-if="!sorted.length && browser.waitingForRows.value" class="load-note" role="status">Loading status…</p>
    <EmptyState v-else-if="!sorted.length && notHere" :title="`No &quot;${search!.trim()}&quot; in this library`" message="Titles in your other libraries are in the list under the search box." />
    <EmptyState v-else-if="!sorted.length" title="No titles match" message="Try another chip, clear the filters or the search." />
    <MovieGrid v-else-if="viewMode === 'grid'" :style="{ '--tile': TILE_PX[tileSize] }" :items="paged" :cachedKeys="cachedKeys" hide-heading
               :selecting="picking" :picked="browser.picked.value" @toggle="toggleCard"
               @select="handleSelect" @refresh="handleRefreshPoster" @resend-done="handleRefreshPoster" />
    <LibraryList v-else :items="listItems" :isTv="false" :browser="browser" :order="sortValue" @select="handleSelect" />
    <TitleWindow v-if="windowMovie" :key="String(windowMovie.key)" :movie="windowMovie" :prev="near(-1)" :next="near(1)" @go="goTitle" @close="windowMovie = null" @changed="onWindowChanged" />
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
