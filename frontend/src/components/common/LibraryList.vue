<script setup lang="ts" generic="T extends Item">
// The library pages' List view (pr-116 edits): one row per title with what
// Simposter's database knows about it (POST /api/library-list).
// v2.2.0-beta.16: the plan can be changed on the row (and for ticked rows at
// once), overlays are named per piece, the Rules column shows the rule that
// decides, a poster sent by hand that the plan replaces gets a badge with
// Keep mine, and the bar filters by overlay preset and "Needs a look".
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import { posterThumbUrl } from '@/services/posterThumb'
import { MODE_HELP, MODE_LABELS, setPosterModes, type PosterMode } from '@/services/posterModes'
import type { Item } from './libraryListTypes'
import { confirmDialog } from '@/composables/useConfirm'


type Pieces = { names: string[]; count: number } | null
type Row = {
  poster: { source: string; label: string; creator: string; preset: string | null; overlays: string | null; sent_at: string | null }
  plan: { mode: string; label: string; reason: string; rule: number | null; manual: boolean; library_default: boolean; follows: { creator: string; overlays: boolean } | null }
  rules: number[]
  decides?: { piece: string; label: string; rule: number }[]
  idle?: number[]
  following: { kind: string; label: string; creators: string[]; episodes: number; seasons: number; overlays: boolean } | null
  cards?: { source: string; label: string; creators: string[]; preset: string | null; episodes: number; overlaid: number; overlays: string | null }
  // v2.2.0: reason {code, text} when the title should have overlays but has none; dismissed: "This is fine".
  overlays?: { poster: string | null; missing: boolean; expected: boolean; reason?: { code: string; text: string } | null;
    dismissed?: boolean; seasons?: Pieces; cards?: Pieces }
  kept_by_hand?: boolean
  conflict?: { kind: 'will' | 'can'; label: string; why: string } | null
}
type Rule = { n: number; source: string; value: string; mode: string }

// show: one of listShowOptions' values, picked in the page's Filter menu.
const props = defineProps<{ items: T[]; isTv: boolean; serverId?: string; libraryId?: string; show?: string }>()
const emit = defineEmits<{
  (e: 'select', item: T): void
  // After a plan change here: the titles' new plans, so the page's own Filter
  // menu (and the grid) go by them too.
  (e: 'plans-changed', plans: Record<string, { mode: string; reason: string }>): void
}>()

const apiBase = getApiBase()
const rows = ref<Record<string, Row>>({})
const rules = ref<Rule[]>([])
const groupId = ref<string | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

type SortKey = 'title' | 'poster' | 'plan' | 'cards' | 'overlays' | 'rules'
const sortKey = ref<SortKey>('title')
const sortAsc = ref(true)
const limit = ref(200)

// The bar's own filters (the page's Filter menu has the plans).
const overlayFilter = ref('')     // '' | 'none' | 'missing' | 'p:<preset name>'
const needsLook = ref(false)

const isMediux = (r: Row) => r.poster.source === 'mediux' || r.poster.source === 'mediux_set'

