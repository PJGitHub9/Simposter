<script setup lang="ts">
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { ref, computed, reactive, watch, onBeforeUnmount } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore, DEFAULT_CLEANUP_CATEGORIES } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { confirmDialog } from '@/composables/useConfirm'
import { useNotification } from '@/composables/useNotification'

type ScanCategory = {
  id: string
  label: string
  description: string
  kind: 'files' | 'rows'
  count: number
  bytes: number
}

type ScanResult = {
  scanned_at: number
  history_days: number
  categories: ScanCategory[]
  total_bytes: number
  total_bytes_human: string
  stale_cache_warning: string | null
}

type TrashBatch = {
  batch_id: string
  created_at: number
  categories: string[]
  bytes: number
  bytes_human: string
}

// Same 8 category ids backend/api/cleanup.py's scan reports -- kept as a small
// static catalog here since the schedule checklist needs to be selectable even
// before the user has ever run a manual scan (which is the only other place
// these labels/descriptions exist, sourced live from the backend).
const CATEGORY_CATALOG = computed(() => [
  { id: 'poster_cache', label: 'Orphaned poster cache' },
  { id: 'logo_cache', label: 'Orphaned logo cache' },
  { id: 'backdrop_cache', label: 'Orphaned backdrop cache' },
  { id: 'square_art_cache', label: 'Orphaned square art cache' },
  { id: 'overlay_effect_cache', label: 'Orphaned overlay effect cache' },
  { id: 'uploaded_files', label: 'Unused uploaded images' },
  { id: 'overlay_assets', label: 'Unused overlay badge assets' },
  { id: 'gone_records', label: 'Records of removed titles' },
  { id: 'poster_history', label: 'Old History entries' },
  { id: 'poster_api_renders', label: `Poster API renders not served in ${settingsStore.posterApi.value.retentionDays} days` },
  { id: 'clean_base', label: 'Clean base posters' },
  { id: 'title_card_base', label: 'Leftover title card bases' },
  { id: 'poster_renders', label: 'Orphaned resend copies' },
  { id: 'drift_sent', label: 'Orphaned sent logo/backdrop copies' },
  { id: 'history_thumbnails', label: 'Orphaned History thumbnails' },
])

// Every prop is optional: without the schedule props the component loads and
// saves the cleanup schedule itself, so another page can use it as <CleanupTab />.
const props = withDefaults(defineProps<{
  scheduleEnabled?: boolean
  scheduleCronExpression?: string
  scheduleCategories?: string[]
  scheduleHistoryDays?: number
  unsavedChanges?: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
}>(), { scheduleEnabled: undefined, scheduleCronExpression: undefined, scheduleCategories: undefined,
  scheduleHistoryDays: undefined, unsavedChanges: false, changed: undefined })

const emit = defineEmits<{
  'update:scheduleEnabled': [value: boolean]
  'update:scheduleCronExpression': [value: string]
  'update:scheduleCategories': [value: string[]]
  'update:scheduleHistoryDays': [value: number]
  save: []
}>()

const settingsStore = useSettingsStore()
const standalone = props.scheduleEnabled === undefined
type Schedule = { enabled: boolean; cron: string; categories: string[]; days: number }
const own = ref<Schedule>({ enabled: false, cron: '0 3 * * 0', categories: [...DEFAULT_CLEANUP_CATEGORIES], days: 180 })
const ownSaved = ref('')
const ownError = ref('')
function fromStore() {
  const sc = settingsStore.scheduler.value
  own.value = {
    enabled: sc.cleanupEnabled ?? false,
    cron: sc.cleanupCronExpression ?? '0 3 * * 0',
    categories: [...(sc.cleanupCategories ?? DEFAULT_CLEANUP_CATEGORIES)],
    days: sc.cleanupHistoryDays ?? 180,
  }
  ownSaved.value = JSON.stringify(own.value)
}
const dirty = computed(() => standalone ? !!ownSaved.value && JSON.stringify(own.value) !== ownSaved.value : props.unsavedChanges)

const categories = computed(() => standalone ? own.value.categories : props.scheduleCategories || [])
const localScheduleEnabled = computed({
  get: () => standalone ? own.value.enabled : !!props.scheduleEnabled,
  set: (val) => { if (standalone) own.value.enabled = val; else emit('update:scheduleEnabled', val) }
})
const localScheduleCronExpression = computed({
  get: () => standalone ? own.value.cron : props.scheduleCronExpression || '',
  set: (val) => { if (standalone) own.value.cron = val; else emit('update:scheduleCronExpression', val) }
})
const localScheduleHistoryDays = computed({
  get: () => standalone ? own.value.days : props.scheduleHistoryDays ?? 180,
  set: (val) => { if (standalone) own.value.days = val; else emit('update:scheduleHistoryDays', val) }
})

