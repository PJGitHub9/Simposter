<script setup lang="ts">
// Boxset window (Simposter v2 Phase 3): what a MediUX boxset holds for this
// library, each title's status, and apply / stop following.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { APPLY_LABELS as PIECE_LABELS, getOverlayPreset, getPosterPresets, type ApplyPiece, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'
import OverlayPresetSelect from '@/components/title/OverlayPresetSelect.vue'
import type { FollowPiece } from '@/services/mediuxFollow'
import {
  applyBoxset, setBoxsetFollow, batchStatus, getBoxset, sendCollectionPosters, stopBoxset,
  getCollectionChoices, linkCollection,
  type BoxsetDetail, type CollectionPosterResult, type BoxsetItem, type LibraryRef, type CollectionChoice, type BoxsetCollection,
} from '@/services/boxsets'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{ boxsetId: string; library: LibraryRef }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'changed'): void }>()

const PIECES_ALL: ApplyPiece[] = ['poster', 'backdrop', 'logo', 'square_art', 'thumb', 'title_card']
const detail = ref<BoxsetDetail | null>(null)
const loading = ref(true)
const error = ref('')
const message = ref('')
const messageIsError = ref(false)
const pieces = ref<Set<ApplyPiece>>(new Set(['poster']))
const withOverlays = ref(false)
// Where "with overlays" gets them: this library's design preset.
const overlayPreset = ref<OverlayPreset | null>(null)
// The poster preset whose overlays get drawn (v1.9.14); starts on the one above.
const chosenOverlay = ref<PosterPreset | null>(null)
const running = ref(false)
const done = ref(0)
const total = ref(0)
const showMissing = ref(false)
// Collection posters (v1.9.22): the boxset's collection sets' own posters,
// sent to the matching collections on your servers.
const collections = computed(() => detail.value?.collections || [])
const collectionsOnServer = computed(() => collections.value.filter(c => c.servers.length))
// The boxset's own poster (v1.9.87) is always listed so it can be linked.
const setCollections = computed(() => collections.value.filter(c => !c.boxset))
const withCollections = ref(true)
const showAllCollections = ref(false)
// None match: show them all, so each can be linked by hand.
const shownCollections = computed(() => (showAllCollections.value || !collectionsOnServer.value.length
  ? collections.value : collections.value.filter(c => c.servers.length || c.boxset)))
const hiddenCollections = computed(() => setCollections.value.filter(c => !c.servers.length).length)
// Link a collection by hand (v1.9.59): when its name on your server is different.
const linking = ref<number | null>(null)
const choices = ref<CollectionChoice[] | null>(null)
const choiceFilter = ref('')
const linkBusy = ref(false)
const filteredChoices = computed(() => {
  const f = choiceFilter.value.trim().toLowerCase()
  return (choices.value || []).filter(c => !f || c.title.toLowerCase().includes(f))
})
async function startLink(c: BoxsetCollection) {
  linking.value = linking.value === c.tmdb_id ? null : c.tmdb_id
  choiceFilter.value = ''
  if (linking.value !== null && choices.value === null) {
    try {
      choices.value = (await getCollectionChoices(props.library)).collections
    } catch (e) {
      choices.value = []
      say(`Couldn't list your collections: ${(e as Error).message}`, true)
    }
  }
}
async function chooseLink(c: BoxsetCollection, target: CollectionChoice | null) {
  linkBusy.value = true
  try {
    await linkCollection(props.library, c.tmdb_id, target)
    linking.value = null
    // Only the collections change: keep the rest of the window as you set it.
    const fresh = await getBoxset(props.boxsetId, props.library)
    if (detail.value) detail.value = { ...detail.value, collections: fresh.collections }
    say(target ? `${c.title} is linked to ${target.title}.` : `${c.title} matches by name again.`)
  } catch (e) {
    say(`Couldn't link: ${(e as Error).message}`, true)
  } finally {
    linkBusy.value = false
  }
}
const sendingCollections = ref(false)
const serverName = (id: string) => (id.startsWith('plex') ? 'Plex' : id.startsWith('jellyfin') ? 'Jellyfin' : id.startsWith('emby') ? 'Emby' : id.startsWith('silo') ? 'Silo' : id)
function collectionText(r: CollectionPosterResult): string {
  const parts: string[] = []
  if (r.sent.length) parts.push(`Collection poster sent for ${r.sent.join(', ')}.`)
  if (r.missing.length) parts.push(`No matching collection on your servers for ${r.missing.join(', ')}.`)
  if (r.errors.length) parts.push(`Problems: ${r.errors.join('; ')}.`)
  return parts.join(' ')
}
async function sendCollections() {
  if (sendingCollections.value || running.value) return
  sendingCollections.value = true
  say('')
  try {
    const r = await sendCollectionPosters(props.boxsetId, props.library)
    say(collectionText(r) || 'Nothing to send.', r.errors.length > 0 && !r.sent.length)
  } catch (e) {
    say(`Couldn't send: ${(e as Error).message}`, true)
  } finally {
    sendingCollections.value = false
  }
}
let timer: number | undefined

