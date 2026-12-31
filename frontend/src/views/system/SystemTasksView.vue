<script setup lang="ts">
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import TaskEditor from '@/components/system/TaskEditor.vue'
import { describeSchedule, formatTook, formatWhen, type Task } from '@/components/system/schedule'
import { call, runTask, taskName, type RunOptions } from '@/components/system/taskActions'
import { useSettingsStore } from '@/stores/settings'
import { useNotification } from '@/composables/useNotification'

const settings = useSettingsStore()
const { success, error: showError } = useNotification()

const tasks = ref<Task[]>([])
const timezone = ref('')
const loaded = ref(false)
const loadError = ref('')
const filter = ref('')
const open = ref('')
const starting = ref('')
let timer: ReturnType<typeof setTimeout> | null = null
let gone = false

const libraries = computed(() => {
  const found = new Map<string, string>()
  for (const t of tasks.value) if (t.library) found.set(t.library.id, t.library.name)
  return [...found].map(([id, name]) => ({ id, name }))
})
// A library shows its own rows and the ones that cover every library.
const rows = computed(() => tasks.value.filter(t => !filter.value || !t.library || t.library.id === filter.value))
// Overlay checks with nothing to check and boxset rescans, while off and never run, are folded away.
const showIdle = ref(false)
const isIdle = (t: Task) => !t.enabled && !t.running && !t.last_run && (t.kind === 'boxsets' || (t.kind === 'overlay' && !t.can_run))
const idle = computed(() => rows.value.filter(isIdle))
const shownRows = computed(() => showIdle.value ? rows.value : rows.value.filter(t => !isIdle(t)))
const running = computed(() => tasks.value.filter(t => t.running))

async function load() {
  if (timer) clearTimeout(timer)
  try {
    const data = await call('/api/system/tasks', undefined, 'GET')
    tasks.value = data.tasks || []
    timezone.value = data.timezone || ''
    loadError.value = data.failed?.length ? `Couldn't read: ${data.failed.join(', ')}. The log has the details.` : ''
    loaded.value = true
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : "Couldn't load the tasks"
  }
  if (!gone) timer = setTimeout(load, running.value.length ? 3000 : 30000)
}

async function run(t: Task, options: RunOptions = {}) {
  starting.value = t.id
  try {
    if (await runTask(t, options)) {
      success(`${taskName(t)} started`)
      // Let the job report itself before asking.
      setTimeout(load, 800)
    }
  } catch (e) {
    showError(`${taskName(t)}: ${e instanceof Error ? e.message : "couldn't start"}`)
  } finally {
    starting.value = ''
  }
}

async function saved() {
  open.value = ''
  success('Schedule saved')
  await load()
}

const tone = (level?: string) => (level === 'error' ? 'danger' : level === 'warning' ? 'warning' : 'success')
const libraryLabel = (t: Task) => t.library?.name || (['updates', 'tidy'].includes(t.id) ? '' : t.kind === 'sync' ? t.detail || 'All libraries' : 'All libraries')
const detail = (t: Task) => (t.kind === 'sync' ? null : t.detail)

onMounted(async () => {
  if (!settings.loaded.value) await settings.load()
  await load()
})
onBeforeUnmount(() => { gone = true; if (timer) clearTimeout(timer) })
</script>

