<script setup lang="ts">
// v2.1.2: stacks, the easy way to use a Kometa queue. Layers in a stack line up
// one after another from a corner, in the stack's direction, with a gap between
// them. A layer that isn't shown takes no room, so the next one moves up.
//   - the order is the layer list's order (see services/overlayStacks.ts)
//   - distances are pixels of the overlay's own image (poster, title card, thumb art)
//   - every layer in the stack keeps a copy of its settings ("queue_stack"),
//     as Kometa does with a queue's positions
// Queues imported from Kometa files keep their fixed spots until "Line them
// up automatically" turns them into a stack.
import { computed, ref } from 'vue'
import { stackLayout, type StackSettings } from '@/services/overlayEngine'
import { kometaToPx, pxToKometa, refSize, stackFromSpots, stacksInListOrder, type Shape } from '@/services/overlayStacks'

interface StackElement {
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
  queue_stack?: StackSettings
  queue_positions?: Array<Record<string, unknown>>
  weight?: number | string
  back_height?: number
  back_width?: number
}
type Dir = 'down' | 'up' | 'right' | 'left'
type H = 'left' | 'center' | 'right'
type V = 'top' | 'center' | 'bottom'

const props = defineProps<{ element: StackElement; elements: StackElement[]; shape?: Shape; visible?: Set<number> }>()

const ref_ = computed(() => refSize(props.shape))
const wide = computed(() => ref_.value.w > ref_.value.h)

const queueNames = computed(() => [...new Set(props.elements.map(e => e.queue).filter((q): q is string => !!q))])
/** This stack's layers, top of the list first (= the stack's order). */
const members = computed(() => {
  const idxs = props.element.queue ? stacksInListOrder(props.elements).get(props.element.queue) || [] : []
  return idxs.map(i => ({ i, e: props.elements[i]! }))
})
const stack = computed<StackSettings | null>(() => props.element.queue_stack || null)
const spots = computed(() => props.element.queue_positions || [])
const layerName = (e: StackElement, i: number) => e.name || (e.text ? `"${e.text}"` : `Layer ${props.elements.length - i}`)
const shownHere = (i: number) => !props.visible || props.visible.has(i)

// ---- the stack's settings (written to every layer in it) ----

const setStack = (patch: Partial<StackSettings>) => {
  const next = { ...(stack.value || {}), ...patch }
  for (const m of members.value) {
    m.e.queue_stack = { ...next }
    delete m.e.queue_positions
  }
}

const pinH = computed<H>(() => (String(stack.value?.horizontal_align || 'left').toLowerCase() as H))
const pinV = computed<V>(() => (String(stack.value?.vertical_align || 'top').toLowerCase() as V))
const dir = computed<Dir>(() => (stack.value?.direction || 'down') as Dir)
const distX = computed(() => kometaToPx(stack.value?.horizontal_offset, 'x', props.shape))
const distY = computed(() => kometaToPx(stack.value?.vertical_offset, 'y', props.shape))
const gapAxis = computed<'x' | 'y'>(() => (dir.value === 'down' || dir.value === 'up' ? 'y' : 'x'))
const gapPx = computed(() => kometaToPx(stack.value?.gap || 0, gapAxis.value, props.shape))

