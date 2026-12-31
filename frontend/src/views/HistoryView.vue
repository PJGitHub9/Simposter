<script setup lang="ts">
import { posterThumbUrl } from '@/services/posterThumb'
import { templateLabel } from '@/services/templateNames'
import { ref, onMounted, computed, onUnmounted, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryInfo, libraryLabel, loadServerLibraryNames } from '@/services/libraryLabel'
import { useHistoryDrift } from '@/composables/useHistoryDrift'
import { useRetryQueue, type RetryQueueItem } from '@/composables/useRetryQueue'
import DriftCopyCard from '@/components/history/DriftCopyCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import ActivityRuns from '@/components/home/ActivityRuns.vue'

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
  /** Title card runs (v2.2.0-beta.28): up to ten of the cards sent, and how many there were. */
  card_previews?: { total: number; codes: string[] } | null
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
    query: { library: library_id || undefined, server, title: rating_key },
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

// Tab state: the address's ?tab= is the tab, so links, back and reload keep it.
type Tab = 'history' | 'retry-queue' | 'drift' | 'runs'
const TABS: Array<{ key: Tab; label: string }> = [
  { key: 'history', label: 'Sent and made' },
  { key: 'retry-queue', label: 'Waiting for art' },
  { key: 'drift', label: 'Changed on server' },
  { key: 'runs', label: 'Runs' },
]
const route = useRoute()
const activeTab = computed<Tab>({
  get: () => TABS.find(t => t.key === route.query.tab)?.key || 'history',
  set: (tab) => { if (route.query.tab !== tab) router.replace({ query: { ...route.query, tab } }) },
})
// The two composables only ever set their own tab.
const narrowTab = activeTab as unknown as Ref<'history' | 'retry-queue' | 'drift'>

// Posters changed outside Simposter (backend/poster_drift.py): composables/useHistoryDrift.ts
const {
  driftItems,
  driftAction,
  driftTracked,
  driftLoading,
  driftMessage,
  DRIFT_ACTIONS,
  driftHint,
  fetchDrift,
  setDriftAction,
  driftAsset,
  driftAssetWord,
  driftKey,
  driftDo,
  driftSentUrl,
  driftCurrentUrl,
  DRIFT_ASSET_LABELS,
  DRIFT_ASSET_PLURAL,
  driftGroups,
  driftView,
  setDriftView,
  driftSelected,
  driftExpanded,
  driftBulk,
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
} = useHistoryDrift({ activeTab: narrowTab, apiBase, settings })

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
    case 'overlay_only_sent': return `${wholePoster(row.source) ? 'MediUX poster with overlays sent to' : 'Overlays applied on'} ${names}`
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

// Retry queue state and actions: composables/useRetryQueue.ts
const {
  retryItems,
  retryLoading,
  retryCount,
  retryActionInProgress,
  retryNextRun,
  getRetryReasonHelp,
  fetchRetryQueue,
  retryNow,
  retryAll,
  retryAllText,
  dismissItem,
  getRetryReasonLabel,
  getRetryReasonClass,
} = useRetryQueue({ activeTab: narrowTab, apiBase })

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
// MediUX's own poster went up with the overlays on it, not just the overlays.
const wholePoster = (source?: string | null) => source === 'mediux_first' || source === 'mediux_follow'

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
      return `${wholePoster(record.source) ? 'MediUX poster with overlays sent to' : 'Overlays applied on'} ${mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value)}`
    case 'title_cards_sent':
      return titleCardsLabel(mediaServerLabel(record.server_id || 'plex-1', settings.mediaServers.value), record.detail)
    case 'saved_local':
      return 'Saved locally'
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
      return 'MediUX'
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
  if (hasCards(record)) return true
  // Can preview if we have a save_path (local file) or if it was sent to Plex (rating_key)
  return !!(record.save_path || ((record.action === 'sent_to_plex' || record.action === 'resent_to_plex' || record.action === 'sent_to_media_server' || record.action === 'resent_to_media_server' || record.action === 'overlay_refresh' || record.action === 'overlay_removed' || record.action === 'overlay_only_sent') && record.rating_key))
}

// Get the preview image URL for a record
const getPreviewUrl = (record: HistoryRecord): string | null => {
  // Always try the history preview endpoint first - it serves thumbnail or save_path
  // The backend saves thumbnails for sent_to_plex records now
  return `${apiBase}/api/poster-history/${record.id}/preview`
}

