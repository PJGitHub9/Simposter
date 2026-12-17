<script setup lang="ts">
// Batch Edit's "Import from MediUX" mode: apply MediUX sets to the selected
// titles and follow them (Simposter v2 Phase 5b; own mode since v1.9.20).
// Runs on the server in the background.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { APPLY_LABELS as PIECE_LABELS, getOverlayPreset, getPosterPresets, type ApplyPiece, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'
import OverlayPresetSelect from '@/components/title/OverlayPresetSelect.vue'
import MediuxBatchGuide from './MediuxBatchGuide.vue'
import type { BatchChoices } from '@/services/batchGuide'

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
const fillFound = ref(true)
const fillNoSet = ref(false)
const fillPoster = ref('server')
const fillBackdrop = ref('server')
const fillCards = ref('server')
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
const startOver = ref(false)
const START_OVER_HELP = "Each title gets its set and the fill above as if nothing was sent before. Pieces that follow "
  + "another set, pieces you stopped or replaced by hand, earlier fillers and title cards Simposter made are replaced, "
  + "and the fillers wait for the creator. "
  + "Only title cards you picked by hand in a title's window are kept."
const startOverOn = computed(() => startOver.value && fillOn.value)
// pr-116 edits: titles on MediUX (auto pick) are left alone unless ticked,
// and with your creator order, gaps can come from your other creators first.
const includeAutoPick = ref(false)
const fillOthers = ref(false)
const fillOthersOn = computed(() => source.value === 'ranking' && fillOthers.value)
// One creator's sets count as picked by hand, so the higher-rank switch
// leaves them unless "Sets I picked myself too" is on.
const switchWarn = computed(() => source.value === 'creator' && !!settings.mediux.value?.switchToRanked
  && !settings.mediux.value?.switchHandPicked)
const replaceOn = computed(() => source.value === 'ranking' && replaceUnranked.value && !replaceBlocked.value
  && !startOverOn.value)
const hasOverlays = computed(() => pieces.value.has('poster') || (props.mediaType === 'tv' && pieces.value.has('title_card')))
const showChoices = computed(() => pieces.value.has('poster') || pieces.value.has('backdrop')
  || (props.mediaType === 'tv' && pieces.value.has('title_card')))
