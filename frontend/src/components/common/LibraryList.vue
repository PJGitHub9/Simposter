<script setup lang="ts" generic="T extends Item">
// The library pages' List view (pr-116 edits): one row per title with what
// Simposter's database knows about it (POST /api/library-list, read only).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import type { Item } from './libraryListTypes'


type Row = {
  poster: { source: string; label: string; creator: string; preset: string | null; overlays: string | null; sent_at: string | null }
  plan: { mode: string; label: string; reason: string; rule: number | null; manual: boolean; library_default: boolean; follows: { creator: string; overlays: boolean } | null }
  rules: number[]
  following: { kind: string; label: string; creators: string[]; episodes: number; seasons: number; overlays: boolean } | null
  cards?: { source: string; label: string; creators: string[]; preset: string | null; episodes: number; overlaid: number; overlays: string | null }
}
type Rule = { n: number; source: string; value: string; mode: string }

const props = defineProps<{ items: T[]; isTv: boolean; serverId?: string; libraryId?: string }>()
const emit = defineEmits<{ (e: 'select', item: T): void }>()

const apiBase = getApiBase()
const rows = ref<Record<string, Row>>({})
const rules = ref<Rule[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

type SortKey = 'title' | 'poster' | 'overlays' | 'plan' | 'following' | 'cards' | 'rules'
const sortKey = ref<SortKey>('title')
const sortAsc = ref(true)
const show = ref('')
const limit = ref(200)

const FILTERS = computed(() => {
  const base = [
    { value: '', label: 'All titles' },
    { value: 'mediux_overlay', label: 'MediUX + overlays' },
    { value: 'mediux', label: 'MediUX, no overlays' },
    { value: 'overlay_only', label: 'Server poster + overlays' },
    { value: 'server', label: 'Server poster, no overlays' },
    { value: 'design', label: 'Simposter design' },
    { value: 'by_hand', label: 'Sent by hand' },
    { value: 'following', label: 'Following a MediUX set' },
    { value: 'manual_plan', label: 'Plan set by hand' },
  ]
  if (props.isTv) {
    base.push(
      { value: 'cards_mediux', label: 'Title cards from MediUX' },
      { value: 'cards_simposter', label: 'Title cards made in Simposter' },
      { value: 'cards_overlays', label: 'Title cards with overlays' },
      { value: 'cards_none', label: 'No title cards sent' },
    )
  }
  return base
})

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

function posterText(r?: Row): string {
  if (!r) return ''
  const p = r.poster
  if (p.creator) return `${p.label} (${p.creator})`
  if (p.preset) return `${p.label} (${p.preset})`
  return p.label
}

function followingText(r?: Row): string {
  const f = r?.following
  if (!f) return ''
  return f.creators.length ? `${f.label} (${f.creators.join(', ')})` : f.label
}

function cardsText(r?: Row): string {
  const c = r?.cards
  if (!c) return ''
  let t = c.label
  if (c.creators.length) t += ` (${c.creators.join(', ')})`
  else if (c.preset) t += ` (${c.preset})`
  return t
}

function cardsCount(r?: Row): string {
  const c = r?.cards
  if (!c) return ''
  const parts: string[] = []
  if (c.episodes) parts.push(`${c.episodes} sent`)
  if (c.overlaid) parts.push(`${c.overlaid} with overlays`)
  return parts.join(', ')
}

// The stored plan with where it came from.
function storedPlan(r: Row): string {
  const p = r.plan
  if (p.manual) return `${p.label} (set by hand)`
  if (p.rule) return `${p.label} (rule ${p.rule})`
  if (p.library_default) return `${p.label} (library default)`
  return p.label
}

// A poster that follows a MediUX set: the follow keeps it current, and the
// stored plan only takes over if you stop following (planNote says so).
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

function ruleName(n: number): string {
  const r = rules.value.find(x => x.n === n)
  if (!r) return `Rule ${n}`
  return `Rule ${n}: ${r.source === 'arr_tag' ? 'tag' : 'label'} "${r.value}"`
}

function sortValue(it: T, k: SortKey): string | number {
  const r = rows.value[it.key]
  switch (k) {
    case 'poster': return posterText(r)
    case 'overlays': return r?.poster.overlays || ''
    case 'plan': return planText(r)
    case 'following': return followingText(r)
    case 'cards': return r?.cards ? r.cards.episodes : -1
    case 'rules': return r ? (r.rules[0] ?? 999) : 999
  }
  return ''
}

const visible = computed(() => {
  const list = props.items.filter(it => matches(rows.value[it.key], show.value))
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
const shown = computed(() => visible.value.slice(0, limit.value))

function sortBy(k: SortKey) {
  if (sortKey.value === k) sortAsc.value = !sortAsc.value
  else { sortKey.value = k; sortAsc.value = true }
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
        server_id: props.serverId || 'plex-1',
        library_id: props.libraryId && props.libraryId !== 'default' ? props.libraryId : null,
        media_type: props.isTv ? 'tv' : 'movie',
        items: props.items.map(it => ({ key: it.key, tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })),
      }),
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    if (mine !== seq) return
    rows.value = data.rows || {}
    rules.value = data.rules || []
  } catch (e) {
    if (mine === seq) error.value = "Couldn't load the list. The log has the details."
    console.error('[LIST] load failed', e)
  } finally {
    if (mine === seq) loading.value = false
  }
}

