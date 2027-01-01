<script setup lang="ts">
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { cronRunsDaily } from '@/services/cronDaily'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import PageHeader from '@/components/ui/PageHeader.vue'
import { confirmDialog } from '@/composables/useConfirm'

// Overlay check (Quirk #166): per library group, re-check the posters
// Simposter sent with overlays and re-render the ones whose overlay would now
// come out differently (new resolution, rating, list membership, an edited
// overlay config).

type RefreshConfig = {
  enabled?: boolean
  scheduleCron?: string | null
  plexLabel?: string
  lastRunAt?: string | null
  lastRunStats?: Record<string, unknown> | null
}

type Group = {
  id: string
  name: string
  members: { serverId: string; libraryId: string; libraryName?: string }[]
  overlayRefresh?: RefreshConfig | null
}

type RunItem = {
  key: string
  server_id: string
  rating_key: string
  season_index: number | null
  title: string
  reason?: string
  overlay?: string[]
  status?: string
}

type RunStatus = {
  state?: 'idle' | 'running' | 'done' | 'error'
  mode?: 'check' | 'apply' | 'remove'
  total?: number
  processed?: number
  current?: string
  changed?: number
  updated?: number
  unchanged?: number
  waiting?: number
  failed?: number
  removed?: number
  gone?: number
  // v1.9.128: the group's title cards (overlays on the server's own cards)
  cards?: { checked?: number; changed?: number; updated?: number; unchanged?: number; failed?: number; removed?: number } | null
  // v1.9.137: the overlays on the server's own thumb art (Jellyfin, Emby)
  thumbs?: { checked?: number; changed?: number; updated?: number; unchanged?: number; failed?: number; removed?: number } | null
  error?: string | null
  items?: RunItem[]
  finished_at?: string
  scope?: 'all' | 'posters' | 'cards' | 'thumbs'
}

type TrackedOverlay = { id: string; name: string; missing: boolean }
type OverlayUsage = TrackedOverlay & { count: number }

type TrackedItem = {
  key: string
  overlays: TrackedOverlay[]
  server: string
  title: string | null
  year: number | null
  season_index: number | null
  preset_id: string | null
  template_id?: string | null
  preset_name?: string | null
  overlay: string[]
  updated_at: string | null
}

type LogEntry = {
  id: number
  title: string | null
  status: string
  detail: string | null
  created_at: string
}

const apiBase = getApiBase()
const route = useRoute()

const isTV = computed(() => route.name === 'tv-overlay-refresh')
const mediaType = computed(() => (isTV.value ? 'tv' : 'movie'))
const libraryId = computed(() => (route.query.library as string) || '')
const serverId = computed(() => (route.query.server as string) || 'plex-1')

const loading = ref(true)   // until the group is known: no "not in a group" on the way in
const group = ref<Group | null>(null)
const tracked = ref(0)
// v1.9.128: title cards with overlays, and whether the library draws them.
const trackedCards = ref(0)
const cardOverlays = ref(false)
// v1.9.137: thumb art with overlays (the server's own thumb art), any library type.
const trackedThumbs = ref(0)
const thumbOverlays = ref(false)
const canRun = computed(() => tracked.value > 0 || trackedCards.value > 0 || cardOverlays.value
  || trackedThumbs.value > 0 || thumbOverlays.value)
// TV libraries that draw (or drew) overlays on title cards get a Title cards
// part next to Posters; each runs on its own (scope "posters" / "cards").
const showCards = computed(() => isTV.value && (cardOverlays.value || trackedCards.value > 0))
const showThumbs = computed(() => thumbOverlays.value || trackedThumbs.value > 0)
// More than one part: each gets its own box, and "Refresh all now" runs them in turn.
const multi = computed(() => showCards.value || showThumbs.value)
type RunScope = 'all' | 'posters' | 'cards' | 'thumbs'
const runScope = ref<RunScope>('all')
const nextRun = ref<string | null>(null)

const enabled = ref(false)
const scheduleCron = ref('0 4 * * *')
// Some overlay uses Maintainerr's {leaving} values, which change daily.
const maintainerrOverlays = ref(false)
const plexLabel = ref('Simposter-Overlay')
const saving = ref(false)
const saveMessage = ref('')

const SCHEDULE_PRESETS: [string, string][] = [
  ['0 4 * * *', 'Daily at 4 AM'],
  ['0 */6 * * *', 'Every 6 hours'],
  ['0 4 * * 0', 'Weekly, Sunday 4 AM'],
]

// The cron line shows only for a schedule of your own.
const ownSchedule = ref(false)
const customSchedule = computed(() => ownSchedule.value || !SCHEDULE_PRESETS.some(p => p[0] === scheduleCron.value))
const pickSchedule = (cron: string) => { ownSchedule.value = !cron; if (cron) scheduleCron.value = cron }

const hasPlexMember = computed(() => !!group.value?.members.some(m => m.serverId === 'plex-1'))

const status = ref<RunStatus>({ state: 'idle' })
const starting = ref(false)
let pollHandle: ReturnType<typeof setInterval> | null = null
let previousState: RunStatus['state'] | undefined

const showTracked = ref(false)
const trackedItems = ref<TrackedItem[]>([])
const trackedSearch = ref('')
// Filter the tracked list to posters sent with one overlay ('' = all).
const overlayFilter = ref('')
const overlayUsage = ref<OverlayUsage[]>([])
const trackedLimit = ref(100)

const showLog = ref(false)
const logEntries = ref<LogEntry[]>([])

