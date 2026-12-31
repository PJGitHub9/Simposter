<script setup lang="ts">
// Batch Edit run summary (Quirk #253): the latest runs for the library being
// viewed, read from the server (GET /api/batch-runs), so it survives reloads,
// other devices and restarts. Shared by BatchEditView and TvBatchEditView.
import { titleYear } from '@/utils/titleYear'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'

type Outcome = 'sent' | 'not_sent' | 'not_on_server' | 'failed'
type AssetResult = { outcome: Outcome; reason?: string | null } | null
type ServerEntry = { server_id: string; poster: AssetResult; logo: AssetResult }
type SeasonEntry = {
  season_index: number | null
  title: string
  is_series?: boolean
  status: string
  error?: string | null
  poster_fallback?: boolean
  logo_fallback?: boolean
  servers: ServerEntry[]
}
type RunItem = {
  rating_key: string
  title: string
  year?: string | number | null
  status: string
  error?: string | null
  poster_fallback?: boolean
  logo_fallback?: boolean
  poster_mode?: string
  servers: ServerEntry[]
  seasons?: SeasonEntry[]
}
type RunSummary = {
  id: number
  state: 'running' | 'done' | 'cancelled' | 'interrupted'
  started_at: string | null
  finished_at: string | null
  preset_id: string | null
  template_id: string | null
  total: number
  ok: number
  failed: number
  cancelled: number
  skipped: number
  not_sent: number
  poster_fallback: number
  logo_fallback: number
  targets: { servers?: string[]; save_locally?: boolean }
}
type Run = RunSummary & { items: RunItem[] }

const props = defineProps<{
  mediaType: 'movie' | 'tv'
  libraryId: string
  serverId?: string
}>()

const apiBase = getApiBase()
const settings = useSettingsStore()

const runs = ref<RunSummary[]>([])
const run = ref<Run | null>(null)
const selectedRunId = ref<number | null>(null)
const batchRunning = ref(false)
const showAll = ref(false)
const showFallbacks = ref(false)
const showSkipped = ref(false)
const showCancelled = ref(false)
const dismissedId = ref<number | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

const DISMISS_KEY = computed(() => `simposter-batch-run-dismissed-${props.mediaType}-${props.serverId || 'plex-1'}-${props.libraryId}`)

function readDismissed() {
  try {
    const v = localStorage.getItem(DISMISS_KEY.value)
    dismissedId.value = v ? Number(v) : null
  } catch { dismissedId.value = null }
}

// Dismiss hides the panel until the next run for this library.
function dismiss() {
  const newest = runs.value[0]?.id
  if (!newest) return
  dismissedId.value = newest
  try { localStorage.setItem(DISMISS_KEY.value, String(newest)) } catch { /* ignore */ }
}

const visible = computed(() => batchRunning.value || (!!run.value && runs.value[0]?.id !== dismissedId.value))

async function loadRuns(preferId?: number | null) {
  if (!props.libraryId) {
    runs.value = []
    run.value = null
    return
  }
  try {
    const params = new URLSearchParams({ media_type: props.mediaType, library_id: props.libraryId })
    params.set('server_id', props.serverId || 'plex-1')
    const res = await fetch(`${apiBase}/api/batch-runs?${params}`)
    if (!res.ok) return
    const data = await res.json()
    runs.value = data.runs || []
    const pick = (preferId && runs.value.find(r => r.id === preferId)) || runs.value[0]
    if (pick) await loadRun(pick.id)
    else { run.value = null; selectedRunId.value = null }
  } catch { /* keep what's shown */ }
}

async function loadRun(id: number) {
  try {
    const res = await fetch(`${apiBase}/api/batch-runs/${id}`)
    if (!res.ok) return
    run.value = await res.json()
    selectedRunId.value = id
  } catch { /* ignore */ }
}

