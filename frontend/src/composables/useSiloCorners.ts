import { ref, watch } from 'vue'
import { useServerKinds } from './useServerKinds'

// Silo rounds every poster's corners by a fixed 16 px, so a small card loses
// more of the picture. Preview only: what is sent stays square. The cuts are
// in main.css (.silo-cut), read from data-silo-corners on <html>.
export type SiloCorners = '' | 'computer' | 'phone'
const KEY = 'simposter-silo-corners'

function saved(): SiloCorners {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'computer' || v === 'phone' ? v : ''
  } catch { return '' }
}
const corners = ref<SiloCorners>(saved())

export function useSiloCorners() {
  const { hasSilo } = useServerKinds()
  watch([corners, hasSilo], () => {
    document.documentElement.dataset.siloCorners = hasSilo.value ? corners.value : ''
    try { localStorage.setItem(KEY, corners.value) } catch { /* private window */ }
  }, { immediate: true })
  return { corners, hasSilo }
}
