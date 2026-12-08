<script setup lang="ts">
// Title window (Simposter v2 Phases 2 and 4): every piece of a movie's or TV show's artwork in
// one place. Each piece shows what's on the server now, whether it follows a
// MediUX set, and a tick box; the ticked pieces can be imported from a MediUX
// set or stop following. The existing editors open from here unchanged: the
// poster editor full screen, the others as their usual modals. For a TV show
// the poster editor is the app's own TvShowEditorPane (Quirk #13: its season
// state is fragile), so "Edit" on the poster asks the page to open it as before
// (`edit-poster`) instead of mounting a second copy here.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import EditorPane from '../editor/EditorPane.vue'
import LogoEditorModal from '../LogoEditorModal.vue'
import BackdropEditorModal from '../BackdropEditorModal.vue'
import SquareArtModal from '../SquareArtModal.vue'
import ThumbArtModal from '../ThumbArtModal.vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import type { MovieInput } from '@/services/types'
import {
  importAndFollow, importSummary, stopFollowing,
  type FollowPiece, type FollowRow, type FollowTitle,
} from '@/services/mediuxFollow'
import {
  getMediuxSets, getTitleInfo, PIECE_LABELS, pieceTag,
  type MediuxSetSummary, type TitleCopy, type TitleInfo,
} from '@/services/titleWindow'

type WindowMovie = MovieInput & {
  logo_url?: string | null
  art_url?: string | null
  square_art_url?: string | null
}

const props = defineProps<{ movie: WindowMovie }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'changed'): void; (e: 'edit-poster'): void }>()

const apiBase = getApiBase()
const router = useRouter()
const settings = useSettingsStore()

const isTv = computed(() => props.movie.mediaType === 'tv-show')
const mediaType = computed<'movie' | 'tv'>(() => (isTv.value ? 'tv' : 'movie'))
const tvQ = computed(() => (isTv.value ? 'is_tv=1&' : ''))

const PIECES: FollowPiece[] = ['poster', 'logo', 'backdrop', 'square_art', 'thumb']

const info = ref<TitleInfo | null>(null)
const infoError = ref('')
const images = ref<Partial<Record<FollowPiece, string | null>>>({})
const ticked = ref<Set<FollowPiece>>(new Set(['poster', 'logo', 'backdrop']))
const busy = ref(false)
const message = ref('')
const messageIsError = ref(false)
let stamp = Date.now()

const sets = ref<MediuxSetSummary[]>([])
const mediuxEnabled = ref(true)
const setsLoading = ref(false)
const setsError = ref('')
const chosenSet = ref<string | null>(null)

const editing = ref<FollowPiece | null>(null)
const changedSomething = ref(false)

const title = computed<FollowTitle | null>(() => {
  const m = props.movie
  if (m.library_id == null || (!m.tmdb_id && !m.tvdb_id)) return null
  return {
    server_id: m.server_id || 'plex-1',
    library_id: String(m.library_id),
    media_type: mediaType.value,
    tmdb_id: m.tmdb_id ? Number(m.tmdb_id) : null,
    tvdb_id: isTv.value && (m as any).tvdb_id ? Number((m as any).tvdb_id) : null,
  }
})

const copies = computed<TitleCopy[]>(() => info.value?.copies || [])
const ownServer = computed(() => props.movie.server_id || 'plex-1')
const plexCopy = computed(() => copies.value.find(c => c.type === 'plex') || null)
const thumbCopy = computed(() => copies.value.find(c => c.type === 'jellyfin' || c.type === 'emby') || null)
const serverNames = computed(() =>
  copies.value.map(c => mediaServerLabel(c.server_id, settings.mediaServers.value)).join(', '))

function rowFor(piece: FollowPiece): FollowRow | undefined {
  return info.value?.pieces.find(r => r.piece === piece && r.season_index === -1)
}

