<script setup lang="ts">
import SiloCorners from '@/components/ui/SiloCorners.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { titleYear } from '@/utils/titleYear'
import { ref, computed, onMounted, onUnmounted, watch, nextTick, toRaw, shallowRef, type Ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import OverlayRulesEditor from '@/components/overlay/OverlayRulesEditor.vue'
import DateRangeInput from '@/components/overlay/DateRangeInput.vue'
import KometaPlacementEditor from '@/components/overlay/KometaPlacementEditor.vue'
import KometaImportModal from '@/components/overlay/KometaImportModal.vue'
import StarterOverlaysModal from '@/components/overlay/StarterOverlaysModal.vue'
import OverlayShareModal from '@/components/overlay/OverlayShareModal.vue'
import OverlaySubmitModal from '@/components/overlay/OverlaySubmitModal.vue'
import OverlayImportModal from '@/components/overlay/OverlayImportModal.vue'
import OverlayPositionEditor from '@/components/overlay/OverlayPositionEditor.vue'
import OverlayStackEditor from '@/components/overlay/OverlayStackEditor.vue'
import { alignListToWeights, syncQueueWeights } from '@/services/overlayStacks'
import OverlayBadgeSets from '@/components/overlay/OverlayBadgeSets.vue'
import LiveKometaFiles from '@/components/overlay/LiveKometaFiles.vue'
import OverlayScheduler from '@/components/overlay/OverlayScheduler.vue'
import OverlayWorkflowGuide from '@/components/overlay/OverlayWorkflowGuide.vue'
import OverlayRefreshPrompt from '@/components/overlay/OverlayRefreshPrompt.vue'
import { elementNoun, elementPlace, elementWhen } from '@/services/overlayLabels'
import { FIELDS, fieldDef, opDef, TEXT_VARIABLES, TEXT_VARIABLE_GROUPS, needsMdblist, needsMaintainerr, MAINTAINERR_KEYS, needsSeerr, SEERR_KEYS, ITEM_FACT_KEYS, ITEM_FACT_EXAMPLES, AWARDS_SEASON, awardsSeasonExamples } from '@/services/overlayFields'
import { useSettingsStore } from '@/stores/settings'
import { listDisplayName, useListSources } from '@/composables/useListSources'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { fetchTmdbTrending, searchTmdb, isTmdbKey } from '@/services/tmdbPreview'
import { useServerless } from '@/composables/useServerless'
import { useRoute, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import ImpactPanel, { type DesignImpact } from '@/components/designs/ImpactPanel.vue'
import OverlayDetail from '@/components/designs/OverlayDetail.vue'
import TitlePicker, { type PickedTitle } from '@/components/overlay/TitlePicker.vue'
import { flash } from '@/directives/flash'
import {
  buildContext, selectElementIndices, fillText, placeBox, offsetsFromBox, cssColor, blurAmount, queuePlacements, queueMembers, stackLayout,
  KOMETA_W, KOMETA_H, referencedLists, checkCondition, type OverlayRuleFields, type OverlayCondition,
  REGIONAL_FIELDS, conditionRegion, regionalKey,
  usesCountdown as usesCountdownText, countdownWarning, localToday,
} from '@/services/overlayEngine'
import PageHeader from '@/components/ui/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { confirmDialog } from '@/composables/useConfirm'
import { useNotification } from '@/composables/useNotification'

const route = useRoute()
const { success: notifySuccess, error: notifyError, info: notifyInfo } = useNotification()
const apiBase = getApiBase()

// --- Types ---

interface OverlayElement extends OverlayRuleFields {
  type: string
  position_x: number
  position_y: number
  width?: number
  height?: number
  max_width?: number
  max_height?: number
  scale?: number
  anchor?: string
  asset_id?: string
  text?: string
  font_family?: string
  font_weight?: string
  font_size?: number
  font_color?: string
  label_name?: string
  show_if_label?: string
  hide_if_label?: string
  metadata_field?: string
  badge_modes?: Record<string, string>
  badge_assets?: Record<string, string>
  badge_texts?: Record<string, string>
  badge_urls?: Record<string, string>
  badge_scales?: Record<string, number>
  badge_anchors?: Record<string, string>
  slug_aliases?: Record<string, string>
  text_align?: string
}

interface OverlayConfig {
  id: string
  name: string
  elements: OverlayElement[]
  /** Conditions for the whole overlay: when any fails, none of its layers draw. */
  conditions?: OverlayCondition[]
  streaming_region?: string
  /** Free-text notes / credits, e.g. who made the original overlay. */
  notes?: string
  /** What it's made for: a poster (2:3) or a title card (16:9). The editor opens it in that shape. */
  shape?: 'poster' | 'card' | 'thumb'
  created_at?: string
  updated_at?: string
}

interface OverlayAsset {
  id: string
  name: string
  file_path: string
  file_type: string
  width: number
  height: number
  created_at?: string
}

interface SimpleMovie {
  key: string
  title: string
  // Set for TMDb-sourced items (no library): poster comes from TMDb, no media-server metadata exists.
  year?: string
  tmdbId?: number
  tmdbType?: 'movie' | 'tv'
  posterUrl?: string
}

// --- Predefined badge values ---

const RESOLUTION_VALUES = ['4k', '1080', '720', '480', 'sd']
const VIDEO_CODEC_VALUES = ['h264', 'hevc', 'av1', 'mpeg4', 'vc1', 'vp9']
const CODEC_VALUES = ['atmos', 'dts-x', 'dts-hd ma', 'dts', 'truehd', 'aac', 'ac3', 'flac', 'eac3']
const AUDIO_CHANNELS_VALUES = ['2', '6', '8']
const AUDIO_LANGUAGE_VALUES = ['en', 'es', 'fr', 'de', 'ja', 'ko', 'zh', 'it', 'pt', 'ru']
const EDITION_VALUES = ['theatrical', 'extended', "director's cut", 'unrated', 'imax']

const STREAMING_PLATFORM_VALUES = [
  'netflix', 'prime-video', 'disney-plus', 'max', 'hulu',
  'apple-tv-plus', 'paramount-plus', 'peacock', 'tubi',
  'crunchyroll', 'shudder', 'mubi',
]
const STREAMING_PLATFORM_LABELS: Record<string, string> = {
  'netflix': 'Netflix', 'prime-video': 'Prime Video', 'disney-plus': 'Disney+',
  'max': 'Max', 'hulu': 'Hulu', 'apple-tv-plus': 'Apple TV+',
  'paramount-plus': 'Paramount+', 'peacock': 'Peacock', 'tubi': 'Tubi',
  'crunchyroll': 'Crunchyroll', 'shudder': 'Shudder', 'mubi': 'MUBI',
}
const STREAMING_REGIONS = [
  { code: 'US', label: 'United States' }, { code: 'GB', label: 'United Kingdom' },
  { code: 'CA', label: 'Canada' }, { code: 'AU', label: 'Australia' },
  { code: 'DE', label: 'Germany' }, { code: 'FR', label: 'France' },
  { code: 'ES', label: 'Spain' }, { code: 'IT', label: 'Italy' },
  { code: 'JP', label: 'Japan' }, { code: 'KR', label: 'South Korea' },
  { code: 'BR', label: 'Brazil' }, { code: 'MX', label: 'Mexico' },
]

const STUDIO_VALUES = [
  // Film studios
  'a24', 'netflix', 'amazon-mgm', 'apple-original',
  'disney', 'marvel-studios', 'pixar',
  'warner-bros', 'universal', 'paramount',
  'sony-pictures', '20th-century', 'lionsgate',
  'blumhouse', 'focus-features', 'dreamworks',
  'amblin', 'legendary', 'bad-robot',
  // TV networks
  'hbo', 'fx', 'amc', 'showtime', 'starz',
  'cbs', 'nbc', 'abc', 'fox',
]
const STUDIO_LABELS: Record<string, string> = {
  'a24': 'A24', 'netflix': 'Netflix', 'amazon-mgm': 'Amazon MGM',
  'apple-original': 'Apple Original Films', 'disney': 'Disney',
  'marvel-studios': 'Marvel Studios', 'pixar': 'Pixar',
  'warner-bros': 'Warner Bros.', 'universal': 'Universal', 'paramount': 'Paramount',
  'sony-pictures': 'Sony Pictures', '20th-century': '20th Century', 'lionsgate': 'Lionsgate',
  'blumhouse': 'Blumhouse', 'focus-features': 'Focus Features', 'dreamworks': 'DreamWorks',
  'amblin': 'Amblin', 'legendary': 'Legendary', 'bad-robot': 'Bad Robot',
  'hbo': 'HBO', 'fx': 'FX', 'amc': 'AMC', 'showtime': 'Showtime', 'starz': 'Starz',
  'cbs': 'CBS', 'nbc': 'NBC', 'abc': 'ABC', 'fox': 'FOX',
}

const METADATA_FIELD_VALUES: Record<string, string[]> = {
  video_resolution: RESOLUTION_VALUES,
  video_codec: VIDEO_CODEC_VALUES,
  audio_codec: CODEC_VALUES,
  audio_channels: AUDIO_CHANNELS_VALUES,
  audio_language: AUDIO_LANGUAGE_VALUES,
  edition: EDITION_VALUES,
  streaming_platform: STREAMING_PLATFORM_VALUES,
  studio: STUDIO_VALUES,
}

const getValuesForField = (field: string): string[] => {
  return METADATA_FIELD_VALUES[field] || RESOLUTION_VALUES
}

// --- State ---

const configs = ref<OverlayConfig[]>([])
// pr-116 edits: poster overlays and title card overlays are two kinds, each in
// its own list. An overlay's kind is its shape ("card": a 16:9 title card).
// v1.9.136: "thumb" is thumb art (a 16:9 landscape image of the whole movie or show).
type OverlayKind = 'poster' | 'card' | 'thumb'
const kindOf = (c: OverlayConfig): OverlayKind => (c.shape === 'card' ? 'card' : c.shape === 'thumb' ? 'thumb' : 'poster')
const overlayKind = computed<OverlayKind>(() => route.query.kind === 'card' || route.query.kind === 'thumb' ? route.query.kind : 'poster')
const shownConfigs = computed(() => configs.value.filter(c => kindOf(c) === overlayKind.value))
const kindCount = (k: OverlayKind) => configs.value.filter(c => kindOf(c) === k).length
const kindWords = computed(() => ({ poster: 'poster', card: 'title card', thumb: 'thumb art' })[overlayKind.value])
const pageTitle = computed(() => `Overlays for ${({ poster: 'posters', card: 'title cards', thumb: 'thumb art' })[overlayKind.value]}`)
const pageSubtitle = computed(() => ({
  poster: 'Badges, images and text drawn on top of a poster, kept up to date when ratings, lists or labels change.',
  card: "Drawn on the server's own title cards. Add them to a title card design, then pick that design for the library's title cards (Keep the server's) or in a rule.",
  thumb: 'Drawn on the thumb art Simposter makes. Add them to a thumb art design: every thumb art made with it gets them.',
})[overlayKind.value])
const assets = ref<OverlayAsset[]>([])
const fonts = ref<string[]>([])
const simposterAssetMap = ref<Record<string, string>>({})
const loading = ref(false)
const selectedConfig = ref<OverlayConfig | null>(null)
const showEditor = ref(false)
const showAssetUpload = ref(false)
const hoveredElementIdx = ref<number | null>(null)

// Preview canvas
const previewCanvas = ref<HTMLCanvasElement | null>(null)
// A title card preview is 16:9 (the 2000x1125 card), a poster 2:3. Both keep
// the render's proportions, so sizes and positions match what gets sent.
// "Enlarge" pops the preview out over the page, as big as the window allows.
const previewBig = ref(false)
const winSize = ref({ w: window.innerWidth, h: window.innerHeight })
const onWinResize = () => { winSize.value = { w: window.innerWidth, h: window.innerHeight } }
const bigSize = computed(() => {
  const availW = Math.max(320, winSize.value.w * 0.92)
  const availH = Math.max(240, winSize.value.h - 140)
  const ratio = previewWide.value ? 16 / 9 : 2 / 3
  const w = Math.min(availW, availH * ratio)
  return { w: Math.round(w), h: Math.round(w / ratio) }
})
const PREVIEW_W = computed(() => (previewBig.value ? bigSize.value.w : previewWide.value ? 416 : 380))
const PREVIEW_H = computed(() => (previewBig.value ? bigSize.value.h : previewWide.value ? 234 : 570))
const assetImageCache = ref<Record<string, HTMLImageElement>>({})
const urlImageCache = ref<Record<string, HTMLImageElement>>({})

// Drag state
const dragEnabled = ref(true)
const draggingIdx = ref<number | null>(null)

// Poster search state
const movies = ref<SimpleMovie[]>([])
const moviesLoaded = ref(false)
// No libraries to pick from (server-less, or none scanned): the picker lists TMDb trending + search instead.
const tmdbMode = ref(false)
let tmdbSearchTimer: ReturnType<typeof setTimeout> | null = null
const movieSearchTerm = ref('')
const showMovieSearch = ref(false)
const selectedMovie = ref<SimpleMovie | null>(null)
const posterBgImage = ref<HTMLImageElement | null>(null)
const posterLoading = ref(false)

// Library selection for preview
const previewLibraries = ref<Array<{key: string, title: string, type: string, server?: string}>>([])
const previewLibrariesLoading = ref(false)
const previewSelectedLibrary = ref<{key: string, title: string, type: string, server?: string} | null>(null)
// The library the picked item came from (the picker forgets its library when reopened).
const selectedItemLib = ref<{key: string, title: string, type: string, server?: string} | null>(null)

// Preview mode: 'item' uses real Plex metadata, 'testing' uses manual dropdowns
const previewMode = ref<'item' | 'testing'>('testing')
const previewItemMetadata = ref<Record<string, string>>({})

const movieSearchResults = computed(() => {
  if (tmdbMode.value) return movies.value.slice(0, 50)
  const q = movieSearchTerm.value.trim().toLowerCase()
  if (!q) return movies.value.slice(0, 50)
  return movies.value.filter(m => m.title.toLowerCase().includes(q)).slice(0, 50)
})

// Preview value switcher
const previewResolution = ref('4k')
const previewVideoCodec = ref('hevc')
const previewCodec = ref('atmos')
const previewAudioChannels = ref('6')
const previewAudioLanguage = ref('en')
const previewEdition = ref('theatrical')
const previewStreamingPlatform = ref('netflix')
const previewStudio = ref('a24')
// Condition test values (overlay engine v2)
const previewLabels = ref('')
const previewFilePath = ref('')
const previewRating = ref('8.0')
const previewItemLabels = ref<string[]>([])
const previewItemFilePaths = ref<string[]>([])
const previewItemLists = ref<string[]>([])
const previewCriticRating = ref('7.5')
const previewRtCritic = ref('92')
// Spoiler blur test: has the person a "Watched by" rule names watched the episode?
const previewWatched = ref<'yes' | 'no'>('no')
const previewRtAudience = ref('85')
const previewDaysAdded = ref('3')
const previewShowStatus = ref('continuing')
// v2.1.2: test values for a title card's episode (Premiere or finale, Days since it aired).
const previewEpisodeFlag = ref('Season finale')
const previewDaysSinceAir = ref('3')
// Example "Media server" the poster is being sent to (rule field media_server).
const previewMediaServer = ref('')
const previewContentRating = ref('PG-13')
const previewNetwork = ref('HBO')
const previewStreaming = ref('Netflix, 8')
// Dates: "today" ('' = the real date) lets you check a seasonal overlay any time of year.
const previewToday = ref('')
const previewAddedDate = ref('2026-10-30')
const previewReleaseDate = ref('2021-10-22')
// Maintainerr: removal date (default: two days from now, so {leaving} shows a weekday) and a collection.
const previewRemovalDate = ref((() => {
  const d = new Date(); d.setDate(d.getDate() + 2)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
})())
const previewMaintainerrCollection = ref('Leaving Soon')
// Seerr: who requested it (comma-separated; the first is {requested_by}).
const previewRequestedBy = ref('Mom')
const previewSeerrStatus = ref('available')
const previewRequested4k = ref('no')
const previewPosterLevel = ref('series')
// "Title card" in the Poster test value previews on a 16:9 episode image.
const previewCard = computed(() => previewPosterLevel.value === 'episode')
// A thumb art overlay (v1.9.136) previews on a 16:9 canvas too, over the
// movie's or show's own backdrop, with the title's values (not an episode's).
const previewThumb = computed(() => !previewCard.value && selectedConfig.value?.shape === 'thumb')
// With the editor closed, the canvas is the list's preview: the page's own kind.
const previewWide = computed(() => showEditor.value ? previewCard.value || previewThumb.value : overlayKind.value !== 'poster')
// The episode a title card preview pretends to be.
// v2.1.2: only which episode it is (code, title, numbers). Its facts (air date,
// premiere or finale, rating) come from the server on A real show, and from the
// test values in example mode: they used to ride along here and won over the
// real values (S01E01 showed NEW EPISODE and SEASON FINALE).
const EXAMPLE_EPISODE: Record<string, string> = Object.fromEntries(
  TEXT_VARIABLES.filter(v => v.group === 'Episode' && !ITEM_FACT_KEYS.has(v.key)).map(v => [v.key, v.example]),
)
// A title card overlay is previewed on a TV show's episode: only TV libraries are offered.
const shownLibraries = computed(() =>
  previewCard.value ? previewLibraries.value.filter(l => l.type === 'show') : previewLibraries.value)
// The real show's episodes, to pick the one the preview draws on (its title card and values).
interface PreviewEpisode { key: string; season: number; episode: number; title: string }
const previewEpisodes = ref<PreviewEpisode[]>([])
const previewEpisodesLoading = ref(false)
const previewEpisodesNote = ref('')
const previewEpisodeKey = ref('')
let episodesFor = ''
const previewEpisode = computed(() => previewEpisodes.value.find(e => e.key === previewEpisodeKey.value) || null)
const episodeCode = (e: PreviewEpisode) => `S${String(e.season).padStart(2, '0')}E${String(e.episode).padStart(2, '0')}`
const episodeSeasons = computed(() => {
  const out: Array<{ season: number; episodes: PreviewEpisode[] }> = []
  for (const e of previewEpisodes.value) {
    const last = out[out.length - 1]
    if (last && last.season === e.season) last.episodes.push(e)
    else out.push({ season: e.season, episodes: [e] })
  }
  return out
})
/** The episode values ({episode_code}, {episode_title}, ...): the picked episode's, else the examples. */
const episodeValues = computed<Record<string, string>>(() => {
  const e = previewEpisode.value
  if (!e) return EXAMPLE_EPISODE
  return { ...EXAMPLE_EPISODE, season_number: String(e.season), episode: String(e.episode), episode_code: episodeCode(e), episode_title: e.title }
})
const previewRequestedSeasons = ref('S1–S3')
const previewSeasonRequested = ref('yes')
const previewDaysSinceRequest = ref('3')
const previewApprovedBy = ref('Admin')
// Test mode: lists (by URL) the pretend item is on.
const previewOnLists = ref<Set<string>>(new Set())

const previewMetadataValues: Record<string, Ref<string>> = {
  video_resolution: previewResolution,
  video_codec: previewVideoCodec,
  audio_codec: previewCodec,
  audio_channels: previewAudioChannels,
  audio_language: previewAudioLanguage,
  edition: previewEdition,
  streaming_platform: previewStreamingPlatform,
  studio: previewStudio,
}

// Kometa import
const showKometaImport = ref(false)
const showStarters = ref(false)
const onStarterAdded = async () => {
  await Promise.all([loadConfigs(), loadAssets(), loadFonts()])
}
const onKometaImported = async (ids: string[]) => {
  await Promise.all([loadConfigs(), loadAssets(), loadFonts()])
  const first = configs.value.find(c => c.id === ids[0])
  if (first) editConfig(first)
}

// Sharing overlays with other Simposter installs (.yml / .zip)
const showOverlayImport = ref(false)
const shareTarget = ref<{ ids: string[]; title: string } | null>(null)
const submitTarget = ref<OverlayConfig | null>(null)
const shareSelected = ref<Set<string>>(new Set())
const toggleShareSelected = (id: string) => {
  const next = new Set(shareSelected.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  shareSelected.value = next
}
const openShare = (config: OverlayConfig) => {
  shareTarget.value = { ids: [config.id], title: `"${config.name || config.id}"` }
}
const openShareSelected = () => {
  const ids = configs.value.filter(c => shareSelected.value.has(c.id)).map(c => c.id)
  if (ids.length) shareTarget.value = { ids, title: `${ids.length} overlay${ids.length === 1 ? '' : 's'}` }
}
const onOverlayImported = async () => {
  await Promise.all([loadConfigs(), loadAssets(), loadFonts()])
}
watch(() => configs.value.map(c => c.id).join('|'), () => {
  const ids = new Set(configs.value.map(c => c.id))
  const kept = [...shareSelected.value].filter(id => ids.has(id))
  if (kept.length !== shareSelected.value.size) shareSelected.value = new Set(kept)
})

// Asset upload state. v1.9.124: several files at once; with one file you can
// name it, with more each takes its file name.
const uploadFileName = ref('')
const uploadFiles = ref<File[]>([])
const uploading = ref(false)
const fileStem = (f: File) => (f.name || 'image').replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim() || 'image'

// Page menus (v1.9.124): one Import menu, and Share/Delete behind each overlay's "⋯".
const showImportMenu = ref(false)
const openConfigMenu = ref<string | null>(null)
// Which overlays use each of your images (v1.9.124): image layers, and badges
// that show one of your images for a value. Shown on the tiles and in Delete.
const assetUsage = computed(() => {
  const map = new Map<string, string[]>()
  const add = (id: string | undefined, name: string) => {
    if (!id) return
    const list = map.get(id) || []
    if (!list.includes(name)) list.push(name)
    map.set(id, list)
  }
  for (const c of configs.value) {
    for (const el of c.elements || []) {
      add(el.asset_id, c.name)
      for (const [val, id] of Object.entries(el.badge_assets || {})) {
        const mode = val === '__other__' ? el.badge_modes?.['__other__'] : (el.badge_modes?.[val] ?? el.badge_modes?.['__other__'])
        if (mode === 'image') add(id, c.name)
      }
    }
  }
  return map
})
const imagesUsedBy = (config: OverlayConfig): number => {
  let n = 0
  for (const a of assets.value) if (assetUsage.value.get(a.id)?.includes(config.name)) n++
  return n
}
const assetCountLabel = computed(() => {
  const total = assets.value.length
  if (!total) return 'none yet'
  const used = assets.value.filter(a => assetUsage.value.get(a.id)?.length).length
  return `${total} image${total === 1 ? '' : 's'}, ${used} in use`
})

// --- API functions ---

// Overlays a live Kometa file keeps in sync (config id -> that file), for the "Live" badge.
interface LiveSource { path: string; name: string | null; enabled: boolean; interval_hours: number }
const liveSources = ref<Record<string, LiveSource>>({})
const loadLiveSources = async () => {
  try {
    const res = await fetch(`${apiBase}/api/live-kometa-files`)
    if (!res.ok) return
    const data = await res.json()
    const map: Record<string, LiveSource> = {}
    for (const f of (data.files || data || []) as Array<LiveSource & { config_id: string | null }>) {
      if (f.config_id) map[f.config_id] = { path: f.path, name: f.name, enabled: f.enabled, interval_hours: f.interval_hours }
    }
    liveSources.value = map
  } catch { /* the badge is optional */ }
}
const liveFileName = (src: LiveSource) => src.path.split(/[\\/]/).pop() || src.path
const liveTitle = (src: LiveSource) =>
  `Live Kometa file: ${src.path}. ${src.enabled ? `Checked every ${src.interval_hours} h` : 'Paused'}; its layers are replaced when the file changes.`

/** Notes split into text and http(s) links, so links can be clickable without v-html. */
const noteParts = (text: string | undefined): Array<{ text: string; href?: string }> => {
  const out: Array<{ text: string; href?: string }> = []
  const re = /https?:\/\/[^\s<>"')]+/g
  const src = (text || '').replace(/(Settings > )Sources/, '$1Overlay data')   // its name since v2.3
  let last = 0
  for (const m of src.matchAll(re)) {
    const at = m.index ?? 0
    if (at > last) out.push({ text: src.slice(last, at) })
    const url = m[0].replace(/[.,;:!?]+$/, '')
    out.push({ text: url, href: url })
    last = at + url.length
  }
  if (last < src.length) out.push({ text: src.slice(last) })
  return out
}

// v2.1.1-beta.17: which presets, libraries and label or tag rules use each overlay.
interface WhereUsed { presets: Array<{ name: string; template_id: string }>; libraries: Array<{ name: string }>; rules: Array<{ name: string; library: string }> }
const whereUsed = ref<Record<string, WhereUsed>>({})
const whereUsedLoaded = ref(false)
const loadWhereUsed = async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/where-used`)
    if (res.ok) {
      whereUsed.value = (await res.json()).overlays || {}
      whereUsedLoaded.value = true
    }
  } catch { /* the cards just leave the line out */ }
}
/** "Main, Aura poster presets · Movies · label AURA (TV)" */
const usedText = (id: string): string => {
  const u = whereUsed.value[id]
  if (!u || !u.presets.length) return ''
  const parts: string[] = []
  const names = u.presets.map(p => p.name)
  parts.push(`${names.slice(0, 2).join(', ')}${names.length > 2 ? ` +${names.length - 2}` : ''} design${names.length === 1 ? '' : 's'}`)
  if (u.libraries.length) parts.push(u.libraries.map(l => l.name).join(', '))
  if (u.rules.length) parts.push(u.rules.map(r => `${r.name} (${r.library})`).join(', '))
  return parts.join(' · ')
}
const usedTitle = (id: string): string => {
  const u = whereUsed.value[id]
  if (!u) return ''
  return [
    ...u.presets.map(p => `Design: ${p.name}`),
    ...u.libraries.map(l => `Library: ${l.name}`),
    ...u.rules.map(r => `Rule: ${r.name} in ${r.library}`),
  ].join('\n')
}

// v2.1.2: starter overlays you added that have a new version in simposter-assets.
const starterUpdates = ref<Set<string>>(new Set())
const loadStarterUpdates = async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters`)
    if (res.ok) starterUpdates.value = new Set(((await res.json()).starters || []).filter((s: { update_available?: boolean }) => s.update_available).map((s: { id: string }) => s.id))
  } catch { /* the cards just leave the hint out */ }
}
const starterFocus = ref<string | undefined>(undefined)
const openStarterUpdate = (id: string) => { starterFocus.value = id; showStarters.value = true }

const loadConfigs = async () => {
  loading.value = true
  loadLiveSources()
  loadWhereUsed()
  loadStarterUpdates()
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs`)
    if (res.ok) {
      const data = await res.json()
      configs.value = data.configs || []
    }
  } catch (e) {
    console.error('Failed to load overlay configs:', e)
  } finally {
    loading.value = false
  }
}

const loadSimposterAssets = async () => {
  try {
    const res = await fetch(`${apiBase}/api/simposter-assets-map`)
    if (res.ok) {
      const data = await res.json()
      simposterAssetMap.value = data.assets || {}
    }
  } catch (e) {
    console.warn('Failed to load simposter assets map:', e)
  }
}

const loadAssets = async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-assets`)
    if (res.ok) {
      const data = await res.json()
      assets.value = data.assets || []
    }
  } catch (e) {
    console.error('Failed to load overlay assets:', e)
  }
}

const loadFonts = async () => {
  try {
    const res = await fetch(`${apiBase}/api/fonts`)
    if (res.ok) {
      const data = await res.json()
      fonts.value = data.fonts || []
    }
  } catch (e) {
    console.error('Failed to load fonts:', e)
  }
}

const loadPreviewLibraries = async () => {
  if (previewLibraries.value.length > 0) return
  previewLibrariesLoading.value = true
  try {
    // Every connected server's libraries (Plex, Jellyfin, Emby), so a Plex-less
    // install can preview overlays on its own items too.
    const res = await fetch(`${apiBase}/api/media-server/libraries`)
    if (res.ok) {
      const data = await res.json()
      const libs = ((data.libraries || []) as Array<{ serverId: string; libraryId: string; libraryName: string; mediaType: string }>)
        .filter(l => l.mediaType === 'movie' || l.mediaType === 'tv')
      // One entry per library group (its servers' items come back merged, as on the
      // library pages), opened through one member: Plex first, else the first one.
      const grouped = new Set<string>()
      const entries: Array<{key: string, title: string, type: string, server?: string}> = []
      for (const g of settingsStore.libraryGroups.value || []) {
        const members = g.members || []
        if (!members.length) continue
        members.forEach(m => grouped.add(`${m.serverId}:${m.libraryId}`))
        const anchor = members.find(m => m.serverId === 'plex-1') || members[0]!
        entries.push({
          key: String(anchor.libraryId),
          title: g.name || anchor.libraryName || String(anchor.libraryId),
          type: g.mediaType === 'tv' ? 'show' : 'movie',
          server: anchor.serverId,
        })
      }
      // Libraries that aren't in any group yet are still listed on their own.
      const loose = libs.filter(l => !grouped.has(`${l.serverId}:${l.libraryId}`))
      const multiServer = new Set(libs.map(l => l.serverId)).size > 1
      for (const l of loose) {
        entries.push({
          key: String(l.libraryId),
          title: multiServer ? `${l.libraryName} (${mediaServerLabel(l.serverId, settingsStore.mediaServers.value)})` : l.libraryName,
          type: l.mediaType === 'tv' ? 'show' : 'movie',
          server: l.serverId,
        })
      }
      // Movies first, then TV, each alphabetical.
      previewLibraries.value = entries.sort((a, b) =>
        (a.type === b.type ? 0 : a.type === 'show' ? 1 : -1) || a.title.localeCompare(b.title))
    }
    if (!previewLibraries.value.length) {
      // Older setups without a media server list: Plex's own sections.
      const plexRes = await fetch(`${apiBase}/api/test-plex-connection`)
      if (plexRes.ok) {
        const data = await plexRes.json()
        previewLibraries.value = (data.sections || []).filter((s: any) => s.type === 'movie' || s.type === 'show')
      }
    }
  } catch (e) {
    console.error('Failed to load libraries:', e)
  } finally {
    previewLibrariesLoading.value = false
  }
  tmdbMode.value = previewLibraries.value.length === 0
}

const loadTmdbItems = async (type: 'movie' | 'tv', q = '') => {
  moviesLoaded.value = false
  const list = q.trim().length >= 2 ? await searchTmdb(q, type) : q.trim() ? [] : await fetchTmdbTrending(type)
  movies.value = list
  moviesLoaded.value = true
}
const setTmdbType = async (type: 'movie' | 'tv') => {
  previewSelectedLibrary.value = { key: 'tmdb', title: 'TMDb trending / search', type: type === 'tv' ? 'show' : 'movie' }
  await loadTmdbItems(type, movieSearchTerm.value)
}
watch(movieSearchTerm, (term) => {
  if (!tmdbMode.value || !showMovieSearch.value || !previewSelectedLibrary.value) return
  if (tmdbSearchTimer) clearTimeout(tmdbSearchTimer)
  const type = previewSelectedLibrary.value.type === 'show' ? 'tv' : 'movie'
  tmdbSearchTimer = setTimeout(() => loadTmdbItems(type, term), 300)
})

const loadMoviesForLibrary = async (lib: {key: string, title: string, type: string, server?: string}) => {
  moviesLoaded.value = false
  movies.value = []
  try {
    const endpoint = lib.type === 'show' ? `/api/tv-shows` : `/api/movies`
    const serverParam = lib.server && lib.server !== 'plex-1' ? `&server_id=${encodeURIComponent(lib.server)}` : ''
    const res = await fetch(`${apiBase}${endpoint}?library_id=${encodeURIComponent(lib.key)}${serverParam}`)
    if (res.ok) {
      const data = await res.json()
      movies.value = (Array.isArray(data) ? data : []).map((m: any) => ({ key: m.key, title: m.title }))
    }
  } catch (e) {
    console.error('Failed to load items:', e)
  } finally {
    moviesLoaded.value = true
  }
}

// What the open overlay looked like when opened/saved, to warn before throwing edits away.
let savedSnapshot = ''
const snapshotOf = (c: OverlayConfig | null) => (c ? JSON.stringify(c) : '')
// The same, minus what doesn't change a poster: the overlay's name, its notes and layer names
// (renaming a layer also renames it in hide rules). Decides the refresh prompt.
let savedRenderSnapshot = ''
const renderSnapshotOf = (c: OverlayConfig | null) => {
  if (!c) return ''
  const { name: _name, notes: _notes, ...rest } = c
  // The shape is only how the editor shows it (undefined drops it from the JSON).
  return JSON.stringify({ ...rest, shape: undefined, elements: (c.elements || []).map(({ name: _n, ...el }) => el) })
}
const markSaved = (c: OverlayConfig | null) => {
  savedSnapshot = snapshotOf(c)
  savedRenderSnapshot = renderSnapshotOf(c)
}
const hasUnsavedChanges = () => !!selectedConfig.value && snapshotOf(selectedConfig.value) !== savedSnapshot
const closeEditor = async () => {
  if (hasUnsavedChanges() && !await confirmDialog({
    title: 'Close without saving?',
    message: 'You have unsaved changes to this overlay.',
    confirmLabel: 'Close without saving',
    danger: true,
  })) return
  showEditor.value = false
}
const onEditorKeydown = (e: KeyboardEvent) => {
  if (impactState.value) return
  if (e.key === 'Escape' && previewBig.value) { previewBig.value = false; return }
  if (e.key === 'Escape' && showEditor.value && !showMovieSearch.value && !showAssetUpload.value) closeEditor()
}

const createNewConfig = () => {
  elementFilter.value = ''
  expandedEls.value = new Set()
  selectedConfig.value = {
    id: `overlay-${Date.now()}`,
    name: 'New overlay',
    elements: [],
    streaming_region: 'US',
    shape: overlayKind.value,
  }
  if (overlayKind.value === 'card') previewPosterLevel.value = 'episode'
  else if (previewCard.value || (overlayKind.value === 'thumb' && previewPosterLevel.value === 'season')) previewPosterLevel.value = 'series'
  markSaved(selectedConfig.value)
  showEditor.value = true
}

/** Old "Show/Hide if Label" fields become ordinary label conditions (same behaviour). */
const migrateLegacyLabels = (els: OverlayElement[]) => {
  for (const el of els) {
    const conds = [...(el.conditions || [])]
    if (el.show_if_label) conds.push({ field: 'label', op: 'eq', value: el.show_if_label })
    if (el.hide_if_label) conds.push({ field: 'label', op: 'ne', value: el.hide_if_label })
    if (conds.length !== (el.conditions?.length || 0)) el.conditions = conds
    delete el.show_if_label
    delete el.hide_if_label
  }
}

const editConfig = (config: OverlayConfig) => {
  leftTab.value = 'layers'
  selectedConfig.value = JSON.parse(JSON.stringify(config))
  migrateLegacyLabels(selectedConfig.value?.elements || [])
  // v2.1.2: a stack's order is the layer list's: show its layers in the order they're drawn.
  alignListToWeights(selectedConfig.value?.elements || [])
  syncQueueWeights(selectedConfig.value?.elements || [])
  // Open it in the shape it was made for.
  const card = config.shape === 'card'
  const thumb = config.shape === 'thumb'
  if (selectedConfig.value) selectedConfig.value.shape = card ? 'card' : thumb ? 'thumb' : 'poster'
  if (card) previewPosterLevel.value = 'episode'
  else if (previewCard.value || (thumb && previewPosterLevel.value === 'season')) previewPosterLevel.value = 'series'
  elementFilter.value = ''
  // Small configs open fully expanded; big (e.g. imported) ones start collapsed.
  const els = selectedConfig.value?.elements || []
  expandedEls.value = new Set(els.length <= 3 ? els.map(e => toRaw(e)) : [])
  // Taken after the label migration: converting old fields alone isn't an edit worth a warning.
  markSaved(selectedConfig.value)
  showEditor.value = true
}

// After saving an overlay that tracked posters were sent with, offer to refresh them.
const refreshPrompt = ref<{ configId: string; configName: string; groups: any[] } | null>(null)

