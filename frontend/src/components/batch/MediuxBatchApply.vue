<script setup lang="ts">
import { extraArtFor, libraryServerIds } from '@/services/thumbTargets'
// Batch Edit's "Import from MediUX" mode: apply MediUX sets to the selected
// titles and follow them (Simposter v2 Phase 5b; own mode since v1.9.20).
// Runs on the server in the background.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { libraryWantsOverlays } from '@/services/posterModes'
import { getApiBase } from '@/services/apiBase'
import { newRequestId } from '@/services/batchEdit'
import { APPLY_LABELS as PIECE_LABELS, getOverlayPreset, getPosterPresets, type ApplyPiece, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'
import OverlayPresetSelect from '@/components/title/OverlayPresetSelect.vue'
import MediuxBatchGuide from './MediuxBatchGuide.vue'
import { defaultChoices, describeChoices, shortChoices, type BatchChoices } from '@/services/batchGuide'
import { loadThumbPresets, type ThumbPresetRef } from '@/services/thumbPresets'
import { useServerKinds } from '@/composables/useServerKinds'

const { hasPlex } = useServerKinds()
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
// Title cards are for shows (v1.9.24).
// v2.2.0-beta.12: and square art and thumb art only when a server of this library takes them.
const art = computed(() => extraArtFor(libraryServerIds(settings.libraryGroups.value, props.serverId, props.libraryId), settings.mediaServers.value))
const PIECES = computed<ApplyPiece[]>(() => PIECES_ALL.filter(p =>
  p === 'title_card' ? props.mediaType === 'tv' : p === 'square_art' ? art.value.squareArt : p === 'thumb' ? art.value.thumbArt : true))
// v1.9.131: the form starts on pj's defaults (services/batchGuide.ts).
const START = defaultChoices(PIECES_ALL.filter(p => p !== 'title_card' || props.mediaType === 'tv'), ranking.value.length > 0)
const pieces = ref<Set<ApplyPiece>>(new Set(START.pieces))
// Where each title's set comes from: your creator order (Settings → Artwork sources),
// one named creator, or the most popular set.
const source = ref<'ranking' | 'creator' | 'popular'>(START.source)
watch(ranking, r => {
  if (!r.length && source.value === 'ranking') source.value = 'popular'
  // The ranking loads after the page: start on it once it's there.
  else if (r.length && source.value === 'popular' && !touched.value) source.value = 'ranking'
})
const touched = ref(false)
const fallbackPopular = ref(START.fallbackPopular)
// What happens to titles Simposter already sent MediUX artwork to.
const before = ref<'skip' | 'replace' | 'startover'>(START.before)
const skipFollowing = computed(() => before.value === 'skip')
const creator = ref('')
// v2.2.0: starts on the library's choice (ticked when its default draws overlays).
const withOverlays = ref(libraryWantsOverlays(settings.libraryGroups.value, props.serverId, props.libraryId))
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
const cardOverlay = ref<string>(START.cardOverlay)
const cardPresets = ref<{ id: string; name: string; overlays: boolean }[]>([])
const cardOverlayPresets = computed(() => cardPresets.value.filter(p => p.overlays))
async function loadCardPresets() {
  if (props.mediaType !== 'tv') return
  try {
    const r = await fetch(`${apiBase}/api/title-cards/batch-presets`)
    const d = await r.json()
    cardPresets.value = d.presets || []
  } catch { cardPresets.value = [] }
}
onMounted(loadCardPresets)
// Fill gaps with (pr-116 edits): what a piece the set lacks gets now, per
// piece: the server's, the title's rule or library choice, or a preset. The
// set stays followed, so the creator's piece replaces it when it's added.
// Two tick boxes (both can be on): gaps in a set that was found, and titles
// no set fits yet (filled now, then watched until a set turns up).
const fillFound = ref(START.fillFound)
const fillNoSet = ref(START.fillNoSet)
const fillPoster = ref(START.fillPoster)
const fillBackdrop = ref(START.fillBackdrop)
const fillCards = ref(START.fillCards)
// v1.9.138: thumb art gaps (Jellyfin and Emby) fill from a thumb art preset too.
const fillThumb = ref(START.fillThumb)
const thumbPresets = ref<ThumbPresetRef[]>([])
onMounted(async () => { thumbPresets.value = await loadThumbPresets() })
const posterPresets = ref<PosterPreset[]>([])
onMounted(async () => { try { posterPresets.value = await getPosterPresets() } catch { posterPresets.value = [] } })
// Replace pieces that follow a creator not in the ranking (pr-116 edits):
// with your creator order and a fill only, and not while the most popular
// fallback is on (it could pick those creators again).
const replaceUnranked = ref(false)
const replaceBlocked = computed(() => {
  if (fallbackPopular.value) return 'Untick "use its most popular set" above to use this, or it can pick those creators again.'
  if (!fillFound.value && !fillNoSet.value) return 'Tick one of the fills above to use this.'
  return ''
})
const fillOn = computed(() => fillFound.value || fillNoSet.value)
// Start over with these choices (pr-116 edits): what was sent before is
// ignored and every title gets this run's choices. Needs a fill; it covers
// Skip them and the replace option, so those two are greyed while it's on.
const startOver = computed(() => before.value === 'startover')
const START_OVER_HELP = computed(() => props.mediaType === 'tv'
  ? "As if nothing was sent before: other sets and earlier fillers are replaced. Title cards you picked by hand are kept."
  : "As if nothing was sent before: other sets and earlier fillers are replaced.")
const startOverOn = computed(() => startOver.value && fillOn.value)
// Start over needs a fill; without one, titles that follow a set are left alone.
watch(fillOn, on => { if (!on && before.value === 'startover') before.value = 'skip' })
// pr-116 edits: titles on MediUX are left alone unless ticked,
// and with your creator order, gaps can come from your other creators first.
const includeAutoPick = ref(START.includeAutoPick)
const fillOthers = ref(START.fillOthers)
const fillOthersOn = computed(() => source.value === 'ranking' && fillOthers.value)
// One creator's sets count as picked by hand, so the higher-rank switch
// leaves them unless "Sets I picked myself too" is on.
const switchWarn = computed(() => source.value === 'creator' && !!settings.mediux.value?.switchToRanked
  && !settings.mediux.value?.switchHandPicked)
const replaceOn = computed(() => source.value === 'ranking' && replaceUnranked.value && !replaceBlocked.value
  && !startOverOn.value)
const hasOverlays = computed(() => pieces.value.has('poster') || (props.mediaType === 'tv' && pieces.value.has('title_card')))
const showChoices = computed(() => pieces.value.has('poster') || pieces.value.has('backdrop') || (pieces.value.has('thumb') && art.value.thumbArt)
  || (props.mediaType === 'tv' && pieces.value.has('title_card')))
function fillGaps(): Record<string, string> {
  const out: Record<string, string> = {}
  if (pieces.value.has('poster')) out.poster = fillPoster.value
  if (pieces.value.has('backdrop')) out.backdrop = fillBackdrop.value
  if (pieces.value.has('thumb') && art.value.thumbArt) out.thumb = fillThumb.value
  if (props.mediaType === 'tv' && pieces.value.has('title_card')) out.title_card = fillCards.value
  return out
}
// pr-116 edits: the walkthrough starts on the form's choices and fills it in.
const showGuide = ref(false)
const guideStart = computed<BatchChoices>(() => ({
  source: source.value, creator: creator.value, fallbackPopular: fallbackPopular.value,
  pieces: PIECES.value.filter(p => pieces.value.has(p)), fillOthers: fillOthers.value,
  fillFound: fillFound.value, fillNoSet: fillNoSet.value, fillPoster: fillPoster.value,
  fillBackdrop: fillBackdrop.value, fillCards: fillCards.value, fillThumb: fillThumb.value,
  before: before.value,
  includeAutoPick: includeAutoPick.value,
  posterOverlay: withOverlays.value && chosenOverlay.value ? `${chosenOverlay.value.template_id}:${chosenOverlay.value.preset_id}` : '',
  cardOverlay: cardOverlay.value,
}))
function applyGuide(c: BatchChoices) {
  source.value = c.source
  creator.value = c.creator
  fallbackPopular.value = c.fallbackPopular
  pieces.value = new Set(c.pieces)
  fillOthers.value = c.fillOthers
  fillFound.value = c.fillFound
  fillNoSet.value = c.fillNoSet
  fillPoster.value = c.fillPoster
  fillBackdrop.value = c.fillBackdrop
  fillCards.value = c.fillCards
  fillThumb.value = c.fillThumb
  before.value = c.before
  touched.value = true
  includeAutoPick.value = c.includeAutoPick
  const ov = posterPresets.value.find(p => `${p.template_id}:${p.preset_id}` === c.posterOverlay) || null
  withOverlays.value = !!ov
  if (ov) chosenOverlay.value = ov
  cardOverlay.value = c.cardOverlay
  showGuide.value = false
}
function openGuide() { if (withId.value.length && !running.value) showGuide.value = true }
// The choices in plain sentences, and in one line for the bar at the bottom.
function fillName(v: string, piece: 'poster' | 'backdrop' | 'card' | 'thumb'): string {
  if (v === 'server') return 'the server\'s'
  if (v === 'library') return 'rule or library choice'
  if (v === 'tmdb') return 'TMDb textless'
  if (piece === 'thumb') return thumbPresets.value.find(p => `preset:${p.id}` === v)?.name || 'a thumb art design'
  if (piece === 'card') return cardPresets.value.find(p => `preset:${p.id}` === v)?.name || 'a title card design'
  return posterPresets.value.find(p => `preset:${p.template_id}:${p.preset_id}` === v)?.preset_name || 'a design'
}
const choiceLines = computed(() => describeChoices(guideStart.value, {
  isTv: props.mediaType === 'tv',
  titleCount: withId.value.length,
  ranking: ranking.value,
  pieceNames: PIECES.value.filter(p => pieces.value.has(p))
    .map(p => p === 'poster' && props.mediaType === 'tv' ? 'poster and season posters' : PIECE_LABELS[p].toLowerCase()).join(', '),
  fillName,
  posterOverlayName: withOverlays.value && chosenOverlay.value ? chosenOverlay.value.preset_name : '',
  cardOverlayName: cardOverlayPresets.value.find(p => p.id === cardOverlay.value)?.name || '',
}))
const shortLine = computed(() => shortChoices(guideStart.value, PIECES.value.length))
// Everything is set by the walkthrough; every option stays one click away.
const showAll = ref(false)
const running = ref(false)
const done = ref(0)
const total = ref(0)
interface BatchResult {
  title: string; status?: string; creator?: string; sent?: string[]; detail?: string; no_set?: boolean
  filled?: string[]; waiting?: string[]; kept?: string[]; errors?: string[]; skipped?: string[]; replaced?: string[]
  reset?: string[]; others?: string[]
}
const results = ref<BatchResult[]>([])
const pieceNames = (ps: string[]) => ps.map(p => PIECE_LABELS[p as ApplyPiece]?.toLowerCase() || p).join(', ')
// Older results (no lists) show their detail line as before.
const hasLists = (r: BatchResult) => Array.isArray(r.errors) || Array.isArray(r.filled)
const error = ref('')
const summary = ref('')
// v1.9.133: which title and step the import is on, e.g. "Fallout (1 of 3): Sending 24 title card(s)".
const nowLine = ref('')
let timer: number | undefined

const withId = computed(() => props.titles.filter(t => t.tmdb_id))
const canRun = computed(() => !running.value && withId.value.length > 0 && PIECES.value.some(p => pieces.value.has(p)) && !!props.libraryId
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
    nowLine.value = st.now_line || ''
    if (!st.running) {
      nowLine.value = ''
      running.value = false
      window.clearInterval(timer)
      if (st.summary?.error) error.value = `The batch stopped: ${st.summary.error}`
      else if (st.summary) summary.value = `${st.finish_line || `Done: ${st.summary.applied} of ${st.total} got a set`}.${st.summary.skipped ? ' The skipped ones are listed below with the reason.' : ''}`
      emit('done')
    }
  } catch { /* try again next tick */ }
}

