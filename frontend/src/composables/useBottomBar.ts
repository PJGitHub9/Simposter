import { onBeforeUnmount, onMounted, watch, type Ref } from 'vue'

// v2.2.0-beta.12: the activity pill sits bottom right and covered the buttons of
// bars that end there too. A bar registers here; the pill moves up above the
// tallest one while it's on screen (--bottom-bar-h, read by ActivityTray).
const heights = new Map<symbol, number>()
function publish() {
  const h = Math.max(0, ...heights.values())
  document.documentElement.style.setProperty('--bottom-bar-h', `${h}px`)
}

export function useBottomBar(el: Ref<HTMLElement | null>) {
  const id = Symbol('bottom-bar')
  let watcher: ResizeObserver | null = null
  const measure = () => {
    const box = el.value?.getBoundingClientRect()
    const near = !!box && box.height > 0 && box.top < window.innerHeight && window.innerHeight - box.bottom < 80
    const h = near ? Math.min(window.innerHeight - box!.top, window.innerHeight * 0.5) : 0
    if (heights.get(id) === h) return
    heights.set(id, h)
    publish()
  }
  watch(el, (now) => {
    watcher?.disconnect()
    if (now && typeof ResizeObserver !== 'undefined') {
      watcher = new ResizeObserver(measure)
      watcher.observe(now)
    }
    measure()
  }, { flush: 'post' })
  onMounted(() => {
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, { passive: true, capture: true })
  })
  onBeforeUnmount(() => {
    watcher?.disconnect()
    window.removeEventListener('resize', measure)
    window.removeEventListener('scroll', measure, { capture: true })
    heights.delete(id)
    publish()
  })
}
