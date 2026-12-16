import type { Directive } from 'vue'

// Change highlights (v1.9.122). Only with Settings > Advanced > UI animations
// on, and never for reduced-motion systems: otherwise nothing is added.
// main.css styles the classes under :root[data-motion='on'].

export function motionOn(): boolean {
  if (typeof document === 'undefined') return false
  if (document.documentElement.dataset.motion !== 'on') return false
  try {
    return !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  } catch {
    return true
  }
}

// Plays the one-shot animation class on `el`, restarting it if it is already
// running, and takes the class off again when it ends.
export function flash(el: HTMLElement, cls = 'sp-flash'): void {
  if (!motionOn()) return
  el.classList.remove(cls)
  void el.offsetWidth // restart the animation
  el.classList.add(cls)
  const done = () => {
    el.classList.remove(cls)
    el.removeEventListener('animationend', onEnd)
  }
  const onEnd = (e: AnimationEvent) => { if (e.target === el) done() }
  el.addEventListener('animationend', onEnd)
  window.setTimeout(done, 1500)
}

// v-flash="value": highlights the element when `value` changes. Getting a
// first value (empty -> something) is a load, not a change, so it plays
// nothing. v-flash:pop="value" plays the pop instead of the glow.
export const vFlash: Directive<HTMLElement, unknown> = {
  updated(el, binding) {
    const { value, oldValue } = binding
    if (value === oldValue) return
    if (oldValue == null || oldValue === '') return
    flash(el, binding.arg ? `sp-flash-${binding.arg}` : 'sp-flash')
  },
}

declare module 'vue' {
  interface GlobalDirectives {
    vFlash: typeof vFlash
  }
}