async function saveSchedule() {
  if (!standalone) { emit('save'); return }
  ownError.value = ''
  const next = { ...own.value }
  if (!Number.isInteger(Number(next.days)) || Number(next.days) < 1) {
    ownError.value = 'Not saved: cleanup history must be at least 1 day.'
    return
  }
  // Start from what is saved now, so nothing else is overwritten.
  await settingsStore.load()
  if (settingsStore.error.value) { ownError.value = `Not saved: ${settingsStore.error.value}`; return }
  settingsStore.scheduler.value = {
    ...settingsStore.scheduler.value,
    cleanupEnabled: next.enabled, cleanupCronExpression: next.cron,
    cleanupCategories: next.categories, cleanupHistoryDays: next.days,
  }
  await settingsStore.save()
  if (settingsStore.error.value) { ownError.value = `Not saved: ${settingsStore.error.value}`; return }
  fromStore()
  await loadScheduleStatus()
}

function isScheduleCategorySelected(id: string): boolean {
  return categories.value.includes(id)
}

function toggleScheduleCategory(id: string) {
  const next = new Set(categories.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  if (standalone) own.value.categories = Array.from(next)
  else emit('update:scheduleCategories', Array.from(next))
}

function formatNextRun(iso: string): string {
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return iso
  }
}

const apiBase = getApiBase()
const { error: showError } = useNotification()

function humanBytes(n: number): string {
  if (n < 1024) return `${n} B`
  const units = ['KB', 'MB', 'GB']
  let size = n / 1024
  for (const unit of units) {
    if (size < 1024 || unit === 'GB') return `${size.toFixed(1)} ${unit}`
    size /= 1024
  }
  return `${size.toFixed(1)} GB`
}

// --- Scan / Clean ------------------------------------------------------------

const historyDays = ref(180)
const scanning = ref(false)
const scanResult = ref<ScanResult | null>(null)
const scanError = ref<string | null>(null)
const selectedCategories = ref<Set<string>>(new Set())
const cleaning = ref(false)
const cleanMessage = ref<string | null>(null)
const cleanError = ref<string | null>(null)

const selectedTotalBytes = computed(() => {
  if (!scanResult.value) return 0
  return scanResult.value.categories
    .filter((c) => selectedCategories.value.has(c.id))
    .reduce((sum, c) => sum + c.bytes, 0)
})

function toggleCategory(id: string) {
  const next = new Set(selectedCategories.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedCategories.value = next
}

function selectAll() {
  if (!scanResult.value) return
  selectedCategories.value = new Set(scanResult.value.categories.filter((c) => c.count > 0).map((c) => c.id))
}

function selectNone() {
  selectedCategories.value = new Set()
}

async function runScan() {
  scanning.value = true
  scanError.value = null
  cleanMessage.value = null
  try {
    const res = await fetch(`${apiBase}/api/cleanup/scan?history_days=${historyDays.value}`)
    if (!res.ok) throw new Error(await res.text())
    scanResult.value = await res.json()
    selectedCategories.value = new Set()
  } catch (e: any) {
    scanError.value = e.message || 'Failed to scan for cleanup candidates.'
  } finally {
    scanning.value = false
  }
}

async function runClean() {
  if (selectedCategories.value.size === 0) return
  // Read before the dialog: clean exactly what the user agreed to.
  const categories = Array.from(selectedCategories.value)
  const days = historyDays.value
  if (!(await confirmDialog({
    title: 'Move to the cleanup trash?',
    message: `${categories.length} selected categories will be moved to the cleanup trash. Nothing is permanently deleted -- you can restore from the Trash section below.`,
    confirmLabel: 'Move to trash',
    danger: true,
  }))) return
  cleaning.value = true
  cleanError.value = null
  cleanMessage.value = null
  try {
    const res = await fetch(`${apiBase}/api/cleanup/clean`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ categories, history_days: days }),
    })
    if (!res.ok) throw new Error(await res.text())
    const data = await res.json()
    cleanMessage.value = `Moved ${data.moved_files} file(s) and removed ${data.deleted_rows} row(s) to the cleanup trash.`
    scanResult.value = null
    selectedCategories.value = new Set()
    await loadTrash()
  } catch (e: any) {
    cleanError.value = e.message || 'Failed to run cleanup.'
  } finally {
    cleaning.value = false
  }
}

