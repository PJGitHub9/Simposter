<script setup lang="ts">
// v2.1.1-beta.14: put a layer in a queue, make or rename one, and set its
// spots, without a Kometa import. Layers in one queue fill its spots in
// order (highest order first), so a layer that isn't drawn leaves no gap.
// Every member keeps its own copy of the spots (Kometa's format), so edits
// here are written to all of them. Spots are Kometa positions (align plus
// offsets in a 1000x1500 space), shown here in pixels of a 2000x3000 poster.
import { computed, ref } from 'vue'

interface QueueElement {
  name?: string
  type?: string
  text?: string
  placement?: string
  horizontal_align?: string
  vertical_align?: string
  horizontal_offset?: number | string
  vertical_offset?: number | string
  position_x?: number
  position_y?: number
  queue?: string
  queue_positions?: Array<Record<string, unknown>>
  weight?: number | string
}
type Spot = { horizontal_align: string; vertical_align: string; horizontal_offset: number; vertical_offset: number }

const props = defineProps<{ element: QueueElement; elements: QueueElement[] }>()

const KOMETA_TO_POSTER = 2
const PINS: Array<{ id: string; label: string; v: string; h: string }> = [
  { id: 'top-left', label: 'Top left', v: 'top', h: 'left' },
  { id: 'top-center', label: 'Top center', v: 'top', h: 'center' },
  { id: 'top-right', label: 'Top right', v: 'top', h: 'right' },
  { id: 'center-left', label: 'Middle left', v: 'center', h: 'left' },
  { id: 'center-center', label: 'Middle', v: 'center', h: 'center' },
  { id: 'center-right', label: 'Middle right', v: 'center', h: 'right' },
  { id: 'bottom-left', label: 'Bottom left', v: 'bottom', h: 'left' },
  { id: 'bottom-center', label: 'Bottom center', v: 'bottom', h: 'center' },
  { id: 'bottom-right', label: 'Bottom right', v: 'bottom', h: 'right' },
]

const num = (v: unknown, span: number): number => {
  if (v === undefined || v === null || v === '') return 0
  const t = String(v).trim()
  if (t.endsWith('%')) return Math.round((Number(t.slice(0, -1)) || 0) / 100 * span)
  return Number(t) || 0
}
const toSpot = (p: Record<string, unknown>): Spot => ({
  horizontal_align: String(p.horizontal_align || 'left').toLowerCase(),
  vertical_align: String(p.vertical_align || 'top').toLowerCase(),
  horizontal_offset: num(p.horizontal_offset, 1000),
  vertical_offset: num(p.vertical_offset, 1500),
})

const queueNames = computed(() => [...new Set(props.elements.map(e => e.queue).filter((q): q is string => !!q))])
const members = computed(() => props.elements
  .map((e, i) => ({ e, i }))
  .filter(m => m.e.queue && m.e.queue === props.element.queue)
  .sort((a, b) => num(b.e.weight, 0) - num(a.e.weight, 0) || a.i - b.i))
const spots = computed<Spot[]>(() => (props.element.queue_positions || []).map(toSpot))
const layerName = (e: QueueElement, i: number) => e.name || (e.text ? `"${e.text}"` : `Layer ${i + 1}`)

/** Write the spots to every layer in this queue. */
const setSpots = (next: Spot[]) => {
  for (const m of members.value) m.e.queue_positions = next.map(s => ({ ...s }))
}
const updateSpot = (i: number, patch: Partial<Spot>) => setSpots(spots.value.map((s, j) => (j === i ? { ...s, ...patch } : s)))
const pinOf = (s: Spot) => `${s.vertical_align}-${s.horizontal_align}`
const setPin = (i: number, id: string) => {
  const p = PINS.find(x => x.id === id)
  if (p) updateSpot(i, { vertical_align: p.v, horizontal_align: p.h })
}
const addSpot = () => {
  const list = spots.value
  const last = list[list.length - 1]
  if (!last) return
  const prev = list[list.length - 2]
  // Same step as the last two spots; one spot: the next row down (up from the bottom).
  const dx = prev && prev.horizontal_align === last.horizontal_align ? last.horizontal_offset - prev.horizontal_offset : 0
  const dy = prev && prev.vertical_align === last.vertical_align ? last.vertical_offset - prev.vertical_offset : (dx ? 0 : 70)
  setSpots([...list, { ...last, horizontal_offset: last.horizontal_offset + dx, vertical_offset: last.vertical_offset + dy }])
}
const removeSpot = (i: number) => { if (spots.value.length > 1) setSpots(spots.value.filter((_, j) => j !== i)) }

