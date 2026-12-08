<script setup lang="ts">
// Boxset window (Simposter v2 Phase 3): what a MediUX boxset holds for this
// library, each title's status, and apply / stop following.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getOverlayPreset, NO_OVERLAY_PRESET, overlayPresetText, PIECE_LABELS, type OverlayPreset } from '@/services/titleWindow'
import type { FollowPiece } from '@/services/mediuxFollow'
import {
  applyBoxset, batchStatus, getBoxset, stopBoxset,
  type BoxsetDetail, type BoxsetItem, type LibraryRef,
} from '@/services/boxsets'

const props = defineProps<{ boxsetId: string; library: LibraryRef }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'changed'): void }>()

const PIECES: FollowPiece[] = ['poster', 'backdrop', 'logo', 'square_art', 'thumb']
const detail = ref<BoxsetDetail | null>(null)
const loading = ref(true)
const error = ref('')
const message = ref('')
const messageIsError = ref(false)
const pieces = ref<Set<FollowPiece>>(new Set(['poster']))
const withOverlays = ref(false)
// Where "with overlays" gets them: this library's auto-generate preset.
const overlayPreset = ref<OverlayPreset | null>(null)
const running = ref(false)
const done = ref(0)
const total = ref(0)
const showMissing = ref(false)
let timer: number | undefined

const isTv = computed(() => props.library.media_type === 'tv')
const kindWord = computed(() => (isTv.value ? 'show' : 'movie'))

// Pieces at least one title in this library has in the boxset.
const available = computed(() => {
  const have = new Set<FollowPiece>()
  for (const i of detail.value?.items || []) {
    if (!i.in_library) continue
    for (const p of PIECES) if (i.pieces[p]) have.add(p)
    if (i.seasons) have.add('poster')
  }
  return have
})

const visibleItems = computed<BoxsetItem[]>(() =>
  (detail.value?.items || []).filter(i => showMissing.value || i.in_library))

const summaryText = computed(() => {
  const s = detail.value?.summary
  if (!s) return ''
  const parts = [`${s.in_library} of ${s.total} in your library`]
  if (s.following) parts.push(`${s.following} following`)
  return parts.join(', ')
})

async function load(refresh = false) {
  error.value = ''
  try {
    detail.value = await getBoxset(props.boxsetId, props.library, refresh)
    if (detail.value.applied?.pieces.length) {
      pieces.value = new Set(detail.value.applied.pieces)
      withOverlays.value = detail.value.applied.with_overlays
    }
  } catch (e) {
    error.value = `Couldn't load this boxset: ${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

function togglePiece(p: FollowPiece) {
  const next = new Set(pieces.value)
  if (next.has(p)) next.delete(p)
  else next.add(p)
  pieces.value = next
}

function say(text: string, isError = false) {
  message.value = text
  messageIsError.value = isError
}

async function poll() {
  try {
    const st = await batchStatus()
    done.value = st.done
    total.value = st.total
    if (!st.running) {
      window.clearInterval(timer)
      running.value = false
      if (st.summary?.error) say(`The import stopped: ${st.summary.error}`, true)
      else if (st.summary) say(`Applied to ${st.summary.applied} of ${st.total}.${st.summary.skipped ? ` ${st.summary.skipped} skipped.` : ''}`)
      emit('changed')
      await load()
    }
  } catch { /* try again next tick */ }
}

async function apply() {
  if (running.value || !pieces.value.size) return
  say('')
  try {
    const r = await applyBoxset(props.boxsetId, props.library, PIECES.filter(p => pieces.value.has(p)), withOverlays.value && pieces.value.has('poster') && !!overlayPreset.value)
    running.value = true
    total.value = r.total
    done.value = 0
    timer = window.setInterval(poll, 1500)
  } catch (e) {
    say(`Couldn't start: ${(e as Error).message}`, true)
  }
}