async function run() {
  if (!canRun.value) return
  error.value = ''
  summary.value = ''
  nowLine.value = ''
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
    skip_following: skipFollowing.value && !startOverOn.value,
    with_overlays: withOverlays.value && pieces.value.has('poster') && !!chosenOverlay.value,
    ...(withOverlays.value && chosenOverlay.value
      ? { overlay_template_id: chosenOverlay.value.template_id, overlay_preset_id: chosenOverlay.value.preset_id } : {}),
    ...(props.mediaType === 'tv' && pieces.value.has('title_card') && cardOverlay.value !== 'show'
      ? { card_overlay_preset_id: cardOverlay.value } : {}),
    fill_gaps: fillGaps(),
    fill_found: fillFound.value,
    fill_no_set: fillNoSet.value,
    replace_unranked: replaceOn.value,
    reset: startOverOn.value,
    include_auto_pick: includeAutoPick.value,
    fill_others: fillOthersOn.value,
    // v2.1.14: one id per press, so a request the browser sends again runs once.
    request_id: newRequestId(),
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

// v1.9.131: Import, the walkthrough and progress live in the bar at the
// bottom of Batch Edit, next to the titles you picked.
const hasResults = computed(() => results.value.length > 0 || !!summary.value || !!error.value)
defineExpose({ run, openGuide, canRun, running, done, total, nowLine, shortLine, hasResults })
</script>

<template>
  <section class="bt" aria-label="Import from MediUX">
    <ol class="mba-steps">
      <li :class="{ done: withId.length > 0 }"><b>Pick the {{ mediaType === 'tv' ? 'shows' : 'movies' }}</b> in the list.</li>
      <li><b>Check the choices</b> here, or press Walk me through it.</li>
      <li><b>Press Import</b> in the bar at the bottom.</li>
    </ol>
    <p class="bt-note">
      Sends a MediUX set to each selected title and follows it, so the creator's changes come in.
      The artwork goes as it is; overlays are optional.
    </p>

    <div class="mba-choices">
      <div class="mba-choices-head">
        <h3>What the import will do</h3>
        <div class="mba-choices-btns">
          <button type="button" class="btn-plex bt-btn-sm" :disabled="running || !withId.length" @click="openGuide">Walk me through it</button>
          <button type="button" class="btn-save bt-btn-sm" :aria-expanded="showAll" @click="showAll = !showAll">{{ showAll ? 'Hide all options' : 'All options' }}</button>
        </div>
      </div>
      <p v-if="!withId.length" class="bt-sub">Select {{ mediaType === 'tv' ? 'shows' : 'movies' }} in the list first; the walkthrough asks about them.</p>
      <ul class="mba-lines">
        <li v-for="(l, i) in choiceLines" :key="i">{{ l }}</li>
      </ul>
    </div>
    <Teleport to="body">
    <MediuxBatchGuide
      v-if="showGuide"
      :start="guideStart"
      :media-type="mediaType"
      :title-count="withId.length"
      :ranking="ranking"
      :poster-presets="posterPresets"
      :card-presets="cardPresets"
      :thumb-presets="thumbPresets"
      :available-pieces="PIECES"
      @close="showGuide = false"
      @apply="applyGuide"
    />
    </Teleport>

    <div v-if="showAll" class="mba-all">
    <p class="bt-note mba-small">
      Following keeps one set per title. To have each piece come from your top creator that has it, and move up
      when a better one posts it, set the library's or the title's poster plan to MediUX instead.
    </p>

    <fieldset class="bt-group" :disabled="running">
      <legend>1. Whose sets</legend>
      <label class="bt-radio">
        <input v-model="source" type="radio" value="ranking" :disabled="!ranking.length" @change="touched = true" />
        <span>
          Your creator order
          <span v-if="ranking.length" class="bt-sub">{{ ranking.map((c, i) => `${i + 1}. ${c}`).join(' · ') }}</span>
          <span v-else class="bt-sub">No creators ranked yet. Add them in <router-link to="/settings?tab=sources">Settings → Artwork sources</router-link>.</span>
        </span>
      </label>
      <label v-if="source === 'ranking'" class="bt-check bt-indent">
        <input v-model="fallbackPopular" type="checkbox" />
        If none of them has a set for a title, use its most popular set
      </label>
      <label class="bt-radio">
        <input v-model="source" type="radio" value="creator" @change="touched = true" />
        <span>One creator</span>
      </label>
      <input v-if="source === 'creator'" v-model="creator" type="text" class="bt-input bt-indent" placeholder="MediUX username" aria-label="Creator" />
      <p v-if="switchWarn" class="bt-sub bt-indent">These count as sets you picked yourself, so "Switch followed sets to a higher-ranked creator" leaves them as they are (Settings → Artwork sources).</p>
      <label class="bt-radio">
        <input v-model="source" type="radio" value="popular" @change="touched = true" />
        <span>Each title's most popular set</span>
      </label>
    </fieldset>

    <fieldset class="bt-group" :disabled="running">
      <legend>2. Pieces</legend>
      <div class="bt-row">
        <label v-for="p in PIECES" :key="p" class="bt-check">
          <input type="checkbox" :checked="pieces.has(p)" @change="togglePiece(p)" />
          {{ PIECE_LABELS[p] }}
        </label>
      </div>
      <p class="bt-sub">Each title gets the pieces its set has.{{ mediaType === 'tv' ? ' Poster includes the season posters.' : '' }}</p>
      <p class="bt-sub">Backdrop: the wide background, on every server.<template v-if="art.thumbArt"> Thumb art: the wide tile Jellyfin and Emby show in rows{{ hasPlex ? ' (Plex has none)' : '' }}.</template></p>
    </fieldset>

    <fieldset class="bt-group" :disabled="running">
      <legend>3. When a set is missing a piece</legend>
      <label class="bt-radio">
        <input v-model="fillFound" type="radio" :value="true" />
        <span>
          Fill it for now
          <span class="bt-sub">Missing pieces, seasons or episodes. The creator's piece replaces the filler once they add it.{{ mediaType === 'tv' ? ' New seasons and episodes get the same fill when they arrive.' : '' }}</span>
        </span>
      </label>
      <label class="bt-radio">
        <input v-model="fillFound" type="radio" :value="false" />
        <span>Leave it as the server has it</span>
      </label>
      <label v-if="source === 'ranking'" class="bt-check bt-indent">
        <input v-model="fillOthers" type="checkbox" />
        Try my other creators first (the next creator in your order that has the piece)
      </label>
      <p class="bt-warn">{{ mediaType === 'tv' ? 'A show can end up with mixed title cards or season posters.' : "A movie can end up with pieces that don't match." }} Choose Leave it if everything should match.</p>
    </fieldset>

    <fieldset class="bt-group" :disabled="running">
      <legend>4. When no set is found for a title</legend>
      <label class="bt-radio">
        <input v-model="fillNoSet" type="radio" :value="true" />
        <span>
          Fill it now and keep looking
          <span class="bt-sub">Simposter looks again each day{{ mediaType === 'tv' ? ' and when a new episode or season arrives' : '' }}, and the first set {{ source === 'ranking' ? 'one of your creators adds' : source === 'creator' ? 'this creator adds' : 'that turns up' }} replaces the fillers.</span>
        </span>
      </label>
      <label class="bt-radio">
        <input v-model="fillNoSet" type="radio" :value="false" />
        <span>Skip it</span>
      </label>
    </fieldset>

    <fieldset class="bt-group" :disabled="running || !fillOn">
      <legend>5. Fill with</legend>
      <p v-if="!fillOn" class="bt-sub">Not used: nothing is filled (3 and 4 above).</p>
      <p v-else-if="!showChoices" class="bt-sub">Tick Poster, Backdrop{{ art.thumbArt ? ', Thumb art' : '' }}{{ mediaType === 'tv' ? ' or Title cards' : '' }} above to pick what fills them. {{ art.squareArt ? 'Logo and square art keep' : 'The logo keeps' }} the server's.</p>
      <label v-if="pieces.has('poster')" class="bt-field mba-row">
        <span>{{ mediaType === 'tv' ? 'Posters and season posters' : 'Poster' }}</span>
        <select v-model="fillPoster" class="bt-select" aria-label="Fill missing posters with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="p in posterPresets" :key="`${p.template_id}:${p.preset_id}`" :value="`preset:${p.template_id}:${p.preset_id}`">{{ p.preset_name }}</option>
        </select>
      </label>
      <label v-if="pieces.has('backdrop')" class="bt-field mba-row">
        <span>Backdrop</span>
        <select v-model="fillBackdrop" class="bt-select" aria-label="Fill a missing backdrop with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option value="tmdb">TMDb (textless)</option>
        </select>
      </label>
      <label v-if="pieces.has('thumb') && art.thumbArt" class="bt-field mba-row">
        <span>Thumb art</span>
        <select v-model="fillThumb" class="bt-select" aria-label="Fill missing thumb art with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="p in thumbPresets" :key="p.id" :value="`preset:${p.id}`">{{ p.name || p.id }}</option>
        </select>
      </label>
      <label v-if="mediaType === 'tv' && pieces.has('title_card')" class="bt-field mba-row">
        <span>Title cards</span>
        <select v-model="fillCards" class="bt-select" aria-label="Fill missing title cards with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="p in cardPresets" :key="p.id" :value="`preset:${p.id}`">{{ p.name }}</option>
        </select>
      </label>
    </fieldset>

    <fieldset class="bt-group" :disabled="running">
      <legend>6. Titles that already have MediUX artwork</legend>
      <label class="bt-radio" :class="{ 'bt-off': !fillOn }">
        <input v-model="before" type="radio" value="startover" :disabled="!fillOn" />
        <span>
          Start over with these choices
          <span class="bt-sub">{{ fillOn ? START_OVER_HELP : 'Needs a fill in 3 or 4 above.' }}</span>
        </span>
      </label>
      <label class="bt-radio">
        <input v-model="before" type="radio" value="replace" />
        <span>
          Give them the new set where it has pieces
          <span class="bt-sub">Pieces you stopped or replaced by hand stay as they are.</span>
        </span>
      </label>
      <label class="bt-radio">
        <input v-model="before" type="radio" value="skip" />
        <span>
          Leave titles that follow a set as they are
          <span class="bt-sub">Good for running over a whole library again to catch new titles.</span>
        </span>
      </label>
      <label v-if="source === 'ranking' && !startOverOn" class="bt-check bt-indent" :class="{ 'bt-off': !!replaceBlocked }">
        <input v-model="replaceUnranked" type="checkbox" :disabled="!!replaceBlocked" />
        Also replace pieces from creators not in your ranking
      </label>
      <p v-if="source === 'ranking' && !startOverOn" class="bt-sub bt-indent">{{ replaceBlocked || "They get the fill above, then wait for your creators. Title cards you picked by hand are kept." }}</p>
      <label class="bt-check">
        <input v-model="includeAutoPick" type="checkbox" />
        Include titles on MediUX
      </label>
      <p class="bt-sub bt-indent">{{ includeAutoPick ? 'They follow the set from now on, instead of auto pick.' : 'Left as they are: auto pick already sends each piece from your top creator.' }}</p>
    </fieldset>

    <fieldset v-if="hasOverlays" class="bt-group" :disabled="running">
      <legend>7. Overlays</legend>
      <div v-if="pieces.has('poster')" class="bt-field mba-row">
        <label class="bt-check">
          <input v-model="withOverlays" type="checkbox" :disabled="!chosenOverlay" />
          Posters: draw overlays from
        </label>
        <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" />
      </div>
      <label v-if="mediaType === 'tv' && pieces.has('title_card')" class="bt-field mba-row">
        <span>Title cards</span>
        <select v-model="cardOverlay" class="bt-select" aria-label="Title card overlays">
          <option value="show">Each show's own (its rule or library)</option>
          <option value="">None</option>
          <option v-for="p in cardOverlayPresets" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </label>
    </fieldset>
    </div>

    <p v-if="titles.length > withId.length" class="bt-note">
      {{ titles.length - withId.length }} selected title{{ titles.length - withId.length === 1 ? ' has' : 's have' }} no TMDb id and will be left out.
    </p>
    <p v-if="running" class="bt-note">{{ nowLine || `Starting the import of ${total} ${mediaType === 'tv' ? 'shows' : 'movies'}…` }} <span class="mba-small">({{ done }} of {{ total }} finished)</span></p>
    <div v-if="running" class="bt-bar"><span :style="{ width: total ? `${Math.round(100 * done / total)}%` : '0%' }" /></div>
    <p v-if="error" class="bt-note bt-error">{{ error }}</p>
    <p v-if="summary" class="bt-note bt-done">{{ summary }}</p>
    <ul v-if="results.length" class="bt-results">
      <li v-for="(r, i) in results" :key="i" :class="{ 'bt-miss': !r.sent?.length && !r.filled?.length && !r.no_set && !r.replaced?.length && !r.reset?.length && !r.others?.length }">
        <strong>{{ r.title }}</strong>
        <span v-if="r.sent?.length">{{ r.creator }}: {{ pieceNames(r.sent) }}</span>
        <template v-if="hasLists(r)">
          <span v-if="r.no_set">No set yet: filled with designs, waiting for a creator</span>
          <span v-if="r.replaced?.length">Replaced: {{ r.replaced.join('; ') }}</span>
          <span v-if="r.reset?.length">Started over: {{ r.reset.join('; ') }}</span>
          <span v-if="r.others?.length">From your other creators: {{ r.others.join('; ') }}</span>
          <span v-if="r.filled?.length">Filled for now: {{ r.filled.join('; ') }}</span>
          <span v-if="r.waiting?.length">{{ r.no_set ? 'Waiting for a set' : `Waiting for ${r.creator || 'the creator'}` }}: {{ pieceNames(r.waiting) }}</span>
          <span v-if="r.kept?.length">Left as is: {{ r.kept.join('; ') }}</span>
          <span v-if="r.skipped?.length">Skipped: {{ r.skipped.join('; ') }}</span>
          <span v-for="(e, j) in r.errors || []" :key="`e${j}`" class="bt-error">{{ e }}</span>
          <span v-if="!r.errors && r.detail">{{ r.detail }}</span>
        </template>
        <span v-else-if="r.detail">{{ r.detail }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.mba-steps { margin: 0; padding: 0; list-style: none; counter-reset: st; display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: var(--fs-small); color: var(--text-secondary); }
.mba-steps li { counter-increment: st; display: flex; align-items: center; gap: 8px; }
.mba-steps li::before { content: counter(st); display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%; background: color-mix(in srgb, var(--text-primary) 10%, transparent); color: var(--text-primary); font-size: var(--fs-caption); font-weight: 700; }
.mba-steps li.done::before { content: '✓'; background: var(--accent); color: var(--accent-contrast); }
.mba-steps b { color: var(--text-primary); font-weight: 600; }
.mba-choices { display: flex; flex-direction: column; gap: 8px; padding: 12px 14px; border: 1px solid color-mix(in srgb, var(--accent) 35%, transparent); border-radius: 8px; background: color-mix(in srgb, var(--accent) 6%, transparent); }
.mba-choices-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.mba-choices-head h3 { margin: 0; font-size: var(--fs-body); font-weight: 700; color: var(--text-primary); }
.mba-choices-btns { display: flex; gap: 8px; flex-wrap: wrap; }
.mba-lines { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.45; }
.mba-all { display: flex; flex-direction: column; gap: 14px; }
.mba-small { font-size: var(--fs-small); }
.mba-row > span:first-child { min-width: 190px; }
</style>
