import { onBeforeUnmount, watch } from 'vue'
import { useActivity } from '@/stores/activity'

const EVERY_MS = 20000

/** An empty library page fills in by itself (v2.2.0-beta.12): while a library
 *  scan runs it looks again every 20 seconds, and once more when it ends. A
 *  page that already lists titles is left alone. */
export function useReloadAfterScan(isEmpty: () => boolean, reload: () => unknown) {
  const { jobs } = useActivity()
  let timer: ReturnType<typeof setInterval> | null = null
  const check = () => { if (isEmpty()) void reload() }
  const stop = () => { if (timer) clearInterval(timer); timer = null }
  watch(() => jobs.value.some(j => j.kind === 'scan' && j.state === 'running'), (on, was) => {
    stop()
    if (on) timer = setInterval(check, EVERY_MS)
    else if (was) check()
  }, { immediate: true })
  onBeforeUnmount(stop)
}
