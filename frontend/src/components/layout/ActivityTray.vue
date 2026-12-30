<script setup lang="ts">
// The activity tray (v1.9.32): bottom-right on every page while Simposter
// works in the background, with each job's progress. See stores/activity.ts.
import { computed, ref, watch } from 'vue'
import { activityOpen as open, useActivity, type ActivityJob } from '@/stores/activity'
import { getApiBase } from '@/services/apiBase'
import { flash } from '@/directives/flash'

const { jobs, dismiss } = useActivity()

// Batch Edit shows here too (v1.9.101; it had its own box at the top before).
const shown = computed(() => jobs.value)

// Stop a running Batch Edit (the batch finishes the titles already started).
const stopping = ref(false)
const STOP: Record<string, string> = { batch: '/api/batch-cancel', 'overlay-first-draw': '/api/activity/overlay-first-draw/stop' }
async function stopJob(id: string) {
  if (stopping.value || !STOP[id]) return
  stopping.value = true
  try { await fetch(`${getApiBase()}${STOP[id]}`, { method: 'POST' }) } catch { /* try again */ }
  setTimeout(() => { stopping.value = false }, 3000)
}
const runningJobs = computed(() => shown.value.filter(j => j.state === 'running'))
const lead = computed<ActivityJob | null>(() => runningJobs.value[0] || shown.value[0] || null)
const failed = computed(() => shown.value.some(j => j.state === 'error'))

function pct(j: ActivityJob): number | null {
  return j.total > 0 ? Math.max(0, Math.min(100, Math.round((j.done / j.total) * 100))) : null
}

const leadPct = computed(() => (lead.value && lead.value.state === 'running' ? pct(lead.value) : null))
// Progress ring: circumference of r=9.
const RING = 2 * Math.PI * 9
const ringOffset = computed(() => (leadPct.value == null ? RING * 0.7 : RING * (1 - leadPct.value / 100)))

const pillText = computed(() => {
  const l = lead.value
  if (!l) return ''
  if (l.state === 'running') return l.label
  if (l.state === 'done' && / failed$/.test(l.summary || '')) return `${l.label}: ${l.summary}`
  if (l.state === 'done' && /^Stopped/.test(l.summary || '')) return `${l.label}: stopped`
  return l.state === 'error' ? `${l.label}: failed` : `${l.label}: done`
})

function detail(j: ActivityJob): string {
  if (j.state === 'error') return j.error || 'Failed'
  if (j.state === 'done') return j.summary || 'Done'
  const parts = []
  if (j.total > 0) parts.push(`${Math.min(j.done, j.total)} of ${j.total} done`)
  if (j.current) parts.push(j.current)
  return parts.join(' · ') || 'Working...'
}

// Close the panel once everything has gone.
watch(() => shown.value.length, n => { if (!n) open.value = false })

// With UI animations on (v1.9.122), the pill pulses once when a job finishes:
// the accent colour when it's done, red when it failed.
const pillEl = ref<HTMLElement | null>(null)
const finishedSeen = new Set<string>()
let firstLook = true
watch(() => shown.value.filter(j => j.state !== 'running').map(j => `${j.id}:${j.state}`), (now) => {
  const fresh = now.filter(k => !finishedSeen.has(k))
  for (const k of now) finishedSeen.add(k)
  // Jobs that had already finished when the page opened aren't news.
  if (firstLook) { firstLook = false; return }
  if (fresh.length && pillEl.value) flash(pillEl.value, fresh.some(k => k.endsWith(':error')) ? 'sp-flash-bad' : 'sp-flash')
}, { immediate: true })
</script>