// --- Trash ---------------------------------------------------------------

const trashBatches = ref<TrashBatch[]>([])
const loadingTrash = ref(false)
const trashActionBusy = ref<Set<string>>(new Set())

async function loadTrash() {
  loadingTrash.value = true
  try {
    const res = await fetch(`${apiBase}/api/cleanup/trash`)
    if (res.ok) {
      const data = await res.json()
      trashBatches.value = data.batches || []
    }
  } catch {
    /* non-critical */
  } finally {
    loadingTrash.value = false
  }
}

async function restoreBatch(batchId: string) {
  if (trashActionBusy.value.has(batchId)) return
  trashActionBusy.value = new Set(trashActionBusy.value).add(batchId)
  try {
    const res = await fetch(`${apiBase}/api/cleanup/trash/restore`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ batch_id: batchId }),
    })
    if (res.ok) await loadTrash()
  } catch {
    /* ignore */
  } finally {
    const next = new Set(trashActionBusy.value)
    next.delete(batchId)
    trashActionBusy.value = next
  }
}

async function emptyBatch(batchId: string) {
  if (trashActionBusy.value.has(batchId)) return
  if (!(await confirmDialog({
    title: 'Delete this trash batch?',
    message: 'The batch is permanently deleted.',
    confirmLabel: 'Delete',
    danger: true,
    impact: { undoable: false },
  }))) return
  trashActionBusy.value = new Set(trashActionBusy.value).add(batchId)
  try {
    const res = await fetch(`${apiBase}/api/cleanup/trash/empty`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ batch_id: batchId }),
    })
    if (res.ok) await loadTrash()
  } catch {
    /* ignore */
  } finally {
    const next = new Set(trashActionBusy.value)
    next.delete(batchId)
    trashActionBusy.value = next
  }
}

async function emptyAllTrash() {
  if (!(await confirmDialog({
    title: 'Empty the cleanup trash?',
    message: 'Everything in the cleanup trash is permanently deleted.',
    confirmLabel: 'Delete all',
    danger: true,
    impact: { undoable: false },
  }))) return
  try {
    const res = await fetch(`${apiBase}/api/cleanup/trash/empty-all`, { method: 'POST' })
    if (res.ok) await loadTrash()
  } catch {
    /* ignore */
  }
}

loadTrash()

// --- Scheduled cleanup status ------------------------------------------------

const scheduleNextRun = ref<string | null>(null)

async function loadScheduleStatus() {
  try {
    const res = await fetch(`${apiBase}/api/cleanup/schedule`)
    if (res.ok) {
      const data = await res.json()
      scheduleNextRun.value = data.next_run_time || null
    }
  } catch {
    /* non-critical */
  }
}

loadScheduleStatus()
if (standalone) void settingsStore.load().then(fromStore)

// --- Media server maintenance ----------------------------------------------
// One subsection per configured server, titled with its own name: Plex servers
// get Plex's three maintenance operations, Jellyfin/Emby servers get their
// built-in cleanup tasks (whichever of the supported ones that server reports).

type PlexActionState = 'idle' | 'running' | 'done' | 'error'
type MaintServer = { id: string; type: 'plex' | 'jellyfin' | 'emby'; label: string }
type MaintTask = {
  key: string
  name: string
  description: string
  state: string
  progress?: number | null
  last_run_end?: string | null
  last_run_status?: string | null
}


const maintenanceServers = computed((): MaintServer[] => {
  const servers = settingsStore.mediaServers.value
  const out: MaintServer[] = []
  if (settingsStore.plexActive.value) out.push({ id: 'plex-1', type: 'plex', label: mediaServerLabel('plex-1', servers) })
  for (const type of ['plex', 'jellyfin', 'emby'] as const) {
    for (const s of servers) {
      if (s.type !== type || s.id === 'plex-1' || s.enabled === false || !s.url) continue
      out.push({ id: s.id, type, label: mediaServerLabel(s.id, servers) })
    }
  }
  return out
})