const running = computed(() => status.value.state === 'running')
const progressPct = computed(() => {
  const t = status.value.total || 0
  return t ? Math.round(((status.value.processed || 0) / t) * 100) : 0
})
const resultItems = computed(() => status.value.items || [])
const settings = useSettingsStore()
// Run results come one per server copy too; show one row per title and result.
const resultRows = computed(() => {
  const rows = new Map<string, RunItem & { servers: string[] }>()
  for (const i of resultItems.value) {
    const label = mediaServerLabel(i.server_id, settings.mediaServers.value || [])
    const id = [i.title, i.season_index, i.status, i.reason, (i.overlay || []).join(',')].join('|')
    const row = rows.get(id)
    if (!row) rows.set(id, { ...i, servers: [label] })
    else if (!row.servers.includes(label)) row.servers.push(label)
  }
  return [...rows.values()]
})
// Title cards (keys "card:...") are refreshed by key too (pr-116 edits).
const pendingKeys = computed(() => resultItems.value.filter(i => i.status === 'changed').map(i => i.key))
const isCardKey = (key: string) => String(key || '').startsWith('card:')
const isThumbKey = (key: string) => String(key || '').startsWith('thumb:')
const isPosterKey = (key: string) => !isCardKey(key) && !isThumbKey(key)
const posterRows = computed(() => resultRows.value.filter(i => isPosterKey(i.key)))
const cardRows = computed(() => resultRows.value.filter(i => isCardKey(i.key)))
const thumbRows = computed(() => resultRows.value.filter(i => isThumbKey(i.key)))
const pendingPosterKeys = computed(() => pendingKeys.value.filter(k => isPosterKey(k)))
const pendingCardKeys = computed(() => pendingKeys.value.filter(k => isCardKey(k)))
const pendingThumbKeys = computed(() => pendingKeys.value.filter(k => isThumbKey(k)))
// Which parts the last run covered (the status says, else what was started here).
const lastScope = computed<RunScope>(() => (status.value.scope as RunScope) || runScope.value)
const ranPosters = computed(() => lastScope.value === 'all' || lastScope.value === 'posters')
const ranCards = computed(() => (lastScope.value === 'all' || lastScope.value === 'cards') && !!status.value.cards)
const ranThumbs = computed(() => (lastScope.value === 'all' || lastScope.value === 'thumbs') && !!status.value.thumbs)
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`
const lastStats = computed(() => group.value?.overlayRefresh?.lastRunStats || null)
const lastNum = (k: string) => Number((lastStats.value || {})[k] || 0)
const lastCards = computed(() => ((lastStats.value || {}).cards || null) as Record<string, number> | null)
const lastCardNum = (k: string) => Number((lastCards.value || {})[k] || 0)
const lastThumbs = computed(() => ((lastStats.value || {}).thumbs || null) as Record<string, number> | null)
const lastThumbNum = (k: string) => Number((lastThumbs.value || {})[k] || 0)

// The same title is tracked once per server (Plex and Jellyfin each get their
// own copy). Show one row per title with every server listed; actions on the
// row apply to all of its copies.
type TrackedRow = TrackedItem & { keys: string[]; servers: string[] }
const trackedRows = computed<TrackedRow[]>(() => {
  const rows = new Map<string, TrackedRow>()
  for (const i of trackedItems.value) {
    const id = [i.title, i.year, i.season_index, i.overlays.map(o => o.id).sort().join(',')].join('|')
    const row = rows.get(id)
    if (!row) {
      rows.set(id, { ...i, keys: [i.key], servers: [i.server], overlay: [...i.overlay] })
      continue
    }
    row.keys.push(i.key)
    if (!row.servers.includes(i.server)) row.servers.push(i.server)
    for (const o of i.overlay) if (!row.overlay.includes(o)) row.overlay.push(o)
    if ((i.updated_at || '') > (row.updated_at || '')) row.updated_at = i.updated_at
  }
  return [...rows.values()]
})

const filteredTracked = computed(() => {
  const q = trackedSearch.value.trim().toLowerCase()
  let list = trackedRows.value
  if (overlayFilter.value) list = list.filter(i => i.overlays.some(o => o.id === overlayFilter.value))
  if (q) {
    list = list.filter(i => (i.title || '').toLowerCase().includes(q)
      || i.overlay.some(o => o.toLowerCase().includes(q))
      || i.overlays.some(o => o.name.toLowerCase().includes(q)))
  }
  return list
})

// One organized list: sorted by title (or preset / overlays / last sent),
// filterable by preset and overlay. The sort is remembered per browser.
type TrackedSort = 'title' | 'preset' | 'overlays' | 'sent'
const TRACKED_SORTS: TrackedSort[] = ['title', 'preset', 'overlays', 'sent']
const trackedSort = ref<TrackedSort>((() => {
  try {
    const v = localStorage.getItem('simposter-tracked-sort') as TrackedSort | null
    return v && TRACKED_SORTS.includes(v) ? v : 'title'
  } catch {
    return 'title'
  }
})())
watch(trackedSort, v => { try { localStorage.setItem('simposter-tracked-sort', v) } catch { /* ignore */ } })

const presetLabel = (i: TrackedItem) => i.preset_name || i.preset_id || 'Editor (no design)'
const overlaysLabel = (i: TrackedItem) => i.overlays.map(o => o.name).join(', ')
const presetFilter = ref('')
const presetOptions = computed(() => {
  const counts = new Map<string, number>()
  for (const r of trackedRows.value) counts.set(presetLabel(r), (counts.get(presetLabel(r)) || 0) + 1)
  return [...counts.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([name, count]) => ({ name, count }))
})

const sortedTracked = computed(() => {
  const title = (i: TrackedRow) => itemTitle(i.title, i.year, i.season_index)
  let list = [...filteredTracked.value]
  if (presetFilter.value) list = list.filter(i => presetLabel(i) === presetFilter.value)
  const by: Record<TrackedSort, (a: TrackedRow, b: TrackedRow) => number> = {
    title: (a, b) => title(a).localeCompare(title(b)),
    preset: (a, b) => presetLabel(a).localeCompare(presetLabel(b)) || title(a).localeCompare(title(b)),
    overlays: (a, b) => overlaysLabel(a).localeCompare(overlaysLabel(b)) || title(a).localeCompare(title(b)),
    sent: (a, b) => (b.updated_at || '').localeCompare(a.updated_at || ''),
  }
  return list.sort(by[trackedSort.value])
})

/** Re-render and re-send the given tracked posters now, even if nothing changed. */
const resendItems = async (items: TrackedRow[], what: string) => {
  if (!items.length) return
  const groupId = group.value?.id
  const keys = items.flatMap(i => i.keys)
  if (!await confirmDialog({
    title: `Re-render and re-send ${what}?`,
    message: `This uploads ${keys.length === 1 ? 'the poster' : `${keys.length} posters`} to the media server${keys.length === 1 ? '' : 's'} now.`,
    confirmLabel: 'Re-send',
    danger: true,
  })) return
  // The library or a run may have changed while the dialog was open.
  if (group.value?.id !== groupId || running.value) return
  startRun(true, keys, true, true)
}

/** Re-send the given tracked posters with no overlays and stop tracking them. */
const removeOverlays = async (items: TrackedRow[], what: string) => {
  if (!items.length) return
  const groupId = group.value?.id
  const keys = items.flatMap(i => i.keys)
  if (!await confirmDialog({
    title: `Remove the overlays from ${what}?`,
    message: `${keys.length === 1 ? 'The poster is' : `${keys.length} posters are`} re-rendered from the original art without any overlays and sent to the media server now. They are no longer tracked here, so a refresh won't add the overlays back; sending them again with a design that has overlays will.`,
    confirmLabel: 'Remove',
    danger: true,
  })) return
  // The library or a run may have changed while the dialog was open.
  if (group.value?.id !== groupId || running.value) return
  startRun(true, keys, false, true, true)
}

