<script setup lang="ts">
import { useBottomBar } from '@/composables/useBottomBar'
import { isShortcut } from '@/composables/useLibraryKeys'
import { extraArtFor, thumbSlot } from '@/services/thumbTargets'
// Title page (Simposter v2.3): everything about one movie or TV show, shown in
// place of the list it was opened from: the poster and its plan, the other
// artwork per server, title cards and MediUX import. The existing editors open
// from here unchanged: the poster editor full screen, the others as their usual
// modals. For a TV show the poster editor is the app's own TvShowEditorPane
// (Quirk #13: its season state is fragile), so "Edit" on the poster asks the
// page to open it as before (`edit-poster`) instead of mounting a second copy.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import EditorPane from '../editor/EditorPane.vue'
import OverlayPresetSelect from './OverlayPresetSelect.vue'
import TitleCards from './TitleCards.vue'
import TitlePoster from './TitlePoster.vue'
import { usePosterPlan } from './usePosterPlan'
import { getTitleFacts, type CopyFacts } from './titleFacts'
import PageHeader from '@/components/ui/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { findBoxsets, type CollectionFind } from '@/services/boxsets'
import LogoEditorModal from '../LogoEditorModal.vue'
import BackdropEditorModal from '../BackdropEditorModal.vue'
import SquareArtModal from '../SquareArtModal.vue'
import ThumbArtModal from '../ThumbArtModal.vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { libraryWantsOverlays } from '@/services/posterModes'
import { useActivity } from '@/stores/activity'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import type { MovieInput } from '@/services/types'
import {
  importAndFollow, importSummary, refollow, stopFollowing,
  type FollowPiece, type FollowRow, type FollowTitle,
} from '@/services/mediuxFollow'
import {
  getMediuxSets, getTitleCollection, getTitleInfo, PIECE_LABELS, pieceTag,
  type MediuxSetSummary, type PosterPreset, type TitleCollection, type TitleCopy, type TitleInfo,
} from '@/services/titleWindow'
import { confirmDialog, dialogQueue } from '@/composables/useConfirm'

type WindowMovie = MovieInput & {
  logo_url?: string | null
  art_url?: string | null
  square_art_url?: string | null
}

const props = defineProps<{ movie: WindowMovie; /** The titles before and after it in the list as filtered and sorted. */ prev?: { title: string } | null; next?: { title: string } | null }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'changed'): void; (e: 'edit-poster'): void; (e: 'go', step: -1 | 1): void }>()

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
// MediUX couldn't be read just now (v1.9.63): not the same as "no sets".
const setsUnavailable = ref(false)
const setsStale = ref(false)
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
const importBar = ref<HTMLElement | null>(null)
useBottomBar(importBar)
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