async function checkProgress(): Promise<void> {
  try {
    const res = await fetch(`${apiBase}/api/batch-progress`)
    if (!res.ok) return
    const data = await res.json()
    const wasRunning = batchRunning.value
    batchRunning.value = data.state === 'running'
    if (batchRunning.value && !pollTimer) {
      pollTimer = setInterval(checkProgress, 3000)
    } else if (!batchRunning.value) {
      stopPolling()
      if (wasRunning) { await loadRuns(data.run_id); opened.value = run.value?.id ?? null }
    }
  } catch { /* ignore */ }
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

/** Called by the parent when its own batch POST returns. */
async function refresh(runId?: number | null) {
  batchRunning.value = false
  stopPolling()
  await loadRuns(runId)
  opened.value = run.value?.id ?? null
}

/** Called by the parent right before it starts a batch. */
function markRunning() {
  batchRunning.value = true
}

// An earlier run that went well is one line; what you just ran, and problems, are open.
const opened = ref<number | null>(null)
const open = computed(() => batchRunning.value || !run.value || opened.value === run.value.id
  || run.value.state === 'interrupted' || !!run.value.failed || !!run.value.not_sent)

defineExpose({ refresh, markRunning })

onMounted(async () => {
  readDismissed()
  await loadRuns()
  await checkProgress()
})
onUnmounted(stopPolling)
watch(() => [props.mediaType, props.libraryId, props.serverId], () => {
  readDismissed()
  loadRuns()
})

// ---- labels ----
function serverName(id: string): string {
  return mediaServerLabel(id, settings.savedMediaServers.value || [])
}

function runLabel(r: RunSummary): string {
  const when = r.started_at ? new Date(r.started_at) : null
  let time = ''
  if (when) {
    const today = new Date()
    const sameDay = when.toDateString() === today.toDateString()
    const hm = when.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    time = sameDay ? `Today ${hm}` : `${when.toLocaleDateString([], { month: 'short', day: 'numeric' })} ${hm}`
  }
  const parts = [time, r.preset_id || r.template_id || '']
  if (r.state === 'running') parts.push('running')
  else if (r.state === 'interrupted') parts.push('interrupted')
  else if (r.failed) parts.push(r.ok ? `${r.ok} done, ${r.failed} failed` : `${r.failed} failed`)
  else if (r.not_sent) parts.push(`${r.not_sent} not sent`)
  // Save to disk only: nothing was sent.
  else parts.push(`${r.ok} ${!r.targets?.servers?.length && r.targets?.save_locally ? 'saved' : 'sent'}`)
  return parts.filter(Boolean).join(' — ')
}

const runAge = computed(() => {
  const t = run.value?.finished_at || run.value?.started_at
  if (!t) return ''
  const mins = Math.floor((Date.now() - new Date(t).getTime()) / 60000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  return hrs < 24 ? `${hrs}h ago` : `${Math.floor(hrs / 24)}d ago`
})

function shortError(msg?: string | null): string {
  if (!msg) return 'Unknown error'
  if (msg.includes('NameResolutionError') || msg.includes('Failed to resolve') || msg.includes('Max retries exceeded'))
    return 'Couldn\'t reach the server (network/DNS)'
  if (msg.includes('Failed to download image')) return 'Image download failed'
  if (msg.includes('No poster found') || msg.includes('no poster')) return 'No poster available'
  if (msg.includes('No TMDb')) return 'No TMDb match found'
  return msg.length > 140 ? msg.slice(0, 140) + '…' : msg
}

const FLAGGED: Outcome[] = ['not_sent', 'failed']
function entryFlagged(e: ServerEntry): boolean {
  return [e.poster, e.logo].some(a => a && FLAGGED.includes(a.outcome))
}
function entryShown(e: ServerEntry): boolean {
  return showAll.value || entryFlagged(e)
}

function assetText(a: AssetResult, name: string): string {
  if (!a) return ''
  if (a.outcome === 'sent') return `${name} ✓${a.reason ? ` (${a.reason})` : ''}`
  if (a.outcome === 'not_on_server') return `${name}: not on this server`
  if (a.outcome === 'failed') return `${name} failed: ${shortError(a.reason)}`
  return `${name} not sent: ${a.reason || 'unknown reason'}`
}

function entryText(e: ServerEntry): string {
  const label = serverName(e.server_id)
  const p = e.poster, l = e.logo
  if (p && l && p.outcome === l.outcome && p.reason === l.reason) {
    if (p.outcome === 'sent') return `${label} ✓`
    if (p.outcome === 'not_on_server') return `not on ${label}`
    if (p.outcome === 'failed') return `${label} — failed: ${shortError(p.reason)}`
    return `${label} — ${p.reason || 'not sent'}`
  }
  if (p && !l) {
    if (p.outcome === 'sent') return `${label} ✓${p.reason ? ` (${p.reason})` : ''}`
    if (p.outcome === 'not_on_server') return `not on ${label}`
    if (p.outcome === 'failed') return `${label} — failed: ${shortError(p.reason)}`
    return `${label} — ${p.reason || 'not sent'}`
  }
  return `${label}: ${[assetText(p, 'poster'), assetText(l, 'logo')].filter(Boolean).join(', ')}`
}

function entryClass(e: ServerEntry): string {
  if ([e.poster, e.logo].some(a => a?.outcome === 'failed')) return 'srv-failed'
  if (entryFlagged(e)) return 'srv-notsent'
  if ([e.poster, e.logo].every(a => !a || a.outcome === 'not_on_server')) return 'srv-quiet'
  return 'srv-ok'
}

function seasonFlagged(s: SeasonEntry): boolean {
  return s.status === 'error' || s.servers.some(entryFlagged)
}
function itemFailed(i: RunItem): boolean {
  return i.status === 'error' || (i.seasons || []).some(s => s.status === 'error')
}
function itemNotSent(i: RunItem): boolean {
  return i.servers.some(entryFlagged) || (i.seasons || []).some(s => s.servers.some(entryFlagged))
}
function itemFallback(i: RunItem): boolean {
  return !!(i.poster_fallback || i.logo_fallback || (i.seasons || []).some(s => s.poster_fallback || s.logo_fallback))
}
function isSkipped(i: RunItem) { return i.status.startsWith('skipped') || i.status === 'no_poster_available' }

const listedItems = computed(() => {
  const items = run.value?.items || []
  return items.filter(i => {
    if (i.status === 'cancelled') return showCancelled.value
    if (isSkipped(i)) return showSkipped.value
    if (showAll.value) return true
    return itemFailed(i) || itemNotSent(i) || (showFallbacks.value && itemFallback(i))
  })
})

function itemProblem(i: RunItem): string {
  if (i.status === 'cancelled') return 'Not started: the batch was stopped'
  if (i.status === 'skipped_leave_alone') return 'Don\'t touch: Simposter leaves this poster alone'
  if (i.status === 'skipped_overlay_only') return `Server poster + overlays: ${i.error || 'nothing to send'}`
  if (i.status === 'no_poster_available') return 'No poster art available yet'
  if (i.status.startsWith('skipped')) return i.error || 'Skipped'
  if (i.status === 'error') return shortError(i.error)
  const notes: string[] = []
  if (itemNotSent(i)) notes.push('not sent to every server')
  if (i.poster_fallback) notes.push('poster fallback used')
  if (i.logo_fallback) notes.push('logo fallback used')
  return notes.join(' · ')
}

function itemClass(i: RunItem) {
  if (i.status === 'cancelled' || isSkipped(i)) return 'result-cancelled'
  if (itemFailed(i)) return 'result-error'
  if (itemNotSent(i)) return 'result-notsent'
  if (itemFallback(i)) return 'result-fallback'
  return 'result-ok'
}

function seasonsShown(i: RunItem): SeasonEntry[] {
  const subs = i.seasons || []
  if (showAll.value) return subs
  return subs.filter(s => seasonFlagged(s) || (showFallbacks.value && (s.poster_fallback || s.logo_fallback)))
}

function seasonProblem(s: SeasonEntry): string {
  if (s.status === 'error') return shortError(s.error)
  if (s.status === 'skipped_no_poster') return 'No poster found'
  if (s.status === 'skipped_existing') return 'Already sent'
  const notes: string[] = []
  if (s.poster_fallback) notes.push('poster fallback')
  if (s.logo_fallback) notes.push('logo fallback')
  return notes.join(' · ')
}

const targetsText = computed(() => {
  const t = run.value?.targets || {}
  const names = (t.servers || []).map(serverName)
  if (t.save_locally) names.push('saved locally')
  return names.join(', ')
})

const hasFallbacks = computed(() => !!run.value && (run.value.poster_fallback + run.value.logo_fallback) > 0)
</script>

<template>
  <div v-if="visible" class="batch-results-panel" :class="{ closed: !open }">
    <div class="batch-results-header">
      <div>
        <h3>{{ open ? 'Results' : `Last run: ${run?.ok ?? 0} done` }}</h3>
        <span v-if="run" class="batch-results-age">
          {{ runAge }}<template v-if="run.preset_id"> · {{ run.preset_id }}</template><template v-if="targetsText"> · {{ targetsText }}</template>
        </span>
      </div>
      <div class="header-actions">
        <button v-if="!open" class="btn-dismiss" @click="opened = run?.id ?? null">Show</button>
        <select v-if="open && runs.length > 1" class="run-picker" :value="selectedRunId ?? ''"
                @change="loadRun(Number(($event.target as HTMLSelectElement).value))">
          <option v-for="r in runs" :key="r.id" :value="r.id">{{ runLabel(r) }}</option>
        </select>
        <button v-if="run" class="btn-dismiss" @click="dismiss">✕ Dismiss</button>
      </div>
    </div>

    <div v-if="batchRunning" class="run-note running">A batch is running. Its results appear here when it finishes.</div>
    <div v-if="run && run.state === 'interrupted'" class="run-note">
      This run didn't finish: Simposter restarted (or hit an error) during it. {{ run.items?.length ? 'The titles below were done before that.' : 'Titles it reached are in Activity.' }}
    </div>
    <div v-else-if="run && run.state === 'running' && !batchRunning" class="run-note">This run is still being recorded.</div>

    <template v-if="open && run && (run.state !== 'interrupted' || run.items?.length)">
      <div class="batch-summary-row">
        <div class="summary-stat ok">
          <span class="stat-num">{{ run.ok }}</span>
          <span class="stat-label">Done</span>
        </div>
        <div class="summary-stat error" v-if="run.failed">
          <span class="stat-num">{{ run.failed }}</span>
          <span class="stat-label">Failed</span>
        </div>
        <div class="summary-stat notsent" v-if="run.not_sent">
          <span class="stat-num">{{ run.not_sent }}</span>
          <span class="stat-label">Not sent to a server</span>
        </div>
        <div class="summary-stat fallback" v-if="run.poster_fallback">
          <span class="stat-num">{{ run.poster_fallback }}</span>
          <span class="stat-label">Poster fallback</span>
        </div>
        <div class="summary-stat fallback" v-if="run.logo_fallback">
          <span class="stat-num">{{ run.logo_fallback }}</span>
          <span class="stat-label">Logo fallback</span>
        </div>
        <div class="summary-stat cancelled" v-if="run.skipped">
          <span class="stat-num">{{ run.skipped }}</span>
          <span class="stat-label">Skipped</span>
        </div>
        <div class="summary-stat cancelled" v-if="run.cancelled">
          <span class="stat-num">{{ run.cancelled }}</span>
          <span class="stat-label">Stopped</span>
        </div>
      </div>

      <div class="results-toggles">
        <label><input type="checkbox" v-model="showAll" /> Show all items</label>
        <label v-if="hasFallbacks && !showAll"><input type="checkbox" v-model="showFallbacks" /> Fallbacks</label>
        <label v-if="run.skipped"><input type="checkbox" v-model="showSkipped" /> Skipped</label>
        <label v-if="run.cancelled"><input type="checkbox" v-model="showCancelled" /> Stopped</label>
      </div>

      <div v-if="listedItems.length" class="results-list">
        <div v-for="item in listedItems" :key="item.rating_key" class="result-block">
          <div class="result-item" :class="itemClass(item)">
            <span class="result-title">{{ titleYear(item.title || 'Unknown', item.year) }}</span>
            <span class="result-reason">{{ itemProblem(item) }}</span>
          </div>
          <div v-if="item.servers.some(entryShown)" class="server-line">
            <span v-for="e in item.servers.filter(entryShown)" :key="e.server_id" class="srv" :class="entryClass(e)">{{ entryText(e) }}</span>
          </div>
          <div v-for="s in seasonsShown(item)" :key="item.rating_key + '-' + (s.season_index ?? 's') + s.title" class="season-row">
            <div class="season-head">
              <span class="season-title">{{ s.is_series ? 'Series poster' : (s.title || `Season ${s.season_index}`) }}</span>
              <span class="result-reason">{{ seasonProblem(s) }}</span>
            </div>
            <div v-if="s.servers.some(entryShown)" class="server-line">
              <span v-for="e in s.servers.filter(entryShown)" :key="e.server_id" class="srv" :class="entryClass(e)">{{ entryText(e) }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="all-good">
        Nothing needs attention<template v-if="run.total"> ({{ run.total }} item{{ run.total === 1 ? '' : 's' }})</template>.
      </div>
    </template>
  </div>
</template>

<style scoped>
.batch-results-panel {
  background: var(--surface, #1a1f2e);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 8px;
  padding: 1.25rem 1.5rem;
  margin-bottom: 1.5rem;
}
.batch-results-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 1rem;
}
.batch-results-panel.closed { padding: 8px 14px; margin-bottom: var(--space-4); }
.closed .batch-results-header { align-items: center; margin: 0; }
.closed .batch-results-header > div:first-child { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; }
.batch-results-header h3 { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
.batch-results-age { display: block; font-size: var(--fs-caption); color: var(--text-secondary); margin-top: 2px; }
.header-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.run-picker {
  background: var(--surface-soft);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 6px;
  color: var(--text-primary);
  font-size: var(--fs-meta);
  padding: 4px 8px;
  max-width: 100%;
}
.btn-dismiss {
  background: transparent;
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  padding: 4px 10px;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-dismiss:hover { color: var(--text-primary); border-color: color-mix(in srgb, var(--text-primary) 30%, transparent); }
.run-note {
  font-size: var(--fs-meta);
  color: var(--text-secondary);
  background: rgba(148, 163, 184, 0.08);
  border-radius: 6px;
  padding: 6px 10px;
  margin-bottom: 0.75rem;
}
.run-note.running { color: #3dd6b7; background: rgba(61, 214, 183, 0.08); }
.batch-summary-row { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 1rem; }
.summary-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 18px;
  border-radius: 8px;
  min-width: 80px;
}
.summary-stat.ok { background: rgba(61, 214, 183, 0.12); border: 1px solid rgba(61, 214, 183, 0.3); }
.summary-stat.error { background: rgba(239, 68, 68, 0.12); border: 1px solid rgba(239, 68, 68, 0.3); }
.summary-stat.notsent { background: rgba(249, 115, 22, 0.12); border: 1px solid rgba(249, 115, 22, 0.3); }
.summary-stat.cancelled { background: rgba(148, 163, 184, 0.1); border: 1px solid rgba(148, 163, 184, 0.3); }
.summary-stat.fallback { background: rgba(251, 191, 36, 0.1); border: 1px solid rgba(251, 191, 36, 0.3); }
.stat-num { font-size: var(--fs-heading); font-weight: 700; line-height: 1; }
.summary-stat.ok .stat-num { color: #3dd6b7; }
.summary-stat.error .stat-num { color: #ef4444; }
.summary-stat.notsent .stat-num { color: #fb923c; }
.summary-stat.cancelled .stat-num { color: #94a3b8; }
.summary-stat.fallback .stat-num { color: #fbbf24; }
.stat-label { font-size: var(--fs-caption); color: var(--text-secondary); margin-top: 4px; white-space: nowrap; }
.results-toggles {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  font-size: var(--fs-meta);
  color: var(--text-secondary);
  border-top: 1px solid var(--border, #2a2f3e);
  padding-top: 0.75rem;
  margin-bottom: 0.5rem;
}
.results-toggles label { display: flex; align-items: center; gap: 5px; cursor: pointer; }
.results-list { display: flex; flex-direction: column; gap: 6px; max-height: 360px; overflow-y: auto; }
.result-block { display: flex; flex-direction: column; gap: 2px; }
.result-item {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 5px 10px;
  border-radius: 6px;
  font-size: var(--fs-small);
  flex-wrap: wrap;
}
.result-error { background: rgba(239, 68, 68, 0.08); }
.result-notsent { background: rgba(249, 115, 22, 0.08); }
.result-cancelled { background: rgba(148, 163, 184, 0.08); }
.result-fallback { background: rgba(251, 191, 36, 0.07); }
.result-ok { background: rgba(61, 214, 183, 0.05); }
.result-title {
  font-weight: 500;
  color: var(--text-primary);
  min-width: 180px;
  max-width: 320px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.result-error .result-title { color: #fca5a5; }
.result-notsent .result-title { color: #fdba74; }
.result-cancelled .result-title { color: #cbd5e1; }
.result-fallback .result-title { color: #fde68a; }
.result-reason { color: var(--text-secondary); font-size: var(--fs-meta); }
.server-line { display: flex; flex-wrap: wrap; gap: 4px 12px; padding: 0 10px 0 22px; font-size: var(--fs-meta); }
.srv-ok { color: #3dd6b7; }
.srv-notsent { color: #fb923c; }
.srv-failed { color: #f87171; }
.srv-quiet { color: #64748b; }
.season-row { padding-left: 22px; display: flex; flex-direction: column; gap: 1px; }
.season-head { display: flex; gap: 10px; align-items: baseline; font-size: var(--fs-meta); padding: 2px 10px; }
.season-title { color: var(--text-secondary); min-width: 120px; }
.season-row .server-line { padding-left: 22px; }
.all-good { font-size: var(--fs-small); color: #3dd6b7; padding: 4px 0; }
@media (max-width: 600px) {
  .result-title { min-width: 0; max-width: 100%; white-space: normal; }
  .batch-results-panel { padding: 1rem; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .batch-results-header h3 { color: var(--text-primary); }
:root[data-theme='light'] .run-picker { color: var(--text-primary); }
:root[data-theme='light'] .btn-dismiss:hover { color: var(--text-primary); }
:root[data-theme='light'] .run-note.running { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .summary-stat.ok .stat-num { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .summary-stat.error .stat-num { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .summary-stat.notsent .stat-num { color: color-mix(in srgb, #fb923c 55%, black); }
:root[data-theme='light'] .summary-stat.cancelled .stat-num { color: var(--text-secondary); }
:root[data-theme='light'] .summary-stat.fallback .stat-num { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .result-title { color: var(--text-primary); }
:root[data-theme='light'] .result-error .result-title { color: var(--text-secondary); }
:root[data-theme='light'] .result-notsent .result-title { color: color-mix(in srgb, #fdba74 55%, black); }
:root[data-theme='light'] .result-cancelled .result-title { color: var(--text-primary); }
:root[data-theme='light'] .result-fallback .result-title { color: color-mix(in srgb, #fde68a 55%, black); }
:root[data-theme='light'] .srv-ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .srv-notsent { color: color-mix(in srgb, #fb923c 55%, black); }
:root[data-theme='light'] .srv-failed { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .srv-quiet { color: var(--text-secondary); }
:root[data-theme='light'] .season-title { color: var(--text-primary); }
:root[data-theme='light'] .all-good { color: color-mix(in srgb, #3dd6b7 55%, black); }
</style>
