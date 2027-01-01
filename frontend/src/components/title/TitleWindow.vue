<script setup lang="ts">
import { titleYear } from '@/utils/titleYear'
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
import TitleArt from './TitleArt.vue'
import type { SeasonCards } from './TitleSeasons.vue'
import TitleCards from './TitleCards.vue'
import TitleFollows, { type FollowLine } from './TitleFollows.vue'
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

// v2.3.0-beta.12: the first library scan reads ids title by title. A title
// opened before its turn gets them from its server now, so its page fills in.
const foundIds = ref<{ key: string; tmdb_id: number | null; tvdb_id: number | null } | null>(null)
const findingIds = ref(false)
const item = computed(() => {
  const m = props.movie
  const f = foundIds.value
  return f && f.key === String(m.key) && !m.tmdb_id && !(m as any).tvdb_id ? { ...m, tmdb_id: f.tmdb_id, tvdb_id: f.tvdb_id } : m
})
async function findIds() {
  const m = props.movie
  if (m.tmdb_id || (m as any).tvdb_id || m.mediaType === 'collection' || (m as any).apiMode) return
  findingIds.value = true
  try {
    const res = await fetch(`${apiBase}/api/title-ids?rating_key=${encodeURIComponent(String(m.key))}&is_tv=${isTv.value}`)
    const d = res.ok ? await res.json() : null
    if (d && (d.tmdb_id || d.tvdb_id) && String(props.movie.key) === String(m.key)) foundIds.value = { key: String(m.key), ...d }
  } catch { /* the note under the title says what's missing */ }
  finally { findingIds.value = false }
}

