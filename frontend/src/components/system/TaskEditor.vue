<script setup lang="ts">
// The schedule and options of ONE task row.
import { computed, reactive, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useSettingsStore } from '@/stores/settings'
import { DAYS, buildCron, parseCron, type Task } from './schedule'
import { call, saveSettings, taskName, type RunOptions } from './taskActions'

const props = defineProps<{ task: Task; timezone: string }>()
const emit = defineEmits<{ saved: []; close: []; run: [options: RunOptions] }>()

const t = props.task
const d = t.data
const settings = useSettingsStore()

const enabled = ref(t.enabled)
const cron = reactive(parseCron(t.schedule.cron || '0 3 * * *'))
const cronTouched = ref(false)
const hours = ref(t.schedule.hours ?? 24)
const everyOptions = computed(() => [...new Set([1, 2, 3, 4, 6, 8, 12, cron.every])].sort((a, b) => a - b))

// Library sync: which libraries. Kept as saved unless the boxes are touched.
const allLibraries = ref(!(d.library_ids || []).length)
const chosen = ref<string[]>((d.library_ids || []).filter((x: string) => x.startsWith('group:')).map((x: string) => x.slice(6)))
const librariesTouched = ref(false)

const plexLabel = ref<string>(d.plexLabel ?? 'Simposter-Overlay')
const hasPlexMember = computed(() => (d.members || []).some((m: { serverId: string }) => m.serverId === 'plex-1'))
const scope = ref<'all' | 'posters' | 'cards' | 'thumbs'>('all')
const fullCheck = ref(false)

const ratingsDays = ref(d.ratingsDays)
const listsHours = ref(d.listsHours)

const maxAttempts = ref(settings.automation.value.retryMaxAttempts)
const historyDays = ref(settings.scheduler.value.cleanupHistoryDays ?? 180)

const saving = ref(false)
const error = ref('')

const hasEnabled = computed(() => !['data', 'mediux'].includes(t.kind))
const usesCron = computed(() => t.schedule.type === 'cron')
const usesHours = computed(() => t.schedule.type === 'hours')

const fullPage = computed(() => {
  const member = (d.members || []).find((m: { serverId: string }) => m.serverId === 'plex-1') || (d.members || [])[0] || d
  const id = member.libraryId || member.library_id
  const server = member.serverId || member.server_id
  const query: Record<string, string> = id ? { library: id } : {}
  if (server && server !== 'plex-1') query.server = server
  const tv = d.media_type === 'tv' || d.media_type === 'tv-show'
  const to = (name: string) => ({ name: tv ? `tv-${name}` : name, query })
  switch (t.kind) {
    case 'overlay': return { to: to('overlay-refresh'), label: 'Changes, log and re-send' }
    case 'mirror': return { to: to('media-mirror'), label: 'What is copied and where' }
    case 'boxsets': return { to: to('boxsets'), label: 'Boxsets of this library' }
    case 'import': return { to: to('poster-import'), label: 'Poster import' }
    case 'kometa': return { to: { name: 'overlay-config-manager' }, label: 'Live Kometa files' }
    case 'sync': return { to: '/settings?tab=libraries', label: 'Library settings' }
    case 'mediux': return { to: '/settings?tab=sources', label: 'MediUX settings' }
    case 'cleanup': return { to: '/system/storage', label: 'Choose what is cleaned up' }
    case 'retry': return { to: '/activity?tab=retry-queue', label: 'Retry queue' }
    default: return null
  }
})

