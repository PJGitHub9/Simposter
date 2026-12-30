<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore, type LibraryGroup } from '@/stores/settings'
import LibraryGroupCard from '@/components/settings/LibraryGroupCard.vue'
import PosterSetupGuide from '@/components/settings/PosterSetupGuide.vue'
import { confirmDialog } from '@/composables/useConfirm'

interface DiscoveredLibrary {
  serverId: string
  serverType: string
  libraryId: string
  libraryName: string
  mediaType: string
}
const discoveredLibraries = ref<DiscoveredLibrary[]>([])

async function fetchDiscoveredLibraries() {
  try {
    const res = await fetch(`${apiBase}/api/media-server/libraries`)
    const data = await res.json()
    discoveredLibraries.value = (data.libraries || []).filter((l: DiscoveredLibrary) => l.serverId !== 'plex-1')
  } catch (e) {
    console.error('Failed to fetch discovered libraries:', e)
  }
}

interface LibraryMapping {
  id: string
  title?: string
  displayName?: string
  autoGenerateEnabled?: boolean
  autoGeneratePresetId?: string | null
  autoGenerateTemplateId?: string | null
}

interface PlexLibrary {
  title: string
  key: string
  type: string
}

interface Preset {
  id: string
  name: string
}

interface Movie {
  key: string
  title: string
  labels?: string[]
}

interface TVShow {
  key: string
  title: string
  labels?: string[]
}

const props = defineProps<{
  // plexUrl/plexToken are read-only here (gating fetchLibraryLabels() below) --
  // the actual Plex Connection card (URL/Token/Test Connection) now lives in
  // Settings -> Media Servers, styled to match what used to be here; see
  // CLAUDE.md's Settings-cleanup Quirk.
  plexUrl: string
  plexToken: string
  libraries: LibraryMapping[]
  tvShowLibraries: LibraryMapping[]
  savedLibraryIds: Set<string>
  savedTvShowLibraryIds: Set<string>
  plexLibraries: PlexLibrary[]
  scanCooldown: boolean
  scanningLibraryId: string | null
  schedulerEnabled: boolean
  schedulerCronExpression: string
  schedulerLibraryIds: string[]
  schedulerNextRun: string | null
  defaultLabelsToRemove: Record<string, string[]>
  defaultTvLabelsToRemove: Record<string, string[]>
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  schedulerChanged?: boolean
  movieLibrariesChanged?: boolean
  tvLibrariesChanged?: boolean
  // The last-SAVED libraryGroups list (not the live store) -- lets each
  // LibraryGroupCard show its own per-field "unsaved" dot instead of only
  // the whole-section yellow border above, which a user can miss when
  // there are several groups and only one of them actually changed.
  initialLibraryGroups?: any[]
  // v1.9.161: the labels to remove as last saved (each library's pop-out marks
  // a change to them unsaved).
  initialLabelsToRemove?: Record<string, string[]>
  initialTvLabelsToRemove?: Record<string, string[]>
  kometaCompatibility: boolean
}>()

const apiBase = getApiBase()
const availablePresets = ref<Record<string, Preset[]>>({})
const presetsLoading = ref(false)

const emit = defineEmits<{
  'update:libraries': [value: LibraryMapping[]]
  'update:tvShowLibraries': [value: LibraryMapping[]]
  'update:schedulerEnabled': [value: boolean]
  'update:schedulerCronExpression': [value: string]
  'update:schedulerLibraryIds': [value: string[]]
  'update:defaultLabelsToRemove': [value: Record<string, string[]>]
  'update:defaultTvLabelsToRemove': [value: Record<string, string[]>]
  'update:kometaCompatibility': [value: boolean]
  'scan-library': [libraryId?: string, forceRefresh?: boolean]
  'save': []
  'library-removed': [libraryId: string]
}>()

// Whether Plex is actually connected right now -- used to hide the handful
// of genuinely Plex-only controls on this page (Scan All Libraries, Default
// Labels to Remove, Kometa Compatibility -- none of these have any effect,
// or any real target to act on, for a Jellyfin/Emby-only install) rather
// than always showing them with just a "Plex only" text tag. The per-group
// Plex/Emby link rows (LibraryGroupCard.vue) have their own identical,
// independent check for the same reason.
// Plex has a URL + token and its main server isn't switched off (Settings -> Media Servers).
const plexConfigured = computed(() =>
  !!(props.plexUrl && props.plexToken) &&
  settingsStore.mediaServers.value.find(s => s.id === 'plex-1')?.enabled !== false
)
// Whether ANY server (Plex, Jellyfin, or Emby) is configured -- matches
// App.vue's identical anyServerConfigured check. Scheduled Scans is no
// longer Plex-only (the scheduler now also covers linked AND standalone
// Jellyfin/Emby-only library groups, see backend/scheduler.py's
// _scan_standalone_nonplex_groups()), so its own gate is broader than the
// genuinely Plex-only controls above (Scan All Libraries, Default Labels to
// Remove, Kometa Compatibility), which stay gated on plexConfigured alone.
const anyServerConfigured = computed(() =>
  plexConfigured.value || settingsStore.mediaServers.value.some(s => s.enabled && s.type !== 'plex')
)

const localLibraries = computed({
  get: () => {
    // Reconstruct the template:preset format for display
    return props.libraries.map(lib => ({
      ...lib,
      autoGeneratePresetId: lib.autoGenerateTemplateId && lib.autoGeneratePresetId
        ? `${lib.autoGenerateTemplateId}:${lib.autoGeneratePresetId.split(':')[1] || lib.autoGeneratePresetId}`
        : lib.autoGeneratePresetId
    }))
  },
  set: (val) => {
    // Parse template:preset format and split into separate fields before emitting
    const parsed = val.map(lib => {
      if (lib.autoGeneratePresetId && lib.autoGeneratePresetId.includes(':')) {
        const [templateId, presetId] = lib.autoGeneratePresetId.split(':')
        return {
          ...lib,
          autoGenerateTemplateId: templateId,
          autoGeneratePresetId: presetId
        }
      }
      return lib
    })
    emit('update:libraries', parsed)
  }
})

