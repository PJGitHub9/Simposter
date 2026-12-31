<script setup lang="ts" generic="T extends Item">
// The library pages' List view (pr-116 edits): one row per title with what
// Simposter's database knows about it (POST /api/library-list, read only).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { compareTitles } from '@/services/sortTitle'
import { posterThumbUrl } from '@/services/posterThumb'
import type { Item } from './libraryListTypes'
import PosterModeMenu from '@/components/PosterModeMenu.vue'
import { groupIdFor, type PosterMode } from '@/services/posterModes'


type Row = {
  poster: { source: string; label: string; creator: string; preset: string | null; overlays: string | null; sent_at: string | null }
  plan: { mode: string; label: string; reason: string; rule: number | null; manual: boolean; library_default: boolean; follows: { creator: string; overlays: boolean } | null }
  rules: number[]
  following: { kind: string; label: string; creators: string[]; episodes: number; seasons: number; overlays: boolean } | null
  cards?: { source: string; label: string; creators: string[]; preset: string | null; episodes: number; overlaid: number; overlays: string | null }
}
type Rule = { n: number; source: string; value: string; mode: string }

// show: one of listShowOptions' values, picked in the page's Filter menu.
const props = defineProps<{ items: T[]; isTv: boolean; serverId?: string; libraryId?: string; show?: string }>()
const emit = defineEmits<{ (e: 'select', item: T): void }>()

