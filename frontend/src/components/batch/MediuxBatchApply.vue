<script setup lang="ts">
// Batch Edit: apply MediUX sets to the selected titles and follow them
// (Simposter v2 Phase 5b). Runs on the server in the background.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { getOverlayPreset, PIECE_LABELS, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'
import OverlayPresetSelect from '@/components/title/OverlayPresetSelect.vue'
import type { FollowPiece } from '@/services/mediuxFollow'

interface Title { key: string; title?: string; tmdb_id?: number | string | null; tvdb_id?: number | string | null }

const props = defineProps<{
  titles: Title[]
  serverId: string
  libraryId: string
  mediaType: 'movie' | 'tv'
}>()
const emit = defineEmits<{ (e: 'done'): void }>()

const apiBase = getApiBase()
const PIECES: FollowPiece[] = ['poster', 'logo', 'backdrop', 'square_art', 'thumb']
const open = ref(false)
const pieces = ref<Set<FollowPiece>>(new Set(['poster', 'logo', 'backdrop']))
const creator = ref('')
const withOverlays = ref(false)
// Where "with overlays" gets them: this library's auto-generate preset.
const overlayPreset = ref<OverlayPreset | null>(null)
// The poster preset whose overlays get drawn (v1.9.14); starts on the one above.
const chosenOverlay = ref<PosterPreset | null>(null)
async function loadOverlayPreset() {
  if (!props.libraryId) { overlayPreset.value = null; return }
  try { overlayPreset.value = await getOverlayPreset(props.serverId, props.libraryId, props.mediaType) } catch { overlayPreset.value = null }
}
onMounted(loadOverlayPreset)
watch(() => [props.serverId, props.libraryId, props.mediaType], loadOverlayPreset)
const running = ref(false)
const done = ref(0)
const total = ref(0)
const results = ref<{ title: string; status?: string; creator?: string; sent?: string[]; detail?: string }[]>([])
const error = ref('')
const summary = ref('')
let timer: number | undefined

const withId = computed(() => props.titles.filter(t => t.tmdb_id))
const canRun = computed(() => !running.value && withId.value.length > 0 && pieces.value.size > 0 && !!props.libraryId)

function togglePiece(p: FollowPiece) {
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
    pieces: PIECES.filter(p => pieces.value.has(p)),
    creator: creator.value.trim(),
    with_overlays: withOverlays.value && pieces.value.has('poster') && !!chosenOverlay.value,
    ...(withOverlays.value && chosenOverlay.value
      ? { overlay_template_id: chosenOverlay.value.template_id, overlay_preset_id: chosenOverlay.value.preset_id } : {}),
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
  <section class="mba">
    <button type="button" class="mba-toggle" :aria-expanded="open" @click="open = !open">
      {{ open ? 'Hide' : 'Apply MediUX sets instead' }}
    </button>
    <div v-if="open" class="mba-body">
      <p class="mba-note">
        Sends a MediUX set to each selected title and follows it, so it updates when the creator changes it.
        Leave the creator empty to use each title's most popular set.
      </p>
      <label class="mba-field">
        <span>Creator</span>
        <input v-model="creator" type="text" placeholder="Most popular set" :disabled="running" />
      </label>
      <div class="mba-pieces">
        <label v-for="p in PIECES" :key="p">
          <input type="checkbox" :checked="pieces.has(p)" :disabled="running" @change="togglePiece(p)" />
          {{ PIECE_LABELS[p] }}
        </label>
      </div>
      <div class="mba-overlays">
        <label class="mba-check">
          <input v-model="withOverlays" type="checkbox" :disabled="running || !pieces.has('poster') || !chosenOverlay" />
          Add overlays to the poster from
        </label>
        <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" :disabled="running || !pieces.has('poster')" />
      </div>
      <p v-if="titles.length > withId.length" class="mba-note">
        {{ titles.length - withId.length }} selected title{{ titles.length - withId.length === 1 ? ' has' : 's have' }} no TMDb id and will be left out.
      </p>
      <button type="button" class="mba-run" :disabled="!canRun" @click="run">
        <template v-if="running">Applying {{ done }} of {{ total }}</template>
        <template v-else>Apply to {{ withId.length }} title{{ withId.length === 1 ? '' : 's' }}</template>
      </button>
      <p v-if="error" class="mba-note mba-error">{{ error }}</p>
      <p v-if="summary" class="mba-note">{{ summary }}</p>
      <ul v-if="results.length" class="mba-results">
        <li v-for="(r, i) in results" :key="i" :class="{ 'mba-miss': !r.sent?.length }">
          <strong>{{ r.title }}</strong>
          <span v-if="r.sent?.length">{{ r.creator }}: {{ r.sent.map(p => PIECE_LABELS[p as FollowPiece]?.toLowerCase() || p).join(', ') }}</span>
          <span v-if="r.detail">{{ r.detail }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.mba { margin-top: 12px; }
.mba-toggle {
  background: none; border: 0; padding: 0; color: var(--text-secondary, #aab); cursor: pointer;
  text-decoration: underline; text-underline-offset: 3px; font: inherit;
}
.mba-toggle:hover { color: var(--text-primary); }
.mba-body { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.mba-note { margin: 0; color: var(--text-secondary, #aab); font-size: var(--fs-body); line-height: 1.5; }
.mba-error { color: #ff6b6b; }
.mba-field { display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-body); }
.mba-field input {
  height: 36px; padding: 0 10px; border-radius: 6px; border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font: inherit;
}
.mba-pieces { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: var(--fs-body); }
.mba-check { font-size: var(--fs-body); display: flex; align-items: center; gap: 6px; }
.mba-check input { width: auto; margin: 0; }
.mba-overlays { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.mba-run {
  align-self: flex-start; height: 36px; padding: 0 14px; border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.2); background: transparent; color: var(--text-primary);
  font: inherit; cursor: pointer;
}
.mba-run:hover:not(:disabled) { border-color: rgba(255, 255, 255, 0.4); }
.mba-run:disabled { opacity: 0.5; cursor: not-allowed; }
.mba-results { list-style: none; margin: 0; padding: 0; max-height: 220px; overflow: auto; font-size: var(--fs-small); }
.mba-results li { display: flex; flex-direction: column; padding: 6px 0; border-top: 1px solid rgba(255, 255, 255, 0.08); }
.mba-results .mba-miss span { color: var(--text-secondary, #aab); }
</style>