// Plex actions -- state keyed "serverId:action" (a string key, not a ref
// passed from the template, which Vue would hand over already unwrapped).
const plexActionState = reactive<Record<string, PlexActionState>>({})
const PLEX_ACTIONS = [
  { key: 'empty-trash', label: 'Empty Trash', doneLabel: 'Done', confirm: 'Empties trash for every library section.', danger: true,
    title: 'Empty Trash', text: "Titles you removed from Plex, in every library." },
  { key: 'clean-bundles', label: 'Clean Bundles', doneLabel: 'Started', confirm: 'Starts Clean Bundles.', danger: true,
    title: 'Clean Bundles', text: 'Metadata Plex kept for titles no longer in any library.' },
  { key: 'optimize-db', label: 'Optimize Database', doneLabel: 'Started', confirm: 'Starts Optimize Database.', danger: false,
    title: 'Optimize Database', text: "Tidies Plex's own database." },
]

function plexState(serverId: string, action: string): PlexActionState {
  return plexActionState[`${serverId}:${action}`] || 'idle'
}

async function runPlexAction(server: MaintServer, action: (typeof PLEX_ACTIONS)[number]) {
  if (!(await confirmDialog({
    title: `${action.label}?`,
    message: action.confirm,
    confirmLabel: action.label,
    danger: action.danger,
    impact: { servers: [server.label] },
  }))) return
  const key = `${server.id}:${action.key}`
  plexActionState[key] = 'running'
  try {
    const res = await fetch(`${apiBase}/api/cleanup/plex/${action.key}?server_id=${encodeURIComponent(server.id)}`, { method: 'POST' })
    plexActionState[key] = res.ok ? 'done' : 'error'
  } catch {
    plexActionState[key] = 'error'
  } finally {
    setTimeout(() => { plexActionState[key] = 'idle' }, 3000)
  }
}

// Jellyfin/Emby tasks
const serverTasks = reactive<Record<string, { loading: boolean; error: string; tasks: MaintTask[] }>>({})
const taskStarting = reactive<Record<string, boolean>>({})
let taskPollTimer: ReturnType<typeof setTimeout> | null = null

async function loadServerTasks(serverId: string, quiet = false) {
  // Re-read through the reactive object after creating the entry -- the
  // assignment expression returns the plain object, and mutating that one
  // wouldn't trigger a re-render (the page got stuck on "Loading tasks...").
  if (!serverTasks[serverId]) serverTasks[serverId] = { loading: false, error: '', tasks: [] }
  const entry = serverTasks[serverId]!
  if (!quiet) entry.loading = true
  try {
    const res = await fetch(`${apiBase}/api/cleanup/media-server/${encodeURIComponent(serverId)}/tasks`)
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error(body?.detail || `Couldn't load tasks (${res.status})`)
    }
    entry.tasks = (await res.json()).tasks || []
    entry.error = ''
  } catch (e) {
    entry.error = e instanceof Error ? e.message : "Couldn't load tasks"
  } finally {
    entry.loading = false
  }
}

function anyTaskRunning(): boolean {
  return Object.values(serverTasks).some(e => e.tasks.some(t => t.state !== 'Idle'))
}

// While anything is running, refresh every few seconds so progress and the
// final result show up without a manual reload.
function scheduleTaskPoll() {
  if (taskPollTimer) clearTimeout(taskPollTimer)
  taskPollTimer = setTimeout(async () => {
    taskPollTimer = null
    const ids = maintenanceServers.value.filter(s => s.type !== 'plex').map(s => s.id)
    await Promise.all(ids.map(id => loadServerTasks(id, true)))
    if (anyTaskRunning()) scheduleTaskPoll()
  }, 3000)
}

async function runServerTask(server: MaintServer, task: MaintTask) {
  if (!(await confirmDialog({
    title: `Run "${task.name}" now?`,
    confirmLabel: 'Run',
    impact: { servers: [server.label] },
  }))) return
  const key = `${server.id}:${task.key}`
  taskStarting[key] = true
  try {
    const res = await fetch(`${apiBase}/api/cleanup/media-server/${encodeURIComponent(server.id)}/tasks/${encodeURIComponent(task.key)}/run`, { method: 'POST' })
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      showError(body?.detail || `Couldn't start "${task.name}"`)
    }
  } catch {
    showError(`Couldn't start "${task.name}"`)
  } finally {
    taskStarting[key] = false
  }
  await loadServerTasks(server.id, true)
  scheduleTaskPoll()
}

function taskLastRun(task: MaintTask): string {
  if (!task.last_run_end) return 'Never run'
  const when = new Date(task.last_run_end)
  const label = isNaN(when.getTime()) ? task.last_run_end : when.toLocaleString()
  return `Last run ${label}${task.last_run_status ? ` — ${task.last_run_status}` : ''}`
}