const offerRefresh = async (configId: string, configName: string) => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/by-overlay?config_id=${encodeURIComponent(configId)}`)
    if (!res.ok) return
    const data = await res.json()
    if (data.total > 0) refreshPrompt.value = { configId, configName, groups: data.groups }
  } catch (e) {
    console.error('Failed to look up posters using this overlay:', e)
  }
}

// "Before you save": an edit of an overlay that titles already have.
const impactState = ref<DesignImpact | null>(null)
const saving = ref(false)

const saveConfig = async () => {
  if (!selectedConfig.value || saving.value) return
  // Only a change that can alter posters asks first (not a rename, not a new overlay).
  const changed = renderSnapshotOf(selectedConfig.value) !== savedRenderSnapshot
  if (changed && configs.value.some(c => c.id === selectedConfig.value!.id)) {
    saving.value = true
    try {
      const res = await fetch(`${apiBase}/api/design-impact`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...selectedConfig.value, conditions: selectedConfig.value.conditions || [] }),
      })
      const data: DesignImpact | null = res.ok ? await res.json() : null
      if (data?.in_use) { impactState.value = data; return }
    } catch (e) {
      console.warn('Could not work out what this change does:', e)
    } finally {
      saving.value = false
    }
  }
  await performSave('offer')
}

// 'offer': the refresh window, as before. 'send': refresh now. 'none': only save.
const performSave = async (after: 'offer' | 'send' | 'none') => {
  if (!selectedConfig.value) return
  const changed = renderSnapshotOf(selectedConfig.value) !== savedRenderSnapshot
  const savedId = selectedConfig.value.id
  const savedName = selectedConfig.value.name || 'this overlay'
  saving.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // Always send conditions, so removing the last one clears them (null keeps the stored ones).
      body: JSON.stringify({ ...selectedConfig.value, conditions: selectedConfig.value.conditions || [] })
    })
    if (res.ok) {
      await loadConfigs()
      markSaved(selectedConfig.value)
      detailId.value = savedId
      impactState.value = null
      showEditor.value = false
      selectedConfig.value = null
      if (after === 'send') await sendNow(savedId)
      else if (after === 'offer' && changed && savedId) offerRefresh(savedId, savedName)
    } else {
      notifyError('Failed to save overlay')
    }
  } catch (e) {
    console.error('Failed to save overlay config:', e)
    notifyError('Failed to save overlay')
  } finally {
    saving.value = false
  }
}

const sendNow = async (configId: string) => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/run-overlay`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ config_id: configId }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data: { started: string[]; busy: string[] } = await res.json()
    if (data.started.length) notifySuccess(`Saved. Sending started for ${data.started.join(', ')}.`)
    else if (!data.busy.length) notifyInfo('Saved. There was nothing to send.')
    if (data.busy.length) notifyInfo(`A refresh is already running for ${data.busy.join(', ')}. Run it again when it finishes.`)
  } catch (e) {
    notifyError(`Saved, but sending didn't start: ${e instanceof Error ? e.message : e}`)
  }
}

const saveAndSend = async () => {
  const d = impactState.value
  if (!d) return
  if (!await confirmDialog({
    title: 'Save and send now?',
    message: 'Titles that come out different are re-rendered and sent to your servers.',
    confirmLabel: 'Save and send',
    impact: { titles: d.change + d.unknown, servers: d.servers },
  })) return
  await performSave('send')
}

// Leaving the page or switching tabs with the editor open (back button, links).
const leaveEditor = async () => {
  if (!showEditor.value) return true
  if (hasUnsavedChanges() && !await confirmDialog({
    title: 'Leave without saving?',
    message: 'You have unsaved changes to this overlay.',
    confirmLabel: 'Leave',
    danger: true,
  })) return false
  impactState.value = null
  showEditor.value = false
  return true
}
onBeforeRouteLeave(leaveEditor)
onBeforeRouteUpdate(leaveEditor)

// ---- The picked overlay beside the list, previewed on one of your titles ----
const detailId = ref('')
const detail = computed(() => shownConfigs.value.find(c => c.id === detailId.value) || shownConfigs.value[0] || null)
const listCanvas = ref<HTMLCanvasElement | null>(null)
const listTitle = ref<PickedTitle | null>(null)
const listBg = shallowRef<HTMLImageElement | null>(null)
const listData = shallowRef<ItemData | null>(null)
const listLoading = ref(false)
const listNothing = ref(false)
let listSeq = 0
const listKey = () => `simposter.overlayPreviewTitle.${overlayKind.value === 'card' ? 'show' : 'any'}`

const firstTitle = async (): Promise<PickedTitle | null> => {
  try {
    const stored = localStorage.getItem(listKey())
    if (stored) return JSON.parse(stored) as PickedTitle
  } catch { /* pick one below */ }
  await loadPreviewLibraries()
  const want = overlayKind.value === 'card' ? 'show' : 'movie'
  const lib = previewLibraries.value.find(l => l.type === want)
    || (overlayKind.value === 'card' ? undefined : previewLibraries.value[0])
  if (!lib) return null
  const server = lib.server && lib.server !== 'plex-1' ? `&server_id=${encodeURIComponent(lib.server)}` : ''
  try {
    const res = await fetch(`${apiBase}/api/${lib.type === 'show' ? 'tv-shows' : 'movies'}?library_id=${encodeURIComponent(lib.key)}${server}`)
    const data = res.ok ? await res.json() : []
    const m = Array.isArray(data) ? data[0] : null
    return m ? { rating_key: String(m.key), title: m.title, year: m.year, kind: lib.type === 'show' ? 'show' : 'movie', server_id: lib.server } : null
  } catch {
    return null
  }
}

const loadListPreview = async () => {
  const config = detail.value
  if (!config || showEditor.value) return
  const seq = ++listSeq
  listLoading.value = true
  try {
    let title = listTitle.value
    if (!title || (overlayKind.value === 'card' && title.kind !== 'show')) title = await firstTitle()
    if (seq !== listSeq) return
    listTitle.value = title
    if (!title) { listBg.value = null; listData.value = null; return }
    const [bg, data] = await Promise.all([
      loadImage(overlayKind.value === 'poster'
        ? `${apiBase}/api/movie/${title.rating_key}/poster?raw=1`
        : `${apiBase}/api/backdrop/${encodeURIComponent(title.rating_key)}`),
      loadItemData(title.rating_key, title.kind === 'show' ? 'tv' : 'movie', config),
    ])
    if (seq !== listSeq) return
    listBg.value = bg
    listData.value = data
  } finally {
    if (seq === listSeq) listLoading.value = false
  }
  await nextTick()
  renderListPreview()
}

const renderListPreview = () => {
  const canvas = listCanvas.value
  if (!canvas || !detail.value || showEditor.value) return
  // The same preparation as opening it in the editor, on a copy.
  const config: OverlayConfig = JSON.parse(JSON.stringify(detail.value))
  migrateLegacyLabels(config.elements)
  alignListToWeights(config.elements)
  syncQueueWeights(config.elements)
  const data = listData.value
  const title = listTitle.value
  // A title card is drawn for an episode: example episode values, the show's own facts over them.
  const card = overlayKind.value === 'card'
  const examples = card ? Object.fromEntries(TEXT_VARIABLES.filter(v => v.group === 'Episode').map(v => [v.key, v.example])) : {}
  const episode = card ? { ...EXAMPLE_EPISODE, poster_level: 'episode' } : {}
  const ctx = data
    ? itemContext({ ...data, metadata: { ...examples, ...data.metadata, ...episode } }, title?.kind === 'show' ? 'tv' : 'movie', title?.title)
    : exampleContext({}, title?.title)
  const visible = (config.conditions || []).every(c => checkCondition(c, ctx))
    ? selectElementIndices(config.elements, ctx) : new Set<number>()
  listNothing.value = !visible.size
  renderScene({
    key: 'list', canvas, bg: listBg.value, ctx, visible, interactive: false, config,
    value: field => data ? String((data.metadata as Record<string, unknown>)[field] || '') : previewMetadataValues[field]?.value || '',
    meta: (data?.metadata || {}) as Record<string, string>,
  })
}

const pickListTitle = (title: PickedTitle) => {
  try { localStorage.setItem(listKey(), JSON.stringify(title)) } catch { /* private mode */ }
  listTitle.value = title
  loadListPreview()
}
watch(overlayKind, () => { listTitle.value = null; listData.value = null; listBg.value = null })
watch(() => [overlayKind.value, detail.value ? JSON.stringify(detail.value) : '', showEditor.value], loadListPreview, { flush: 'post' })

const deleteConfig = async (configId: string) => {
  let message: string | undefined
  try {
    const usageRes = await fetch(`${apiBase}/api/overlay-configs/${configId}/usage`)
    if (usageRes.ok) {
      const usage = await usageRes.json()
      if (usage.count > 0) {
        const names = usage.presets.map((p: { name: string }) => p.name).join(', ')
        message = `This overlay is tied to these designs: ${names}. It will be removed from those designs.`
      }
    }
  } catch {
    // Usage check failed — fall back to the generic message rather than blocking delete
  }
  if (!await confirmDialog({ title: 'Delete this overlay?', message, confirmLabel: 'Delete', danger: true })) return
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/${configId}`, { method: 'DELETE' })
    if (res.ok) {
      await loadConfigs()
    } else {
      notifyError('Failed to delete overlay')
    }
  } catch (e) {
    console.error('Failed to delete overlay config:', e)
    notifyError('Failed to delete overlay')
  }
}

const handleFileSelect = (event: Event) => {
  const target = event.target as HTMLInputElement
  uploadFiles.value = Array.from(target.files || [])
  if (uploadFiles.value.length === 1 && !uploadFileName.value.trim()) uploadFileName.value = fileStem(uploadFiles.value[0]!)
}

const openUpload = () => {
  uploadFileName.value = ''
  uploadFiles.value = []
  showAssetUpload.value = true
}

// Uploads each file (one request each, as the server takes one), then opens
// Your images and highlights the new tiles. Returns how many failed.
const uploadImageFiles = async (files: File[], singleName?: string): Promise<number> => {
  const images = files.filter(f => /^image\/(png|jpe?g|webp)$/i.test(f.type) || /\.(png|jpe?g|webp)$/i.test(f.name))
  const skipped = files.length - images.length
  if (!images.length) {
    notifyError('Only PNG, JPG and WebP images can be uploaded.')
    return files.length
  }
  uploading.value = true
  const before = new Set(assets.value.map(a => a.id))
  const errors: string[] = []
  try {
    for (const file of images) {
      const name = (images.length === 1 && singleName?.trim()) || fileStem(file)
      try {
        const formData = new FormData()
        formData.append('name', name)
        formData.append('file', file)
        const res = await fetch(`${apiBase}/api/overlay-assets/upload`, { method: 'POST', body: formData })
        if (!res.ok) {
          const error = await res.json().catch(() => ({ detail: 'Unknown error' }))
          errors.push(`${file.name}: ${typeof error.detail === 'string' ? error.detail : 'upload failed'}`)
        }
      } catch (e) {
        console.error('Failed to upload image:', e)
        errors.push(`${file.name}: upload failed`)
      }
    }
    await loadAssets()
  } finally {
    uploading.value = false
  }
  setAssetsOpen(true)
  await nextTick()
  for (const a of assets.value) {
    if (before.has(a.id)) continue
    const el = document.querySelector<HTMLElement>(`.asset-item[data-asset-id="${CSS.escape(a.id)}"]`)
    if (el) flash(el)
  }
  if (errors.length || skipped) {
    const lines = [...errors]
    if (skipped) lines.push(`${skipped} file${skipped === 1 ? ' was' : 's were'} skipped: only PNG, JPG and WebP images can be uploaded.`)
    notifyError(lines.join('; '), 15000)
  }
  return errors.length + skipped
}

const uploadAsset = async () => {
  if (!uploadFiles.value.length) {
    notifyInfo('Pick one or more image files first')
    return
  }
  const failed = await uploadImageFiles(uploadFiles.value, uploadFileName.value)
  if (failed < uploadFiles.value.length) {
    showAssetUpload.value = false
    uploadFileName.value = ''
    uploadFiles.value = []
  }
}

// Drop image files on Your images to upload them. dragenter/dragleave fire for
// every child, so count them.
const draggingFiles = ref(false)
let dragDepth = 0
const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types || []).includes('Files')
const onImagesDragEnter = (e: DragEvent) => {
  if (!hasFiles(e)) return
  dragDepth++
  draggingFiles.value = true
}
const onImagesDragLeave = () => {
  if (!draggingFiles.value) return
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) draggingFiles.value = false
}
const onImagesDrop = (e: DragEvent) => {
  dragDepth = 0
  draggingFiles.value = false
  const files = Array.from(e.dataTransfer?.files || [])
  if (files.length && !uploading.value) void uploadImageFiles(files)
}

const rescanAssets = async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-assets/rescan`, { method: 'POST' })
    if (res.ok) {
      const data = await res.json()
      await loadAssets()
      if (data.added > 0) {
        notifySuccess(`Found ${data.added} new image${data.added > 1 ? 's' : ''}: ${data.names.join(', ')}`)
      } else {
        notifyInfo('No new images found: every file in config/assets/ is already in Your images.')
      }
    } else {
      notifyError('Failed to rescan assets folder')
    }
  } catch (e) {
    console.error('Failed to rescan assets:', e)
    notifyError('Failed to rescan assets folder')
  }
}

const deleteAsset = async (assetId: string) => {
  const asset = assets.value.find(a => a.id === assetId)
  const users = assetUsage.value.get(assetId) || []
  const what = asset ? `"${asset.name}"` : 'this image'
  const msg = users.length
    ? `It's used in ${users.length === 1 ? 'the overlay' : `${users.length} overlays`}: ${users.join(', ')}. Those layers will have no image until you pick another.`
    : 'No overlay uses it.'
  if (!await confirmDialog({ title: `Delete ${what}?`, message: msg, confirmLabel: 'Delete', danger: true })) return
  try {
    const res = await fetch(`${apiBase}/api/overlay-assets/${assetId}`, { method: 'DELETE' })
    if (res.ok) {
      await loadAssets()
    } else {
      notifyError('Failed to delete the image')
    }
  } catch (e) {
    console.error('Failed to delete asset:', e)
    notifyError('Failed to delete the image')
  }
}

const getAssetUrl = (asset: OverlayAsset) => `${apiBase}/api/overlay-assets/${asset.id}/file`
const getAssetUrlById = (assetId: string) => `${apiBase}/api/overlay-assets/${assetId}/file`

// --- Element management ---

const addElement = (type: string) => {
  if (!selectedConfig.value) return
  const defaults: Partial<OverlayElement> = {}

  if (type === 'video_badge') {
    defaults.metadata_field = 'video_resolution'
    defaults.badge_modes = {}
    defaults.badge_assets = {}
    defaults.badge_texts = {}
    defaults.badge_urls = {}
    defaults.font_size = 40
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
  } else if (type === 'audio_badge') {
    defaults.metadata_field = 'audio_codec'
    defaults.badge_modes = {}
    defaults.badge_assets = {}
    defaults.badge_texts = {}
    defaults.badge_urls = {}
    defaults.font_size = 30
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
  } else if (type === 'edition_badge') {
    defaults.metadata_field = 'edition'
    defaults.badge_modes = {}
    defaults.badge_assets = {}
    defaults.badge_texts = {}
    defaults.badge_urls = {}
    defaults.font_size = 30
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
  } else if (type === 'streaming_platform_badge') {
    defaults.metadata_field = 'streaming_platform'
    defaults.badge_modes = {}
    defaults.badge_assets = {}
    defaults.badge_texts = Object.fromEntries(STREAMING_PLATFORM_VALUES.map(v => [v, STREAMING_PLATFORM_LABELS[v] || v]))
    defaults.badge_urls = {}
    defaults.font_size = 30
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
  } else if (type === 'studio_badge') {
    defaults.metadata_field = 'studio'
    defaults.badge_modes = {}
    defaults.badge_assets = {}
    defaults.badge_texts = Object.fromEntries(STUDIO_VALUES.map(v => [v, STUDIO_LABELS[v] || v]))
    defaults.badge_urls = {}
    defaults.font_size = 30
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
  } else if (type === 'text_label') {
    defaults.font_size = 40
    defaults.font_color = '#FFFFFF'
    defaults.font_family = 'Arial'
    defaults.text = ''
  } else if (type === 'blur') {
    defaults.blur_amount = 20
  }

  selectedConfig.value.elements.push({
    type,
    position_x: 0.5,
    position_y: 0.5,
    ...defaults
  })
  showAddMenu.value = false
  elementFilter.value = ''
  const added = selectedConfig.value.elements[selectedConfig.value.elements.length - 1]
  if (added) revealElement(added)
}

// --------------------------------------------------------------------------
// Element list: collapsible cards, search, add menu, reorder
// --------------------------------------------------------------------------

const ADD_MENU = [
  { title: 'Badges that change with each movie', items: [
    { type: 'video_badge', label: 'Video', hint: 'Resolution or video codec' },
    { type: 'audio_badge', label: 'Audio', hint: 'Codec, channels or language' },
    { type: 'edition_badge', label: 'Edition', hint: "Director's Cut, IMAX..." },
    { type: 'streaming_platform_badge', label: 'Streaming', hint: 'Where it streams (TMDb)' },
    { type: 'studio_badge', label: 'Studio', hint: 'Studio or network logo' },
  ] },
  { title: 'Your own images and text', items: [
    { type: 'custom_image', label: 'Image', hint: 'One of your images, or a link' },
    { type: 'text_label', label: 'Text', hint: 'Any text, e.g. {audience_rating}' },
    { type: 'full_cover_image', label: 'Full-poster image', hint: 'A frame or border over the whole poster' },
    { type: 'blur', label: 'Blur', hint: 'Blurs the poster under the other layers' },
  ] },
]

// Video/audio/edition badges read the media file's details (resolution, codec,
// edition) from a library scan, so with no media server they never draw.
// Studio/streaming come from TMDb and still work.
const { serverless } = useServerless()
const MEDIA_INFO_TYPES = new Set(['video_badge', 'audio_badge', 'edition_badge', 'resolution_badge', 'codec_badge'])
const NEEDS_SERVER_TITLE = 'Uses the media file details from a library scan. With no media server connected, this layer is never drawn.'
const needsServerHere = (type: string) => serverless.value && MEDIA_INFO_TYPES.has(type)

