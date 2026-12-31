import { computed, ref } from 'vue'
import { useSettingsStore } from '@/stores/settings'

// Things that move on their own (Home's slides). Only with UI animations on,
// never on a reduced-motion system, and always with a way to stop them.
const KEY = 'simposter-home-paused'
const reduced = ref(false)
try {
  const q = window.matchMedia('(prefers-reduced-motion: reduce)')
  reduced.value = q.matches
  q.addEventListener?.('change', e => { reduced.value = e.matches })
} catch { /* no matchMedia: treat as not reduced */ }

const paused = ref((() => { try { return localStorage.getItem(KEY) === '1' } catch { return false } })())

export function useMotion() {
  const settings = useSettingsStore()
  const motion = computed(() => settings.uiAnimations.value && !reduced.value)
  return {
    motion,
    paused,
    moving: computed(() => motion.value && !paused.value),
    togglePaused() {
      paused.value = !paused.value
      try { localStorage.setItem(KEY, paused.value ? '1' : '0') } catch { /* private window */ }
    },
  }
}
