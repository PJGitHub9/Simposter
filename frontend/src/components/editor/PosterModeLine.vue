<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import PosterModeMenu from '../PosterModeMenu.vue'
import { getApiBase } from '@/services/apiBase'
import { dismissModeWarning, getOverlayOnlyPreset, groupIdFor, modeLabel, modeReasonText, OVERLAY_ONLY_SOURCE, type OverlayOnlyPreset, type PosterMode } from '@/services/posterModes'
import type { MovieInput } from '@/services/types'

const props = defineProps<{ movie: MovieInput }>()

const emit = defineEmits<{ (e: 'mode', mode: string): void }>()

const apiBase = getApiBase()
const mode = ref<string>(props.movie.poster_mode || 'full')
const reason = ref<string>(props.movie.poster_mode_reason || '')
const warning = ref<string>(props.movie.poster_mode_warning || '')
const groupInfo = ref<{ id?: string } | null>(null)
// The group lookup decides which group the menu writes to; until it finishes
// the pseudo id (group-{type}-{library}) could be the wrong group.
const groupLoaded = ref(false)
let loadSeq = 0

const mediaType = computed<'movie' | 'tv'>(() => (props.movie.mediaType === 'tv-show' ? 'tv' : 'movie'))
const serverId = computed(() => props.movie.server_id || 'plex-1')
const libraryId = computed(() => (props.movie.library_id != null ? String(props.movie.library_id) : ''))
// Collections and Poster API items have no poster mode.
const applicable = computed(() => !props.movie.apiMode && props.movie.mediaType !== 'collection' && !!libraryId.value)
const groupId = computed(() => groupIdFor(groupInfo.value, serverId.value, libraryId.value, mediaType.value))
const modeItems = computed(() => [{ tmdb_id: props.movie.tmdb_id, tvdb_id: props.movie.tvdb_id }])
const hasIds = computed(() => !!(props.movie.tmdb_id || props.movie.tvdb_id))
// Where the mode came from: set by hand, the rule that matched, or the default
// (no stored mode and no rule match is Full).
const sourceText = computed(() =>
  modeReasonText(reason.value) || (mode.value === 'full' ? 'default, no rule matches' : 'set by a rule'))

async function loadGroup() {
  const seq = ++loadSeq
  groupInfo.value = null
  groupLoaded.value = false
  if (!applicable.value) return
  try {
    const res = await fetch(
      `${apiBase}/api/media-server/library-group?server_id=${encodeURIComponent(serverId.value)}&library_id=${encodeURIComponent(libraryId.value)}&media_type=${mediaType.value}`,
    )
    if (res.ok) groupInfo.value = (await res.json()).group || null
  } catch {
    groupInfo.value = null
  }
  if (seq !== loadSeq) return
  groupLoaded.value = true
  // The item's own mode/reason (search and History items carry none), now that
  // the group is known.
  await reloadMode(seq)
}

async function reloadMode(seq: number = loadSeq) {
  if (!applicable.value || !hasIds.value) return
  try {
    const res = await fetch(`${apiBase}/api/poster-modes?group_id=${encodeURIComponent(groupId.value)}&media_type=${mediaType.value}`)
    if (!res.ok || seq !== loadSeq) return
    const data = await res.json()
    const idType = mediaType.value === 'movie' ? 'tmdb' : (props.movie.tvdb_id ? 'tvdb' : 'tmdb')
    const id = String(idType === 'tvdb' ? props.movie.tvdb_id : props.movie.tmdb_id)
    const found = (data.items || []).find((i: { id_type: string; item_id: string }) => i.id_type === idType && String(i.item_id) === id)
    mode.value = found?.mode || 'full'
    reason.value = found?.reason || ''
    warning.value = found?.warning || ''
  } catch {
    /* keep what the list said */
  }
}

async function dismissWarning() {
  try {
    await dismissModeWarning(groupId.value, mediaType.value, modeItems.value)
    warning.value = ''
  } catch {
    /* leave it showing */
  }
}

async function onChanged(_m: PosterMode | null, updated: number) {
  if (updated > 0) await reloadMode()
}

// Overlay only: which preset Simposter redraws on its own (v1.9.13).
const ooPreset = ref<OverlayOnlyPreset | null>(null)
const ooLoaded = ref(false)
async function loadOverlayOnlyPreset() {
  ooLoaded.value = false
  ooPreset.value = null
  if (mode.value !== 'overlay_only' || !applicable.value) return
  try {
    ooPreset.value = await getOverlayOnlyPreset({
      server_id: serverId.value, rating_key: String(props.movie.key), library_id: libraryId.value,
      media_type: mediaType.value, tmdb_id: props.movie.tmdb_id,
    })
  } catch { ooPreset.value = null }
  ooLoaded.value = true
}
watch([mode, () => props.movie.key], loadOverlayOnlyPreset, { immediate: true })
const ooText = computed(() => {
  if (!ooLoaded.value) return ''
  const p = ooPreset.value
  if (!p) return "When another app changes the poster, no overlays are drawn yet: no preset is known. Send it once from here, or pick an auto-generate preset in Settings → Libraries."
  return `When another app changes the poster, Simposter draws the ${p.preset_name} overlays on it (${OVERLAY_ONLY_SOURCE[p.source]}).`
})

// The editor hides its manual settings for an Overlay only title.
watch(mode, m => emit('mode', m), { immediate: true })

watch(() => props.movie.key, () => {
  mode.value = props.movie.poster_mode || 'full'
  reason.value = props.movie.poster_mode_reason || ''
  warning.value = props.movie.poster_mode_warning || ''
  loadGroup()
}, { immediate: true })
</script>

<template>
  <div v-if="applicable && hasIds" class="poster-mode-line" :class="'pm-' + mode">
    <span class="pm-label">Poster mode: <strong>{{ modeLabel(mode) }}</strong> ({{ sourceText }})</span>
    <PosterModeMenu wait-for-apply :group-id="groupId" :media-type="mediaType" :items="modeItems" :disabled="!groupLoaded" @changed="onChanged" />
    <template v-if="mode === 'overlay_only'">
      <p v-if="ooText" class="pm-note">{{ ooText }}</p>
      <p class="pm-note">Sending from here uses the preset picked above and replaces the other app's poster on this server.</p>
    </template>
    <p v-else-if="mode === 'leave_alone'" class="pm-note pm-warn">Simposter leaves this title alone; sending will still replace its poster.</p>
    <p v-else-if="mode === 'mediux' || mode === 'mediux_overlay'" class="pm-note">
      Posters come from your highest-ranked MediUX creator, else the library's auto-generate preset, and upgrade when a better creator posts.
      The preview shows what it sends; nothing is sent until you click Apply.
    </p>
    <p v-else-if="warning" class="pm-note pm-warn">
      {{ warning }}
      <button type="button" class="pm-dismiss" :disabled="!groupLoaded" @click="dismissWarning">Dismiss</button>
    </p>
  </div>
</template>

<style scoped>
.poster-mode-line {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  margin: 16px 0 6px;
  font-size: var(--fs-meta);
  color: var(--muted);
  /* Lives in the narrow Current column: wrap instead of widening it. */
  max-width: 200px;
  text-align: left;
}

.pm-label strong {
  color: inherit;
}

.pm-overlay_only .pm-label strong {
  color: var(--accent);
}

.pm-leave_alone .pm-label strong {
  color: #fbbf24;
}

.pm-note {
  flex-basis: 100%;
  margin: 0;
}

.pm-warn {
  color: #fbbf24;
}

.pm-dismiss {
  margin-left: 6px;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  font-size: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
