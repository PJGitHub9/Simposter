<script setup lang="ts">
// Activity, Runs tab: Batch Edit runs (GET /api/batch-runs) and what the
// overlay check logged (GET /api/overlay-refresh/log). Read only.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { computed, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryLabel, loadServerLibraryNames } from '@/services/libraryLabel'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { plural, shortTime } from './homeData'

type BatchRun = {
  id: number; media_type: 'movie' | 'tv'; library_id: string | null; server_id: string | null
  state: string; started_at: string | null; finished_at: string | null
  total: number; ok: number; failed: number; not_sent: number; skipped: number; cancelled: number
}
type Item = { title: string; status: string; error?: string | null; servers?: { server_id: string; poster?: { outcome: string; reason?: string | null } | null }[] }
type LogEntry = { run_id: string; title: string | null; status: string; detail: string | null; created_at: string; server_id: string | null }
type Run = {
  key: string; time: string; name: string; tone: 'success' | 'warning' | 'danger' | 'info' | 'neutral'; summary: string
  batchId?: number; lines?: { title: string; text: string }[]
}

const apiBase = getApiBase()
const settings = useSettingsStore()
const runs = ref<Run[]>([])
const loading = ref(true)
const error = ref(false)
const open = ref<string | null>(null)
const details = ref<Record<string, { title: string; text: string }[]>>({})
const tz = computed(() => settings.timezone.value || 'UTC')

const iso = (t: string) => (t.includes('T') ? t : `${t.replace(' ', 'T')}Z`)

async function getJson(path: string) {
  const res = await fetch(`${apiBase}${path}`)
  if (!res.ok) throw new Error(`API error ${res.status}`)
  return res.json()
}

// Every library a batch can have run on: each server copy, plus runs with no library.
function batchSources() {
  const out = new Map<string, { media: 'movie' | 'tv'; library: string | null; server: string }>()
  const add = (media: 'movie' | 'tv', library: string | null, server: string) =>
    out.set(`${media}|${server}|${library}`, { media, library, server })
  for (const m of settings.plex.value.libraryMappings || []) add('movie', String(m.id), 'plex-1')
  for (const m of settings.plex.value.tvShowLibraryMappings || []) add('tv', String(m.id), 'plex-1')
  for (const g of settings.libraryGroups.value || []) {
    for (const m of g.members || []) add(g.mediaType === 'tv' ? 'tv' : 'movie', String(m.libraryId), m.serverId || 'plex-1')
  }
  add('movie', null, 'plex-1')
  add('tv', null, 'plex-1')
  return [...out.values()]
}

function batchRow(r: BatchRun): Run {
  const where = r.library_id ? libraryLabel(r.library_id) : (r.media_type === 'tv' ? 'TV shows' : 'Movies')
  const server = r.server_id && r.server_id !== 'plex-1' ? ` (${mediaServerLabel(r.server_id, settings.mediaServers.value)})` : ''
  const parts = [`${r.ok.toLocaleString()} of ${plural(r.total, 'title')} done`]
  if (r.failed) parts.push(`${r.failed} failed`)
  if (r.not_sent) parts.push(`${r.not_sent} not sent`)
  if (r.skipped) parts.push(`${r.skipped} skipped`)
  if (r.cancelled) parts.push(`${r.cancelled} cancelled`)
  if (r.state === 'interrupted') parts.push('cut off by a restart or an error')
  else if (r.state !== 'done') parts.push(r.state)
  return {
    key: `batch-${r.id}`, batchId: r.id, time: iso(r.started_at || r.finished_at || ''),
    name: `Batch Edit, ${where}${server}`,
    tone: r.failed ? 'danger' : r.not_sent || r.state === 'interrupted' || r.state === 'cancelled' ? 'warning' : r.state === 'running' ? 'info' : 'success',
    summary: parts.join(', '),
  }
}

function overlayRows(group: { id: string; name?: string }, entries: LogEntry[]): Run[] {
  const byRun = new Map<string, LogEntry[]>()
  for (const e of entries) byRun.set(e.run_id, [...(byRun.get(e.run_id) || []), e])
  return [...byRun.entries()].map(([id, list]) => {
    const counts = new Map<string, number>()
    for (const e of list) counts.set(e.status, (counts.get(e.status) || 0) + 1)
    return {
      key: `overlay-${group.id}-${id}`, time: iso(list[0]!.created_at),
      name: `Overlay check, ${group.name || group.id}`,
      tone: list.some(e => /error|fail/i.test(e.status)) ? 'danger' : 'neutral',
      summary: [...counts].map(([status, n]) => `${n.toLocaleString()} ${status.replace(/_/g, ' ')}`).join(', '),
      lines: list.map(e => ({ title: e.title || 'Unknown title', text: [e.status.replace(/_/g, ' '), e.detail].filter(Boolean).join(': ') })),
    }
  })
}

