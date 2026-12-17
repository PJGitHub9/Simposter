/**
 * A per-library cache kept in sessionStorage, keyed `${prefix}-${library}`, as used by
 * Batch Edit for movies and for TV (labels and poster URLs). Loading keeps only entries
 * for items that are in the current library; saving needs a library id.
 * Split out of BatchEditView.vue and TvBatchEditView.vue, which had the same code twice.
 */
import { ref, type Ref } from 'vue'

export function useLibrarySessionCache<V>(
  prefix: string,
  currentLibrary: Ref<string>,
  items: Ref<Array<{ key: string }>>,
) {
  const getCacheKey = () => {
    return `${prefix}-${currentLibrary.value || 'default'}`
  }
  const cache = ref<Record<string, V>>({}) as Ref<Record<string, V>>

  const load = () => {
    if (typeof sessionStorage === 'undefined') return
    try {
      const raw = sessionStorage.getItem(getCacheKey())
      if (raw) {
        const cached = JSON.parse(raw)
        // Only load entries for items that are actually in the current library
        const currentKeys = new Set(items.value.map(m => m.key))
        const filtered: Record<string, V> = {}

        Object.entries(cached).forEach(([itemKey, value]) => {
          if (currentKeys.has(itemKey)) {
            filtered[itemKey] = value as V
          }
        })

        cache.value = filtered
      }
    } catch {
      /* ignore */
    }
  }

  const save = () => {
    if (typeof sessionStorage === 'undefined') return
    // Only save if we have a valid library ID
    if (!currentLibrary.value) return
    try {
      sessionStorage.setItem(getCacheKey(), JSON.stringify(cache.value))
    } catch {
      /* ignore */
    }
  }

  return { getCacheKey, cache, load, save }
}