const localTvShowLibraries = computed({
  get: () => {
    // Reconstruct the template:preset format for display
    return props.tvShowLibraries.map(lib => ({
      ...lib,
      autoGeneratePresetId: lib.autoGenerateTemplateId && lib.autoGeneratePresetId
        ? `${lib.autoGenerateTemplateId}:${lib.autoGeneratePresetId.split(':')[1] || lib.autoGeneratePresetId}`
        : lib.autoGeneratePresetId
    }))
  },
  set: (val) => {
    // Parse template:preset format and split into separate fields before emitting
    const parsed = val.map(lib => {
      if (lib.autoGeneratePresetId && lib.autoGeneratePresetId.includes(':')) {
        const [templateId, presetId] = lib.autoGeneratePresetId.split(':')
        return {
          ...lib,
          autoGenerateTemplateId: templateId,
          autoGeneratePresetId: presetId
        }
      }
      return lib
    })
    emit('update:tvShowLibraries', parsed)
  }
})

const localSchedulerEnabled = computed({
  get: () => props.schedulerEnabled,
  set: (val) => emit('update:schedulerEnabled', val)
})

const localSchedulerCronExpression = computed({
  get: () => props.schedulerCronExpression,
  set: (val) => emit('update:schedulerCronExpression', val)
})

const localSchedulerLibraryIds = computed({
  get: () => props.schedulerLibraryIds,
  set: (val) => emit('update:schedulerLibraryIds', val)
})

const localKometaCompatibility = computed({
  get: () => props.kometaCompatibility,
  set: (val) => emit('update:kometaCompatibility', val)
})

const localLabelsToRemove = computed({
  get: () => props.defaultLabelsToRemove,
  set: (val) => emit('update:defaultLabelsToRemove', val)
})

const localTvLabelsToRemove = computed({
  get: () => props.defaultTvLabelsToRemove,
  set: (val) => emit('update:defaultTvLabelsToRemove', val)
})

// Force change detection for library automation settings
const updateLibraries = () => {
  // Trigger the computed setter by reassigning the value
  localLibraries.value = [...localLibraries.value]
}

const updateTvShowLibraries = () => {
  // Trigger the computed setter by reassigning the value
  localTvShowLibraries.value = [...localTvShowLibraries.value]
}

const availableLabels = ref<Record<string, string[]>>({})
const labelsLoading = ref(false)

const fetchLibraryLabels = async () => {
  labelsLoading.value = true
  const labels: Record<string, string[]> = {}

  try {
    // Fetch labels for all movie libraries
    for (const lib of props.libraries) {
      if (!lib.id) continue
      try {
        const url = `${apiBase}/api/movies/labels/all?library_id=${encodeURIComponent(lib.id)}`
        const res = await fetch(url)
        if (!res.ok) {
          if (res.status === 404) {
            console.error(`Labels endpoint not found. Please restart the backend server to load new API endpoints.`)
          } else {
            console.error(`Failed to fetch labels for movie library ${lib.id}: HTTP ${res.status}`)
          }
          continue
        }
        const contentType = res.headers.get('content-type')
        if (!contentType || !contentType.includes('application/json')) {
          console.error(`Failed to fetch labels for movie library ${lib.id}: Expected JSON, got ${contentType}`)
          const text = await res.text()
          console.error('Response:', text.substring(0, 200))
          continue
        }
        const data = await res.json()
        labels[lib.id] = data.labels || []
      } catch (e) {
        console.error(`Failed to fetch labels for movie library ${lib.id}:`, e)
      }
    }

    // Fetch labels for all TV show libraries
    for (const lib of props.tvShowLibraries) {
      if (!lib.id) continue
      try {
        const url = `${apiBase}/api/tv-shows/labels/all?library_id=${encodeURIComponent(lib.id)}`
        const res = await fetch(url)
        if (!res.ok) {
          if (res.status === 404) {
            console.error(`Labels endpoint not found. Please restart the backend server to load new API endpoints.`)
          } else {
            console.error(`Failed to fetch labels for TV library ${lib.id}: HTTP ${res.status}`)
          }
          continue
        }
        const contentType = res.headers.get('content-type')
        if (!contentType || !contentType.includes('application/json')) {
          console.error(`Failed to fetch labels for TV library ${lib.id}: Expected JSON, got ${contentType}`)
          const text = await res.text()
          console.error('Response:', text.substring(0, 200))
          continue
        }
        const data = await res.json()
        labels[lib.id] = data.labels || []
      } catch (e) {
        console.error(`Failed to fetch labels for TV library ${lib.id}:`, e)
      }
    }

    // Force reactivity update by replacing the entire object
    availableLabels.value = { ...labels }
  } finally {
    labelsLoading.value = false
  }
}

// Labels ticked for one Plex library. A library id is looked up in both lists
// (the setup wizard stored TV libraries in the movie list), matching the backend.
const labelsForLibrary = (libraryId: string): string[] => {
  const movie = localLabelsToRemove.value?.[libraryId] || []
  const tv = localTvLabelsToRemove.value?.[libraryId] || []
  return [...new Set([...movie, ...tv])]
}

// The same, as last saved; undefined until the page has a saved copy.
const savedLabelsForLibrary = (libraryId: string): string[] | undefined => {
  if (!props.initialLabelsToRemove && !props.initialTvLabelsToRemove) return undefined
  const movie = props.initialLabelsToRemove?.[libraryId] || []
  const tv = props.initialTvLabelsToRemove?.[libraryId] || []
  return [...new Set([...movie, ...tv])]
}