async function load() {
  loading.value = true
  error.value = false
  try {
    if (!settings.loaded.value) await settings.load()
    loadServerLibraryNames()
    const jobs: Promise<Run[]>[] = batchSources().map(async s => {
      const q = new URLSearchParams({ media_type: s.media, server_id: s.server })
      if (s.library) q.set('library_id', s.library)
      return ((await getJson(`/api/batch-runs?${q}`)).runs || []).map(batchRow)
    })
    for (const g of settings.libraryGroups.value || []) {
      jobs.push(getJson(`/api/overlay-refresh/log?group_id=${encodeURIComponent(g.id)}&limit=500`)
        .then(d => overlayRows(g, d.entries || [])))
    }
    const results = await Promise.allSettled(jobs)
    error.value = results.some(r => r.status === 'rejected')
    runs.value = results.flatMap(r => (r.status === 'fulfilled' ? r.value : []))
      .sort((a, b) => Date.parse(b.time) - Date.parse(a.time))
      .slice(0, 100)
  } catch (e) {
    console.error('[RUNS] load failed', e)
    error.value = true
  } finally {
    loading.value = false
  }
}

async function toggle(run: Run) {
  open.value = open.value === run.key ? null : run.key
  if (open.value !== run.key || details.value[run.key]) return
  if (run.lines) {
    details.value = { ...details.value, [run.key]: run.lines }
    return
  }
  try {
    const d = await getJson(`/api/batch-runs/${run.batchId}`)
    const lines = ((d.items || []) as Item[]).map(it => {
      const notSent = (it.servers || [])
        .filter(s => s.poster && ['failed', 'not_sent'].includes(s.poster.outcome))
        .map(s => `${mediaServerLabel(s.server_id, settings.mediaServers.value)}: ${s.poster!.reason || 'not sent'}`)
      const status = it.status === 'ok' ? 'Done' : it.status.replace(/_/g, ' ')
      return { title: it.title || 'Unknown title', text: [it.error || status, ...notSent].join('. '), bad: it.status !== 'ok' || notSent.length > 0 }
    })
    lines.sort((a, b) => Number(b.bad) - Number(a.bad))
    details.value = { ...details.value, [run.key]: lines }
  } catch (e) {
    console.error('[RUNS] run details failed', e)
    details.value = { ...details.value, [run.key]: [{ title: "Couldn't load this run", text: 'The log has the details.' }] }
  }
}

onMounted(load)
</script>

<template>
  <div class="runs">
    <div class="runs-bar">
      <p>The last Batch Edit runs of each library, and what overlay checks changed.</p>
      <UiButton size="sm" :busy="loading" @click="load">Refresh</UiButton>
    </div>
    <p v-if="error" class="runs-error" role="alert">Some runs couldn't be loaded. The log has the details.</p>
    <LoadingBlock v-if="loading && !runs.length" label="Loading runs" />
    <EmptyState v-else-if="!runs.length && !error" title="No runs yet" message="Batch Edit runs and overlay checks show up here." />
    <ul v-else class="runs-list">
      <li v-for="run in runs" :key="run.key">
        <button type="button" class="run" :aria-expanded="open === run.key" @click="toggle(run)">
          <span class="run-main">
            <span class="run-name">{{ run.name }}</span>
            <span class="run-sum">{{ run.summary }}</span>
          </span>
          <StatusBadge :tone="run.tone" dot>{{ shortTime(run.time, tz) }}</StatusBadge>
          <span class="run-caret" aria-hidden="true">{{ open === run.key ? '▾' : '▸' }}</span>
        </button>
        <div v-if="open === run.key" class="run-lines">
          <p v-if="!details[run.key]" class="runs-note">Loading…</p>
          <p v-else-if="!details[run.key]!.length" class="runs-note">No titles recorded for this run.</p>
          <ul v-else>
            <li v-for="(l, i) in details[run.key]!.slice(0, 200)" :key="i"><strong>{{ l.title }}</strong> <span>{{ l.text }}</span></li>
          </ul>
          <p v-if="(details[run.key]?.length || 0) > 200" class="runs-note">Showing 200 of {{ details[run.key]!.length.toLocaleString() }}.</p>
        </div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.runs-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-3); margin-bottom: var(--space-3); }
.runs-bar p, .runs-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.runs-error { color: var(--danger); font-size: var(--fs-small); }
ul { margin: 0; padding: 0; list-style: none; }
.runs-list { border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface); }
.runs-list > li + li { border-top: 1px solid var(--border); }
.run { display: flex; align-items: center; gap: var(--space-3); width: 100%; min-height: 48px; padding: var(--space-2) var(--space-3); background: none; border: 0; color: var(--text-primary); text-align: left; cursor: pointer; }
.run:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.run-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.run-name { font-size: var(--fs-body); font-weight: 500; overflow-wrap: anywhere; }
.run-sum { font-size: var(--fs-small); color: var(--text-secondary); }
.run-caret { color: var(--text-tertiary); }
.run-lines { padding: 0 var(--space-3) var(--space-3); max-height: 360px; overflow: auto; }
.run-lines li { padding: var(--space-1) 0; border-top: 1px solid var(--border); font-size: var(--fs-small); overflow-wrap: anywhere; }
.run-lines li strong { font-weight: 500; color: var(--text-primary); margin-right: var(--space-2); }
.run-lines li span { color: var(--text-secondary); }
</style>
