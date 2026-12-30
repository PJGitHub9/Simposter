// What needs attention, for the top bar's count, System > Status and Home.
// GET /api/system/health works from what Simposter already knows; it never
// changes anything.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

export interface HealthItem { id: string; level: 'error' | 'warning' | 'info'; title: string; text: string; to?: string }

const items = ref<HealthItem[]>([])
const loaded = ref(false)
let timer: number | null = null

async function refresh() {
  try {
    const res = await fetch(`${getApiBase()}/api/system/health`)
    if (!res.ok) return
    items.value = (await res.json()).items || []
    loaded.value = true
  } catch { /* server busy or restarting: keep the last list */ }
}

export function useHealth() {
  return { items, loaded, refresh, count: computed(() => items.value.filter(i => i.level !== 'info').length), hasError: computed(() => items.value.some(i => i.level === 'error')) }
}

/** For a send's confirmation: what happens without a TMDb key ('' with one). */
export function noTmdbKeyNote() {
  return items.value.some(i => i.id === 'tmdb-key')
    ? "No TMDb key is set, so the design goes on top of each title's poster on the server now, title and all. Add a free key in Settings, Artwork sources first for clean art."
    : ''
}

/** Started once by the top bar. */
export function startHealth() {
  if (timer !== null) return
  void refresh()
  timer = window.setInterval(() => { if (!document.hidden) void refresh() }, 60000)
}