const pin = (v: V, h: H) => {
  const patch: Partial<StackSettings> = { vertical_align: v, horizontal_align: h }
  // A stack grows away from its corner: from the bottom it goes up, from the top down.
  if (v === 'bottom' && dir.value === 'down') patch.direction = 'up'
  if (v === 'top' && dir.value === 'up') patch.direction = 'down'
  if (h === 'right' && dir.value === 'right') patch.direction = 'left'
  if (h === 'left' && dir.value === 'left') patch.direction = 'right'
  // Off the center, start a little in from the edge.
  if (h === 'center') patch.horizontal_offset = 0
  else if (pinH.value === 'center') patch.horizontal_offset = pxToKometa(48, 'x', props.shape)
  if (v === 'center') patch.vertical_offset = 0
  else if (pinV.value === 'center') patch.vertical_offset = pxToKometa(48, 'y', props.shape)
  setStack(patch)
}
const setDir = (d: Dir) => {
  // Keep the gap the same size on screen when the stack turns.
  const axis = d === 'down' || d === 'up' ? 'y' : 'x'
  setStack({ direction: d, gap: pxToKometa(gapPx.value, axis, props.shape) })
}
const setNum = (what: 'x' | 'y' | 'gap', text: string) => {
  const n = Number(text)
  if (!Number.isFinite(n)) return
  if (what === 'x') setStack({ horizontal_offset: pxToKometa(n, 'x', props.shape) })
  else if (what === 'y') setStack({ vertical_offset: pxToKometa(n, 'y', props.shape) })
  else setStack({ gap: pxToKometa(Math.max(0, n), gapAxis.value, props.shape) })
}
const setMax = (text: string) => {
  const n = Number(text)
  if (n > 0) setStack({ max: n })
  else { const { max: _m, ...rest } = stack.value || {}; for (const m of members.value) m.e.queue_stack = { ...rest } }
}

const xLabel = computed(() => pinH.value === 'left' ? 'From the left edge' : pinH.value === 'right' ? 'From the right edge' : 'Shift right')
const yLabel = computed(() => pinV.value === 'top' ? 'From the top edge' : pinV.value === 'bottom' ? 'From the bottom edge' : 'Shift down')
const DIRS: Array<{ id: Dir; label: string; arrow: string }> = [
  { id: 'down', label: 'Down', arrow: '↓' }, { id: 'up', label: 'Up', arrow: '↑' },
  { id: 'right', label: 'Right', arrow: '→' }, { id: 'left', label: 'Left', arrow: '←' },
]
const ROWS: V[] = ['top', 'center', 'bottom']
const COLS: H[] = ['left', 'center', 'right']
const cellTitle = (v: V, h: H) => (v === 'center' && h === 'center' ? 'Middle' : `${v === 'center' ? 'Middle' : v[0]!.toUpperCase() + v.slice(1)} ${h === 'center' ? 'middle' : h}`)

// ---- the little picture of how it lines up ----

const DW = computed(() => (wide.value ? 176 : 92))
const DH = computed(() => (wide.value ? 99 : 138))
const diagram = computed(() => {
  const s = stack.value
  if (!s) return []
  const n = Math.max(1, Math.min(members.value.length, Number(s.max) || 4, 4))
  const vertical = dir.value === 'down' || dir.value === 'up'
  const bw = vertical ? DW.value * 0.36 : DW.value * 0.2
  const bh = vertical ? DH.value * (wide.value ? 0.15 : 0.08) : DH.value * (wide.value ? 0.15 : 0.08)
  const gap = vertical ? DH.value * 0.035 : DW.value * 0.025
  // Offsets drawn at a readable size: what they are, but at least a little in from the edge.
  const st = { ...s, horizontal_offset: (s.horizontal_align === 'center' ? 0 : 45), vertical_offset: (s.vertical_align === 'center' ? 0 : 45), gap: 0 }
  const boxes = stackLayout(st, Array.from({ length: n }, () => ({ w: bw, h: bh })), DW.value, DH.value)
  return boxes.map((p, k) => {
    if (!p) return null
    const off = k * gap
    const x = dir.value === 'right' ? p.x + off : dir.value === 'left' ? p.x - off : p.x
    const y = dir.value === 'down' ? p.y + off : dir.value === 'up' ? p.y - off : p.y
    return { x, y, w: bw, h: bh, n: k + 1, name: layerName(members.value[k]?.e || {}, members.value[k]?.i ?? 0) }
  }).filter((b): b is NonNullable<typeof b> => !!b)
})

// ---- joining, order, renaming, leaving ----

