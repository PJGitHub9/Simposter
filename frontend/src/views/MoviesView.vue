<script setup lang="ts">
import { useReloadAfterScan } from '@/composables/useReloadAfterScan'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MovieGrid from '../components/movies/MovieGrid.vue'
import LoadingTiles from '../components/common/LoadingTiles.vue'
import MoreMenu from '../components/common/MoreMenu.vue'
import LibraryList from '../components/common/LibraryList.vue'
import { listShowOptions } from '../components/common/libraryListTypes'
import TitleWindow from '../components/title/TitleWindow.vue'
import { useSettingsStore } from '../stores/settings'
import { useMovies } from '../composables/useMovies'
import { useLibraryGroupPreference } from '../composables/useLibraryGroupPreference'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import { MODE_FILTER_OPTIONS, matchesModeFilter } from '@/services/posterModes'
import PageHeader from '@/components/ui/PageHeader.vue'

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

// Phones: the sort/filter controls collapse behind one button (opened on demand).
const mobileFiltersOpen = ref(false)
const sortSummary = computed(() => {
  const by = sortBy.value === 'title' ? 'Title' : sortBy.value === 'year' ? 'Year' : 'Date added'
  const dir = sortBy.value === 'title'
    ? (sortOrder.value === 'asc' ? 'A-Z' : 'Z-A')
    : (sortOrder.value === 'asc' ? 'oldest first' : 'newest first')
  return `${by}, ${dir}`
})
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
const VIEW_KEY = 'simposter-library-view'
const viewMode = ref<'grid' | 'list'>((() => {
  try { return localStorage.getItem(VIEW_KEY) === 'list' ? 'list' : 'grid' } catch { return 'grid' }
})())
watch(viewMode, (v) => { try { localStorage.setItem(VIEW_KEY, v) } catch { /* ignore */ } })
const libraryList = ref<{ reload: () => Promise<void> } | null>(null)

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

  return result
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

// The List view gets every filtered title, with a poster thumbnail only where
// one is already cached (it fetches none itself, so big libraries stay fast).
// List view: one Filter menu holds the poster plans (filterMode, as in the
// grid) and the list's own filters on what Simposter last sent (listShow).
const LIST_SHOW = listShowOptions(false)
const listShow = ref('')
const listFilter = computed({
  get: () => (listShow.value ? `list:${listShow.value}` : filterMode.value),
  set: (v: string) => {
    if (v.startsWith('list:')) { listShow.value = v.slice(5); filterMode.value = '' }
    else { listShow.value = ''; filterMode.value = v }
  },
})
watch(viewMode, (v) => { if (v === 'grid') listShow.value = '' })

// A plan changed in the List view: the page's Filter menu and the grid go by it too.
const onPlansChanged = (plans: Record<string, { mode: string; reason: string }>) => {
  for (const s of movies.value) {
    const p = plans[s.key]
    if (!p || (s.poster_mode === p.mode && s.poster_mode_reason === p.reason)) continue
    s.poster_mode = p.mode
    s.poster_mode_reason = p.reason
    if (p.reason === 'manual') s.poster_mode_warning = ''
  }
}

const listItems = computed(() => filtered.value.map((m) => ({ ...m, poster: posterCache.value[m.key] ?? m.poster ?? null })))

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