function taskButtonLabel(serverId: string, task: MaintTask): string {
  if (taskStarting[`${serverId}:${task.key}`]) return 'Starting...'
  if (task.state === 'Running') return task.progress != null ? `Running ${Math.round(task.progress)}%` : 'Running...'
  if (task.state === 'Cancelling') return 'Cancelling...'
  return 'Run Now'
}

// Fetch each Jellyfin/Emby server's tasks as soon as it shows up in the list.
// Not just on mount: the settings (and so the server list) may still be
// loading when this tab first renders.
watch(
  () => maintenanceServers.value.filter(s => s.type !== 'plex').map(s => s.id),
  (ids) => {
    for (const id of ids) if (!serverTasks[id]) loadServerTasks(id)
  },
  { immediate: true }
)
onBeforeUnmount(() => {
  if (taskPollTimer) clearTimeout(taskPollTimer)
})

// --- Simposter's own SQLite database (distinct from Plex's Optimize Database
// above, which only ever touches Plex's own server-side DB) ------------------

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

const dbStats = ref<{ file_size_bytes: number; reclaimable_bytes: number } | null>(null)
const dbVacuumState = ref<PlexActionState>('idle')
const dbVacuumResult = ref<string | null>(null)

async function loadDbStats() {
  try {
    const res = await fetch(`${apiBase}/api/cleanup/database/stats`)
    if (res.ok) dbStats.value = await res.json()
  } catch {
    /* non-critical */
  }
}

loadDbStats()

async function runDbVacuum() {
  if (!dbStats.value) return
  const reclaimable = formatBytes(dbStats.value.reclaimable_bytes)
  if (!(await confirmDialog({
    title: "Compact Simposter's database?",
    message: `This reclaims roughly ${reclaimable} of unused space by rewriting the file -- safe and reversible only in the sense that no data is lost, just the file is rewritten.`,
    confirmLabel: 'Compact',
  }))) return
  dbVacuumState.value = 'running'
  dbVacuumResult.value = null
  try {
    const res = await fetch(`${apiBase}/api/cleanup/database/vacuum`, { method: 'POST' })
    if (res.ok) {
      const data = await res.json()
      dbVacuumResult.value = `Reclaimed ${formatBytes(data.bytes_reclaimed)} (${formatBytes(data.bytes_before)} → ${formatBytes(data.bytes_after)})`
      dbVacuumState.value = 'done'
      await loadDbStats()
    } else {
      dbVacuumState.value = 'error'
    }
  } catch {
    dbVacuumState.value = 'error'
  } finally {
    setTimeout(() => { dbVacuumState.value = 'idle' }, 5000)
  }
}
</script>

