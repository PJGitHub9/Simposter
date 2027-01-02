// Everything the Movies and TV library pages share: what the database knows per
// title (POST /api/library-list), the status chips, the list-only filters now
// used by both views, ticked titles, and the actions on them. Bulk actions that
// can send always go through the preview (SendPreviewDialog.vue).
import { computed, onMounted, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useDriftKeys } from '@/composables/useDriftKeys'
import type { PosterMode } from '@/services/posterModes'
import { useNotification } from '@/composables/useNotification'

export type BrowserItem = {
  key: string
  title: string
  year?: number | string
  tmdb_id?: number | null
  tvdb_id?: number | null
  poster?: string | null
  server_id?: string | null
  library_id?: string | number | null
  also_on?: string[] | null
  other_servers?: { server_id: string; rating_key: string }[] | null
}

type Pieces = { names: string[]; count: number } | null
export type Row = {
  poster: { source: string; label: string; creator: string; preset: string | null; overlays: string | null; sent_at: string | null }
  plan: { mode: string; label: string; reason: string; rule: number | null; manual: boolean; library_default: boolean; follows: { creator: string; overlays: boolean } | null }
  rules: number[]
  decides?: { piece: string; label: string; rule: number }[]
  following: { kind: string; label: string; creators: string[]; episodes: number; seasons: number; overlays: boolean } | null
  cards?: { source: string; label: string; creators: string[]; preset: string | null; episodes: number; overlaid: number; overlays: string | null }
  overlays?: { poster: string | null; missing: boolean; expected: boolean; reason?: { code: string; text: string } | null;
    dismissed?: boolean; seasons?: Pieces; cards?: Pieces }
  kept_by_hand?: boolean
  conflict?: { kind: 'will' | 'can'; label: string; why: string } | null
}
export type Rule = { n: number; source: string; value: string; mode: string }
export type ChipKey = 'all' | 'look' | 'drift' | 'failed' | 'mediux' | 'waiting' | 'leave'
export type PreviewAction = 'send' | 'fix-overlays' | 'recheck' | 'set-plan'
export type PreviewRequest = {
  action: PreviewAction
  mode?: PosterMode | null
  items: BrowserItem[]
  base: { server_id: string; library_id: string | null; media_type: 'movie' | 'tv' }
}

export const MAX_SET = 2000 // backend MAX_SET_ITEMS

// Every overlay preset name on a row, any piece.
export function overlayNames(r: Row): string[] {
  const out: string[] = []
  const add = (n?: string | null) => { if (n && !out.includes(n)) out.push(n) }
  add(r.overlays?.poster ?? r.poster.overlays)
  for (const n of r.overlays?.seasons?.names || []) add(n)
  for (const n of r.overlays?.cards?.names || []) add(n)
  return out
}

const isMediux = (r: Row) => r.poster.source === 'mediux' || r.poster.source === 'mediux_set'

// "Poster on record" and title card filters (listShowOptions values).
function matchesRecord(r: Row, f: string): boolean {
  switch (f) {
    case 'mediux_overlay': return isMediux(r) && !!r.poster.overlays
    case 'mediux': return isMediux(r) && !r.poster.overlays
    case 'overlay_only': return r.poster.source === 'server' && !!r.poster.overlays
    case 'server': return r.poster.source === 'server' && !r.poster.overlays
    case 'design': return r.poster.source === 'design' || r.poster.source === 'fallback'
    case 'by_hand': return r.poster.source === 'by_hand'
    case 'following': return !!r.following
    case 'manual_plan': return r.plan.manual
    case 'cards_mediux': return !!r.cards && (r.cards.source === 'mediux' || r.cards.source === 'mediux_set')
    case 'cards_simposter': return !!r.cards && (r.cards.source === 'design' || r.cards.source === 'made')
    case 'cards_overlays': return !!r.cards && r.cards.overlaid > 0
    case 'cards_none': return !!r.cards && r.cards.episodes === 0
  }
  return true
}

export type LibraryView = 'grid' | 'list'
const VIEW_KEY = 'simposter-library-view'
export function savedView(): LibraryView {
  try { return localStorage.getItem(VIEW_KEY) === 'list' ? 'list' : 'grid' } catch { return 'grid' }
}
export function saveView(v: LibraryView) {
  try { localStorage.setItem(VIEW_KEY, v) } catch { /* private window */ }
}