const showAddMenu = ref(false)
const elementFilter = ref('')
const expandedEls = shallowRef(new Set<object>())
const elementIds = new WeakMap<object, number>()
let nextElementId = 1
const elementKey = (el: OverlayElement): number => {
  const raw = toRaw(el)
  let id = elementIds.get(raw)
  if (!id) { id = nextElementId++; elementIds.set(raw, id) }
  return id
}
const isExpanded = (el: OverlayElement) => expandedEls.value.has(toRaw(el))
const toggleExpanded = (el: OverlayElement) => {
  const next = new Set(expandedEls.value)
  const raw = toRaw(el)
  if (next.has(raw)) next.delete(raw)
  else next.add(raw)
  expandedEls.value = next
}
const setAllExpanded = (open: boolean) => {
  const els = filteredElements.value.map(f => toRaw(f.element))
  const next = new Set(expandedEls.value)
  for (const raw of els) {
    if (open) next.add(raw)
    else next.delete(raw)
  }
  expandedEls.value = next
}
const revealElement = (el: OverlayElement) => {
  const raw = toRaw(el)
  if (!expandedEls.value.has(raw)) expandedEls.value = new Set([...expandedEls.value, raw])
  nextTick(() => {
    document.querySelector(`[data-el-key="${elementKey(el)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  })
}

type ElementTab = 'look' | 'position' | 'when'
const elementTabs = ref<Record<number, ElementTab>>({})
const tabOf = (el: OverlayElement): ElementTab => elementTabs.value[elementKey(el)] || 'look'
const setTab = (el: OverlayElement, tab: ElementTab) => { elementTabs.value = { ...elementTabs.value, [elementKey(el)]: tab } }

const filteredElements = computed(() => {
  const els = selectedConfig.value?.elements || []
  const q = elementFilter.value.trim().toLowerCase()
  return els
    .map((element, idx) => ({ element, idx }))
    .filter(({ element }) => {
      if (!q) return true
      const hay = [element.name, elementTypeLabel(element.type), element.group, element.text, element.metadata_field]
        .filter(Boolean).join(' ').toLowerCase()
      return hay.includes(q)
    })
})

// Shown top-down in layer order: the first card is drawn last, i.e. on top.
const displayElements = computed(() => [...filteredElements.value].reverse())

// Badge types and the media field each one shows by default.
const BADGE_DEFAULT_FIELD: Record<string, string> = {
  video_badge: 'video_resolution', resolution_badge: 'video_resolution',
  audio_badge: 'audio_codec', codec_badge: 'audio_codec',
  edition_badge: 'edition', streaming_platform_badge: 'streaming_platform', studio_badge: 'studio',
}

/** Problems that make a layer show nothing (or not what was meant). Shown as a warning on its card. */
const usesCountdown = (el: OverlayElement): boolean => usesCountdownText(el.text)

const layerWarnings = (el: OverlayElement): string[] => {
  const out: string[] = []
  const cdWarn = countdownWarning(el.text, el.countdown_to, previewToday.value || localToday())
  if (cdWarn) out.push(cdWarn)
  if (BADGE_DEFAULT_FIELD[el.type]) {
    const keys = [...new Set([...Object.keys(el.badge_modes || {}), '__other__'])]
    const mode = (v: string) => getBadgeMode(el, v)
    if (keys.every(v => mode(v) === 'none')) out.push('Set to show nothing for every value, so it never appears.')
    const label = (v: string) => (v === '__other__' ? 'other values' : v.toUpperCase())
    const noImage = keys.filter(v => mode(v) === 'image' && !(el.badge_assets?.[v] || (v !== '__other__' && el.badge_assets?.['__other__'])))
    if (noImage.length) out.push(`No image picked for ${noImage.map(label).join(', ')}.`)
    const noUrl = keys.filter(v => mode(v) === 'url' && !(el.badge_urls?.[v] || (v !== '__other__' && el.badge_urls?.['__other__'])))
    if (noUrl.length) out.push(`No link entered for ${noUrl.map(label).join(', ')}.`)
  }
  if ((el.type === 'custom_image' || el.type === 'full_cover_image') && !el.asset_id && !el.url && !el.image_source) out.push('No image picked yet.')
  if (el.type === 'text_label' && !String(el.text || '').trim() && !el.box_only) out.push('No text entered yet.')
  if (el.box_only && !el.back_color && !(Number(el.back_line_width) > 0)) out.push('This box has no color or border, so it draws nothing.')
  if (!hasMaintainerr.value && ((el.conditions || []).some(c => MAINTAINERR_KEYS.has(String(c.field || '')))
    || textKeys(el).some(k => MAINTAINERR_KEYS.has(k)))) {
    out.push("Uses Maintainerr removal dates, but Maintainerr isn't set up (Settings → Overlay data), so this layer never shows.")
  }
  if (!hasSeerr.value && ((el.conditions || []).some(c => SEERR_KEYS.has(String(c.field || '')))
    || textKeys(el).some(k => SEERR_KEYS.has(k)) || el.image_source === 'seerr_avatar')) {
    out.push("Uses Seerr requests, but Seerr isn't set up (Settings → Overlay data), so this layer never shows.")
  }
  for (const c of el.conditions || []) {
    const field = String(c.field || '')
    if (!field) out.push('A "Show when" condition has no field picked.')
    else if (field.startsWith('_')) out.push('A "Show when" condition came from Kometa and can never match, so this layer never shows.')
    else if (!fieldDef(field)) out.push(`"Show when" uses "${field}", which Simposter doesn't know.`)
    else if (field === 'list' && !hasMdblistKey.value && (Array.isArray(c.value) ? c.value : [c.value]).some(v => String(v || '').includes('mdblist.com/'))) {
      out.push("Uses an MDBList list, but there's no MDBList API key (Settings → Overlay data), so this layer never shows.")
    }
    else if (!opDef(String(c.op || 'eq'))?.noValue) {
      const vals = Array.isArray(c.value) ? c.value : [c.value]
      if (!vals.some(v => v !== undefined && v !== null && String(v).trim() !== '')) out.push(`The "${fieldDef(field)?.label}" condition has no value.`)
    }
  }
  const names = new Set((selectedConfig.value?.elements || []).map(e => e.name).filter(Boolean))
  const missing = (el.suppress || []).filter(n => !names.has(n))
  if (missing.length) out.push(`Hides ${missing.map(n => `"${n}"`).join(', ')}, which no layer is called anymore.`)
  return out
}

/** What a layer's Look tab is for, shown at its top. */
/** Poster wording made right for a title card overlay ("Full-card image", "whole title card"). */
const cardWords = (t: string): string => selectedConfig.value?.shape === 'thumb'
  ? t.replace('Full-poster image', 'Full-image').replace(/whole poster/g, 'whole thumb art')
  : selectedConfig.value?.shape !== 'card' ? t
    : t.replace('Full-poster image', 'Full-card image').replace(/whole poster/g, 'whole title card')
/** What the overlay is drawn on, in words: "title card", "thumb art" or "poster". */
const shapeNoun = computed(() => selectedConfig.value?.shape === 'card' ? 'title card'
  : selectedConfig.value?.shape === 'thumb' ? 'thumb art' : 'poster')
// An image the shape of the whole card or poster (within 2%) is meant to cover it.
const isFullShaped = (w?: number, h?: number): boolean => {
  if (!w || !h) return false
  const wide = selectedConfig.value?.shape === 'card' || selectedConfig.value?.shape === 'thumb'
  const want = wide ? 2000 / 1125 : 2000 / 3000
  return Math.abs(w / h - want) / want < 0.02 && w >= (wide ? 960 : 500)
}
const assetById = (id?: string) => (id ? assets.value.find(a => a.id === id) : undefined)
const fullShapedAsset = (el: OverlayElement) => {
  const a = assetById(el.asset_id)
  return a && isFullShaped(a.width, a.height) ? a : undefined
}
/** Picking a full-size image for an Image layer makes it cover the whole card/poster. */
const pickImageAsset = (el: OverlayElement, id: string) => {
  el.asset_id = id || undefined
  if (el.type === 'custom_image' && el.placement !== 'kometa' && fullShapedAsset(el)) el.type = 'full_cover_image'
}
const TYPE_HELP: Record<string, string> = {
  video_badge: 'Changes with each movie. Pick a field, then choose what to show for each value (an image, text, or nothing).',
  resolution_badge: 'Changes with each movie. Choose what to show for each resolution.',
  audio_badge: 'Changes with each movie. Pick a field, then choose what to show for each value (an image, text, or nothing).',
  codec_badge: 'Changes with each movie. Choose what to show for each audio codec.',
  edition_badge: "Shows the movie's edition (Plex only), e.g. Director's Cut or IMAX.",
  streaming_platform_badge: 'Shows where the movie streams, looked up on TMDb for the region at the top.',
  studio_badge: 'Shows the studio or TV network logo.',
  custom_image: 'Always the same image. Use "Show when" to put it only on some posters.',
  text_label: 'Any text. Words in {curly braces} are filled in per movie, e.g. {audience_rating}.',
  full_cover_image: 'Stretched over the whole poster, e.g. a frame or border. Use a PNG with a see-through middle.',
  blur: 'Blurs the poster under the other layers of this overlay (Kometa blur). With several blur layers, the strongest one is used.',
}

const moveElement = (idx: number, dir: -1 | 1) => {
  const els = selectedConfig.value?.elements
  const to = idx + dir
  if (!els || to < 0 || to >= els.length) return
  const [el] = els.splice(idx, 1)
  if (el) els.splice(to, 0, el)
}

const duplicateElement = (idx: number) => {
  const els = selectedConfig.value?.elements
  const el = els?.[idx]
  if (!els || !el) return
  const copy: OverlayElement = JSON.parse(JSON.stringify(el))
  if (copy.name) copy.name = `${copy.name} copy`
  els.splice(idx + 1, 0, copy)
  const added = els[idx + 1]
  if (added) revealElement(added)
}

const removeElement = (index: number) => {
  if (!selectedConfig.value) return
  selectedConfig.value.elements.splice(index, 1)
}

const elementTypeLabel = (type: string): string => {
  const labels: Record<string, string> = {
    video_badge: 'Video Badge',
    audio_badge: 'Audio Badge',
    edition_badge: 'Edition Badge',
    streaming_platform_badge: 'Streaming Badge',
    studio_badge: 'Studio Badge',
    custom_image: 'Image',
    full_cover_image: 'Full-poster image',
    text_label: 'Text',
    blur: 'Blur',
    // Legacy types
    resolution_badge: 'Resolution Badge',
    codec_badge: 'Codec Badge',
    label_badge: 'Label Badge',
  }
  return labels[type] || type
}

const elementTypeColor = (type: string): string => {
  const colors: Record<string, string> = {
    video_badge: '#60a5fa',
    audio_badge: '#a78bfa',
    edition_badge: '#f59e0b',
    streaming_platform_badge: '#10b981',
    studio_badge: '#f97316',
    custom_image: '#34d399',
    full_cover_image: '#22d3ee',
    text_label: '#fbbf24',
    blur: '#94a3b8',
    // Legacy types
    resolution_badge: '#60a5fa',
    codec_badge: '#a78bfa',
    label_badge: '#f472b6',
  }
  return colors[type] || '#60a5fa'
}

// Badge mode/asset helpers
// Appends the '__other__' catch-all row to any badge value list
const withOther = (vals: string[]): string[] => [...vals, '__other__']

// Display label for badge value rows; '__other__' shows as "Other (unrecognized)"
const badgeValueLabel = (val: string, labels?: Record<string, string>): string => {
  if (val === '__other__') return 'Other (unrecognized)'
  return labels?.[val] || val.toUpperCase()
}

const getBadgeMode = (element: OverlayElement, value: string): string => {
  // Match canvas resolution: specific value → __other__ fallback → default 'text'
  if (value === '__other__') return element.badge_modes?.['__other__'] ?? 'text'
  return element.badge_modes?.[value] ?? element.badge_modes?.['__other__'] ?? 'text'
}

// Returns true if the value has ANY explicit setting (not just inheriting from __other__)
const hasExplicitOverride = (element: OverlayElement, val: string): boolean =>
  element.badge_modes?.[val] !== undefined ||
  element.badge_scales?.[val] != null ||
  element.badge_anchors?.[val] != null

const getExplicitOverrides = (element: OverlayElement, values: string[]): string[] =>
  values.filter(v => hasExplicitOverride(element, v))

const getAvailableForOverride = (element: OverlayElement, values: string[]): string[] =>
  values.filter(v => !hasExplicitOverride(element, v))

const addBadgeOverride = (element: OverlayElement, val: string) => {
  if (!val || val === '__other__') return
  if (!element.badge_modes) element.badge_modes = {}
  // Start from the current __other__ setting so the override looks right immediately
  element.badge_modes[val] = element.badge_modes?.['__other__'] || 'asset'
  const defScale = element.badge_scales?.['__other__']
  const defAnchor = element.badge_anchors?.['__other__']
  if (defScale != null) { if (!element.badge_scales) element.badge_scales = {}; element.badge_scales[val] = defScale }
  if (defAnchor) { if (!element.badge_anchors) element.badge_anchors = {}; element.badge_anchors[val] = defAnchor }
}

const removeBadgeOverride = (element: OverlayElement, val: string) => {
  if (element.badge_modes) delete element.badge_modes[val]
  if (element.badge_scales) delete element.badge_scales[val]
  if (element.badge_anchors) delete element.badge_anchors[val]
  if (element.badge_texts) delete element.badge_texts[val]
  if (element.badge_assets) delete element.badge_assets[val]
  if (element.badge_urls) delete element.badge_urls[val]
}

// Slug alias helpers — map TMDb slugs to canonical asset slugs
const pendingAliasFrom = ref('')
const pendingAliasTo = ref('')

const addSlugAlias = (element: OverlayElement, from: string, to: string) => {
  const f = from.trim().toLowerCase()
  const t = to.trim().toLowerCase()
  if (!f || !t) return
  if (!element.slug_aliases) element.slug_aliases = {}
  element.slug_aliases[f] = t
  pendingAliasFrom.value = ''
  pendingAliasTo.value = ''
}

const removeSlugAlias = (element: OverlayElement, from: string) => {
  if (element.slug_aliases) delete element.slug_aliases[from]
}

const setBadgeMode = (element: OverlayElement, value: string, mode: string) => {
  if (!element.badge_modes) element.badge_modes = {}
  element.badge_modes[value] = mode
  // Clear image-specific overrides when switching away from image/asset
  if (mode !== 'image') {
    if (element.badge_assets?.[value]) delete element.badge_assets[value]
    if (mode !== 'url' && mode !== 'asset') {
      if (element.badge_scales?.[value] != null) delete element.badge_scales[value]
      if (element.badge_anchors?.[value]) delete element.badge_anchors[value]
    }
  }
}

const getBadgeUrl = (element: OverlayElement, value: string): string => {
  return element.badge_urls?.[value] ?? ''
}

const setBadgeUrl = (element: OverlayElement, value: string, url: string) => {
  if (!element.badge_urls) element.badge_urls = {}
  if (url) {
    element.badge_urls[value] = url
  } else {
    delete element.badge_urls[value]
  }
}

const setBadgeAsset = (element: OverlayElement, value: string, assetId: string | undefined) => {
  if (!element.badge_assets) element.badge_assets = {}
  if (assetId) {
    element.badge_assets[value] = assetId
  } else {
    delete element.badge_assets[value]
  }
}

const getBadgeAsset = (element: OverlayElement, value: string): string | undefined => {
  return element.badge_assets?.[value]
}

const getBadgeText = (element: OverlayElement, value: string): string => {
  return element.badge_texts?.[value] ?? ''
}

const setBadgeText = (element: OverlayElement, value: string, text: string) => {
  if (!element.badge_texts) element.badge_texts = {}
  if (text) {
    element.badge_texts[value] = text
  } else {
    delete element.badge_texts[value]
  }
}

const getBadgeScale = (element: OverlayElement, value: string): number | undefined => {
  return element.badge_scales?.[value]
}
const setBadgeScale = (element: OverlayElement, value: string, v: string) => {
  if (!element.badge_scales) element.badge_scales = {}
  const n = parseFloat(v)
  if (!isNaN(n) && n > 0) {
    element.badge_scales[value] = n
  } else {
    delete element.badge_scales[value]
  }
}

const getBadgeAnchor = (element: OverlayElement, value: string): string => {
  return element.badge_anchors?.[value] ?? 'center'
}
const setBadgeAnchor = (element: OverlayElement, value: string, anchor: string) => {
  if (!element.badge_anchors) element.badge_anchors = {}
  element.badge_anchors[value] = anchor
}

const hasBadgeTextMode = (element: OverlayElement): boolean => {
  // Determine all possible values for this element's field
  const field = element.type === 'edition_badge'
    ? 'edition'
    : element.type === 'streaming_platform_badge'
    ? 'streaming_platform'
    : element.type === 'studio_badge'
    ? 'studio'
    : (element.metadata_field || 'video_resolution')
  const allValues = withOther(getValuesForField(field))
  // Return true if any value's effective mode is "text" (unset defaults to "text")
  return allValues.some(v => (element.badge_modes?.[v] ?? 'text') === 'text')
}

// --- Poster search ---

const backToLibraries = () => {
  previewSelectedLibrary.value = null
  movies.value = []
  moviesLoaded.value = false
  movieSearchTerm.value = ''
}

const openMovieSearch = async () => {
  backToLibraries()
  showMovieSearch.value = true
  await loadPreviewLibraries()
  if (tmdbMode.value) await setTmdbType(previewCard.value ? 'tv' : 'movie')
}

const selectLibrary = async (lib: {key: string, title: string, type: string, server?: string}) => {
  previewSelectedLibrary.value = lib
  movieSearchTerm.value = ''
  await loadMoviesForLibrary(lib)
}

interface ItemData { metadata: Record<string, string>; labels: string[]; file_paths: string[]; lists: string[] }

// Rating fields (MDBList), for conditions and {text} values.
const RATING_KEYS = new Set([
  ...FIELDS.filter(f => f.group === 'Ratings' && !ITEM_FACT_KEYS.has(f.value)).map(f => f.value),
  ...TEXT_VARIABLES.filter(v => v.group === 'Ratings' && !ITEM_FACT_KEYS.has(v.key)).map(v => v.key),
])
const TEXT_VAR_RE = /\{([A-Za-z0-9_.]+)[%#/]?\}/g
const textKeys = (el: OverlayElement): string[] => [...String(el.text || '').matchAll(TEXT_VAR_RE)].map(m => m[1] as string)

// v2.1.1: awards season fields (oscars_up_for, emmys_won...), filled by the server on a real item.
const AWARDS_SEASON_KEYS = new Set(AWARDS_SEASON.flatMap(([id]) => ['up_for', 'won', 'lost', 'days_to_ceremony', 'days_since_ceremony', 'ceremony_date', 'ceremony'].map(s => `${id}_${s}`)))
const ITEM_DATA_FIELDS = new Set(['days_since_added', 'added_date', 'release_date', 'days_since_release', 'show_status', 'next_air', 'next_air_date', 'days_to_next_air', 'network', ...ITEM_FACT_KEYS, ...AWARDS_SEASON_KEYS])
/** Before or after the ceremony, for the awards season example values. */
const previewAwardsPhase = ref<'before' | 'after'>('after')
const usesAwardsSeason = computed(() => (selectedConfig.value?.elements || []).some(el =>
  textKeys(el).some(k => AWARDS_SEASON_KEYS.has(k)) || (el.conditions || []).some(c => AWARDS_SEASON_KEYS.has(String(c.field || '').toLowerCase())))
  || (selectedConfig.value?.conditions || []).some(c => AWARDS_SEASON_KEYS.has(String(c.field || '').toLowerCase())))

/** What the current layers (saved or not) need from a real item, sent with the metadata request. */
const needsOf = (config: OverlayConfig | null) => {
  const els = config?.elements || []
  const ratings = els.some(el =>
    textKeys(el).some(k => RATING_KEYS.has(k)) || (el.conditions || []).some(c => RATING_KEYS.has(String(c.field || '').toLowerCase())))
    || (config?.conditions || []).some(c => RATING_KEYS.has(String(c.field || '').toLowerCase()))
  const types = [...new Set(els.map(e => e.type).filter(t => t === 'streaming_platform_badge' || t === 'studio_badge'))].sort()
  // Item data fields filled on request (date added, release date, show status).
  const used = new Set<string>()
  for (const c of [...els.flatMap(el => el.conditions || []), ...(config?.conditions || [])]) {
    const f = String(c.field || '').toLowerCase()
    if (ITEM_DATA_FIELDS.has(f)) used.add(f)
    // Per-country fields go as "content_rating@GB" / "streaming@US".
    if (REGIONAL_FIELDS.includes(f)) used.add(regionalKey(f, conditionRegion(c)))
  }
  for (const el of els) for (const k of textKeys(el)) if (ITEM_DATA_FIELDS.has(k)) used.add(k)
  // Title logo layers: the network and the streaming services for their country.
  for (const el of els) {
    if (el.image_source === 'network_logo' || el.image_source === 'streaming_network_logos') used.add('network')
    if (el.image_source === 'streaming_logo' || el.image_source === 'streaming_network_logos') used.add(regionalKey('streaming', String(el.streaming_region || 'US').toUpperCase()))
  }
  // Maintainerr: the removal date is enough (the {leaving} values are worked out from it here).
  const mtrUsed = [...els.flatMap(el => [...(el.conditions || []).map(c => String(c.field || '')), ...textKeys(el)]),
    ...(config?.conditions || []).map(c => String(c.field || ''))].filter(k => MAINTAINERR_KEYS.has(k))
  if (mtrUsed.length) used.add('removal_date')
  if (mtrUsed.includes('maintainerr_collection')) used.add('maintainerr_collection')
  // Seerr: the requesters and the request date.
  const srrUsed = [...els.flatMap(el => [...(el.conditions || []).map(c => String(c.field || '')), ...textKeys(el)]),
    ...(config?.conditions || []).map(c => String(c.field || ''))].some(k => SEERR_KEYS.has(k))
    || els.some(el => el.image_source === 'seerr_avatar')
  if (srrUsed) for (const k of SEERR_KEYS) used.add(k)
  // Awards season: also the count and ceremony, for the Awards line under the preview.
  for (const k of [...used]) {
    const id = AWARDS_SEASON_KEYS.has(k) ? AWARDS_SEASON.find(([a]) => k.startsWith(`${a}_`))?.[0] : undefined
    if (id) for (const x of ['up_for', 'won', 'ceremony']) used.add(`${id}_${x}`)
  }
  const lists = config ? referencedLists([...config.elements, { conditions: config.conditions || [] }]) : []
  return { ratings, lists, types, fields: [...used].sort() }
}
const itemNeeds = computed(() => needsOf(selectedConfig.value))
const itemNeedsKey = computed(() => JSON.stringify([itemNeeds.value, previewCard.value ? watchedRuleNames() : []]))

const loadItemData = async (ratingKey: string, mediaType: string, config: OverlayConfig | null = selectedConfig.value): Promise<ItemData | null> => {
  if (isTmdbKey(ratingKey)) return null // TMDb-sourced item: no media-server metadata to look up
  try {
    const params = new URLSearchParams({ rating_key: ratingKey })
    if (config?.id) params.set('config_id', config.id)
    params.set('media_type', mediaType)
    const needs = needsOf(config)
    if (needs.ratings) params.set('ratings', 'true')
    if (needs.lists.length) params.set('lists', needs.lists.join(','))
    if (needs.types.length) params.set('badge_types', needs.types.join(','))
    if (needs.fields.length) params.set('fields', needs.fields.join(','))
    // A title card: the picked episode's own data (its Maintainerr collections).
    // (Only for the previewed show itself: a compare tile of another show has other episodes.)
    if (previewCard.value && previewEpisodeKey.value && ratingKey === selectedMovie.value?.key) {
      params.set('episode_key', previewEpisodeKey.value)
      // v2.1.2: its numbers, so its air date and premiere/finale come from TMDb.
      const ep = previewEpisode.value
      if (ep) { params.set('episode_season', String(ep.season)); params.set('episode_number', String(ep.episode)) }
    }
    // The names the editor's "Watched by" rules use now, saved or not (v2.1.0-beta.11).
    const watchedNames = watchedRuleNames()
    if (previewCard.value && watchedNames.length) params.set('watched_names', watchedNames.join(', '))
    const res = await fetch(`${apiBase}/api/overlay-preview-metadata?${params}`)
    if (!res.ok) return null
    const data = await res.json()
    return { metadata: data.metadata || {}, labels: data.labels || [], file_paths: data.file_paths || [], lists: data.lists || [] }
  } catch (e) {
    console.error('Failed to fetch item metadata:', e)
    return null
  }
}

const posterUrlFor = (movie: SimpleMovie) =>
  movie.posterUrl || `${apiBase}/api/movie/${movie.key}/poster?raw=1`

const loadImage = (url: string) => new Promise<HTMLImageElement | null>(resolve => {
  const img = new Image()
  img.crossOrigin = 'anonymous'
  img.onload = () => resolve(img)
  img.onerror = () => resolve(null)
  img.src = url
})
const loadPosterImage = (movie: SimpleMovie) => loadImage(posterUrlFor(movie))
// A title card preview sits on the item's backdrop (the poster, cropped, if it has none).
const loadBackdropImage = (movie: SimpleMovie) => loadImage(`${apiBase}/api/backdrop/${encodeURIComponent(movie.key)}`)

const cardBgImage = ref<HTMLImageElement | null>(null)
let cardBgKey = ''
const episodeImageUrl = (server: string, itemId: string) =>
  `${apiBase}/api/overlay-preview/episode-image?server_id=${encodeURIComponent(server)}&item_id=${encodeURIComponent(itemId)}`
const loadCardBg = async () => {
  const movie = selectedMovie.value
  if (!movie) {
    cardBgImage.value = null
    cardBgKey = ''
    return
  }
  if (!previewWide.value) return
  const ep = previewCard.value ? previewEpisode.value : null
  const server = selectedItemLib.value?.server
  const want = `${movie.key}|${ep && server ? ep.key : ''}`
  if (cardBgKey === want) return
  cardBgKey = want
  cardBgImage.value = null
  // The episode's title card as the server has it, else the show's backdrop.
  let img = ep && server ? await loadImage(episodeImageUrl(server, ep.key)) : null
  if (cardBgKey !== want) return
  if (!img) img = await loadBackdropImage(movie)
  if (cardBgKey !== want) return
  cardBgImage.value = img
  nextTick(renderPreview)
}
/** Lists the picked show's episodes (title card overlays only) and picks the first one. */
const loadEpisodes = async () => {
  const movie = selectedMovie.value
  const lib = selectedItemLib.value
  if (!previewCard.value || !movie || isTmdbKey(movie.key) || lib?.type !== 'show' || !lib.server) {
    if (!movie) { previewEpisodes.value = []; previewEpisodeKey.value = ''; previewEpisodesNote.value = ''; episodesFor = '' }
    return
  }
  const want = `${lib.server}|${movie.key}`
  if (episodesFor === want) return
  episodesFor = want
  previewEpisodes.value = []
  previewEpisodeKey.value = ''
  previewEpisodesNote.value = ''
  previewEpisodesLoading.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-preview/episodes?server_id=${encodeURIComponent(lib.server)}&rating_key=${encodeURIComponent(movie.key)}`)
    if (episodesFor !== want) return
    const data = res.ok ? await res.json() : null
    const eps: PreviewEpisode[] = data?.episodes || []
    previewEpisodes.value = eps
    previewEpisodeKey.value = (eps.find(e => e.season > 0) || eps[0])?.key || ''
    if (!res.ok) previewEpisodesNote.value = "Couldn't list this show's episodes, so the show's backdrop is used."
    else if (!eps.length) previewEpisodesNote.value = 'This show has no episodes on the server yet.'
  } catch {
    if (episodesFor === want) previewEpisodesNote.value = "Couldn't list this show's episodes, so the show's backdrop is used."
  } finally {
    if (episodesFor === want) previewEpisodesLoading.value = false
  }
}
const mainBg = () => (previewWide.value && cardBgImage.value) || posterBgImage.value

// v2.1.1-beta.3: while Wikidata's first answer for an award is loading, ask
// again every 4 seconds (for up to 2 minutes) so the values show by themselves.
let awardsRetry: ReturnType<typeof setTimeout> | null = null
const fetchItemMetadata = async (ratingKey: string, tries = 0) => {
  if (awardsRetry) { clearTimeout(awardsRetry); awardsRetry = null }
  const d = await loadItemData(ratingKey, previewSelectedLibrary.value?.type === 'show' ? 'tv' : 'movie')
  if (!d) return
  if (tries && selectedMovie.value?.key !== ratingKey) return
  previewItemMetadata.value = d.metadata
  previewItemLabels.value = d.labels
  previewItemFilePaths.value = d.file_paths
  previewItemLists.value = d.lists
  if (tries) nextTick(renderPreview)
  if (String(d.metadata.awards_note || '').includes('still loading') && tries < 30) {
    awardsRetry = setTimeout(() => {
      awardsRetry = null
      if (previewMode.value === 'item' && selectedMovie.value?.key === ratingKey) fetchItemMetadata(ratingKey, tries + 1)
    }, 4000)
  }
}

const selectMovie = async (movie: SimpleMovie) => {
  showMovieSearch.value = false
  if (pickForCompare) {
    pickForCompare = false
    await addCompareItem(movie)
    return
  }
  selectedMovie.value = movie
  selectedItemLib.value = previewSelectedLibrary.value
  previewItemMetadata.value = {}
  previewItemLabels.value = []
  previewItemFilePaths.value = []
  previewItemLists.value = []
  posterLoading.value = true
  try {
    const url = posterUrlFor(movie)
    const img = new Image()
    img.crossOrigin = 'anonymous'
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('Failed to load poster'))
      img.src = url
    })
    posterBgImage.value = img
  } catch (e) {
    console.error('Failed to load poster:', e)
    posterBgImage.value = null
  } finally {
    posterLoading.value = false
  }
  if (switchToItemAfterPick) {
    switchToItemAfterPick = false
    previewMode.value = 'item'
  } else if (previewMode.value === 'item') {
    await fetchItemMetadata(movie.key)
  }
  renderPreview()
}

const clearPoster = () => {
  selectedMovie.value = null
  selectedItemLib.value = null
  previewMode.value = 'testing'
  posterBgImage.value = null
  previewItemMetadata.value = {}
  previewItemLabels.value = []
  previewItemFilePaths.value = []
  previewItemLists.value = []
  nextTick(renderPreview)
}

// Item mode uses only the picked item's real values (an empty value stays empty,
// it must not fall back to the Test-mode inputs).
const isItemMode = computed(() => previewMode.value === 'item' && !!selectedMovie.value)

// One preview canvas: what to draw on, and the values its layers are checked against.
type PreviewCtx = ReturnType<typeof buildContext>
interface Scene {
  key: string
  canvas: HTMLCanvasElement
  bg: HTMLImageElement | null
  value: (field: string) => string
  ctx: PreviewCtx
  meta: Record<string, string>
  visible: Set<number>
  /** Only the main preview shows hover outlines and can be dragged on. */
  interactive: boolean
  /** The list's preview: the overlay to draw (default: the one in the editor). */
  config?: OverlayConfig
}
const sceneVers: Record<string, number> = {}
const isStale = (scene: Scene, ver: number) => sceneVers[scene.key] !== ver

const getPreviewValue = (field: string): string => {
  if (isItemMode.value) return previewItemMetadata.value[field] || ''
  return previewMetadataValues[field]?.value || ''
}

// Elements whose rules hide them for the current values are left out of the
// preview, unless this is on (then they're drawn faintly so they can be edited).
const showHiddenInPreview = ref(false)
try { showHiddenInPreview.value = localStorage.getItem('simposter-overlay-show-hidden') === '1' } catch { /* ignore */ }
watch(showHiddenInPreview, v => {
  try { localStorage.setItem('simposter-overlay-show-hidden', v ? '1' : '0') } catch { /* ignore */ }
  nextTick(renderPreview)
})

/** Context from a real item's data. */
/** [server id, server type] for the example "Sending to" server. */
const previewServerValues = (): string[] => {
  const servers = settingsStore.savedMediaServers.value || []
  const id = previewMediaServer.value || servers[0]?.id || 'plex-1'
  const type = servers.find(s => s.id === id)?.type || id.split('-')[0] || 'plex'
  return [id, type]
}

/** The names "Watched by" rules use, for the Watched test value. */
const watchedRuleNames = (): string[] => {
  const out: string[] = []
  for (const c of [...(selectedConfig.value?.elements || []).flatMap(el => el.conditions || []), ...(selectedConfig.value?.conditions || [])]) {
    if (String(c.field || '').toLowerCase() !== 'watched_by') continue
    for (const v of Array.isArray(c.value) ? c.value : [c.value]) {
      for (const n of String(v ?? '').split(',').map(s => s.trim()).filter(Boolean)) if (!out.includes(n)) out.push(n)
    }
  }
  return out
}
/** What the server said about who watched the preview episode (A real show). */
const watchedSummary = computed(() => {
  const m = previewItemMetadata.value as Record<string, unknown>
  const seen = m.watched_by
  if (Array.isArray(seen)) return seen.length ? `Yes (${seen.join(', ')})` : `Not yet, by ${watchedRuleNames().join(' or ')}`
  if (m.watched_note) return `Can't tell: ${String(m.watched_note)}. Cards stay sharp.`
  return '—'
})
/** v2.1.1-beta.2: what Wikidata gave for the preview title, per award the overlay uses. */
const awardsSummary = computed(() => {
  const m = previewItemMetadata.value as Record<string, unknown>
  const used = new Set<string>()
  for (const el of selectedConfig.value?.elements || []) {
    for (const k of [...textKeys(el), ...(el.conditions || []).map(c => String(c.field || '').toLowerCase())]) {
      if (AWARDS_SEASON_KEYS.has(k)) used.add(AWARDS_SEASON.find(([id]) => k.startsWith(`${id}_`))?.[0] || '')
    }
  }
  const parts: string[] = []
  for (const [id, name] of AWARDS_SEASON) {
    if (!used.has(id)) continue
    const up = m[`${id}_up_for`]
    if (up === undefined || up === null) continue
    if (!Number(up)) { parts.push(`${name}: no nominations`); continue }
    const at = m[`${id}_ceremony`] ? ` (${String(m[`${id}_ceremony`])})` : ''
    if (m[`${id}_won`] !== undefined && m[`${id}_won`] !== null) parts.push(`${name}: won ${m[`${id}_won`]} of ${up}${at}`)
    else parts.push(`${name}: up for ${up}${at}`)
  }
  if (parts.length) return parts.join('; ')
  if (m.awards_note) return `Not known yet: ${String(m.awards_note)}`
  return '—'
})
const watchedValue = () => (previewWatched.value === 'yes' ? watchedRuleNames() : [])

const itemContext = (d: ItemData, mediaType: string, title?: string, episode: Record<string, string> = EXAMPLE_EPISODE) => buildContext({
  ...d.metadata, media_type: mediaType, media_server: previewServerValues(), labels: d.labels, file_paths: d.file_paths, lists: d.lists,
  // v2.1.0-beta.11: a real title card uses who has watched it on the server.
  // When the server can't say, it's unknown (null), as on a real render: the
  // rule fails and the card isn't blurred. The test value is never used here.
  watched_by: Array.isArray((d.metadata as Record<string, unknown>).watched_by)
    ? (d.metadata as Record<string, unknown>).watched_by : null,
  ...(title ? { movie_title: title } : {}),
  ...(previewToday.value ? { today: previewToday.value } : {}),
  ...(previewCard.value ? { ...episode, poster_level: 'episode' } : {}),
})

/** Context from the example values, with some fields swapped (used by compare tiles). */
const exampleContext = (overrides: Record<string, string> = {}, title?: string) => {
  const meta: Record<string, unknown> = {}
  for (const field of Object.keys(previewMetadataValues)) meta[field] = overrides[field] ?? previewMetadataValues[field]?.value ?? ''
  meta.labels = previewLabels.value.split(',').map(s => s.trim()).filter(Boolean)
  meta.file_paths = previewFilePath.value.trim() ? [previewFilePath.value.trim()] : []
  if (String(previewRating.value).trim() !== '') meta.audience_rating = Number(previewRating.value)
  if (String(previewCriticRating.value).trim() !== '') meta.critic_rating = Number(previewCriticRating.value)
  if (String(previewDaysAdded.value).trim() !== '') meta.days_since_added = Number(previewDaysAdded.value)
  if (previewShowStatus.value) meta.show_status = previewShowStatus.value
  meta.episode_flag = previewEpisodeFlag.value
  if (String(previewDaysSinceAir.value).trim() !== '') meta.days_since_air = Number(previewDaysSinceAir.value)
  // v2.1.1-beta.17: an example next episode for a continuing show.
  if (previewShowStatus.value === 'continuing' && meta.next_air === undefined) Object.assign(meta, { next_air: 'Friday', next_air_date: '2027-01-08', days_to_next_air: 3 })
  meta.media_server = previewServerValues()
  if (previewNetwork.value.trim()) meta.network = [previewNetwork.value.trim()]
  // Example content rating / streaming service, for every country a rule asks about.
  for (const c of [...(selectedConfig.value?.elements || []).flatMap(el => el.conditions || []), ...(selectedConfig.value?.conditions || [])]) {
    const f = String(c.field || '').toLowerCase()
    const region = conditionRegion(c)
    if (f === 'content_rating' && previewContentRating.value.trim()) {
      const r = previewContentRating.value.trim()
      meta[regionalKey(f, region)] = [r, `${region.toLowerCase()}/${r}`]
    } else if (f === 'streaming' && previewStreaming.value.trim()) {
      meta[regionalKey(f, region)] = previewStreaming.value.split(',').map(s => s.trim()).filter(Boolean)
    }
  }
  // A streaming logo layer uses the example streaming services for its country.
  for (const el of selectedConfig.value?.elements || []) {
    if ((el.image_source === 'streaming_logo' || el.image_source === 'streaming_network_logos') && previewStreaming.value.trim()) {
      meta[regionalKey('streaming', String(el.streaming_region || 'US').toUpperCase())] = previewStreaming.value.split(',').map(s => s.trim()).filter(Boolean)
    }
  }
  if (previewToday.value) meta.today = previewToday.value
  if (previewAddedDate.value) meta.added_date = previewAddedDate.value
  if (previewReleaseDate.value) meta.release_date = previewReleaseDate.value
  if (previewRemovalDate.value) meta.removal_date = previewRemovalDate.value
  if (previewMaintainerrCollection.value.trim()) meta.maintainerr_collection = [previewMaintainerrCollection.value.trim()]
  const requesters = previewRequestedBy.value.split(',').map(s => s.trim()).filter(Boolean)
  if (requesters.length) {
    meta.requested_by = requesters
    meta.requested_by_all = requesters.join(', ')
    meta.requested_date = previewAddedDate.value || '2026-11-02'
    meta.request_count = requesters.length
    if (String(previewDaysSinceRequest.value).trim() !== '') meta.days_since_request = Number(previewDaysSinceRequest.value)
    if (previewApprovedBy.value.trim()) meta.approved_by = previewApprovedBy.value.trim()
    if (previewSeerrStatus.value) meta.seerr_status = previewSeerrStatus.value
    meta.requested_4k = previewRequested4k.value
    const seasons = previewRequestedSeasons.value.trim()
    if (seasons) {
      meta.requested_seasons = seasons
      meta.requested_season_count = seasons.split(',').reduce((n, part) => {
        const m = part.trim().match(/^S(\d+)(?:\s*[–-]\s*S?(\d+))?$/i)
        return n + (m ? (m[2] ? Math.max(1, Number(m[2]) - Number(m[1]) + 1) : 1) : part.trim() ? 1 : 0)
      }, 0)
    }
    if (previewPosterLevel.value === 'season') meta.season_requested = previewSeasonRequested.value
  }
  meta.poster_level = previewPosterLevel.value
  if (previewCard.value) Object.assign(meta, episodeValues.value)
  else if (previewPosterLevel.value === 'season') meta.season_number = EXAMPLE_EPISODE.season_number
  meta.lists = [...previewOnLists.value]
  if (title) meta.movie_title = title
  meta.watched_by = watchedValue()
  // Rotten Tomatoes test scores (fresh/rotten and upright/spilled follow them).
  if (String(previewRtCritic.value).trim() !== '') meta.rt_critic = Number(previewRtCritic.value)
  if (String(previewRtAudience.value).trim() !== '') meta.rt_audience = Number(previewRtAudience.value)
  // Item facts (IMDb, runtime, aspect ratio, subtitles, awards...) use example values.
  for (const [k, v] of Object.entries(ITEM_FACT_EXAMPLES)) if (meta[k] === undefined) meta[k] = v
  for (const [k, v] of Object.entries(awardsSeasonExamples(previewAwardsPhase.value))) if (meta[k] === undefined) meta[k] = v
  // Ratings without a test box (IMDb, Rotten Tomatoes, ...) use the list's example values.
  for (const v of TEXT_VARIABLES) {
    if (v.group === 'Ratings' && meta[v.key] === undefined) meta[v.key] = Number(v.example)
  }
  return buildContext(meta)
}

// Data the preview evaluates element conditions against (same rules as the backend).
const previewContext = computed(() => {
  if (isItemMode.value) {
    const meta: Record<string, string> = {}
    for (const field of Object.keys(previewMetadataValues)) meta[field] = getPreviewValue(field)
    return itemContext(
      { metadata: { ...meta, ...previewItemMetadata.value }, labels: previewItemLabels.value, file_paths: previewItemFilePaths.value, lists: previewItemLists.value },
      previewSelectedLibrary.value?.type === 'show' ? 'tv' : 'movie',
      selectedMovie.value?.title,
      episodeValues.value,
    )
  }
  return exampleContext({}, selectedMovie.value?.title)
})

const configLists = computed(() => selectedConfig.value
  ? referencedLists([...selectedConfig.value.elements, { conditions: selectedConfig.value.conditions || [] }])
  : [])
const togglePreviewList = (url: string) => {
  const next = new Set(previewOnLists.value)
  if (next.has(url)) next.delete(url)
  else next.add(url)
  previewOnLists.value = next
}
const listShortName = (url: string) => listDisplayName(url)
// List names for rule summaries and the test-mode list checkboxes.
useListSources().load()

/** Do the overlay's own conditions match this preview? */
const overlayPasses = (ctx: PreviewCtx) => (selectedConfig.value?.conditions || []).every(c => checkCondition(c, ctx))
/** Layers drawn for a preview: none when the overlay's own conditions fail. */
const selectVisible = (ctx: PreviewCtx) =>
  selectedConfig.value && overlayPasses(ctx) ? selectElementIndices(selectedConfig.value.elements, ctx) : new Set<number>()
const visibleElements = computed(() => selectVisible(previewContext.value))
const overlayMatchesPreview = computed(() => overlayPasses(previewContext.value))

const hasAnyRules = computed(() =>
  (selectedConfig.value?.elements || []).some(e => e.conditions?.length || e.group || e.suppress?.length || e.placement === 'kometa')
)

// Preview-space boxes of Kometa-placed elements (for hit testing and dragging).
const kometaBoxes = new Map<number, { x: number; y: number; w: number; h: number }>()
// Fonts on the Simposter server (uploaded, bundled or Kometa's) are loaded into
// the page so the preview draws text with the same font as the render.
const BROWSER_FONTS = new Set(['arial', 'helvetica', 'times new roman', 'georgia', 'verdana', 'courier new', 'impact'])
const serverFonts = new Map<string, 'loading' | 'ok' | 'none'>()
const fontFaceName = (family: string) => `sp-font-${family.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
/** CSS font string for a text layer; starts loading a server font the first time. */
const previewFont = (family: string | undefined, size: number, weight: string | number) => {
  const fam = (family || 'Arial').trim()
  const key = fam.toLowerCase()
  if (!BROWSER_FONTS.has(key)) {
    const state = serverFonts.get(key)
    // A server font file is one weight; asking for bold would make the browser fake it.
    if (state === 'ok') return `${size}px "${fontFaceName(fam)}", sans-serif`
    if (!state) {
      serverFonts.set(key, 'loading')
      const face = new FontFace(fontFaceName(fam), `url(${apiBase}/api/fonts/file?name=${encodeURIComponent(fam)})`)
      face.load()
        .then(f => { document.fonts.add(f); serverFonts.set(key, 'ok'); renderPreview() })
        .catch(() => serverFonts.set(key, 'none'))
    }
  }
  const bold = ['bold', '700', '800', '900'].includes(String(weight).toLowerCase())
  return `${bold ? 'bold ' : ''}${size}px "${fam}", sans-serif`
}

const isKometaPlaced = (el: OverlayElement) =>
  el.placement === 'kometa' && (el.type === 'text_label' || el.type === 'custom_image')
let dragGrab = { dx: 0, dy: 0 }

// --- Canvas drag ---

const getCanvasMousePos = (e: MouseEvent): { x: number; y: number } | null => {
  const canvas = previewCanvas.value
  if (!canvas) return null
  const rect = canvas.getBoundingClientRect()
  return {
    x: (e.clientX - rect.left) / rect.width,
    y: (e.clientY - rect.top) / rect.height
  }
}

const hitTestElement = (normX: number, normY: number): number | null => {
  if (!selectedConfig.value) return null
  const px = normX * PREVIEW_W.value, py = normY * PREVIEW_H.value
  for (let i = selectedConfig.value.elements.length - 1; i >= 0; i--) {
    const b = kometaBoxes.get(i)
    if (b && px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h) return i
  }
  const hitRadius = 25 / PREVIEW_W.value // ~25px radius in canvas space
  // Iterate in reverse so topmost element (last drawn) is hit first
  for (let i = selectedConfig.value.elements.length - 1; i >= 0; i--) {
    const el = selectedConfig.value.elements[i]
    if (!el || isKometaPlaced(el)) continue
    const dx = normX - el.position_x
    const dy = normY - el.position_y
    if (Math.sqrt(dx * dx + dy * dy) < hitRadius) return i
  }
  return null
}

const startDrag = (idx: number, pos: { x: number; y: number }) => {
  draggingIdx.value = idx
  hoveredElementIdx.value = idx
  const grabbed = selectedConfig.value?.elements[idx]
  if (grabbed) { setTab(grabbed, 'position'); revealElement(grabbed) }
  const b = kometaBoxes.get(idx)
  dragGrab = b ? { dx: pos.x * PREVIEW_W.value - b.x, dy: pos.y * PREVIEW_H.value - b.y } : { dx: 0, dy: 0 }
}

const moveDragged = (pos: { x: number; y: number }) => {
  if (draggingIdx.value === null || !selectedConfig.value) return
  const el = selectedConfig.value.elements[draggingIdx.value]
  if (!el) return
  const b = kometaBoxes.get(draggingIdx.value)
  if (isKometaPlaced(el) && b) {
    const nx = pos.x * PREVIEW_W.value - dragGrab.dx
    const ny = pos.y * PREVIEW_H.value - dragGrab.dy
    const o = offsetsFromBox(el, PREVIEW_W.value, PREVIEW_H.value, b.w, b.h, nx, ny)
    el.horizontal_offset = o.horizontal_offset
    el.vertical_offset = o.vertical_offset
    return
  }
  el.position_x = Math.round(Math.max(0, Math.min(1, pos.x)) * 1000) / 1000
  el.position_y = Math.round(Math.max(0, Math.min(1, pos.y)) * 1000) / 1000
}

const onCanvasMouseDown = (e: MouseEvent) => {
  if (!dragEnabled.value || !selectedConfig.value) return
  const pos = getCanvasMousePos(e)
  if (!pos) return
  const idx = hitTestElement(pos.x, pos.y)
  if (idx !== null) {
    startDrag(idx, pos)
    e.preventDefault()
  }
}

const onCanvasMouseMove = (e: MouseEvent) => {
  if (!dragEnabled.value || !selectedConfig.value) return

  const pos = getCanvasMousePos(e)
  if (!pos) return

  if (draggingIdx.value !== null) {
    moveDragged(pos)
    e.preventDefault()
  } else {
    // Hover feedback
    const idx = hitTestElement(pos.x, pos.y)
    hoveredElementIdx.value = idx
  }
}

const endDrag = () => {
  if (draggingIdx.value === null) return
  draggingIdx.value = null
  nextTick(renderPreview)
}
const onCanvasMouseUp = () => endDrag()

// Touch support
const getTouchPos = (e: TouchEvent): { x: number; y: number } | null => {
  const canvas = previewCanvas.value
  if (!canvas || !e.touches.length) return null
  const rect = canvas.getBoundingClientRect()
  const touch = e.touches[0]
  if (!touch) return null
  return {
    x: (touch.clientX - rect.left) / rect.width,
    y: (touch.clientY - rect.top) / rect.height
  }
}

const onCanvasTouchStart = (e: TouchEvent) => {
  if (!dragEnabled.value || !selectedConfig.value) return
  const pos = getTouchPos(e)
  if (!pos) return
  const idx = hitTestElement(pos.x, pos.y)
  if (idx !== null) {
    startDrag(idx, pos)
    e.preventDefault()
  }
}

const onCanvasTouchMove = (e: TouchEvent) => {
  if (!dragEnabled.value || draggingIdx.value === null || !selectedConfig.value) return
  const pos = getTouchPos(e)
  if (!pos) return
  moveDragged(pos)
  e.preventDefault()
}

const onCanvasTouchEnd = () => endDrag()

// --- Preview canvas rendering ---

const loadAssetImage = (assetId: string): Promise<HTMLImageElement> => {
  return new Promise((resolve, reject) => {
    if (assetImageCache.value[assetId]) {
      resolve(assetImageCache.value[assetId])
      return
    }
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      assetImageCache.value[assetId] = img
      resolve(img)
    }
    img.onerror = reject
    img.src = getAssetUrlById(assetId)
  })
}

/** The first Seerr requester's avatar. A real item loads it from Seerr (via the
 *  server); example values, or a requester without one, get a placeholder
 *  circle with their initial so the layer can still be placed. */
const avatarImageCache: Record<string, HTMLImageElement> = {}
const placeholderAvatar = (name: string, round: boolean): Promise<HTMLImageElement> => {
  const c = document.createElement('canvas')
  c.width = c.height = 150
  const g = c.getContext('2d') as CanvasRenderingContext2D
  g.fillStyle = '#6366f1'
  if (round) { g.beginPath(); g.arc(75, 75, 75, 0, Math.PI * 2); g.fill() } else g.fillRect(0, 0, 150, 150)
  g.fillStyle = '#ffffff'
  g.font = '700 72px Arial'
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.fillText((name.trim()[0] || '?').toUpperCase(), 75, 80)
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = c.toDataURL('image/png')
  })
}
const loadAvatarImage = async (el: OverlayElement, sceneCtx: Record<string, unknown>): Promise<HTMLImageElement | null> => {
  const who = sceneCtx.requested_by
  const name = String((Array.isArray(who) ? who[0] : who) ?? '').trim()
  if (!name) return null
  const round = el.avatar_round !== false
  const key = `${isItemMode.value ? 'item' : 'example'}|${name}|${round}`
  if (avatarImageCache[key]) return avatarImageCache[key]
  let img: HTMLImageElement | null = null
  if (isItemMode.value) {
    img = await new Promise<HTMLImageElement | null>(resolve => {
      const i = new Image()
      i.onload = () => resolve(i)
      i.onerror = () => resolve(null)
      i.src = `${apiBase}/api/seerr/avatar?name=${encodeURIComponent(name)}&round=${round}`
    })
  }
  img = img || await placeholderAvatar(name, round)
  avatarImageCache[key] = img
  return img
}

/** v2.1.1-beta.8: the logo(s) a title logo layer draws, rendered by the server
 * from the scene's network and streaming values (null: no logo). */
const titleLogoCache: Record<string, HTMLImageElement | null> = {}
const loadTitleLogo = async (el: OverlayElement, sceneCtx: Record<string, unknown>): Promise<HTMLImageElement | null> => {
  const region = String(el.streaming_region || 'US').toUpperCase()
  const first = (v: unknown, skipIds = false) => (Array.isArray(v) ? v : [v]).map(x => String(x ?? '').trim()).find(x => x && !(skipIds && /^\d+$/.test(x))) || ''
  const params = new URLSearchParams({ source: String(el.image_source), region })
  const network = first(sceneCtx.network)
  const streaming = first(sceneCtx[regionalKey('streaming', region)], true)
  if (network) params.set('network', network)
  if (streaming) params.set('streaming', streaming)
  if (!network && !streaming) return null
  for (const k of ['logo_width', 'logo_height', 'logo_gap'] as const) if (el[k]) params.set(k, String(el[k]))
  if (el.logo_shadow) params.set('logo_shadow', 'true')
  if (el.logo_fit === 'even') params.set('logo_fit', 'even')
  const url = `${apiBase}/api/title-logo?${params}`
  if (url in titleLogoCache) return titleLogoCache[url] ?? null
  const img = await new Promise<HTMLImageElement | null>(resolve => {
    const i = new Image()
    i.onload = () => resolve(i)
    i.onerror = () => resolve(null)
    i.src = url
  })
  titleLogoCache[url] = img
  return img
}

const loadUrlImage = (url: string): Promise<HTMLImageElement> => {
  const proxyUrl = `${apiBase}/api/proxy-image?url=${encodeURIComponent(url)}`
  return new Promise((resolve, reject) => {
    if (urlImageCache.value[proxyUrl]) {
      resolve(urlImageCache.value[proxyUrl])
      return
    }
    const img = new Image()
    img.onload = () => {
      urlImageCache.value[proxyUrl] = img
      resolve(img)
    }
    img.onerror = reject
    img.src = proxyUrl
  })
}

// For URLs already served by this app's own backend (e.g. /api/asset-image) — load directly,
// no CORS-relay proxy needed. Routing a same-origin URL through /api/proxy-image makes it fetch
// itself over the LAN, which the proxy's SSRF guard correctly refuses.
const loadDirectImage = (url: string): Promise<HTMLImageElement> => {
  return new Promise((resolve, reject) => {
    if (urlImageCache.value[url]) {
      resolve(urlImageCache.value[url])
      return
    }
    const img = new Image()
    img.onload = () => {
      urlImageCache.value[url] = img
      resolve(img)
    }
    img.onerror = reject
    img.src = url
  })
}

// Normalize known URL patterns: GitHub blob viewer → raw CDN, strip ?raw suffix
const normalizeBadgeUrl = (url: string): string => {
  if (!url) return url
  const ghBlob = url.match(/^https?:\/\/github\.com\/([^/]+\/[^/]+)\/blob\/([^?#]+)/)
  if (ghBlob) return `https://raw.githubusercontent.com/${ghBlob[1]}/${ghBlob[2]}`
  return url.replace(/\?raw(=true)?$/i, '')
}

const prefetchBadgeUrl = (url: string) => {
  if (!url || !url.startsWith('http')) return
  loadUrlImage(url)
    .then(() => nextTick(renderPreview))
    .catch(() => {})
}

// Each canvas has its own render version (sceneVers): async renders check it after
// every image-load await, and a stale render aborts instead of overwriting a newer one.
const renderPreview = () => {
  if (!showEditor.value) { renderListPreview(); return }
  if (!selectedConfig.value) return
  const canvas = previewCanvas.value
  if (canvas) {
    renderScene({
      key: 'main', canvas, bg: mainBg(), value: getPreviewValue, ctx: previewContext.value,
      meta: previewItemMetadata.value, visible: visibleElements.value, interactive: true,
    })
  }
  // Compare posters aren't redrawn on every drag move, only when the drag ends.
  if (showCompare.value && draggingIdx.value === null) {
    for (const tile of compareTiles.value) {
      const c = compareCanvases.get(tile.id)
      if (c) renderScene(tileScene(tile, c))
    }
  }
}

const renderScene = async (scene: Scene) => {
  const ver = (sceneVers[scene.key] = (sceneVers[scene.key] || 0) + 1)
  const canvas = scene.canvas
  const config = scene.config || selectedConfig.value
  if (!config) return

  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const dpr = window.devicePixelRatio || 1
  canvas.width = PREVIEW_W.value * dpr
  canvas.height = PREVIEW_H.value * dpr
  ctx.scale(dpr, dpr)

  // Background: poster image or gradient
  if (scene.bg) {
    const img = scene.bg
    // Cover-fill the canvas maintaining aspect ratio
    const imgAspect = img.width / img.height
    const canvasAspect = PREVIEW_W.value / PREVIEW_H.value
    let sx = 0, sy = 0, sw = img.width, sh = img.height
    if (imgAspect > canvasAspect) {
      sw = img.height * canvasAspect
      sx = (img.width - sw) / 2
    } else {
      sh = img.width / canvasAspect
      sy = (img.height - sh) / 2
    }
    ctx.drawImage(img, sx, sy, sw, sh, 0, 0, PREVIEW_W.value, PREVIEW_H.value)
  } else {
    const bgGrad = ctx.createLinearGradient(0, 0, 0, PREVIEW_H.value)
    bgGrad.addColorStop(0, '#1a1a2e')
    bgGrad.addColorStop(0.5, '#16162a')
    bgGrad.addColorStop(1, '#0f0f1a')
    ctx.fillStyle = bgGrad
    ctx.fillRect(0, 0, PREVIEW_W.value, PREVIEW_H.value)
  }

  // Kometa blur: blur what's drawn so far, like the backend does before the layers.
  const blurPx = blurAmount(config.elements, scene.visible) * Math.min(PREVIEW_W.value / KOMETA_W, PREVIEW_H.value / KOMETA_H)
  if (blurPx > 0) {
    // The canvas blur fades to see-through at the edges, which left the sharp
    // image showing round the sides. The backend's blur repeats the edge
    // pixels, so do the same: pad with the edge pixels, blur, crop back.
    const W = ctx.canvas.width
    const H = ctx.canvas.height
    const r = blurPx * (W / PREVIEW_W.value)
    const p = Math.ceil(r * 3) + 1
    const padded = document.createElement('canvas')
    padded.width = W + 2 * p
    padded.height = H + 2 * p
    const pc = padded.getContext('2d')
    const blurred = document.createElement('canvas')
    blurred.width = padded.width
    blurred.height = padded.height
    const bc = blurred.getContext('2d')
    if (pc && bc) {
      const src = ctx.canvas
      pc.drawImage(src, p, p)
      pc.drawImage(src, 0, 0, W, 1, p, 0, W, p)              // top
      pc.drawImage(src, 0, H - 1, W, 1, p, H + p, W, p)      // bottom
      pc.drawImage(src, 0, 0, 1, H, 0, p, p, H)              // left
      pc.drawImage(src, W - 1, 0, 1, H, W + p, p, p, H)      // right
      pc.drawImage(src, 0, 0, 1, 1, 0, 0, p, p)              // corners
      pc.drawImage(src, W - 1, 0, 1, 1, W + p, 0, p, p)
      pc.drawImage(src, 0, H - 1, 1, 1, 0, H + p, p, p)
      pc.drawImage(src, W - 1, H - 1, 1, 1, W + p, H + p, p, p)
      bc.filter = `blur(${r}px)`
      bc.drawImage(padded, 0, 0)
      ctx.save()
      ctx.setTransform(1, 0, 0, 1, 0, 0)
      ctx.clearRect(0, 0, W, H)
      ctx.drawImage(blurred, p, p, W, H, 0, 0, W, H)
      ctx.restore()
    }
  }

  // Poster border
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)'
  ctx.lineWidth = 1
  ctx.strokeRect(0.5, 0.5, PREVIEW_W.value - 1, PREVIEW_H.value - 1)

  // Grid guides (only without poster bg)
  if (!scene.bg) {
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.06)'
    ctx.setLineDash([4, 4])
    ctx.beginPath()
    ctx.moveTo(PREVIEW_W.value / 2, 0)
    ctx.lineTo(PREVIEW_W.value / 2, PREVIEW_H.value)
    ctx.moveTo(0, PREVIEW_H.value / 2)
    ctx.lineTo(PREVIEW_W.value, PREVIEW_H.value / 2)
    ctx.stroke()
    ctx.setLineDash([])

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.03)'
    for (let i = 1; i < 4; i++) {
      ctx.beginPath()
      ctx.moveTo(PREVIEW_W.value * (i / 4), 0)
      ctx.lineTo(PREVIEW_W.value * (i / 4), PREVIEW_H.value)
      ctx.moveTo(0, PREVIEW_H.value * (i / 4))
      ctx.lineTo(PREVIEW_W.value, PREVIEW_H.value * (i / 4))
      ctx.stroke()
    }
  }

  // Render each element. Elements whose rules hide them for this item are drawn
  // faint so they can still be found and edited.
  if (scene.interactive) kometaBoxes.clear()
  const visible = scene.visible
  const queued = queuePlacements(config.elements, visible)
  // v2.1.2: stacks. Measure each layer, then place them one after another.
  // On the main preview, layers this item skips go after the shown ones (drawn
  // faint with "Show skipped layers"), so they can still be found.
  const els = config.elements
  const stackPos = new Map<number, { x: number; y: number } | null>()
  const shownStacks = queueMembers(els, visible)
  const everyStack = scene.interactive ? queueMembers(els, new Set(els.map((_, i) => i))) : shownStacks
  for (const [name, all] of everyStack) {
    const stack = els[all[0]!]?.queue_stack
    if (!stack) continue
    const shown = shownStacks.get(name) || []
    const order = [...shown, ...all.filter(i => !shown.includes(i))]
    const limit = Number(stack.max) || 0
    const sizes: Array<{ w: number; h: number } | null> = []
    let count = 0
    for (const i of order) {
      const isShown = visible.has(i)
      let size: { w: number; h: number } | null = null
      if (!isShown || !limit || count < limit) {
        size = (await renderKometaPreview(ctx, { ...els[i]!, placement: 'kometa' }, -1, false, ver, scene, { measure: true })) || null
        if (isStale(scene, ver)) return
        if (size && isShown) count++
      }
      sizes.push(size)
    }
    stackLayout(stack, sizes, PREVIEW_W.value, PREVIEW_H.value).forEach((p, k) => stackPos.set(order[k]!, p))
  }
  for (let idx = 0; idx < config.elements.length; idx++) {
    if (isStale(scene, ver)) return  // A newer render has started; abort this stale one
    const raw = config.elements[idx]
    if (!raw || raw.type === 'blur') continue
    // A queued layer takes its queue's position; past the last position it isn't drawn.
    const slot = queued.get(idx)
    if (queued.has(idx) && slot === null) continue
    // A stacked layer goes where the stack put it (nowhere: past "Show at most", or nothing to draw).
    if (stackPos.has(idx) && !stackPos.get(idx)) continue
    const at = stackPos.get(idx) || undefined
    const el: OverlayElement = slot ? { ...raw, ...slot, placement: 'kometa' } : at ? { ...raw, placement: 'kometa' } : raw
    const x = el.position_x * PREVIEW_W.value
    const y = el.position_y * PREVIEW_H.value
    const isHovered = scene.interactive && (hoveredElementIdx.value === idx || draggingIdx.value === idx)

    ctx.save()
    if (!visible.has(idx)) {
      // Compare tiles always leave skipped layers out: they show the real result.
      if (!scene.interactive || (!showHiddenInPreview.value && !isHovered)) { ctx.restore(); continue }
      ctx.globalAlpha = isHovered ? 0.5 : 0.2
    }
    // Layer numbers are only drawn on the main preview (-1 = don't draw).
    const drawIdx = scene.interactive ? idx : -1
    if (isKometaPlaced(el)) await renderKometaPreview(ctx, el, drawIdx, isHovered, ver, scene, at ? { at } : undefined)
    else await renderPreviewElement(ctx, el, x, y, drawIdx, isHovered, ver, scene)
    if ((slot || at) && scene.interactive) kometaBoxes.delete(idx)  // its position comes from the queue: not draggable
    ctx.restore()
  }
}

