<script setup lang="ts">
import { pickLogo } from '@/services/logoPick'
import PresetRefreshPrompt from '@/components/presets/PresetRefreshPrompt.vue'
import { candidateThumb, mediuxDisplayUrl } from '@/services/mediuxImage'
import { usePresetRefreshPrompt } from '@/composables/usePresetRefreshPrompt'
import { presetOverlayLists, type PresetOverlayLists } from '@/services/presetOverlayLists'
import { planDesign } from '@/services/planDesign'
import { computed, onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import type { MovieInput } from '../../services/types'
import { useRenderService } from '../../services/render'
import { usePresetService } from '../../services/presets'
import { useNotification } from '../../composables/useNotification'
import { useSettingsStore } from '../../stores/settings'
import { useMovies } from '../../composables/useMovies'
import TextOverlayPanel from './TextOverlayPanel.vue'
import EditorCard from './EditorCard.vue'
import { LOOK_DEFAULTS, LOOK_TYPES, lookPayload, applyLookFromPreset, lookSummary } from '@/services/posterLooks'
import { cutoutInstalled, checkCutout } from '@/services/subjectCutout'
checkCutout()
import PreviewOverlay from './PreviewOverlay.vue'
import ExternalLinksRow from './ExternalLinksRow.vue'
import PosterModeLine from './PosterModeLine.vue'
import MediuxFollowLine from './MediuxFollowLine.vue'
import MediuxFirstBanner from './MediuxFirstBanner.vue'
import AddToRetryQueueModal from '../AddToRetryQueueModal.vue'
import SendToServerModal from './SendToServerModal.vue'
import ImagePickerModal from './ImagePickerModal.vue'
import UploadPosterModal from './UploadPosterModal.vue'
import { getApiBase } from '../../services/apiBase'
import { notifySendSummary } from '../../services/sendNotify'
import { mediaServerLabel } from '../../services/mediaServerLabel'
import { labelsToRemoveFor } from '../../services/labelsToRemove'

// Simple debounce helper
function debounce<T extends (...args: any[]) => any>(fn: T, delay: number): (...args: Parameters<T>) => void {
  let timeoutId: ReturnType<typeof setTimeout> | null = null
  return (...args: Parameters<T>) => {
    if (timeoutId) clearTimeout(timeoutId)
    timeoutId = setTimeout(() => fn(...args), delay)
  }
}

const props = defineProps<{ movie: MovieInput }>()

const settings = useSettingsStore()
const { movies: globalMovies, setMoviePoster } = useMovies()
const route = useRoute()

const apiBase = getApiBase()

// See EditorPane.vue's identical computed for the full reasoning -- a
// Jellyfin/Emby-sourced show (server_id !== 'plex-1') has no real Plex
// rating_key for /api/plex/send to look up, so a merged item's OTHER
// linked server(s) are what doSend() actually targets for it instead
// (getLinkedServersForItem(), see doSend()'s own comment).
const isNonPlexItem = computed(() => !!props.movie.server_id && props.movie.server_id !== 'plex-1')
// API mode (Poster API page / server-less search): a TMDb-identified show with no
// media-server item. `props.movie.key` is a synthetic `api-tv-<id>` (season keys
// `api-tv-<id>-s<n>`), so every rating_key-keyed request, cache write and server
// send/save below is skipped; seasons come from TMDb. See EditorPane.vue's twin.
const isApiMode = computed(() => !!props.movie?.apiMode)
// `showServerPreviewToggle`/`showMultiServerSend` are declared further down
// (after `selectedPosterType`/`selectedSeasons`, which these depend on) --
// safe to reference here since computed() getters are lazy and never
// actually run until the whole module's top-level script has finished
// executing (i.e. well after every const below is initialized).
const currentPosterLabel = computed(() => {
  if (showServerPreviewToggle.value) return `Current Poster (${serverTypeLabel(viewingServerId.value)})`
  return isNonPlexItem.value ? 'Current Poster' : 'Current Plex Poster'
})
const currentLogoLabel = computed(() => {
  if (showServerPreviewToggle.value) return `Current Logo (${serverTypeLabel(viewingServerId.value)})`
  return isNonPlexItem.value ? 'Current Logo' : 'Current Plex Logo'
})

const tmdbId = ref<number | null>(null)
const tvdbId = ref<number | null>(null)
const posters = ref<{ url: string; thumb?: string; has_text?: boolean; language?: string; source?: string; mediux_creator?: string }[]>([])
const logos = ref<{ url: string; thumb?: string; color?: string; language?: string; source?: string; type?: string }[]>([])
const labels = ref<string[]>([])
const selectedLabels = ref<Set<string>>(new Set())
const existingPoster = ref<string | null>(null)
const existingLogo = ref<string | null>(null)
const logoRefreshKey = ref(0)

const posterFilter = ref<'all' | 'textless' | 'text'>('all')
// Backdrops offered as poster backgrounds (show-level, shared by every season).
// Editor-only: which list is shown and the per-image zoom/pan are never saved to a preset.
const candidateKind = ref<'posters' | 'backdrops'>('posters')
const showImagePicker = ref(false)
// Separate from posterFilter on purpose: posterFilter is a preset field that Batch Edit
// uses to auto-pick posters; the backdrop filter is editor-only.
const backdropFilter = ref<'all' | 'textless' | 'text'>('all')
const matchesTextFilter = (p: { has_text?: boolean; language?: string }, f: 'all' | 'textless' | 'text') =>
  f === 'textless' ? p.has_text === false || !p.language : f === 'text' ? p.has_text === true : true
const posterLanguageFilter = ref<'all' | 'en' | 'with_lang'>('all')
const showTmdbPosters = ref(true)
const showFanartPosters = ref(true)
const showMediuxPosters = ref(true)
const showTvdbPosters = ref(true)
const logoPreference = ref<'first' | 'white' | 'color'>('first')
const logoLanguageFilter = ref<'all' | 'en' | 'with_lang'>('all')
const showTmdbLogos = ref(true)
const showFanartLogos = ref(true)
const showTvdbLogos = ref(true)
const showClearArt = ref(true)
const logoMode = ref<'original' | 'match' | 'hex' | 'none'>('original')
const logoHex = ref('#ffffff')
const isLogoNone = computed(() => logoMode.value === 'none')

const normalizeLogoMode = (mode: unknown): 'original' | 'match' | 'hex' | 'none' => {
  if (typeof mode !== 'string') return 'original'
  const m = mode.toLowerCase()
  if (['original', 'stock', 'keep'].includes(m)) return 'original'
  if (['match', 'color', 'colormatch', 'color-match'].includes(m)) return 'match'
  if (['hex', 'custom'].includes(m)) return 'hex'
  if (['none', 'off', 'no'].includes(m)) return 'none'
  return 'original'
}

const selectedPoster = ref<string | null>(null)
const selectedLogo = ref<string | null>(null)
// Cache poster selection per season/series so switching targets doesn't reset the choice
const selectedPosterCache = ref<Record<string, string>>({})

// Custom uploaded poster
const uploadedPosterUrl = ref<string | null>(null)
const posterUploading = ref(false)
const posterDropActive = ref(false)

const uploadPosterFile = async (file: File) => {
  if (!file.type.startsWith('image/')) return
  posterUploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    const res = await fetch(`${apiBase}/api/upload/background`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error('Upload failed')
    const data = await res.json()
    uploadedPosterUrl.value = `${apiBase}${data.url}`
    selectedPoster.value = uploadedPosterUrl.value
  } catch (e) {
    console.error('[TvShowEditorPane] Poster upload failed:', e)
  } finally {
    posterUploading.value = false
  }
}

const onPosterDrop = (e: DragEvent) => {
  posterDropActive.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) uploadPosterFile(file)
}

const clearUploadedPoster = () => {
  const wasSelected = selectedPoster.value === uploadedPosterUrl.value
  uploadedPosterUrl.value = null
  if (wasSelected) selectedPoster.value = posters.value[0]?.url || null
}

// Custom uploaded logo
const uploadedLogoUrl = ref<string | null>(null)
const logoUploading = ref(false)
const logoDropActive = ref(false)

const uploadLogoFile = async (file: File) => {
  if (!file.type.startsWith('image/')) return
  logoUploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('kind', 'logo')
    const res = await fetch(`${apiBase}/api/upload/background`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error('Upload failed')
    const data = await res.json()
    uploadedLogoUrl.value = `${apiBase}${data.url}`
    chooseLogo(uploadedLogoUrl.value)
  } catch (e) {
    console.error('[TvShowEditorPane] Logo upload failed:', e)
  } finally {
    logoUploading.value = false
  }
}

const onLogoDrop = (e: DragEvent) => {
  logoDropActive.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) uploadLogoFile(file)
}

const clearUploadedLogo = () => {
  const wasSelected = selectedLogo.value === uploadedLogoUrl.value
  uploadedLogoUrl.value = null
  if (wasSelected) applyLogoPreference()
}

// Upload-choice modal (local file or remote URL) for both poster and logo —
// replaces clicking the drop zone opening a native file dialog directly.
// Dragging a file straight onto the zone still uploads immediately via
// uploadPosterFile()/uploadLogoFile() above, unaffected by this.
const showPosterUploadModal = ref(false)
const showLogoUploadModal = ref(false)
const onPosterUploaded = (url: string) => {
  uploadedPosterUrl.value = url
  pickPoster(url)
  showPosterUploadModal.value = false
}
const onLogoUploaded = (url: string) => {
  uploadedLogoUrl.value = url
  chooseLogo(url)
  showLogoUploadModal.value = false
}

// Cache full settings per season/series to prevent cross-contamination
const settingsCache = ref<Record<string, any>>({})
const POSTER_CACHE_KEY = 'simposter-poster-cache'

const showBoundingBox = ref(false)
const previewImgRef = ref<HTMLImageElement | null>(null)

// Preview status: true when settings changed after the shown render.
const previewDirty = ref(false)
let previewChangeSeq = 0

// Collapsible "Current poster/logo" column, remembered across sessions.
const CURRENT_COLLAPSED_KEY = 'simposter-editor-current-collapsed'
// Phones: the pinned preview can be shrunk while scrolling the controls.
const mobilePreviewSmall = ref((() => {
  try { return localStorage.getItem('simposter-mobile-preview-small') === '1' } catch { return false }
})())
function toggleMobilePreview() {
  mobilePreviewSmall.value = !mobilePreviewSmall.value
  try { localStorage.setItem('simposter-mobile-preview-small', mobilePreviewSmall.value ? '1' : '0') } catch { /* storage unavailable */ }
}
const currentCollapsed = ref((() => {
  try { return localStorage.getItem(CURRENT_COLLAPSED_KEY) === '1' } catch { return false }
})())
watch(currentCollapsed, (v) => {
  try { localStorage.setItem(CURRENT_COLLAPSED_KEY, v ? '1' : '0') } catch { /* storage unavailable */ }
})

// "More actions" menu next to the send buttons.
const posterRefreshKey = ref(0)
// Bumped after a send so the MediUX follow line re-reads (a hand-made send stops following).
const followRefresh = ref(0)

// TV Show Season Management
type Season = {
  key: string
  title: string
  index: number
  thumb?: string
  isSeries?: boolean
  poster?: string
}
type RenderedPreview = {
  seasonKey: string
  seasonTitle: string
  imageUrl: string
}
const seasons = ref<Season[]>([])
const selectedSeasons = ref<Set<string>>(new Set())
const currentSeasonIndex = ref(0)
const currentSeason = computed(() => {
  const selected = Array.from(selectedSeasons.value)
  if (selected.length === 0 || currentSeasonIndex.value >= selected.length) return null
  const seasonKey = selected[currentSeasonIndex.value]
  return seasons.value.find(s => s.key === seasonKey) || null
})

// Track which poster type (series or season) is being edited — derived directly from
// currentSeason (a computed, evaluated synchronously on every read) rather than a ref kept
// in sync by a separate watcher. The watcher version had a window where it could still read
// as the previous season/series right after currentSeason changed but before the watcher had
// fired, and this value gates which option blob "Save Preset" writes into (options vs
// season_options) — a stale read there could save a season edit into the series' shared base
// options instead, corrupting the series poster too. See v1.6.34 changelog.
type PosterType = 'series' | 'season'
const selectedPosterType = computed<PosterType>(() => {
  const season = currentSeason.value
  return season && !season.isSeries ? 'season' : 'series'
})

// ── Multi-server preview + send — series AND season (Phase 6c + Quirk #100) ─
// Originally shipped series-only (Phase 6c), on the wrongly-unverified
// assumption that Jellyfin has no season-level item resolution at all --
// corrected the same session after the user pushed back and a live check
// against a real Jellyfin server confirmed season items ARE individually
// addressable (see MediaServerClient.find_season_by_index()'s own docstring,
// CLAUDE.md Quirk #100). `other_servers` (Quirk #67's dedup output) is still
// only ever populated at the SHOW level though -- a season's own item id on
// each linked server has to be resolved on demand via a new backend
// endpoint (GET /api/media-server/resolve-season-item), cached per season
// key so switching back to an already-resolved season doesn't re-fetch.
type LinkedServer = { server_id: string; rating_key: string }
const seasonLinkedServersCache = ref<Record<string, LinkedServer[]>>({})
async function resolveSeasonLinkedServers(seasonKey: string, seasonIndex: number) {
  if (seasonLinkedServersCache.value[seasonKey]) return
  const others = props.movie.other_servers || []
  if (!others.length) {
    seasonLinkedServersCache.value = { ...seasonLinkedServersCache.value, [seasonKey]: [] }
    return
  }
  const resolved: LinkedServer[] = []
  await Promise.all(others.map(async (s) => {
    try {
      const url = `${apiBase}/api/media-server/resolve-season-item?server_id=${encodeURIComponent(s.server_id)}&series_item_id=${encodeURIComponent(s.rating_key)}&season_index=${seasonIndex}`
      const res = await fetch(url)
      if (res.ok) {
        const data = await res.json()
        if (data.item_id) resolved.push({ server_id: s.server_id, rating_key: data.item_id })
      }
    } catch { /* ignore -- that server just won't appear as an option for this season */ }
  }))
  seasonLinkedServersCache.value = { ...seasonLinkedServersCache.value, [seasonKey]: resolved }
}
// Kicks off resolution the moment a season with potential linked servers is
// focused, so the ‹ › toggle/send picker are ready (or correctly absent) by
// the time the user looks at the preview area, not after an extra click.
watch(currentSeason, (season) => {
  if (season && !season.isSeries && (props.movie.other_servers || []).length > 0) {
    resolveSeasonLinkedServers(season.key, season.index)
  }
}, { immediate: true })

// Series-level linked servers, unconditional -- `other_servers` is always
// show-level regardless of which season is focused. Used directly whenever
// viewing the series, and separately by fetchExistingLogo() below (logos
// are always series-level in this app's model, by design -- season posters
// don't have their own separate logo concept -- so logo preview needs the
// SERIES' cross-server mapping even while a season poster is focused).
const seriesLinkedServers = computed<LinkedServer[]>(() => {
  const current: LinkedServer = { server_id: props.movie.server_id || 'plex-1', rating_key: props.movie.key }
  const others = (props.movie.other_servers || []).map(s => ({ server_id: s.server_id, rating_key: s.rating_key }))
  return [current, ...others]
})
const linkedServers = computed<LinkedServer[]>(() => {
  const season = currentSeason.value
  if (season && !season.isSeries) {
    // The season's OWN item id on the show's home server is just its own
    // key (already correct, no resolution needed -- it lives on whichever
    // server the show itself is on). Any OTHER linked server's copy of this
    // season comes from the async resolution above.
    const current: LinkedServer = { server_id: props.movie.server_id || 'plex-1', rating_key: season.key }
    return [current, ...(seasonLinkedServersCache.value[season.key] || [])]
  }
  return seriesLinkedServers.value
})
function serverTypeLabel(serverId: string): string {
  return mediaServerLabel(serverId, settings.mediaServers.value)
}
// Preview toggle (‹ ›) is available whenever the currently-focused season/
// series actually has more than one resolved server -- for a season, this
// can briefly be false while resolution is still in flight (the toggle
// simply appears a moment later once it resolves, rather than needing a
// separate loading state).
const showServerPreviewToggle = computed(() => linkedServers.value.length > 1)
// Purely a display concern now, not a gate on whether sending is allowed --
// shown whenever the currently-viewed season/series has more than one
// resolved server, so the "which server(s)" picker/label makes sense to
// look at. Used to also require selectedSeasons.size === 1 (a sole
// selection matching the current view), which blocked sending altogether
// whenever series+season (or several seasons) were selected together on a
// non-Plex show -- user-reported directly: "cant send when both
// season/series is selected." doSend()/doSendLogoOnly() no longer depend on
// this for whether the send itself can proceed (they now branch on
// isNonPlexItem and loop over every selected item, each resolving its own
// servers via getLinkedServersForItem()) -- only on whether a specific-
// server-vs-"all" choice is worth surfacing for the item currently in view.
const showMultiServerSend = computed(() => linkedServers.value.length > 1)

const viewingServerId = ref(props.movie.server_id || 'plex-1')
watch(() => props.movie.key, () => { viewingServerId.value = props.movie.server_id || 'plex-1' })
// Switching seasons can leave viewingServerId pointed at a server that
// hasn't resolved (or doesn't exist) for the NEW season -- reset back to
// the show's own home server rather than silently showing a stale/empty
// preview for a server that no longer applies here.
watch(currentSeason, () => { viewingServerId.value = props.movie.server_id || 'plex-1' })
const viewingRatingKey = computed(() =>
  linkedServers.value.find(s => s.server_id === viewingServerId.value)?.rating_key || currentSeason.value?.key || props.movie.key
)
// True whenever the poster/logo currently being fetched is the item's own
// home-server copy (series or season alike) -- gates whether
// fetchExistingPoster()/fetchExistingLogo() are allowed to write into the
// shared cross-component poster cache (grid thumbnails must never flip just
// because a linked server's art is being previewed here) -- mirrors
// EditorPane.vue's identical `isOwnServer` guard.
const isOwnServerView = computed(() => viewingServerId.value === (props.movie.server_id || 'plex-1'))
function cycleViewingServer(direction: 1 | -1) {
  const ids = linkedServers.value.map(s => s.server_id)
  const idx = ids.indexOf(viewingServerId.value)
  viewingServerId.value = ids[(idx + direction + ids.length) % ids.length]!
}
// Replaces the old single-string sendTarget ('all' or one specific
// server_id) with a real multi-select set, driven by SendToServerModal.vue
// -- the inline dropdown + separate checkbox + button row this used to be
// felt cluttered (user-reported directly). Defaults to every currently-
// known linked server, matching the old 'all' default exactly, so a
// Send Logo Only click (which never opens the modal) still reaches every
// linked server by default without the user having to pick anything first.
const sendTargetIds = ref<Set<string>>(new Set())
watch(linkedServers, (servers) => {
  const validIds = new Set(servers.map(s => s.server_id))
  const stillValid = Array.from(sendTargetIds.value).filter(id => validIds.has(id))
  if (stillValid.length === 0) {
    sendTargetIds.value = validIds
  } else {
    sendTargetIds.value = new Set(stillValid)
  }
}, { immediate: true })
const showSendModal = ref(false)
const sendModalOptions = computed(() => linkedServers.value.map(s => ({ server_id: s.server_id, label: serverTypeLabel(s.server_id) })))
const sendButtonLabel = computed(() => {
  if (!showMultiServerSend.value) return isNonPlexItem.value ? 'Send Poster' : 'Send to Plex'
  return 'Send to Media Server'
})

// Rendered preview carousel
const renderedPreviews = ref<RenderedPreview[]>([])
const activePreviewIndex = ref(0)

// Monotonic counter guarding against out-of-order preview responses for the *same*
// season: dragging a slider can fire several overlapping preview requests before the
// first resolves (render/network time varies), and the season-identity check alone
// doesn't protect against an older, slower response for that same season landing
// after a newer one and stomping the preview with stale slider values.
let previewRequestSeq = 0

// Sorted rendered previews by season order (series first, then seasons 0, 1, 2, etc.)
const sortedRenderedPreviews = computed(() => {
  return [...renderedPreviews.value].sort((a, b) => {
    const seasonA = seasons.value.find(s => s.key === a.seasonKey)
    const seasonB = seasons.value.find(s => s.key === b.seasonKey)

    if (!seasonA || !seasonB) return 0

    // Series always first
    if (seasonA.isSeries) return -1
    if (seasonB.isSeries) return 1

    // Then by season index (0 = Specials, 1, 2, 3, etc.)
    return seasonA.index - seasonB.index
  })
})

// Cache rendered previews to avoid re-rendering when cycling back
// Key format: `${seasonKey}_${bgUrl}_${logoUrl}_${JSON.stringify(options)}`
const renderedPreviewCache = ref<Record<string, string>>({})

// Track which season preset fields have been manually modified by the user
// Key is seasonKey, value is Set of field names (e.g., 'fontSize', 'shadowEnabled')
const userModifiedFields = ref<Record<string, Set<string>>>({})

// Cache assets per season to avoid re-fetching when switching
const seasonAssetsCache = ref<Record<string, { posters: any[]; logos: any[]; backdrops?: any[] }>>({})
const showLevelAssets = ref<{ posters: any[]; logos: any[]; backdrops?: any[] }>({ posters: [], logos: [], backdrops: [] })

// Simple session cache for seasons per show to avoid refetching on each open
const SEASONS_CACHE_KEY = 'simposter-tv-seasons-cache'
const seasonsCache = ref<Record<string, Season[]>>({})

const loadSeasonsCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem(SEASONS_CACHE_KEY)
    if (raw) seasonsCache.value = JSON.parse(raw)
  } catch {
    /* ignore */
  }
}

const saveSeasonsCache = () => {
  if (isApiMode.value) return
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(SEASONS_CACHE_KEY, JSON.stringify(seasonsCache.value))
  } catch {
    /* ignore */
  }
}

const posterUrlForRatingKey = (ratingKey?: string | null) => {
  if (!ratingKey || isApiMode.value) return undefined
  // Seasons aren't in the title cache, so a Jellyfin, Emby or Silo season needs
  // its server named: without it the poster was looked up on Plex.
  const server = isNonPlexItem.value ? `&server_id=${encodeURIComponent(props.movie.server_id as string)}` : ''
  return `${apiBase}/api/movie/${ratingKey}/poster?raw=1${server}`
}
const toPlexPosterUrl = (path?: string | null) => {
  if (!path) return undefined
  const url = String(path)
  if (url.startsWith('http')) return url
  // Simposter API paths (/api/movie/.../poster, /api/tv-show/.../poster) are served
  // directly — wrapping them in /api/plex-poster would double-proxy and break
  if (url.startsWith('/api/')) return `${apiBase}${url}`
  return `${apiBase}/api/plex-poster?path=${encodeURIComponent(url)}`
}

const seriesPosterUrl = computed(() => {
  // Only derive from the series-level sources; do not use the global existingPoster
  // to avoid bleeding season posters into the series thumbnail.
  if (props.movie.poster) {
    const maybeUrl = toPlexPosterUrl(props.movie.poster)
    if (maybeUrl) return maybeUrl
  }
  return posterUrlForRatingKey(props.movie.key) || null
})

const buildSeriesEntry = (): Season => ({
  key: props.movie.key,
  title: `${props.movie.title} (Series)`,
  index: -1,
  thumb: seriesPosterUrl.value || posterUrlForRatingKey(props.movie.key),
  isSeries: true
})

const options = ref({
  posterZoom: 100,
  posterShiftY: 0,
  matteHeight: 0,
  fadeHeight: 0,
  topMatteHeight: 0,
  topFadeHeight: 0,
  vignette: 0,
  grain: 0,
  logoScale: 50,
  logoOffset: 75,
  uniformLogoMaxW: 500,
  uniformLogoMaxH: 200,
  uniformLogoOffsetX: 50,
  uniformLogoOffsetY: 78,
  uniformLogoHAlign: 'center' as 'left' | 'center' | 'right',
  uniformLogoVAlign: 'center' as 'top' | 'center' | 'bottom',
  uniformLogoShadowEnabled: false,
  uniformLogoShadowOpacity: 60,
  uniformLogoShadowAngle: -45,
  uniformLogoShadowDistance: 8,
  uniformLogoShadowSize: 15,
  uniformLogoShadowColor: '#000000',
  ...LOOK_DEFAULTS,
  borderEnabled: false,
  borderThickness: 0,
  borderColor: '#ffffff',
  overlayFile: '',
  overlayOpacity: 40,
  overlayMode: 'screen',
  overlayConfigIds: [] as string[],
  overlayConfigIdsBelow: [] as string[],
  season_text: undefined as string | undefined,
  season_number: undefined as string | undefined
})

// Text overlay settings
const textOverlayEnabled = ref(false)
const customText = ref('')
const fontFamily = ref('Arial')
const fontSize = ref(120)
const fontWeight = ref('700')
const textColor = ref('#ffffff')
const textAlign = ref('center')
const textTransform = ref('uppercase')
const letterSpacing = ref(2)
const lineHeight = ref(120)
const positionY = ref(75)
const shadowEnabled = ref(false)
const shadowBlur = ref(10)
const shadowOffsetX = ref(0)
const shadowOffsetY = ref(4)
const shadowColor = ref('#000000')
const shadowOpacity = ref(80)
const strokeEnabled = ref(false)
const strokeWidth = ref(4)
const strokeColor = ref('#000000')
// Custom Text always fits its own box now; kept as a ref for the saved option/season tracking.
const textBboxEnabled = ref(true)
// Custom Text's own bounding box (text_box_*), separate from the logo box (uniform_logo_*).
// A preset saved before the two were split has no text_box_* values; each one falls back
// to the logo box, which is also how the backend renders it.
type TextBox = {
  maxW: number
  maxH: number
  offsetX: number
  offsetY: number
  hAlign: 'left' | 'center' | 'right'
  vAlign: 'top' | 'center' | 'bottom'
}
const defaultTextBox = (): TextBox => ({ maxW: 500, maxH: 200, offsetX: 50, offsetY: 78, hAlign: 'center', vAlign: 'center' })
const textBox = ref<TextBox>(defaultTextBox())
const TEXT_BOX_KEYS = ['text_box_max_w', 'text_box_max_h', 'text_box_offset_x', 'text_box_offset_y', 'text_box_h_align', 'text_box_v_align']
const textBoxPayloadFrom = (tb: TextBox) => ({
  text_box_max_w: tb.maxW,
  text_box_max_h: tb.maxH,
  text_box_offset_x: tb.offsetX / 100,
  text_box_offset_y: tb.offsetY / 100,
  text_box_h_align: tb.hAlign,
  text_box_v_align: tb.vAlign
})
const textBoxPayload = () => textBoxPayloadFrom(textBox.value)
function loadTextBox(o: Record<string, any>) {
  const tb = defaultTextBox()
  const hasTextBox = ['max_w', 'max_h', 'offset_x', 'offset_y', 'h_align', 'v_align'].some((n) => o[`text_box_${n}`] != null)
  if (!hasTextBox && !o.text_bbox_enabled) {
    // A preset from before the text box: full-width text at its old vertical position,
    // the same box the backend migration gives it.
    const y = typeof o.position_y === 'number' ? o.position_y : 0.75
    textBox.value = { maxW: 1800, maxH: 2800, offsetX: 50, offsetY: Math.round(y * 100), hAlign: 'center', vAlign: 'center' }
    return
  }
  const pick = (name: string) => o[`text_box_${name}`] ?? o[`uniform_logo_${name}`]
  if (pick('max_w')) tb.maxW = Number(pick('max_w'))
  if (pick('max_h')) tb.maxH = Number(pick('max_h'))
  if (typeof pick('offset_x') === 'number') tb.offsetX = Math.round(pick('offset_x') * 100)
  if (typeof pick('offset_y') === 'number') tb.offsetY = Math.round(pick('offset_y') * 100)
  if (typeof pick('h_align') === 'string') tb.hAlign = pick('h_align') as TextBox['hAlign']
  if (typeof pick('v_align') === 'string') tb.vAlign = pick('v_align') as TextBox['vAlign']
  textBox.value = tb
}
const availableFonts = ref<string[]>([])

// Overlay configs
const overlayConfigs = ref<{ id: string; name: string }[]>([])
// Ticked overlays first, in draw order (top = drawn on top), then the rest.
const orderedOverlayConfigs = computed(() => {
  const byId = new Map(overlayConfigs.value.map(c => [c.id, c]))
  const ticked = [...options.value.overlayConfigIds].reverse().filter(id => byId.has(id)).map(id => byId.get(id)!)
  return [...ticked, ...overlayConfigs.value.filter(c => !options.value.overlayConfigIds.includes(c.id))]
})
const overlayDrawPos = (id: string) => {
  const ticked = [...options.value.overlayConfigIds].reverse().filter(x => overlayConfigs.value.some(c => c.id === x))
  return ticked.indexOf(id) + 1
}

// After Save Preset: offer to refresh tracked posters when the preset's overlays changed.
const { prompt: refreshPrompt, offer: offerRefresh, close: closeRefreshPrompt } = usePresetRefreshPrompt()
const storedOverlayLists = (): PresetOverlayLists => {
  const p = presetService.presets.value.find(x => x.id === presetService.selectedPreset.value)
  return presetOverlayLists((p?.options || {}) as Record<string, any>, (p?.season_options || null) as Record<string, any> | null)
}
const offerPresetRefresh = async (before: PresetOverlayLists) => {
  const p = presetService.presets.value.find(x => x.id === presetService.selectedPreset.value)
  await offerRefresh(presetService.selectedTemplate.value, presetService.selectedPreset.value, p?.name || presetService.selectedPreset.value, before, storedOverlayLists())
}

const render = useRenderService()
const loading = render.loading
const error = render.error
const lastPreview = render.lastPreview

// Helpers to isolate per-target settings
const getCurrentSettings = () => ({
  selectedPoster: selectedPoster.value,
  selectedLogo: selectedLogo.value,
  logoByHand: logoByHand.value,
  posterFilter: posterFilter.value,
  posterLanguageFilter: posterLanguageFilter.value,
  logoPreference: logoPreference.value,
  logoLanguageFilter: logoLanguageFilter.value,
  showTmdbPosters: showTmdbPosters.value,
  showFanartPosters: showFanartPosters.value,
  showMediuxPosters: showMediuxPosters.value,
  showTvdbPosters: showTvdbPosters.value,
  showTmdbLogos: showTmdbLogos.value,
  showFanartLogos: showFanartLogos.value,
  showTvdbLogos: showTvdbLogos.value,
  showClearArt: showClearArt.value,
  logoMode: logoMode.value,
  logoHex: logoHex.value,
  options: JSON.parse(JSON.stringify(options.value)),
  textOverlayEnabled: textOverlayEnabled.value,
  customText: customText.value,
  fontFamily: fontFamily.value,
  fontSize: fontSize.value,
  fontWeight: fontWeight.value,
  textColor: textColor.value,
  textAlign: textAlign.value,
  textTransform: textTransform.value,
  letterSpacing: letterSpacing.value,
  lineHeight: lineHeight.value,
  positionY: positionY.value,
  shadowEnabled: shadowEnabled.value,
  shadowBlur: shadowBlur.value,
  shadowOffsetX: shadowOffsetX.value,
  shadowOffsetY: shadowOffsetY.value,
  shadowColor: shadowColor.value,
  shadowOpacity: shadowOpacity.value,
  strokeEnabled: strokeEnabled.value,
  strokeWidth: strokeWidth.value,
  strokeColor: strokeColor.value,
  textBboxEnabled: textBboxEnabled.value,
  textBox: { ...textBox.value },
})