/** This layer's own position as a Kometa spot. */
const ownSpot = (): Spot => {
  const e = props.element
  if (e.placement === 'kometa') return toSpot(e as Record<string, unknown>)
  return { horizontal_align: 'left', vertical_align: 'top',
    horizontal_offset: Math.round((e.position_x ?? 0.05) * 1000), vertical_offset: Math.round((e.position_y ?? 0.05) * 1500) }
}

const newName = ref('')
const choice = computed(() => props.element.queue || '')
const join = (value: string) => {
  const e = props.element
  if (!value) { leave(); return }
  if (value === '__new__') {
    let n = 1
    while (queueNames.value.includes(`queue ${n}`)) n++
    const first = ownSpot()
    e.queue = `queue ${n}`
    e.weight = 10
    e.queue_positions = [first, { ...first, vertical_offset: first.vertical_offset + 70 }]
    return
  }
  const other = props.elements.find(x => x !== e && x.queue === value)
  const lowest = Math.min(...props.elements.filter(x => x.queue === value).map(x => num(x.weight, 0)))
  e.queue = value
  e.weight = Number.isFinite(lowest) ? lowest - 10 : 10
  e.queue_positions = (other?.queue_positions || [ownSpot()]).map(p => ({ ...toSpot(p) }))
}
const leave = () => {
  const e = props.element
  delete e.queue
  delete e.queue_positions
  delete e.weight
}
const rename = () => {
  const name = newName.value.trim()
  const old = props.element.queue
  if (!name || !old || name === old) { newName.value = ''; return }
  for (const x of props.elements) if (x.queue === old) x.queue = name
  newName.value = ''
}
const move = (dir: -1 | 1) => {
  const list = members.value
  const at = list.findIndex(m => m.e === props.element)
  const other = list[at + dir]
  if (at < 0 || !other) return
  // Give every member a clean order (30, 20, 10...), then swap the two.
  const order = list.map(m => m.e)
  ;[order[at], order[at + dir]] = [order[at + dir]!, order[at]!]
  order.forEach((x, k) => { x.weight = (order.length - k) * 10 })
}
const slotOf = computed(() => members.value.findIndex(m => m.e === props.element))
</script>

