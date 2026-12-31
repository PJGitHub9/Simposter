// v2.1.2: stacks (Kometa queues made easy to use).
//
// A stack's order is the layer list's order: the higher a layer is in the
// list, the earlier it comes in its stack. The render goes by each layer's
// Kometa "weight" (highest first), so the editor keeps the weights in step
// with the list. Distances are shown in pixels of the overlay's own image:
// a 2000x3000 poster, or a 1920x1080 title card or thumb art.
import type { StackSettings } from './overlayEngine'

export type Shape = 'poster' | 'card' | 'thumb' | undefined

interface Stackable {
  queue?: string
  queue_stack?: StackSettings
  queue_positions?: Array<Record<string, unknown>>
  weight?: number | string
  back_height?: number
  back_width?: number
}

/** The finished image a distance is measured on, for an overlay's shape. */
export const refSize = (shape: Shape) =>
  shape === 'card' ? { w: 1920, h: 1080, name: 'title card' }
    : shape === 'thumb' ? { w: 1920, h: 1080, name: 'thumb art' }
      : { w: 2000, h: 3000, name: 'poster' }

const KOMETA_W = 1000
const KOMETA_H = 1500

/** Kometa px (1000x1500 space, or "N%") to pixels of the finished image. */
export const kometaToPx = (value: unknown, axis: 'x' | 'y', shape: Shape): number => {
  const ref = refSize(shape)
  const span = axis === 'x' ? ref.w : ref.h
  if (value === undefined || value === null || value === '') return 0
  const t = String(value).trim()
  if (t.endsWith('%')) return Math.round((Number(t.slice(0, -1)) || 0) / 100 * span)
  return Math.round((Number(t) || 0) * span / (axis === 'x' ? KOMETA_W : KOMETA_H))
}

/** Pixels of the finished image to Kometa px (kept to a tenth, so it reads back the same). */
export const pxToKometa = (px: number, axis: 'x' | 'y', shape: Shape): number => {
  const ref = refSize(shape)
  const span = axis === 'x' ? ref.w : ref.h
  return Math.round(px * (axis === 'x' ? KOMETA_W : KOMETA_H) / span * 10) / 10
}

const num = (v: unknown): number => {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

/** Indices of each queue's layers, in list order (top of the list first = last index first). */
export const stacksInListOrder = (elements: Stackable[]): Map<string, number[]> => {
  const out = new Map<string, number[]>()
  for (let i = elements.length - 1; i >= 0; i--) {
    const q = elements[i]?.queue
    if (!q) continue
    out.set(q, [...(out.get(q) || []), i])
  }
  return out
}

/** Give each queue's layers weights from the list order (top of the list = highest).
 * Returns true when a weight changed. */
export const syncQueueWeights = (elements: Stackable[]): boolean => {
  let changed = false
  for (const members of stacksInListOrder(elements).values()) {
    members.forEach((i, k) => {
      const w = (members.length - k) * 10
      const el = elements[i]!
      if (num(el.weight) !== w || el.weight === undefined) { el.weight = w; changed = true }
    })
  }
  return changed
}

/** When an overlay opens: put each queue's layers in the list in the order the
 * render uses (highest weight first, then the earlier layer), so the list shows
 * the real order. Only the queue's own layers swap places; nothing else moves. */
export const alignListToWeights = <T extends Stackable>(elements: T[]): void => {
  const byQueue = new Map<string, number[]>()
  elements.forEach((el, i) => { if (el.queue) byQueue.set(el.queue, [...(byQueue.get(el.queue) || []), i]) })
  for (const idxs of byQueue.values()) {
    const renderOrder = [...idxs].sort((a, b) => num(elements[b]!.weight) - num(elements[a]!.weight) || a - b)
    const slots = [...idxs].sort((a, b) => b - a) // top of the list first
    const picked = renderOrder.map(i => elements[i]!)
    slots.forEach((slot, k) => { elements[slot] = picked[k]! })
  }
}

/** A Kometa queue's fixed spots as a stack: the first spot is the corner, the
 * step to the second gives the direction, and the gap is the step less the
 * layer's box size along it. */
export const stackFromSpots = (spots: Array<Record<string, unknown>>, el: Stackable): StackSettings => {
  const first = spots[0] || {}
  const second = spots[1]
  const stack: StackSettings = {
    horizontal_align: String(first.horizontal_align || 'left').toLowerCase(),
    vertical_align: String(first.vertical_align || 'top').toLowerCase(),
    horizontal_offset: num(first.horizontal_offset),
    vertical_offset: num(first.vertical_offset),
    direction: String(first.vertical_align || 'top').toLowerCase() === 'bottom' ? 'up' : 'down',
    gap: 10,
  }
  if (second && String(second.horizontal_align || 'left').toLowerCase() === stack.horizontal_align
      && String(second.vertical_align || 'top').toLowerCase() === stack.vertical_align) {
    const dx = num(second.horizontal_offset) - num(first.horizontal_offset)
    const dy = num(second.vertical_offset) - num(first.vertical_offset)
    // Offsets count in from the corner's edges, so a bigger offset means further from that edge.
    if (Math.abs(dy) >= Math.abs(dx)) {
      const away = dy > 0
      stack.direction = stack.vertical_align === 'bottom' ? (away ? 'up' : 'down') : (away ? 'down' : 'up')
      stack.gap = Math.max(0, Math.abs(dy) - num(el.back_height))
    } else {
      const away = dx > 0
      stack.direction = stack.horizontal_align === 'right' ? (away ? 'left' : 'right') : (away ? 'right' : 'left')
      stack.gap = Math.max(0, Math.abs(dx) - num(el.back_width))
    }
  }
  return stack
}
