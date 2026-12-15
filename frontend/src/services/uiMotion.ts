import { ref, watch } from 'vue'

// UI animations (v1.9.111): off by default, turned on in Settings > Advanced.
// Saved in this browser only; main.css styles everything under
// :root[data-motion='on'], and reduced-motion systems still get none.
const KEY = 'simposter-ui-animations'

function read(): boolean {
  try { return localStorage.getItem(KEY) === '1' } catch { return false }
}

export const uiAnimations = ref(read())

function apply(on: boolean) {
  if (on) document.documentElement.dataset.motion = 'on'
  else delete document.documentElement.dataset.motion
}

export function initUiMotion() {
  apply(uiAnimations.value)
  watch(uiAnimations, (on) => {
    try { localStorage.setItem(KEY, on ? '1' : '0') } catch { /* ignore */ }
    apply(on)
  })
}