export function useLibraryBrowser(opts: {
  all: Ref<BrowserItem[]>
  isTv: boolean
  serverId: Ref<string>
  libraryId: Ref<string>
  onPlans: (plans: Record<string, { mode: string; reason: string }>) => void
}) {
  const apiBase = getApiBase()
  const { success, error: notifyError, info } = useNotification()
  const mediaType = opts.isTv ? 'tv' : 'movie'

  const rows = ref<Record<string, Row>>({})
  const rules = ref<Rule[]>([])
  const groupId = ref<string | null>(null)
  const loadingRows = ref(false)
  const rowsError = ref<string | null>(null)
  const loaded = ref(false)

  // The page's library; with none picked ("default"), the one library every
  // title comes from, if they share one (so plans and rules still show).
  function requestBase() {
    let server = opts.serverId.value || ''
    let library = opts.libraryId.value && opts.libraryId.value !== 'default' ? opts.libraryId.value : null
    const all = opts.all.value
    if (!library && all.length) {
      const first = all[0]!
      const same = first.library_id && all.every(it => it.library_id === first.library_id
        && (it.server_id || 'plex-1') === (first.server_id || 'plex-1'))
      if (same) {
        library = String(first.library_id)
        server = server || first.server_id || ''
      }
    }
    return { server_id: server || 'plex-1', library_id: library, media_type: mediaType as 'movie' | 'tv' }
  }

  const ids = (it: BrowserItem) => ({ key: it.key, tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })

  let seq = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  async function loadRows() {
    const mine = ++seq
    if (!opts.all.value.length) { rows.value = {}; loaded.value = false; return }
    loadingRows.value = true
    rowsError.value = null
    try {
      const res = await fetch(`${apiBase}/api/library-list`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...requestBase(), items: opts.all.value.map(ids) }),
      })
      if (!res.ok) throw new Error(`API error ${res.status}`)
      const data = await res.json()
      if (mine !== seq) return
      rows.value = data.rows || {}
      rules.value = data.rules || []
      groupId.value = data.group_id || null
      loaded.value = true
    } catch (e) {
      if (mine === seq) rowsError.value = "Couldn't load poster plans and status. The log has the details."
      console.error('[LIBRARY] rows failed', e)
    } finally {
      if (mine === seq) loadingRows.value = false
    }
  }
  watch(() => opts.all.value.map(i => i.key).join(','), () => {
    if (timer) clearTimeout(timer)
    timer = setTimeout(loadRows, 150)
  }, { immediate: true })

  // --- Changed on the server, waiting to be retried, last send failed -----------
  const drift = useDriftKeys()
  const retryKeys = ref<Set<string> | null>(null)
  const failedKeys = ref<Set<string> | null>(null)
  async function loadActivity() {
    try {
      const res = await fetch(`${apiBase}/api/retry-queue`)
      if (res.ok) retryKeys.value = new Set(((await res.json()).items || []).map((i: { rating_key: string }) => String(i.rating_key)))
    } catch { /* the Waiting chip then goes by the rows only */ }
    try {
      const res = await fetch(`${apiBase}/api/poster-history?limit=2000`)
      if (!res.ok) return
      // Newest first: the first record per title is its last send.
      const seen = new Set<string>()
      const failed = new Set<string>()
      for (const r of (await res.json()).records || []) {
        if (r.piece && r.piece !== 'poster') continue
        const k = `${r.server_id || 'plex-1'}:${r.rating_key}`
        if (seen.has(k)) continue
        seen.add(k)
        if (r.status === 'failed') failed.add(k)
      }
      failedKeys.value = failed
    } catch { /* no Failed chip without the history */ }
  }
  onMounted(() => { drift.load(); loadActivity() })

  const copies = (it: BrowserItem) =>
    [{ server_id: it.server_id || 'plex-1', rating_key: it.key }, ...(it.other_servers || [])]
  const isChanged = (it: BrowserItem) => drift.changed(copies(it).map(c => c.rating_key))
  const isFailed = (it: BrowserItem) => !!failedKeys.value && copies(it).some(c => failedKeys.value!.has(`${c.server_id}:${c.rating_key}`))
  const isRetrying = (it: BrowserItem) => !!retryKeys.value && copies(it).some(c => retryKeys.value!.has(c.rating_key))
  const needsLook = (r?: Row) => !!r && (!!r.conflict || !!r.overlays?.missing)
  const waitsForMediux = (r?: Row) => !!r && (r.poster.source === 'fallback'
    || (!!r.overlays?.missing && r.overlays.reason?.code === 'mediux_waiting'))
  // What a title waits for: better art (the retry queue) or a MediUX poster.
  const waitsFor = (it: BrowserItem): 'art' | 'mediux' | '' =>
    waitsForMediux(rows.value[it.key]) ? 'mediux' : isRetrying(it) ? 'art' : ''
  const isLeftAlone = (r?: Row) => !!r && r.plan.mode === 'leave_alone' && !r.plan.follows

  // --- Filters -------------------------------------------------------------------
  const chip = ref<ChipKey>('all')
  const recordFilter = ref('') // listShowOptions value
  // Links from Home: ?view=list shows the List for this visit (the saved view
  // stays as it is), ?overlays=missing sets the "Should have overlays" filter.
  const route = useRoute()
  const router = useRouter()
  const routeOverlays = () => (route.query.overlays === 'missing' ? 'missing' : '')
  const routeView = computed<LibraryView | null>(() => (route.query.view === 'list' ? 'list' : null))
  const overlayFilter = ref(routeOverlays()) // '' | 'none' | 'missing' | 'p:<preset name>'
  watch(() => route.query.overlays, (v) => { if (v === 'missing') overlayFilter.value = 'missing' })

  function inChip(it: BrowserItem, key: ChipKey): boolean {
    switch (key) {
      case 'look': return needsLook(rows.value[it.key])
      case 'drift': return isChanged(it)
      case 'failed': return isFailed(it)
      case 'mediux': return waitsFor(it) === 'mediux'
      case 'waiting': return waitsFor(it) === 'art'
      case 'leave': return isLeftAlone(rows.value[it.key])
    }
    return true
  }
  function matches(it: BrowserItem): boolean {
    if (chip.value !== 'all' && !inChip(it, chip.value)) return false
    if (recordFilter.value || overlayFilter.value) {
      const r = rows.value[it.key]
      if (!r) return false
      if (recordFilter.value && !matchesRecord(r, recordFilter.value)) return false
      const f = overlayFilter.value
      if (f === 'none' && overlayNames(r).length) return false
      if (f === 'missing' && !r.overlays?.missing) return false
      if (f.startsWith('p:') && !overlayNames(r).includes(f.slice(2))) return false
    }
    return true
  }

  // A filter that needs the rows, before they're in: not the same as no match.
  const waitingForRows = computed(() => !loaded.value && !rowsError.value && opts.all.value.length > 0
    && (!!overlayFilter.value || !!recordFilter.value || ['look', 'mediux', 'waiting', 'leave'].includes(chip.value)))

  const lookText = computed(() => {
    const list = opts.all.value.map(it => rows.value[it.key]).filter(r => needsLook(r))
    const [mine, missing] = [list.some(r => r!.conflict), list.some(r => r!.overlays?.missing)]
    const keep = 'You sent these posters by hand, and the plan can replace them. Open or select them, then press Keep mine.'
    const fix = 'These should have overlays but have none. Open or select them, then press Fix.'
    return mine && missing ? 'Posters you sent by hand that the plan can replace (Keep mine), or posters missing their overlays (Fix). Open or select them.'
      : missing ? fix : keep
  })

  const chips = computed(() => {
    const count = (key: ChipKey) => opts.all.value.reduce((n, it) => n + (inChip(it, key) ? 1 : 0), 0)
    // Nothing read yet: no number, not a 0.
    const known = (n: number) => (opts.all.value.length || loaded.value ? n : null)
    const byRows = (key: ChipKey) => (loaded.value ? count(key) : null)
    const out: { key: ChipKey; label: string; count: number | null; title: string }[] = [
      { key: 'all', label: 'All', count: known(opts.all.value.length), title: 'Every title in this library' },
      { key: 'look', label: 'Needs a look', count: byRows('look'), title: lookText.value },
      { key: 'drift', label: 'Changed on server', count: known(count('drift')), title: 'Posters changed outside Simposter' },
    ]
    if (failedKeys.value) out.push({ key: 'failed', label: 'Failed', count: known(count('failed')), title: 'The last send failed (from the newest 2,000 History entries)' })
    out.push(
      { key: 'mediux', label: 'Waiting for MediUX', count: byRows('mediux'), title: 'None of your MediUX creators has a poster for these yet. They get one when it is posted. Nothing to do.' },
      { key: 'waiting', label: 'Waiting for art', count: byRows('waiting'), title: 'These use your fallback until better art is out, such as a textless poster or a logo. Simposter keeps checking. Nothing to do.' },
      { key: 'leave', label: "Don't touch", count: byRows('leave'), title: "Simposter doesn't send to these on its own" },
    )
    // A chip that counts 0 says nothing (v2.3); the picked one stays, so it can be left.
    return out.filter(c => c.key === 'all' || c.key === chip.value || !!c.count)
  })

  const overlayPresets = computed(() => {
    const counts = new Map<string, number>()
    for (const it of opts.all.value) {
      const r = rows.value[it.key]
      if (!r) continue
      for (const n of overlayNames(r)) counts.set(n, (counts.get(n) || 0) + 1)
    }
    return [...counts.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([name, n]) => ({ name, n }))
  })

  // --- Ticked titles -------------------------------------------------------------
  const picked = ref<Set<string>>(new Set())
  const selecting = ref(false) // Posters view: a click ticks instead of opening
  let anchor: string | null = null
  const pickedItems = computed(() => opts.all.value.filter(it => picked.value.has(it.key)))

  // `order`: the keys as shown, for shift-click ranges.
  function toggle(key: string, shift: boolean, order: string[]) {
    const s = new Set(picked.value)
    const on = !s.has(key)
    const a = anchor ? order.indexOf(anchor) : -1
    const b = order.indexOf(key)
    const range = shift && a >= 0 && b >= 0 ? order.slice(Math.min(a, b), Math.max(a, b) + 1) : [key]
    for (const k of range) { if (on) s.add(k); else s.delete(k) }
    picked.value = s
    anchor = key
  }
  function setPicked(keys: string[], on: boolean) {
    const s = new Set(picked.value)
    for (const k of keys) { if (on) s.add(k); else s.delete(k) }
    picked.value = s
  }
  function clearPicked() {
    picked.value = new Set()
    selecting.value = false
    anchor = null
  }
  // Titles no longer shown drop out of the ticked set.
  function keepOnly(shown: BrowserItem[]) {
    if (!picked.value.size) return
    const keys = new Set(shown.map(i => i.key))
    const s = new Set([...picked.value].filter(k => keys.has(k)))
    if (s.size !== picked.value.size) picked.value = s
  }

  watch([opts.libraryId, opts.serverId], () => {
    clearPicked()
    chip.value = 'all'
    recordFilter.value = ''
    overlayFilter.value = routeOverlays()
    loaded.value = false
    rows.value = {}
  })

  // --- Actions -------------------------------------------------------------------
  const busy = ref(false)
  const preview = ref<PreviewRequest | null>(null)

  function report(items: BrowserItem[]) {
    const out: Record<string, { mode: string; reason: string }> = {}
    for (const it of items) {
      const r = rows.value[it.key]
      if (r) out[it.key] = { mode: r.plan.mode, reason: r.plan.reason }
    }
    opts.onPlans(out)
  }

  // Open the preview. Nothing happens until Send is pressed there.
  function ask(action: PreviewAction, items: BrowserItem[], mode?: PosterMode | null) {
    if (!items.length) return
    preview.value = { action, items: [...items], mode, base: requestBase() }
  }

  // ?send=all (after a library's design changed): every title ticked, preview open.
  watch(() => route.query.send === 'all' && loaded.value && !!groupId.value && opts.all.value.length > 0, on => {
    if (!on) return
    const { send: _send, ...query } = route.query
    void router.replace({ query })
    setPicked(opts.all.value.map(i => i.key), true)
    ask('send', opts.all.value)
  }, { immediate: true })

  async function afterSend(items: BrowserItem[]) {
    await Promise.all([loadRows(), loadActivity()])
    report(items)
  }

  // "This is fine" and "Keep mine": neither sends anything.
  async function quiet(action: 'overlays-fine' | 'keep-mine', items: BrowserItem[]) {
    const list = items.filter(it => action === 'keep-mine' ? rows.value[it.key]?.conflict : rows.value[it.key]?.overlays?.missing)
    if (!list.length) return
    const base = requestBase()
    busy.value = true
    try {
      let n = 0
      for (let i = 0; i < list.length; i += MAX_SET) {
        const res = await fetch(`${apiBase}/api/library-list/${action}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...base, items: list.slice(i, i + MAX_SET).map(ids) }),
        })
        if (!res.ok) throw new Error(`API error ${res.status}`)
        const d = await res.json()
        n += action === 'keep-mine' ? (d.kept || 0) + (d.plan_set || 0) : d.dismissed || 0
      }
      const titles = `${n} title${n === 1 ? '' : 's'}`
      if (!n) info(action === 'keep-mine' ? 'Nothing to keep' : 'Nothing to dismiss')
      else success(action === 'keep-mine' ? `Kept your poster on ${titles}` : `${titles} no longer flagged`)
      await loadRows()
      report(list)
    } catch (e) {
      console.error(`[LIBRARY] ${action} failed`, e)
      notifyError("Couldn't do that. The log has the details.")
    } finally {
      busy.value = false
    }
  }

  return {
    rows, rules, groupId, loadingRows, rowsError, loaded, loadRows,
    chip, chips, recordFilter, overlayFilter, overlayPresets, matches, waitingForRows, routeView,
    isChanged, isFailed, waitsFor, isLeftAlone, copies, failedKeys,
    picked, pickedItems, selecting, toggle, setPicked, clearPicked, keepOnly,
    busy, preview, ask, afterSend, quiet,
  }
}

export type LibraryBrowser = ReturnType<typeof useLibraryBrowser>