const formatDate = (iso?: string | null) => {
  if (!iso) return ''
  const d = new Date(iso.includes('T') || iso.includes('Z') ? iso : iso.replace(' ', 'T') + 'Z')
  return isNaN(d.getTime()) ? iso : d.toLocaleString()
}

const itemTitle = (title: string | null, year: number | null, season: number | null) => {
  let t = title || '?'
  if (season !== null && season !== undefined) t += season === 0 ? ' - Specials' : ` - Season ${season}`
  if (year && !t.endsWith(`(${year})`)) t += ` (${year})`
  return t
}

const applyConfig = (cfg?: RefreshConfig | null) => {
  enabled.value = !!cfg?.enabled
  scheduleCron.value = cfg?.scheduleCron || '0 4 * * *'
  plexLabel.value = cfg?.plexLabel ?? 'Simposter-Overlay'
}

const fetchGroup = async () => {
  if (!libraryId.value) {
    group.value = null
    loading.value = false
    return
  }
  loading.value = true
  try {
    const qs = new URLSearchParams({ server_id: serverId.value, library_id: libraryId.value, media_type: mediaType.value })
    const res = await fetch(`${apiBase}/api/overlay-refresh/group?${qs}`)
    const data = res.ok ? await res.json() : {}
    group.value = data.group || null
    tracked.value = data.tracked || 0
    trackedCards.value = data.trackedCards || 0
    cardOverlays.value = !!data.cardOverlays
    trackedThumbs.value = data.trackedThumbs || 0
    thumbOverlays.value = !!data.thumbOverlays
    nextRun.value = data.schedule?.next_run_time || null
    maintainerrOverlays.value = !!data.maintainerrOverlays
    if (data.status) status.value = data.status
    applyConfig(group.value?.overlayRefresh)
  } catch {
    group.value = null
  } finally {
    loading.value = false
  }
}

const saveConfig = async () => {
  if (!group.value) return
  saving.value = true
  saveMessage.value = ''
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        group_id: group.value.id,
        config: { enabled: enabled.value, scheduleCron: scheduleCron.value.trim(), plexLabel: plexLabel.value.trim() },
      }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      saveMessage.value = `✗ ${data.detail || 'Could not save'}`
      return
    }
    group.value = data.group
    nextRun.value = data.schedule?.next_run_time || null
    saveMessage.value = '✓ Saved'
    setTimeout(() => { saveMessage.value = '' }, 2500)
  } catch {
    saveMessage.value = '✗ Could not save'
  } finally {
    saving.value = false
  }
}