// Follow a stopped piece again (v1.9.120): sends just that piece (one season
// poster, for a season row) from the set it followed, then follows it.
async function followAgain(piece: FollowPiece, r: FollowRow) {
  if (!title.value || busy.value) return
  const what = r.season_index >= 0 ? seasonLabel(r.season_index) : PIECE_LABELS[piece].toLowerCase()
  const who = r.creator || 'the creator'
  const shown = title.value
  const ok = await confirmDialog({
    title: `Follow ${who}'s ${what}${r.season_index >= 0 ? ' poster' : ''} again?`,
    message: `It's sent from the set now and replaces the one on ${serverNames.value || 'your servers'}.`,
    confirmLabel: 'Follow again',
    danger: true,
  })
  if (!ok || busy.value) return
  busy.value = true
  say('')
  try {
    await refollow(shown, piece, r.season_index)
    say(`Following ${who} again for ${r.season_index >= 0 ? what.toLowerCase() : `the ${what}`}.`)
    await reload()
  } catch (e) {
    say(`Couldn't follow again: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

// v2.2.0-beta.12: square art needs Plex and thumb art a server that takes it.
// With no such server set up their tiles are left out.
const setUpServers = computed(() => [
  ...(settings.plexActive.value ? ['plex-1'] : []),
  ...(settings.mediaServers.value || []).filter(s => s.enabled && s.type !== 'plex').map(s => s.id),
])
const shownPieces = computed(() => {
  if (!setUpServers.value.length) return PIECES  // settings not loaded yet
  const art = extraArtFor(setUpServers.value, settings.mediaServers.value)
  return PIECES.filter(p => p === 'square_art' ? art.squareArt : p === 'thumb' ? art.thumbArt : true)
})

function canTake(piece: FollowPiece): boolean {
  if (!info.value) {
    // No TMDb id (or not loaded yet): what this title's own servers take.
    const ids = [ownServer.value, ...(props.movie.other_servers || []).map(s => s.server_id)]
    const art = extraArtFor(ids, settings.mediaServers.value)
    return piece === 'square_art' ? art.squareArt : piece === 'thumb' ? art.thumbArt : true
  }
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
    infoError.value = useActivity().jobs.value.some(j => j.id === 'library-scan' && j.state === 'running')
      ? "The library scan hasn't read this title's TMDb id yet. Its poster plan and MediUX sets show once it has."
      : 'This title has no TMDb id yet, so MediUX sets and following are not available. Editing still works.'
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

async function loadSets(retry = false) {
  if (!title.value?.tmdb_id) return
  setsLoading.value = true
  setsError.value = ''
  try {
    const out = await getMediuxSets(mediaType.value, title.value.tmdb_id, retry)
    mediuxEnabled.value = out.enabled
    sets.value = out.sets
    setsUnavailable.value = !!out.unavailable
    setsStale.value = !!out.stale
    const followedSet = rowFor('poster')?.status === 'following' ? rowFor('poster')?.set_id : null
    if (!chosenSet.value) chosenSet.value = followedSet || null
  } catch (e) {
    setsError.value = `Couldn't load MediUX sets: ${(e as Error).message}`
  } finally {
    setsLoading.value = false
  }
}

// --- Collection and its boxsets (v1.9.15) ---------------------------------
// A movie's MediUX sets are one creator's artwork for this movie; many come
// from a collection set that is part of a bigger boxset. The collection comes
// from TMDb; its sets and their boxsets from the Boxsets page's own lookup.
const collection = ref<TitleCollection | null>(null)
const collectionSets = ref<CollectionFind['sets']>([])
const collectionLoading = ref(false)
const collectionError = ref('')
async function loadCollection() {
  collection.value = null
  collectionSets.value = []
  collectionError.value = ''
  if (isTv.value || !title.value?.tmdb_id) return
  try {
    collection.value = await getTitleCollection(title.value.tmdb_id)
  } catch { collection.value = null }
  if (!collection.value || !mediuxEnabled.value) return
  collectionLoading.value = true
  try {
    const r = await findBoxsets(collection.value.url)
    if (r.kind === 'collection') collectionSets.value = r.sets
  } catch (e) {
    collectionError.value = `Couldn't load its boxsets: ${(e as Error).message}`
  } finally {
    collectionLoading.value = false
  }
}
// set id → the boxset it belongs to, for the set cards.
const setBoxset = computed(() => {
  const m = new Map<string, { id: string; title: string }>()
  for (const s of collectionSets.value) if (s.boxset) m.set(String(s.set_id), s.boxset)
  return m
})
// Each boxset once, with the creators whose sets put it there.
const collectionBoxsets = computed(() => {
  const m = new Map<string, { id: string; title: string; creators: string[] }>()
  for (const s of collectionSets.value) {
    if (!s.boxset) continue
    const b = m.get(s.boxset.id) || { id: s.boxset.id, title: s.boxset.title, creators: [] }
    if (s.creator && !b.creators.includes(s.creator)) b.creators.push(s.creator)
    m.set(s.boxset.id, b)
  }
  return [...m.values()]
})
const looseSets = computed(() => collectionSets.value.filter(s => !s.boxset).length)
const chosenBoxset = computed(() => (chosenSet.value ? setBoxset.value.get(String(chosenSet.value)) || null : null))

async function reload() {
  await loadInfo()
  await loadImages()
  await loadFacts()
}

// --- Set gallery: filter and order (v1.9.12) ----------------------------
const setQuery = ref('')
// TV: only sets with episode title cards (v1.9.24).
const needCards = ref(false)
const anyCards = computed(() => isTv.value && sets.value.some(s => titleCardCount(s) > 0))
const setNeeds = ref<Set<FollowPiece>>(new Set())
function toggleNeed(p: FollowPiece) {
  const next = new Set(setNeeds.value)
  if (next.has(p)) next.delete(p)
  else next.add(p)
  setNeeds.value = next
}
const creatorRank = computed(() => {
  const m = new Map<string, number>()
  ;(settings.mediux.value?.creatorRanking || []).forEach((c, i) => m.set(String(c).toLowerCase(), i))
  return m
})
function rankOf(s: MediuxSetSummary): number {
  const r = creatorRank.value.get((s.creator || '').toLowerCase())
  return r === undefined ? -1 : r
}
// Pieces any set has, for the filter chips.
const setPieces = computed(() => shownPieces.value.filter(p => sets.value.some(s => s.pieces[p])))
// Followed sets first, then your ranked creators in rank order, then MediUX's
// own order (most popular first). Only the order changes, not what's listed.
const shownSets = computed(() => {
  const q = setQuery.value.trim().toLowerCase()
  const list = sets.value.filter(s =>
    (!q || (s.creator || '').toLowerCase().includes(q) || (s.title || '').toLowerCase().includes(q)) &&
    [...setNeeds.value].every(p => s.pieces[p]) && (!needCards.value || titleCardCount(s) > 0))
  const key = (s: MediuxSetSummary) => followedSetIds.value.has(s.set_id) ? 0 : rankOf(s) >= 0 ? 1 : 2
  return list.map((s, i) => ({ s, i })).sort((a, b) =>
    key(a.s) - key(b.s) || (key(a.s) === 1 ? rankOf(a.s) - rankOf(b.s) : 0) || a.i - b.i).map(x => x.s)
})
function setCover(s: MediuxSetSummary): string | undefined {
  return s.pieces.poster?.thumb || s.pieces.backdrop?.thumb || s.pieces.square_art?.thumb || s.pieces.thumb?.thumb ||
    s.title_card_cover || undefined
}
function titleCardCount(s: MediuxSetSummary): number {
  return Object.values(s.title_cards || {}).reduce((a, b) => a + b, 0)
}

const followedSetIds = computed(() =>
  new Set((info.value?.pieces || []).filter(r => r.status === 'following').map(r => String(r.set_id))))

const chosen = computed(() => sets.value.find(s => s.set_id === chosenSet.value) || null)

// Left pane: what's on the server now, or a preview of what the chosen set
// would put there. Clicking a set card switches to the preview.
const view = ref<'now' | 'preview'>('now')
const previewing = computed(() => view.value === 'preview' && !!chosen.value)
function pickSet(id: string) {
  chosenSet.value = id
  view.value = 'preview'
  // Several sets on one title (posters from one creator, title cards from
  // another): what follows another set starts unticked, so importing this one
  // doesn't replace it.
  const next = new Set([...ticked.value, ...heldBack])
  heldBack = PIECES.filter(p => next.has(p) && otherCreator(p))
  heldBack.forEach(p => next.delete(p))
  ticked.value = next
  const cardSets = cardsRef.value?.followSets || []
  withCards.value = !cardSets.length || cardSets.includes(id)
}
let heldBack: FollowPiece[] = []
/** The creator this piece follows, when that's not the chosen set. */
function otherCreator(p: FollowPiece): string {
  const row = rowFor(p)
  return row?.status === 'following' && String(row.set_id) !== String(chosenSet.value) ? row.creator || 'another set' : ''
}
// Who each piece comes from, for a title that follows several sets.
const followedBy = computed(() => {
  const by = new Map<string, string[]>()
  const add = (who: string, what: string) => by.set(who, [...(by.get(who) || []), what])
  for (const p of PIECES) if (rowFor(p)?.status === 'following') add(rowFor(p)?.creator || 'Unknown creator', PIECE_LABELS[p].toLowerCase())
  for (const [who, n] of Object.entries(cardsRef.value?.followCounts || {})) add(who, `${n} title card${n === 1 ? '' : 's'}`)
  return [...by].map(([who, what]) => `${what.join(', ')} from ${who}`)
})
// MediUX first is working on this title right now (v1.9.64): say so, since
// a new title's artwork takes a little while to arrive. Reload when it's done.
const activity = useActivity()
const norm = (t: string) => t.toLowerCase().replace(/\s*\(\d{4}\)\s*$/, '').trim()
const mediuxFirstHere = computed(() => activity.jobs.value.some(j => j.id === 'mediux-first' && j.state === 'running'
  && !!j.current && norm(j.current) === norm(props.movie.title || '')))
watch(mediuxFirstHere, (now, was) => { if (was && !now) void reload() })

// Pieces the chosen set doesn't have yet, ticked to wait for (v1.9.61): sent
// and followed when the creator adds them. Opt-in, so it starts empty.
const waitTicked = ref<Set<FollowPiece>>(new Set())
const waitCards = ref(false)
watch(chosenSet, () => { waitTicked.value = new Set(); waitCards.value = false })
function missing(p: FollowPiece): boolean {
  return !!chosen.value && !chosen.value.pieces[p]
}
function toggleWait(p: FollowPiece) {
  if (!canTake(p)) return
  const next = new Set(waitTicked.value)
  if (next.has(p)) next.delete(p)
  else next.add(p)
  waitTicked.value = next
}
// The tick box: in the preview, a piece the set lacks ticks "wait for it".
function isChecked(p: FollowPiece): boolean {
  return previewing.value && missing(p) ? waitTicked.value.has(p) : ticked.value.has(p)
}
function onCheck(p: FollowPiece) {
  if (previewing.value && missing(p)) toggleWait(p)
  else toggle(p)
}
type PreviewState = 'import' | 'unticked' | 'wait' | 'none' | 'off'
function previewState(p: FollowPiece): PreviewState {
  if (!canTake(p)) return 'off'
  if (missing(p)) return waitTicked.value.has(p) ? 'wait' : 'none'
  return ticked.value.has(p) ? 'import' : 'unticked'
}
const PREVIEW_TAG: Record<PreviewState, string> = {
  import: 'Import', unticked: 'Not ticked, stays', wait: 'Follow when added', none: 'Not in set, stays', off: '',
}
const PREVIEW_TIP: Partial<Record<PreviewState, string>> = {
  wait: 'The set has no such piece yet. Simposter sends it when the creator adds it, then follows it.',
  none: 'The set has no such piece yet. Tick it to get it when the creator adds it.',
}
const waitPieces = computed<FollowPiece[]>(() => PIECES.filter(p => waitTicked.value.has(p) && missing(p) && canTake(p)))
// TV: the set has no title cards yet.
// TV: Import + follow also starts the title card import for the cards ticked
// under Title cards (v1.9.62), when Title cards is ticked in the bar.
const cardsRef = ref<{ doImport: () => Promise<number | null>; tickedCount: number; running: boolean; setLoading: boolean;
  followSets: string[]; followCounts: Record<string, number>; cardOverlayDefault: string | null; cardOverlayPresets: { id: string; name: string }[]; loaded: boolean } | null>(null)
const withCards = ref(true)
// pr-116 edits: Simposter overlays on the MediUX title cards too, from a title
// card preset, apart from the poster's. Starts on the show's own choice (its
// rule or library); undefined until the show's cards are listed.
const cardOverlay = ref('')
const cardOverlaySeeded = ref(false)
watch(() => cardsRef.value?.loaded, ok => {
  if (!ok || cardOverlaySeeded.value) return
  cardOverlaySeeded.value = true
  cardOverlay.value = cardsRef.value?.cardOverlayDefault || ''
})
const cardOverlayArg = computed(() => (cardOverlaySeeded.value ? cardOverlay.value : undefined))
const cardOverlayChoices = computed(() => cardsRef.value?.cardOverlayPresets || [])
const setHasCards = computed(() => isTv.value && !!chosen.value && titleCardCount(chosen.value) > 0)
const cardsToSend = computed(() => (setHasCards.value && withCards.value && !cardsRef.value?.running && !cardsRef.value?.setLoading)
  ? (cardsRef.value?.tickedCount || 0) : 0)
const setLacksCards = computed(() => isTv.value && !!chosen.value && !titleCardCount(chosen.value))

// What's waiting for a set to add it, as saved.
function waitingFor(p: FollowPiece | 'title_card') {
  return (info.value?.waiting || []).find(w => w.piece === p)
}
function tagFor(p: FollowPiece): { text: string; kind: string } {
  const row = rowFor(p)
  const w = waitingFor(p)
  if (w && row?.status !== 'following') return { text: `Waiting for ${w.creator || 'a creator'}`, kind: 'following' }
  return pieceTag(row)
}
const cardsWaiting = computed(() => waitingFor('title_card'))
function previewSrc(p: FollowPiece): string | null {
  const st = previewState(p)
  if (st === 'import' || st === 'unticked') return chosen.value?.pieces[p]?.thumb || null
  return (images.value[p] as string) || null
}
function previewClick(p: FollowPiece) {
  const st = previewState(p)
  if (st === 'import' || st === 'unticked') toggle(p)
  else if (st === 'wait' || st === 'none') toggleWait(p)
  else edit(p)
}

// TV: season posters come with the poster, so they import when it does.
const seasonsImport = computed(() => previewState('poster') === 'import')
const seasonPreviewNote = computed(() => {
  const n = chosen.value?.season_posters?.length || 0
  const what = `${n} season poster${n === 1 ? '' : 's'}`
  if (seasonsImport.value) return `The set's ${what} come with the poster and replace those seasons' posters. Seasons the set doesn't have keep theirs.`
  return `The set has ${what}. They come with the poster: tick Poster to import them.`
})

// Ticked pieces the chosen set has and some server can take.
const importPieces = computed<FollowPiece[]>(() => {
  const s = chosen.value
  if (!s) return []
  return PIECES.filter(p => ticked.value.has(p) && s.pieces[p] && canTake(p))
})

const importHint = computed(() => {
  if (!chosen.value) return 'Pick a set to import from.'
  const seasonsNote = isTv.value && importPieces.value.includes('poster') && chosen.value.seasons
    ? ` The poster includes the set's ${chosen.value.seasons} season poster${chosen.value.seasons === 1 ? '' : 's'}.` : ''
  const nCards = cardsToSend.value
  const cardsNote = !setHasCards.value ? ''
    : nCards ? ` Also imports ${nCards} title card${nCards === 1 ? '' : 's'} (pick episodes under Title cards).`
      : ' Its title cards are not included: tick Title cards to add them.'
  const who = chosen.value.creator || 'the creator'
  const waits = [...waitPieces.value.map(p => PIECE_LABELS[p].toLowerCase()), ...(waitCards.value && setLacksCards.value ? ['title cards'] : [])]
  const waitNote = waits.length ? ` Follows when added: ${waits.join(', ')}. Sent as soon as ${who} adds them to the set.` : ''
  if (!importPieces.value.length && !waits.length && nCards) return `Imports and follows ${nCards} title card${nCards === 1 ? '' : 's'} (pick episodes under Title cards). Everything else stays as it is.`
  if (!importPieces.value.length && waits.length) return `${waitNote.trim()}${cardsNote} Everything else stays as it is.`
  if (!ticked.value.size) return `Tick the pieces to import.${cardsNote}`
  if (!importPieces.value.length) return `This set has none of the ticked pieces. Tick a piece it lacks to get it when ${who} adds it.${cardsNote}`
  return `Imports and follows: ${importPieces.value.map(p => PIECE_LABELS[p].toLowerCase()).join(', ')}.${seasonsNote}${waitNote} `
    + `When ${who} updates a followed piece, Simposter sends it again; change one by hand and that piece stops following. `
    + `Everything else stays as it is.${cardsNote}`
})

function say(text: string, isError = false) {
  message.value = text
  messageIsError.value = isError
}

// The library's design preset: the picker's starting choice.
const overlayPreset = computed(() => info.value?.overlay_preset ?? null)
// The poster preset whose overlays "Import with overlays" draws (v1.9.14).
const chosenOverlay = ref<PosterPreset | null>(null)
// One import button (v1.9.44): "Overlays" is a choice next to it, starting on
// what the title's poster has now (a followed set with overlays keeps them).
// v2.2.0: a title not following yet starts on the library's choice.
const withOverlays = ref(libraryWantsOverlays(settings.libraryGroups.value, ownServer.value, props.movie.library_id))
watch(() => rowFor('poster'), r => { if (r && r.status === 'following') withOverlays.value = !!r.with_overlays })
const posterTicked = computed(() => importPieces.value.includes('poster') || waitPieces.value.includes('poster'))
const waitList = computed<(FollowPiece | 'title_card')[]>(() =>
  [...waitPieces.value, ...(waitCards.value && setLacksCards.value ? ['title_card' as const] : [])])
const canImport = computed(() => importPieces.value.length > 0 || waitList.value.length > 0 || cardsToSend.value > 0)
const overlayNote = computed(() =>
  chosenOverlay.value
    ? `Draws the ${chosenOverlay.value.preset_name} overlays on the poster, and again whenever the set's poster updates. The other pieces go as they are; title cards have their own Card overlays choice.`
    : '')

async function doImport(withOverlays: boolean) {
  if (!title.value || !chosen.value || !canImport.value || busy.value) return
  // Anything sent now is confirmed first; waiting for a piece sends nothing yet.
  const sending = [...importPieces.value.map(p => PIECE_LABELS[p].toLowerCase()),
    ...(cardsToSend.value ? [`${cardsToSend.value} title card${cardsToSend.value === 1 ? '' : 's'}`] : [])]
  if (sending.length) {
    const key = props.movie.key
    const set = chosen.value.set_id
    const ov = !importPieces.value.includes('poster') || isCollection.value ? ''
      : withOverlays && chosenOverlay.value ? ` The poster gets overlays from ${chosenOverlay.value.preset_name}.` : ' The poster goes without overlays.'
    const ok = await confirmDialog({
      title: `Send ${chosen.value.creator || 'this creator'}'s artwork to ${serverNames.value || 'your servers'}?`,
      message: `Sends and follows: ${sending.join(', ')}.${ov}`,
      confirmLabel: 'Import',
    })
    if (!ok || busy.value || props.movie.key !== key || chosenSet.value !== set || !chosen.value) return
  }
  busy.value = true
  say('')
  try {
    const nCards = cardsToSend.value
    const pieces = [...importPieces.value, ...waitList.value]
    let text = ''
    let isError = false
    if (pieces.length) {
      const r = await importAndFollow(title.value, chosen.value.set_id, pieces, withOverlays,
        withOverlays ? chosenOverlay.value : null, waitList.value.length > 0)
      text = importSummary(r)
      isError = r.status === 'error'
      if (r.sent.length) {
        changedSomething.value = true
        await reload()
      } else if (r.waiting?.length) {
        await loadInfo()
      }
    }
    if (nCards && cardsRef.value) {
      // Runs in the background; its progress shows under Title cards.
      const ahead = await cardsRef.value.doImport()
      const what = `${nCards} title card${nCards === 1 ? '' : 's'}`
      if (ahead !== null) text = `${text} ${ahead ? `Queued ${what} behind ${ahead} other import${ahead === 1 ? '' : 's'}` : `Sending ${what}`}: progress is under Title cards.`.trim()
    }
    say(text, isError)
  } catch (e) {
    say(`Couldn't import: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

const tickedFollowing = computed(() => PIECES.filter(p => ticked.value.has(p) &&
  (rowFor(p)?.status === 'following' || !!waitingFor(p) || (p === 'poster' && seasonsFollowing.value.length > 0))))

async function stopWaitingCards() {
  if (!title.value || busy.value) return
  busy.value = true
  say('')
  try {
    await stopFollowing(title.value, 'title_card', null)
    say('Stopped waiting for title cards.')
    await loadInfo()
  } catch (e) {
    say(`Couldn't stop: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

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
  // What's on the server now (v2.2.0-beta.12): the editors said nothing was
  // cached because these were left out. The tile's own picture stands in.
  logo_url: props.movie.logo_url || images.value.logo || null,
  art_url: props.movie.art_url || images.value.backdrop || null,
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
  await posterPlan.reload()
}

// ── Poster plan and server facts ─────────────────────────────────────────
const isCollection = computed(() => props.movie.mediaType === 'collection')
const posterPlan = usePosterPlan(() => props.movie, {
  servers: () => serverNames.value,
  say: (text, isError) => say(text, isError),
  changed: () => { changedSomething.value = true; void loadFacts(); void loadInfo(); void loadImages() },
})

const allCopies = computed(() => copies.value.length
  ? copies.value.map(c => ({ server_id: c.server_id, rating_key: c.rating_key }))
  : [{ server_id: ownServer.value, rating_key: props.movie.key },
      ...(props.movie.other_servers || []).map(o => ({ server_id: o.server_id, rating_key: o.rating_key }))])
const facts = ref<CopyFacts[]>([])
async function loadFacts() {
  const key = props.movie.key
  try {
    const out = await getTitleFacts(allCopies.value)
    if (props.movie.key === key) facts.value = out
  } catch { facts.value = [] }
}

// "Re-check now": a check-only Overlay check of this title's posters.
const checking = ref(false)
const canRecheck = computed(() => posterPlan.applicable && facts.value.some(f => f.refreshable))
let gone = false
async function recheck() {
  if (checking.value) return
  const group = posterPlan.groupId
  const keys = facts.value.filter(f => f.refreshable).map(f => `${f.server_id}:${f.rating_key}:-1`)
  checking.value = true
  say('Checking the overlays. Nothing is sent.')
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/run`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group_id: group, apply: false, keys }),
    })
    if (res.status === 409) throw new Error('a check is already running for this library')
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText)
    let status: any = { state: 'running' }
    for (let i = 0; i < 120 && status.state === 'running' && !gone; i++) {
      await new Promise(r => window.setTimeout(r, 1000))
      status = await (await fetch(`${apiBase}/api/overlay-refresh/status?group_id=${encodeURIComponent(group)}`)).json()
    }
    if (status.state === 'running') { say('Still checking. See the overlay check page of this library.'); return }
    if (status.state === 'error') throw new Error(status.error || 'the check failed')
    const found = ((status.items || []) as { key: string; server_id: string; status: string; reason?: string }[])
      .filter(x => keys.includes(x.key))
    say(found.length
      ? `Checked: ${found.map(x => `${mediaServerLabel(x.server_id, settings.mediaServers.value)}: ${x.status === 'changed' ? 'the overlays would look different' : x.status}${x.reason ? ` (${x.reason})` : ''}`).join('; ')}. Nothing was sent.`
      : 'Checked: the overlays are up to date. Nothing was sent.')
    await loadFacts()
    await posterPlan.reload()
  } catch (e) {
    say(`Couldn't check: ${(e as Error).message}`, true)
  } finally {
    checking.value = false
  }
}

const posterTab = ref<InstanceType<typeof TitlePoster> | null>(null)
const canPreviewSend = computed(() => !!posterTab.value?.canPreview && !posterPlan.pausedText)
async function previewAndSend() {
  if (!canPreviewSend.value) { await posterPlan.apply(); return }
  tab.value = 'poster'
  if (!(await posterTab.value?.showAfter())) return
  if (posterPlan.missingOverlays) await posterPlan.checkAction('fix-overlays')
  else await posterPlan.apply()
}

// ── Tabs ─────────────────────────────────────────────────────────────────
type Tab = 'poster' | 'backdrop' | 'logo' | 'thumb' | 'square_art' | 'cards' | 'mediux'
const tab = ref<Tab>('poster')
const tabs = computed(() => {
  const art = (p: FollowPiece) => shownPieces.value.includes(p) && canTake(p)
  const out: { id: Tab; label: string }[] = [{ id: 'poster', label: 'Poster' }]
  out.push({ id: 'backdrop', label: 'Backdrop' }, { id: 'logo', label: 'Logo' })
  if (art('thumb')) out.push({ id: 'thumb', label: 'Thumb art' })
  if (art('square_art')) out.push({ id: 'square_art', label: 'Square art' })
  if (isTv.value && title.value?.tmdb_id) out.push({ id: 'cards', label: 'Title cards' })
  if (title.value?.tmdb_id) out.push({ id: 'mediux', label: 'MediUX import' })
  return out
})
watch(tabs, t => { if (!t.some(x => x.id === tab.value)) tab.value = 'poster' })
function onTabKey(e: KeyboardEvent) {
  const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
  if (!step) return
  e.preventDefault()
  const list = tabs.value
  const i = (list.findIndex(t => t.id === tab.value) + step + list.length) % list.length
  tab.value = list[i]!.id
  void nextTick(() => document.getElementById(`tp-tab-${tab.value}`)?.focus())
}

// Backdrop, logo, thumb art and square art: what each server copy has cached.
const artPiece = computed<FollowPiece | null>(() =>
  (['backdrop', 'logo', 'thumb', 'square_art'] as Tab[]).includes(tab.value) ? tab.value as FollowPiece : null)
const brokenArt = ref<Set<string>>(new Set())
const artCopies = computed(() => {
  const piece = artPiece.value
  if (!piece) return []
  const takes = info.value?.can_take[piece]
  return allCopies.value.filter(c => !takes || takes.includes(c.server_id)).map(c => {
    const rk = encodeURIComponent(c.rating_key)
    const asBackdrop = piece === 'thumb' && thumbSlot(c.server_id, settings.mediaServers.value) === 'backdrop'
    const path = piece === 'logo' ? `logo/${rk}?` : piece === 'square_art' ? `square-art/${rk}?thumb=1&${tvQ.value}`
      : piece === 'thumb' && !asBackdrop ? `thumb-art/${rk}?thumb=1&` : `backdrop/${rk}?thumb=1&${tvQ.value}`
    return {
      server: mediaServerLabel(c.server_id, settings.mediaServers.value),
      id: `${piece}:${c.server_id}:${c.rating_key}:${stamp}`,
      src: `${apiBase}/api/${path}v=${stamp}`,
      note: asBackdrop ? 'Shows the backdrop as thumb art' : '',
    }
  })
})
function onBrokenArt(id: string) {
  brokenArt.value = new Set(brokenArt.value).add(id)
}

async function stopPiece(piece: FollowPiece) {
  if (!title.value || busy.value) return
  busy.value = true
  say('')
  try {
    await stopFollowing(title.value, piece, piece === 'poster' ? -1 : null)
    say(`Stopped following the ${PIECE_LABELS[piece].toLowerCase()}.`)
    await loadInfo()
    await posterPlan.reload()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}

// ── The page itself ──────────────────────────────────────────────────────
// It takes the content area over from the list, which stays mounted (hidden),
// so its filters, page and scroll position are as they were on the way back.
const route = useRoute()
const host = document.querySelector('.main-pane') ? '.main-pane' : 'body'
const listName = computed(() => (isTv.value ? 'TV shows' : 'Movies'))
// The library group's name, else the list it came from.
const libraryName = computed(() => (settings.libraryGroups.value || []).find(g => (g.members || [])
  .some(m => m.serverId === ownServer.value && String(m.libraryId) === String(props.movie.library_id)))?.name || listName.value)
const pageId = `tp-${Date.now()}`
const openedAt = route.fullPath
let listScroll = 0

// "Part of boxset ...": opens that boxset on this library's Boxsets page.
function openBoxset(id: string) {
  finish()
  router.push({
    name: isTv.value ? 'tv-boxsets' : 'boxsets',
    query: { library: String(props.movie.library_id ?? ''), ...(props.movie.server_id && props.movie.server_id !== 'plex-1' ? { server: props.movie.server_id } : {}), open: id },
  })
}

function finish() {
  if (changedSomething.value) emit('changed')
  emit('close')
}
// Our own history entry (below) makes the browser's Back close the page.
function close() {
  if (window.history.state?.titlePage === pageId) window.history.back()
  else finish()
}
// The address names the title, so a reload or a bookmark opens it again.
function titleAddress(): string {
  const url = new URL(window.location.href)
  url.searchParams.set('title', String(props.movie.key))
  return url.pathname + url.search + url.hash
}
function pushEntry() {
  const state = window.history.state || {}
  window.history.pushState({ ...state, position: (state.position ?? 0) + 1, titlePage: pageId }, '', titleAddress())
}
function onPop() {
  if (window.history.state?.titlePage === pageId) return
  // Back while an editor is open closes the editor, not the page.
  if (editing.value) { pushEntry(); void closeEditor() }
  // A title card designer or a dialog is open: stay, so its work isn't lost.
  else if (document.querySelector('[aria-modal="true"], .tad-overlay') || dialogQueue.value.length) pushEntry()
  else finish()
}
// Another page or library picked in the menu.
watch(() => route.fullPath, p => { if (p !== openedAt) finish() })

function step(by: -1 | 1) {
  if (!(by < 0 ? props.prev : props.next)) return
  if (changedSomething.value) emit('changed')
  ;(window as any).__titleStep = { scroll: listScroll }
  emit('go', by)
}
function onKey(e: KeyboardEvent) {
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !editing.value && !dialogQueue.value.length && isShortcut(e)
    && !(e.target as HTMLElement | null)?.closest?.('[role="tablist"]')) {
    e.preventDefault()
    step(e.key === 'ArrowLeft' ? -1 : 1)
    return
  }
  if (e.key !== 'Escape' || e.defaultPrevented || editing.value || dialogQueue.value.length) return
  if ((e.target as HTMLElement | null)?.matches?.('input, select, textarea')) return
  if (document.querySelector('[aria-modal="true"], .tad-overlay')) return
  close()
}

onMounted(() => {
  listScroll = window.scrollY
  document.querySelector('.main-pane')?.classList.add('title-page-open')
  window.scrollTo(0, 0)
  // Coming from the title before or after: take over its place in the browser's history.
  const from = (window as any).__titleStep as { scroll: number } | undefined
  if (from) {
    delete (window as any).__titleStep
    listScroll = from.scroll
    window.history.replaceState({ ...window.history.state, titlePage: pageId }, '', titleAddress())
  } else pushEntry()
  window.addEventListener('keydown', onKey)
  window.addEventListener('popstate', onPop)
})
onBeforeUnmount(() => {
  gone = true
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('popstate', onPop)
  document.querySelector('.main-pane')?.classList.remove('title-page-open')
  if (!(window as any).__titleStep && route.path === openedAt.split('?')[0]) {
    const y = listScroll
    requestAnimationFrame(() => window.scrollTo(0, y))
  }
})

watch(() => props.movie.key, async () => {
  info.value = null
  sets.value = []
  facts.value = []
  chosenSet.value = null
  view.value = 'now'
  tab.value = 'poster'
  say('')
  await reload()
  await loadSets()
  loadCollection()
}, { immediate: true })
</script>

<template>
  <Teleport :to="host">
    <div v-if="editing !== 'poster'" class="tp">
      <a href="#" class="tp-back" @click.prevent="close">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>
        {{ listName }}
      </a>
      <div v-if="prev || next" class="tp-steps">
        <UiButton size="sm" variant="ghost" :disabled="!prev" :title="prev ? `${prev.title} (Left arrow key)` : 'First title'" aria-label="Previous title" @click="step(-1)">‹ Previous</UiButton>
        <UiButton size="sm" variant="ghost" :disabled="!next" :title="next ? `${next.title} (Right arrow key)` : 'Last title'" aria-label="Next title" @click="step(1)">Next ›</UiButton>
      </div>
      <PageHeader :title="movie.year ? `${movie.title} (${movie.year})` : String(movie.title)" flush>
        <template #subtitle>{{ libraryName }}<template v-if="serverNames"> · on {{ serverNames }}</template></template>
        <template #actions>
          <UiButton @click="edit('poster')">Open in designer</UiButton>
          <UiButton v-if="canRecheck" :busy="checking" title="Check this title's overlays. Nothing is sent." @click="recheck">Re-check now</UiButton>
          <UiButton v-if="posterPlan.applicable && posterPlan.canApply" variant="primary" :disabled="posterPlan.saving || checking" @click="previewAndSend">
            {{ canPreviewSend ? 'Preview and send' : 'Send by plan now' }}
          </UiButton>
        </template>
      </PageHeader>

      <p v-if="infoError" class="tw-note tw-warn">{{ infoError }}</p>
      <p v-for="b in info?.boxsets || []" :key="b.id" class="tw-note">
        Part of boxset <button type="button" class="tw-link" @click="openBoxset(b.id)">{{ b.title || `Boxset ${b.id}` }}</button>
      </p>
      <p v-if="mediuxFirstHere" class="tw-note tw-msg" role="status">
        MediUX is sending this {{ isTv ? 'show' : 'movie' }}'s artwork from your ranked creators now. It shows here when it's done.
        Importing a set by hand switches the {{ isTv ? 'show' : 'movie' }} to that set instead.
      </p>
      <p v-if="message" class="tw-note tw-msg" :class="{ 'tw-warn': messageIsError }" role="status">{{ message }}</p>

      <div class="tp-tabs" role="tablist" aria-label="Artwork" @keydown="onTabKey">
        <button v-for="t in tabs" :id="`tp-tab-${t.id}`" :key="t.id" type="button" role="tab" :aria-selected="tab === t.id"
          :tabindex="tab === t.id ? 0 : -1" :class="{ on: tab === t.id }" @click="tab = t.id">{{ t.label }}</button>
      </div>

      <div v-show="tab === 'poster'" role="tabpanel" aria-labelledby="tp-tab-poster">
        <TitlePoster ref="posterTab" :movie="movie" :p="posterPlan" :poster="(images.poster as string) || null" :facts="facts"
          @edit="edit('poster')" @image-error="onImageError('poster')">
          <section v-if="rowFor('poster') || waitingFor('poster')" class="tp-follow">
            <span class="tw-tag" :class="'tw-tag-' + tagFor('poster').kind">Poster: {{ tagFor('poster').text }}</span>
            <button v-if="rowFor('poster')?.status === 'following' || waitingFor('poster')" type="button" class="tw-btn tw-btn-sm" :disabled="busy" @click="stopPiece('poster')">Stop following</button>
            <button v-else-if="rowFor('poster')?.status === 'dropped'" type="button" class="tw-btn tw-btn-sm" :disabled="busy"
              @click="followAgain('poster', rowFor('poster')!)">Follow {{ rowFor('poster')?.creator || 'the set' }} again</button>
          </section>
          <section v-if="isTv" class="tp-seasons" aria-label="Season posters">
            <div class="tp-follow">
              <h2 class="tw-h">Season posters</h2>
              <button type="button" class="tw-btn tw-btn-sm" @click="edit('poster')">Edit season posters</button>
            </div>
            <ul v-if="seasonRows.length" class="tw-seasons">
              <li v-for="r in seasonRows" :key="r.season_index" class="tw-season">
                <span class="tw-season-name">{{ seasonLabel(r.season_index) }}</span>
                <span class="tw-tag" :class="'tw-tag-' + pieceTag(r).kind">{{ pieceTag(r).text }}</span>
                <button v-if="r.status === 'following'" type="button" class="tw-btn tw-btn-sm" :disabled="busy" @click="stopSeason(r)">Stop</button>
                <button v-else-if="r.status === 'dropped'" type="button" class="tw-btn tw-btn-sm" :disabled="busy"
                  :title="`Send ${r.creator || 'the creator'}'s ${seasonLabel(r.season_index).toLowerCase()} poster again and follow it`"
                  @click="followAgain('poster', r)">Follow again</button>
              </li>
            </ul>
          </section>
        </TitlePoster>
      </div>

      <div v-if="artPiece" role="tabpanel" :aria-labelledby="`tp-tab-${tab}`" class="tp-art">
        <div class="tp-follow">
          <span v-if="canTake(artPiece)" class="tw-tag" :class="'tw-tag-' + tagFor(artPiece).kind">{{ tagFor(artPiece).text }}</span>
          <button v-if="canTake(artPiece)" type="button" class="tw-btn tw-primary" @click="edit(artPiece)">Edit {{ PIECE_LABELS[artPiece].toLowerCase() }}</button>
          <button v-if="rowFor(artPiece)?.status === 'following' || waitingFor(artPiece)" type="button" class="tw-btn" :disabled="busy" @click="stopPiece(artPiece)">Stop following</button>
          <button v-else-if="rowFor(artPiece)?.status === 'dropped'" type="button" class="tw-btn" :disabled="busy"
            @click="followAgain(artPiece, rowFor(artPiece)!)">Follow {{ rowFor(artPiece)?.creator || 'the set' }} again</button>
        </div>
        <p v-if="!canTake(artPiece)" class="tw-note">{{ reasonFor(artPiece) || 'No server with this title takes it.' }}</p>
        <div v-else class="tp-art-grid" :class="'tp-art-' + artPiece">
          <figure v-for="c in artCopies" :key="c.id">
            <div class="tw-thumb">
              <img v-if="!brokenArt.has(c.id)" :src="c.src" :alt="`${PIECE_LABELS[artPiece]} on ${c.server}`" @error="onBrokenArt(c.id)" />
              <span v-else class="tw-empty">None cached</span>
            </div>
            <figcaption>{{ c.server }}<span v-if="c.note"> · {{ c.note }}</span></figcaption>
          </figure>
        </div>
      </div>

      <div v-show="tab === 'mediux'" role="tabpanel" aria-labelledby="tp-tab-mediux">
        <div class="tw-body">
          <aside class="tw-current">
            <div class="tw-section-head">
              <div v-if="chosen" class="tw-seg" role="group" aria-label="Show">
                <button type="button" :class="{ on: !previewing }" :aria-pressed="!previewing" @click="view = 'now'">On your server</button>
                <button type="button" :class="{ on: previewing }" :aria-pressed="previewing" @click="view = 'preview'">After import</button>
              </div>
              <h3 v-else class="tw-h">On your server</h3>
              <button v-if="!previewing" type="button" class="tw-btn tw-btn-sm" :disabled="busy || !tickedFollowing.length" @click="doStop">
                Stop following ticked
              </button>
            </div>
            <p v-if="previewing && chosen" class="tw-note tw-sub">
              What {{ chosen.creator || 'this creator' }}'s set puts on your server, with what's there now in the corner. Click a piece to tick or untick it.
            </p>
            <p v-else class="tw-note tw-sub">Click a piece to edit it. Tick the pieces a MediUX import should replace.</p>
            <div class="tw-pieces" :class="{ 'tw-no-square': !shownPieces.includes('square_art') }">
              <div v-for="p in shownPieces" :key="p" class="tw-piece" :class="['tw-piece-' + p, { 'tw-off': !canTake(p), 'tw-ticked': ticked.has(p) }]">
                <div class="tw-piece-head">
                  <label class="tw-piece-pick">
                    <input type="checkbox" :checked="isChecked(p)" :disabled="!canTake(p)" @change="onCheck(p)" />
                    <span class="tw-piece-name">{{ PIECE_LABELS[p] }}</span>
                  </label>
                  <span v-if="previewing && canTake(p)" class="tw-tag" :class="'tw-pv-tag-' + previewState(p)" :title="PREVIEW_TIP[previewState(p)] || (otherCreator(p) ? `Follows ${otherCreator(p)}. Tick it to replace that with this set's.` : PREVIEW_TAG[previewState(p)])">{{ otherCreator(p) && previewState(p) === 'unticked' ? `Stays with ${otherCreator(p)}` : PREVIEW_TAG[previewState(p)] }}</span>
                  <span v-else-if="canTake(p)" class="tw-tag" :class="'tw-tag-' + tagFor(p).kind" :title="tagFor(p).text">{{ tagFor(p).text }}</span>
                </div>
                <button v-if="canTake(p) && previewing" type="button" class="tw-thumb tw-thumb-btn tw-pv"
                  :class="'tw-pv-' + previewState(p)"
                  :aria-label="`${isChecked(p) ? 'Untick' : 'Tick'} ${PIECE_LABELS[p].toLowerCase()}`"
                  @click="previewClick(p)">
                  <img v-if="previewSrc(p)" :src="previewSrc(p) as string" alt="" />
                  <span v-else class="tw-empty">None yet</span>
                  <span v-if="(previewState(p) === 'import' || previewState(p) === 'unticked')" class="tw-pv-now">
                    <img v-if="images[p]" :src="images[p] as string" alt="" />
                    <em :class="{ 'tw-pv-none-now': !images[p] }">{{ images[p] ? 'Now' : 'Now: none' }}</em>
                  </span>
                </button>
                <button v-else-if="canTake(p)" type="button" class="tw-thumb tw-thumb-btn"
                  :aria-label="`Edit ${PIECE_LABELS[p].toLowerCase()}`" @click="edit(p)">
                  <img v-if="images[p]" :src="images[p] as string" alt="" @error="onImageError(p)" />
                  <span v-else class="tw-empty">None yet</span>
                  <span class="tw-edit-chip" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
                    Edit
                  </span>
                </button>
                <div v-else class="tw-thumb">
                  <img v-if="images[p]" :src="images[p] as string" :alt="PIECE_LABELS[p]" @error="onImageError(p)" />
                  <!-- Why it can't be taken, in the tile: the header is too narrow for it (v1.9.54). -->
                  <span v-if="reasonFor(p)" class="tw-off-reason" :class="{ 'tw-off-reason-over': images[p] }">{{ reasonFor(p) }}</span>
                </div>
                <button v-if="!previewing && canTake(p) && rowFor(p)?.status === 'dropped'" type="button"
                  class="tw-link tw-refollow" :disabled="busy"
                  :title="`Send ${rowFor(p)?.creator || 'the creator'}'s ${PIECE_LABELS[p].toLowerCase()} again and follow it`"
                  @click="followAgain(p, rowFor(p)!)">Follow {{ rowFor(p)?.creator || 'the set' }} again</button>
              </div>
            </div>

            <p v-if="!previewing && cardsWaiting" class="tw-note tw-wait-cards">
              Title cards: waiting for {{ cardsWaiting.creator || 'the creator' }} to add them to the set.
              <button type="button" class="tw-btn tw-btn-sm" :disabled="busy" @click="stopWaitingCards">Stop</button>
            </p>
            <label v-if="previewing && setLacksCards && mediuxEnabled" class="tw-note tw-wait-cards">
              <input v-model="waitCards" type="checkbox" />
              This set has no title cards yet. Get them when {{ chosen?.creator || 'the creator' }} adds them.
            </label>

            <template v-if="previewing && isTv && chosen?.season_posters?.length">
              <h3 class="tw-h tw-h-gap">Season posters</h3>
              <p class="tw-note tw-sub">
                {{ seasonPreviewNote }}
              </p>
              <div class="tw-pv-seasons">
                <figure v-for="sp in chosen.season_posters" :key="sp.season" class="tw-pv-season" :class="{ 'tw-pv-season-off': !seasonsImport }">
                  <img :src="sp.thumb" alt="" loading="lazy" />
                  <figcaption>{{ seasonLabel(sp.season) }}</figcaption>
                </figure>
              </div>
            </template>

            <section v-if="collection" class="tw-coll" aria-label="Collection">
              <h3 class="tw-h tw-h-gap">Collection</h3>
              <p class="tw-note">
                Part of <a :href="collection.url" target="_blank" rel="noopener" class="tw-ext">{{ collection.title }}</a> on MediUX.
              </p>
              <p v-if="collectionLoading" class="tw-note">Looking for boxsets…</p>
              <p v-else-if="collectionError" class="tw-note tw-warn">{{ collectionError }}</p>
              <template v-else-if="collectionSets.length">
                <ul v-if="collectionBoxsets.length" class="tw-boxsets">
                  <li v-for="b in collectionBoxsets" :key="b.id">
                    <div class="tw-boxset-main">
                      <span class="tw-boxset-title">{{ b.title || `Boxset ${b.id}` }}</span>
                      <span class="tw-boxset-by">By {{ b.creators.join(', ') || 'unknown creator' }}</span>
                    </div>
                    <button type="button" class="tw-btn tw-btn-sm" @click="openBoxset(b.id)">Open boxset</button>
                  </li>
                </ul>
                <p class="tw-note tw-sub2">
                  <template v-if="collectionBoxsets.length">A boxset covers every title in it: open one to see and apply the whole series.</template>
                  <template v-else>None of its sets are part of a boxset.</template>
                  <template v-if="looseSets">{{ ' ' }}{{ looseSets }} set{{ looseSets === 1 ? ' isn’t' : 's aren’t' }} in a boxset; <a :href="collection.url" target="_blank" rel="noopener" class="tw-ext">see them on MediUX</a>.</template>
                </p>
              </template>
            </section>
          </aside>

          <section v-if="title?.tmdb_id" class="tw-mediux" aria-label="MediUX sets">
            <div class="tw-mediux-head">
              <h3 class="tw-h">MediUX sets for this {{ isTv ? 'show' : 'movie' }} <span v-if="sets.length" class="tw-count">{{ shownSets.length === sets.length ? sets.length : `${shownSets.length} of ${sets.length}` }}</span></h3>
              <p v-if="followedBy.length" class="tw-note">Following: {{ followedBy.join('; ') }}. Pick another set to add its artwork; what you already follow stays unless you tick it.</p>
              <p v-if="sets.length" class="tw-note tw-sub2">Each card is one creator's artwork for {{ movie.title }}.<template v-if="setBoxset.size"> Cards marked with a boxset are part of a bigger series: open it from Collection to apply it to every title.</template></p>
              <div v-if="sets.length" class="tw-filters">
                <input v-model="setQuery" type="search" class="tw-search" placeholder="Creator or set name" aria-label="Filter sets" />
                <div class="tw-chips" role="group" aria-label="Only sets with">
                  <span class="tw-chips-label">Has</span>
                  <button v-for="p in setPieces" :key="p" type="button" class="tw-chip" :class="{ on: setNeeds.has(p) }"
                    :aria-pressed="setNeeds.has(p)" @click="toggleNeed(p)">{{ PIECE_LABELS[p] }}</button>
                  <button v-if="anyCards" type="button" class="tw-chip" :class="{ on: needCards }"
                    :aria-pressed="needCards" @click="needCards = !needCards">Title cards</button>
                </div>
              </div>
            </div>

            <div class="tw-sets-scroll">
              <p v-if="!mediuxEnabled" class="tw-note">MediUX is off. Switch it on in Settings → Sources.</p>
              <p v-else-if="setsLoading" class="tw-note">Loading sets…</p>
              <p v-else-if="setsError" class="tw-note tw-warn">{{ setsError }}</p>
              <p v-else-if="setsUnavailable && !sets.length" class="tw-note tw-warn">
                MediUX didn't answer just now, so its sets can't be shown.
                <button type="button" class="tw-link" @click="loadSets(true)">Try again</button>
              </p>
              <p v-else-if="!sets.length" class="tw-note">MediUX has no sets for this {{ isTv ? 'show' : 'movie' }}.</p>
              <p v-else-if="!shownSets.length" class="tw-note">No set matches. <button type="button" class="tw-link" @click="setQuery = ''; setNeeds = new Set(); needCards = false">Clear filters</button></p>
              <p v-if="setsStale && sets.length && !setsLoading" class="tw-note tw-warn">
                MediUX didn't answer just now: these are the sets from the last time it did.
                <button type="button" class="tw-link" @click="loadSets(true)">Try again</button>
              </p>
              <div v-if="sets.length && shownSets.length && !setsLoading && !setsError && mediuxEnabled" class="tw-sets">
                <button v-for="s in shownSets" :key="s.set_id" type="button" class="tw-set"
                  :class="{ 'tw-set-chosen': chosenSet === s.set_id }" :aria-pressed="chosenSet === s.set_id" @click="pickSet(s.set_id)">
                  <div class="tw-set-cover">
                    <img v-if="setCover(s)" :src="setCover(s)" alt="" loading="lazy" referrerpolicy="no-referrer" />
                    <span v-if="followedSetIds.has(s.set_id)" class="tw-badge tw-badge-follow">Following</span>
                    <span v-else-if="rankOf(s) >= 0" class="tw-badge">Preferred #{{ rankOf(s) + 1 }}</span>
                    <div class="tw-set-extras">
                    <img v-for="p in (['backdrop', 'logo'] as FollowPiece[]).filter(x => s.pieces[x]?.thumb && setCover(s) !== s.pieces[x]?.thumb)" :key="p"
                      :src="s.pieces[p]?.thumb" :alt="PIECE_LABELS[p]" :title="PIECE_LABELS[p]" :class="'tw-extra-' + p" loading="lazy" referrerpolicy="no-referrer" />
                  </div>
                  </div>
                  <div class="tw-set-meta">
                    <strong>{{ s.creator || 'Unknown creator' }}</strong>
                    <span class="tw-set-title">{{ s.title || 'Set ' + s.set_id }}</span>
                    <span v-if="setBoxset.get(s.set_id)" class="tw-set-box" :title="`Part of ${setBoxset.get(s.set_id)?.title || 'a boxset'}`">In {{ setBoxset.get(s.set_id)?.title || 'a boxset' }}</span>
                    <span class="tw-set-has">{{ shownPieces.filter(x => s.pieces[x]).map(x => PIECE_LABELS[x]).join(' · ') }}<template v-if="isTv && s.seasons"> · {{ s.seasons }} season{{ s.seasons === 1 ? '' : 's' }}</template><template v-if="isTv && titleCardCount(s)"> · {{ titleCardCount(s) }} title card{{ titleCardCount(s) === 1 ? '' : 's' }}</template></span>
                  </div>
                </button>
              </div>
            </div>

            <div v-if="sets.length" ref="importBar" class="tw-import-bar" :class="{ 'tw-import-idle': !chosen }">
              <div class="tw-import-text">
                <strong v-if="chosen">{{ chosen.creator || 'Unknown creator' }} · {{ chosen.title || 'Set ' + chosen.set_id }}</strong>
                <span>{{ importHint }}</span>
                <span v-if="chosenBoxset" class="tw-box-note">
                  Part of {{ chosenBoxset.title || 'a boxset' }}. This imports it for {{ movie.title }} only;
                  <button type="button" class="tw-link" @click="openBoxset(chosenBoxset.id)">open the boxset</button> to apply it to every title.
                </span>
                <span v-if="message" :class="{ 'tw-warn': messageIsError }" role="status">{{ message }}</span>
              </div>
              <div class="tw-import-buttons">
                <label v-if="setHasCards" class="tw-ov-check" :title="`Also import the title cards ticked under Title cards (${cardsRef?.tickedCount ?? 0})`">
                  <input v-model="withCards" type="checkbox" :disabled="busy" />
                  Title cards
                </label>
                <select v-if="setHasCards && withCards && (cardOverlayChoices.length || cardOverlay)" v-model="cardOverlay" class="tw-card-ov"
                  :disabled="busy" aria-label="Overlays on the MediUX title cards"
                  title="Draw a title card design's overlays on the MediUX title cards. Overlay check keeps them up to date.">
                  <option value="">Card overlays: none</option>
                  <option v-if="cardOverlay && !cardOverlayChoices.some(p => p.id === cardOverlay)" :value="cardOverlay">Card overlays from {{ cardOverlay }}</option>
                  <option v-for="p in cardOverlayChoices" :key="p.id" :value="p.id">Card overlays from {{ p.name }}</option>
                </select>
                <template v-if="posterTicked && !isCollection">
                  <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" :disabled="busy" />
                  <button type="button" class="tw-btn" :class="{ 'tw-primary': withOverlays }" :title="overlayNote"
                    :disabled="busy || !canImport || !chosenOverlay" @click="doImport(true)">Import with overlays</button>
                  <button type="button" class="tw-btn" :class="{ 'tw-primary': !withOverlays }" title="Send the poster as the creator made it"
                    :disabled="busy || !canImport" @click="doImport(false)">Import, no overlays</button>
                </template>
                <button v-else type="button" class="tw-btn tw-primary" :disabled="busy || !canImport" @click="doImport(false)">
                  {{ busy ? 'Working…' : 'Import + follow' }}
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>

      <div v-if="isTv && title?.tmdb_id" v-show="tab === 'cards' || tab === 'mediux'">
        <TitleCards ref="cardsRef" :title="title" :show-title="movie.title || 'this show'"
          :sets="sets" :chosen="chosen" :previewing="previewing" :card-overlay="cardOverlayArg" @pick="pickSet" @now="view = 'now'" />
      </div>
    </div>
  </Teleport>

  <!-- The poster designer, in the page's place, the same as for a show. -->
  <Teleport :to="host">
    <div v-if="editing === 'poster'" class="tw-editor-layer">
      <EditorPane :movie="editorMovie" @close="closeEditor" />
    </div>
  </Teleport>
  <Teleport to="body">
    <!-- Each stays open after a send, so its message (or what failed) can be read. -->
    <LogoEditorModal v-if="editing === 'logo'" :item="artItem" @close="closeEditor" />
    <BackdropEditorModal v-if="editing === 'backdrop'" :item="artItem" @close="closeEditor" />
    <SquareArtModal v-if="editing === 'square_art'" :item="squareItem" @close="closeEditor" />
    <ThumbArtModal v-if="editing === 'thumb'" :item="thumbItem" @close="closeEditor" />
  </Teleport>
</template>

<style>
/* The title page stands in for the list, which stays mounted behind it. */
.main-pane.title-page-open > :not(.tp, .tw-editor-layer) { display: none !important; }
</style>

<style scoped>
.tw-card-ov {
  height: 36px; padding: 0 28px 0 10px; border-radius: 8px; max-width: 240px;
  border: 1px solid var(--border); background-color: transparent; color: var(--text-primary); font-size: var(--fs-small);
}
.tw-card-ov:disabled { opacity: 0.5; }
.tw-ov-check { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fs-small); color: var(--text-primary); cursor: pointer; }
.tw-ov-check.dim { opacity: 0.5; cursor: default; }
/* Title page: header, tabs, one panel. Theme tokens only. */
.tp { display: flex; flex-direction: column; gap: var(--space-3); min-width: 0; color: var(--text-primary); }
.tp-back { display: inline-flex; align-items: center; gap: var(--space-1); align-self: flex-start; font-size: var(--fs-small); color: var(--accent); text-decoration: none; }
.tp-tabs { display: flex; gap: var(--space-1); overflow-x: auto; border-bottom: 1px solid var(--border); margin-bottom: var(--space-2); }
.tp-tabs button { flex: none; min-height: 40px; padding: 0 var(--space-3); border: 0; border-bottom: 2px solid transparent; background: none; color: var(--text-secondary); font: inherit; font-size: var(--fs-body); cursor: pointer; white-space: nowrap; }
.tp-tabs button:hover { color: var(--text-primary); }
.tp-tabs button.on { color: var(--text-primary); border-bottom-color: var(--accent); font-weight: 600; }
.tp-tabs button:focus-visible { outline-offset: -2px; }
.tp-follow { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2) var(--space-3); }
.tp-art { display: flex; flex-direction: column; gap: var(--space-4); }
.tp-art .tp-follow { justify-content: flex-start; }
.tp-art-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); gap: var(--space-4); }
.tp-art-square_art { grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr)); }
.tp-art-grid figure { margin: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.tp-art-grid .tw-thumb { aspect-ratio: 16 / 9; }
.tp-art-square_art .tw-thumb { aspect-ratio: 1; }
.tp-art-grid img { width: 100%; height: 100%; object-fit: contain; }
.tp-art-logo img { padding: var(--space-4); }
.tp-art-grid figcaption { font-size: var(--fs-small); color: var(--text-secondary); }

.tw-body {
  display: grid; grid-template-columns: minmax(300px, 420px) minmax(0, 1fr); gap: var(--space-5); align-items: start;
}

/* Left pane */
.tw-current {
  min-width: 0;
  display: flex; flex-direction: column; gap: 10px;
}
.tw-section-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.tw-h { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); display: flex; align-items: baseline; gap: 8px; }
.tw-h-gap { margin-top: 14px; }
.tw-count { font-size: var(--fs-meta); font-weight: 400; color: var(--text-secondary); }
.tw-sub { margin-top: -4px; }
.tw-msg { padding: 8px 10px; border-radius: 8px; background: color-mix(in srgb, var(--text-primary) 5%, transparent); }