const apiBase = getApiBase()
const rows = ref<Record<string, Row>>({})
const rules = ref<Rule[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

type SortKey = 'title' | 'poster' | 'plan' | 'cards' | 'rules'
const sortKey = ref<SortKey>('title')
const sortAsc = ref(true)
const limit = ref(200)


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

// Who or which preset made the poster, shown under its chip.
function posterBy(r: Row): string {
  return r.poster.creator || r.poster.preset || ''
}

// The plan's first line, and where the plan comes from (shown as a tag).
function planMain(r: Row): string {
  return r.plan.follows ? 'Follows the MediUX set' : r.plan.label
}
function planOrigin(r: Row): string {
  const p = r.plan
  if (p.follows) return [p.follows.creator, p.follows.overlays ? 'with overlays' : ''].filter(Boolean).join(', ')
  if (p.manual) return 'set by hand'
  if (p.rule) return `rule: ${ruleText(p.rule)}`
  if (p.library_default) return 'library default'
  return ''
}
// The following line, unless the plan line already says the poster follows.
function followLine(r: Row): string {
  const f = r.following
  if (!f || (r.plan.follows && f.kind === 'posters')) return ''
  const who = f.creators.length ? ` · ${f.creators.join(', ')}` : ''
  return `Following: ${f.label}${who}${f.overlays ? ' · with overlays' : ''}`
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
  if (p.rule && others.length) lines.push(`Also matches rule ${others.join(', ')}; rule ${p.rule} decides the poster (the more hands-off plan wins, then the higher rule).`)
  if (p.manual && r.rules.length) lines.push(`Matches rule ${r.rules.join(', ')}, but a plan set by hand beats rules.`)
  return lines.join('\n')
}

function cardsBy(r: Row): string {
  const c = r.cards
  if (!c) return ''
  return c.creators.length ? c.creators.join(', ') : (c.preset || '')
}

function arrow(k: SortKey): string {
  return sortKey.value === k ? (sortAsc.value ? ' ▲' : ' ▼') : ''
}

// A rule as it reads in Settings: where the label or tag lives and its name.
function ruleText(n: number): string {
  const r = rules.value.find(x => x.n === n)
  if (!r) return `Rule ${n}`
  const where = r.source === 'arr_tag' ? (props.isTv ? 'Sonarr tag' : 'Radarr tag') : 'Plex label'
  return `${where} "${r.value}"`
}

function ruleName(n: number): string {
  return `Rule ${n}: ${ruleText(n)}`
}

function sortValue(it: T, k: SortKey): string | number {
  const r = rows.value[it.key]
  switch (k) {
    case 'poster': return posterText(r)
    case 'plan': return planText(r)
    case 'cards': return r?.cards ? r.cards.episodes : -1
    case 'rules': return r ? (r.rules[0] ?? 999) : 999
  }
  return ''
}

const visible = computed(() => {
  const list = props.items.filter(it => matches(rows.value[it.key], props.show || ''))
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
watch(() => props.show, () => { limit.value = 200 })
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

// Ticked rows and the Poster plan menu for them (v2.1.19).
const ticked = ref<Set<string>>(new Set())
function toggle(key: string) {
  const next = new Set(ticked.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  ticked.value = next
}
const allShownTicked = computed(() => shown.value.length > 0 && shown.value.every(({ it }) => ticked.value.has(it.key)))
function toggleAll() {
  const next = new Set(ticked.value)
  if (allShownTicked.value) shown.value.forEach(({ it }) => next.delete(it.key))
  else shown.value.forEach(({ it }) => next.add(it.key))
  ticked.value = next
}
const tickedItems = computed(() => props.items.filter(it => ticked.value.has(it.key))
  .map(it => ({ tmdb_id: it.tmdb_id ?? null, tvdb_id: it.tvdb_id ?? null })))
const groupInfo = ref<{ id?: string } | null>(null)
const groupReady = ref(false)
async function loadGroup() {
  groupReady.value = false
  groupInfo.value = null
  const lib = props.libraryId && props.libraryId !== 'default' ? props.libraryId : ''
  if (!lib) return
  try {
    const res = await fetch(`${apiBase}/api/media-server/library-group?server_id=${encodeURIComponent(props.serverId || 'plex-1')}`
      + `&library_id=${encodeURIComponent(lib)}&media_type=${props.isTv ? 'tv' : 'movie'}`)
    if (res.ok) groupInfo.value = (await res.json()).group || null
  } catch { groupInfo.value = null }
  groupReady.value = true
}
watch([() => props.libraryId, () => props.serverId], () => { ticked.value = new Set(); loadGroup() }, { immediate: true })
const planGroupId = computed(() => groupIdFor(groupInfo.value, props.serverId || 'plex-1', String(props.libraryId || ''),
  props.isTv ? 'tv' : 'movie'))
function onPlanChanged(_mode: PosterMode | null, updated: number) {
  if (updated) { ticked.value = new Set(); load() }
}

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
      <button type="button" class="list-btn list-reload" :disabled="loading" @click="load">Reload</button>
    </div>
    <div v-if="ticked.size" class="tick-bar">
      <span class="list-count">{{ ticked.size }} ticked</span>
      <PosterModeMenu :group-id="planGroupId" :media-type="isTv ? 'tv' : 'movie'" :items="tickedItems"
        :disabled="!groupReady" send-now @changed="onPlanChanged" />
      <button type="button" class="list-btn" @click="ticked = new Set()">Clear</button>
    </div>
    <div v-if="error" class="callout error">{{ error }}</div>
    <div class="table-wrap">
      <table class="list-table" :class="{ tv: isTv }">
        <thead>
          <tr>
            <th class="col-tick"><input type="checkbox" :checked="allShownTicked" :disabled="!libraryId || libraryId === 'default'"
              aria-label="Tick every title shown" @change="toggleAll" /></th>
            <th class="col-title"><button type="button" class="sort-btn" :class="{ active: sortKey === 'title' }" @click="sortBy('title')">Title{{ arrow('title') }}</button></th>
            <th class="col-poster"><button type="button" class="sort-btn" :class="{ active: sortKey === 'poster' }" @click="sortBy('poster')">Poster{{ arrow('poster') }}</button></th>
            <th class="col-plan"><button type="button" class="sort-btn" :class="{ active: sortKey === 'plan' }" @click="sortBy('plan')">Poster plan{{ arrow('plan') }}</button></th>
            <th v-if="isTv" class="col-cards"><button type="button" class="sort-btn" :class="{ active: sortKey === 'cards' }" @click="sortBy('cards')">Title cards{{ arrow('cards') }}</button></th>
            <th class="col-rules"><button type="button" class="sort-btn" :class="{ active: sortKey === 'rules' }" @click="sortBy('rules')">Rules{{ arrow('rules') }}</button></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{ it, r } in shown" :key="it.key" class="list-row" :class="{ ticked: ticked.has(it.key) }" tabindex="0" @click="emit('select', it)" @keydown.enter="emit('select', it)">
            <td class="col-tick" @click.stop><input type="checkbox" :checked="ticked.has(it.key)"
              :disabled="!libraryId || libraryId === 'default'" :aria-label="`Tick ${it.title}`" @change="toggle(it.key)" /></td>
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
                <span v-if="r.poster.overlays" class="sub overlay-line">Overlays: {{ r.poster.overlays }}</span>
              </td>
              <td :title="whyTitle(r)">
                <span class="plan-main" :class="{ 'is-follow': !!r.plan.follows }">{{ planMain(r) }}</span>
                <span v-if="planOrigin(r)" class="tag">{{ planOrigin(r) }}</span>
                <span v-if="planNote(r)" class="sub">{{ planNote(r) }}</span>
                <span v-if="followLine(r)" class="sub follow-line">{{ followLine(r) }}</span>
              </td>
              <td v-if="isTv">
                <template v-if="r.cards">
                  <span class="chip" :class="`tone-${tone(r.cards.source)}`"><i class="dot"></i>{{ r.cards.label }}</span>
                  <span v-if="cardsBy(r)" class="sub">{{ cardsBy(r) }}</span>
                  <span v-if="r.cards.episodes" class="sub">{{ r.cards.episodes }} sent<template v-if="r.cards.overlaid"> · {{ r.cards.overlaid }} with overlays</template></span>
                  <span v-if="r.cards.overlays" class="sub overlay-line">Overlays: {{ r.cards.overlays }}</span>
                </template>
                <span v-else class="none">—</span>
              </td>
              <td>
                <div v-if="r.rules.length" class="rule-list">
                  <span v-for="n in r.rules" :key="n" class="rule-chip" :title="ruleName(n)"><b class="rule-no">{{ n }}</b>{{ ruleText(n) }}</span>
                </div>
                <span v-else class="none">—</span>
              </td>
            </template>
            <td v-else :colspan="isTv ? 4 : 3" class="sub">{{ loading ? 'Loading…' : '' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="visible.length > shown.length" class="list-more">
      <button type="button" class="list-btn" @click="limit += 200">Show {{ Math.min(200, visible.length - shown.length) }} more</button>
    </div>
    <p v-if="!visible.length && !loading" class="sub">No titles match.</p>
  </div>
</template>

<style scoped>
.library-list { display: flex; flex-direction: column; gap: 10px; }
.tick-bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 8px 10px; border: 1px solid var(--border); border-radius: 10px; background: rgba(255, 255, 255, 0.03); }
.col-tick { width: 34px; text-align: center; }
.list-row.ticked { background: rgba(167, 139, 250, 0.08); }
.list-bar { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.list-count { font-size: var(--fs-small); color: var(--text-secondary); }
.list-reload { margin-left: auto; }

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

.col-title { width: 26%; min-width: 220px; }
.col-poster { width: 20%; }
.col-plan { width: 27%; }
.col-rules { width: 27%; }
.tv .col-title { width: 22%; }
.tv .col-poster { width: 17%; }
.tv .col-plan { width: 23%; }
.tv .col-cards { width: 18%; }
.tv .col-rules { width: 20%; }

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

.plan-main { font-weight: 500; }
.plan-main.is-follow { color: color-mix(in srgb, #a78bfa 70%, var(--text-primary)); }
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

.rule-list { display: flex; flex-wrap: wrap; gap: 4px; }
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