const isTv = computed(() => props.library.media_type === 'tv')
// Title cards are for shows (v1.9.24).
const PIECES = computed<ApplyPiece[]>(() => PIECES_ALL.filter(p => p !== 'title_card' || isTv.value))
const kindWord = computed(() => (isTv.value ? 'show' : 'movie'))
// v1.9.161: "3 movies", for the Apply button and its tooltip.
const applyCount = computed(() => {
  const n = detail.value?.summary.in_library || 0
  return `${n} ${kindWord.value}${n === 1 ? '' : 's'}`
})
const applyCountText = computed(() => {
  if (!detail.value) return ''
  return followBoxset.value
    ? `Applies to the ${applyCount.value} in your library now, and to this boxset's ${kindWord.value}s added later`
    : `Applies to the ${applyCount.value} in your library now`
})

// Pieces at least one title in this library has in the boxset.
const available = computed(() => {
  const have = new Set<ApplyPiece>()
  for (const i of detail.value?.items || []) {
    if (!i.in_library) continue
    for (const p of PIECES_ALL) if (p !== 'title_card' && i.pieces[p as FollowPiece]) have.add(p)
    if (i.seasons) have.add('poster')
    if (i.title_cards) have.add('title_card')
  }
  return have
})

// Gallery filter (v1.9.13): all titles in the library, only followed, or not followed.
const statusFilter = ref<'all' | 'following' | 'not'>('all')
const visibleItems = computed<BoxsetItem[]>(() =>
  (detail.value?.items || []).filter(i =>
    (showMissing.value || i.in_library) &&
    (statusFilter.value === 'all' ||
      (statusFilter.value === 'following' ? i.status === 'following' : i.status !== 'following'))))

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
    followBoxset.value = detail.value.applied ? !!detail.value.applied.follow_new : true
    if (detail.value.applied?.pieces.length) {
      pieces.value = new Set(detail.value.applied.pieces)
      withOverlays.value = detail.value.applied.with_overlays
      // The overlay preset the last apply used (v1.9.22), when it still has overlays.
      const a = detail.value.applied
      if (a.overlay_template_id && a.overlay_preset_id) {
        const list = await getPosterPresets()
        const hit = list.find(p => p.template_id === a.overlay_template_id && p.preset_id === a.overlay_preset_id && p.has_overlays)
        if (hit) chosenOverlay.value = hit
      }
    }
  } catch (e) {
    error.value = `Couldn't load this boxset: ${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

function togglePiece(p: ApplyPiece) {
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
      else if (st.summary) say(`Applied to ${st.summary.applied} of ${st.total}.${st.summary.skipped ? ` ${st.summary.skipped} skipped.` : ''}${st.summary.collections ? ` ${collectionText(st.summary.collections)}` : ''}`)
      emit('changed')
      await load()
    }
  } catch { /* try again next tick */ }
}

// Follow boxset (v1.9.41): its titles that reach the library later get the
// same pieces and overlays. On for a new apply; on an applied boxset the box
// switches it straight away.
const followBoxset = ref(true)
async function toggleFollow() {
  if (!detail.value?.applied) return
  const on = followBoxset.value
  try {
    await setBoxsetFollow(props.boxsetId, props.library, on)
    say(on ? `Following the boxset: its ${kindWord.value}s added to your library later get it too.`
      : `${kindWord.value === 'show' ? 'Shows' : 'Movies'} added later won't get the boxset. Titles already applied keep following their sets.`)
    if (detail.value.applied) detail.value.applied.follow_new = on
  } catch (e) {
    followBoxset.value = !on
    say(`Couldn't change it: ${(e as Error).message}`, true)
  }
}