// Discard in a library's pop-out: its labels go back to the saved lists.
const resetLibraryLabels = (libraryId: string) => {
  const movie = { ...(localLabelsToRemove.value || {}) }
  const tv = { ...(localTvLabelsToRemove.value || {}) }
  for (const [map, saved] of [[movie, props.initialLabelsToRemove], [tv, props.initialTvLabelsToRemove]] as const) {
    const list = saved?.[libraryId]
    // An empty list that was saved goes back as one, or the page still shows unsaved changes (v1.9.165).
    if (list) map[libraryId] = [...list]
    else delete map[libraryId]
  }
  localLabelsToRemove.value = movie
  localTvLabelsToRemove.value = tv
}

// Unticking removes the label from both lists; ticking adds it to the list for
// the library's own type. New objects are emitted so the page sees the change.
const toggleLibraryLabel = (libraryId: string, label: string, isTv: boolean) => {
  const movie = { ...(localLabelsToRemove.value || {}) }
  const tv = { ...(localTvLabelsToRemove.value || {}) }
  if (labelsForLibrary(libraryId).includes(label)) {
    // An emptied list is dropped, so ticking then unticking leaves nothing changed.
    for (const [map, saved] of [[movie, props.initialLabelsToRemove], [tv, props.initialTvLabelsToRemove]] as const) {
      if (!map[libraryId]) continue
      const left = map[libraryId].filter(l => l !== label)
      if (left.length || saved?.[libraryId]) map[libraryId] = left
      else delete map[libraryId]
    }
  } else if (isTv) {
    tv[libraryId] = [...(tv[libraryId] || []), label]
  } else {
    movie[libraryId] = [...(movie[libraryId] || []), label]
  }
  localLabelsToRemove.value = movie
  localTvLabelsToRemove.value = tv
}

// The scan schedule picks library GROUPS ("group:<id>"), covering every server
// in each group. Older saved selections were bare Plex library ids; a group is
// shown as selected when its Plex library is in such a list, and the first
// change rewrites the selection in the group form.
const isLibrarySelected = (entryId: string) => {
  if (localSchedulerLibraryIds.value.includes(entryId)) return true
  const opt = availableLibrariesForScheduler.value.find(o => o.id === entryId)
  return !!opt?.plexLibraryId && localSchedulerLibraryIds.value.includes(opt.plexLibraryId)
}

const toggleLibrarySelection = (entryId: string) => {
  const selected = new Set(availableLibrariesForScheduler.value.filter(o => isLibrarySelected(o.id)).map(o => o.id))
  if (selected.has(entryId)) selected.delete(entryId)
  else selected.add(entryId)
  localSchedulerLibraryIds.value = [...selected]
}

// ── Unified Library Groups (replaces the old separate "Plex-anchored card" /
// "Jellyfin/Emby-Only Libraries" sections) ──────────────────────────────────
// A LibraryGroup is just a LibraryGroup -- it can have a Plex member, a
// Jellyfin/Emby member, both, or (while being built) none at all. The one
// remaining wrinkle: backend automation (auto_generate.py/webhooks.py/
// scheduler.py) still reads plex.libraryMappings/tvShowLibraryMappings
// directly for a Plex library's own settings, not LibraryGroup -- so a group
// with a Plex member needs BOTH updated together, in lockstep, every time.
const settingsStore = useSettingsStore()

// Deliberately no explicit `: LibraryMapping` return annotation -- that would
// widen the object to the interface's own optional-key shape, which conflicts
// with localLibraries/localTvShowLibraries' computed setter (its inferred
// element type requires autoGeneratePresetId to be a present key, even though
// it's optional on the interface). Letting TS infer the literal object type
// instead keeps the key always-present, matching what's actually assigned.
function newMappingEntry(id: string, title: string, group: LibraryGroup) {
  return {
    id,
    title,
    displayName: group.name || title,
    autoGenerateEnabled: !!group.autoGenerateEnabled,
    autoGeneratePresetId: group.autoGeneratePresetId ?? null,
    autoGenerateTemplateId: group.autoGenerateTemplateId ?? null,
  }
}

// Backfills a LibraryGroup for any Plex mapping that doesn't already have one
// -- covers existing installs whose libraries predate this unified model, or
// a library added via the settings API directly. Runs on mount and whenever
// the mapping arrays change; naturally idempotent (a no-op once every
// mapping already has a group).
function ensureGroupsForMappings() {
  const ensureFor = (mappings: LibraryMapping[], mediaType: 'movie' | 'tv') => {
    let current = settingsStore.libraryGroups.value
    let changed = false
    for (const lib of mappings) {
      if (!lib.id) continue
      const exists = current.some(g =>
        g.mediaType === mediaType && g.members.some(m => m.serverId === 'plex-1' && m.libraryId === String(lib.id))
      )
      if (!exists) {
        current = [...current, {
          id: `group-${mediaType}-${lib.id}`,
          name: lib.displayName || lib.title || String(lib.id),
          mediaType,
          members: [{ serverId: 'plex-1', libraryId: String(lib.id), libraryName: lib.displayName || lib.title }],
          autoGenerateEnabled: !!lib.autoGenerateEnabled,
          autoGeneratePresetId: lib.autoGeneratePresetId ?? null,
          autoGenerateTemplateId: lib.autoGenerateTemplateId ?? null,
          labelsToRemove: [],
        }]
        changed = true
      }
    }
    if (changed) settingsStore.libraryGroups.value = current
  }
  ensureFor(localLibraries.value, 'movie')
  ensureFor(localTvShowLibraries.value, 'tv')
}