// The parent's filters change the items; read the rows again for a new set of titles.
const itemKeys = computed(() => props.items.map(i => i.key).join(','))
watch([itemKeys, () => props.libraryId, () => props.serverId], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(load, 150)
}, { immediate: true })
watch(show, () => { limit.value = 200 })
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

defineExpose({ reload: load })
</script>

<template>
  <div class="library-list">
    <div class="list-bar">
      <label class="list-filter">
        <span>Show</span>
        <select v-model="show" class="control-select">
          <option v-for="f in FILTERS" :key="f.value" :value="f.value">{{ f.label }}</option>
        </select>
      </label>
      <span class="list-count">{{ visible.length }} of {{ items.length }} titles</span>
      <span v-if="loading" class="list-count">Loading…</span>
      <button type="button" class="list-btn list-reload" :disabled="loading" @click="load">Reload</button>
    </div>
    <div v-if="error" class="callout error">{{ error }}</div>
    <div class="table-wrap">
      <table class="list-table">
        <thead>
          <tr>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'title' }" @click="sortBy('title')">Title</button></th>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'poster' }" @click="sortBy('poster')">Poster</button></th>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'overlays' }" @click="sortBy('overlays')">Poster overlays</button></th>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'plan' }" @click="sortBy('plan')">Poster plan</button></th>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'following' }" @click="sortBy('following')">Following</button></th>
            <th v-if="isTv"><button type="button" class="sort-btn" :class="{ active: sortKey === 'cards' }" @click="sortBy('cards')">Title cards</button></th>
            <th v-if="isTv">Card overlays</th>
            <th><button type="button" class="sort-btn" :class="{ active: sortKey === 'rules' }" @click="sortBy('rules')">Rules</button></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="it in shown" :key="it.key" class="list-row" tabindex="0" @click="emit('select', it)" @keydown.enter="emit('select', it)">
            <td class="title-cell">{{ it.title }}<span v-if="it.year" class="muted"> ({{ it.year }})</span></td>
            <template v-if="rows[it.key]">
              <td>
                <span class="chip" :class="`src-${rows[it.key]!.poster.source}`">{{ posterText(rows[it.key]) }}</span>
              </td>
              <td :class="{ muted: !rows[it.key]!.poster.overlays }">{{ rows[it.key]!.poster.overlays || 'None' }}</td>
              <td :title="rows[it.key]!.plan.reason || 'Library default'">
                {{ planText(rows[it.key]) }}
                <small v-if="planNote(rows[it.key])" class="muted plan-note">{{ planNote(rows[it.key]) }}</small>
              </td>
              <td :class="{ muted: !rows[it.key]!.following }">
                {{ followingText(rows[it.key]) || 'No' }}
                <small v-if="rows[it.key]!.following?.overlays" class="muted"> with overlays</small>
              </td>
              <td v-if="isTv">
                {{ cardsText(rows[it.key]) }}
                <small v-if="cardsCount(rows[it.key])" class="muted"> · {{ cardsCount(rows[it.key]) }}</small>
              </td>
              <td v-if="isTv" :class="{ muted: !rows[it.key]!.cards?.overlays }">{{ rows[it.key]!.cards?.overlays || 'None' }}</td>
              <td>
                <span v-for="n in rows[it.key]!.rules" :key="n" class="rule-no" :title="ruleName(n)">{{ n }}</span>
                <span v-if="!rows[it.key]!.rules.length" class="muted">None</span>
              </td>
            </template>
            <td v-else :colspan="isTv ? 7 : 5" class="muted">{{ loading ? 'Loading…' : '' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="visible.length > shown.length" class="list-more">
      <button type="button" class="list-btn" @click="limit += 200">Show {{ Math.min(200, visible.length - shown.length) }} more</button>
    </div>
    <p v-if="!visible.length && !loading" class="muted">No titles match.</p>
  </div>
</template>

<style scoped>
.library-list { display: flex; flex-direction: column; gap: 10px; }
.list-bar { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.list-filter { display: flex; align-items: center; gap: 8px; font-size: var(--fs-small); }
.list-filter span { color: var(--text-secondary); }
.list-count { font-size: var(--fs-small); color: var(--text-secondary); }
.list-reload { margin-left: auto; }
.table-wrap { overflow-x: auto; }
.list-table { width: 100%; border-collapse: collapse; font-size: var(--fs-small); }
.list-table th {
  text-align: left;
  font-weight: 600;
  color: var(--muted, #8b93a7);
  padding: 6px 8px;
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.1));
  white-space: nowrap;
}
.list-table td {
  padding: 7px 8px;
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.06));
  vertical-align: top;
}
.list-row { cursor: pointer; }
.list-row:hover td, .list-row:focus td { background: rgba(255, 255, 255, 0.04); }
.title-cell { font-weight: 500; min-width: 180px; }
.muted { color: var(--text-secondary, #9aa4b2); }
.sort-btn { background: none; border: 0; padding: 0; color: inherit; font: inherit; cursor: pointer; }
.sort-btn.active { color: var(--accent); }
.chip {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid var(--border, rgba(255, 255, 255, 0.15));
  white-space: nowrap;
}
.chip.src-mediux, .chip.src-mediux_set { border-color: #a78bfa; }
.chip.src-design, .chip.src-fallback { border-color: var(--accent); }
.chip.src-by_hand { border-color: #f59e0b; }
.plan-note { display: block; }
.rule-no {
  display: inline-block;
  min-width: 20px;
  margin-right: 4px;
  padding: 0 6px;
  border-radius: 6px;
  text-align: center;
  background: rgba(255, 255, 255, 0.08);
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
