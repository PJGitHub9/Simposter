import { onBeforeUnmount, onMounted, type Ref } from 'vue'

/** The designer fills what is left of the window under the top bar, so the page itself never scrolls.
 * Sets --designer-h on the element's parent. */
export function useFillHeight(inside: Ref<HTMLElement | null>) {
  let ro: ResizeObserver | undefined
  const set = () => {
    const shell = inside.value?.parentElement
    if (!shell) return
    const top = shell.getBoundingClientRect().top + window.scrollY
    const pane = shell.closest('.main-pane')
    const below = pane ? parseFloat(getComputedStyle(pane).paddingBottom) || 0 : 0
    // The space the page keeps under the pane.
    const outer = pane?.parentElement ? parseFloat(getComputedStyle(pane.parentElement).paddingBottom) || 0 : 0
    shell.style.setProperty('--designer-h', `${Math.max(480, Math.floor(window.innerHeight - top - below - outer - 4))}px`)
  }
  onMounted(() => {
    set()
    window.addEventListener('resize', set)
    ro = new ResizeObserver(set)
    const bar = document.querySelector('.topnav, .top-nav, header')
    if (bar) ro.observe(bar)
  })
  onBeforeUnmount(() => { window.removeEventListener('resize', set); ro?.disconnect() })
}