/* Pieces at their real shapes: poster (2:3) beside backdrop (16:9) and logo;
   square art (1:1) and thumb art (16:9) below. */
.tw-pieces {
  display: grid; gap: 14px 12px; margin-top: 4px;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  grid-template-areas:
    "poster poster backdrop backdrop backdrop backdrop"
    "poster poster logo logo logo logo"
    "square square thumb thumb thumb thumb";
}
.tw-pieces.tw-no-square {
  grid-template-areas:
    "poster poster backdrop backdrop backdrop backdrop"
    "poster poster logo logo logo logo"
    "thumb thumb thumb thumb . .";
}
.tw-piece { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.tw-piece-poster { grid-area: poster; }
.tw-piece-backdrop { grid-area: backdrop; }
.tw-piece-logo { grid-area: logo; }
.tw-piece-square_art { grid-area: square; }
.tw-piece-thumb { grid-area: thumb; }
.tw-piece-poster .tw-thumb { aspect-ratio: 2 / 3; }
.tw-piece-backdrop .tw-thumb, .tw-piece-thumb .tw-thumb { aspect-ratio: 16 / 9; }
.tw-piece-logo .tw-thumb { flex: 1; min-height: 64px; }
.tw-piece-square_art .tw-thumb { aspect-ratio: 1; }
.tw-piece-poster .tw-thumb img, .tw-piece-backdrop .tw-thumb img,
.tw-piece-thumb .tw-thumb img, .tw-piece-square_art .tw-thumb img { width: 100%; height: 100%; object-fit: cover; }
.tw-piece-logo .tw-thumb img { padding: 10px; }

.tw-piece-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0 8px; min-height: 22px; min-width: 0; }
.tw-piece-pick { flex: none; display: flex; align-items: center; gap: 7px; cursor: pointer; min-width: 0; }
.tw-piece-pick input { accent-color: var(--accent); margin: 0; width: auto; }
.tw-piece-name { font-size: var(--fs-small); font-weight: 500; color: var(--text-primary); }
.tw-off .tw-piece-name { color: var(--text-secondary); }
.tw-off .tw-piece-pick { cursor: default; }