let restoringLogo = false
const applySettings = (s: any) => {
  if (!s) return
  if (s.selectedPoster !== undefined) selectedPoster.value = s.selectedPoster
  if (s.posterFilter !== undefined) posterFilter.value = s.posterFilter
  if (s.posterLanguageFilter !== undefined) posterLanguageFilter.value = s.posterLanguageFilter
  if (s.logoPreference !== undefined && s.logoPreference !== logoPreference.value) {
    restoringLogo = true  // the watcher must not pick over a restored logo
    logoPreference.value = s.logoPreference
  }
  if (s.logoLanguageFilter !== undefined) logoLanguageFilter.value = s.logoLanguageFilter
  if (s.showTmdbPosters !== undefined) showTmdbPosters.value = s.showTmdbPosters
  if (s.showFanartPosters !== undefined) showFanartPosters.value = s.showFanartPosters
  if (s.showMediuxPosters !== undefined) showMediuxPosters.value = s.showMediuxPosters
  if (s.showTvdbPosters !== undefined) showTvdbPosters.value = s.showTvdbPosters
  if (s.showTmdbLogos !== undefined) showTmdbLogos.value = s.showTmdbLogos
  if (s.showFanartLogos !== undefined) showFanartLogos.value = s.showFanartLogos
  if (s.showTvdbLogos !== undefined) showTvdbLogos.value = s.showTvdbLogos
  if (s.showClearArt !== undefined) showClearArt.value = s.showClearArt
  if (s.logoMode !== undefined) logoMode.value = s.logoMode
  if (s.logoHex !== undefined) logoHex.value = s.logoHex
  if (s.options) Object.assign(options.value, s.options)
  if (s.textOverlayEnabled !== undefined) textOverlayEnabled.value = s.textOverlayEnabled
  if (s.customText !== undefined) customText.value = s.customText
  if (s.fontFamily !== undefined) fontFamily.value = s.fontFamily
  if (s.fontSize !== undefined) fontSize.value = s.fontSize
  if (s.fontWeight !== undefined) fontWeight.value = s.fontWeight
  if (s.textColor !== undefined) textColor.value = s.textColor
  if (s.textAlign !== undefined) textAlign.value = s.textAlign
  if (s.textTransform !== undefined) textTransform.value = s.textTransform
  if (s.letterSpacing !== undefined) letterSpacing.value = s.letterSpacing
  if (s.lineHeight !== undefined) lineHeight.value = s.lineHeight
  if (s.positionY !== undefined) positionY.value = s.positionY
  if (s.shadowEnabled !== undefined) shadowEnabled.value = s.shadowEnabled
  if (s.shadowBlur !== undefined) shadowBlur.value = s.shadowBlur
  if (s.shadowOffsetX !== undefined) shadowOffsetX.value = s.shadowOffsetX
  if (s.shadowOffsetY !== undefined) shadowOffsetY.value = s.shadowOffsetY
  if (s.shadowColor !== undefined) shadowColor.value = s.shadowColor
  if (s.shadowOpacity !== undefined) shadowOpacity.value = s.shadowOpacity
  if (s.strokeEnabled !== undefined) strokeEnabled.value = s.strokeEnabled
  if (s.strokeWidth !== undefined) strokeWidth.value = s.strokeWidth
  if (s.strokeColor !== undefined) strokeColor.value = s.strokeColor
  if (s.textBox !== undefined) textBox.value = { ...defaultTextBox(), ...s.textBox }
  if (s.logoByHand) chooseLogo(s.selectedLogo ?? null)
  else if (s.selectedLogo !== undefined) applyLogoPreference()
}

const currentTargetKey = computed(() => currentSeason.value?.key || props.movie.key)

const saveCurrentSettings = () => {
  const key = currentTargetKey.value
  const settings = getCurrentSettings()

  const isSeason = currentSeason.value && !currentSeason.value.isSeries

  if (isSeason) {
    // For seasons, only cache preset fields if user manually modified them
    const modified = userModifiedFields.value[key] || new Set()
    const presetFields = [
      'logoMode', 'textOverlayEnabled', 'customText', 'fontFamily', 'fontSize',
      'shadowEnabled', 'letterSpacing', 'positionY', 'posterZoom', 'posterShiftY',
      'matteHeight', 'fadeHeight', 'topMatteHeight', 'topFadeHeight', 'vignette', 'grain', 'logoScale', 'logoOffset',
      'textBboxEnabled', 'textBox', 'textColor',
      'uniformLogoShadowEnabled', 'uniformLogoShadowOpacity', 'uniformLogoShadowAngle',
      'uniformLogoShadowDistance', 'uniformLogoShadowSize', 'uniformLogoShadowColor'
    ]

    // Remove preset fields that user hasn't modified
    presetFields.forEach(field => {
      if (!modified.has(field)) {
        delete (settings as any)[field]
        // Also remove from options object if applicable
        if (settings.options && field in settings.options) {
          delete settings.options[field]
        }
      }
    })
  } else {
    // For series, ensure season_text/season_number are never saved
    if (settings.options && settings.options.season_text) {
      delete settings.options.season_text
    }
    if (settings.options && settings.options.season_number) {
      delete settings.options.season_number
    }
  }

  settingsCache.value[key] = settings
  if (selectedPoster.value) selectedPosterCache.value[key] = selectedPoster.value
}

// Applies every season-customizable field -- the exact same set saveCurrentSettings()'s
// presetFields list treats as season-specific (and what the backend's own season_options
// diffing tracks, see CLAUDE.md Quirk #13/v1.6.32) -- from a cached settings object onto a
// snake_case render-options object.
//
// This exists because doSave()'s and renderAllSelectedSeasons()'s season loops both build
// seasonOptions by starting from a full copy of the CURRENTLY-FOCUSED item's live options
// (matte/vignette/grain/border/etc. -- fields genuinely meant to be shared across a whole
// show, so inheriting them is correct) and only patching a handful of season-specific fields
// on top. That handful used to be just logo_mode/text_overlay_enabled/custom_text/font_size/
// font_family -- every OTHER season-customizable field (poster position, matte/fade/vignette/
// grain *if the user overrode them for this season specifically*, text color/spacing/position,
// logo drop shadow) silently leaked through from whatever the currently-focused item showed
// instead of this season's own value. Editing Series's Logo Mode could appear to also change
// a season's rendered poster in other ways, purely because the season's own override for one
// of these un-patched fields never got applied. Route every season-specific override through
// this one function instead of hand-picking fields piecemeal, so the two can't drift apart again.
const applyCachedPresetFields = (target: Record<string, any>, cached: any) => {
  if (!cached) return
  if (cached.logoMode) target.logo_mode = cached.logoMode
  if (cached.textOverlayEnabled !== undefined) target.text_overlay_enabled = cached.textOverlayEnabled
  if (cached.customText !== undefined) target.custom_text = cached.customText
  if (cached.fontFamily) target.font_family = cached.fontFamily
  if (cached.fontSize) target.font_size = cached.fontSize
  if (cached.shadowEnabled !== undefined) target.shadow_enabled = cached.shadowEnabled
  if (cached.letterSpacing !== undefined) target.letter_spacing = cached.letterSpacing
  if (cached.positionY !== undefined) target.position_y = cached.positionY / 100
  target.text_bbox_enabled = true
  if (cached.textBox) {
    TEXT_BOX_KEYS.forEach((k) => delete target[k])
    Object.assign(target, textBoxPayloadFrom(cached.textBox))
  }
  if (cached.textColor) target.text_color = cached.textColor
  const o = cached.options
  if (o) {
    if (o.posterZoom !== undefined) target.poster_zoom = o.posterZoom / 100
    if (o.posterShiftY !== undefined) target.poster_shift_y = o.posterShiftY / 100
    if (o.matteHeight !== undefined) target.matte_height_ratio = o.matteHeight / 100
    if (o.fadeHeight !== undefined) target.fade_height_ratio = o.fadeHeight / 100
    if (o.topMatteHeight !== undefined) target.top_matte_height_ratio = o.topMatteHeight / 100
    if (o.topFadeHeight !== undefined) target.top_fade_height_ratio = o.topFadeHeight / 100
    if (o.vignette !== undefined) target.vignette_strength = o.vignette / 100
    if (o.grain !== undefined) target.grain_amount = o.grain / 100
    if (o.logoScale !== undefined) target.logo_scale = o.logoScale / 100
    if (o.logoOffset !== undefined) target.logo_offset = o.logoOffset / 100
    if (o.uniformLogoShadowEnabled !== undefined) target.uniform_logo_shadow_enabled = o.uniformLogoShadowEnabled
    if (o.uniformLogoShadowOpacity !== undefined) target.uniform_logo_shadow_opacity = o.uniformLogoShadowOpacity
    if (o.uniformLogoShadowAngle !== undefined) target.uniform_logo_shadow_angle = o.uniformLogoShadowAngle
    if (o.uniformLogoShadowDistance !== undefined) target.uniform_logo_shadow_distance = o.uniformLogoShadowDistance
    if (o.uniformLogoShadowSize !== undefined) target.uniform_logo_shadow_size = o.uniformLogoShadowSize
    if (o.uniformLogoShadowColor) target.uniform_logo_shadow_color = o.uniformLogoShadowColor
  }
}

const restoreSettingsForCurrent = () => {
  const key = currentTargetKey.value
  const cached = settingsCache.value[key]
  const isSeason = currentSeason.value && !currentSeason.value.isSeries

  if (isSeason) {
    applyPresetOptions(selectedPreset.value, { forceSeasonOverrides: true })
    if (cached) {
      // Apply all cached season edits so manual tweaks persist when returning
      applySettings(cached)
    }
  } else {
    // This is a series poster - explicitly clear season_text/season_number
    if (options.value.season_text) {
      delete options.value.season_text
    }
    if (options.value.season_number) {
      delete options.value.season_number
    }

    if (cached) {
      applySettings(cached)
      // Ensure season_text/season_number are not in cached settings for series
      if (options.value.season_text) {
        delete options.value.season_text
      }
      if (options.value.season_number) {
        delete options.value.season_number
      }
    } else {
      applyPresetOptions(selectedPreset.value, { forceSeasonOverrides: false })
    }
  }

  // Restore cached poster selection if available. A season or the series
  // with no poster picked for it gets the same automatic pick the Rendered
  // Posters strip used, instead of keeping the previous season's poster (which
  // re-rendered the season with the wrong image when you clicked it).
  if (selectedPosterCache.value[key]) {
    selectedPoster.value = selectedPosterCache.value[key]
  } else if (!cached?.selectedPoster && candidateKind.value === 'posters' && currentSeason.value) {
    const auto = seasonAutoPoster(currentSeason.value)
    if (auto) selectedPoster.value = auto
  }
}

// A poster clicked or uploaded for the season (or series) on screen counts as
// picked for it straight away, so a reload of its images keeps it.
const pickPoster = (url: string | null) => {
  selectedPoster.value = url
  if (url && currentTargetKey.value) selectedPosterCache.value[currentTargetKey.value] = url
}

const restoreSettingsForKey = async (key: string) => {
  const cached = settingsCache.value[key]
  if (cached) {
    applySettings(cached)
  }
  if (selectedPosterCache.value[key]) {
    selectedPoster.value = selectedPosterCache.value[key]
  } else {
    ensurePosterSelected()
  }
  await nextTick()
}

const ensurePosterSelected = () => {
  if (selectedPoster.value) return
  const first = posters.value[0]
  if (first?.url) {
    selectedPoster.value = first.url
    return
  }
  if (seriesPosterUrl.value) {
    selectedPoster.value = seriesPosterUrl.value
  }
}

const { success, error: notifyError, info: notifyInfo } = useNotification()

// Watch for preview changes and store them in carousel
watch(lastPreview, (newPreview) => {
  if (!newPreview) return
  
  const season = currentSeason.value
  if (!season) return

  // Check if we already have a preview for this season
  const existingIndex = renderedPreviews.value.findIndex(p => p.seasonKey === season.key)

  if (existingIndex >= 0) {
    // Update existing preview
    const existing = renderedPreviews.value[existingIndex]
    if (existing) existing.imageUrl = newPreview
    activePreviewIndex.value = existingIndex
  } else {
    // Add new preview
    renderedPreviews.value.push({
      seasonKey: season.key,
      seasonTitle: season.title,
      imageUrl: newPreview
    })
    activePreviewIndex.value = renderedPreviews.value.length - 1
  }
})

function syncRenderedPlaceholders() {
  const selectedKeys = new Set(selectedSeasons.value)
  // Drop previews for deselected seasons
  renderedPreviews.value = renderedPreviews.value.filter(p => selectedKeys.has(p.seasonKey))
  // Add placeholders for newly selected seasons
  selectedKeys.forEach((key) => {
    const exists = renderedPreviews.value.some(p => p.seasonKey === key)
    if (!exists) {
      const season = seasons.value.find(s => s.key === key)
      renderedPreviews.value.push({
        seasonKey: key,
        seasonTitle: season?.title || 'Season',
        imageUrl: ''
      })
    }
  })
  if (activePreviewIndex.value >= renderedPreviews.value.length) {
    activePreviewIndex.value = Math.max(0, renderedPreviews.value.length - 1)
  }
}

const presetService = usePresetService()
const templates = presetService.templates
const presets = presetService.presets
const selectedTemplate = presetService.selectedTemplate
const selectedPreset = presetService.selectedPreset
const presetLoading = presetService.loading
const newPresetId = ref('')

const isUniformLogo = computed(() => selectedTemplate.value === 'uniformlogo')

// Accordion section open/close state
const sectionOpen = ref({
  template: false,
  poster: true,
  logo: true,
  text: false,
  boundingBox: false,
  overlay: false,
})
// Left-panel tabs. The chosen tab is remembered across items and both editors.
type EditorTab = 'image' | 'logo' | 'text' | 'extras'
const editorTabs: { id: EditorTab; label: string }[] = [
  { id: 'image', label: 'Image' },
  { id: 'logo', label: 'Logo' },
  { id: 'text', label: 'Text' },
  { id: 'extras', label: 'Extras' },
]
const EDITOR_TAB_KEY = 'simposter-editor-tab'
const readEditorTab = (): EditorTab => {
  try {
    const v = localStorage.getItem(EDITOR_TAB_KEY)
    if (v === 'image' || v === 'logo' || v === 'text' || v === 'extras') return v
  } catch { /* ignore */ }
  return 'image'
}
const activeTab = ref<EditorTab>(readEditorTab())
watch(activeTab, (v) => {
  try { localStorage.setItem(EDITOR_TAB_KEY, v) } catch { /* ignore */ }
})

// State persistence
const EDITOR_STATE_KEY = 'simposter_editor_state'

const saveEditorStateImmediate = () => {
  try {
    const state = {
      options: options.value,
      selectedTemplate: selectedTemplate.value,
      selectedPreset: selectedPreset.value,
      posterFilter: posterFilter.value,
      posterLanguageFilter: posterLanguageFilter.value,
      showTmdbPosters: showTmdbPosters.value,
      showFanartPosters: showFanartPosters.value,
      showMediuxPosters: showMediuxPosters.value,
      showTvdbPosters: showTvdbPosters.value,
      logoPreference: logoPreference.value,
      logoLanguageFilter: logoLanguageFilter.value,
      showTmdbLogos: showTmdbLogos.value,
      showFanartLogos: showFanartLogos.value,
      showTvdbLogos: showTvdbLogos.value,
      showClearArt: showClearArt.value,
      logoMode: logoMode.value,
      logoHex: logoHex.value,
      sectionOpen: sectionOpen.value,
      textOverlay: {
        enabled: textOverlayEnabled.value,
        customText: customText.value,
        fontFamily: fontFamily.value,
        fontSize: fontSize.value,
        fontWeight: fontWeight.value,
        textColor: textColor.value,
        textAlign: textAlign.value,
        textTransform: textTransform.value,
        letterSpacing: letterSpacing.value,
        lineHeight: lineHeight.value,
        positionY: positionY.value,
        shadowEnabled: shadowEnabled.value,
        shadowBlur: shadowBlur.value,
        shadowOffsetX: shadowOffsetX.value,
        shadowOffsetY: shadowOffsetY.value,
        shadowColor: shadowColor.value,
        shadowOpacity: shadowOpacity.value,
        strokeEnabled: strokeEnabled.value,
        strokeWidth: strokeWidth.value,
        strokeColor: strokeColor.value,
        bboxEnabled: textBboxEnabled.value,
        textBox: textBox.value
      }
    }
    localStorage.setItem(EDITOR_STATE_KEY, JSON.stringify(state))
  } catch (e) {
    console.warn('Failed to save editor state:', e)
  }
}

// Debounced version to reduce localStorage writes
const saveEditorState = debounce(saveEditorStateImmediate, 300)

const loadGlobalFallbackSettings = async () => {
  try {
    const res = await fetch(`${apiBase}/api/template-fallback`)
    if (!res.ok) return
    const data = await res.json()

    // Map API filter values to UI filter values
    const mapFilterValue = (apiValue: string): 'all' | 'en' | 'with_lang' => {
      if (apiValue === 'en') return 'en'
      if (apiValue === 'original') return 'with_lang'
      return 'all'
    }

    // Only set if not already saved in local state
    if (data.poster_filter) {
      posterLanguageFilter.value = mapFilterValue(data.poster_filter)
    }
    if (data.logo_filter) {
      logoLanguageFilter.value = mapFilterValue(data.logo_filter)
    }
  } catch (e) {
    console.warn('Failed to load global fallback settings:', e)
  }
}

// Open with the design the title's plan uses, not the one used last.
let planDesignSet = false
async function usePlanDesign() {
  const d = await planDesign(props.movie, true)
  planDesignSet = !!d
  if (!d) return
  selectedTemplate.value = d.template_id
  selectedPreset.value = d.preset_id
}

const loadEditorState = () => {
  try {
    const saved = localStorage.getItem(EDITOR_STATE_KEY)
    if (!saved) return
    const state = JSON.parse(saved)
    if (!planDesignSet) {
      if (state.options) Object.assign(options.value, state.options)
      if (state.selectedTemplate) selectedTemplate.value = state.selectedTemplate
      if (state.selectedPreset) selectedPreset.value = state.selectedPreset
    }
    if (state.posterFilter) posterFilter.value = state.posterFilter
  // Only restore language filters if they're not set to default 'all' (prefer global settings)
  if (state.posterLanguageFilter && state.posterLanguageFilter !== 'all') posterLanguageFilter.value = state.posterLanguageFilter
  if (typeof state.showTmdbPosters === 'boolean') showTmdbPosters.value = state.showTmdbPosters
  if (typeof state.showFanartPosters === 'boolean') showFanartPosters.value = state.showFanartPosters
  if (typeof state.showMediuxPosters === 'boolean') showMediuxPosters.value = state.showMediuxPosters
  if (typeof state.showTvdbPosters === 'boolean') showTvdbPosters.value = state.showTvdbPosters
  if (state.logoPreference) logoPreference.value = state.logoPreference
  // Only restore language filters if they're not set to default 'all' (prefer global settings)
  if (state.logoLanguageFilter && state.logoLanguageFilter !== 'all') logoLanguageFilter.value = state.logoLanguageFilter
  if (typeof state.showTmdbLogos === 'boolean') showTmdbLogos.value = state.showTmdbLogos
  if (typeof state.showFanartLogos === 'boolean') showFanartLogos.value = state.showFanartLogos
  if (typeof state.showTvdbLogos === 'boolean') showTvdbLogos.value = state.showTvdbLogos
  if (typeof state.showClearArt === 'boolean') showClearArt.value = state.showClearArt
  if (state.logoMode) logoMode.value = state.logoMode
  if (state.logoHex) logoHex.value = state.logoHex
  if (state.sectionOpen) Object.assign(sectionOpen.value, state.sectionOpen)
    if (state.textOverlay) {
      textOverlayEnabled.value = state.textOverlay.enabled ?? false
      customText.value = state.textOverlay.customText ?? ''
      fontFamily.value = state.textOverlay.fontFamily ?? 'Arial'
      fontSize.value = state.textOverlay.fontSize ?? 120
      fontWeight.value = state.textOverlay.fontWeight ?? '700'
      textColor.value = state.textOverlay.textColor ?? '#ffffff'
      textAlign.value = state.textOverlay.textAlign ?? 'center'
      textTransform.value = state.textOverlay.textTransform ?? 'uppercase'
      letterSpacing.value = state.textOverlay.letterSpacing ?? 2
      lineHeight.value = state.textOverlay.lineHeight ?? 120
      positionY.value = state.textOverlay.positionY ?? 75
      shadowEnabled.value = state.textOverlay.shadowEnabled ?? false
      shadowBlur.value = state.textOverlay.shadowBlur ?? 10
      shadowOffsetX.value = state.textOverlay.shadowOffsetX ?? 0
      shadowOffsetY.value = state.textOverlay.shadowOffsetY ?? 4
      shadowColor.value = state.textOverlay.shadowColor ?? '#000000'
      shadowOpacity.value = state.textOverlay.shadowOpacity ?? 80
      strokeEnabled.value = state.textOverlay.strokeEnabled ?? false
      strokeWidth.value = state.textOverlay.strokeWidth ?? 4
      strokeColor.value = state.textOverlay.strokeColor ?? '#000000'
      textBboxEnabled.value = true
      if (state.textOverlay.textBox) textBox.value = { ...defaultTextBox(), ...state.textOverlay.textBox }
    }
  } catch (e) {
    console.warn('Failed to load editor state:', e)
  }
}

// Logo box as the preview overlay sees it; dragging it on the preview writes back here.
const logoBoxValue = computed(() => ({
  maxW: options.value.uniformLogoMaxW,
  maxH: options.value.uniformLogoMaxH,
  offsetX: options.value.uniformLogoOffsetX,
  offsetY: options.value.uniformLogoOffsetY
}))
const setLogoBox = (b: { maxW: number; maxH: number; offsetX: number; offsetY: number }) => {
  options.value.uniformLogoMaxW = b.maxW
  options.value.uniformLogoMaxH = b.maxH
  options.value.uniformLogoOffsetX = b.offsetX
  options.value.uniformLogoOffsetY = b.offsetY
}
const setTextBox = (b: { maxW: number; maxH: number; offsetX: number; offsetY: number }) => {
  textBox.value = { ...textBox.value, ...b }
}

// Per-source counts shown on the TMDb/Fanart/TVDB checkboxes
const countBySource = (items: { source?: string }[]) => {
  const c = { tmdb: 0, fanart: 0, tvdb: 0, mediux: 0 } as Record<'tmdb' | 'fanart' | 'tvdb' | 'mediux', number>
  for (const i of items) {
    const s = (i.source || 'tmdb').toLowerCase() as 'tmdb' | 'fanart' | 'tvdb' | 'mediux'
    if (s in c) c[s]++
  }
  return c
}
const imageSourceCounts = computed(() => countBySource(candidateKind.value === 'backdrops' ? (showLevelAssets.value.backdrops || []) : posters.value))
const logoSourceCounts = computed(() => countBySource(logos.value))

const filteredPosters = computed(() => {
  if (candidateKind.value === 'backdrops') {
    return (showLevelAssets.value.backdrops || []).filter((p: any) => {
      if (!matchesTextFilter(p, backdropFilter.value)) return false
      const src = (p.source || 'tmdb').toLowerCase()
      if (src === 'mediux') return showMediuxPosters.value
      if (src === 'fanart') return showFanartPosters.value
      if (src === 'tvdb') return showTvdbPosters.value
      return showTmdbPosters.value
    })
  }
  return filterPosterCandidates(posters.value)
})

// The poster thumbnails the left panel shows: the text filter, language filter
// and source ticks. The automatic pick for a season (seasonAutoPoster) uses the
// same rule, so the strip, Save to Disk and the editor agree on a season's poster.
function filterPosterCandidates(list: any[]): any[] {
  let items = list
  if (posterFilter.value === 'textless') {
    // Treat posters with no language or has_text=false as textless
    items = items.filter((p) => p.source !== 'mediux' && (p.has_text === false || !p.language))
  } else if (posterFilter.value === 'text') {
    items = items.filter((p) => p.has_text === true)
  }

  // Only apply language filter when not filtering for textless (textless posters don't have language tags)
  if (posterFilter.value !== 'textless' && posterLanguageFilter.value === 'en') {
    items = items.filter((p) => {
      const lang = (p.language || '').toLowerCase()
      return lang === 'en' || lang === 'eng'
    })
  }

  items = items.filter((p) => {
    const src = (p.source || 'tmdb').toLowerCase()
    if (src === 'mediux') return showMediuxPosters.value
    if (src === 'fanart') return showFanartPosters.value
    if (src === 'tvdb') return showTvdbPosters.value
    return showTmdbPosters.value
  })

  return items
}

// The series' posters; a season's own posters plus, with the textless filter,
// the series' textless ones after them (same list fetchImagesForCurrentSeason builds).
function seasonCandidatePosters(season: Season): any[] {
  if (season.isSeries) return showLevelAssets.value.posters || []
  const own = seasonAssetsCache.value[season.key]?.posters || []
  if (posterFilter.value !== 'textless') return own
  const seriesTextless = (showLevelAssets.value.posters || []).filter((p: any) => p.has_text === false)
  return [...own, ...seriesTextless.map((p: any) => ({ ...p, _isSeriesPoster: true }))]
}

// The poster a season gets when none was picked for it: the first thumbnail the
// left panel would show for it. null when its images aren't loaded yet.
function seasonAutoPoster(season: Season): string | null {
  return filterPosterCandidates(seasonCandidatePosters(season))[0]?.url || null
}


// TMDb serves `thumb` as a resized w300 PNG and `url` as the original file -- for
// SVG-sourced or newly-added logos, the resized thumbnail variant can 404 (a known
// TMDb CDN propagation quirk) even though the original loads fine. Track which thumbs
// have failed so the <img> can fall back to the full-size url instead of staying blank.
const failedLogoThumbs = ref(new Set<string>())
const logoThumbSrc = (l: { url: string; thumb?: string }) => (failedLogoThumbs.value.has(l.url) ? l.url : (l.thumb || l.url))
const onLogoThumbError = (l: { url: string; thumb?: string }) => {
  if (l.thumb && l.thumb !== l.url && !failedLogoThumbs.value.has(l.url)) {
    failedLogoThumbs.value = new Set(failedLogoThumbs.value).add(l.url)
  }
}

const filteredLogos = computed(() => {
  let items = logos.value
  // Only apply language filter if there's a language tag (logos without language tags are universal)
  if (logoLanguageFilter.value === 'en') {
    items = items.filter((l) => {
      const lang = (l.language || '').toLowerCase()
      // Include logos with no language (universal) or English language
        return !l.language || lang === 'en' || lang === 'eng'
      })
    }
    if (!showClearArt.value) {
      items = items.filter((l) => (l.type || 'logo') === 'logo')
    }
    items = items.filter((l) => {
      const src = (l.source || 'tmdb').toLowerCase()
    if (src === 'fanart') return showFanartLogos.value
    if (src === 'tvdb') return showTvdbLogos.value
    return showTmdbLogos.value
  })
  const scoreLogo = (l: any) => {
    const url = (l.url || '').toLowerCase()
    const likes = Number(l.likes || 0)
    const isWhite = url.includes('white') || url.includes('_w') || url.includes('-w') || url.includes('light')
    if (logoPreference.value === 'white') return (isWhite ? 1000 : 0) + likes
    if (logoPreference.value === 'color') return (isWhite ? -100 : 0) + likes
    return likes
  }
  return [...items].sort((a, b) => scoreLogo(b) - scoreLogo(a))
})

const optionsPayload = computed(() => {
  // Generate season text (e.g., "Season 1" or "Specials") - only for actual seasons, not series
  let seasonText = ""
  let seasonNumber = ""
  if (currentSeason.value && !currentSeason.value.isSeries) {
    if (currentSeason.value.index === 0) {
      seasonText = "Specials"
    } else {
      seasonText = `Season ${currentSeason.value.index}`
    }
    seasonNumber = String(currentSeason.value.index)
  }

  // Replace {season} and {season number} placeholders in custom text
  const processedCustomText = customText.value.replace('{season}', seasonText).replace('{season number}', seasonNumber)

  const payload: Record<string, any> = {
    poster_zoom: options.value.posterZoom / 100,
    poster_shift_y: options.value.posterShiftY / 100,
    matte_height_ratio: options.value.matteHeight / 100,
    fade_height_ratio: options.value.fadeHeight / 100,
    top_matte_height_ratio: options.value.topMatteHeight / 100,
    top_fade_height_ratio: options.value.topFadeHeight / 100,
    vignette_strength: options.value.vignette / 100,
    grain_amount: options.value.grain / 100,
    logo_scale: options.value.logoScale / 100,
    logo_offset: options.value.logoOffset / 100,
    uniform_logo_max_w: options.value.uniformLogoMaxW,
    uniform_logo_max_h: options.value.uniformLogoMaxH,
    uniform_logo_offset_x: options.value.uniformLogoOffsetX / 100,
    uniform_logo_offset_y: options.value.uniformLogoOffsetY / 100,
    uniform_logo_h_align: options.value.uniformLogoHAlign,
    uniform_logo_v_align: options.value.uniformLogoVAlign,
    uniform_logo_shadow_enabled: options.value.uniformLogoShadowEnabled,
    uniform_logo_shadow_opacity: options.value.uniformLogoShadowOpacity,
    uniform_logo_shadow_angle: options.value.uniformLogoShadowAngle,
    uniform_logo_shadow_distance: options.value.uniformLogoShadowDistance,
    uniform_logo_shadow_size: options.value.uniformLogoShadowSize,
    uniform_logo_shadow_color: options.value.uniformLogoShadowColor,
    ...lookPayload(options.value),
    border_enabled: options.value.borderEnabled,
    border_px: options.value.borderThickness,
    border_color: options.value.borderColor,
    overlay_file: options.value.overlayFile || null,
    overlay_opacity: options.value.overlayOpacity / 100,
    overlay_mode: options.value.overlayMode,
    logo_mode: logoMode.value,
    logo_hex: logoHex.value,
    poster_filter: posterFilter.value,
    logo_preference: logoPreference.value,
    text_overlay_enabled: textOverlayEnabled.value,
    custom_text: processedCustomText,
    font_family: fontFamily.value,
    font_size: fontSize.value,
    font_weight: fontWeight.value,
    text_color: textColor.value,
    text_align: textAlign.value,
    text_transform: textTransform.value,
    letter_spacing: letterSpacing.value,
    line_height: lineHeight.value / 100,
    position_y: positionY.value / 100,
    shadow_enabled: shadowEnabled.value,
    shadow_blur: shadowBlur.value,
    shadow_offset_x: shadowOffsetX.value,
    shadow_offset_y: shadowOffsetY.value,
    shadow_color: shadowColor.value,
    shadow_opacity: shadowOpacity.value / 100,
    stroke_enabled: strokeEnabled.value,
    stroke_width: strokeWidth.value,
    stroke_color: strokeColor.value,
    text_bbox_enabled: textBboxEnabled.value,
    ...textBoxPayload(),
    overlay_config_ids: [...options.value.overlayConfigIds],
    overlay_config_ids_below: [...options.value.overlayConfigIdsBelow]
  }

  // Only include season_text/season_number if they're not empty (for seasons, not series)
  if (seasonText) {
    payload.season_text = seasonText
    payload.season_number = seasonNumber
    payload.season_name = currentSeason.value?.title || ''
    payload.season_show_tmdb_id = tmdbId.value
  }

  return payload
})

const bgUrl = computed(() => selectedPoster.value || '')

// Zoom (%) and horizontal pan (%) per background image, editor-only (not preset fields).
// Applied at each render call with THAT render's own background -- not baked into
// optionsPayload, which is copied into other seasons' renders.
const bgAdjust = ref<Record<string, { zoom: number; shiftX: number }>>({})
// Zoom/pan are only offered (and only applied) when the background is a backdrop.
const isBackdropUrl = (url: string | null | undefined) =>
  !!url && (showLevelAssets.value.backdrops || []).some((b: any) => b.url === url)