<template>
  <div v-if="shown.length" class="activity" :class="{ open }">
    <transition name="act-panel">
      <div v-if="open" class="act-panel glass" role="region" aria-label="Background activity">
        <div class="act-head">
          <span>Activity</span>
          <button type="button" class="act-x" title="Hide" @click="open = false">✕</button>
        </div>
        <TransitionGroup tag="ul" name="act-item" class="act-list">
          <li v-for="j in shown" :key="j.id" v-flash:row="j.state" class="act-item" :class="'is-' + j.state">
            <span class="act-icon" aria-hidden="true">
              <span v-if="j.state === 'running'" class="act-spin"></span>
              <svg v-else-if="j.state === 'done'" viewBox="0 0 24 24" width="16" height="16"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" /></svg>
              <svg v-else viewBox="0 0 24 24" width="16" height="16"><path d="M7 7l10 10M17 7L7 17" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" /></svg>
            </span>
            <div class="act-body">
              <div class="act-label" :title="j.label">{{ j.label }}</div>
              <div class="act-detail" :title="detail(j)">{{ detail(j) }}</div>
              <div v-if="j.state === 'running'" class="act-bar" :class="{ indeterminate: pct(j) == null }">
                <span :style="pct(j) != null ? { width: pct(j) + '%' } : undefined"></span>
              </div>
            </div>
            <button v-if="STOP[j.id] && j.state === 'running'" type="button" class="act-stop" :disabled="stopping" @click="stopJob(j.id)">
              {{ stopping ? 'Stopping…' : 'Stop' }}
            </button>
            <button v-if="j.state !== 'running'" type="button" class="act-x" title="Dismiss" @click="dismiss(j.id)">✕</button>
          </li>
        </TransitionGroup>
      </div>
    </transition>

    <button ref="pillEl" type="button" class="act-pill glass" :class="{ busy: runningJobs.length, failed: !runningJobs.length && failed }"
      :aria-expanded="open" :title="open ? 'Hide activity' : 'Show activity'" @click="open = !open">
      <span class="act-ring" aria-hidden="true">
        <svg v-if="runningJobs.length" viewBox="0 0 24 24" width="22" height="22" :class="{ spinning: leadPct == null }">
          <circle cx="12" cy="12" r="9" class="ring-bg" />
          <circle cx="12" cy="12" r="9" class="ring-fg" :stroke-dasharray="RING" :stroke-dashoffset="ringOffset" />
        </svg>
        <svg v-else-if="!failed" viewBox="0 0 24 24" width="18" height="18" class="ok"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" /></svg>
        <svg v-else viewBox="0 0 24 24" width="18" height="18" class="bad"><path d="M7 7l10 10M17 7L7 17" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" /></svg>
      </span>
      <span class="act-text">{{ pillText }}</span>
      <span v-if="leadPct != null" class="act-pct">{{ leadPct }}%</span>
      <span v-if="shown.length > 1" class="act-count">+{{ shown.length - 1 }}</span>
    </button>
  </div>
</template>