const startRun = async (apply: boolean, keys?: string[], force = false, confirmed = false, remove = false,
  scope: RunScope = 'all') => {
  if (!group.value || running.value) return
  if (force && !confirmed) {
    const posters = tracked.value === 1 ? 'the 1 tracked poster' : `all ${tracked.value} tracked posters`
    const cards = trackedCards.value === 1 ? 'the 1 title card with overlays' : `all ${trackedCards.value} title cards with overlays`
    const thumbs = trackedThumbs.value === 1 ? 'the 1 thumb art with overlays' : `all ${trackedThumbs.value} thumb art images with overlays`
    const parts = [posters, ...(showCards.value ? [cards] : []), ...(showThumbs.value ? [thumbs] : [])]
    const what = scope === 'cards' ? cards : scope === 'thumbs' ? thumbs : scope === 'posters' ? posters
      : parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}` : posters
    const groupId = group.value.id
    if (!await confirmDialog({
      title: 'Re-send even unchanged ones?',
      message: `Draw and re-send ${what}, even the ones that haven't changed.`,
      confirmLabel: 'Re-send',
      danger: true,
    })) return
    // The library or a run may have changed while the dialog was open.
    if (group.value?.id !== groupId || running.value) return
  }
  runScope.value = keys ? 'all' : scope
  starting.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group_id: group.value.id, apply, keys: keys ?? null, force, remove, scope: keys ? 'all' : scope }),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      status.value = { state: 'error', error: data.detail || 'Could not start' }
      return
    }
    status.value = { state: 'running', mode: remove ? 'remove' : apply ? 'apply' : 'check', processed: 0, total: 0, items: [] }
    await pollStatus()
  } finally {
    starting.value = false
  }
}