// Kometa-placed element: same layout math as backend/overlay_engine.py, scaled
// from Kometa's 1000x1500 space to the preview canvas.
const renderKometaPreview = async (
  ctx: CanvasRenderingContext2D, el: OverlayElement, idx: number, isHovered: boolean, ver: number, scene: Scene,
  // v2.1.2: measure: only work out the box size (stacks); at: the box's corner, set by its stack.
  opts?: { measure?: boolean; at?: { x: number; y: number } },
): Promise<{ w: number; h: number } | null> => {
  const s = Math.min(PREVIEW_W.value / KOMETA_W, PREVIEW_H.value / KOMETA_H)
  let cw = 0, ch = 0
  let drawContent: ((cx: number, cy: number) => void) | null = null

  if (el.box_only) {
    // Kometa "backdrop": only the box; a missing size fills the canvas.
    cw = 0
    ch = 0
  } else if (el.type === 'text_label') {
    const filled = fillText(el.text || '', scene.ctx, el)
    const text = filled ?? (el.text || 'Text')
    const size = Math.max(4, (el.font_size || 40) * s)
    const stroke = (el.stroke_width || 0) * s
    const font = previewFont(el.font_family, size, el.font_weight || '700')
    ctx.font = font
    const m = ctx.measureText(text)
    const asc = m.actualBoundingBoxAscent || size * 0.8
    const desc = m.actualBoundingBoxDescent || size * 0.2
    const tw = m.width + stroke * 2
    const th = asc + desc + stroke * 2
    cw = tw
    ch = th
    const missing = filled === null
    // A stack leaves out a layer with a missing value, as the render does.
    if (missing && opts?.measure) return null
    // Image next to the text (Kometa text addon), laid out like the backend.
    let addon: HTMLImageElement | null = null
    if (el.image_source === 'seerr_avatar') {
      addon = await loadAvatarImage(el, scene.ctx as Record<string, unknown>)
      if (isStale(scene, ver)) return null
    } else if (isLogoSource(el)) {
      addon = await loadTitleLogo(el, scene.ctx as Record<string, unknown>)
      if (isStale(scene, ver)) return null
      if (!addon) return null // no logo: the layer isn't drawn
    } else if (el.asset_id || el.url) {
      try {
        addon = el.asset_id ? await loadAssetImage(el.asset_id) : await loadUrlImage(el.url as string)
      } catch { addon = null }
      if (isStale(scene, ver)) return null
    }
    let textX = 0, textY = 0, addX = 0, addY = 0, iw = 0, ih = 0
    if (addon) {
      const am = (el.addon_scale || 1) * s
      iw = addon.width * am
      ih = addon.height * am
      const off = (el.addon_offset || 0) * s
      const pos = (el.addon_position || 'left').toLowerCase()
      const align = (el.addon_align || 'center').toLowerCase()
      // Same as the backend's _addon_cross(): centered unless start/end.
      const cross = (total: number, size: number) => align === 'start' ? 0 : align === 'end' ? total - size : (total - size) / 2
      if (pos === 'left' || pos === 'right') {
        cw = tw + iw + off
        ch = Math.max(th, ih)
        textY = cross(ch, th)
        addY = cross(ch, ih)
        if (pos === 'left') textX = iw + off
        else addX = tw + off
      } else {
        cw = Math.max(tw, iw)
        ch = th + ih + off
        textX = cross(cw, tw)
        addX = cross(cw, iw)
        if (pos === 'top') textY = ih + off
        else addY = th + off
      }
    }
    const addonImg = addon
    drawContent = (cx, cy) => {
      if (addonImg) ctx.drawImage(addonImg, cx + addX, cy + addY, iw, ih)
      ctx.font = font
      ctx.textAlign = 'left'
      ctx.textBaseline = 'alphabetic'
      const tx = cx + textX + stroke, ty = cy + textY + stroke + asc
      if (missing) ctx.globalAlpha *= 0.5
      if (stroke > 0) {
        ctx.lineJoin = 'round'
        ctx.lineWidth = stroke * 2
        ctx.strokeStyle = cssColor(el.stroke_color, '#000000')
        ctx.strokeText(text, tx, ty)
      }
      ctx.fillStyle = cssColor(el.font_color, '#FFFFFF')
      ctx.fillText(text, tx, ty)
    }
  } else {
    let img: HTMLImageElement | null = null
    try {
      if (el.image_source === 'seerr_avatar') img = await loadAvatarImage(el, scene.ctx as Record<string, unknown>)
      else if (isLogoSource(el)) {
        img = await loadTitleLogo(el, scene.ctx as Record<string, unknown>)
        if (!img) return null // no logo: the layer isn't drawn
      }
      else if (el.asset_id) img = await loadAssetImage(el.asset_id)
      else if (el.url) img = await loadUrlImage(el.url)
    } catch { img = null }
    if (isStale(scene, ver)) return null
    const mult = (el.scale || 1) * s
    if (img) {
      const im = img
      cw = im.width * mult
      ch = im.height * mult
      drawContent = (cx, cy) => ctx.drawImage(im, cx, cy, cw, ch)
    } else {
      cw = 120 * s
      ch = 60 * s
      drawContent = (cx, cy) => {
        ctx.strokeStyle = '#34d399'
        ctx.setLineDash([3, 3])
        ctx.strokeRect(cx, cy, cw, ch)
        ctx.setLineDash([])
      }
    }
  }

  const pad = (el.back_padding || 0) * s
  const bw = el.back_width ? el.back_width * s : el.box_only ? PREVIEW_W.value : cw + pad * 2
  const bh = el.back_height ? el.back_height * s : el.box_only ? PREVIEW_H.value : ch + pad * 2
  if (opts?.measure) return { w: bw, h: bh }
  const { x, y } = opts?.at || placeBox(el, PREVIEW_W.value, PREVIEW_H.value, bw, bh)
  if (scene.interactive) kometaBoxes.set(idx, { x, y, w: bw, h: bh })

  const lineW = (el.back_line_width || 0) * s
  if (el.back_color || (lineW && el.back_line_color)) {
    const r = (el.back_radius || 0) * s
    ctx.beginPath()
    ctx.roundRect(x, y, bw, bh, r)
    if (el.back_color) {
      ctx.fillStyle = cssColor(el.back_color, 'transparent')
      ctx.fill()
    }
    if (lineW) {
      ctx.lineWidth = lineW
      ctx.strokeStyle = cssColor(el.back_line_color, '#FFFFFF')
      ctx.stroke()
    }
  }

  const align = (el.back_align || 'center').toLowerCase()
  let cx = x + (bw - cw) / 2
  let cy = y + (bh - ch) / 2
  if (align.includes('left')) cx = x + pad
  else if (align.includes('right')) cx = x + bw - pad - cw
  if (align.includes('top')) cy = y + pad
  else if (align.includes('bottom')) cy = y + bh - pad - ch
  drawContent?.(cx, cy)

  if (isHovered) {
    ctx.strokeStyle = '#fbbf24'
    ctx.lineWidth = 1.5
    ctx.strokeRect(x - 1, y - 1, bw + 2, bh + 2)
  }
  drawElementIndex(ctx, x, y, idx)
  return { w: bw, h: bh }
}

const renderPreviewElement = async (
  ctx: CanvasRenderingContext2D,
  el: OverlayElement,
  x: number,
  y: number,
  idx: number,
  isHovered: boolean,
  ver: number,
  scene: Scene,
) => {
  const scale = PREVIEW_W.value / 2000

  // Badge type rendering config
  const badgeConfig: Record<string, { defaultField: string; defaultFontSize: number; accent: string; accentRgba: string }> = {
    video_badge:               { defaultField: 'video_resolution',  defaultFontSize: 40, accent: '#60a5fa', accentRgba: 'rgba(96, 165, 250, 0.2)' },
    resolution_badge:          { defaultField: 'video_resolution',  defaultFontSize: 40, accent: '#60a5fa', accentRgba: 'rgba(96, 165, 250, 0.2)' },
    audio_badge:               { defaultField: 'audio_codec',       defaultFontSize: 30, accent: '#a78bfa', accentRgba: 'rgba(167, 139, 250, 0.2)' },
    codec_badge:               { defaultField: 'audio_codec',       defaultFontSize: 30, accent: '#a78bfa', accentRgba: 'rgba(167, 139, 250, 0.2)' },
    edition_badge:             { defaultField: 'edition',            defaultFontSize: 30, accent: '#f59e0b', accentRgba: 'rgba(245, 158, 11, 0.2)' },
    streaming_platform_badge:  { defaultField: 'streaming_platform', defaultFontSize: 30, accent: '#10b981', accentRgba: 'rgba(16, 185, 129, 0.2)' },
    studio_badge:              { defaultField: 'studio',             defaultFontSize: 30, accent: '#f97316', accentRgba: 'rgba(249, 115, 22, 0.2)' },
  }

  const cfg = badgeConfig[el.type]
  if (cfg) {
    const metaField = el.metadata_field || cfg.defaultField
    const value = scene.value(metaField)
    const mode = el.badge_modes?.[value] ?? el.badge_modes?.['__other__'] ?? 'text'

    if (mode === 'none') {
      ctx.font = 'bold 9px sans-serif'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillStyle = cfg.accentRgba.replace('0.2)', '0.3)')
      ctx.fillText('—', x, y)
      drawElementIndex(ctx, x - 8, y - 6, idx)
      return
    }
    if (mode === 'image') {
      const assetId = el.badge_assets?.[value]
      if (assetId) {
        try {
          const img = await loadAssetImage(assetId)
          if (isStale(scene, ver)) return  // stale render — a newer one has started
          // Apply per-value scale/anchor overrides for badge types
          const effectiveEl = {
            ...el,
            scale: el.badge_scales?.[value] ?? el.badge_scales?.['__other__'] ?? el.scale,
            anchor: el.badge_anchors?.[value] ?? el.badge_anchors?.['__other__'] ?? el.anchor,
          }
          drawAssetOnCanvas(ctx, img, effectiveEl, x, y, scale, idx, isHovered, cfg.accent)
          return
        } catch { /* fall through to text */ }
      }
    }
    if (mode === 'url') {
      const url = el.badge_urls?.[value]
      if (url) {
        try {
          const img = await loadUrlImage(url)
          if (isStale(scene, ver)) return  // stale render
          const effectiveEl = {
            ...el,
            scale: el.badge_scales?.[value] ?? el.badge_scales?.['__other__'] ?? el.scale,
            anchor: el.badge_anchors?.[value] ?? el.badge_anchors?.['__other__'] ?? el.anchor,
          }
          drawAssetOnCanvas(ctx, img, effectiveEl, x, y, scale, idx, isHovered, cfg.accent)
          return
        } catch { /* fall through */ }
      }
      // No URL set — show a dim placeholder so the element is still visible
      const fontSize = Math.max(4, Math.round((el.font_size || cfg.defaultFontSize) * scale))
      drawBadge(ctx, x, y, url ? 'URL?' : 'URL', fontSize, cfg.accent, cfg.accentRgba, idx, isHovered, el.text_align || 'center')
      return
    }
    if (mode === 'asset') {
      if (value) {
        try {
          // Resolve alias first (same logic as backend renderer)
          const resolvedSlug = el.slug_aliases?.[value] ?? value
          // Backend does full resolution: company_id → logos.json → overrides → heuristic
          let assetUrl = `${apiBase}/api/asset-image?slug=${encodeURIComponent(resolvedSlug)}`
          // Pass TMDb company_id for studio_badge so ID-based lookup takes priority
          if (el.type === 'studio_badge') {
            const cid = scene.meta['studio_company_id']
            if (cid) assetUrl += `&company_id=${encodeURIComponent(cid)}`
          }
          const img = await loadDirectImage(assetUrl)
          if (isStale(scene, ver)) return  // stale render
          const effectiveEl = {
            ...el,
            scale: el.badge_scales?.[value] ?? el.badge_scales?.['__other__'] ?? el.scale,
            anchor: el.badge_anchors?.[value] ?? el.badge_anchors?.['__other__'] ?? el.anchor,
          }
          drawAssetOnCanvas(ctx, img, effectiveEl, x, y, scale, idx, isHovered, cfg.accent)
          return
        } catch { /* fall through to placeholder */ }
      }
      // No slug or asset not found — show placeholder
      const fontSize = Math.max(4, Math.round((el.font_size || cfg.defaultFontSize) * scale))
      drawBadge(ctx, x, y, value ? value.toUpperCase() : 'ASSET', fontSize, cfg.accent, cfg.accentRgba, idx, isHovered, el.text_align || 'center')
      return
    }
    // Text mode (or image fallback)
    const fontSize = Math.max(4, Math.round((el.font_size || cfg.defaultFontSize) * scale))
    const color = el.font_color || cfg.accent
    const displayText = el.badge_texts?.[value] || value.toUpperCase()
    drawBadge(ctx, x, y, displayText, fontSize, color, cfg.accentRgba, idx, isHovered, el.text_align || 'center')
  } else if (el.type === 'custom_image') {
    if (el.image_source === 'seerr_avatar') {
      const img = await loadAvatarImage(el, scene.ctx as Record<string, unknown>)
      if (isStale(scene, ver)) return  // stale render
      if (img) { drawAssetOnCanvas(ctx, img, el, x, y, scale, idx, isHovered, '#34d399'); return }
      if (!scene.interactive) return
      drawBadge(ctx, x, y, 'AVATAR', 9, '#34d399', 'rgba(52, 211, 153, 0.15)', idx, isHovered)
    } else if (el.asset_id) {
      try {
        const img = await loadAssetImage(el.asset_id)
        if (isStale(scene, ver)) return  // stale render
        drawAssetOnCanvas(ctx, img, el, x, y, scale, idx, isHovered, '#34d399')
        return
      } catch { /* fallback */ }
      drawBadge(ctx, x, y, 'IMG?', 9, '#34d399', 'rgba(52, 211, 153, 0.2)', idx, isHovered)
    } else {
      drawBadge(ctx, x, y, 'IMG', 9, '#34d399', 'rgba(52, 211, 153, 0.15)', idx, isHovered)
    }
  } else if (el.type === 'full_cover_image') {
    if (el.asset_id || el.url) {
      try {
        const img = el.asset_id ? await loadAssetImage(el.asset_id) : await loadUrlImage(el.url as string)
        if (isStale(scene, ver)) return  // stale render
        ctx.drawImage(img, 0, 0, PREVIEW_W.value, PREVIEW_H.value)
        if (isHovered) {
          ctx.strokeStyle = '#22d3ee'
          ctx.lineWidth = 2
          ctx.strokeRect(1, 1, PREVIEW_W.value - 2, PREVIEW_H.value - 2)
        }
        drawElementIndex(ctx, 14, 14, idx)
        return
      } catch { /* fallback */ }
      drawBadge(ctx, PREVIEW_W.value / 2, PREVIEW_H.value / 2, 'IMG?', 9, '#22d3ee', 'rgba(34, 211, 238, 0.2)', idx, isHovered)
    } else {
      drawBadge(ctx, PREVIEW_W.value / 2, PREVIEW_H.value / 2, 'FULL COVER', 9, '#22d3ee', 'rgba(34, 211, 238, 0.15)', idx, isHovered)
    }
  } else if (el.type === 'text_label') {
    // Same as the real render: {variables} filled in; a missing value skips the layer
    // (drawn faint with the raw text so it can still be found and moved).
    const filled = fillText(el.text || '', scene.ctx, el)
    if (filled === null) {
      if (!scene.interactive) return
      ctx.globalAlpha *= 0.4
    }
    const text = filled || el.text || 'Text'
    const fontSize = Math.max(4, Math.round((el.font_size || 40) * scale))
    const color = el.font_color || '#FFFFFF'
    const align = (el.text_align || 'center') as CanvasTextAlign

    ctx.font = previewFont(el.font_family, fontSize, '700')
    ctx.textAlign = align
    ctx.textBaseline = 'middle'

    if (isHovered) {
      const metrics = ctx.measureText(text)
      const tw = metrics.width + 8
      const th = fontSize + 6
      const hx = align === 'left' ? x - 4 : align === 'right' ? x - tw + 4 : x - tw / 2
      ctx.strokeStyle = '#fbbf24'
      ctx.lineWidth = 1.5
      ctx.strokeRect(hx, y - th / 2, tw, th)
    }

    ctx.fillStyle = 'rgba(0, 0, 0, 0.5)'
    ctx.fillText(text, x + 1, y + 1)
    ctx.fillStyle = color
    ctx.fillText(text, x, y)
    drawElementIndex(ctx, x - 10, y - fontSize / 2 - 4, idx)
  } else if (el.type === 'label_badge') {
    const text = el.label_name || 'LABEL'
    const fontSize = Math.max(4, Math.round((el.font_size || 30) * scale))
    drawBadge(ctx, x, y, text, fontSize, '#f472b6', 'rgba(244, 114, 182, 0.2)', idx, isHovered, el.text_align || 'center')
  }
}

const drawAssetOnCanvas = (
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  el: OverlayElement,
  x: number, y: number,
  scale: number,
  idx: number,
  isHovered: boolean,
  highlightColor: string
) => {
  let drawW = img.width * scale
  let drawH = img.height * scale

  // Apply scale multiplier first (if provided)
  if (el.scale && el.scale > 0) {
    drawW *= el.scale
    drawH *= el.scale
  }

  // Width/height and max-size limits only apply to image layers, as in the real render
  // (backend/templates/universal.py: badges are drawn at their own size x scale, uncapped).
  if (el.type === 'custom_image') {
    if (el.width && el.width > 0) {
      const targetW = PREVIEW_W.value * el.width
      const r = targetW / drawW
      drawW = targetW
      drawH *= r
    }
    if (el.height && el.height > 0) {
      const targetH = PREVIEW_H.value * el.height
      const r = targetH / drawH
      drawH = targetH
      drawW *= r
    }
    if (el.max_width) {
      const maxW = el.max_width * scale
      if (drawW > maxW) { drawH *= maxW / drawW; drawW = maxW }
    }
    if (el.max_height) {
      const maxH = el.max_height * scale
      if (drawH > maxH) { drawW *= maxH / drawH; drawH = maxH }
    }
  }

  // Apply anchor point
  const anchor = el.anchor || 'center'
  const [vPart, hPart] = anchor.includes('-') ? anchor.split('-') : ['center', 'center']
  const hOffset = hPart === 'left' ? 0 : hPart === 'right' ? drawW : drawW / 2
  const vOffset = vPart === 'top' ? 0 : vPart === 'bottom' ? drawH : drawH / 2
  const dx = x - hOffset
  const dy = y - vOffset

  if (isHovered) {
    ctx.strokeStyle = highlightColor
    ctx.lineWidth = 2
    ctx.strokeRect(dx - 2, dy - 2, drawW + 4, drawH + 4)
  }

  ctx.drawImage(img, dx, dy, drawW, drawH)
  drawElementIndex(ctx, dx, dy, idx)
}

const drawBadge = (
  ctx: CanvasRenderingContext2D,
  x: number, y: number,
  text: string, fontSize: number,
  borderColor: string, bgColor: string,
  idx: number, isHovered: boolean,
  align: string = 'center'
) => {
  ctx.font = `bold ${fontSize}px sans-serif`
  ctx.textAlign = align as CanvasTextAlign
  ctx.textBaseline = 'middle'
  const metrics = ctx.measureText(text)
  // Scale padding proportionally to font size so preview matches actual render proportions
  const pw = Math.max(2, Math.round(fontSize * 0.15))
  const ph = Math.max(1, Math.round(fontSize * 0.1))
  const bw = metrics.width + pw * 2
  const bh = fontSize + ph * 2
  // Position badge background based on alignment
  const bx = align === 'left' ? x - pw : align === 'right' ? x - bw + pw : x - bw / 2
  const by = y - bh / 2

  ctx.fillStyle = bgColor
  ctx.beginPath()
  ctx.roundRect(bx, by, bw, bh, Math.max(1, Math.round(fontSize * 0.1)))
  ctx.fill()

  ctx.strokeStyle = isHovered ? '#fff' : borderColor
  ctx.lineWidth = isHovered ? 1.5 : 1
  ctx.beginPath()
  ctx.roundRect(bx, by, bw, bh, Math.max(1, Math.round(fontSize * 0.1)))
  ctx.stroke()

  ctx.fillStyle = borderColor
  ctx.fillText(text, x, y)
  drawElementIndex(ctx, bx, by, idx)
}

