// What Simposter is doing in the background, for the activity tray (v1.9.32).
//
// Server jobs come from GET /api/activity (backend/api/activity.py): MediUX
// imports, title cards, Poster Import (Kometa YML), Overlay Refresh, Media
// Mirror, boxset scans, Batch Edit... Requests that do their work before they
// answer (importing one MediUX set, a Kometa overlay import) are tracked here
// while they wait. Both are found by watching fetch(), so no page has to
// report anything and the tray stays right whichever page is open.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

export type ActivityState = 'running' | 'done' | 'error'

export interface ActivityJob {
  id: string
  kind: string
  label: string
  state: ActivityState
  done: number
  total: number
  current: string
  summary: string
  error: string
  client?: boolean
}

/** The activity panel (bottom right), also opened from the top bar. */
export const activityOpen = ref(false)

const serverJobs = ref<ActivityJob[]>([])
const clientJobs = ref<ActivityJob[]>([])
let fastUntil = 0
let timer: ReturnType<typeof setTimeout> | null = null
let started = false
let clientSeq = 0
const dismissed = new Set<string>()  // finished server jobs the user closed

const FAST_MS = 1500
const IDLE_MS = 10000
const HIDDEN_MS = 30000
const CLIENT_DONE_KEEP_MS = 8000

// POSTs that start a background job: poll quickly for a while so it shows at once.
const STARTS: RegExp[] = [
  /\/api\/scan-library$/,
  /\/api\/system\/tasks\/library-sync\/run$/,
  /\/api\/library-list\/fix-overlays$/,
  /\/api\/media-server\/[^/]+\/scan$/,
  /\/api\/media-server\/(initial-scans|scan-linked)$/,
  /\/api\/scheduler\/library-scan$/,
  /\/api\/mediux-follow\/batch$/,
  /\/api\/mediux-follow\/check/,
  /\/api\/mediux-boxsets\/\d+\/apply$/,
  /\/api\/mediux-boxsets\/scan/,
  /\/api\/title-cards\/import$/,
  /\/api\/poster-import\/apply$/,
  /\/api\/poster-import\/files(\/\d+\/sync)?$/,
  /\/api\/overlay-refresh\/(run|run-overlay|run-preset|data-refresh\/now)$/,
  /\/api\/media-mirror\/run$/,
  /\/api\/mediux-first\/apply$/,
  /\/api\/batch(-movies|-tv-shows)?$/,
]

// POSTs that do the work before answering: shown while they wait.
const WAITS: { re: RegExp; label: string }[] = [
  { re: /\/api\/mediux-follow\/import$/, label: 'Importing a MediUX set' },
  { re: /\/api\/mediux-boxsets\/\d+\/collection-posters$/, label: 'Sending collection posters' },
  { re: /\/api\/overlay-configs\/kometa-import$/, label: 'Importing Kometa overlays' },
]

const jobs = computed<ActivityJob[]>(() => [...clientJobs.value, ...serverJobs.value])
const running = computed(() => jobs.value.filter(j => j.state === 'running').length)

function schedule(ms: number) {
  if (timer) clearTimeout(timer)
  timer = setTimeout(poll, ms)
}

async function poll() {
  try {
    const res = await fetch(`${getApiBase()}/api/activity`)
    if (res.ok) {
      const list = ((await res.json()).jobs || []) as ActivityJob[]
      for (const j of list) if (j.state === 'running') dismissed.delete(j.id)
      serverJobs.value = list.filter(j => j.state === 'running' || !dismissed.has(j.id))
    }
  } catch { /* server busy or restarting: keep the last list */ }
  const busy = serverJobs.value.some(j => j.state === 'running') || Date.now() < fastUntil
  schedule(document.hidden ? HIDDEN_MS : busy || serverJobs.value.length ? FAST_MS : IDLE_MS)
}

/** Poll quickly for the next 20 seconds (a job was just started). */
function kick() {
  fastUntil = Date.now() + 20000
  schedule(400)
}

function urlOf(input: RequestInfo | URL): string {
  if (typeof input === 'string') return input
  if (input instanceof URL) return input.href
  return input.url
}

function finishClient(id: string, ok: boolean, error = '') {
  const j = clientJobs.value.find(x => x.id === id)
  if (!j) return
  j.state = ok ? 'done' : 'error'
  j.error = error
  clientJobs.value = [...clientJobs.value]
  setTimeout(() => { clientJobs.value = clientJobs.value.filter(x => x.id !== id) }, ok ? CLIENT_DONE_KEEP_MS : CLIENT_DONE_KEEP_MS * 2)
}

function watchFetch() {
  const original = window.fetch.bind(window)
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const method = (init?.method || (input instanceof Request ? input.method : 'GET')).toUpperCase()
    if (method !== 'POST') return original(input, init)
    const url = urlOf(input).split('?')[0] ?? ''
    const wait = WAITS.find(w => w.re.test(url))
    let id = ''
    if (wait) {
      id = `client-${++clientSeq}`
      clientJobs.value = [...clientJobs.value, {
        id, kind: 'client', label: wait.label, state: 'running', done: 0, total: 0, current: '', summary: '', error: '', client: true,
      }]
    }
    try {
      const res = await original(input, init)
      if (id) {
        let detail = ''
        if (!res.ok) {
          try { detail = (await res.clone().json()).detail || '' } catch { /* not JSON */ }
        }
        finishClient(id, res.ok, res.ok ? '' : (typeof detail === 'string' && detail) || `HTTP ${res.status}`)
      }
      if (res.ok && STARTS.some(re => re.test(url))) kick()
      return res
    } catch (e) {
      if (id) finishClient(id, false, 'No answer from Simposter')
      throw e
    }
  }
}

/** Track any promise as a job (for work started without a request this store knows). */
async function track<T>(label: string, p: Promise<T>): Promise<T> {
  const id = `client-${++clientSeq}`
  clientJobs.value = [...clientJobs.value, {
    id, kind: 'client', label, state: 'running', done: 0, total: 0, current: '', summary: '', error: '', client: true,
  }]
  try {
    const r = await p
    finishClient(id, true)
    return r
  } catch (e) {
    finishClient(id, false, e instanceof Error ? e.message : String(e))
    throw e
  }
}

function dismiss(id: string) {
  clientJobs.value = clientJobs.value.filter(j => j.id !== id)
  dismissed.add(id)
  serverJobs.value = serverJobs.value.filter(j => j.id !== id || j.state === 'running')
}

export function useActivity() {
  if (!started) {
    started = true
    watchFetch()
    document.addEventListener('visibilitychange', () => { if (!document.hidden) schedule(200) })
    void poll()
  }
  return { jobs, running, kick, track, dismiss }
}