const pollStatus = async () => {
  if (!group.value) return
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/status?group_id=${encodeURIComponent(group.value.id)}`)
    if (!res.ok) return
    const data: RunStatus = await res.json()
    const prev = previousState
    status.value = data
    previousState = data.state
    if (prev === 'running' && data.state !== 'running') {
      if (data.mode === 'apply' || data.mode === 'remove') {
        await fetchGroup()
        if (showTracked.value) await fetchTracked()
        if (showLog.value) await fetchLog()
      }
    }
  } catch {
    // keep last status
  }
}

const fetchTracked = async () => {
  if (!group.value) return
  const res = await fetch(`${apiBase}/api/overlay-refresh/items?group_id=${encodeURIComponent(group.value.id)}`)
  const data = res.ok ? await res.json() : {}
  trackedItems.value = data.items || []
  overlayUsage.value = data.overlays || []
  if (overlayFilter.value && !overlayUsage.value.some(o => o.id === overlayFilter.value)) overlayFilter.value = ''
}

const fetchLog = async () => {
  if (!group.value) return
  const res = await fetch(`${apiBase}/api/overlay-refresh/log?group_id=${encodeURIComponent(group.value.id)}&limit=300`)
  logEntries.value = res.ok ? (await res.json()).entries || [] : []
}

const toggleTracked = async () => {
  showTracked.value = !showTracked.value
  if (showTracked.value) await fetchTracked()
}

const toggleLog = async () => {
  showLog.value = !showLog.value
  if (showLog.value) await fetchLog()
}

watch([libraryId, serverId, mediaType], async () => {
  status.value = { state: 'idle' }
  previousState = undefined
  showTracked.value = false
  showLog.value = false
  await fetchGroup()
})

onMounted(async () => {
  await fetchGroup()
  previousState = status.value.state
  pollHandle = setInterval(() => {
    if (running.value) pollStatus()
  }, 1000)
})

onUnmounted(() => {
  if (pollHandle) clearInterval(pollHandle)
})
</script>

<template>
  <div class="overlay-refresh-view">
    <PageHeader flush title="Overlay check">
      <template #subtitle>
        Finds posters<template v-if="showCards && showThumbs">, title cards and thumb art</template><template v-else-if="showCards"> and title cards</template><template v-else-if="showThumbs"> and thumb art</template> whose overlays are out of date (new resolution, ratings and so on) and makes them again from the same art.
      </template>
    </PageHeader>

    <LoadingBlock v-if="loading && !group" label="Loading the overlay check" />

    <div v-else-if="!group" class="state-msg">
      This library isn't in a library group yet. Open Settings → Library groups and save once to create it.
    </div>

    <template v-else>
      <div class="section">
        <div class="section-header-inline">
          <h3>Schedule</h3>
          <label class="enable-toggle">
            <input type="checkbox" v-model="enabled" />
            Check on a schedule
          </label>
        </div>

        <div class="config-grid">
          <div class="config-field">
            <label class="field-label">When</label>
            <div class="schedule-row">
              <select class="toolbar-select" :disabled="!enabled" @change="pickSchedule(($event.target as HTMLSelectElement).value)">
                <option v-for="p in SCHEDULE_PRESETS" :key="p[0]" :value="p[0]" :selected="!customSchedule && p[0] === scheduleCron">{{ p[1] }}</option>
                <option value="" :selected="customSchedule">Custom…</option>
              </select>
              <input v-if="customSchedule" v-model="scheduleCron" type="text" aria-label="Schedule in cron format" class="text-input cron-input" :disabled="!enabled" placeholder="0 4 * * *" />
            </div>
            <span class="help-text"><template v-if="customSchedule">Cron format: minute hour day month weekday. </template>Each run only re-sends posters whose overlay changed.</span>
            <span v-if="enabled && nextRun" class="next-run-note">Next run: {{ formatDate(nextRun) }}</span>
            <span v-if="maintainerrOverlays && !(enabled && cronRunsDaily(scheduleCron))" class="daily-hint">
              An overlay uses Maintainerr leaving dates, and <code>{leaving}</code> changes every day ("Wednesday", then
              "tomorrow"). Refresh daily, shortly after midnight, so these posters stay current.
            </span>
          </div>

          <div v-if="hasPlexMember" class="config-field">
            <label class="field-label">Plex label</label>
            <input v-model="plexLabel" type="text" class="text-input" placeholder="Simposter-Overlay" />
            <span class="help-text">
              Added in Plex to items whose poster has an overlay (removed if a refresh leaves none). Leave empty for no
              label. Jellyfin and Emby have no labels; their changes are in the log below.
            </span>
          </div>
        </div>

        <div class="config-actions">
          <button class="btn-primary" :disabled="saving" @click="saveConfig">{{ saving ? 'Saving...' : 'Save' }}</button>
          <span v-if="saveMessage" class="save-msg">{{ saveMessage }}</span>
          <span v-if="group.overlayRefresh?.lastRunAt" class="last-run">
            Last check {{ formatDate(group.overlayRefresh.lastRunAt) }}<template v-if="lastStats">
              <template v-if="lastStats.scope !== 'cards' && lastStats.scope !== 'thumbs'">
                — posters: {{ lastNum('updated') }} updated, {{ lastNum('failed') }} failed, {{ lastNum('checked') }} checked<template v-if="lastNum('gone')">, {{ lastNum('gone') }} no longer in the library</template></template><template v-if="lastCards">
                — title cards: {{ lastCardNum('updated') }} updated, {{ lastCardNum('failed') }} failed, {{ lastCardNum('checked') }} checked</template><template v-if="lastThumbs">
                — thumb art: {{ lastThumbNum('updated') }} updated, {{ lastThumbNum('failed') }} failed, {{ lastThumbNum('checked') }} checked</template></template>
          </span>
        </div>
      </div>

      <div class="section">
        <div class="section-header-inline">
          <h3>Run now</h3>
          <span v-if="!multi" class="tracked-count">{{ plural(tracked, 'tracked poster', 'tracked posters') }}</span>
        </div>

        <div v-if="!canRun" class="state-msg small">
          Nothing tracked yet. Posters are tracked when you send them with an overlay (editor, Batch Edit, webhooks or
          auto-generate), from now on.
        </div>

        <div class="run-kinds" :class="{ two: multi }">
          <div class="run-kind">
            <div v-if="multi" class="run-kind-head">
              <h4>Posters</h4>
              <span class="tracked-count">{{ plural(tracked, 'tracked poster', 'tracked posters') }}</span>
            </div>
            <div class="run-actions">
              <button class="btn-secondary" :disabled="running || starting || !tracked" @click="startRun(false, undefined, false, false, false, 'posters')">Check for changes</button>
              <button class="btn-primary" :disabled="running || starting || !tracked" @click="startRun(true, undefined, false, false, false, 'posters')">Update changed posters</button>
              <button class="btn-link" :disabled="running || starting || !tracked" @click="startRun(true, undefined, true, false, false, 'posters')">Re-send all</button>
            </div>
          </div>

          <div v-if="showCards" class="run-kind">
            <div class="run-kind-head">
              <h4>Title cards</h4>
              <span class="tracked-count">{{ plural(trackedCards, 'title card with overlays', 'title cards with overlays') }}</span>
            </div>
            <span v-if="!cardOverlays" class="help-text">
              This library doesn't draw overlays on title cards any more. The next check puts the server's own images back.
            </span>
            <div class="run-actions">
              <button class="btn-secondary" :disabled="running || starting" @click="startRun(false, undefined, false, false, false, 'cards')">Check for changes</button>
              <button class="btn-primary" :disabled="running || starting" @click="startRun(true, undefined, false, false, false, 'cards')">Update changed title cards</button>
              <button class="btn-link" :disabled="running || starting || !trackedCards" @click="startRun(true, undefined, true, false, false, 'cards')">Re-send all</button>
            </div>
          </div>

          <div v-if="showThumbs" class="run-kind">
            <div class="run-kind-head">
              <h4>Thumb art</h4>
              <span class="tracked-count">{{ plural(trackedThumbs, 'thumb art with overlays', 'thumb art images with overlays') }}</span>
            </div>
            <span v-if="!thumbOverlays" class="help-text">
              This library doesn't draw overlays on thumb art any more. The next check puts the server's own images back.
            </span>
            <span v-else class="help-text">Overlays on the server's own thumb art, on Jellyfin and Emby. New titles get them on the next check.</span>
            <div class="run-actions">
              <button class="btn-secondary" :disabled="running || starting" @click="startRun(false, undefined, false, false, false, 'thumbs')">Check for changes</button>
              <button class="btn-primary" :disabled="running || starting" @click="startRun(true, undefined, false, false, false, 'thumbs')">Update changed thumb art</button>
              <button class="btn-link" :disabled="running || starting || !trackedThumbs" @click="startRun(true, undefined, true, false, false, 'thumbs')">Re-send all</button>
            </div>
          </div>
        </div>

        <div v-if="multi" class="run-both">
          <span class="help-text">A scheduled check does {{ showCards && showThumbs ? 'all three' : 'both' }}, posters first.</span>
          <button class="btn-link" :disabled="running || starting" @click="startRun(true)">Update {{ showCards && showThumbs ? 'all' : 'both' }} now</button>
        </div>

        <div v-if="running" class="progress">
          <div class="progress-text">
            {{ status.mode === 'remove' ? 'Removing overlays' : status.mode === 'apply' ? 'Refreshing' : 'Checking' }}<template v-if="lastScope === 'cards'"> title cards</template><template v-else-if="lastScope === 'thumbs'"> thumb art</template><template v-else> {{ status.processed || 0 }} / {{ status.total || 0 }}</template>
            <span v-if="status.current" class="progress-current">— {{ status.current }}</span>
          </div>
          <div v-if="lastScope !== 'cards' && lastScope !== 'thumbs'" class="progress-bar"><div class="progress-fill" :style="{ width: progressPct + '%' }"></div></div>
        </div>

        <div v-if="status.state === 'error'" class="error-msg">{{ status.error }}</div>

        <div v-if="!running && (status.state === 'done') && status.mode" class="result-summary">
          <div v-if="ranPosters" class="kind-summary">
            <template v-if="multi">Posters: </template>
            <template v-if="status.mode === 'check'">
              {{ plural(status.changed || 0, 'poster', 'posters') }} would change, {{ status.unchanged || 0 }} unchanged.
              <button v-if="pendingPosterKeys.length" class="btn-primary btn-small" @click="startRun(true, pendingPosterKeys)">
                Update these {{ pendingPosterKeys.length }}
              </button>
            </template>
            <template v-else-if="status.mode === 'remove'">
              Overlays removed from {{ plural(status.removed || 0, 'poster', 'posters') }}, {{ status.failed || 0 }} failed.
            </template>
            <template v-else>
              {{ status.updated || 0 }} updated, {{ status.failed || 0 }} failed, {{ status.unchanged || 0 }} unchanged<template v-if="status.waiting">, {{ status.waiting }} waiting for a server that's off</template><template v-if="status.gone">, {{ status.gone }} no longer in the library (picked up again if they come back)</template>.
            </template>
          </div>
          <div v-if="ranCards && status.cards" class="kind-summary">
            Title cards:
            <template v-if="status.mode === 'check'">
              {{ status.cards.changed || 0 }} would change, {{ status.cards.unchanged || 0 }} unchanged.
              <button v-if="pendingCardKeys.length" class="btn-primary btn-small" @click="startRun(true, pendingCardKeys)">
                Update these {{ pendingCardKeys.length }}
              </button>
            </template>
            <template v-else-if="status.mode === 'remove'">overlays removed from {{ status.cards.removed || 0 }}, {{ status.cards.failed || 0 }} failed.</template>
            <template v-else>{{ status.cards.updated || 0 }} updated<template v-if="status.cards.removed">, {{ status.cards.removed }} back to the server's own image</template>, {{ status.cards.failed || 0 }} failed, {{ status.cards.unchanged || 0 }} unchanged.</template>
          </div>
          <div v-if="ranThumbs && status.thumbs" class="kind-summary">
            Thumb art:
            <template v-if="status.mode === 'check'">
              {{ status.thumbs.changed || 0 }} would change, {{ status.thumbs.unchanged || 0 }} unchanged.
              <button v-if="pendingThumbKeys.length" class="btn-primary btn-small" @click="startRun(true, pendingThumbKeys)">
                Update these {{ pendingThumbKeys.length }}
              </button>
            </template>
            <template v-else-if="status.mode === 'remove'">overlays removed from {{ status.thumbs.removed || 0 }}, {{ status.thumbs.failed || 0 }} failed.</template>
            <template v-else>{{ status.thumbs.updated || 0 }} updated<template v-if="status.thumbs.removed">, {{ status.thumbs.removed }} back to the server's own image</template>, {{ status.thumbs.failed || 0 }} failed, {{ status.thumbs.unchanged || 0 }} unchanged.</template>
          </div>
        </div>

        <template v-for="part in [{ name: 'Posters', rows: posterRows }, { name: 'Title cards', rows: cardRows }, { name: 'Thumb art', rows: thumbRows }]" :key="part.name">
          <template v-if="part.rows.length">
            <h4 v-if="multi" class="result-heading">{{ part.name }}</h4>
            <table class="result-table">
              <thead>
                <tr><th>{{ part.name === 'Title cards' ? 'Episode' : 'Item' }}</th><th>What changed</th><th>Overlay now</th><th></th></tr>
              </thead>
              <tbody>
                <tr v-for="item in part.rows" :key="item.key">
                  <td>{{ item.title }} <span class="server-list">({{ item.servers.join(', ') }})</span></td>
                  <td>{{ item.reason }}</td>
                  <td class="overlay-cell">{{ (item.overlay || []).join(', ') || 'none' }}</td>
                  <td>
                    <span class="status-pill" :class="item.status">{{ item.status === 'changed' ? 'would change' : item.status }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </template>
        </template>
      </div>

      <div class="section">
        <button class="collapse-header" @click="toggleTracked">
          <span>{{ showTracked ? '▾' : '▸' }}</span> Tracked posters
        </button>
        <template v-if="showTracked">
          <p class="state-msg small">
            Each poster keeps the overlays it was last sent with (from its design, or what was turned on in the editor).
            Changing a design's overlays later applies to a poster the next time it's sent.
          </p>
          <div class="tracked-toolbar">
            <input aria-label="Search title or overlay" v-model="trackedSearch" type="text" class="text-input search-input" placeholder="Search title or overlay..." />
            <select v-model="presetFilter" class="text-input overlay-filter">
              <option value="">All designs</option>
              <option v-for="p in presetOptions" :key="p.name" :value="p.name">{{ p.name }} ({{ p.count }})</option>
            </select>
            <select v-model="overlayFilter" class="text-input overlay-filter">
              <option value="">All overlays</option>
              <option v-for="o in overlayUsage" :key="o.id" :value="o.id">
                {{ o.name }}{{ o.missing ? ' (deleted)' : '' }} ({{ o.count }})
              </option>
            </select>
            <button
              v-if="(overlayFilter || presetFilter) && sortedTracked.length"
              class="btn-secondary"
              :disabled="running || starting"
              @click="resendItems(sortedTracked, `the ${sortedTracked.length} poster(s) shown`)"
            >Re-send these {{ sortedTracked.length }}</button>
            <button
              v-if="(overlayFilter || presetFilter || trackedSearch.trim()) && sortedTracked.length"
              class="btn-link"
              :disabled="running || starting"
              @click="removeOverlays(sortedTracked, `these ${sortedTracked.length} poster(s)`)"
            >Remove overlays from these {{ sortedTracked.length }}</button>
            <span class="state-msg small">{{ sortedTracked.length }} of {{ trackedRows.length }}</span>
          </div>
          <table class="result-table tracked-table">
            <thead>
              <tr>
                <th><button type="button" class="sort-btn" :class="{ active: trackedSort === 'title' }" @click="trackedSort = 'title'">Item</button></th>
                <th><button type="button" class="sort-btn" :class="{ active: trackedSort === 'preset' }" @click="trackedSort = 'preset'">Design</button></th>
                <th><button type="button" class="sort-btn" :class="{ active: trackedSort === 'overlays' }" @click="trackedSort = 'overlays'">Overlays sent with</button></th>
                <th>Server</th>
                <th><button type="button" class="sort-btn" :class="{ active: trackedSort === 'sent' }" @click="trackedSort = 'sent'">Last sent</button></th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in sortedTracked.slice(0, trackedLimit)" :key="item.key">
                <td :title="item.overlay.length ? 'On the poster: ' + item.overlay.join(', ') : 'Nothing drawn right now'">
                  {{ itemTitle(item.title, item.year, item.season_index) }}
                </td>
                <td>
                  <button type="button" class="preset-link" :class="{ none: !item.preset_id }" title="Show only posters sent with this design"
                    @click="presetFilter = presetLabel(item)">{{ presetLabel(item) }}</button>
                </td>
                <td class="overlay-cell">
                  <button
                    v-for="o in item.overlays"
                    :key="o.id"
                    type="button"
                    class="overlay-chip"
                    :class="{ missing: o.missing, active: o.id === overlayFilter }"
                    :title="o.missing ? 'This overlay was deleted' : 'Show only posters with this overlay'"
                    @click="overlayFilter = o.id"
                  >{{ o.name }}</button>
                  <span v-if="!item.overlays.length">none</span>
                </td>
                <td>{{ item.servers.join(', ') }}</td>
                <td class="date-cell">{{ formatDate(item.updated_at) }}</td>
                <td class="actions-cell">
                  <button class="btn-link" :disabled="running || starting" title="Re-render and re-send this poster now"
                    @click="resendItems([item], itemTitle(item.title, item.year, item.season_index))">Re-send</button>
                  <button class="btn-link" :disabled="running || starting" title="Re-send this poster without overlays and stop tracking it"
                    @click="removeOverlays([item], itemTitle(item.title, item.year, item.season_index))">Remove overlays</button>
                </td>
              </tr>
            </tbody>
          </table>
          <button v-if="sortedTracked.length > trackedLimit" class="btn-link" @click="trackedLimit += 100">
            Show more ({{ sortedTracked.length - trackedLimit }} left)
          </button>
          <div v-if="!filteredTracked.length" class="state-msg small">No tracked posters.</div>
        </template>
      </div>

      <div class="section">
        <button class="collapse-header" @click="toggleLog">
          <span>{{ showLog ? '▾' : '▸' }}</span> Check log
        </button>
        <template v-if="showLog">
          <table v-if="logEntries.length" class="result-table">
            <thead>
              <tr><th>When</th><th>Item</th><th>Result</th><th>Details</th></tr>
            </thead>
            <tbody>
              <tr v-for="e in logEntries" :key="e.id">
                <td class="date-cell">{{ formatDate(e.created_at) }}</td>
                <td>{{ e.title }}</td>
                <td><span class="status-pill" :class="e.status">{{ e.status }}</span></td>
                <td>{{ e.detail }}</td>
              </tr>
            </tbody>
          </table>
          <div v-else class="state-msg small">No checks yet.</div>
        </template>
      </div>
    </template>
  </div>
</template>

<style scoped>
.overlay-refresh-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.state-msg {
  padding: 40px 20px;
  text-align: center;
  color: var(--muted, #a8b3cf);
}

.state-msg.small {
  padding: 12px 0;
  font-size: var(--fs-small);
  text-align: left;
}

.section {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border, rgba(255, 255, 255, 0.08));
  border-radius: 10px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-header-inline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.run-kinds {
  display: grid;
  gap: 12px;
}

.run-kinds.two {
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}

.run-kinds.two .run-kind {
  border: 1px solid var(--border, rgba(255, 255, 255, 0.08));
  border-radius: 8px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.run-kind-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.run-kind-head h4,
.result-heading {
  margin: 0;
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--text-primary, #eef2ff);
}

.run-both {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.kind-summary + .kind-summary {
  margin-top: 6px;
}

.section h3 {
  margin: 0;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text-primary, #eef2ff);
}

.enable-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-small);
  color: var(--text-primary, #c9d1e0);
  cursor: pointer;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
}

.config-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label {
  font-size: var(--fs-meta);
  color: var(--muted, #a8b3cf);
  font-weight: 600;
}

.schedule-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.toolbar-select,
.text-input {
  padding: 6px 10px;
  font-size: var(--fs-small);
  border-radius: 7px;
  border: 1px solid var(--border, rgba(255, 255, 255, 0.12));
  background: var(--surface-soft, rgba(255, 255, 255, 0.05));
  color: var(--text-primary, #c9d1e0);
  outline: none;
}

.toolbar-select option {
  background: var(--surface, #1a1d2e);
  color: var(--text-primary, #c9d1e0);
}

.toolbar-select:disabled,
.text-input:disabled {
  opacity: 0.5;
}

.text-input:focus,
.toolbar-select:focus {
  border-color: rgba(61, 214, 183, 0.5);
}

.cron-input {
  width: 140px;
}

.search-input {
  max-width: 360px;
}

.help-text {
  font-size: var(--fs-meta);
  color: var(--muted, #6b7a99);
  line-height: 1.4;
}

.daily-hint { display: block; margin-top: 0.35rem; font-size: var(--fs-meta); color: #f0b429; line-height: 1.4; }
.next-run-note {
  font-size: var(--fs-meta);
  color: var(--accent, #3dd6b7);
}

.config-actions,
.run-actions,
.result-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: var(--fs-small);
  color: var(--text-primary, #c9d1e0);
}

.save-msg {
  font-size: var(--fs-small);
  color: var(--accent, #3dd6b7);
}

.last-run,
.tracked-count {
  font-size: var(--fs-meta);
  color: var(--muted, #8b93a7);
}

button {
  font-size: var(--fs-small);
  border-radius: 7px;
  padding: 7px 14px;
  cursor: pointer;
  border: 1px solid transparent;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-primary {
  background: var(--accent, #3dd6b7);
  color: var(--accent-contrast);
  font-weight: 600;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.06);
  border-color: var(--border, rgba(255, 255, 255, 0.15));
  color: var(--text-primary, #c9d1e0);
}

.btn-link {
  background: none;
  color: var(--muted, #8b93a7);
  text-decoration: underline;
  padding: 7px 4px;
}

.btn-small {
  padding: 4px 10px;
  font-size: var(--fs-meta);
}

.progress {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.progress-text {
  font-size: var(--fs-small);
  color: var(--text-primary, #c9d1e0);
}

.progress-current {
  color: var(--muted, #8b93a7);
}

.progress-bar {
  height: 6px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: var(--accent, #3dd6b7);
  transition: width 0.3s;
}

.error-msg {
  color: #ff8a8a;
  font-size: var(--fs-small);
}

.result-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-meta);
  color: var(--text-primary, #c9d1e0);
}

.result-table th {
  text-align: left;
  font-weight: 600;
  color: var(--muted, #8b93a7);
  padding: 6px 8px;
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.1));
}

.result-table td {
  padding: 6px 8px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  vertical-align: top;
}

.overlay-cell {
  color: var(--muted, #a8b3cf);
}

.date-cell {
  white-space: nowrap;
  color: var(--muted, #8b93a7);
}

.status-pill {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: var(--fs-caption);
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.08);
}

.status-pill.updated {
  background: rgba(61, 214, 183, 0.18);
  color: #3dd6b7;
}

.status-pill.failed {
  background: rgba(255, 71, 87, 0.18);
  color: #ff8a8a;
}

.status-pill.removed {
  background: rgba(61, 214, 183, 0.18);
  color: #3dd6b7;
}

.status-pill.gone {
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-secondary, #9aa4b2);
}

.status-pill.changed {
  background: rgba(255, 165, 2, 0.18);
  color: #ffb347;
}

.collapse-header {
  background: none;
  border: none;
  padding: 0;
  text-align: left;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text-primary, #eef2ff);
  display: flex;
  gap: 8px;
  align-items: center;
}
.tracked-toolbar { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; margin-bottom: 0.5rem; }
.tracked-toolbar .search-input { flex: 1; min-width: 180px; margin: 0; }
.overlay-filter { width: auto; min-width: 180px; color-scheme: dark; }
:root[data-theme='light'] .overlay-filter { color-scheme: light; }
.overlay-chip { display: inline-block; margin: 0 0.25rem 0.2rem 0; padding: 0.05rem 0.45rem; border-radius: 10px; border: 1px solid rgba(61, 214, 183, 0.35); background: rgba(61, 214, 183, 0.08); color: var(--accent, #3dd6b7); font-size: var(--fs-caption); cursor: pointer; }
.overlay-chip.active { background: rgba(61, 214, 183, 0.25); }
.sort-btn { background: none; border: none; padding: 0; color: inherit; font: inherit; cursor: pointer; }
.sort-btn.active { color: var(--accent, #3dd6b7); }
.sort-btn.active::after { content: ' ▾'; }
.preset-link { background: none; border: none; padding: 0; color: inherit; cursor: pointer; text-align: left; font-size: inherit; }
.preset-link:hover { color: var(--accent, #3dd6b7); }
.preset-link.none { color: var(--text-secondary, #9aa4b2); font-style: italic; }
.tracked-table { margin: 0; }
.actions-cell { white-space: nowrap; }
.overlay-chip.missing { border-style: dashed; border-color: #f87171; color: #f87171; background: transparent; }
.server-list {
  color: var(--text-secondary, #9aa4b2);
  font-size: 0.85em;
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .daily-hint { color: color-mix(in srgb, #f0b429 55%, black); }
:root[data-theme='light'] .next-run-note { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .save-msg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error-msg { color: color-mix(in srgb, #ff8a8a 55%, black); }
:root[data-theme='light'] .status-pill.updated { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .status-pill.failed { color: color-mix(in srgb, #ff8a8a 55%, black); }
:root[data-theme='light'] .status-pill.removed { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .status-pill.changed { color: color-mix(in srgb, #ffb347 55%, black); }
:root[data-theme='light'] .overlay-chip { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .sort-btn.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .preset-link:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .overlay-chip.missing { color: color-mix(in srgb, #f87171 55%, black); }
</style>