<template>
  <div class="tab-content">
    <h2>Cleanup</h2>

    <div class="section">
      <h3>Clean up Simposter's files</h3>
      <p class="section-description">Finds cached images, uploads and old History that nothing uses any more. They go to the trash below first.</p>

      <div class="scan-controls">
        <label class="days-input">
          History older than
          <input type="number" v-model.number="historyDays" min="1" max="3650" />
          days
        </label>
        <button @click="runScan" :disabled="scanning" class="secondary">
          {{ scanning ? 'Looking...' : 'Find files to clean' }}
        </button>
      </div>

      <p v-if="scanError" class="error-text">{{ scanError }}</p>
      <p v-if="cleanMessage" class="success-text">{{ cleanMessage }}</p>
      <p v-if="cleanError" class="error-text">{{ cleanError }}</p>

      <div v-if="scanResult" class="scan-report">
        <p v-if="scanResult.stale_cache_warning" class="note">⚠️ {{ scanResult.stale_cache_warning }}</p>

        <div class="category-header">
          <span>{{ scanResult.total_bytes_human }} reclaimable across all categories</span>
          <div class="select-links">
            <button class="link-btn" @click="selectAll">Select All</button>
            <button class="link-btn" @click="selectNone">Select None</button>
          </div>
        </div>

        <div class="category-list">
          <label
            v-for="cat in scanResult.categories"
            :key="cat.id"
            class="category-item"
            :class="{ disabled: cat.count === 0 }"
          >
            <input
              type="checkbox"
              :checked="selectedCategories.has(cat.id)"
              :disabled="cat.count === 0"
              @change="toggleCategory(cat.id)"
            />
            <div class="category-info">
              <strong>{{ cat.label }}</strong>
              <p>{{ cat.description }}</p>
            </div>
            <div class="category-stats">
              <span class="count">{{ cat.count }}</span>
              <span class="size" v-if="cat.kind === 'files'">{{ humanBytes(cat.bytes) }}</span>
            </div>
          </label>
        </div>

        <div class="clean-actions">
          <span v-if="selectedCategories.size > 0" class="selected-summary">
            {{ selectedCategories.size }} categories selected ({{ humanBytes(selectedTotalBytes) }})
          </span>
          <button
            @click="runClean"
            :disabled="cleaning || selectedCategories.size === 0"
            class="primary"
          >
            {{ cleaning ? 'Cleaning...' : 'Clean Selected' }}
          </button>
        </div>
      </div>
    </div>

    <div class="section">
      <h3>Trash</h3>
      <p class="section-description">Nothing is deleted until you empty it.</p>

      <LoadingBlock v-if="loadingTrash" label="Loading the trash" :count="1" />
      <div v-else-if="trashBatches.length === 0" class="state-msg">Trash is empty.</div>
      <template v-else>
        <div class="trash-list">
          <div v-for="batch in trashBatches" :key="batch.batch_id" class="trash-item">
            <div class="trash-info">
              <strong>{{ new Date(batch.created_at * 1000).toLocaleString() }}</strong>
              <p>{{ batch.categories.join(', ') }} &mdash; {{ batch.bytes_human }}</p>
            </div>
            <div class="trash-actions">
              <button
                @click="restoreBatch(batch.batch_id)"
                :disabled="trashActionBusy.has(batch.batch_id)"
                class="secondary"
              >
                Restore
              </button>
              <button
                @click="emptyBatch(batch.batch_id)"
                :disabled="trashActionBusy.has(batch.batch_id)"
                class="danger"
              >
                Empty
              </button>
            </div>
          </div>
        </div>
        <div class="actions">
          <button @click="emptyAllTrash" class="danger">Empty All Trash</button>
        </div>
      </template>
    </div>

    <div :class="['section', { 'section-unsaved': changed?.cleanupSchedule }]">
      <h3>Scheduled cleanup</h3>
      <p class="section-description"><router-link to="/system/tasks">Schedules are in System &gt; Tasks</router-link></p>
      <p class="section-description">Runs the scan on a schedule and moves what it finds to the trash. It never empties the trash.</p>

      <label class="checkbox-label">
        <input type="checkbox" v-model="localScheduleEnabled" />
        <span>Enable scheduled cleanup</span>
      </label>

      <div v-if="localScheduleEnabled" class="schedule-config settings-sub">
        <div class="cron-input-inline">
          <label>
            <span class="label-text">Cron expression</span>
            <input v-model="localScheduleCronExpression" type="text" placeholder="0 3 * * 0" />
            <span class="help-text">"0 3 * * 0" is Sundays at 3 AM.</span>
          </label>
          <label class="days-input">
            History older than
            <input type="number" v-model.number="localScheduleHistoryDays" min="1" max="3650" />
            days
          </label>
        </div>

        <div class="schedule-categories">
          <span class="label-text">Categories to include</span>
          <div class="category-checkboxes">
            <label v-for="cat in CATEGORY_CATALOG" :key="cat.id" class="checkbox-label">
              <input
                type="checkbox"
                :checked="isScheduleCategorySelected(cat.id)"
                @change="toggleScheduleCategory(cat.id)"
              />
              <span>{{ cat.label }}</span>
            </label>
          </div>
        </div>

        <div v-if="scheduleNextRun" class="next-run">
          <strong>Next Run:</strong> {{ formatNextRun(scheduleNextRun) }}
        </div>
      </div>

      <div class="actions">
        <button @click="saveSchedule" class="primary" :disabled="!dirty">
          {{ dirty ? 'Save schedule' : 'No changes' }}
        </button>
        <span v-if="ownError" role="alert">{{ ownError }}</span>
      </div>
    </div>

    <div class="section">

      <div class="preset-actions">
        <div class="preset-action-item">
          <div class="preset-info">
            <strong>Compact Simposter's database</strong>
            <p v-if="dbStats">
              Reclaims space left by old changes. Size now: {{ formatBytes(dbStats.file_size_bytes) }}
              <span v-if="dbStats.reclaimable_bytes > 0"> ({{ formatBytes(dbStats.reclaimable_bytes) }} reclaimable)</span>
            </p>
            <p v-if="dbVacuumResult" class="note">{{ dbVacuumResult }}</p>
          </div>
          <button
            @click="runDbVacuum"
            :disabled="dbVacuumState === 'running' || !dbStats"
            class="secondary"
          >
            {{ dbVacuumState === 'running' ? 'Compacting...' : dbVacuumState === 'done' ? 'Done' : dbVacuumState === 'error' ? 'Failed' : 'Compact Database' }}
          </button>
        </div>
      </div>
    </div>

    <div class="section">
      <h3>Media server maintenance</h3>
      <p class="section-description">Run a server's own maintenance now instead of waiting for its schedule.</p>

      <p v-if="maintenanceServers.length === 0" class="note">
        No media server is connected yet. Add one in Settings, Connections.
      </p>

      <details v-for="server in maintenanceServers" :key="server.id" class="fold server-maint">
        <summary>
          <span class="fold-name">{{ server.label }}</span>
          <span class="fold-what"><span class="server-type-pill" :class="server.type">{{ server.type }}</span></span>
        </summary>
        <div class="fold-body">

        <!-- Plex -->
        <div v-if="server.type === 'plex'" class="preset-actions">
          <div v-for="action in PLEX_ACTIONS" :key="action.key" class="preset-action-item">
            <div class="preset-info">
              <strong>{{ action.title }}</strong>
              <p>{{ action.text }}</p>
            </div>
            <button
              @click="runPlexAction(server, action)"
              :disabled="plexState(server.id, action.key) === 'running'"
              class="secondary"
            >
              {{ plexState(server.id, action.key) === 'running' ? 'Running...'
                : plexState(server.id, action.key) === 'done' ? action.doneLabel
                : plexState(server.id, action.key) === 'error' ? 'Failed' : action.label }}
            </button>
          </div>
        </div>

        <!-- Jellyfin / Emby -->
        <template v-else>
          <p v-if="!serverTasks[server.id] || serverTasks[server.id]?.loading" class="note">Loading tasks...</p>
          <p v-else-if="serverTasks[server.id]?.error" class="note error-note">{{ serverTasks[server.id]?.error }}</p>
          <p v-else-if="!serverTasks[server.id]?.tasks.length" class="note">
            This server doesn't report any of the supported maintenance tasks.
          </p>
          <div v-else class="preset-actions">
            <div v-for="task in serverTasks[server.id]?.tasks || []" :key="task.key" class="preset-action-item">
              <div class="preset-info">
                <strong>{{ task.name }}</strong>
                <p>{{ task.description }}</p>
                <p class="task-last-run">{{ taskLastRun(task) }}</p>
              </div>
              <button
                @click="runServerTask(server, task)"
                :disabled="task.state !== 'Idle' || !!taskStarting[`${server.id}:${task.key}`]"
                class="secondary"
              >
                {{ taskButtonLabel(server.id, task) }}
              </button>
            </div>
          </div>
        </template>
        </div>
      </details>
    </div>

  </div>
