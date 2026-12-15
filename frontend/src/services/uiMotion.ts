import { watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'

// UI animations (v1.9.111, saved with the other settings since v1.9.112):
// off by default, Settings > Advanced. main.css styles everything under
// :root[data-motion='on'], and reduced-motion systems still get none.
function apply(on: boolean) {
  if (on) document.documentElement.dataset.motion = 'on'
  else delete document.documentElement.dataset.motion
}

export function initUiMotion() {
  // v1.9.111 kept it in this browser; that copy is no longer used.
  try { localStorage.removeItem('simposter-ui-animations') } catch { /* ignore */ }
  const settings = useSettingsStore()
  watch(() => settings.uiAnimations.value, apply, { immediate: true })
}