const isBackdropBg = computed(() => isBackdropUrl(bgUrl.value))
const bgZoom = computed<number>({
  get: () => (isBackdropBg.value ? bgAdjust.value[bgUrl.value]?.zoom ?? 100 : 100),
  set: (v) => { bgAdjust.value = { ...bgAdjust.value, [bgUrl.value]: { zoom: Number(v) || 100, shiftX: bgShiftX.value } } },
})
const bgShiftX = computed<number>({
  get: () => (isBackdropBg.value ? bgAdjust.value[bgUrl.value]?.shiftX ?? 0 : 0),
  set: (v) => { bgAdjust.value = { ...bgAdjust.value, [bgUrl.value]: { zoom: bgZoom.value, shiftX: Number(v) || 0 } } },
})
const resetBgAdjust = () => {
  const next = { ...bgAdjust.value }
  delete next[bgUrl.value]
  bgAdjust.value = next
}
const withBgAdjust = <T extends Record<string, any>>(opts: T, url: string | null | undefined): T => {
  const adj = url && isBackdropUrl(url) ? bgAdjust.value[url] : undefined
  if (!adj) return opts
  return { ...opts, poster_zoom: (Number(opts.poster_zoom) || 1) * (adj.zoom / 100), poster_shift_x: adj.shiftX / 100 }
}
const logoUrl = computed(() => (logoMode.value === 'none' ? '' : selectedLogo.value || ''))

const reloadPreset = async () => {
  await presetService.load()
  if (selectedPreset.value) {
    applyPresetOptions(selectedPreset.value)
    applyPosterFilter()
    applyLogoPreference()
    success('Design reloaded!')
  }
}

const saveCurrentPreset = async () => {
  if (!selectedTemplate.value || !selectedPreset.value) {
    notifyError('Please select a template and design')
    return
  }

  // Convert frontend options to backend format
  const backendOptions = {
    poster_zoom: options.value.posterZoom / 100,
    poster_shift_y: options.value.posterShiftY / 100,
    matte_height_ratio: options.value.matteHeight / 100,
    fade_height_ratio: options.value.fadeHeight / 100,
    top_matte_height_ratio: options.value.topMatteHeight / 100,
    top_fade_height_ratio: options.value.topFadeHeight / 100,
    vignette_strength: options.value.vignette / 100,
    grain_amount: options.value.grain / 100,
    logo_scale: options.value.logoScale / 100,
    logo_offset: options.value.logoOffset / 100,
    uniform_logo_max_w: options.value.uniformLogoMaxW,
    uniform_logo_max_h: options.value.uniformLogoMaxH,
    uniform_logo_offset_x: options.value.uniformLogoOffsetX / 100,
    uniform_logo_offset_y: options.value.uniformLogoOffsetY / 100,
    uniform_logo_h_align: options.value.uniformLogoHAlign,
    uniform_logo_v_align: options.value.uniformLogoVAlign,
    uniform_logo_shadow_enabled: options.value.uniformLogoShadowEnabled,
    uniform_logo_shadow_opacity: options.value.uniformLogoShadowOpacity,
    uniform_logo_shadow_angle: options.value.uniformLogoShadowAngle,
    uniform_logo_shadow_distance: options.value.uniformLogoShadowDistance,
    uniform_logo_shadow_size: options.value.uniformLogoShadowSize,
    uniform_logo_shadow_color: options.value.uniformLogoShadowColor,
    ...lookPayload(options.value),
    border_enabled: options.value.borderEnabled,
    border_px: options.value.borderThickness,
    border_color: options.value.borderColor,
    overlay_file: options.value.overlayFile,
    overlay_opacity: options.value.overlayOpacity / 100,
    overlay_mode: options.value.overlayMode,
    poster_filter: posterFilter.value,
    logo_preference: logoPreference.value,
    logo_mode: logoMode.value,
    logo_hex: logoHex.value,
    text_overlay_enabled: textOverlayEnabled.value,
    custom_text: customText.value,
    font_family: fontFamily.value,
    font_size: fontSize.value,
    font_weight: fontWeight.value,
    text_color: textColor.value,
    text_align: textAlign.value,
    text_transform: textTransform.value,
    letter_spacing: letterSpacing.value,
    line_height: lineHeight.value / 100,
    position_y: positionY.value / 100,
    shadow_enabled: shadowEnabled.value,
    shadow_blur: shadowBlur.value,
    shadow_offset_x: shadowOffsetX.value,
    shadow_offset_y: shadowOffsetY.value,
    shadow_color: shadowColor.value,
    shadow_opacity: shadowOpacity.value / 100,
    stroke_enabled: strokeEnabled.value,
    stroke_width: strokeWidth.value,
    stroke_color: strokeColor.value,
    text_bbox_enabled: textBboxEnabled.value,
    ...textBoxPayload(),
    overlay_config_ids: [...options.value.overlayConfigIds],
    overlay_config_ids_below: [...options.value.overlayConfigIdsBelow]
  }

  // When editing season options, we need to save to season_options_json
  // The presetService will handle both options and season_options
  const beforeOverlays = storedOverlayLists()
  if (selectedPosterType.value === 'season') {
    // Fetch current preset, update only season_options
    const currentPreset = presets.value.find(p => p.id === selectedPreset.value)
    if (currentPreset) {
      // Save via API to update season_options_json specifically
      try {
        const res = await fetch(`${apiBase}/api/presets/save-season-options`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            template_id: selectedTemplate.value,
            preset_id: selectedPreset.value,
            season_options: backendOptions
          })
        })
        if (!res.ok) throw new Error(`API error ${res.status}`)
        success('Season design saved!')
        await presetService.load()
        await offerPresetRefresh(beforeOverlays)
      } catch (e) {
        notifyError(`Failed to save: ${e instanceof Error ? e.message : 'Unknown error'}`)
      }
    }
  } else {
    // Save to regular options_json
    await presetService.savePreset(backendOptions)
    if (!presetService.error.value) {
      success('Design saved!')
      await offerPresetRefresh(beforeOverlays)
    } else {
      notifyError(`Failed to save: ${presetService.error.value}`)
    }
  }
}

const saveAsNewPreset = async () => {
  if (!newPresetId.value.trim()) {
    notifyError('Enter a design id to save as')
    return
  }

  // Preset IDs are used as filenames/DB keys and only allow letters, numbers, hyphens,
  // and underscores server-side — slugify here so a natural-language name like "top overlay"
  // doesn't silently succeed on save but then fail every subsequent preview/render.
  const slugified = newPresetId.value.trim().replace(/\s+/g, '-').replace(/[^a-zA-Z0-9_-]/g, '')
  if (!slugified) {
    notifyError('Design id must contain letters, numbers, hyphens, or underscores')
    return
  }
  if (slugified !== newPresetId.value.trim()) {
    notifyInfo(`Design id can't contain spaces or special characters — saving as "${slugified}"`)
  }

  const backendOptions = {
    poster_zoom: options.value.posterZoom / 100,
    poster_shift_y: options.value.posterShiftY / 100,
    matte_height_ratio: options.value.matteHeight / 100,
    fade_height_ratio: options.value.fadeHeight / 100,
    top_matte_height_ratio: options.value.topMatteHeight / 100,
    top_fade_height_ratio: options.value.topFadeHeight / 100,
    vignette_strength: options.value.vignette / 100,
    grain_amount: options.value.grain / 100,
    logo_scale: options.value.logoScale / 100,
    logo_offset: options.value.logoOffset / 100,
    uniform_logo_max_w: options.value.uniformLogoMaxW,
    uniform_logo_max_h: options.value.uniformLogoMaxH,
    uniform_logo_offset_x: options.value.uniformLogoOffsetX / 100,
    uniform_logo_offset_y: options.value.uniformLogoOffsetY / 100,
    uniform_logo_h_align: options.value.uniformLogoHAlign,
    uniform_logo_v_align: options.value.uniformLogoVAlign,
    uniform_logo_shadow_enabled: options.value.uniformLogoShadowEnabled,
    uniform_logo_shadow_opacity: options.value.uniformLogoShadowOpacity,
    uniform_logo_shadow_angle: options.value.uniformLogoShadowAngle,
    uniform_logo_shadow_distance: options.value.uniformLogoShadowDistance,
    uniform_logo_shadow_size: options.value.uniformLogoShadowSize,
    uniform_logo_shadow_color: options.value.uniformLogoShadowColor,
    ...lookPayload(options.value),
    border_enabled: options.value.borderEnabled,
    border_px: options.value.borderThickness,
    border_color: options.value.borderColor,
    overlay_file: options.value.overlayFile,
    overlay_opacity: options.value.overlayOpacity / 100,
    overlay_mode: options.value.overlayMode,
    poster_filter: posterFilter.value,
    logo_preference: logoPreference.value,
    logo_mode: logoMode.value,
    logo_hex: logoHex.value,
    text_overlay_enabled: textOverlayEnabled.value,
    custom_text: customText.value,
    font_family: fontFamily.value,
    font_size: fontSize.value,
    font_weight: fontWeight.value,
    text_color: textColor.value,
    text_align: textAlign.value,
    text_transform: textTransform.value,
    letter_spacing: letterSpacing.value,
    line_height: lineHeight.value / 100,
    position_y: positionY.value / 100,
    shadow_enabled: shadowEnabled.value,
    shadow_blur: shadowBlur.value,
    shadow_offset_x: shadowOffsetX.value,
    shadow_offset_y: shadowOffsetY.value,
    shadow_color: shadowColor.value,
    shadow_opacity: shadowOpacity.value / 100,
    stroke_enabled: strokeEnabled.value,
    stroke_width: strokeWidth.value,
    stroke_color: strokeColor.value,
    text_bbox_enabled: textBboxEnabled.value,
    ...textBoxPayload(),
    overlay_config_ids: [...options.value.overlayConfigIds],
    overlay_config_ids_below: [...options.value.overlayConfigIdsBelow]
  }

  // "Save As" from a season tab keeps the preset's two configs apart: the new preset's series
  // config is the current preset's saved series options, and its season config is this
  // season's current settings. (It used to make the season settings the series config and
  // reset the season config to the defaults, which dropped the logo.)
  if (selectedPosterType.value === 'season') {
    // Series config = the source preset's saved series options; season config = this season.
    const source = presets.value.find((p) => p.id === selectedPreset.value)
    await presetService.savePresetAs(slugified, (source?.options as any) ?? backendOptions, backendOptions as any)
  } else {
    await presetService.savePresetAs(slugified, backendOptions)
  }
  if (!presetService.error.value) {
    selectedPreset.value = slugified
    success(
      selectedPosterType.value === 'season'
        ? 'Design saved as new! (series settings copied from the current design, season settings from this season)'
        : 'Design saved as new!'
    )
    newPresetId.value = ''
  } else {
    notifyError(`Failed to save: ${presetService.error.value}`)
  }
}

const applyLogoPreference = () => {
  logoByHand.value = false
  if (!logos.value.length) return
  if (logoMode.value === 'none') return
  const ordered = filteredLogos.value
  if (!ordered.length) return
  const known = settledLogos.get(logoPickKey(logoPreference.value, logoMode.value))
  if (known !== undefined && (known === null || ordered.some((l) => l.url === known))) {
    logoPickSeq++
    selectedLogo.value = known
    return
  }
  const shown = ordered[0]?.url || null
  selectedLogo.value = shown
  void matchBatchLogo(shown)
}

// v2.2.0-beta.12: the order above guesses which logos are white from their
// file names. Ask for the pick Batch Edit and webhooks make (it looks at the
// logos), so the editor starts on the same one. A logo picked here meanwhile,
// another title or a filtered-out logo keeps what is shown. Picks are kept, so
// going from season to season starts on the right one.
let logoPickSeq = 0
const logoByHand = ref(false)
const settledLogos = new Map<string, string | null>()
const logoPickKey = (preference: string, mode: string) =>
  [tmdbId.value, preference, mode, selectedTemplate.value, selectedPreset.value].join('|')
const matchBatchLogo = async (shown: string | null) => {
  const seq = ++logoPickSeq
  const id = tmdbId.value
  if (!id) return
  const key = logoPickKey(logoPreference.value, logoMode.value)
  const url = await pickLogo(id, true, { logo_preference: logoPreference.value, logo_mode: logoMode.value },
    { template_id: selectedTemplate.value, preset_id: selectedPreset.value })
  if (url !== undefined) settledLogos.set(key, url)
  if (seq !== logoPickSeq || id !== tmdbId.value || selectedLogo.value !== shown || url === undefined) return
  if (url === null || filteredLogos.value.some((l) => l.url === url)) selectedLogo.value = url
}
const chooseLogo = (url: string | null) => {
  logoPickSeq++
  logoByHand.value = true
  selectedLogo.value = url
}
// The logo a season or series was left with: the one picked by hand, else the
// automatic pick (which may have settled after its settings were kept).
const cachedLogo = (c: any): string | null | undefined => {
  if (!c || c.logoByHand) return c?.selectedLogo
  return settledLogos.get(logoPickKey(c.logoPreference ?? logoPreference.value, c.logoMode ?? logoMode.value)) ?? c.selectedLogo
}

const applyPosterFilter = () => {
  const isSeason = !!(currentSeason.value && !currentSeason.value.isSeries)
  const seasonPosters = posters.value || []
  const seriesPosters = showLevelAssets.value.posters || []
  if (!seasonPosters.length && !(isSeason && seriesPosters.length)) return

  if (posterFilter.value === 'textless') {
    const seasonTextless = seasonPosters.find((p) => p.has_text === false)
    const seriesTextless = isSeason ? seriesPosters.find((p: any) => p.has_text === false) : null
    const choice = seasonTextless || seriesTextless

    // If no textless at all, keep existing selection or first season poster
    if (choice) {
      // Replace selection if it's empty or currently not textless
      if (!selectedPoster.value) selectedPoster.value = choice.url
      else {
        const currentIsTextless = [...seasonPosters, ...seriesPosters].some((p) => p.url === selectedPoster.value && p.has_text === false)
        if (!currentIsTextless) selectedPoster.value = choice.url
      }
    } else if (!selectedPoster.value) {
      selectedPoster.value = seasonPosters[0]?.url || null
    }
  } else if (posterFilter.value === 'text') {
    const withText = seasonPosters.find((p) => p.has_text === true)
    if (withText) selectedPoster.value = withText.url
    else if (!selectedPoster.value) selectedPoster.value = seasonPosters[0]?.url || null
  } else if (!selectedPoster.value && seasonPosters.length) {
    const firstPoster = seasonPosters[0]
    if (firstPoster) selectedPoster.value = firstPoster.url
  }
}

const clearAssets = () => {
  posters.value = []
  logos.value = []
  selectedPoster.value = null
  selectedLogo.value = null
  bgAdjust.value = {}
  seasonAssetsCache.value = {}
  showLevelAssets.value = { posters: [], logos: [], backdrops: [] }
  logoByHand.value = false
  logoPickSeq++
}
const fetchTmdbAssets = async () => {
  clearAssets()
  const forKey = props.movie.key // another show may be opened while these load
  try {
    // Detect media type (movie or TV show)
    const mediaType = props.movie.mediaType || 'movie'
    const isTvShow = mediaType === 'tv-show'

  if (isApiMode.value) {
    // No media-server item: the TMDb id comes with the item. The images endpoint
    // resolves the TVDB id itself when none is passed.
    tmdbId.value = Number(props.movie.tmdb_id) || null
    tvdbId.value = null
  } else {
    // Use appropriate endpoint for TMDB ID lookup
    const tmdbEndpoint = isTvShow
      ? `${apiBase}/api/tv-show/${props.movie.key}/tmdb`
      : `${apiBase}/api/movie/${props.movie.key}/tmdb`

    const tmdbRes = await fetch(tmdbEndpoint)
    const tmdb = await tmdbRes.json()
    if (props.movie.key !== forKey) return
    tmdbId.value = tmdb.tmdb_id || null
    tvdbId.value = tmdb.tvdb_id || null
  }
  if (!tmdbId.value) return

    // Use appropriate endpoint for images
  const tvdbQuery = tvdbId.value ? `&tvdb_id=${tvdbId.value}` : ''
  const imagesEndpoint = isTvShow
    ? `${apiBase}/api/tmdb/tv/${tmdbId.value}/images?${tvdbQuery.replace(/^&/, '')}`
    : `${apiBase}/api/tmdb/${tmdbId.value}/images`

    const imgRes = await fetch(imagesEndpoint)
    const imgs = await imgRes.json()
    if (props.movie.key !== forKey) return
    posters.value = imgs.posters || []
    logos.value = imgs.logos || []
    showLevelAssets.value = {
      posters: imgs.posters || [],
      logos: imgs.logos || [],
      backdrops: imgs.backdrops || []
    }
    applyPosterFilter()
    applyLogoPreference()
    ensurePosterSelected()
  } catch (e) {
    console.error(e)
  }
}

const fetchImagesForSeason = async (season: Season) => {
  if (!tmdbId.value) return

  // Series entry uses show-level assets
  if (season.isSeries) {
    return {
      posters: showLevelAssets.value.posters || [],
      logos: showLevelAssets.value.logos || [],
      backdrops: showLevelAssets.value.backdrops || []
    }
  }

  // Use cached assets if available
  const cached = seasonAssetsCache.value[season.key]
  if (cached) {
    return cached
  }

  try {
    const tvdbQuery = tvdbId.value ? `&tvdb_id=${tvdbId.value}` : ''
    const imgRes = await fetch(`${apiBase}/api/tmdb/tv/${tmdbId.value}/images?season=${season.index}${tvdbQuery}`)
    if (!imgRes.ok) throw new Error('Failed to fetch season images')
    const imgs = await imgRes.json()
    const assets = {
      posters: imgs.posters || [],
      logos: imgs.logos || [],
      backdrops: imgs.backdrops || []
    }
    seasonAssetsCache.value[season.key] = assets
    return assets
  } catch (err) {
    console.error('Failed to fetch season images:', err)
    return { posters: [], logos: [], backdrops: [] }
  }
}

const fetchImagesForCurrentSeason = async (skipRestore = false) => {
  const season = currentSeason.value
  if (!season) return

  const assets = await fetchImagesForSeason(season)
  // The user may have switched seasons while this fetch was in flight; don't
  // fill the new season's picker with the old season's images.
  if (currentSeason.value?.key !== season.key) return
  if (assets) {
    const seasonPosters = assets.posters || []
    posters.value = seasonPosters

    // For seasons with textless filter, also include series textless posters
    // Season posters are shown FIRST, then series posters are appended
    if (!season.isSeries && posterFilter.value === 'textless') {
      const seriesTextlessPosters = (showLevelAssets.value.posters || [])
        .filter((p: any) => p.has_text === false)

      if (seriesTextlessPosters.length > 0) {
        // Add series textless posters to the END of the list with a marker
        const markedSeriesPosters = seriesTextlessPosters.map((p: any) => ({
          ...p,
          _isSeriesPoster: true  // Mark so we can show in UI
        }))
        // Season posters first, then series posters
        posters.value = [...seasonPosters, ...markedSeriesPosters]
      }
    }

    logos.value = assets.logos || []
    applyPosterFilter()
    applyLogoPreference()
    if (!season.isSeries && !skipRestore) {
      restoreSettingsForCurrent()
    }
  }
}

// Fetch assets for all selected seasons in parallel
const fetchAssetsForAllSeasons = async () => {
  if (!tmdbId.value) {
    return
  }

  const selectedKeys = Array.from(selectedSeasons.value)
  const seasonsToFetch = selectedKeys
    .map(key => seasons.value.find(s => s.key === key))
    .filter(Boolean) as Season[]

  await Promise.all(seasonsToFetch.map(season => fetchImagesForSeason(season)))
}

const fetchLabels = async () => {
  if (isApiMode.value) { labels.value = []; selectedLabels.value = new Set(); return }
  try {
    // Use appropriate endpoint based on media type
    const mediaType = props.movie.mediaType || 'movie'
    const isTvShow = mediaType === 'tv-show'
    const labelsEndpoint = isTvShow
      ? `${apiBase}/api/tv-show/${props.movie.key}/labels`
      : `${apiBase}/api/movie/${props.movie.key}/labels`

    const res = await fetch(labelsEndpoint)
    if (!res.ok) return
    const data = await res.json()
    labels.value = data.labels || []
    // Apply default labels to remove from settings
    // This show's library (all TV libraries when unknown; this used to read the
    // movie list), plus "Overlay" while Kometa compatibility is on.
    const defaultToRemove = labelsToRemoveFor(props.movie.library_id, 'tv')

    selectedLabels.value = new Set(defaultToRemove.filter((label: string) => labels.value.includes(label)))
  } catch (e) {
    console.error(e)
  }
}