.tw-thumb {
  position: relative; width: 100%; padding: 0; overflow: hidden;
  display: flex; align-items: center; justify-content: center;
  background: var(--surface-strong); border: 1px solid var(--border); border-radius: 8px;
  color: inherit; font: inherit;
}
:root[data-theme='light'] .tw-thumb { background: #f1f4f9; }
.tw-off .tw-thumb { opacity: 0.55; }
.tw-off-reason { padding: 8px; text-align: center; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.35; }
.tw-off-reason-over { position: absolute; inset: auto 0 0 0; background: rgba(0, 0, 0, 0.65); color: #fff; }
.tw-thumb img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
.tw-thumb-btn { cursor: pointer; transition: border-color 0.15s ease; }
.tw-thumb-btn:hover, .tw-thumb-btn:focus-visible { border-color: var(--accent); }
.tw-ticked .tw-thumb { border-color: color-mix(in srgb, var(--accent) 45%, var(--border)); }
.tw-edit-chip {
  position: absolute; right: 6px; bottom: 6px;
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 8px; border-radius: 6px;
  font-size: var(--fs-meta); font-weight: 500;
  background: rgba(10, 12, 18, 0.78); color: #f2f4f8;
  border: 1px solid rgba(255, 255, 255, 0.14);
  transition: background-color 0.15s ease, color 0.15s ease;
}
.tw-edit-chip svg { width: 12px; height: 12px; }
.tw-thumb-btn:hover .tw-edit-chip, .tw-thumb-btn:focus-visible .tw-edit-chip {
  background: var(--accent); color: var(--accent-contrast); border-color: var(--accent);
}
.tw-seg { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.tw-seg button {
  height: 30px; padding: 0 12px; border: 0; background: transparent; color: var(--text-secondary);
  font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.tw-seg button + button { border-left: 1px solid var(--border); }
.tw-seg button.on { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--text-primary); font-weight: 600; }
.tw-pv-import { border-color: var(--accent) !important; box-shadow: 0 0 0 1px var(--accent); }
.tw-pv-unticked > img, .tw-pv-none > img, .tw-pv-wait > img { opacity: 0.4; }
.tw-pv-tag-wait { color: var(--accent); }
.tw-wait-cards { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.tw-pv-tag-import { color: var(--accent); }
.tw-pv-tag-unticked, .tw-pv-tag-none { color: var(--text-tertiary, var(--text-secondary)); }
.tw-pv-now {
  position: absolute; right: 6px; bottom: 6px; width: 34%; max-width: 110px;
  display: flex; align-items: center; justify-content: center; aspect-ratio: inherit;
  border-radius: 5px; overflow: hidden; background: rgba(10, 12, 18, 0.85);
  border: 1px solid rgba(255, 255, 255, 0.25); color: #c9cfda; font-size: var(--fs-caption);
}
.tw-piece-poster .tw-pv-now { aspect-ratio: 2 / 3; }
.tw-piece-backdrop .tw-pv-now, .tw-piece-thumb .tw-pv-now { aspect-ratio: 16 / 9; }
.tw-piece-square_art .tw-pv-now { aspect-ratio: 1; }
.tw-piece-logo .tw-pv-now { height: 60%; }
.tw-pv-now em.tw-pv-none-now { position: static; background: none; color: #c9cfda; }
.tw-pv-now img { width: 100%; height: 100%; object-fit: cover; }
.tw-piece-logo .tw-pv-now img { object-fit: contain; padding: 4px; }
.tw-pv-now em {
  position: absolute; left: 0; right: 0; bottom: 0; padding: 1px 0; text-align: center; font-style: normal;
  font-size: var(--fs-caption); background: rgba(10, 12, 18, 0.75); color: #f2f4f8;
}
.tw-empty { font-size: var(--fs-meta); color: var(--text-tertiary, var(--text-secondary)); }

.tw-tag { font-size: var(--fs-meta); color: var(--text-secondary); text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.tw-tag-following { color: var(--accent); }
.tw-tag-gone { color: var(--warning); }
.tw-tag-off { color: var(--text-tertiary, var(--text-secondary)); }

/* Right pane */
.tw-mediux { min-width: 0; display: flex; flex-direction: column; }
.tw-mediux-head { padding: 0 0 12px; display: flex; flex-direction: column; gap: 10px; border-bottom: 1px solid var(--border); }
.tw-filters { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.tw-search {
  height: 32px; width: 220px; max-width: 100%; padding: 0 10px; border-radius: 8px;
  border: 1px solid var(--border); background: transparent; color: var(--text-primary); font-size: var(--fs-small);
}
.tw-search:focus { outline: none; border-color: var(--accent); }
.tw-chips { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.tw-chips-label { font-size: var(--fs-meta); color: var(--text-secondary); margin-right: 2px; }
.tw-chip {
  height: 28px; padding: 0 10px; border-radius: 999px; font-size: var(--fs-meta);
  border: 1px solid var(--border); background: transparent; color: var(--text-secondary); cursor: pointer;
}
.tw-chip:hover { color: var(--text-primary); }
.tw-chip.on { border-color: var(--accent); color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }

.tw-sets-scroll { padding: 16px 0 20px; }
.tw-sets { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 16px 14px; }
.tw-set {
  display: flex; flex-direction: column; gap: 6px; padding: 6px; text-align: left; min-width: 0;
  border-radius: 10px; border: 1px solid transparent;
  background: transparent; color: var(--text-primary); cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.tw-set:hover { background: color-mix(in srgb, var(--text-primary) 5%, transparent); }
.tw-set-chosen, .tw-set-chosen:hover { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 9%, transparent); }
.tw-set-cover {
  position: relative; aspect-ratio: 2 / 3; border-radius: 6px; overflow: hidden;
  background: var(--surface-strong); border: 1px solid var(--border);
}
.tw-set-cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.tw-badge {
  position: absolute; left: 6px; top: 6px; padding: 2px 7px; border-radius: 6px;
  font-size: var(--fs-caption); font-weight: 600;
  background: rgba(10, 12, 18, 0.8); color: #f2f4f8;
}
.tw-badge-follow { background: var(--accent); color: var(--accent-contrast); }
/* The set's backdrop and logo, inset in the cover's corner so every card is the same height. */
.tw-set-extras { position: absolute; right: 6px; bottom: 6px; display: flex; flex-direction: column; gap: 4px; width: 40%; }
.tw-set-extras:empty { display: none; }
.tw-set-extras img {
  width: 100%; aspect-ratio: 16 / 9; border-radius: 4px; object-fit: cover;
  background: rgba(10, 12, 18, 0.85); border: 1px solid rgba(255, 255, 255, 0.35);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
}
.tw-set-extras .tw-extra-logo { object-fit: contain; padding: 4px; aspect-ratio: 3 / 1; }
.tw-set-meta { display: flex; flex-direction: column; gap: 1px; min-width: 0; font-size: var(--fs-meta); }
.tw-set-meta strong { font-size: var(--fs-small); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tw-set-title { color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tw-set-has { font-size: var(--fs-caption); color: var(--text-secondary); }
.tw-set-box { font-size: var(--fs-caption); color: var(--accent); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tw-box-note { font-size: var(--fs-meta); }
.tw-sub2 { font-size: var(--fs-meta); }
.tw-ext { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
.tw-coll { display: flex; flex-direction: column; gap: 8px; }
.tw-boxsets { list-style: none; margin: 0; padding: 0; }
.tw-boxsets li { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-top: 1px solid var(--border); }
.tw-boxsets li:last-child { border-bottom: 1px solid var(--border); }
.tw-boxset-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.tw-boxset-title { font-size: var(--fs-small); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tw-boxset-by { font-size: var(--fs-meta); color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.tw-import-bar {
  position: sticky; bottom: 0; z-index: 5;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px;
  padding: 12px 16px; border: 1px solid var(--border); border-radius: var(--radius-lg);
  background: var(--surface-strong);
}
.tw-import-text { flex: 1 1 240px; display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.tw-import-text strong { color: var(--text-primary); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* The activity pill sits bottom right; useBottomBar moves it above this bar. */
.tw-import-buttons { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.tw-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 36px; padding: 0 14px; border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent);
  background: transparent; color: var(--text-primary);
  font-size: var(--fs-small); font-weight: 500; cursor: pointer; white-space: nowrap;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.tw-btn-sm { min-height: 30px; padding: 0 10px; font-size: var(--fs-meta); }
.tw-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--text-primary) 7%, transparent);
  border-color: color-mix(in srgb, var(--text-primary) 30%, transparent);
}
.tw-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.tw-primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.tw-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 88%, white); border-color: var(--accent); }
.tw-back svg { width: 14px; height: 14px; }

.tw-link { background: none; border: 0; padding: 0; color: var(--accent); font: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.tw-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.5; max-width: 75ch; }
.tw-warn { color: var(--danger); }

.tw-pv-seasons { display: grid; grid-template-columns: repeat(auto-fill, minmax(84px, 1fr)); gap: 10px; }
.tw-pv-season { margin: 0; }
.tw-pv-season img { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 6px; border: 1px solid var(--accent); display: block; }
.tw-pv-season figcaption { font-size: var(--fs-small); color: var(--text-secondary); margin-top: 4px; text-align: center; }
.tw-pv-season-off img { opacity: 0.4; border-color: var(--border); }
.tw-seasons { list-style: none; margin: 0; padding: 0; }
.tw-season { display: flex; align-items: center; gap: 12px; padding: 7px 0; border-top: 1px solid var(--border); }
.tw-season:last-child { border-bottom: 1px solid var(--border); }
.tw-season-name { min-width: 90px; font-size: var(--fs-small); color: var(--text-primary); }
.tw-season .tw-btn { margin-left: auto; }
.tw-refollow { align-self: flex-start; font-size: var(--fs-meta); }
.tw-refollow:disabled { opacity: 0.5; cursor: default; }

.tp { position: relative; }
.tp-steps { position: absolute; top: 0; right: 0; display: flex; gap: var(--space-1); }
.tw-editor-layer { min-width: 0; }

/* Narrow: one column. */
@media (max-width: 1100px) {
  .tw-body { grid-template-columns: minmax(0, 1fr); }
  .tw-pieces { max-width: 520px; }
}
@media (max-width: 640px) {
  .tw-sets { grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 12px 8px; }
  .tw-import-buttons { width: 100%; flex-direction: column; align-items: stretch; gap: 6px; }
  .tw-import-buttons .tw-btn, .tw-import-buttons .ops-select, .tw-card-ov { width: 100%; max-width: none; min-height: 40px; }
  .tw-import-buttons :deep(.ops-select) { max-width: none; height: 40px; }
  .tw-import-bar { padding: 10px; gap: 8px; max-height: 55vh; overflow-y: auto; }
  .tw-import-idle { position: static; }
  .tp-tabs button, .tw-btn { min-height: 44px; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .tw-pv-tag-import { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tw-pv-now { color: var(--text-primary); }
:root[data-theme='light'] .tw-pv-now em.tw-pv-none-now { color: var(--text-primary); }
:root[data-theme='light'] .tw-tag-following { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tw-set-box { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tw-ext { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tw-link { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