// Title card runs (v2.2.0-beta.28): a pop-out with up to ten of the cards sent.
const hasCards = (record: HistoryRecord): boolean => !!record.card_previews?.codes?.length
const cardUrl = (record: HistoryRecord, index: number) => `${apiBase}/api/poster-history/${record.id}/card/${index}`
const cardsRecord = ref<HistoryRow | null>(null)
const openCards = (record: HistoryRow) => {
  hidePreview()
  cardsRecord.value = record
}
const closeCards = () => { cardsRecord.value = null }
const cardsHidden = computed(() => {
  const p = cardsRecord.value?.card_previews
  return p ? Math.max(0, p.total - p.codes.length) : 0
})
const openCardsShow = () => {
  const r = cardsRecord.value
  if (!r) return
  closeCards()
  openItem(r.rating_key, r.library_id, 'tv')
}
const onCardsKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && cardsRecord.value) closeCards() }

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
  window.removeEventListener('keydown', onCardsKey)
})

onMounted(async () => {
  loadServerLibraryNames()
  // Check if mobile on mount
  checkMobile()
  window.addEventListener('resize', checkMobile)
  window.addEventListener('keydown', onCardsKey)

  // Ensure settings are loaded before fetching history (for timezone)
  if (!settings.loaded.value) {
    await settings.load()
  }
  fetchHistory()
  fetchPresetNames()
  // Load retry count for badge indicator (non-blocking)
  fetchRetryQueue()
  // Count for the Changed on server tab
  fetchDrift()
})

// A link or back/forward that changes the tab loads its list afresh.
watch(activeTab, (tab) => {
  hidePreview()
  if (tab === 'retry-queue') fetchRetryQueue()
  if (tab === 'drift') fetchDrift()
})
const selectTab = (tab: Tab) => { activeTab.value = tab }
const tabCount = (tab: Tab) => tab === 'retry-queue' ? retryCount.value : tab === 'drift' ? driftItems.value.length : 0
</script>