/** This layer's own position, as a corner + offsets (Kometa px). */
const ownCorner = (): StackSettings => {
  const e = props.element
  if (e.placement === 'kometa') {
    return { horizontal_align: String(e.horizontal_align || 'left').toLowerCase(), vertical_align: String(e.vertical_align || 'top').toLowerCase(),
      horizontal_offset: Number(e.horizontal_offset) || 0, vertical_offset: Number(e.vertical_offset) || 0 }
  }
  const x = e.position_x ?? 0.05
  const y = e.position_y ?? 0.05
  const h = x > 0.66 ? 'right' : x < 0.34 ? 'left' : 'center'
  const v = y > 0.66 ? 'bottom' : y < 0.34 ? 'top' : 'center'
  const dist = (p: number, edge: string, k: number) => Math.round((edge === 'right' || edge === 'bottom' ? 1 - p : edge === 'center' ? 0 : p) * k)
  return { horizontal_align: h, vertical_align: v, horizontal_offset: dist(x, h, 1000), vertical_offset: dist(y, v, 1500) }
}

const choice = computed(() => props.element.queue || '')
const join = (value: string) => {
  const e = props.element
  if (!value) { leave(); return }
  if (value === '__new__') {
    let n = 1
    while (queueNames.value.includes(`stack ${n}`)) n++
    const corner = ownCorner()
    e.queue = `stack ${n}`
    delete e.queue_positions
    e.queue_stack = { ...corner, direction: corner.vertical_align === 'bottom' ? 'up' : 'down', gap: pxToKometa(16, 'y', props.shape) }
    return
  }
  const other = props.elements.find(x => x !== e && x.queue === value)
  e.queue = value
  if (other?.queue_stack) { e.queue_stack = { ...other.queue_stack }; delete e.queue_positions }
  else if (other?.queue_positions) { e.queue_positions = other.queue_positions.map(p => ({ ...p })); delete e.queue_stack }
}
const leave = () => {
  const e = props.element
  delete e.queue
  delete e.queue_positions
  delete e.queue_stack
  delete e.weight
}
const newName = ref('')
const rename = () => {
  const name = newName.value.trim()
  const old = props.element.queue
  if (!name || !old || name === old) { newName.value = ''; return }
  for (const x of props.elements) if (x.queue === old) x.queue = name
  newName.value = ''
}
/** Move a layer one place in its stack: it swaps places with that neighbour in the layer list. */
const move = (k: number, by: -1 | 1) => {
  const a = members.value[k]
  const b = members.value[k + by]
  if (!a || !b) return
  const els = props.elements
  ;[els[a.i], els[b.i]] = [els[b.i]!, els[a.i]!]
}
const lineUp = () => setStack(stackFromSpots(spots.value, props.element))

// Kometa spots, for a queue still on fixed spots.
const PINS: Array<{ id: string; label: string; v: string; h: string }> = [
  { id: 'top-left', label: 'Top left', v: 'top', h: 'left' }, { id: 'top-center', label: 'Top middle', v: 'top', h: 'center' },
  { id: 'top-right', label: 'Top right', v: 'top', h: 'right' }, { id: 'center-left', label: 'Middle left', v: 'center', h: 'left' },
  { id: 'center-center', label: 'Middle', v: 'center', h: 'center' }, { id: 'center-right', label: 'Middle right', v: 'center', h: 'right' },
  { id: 'bottom-left', label: 'Bottom left', v: 'bottom', h: 'left' }, { id: 'bottom-center', label: 'Bottom middle', v: 'bottom', h: 'center' },
  { id: 'bottom-right', label: 'Bottom right', v: 'bottom', h: 'right' },
]
const setSpot = (i: number, patch: Record<string, unknown>) => {
  const next = spots.value.map((s, j) => (j === i ? { ...s, ...patch } : { ...s }))
  for (const m of members.value) m.e.queue_positions = next.map(s => ({ ...s }))
}
const spotPin = (s: Record<string, unknown>) => `${String(s.vertical_align || 'top')}-${String(s.horizontal_align || 'left')}`
const setSpotPin = (i: number, id: string) => {
  const p = PINS.find(x => x.id === id)
  if (p) setSpot(i, { vertical_align: p.v, horizontal_align: p.h })
}
</script>