// After a send: refresh the grid thumbnail of every other server's copy that
// got the poster. fetchExistingPoster() only refreshes the one on screen.
const refreshSentThumbnails = async (sent: { server_id: string; rating_key: string }[]) => {
  if (isApiMode.value) return
  const kind = 'tv-show'
  await Promise.all(sent.filter(t => t.rating_key && t.rating_key !== viewingRatingKey.value).map(async (t) => {
    try {
      const res = await fetch(`${apiBase}/api/${kind}/${t.rating_key}/poster?meta=1`)
      if (!res.ok) return
      const data = await res.json()
      if (data.url) updateGlobalPosterCache(t.rating_key, data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`)
    } catch { /* the grid catches up on its next load */ }
  }))
}

const updateGlobalPosterCache = (key: string, url: string | null) => {
  if (isApiMode.value || typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem(POSTER_CACHE_KEY)
    const cache = raw ? JSON.parse(raw) : {}
    cache[key] = url
    sessionStorage.setItem(POSTER_CACHE_KEY, JSON.stringify(cache))
    // Update shared movies list so search/header reflect the new poster immediately
    setMoviePoster(key, url)
  } catch {
    /* ignore */
  }
}

const fetchExistingPoster = async (forceRefresh?: boolean | Event) => {
  if (isApiMode.value) { existingPoster.value = null; return }
  try {
    // Handle both boolean and Event parameter
    const refreshFlag = typeof forceRefresh === 'boolean'
      ? forceRefresh
      : (forceRefresh instanceof Event ? true : false)

    // Multi-server-aware for both series and season now (Quirk #100) --
    // viewingRatingKey resolves correctly either way, reducing to the
    // season's/series' own key (an exact no-op) for any show with no
    // resolved linked servers, same as before season support existed.
    const targetKey = viewingRatingKey.value

    // A season's own rating_key is never individually scanned/cached (only
    // the series-level item is), so the backend's rating_key -> server_id
    // DB lookup can't resolve it and silently defaults to Plex -- passing
    // the server we already know we're viewing sidesteps that entirely.
    const res = await fetch(`${apiBase}/api/movie/${targetKey}/poster?meta=1&server_id=${encodeURIComponent(viewingServerId.value)}${refreshFlag ? '&force_refresh=1' : ''}`)
    if (!res.ok) {
      existingPoster.value = null
      if (isOwnServerView.value) updateGlobalPosterCache(targetKey, null)
      posterRefreshKey.value += 1
      return
    }
    const data = await res.json()
    if (data.url) {
      // Use absolute URL so it works when API is on another host/port
      existingPoster.value = data.url.startsWith('http')
        ? data.url
        : `${apiBase}${data.url}`
      if (isOwnServerView.value) {
        updateGlobalPosterCache(targetKey, existingPoster.value)
        // Update the thumbnail for the target season/series in the left list
        seasons.value = seasons.value.map(s => s.key === targetKey ? { ...s, thumb: existingPoster.value || s.thumb } : s)
      }
    } else {
      existingPoster.value = null
      if (isOwnServerView.value) updateGlobalPosterCache(targetKey, null)
    }
    // Force re-render by toggling key
    posterRefreshKey.value += 1
  } catch (err) {
    console.error('Failed to fetch existing poster:', err)
    existingPoster.value = null
    if (isOwnServerView.value) updateGlobalPosterCache(props.movie.key, null)
    posterRefreshKey.value += 1
  }
}

const fetchExistingLogo = async (forceRefresh = false) => {
  if (isApiMode.value) { existingLogo.value = null; return }
  try {
    // Always resolves against the SERIES' own linked-server mapping,
    // regardless of whether a season is currently focused -- logos are
    // series-level only in this app's model (Quirk #99's original note,
    // still true), so a season poster being previewed on a linked server
    // doesn't change which logo/server this fetches. viewingServerId still
    // applies -- previewing the series logo on a different linked server
    // works the same while a season is focused as while the series is.
    const targetKey = seriesLinkedServers.value.find(s => s.server_id === viewingServerId.value)?.rating_key || props.movie.key
    const params = `${forceRefresh ? 'force_refresh=1&' : ''}v=${Date.now()}`
    const url = `${apiBase}/api/logo/${targetKey}?${params}`
    const res = await fetch(url)
    existingLogo.value = res.ok ? url : null
    logoRefreshKey.value += 1
  } catch {
    existingLogo.value = null
  }
}

// Switching which linked server's poster/logo is being previewed re-fetches
// both against that server's own rating_key -- works for series or season
// alike now (Quirk #100); showServerPreviewToggle already gates the ‹ › UI
// itself, so this only ever fires from a user action that's actually visible.
watch(viewingServerId, () => {
  fetchExistingPoster()
  fetchExistingLogo()
})

const toggleLabel = (label: string) => {
  const set = new Set(selectedLabels.value)
  if (set.has(label)) set.delete(label)
  else set.add(label)
  selectedLabels.value = set
}

// True from a show change until the new show's seasons and artwork are in: a
// preview before that would be drawn with the last show's poster or a guess.
let showLoading = false
// The preview being drawn now: asking for the very same one again doesn't draw it twice.
let drawing: { key: string; seq: number; changeSeq: number } | null = null
const doPreview = async (skipBackgroundRender = false) => {
  if (showLoading) return
  if (overlayOnly.value) return doOverlayOnlyPreview()
  if (mediuxFirst.value && !mxOwn.value) {
    // The MediUX poster doesn't change with the editor's settings: fetched once per piece.
    const known = mxInfoKey.value === mxPieceKey.value ? mxInfo.value : null
    if (known?.status === 'mediux' && render.lastPreview.value) { previewDirty.value = false; return }
    const st = known && known.status !== 'mediux' ? known.status : await doMediuxFirstPreview()
    if (st === 'mediux' || st === 'stale') return
    // No ranked creator has it (or MediUX can't be read): the editor's own render below.
  }
  const capturedChangeSeq = previewChangeSeq
  if (!bgUrl.value) return
  // Cache current settings before rendering
  saveCurrentSettings()

  // Capture reactive values at the start to prevent race conditions
  // If user clicks to switch seasons while render is in progress,
  // we want to use the season info from when render started, not when it completes
  const season = currentSeason.value
  const capturedBgUrl = bgUrl.value
  const capturedLogoUrl = logoUrl.value
  const capturedTemplate = selectedTemplate.value
  const capturedPreset = selectedPreset.value

  // Capture season text at the start to prevent wrong text appearing
  let capturedSeasonText = ""
  let capturedSeasonNumber = ""
  if (season && !season.isSeries) {
    if (season.index === 0) {
      capturedSeasonText = "Specials"
    } else {
      capturedSeasonText = `Season ${season.index}`
    }
    capturedSeasonNumber = String(season.index)
  }

  // Build options payload with captured season text
  const processedCustomText = customText.value.replace('{season}', capturedSeasonText).replace('{season number}', capturedSeasonNumber)

  const capturedOptionsPayload: Record<string, any> = {
    poster_zoom: options.value.posterZoom / 100,
    poster_shift_y: options.value.posterShiftY / 100,
    matte_height_ratio: options.value.matteHeight / 100,
    fade_height_ratio: options.value.fadeHeight / 100,
    top_matte_height_ratio: options.value.topMatteHeight / 100,
    top_fade_height_ratio: options.value.topFadeHeight / 100,
    vignette_strength: options.value.vignette / 100,
    grain_amount: options.value.grain / 100,
    logo_scale: options.value.logoScale / 100,
    logo_offset: options.value.logoOffset / 100,
    uniform_logo_max_w: options.value.uniformLogoMaxW,
    uniform_logo_max_h: options.value.uniformLogoMaxH,
    uniform_logo_offset_x: options.value.uniformLogoOffsetX / 100,
    uniform_logo_offset_y: options.value.uniformLogoOffsetY / 100,
    uniform_logo_h_align: options.value.uniformLogoHAlign,
    uniform_logo_v_align: options.value.uniformLogoVAlign,
    uniform_logo_shadow_enabled: options.value.uniformLogoShadowEnabled,
    uniform_logo_shadow_opacity: options.value.uniformLogoShadowOpacity,
    uniform_logo_shadow_angle: options.value.uniformLogoShadowAngle,
    uniform_logo_shadow_distance: options.value.uniformLogoShadowDistance,
    uniform_logo_shadow_size: options.value.uniformLogoShadowSize,
    uniform_logo_shadow_color: options.value.uniformLogoShadowColor,
    ...lookPayload(options.value),
    border_enabled: options.value.borderEnabled,
    border_px: options.value.borderThickness,
    border_color: options.value.borderColor,
    overlay_file: options.value.overlayFile || null,
    overlay_opacity: options.value.overlayOpacity / 100,
    overlay_mode: options.value.overlayMode,
    logo_mode: logoMode.value,
    logo_hex: logoHex.value,
    poster_filter: posterFilter.value,
    logo_preference: logoPreference.value,
    text_overlay_enabled: textOverlayEnabled.value,
    custom_text: processedCustomText,
    font_family: fontFamily.value,
    font_size: fontSize.value,
    font_weight: fontWeight.value,
    text_color: textColor.value,
    text_align: textAlign.value,
    text_transform: textTransform.value,
    letter_spacing: letterSpacing.value,
    line_height: lineHeight.value / 100,
    position_y: positionY.value / 100,
    shadow_enabled: shadowEnabled.value,
    shadow_blur: shadowBlur.value,
    shadow_offset_x: shadowOffsetX.value,
    shadow_offset_y: shadowOffsetY.value,
    shadow_color: shadowColor.value,
    shadow_opacity: shadowOpacity.value / 100,
    stroke_enabled: strokeEnabled.value,
    stroke_width: strokeWidth.value,
    stroke_color: strokeColor.value,
    text_bbox_enabled: textBboxEnabled.value,
    ...textBoxPayload(),
    overlay_config_ids: [...options.value.overlayConfigIds],
    overlay_config_ids_below: [...options.value.overlayConfigIdsBelow]
  }

  // Only include season_text/season_number if they're not empty (for seasons, not series)
  if (capturedSeasonText) {
    capturedOptionsPayload.season_text = capturedSeasonText
    capturedOptionsPayload.season_number = capturedSeasonNumber
    capturedOptionsPayload.season_name = season?.title || ''
    capturedOptionsPayload.season_show_tmdb_id = tmdbId.value
  }

  // Generate cache key based on captured settings
  Object.assign(capturedOptionsPayload, withBgAdjust({ ...capturedOptionsPayload }, capturedBgUrl))
  const cacheKey = season ? `${season.key}_${capturedBgUrl}_${capturedLogoUrl}_${JSON.stringify(capturedOptionsPayload)}` : ''

  // Check if we have a cached render for these exact settings
  if (cacheKey && renderedPreviewCache.value[cacheKey]) {
    previewRequestSeq++ // an older render still in flight must not overwrite the cached one
    lastPreview.value = renderedPreviewCache.value[cacheKey]
    if (previewChangeSeq === capturedChangeSeq) previewDirty.value = false
    return
  }

  // Render using captured values. Skip the shared lastPreview update here (skipLastPreviewUpdate=true) —
  // if the user switches seasons while this request is in flight, a stale response landing on the
  // globally-watched lastPreview ref would get attributed to whichever season is current by the time
  // it resolves, not the season it was actually rendered for. Instead, attribute the result to the
  // captured season explicitly below, and only update the visible preview if that season is still current.
  if (cacheKey && drawing?.key === cacheKey && drawing.seq === previewRequestSeq) {
    drawing.changeSeq = capturedChangeSeq
    return
  }
  const requestSeq = ++previewRequestSeq
  const mine = drawing = { key: cacheKey, seq: requestSeq, changeSeq: capturedChangeSeq }
  let result
  try {
    result = await render.preview(props.movie, capturedBgUrl, capturedLogoUrl, capturedOptionsPayload, capturedTemplate, capturedPreset, false, true)
  } finally {
    if (drawing === mine) drawing = null
  }

  if (result?.image_base64) {
    const imageUrl = `data:image/jpeg;base64,${result.image_base64}`

    // Store in cache if we have a season key
    if (cacheKey) {
      renderedPreviewCache.value[cacheKey] = imageUrl
    }

    // Not a poster of a show that isn't open any more.
    if (season && seasons.value.some(s => s.key === season.key)) {
      const existingIndex = renderedPreviews.value.findIndex(p => p.seasonKey === season.key)
      if (existingIndex >= 0) {
        const existing = renderedPreviews.value[existingIndex]
        if (existing) existing.imageUrl = imageUrl
      } else {
        renderedPreviews.value.push({ seasonKey: season.key, seasonTitle: season.title, imageUrl })
      }

      // Only touch the visible preview if the user hasn't switched to a different season
      // while this render was in flight (otherwise this stale response would overwrite
      // whatever season is now being viewed), and if no newer preview request for this
      // same season has since superseded it (otherwise a slow response to an old slider
      // value could stomp a newer, already-applied one).
      if (currentSeason.value?.key === season.key && requestSeq === previewRequestSeq) {
        const idx = renderedPreviews.value.findIndex(p => p.seasonKey === season.key)
        activePreviewIndex.value = idx >= 0 ? idx : renderedPreviews.value.length - 1
        lastPreview.value = imageUrl
        if (previewChangeSeq === mine.changeSeq) previewDirty.value = false
      }
    }
  }

  // After rendering current season, render all other selected seasons in background
  // Skip if caller will handle background rendering (e.g., selectAllSeasons)
  if (!skipBackgroundRender) {
    renderAllSelectedSeasons()
  }
}

// What the "Rendered Posters" strip renders for a season or the series that
// isn't the one on screen: its own poster (picked by the poster filter unless
// one was chosen for it), the logo, and the preset's season options. The send
// loops use the same inputs, so what's sent is what the strip shows. They used
// to switch the editor to each season instead, which kept the previous item's
// poster for a season never opened (so every season got the series poster).
type SeasonRenderInputs = { bg: string; logo: string | null; options: Record<string, any>; cacheKey: string }
const seasonRenderInputs = (season: Season, baseOptions: Record<string, any>, currentLogoUrl: string | null): SeasonRenderInputs | null => {
  const seasonKey = season.key
  const seasonTitle = season.title
  const seasonIsSeries = season.isSeries
  const seasonIndex = season.index

  // Get the poster URL for this specific season
  const seasonPosterUrl = season.thumb || season.poster || posterUrlForRatingKey(seasonKey)
  if (!seasonPosterUrl) return null

  // Check if user manually selected a different poster for this season
  const cachedPoster = selectedPosterCache.value[seasonKey]
  let seasonBgUrl = cachedPoster || seasonPosterUrl

  // No poster picked for this season: the first one its thumbnails would show,
  // else the season's own poster on the server.
  if (!cachedPoster) seasonBgUrl = seasonAutoPoster(season) || seasonPosterUrl

  // Get cached settings for this season
  const cachedSettings = settingsCache.value[seasonKey]

  // Build options using preset defaults + any cached customizations
  let seasonOptions = { ...baseOptions }

  // Add season_text/season_number for season-specific rendering
  let thisSeasonText = ''
  let thisSeasonNumber = ''
  if (!seasonIsSeries) {
    thisSeasonText = seasonIndex === 0 ? 'Specials' : `Season ${seasonIndex}`
    thisSeasonNumber = String(seasonIndex)
    seasonOptions.season_text = thisSeasonText
    seasonOptions.season_number = thisSeasonNumber
    seasonOptions.season_name = seasonTitle
    seasonOptions.season_show_tmdb_id = tmdbId.value
  }

  // For background renders, don't send text overlay, logo mode, or custom text
  // Let the backend preset's season_options define these per-season
  // Only send season_text so backend can use it for {season} placeholder replacement
  // markFieldModified() only ever tracks changes for actual seasons, never the series
  // (see its own isSeason check) -- userModifiedFields is deliberately empty for a
  // series key. saveCurrentSettings() caches the series' full live state unconditionally
  // (no preset-field stripping, unlike seasons), so for the series what matters is simply
  // whether cached data exists at all, not whether a specific field was flagged modified.
  const hasUserModifications = seasonIsSeries ? !!cachedSettings : cachedSettings && (userModifiedFields.value[seasonKey]?.size ?? 0) > 0

  if (!hasUserModifications) {
    // No user modifications - let backend preset season_options handle everything
    // Remove fields that should come from preset season_options
    const fieldsToRemove = [
      'text_overlay_enabled', 'custom_text', 'logo_mode', 'font_size', 'font_family',
      'font_weight', 'text_color', 'text_align', 'text_transform', 'letter_spacing', 'line_height',
      'position_y', 'shadow_enabled', 'shadow_blur', 'shadow_offset_x', 'shadow_offset_y',
      'shadow_color', 'shadow_opacity', 'stroke_enabled', 'stroke_width', 'stroke_color',
      'text_bbox_enabled', ...TEXT_BOX_KEYS
    ]
    seasonOptions = Object.keys(seasonOptions).reduce((acc, key) => {
      if (!fieldsToRemove.includes(key)) {
        (acc as any)[key] = (seasonOptions as any)[key]
      }
      return acc
    }, {} as any)
    // Keep season_text/season_number for backend placeholder replacement (only if not empty)
    if (thisSeasonText) {
      seasonOptions.season_text = thisSeasonText
      seasonOptions.season_number = thisSeasonNumber
      seasonOptions.season_name = seasonTitle
      seasonOptions.season_show_tmdb_id = tmdbId.value
    }
  } else {
    // User has modified this season - apply all of their season-specific customizations,
    // not just a hand-picked subset (see applyCachedPresetFields()'s own comment for why).
    applyCachedPresetFields(seasonOptions, cachedSettings)
  }

  const seasonLogoUrl = cachedLogo(cachedSettings) || currentLogoUrl

  seasonOptions = withBgAdjust(seasonOptions, seasonBgUrl)

  // Generate cache key
  const cacheKey = `${seasonKey}_${seasonBgUrl}_${seasonLogoUrl}_${JSON.stringify(seasonOptions)}`
  return { bg: seasonBgUrl, logo: seasonLogoUrl || null, options: seasonOptions, cacheKey }
}

// Render all selected seasons in the background so they're ready when user clicks them
const renderAllSelectedSeasons = async () => {
  if (overlayOnly.value) return
  const selectedKeys = Array.from(selectedSeasons.value)
  const currentKey = currentSeason.value?.key

  // Capture reactive values at the start to prevent race conditions
  const currentTemplate = selectedTemplate.value
  const currentPreset = selectedPreset.value
  const currentLogoUrl = logoUrl.value

  // Get base options but remove season-specific processed values
  const baseOptions = { ...optionsPayload.value }
  // Only remove custom_text and season_text which are already processed for current season
  // Keep text_overlay_enabled and logo_mode - they'll be handled per-season below
  delete (baseOptions as any).custom_text
  delete (baseOptions as any).season_text
  delete (baseOptions as any).season_number
  delete (baseOptions as any).season_name

  // Build array of seasons to render (excluding current which is already rendered)
  const seasonsToRender = selectedKeys
    .filter(key => key !== currentKey)
    .map(key => seasons.value.find(s => s.key === key))
    .filter(Boolean) as Season[]

  // Render all seasons in parallel for better performance
  const renderPromises = seasonsToRender.map(async (season) => {
    // Capture season details early to avoid race conditions
    const seasonKey = season.key
    const seasonTitle = season.title

    const inputs = seasonRenderInputs(season, baseOptions, currentLogoUrl)
    if (!inputs) {
      console.warn('[BACKGROUND RENDER] No poster URL for', seasonTitle)
      return
    }
    const { bg: seasonBgUrl, logo: seasonLogoUrl, options: seasonOptions, cacheKey } = inputs

    // Skip only if THIS exact combination of poster/logo/options was already rendered --
    // checking renderedPreviews by seasonKey alone (the old check) meant a season with
    // ANY prior render, however stale, was skipped forever on every subsequent call,
    // so a settings change (e.g. switching a season to "No Logo") never showed up in
    // the "Rendered Posters" strip until you manually clicked into that season and
    // triggered a real render through the normal (non-background) preview flow.
    const cachedImage = renderedPreviewCache.value[cacheKey]
    if (cachedImage) {
      const existingIndex = renderedPreviews.value.findIndex(p => p.seasonKey === seasonKey)
      if (existingIndex >= 0) {
        renderedPreviews.value[existingIndex]!.imageUrl = cachedImage
      } else {
        renderedPreviews.value.push({ seasonKey, seasonTitle, imageUrl: cachedImage })
      }
      return
    }

    // Render in background
    try {
      const result = await render.preview(
        props.movie,
        seasonBgUrl,
        seasonLogoUrl,
        seasonOptions,
        currentTemplate,
        currentPreset,
        false, // Enable caching for performance
        true   // Skip lastPreview update for background renders
      )

      // Get the image data directly from the result instead of the shared lastPreview
      if (result?.image_base64) {
        const imageUrl = `data:image/jpeg;base64,${result.image_base64}`

        // Cache the result
        renderedPreviewCache.value[cacheKey] = imageUrl

        // Update or add to renderedPreviews using captured seasonKey and seasonTitle
        const existingIndex = renderedPreviews.value.findIndex(p => p.seasonKey === seasonKey)
        if (existingIndex >= 0) {
          renderedPreviews.value[existingIndex]!.imageUrl = imageUrl
        } else {
          renderedPreviews.value.push({
            seasonKey,
            seasonTitle,
            imageUrl: imageUrl
          })
        }
      } else {
        console.warn(`[BACKGROUND RENDER] ${seasonTitle} - No image data returned`)
      }
    } catch (err) {
      console.error(`[BACKGROUND RENDER] ${seasonTitle} - Failed:`, err)
    }
  })

  // Wait for all renders to complete
  await Promise.all(renderPromises)

}


const doSave = async () => {
  if (isApiMode.value) return
  if (!bgUrl.value) {
    notifyError('No image is picked. Pick one under Image, or enter an image address.')
    return
  }

  // Flush the currently-focused season/series' live UI state into settingsCache
  // before reading from it below -- without this, if you're saving the season
  // you're currently looking at, settingsCache still holds whatever it was last
  // synced to (e.g. before you just changed Logo Mode to "None"), not what's
  // actually on screen. Every other switch/save path in this file already does
  // this (see doSend() and the season-navigation handlers) -- this was the one
  // gap, matching the general pattern documented in CLAUDE.md Quirk #13.
  saveCurrentSettings()

  // Get selected seasons or use the movie itself if no seasons
  const selectedSeasonKeys = Array.from(selectedSeasons.value)

  if (selectedSeasonKeys.length === 0) {
    notifyError('No seasons selected')
    return
  }

  // Get library_id from route query or movie object
  const libraryId = route.query.library as string || (props.movie as any).library_id || null

  // Capture template/preset at start to avoid race conditions
  const currentTemplate = selectedTemplate.value
  const currentPreset = selectedPreset.value

  // Get base options but remove season-specific processed values
  const baseOptions = { ...optionsPayload.value }
  delete (baseOptions as any).custom_text
  delete (baseOptions as any).season_text
  delete (baseOptions as any).season_number
  delete (baseOptions as any).season_name

  // Save for each selected season
  for (const seasonKey of selectedSeasonKeys) {
    const season = seasons.value.find(s => s.key === seasonKey)
    if (!season) continue

    // Get poster URL for this specific season
    const cachedPoster = selectedPosterCache.value[seasonKey]
    const seasonPosterUrl = season.thumb || season.poster || posterUrlForRatingKey(seasonKey)
    let seasonBgUrl = cachedPoster || seasonPosterUrl || bgUrl.value

    // No poster picked for this season: same pick as the rendered strip
    if (!cachedPoster) seasonBgUrl = seasonAutoPoster(season) || seasonBgUrl

    // Get cached settings for this season
    const cachedSettings = settingsCache.value[seasonKey]

    // Build season-specific options
    let seasonOptions = { ...baseOptions }

    // Add season_text/season_number for season-specific rendering
    let thisSeasonText = ''
    let thisSeasonNumber = ''
    if (!season.isSeries) {
      thisSeasonText = season.index === 0 ? 'Specials' : `Season ${season.index}`
      thisSeasonNumber = String(season.index)
      seasonOptions.season_text = thisSeasonText
      seasonOptions.season_number = thisSeasonNumber
      seasonOptions.season_name = season.title
      seasonOptions.season_show_tmdb_id = tmdbId.value
    }

    // Apply cached settings if user modified this season. markFieldModified() only ever
    // tracks changes for actual seasons, never the series (see its own isSeason check) --
    // userModifiedFields is deliberately empty for a series key. saveCurrentSettings()
    // caches the series' full live state unconditionally (no preset-field stripping,
    // unlike seasons), so for the series what matters is simply whether cached data
    // exists at all, not whether a specific field was flagged modified -- without this,
    // the series always fell into the "no modifications" branch below regardless of what
    // was actually changed (e.g. Logo Mode), silently deferring to the preset's saved
    // defaults instead of what's on screen.
    const hasUserModifications = season.isSeries ? !!cachedSettings : cachedSettings && (userModifiedFields.value[seasonKey]?.size ?? 0) > 0
    if (hasUserModifications) {
      // Apply all of this season/series's own season-specific customizations, not just a
      // hand-picked subset (see applyCachedPresetFields()'s own comment for why).
      applyCachedPresetFields(seasonOptions, cachedSettings)
    } else {
      // No user modifications - let backend preset season_options handle text overlay
      const fieldsToRemove = [
        'text_overlay_enabled', 'custom_text', 'logo_mode', 'font_size', 'font_family',
        'font_weight', 'text_color', 'text_align', 'text_transform', 'letter_spacing', 'line_height',
        'position_y', 'shadow_enabled', 'shadow_blur', 'shadow_offset_x', 'shadow_offset_y',
        'shadow_color', 'shadow_opacity', 'stroke_enabled', 'stroke_width', 'stroke_color',
        'text_bbox_enabled', ...TEXT_BOX_KEYS
      ]
      seasonOptions = Object.keys(seasonOptions).reduce((acc, key) => {
        if (!fieldsToRemove.includes(key)) {
          (acc as any)[key] = (seasonOptions as any)[key]
        }
        return acc
      }, {} as any)
      // Keep season_text/season_number for backend placeholder replacement
      if (thisSeasonText) {
        seasonOptions.season_text = thisSeasonText
        seasonOptions.season_number = thisSeasonNumber
        seasonOptions.season_name = season.title
        seasonOptions.season_show_tmdb_id = tmdbId.value
      }
    }

    // Get logo for this season
    // If no user modifications, check if preset uses logo_mode=none
    let seasonLogoUrl: string | null = cachedLogo(cachedSettings) || logoUrl.value
    if (!hasUserModifications) {
      // When relying on preset season_options, let the backend decide logo mode
      // Only pass logo URL if user explicitly selected one for this season
      seasonLogoUrl = cachedLogo(cachedSettings) || null
    } else if (cachedSettings?.logoMode === 'none') {
      // User explicitly set this season's Logo Mode to "No Logo". Without this,
      // falling back to logoUrl.value below sends whatever logo the *currently
      // focused* season/series happens to have loaded -- not this season's -- since
      // this save loop never switches the live editing context per season the way
      // doSend()/restoreSettingsForKey() does.
      seasonLogoUrl = null
    }

    // Create a temporary movie object for this season with proper media type. title is
    // always the real show name (props.movie.title), never season.title (a display label
    // like "Season 1") -- the season itself is conveyed separately via seasonIndex below.
    // Using season.title here was why Asset-folder/Flat saves put season posters in a
    // folder/filename literally named "Season 1 (Year)" instead of the show's own name.
    const seasonMovie = { ...props.movie, key: seasonKey, title: props.movie.title, mediaType: 'tv-show' as const }

    // Pass season index (null for series poster)
    const seasonIndex = season.isSeries ? null : season.index

    const res = await render.save(
      seasonMovie,
      seasonBgUrl,
      seasonLogoUrl,
      withBgAdjust(seasonOptions, seasonBgUrl),
      currentTemplate,
      currentPreset,
      libraryId,
      seasonIndex
    )

    if (!res) {
      notifyError(`${season.title}: ${render.error.value || 'Save failed'}`)
    } else if (typeof res.saved_path === 'string') {
      success(`Saved ${season.title} to ${res.saved_path}`)
    } else {
      success(`Saved ${season.title} to disk`)
    }
  }
}

const sendLogo = ref((settings.plex.value as any).sendLogosToPlex ?? false)
const logoSending = ref(false)
// Nothing previously reflected send-in-progress for the poster Send button --
// `loading` (render.loading) only ever gets set by render.preview()/save()/
// send()'s own post() wrapper, never by the raw fetch() calls
// sendPosterToServer()/sendLogoToServer() make for a non-Plex target, so
// during a Jellyfin/Emby send the button gave zero visual feedback at all.
// User-reported directly: "the 'send to server' button doesnt indicate when
// something is being sent." Set around the whole of doSend() below,
// covering both the non-Plex loop and the existing Plex-only season loop.
const posterSending = ref(false)

// Series-level-only multi-server send helpers (Phase 6c) -- direct port of
// EditorPane.vue's identical functions (Quirk #69/#75). Plex still goes
// through render.send() (a genuine server-side re-render); Jellyfin/Emby
// reuse the already-rendered client preview, matching that established
// pattern rather than building a second render pipeline for a non-Plex
// destination.
// One season or the series to send. Omitted = the item on screen.
type SendItem = { bg: string; logo: string | null; options: Record<string, any>; image: string | null; seasonIndex: number | null }

function currentSendItem(): SendItem {
  return {
    bg: bgUrl.value,
    logo: logoUrl.value || null,
    options: withBgAdjust(optionsPayload.value, bgUrl.value),
    image: lastPreview.value || null,
    seasonIndex: currentSeason.value && !currentSeason.value.isSeries ? currentSeason.value.index : null,
  }
}

// Base options for the per-season send items: the screen's options without the
// values that belong to the season on screen (as renderAllSelectedSeasons()).
function sendBaseOptions(): Record<string, any> {
  const base: Record<string, any> = { ...optionsPayload.value }
  delete base.custom_text
  delete base.season_text
  delete base.season_number
  delete base.season_name
  return base
}

// The send item for one selected season/series: the one on screen sends what's
// on screen; any other sends what the "Rendered Posters" strip shows for it
// (its cached render, or a fresh one from the same inputs).
async function sendItemFor(season: Season, base: Record<string, any>, focusedKey: string | undefined, currentLogo: string | null): Promise<SendItem | null> {
  if (season.key === focusedKey) return currentSendItem()
  const inputs = seasonRenderInputs(season, base, currentLogo)
  if (!inputs) return null
  let image = renderedPreviewCache.value[inputs.cacheKey] || null
  if (!image) {
    try {
      const result = await render.preview(props.movie, inputs.bg, inputs.logo, inputs.options, selectedTemplate.value, selectedPreset.value, false, true)
      if (result?.image_base64) {
        image = `data:image/jpeg;base64,${result.image_base64}`
        renderedPreviewCache.value[inputs.cacheKey] = image
      }
    } catch (err) {
      console.error(`[SEND] ${season.title} - render failed:`, err)
    }
  }
  return { bg: inputs.bg, logo: inputs.logo, options: inputs.options, image, seasonIndex: season.isSeries ? null : season.index }
}

// Why the last poster send to a server failed, by "server|item", so a
// multi-server send can say which server refused it and why.
const sendFailReasons: Record<string, string> = {}
function sendFailReason(serverId: string, ratingKey: string): string {
  return sendFailReasons[`${serverId}|${ratingKey}`] || 'failed'
}
async function errorDetail(res: Response): Promise<string> {
  try {
    const d = (await res.json())?.detail
    if (typeof d === 'string' && d) return d
  } catch { /* not JSON */ }
  return `error ${res.status}`
}

async function sendPosterToServer(serverId: string, ratingKey: string, item: SendItem = currentSendItem()): Promise<boolean> {
  const failKey = `${serverId}|${ratingKey}`
  delete sendFailReasons[failKey]
  if (serverId === 'plex-1') {
    if (!item.bg) { sendFailReasons[failKey] = 'no background to render'; return false }
    try {
      const targetMovie = {
        ...props.movie,
        key: ratingKey,
        server_id: 'plex-1',
        library_id: ratingKey === props.movie.key ? props.movie.library_id : undefined,
      }
      // render.send() returns null (it doesn't throw) when the upload fails.
      const r = await render.send(targetMovie, item.bg, item.logo, item.options, Array.from(selectedLabels.value), selectedTemplate.value, selectedPreset.value, false, item.seasonIndex, false)
      if (!r) sendFailReasons[failKey] = (render.error.value || 'failed').replace(/^Send failed: /, '')
      return !!r
    } catch (e) {
      sendFailReasons[failKey] = e instanceof Error ? e.message : 'failed'
      return false
    }
  }
  if (!item.image) { sendFailReasons[failKey] = 'no rendered poster'; return false }
  try {
    // server_id is required for a season item id -- it's never individually
    // cached with its own server_id row (only the series-level item is), so
    // the backend's rating_key -> server_id lookup would otherwise always
    // misresolve it to 'plex-1' and reject the send outright.
    const res = await fetch(`${apiBase}/api/media-server/send-poster`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rating_key: ratingKey, image_data: item.image, is_tv: true, server_id: serverId, notify: false,
        // What the preview was rendered from, for overlay refresh tracking.
        render: {
          template_id: selectedTemplate.value, preset_id: selectedPreset.value,
          background_url: item.bg, logo_url: item.logo,
          options: item.options,
          library_id: props.movie.library_id ?? null, source_server_id: props.movie.server_id || 'plex-1',
          meta_rating_key: props.movie.key, media_type: 'tv',
          season_index: item.seasonIndex,
          title: props.movie.title, year: props.movie.year ?? null, tmdb_id: tmdbId.value,
        },
      })
    })
    if (!res.ok) sendFailReasons[failKey] = await errorDetail(res)
    return res.ok
  } catch {
    sendFailReasons[failKey] = "couldn't reach Simposter"
    return false
  }
}

async function sendLogoToServer(serverId: string, ratingKey: string, logo: string | null = logoUrl.value || null): Promise<boolean> {
  if (!logo) return false
  try {
    const endpoint = serverId === 'plex-1' ? '/api/plex/send-logo' : '/api/media-server/send-logo'
    const body: Record<string, unknown> = serverId === 'plex-1'
      ? { rating_key: ratingKey, logo_url: logo, is_tv: true, notify: false }
      : { rating_key: ratingKey, image_url: logo, is_tv: true, server_id: serverId, notify: false }
    const res = await fetch(`${apiBase}${endpoint}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    return res.ok
  } catch {
    return false
  }
}

// Filters to whichever server_ids the SendToServerModal selection named --
// falls back to every server this specific item actually resolved when the
// intersection is empty (e.g. a season that never resolved a server_id the
// modal's selection, built from the currently-viewed item, happened to
// include), rather than silently sending to nothing for that item.
// One notification for a whole send (every item, every server, poster and/or
// logo) instead of one per upload -- see services/sendNotify.ts.
function sendSummaryNotification(serverIds: Iterable<string>, assets: Set<string>, itemTitles: string[], imageData: string | null) {
  const servers = Array.from(new Set(serverIds))
  const onlySeries = itemTitles.length === 1 && itemTitles[0] === seasons.value.find(s => s.isSeries)?.title
  const title = itemTitles.length && !onlySeries
    ? `${props.movie.title} — ${itemTitles.join(', ')}`
    : props.movie.title
  const sentPoster = assets.has('poster')
  void notifySendSummary({
    ratingKey: props.movie.key,
    serverIds: servers,
    assets: ['poster', 'logo'].filter(a => assets.has(a)),
    templateId: sentPoster ? selectedTemplate.value : '',
    presetId: sentPoster ? selectedPreset.value : '',
    libraryId: props.movie.library_id ?? null,
    title,
    year: props.movie.year ?? null,
    imageData: sentPoster ? imageData : null,
    imageUrl: logoUrl.value || null, // logo-only send: show the logo
  })
}

function resolveSendTargetsFor(servers: LinkedServer[]): LinkedServer[] {
  if (servers.length === 0) return []
  const filtered = servers.filter(s => sendTargetIds.value.has(s.server_id))
  return filtered.length > 0 ? filtered : servers
}

function resolveSendTargets(): LinkedServer[] {
  return resolveSendTargetsFor(linkedServers.value)
}

// Resolves whichever item (series or a specific season) is actually being
// sent to its own linked-server targets -- a season's via
// resolveSeasonLinkedServers() (async, cached per season key), the series'
// via the already-unconditional seriesLinkedServers computed. Needed so the
// non-Plex send loop below (doSend()) can resolve each SELECTED item's own
// servers, not just whichever one happens to be currently focused/viewed.
async function getLinkedServersForItem(season: Season): Promise<LinkedServer[]> {
  if (season.isSeries) return seriesLinkedServers.value
  await resolveSeasonLinkedServers(season.key, season.index)
  const home: LinkedServer = { server_id: props.movie.server_id || 'plex-1', rating_key: season.key }
  return [home, ...(seasonLinkedServersCache.value[season.key] || [])]
}

const doSendLogoOnly = async () => {
  if (isApiMode.value) return
  if (!logoUrl.value) {
    notifyError('No logo selected to send.')
    return
  }
  logoSending.value = true
  try {
    // isNonPlexItem, not showMultiServerSend -- the latter is now purely a
    // "does the picker dropdown make sense to show" display concern
    // (linkedServers.length > 1), and would be false for a non-Plex show
    // with no OTHER linked server, wrongly falling through to the
    // Plex-only /api/plex/send-logo call below for an item that was never
    // on Plex to begin with. sendPosterToServer()/sendLogoToServer() handle
    // a single-target (send-to-its-own-home-server) case just fine.
    if (isNonPlexItem.value) {
      const targets = resolveSendTargets()
      const results = await Promise.all(targets.map(t => sendLogoToServer(t.server_id, t.rating_key)))
      const okCount = results.filter(Boolean).length
      sendSummaryNotification(targets.filter((_, i) => results[i]).map(t => t.server_id), new Set(['logo']), [], null)
      if (okCount === 0) throw new Error('Failed to send logo')
      success(okCount === targets.length ? 'Logo sent!' : `Logo sent to ${okCount}/${targets.length} server(s)`)
      await fetchExistingLogo()
      return
    }
    const res = await fetch(`${apiBase}/api/plex/send-logo`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rating_key: props.movie.key,
        logo_url: logoUrl.value,
        is_tv: true,
        library_id: props.movie.library_id ?? null,
      }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    success('Logo sent to Plex!')
    await fetchExistingLogo()
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Failed to send logo to Plex'
    notifyError(message)
  } finally {
    logoSending.value = false
  }
}

// Only opens the picker modal when there's an actual choice to make
// (linkedServers.length > 1) -- the overwhelming common case, a plain Plex
// item or an unlinked Jellyfin/Emby item, sends immediately with no extra
// click, same as before this redesign.
function onSendClick() {
  if (showMultiServerSend.value) {
    showSendModal.value = true
    return
  }
  doSend()
}
// The servers picked in the "send to" box for this one send. Unlike
// sendTargetIds (which falls back to "all" when nothing matches), a season
// that isn't on any picked server is skipped and reported, never sent
// somewhere the user didn't pick.
const pickedServerIds = ref<Set<string> | null>(null)
function onSendModalConfirm(serverIds: string[]) {
  sendTargetIds.value = new Set(serverIds)
  pickedServerIds.value = new Set(serverIds)
  showSendModal.value = false
  doSend().finally(() => { pickedServerIds.value = null })
}


// ── Overlay only titles ─────────────────────────────────────────────────────
// For an Overlay only show the manual settings don't apply: each poster is the
// server's current one and only the preset's overlays are drawn on it. A season
// follows its show's mode.
const posterMode = ref('full')
type MediuxFirstInfo = {
  status: string; creator?: string; rank?: number; set_title?: string; image_data?: string; reason?: string
  preset_name?: string; overlays?: boolean; kept_by_hand?: boolean; pending?: boolean
  overlay_preset?: { template_id: string; preset_id: string; preset_name: string; source: string; source_text?: string } | null
}
const overlayOnly = computed(() => posterMode.value === 'overlay_only' && !isApiMode.value)
const overlayOnlyMessage = ref('')
// The big empty-preview text in Overlay only mode: the backend's reason when
// it couldn't build a preview (it used to be a small side note while this
// said "Tick an overlay" even with overlays ticked).
const OVERLAY_ONLY_WAITING = "waiting for the other app's poster"
const overlayOnlyEmptyText = computed(() => {
  if (overlayOnlyMessage.value === OVERLAY_ONLY_WAITING) {
    return "Couldn't download the poster from this server, and there's no saved copy to draw on yet. " +
      "Check the server is reachable, then refresh the Current poster."
  }
  if (!options.value.overlayConfigIds.length) return 'Tick an overlay to see it on the current poster'
  if (overlayOnlyMessage.value) return overlayOnlyMessage.value
  return ''
})
// Set by each preview: does Simposter know the poster on the viewed server
// has its overlays (offer "Remove overlays"), and was the preview drawn on that
// overlaid poster (so the overlays would show twice)?
const overlayOnlyHasOverlays = ref(false)
const overlayOnlyOverlaidBase = ref(false)
const overlayOnlyTarget = ref<{ server_id: string; rating_key: string; season_index: number | null } | null>(null)
const removingOverlays = ref(false)
async function removeOverlaysFromPoster() {
  const target = overlayOnlyTarget.value
  if (!target || removingOverlays.value) return
  removingOverlays.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-only/remove-overlays`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(target),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || 'Failed to remove the overlays')
    success(data.removed_from?.length ? `Overlays removed on ${data.removed_from.join(', ')}${data.failed?.length ? ` (not on: ${data.failed.join('; ')})` : ''}` : 'Overlays removed from the poster')
    await new Promise(resolve => setTimeout(resolve, 600))
    await fetchExistingPoster(true)
    await doOverlayOnlyPreview(true)
  } catch (err) {
    notifyError(err instanceof Error ? err.message : 'Failed to remove the overlays')
  } finally {
    removingOverlays.value = false
  }
}
let overlayOnlySeq = 0
function overlayOnlyBody(season: Season | null, useTicks: boolean, extra: Record<string, unknown> = {}) {
  const isSeason = !!season && !season.isSeries
  return {
    server_id: props.movie.server_id || 'plex-1',
    rating_key: isSeason ? season!.key : props.movie.key,
    season_index: isSeason ? season!.index : null,
    is_tv: true,
    library_id: props.movie.library_id != null ? String(props.movie.library_id) : null,
    template_id: selectedTemplate.value,
    preset_id: selectedPreset.value,
    // null = the preset's own series/season lists
    overlay_config_ids: useTicks ? [...options.value.overlayConfigIds] : null,
    overlay_config_ids_below: useTicks ? [...options.value.overlayConfigIdsBelow] : [],
    ...extra,
  }
}
// The preview is drawn on the poster of the server picked with ‹ › in the
// Current column (that server's copy of this season or the series).
function overlayOnlyViewing() {
  const hit = linkedServers.value.find(s => s.server_id === viewingServerId.value)
  return hit ? { server_id: hit.server_id, rating_key: hit.rating_key } : {}
}
async function doOverlayOnlyPreview(refreshBase = false) {
  const seq = ++overlayOnlySeq
  const season = currentSeason.value
  overlayOnlyMessage.value = ''
  render.loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-only/preview`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(overlayOnlyBody(season, true, { ...overlayOnlyViewing(), refresh_base: refreshBase })),
    })
    const data = await res.json().catch(() => ({}))
    if (seq !== overlayOnlySeq || currentSeason.value?.key !== season?.key) return
    if (data.status === 'ok' && data.image_data) {
      previewRequestSeq++ // a design render still in flight must not overwrite this
      render.lastPreview.value = data.image_data
      overlayOnlyHasOverlays.value = !!data.has_overlays
      overlayOnlyOverlaidBase.value = !!data.overlaid_base
      overlayOnlyTarget.value = (() => { const b = overlayOnlyBody(season, true, overlayOnlyViewing()); return { server_id: b.server_id, rating_key: b.rating_key, season_index: b.season_index } })()
      previewDirty.value = false
    } else {
      render.lastPreview.value = ''
      overlayOnlyHasOverlays.value = false
      overlayOnlyOverlaidBase.value = false
      overlayOnlyMessage.value = data.reason || data.detail || 'Could not build the preview.'
    }
  } catch {
    if (seq === overlayOnlySeq) overlayOnlyMessage.value = 'Could not build the preview.'
  } finally {
    if (seq === overlayOnlySeq) render.loading.value = false
  }
}
// Sends every selected poster (series and seasons). The one being viewed uses
// the ticked overlays; the others use the preset's own lists.
async function doOverlayOnlySend() {
  const keys = Array.from(selectedSeasons.value)
  if (!keys.length) { notifyError('No seasons selected'); return }
  const viewingKey = currentSeason.value?.key
  const picked = pickedServerIds.value
  posterSending.value = true
  let sent = 0
  let total = 0
  const errors: string[] = []
  try {
    for (const key of keys) {
      const season = seasons.value.find(s => s.key === key)
      if (!season) continue
      const servers = await getLinkedServersForItem(season)
      const targets = picked ? servers.filter(s => picked.has(s.server_id)) : resolveSendTargetsFor(servers)
      if (!targets.length) continue
      const res = await fetch(`${apiBase}/api/overlay-only/send`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(overlayOnlyBody(season, key === viewingKey, {
          targets: targets.map(t => ({ server_id: t.server_id, rating_key: t.rating_key })),
        })),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) { errors.push(`${season.title}: ${data.detail || 'failed'}`); total += targets.length; continue }
      sent += data.sent || 0
      total += data.total || 0
      for (const r of data.results || []) {
        if (r.status !== 'ok' && r.reason) errors.push(`${season.title}: ${r.reason}`)
      }
    }
    if (!sent) {
      // Name every season that failed, not just the first one.
      const more = errors.length > 1 ? ` (and ${errors.length - 1} more)` : ''
      throw new Error(errors.length ? `Nothing was sent. ${errors[0]}${more}` : 'Failed to send')
    }
    success(sent === total ? 'Overlays applied and sent!' : `Sent ${sent}/${total}`)
    followRefresh.value += 1
    if (errors.length) notifyInfo(errors.slice(0, 3).join(' · '))
    await new Promise(resolve => setTimeout(resolve, 600))
    await fetchExistingPoster()
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Failed to send')
  } finally {
    posterSending.value = false
  }
}
watch([overlayOnly, () => currentSeason.value?.key, viewingServerId], ([on]) => { if (on) doOverlayOnlyPreview() })

// ── MediUX first shows (v1.9.33) ───────────────────────────────────────────
// The preview shows the poster MediUX first sends for the series or the season
// being viewed. "Preview my own render" switches back to the editor render.
const mediuxFirst = computed(() => (posterMode.value === 'mediux' || posterMode.value === 'mediux_overlay') && !isApiMode.value)
const mxOwn = ref(false)
const mxInfo = ref<MediuxFirstInfo | null>(null)
const mxInfoKey = ref('')
const mxBusy = ref(false)
const mxApplying = ref(false)
let mxSeq = 0
const mxPieceKey = computed(() => `${props.movie.key}|${currentSeason.value?.key || 'series'}|${posterMode.value}`)
const mxShowing = computed(() => mediuxFirst.value && !mxOwn.value && mxInfoKey.value === mxPieceKey.value && mxInfo.value?.status === 'mediux')
const mxPieceName = computed(() => {
  const s = currentSeason.value
  if (!s || s.isSeries) return 'the show poster'
  return s.index === 0 ? 'the Specials poster' : `the season ${s.index} poster`
})
function mxTitleBody() {
  return {
    server_id: props.movie.server_id || 'plex-1', library_id: props.movie.library_id != null ? String(props.movie.library_id) : '',
    media_type: 'tv', tmdb_id: props.movie.tmdb_id || null, tvdb_id: props.movie.tvdb_id || null,
  }
}
async function doMediuxFirstPreview(): Promise<string> {
  const seq = ++mxSeq
  const pieceKey = mxPieceKey.value
  const season = currentSeason.value
  mxBusy.value = true
  render.loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/mediux-first/preview`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...mxTitleBody(), rating_key: String(season && !season.isSeries ? season.key : props.movie.key),
        season_index: season && !season.isSeries ? season.index : null, mode: posterMode.value }),
    })
    const data: MediuxFirstInfo = await res.json().catch(() => ({ status: 'error', reason: 'Could not read the answer.' }))
    if (seq !== mxSeq || pieceKey !== mxPieceKey.value) return 'stale'
    mxInfo.value = data
    mxInfoKey.value = pieceKey
    if (data.status === 'mediux' && data.image_data) {
      previewRequestSeq++ // a design render still in flight must not overwrite this
      render.lastPreview.value = data.image_data
      previewDirty.value = false
    }
    return data.status
  } catch {
    if (seq === mxSeq) { mxInfo.value = { status: 'error', reason: 'Could not reach Simposter.' }; mxInfoKey.value = pieceKey }
    return 'error'
  } finally {
    if (seq === mxSeq) { mxBusy.value = false; render.loading.value = false }
  }
}
const mxChoosing = ref(false)
async function mxUseEditorOverlays() {
  mxChoosing.value = true
  try {
    const res = await fetch(`${apiBase}/api/mediux-first/overlay-preset`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...mxTitleBody(), template_id: selectedTemplate.value, preset_id: selectedPreset.value }),
    })
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Could not save the overlays')
    success(`MediUX now draws the ${selectedPreset.value} overlays`)
    mxInfo.value = null
    render.lastPreview.value = ''
    doPreview()
    setTimeout(() => { refreshCurrentPoster() }, 10000)
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Could not save the overlays')
  } finally {
    mxChoosing.value = false
  }
}
function mxUseOwn(own: boolean) {
  mxOwn.value = own
  render.lastPreview.value = ''
  doPreview()
}
async function mxApply() {
  mxApplying.value = true
  try {
    const res = await fetch(`${apiBase}/api/mediux-first/apply`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(mxTitleBody()),
    })
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Could not apply MediUX')
    if (mxInfo.value) mxInfo.value = { ...mxInfo.value, pending: false }
    success('Sending the MediUX posters now')
    setTimeout(() => { refreshCurrentPoster(); followRefresh.value += 1 }, 8000)
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Could not apply MediUX')
  } finally {
    mxApplying.value = false
  }
}
watch(() => props.movie.key, () => { mxOwn.value = false })
watch([mediuxFirst, mxPieceKey], ([on], old) => {
  if (on && !mxOwn.value) { render.lastPreview.value = ''; doPreview() }
  else if (!on && old && old[0]) { mxOwn.value = false; render.lastPreview.value = ''; doPreview() }
})
function refreshCurrentPoster() {
  fetchExistingPoster(true)
  if (overlayOnly.value) doOverlayOnlyPreview(true)
}

const doSend = async () => {
  if (overlayOnly.value) return doOverlayOnlySend()
  if (isApiMode.value) return
  if (!bgUrl.value) {
    notifyError('No image is picked. Pick one under Image, or enter an image address.')
    return
  }

  // Every selected season/series on a non-Plex-sourced show needs the
  // multi-server send path, no matter how many are selected -- the
  // Plex-only season loop below always calls render.send(), which
  // unconditionally POSTs to /api/plex/send and would fail for every item
  // here, since isNonPlexItem is a show-level property (every season lives
  // on the same server as its show; there's no per-season Plex/non-Plex
  // split to make). This used to only run when showMultiServerSend was true
  // (exactly one item selected AND currently viewed), which is why sending
  // series+season together was blocked outright -- reported directly:
  // "for some reason i cant send when both season/series is selected."
  // Fixed by looping here instead of gating on a single-selection check:
  // each item resolves its OWN linked-server targets via
  // getLinkedServersForItem() (a season's via resolveSeasonLinkedServers(),
  // the series' via the unconditional seriesLinkedServers), so the loop
  // itself needs no further per-item branching.
  //
  // A Plex show with a linked copy elsewhere (other_servers) takes this
  // path too, or the servers picked in the "send to" box are ignored and only
  // Plex gets the poster (v1.8.18 fix: gating on isNonPlexItem alone dropped
  // Plex-sourced shows). sendPosterToServer('plex-1', ...) still renders and
  // sends through /api/plex/send, with the season number.
  if (isNonPlexItem.value || (props.movie.other_servers || []).length > 0) {
    const selectedSeasonKeys = Array.from(selectedSeasons.value)
    if (selectedSeasonKeys.length === 0) {
      notifyError('No seasons selected')
      return
    }
    posterSending.value = true
    const succeeded: string[] = []
    const failed: string[] = []
    const notOnServer: string[] = []  // picked a server that doesn't have this season

    // Each item is sent from its own inputs (sendItemFor()); the editor stays
    // on the item on screen.
    saveCurrentSettings()
    const sendBase = sendBaseOptions()
    const focusedKey = currentSeason.value?.key
    const currentLogo = logoUrl.value || null

    try {
      // Context-switching (fetchImagesForCurrentSeason/restoreSettingsForKey)
      // has to stay sequential -- it mutates the shared bgUrl/optionsPayload/
      // logoUrl/lastPreview refs every item's send reads from, so two items
      // switching at once would corrupt each other (the exact class of bug
      // this file's own doSend() already fixed once, see the comment above).
      // But the actual network round trips (render+upload for Plex, upload
      // for Jellyfin/Emby) don't need to wait on each other AT ALL once an
      // item's values are captured -- and previously they did, because each
      // item's sendPosterToServer()/sendLogoToServer() calls were awaited
      // before the loop moved on to the next item's context switch. That
      // made a 2-item send take roughly the SUM of each item's send time
      // (~6s + ~14s = ~20s in a real user-reported log) instead of close to
      // the slower item's own time alone. User-reported: "i feel like it
      // takes a long time to render/send."
      //
      // Fix: still switch context one item at a time, but INVOKE (not
      // await) each item's poster/logo send calls the moment its context is
      // ready, then immediately move on to the next item's context switch.
      // This is safe specifically because sendPosterToServer()/
      // sendLogoToServer() both read every live ref they need (bgUrl,
      // logoUrl, optionsPayload, etc.) SYNCHRONOUSLY at the moment they're
      // called -- before their own first `await` -- so calling them here,
      // synchronously, right after this item's context switch and before
      // the next one's, captures this item's values correctly regardless of
      // when the resulting promise actually settles. Every item's pending
      // work is collected into `pendingSends` and awaited together at the
      // very end, so the actual render/upload time for a multi-item send is
      // now bounded by the single slowest item, not their sum -- pure I/O
      // concurrency, nothing about what gets rendered or how it's encoded
      // changes (see CLAUDE.md Quirk #17's established boundary for this
      // class of fix).
      // refused: "Plex: reason" for each server that didn't take the poster.
      const pendingSends: Promise<{ title: string; ok: boolean; refused: string[] }>[] = []
      const notifyServers = new Set<string>()
      const notifyAssets = new Set<string>()
      let notifyImage: string | null = null
      // The show's own copies that got the series poster, to refresh their grid thumbnails.
      const sentSeries: { server_id: string; rating_key: string }[] = []

      for (const seasonKey of selectedSeasonKeys) {
        const season = seasons.value.find(s => s.key === seasonKey)
        if (!season) continue
        try {
          const item = await sendItemFor(season, sendBase, focusedKey, currentLogo)
          if (!item) {
            failed.push(season.title)
            continue
          }

          const itemLinkedServers = await getLinkedServersForItem(season)
          const picked = pickedServerIds.value
          const targets = picked
            ? itemLinkedServers.filter(s => picked.has(s.server_id))
            : resolveSendTargetsFor(itemLinkedServers)
          if (picked) {
            const have = new Set(itemLinkedServers.map(s => s.server_id))
            const absent = Array.from(picked).filter(id => !have.has(id)).map(serverTypeLabel)
            if (absent.length) notOnServer.push(`${season.title} (not on ${absent.join(', ')})`)
          }
          if (targets.length === 0) {
            if (!picked) failed.push(season.title)
            continue
          }

          // Both of these .map() calls invoke sendPosterToServer()/
          // sendLogoToServer() immediately (synchronously) -- this is the
          // capture point for this item's bgUrl/logoUrl/optionsPayload/
          // lastPreview, happening before the loop's next iteration can
          // switch context again.
          const posterPromises = targets.map(t => sendPosterToServer(t.server_id, t.rating_key, item))
          const logoPromises = (sendLogo.value && item.logo) ? targets.map(t => sendLogoToServer(t.server_id, t.rating_key, item.logo)) : []
          const seasonTitle = season.title
          const itemImage = item.image
          const isSeriesItem = !!season.isSeries
          pendingSends.push((async () => {
            try {
              const results = await Promise.all(posterPromises)
              if (isSeriesItem) targets.forEach((t, i) => { if (results[i]) sentSeries.push(t) })
              const okCount = results.filter(Boolean).length
              const logoResults = logoPromises.length > 0 ? await Promise.all(logoPromises) : []
              targets.forEach((t, i) => {
                if (results[i]) { notifyServers.add(t.server_id); notifyAssets.add('poster'); notifyImage = notifyImage || itemImage }
                if (logoResults[i]) { notifyServers.add(t.server_id); notifyAssets.add('logo') }
              })
              const refused = targets
                .filter((_, i) => !results[i])
                .map(t => `${serverTypeLabel(t.server_id)}: ${sendFailReason(t.server_id, t.rating_key)}`)
              return { title: seasonTitle, ok: okCount > 0, refused }
            } catch (err) {
              console.error(`[SEND] ${seasonTitle} - Failed:`, err)
              return { title: seasonTitle, ok: false, refused: [] }
            }
          })())
        } catch (err) {
          failed.push(season.title)
          console.error(`[SEND] ${season.title} - Failed:`, err)
        }
      }

      const settled = await Promise.all(pendingSends)
      // A poster one server refused is not a success, even if another took it.
      const partly: string[] = []
      for (const r of settled) {
        const why = r.refused.length ? ` (${r.refused.join('; ')})` : ''
        if (r.ok && !r.refused.length) succeeded.push(r.title)
        else if (r.ok) partly.push(`${r.title}${why}`)
        else failed.push(`${r.title}${why}`)
      }
      sendSummaryNotification(notifyServers, notifyAssets, succeeded.concat(settled.filter(r => r.ok && r.refused.length).map(r => r.title)), notifyImage)

      if (succeeded.length > 0) {
        success(`Sent ${succeeded.length} poster(s) to every server: ${succeeded.join(', ')}`)
      }
      if (succeeded.length > 0 || partly.length > 0) followRefresh.value += 1
      if (partly.length > 0) notifyError(`Not sent everywhere: ${partly.join(', ')}`)
      if (failed.length > 0) notifyError(`Failed to send ${failed.length} poster(s): ${failed.join(', ')}`)
      if (notOnServer.length > 0) notifyError(`Skipped where the server doesn't have it (scan that library?): ${notOnServer.join('; ')}`)
      await new Promise(resolve => setTimeout(resolve, 600))
      await fetchExistingPoster()
      await refreshSentThumbnails(sentSeries)
      await fetchExistingLogo()
      await fetchLabels()
    } finally {
      posterSending.value = false
    }
    return
  }

  // Get selected seasons or use the movie itself if no seasons
  const selectedSeasonKeys = Array.from(selectedSeasons.value)

  if (selectedSeasonKeys.length === 0) {
    notifyError('No seasons selected')
    return
  }

  posterSending.value = true
  const succeeded: string[] = []
  const failed: string[] = []

  try {
    // Save the current target settings before iterating
    saveCurrentSettings()
    const sendBase = sendBaseOptions()
    const focusedKey = currentSeason.value?.key
    const currentLogo = logoUrl.value || null

    let plexNotifyImage: string | null = null
    // Send for each selected season
    for (const seasonKey of selectedSeasonKeys) {
      const season = seasons.value.find(s => s.key === seasonKey)
      if (!season) continue

      try {
        // This season's own poster, logo and options (what the strip shows).
        const item = await sendItemFor(season, sendBase, focusedKey, currentLogo)
        if (!item || !item.bg) throw new Error('No poster for this season')

        // Create a temporary movie object for this season. title is always the real show
        // name -- see the identical fix/comment in doSave()'s equivalent line.
        const seasonMovie = { ...props.movie, key: seasonKey, title: props.movie.title }
        const sent = await render.send(seasonMovie, item.bg, item.logo, item.options, Array.from(selectedLabels.value), selectedTemplate.value, selectedPreset.value, sendLogo.value, item.seasonIndex, false)
        if (!sent) throw new Error(render.error.value || 'Send failed')

        succeeded.push(season.title)
        plexNotifyImage = plexNotifyImage || item.image
      } catch (err) {
        failed.push(season.title)
        console.error(`[SEND TO PLEX] ${season.title} - Failed:`, err)
      }
    }

    if (succeeded.length > 0) {
      sendSummaryNotification(['plex-1'], new Set(sendLogo.value && logoUrl.value ? ['poster', 'logo'] : ['poster']), succeeded, plexNotifyImage)
    }

    // Show results
    if (succeeded.length > 0) {
      const seasonList = succeeded.join(', ')
      success(`Successfully sent ${succeeded.length} poster(s): ${seasonList}`)
      followRefresh.value += 1
    }
    if (failed.length > 0) {
      const seasonList = failed.join(', ')
      notifyError(`Failed to send ${failed.length} poster(s): ${seasonList}`)
    }

    // Wait 600ms for Plex to process, then refresh poster and labels. The backend's
    // /api/plex/send already force-refreshes its own poster cache as part of each send
    // itself, so this doesn't need force_refresh=true again — that would just trigger
    // a second, redundant Plex round-trip for a cache entry that's already fresh.
    await new Promise(resolve => setTimeout(resolve, 600))
    await fetchExistingPoster()
    await fetchExistingLogo()
    await fetchLabels()
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Failed to send posters to Plex'
    notifyError(message)
    console.error('[SEND TO PLEX] Fatal error:', err)
  } finally {
    posterSending.value = false
  }
}