</template>

<style scoped>
.section-description a { color: var(--accent); }
.tab-content {
  padding: 20px;
  max-width: 1600px;
}

h2 {
  margin-top: 0;
  margin-bottom: 24px;
  color: var(--text-primary);
  font-size: var(--fs-page);
}

h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
}

.section-description {
  color: var(--text-muted);
  font-size: var(--fs-body);
  margin-bottom: 20px;
  line-height: 1.5;
}

.section-description:last-child {
  margin-bottom: 0;
}

.coming-soon {
  opacity: 0.85;
}

.coming-soon h3 {
  display: flex;
  align-items: center;
  gap: 10px;
}

.badge {
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(255, 193, 7, 0.12);
  color: #ffc107;
  border: 1px solid rgba(255, 193, 7, 0.35);
}

.scan-controls {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.days-input {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-small);
  color: var(--text-muted);
}

.days-input input {
  width: 70px;
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  margin-bottom: 12px;
}

.checkbox-label input[type="checkbox"] {
  width: auto;
  cursor: pointer;
}

.checkbox-label span {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.schedule-config {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 4px;
}

.cron-input-inline {
  display: flex;
  align-items: flex-end;
  gap: 20px;
  flex-wrap: wrap;
}

.cron-input-inline label {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cron-input-inline input[type="text"] {
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  min-width: 160px;
}

.label-text {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.help-text {
  font-size: var(--fs-caption);
  color: var(--text-muted);
}

.schedule-categories {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.category-checkboxes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}

.category-checkboxes .checkbox-label {
  margin-bottom: 0;
}

.next-run {
  padding: 14px;
  background: rgba(61, 214, 183, 0.05);
  border: 1px solid rgba(61, 214, 183, 0.2);
  border-radius: 8px;
  font-size: var(--fs-body);
  color: var(--text-secondary);
}

.next-run strong {
  color: var(--accent);
}

.error-text {
  color: #f05d7b;
  font-size: var(--fs-small);
  margin-top: 12px;
}

.success-text {
  color: #3dd6b7;
  font-size: var(--fs-small);
  margin-top: 12px;
}

.note {
  margin-top: 16px;
  padding: 12px;
  background: rgba(255, 200, 0, 0.1);
  border: 1px solid rgba(255, 200, 0, 0.3);
  border-radius: 8px;
  font-size: var(--fs-small);
  color: var(--text-muted);
  line-height: 1.6;
}

.scan-report {
  margin-top: 20px;
}

.category-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--fs-small);
  color: var(--text-muted);
  margin-bottom: 10px;
}

.select-links {
  display: flex;
  gap: 10px;
}

.link-btn {
  background: none;
  border: none;
  color: var(--accent);
  font-size: var(--fs-meta);
  cursor: pointer;
  padding: 0;
}

.category-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.category-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
  cursor: pointer;
}