<template>
  <div class="st look-sec">
    <div class="st-top">
      <div>
        <div class="look-sec-title">Stack</div>
        <p class="st-help">Layers in a stack line up one after another from a corner. A layer that isn't shown leaves no gap: the next one moves up.</p>
      </div>
      <label class="st-pick">
        <span class="sr-only">This layer's stack</span>
        <select :value="choice" aria-label="This layer's stack" @change="join(($event.target as HTMLSelectElement).value)">
          <option value="">Not in a stack</option>
          <option v-for="q in queueNames" :key="q" :value="q">In "{{ q }}"</option>
          <option value="__new__">Start a new stack…</option>
        </select>
      </label>
    </div>

    <template v-if="element.queue">
      <div v-if="!stack" class="st-kometa">
        <span>This stack uses {{ spots.length }} fixed spot{{ spots.length === 1 ? '' : 's' }}, the way Kometa files do.<template v-if="members.length > spots.length"> With {{ members.length }} layers, the last {{ members.length - spots.length }} won't show when all are shown.</template></span>
        <button type="button" class="st-btn primary" @click="lineUp">Line them up automatically</button>
      </div>

      <div v-if="stack" class="st-body">
        <figure class="st-fig" :aria-label="`How the stack lines up on the ${ref_.name}`">
          <svg :viewBox="`0 0 ${DW} ${DH}`" :width="DW" :height="DH" role="img">
            <rect x="0.5" y="0.5" :width="DW - 1" :height="DH - 1" rx="4" class="fig-frame" />
            <g v-for="b in diagram" :key="b.n">
              <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" rx="2" :class="['fig-box', { first: b.n === 1 }]" />
              <text :x="b.x + b.w / 2" :y="b.y + b.h / 2 + 0.5" class="fig-n">{{ b.n }}</text>
            </g>
          </svg>
          <figcaption>{{ ref_.name }}</figcaption>
        </figure>

        <div class="st-controls">
          <div class="st-row">
            <span class="lbl">Starts at</span>
            <div class="pin-grid" role="radiogroup" aria-label="Starts at">
              <template v-for="v in ROWS" :key="v">
                <button v-for="h in COLS" :key="v + h" type="button" class="pin-cell" :class="{ on: pinV === v && pinH === h }"
                  :title="cellTitle(v, h)" :aria-label="cellTitle(v, h)" :aria-checked="pinV === v && pinH === h" role="radio" @click="pin(v, h)">
                  <span class="dot"></span>
                </button>
              </template>
            </div>
          </div>
          <div class="st-row">
            <span class="lbl">Then goes</span>
            <div class="seg" role="radiogroup" aria-label="Then goes">
              <button v-for="d in DIRS" :key="d.id" type="button" role="radio" :aria-checked="dir === d.id" :class="{ on: dir === d.id }" @click="setDir(d.id)">
                <span aria-hidden="true">{{ d.arrow }}</span> {{ d.label }}
              </button>
            </div>
          </div>
          <div class="st-nums">
            <label><span class="lbl">{{ xLabel }}</span>
              <span class="num"><input type="number" step="4" :value="distX" @change="setNum('x', ($event.target as HTMLInputElement).value)" /><em>px</em></span></label>
            <label><span class="lbl">{{ yLabel }}</span>
              <span class="num"><input type="number" step="4" :value="distY" @change="setNum('y', ($event.target as HTMLInputElement).value)" /><em>px</em></span></label>
            <label><span class="lbl">Space between</span>
              <span class="num"><input type="number" min="0" step="2" :value="gapPx" @change="setNum('gap', ($event.target as HTMLInputElement).value)" /><em>px</em></span></label>
            <label><span class="lbl">Show at most</span>
              <select :value="stack.max || ''" @change="setMax(($event.target as HTMLSelectElement).value)">
                <option value="">All of them</option>
                <option v-for="n in Math.max(1, members.length - 1)" :key="n" :value="n">{{ n }}</option>
              </select></label>
          </div>
        </div>
      </div>

      <div class="st-sub">Order <em>· the same as the layer list, top first</em></div>
      <ol class="st-members">
        <li v-for="(m, k) in members" :key="m.i" :class="{ me: m.e === element }">
          <span class="st-n">{{ k + 1 }}</span>
          <span class="st-name">{{ layerName(m.e, m.i) }}</span>
          <span v-if="!shownHere(m.i)" class="st-skip" title="This layer's rules don't match the preview, so the stack skips it">skipped here</span>
          <span class="st-btns">
            <button type="button" :disabled="k === 0" :aria-label="`Move ${layerName(m.e, m.i)} earlier`" title="Earlier in the stack (up the layer list)" @click="move(k, -1)">↑</button>
            <button type="button" :disabled="k === members.length - 1" :aria-label="`Move ${layerName(m.e, m.i)} later`" title="Later in the stack (down the layer list)" @click="move(k, 1)">↓</button>
          </span>
        </li>
      </ol>

      <details v-if="!stack && spots.length" class="st-spots">
        <summary>Fixed spots</summary>
        <div v-for="(s, i) in spots" :key="i" class="st-spot">
          <span class="st-n">{{ i + 1 }}</span>
          <select :value="spotPin(s)" :aria-label="`Spot ${i + 1} corner`" @change="setSpotPin(i, ($event.target as HTMLSelectElement).value)">
            <option v-for="p in PINS" :key="p.id" :value="p.id">{{ p.label }}</option>
          </select>
          <label class="num"><em>across</em><input type="number" :value="kometaToPx(s.horizontal_offset, 'x', shape)"
            @change="setSpot(i, { horizontal_offset: pxToKometa(Number(($event.target as HTMLInputElement).value) || 0, 'x', shape) })" /><em>px</em></label>
          <label class="num"><em>down</em><input type="number" :value="kometaToPx(s.vertical_offset, 'y', shape)"
            @change="setSpot(i, { vertical_offset: pxToKometa(Number(($event.target as HTMLInputElement).value) || 0, 'y', shape) })" /><em>px</em></label>
        </div>
      </details>

      <p class="st-note">Distances are in pixels of a {{ ref_.w }}×{{ ref_.h }} {{ ref_.name }}. Changes here apply to every layer in "{{ element.queue }}".</p>
      <div class="st-actions">
        <span class="st-rename">
          <input v-model="newName" type="text" placeholder="New name for the stack" aria-label="New name for the stack" @keyup.enter="rename" />
          <button type="button" class="st-btn" :disabled="!newName.trim()" @click="rename">Rename</button>
        </span>
        <button type="button" class="st-btn quiet" @click="leave">Take this layer out</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.st { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 0.6rem; padding: 0.7rem 0.8rem 0.8rem; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 8px; background: rgba(255, 255, 255, 0.015); }