async function apply() {
  if (running.value || !pieces.value.size) return
  say('')
  try {
    const r = await applyBoxset(props.boxsetId, props.library, PIECES.value.filter(p => pieces.value.has(p)), withOverlays.value && pieces.value.has('poster') && !!chosenOverlay.value, chosenOverlay.value,
      withCollections.value && collectionsOnServer.value.length > 0, followBoxset.value)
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
  const { boxsetId, library } = props
  const ok = await confirmDialog({
    title: 'Stop following this boxset?',
    message: 'The artwork stays as it is; it just stops updating when the creator changes it.',
    confirmLabel: 'Stop following',
  })
  if (!ok) return
  try {
    const r = await stopBoxset(boxsetId, library)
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
            <p v-if="detail?.boxset.description" class="bw-desc" :title="detail.boxset.description">{{ detail.boxset.description }}</p>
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
            <p v-if="detail.other_kind_count" class="bw-note">
              It also has {{ detail.other_kind_count }} {{ isTv ? 'movies' : 'TV shows' }}; open it from a {{ isTv ? 'movie' : 'TV' }} library's Boxsets page to apply those.
            </p>

            <section v-if="collections.length" class="bw-colls" aria-label="Collections">
              <div class="bw-list-head">
                <h3 class="bw-h">Collection posters <span class="bw-count">{{ collectionsOnServer.length }}</span></h3>
                <div class="bw-chips">
                <button v-if="hiddenCollections && collectionsOnServer.length" type="button" class="bw-chip" :class="{ on: showAllCollections }"
                  :aria-pressed="showAllCollections" @click="showAllCollections = !showAllCollections">
                  {{ hiddenCollections }} not on your servers
                </button>
                <button type="button" class="bw-btn bw-btn-sm" :disabled="running || sendingCollections || !collectionsOnServer.length" @click="sendCollections">
                  {{ sendingCollections ? 'Sending…' : 'Send collection posters now' }}
                </button>
                </div>
              </div>
              <p v-if="!collectionsOnServer.length" class="bw-note">
                <template v-if="setCollections.length">None of this boxset's {{ setCollections.length }} collections match a collection on your servers by name.</template>
                <template v-else>No collection on your servers matches this boxset by name.</template>
                If yours is called something else, use Link to pick it.
              </p>
              <p v-else-if="collections.some(c => c.boxset && !c.servers.length)" class="bw-note">
                The boxset's own poster can go to a collection too: use Link under it to pick one (for example a collection with every film in the boxset).
              </p>
              <ul v-if="shownCollections.length" class="bw-grid">
                <li v-for="c in shownCollections" :key="c.tmdb_id" class="bw-item" :class="{ 'bw-missing': !c.servers.length }">
                  <div class="bw-poster">
                    <img v-if="c.thumb" :src="c.thumb" alt="" referrerpolicy="no-referrer" loading="lazy" />
                  </div>
                  <span class="bw-title" :title="c.title">{{ c.boxset ? 'Boxset poster' : c.title }}</span>
                  <span class="bw-meta">
                    <span v-if="c.servers.length" class="bw-status" :title="c.names.join(', ')">{{ c.linked ? `Linked to ${c.names.join(', ')}` : `On ${c.servers.map(serverName).join(', ')}` }}</span>
                    <span v-else class="bw-status">Not on your servers</span>
                  </span>
                  <button type="button" class="bw-link-btn" :disabled="linkBusy" @click="startLink(c)">
                    {{ linking === c.tmdb_id ? 'Cancel' : c.linked ? 'Change link' : 'Link' }}
                  </button>
                  <div v-if="linking === c.tmdb_id" class="bw-linker">
                    <input v-model="choiceFilter" class="bw-link-filter" placeholder="Find your collection" aria-label="Find your collection" />
                    <p v-if="choices === null" class="bw-note">Loading…</p>
                    <p v-else-if="!choices.length" class="bw-note">No collections found in this library. Scan it first.</p>
                    <ul v-else class="bw-link-list">
                      <li v-for="o in filteredChoices.slice(0, 50)" :key="o.server_id + ':' + o.rating_key">
                        <button type="button" :disabled="linkBusy" @click="chooseLink(c, o)">
                          {{ o.title }} <span class="bw-link-srv">{{ o.servers.map(serverName).join(', ') }}</span>
                        </button>
                      </li>
                    </ul>
                    <button v-if="c.linked" type="button" class="bw-link-btn" :disabled="linkBusy" @click="chooseLink(c, null)">Remove link</button>
                  </div>
                </li>
              </ul>
            </section>

            <div class="bw-list-head">
              <h3 class="bw-h">{{ isTv ? 'Shows' : 'Movies' }} <span class="bw-count">{{ visibleItems.length }}</span></h3>
              <div class="bw-chips" role="group" aria-label="Show">
                <button v-for="f in ([['all', 'All'], ['following', 'Following'], ['not', 'Not following']] as const)" :key="f[0]" type="button"
                  class="bw-chip" :class="{ on: statusFilter === f[0] }" :aria-pressed="statusFilter === f[0]" @click="statusFilter = f[0]">{{ f[1] }}</button>
                <button v-if="detail.summary.missing" type="button" class="bw-chip" :class="{ on: showMissing }" :aria-pressed="showMissing"
                  @click="showMissing = !showMissing">{{ detail.summary.missing }} not in your library</button>
              </div>
            </div>

            <ul v-if="visibleItems.length" class="bw-grid">
              <li v-for="i in visibleItems" :key="i.tmdb_id" class="bw-item" :class="{ 'bw-missing': !i.in_library }">
                <div class="bw-poster">
                  <img v-if="i.pieces.poster" :src="i.pieces.poster.thumb" alt="" referrerpolicy="no-referrer" loading="lazy" />
                  <span v-else class="bw-noimg">No poster in this boxset</span>
                  <img v-if="i.pieces.backdrop?.thumb" :src="i.pieces.backdrop.thumb" alt="Backdrop" title="Backdrop" class="bw-inset" referrerpolicy="no-referrer" loading="lazy" />
                  <span v-if="i.status === 'following'" class="bw-badge">Following</span>
                </div>
                <span class="bw-title" :title="i.title">{{ i.title }}</span>
                <span class="bw-meta">
                  <span v-if="i.year">{{ i.year }}</span>
                  <span class="bw-status" :class="'bw-s-' + i.status" :title="i.text">{{ i.text }}</span>
                </span>
              </li>
            </ul>
            <p v-else class="bw-note">{{ statusFilter === 'all' ? `None of this boxset's ${kindWord}s are in this library.` : `No ${kindWord}s match.` }}</p>
          </template>
        </div>

        <div v-if="detail && !loading" class="bw-bar">
          <div class="bw-bar-main">
            <div class="bw-chips" role="group" aria-label="Pieces to apply">
              <span class="bw-label">Apply</span>
              <button v-for="p in PIECES" :key="p" type="button" class="bw-chip" :class="{ on: pieces.has(p) }"
                :aria-pressed="pieces.has(p)" :disabled="running || !available.has(p)"
                :title="available.has(p) ? '' : 'This boxset has none for your titles'" @click="togglePiece(p)">{{ PIECE_LABELS[p] }}</button>
            </div>
            <div class="bw-overlays">
              <label class="bw-check">
                <input v-model="withOverlays" type="checkbox" :disabled="running || !pieces.has('poster') || !chosenOverlay" />
                Overlays on the posters from
              </label>
              <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" :disabled="running || !pieces.has('poster')" />
            </div>
            <label v-if="collectionsOnServer.length" class="bw-check">
              <input v-model="withCollections" type="checkbox" :disabled="running" />
              Also send the collection poster{{ collectionsOnServer.length === 1 ? '' : 's' }} ({{ collectionsOnServer.map(c => c.title).join(', ') }})
            </label>
            <label class="bw-check" :title="`Titles of this boxset that are not in your library yet get the same pieces${withOverlays ? ' and overlays' : ''} when they arrive, and follow their set`">
              <input v-model="followBoxset" type="checkbox" :disabled="running" @change="toggleFollow" />
              Follow boxset: also apply to its {{ kindWord }}s added to your library later<template v-if="detail.summary.missing"> ({{ detail.summary.missing }} not in it yet)</template>
            </label>
            <p v-if="message" class="bw-note" :class="{ 'bw-warn': messageIsError }" role="status">{{ message }}</p>
            <p v-else class="bw-note bw-hint">Each title follows the boxset and updates when the creator changes it. Editing a piece by hand stops that piece following.</p>
          </div>
          <div class="bw-buttons">
            <button v-if="detail.applied || detail.summary.following" type="button" class="bw-btn" :disabled="running" @click="stop">
              Stop following
            </button>
            <button type="button" class="bw-btn bw-primary" :disabled="running || !pieces.size || !detail.summary.in_library" :title="applyCountText" @click="apply">
              <template v-if="running">Applying {{ done }} of {{ total }}</template>
              <!-- v1.9.161: with Follow boxset ticked the button reads "Apply and follow
                   boxset"; the number of titles it applies to moves to its tooltip. -->
              <template v-else-if="followBoxset">{{ detail.applied ? 'Apply again and follow boxset' : 'Apply and follow boxset' }}</template>
              <template v-else>{{ detail.applied ? 'Apply again to' : 'Apply to' }} {{ applyCount }}</template>
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
/* Boxset window (v1.9.13 layout): a large sheet like the title window. The
   titles are a poster gallery; what to apply sits in a bar at the bottom. */
.bw-overlay {
  position: fixed; inset: 0; z-index: 900; padding: 24px;
  background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center;
}
.bw-panel {
  width: 100%; max-width: 1280px; height: 100%; max-height: 960px; display: flex; flex-direction: column;
  background: var(--surface); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 12px; overflow: hidden;
  box-shadow: 0 16px 48px rgba(0, 0, 0, 0.45);
}
:root[data-theme='light'] .bw-panel { background: #fff; }
.bw-header { display: flex; align-items: flex-start; gap: 16px; padding: 16px 20px; border-bottom: 1px solid var(--border); flex: none; }
.bw-colls { margin-bottom: 20px; }
.bw-link-btn { align-self: flex-start; background: none; border: none; padding: 0; color: var(--accent); font-size: var(--fs-meta); cursor: pointer; }
.bw-link-btn:disabled { opacity: 0.5; cursor: default; }
.bw-linker { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
.bw-link-filter { width: 100%; padding: 5px 8px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg-input, rgba(255,255,255,0.04)); color: var(--text-primary); font-size: var(--fs-small); }
.bw-link-list { list-style: none; margin: 0; padding: 0; max-height: 180px; overflow-y: auto; border: 1px solid var(--border); border-radius: 6px; }
.bw-link-list button { width: 100%; text-align: left; background: none; border: none; padding: 6px 8px; color: var(--text-primary); font-size: var(--fs-small); cursor: pointer; }
.bw-link-list button:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 10%, transparent); }
.bw-link-srv { color: var(--text-secondary); font-size: var(--fs-meta); }
.bw-btn.bw-btn-sm { padding: 5px 10px; font-size: var(--fs-small); }
.bw-cover { width: 56px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 6px; flex-shrink: 0; }
.bw-heading { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.bw-heading h2 { margin: 0; font-size: var(--fs-title); font-weight: 600; color: var(--text-primary); }
.bw-heading p { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); }
.bw-desc { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; max-width: 90ch; }
.bw-close { display: flex; padding: 6px; border-radius: 8px; border: 0; background: none; color: var(--text-secondary); cursor: pointer; }
.bw-close:hover { color: var(--text-primary); background: color-mix(in srgb, var(--text-primary) 7%, transparent); }

.bw-body { flex: 1; min-height: 0; padding: 16px 20px 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; }
.bw-note { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); line-height: 1.5; }
.bw-warn { color: #ff6b6b; }
.bw-h { margin: 0; font-size: var(--fs-body); font-weight: 600; display: flex; align-items: baseline; gap: 8px; }
.bw-count { font-size: var(--fs-meta); font-weight: 400; color: var(--text-secondary); }
.bw-label { color: var(--text-secondary); font-size: var(--fs-meta); margin-right: 2px; }
.bw-list-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }

.bw-chips { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.bw-chip {
  height: 28px; padding: 0 10px; border-radius: 999px; font-size: var(--fs-meta);
  border: 1px solid var(--border); background: transparent; color: var(--text-secondary); cursor: pointer;
}
.bw-chip:hover:not(:disabled) { color: var(--text-primary); }
.bw-chip.on { border-color: var(--accent); color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }
.bw-chip:disabled { opacity: 0.45; cursor: not-allowed; }

.bw-grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 18px 14px; }
.bw-item { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.bw-poster {
  position: relative; aspect-ratio: 2 / 3; border-radius: 6px; overflow: hidden;
  background: var(--surface-strong); border: 1px solid var(--border);
  display: flex; align-items: center; justify-content: center;
}
.bw-poster > img:first-child { width: 100%; height: 100%; object-fit: cover; display: block; }
.bw-noimg { font-size: var(--fs-meta); color: var(--text-secondary); text-align: center; padding: 8px; }
.bw-inset {
  position: absolute; right: 6px; bottom: 6px; width: 40%; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.35); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
}
.bw-badge {
  position: absolute; left: 6px; top: 6px; padding: 2px 7px; border-radius: 6px;
  font-size: var(--fs-caption); font-weight: 600; background: var(--accent); color: var(--accent-contrast);
}
.bw-title { font-size: var(--fs-small); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bw-meta { display: flex; gap: 8px; font-size: var(--fs-meta); color: var(--text-secondary); min-width: 0; }
.bw-status { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.bw-s-following { color: var(--accent); }
.bw-s-gone { color: #f0a020; }
.bw-missing { opacity: 0.5; }

.bw-bar {
  flex: none; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px 20px;
  padding: 12px 20px; border-top: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 3%, var(--surface));
}
:root[data-theme='light'] .bw-bar { background: #f7f9fc; }
.bw-bar-main { flex: 1 1 420px; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.bw-check { font-size: var(--fs-small); color: var(--text-secondary); display: flex; align-items: center; gap: 6px; }
.bw-check input { width: auto; margin: 0; accent-color: var(--accent); }
.bw-hint { font-size: var(--fs-meta); }
.bw-overlays { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.bw-overlays :deep(.ops-select) { height: 30px; }
.bw-buttons { display: flex; gap: 10px; flex: none; }
.bw-btn {
  min-height: 36px; padding: 0 14px; border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent);
  background: transparent; color: var(--text-primary); font-size: var(--fs-small); font-weight: 500; cursor: pointer; white-space: nowrap;
}
.bw-btn:hover:not(:disabled) { background: color-mix(in srgb, var(--text-primary) 7%, transparent); }
.bw-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.bw-primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.bw-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 88%, white); }

@media (max-width: 700px) {
  .bw-overlay { padding: 0; }
  .bw-panel { max-height: none; border-radius: 0; }
  .bw-grid { grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); gap: 12px 8px; }
  .bw-hint { display: none; }
  .bw-buttons { width: 100%; flex-direction: column-reverse; gap: 6px; }
  .bw-buttons .bw-btn { width: 100%; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .bw-warn { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .bw-s-following { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .bw-s-gone { color: color-mix(in srgb, #f0a020 55%, black); }
</style>