watch(filtered, () => {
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
const onWindowChanged = () => {
  const key = windowMovie.value?.key
  if (key) handleRefreshPoster(String(key), true)
  libraryList.value?.reload()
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

// Sync URL query parameters with state
watch([page, sortBy, sortOrder, filterLabel], () => {
  const query: Record<string, string> = {}

  // CRITICAL: Preserve library parameter!
  if (currentLibrary.value) {
    query.library = currentLibrary.value
  }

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
    <PageHeader flush title="Movies" />

    <div class="toolbar">
      <button type="button" class="mobile-filters-toggle" :aria-expanded="mobileFiltersOpen" @click="mobileFiltersOpen = !mobileFiltersOpen">
        <span>Sort &amp; filter</span>
        <span class="mobile-filters-summary">{{ sortSummary }}</span>
        <span class="mobile-filters-caret">{{ mobileFiltersOpen ? '▴' : '▾' }}</span>
      </button>
      <div class="controls" :class="{ 'mobile-open': mobileFiltersOpen }">
        <div class="control-group">
          <label for="view-select">View</label>
          <select id="view-select" v-model="viewMode" class="control-select">
            <option value="grid">Posters</option>
            <option value="list">List</option>
          </select>
        </div>
        <div class="control-group">
          <label for="sort-select">Sort</label>
          <select id="sort-select" v-model="sortBy" class="control-select">
            <option value="title">Title</option>
            <option value="year">Year</option>
            <option value="addedAt">Date Added</option>
          </select>
        </div>
        <div class="control-group">
          <label for="sort-order">Order</label>
          <select id="sort-order" v-model="sortOrder" class="control-select">
            <option value="asc">{{ sortBy === 'title' ? 'A-Z' : 'Oldest First' }}</option>
            <option value="desc">{{ sortBy === 'title' ? 'Z-A' : 'Newest First' }}</option>
          </select>
        </div>
        <div v-if="currentGroupHasPlex" class="control-group">
          <label for="label-select">Label</label>
          <select id="label-select" v-model="filterLabel" class="control-select">
            <option value="">All Labels</option>
            <option v-for="label in allLabels" :key="label" :value="label">{{ label }}</option>
          </select>
        </div>
        <div class="control-group">
          <label for="mode-select">{{ viewMode === 'list' ? 'Filter' : 'Mode' }}</label>
          <select v-if="viewMode === 'list'" id="mode-select" v-model="listFilter" class="control-select">
            <option value="">All titles</option>
            <optgroup label="Poster plan">
              <option v-for="opt in MODE_FILTER_OPTIONS.filter(o => o.value)" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </optgroup>
            <optgroup label="Poster on record">
              <option v-for="opt in LIST_SHOW.filter(o => o.group === 'poster')" :key="opt.value" :value="`list:${opt.value}`">{{ opt.label }}</option>
            </optgroup>
            <optgroup v-if="LIST_SHOW.some(o => o.group === 'cards')" label="Title cards">
              <option v-for="opt in LIST_SHOW.filter(o => o.group === 'cards')" :key="opt.value" :value="`list:${opt.value}`">{{ opt.label }}</option>
            </optgroup>
          </select>
          <select v-else id="mode-select" v-model="filterMode" class="control-select">
            <option v-for="opt in MODE_FILTER_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
        </div>
        <label class="filter-check" :class="{ active: filterCached }" title="Show only items Simposter has previously generated a poster for (saved renders)">
          <input type="checkbox" v-model="filterCached" @change="page = 1" />
          Generated{{ filterCached && cachedKeys.size ? ` (${cachedKeys.size})` : '' }}
        </label>
        <!-- Only shown for a library actually linked to another server via a
             Library Group (Quirk #62/#64) -- lets which server's poster wins
             on a merged item be changed right where you're looking at the
             posters, instead of buried in Settings (Quirk #85). -->
        <div v-if="libraryGroupPref.hasChoice.value" class="control-group">
          <label for="prefer-server-select">Posters from</label>
          <select
            id="prefer-server-select"
            :value="libraryGroupPref.preferredServerId.value"
            class="control-select"
            :disabled="libraryGroupPref.saving.value"
            @change="onPreferredServerChange(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="opt in libraryGroupPref.options.value" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
          </select>
        </div>
        <MoreMenu class="toolbar-more">
          <button type="button" class="more-item" :disabled="loading" @click="refreshData">
            {{ loading ? 'Refreshing…' : 'Reload list' }}
            <small>Clear this page's saved copy and load the list again</small>
          </button>
          <button type="button" class="more-item danger" :disabled="loading || forceRefreshingPosters" @click="forcePosterRefresh">
            {{ forceRefreshingPosters ? 'Re-downloading…' : 'Re-download posters on this page' }}
            <small>Fetch these poster images from the server again</small>
          </button>
        </MoreMenu>
      </div>
    </div>
    <div v-if="error" class="callout error">
      <p>{{ error }}</p>
      <button @click="() => fetchMovies()">Retry</button>
    </div>
    <div v-else-if="loading">
      <div class="callout">Loading movies…</div>
      <LoadingTiles />
    </div>
    <MovieGrid v-else-if="viewMode === 'grid'" :items="paged" :total="sorted.length" :cachedKeys="cachedKeys" @select="handleSelect" @refresh="handleRefreshPoster" @resend-done="handleRefreshPoster" />
    <LibraryList v-else ref="libraryList" :items="listItems" :show="listShow" :isTv="false" :serverId="currentServer" :libraryId="currentLibrary" @select="handleSelect" @plans-changed="onPlansChanged" />
    <TitleWindow v-if="windowMovie" :movie="windowMovie" @close="windowMovie = null" @changed="onWindowChanged" />
    <div v-if="viewMode === 'grid'" class="toolbar pagination">
      <div class="pager">
        <button @click="prevPage" :disabled="page === 1">Prev</button>
        <span>{{ page }} / {{ totalPages }}</span>
        <button @click="nextPage" :disabled="page === totalPages">Next</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.view {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  padding: 0 0 12px;
  border-bottom: 1px solid var(--border);
  flex-wrap: wrap;
}

.toolbar.pagination { border-bottom: 0; padding: 0; }
.controls { width: 100%; }
.toolbar-more { margin-left: auto; }

.toolbar.pagination {
  justify-content: center;
}

.controls {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.control-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.control-group label {
  font-size: var(--fs-small);
  color: var(--text-secondary);
  font-weight: 400;
}

.control-select {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 10px;
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  font-size: var(--fs-small);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.control-select:focus {
  outline: none;
  border-color: rgba(61, 214, 183, 0.5);
}

.control-select:hover {
  background: rgba(255, 255, 255, 0.06);
}

.refresh-btn {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 14px;
  background: rgba(61, 214, 183, 0.15);
  color: #3dd6b7;
  font-size: var(--fs-small);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  margin: 0;
}

.refresh-btn:hover:not(:disabled) {
  background: rgba(61, 214, 183, 0.25);
  border-color: rgba(61, 214, 183, 0.5);
}

.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.filter-check {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-small);
  color: var(--muted);
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
  padding: 0 4px;
  transition: color 0.15s ease;
}

.filter-check input[type="checkbox"] {
  accent-color: #5b8dee;
  width: 14px;
  height: 14px;
  cursor: pointer;
}

.filter-check.active {
  color: #8ab4f8;
}

.refresh-btn.danger {
  border-color: rgba(255, 107, 107, 0.5);
  background: rgba(255, 107, 107, 0.12);
  color: #ffb3b3;
}

.refresh-btn.danger:hover:not(:disabled) {
  background: rgba(255, 107, 107, 0.2);
  border-color: rgba(255, 107, 107, 0.65);
}

.pager {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-small);
  color: #dce6ff;
}

.pager button {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 6px 10px;
  background: rgba(255, 255, 255, 0.05);
  color: #dce6ff;
  cursor: pointer;
}

.pager button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.callout {
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.03);
  color: #e1e8ff;
}

.callout.error {
  border-color: rgba(255, 126, 126, 0.4);
}

button {
  margin-top: 8px;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.05);
  color: #dce6ff;
  cursor: pointer;
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .view {
    gap: 12px;
  }

  .toolbar {
    padding: 10px;
  }

  .controls {
    gap: 10px;
    width: 100%;
  }

  .control-group {
    flex: 1;
    min-width: 120px;
    flex-direction: column;
    align-items: flex-start;
    gap: 4px;
  }

  .control-group label {
    font-size: var(--fs-caption);
  }

  .control-select {
    width: 100%;
    padding: 8px 10px;
    font-size: var(--fs-small);
  }

  .refresh-btn {
    flex: 1;
    min-width: 100px;
    padding: 10px 12px;
    font-size: var(--fs-meta);
  }

  .pager {
    gap: 6px;
    font-size: var(--fs-meta);
  }

  .pager button {
    padding: 8px 12px;
    font-size: var(--fs-meta);
  }
}

@media (max-width: 600px) {
  .view {
    gap: 10px;
  }

  .toolbar {
    padding: 8px;
    gap: 8px;
  }

  .controls {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }

  .control-group {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .control-group label {
    font-size: var(--fs-meta);
    white-space: nowrap;
  }

  .control-select {
    flex: 1;
    max-width: 160px;
  }

  .refresh-btn {
    width: 100%;
    padding: 10px;
  }

  .toolbar.pagination {
    padding: 10px;
  }

  .pager {
    width: 100%;
    justify-content: center;
  }

  .pager button {
    flex: 1;
    max-width: 100px;
  }

  .callout {
    padding: 10px;
    font-size: var(--fs-small);
  }
}

.mobile-filters-toggle {
  display: none;
}

/* Phones: controls hidden behind the "Sort & filter" button, laid out in two
   columns when opened, so the posters start near the top of the screen. */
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
    color: var(--muted, #9aa);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .controls:not(.mobile-open) {
    display: none;
  }

  .controls.mobile-open {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    width: 100%;
  }

  .controls.mobile-open .control-group,
  .controls.mobile-open .filter-check {
    grid-column: 1 / -1;
  }

  .controls.mobile-open .control-select {
    max-width: none;
  }

  .controls.mobile-open .refresh-btn {
    width: auto;
    padding: 9px 6px;
    font-size: var(--fs-meta);
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .control-select { color: var(--text-primary); }
:root[data-theme='light'] .refresh-btn { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .filter-check.active { color: var(--text-secondary); }
:root[data-theme='light'] .refresh-btn.danger { color: var(--text-secondary); }
:root[data-theme='light'] .pager { color: var(--text-primary); }
:root[data-theme='light'] .pager button { color: var(--text-primary); }
:root[data-theme='light'] .callout { color: var(--text-primary); }
:root[data-theme='light'] button { color: var(--text-primary); }
</style>
