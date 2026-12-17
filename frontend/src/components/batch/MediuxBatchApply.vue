<script setup lang="ts">
// Batch Edit's "Import from MediUX" mode: apply MediUX sets to the selected
// titles and follow them (Simposter v2 Phase 5b; own mode since v1.9.20).
// Runs on the server in the background.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { APPLY_LABELS as PIECE_LABELS, getOverlayPreset, type ApplyPiece, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'
import OverlayPresetSelect from '@/components/title/OverlayPresetSelect.vue'

interface Title { key: string; title?: string; tmdb_id?: number | string | null; tvdb_id?: number | string | null }

const props = defineProps<{
  titles: Title[]
  serverId: string
  libraryId: string
  mediaType: 'movie' | 'tv'
}>()
const emit = defineEmits<{ (e: 'done'): void }>()

const apiBase = getApiBase()
const PIECES_ALL: ApplyPiece[] = ['poster', 'logo', 'backdrop', 'square_art', 'thumb', 'title_card']
const settings = useSettingsStore()
const ranking = computed(() => settings.mediux.value?.creatorRanking || [])
const pieces = ref<Set<ApplyPiece>>(new Set(['poster', 'logo', 'backdrop']))
// Title cards are for shows (v1.9.24).
const PIECES = computed<ApplyPiece[]>(() => PIECES_ALL.filter(p => p !== 'title_card' || props.mediaType === 'tv'))
// Where each title's set comes from: your creator order (Settings → Sources),
// one named creator, or the most popular set.
const source = ref<'ranking' | 'creator' | 'popular'>(ranking.value.length ? 'ranking' : 'popular')
watch(ranking, r => { if (!r.length && source.value === 'ranking') source.value = 'popular' })
const fallbackPopular = ref(true)
const skipFollowing = ref(true)
const creator = ref('')
const withOverlays = ref(false)
// Where "with overlays" gets them: this library's design preset.
const overlayPreset = ref<OverlayPreset | null>(null)
// The poster preset whose overlays get drawn (v1.9.14); starts on the one above.
const chosenOverlay = ref<PosterPreset | null>(null)
async function loadOverlayPreset() {
  if (!props.libraryId) { overlayPreset.value = null; return }
  try { overlayPreset.value = await getOverlayPreset(props.serverId, props.libraryId, props.mediaType) } catch { overlayPreset.value = null }
}
onMounted(loadOverlayPreset)
watch(() => [props.serverId, props.libraryId, props.mediaType], loadOverlayPreset)
// Title card overlays (pr-116 edits): "" = none, "show" = each show's own
// choice (its rule or library), else a title card preset with overlays.
const cardOverlay = ref<string>('show')
const cardOverlayPresets = ref<{ id: string; name: string }[]>([])
async function loadCardPresets() {
  if (props.mediaType !== 'tv') return
  try {
    const r = await fetch(`${apiBase}/api/title-cards/batch-presets`)
    const d = await r.json()
    cardOverlayPresets.value = (d.presets || []).filter((p: { overlays: boolean }) => p.overlays)
  } catch { cardOverlayPresets.value = [] }
}
onMounted(loadCardPresets)
const running = ref(false)
const done = ref(0)
const total = ref(0)
const results = ref<{ title: string; status?: string; creator?: string; sent?: string[]; detail?: string }[]>([])
const error = ref('')
const summary = ref('')
let timer: number | undefined

const withId = computed(() => props.titles.filter(t => t.tmdb_id))
const canRun = computed(() => !running.value && withId.value.length > 0 && pieces.value.size > 0 && !!props.libraryId
  && (source.value !== 'creator' || !!creator.value.trim()) && (source.value !== 'ranking' || ranking.value.length > 0))

function togglePiece(p: ApplyPiece) {
  const next = new Set(pieces.value)
  if (next.has(p)) next.delete(p)
  else next.add(p)
  pieces.value = next
}

async function poll() {
  try {
    const res = await fetch(`${apiBase}/api/mediux-follow/batch`)
    const st = await res.json()
    done.value = st.done
    total.value = st.total
    results.value = st.results || []
    if (!st.running) {
      running.value = false
      window.clearInterval(timer)
      if (st.summary?.error) error.value = `The batch stopped: ${st.summary.error}`
      else if (st.summary) summary.value = `Applied to ${st.summary.applied} of ${st.total}. ${st.summary.skipped ? `${st.summary.skipped} skipped, see below.` : ''}`
      emit('done')
    }
  } catch { /* try again next tick */ }
}