// TV: the season posters' follow rows, in season order.
const seasonRows = computed<FollowRow[]>(() =>
  (info.value?.pieces || []).filter(r => r.piece === 'poster' && r.season_index >= 0)
    .sort((a, b) => a.season_index - b.season_index))
const seasonsFollowing = computed(() => seasonRows.value.filter(r => r.status === 'following'))

function seasonLabel(i: number): string {
  return i === 0 ? 'Specials' : `Season ${i}`
}

async function stopSeason(r: FollowRow) {
  if (!title.value || busy.value) return
  busy.value = true
  say('')
  try {
    await stopFollowing(title.value, 'poster', r.season_index)
    say(`Stopped following ${seasonLabel(r.season_index).toLowerCase()}.`)
    await loadInfo()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

function canTake(piece: FollowPiece): boolean {
  if (!info.value) return true
  return (info.value.can_take[piece] || []).length > 0
}

function reasonFor(piece: FollowPiece): string {
  return info.value?.reasons[piece] || ''
}

function toggle(piece: FollowPiece) {
  if (!canTake(piece)) return
  const next = new Set(ticked.value)
  if (next.has(piece)) next.delete(piece)
  else next.add(piece)
  ticked.value = next
}

async function metaUrl(path: string): Promise<string | null> {
  try {
    const res = await fetch(`${apiBase}${path}`)
    if (!res.ok) return null
    const body = await res.json()
    return body.url ? `${apiBase}${body.url}` : null
  } catch {
    return null
  }
}

async function loadImages() {
  stamp = Date.now()
  const key = encodeURIComponent(props.movie.key)
  const lib = props.movie.library_id != null ? `&library_id=${encodeURIComponent(String(props.movie.library_id))}` : ''
  const [poster, logo, backdrop] = await Promise.all([
    metaUrl(isTv.value ? `/api/tv-show/${key}/poster?meta=1${lib}` : `/api/movie/${key}/poster?meta=1`),
    metaUrl(`/api/logo/${key}?${tvQ.value}meta=1`),
    metaUrl(`/api/backdrop/${key}?${tvQ.value}meta=1`),
  ])
  const sq = plexCopy.value
  const th = thumbCopy.value
  images.value = {
    poster: poster || props.movie.poster || null,
    logo,
    backdrop,
    square_art: sq ? `${apiBase}/api/square-art/${encodeURIComponent(sq.rating_key)}?${tvQ.value}thumb=1&v=${stamp}` : null,
    thumb: th ? `${apiBase}/api/thumb-art/${encodeURIComponent(th.rating_key)}?thumb=1&v=${stamp}` : null,
  }
}

function onImageError(piece: FollowPiece) {
  images.value = { ...images.value, [piece]: null }
}

async function loadInfo() {
  infoError.value = ''
  if (!title.value) {
    infoError.value = 'This title has no TMDb id yet, so MediUX sets and following are not available. Editing still works.'
    info.value = null
    return
  }
  try {
    info.value = await getTitleInfo(title.value)
    // Untick what no server can take.
    ticked.value = new Set([...ticked.value].filter(p => canTake(p)))
  } catch (e) {
    infoError.value = `Couldn't load this title: ${(e as Error).message}`
  }
}

async function loadSets() {
  if (!title.value?.tmdb_id) return
  setsLoading.value = true
  setsError.value = ''
  try {
    const out = await getMediuxSets(mediaType.value, title.value.tmdb_id)
    mediuxEnabled.value = out.enabled
    sets.value = out.sets
    const followedSet = rowFor('poster')?.status === 'following' ? rowFor('poster')?.set_id : null
    if (!chosenSet.value) chosenSet.value = followedSet || null
  } catch (e) {
    setsError.value = `Couldn't load MediUX sets: ${(e as Error).message}`
  } finally {
    setsLoading.value = false
  }
}

async function reload() {
  await loadInfo()
  await loadImages()
}

const followedSetIds = computed(() =>
  new Set((info.value?.pieces || []).filter(r => r.status === 'following').map(r => String(r.set_id))))

const chosen = computed(() => sets.value.find(s => s.set_id === chosenSet.value) || null)

// Ticked pieces the chosen set has and some server can take.
const importPieces = computed<FollowPiece[]>(() => {
  const s = chosen.value
  if (!s) return []
  return PIECES.filter(p => ticked.value.has(p) && s.pieces[p] && canTake(p))
})

const importHint = computed(() => {
  if (!chosen.value) return 'Pick a set below.'
  const seasonsNote = isTv.value && importPieces.value.includes('poster') && chosen.value.seasons
    ? ` The poster includes the set's ${chosen.value.seasons} season poster${chosen.value.seasons === 1 ? '' : 's'}.` : ''
  if (!ticked.value.size) return 'Tick the pieces to import.'
  if (!importPieces.value.length) return 'This set has none of the ticked pieces.'
  return `Imports ${importPieces.value.map(p => PIECE_LABELS[p].toLowerCase()).join(', ')} from ${chosen.value.creator || 'this creator'}'s set and follows them.${seasonsNote}`
})

function say(text: string, isError = false) {
  message.value = text
  messageIsError.value = isError
}

async function doImport(withOverlays: boolean) {
  if (!title.value || !chosen.value || !importPieces.value.length || busy.value) return
  busy.value = true
  say('')
  try {
    const r = await importAndFollow(title.value, chosen.value.set_id, importPieces.value, withOverlays)
    say(importSummary(r), r.status === 'error')
    if (r.sent.length) {
      changedSomething.value = true
      await reload()
    }
  } catch (e) {
    say(`Couldn't import: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

const tickedFollowing = computed(() => PIECES.filter(p => ticked.value.has(p) &&
  (rowFor(p)?.status === 'following' || (p === 'poster' && seasonsFollowing.value.length > 0))))

async function doStop() {
  if (!title.value || !tickedFollowing.value.length || busy.value) return
  busy.value = true
  say('')
  try {
    // null season = the piece and, for a TV poster, every season poster too.
    for (const p of tickedFollowing.value) await stopFollowing(title.value, p, null)
    say(`Stopped following: ${tickedFollowing.value.map(p => PIECE_LABELS[p].toLowerCase()).join(', ')}.`)
    await loadInfo()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

// --- Editors -------------------------------------------------------------

const editorMovie = computed<MovieInput>(() => ({ ...props.movie, mediaType: 'movie' }))
const otherServers = computed(() =>
  copies.value.filter(c => !(c.server_id === ownServer.value && c.rating_key === props.movie.key))
    .map(c => ({ server_id: c.server_id, rating_key: c.rating_key })))
const artItem = computed(() => ({
  key: props.movie.key,
  title: props.movie.title,
  year: props.movie.year,
  tmdb_id: props.movie.tmdb_id ? Number(props.movie.tmdb_id) : null,
  is_tv: isTv.value,
  server_id: ownServer.value,
  library_id: props.movie.library_id ?? null,
  other_servers: otherServers.value,
}))
const squareItem = computed(() => {
  const c = plexCopy.value
  return {
    key: c ? c.rating_key : props.movie.key,
    title: props.movie.title,
    year: props.movie.year,
    poster: props.movie.poster ?? null,
    logo_url: props.movie.logo_url ?? null,
    square_art_url: props.movie.square_art_url ?? null,
    tmdb_id: props.movie.tmdb_id ? Number(props.movie.tmdb_id) : null,
    mediaType: (isTv.value ? 'tv-show' : 'movie') as 'tv-show' | 'movie',
    library_id: c ? c.library_id : (props.movie.library_id ?? null),
    server_id: c ? c.server_id : ownServer.value,
  }
})
const thumbItem = computed(() => ({
  key: props.movie.key,
  title: props.movie.title,
  year: props.movie.year,
  tmdb_id: props.movie.tmdb_id ? Number(props.movie.tmdb_id) : null,
  mediaType: (isTv.value ? 'tv-show' : 'movie') as 'tv-show' | 'movie',
  library_id: props.movie.library_id ?? null,
  server_id: ownServer.value,
  other_servers: otherServers.value,
}))

function edit(piece: FollowPiece) {
  if (piece === 'poster' && isTv.value) {
    // The TV editor opens the usual way (the page closes this window).
    if (changedSomething.value) emit('changed')
    emit('edit-poster')
    return
  }
  editing.value = piece
}

async function closeEditor() {
  editing.value = null
  changedSomething.value = true
  // A send from the editor may have stopped following a piece.
  await reload()
}

// "Part of boxset ...": opens that boxset on this library's Boxsets page.
function openBoxset(id: string) {
  close()
  router.push({
    name: isTv.value ? 'tv-boxsets' : 'boxsets',
    query: { library: String(props.movie.library_id ?? ''), ...(props.movie.server_id && props.movie.server_id !== 'plex-1' ? { server: props.movie.server_id } : {}), open: id },
  })
}

function close() {
  if (changedSomething.value) emit('changed')
  emit('close')
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && !editing.value) close()
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

watch(() => props.movie.key, async () => {
  info.value = null
  sets.value = []
  chosenSet.value = null
  say('')
  await reload()
  loadSets()
}, { immediate: true })
</script>

<template>
  <Teleport to="body">
    <div v-if="editing !== 'poster'" class="tw-overlay" @click.self="close">
      <div class="tw-panel" role="dialog" aria-modal="true" :aria-label="movie.title">
        <div class="tw-header">
          <div class="tw-title">
            <span>{{ movie.title }}</span>
            <span v-if="movie.year" class="tw-year">{{ movie.year }}</span>
            <span v-if="serverNames" class="tw-servers">On {{ serverNames }}</span>
          </div>
          <button class="tw-close" title="Close" @click="close">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div class="tw-body">
          <p v-if="infoError" class="tw-note tw-warn">{{ infoError }}</p>
          <p v-for="b in info?.boxsets || []" :key="b.id" class="tw-note">
            Part of boxset <button type="button" class="tw-link" @click="openBoxset(b.id)">{{ b.title || `Boxset ${b.id}` }}</button>
          </p>

          <div class="tw-pieces">
            <div v-for="p in PIECES" :key="p" class="tw-piece" :class="{ 'tw-off': !canTake(p), 'tw-ticked': ticked.has(p) }">
              <label class="tw-piece-head">
                <input type="checkbox" :checked="ticked.has(p)" :disabled="!canTake(p)" @change="toggle(p)" />
                <span class="tw-piece-name">{{ PIECE_LABELS[p] }}</span>
              </label>
              <div class="tw-thumb" :class="'tw-thumb-' + p">
                <img v-if="images[p]" :src="images[p] as string" :alt="PIECE_LABELS[p]" @error="onImageError(p)" />
                <span v-else class="tw-empty">{{ canTake(p) ? 'None yet' : '' }}</span>
              </div>
              <span v-if="!canTake(p)" class="tw-tag tw-tag-off">{{ reasonFor(p) }}</span>
              <span v-else class="tw-tag" :class="'tw-tag-' + pieceTag(rowFor(p)).kind">{{ pieceTag(rowFor(p)).text }}</span>
              <button v-if="canTake(p)" type="button" class="tw-btn tw-edit" @click="edit(p)">Edit</button>
            </div>
            <div class="tw-piece tw-off tw-soon">
              <div class="tw-piece-head"><span class="tw-piece-name">Title cards</span></div>
              <div class="tw-thumb"><span class="tw-empty">Coming later</span></div>
            </div>
          </div>

          <section v-if="isTv && seasonRows.length" class="tw-seasons">
            <div class="tw-section-label">Season posters</div>
            <div v-for="r in seasonRows" :key="r.season_index" class="tw-season">
              <span class="tw-season-name">{{ seasonLabel(r.season_index) }}</span>
              <span class="tw-tag" :class="'tw-tag-' + pieceTag(r).kind">{{ pieceTag(r).text }}</span>
              <button v-if="r.status === 'following'" type="button" class="tw-btn" :disabled="busy" @click="stopSeason(r)">Stop</button>
            </div>
          </section>

          <div class="tw-actions">
            <button type="button" class="tw-btn" :disabled="busy || !tickedFollowing.length" @click="doStop">
              Stop following ticked
            </button>
            <p v-if="message" class="tw-note" :class="{ 'tw-warn': messageIsError }">{{ message }}</p>
          </div>

          <section v-if="title?.tmdb_id" class="tw-mediux">
            <div class="tw-section-label">Import from MediUX</div>
            <p v-if="!mediuxEnabled" class="tw-note">MediUX is off. Switch it on in Settings → Sources.</p>
            <p v-else-if="setsLoading" class="tw-note">Loading sets…</p>
            <p v-else-if="setsError" class="tw-note tw-warn">{{ setsError }}</p>
            <p v-else-if="!sets.length" class="tw-note">MediUX has no sets for this {{ isTv ? 'show' : 'movie' }}.</p>
            <template v-else>
              <div class="tw-sets">
                <button v-for="s in sets" :key="s.set_id" type="button" class="tw-set"
                  :class="{ 'tw-set-chosen': chosenSet === s.set_id }" @click="chosenSet = s.set_id">
                  <div class="tw-set-thumbs">
                    <img v-for="p in PIECES.filter(x => s.pieces[x]?.thumb)" :key="p" :src="s.pieces[p]?.thumb"
                      :alt="PIECE_LABELS[p]" :title="PIECE_LABELS[p]" :class="'tw-set-' + p" referrerpolicy="no-referrer" />
                  </div>
                  <div class="tw-set-meta">
                    <strong>{{ s.creator || 'Unknown creator' }}</strong>
                    <span>{{ s.title || 'Set ' + s.set_id }}</span>
                    <span class="tw-set-has">{{ PIECES.filter(x => s.pieces[x]).map(x => PIECE_LABELS[x]).join(', ') }}</span>
                    <span v-if="followedSetIds.has(s.set_id)" class="tw-tag tw-tag-following">Following</span>
                  </div>
                </button>
              </div>
              <p class="tw-note">{{ importHint }}</p>
              <div class="tw-import-buttons">
                <button type="button" class="tw-btn tw-primary" :disabled="busy || !importPieces.length" @click="doImport(false)">
                  {{ busy ? 'Working…' : 'Import ticked pieces' }}
                </button>
                <button type="button" class="tw-btn" :disabled="busy || !importPieces.includes('poster')"
                  title="The poster gets your overlays on top (Overlay only); the other pieces go as they are" @click="doImport(true)">
                  Import with my overlays
                </button>
              </div>
            </template>
          </section>
        </div>
      </div>
    </div>

    <!-- The poster editor, unchanged, full screen over the window. -->
    <div v-else class="tw-editor-layer">
      <div class="tw-editor-bar">
        <button type="button" class="tw-btn" @click="closeEditor">‹ Back to {{ movie.title }}</button>
      </div>
      <div class="tw-editor-body">
        <EditorPane :movie="editorMovie" @close="closeEditor" />
      </div>
    </div>
  </Teleport>

  <LogoEditorModal v-if="editing === 'logo'" :item="artItem" @close="closeEditor" @updated="closeEditor" />
  <BackdropEditorModal v-if="editing === 'backdrop'" :item="artItem" @close="closeEditor" @updated="closeEditor" />
  <SquareArtModal v-if="editing === 'square_art'" :item="squareItem" @close="closeEditor" @updated="closeEditor" />
  <ThumbArtModal v-if="editing === 'thumb'" :item="thumbItem" @close="closeEditor" @updated="closeEditor" />
</template>

<style scoped>
.tw-link { background: none; border: 0; padding: 0; color: var(--accent); font: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.tw-seasons { margin-top: 14px; display: flex; flex-direction: column; gap: 6px; }
.tw-season { display: flex; align-items: center; gap: 10px; }
.tw-season-name { min-width: 80px; color: var(--text-primary); }

.tw-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 900;
  padding: 20px;
}

.tw-panel {
  background: #12151f;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  width: 100%;
  max-width: 1100px;
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.6);
}

.tw-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}

.tw-title {
  font-size: 16px;
  font-weight: 600;
  color: #eef2ff;
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}

.tw-year,
.tw-servers {
  font-size: 13px;
  color: #6b7a99;
  font-weight: 400;
}

.tw-close {
  background: none;
  border: none;
  color: #6b7a99;
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
  display: flex;
}

.tw-close:hover { color: #eef2ff; }

.tw-body {
  padding: 18px 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.tw-pieces {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.tw-piece {
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}


.tw-piece.tw-off { opacity: 0.6; }

.tw-piece-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #eef2ff;
  cursor: pointer;
}

.tw-thumb {
  height: 170px;
  background: #0a0b12;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.tw-thumb img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.tw-empty {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.3);
}

.tw-tag {
  align-self: flex-start;
  font-size: 12px;
  color: #9aa6c2;
}

.tw-tag-following { color: #3dd6b7; }
.tw-tag-gone { color: #ffa502; }
.tw-tag-off { color: #6b7a99; }

.tw-btn {
  padding: 6px 12px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: #1a1f2e;
  color: #eef2ff;
  cursor: pointer;
  font-size: 12px;
}

.tw-btn:hover:not(:disabled) { border-color: rgba(61, 214, 183, 0.6); }
.tw-btn:disabled { opacity: 0.5; cursor: default; }

.tw-primary {
  background: #3dd6b7;
  border-color: #3dd6b7;
  color: #0a0b12;
  font-weight: 600;
}

.tw-edit { align-self: flex-start; }

.tw-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.tw-note {
  margin: 0;
  font-size: 12px;
  color: #9aa6c2;
}

.tw-warn { color: #ff4757; }

.tw-section-label {
  font-size: 11px;
  font-weight: 600;
  color: #6b7a99;
  margin-bottom: 10px;
}

.tw-mediux {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tw-sets {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
  max-height: 340px;
  overflow-y: auto;
}

.tw-set {
  display: flex;
  gap: 10px;
  text-align: left;
  padding: 8px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: #0f121b;
  color: #eef2ff;
  cursor: pointer;
}

.tw-set-chosen { border-color: #3dd6b7; background: rgba(61, 214, 183, 0.08); }

.tw-set-thumbs {
  display: flex;
  gap: 4px;
  align-items: center;
}

.tw-set-thumbs img {
  height: 64px;
  border-radius: 4px;
  object-fit: cover;
}

.tw-set-thumbs .tw-set-logo,
.tw-set-thumbs .tw-set-backdrop,
.tw-set-thumbs .tw-set-thumb {
  height: 36px;
  max-width: 64px;
  object-fit: contain;
}

.tw-set-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
  min-width: 0;
}

.tw-set-meta span { color: #9aa6c2; }
.tw-set-has { font-size: 11px; }

.tw-import-buttons {
  display: flex;
  gap: 10px;
}

.tw-editor-layer {
  position: fixed;
  inset: 0;
  z-index: 900;
  background: #0a0b12;
  display: flex;
  flex-direction: column;
}

.tw-editor-bar {
  padding: 8px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}

.tw-editor-body {
  flex: 1;
  overflow: auto;
}

@media (max-width: 900px) {
  .tw-pieces { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
