<script setup lang="ts">
import { templateLabel } from '@/services/templateNames'
import { ref, onMounted, computed, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryInfo, libraryLabel, loadServerLibraryNames } from '@/services/libraryLabel'
import { buildDriftRows, runLimited, type DriftRow } from '@/services/driftRows'
import DriftCopyCard from '@/components/history/DriftCopyCard.vue'

interface HistoryRecord {
  id: number
  rating_key: string
  library_id: string | null
  title: string | null
  year: number | null
  template_id: string | null
  preset_id: string | null
  action: string
  save_path: string | null
  source: string | null
  poster_fallback_used: boolean
  poster_fallback_template: string | null
  poster_fallback_preset: string | null
  logo_fallback_used: boolean
  logo_fallback_template: string | null
  logo_fallback_preset: string | null
  created_at: string
  status: string | null
  error_message: string | null
  server_id: string | null
  /** A line of detail, e.g. "10 title cards from tallinex" (v1.9.64). */
  detail?: string | null
}

interface RetryQueueItem {
  id: number
  rating_key: string
  media_type: string
  library_id: string | null
  template_id: string
  preset_id: string
  title: string | null
  reason: string | null
  first_queued_at: string
  last_attempted_at: string | null
  retry_count: number
  status: string
  // MediUX creator ranking (Quirk #250)
  creator_wait?: number | null
  sent_creator?: string | null
  sent_source?: string | null
}

const apiBase = getApiBase()
const settings = useSettingsStore()
const router = useRouter()

