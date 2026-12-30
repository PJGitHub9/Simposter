// Poster size and shortcuts of the Movies and TV pages. No shortcut sends anything.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

export type TileSize = 's' | 'm' | 'l'
export const TILE_PX: Record<TileSize, string> = { s: '120px', m: '160px', l: '220px' }
const KEY = 'simposter-tile-size'
const read = (): TileSize => {
  try { const v = localStorage.getItem(KEY); return v === 's' || v === 'l' ? v : 'm' } catch { return 'm' }
}
export const tileSize = ref<TileSize>(read())
watch(tileSize, v => { try { localStorage.setItem(KEY, v) } catch { /* private window */ } })

/** A key pressed while typing, with a modifier, or over a dialog is not a shortcut. */
export const isShortcut = (e: KeyboardEvent) => !e.defaultPrevented && !e.ctrlKey && !e.metaKey && !e.altKey
  && !(e.target as HTMLElement | null)?.closest?.('input, select, textarea, [contenteditable]')
  && !document.querySelector('[aria-modal="true"], .tad-overlay')

export function useSelectKey(toggle: () => void, active: () => boolean) {
  const onKey = (e: KeyboardEvent) => { if (e.key === 's' && isShortcut(e) && active()) { e.preventDefault(); toggle() } }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
}