const drawElementIndex = (ctx: CanvasRenderingContext2D, x: number, y: number, idx: number) => {
  if (idx < 0) return
  // v2.1.2: only on the layer under the mouse (or its card in the list), so the
  // preview looks like the finished card and the numbers don't read as part of it.
  if (hoveredElementIdx.value !== idx) return
  ctx.font = 'bold 7px sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const lx = x - 2, ly = y - 2
  ctx.fillStyle = 'rgba(0, 0, 0, 0.7)'
  ctx.beginPath()
  ctx.arc(lx, ly, 6, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#fff'
  // Same number as the layer list (1 = top).
  ctx.fillText(`${(selectedConfig.value?.elements.length || 0) - idx}`, lx, ly)
}

// --- Watchers ---

// v2.1.2: a stack's order follows the layer list (moving a layer up moves it up its stack).
watch(
  () => (selectedConfig.value?.elements || []).map(e => e.queue || '').join('\u0001'),
  () => { if (selectedConfig.value) syncQueueWeights(selectedConfig.value.elements) },
)

watch(
  () => selectedConfig.value ? JSON.stringify(selectedConfig.value.elements) : '',
  () => { nextTick(renderPreview) }
)

watch(hoveredElementIdx, () => { nextTick(renderPreview) })
// When metadata arrives from the server, re-render immediately.
// This is the primary trigger for item-mode canvas updates.
watch(previewItemMetadata, () => { renderPreview() })
watch(previewMode, async () => {
  if (previewMode.value === 'item' && selectedMovie.value) {
    await fetchItemMetadata(selectedMovie.value.key)
  }
  // Call directly (not nextTick) — reactive data is already up-to-date at this point.
  renderPreview()
})
watch(previewResolution, () => { nextTick(renderPreview) })
watch(previewVideoCodec, () => { nextTick(renderPreview) })
watch(previewCodec, () => { nextTick(renderPreview) })
watch(previewAudioChannels, () => { nextTick(renderPreview) })
watch(previewAudioLanguage, () => { nextTick(renderPreview) })
watch(previewEdition, () => { nextTick(renderPreview) })
watch(previewStreamingPlatform, () => { nextTick(renderPreview) })
watch(previewStudio, () => { nextTick(renderPreview) })
watch([previewEpisodeFlag, previewDaysSinceAir, previewLabels, previewFilePath, previewRating, previewCriticRating, previewRtCritic, previewRtAudience, previewWatched, previewAwardsPhase, previewDaysAdded, previewShowStatus, previewMediaServer, previewContentRating, previewNetwork, previewStreaming, previewToday, previewAddedDate, previewReleaseDate, previewRemovalDate, previewMaintainerrCollection, previewRequestedBy, previewSeerrStatus, previewRequested4k, previewPosterLevel, previewRequestedSeasons, previewSeasonRequested, previewDaysSinceRequest, previewApprovedBy, previewOnLists, previewItemLabels, previewItemFilePaths, previewItemLists], () => { nextTick(renderPreview) })
// Re-render when the simposter asset map loads (it arrives async after mount)
watch(simposterAssetMap, () => { renderPreview() })
watch([previewCard, previewThumb, selectedMovie], async () => {
  // A movie can't be a title card's background: drop it when the overlay is for title cards.
  if (previewCard.value && selectedMovie.value && selectedItemLib.value && selectedItemLib.value.type !== 'show') {
    clearPoster()
    return
  }
  await loadEpisodes()
  loadCardBg()
})
watch(previewEpisodeKey, async () => {
  loadCardBg()
  if (previewMode.value === 'item' && selectedMovie.value) await fetchItemMetadata(selectedMovie.value.key)
  nextTick(renderPreview)
})
// A new rating/list/badge type in the layers: fetch it for the real items being previewed.
let needsTimer: ReturnType<typeof setTimeout> | undefined
watch(itemNeedsKey, () => {
  clearTimeout(needsTimer)
  needsTimer = setTimeout(async () => {
    if (previewMode.value === 'item' && selectedMovie.value) await fetchItemMetadata(selectedMovie.value.key)
    const tiles = compareTiles.value.filter(t => t.movie)
    if (!tiles.length) return
    const fresh = await Promise.all(tiles.map(t => loadItemData(t.movie!.key, t.mediaType || 'movie')))
    compareTiles.value = compareTiles.value.map(t => {
      const i = tiles.findIndex(x => x.id === t.id)
      return i >= 0 ? { ...t, data: fresh[i] || t.data } : t
    })
    nextTick(renderPreview)
  }, 400)
})

// Test values that this overlay actually uses; the rest sit behind "More values".
const BADGE_TEST_FIELD: Record<string, string> = {
  video_resolution: 'resolution', video_codec: 'video_codec', audio_codec: 'audio_codec',
  audio_channels: 'audio_channels', audio_language: 'audio_language',
}
const CONDITION_TEST_FIELD: Record<string, string> = {
  resolution: 'resolution', video_resolution: 'resolution', video_codec: 'video_codec', audio_codec: 'audio_codec',
  audio_channels: 'audio_channels', audio_language: 'audio_language', edition: 'edition', label: 'labels', labels: 'labels',
  filepath: 'filepath', file_path: 'filepath', filename: 'filepath', audience_rating: 'audience_rating',
  critic_rating: 'critic_rating', list: 'list', mdblist_list: 'list', streaming_platform: 'platform', studio: 'studio',
  days_since_added: 'days_since_added', show_status: 'show_status', days_to_next_air: 'show_status', media_server: 'media_server',
  added_date: 'added_date', release_date: 'release_date', days_since_release: 'release_date',
  content_rating: 'content_rating', network: 'network', streaming: 'streaming',
  removal_date: 'removal_date', days_until_removal: 'removal_date', leaving: 'removal_date', leaving_date: 'removal_date',
  leaving_day: 'removal_date', leaving_days: 'removal_date', maintainerr_collection: 'maintainerr_collection',
  requested_by: 'requested_by', requested_by_all: 'requested_by', requested_date: 'requested_by',
  request_count: 'requested_by', days_since_request: 'days_since_request', approved_by: 'approved_by',
  seerr_status: 'seerr_status', requested_4k: 'requested_4k',
  episode_flag: 'episode_flag', days_since_air: 'days_since_air',
  requested_seasons: 'requested_seasons', requested_season_count: 'requested_seasons',
  season_requested: 'poster_level', poster_level: 'poster_level',
  rt_critic: 'rt_critic', rt_critic_state: 'rt_critic', rt_audience: 'rt_audience', rt_audience_state: 'rt_audience',
  watched_by: 'watched_by',
}
const usedTestFields = computed(() => {
  const out = new Set<string>()
  for (const el of selectedConfig.value?.elements || []) {
    if (el.type === 'video_badge' || el.type === 'resolution_badge') out.add(BADGE_TEST_FIELD[el.metadata_field || 'video_resolution'] || 'resolution')
    if (el.type === 'audio_badge' || el.type === 'codec_badge') out.add(BADGE_TEST_FIELD[el.metadata_field || 'audio_codec'] || 'audio_codec')
    if (el.type === 'edition_badge') out.add('edition')
    if (el.type === 'streaming_platform_badge') out.add('platform')
    if (el.type === 'studio_badge') out.add('studio')
    if (el.image_source === 'seerr_avatar') out.add('requested_by')
    if (el.image_source === 'network_logo' || el.image_source === 'streaming_network_logos') out.add('network')
    if (el.image_source === 'streaming_logo' || el.image_source === 'streaming_network_logos') out.add('streaming')
    for (const c of el.conditions || []) {
      const f = CONDITION_TEST_FIELD[String(c.field || '').toLowerCase()]
      if (f) out.add(f)
    }
    for (const k of textKeys(el)) {
      const f = CONDITION_TEST_FIELD[k.toLowerCase()]
      if (f) out.add(f)
    }
  }
  for (const c of selectedConfig.value?.conditions || []) {
    const f = CONDITION_TEST_FIELD[String(c.field || '').toLowerCase()]
    if (f) out.add(f)
  }
  if (!out.size) { out.add('resolution'); out.add('audio_codec') }
  return out
})
const showAllTestValues = ref(false)
/** A rule checks today's date (shown in both preview modes). */
const usesToday = computed(() => [
  ...(selectedConfig.value?.elements || []).flatMap(el => el.conditions || []),
  ...(selectedConfig.value?.conditions || []),
].some(c => String(c.field || '').toLowerCase() === 'today')
  || (selectedConfig.value?.elements || []).some(el => usesCountdown(el)))
const showTest = (field: string) => showAllTestValues.value || usedTestFields.value.has(field)

// "A real movie" with nothing picked yet opens the picker, then switches over.
let switchToItemAfterPick = false
const useRealItem = () => {
  if (selectedMovie.value) { previewMode.value = 'item'; return }
  switchToItemAfterPick = true
  openMovieSearch()
}

// Your images open or closed, remembered in this browser (v1.9.124).
const ASSETS_OPEN_KEY = 'simposter-overlay-images-open'
const showAssets = ref((() => { try { return localStorage.getItem(ASSETS_OPEN_KEY) === '1' } catch { return false } })())
const setAssetsOpen = (open: boolean) => {
  showAssets.value = open
  try { localStorage.setItem(ASSETS_OPEN_KEY, open ? '1' : '0') } catch { /* private window */ }
}
const toggleAssets = () => setAssetsOpen(!showAssets.value)

/** Image layers can use a link instead of (or as a fallback for) an uploaded image. */
/** Image layer / text addon source: '' (an image or link) or 'seerr_avatar'. */
const LOGO_SOURCES = new Set(['network_logo', 'streaming_logo', 'streaming_network_logos'])
const isLogoSource = (el: OverlayElement) => LOGO_SOURCES.has(String(el.image_source || ''))
const setImageSource = (el: OverlayElement, value: string) => {
  if (value) el.image_source = value
  else { delete el.image_source; delete el.avatar_round }
  if (!LOGO_SOURCES.has(value)) { delete el.logo_width; delete el.logo_height; delete el.logo_gap; delete el.logo_shadow; delete el.streaming_region }
}
const setOptionalText = (el: OverlayElement, key: 'font_style' | 'asset_id', value: string) => {
  const v = value.trim()
  if (v) el[key] = v
  else delete el[key]
}

const setElementUrl = (el: OverlayElement, value: string) => {
  const v = value.trim()
  if (v) (el as OverlayElement & { url?: string }).url = v
  else delete (el as OverlayElement & { url?: string }).url
}

// Advanced section (live Kometa files), closed by default.
const showAdvanced = ref(false)
// Scheduler section (how often ratings/lists are re-fetched), closed by default.
const showScheduler = ref(false)
const schedulerCard = ref<HTMLElement | null>(null)
const advancedCard = ref<HTMLElement | null>(null)
// Links in the "How overlays work" guide open a section and scroll to it.
const openSection = async (which: 'scheduler' | 'advanced') => {
  if (which === 'scheduler') showScheduler.value = true
  else showAdvanced.value = true
  await nextTick()
  const card = which === 'scheduler' ? schedulerCard.value : advancedCard.value
  card?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  // Its content loads after it opens, so there may not be room to scroll yet.
  setTimeout(() => card?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 900)
}
const openOverlayById = (id: string) => {
  const cfg = configs.value.find(c => c.id === id)
  if (cfg) editConfig(cfg)
}

// Renaming a layer (its name is also how hide rules point at it).
const renamingKey = ref<number | null>(null)
const renameDraft = ref('')
const startRename = (el: OverlayElement) => {
  renameDraft.value = el.name || ''
  renamingKey.value = elementKey(el)
  nextTick(() => (document.querySelector('.element-rename') as HTMLInputElement | null)?.select())
}
const commitRename = (el: OverlayElement) => {
  if (renamingKey.value !== elementKey(el)) return
  renamingKey.value = null
  const next = renameDraft.value.trim()
  const old = el.name
  if (next === (old || '')) return
  if (next) el.name = next
  else delete el.name
  // Keep hide rules pointing at it.
  if (old) {
    for (const other of selectedConfig.value?.elements || []) {
      if (other.suppress?.includes(old)) {
        const kept = other.suppress.filter(n => n !== old)
        other.suppress = next ? other.suppress.map(n => (n === old ? next : n)) : kept
        if (!other.suppress.length) delete other.suppress
      }
    }
  }
}

// {text} values that need MDBList are only offered once its API key is set.
const settingsStore = useSettingsStore()
const hasMdblistKey = computed(() => !!settingsStore.mdblist.value.apiKey)
const hasMaintainerr = computed(() => !!settingsStore.maintainerr.value.url)
const hasSeerr = computed(() => !!(settingsStore.seerr.value.url && settingsStore.seerr.value.apiKey))
const textVariableGroups = computed(() => TEXT_VARIABLE_GROUPS
  .map(g => ({ group: g, vars: TEXT_VARIABLES.filter(v => v.group === g
    && (needsMaintainerr(v) ? hasMaintainerr.value
      : needsSeerr(v) ? hasSeerr.value
      : (hasMdblistKey.value || !needsMdblist(v)))) }))
  .filter(g => g.vars.length))

/** Put {key} into a text layer at the cursor (or at the end), from the "Insert value" list. */
const insertTextVariable = (el: OverlayElement, e: Event) => {
  const select = e.target as HTMLSelectElement
  const key = select.value
  select.value = ''
  if (!key) return
  const input = select.parentElement?.querySelector('input') as HTMLInputElement | null
  const token = `{${key}}`
  const text = el.text || ''
  const start = input && document.activeElement === input ? (input.selectionStart ?? text.length) : (lastTextCursor.get(el) ?? text.length)
  const end = input && document.activeElement === input ? (input.selectionEnd ?? start) : start
  el.text = text.slice(0, start) + token + text.slice(end)
  const pos = start + token.length
  lastTextCursor.set(el, pos)
  nextTick(() => {
    if (!input) return
    input.focus()
    input.setSelectionRange(pos, pos)
  })
}
// The select takes focus before its change event, so remember where the cursor was.
const lastTextCursor = new WeakMap<object, number>()
const rememberTextCursor = (el: OverlayElement, e: Event) => {
  const input = e.target as HTMLInputElement
  lastTextCursor.set(el, input.selectionStart ?? (el.text || '').length)
}

// Left side of the editor: build layers first, then group them into badge sets.
const leftTab = ref<'layers' | 'sets' | 'when'>('layers')
const badgeSetCount = computed(() => new Set((selectedConfig.value?.elements || []).map(e => e.group).filter(Boolean)).size)

// ---- Compare: the same overlay on a few posters at once ----
interface CompareTile {
  id: number
  label: string
  /** Example tile: fields that differ from the example values. */
  values?: Record<string, string>
  /** Real item tile. */
  movie?: SimpleMovie
  mediaType?: string
  data?: ItemData
  bg: HTMLImageElement | null
  /** The item's backdrop, for the title card preview. */
  cardBg?: HTMLImageElement | null
}
let nextTileId = 1
const exampleTile = (label: string, values: Record<string, string>): CompareTile => ({ id: nextTileId++, label, values, bg: null })
const compareTiles = ref<CompareTile[]>([
  exampleTile('4K · HEVC · Atmos', { video_resolution: '4k', video_codec: 'hevc', audio_codec: 'atmos', audio_channels: '8' }),
  exampleTile('1080p · H.264 · DTS', { video_resolution: '1080', video_codec: 'h264', audio_codec: 'dts', audio_channels: '6' }),
  exampleTile('720p · AAC stereo', { video_resolution: '720', video_codec: 'h264', audio_codec: 'aac', audio_channels: '2' }),
])
const showCompare = ref(false)
try { showCompare.value = localStorage.getItem('simposter-overlay-compare') === '1' } catch { /* ignore */ }
watch(showCompare, v => {
  try { localStorage.setItem('simposter-overlay-compare', v ? '1' : '0') } catch { /* ignore */ }
  nextTick(renderPreview)
})
const compareCanvases = new Map<number, HTMLCanvasElement>()
const setCompareCanvas = (id: number, el: unknown) => {
  if (el instanceof HTMLCanvasElement) compareCanvases.set(id, el)
  else compareCanvases.delete(id)
}
let pickForCompare = false
const pickCompareItem = () => {
  pickForCompare = true
  openMovieSearch()
}
const addCompareItem = async (movie: SimpleMovie) => {
  const mediaType = previewSelectedLibrary.value?.type === 'show' ? 'tv' : 'movie'
  const tile: CompareTile = { id: nextTileId++, label: movie.title, movie, mediaType, bg: null }
  compareTiles.value = [...compareTiles.value, tile]
  const [data, bg, cardBg] = await Promise.all([loadItemData(movie.key, mediaType), loadPosterImage(movie), loadBackdropImage(movie)])
  compareTiles.value = compareTiles.value.map(t => (t.id === tile.id ? { ...t, data: data || undefined, bg, cardBg } : t))
  nextTick(renderPreview)
}
const removeCompareTile = (id: number) => {
  compareTiles.value = compareTiles.value.filter(t => t.id !== id)
  nextTick(renderPreview)
}
const tileScene = (tile: CompareTile, canvas: HTMLCanvasElement): Scene => {
  if (tile.movie) {
    const meta = tile.data?.metadata || {}
    const ctx = itemContext(tile.data || { metadata: {}, labels: [], file_paths: [], lists: [] }, tile.mediaType || 'movie', tile.movie.title)
    return { key: `tile-${tile.id}`, canvas, bg: (previewWide.value && tile.cardBg) || tile.bg, value: f => meta[f] || '', ctx, meta, visible: selectVisible(ctx), interactive: false }
  }
  const values = tile.values || {}
  const ctx = exampleContext(values, selectedMovie.value?.title)
  return {
    key: `tile-${tile.id}`, canvas, bg: mainBg(),
    value: f => values[f] ?? previewMetadataValues[f]?.value ?? '',
    ctx, meta: {}, visible: selectVisible(ctx), interactive: false,
  }
}

const hasStreamingBadge = computed(() =>
  selectedConfig.value?.elements.some(e => e.type === 'streaming_platform_badge') ?? false
)
const hasStudioBadge = computed(() =>
  selectedConfig.value?.elements.some(e => e.type === 'studio_badge') ?? false
)

watch([PREVIEW_W, PREVIEW_H], () => { nextTick(renderPreview) })
watch(showEditor, (val) => {
  if (!val) previewBig.value = false
  if (val) {
    nextTick(renderPreview)
  } else {
    // Reset preview state when closing
    dragEnabled.value = false
    draggingIdx.value = null
    selectedMovie.value = null
    selectedItemLib.value = null
    posterBgImage.value = null
    showMovieSearch.value = false
    if (previewCard.value) previewPosterLevel.value = 'series'
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onEditorKeydown)
  window.removeEventListener('resize', onWinResize)
})
onMounted(() => {
  window.addEventListener('resize', onWinResize)
  window.addEventListener('keydown', onEditorKeydown)
  loadConfigs()
  loadAssets()
  loadFonts()
  loadSimposterAssets()
  // Links from Settings → Advanced ("Settings on other pages") open a section.
  const section = route.query.section
  if (section === 'scheduler' || section === 'advanced') openSection(section)
})
</script>

<template>
  <div class="overlay-manager">
    <PageHeader flush :title="pageTitle" :subtitle="pageSubtitle">
      <template #actions>
        <button class="btn-secondary-sm" title="Ready-made overlays shared by their creators" @click="showStarters = true">Ready-made overlays</button>
        <button v-if="shareSelected.size > 0" class="btn-secondary-sm" title="Download the ticked overlays as one file for another Simposter" @click="openShareSelected">
          Share {{ shareSelected.size }} selected
        </button>
        <div class="menu-wrap">
          <button class="btn-secondary-sm" aria-haspopup="menu" :aria-expanded="showImportMenu" @click.stop="showImportMenu = !showImportMenu">
            Import
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>
          </button>
          <div v-if="showImportMenu" class="menu-backdrop" @click="showImportMenu = false"></div>
          <div v-if="showImportMenu" class="drop-menu" role="menu">
            <button role="menuitem" @click="showImportMenu = false; showOverlayImport = true">
              <strong>Simposter overlay</strong>
              <span>A .yml or .zip shared from another Simposter</span>
            </button>
            <button role="menuitem" @click="showImportMenu = false; showKometaImport = true">
              <strong>Kometa overlay files <span class="beta-badge" title="Beta: works, but may still have small issues. Please report anything odd.">Beta</span></strong>
              <span>Your Kometa overlay .yml files and their images</span>
            </button>
          </div>
        </div>
        <button class="btn-primary-sm" @click="createNewConfig">
          {{ overlayKind === 'card' ? 'New title card overlay' : overlayKind === 'thumb' ? 'New thumb art overlay' : 'New poster overlay' }}
        </button>
      </template>
    </PageHeader>

    <nav v-if="overlayKind !== 'poster'" class="kind-switch" aria-label="Kind of 16:9 overlay">
      <router-link :to="{ name: 'overlay-config-manager', query: { kind: 'card' } }" :class="{ on: overlayKind === 'card' }" :aria-current="overlayKind === 'card' ? 'page' : undefined">
        Title cards <span>{{ kindCount('card') }}</span>
      </router-link>
      <router-link :to="{ name: 'overlay-config-manager', query: { kind: 'thumb' } }" :class="{ on: overlayKind === 'thumb' }" :aria-current="overlayKind === 'thumb' ? 'page' : undefined">
        Thumb art <span>{{ kindCount('thumb') }}</span>
      </router-link>
    </nav>

    <OverlayWorkflowGuide @open-scheduler="openSection('scheduler')" @open-advanced="openSection('advanced')" />

    <LoadingBlock v-if="loading && !configs.length" label="Loading overlays" />
    <div v-else-if="shownConfigs.length === 0" class="section-card">
      <EmptyState :title="`No ${kindWords} overlays yet`" message="Build one, add a ready-made one, or import files you already have.">
        <UiButton variant="primary" @click="createNewConfig">New {{ kindWords }} overlay</UiButton>
        <UiButton @click="showStarters = true">Ready-made overlays</UiButton>
      </EmptyState>
    </div>
    <div v-else class="ov-layout">
      <div class="configs-list">
        <div v-for="config in shownConfigs" :key="config.id" class="config-item" :class="{ 'menu-open': openConfigMenu === config.id, picked: shareSelected.has(config.id), current: detail?.id === config.id }">
          <div class="config-top">
            <input
              type="checkbox"
              class="share-check"
              :checked="shareSelected.has(config.id)"
              :aria-label="`Select ${config.name} to share`"
              title="Tick to share several overlays at once"
              @change="toggleShareSelected(config.id)"
            />
            <div class="config-title">
              <button type="button" class="config-name" :aria-pressed="detail?.id === config.id" @click="detailId = config.id">
                <span class="config-name-text">{{ config.name }}</span>
                <span v-if="liveSources[config.id]" class="live-badge" :class="{ paused: !liveSources[config.id]?.enabled }" :title="liveTitle(liveSources[config.id]!)">
                  {{ liveSources[config.id]?.enabled ? 'Live' : 'Live · paused' }}
                </span>
              </button>
              <div class="config-meta">
                {{ config.elements.length }} layer{{ config.elements.length !== 1 ? 's' : '' }}<template v-if="imagesUsedBy(config)"> · uses {{ imagesUsedBy(config) }} of your images</template>
              </div>
              <div v-if="whereUsedLoaded && !usedText(config.id)" class="config-used unused">Not in a design yet</div>
              <button v-if="starterUpdates.has(config.id)" type="button" class="config-update" title="This starter overlay has a new version in Ready-made overlays" @click="openStarterUpdate(config.id)">
                <span class="config-update-dot" aria-hidden="true"></span>Update available
              </button>
            </div>
            <div class="config-actions">
              <button class="btn-act" @click="detailId = config.id; editConfig(config)">Edit</button>
              <div class="menu-wrap">
                <button class="btn-icon" :aria-label="`More for ${config.name}`" aria-haspopup="menu" :aria-expanded="openConfigMenu === config.id" @click.stop="openConfigMenu = openConfigMenu === config.id ? null : config.id">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>
                </button>
                <div v-if="openConfigMenu === config.id" class="menu-backdrop" @click="openConfigMenu = null"></div>
                <div v-if="openConfigMenu === config.id" class="drop-menu small" role="menu">
                  <button role="menuitem" @click="openConfigMenu = null; openShare(config)">Share as a file</button>
                  <button role="menuitem" @click="openConfigMenu = null; submitTarget = config">Submit to simposter-assets</button>
                  <div class="menu-sep" aria-hidden="true"></div>
                  <button role="menuitem" class="danger" @click="openConfigMenu = null; deleteConfig(config.id)">Delete…</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <OverlayDetail
        v-if="detail"
        :name="detail.name"
        :elements="detail.elements"
        :conditions="detail.conditions"
        :used="usedText(detail.id)"
        :used-title="usedTitle(detail.id)"
        :used-known="whereUsedLoaded"
      >
        <template #actions>
          <UiButton size="sm" variant="primary" @click="editConfig(detail!)">Edit overlay</UiButton>
        </template>
        <template #preview>
          <canvas ref="listCanvas" class="list-canvas silo-cut" :class="{ wide: overlayKind !== 'poster' }" role="img" :aria-label="`${detail.name} on ${listTitle?.title || 'an example'}`"></canvas>
          <SiloCorners />
          <p class="list-note">
            <template v-if="listLoading">Loading the preview…</template>
            <template v-else-if="!listTitle">No title from your libraries to preview on yet. Example values are shown.</template>
            <template v-else>
              On {{ listTitle.title }}<template v-if="listNothing">: nothing is drawn, its rules don't match</template>.
              <template v-if="overlayKind === 'card'"> Episode values are examples.</template>
            </template>
          </p>
          <TitlePicker :kind="overlayKind === 'card' ? 'show' : ''" placeholder="Preview on another title" @pick="pickListTitle" />
        </template>
        <template #notes>
          <template v-if="detail.notes">
            <h3 class="notes-head">Notes and credits</h3>
            <div class="config-notes">
              <template v-for="(part, pi) in noteParts(detail.notes)" :key="pi">
                <a v-if="part.href" :href="part.href" target="_blank" rel="noopener noreferrer">{{ part.text }}</a>
                <template v-else>{{ part.text }}</template>
              </template>
            </div>
          </template>
        </template>
      </OverlayDetail>
    </div>

    <!-- Your images: full width, closed until opened (the choice is remembered
         in this browser). Drop image files anywhere on it to upload them. -->
    <div
      class="section-card images-card"
      :class="{ dragging: draggingFiles }"
      @dragenter.prevent="onImagesDragEnter"
      @dragover.prevent
      @dragleave="onImagesDragLeave"
      @drop.prevent="onImagesDrop"
    >
      <div class="section-header">
        <button type="button" class="section-toggle" :aria-expanded="showAssets" @click="toggleAssets">
          <span class="section-chev" :class="{ open: showAssets }">›</span>
          <h2>Your images</h2>
          <span class="images-count">{{ assetCountLabel }}</span>
        </button>
        <div class="header-actions">
          <button v-if="showAssets" class="btn-secondary-sm" title="Look for images you copied into config/assets/ yourself" @click="rescanAssets">Check config/assets again</button>
          <button class="btn-primary-sm" :disabled="uploading" @click="openUpload">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>
            </svg>
            {{ uploading ? 'Uploading…' : 'Upload images' }}
          </button>
        </div>
      </div>

      <p class="section-note">
        Images for badges and image layers. Drop image files on this box to upload several at once.
      </p>
      <div v-if="draggingFiles" class="drop-hint">Drop to upload</div>
      <div v-if="showAssets" class="images-body">
        <div v-if="assets.length === 0" class="empty-state">
          No images yet. Upload some, or copy files into <code>config/assets/</code> and
          <button type="button" class="btn-link" @click="rescanAssets">check the folder</button>.
        </div>
        <TransitionGroup v-else name="tile" tag="div" class="assets-grid">
          <div v-for="asset in assets" :key="asset.id" class="asset-item" :class="{ unused: !assetUsage.get(asset.id)?.length }" :data-asset-id="asset.id">
            <div class="asset-thumb-wrap">
              <img :src="getAssetUrl(asset)" :alt="asset.name" class="asset-thumbnail" loading="lazy" />
            </div>
            <div class="asset-info">
              <div class="asset-name" :title="asset.name">{{ asset.name }}</div>
              <div class="asset-meta">{{ asset.width }}×{{ asset.height }}</div>
              <div class="asset-use" :title="assetUsage.get(asset.id)?.join(', ') || ''">
                <template v-if="assetUsage.get(asset.id)?.length">In {{ assetUsage.get(asset.id)!.length }} overlay{{ assetUsage.get(asset.id)!.length === 1 ? '' : 's' }}</template>
                <template v-else>Not used</template>
              </div>
            </div>
            <button class="btn-tile-delete" :aria-label="`Delete ${asset.name}`" @click="deleteAsset(asset.id)">Delete…</button>
          </div>
        </TransitionGroup>
      </div>
    </div>

    <!-- Config Editor Modal -->
    <!-- Scheduler: how often ratings and lists are re-fetched (hidden until opened) -->
    <div ref="schedulerCard" class="section-card advanced-card">
      <div class="section-header">
        <button type="button" class="section-toggle" @click="showScheduler = !showScheduler">
          <span class="section-chev" :class="{ open: showScheduler }">›</span>
          <h2>Scheduler</h2>
        </button>
      </div>
      <p v-if="!showScheduler" class="section-note">
        How often ratings and lists are fetched again, and each library's Overlay check schedule. All scheduled work is under <router-link to="/system/tasks">System, Tasks</router-link>.
      </p>
      <OverlayScheduler v-else />
    </div>

    <!-- Advanced: live Kometa files (hidden until opened) -->
    <div ref="advancedCard" class="section-card advanced-card">
      <div class="section-header">
        <button type="button" class="section-toggle" @click="showAdvanced = !showAdvanced">
          <span class="section-chev" :class="{ open: showAdvanced }">›</span>
          <h2>Advanced</h2>
        </button>
      </div>
      <p v-if="!showAdvanced" class="section-note">Live Kometa files <span class="beta-badge" title="Beta: works, but may still have small issues. Please report anything odd.">Beta</span>: overlay files another tool keeps rewriting (like UMTK), re-imported automatically.</p>
      <template v-else>
        <h3 class="advanced-sub">Live Kometa files <span class="beta-badge" title="Beta: works, but may still have small issues. Please report anything odd.">Beta</span></h3>
        <LiveKometaFiles @changed="loadConfigs" @open-overlay="openOverlayById" />
      </template>
    </div>

    <Teleport to="body">
    <!-- Teleported so it centers on the window, not the page area (Quirk #23). -->
    <div v-if="showEditor && selectedConfig" class="modal-overlay">
      <div class="editor-modal">
        <div class="editor-header">
          <div>
            <h2>Edit overlay</h2>
            <div class="editor-name-row">
              <input v-model="selectedConfig.name" class="config-name-input" placeholder="Overlay name..." />
              <span v-if="liveSources[selectedConfig.id]" class="live-badge" :class="{ paused: !liveSources[selectedConfig.id]?.enabled }" :title="liveTitle(liveSources[selectedConfig.id]!)">
                {{ liveSources[selectedConfig.id]?.enabled ? 'Live' : 'Live · paused' }}
              </span>
              <div v-if="hasStreamingBadge" class="region-selector">
                <span class="region-label">Streaming region</span>
                <select v-model="selectedConfig.streaming_region" class="region-select">
                  <option v-for="r in STREAMING_REGIONS" :key="r.code" :value="r.code">{{ r.label }}</option>
                </select>
              </div>
            </div>
            <label class="notes-field">
              <span>Notes &amp; credits</span>
              <textarea v-model="selectedConfig.notes" rows="1" maxlength="4000"
                placeholder="e.g. This overlay is for ratings, imported from https://github.com/"></textarea>
            </label>
            <p v-if="liveSources[selectedConfig.id]" class="live-note">
              Kept in sync with {{ liveFileName(liveSources[selectedConfig.id]!) }}: its layers are replaced when that file changes. "Show overlay when" rules you add here are kept.
            </p>
          </div>
          <button class="btn-close" title="Close" @click="closeEditor">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
          </button>
        </div>

        <div class="editor-body">
          <div class="editor-columns">
            <!-- Left: Elements -->
            <div class="elements-column">
              <div class="elements-header">
                <div class="elements-title-row">
                  <div class="left-tabs" role="tablist">
                    <button type="button" role="tab" :class="{ on: leftTab === 'layers' }" @click="leftTab = 'layers'">
                      <span class="step">1</span> Layers <span class="elements-count">{{ selectedConfig.elements.length }}</span>
                    </button>
                    <button type="button" role="tab" :class="{ on: leftTab === 'sets' }" @click="leftTab = 'sets'">
                      <span class="step">2</span> Badge sets <span class="elements-count">{{ badgeSetCount }}</span>
                    </button>
                    <button type="button" role="tab" :class="{ on: leftTab === 'when' }" @click="leftTab = 'when'">
                      <span class="step">3</span> Show overlay when <span class="elements-count">{{ selectedConfig.conditions?.length || 0 }}</span>
                    </button>
                  </div>
                  <div v-if="leftTab === 'layers'" class="add-menu-wrap">
                    <button class="btn-add-main" @click="showAddMenu = !showAddMenu">
                      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                      Add layer
                    </button>
                    <div v-if="showAddMenu" class="menu-backdrop" @click="showAddMenu = false"></div>
                    <div v-if="showAddMenu" class="add-menu">
                      <div v-for="section in ADD_MENU" :key="section.title" class="add-menu-section">
                        <div class="add-menu-title">{{ section.title }}</div>
                        <button v-for="item in section.items" :key="item.type" class="add-menu-item" @click="addElement(item.type)">
                          <span class="add-menu-dot" :style="{ background: elementTypeColor(item.type) }"></span>
                          <span class="add-menu-label">{{ cardWords(item.label) }}</span>
                          <span class="add-menu-hint" :title="needsServerHere(item.type) ? NEEDS_SERVER_TITLE : undefined">{{ needsServerHere(item.type) ? 'Needs a media server' : cardWords(item.hint) }}</span>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
                <div v-if="leftTab === 'layers' && selectedConfig.elements.length > 3" class="elements-toolbar">
                  <input aria-label="Find a layer" v-model="elementFilter" class="elements-search" type="search" placeholder="Find a layer..." />
                  <button class="btn-link" @click="setAllExpanded(true)">Expand all</button>
                  <button class="btn-link" @click="setAllExpanded(false)">Collapse all</button>
                </div>
              </div>

              <template v-if="leftTab === 'layers'">
              <p v-if="selectedConfig.elements.length > 1" class="layer-hint">Top of the list is drawn on top.</p>

              <div v-if="selectedConfig.elements.length === 0" class="empty-elements">
                <strong>This overlay is empty.</strong><br />
                Click <strong>Add layer</strong> and pick a badge that changes with each movie (like 4K or Atmos),
                or your own image or text. Each layer you add shows up on the preview on the right.
              </div>
              <div v-else-if="filteredElements.length === 0" class="empty-elements">
                No layers match "{{ elementFilter }}".
              </div>

              <div v-else class="elements-list">
                <div
                  v-for="{ element, idx } in displayElements"
                  :key="elementKey(element)"
                  :data-el-key="elementKey(element)"
                  class="element-card"
                  :class="{ 'element-hovered': hoveredElementIdx === idx, 'element-collapsed': !isExpanded(element), 'element-dimmed': !visibleElements.has(idx) }"
                  @mouseenter="hoveredElementIdx = idx"
                  @mouseleave="hoveredElementIdx = null"
                >
                  <div class="element-header" @click="toggleExpanded(element)">
                    <div class="element-header-left">
                      <svg class="element-chevron" :class="{ open: isExpanded(element) }" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="9 6 15 12 9 18"/></svg>
                      <span class="element-index" title="Layer (1 = top)">{{ selectedConfig.elements.length - idx }}</span>
                      <span class="element-dot" :style="{ background: elementTypeColor(element.type) }"></span>
                      <div class="element-title">
                        <input
                          v-if="renamingKey === elementKey(element)"
                          v-model="renameDraft"
                          class="element-rename"
                          :placeholder="cardWords(elementNoun(element))"
                          @click.stop
                          @keyup.enter="commitRename(element)"
                          @keyup.esc.stop="renamingKey = null"
                          @blur="commitRename(element)"
                        />
                        <span v-else class="element-name" title="Double-click to rename" @dblclick.stop="startRename(element)">
                          {{ element.name || cardWords(elementNoun(element)) }}
                          <button type="button" class="rename-btn" title="Rename" @click.stop="startRename(element)">✎</button>
                        </span>
                        <span class="element-summary">
                          {{ cardWords(elementPlace(element)) }} · {{ elementWhen(element) }}<template v-if="element.group"> · in set "{{ element.group }}"</template>
                        </span>
                      </div>
                      <span v-if="needsServerHere(element.type)" class="element-hidden" :title="NEEDS_SERVER_TITLE">needs a media server</span>
                      <span v-if="layerWarnings(element).length" class="element-warn" :title="layerWarnings(element).join('\n')">⚠</span>
                      <span v-if="!visibleElements.has(idx)" class="element-hidden" title="Not drawn for the movie or values used in the preview">not on this preview</span>
                    </div>
                    <div class="element-actions" @click.stop>
                      <button class="btn-mini" :disabled="idx === selectedConfig.elements.length - 1" @click="moveElement(idx, 1)" title="Move up (drawn above the ones below it)">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 15 12 9 18 15"/></svg>
                      </button>
                      <button class="btn-mini" :disabled="idx === 0" @click="moveElement(idx, -1)" title="Move down (drawn under the ones above it)">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
                      </button>
                      <button class="btn-mini" @click="duplicateElement(idx)" title="Duplicate">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                      </button>
                      <button class="btn-mini danger" @click="removeElement(idx)" title="Remove element">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                      </button>
                    </div>
                  </div>

                  <div v-if="isExpanded(element)" class="element-fields">
                    <ul v-if="layerWarnings(element).length" class="warn-list">
                      <li v-for="w in layerWarnings(element)" :key="w">⚠ {{ w }}</li>
                    </ul>
                    <div class="el-tabs">
                      <button type="button" :class="{ on: tabOf(element) === 'look' }" @click="setTab(element, 'look')">Look</button>
                      <button type="button" :class="{ on: tabOf(element) === 'position' }" @click="setTab(element, 'position')">Position</button>
                      <button type="button" :class="{ on: tabOf(element) === 'when' }" @click="setTab(element, 'when')">
                        Show when<span v-if="element.conditions?.length" class="el-tab-count">{{ element.conditions.length }}</span>
                      </button>
                    </div>

                    <p v-if="tabOf(element) === 'position' && element.type === 'blur'" class="look-help">A blur covers the whole poster; it has no position.</p>
                    <template v-else-if="tabOf(element) === 'position'">
                      <OverlayPositionEditor v-if="!element.queue" :element="element" :shape="selectedConfig?.shape" />
                      <OverlayStackEditor :element="element" :elements="selectedConfig!.elements" :shape="selectedConfig?.shape" :visible="visibleElements" />
                    </template>
                    <OverlayRulesEditor v-else-if="tabOf(element) === 'when'" :element="element" />

                    <template v-else>
                    <p v-if="element.box_only" class="look-help">A plain box with no text or image (a Kometa "backdrop"). Set its color and size below; without a color or border it draws nothing.</p>
                    <p v-else-if="TYPE_HELP[element.type]" class="look-help">{{ cardWords(TYPE_HELP[element.type] || '') }}</p>
                    <!-- Video Badge (+ legacy resolution_badge) -->
                    <template v-if="element.type === 'video_badge' || element.type === 'resolution_badge'">
                      <div class="look-sec"><div class="look-sec-title">What it shows</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>Show the movie's</span>
                        <select v-model="element.metadata_field">
                          <option value="video_resolution">Video Resolution</option>
                          <option value="video_codec">Video Codec</option>
                        </select>
                      </label>
                      </div></div>
                      <div class="field-full badge-assets-section look-sec">
                        <div class="look-sec-title">For each value</div>
                        <p class="look-sec-help">Choose what to draw for each value: an image, your own text, or nothing.</p>
                        <div class="badge-asset-rows">
                          <div v-for="val in withOther(getValuesForField(element.metadata_field || 'video_resolution'))" :key="val" class="badge-asset-item">
                            <div class="badge-asset-row">
                              <span class="badge-value-label">{{ badgeValueLabel(val) }}</span>
                              <select
                                :value="getBadgeMode(element, val)"
                                @change="setBadgeMode(element, val, ($event.target as HTMLSelectElement).value)"
                                class="badge-mode-select"
                              >
                                <option value="none">None</option>
                                <option value="text">Text</option>
                                <option value="image">Image</option>
                                <option value="url">URL</option>
                                <option value="asset">Simposter Asset</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'text'"
                                type="text"
                                :value="getBadgeText(element, val)"
                                @input="setBadgeText(element, val, ($event.target as HTMLInputElement).value)"
                                :placeholder="val.toUpperCase()"
                                class="badge-text-input"
                              />
                              <select
                                v-if="getBadgeMode(element, val) === 'image'"
                                :value="getBadgeAsset(element, val) || ''"
                                @change="setBadgeAsset(element, val, ($event.target as HTMLSelectElement).value || undefined)"
                                class="badge-asset-select"
                              >
                                <option value="">Pick an image...</option>
                                <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'url'"
                                type="url"
                                :value="getBadgeUrl(element, val)"
                                @input="setBadgeUrl(element, val, ($event.target as HTMLInputElement).value)"
                                @change="setBadgeUrl(element, val, normalizeBadgeUrl(($event.target as HTMLInputElement).value)); prefetchBadgeUrl(normalizeBadgeUrl(($event.target as HTMLInputElement).value))"
                                @keyup.enter="($event.target as HTMLInputElement).blur()"
                                placeholder="https://..."
                                class="badge-url-input"
                              />
                            </div>
                            <div v-if="['image', 'url', 'asset'].includes(getBadgeMode(element, val))" class="badge-image-overrides">
                              <label>Scale
                                <input type="number" :value="getBadgeScale(element, val)" @input="setBadgeScale(element, val, ($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" />
                              </label>
                              <label>Anchor
                                <select :value="getBadgeAnchor(element, val)" @change="setBadgeAnchor(element, val, ($event.target as HTMLSelectElement).value)">
                                  <option value="top-left">Top Left</option>
                                  <option value="top-center">Top Center</option>
                                  <option value="top-right">Top Right</option>
                                  <option value="center-left">Center Left</option>
                                  <option value="center">Center</option>
                                  <option value="center-right">Center Right</option>
                                  <option value="bottom-left">Bottom Left</option>
                                  <option value="bottom-center">Bottom Center</option>
                                  <option value="bottom-right">Bottom Right</option>
                                </select>
                              </label>
                            </div>
                          </div>
                        </div>
                      </div>
                      <template v-if="hasBadgeTextMode(element)">
                        <div class="look-sec"><div class="look-sec-title">Text style</div><div class="look-sec-grid">
                        <label>
                          <span>Font Size (px)</span>
                          <input type="number" v-model.number="element.font_size" min="8" max="200" step="1" />
                        </label>
                        <label>
                          <span>Font Color</span>
                          <div class="color-input-wrap">
                            <input type="color" v-model="element.font_color" class="color-picker" />
                            <input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" />
                          </div>
                        </label>
                        <label class="field-full">
                          <span>Font Family</span>
                          <select v-model="element.font_family">
                            <optgroup label="System Fonts">
                              <option value="Arial">Arial</option>
                              <option value="Helvetica">Helvetica</option>
                              <option value="Times New Roman">Times New Roman</option>
                              <option value="Georgia">Georgia</option>
                              <option value="Verdana">Verdana</option>
                              <option value="Courier New">Courier New</option>
                              <option value="Impact">Impact</option>
                            </optgroup>
                            <optgroup v-if="fonts.length > 0" label="Custom Fonts">
                              <option v-for="f in fonts" :key="f" :value="f">{{ f }}</option>
                            </optgroup>
                          </select>
                        </label>
                        <label class="field-full">
                          <span>Text Align</span>
                          <div class="align-btn-group">
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'left' }" @click="element.text_align = 'left'">Left</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'center' }" @click="element.text_align = 'center'">Center</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'right' }" @click="element.text_align = 'right'">Right</button>
                          </div>
                        </label>
                        </div></div>
                      </template>
                    </template>

                    <!-- Audio Badge (+ legacy codec_badge) -->
                    <template v-if="element.type === 'audio_badge' || element.type === 'codec_badge'">
                      <div class="look-sec"><div class="look-sec-title">What it shows</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>Show the movie's</span>
                        <select v-model="element.metadata_field">
                          <option value="audio_codec">Audio Codec</option>
                          <option value="audio_channels">Audio Channels</option>
                          <option value="audio_language">Audio Language</option>
                        </select>
                      </label>
                      </div></div>
                      <div class="field-full badge-assets-section look-sec">
                        <div class="look-sec-title">For each value</div>
                        <p class="look-sec-help">Choose what to draw for each value: an image, your own text, or nothing.</p>
                        <div class="badge-asset-rows">
                          <div v-for="val in withOther(getValuesForField(element.metadata_field || 'audio_codec'))" :key="val" class="badge-asset-item">
                            <div class="badge-asset-row">
                              <span class="badge-value-label">{{ badgeValueLabel(val) }}</span>
                              <select
                                :value="getBadgeMode(element, val)"
                                @change="setBadgeMode(element, val, ($event.target as HTMLSelectElement).value)"
                                class="badge-mode-select"
                              >
                                <option value="none">None</option>
                                <option value="text">Text</option>
                                <option value="image">Image</option>
                                <option value="url">URL</option>
                                <option value="asset">Simposter Asset</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'text'"
                                type="text"
                                :value="getBadgeText(element, val)"
                                @input="setBadgeText(element, val, ($event.target as HTMLInputElement).value)"
                                :placeholder="val.toUpperCase()"
                                class="badge-text-input"
                              />
                              <select
                                v-if="getBadgeMode(element, val) === 'image'"
                                :value="getBadgeAsset(element, val) || ''"
                                @change="setBadgeAsset(element, val, ($event.target as HTMLSelectElement).value || undefined)"
                                class="badge-asset-select"
                              >
                                <option value="">Pick an image...</option>
                                <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'url'"
                                type="url"
                                :value="getBadgeUrl(element, val)"
                                @input="setBadgeUrl(element, val, ($event.target as HTMLInputElement).value)"
                                @change="setBadgeUrl(element, val, normalizeBadgeUrl(($event.target as HTMLInputElement).value)); prefetchBadgeUrl(normalizeBadgeUrl(($event.target as HTMLInputElement).value))"
                                @keyup.enter="($event.target as HTMLInputElement).blur()"
                                placeholder="https://..."
                                class="badge-url-input"
                              />
                            </div>
                            <div v-if="['image', 'url', 'asset'].includes(getBadgeMode(element, val))" class="badge-image-overrides">
                              <label>Scale
                                <input type="number" :value="getBadgeScale(element, val)" @input="setBadgeScale(element, val, ($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" />
                              </label>
                              <label>Anchor
                                <select :value="getBadgeAnchor(element, val)" @change="setBadgeAnchor(element, val, ($event.target as HTMLSelectElement).value)">
                                  <option value="top-left">Top Left</option>
                                  <option value="top-center">Top Center</option>
                                  <option value="top-right">Top Right</option>
                                  <option value="center-left">Center Left</option>
                                  <option value="center">Center</option>
                                  <option value="center-right">Center Right</option>
                                  <option value="bottom-left">Bottom Left</option>
                                  <option value="bottom-center">Bottom Center</option>
                                  <option value="bottom-right">Bottom Right</option>
                                </select>
                              </label>
                            </div>
                          </div>
                        </div>
                      </div>
                      <template v-if="hasBadgeTextMode(element)">
                        <div class="look-sec"><div class="look-sec-title">Text style</div><div class="look-sec-grid">
                        <label>
                          <span>Font Size (px)</span>
                          <input type="number" v-model.number="element.font_size" min="8" max="200" step="1" />
                        </label>
                        <label>
                          <span>Font Color</span>
                          <div class="color-input-wrap">
                            <input type="color" v-model="element.font_color" class="color-picker" />
                            <input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" />
                          </div>
                        </label>
                        <label class="field-full">
                          <span>Font Family</span>
                          <select v-model="element.font_family">
                            <optgroup label="System Fonts">
                              <option value="Arial">Arial</option>
                              <option value="Helvetica">Helvetica</option>
                              <option value="Times New Roman">Times New Roman</option>
                              <option value="Georgia">Georgia</option>
                              <option value="Verdana">Verdana</option>
                              <option value="Courier New">Courier New</option>
                              <option value="Impact">Impact</option>
                            </optgroup>
                            <optgroup v-if="fonts.length > 0" label="Custom Fonts">
                              <option v-for="f in fonts" :key="f" :value="f">{{ f }}</option>
                            </optgroup>
                          </select>
                        </label>
                        <label class="field-full">
                          <span>Text Align</span>
                          <div class="align-btn-group">
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'left' }" @click="element.text_align = 'left'">Left</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'center' }" @click="element.text_align = 'center'">Center</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'right' }" @click="element.text_align = 'right'">Right</button>
                          </div>
                        </label>
                        </div></div>
                      </template>
                    </template>

                    <!-- Edition Badge -->
                    <template v-if="element.type === 'edition_badge'">
                      <div class="field-full badge-assets-section look-sec">
                        <div class="look-sec-title">For each value</div>
                        <p class="look-sec-help">Choose what to draw for each value: an image, your own text, or nothing.</p>
                        <div class="badge-asset-rows">
                          <div v-for="val in withOther(EDITION_VALUES)" :key="val" class="badge-asset-item">
                            <div class="badge-asset-row">
                              <span class="badge-value-label">{{ badgeValueLabel(val) }}</span>
                              <select
                                :value="getBadgeMode(element, val)"
                                @change="setBadgeMode(element, val, ($event.target as HTMLSelectElement).value)"
                                class="badge-mode-select"
                              >
                                <option value="none">None</option>
                                <option value="text">Text</option>
                                <option value="image">Image</option>
                                <option value="url">URL</option>
                                <option value="asset">Simposter Asset</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'text'"
                                type="text"
                                :value="getBadgeText(element, val)"
                                @input="setBadgeText(element, val, ($event.target as HTMLInputElement).value)"
                                :placeholder="val.toUpperCase()"
                                class="badge-text-input"
                              />
                              <select
                                v-if="getBadgeMode(element, val) === 'image'"
                                :value="getBadgeAsset(element, val) || ''"
                                @change="setBadgeAsset(element, val, ($event.target as HTMLSelectElement).value || undefined)"
                                class="badge-asset-select"
                              >
                                <option value="">Pick an image...</option>
                                <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
                              </select>
                              <input
                                v-if="getBadgeMode(element, val) === 'url'"
                                type="url"
                                :value="getBadgeUrl(element, val)"
                                @input="setBadgeUrl(element, val, ($event.target as HTMLInputElement).value)"
                                @change="setBadgeUrl(element, val, normalizeBadgeUrl(($event.target as HTMLInputElement).value)); prefetchBadgeUrl(normalizeBadgeUrl(($event.target as HTMLInputElement).value))"
                                @keyup.enter="($event.target as HTMLInputElement).blur()"
                                placeholder="https://..."
                                class="badge-url-input"
                              />
                            </div>
                            <div v-if="['image', 'url', 'asset'].includes(getBadgeMode(element, val))" class="badge-image-overrides">
                              <label>Scale
                                <input type="number" :value="getBadgeScale(element, val)" @input="setBadgeScale(element, val, ($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" />
                              </label>
                              <label>Anchor
                                <select :value="getBadgeAnchor(element, val)" @change="setBadgeAnchor(element, val, ($event.target as HTMLSelectElement).value)">
                                  <option value="top-left">Top Left</option>
                                  <option value="top-center">Top Center</option>
                                  <option value="top-right">Top Right</option>
                                  <option value="center-left">Center Left</option>
                                  <option value="center">Center</option>
                                  <option value="center-right">Center Right</option>
                                  <option value="bottom-left">Bottom Left</option>
                                  <option value="bottom-center">Bottom Center</option>
                                  <option value="bottom-right">Bottom Right</option>
                                </select>
                              </label>
                            </div>
                          </div>
                        </div>
                      </div>
                      <template v-if="hasBadgeTextMode(element)">
                        <div class="look-sec"><div class="look-sec-title">Text style</div><div class="look-sec-grid">
                        <label>
                          <span>Font Size (px)</span>
                          <input type="number" v-model.number="element.font_size" min="8" max="200" step="1" />
                        </label>
                        <label>
                          <span>Font Color</span>
                          <div class="color-input-wrap">
                            <input type="color" v-model="element.font_color" class="color-picker" />
                            <input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" />
                          </div>
                        </label>
                        <label class="field-full">
                          <span>Font Family</span>
                          <select v-model="element.font_family">
                            <optgroup label="System Fonts">
                              <option value="Arial">Arial</option>
                              <option value="Helvetica">Helvetica</option>
                              <option value="Times New Roman">Times New Roman</option>
                              <option value="Georgia">Georgia</option>
                              <option value="Verdana">Verdana</option>
                              <option value="Courier New">Courier New</option>
                              <option value="Impact">Impact</option>
                            </optgroup>
                            <optgroup v-if="fonts.length > 0" label="Custom Fonts">
                              <option v-for="f in fonts" :key="f" :value="f">{{ f }}</option>
                            </optgroup>
                          </select>
                        </label>
                        <label class="field-full">
                          <span>Text Align</span>
                          <div class="align-btn-group">
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'left' }" @click="element.text_align = 'left'">Left</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'center' }" @click="element.text_align = 'center'">Center</button>
                            <button type="button" :class="{ active: (element.text_align || 'center') === 'right' }" @click="element.text_align = 'right'">Right</button>
                          </div>
                        </label>
                        </div></div>
                      </template>
                    </template>

                    <!-- Streaming Platform Badge -->
                    <template v-if="element.type === 'streaming_platform_badge'">
                      <div class="field-full badge-assets-section look-sec">
                        <div class="look-sec-title">For each value</div>
                        <p class="look-sec-help">Choose what to draw for each value: an image, your own text, or nothing.</p>
                        <!-- Default row (applies to all platforms unless overridden) -->
                        <div class="badge-override-section">
                          <span class="badge-override-section-label">Default</span>
                          <div class="badge-compact-row">
                            <span class="badge-compact-label badge-default-label">All platforms</span>
                            <select :value="getBadgeMode(element, '__other__')" @change="setBadgeMode(element, '__other__', ($event.target as HTMLSelectElement).value)" class="badge-compact-mode">
                              <option value="none">None</option><option value="text">Text</option><option value="image">Image</option><option value="url">URL</option><option value="asset">Simposter Asset</option>
                            </select>
                            <template v-if="['image','url','asset'].includes(getBadgeMode(element,'__other__'))">
                              <select v-if="getBadgeMode(element,'__other__')==='image'" :value="getBadgeAsset(element,'__other__')||''" @change="setBadgeAsset(element,'__other__',($event.target as HTMLSelectElement).value||undefined)" class="badge-compact-flex"><option value="">Pick an image...</option><option v-for="a in assets" :key="a.id" :value="a.id">{{a.name}}</option></select>
                              <input v-if="getBadgeMode(element,'__other__')==='url'" type="url" :value="getBadgeUrl(element,'__other__')" @input="setBadgeUrl(element,'__other__',($event.target as HTMLInputElement).value)" @change="setBadgeUrl(element,'__other__',normalizeBadgeUrl(($event.target as HTMLInputElement).value))" placeholder="https://..." class="badge-compact-flex badge-compact-url-input" />
                              <input type="number" :value="getBadgeScale(element,'__other__')" @input="setBadgeScale(element,'__other__',($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" class="badge-cr-scale" />
                              <select :value="getBadgeAnchor(element,'__other__')" @change="setBadgeAnchor(element,'__other__',($event.target as HTMLSelectElement).value)" class="badge-cr-anchor">
                                <option value="top-left">Top Left</option><option value="top-center">Top Center</option><option value="top-right">Top Right</option>
                                <option value="center-left">Center Left</option><option value="center">Center</option><option value="center-right">Center Right</option>
                                <option value="bottom-left">Bottom Left</option><option value="bottom-center">Bottom Center</option><option value="bottom-right">Bottom Right</option>
                              </select>
                            </template>
                            <input v-if="getBadgeMode(element,'__other__')==='text'" type="text" :value="getBadgeText(element,'__other__')" @input="setBadgeText(element,'__other__',($event.target as HTMLInputElement).value)" placeholder="Text override..." class="badge-compact-flex badge-text-input" />
                          </div>
                        </div>
                        <!-- Per-platform overrides -->
                        <div v-if="getExplicitOverrides(element, STREAMING_PLATFORM_VALUES).length > 0" class="badge-override-section">
                          <span class="badge-override-section-label">Overrides</span>
                          <div class="badge-compact-rows">
                            <div v-for="val in getExplicitOverrides(element, STREAMING_PLATFORM_VALUES)" :key="val" class="badge-compact-row">
                              <span class="badge-compact-label">{{ badgeValueLabel(val, STREAMING_PLATFORM_LABELS) }}</span>
                              <select :value="getBadgeMode(element, val)" @change="setBadgeMode(element, val, ($event.target as HTMLSelectElement).value)" class="badge-compact-mode">
                                <option value="none">None</option><option value="text">Text</option><option value="image">Image</option><option value="url">URL</option><option value="asset">Simposter Asset</option>
                              </select>
                              <template v-if="['image','url','asset'].includes(getBadgeMode(element,val))">
                                <select v-if="getBadgeMode(element,val)==='image'" :value="getBadgeAsset(element,val)||''" @change="setBadgeAsset(element,val,($event.target as HTMLSelectElement).value||undefined)" class="badge-compact-flex"><option value="">Pick an image...</option><option v-for="a in assets" :key="a.id" :value="a.id">{{a.name}}</option></select>
                                <input v-if="getBadgeMode(element,val)==='url'" type="url" :value="getBadgeUrl(element,val)" @input="setBadgeUrl(element,val,($event.target as HTMLInputElement).value)" @change="setBadgeUrl(element,val,normalizeBadgeUrl(($event.target as HTMLInputElement).value));prefetchBadgeUrl(normalizeBadgeUrl(($event.target as HTMLInputElement).value))" placeholder="https://..." class="badge-compact-flex badge-compact-url-input" />
                                <input type="number" :value="getBadgeScale(element,val)" @input="setBadgeScale(element,val,($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" class="badge-cr-scale" />
                                <select :value="getBadgeAnchor(element,val)" @change="setBadgeAnchor(element,val,($event.target as HTMLSelectElement).value)" class="badge-cr-anchor">
                                  <option value="top-left">Top Left</option><option value="top-center">Top Center</option><option value="top-right">Top Right</option>
                                  <option value="center-left">Center Left</option><option value="center">Center</option><option value="center-right">Center Right</option>
                                  <option value="bottom-left">Bottom Left</option><option value="bottom-center">Bottom Center</option><option value="bottom-right">Bottom Right</option>
                                </select>
                              </template>
                              <input v-if="getBadgeMode(element,val)==='text'" type="text" :value="getBadgeText(element,val)" @input="setBadgeText(element,val,($event.target as HTMLInputElement).value)" :placeholder="badgeValueLabel(val,STREAMING_PLATFORM_LABELS)" class="badge-compact-flex badge-text-input" />
                              <button type="button" class="badge-remove-override" @click="removeBadgeOverride(element, val)" title="Remove override">×</button>
                            </div>
                          </div>
                        </div>
                        <!-- Add override -->
                        <select class="badge-add-override-select" @change="addBadgeOverride(element, ($event.target as HTMLSelectElement).value); ($event.target as HTMLSelectElement).value = ''">
                          <option value="">+ Override a platform...</option>
                          <option v-for="val in getAvailableForOverride(element, STREAMING_PLATFORM_VALUES)" :key="val" :value="val">{{ badgeValueLabel(val, STREAMING_PLATFORM_LABELS) }}</option>
                        </select>
                        <!-- Slug aliases -->
                        <div class="badge-alias-section">
                          <div class="badge-override-section-label">Slug Aliases <span class="badge-alias-hint">— remap TMDb slugs to asset names</span></div>
                          <div v-for="(toSlug, fromSlug) in (element.slug_aliases || {})" :key="fromSlug" class="badge-alias-row">
                            <span class="badge-alias-from">{{ fromSlug }}</span>
                            <span class="badge-alias-arrow">→</span>
                            <span class="badge-alias-to">{{ toSlug }}</span>
                            <button type="button" class="badge-remove-override" @click="removeSlugAlias(element, fromSlug)" title="Remove alias">×</button>
                          </div>
                          <div class="badge-alias-add-row">
                            <input v-model="pendingAliasFrom" placeholder="cj-enm-studios" class="badge-alias-input" @keyup.enter="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)" />
                            <span class="badge-alias-arrow">→</span>
                            <input v-model="pendingAliasTo" placeholder="cj-entertainment-studios" class="badge-alias-input" @keyup.enter="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)" />
                            <button type="button" class="badge-alias-add-btn" :disabled="!pendingAliasFrom || !pendingAliasTo" @click="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)">Add</button>
                          </div>
                        </div>
                      </div>
                      <template v-if="hasBadgeTextMode(element)">
                        <div class="look-sec"><div class="look-sec-title">Text style</div><div class="look-sec-grid">
                        <label><span>Font Size (px)</span><input type="number" v-model.number="element.font_size" min="8" max="200" step="1" /></label>
                        <label><span>Font Color</span><div class="color-input-wrap"><input type="color" v-model="element.font_color" class="color-picker" /><input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" /></div></label>
                        <label class="field-full"><span>Font Family</span><select v-model="element.font_family"><optgroup label="System Fonts"><option value="Arial">Arial</option><option value="Helvetica">Helvetica</option><option value="Times New Roman">Times New Roman</option><option value="Georgia">Georgia</option><option value="Verdana">Verdana</option><option value="Courier New">Courier New</option><option value="Impact">Impact</option></optgroup><optgroup v-if="fonts.length > 0" label="Custom Fonts"><option v-for="f in fonts" :key="f" :value="f">{{ f }}</option></optgroup></select></label>
                        <label class="field-full"><span>Text Align</span><div class="align-btn-group"><button type="button" :class="{ active: (element.text_align||'center')==='left' }" @click="element.text_align='left'">Left</button><button type="button" :class="{ active: (element.text_align||'center')==='center' }" @click="element.text_align='center'">Center</button><button type="button" :class="{ active: (element.text_align||'center')==='right' }" @click="element.text_align='right'">Right</button></div></label>
                        </div></div>
                      </template>
                    </template>

                    <!-- Studio Badge -->
                    <template v-if="element.type === 'studio_badge'">
                      <div class="field-full badge-assets-section look-sec">
                        <div class="look-sec-title">For each value</div>
                        <p class="look-sec-help">Choose what to draw for each value: an image, your own text, or nothing.</p>
                        <!-- Default row -->
                        <div class="badge-override-section">
                          <span class="badge-override-section-label">Default</span>
                          <div class="badge-compact-row">
                            <span class="badge-compact-label badge-default-label">All studios</span>
                            <select :value="getBadgeMode(element, '__other__')" @change="setBadgeMode(element, '__other__', ($event.target as HTMLSelectElement).value)" class="badge-compact-mode">
                              <option value="none">None</option><option value="text">Text</option><option value="image">Image</option><option value="url">URL</option><option value="asset">Simposter Asset</option>
                            </select>
                            <template v-if="['image','url','asset'].includes(getBadgeMode(element,'__other__'))">
                              <select v-if="getBadgeMode(element,'__other__')==='image'" :value="getBadgeAsset(element,'__other__')||''" @change="setBadgeAsset(element,'__other__',($event.target as HTMLSelectElement).value||undefined)" class="badge-compact-flex"><option value="">Pick an image...</option><option v-for="a in assets" :key="a.id" :value="a.id">{{a.name}}</option></select>
                              <input v-if="getBadgeMode(element,'__other__')==='url'" type="url" :value="getBadgeUrl(element,'__other__')" @input="setBadgeUrl(element,'__other__',($event.target as HTMLInputElement).value)" @change="setBadgeUrl(element,'__other__',normalizeBadgeUrl(($event.target as HTMLInputElement).value))" placeholder="https://..." class="badge-compact-flex badge-compact-url-input" />
                              <input type="number" :value="getBadgeScale(element,'__other__')" @input="setBadgeScale(element,'__other__',($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" class="badge-cr-scale" />
                              <select :value="getBadgeAnchor(element,'__other__')" @change="setBadgeAnchor(element,'__other__',($event.target as HTMLSelectElement).value)" class="badge-cr-anchor">
                                <option value="top-left">Top Left</option><option value="top-center">Top Center</option><option value="top-right">Top Right</option>
                                <option value="center-left">Center Left</option><option value="center">Center</option><option value="center-right">Center Right</option>
                                <option value="bottom-left">Bottom Left</option><option value="bottom-center">Bottom Center</option><option value="bottom-right">Bottom Right</option>
                              </select>
                            </template>
                            <input v-if="getBadgeMode(element,'__other__')==='text'" type="text" :value="getBadgeText(element,'__other__')" @input="setBadgeText(element,'__other__',($event.target as HTMLInputElement).value)" placeholder="Text override..." class="badge-compact-flex badge-text-input" />
                          </div>
                        </div>
                        <!-- Per-studio overrides -->
                        <div v-if="getExplicitOverrides(element, STUDIO_VALUES).length > 0" class="badge-override-section">
                          <span class="badge-override-section-label">Overrides</span>
                          <div class="badge-compact-rows">
                            <div v-for="val in getExplicitOverrides(element, STUDIO_VALUES)" :key="val" class="badge-compact-row">
                              <span class="badge-compact-label">{{ badgeValueLabel(val, STUDIO_LABELS) }}</span>
                              <select :value="getBadgeMode(element, val)" @change="setBadgeMode(element, val, ($event.target as HTMLSelectElement).value)" class="badge-compact-mode">
                                <option value="none">None</option><option value="text">Text</option><option value="image">Image</option><option value="url">URL</option><option value="asset">Simposter Asset</option>
                              </select>
                              <template v-if="['image','url','asset'].includes(getBadgeMode(element,val))">
                                <select v-if="getBadgeMode(element,val)==='image'" :value="getBadgeAsset(element,val)||''" @change="setBadgeAsset(element,val,($event.target as HTMLSelectElement).value||undefined)" class="badge-compact-flex"><option value="">Pick an image...</option><option v-for="a in assets" :key="a.id" :value="a.id">{{a.name}}</option></select>
                                <input v-if="getBadgeMode(element,val)==='url'" type="url" :value="getBadgeUrl(element,val)" @input="setBadgeUrl(element,val,($event.target as HTMLInputElement).value)" @change="setBadgeUrl(element,val,normalizeBadgeUrl(($event.target as HTMLInputElement).value));prefetchBadgeUrl(normalizeBadgeUrl(($event.target as HTMLInputElement).value))" placeholder="https://..." class="badge-compact-flex badge-compact-url-input" />
                                <input type="number" :value="getBadgeScale(element,val)" @input="setBadgeScale(element,val,($event.target as HTMLInputElement).value)" min="0.05" max="3.0" step="0.05" placeholder="1.0" class="badge-cr-scale" />
                                <select :value="getBadgeAnchor(element,val)" @change="setBadgeAnchor(element,val,($event.target as HTMLSelectElement).value)" class="badge-cr-anchor">
                                  <option value="top-left">Top Left</option><option value="top-center">Top Center</option><option value="top-right">Top Right</option>
                                  <option value="center-left">Center Left</option><option value="center">Center</option><option value="center-right">Center Right</option>
                                  <option value="bottom-left">Bottom Left</option><option value="bottom-center">Bottom Center</option><option value="bottom-right">Bottom Right</option>
                                </select>
                              </template>
                              <input v-if="getBadgeMode(element,val)==='text'" type="text" :value="getBadgeText(element,val)" @input="setBadgeText(element,val,($event.target as HTMLInputElement).value)" :placeholder="badgeValueLabel(val,STUDIO_LABELS)" class="badge-compact-flex badge-text-input" />
                              <button type="button" class="badge-remove-override" @click="removeBadgeOverride(element, val)" title="Remove override">×</button>
                            </div>
                          </div>
                        </div>
                        <!-- Add override -->
                        <select class="badge-add-override-select" @change="addBadgeOverride(element, ($event.target as HTMLSelectElement).value); ($event.target as HTMLSelectElement).value = ''">
                          <option value="">+ Override a studio...</option>
                          <option v-for="val in getAvailableForOverride(element, STUDIO_VALUES)" :key="val" :value="val">{{ badgeValueLabel(val, STUDIO_LABELS) }}</option>
                        </select>
                        <!-- Slug aliases -->
                        <div class="badge-alias-section">
                          <div class="badge-override-section-label">Slug Aliases <span class="badge-alias-hint">— remap TMDb slugs to asset names</span></div>
                          <div v-for="(toSlug, fromSlug) in (element.slug_aliases || {})" :key="fromSlug" class="badge-alias-row">
                            <span class="badge-alias-from">{{ fromSlug }}</span>
                            <span class="badge-alias-arrow">→</span>
                            <span class="badge-alias-to">{{ toSlug }}</span>
                            <button type="button" class="badge-remove-override" @click="removeSlugAlias(element, fromSlug)" title="Remove alias">×</button>
                          </div>
                          <div class="badge-alias-add-row">
                            <input v-model="pendingAliasFrom" placeholder="cj-enm-studios" class="badge-alias-input" @keyup.enter="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)" />
                            <span class="badge-alias-arrow">→</span>
                            <input v-model="pendingAliasTo" placeholder="cj-entertainment-studios" class="badge-alias-input" @keyup.enter="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)" />
                            <button type="button" class="badge-alias-add-btn" :disabled="!pendingAliasFrom || !pendingAliasTo" @click="addSlugAlias(element, pendingAliasFrom, pendingAliasTo)">Add</button>
                          </div>
                        </div>
                      </div>
                      <template v-if="hasBadgeTextMode(element)">
                        <div class="look-sec"><div class="look-sec-title">Text style</div><div class="look-sec-grid">
                        <label><span>Font Size (px)</span><input type="number" v-model.number="element.font_size" min="8" max="200" step="1" /></label>
                        <label><span>Font Color</span><div class="color-input-wrap"><input type="color" v-model="element.font_color" class="color-picker" /><input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" /></div></label>
                        <label class="field-full"><span>Font Family</span><select v-model="element.font_family"><optgroup label="System Fonts"><option value="Arial">Arial</option><option value="Helvetica">Helvetica</option><option value="Times New Roman">Times New Roman</option><option value="Georgia">Georgia</option><option value="Verdana">Verdana</option><option value="Courier New">Courier New</option><option value="Impact">Impact</option></optgroup><optgroup v-if="fonts.length > 0" label="Custom Fonts"><option v-for="f in fonts" :key="f" :value="f">{{ f }}</option></optgroup></select></label>
                        <label class="field-full"><span>Text Align</span><div class="align-btn-group"><button type="button" :class="{ active: (element.text_align||'center')==='left' }" @click="element.text_align='left'">Left</button><button type="button" :class="{ active: (element.text_align||'center')==='center' }" @click="element.text_align='center'">Center</button><button type="button" :class="{ active: (element.text_align||'center')==='right' }" @click="element.text_align='right'">Right</button></div></label>
                        </div></div>
                      </template>
                    </template>

                    <!-- Custom Image -->
                    <template v-if="element.type === 'custom_image'">
                      <div class="look-sec"><div class="look-sec-title">Image</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>Source</span>
                        <select :value="element.image_source || ''" @change="setImageSource(element, ($event.target as HTMLSelectElement).value)">
                          <option value="">One of your images, or a link</option>
                          <option value="seerr_avatar">Seerr: avatar of whoever requested it</option>
                          <option v-if="element.placement === 'kometa'" value="streaming_network_logos">Where it streams and its network (logos side by side)</option>
                          <option v-if="element.placement === 'kometa'" value="streaming_logo">Where it streams (logo)</option>
                          <option v-if="element.placement === 'kometa'" value="network_logo">TV network (logo)</option>
                        </select>
                      </label>
                      <template v-if="isLogoSource(element)">
                        <p class="field-full look-help">The logo comes from simposter-assets: the network is TMDb's first network for a show, and the streaming service is TMDb's first subscription service in the country below. A title with no logo gets no layer.</p>
                        <label v-if="element.image_source !== 'network_logo'">
                          <span>Streaming country</span>
                          <input type="text" maxlength="2" :value="element.streaming_region || 'US'" @change="element.streaming_region = ($event.target as HTMLInputElement).value.trim().toUpperCase() || 'US'" />
                        </label>
                        <label>
                          <span>Logo width (Kometa px)</span>
                          <input type="number" v-model.number="element.logo_width" min="20" max="1000" step="10" placeholder="190" />
                        </label>
                        <label>
                          <span>Logo height (Kometa px)</span>
                          <input type="number" v-model.number="element.logo_height" min="10" max="600" step="5" placeholder="64" />
                        </label>
                        <label v-if="element.image_source === 'streaming_network_logos'">
                          <span>Gap between logos</span>
                          <input type="number" v-model.number="element.logo_gap" min="0" max="400" step="5" placeholder="40" />
                        </label>
                        <label class="field-full checkbox-inline">
                          <input type="checkbox" :checked="!!element.logo_shadow" @change="element.logo_shadow = ($event.target as HTMLInputElement).checked" />
                          <span>Soft shadow under the logos (easier to read on a light poster)</span>
                        </label>
                        <label class="field-full checkbox-inline">
                          <input type="checkbox" :checked="element.logo_fit === 'even'" @change="element.logo_fit = ($event.target as HTMLInputElement).checked ? 'even' : undefined" />
                          <span>Same size for every logo (a long wordmark and a square logo look alike; the width and height are the most it can take)</span>
                        </label>
                      </template>
                      <label v-if="element.image_source === 'seerr_avatar'" class="field-full checkbox-inline">
                        <input type="checkbox" :checked="element.avatar_round !== false" @change="element.avatar_round = ($event.target as HTMLInputElement).checked" />
                        <span>Round (cut to a circle). The avatar is 150 px square at scale 1; titles nobody requested get no image.</span>
                      </label>
                      <label v-if="!element.image_source" class="field-full">
                        <span>Image</span>
                        <select :value="element.asset_id || ''" @change="pickImageAsset(element, ($event.target as HTMLSelectElement).value)">
                          <option value="">Pick an image...</option>
                          <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }} ({{ asset.width }}x{{ asset.height }})</option>
                        </select>
                      </label>
                      <p v-if="!element.image_source && element.placement !== 'kometa' && fullShapedAsset(element)" class="field-full look-help">
                        This image is the size of a whole {{ shapeNoun }}, but here it's drawn at its own size, so it may not reach the edges.
                        <button type="button" class="btn-link" @click="element.type = 'full_cover_image'">Stretch it over the whole {{ shapeNoun }}</button>
                      </p>
                      <label>
                        <span>Max Width (px)</span>
                        <input type="number" v-model.number="element.max_width" min="0" step="10" placeholder="none" />
                      </label>
                      <label>
                        <span>Max Height (px)</span>
                        <input type="number" v-model.number="element.max_height" min="0" step="10" placeholder="none" />
                      </label>
                      <label>
                        <span>Scale{{ element.placement === 'kometa' ? ' (Kometa size)' : '' }}</span>
                        <input type="number" v-model.number="element.scale" min="0.05" max="4" step="0.05" placeholder="1.0" />
                      </label>
                      <label v-if="element.placement !== 'kometa' && !element.image_source" class="field-full">
                        <span>Image link (used when no image is picked above)</span>
                        <input type="text" :value="element.url || ''" placeholder="https://..." @change="setElementUrl(element, ($event.target as HTMLInputElement).value)" />
                      </label>
                      </div></div>
                    </template>

                    <!-- Full Cover Image -->
                    <template v-if="element.type === 'full_cover_image'">
                      <div class="look-sec"><div class="look-sec-title">Image</div><div class="look-sec-grid">
                      <p class="field-full look-help">
                        Stretched over the whole {{ shapeNoun }}.
                        <button type="button" class="btn-link" @click="element.type = 'custom_image'">Use it at its own size instead</button>
                      </p>
                      <label class="field-full">
                        <span>Image</span>
                        <select v-model="element.asset_id">
                          <option :value="undefined">Pick an image...</option>
                          <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }} ({{ asset.width }}x{{ asset.height }})</option>
                        </select>
                      </label>
                      <label class="field-full">
                        <span>Image link (used when no image is picked above)</span>
                        <input type="text" :value="element.url || ''" placeholder="https://..." @change="setElementUrl(element, ($event.target as HTMLInputElement).value)" />
                      </label>
                      </div></div>
                    </template>

                    <!-- Text Label -->
                    <template v-if="element.type === 'text_label' && !element.box_only">
                      <div class="look-sec"><div class="look-sec-title">Text</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>What it says</span>
                        <div class="text-var-row">
                          <input type="text" v-model="element.text" placeholder="Enter text, e.g. {audience_rating}" @blur="rememberTextCursor(element, $event)" />
                          <select class="text-var-select" value="" title="Insert a value that's filled in for each movie" @change="insertTextVariable(element, $event)">
                            <option value="" disabled>+ Insert value…</option>
                            <optgroup v-for="g in textVariableGroups" :key="g.group" :label="g.group">
                              <option v-for="v in g.vars" :key="v.key" :value="v.key">
                                {{ v.label }} (e.g. {{ v.example }}){{ v.note && !needsMdblist(v) && !needsMaintainerr(v) && !needsSeerr(v) ? ` · ${v.note}` : '' }}
                              </option>
                            </optgroup>
                          </select>
                        </div>
                        <small class="text-var-hint">Values in {curly braces} are filled in per movie. If a value is missing for a movie, this layer is skipped on that poster.<template v-if="!hasMdblistKey"> Ratings appear in the list once you add an MDBList API key in Settings → Overlay data.</template></small>
                      </label>
                      <div v-if="usesCountdown(element)" class="field-full countdown-row">
                        <span>Countdown to</span>
                        <DateRangeInput :model-value="element.countdown_to || ''" :range="false" :allow-yearly="true" :yearly-default="true"
                          @update:model-value="(v: unknown) => { element.countdown_to = (typeof v === 'string' && v) ? v : null }" />
                        <small class="text-var-hint">{countdown} shows the days left until this date. Posters only update when they're made again, so set a daily Overlay check for libraries that use it.</small>
                      </div>
                      </div></div>
                      <div class="look-sec"><div class="look-sec-title">Font</div><div class="look-sec-grid">
                      <label>
                        <span>Font Size{{ element.placement === 'kometa' ? ' (Kometa size)' : ' (px)' }}</span>
                        <input type="number" v-model.number="element.font_size" min="8" max="200" step="1" />
                      </label>
                      <label>
                        <span>Font Color</span>
                        <div class="color-input-wrap">
                          <input type="color" v-model="element.font_color" class="color-picker" />
                          <input type="text" v-model="element.font_color" class="color-text" placeholder="#FFFFFF" />
                        </div>
                      </label>
                      <label class="field-full">
                        <span>Font Family</span>
                        <select v-model="element.font_family">
                            <optgroup label="System Fonts">
                              <option value="Arial">Arial</option>
                              <option value="Helvetica">Helvetica</option>
                              <option value="Times New Roman">Times New Roman</option>
                              <option value="Georgia">Georgia</option>
                              <option value="Verdana">Verdana</option>
                              <option value="Courier New">Courier New</option>
                              <option value="Impact">Impact</option>
                            </optgroup>
                            <optgroup v-if="fonts.length > 0" label="Custom Fonts">
                              <option v-for="f in fonts" :key="f" :value="f">{{ f }}</option>
                            </optgroup>
                          </select>
                      </label>
                      <label class="field-full">
                        <span>Font style (variable fonts only, e.g. Bold)</span>
                        <input type="text" :value="element.font_style || ''" placeholder="Leave empty for the font's default"
                          @change="setOptionalText(element, 'font_style', ($event.target as HTMLInputElement).value)" />
                        <small class="text-var-hint">Only fonts with several built-in styles use this. The preview shows the default style.</small>
                      </label>
                      </div></div>
                      <div v-if="element.placement === 'kometa'" class="look-sec"><div class="look-sec-title">Image next to the text</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>Source</span>
                        <select :value="element.image_source || ''" @change="setImageSource(element, ($event.target as HTMLSelectElement).value)">
                          <option value="">One of your images, or a link</option>
                          <option value="seerr_avatar">Seerr: avatar of whoever requested it</option>
                          <option value="streaming_network_logos">Where it streams and its network (logos side by side)</option>
                          <option value="streaming_logo">Where it streams (logo)</option>
                          <option value="network_logo">TV network (logo)</option>
                        </select>
                      </label>
                      <template v-if="isLogoSource(element)">
                        <p class="field-full look-help">The logo comes from simposter-assets: the network is TMDb's first network for a show, and the streaming service is TMDb's first subscription service in the country below. A title with no logo gets no layer.</p>
                        <label v-if="element.image_source !== 'network_logo'">
                          <span>Streaming country</span>
                          <input type="text" maxlength="2" :value="element.streaming_region || 'US'" @change="element.streaming_region = ($event.target as HTMLInputElement).value.trim().toUpperCase() || 'US'" />
                        </label>
                        <label>
                          <span>Logo width (Kometa px)</span>
                          <input type="number" v-model.number="element.logo_width" min="20" max="1000" step="10" placeholder="190" />
                        </label>
                        <label>
                          <span>Logo height (Kometa px)</span>
                          <input type="number" v-model.number="element.logo_height" min="10" max="600" step="5" placeholder="64" />
                        </label>
                        <label v-if="element.image_source === 'streaming_network_logos'">
                          <span>Gap between logos</span>
                          <input type="number" v-model.number="element.logo_gap" min="0" max="400" step="5" placeholder="40" />
                        </label>
                        <label class="field-full checkbox-inline">
                          <input type="checkbox" :checked="!!element.logo_shadow" @change="element.logo_shadow = ($event.target as HTMLInputElement).checked" />
                          <span>Soft shadow under the logos (easier to read on a light poster)</span>
                        </label>
                        <label class="field-full checkbox-inline">
                          <input type="checkbox" :checked="element.logo_fit === 'even'" @change="element.logo_fit = ($event.target as HTMLInputElement).checked ? 'even' : undefined" />
                          <span>Same size for every logo (a long wordmark and a square logo look alike; the width and height are the most it can take)</span>
                        </label>
                      </template>
                      <label v-if="element.image_source === 'seerr_avatar'" class="field-full checkbox-inline">
                        <input type="checkbox" :checked="element.avatar_round !== false" @change="element.avatar_round = ($event.target as HTMLInputElement).checked" />
                        <span>Round (cut to a circle)</span>
                      </label>
                      <label v-if="!element.image_source" class="field-full">
                        <span>Image</span>
                        <select :value="element.asset_id" @change="setOptionalText(element, 'asset_id', ($event.target as HTMLSelectElement).value)">
                          <option value="">None</option>
                          <option v-for="asset in assets" :key="asset.id" :value="asset.id">{{ asset.name }} ({{ asset.width }}x{{ asset.height }})</option>
                        </select>
                      </label>
                      <label v-if="!element.image_source" class="field-full">
                        <span>Image link (used when no image is picked above)</span>
                        <input type="text" :value="element.url || ''" placeholder="https://..." @change="setElementUrl(element, ($event.target as HTMLInputElement).value)" />
                      </label>
                      <template v-if="element.asset_id || element.url || element.image_source">
                        <label>
                          <span>Side</span>
                          <select :value="element.addon_position || 'left'" @change="element.addon_position = ($event.target as HTMLSelectElement).value">
                            <option value="left">Left</option>
                            <option value="right">Right</option>
                            <option value="top">Above</option>
                            <option value="bottom">Below</option>
                          </select>
                        </label>
                        <label>
                          <span>Align</span>
                          <select :value="element.addon_align || 'center'" @change="element.addon_align = ($event.target as HTMLSelectElement).value">
                            <template v-if="['top', 'bottom'].includes(element.addon_position || 'left')">
                              <option value="start">Left edges</option>
                              <option value="center">Centered</option>
                              <option value="end">Right edges</option>
                            </template>
                            <template v-else>
                              <option value="start">Top edges</option>
                              <option value="center">Centered</option>
                              <option value="end">Bottom edges</option>
                            </template>
                          </select>
                        </label>
                        <label>
                          <span>Gap (Kometa px)</span>
                          <input type="number" v-model.number="element.addon_offset" min="0" max="500" step="1" />
                        </label>
                        <label>
                          <span>Image scale</span>
                          <input type="number" v-model.number="element.addon_scale" min="0.05" max="10" step="0.05" placeholder="1" />
                        </label>
                      </template>
                      </div></div>
                    </template>

                    <!-- Blur -->
                    <template v-if="element.type === 'blur'">
                      <div class="look-sec"><div class="look-sec-title">Blur</div><div class="look-sec-grid">
                      <label class="field-full">
                        <span>Strength (1-100, Kometa scale): {{ element.blur_amount || 0 }}</span>
                        <input type="range" v-model.number="element.blur_amount" min="1" max="100" step="1" />
                      </label>
                      </div></div>
                    </template>

                    <KometaPlacementEditor
                      v-if="element.type === 'text_label' || element.type === 'custom_image'"
                      :element="element"
                    />
                    </template>
                  </div>
                </div>
              </div>
              </template>

              <OverlayBadgeSets v-else-if="leftTab === 'sets'" embedded :elements="selectedConfig.elements" />
              <div v-else class="overlay-when">
                <p class="overlay-when-help">
                  Conditions for the whole overlay. When any of them doesn't match a movie, none of this overlay's layers are drawn on
                  its poster. Each layer's own "Show when" still applies on top.
                </p>
                <OverlayRulesEditor :element="selectedConfig" subject="overlay" />
              </div>
            </div>

            <!-- Right: Preview -->
            <div class="preview-column">
              <div class="preview-panel">
                <div class="preview-top-row">
                  <div class="preview-label">Preview</div>
                  <div class="preview-toggles">
                    <label class="drag-toggle" title="Draw elements that are hidden for this item faintly, so you can still see and move them">
                      <input type="checkbox" v-model="showHiddenInPreview" />
                      <span>Show skipped layers</span>
                    </label>
                    <label class="drag-toggle">
                      <input type="checkbox" v-model="dragEnabled" />
                      <span>Drag to move</span>
                    </label>
                  </div>
                </div>

                <!-- What the preview pretends the movie is -->
                <div class="preview-as">
                  <span class="preview-as-label">Preview with</span>
                  <div class="preview-mode-toggle">
                    <button :class="['mode-btn', previewMode === 'testing' && 'active']" @click="previewMode = 'testing'">Example values</button>
                    <button :class="['mode-btn', previewMode === 'item' && 'active']" @click="useRealItem">{{ previewCard ? 'A real show' : 'A real movie or show' }}</button>
                  </div>
                </div>
                <div class="preview-as">
                  <span class="preview-as-label">Made for</span>
                  <span class="preview-kind">{{ selectedConfig?.shape === 'card' ? 'Title cards (16:9 episode images)' : selectedConfig?.shape === 'thumb' ? 'Thumb art (16:9 images of the movie or show)' : 'Posters' }}</span>
                  <SiloCorners />
                </div>
                <div class="poster-search-row">
                  <button class="btn-search" @click="openMovieSearch" :disabled="posterLoading">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
                    </svg>
                    {{ selectedMovie ? selectedMovie.title : previewCard ? (previewMode === 'item' ? 'Pick a show...' : 'Use a real episode as the background...') : (previewMode === 'item' ? 'Pick a movie or show...' : 'Use a real poster as the background...') }}
                  </button>
                  <button v-if="selectedMovie" class="btn-clear-poster" @click="clearPoster" title="Clear">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
                    </svg>
                  </button>
                </div>

                <label v-if="previewCard && selectedMovie && (previewEpisodes.length || previewEpisodesLoading || previewEpisodesNote)" class="preview-value-field preview-today preview-episode">
                  <span>Episode</span>
                  <span v-if="previewEpisodesLoading" class="item-val">Loading episodes...</span>
                  <span v-else-if="previewEpisodesNote" class="item-val">{{ previewEpisodesNote }}</span>
                  <select v-else v-model="previewEpisodeKey">
                    <optgroup v-for="sg in episodeSeasons" :key="sg.season" :label="sg.season === 0 ? 'Specials' : `Season ${sg.season}`">
                      <option v-for="ep in sg.episodes" :key="ep.key" :value="ep.key">{{ episodeCode(ep) }}{{ ep.title ? ` · ${ep.title}` : '' }}</option>
                    </optgroup>
                  </select>
                </label>

                <label v-if="usesToday" class="preview-value-field preview-today">
                  <span>Pretend today is</span>
                  <input type="date" v-model="previewToday" />
                  <button v-if="previewToday" type="button" class="btn-link" @click="previewToday = ''">Use today</button>
                </label>

                <p v-if="!overlayMatchesPreview" class="overlay-off-note">
                  This overlay's own conditions don't match this preview, so nothing is drawn.
                  <button type="button" class="btn-link" @click="leftTab = 'when'">See conditions</button>
                </p>
                <Teleport to="body" :disabled="!previewBig">
                <div :class="['preview-frame', previewBig && 'is-big']" @click.self="previewBig = false">
                  <div class="preview-pop">
                    <canvas
                      ref="previewCanvas"
                      :style="{ width: PREVIEW_W + 'px', height: PREVIEW_H + 'px', cursor: dragEnabled ? (draggingIdx !== null ? 'grabbing' : 'grab') : 'default' }"
                      :class="['preview-canvas', 'silo-cut', previewWide && 'is-card wide']"
                      @mousedown="onCanvasMouseDown"
                      @mousemove="onCanvasMouseMove"
                      @mouseup="onCanvasMouseUp"
                      @mouseleave="onCanvasMouseUp"
                      @touchstart="onCanvasTouchStart"
                      @touchmove="onCanvasTouchMove"
                      @touchend="onCanvasTouchEnd"
                    ></canvas>
                    <button type="button" class="btn-preview-size" :title="previewBig ? 'Close the big preview (Esc)' : 'Enlarge the preview'" @click="previewBig = !previewBig">
                      <svg v-if="!previewBig" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>
                      <svg v-else width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                    </button>
                  </div>
                  <p v-if="previewBig" class="preview-big-hint">{{ selectedConfig?.name }}<template v-if="previewCard && previewEpisode"> · {{ selectedMovie?.title }} {{ episodeCode(previewEpisode) }}</template><template v-else-if="selectedMovie"> · {{ selectedMovie.title }}</template>. Drag layers to move them. Esc or a click outside closes it.</p>
                </div>
                </Teleport>

                <!-- Preview value switchers -->
                <div v-if="previewMode === 'item' && selectedMovie" class="preview-values item-values">
                  <label v-if="showTest('media_server')" class="preview-value-field">
                    <span>Sending to</span>
                    <select v-model="previewMediaServer">
                      <option v-for="s in settingsStore.savedMediaServers.value || []" :key="s.id" :value="s.id">{{ mediaServerLabel(s.id, settingsStore.savedMediaServers.value || []) }}</option>
                    </select>
                  </label>
                  <div v-for="[field, label] in [['video_resolution','Res'],['video_codec','VCodec'],['audio_codec','ACodec'],['audio_channels','Ch'],['audio_language','Lang'],['edition','Edition']]" :key="field" class="preview-value-field">
                    <span>{{ label }}</span>
                    <span class="item-val">{{ previewItemMetadata[(field as string)] || '—' }}</span>
                  </div>
                  <div v-if="hasStreamingBadge" class="preview-value-field">
                    <span>Platform</span>
                    <span class="item-val">{{ previewItemMetadata['streaming_platform'] || '—' }}</span>
                  </div>
                  <div v-if="hasStudioBadge" class="preview-value-field">
                    <span>Studio</span>
                    <span class="item-val">{{ previewItemMetadata['studio'] || '—' }}</span>
                  </div>
                  <div v-if="previewCard && watchedRuleNames().length" class="preview-value-field preview-value-wide">
                    <span>Watched</span>
                    <span class="item-val">{{ watchedSummary }}</span>
                  </div>
                  <div v-if="usesAwardsSeason" class="preview-value-field preview-value-wide">
                    <span>Awards</span>
                    <span class="item-val">{{ awardsSummary }}</span>
                  </div>
                  <template v-if="hasAnyRules">
                    <div class="preview-value-field">
                      <span>Labels</span>
                      <span class="item-val">{{ previewItemLabels.join(', ') || '—' }}</span>
                    </div>
                    <div class="preview-value-field preview-value-wide">
                      <span>File</span>
                      <span class="item-val item-path" :title="previewItemFilePaths.join(', ')">{{ previewItemFilePaths[0] || 'not scanned yet' }}</span>
                    </div>
                  </template>
                </div>
                <div v-else class="preview-values">
                  <label v-if="showTest('resolution')" class="preview-value-field">
                    <span>Resolution</span>
                    <select v-model="previewResolution">
                      <option v-for="v in RESOLUTION_VALUES" :key="v" :value="v">{{ v.toUpperCase() }}</option>
                    </select>
                  </label>
                  <label v-if="showTest('video_codec')" class="preview-value-field">
                    <span>Video Codec</span>
                    <select v-model="previewVideoCodec">
                      <option v-for="v in VIDEO_CODEC_VALUES" :key="v" :value="v">{{ v.toUpperCase() }}</option>
                    </select>
                  </label>
                  <label v-if="showTest('audio_codec')" class="preview-value-field">
                    <span>Audio Codec</span>
                    <select v-model="previewCodec">
                      <option v-for="v in CODEC_VALUES" :key="v" :value="v">{{ v.toUpperCase() }}</option>
                    </select>
                  </label>
                  <label v-if="showTest('audio_channels')" class="preview-value-field">
                    <span>Channels</span>
                    <select v-model="previewAudioChannels">
                      <option v-for="v in AUDIO_CHANNELS_VALUES" :key="v" :value="v">{{ v }}</option>
                    </select>
                  </label>
                  <label v-if="showTest('audio_language')" class="preview-value-field">
                    <span>Language</span>
                    <select v-model="previewAudioLanguage">
                      <option v-for="v in AUDIO_LANGUAGE_VALUES" :key="v" :value="v">{{ v.toUpperCase() }}</option>
                    </select>
                  </label>
                  <label v-if="showTest('edition')" class="preview-value-field">
                    <span>Edition</span>
                    <select v-model="previewEdition">
                      <option v-for="v in EDITION_VALUES" :key="v" :value="v">{{ v.charAt(0).toUpperCase() + v.slice(1) }}</option>
                    </select>
                  </label>
                  <label v-if="hasStreamingBadge && showTest('platform')" class="preview-value-field">
                    <span>Platform</span>
                    <select v-model="previewStreamingPlatform">
                      <option v-for="v in STREAMING_PLATFORM_VALUES" :key="v" :value="v">{{ STREAMING_PLATFORM_LABELS[v] || v }}</option>
                    </select>
                  </label>
                  <label v-if="hasStudioBadge && showTest('studio')" class="preview-value-field">
                    <span>Studio</span>
                    <select v-model="previewStudio">
                      <option v-for="v in STUDIO_VALUES" :key="v" :value="v">{{ STUDIO_LABELS[v] || v }}</option>
                    </select>
                  </label>
                  <template v-if="hasAnyRules || showAllTestValues">
                    <label v-if="showTest('labels')" class="preview-value-field">
                      <span>Labels</span>
                      <input type="text" v-model.lazy="previewLabels" placeholder="comma separated" />
                    </label>
                    <label v-if="showTest('audience_rating')" class="preview-value-field">
                      <span>Audience rating</span>
                      <input type="number" step="0.1" v-model.lazy="previewRating" />
                    </label>
                    <label v-if="showTest('critic_rating')" class="preview-value-field">
                      <span>Critic rating</span>
                      <input type="number" step="0.1" v-model.lazy="previewCriticRating" />
                    </label>
                    <label v-if="usesAwardsSeason" class="preview-value-field" title="Awards season example values: 13 nominations, then 3 won and 10 not won. A real movie or show uses Wikidata.">
                      <span>Awards ceremony</span>
                      <select v-model="previewAwardsPhase"><option value="before">20 days away</option><option value="after">Passed 40 days ago</option></select>
                    </label>
                    <label v-if="showTest('watched_by')" class="preview-value-field" title="The person a Watched by rule names. On a real title card this comes from your server.">
                      <span>Watched the episode</span>
                      <select v-model="previewWatched"><option value="no">Not yet</option><option value="yes">Yes</option></select>
                      <small class="preview-value-hint">A test value, not your server. Switch to "A real show" to use who has watched the episode.</small>
                    </label>
                    <label v-if="showTest('rt_critic')" class="preview-value-field">
                      <span>Rotten Tomatoes critics %</span>
                      <input type="number" min="0" max="100" step="1" v-model.lazy="previewRtCritic" title="60 or more is fresh" />
                    </label>
                    <label v-if="showTest('rt_audience')" class="preview-value-field">
                      <span>RT audience %</span>
                      <input type="number" min="0" max="100" step="1" v-model.lazy="previewRtAudience" title="60 or more is upright" />
                    </label>
                    <label v-if="showTest('days_since_added')" class="preview-value-field">
                      <span>Days since added</span>
                      <input type="number" min="0" step="1" v-model.lazy="previewDaysAdded" />
                    </label>
                    <label v-if="showTest('added_date')" class="preview-value-field">
                      <span>Date added</span>
                      <input type="date" v-model="previewAddedDate" />
                    </label>
                    <label v-if="showTest('release_date')" class="preview-value-field">
                      <span>Release date</span>
                      <input type="date" v-model="previewReleaseDate" />
                    </label>
                    <label v-if="showTest('removal_date')" class="preview-value-field">
                      <span>Maintainerr removal date</span>
                      <input type="date" v-model="previewRemovalDate" />
                    </label>
                    <label v-if="showTest('maintainerr_collection')" class="preview-value-field">
                      <span>Maintainerr collection</span>
                      <input type="text" v-model="previewMaintainerrCollection" placeholder="Leaving Soon" />
                    </label>
                    <label v-if="showTest('requested_by')" class="preview-value-field">
                      <span>Requested by (Seerr)</span>
                      <input type="text" v-model="previewRequestedBy" placeholder="Mom, Aunt Mary" />
                    </label>
                    <label v-if="showTest('seerr_status')" class="preview-value-field">
                      <span>Seerr status</span>
                      <select v-model="previewSeerrStatus">
                        <option value="available">Available</option>
                        <option value="partially_available">Partially available</option>
                        <option value="processing">Processing</option>
                        <option value="pending">Pending</option>
                        <option value="deleted">Deleted</option>
                      </select>
                    </label>
                    <label v-if="showTest('requested_4k')" class="preview-value-field">
                      <span>Requested in 4K</span>
                      <select v-model="previewRequested4k"><option value="yes">Yes</option><option value="no">No</option></select>
                    </label>
                    <label v-if="showTest('poster_level')" class="preview-value-field">
                      <span>Poster</span>
                      <select v-model="previewPosterLevel" :disabled="selectedConfig?.shape === 'card'">
                        <template v-if="selectedConfig?.shape === 'thumb'">
                          <option value="series">Show's thumb art</option>
                          <option value="movie">Movie's thumb art</option>
                        </template>
                        <template v-else-if="selectedConfig?.shape !== 'card'">
                          <option value="series">Series poster</option>
                          <option value="season">Season poster</option>
                          <option value="movie">Movie poster</option>
                        </template>
                        <option v-else value="episode">Title card</option>
                      </select>
                    </label>
                    <label v-if="showTest('poster_level') && previewPosterLevel === 'season'" class="preview-value-field">
                      <span>This season requested</span>
                      <select v-model="previewSeasonRequested"><option value="yes">Yes</option><option value="no">No</option></select>
                    </label>
                    <label v-if="showTest('requested_seasons')" class="preview-value-field">
                      <span>Requested seasons</span>
                      <input type="text" v-model="previewRequestedSeasons" placeholder="S1–S3, S5" />
                    </label>
                    <label v-if="showTest('days_since_request')" class="preview-value-field">
                      <span>Days since requested</span>
                      <input type="number" min="0" step="1" v-model.lazy="previewDaysSinceRequest" />
                    </label>
                    <label v-if="showTest('approved_by')" class="preview-value-field">
                      <span>Approved by</span>
                      <input type="text" v-model="previewApprovedBy" placeholder="Admin" />
                    </label>
                    <label v-if="showTest('media_server')" class="preview-value-field">
                      <span>Sending to</span>
                      <select v-model="previewMediaServer">
                        <option v-for="s in settingsStore.savedMediaServers.value || []" :key="s.id" :value="s.id">{{ mediaServerLabel(s.id, settingsStore.savedMediaServers.value || []) }}</option>
                      </select>
                    </label>
                    <label v-if="showTest('episode_flag')" class="preview-value-field">
                      <span>Premiere or finale</span>
                      <select v-model="previewEpisodeFlag">
                        <option value="">Neither</option>
                        <option>Series premiere</option>
                        <option>Season premiere</option>
                        <option>Mid-season finale</option>
                        <option>Season finale</option>
                        <option>Series finale</option>
                      </select>
                    </label>
                    <label v-if="showTest('days_since_air')" class="preview-value-field">
                      <span>Days since it aired</span>
                      <input type="number" step="1" v-model.lazy="previewDaysSinceAir" title="Below 0 before it airs" />
                    </label>
                    <label v-if="showTest('show_status')" class="preview-value-field">
                      <span>Show status</span>
                      <select v-model="previewShowStatus">
                        <option value="continuing">Continuing</option>
                        <option value="ended">Ended</option>
                        <option value="canceled">Canceled</option>
                        <option value="upcoming">Upcoming</option>
                      </select>
                    </label>
                    <label v-if="showTest('content_rating')" class="preview-value-field">
                      <span>Content rating</span>
                      <input type="text" v-model.lazy="previewContentRating" placeholder="PG-13" />
                    </label>
                    <label v-if="showTest('network')" class="preview-value-field">
                      <span>Network</span>
                      <input type="text" v-model.lazy="previewNetwork" placeholder="HBO" />
                    </label>
                    <label v-if="showTest('streaming')" class="preview-value-field">
                      <span>Streaming services</span>
                      <input type="text" v-model.lazy="previewStreaming" placeholder="Netflix, 8" title="Names or TMDb provider ids, separated by commas" />
                    </label>
                    <label v-if="showTest('filepath')" class="preview-value-field preview-value-wide">
                      <span>File path</span>
                      <input type="text" v-model.lazy="previewFilePath" placeholder="/movies/Title (2024)/Title (2024) [Bluray-2160p].mkv" />
                    </label>
                    <div v-if="configLists.length && showTest('list')" class="preview-value-field preview-value-wide">
                      <span>On lists</span>
                      <div class="preview-list-toggles">
                        <label v-for="url in configLists" :key="url" class="preview-list-toggle" :title="url">
                          <input type="checkbox" :checked="previewOnLists.has(url)" @change="togglePreviewList(url)" />
                          {{ listShortName(url) }}
                        </label>
                      </div>
                    </div>
                  </template>
                  <button type="button" class="btn-link more-values" @click="showAllTestValues = !showAllTestValues">
                    {{ showAllTestValues ? 'Only the values this overlay uses' : 'More values' }}
                  </button>
                </div>

                <div class="compare">
                  <label class="drag-toggle">
                    <input type="checkbox" v-model="showCompare" />
                    <span>Compare on several posters</span>
                  </label>
                  <div v-if="showCompare" class="compare-grid">
                    <div v-for="tile in compareTiles" :key="tile.id" class="compare-tile">
                      <canvas :ref="el => setCompareCanvas(tile.id, el)" :class="['compare-canvas', previewWide && 'is-card']" :width="PREVIEW_W" :height="PREVIEW_H"></canvas>
                      <div class="compare-label" :title="tile.label">
                        <span>{{ tile.label }}</span>
                        <button type="button" class="compare-x" title="Remove" @click="removeCompareTile(tile.id)">✕</button>
                      </div>
                    </div>
                    <button type="button" :class="['compare-add', previewWide && 'is-card']" @click="pickCompareItem">+ Add a real movie or show</button>
                  </div>
                  <p v-if="showCompare" class="compare-hint">Example posters use the example values above, with only resolution and audio changed.</p>
                </div>

                <div class="preview-info">
                  <span>{{ selectedConfig.elements.length }} layer{{ selectedConfig.elements.length !== 1 ? 's' : '' }}<template v-if="visibleElements.size !== selectedConfig.elements.length"> · {{ visibleElements.size }} drawn on this preview</template></span>
                  <span>{{ previewWide ? '2000 x 1125' : '2000 x 3000' }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="editor-footer">
          <button class="btn-secondary" @click="closeEditor">Cancel</button>
          <button class="btn-primary" :disabled="saving" @click="saveConfig">Save overlay</button>
        </div>
      </div>
    </div>
    </Teleport>

    <!-- Item Picker Modal (2-step: library → item) -->
    <Teleport to="body">
    <div v-if="showMovieSearch" class="modal-overlay" @click.self="showMovieSearch = false" style="z-index: 1100;">
      <div class="search-modal">
        <div class="search-modal-header">
          <div class="search-modal-title">
            <button v-if="previewSelectedLibrary && !tmdbMode" class="btn-back" @click="backToLibraries" title="Back to libraries">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                <polyline points="15 18 9 12 15 6"/>
              </svg>
            </button>
            <h3>{{ previewSelectedLibrary ? previewSelectedLibrary.title : (previewCard ? 'Select a TV library' : 'Select library') }}</h3>
          </div>
          <button class="btn-close" @click="showMovieSearch = false">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
          </button>
        </div>
        <div class="search-modal-body">
          <!-- Step 1: library list -->
          <template v-if="!previewSelectedLibrary">
            <div v-if="previewLibrariesLoading" class="search-empty">Loading libraries...</div>
            <div v-else-if="previewLibraries.length === 0" class="search-empty">No libraries found. Check your media servers in Settings.</div>
            <div v-else-if="shownLibraries.length === 0" class="search-empty">No TV show libraries found. A title card overlay is previewed on a show's episode.</div>
            <div v-else class="library-list">
              <button
                v-for="lib in shownLibraries"
                :key="`${lib.server || ''}:${lib.key}`"
                class="library-btn"
                @click="selectLibrary(lib)"
              >
                <span class="library-icon">{{ lib.type === 'show' ? '📺' : '🎬' }}</span>
                <span class="library-name">{{ lib.title }}</span>
                <span class="library-type">{{ lib.type === 'show' ? 'TV' : 'Movies' }}</span>
              </button>
            </div>
          </template>
          <!-- Step 2: item search -->
          <template v-else>
            <div v-if="tmdbMode" class="library-list" style="flex-direction: row; margin-bottom: 8px;">
              <button v-if="!previewCard" class="library-btn" :style="previewSelectedLibrary.type !== 'show' ? 'outline: 2px solid var(--accent, #6366f1);' : ''" @click="setTmdbType('movie')"><span class="library-name">Movies (TMDb)</span></button>
              <button class="library-btn" :style="previewSelectedLibrary.type === 'show' ? 'outline: 2px solid var(--accent, #6366f1);' : ''" @click="setTmdbType('tv')"><span class="library-name">TV Shows (TMDb)</span></button>
            </div>
            <input
              type="text"
              v-model="movieSearchTerm"
              :placeholder="tmdbMode ? 'Search TMDb (trending shown by default)...' : 'Search by title...'"
              class="search-input"
              autofocus
            />
            <div class="search-results">
              <div v-if="!moviesLoaded" class="search-empty">Loading...</div>
              <template v-else>
                <button
                  v-for="movie in movieSearchResults"
                  :key="movie.key"
                  class="search-result"
                  @click="selectMovie(movie)"
                >
                  {{ titleYear(movie.title, movie.year) }}
                </button>
                <div v-if="moviesLoaded && movieSearchResults.length === 0" class="search-empty">No items match that search.</div>
              </template>
            </div>
          </template>
        </div>
      </div>
    </div>
    </Teleport>

    <!-- Asset Upload Modal -->
    <Teleport to="body">
    <div v-if="showAssetUpload" class="modal-overlay" style="z-index: 1100;" @click.self="showAssetUpload = false">
      <div class="upload-modal">
        <div class="upload-header">
          <h3>Upload images</h3>
          <button class="btn-close" @click="showAssetUpload = false">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
          </button>
        </div>
        <div class="upload-body">
          <label>
            <span>Image files (PNG, JPG, WebP)</span>
            <input type="file" multiple accept="image/png,image/jpeg,image/webp" @change="handleFileSelect" />
          </label>
          <label v-if="uploadFiles.length <= 1">
            <span>Image name</span>
            <input type="text" v-model="uploadFileName" placeholder="e.g., 4K badge" />
          </label>
          <p v-else class="upload-many">{{ uploadFiles.length }} images. Each is named after its file: {{ uploadFiles.map(fileStem).join(', ') }}.</p>
        </div>
        <div class="upload-footer">
          <button class="btn-secondary" @click="showAssetUpload = false">Cancel</button>
          <button class="btn-primary" @click="uploadAsset" :disabled="uploading || !uploadFiles.length">
            {{ uploading ? 'Uploading...' : uploadFiles.length > 1 ? `Upload ${uploadFiles.length} images` : 'Upload' }}
          </button>
        </div>
      </div>
    </div>
    </Teleport>
    <ImpactPanel
      v-if="impactState && selectedConfig"
      :impact="impactState"
      :name="selectedConfig.name"
      :busy="saving"
      @later="performSave('none')"
      @now="saveAndSend"
      @close="impactState = null"
    />
    <OverlayRefreshPrompt
      v-if="refreshPrompt"
      :config-id="refreshPrompt.configId"
      :config-name="refreshPrompt.configName"
      :groups="refreshPrompt.groups"
      @close="refreshPrompt = null"
    />
    <StarterOverlaysModal v-if="showStarters" :kind="overlayKind" :focus="starterFocus" @close="showStarters = false; starterFocus = undefined; loadStarterUpdates()" @added="onStarterAdded" />
    <KometaImportModal v-if="showKometaImport" @close="showKometaImport = false" @imported="onKometaImported" />
    <OverlayImportModal v-if="showOverlayImport" @close="showOverlayImport = false" @imported="onOverlayImported" />
    <OverlayShareModal v-if="shareTarget" :ids="shareTarget.ids" :title="shareTarget.title" @close="shareTarget = null" />
    <OverlaySubmitModal v-if="submitTarget" :id="submitTarget.id" :name="submitTarget.name || submitTarget.id" :notes="submitTarget.notes" :shape="submitTarget.shape" @close="submitTarget = null" />
  </div>
</template>

<style scoped>
.overlay-manager { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
.overlay-manager > * { margin-top: 0; margin-bottom: 0; }
.section-note a { color: var(--accent); }
.kind-switch { display: flex; align-self: flex-start; gap: 2px; padding: 2px; border: 1px solid var(--border); border-radius: var(--radius-md); }
.kind-switch a { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 32px; padding: 0 var(--space-3); border-radius: var(--radius-sm); font-size: var(--fs-small); color: var(--text-secondary); text-decoration: none; }
.kind-switch a.on { background: var(--surface-soft); color: var(--text-primary); font-weight: 600; }
.kind-switch a span { font-size: var(--fs-meta); color: var(--text-secondary); }
.ov-layout { display: grid; grid-template-columns: minmax(280px, 380px) minmax(0, 1fr); gap: var(--space-4); align-items: start; }
@media (max-width: 1000px) { .ov-layout { grid-template-columns: minmax(0, 1fr); } }
.list-canvas { display: block; width: 100%; max-width: 300px; height: auto !important; aspect-ratio: 2 / 3; border-radius: var(--radius-md); border: 1px solid var(--border); }
.list-canvas.wide { aspect-ratio: 16 / 9; }
.list-note { margin: 0; font-size: var(--fs-meta); color: var(--text-secondary); }
.notes-head { margin: var(--space-2) 0 0; font-size: var(--fs-small); color: var(--text-primary); }
.header-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; justify-content: flex-end; }
.section-card { background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; padding: 1.5rem; display: flex; flex-direction: column; gap: 1rem; }
.section-header { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.section-header h2 { margin: 0; color: var(--text-primary, #fff); font-size: var(--fs-title); font-weight: 600; }

.btn-primary-sm { display: flex; align-items: center; gap: 0.35rem; padding: 0.4rem 0.8rem; background: var(--accent, #3dd6b7); color: var(--accent-contrast); border: none; border-radius: 6px; cursor: pointer; font-size: var(--fs-small); font-weight: 500; }
.btn-primary-sm:hover { opacity: 0.9; }
.btn-secondary-sm { display: flex; align-items: center; gap: 0.35rem; padding: 0.4rem 0.8rem; background: transparent; color: var(--text-secondary, #aaa); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; cursor: pointer; font-size: var(--fs-small); font-weight: 500; }
.btn-secondary-sm:hover { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }

.loading, .empty-state { padding: 2rem; text-align: center; color: var(--text-secondary, #aaa); font-size: var(--fs-body); }

.configs-list { display: flex; flex-direction: column; gap: 0.6rem; min-width: 0; }
.btn-act { padding: 0.35rem 0.75rem; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-small); font-weight: 500; }
.btn-act:hover { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.menu-wrap { position: relative; }
.drop-menu { position: absolute; right: 0; top: calc(100% + 6px); z-index: 41; min-width: 280px; background: var(--surface, #1b1f2a); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45); padding: 0.35rem; display: flex; flex-direction: column; transform-origin: top right; }
.drop-menu.small { min-width: 170px; }
.drop-menu > button { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 0.5rem 0.65rem; background: none; border: none; border-radius: 6px; color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-small); text-align: left; }
.drop-menu > button span { color: var(--text-secondary, #9aa4b2); font-size: var(--fs-caption); }
.drop-menu > button:hover { background: rgba(255, 255, 255, 0.06); }
.drop-menu > button.danger { color: #f87171; }
.menu-sep { height: 1px; background: var(--border, #2a2f3e); margin: 0.25rem 0; }
.config-item { display: flex; flex-direction: column; gap: 0.35rem; padding: 0.7rem 0.8rem 0.75rem; background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; transition: background 0.15s, border-color 0.15s; min-width: 0; }
.config-item:hover { background: rgba(255, 255, 255, 0.04); }
.config-item.picked { border-color: rgba(61, 214, 183, 0.45); }
.config-item.current { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 8%, transparent); }
/* An open ... menu sits above the sections below it (a hover lift would
   otherwise trap it under them). */
.config-item.menu-open { position: relative; z-index: 45; transform: none !important; }
/* v2.1.1-beta.12: tick, name and buttons share the top row, so the buttons
   no longer float in the middle of a tall card. */
.config-top { display: flex; align-items: flex-start; gap: 0.6rem; }
.config-title { flex: 1; min-width: 0; }
.config-actions { display: flex; align-items: center; gap: 0.35rem; flex-shrink: 0; }
.share-check { width: 18px; height: 18px; margin: 0.1rem 0 0; flex-shrink: 0; cursor: pointer; accent-color: var(--accent, #3dd6b7); }
.config-name { padding: 0; background: none; border: none; text-align: left; cursor: pointer; font-family: inherit; display: flex; align-items: center; gap: 0.4rem; min-width: 0; color: var(--text-primary, #fff); font-weight: 600; font-size: var(--fs-body); line-height: 1.3; }
.config-name-text { min-width: 0; overflow-wrap: anywhere; }
.config-meta { color: var(--text-secondary, #777); font-size: var(--fs-meta); margin-top: 1px; }
.config-used { margin-top: 2px; font-size: var(--fs-caption); color: var(--accent, #3dd6b7); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; cursor: default; }
.config-used.unused { color: var(--text-secondary, #8b95a7); font-style: italic; }
.config-update { display: inline-flex; align-items: center; gap: 0.35rem; margin-top: 0.35rem; padding: 0.15rem 0.5rem; border-radius: 999px; border: 1px solid rgba(245, 184, 74, 0.45); background: rgba(245, 184, 74, 0.1); color: #f5b84a; font-size: var(--fs-caption); font-weight: 600; cursor: pointer; }
.config-update:hover { background: rgba(245, 184, 74, 0.2); }
.config-update-dot { width: 6px; height: 6px; border-radius: 50%; background: #f5b84a; }
:root[data-theme='light'] .config-update { color: #8a5a00; border-color: rgba(176, 116, 0, 0.5); }
.live-badge { display: inline-flex; flex-shrink: 0; align-items: center; gap: 0.3rem; padding: 0.1rem 0.45rem; border-radius: 999px; font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; vertical-align: middle; color: #3dd6b7; background: rgba(61, 214, 183, 0.12); border: 1px solid rgba(61, 214, 183, 0.45); cursor: help; }
.live-badge::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.live-badge.paused { color: var(--text-secondary, #8b95a7); background: rgba(255, 255, 255, 0.05); border-color: var(--border, #2a2f3e); }
.live-note { margin: 0.4rem 0 0; font-size: var(--fs-meta); color: var(--text-secondary, #8b95a7); }
.config-notes { font-size: var(--fs-meta); line-height: 1.45; color: var(--text-secondary); white-space: pre-line; overflow-wrap: anywhere; }
.config-notes a { color: var(--accent, #3dd6b7); text-decoration: none; }
.config-notes a:hover { text-decoration: underline; }
/* The header's left side takes the free width, so the notes box isn't squeezed to the name field's width. */
.editor-header > div:first-child { flex: 1; min-width: 0; margin-right: 1rem; }
.notes-field { display: flex; flex-direction: column; gap: 0.25rem; margin-top: 0.5rem; max-width: 1100px; }
.notes-field span { font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); font-weight: 500; }
.notes-field textarea { padding: 0.4rem 0.55rem; background: rgba(255, 255, 255, 0.05); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); font-family: inherit; resize: vertical; }
.notes-field textarea:focus { outline: none; border-color: var(--accent, #3dd6b7); }

.btn-icon { display: flex; align-items: center; justify-content: center; width: 28px; height: 28px; padding: 0; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-secondary, #aaa); cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.btn-icon:hover { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.btn-icon.danger:hover { border-color: #f87171; color: #f87171; }

.images-card { position: relative; transition: border-color 0.15s, background-color 0.15s; }
.images-card.dragging { border-color: var(--accent, #3dd6b7); border-style: dashed; background: color-mix(in srgb, var(--accent, #3dd6b7) 6%, var(--surface, #1a1f2e)); }
.images-count { font-size: var(--fs-small); color: var(--text-secondary, #888); font-weight: 500; }
.drop-hint { text-align: center; padding: 0.75rem; border-radius: 8px; color: var(--accent, #3dd6b7); font-weight: 600; font-size: var(--fs-body); pointer-events: none; }
.upload-many { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.assets-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 0.75rem; }
.asset-item { position: relative; background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; padding: 0.5rem; display: flex; flex-direction: column; gap: 0.4rem; }
.asset-item.unused { border-style: dashed; }
/* Checkerboard behind each image, so white or see-through badges show. */
.asset-thumb-wrap { height: 96px; border-radius: 6px; overflow: hidden; background-color: #1d2333; background-image: linear-gradient(45deg, #262d40 25%, transparent 25%, transparent 75%, #262d40 75%), linear-gradient(45deg, #262d40 25%, transparent 25%, transparent 75%, #262d40 75%); background-size: 16px 16px; background-position: 0 0, 8px 8px; }
.asset-thumbnail { width: 100%; height: 100%; object-fit: contain; display: block; }
.asset-use { color: var(--text-secondary, #9aa4b2); font-size: var(--fs-caption); }
.asset-item.unused .asset-use { color: #fbbf24; }
.btn-tile-delete { margin-top: auto; padding: 0.3rem; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-secondary, #aaa); cursor: pointer; font-size: var(--fs-caption); }
.btn-tile-delete:hover { border-color: rgba(248, 113, 113, 0.6); color: #f87171; }
.asset-info { display: flex; flex-direction: column; }
.asset-name { color: var(--text-primary, #fff); font-size: var(--fs-small); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.asset-meta { color: var(--text-secondary, #777); font-size: var(--fs-caption); }


/* Modals */
.modal-overlay { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.7); display: flex; align-items: center; justify-content: center; z-index: 1000; backdrop-filter: blur(2px); }

.editor-modal { background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 14px; width: 96vw; max-width: 1760px; height: 94vh; max-height: 94vh; display: flex; flex-direction: column; overflow: hidden; }
.editor-header { display: flex; justify-content: space-between; align-items: flex-start; padding: 1.25rem 1.5rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.editor-header h2 { margin: 0 0 0.4rem 0; color: var(--text-primary, #fff); font-size: var(--fs-title); }
.editor-name-row { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.config-name-input { flex: 1; min-width: 160px; max-width: 420px; padding: 0.45rem 0.6rem; background: rgba(255, 255, 255, 0.05); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.config-name-input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.region-selector { display: flex; align-items: center; gap: 0.4rem; white-space: nowrap; }
.region-label { color: var(--text-secondary, #888); font-size: var(--fs-meta); font-weight: 500; }
.region-select { padding: 0.4rem 0.5rem; background: rgba(255, 255, 255, 0.05); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); cursor: pointer; }
.region-select:focus { outline: none; border-color: var(--accent, #3dd6b7); }

.btn-close { background: none; border: none; color: var(--text-secondary, #aaa); cursor: pointer; padding: 4px; border-radius: 4px; transition: color 0.2s; }
.btn-close:hover { color: var(--text-primary, #fff); }

.editor-body { flex: 1; overflow-y: auto; padding: 1.25rem; }
.editor-columns { display: grid; grid-template-columns: minmax(0, 1fr) 440px; gap: 1.25rem; align-items: start; }

/* Elements column */
.elements-column { display: flex; flex-direction: column; gap: 0.75rem; min-width: 0; }
.elements-header { display: flex; flex-direction: column; gap: 0.5rem; margin-bottom: 0.25rem; }
.elements-title-row { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.elements-count { font-size: var(--fs-caption); font-weight: 600; color: var(--text-secondary, #aaa); background: rgba(255, 255, 255, 0.07); border-radius: 10px; padding: 0.05rem 0.45rem; }

.add-menu-wrap { position: relative; }
.btn-add-main { display: flex; align-items: center; gap: 0.35rem; padding: 0.35rem 0.75rem; background: rgba(61, 214, 183, 0.1); border: 1px solid rgba(61, 214, 183, 0.3); border-radius: 6px; color: var(--accent, #3dd6b7); cursor: pointer; font-size: var(--fs-meta); font-weight: 600; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.btn-add-main:hover { background: rgba(61, 214, 183, 0.2); }
.menu-backdrop { position: fixed; inset: 0; z-index: 40; }
.add-menu { position: absolute; right: 0; top: calc(100% + 6px); z-index: 41; width: 300px; background: var(--surface, #1b1f2a); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45); padding: 0.35rem; }
.add-menu-section + .add-menu-section { border-top: 1px solid var(--border, #2a2f3e); margin-top: 0.3rem; padding-top: 0.3rem; }
.add-menu-title { font-size: var(--fs-caption); text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary, #888); padding: 0.25rem 0.5rem; }
.add-menu-item { display: grid; grid-template-columns: 10px auto 1fr; align-items: center; gap: 0.5rem; width: 100%; padding: 0.4rem 0.5rem; background: transparent; border: none; border-radius: 5px; color: var(--text-primary, #fff); cursor: pointer; text-align: left; font-size: var(--fs-small); }
.add-menu-item:hover { background: rgba(61, 214, 183, 0.1); }
.add-menu-dot { width: 8px; height: 8px; border-radius: 50%; }
.add-menu-label { font-weight: 600; white-space: nowrap; }
.add-menu-hint { color: var(--text-secondary, #888); font-size: var(--fs-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.elements-toolbar { display: flex; align-items: center; gap: 0.5rem; }
.elements-search { flex: 1; min-width: 0; padding: 0.35rem 0.55rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); }
.elements-search:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.btn-link { background: none; border: none; padding: 0.2rem 0.3rem; color: var(--accent, #3dd6b7); cursor: pointer; font-size: var(--fs-meta); white-space: nowrap; }
.btn-link:hover { text-decoration: underline; }

.empty-elements { padding: 2rem; text-align: center; color: var(--text-secondary, #aaa); font-size: var(--fs-body); }

.elements-list { display: flex; flex-direction: column; gap: 0.6rem; }
.element-card { background: rgba(255, 255, 255, 0.015); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; padding: 0.55rem 0.7rem; transition: border-color 0.15s; }
.element-card.element-hovered { border-color: rgba(61, 214, 183, 0.4); }
.element-card.element-dimmed .element-header-left { opacity: 0.6; }

.element-header { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; cursor: pointer; user-select: none; }
.element-card:not(.element-collapsed) .element-header { margin-bottom: 0.6rem; }
.element-header-left { display: flex; align-items: center; gap: 0.5rem; min-width: 0; flex: 1; }
.element-chevron { flex-shrink: 0; color: var(--text-secondary, #888); transition: transform 0.15s; }
.element-chevron.open { transform: rotate(90deg); }
.element-title { display: flex; flex-direction: column; min-width: 0; }
.element-summary { font-size: var(--fs-caption); color: var(--text-secondary, #888); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.element-actions { display: flex; gap: 0.15rem; flex-shrink: 0; opacity: 0.55; transition: opacity 0.15s; }
.element-card:hover .element-actions { opacity: 1; }
.btn-mini { display: flex; align-items: center; justify-content: center; width: 22px; height: 22px; padding: 0; background: transparent; border: 1px solid transparent; border-radius: 4px; color: var(--text-secondary, #888); cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.btn-mini:hover:not(:disabled) { border-color: var(--border, #2a2f3e); color: var(--text-primary, #fff); background: rgba(255, 255, 255, 0.05); }
.btn-mini.danger:hover:not(:disabled) { border-color: #f87171; color: #f87171; background: rgba(248, 113, 113, 0.1); }
.btn-mini:disabled { opacity: 0.3; cursor: default; }
.element-index { display: flex; align-items: center; justify-content: center; width: 20px; height: 20px; background: rgba(255, 255, 255, 0.08); border-radius: 50%; color: var(--text-secondary, #aaa); font-size: var(--fs-caption); font-weight: 600; }


.advanced-sub { margin: 0.6rem 0 0.4rem; font-size: var(--fs-body); color: var(--text-primary, #fff); }
.look-help { grid-column: 1 / -1; margin: 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); line-height: 1.4; }
.element-dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
.section-toggle { display: flex; align-items: center; gap: 0.45rem; background: none; border: none; padding: 0; cursor: pointer; color: inherit; }
.section-chev { display: inline-block; transition: transform 0.15s; color: var(--text-secondary, #888); font-size: var(--fs-title); }
.section-chev.open { transform: rotate(90deg); }
.section-note { margin: 0.25rem 0 0; font-size: var(--fs-meta); color: var(--text-secondary, #888); }
.preview-as { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 0.4rem; }
.preview-as-label { font-size: var(--fs-meta); color: var(--text-secondary, #888); }
.preview-kind { font-size: var(--fs-meta); color: var(--text-primary, inherit); font-weight: 600; }
/* v1.9.149: Poster / Title card / Thumb art tabs get their own full row under
   the header, sized like the Settings tabs (they were a tiny segmented toggle). */
.more-values { grid-column: 1 / -1; justify-self: start; font-size: var(--fs-caption); }
.el-tabs { grid-column: 1 / -1; display: flex; gap: 0.25rem; border-bottom: 1px solid var(--border, #2a2f3e); margin-bottom: 0.2rem; }
.el-tabs button { padding: 0.35rem 0.7rem; background: none; border: none; border-bottom: 2px solid transparent; margin-bottom: -1px; color: var(--text-secondary, #888); font-size: var(--fs-meta); cursor: pointer; }
.el-tabs button:hover { color: var(--text-primary, #fff); }
.el-tabs button.on { color: var(--accent, #3dd6b7); border-bottom-color: var(--accent, #3dd6b7); font-weight: 600; }
.el-tab-count { display: inline-block; margin-left: 0.3rem; padding: 0 0.35rem; border-radius: 8px; background: rgba(61, 214, 183, 0.15); font-size: var(--fs-caption); }
.text-var-row { display: flex; gap: 0.4rem; align-items: stretch; }
.text-var-row input { flex: 1; min-width: 0; }
.text-var-select { flex: 0 0 auto; max-width: 13rem; background-color: var(--surface-soft, #141824); color-scheme: dark; }
:root[data-theme='light'] .text-var-select { color-scheme: light; }
.text-var-select option, .text-var-select optgroup { background: var(--surface, #1b1f2a); color: var(--text-primary, #fff); }
.text-var-hint { font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.element-rename { width: 100%; max-width: 22rem; padding: 0.2rem 0.4rem; background: rgba(255, 255, 255, 0.06); border: 1px solid var(--accent, #3dd6b7); border-radius: 5px; color: var(--text-primary, #fff); font-size: var(--fs-small); font-weight: 600; }
.rename-btn { margin-left: 0.3rem; padding: 0 0.2rem; background: none; border: none; color: var(--text-secondary, #888); font-size: var(--fs-meta); cursor: pointer; opacity: 0; }
.element-header:hover .rename-btn, .rename-btn:focus { opacity: 1; }
.rename-btn:hover { color: var(--accent, #3dd6b7); }
.overlay-when { display: flex; flex-direction: column; gap: 0.6rem; }
.overlay-when-help { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, #aaa); line-height: 1.45; }
.overlay-off-note { margin: 0; padding: 0.45rem 0.6rem; border: 1px solid rgba(251, 191, 36, 0.35); background: rgba(251, 191, 36, 0.07); border-radius: 6px; color: #fbbf24; font-size: var(--fs-caption); }
.left-tabs { display: flex; gap: 0.25rem; }
.left-tabs button { display: flex; align-items: center; gap: 0.4rem; padding: 0.4rem 0.75rem; background: none; border: none; border-bottom: 2px solid transparent; color: var(--text-secondary, #888); font-size: var(--fs-body); font-weight: 600; cursor: pointer; }
.left-tabs button:hover { color: var(--text-primary, #fff); }
.left-tabs button.on { color: var(--text-primary, #fff); border-bottom-color: var(--accent, #3dd6b7); }
.left-tabs .step { display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border-radius: 50%; background: rgba(255, 255, 255, 0.08); font-size: var(--fs-caption); }
.left-tabs button.on .step { background: var(--accent, #3dd6b7); color: var(--accent-contrast); }
.layer-hint { margin: 0 0 0.4rem; font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.element-fields { display: grid; grid-template-columns: repeat(2, 1fr); gap: 0.55rem; }
.element-fields label { display: flex; flex-direction: column; gap: 0.2rem; }
.element-fields label.field-full { grid-column: 1 / -1; }
.element-fields label span { color: var(--text-secondary, #888); font-size: var(--fs-caption); font-weight: 500; }
.countdown-row { display: flex; flex-direction: column; gap: 4px; }
.countdown-row > span { color: var(--text-secondary, #888); font-size: var(--fs-caption); font-weight: 500; }
.element-fields input, .element-fields select { padding: 0.35rem 0.45rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-primary, #fff); font-size: var(--fs-small); }
.element-fields input:focus, .element-fields select:focus { outline: none; border-color: var(--accent, #3dd6b7); }

.element-name { font-size: var(--fs-meta); color: var(--text-primary, #fff); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.element-hidden { flex-shrink: 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); border: 1px dashed var(--border, #2a2f3e); border-radius: 4px; padding: 0.05rem 0.35rem; }
.preview-value-wide { grid-column: 1 / -1; }
.preview-list-toggles { display: flex; flex-wrap: wrap; gap: 0.3rem 0.8rem; }
.preview-list-toggle { display: flex; align-items: center; gap: 0.3rem; font-size: var(--fs-meta); color: var(--text-primary, #fff); cursor: pointer; }
.preview-value-field input { min-width: 0; }
.item-path { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; direction: rtl; text-align: left; }
.field-full { grid-column: 1 / -1; }

.color-input-wrap { display: flex; gap: 0.35rem; align-items: stretch; }
.color-picker { width: 32px; height: 28px; padding: 1px; border: 1px solid var(--border, #2a2f3e); border-radius: 4px; background: transparent; cursor: pointer; flex-shrink: 0; }
.color-picker::-webkit-color-swatch-wrapper { padding: 1px; }
.color-picker::-webkit-color-swatch { border: none; border-radius: 2px; }
.color-text { flex: 1; min-width: 0; padding: 0.35rem 0.45rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-primary, #fff); font-size: var(--fs-meta); font-family: var(--font-mono); }

/* Badge assets mapping */
.badge-assets-section { display: flex; flex-direction: column; gap: 0.4rem; }
/* Look tab: each group of settings in its own titled box */
.look-sec { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 0.5rem; padding: 0.6rem 0.7rem 0.7rem; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 8px; background: rgba(255, 255, 255, 0.015); }
.look-sec-title { font-size: var(--fs-caption); font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent, #3dd6b7); }
.look-sec-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.55rem; }
.element-fields label.checkbox-inline { flex-direction: row; align-items: center; gap: 0.5rem; }
.element-fields label.checkbox-inline input { width: auto; flex: none; }
.look-sec-help { margin: -0.2rem 0 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); }

/* Compact badge rows for streaming/studio (override-based layout) */
.badge-override-section { display: flex; flex-direction: column; gap: 4px; margin-bottom: 6px; }
.badge-override-section-label { font-size: var(--fs-caption); font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary, #666); }
.badge-default-label { color: var(--text-primary, #ccc) !important; font-style: normal !important; }
.badge-compact-rows { display: flex; flex-direction: column; gap: 3px; }
.badge-compact-row { display: flex; align-items: center; gap: 6px; min-height: 26px; }
.badge-compact-label {
  min-width: 90px;
  max-width: 90px;
  text-align: right;
  font-size: var(--fs-caption);
  color: var(--text-secondary, #aaa);
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 0;
}
.badge-compact-mode {
  width: 90px;
  flex-shrink: 0;
  padding: 0.2rem 0.3rem;
  background: rgba(255,255,255,0.04);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  color: var(--text-primary, #fff);
  font-size: var(--fs-caption);
}
.badge-compact-mode:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-cr-scale {
  width: 50px;
  flex-shrink: 0;
  padding: 0.2rem 0.25rem;
  background: rgba(255,255,255,0.04);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  color: var(--text-primary, #fff);
  font-size: var(--fs-caption);
  text-align: center;
}
.badge-cr-scale:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-cr-anchor {
  width: 110px;
  flex-shrink: 0;
  padding: 0.2rem 0.3rem;
  background: rgba(255,255,255,0.04);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  color: var(--text-primary, #fff);
  font-size: var(--fs-caption);
}
.badge-cr-anchor:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-compact-flex {
  flex: 1;
  min-width: 0;
  padding: 0.2rem 0.3rem;
  background: rgba(255,255,255,0.04);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  color: var(--text-primary, #fff);
  font-size: var(--fs-caption);
}
.badge-compact-flex:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-compact-url-input { font-family: var(--font-mono); }
.badge-compact-url-input:focus { border-color: #10b981; }
.badge-remove-override {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  padding: 0;
  background: transparent;
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 3px;
  color: var(--text-secondary, #888);
  font-size: var(--fs-body);
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.badge-remove-override:hover { background: rgba(239,68,68,0.15); border-color: #ef4444; color: #ef4444; }
.badge-add-override-select {
  width: 100%;
  margin-top: 4px;
  padding: 0.3rem 0.4rem;
  background: rgba(255,255,255,0.03);
  border: 1px dashed rgba(255,255,255,0.15);
  border-radius: 4px;
  color: var(--text-secondary, #888);
  font-size: var(--fs-caption);
  cursor: pointer;
  transition: border-color 0.15s;
}
.badge-add-override-select:hover { border-color: var(--accent, #3dd6b7); color: var(--text-primary, #fff); }
.badge-add-override-select:focus { outline: none; border-color: var(--accent, #3dd6b7); }

/* Slug alias editor */
.badge-alias-section { margin-top: 6px; display: flex; flex-direction: column; gap: 3px; }
.badge-alias-hint { font-weight: 400; text-transform: none; letter-spacing: 0; color: var(--text-secondary, #666); font-style: italic; }
.badge-alias-row { display: flex; align-items: center; gap: 6px; }
.badge-alias-from { font-size: var(--fs-caption); color: var(--text-secondary, #aaa); font-family: var(--font-mono); min-width: 0; }
.badge-alias-to { font-size: var(--fs-caption); color: var(--accent, #3dd6b7); font-family: var(--font-mono); min-width: 0; }
.badge-alias-arrow { color: var(--text-secondary, #555); font-size: var(--fs-caption); flex-shrink: 0; }
.badge-alias-add-row { display: flex; align-items: center; gap: 6px; margin-top: 2px; }
.badge-alias-input { flex: 1; min-width: 0; padding: 0.2rem 0.3rem; background: rgba(255,255,255,0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); font-family: var(--font-mono); }
.badge-alias-input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-alias-add-btn { flex-shrink: 0; padding: 0.2rem 0.5rem; background: rgba(61,214,183,0.1); border: 1px solid rgba(61,214,183,0.3); border-radius: 4px; color: var(--accent, #3dd6b7); font-size: var(--fs-caption); cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.badge-alias-add-btn:hover:not(:disabled) { background: rgba(61,214,183,0.2); border-color: var(--accent, #3dd6b7); }
.badge-alias-add-btn:disabled { opacity: 0.35; cursor: not-allowed; }

.badge-asset-rows { display: flex; flex-direction: column; gap: 0.4rem; }
.badge-asset-item { display: flex; flex-direction: column; gap: 0.25rem; }
.badge-asset-row { display: flex; align-items: center; gap: 0.4rem; }
.badge-image-overrides { display: flex; align-items: center; gap: 0.6rem; padding-left: 76px; }
.badge-image-overrides label { display: flex; align-items: center; gap: 0.3rem; color: var(--text-secondary, #888); font-size: var(--fs-caption); }
.badge-image-overrides input[type="number"] { width: 4.5rem; padding: 0.25rem 0.35rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.badge-image-overrides select { padding: 0.25rem 0.35rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.badge-image-overrides input:focus, .badge-image-overrides select:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-value-label { color: var(--text-secondary, #aaa); font-size: var(--fs-caption); font-weight: 600; min-width: 80px; text-align: right; }
.badge-mode-select { width: 68px; flex-shrink: 0; padding: 0.3rem 0.3rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.badge-asset-select { flex: 1; padding: 0.3rem 0.4rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.badge-text-input { flex: 1; padding: 0.3rem 0.4rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.badge-text-input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.badge-url-input { flex: 1; padding: 0.3rem 0.4rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); font-family: var(--font-mono); }
.badge-url-input:focus { outline: none; border-color: #10b981; }
.badge-asset-row select:focus { outline: none; border-color: var(--accent, #3dd6b7); }

/* Text align button group */
.align-btn-group { display: flex; gap: 0; border-radius: 5px; overflow: hidden; border: 1px solid var(--border, #2a2f3e); }
.align-btn-group button { flex: 1; padding: 0.3rem 0.5rem; background: rgba(255, 255, 255, 0.04); border: none; border-right: 1px solid var(--border, #2a2f3e); color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-caption); font-weight: 500; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.align-btn-group button:last-child { border-right: none; }
.align-btn-group button:hover { background: rgba(255, 255, 255, 0.08); color: var(--text-primary, #fff); }
.align-btn-group button.active { background: rgba(61, 214, 183, 0.15); color: var(--accent, #3dd6b7); font-weight: 600; }

/* Preview column */
.preview-column { position: sticky; top: 0; }
.preview-panel { background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border, #2a2f3e); border-radius: 10px; padding: 0.75rem; display: flex; flex-direction: column; gap: 0.5rem; overflow-y: auto; max-height: calc(94vh - 170px); }

.preview-top-row { display: flex; justify-content: space-between; align-items: center; }
.preview-label { color: var(--text-secondary, #888); font-size: var(--fs-meta); font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }

.preview-toggles { display: flex; align-items: center; gap: 0.75rem; }
.drag-toggle { display: flex; align-items: center; gap: 0.35rem; cursor: pointer; user-select: none; }
.drag-toggle input[type="checkbox"] { width: 14px; height: 14px; accent-color: var(--accent, #3dd6b7); cursor: pointer; }
.drag-toggle span { color: var(--text-secondary, #888); font-size: var(--fs-caption); }

/* Poster search */
.poster-search-row { display: flex; gap: 0.3rem; }
.btn-search { flex: 1; display: flex; align-items: center; gap: 0.35rem; padding: 0.3rem 0.5rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 5px; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-caption); text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; transition: border-color 0.15s; }
.btn-search:hover { border-color: var(--accent, #3dd6b7); color: var(--text-primary, #fff); }
.btn-search:disabled { opacity: 0.5; cursor: wait; }
.btn-search svg { flex-shrink: 0; }

.btn-clear-poster { display: flex; align-items: center; justify-content: center; width: 24px; height: 24px; padding: 0; background: transparent; border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-secondary, #888); cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; flex-shrink: 0; }
.btn-clear-poster:hover { border-color: #f87171; color: #f87171; }

.preview-mode-toggle { display: flex; flex-shrink: 0; border: 1px solid var(--border, #2a2f3e); border-radius: 4px; overflow: hidden; }
.mode-btn { padding: 0 0.45rem; height: 24px; background: transparent; border: none; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-caption); font-weight: 500; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.mode-btn.active { background: var(--accent, #3dd6b7); color: var(--accent-contrast); }
.mode-btn:not(.active):hover { background: rgba(255,255,255,0.06); color: var(--text-primary,#fff); }

.preview-frame { display: flex; justify-content: center; background: rgba(0, 0, 0, 0.3); border-radius: 6px; padding: 0.5rem; }
.preview-canvas { border-radius: 4px; display: block; }
.preview-pop { position: relative; }
.btn-preview-size { position: absolute; top: 6px; right: 6px; display: flex; align-items: center; justify-content: center; width: 26px; height: 26px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.25); border-radius: 6px; background: rgba(0, 0, 0, 0.55); color: #fff; cursor: pointer; opacity: 0.75; transition: opacity 0.15s, background-color 0.15s; }
.btn-preview-size:hover { opacity: 1; background: rgba(0, 0, 0, 0.8); }
.preview-frame.is-big { position: fixed; inset: 0; z-index: 1300; flex-direction: column; align-items: center; justify-content: center; gap: 0.6rem; padding: 1rem; border-radius: 0; background: rgba(5, 7, 12, 0.82); backdrop-filter: blur(6px); }
.preview-frame.is-big .preview-canvas { border-radius: 8px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.6); }
.preview-frame.is-big .btn-preview-size { top: 10px; right: 10px; width: 32px; height: 32px; opacity: 0.9; }
.preview-big-hint { margin: 0; color: rgba(255, 255, 255, 0.7); font-size: var(--fs-caption); text-align: center; }
@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .preview-frame.is-big { animation: preview-dim 0.22s ease-out; }
  :root[data-motion='on'] .preview-frame.is-big .preview-pop { animation: preview-zoom 0.28s cubic-bezier(0.2, 0.8, 0.2, 1); }
}
@keyframes preview-dim { from { background-color: rgba(5, 7, 12, 0); backdrop-filter: blur(0); } }
@keyframes preview-zoom { from { opacity: 0; transform: scale(0.9); } }

/* Preview value switchers */
.preview-values { display: grid; grid-template-columns: 1fr 1fr; gap: 0.4rem; }
.preview-value-field { display: flex; flex-direction: column; gap: 0.15rem; }
.preview-value-field span { color: var(--text-secondary, #666); font-size: var(--fs-caption); font-weight: 500; }
.preview-value-field select { padding: 0.25rem 0.35rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); }
.preview-value-hint { color: var(--text-secondary, #888); font-size: var(--fs-caption); line-height: 1.3; }
.preview-value-field select:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.preview-value-field input[type='date'] { padding: 0.25rem 0.35rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 4px; color: var(--text-primary, #fff); font-size: var(--fs-caption); color-scheme: dark; }
:root[data-theme='light'] .preview-value-field input[type='date'] { color-scheme: light; }
.preview-today { flex-direction: row; align-items: center; gap: 0.4rem; margin: 0.35rem 0; }
.preview-episode select { flex: 1; min-width: 0; }

.element-warn { color: #fbbf24; font-size: var(--fs-body); cursor: help; flex-shrink: 0; }
.warn-list { grid-column: 1 / -1; margin: 0; padding: 0.4rem 0.6rem; list-style: none; border: 1px solid rgba(251, 191, 36, 0.35); background: rgba(251, 191, 36, 0.07); border-radius: 6px; color: #fbbf24; font-size: var(--fs-meta); line-height: 1.45; }
.compare { display: flex; flex-direction: column; gap: 0.4rem; }
.compare-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.4rem; }
.compare-tile { display: flex; flex-direction: column; gap: 0.2rem; min-width: 0; }
.compare-canvas { width: 100%; height: auto; aspect-ratio: 2 / 3; border-radius: 4px; background: rgba(0, 0, 0, 0.3); display: block; }
.compare-canvas.is-card, .compare-add.is-card { aspect-ratio: 16 / 9; }
.compare-label { display: flex; align-items: center; gap: 0.2rem; font-size: var(--fs-caption); color: var(--text-secondary, #aaa); min-width: 0; }
.compare-label span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.compare-x { background: none; border: none; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-caption); padding: 0 0.15rem; }
.compare-x:hover { color: #f87171; }
.compare-add { aspect-ratio: 2 / 3; border: 1px dashed var(--border, #3a4050); border-radius: 4px; background: transparent; color: var(--accent, #3dd6b7); font-size: var(--fs-caption); cursor: pointer; padding: 0.4rem; }
.compare-hint { margin: 0; font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.preview-info { display: flex; justify-content: space-between; color: var(--text-secondary, #666); font-size: var(--fs-caption); }

.editor-footer { display: flex; justify-content: flex-end; gap: 0.75rem; padding: 1rem 1.5rem; border-top: 1px solid var(--border, #2a2f3e); }

.btn-secondary { padding: 0.55rem 1.1rem; background: transparent; color: var(--text-secondary, #aaa); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; cursor: pointer; font-size: var(--fs-body); }
.btn-secondary:hover { border-color: var(--text-secondary, #aaa); }

.btn-primary { padding: 0.55rem 1.1rem; background: var(--accent, #3dd6b7); color: var(--accent-contrast); border: none; border-radius: 6px; cursor: pointer; font-size: var(--fs-body); font-weight: 500; }
.btn-primary:hover { opacity: 0.9; }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }

/* Item values read-only display */
.item-values .preview-value-field { flex-direction: row; align-items: center; justify-content: space-between; background: rgba(255,255,255,0.03); border: 1px solid var(--border,#2a2f3e); border-radius: 4px; padding: 0.2rem 0.4rem; }
.item-val { color: var(--accent, #3dd6b7); font-size: var(--fs-caption); font-weight: 600; }

/* Item picker modal */
.search-modal { background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; width: 90%; max-width: 440px; max-height: 70vh; display: flex; flex-direction: column; overflow: hidden; }
.search-modal-header { display: flex; justify-content: space-between; align-items: center; padding: 1rem 1.25rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.search-modal-title { display: flex; align-items: center; gap: 0.5rem; }
.search-modal-header h3 { margin: 0; color: var(--text-primary, #fff); font-size: var(--fs-lead); }
.btn-back { display: flex; align-items: center; justify-content: center; width: 26px; height: 26px; padding: 0; background: rgba(255,255,255,0.05); border: 1px solid var(--border,#2a2f3e); border-radius: 5px; color: var(--text-secondary,#888); cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.btn-back:hover { border-color: var(--accent,#3dd6b7); color: var(--accent,#3dd6b7); }
.library-list { display: flex; flex-direction: column; gap: 0.4rem; }
.library-btn { display: flex; align-items: center; gap: 0.6rem; padding: 0.6rem 0.8rem; background: rgba(255,255,255,0.03); border: 1px solid var(--border,#2a2f3e); border-radius: 7px; color: var(--text-primary,#fff); cursor: pointer; font-size: var(--fs-body); text-align: left; transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s; }
.library-btn:hover { border-color: var(--accent,#3dd6b7); background: rgba(61,214,183,0.07); }
.library-icon { font-size: var(--fs-lead); }
.library-name { flex: 1; font-weight: 500; }
.library-type { font-size: var(--fs-caption); color: var(--text-secondary,#888); background: rgba(255,255,255,0.06); border-radius: 3px; padding: 0.1rem 0.35rem; }
.search-modal-body { padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem; overflow: hidden; }
.search-input { padding: 0.5rem 0.6rem; background: rgba(255, 255, 255, 0.05); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.search-input:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.search-results { overflow-y: auto; max-height: 45vh; display: flex; flex-direction: column; gap: 2px; }
.search-result { display: block; width: 100%; text-align: left; padding: 0.5rem 0.6rem; background: transparent; border: none; border-radius: 5px; color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-body); transition: background 0.1s; }
.search-result:hover { background: rgba(61, 214, 183, 0.1); }
.search-empty { padding: 1rem; text-align: center; color: var(--text-secondary, #777); font-size: var(--fs-body); }

/* Upload Modal */
.upload-modal { background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; width: 90%; max-width: 480px; display: flex; flex-direction: column; }
.upload-header { display: flex; justify-content: space-between; align-items: center; padding: 1.25rem 1.5rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.upload-header h3 { margin: 0; color: var(--text-primary, #fff); font-size: var(--fs-lead); }
.upload-body { padding: 1.5rem; display: flex; flex-direction: column; gap: 1rem; }
.upload-body label { display: flex; flex-direction: column; gap: 0.4rem; }
.upload-body label span { color: var(--text-secondary, #aaa); font-size: var(--fs-body); font-weight: 500; }
.upload-body input[type="text"] { padding: 0.6rem; background: rgba(255, 255, 255, 0.05); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.upload-body input[type="text"]:focus { outline: none; border-color: var(--accent, #3dd6b7); }
.upload-body input[type="file"] { padding: 0.5rem; background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-secondary, #aaa); font-size: var(--fs-body); cursor: pointer; }
.upload-footer { display: flex; justify-content: flex-end; gap: 0.75rem; padding: 1rem 1.5rem; border-top: 1px solid var(--border, #2a2f3e); }

@media (max-width: 900px) {
  .overlay-manager { padding: 1rem; }
  .editor-modal { width: 96%; height: 94vh; }
  .editor-columns { grid-template-columns: minmax(0, 1fr); }
  .preview-column { position: static; order: -1; }
  .upload-modal { width: 96%; }
}

.beta-badge {
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 6px;
  font-size: 0.62rem;
  font-weight: 700;
  vertical-align: middle;
  background: rgba(139, 92, 246, 0.18);
  color: #a78bfa;
}

@media (max-width: 600px) {
  .overlay-manager { padding: 0.25rem; }
  .section-card { padding: 1rem; }

  /* Editor on phones: full screen, one scroll for the whole editor (the
     header scrolls away), Save/Cancel pinned at the bottom, and a preview
     small enough to see the layers below it. */
  .modal-overlay:has(> .editor-modal) { align-items: stretch; }
  .editor-modal { width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; border: none; border-radius: 0; overflow-y: auto; }
  .editor-header { padding: 0.75rem 0.75rem 0.6rem; }
  .editor-body { flex: none; overflow: visible; padding: 0.75rem; }
  .editor-footer { position: sticky; bottom: 0; z-index: 5; background: var(--surface, #1a1f2e); padding: 0.6rem 0.75rem; }
  .preview-panel { max-height: none; overflow: visible; padding: 0.6rem; }
  .preview-top-row, .preview-toggles { flex-wrap: wrap; gap: 0.4rem; }
  .preview-canvas { width: auto !important; height: min(48vh, calc((100vw - 3.5rem) * 1.5)) !important; max-width: 100%; }
  .preview-canvas.is-card { height: calc((100vw - 3.5rem) * 0.5625) !important; }
  .left-tabs { overflow-x: auto; }
  .left-tabs button { padding: 0.4rem 0.5rem; font-size: var(--fs-body); white-space: nowrap; }
  /* Layer cards: the name gets the first line, status pills and the
     move/duplicate/remove buttons wrap below it. */
  .element-header { flex-wrap: wrap; row-gap: 0.3rem; }
  .element-header-left { flex: 1 1 100%; flex-wrap: wrap; row-gap: 0.25rem; }
  .element-title { flex: 1 1 150px; }
  .element-actions { margin-left: auto; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .asset-thumb-wrap { background-color: #eef0f4; background-image: linear-gradient(45deg, #dde1e8 25%, transparent 25%, transparent 75%, #dde1e8 75%), linear-gradient(45deg, #dde1e8 25%, transparent 25%, transparent 75%, #dde1e8 75%); }
:root[data-theme='light'] .asset-item.unused .asset-use { color: #b45309; }
:root[data-theme='light'] .drop-menu > button:hover { background: rgba(0, 0, 0, 0.05); }
:root[data-theme='light'] .btn-secondary-sm:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .live-badge { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .config-used:not(.unused) { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .config-notes a { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-icon:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-icon.danger:hover { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .btn-add-main { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-mini.danger:hover:not(:disabled) { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .el-tabs button.on { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rename-btn:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .overlay-off-note { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .look-sec-title { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .badge-remove-override:hover { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .badge-alias-to { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .badge-alias-add-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .align-btn-group button.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-clear-poster:hover { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .element-warn { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .warn-list { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .compare-x:hover { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .compare-add { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .item-val { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .btn-back:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .beta-badge { color: var(--text-secondary); }
</style>