const openItem = (rating_key: string, library_id: string | null, media_type?: string) => {
  const info = libraryInfo(library_id)
  const isTV = media_type === 'tv' || (!media_type && info?.mediaType === 'tv')
  // Jellyfin/Emby libraries need ?server= too, or the grid queries Plex.
  const server = info?.serverId && info.serverId !== 'plex-1' ? info.serverId : undefined
  router.push({
    path: isTV ? '/tv-shows' : '/movies',
    query: { library: library_id || undefined, server, edit: rating_key },
  })
}
const records = ref<HistoryRecord[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

// Preset name lookup — fetch once so we can resolve preset_id → display name
const presetMap = ref<Record<string, Record<string, string>>>({}) // { template_id: { preset_id: name } }

const fetchPresetNames = async () => {
  try {
    const res = await fetch(`${apiBase}/api/presets`)
    if (!res.ok) return
    const data: Record<string, { presets: Array<{ id: string; name: string }> }> = await res.json()
    const map: Record<string, Record<string, string>> = {}
    for (const [tplId, tpl] of Object.entries(data)) {
      map[tplId] = {}
      for (const p of tpl.presets || []) {
        map[tplId][p.id] = p.name || p.id
      }
    }
    presetMap.value = map
  } catch { /* non-fatal */ }
}

const resolvePresetName = (templateId: string | null, presetId: string | null): string => {
  if (!presetId) return '—'
  if (!templateId) return presetId
  return presetMap.value[templateId]?.[presetId] ?? presetId
}

// Tab state
const activeTab = ref<'history' | 'retry-queue' | 'drift'>('history')

// Posters changed outside Simposter (backend/poster_drift.py)
interface DriftItem {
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
  const titles = `${rows.length} title${rows.length !== 1 ? 's' : ''}`
  const servers = `${copies.length} server cop${copies.length !== 1 ? 'ies' : 'y'}`
  if (what === 'resend' && !confirm(`Put Simposter's version back on ${servers} of ${titles}? This uploads to your servers.`)) return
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

// Retry queue state
const retryItems = ref<RetryQueueItem[]>([])
const retryLoading = ref(false)
const retryCount = ref(0)
const retryActionInProgress = ref<string | null>(null)

// Preview popup state (shared between history and retry queue)
const previewRecord = ref<HistoryRecord | null>(null)
const previewRetryItem = ref<RetryQueueItem | null>(null)
const previewPosition = ref({ x: 0, y: 0 })
const previewLoading = ref(false)
const previewError = ref<string | null>(null)
const previewImageUrl = ref<string | null>(null)
const previewTitle = ref<string | null>(null)
let hoverTimeout: ReturnType<typeof setTimeout> | null = null

// Filters
const selectedLibrary = ref<string>('all')
const selectedTemplate = ref<string>('all')
const selectedAction = ref<string>('all')
const selectedSource = ref<string>('all')
const selectedServer = ref<string>('all')
const titleSearch = ref<string>('')

// Map library IDs to display names
// Covers Plex mappings AND Jellyfin/Emby libraries (via Library Groups).
const getLibraryName = (libraryId: string | null): string => libraryLabel(libraryId)

// One option per library group (a group's Plex and Jellyfin/Emby libraries
// are the same "Movies"/"TV Shows" to the user), or per library when it isn't
// in a group. Value: "group:<id>" or the bare library id.
const libraryOptionFor = (libraryId: string): { value: string; label: string; ids: string[] } => {
  const id = String(libraryId)
  const group = (settings.libraryGroups.value || []).find(g =>
    (g.members || []).some(m => String(m.libraryId) === id))
  if (group) {
    return {
      value: `group:${group.id}`,
      label: group.name || getLibraryName(id),
      ids: (group.members || []).map(m => String(m.libraryId)),
    }
  }
  return { value: id, label: getLibraryName(id), ids: [id] }
}

const libraries = computed(() => {
  const opts = new Map<string, { value: string; label: string; ids: string[] }>()
  records.value.forEach(r => {
    if (!r.library_id) return
    const opt = libraryOptionFor(r.library_id)
    if (!opts.has(opt.value)) opts.set(opt.value, opt)
  })
  // Keep the selected option even when the fetched records no longer list it.
  const sel = selectedLibrary.value
  if (sel !== 'all' && !opts.has(sel)) {
    const groupId = sel.startsWith('group:') ? sel.slice(6) : null
    const group = groupId ? (settings.libraryGroups.value || []).find(g => g.id === groupId) : null
    if (group) opts.set(sel, { value: sel, label: group.name || groupId!, ids: (group.members || []).map(m => String(m.libraryId)) })
    else if (!groupId) opts.set(sel, libraryOptionFor(sel))
  }
  return Array.from(opts.values()).sort((a, b) => a.label.localeCompare(b.label))
})

const selectedLibraryIds = computed<string[] | null>(() => {
  const sel = selectedLibrary.value
  if (sel === 'all') return null
  const opt = libraries.value.find(o => o.value === sel)
  return opt ? opt.ids : [sel]
})

const templates = computed(() => {
  const tmpls = new Set<string>()
  records.value.forEach(r => {
    if (r.template_id) tmpls.add(r.template_id)
  })
  return Array.from(tmpls).sort()
})

// A genuinely separate dimension from the Action filter -- a Plex delivery
// can now come from either action="sent_to_plex" (the direct upload path)
// or action="sent_to_media_server" (the multi-server sync path, taken for a
// merged item displayed under a non-Plex identity, Quirk #110) with
// server_id='plex-1', so filtering by Action alone can no longer answer
// "show me everything that went to Plex." Options list every server_id ever
// seen in the fetched history (always including plex-1 if present, even
// though mediaServers may not explicitly list it), labeled via the same
// shared mediaServerLabel() helper used everywhere else a server_id needs
// a human name (Quirk #79). Only shown when there's more than one distinct
// server present -- matches this app's established "invisible for any
// single-server install" convention for every other multi-server control.
const serverFilterOptions = computed(() => {
  const ids = new Set<string>()
  records.value.forEach(r => {
    if (r.server_id) ids.add(r.server_id)
  })
  return Array.from(ids)
    .sort()
    .map(id => ({ id, label: mediaServerLabel(id, settings.mediaServers.value) }))
})

const filteredRecords = computed(() => {
  let filtered = records.value

  const libIds = selectedLibraryIds.value
  if (libIds) {
    filtered = filtered.filter(r => !!r.library_id && libIds.includes(String(r.library_id)))
  }

  if (selectedTemplate.value !== 'all') {
    filtered = filtered.filter(r => r.template_id === selectedTemplate.value)
  }

  if (selectedAction.value !== 'all') {
    filtered = filtered.filter(r => r.action === selectedAction.value)
  }

  if (selectedSource.value !== 'all') {
    filtered = filtered.filter(r => {
      if (selectedSource.value === 'auto') return r.source === 'auto' || r.source === 'auto_generate' || r.source === 'scheduled'
      return r.source === selectedSource.value
    })
  }

  if (selectedServer.value !== 'all') {
    filtered = filtered.filter(r => (r.server_id || 'plex-1') === selectedServer.value)
  }

  if (titleSearch.value.trim()) {
    const term = titleSearch.value.trim().toLowerCase()
    filtered = filtered.filter(r => r.title?.toLowerCase().includes(term))
  }

  return filtered
})

// One poster sent to several servers is written as one History row per
// server. Show those as a single row ("Sent to Plex + Jellyfin"): same title,
// year, template, preset, source and kind of action, on different servers,
// within a few minutes of each other. The Plex row (when there is one) is
// the one the preview and the title link use. Display only.
type HistoryRow = HistoryRecord & { servers: string[] }
const MERGE_WINDOW_MS = 5 * 60 * 1000
const actionKind = (action: string): string | null => {
  if (action === 'sent_to_plex' || action === 'sent_to_media_server') return 'sent'
  if (action === 'resent_to_plex' || action === 'resent_to_media_server') return 'resent'
  if (action === 'overlay_refresh' || action === 'overlay_removed' || action === 'overlay_only_sent') return action
  if (action === 'title_cards_sent') return action
  return null
}
// "Plex + Silo: S01E09 title card sent again (Sonarr replaced the file)" (v1.9.66).
const titleCardsLabel = (names: string, detail?: string | null) =>
  detail ? `${names}: ${detail}` : `Title cards sent to ${names}`
// The same show can have another name on another server ("Dig (2026)" on
// Plex, "DIG" on Jellyfin): merge on the name without case or a year.
const mergeTitle = (t?: string | null) => (t || '').toLowerCase().replace(/\s*\(\d{4}\)\s*/g, ' ').trim()
const recordTime = (r: HistoryRecord) => {
  const t = Date.parse(r.created_at.includes('T') || r.created_at.includes('Z') ? r.created_at : r.created_at.replace(' ', 'T') + 'Z')
  return isNaN(t) ? 0 : t
}
const displayRows = computed<HistoryRow[]>(() => {
  const rows: HistoryRow[] = []
  const open = new Map<string, { row: HistoryRow; time: number }>()
  for (const r of filteredRecords.value) {
    const server = r.server_id || 'plex-1'
    const kind = actionKind(r.action)
    if (!kind) {
      rows.push({ ...r, servers: [server] })
      continue
    }
    const key = [mergeTitle(r.title), r.year, r.template_id, r.preset_id, r.source, kind, r.detail || ''].join('|')
    const time = recordTime(r)
    const hit = open.get(key)
    if (hit && !hit.row.servers.includes(server) && Math.abs(hit.time - time) <= MERGE_WINDOW_MS) {
      hit.row.servers.push(server)
      if (server === 'plex-1') {
        // Use the Plex copy for the preview and the title link.
        Object.assign(hit.row, { ...r, servers: hit.row.servers, created_at: hit.row.created_at })
      }
      continue
    }
    const row: HistoryRow = { ...r, servers: [server] }
    rows.push(row)
    open.set(key, { row, time })
  }
  for (const row of rows) {
    row.servers.sort((a, b) => (a === 'plex-1' ? -1 : b === 'plex-1' ? 1 : 0))
  }
  return rows
})

const rowActionLabel = (row: HistoryRow) => {
  if (row.servers.length < 2) return getActionLabel(row)
  const names = row.servers.map(sid => mediaServerLabel(sid, settings.mediaServers.value)).join(' + ')
  switch (actionKind(row.action)) {
    case 'sent': return `Sent to ${names}`
    case 'resent': return `Resent to ${names}`
    case 'overlay_refresh': return `Overlay refreshed on ${names}`
    case 'overlay_removed': return `Overlays removed on ${names}`
    case 'overlay_only_sent': return `Overlays applied on ${names}`
    case 'title_cards_sent': return titleCardsLabel(names, row.detail)
    default: return getActionLabel(row)
  }
}

const fetchHistory = async () => {
  loading.value = true
  error.value = null
  try {
    const params = new URLSearchParams()
    if (selectedLibraryIds.value) {
      params.append('library_id', selectedLibraryIds.value.join(','))
    }
    if (selectedTemplate.value !== 'all') {
      params.append('template_id', selectedTemplate.value)
    }
    if (selectedAction.value !== 'all') {
      params.append('action', selectedAction.value)
    }
    params.append('limit', '500')

    const url = `${apiBase}/api/poster-history?${params.toString()}`
    const res = await fetch(url)

    if (!res.ok) {
      throw new Error(`Failed to fetch history: ${res.status}`)
    }

    const data = await res.json()
    records.value = data.records || []
  } catch (e: any) {
    error.value = e.message || 'Failed to load history'
    console.error('[HISTORY] Error fetching history:', e)
  } finally {
    loading.value = false
  }
}

const retryNextRun = ref<string | null>(null)

// What each reason means for the user: what the item is waiting for.
const getRetryReasonHelp = (reason: string | null): string => {
  switch (reason) {
    case 'no_logo': return 'Sent without a logo. Redone once TMDb/Fanart has one.'
    case 'logo_fallback': return 'Sent with the fallback preset (no logo yet). Redone with this preset once a logo exists.'
    case 'poster_fallback': return 'No poster matched the preset’s filter, so another was used. Redone once one matches.'
    case 'no_logo_and_poster_fallback': return 'Missing both a matching poster and a logo. Redone once both exist.'
    case 'manual_textless_pending': return 'Added by hand: redone once a textless poster exists.'
    case 'mediux_creator': return 'Redone if a higher-ranked MediUX creator posts a set.'
    default: return ''
  }
}

const fetchRetryQueue = async () => {
  retryLoading.value = true
  try {
    const res = await fetch(`${apiBase}/api/retry-queue`)
    if (!res.ok) throw new Error(`Failed to fetch retry queue: ${res.status}`)
    const data = await res.json()
    retryItems.value = data.items || []
    retryCount.value = data.pending_count || 0
    retryNextRun.value = data.next_run || null
  } catch (e: any) {
    console.error('[RETRY_QUEUE] Error:', e)
  } finally {
    retryLoading.value = false
  }
}

const switchToRetry = () => {
  activeTab.value = 'retry-queue'
  fetchRetryQueue()
}

const retryNow = async (rating_key: string) => {
  retryActionInProgress.value = rating_key
  try {
    const res = await fetch(`${apiBase}/api/retry-queue/${rating_key}/retry-now`, { method: 'POST' })
    if (!res.ok) throw new Error(`Retry failed: ${res.status}`)
    await fetchRetryQueue()
  } catch (e: any) {
    console.error('[RETRY_QUEUE] Retry failed:', e)
  } finally {
    retryActionInProgress.value = null
  }
}

const dismissItem = async (rating_key: string) => {
  retryActionInProgress.value = `dismiss_${rating_key}`
  try {
    const res = await fetch(`${apiBase}/api/retry-queue/${rating_key}`, { method: 'DELETE' })
    if (!res.ok) throw new Error(`Dismiss failed: ${res.status}`)
    await fetchRetryQueue()
  } catch (e: any) {
    console.error('[RETRY_QUEUE] Dismiss failed:', e)
  } finally {
    retryActionInProgress.value = null
  }
}

const getRetryReasonLabel = (reason: string | null): string => {
  switch (reason) {
    case 'no_logo': return 'No logo found'
    case 'logo_fallback': return 'Logo fallback used'
    case 'poster_fallback': return 'No textless poster'
    case 'no_logo_and_poster_fallback': return 'No logo + textless'
    case 'manual_textless_pending': return 'Waiting for textless poster (manual)'
    case 'mediux_creator': return 'Waiting for a better MediUX creator'
    default: return reason || 'Unknown'
  }
}

const getRetryReasonClass = (reason: string | null): string => {
  switch (reason) {
    case 'no_logo': return 'reason-logo'
    case 'logo_fallback': return 'reason-logo'
    case 'poster_fallback': return 'reason-poster'
    case 'no_logo_and_poster_fallback': return 'reason-both'
    case 'manual_textless_pending': return 'reason-poster'
    case 'mediux_creator': return 'reason-poster'
    default: return 'reason-unknown'
  }
}

const formatDate = computed(() => (timestamp: string) => {
  try {
    // Backend stores timestamps in UTC without timezone suffix
    // Append 'Z' to treat as UTC, or convert "YYYY-MM-DD HH:MM:SS" to ISO format
    let isoTimestamp = timestamp
    if (!timestamp.includes('T') && !timestamp.endsWith('Z')) {
      // Convert "2026-01-12 14:13:20" to "2026-01-12T14:13:20Z"
      isoTimestamp = timestamp.replace(' ', 'T') + 'Z'
    }

    const date = new Date(isoTimestamp)
    const timezone = settings.timezone.value || 'UTC'
    return date.toLocaleString('en-US', {
      timeZone: timezone,
      year: 'numeric',
      month: 'numeric',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      second: '2-digit',
      hour12: true
    })
  } catch {
    return timestamp
  }
})

// 'sent_to_media_server' (Quirk #112) is the multi-server sync path's own
// action -- distinct from 'sent_to_plex' (the direct upload, with its own
// label add/remove/retry-queue side effects, Quirk #110) so History can
// tell the two apart. Its label is derived from the row's own server_id via
// the shared mediaServerLabel() helper (also used by the editor's send
// picker, resend modal, TopNav badge -- Quirk #79) rather than a fixed
// string, so it reads "Sent to Jellyfin"/"Sent to <custom name>"/"Sent to
// Plex" correctly regardless of which server the row is actually for.
const getActionLabel = (record: HistoryRecord) => {
  switch (record.action) {
    case 'sent_to_plex':
      return 'Sent to Plex'
    case 'resent_to_plex':
      return 'Resent to Plex'
    case 'sent_to_media_server':
      return `Sent to ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'resent_to_media_server':
      return `Resent to ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'overlay_refresh':
      return `Overlay refreshed on ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'overlay_removed':
      return `Overlays removed on ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'overlay_only_sent':
      return `Overlays applied on ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'title_cards_sent':
      return titleCardsLabel(mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value), record.detail)
    case 'saved_local':
      return 'Saved Locally'
    case 'failed':
      return 'Failed'
    default:
      return record.action
  }
}

const getActionClass = (action: string) => {
  switch (action) {
    case 'sent_to_plex':
    case 'sent_to_media_server':
      return 'action-plex'
    case 'resent_to_plex':
    case 'resent_to_media_server':
    case 'overlay_refresh':
    case 'overlay_removed':
    case 'overlay_only_sent':
      return 'action-resent'
    case 'title_cards_sent':
      return 'action-plex'
    case 'saved_local':
      return 'action-local'
    case 'failed':
      return 'action-failed'
    default:
      return ''
  }
}

const getSourceLabel = (source: string | null) => {
  switch (source) {
    case 'auto':
    case 'auto_generate':
      return 'Auto'
    case 'batch':
      return 'Batch'
    case 'webhook':
      return 'Webhook'
    case 'manual':
      return 'Manual'
    case 'poster_import':
      return 'Import'
    case 'scheduled':
      return 'Scheduled'
    case 'overlay_refresh':
      return 'Refresh (manual)'
    case 'mediux_first':
      return 'MediUX first'
    case 'mediux_follow':
      return 'MediUX follow'
    default:
      return 'Manual'
  }
}

const getSourceClass = (source: string | null) => {
  switch (source) {
    case 'auto':
    case 'auto_generate':
    case 'scheduled':
      return 'source-auto'
    case 'batch':
      return 'source-batch'
    case 'webhook':
      return 'source-webhook'
    case 'manual':
      return 'source-manual'
    case 'poster_import':
      return 'source-batch'
    case 'mediux_first':
    case 'mediux_follow':
      return 'source-auto'
    default:
      return 'source-manual'
  }
}

const getFallbackInfo = (record: HistoryRecord): string | null => {
  const parts: string[] = []

  if (record.poster_fallback_used && record.poster_fallback_template) {
    // Shown as the fallback preset's name; the template only when there's no preset.
    const name = record.poster_fallback_preset
      ? resolvePresetName(record.poster_fallback_template, record.poster_fallback_preset)
      : templateLabel(record.poster_fallback_template)
    parts.push(`Poster: ${name}`)
  }

  if (record.logo_fallback_used && record.logo_fallback_template) {
    // Shown as the fallback preset's name; the template only when there's no preset.
    const name = record.logo_fallback_preset
      ? resolvePresetName(record.logo_fallback_template, record.logo_fallback_preset)
      : templateLabel(record.logo_fallback_template)
    parts.push(`Logo: ${name}`)
  }

  return parts.length > 0 ? parts.join(', ') : null
}

const hasFallback = (record: HistoryRecord): boolean => {
  return record.poster_fallback_used || record.logo_fallback_used
}

const clearFilters = () => {
  selectedLibrary.value = 'all'
  selectedTemplate.value = 'all'
  selectedAction.value = 'all'
  selectedSource.value = 'all'
  selectedServer.value = 'all'
  titleSearch.value = ''
}

// Check if a record can be previewed
const canPreview = (record: HistoryRecord): boolean => {
  // Can preview if we have a save_path (local file) or if it was sent to Plex (rating_key)
  return !!(record.save_path || ((record.action === 'sent_to_plex' || record.action === 'resent_to_plex' || record.action === 'sent_to_media_server' || record.action === 'resent_to_media_server' || record.action === 'overlay_refresh' || record.action === 'overlay_removed' || record.action === 'overlay_only_sent') && record.rating_key))
}

// Get the preview image URL for a record
const getPreviewUrl = (record: HistoryRecord): string | null => {
  // Always try the history preview endpoint first - it serves thumbnail or save_path
  // The backend saves thumbnails for sent_to_plex records now
  return `${apiBase}/api/poster-history/${record.id}/preview`
}

// v1.9.110: thumbnails whose file is gone fall back to an empty slot.
const brokenThumbs = ref(new Set<number>())
const markBrokenThumb = (id: number) => { const next = new Set(brokenThumbs.value); next.add(id); brokenThumbs.value = next }
// "Today 4:09 PM", "Yesterday 4:09 PM", "Dec 13, 10:11 PM", "Dec 13, 2025"
const shortDate = (timestamp: string): string => {
  try {
    const iso = !timestamp.includes('T') && !timestamp.endsWith('Z') ? timestamp.replace(' ', 'T') + 'Z' : timestamp
    const d = new Date(iso)
    const tz = settings.timezone.value || 'UTC'
    const day = (x: Date) => x.toLocaleDateString('en-CA', { timeZone: tz })
    const now = new Date()
    const time = d.toLocaleTimeString('en-US', { timeZone: tz, hour: 'numeric', minute: '2-digit' })
    if (day(d) === day(now)) return `Today ${time}`
    if (day(d) === day(new Date(now.getTime() - 86400000))) return `Yesterday ${time}`
    const sameYear = d.toLocaleDateString('en-US', { timeZone: tz, year: 'numeric' }) === now.toLocaleDateString('en-US', { timeZone: tz, year: 'numeric' })
    return sameYear
      ? `${d.toLocaleDateString('en-US', { timeZone: tz, month: 'short', day: 'numeric' })}, ${time}`
      : d.toLocaleDateString('en-US', { timeZone: tz, month: 'short', day: 'numeric', year: 'numeric' })
  } catch {
    return timestamp
  }
}

// Detect mobile/touch device
const isMobile = ref(false)
// Phones: the filters collapse behind one button; the count shows what's set.
const mobileFiltersOpen = ref(false)
const activeFilterCount = computed(() =>
  [titleSearch.value, selectedLibrary.value, selectedTemplate.value, selectedAction.value, selectedSource.value, selectedServer.value]
    .filter(v => v !== '' && v !== 'all' && v != null).length
)
const checkMobile = () => {
  isMobile.value = window.innerWidth <= 768 || 'ontouchstart' in window
}

// Show preview on hover (desktop) or click (mobile)
const showPreview = (record: HistoryRecord, event: MouseEvent) => {
  if (!canPreview(record)) return

  // Clear any existing timeout
  if (hoverTimeout) {
    clearTimeout(hoverTimeout)
  }

  // Small delay before showing preview (skip on mobile click)
  const delay = isMobile.value ? 0 : 200
  hoverTimeout = setTimeout(() => {
    previewRecord.value = record
    previewError.value = null
    previewLoading.value = true

    // Position the popup near the button
    const rect = (event.target as HTMLElement).getBoundingClientRect()

    // On mobile, center the popup
    if (isMobile.value) {
      previewPosition.value = {
        x: Math.max(10, (window.innerWidth - 200) / 2),
        y: Math.max(60, rect.top - 300)
      }
    } else {
      previewPosition.value = {
        x: rect.left - 220,  // Position to the left of the button
        y: rect.top - 100    // Position above the button slightly
      }
    }

    // Get the preview URL
    previewImageUrl.value = getPreviewUrl(record)
    if (previewImageUrl.value) {
      previewLoading.value = false
    } else {
      previewError.value = 'No preview available'
      previewLoading.value = false
    }
  }, delay)
}

// Toggle preview on click (for mobile)
const togglePreview = (record: HistoryRecord, event: MouseEvent) => {
  if (previewRecord.value?.id === record.id) {
    hidePreview()
  } else {
    showPreview(record, event)
  }
}

// Hide preview
const hidePreview = () => {
  if (hoverTimeout) {
    clearTimeout(hoverTimeout)
    hoverTimeout = null
  }
  previewRecord.value = null
  previewRetryItem.value = null
  previewImageUrl.value = null
  previewError.value = null
  previewTitle.value = null
}

// Show poster preview for retry queue items (shows current Plex poster)
const showRetryPreview = (item: RetryQueueItem, event: MouseEvent) => {
  if (hoverTimeout) clearTimeout(hoverTimeout)
  const delay = isMobile.value ? 0 : 200
  hoverTimeout = setTimeout(() => {
    previewRetryItem.value = item
    previewRecord.value = null
    previewTitle.value = item.title || item.rating_key
    previewError.value = null
    previewLoading.value = false

    const rect = (event.target as HTMLElement).getBoundingClientRect()
    previewPosition.value = isMobile.value
      ? { x: Math.max(10, (window.innerWidth - 200) / 2), y: Math.max(60, rect.top - 300) }
      : { x: rect.left - 220, y: rect.top - 100 }

    const path = item.media_type === 'tv' ? 'tv-show' : 'movie'
    previewImageUrl.value = `${apiBase}/api/${path}/${item.rating_key}/poster`
  }, delay)
}

const toggleRetryPreview = (item: RetryQueueItem, event: MouseEvent) => {
  if (previewRetryItem.value?.id === item.id) {
    hidePreview()
  } else {
    showRetryPreview(item, event)
  }
}

// Handle image load error
const handlePreviewError = () => {
  previewError.value = 'Failed to load preview'
  previewLoading.value = false
}

// Handle image load success
const handlePreviewLoad = () => {
  previewLoading.value = false
}

// Cleanup on unmount
onUnmounted(() => {
  if (hoverTimeout) {
    clearTimeout(hoverTimeout)
  }
  window.removeEventListener('resize', checkMobile)
})

onMounted(async () => {
  loadServerLibraryNames()
  // Check if mobile on mount
  checkMobile()
  window.addEventListener('resize', checkMobile)

  // Ensure settings are loaded before fetching history (for timezone)
  if (!settings.loaded.value) {
    await settings.load()
  }
  fetchHistory()
  // Opened from a grid "Changed" badge.
  if (router.currentRoute.value.query.tab === 'drift') switchToDrift()
  fetchPresetNames()
  // Load retry count for badge indicator (non-blocking)
  fetchRetryQueue()
  // Count for the Changed Outside Simposter tab badge
  fetchDrift()
})
</script>

<template>
  <div class="history-view">
    <div class="header">
      <h1 class="page-title">History</h1>
      <p class="subtitle">Every poster Simposter made or sent, by hand or automatically.</p>
    </div>

    <!-- Tab bar -->
    <div class="tab-bar">
      <button :class="['tab-btn', { active: activeTab === 'history' }]" @click="activeTab = 'history'">
        History
      </button>
      <button :class="['tab-btn', { active: activeTab === 'retry-queue' }]" @click="switchToRetry">
        Retry Queue
        <span v-if="retryCount > 0" class="retry-count-badge">{{ retryCount }}</span>
      </button>
      <button :class="['tab-btn', { active: activeTab === 'drift' }]" @click="switchToDrift">
        Changed Outside Simposter
        <span v-if="driftItems.length > 0" class="retry-count-badge">{{ driftItems.length }}</span>
      </button>
    </div>

    <!-- History tab -->
    <template v-if="activeTab === 'history'">
    <button type="button" class="mobile-filters-toggle" :aria-expanded="mobileFiltersOpen" @click="mobileFiltersOpen = !mobileFiltersOpen">
      <span>Filters</span>
      <span class="mobile-filters-summary">{{ activeFilterCount ? `${activeFilterCount} active` : 'none' }}</span>
      <span>{{ mobileFiltersOpen ? '▴' : '▾' }}</span>
    </button>
    <div class="filters" :class="{ 'mobile-open': mobileFiltersOpen }">
      <div class="filter-group">
        <label class="search-label">
          <span>Search</span>
          <input
            v-model="titleSearch"
            type="text"
            placeholder="Filter by title…"
            class="search-input"
          />
        </label>
        <label>
          <span>Library</span>
          <select v-model="selectedLibrary" @change="fetchHistory">
            <option value="all">All Libraries</option>
            <option v-for="lib in libraries" :key="lib.value" :value="lib.value">
              {{ lib.label }}
            </option>
          </select>
        </label>

        <label>
          <span>Template</span>
          <select v-model="selectedTemplate" @change="fetchHistory">
            <option value="all">All templates</option>
            <option v-for="tmpl in templates" :key="tmpl" :value="tmpl">
              {{ templateLabel(tmpl) }}
            </option>
          </select>
        </label>

        <label>
          <span>Action</span>
          <select v-model="selectedAction" @change="fetchHistory">
            <option value="all">All Actions</option>
            <option value="sent_to_plex">Sent to Plex</option>
            <option value="resent_to_plex">Resent to Plex</option>
            <option value="sent_to_media_server">Synced to Linked Server</option>
            <option value="resent_to_media_server">Resent to Linked Server</option>
            <option value="overlay_refresh">Overlay Refreshed</option>
            <option value="overlay_removed">Overlays Removed</option>
            <option value="overlay_only_sent">Overlays Applied</option>
            <option value="title_cards_sent">Title cards</option>
            <option value="saved_local">Saved Locally</option>
            <option value="failed">Failed</option>
          </select>
        </label>

        <label>
          <span>Source</span>
          <select v-model="selectedSource" @change="fetchHistory">
            <option value="all">All Sources</option>
            <option value="manual">Manual</option>
            <option value="batch">Batch</option>
            <option value="webhook">Webhook</option>
            <option value="auto">Auto</option>
            <option value="mediux_first">MediUX first</option>
            <option value="mediux_follow">MediUX follow</option>
          </select>
        </label>

        <label v-if="serverFilterOptions.length > 1">
          <span>Server</span>
          <select v-model="selectedServer">
            <option value="all">All Servers</option>
            <option v-for="opt in serverFilterOptions" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
          </select>
        </label>

        <button @click="clearFilters" class="btn-clear">
          Clear Filters
        </button>

        <button @click="fetchHistory" class="btn-refresh" :disabled="loading">
          {{ loading ? 'Loading...' : 'Refresh' }}
        </button>
      </div>
    </div>

    <div v-if="error" class="error-message">
      {{ error }}
    </div>

    <div v-if="loading && records.length === 0" class="loading">
      Loading history...
    </div>

    <div v-else-if="filteredRecords.length === 0" class="empty-state">
      <p>No poster generation history found.</p>
      <p class="hint">Start generating posters to see them here!</p>
    </div>

    <div v-else class="history-table-container">
      <div class="results-count">
        Showing {{ displayRows.length }} record{{ displayRows.length !== 1 ? 's' : '' }}
      </div>

      <!-- v1.9.110: seven columns that fit the page; server, season, fallback
           and file details sit under "What happened". -->
      <table class="history-table history-main-table">
        <thead>
          <tr>
            <th class="preview-th"><span class="sr-only">Preview</span></th>
            <th>Title</th>
            <th>What happened</th>
            <th>Library</th>
            <th>Preset</th>
            <th>Source</th>
            <th>When</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="record in displayRows" :key="record.id" :class="{ 'row-failed': record.action === 'failed' }">
            <td class="preview-cell">
              <button
                v-if="canPreview(record) && !brokenThumbs.has(record.id)"
                class="thumb-btn"
                :aria-label="`Preview ${record.title || 'poster'}`"
                @click="togglePreview(record, $event)"
                @mouseenter="!isMobile && showPreview(record, $event)"
                @mouseleave="!isMobile && hidePreview()"
              >
                <img :src="getPreviewUrl(record) || ''" alt="" loading="lazy" decoding="async" @error="markBrokenThumb(record.id)" />
              </button>
              <span v-else class="no-thumb" aria-hidden="true"></span>
            </td>
            <td class="title-cell">
              <button
                v-if="record.rating_key && record.library_id"
                class="btn-open-item"
                :title="`Open in editor`"
                @click="openItem(record.rating_key, record.library_id)"
              >{{ record.title || 'Unknown' }}</button>
              <span v-else>{{ record.title || 'Unknown' }}</span>
              <span v-if="record.year" class="cell-sub">{{ record.year }}</span>
            </td>
            <td class="action-cell">
              <span :class="['action-badge', getActionClass(record.action)]">
                {{ rowActionLabel(record) }}
              </span>
              <span v-if="record.error_message" class="cell-sub error-message-text" :title="record.error_message">{{ record.error_message }}</span>
              <span v-else-if="hasFallback(record)" class="cell-sub fallback-text" :title="getFallbackInfo(record) || ''">Fallback: {{ getFallbackInfo(record) }}</span>
              <span v-else-if="record.save_path" class="cell-sub path-text" :title="record.save_path">{{ record.save_path }}</span>
            </td>
            <td class="library-cell">
              {{ getLibraryName(record.library_id) }}
            </td>
            <td class="preset-cell">
              {{ resolvePresetName(record.template_id, record.preset_id) }}
              <span v-if="templateLabel(record.template_id)" class="cell-sub">{{ templateLabel(record.template_id) }}</span>
            </td>
            <td class="source-cell">
              <span :class="['source-badge', getSourceClass(record.source)]">
                {{ getSourceLabel(record.source) }}
              </span>
            </td>
            <td class="date-cell" :title="formatDate(record.created_at)">
              {{ shortDate(record.created_at) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    </template><!-- end history tab -->

    <!-- Retry Queue tab -->
    <template v-if="activeTab === 'retry-queue'">
      <div class="retry-queue-header">
        <div class="retry-queue-info">
          <span v-if="retryCount > 0" class="retry-pending-count">
            {{ retryCount }} item{{ retryCount !== 1 ? 's' : '' }} pending retry
          </span>
          <span v-else class="retry-pending-count retry-none">No items pending retry</span>
          <span class="retry-info-hint">
            <template v-if="retryNextRun">Next automatic check: {{ formatDate(retryNextRun) }}. Each item is redone with its own preset when the missing artwork appears.</template>
            <template v-else>Automatic retrying is off (Settings → Automation). Use Retry Now to try an item.</template>
          </span>
        </div>
        <button @click="fetchRetryQueue" class="btn-refresh" :disabled="retryLoading">
          {{ retryLoading ? 'Loading...' : 'Refresh' }}
        </button>
      </div>

      <div v-if="retryLoading && retryItems.length === 0" class="loading">
        Loading retry queue...
      </div>

      <div v-else-if="retryItems.length === 0" class="empty-state">
        <p>No items in the retry queue.</p>
        <p class="hint">When auto-generate or webhooks create a poster using a fallback (no logo or no textless poster found), the item is queued here for automatic retry.</p>
      </div>

      <div v-else class="history-table-container">
        <div class="results-count">
          {{ retryItems.length }} item{{ retryItems.length !== 1 ? 's' : '' }} in queue
        </div>
        <table class="history-table">
          <thead>
            <tr>
              <th class="preview-th">Preview</th>
              <th>Title</th>
              <th>Type</th>
              <th>Library</th>
              <th>Reason</th>
              <th>Attempts</th>
              <th>Last Tried</th>
              <th>Template / Preset</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in retryItems" :key="item.id">
              <td class="preview-cell">
                <button
                  class="btn-preview"
                  @click="toggleRetryPreview(item, $event)"
                  @mouseenter="!isMobile && showRetryPreview(item, $event)"
                  @mouseleave="!isMobile && hidePreview()"
                >View</button>
              </td>
              <td class="title-cell">
                <button
                  class="btn-open-item"
                  :title="`Open in editor`"
                  @click="openItem(item.rating_key, item.library_id, item.media_type)"
                >{{ item.title || item.rating_key }}</button>
              </td>
              <td class="year-cell">{{ item.media_type === 'tv' ? 'TV' : 'Movie' }}</td>
              <td class="library-cell">{{ getLibraryName(item.library_id) }}</td>
              <td>
                <span :class="['reason-badge', getRetryReasonClass(item.reason)]">
                  {{ getRetryReasonLabel(item.reason) }}
                </span>
                <div v-if="getRetryReasonHelp(item.reason)" class="retry-reason-help">{{ getRetryReasonHelp(item.reason) }}</div>
                <div v-if="item.creator_wait" class="creator-wait-note">
                  {{ item.reason === 'mediux_creator' ? 'Now' : 'Also waiting for a better MediUX creator; now' }}:
                  {{ item.sent_creator || item.sent_source || 'none' }}
                </div>
              </td>
              <td class="year-cell">{{ item.retry_count }}</td>
              <td class="date-cell">
                {{ item.last_attempted_at ? formatDate(item.last_attempted_at) : 'Not yet' }}
              </td>
              <td class="year-cell">{{ templateLabel(item.template_id) }} / {{ resolvePresetName(item.template_id, item.preset_id) }}</td>
              <td>
                <span :class="['action-badge', item.status === 'pending' ? 'action-plex' : 'action-local']">
                  {{ item.status }}
                </span>
              </td>
              <td class="actions-cell">
                <button
                  class="btn-retry-now"
                  :disabled="retryActionInProgress === item.rating_key"
                  @click="retryNow(item.rating_key)"
                >
                  {{ retryActionInProgress === item.rating_key ? '...' : 'Retry Now' }}
                </button>
                <button
                  class="btn-dismiss"
                  :disabled="retryActionInProgress === `dismiss_${item.rating_key}`"
                  @click="dismissItem(item.rating_key)"
                >
                  Dismiss
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template><!-- end retry-queue tab -->

    <!-- Changed outside Simposter -->
    <template v-if="activeTab === 'drift'">
      <div class="retry-queue-header">
        <div class="retry-queue-info">
          <span class="retry-pending-count" :class="{ 'retry-none': driftItems.length === 0 }">
            {{ driftItems.length ? `${driftItems.length} item${driftItems.length !== 1 ? 's' : ''} changed outside Simposter` : 'Nothing changed outside Simposter' }}
          </span>
          <span class="retry-info-hint">
            Simposter notices when art it sent was changed on the server since, for example by Kometa or by hand. {{ driftTracked }} tracked.
          </span>
        </div>
        <button @click="fetchDrift" class="btn-refresh" :disabled="driftLoading">
          {{ driftLoading ? 'Loading...' : 'Refresh' }}
        </button>
      </div>

      <div class="drift-setting">
        <label>
          <span>When a scan finds a changed poster, logo or backdrop</span>
          <select :value="driftAction" @change="setDriftAction(($event.target as HTMLSelectElement).value)">
            <option v-for="a in DRIFT_ACTIONS" :key="a.value" :value="a.value">{{ a.label }}</option>
          </select>
        </label>
        <small>{{ driftHint }} Saved right away. A library can have its own choice in Settings → Libraries.</small>
      </div>

      <div v-if="driftItems.length > 0" class="drift-toolbar">
        <div class="drift-view-toggle" role="group" aria-label="View">
          <button :class="{ active: driftView === 'cards' }" @click="setDriftView('cards')">Cards</button>
          <button :class="{ active: driftView === 'list' }" @click="setDriftView('list')">List</button>
        </div>
        <template v-if="driftView === 'list'">
          <button class="drift-link-btn" :disabled="driftLocked" @click="selectAllDrift">Select all</button>
          <button v-if="driftSelected.size" class="drift-link-btn" :disabled="driftLocked" @click="clearDriftSelection">Clear</button>
        </template>
      </div>

      <div v-if="driftView === 'list' && (driftSelected.size > 0 || driftBulk)" class="drift-bulk-bar">
        <span v-if="driftBulk" class="drift-bulk-count">
          {{ driftBulk.what === 'resend' ? 'Putting back' : 'Keeping' }} {{ driftBulk.done }} / {{ driftBulk.total }}…
        </span>
        <span v-else class="drift-bulk-count">
          {{ selectedDriftRows.length }} title{{ selectedDriftRows.length !== 1 ? 's' : '' }}
          ({{ selectedDriftCopies }} cop{{ selectedDriftCopies !== 1 ? 'ies' : 'y' }})
        </span>
        <button class="btn-retry-now" :disabled="driftLocked" @click="driftBulkRun('resend')">Put Simposter's back</button>
        <button class="btn-dismiss" :disabled="driftLocked" title="Keep the server's version and stop reporting these changes" @click="driftBulkRun('dismiss')">Keep server's</button>
      </div>

      <p v-if="driftMessage" class="drift-message">{{ driftMessage }}</p>

      <div v-if="driftLoading && driftItems.length === 0" class="loading">Loading...</div>
      <div v-else-if="driftItems.length === 0" class="empty-state">
        <p>Nothing changed outside Simposter.</p>
        <p class="hint">Only art Simposter sent is tracked, and it's checked when a scan sees the server's copy change.</p>
      </div>
      <template v-else>
      <details v-for="group in driftGroups" :key="group.key" class="drift-group" open>
        <summary class="drift-group-head">
          <span class="drift-group-name">{{ group.name }}</span>
          <span class="drift-group-count">{{ group.count }}</span>
        </summary>
        <div v-for="t in group.types" :key="t.type" class="drift-type">
          <h4 class="drift-type-head">
            <input v-if="driftView === 'list'" type="checkbox" class="drift-check" :checked="allRowsSelected(t.rows)"
              :disabled="driftLocked" :title="`Select all ${DRIFT_ASSET_PLURAL[t.type]?.toLowerCase()} here`" @change="toggleDriftRows(t.rows)" />
            {{ DRIFT_ASSET_PLURAL[t.type] }} <span>{{ driftView === 'list' ? t.rows.length : t.items.length }}</span>
          </h4>
          <div v-if="driftView === 'cards'" class="drift-grid">
            <DriftCopyCard v-for="item in t.items" :key="driftKey(item)"
              :title="item.title" :asset-label="DRIFT_ASSET_LABELS[driftAsset(item)] || ''"
              :meta="`${driftServerName(item)} · noticed ${formatDate(item.drift_detected_at)}${item.drift_action === 'resend' ? ' · re-send was tried' : ''}`"
              :sent-url="driftSentUrl(item)" :current-url="driftCurrentUrl(item)" :wide="driftAsset(item) !== 'poster'"
              :busy="driftCopyBusy(item)" :disabled="driftLocked"
              :keep-title="`Keep the server's ${driftAssetWord(item)} and stop reporting this change`"
              @resend="driftDo(item, 'resend')" @dismiss="driftDo(item, 'dismiss')" />
          </div>
          <div v-else class="drift-list">
            <div v-for="row in t.rows" :key="row.key" class="drift-row-wrap" :class="{ selected: driftSelected.has(row.key) }">
              <div class="drift-row">
                <input type="checkbox" class="drift-check" :checked="driftSelected.has(row.key)" :disabled="driftLocked"
                  @change="toggleDriftKey('selected', row.key)" />
                <div class="drift-row-thumbs" :class="{ wide: row.asset !== 'poster' }">
                  <img :src="driftSentUrl(row.copies[0]!)" alt="" loading="lazy" title="Simposter sent"
                    @error="($event.target as HTMLImageElement).style.visibility = 'hidden'" />
                  <img :src="driftCurrentUrl(row.copies[0]!)" alt="" loading="lazy" title="On the server now" />
                </div>
                <button class="drift-row-main" @click="toggleDriftKey('expanded', row.key)">
                  <span class="drift-row-title">{{ row.title }}</span>
                  <span class="drift-row-meta">
                    <span v-for="c in row.copies" :key="driftKey(c)" class="drift-server-tag">{{ driftServerName(c) }}</span>
                    <span>noticed {{ formatDate(row.latest) }}</span>
                  </span>
                </button>
                <button class="drift-expand" :aria-expanded="driftExpanded.has(row.key)" :title="driftExpanded.has(row.key) ? 'Hide servers' : 'Show each server'"
                  @click="toggleDriftKey('expanded', row.key)">{{ driftExpanded.has(row.key) ? '\u25BE' : '\u25B8' }}</button>
              </div>
              <div v-if="driftExpanded.has(row.key)" class="drift-grid drift-row-copies">
                <DriftCopyCard v-for="item in row.copies" :key="driftKey(item)" :show-title="false"
                  :title="item.title" :asset-label="DRIFT_ASSET_LABELS[driftAsset(item)] || ''"
                  :meta="`${driftServerName(item)} · noticed ${formatDate(item.drift_detected_at)}${item.drift_action === 'resend' ? ' · re-send was tried' : ''}`"
                  :sent-url="driftSentUrl(item)" :current-url="driftCurrentUrl(item)" :wide="driftAsset(item) !== 'poster'"
                  :busy="driftCopyBusy(item)" :disabled="driftLocked"
                  :keep-title="`Keep the server's ${driftAssetWord(item)} and stop reporting this change`"
                  @resend="driftDo(item, 'resend')" @dismiss="driftDo(item, 'dismiss')" />
              </div>
            </div>
          </div>
        </div>
      </details>
      </template>
    </template>

    <!-- Preview Popup -->
    <Teleport to="body">
      <!-- Mobile backdrop -->
      <div v-if="(previewRecord || previewRetryItem) && isMobile" class="preview-backdrop" @click="hidePreview"></div>
      <div
        v-if="previewRecord || previewRetryItem"
        class="preview-popup"
        :style="{
          left: `${previewPosition.x}px`,
          top: `${previewPosition.y}px`
        }"
      >
        <button v-if="isMobile" class="preview-close" @click="hidePreview">✕</button>
        <div class="preview-content">
          <div v-if="previewLoading" class="preview-loading">
            Loading...
          </div>
          <div v-else-if="previewError" class="preview-error">
            {{ previewError }}
          </div>
          <img
            v-else-if="previewImageUrl"
            :src="previewImageUrl"
            :alt="previewRecord?.title || 'Poster preview'"
            class="preview-image"
            @error="handlePreviewError"
            @load="handlePreviewLoad"
          />
        </div>
        <div class="preview-title">{{ previewRecord?.title ?? previewTitle }}</div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.history-view {
  padding: 24px;
  max-width: 1600px;
  margin: 0 auto;
}

.header {
  margin-bottom: 24px;
}

.header h1 {
  margin: 0 0 8px 0;
  font-size: 28px;
  font-weight: 600;
  color: var(--text-primary);
}

.subtitle {
  margin: 0;
  color: var(--text-secondary);
  font-size: var(--fs-body);
}

.filters {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 24px;
}

.filter-group {
  display: flex;
  gap: 16px;
  align-items: flex-end;
  flex-wrap: wrap;
}

.filter-group label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 180px;
}

.search-label {
  min-width: 220px !important;
}

.search-input {
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.search-input:focus {
  outline: none;
  border-color: var(--accent, #3dd6b7);
  background: rgba(255, 255, 255, 0.08);
}

.filter-group label span {
  font-size: var(--fs-small);
  font-weight: 500;
  color: var(--text-secondary);
}

.filter-group select {
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
}

.filter-group select:hover {
  background: rgba(255, 255, 255, 0.08);
}

.btn-clear,
.btn-refresh {
  padding: 8px 16px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  height: 36px;
  margin-top: auto;
}

.btn-clear:hover,
.btn-refresh:hover {
  background: rgba(255, 255, 255, 0.1);
}

.btn-refresh:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.error-message {
  padding: 16px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 8px;
  color: #ef4444;
  margin-bottom: 24px;
}

.loading {
  text-align: center;
  padding: 48px;
  color: var(--text-secondary);
  font-size: var(--fs-lead);
}

.empty-state {
  text-align: center;
  padding: 64px 24px;
  color: var(--text-secondary);
}

.empty-state p {
  margin: 0 0 8px 0;
  font-size: var(--fs-lead);
}

.empty-state .hint {
  font-size: var(--fs-body);
  color: var(--text-tertiary);
}

.results-count {
  margin-bottom: 12px;
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.history-table-container {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}

.history-table {
  width: 100%;
  border-collapse: collapse;
}

.history-table thead {
  background: rgba(255, 255, 255, 0.05);
}

.history-table th {
  text-align: left;
  padding: 12px 16px;
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border);
}

.history-table td {
  padding: 12px 16px;
  font-size: var(--fs-body);
  color: var(--text-primary);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.history-table tbody tr:hover {
  background: rgba(255, 255, 255, 0.03);
}

.history-table tbody tr:last-child td {
  border-bottom: none;
}

.date-cell {
  white-space: nowrap;
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.title-cell {
  font-weight: 500;
  max-width: 300px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.btn-open-item {
  background: none;
  border: none;
  padding: 0;
  margin: 0;
  font: inherit;
  font-weight: 500;
  color: var(--accent, #3dd6b7);
  cursor: pointer;
  text-align: left;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
  display: block;
  transition: opacity 0.15s;
}

.btn-open-item:hover {
  opacity: 0.75;
  text-decoration: underline;
}

.year-cell,
.library-cell,
.template-cell,
.preset-cell {
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.source-cell,
.action-cell {
  white-space: nowrap;
}

.source-badge,
.action-badge {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: var(--fs-meta);
  font-weight: 500;
}

.source-auto {
  background: rgba(34, 197, 94, 0.15);
  color: #22c55e;
}

.source-batch {
  background: rgba(168, 85, 247, 0.15);
  color: #a855f7;
}

.source-webhook {
  background: rgba(14, 165, 233, 0.15);
  color: #0ea5e9;
}

.source-manual {
  background: rgba(148, 163, 184, 0.15);
  color: #94a3b8;
}

.action-plex {
  background: rgba(229, 160, 13, 0.15);
  color: #e5a00d;
}

.action-resent {
  background: rgba(139, 92, 246, 0.15);
  color: #a78bfa;
}

.action-local {
  background: rgba(59, 130, 246, 0.15);
  color: #3b82f6;
}

.action-failed {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
}

.row-failed td {
  background: rgba(239, 68, 68, 0.04);
}

.error-message-text {
  color: #ef4444;
  font-size: var(--fs-small);
  max-width: 260px;
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: help;
}

.fallback-cell {
  max-width: 200px;
  font-size: var(--fs-meta);
}

.fallback-badge {
  display: inline-block;
  padding: 4px 8px;
  background: rgba(251, 146, 60, 0.15);
  color: #fb923c;
  border-radius: 6px;
  font-size: var(--fs-caption);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 180px;
  cursor: help;
}

.no-fallback {
  color: var(--text-tertiary);
}

.path-cell {
  max-width: 250px;
}

.path-text {
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: var(--fs-meta);
  color: var(--text-tertiary);
  font-family: var(--font-mono);
}

/* Preview button and popup styles */
.preview-th {
  width: 70px;
  text-align: center;
}

.preview-cell {
  text-align: center;
  width: 70px;
}

.btn-preview {
  padding: 4px 10px;
  border: 1px solid rgba(61, 214, 183, 0.4);
  border-radius: 4px;
  background: rgba(61, 214, 183, 0.1);
  color: #3dd6b7;
  font-size: var(--fs-caption);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-preview:hover {
  background: rgba(61, 214, 183, 0.2);
  border-color: rgba(61, 214, 183, 0.6);
}

.no-preview {
  color: var(--text-tertiary);
  font-size: var(--fs-meta);
}

.preview-popup {
  position: fixed;
  z-index: 10000;
  background: var(--bg-secondary, #1a1a2e);
  border: 1px solid var(--border, #333);
  border-radius: 8px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
  padding: 8px;
  pointer-events: none;
  animation: fadeIn 0.15s ease-out;
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}

.preview-content {
  width: 180px;
  height: 270px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 4px;
  overflow: hidden;
}

.preview-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 4px;
}

.preview-loading,
.preview-error {
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  text-align: center;
  padding: 12px;
}

.preview-error {
  color: #ef4444;
}

.preview-title {
  margin-top: 6px;
  font-size: var(--fs-caption);
  color: var(--text-secondary);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 180px;
}

.preview-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.6);
  z-index: 9999;
  backdrop-filter: blur(2px);
}

.preview-close {
  position: absolute;
  top: -10px;
  right: -10px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--bg-secondary, #1a1a2e);
  border: 1px solid var(--border, #333);
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 1;
}

.preview-close:hover {
  background: rgba(239, 68, 68, 0.2);
  border-color: #ef4444;
  color: #ef4444;
}

/* Tab bar */
.tab-bar {
  margin-bottom: 20px;
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  max-width: 100%;
  overflow-x: auto;
}

.tab-btn {
  padding: 6px 14px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: var(--fs-small);
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.12s, color 0.12s;
}

.tab-btn:hover {
  color: var(--text-primary);
}

.tab-btn.active {
  background: var(--surface-soft);
  color: var(--text-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
}

.retry-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 10px;
  background: rgba(239, 68, 68, 0.8);
  color: #fff;
  font-size: var(--fs-caption);
  font-weight: 600;
}

/* Retry queue styles */
.drift-setting {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0 0 14px;
}
.drift-setting label { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: var(--fs-body); }
.drift-setting select {
  padding: 6px 10px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  color: var(--text-primary);
}
.drift-setting small, .drift-meta { color: var(--text-secondary, #9aa4b2); font-size: var(--fs-small); }
.drift-message { margin: 0 0 12px; font-size: var(--fs-body); }
.drift-group { margin-bottom: 14px; border: 1px solid var(--border, #2a2f3e); border-radius: 10px; padding: 10px 14px; background: rgba(255, 255, 255, 0.015); }
.drift-group-head { display: flex; align-items: center; gap: 8px; cursor: pointer; list-style: none; font-weight: 600; color: var(--text-primary, #fff); }
.drift-group-head::-webkit-details-marker { display: none; }
.drift-group-head::before { content: '\25B8'; color: var(--text-secondary, #8b95a7); transition: transform 0.15s; }
.drift-group[open] > .drift-group-head::before { transform: rotate(90deg); }
.drift-group-count, .drift-type-head span { font-size: var(--fs-caption); font-weight: 600; padding: 1px 7px; border-radius: 999px; background: rgba(61, 214, 183, 0.12); color: var(--accent, #3dd6b7); }
.drift-type { margin-top: 12px; }
.drift-type-head { margin: 0 0 8px; font-size: var(--fs-small); font-weight: 600; color: var(--text-secondary, #9aa4b2); display: flex; align-items: center; gap: 6px; }
.drift-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }
.drift-toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 0 0 12px; }
.drift-view-toggle { display: inline-flex; border: 1px solid var(--border, #2a2f3e); border-radius: 8px; overflow: hidden; }
.drift-view-toggle button { padding: 5px 14px; background: transparent; border: none; color: var(--text-secondary, #9aa4b2); font-size: var(--fs-small); cursor: pointer; }
.drift-view-toggle button.active { background: rgba(61, 214, 183, 0.15); color: var(--accent, #3dd6b7); font-weight: 600; }
.drift-link-btn { background: none; border: none; color: var(--accent, #3dd6b7); font-size: var(--fs-small); cursor: pointer; padding: 4px 2px; }
.drift-link-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.drift-bulk-bar {
  position: sticky; top: 0; z-index: 5;
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 10px 14px; margin: 0 0 12px;
  border: 1px solid rgba(61, 214, 183, 0.35); border-radius: 10px;
  background: var(--surface, #151a26);
}
.drift-bulk-count { font-size: var(--fs-body); font-weight: 600; margin-right: auto; }
.drift-check { width: 16px; height: 16px; accent-color: var(--accent, #3dd6b7); cursor: pointer; flex-shrink: 0; }
.drift-list { display: flex; flex-direction: column; gap: 6px; }
.drift-row-wrap { border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 10px; background: rgba(255, 255, 255, 0.02); }
.drift-row-wrap.selected { border-color: rgba(61, 214, 183, 0.45); background: rgba(61, 214, 183, 0.05); }
.drift-row { display: flex; align-items: center; gap: 12px; padding: 8px 10px; }
.drift-row-thumbs { display: flex; gap: 4px; flex-shrink: 0; }
.drift-row-thumbs img { width: 36px; height: 54px; object-fit: cover; border-radius: 4px; background: rgba(0, 0, 0, 0.3); }
.drift-row-thumbs.wide img { width: 64px; height: 36px; object-fit: contain; }
.drift-row-main { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; gap: 4px; background: none; border: none; padding: 0; color: inherit; text-align: left; cursor: pointer; }
.drift-row-title { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
.drift-row-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: var(--fs-meta); color: var(--text-secondary, #9aa4b2); }
.drift-server-tag { padding: 1px 7px; border-radius: 999px; background: rgba(255, 255, 255, 0.07); color: var(--text-primary, #e5e7eb); font-size: var(--fs-caption); }
.drift-expand { background: none; border: none; color: var(--text-secondary, #9aa4b2); font-size: var(--fs-lead); cursor: pointer; padding: 4px 8px; }
.drift-row-copies { padding: 0 10px 10px; }

.retry-queue-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.retry-queue-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.retry-pending-count {
  font-size: var(--fs-body);
  font-weight: 500;
  color: var(--text-primary);
}

.retry-none {
  color: var(--text-secondary);
}

.retry-info-hint {
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.actions-cell {
  display: flex;
  gap: 6px;
  white-space: nowrap;
}

.btn-retry-now {
  padding: 5px 12px;
  border: 1px solid rgba(61, 214, 183, 0.4);
  border-radius: 4px;
  background: rgba(61, 214, 183, 0.1);
  color: #3dd6b7;
  font-size: var(--fs-meta);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-retry-now:hover:not(:disabled) {
  background: rgba(61, 214, 183, 0.2);
  border-color: rgba(61, 214, 183, 0.6);
}

.btn-retry-now:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-dismiss {
  padding: 5px 12px;
  border: 1px solid rgba(148, 163, 184, 0.3);
  border-radius: 4px;
  background: rgba(148, 163, 184, 0.08);
  color: #94a3b8;
  font-size: var(--fs-meta);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-dismiss:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.1);
  border-color: rgba(239, 68, 68, 0.4);
  color: #ef4444;
}

.btn-dismiss:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.retry-reason-help {
  margin-top: 4px;
  font-size: var(--fs-meta);
  color: var(--text-secondary, #9aa);
  max-width: 280px;
}

.reason-badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 10px;
  font-size: var(--fs-meta);
  font-weight: 500;
  white-space: nowrap;
}

.reason-logo {
  background: rgba(251, 146, 60, 0.15);
  color: #fb923c;
}

.reason-poster {
  background: rgba(168, 85, 247, 0.15);
  color: #a855f7;
}

.reason-both {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
}

.reason-unknown {
  background: rgba(148, 163, 184, 0.15);
  color: #94a3b8;
}

/* Mobile Responsive Styles */
@media (max-width: 1024px) {
  .history-view {
    padding: 16px;
  }

  .header h1 {
    font-size: var(--fs-heading);
  }

  .filter-group {
    gap: 12px;
  }

  .filter-group label {
    min-width: 140px;
    flex: 1;
  }

  .history-table-container {
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }

  .history-table {
    min-width: 1200px;
  }

  .history-table th,
  .history-table td {
    padding: 10px 12px;
  }
}

@media (max-width: 768px) {
  .history-view {
    padding: 12px;
  }

  .header {
    margin-bottom: 16px;
  }

  .header h1 {
    font-size: var(--fs-heading);
  }

  .subtitle {
    font-size: var(--fs-small);
  }

  .filters {
    padding: 12px;
    margin-bottom: 16px;
  }

  .filter-group {
    flex-direction: column;
    gap: 10px;
  }

  .filter-group label {
    width: 100%;
    min-width: unset;
  }

  .filter-group select {
    width: 100%;
  }

  .btn-clear,
  .btn-refresh {
    width: 100%;
    justify-content: center;
  }

  .history-table-container {
    border-radius: 6px;
  }

  .history-table {
    min-width: 900px;
  }

  .history-table th,
  .history-table td {
    padding: 8px 10px;
    font-size: var(--fs-meta);
  }

  .title-cell {
    max-width: 150px;
  }

  .path-cell {
    max-width: 150px;
  }

  .fallback-cell {
    max-width: 120px;
  }

  .results-count {
    font-size: var(--fs-meta);
    margin-bottom: 8px;
  }
}

@media (max-width: 480px) {
  .history-view {
    padding: 8px;
  }

  .header h1 {
    font-size: var(--fs-title);
  }

  .filters {
    padding: 10px;
  }

  .history-table {
    min-width: 800px;
  }

  .history-table th,
  .history-table td {
    padding: 6px 8px;
    font-size: var(--fs-caption);
  }

  .source-badge,
  .action-badge {
    padding: 3px 8px;
    font-size: var(--fs-caption);
  }

  .fallback-badge {
    font-size: var(--fs-caption);
    padding: 3px 6px;
  }

  .btn-preview,
  .btn-retry-now,
  .btn-dismiss {
    padding: 3px 8px;
    font-size: var(--fs-caption);
  }

  .tab-bar {
    overflow-x: auto;
  }

  /* Mobile preview popup - show as modal on click */
  .preview-popup {
    position: fixed;
    top: 50% !important;
    left: 50% !important;
    transform: translate(-50%, -50%);
    z-index: 10001;
    pointer-events: auto;
  }

  .preview-content {
    width: 160px;
    height: 240px;
  }

  .preview-title {
    max-width: 160px;
  }
}

.mobile-filters-toggle {
  display: none;
}

/* Phones: filters behind a button, and each history row as a small card
   (title, date, badges) instead of a 1200px table scrolled sideways. */
@media (max-width: 600px) {
  .mobile-filters-toggle {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    margin-bottom: 10px;
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.04);
    color: var(--text-primary);
    font-size: var(--fs-body);
    font-weight: 600;
    cursor: pointer;
  }

  .mobile-filters-summary {
    flex: 1;
    text-align: right;
    font-size: var(--fs-meta);
    font-weight: 400;
    color: var(--text-secondary);
  }

  .filters:not(.mobile-open) {
    display: none;
  }

  .history-main-table.history-table {
    min-width: 0;
  }

  .history-main-table thead {
    display: none;
  }

  .history-main-table,
  .history-main-table tbody {
    display: block;
  }

  .history-main-table tr {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 8px;
    padding: 10px 4px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  }

  .history-main-table td {
    display: block;
    padding: 0;
    border: none;
    font-size: var(--fs-meta);
  }

  .history-main-table .title-cell {
    order: 1;
    flex: 1 1 0;
    min-width: 0;
    font-size: var(--fs-body);
    font-weight: 600;
  }

  .history-main-table .preview-cell {
    order: 2;
  }

  .history-main-table .date-cell {
    order: 3;
    flex-basis: 100%;
    color: var(--text-secondary);
  }

  .history-main-table .action-cell { order: 4; }
  .history-main-table .source-cell { order: 5; }
  .history-main-table .library-cell { order: 6; color: var(--text-secondary); }
  .history-main-table .preset-cell { order: 7; color: var(--text-secondary); }
  .history-main-table .fallback-cell { order: 8; }

  .history-main-table .year-cell,
  .history-main-table .template-cell,
  .history-main-table .fallback-cell:has(.no-fallback) {
    display: none;
  }

  .history-main-table .path-cell {
    order: 9;
    flex-basis: 100%;
    color: var(--text-secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .history-main-table .path-cell:not(:has(.error-message-text, .path-text)) {
    display: none;
  }
}

.creator-wait-note {
  margin-top: 4px;
  font-size: var(--fs-meta);
  color: var(--text-muted, #888);
}

/* v1.9.110: the History table fits the page. */
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.history-main-table td { vertical-align: middle; }
.history-main-table .preview-cell { width: 44px; padding-right: 4px; }
.thumb-btn { display: block; width: 32px; height: 48px; padding: 0; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; background: rgba(255, 255, 255, 0.04); cursor: zoom-in; }
.thumb-btn img { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb-btn:hover { border-color: var(--accent); }
.no-thumb { display: block; width: 32px; height: 48px; border: 1px dashed var(--border); border-radius: 4px; }
.cell-sub { display: block; margin-top: 3px; font-size: var(--fs-meta); color: var(--text-secondary); max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-main-table .action-cell .cell-sub.error-message-text { color: #f87171; }
.history-main-table .fallback-text { color: #fbbf24; }
.history-main-table .date-cell { white-space: nowrap; }
.history-main-table .action-badge { white-space: normal; display: inline-block; max-width: 300px; line-height: 1.35; }
.history-main-table .library-cell, .history-main-table .source-cell { white-space: nowrap; }
.history-main-table .preset-cell { white-space: nowrap; }
.history-table-container { overflow-x: auto; }
/* Filters: one row, labels kept for screen readers. */
@media (min-width: 769px) {
  .filters { padding: 10px 12px; margin-bottom: 14px; }
  .filter-group { gap: 8px; align-items: center; }
  .filter-group label { min-width: 0; }
  .filter-group label > span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .filter-group .search-label { flex: 1 1 220px; min-width: 180px !important; }
  .filter-group select, .search-input { padding: 7px 10px; font-size: var(--fs-small); }
  .btn-clear, .btn-refresh { padding: 7px 12px; font-size: var(--fs-small); }
}
@media (max-width: 600px) {
  .history-main-table .preview-cell { order: 2; width: auto; padding: 0; }
  .history-main-table .title-cell .cell-sub { display: inline; margin-left: 6px; }
  .history-main-table .action-cell { flex-basis: 100%; }
  .history-main-table .action-cell .cell-sub { max-width: 100%; }
  .history-main-table .preset-cell .cell-sub { display: none; }
  .tab-bar { overflow-x: auto; flex-wrap: nowrap; }
  .tab-bar > * { flex: none; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .error-message { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .btn-open-item { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .source-auto { color: color-mix(in srgb, #22c55e 55%, black); }
:root[data-theme='light'] .source-batch { color: color-mix(in srgb, #a855f7 55%, black); }
:root[data-theme='light'] .source-webhook { color: color-mix(in srgb, #0ea5e9 55%, black); }
:root[data-theme='light'] .source-manual { color: var(--text-secondary); }
:root[data-theme='light'] .action-plex { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .action-resent { color: var(--text-secondary); }
:root[data-theme='light'] .action-local { color: color-mix(in srgb, #3b82f6 55%, black); }
:root[data-theme='light'] .action-failed { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .error-message-text { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .fallback-badge { color: color-mix(in srgb, #fb923c 55%, black); }
:root[data-theme='light'] .btn-preview { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .preview-error { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .preview-close:hover { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .drift-group-count,
:root[data-theme='light'] .drift-type-head span { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .drift-view-toggle button.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .drift-link-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-retry-now { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .btn-dismiss { color: var(--text-secondary); }
:root[data-theme='light'] .btn-dismiss:hover:not(:disabled) { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .reason-logo { color: color-mix(in srgb, #fb923c 55%, black); }
:root[data-theme='light'] .reason-poster { color: color-mix(in srgb, #a855f7 55%, black); }
:root[data-theme='light'] .reason-both { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .reason-unknown { color: var(--text-secondary); }
</style>
