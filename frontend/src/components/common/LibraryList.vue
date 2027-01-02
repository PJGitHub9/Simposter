<script setup lang="ts" generic="T extends BrowserItem">
// The library pages' List view: one row per title with its poster plan and
// where it comes from, its servers, its status and the plan menu. What was
// last sent, the overlays per piece and the rules are under "More columns".
// Phones get cards.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { compareTitles } from '@/services/sortTitle'
import { posterThumbUrl } from '@/services/posterThumb'
import { MODE_HELP, MODE_LABELS, type PosterMode } from '@/services/posterModes'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import type { BrowserItem, LibraryBrowser, Row } from '../library/useLibraryBrowser'

const props = defineProps<{
  // Filtered and sorted by the page.
  items: T[]
  isTv: boolean
  browser: LibraryBrowser
  // The page's sort: a change drops a column sort made here.
  order: string
}>()
const emit = defineEmits<{ (e: 'select', item: T): void }>()

const b = props.browser
const settings = useSettingsStore()
const rules = computed(() => b.rules.value)
const canChange = computed(() => !!b.groupId.value)

const MORE_KEY = 'simposter-library-more-columns'
const more = ref((() => { try { return localStorage.getItem(MORE_KEY) === '1' } catch { return false } })())
watch(more, (v) => { try { localStorage.setItem(MORE_KEY, v ? '1' : '0') } catch { /* private window */ } })

// --- Order -------------------------------------------------------------------------

type SortKey = '' | 'title' | 'poster' | 'plan' | 'cards' | 'overlays' | 'rules'
const sortKey = ref<SortKey>('')
const sortAsc = ref(true)
watch(() => props.order, () => { sortKey.value = '' })
const limit = ref(200)
watch([b.chip, b.recordFilter, b.overlayFilter, () => props.order], () => { limit.value = 200 })

function sortValue(it: T, k: SortKey): string | number {
  const r = b.rows.value[it.key]
  if (!r) return k === 'cards' ? -1 : '~'
  switch (k) {
    case 'poster': return `${r.conflict ? '0' : '1'}${r.poster.label} ${r.poster.creator || r.poster.preset || ''}`
    case 'plan': return `${planMain(r)} ${planOrigin(r)}`
    case 'cards': return r.cards ? r.cards.episodes : -1
    case 'overlays': return overlayLines(r).filter(l => l.state === 'on').map(l => l.text).join(', ') || '~'
    case 'rules': return leadRule(r)?.rule ?? 999
  }
  return ''
}
const ordered = computed(() => {
  const k = sortKey.value
  if (!k) return props.items
  const dir = sortAsc.value ? 1 : -1
  return [...props.items].sort((x, y) => {
    if (k === 'title') return dir * compareTitles(x.title, y.title)
    const va = sortValue(x, k)
    const vb = sortValue(y, k)
    const c = typeof va === 'number' && typeof vb === 'number' ? va - vb : String(va).localeCompare(String(vb))
    return dir * (c || compareTitles(x.title, y.title))
  })
})
const shown = computed(() => ordered.value.slice(0, limit.value).map(it => ({ it, r: b.rows.value[it.key] as Row | undefined })))

function sortBy(k: SortKey) {
  if (sortKey.value === k) sortAsc.value = !sortAsc.value
  else { sortKey.value = k; sortAsc.value = true }
}
const arrow = (k: SortKey) => (sortKey.value === k ? (sortAsc.value ? ' ▲' : ' ▼') : '')

// --- Ticking -----------------------------------------------------------------------

const order = computed(() => ordered.value.map(i => i.key))
const allPicked = computed(() => order.value.length > 0 && order.value.every(k => b.picked.value.has(k)))
const somePicked = computed(() => !allPicked.value && order.value.some(k => b.picked.value.has(k)))

// --- The row's plan menu -------------------------------------------------------------