async function save() {
  error.value = ''
  const expression = cronTouched.value || !t.schedule.cron ? buildCron(cron) : t.schedule.cron
  if (usesCron.value && expression.split(/\s+/).length !== 5) {
    error.value = 'A cron expression has five parts, for example 0 3 * * *'
    return
  }
  if (usesHours.value && !(Number(hours.value) >= 0.25)) {
    error.value = 'Enter a number of hours'
    return
  }
  saving.value = true
  try {
    switch (t.kind) {
      case 'sync': {
        const ids = !librariesTouched.value ? d.library_ids
          : allLibraries.value ? [] : chosen.value.map(id => `group:${id}`)
        if (librariesTouched.value && !allLibraries.value && !ids.length) throw new Error('Choose at least one library')
        if (enabled.value) await call('/api/scheduler/library-scan', { cron_expression: expression, library_ids: ids })
        else await call('/api/scheduler/library-scan', undefined, 'DELETE')
        await settings.load()
        break
      }
      case 'overlay':
        await call('/api/overlay-refresh/config', {
          group_id: d.group_id,
          config: { enabled: enabled.value, scheduleCron: expression, plexLabel: plexLabel.value.trim() },
        })
        await settings.load()
        break
      case 'data':
        await call('/api/overlay-refresh/data-refresh', { ratingsDays: Number(ratingsDays.value), listsHours: Number(listsHours.value) })
        break
      case 'boxsets':
        await call('/api/mediux-boxsets/auto-scan', { server_id: d.server_id, library_id: d.library_id, media_type: d.media_type, enabled: enabled.value })
        break
      case 'mirror':
        await call('/api/media-mirror/config', {
          server_id: d.server_id, library_id: d.library_id, media_type: d.media_type,
          mirror: { ...d.mirror, scheduleEnabled: enabled.value, scheduleCron: expression },
        })
        await settings.load()
        break
      case 'kometa':
        await call('/api/live-kometa-files', { ...d, enabled: enabled.value, interval_hours: Number(hours.value) })
        break
      case 'import':
        await call('/api/poster-import/files', { ...d, enabled: enabled.value, interval_hours: Number(hours.value) })
        break
      case 'retry':
        await saveSettings(s => {
          s.automation.value = { ...s.automation.value, retryUntilTemplateMet: enabled.value, retryIntervalHours: Number(hours.value), retryMaxAttempts: Number(maxAttempts.value) || 0 }
        })
        break
      case 'cleanup':
        if (!(Number.isInteger(Number(historyDays.value)) && Number(historyDays.value) >= 1)) throw new Error('History must be at least 1 day')
        await saveSettings(s => {
          s.scheduler.value = { ...s.scheduler.value, cleanupEnabled: enabled.value, cleanupCronExpression: expression, cleanupHistoryDays: Number(historyDays.value) }
        })
        break
    }
    emit('saved')
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Could not save'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form class="editor" :aria-label="`Schedule for ${taskName(t)}`" @submit.prevent="save">
    <div class="head">
      <h3>{{ t.task }} · {{ t.library?.name || 'all libraries' }}</h3>
      <p v-if="t.kind === 'overlay'">This schedule is for {{ t.library?.name }} only. Each library has its own.</p>
      <p v-else-if="t.kind === 'sync'">One schedule scans all the libraries you pick here.</p>
      <p v-else-if="t.kind === 'data'">No schedule of its own: overlay checks fetch what is older than this.</p>
      <p v-else-if="t.kind === 'mediux'">The times are fixed.</p>
      <router-link v-if="fullPage" :to="fullPage.to">{{ fullPage.label }}</router-link>
    </div>

    <div class="fields">
      <label v-if="hasEnabled" class="check wide">
        <input v-model="enabled" type="checkbox" />
        <span>{{ t.kind === 'retry' ? 'Retry titles that did not meet their design' : t.kind === 'boxsets' ? 'Rescan every week' : 'Run on a schedule' }}</span>
      </label>

      <template v-if="usesCron">
        <label>Runs
          <select v-model="cron.mode" :disabled="t.kind === 'sync' && !enabled" @change="cronTouched = true; cron.cron = t.schedule.cron || cron.cron">
            <option value="hours">Every few hours</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="cron">Custom (cron)</option>
          </select>
        </label>
        <label v-if="cron.mode === 'hours'">Every
          <select v-model.number="cron.every" :disabled="t.kind === 'sync' && !enabled" @change="cronTouched = true">
            <option v-for="n in everyOptions" :key="n" :value="n">{{ n === 1 ? '1 hour' : `${n} hours` }}</option>
          </select>
        </label>
        <label v-if="cron.mode === 'weekly'">Day
          <select v-model.number="cron.day" :disabled="t.kind === 'sync' && !enabled" @change="cronTouched = true">
            <option v-for="(name, i) in DAYS" :key="name" :value="i">{{ name }}</option>
          </select>
        </label>
        <label v-if="cron.mode === 'daily' || cron.mode === 'weekly'">At
          <input v-model="cron.time" type="time" required :disabled="t.kind === 'sync' && !enabled" @input="cronTouched = true" />
        </label>
        <label v-if="cron.mode === 'cron'">Cron expression
          <input v-model="cron.cron" type="text" placeholder="0 3 * * *" :disabled="t.kind === 'sync' && !enabled" @input="cronTouched = true" />
          <small>Minute, hour, day, month, weekday (0 is Sunday)</small>
        </label>
      </template>

      <label v-if="usesHours">Every (hours)
        <input v-model.number="hours" type="number" min="0.25" step="any" />
      </label>

      <fieldset v-if="t.kind === 'sync'" class="wide" :disabled="!enabled">
        <legend>Libraries</legend>
        <label class="check"><input v-model="allLibraries" type="checkbox" @change="librariesTouched = true" /><span>All libraries</span></label>
        <template v-if="!allLibraries">
          <label v-for="lib in d.libraries" :key="lib.id" class="check">
            <input v-model="chosen" type="checkbox" :value="lib.id" @change="librariesTouched = true" /><span>{{ lib.name }}</span>
          </label>
        </template>
      </fieldset>

      <template v-if="t.kind === 'data'">
        <label>Lists older than (hours)<input v-model.number="listsHours" type="number" min="1" max="720" /></label>
        <label>Ratings older than (days)<input v-model.number="ratingsDays" type="number" min="1" max="90" /></label>
      </template>

      <label v-if="t.kind === 'retry'">Give up after (tries, 0 is never)<input v-model.number="maxAttempts" type="number" min="0" /></label>
      <label v-if="t.kind === 'cleanup'">Remove History older than (days)<input v-model.number="historyDays" type="number" min="1" max="3650" /></label>

      <fieldset v-if="t.kind === 'overlay' && t.can_run" class="wide">
        <legend>Run by hand</legend>
        <div class="run-line">
          <label>What
            <select v-model="scope">
              <option value="all">Everything with overlays</option>
              <option value="posters">Posters only</option>
              <option v-if="d.cardOverlays || d.cards" value="cards">Title cards only</option>
              <option v-if="d.thumbOverlays || d.thumbs" value="thumbs">Thumb art only</option>
            </select>
          </label>
          <UiButton size="sm" :disabled="t.running" @click="emit('run', { scope, checkOnly: true })">Check only, send nothing</UiButton>
          <UiButton size="sm" :disabled="t.running" @click="emit('run', { scope })">Run now</UiButton>
        </div>
      </fieldset>

      <div v-if="t.kind === 'mediux'" class="wide run-line">
        <label class="check"><input v-model="fullCheck" type="checkbox" /><span>Full check</span></label>
        <UiButton size="sm" :disabled="t.running" @click="emit('run', { full: fullCheck })">Run now</UiButton>
      </div>

      <details v-if="t.kind === 'overlay' && hasPlexMember" class="wide">
        <summary>Advanced</summary>
        <label>Plex label
          <input v-model="plexLabel" type="text" placeholder="Simposter-Overlay" />
          <small>Added in Plex to titles whose poster has an overlay. Empty adds no label.</small>
        </label>
      </details>
    </div>

    <p v-if="usesCron && timezone" class="zone">Times are in {{ timezone }}.</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="actions">
      <UiButton size="sm" variant="ghost" @click="emit('close')">{{ t.kind === 'mediux' ? 'Close' : 'Cancel' }}</UiButton>
      <UiButton v-if="t.kind !== 'mediux'" size="sm" variant="primary" type="submit" :busy="saving">Save</UiButton>
    </div>
  </form>
</template>

<style scoped>
.editor { display: flex; flex-direction: column; gap: var(--space-3); padding: var(--space-4); border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent); border-radius: var(--radius-md); background: color-mix(in srgb, var(--accent) 6%, transparent); text-align: left; white-space: normal; }
h3 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
.head p { margin: var(--space-1) 0; font-size: var(--fs-small); color: var(--text-secondary); }
.head a { font-size: var(--fs-small); color: var(--accent); }
.fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: var(--space-3); max-width: 760px; }
.wide { grid-column: 1 / -1; }
label { display: flex; flex-direction: column; gap: var(--space-1); font-size: var(--fs-small); color: var(--text-secondary); min-width: 0; }
label.check { flex-direction: row; align-items: center; gap: var(--space-2); color: var(--text-primary); min-height: 28px; }
input:not([type='checkbox']), select { width: 100%; box-sizing: border-box; min-height: 36px; padding: 6px 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--surface); color: var(--text-primary); font: inherit; font-size: var(--fs-body); }
input:disabled, select:disabled { opacity: 0.5; }
input:focus-visible, select:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
fieldset { margin: 0; padding: 0; border: none; display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); }
legend { padding: 0; margin-bottom: var(--space-1); font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); }
.run-line { display: flex; flex-wrap: wrap; align-items: flex-end; gap: var(--space-2); width: 100%; }
.run-line label:not(.check) { min-width: 200px; }
summary { cursor: pointer; font-size: var(--fs-small); color: var(--text-secondary); margin-bottom: var(--space-2); }
small { font-size: var(--fs-meta); color: var(--text-tertiary); }
.zone { margin: 0; font-size: var(--fs-meta); color: var(--text-tertiary); }
.error { margin: 0; font-size: var(--fs-small); color: var(--danger); }
.actions { display: flex; justify-content: flex-end; gap: var(--space-2); }
</style>