const showRetryQueueModal = ref(false)
// Show-level only, matching the retry queue's existing scope (one row per show
// rating_key, not per season) -- always queues props.movie.key, never a season key.
const retryQueueLibraryId = computed(() => (route.query.library as string) || (props.movie as any).library_id || null)

const onRetryQueued = () => {
  showRetryQueueModal.value = false
  success('Queued — will retry automatically once a textless poster is found.')
}

// API mode's one primary action: store the current preview as the Poster API image
// for the FOCUSED poster (series, or one season). Quirk #13: lastPreview can still
// hold another season's render right after a season switch, so only pin when the
// shown image is one this file attributed to the focused season's own key.
const lastPreviewIsFocused = computed(() => {
  const season = currentSeason.value
  const image = lastPreview.value
  if (!season || !image) return false
  if (renderedPreviews.value.some(p => p.seasonKey === season.key && p.imageUrl === image)) return true
  const prefix = `${season.key}_`
  return Object.entries(renderedPreviewCache.value).some(([k, v]) => v === image && k.startsWith(prefix))
})
const pinning = ref(false)
const canPin = computed(() => !!tmdbId.value && lastPreviewIsFocused.value)
const pinToPosterApi = async () => {
  if (!isApiMode.value || pinning.value || !canPin.value) return
  // Capture identity before the await.
  const season = currentSeason.value
  const image = lastPreview.value
  const capturedTmdbId = tmdbId.value
  if (!season || !image || !capturedTmdbId) return
  const body: Record<string, unknown> = { type: 'tv', tmdb_id: capturedTmdbId, title: props.movie.title, image_data: image }
  if (!season.isSeries) body.season = season.index
  pinning.value = true
  try {
    const res = await fetch(`${apiBase}/api/poster-api/pin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!res.ok) {
      const text = await res.text().catch(() => '')
      throw new Error(`Pin failed (${res.status})${text ? `: ${text}` : ''}`)
    }
    success(season.isSeries ? 'Series poster pinned to Poster API' : `${season.title} pinned to Poster API`)
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Pin failed')
  } finally {
    pinning.value = false
  }
}

// Fetch TV show seasons
async function fetchSeasons() {
  if (!props.movie?.key) return
  const forKey = props.movie.key

  if (isApiMode.value) {
    // No media-server season list: seasons come from TMDb. Synthetic, never-sent keys.
    const seriesEntry = buildSeriesEntry()
    seasons.value = [seriesEntry]
    selectedSeasons.value = new Set([seriesEntry.key])
    currentSeasonIndex.value = 0
    try {
      const res = await fetch(`${apiBase}/api/tmdb/tv/${Number(props.movie.tmdb_id)}/seasons`)
      if (!res.ok) throw new Error('Failed to fetch seasons')
      const data: { index: number; name?: string; poster_path?: string | null }[] = await res.json()
      if (props.movie.key !== forKey) return
      const mapped: Season[] = (Array.isArray(data) ? data : []).map(s => ({
        key: `${props.movie.key}-s${s.index}`,
        title: s.name || `Season ${s.index}`,
        index: s.index,
        thumb: s.poster_path ? `https://image.tmdb.org/t/p/original${s.poster_path}` : undefined,
      }))
      seasons.value = [seriesEntry, ...mapped]
    } catch (err) {
      console.error('Failed to fetch seasons:', err)
      notifyError('Failed to load TV show seasons')
    }
    syncRenderedPlaceholders()
    return
  }

  const cached = seasonsCache.value[props.movie.key]
  if (cached && cached.length) {
    const seriesEntry = buildSeriesEntry()
    seasons.value = [seriesEntry, ...cached]
    // Only select the series poster by default
    selectedSeasons.value = new Set([seriesEntry.key])
    currentSeasonIndex.value = 0
    syncRenderedPlaceholders()
    return
  }

  try {
    const response = await fetch(`${apiBase}/api/tv-show/${props.movie.key}/seasons`)
    if (!response.ok) throw new Error('Failed to fetch seasons')
    const data = await response.json()
    if (props.movie.key !== forKey) return

    // Convert Plex thumb URLs to full URLs and prepend a series-level entry
    const mappedSeasons = (data.seasons || []).map((s: Season) => ({
      ...s,
      thumb: posterUrlForRatingKey(s.key) || toPlexPosterUrl(s.poster || s.thumb)
    }))

    const seriesEntry = buildSeriesEntry()
    seasons.value = [seriesEntry, ...mappedSeasons]

    // Cache for subsequent opens
    seasonsCache.value[props.movie.key] = mappedSeasons
    saveSeasonsCache()

    // Only select the series poster by default
    selectedSeasons.value = new Set([seriesEntry.key])
    currentSeasonIndex.value = 0
    syncRenderedPlaceholders()
  } catch (err) {
    console.error('Failed to fetch seasons:', err)
    notifyError('Failed to load TV show seasons')
  }
}

// Toggle season selection
// Toggle selection only (for checkboxes) - doesn't change focus/preview
function toggleSelectionOnly(seasonKey: string) {
  const wasSelected = selectedSeasons.value.has(seasonKey)
  const newSelection = new Set(selectedSeasons.value)

  if (wasSelected) {
    newSelection.delete(seasonKey)
    // Ensure at least one item is always selected
    if (newSelection.size === 0) {
      const seriesKey = seasons.value.find(s => s.isSeries)?.key || props.movie.key
      newSelection.add(seriesKey)
    }
  } else {
    // If adding a non-series season while only the series is auto-selected (default),
    // drop the series so the user gets exactly the seasons they pick
    const clickedSeason = seasons.value.find(s => s.key === seasonKey)
    if (!clickedSeason?.isSeries) {
      const seriesKey = seasons.value.find(s => s.isSeries)?.key || props.movie.key
      if (newSelection.size === 1 && newSelection.has(seriesKey)) {
        newSelection.delete(seriesKey)
      }
    }
    newSelection.add(seasonKey)
  }

  selectedSeasons.value = newSelection
  // Trigger background render for newly selected/deselected items
  renderAllSelectedSeasons()
}

async function focusSeason(seasonKey: string) {
  const season = seasons.value.find(s => s.key === seasonKey)
  if (!season) return

  const wasSelected = selectedSeasons.value.has(seasonKey)
  const isCurrentlyFocused = currentSeason.value?.key === seasonKey

  // Clicking the season you're already viewing is a no-op — it used to silently
  // deselect it, which was confusing (re-clicking the focused row felt like it should
  // just re-confirm focus, not drop it from the batch). Deselecting a focused season is
  // now only possible via its checkbox (toggleSelectionOnly), which keeps that as an
  // explicit, separate action from focus-switching.
  if (wasSelected && isCurrentlyFocused) {
    return
  }

  // Persist current target settings before switching to avoid bleed-over
  saveCurrentSettings()

  // If it's selected but not focused, just switch to it. If it's not selected, add it
  // and switch to it.
  const newSelection = new Set(selectedSeasons.value)

  if (wasSelected && !isCurrentlyFocused) {
    // Season already selected, just switch focus to it (use cached render if available)
    const selected = Array.from(newSelection)
    const idx = selected.findIndex(k => k === seasonKey)
    currentSeasonIndex.value = idx >= 0 ? idx : 0
    await nextTick()
    await fetchImagesForCurrentSeason()
    restoreSettingsForCurrent()
    await fetchExistingPoster()

    // Check if we already have a rendered preview for this season
    const existingIndex = renderedPreviews.value.findIndex(p => p.seasonKey === seasonKey)
    if (existingIndex >= 0) {
      const existingPreview = renderedPreviews.value[existingIndex]
      if (existingPreview?.imageUrl) {
        // Use the cached preview, and keep the rendered-posters strip's highlight in sync
        // with what's actually being displayed — this was previously left pointing at
        // whichever season was rendered last, not the one now in focus.
        lastPreview.value = existingPreview.imageUrl
        activePreviewIndex.value = existingIndex
      }
    }
  } else {
    // Add new season and switch to it
    // If adding a non-series season while only the series is auto-selected (default),
    // drop the series so the user gets exactly the seasons they pick
    if (!season.isSeries) {
      const seriesKey = seasons.value.find(s => s.isSeries)?.key || props.movie.key
      if (newSelection.size === 1 && newSelection.has(seriesKey)) {
        newSelection.delete(seriesKey)
      }
    }
    newSelection.add(seasonKey)
    selectedSeasons.value = newSelection
    
    const selected = Array.from(newSelection)
    const idx = selected.findIndex(k => k === seasonKey)
    currentSeasonIndex.value = idx >= 0 ? idx : 0
    await nextTick()
    await fetchImagesForCurrentSeason()
    restoreSettingsForCurrent()
    await fetchExistingPoster()
    syncRenderedPlaceholders()
    await doPreview()
  }
}

// Select all seasons
async function selectAllSeasons() {
  // Select all seasons
  const allKeys = seasons.value.map(s => s.key)
  selectedSeasons.value = new Set(allKeys)
  currentSeasonIndex.value = 0
  syncRenderedPlaceholders()

  // Fetch images and restore settings for the first season
  await nextTick()
  await fetchImagesForCurrentSeason()
  restoreSettingsForCurrent()
  await fetchExistingPoster()

  // Trigger preview (skip background render since we'll do it after fetching assets)
  try {
    await doPreview(true)
  } catch (err) {
    console.error('[SELECT ALL] doPreview() error:', err)
  }

  // Fetch assets for all seasons first, then trigger background rendering
  await fetchAssetsForAllSeasons()

  await renderAllSelectedSeasons()
}

// Deselect all seasons
async function deselectAllSeasons() {
  const seriesKey = seasons.value.find(s => s.isSeries)?.key || props.movie.key
  selectedSeasons.value = new Set([seriesKey])
  currentSeasonIndex.value = 0
  syncRenderedPlaceholders()

  // Fetch images and restore settings for the series
  await nextTick()
  await fetchImagesForCurrentSeason()
  restoreSettingsForCurrent()
  await fetchExistingPoster()

  // Trigger preview
  await doPreview()
}

// Keep the series entry poster updated when the Plex poster refreshes
watch(seriesPosterUrl, (url) => {
  const idx = seasons.value.findIndex(s => s.isSeries)
  if (idx === -1) return
  seasons.value = seasons.value.map((s, i) =>
    i === idx ? { ...s, thumb: url || s.thumb } : s
  )
})

// Cycle to next season in preview
function nextSeason() {
  const selectedCount = selectedSeasons.value.size
  if (selectedCount === 0) return
  // Flush the outgoing target's edits before switching — currentTargetKey still points at it
  // here, before currentSeasonIndex changes below (see saveCurrentSettings()).
  saveCurrentSettings()
  currentSeasonIndex.value = (currentSeasonIndex.value + 1) % selectedCount
}

// Cycle to previous season in preview
function prevSeason() {
  const selectedCount = selectedSeasons.value.size
  if (selectedCount === 0) return
  saveCurrentSettings()
  currentSeasonIndex.value = currentSeasonIndex.value === 0 ? selectedCount - 1 : currentSeasonIndex.value - 1
}

