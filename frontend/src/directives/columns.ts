import type { Directive } from 'vue'

// v-columns: cards in two columns when there is room for them (a wide screen),
// one under the other when not. Cards keep their column while you open and close
// things in them. Anything that isn't a card (a heading, a note) spans both.
const MIN_WIDTH = 1240
const GAP = 16
type State = { ro: ResizeObserver; mo: MutationObserver; col: WeakMap<Element, number>; frame: number; settle: () => void; settled: boolean }
const states = new WeakMap<HTMLElement, State>()

// Settings tabs wrap their cards in a .tab-content: the cards themselves are laid out.
const cards = (root: HTMLElement) => ([...root.children] as HTMLElement[])
  .flatMap(k => k.classList.contains('tab-content') ? [...k.children] as HTMLElement[] : [k])

const isCard = (el: Element) => (el.classList.contains('sc') && !el.classList.contains('sc-wide')) || el.matches('details.fold')

function layout(root: HTMLElement) {
  const s = states.get(root)
  if (!s || !root.offsetWidth) return
  const kids = cards(root)
  const wide = root.offsetWidth >= MIN_WIDTH && kids.filter(k => isCard(k) && k.offsetParent).length > 1
  root.classList.toggle('two-columns', wide)
  if (!wide) {
    for (const k of kids) { k.style.gridColumn = ''; k.style.gridRow = '' }
    return
  }
  const shown = kids.filter(k => k.offsetHeight)
  // A card with no neighbour before the next full-width block takes the whole width.
  const alone = (i: number) => (i === 0 || !isCard(shown[i - 1]!)) && (i === shown.length - 1 || !isCard(shown[i + 1]!))
  const heights = [0, 0]
  for (const [i, k] of shown.entries()) {
    const h = k.offsetHeight
    if (!isCard(k) || alone(i)) {
      const top = Math.max(...heights)
      k.style.gridColumn = '1 / -1'
      k.style.gridRow = `${top + 1} / span ${h + GAP}`
      heights[0] = heights[1] = top + h + GAP
      continue
    }
    let c = s.settled ? s.col.get(k) : undefined
    if (c === undefined) { c = heights[0]! <= heights[1]! ? 0 : 1; s.col.set(k, c) }
    k.style.gridColumn = String(c + 1)
    k.style.gridRow = `${heights[c]! + 1} / span ${h + GAP}`
    heights[c]! += h + GAP
  }
}

export const vColumns: Directive<HTMLElement> = {
  mounted(root) {
    const run = () => {
      const s = states.get(root)
      if (!s) return
      cancelAnimationFrame(s.frame)
      s.frame = requestAnimationFrame(() => layout(root))
    }
    const ro = new ResizeObserver(run)
    const watchKids = () => { ro.disconnect(); ro.observe(root); for (const k of cards(root)) ro.observe(k); run() }
    const mo = new MutationObserver(() => { mo.disconnect(); watchTree(); watchKids() })
    const watchTree = () => { for (const el of [root, ...root.querySelectorAll(':scope > .tab-content')]) mo.observe(el, { childList: true }) }
    // Until the first click or key press, cards may still move to even the columns out as they load.
    const settle = () => { const s = states.get(root); if (s) s.settled = true }
    root.addEventListener('pointerdown', settle, { capture: true })
    root.addEventListener('keydown', settle, { capture: true })
    states.set(root, { ro, mo, col: new WeakMap(), frame: 0, settle, settled: false })
    root.classList.add('v-columns')
    watchTree()
    watchKids()
  },
  unmounted(root) {
    const s = states.get(root)
    if (!s) return
    cancelAnimationFrame(s.frame)
    s.ro.disconnect(); s.mo.disconnect()
    states.delete(root)
  },
}
