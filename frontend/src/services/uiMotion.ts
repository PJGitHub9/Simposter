import { watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { flash, motionOn } from '@/directives/flash'

// UI animations (v1.9.111, saved with the other settings since v1.9.112):
// off by default, Settings → Performance (Advanced before v1.9.136). main.css styles everything under
// :root[data-motion='on'], and reduced-motion systems still get none.
function apply(on: boolean) {
  if (on) document.documentElement.dataset.motion = 'on'
  else delete document.documentElement.dataset.motion
}

// Editor previews (v1.9.122): a new render fades in over the old one, so you
// can see the preview really changed. `load` doesn't bubble, so listen in the
// capture phase. flash() does nothing with animations off.
const PREVIEW_IMG = 'img.preview-img, .tad-preview > img'
// Artwork fades in when it arrives, instead of jumping into its place (v2.3).
const ART_IMG = '.thumb img, .poster img, .art img, .fan img, .dp img, .shot img'
function onImageLoad(e: Event) {
  const el = e.target
  if (!(el instanceof HTMLImageElement)) return
  if (el.matches(PREVIEW_IMG)) flash(el, 'sp-swap')
  else if (el.matches(ART_IMG) && motionOn()) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 220, easing: 'ease-out' })
}

export function initUiMotion() {
  // v1.9.111 kept it in this browser; that copy is no longer used.
  try { localStorage.removeItem('simposter-ui-animations') } catch { /* ignore */ }
  const settings = useSettingsStore()
  watch(() => settings.uiAnimations.value, apply, { immediate: true })
  document.addEventListener('load', onImageLoad, true)
}