interface UnifiedCard { key: string; group: LibraryGroup; mappingIdx: number | null }

function buildUnifiedCards(mappings: LibraryMapping[], mediaType: 'movie' | 'tv'): UnifiedCard[] {
  const allGroups = settingsStore.libraryGroups.value.filter(g => g.mediaType === mediaType)
  const cards: UnifiedCard[] = []
  const usedGroupIds = new Set<string>()

  // Key is ALWAYS group-{id} -- stable across a group gaining/losing its
  // Plex mapping, never mapping-{lib.id}. A prior version keyed the two
  // branches differently, which meant Vue's v-for saw a genuinely different
  // key the instant a Plex library got linked (a group transitions from the
  // second loop below to this one) -- forcing a full LibraryGroupCard.vue
  // component DESTROY+RECREATE, not just a re-render, wiping any in-progress
  // local state on it (a Jellyfin/Emby picker selection not yet submitted,
  // an open name-edit, etc.) at exactly the moment a user is most likely to
  // still be mid-edit (picking Plex, then immediately picking Jellyfin for
  // the same new group). A real, reported symptom this contributed to: a
  // freshly-created group ending up with neither library actually linked
  // after saving.
  mappings.forEach((lib, idx) => {
    if (!lib.id) return
    const group = allGroups.find(g => g.members.some(m => m.serverId === 'plex-1' && m.libraryId === String(lib.id)))
    if (!group) return // backfilled by ensureGroupsForMappings() on the next tick
    usedGroupIds.add(group.id)
    cards.push({ key: `group-${group.id}`, group, mappingIdx: idx })
  })

  allGroups.forEach(g => {
    if (usedGroupIds.has(g.id)) return
    cards.push({ key: `group-${g.id}`, group: g, mappingIdx: null })
  })

  return cards
}

const movieUnifiedCards = computed(() => buildUnifiedCards(localLibraries.value, 'movie'))
const tvUnifiedCards = computed(() => buildUnifiedCards(localTvShowLibraries.value, 'tv'))

const usedPlexMovieLibraryIds = computed(() => new Set(localLibraries.value.map(l => String(l.id)).filter(Boolean)))
const usedPlexTvLibraryIds = computed(() => new Set(localTvShowLibraries.value.map(l => String(l.id)).filter(Boolean)))

function addNewGroup(mediaType: 'movie' | 'tv') {
  const id = `group-${mediaType}-new-${Date.now()}`
  settingsStore.libraryGroups.value = [...settingsStore.libraryGroups.value, {
    id,
    name: '',
    mediaType,
    members: [],
    autoGenerateEnabled: false,
    autoGeneratePresetId: null,
    autoGenerateTemplateId: null,
    labelsToRemove: [],
  }]
}

function onLinkPlex(mediaType: 'movie' | 'tv', group: LibraryGroup, key: string, title: string) {
  // This function's ONLY job is the localLibraries/localTvShowLibraries side
  // (the plain mapping-array entry) -- LibraryGroupCard.vue's own linkPlex()
  // ALREADY writes the new member directly into settingsStore.libraryGroups
  // itself, synchronously, before it ever emits link-plex up to here. A
  // prior version of this function ALSO wrote to libraryGroups a second
  // time, reasoning (wrongly) that nothing else did -- a genuine regression,
  // not a fix: two independent writers racing to update the same group
  // based on two different snapshots of it is exactly what caused a group
  // to end up with duplicate/lost members depending on timing. Single
  // writer (the child) for libraryGroups; this function only ever owns the
  // mapping-array side, which the child has no reason to know about.
  const target = mediaType === 'movie' ? localLibraries : localTvShowLibraries
  target.value = [...target.value, newMappingEntry(key, title, group)]
}

async function onUnlinkPlex(mediaType: 'movie' | 'tv', group: LibraryGroup) {
  // Every plex-1 member, not just the first -- self-healing for a group
  // already corrupted by the pre-fix onLinkPlex() double-click race (a
  // group is only ever meant to have one Plex member; the guard in
  // onLinkPlex() above prevents a NEW one, but this needs to actually clean
  // up whatever already got added before that guard existed, since the
  // group's own "Link a Plex library..." picker stays hidden -- and the
  // picker/chip UI only ever showed the FIRST one anyway -- for as long as
  // ANY plex-1 member remains, so there was previously no way to reach a
  // second, hidden duplicate through the normal UI at all).
  const plexMembers = group.members.filter(m => m.serverId === 'plex-1')
  if (!plexMembers.length) return
  const target = mediaType === 'movie' ? localLibraries : localTvShowLibraries
  const savedIds = mediaType === 'movie' ? props.savedLibraryIds : props.savedTvShowLibraryIds
  const plexLibraryIds = new Set(plexMembers.map(m => m.libraryId))
  const toRemove = target.value.filter(l => l.id && plexLibraryIds.has(String(l.id)))
  if (toRemove.length) {
    const anySaved = toRemove.some(l => savedIds.has(String(l.id)))
    if (anySaved) {
      const label = toRemove.length > 1
        ? `these ${toRemove.length} libraries`
        : `"${toRemove[0]!.displayName || toRemove[0]!.title || toRemove[0]!.id}"`
      if (!(await confirmDialog({
        title: `Remove ${label}?`,
        message: 'This also deletes cached posters/labels and pending retry-queue entries once you save (History is kept).',
        confirmLabel: 'Remove',
        danger: true,
        impact: { undoable: false },
      }))) {
        return
      }
    }
    target.value = target.value.filter(l => !(l.id && plexLibraryIds.has(String(l.id))))
    for (const lib of toRemove) {
      if (lib.id && savedIds.has(String(lib.id))) emit('library-removed', String(lib.id))
    }
  }
  const remainingMembers = group.members.filter(m => m.serverId !== 'plex-1')
  if (remainingMembers.length === 0) {
    settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.filter(g => g.id !== group.id)
  } else {
    settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.map(g => g.id === group.id ? { ...g, members: remainingMembers } : g)
  }
}

