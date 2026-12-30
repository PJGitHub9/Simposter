/**
 * The History page's "Changed Outside Simposter" tab: items whose poster, logo, backdrop
 * or title card was changed on the server since Simposter sent it (backend/poster_drift.py),
 * the scan setting, cards/list views, selection and Put back / Keep. Split out of HistoryView.vue.
 */
import { computed, ref, type Ref } from 'vue'
import type { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryLabel } from '@/services/libraryLabel'
import { buildDriftRows, runLimited, type DriftRow } from '@/services/driftRows'
import { confirmDialog } from '@/composables/useConfirm'

// Posters changed outside Simposter (backend/poster_drift.py)
export interface DriftItem {
  server_id: string
  rating_key: string
  asset_type?: 'poster' | 'logo' | 'backdrop' | 'title_card'
  title: string
  is_tv: boolean
  sent_at: string
  drift_detected_at: string
  drift_score: number | null
  drift_action: string | null
  library_id?: string | null
}

export function useHistoryDrift({ activeTab, apiBase, settings }: {
  activeTab: Ref<'history' | 'retry-queue' | 'drift'>
  apiBase: string
  settings: ReturnType<typeof useSettingsStore>
}) {
  const driftItems = ref<DriftItem[]>([])
  const driftAction = ref('list')
  const driftTracked = ref(0)
  const driftLoading = ref(false)
  const driftBusy = ref<string | null>(null)
  const driftMessage = ref('')
  const DRIFT_ACTIONS: Array<{ value: string; label: string; hint: string }> = [
    { value: 'off', label: "Don't check", hint: 'Scans never compare posters, logos or backdrops.' },
    { value: 'list', label: 'Only list them here', hint: 'Changed posters, logos and backdrops show up in this tab.' },
    { value: 'notify', label: 'List and notify', hint: 'Also one Discord/Apprise message per scan that finds changes.' },
    { value: 'resend', label: "Put Simposter's version back", hint: "Re-sends what Simposter last sent (and notifies). If another tool keeps changing it, they'll take turns." },
  ]
  const driftHint = computed(() => DRIFT_ACTIONS.find(a => a.value === driftAction.value)?.hint || '')

  const fetchDrift = async () => {
    driftLoading.value = true
    try {
      const res = await fetch(`${apiBase}/api/poster-drift`)
      if (!res.ok) throw new Error(`Failed to load: ${res.status}`)
      const data = await res.json()
      driftItems.value = data.items || []
      driftAction.value = data.action || 'list'
      driftTracked.value = data.tracked || 0
      // Drop selections whose title is no longer listed.
      const keys = new Set(allDriftRows.value.map(r => r.key))
      driftSelected.value = new Set([...driftSelected.value].filter(k => keys.has(k)))
    } catch (e: any) {
      console.error('[DRIFT] Error:', e)
    } finally {
      driftLoading.value = false
    }
  }

  const switchToDrift = () => {
    activeTab.value = 'drift'
    fetchDrift()
  }

  const setDriftAction = async (action: string) => {
    const res = await fetch(`${apiBase}/api/poster-drift/config`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
    })
    if (res.ok) driftAction.value = action
  }

  const driftAsset = (item: DriftItem) => item.asset_type || 'poster'
  const driftAssetWord = (item: DriftItem) => (DRIFT_ASSET_LABELS[driftAsset(item)] || driftAsset(item)).toLowerCase()
  const driftKey = (item: DriftItem) => `${item.server_id}:${item.rating_key}:${driftAsset(item)}`

  /** One Put back / Keep request. Throws with the server's reason on failure. */
  const driftPost = async (item: DriftItem, what: 'resend' | 'dismiss') => {
    const res = await fetch(
      `${apiBase}/api/poster-drift/${encodeURIComponent(item.server_id)}/${encodeURIComponent(item.rating_key)}/${what}?asset=${driftAsset(item)}`,
      { method: 'POST' },
    )
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || `Failed: ${res.status}`)
    }
  }

  const driftDo = async (item: DriftItem, what: 'resend' | 'dismiss') => {
    driftBusy.value = `${what}:${driftKey(item)}`
    driftMessage.value = ''
    try {
      await driftPost(item, what)
      if (what === 'resend') driftMessage.value = `Re-sent Simposter's ${driftAssetWord(item)} for ${item.title}.`
      await fetchDrift()
    } catch (e: any) {
      driftMessage.value = e.message || String(e)
    } finally {
      driftBusy.value = null
    }
  }

  const driftSentUrl = (item: DriftItem) => {
    const v = encodeURIComponent(item.sent_at || '')
    if (driftAsset(item) !== 'poster') {
      return `${apiBase}/api/poster-drift/${encodeURIComponent(item.server_id)}/${encodeURIComponent(item.rating_key)}/sent?asset=${driftAsset(item)}&v=${v}`
    }
    return `${apiBase}/api/render-cache/${encodeURIComponent(item.rating_key)}/preview?v=${v}`
  }
  const driftCurrentUrl = (item: DriftItem) => {
    const key = encodeURIComponent(item.rating_key)
    const v = encodeURIComponent(item.drift_detected_at || '')
    if (driftAsset(item) === 'title_card') {
      return `${apiBase}/api/title-cards/thumb?server_id=${encodeURIComponent(item.server_id)}&item_id=${key}&v=${v}`
    }
    if (driftAsset(item) === 'logo') return `${apiBase}/api/logo/${key}?raw=1&v=${v}`
    if (driftAsset(item) === 'backdrop') return `${apiBase}/api/backdrop/${key}?raw=1&v=${v}`
    const kind = item.is_tv && item.server_id !== 'plex-1' ? 'tv-show' : 'movie'
    return `${apiBase}/api/${kind}/${key}/poster?raw=1&v=${v}`
  }
  const DRIFT_ASSET_LABELS: Record<string, string> = { poster: 'Poster', logo: 'Logo', backdrop: 'Backdrop', title_card: 'Title card' }
  const DRIFT_ASSET_ORDER = ['poster', 'logo', 'backdrop', 'title_card'] as const
  const DRIFT_ASSET_PLURAL: Record<string, string> = { poster: 'Posters', logo: 'Logos', backdrop: 'Backdrops', title_card: 'Title cards' }

  /** Changed items by library group (or library when it isn't in a group), then by type. */
  const driftGroups = computed(() => {
    const groups = new Map<string, { key: string; name: string; count: number; types: Map<string, DriftItem[]> }>()
    for (const item of driftItems.value) {
      const lib = item.library_id ? String(item.library_id) : ''
      const g = lib ? (settings.libraryGroups.value || []).find(gr => (gr.members || []).some(m => String(m.libraryId) === lib)) : undefined
      const key = g ? `group:${g.id}` : (lib ? `lib:${lib}` : 'none')
      const name = g ? (g.name || libraryLabel(lib)) : (lib ? libraryLabel(lib, 'Other') : 'Other')
      if (!groups.has(key)) groups.set(key, { key, name, count: 0, types: new Map() })
      const entry = groups.get(key)!
      const type = driftAsset(item)
      if (!entry.types.has(type)) entry.types.set(type, [])
      entry.types.get(type)!.push(item)
      entry.count += 1
    }
    return [...groups.values()]
      .sort((a, b) => (a.key === 'none' ? 1 : b.key === 'none' ? -1 : a.name.localeCompare(b.name)))
      .map(g => ({
        ...g,
        types: DRIFT_ASSET_ORDER.filter(t => g.types.has(t)).map(t => ({
          type: t,
          items: g.types.get(t)!,
          rows: buildDriftRows(g.types.get(t)!, g.key),
        })),
      }))
  })

  // List view: one row per title, multi-select, bulk Put back / Keep.
  const DRIFT_VIEW_KEY = 'simposter-drift-view'
  const driftView = ref<'cards' | 'list'>((() => {
    try { return localStorage.getItem(DRIFT_VIEW_KEY) === 'list' ? 'list' : 'cards' } catch { return 'cards' }
  })())
  const setDriftView = (v: 'cards' | 'list') => {
    driftView.value = v
    try { localStorage.setItem(DRIFT_VIEW_KEY, v) } catch { /* private window */ }
  }
  const driftSelected = ref<Set<string>>(new Set())
  const driftExpanded = ref<Set<string>>(new Set())
  const driftBulk = ref<{ what: 'resend' | 'dismiss'; done: number; total: number } | null>(null)
  const allDriftRows = computed(() => driftGroups.value.flatMap(g => g.types.flatMap(t => t.rows)))
  const selectedDriftRows = computed(() => allDriftRows.value.filter(r => driftSelected.value.has(r.key)))
  const selectedDriftCopies = computed(() => selectedDriftRows.value.reduce((n, r) => n + r.copies.length, 0))
  const driftLocked = computed(() => driftBusy.value !== null || driftBulk.value !== null)

  const toggleDriftKey = (which: 'selected' | 'expanded', key: string) => {
    const set = which === 'selected' ? driftSelected : driftExpanded
    const next = new Set(set.value)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    set.value = next
  }
  const allRowsSelected = (rows: DriftRow<DriftItem>[]) => rows.length > 0 && rows.every(r => driftSelected.value.has(r.key))
  const toggleDriftRows = (rows: DriftRow<DriftItem>[]) => {
    const next = new Set(driftSelected.value)
    if (allRowsSelected(rows)) rows.forEach(r => next.delete(r.key))
    else rows.forEach(r => next.add(r.key))
    driftSelected.value = next
  }
  const selectAllDrift = () => { driftSelected.value = new Set(allDriftRows.value.map(r => r.key)) }
  const clearDriftSelection = () => { driftSelected.value = new Set() }
  const driftServerName = (item: DriftItem) => mediaServerLabel(item.server_id, settings.mediaServers.value)
  const driftCopyBusy = (item: DriftItem) => {
    const b = driftBusy.value
    if (!b) return null
    const [what, ...rest] = b.split(':')
    return rest.join(':') === driftKey(item) ? what || null : null
  }

  const driftBulkRun = async (what: 'resend' | 'dismiss') => {
    const rows = selectedDriftRows.value
    const copies = rows.flatMap(r => r.copies)
    if (!copies.length || driftLocked.value) return
    const servers = `${copies.length} server cop${copies.length !== 1 ? 'ies' : 'y'}`
    if (what === 'resend') {
      const ok = await confirmDialog({
        title: "Put Simposter's version back?",
        message: `It goes back on ${servers}. This uploads to your servers.`,
        confirmLabel: 'Put back',
        danger: true,
        impact: { titles: rows.length, servers: [...new Set(copies.map(driftServerName))] },
      })
      if (!ok || driftLocked.value) return
    }
    driftMessage.value = ''
    driftBulk.value = { what, done: 0, total: copies.length }
    const results = await runLimited(copies, 3, item => driftPost(item, what), done => {
      if (driftBulk.value) driftBulk.value.done = done
    })
    const failed = results.filter(r => r.error)
    const ok = results.length - failed.length
    let msg = `${ok} ${what === 'resend' ? 'put back' : 'kept'}`
    if (failed.length) {
      msg += `, ${failed.length} failed: ` + failed
        .map(f => `${f.item.title} (${driftServerName(f.item)}): ${f.error}`)
        .join('; ')
    }
    driftSelected.value = new Set()
    await fetchDrift()
    driftBulk.value = null
    driftMessage.value = msg + '.'
  }

  return {
    driftItems,
    driftAction,
    driftTracked,
    driftLoading,
    driftBusy,
    driftMessage,
    DRIFT_ACTIONS,
    driftHint,
    fetchDrift,
    switchToDrift,
    setDriftAction,
    driftAsset,
    driftAssetWord,
    driftKey,
    driftPost,
    driftDo,
    driftSentUrl,
    driftCurrentUrl,
    DRIFT_ASSET_LABELS,
    DRIFT_ASSET_ORDER,
    DRIFT_ASSET_PLURAL,
    driftGroups,
    DRIFT_VIEW_KEY,
    driftView,
    setDriftView,
    driftSelected,
    driftExpanded,
    driftBulk,
    allDriftRows,
    selectedDriftRows,
    selectedDriftCopies,
    driftLocked,
    toggleDriftKey,
    allRowsSelected,
    toggleDriftRows,
    selectAllDrift,
    clearDriftSelection,
    driftServerName,
    driftCopyBusy,
    driftBulkRun,
  }
}