async function run() {
  if (!canRun.value) return
  error.value = ''
  summary.value = ''
  results.value = []
  const body = {
    server_id: props.serverId || 'plex-1',
    library_id: props.libraryId,
    media_type: props.mediaType,
    titles: withId.value.map(t => ({
      tmdb_id: Number(t.tmdb_id),
      tvdb_id: t.tvdb_id ? Number(t.tvdb_id) : null,
      title: t.title || '',
    })),
    pieces: PIECES.value.filter(p => pieces.value.has(p)),
    creator: source.value === 'creator' ? creator.value.trim() : '',
    source: source.value,
    fallback_popular: fallbackPopular.value,
    skip_following: skipFollowing.value,
    with_overlays: withOverlays.value && pieces.value.has('poster') && !!chosenOverlay.value,
    ...(withOverlays.value && chosenOverlay.value
      ? { overlay_template_id: chosenOverlay.value.template_id, overlay_preset_id: chosenOverlay.value.preset_id } : {}),
    ...(props.mediaType === 'tv' && pieces.value.has('title_card') && cardOverlay.value !== 'show'
      ? { card_overlay_preset_id: cardOverlay.value } : {}),
  }
  try {
    const res = await fetch(`${apiBase}/api/mediux-follow/batch`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    if (!res.ok) {
      const b = await res.json().catch(() => ({}))
      error.value = typeof b.detail === 'string' ? b.detail : `HTTP ${res.status}`
      return
    }
    running.value = true
    total.value = body.titles.length
    done.value = 0
    timer = window.setInterval(poll, 1500)
  } catch (e) {
    error.value = `Couldn't start: ${(e as Error).message}`
  }
}

onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <section class="mba" aria-label="Import from MediUX">
    <p class="mba-note">
      Sends a MediUX set to each selected title and follows it, so it updates when the creator changes it.
      Nothing is rendered: the creator's artwork goes as it is (overlays optional).
    </p>

    <fieldset class="mba-group" :disabled="running">
      <legend>Whose sets</legend>
      <label class="mba-radio">
        <input v-model="source" type="radio" value="ranking" :disabled="!ranking.length" />
        <span>
          Your creator order
          <span v-if="ranking.length" class="mba-sub">{{ ranking.map((c, i) => `${i + 1}. ${c}`).join('  ') }}</span>
          <span v-else class="mba-sub">No creators ranked yet. Add them in <router-link to="/settings?tab=ratings">Settings → Sources</router-link>.</span>
        </span>
      </label>
      <label v-if="source === 'ranking'" class="mba-check mba-indent">
        <input v-model="fallbackPopular" type="checkbox" />
        If none of them has a set for a title, use its most popular set
      </label>
      <label class="mba-radio">
        <input v-model="source" type="radio" value="creator" />
        <span>One creator</span>
      </label>
      <input v-if="source === 'creator'" v-model="creator" type="text" class="mba-input mba-indent" placeholder="MediUX username" aria-label="Creator" />
      <label class="mba-radio">
        <input v-model="source" type="radio" value="popular" />
        <span>Each title's most popular set</span>
      </label>
    </fieldset>

    <fieldset class="mba-group" :disabled="running">
      <legend>Pieces</legend>
      <div class="mba-pieces">
        <label v-for="p in PIECES" :key="p" class="mba-check">
          <input type="checkbox" :checked="pieces.has(p)" @change="togglePiece(p)" />
          {{ PIECE_LABELS[p] }}
        </label>
      </div>
      <p class="mba-sub">A title gets the pieces its set has. {{ mediaType === 'tv' ? 'The poster brings the season posters too. Title cards go to every episode on your servers that the set has one for (Plex, Jellyfin, Emby).' : '' }}</p>
    </fieldset>

    <fieldset class="mba-group" :disabled="running">
      <legend>Options</legend>
      <label class="mba-check">
        <input v-model="skipFollowing" type="checkbox" />
        Skip titles that already follow a MediUX set
      </label>
      <div class="mba-overlays">
        <label class="mba-check">
          <input v-model="withOverlays" type="checkbox" :disabled="!pieces.has('poster') || !chosenOverlay" />
          Draw overlays on the poster from
        </label>
        <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" :disabled="!pieces.has('poster')" />
      </div>
      <label v-if="mediaType === 'tv'" class="mba-check mba-card-ov">
        Title card overlays
        <select v-model="cardOverlay" class="mba-select" :disabled="!pieces.has('title_card')" aria-label="Title card overlays">
          <option value="show">Each show's own (its rule or library)</option>
          <option value="">None</option>
          <option v-for="p in cardOverlayPresets" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </label>
    </fieldset>

    <p v-if="!titles.length" class="mba-note">Select titles below (Select all for the whole library).</p>
    <p v-else-if="titles.length > withId.length" class="mba-note">
      {{ titles.length - withId.length }} selected title{{ titles.length - withId.length === 1 ? ' has' : 's have' }} no TMDb id and will be left out.
    </p>
    <button type="button" class="mba-run" :disabled="!canRun" @click="run">
      <template v-if="running">Importing {{ done }} of {{ total }}…</template>
      <template v-else>Import for {{ withId.length }} title{{ withId.length === 1 ? '' : 's' }}</template>
    </button>
    <div v-if="running" class="mba-bar"><span :style="{ width: total ? `${Math.round(100 * done / total)}%` : '0%' }" /></div>
    <p v-if="error" class="mba-note mba-error">{{ error }}</p>
    <p v-if="summary" class="mba-note">{{ summary }}</p>
    <ul v-if="results.length" class="mba-results">
      <li v-for="(r, i) in results" :key="i" :class="{ 'mba-miss': !r.sent?.length }">
        <strong>{{ r.title }}</strong>
        <span v-if="r.sent?.length">{{ r.creator }}: {{ r.sent.map(p => PIECE_LABELS[p as ApplyPiece]?.toLowerCase() || p).join(', ') }}</span>
        <span v-if="r.detail">{{ r.detail }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.mba { display: flex; flex-direction: column; gap: 14px; }
.mba-note { margin: 0; color: var(--text-secondary); font-size: var(--fs-body); line-height: 1.5; max-width: 75ch; }
.mba-error { color: #ff6b6b; }
.mba-group {
  margin: 0; padding: 12px 14px; border: 1px solid var(--border); border-radius: 8px;
  display: flex; flex-direction: column; gap: 8px; min-width: 0;
}
.mba-group legend { padding: 0 6px; font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); }
.mba-radio { display: flex; align-items: flex-start; gap: 8px; font-size: var(--fs-body); cursor: pointer; }
.mba-radio input, .mba-check input { width: auto; margin: 3px 0 0; accent-color: var(--accent); }
.mba-radio > span { display: flex; flex-direction: column; gap: 2px; }
.mba-sub { color: var(--text-secondary); font-size: var(--fs-small); white-space: pre-wrap; }
.mba-sub a { color: var(--accent); }
.mba-indent { margin-left: 24px; }
.mba-check { font-size: var(--fs-body); display: flex; align-items: center; gap: 6px; cursor: pointer; }
.mba-check input { margin: 0; }
.mba-input {
  height: 34px; max-width: 320px; padding: 0 10px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface-soft); color: var(--text-primary); font: inherit;
}
.mba-pieces { display: flex; flex-wrap: wrap; gap: 6px 16px; }
.mba-overlays { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.mba-card-ov { gap: 10px; cursor: default; }
.mba-select {
  height: 32px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface-soft); color: var(--text-primary); font: inherit; font-size: var(--fs-small);
}
.mba-run {
  align-self: stretch; height: 42px; padding: 0 16px; border-radius: 8px; border: 1px solid var(--accent);
  background: var(--accent); color: var(--accent-contrast); font: inherit; font-weight: 600; cursor: pointer;
}
.mba-run:hover:not(:disabled) { filter: brightness(1.08); }
.mba-run:disabled { opacity: 0.5; cursor: not-allowed; }
.mba-bar { height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text-primary) 10%, transparent); overflow: hidden; }
.mba-bar span { display: block; height: 100%; background: var(--accent); transition: width 0.4s ease; }
.mba-results { list-style: none; margin: 0; padding: 0; max-height: 260px; overflow: auto; font-size: var(--fs-small); }
.mba-results li { display: flex; flex-direction: column; padding: 6px 0; border-top: 1px solid var(--border); }
.mba-results .mba-miss span { color: var(--text-secondary); }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .mba-error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .mba-sub a { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