function matches(r: Row | undefined, f: string): boolean {
  if (!f) return true
  if (!r) return false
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

// Every overlay preset name on a row, any piece.
function overlayNames(r: Row): string[] {
  const o = r.overlays
  const out: string[] = []
  const add = (n?: string | null) => { if (n && !out.includes(n)) out.push(n) }
  add(o?.poster ?? r.poster.overlays)
  for (const n of o?.seasons?.names || []) add(n)
  for (const n of o?.cards?.names || []) add(n)
  return out
}
const hasNoOverlays = (r: Row) => overlayNames(r).length === 0
// Needs a look: the plan replaces a poster you sent by hand, or it adds
// overlays that aren't drawn yet.
const needsLookRow = (r: Row) => !!r.conflict || !!r.overlays?.missing

function matchesOverlay(r: Row | undefined): boolean {
  const f = overlayFilter.value
  if (!f) return true
  if (!r) return false
  if (f === 'none') return hasNoOverlays(r)
  if (f === 'missing') return !!r.overlays?.missing
  if (f.startsWith('p:')) return overlayNames(r).includes(f.slice(2))
  return true
}

const overlayPresets = computed(() => {
  const counts = new Map<string, number>()
  for (const it of props.items) {
    const r = rows.value[it.key]
    if (!r) continue
    for (const n of overlayNames(r)) counts.set(n, (counts.get(n) || 0) + 1)
  }
  return [...counts.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([name, n]) => ({ name, n }))
})
const needsLookCount = computed(() => props.items.reduce((n, it) => {
  const r = rows.value[it.key]
  return n + (r && needsLookRow(r) ? 1 : 0)
}, 0))

function posterText(r?: Row): string {
  if (!r) return ''
  const p = r.poster
  if (p.creator) return `${p.label} (${p.creator})`
  if (p.preset) return `${p.label} (${p.preset})`
  return p.label
}

// The stored plan with where it came from.
function storedPlan(r: Row): string {
  const p = r.plan
  if (p.manual) return `${p.label} (set by hand)`
  if (p.rule) return `${p.label} (rule ${p.rule})`
  if (p.library_default) return `${p.label} (library default)`
  return p.label
}

function planText(r?: Row): string {
  if (!r) return ''
  const f = r.plan.follows
  if (f) return `Follows the MediUX set${f.creator ? ` (${f.creator})` : ''}${f.overlays ? ' + overlays' : ''}`
  return storedPlan(r)
}

function planNote(r?: Row): string {
  if (!r || !r.plan.follows) return ''
  return `If you stop following: ${storedPlan(r)}`
}

// Colour family for a poster or title card source (the legend explains them).
type Tone = 'mediux' | 'design' | 'hand' | 'server'
function tone(source: string | undefined): Tone {
  if (source === 'mediux' || source === 'mediux_set') return 'mediux'
  if (source === 'design' || source === 'fallback' || source === 'made') return 'design'
  if (source === 'by_hand') return 'hand'
  return 'server'
}
const LEGEND: { tone: Tone; label: string }[] = [
  { tone: 'mediux', label: 'MediUX' },
  { tone: 'design', label: 'Simposter design' },
  { tone: 'hand', label: 'Sent by hand' },
  { tone: 'server', label: "Server's own" },
]

function posterBy(r: Row): string {
  return r.poster.creator || r.poster.preset || ''
}

// v2.1.21: "Why this poster" on hover, like the editor: where the plan comes
// from, what the poster is now, and when Simposter last sent it.
function whyTitle(r: Row): string {
  const p = r.plan
  const origin = p.follows ? 'Follows a MediUX set' : p.manual ? 'Set by hand' : p.rule ? `Tag rule ${p.rule} (${ruleText(p.rule)})` : 'Library default'
  const lines = [`Why this poster: ${origin}: ${planMain(r)}.`]
  const by = posterBy(r)
  lines.push(`Now: ${r.poster.label}${by ? ` (${by})` : ''}${r.poster.overlays ? `, overlays from ${r.poster.overlays}` : ''}.`)
  if (r.poster.sent_at) {
    const d = new Date(String(r.poster.sent_at).replace(' ', 'T') + (String(r.poster.sent_at).endsWith('Z') ? '' : 'Z'))
    if (!isNaN(d.getTime())) lines.push(`Last sent ${d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}.`)
  } else {
    lines.push("Simposter hasn't sent this poster yet.")
  }
  const others = r.rules.filter(n => n !== p.rule)
  if (p.rule && others.length) lines.push(`Also matches rule ${others.join(', ')}; rule ${p.rule} decides the poster (the more hands-off plan wins; on a tie a Plex label rule beats a tag rule, then the higher rule wins).`)
  if (p.manual && r.rules.length) lines.push(`Matches rule ${r.rules.join(', ')}, but a plan set by hand beats rules.`)
  return lines.join('\n')
}

function planMain(r: Row): string {
  return r.plan.follows ? 'Follows the MediUX set' : r.plan.label
}
// Where the plan comes from, short: the Rules column names the rule.
function planOrigin(r: Row): string {
  const p = r.plan
  if (p.follows) return [p.follows.creator, p.follows.overlays ? 'with overlays' : ''].filter(Boolean).join(', ')
  if (p.manual) return 'set by hand'
  if (p.rule) return `rule ${p.rule}`
  if (p.library_default) return 'library default'
  return ''
}
function followLine(r: Row): string {
  const f = r.following
  if (!f || (r.plan.follows && f.kind === 'posters')) return ''
  const who = f.creators.length ? ` · ${f.creators.join(', ')}` : ''
  return `Following: ${f.label}${who}${f.overlays ? ' · with overlays' : ''}`
}

function cardsBy(r: Row): string {
  const c = r.cards
  if (!c) return ''
  return c.creators.length ? c.creators.join(', ') : (c.preset || '')
}

// One line per piece in the Overlays column.
type OvLine = { piece: string; text: string; state: 'on' | 'none' | 'missing' }
function overlayLines(r: Row): OvLine[] {
  const o = r.overlays
  const posterName = o?.poster ?? r.poster.overlays
  const out: OvLine[] = []
  if (posterName) out.push({ piece: 'Poster', text: posterName, state: 'on' })
  else if (o?.missing) out.push({ piece: 'Poster', text: 'none yet', state: 'missing' })
  else out.push({ piece: 'Poster', text: 'none', state: 'none' })
  if (props.isTv) {
    const s = o?.seasons
    out.push(s ? { piece: 'Seasons', text: `${s.names.join(', ')} · ${s.count}`, state: 'on' }
      : { piece: 'Seasons', text: 'none', state: 'none' })
    const c = o?.cards
    out.push(c ? { piece: 'Title cards', text: `${c.names.join(', ')} · ${c.count}`, state: 'on' }
      : { piece: 'Title cards', text: 'none', state: 'none' })
  }
  return out
}
function overlayTip(r: Row): string {
  if (r.overlays?.missing) return `Should have overlays, but has none: ${r.overlays.reason?.text || 'none are drawn yet'}. Fix sends this poster again with them; This is fine stops flagging it until its plan changes.`
  return 'The overlay preset drawn on each piece, from what Simposter last sent'
}

function arrow(k: SortKey): string {
  return sortKey.value === k ? (sortAsc.value ? ' ▲' : ' ▼') : ''
}

function ruleText(n: number): string {
  const r = rules.value.find(x => x.n === n)
  if (!r) return `Rule ${n}`
  const where = r.source === 'arr_tag' ? (props.isTv ? 'Sonarr tag' : 'Radarr tag') : 'Plex label'
  return `${where} "${r.value}"`
}
// Just the label or tag, for the short chip.
function ruleValue(n: number): string {
  return rules.value.find(x => x.n === n)?.value || `Rule ${n}`
}

// The Rules column: the rule that decides the plan (else the first that
// decides a piece), the rest behind "+N".
function decides(r: Row) {
  return r.decides || (r.plan.rule ? [{ piece: 'plan', label: 'Poster plan', rule: r.plan.rule }] : [])
}
function leadRule(r: Row): { rule: number; label: string } | null {
  const d = decides(r)[0]
  return d ? { rule: d.rule, label: d.piece === 'plan' ? 'Plan' : d.label } : null
}
// Every matching rule with what it decides, for the tooltip and the open list.
function ruleDetails(r: Row): { n: number; text: string; what: string }[] {
  const d = decides(r)
  return r.rules.map(n => {
    const what = d.filter(x => x.rule === n).map(x => x.label)
    return { n, text: ruleText(n), what: what.length ? what.join(', ') : 'nothing here (another rule wins)' }
  })
}
function rulesTip(r: Row): string {
  return ruleDetails(r).map(x => `Rule ${x.n}: ${x.text} → ${x.what}`).join('\n')
}
const openRules = ref<Set<string>>(new Set())
function toggleRules(key: string) {
  const s = new Set(openRules.value)
  if (s.has(key)) s.delete(key); else s.add(key)
  openRules.value = s
}

function sortValue(it: T, k: SortKey): string | number {
  const r = rows.value[it.key]
  switch (k) {
    case 'poster': return r ? `${r.conflict ? '0' : '1'}${posterText(r)}` : ''
    case 'plan': return planText(r)
    case 'cards': return r?.cards ? r.cards.episodes : -1
    case 'overlays': return r ? (overlayNames(r).join(', ') || '~') : '~'
    case 'rules': return r ? (leadRule(r)?.rule ?? 999) : 999
  }
  return ''
}

const visible = computed(() => {
  const list = props.items.filter(it => {
    const r = rows.value[it.key]
    if (!matches(r, props.show || '')) return false
    if (!matchesOverlay(r)) return false
    if (needsLook.value && !(r && needsLookRow(r))) return false
    return true
  })
  const k = sortKey.value
  const dir = sortAsc.value ? 1 : -1
  return list.sort((a, b) => {
    if (k === 'title') return dir * compareTitles(a.title, b.title)
    const va = sortValue(a, k)
    const vb = sortValue(b, k)
    const c = typeof va === 'number' && typeof vb === 'number' ? va - vb : String(va).localeCompare(String(vb))
    return dir * (c || compareTitles(a.title, b.title))
  })
})
const shown = computed(() => visible.value.slice(0, limit.value).map(it => ({ it, r: rows.value[it.key] as Row | undefined })))

function sortBy(k: SortKey) {
  if (sortKey.value === k) sortAsc.value = !sortAsc.value
  else { sortKey.value = k; sortAsc.value = true }
}

// --- Changing plans: the row's menu, and ticked rows ------------------------------

const PLAN_CHOICES: { mode: PosterMode; group: string }[] = [
  { mode: 'full', group: 'Simposter makes it' },
  { mode: 'mediux', group: 'MediUX' },
  { mode: 'mediux_overlay', group: 'MediUX' },
  { mode: 'leave_alone', group: "Keep the server's poster" },
  { mode: 'overlay_only', group: "Keep the server's poster" },
]
const canChange = computed(() => !!groupId.value)
const menuKey = ref<string | null>(null)
const busy = ref(false)
const notice = ref('')
let noticeTimer: ReturnType<typeof setTimeout> | null = null
function say(text: string) {
  notice.value = text
  if (noticeTimer) clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 4000)
}

