<script setup lang="ts">
import { computed, nextTick, ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore, type LibraryGroup } from '@/stores/settings'
import LibraryGroupCard from '@/components/settings/LibraryGroupCard.vue'
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import PosterSetupGuide from '@/components/settings/PosterSetupGuide.vue'
import { confirmDialog } from '@/composables/useConfirm'
import { fittingArrId } from '@/services/arrWebhook'
import PlexLabelsCard from '@/components/settings/PlexLabelsCard.vue'
import WhenSendingCard from '@/components/settings/WhenSendingCard.vue'
import LibraryGroupsTable from '@/components/settings/LibraryGroupsTable.vue'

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
  // Settings -> Connections, styled to match what used to be here; see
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
  schedulerNextRun: string | null
  defaultLabelsToRemove: Record<string, string[]>
  defaultTvLabelsToRemove: Record<string, string[]>
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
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
  labelToAdd: string
  sendLogosToPlex: boolean
}>()

const apiBase = getApiBase()
const availablePresets = ref<Record<string, Preset[]>>({})
const presetsLoading = ref(false)

const emit = defineEmits<{
  'update:libraries': [value: LibraryMapping[]]
  'update:tvShowLibraries': [value: LibraryMapping[]]
  'update:labelToAdd': [value: string]
  'update:sendLogosToPlex': [value: boolean]
  'update:defaultLabelsToRemove': [value: Record<string, string[]>]
  'update:defaultTvLabelsToRemove': [value: Record<string, string[]>]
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
// Plex has a URL + token and its main server isn't switched off (Settings -> Connections).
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
    console.error('Failed to fetch designs:', e)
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

// Media Mirror / Overlay check status per group, shown on each card. Those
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

// A server added, changed or removed and saved while this page was built already.
watch(() => JSON.stringify(settingsStore.savedServerUrls.value), () => { void fetchDiscoveredLibraries() })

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

// The list of groups, or one group's page (?group=<id>, so Back returns to the list).
const route = useRoute()
const router = useRouter()
const selected = computed<string>({
  get: () => {
    const id = String(route.query.group || '')
    return settingsStore.libraryGroups.value.some(g => g.id === id) ? id : ''
  },
  set: id => {
    if (id === selected.value) return
    const query: Record<string, any> = { ...route.query, tab: 'libraries' }
    if (id) query.group = id
    else delete query.group
    void router.push({ query })
    nextTick(() => { for (const el of [document.scrollingElement, document.querySelector('.main-pane')]) if (el) el.scrollTop = 0 })
  },
})
// A new group left as it was made (no library, no name) is dropped, not saved empty.
watch(() => String(route.query.group || ''), (_now, before) => {
  const g = settingsStore.libraryGroups.value.find(x => x.id === before)
  if (g && !g.members.length && !g.name && !(props.initialLibraryGroups || []).some(x => x?.id === g.id)) {
    settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.filter(x => x.id !== g.id)
  }
})
// A search hit on the list's own cards leaves the group's page.
function onReveal(e: Event) {
  if (!(e.target as HTMLElement).closest('.lib-detail')) selected.value = ''
}
function addAndSelect(type: 'movie' | 'tv') {
  addNewGroup(type)
  selected.value = settingsStore.libraryGroups.value[settingsStore.libraryGroups.value.length - 1]?.id || selected.value
}

// Libraries put into a group from the table. The Plex mapping goes with a Plex library.
function addToGroup(group: LibraryGroup, libs: { serverId: string; libraryId: string; libraryName?: string }[]) {
  settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.map(g => g.id === group.id ? withArr({ ...g, name: g.name || libs[0]?.libraryName || '', members: [...g.members, ...libs] }) : g)
  const plex = libs.find(m => m.serverId === 'plex-1')
  if (plex) onLinkPlex(group.mediaType, group, plex.libraryId, plex.libraryName || plex.libraryId)
}
// A group not saved yet starts with the Radarr/Sonarr that fits it (4K with 4K).
function withArr(g: LibraryGroup): LibraryGroup {
  if (g.arrInstanceId || (props.initialLibraryGroups || []).some(x => x?.id === g.id)) return g
  return { ...g, arrInstanceId: fittingArrId(g, settingsStore.arrInstances.value) || null }
}
function createGroup(group: LibraryGroup) {
  settingsStore.libraryGroups.value = [...settingsStore.libraryGroups.value, withArr(group)]
  const plex = group.members.find(m => m.serverId === 'plex-1')
  if (plex) onLinkPlex(group.mediaType, group, plex.libraryId, plex.libraryName || plex.libraryId)
  // Every way to make a group ends on its page, where its steps are.
  selected.value = group.id
}
async function joinGroups(from: LibraryGroup, into: LibraryGroup) {
  if (!(await confirmDialog({
    title: `Put "${from.name}" into "${into.name}"?`,
    message: `They become one group that uses the design and rules of "${into.name}". The settings of "${from.name}" go. Nothing is sent, and nothing changes until you save.`,
    confirmLabel: 'Put together',
  }))) return
  settingsStore.libraryGroups.value = settingsStore.libraryGroups.value
    .filter(g => g.id !== from.id)
    .map(g => g.id === into.id ? { ...g, members: [...g.members, ...from.members] } : g)
}
// Which step a group opens at.
const startStep = ref(0)
const cardsInOrder = computed(() => [...movieUnifiedCards.value, ...tvUnifiedCards.value].map(c => c.group))
// The labels a group's Plex library takes off when a poster is sent.
const labelsOf = (group: LibraryGroup) => {
  const tv = group.mediaType === 'tv'
  const card = (tv ? tvUnifiedCards.value : movieUnifiedCards.value).find(c => c.group.id === group.id)
  const lib = card && card.mappingIdx !== null ? (tv ? localTvShowLibraries.value : localLibraries.value)[card.mappingIdx] : undefined
  if (!lib) return null
  const id = String(lib.id)
  return { id, name: group.name || lib.title || id, tv, labels: availableLabels.value[lib.id] || [], remove: labelsForLibrary(id) }
}
const labelsChanged = (id: string) => {
  const list = (m?: Record<string, string[]>) => [...(m?.[id] || [])].sort().join('\n')
  return list(localLabelsToRemove.value) !== list(props.initialLabelsToRemove) || list(localTvLabelsToRemove.value) !== list(props.initialTvLabelsToRemove)
}
const dirtyIds = computed(() => cardsInOrder.value.filter(g => isGroupDirty(g) || labelsChanged(labelsOf(g)?.id || '')).map(g => g.id))

function isGroupDirty(group: LibraryGroup): boolean {
  const saved = (props.initialLibraryGroups || []).find(g => g && g.id === group.id)
  return !saved || JSON.stringify(saved) !== JSON.stringify(group)
}
</script>

<template>
  <div class="tab-content" @settings-reveal="onReveal">
    <button v-if="selected" type="button" class="lib-back" @click="selected = ''">‹ All library groups</button>
    <div class="lib-list">
    <SettingsCard :off="!!selected" wide :unsaved="movieLibrariesChanged || tvLibrariesChanged">
      <div data-setting="Libraries" data-help="Library groups: which library on each server belong together. Pick, add or join groups">
        <LibraryGroupsTable
          :groups="cardsInOrder"
          :presets="allPresets"
          :dirty="dirtyIds"
          :discovered="discoveredLibraries"
          :plex-libraries="plexConfigured ? plexLibraries : []"
          @select="(id, step) => { startStep = step || 0; selected = id }"
          @new-group="addAndSelect"
          @create="createGroup"
          @add="addToGroup"
          @join="joinGroups"
        />
      </div>
    </SettingsCard>
    </div>

    <div class="lib-detail">
      <div v-for="card in movieUnifiedCards" v-show="selected === card.group.id" :key="card.key" @settings-reveal="selected = card.group.id">
  <LibraryGroupCard
          :group="card.group"
          :open="selected === card.group.id"
          :step="startStep"
          :initial-group="(props.initialLibraryGroups || []).find(g => g && g.id === card.group.id) || null"
          media-type="movie"
          :discovered="discoveredLibraries"
          :plex-libraries="plexLibraries"
          :used-plex-library-ids="usedPlexMovieLibraryIds"
          :all-presets="allPresets"
          :mapping="card.mappingIdx !== null ? localLibraries[card.mappingIdx] : undefined"
          :saved-library-ids="savedLibraryIds"
          :available-labels="card.mappingIdx !== null ? (availableLabels[localLibraries[card.mappingIdx]!.id] || []) : []"
          :scan-cooldown="scanCooldown"
          :scanning-library-id="scanningLibraryId"
          :status="groupStatus[card.group.id] || null"
          @link-plex="(key, title) => onLinkPlex('movie', card.group, key, title)"
          @unlink-plex="onUnlinkPlex('movie', card.group)"
          @update:mapping="patch => card.mappingIdx !== null && onUpdateMapping('movie', card.mappingIdx, patch)"
          @scan-plex="card.mappingIdx !== null && onScanPlex('movie', card.mappingIdx)"
          @remove-group="onRemoveGroup('movie', card.group)"
          >
          <template v-if="labelsOf(card.group)" #labels>
            <PlexLabelsCard title="5. Plex labels to remove" :library="labelsOf(card.group)!" :kometa="kometaCompatibility" :loading="labelsLoading"
              :unsaved="labelsChanged(labelsOf(card.group)!.id)" @toggle="label => toggleLibraryLabel(labelsOf(card.group)!.id, label, false)" @refresh="fetchLibraryLabels" />
          </template>
          </LibraryGroupCard>
      </div>
      <div v-for="card in tvUnifiedCards" v-show="selected === card.group.id" :key="card.key" @settings-reveal="selected = card.group.id">
  <LibraryGroupCard
          :group="card.group"
          :open="selected === card.group.id"
          :step="startStep"
          :initial-group="(props.initialLibraryGroups || []).find(g => g && g.id === card.group.id) || null"
          media-type="tv"
          :discovered="discoveredLibraries"
          :plex-libraries="plexLibraries"
          :used-plex-library-ids="usedPlexTvLibraryIds"
          :all-presets="allPresets"
          :mapping="card.mappingIdx !== null ? localTvShowLibraries[card.mappingIdx] : undefined"
          :saved-library-ids="savedTvShowLibraryIds"
          :available-labels="card.mappingIdx !== null ? (availableLabels[localTvShowLibraries[card.mappingIdx]!.id] || []) : []"
          :scan-cooldown="scanCooldown"
          :scanning-library-id="scanningLibraryId"
          :status="groupStatus[card.group.id] || null"
          @link-plex="(key, title) => onLinkPlex('tv', card.group, key, title)"
          @unlink-plex="onUnlinkPlex('tv', card.group)"
          @update:mapping="patch => card.mappingIdx !== null && onUpdateMapping('tv', card.mappingIdx, patch)"
          @scan-plex="card.mappingIdx !== null && onScanPlex('tv', card.mappingIdx)"
          @remove-group="onRemoveGroup('tv', card.group)"
          >
          <template v-if="labelsOf(card.group)" #labels>
            <PlexLabelsCard title="5. Plex labels to remove" :library="labelsOf(card.group)!" :kometa="kometaCompatibility" :loading="labelsLoading"
              :unsaved="labelsChanged(labelsOf(card.group)!.id)" @toggle="label => toggleLibraryLabel(labelsOf(card.group)!.id, label, true)" @refresh="fetchLibraryLabels" />
          </template>
          </LibraryGroupCard>
      </div>
    </div>

    <PosterSetupGuide v-if="showPosterGuide" @close="onPosterGuideClose" />

    <WhenSendingCard
      :off="!!selected"
      :unsaved="changed?.sending"
      :plex="plexConfigured"
      :send-logos="sendLogosToPlex"
      :label-to-add="labelToAdd"
      @update:send-logos="emit('update:sendLogosToPlex', $event)"
      @update:label-to-add="emit('update:labelToAdd', $event)"
    >
      <SettingsRow v-if="plexConfigured" label="Scan all libraries" group help="Scans skip art that's already cached. Re-download all art after changing posters directly in Plex.">
        <UiButton :disabled="scanCooldown" @click="emit('scan-library')">{{ scanCooldown ? 'Scanning...' : 'Scan all libraries' }}</UiButton>
        <UiButton :disabled="scanCooldown" @click="emit('scan-library', undefined, true)">{{ scanCooldown ? 'Scanning...' : 'Scan and re-download all art' }}</UiButton>
      </SettingsRow>
      <SettingsRow v-if="anyServerConfigured" label="Scan on a schedule" group :help="schedulerEnabled ? `On${schedulerNextRun ? `. Next: ${formatNextRunTime(schedulerNextRun)}` : ''}.` : 'Off.'">
        <router-link to="/system/tasks">Change in Tasks</router-link>
      </SettingsRow>
      <SettingsRow v-if="groupsWithMembers" label="Poster setup guide for every library" group advanced help="A few questions per library: new titles, Radarr/Sonarr webhooks, MediUX or your own design first, overlays.">
        <UiButton @click="showPosterGuide = true">Open guide</UiButton>
      </SettingsRow>
    </WhenSendingCard>
  </div>
</template>

<style scoped>
/* The groups are the cards; no box around them. */
.lib-list > :deep(.ui-card) { padding: 0; border: 0; background: none; margin-bottom: var(--space-5); }
.lib-back { justify-self: start; margin: 0 0 var(--space-2); padding: 0; border: 0; background: none; color: var(--accent); cursor: pointer; font-size: var(--fs-small); }
.lib-detail { margin-bottom: var(--space-4); }
</style>