.category-item.disabled {
  opacity: 0.5;
  cursor: default;
}

.category-info {
  flex: 1;
  min-width: 0;
}

.category-info strong {
  display: block;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.category-info p {
  margin: 2px 0 0;
  color: var(--text-muted);
  font-size: var(--fs-meta);
}

.category-stats {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  flex-shrink: 0;
}

.category-stats .count {
  font-weight: 600;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.category-stats .size {
  font-size: var(--fs-meta);
  color: var(--text-muted);
}

.clean-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}

.selected-summary {
  font-size: var(--fs-small);
  color: var(--text-muted);
}

.state-msg {
  padding: 14px;
  color: var(--text-muted);
  font-size: var(--fs-body);
}

.trash-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.trash-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.trash-info strong {
  display: block;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.trash-info p {
  margin: 2px 0 0;
  color: var(--text-muted);
  font-size: var(--fs-meta);
}

.trash-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.preset-actions {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.preset-action-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.preset-info {
  flex: 1;
}

.preset-info strong {
  display: block;
  color: var(--text-primary);
  font-size: var(--fs-body);
  margin-bottom: 4px;
}

.preset-info p {
  color: var(--text-muted);
  font-size: var(--fs-small);
  margin: 0;
}

.actions {
  display: flex;
  gap: 12px;
  padding-top: 16px;
}

button {
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}

button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
  border-color: var(--accent);
}

button.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
}

button.primary:hover:not(:disabled) {
  opacity: 0.9;
}

button.secondary {
  background: rgba(255, 255, 255, 0.06);
}

button.danger {
  background: rgba(240, 93, 123, 0.12);
  border-color: rgba(240, 93, 123, 0.4);
  color: #f05d7b;
}

button.danger:hover:not(:disabled) {
  background: rgba(240, 93, 123, 0.22);
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.server-maint {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--border);
}
.server-maint:first-of-type {
  border-top: none;
  padding-top: 0;
}
.server-maint-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 10px;
  font-size: var(--fs-body);
}
.server-type-pill {
  padding: 2px 8px;
  border-radius: 6px;
  font-size: var(--fs-caption);
  font-weight: 600;
}
.server-type-pill.plex { background: rgba(229, 160, 13, 0.15); color: #e5a00d; }
.server-type-pill.jellyfin { background: rgba(170, 92, 195, 0.15); color: #aa5cc3; }
.server-type-pill.emby { background: rgba(82, 181, 75, 0.15); color: #52b54b; }
.task-last-run {
  font-size: var(--fs-meta);
  opacity: 0.75;
}
.error-note {
  color: #f05d7b;
}

/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
.section.section-unsaved {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .badge { color: color-mix(in srgb, #ffc107 55%, black); }
:root[data-theme='light'] .next-run strong { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error-text { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .success-text { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .link-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] button.danger { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .server-type-pill.plex { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .server-type-pill.jellyfin { color: var(--text-secondary); }
:root[data-theme='light'] .server-type-pill.emby { color: var(--text-secondary); }
:root[data-theme='light'] .error-note { color: color-mix(in srgb, #f05d7b 55%, black); }
</style>