function toggleMenu(key: string) {
  menuKey.value = menuKey.value === key ? null : key
}
function onDocClick(e: MouseEvent) {
  if (!menuKey.value) return
  const t = e.target as HTMLElement | null
  if (t && t.closest('.plan-cell')) return
  menuKey.value = null
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuKey.value = null
}
onMounted(() => {
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onKey)
})

const MAX_SET = 2000  // backend MAX_SET_ITEMS
async function applyPlan(items: T[], mode: PosterMode | null) {
  if (!groupId.value || !items.length) return
  busy.value = true
  menuKey.value = null
  try {
    let n = 0
    for (let i = 0; i < items.length; i += MAX_SET) {
      n += await setPosterModes(groupId.value, props.isTv ? 'tv' : 'movie',
        items.slice(i, i + MAX_SET).map(it => ({ tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })), mode)
    }
    const what = mode ? MODE_LABELS[mode] : 'the library rules'
    say(n ? `${n} title${n === 1 ? '' : 's'} now on ${what}` : 'Nothing to change')
    await load()
    report(items)
  } catch (e) {
    console.error('[LIST] plan change failed', e)
    say("Couldn't change the plan. The log has the details.")
  } finally {
    busy.value = false
  }
}

// v2.2.0: titles that should have overlays but don't.
async function overlayAction(items: T[], action: 'fix-overlays' | 'overlays-fine') {
  const list = items.filter(it => rows.value[it.key]?.overlays?.missing)
  if (!list.length) return
  // The library shown when asked, not whatever is shown once answered.
  const base = requestBase()
  if (action === 'fix-overlays' && !(await confirmDialog({
    title: list.length === 1 ? 'Send this poster again?' : 'Send these posters again?',
    message: 'With overlays, now.',
    confirmLabel: 'Send',
    impact: { titles: list.length },
  }))) return
  busy.value = true
  try {
    const d: { fixed: number, dismissed: number, errors: string[] } = { fixed: 0, dismissed: 0, errors: [] }
    for (let i = 0; i < list.length; i += MAX_SET) {
      const res = await fetch(`${apiBase}/api/library-list/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...base, items: list.slice(i, i + MAX_SET).map(it => ({ key: it.key, tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })) }),
      })
      if (!res.ok) throw new Error(`API error ${res.status}`)
      const part = await res.json()
      d.fixed += part.fixed || 0
      d.dismissed += part.dismissed || 0
      d.errors.push(...(part.errors || []))
    }
    if (action === 'fix-overlays') {
      const n = d.fixed
      say(n ? `Sending ${n} poster${n === 1 ? '' : 's'} again with overlays` : (d.errors[0] || 'Nothing to fix'))
    } else {
      const n = d.dismissed
      say(n ? `${n} title${n === 1 ? '' : 's'} no longer flagged` : 'Nothing to dismiss')
    }
    await load()
  } catch (e) {
    console.error('[LIST] overlay action failed', e)
    say("Couldn't do that. The log has the details.")
  } finally {
    busy.value = false
  }
}

async function keepMine(items: T[]) {
  const list = items.filter(it => rows.value[it.key]?.conflict)
  if (!list.length) return
  busy.value = true
  try {
    const res = await fetch(`${apiBase}/api/library-list/keep-mine`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...requestBase(), items: list.map(it => ({ key: it.key, tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })) }),
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const d = await res.json()
    const n = (d.kept || 0) + (d.plan_set || 0)
    say(n ? `Kept your poster on ${n} title${n === 1 ? '' : 's'}` : 'Nothing to keep')
    await load()
    report(list)
  } catch (e) {
    console.error('[LIST] keep mine failed', e)
    say("Couldn't keep the poster. The log has the details.")
  } finally {
    busy.value = false
  }
}

function report(items: T[]) {
  const out: Record<string, { mode: string; reason: string }> = {}
  for (const it of items) {
    const r = rows.value[it.key]
    if (r) out[it.key] = { mode: r.plan.mode, reason: r.plan.reason }
  }
  emit('plans-changed', out)
}

function keepTip(r: Row): string {
  return r.plan.mode === 'mediux' || r.plan.mode === 'mediux_overlay'
    ? 'Keep the poster you sent. MediUX still does the seasons and title cards. Resume plan in the editor undoes it.'
    : 'Keep the poster you sent: the plan is set by hand to Don\'t touch. Back to rules in the plan menu undoes it.'
}

// Ticked rows.
const picked = ref<Set<string>>(new Set())
const pickedItems = computed(() => props.items.filter(it => picked.value.has(it.key)))
const pickedConflicts = computed(() => pickedItems.value.filter(it => rows.value[it.key]?.conflict).length)
const pickedMissing = computed(() => pickedItems.value.filter(it => rows.value[it.key]?.overlays?.missing).length)
const allPicked = computed(() => visible.value.length > 0 && visible.value.every(it => picked.value.has(it.key)))
const somePicked = computed(() => !allPicked.value && visible.value.some(it => picked.value.has(it.key)))
function togglePick(key: string) {
  const s = new Set(picked.value)
  if (s.has(key)) s.delete(key); else s.add(key)
  picked.value = s
}
function toggleAll() {
  const s = new Set(picked.value)
  if (allPicked.value) visible.value.forEach(it => s.delete(it.key))
  else visible.value.forEach(it => s.add(it.key))
  picked.value = s
}
const bulkChoice = ref('')
async function applyBulk() {
  const v = bulkChoice.value
  bulkChoice.value = ''
  if (!v) return
  await applyPlan(pickedItems.value, v === 'rules' ? null : (v as PosterMode))
}
// Titles that leave the page's list drop out of the ticked set.
watch(() => props.items, (list) => {
  if (!picked.value.size) return
  const keys = new Set(list.map(i => i.key))
  const s = new Set([...picked.value].filter(k => keys.has(k)))
  if (s.size !== picked.value.size) picked.value = s
})

// --- Loading -----------------------------------------------------------------------

// The page's library; with none picked ("default"), the one library every
// title comes from, if they share one (so plans and rules still show).
function requestBase() {
  let server = props.serverId || ''
  let library = props.libraryId && props.libraryId !== 'default' ? props.libraryId : null
  if (!library && props.items.length) {
    const first = props.items[0]
    const same = first?.library_id && props.items.every(it => it.library_id === first.library_id
      && (it.server_id || 'plex-1') === (first.server_id || 'plex-1'))
    if (same) {
      library = String(first.library_id)
      server = server || first.server_id || ''
    }
  }
  return { server_id: server || 'plex-1', library_id: library, media_type: props.isTv ? 'tv' : 'movie' }
}

let seq = 0
let timer: ReturnType<typeof setTimeout> | null = null
async function load() {
  const mine = ++seq
  if (!props.items.length) { rows.value = {}; return }
  loading.value = true
  error.value = null
  try {
    const res = await fetch(`${apiBase}/api/library-list`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...requestBase(),
        items: props.items.map(it => ({ key: it.key, tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })),
      }),
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    if (mine !== seq) return
    rows.value = data.rows || {}
    rules.value = data.rules || []
    groupId.value = data.group_id || null
  } catch (e) {
    if (mine === seq) error.value = "Couldn't load the list. The log has the details."
    console.error('[LIST] load failed', e)
  } finally {
    if (mine === seq) loading.value = false
  }
}

const itemKeys = computed(() => props.items.map(i => i.key).join(','))
watch([itemKeys, () => props.libraryId, () => props.serverId], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(load, 150)
}, { immediate: true })
watch([() => props.show, overlayFilter, needsLook], () => { limit.value = 200 })
watch([() => props.libraryId, () => props.serverId], () => {
  picked.value = new Set()
  overlayFilter.value = ''
  needsLook.value = false
})
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
  if (noticeTimer) clearTimeout(noticeTimer)
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKey)
})

defineExpose({ reload: load })
</script>

<template>
  <div class="library-list">
    <div class="list-bar">
      <span class="list-count">{{ visible.length }} of {{ items.length }} titles</span>
      <span v-if="loading" class="list-count">Loading…</span>
      <div class="legend" aria-label="Colour key">
        <span v-for="l in LEGEND" :key="l.tone" class="legend-item"><i class="dot" :class="`tone-${l.tone}`"></i>{{ l.label }}</span>
      </div>
      <div class="bar-filters">
        <select v-model="overlayFilter" class="bar-select" aria-label="Filter by overlays">
          <option value="">All overlays</option>
          <option value="none">No overlays on any piece</option>
          <option value="missing">Should have overlays, doesn't</option>
          <optgroup v-if="overlayPresets.length" label="Overlay preset">
            <option v-for="p in overlayPresets" :key="p.name" :value="`p:${p.name}`">{{ p.name }} ({{ p.n }})</option>
          </optgroup>
        </select>
        <button type="button" class="list-btn look-btn" :class="{ active: needsLook }" :aria-pressed="needsLook"
                title="Posters you sent by hand that the plan replaces, and plans that add overlays not drawn yet"
                @click="needsLook = !needsLook">
          <i class="dot tone-warn"></i>Needs a look<b v-if="needsLookCount" class="look-count">{{ needsLookCount }}</b>
        </button>
        <button type="button" class="list-btn" :disabled="loading" @click="load">Reload</button>
      </div>
    </div>
    <div v-if="error" class="callout error">{{ error }}</div>
    <div class="table-wrap">
      <table class="list-table" :class="{ tv: isTv }">
        <thead>
          <tr>
            <th class="col-pick">
              <input type="checkbox" class="pick" :checked="allPicked" :indeterminate.prop="somePicked" :disabled="!canChange || !visible.length"
                     aria-label="Tick every title shown" @change="toggleAll" />
            </th>
            <th class="col-title"><button type="button" class="sort-btn" :class="{ active: sortKey === 'title' }" @click="sortBy('title')">Title{{ arrow('title') }}</button></th>
            <th class="col-poster"><button type="button" class="sort-btn" :class="{ active: sortKey === 'poster' }" @click="sortBy('poster')">Poster{{ arrow('poster') }}</button></th>
            <th class="col-plan"><button type="button" class="sort-btn" :class="{ active: sortKey === 'plan' }" @click="sortBy('plan')">Poster plan{{ arrow('plan') }}</button></th>
            <th v-if="isTv" class="col-cards"><button type="button" class="sort-btn" :class="{ active: sortKey === 'cards' }" @click="sortBy('cards')">Title cards{{ arrow('cards') }}</button></th>
            <th class="col-overlays"><button type="button" class="sort-btn" :class="{ active: sortKey === 'overlays' }" @click="sortBy('overlays')">Overlays{{ arrow('overlays') }}</button></th>
            <th class="col-rules"><button type="button" class="sort-btn" :class="{ active: sortKey === 'rules' }" @click="sortBy('rules')">Rules{{ arrow('rules') }}</button></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{ it, r } in shown" :key="it.key" class="list-row" :class="{ picked: picked.has(it.key), 'menu-open': menuKey === it.key }"
              tabindex="0" @click="emit('select', it)" @keydown.enter.self="emit('select', it)">
            <td class="col-pick" @click.stop>
              <input type="checkbox" class="pick" :checked="picked.has(it.key)" :disabled="!canChange" :aria-label="`Tick ${it.title}`" @change="togglePick(it.key)" />
            </td>
            <td class="col-title">
              <div class="title-wrap">
                <img v-if="it.poster" class="thumb" :src="posterThumbUrl(it.poster) || undefined" alt="" loading="lazy" decoding="async" />
                <span v-else class="thumb thumb-empty" aria-hidden="true"></span>
                <div class="title-text">
                  <strong>{{ it.title }}</strong>
                  <span v-if="it.year" class="sub">{{ it.year }}</span>
                </div>
              </div>
            </td>
            <template v-if="r">
              <td :title="whyTitle(r)">
                <span class="chip" :class="`tone-${tone(r.poster.source)}`"><i class="dot"></i>{{ r.poster.label }}</span>
                <span v-if="posterBy(r)" class="sub">{{ posterBy(r) }}</span>
                <span v-if="r.conflict" class="conflict" :class="`conflict-${r.conflict.kind}`" @click.stop>
                  <span class="conflict-badge" :title="r.conflict.why">{{ r.conflict.label }}</span>
                  <button type="button" class="mini-btn" :disabled="busy" :title="keepTip(r)" @click="keepMine([it])">Keep mine</button>
                </span>
                <span v-else-if="r.kept_by_hand && r.poster.source === 'by_hand'" class="sub kept" title="MediUX leaves this poster alone. Resume plan in the editor hands it back to MediUX.">Kept by hand</span>
              </td>
              <td class="plan-cell" @click.stop>
                <button type="button" class="plan-btn" :class="{ 'is-follow': !!r.plan.follows }" :disabled="!canChange || busy"
                        :aria-expanded="menuKey === it.key" aria-haspopup="menu"
                        :title="canChange ? 'Change the poster plan' : 'Pick a library to change plans here'"
                        @click="toggleMenu(it.key)">
                  <span class="plan-main">{{ planMain(r) }}</span>
                  <span v-if="planOrigin(r)" class="tag" :class="{ 'tag-hand': r.plan.manual }">{{ planOrigin(r) }}</span>
                  <svg class="caret" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" /></svg>
                </button>
                <span v-if="planNote(r)" class="sub">{{ planNote(r) }}</span>
                <span v-if="followLine(r)" class="sub follow-line">{{ followLine(r) }}</span>
                <div v-if="menuKey === it.key" class="plan-menu" role="menu">
                  <template v-for="(c, i) in PLAN_CHOICES" :key="c.mode">
                    <div v-if="i === 0 || PLAN_CHOICES[i - 1]?.group !== c.group" class="menu-group">{{ c.group }}</div>
                    <button type="button" role="menuitemradio" class="menu-item" :aria-checked="r.plan.mode === c.mode"
                            :class="{ current: r.plan.mode === c.mode }" :title="MODE_HELP[c.mode]" @click="applyPlan([it], c.mode)">
                      <span class="menu-check">{{ r.plan.mode === c.mode ? '✓' : '' }}</span>{{ MODE_LABELS[c.mode] }}
                    </button>
                  </template>
                  <div class="menu-sep"></div>
                  <button type="button" role="menuitem" class="menu-item" :disabled="!r.plan.manual"
                          :title="r.plan.manual ? 'Forget the plan set by hand: the library rules and default decide again' : 'This plan already comes from the library rules'"
                          @click="applyPlan([it], null)">
                    <span class="menu-check"></span>Back to rules
                  </button>
                </div>
              </td>
              <td v-if="isTv">
                <template v-if="r.cards">
                  <span class="chip" :class="`tone-${tone(r.cards.source)}`"><i class="dot"></i>{{ r.cards.label }}</span>
                  <span v-if="cardsBy(r)" class="sub">{{ cardsBy(r) }}</span>
                  <span v-if="r.cards.episodes" class="sub">{{ r.cards.episodes }} sent</span>
                </template>
                <span v-else class="none">—</span>
              </td>
              <td :title="overlayTip(r)">
                <div class="ov-list">
                  <template v-for="l in overlayLines(r)" :key="l.piece">
                    <span class="ov-piece">{{ l.piece }}</span>
                    <span class="ov-name" :class="`ov-${l.state}`">{{ l.text }}</span>
                  </template>
                </div>
                <span v-if="r.overlays?.missing" class="conflict conflict-can" @click.stop>
                  <span class="conflict-badge">{{ r.overlays.reason?.text || 'Should have overlays' }}</span>
                  <button type="button" class="mini-btn" :disabled="busy || !canChange" title="Send this poster again with the overlays its plan wants" @click="overlayAction([it], 'fix-overlays')">Fix</button>
                  <button type="button" class="mini-btn" :disabled="busy || !canChange" title="Stop flagging it until its plan changes" @click="overlayAction([it], 'overlays-fine')">This is fine</button>
                </span>
              </td>
              <td :title="rulesTip(r)">
                <div v-if="r.rules.length" class="rule-list">
                  <span v-if="leadRule(r)" class="rule-chip"><b class="rule-no">{{ leadRule(r)!.rule }}</b><span class="rule-what">{{ leadRule(r)!.label }}:</span>{{ ruleValue(leadRule(r)!.rule) }}</span>
                  <button v-if="r.rules.length > (leadRule(r) ? 1 : 0)" type="button" class="more-rules" :aria-expanded="openRules.has(it.key)" @click.stop="toggleRules(it.key)">
                    {{ openRules.has(it.key) ? 'Less' : `+${r.rules.length - (leadRule(r) ? 1 : 0)}` }}
                  </button>
                </div>
                <span v-else class="none">—</span>
                <ul v-if="openRules.has(it.key)" class="rule-details">
                  <li v-for="d in ruleDetails(r)" :key="d.n"><b class="rule-no">{{ d.n }}</b>{{ d.text }} <span class="sub-inline">→ {{ d.what }}</span></li>
                </ul>
              </td>
            </template>
            <td v-else :colspan="isTv ? 5 : 4" class="sub">{{ loading ? 'Loading…' : '' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="visible.length > shown.length" class="list-more">
      <button type="button" class="list-btn" @click="limit += 200">Show {{ Math.min(200, visible.length - shown.length) }} more</button>
    </div>
    <p v-if="!visible.length && !loading" class="sub">No titles match.</p>
    <div v-if="picked.size || notice" class="bulk-bar" role="region" aria-label="Ticked titles">
      <template v-if="picked.size">
        <strong class="bulk-count">{{ picked.size }} ticked</strong>
        <select v-model="bulkChoice" class="bar-select" :disabled="busy || !canChange" aria-label="Set the poster plan of the ticked titles" @change="applyBulk">
          <option value="">Set poster plan…</option>
          <optgroup label="Simposter makes it"><option value="full" :title="MODE_HELP.full">{{ MODE_LABELS.full }}</option></optgroup>
          <optgroup label="MediUX">
            <option value="mediux" :title="MODE_HELP.mediux">{{ MODE_LABELS.mediux }}</option>
            <option value="mediux_overlay" :title="MODE_HELP.mediux_overlay">{{ MODE_LABELS.mediux_overlay }}</option>
          </optgroup>
          <optgroup label="Keep the server's poster">
            <option value="leave_alone" :title="MODE_HELP.leave_alone">{{ MODE_LABELS.leave_alone }}</option>
            <option value="overlay_only" :title="MODE_HELP.overlay_only">{{ MODE_LABELS.overlay_only }}</option>
          </optgroup>
          <option value="rules">Back to rules</option>
        </select>
        <button v-if="pickedConflicts" type="button" class="list-btn" :disabled="busy" @click="keepMine(pickedItems)">Keep mine ({{ pickedConflicts }})</button>
        <button v-if="pickedMissing" type="button" class="list-btn" :disabled="busy || !canChange" @click="overlayAction(pickedItems, 'fix-overlays')">Fix overlays ({{ pickedMissing }})</button>
        <button v-if="pickedMissing" type="button" class="list-btn" :disabled="busy || !canChange" @click="overlayAction(pickedItems, 'overlays-fine')">This is fine ({{ pickedMissing }})</button>
        <button type="button" class="list-btn" :disabled="busy" @click="picked = new Set()">Clear</button>
      </template>
      <span v-if="notice" class="bulk-notice" role="status">{{ notice }}</span>
    </div>
  </div>
</template>

<style scoped>
.library-list { display: flex; flex-direction: column; gap: 10px; }
.list-bar { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.list-count { font-size: var(--fs-small); color: var(--text-secondary); }
.bar-filters { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-left: auto; }
.bar-select {
  height: 32px; padding: 0 8px; border-radius: 6px;
  border: 1px solid var(--border); background: var(--input-bg, transparent);
  color: var(--text-primary); font: inherit; font-size: var(--fs-small);
}
.look-btn.active { color: var(--text-primary); border-color: color-mix(in srgb, #f59e0b 60%, var(--border)); background: color-mix(in srgb, #f59e0b 12%, transparent); }
.look-count {
  min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; font-size: var(--fs-meta);
  display: inline-flex; align-items: center; justify-content: center;
  color: #1a1206; background: #f59e0b;
}
.tone-warn { --tone: #f59e0b; }

/* Colour key for the source chips. */
.legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: var(--fs-meta); color: var(--text-secondary); }
.legend-item { display: inline-flex; align-items: center; gap: 5px; }
.tone-mediux { --tone: #a78bfa; }
.tone-design { --tone: var(--accent); }
.tone-hand { --tone: #f59e0b; }
.tone-server { --tone: var(--text-tertiary, #727b96); }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--tone); flex: none; }

/* overflow clip (not auto) on wide screens: the window scrolls, so the
   header can stick to the top while you scroll a long library. */
.table-wrap { overflow-x: clip; border: 1px solid var(--border); border-radius: 10px; }
@media (max-width: 900px) { .table-wrap { overflow-x: auto; } }
.list-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: var(--fs-small); }
.list-table th {
  position: sticky; top: 0; z-index: 2;
  text-align: left; font-weight: 600; font-size: var(--fs-meta);
  text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--text-secondary);
  padding: 9px 12px;
  background: var(--surface-soft);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.list-table td {
  padding: 8px 12px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 70%, transparent);
  vertical-align: middle;
}
.list-table tbody tr:last-child td { border-bottom: 0; }
.list-row { cursor: pointer; }
.list-row:nth-child(even) td { background: color-mix(in srgb, var(--text-primary) 2.5%, transparent); }
.list-row:hover td, .list-row:focus-visible td { background: color-mix(in srgb, var(--accent) 9%, transparent); }
.list-row:focus-visible { outline: none; }
.list-row:hover .title-text strong, .list-row:focus-visible .title-text strong { color: var(--accent); }

.col-pick { width: 34px; padding-right: 0 !important; }
.col-title { width: 22%; min-width: 200px; }
.col-poster { width: 17%; min-width: 150px; }
.col-plan { width: 22%; min-width: 200px; }
.col-overlays { width: 19%; min-width: 170px; }
.col-rules { width: 20%; min-width: 170px; }
.tv .col-title { width: 18%; }
.tv .col-poster { width: 14%; }
.tv .col-plan { width: 19%; }
.tv .col-cards { width: 13%; min-width: 130px; }
.tv .col-overlays { width: 19%; }
.tv .col-rules { width: 17%; }

.title-wrap { display: flex; align-items: center; gap: 10px; }
.thumb { width: 32px; height: 48px; border-radius: 4px; object-fit: cover; flex: none; background: var(--surface-strong); border: 1px solid var(--border); }
.title-text { display: flex; flex-direction: column; min-width: 0; }
.title-text strong { font-weight: 600; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; }

.sub { display: block; margin-top: 2px; font-size: var(--fs-meta); color: var(--text-secondary); }
.overlay-line { color: var(--text-primary); opacity: 0.85; }
.none { color: var(--text-tertiary, #727b96); }

.chip {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 2px 9px 2px 7px; border-radius: 999px;
  font-size: var(--fs-meta); font-weight: 600; white-space: nowrap;
  color: var(--text-primary);
  background: color-mix(in srgb, var(--tone) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--tone) 45%, transparent);
}
.chip .dot { width: 7px; height: 7px; }

.plan-cell { position: relative; }
.plan-btn {
  display: inline-flex; align-items: center; gap: 6px; max-width: 100%; min-width: 0;
  margin: -3px -6px; padding: 3px 6px; border-radius: 6px;
  border: 1px solid transparent; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer;
}
.plan-btn:hover:not(:disabled), .plan-btn[aria-expanded="true"] { border-color: var(--border); background: color-mix(in srgb, var(--text-primary) 5%, transparent); }
.plan-btn:disabled { cursor: default; }
.plan-btn .caret { width: 9px; height: 6px; align-self: center; color: var(--text-secondary); opacity: 0.6; flex: none; }
.plan-btn:hover:not(:disabled) .caret { opacity: 1; }
.plan-main { font-weight: 500; }
.plan-btn.is-follow .plan-main { color: color-mix(in srgb, #a78bfa 70%, var(--text-primary)); }
.plan-btn .tag { margin-left: 0; min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.plan-btn .plan-main { white-space: nowrap; }
.tag-hand { color: color-mix(in srgb, #f59e0b 70%, var(--text-primary)); background: color-mix(in srgb, #f59e0b 12%, transparent); }
.plan-menu {
  position: absolute; z-index: 20; top: calc(100% - 4px); left: 6px; min-width: 230px;
  padding: 4px; border-radius: 8px; border: 1px solid var(--border);
  background: var(--surface, #1b1f2c); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
  cursor: default;
}
.menu-group { padding: 6px 8px 2px; font-size: var(--fs-caption, 11px); text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-secondary); }
.menu-item {
  display: flex; align-items: center; width: 100%; padding: 6px 8px; border: 0; border-radius: 5px;
  background: none; color: var(--text-primary); font: inherit; font-size: var(--fs-small); text-align: left; cursor: pointer;
}
.menu-item:hover:not(:disabled), .menu-item:focus-visible { background: color-mix(in srgb, var(--accent) 14%, transparent); outline: none; }
.menu-item:disabled { color: var(--text-secondary); opacity: 0.6; cursor: default; }
.menu-item.current { font-weight: 600; }
.menu-check { display: inline-block; width: 18px; color: var(--accent); flex: none; }
.menu-sep { height: 1px; margin: 4px 2px; background: var(--border); }
.list-row.menu-open td { position: relative; z-index: 5; }

/* A poster sent by hand that the plan replaces. */
.conflict { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 5px; cursor: default; }
.conflict-badge {
  padding: 1px 7px; border-radius: 5px; font-size: var(--fs-meta); font-weight: 600; white-space: nowrap;
  color: color-mix(in srgb, #f59e0b 80%, var(--text-primary));
  background: color-mix(in srgb, #f59e0b 14%, transparent);
  border: 1px solid color-mix(in srgb, #f59e0b 45%, transparent);
}
.conflict-will .conflict-badge { color: color-mix(in srgb, #f87171 85%, var(--text-primary)); background: color-mix(in srgb, #f87171 14%, transparent); border-color: color-mix(in srgb, #f87171 45%, transparent); }
.mini-btn {
  height: 22px; padding: 0 8px; border-radius: 5px; border: 1px solid var(--border);
  background: transparent; color: var(--text-primary); font: inherit; font-size: var(--fs-meta); cursor: pointer; white-space: nowrap;
}
.mini-btn:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.mini-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.kept { color: color-mix(in srgb, #f59e0b 65%, var(--text-secondary)); }

/* Overlays: one line per piece. */
.ov-list { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; align-items: baseline; font-size: var(--fs-meta); }
.ov-piece { color: var(--text-secondary); white-space: nowrap; }
.ov-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ov-on { color: var(--text-primary); font-weight: 500; }
.ov-none { color: var(--text-tertiary, #727b96); }
.ov-missing { color: color-mix(in srgb, #f59e0b 80%, var(--text-primary)); font-weight: 600; }
.tag {
  display: inline-block; margin-left: 6px; padding: 0 6px; border-radius: 5px;
  font-size: var(--fs-meta); color: var(--text-secondary);
  background: color-mix(in srgb, var(--text-primary) 7%, transparent);
  white-space: nowrap;
}
.follow-line { color: color-mix(in srgb, #a78bfa 65%, var(--text-secondary)); }

.sort-btn { background: none; border: 0; padding: 0; color: inherit; font: inherit; text-transform: inherit; letter-spacing: inherit; cursor: pointer; }
.sort-btn:hover { color: var(--text-primary); }
.sort-btn.active { color: var(--accent); }

.rule-list { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.rule-chip {
  display: inline-flex; align-items: center; gap: 6px; max-width: 100%;
  padding: 2px 8px 2px 2px; border-radius: 6px;
  font-size: var(--fs-meta); color: var(--text-primary);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.rule-no {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 18px; height: 18px; padding: 0 5px; border-radius: 4px;
  font-weight: 600; color: var(--accent);
  background: color-mix(in srgb, var(--accent) 18%, transparent);
}
.rule-what { color: var(--text-secondary); }
.more-rules {
  height: 22px; padding: 0 7px; border-radius: 6px; border: 1px solid var(--border);
  background: transparent; color: var(--text-secondary); font: inherit; font-size: var(--fs-meta); cursor: pointer;
}
.more-rules:hover { color: var(--text-primary); }
.rule-details { list-style: none; margin: 6px 0 0; padding: 0; display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-meta); }
.rule-details li { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
.sub-inline { color: var(--text-secondary); }

.pick { width: 15px; height: 15px; accent-color: var(--accent); cursor: pointer; vertical-align: middle; }
.pick:disabled { cursor: not-allowed; }
.list-row.picked td { background: color-mix(in srgb, var(--accent) 7%, transparent); }

/* Ticked titles: a bar that stays at the bottom of the window. */
.bulk-bar {
  position: sticky; bottom: 12px; z-index: 6; align-self: center;
  display: flex; align-items: center; flex-wrap: wrap; gap: 8px 10px;
  max-width: 100%; padding: 8px 12px; border-radius: 10px;
  border: 1px solid var(--border); background: var(--surface, #1b1f2c);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
}
.bulk-count { font-size: var(--fs-small); }
.bulk-notice { font-size: var(--fs-small); color: var(--text-secondary); }
@media (max-width: 640px) {
  .bar-filters { margin-left: 0; width: 100%; }
  .bulk-bar { left: 0; right: 0; bottom: calc(var(--bottom-bar-h, 0px) + 8px); }
}
.list-more { display: flex; justify-content: center; }
/* Same look as the toolbar's More button. */
.list-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 32px; padding: 0 12px; border-radius: 6px;
  border: 1px solid var(--border); background: transparent;
  color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.list-btn:hover:not(:disabled) { color: var(--text-primary); }
.list-btn:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