async function onRemoveGroup(mediaType: 'movie' | 'tv', group: LibraryGroup) {
  const plexMember = group.members.find(m => m.serverId === 'plex-1')
  if (plexMember) {
    const target = mediaType === 'movie' ? localLibraries : localTvShowLibraries
    const savedIds = mediaType === 'movie' ? props.savedLibraryIds : props.savedTvShowLibraryIds
    const idx = target.value.findIndex(l => String(l.id) === plexMember.libraryId)
    if (idx === -1) return
    const lib = target.value[idx]
    const wasSaved = lib?.id && savedIds.has(String(lib.id))
    const label = lib!.displayName || lib!.title || lib!.id
    const extra = group.members.length > 1 ? ' and its linked libraries' : ''
    if (!(await confirmDialog({
      title: `Remove "${label}"${extra}?`,
      message: 'This also deletes its cached posters/labels and pending retry-queue entries once you save (History is kept).',
      confirmLabel: 'Remove',
      danger: true,
      impact: { undoable: false },
    }))) {
      return
    }
    target.value = target.value.filter((_, i) => i !== idx)
    if (wasSaved && lib?.id) emit('library-removed', String(lib.id))
  }
  settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.filter(g => g.id !== group.id)
}

function onUpdateMapping(mediaType: 'movie' | 'tv', idx: number, patch: Partial<LibraryMapping>) {
  const target = mediaType === 'movie' ? localLibraries : localTvShowLibraries
  const libs = [...target.value]
  const lib = libs[idx]
  if (!lib) return
  libs[idx] = { ...lib, ...patch }
  target.value = libs
}

function onScanPlex(mediaType: 'movie' | 'tv', idx: number) {
  const target = mediaType === 'movie' ? localLibraries : localTvShowLibraries
  const lib = target.value[idx]
  if (lib?.id) emit('scan-library', lib.id)
}

const availableLibrariesForScheduler = computed(() =>
  settingsStore.libraryGroups.value
    .filter(g => g.members.length > 0)
    .map(g => ({
      id: `group:${g.id}`,
      name: g.name || g.members[0]?.libraryName || g.id,
      type: g.mediaType === 'tv' ? 'TV' : 'Movie',
      plexLibraryId: g.members.find(m => m.serverId === 'plex-1')?.libraryId || '',
    }))
)

const formatNextRunTime = (timestamp: string | null) => {
  if (!timestamp) return 'Not scheduled'
  try {
    const date = new Date(timestamp)
    return date.toLocaleString()
  } catch {
    return timestamp
  }
}

const fetchPresets = async () => {
  presetsLoading.value = true
  try {
    const res = await fetch(`${apiBase}/api/presets`)
    if (res.ok) {
      availablePresets.value = await res.json()
    }
  } catch (e) {
    console.error('Failed to fetch presets:', e)
  } finally {
    presetsLoading.value = false
  }
}

// Get all presets flattened for dropdown
const allPresets = computed(() => {
  const presets: Preset[] = []
  Object.entries(availablePresets.value).forEach(([templateId, templateData]) => {
    // Kometa is a collections-only template; auto-generate renders movie/TV posters.
    // Thumb art and title card presets aren't posters (v1.9.89).
    if (templateId === 'kometa' || templateId === 'thumbart' || templateId === 'titlecard') return
    const templatePresets = (templateData as any).presets
    if (Array.isArray(templatePresets)) {
      templatePresets.forEach(preset => {
        presets.push({
          id: `${templateId}:${preset.id}`,
          name: templateId === 'uniformlogo' ? preset.name : `${templateId} - ${preset.name}`
        })
      })
    }
  })
  return presets
})

// Media Mirror / Overlay Refresh status per group, shown on each card. Those
// settings live on each group's own pages; this only reads them.
const groupStatus = ref<Record<string, any>>({})
const loadGroupStatus = async () => {
  try {
    const res = await fetch(`${apiBase}/api/media-server/library-groups/status`)
    if (res.ok) groupStatus.value = (await res.json()).groups || {}
  } catch {
    // the cards just leave the status out
  }
}
onMounted(loadGroupStatus)

onMounted(async () => {
  fetchPresets()
  fetchDiscoveredLibraries()
  ensureGroupsForMappings()
  // Fetch labels if we have Plex credentials and libraries
  if (props.plexUrl && props.plexToken && (props.libraries.length > 0 || props.tvShowLibraries.length > 0)) {
    await fetchLibraryLabels()
  }
})

// Watch for any changes that should trigger a label refetch
watch(
  [
    () => props.libraries,
    () => props.tvShowLibraries,
    () => props.plexUrl,
    () => props.plexToken
  ],
  () => {
    ensureGroupsForMappings()
    // Only fetch if we have credentials and at least one library
    if (props.plexUrl && props.plexToken && (props.libraries.length > 0 || props.tvShowLibraries.length > 0)) {
      fetchLibraryLabels()
    }
  },
  { deep: true }
)


// Poster setup guide (v1.9.47). It saves the settings itself; reload so this
// page's own copies of the library settings aren't stale (and can't overwrite it).
const showPosterGuide = ref(false)
const groupsWithMembers = computed(() => settingsStore.libraryGroups.value.some(g => (g.members || []).length > 0))
function onPosterGuideClose(saved: boolean) {
  showPosterGuide.value = false
  if (saved) window.location.reload()
}
</script>