<style scoped>
.act-stop {
  align-self: center; flex-shrink: 0; padding: 4px 10px; border-radius: 6px; cursor: pointer;
  font-size: var(--fs-meta); font-weight: 600; color: #ff8a8a;
  background: rgba(255, 90, 90, 0.1); border: 1px solid rgba(255, 90, 90, 0.35);
}
.act-stop:hover:not(:disabled) { background: rgba(255, 90, 90, 0.18); }
.act-stop:disabled { opacity: 0.6; cursor: default; }
:root[data-theme='light'] .act-stop { color: #b42323; }
.activity {
  position: fixed;
  right: 18px;
  bottom: calc(18px + var(--bottom-bar-h, 0px));
  transition: bottom 0.2s ease;
  z-index: 2900;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  pointer-events: none;
}
.activity > * { pointer-events: auto; }

.act-pill {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  max-width: min(420px, calc(100vw - 36px));
  padding: 8px 14px 8px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: rgba(12, 16, 28, 0.88);
  color: var(--text-primary, #eef2ff);
  font: inherit;
  font-size: var(--fs-small);
  cursor: pointer;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
  animation: act-in 0.25s ease-out;
}
.act-pill.busy { border-color: color-mix(in srgb, var(--accent) 55%, transparent); }
.act-pill.failed { border-color: rgba(255, 107, 107, 0.6); }
.act-ring { display: inline-flex; flex: none; }
.ring-bg { fill: none; stroke: rgba(255, 255, 255, 0.14); stroke-width: 3; }
.ring-fg {
  fill: none; stroke: var(--accent); stroke-width: 3; stroke-linecap: round;
  transform: rotate(-90deg); transform-origin: 50% 50%;
  transition: stroke-dashoffset 0.4s ease;
}
.spinning { animation: act-rot 0.9s linear infinite; }
.ok { color: var(--accent); }
.bad { color: #ff6b6b; }
.act-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.act-pct { color: var(--muted); font-variant-numeric: tabular-nums; }
.act-count {
  flex: none; padding: 1px 7px; border-radius: 999px;
  background: rgba(255, 255, 255, 0.1); color: var(--muted); font-size: var(--fs-meta);
}

.act-panel {
  width: min(380px, calc(100vw - 36px));
  max-height: 50vh;
  overflow: auto;
  padding: 10px;
  border-radius: 14px;
  border: 1px solid var(--border);
  background: rgba(12, 16, 28, 0.94);
  color: var(--text-primary, #eef2ff);
  box-shadow: 0 14px 40px rgba(0, 0, 0, 0.4);
}
.act-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 2px 4px 8px; font-weight: 700; font-size: var(--fs-small);
}
.act-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.act-item {
  display: flex; gap: 10px; align-items: flex-start;
  padding: 8px; border-radius: 10px; background: rgba(255, 255, 255, 0.04);
}
.act-icon { flex: none; width: 18px; height: 18px; display: inline-flex; align-items: center; justify-content: center; margin-top: 1px; }
.is-done .act-icon { color: var(--accent); }
.is-error .act-icon { color: #ff6b6b; }
.act-spin {
  width: 14px; height: 14px; border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.18); border-top-color: var(--accent);
  animation: act-rot 0.8s linear infinite;
}
.act-body { flex: 1; min-width: 0; }
.act-label { font-weight: 600; font-size: var(--fs-small); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.act-detail { color: var(--muted); font-size: var(--fs-meta); overflow: hidden; margin-top: 2px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; line-clamp: 2; overflow-wrap: anywhere; }
.is-error .act-detail { color: #ff9b9b; -webkit-line-clamp: 4; line-clamp: 4; }
.act-bar { position: relative; height: 4px; margin-top: 7px; border-radius: 4px; background: rgba(255, 255, 255, 0.1); overflow: hidden; }
.act-bar span { display: block; height: 100%; border-radius: 4px; background: var(--accent); transition: width 0.4s ease; }
.act-bar.indeterminate span { position: absolute; width: 35%; animation: act-slide 1.2s ease-in-out infinite; }
.act-x {
  flex: none; border: none; background: none; color: var(--muted); cursor: pointer;
  font: inherit; font-size: 12px; padding: 2px 4px; border-radius: 6px;
}
.act-x:hover { color: var(--text-primary, #fff); background: rgba(255, 255, 255, 0.08); }

.act-panel-enter-active, .act-panel-leave-active { transition: opacity 0.18s ease, transform 0.18s ease; }

/* UI animations (v1.9.122): jobs slide into the list and fade out of it, and
   the rest close up. Nothing without the setting or with reduced motion. */
@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .act-list { position: relative; }
  :root[data-motion='on'] .act-item-enter-active,
  :root[data-motion='on'] .act-item-leave-active { transition: opacity 0.22s ease, transform 0.22s ease; }
  :root[data-motion='on'] .act-item-leave-active { position: absolute; left: 0; right: 0; }
  :root[data-motion='on'] .act-item-enter-from { opacity: 0; transform: translateY(8px); }
  :root[data-motion='on'] .act-item-leave-to { opacity: 0; transform: translateX(24px); }
  :root[data-motion='on'] .act-item-move { transition: transform 0.22s ease; }
}
.act-panel-enter-from, .act-panel-leave-to { opacity: 0; transform: translateY(8px); }

@keyframes act-rot { to { transform: rotate(360deg); } }
@keyframes act-slide { 0% { left: -35%; } 100% { left: 100%; } }
@keyframes act-in { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }

@media (prefers-reduced-motion: reduce) {
  .spinning, .act-spin, .act-bar.indeterminate span, .act-pill { animation: none; }
}

:root[data-theme='light'] .act-pill,
:root[data-theme='light'] .act-panel { background: rgba(255, 255, 255, 0.96); color: #1b2333; }
:root[data-theme='light'] .act-item { background: rgba(0, 0, 0, 0.04); }
:root[data-theme='light'] .ring-bg { stroke: rgba(0, 0, 0, 0.12); }
:root[data-theme='light'] .act-bar { background: rgba(0, 0, 0, 0.08); }

@media (max-width: 640px) {
  .activity { right: 10px; bottom: calc(10px + var(--bottom-bar-h, 0px)); left: 10px; align-items: stretch; }
  .act-pill { max-width: none; }
  .act-panel { width: auto; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .ok { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .bad { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .is-done .act-icon { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .is-error .act-icon { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .is-error .act-detail { color: var(--text-secondary); }
</style>