function fillGaps(): Record<string, string> {
  const out: Record<string, string> = {}
  if (pieces.value.has('poster')) out.poster = fillPoster.value
  if (pieces.value.has('backdrop')) out.backdrop = fillBackdrop.value
  if (props.mediaType === 'tv' && pieces.value.has('title_card')) out.title_card = fillCards.value
  return out
}
// pr-116 edits: the walkthrough starts on the form's choices and fills it in.
const showGuide = ref(false)
const guideStart = computed<BatchChoices>(() => ({
  source: source.value, creator: creator.value, fallbackPopular: fallbackPopular.value,
  pieces: PIECES.value.filter(p => pieces.value.has(p)), fillOthers: fillOthers.value,
  fillFound: fillFound.value, fillNoSet: fillNoSet.value, fillPoster: fillPoster.value,
  fillBackdrop: fillBackdrop.value, fillCards: fillCards.value,
  before: startOverOn.value ? 'startover' : skipFollowing.value ? 'skip' : 'replace',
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
  startOver.value = c.before === 'startover'
  skipFollowing.value = c.before !== 'replace'
  includeAutoPick.value = c.includeAutoPick
  const ov = posterPresets.value.find(p => `${p.template_id}:${p.preset_id}` === c.posterOverlay) || null
  withOverlays.value = !!ov
  if (ov) chosenOverlay.value = ov
  cardOverlay.value = c.cardOverlay
  showGuide.value = false
}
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
      else if (st.summary) summary.value = `Applied to ${st.summary.applied} of ${st.total}. ${st.summary.no_set ? `${st.summary.no_set} with no set yet filled and waiting for one. ` : ''}${st.summary.skipped ? `${st.summary.skipped} skipped, see below.` : ''}`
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
    <div class="mba-guide">
      <span>New to this? Answer a few questions and the form below is filled in for you.</span>
      <button type="button" class="mba-guide-btn" :disabled="running" @click="showGuide = true">Walk me through it</button>
    </div>
    <MediuxBatchGuide
      v-if="showGuide"
      :start="guideStart"
      :media-type="mediaType"
      :title-count="withId.length"
      :ranking="ranking"
      :poster-presets="posterPresets"
      :card-presets="cardPresets"
      @close="showGuide = false"
      @apply="applyGuide"
    />
    <p class="mba-note">
      Sends a MediUX set to each selected title and follows it, so the creator's changes come in.
      The artwork goes as it is; overlays are optional.
    </p>
    <p class="mba-note mba-small">
      Following keeps one set per title. To have each piece come from your best-ranked creator that has it, and move up
      when a better one posts it, set the library's or the title's poster plan to MediUX (auto pick) instead.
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
      <p v-if="switchWarn" class="mba-sub mba-indent">These count as sets you picked yourself, so "Switch followed sets to a higher-ranked creator" leaves them as they are (Settings → Sources).</p>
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
      <p class="mba-sub">Each title gets the pieces its set has.{{ mediaType === 'tv' ? ' Poster includes the season posters.' : '' }}</p>
    </fieldset>

    <fieldset class="mba-group" :disabled="running">
      <legend>Gaps and titles with no set</legend>
      <label v-if="source === 'ranking'" class="mba-radio">
        <input v-model="fillOthers" type="checkbox" />
        <span>
          Fill gaps from your other creators first
          <span class="mba-sub">A piece the picked set lacks comes from the next creator in your order that has it, and follows that creator's set. Only what none of them has gets the fill below.</span>
        </span>
      </label>
      <label class="mba-radio">
        <input v-model="fillFound" type="checkbox" />
        <span>
          Fill what a set lacks
          <span class="mba-sub">Missing pieces, seasons or episodes. The creator's piece replaces the filler once they add it.{{ mediaType === 'tv' ? ' New seasons and episodes get the same fill when they arrive.' : '' }}</span>
        </span>
      </label>
      <label class="mba-radio">
        <input v-model="fillNoSet" type="checkbox" />
        <span>
          Fill titles with no set yet
          <span class="mba-sub">Simposter looks again each day{{ mediaType === 'tv' ? ' and when a new episode or season arrives' : '' }}, and the first set {{ source === 'ranking' ? 'one of your creators adds' : source === 'creator' ? 'this creator adds' : 'that turns up' }} replaces the fillers.</span>
        </span>
      </label>
      <div class="mba-fill" :class="{ 'mba-off': !fillOn }">
        <span class="mba-fill-head">Fill with</span>
        <p v-if="!showChoices" class="mba-sub">Tick Poster, Backdrop{{ mediaType === 'tv' ? ' or Title cards' : '' }} above to pick what fills them. Other pieces keep the server's.</p>
        <label v-if="pieces.has('poster')" class="mba-row">
          <span>{{ mediaType === 'tv' ? 'Posters and season posters' : 'Poster' }}</span>
          <select v-model="fillPoster" class="mba-select" :disabled="!fillOn" aria-label="Fill missing posters with">
            <option value="server">Keep the server's</option>
            <option value="library">The rule's or library's choice</option>
            <option v-for="p in posterPresets" :key="`${p.template_id}:${p.preset_id}`" :value="`preset:${p.template_id}:${p.preset_id}`">{{ p.preset_name }}</option>
          </select>
        </label>
        <label v-if="pieces.has('backdrop')" class="mba-row">
          <span>Backdrop</span>
          <select v-model="fillBackdrop" class="mba-select" :disabled="!fillOn" aria-label="Fill a missing backdrop with">
            <option value="server">Keep the server's</option>
            <option value="library">The rule's or library's choice</option>
            <option value="tmdb">TMDb (textless)</option>
          </select>
        </label>
        <label v-if="mediaType === 'tv' && pieces.has('title_card')" class="mba-row">
          <span>Title cards</span>
          <select v-model="fillCards" class="mba-select" :disabled="!fillOn" aria-label="Fill missing title cards with">
            <option value="server">Keep the server's</option>
            <option value="library">The rule's or library's choice</option>
            <option v-for="p in cardPresets" :key="p.id" :value="`preset:${p.id}`">{{ p.name }}</option>
          </select>
        </label>
      </div>
    </fieldset>

    <fieldset class="mba-group" :disabled="running">
      <legend>What Simposter sent before</legend>
      <label class="mba-radio">
        <input v-model="includeAutoPick" type="checkbox" />
        <span>
          Include titles on MediUX (auto pick)
          <span class="mba-sub">{{ includeAutoPick ? 'They follow the set from now on, instead of auto pick.' : 'Left as they are: auto pick already sends each piece from your best-ranked creator.' }}</span>
        </span>
      </label>
      <label class="mba-radio" :class="{ 'mba-off': startOverOn }">
        <input v-model="skipFollowing" type="checkbox" :disabled="startOverOn" />
        <span>
          Skip titles that already follow a set
          <span class="mba-sub">{{ startOverOn ? 'Not used while Start over is on.' : skipFollowing ? 'Titles that follow a set are left as they are.' : 'The new set replaces their followed pieces where it has them. Pieces you stopped or replaced by hand stay as they are.' }}</span>
        </span>
      </label>
      <label v-if="source === 'ranking'" class="mba-radio" :class="{ 'mba-off': !!replaceBlocked || startOverOn }">
        <input v-model="replaceUnranked" type="checkbox" :disabled="!!replaceBlocked || startOverOn" />
        <span>
          Replace pieces from creators not in your ranking
          <span class="mba-sub">{{ startOverOn ? 'Start over already does this, for every creator.' : replaceBlocked || "They get the fill above, then wait for your creators. Title cards you picked by hand are kept." }}</span>
        </span>
      </label>
      <label class="mba-radio" :class="{ 'mba-off': !fillOn }">
        <input v-model="startOver" type="checkbox" :disabled="!fillOn" />
        <span>
          Start over with these choices
          <span class="mba-sub">{{ fillOn ? START_OVER_HELP : 'Tick one of the fills above to use this.' }}</span>
        </span>
      </label>
    </fieldset>

    <fieldset v-if="hasOverlays" class="mba-group" :disabled="running">
      <legend>Overlays</legend>
      <div v-if="pieces.has('poster')" class="mba-row">
        <label class="mba-check">
          <input v-model="withOverlays" type="checkbox" :disabled="!chosenOverlay" />
          Posters: draw overlays from
        </label>
        <OverlayPresetSelect v-model="chosenOverlay" :auto-preset="overlayPreset" />
      </div>
      <label v-if="mediaType === 'tv' && pieces.has('title_card')" class="mba-row">
        <span>Title cards</span>
        <select v-model="cardOverlay" class="mba-select" aria-label="Title card overlays">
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
      <li v-for="(r, i) in results" :key="i" :class="{ 'mba-miss': !r.sent?.length && !r.filled?.length && !r.no_set && !r.replaced?.length && !r.reset?.length && !r.others?.length }">
        <strong>{{ r.title }}</strong>
        <span v-if="r.sent?.length">{{ r.creator }}: {{ pieceNames(r.sent) }}</span>
        <template v-if="hasLists(r)">
          <span v-if="r.no_set">No set yet: filled with presets, waiting for a creator</span>
          <span v-if="r.replaced?.length">Replaced: {{ r.replaced.join('; ') }}</span>
          <span v-if="r.reset?.length">Started over: {{ r.reset.join('; ') }}</span>
          <span v-if="r.others?.length">From your other creators: {{ r.others.join('; ') }}</span>
          <span v-if="r.filled?.length">Filled for now: {{ r.filled.join('; ') }}</span>
          <span v-if="r.waiting?.length">{{ r.no_set ? 'Waiting for a set' : `Waiting for ${r.creator || 'the creator'}` }}: {{ pieceNames(r.waiting) }}</span>
          <span v-if="r.kept?.length">Left as is: {{ r.kept.join('; ') }}</span>
          <span v-if="r.skipped?.length">Skipped: {{ r.skipped.join('; ') }}</span>
          <span v-for="(e, j) in r.errors || []" :key="`e${j}`" class="mba-err">{{ e }}</span>
          <span v-if="!r.errors && r.detail">{{ r.detail }}</span>
        </template>
        <span v-else-if="r.detail">{{ r.detail }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.mba { display: flex; flex-direction: column; gap: 14px; }
.mba-guide { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px 12px; border: 1px solid color-mix(in srgb, var(--accent) 35%, transparent); border-radius: 8px; background: color-mix(in srgb, var(--accent) 6%, transparent); font-size: var(--fs-small); color: var(--text-secondary); }
.mba-guide-btn { padding: 6px 12px; border-radius: 6px; border: 1px solid var(--accent); background: transparent; color: var(--accent); font: inherit; font-weight: 600; cursor: pointer; }
.mba-guide-btn:disabled { opacity: 0.5; cursor: default; }
.mba-note { margin: 0; color: var(--text-secondary); font-size: var(--fs-body); line-height: 1.5; max-width: 75ch; }
.mba-error { color: #ff6b6b; }
.mba-small { font-size: var(--fs-small); }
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
.mba-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: var(--fs-body); }
.mba-row > span:first-child { min-width: 190px; }
.mba-fill {
  display: flex; flex-direction: column; gap: 8px; margin-top: 4px; padding: 10px 12px;
  border-radius: 6px; background: color-mix(in srgb, var(--text-primary) 4%, transparent);
}
.mba-fill-head { font-size: var(--fs-small); font-weight: 600; color: var(--text-secondary); }
.mba-off { opacity: 0.55; }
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
.mba-results .mba-err, .mba-results .mba-miss .mba-err { color: #ff6b6b; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .mba-error,
:root[data-theme='light'] .mba-results .mba-err { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .mba-sub a { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
