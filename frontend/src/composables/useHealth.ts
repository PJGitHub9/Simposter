// What needs attention, for the top bar's count, System > Status and Home.
// GET /api/system/health works from what Simposter already knows; it never
// changes anything.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

export interface HealthItem { id: string; level: 'error' | 'warning'; title: string; text: string; to?: string }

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
  return { items, loaded, refresh, count: computed(() => items.value.length), hasError: computed(() => items.value.some(i => i.level === 'error')) }
}

/** Started once by the top bar. */
export function startHealth() {
  if (timer !== null) return
  void refresh()
  timer = window.setInterval(() => { if (!document.hidden) void refresh() }, 60000)
}