const title = computed<FollowTitle | null>(() => {
  const m = item.value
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

// The list's own picture stands in until the server's is checked.
const shownPoster = computed(() => ('poster' in images.value ? images.value.poster : props.movie.poster) || null)

function onImageError(piece: FollowPiece) {
  images.value = { ...images.value, [piece]: null }
}

// Not an error: said in the plain style of the other lines.
const infoNote = ref('')
async function loadInfo() {
  infoError.value = ''
  infoNote.value = ''
  if (!title.value) {
    infoNote.value = useActivity().jobs.value.some(j => j.id === 'library-scan' && j.state === 'running')
      ? 'Your library is still being read. This page fills in when it gets to this title.'
      : "Your server hasn't matched this title to TMDb, so it has no poster plan and no MediUX sets. You can still make a poster in the designer."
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

const version = ref(0)
async function reload() {
  await loadInfo()
  await loadImages()
  await loadFacts()
  version.value++
}

// "Refresh": every picture, season and file detail read from the title's
// servers again. Nothing is sent.
const refreshing = ref(false)
async function refreshTitle() {
  if (refreshing.value) return
  refreshing.value = true
  const key = props.movie.key
  try {
    const res = await fetch(`${apiBase}/api/title-refresh`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ copies: allCopies.value, is_tv: isTv.value }),
    })
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText)
    const got = (await res.json()).copies as { ok: boolean; label: string }[]
    if (props.movie.key !== key) return
    changedSomething.value = true
    await reload()
    await posterPlan.reload()
    const off = [...new Set(got.filter(c => !c.ok).map(c => c.label))]
    const read = [...new Set(got.filter(c => c.ok).map(c => c.label))]
    say(read.length ? `Read again from ${read.join(' and ')}.${off.length ? ` ${off.join(' and ')} didn't answer.` : ''}` : `${off.join(' and ')} didn't answer. Nothing changed.`, !read.length)
  } catch (e) {
    if (props.movie.key === key) say(`Couldn't refresh: ${(e as Error).message}`, true)
  } finally {
    refreshing.value = false
  }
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
const sortedSets = computed(() => {
  const list = sets.value
  const key = (s: MediuxSetSummary) => followedSetIds.value.has(s.set_id) ? 0 : rankOf(s) >= 0 ? 1 : 2
  return list.map((s, i) => ({ s, i })).sort((a, b) =>
    key(a.s) - key(b.s) || (key(a.s) === 1 ? rankOf(a.s) - rankOf(b.s) : 0) || a.i - b.i).map(x => x.s)
})
const shownSets = computed(() => {
  const q = setQuery.value.trim().toLowerCase()
  return sortedSets.value.filter(s =>
    (!q || (s.creator || '').toLowerCase().includes(q) || (s.title || '').toLowerCase().includes(q)) &&
    [...setNeeds.value].every(p => s.pieces[p]) && (!needCards.value || titleCardCount(s) > 0))
})
function setBadge(s: MediuxSetSummary): string {
  if (followedSetIds.value.has(s.set_id) || (cardsRef.value?.followSets || []).includes(s.set_id)) return 'Following'
  return rankOf(s) >= 0 ? `Preferred #${rankOf(s) + 1}` : ''
}
function setCover(s: MediuxSetSummary): string | undefined {
  return s.pieces.poster?.thumb || s.pieces.backdrop?.thumb || s.pieces.square_art?.thumb || s.pieces.thumb?.thumb ||
    s.title_card_cover || undefined
}
function setHas(s: MediuxSetSummary): string {
  const cards = titleCardCount(s)
  return [...shownPieces.value.filter(x => s.pieces[x]).map(x => PIECE_LABELS[x]),
    ...(isTv.value && s.seasons ? [`${s.seasons} season${s.seasons === 1 ? '' : 's'}`] : []),
    ...(isTv.value && cards ? [`${cards} title card${cards === 1 ? '' : 's'}`] : [])].join(' · ')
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
  if (chosenSet.value === id && view.value === 'preview') { chosenSet.value = null; view.value = 'now'; return }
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
  return !!chosen.value && missing(p) ? waitTicked.value.has(p) : ticked.value.has(p)
}
function onCheck(p: FollowPiece) {
  if (chosen.value && missing(p)) toggleWait(p)
  else toggle(p)
}
type PreviewState = 'import' | 'unticked' | 'wait' | 'none' | 'off'
function previewState(p: FollowPiece): PreviewState {
  if (!canTake(p)) return 'off'
  if (missing(p)) return waitTicked.value.has(p) ? 'wait' : 'none'
  return ticked.value.has(p) ? 'import' : 'unticked'
}
const PREVIEW_TAG: Record<PreviewState, string> = {
  import: 'Will be imported', unticked: 'Stays as it is', wait: 'Imported once added', none: 'Not in this set, yours stays', off: '',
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
  followSets: string[]; followCounts: Record<string, number>; cardOverlayDefault: string | null; cardOverlayPresets: { id: string; name: string }[]; loaded: boolean; loadError: string; overview: SeasonCards[] } | null>(null)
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
// TV: season posters come with the poster, so they import when it does.
const seasonsImport = computed(() => previewState('poster') === 'import')
// Ticked pieces the chosen set has and some server can take.
const importPieces = computed<FollowPiece[]>(() => {
  const s = chosen.value
  if (!s) return []
  return PIECES.filter(p => ticked.value.has(p) && s.pieces[p] && canTake(p))
})

// The button says what is imported; the line beside it says what happens later.
const importLabel = computed(() => {
  if (busy.value) return 'Working…'
  const n = importPieces.value.length
  const c = cardsToSend.value
  const parts = [...(n ? [`${n} piece${n === 1 ? '' : 's'}`] : []), ...(c ? [`${c} title card${c === 1 ? '' : 's'}`] : [])]
  return parts.length ? `Import ${parts.join(' and ')}` : waitList.value.length ? 'Import when added' : 'Import'
})
const importHint = computed(() => {
  if (!canImport.value) return 'Tick what to take from this set.'
  const who = chosen.value?.creator || 'the creator'
  const waits = waitList.value.map(p => p === 'title_card' ? 'title cards' : PIECE_LABELS[p].toLowerCase())
  return `Changes ${who} makes later are sent too.${waits.length ? ` Sent once ${who} adds them: ${waits.join(', ')}.` : ''}`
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

async function doImport() {
  const useOverlays = withOverlays.value && !!chosenOverlay.value
  if (!title.value || !chosen.value || !canImport.value || busy.value) return
  // Anything sent now is confirmed first; waiting for a piece sends nothing yet.
  const sending = [...importPieces.value.map(p => PIECE_LABELS[p].toLowerCase()),
    ...(cardsToSend.value ? [`${cardsToSend.value} title card${cardsToSend.value === 1 ? '' : 's'}`] : [])]
  if (sending.length) {
    const key = props.movie.key
    const set = chosen.value.set_id
    const ov = !importPieces.value.includes('poster') || isCollection.value ? ''
      : useOverlays && chosenOverlay.value ? ` The poster gets overlays from ${chosenOverlay.value.preset_name}.` : ' The poster goes without overlays.'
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
      const r = await importAndFollow(title.value, chosen.value.set_id, pieces, useOverlays,
        useOverlays ? chosenOverlay.value : null, waitList.value.length > 0)
      text = importSummary(r)
      isError = r.status === 'error'
      if (r.sent.length) {
        changedSomething.value = true
        await reload()
        await posterPlan.reload()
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

// Stops one piece from the import tab; a show's poster takes its season posters along.
async function stopRow(p: FollowPiece) {
  if (!title.value || busy.value) return
  busy.value = true
  say('')
  try {
    await stopFollowing(title.value, p, null)
    say(`Stopped following: ${PIECE_LABELS[p].toLowerCase()}. It stays on your server.`)
    await loadInfo()
    await posterPlan.reload()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  } finally {
    busy.value = false
  }
}
const rowFollows = (p: FollowPiece) => rowFor(p)?.status === 'following' || !!waitingFor(p) || (p === 'poster' && seasonsFollowing.value.length > 0)

// --- Editors -------------------------------------------------------------

const editorMovie = computed<MovieInput>(() => ({ ...item.value, mediaType: 'movie' }))
const otherServers = computed(() =>
  copies.value.filter(c => !(c.server_id === ownServer.value && c.rating_key === props.movie.key))
    .map(c => ({ server_id: c.server_id, rating_key: c.rating_key })))
const artItem = computed(() => ({
  key: props.movie.key,
  title: props.movie.title,
  year: props.movie.year,
  tmdb_id: item.value.tmdb_id ? Number(item.value.tmdb_id) : null,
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
    tmdb_id: item.value.tmdb_id ? Number(item.value.tmdb_id) : null,
    mediaType: (isTv.value ? 'tv-show' : 'movie') as 'tv-show' | 'movie',
    library_id: c ? c.library_id : (props.movie.library_id ?? null),
    server_id: c ? c.server_id : ownServer.value,
  }
})
const thumbItem = computed(() => ({
  key: props.movie.key,
  title: props.movie.title,
  year: props.movie.year,
  tmdb_id: item.value.tmdb_id ? Number(item.value.tmdb_id) : null,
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
const posterPlan = usePosterPlan(() => item.value, {
  servers: () => serverNames.value,
  say: (text, isError) => say(text, isError),
  changed: () => { changedSomething.value = true; void loadFacts(); void loadInfo(); void loadImages() },
  facts: async () => { await loadFacts(); return facts.value },
  serverName: id => mediaServerLabel(id, settings.mediaServers.value),
})

const allCopies = computed(() => copies.value.length
  ? copies.value.map(c => ({ server_id: c.server_id, rating_key: c.rating_key }))
  : [{ server_id: ownServer.value, rating_key: props.movie.key },
      ...(props.movie.other_servers || []).map(o => ({ server_id: o.server_id, rating_key: o.rating_key }))])
const facts = ref<CopyFacts[]>([])
const factsKnown = ref(false)   // false until the first answer: nothing is "not there" before it
async function loadFacts() {
  const key = props.movie.key
  try {
    const out = await getTitleFacts(allCopies.value)
    if (props.movie.key === key) facts.value = out
  } catch { facts.value = [] }
  if (props.movie.key === key) factsKnown.value = true
}

// "Check overlays": a check-only Overlay check of this title's posters.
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

// ── Following, at a glance ───────────────────────────────────────────────
const tally = (names: (string | undefined)[], total: number) => {
  const by = new Map<string, number>()
  for (const n of names) by.set(n || 'a creator', (by.get(n || 'a creator') || 0) + 1)
  return [...by].sort((a, b) => b[1] - a[1]).map(([name, n]) => ({ name, count: `${n} of ${total}` }))
}
const followLines = computed<FollowLine[]>(() => {
  const one = (p: FollowPiece): FollowLine => {
    const row = rowFor(p)
    const w = waitingFor(p)
    const on = row?.status === 'following'
    const tag = tagFor(p)
    return {
      id: p, label: PIECE_LABELS[p], opens: p !== 'poster' && tabs.value.some(t => t.id === p),
      who: on ? [{ name: row!.creator || 'a creator', count: '' }] : [],
      text: on ? '' : w ? tag.text : !row ? 'Not followed' : row.status === 'gone' ? `${row.creator || 'The creator'} removed it` : row.status_reason === 'Stopped by you' ? 'Stopped following' : 'Changed by hand',
      warn: !on && !w && row?.status === 'gone', tip: on ? `Updates when ${row!.creator || 'the creator'} changes it.` : undefined,
      action: on || w ? 'stop' : row?.status === 'dropped' ? 'again' : undefined,
    }
  }
  const out = shownPieces.value.filter(canTake).map(one)
  if (isTv.value) {
    const rows = seasonRows.value
    const seasons = Math.max(rows.length, (cardsRef.value?.overview || []).length)
    const on = rows.filter(r => r.status === 'following')
    out.splice(1, 0, { id: 'seasons', label: 'Season posters', who: tally(on.map(r => r.creator), seasons), text: on.length ? '' : 'Not followed' })
    if (title.value?.tmdb_id) {
      const c = cardsRef.value
      const total = (c?.overview || []).reduce((a, s) => a + s.total, 0)
      const made = (c?.overview || []).reduce((a, s) => a + s.made, 0)
      const who = tally((c?.overview || []).flatMap(s => Object.entries(s.following).flatMap(([n, k]) => Array<string>(k).fill(n))), total)
      out.push({ id: 'cards', label: 'Title cards', opens: true, who,
        text: who.length ? '' : !c?.loaded ? (c?.loadError ? "Couldn't read the episodes" : 'Checking…') : cardsWaiting.value ? `Waiting for ${cardsWaiting.value.creator || 'a creator'}` : made ? `Made in Simposter, ${made} of ${total}` : 'Not followed' })
    }
  }
  return out
})
function followAction(id: string, action: 'stop' | 'again') {
  const p = id as FollowPiece
  if (action === 'stop') void stopPiece(p)
  else if (rowFor(p)) void followAgain(p, rowFor(p)!)
}

// Backdrop, logo, thumb art and square art: what each server copy has cached.
const artPiece = computed<FollowPiece | null>(() =>
  (['backdrop', 'logo', 'thumb', 'square_art'] as Tab[]).includes(tab.value) ? tab.value as FollowPiece : null)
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
      server_id: c.server_id,
      rating_key: c.rating_key,
      server: mediaServerLabel(c.server_id, settings.mediaServers.value),
      id: `${piece}:${c.server_id}:${c.rating_key}:${stamp}`,
      src: `${apiBase}/api/${path}v=${stamp}`,
      note: asBackdrop ? 'Shows the backdrop as thumb art' : '',
    }
  })
})
const squareSendItem = computed(() => ({ ...squareItem.value, is_tv: isTv.value }))
// A send can stop following the piece, so what's shown about it is read again.
async function onArtSent() {
  changedSomething.value = true
  await reload()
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
const host = document.querySelector('#title-host') ? '#title-host' : 'body'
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

// The list's own refresh brought the ids while the page was open.
watch(() => props.movie.tmdb_id || (props.movie as any).tvdb_id, async (now, was) => {
  if (!now || was || foundIds.value?.key === String(props.movie.key)) return
  await reload()
  await loadSets()
  loadCollection()
})
watch(() => props.movie.key, async () => {
  info.value = null
  sets.value = []
  facts.value = []
  factsKnown.value = false
  images.value = {}
  chosenSet.value = null
  view.value = 'now'
  tab.value = 'poster'
  say('')
  if (!title.value) {
    void loadImages()
    await findIds()
  }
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
      <PageHeader :title="titleYear(movie.title, movie.year)" flush>
        <template #subtitle>{{ libraryName }}<template v-if="serverNames"> · on {{ serverNames }}</template></template>
        <!-- All three are about the poster; the other tabs have their own Send. -->
        <template #actions>
          <UiButton :busy="refreshing" title="Read this title's pictures and details from your servers again. Nothing is sent." @click="refreshTitle">Refresh</UiButton>
          <template v-if="tab === 'poster'">
          <UiButton @click="edit('poster')">Open in designer</UiButton>
          <UiButton v-if="canRecheck" :busy="checking" title="Check this title's overlays. Nothing is sent." @click="recheck">Check overlays</UiButton>
          <UiButton v-if="posterPlan.applicable && posterPlan.canApply" variant="primary" :disabled="posterPlan.saving || checking || !!posterPlan.draft" :title="posterPlan.draft ? 'Finish the plan change first' : undefined" @click="previewAndSend">
            {{ canPreviewSend ? 'Preview and send' : 'Send poster now' }}
          </UiButton>
          </template>
        </template>
      </PageHeader>

      <p v-if="infoError" class="tw-note tw-warn">{{ infoError }}</p>
      <p v-else-if="findingIds || infoNote" class="tw-note tw-msg" role="status">{{ findingIds ? 'Looking this title up…' : infoNote }}</p>
      <p v-for="b in info?.boxsets || []" :key="b.id" class="tw-note">
        Part of boxset <button type="button" class="tw-link" @click="openBoxset(b.id)">{{ b.title || `Boxset ${b.id}` }}</button>
      </p>
      <p v-if="mediuxFirstHere" class="tw-note tw-msg" role="status">
        MediUX is sending this {{ isTv ? 'show' : 'movie' }}'s artwork from your creators now. It shows here when it's done.
        Importing a set by hand switches the {{ isTv ? 'show' : 'movie' }} to that set instead.
      </p>
      <p v-if="message" class="tw-note tw-msg" :class="{ 'tw-warn': messageIsError }" role="status">{{ message }}</p>

      <div class="tp-tabs" role="tablist" aria-label="Artwork" @keydown="onTabKey">
        <button v-for="t in tabs" :id="`tp-tab-${t.id}`" :key="t.id" type="button" role="tab" :aria-selected="tab === t.id"
          :tabindex="tab === t.id ? 0 : -1" :class="{ on: tab === t.id }" @click="tab = t.id">{{ t.label }}</button>
      </div>

      <div v-show="tab === 'poster'" role="tabpanel" aria-labelledby="tp-tab-poster">
        <TitlePoster ref="posterTab" :movie="item" :p="posterPlan" :poster="shownPoster" :poster-loading="!('poster' in images)" :facts="facts" :facts-loading="!factsKnown"
          :season-rows="seasonRows" :season-cards="cardsRef?.overview || []" :busy="busy" :version="version" @stop-season="stopSeason" @again-season="followAgain('poster', $event)"
          @edit="edit('poster')" @image-error="onImageError('poster')">
          <TitleFollows v-if="info && followLines.length" :lines="followLines" :busy="busy" :can-import="tabs.some(t => t.id === 'mediux')"
            @open="tab = $event as Tab" @import="tab = 'mediux'" @action="followAction" />
        </TitlePoster>
      </div>

      <div v-if="artPiece" role="tabpanel" :aria-labelledby="`tp-tab-${tab}`" class="tp-art">
        <div class="tp-follow">
          <span v-if="canTake(artPiece) && tagFor(artPiece).kind !== 'own'" class="tw-tag" :class="'tw-tag-' + tagFor(artPiece).kind">{{ tagFor(artPiece).text }}</span>
          <button v-if="rowFor(artPiece)?.status === 'following' || waitingFor(artPiece)" type="button" class="tw-btn" :disabled="busy" @click="stopPiece(artPiece)">Stop following</button>
          <button v-else-if="rowFor(artPiece)?.status === 'dropped'" type="button" class="tw-btn" :disabled="busy"
            @click="followAgain(artPiece, rowFor(artPiece)!)">Follow {{ rowFor(artPiece)?.creator || 'the set' }} again</button>
        </div>
        <p v-if="!canTake(artPiece)" class="tw-note">{{ reasonFor(artPiece) || 'No server with this title takes it.' }}</p>
        <TitleArt v-else :key="`${artPiece}:${movie.key}`" :piece="artPiece as 'backdrop' | 'logo' | 'thumb' | 'square_art'" :label="PIECE_LABELS[artPiece]"
          :copies="artCopies" :item="artPiece === 'square_art' ? squareSendItem : artItem" @sent="onArtSent" @edit="edit(artPiece)" />
      </div>

      <div v-show="tab === 'mediux'" role="tabpanel" aria-labelledby="tp-tab-mediux">
        <p v-if="!title?.tmdb_id" class="tw-note">This title has no TMDb id yet.</p>
        <div v-else class="mx">
          <section class="mx-sets" aria-label="MediUX sets">
            <div class="mx-head">
              <h2 class="mx-step"><span>1</span> Pick a set <small v-if="sets.length">{{ shownSets.length === sets.length ? sets.length : `${shownSets.length} of ${sets.length}` }}</small></h2>
              <div v-if="sets.length" class="tw-filters">
                <input v-model="setQuery" type="search" class="tw-search" placeholder="Creator or set name" aria-label="Filter sets" />
                <div class="tw-chips" role="group" aria-label="Only sets with">
                  <span class="tw-chips-label">Only with</span>
                  <button v-for="p in setPieces" :key="p" type="button" class="tw-chip" :class="{ on: setNeeds.has(p) }"
                    :aria-pressed="setNeeds.has(p)" @click="toggleNeed(p)">{{ PIECE_LABELS[p] }}</button>
                  <button v-if="anyCards" type="button" class="tw-chip" :class="{ on: needCards }"
                    :aria-pressed="needCards" @click="needCards = !needCards">Title cards</button>
                </div>
              </div>
            </div>
              <p v-if="!mediuxEnabled" class="tw-note">MediUX is off. Switch it on in Settings → Artwork sources.</p>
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
                  <span v-if="setBadge(s)" class="tw-badge" :class="{ 'tw-badge-follow': setBadge(s) === 'Following' }">{{ setBadge(s) }}</span>
                  <div class="tw-set-extras">
                    <img v-for="p in (['backdrop', 'logo'] as FollowPiece[]).filter(x => s.pieces[x]?.thumb && setCover(s) !== s.pieces[x]?.thumb)" :key="p"
                      :src="s.pieces[p]?.thumb" :alt="PIECE_LABELS[p]" :title="PIECE_LABELS[p]" :class="'tw-extra-' + p" loading="lazy" referrerpolicy="no-referrer" />
                  </div>
                </div>
                <div class="tw-set-meta">
                  <strong>{{ s.creator || 'Unknown creator' }}</strong>
                  <span v-if="setBoxset.get(s.set_id)" class="tw-set-box" :title="`Part of ${setBoxset.get(s.set_id)?.title || 'a boxset'}`">In {{ setBoxset.get(s.set_id)?.title || 'a boxset' }}</span>
                  <span class="tw-set-has" :title="s.title || ''">{{ setHas(s) }}</span>
                </div>
              </button>
            </div>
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
          </section>

          <section class="mx-take" aria-label="What to take">
            <h2 class="mx-step"><span>2</span> {{ chosen ? `Take from ${chosen.creator || 'this set'}` : 'Choose what to take' }}</h2>
            <p v-if="!chosen" class="tw-note">Pick a set first. This is what your server has now.</p>
            <ul class="mx-rows">
              <li v-for="p in shownPieces" :key="p" class="mx-row" :class="{ off: !canTake(p), on: chosen && canTake(p) && isChecked(p) }">
                <input v-if="chosen" :id="`mx-${p}`" type="checkbox" :checked="canTake(p) && isChecked(p)" :disabled="!canTake(p) || busy" @change="onCheck(p)" />
                <label class="mx-pic" :class="'mx-pic-' + p" :for="chosen ? `mx-${p}` : undefined">
                  <img v-if="chosen ? previewSrc(p) : images[p]" :src="(chosen ? previewSrc(p) : images[p]) as string" alt="" @error="!chosen && onImageError(p)" />
                  <span v-else class="tw-empty">None</span>
                </label>
                <div class="mx-main">
                  <label class="mx-name" :for="chosen ? `mx-${p}` : undefined">{{ PIECE_LABELS[p] }}</label>
                  <span v-if="!canTake(p)" class="mx-state">{{ reasonFor(p) || 'No server with this title takes it.' }}</span>
                  <span v-else-if="chosen" class="mx-state" :class="'mx-' + previewState(p)" :title="PREVIEW_TIP[previewState(p)]">{{ otherCreator(p) && previewState(p) === 'unticked' ? `Stays with ${otherCreator(p)}` : PREVIEW_TAG[previewState(p)] }}{{ p === 'poster' && seasonsImport && chosen.season_posters?.length ? `, with ${chosen.season_posters.length} season poster${chosen.season_posters.length === 1 ? '' : 's'}` : '' }}</span>
                  <span v-if="canTake(p) && (!chosen || rowFollows(p))" class="mx-state" :class="{ 'mx-following': rowFollows(p) }">
                    {{ chosen ? `Now: ${tagFor(p).text}` : tagFor(p).text }}
                    <button v-if="rowFollows(p)" type="button" class="tw-link" :disabled="busy" @click="stopRow(p)">Stop following</button>
                  </span>
                  <button v-if="!chosen && canTake(p) && rowFor(p)?.status === 'dropped'" type="button" class="tw-link tw-refollow" :disabled="busy"
                    :title="`Send ${rowFor(p)?.creator || 'the creator'}'s ${PIECE_LABELS[p].toLowerCase()} again and follow it`"
                    @click="followAgain(p, rowFor(p)!)">Follow {{ rowFor(p)?.creator || 'the set' }} again</button>
                  <label v-if="p === 'poster' && chosen && posterTicked && !isCollection" class="mx-overlay">
                    <span>Overlays on the poster</span>
                    <OverlayPresetSelect v-model="chosenOverlay" v-model:on="withOverlays" :auto-preset="overlayPreset" :disabled="busy" />
                  </label>
                </div>
                <figure v-if="chosen && canTake(p) && (previewState(p) === 'import' || previewState(p) === 'unticked')" class="mx-now">
                  <div class="mx-pic" :class="'mx-pic-' + p"><img v-if="images[p]" :src="images[p] as string" alt="" @error="onImageError(p)" /><span v-else class="tw-empty">None</span></div>
                  <figcaption>Now</figcaption>
                </figure>
              </li>
              <li v-if="chosen?.season_posters?.length && seasonsImport" class="mx-seasons">
                <figure v-for="sp in chosen.season_posters" :key="sp.season">
                  <img :src="sp.thumb" alt="" loading="lazy" referrerpolicy="no-referrer" /><figcaption>{{ seasonLabel(sp.season) }}</figcaption>
                </figure>
              </li>
              <li v-if="setHasCards" class="mx-row" :class="{ on: withCards }">
                <input id="mx-cards" v-model="withCards" type="checkbox" :disabled="busy" />
                <label class="mx-pic mx-pic-thumb" for="mx-cards">
                  <img v-if="chosen?.title_card_cover" :src="chosen.title_card_cover" alt="" referrerpolicy="no-referrer" /><span v-else class="tw-empty">Title card</span>
                </label>
                <div class="mx-main">
                  <label class="mx-name" for="mx-cards">Title cards</label>
                  <span class="mx-state" :class="{ 'mx-import': withCards }">{{ withCards ? `${cardsRef?.tickedCount ?? 0} episode${cardsRef?.tickedCount === 1 ? '' : 's'}` : 'Stay as they are' }}
                    <button v-if="withCards" type="button" class="tw-link" @click="view = 'preview'; tab = 'cards'">Choose episodes</button></span>
                  <label v-if="withCards" class="mx-overlay">
                    <span>Overlays on the title cards</span>
                    <select v-model="cardOverlay" class="tw-card-ov" :disabled="busy || !(cardOverlayChoices.length || cardOverlay)" title="Draw a title card design's overlays on the MediUX title cards">
                      <option value="">None</option>
                      <option v-if="cardOverlay && !cardOverlayChoices.some(p => p.id === cardOverlay)" :value="cardOverlay">{{ cardOverlay }}</option>
                      <option v-for="p in cardOverlayChoices" :key="p.id" :value="p.id">{{ p.name }}</option>
                    </select>
                  </label>
                </div>
              </li>
              <li v-else-if="setLacksCards && mediuxEnabled" class="mx-row">
                <input id="mx-wait" v-model="waitCards" type="checkbox" :disabled="busy" />
                <div class="mx-main">
                  <label class="mx-name" for="mx-wait">Title cards</label>
                  <span class="mx-state">Not in this set. Tick to get them once {{ chosen?.creator || 'the creator' }} adds them.</span>
                </div>
              </li>
              <li v-if="!chosen && cardsWaiting" class="mx-row">
                <div class="mx-main">
                  <span class="mx-name">Title cards</span>
                  <span class="mx-state">Waiting for {{ cardsWaiting.creator || 'the creator' }} to add them. <button type="button" class="tw-link" :disabled="busy" @click="stopWaitingCards">Stop</button></span>
                </div>
              </li>
            </ul>
            <div v-if="chosen" ref="importBar" class="mx-go">
              <p v-if="chosenBoxset" class="tw-note">
                For {{ movie.title }} only. <button type="button" class="tw-link" @click="openBoxset(chosenBoxset.id)">Open {{ chosenBoxset.title || 'the boxset' }}</button> to do every title in it.
              </p>
              <button type="button" class="tw-btn tw-primary mx-go-btn" :disabled="busy || !canImport" @click="doImport()"><span class="mx-num">3</span> {{ importLabel }}</button>
              <p class="tw-note">{{ importHint }}</p>
            </div>
          </section>
        </div>
      </div>

      <div v-if="isTv && title?.tmdb_id" v-show="tab === 'cards'">
        <TitleCards ref="cardsRef" :title="title" :show-title="movie.title || 'this show'"
          :sets="sortedSets" :badge="setBadge" :chosen="chosen" :previewing="previewing" :active="tab === 'cards'"
          :card-overlay="cardOverlayArg" @update:card-overlay="cardOverlay = $event" @pick="pickSet" @now="view = 'now'" />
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
.main-pane.title-page-open > :not(#title-host) { display: none !important; }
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

.tw-section-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.tw-h { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); display: flex; align-items: baseline; gap: 8px; }
.tw-h-gap { margin-top: 14px; }
.tw-count { font-size: var(--fs-meta); font-weight: 400; color: var(--text-secondary); }
.tw-sub { margin-top: -4px; }
.tw-msg { padding: 8px 10px; border-radius: 8px; background: color-mix(in srgb, var(--text-primary) 5%, transparent); }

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
.tw-sets { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 16px 14px; }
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
.tw-refollow { align-self: flex-start; font-size: var(--fs-meta); }
.tw-refollow:disabled { opacity: 0.5; cursor: default; }

.tp { position: relative; }
.tp-steps { position: absolute; top: 0; right: 0; display: flex; gap: var(--space-1); }
.tw-editor-layer { min-width: 0; }

/* MediUX import: sets on the left, what to take and the button on the right. */
.mx { display: grid; grid-template-columns: minmax(0, 1fr) minmax(380px, 34%); gap: var(--space-5); align-items: start; }
.mx-sets { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
.mx-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-3); }
.mx-step { display: flex; align-items: center; gap: var(--space-2); margin: 0; font-size: var(--fs-lead); font-weight: 600; }
.mx-step > span, .mx-num { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: 50%; font-size: var(--fs-small); font-weight: 600; background: color-mix(in srgb, var(--accent) 18%, transparent); color: var(--text-primary); }
.mx-num { width: 20px; height: 20px; background: rgba(0, 0, 0, 0.18); color: inherit; }
.mx-step small { font-size: var(--fs-small); font-weight: 400; color: var(--text-secondary); }
.mx-take { position: sticky; top: var(--space-4); max-height: max(440px, calc(100vh - 270px)); display: flex; flex-direction: column; gap: var(--space-3); min-width: 0; padding: var(--space-4); border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); box-sizing: border-box; }
.mx-rows { list-style: none; margin: 0; padding: 0; min-height: 0; overflow-y: auto; }
.mx-row { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3) 0; border-top: 1px solid var(--border); }
.mx-row > input { flex: none; width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }
.mx-row.off { opacity: 0.6; }
.mx-pic { flex: none; display: flex; align-items: center; justify-content: center; width: 96px; aspect-ratio: 16 / 9; overflow: hidden; border: 1px solid var(--border); border-radius: 6px; background: var(--surface-strong); }
label.mx-pic[for] { cursor: pointer; }
.mx-pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
.mx-pic-poster { width: 64px; margin: 0 16px; aspect-ratio: 2 / 3; }
.mx-pic-square_art { width: 64px; margin: 0 16px; aspect-ratio: 1; }
.mx-pic-logo { background: #1c1f26; }
.mx-pic-logo img { object-fit: contain; padding: 6px; box-sizing: border-box; }
.mx-row.on > .mx-pic { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.mx-row:has(.mx-none, .mx-unticked) > .mx-pic { opacity: 0.45; }
.mx-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.mx-name { font-size: var(--fs-body); font-weight: 600; }
.mx-state { font-size: var(--fs-small); color: var(--text-secondary); }
.mx-import, .mx-following { color: var(--text-primary); }
.mx-overlay { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1) var(--space-2); margin-top: var(--space-2); font-size: var(--fs-small); }
.mx-overlay :is(select, .ops-select) { min-width: 0; max-width: 100%; }
.mx-now { flex: none; margin: 0; text-align: center; }
.mx-now .mx-pic { width: 64px; margin: 0 auto; opacity: 0.75; }
.mx-now .mx-pic-poster, .mx-now .mx-pic-square_art { width: 44px; }
.mx-now figcaption { margin-top: 2px; font-size: var(--fs-caption); color: var(--text-secondary); }
.mx-seasons { display: flex; gap: var(--space-2); overflow-x: auto; padding: 0 0 var(--space-3) 30px; }
.mx-seasons figure { flex: none; width: 48px; margin: 0; text-align: center; }
.mx-seasons img { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; display: block; }
.mx-seasons figcaption { font-size: var(--fs-caption); color: var(--text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mx-go { flex: none; display: flex; flex-direction: column; gap: var(--space-2); padding-top: var(--space-3); border-top: 1px solid var(--border); }
.mx-go-btn { width: 100%; min-height: 42px; font-size: var(--fs-body); }

@media (max-width: 1100px) {
  .mx { grid-template-columns: minmax(0, 1fr); }
  /* Steps in order: the boxsets come after the import. */
  .mx-sets { display: contents; }
  .mx-take { order: 2; position: static; max-height: none; }
  .tw-coll { order: 3; }
  .mx-rows { overflow: visible; }
}
@media (max-width: 640px) {
  .tw-sets { grid-template-columns: none; grid-auto-flow: column; grid-auto-columns: 130px; overflow-x: auto; }
  .mx-take { padding: var(--space-3); }
  .mx-go { position: sticky; bottom: 0; z-index: 5; margin: 0 calc(-1 * var(--space-3)); padding: var(--space-3); background: var(--surface); }
  .mx-overlay { flex-direction: column; align-items: stretch; }
  .mx-pic { width: 80px; }
  .mx-pic-poster, .mx-pic-square_art { width: 56px; margin: 0 12px; }
  .tw-card-ov, .mx-overlay :deep(.ops-select) { width: 100%; max-width: none; height: 44px; }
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