<template>
  <div class="page">
    <PageHeader title="Tasks" subtitle="What runs, when, and for which library." flush />

    <p v-if="loadError" class="error" role="alert">{{ loadError }}</p>

    <SectionCard>
      <div class="toolbar">
        <label v-if="libraries.length > 1" class="filter">Library
          <select v-model="filter">
            <option value="">All libraries</option>
            <option v-for="l in libraries" :key="l.id" :value="l.id">{{ l.name }}</option>
          </select>
        </label>
        <span class="hint">Press the schedule under "Runs" to change that one row.</span>
        <StatusBadge v-for="t in running" :key="t.id" tone="info" dot>
          Running: {{ taskName(t) }}<template v-if="t.progress"> · {{ t.progress.done.toLocaleString() }} of {{ t.progress.total.toLocaleString() }}</template>
        </StatusBadge>
      </div>

      <table v-if="rows.length">
        <thead>
          <tr><th>Task</th><th>Library</th><th>Runs</th><th>Last run</th><th>Result</th><th>Next</th><th><span class="sr">Actions</span></th></tr>
        </thead>
        <tbody>
          <template v-for="t in shownRows" :key="t.id">
            <tr :class="{ open: open === t.id }">
              <td class="name">
                <strong>{{ t.task }}</strong>
                <small v-if="detail(t)">{{ detail(t) }}</small>
              </td>
              <td class="lib"><StatusBadge v-if="libraryLabel(t)">{{ libraryLabel(t) }}</StatusBadge></td>
              <td data-label="Runs">
                <UiButton v-if="t.editable || t.kind === 'mediux'" size="sm" class="sched" :aria-expanded="open === t.id"
                  :aria-label="`Change schedule of ${taskName(t)}: ${describeSchedule(t)}`" @click="open = open === t.id ? '' : t.id">
                  {{ describeSchedule(t) }}
                </UiButton>
                <span v-else>{{ describeSchedule(t) }}</span>
              </td>
              <td data-label="Last run" :class="{ none: !t.last_run }">
                {{ formatWhen(t.last_run) }}<small v-if="t.took_seconds !== null"> took {{ formatTook(t.took_seconds) }}</small>
              </td>
              <td data-label="Result" :class="{ none: !t.result && !t.running }">
                <template v-if="t.running">
                  <StatusBadge tone="info">Running</StatusBadge>
                  <progress v-if="t.progress" :value="t.progress.done" :max="t.progress.total" :aria-label="`${taskName(t)} progress`"></progress>
                </template>
                <span v-else-if="t.result" class="result" :class="tone(t.result.level)">{{ t.result.text }}</span>
              </td>
              <td data-label="Next" :class="{ none: !t.next_run }">{{ formatWhen(t.next_run) }}</td>
              <td class="act">
                <UiButton v-if="t.can_run" size="sm" :busy="starting === t.id" :disabled="t.running" :aria-label="`Run now: ${taskName(t)}`" @click="run(t)">Run now</UiButton>
                <router-link v-else-if="t.link" :to="t.link">Open</router-link>
              </td>
            </tr>
            <tr v-if="open === t.id" class="edit-row">
              <td colspan="7"><TaskEditor :task="t" :timezone="timezone" @saved="saved" @close="open = ''" @run="o => run(t, o)" /></td>
            </tr>
          </template>
        </tbody>
      </table>
      <EmptyState v-else-if="loaded" title="No tasks" message="Tasks show here once a media server is set up." />
      <LoadingBlock v-else label="Loading tasks" />
      <p v-if="idle.length" class="idle">
        {{ idle.length }} {{ idle.length === 1 ? 'task that is' : 'tasks that are' }} off and never ran.
        <UiButton size="sm" variant="ghost" :aria-expanded="showIdle" @click="showIdle = !showIdle">{{ showIdle ? 'Hide' : 'Show' }}</UiButton>
      </p>
    </SectionCard>
  </div>
</template>

<style scoped>
.idle { margin: var(--space-3) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.page { display: flex; flex-direction: column; gap: var(--space-4); }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-4); margin-bottom: var(--space-3); }
.filter { display: flex; align-items: center; gap: var(--space-2); font-size: var(--fs-small); color: var(--text-secondary); }
.filter select { min-height: 32px; padding: 4px 8px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--surface); color: var(--text-primary); font: inherit; }
.filter select:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.hint { font-size: var(--fs-small); color: var(--text-tertiary); margin: 0; }
.error { margin: 0; color: var(--danger); font-size: var(--fs-small); }
table { width: 100%; border-collapse: collapse; font-size: var(--fs-small); }
th { padding: var(--space-2); text-align: left; font-size: var(--fs-meta); font-weight: 500; color: var(--text-tertiary); border-bottom: 1px solid var(--border); }
td { padding: var(--space-3) var(--space-2); border-bottom: 1px solid var(--border); color: var(--text-primary); vertical-align: middle; }
tr.open td { border-bottom: none; }
.name strong { display: block; font-weight: 500; }
small { color: var(--text-tertiary); font-size: var(--fs-meta); }
.name small { display: block; overflow-wrap: anywhere; }
.result { display: block; max-width: 36ch; color: var(--text-secondary); overflow-wrap: anywhere; }
.result.warning { color: var(--warning); }
.result.danger { color: var(--danger); }
progress { display: block; width: 120px; margin-top: var(--space-1); accent-color: var(--accent); }
.act { text-align: right; }
.act a { color: var(--accent); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }

/* Cards on phones and narrow windows. */
@media (max-width: 1100px) {
  table, tbody, tr, td { display: block; }
  thead { display: none; }
  tr { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); padding: var(--space-3) 0; border-bottom: 1px solid var(--border); }
  td { padding: 0; border: none; }
  .name { flex: 1 1 60%; min-width: 0; }
  .lib { margin-left: auto; max-width: 100%; }
  .lib :deep(.ui-badge) { white-space: normal; }
  td[data-label] { flex: 1 1 100%; display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
  td[data-label]::before { content: attr(data-label); width: 70px; flex-shrink: 0; font-size: var(--fs-meta); color: var(--text-tertiary); }
  td.none { display: none; }
  .result { max-width: none; flex: 1; min-width: 0; }
  /* Schedule and Run now share a line; what happened last goes under it. */
  td[data-label] { order: 3; }
  td[data-label='Runs'] { order: 1; flex: 1 1 55%; min-width: 0; }
  .sched { white-space: normal; text-align: left; height: auto; min-height: 30px; }
  .act { order: 2; flex: 0 0 auto; }
  .edit-row .act, .edit-row td { order: 0; }
  .act:empty { display: none; }
  tr.open { border-bottom: none; padding-bottom: var(--space-2); }
  .edit-row td { flex: 1 1 100%; min-width: 0; }
}
</style>