// Load overlay configs for the selector
const loadOverlayConfigs = async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs`)
    if (res.ok) {
      const data = await res.json()
      // v1.9.128: title card overlays aren't for posters (one already picked stays listed).
      const picked = new Set<string>([...(options.value.overlayConfigIds || []), ...((options.value as any).overlayConfigIdsBelow || [])])
      overlayConfigs.value = (data.configs || [])
        .filter((c: any) => (c.shape !== 'card' && c.shape !== 'thumb') || picked.has(c.id))
        .map((c: any) => ({ id: c.id, name: c.name }))
    }
  } catch (e) {
    console.warn('Failed to load overlay configs:', e)
  }
}

const toggleOverlayConfig = (configId: string) => {
  const idx = options.value.overlayConfigIds.indexOf(configId)
  if (idx >= 0) {
    options.value.overlayConfigIds.splice(idx, 1)
    const belowIdx = options.value.overlayConfigIdsBelow.indexOf(configId)
    if (belowIdx >= 0) options.value.overlayConfigIdsBelow.splice(belowIdx, 1)
  } else {
    options.value.overlayConfigIds.push(configId)
  }
}

const toggleOverlayConfigBelow = (configId: string) => {
  const idx = options.value.overlayConfigIdsBelow.indexOf(configId)
  if (idx >= 0) {
    options.value.overlayConfigIdsBelow.splice(idx, 1)
  } else {
    options.value.overlayConfigIdsBelow.push(configId)
  }
}

// Load saved state on mount
onMounted(async () => {
  await loadGlobalFallbackSettings()
  loadEditorState()
  loadSeasonsCache()
  fetchSeasons()
  loadOverlayConfigs()
  fetch(`${apiBase}/api/fonts`)
    .then(r => r.ok ? r.json() : null)
    .then(d => { if (d?.fonts) availableFonts.value = d.fonts })
    .catch(() => {})
})

// Watch for state changes and save
watch([
  options,
  selectedTemplate,
  selectedPreset,
  posterFilter,
  logoPreference,
  logoMode,
  logoHex,
  showTmdbPosters,
  showFanartPosters,
  showMediuxPosters,
  showTmdbLogos,
  showFanartLogos,
  showTvdbLogos,
  showClearArt,
  textOverlayEnabled,
  customText,
  fontFamily,
  fontSize,
  fontWeight,
  textColor,
  textAlign,
  textTransform,
  letterSpacing,
  lineHeight,
  positionY,
  shadowEnabled,
  shadowBlur,
  shadowOffsetX,
  shadowOffsetY,
  shadowColor,
  shadowOpacity,
  strokeEnabled,
  strokeWidth,
  strokeColor,
  textBboxEnabled,
  textBox
], () => {
  saveEditorState()
}, { deep: true })

watch(
  () => props.movie.key,
  async (key) => {
    // Another show: drop the last one's artwork, seasons and drawn posters now,
    // or the first previews of this show are drawn with them while its own loads.
    showLoading = true
    clearAssets()
    tmdbId.value = null
    existingPoster.value = null
    renderedPreviews.value = []
    const own = buildSeriesEntry()
    seasons.value = [own]
    selectedSeasons.value = new Set([own.key])
    currentSeasonIndex.value = 0
    // Seasons first (the current poster depends on them); the rest don't depend
    // on each other, so they load at the same time.
    await fetchSeasons()
    if (props.movie.key !== key) return
    await Promise.all([
      (async () => {
        await fetchTmdbAssets()
        await fetchImagesForCurrentSeason()
        if (props.movie.key !== key) return
        showLoading = false
        doPreview()
      })(),
      fetchLabels(),
      fetchExistingPoster(),
      fetchExistingLogo(),
      usePlanDesign().then(() => presetService.load()),
    ])
    if (props.movie.key !== key) return
    ensurePosterSelected() // Ensure series poster is selected after existing poster loads
    applyPresetOptions(selectedPreset.value)
  },
  { immediate: true }
)

watch(posterFilter, () => {
  applyPosterFilter()
})

watch(logoPreference, () => {
  if (restoringLogo) { restoringLogo = false; return }
  applyLogoPreference()
})

type PresetApplyOptions = {
  // Force applying season overrides even if we already have cached season edits
  forceSeasonOverrides?: boolean
}

const applyPresetOptions = (id: string, opts: PresetApplyOptions = {}) => {
  const p = presets.value.find((x) => x.id === id)
  if (!p) return

  // Use selectedPosterType to determine which options to load. season_options may be a
  // sparse diff (only the fields that differ from p.options) rather than a full copy, so it
  // must be merged on top of p.options here — reading it wholesale would silently fall back
  // to this function's own hardcoded JS defaults (below) for any field missing from the diff,
  // rather than inheriting the series' actual value.
  const isSeason = selectedPosterType.value === 'season'
  const hasSeasonOverrides = isSeason && (p as any).season_options && Object.keys((p as any).season_options).length > 0
  const baseOptions = hasSeasonOverrides ? { ...p.options, ...(p as any).season_options } : p.options
  if (!baseOptions) return

  const o = baseOptions
  const currentKey = currentTargetKey.value
  const cached = settingsCache.value[currentKey]

  // Reset text overlay defaults before applying preset values
  textOverlayEnabled.value = false
  customText.value = ''
  fontFamily.value = 'Arial'
  fontSize.value = 120
  fontWeight.value = '700'
  textColor.value = '#ffffff'
  textAlign.value = 'center'
  textTransform.value = 'uppercase'
  letterSpacing.value = 2
  lineHeight.value = 120
  positionY.value = 75
  shadowEnabled.value = false
  shadowBlur.value = 10
  shadowOffsetX.value = 0
  shadowOffsetY.value = 4
  shadowColor.value = '#000000'
  shadowOpacity.value = 80
  strokeEnabled.value = false
  strokeWidth.value = 4
  strokeColor.value = '#000000'
  textBboxEnabled.value = true
  textBox.value = defaultTextBox()

  options.value.posterZoom = Math.round((Number(o.poster_zoom) || 1) * 100)
  options.value.posterShiftY = Math.round((Number(o.poster_shift_y) || 0) * 100)
  options.value.matteHeight = Math.round((Number(o.matte_height_ratio) || 0) * 100)
  options.value.fadeHeight = Math.round((Number(o.fade_height_ratio) || 0) * 100)
  options.value.topMatteHeight = Math.round((Number(o.top_matte_height_ratio) || 0) * 100)
  options.value.topFadeHeight = Math.round((Number(o.top_fade_height_ratio) || 0) * 100)
  options.value.vignette = Math.round((Number(o.vignette_strength) || 0) * 100)
  options.value.grain = Math.round((Number(o.grain_amount) || 0) * 100)
  options.value.logoScale = Math.round((Number(o.logo_scale) || 0.5) * 100)
  options.value.logoOffset = Math.round((Number(o.logo_offset) || 0.75) * 100)
  if (o.uniform_logo_max_w) options.value.uniformLogoMaxW = Number(o.uniform_logo_max_w)
  if (o.uniform_logo_max_h) options.value.uniformLogoMaxH = Number(o.uniform_logo_max_h)
  if (typeof o.uniform_logo_offset_x === 'number') options.value.uniformLogoOffsetX = Math.round(o.uniform_logo_offset_x * 100)
  if (typeof o.uniform_logo_offset_y === 'number') options.value.uniformLogoOffsetY = Math.round(o.uniform_logo_offset_y * 100)
  if (typeof o.uniform_logo_h_align === 'string') options.value.uniformLogoHAlign = o.uniform_logo_h_align as 'left' | 'center' | 'right'
  if (typeof o.uniform_logo_v_align === 'string') options.value.uniformLogoVAlign = o.uniform_logo_v_align as 'top' | 'center' | 'bottom'
  options.value.uniformLogoShadowEnabled = !!o.uniform_logo_shadow_enabled
  if (typeof o.uniform_logo_shadow_opacity === 'number') options.value.uniformLogoShadowOpacity = o.uniform_logo_shadow_opacity
  if (typeof o.uniform_logo_shadow_angle === 'number') options.value.uniformLogoShadowAngle = o.uniform_logo_shadow_angle
  if (typeof o.uniform_logo_shadow_distance === 'number') options.value.uniformLogoShadowDistance = o.uniform_logo_shadow_distance
  if (typeof o.uniform_logo_shadow_size === 'number') options.value.uniformLogoShadowSize = o.uniform_logo_shadow_size
  if (o.uniform_logo_shadow_color) options.value.uniformLogoShadowColor = String(o.uniform_logo_shadow_color)
  applyLookFromPreset(o as Record<string, unknown>, options.value)
  options.value.borderEnabled = !!o.border_enabled
  options.value.borderThickness = Number(o.border_px) || 0
  if (o.border_color) options.value.borderColor = String(o.border_color)
  if (o.overlay_file) options.value.overlayFile = String(o.overlay_file)
  if (typeof o.overlay_opacity === 'number') options.value.overlayOpacity = Math.round(o.overlay_opacity * 100)
  if (o.overlay_mode) options.value.overlayMode = String(o.overlay_mode)
  // Always from the preset (none = none), and copies, so ticking a box doesn't
  // edit the loaded preset's own list. A season gets the preset's season list
  // (its own override, else the series list; presets have had season overlay
  // lists since v1.8.31). Ticks changed on a season or the series are kept in
  // settingsCache and restored by applySettings() when switching back.
  options.value.overlayConfigIds = Array.isArray(o.overlay_config_ids) ? [...o.overlay_config_ids] : []
  options.value.overlayConfigIdsBelow = Array.isArray(o.overlay_config_ids_below) ? [...o.overlay_config_ids_below] : []
  if (typeof o.poster_filter === 'string' && ['all', 'textless', 'text'].includes(o.poster_filter)) {
    posterFilter.value = o.poster_filter as 'all' | 'textless' | 'text'
  }
  if (typeof o.logo_preference === 'string' && ['first', 'white', 'color'].includes(o.logo_preference)) {
    logoPreference.value = o.logo_preference as 'first' | 'white' | 'color'
  }
  logoMode.value = normalizeLogoMode(o.logo_mode)
  if (typeof o.logo_hex === 'string') {
    logoHex.value = o.logo_hex
  }

  // Load text overlay settings (enable/disable + attributes)
  textOverlayEnabled.value = !!o.text_overlay_enabled
  if (typeof o.custom_text === 'string') customText.value = o.custom_text
  if (typeof o.font_family === 'string') fontFamily.value = o.font_family
  if (typeof o.font_size === 'number') fontSize.value = o.font_size
  if (typeof o.font_weight === 'string') fontWeight.value = o.font_weight
  if (typeof o.text_color === 'string') textColor.value = o.text_color
  if (typeof o.text_align === 'string') textAlign.value = o.text_align
  if (typeof o.text_transform === 'string') textTransform.value = o.text_transform
  if (typeof o.letter_spacing === 'number') letterSpacing.value = o.letter_spacing
  if (typeof o.line_height === 'number') lineHeight.value = Math.round(o.line_height * 100)
  if (typeof o.position_y === 'number') positionY.value = Math.round(o.position_y * 100)
  if (typeof o.shadow_enabled === 'boolean') shadowEnabled.value = o.shadow_enabled
  if (typeof o.shadow_blur === 'number') shadowBlur.value = o.shadow_blur
  if (typeof o.shadow_offset_x === 'number') shadowOffsetX.value = o.shadow_offset_x
  if (typeof o.shadow_offset_y === 'number') shadowOffsetY.value = o.shadow_offset_y
  if (typeof o.shadow_color === 'string') shadowColor.value = o.shadow_color
  if (typeof o.shadow_opacity === 'number') shadowOpacity.value = Math.round(o.shadow_opacity * 100)
  if (typeof o.stroke_enabled === 'boolean') strokeEnabled.value = o.stroke_enabled
  if (typeof o.stroke_width === 'number') strokeWidth.value = o.stroke_width
  if (typeof o.stroke_color === 'string') strokeColor.value = o.stroke_color
  textBboxEnabled.value = true
  loadTextBox(o)

  // Season-specific overrides: apply AFTER loading from baseOptions
  // Only needed if season_options don't exist in the preset (legacy presets)
  // or if forceSeasonOverrides is explicitly requested
  if (isSeason && !hasSeasonOverrides && (opts.forceSeasonOverrides || !cached)) {
    logoMode.value = 'none'
    textOverlayEnabled.value = true
    customText.value = '{season}'
    fontFamily.value = 'Arial'
    fontSize.value = 150
    shadowEnabled.value = false
    shadowBlur.value = 0
    letterSpacing.value = 1
    positionY.value = 85
    textBox.value = { maxW: 1800, maxH: 600, offsetX: 50, offsetY: 85, hAlign: 'center', vAlign: 'center' }
  }

  applyPosterFilter()
  applyLogoPreference()
}

watch(selectedPreset, (id) => {
  // When preset changes, check if we're on a season and force season overrides
  const isSeason = !!(currentSeason.value && !currentSeason.value.isSeries)
  applyPresetOptions(id, { forceSeasonOverrides: isSeason })

  // Every other season/series's cached settings and rendered preview were derived from
  // the preset that just got replaced — all of it is stale now. Clear it and re-render
  // everything else in the background so switching to another poster reflects the new
  // preset immediately, instead of silently showing settings from the old one until
  // something else happens to trigger a fresh render for it.
  settingsCache.value = {}
  userModifiedFields.value = {}
  const currentKey = currentTargetKey.value
  renderedPreviews.value = renderedPreviews.value.map(p =>
    p.seasonKey === currentKey ? p : { ...p, imageUrl: '' }
  )
  renderedPreviewCache.value = {}
  renderAllSelectedSeasons()
})

// Track manual modifications to season preset fields
const markFieldModified = (fieldName: string) => {
  const isSeason = currentSeason.value && !currentSeason.value.isSeries
  if (isSeason && currentSeason.value) {
    const key = currentSeason.value.key
    if (!userModifiedFields.value[key]) {
      userModifiedFields.value[key] = new Set()
    }
    userModifiedFields.value[key].add(fieldName)
  }
}

watch(logoMode, () => markFieldModified('logoMode'))
watch(textOverlayEnabled, () => markFieldModified('textOverlayEnabled'))
watch(customText, () => markFieldModified('customText'))
watch(fontFamily, () => markFieldModified('fontFamily'))
watch(fontSize, () => markFieldModified('fontSize'))
watch(shadowEnabled, () => markFieldModified('shadowEnabled'))
watch(letterSpacing, () => markFieldModified('letterSpacing'))
watch(positionY, () => markFieldModified('positionY'))
watch(textBboxEnabled, () => markFieldModified('textBboxEnabled'))
watch(textBox, () => markFieldModified('textBox'), { deep: true })
watch(textColor, () => markFieldModified('textColor'))

// Track modifications to options fields
watch(() => options.value.posterZoom, () => markFieldModified('posterZoom'))
watch(() => options.value.posterShiftY, () => markFieldModified('posterShiftY'))
watch(() => options.value.matteHeight, () => markFieldModified('matteHeight'))
watch(() => options.value.fadeHeight, () => markFieldModified('fadeHeight'))
watch(() => options.value.topMatteHeight, () => markFieldModified('topMatteHeight'))
watch(() => options.value.topFadeHeight, () => markFieldModified('topFadeHeight'))
watch(() => options.value.uniformLogoShadowEnabled, () => markFieldModified('uniformLogoShadowEnabled'))
watch(() => options.value.uniformLogoShadowOpacity, () => markFieldModified('uniformLogoShadowOpacity'))
watch(() => options.value.uniformLogoShadowAngle, () => markFieldModified('uniformLogoShadowAngle'))
watch(() => options.value.uniformLogoShadowDistance, () => markFieldModified('uniformLogoShadowDistance'))
watch(() => options.value.uniformLogoShadowSize, () => markFieldModified('uniformLogoShadowSize'))
watch(() => options.value.uniformLogoShadowColor, () => markFieldModified('uniformLogoShadowColor'))
watch(() => options.value.vignette, () => markFieldModified('vignette'))
watch(() => options.value.grain, () => markFieldModified('grain'))
watch(() => options.value.logoScale, () => markFieldModified('logoScale'))
watch(() => options.value.logoOffset, () => markFieldModified('logoOffset'))

let previewTimer: ReturnType<typeof setTimeout> | null = null
let suppressAutoPreview = false // Flag to prevent auto-preview when switching to rendered preview
watch(
  [
    bgUrl,
    logoUrl,
    bgAdjust,
    options,
    posterFilter,
    logoPreference,
    logoMode,
    logoHex,
    selectedTemplate,
    selectedPreset,
    textOverlayEnabled,
    customText,
    fontFamily,
    fontSize,
    fontWeight,
    textColor,
    textAlign,
    textTransform,
    letterSpacing,
    lineHeight,
    positionY,
    shadowEnabled,
    shadowBlur,
    shadowOffsetX,
    shadowOffsetY,
    shadowColor,
    shadowOpacity,
    strokeEnabled,
    strokeWidth,
    strokeColor,
    textBboxEnabled,
    textBox,
    currentSeason
  ],
  () => {
    if (suppressAutoPreview) {
      previewDirty.value = false
      return // Don't auto-preview when switching to rendered preview
    }
    previewChangeSeq++
    previewDirty.value = true
    if (previewTimer) clearTimeout(previewTimer)
    previewTimer = setTimeout(() => {
      doPreview()
    }, 800)
  },
  { deep: true }
)

watch(currentSeason, async () => {
  // Cancel any pending auto-preview that would fire with stale settings
  if (previewTimer) {
    clearTimeout(previewTimer)
    previewTimer = null
  }
  await fetchImagesForCurrentSeason()
  // Central safety net: load the now-current target's cached settings (or preset defaults)
  // regardless of which code path changed currentSeasonIndex. Some switch paths (e.g.
  // focusSeason) already call this explicitly too — reapplying is a harmless no-op,
  // but this is what makes season-navigation via the </> arrows (nextSeason/prevSeason, which
  // have no restore logic of their own) actually load the right settings instead of leaving
  // whichever poster was previously in focus's values on screen.
  restoreSettingsForCurrent()
  syncRenderedPlaceholders()
  // Explicitly trigger preview after season data + settings are loaded
  // to avoid race condition where auto-preview fires before season settings apply
  doPreview()
})

watch(tmdbId, () => {
  fetchImagesForCurrentSeason()
})
</script>

<template>
  <div class="editor-shell">
    <div class="controls-sidebar">
      <div class="pane-header">
        <div>
          <p class="kicker">Editing</p>
          <h2>
            {{ movie.title }} <span v-if="movie.year">({{ movie.year }})</span>
            <span v-if="selectedPosterType === 'season'" class="poster-type-badge season-badge">Season Poster</span>
            <span v-else class="poster-type-badge series-badge">Series Poster</span>
          </h2>
          <ExternalLinksRow media-type="tv" :tmdb-id="tmdbId" :tvdb-id="tvdbId" />
        </div>
      </div>

      <!-- Mobile season strip (hidden on desktop, shown on mobile) -->
      <div class="mobile-season-strip" v-if="seasons.length > 0">
        <div class="mobile-season-strip-header">
          <span class="mobile-season-strip-label">Seasons</span>
          <div class="mobile-season-strip-actions">
            <button class="mobile-season-ctrl-btn" @click="selectAllSeasons">All</button>
            <button class="mobile-season-ctrl-btn" @click="deselectAllSeasons">Series Only</button>
          </div>
        </div>
        <div class="mobile-season-pills">
          <button
            v-for="season in seasons"
            :key="season.key"
            class="mobile-season-pill"
            :class="{
              active: currentSeason && currentSeason.key === season.key,
              selected: selectedSeasons.has(season.key)
            }"
            @click="focusSeason(season.key)"
          >
            <span v-if="season.isSeries">Series</span>
            <span v-else>S{{ season.index }}</span>
            <span v-if="selectedSeasons.has(season.key)" class="mobile-season-check">✓</span>
          </button>
        </div>
      </div>

      <div class="controls-scroll">

        <div class="preset-bar">
          <div class="preset-row">
            <label class="field-label preset-select">
              Design
              <select v-model="selectedPreset">
                <option v-if="presetLoading">Loading…</option>
                <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </label>
            <button class="reload-preset-btn" @click="reloadPreset" title="Reload design values">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10" />
                <polyline points="1 20 1 14 7 14" />
                <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
              </svg>
            </button>
            <button class="save-preset-btn" @click="saveCurrentPreset" title="Save current settings to design">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>
                <polyline points="17 21 17 13 7 13 7 21"/>
                <polyline points="7 3 7 8 15 8"/>
              </svg>
            </button>
          </div>
          <div v-if="!overlayOnly" class="preset-row new-preset-row">
            <input v-model="newPresetId" type="text" placeholder="New design id" class="new-preset-input" />
            <button class="save-preset-btn wide" @click="saveAsNewPreset" title="Save as a new design">Save As</button>
          </div>
        </div>

        <div v-if="!overlayOnly" class="editor-tabs" role="tablist">
          <button
            v-for="tab in editorTabs"
            :key="tab.id"
            type="button"
            role="tab"
            :aria-selected="activeTab === tab.id"
            :class="['editor-tab', { active: activeTab === tab.id }]"
            @click="activeTab = tab.id"
          >
            {{ tab.label }}
            <span v-if="tab.id === 'text' && textOverlayEnabled" class="editor-tab-dot" title="Custom Text is on"></span>
          </button>
        </div>

        <div v-show="!overlayOnly && activeTab === 'image'" class="tab-panel">
          <div class="field-row">
            <label class="field-label">
              Images
              <select v-model="candidateKind">
                <option value="posters">Posters</option>
                <option value="backdrops">Backdrops ({{ (showLevelAssets.backdrops || []).length }})</option>
              </select>
            </label>
            <label class="field-label" v-if="candidateKind === 'posters'">
              Filter
              <select v-model="posterFilter">
                <option value="all">All Posters</option>
                <option value="textless">Textless Only</option>
                <option value="text">With Text</option>
              </select>
            </label>
            <label class="field-label" v-else>
              Filter
              <select v-model="backdropFilter">
                <option value="all">All Backdrops</option>
                <option value="textless">Textless Only</option>
                <option value="text">With Text</option>
              </select>
            </label>
          </div>
          <div class="inline-controls">
            <label class="inline-field" v-if="candidateKind === 'posters' && posterFilter !== 'textless'">
              <span>Language</span>
              <select v-model="posterLanguageFilter">
                <option value="all">All</option>
                <option value="en">English</option>
              </select>
            </label>
            <label class="inline-field checkbox">
              <input type="checkbox" v-model="showTmdbPosters" />
              <span>TMDb <span class="src-count">{{ imageSourceCounts.tmdb }}</span></span>
            </label>
            <label class="inline-field checkbox">
              <input type="checkbox" v-model="showFanartPosters" />
              <span>Fanart <span class="src-count">{{ imageSourceCounts.fanart }}</span></span>
            </label>
            <label class="inline-field checkbox" v-if="imageSourceCounts.mediux">
              <input type="checkbox" v-model="showMediuxPosters" />
              <span>MediUX <span class="src-count">{{ imageSourceCounts.mediux }}</span></span>
            </label>
            <label class="inline-field checkbox" title="TV-specific metadata source (TheTVDB)">
              <input type="checkbox" v-model="showTvdbPosters" />
              <span>TVDB <span class="src-count">{{ imageSourceCounts.tvdb }}</span></span>
            </label>
          </div>

          <div
            class="thumb-strip"
            :class="{ 'drag-over': posterDropActive }"
            @dragover.prevent="posterDropActive = true"
            @dragleave="posterDropActive = false"
            @drop.prevent="onPosterDrop"
          >
            <div
              v-if="uploadedPosterUrl"
              class="thumb poster-thumb"
              :class="{ active: selectedPoster === uploadedPosterUrl }"
              title="Your uploaded image"
              @click="selectedPoster = uploadedPosterUrl"
            >
              <img :src="uploadedPosterUrl" alt="" referrerpolicy="no-referrer" />
              <div class="source-badge">UPLOAD</div>
              <button type="button" class="thumb-remove" title="Remove upload" @click.stop="clearUploadedPoster">✕</button>
            </div>
            <div
              v-for="p in filteredPosters"
              :key="p.url"
              class="thumb poster-thumb"
              :class="{ active: selectedPoster === p.url, 'backdrop-thumb': candidateKind === 'backdrops' }"
              @click="pickPoster(p.url)"
            >
              <img :src="candidateThumb(p)" alt="" />
              <div class="source-badge">{{ (p.source || 'tmdb').toUpperCase() }}</div>
              <div v-if="p.mediux_creator" class="creator-badge">{{ p.mediux_creator }}</div>
            </div>
          </div>
          <div class="asset-actions">
            <button v-if="filteredPosters.length" type="button" class="view-all-btn" @click="showImagePicker = true">View all {{ candidateKind === 'backdrops' ? 'backdrops' : 'posters' }} ({{ filteredPosters.length }})</button>
            <button type="button" class="view-all-btn" :disabled="posterUploading" title="Upload a local file or enter a URL. You can also drop an image on the thumbnails." @click="showPosterUploadModal = true">
              {{ posterUploading ? 'Uploading…' : (uploadedPosterUrl ? 'Replace upload' : 'Upload') }}
            </button>
          </div>
          <ImagePickerModal
            v-if="showImagePicker"
            :title="candidateKind === 'backdrops' ? 'Backdrops' : 'Posters'"
            :images="filteredPosters"
            :selected="selectedPoster"
            :wide="candidateKind === 'backdrops'"
            @select="(url) => pickPoster(url)"
            @close="showImagePicker = false"
          />


          <EditorCard :summary="`Shift ${options.posterShiftY}%` + (isBackdropBg ? ` · zoom ${bgZoom}%` : '')" title="Position &amp; zoom">
            <div class="slider">
              <label>Poster Shift Y %</label>
              <div class="slider-row">
                <input v-model.number="options.posterShiftY" type="range" min="-50" max="50" />
                <input v-model.number="options.posterShiftY" type="number" min="-50" max="50" class="slider-num" />
              </div>
            </div>
            <template v-if="isBackdropBg">
            <div class="slider">
              <label>Zoom %</label>
              <div class="slider-row">
                <input v-model.number="bgZoom" type="range" min="25" max="300" />
                <input v-model.number="bgZoom" type="number" min="25" max="300" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Pan Left/Right %</label>
              <div class="slider-row">
                <input v-model.number="bgShiftX" type="range" min="-50" max="50" />
                <input v-model.number="bgShiftX" type="number" min="-50" max="50" class="slider-num" />
              </div>
            </div>
            <div class="bg-adjust-note">
              Zoom and pan apply to this backdrop only and are not saved to designs.
              <button v-if="bgZoom !== 100 || bgShiftX !== 0" type="button" class="bg-adjust-reset" @click="resetBgAdjust">Reset</button>
            </div>
            </template>


          </EditorCard>
          <EditorCard :summary="`${options.topMatteHeight}% matte · ${options.topFadeHeight}% fade`" title="Top fade">
            <div class="slider">
              <label>Top Matte Height %</label>
              <div class="slider-row">
                <input v-model.number="options.topMatteHeight" type="range" min="0" max="50" />
                <input v-model.number="options.topMatteHeight" type="number" min="0" max="50" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Top Fade Height %</label>
              <div class="slider-row">
                <input v-model.number="options.topFadeHeight" type="range" min="0" max="100" />
                <input v-model.number="options.topFadeHeight" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>


          </EditorCard>
          <EditorCard :summary="`${options.matteHeight}% matte · ${options.fadeHeight}% fade`" title="Bottom fade">
            <div class="slider">
              <label>Bottom Matte Height %</label>
              <div class="slider-row">
                <input v-model.number="options.matteHeight" type="range" min="0" max="50" />
                <input v-model.number="options.matteHeight" type="number" min="0" max="50" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Bottom Fade Height %</label>
              <div class="slider-row">
                <input v-model.number="options.fadeHeight" type="range" min="0" max="100" />
                <input v-model.number="options.fadeHeight" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>


          </EditorCard>
          <EditorCard :summary="`Vignette ${options.vignette} · grain ${options.grain}`" title="Vignette &amp; grain">
            <div class="slider">
              <label>Vignette</label>
              <div class="slider-row">
                <input v-model.number="options.vignette" type="range" min="0" max="100" />
                <input v-model.number="options.vignette" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Grain</label>
              <div class="slider-row">
                <input v-model.number="options.grain" type="range" min="0" max="60" />
                <input v-model.number="options.grain" type="number" min="0" max="60" class="slider-num" />
              </div>
            </div>
          </EditorCard>
          <EditorCard :summary="lookSummary(options)" title="Look">
            <div class="slider">
              <label>Look</label>
              <select v-model="options.lookType">
                <option v-for="t in LOOK_TYPES" :key="t.value" :value="t.value">{{ t.label }}</option>
              </select>
            </div>
            <template v-if="options.lookType !== 'none'">
              <div class="slider">
                <label>Strength (%)</label>
                <div class="slider-row">
                  <input v-model.number="options.lookStrength" type="range" min="0" max="100" />
                  <input v-model.number="options.lookStrength" type="number" min="0" max="100" class="slider-num" />
                </div>
              </div>
              <template v-if="options.lookType === 'duotone'">
                <label class="checkbox-label">
                  <input type="checkbox" v-model="options.lookFromPoster" />
                  <span>Colours from the poster</span>
                </label>
                <template v-if="!options.lookFromPoster">
                  <div class="slider"><label>Shadows</label><input v-model="options.lookDark" type="color" /></div>
                  <div class="slider"><label>Highlights</label><input v-model="options.lookLight" type="color" /></div>
                </template>
              </template>
              <template v-if="options.lookType === 'halftone'">
                <div class="slider">
                  <label>Dots</label>
                  <select v-model="options.lookHalftoneMode">
                    <option value="mono">Ink on paper</option>
                    <option value="color">In the poster's colours</option>
                  </select>
                </div>
                <div class="slider">
                  <label>Dot size (px)</label>
                  <div class="slider-row">
                    <input v-model.number="options.lookDotSize" type="range" min="6" max="60" />
                    <input v-model.number="options.lookDotSize" type="number" min="6" max="60" class="slider-num" />
                  </div>
                </div>
                <template v-if="options.lookHalftoneMode === 'mono'">
                  <div class="slider"><label>Ink</label><input v-model="options.lookInk" type="color" /></div>
                  <div class="slider"><label>Paper</label><input v-model="options.lookPaper" type="color" /></div>
                </template>
              </template>
              <p class="help-text">Changes the background only; the logo, text and overlays stay as they are.</p>
            </template>
          </EditorCard>
        </div>

        <div v-show="!overlayOnly && activeTab === 'logo'" class="tab-panel">
          <div class="field-row">
            <label class="field-label">
              Logo Mode
              <select v-model="logoMode">
                <option value="original">Keep Original</option>
                <option value="match">Color Match Poster</option>
                <option value="hex">Use Custom Hex</option>
                <option value="none">No Logo</option>
              </select>
            </label>
            <label v-if="!isLogoNone" class="field-label">
              Logo Style
              <select v-model="logoPreference">
                <option value="first">First Available</option>
                <option value="white">White Logos</option>
                <option value="color">Colored Logos</option>
              </select>
            </label>
            <label v-if="logoMode === 'hex'" class="field-label">
              Logo Color
              <input v-model="logoHex" type="color" />
            </label>
          </div>

          <div class="sub-section-title">Choose Logo (this item)</div>
          <template v-if="!isLogoNone">
            <div class="inline-controls">
              <label class="inline-field">
                <span>Language</span>
                <select v-model="logoLanguageFilter">
                  <option value="all">All</option>
                  <option value="en">English</option>
                </select>
              </label>
              <label class="inline-field">
                <span>Clearart</span>
                <input type="checkbox" v-model="showClearArt" />
              </label>
              <label class="inline-field checkbox">
                <input type="checkbox" v-model="showTmdbLogos" />
                <span>TMDb <span class="src-count">{{ logoSourceCounts.tmdb }}</span></span>
              </label>
              <label class="inline-field checkbox">
                <input type="checkbox" v-model="showFanartLogos" />
                <span>Fanart <span class="src-count">{{ logoSourceCounts.fanart }}</span></span>
              </label>
              <label class="inline-field checkbox" title="TV-specific metadata source (TheTVDB)">
                <input type="checkbox" v-model="showTvdbLogos" />
                <span>TVDB <span class="src-count">{{ logoSourceCounts.tvdb }}</span></span>
              </label>
            </div>

            <div
              class="thumb-strip logo-strip"
              :class="{ 'drag-over': logoDropActive }"
              @dragover.prevent="logoDropActive = true"
              @dragleave="logoDropActive = false"
              @drop.prevent="onLogoDrop"
            >
              <div
                v-if="uploadedLogoUrl"
                class="thumb logo-thumb"
                :class="{ active: selectedLogo === uploadedLogoUrl }"
                title="Your uploaded logo"
                @click="chooseLogo(uploadedLogoUrl)"
              >
                <img :src="uploadedLogoUrl" alt="" referrerpolicy="no-referrer" />
                <div class="source-badge">UPLOAD</div>
                <button type="button" class="thumb-remove" title="Remove upload" @click.stop="clearUploadedLogo">✕</button>
              </div>
              <div
                v-for="l in filteredLogos"
                :key="l.url"
                class="thumb logo-thumb"
                :class="{ active: selectedLogo === l.url }"
                @click="chooseLogo(l.url)"
              >
                <img :src="logoThumbSrc(l)" alt="" @error="onLogoThumbError(l)" />
                <div class="source-badge">{{ (l.source || 'tmdb').toUpperCase() }}</div>
                <div v-if="l.type && l.type !== 'logo'" class="type-badge">{{ l.type }}</div>
              </div>
              <button class="no-logo-btn" :class="{ active: isLogoNone }" @click="logoMode = 'none'">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <circle cx="12" cy="12" r="10" />
                  <line x1="4.93" y1="4.93" x2="19.07" y2="19.07" />
                </svg>
                <span>No Logo</span>
              </button>
            </div>
            <div class="asset-actions">
              <button type="button" class="view-all-btn" :disabled="logoUploading" title="Upload a local file or enter a URL. You can also drop an image on the logos." @click="showLogoUploadModal = true">
                {{ logoUploading ? 'Uploading…' : (uploadedLogoUrl ? 'Replace upload' : 'Upload') }}
              </button>
            </div>
          </template>
          <EditorCard v-if="isUniformLogo" title="Logo box" :summary="`${options.uniformLogoMaxW}×${options.uniformLogoMaxH} at ${options.uniformLogoOffsetX}%, ${options.uniformLogoOffsetY}%`">
            <div class="field-hint" style="margin-bottom: 8px;">The logo is scaled to fit this box (yellow outline on the preview).</div>
            <div class="slider">
              <label>Max Width (px)</label>
              <div class="slider-row">
                <input v-model.number="options.uniformLogoMaxW" type="range" min="50" max="1800" />
                <input v-model.number="options.uniformLogoMaxW" type="number" min="50" max="1800" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Max Height (px)</label>
              <div class="slider-row">
                <input v-model.number="options.uniformLogoMaxH" type="range" min="50" max="2800" />
                <input v-model.number="options.uniformLogoMaxH" type="number" min="50" max="2800" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Box X %</label>
              <div class="slider-row">
                <input v-model.number="options.uniformLogoOffsetX" type="range" min="0" max="100" />
                <input v-model.number="options.uniformLogoOffsetX" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Box Y %</label>
              <div class="slider-row">
                <input v-model.number="options.uniformLogoOffsetY" type="range" min="0" max="100" />
                <input v-model.number="options.uniformLogoOffsetY" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Horizontal Align</label>
              <div class="align-btn-group">
                <button
                  v-for="opt in (['left', 'center', 'right'] as const)"
                  :key="opt"
                  :class="['align-btn', { active: options.uniformLogoHAlign === opt }]"
                  @click="options.uniformLogoHAlign = opt"
                >{{ opt }}</button>
              </div>
            </div>
            <div class="slider">
              <label>Vertical Align</label>
              <div class="align-btn-group">
                <button
                  v-for="opt in (['top', 'center', 'bottom'] as const)"
                  :key="opt"
                  :class="['align-btn', { active: options.uniformLogoVAlign === opt }]"
                  @click="options.uniformLogoVAlign = opt"
                >{{ opt }}</button>
              </div>
            </div>
          </EditorCard>
          <EditorCard v-if="!isUniformLogo" title="Position &amp; size" :summary="`Scale ${options.logoScale}% · ${options.logoOffset}%`">
            <div class="slider">
              <label>Logo Scale %</label>
              <div class="slider-row">
                <input v-model.number="options.logoScale" type="range" min="20" max="120" />
                <input v-model.number="options.logoScale" type="number" min="20" max="120" class="slider-num" />
              </div>
            </div>
            <div class="slider">
              <label>Logo Position %</label>
              <div class="slider-row">
                <input v-model.number="options.logoOffset" type="range" min="0" max="100" />
                <input v-model.number="options.logoOffset" type="number" min="0" max="100" class="slider-num" />
              </div>
            </div>

          </EditorCard>
          <EditorCard v-if="isUniformLogo" title="Drop shadow" :summary="options.uniformLogoShadowEnabled ? 'On' : 'Off'">
            <label class="checkbox-label">
              <input type="checkbox" v-model="options.uniformLogoShadowEnabled" />
              <span>Drop shadow</span>
            </label>
            <template v-if="options.uniformLogoShadowEnabled">
              <div class="slider">
                <label>Shadow Color</label>
                <input v-model="options.uniformLogoShadowColor" type="color" />
              </div>
              <div class="slider">
                <label>Opacity (%)</label>
                <div class="slider-row">
                  <input v-model.number="options.uniformLogoShadowOpacity" type="range" min="0" max="100" />
                  <input v-model.number="options.uniformLogoShadowOpacity" type="number" min="0" max="100" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Angle (°)</label>
                <div class="slider-row">
                  <input v-model.number="options.uniformLogoShadowAngle" type="range" min="-180" max="180" />
                  <input v-model.number="options.uniformLogoShadowAngle" type="number" min="-180" max="180" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Distance (px)</label>
                <div class="slider-row">
                  <input v-model.number="options.uniformLogoShadowDistance" type="range" min="0" max="100" />
                  <input v-model.number="options.uniformLogoShadowDistance" type="number" min="0" max="100" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Size / Blur (px)</label>
                <div class="slider-row">
                  <input v-model.number="options.uniformLogoShadowSize" type="range" min="0" max="250" />
                  <input v-model.number="options.uniformLogoShadowSize" type="number" min="0" max="250" class="slider-num" />
                </div>
              </div>
            </template>

          </EditorCard>
          <EditorCard v-if="isUniformLogo" title="Behind the subject" :summary="options.subjectBehindLogo ? 'On' : 'Off'">
            <label class="checkbox-label">
              <input type="checkbox" v-model="options.subjectBehindLogo" />
              <span>Put the logo behind the subject</span>
            </label>
            <div v-if="options.subjectBehindLogo" class="field-group">
              <label>Hide at most {{ options.subjectMaxHidden }}% of a line</label>
              <input v-model.number="options.subjectMaxHidden" type="range" min="0" max="100" step="5" />
              <div class="field-hint">When the subject would hide more of any line of the logo, the whole logo is drawn in front instead.</div>
            </div>
              <div v-if="cutoutInstalled === false" class="field-hint">Needs the subject cut-out add-on: Settings &gt; General &gt; Title behind the subject. Until then the poster renders as usual.</div>
              <div v-else class="field-hint">The main subject of the art (a person, a car) is drawn in front. Art with no clear subject renders as usual.</div>
          </EditorCard>
        </div>

        <div v-show="!overlayOnly && activeTab === 'text'" class="tab-panel">
          <TextOverlayPanel
            v-model:enabled="textOverlayEnabled"
            v-model:customText="customText"
            v-model:fontFamily="fontFamily"
            v-model:fontSize="fontSize"
            v-model:fontWeight="fontWeight"
            v-model:textColor="textColor"
            v-model:textAlign="textAlign"
            v-model:textTransform="textTransform"
            v-model:letterSpacing="letterSpacing"
            v-model:lineHeight="lineHeight"
            v-model:positionY="positionY"
            v-model:shadowEnabled="shadowEnabled"
            v-model:shadowBlur="shadowBlur"
            v-model:shadowOffsetX="shadowOffsetX"
            v-model:shadowOffsetY="shadowOffsetY"
            v-model:shadowColor="shadowColor"
            v-model:shadowOpacity="shadowOpacity"
            v-model:strokeEnabled="strokeEnabled"
            v-model:strokeWidth="strokeWidth"
            v-model:strokeColor="strokeColor"
            :availableFonts="availableFonts"
            :hidePosition="isUniformLogo"
          >
            <EditorCard v-if="isUniformLogo" title="Behind the subject" :summary="options.subjectBehindText ? 'On' : 'Off'">
              <label class="checkbox-label">
                <input type="checkbox" v-model="options.subjectBehindText" />
                <span>Put the text behind the subject</span>
              </label>
            <div v-if="options.subjectBehindText" class="field-group">
              <label>Hide at most {{ options.subjectMaxHidden }}% of a line</label>
              <input v-model.number="options.subjectMaxHidden" type="range" min="0" max="100" step="5" />
              <div class="field-hint">When the subject would hide more of any line of the text, the whole text is drawn in front instead.</div>
            </div>
                <div v-if="cutoutInstalled === false" class="field-hint">Needs the subject cut-out add-on: Settings &gt; General &gt; Title behind the subject. Until then the poster renders as usual.</div>
                <div v-else class="field-hint">The main subject of the art (a person, a car) is drawn in front. Art with no clear subject renders as usual.</div>
            </EditorCard>
            <EditorCard v-if="isUniformLogo" title="Text box" :default-open="true" :summary="`${textBox.maxW}×${textBox.maxH} at ${textBox.offsetX}%, ${textBox.offsetY}%`">
              <div class="field-hint" style="margin-bottom: 8px;">
                Custom Text always sits in this box (blue outline on the preview) and shrinks to fit it. It's separate from the logo box.
              </div>
              <div class="slider">
                <label>Max Width (px)</label>
                <div class="slider-row">
                  <input v-model.number="textBox.maxW" type="range" min="50" max="1800" />
                  <input v-model.number="textBox.maxW" type="number" min="50" max="1800" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Max Height (px)</label>
                <div class="slider-row">
                  <input v-model.number="textBox.maxH" type="range" min="50" max="2800" />
                  <input v-model.number="textBox.maxH" type="number" min="50" max="2800" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Box X %</label>
                <div class="slider-row">
                  <input v-model.number="textBox.offsetX" type="range" min="0" max="100" />
                  <input v-model.number="textBox.offsetX" type="number" min="0" max="100" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Box Y %</label>
                <div class="slider-row">
                  <input v-model.number="textBox.offsetY" type="range" min="0" max="100" />
                  <input v-model.number="textBox.offsetY" type="number" min="0" max="100" class="slider-num" />
                </div>
              </div>
              <div class="slider">
                <label>Horizontal Align</label>
                <div class="align-btn-group">
                  <button
                    v-for="opt in (['left', 'center', 'right'] as const)"
                    :key="opt"
                    :class="['align-btn', { active: textBox.hAlign === opt }]"
                    @click="textBox.hAlign = opt"
                  >{{ opt }}</button>
                </div>
              </div>
              <div class="slider">
                <label>Vertical Align</label>
                <div class="align-btn-group">
                  <button
                    v-for="opt in (['top', 'center', 'bottom'] as const)"
                    :key="opt"
                    :class="['align-btn', { active: textBox.vAlign === opt }]"
                    @click="textBox.vAlign = opt"
                  >{{ opt }}</button>
                </div>
              </div>
            </EditorCard>
          </TextOverlayPanel>
        </div>

        <div v-show="overlayOnly || activeTab === 'extras'" class="tab-panel">
          <EditorCard v-if="!overlayOnly" title="Border" :default-open="true" :summary="options.borderEnabled ? `${options.borderThickness}px` : 'Off'">
            <div class="slider">
              <label class="checkbox-label">
                <input v-model="options.borderEnabled" type="checkbox" />
                Border Enabled
              </label>
            </div>
            <div v-if="options.borderEnabled" class="slider">
              <label>Border Thickness (px)</label>
              <div class="slider-row">
                <input v-model.number="options.borderThickness" type="range" min="0" max="60" />
                <input v-model.number="options.borderThickness" type="number" min="0" max="60" class="slider-num" />
              </div>
            </div>
            <div v-if="options.borderEnabled" class="slider">
              <label>Border Color</label>
              <input v-model="options.borderColor" type="color" />
            </div>
          </EditorCard>
          <EditorCard v-if="overlayConfigs.length > 0" title="Overlays" :default-open="true" :summary="options.overlayConfigIds.length ? `${options.overlayConfigIds.length} on` : 'None'">
            <div v-if="overlayConfigs.length > 0" class="slider">
                            <div class="overlay-config-checkboxes">
                <div v-for="cfg in orderedOverlayConfigs" :key="cfg.id" class="overlay-config-item">
                  <label class="checkbox-label">
                    <input
                      type="checkbox"
                      :checked="options.overlayConfigIds.includes(cfg.id)"
                      @change="toggleOverlayConfig(cfg.id)"
                    />
                    <span v-if="overlayDrawPos(cfg.id)" class="overlay-pos" title="Draw order: 1 is drawn on top">{{ overlayDrawPos(cfg.id) }}</span>
                    {{ cfg.name }}
                  </label>
                  <label v-if="options.overlayConfigIds.includes(cfg.id)" class="checkbox-label overlay-config-below-row">
                    <input
                      type="checkbox"
                      :checked="options.overlayConfigIdsBelow.includes(cfg.id)"
                      @change="toggleOverlayConfigBelow(cfg.id)"
                    />
                    Place below logo &amp; text
                  </label>
                </div>
              </div>
            </div>
          </EditorCard>
        </div>

        <!-- Actions -->
        <div class="acc-actions">
          <div v-if="!isApiMode && linkedServers.some(s => s.server_id === 'plex-1')" class="pinned-labels">
            <div class="pinned-labels-title">
              Labels to remove on send
              <span v-if="selectedLabels.size" class="pinned-labels-count">{{ selectedLabels.size }} selected</span>
            </div>
            <div v-if="labels.length" class="label-chips">
              <label v-for="l in labels" :key="l" class="chip" :class="{ checked: selectedLabels.has(l) }">
                <input type="checkbox" :checked="selectedLabels.has(l)" @change="toggleLabel(l)" />
                <span>{{ l }}</span>
              </label>
            </div>
            <p v-else class="muted-text">No labels on this item</p>
          </div>
          <button class="btn-primary" :disabled="loading" @click="() => doPreview()">Preview</button>
          <span v-if="error" class="error-text">{{ error }}</span>
        </div>

      </div>
    </div>

    <!-- Season Selection Panel for TV Shows -->
    <div class="season-panel">
      <div class="season-header">
        <div class="season-title">Seasons</div>
        <div class="season-controls">
          <button @click="selectAllSeasons" class="season-ctrl-btn" title="Select All">All</button>
          <button @click="deselectAllSeasons" class="season-ctrl-btn" title="Deselect all except the series poster">Series Only</button>
        </div>
      </div>

      <!-- Current Season Indicator -->
      <div v-if="currentSeason" class="current-season-banner">
        <div class="banner-icon">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z" />
            <circle cx="12" cy="13" r="3" />
          </svg>
        </div>
        <div class="banner-text">
          <div class="banner-label">Editing Posters For</div>
          <div class="banner-title">{{ currentSeason.title }}</div>
        </div>
        <div class="banner-nav">
          <button @click="prevSeason" class="nav-btn" title="Previous selected season">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="15 18 9 12 15 6" />
            </svg>
          </button>
          <button @click="nextSeason" class="nav-btn" title="Next selected season">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="9 18 15 12 9 6" />
            </svg>
          </button>
        </div>
      </div>

      <div class="season-list">
        <div
          v-for="season in seasons"
          :key="season.key"
          class="season-item"
          :class="{
            selected: selectedSeasons.has(season.key),
            active: currentSeason && currentSeason.key === season.key
          }"
          @click="focusSeason(season.key)"
        >
          <div class="season-thumb-wrap">
            <img
              v-if="season.thumb"
              :src="season.thumb"
              :alt="season.title"
              class="season-thumb"
            />
            <div v-else class="season-thumb-placeholder">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                <circle cx="8.5" cy="8.5" r="1.5" />
                <polyline points="21 15 16 10 5 21" />
              </svg>
            </div>
          </div>
          <div class="season-info">
            <div class="season-name-row">
              <div class="season-title-text">
                <span v-if="season.isSeries" class="season-badge">Series</span>
                <span v-else class="season-number">Season {{ season.index }}</span>
              </div>
              <div class="season-checkbox">
                <input
                  type="checkbox"
                  :checked="selectedSeasons.has(season.key)"
                  @click.stop="toggleSelectionOnly(season.key)"
                />
              </div>
            </div>
          </div>
        </div>
        <div v-if="seasons.length === 0" class="empty-seasons">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
          </svg>
          <p>No seasons found</p>
        </div>
      </div>
    </div>

    <div class="preview-pane" :class="{ 'mobile-preview-small': mobilePreviewSmall }">
      <div class="preview-inner">
        <template v-if="!isApiMode">
        <PosterModeLine v-if="currentCollapsed" v-show="false" :movie="props.movie" @mode="posterMode = $event" />
        <button v-if="currentCollapsed" type="button" class="current-expand" title="Show the current poster and logo" @click="currentCollapsed = false">Current ›</button>
        <div v-else class="preview-existing">
          <button type="button" class="current-collapse" title="Hide this column" @click="currentCollapsed = true">‹ Hide</button>
          <div v-if="showServerPreviewToggle" class="server-toggle-row">
            <button class="server-toggle-btn" title="Previous server" @click="cycleViewingServer(-1)">‹</button>
            <span class="server-toggle-label">{{ serverTypeLabel(viewingServerId) }}</span>
            <button class="server-toggle-btn" title="Next server" @click="cycleViewingServer(1)">›</button>
          </div>
          <div class="preview-label">
            {{ currentPosterLabel }}
            <button class="refresh-btn" title="Refresh poster" @click="refreshCurrentPoster">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10" />
                <polyline points="1 20 1 14 7 14" />
                <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
              </svg>
            </button>
          </div>
          <img v-if="existingPoster" :key="posterRefreshKey" :src="existingPoster" alt="Existing poster" class="existing-img" />
          <div v-else class="empty-preview">No poster</div>

          <div class="preview-label" style="margin-top: 14px;">
            {{ currentLogoLabel }}
            <button class="refresh-btn" title="Fetch logo" @click="fetchExistingLogo(true)">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10" />
                <polyline points="1 20 1 14 7 14" />
                <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
              </svg>
            </button>
          </div>
          <div class="existing-logo-area">
            <img v-if="existingLogo" :key="logoRefreshKey" :src="existingLogo" alt="Existing logo" class="existing-logo-img" />
            <div v-else class="empty-preview small">No logo</div>
          </div>
          <MediuxFollowLine :movie="props.movie" :refresh="followRefresh" />
          <PosterModeLine :movie="props.movie" class="pm-left" @mode="posterMode = $event" />
        </div>
        </template>

        <div class="preview-content-wrapper">
          <div class="preview-main">
          <div class="preview-header-row">
            <div class="preview-label">
              <div class="preview-title-row">
                <span>Preview<span v-if="mxShowing" class="status-badge" title="The poster MediUX sends for this piece"> MediUX</span><span v-if="overlayOnly" class="status-badge" title="Server's poster + overlays: the selected design's overlays drawn on the poster that's on the server now"> Server's poster + overlays</span></span>
                <button type="button" class="mobile-preview-toggle" @click="toggleMobilePreview">{{ mobilePreviewSmall ? 'Larger' : 'Smaller' }}</button>
              </div>
              <div v-if="currentSeason" class="current-season-label">{{ currentSeason.title }}</div>
              <span v-if="loading" class="status-badge">Rendering...</span>
              <span v-else-if="lastPreview && previewDirty" class="status-badge stale" title="Settings changed since this render. It re-renders on its own after a moment; click Preview if it does not.">Not up to date</span>
              <span v-else-if="lastPreview" class="status-badge success">Up to date</span>
            </div>
            <div v-if="isApiMode" class="preview-actions">
              <button :title="currentSeason?.isSeries === false ? `Store this preview as the Poster API image for ${currentSeason.title}` : 'Store this preview as the Poster API image for the series'" class="btn-plex btn-inline" :disabled="loading || pinning || !canPin" @click="pinToPosterApi">
                <span class="btn-label">{{ pinning ? 'Pinning...' : 'Pin to Poster API' }}</span>
              </button>
            </div>
            <div v-else class="preview-actions">
              <button v-if="!overlayOnly" title="Send Logo Only" class="btn-send-logo btn-inline" :disabled="logoSending || !logoUrl" @click="doSendLogoOnly">
                <svg v-if="logoSending" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" class="spin"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
                <span class="btn-label">{{ logoSending ? 'Sending...' : 'Send Logo Only' }}</span>
              </button>
              <button v-if="!overlayOnly" title="Save to Disk" class="btn-save btn-inline" :disabled="loading" @click="doSave"><svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></svg><span class="btn-label">Save to Disk</span></button>
              <button type="button" class="btn-save btn-inline" title="Queue this show to retry automatically with a design of your choice once a textless poster is available (applies to the whole show)" @click="showRetryQueueModal = true"><svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 7v5l3 2"/></svg><span class="btn-label">Add to Retry Queue</span></button>
              <button v-if="mxShowing" type="button" class="btn-plex btn-inline" title="Send this show's MediUX posters now (the same as its next automatic run)" :disabled="mxApplying" @click="mxApply">
                <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>
                <span class="btn-label">{{ mxApplying ? 'Starting...' : 'Apply MediUX now' }}</span>
              </button>
              <button v-else :title="sendButtonLabel" class="btn-plex btn-inline" :disabled="loading || posterSending" @click="onSendClick">
                <svg v-if="posterSending" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" class="spin"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
                <svg v-else class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>
                <span class="btn-label">{{ posterSending ? 'Sending...' : sendButtonLabel }}</span>
              </button>
            </div>
          </div>
          <SendToServerModal
            v-if="showSendModal"
            :options="sendModalOptions"
            @close="showSendModal = false"
            @send="onSendModalConfirm"
          />
          <MediuxFirstBanner v-if="mediuxFirst" :info="mxInfoKey === mxPieceKey ? mxInfo : null" :own="mxOwn" :busy="mxBusy" :with-overlays="posterMode === 'mediux_overlay'"
            :editor-preset="selectedPreset ? { template_id: selectedTemplate, preset_id: selectedPreset } : null" :choosing="mxChoosing" :applying="mxApplying"
            @use-overlays="mxUseEditorOverlays" @apply="mxApply" :season="mxPieceName" @own="mxUseOwn" />
          <div v-if="overlayOnly && lastPreview && (overlayOnlyHasOverlays || overlayOnlyOverlaidBase)" class="overlay-only-banner" :class="{ warn: overlayOnlyOverlaidBase }">
            <span v-if="overlayOnlyOverlaidBase">
              The poster on this server already has Simposter's overlays and there's no clean copy to draw on, so they show twice here.
              Remove them first, then send.
            </span>
            <span v-else>This server's poster has Simposter's overlays; the preview is drawn on the poster without them.</span>
            <button type="button" class="banner-btn" :disabled="removingOverlays" @click="removeOverlaysFromPoster">
              {{ removingOverlays ? 'Removing…' : 'Remove overlays' }}
            </button>
          </div>
          <div class="preview-container" :class="{ 'has-image': !!lastPreview }">
            <img v-if="lastPreview" ref="previewImgRef" :src="lastPreview" alt="Preview" class="preview-img" />
            <div v-else-if="selectedPoster && !overlayOnly" class="placeholder-state">
              <img :src="mediuxDisplayUrl(selectedPoster)" alt="Selected poster" class="placeholder-img" referrerpolicy="no-referrer" />
              <div class="placeholder-overlay">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                  <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" />
                  <circle cx="12" cy="13" r="4" />
                </svg>
                <p>Adjust settings to render</p>
              </div>
            </div>
            <div v-else class="empty-preview large">
              <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                <circle cx="8.5" cy="8.5" r="1.5" />
                <polyline points="21 15 16 10 5 21" />
              </svg>
              <p>{{ overlayOnly ? overlayOnlyEmptyText : 'Select a poster to begin' }}</p>
            </div>

            <!-- Loading Overlay -->
            <div v-if="loading" class="loading-overlay">
              <div class="spinner"></div>
              <p>Rendering...</p>
            </div>

            <PreviewOverlay
              v-if="lastPreview && !overlayOnly && !mxShowing"
              v-model:show-boxes="showBoundingBox"
              :img="previewImgRef"
              :can-show-boxes="isUniformLogo"
              :logo-box="isUniformLogo ? logoBoxValue : null"
              :text-box="isUniformLogo && textOverlayEnabled ? textBox : null"
              @update:logo-box="setLogoBox"
              @update:text-box="setTextBox"
            />
          </div>

          </div>

          <!-- Rendered previews below main preview -->
          <div v-if="renderedPreviews.length" class="rendered-previews-section">
          <div class="carousel-label">
            Rendered Posters ({{ renderedPreviews.filter(p => p.imageUrl).length }})
          </div>
          <div class="carousel-scroll">
            <div
              v-for="(preview, index) in sortedRenderedPreviews"
              :key="preview.seasonKey"
              class="carousel-item"
              :class="{ active: index === activePreviewIndex }"
              :title="preview.seasonTitle"
            >
              <template v-if="preview.imageUrl">
                <img :src="preview.imageUrl" :alt="preview.seasonTitle" class="carousel-thumb" />
              </template>
              <template v-else>
                <div class="carousel-thumb placeholder">
                  <span>No render yet</span>
                </div>
              </template>
              <div class="carousel-item-label">{{ preview.seasonTitle }}</div>
            </div>
          </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <AddToRetryQueueModal
    v-if="showRetryQueueModal && !isApiMode"
    :rating-key="props.movie.key"
    media-type="tv"
    :library-id="retryQueueLibraryId"
    :title="props.movie.title"
    :current-template="selectedTemplate"
    :current-preset="selectedPreset"
    @close="showRetryQueueModal = false"
    @queued="onRetryQueued"
  />

  <UploadPosterModal
    v-if="showPosterUploadModal"
    kind="poster"
    @close="showPosterUploadModal = false"
    @uploaded="onPosterUploaded"
  />
  <UploadPosterModal
    v-if="showLogoUploadModal"
    kind="logo"
    @close="showLogoUploadModal = false"
    @uploaded="onLogoUploaded"
  />
  <PresetRefreshPrompt v-if="refreshPrompt" :state="refreshPrompt" @close="closeRefreshPrompt" />
</template>

<style scoped>
.editor-shell {
  display: grid;
  grid-template-columns: 480px 220px 1fr;
  gap: 0;
  height: calc(100vh - 60px);
  background: var(--surface);
  overflow: hidden;
}

.controls-sidebar {
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.pane-header {
  padding: 16px 18px;
  border-bottom: 1px solid var(--border);
}

.kicker {
  font-size: var(--fs-caption);
  color: var(--muted);
  margin-bottom: 4px;
}

.pane-header h2 {
  font-size: var(--fs-title);
  font-weight: 700;
  letter-spacing: 0.2px;
  color: var(--text-primary);
}

.pane-header h2 span {
  color: var(--muted);
  font-weight: 500;
}

.controls-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 0 18px 20px;
}

.section {
  margin-top: 16px;
}

.section-title {
  font-size: var(--fs-body);
  font-weight: 600;
  color: #e0e9ff;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid color-mix(in srgb, var(--text-primary) 6%, transparent);
}

.divider {
  border: 0;
  border-top: 1px solid var(--border);
  margin: 18px 0;
}

.field-label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
  font-size: var(--fs-small);
  font-weight: 500;
  color: var(--text-primary);
}

.field-label select,
.field-label input[type='text'],
.field-label input[type='color'] {
  width: 100%;
  padding: 8px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.field-label input[type='color'] {
  height: 38px;
  cursor: pointer;
}

.preset-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}
.new-preset-row {
  margin-top: 8px;
}
.new-preset-input {
  flex: 1;
  padding: 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
}
.save-preset-btn.wide {
  width: 120px;
}

.save-preset-btn {
  flex: 0 0 auto;
  min-width: 42px;
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: none;
  border-radius: 10px;
  background: var(--accent);
  color: #fff;
  font-weight: 600;
  padding: 10px 14px;
  box-shadow: 0 6px 18px color-mix(in srgb, var(--accent) 18%, transparent);
  cursor: pointer;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease, opacity 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.save-preset-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 8px 22px color-mix(in srgb, var(--accent) 24%, transparent);
}

.save-preset-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.preset-select {
  flex: 1;
}

.reload-preset-btn {
  flex: 0 0 auto;
  width: 38px;
  height: 38px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.reload-preset-btn:hover {
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  border-color: color-mix(in srgb, var(--accent) 30%, transparent);
  color: var(--accent);
}

.label-title {
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 8px;
}

.thumb-strip {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding: 6px 0;
  margin-bottom: 12px;
}

.thumb {
  flex: 0 0 auto;
  border-radius: 8px;
  overflow: hidden;
  border: 2px solid transparent;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  background: color-mix(in srgb, var(--text-primary) 2%, transparent);
  position: relative;
}

.thumb:hover {
  border-color: color-mix(in srgb, var(--accent) 30%, transparent);
}

.thumb.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent);
}

.creator-badge {
  position: absolute;
  top: 2px;
  left: 2px;
  right: 2px;
  font-size: 9px;
  padding: 1px 4px;
  border-radius: 3px;
  background: rgba(0, 0, 0, 0.7);
  color: #fff;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-badge {
  position: absolute;
  bottom: 4px;
  left: 4px;
  padding: 2px 5px;
  background: rgba(0, 0, 0, 0.75);
  backdrop-filter: blur(4px);
  color: var(--accent);
  font-size: 9px;
  font-weight: 600;
  border-radius: 4px;
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
  letter-spacing: 0.3px;
}

.type-badge {
  position: absolute;
  top: 4px;
  left: 4px;
  padding: 2px 6px;
  background: color-mix(in srgb, var(--text-primary) 12%, transparent);
  color: #fff;
  font-size: 9px;
  font-weight: 600;
  border-radius: 4px;
}

.poster-thumb {
  width: 80px;
  height: 120px;
}

.poster-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.poster-thumb.backdrop-thumb {
  width: 160px;
  height: 90px;
}

.view-all-btn {
  margin: 6px 0 4px;
  font-size: var(--fs-meta);
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--border, color-mix(in srgb, var(--text-primary) 12%, transparent));
  background: transparent;
  color: var(--accent, var(--accent));
  cursor: pointer;
}

.view-all-btn:hover {
  background: color-mix(in srgb, var(--accent) 8%, transparent);
}

.bg-adjust-note {
  font-size: var(--fs-caption);
  color: var(--muted, #8a93a6);
  margin: 2px 0 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.bg-adjust-reset {
  font-size: var(--fs-caption);
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid var(--border, color-mix(in srgb, var(--text-primary) 12%, transparent));
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.asset-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0 0 10px;
}
.asset-actions .view-all-btn {
  margin: 0;
}
.thumb-strip.drag-over {
  outline: 1.5px dashed color-mix(in srgb, var(--accent) 70%, transparent);
  outline-offset: 2px;
  border-radius: 8px;
}
.thumb-remove {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1px solid rgba(255, 100, 100, 0.5);
  background: rgba(0, 0, 0, 0.7);
  color: #fff;
  font-size: var(--fs-caption);
  line-height: 1;
  cursor: pointer;
}
.thumb-remove:hover {
  background: rgba(255, 100, 100, 0.5);
}
.src-count {
  color: var(--muted);
  font-size: var(--fs-caption);
}

/* Compact sliders: label, bar and number on one line */
.slider:has(> .slider-row) {
  display: grid;
  grid-template-columns: minmax(0, 38%) minmax(0, 1fr) 56px;
  align-items: center;
  column-gap: 8px;
  margin-bottom: 8px;
}
.slider:has(> .slider-row) > label {
  margin-bottom: 0;
  font-size: var(--fs-caption);
  line-height: 1.25;
}
.slider:has(> .slider-row) > .slider-row {
  display: contents;
}
.slider:has(> .slider-row) .slider-num {
  padding: 4px;
}

.logo-strip {
  align-items: center;
}

.logo-thumb {
  min-width: 110px;
  max-width: 160px;
  height: 70px;
  padding: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.logo-thumb img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.no-logo-btn {
  flex: 0 0 auto;
  min-width: 110px;
  height: 70px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border: 2px solid var(--border);
  border-radius: 8px;
  padding: 6px;
  background: color-mix(in srgb, var(--text-primary) 2%, transparent);
  color: var(--text-primary);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.no-logo-btn svg {
  opacity: 0.6;
}

.no-logo-btn span {
  font-size: var(--fs-caption);
  font-weight: 500;
}

.no-logo-btn:hover {
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  border-color: color-mix(in srgb, var(--accent) 30%, transparent);
}

.no-logo-btn.active {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 8%, transparent);
}

.inline-controls {
  display: flex;
  gap: 12px;
  align-items: center;
  margin: 6px 0 10px;
}
.inline-field {
  display: flex;
  gap: 6px;
  align-items: center;
  font-size: var(--fs-meta);
  color: var(--text-primary);
}
.inline-field select {
  padding: 6px 8px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
}
.inline-field.checkbox {
  gap: 4px;
}
.inline-field.checkbox input[type='checkbox'] {
  accent-color: var(--accent, var(--accent));
}

.slider {
  margin-bottom: 14px;
}

.slider label {
  font-size: var(--fs-meta);
  font-weight: 500;
  color: var(--text-secondary);
  margin-bottom: 6px;
  display: block;
}

.slider-row {
  display: grid;
  grid-template-columns: 1fr 70px;
  gap: 8px;
  align-items: center;
}

.slider-row input[type='range'] {
  width: 100%;
}

.slider-num {
  width: 100%;
  padding: 6px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-meta);
  text-align: center;
}

.slider input[type='text'],
.slider select {
  width: 100%;
  padding: 8px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.uniform-section {
  background: color-mix(in srgb, var(--accent) 5%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 20%, transparent);
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 14px;
}

.uniform-title {
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--accent);
  margin-bottom: 12px;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-small);
  color: var(--text-primary);
  cursor: pointer;
}

.checkbox-label input[type='checkbox'] {
  cursor: pointer;
}

.overlay-config-below-row {
  margin-left: 22px;
  opacity: 0.85;
  font-size: 0.9em;
}

.field-hint {
  font-size: var(--fs-caption);
  color: color-mix(in srgb, var(--accent) 70%, transparent);
  font-style: italic;
  line-height: 1.4;
}

.align-btn-group {
  display: flex;
  gap: 6px;
}

.align-btn {
  flex: 1;
  padding: 5px 0;
  font-size: var(--fs-meta);
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  cursor: pointer;
  text-transform: capitalize;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.align-btn.active {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}

.label-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  font-size: var(--fs-meta);
  cursor: pointer;
}

.muted-text {
  font-size: var(--fs-meta);
  color: var(--muted);
}

.batch-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}

.batch-form textarea {
  width: 100%;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  padding: 10px;
}

.actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.btn-primary,
.btn-secondary {
  width: 100%;
  padding: 10px;
  border-radius: 8px;
  border: none;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-primary {
  background: var(--accent);
  color: #fff;
  box-shadow: 0 4px 12px color-mix(in srgb, var(--accent) 30%, transparent);
}

.btn-primary:hover:not(:disabled) {
  box-shadow: 0 6px 16px color-mix(in srgb, var(--accent) 40%, transparent);
  transform: translateY(-1px);
}

.btn-secondary {
  background: color-mix(in srgb, var(--text-primary) 6%, transparent);
  color: var(--text-primary);
  border: 1px solid var(--border);
}

.btn-secondary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-color: color-mix(in srgb, var(--text-primary) 15%, transparent);
}

/* Multi-server preview toggle (Phase 6c) -- Vue's scoped styles don't cross
   component boundaries, so this needs its own copy here rather than
   relying on EditorPane.vue's identical rule (see CLAUDE.md Quirk #86's
   "borrowed but never defined" class of bug). The inline send-target
   <select>/send-logo checkbox this section used to also style were both
   replaced by SendToServerModal.vue's own picker -- see that component's
   own <style> block. */
.server-toggle-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-bottom: 8px;
}
.server-toggle-btn {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  cursor: pointer;
  font-size: var(--fs-body);
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}
.server-toggle-btn:hover {
  background: color-mix(in srgb, var(--text-primary) 10%, transparent);
}
.server-toggle-label {
  font-size: var(--fs-meta);
  font-weight: 600;
  color: var(--text-secondary);
  min-width: 60px;
}

/* Override to ensure .btn-plex color wins when combined with btn-secondary */
.btn-secondary.btn-plex {
  background: #ff8a65;
  color: #fff;
  border: none;
  box-shadow: 0 6px 18px rgba(255, 112, 67, 0.12);
}
.btn-secondary.btn-plex:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 8px 22px rgba(255, 112, 67, 0.18);
}

/* Wraps .preview-label + .preview-actions as two independently-wrappable
   flex children, instead of .preview-actions being nested INSIDE
   .preview-label (the old float-right/margin-left:auto approach) with no
   flex-wrap anywhere in the chain -- that's what let the toolbar's
   ever-growing action group (now with the Quirk #100 send-target select on
   top of everything already there) silently overflow/clip instead of
   dropping to its own line.
   width:100% is load-bearing, not decoration: .preview-main (this row's
   parent) is a column flex container with align-items:center, not the
   flexbox default of stretch -- without an explicit width, this row
   shrink-wraps to its own content instead of being constrained to the
   parent's actual width, so flex-wrap has no real boundary to wrap
   against and the row just grows past the visible edge instead of
   dropping to a second line. This is why the flex-wrap-only version of
   this fix still showed cut-off buttons. */
.preview-header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  box-sizing: border-box;
  margin-bottom: 10px;
}

/* Inline buttons for preview area */
.preview-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: flex-end;
  min-width: 0;
}
.btn-inline {
  padding: 8px 12px;
  border-radius: 10px;
  font-size: var(--fs-small);
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  white-space: nowrap;
}

.btn-send-logo {
  background: color-mix(in srgb, var(--accent) 12%, transparent);
  color: var(--accent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-send-logo:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent) 22%, transparent);
  border-color: color-mix(in srgb, var(--accent) 55%, transparent);
}
.btn-send-logo:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn-send-logo .spin,
.btn-plex .spin {
  animation: spin-logo 0.9s linear infinite;
}
@keyframes spin-logo {
  to { transform: rotate(360deg); }
}
.btn-label {
  display: inline-block;
  font-weight: 600;
  color: inherit;
}

/* Ensure btn-save is visible if any local rules apply */
.btn-save {
  background: #7a6bff;
  color: #fff;
  border: none;
  box-shadow: 0 6px 18px rgba(122, 107, 255, 0.12);
}
.btn-save:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 8px 22px rgba(122, 107, 255, 0.18);
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.error-text {
  font-size: var(--fs-meta);
  color: #ff6b6b;
}

/* Season Selection Panel */
.season-panel {
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.season-header {
  padding: 12px;
  border-bottom: 1px solid var(--border);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.season-title {
  font-size: var(--fs-small);
  font-weight: 600;
  color: var(--text-primary);
}

.season-controls {
  display: flex;
  gap: 4px;
}

.season-ctrl-btn {
  padding: 4px 8px;
  font-size: var(--fs-caption);
  background: rgba(99, 102, 241, 0.1);
  border: 1px solid rgba(99, 102, 241, 0.3);
  border-radius: 4px;
  color: #a5b4fc;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.season-ctrl-btn:hover {
  background: rgba(99, 102, 241, 0.2);
  border-color: rgba(99, 102, 241, 0.5);
}

/* Current Season Banner */
.current-season-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: linear-gradient(135deg, color-mix(in srgb, var(--accent) 12%, transparent), rgba(91, 141, 238, 0.12));
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 25%, transparent);
  border-top: 1px solid color-mix(in srgb, var(--accent) 15%, transparent);
}

.banner-icon {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
  border-radius: 6px;
  color: var(--accent);
}

.banner-text {
  flex: 1;
  min-width: 0;
}

.banner-label {
  font-size: var(--fs-caption);
  font-weight: 500;
  color: #a4d9cf;
  margin-bottom: 2px;
}

.banner-title {
  font-size: var(--fs-meta);
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.banner-nav {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}

.nav-btn {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
  border-radius: 4px;
  color: var(--accent);
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.nav-btn:hover {
  background: color-mix(in srgb, var(--accent) 20%, transparent);
  border-color: color-mix(in srgb, var(--accent) 50%, transparent);
  transform: scale(1.05);
}

.season-list {
  flex: 1;
  overflow-y: auto;
  padding: 4px;
}

.season-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  margin-bottom: 4px;
  background: color-mix(in srgb, var(--text-primary) 2%, transparent);
  border: 1px solid transparent;
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.season-item:hover {
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  border-color: rgba(99, 102, 241, 0.3);
}

.season-item.selected {
  background: rgba(99, 102, 241, 0.15);
  border-color: rgba(99, 102, 241, 0.5);
}

.season-item.active {
  background: color-mix(in srgb, var(--accent) 20%, transparent);
  border-color: color-mix(in srgb, var(--accent) 60%, transparent);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 30%, transparent);
}

.season-item.active:hover {
  background: color-mix(in srgb, var(--accent) 25%, transparent);
}

.season-item.active:not(.selected) {
  opacity: 0.7;
  border-style: dashed;
}

.season-item.disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: color-mix(in srgb, var(--text-primary) 2%, transparent);
  border-color: color-mix(in srgb, var(--text-primary) 6%, transparent);
}

.season-thumb-wrap {
  width: 40px;
  height: 60px;
  flex-shrink: 0;
  border-radius: 4px;
  overflow: hidden;
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  border: 1px solid color-mix(in srgb, var(--text-primary) 6%, transparent);
  position: relative;
}

.season-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.season-thumb-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  color: var(--muted);
}

.season-label {
  flex: 1;
  min-width: 0;
  font-size: var(--fs-caption);
  font-weight: 600;
  color: var(--text-primary);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.series-tag {
  margin-left: 6px;
  font-size: var(--fs-caption);
  color: #9ad8ff;
  font-weight: 700;
}

.season-badge {
  padding: 2px 6px;
  font-size: var(--fs-caption);
  font-weight: 700;
  letter-spacing: 0.3px;
  border-radius: 6px;
  background: color-mix(in srgb, var(--accent) 18%, transparent);
  color: #a4f5de;
  border: 1px solid color-mix(in srgb, var(--accent) 35%, transparent);
}

.season-checkbox {
  flex-shrink: 0;
}

.season-checkbox input[type='checkbox'] {
  cursor: pointer;
  width: 16px;
  height: 16px;
}

.season-info {
  flex: 1;
  min-width: 0;
}

.season-name-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.season-title-text {
  flex: 1;
  min-width: 0;
}

.season-number {
  font-size: var(--fs-meta);
  font-weight: 600;
  color: var(--text-primary);
}

.season-note {
  margin: 6px 8px 8px;
  font-size: var(--fs-meta);
  color: var(--muted);
}

.empty-seasons {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  color: var(--muted);
  text-align: center;
}

.empty-seasons svg {
  margin-bottom: 12px;
  opacity: 0.5;
}

.empty-seasons p {
  font-size: var(--fs-meta);
}

/* Season Navigation in Preview */
.preview-title-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.season-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  background: rgba(99, 102, 241, 0.1);
  border: 1px solid rgba(99, 102, 241, 0.3);
  border-radius: 6px;
  padding: 4px 8px;
}

.season-nav-btn {
  background: transparent;
  border: none;
  color: #a5b4fc;
  cursor: pointer;
  padding: 2px 6px;
  font-size: var(--fs-meta);
  transition: color 0.15s ease;
}

.season-nav-btn:hover {
  color: #c7d2fe;
}

.season-counter {
  font-size: var(--fs-caption);
  color: var(--text-primary);
  font-weight: 500;
  min-width: 40px;
  text-align: center;
}

.current-season-label {
  font-size: var(--fs-caption);
  color: #a5b4fc;
  margin-top: 4px;
  font-weight: 500;
}

/* align-items/justify-content deliberately flex-start, not center: this
   pane's content (the toolbar + a full 2000x3000-ish rendered poster) is
   routinely taller than the visible pane, and overflow:auto combined with
   *centered* flex alignment is a known CSS trap -- the browser computes the
   scrollable range around the centered position, so the top of an oversized
   child (here, the toolbar row) gets clipped with no way to scroll up to
   it. This is why every fix to .preview-header-row's own width/wrapping
   never visibly changed anything -- the row was never actually broken,
   it was just permanently scrolled out of view above the pane's reachable
   scroll area. flex-start lets content start at the pane's own top-left and
   flow downward, fully reachable by the pane's normal scrollbar. */
.preview-pane {
  background: var(--surface-strong);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 12px;
  overflow: auto;
  height: 100%;
}

.preview-inner {
  display: flex;
  flex-direction: row;
  gap: 12px;
  align-items: flex-start;
  max-width: 100%;
  width: 100%;
}

.preview-existing {
  text-align: center;
  flex-shrink: 0;
}

.preview-content-wrapper {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
  min-width: 0;
}

.preview-label {
  font-size: var(--fs-meta);
  color: var(--muted);
  margin-bottom: 4px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.refresh-btn {
  padding: 4px;
  background: none;
  border: none;
  color: var(--muted);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.refresh-btn:hover {
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
}

.status-badge {
  font-size: var(--fs-caption);
  padding: 3px 8px;
  border-radius: 6px;
  background: color-mix(in srgb, var(--text-primary) 6%, transparent);
  color: var(--muted);
  font-weight: 500;
}

.status-badge.success {
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  color: var(--accent);
}

.status-badge.stale {
  background: rgba(255, 184, 77, 0.15);
  color: #ffb84d;
}

.current-collapse {
  display: block;
  margin: 0 auto 8px;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  background: transparent;
  color: var(--muted);
  font-size: var(--fs-caption);
  cursor: pointer;
}

.current-collapse:hover,
.current-expand:hover {
  color: var(--text-primary);
  border-color: color-mix(in srgb, var(--accent) 35%, transparent);
}

.current-expand {
  writing-mode: vertical-rl;
  padding: 10px 4px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--muted);
  font-size: var(--fs-caption);
  font-weight: 600;
  cursor: pointer;
}

.more-menu {
  position: relative;
}

.btn-more {
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  font-weight: 700;
}

.btn-more:hover {
  background: color-mix(in srgb, var(--text-primary) 9%, transparent);
}

.more-dropdown {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  min-width: 190px;
  padding: 4px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
  z-index: 30;
}

.more-dropdown button {
  display: block;
  width: 100%;
  padding: 8px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-primary);
  font-size: var(--fs-meta);
  text-align: left;
  cursor: pointer;
}

.more-dropdown button:hover {
  background: color-mix(in srgb, var(--text-primary) 7%, transparent);
}

.existing-logo-area {
  width: 160px;
  background: var(--surface-strong);
  border-radius: 6px;
  padding: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
  box-sizing: border-box;
}

.existing-logo-img {
  width: 100%;
  max-height: 72px;
  object-fit: contain;
  display: block;
}

.empty-preview.small {
  font-size: var(--fs-caption);
  padding: 8px;
}

.existing-img {
  width: 160px;
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
}

.preview-main {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.preview-container {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--surface-strong);
  border-radius: 12px;
  border: 1px solid var(--border);
  width: min(100%, 500px);
  max-height: 70vh;
  aspect-ratio: 2 / 3;
}

/* With a rendered poster on screen the panel's own background and border
   showed as a thin frame around it; the poster's shadow is frame enough. */
.preview-container.has-image {
  background: transparent;
  border-color: transparent;
}
/* Size the image to the poster itself (object-fit: contain left a
   letterboxed box whose corners and shadow showed around the poster). */
.preview-container.has-image .preview-img { width: auto; height: auto; }

.preview-img {
  width: 100%;
  height: 100%;
  max-height: 70vh;
  max-width: 100%;
  object-fit: contain;
  border-radius: 10px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.6);
}

.placeholder-state {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder-img {
  opacity: 0.2;
  filter: blur(3px);
  max-height: 85vh;
  max-width: 100%;
  border-radius: 10px;
}

.placeholder-overlay {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: var(--text-primary);
}

.placeholder-overlay svg {
  opacity: 0.7;
}

.placeholder-overlay p {
  font-size: var(--fs-body);
  font-weight: 500;
}

.empty-preview {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 40px;
  color: var(--muted);
}

.empty-preview.large {
  min-height: 400px;
}

.empty-preview svg {
  opacity: 0.3;
}

.overlay-only-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent);
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  color: var(--muted);
  font-size: var(--fs-small);
  line-height: 1.4;
}
.overlay-only-banner.warn {
  border-color: rgba(255, 184, 107, 0.45);
  background: rgba(255, 184, 107, 0.08);
  color: #ffd7a8;
}
.overlay-only-banner span { flex: 1 1 260px; }
.banner-btn {
  padding: 6px 12px;
  border-radius: 6px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 20%, transparent);
  background: color-mix(in srgb, var(--text-primary) 6%, transparent);
  color: inherit;
  font-size: var(--fs-meta);
  cursor: pointer;
  white-space: nowrap;
}
.banner-btn:disabled { opacity: 0.6; cursor: default; }
.empty-preview p {
  font-size: var(--fs-body);
  max-width: 420px;
  text-align: center;
  line-height: 1.5;
  padding: 0 16px;
}

.loading-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.75);
  backdrop-filter: blur(4px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  border-radius: 10px;
  z-index: 10;
}

.loading-overlay p {
  font-size: var(--fs-lead);
  font-weight: 500;
  color: var(--text-primary);
}

.spinner {
  width: 48px;
  height: 48px;
  border: 4px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-top-color: #4a9eff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.text-box-settings {
  margin: 8px 0 14px;
  padding: 10px 12px;
  border-left: 2px solid rgba(0, 220, 255, 0.6);
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  border-radius: 6px;
}

.field-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 10px;
}

.pinned-labels {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pinned-labels-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--fs-caption);
  font-weight: 700;
  color: var(--muted);
}

.pinned-labels-count {
  font-size: var(--fs-caption);
  font-weight: 600;
  letter-spacing: 0;
  text-transform: none;
  color: var(--accent);
}

.pinned-labels .label-chips {
  max-height: 72px;
  overflow-y: auto;
}

.chip.checked {
  border-color: color-mix(in srgb, var(--accent) 50%, transparent);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
}

/* Pinned preset bar + tabs */
.preset-bar {
  padding: 14px 0 6px;
}

.preset-bar .preset-row + .preset-row {
  margin-top: 8px;
}

.editor-tabs {
  position: sticky;
  top: 0;
  z-index: 3;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;
  margin: 8px -18px 0;
  padding: 8px 18px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}

.editor-tab {
  position: relative;
  padding: 8px 4px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.editor-tab:hover {
  color: var(--text-primary);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
}

.editor-tab.active {
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  border-color: color-mix(in srgb, var(--accent) 35%, transparent);
}

.editor-tab-dot {
  position: absolute;
  top: 6px;
  right: 8px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}

.tab-panel {
  padding-top: 6px;
}

.tab-panel > .sub-section-title:first-child {
  margin-top: 6px;
}

/* Accordion */
.acc-section {
  border-bottom: 1px solid var(--border);
}

.acc-header {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 0;
  background: none;
  border: none;
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  font-weight: 700;
  cursor: pointer;
  text-align: left;
  transition: color 0.15s;
}

.acc-header:hover {
  color: var(--accent);
}

.acc-header:hover .acc-chevron {
  color: var(--accent);
}

.acc-chevron {
  flex-shrink: 0;
  color: var(--muted);
  transition: transform 0.2s ease, color 0.15s;
}

.acc-chevron.open {
  transform: rotate(180deg);
}

.acc-body {
  padding-bottom: 18px;
}

.acc-actions {
  position: sticky;
  bottom: 0;
  z-index: 3;
  margin: 12px -18px 0;
  padding: 12px 18px 16px;
  background: var(--surface);
  border-top: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sub-section-title {
  font-size: var(--fs-caption);
  font-weight: 700;
  color: var(--muted);
  margin-bottom: 10px;
  margin-top: 14px;
  padding-bottom: 6px;
  border-bottom: 1px solid color-mix(in srgb, var(--text-primary) 5%, transparent);
}

/* Mobile season strip */
.mobile-season-strip {
  display: none;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
  flex-shrink: 0;
}

.mobile-season-strip-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px 4px;
}

.mobile-season-strip-label {
  font-size: var(--fs-caption);
  font-weight: 600;
  color: var(--muted);
}

.mobile-season-strip-actions {
  display: flex;
  gap: 6px;
}

.mobile-season-ctrl-btn {
  padding: 3px 10px;
  border-radius: 4px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  color: var(--muted);
  font-size: var(--fs-caption);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}

.mobile-season-ctrl-btn:hover {
  background: color-mix(in srgb, var(--text-primary) 10%, transparent);
  color: var(--text-primary);
}

.mobile-season-pills {
  display: flex;
  gap: 6px;
  padding: 6px 14px 10px;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  min-width: 0;
}

.mobile-season-pill {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-meta);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
  white-space: nowrap;
}

.mobile-season-pill:hover {
  background: color-mix(in srgb, var(--text-primary) 8%, transparent);
}

.mobile-season-pill.selected {
  border-color: rgba(99, 179, 237, 0.5);
  background: rgba(99, 179, 237, 0.08);
}

.mobile-season-pill.active {
  border-color: var(--accent);
  background: rgba(139, 92, 246, 0.15);
  color: #fff;
}

.mobile-season-check {
  font-size: var(--fs-caption);
  color: #63b3ed;
  font-weight: 700;
}

.mobile-season-pill.active {
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  border-color: color-mix(in srgb, var(--accent) 50%, transparent);
  color: var(--accent);
}

.rendered-previews-section {
  width: 100%;
  max-width: 800px;
}

/* Rendered Preview Carousel */
.preview-carousel {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}

.carousel-label {
  font-size: var(--fs-caption);
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.carousel-hint {
  font-size: var(--fs-caption);
  font-weight: 500;
  color: #8ea0c8;
  text-transform: none;
}

.carousel-scroll {
  display: flex;
  gap: 12px;
  overflow-x: auto;
  padding: 4px;
  scrollbar-width: thin;
  scrollbar-color: rgba(99, 102, 241, 0.3) color-mix(in srgb, var(--text-primary) 5%, transparent);
}

.carousel-scroll::-webkit-scrollbar {
  height: 6px;
}

.carousel-scroll::-webkit-scrollbar-track {
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  border-radius: 3px;
}

.carousel-scroll::-webkit-scrollbar-thumb {
  background: rgba(99, 102, 241, 0.3);
  border-radius: 3px;
}

.carousel-scroll::-webkit-scrollbar-thumb:hover {
  background: rgba(99, 102, 241, 0.5);
}

.carousel-item {
  flex-shrink: 0;
  width: 100px;
  border-radius: 6px;
  overflow: hidden;
  border: 2px solid transparent;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease, opacity 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
  background: color-mix(in srgb, var(--text-primary) 2%, transparent);
}

.carousel-item.active {
  border-color: rgba(99, 102, 241, 0.8);
  background: rgba(99, 102, 241, 0.1);
  box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.2);
}

.carousel-thumb {
  width: 100%;
  height: 150px;
  object-fit: contain;
  display: block;
  background: rgba(0, 0, 0, 0.3);
}
.carousel-thumb.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--fs-caption);
  color: var(--muted);
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  border: 1px dashed color-mix(in srgb, var(--text-primary) 10%, transparent);
}

.carousel-item-label {
  padding: 6px 8px;
  font-size: var(--fs-caption);
  color: var(--text-primary);
  background: rgba(0, 0, 0, 0.5);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.carousel-item.active .carousel-item-label {
  background: rgba(99, 102, 241, 0.3);
  color: #c7d2fe;
  font-weight: 600;
}

.poster-type-badge {
  display: inline-block;
  padding: 3px 8px;
  margin-left: 8px;
  font-size: var(--fs-caption);
  font-weight: 600;
  border-radius: 4px;
}

.season-badge {
  background: rgba(99, 102, 241, 0.2);
  color: #a5b4fc;
  border: 1px solid rgba(99, 102, 241, 0.4);
}

.series-badge {
  background: rgba(34, 197, 94, 0.2);
  color: #86efac;
  border: 1px solid rgba(34, 197, 94, 0.4);
}

/* Mobile responsive styles */
@media (max-width: 1200px) {
  .editor-shell {
    grid-template-columns: 380px 180px 1fr;
  }

  .btn-inline {
    min-width: 80px;
    padding: 7px 10px;
    font-size: var(--fs-meta);
  }
}

@media (max-width: 900px) {
  .editor-shell {
    grid-template-columns: 1fr;
    height: auto;
    min-height: calc(100vh - 60px);
  }

  .controls-sidebar {
    border-right: none;
    border-bottom: 1px solid var(--border);
  }

  .season-panel {
    display: none;
  }

  .mobile-season-strip {
    display: block;
  }

  .controls-scroll {
    max-height: none;
    padding-bottom: 80px;
  }

  .preview-pane {
    padding: 12px;
    min-height: 400px;
  }

  .preview-inner {
    flex-direction: column;
    align-items: center;
  }

  .preview-existing,
  .current-expand {
    display: none;
  }

  .preview-main {
    max-width: 100%;
    width: 100%;
  }

  .preview-label {
    flex-wrap: wrap;
    gap: 8px;
  }

  .preview-actions {
    width: 100%;
    justify-content: center;
    margin-top: 8px;
  }

  .btn-inline {
    flex: 1;
    max-width: 160px;
  }

  .preview-container {
    width: 100%;
    max-height: 60vh;
  }

  .preview-img {
    max-height: 55vh;
  }

  .thumb-strip {
    -webkit-overflow-scrolling: touch;
  }

  .pane-header h2 {
    font-size: var(--fs-lead);
  }

  .section-title {
    font-size: var(--fs-small);
  }

  .rendered-previews-section {
    max-width: 100%;
  }

  .carousel-scroll {
    -webkit-overflow-scrolling: touch;
  }

  .carousel-item {
    width: 80px;
  }

  .carousel-thumb {
    height: 120px;
  }
}

@media (max-width: 600px) {
  .editor-shell {
    min-height: auto;
  }

  .pane-header {
    padding: 12px 14px;
  }

  .kicker {
    font-size: var(--fs-caption);
  }

  .pane-header h2 {
    font-size: var(--fs-body);
  }

  .controls-scroll {
    padding: 0 14px 60px;
  }

  .section {
    margin-top: 12px;
  }

  .field-label {
    font-size: var(--fs-meta);
    margin-bottom: 10px;
  }

  .field-label select,
  .field-label input {
    padding: 6px;
    font-size: var(--fs-meta);
  }

  .divider {
    margin: 14px 0;
  }

  .thumb-strip {
    gap: 4px;
    padding: 4px 0;
  }

  .poster-thumb {
    width: 60px;
    height: 90px;
  }

  .logo-thumb {
    min-width: 80px;
    max-width: 120px;
    height: 55px;
    padding: 6px;
  }

  .source-badge {
    font-size: 8px;
    padding: 1px 4px;
  }

  .inline-controls {
    flex-wrap: wrap;
    gap: 8px;
  }

  .inline-field {
    font-size: var(--fs-caption);
  }

  .inline-field select {
    padding: 4px 6px;
    font-size: var(--fs-caption);
  }

  .slider label {
    font-size: var(--fs-caption);
  }

  .slider-row {
    grid-template-columns: 1fr 55px;
    gap: 6px;
  }

  .slider-num {
    padding: 4px;
    font-size: var(--fs-caption);
  }

  .btn-primary {
    padding: 8px;
    font-size: var(--fs-small);
  }

  .preset-row {
    flex-wrap: wrap;
    gap: 6px;
  }

  .preview-pane {
    padding: 10px;
    min-height: 320px;
  }

  .preview-container {
    border-radius: 10px;
    max-height: 50vh;
  }

  .preview-img {
    max-height: 45vh;
    border-radius: 8px;
  }

  .preview-label {
    font-size: var(--fs-caption);
  }

  .preview-actions {
    gap: 6px;
    margin-top: 6px;
  }

  .btn-inline {
    padding: 8px;
    font-size: var(--fs-meta);
    border-radius: 8px;
  }

  .btn-label {
    display: none;
  }

  .empty-preview {
    padding: 24px;
  }

  .empty-preview.large {
    min-height: 200px;
  }

  .carousel-item {
    width: 70px;
  }

  .carousel-thumb {
    height: 105px;
  }

  .carousel-item-label {
    font-size: 9px;
    padding: 4px 6px;
  }

  .carousel-label {
    font-size: var(--fs-caption);
    flex-direction: column;
    align-items: flex-start;
    gap: 4px;
  }
}

.mobile-preview-toggle {
  display: none;
  align-items: center;
  margin-left: 6px;
  padding: 2px 8px;
  font-size: var(--fs-caption);
  border-radius: 6px;
  border: 1px solid var(--border);
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  color: var(--text-secondary, #aab);
  cursor: pointer;
}

/* Phones and narrow windows: preview pinned at the top so slider changes are
   visible without scrolling; "Smaller" shrinks it while browsing thumbnails. */
@media (max-width: 900px) {
  .editor-shell {
    overflow: visible;
    grid-template-columns: minmax(0, 1fr);
  }

  .preview-pane {
    order: -1;
    position: sticky;
    top: 0;
    z-index: 30;
    height: auto;
    min-height: 0;
    overflow: visible;
    padding: 8px 10px 10px;
    background: var(--surface-strong);
    border-bottom: 1px solid var(--border);
    box-shadow: 0 8px 18px rgba(0, 0, 0, 0.45);
  }

  .preview-main {
    gap: 6px;
  }

  .preview-header-row {
    margin-bottom: 6px;
    row-gap: 6px;
  }

  .preview-container {
    min-height: 0;
    aspect-ratio: auto;
  }

  .preview-img,
  .placeholder-img {
    max-height: 30vh;
  }

  .mobile-preview-small .preview-img,
  .mobile-preview-small .placeholder-img {
    max-height: 15vh;
  }

  .mobile-preview-toggle {
    display: inline-flex;
  }

  /* Two rows: [Send to media server | more] [Save to disk | Send logo only] */
  .preview-actions {
    display: flex;
    flex-wrap: wrap;
    width: 100%;
    gap: 6px;
    margin-top: 0;
  }

  .preview-actions .btn-inline {
    min-width: 0;
    max-width: none;
    padding: 7px 6px;
    font-size: var(--fs-meta);
    white-space: normal;
    line-height: 1.2;
    justify-content: center;
  }

  .preview-actions .btn-plex {
    order: 1;
    flex: 1 1 calc(100% - 52px);
  }

  .preview-actions .more-menu {
    order: 2;
    flex: 0 0 40px;
  }

  .preview-actions .btn-save {
    order: 3;
    flex: 1 1 calc(50% - 6px);
  }

  .preview-actions .btn-send-logo {
    order: 4;
    flex: 1 1 calc(50% - 6px);
  }

  .preview-actions .more-menu .btn-more {
    width: 100%;
  }

  .preview-actions .btn-label {
    display: inline;
  }

  .controls-sidebar,
  .controls-scroll {
    overflow: visible;
  }

  .controls-scroll {
    padding-bottom: 16px;
  }

  /* These were pinned inside the controls' own scroll area; on phones the
     page scrolls instead, and pinning them to the screen would leave little
     room under the pinned preview. */
  .editor-tabs,
  .acc-actions {
    position: static;
  }

  .rendered-previews-section {
    display: none;
  }
}

.overlay-pos {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  margin-right: 4px;
  border-radius: 999px;
  font-size: var(--fs-caption);
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  color: var(--accent, var(--accent));
}


/* Action buttons (v1.9.08 polish): one vocabulary across every editor.
   Primary = the action that finishes the job (send, preview),
   filled with the theme accent. Everything else is a quiet outline. No
   coloured glows, no lift on hover. Same block in EditorPane,
   TvShowEditorPane and KometaCreatorPane. */
.btn-plex,
.btn-secondary.btn-plex,
.btn-primary {
  background: var(--accent);
  color: var(--accent-contrast);
  border: 1px solid var(--accent);
  box-shadow: none;
  font-weight: 600;
}
.btn-save,
.btn-send-logo,
.btn-secondary,
.btn-more,
.save-preset-btn,
.reload-preset-btn {
  background: transparent;
  color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent);
  box-shadow: none;
  font-weight: 500;
}
.btn-plex:hover:not(:disabled),
.btn-secondary.btn-plex:hover:not(:disabled),
.btn-primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent) 88%, white);
  box-shadow: none;
  transform: none;
}
.btn-save:hover:not(:disabled),
.btn-send-logo:hover:not(:disabled),
.btn-secondary:hover:not(:disabled),
.btn-more:hover:not(:disabled),
.save-preset-btn:hover:not(:disabled),
.reload-preset-btn:hover {
  background: color-mix(in srgb, var(--text-primary) 7%, transparent);
  border-color: color-mix(in srgb, var(--text-primary) 30%, transparent);
  color: var(--text-primary);
  transform: none;
}
.btn-inline { border-radius: 8px; min-height: 34px; }
.save-preset-btn, .reload-preset-btn { border-radius: 8px; }
.btn-label { font-weight: inherit; }
.btn-icon { width: 14px; height: 14px; flex-shrink: 0; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .section-title { color: var(--text-primary); }
:root[data-theme='light'] .type-badge { color: var(--text-primary); }
:root[data-theme='light'] .uniform-title { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error-text { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .season-ctrl-btn { color: var(--text-secondary); }
:root[data-theme='light'] .banner-label { color: var(--text-primary); }
:root[data-theme='light'] .series-tag { color: var(--text-primary); }
:root[data-theme='light'] .season-nav-btn { color: var(--text-secondary); }
:root[data-theme='light'] .season-nav-btn:hover { color: var(--text-primary); }
:root[data-theme='light'] .current-season-label { color: var(--text-secondary); }
:root[data-theme='light'] .status-badge.stale { color: color-mix(in srgb, #ffb84d 55%, black); }
:root[data-theme='light'] .overlay-only-banner.warn { color: var(--text-primary); }
:root[data-theme='light'] .pinned-labels-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .acc-header:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .acc-header:hover .acc-chevron { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .mobile-season-pill.active { color: var(--text-primary); }
:root[data-theme='light'] .mobile-season-check { color: color-mix(in srgb, #63b3ed 55%, black); }
:root[data-theme='light'] .carousel-hint { color: var(--text-secondary); }
:root[data-theme='light'] .carousel-item.active .carousel-item-label { color: var(--text-primary); }
:root[data-theme='light'] .season-badge { color: var(--text-secondary); }
:root[data-theme='light'] .series-badge { color: var(--text-primary); }
</style>