<template>
  <div class="q look-sec">
    <div class="look-sec-title">Queue</div>
    <p class="q-help">Layers in the same queue fill its spots in order, so a layer that isn't shown leaves no gap (like a stack of badges).</p>
    <label class="q-field">
      <span>This layer's queue</span>
      <select :value="choice" @change="join(($event.target as HTMLSelectElement).value)">
        <option value="">Not in a queue</option>
        <option v-for="q in queueNames" :key="q" :value="q">{{ q }}</option>
        <option value="__new__">New queue…</option>
      </select>
    </label>

    <template v-if="element.queue">
      <div class="q-sub">Order</div>
      <ol class="q-members">
        <li v-for="(m, k) in members" :key="m.i" :class="{ me: m.e === element }">
          <span class="q-n">{{ k + 1 }}</span>
          <span class="q-name">{{ layerName(m.e, m.i) }}</span>
          <span v-if="m.e === element" class="q-btns">
            <button type="button" :disabled="slotOf === 0" aria-label="Move up in the queue" @click="move(-1)">↑</button>
            <button type="button" :disabled="slotOf === members.length - 1" aria-label="Move down in the queue" @click="move(1)">↓</button>
          </span>
        </li>
      </ol>

      <div class="q-sub">Spots <em>(distances in pixels of a 2000×3000 poster; shared by every layer in "{{ element.queue }}")</em></div>
      <div v-for="(s, i) in spots" :key="i" class="q-spot">
        <span class="q-n">{{ i + 1 }}</span>
        <select :value="pinOf(s)" :aria-label="`Spot ${i + 1} corner`" @change="setPin(i, ($event.target as HTMLSelectElement).value)">
          <option v-for="p in PINS" :key="p.id" :value="p.id">{{ p.label }}</option>
        </select>
        <label class="q-num"><em>across</em>
          <input type="number" step="10" :value="s.horizontal_offset * KOMETA_TO_POSTER" :aria-label="`Spot ${i + 1} distance across`"
            @change="updateSpot(i, { horizontal_offset: Math.round(Number(($event.target as HTMLInputElement).value) / KOMETA_TO_POSTER) || 0 })" />
        </label>
        <label class="q-num"><em>down</em>
          <input type="number" step="10" :value="s.vertical_offset * KOMETA_TO_POSTER" :aria-label="`Spot ${i + 1} distance down`"
            @change="updateSpot(i, { vertical_offset: Math.round(Number(($event.target as HTMLInputElement).value) / KOMETA_TO_POSTER) || 0 })" />
        </label>
        <button type="button" class="q-x" :disabled="spots.length < 2" :aria-label="`Remove spot ${i + 1}`" @click="removeSpot(i)">✕</button>
      </div>
      <p v-if="members.length > spots.length" class="q-warn">There are more layers than spots: the last {{ members.length - spots.length }} won't show when all are shown.</p>
      <div class="q-actions">
        <button type="button" class="q-btn" @click="addSpot">Add a spot</button>
        <span class="q-rename">
          <input v-model="newName" type="text" placeholder="Rename the queue" aria-label="New queue name" @keyup.enter="rename" />
          <button type="button" class="q-btn" :disabled="!newName.trim()" @click="rename">Rename</button>
        </span>
        <button type="button" class="q-btn quiet" @click="leave">Take out of the queue</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.q { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 0.5rem; padding: 0.6rem 0.7rem 0.7rem; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 8px; background: rgba(255, 255, 255, 0.015); }
.look-sec-title { font-size: var(--fs-caption); font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent, #3dd6b7); }
.q-help { margin: -0.2rem 0 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); line-height: 1.4; }
.q-field { display: flex; flex-direction: column; gap: 0.2rem; max-width: 18rem; }
.q-field span, .q-sub { font-size: var(--fs-caption); color: var(--text-secondary, #888); font-weight: 600; }
.q-sub em, .q-num em { font-style: normal; font-weight: 400; }
select, input { padding: 0.32rem 0.4rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-primary, #fff); font-size: var(--fs-small); color-scheme: dark; }
select:focus, input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.q-members { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 0.2rem; }
.q-members li { display: flex; align-items: center; gap: 0.5rem; padding: 0.25rem 0.4rem; border-radius: 5px; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.q-members li.me { background: rgba(61, 214, 183, 0.1); color: var(--text-primary, #fff); }
.q-n { flex-shrink: 0; width: 1.4rem; height: 1.4rem; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; background: rgba(255, 255, 255, 0.07); font-size: var(--fs-caption); color: var(--text-secondary, #9aa4b2); }
.q-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q-btns { display: inline-flex; gap: 0.25rem; }
.q-btns button, .q-x { min-width: 28px; min-height: 28px; padding: 0; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-secondary, #aaa); cursor: pointer; }
.q-btns button:disabled, .q-x:disabled { opacity: 0.35; cursor: default; }
.q-spot { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
.q-num { display: inline-flex; align-items: center; gap: 0.3rem; font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.q-num input { width: 5.5rem; }
.q-warn { margin: 0; font-size: var(--fs-caption); color: #f5b84a; }
.q-actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.q-rename { display: inline-flex; gap: 0.35rem; }
.q-rename input { width: 10rem; }
.q-btn { padding: 0.32rem 0.7rem; min-height: 30px; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); cursor: pointer; }
.q-btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.q-btn:disabled { opacity: 0.45; cursor: default; }
.q-btn.quiet { color: var(--text-secondary, #9aa4b2); }
:root[data-theme='light'] .look-sec-title { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] select, :root[data-theme='light'] input { color-scheme: light; }
</style>