<template>
  <div class="tab-content">
    <h2>Libraries</h2>

    <p class="plex-connection-hint">
      Manage your media servers in <router-link to="/settings?tab=media-servers">Settings → Media Servers</router-link>.
    </p>

    <!-- v2.2.0 release 3: each library's "Walk me through it" is the guide; this older one folds under Advanced. -->
    <details v-if="groupsWithMembers" class="fold adv-fold">
      <summary>
        <span class="fold-name">Advanced: poster setup guide for every library</span>
        <span class="fold-what">Each library's Walk me through it, under Artwork, asks the same questions for one library</span>
      </summary>
      <div class="fold-body">
        <div class="guide-row">
          <div>
            <strong>Poster setup guide</strong>
            <span>A few questions per library: new titles, Radarr/Sonarr webhooks, MediUX or your own design first, overlays.</span>
          </div>
          <button type="button" class="guide-btn" @click="showPosterGuide = true">Open guide</button>
        </div>
      </div>
    </details>
    <PosterSetupGuide v-if="showPosterGuide" @close="onPosterGuideClose" />

    <div v-if="plexConfigured" :class="['kometa-row', { 'section-unsaved': changed?.labels }]">
      <label class="checkbox-label">
        <input type="checkbox" v-model="localKometaCompatibility" />
        <span>Kometa compatibility</span> <span class="plex-only-tag">Plex only</span>
      </label>
      <p class="section-description">Removes Kometa's "Overlay" label when a poster is sent to Plex. Other labels to remove: Edit on a group below.</p>
    </div>

    <div v-if="plexConfigured" class="scan-all-row">
      <button
        @click="emit('scan-library')"
        :disabled="scanCooldown"
        class="secondary"
      >
        {{ scanCooldown ? 'Scanning...' : 'Scan All Libraries' }}
      </button>
      <button
        @click="emit('scan-library', undefined, true)"
        :disabled="scanCooldown"
        class="secondary-small"
        title="Scans skip art that's already cached. Use this after changing posters directly in Plex, to download everything again."
      >
        {{ scanCooldown ? 'Scanning...' : 'Scan and re-download all art' }}
      </button>
    </div>

    <!-- Libraries Grid -- two main groups, Movies and TV Shows. Each one lists
         Library Groups: a group can contain any combination of Plex/Jellyfin/
         Emby libraries -- one of any of them, several, or (mid-setup) none
         yet. There's no separate "Jellyfin/Emby-only" section anymore; a
         group with no Plex member is just a group like any other. -->
    <div class="libraries-grid">
      <!-- Movie Libraries -->
      <div :class="['section', { 'section-unsaved': movieLibrariesChanged || changed?.labels }]">
        <div class="section-header-inline">
          <h3>Movie Libraries</h3>
          <button @click="addNewGroup('movie')" class="secondary-small">
            + New Group
          </button>
        </div>

        <LibraryGroupCard
          v-for="card in movieUnifiedCards"
          :key="card.key"
          :group="card.group"
          :initial-group="(props.initialLibraryGroups || []).find(g => g && g.id === card.group.id) || null"
          media-type="movie"
          :discovered="discoveredLibraries"
          :plex-libraries="plexLibraries"
          :used-plex-library-ids="usedPlexMovieLibraryIds"
          :all-presets="allPresets"
          :mapping="card.mappingIdx !== null ? localLibraries[card.mappingIdx] : undefined"
          :saved-library-ids="savedLibraryIds"
          :available-labels="card.mappingIdx !== null ? (availableLabels[localLibraries[card.mappingIdx]!.id] || []) : []"
          :remove-labels="card.mappingIdx !== null ? labelsForLibrary(String(localLibraries[card.mappingIdx]!.id)) : []"
          :kometa-compatibility="localKometaCompatibility"
          :labels-loading="labelsLoading"
          @toggle-label="label => card.mappingIdx !== null && toggleLibraryLabel(String(localLibraries[card.mappingIdx]!.id), label, false)"
          :saved-remove-labels="card.mappingIdx !== null ? savedLabelsForLibrary(String(localLibraries[card.mappingIdx]!.id)) : undefined"
          @reset-labels="card.mappingIdx !== null && resetLibraryLabels(String(localLibraries[card.mappingIdx]!.id))"
          @refresh-labels="fetchLibraryLabels"
          :scan-cooldown="scanCooldown"
          :scanning-library-id="scanningLibraryId"
          :status="groupStatus[card.group.id] || null"
          @link-plex="(key, title) => onLinkPlex('movie', card.group, key, title)"
          @unlink-plex="onUnlinkPlex('movie', card.group)"
          @update:mapping="patch => card.mappingIdx !== null && onUpdateMapping('movie', card.mappingIdx, patch)"
          @scan-plex="card.mappingIdx !== null && onScanPlex('movie', card.mappingIdx)"
          :can-save="unsavedChanges"
          @save="emit('save')"
          @remove-group="onRemoveGroup('movie', card.group)"
        />
        <p v-if="!movieUnifiedCards.length" class="no-labels-hint">
          No movie library groups yet — click "+ New Group" to add one.
        </p>
      </div>

      <!-- TV Show Libraries -->
      <div :class="['section', { 'section-unsaved': tvLibrariesChanged || changed?.labels }]">
        <div class="section-header-inline">
          <h3>TV Show Libraries</h3>
          <button @click="addNewGroup('tv')" class="secondary-small">
            + New Group
          </button>
        </div>

        <LibraryGroupCard
          v-for="card in tvUnifiedCards"
          :key="card.key"
          :group="card.group"
          :initial-group="(props.initialLibraryGroups || []).find(g => g && g.id === card.group.id) || null"
          media-type="tv"
          :discovered="discoveredLibraries"
          :plex-libraries="plexLibraries"
          :used-plex-library-ids="usedPlexTvLibraryIds"
          :all-presets="allPresets"
          :mapping="card.mappingIdx !== null ? localTvShowLibraries[card.mappingIdx] : undefined"
          :saved-library-ids="savedTvShowLibraryIds"
          :available-labels="card.mappingIdx !== null ? (availableLabels[localTvShowLibraries[card.mappingIdx]!.id] || []) : []"
          :remove-labels="card.mappingIdx !== null ? labelsForLibrary(String(localTvShowLibraries[card.mappingIdx]!.id)) : []"
          :kometa-compatibility="localKometaCompatibility"
          :labels-loading="labelsLoading"
          @toggle-label="label => card.mappingIdx !== null && toggleLibraryLabel(String(localTvShowLibraries[card.mappingIdx]!.id), label, true)"
          :saved-remove-labels="card.mappingIdx !== null ? savedLabelsForLibrary(String(localTvShowLibraries[card.mappingIdx]!.id)) : undefined"
          @reset-labels="card.mappingIdx !== null && resetLibraryLabels(String(localTvShowLibraries[card.mappingIdx]!.id))"
          @refresh-labels="fetchLibraryLabels"
          :scan-cooldown="scanCooldown"
          :scanning-library-id="scanningLibraryId"
          :status="groupStatus[card.group.id] || null"
          @link-plex="(key, title) => onLinkPlex('tv', card.group, key, title)"
          @unlink-plex="onUnlinkPlex('tv', card.group)"
          @update:mapping="patch => card.mappingIdx !== null && onUpdateMapping('tv', card.mappingIdx, patch)"
          @scan-plex="card.mappingIdx !== null && onScanPlex('tv', card.mappingIdx)"
          :can-save="unsavedChanges"
          @save="emit('save')"
          @remove-group="onRemoveGroup('tv', card.group)"
        />
        <p v-if="!tvUnifiedCards.length" class="no-labels-hint">
          No TV show library groups yet — click "+ New Group" to add one.
        </p>
      </div>
    </div>

    <!-- Scheduled Scans -- covers Plex and/or Jellyfin and/or Emby (the
         scheduler scans configured Plex libraries by the checklist below,
         PLUS every linked and standalone Jellyfin/Emby library group
         automatically, same as the manual "Scan" button already does per
         group -- backend/scheduler.py's _scan_linked_libraries_for_
         scheduled_scan()/_scan_standalone_nonplex_groups()). Only hidden
         when nothing at all is configured yet, matching this page's own
         established "state the real limitation, don't just show nothing"
         convention for the genuine no-server case. -->
    <div v-if="!anyServerConfigured" class="section">
      <h3>Scheduled Scans</h3>
      <p class="section-description" style="margin: 0;">
        Connect a media server above (or in Settings → Media Servers) before setting up a scan schedule.
      </p>
    </div>
    <div v-else :class="['section', { 'section-unsaved': schedulerChanged }]">
      <h3>Scheduled scans</h3>

      <div class="scheduler-header">
        <label class="checkbox-label">
          <input type="checkbox" v-model="localSchedulerEnabled" />
          <span>Scan on a schedule</span>
        </label>

        <div v-if="localSchedulerEnabled" class="cron-input-inline">
          <label>
            <span class="label-text">Cron expression</span>
            <input
              v-model="localSchedulerCronExpression"
              type="text"
              placeholder="0 2 * * *"
            />
            <span class="help-text">
              "0 2 * * *" is daily at 2 AM.
            </span>
          </label>
        </div>
      </div>

      <div v-if="localSchedulerEnabled" class="scheduler-config settings-sub">
        <div class="library-selection">
          <span class="label-text">Libraries to Scan</span>
          <span class="help-text">
            None ticked: every library. A group is scanned on every server in it.
          </span>

          <div class="library-checkboxes-horizontal">
            <label
              v-for="lib in availableLibrariesForScheduler"
              :key="lib.id"
              class="checkbox-label"
            >
              <input
                type="checkbox"
                :checked="isLibrarySelected(lib.id)"
                @change="toggleLibrarySelection(lib.id)"
              />
              <span>{{ lib.name }} <span class="lib-type">({{ lib.type }})</span></span>
            </label>
          </div>
        </div>

        <div v-if="schedulerNextRun" class="next-run">
          <strong>Next Run:</strong> {{ formatNextRunTime(schedulerNextRun) }}
        </div>
      </div>
    </div>

    <div class="actions">
      <button @click="emit('save')" class="primary" :disabled="!unsavedChanges">
        {{ unsavedChanges ? 'Save Changes' : 'No Changes' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.guide-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 0 0 14px; padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px; }
.guide-row div { display: flex; flex-direction: column; gap: 2px; }
.guide-row span { font-size: var(--fs-caption); color: var(--text-secondary); }
.guide-btn { padding: 7px 14px; border-radius: 8px; border: 1px solid var(--accent); background: transparent; color: var(--accent); cursor: pointer; white-space: nowrap; }
.kometa-row {
  margin-bottom: 14px;
  padding: 12px 16px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.02);
}
.kometa-row .section-description { margin: 4px 0 0; }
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