<template>
  <div class="history-view">
    <PageHeader title="History" subtitle="Everything Simposter made or sent, what failed and what changed since." />

    <nav class="tab-bar" aria-label="History">
      <button
        v-for="t in TABS" :key="t.key" type="button"
        :class="['tab-btn', { active: activeTab === t.key }]"
        :aria-current="activeTab === t.key ? 'page' : undefined"
        @click="selectTab(t.key)"
      >
        {{ t.label }}
        <span v-if="tabCount(t.key) > 0" class="retry-count-badge">{{ tabCount(t.key) }}</span>
      </button>
    </nav>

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
            <option value="all">All libraries</option>
            <option v-for="lib in libraries" :key="lib.value" :value="lib.value">
              {{ lib.label }}
            </option>
          </select>
        </label>

        <label>
          <span>Kind</span>
          <select v-model="selectedTemplate" @change="fetchHistory">
            <option value="all">All kinds</option>
            <option v-for="tmpl in templates" :key="tmpl" :value="tmpl">
              {{ templateLabel(tmpl) }}
            </option>
          </select>
        </label>

        <label>
          <span>Action</span>
          <select v-model="selectedAction" @change="fetchHistory">
            <option value="all">All actions</option>
            <option v-if="settings.plexActive.value" value="sent_to_plex">Sent to Plex</option>
            <option v-if="settings.plexActive.value" value="resent_to_plex">Resent to Plex</option>
            <option value="sent_to_media_server">{{ settings.plexActive.value ? 'Synced to linked server' : 'Sent to server' }}</option>
            <option value="resent_to_media_server">{{ settings.plexActive.value ? 'Resent to linked server' : 'Resent to server' }}</option>
            <option value="overlay_refresh">Overlay refreshed</option>
            <option value="overlay_removed">Overlays removed</option>
            <option value="overlay_only_sent">Overlays applied</option>
            <option value="title_cards_sent">Title cards</option>
            <option value="saved_local">Saved locally</option>
            <option value="failed">Failed</option>
          </select>
        </label>

        <label>
          <span>Source</span>
          <select v-model="selectedSource" @change="fetchHistory">
            <option value="all">All sources</option>
            <option value="manual">Manual</option>
            <option value="batch">Batch</option>
            <option value="webhook">Webhook</option>
            <option value="auto">Auto</option>
            <option value="mediux_first">MediUX</option>
            <option value="mediux_follow">MediUX follow</option>
          </select>
        </label>

        <label v-if="serverFilterOptions.length > 1">
          <span>Server</span>
          <select v-model="selectedServer">
            <option value="all">All servers</option>
            <option v-for="opt in serverFilterOptions" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
          </select>
        </label>

        <button @click="clearFilters" class="btn-clear">
          Clear filters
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
      <p class="hint">Posters you make or send show up here.</p>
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
            <th>Design</th>
            <th>Source</th>
            <th>When</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(record, i) in displayRows" :key="record.id" :class="{ 'row-failed': record.action === 'failed' }" :style="{ '--row-i': Math.min(i, 14) }">
            <td class="preview-cell">
              <button
                v-if="hasCards(record) && !brokenThumbs.has(record.id)"
                class="thumb-btn thumb-btn-card"
                :aria-label="`See the title cards of ${record.title || 'this show'}`"
                :title="`${record.card_previews!.total} title card${record.card_previews!.total !== 1 ? 's' : ''}: click to see them`"
                @click="openCards(record)"
              >
                <img :src="cardUrl(record, 0)" alt="" loading="lazy" decoding="async" @error="markBrokenThumb(record.id)" />
                <span v-if="record.card_previews!.total > 1" class="thumb-count">{{ record.card_previews!.total }}</span>
              </button>
              <button
                v-else-if="canPreview(record) && !brokenThumbs.has(record.id)"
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

    <!-- Waiting for art tab -->
    <template v-if="activeTab === 'retry-queue'">
      <div class="retry-queue-header">
        <div class="retry-queue-info">
          <span v-if="retryCount > 0" class="retry-pending-count">
            {{ retryCount }} title{{ retryCount !== 1 ? 's' : '' }} waiting for art
          </span>
          <span v-else class="retry-pending-count retry-none">Nothing waiting</span>
          <span class="retry-info-hint">
            <template v-if="retryNextRun">Next automatic check: {{ formatDate(retryNextRun) }}. A title is redone when the missing artwork appears.</template>
            <template v-else>Automatic retrying is off (System, Tasks). Use Retry now to try an item.</template>
          </span>
        </div>
        <button v-if="retryItems.length > 1" class="btn-refresh retry-all" :disabled="!!retryActionInProgress" @click="retryAll">
          {{ retryAllText || 'Retry all' }}
        </button>
        <button @click="fetchRetryQueue" class="btn-refresh" :disabled="retryLoading">
          {{ retryLoading ? 'Loading...' : 'Refresh' }}
        </button>
      </div>

      <div v-if="retryLoading && retryItems.length === 0" class="loading">
        Loading…
      </div>

      <div v-else-if="retryItems.length === 0" class="empty-state">
        <p>Nothing is waiting for art.</p>
        <p class="hint">A title is listed here when its design couldn't be made yet, for example because no logo exists.</p>
      </div>

      <div v-else class="history-table-container">
        <table class="history-table history-main-table retry-table">
          <thead>
            <tr>
              <th class="preview-th">Preview</th>
              <th>Title</th>
              <th>Library</th>
              <th>Waiting for</th>
              <th>Last tried</th>
              <th>Design</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, i) in retryItems" :key="item.id" :style="{ '--row-i': Math.min(i, 14) }">
              <td class="preview-cell">
                <button
                  class="thumb-btn"
                  :aria-label="`Preview ${item.title || 'poster'}`"
                  @click="toggleRetryPreview(item, $event)"
                  @mouseenter="!isMobile && showRetryPreview(item, $event)"
                  @mouseleave="!isMobile && hidePreview()"
                >
                  <img :src="posterThumbUrl(`/api/${item.media_type === 'tv' ? 'tv-show' : 'movie'}/${item.rating_key}/poster?w=200`)!" alt="" loading="lazy" decoding="async" />
                </button>
              </td>
              <td class="title-cell">
                <button
                  class="btn-open-item"
                  :title="`Open in editor`"
                  @click="openItem(item.rating_key, item.library_id, item.media_type)"
                >{{ item.title || item.rating_key }}</button>
              </td>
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
              <td class="date-cell">
                {{ item.last_attempted_at ? shortDate(item.last_attempted_at) : 'Not yet' }}
                <span v-if="item.retry_count" class="cell-sub">{{ item.retry_count }} {{ item.retry_count === 1 ? 'try' : 'tries' }}</span>
              </td>
              <td class="preset-cell">{{ resolvePresetName(item.template_id, item.preset_id) }}</td>
              <td class="actions-cell">
                <button
                  class="btn-retry-now"
                  :disabled="retryActionInProgress === item.rating_key"
                  @click="retryNow(item.rating_key)"
                >
                  {{ retryActionInProgress === item.rating_key ? '...' : 'Retry now' }}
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
            {{ driftItems.length ? `${driftItems.length} item${driftItems.length !== 1 ? 's' : ''} changed on the server` : 'Nothing changed on the server' }}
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
        <small>{{ driftHint }} Saved right away. A library can have its own choice in Settings → Library groups.</small>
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
        <p>Nothing changed on the server.</p>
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

    <ActivityRuns v-if="activeTab === 'runs'" />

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

      <!-- Title card run (v2.2.0-beta.28): up to ten of the cards sent. -->
      <div v-if="cardsRecord && cardsRecord.card_previews" class="cards-backdrop" @click.self="closeCards">
        <div class="cards-popout" role="dialog" aria-modal="true" :aria-label="`Title cards of ${cardsRecord.title || 'this show'}`">
          <div class="cards-head">
            <div>
              <div class="cards-title">{{ cardsRecord.title || 'Unknown' }}</div>
              <div class="cards-sub">{{ rowActionLabel(cardsRecord) }}</div>
            </div>
            <button class="cards-close" aria-label="Close" @click="closeCards">✕</button>
          </div>
          <div class="cards-grid">
            <figure v-for="(code, i) in cardsRecord.card_previews.codes" :key="i" class="cards-card">
              <img :src="cardUrl(cardsRecord, i)" :alt="code" loading="lazy" decoding="async" />
              <figcaption>{{ code }}</figcaption>
            </figure>
          </div>
          <div class="cards-foot">
            <span v-if="cardsHidden > 0">
              Showing {{ cardsRecord.card_previews.codes.length }} of {{ cardsRecord.card_previews.total }} title cards. Open the show to see every card.
            </span>
            <span v-else></span>
            <button v-if="cardsRecord.rating_key && cardsRecord.library_id" class="cards-open" @click="openCardsShow">Open the show</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.history-view {
  min-width: 0;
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
  padding: var(--space-2) var(--space-3) 0;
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
  margin-bottom: var(--space-4);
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

.tab-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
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
  background: #dc2626;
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

.retry-queue-header .retry-all { margin-left: auto; }
.retry-queue-header {
  gap: 8px;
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
  white-space: nowrap;
}
.actions-cell button {
  display: block;
  width: 100%;
}
.actions-cell button + button {
  margin-top: 6px;
}
.history-table.retry-table th,
.history-table.retry-table td {
  padding: 10px 8px;
}
.retry-table .date-cell { white-space: normal; }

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
  min-width: 200px;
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
  .retry-table td:not([class]) { order: 4; flex-basis: 100%; }
  .retry-table .actions-cell { order: 9; display: flex; gap: 8px; margin-left: auto; }
  .retry-table .actions-cell button + button { margin-top: 0; }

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

@media (pointer: coarse) { .tab-btn { min-height: 40px; } }

/* v1.9.110: the History table fits the page. */
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.history-main-table td { vertical-align: middle; }
.history-main-table .preview-cell { width: 44px; padding-right: 4px; }
.thumb-btn { display: block; width: 32px; height: 48px; padding: 0; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; background: rgba(255, 255, 255, 0.04); cursor: zoom-in; }
.thumb-btn img { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb-btn:hover { border-color: var(--accent); }
.thumb-btn-card { position: relative; width: 48px; height: 27px; margin-top: 10px; cursor: pointer; }
.thumb-count { position: absolute; right: 1px; bottom: 1px; padding: 0 3px; border-radius: 3px; font-size: 10px; line-height: 13px; background: rgba(0, 0, 0, 0.75); color: #fff; }
.cards-backdrop { position: fixed; inset: 0; z-index: 10002; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; padding: 16px; }
.cards-popout { width: min(980px, 100%); max-height: 90vh; overflow: auto; background: var(--bg-secondary, #1a1a2e); border: 1px solid var(--border, #333); border-radius: 10px; box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5); padding: 16px; }
.cards-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
.cards-title { font-weight: 600; }
.cards-sub { font-size: var(--fs-meta); color: var(--text-secondary); margin-top: 2px; }
.cards-close { background: none; border: none; color: var(--text-secondary); font-size: 18px; cursor: pointer; padding: 2px 6px; }
.cards-close:hover { color: var(--text-primary); }
.cards-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
.cards-card { margin: 0; }
.cards-card img { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; border-radius: 4px; background: rgba(255, 255, 255, 0.04); }
.cards-card figcaption { font-size: var(--fs-meta); color: var(--text-secondary); margin-top: 3px; text-align: center; }
.cards-foot { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 14px; font-size: var(--fs-meta); color: var(--text-secondary); }
.cards-open { padding: 6px 12px; border: 1px solid var(--accent); border-radius: 6px; background: transparent; color: var(--accent); cursor: pointer; white-space: nowrap; }
.cards-open:hover { background: rgba(61, 214, 183, 0.1); }
.no-thumb { display: block; width: 32px; height: 48px; border: 1px dashed var(--border); border-radius: 4px; }
.cell-sub { display: block; margin-top: 3px; font-size: var(--fs-meta); color: var(--text-secondary); max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-main-table .action-cell .cell-sub.error-message-text { color: #f87171; }
.history-main-table .fallback-text { color: var(--warning); }
.history-main-table .date-cell { white-space: nowrap; }
.history-main-table .action-badge { white-space: normal; display: inline-block; max-width: 240px; line-height: 1.35; }
.history-main-table .library-cell, .history-main-table .source-cell { white-space: nowrap; }
.history-main-table .preset-cell { max-width: 200px; overflow-wrap: anywhere; }
.history-table.history-main-table { min-width: 0; }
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
  .tab-bar { display: flex; flex-wrap: wrap; }
  .tab-bar > * { flex: 1 1 auto; }
  .retry-queue-header { flex-wrap: wrap; }
  .retry-queue-header .retry-queue-info { flex-basis: 100%; }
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
/* Phones: thumbnail on the left, everything else in one column beside it. */
@media (max-width: 600px) {
  .history-main-table.history-table tbody tr { display: grid; grid-template-columns: 40px auto auto 1fr; gap: 4px 12px; align-items: center; padding: 12px; }
  .history-main-table.history-table tbody td { padding: 0; margin: 0; width: auto; order: 0; }
  .history-main-table.history-table tbody .preview-cell { grid-column: 1; grid-row: 1 / span 4; align-self: start; }
  .history-main-table.history-table tbody :is(.title-cell, .action-cell, .date-cell) { grid-column: 2 / -1; text-align: left; }
  .history-main-table.history-table tbody .date-cell { grid-row: 4; }
  .history-main-table.history-table tbody .title-cell .cell-sub { padding: 0; }
  .history-main-table.history-table tbody .source-cell { grid-row: 3; grid-column: 2; }
  .history-main-table.history-table tbody .library-cell { grid-row: 3; grid-column: 3; }
  .history-main-table.history-table tbody .preset-cell { grid-row: 3; grid-column: 4; overflow: hidden; text-overflow: ellipsis; }
  .history-main-table.history-table tbody .preset-cell .cell-sub { display: none; }
  .retry-table.history-main-table.history-table tbody tr { grid-template-columns: 40px auto 1fr; }
  .retry-table.history-main-table.history-table tbody .preview-cell { grid-row: 1 / span 5; }
  .retry-table.history-main-table.history-table tbody td:not([class]), .retry-table.history-main-table.history-table tbody .actions-cell { grid-column: 2 / -1; }
  .retry-table.history-main-table.history-table tbody .library-cell { grid-column: 2; }
  .retry-table.history-main-table.history-table tbody .preset-cell { grid-column: 3; }
  .retry-table.history-main-table.history-table tbody .actions-cell { display: flex; gap: 8px; grid-row: 5; margin: 4px 0 0; }
  .retry-queue-header .btn-refresh { flex: 1; width: auto; margin: 0; }
}
</style>
