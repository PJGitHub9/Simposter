import { ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

// Logos/Backdrops/Square Art all call the identical /api/movies /api/tv-shows
// endpoints MoviesView/TvShowsView already cache -- this gives them the same
// sessionStorage cache-first instant paint (fetch fresh in the background,
// only blank the grid on a genuine first-ever visit with nothing cached yet).
const CACHE_VERSION = '1'

export function useArtLibraryCache<T extends { key: string }>(namespace: string) {
  const items = ref<T[]>([])
  const loading = ref(false)
  // Tracked so updateItem() (below) can persist to the same sessionStorage
  // entry fetchItems() last populated, without every caller having to pass
  // isTV/libraryId again just to patch one item.
  let lastIsTV = false
  let lastLibraryId = ''
  let lastServerId = ''
  let latest = 0

  const cacheKey = (isTV: boolean, libraryId: string, serverId?: string) =>
    `simposter-${namespace}-cache-${isTV ? 'tv' : 'movie'}-${libraryId || 'all'}${serverId ? `-${serverId}` : ''}-v${CACHE_VERSION}`

  function loadFromCache(isTV: boolean, libraryId: string, serverId?: string): boolean {
    if (typeof sessionStorage === 'undefined') return false
    try {
      const raw = sessionStorage.getItem(cacheKey(isTV, libraryId, serverId))
      if (!raw) return false
      const cached = JSON.parse(raw)
      if (!Array.isArray(cached) || cached.length === 0) return false
      items.value = cached
      return true
    } catch {
      return false
    }
  }

  function saveToCache(isTV: boolean, libraryId: string, serverId?: string) {
    if (typeof sessionStorage === 'undefined') return
    try {
      sessionStorage.setItem(cacheKey(isTV, libraryId, serverId), JSON.stringify(items.value))
    } catch {
      /* quota exceeded -- fine to skip, next visit just misses the cache */
    }
  }

  // Phase 8a -- serverId is which server libraryId belongs to (omitted/"plex-1" for
  // every existing Plex-derived call site, so this is a strict no-op there).
  async function fetchItems(isTV: boolean, libraryId: string, mapFn?: (raw: any) => T, serverId?: string) {
    lastIsTV = isTV
    lastLibraryId = libraryId
    lastServerId = serverId || ''
    const hadCache = loadFromCache(isTV, libraryId, serverId)
    if (!hadCache) {
      loading.value = true
      items.value = []
    }
    const mine = ++latest  // a slower, older answer must not replace this one
    const apiBase = getApiBase()
    try {
      const endpoint = isTV ? 'tv-shows' : 'movies'
      const qs = new URLSearchParams()
      if (libraryId) qs.set('library_id', libraryId)
      if (serverId) qs.set('server_id', serverId)
      const params = qs.toString() ? `?${qs.toString()}` : ''
      const res = await fetch(`${apiBase}/api/${endpoint}${params}`)
      if (res.ok) {
        const data = await res.json()
        if (mine !== latest) return
        items.value = mapFn ? (data as any[]).map(mapFn) : (data as T[])
        saveToCache(isTV, libraryId, serverId)
      }
    } catch {
      /* keep whatever we had (cache or empty) on a failed revalidation */
    } finally {
      if (mine === latest) loading.value = false
    }
  }

  // Patches one item in-place (e.g. after a successful send or a per-item
  // refresh) and persists the result to the same sessionStorage entry
  // fetchItems() populated -- a plain in-memory mutation alone leaves the
  // cache stale, so the next cache-first paint (later this same session)
  // would silently show the old value again until a full revalidation fetch
  // happened to overwrite it.
  function updateItem(key: string, patch: Partial<T>) {
    const idx = items.value.findIndex((i) => i.key === key)
    if (idx === -1) return
    const next = items.value.slice() as T[]
    next[idx] = { ...next[idx], ...patch } as T
    items.value = next as T[]
    saveToCache(lastIsTV, lastLibraryId, lastServerId)
  }

  return { items, loading, fetchItems, updateItem }
}