.st-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; }
.look-sec-title { font-size: var(--fs-caption); font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent, #3dd6b7); }
.st-help { margin: 0.15rem 0 0; max-width: 34rem; font-size: var(--fs-caption); color: var(--text-secondary, #888); line-height: 1.4; }
.st-pick select { min-width: 13rem; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
select, input { padding: 0.32rem 0.45rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-primary, #fff); font-size: var(--fs-small); color-scheme: dark; }
select:focus, input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.st-kometa { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap; padding: 0.5rem 0.6rem; border-radius: 6px; background: rgba(245, 184, 74, 0.08); border: 1px solid rgba(245, 184, 74, 0.25); font-size: var(--fs-caption); color: var(--text-primary, #ddd); }
.st-body { display: flex; gap: 1.1rem; align-items: flex-start; flex-wrap: wrap; }
.st-fig { margin: 0; display: flex; flex-direction: column; align-items: center; gap: 0.25rem; }
.st-fig figcaption { font-size: var(--fs-meta, 0.7rem); color: var(--text-secondary, #888); }
.fig-frame { fill: rgba(255, 255, 255, 0.03); stroke: var(--border, #3a4050); }
.fig-box { fill: rgba(61, 214, 183, 0.18); stroke: rgba(61, 214, 183, 0.55); }
.fig-box.first { fill: rgba(61, 214, 183, 0.4); stroke: var(--accent, #3dd6b7); }
.fig-n { font-size: 7px; font-weight: 700; fill: var(--text-primary, #fff); text-anchor: middle; dominant-baseline: middle; }
.st-controls { flex: 1; min-width: 260px; display: flex; flex-direction: column; gap: 0.6rem; }
.st-row { display: flex; align-items: center; gap: 0.8rem; flex-wrap: wrap; }
.st-row > .lbl { width: 5.5rem; }
.lbl { font-size: var(--fs-caption); color: var(--text-secondary, #888); font-weight: 600; }
.pin-grid { display: grid; grid-template-columns: repeat(3, 24px); grid-template-rows: repeat(3, 24px); gap: 3px; padding: 4px; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; background: rgba(255, 255, 255, 0.02); width: max-content; }
.pin-cell { display: flex; align-items: center; justify-content: center; padding: 0; border: 1px solid transparent; border-radius: 4px; background: rgba(255, 255, 255, 0.03); cursor: pointer; }
.pin-cell .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--text-secondary, #666); }
.pin-cell:hover { border-color: var(--border, #3a4050); }
.pin-cell.on { background: rgba(61, 214, 183, 0.18); border-color: rgba(61, 214, 183, 0.6); }
.pin-cell.on .dot { background: var(--accent, #3dd6b7); width: 9px; height: 9px; }
.seg { display: inline-flex; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; overflow: hidden; }
.seg button { min-height: 30px; padding: 0 0.7rem; background: transparent; border: 0; border-right: 1px solid var(--border, #2a2f3e); color: var(--text-secondary, #aab); font-size: var(--fs-small); cursor: pointer; }
.seg button:last-child { border-right: 0; }
.seg button.on { background: rgba(61, 214, 183, 0.16); color: var(--text-primary, #fff); }
.st-nums { display: grid; grid-template-columns: repeat(auto-fill, minmax(8.5rem, 1fr)); gap: 0.5rem 0.8rem; }
.st-nums label { display: flex; flex-direction: column; gap: 0.2rem; }
.num { display: inline-flex; align-items: center; gap: 0.3rem; }
.num input { width: 100%; max-width: 6.5rem; }
.num em { font-style: normal; font-size: var(--fs-meta, 0.7rem); color: var(--text-secondary, #888); }
.st-sub { font-size: var(--fs-caption); color: var(--text-secondary, #888); font-weight: 600; }
.st-sub em { font-style: normal; font-weight: 400; }
.st-members { margin: -0.2rem 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 0.15rem; }
.st-members li { display: flex; align-items: center; gap: 0.5rem; padding: 0.22rem 0.4rem; border-radius: 5px; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.st-members li.me { background: rgba(61, 214, 183, 0.1); color: var(--text-primary, #fff); }
.st-n { flex-shrink: 0; width: 1.4rem; height: 1.4rem; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; background: rgba(255, 255, 255, 0.07); font-size: var(--fs-caption); color: var(--text-secondary, #9aa4b2); }
.st-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-skip { font-size: var(--fs-meta, 0.7rem); color: var(--text-secondary, #888); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; padding: 0 0.35rem; }
.st-btns { display: inline-flex; gap: 0.25rem; }
.st-btns button { min-width: 28px; min-height: 26px; padding: 0; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-secondary, #aaa); cursor: pointer; }
.st-btns button:disabled { opacity: 0.3; cursor: default; }
.st-spots summary { cursor: pointer; font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.st-spot { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; margin-top: 0.35rem; }
.st-spot .num input { width: 5rem; }
.st-note { margin: 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.st-actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; justify-content: space-between; }
.st-rename { display: inline-flex; gap: 0.35rem; }
.st-rename input { width: 12rem; }
.st-btn { padding: 0.32rem 0.75rem; min-height: 30px; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); cursor: pointer; }
.st-btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.st-btn:disabled { opacity: 0.45; cursor: default; }
.st-btn.primary { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.st-btn.quiet { color: var(--text-secondary, #9aa4b2); }
:root[data-theme='light'] .look-sec-title { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] select, :root[data-theme='light'] input { color-scheme: light; }
</style>