async function stop() {
  if (running.value) return
  if (!window.confirm('Stop following this boxset? The artwork stays as it is; it just stops updating when the creator changes it.')) return
  try {
    const r = await stopBoxset(props.boxsetId, props.library)
    say(`Stopped following (${r.dropped} piece${r.dropped === 1 ? '' : 's'}).`)
    emit('changed')
    await load()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') emit('close')
}

onMounted(() => {
  window.addEventListener('keydown', onKey)
  load()
  getOverlayPreset(props.library.server_id, props.library.library_id, props.library.media_type)
    .then(p => { overlayPreset.value = p })
    .catch(() => { overlayPreset.value = null })
})
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); window.clearInterval(timer) })
</script>

<template>
  <Teleport to="body">
    <div class="bw-overlay" @click.self="emit('close')">
      <div class="bw-panel" role="dialog" aria-modal="true" :aria-label="detail?.boxset.title || 'Boxset'">
        <div class="bw-header">
          <img v-if="detail?.boxset.poster" :src="detail.boxset.poster.thumb" alt="" class="bw-cover" referrerpolicy="no-referrer" />
          <div class="bw-heading">
            <h2>{{ detail?.boxset.title || 'Boxset' }}</h2>
            <p v-if="detail">By {{ detail.boxset.creator || 'unknown creator' }}. {{ summaryText }}.</p>
          </div>
          <button class="bw-close" title="Close" aria-label="Close" @click="emit('close')">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div class="bw-body">
          <p v-if="loading" class="bw-note">Loading the boxset from MediUX…</p>
          <p v-else-if="error" class="bw-note bw-warn">{{ error }}</p>
          <template v-else-if="detail">
            <p v-if="detail.boxset.description" class="bw-note">{{ detail.boxset.description }}</p>
            <p v-if="detail.other_kind_count" class="bw-note">
              It also has {{ detail.other_kind_count }} {{ isTv ? 'movies' : 'TV shows' }}; open it from a {{ isTv ? 'movie' : 'TV' }} library's Boxsets page to apply those.
            </p>

            <div class="bw-apply">
              <div class="bw-pieces">
                <span class="bw-label">Pieces</span>
                <label v-for="p in PIECES" :key="p" :class="{ 'bw-off': !available.has(p) }"
                  :title="available.has(p) ? '' : 'This boxset has none for your titles'">
                  <input type="checkbox" :checked="pieces.has(p)" :disabled="running || !available.has(p)" @change="togglePiece(p)" />
                  {{ PIECE_LABELS[p] }}
                </label>
              </div>
              <label class="bw-check">
                <input v-model="withOverlays" type="checkbox" :disabled="running || !pieces.has('poster') || !overlayPreset" />
                {{ overlayPreset ? `Add the ${overlayPreset.preset_name} overlays to the posters` : 'Add overlays to the posters' }}
              </label>
              <p v-if="pieces.has('poster')" class="bw-note">{{ overlayPreset ? `From ${overlayPresetText(overlayPreset)}, this library's auto-generate preset.` : NO_OVERLAY_PRESET }}</p>
              <div class="bw-buttons">
                <button type="button" class="bw-btn bw-primary" :disabled="running || !pieces.size || !detail.summary.in_library" @click="apply">
                  <template v-if="running">Applying {{ done }} of {{ total }}</template>
                  <template v-else-if="detail.applied">Apply again to {{ detail.summary.in_library }} {{ kindWord }}{{ detail.summary.in_library === 1 ? '' : 's' }}</template>
                  <template v-else>Apply to {{ detail.summary.in_library }} {{ kindWord }}{{ detail.summary.in_library === 1 ? '' : 's' }}</template>
                </button>
                <button v-if="detail.applied || detail.summary.following" type="button" class="bw-btn" :disabled="running" @click="stop">
                  Stop following
                </button>
              </div>
              <p class="bw-note">Each title gets the artwork from this boxset and follows it, so it updates when the creator changes it. Editing a piece by hand stops that piece following.</p>
              <p v-if="message" class="bw-note" :class="{ 'bw-warn': messageIsError }">{{ message }}</p>
            </div>

            <div class="bw-list-head">
              <span class="bw-label">Titles</span>
              <label v-if="detail.summary.missing" class="bw-check">
                <input v-model="showMissing" type="checkbox" />
                Show the {{ detail.summary.missing }} not in your library
              </label>
            </div>
            <ul class="bw-list">
              <li v-for="i in visibleItems" :key="i.tmdb_id" :class="{ 'bw-missing': !i.in_library }">
                <img v-if="i.pieces.poster" :src="i.pieces.poster.thumb" alt="" referrerpolicy="no-referrer" loading="lazy" />
                <span v-else class="bw-noimg"></span>
                <span class="bw-title">{{ i.title }}<span v-if="i.year" class="bw-year">{{ i.year }}</span></span>
                <span class="bw-status" :class="'bw-s-' + i.status">{{ i.text }}</span>
              </li>
              <li v-if="!visibleItems.length" class="bw-empty">None of this boxset's {{ kindWord }}s are in this library.</li>
            </ul>
          </template>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.bw-overlay {
  position: fixed; inset: 0; z-index: 900; padding: 20px;
  background: rgba(0, 0, 0, 0.65); display: flex; align-items: center; justify-content: center;
}
.bw-panel {
  width: min(860px, 100%); max-height: calc(100dvh - 40px); display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
}
.bw-header { display: flex; align-items: flex-start; gap: 14px; padding: 16px 20px; border-bottom: 1px solid var(--border); }
.bw-cover { width: 48px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; flex-shrink: 0; }
.bw-heading { flex: 1; min-width: 0; }
.bw-heading h2 { margin: 0 0 4px; font-size: var(--fs-title); font-weight: 600; color: var(--text-primary); }
.bw-heading p { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); }
.bw-close { background: transparent; border: 0; color: var(--text-secondary); cursor: pointer; padding: 4px; }
.bw-close:hover { color: var(--text-primary); }
.bw-body { padding: 16px 20px 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; }
.bw-note { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); line-height: 1.5; }
.bw-warn { color: #ff8a8a; }
.bw-label { color: var(--text-secondary); font-size: var(--fs-small); margin-right: 6px; }
.bw-apply { display: flex; flex-direction: column; gap: 10px; padding-bottom: 14px; border-bottom: 1px solid var(--border); }
.bw-pieces { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: var(--fs-body); }
.bw-pieces .bw-off { opacity: 0.45; }
.bw-check { font-size: var(--fs-small); color: var(--text-secondary); display: flex; align-items: center; gap: 6px; }
.bw-buttons { display: flex; gap: 8px; flex-wrap: wrap; }
.bw-btn {
  height: 34px; padding: 0 14px; border-radius: 6px; border: 1px solid var(--border);
  background: transparent; color: var(--text-primary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.bw-btn:hover:not(:disabled) { border-color: var(--text-secondary); }
.bw-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.bw-primary { background: var(--accent); border-color: var(--accent); color: #06231c; font-weight: 600; }
.bw-primary:hover:not(:disabled) { filter: brightness(1.08); }
.bw-list-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.bw-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.bw-list li {
  display: grid; grid-template-columns: 32px minmax(0, 1fr) auto; align-items: center; gap: 12px;
  padding: 6px 0; border-top: 1px solid var(--border); font-size: var(--fs-body);
}
.bw-list li:first-child { border-top: 0; }
.bw-list img, .bw-noimg { width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: var(--surface-soft); }
.bw-title { color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bw-year { color: var(--text-secondary); margin-left: 8px; }
.bw-status { font-size: var(--fs-small); color: var(--text-secondary); white-space: nowrap; }
.bw-s-following { color: var(--accent); }
.bw-s-gone { color: #ffa502; }
.bw-missing { opacity: 0.55; }
.bw-empty { display: block !important; color: var(--text-secondary); font-size: var(--fs-small); }
</style>