h4 {
  margin-top: 0;
  margin-bottom: 12px;
  color: var(--text-secondary);
  font-size: var(--fs-lead);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 24px;
  transition: border-color 0.2s, background 0.2s;
}

.section-unsaved {
  border-color: rgba(255, 193, 7, 0.5);
  background: rgba(255, 193, 7, 0.05);
}

/* Used by the "Default Labels to Remove" section's descriptive paragraphs but
   never actually defined here -- borrowed from CleanupTab.vue's own
   identically-named class, which (being scoped) never applied across the
   component boundary. Left as plain unstyled <p> text until now. */
.section-description {
  color: var(--text-muted);
  font-size: var(--fs-body);
  margin-bottom: 20px;
  line-height: 1.5;
}

.section-description:last-child {
  margin-bottom: 0;
}

/* Small honest-disclosure tag for settings that genuinely only affect Plex --
   matches this app's established "state the real limitation plainly" style
   (see Media Servers' own multi-Plex-send disclosure) rather than a fancier
   badge component. */
.plex-only-tag {
  display: inline-block;
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 5px;
  background: rgba(229, 160, 13, 0.12);
  color: #e5a00d;
  vertical-align: middle;
  margin-left: 4px;
}

.plex-connection-hint {
  color: var(--text-secondary);
  font-size: var(--fs-small);
  margin: -8px 0 20px 0;
}