const PLAN_CHOICES: { mode: PosterMode; group: string }[] = [
  { mode: 'full', group: 'Simposter makes it' },
  { mode: 'mediux', group: 'MediUX' },
  { mode: 'mediux_overlay', group: 'MediUX' },
  { mode: 'leave_alone', group: "Keep the server's poster" },
  { mode: 'overlay_only', group: "Keep the server's poster" },
]
const menuKey = ref<string | null>(null)
const toggleMenu = (key: string) => { menuKey.value = menuKey.value === key ? null : key }
function onDocClick(e: MouseEvent) {
  if (menuKey.value && !(e.target as HTMLElement | null)?.closest('.col-menu')) menuKey.value = null
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') menuKey.value = null }
onMounted(() => { document.addEventListener('click', onDocClick); document.addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('click', onDocClick); document.removeEventListener('keydown', onKey) })
function pickPlan(it: T, mode: PosterMode | null) {
  menuKey.value = null
  b.ask('set-plan', [it], mode)
}

// --- What a row says ----------------------------------------------------------------

const planMain = (r: Row) => (r.plan.follows ? 'Follows the MediUX set' : r.plan.label)
function planOrigin(r: Row): string {
  const p = r.plan
  if (p.follows) return ['Followed set', p.follows.creator, p.follows.overlays ? 'with overlays' : ''].filter(Boolean).join(', ')
  if (p.manual) return 'Set by hand'
  if (p.rule) return `Tag rule ${p.rule}`
  return 'Library default'
}
const planLine = (r: Row) => (r.poster.overlays ? `${planMain(r)} · overlays: ${r.poster.overlays}` : planMain(r))
function planNote(r: Row): string {
  if (!r.plan.follows) return ''
  const p = r.plan
  return `If you stop following: ${p.label} (${p.manual ? 'set by hand' : p.rule ? `rule ${p.rule}` : 'library default'})`
}
function followLine(r: Row): string {
  const f = r.following
  if (!f || (r.plan.follows && f.kind === 'posters')) return ''
  const who = f.creators.length ? ` · ${f.creators.join(', ')}` : ''
  return `Following: ${f.label}${who}${f.overlays ? ' · with overlays' : ''}`
}
const posterBy = (r: Row) => r.poster.creator || r.poster.preset || ''
function sentText(r: Row): string {
  const at = r.poster.sent_at
  if (!at) return ''
  const d = new Date(String(at).replace(' ', 'T') + (String(at).endsWith('Z') ? '' : 'Z'))
  return isNaN(d.getTime()) ? '' : `Sent ${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`
}
const cardsBy = (r: Row) => (r.cards ? (r.cards.creators.length ? r.cards.creators.join(', ') : (r.cards.preset || '')) : '')

// "Why this poster" on hover, like the editor.
function whyTitle(r: Row): string {
  const p = r.plan
  const origin = p.follows ? 'Follows a MediUX set' : p.manual ? 'Set by hand' : p.rule ? `Tag rule ${p.rule} (${ruleText(p.rule)})` : 'Library default'
  const lines = [`Why this poster: ${origin}: ${planMain(r)}.`]
  const by = posterBy(r)
  lines.push(`Now: ${r.poster.label}${by ? ` (${by})` : ''}${r.poster.overlays ? `, overlays from ${r.poster.overlays}` : ''}.`)
  lines.push(sentText(r) ? `${sentText(r)}.` : "Simposter hasn't sent this poster yet.")
  const others = r.rules.filter(n => n !== p.rule)
  if (p.rule && others.length) lines.push(`Also matches rule ${others.join(', ')}; rule ${p.rule} decides the poster (the more hands-off plan wins; on a tie a Plex label rule beats a tag rule, then the higher rule wins).`)
  if (p.manual && r.rules.length) lines.push(`Matches rule ${r.rules.join(', ')}, but a plan set by hand beats rules.`)
  return lines.join('\n')
}

type ServerState = { key: string; name: string; state: '' | 'changed' | 'failed'; text: string }
function servers(it: T): ServerState[] {
  const list = b.copies(it).map(c => ({ id: c.server_id, key: c.rating_key }))
  for (const id of it.also_on || []) if (!list.some(c => c.id === id)) list.push({ id, key: '' })
  return list.map(c => {
    const name = mediaServerLabel(c.id, settings.mediaServers.value)
    const failed = !!b.failedKeys.value?.has(`${c.id}:${c.key}`)
    const changed = !!c.key && b.isChanged({ key: c.key, title: it.title })
    return { key: `${c.id}:${c.key}`, name,
      state: failed ? 'failed' : changed ? 'changed' : '',
      text: failed ? `${name}: the last send failed` : changed ? `${name}: poster changed on the server` : name }
  })
}

type Badge = { tone: 'neutral' | 'success' | 'warning' | 'danger' | 'info'; text: string; why: string }
function badges(it: T, r: Row): Badge[] {
  const out: Badge[] = []
  if (b.isFailed(it)) out.push({ tone: 'danger', text: 'Failed', why: 'The last send failed. History has the reason.' })
  if (r.overlays?.missing) out.push({ tone: 'warning', text: r.overlays.reason?.text || 'Should have overlays', why: 'Fix sends this poster again with its overlays. This is fine stops flagging it until its plan changes.' })
  if (r.conflict) out.push({ tone: 'warning', text: r.conflict.label, why: r.conflict.why })
  if (b.isChanged(it)) out.push({ tone: 'info', text: 'Changed on server', why: 'The poster was changed outside Simposter. See History, Changed on server.' })
  const wait = out.length ? '' : b.waitsFor(it)
  if (wait === 'mediux') out.push({ tone: 'neutral', text: 'Waiting for MediUX', why: 'None of your MediUX creators has a poster for it yet.' })
  if (wait === 'art') out.push({ tone: 'neutral', text: 'Waiting for art', why: 'It uses your fallback until better art is out. Simposter keeps checking.' })
  if (!out.length && b.isLeftAlone(r)) out.push({ tone: 'neutral', text: "Don't touch", why: "Simposter doesn't send to this title on its own." })
  return out
}
function keepTip(r: Row): string {
  return r.plan.mode === 'mediux' || r.plan.mode === 'mediux_overlay'
    ? "Keep the poster you sent. Its overlays still update, and MediUX still does the seasons and title cards. Resume plan on the title's page undoes it."
    : "Keep the poster you sent. Its overlays still update. Resume plan on the title's page undoes it."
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

function ruleText(n: number): string {
  const r = rules.value.find(x => x.n === n)
  if (!r) return `Rule ${n}`
  const where = r.source === 'arr_tag' ? (props.isTv ? 'Sonarr tag' : 'Radarr tag') : 'Plex label'
  return `${where} "${r.value}"`
}
const ruleValue = (n: number) => rules.value.find(x => x.n === n)?.value || `Rule ${n}`
// The Rules column: the rule that decides the plan (else the first that
// decides a piece), the rest behind "+N".
const decides = (r: Row) => r.decides || (r.plan.rule ? [{ piece: 'plan', label: 'Poster plan', rule: r.plan.rule }] : [])
function leadRule(r: Row): { rule: number; label: string } | null {
  const d = decides(r)[0]
  return d ? { rule: d.rule, label: d.piece === 'plan' ? 'Plan' : d.label } : null
}
function ruleDetails(r: Row): { n: number; text: string; what: string }[] {
  const d = decides(r)
  return r.rules.map(n => {
    const what = d.filter(x => x.rule === n).map(x => x.label)
    return { n, text: ruleText(n), what: what.length ? what.join(', ') : 'nothing here (another rule wins)' }
  })
}
const rulesTip = (r: Row) => ruleDetails(r).map(x => `Rule ${x.n}: ${x.text} → ${x.what}`).join('\n')
const openRules = ref<Set<string>>(new Set())
function toggleRules(key: string) {
  const s = new Set(openRules.value)
  if (s.has(key)) s.delete(key); else s.add(key)
  openRules.value = s
}
</script>

<template>
  <div class="library-list">
    <div class="list-bar">
      <span>{{ items.length.toLocaleString() }} title{{ items.length === 1 ? '' : 's' }}<template v-if="b.loadingRows.value"> · Loading…</template></span>
      <label class="more-toggle" title="What was last sent, overlays on each piece and the rules that match">
        <input v-model="more" type="checkbox" /> More columns
      </label>
    </div>
    <div class="table-wrap" :class="{ wide: more }">
      <table class="list-table">
        <thead>
          <tr>
            <th class="col-pick">
              <input type="checkbox" class="pick" :checked="allPicked" :indeterminate.prop="somePicked" :disabled="!items.length"
                     aria-label="Select every title shown" @change="b.setPicked(order, !allPicked)" />
            </th>
            <th><button type="button" class="sort-btn" @click="sortBy('title')">Title{{ arrow('title') }}</button></th>
            <th><button type="button" class="sort-btn" @click="sortBy('plan')">Poster plan{{ arrow('plan') }}</button></th>
            <th v-if="isTv"><button type="button" class="sort-btn" @click="sortBy('cards')">Title cards{{ arrow('cards') }}</button></th>
            <template v-if="more">
              <th><button type="button" class="sort-btn" @click="sortBy('poster')">Poster on record{{ arrow('poster') }}</button></th>
              <th><button type="button" class="sort-btn" @click="sortBy('overlays')">Overlays{{ arrow('overlays') }}</button></th>
              <th><button type="button" class="sort-btn" @click="sortBy('rules')">Rules{{ arrow('rules') }}</button></th>
            </template>
            <th>Servers</th>
            <th>Status</th>
            <th><span class="sr-only">Plan menu</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{ it, r } in shown" :key="it.key" class="list-row" :class="{ picked: b.picked.value.has(it.key), 'menu-open': menuKey === it.key }"
              tabindex="0" @click="emit('select', it)" @keydown.enter.self="emit('select', it)">
            <td class="col-pick" @click.stop>
              <input type="checkbox" class="pick" :checked="b.picked.value.has(it.key)" :aria-label="`Select ${it.title}`"
                     @click="b.toggle(it.key, $event.shiftKey, order)" />
            </td>
            <td class="col-title">
              <div class="title-wrap">
                <img v-if="it.poster" class="thumb" :src="posterThumbUrl(it.poster) || undefined" alt="" loading="lazy" decoding="async" />
                <span v-else class="thumb" aria-hidden="true"></span>
                <div class="title-text">
                  <strong>{{ it.title }}</strong>
                  <span v-if="it.year" class="sub">{{ it.year }}</span>
                </div>
              </div>
            </td>
            <template v-if="r">
              <td class="col-plan" :title="whyTitle(r)">
                {{ planLine(r) }}
                <span class="sub">{{ planOrigin(r) }}</span>
                <span v-if="planNote(r)" class="sub">{{ planNote(r) }}</span>
                <span v-if="followLine(r)" class="sub">{{ followLine(r) }}</span>
              </td>
              <td v-if="isTv" class="col-extra" data-label="Title cards">
                <template v-if="r.cards">
                  {{ r.cards.label }}
                  <span v-if="cardsBy(r)" class="sub">{{ cardsBy(r) }}</span>
                  <span v-if="r.cards.episodes" class="sub">{{ r.cards.episodes }} sent</span>
                </template>
                <span v-else class="none">—</span>
              </td>
              <template v-if="more">
                <td class="col-extra" data-label="Poster on record">
                  {{ r.poster.label }}
                  <span v-if="posterBy(r)" class="sub">{{ posterBy(r) }}</span>
                  <span v-if="sentText(r)" class="sub">{{ sentText(r) }}</span>
                  <span v-if="r.kept_by_hand && r.poster.source === 'by_hand'" class="sub" title="The plan leaves this poster alone. Resume plan on the title's page hands it back.">Kept by hand</span>
                </td>
                <td class="col-extra" data-label="Overlays">
                  <div class="ov-list">
                    <template v-for="l in overlayLines(r)" :key="l.piece">
                      <span class="ov-piece">{{ l.piece }}</span>
                      <span :class="`ov-${l.state}`">{{ l.text }}</span>
                    </template>
                  </div>
                </td>
                <td class="col-extra" data-label="Rules" :title="rulesTip(r)">
                  <template v-if="r.rules.length">
                    <span v-if="leadRule(r)">{{ leadRule(r)!.rule }}. {{ leadRule(r)!.label }}: {{ ruleValue(leadRule(r)!.rule) }}</span>
                    <button v-if="r.rules.length > (leadRule(r) ? 1 : 0)" type="button" class="link-btn" :aria-expanded="openRules.has(it.key)" @click.stop="toggleRules(it.key)">
                      {{ openRules.has(it.key) ? 'Less' : `+${r.rules.length - (leadRule(r) ? 1 : 0)}` }}
                    </button>
                  </template>
                  <span v-else class="none">—</span>
                  <ul v-if="openRules.has(it.key)" class="rule-details">
                    <li v-for="d in ruleDetails(r)" :key="d.n">{{ d.n }}. {{ d.text }} → {{ d.what }}</li>
                  </ul>
                </td>
              </template>
              <td class="col-servers">
                <span v-for="s in servers(it)" :key="s.key" class="server" :class="s.state" :title="s.text">
                  <i aria-hidden="true"></i>{{ s.name }}<span v-if="s.state" class="sr-only">: {{ s.state === 'failed' ? 'last send failed' : 'changed on server' }}</span>
                </span>
              </td>
              <td class="col-status" @click.stop>
                <div class="status">
                  <StatusBadge v-for="s in badges(it, r)" :key="s.text" :tone="s.tone" :title="s.why">{{ s.text }}</StatusBadge>
                  <span v-if="!badges(it, r).length" class="none" title="Nothing flagged">No issues</span>
                  <div v-if="r.overlays?.missing || r.conflict" class="status-actions">
                    <template v-if="r.overlays?.missing">
                      <UiButton variant="primary" size="sm" :disabled="b.busy.value || !canChange" title="Preview, then send this poster again with its overlays" @click="b.ask('fix-overlays', [it])">Fix</UiButton>
                      <UiButton size="sm" :disabled="b.busy.value || !canChange" title="Stop flagging it until its plan changes" @click="b.quiet('overlays-fine', [it])">This is fine</UiButton>
                    </template>
                    <UiButton v-if="r.conflict" size="sm" :disabled="b.busy.value" :title="keepTip(r)" @click="b.quiet('keep-mine', [it])">Keep mine</UiButton>
                  </div>
                </div>
              </td>
              <td class="col-menu" @click.stop>
                <UiButton size="sm" :disabled="!canChange || b.busy.value" :aria-label="`Plan for ${it.title}`" :aria-expanded="menuKey === it.key" aria-haspopup="menu"
                          :title="canChange ? 'Change the poster plan' : 'Pick a library to change plans here'" @click="toggleMenu(it.key)">Plan</UiButton>
                <div v-if="menuKey === it.key" class="plan-menu" role="menu">
                  <template v-for="(c, i) in PLAN_CHOICES" :key="c.mode">
                    <div v-if="i === 0 || PLAN_CHOICES[i - 1]?.group !== c.group" class="menu-group">{{ c.group }}</div>
                    <button type="button" role="menuitemradio" class="menu-item" :aria-checked="r.plan.mode === c.mode"
                            :title="MODE_HELP[c.mode]" @click="pickPlan(it, c.mode)">
                      <span class="menu-check">{{ r.plan.mode === c.mode ? '✓' : '' }}</span>{{ MODE_LABELS[c.mode] }}
                    </button>
                  </template>
                  <button type="button" role="menuitem" class="menu-item back" :disabled="!r.plan.manual"
                          :title="r.plan.manual ? 'Forget the plan set by hand: the library rules and default decide again' : 'This plan already comes from the library rules'"
                          @click="pickPlan(it, null)">
                    <span class="menu-check"></span>Back to rules
                  </button>
                  <p class="menu-note">Opens the choices first: overlays, If missing, and what is sent.</p>
                </div>
              </td>
            </template>
            <td v-else :colspan="(isTv ? 5 : 4) + (more ? 3 : 0)" class="col-extra">{{ b.loadingRows.value ? 'Loading…' : '' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="items.length > shown.length" class="list-more">
      <UiButton size="sm" @click="limit += 200">Show {{ Math.min(200, items.length - shown.length) }} more</UiButton>
    </div>
    <p v-if="!items.length" class="none">No titles match.</p>
  </div>
</template>

<style scoped>
.library-list { display: flex; flex-direction: column; gap: var(--space-2); }
.list-bar { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); font-size: var(--fs-small); color: var(--text-secondary); }
.more-toggle { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

/* No overflow on wide screens, so the plan menu isn't cut off. */
.table-wrap { border: 1px solid var(--border); border-radius: var(--radius-lg); }
.list-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: var(--fs-small); color: var(--text-primary); }
th {
  text-align: left; font-weight: 500; font-size: var(--fs-meta); color: var(--text-secondary);
  padding: var(--space-2) var(--space-3); background: var(--surface-soft); border-bottom: 1px solid var(--border); white-space: nowrap;
}
th:first-child { border-top-left-radius: var(--radius-lg); }
th:last-child { border-top-right-radius: var(--radius-lg); }
td { padding: var(--space-2) var(--space-3); border-bottom: 1px solid var(--border); vertical-align: middle; }
tbody tr:last-child td { border-bottom: 0; }
.sort-btn { padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
.list-row { cursor: pointer; }
.list-row:hover td { background: color-mix(in srgb, var(--accent) 6%, transparent); }
.list-row.picked td { background: color-mix(in srgb, var(--accent) 10%, transparent); }
.list-row:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.pick { width: 16px; height: 16px; accent-color: var(--accent); cursor: pointer; vertical-align: middle; }
.col-pick { width: 34px; padding-right: 0; }
.col-title { min-width: 190px; }
.col-plan { min-width: 180px; }
.col-menu { position: relative; width: 1%; }
.title-wrap { display: flex; align-items: center; gap: var(--space-3); }
.thumb { width: 34px; height: 51px; flex: none; border-radius: 4px; object-fit: cover; background: var(--surface-soft); }
.title-text { display: flex; flex-direction: column; min-width: 0; }
.title-text strong { font-weight: 600; }
.sub { display: block; margin-top: 2px; font-size: var(--fs-meta); color: var(--text-secondary); }
.none { color: var(--text-secondary); font-size: var(--fs-meta); }

.server { display: inline-flex; align-items: center; gap: 4px; margin-right: var(--space-2); font-size: var(--fs-meta); color: var(--text-secondary); white-space: nowrap; }
.server i { width: 7px; height: 7px; border-radius: 50%; background: var(--text-tertiary); }
.server.changed i { background: var(--info); }
.server.failed i { background: var(--danger); }
.status { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; cursor: default; }
.status :deep(.ui-badge) { white-space: normal; }
.status-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }

.ov-list { display: grid; grid-template-columns: auto 1fr; gap: 1px var(--space-2); font-size: var(--fs-meta); }
.ov-piece, .ov-none { color: var(--text-secondary); }
.ov-missing { color: var(--warning); }
.link-btn { margin-left: 6px; padding: 0; border: 0; background: none; color: var(--accent); font: inherit; cursor: pointer; }
.rule-details { margin: 4px 0 0; padding: 0; list-style: none; font-size: var(--fs-meta); color: var(--text-secondary); }

.list-row.menu-open td { position: relative; z-index: 5; }
.plan-menu {
  position: absolute; z-index: 30; top: 100%; right: var(--space-3); width: 250px; padding: 4px; text-align: left; cursor: default;
  border-radius: var(--radius-md); border: 1px solid var(--border); background: var(--surface); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
}
.menu-group { padding: 6px 8px 2px; font-size: var(--fs-caption); color: var(--text-secondary); }
.menu-item {
  display: flex; align-items: center; width: 100%; padding: 6px 8px; border: 0; border-radius: var(--radius-sm);
  background: none; color: var(--text-primary); font-size: var(--fs-small); text-align: left; cursor: pointer;
}
.menu-item:hover:not(:disabled), .menu-item:focus-visible { background: color-mix(in srgb, var(--accent) 14%, transparent); }
.menu-item:disabled { color: var(--text-secondary); opacity: 0.6; cursor: default; }
.menu-item.back { border-top: 1px solid var(--border); border-radius: 0; }
.menu-check { display: inline-block; width: 18px; flex: none; color: var(--accent); }
.menu-note { margin: 4px 8px; font-size: var(--fs-caption); color: var(--text-secondary); }
.list-more { display: flex; justify-content: center; }

@media (min-width: 721px) and (max-width: 1200px) { .table-wrap { overflow-x: auto; } .table-wrap:has(.menu-open) { overflow: visible; } }
@media (min-width: 721px) { .table-wrap.wide { overflow-x: auto; } .table-wrap.wide:has(.menu-open) { padding-bottom: 260px; } }

/* Phones: one card per title. */
@media (max-width: 720px) {
  .table-wrap { border: 0; }
  .list-table, tbody { display: block; }
  thead { display: none; }
  .list-row {
    display: grid; grid-template-columns: auto minmax(0, 1fr) auto; column-gap: var(--space-3); row-gap: var(--space-2);
    margin-bottom: var(--space-2); padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-lg);
  }
  td, .list-row.menu-open td { display: block; position: static; z-index: auto; padding: 0; border: 0; min-width: 0; }
  .list-row:hover td, .list-row.picked td { background: transparent; }
  .list-row.picked { border-color: var(--accent); }
  .list-row.menu-open { position: relative; z-index: 25; }
  .col-pick { grid-column: 1; grid-row: 1; align-self: center; width: auto; }
  .col-title { grid-column: 2; grid-row: 1; }
  td.col-menu { grid-column: 3; grid-row: 1; align-self: start; width: auto; }
  .col-plan, .col-extra, .col-servers, .col-status { grid-column: 1 / -1; }
  .col-extra[data-label]::before { content: attr(data-label); display: block; font-size: var(--fs-caption); color: var(--text-secondary); }
  .plan-menu { top: 56px; }
}
</style>