.plex-connection-hint a {
  color: var(--accent);
}

.scan-all-row {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}

.scheduler-header {
  display: flex;
  gap: 24px;
  align-items: flex-start;
  margin-bottom: 16px;
}

.cron-input-inline {
  flex: 1;
  max-width: 400px;
}

.cron-input-inline label {
  margin-bottom: 0;
}

.cron-input-inline input {
  width: 100%;
}

.libraries-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-bottom: 24px;
}

.libraries-grid .section {
  margin-bottom: 0;
}

/* Phones and narrow windows: Movie and TV libraries one above the other. */
@media (max-width: 900px) {
  .libraries-grid { grid-template-columns: minmax(0, 1fr); gap: 14px; }
}

.section-header-inline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.section-header-inline h3 {
  margin: 0;
}

label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 0;
}

.label-text {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.help-text {
  font-size: var(--fs-caption);
  color: var(--text-muted);
  margin-top: -2px;
  line-height: 1.3;
}

input[type="text"],
input[type="password"],
select {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
}

input[type="text"]:disabled,
input[type="password"]:disabled,
select:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.checkbox-label {
  flex-direction: row;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}

.checkbox-label input[type="checkbox"] {
  width: auto;
  cursor: pointer;
}

.checkbox-label span {
  font-weight: 500;
  color: var(--text-primary);
}

.no-labels-hint {
  font-size: var(--fs-meta);
  color: var(--text-muted);
  font-style: italic;
  margin: 0;
}

button.secondary-small {
  padding: 6px 12px;
  font-size: var(--fs-meta);
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

button.secondary-small:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--accent);
}

button.secondary-small:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.scan-buttons {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.scheduler-config {
  display: flex;
  flex-direction: column;
  gap: 16px;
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

.library-selection {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.library-checkboxes {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
}

.library-checkboxes .checkbox-label {
  margin-bottom: 0;
}

.library-checkboxes-horizontal {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
  padding: 16px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
}

.library-checkboxes-horizontal .checkbox-label {
  margin-bottom: 0;
}

.lib-type {
  color: var(--text-muted);
  font-size: var(--fs-meta);
}

.status-message {
  padding: 12px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: var(--fs-body);
  color: var(--text-secondary);
  margin-top: 12px;
}

.actions {
  display: flex;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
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

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Labels Styles */
.labels-loading {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px;
  background: rgba(61, 214, 183, 0.05);
  border-radius: 10px;
  margin: 16px 0;
  color: var(--text-secondary);
  font-size: var(--fs-body);
}

.labels-loading .spinner {
  animation: spin 1s linear infinite;
  color: var(--accent);
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.no-labels {
  padding: 20px;
  text-align: center;
}

.no-labels p {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--fs-body);
}

.refresh-labels-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text-primary);
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease, opacity 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
  white-space: nowrap;
}

.refresh-labels-btn:hover:not(:disabled) {
  background: rgba(61, 214, 183, 0.1);
  border-color: var(--accent);
}

.refresh-labels-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.refresh-labels-btn svg {
  color: var(--accent);
  flex-shrink: 0;
}

.library-labels-section {
  margin-bottom: 24px;
  padding-bottom: 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.library-labels-section:last-child {
  border-bottom: none;
  margin-bottom: 0;
  padding-bottom: 0;
}

.library-labels-title {
  margin: 0 0 12px 0;
  font-size: var(--fs-body);
  font-weight: 600;
  color: #eef2ff;
  display: flex;
  align-items: center;
  gap: 8px;
}

.library-type-badge {
  font-size: var(--fs-caption);
  padding: 2px 8px;
  border-radius: 6px;
  font-weight: 600;
  margin-left: auto;
}

.library-type-badge.movie {
  background: rgba(91, 141, 238, 0.15);
  color: #7b9bff;
  border: 1px solid rgba(91, 141, 238, 0.3);
}

.library-type-badge.show {
  background: rgba(255, 152, 0, 0.15);
  color: #ffb74d;
  border: 1px solid rgba(255, 152, 0, 0.3);
}

.no-labels-message {
  margin: 0;
  padding: 12px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  color: var(--text-muted);
  font-size: var(--fs-small);
  font-style: italic;
}

.labels-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 10px;
}

.label-checkbox {
  flex-direction: row;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.02);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.label-checkbox:hover {
  background: rgba(61, 214, 183, 0.08);
  border-color: rgba(61, 214, 183, 0.3);
}

.label-checkbox input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
  margin: 0;
}

.label-checkbox span {
  font-size: var(--fs-small);
  color: var(--text-primary);
  user-select: none;
}


/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
.section.section-unsaved {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .plex-only-tag { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .plex-connection-hint a { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .next-run strong { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .labels-loading .spinner { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .refresh-labels-btn svg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .library-labels-title { color: var(--text-primary); }
:root[data-theme='light'] .library-type-badge.movie { color: color-mix(in srgb, #7b9bff 55%, black); }
:root[data-theme='light'] .library-type-badge.show { color: color-mix(in srgb, #ffb74d 55%, black); }
</style>
